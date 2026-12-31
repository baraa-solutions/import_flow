from datetime import date, datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field
from modules.common.legacy_rows import LegacyRowTolerantModel, read_model


class BankForm4Create(BaseModel):
    import_file_id: int = Field(..., description="ID of the associated import file")
    import_file_code: Optional[str] = Field(None, description="Import file business code e.g. IMP-2026-0001")
    bank_id: Optional[int] = Field(None, description="External service provider ID for the bank")
    bank_name: str = Field(..., min_length=2, max_length=200, description="Executing Egyptian bank name")
    bank_branch: Optional[str] = Field(None, max_length=150)
    bank_officer_name: Optional[str] = Field(None, max_length=150)
    financing_mode: str = Field("CAD", description="Financing mode: CAD, LC, ADVANCE, OPEN_ACCOUNT")
    currency: str = Field("USD", description="Currency code: USD, EUR, EGP")
    fx_amount: float = Field(..., gt=0.0, description="FX financing amount (must be positive)")
    fx_allotment_status: str = Field("PENDING", description="FX allotment status: PENDING, ALLOTTED, TRANSFERRED")
    swift_reference: Optional[str] = Field(None, description="SWIFT reference or message transaction ID")
    form4_number: Optional[str] = Field(None, description="Official Bank Form 4 registered number")
    form4_issue_date: Optional[date] = None
    nafeza_transmission_status: str = Field("AWAITING_BANK", description="Nafeza transmission status: AWAITING_BANK, TRANSMITTED, VALUE_MISMATCH, ACCEPTED")
    bank_delay_days: int = Field(0, ge=0, description="Days delayed by bank")
    daily_financing_cost: float = Field(0.0, ge=0.0, description="Financing delay cost per day")
    total_financing_delay_cost: Optional[float] = Field(None, ge=0.0)
    notes: Optional[str] = None
    override_exception: bool = False
    exception_reason: Optional[str] = None


class BankForm4Update(BaseModel):
    version: Optional[int] = Field(None, ge=1, description="Expected record version for optimistic locking")
    bank_id: Optional[int] = None
    bank_name: Optional[str] = Field(None, min_length=2, max_length=200)
    bank_branch: Optional[str] = None
    bank_officer_name: Optional[str] = None
    financing_mode: Optional[str] = None
    currency: Optional[str] = None
    fx_amount: Optional[float] = Field(None, gt=0.0)
    fx_allotment_status: Optional[str] = None
    swift_reference: Optional[str] = None
    form4_number: Optional[str] = None
    form4_issue_date: Optional[date] = None
    nafeza_transmission_status: Optional[str] = None
    bank_delay_days: Optional[int] = Field(None, ge=0)
    daily_financing_cost: Optional[float] = Field(None, ge=0.0)
    total_financing_delay_cost: Optional[float] = Field(None, ge=0.0)
    notes: Optional[str] = None
    override_exception: bool = False
    exception_reason: Optional[str] = None


class DelayCostCalculation(BaseModel):
    version: Optional[int] = Field(None, ge=1, description="Expected record version for optimistic locking")
    bank_delay_days: Optional[int] = Field(None, ge=0, description="Number of delay days")
    daily_financing_cost: Optional[float] = Field(None, ge=0.0, description="Direct daily financing cost")
    annual_interest_rate: Optional[float] = Field(None, ge=0.0, description="Annual interest/financing rate percentage e.g. 15.0 for 15%")


class DelayCostCalculationResult(BaseModel):
    form4_id: int
    fx_amount: float
    currency: str
    bank_delay_days: int
    daily_financing_cost: float
    total_financing_delay_cost: float


class NafezaTransmissionUpdate(BaseModel):
    version: Optional[int] = Field(None, ge=1, description="Expected record version for optimistic locking")
    nafeza_transmission_status: str = Field(..., description="AWAITING_BANK, TRANSMITTED, VALUE_MISMATCH, ACCEPTED")
    form4_number: Optional[str] = None
    form4_issue_date: Optional[date] = None
    notes: Optional[str] = None
    override_exception: bool = False
    exception_reason: Optional[str] = None


