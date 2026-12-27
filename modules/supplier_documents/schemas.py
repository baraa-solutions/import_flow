"""Pydantic v2 schemas for DEC-EXT-06/07 Stage 1 supplier documents & catalog hygiene."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

DocCategory = Literal[
    "PROFORMA",
    "COMMERCIAL",
    "FINAL",
    "CREDIT_NOTE",
    "DEBIT_NOTE",
    "PACKING_LIST",
    "DELIVERY_NOTE",
    "OTHER",
]
LifecycleStatus = Literal["DRAFT", "ACTIVE", "SUPERSEDED", "ARCHIVED"]
SourceChannel = Literal[
    "MANUAL_UPLOAD",
    "SMART_EXTRACT",
    "EMAIL",
    "CARGOX",
    "LEGACY_BACKFILL",
]
ReviewStatus = Literal["PENDING", "NEEDS_REVIEW", "APPROVED", "REJECTED"]
CodeRole = Literal["ERP", "SUPPLIER", "CUSTOMS", "BUYER", "BARCODE", "LEGACY"]


# ── Import Supplier Documents ────────────────────────────────────────────────


class SupplierDocumentCreate(BaseModel):
    document_uid: Optional[str] = Field(default=None, min_length=1, max_length=64)
    supplier_id: Optional[int] = Field(default=None, gt=0)
    import_file_id: Optional[int] = Field(default=None, gt=0)
    doc_category: DocCategory
    external_doc_number: Optional[str] = Field(default=None, max_length=100)
    lifecycle_status: LifecycleStatus = "DRAFT"

    @field_validator("external_doc_number", "document_uid")
    @classmethod
    def _strip_optional(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class SupplierDocumentUpdate(BaseModel):
    supplier_id: Optional[int] = Field(default=None, gt=0)
    import_file_id: Optional[int] = Field(default=None, gt=0)
    doc_category: Optional[DocCategory] = None
    external_doc_number: Optional[str] = Field(default=None, max_length=100)
    lifecycle_status: Optional[LifecycleStatus] = None
    expected_version: Optional[int] = Field(default=None, ge=1)

    @field_validator("external_doc_number")
    @classmethod
    def _strip_optional(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @model_validator(mode="after")
    def _reject_explicit_nulls(self) -> "SupplierDocumentUpdate":
        for field in ("doc_category", "lifecycle_status"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class SupplierDocumentVersionCreate(BaseModel):
    file_storage_path: Optional[str] = Field(default=None, max_length=500)
    file_sha256: Optional[str] = Field(default=None, max_length=64)
    source_channel: SourceChannel
    mime_type: Optional[str] = Field(default=None, max_length=100)
    page_count: Optional[int] = Field(default=None, ge=1)
    parser_name: Optional[str] = Field(default=None, max_length=80)
    parser_version: Optional[str] = Field(default=None, max_length=40)
    extraction_warnings_json: Optional[Any] = None
    requires_review: bool = False
    extraction_provenance_json: Optional[Dict[str, Any]] = None
    supersedes_version_id: Optional[int] = Field(default=None, gt=0)
    review_status: ReviewStatus = "PENDING"
    set_as_current: bool = True


class SupplierDocumentVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    version_id: int
    document_id: int
    version_no: int
    file_storage_path: Optional[str] = None
    file_sha256: Optional[str] = None
    source_channel: SourceChannel
    mime_type: Optional[str] = None
    page_count: Optional[int] = None
    parser_name: Optional[str] = None
    parser_version: Optional[str] = None
    extraction_warnings_json: Optional[Any] = None
    requires_review: bool
    extraction_provenance_json: Optional[Dict[str, Any]] = None
    supersedes_version_id: Optional[int] = None
    review_status: ReviewStatus
    created_at: datetime
    created_by: Optional[str] = None


class SupplierDocumentVersionListResponse(BaseModel):
    items: List[SupplierDocumentVersionResponse]
    total: int


class SupplierDocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    document_id: int
    document_uid: str
    supplier_id: Optional[int] = None
    import_file_id: Optional[int] = None
    doc_category: DocCategory
    external_doc_number: Optional[str] = None
    current_version_id: Optional[int] = None
    lifecycle_status: LifecycleStatus
    version: int
    is_active: bool
    created_at: datetime
    created_by: Optional[str] = None
    updated_at: datetime
    updated_by: Optional[str] = None


class SupplierDocumentListResponse(BaseModel):
    items: List[SupplierDocumentResponse]
    total: int


# ── Supplier Code Aliases ────────────────────────────────────────────────────


class SupplierCodeAliasCreate(BaseModel):
    catalog_id: int = Field(..., gt=0)
    supplier_id: int = Field(..., gt=0)
    alias_code: str = Field(..., min_length=1, max_length=100)
    code_role: CodeRole

    @field_validator("alias_code")
    @classmethod
    def _strip_required(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("alias_code cannot be empty")
        return cleaned


class SupplierCodeAliasUpdate(BaseModel):
    catalog_id: Optional[int] = Field(default=None, gt=0)
    alias_code: Optional[str] = Field(default=None, min_length=1, max_length=100)
    code_role: Optional[CodeRole] = None
    expected_version: Optional[int] = Field(default=None, ge=1)

    @field_validator("alias_code")
    @classmethod
    def _strip_optional(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("alias_code cannot be empty")
        return cleaned

    @model_validator(mode="after")
    def _reject_explicit_nulls(self) -> "SupplierCodeAliasUpdate":
        for field in ("catalog_id", "alias_code", "code_role"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class SupplierCodeAliasResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    alias_id: int
    catalog_id: int
    supplier_id: int
    alias_code: str
    normalized_alias_code: str
    code_role: CodeRole
    version: int
    is_active: bool
    created_at: datetime
    created_by: Optional[str] = None
    updated_at: datetime
    updated_by: Optional[str] = None


class SupplierCodeAliasListResponse(BaseModel):
    items: List[SupplierCodeAliasResponse]
    total: int


# ── Supplier Material Codes ──────────────────────────────────────────────────


class SupplierMaterialCodeCreate(BaseModel):
    supplier_id: int = Field(..., gt=0)
    material_code: str = Field(..., min_length=1, max_length=100)
    material_name_en: Optional[str] = Field(default=None, max_length=200)
    material_name_ar: Optional[str] = Field(default=None, max_length=200)
    color_code: Optional[str] = Field(default=None, max_length=50)
    finish_notes: Optional[str] = Field(default=None, max_length=300)

    @field_validator("material_code")
    @classmethod
    def _strip_required(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("material_code cannot be empty")
        return cleaned


class SupplierMaterialCodeUpdate(BaseModel):
    material_code: Optional[str] = Field(default=None, min_length=1, max_length=100)
    material_name_en: Optional[str] = Field(default=None, max_length=200)
    material_name_ar: Optional[str] = Field(default=None, max_length=200)
    color_code: Optional[str] = Field(default=None, max_length=50)
    finish_notes: Optional[str] = Field(default=None, max_length=300)
    expected_version: Optional[int] = Field(default=None, ge=1)

    @field_validator("material_code")
    @classmethod
    def _strip_optional(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("material_code cannot be empty")
        return cleaned

    @model_validator(mode="after")
    def _reject_explicit_nulls(self) -> "SupplierMaterialCodeUpdate":
        for field in ("material_code",):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class SupplierMaterialCodeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    material_code_id: int
    supplier_id: int
    material_code: str
    normalized_material_code: str
    material_name_en: Optional[str] = None
    material_name_ar: Optional[str] = None
    color_code: Optional[str] = None
    finish_notes: Optional[str] = None
    version: int
    is_active: bool
    created_at: datetime
    created_by: Optional[str] = None
    updated_at: datetime
    updated_by: Optional[str] = None


class SupplierMaterialCodeListResponse(BaseModel):
    items: List[SupplierMaterialCodeResponse]
    total: int


# ── Item UOM Conversions ─────────────────────────────────────────────────────


class ItemUomConversionCreate(BaseModel):
    master_item_id: Optional[int] = Field(default=None, gt=0)
    supplier_id: Optional[int] = Field(default=None, gt=0)
    from_uom_code: str = Field(..., min_length=1, max_length=30)
    to_uom_code: str = Field(..., min_length=1, max_length=30)
    factor: Decimal = Field(..., gt=0, max_digits=14, decimal_places=6)
    source_note: Optional[str] = Field(default=None, max_length=300)
    is_verified: bool = False
    effective_from: Optional[date] = None

    @field_validator("from_uom_code", "to_uom_code")
    @classmethod
    def _norm_uom(cls, value: str) -> str:
        cleaned = value.strip().upper()
        if not cleaned:
            raise ValueError("UOM code cannot be empty")
        return cleaned


class ItemUomConversionUpdate(BaseModel):
    master_item_id: Optional[int] = Field(default=None, gt=0)
    supplier_id: Optional[int] = Field(default=None, gt=0)
    from_uom_code: Optional[str] = Field(default=None, min_length=1, max_length=30)
    to_uom_code: Optional[str] = Field(default=None, min_length=1, max_length=30)
    factor: Optional[Decimal] = Field(default=None, gt=0, max_digits=14, decimal_places=6)
    source_note: Optional[str] = Field(default=None, max_length=300)
    is_verified: Optional[bool] = None
    effective_from: Optional[date] = None
    expected_version: Optional[int] = Field(default=None, ge=1)

    @field_validator("from_uom_code", "to_uom_code")
    @classmethod
    def _norm_optional_uom(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip().upper()
        if not cleaned:
            raise ValueError("UOM code cannot be empty")
        return cleaned

    @model_validator(mode="after")
    def _reject_explicit_nulls(self) -> "ItemUomConversionUpdate":
        for field in ("from_uom_code", "to_uom_code", "factor", "is_verified"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class ItemUomConversionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    conversion_id: int
    master_item_id: Optional[int] = None
    supplier_id: Optional[int] = None
    from_uom_code: str
    to_uom_code: str
    factor: Decimal
    source_note: Optional[str] = None
    is_verified: bool
    effective_from: Optional[date] = None
    version: int
    is_active: bool
    created_at: datetime
    created_by: Optional[str] = None
    updated_at: datetime
    updated_by: Optional[str] = None


class ItemUomConversionListResponse(BaseModel):
    items: List[ItemUomConversionResponse]
    total: int


# ── Catalog Hygiene Duplicates Report (read-only) ────────────────────────────


class CatalogDuplicateGroup(BaseModel):
    supplier_id: int
    normalized_supplier_item_code: str
    duplicate_count: int
    catalog_ids: List[int]
    item_ids: List[int]
    raw_codes: List[Optional[str]]


class CatalogDuplicatesReportResponse(BaseModel):
    read_only: bool = True
    total_scanned_rows: int
    total_duplicate_groups: int
    total_duplicate_rows: int
    groups: List[CatalogDuplicateGroup]
