from typing import List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


class PreAcidCheckRequest(BaseModel):
    company_id: int = Field(..., description="ID of importing or exporting company")
    hs_codes: List[str] = Field(..., min_length=1, description="List of HS codes to be imported")
    country_of_origin: str = Field(..., min_length=2, description="Country of origin ISO-2 code or name")
    manufacturer_name: Optional[str] = Field(None, description="Name of foreign manufacturer/factory")
    brand_name: Optional[str] = Field(None, description="Brand name from PO/item (optional, warn-only White List check)")
    import_purpose: Literal["COMMERCIAL", "PERSONAL", "FACTORY_USE"] = Field(
        "COMMERCIAL",
        description="Purpose of import (COMMERCIAL, PERSONAL, or FACTORY_USE)",
    )

    model_config = ConfigDict(from_attributes=True)


class ComplianceAlert(BaseModel):
    level: Literal["ERROR", "WARNING", "SUCCESS", "INFO"] = Field(
        ...,
        description="Alert severity level: ERROR (blocking), WARNING, SUCCESS, or INFO",
    )
    code: str = Field(..., description="Machine-readable alert code")
    hs_code: Optional[str] = Field(None, description="Related HS Code, or None for general alerts")
    message: str = Field(..., description="English descriptive alert message")
    message_ar: str = Field(..., description="Arabic descriptive alert message")

    model_config = ConfigDict(from_attributes=True)


class PreAcidCheckResponse(BaseModel):
    overall_status: Literal["COMPLIANT", "WARNING", "BLOCKED"] = Field(
        ...,
        description="Overall compliance gate status",
    )
    can_issue_acid: bool = Field(
        ...,
        description="Whether an ACID number can be safely requested without regulatory rejection",
    )
    alerts: List[ComplianceAlert] = Field(
        default_factory=list,
        description="List of regulatory alerts and notifications",
    )
    decree_43_covered: bool = Field(
        ...,
        description="Whether Decree 43/2016 requirements are satisfied or exempt",
    )
    white_list_benefited: bool = Field(
        ...,
        description="Whether company benefits from GOEIC White List visual inspection privileges",
    )

    model_config = ConfigDict(from_attributes=True)