class BankPackageChecklistItem(BaseModel):
    item_code: str
    label_en: str
    status: str
    document_id: Optional[int] = None
    current_version_id: Optional[int] = None
    current_version_number: Optional[int] = None
    sha256_hash: Optional[str] = None
    blocking_reason: Optional[str] = None
    w23_overall_status: Optional[str] = None


class BankPackageChecklistResponse(BaseModel):
    import_file_id: int
    import_file_code: str
    status: str
    is_complete: bool
    can_advance_form4: bool
    swift_compliant: bool
    missing_items: List[str] = []
    failed_items: List[str] = []
    blocking_reasons: List[str] = []
    package_fingerprint: str
    override_info: Optional[Dict[str, Any]] = None
    items: List[BankPackageChecklistItem] = []


class BankPackageOverrideRequest(BaseModel):
    reason: str = Field(..., min_length=1)
    notes: Optional[str] = None


class Form4AdvanceRequest(BaseModel):
    version: Optional[int] = Field(None, ge=1, description="Expected record version for optimistic locking")
    target_status: str = Field("TRANSMITTED", description="TRANSMITTED or ACCEPTED")
    form4_number: Optional[str] = None
    form4_issue_date: Optional[date] = None
    notes: Optional[str] = None
    override_exception: bool = False
    exception_reason: Optional[str] = None


class Form4ValueMatchSummary(BaseModel):
    import_file_id: int
    form4_amount: float = 0.0
    form4_currency: str = "USD"
    invoice_amount: float = 0.0
    invoice_currency: str = "USD"
    transfer_amount: float = 0.0
    transfer_gross_amount: float = 0.0
    transfer_net_amount: float = 0.0
    has_swift_record: bool = False
    currency_mismatch: bool = False
    invoice_vs_transfer_diff: float = 0.0
    invoice_vs_transfer_pct: float = 0.0
    variance_status: str = "Matched"
    invoice_matches_transfer: bool = True
    form4_matches_invoice: bool = True
    form4_matches_transfer: bool = True
    exception_approved: bool = False
    exception_approver: Optional[str] = None
    exception_reason: Optional[str] = None
    exception_date: Optional[date] = None
    status: str = "MATCHED"
    warnings: List[str] = []


class SupplierInvoiceSwiftExceptionSummary(BaseModel):
    exception_id: int
    invoice_id: int
    invoice_number: Optional[str] = None
    invoice_role: Optional[str] = None
    invoice_amount_fx: float
    swift_amount_fx: float
    difference_fx: float
    currency_code: str
    reason: str
    attachment_path: str
    invoice_created_by: str
    approved_by: str
    approved_at: Optional[datetime] = None
    alert_notification_id: Optional[int] = None


@read_model
class BankForm4Response(LegacyRowTolerantModel):
    form4_id: int
    import_file_id: int
    import_file_code: str
    bank_id: Optional[int] = None
    bank_name: str
    bank_branch: Optional[str] = None
    bank_officer_name: Optional[str] = None
    financing_mode: str
    currency: str
    fx_amount: float
    fx_allotment_status: str
    swift_reference: Optional[str] = None
    form4_number: Optional[str] = None
    form4_issue_date: Optional[date] = None
    nafeza_transmission_status: str
    bank_delay_days: int = 0
    daily_financing_cost: float = 0.0
    total_financing_delay_cost: float = 0.0
    notes: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    created_by: Optional[str] = None
    updated_by: Optional[str] = None
    is_active: bool = True
    version: int = 1
    timeline: Optional[Dict[str, Any]] = None
    sequence_findings: Optional[List[Dict[str, Any]]] = None
    value_match_summary: Optional[Form4ValueMatchSummary] = None
    supplier_invoice_swift_exceptions: List[SupplierInvoiceSwiftExceptionSummary] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)


