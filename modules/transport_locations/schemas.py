from datetime import datetime
import re
from typing import Optional

from pydantic import BaseModel, Field, ConfigDict, field_validator

UN_LOCODE_PATTERN = re.compile(r"^[A-Z]{2}[A-Z2-9]{3}$")


class TransportLocationBase(BaseModel):
    un_locode: str = Field(..., min_length=3, max_length=10, description="UN/LOCODE e.g. EGALY, EGCAI, CNSHA")
    location_name: str = Field(..., min_length=2, max_length=200)
    location_type: str = Field(..., min_length=2, max_length=50, description="Sea Port, Airport, Dry Port, Land Border, ICD, Rail Terminal")
    country: str = Field(..., min_length=2, max_length=100)
    city: str = Field(..., min_length=2, max_length=100)
    notes: Optional[str] = Field(None, max_length=500)


class TransportLocationCreate(TransportLocationBase):
    un_locode: str = Field(..., min_length=5, max_length=5, description="Strict 5-char UN/LOCODE e.g. EGALY, EGCAI, CNSHA")

    @field_validator("un_locode", mode="before")
    @classmethod
    def validate_and_normalize_un_locode(cls, value: str) -> str:
        if value is None:
            raise ValueError("UN/LOCODE is required.")
        normalized = str(value).strip().upper()
        if not UN_LOCODE_PATTERN.fullmatch(normalized):
            raise ValueError(
                "Invalid UN/LOCODE format. Must be 5 characters: 2 uppercase country letters followed by 3 [A-Z2-9] characters (e.g., EGALY)."
            )
        return normalized


class TransportLocationUpdate(BaseModel):
    location_name: Optional[str] = Field(None, min_length=2, max_length=200)
    location_type: Optional[str] = Field(None, min_length=2, max_length=50)
    country: Optional[str] = Field(None, min_length=2, max_length=100)
    city: Optional[str] = Field(None, min_length=2, max_length=100)
    notes: Optional[str] = Field(None, max_length=500)
    is_active: Optional[bool] = None
    version: Optional[int] = None


class TransportLocationResponse(TransportLocationBase):
    location_id: int
    is_active: bool
    version: int = 1
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
