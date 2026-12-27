"""Pydantic v2 schemas for DEC-EXT-06/07 Stage 3 packing lists (PR-1C)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

PackingListStatus = Literal["DRAFT", "CONFIRMED", "SUPERSEDED", "CANCELLED"]
HandlingUnitType = Literal["PALLET", "CARTON", "CRATE", "BAG", "DRUM", "BUNDLE", "ROLL", "OTHER"]
LinkageEvidenceType = Literal[
    "UNLINKED_NO_EVIDENCE",
    "PRINTED_ON_LABEL",
    "PACKING_LIST_ROW",
    "BARCODE_SCAN",
    "SUPPLIER_CONFIRMATION",
]


def _strip_optional(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


def _strip_required(value: str, field_name: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{field_name} cannot be empty")
    return cleaned


# ── Handling Unit Contents ───────────────────────────────────────────────────


class HandlingUnitContentCreate(BaseModel):
    invoice_line_id: Optional[int] = Field(default=None, gt=0)
    po_line_item_id: Optional[int] = Field(default=None, gt=0)
    master_item_id: Optional[int] = Field(default=None, gt=0)
    supplier_item_code_raw: Optional[str] = Field(default=None, max_length=100)
    description_en: Optional[str] = None
    quantity: Decimal = Field(..., gt=0, max_digits=14, decimal_places=4)
    uom_code: str = Field(..., min_length=1, max_length=30)
    color_label: Optional[str] = Field(default=None, max_length=100)
    net_weight_kg: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=4)

    @field_validator("uom_code")
    @classmethod
    def _clean_uom(cls, value: str) -> str:
        return _strip_required(value, "uom_code").upper()

    @field_validator("supplier_item_code_raw", "description_en", "color_label")
    @classmethod
    def _clean_opt(cls, value: Optional[str]) -> Optional[str]:
        return _strip_optional(value)


class HandlingUnitContentUpdate(BaseModel):
    invoice_line_id: Optional[int] = Field(default=None, gt=0)
    po_line_item_id: Optional[int] = Field(default=None, gt=0)
    master_item_id: Optional[int] = Field(default=None, gt=0)
    supplier_item_code_raw: Optional[str] = Field(default=None, max_length=100)
    description_en: Optional[str] = None
    quantity: Optional[Decimal] = Field(default=None, gt=0, max_digits=14, decimal_places=4)
    uom_code: Optional[str] = Field(default=None, min_length=1, max_length=30)
    color_label: Optional[str] = Field(default=None, max_length=100)
    net_weight_kg: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=4)

    @field_validator("uom_code")
    @classmethod
    def _clean_uom_opt(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        return _strip_required(value, "uom_code").upper()

    @field_validator("supplier_item_code_raw", "description_en", "color_label")
    @classmethod
    def _clean_opt(cls, value: Optional[str]) -> Optional[str]:
        return _strip_optional(value)

    @model_validator(mode="after")
    def _reject_explicit_nulls(self) -> "HandlingUnitContentUpdate":
        for field in ("quantity", "uom_code"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class HandlingUnitContentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    content_id: int
    handling_unit_id: int
    invoice_line_id: Optional[int] = None
    po_line_item_id: Optional[int] = None
    master_item_id: Optional[int] = None
    supplier_item_code_raw: Optional[str] = None
    description_en: Optional[str] = None
    quantity: Decimal
    uom_code: str
    color_label: Optional[str] = None
    net_weight_kg: Optional[Decimal] = None
    created_at: datetime
    created_by: Optional[str] = None
    updated_at: datetime
    updated_by: Optional[str] = None


# ── Handling Units ───────────────────────────────────────────────────────────


class HandlingUnitCreate(BaseModel):
    parent_unit_id: Optional[int] = Field(default=None, gt=0)
    container_id: Optional[int] = Field(default=None, gt=0)
    unit_code: str = Field(..., min_length=1, max_length=100)
    unit_type: HandlingUnitType
    marks_and_numbers: Optional[str] = Field(default=None, max_length=255)
    length_cm: Optional[Decimal] = Field(default=None, gt=0, max_digits=12, decimal_places=3)
    width_cm: Optional[Decimal] = Field(default=None, gt=0, max_digits=12, decimal_places=3)
    height_cm: Optional[Decimal] = Field(default=None, gt=0, max_digits=12, decimal_places=3)
    volume_cbm: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=4)
    gross_weight_kg: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=4)
    net_weight_kg: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=4)
    contents: List[HandlingUnitContentCreate] = Field(default_factory=list)

    @field_validator("unit_code")
    @classmethod
    def _clean_code(cls, value: str) -> str:
        return _strip_required(value, "unit_code")

    @field_validator("marks_and_numbers")
    @classmethod
    def _clean_opt(cls, value: Optional[str]) -> Optional[str]:
        return _strip_optional(value)

    @model_validator(mode="after")
    def _validate_weights(self) -> "HandlingUnitCreate":
        if self.net_weight_kg is not None and self.gross_weight_kg is not None:
            if self.net_weight_kg > self.gross_weight_kg:
                raise ValueError("net_weight_kg cannot exceed gross_weight_kg")
        return self


class HandlingUnitUpdate(BaseModel):
    parent_unit_id: Optional[int] = Field(default=None, gt=0)
    container_id: Optional[int] = Field(default=None, gt=0)
    unit_code: Optional[str] = Field(default=None, min_length=1, max_length=100)
    unit_type: Optional[HandlingUnitType] = None
    marks_and_numbers: Optional[str] = Field(default=None, max_length=255)
    length_cm: Optional[Decimal] = Field(default=None, gt=0, max_digits=12, decimal_places=3)
    width_cm: Optional[Decimal] = Field(default=None, gt=0, max_digits=12, decimal_places=3)
    height_cm: Optional[Decimal] = Field(default=None, gt=0, max_digits=12, decimal_places=3)
    volume_cbm: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=4)
    gross_weight_kg: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=4)
    net_weight_kg: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=4)

    @field_validator("unit_code")
    @classmethod
    def _clean_code_opt(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        return _strip_required(value, "unit_code")

    @field_validator("marks_and_numbers")
    @classmethod
    def _clean_opt(cls, value: Optional[str]) -> Optional[str]:
        return _strip_optional(value)

    @model_validator(mode="after")
    def _reject_explicit_nulls(self) -> "HandlingUnitUpdate":
        for field in ("unit_code", "unit_type"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class HandlingUnitResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    handling_unit_id: int
    packing_list_id: int
    parent_unit_id: Optional[int] = None
    container_id: Optional[int] = None
    unit_code: str
    unit_type: HandlingUnitType
    marks_and_numbers: Optional[str] = None
    length_cm: Optional[Decimal] = None
    width_cm: Optional[Decimal] = None
    height_cm: Optional[Decimal] = None
    volume_cbm: Optional[Decimal] = None
    gross_weight_kg: Optional[Decimal] = None
    net_weight_kg: Optional[Decimal] = None
    is_active: bool
    created_at: datetime
    created_by: Optional[str] = None
    updated_at: datetime
    updated_by: Optional[str] = None
    contents: List[HandlingUnitContentResponse] = Field(default_factory=list)


# ── Packing Lot Records ──────────────────────────────────────────────────────


class PackingLotRecordCreate(BaseModel):
    handling_unit_id: Optional[int] = Field(default=None, gt=0)
    invoice_line_id: Optional[int] = Field(default=None, gt=0)
    master_item_id: Optional[int] = Field(default=None, gt=0)
    lot_number: Optional[str] = Field(default=None, max_length=100)
    dye_lot_number: Optional[str] = Field(default=None, max_length=100)
    quantity: Optional[Decimal] = Field(default=None, gt=0, max_digits=14, decimal_places=4)
    uom_code: Optional[str] = Field(default=None, max_length=30)
    linkage_evidence_type: LinkageEvidenceType
    evidence_reference: Optional[str] = Field(default=None, max_length=300)
    notes: Optional[str] = None

    @field_validator("uom_code")
    @classmethod
    def _clean_uom(cls, value: Optional[str]) -> Optional[str]:
        cleaned = _strip_optional(value)
        return cleaned.upper() if cleaned else None

    @field_validator("lot_number", "dye_lot_number", "evidence_reference", "notes")
    @classmethod
    def _clean_opt(cls, value: Optional[str]) -> Optional[str]:
        return _strip_optional(value)

    @model_validator(mode="after")
    def _validate_evidence(self) -> "PackingLotRecordCreate":
        if self.handling_unit_id is None and self.linkage_evidence_type != "UNLINKED_NO_EVIDENCE":
            raise ValueError("Unlinked lot record must use linkage_evidence_type='UNLINKED_NO_EVIDENCE'")
        if self.handling_unit_id is not None and self.linkage_evidence_type == "UNLINKED_NO_EVIDENCE":
            raise ValueError("Linked lot record cannot use linkage_evidence_type='UNLINKED_NO_EVIDENCE'")
        return self


class PackingLotRecordUpdate(BaseModel):
    handling_unit_id: Optional[int] = Field(default=None, gt=0)
    invoice_line_id: Optional[int] = Field(default=None, gt=0)
    master_item_id: Optional[int] = Field(default=None, gt=0)
    lot_number: Optional[str] = Field(default=None, max_length=100)
    dye_lot_number: Optional[str] = Field(default=None, max_length=100)
    quantity: Optional[Decimal] = Field(default=None, gt=0, max_digits=14, decimal_places=4)
    uom_code: Optional[str] = Field(default=None, max_length=30)
    linkage_evidence_type: Optional[LinkageEvidenceType] = None
    evidence_reference: Optional[str] = Field(default=None, max_length=300)
    notes: Optional[str] = None

    @field_validator("uom_code")
    @classmethod
    def _clean_uom(cls, value: Optional[str]) -> Optional[str]:
        cleaned = _strip_optional(value)
        return cleaned.upper() if cleaned else None

    @field_validator("lot_number", "dye_lot_number", "evidence_reference", "notes")
    @classmethod
    def _clean_opt(cls, value: Optional[str]) -> Optional[str]:
        return _strip_optional(value)

    @model_validator(mode="after")
    def _reject_explicit_nulls(self) -> "PackingLotRecordUpdate":
        if "linkage_evidence_type" in self.model_fields_set and self.linkage_evidence_type is None:
            raise ValueError("linkage_evidence_type cannot be null")
        return self


class PackingLotRecordResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    lot_record_id: int
    packing_list_id: int
    handling_unit_id: Optional[int] = None
    invoice_line_id: Optional[int] = None
    master_item_id: Optional[int] = None
    lot_number: Optional[str] = None
    dye_lot_number: Optional[str] = None
    quantity: Optional[Decimal] = None
    uom_code: Optional[str] = None
    linkage_evidence_type: LinkageEvidenceType
    evidence_reference: Optional[str] = None
    notes: Optional[str] = None
    created_at: datetime
    created_by: Optional[str] = None
    updated_at: datetime
    updated_by: Optional[str] = None


# ── Packing Lists ────────────────────────────────────────────────────────────


class PackingListCreate(BaseModel):
    document_id: Optional[int] = Field(default=None, gt=0)
    source_version_id: Optional[int] = Field(default=None, gt=0)
    supplier_id: Optional[int] = Field(default=None, gt=0)
    import_file_id: Optional[int] = Field(default=None, gt=0)
    invoice_id: Optional[int] = Field(default=None, gt=0)
    packing_list_number: Optional[str] = Field(default=None, max_length=100)
    packing_date: Optional[date] = None
    declared_package_count: Optional[int] = Field(default=None, ge=0)
    declared_gross_weight_kg: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=4)
    declared_net_weight_kg: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=4)
    declared_parcel_volume_cbm: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=4)
    declared_loading_volume_cbm: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=4)
    notes: Optional[str] = None
    handling_units: List[HandlingUnitCreate] = Field(default_factory=list)
    lot_records: List[PackingLotRecordCreate] = Field(default_factory=list)

    @field_validator("packing_list_number", "notes")
    @classmethod
    def _clean_opt(cls, value: Optional[str]) -> Optional[str]:
        return _strip_optional(value)

    @model_validator(mode="after")
    def _validate_weights(self) -> "PackingListCreate":
        if self.declared_net_weight_kg is not None and self.declared_gross_weight_kg is not None:
            if self.declared_net_weight_kg > self.declared_gross_weight_kg:
                raise ValueError("declared_net_weight_kg cannot exceed declared_gross_weight_kg")
        return self


class PackingListUpdate(BaseModel):
    document_id: Optional[int] = Field(default=None, gt=0)
    source_version_id: Optional[int] = Field(default=None, gt=0)
    supplier_id: Optional[int] = Field(default=None, gt=0)
    import_file_id: Optional[int] = Field(default=None, gt=0)
    invoice_id: Optional[int] = Field(default=None, gt=0)
    packing_list_number: Optional[str] = Field(default=None, max_length=100)
    packing_date: Optional[date] = None
    declared_package_count: Optional[int] = Field(default=None, ge=0)
    declared_gross_weight_kg: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=4)
    declared_net_weight_kg: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=4)
    declared_parcel_volume_cbm: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=4)
    declared_loading_volume_cbm: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=4)
    notes: Optional[str] = None
    expected_version: Optional[int] = Field(default=None, ge=1)

    @field_validator("packing_list_number", "notes")
    @classmethod
    def _clean_opt(cls, value: Optional[str]) -> Optional[str]:
        return _strip_optional(value)


class PackingListResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    packing_list_id: int
    document_id: Optional[int] = None
    source_version_id: Optional[int] = None
    supplier_id: Optional[int] = None
    import_file_id: Optional[int] = None
    invoice_id: Optional[int] = None
    packing_list_number: Optional[str] = None
    packing_date: Optional[date] = None
    declared_package_count: Optional[int] = None
    computed_package_count: int
    declared_gross_weight_kg: Optional[Decimal] = None
    computed_gross_weight_kg: Decimal
    declared_net_weight_kg: Optional[Decimal] = None
    computed_net_weight_kg: Decimal
    declared_parcel_volume_cbm: Optional[Decimal] = None
    declared_loading_volume_cbm: Optional[Decimal] = None
    computed_parcel_volume_cbm: Decimal
    status: PackingListStatus
    notes: Optional[str] = None
    version: int
    is_active: bool
    created_at: datetime
    created_by: Optional[str] = None
    updated_at: datetime
    updated_by: Optional[str] = None
    handling_units: List[HandlingUnitResponse] = Field(default_factory=list)
    lot_records: List[PackingLotRecordResponse] = Field(default_factory=list)


class PackingListListResponse(BaseModel):
    items: List[PackingListResponse]
    total: int
