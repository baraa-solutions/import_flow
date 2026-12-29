"""
Pydantic Schemas for Pre-Shipment Inspection (PSI) and Vendor Quality Rating
"""

from datetime import date, datetime
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field


class VendorQualityBase(BaseModel):
    vendor_id: Optional[int] = None
    vendor_name: str
    purchase_order_id: Optional[int] = None
    import_file_id: Optional[int] = None
    inspection_agency: str = Field(..., description="SGS, BUREAU_VERITAS, COTECNA, TUV, INTERTEK, INTERNAL_QA, OTHER")
    psi_certificate_number: Optional[str] = None
    inspection_date: Optional[date] = None
    psi_result: str = Field("PENDING", description="PENDING, PASSED, PASSED_WITH_CONDITIONS, FAILED, WAIVED")
    defects_count: int = Field(0, ge=0)
    critical_defects_count: int = Field(0, ge=0)
    inspection_certificate_file: Optional[str] = None
    quality_score: float = Field(100.0, ge=0.0, le=100.0)
    delivery_timeliness_score: float = Field(100.0, ge=0.0, le=100.0)
    documentation_accuracy_score: float = Field(100.0, ge=0.0, le=100.0)
    compliance_score: float = Field(100.0, ge=0.0, le=100.0)
    corrective_action_required: bool = False
    corrective_action_plan: Optional[str] = None
    inspector_notes: Optional[str] = None


class VendorQualityCreate(VendorQualityBase):
    assessment_code: Optional[str] = None


class VendorQualityUpdate(BaseModel):
    vendor_name: Optional[str] = None
    inspection_agency: Optional[str] = None
    psi_certificate_number: Optional[str] = None
    inspection_date: Optional[date] = None
    psi_result: Optional[str] = None
    defects_count: Optional[int] = None
    critical_defects_count: Optional[int] = None
    inspection_certificate_file: Optional[str] = None
    quality_score: Optional[float] = None
    delivery_timeliness_score: Optional[float] = None
    documentation_accuracy_score: Optional[float] = None
    compliance_score: Optional[float] = None
    corrective_action_required: Optional[bool] = None
    corrective_action_plan: Optional[str] = None
    inspector_notes: Optional[str] = None


class PsiCertificateUploadRequest(BaseModel):
    psi_certificate_number: str
    inspection_date: date
    psi_result: str = Field(..., description="PASSED, PASSED_WITH_CONDITIONS, FAILED, WAIVED")
    inspection_certificate_file: str
    defects_count: int = 0
    critical_defects_count: int = 0
    inspector_notes: Optional[str] = None


class VendorScorecardRadarOut(BaseModel):
    quality: float
    delivery_timeliness: float
    documentation_accuracy: float
    compliance: float
    overall_rating: float
    grade: str


class VendorQualityOut(VendorQualityBase):
    id: int
    assessment_code: str
    overall_vendor_rating: float
    rating_grade: str
    is_active: bool
    is_deleted: bool
    created_by_user_id: Optional[int] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class VendorQualityListOut(BaseModel):
    items: List[VendorQualityOut]
    total: int
    page: int
    size: int


class VendorHistoricalRankingItem(BaseModel):
    vendor_id: Optional[int] = None
    vendor_name: str
    inspections_count: int
    passed_count: int
    failed_count: int
    avg_quality_score: float
    avg_delivery_timeliness: float
    avg_documentation_accuracy: float
    avg_compliance: float
    avg_overall_rating: float
    current_grade: str


class VendorHistoricalRankingOut(BaseModel):
    rankings: List[VendorHistoricalRankingItem]
    total_vendors: int


# ==============================================================================
# Smart Inspection Decision Gate & Customs Precedents Schemas
# ==============================================================================

class InspectionGateItemInput(BaseModel):
    hs_code: str = Field(..., min_length=2)
    description: Optional[str] = None
    factory_name: Optional[str] = None
    brand_name: Optional[str] = None
    country_of_origin: Optional[str] = None
    industry: Optional[str] = None


class InspectionItemDecision(BaseModel):
    hs_code: str
    description: Optional[str] = None
    factory_name: Optional[str] = None
    brand_name: Optional[str] = None
    country_of_origin: Optional[str] = None
    requires_psi_regulatory: bool = False
    scope_status: str = Field(
        ...,
        description=(
            "NOT_REGULATED, IN_SCOPE, LEGACY_UNRESTRICTED, OUT_OF_SCOPE_HS, "
            "OUT_OF_SCOPE_FACTORY, MISSING_DECREE_43, NOT_WHITELISTED, EXPIRED_WHITE_LIST, EXPIRED_ISO"
        ),
    )
    requires_ilac: bool = False
    reason_ar: str
    reason_en: str


class InspectionGateEvaluateRequest(BaseModel):
    import_file_id: Optional[int] = None
    purchase_order_id: Optional[int] = None
    vendor_id: Optional[int] = None
    hs_code: Optional[str] = None
    country_of_origin: Optional[str] = None
    manufacturer_name: Optional[str] = None
    items: Optional[List[InspectionGateItemInput]] = None


class CustomsPrecedentItem(BaseModel):
    import_file_id: int
    import_file_code: str
    supplier_name: str
    hs_code: Optional[str] = None
    declaration_46_no: Optional[str] = None
    declaration_46_date: Optional[str] = None
    psi_agency: Optional[str] = None
    psi_certificate_number: Optional[str] = None
    psi_result: Optional[str] = None
    is_sample_drawn: bool = False
    sampling_record_no: Optional[str] = None
    sample_test_status: Optional[str] = None
    release_date: Optional[str] = None


class InspectionGateResult(BaseModel):
    decision: str = Field(
        ...,
        description="EXEMPT_NON_REGULATED, EXEMPT_WHITE_LIST, VALID_PRECEDENT_EXISTS, MANDATORY_PSI"
    )
    decision_badge: str = Field(
        ...,
        description="EXEMPT, WHITE_LIST, PRECEDENT, MANDATORY"
    )
    action: str = Field(
        ...,
        description="AUTO_SKIP, ALLOW_MANUFACTURER_CERT, AUTO_PASS_WITH_REF, REQUIRE_PSI_CERTIFICATE"
    )
    reason_ar: str
    reason_en: str
    import_file_id: Optional[int] = None
    import_file_code: Optional[str] = None
    purchase_order_id: Optional[int] = None
    po_number: Optional[str] = None
    supplier_id: Optional[int] = None
    supplier_name: Optional[str] = None
    is_decree_43: bool = False
    is_white_list: bool = False
    has_iso: bool = False
    is_iso_valid: bool = False
    iso_expiry: Optional[date] = None
    iso_status: Optional[str] = None
    iso_number: Optional[str] = None
    requires_ilac: bool = False
    item_decisions: List[InspectionItemDecision] = Field(default_factory=list)
    hs_codes: List[str] = []
    requires_psi_regulatory: bool = False
    regulatory_agency: Optional[str] = None
    regulatory_notes: Optional[str] = None
    precedent_found: bool = False
    precedent_details: Optional[CustomsPrecedentItem] = None
    precedents_count: int = 0
    alerts: List[dict] = []


class ApplyInspectionDecisionRequest(BaseModel):
    import_file_id: int
    purchase_order_id: Optional[int] = None
    decision: str
    action: str
    notes: Optional[str] = None


class ApplyInspectionDecisionResponse(BaseModel):
    success: bool
    message_ar: str
    message_en: str
    assessment_id: Optional[int] = None
    assessment_code: Optional[str] = None
    psi_result: str
    stage_updated: bool