class BankForm4ListResponse(BaseModel):
    total: int
    items: List[BankForm4Response]


# ── Batch 3 Stage 1 (PR-3A / D16): Form 4 Classification, Exemptions & FOC Warning ──

class Form4ExemptionRuleCreate(BaseModel):
    rule_code: str = Field(..., min_length=2, max_length=80)
    name_ar: str = Field(..., min_length=2, max_length=255)
    name_en: str = Field(..., min_length=2, max_length=255)
    description_ar: Optional[str] = None
    description_en: Optional[str] = None
    max_amount_usd: Optional[float] = Field(None, ge=0.0)
    window_months: Optional[int] = Field(None, ge=1)
    requires_original_shipment_link: bool = False
    requires_doc_attachment: bool = True
    requires_manager_approval: bool = True
    non_split_check: bool = False
    source_reference: Optional[str] = Field(None, max_length=500)
    effective_date: Optional[date] = None
    verification_status: str = Field("TEMPORARY")
    document_required_label: Optional[str] = Field(None, max_length=255)
    is_active: bool = True
    reason: Optional[str] = None


class Form4ExemptionRuleUpdate(BaseModel):
    name_ar: Optional[str] = Field(None, min_length=2, max_length=255)
    name_en: Optional[str] = Field(None, min_length=2, max_length=255)
    description_ar: Optional[str] = None
    description_en: Optional[str] = None
    max_amount_usd: Optional[float] = Field(None, ge=0.0)
    window_months: Optional[int] = Field(None, ge=1)
    requires_original_shipment_link: Optional[bool] = None
    requires_doc_attachment: Optional[bool] = None
    requires_manager_approval: Optional[bool] = None
    non_split_check: Optional[bool] = None
    source_reference: Optional[str] = Field(None, max_length=500)
    effective_date: Optional[date] = None
    verification_status: Optional[str] = None
    document_required_label: Optional[str] = Field(None, max_length=255)
    is_active: Optional[bool] = None
    version: Optional[int] = Field(None, ge=1)
    expected_version: Optional[int] = Field(None, ge=1)
    reason: Optional[str] = None


@read_model
class Form4ExemptionRuleResponse(LegacyRowTolerantModel):
    rule_id: int
    rule_code: str
    name_ar: str
    name_en: str
    description_ar: Optional[str] = None
    description_en: Optional[str] = None
    max_amount_usd: Optional[float] = None
    window_months: Optional[int] = None
    requires_original_shipment_link: bool = False
    requires_doc_attachment: bool = True
    requires_manager_approval: bool = True
    non_split_check: bool = False
    source_reference: Optional[str] = None
    effective_date: Optional[date] = None
    verification_status: str = "TEMPORARY"
    document_required_label: Optional[str] = None
    is_active: bool = True
    version: int = 1
    created_at: Optional[datetime] = None
    created_by: Optional[str] = None
    updated_at: Optional[datetime] = None
    updated_by: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class Form4ExemptionRuleListResponse(BaseModel):
    total: int
    items: List[Form4ExemptionRuleResponse]


class Form4ClassificationRequest(BaseModel):
    classification: str = Field(..., description="SUBJECT, EXEMPT, or EXCEPTED")
    rule_code: Optional[str] = Field(None, max_length=80)
    reason: Optional[str] = None
    original_import_file_id: Optional[int] = Field(None, gt=0)
    amount_usd: Optional[float] = Field(None, gt=0.0)


