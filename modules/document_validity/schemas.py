"""Pydantic v2 schemas for document validity rules, GAFTA engine, and reporting."""

from __future__ import annotations

from datetime import date, datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

VerificationStatus = Literal["TEMPORARY", "CONFIRMED"]
GaftaApplicationStatus = Literal["APPLIED", "SPECIAL_TREATMENT", "NOT_APPLIED"]
ValidityStatus = Literal["VALID", "EXPIRING_SOON", "EXPIRED", "MISSING_DATE"]


class DocumentValidityRuleBase(BaseModel):
    rule_code: str = Field(..., min_length=1, max_length=80)
    document_type: str = Field(..., min_length=1, max_length=80)
    rule_name_ar: str = Field(..., min_length=1, max_length=200)
    rule_name_en: str = Field(..., min_length=1, max_length=200)
    validity_days: Optional[int] = Field(default=None, ge=0)
    validity_months: Optional[int] = Field(default=None, ge=0)
    basis_event: Optional[str] = Field(default=None, max_length=100)
    warning_days_before: Optional[int] = Field(default=None, ge=0)
    source_reference: Optional[str] = Field(default=None, max_length=500)
    effective_date: Optional[date] = None
    verification_status: VerificationStatus = "TEMPORARY"
    notes: Optional[str] = None
    is_active: bool = True

    @field_validator("rule_code", "document_type")
    @classmethod
    def _normalize_upper(cls, value: str) -> str:
        cleaned = value.strip().upper()
        if not cleaned:
            raise ValueError("Value cannot be empty")
        return cleaned

    @field_validator("rule_name_ar", "rule_name_en")
    @classmethod
    def _strip_required(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Value cannot be empty")
        return cleaned


class DocumentValidityRuleCreate(DocumentValidityRuleBase):
    owner_approved: bool = False


class DocumentValidityRuleUpdate(BaseModel):
    rule_code: Optional[str] = Field(default=None, min_length=1, max_length=80)
    document_type: Optional[str] = Field(default=None, min_length=1, max_length=80)
    rule_name_ar: Optional[str] = Field(default=None, min_length=1, max_length=200)
    rule_name_en: Optional[str] = Field(default=None, min_length=1, max_length=200)
    validity_days: Optional[int] = Field(default=None, ge=0)
    validity_months: Optional[int] = Field(default=None, ge=0)
    basis_event: Optional[str] = Field(default=None, max_length=100)
    warning_days_before: Optional[int] = Field(default=None, ge=0)
    source_reference: Optional[str] = Field(default=None, max_length=500)
    effective_date: Optional[date] = None
    verification_status: Optional[VerificationStatus] = None
    notes: Optional[str] = None
    is_active: Optional[bool] = None
    owner_approved: bool = False
    version: Optional[int] = Field(default=None, ge=1)

    @field_validator("rule_code", "document_type")
    @classmethod
    def _normalize_optional_upper(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip().upper()
        if not cleaned:
            raise ValueError("Value cannot be empty")
        return cleaned

    @field_validator("rule_name_ar", "rule_name_en")
    @classmethod
    def _strip_optional(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Value cannot be empty")
        return cleaned


class DocumentValidityRuleResponse(DocumentValidityRuleBase):
    model_config = ConfigDict(from_attributes=True)

    rule_id: int
    version: int = 1
    created_at: datetime
    updated_at: datetime
    created_by: Optional[str] = None
    updated_by: Optional[str] = None


class DocumentValidityRuleListResponse(BaseModel):
    items: List[DocumentValidityRuleResponse]
    total: int


class GaftaMemberUpdate(BaseModel):
    country_name_ar: Optional[str] = Field(default=None, min_length=1, max_length=120)
    country_name_en: Optional[str] = Field(default=None, min_length=1, max_length=120)
    application_status: Optional[GaftaApplicationStatus] = None
    effective_date: Optional[date] = None
    source: Optional[str] = Field(default=None, max_length=500)
    source_tag: Optional[str] = Field(default=None, max_length=120)
    verified_at: Optional[datetime] = None
    rule_status: Optional[VerificationStatus] = None
    free_zone_warning: Optional[bool] = None
    requires_arab_coo_and_roo: Optional[bool] = None
    notes: Optional[str] = None
    is_active: Optional[bool] = None
    owner_approved: bool = False
    version: Optional[int] = Field(default=None, ge=1)


class GaftaMemberResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    country_code: str
    country_name_ar: str
    country_name_en: str
    application_status: GaftaApplicationStatus
    effective_date: Optional[date] = None
    source: Optional[str] = None
    source_tag: Optional[str] = None
    verified_at: Optional[datetime] = None
    rule_status: VerificationStatus
    free_zone_warning: bool
    requires_arab_coo_and_roo: bool
    notes: Optional[str] = None
    is_active: bool
    version: int = 1
    created_at: datetime
    updated_at: datetime
    created_by: Optional[str] = None
    updated_by: Optional[str] = None


class GaftaMemberListResponse(BaseModel):
    items: List[GaftaMemberResponse]
    total: int


class GaftaEvaluateRequest(BaseModel):
    country_code: str = Field(..., min_length=2, max_length=2)
    is_free_zone: bool = False
    has_valid_arab_coo: bool = False
    meets_rules_of_origin: bool = False

    @field_validator("country_code")
    @classmethod
    def _normalize_country_code(cls, value: str) -> str:
        cleaned = value.strip().upper()
        if len(cleaned) != 2 or not cleaned.isalpha():
            raise ValueError("country_code must be a 2-letter ISO code")
        return cleaned


class GaftaEvaluateResponse(BaseModel):
    country_code: str
    application_status: GaftaApplicationStatus
    rule_status: VerificationStatus
    source_tag: Optional[str] = None
    effective_date: Optional[date] = None
    eligible_for_exemption: bool
    warnings: List[str]
    reason_ar: str


class DocumentValidityReportItem(BaseModel):
    import_file_id: Optional[int] = None
    import_file_code: Optional[str] = None
    document_type: str
    document_number: Optional[str] = None
    stage_code: Optional[str] = None
    reference_date: Optional[date] = None
    expiry_date: Optional[date] = None
    days_remaining: Optional[int] = None
    validity_status: ValidityStatus
    originating_request_code: Optional[str] = None
    is_legacy_unlinked_inspection: bool = False
    verification_status: Optional[VerificationStatus] = None
    warnings: List[str] = Field(default_factory=list)


class DocumentValidityReportSummary(BaseModel):
    total: int
    valid: int
    expiring_soon: int
    expired: int
    missing_date: int
    unspecified_legacy_inspection: int


class DocumentValidityReportResponse(BaseModel):
    summary: DocumentValidityReportSummary
    items: List[DocumentValidityReportItem]


class SeedDocumentValidityResponse(BaseModel):
    rules_created: int
    rules_existing: int
    gafta_created: int
    gafta_existing: int
