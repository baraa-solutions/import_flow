"""Pydantic v2 schemas for DEC-EXT-06/07 Stage 2 supplier invoices (PR-1B)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

InvoiceRole = Literal["PROFORMA", "COMMERCIAL", "FINAL", "CREDIT_NOTE", "DEBIT_NOTE"]
DataCompleteness = Literal["FULL_LINES", "LEGACY_HEADER_ONLY", "HEADER_DRAFT"]
ApprovalStatus = Literal["DRAFT", "NEEDS_REVIEW", "APPROVED", "SUPERSEDED", "CANCELLED"]
ShortfallResolutionType = Literal["REFUND", "SECOND_SHIPMENT"]
LineKind = Literal["GOODS", "SAMPLE", "FREE_OF_CHARGE", "CHARGE", "DISCOUNT", "OTHER"]
ChargeType = Literal[
    "FREIGHT",
    "INSURANCE",
    "PACKING",
    "HANDLING",
    "SURCHARGE",
    "FINANCING_FEE",
    "DISCOUNT",
    "ADVANCE_DEDUCTION",
    "OTHER",
]
AllocationStatus = Literal["PROPOSED", "CONFIRMED", "REVERSED"]
PreferentialStatus = Literal["PREFERENTIAL", "NON_PREFERENTIAL", "UNDETERMINED"]


def _strip_optional(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


def _strip_required(value: str, field_name: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{field_name} cannot be empty")
    return cleaned


# ── Invoice Lines ────────────────────────────────────────────────────────────


class SupplierInvoiceLineCreate(BaseModel):
    line_no: int = Field(..., ge=1)
    line_kind: LineKind = "GOODS"
    master_item_id: Optional[int] = Field(default=None, gt=0)
    catalog_id: Optional[int] = Field(default=None, gt=0)
    supplier_item_code_raw: Optional[str] = Field(default=None, max_length=100)
    description_en: Optional[str] = None
    description_ar: Optional[str] = None
    hs_code: Optional[str] = Field(default=None, max_length=30)
    origin_country_code: Optional[str] = Field(default=None, max_length=10)
    is_preferential_origin: Optional[bool] = None
    preferential_status: Optional[PreferentialStatus] = None
    preferential_agreement_code: Optional[str] = Field(default=None, max_length=50)
    brand_name: Optional[str] = Field(default=None, max_length=150)
    factory_name: Optional[str] = Field(default=None, max_length=200)
    quantity: Decimal = Field(..., ge=0, max_digits=14, decimal_places=4)
    uom_code: str = Field(..., min_length=1, max_length=30)
    unit_price_fx: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=4)
    price_basis_uom_code: Optional[str] = Field(default=None, max_length=30)
    line_total_fx: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    customs_unit_price_fx: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=4)
    is_free_of_charge: bool = False
    color_label: Optional[str] = Field(default=None, max_length=100)
    lot_number: Optional[str] = Field(default=None, max_length=100)
    dye_lot_number: Optional[str] = Field(default=None, max_length=100)
    source_page: Optional[int] = Field(default=None, ge=1)
    source_cell_ref: Optional[str] = Field(default=None, max_length=50)

    @field_validator("uom_code")
    @classmethod
    def _clean_uom(cls, value: str) -> str:
        return _strip_required(value, "uom_code").upper()

    @field_validator("price_basis_uom_code")
    @classmethod
    def _clean_basis_uom(cls, value: Optional[str]) -> Optional[str]:
        cleaned = _strip_optional(value)
        return cleaned.upper() if cleaned else None

    @model_validator(mode="after")
    def _validate_goods_quantity(self) -> "SupplierInvoiceLineCreate":
        if self.line_kind == "GOODS" and not self.is_free_of_charge and self.quantity <= 0:
            raise ValueError("quantity must be greater than 0 for GOODS lines")
        return self


class SupplierInvoiceLineUpdate(BaseModel):
    line_no: Optional[int] = Field(default=None, ge=1)
    line_kind: Optional[LineKind] = None
    master_item_id: Optional[int] = Field(default=None, gt=0)
    catalog_id: Optional[int] = Field(default=None, gt=0)
    supplier_item_code_raw: Optional[str] = Field(default=None, max_length=100)
    description_en: Optional[str] = None
    description_ar: Optional[str] = None
    hs_code: Optional[str] = Field(default=None, max_length=30)
    origin_country_code: Optional[str] = Field(default=None, max_length=10)
    is_preferential_origin: Optional[bool] = None
    preferential_status: Optional[PreferentialStatus] = None
    preferential_agreement_code: Optional[str] = Field(default=None, max_length=50)
    brand_name: Optional[str] = Field(default=None, max_length=150)
    factory_name: Optional[str] = Field(default=None, max_length=200)
    quantity: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=4)
    uom_code: Optional[str] = Field(default=None, min_length=1, max_length=30)
    unit_price_fx: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=4)
    price_basis_uom_code: Optional[str] = Field(default=None, max_length=30)
    line_total_fx: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    customs_unit_price_fx: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=4)
    is_free_of_charge: Optional[bool] = None
    color_label: Optional[str] = Field(default=None, max_length=100)
    lot_number: Optional[str] = Field(default=None, max_length=100)
    dye_lot_number: Optional[str] = Field(default=None, max_length=100)
    source_page: Optional[int] = Field(default=None, ge=1)
    source_cell_ref: Optional[str] = Field(default=None, max_length=50)

    @field_validator("uom_code")
    @classmethod
    def _clean_uom_opt(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        return _strip_required(value, "uom_code").upper()

    @model_validator(mode="after")
    def _reject_explicit_nulls(self) -> "SupplierInvoiceLineUpdate":
        for field in ("line_no", "line_kind", "quantity", "uom_code", "is_free_of_charge"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class SupplierInvoiceLineResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    invoice_line_id: int
    invoice_id: int
    line_no: int
    line_kind: LineKind
    master_item_id: Optional[int] = None
    catalog_id: Optional[int] = None
    supplier_item_code_raw: Optional[str] = None
    description_en: Optional[str] = None
    description_ar: Optional[str] = None
    hs_code: Optional[str] = None
    origin_country_code: Optional[str] = None
    is_preferential_origin: Optional[bool] = None
    preferential_status: Optional[PreferentialStatus] = None
    effective_preferential_status: PreferentialStatus = "UNDETERMINED"
    preferential_agreement_code: Optional[str] = None
    brand_name: Optional[str] = None
    factory_name: Optional[str] = None
    inspection_requirement: Optional[str] = None
    inspection_reason: Optional[str] = None
    quantity: Decimal
    uom_code: str
    unit_price_fx: Optional[Decimal] = None
    price_basis_uom_code: Optional[str] = None
    line_total_fx: Optional[Decimal] = None
    customs_unit_price_fx: Optional[Decimal] = None
    is_free_of_charge: bool
    color_label: Optional[str] = None
    lot_number: Optional[str] = None
    dye_lot_number: Optional[str] = None
    source_page: Optional[int] = None
    source_cell_ref: Optional[str] = None
    created_at: datetime
    created_by: Optional[str] = None
    updated_at: datetime
    updated_by: Optional[str] = None

    @model_validator(mode="after")
    def _derive_effective_pref_status(self) -> "SupplierInvoiceLineResponse":
        if self.preferential_status is not None:
            self.effective_preferential_status = self.preferential_status
        elif self.is_preferential_origin is True:
            self.effective_preferential_status = "PREFERENTIAL"
        elif self.is_preferential_origin is False:
            self.effective_preferential_status = "NON_PREFERENTIAL"
        else:
            self.effective_preferential_status = "UNDETERMINED"
        return self


# ── Invoice Charges ──────────────────────────────────────────────────────────


class SupplierInvoiceChargeCreate(BaseModel):
    charge_type: ChargeType
    description: Optional[str] = Field(default=None, max_length=300)
    amount_fx: Decimal = Field(..., ge=0, max_digits=14, decimal_places=2)
    is_included_in_goods_value: bool = False
    affects_customs_base: bool = True
    allocation_method: Optional[str] = Field(default=None, max_length=30)
    notes: Optional[str] = None

    @model_validator(mode="after")
    def _advance_deduction_never_affects_customs(self) -> "SupplierInvoiceChargeCreate":
        if self.charge_type == "ADVANCE_DEDUCTION":
            self.affects_customs_base = False
        return self


class SupplierInvoiceChargeUpdate(BaseModel):
    charge_type: Optional[ChargeType] = None
    description: Optional[str] = Field(default=None, max_length=300)
    amount_fx: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    is_included_in_goods_value: Optional[bool] = None
    affects_customs_base: Optional[bool] = None
    allocation_method: Optional[str] = Field(default=None, max_length=30)
    notes: Optional[str] = None

    @model_validator(mode="after")
    def _reject_explicit_nulls(self) -> "SupplierInvoiceChargeUpdate":
        for field in (
            "charge_type",
            "amount_fx",
            "is_included_in_goods_value",
            "affects_customs_base",
        ):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        if self.charge_type == "ADVANCE_DEDUCTION":
            self.affects_customs_base = False
        return self


class SupplierInvoiceChargeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    charge_id: int
    invoice_id: int
    charge_type: ChargeType
    description: Optional[str] = None
    amount_fx: Decimal
    is_included_in_goods_value: bool
    affects_customs_base: bool
    allocation_method: Optional[str] = None
    notes: Optional[str] = None
    created_at: datetime
    created_by: Optional[str] = None
    updated_at: datetime
    updated_by: Optional[str] = None


# ── PO Line Invoice Allocations ──────────────────────────────────────────────


class PoLineInvoiceAllocationCreate(BaseModel):
    po_id: int = Field(..., gt=0)
    po_line_item_id: int = Field(..., gt=0)
    invoice_line_id: int = Field(..., gt=0)
    allocated_qty: Decimal = Field(..., gt=0, max_digits=14, decimal_places=4)
    allocated_uom_code: str = Field(..., min_length=1, max_length=30)
    conversion_factor_to_po_uom: Decimal = Field(default=Decimal("1"), gt=0, max_digits=14, decimal_places=6)
    allocated_amount_fx: Optional[Decimal] = Field(default=None, max_digits=14, decimal_places=2)
    allocation_status: AllocationStatus = "PROPOSED"

    @field_validator("allocated_uom_code")
    @classmethod
    def _clean_alloc_uom(cls, value: str) -> str:
        return _strip_required(value, "allocated_uom_code").upper()


class PoLineInvoiceAllocationUpdate(BaseModel):
    allocated_qty: Optional[Decimal] = Field(default=None, gt=0, max_digits=14, decimal_places=4)
    allocated_uom_code: Optional[str] = Field(default=None, min_length=1, max_length=30)
    conversion_factor_to_po_uom: Optional[Decimal] = Field(default=None, gt=0, max_digits=14, decimal_places=6)
    allocated_amount_fx: Optional[Decimal] = Field(default=None, max_digits=14, decimal_places=2)
    allocation_status: Optional[AllocationStatus] = None

    @field_validator("allocated_uom_code")
    @classmethod
    def _clean_alloc_uom_opt(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        return _strip_required(value, "allocated_uom_code").upper()

    @model_validator(mode="after")
    def _reject_explicit_nulls(self) -> "PoLineInvoiceAllocationUpdate":
        for field in (
            "allocated_qty",
            "allocated_uom_code",
            "conversion_factor_to_po_uom",
            "allocation_status",
        ):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class PoLineInvoiceAllocationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    allocation_id: int
    po_id: int
    po_line_item_id: int
    invoice_line_id: int
    allocated_qty: Decimal
    allocated_uom_code: str
    conversion_factor_to_po_uom: Decimal
    allocated_amount_fx: Optional[Decimal] = None
    allocation_status: AllocationStatus
    created_at: datetime
    created_by: Optional[str] = None
    updated_at: datetime
    updated_by: Optional[str] = None


# ── SWIFT Exceptions ─────────────────────────────────────────────────────────


class SwiftOverrideRequest(BaseModel):
    reason: str = Field(..., min_length=1)
    attachment_path: str = Field(..., min_length=1, max_length=500)

    @field_validator("reason", "attachment_path")
    @classmethod
    def _strip_required_override(cls, value: str, info) -> str:
        return _strip_required(value, info.field_name)


class SupplierInvoiceSwiftExceptionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    exception_id: int
    invoice_id: int
    import_file_id: Optional[int] = None
    invoice_amount_fx: Decimal
    swift_amount_fx: Decimal
    difference_fx: Decimal
    currency_code: str
    reason: str
    attachment_path: str
    invoice_created_by: str
    approved_by: str
    approved_at: datetime
    alert_notification_id: Optional[int] = None
    is_active: bool
    created_at: datetime
    created_by: Optional[str] = None


# ── Supplier Invoices ────────────────────────────────────────────────────────


class SupplierInvoiceCreate(BaseModel):
    document_id: Optional[int] = Field(default=None, gt=0)
    source_version_id: Optional[int] = Field(default=None, gt=0)
    supplier_id: int = Field(..., gt=0)
    beneficiary_supplier_id: Optional[int] = Field(default=None, gt=0)
    import_file_id: Optional[int] = Field(default=None, gt=0)
    invoice_role: InvoiceRole
    invoice_number: str = Field(..., min_length=1, max_length=100)
    parent_proforma_invoice_id: Optional[int] = Field(default=None, gt=0)
    invoice_date: Optional[date] = None
    agreement_date: Optional[date] = None
    currency_code: str = Field(..., min_length=3, max_length=3)
    incoterm_code: Optional[str] = Field(default=None, max_length=10)
    printed_total_fx: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=2, description="Printed net to pay, inclusive of origin taxes and after advance deduction.")
    advance_deducted_fx: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    customs_total_fx: Optional[Decimal] = Field(default=None, max_digits=14, decimal_places=2)
    data_completeness: DataCompleteness = "FULL_LINES"
    acid_number_printed: Optional[str] = Field(default=None, max_length=50)
    variance_reason_code: Optional[str] = Field(default=None, max_length=50)
    variance_reason_notes: Optional[str] = None
    procurement_request_ref: Optional[str] = Field(default=None, max_length=150)
    correspondence_attachment_path: Optional[str] = Field(default=None, max_length=500)
    shortfall_resolution_type: Optional[ShortfallResolutionType] = None
    lines: List[SupplierInvoiceLineCreate] = Field(default_factory=list)
    charges: List[SupplierInvoiceChargeCreate] = Field(default_factory=list)

    @field_validator("invoice_number")
    @classmethod
    def _clean_number(cls, value: str) -> str:
        return _strip_required(value, "invoice_number")

    @field_validator("currency_code")
    @classmethod
    def _clean_ccy(cls, value: str) -> str:
        return _strip_required(value, "currency_code").upper()

    @field_validator(
        "incoterm_code",
        "acid_number_printed",
        "variance_reason_code",
        "variance_reason_notes",
        "procurement_request_ref",
        "correspondence_attachment_path",
    )
    @classmethod
    def _clean_opt(cls, value: Optional[str]) -> Optional[str]:
        return _strip_optional(value)


class SupplierInvoiceUpdate(BaseModel):
    document_id: Optional[int] = Field(default=None, gt=0)
    source_version_id: Optional[int] = Field(default=None, gt=0)
    beneficiary_supplier_id: Optional[int] = Field(default=None, gt=0)
    import_file_id: Optional[int] = Field(default=None, gt=0)
    invoice_role: Optional[InvoiceRole] = None
    invoice_number: Optional[str] = Field(default=None, min_length=1, max_length=100)
    parent_proforma_invoice_id: Optional[int] = Field(default=None, gt=0)
    invoice_date: Optional[date] = None
    agreement_date: Optional[date] = None
    currency_code: Optional[str] = Field(default=None, min_length=3, max_length=3)
    incoterm_code: Optional[str] = Field(default=None, max_length=10)
    printed_total_fx: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=2, description="Printed net to pay, inclusive of origin taxes and after advance deduction.")
    advance_deducted_fx: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    customs_total_fx: Optional[Decimal] = Field(default=None, max_digits=14, decimal_places=2)
    data_completeness: Optional[DataCompleteness] = None
    acid_number_printed: Optional[str] = Field(default=None, max_length=50)
    variance_reason_code: Optional[str] = Field(default=None, max_length=50)
    variance_reason_notes: Optional[str] = None
    procurement_request_ref: Optional[str] = Field(default=None, max_length=150)
    correspondence_attachment_path: Optional[str] = Field(default=None, max_length=500)
    shortfall_resolution_type: Optional[ShortfallResolutionType] = None
    expected_version: Optional[int] = Field(default=None, ge=1)

    @field_validator("invoice_number")
    @classmethod
    def _clean_num_opt(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        return _strip_required(value, "invoice_number")

    @field_validator("currency_code")
    @classmethod
    def _clean_ccy_opt(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        return _strip_required(value, "currency_code").upper()

    @field_validator(
        "incoterm_code",
        "acid_number_printed",
        "variance_reason_code",
        "variance_reason_notes",
        "procurement_request_ref",
        "correspondence_attachment_path",
    )
    @classmethod
    def _clean_opt(cls, value: Optional[str]) -> Optional[str]:
        return _strip_optional(value)

    @model_validator(mode="after")
    def _reject_explicit_nulls(self) -> "SupplierInvoiceUpdate":
        for field in (
            "invoice_role",
            "invoice_number",
            "currency_code",
            "data_completeness",
        ):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class SupplierInvoiceReviseRequest(BaseModel):
    invoice_date: Optional[date] = None
    agreement_date: Optional[date] = None
    incoterm_code: Optional[str] = Field(default=None, max_length=10)
    printed_total_fx: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=2, description="Printed net to pay, inclusive of origin taxes and after advance deduction.")
    advance_deducted_fx: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    customs_total_fx: Optional[Decimal] = Field(default=None, max_digits=14, decimal_places=2)
    variance_reason_code: Optional[str] = Field(default=None, max_length=50)
    variance_reason_notes: Optional[str] = None
    procurement_request_ref: Optional[str] = Field(default=None, max_length=150)
    correspondence_attachment_path: Optional[str] = Field(default=None, max_length=500)
    shortfall_resolution_type: Optional[ShortfallResolutionType] = None
    lines: Optional[List[SupplierInvoiceLineCreate]] = None
    charges: Optional[List[SupplierInvoiceChargeCreate]] = None


class SpawnShortfallShipmentRequest(BaseModel):
    invoice_number: str = Field(..., min_length=1, max_length=100)
    import_file_id: Optional[int] = Field(default=None, gt=0)
    invoice_date: Optional[date] = None
    incoterm_code: Optional[str] = Field(default=None, max_length=10)
    variance_reason_notes: Optional[str] = None
    lines: List[SupplierInvoiceLineCreate] = Field(default_factory=list)
    charges: List[SupplierInvoiceChargeCreate] = Field(default_factory=list)

    @field_validator("invoice_number")
    @classmethod
    def _clean_num(cls, value: str) -> str:
        return _strip_required(value, "invoice_number")


class SupplierInvoiceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    invoice_id: int
    document_id: Optional[int] = None
    source_version_id: Optional[int] = None
    supplier_id: int
    beneficiary_supplier_id: Optional[int] = None
    import_file_id: Optional[int] = None
    invoice_role: InvoiceRole
    invoice_number: str
    normalized_invoice_number: str
    revision_no: int
    supersedes_invoice_id: Optional[int] = None
    parent_proforma_invoice_id: Optional[int] = None
    invoice_date: Optional[date] = None
    agreement_date: Optional[date] = None
    currency_code: str
    incoterm_code: Optional[str] = None
    subtotal_goods_fx: Decimal
    total_charges_fx: Decimal
    total_discounts_fx: Decimal
    financing_markup_fx: Decimal
    advance_deducted_fx: Decimal = Decimal("0")
    printed_total_fx: Optional[Decimal] = None
    computed_total_fx: Decimal
    customs_total_fx: Optional[Decimal] = None
    net_due_after_advance_fx: Decimal = Decimal("0")
    data_completeness: DataCompleteness
    approval_status: ApprovalStatus
    approved_at: Optional[datetime] = None
    approved_by: Optional[str] = None
    acid_number_printed: Optional[str] = None
    variance_reason_code: Optional[str] = None
    variance_reason_notes: Optional[str] = None
    procurement_request_ref: Optional[str] = None
    correspondence_attachment_path: Optional[str] = None
    shortfall_resolution_type: Optional[ShortfallResolutionType] = None
    missing_doc_flag: bool
    is_legacy_backfill: bool
    warnings: List[str] = Field(default_factory=list)
    linked_swift_total_fx: Optional[Decimal] = None
    created_refund_code: Optional[str] = None
    version: int
    is_active: bool
    created_at: datetime
    created_by: Optional[str] = None
    updated_at: datetime
    updated_by: Optional[str] = None
    lines: List[SupplierInvoiceLineResponse] = Field(default_factory=list)
    charges: List[SupplierInvoiceChargeResponse] = Field(default_factory=list)
    swift_exceptions: List[SupplierInvoiceSwiftExceptionResponse] = Field(default_factory=list)

    @model_validator(mode="after")
    def _derive_net_due_after_advance(self) -> "SupplierInvoiceResponse":
        if "net_due_after_advance_fx" not in self.model_fields_set:
            from .validators import round_money

            net_due = round_money(self.computed_total_fx or Decimal("0")) - round_money(
                self.advance_deducted_fx or Decimal("0")
            )
            self.net_due_after_advance_fx = max(net_due, Decimal("0.00"))
        return self


class SupplierInvoiceListResponse(BaseModel):
    items: List[SupplierInvoiceResponse]
    total: int


# ── Open-Balances Aging Report ───────────────────────────────────────────────


class OpenBalanceAgingItem(BaseModel):
    invoice_id: int
    invoice_number: str
    invoice_role: InvoiceRole
    supplier_id: int
    import_file_id: Optional[int] = None
    currency_code: str
    invoice_amount_fx: Decimal
    linked_swift_total_fx: Decimal
    open_mismatch_fx: Decimal
    first_mismatch_date: date
    days_open: int
    bucket: Literal["0_30", "31_60", "61_90", "90_PLUS"]
    has_active_override: bool
    alert_persistent: bool = True
    alert_notification_id: Optional[int] = None


class OpenBalanceAgingResponse(BaseModel):
    as_of_date: date
    total_open_invoices: int
    bucket_counts: Dict[str, int]
    bucket_totals_by_currency: Dict[str, Dict[str, Decimal]]
    items: List[OpenBalanceAgingItem]


# ── Legacy Backfill Dry-Run Report ───────────────────────────────────────────


class LegacyBackfillEntry(BaseModel):
    import_file_id: int
    import_file_code: str
    supplier_id: Optional[int] = None
    raw_invoice_no: Optional[str] = None
    normalized_invoice_no: Optional[str] = None
    classified_role: str
    classification: Literal[
        "CANDIDATE_HEADER_ONLY",
        "PROFORMA_SUSPECT",
        "DUPLICATE_SUSPECT",
        "DATE_KEY_CONFLICT",
        "INVALID_ENTRY",
    ]
    data_completeness: str = "LEGACY_HEADER_ONLY"
    is_legacy_backfill: bool = True
    amount: Optional[Any] = None
    currency: Optional[str] = None
    date_raw: Optional[Any] = None
    invoice_date_raw: Optional[Any] = None
    reasons: List[str] = Field(default_factory=list)


class LegacyBackfillDryRunResponse(BaseModel):
    read_only: bool = True
    total_import_files_scanned: int
    total_entries_scanned: int
    classification_counts: Dict[str, int]
    entries: List[LegacyBackfillEntry]
