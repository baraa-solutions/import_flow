"""Pydantic v2 schemas for Batch 1 optional EGS tool (PR-1E)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

EgsTrackingStatus = Literal["SENT", "APPROVED", "REJECTED"]


def _validate_raw_item_code(value: str) -> str:
    """Reject empty/whitespace-only item codes WITHOUT stripping valid raw whitespace."""
    if not value or not value.strip():
        raise ValueError("supplier_item_code cannot be empty")
    return value


def _strip_optional(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


class EgsCodeMappingCreate(BaseModel):
    import_company_id: int = Field(..., gt=0)
    supplier_id: int = Field(..., gt=0)
    supplier_item_code: str = Field(..., min_length=1, max_length=100)
    final_egs_code: Optional[str] = Field(default=None, max_length=150)

    # 10 exact XLSX columns
    code_type: Optional[str] = Field(default=None, max_length=20)
    item_code: Optional[str] = Field(default=None, max_length=150)
    code_name: Optional[str] = Field(default=None, max_length=300)
    code_name_2_ar: Optional[str] = Field(default=None, max_length=300)
    description: Optional[str] = None
    description_ar: Optional[str] = None
    active_from: Optional[date] = None
    active_to: Optional[date] = None
    gpc_item_linked: Optional[str] = Field(default=None, max_length=100)
    egs_related_code: Optional[str] = Field(default=None, max_length=150)

    tracking_status: Optional[EgsTrackingStatus] = None
    last_import_file_id: Optional[int] = Field(default=None, gt=0)

    @field_validator("supplier_item_code")
    @classmethod
    def _keep_raw_item_code(cls, value: str) -> str:
        return _validate_raw_item_code(value)

    @field_validator(
        "final_egs_code",
        "code_type",
        "item_code",
        "code_name",
        "code_name_2_ar",
        "description",
        "description_ar",
        "gpc_item_linked",
        "egs_related_code",
    )
    @classmethod
    def _clean_opt(cls, value: Optional[str]) -> Optional[str]:
        return _strip_optional(value)


class EgsCodeMappingUpdate(BaseModel):
    import_company_id: Optional[int] = Field(default=None, gt=0)
    supplier_id: Optional[int] = Field(default=None, gt=0)
    supplier_item_code: Optional[str] = Field(default=None, min_length=1, max_length=100)
    final_egs_code: Optional[str] = Field(default=None, max_length=150)

    # 10 exact XLSX columns
    code_type: Optional[str] = Field(default=None, max_length=20)
    item_code: Optional[str] = Field(default=None, max_length=150)
    code_name: Optional[str] = Field(default=None, max_length=300)
    code_name_2_ar: Optional[str] = Field(default=None, max_length=300)
    description: Optional[str] = None
    description_ar: Optional[str] = None
    active_from: Optional[date] = None
    active_to: Optional[date] = None
    gpc_item_linked: Optional[str] = Field(default=None, max_length=100)
    egs_related_code: Optional[str] = Field(default=None, max_length=150)

    tracking_status: Optional[EgsTrackingStatus] = None
    last_import_file_id: Optional[int] = Field(default=None, gt=0)
    expected_version: Optional[int] = Field(default=None, ge=1)

    @field_validator("supplier_item_code")
    @classmethod
    def _keep_raw_item_code_opt(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        return _validate_raw_item_code(value)

    @field_validator(
        "final_egs_code",
        "code_type",
        "item_code",
        "code_name",
        "code_name_2_ar",
        "description",
        "description_ar",
        "gpc_item_linked",
        "egs_related_code",
    )
    @classmethod
    def _clean_opt(cls, value: Optional[str]) -> Optional[str]:
        return _strip_optional(value)

    @model_validator(mode="after")
    def _reject_explicit_nulls(self) -> "EgsCodeMappingUpdate":
        for field in ("import_company_id", "supplier_id", "supplier_item_code"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class EgsCodeMappingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    egs_mapping_id: int
    import_company_id: int
    supplier_id: int
    supplier_item_code: str
    normalized_item_code: str
    generated_egs_code: Optional[str] = None
    final_egs_code: Optional[str] = None

    code_type: Optional[str] = None
    item_code: Optional[str] = None
    code_name: Optional[str] = None
    code_name_2_ar: Optional[str] = None
    description: Optional[str] = None
    description_ar: Optional[str] = None
    active_from: Optional[date] = None
    active_to: Optional[date] = None
    gpc_item_linked: Optional[str] = None
    egs_related_code: Optional[str] = None

    tracking_status: Optional[EgsTrackingStatus] = None
    last_import_file_id: Optional[int] = None
    validation_warnings_json: Optional[List[Dict[str, Any]]] = None

    version: int
    is_active: bool
    created_at: datetime
    created_by: Optional[str] = None
    updated_at: datetime
    updated_by: Optional[str] = None


class EgsCodeMappingListResponse(BaseModel):
    items: List[EgsCodeMappingResponse]
    total: int


class EgsLookupResponse(BaseModel):
    found: bool
    reusable_egs_code: Optional[str] = None
    mapping: Optional[EgsCodeMappingResponse] = None


class EgsPreExportRow(BaseModel):
    egs_mapping_id: int
    import_company_id: int
    supplier_id: int
    supplier_item_code: str
    normalized_item_code: str
    generated_egs_code: Optional[str] = None
    final_egs_code: Optional[str] = None
    effective_item_code: Optional[str] = None
    reused_final_code: bool
    missing_segments: List[str] = Field(default_factory=list)
    warnings: List[Dict[str, Any]] = Field(default_factory=list)
    tracking_status: Optional[EgsTrackingStatus] = None

    code_type: Optional[str] = None
    code_name: Optional[str] = None
    code_name_2_ar: Optional[str] = None
    description: Optional[str] = None
    description_ar: Optional[str] = None
    active_from: Optional[date] = None
    active_to: Optional[date] = None
    gpc_item_linked: Optional[str] = None
    egs_related_code: Optional[str] = None


class EgsPreExportSummaryResponse(BaseModel):
    non_blocking: bool = True
    total_rows: int
    ready_rows: int
    incomplete_rows: int
    missing_segments: List[str] = Field(default_factory=list)
    warning_counts: Dict[str, int] = Field(default_factory=dict)
    rows: List[EgsPreExportRow] = Field(default_factory=list)


class EgsImportPreviewRow(BaseModel):
    row_number: int
    match_status: Literal["MATCHED", "UNMATCHED", "AMBIGUOUS"]
    egs_mapping_id: Optional[int] = None
    supplier_item_code: Optional[str] = None
    incoming_item_code: Optional[str] = None
    current_final_egs_code: Optional[str] = None
    new_final_egs_code: Optional[str] = None
    diffs: Dict[str, Dict[str, Any]] = Field(default_factory=dict)
    warnings: List[Dict[str, Any]] = Field(default_factory=list)


class EgsImportPreviewResponse(BaseModel):
    read_only: bool = True
    total_rows: int
    matched_rows: int
    unmatched_rows: int
    ambiguous_rows: int
    rows: List[EgsImportPreviewRow] = Field(default_factory=list)


class EgsImportApplyResponse(BaseModel):
    applied_count: int
    unmatched_count: int
    ambiguous_count: int
    tracking_status_applied: Optional[EgsTrackingStatus] = None
    updated_mapping_ids: List[int] = Field(default_factory=list)
    preview: EgsImportPreviewResponse
