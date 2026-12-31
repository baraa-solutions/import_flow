from typing import Optional, List, Dict, Any, Literal
from datetime import date, datetime
from pydantic import BaseModel, ConfigDict, Field, model_validator, field_validator
from modules.common.legacy_rows import LegacyRowTolerantModel, read_model
from modules.customs_clearance.validators import (
    DUTY_SOURCE_ENGINE_ESTIMATE,
    DUTY_SOURCE_LOCAL_ESTIMATE,
    DUTY_SOURCE_NAFEZA_ACTUAL,
)

# Master list of Incoterms codes accepted across the settlement engine (BE09-T14)
MASTER_INCOTERM_CODES = {
    "EXW", "FCA", "FAS", "FOB", "CFR", "CIF", "CPT", "CIP", "DAP", "DPU", "DDP", "DAT",
}

# Invoice number prefix of the single adjustment row per field written by the recalculation engine (RC-01).
# Only these rows may carry a negative amount (live total lower than the user invoices).
RECALC_ADJUSTMENT_PREFIX = "RECALC-ADJ-"

# Statuses a client may set through PUT; "Approved" is reached only through approve-actual-landed-cost (FS-03).
EDITABLE_SETTLEMENT_STATUSES = ("Draft", "Calculated")

# Allocation rule names accepted from clients (review 2 #13); other values are a 422.
AllocationRule = Literal["Value-Based", "Weight-Based", "Volume-Based", "Equal"]

# Allowed payer values on expense invoices (case-insensitive, F32:18).
SELLER_PAYER_VALUES = frozenset({"seller", "exporter"})
IMPORTER_PAYER_VALUES = frozenset({"importer", "buyer"})
VALID_PAYER_VALUES = SELLER_PAYER_VALUES | IMPORTER_PAYER_VALUES

# Canonical actual landed-cost bucket names emitted by actual_expense_bucket / BUCKET_ENGINE_CATEGORY.
VALID_EXPENSE_BUCKETS = frozenset({
    "Freight",
    "Insurance",
    "Customs Duty",
    "VAT & Taxes",
    "Clearance & Port",
    "Inland Transport",
    "Demurrage & Storage",
    "Other & Admin",
})

# Client-supplied duty_source values allowed on ExpenseInvoiceSchema; LOCAL_ESTIMATE is backend-owned.
ALLOWED_CLIENT_DUTY_SOURCES = frozenset({
    DUTY_SOURCE_NAFEZA_ACTUAL,
    DUTY_SOURCE_ENGINE_ESTIMATE,
})

# Tolerance for comparing paired tax fields (vat_amount vs vat_amount_egp, wht_amount vs wht_amount_egp).
_TAX_MATCH_TOLERANCE_EGP = 0.01


def validate_iso_invoice_date(v: Any) -> Optional[str]:
    """Validate an entire ISO date (YYYY-MM-DD) or ISO-8601 datetime string."""
    if v is None:
        return None
    if isinstance(v, datetime):
        return v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    if not isinstance(v, str):
        raise ValueError("invoice_date must be an ISO date string (YYYY-MM-DD)")
    cleaned = v.strip()
    if not cleaned:
        return None
    try:
        if len(cleaned) == 10:
            date.fromisoformat(cleaned)
        else:
            datetime.fromisoformat(cleaned.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"Invalid invoice_date '{v}'. Expected ISO format YYYY-MM-DD.") from exc
    return cleaned


class SettlementMessage(BaseModel):
    """Language-neutral message (code + params) the client renders; same shape as ``SystemMessageItem``."""
    code: str
    params: Dict[str, Any] = {}
    severity: str = "warning"
    message: Optional[str] = None


class ExpenseInvoiceSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    invoice_no: str
    category: str = Field(..., description="Freight, Customs Duty, Brokerage, Local Transport, Storage, Insurance, Other")
    provider_name: str
    currency: str = Field(..., min_length=3, max_length=3, description="Currency code (e.g. USD, EUR, EGP)")
    amount_fx: float = Field(..., allow_inf_nan=False)
    # Optional: missing = 1.0 for EGP, else the rate table on the invoice date (409 SETTLEMENT_FX_RATE_MISSING).
    exchange_rate: Optional[float] = Field(None, gt=0.0, allow_inf_nan=False)
    amount_egp: float = Field(0.0, allow_inf_nan=False)
    allocation_rule: AllocationRule = Field("Value-Based", description="Value-Based, Weight-Based, Volume-Based, Equal")
    vat_amount_egp: Optional[float] = Field(0.0, ge=0.0, allow_inf_nan=False)
    wht_amount_egp: Optional[float] = Field(0.0, ge=0.0, allow_inf_nan=False)
    net_payable_egp: Optional[float] = Field(None, allow_inf_nan=False)
    duty_component: Optional[str] = None
    payer: Optional[str] = Field(None, description="Importer, Buyer, Seller, or Exporter")
    is_seller_paid: Optional[bool] = Field(
        None,
        description="True when paid by the seller/exporter (excluded from importer landed cost)",
    )
    invoice_date: Optional[str] = Field(None, description="ISO invoice date (YYYY-MM-DD)")
    # Legitimate internal metadata keys preserved on round-trip from backend-generated rows (M6 / F32:18).
    is_recalc_adjustment: Optional[bool] = None
    bucket: Optional[str] = None
    source_category: Optional[str] = None
    category_code: Optional[str] = None
    party_type: Optional[str] = None
    source_module: Optional[str] = None
    duty_source: Optional[str] = None
    invoice_code: Optional[str] = None
    description: Optional[str] = None
    note: Optional[str] = None
    notes: Optional[str] = None
    vat_amount: Optional[float] = Field(None, ge=0.0, allow_inf_nan=False)
    wht_amount: Optional[float] = Field(None, ge=0.0, allow_inf_nan=False)
    provider_id: Optional[int] = None
    is_foreign: Optional[bool] = None
    wht_subject: Optional[bool] = None

    @field_validator("currency")
    @classmethod
    def _validate_currency(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("currency is required")
        res = v.strip().upper()
        if len(res) != 3:
            raise ValueError("currency must be 3 characters")
        return res

    @field_validator("payer", mode="before")
    @classmethod
    def _validate_payer(cls, v: Any) -> Optional[str]:
        if v is None:
            return None
        if not isinstance(v, str):
            raise ValueError("payer must be a string (Importer, Buyer, Seller, Exporter)")
        cleaned = v.strip().lower()
        if cleaned not in VALID_PAYER_VALUES:
            raise ValueError(
                f"Invalid payer '{v}'. Allowed values: Importer, Buyer, Seller, Exporter."
            )
        return cleaned.title()

    @field_validator("invoice_date", mode="before")
    @classmethod
    def _validate_invoice_date(cls, v: Any) -> Optional[str]:
        return validate_iso_invoice_date(v)

    @field_validator("note", "notes")
    @classmethod
    def _reject_auto_fetched_note_prefix(cls, v: Optional[str], info) -> Optional[str]:
        if v is not None and v.strip().lower().startswith("auto-fetched"):
            raise ValueError(
                f"{info.field_name} cannot start with the reserved backend prefix 'Auto-fetched'."
            )
        return v

    @field_validator("bucket")
    @classmethod
    def _validate_bucket(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in VALID_EXPENSE_BUCKETS:
            raise ValueError(
                f"Invalid bucket '{v}'. Allowed values: {', '.join(sorted(VALID_EXPENSE_BUCKETS))}."
            )
        return v

    @field_validator("duty_source")
    @classmethod
    def _validate_duty_source(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        if v == DUTY_SOURCE_LOCAL_ESTIMATE:
            raise ValueError(
                f"duty_source '{DUTY_SOURCE_LOCAL_ESTIMATE}' is backend-owned and cannot be set by clients."
            )
        if v not in ALLOWED_CLIENT_DUTY_SOURCES:
            raise ValueError(
                f"Invalid duty_source '{v}'. Allowed values: {', '.join(sorted(ALLOWED_CLIENT_DUTY_SOURCES))}."
            )
        return v

    @model_validator(mode="after")
    def _validate_payer_consistency(self) -> "ExpenseInvoiceSchema":
        if self.payer is not None:
            payer_is_seller = self.payer.lower() in SELLER_PAYER_VALUES
            if self.is_seller_paid is not None and bool(self.is_seller_paid) != payer_is_seller:
                raise ValueError(
                    f"Conflicting payer '{self.payer}' and is_seller_paid={self.is_seller_paid}."
                )
            if self.is_seller_paid is None:
                self.is_seller_paid = payer_is_seller
        return self

    @model_validator(mode="after")
    def _validate_recalc_flag(self) -> "ExpenseInvoiceSchema":
        if self.is_recalc_adjustment is True and not (self.invoice_no or "").startswith(RECALC_ADJUSTMENT_PREFIX):
            raise ValueError(
                f"is_recalc_adjustment=True is only allowed on '{RECALC_ADJUSTMENT_PREFIX}*' rows."
            )
        return self

    @model_validator(mode="after")
    def _validate_tax_field_consistency(self) -> "ExpenseInvoiceSchema":
        currency = (self.currency or "EGP").strip().upper()
        rate = self.exchange_rate
        for raw_field, egp_field in (
            ("vat_amount", "vat_amount_egp"),
            ("wht_amount", "wht_amount_egp"),
        ):
            if raw_field in self.model_fields_set and egp_field in self.model_fields_set:
                raw_val = getattr(self, raw_field)
                egp_val = getattr(self, egp_field)
                if raw_val is None or egp_val is None:
                    continue
                if currency == "EGP":
                    if abs(raw_val - egp_val) > _TAX_MATCH_TOLERANCE_EGP:
                        raise ValueError(
                            f"Conflicting {raw_field}={raw_val} and {egp_field}={egp_val} for EGP invoice."
                        )
                elif rate is not None and rate > 0:
                    matches_egp = abs(raw_val - egp_val) <= _TAX_MATCH_TOLERANCE_EGP
                    matches_fx = abs(raw_val * rate - egp_val) <= _TAX_MATCH_TOLERANCE_EGP
                    if not (matches_egp or matches_fx):
                        raise ValueError(
                            f"Conflicting {raw_field}={raw_val} and {egp_field}={egp_val} "
                            f"for {currency} invoice at exchange_rate={rate}."
                        )
                elif abs(raw_val) > _TAX_MATCH_TOLERANCE_EGP or abs(egp_val) > _TAX_MATCH_TOLERANCE_EGP:
                    raise ValueError(
                        f"exchange_rate is required when both {raw_field}={raw_val} and "
                        f"{egp_field}={egp_val} are supplied for {currency} invoice."
                    )
        return self

    @model_validator(mode="after")
    def _non_negative_unless_adjustment(self) -> "ExpenseInvoiceSchema":
        if not (self.invoice_no or "").startswith(RECALC_ADJUSTMENT_PREFIX):
            if self.amount_fx < 0:
                raise ValueError("amount_fx must be >= 0")
            if self.amount_egp < 0:
                raise ValueError("amount_egp must be >= 0")
        return self

class ItemLandedCostSchema(BaseModel):
    item_code: str
    item_name: str
    qty: float = Field(..., gt=0)
    gross_weight_kg: float = Field(0.0, ge=0.0)
    cbm: float = Field(0.0, ge=0.0)
    fob_unit_egp: float = Field(..., ge=0.0)
    fob_total_egp: float = Field(0.0, ge=0.0)
    allocated_freight_egp: float = 0.0
    allocated_customs_egp: float = 0.0
    allocated_clearance_egp: float = 0.0
    allocated_transport_egp: float = 0.0
    allocated_other_egp: float = 0.0
    total_landed_cost_egp: float = 0.0
    unit_landed_cost_egp: float = 0.0
    markup_factor: float = 1.0

VALID_INCOTERMS = {"EXW", "FCA", "CPT", "CIP", "DAP", "DPU", "DDP", "FAS", "FOB", "CFR", "CIF"}


def _validate_incoterm_code(v: Optional[str]) -> Optional[str]:
    if v is None:
        return v
    code = v.strip().upper()
    if code not in VALID_INCOTERMS:
        raise ValueError(f"شرط التسليم '{v}' غير صالح. يجب أن يكون أحد شروط التجارة الدولية (Incoterms 2020).")
    return code


class FinancialSettlementCreate(BaseModel):
    import_file_id: int
    incoterm_code: Optional[str] = "FOB"
    expense_invoices: List[ExpenseInvoiceSchema] = []
    item_landed_costs: List[ItemLandedCostSchema] = []
    accountant_name: Optional[str] = Field(None, description="Ignored: the acting user is recorded")
    notes: Optional[str] = None

    @field_validator("incoterm_code", mode="after")
    @classmethod
    def validate_incoterm(cls, v: Optional[str]) -> Optional[str]:
        return _validate_incoterm_code(v)


class FinancialSettlementUpdate(BaseModel):
    version: Optional[int] = Field(None, description="Expected record version for optimistic locking")
    incoterm_code: Optional[str] = None
    expense_invoices: Optional[List[ExpenseInvoiceSchema]] = None
    item_landed_costs: Optional[List[ItemLandedCostSchema]] = None
    status: Optional[Literal["Draft", "Calculated"]] = None
    accountant_name: Optional[str] = Field(None, description="Ignored: the acting user is recorded")
    notes: Optional[str] = None

    @field_validator("incoterm_code", mode="after")
    @classmethod
    def validate_incoterm(cls, v: Optional[str]) -> Optional[str]:
        return _validate_incoterm_code(v)


@read_model
class FinancialSettlementResponse(LegacyRowTolerantModel):
    settlement_id: int
    settlement_code: str
    version: int = Field(1, description="Optimistic locking record version")
    import_file_id: int
    incoterm_code: Optional[str] = "FOB"
    expense_invoices: List[Dict[str, Any]] = []
    total_fob_egp: float = 0.0
    total_expenses_egp: float = 0.0
    total_landed_cost_egp: float = 0.0
    average_markup_factor: float = 1.0
    item_landed_costs: List[Dict[str, Any]] = []
    status: Optional[str] = None
    accountant_name: Optional[str] = None
    notes: Optional[str] = None
    is_active: Optional[bool] = None
    deleted_at: Optional[datetime] = None
    deleted_by: Optional[str] = None
    created_at: Optional[datetime] = None
    created_by: Optional[str] = None
    updated_at: Optional[datetime] = None
    updated_by: Optional[str] = None
    messages: List[SettlementMessage] = []

    model_config = ConfigDict(from_attributes=True)

class OdooJournalLineItem(BaseModel):
    account_code: str
    account_name: str
    partner_name: str
    label: str
    debit: float = 0.0
    credit: float = 0.0
    currency: str = "EGP"
    amount_currency: Optional[float] = None
    analytic_account: Optional[str] = None
    cost_category: str = "Goods"

class OdooJournalEntryResponse(BaseModel):
    settlement_id: int
    settlement_code: str
    import_file_code: str
    company_name: str
    supplier_name: str
    project_name: Optional[str] = None
    entry_date: str
    journal_name: str = "Miscellaneous Operations / Vendor Bills"
    reference: str
    total_debit: float
    total_credit: float
    is_balanced: bool
    difference: float = 0.0
    lines: List[OdooJournalLineItem] = []
    items_breakdown: List[Dict[str, Any]] = []

class OdooExportConfig(BaseModel):
    inventory_account_code: str = "110400"
    inventory_account_name: str = "بضاعة بالطريق - Goods in Transit (Landed Cost)"
    supplier_account_code: str = "210100"
    freight_account_code: str = "210200"
    customs_broker_account_code: str = "210300"
    transport_account_code: str = "210400"
    customs_authority_account_code: str = "210500"
    demurrage_account_code: str = "210600"
    price_adjustment_account_code: str = "210700"
    other_expenses_account_code: str = "210800"
    journal_code: str = "MISC"
    # ACC2-T13: Tax-aware Odoo journal configuration
    import_vat_recoverable: bool = False
    vat_input_account_code: str = "110500"
    vat_input_account_name: str = "ضريبة القيمة المضافة - مدخلات (VAT Input)"
    wht_receivable_account_code: str = "110600"
    wht_receivable_account_name: str = "ضريبة خصم وإضافة - مصلحة الضرائب (WHT Receivable / Advance Tax)"
    wht_payable_account_code: str = "210900"
    wht_payable_account_name: str = "ضريبة خصم وتحصيل مستحقة (WHT Payable)"


# ==============================================================================
# PL-08: Estimated Landed Cost Simulation Schemas
# ==============================================================================
from datetime import date

class EstimatedLandedCostItemBreakdown(BaseModel):
    line_no: int
    item_code: str
    item_name: str
    hs_code: str
    qty: float
    unit_price_fc: float
    fob_total_fc: float
    fob_unit_egp: float
    fob_total_egp: float
    allocated_freight_egp: float = 0.0
    allocated_insurance_egp: float = 0.0
    allocated_customs_duty_egp: float = 0.0
    allocated_vat_egp: float = 0.0
    allocated_clearance_and_port_egp: float = 0.0
    allocated_inland_transport_egp: float = 0.0
    allocated_other_egp: float = 0.0
    total_expenses_allocated_egp: float = 0.0
    total_landed_cost_egp: float = 0.0
    unit_landed_cost_egp: float = 0.0
    unit_landed_cost_fc: float = 0.0
    markup_factor: float = 1.0
    markup_percent: float = 0.0
    # Batch 4B: dual exemption study passthrough (PR-4A)
    preferential_status: str = "UNDETERMINED"
    with_exemption_duty_egp: float = 0.0
    without_exemption_duty_egp: float = 0.0

class EstimatedLandedCostExpenseItem(BaseModel):
    category: str
    description: str
    amount_fc: Optional[float] = 0.0
    currency: Optional[str] = None
    amount_egp: Optional[float] = 0.0
    is_estimated: bool = True
    source: str = "Standard Estimate"
    allocation_rule: str = "Value-Based"

class EstimatedLandedCostSimulationRequest(BaseModel):
    exchange_rate_override: Optional[float] = None
    freight_amount_egp_override: Optional[float] = None
    insurance_amount_egp_override: Optional[float] = None
    clearance_fees_egp_override: Optional[float] = None
    inland_transport_egp_override: Optional[float] = None
    port_handling_egp_override: Optional[float] = None
    bank_fees_egp_override: Optional[float] = None
    other_expenses_egp_override: Optional[float] = None
    allocation_preference: AllocationRule = Field("Value-Based", description="Value-Based, Weight-Based, Volume-Based")
    estimate_date: Optional[date] = None

class EstimatedLandedCostSimulationResponse(BaseModel):
    import_file_id: int
    import_file_code: str
    currency: Optional[str] = None
    exchange_rate: float
    incoterm: str = "FOB"
    total_fob_fc: float
    total_fob_egp: float
    total_freight_egp: Optional[float] = None
    total_insurance_egp: float
    total_customs_and_taxes_egp: float
    total_clearance_and_port_egp: float
    total_inland_transport_egp: float
    total_other_expenses_egp: float
    total_expenses_egp: Optional[float] = None
    total_landed_cost_egp: Optional[float] = None
    total_landed_cost_fc: Optional[float] = None
    average_markup_factor: Optional[float] = None
    average_markup_percent: Optional[float] = None
    expenses_breakdown: List[EstimatedLandedCostExpenseItem] = []
    items_breakdown: List[EstimatedLandedCostItemBreakdown] = []
    executive_summary_ar: str
    # Additive (phase 09): the real import-duty / VAT-and-fees split of total_customs_and_taxes_egp.
    total_customs_duty_egp: float = 0.0
    total_vat_and_fees_egp: float = 0.0
    # Batch 4B: dual exemption study totals passthrough (PR-4A; inspection stays independent)
    with_exemption_total_duty_egp: float = 0.0
    without_exemption_total_duty_egp: float = 0.0
    freight_status: Optional[str] = Field("MISSING", description="Freight status: ACTUAL, ESTIMATED, MISSING, or NOT_APPLICABLE")
    messages: List[SettlementMessage] = []
    supplier_refunds_open_count: int = 0
    supplier_refunds_summary: Optional[Dict[str, Any]] = None


# ==============================================================================
# CLO-01: Final Settlement Invoices Aggregation Schemas
# ==============================================================================

class CustomsDutyComponentSchema(BaseModel):
    component: str
    category: str
    amount_egp: float


class AggregatedInvoiceItemSchema(BaseModel):
    invoice_id: Optional[str] = None
    invoice_no: str
    invoice_date: Optional[str] = None
    party_type: str = Field("OTHER", description="SUPPLIER, CARRIER, CUSTOMS, INSURANCE, BROKER, TRANSPORT, DEMURRAGE, WAREHOUSE, OTHER")
    party_type_ar: str
    party_name: str
    category: str
    category_ar: str
    category_code: Optional[str] = None  # enum code when the source stores one (CLEARANCE_EXPENSE_CATEGORY)
    currency: Optional[str] = "EGP"
    exchange_rate: Optional[float] = 1.0
    amount_fc: float = 0.0
    amount_egp: Optional[float] = 0.0
    paid_amount_egp: float = 0.0
    remaining_amount_egp: Optional[float] = 0.0
    payment_status: str = Field("PAID", description="PAID, PARTIAL, UNPAID")
    payment_reference: Optional[str] = None
    withholding_tax_rate: float = 0.0
    withholding_tax_amount_egp: float = 0.0
    net_payable_egp: Optional[float] = 0.0
    source_module: str = Field("Manual", description="Source module or table name")
    notes: Optional[str] = None
    # ACC2-T03: Additive customs components breakdown
    components: List[CustomsDutyComponentSchema] = Field(default_factory=list, description="Customs components breakdown")
    missing_components: List[str] = Field(default_factory=list, description="Zero/unset customs component field names when components do not sum to amount_egp")
    components_difference_egp: float = Field(0.0, description="c_duty minus sum of entered customs components")
    actual_duty_source: Optional[str] = Field(None, description="Backend duty source on the underlying CustomsClearanceRecord (None for legacy unverified rows)")
    is_estimated: bool = Field(False, description="Whether this invoice line is an estimated accrual")
    payer: Optional[str] = Field(None, description="Importer, Buyer, Seller, or Exporter")
    is_seller_paid: Optional[bool] = Field(None, description="True when paid by the seller/exporter under the shipment Incoterm")
    provider_id: Optional[int] = None
    is_foreign: Optional[bool] = None
    wht_subject: Optional[bool] = None


class InvoicesPartySummary(BaseModel):
    party_type: str
    party_type_ar: str
    party_name: str
    invoices_count: int = 0
    total_egp: float = 0.0
    paid_egp: float = 0.0
    remaining_egp: float = 0.0
    net_payable_egp: float = 0.0


class InvoicesAggregationResponse(BaseModel):
    import_file_id: int
    import_file_code: str
    supplier_name: str
    currency: Optional[str] = None
    exchange_rate: float = 0.0
    total_invoices_count: int = 0
    total_amount_egp: Optional[float] = 0.0
    total_paid_egp: float = 0.0
    total_remaining_egp: Optional[float] = 0.0
    total_net_payable_egp: Optional[float] = 0.0
    total_withholding_tax_egp: float = 0.0
    settlement_readiness_percent: Optional[float] = 0.0
    fx_difference_egp: Optional[float] = None
    financial_settlement_status: str = "PENDING_SETTLEMENT"
    parties_summary: List[InvoicesPartySummary] = []
    invoices: List[AggregatedInvoiceItemSchema] = []
    unsettled_warnings: List[str] = []  # deprecated (Arabic text): render ``messages``
    freight_status: Optional[str] = Field("MISSING", description="Freight status: ACTUAL, ESTIMATED, MISSING, or NOT_APPLICABLE")
    messages: List[SettlementMessage] = []
    supplier_refunds_open_count: int = 0
    supplier_refunds_summary: Optional[Dict[str, Any]] = None


class ConfirmInvoicesSettlementRequest(BaseModel):
    import_file_id: int
    settled_by: Optional[str] = Field(None, description="Ignored: the acting user is recorded")
    settlement_notes: Optional[str] = None
    invoices_overrides: Optional[List[AggregatedInvoiceItemSchema]] = Field(
        None, description="Ignored: the server re-aggregates the invoices"
    )
    acknowledge_unpaid: bool = Field(
        False, description="Explicit acknowledgement when confirming with unpaid invoices (readiness < 100%)"
    )


class ConfirmInvoicesSettlementResponse(BaseModel):
    success: bool = True
    import_file_id: int
    import_file_code: str
    financial_settlement_status: str
    financial_settlement_date: str
    invoices_count: int
    total_settled_egp: float
    progress_percent: float
    current_stage: str
    current_module: str
    next_task_code: str
    next_task_title: str
    message: str


# ==============================================================================
# CLO-02: Actual Landed Cost Calculation & Variance Schemas
# ==============================================================================

class ActualLandedCostCategoryBreakdown(BaseModel):
    category: str
    category_ar: str
    estimated_egp: Optional[float] = None
    actual_egp: float = 0.0
    variance_egp: Optional[float] = None
    variance_pct: Optional[float] = None
    invoices_count: int = 0
    allocation_rule: str = "Value-Based"


class ActualLandedCostItemLine(BaseModel):
    line_no: int
    item_code: str
    item_name: str
    hs_code: str
    qty: float
    gross_weight_kg: float = 0.0
    cbm: float = 0.0
    fob_unit_egp: float = 0.0
    fob_total_egp: float = 0.0
    allocated_freight_egp: float = 0.0
    allocated_insurance_egp: float = 0.0
    allocated_customs_duty_egp: float = 0.0
    allocated_vat_egp: float = 0.0
    allocated_clearance_egp: float = 0.0
    allocated_inland_transport_egp: float = 0.0
    allocated_demurrage_egp: float = 0.0
    allocated_other_egp: float = 0.0
    total_allocated_expenses_egp: float = 0.0
    actual_total_landed_cost_egp: float = 0.0
    actual_unit_landed_cost_egp: float = 0.0
    actual_markup_factor: float = 1.0
    actual_markup_pct: float = 0.0
    estimated_unit_landed_cost_egp: Optional[float] = None
    unit_cost_variance_egp: Optional[float] = None
    unit_cost_variance_pct: Optional[float] = None
    item_variance_status: Optional[str] = "MATCHED" # "SAVING", "MATCHED", "INCREASED", "NO_ESTIMATE"


class ActualLandedCostCalculationRequest(BaseModel):
    allocation_preference: AllocationRule = Field("Value-Based", description="Value-Based, Weight-Based, Volume-Based, Equal")
    custom_category_allocation: Optional[Dict[str, str]] = None


class ActualLandedCostCalculationResponse(BaseModel):
    import_file_id: int
    import_file_code: str
    supplier_name: str
    currency: Optional[str] = None
    exchange_rate: float = 0.0
    incoterm: str = "FOB"
    fob_basis: str = "INVOICE"  # "INVOICE", "PO", "ESTIMATE"
    allocation_preference: str = "Value-Based"
    total_items_count: int = 0
    total_invoices_count: int = 0
    estimated_total_fob_egp: Optional[float] = None
    actual_total_fob_egp: Optional[float] = 0.0
    fob_variance_egp: Optional[float] = None
    fob_variance_pct: Optional[float] = None
    estimated_total_expenses_egp: Optional[float] = None
    actual_total_expenses_egp: Optional[float] = 0.0
    expenses_variance_egp: Optional[float] = None
    expenses_variance_pct: Optional[float] = None
    estimated_total_landed_cost_egp: Optional[float] = None
    actual_total_landed_cost_egp: Optional[float] = 0.0
    landed_variance_egp: Optional[float] = None
    landed_variance_pct: Optional[float] = None
    estimated_markup_factor: Optional[float] = None
    actual_markup_factor: Optional[float] = 1.0
    variance_status: str = "ON_BUDGET" # "UNDER_BUDGET", "ON_BUDGET", "OVER_BUDGET", "NO_ESTIMATE"
    variance_status_ar: str = "مطابق للميزانية التقديرية"
    categories_breakdown: List[ActualLandedCostCategoryBreakdown] = []
    items_breakdown: List[ActualLandedCostItemLine] = []
    executive_summary_ar: str = ""
    # Additive (phase 09): header landed cost minus the sum of the rounded item landed costs (not redistributed).
    reconciliation_difference_egp: float = 0.0
    freight_status: Optional[str] = Field("MISSING", description="Freight status: ACTUAL, ESTIMATED, MISSING, or NOT_APPLICABLE")
    messages: List[SettlementMessage] = []
    supplier_refunds_open_count: int = 0
    supplier_refunds_summary: Optional[Dict[str, Any]] = None


class ApproveActualLandedCostRequest(BaseModel):
    import_file_id: int
    version: Optional[int] = Field(None, description="Expected settlement version for optimistic locking")
    approved_by: Optional[str] = Field(None, description="Ignored: the acting user is recorded")
    allocation_preference: AllocationRule = Field("Value-Based", description="Value-Based, Weight-Based, Volume-Based, Equal")
    notes: Optional[str] = None
    custom_category_allocation: Optional[Dict[str, str]] = None


class ApproveActualLandedCostResponse(BaseModel):
    success: bool = True
    import_file_id: int
    import_file_code: str
    settlement_id: int
    settlement_code: str
    financial_settlement_status: str = "COST_ALLOCATED"
    actual_landed_cost_total_egp: float
    actual_landed_cost_markup_factor: float
    landed_variance_egp: Optional[float] = None
    landed_variance_pct: Optional[float] = None
    variance_status: str
    progress_percent: float
    current_stage: str
    current_module: str
    next_task_code: str
    next_task_title: str
    message: str


# ── Single Net FOB Valuation (Trello qJZNzixC) ─────────────────────────────────

class FobInvoiceValuationSchema(BaseModel):
    """One commercial invoice of the net FOB valuation (foreign amounts in the invoice currency)."""
    invoice_no: str
    invoice_date: Optional[date] = None
    currency: str
    gross_amount: float
    advance_deducted_amount: float = 0.0
    discount_amount: float = 0.0
    financing_markup_amount: float = 0.0
    net_fob_foreign: float
    payable_foreign: float
    anchored_foreign: float = 0.0
    anchor_rate: Optional[float] = None
    fallback_rate: float
    applied_rate: float
    net_fob_egp: float
    financing_markup_egp: float = 0.0
    payable_egp: float
    rate_source: str
    rate_date: Optional[date] = None
    customs_rate: Optional[float] = None
    customs_value_egp: Optional[float] = None


class MarkToMarketExposureSchema(BaseModel):
    """Open Account revaluation of the unsettled amount (unrealized; positive = loss). Never in the landed cost."""
    currency: str
    open_foreign: float
    booked_rate: float
    current_rate: float
    as_of: date
    unrealized_fx_egp: float


class FobValuationResponse(BaseModel):
    """The single source of truth for the goods value of an import file and the FX anchor applied to it."""
    import_file_id: int
    basis: str = Field(..., description="INVOICE, ESTIMATE or NONE")
    payment_term: Optional[str] = None
    fob_currency: Optional[str] = Field(None, description="null for a multi-currency file")
    fob_foreign_amount: Optional[float] = None
    fob_exchange_rate: Optional[float] = Field(None, description="Applied (anchored) accounting rate")
    fob_total_egp: float = 0.0
    financing_markup_amount: Optional[float] = None
    financing_markup_egp: float = 0.0
    discount_amount: Optional[float] = None
    payable_total_egp: float = 0.0
    rate_source: Optional[str] = None
    rate_date: Optional[date] = None
    declaration_date: Optional[date] = None
    customs_exchange_rate: Optional[float] = None
    customs_value_egp: Optional[float] = Field(None, description="Customs FOB base: net FOB x customs rate on the Form 46 date")
    unrealized_fx_egp: Optional[float] = None
    duplicates_ignored: List[str] = []
    lines: List[FobInvoiceValuationSchema] = []
    mark_to_market: List[MarkToMarketExposureSchema] = []
    messages: List[SettlementMessage] = []
    snapshot_at: Optional[datetime] = None


