"""Pydantic v2 schemas for DEC-EXT-06/07 Stage 4 delivery notes (PR-1D)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

DeliveryNoteStatus = Literal["DRAFT", "CONFIRMED", "SUPERSEDED", "CANCELLED"]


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


# ── Delivery Note Lines ──────────────────────────────────────────────────────


class DeliveryNoteLineCreate(BaseModel):
    line_no: int = Field(..., gt=0)
    invoice_line_id: Optional[int] = Field(default=None, gt=0)
    po_line_item_id: Optional[int] = Field(default=None, gt=0)
    handling_unit_id: Optional[int] = Field(default=None, gt=0)
    delivered_qty: Decimal = Field(..., gt=0, max_digits=14, decimal_places=4)
    uom_code: str = Field(..., min_length=1, max_length=30)
    lot_number: Optional[str] = Field(default=None, max_length=100)
    dye_lot_number: Optional[str] = Field(default=None, max_length=100)
    notes: Optional[str] = None
    expected_version: Optional[int] = Field(default=None, ge=1)

    @field_validator("uom_code")
    @classmethod
    def _clean_uom(cls, value: str) -> str:
        return _strip_required(value, "uom_code").upper()

    @field_validator("lot_number", "dye_lot_number", "notes")
    @classmethod
    def _clean_opt(cls, value: Optional[str]) -> Optional[str]:
        return _strip_optional(value)


class DeliveryNoteLineUpdate(BaseModel):
    line_no: Optional[int] = Field(default=None, gt=0)
    invoice_line_id: Optional[int] = Field(default=None, gt=0)
    po_line_item_id: Optional[int] = Field(default=None, gt=0)
    handling_unit_id: Optional[int] = Field(default=None, gt=0)
    delivered_qty: Optional[Decimal] = Field(default=None, gt=0, max_digits=14, decimal_places=4)
    uom_code: Optional[str] = Field(default=None, min_length=1, max_length=30)
    lot_number: Optional[str] = Field(default=None, max_length=100)
    dye_lot_number: Optional[str] = Field(default=None, max_length=100)
    notes: Optional[str] = None
    expected_version: Optional[int] = Field(default=None, ge=1)

    @field_validator("uom_code")
    @classmethod
    def _clean_uom_opt(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        return _strip_required(value, "uom_code").upper()

    @field_validator("lot_number", "dye_lot_number", "notes")
    @classmethod
    def _clean_opt(cls, value: Optional[str]) -> Optional[str]:
        return _strip_optional(value)

    @model_validator(mode="after")
    def _reject_explicit_nulls(self) -> "DeliveryNoteLineUpdate":
        for field in ("line_no", "delivered_qty", "uom_code"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class DeliveryNoteLineResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    dn_line_id: int
    delivery_note_id: int
    line_no: int
    invoice_line_id: Optional[int] = None
    po_line_item_id: Optional[int] = None
    handling_unit_id: Optional[int] = None
    delivered_qty: Decimal
    uom_code: str
    lot_number: Optional[str] = None
    dye_lot_number: Optional[str] = None
    notes: Optional[str] = None
    created_at: datetime
    created_by: Optional[str] = None
    updated_at: datetime
    updated_by: Optional[str] = None


# ── Delivery Notes ───────────────────────────────────────────────────────────


class DeliveryNoteCreate(BaseModel):
    document_id: Optional[int] = Field(default=None, gt=0)
    source_version_id: Optional[int] = Field(default=None, gt=0)
    supplier_id: Optional[int] = Field(default=None, gt=0)
    import_file_id: Optional[int] = Field(default=None, gt=0)
    dn_number: Optional[str] = Field(default=None, max_length=100)
    dn_date: Optional[date] = None
    received_at_location: Optional[str] = Field(default=None, max_length=200)
    notes: Optional[str] = None
    lines: List[DeliveryNoteLineCreate] = Field(default_factory=list)

    @field_validator("dn_number", "received_at_location", "notes")
    @classmethod
    def _clean_opt(cls, value: Optional[str]) -> Optional[str]:
        return _strip_optional(value)


class DeliveryNoteUpdate(BaseModel):
    document_id: Optional[int] = Field(default=None, gt=0)
    source_version_id: Optional[int] = Field(default=None, gt=0)
    supplier_id: Optional[int] = Field(default=None, gt=0)
    import_file_id: Optional[int] = Field(default=None, gt=0)
    dn_number: Optional[str] = Field(default=None, max_length=100)
    dn_date: Optional[date] = None
    received_at_location: Optional[str] = Field(default=None, max_length=200)
    notes: Optional[str] = None
    expected_version: Optional[int] = Field(default=None, ge=1)

    @field_validator("dn_number", "received_at_location", "notes")
    @classmethod
    def _clean_opt(cls, value: Optional[str]) -> Optional[str]:
        return _strip_optional(value)


class DeliveryNoteResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    delivery_note_id: int
    document_id: Optional[int] = None
    source_version_id: Optional[int] = None
    supplier_id: Optional[int] = None
    import_file_id: Optional[int] = None
    dn_number: Optional[str] = None
    dn_date: Optional[date] = None
    received_at_location: Optional[str] = None
    status: DeliveryNoteStatus
    notes: Optional[str] = None
    version: int
    is_active: bool
    created_at: datetime
    created_by: Optional[str] = None
    updated_at: datetime
    updated_by: Optional[str] = None
    lines: List[DeliveryNoteLineResponse] = Field(default_factory=list)


class DeliveryNoteListResponse(BaseModel):
    items: List[DeliveryNoteResponse]
    total: int


# ── Controlled Read-Only Cutover Projection ──────────────────────────────────


class CutoverProjectionResponse(BaseModel):
    import_file_id: int
    import_file_code: str
    read_only: bool = True
    projection_mode: Literal["READ_ONLY_LEGACY_COMPAT"] = "READ_ONLY_LEGACY_COMPAT"
    use_relational_supplier_invoices: bool
    legacy_invoices_data_count: int
    legacy_packing_lists_data_count: int
    relational_total_invoices_count: int
    relational_proforma_invoices_count: int
    relational_approved_final_invoices_count: int
    relational_approved_final_balance_by_currency: Dict[str, str]
    relational_packing_lists_count: int
    relational_delivery_notes_count: int
    relational_confirmed_delivery_notes_count: int
    has_legacy_relational_invoice_gap: bool
