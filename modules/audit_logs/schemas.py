from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class AuditLogBase(BaseModel):
    entity_type: str
    entity_id: int
    entity_code: Optional[str] = None
    action: str
    changes_summary: Optional[str] = None
    old_values: Optional[str] = None
    new_values: Optional[str] = None
    reason_code: Optional[str] = None
    reason_note: Optional[str] = None
    import_file_id: Optional[int] = None
    field_name: Optional[str] = None
    performed_by: Optional[str] = "System Admin"


class AuditLogCreate(AuditLogBase):
    pass


class AuditLogResponse(AuditLogBase):
    log_id: int
    performed_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AuditChangeReasonCreate(BaseModel):
    reason_code: str = Field(..., min_length=2, max_length=50)
    label_en: str = Field(..., min_length=1, max_length=150)
    label_ar: str = Field(..., min_length=1, max_length=150)
    sort_order: int = 0
    is_active: bool = True

    @field_validator("reason_code")
    @classmethod
    def _normalize_code(cls, value: str) -> str:
        cleaned = value.strip().upper()
        if len(cleaned) < 2:
            raise ValueError("reason_code must be at least 2 non-whitespace characters")
        return cleaned

    @field_validator("label_en", "label_ar")
    @classmethod
    def _strip_non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Label must not be empty")
        return cleaned


class AuditChangeReasonUpdate(BaseModel):
    label_en: Optional[str] = Field(None, min_length=1, max_length=150)
    label_ar: Optional[str] = Field(None, min_length=1, max_length=150)
    sort_order: Optional[int] = None
    is_active: Optional[bool] = None
    version: Optional[int] = None

    @model_validator(mode="before")
    @classmethod
    def _reject_explicit_null_on_not_null(cls, data):
        if isinstance(data, dict):
            for field_name in ("label_en", "label_ar", "sort_order", "is_active"):
                if field_name in data and data[field_name] is None:
                    raise ValueError(f"{field_name} cannot be null")
        return data

    @field_validator("label_en", "label_ar")
    @classmethod
    def _strip_optional_non_empty(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Label must not be empty")
        return cleaned


class AuditChangeReasonResponse(BaseModel):
    reason_id: int
    reason_code: str
    label_en: str
    label_ar: str
    is_active: bool
    sort_order: int
    version: int
    created_at: datetime
    created_by: Optional[str] = None
    updated_at: Optional[datetime] = None
    updated_by: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)
