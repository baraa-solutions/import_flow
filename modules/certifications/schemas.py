"""
Company Certifications & Trademarks Schemas (Pydantic v2).
"""
from datetime import date, datetime
from typing import Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator


class CompanyCertificationsBase(BaseModel):
    # ISO 9001 Unified Fields
    iso_is_active: bool = Field(default=False, description="Whether ISO 9001 certificate is active")
    iso_cert_number: Optional[str] = Field(default=None, max_length=100, description="ISO certificate number")
    iso_issuing_body: Optional[str] = Field(default=None, max_length=200, description="Accredited issuing body")
    iso_issue_date: Optional[date] = Field(default=None, description="ISO issuance date")
    iso_expiry_date: Optional[date] = Field(default=None, description="ISO expiration date (primary engine)")
    iso_document_url: Optional[str] = Field(default=None, max_length=500, description="Archived document URL or file path")

    # WIPO Madrid Monitor Fields
    wipo_is_active: bool = Field(default=False, description="Whether WIPO Madrid trademark is active")
    wipo_reg_no: Optional[str] = Field(default=None, max_length=100, description="WIPO international registration number")
    wipo_expiry_date: Optional[date] = Field(default=None, description="WIPO registration expiry date")
    wipo_document_url: Optional[str] = Field(default=None, max_length=500, description="WIPO document URL or certificate")

    # EUIPO Fields
    euipo_is_active: bool = Field(default=False, description="Whether EUIPO trademark is active")
    euipo_reg_no: Optional[str] = Field(default=None, max_length=100, description="EUIPO trademark registration number")
    euipo_expiry_date: Optional[date] = Field(default=None, description="EUIPO trademark expiry date")
    euipo_document_url: Optional[str] = Field(default=None, max_length=500, description="EUIPO document URL or certificate")

    # Global Brand Database Fields
    global_brand_is_active: bool = Field(default=False, description="Whether Global Brand entry is active")
    global_brand_ref: Optional[str] = Field(default=None, max_length=100, description="Global Brand Database reference")
    brand_expiry_date: Optional[date] = Field(default=None, description="Brand registration expiry date")
    brand_document_url: Optional[str] = Field(default=None, max_length=500, description="Brand document URL or certificate")


class CompanyCertificationsCreate(CompanyCertificationsBase):
    company_id: Optional[int] = Field(default=None, description="Target company ID")


class CompanyCertificationsUpdate(BaseModel):
    # ISO 9001
    iso_is_active: Optional[bool] = None
    iso_cert_number: Optional[str] = None
    iso_issuing_body: Optional[str] = None
    iso_issue_date: Optional[date] = None
    iso_expiry_date: Optional[date] = None
    iso_document_url: Optional[str] = None

    # WIPO
    wipo_is_active: Optional[bool] = None
    wipo_reg_no: Optional[str] = None
    wipo_expiry_date: Optional[date] = None
    wipo_document_url: Optional[str] = None

    # EUIPO
    euipo_is_active: Optional[bool] = None
    euipo_reg_no: Optional[str] = None
    euipo_expiry_date: Optional[date] = None
    euipo_document_url: Optional[str] = None

    # Global Brand
    global_brand_is_active: Optional[bool] = None
    global_brand_ref: Optional[str] = None
    brand_expiry_date: Optional[date] = None
    brand_document_url: Optional[str] = None
    version: Optional[int] = Field(default=None, ge=1)


class CompanyCertificationsResponse(CompanyCertificationsBase):
    id: int
    company_id: int
    version: int = 1
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    created_by: Optional[str] = None
    updated_by: Optional[str] = None

    # Computed Decree 43 Validity Engine Fields
    effective_decree_43_expiry: Optional[date] = Field(
        default=None,
        description="Dynamic earliest expiration date among active certificates"
    )
    effective_decree_43_days_remaining: Optional[int] = Field(
        default=None,
        description="Number of calendar days remaining until effective expiry"
    )
    primary_expiry_source: Optional[str] = Field(
        default=None,
        description="Source certificate determining effective expiry (e.g. 'WIPO', 'ISO 9001', 'EUIPO', 'Global Brand')"
    )

    model_config = ConfigDict(from_attributes=True)


# ==============================================================================
# Unified Certificates Center Schemas (G-39)
# ==============================================================================

