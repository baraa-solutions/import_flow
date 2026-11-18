"""
Company Certifications & Trademarks Schemas (Pydantic v2).
"""
from datetime import date, datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field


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


class CompanyCertificationsResponse(CompanyCertificationsBase):
    id: int
    company_id: int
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