@read_model
class Form4ExemptionResponse(LegacyRowTolerantModel):
    exemption_id: int
    exemption_code: str
    import_file_id: int
    classification: str
    rule_code: Optional[str] = None
    original_import_file_id: Optional[int] = None
    amount_usd_snapshot: Optional[float] = None
    rolling_window_usd_snapshot: Optional[float] = None
    reason: str
    attachment_path: Optional[str] = None
    attachment_uploaded_by: Optional[str] = None
    status: str
    approved_by: Optional[str] = None
    approved_role: Optional[str] = None
    approved_at: Optional[datetime] = None
    rejection_reason: Optional[str] = None
    is_active: bool = True
    version: int = 1
    created_at: Optional[datetime] = None
    created_by: Optional[str] = None
    updated_at: Optional[datetime] = None
    updated_by: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class Form4ClassificationStatusResponse(BaseModel):
    import_file_id: int
    import_file_code: str
    form4_classification: Optional[str] = None
    form4_classification_enforced: bool = False
    form4_exemption_rule_code: Optional[str] = None
    form4_exception_reason: Optional[str] = None
    form4_classified_by: Optional[str] = None
    form4_classified_at: Optional[datetime] = None
    has_issued_form4: bool = False
    has_approved_exemption: bool = False
    clearance_gate_satisfied: bool = True
    active_exemption: Optional[Form4ExemptionResponse] = None
    exemptions: List[Form4ExemptionResponse] = Field(default_factory=list)


class Form4ExemptionApproveRequest(BaseModel):
    reason: Optional[str] = None
    version: Optional[int] = Field(None, ge=1)
    expected_version: Optional[int] = Field(None, ge=1)


class Form4ExemptionRejectRequest(BaseModel):
    reason: str = Field(..., min_length=5)
    version: Optional[int] = Field(None, ge=1)
    expected_version: Optional[int] = Field(None, ge=1)


class Form4ExemptionRevokeRequest(BaseModel):
    reason: str = Field(..., min_length=5)
    version: Optional[int] = Field(None, ge=1)
    expected_version: Optional[int] = Field(None, ge=1)


class Form4FocCheckResponse(BaseModel):
    import_file_id: int
    import_file_code: str
    warning_triggered: bool = False
    has_foc_lines: bool = False
    has_zero_value_invoice: bool = False
    has_customs_value_phrase: bool = False
    missing_customs_value_phrase: bool = False
    triggers: List[str] = Field(default_factory=list)
    notification_id: Optional[int] = None
    notification_created: bool = False
    blocking: bool = False


# ── Batch 3 Stage 2 (PR-3B / D17): Cairo Bank Holidays, SLA, Pauses & Pre-Send Attestation ──

class CairoBankHolidayCreate(BaseModel):
    holiday_date: date
    name_ar: str = Field(..., min_length=2, max_length=150)
    name_en: str = Field(..., min_length=2, max_length=150)
    source_reference: Optional[str] = Field(None, max_length=255)
    verification_status: str = Field("TEMPORARY")
    reason: Optional[str] = None


class CairoBankHolidayUpdate(BaseModel):
    holiday_date: Optional[date] = None
    name_ar: Optional[str] = Field(None, min_length=2, max_length=150)
    name_en: Optional[str] = Field(None, min_length=2, max_length=150)
    source_reference: Optional[str] = Field(None, max_length=255)
    verification_status: Optional[str] = None
    is_active: Optional[bool] = None
    version: Optional[int] = Field(None, ge=1, description="Expected record version for optimistic locking")
    reason: Optional[str] = None


@read_model
class CairoBankHolidayResponse(LegacyRowTolerantModel):
    holiday_id: int
    holiday_date: date
    name_ar: str
    name_en: str
    source_reference: Optional[str] = None
    verification_status: str = "TEMPORARY"
    is_active: bool = True
    version: int = 1
    created_at: Optional[datetime] = None
    created_by: Optional[str] = None
    updated_at: Optional[datetime] = None
    updated_by: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class CairoBankHolidayListResponse(BaseModel):
    total: int
    items: List[CairoBankHolidayResponse]


class Form4SlaPauseCreate(BaseModel):
    pause_start_date: date
    pause_end_date: Optional[date] = None
    reason: str = Field(..., min_length=1)
    bank_doc_id: Optional[int] = Field(None, gt=0)
    form4_id: Optional[int] = Field(None, gt=0)