CERTIFICATE_TYPES = frozenset({
    "ILAC",
    "COO",
    "EUR1",
    "ISO",
    "GOEIC_DECREE_43",
    "WHITE_LIST",
    "WIPO",
    "EUIPO",
    "GLOBAL_BRAND",
})

HOLDER_TYPES = frozenset({"COMPANY", "SUPPLIER", "SHIPMENT"})


class CertificateRecordBase(BaseModel):
    certificate_type: str = Field(..., min_length=2, max_length=50)
    certificate_number: str = Field(..., min_length=1, max_length=120)
    title: Optional[str] = Field(default=None, max_length=255)
    issuing_body: Optional[str] = Field(default=None, max_length=200)
    holder_type: str = Field(default="COMPANY", max_length=30)
    company_id: Optional[int] = None
    supplier_id: Optional[int] = None
    import_file_id: Optional[int] = None
    issue_date: Optional[date] = None
    expiry_date: Optional[date] = None
    document_url: Optional[str] = Field(default=None, max_length=500)
    notes: Optional[str] = None

    @field_validator("certificate_type")
    @classmethod
    def _validate_cert_type(cls, value: str) -> str:
        norm = value.strip().upper()
        if norm not in CERTIFICATE_TYPES:
            raise ValueError(f"Unsupported certificate_type '{value}'. Allowed: {sorted(CERTIFICATE_TYPES)}")
        return norm

    @field_validator("holder_type")
    @classmethod
    def _validate_holder_type(cls, value: str) -> str:
        norm = value.strip().upper()
        if norm not in HOLDER_TYPES:
            raise ValueError(f"Unsupported holder_type '{value}'. Allowed: {sorted(HOLDER_TYPES)}")
        return norm


class CertificateRecordCreate(CertificateRecordBase):
    pass


class CertificateRecordUpdate(BaseModel):
    certificate_type: Optional[str] = None
    certificate_number: Optional[str] = None
    title: Optional[str] = None
    issuing_body: Optional[str] = None
    holder_type: Optional[str] = None
    company_id: Optional[int] = None
    supplier_id: Optional[int] = None
    import_file_id: Optional[int] = None
    issue_date: Optional[date] = None
    expiry_date: Optional[date] = None
    document_url: Optional[str] = None
    notes: Optional[str] = None
    version: Optional[int] = Field(default=None, ge=1)

    @field_validator("certificate_type")
    @classmethod
    def _validate_cert_type(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        norm = value.strip().upper()
        if norm not in CERTIFICATE_TYPES:
            raise ValueError(f"Unsupported certificate_type '{value}'. Allowed: {sorted(CERTIFICATE_TYPES)}")
        return norm

    @field_validator("holder_type")
    @classmethod
    def _validate_holder_type(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        norm = value.strip().upper()
        if norm not in HOLDER_TYPES:
            raise ValueError(f"Unsupported holder_type '{value}'. Allowed: {sorted(HOLDER_TYPES)}")
        return norm


class CertificateRecordResponse(CertificateRecordBase):
    id: int
    certificate_code: str
    is_active: bool
    version: int = 1
    days_remaining: Optional[int] = None
    expiry_status: str = "NO_EXPIRY"
    created_at: datetime
    updated_at: datetime
    created_by: Optional[str] = None
    updated_by: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class UnifiedCertificateItem(BaseModel):
    uid: str
    source_table: str
    source_id: int
    record_id: Optional[int] = None
    certificate_type: str
    certificate_number: Optional[str] = None
    title: str
    issuing_body: Optional[str] = None
    holder_type: str
    holder_name: str
    company_id: Optional[int] = None
    supplier_id: Optional[int] = None
    import_file_id: Optional[int] = None
    import_file_code: Optional[str] = None
    issue_date: Optional[date] = None
    expiry_date: Optional[date] = None
    days_remaining: Optional[int] = None
    expiry_status: str  # EXPIRED | EXPIRING_SOON | VALID | NO_EXPIRY
    source_status: Optional[str] = None
    document_url: Optional[str] = None
    notes: Optional[str] = None
    is_editable: bool = False


class UnifiedCertificatesSummary(BaseModel):
    total_count: int = 0
    valid_count: int = 0
    expiring_soon_count: int = 0
    expired_count: int = 0
    no_expiry_count: int = 0
    by_type: Dict[str, int] = {}


class UnifiedCertificatesCenterResponse(BaseModel):
    summary: UnifiedCertificatesSummary
    items: List[UnifiedCertificateItem]
