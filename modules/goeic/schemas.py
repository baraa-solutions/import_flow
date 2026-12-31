from datetime import date, datetime
import json
from typing import Any, List, Optional, Union
from pydantic import BaseModel, ConfigDict, Field, field_validator


class GoeicRegistrationType:
    DECREE_43 = "DECREE_43"
    WHITE_LIST_770 = "WHITE_LIST_770"
    ALL = (DECREE_43, WHITE_LIST_770)


class GoeicRegistrationStatus:
    NOT_REQUIRED = "NOT_REQUIRED"
    IN_PROGRESS = "IN_PROGRESS"
    ACTIVE = "ACTIVE"
    GRACE_PERIOD = "GRACE_PERIOD"
    SUSPENDED_EXPIRED = "SUSPENDED_EXPIRED"
    ALL = (NOT_REQUIRED, IN_PROGRESS, ACTIVE, GRACE_PERIOD, SUSPENDED_EXPIRED)


# ==================================================
# Registration Step Schemas
# ==================================================

class CompanyRegistrationStepBase(BaseModel):
    step_order: int
    step_title: str = Field(..., max_length=300)
    step_description: Optional[str] = None
    is_completed: bool = False
    completed_at: Optional[date] = None
    completed_by: Optional[str] = Field(None, max_length=100)
    notes: Optional[str] = None
    document_url: Optional[str] = Field(None, max_length=500)


class CompanyRegistrationStepCreate(CompanyRegistrationStepBase):
    pass


class CompanyRegistrationStepUpdate(BaseModel):
    step_title: Optional[str] = Field(None, max_length=300)
    step_description: Optional[str] = None
    is_completed: Optional[bool] = None
    completed_at: Optional[date] = None
    completed_by: Optional[str] = Field(None, max_length=100)
    notes: Optional[str] = None
    document_url: Optional[str] = Field(None, max_length=500)
    version: Optional[int] = Field(None, ge=1)


class CompanyRegistrationStepResponse(CompanyRegistrationStepBase):
    id: int
    registration_id: int
    version: int = 1
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


# ==================================================
# Registration Schemas
# ==================================================

class CompanyGoeicRegistrationBase(BaseModel):
    company_id: int
    registration_type: str = Field(..., max_length=20)
    status: str = Field(default=GoeicRegistrationStatus.NOT_REQUIRED, max_length=25)
    decree_number: Optional[str] = Field(None, max_length=50)
    list_number: Optional[str] = Field(None, max_length=50)
    issue_date: Optional[date] = None
    decree_pdf_url: Optional[str] = Field(None, max_length=500)
    approved_brands: Optional[str] = None
    approved_factories_and_origins: Optional[Union[List[dict], str]] = None
    approved_hs_codes: Optional[Union[List[str], str]] = None
    approved_distribution_centers: Optional[Union[List[dict], str]] = None
    notes: Optional[str] = None


class CompanyGoeicRegistrationCreate(BaseModel):
    company_id: Optional[int] = None
    registration_type: str = Field(..., max_length=20)
    status: Optional[str] = Field(default=GoeicRegistrationStatus.NOT_REQUIRED, max_length=25)
    decree_number: Optional[str] = Field(None, max_length=50)
    list_number: Optional[str] = Field(None, max_length=50)
    issue_date: Optional[date] = None
    decree_pdf_url: Optional[str] = Field(None, max_length=500)
    approved_brands: Optional[str] = None
    approved_factories_and_origins: Optional[Union[List[dict], str]] = None
    approved_hs_codes: Optional[Union[List[str], str]] = None
    approved_distribution_centers: Optional[Union[List[dict], str]] = None
    notes: Optional[str] = None
    generate_steps: bool = True

    @field_validator("registration_type")
    @classmethod
    def validate_type(cls, v: str) -> str:
        clean = v.strip().upper()
        if clean not in GoeicRegistrationType.ALL:
            raise ValueError(f"registration_type must be one of {GoeicRegistrationType.ALL}")
        return clean

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: Optional[str]) -> str:
        if not v:
            return GoeicRegistrationStatus.NOT_REQUIRED
        clean = v.strip().upper()
        if clean not in GoeicRegistrationStatus.ALL:
            raise ValueError(f"status must be one of {GoeicRegistrationStatus.ALL}")
        return clean


class CompanyGoeicRegistrationUpdate(BaseModel):
    status: Optional[str] = Field(None, max_length=25)
    decree_number: Optional[str] = Field(None, max_length=50)
    list_number: Optional[str] = Field(None, max_length=50)
    issue_date: Optional[date] = None
    decree_pdf_url: Optional[str] = Field(None, max_length=500)
    approved_brands: Optional[str] = None
    approved_factories_and_origins: Optional[Union[List[dict], str]] = None
    approved_hs_codes: Optional[Union[List[str], str]] = None
    approved_distribution_centers: Optional[Union[List[dict], str]] = None
    notes: Optional[str] = None
    version: Optional[int] = Field(None, ge=1)

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        clean = v.strip().upper()
        if clean not in GoeicRegistrationStatus.ALL:
            raise ValueError(f"status must be one of {GoeicRegistrationStatus.ALL}")
        return clean


class UploadDecreePdfRequest(BaseModel):
    decree_pdf_url: str = Field(..., max_length=500)
    decree_number: Optional[str] = Field(None, max_length=50)
    list_number: Optional[str] = Field(None, max_length=50)
    issue_date: Optional[date] = None
    version: Optional[int] = Field(None, ge=1)


class CompanyGoeicRegistrationResponse(BaseModel):
    id: int
    company_id: int
    registration_type: str
    status: str
    decree_number: Optional[str] = None
    list_number: Optional[str] = None
    issue_date: Optional[date] = None
    decree_pdf_url: Optional[str] = None
    approved_brands: Optional[str] = None
    approved_factories_and_origins: Optional[Union[List[dict], str]] = None
    approved_hs_codes: Optional[Union[List[str], str]] = None
    approved_distribution_centers: Optional[Union[List[dict], str]] = None
    notes: Optional[str] = None
    version: int = 1
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    created_by: Optional[str] = None
    updated_by: Optional[str] = None

    # Dynamically calculated fields
    effective_expiry: Optional[date] = None
    days_remaining: Optional[int] = None
    computed_status: Optional[str] = None
    blocking_cert: Optional[str] = None
    steps: List[CompanyRegistrationStepResponse] = []

    model_config = ConfigDict(from_attributes=True)

    @field_validator("approved_factories_and_origins", mode="before")
    @classmethod
    def parse_factories(cls, v: Any) -> Any:
        if isinstance(v, str):
            try:
                return json.loads(v)
            except Exception:
                return v
        return v

    @field_validator("approved_hs_codes", mode="before")
    @classmethod
    def parse_hs(cls, v: Any) -> Any:
        if isinstance(v, str):
            try:
                return json.loads(v)
            except Exception:
                return v
        return v

    @field_validator("approved_distribution_centers", mode="before")
    @classmethod
    def parse_centers(cls, v: Any) -> Any:
        if isinstance(v, str):
            try:
                return json.loads(v)
            except Exception:
                return v
        return v