class Form4SlaPauseResume(BaseModel):
    pause_end_date: Optional[date] = None
    version: Optional[int] = Field(None, ge=1, description="Expected record version for optimistic locking")


@read_model
class Form4SlaPauseResponse(LegacyRowTolerantModel):
    pause_id: int
    import_file_id: int
    bank_doc_id: Optional[int] = None
    form4_id: Optional[int] = None
    pause_start_date: date
    pause_end_date: Optional[date] = None
    reason: str
    created_by: Optional[str] = None
    resumed_by: Optional[str] = None
    resumed_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    updated_by: Optional[str] = None
    is_active: bool = True
    is_open: bool = False
    version: int = 1

    model_config = ConfigDict(from_attributes=True)


class Form4SlaPauseListResponse(BaseModel):
    total: int
    items: List[Form4SlaPauseResponse]


class Form4SlaStatusResponse(BaseModel):
    import_file_id: int
    import_file_code: str
    status: str
    submitted_date: Optional[date] = None
    submitted_source: Optional[str] = None
    completed_date: Optional[date] = None
    completed_source: Optional[str] = None
    is_completed: bool = False
    sla_business_days: int = 4
    gross_business_days: int = 0
    paused_business_days: int = 0
    net_elapsed_days: int = 0
    is_breached: bool = False
    open_pause_count: int = 0
    pauses: List[Form4SlaPauseResponse] = Field(default_factory=list)


class Form4SlaAlertItem(BaseModel):
    import_file_id: int
    import_file_code: str
    submitted_date: str
    net_elapsed_days: int
    sla_business_days: int
    notification_id: int
    notification_created: bool


class Form4SlaAlertSweepResponse(BaseModel):
    checked_count: int
    breached_count: int
    alerts_created: int
    skipped_duplicate_count: int
    breached_files: List[Form4SlaAlertItem] = Field(default_factory=list)


class Form4PreSendAttestationRequest(BaseModel):
    paper_vs_nafeza_confirmed: bool = False
    bank_doc_id: Optional[int] = Field(None, gt=0)
    form4_id: Optional[int] = Field(None, gt=0)
    notes: Optional[str] = None


@read_model
class Form4PreSendAttestationResponse(LegacyRowTolerantModel):
    attestation_id: int
    import_file_id: int
    bank_doc_id: Optional[int] = None
    form4_id: Optional[int] = None
    operator_username: str
    attested_at: datetime
    paper_vs_nafeza_confirmed: bool = True
    package_fingerprint: str
    live_package_fingerprint: Optional[str] = None
    file_fingerprints_json: Dict[str, Any] = Field(default_factory=dict)
    status: str = "ACTIVE"
    is_valid: bool = False
    invalidated_dynamically: bool = False
    invalidated_at: Optional[datetime] = None
    invalidated_reason: Optional[str] = None
    notes: Optional[str] = None
    is_active: bool = True
    created_at: Optional[datetime] = None
    created_by: Optional[str] = None
    updated_at: Optional[datetime] = None
    updated_by: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class Form4PreSendAttestationStatusResponse(BaseModel):
    import_file_id: int
    import_file_code: str
    live_package_fingerprint: str
    is_matched: bool
    has_valid_attestation: bool
    attestation: Optional[Form4PreSendAttestationResponse] = None


class Form4PreSendMatchResponse(BaseModel):
    import_file_id: int
    import_file_code: str
    form4_classification_enforced: bool = False
    is_matched: bool
    can_attest: bool
    can_send_to_bank: bool
    swift_exception_authorized: bool = False
    package_fingerprint: str
    nafeza_snapshot: Dict[str, Any] = Field(default_factory=dict)
    attachments_snapshot: Dict[str, Any] = Field(default_factory=dict)
    swift_snapshot: Dict[str, Any] = Field(default_factory=dict)
    value_match_summary: Optional[Form4ValueMatchSummary] = None
    discrepancies: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    active_attestation: Optional[Form4PreSendAttestationResponse] = None
