"""Pydantic schemas for PO Payment Installments (D01)."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from modules.common.legacy_rows import LegacyRowTolerantModel, read_model

INSTALLMENT_TRIGGER_EVENTS = (
    "PO_CONFIRMED",
    "BILL_OF_LADING",
    "ARRIVAL",
    "CUSTOM_DATE",
)
INSTALLMENT_STATUSES = (
    "PENDING",
    "PARTIALLY_PAID",
    "PAID",
    "WAIVED",
)


def _strip_text(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


class POInstallmentBase(BaseModel):
    sequence_no: Optional[int] = Field(None, ge=1)
    label: str = Field(..., min_length=1, max_length=150)
    percentage: Decimal = Field(..., gt=Decimal("0"), le=Decimal("100"))
    trigger_event: str = Field(..., min_length=1, max_length=30)
    due_days: int = Field(0, ge=0)
    fixed_due_date: Optional[date] = None
    notes: Optional[str] = None

    @field_validator("label", mode="before")
    @classmethod
    def _validate_label(cls, v: Any) -> str:
        if v is None or not str(v).strip():
            raise ValueError("Installment label is required.")
        return str(v).strip()

    @field_validator("trigger_event", mode="before")
    @classmethod
    def _normalize_trigger(cls, v: Any) -> str:
        if v is None:
            raise ValueError("trigger_event is required.")
        return str(v).strip().upper()

    @field_validator("notes", mode="before")
    @classmethod
    def _strip_notes(cls, v: Any) -> Optional[str]:
        return _strip_text(v) if isinstance(v, str) else v


class POInstallmentCreate(POInstallmentBase):
    pass


class POInstallmentScheduleItem(POInstallmentBase):
    installment_id: Optional[int] = Field(
        None,
        description="Existing installment ID when preserving a paid or linked row during schedule replacement.",
    )
    expected_version: Optional[int] = Field(None, ge=1)

    @model_validator(mode="before")
    @classmethod
    def _accept_version_alias(cls, values: Any) -> Any:
        if isinstance(values, dict) and values.get("expected_version") is None and values.get("version") is not None:
            values = dict(values)
            values["expected_version"] = values["version"]
        return values


class POInstallmentScheduleReplace(BaseModel):
    installments: List[POInstallmentScheduleItem] = Field(default_factory=list)
    preserve_paid: bool = Field(
        False,
        description="When true, existing paid or payment-request-linked installments not listed are preserved.",
    )
    po_expected_version: Optional[int] = Field(None, ge=1)

    @model_validator(mode="before")
    @classmethod
    def _accept_po_version_alias(cls, values: Any) -> Any:
        if isinstance(values, dict) and values.get("po_expected_version") is None and values.get("expected_version") is not None:
            values = dict(values)
            values["po_expected_version"] = values["expected_version"]
        return values


class POInstallmentUpdate(BaseModel):
    sequence_no: Optional[int] = Field(None, ge=1)
    label: Optional[str] = Field(None, min_length=1, max_length=150)
    percentage: Optional[Decimal] = Field(None, gt=Decimal("0"), le=Decimal("100"))
    trigger_event: Optional[str] = Field(None, min_length=1, max_length=30)
    due_days: Optional[int] = Field(None, ge=0)
    fixed_due_date: Optional[date] = None
    notes: Optional[str] = None
    expected_version: Optional[int] = Field(None, ge=1)

    @model_validator(mode="before")
    @classmethod
    def _accept_version_alias(cls, values: Any) -> Any:
        if isinstance(values, dict) and values.get("expected_version") is None and values.get("version") is not None:
            values = dict(values)
            values["expected_version"] = values["version"]
        return values

    @field_validator("label", mode="before")
    @classmethod
    def _validate_label(cls, v: Any) -> Optional[str]:
        if v is None:
            return None
        if not str(v).strip():
            raise ValueError("Installment label cannot be blank.")
        return str(v).strip()

    @field_validator("trigger_event", mode="before")
    @classmethod
    def _normalize_trigger(cls, v: Any) -> Optional[str]:
        if v is None:
            return None
        return str(v).strip().upper()

    @field_validator("notes", mode="before")
    @classmethod
    def _strip_notes(cls, v: Any) -> Optional[str]:
        return _strip_text(v) if isinstance(v, str) else v


class POInstallmentRecordPaymentRequest(BaseModel):
    amount_fx: Decimal = Field(..., gt=Decimal("0"))
    payment_request_id: Optional[int] = Field(None, ge=1)
    paid_at: Optional[datetime] = None
    notes: Optional[str] = None
    expected_version: Optional[int] = Field(None, ge=1)

    @model_validator(mode="before")
    @classmethod
    def _accept_version_alias(cls, values: Any) -> Any:
        if isinstance(values, dict) and values.get("expected_version") is None and values.get("version") is not None:
            values = dict(values)
            values["expected_version"] = values["version"]
        return values

    @field_validator("notes", mode="before")
    @classmethod
    def _strip_notes(cls, v: Any) -> Optional[str]:
        return _strip_text(v) if isinstance(v, str) else v


class POInstallmentWaiveRequest(BaseModel):
    reason: str = Field(..., min_length=1, max_length=500)
    expected_version: Optional[int] = Field(None, ge=1)

    @model_validator(mode="before")
    @classmethod
    def _accept_version_alias(cls, values: Any) -> Any:
        if isinstance(values, dict) and values.get("expected_version") is None and values.get("version") is not None:
            values = dict(values)
            values["expected_version"] = values["version"]
        return values


@read_model
class POInstallmentResponse(LegacyRowTolerantModel):
    installment_id: int
    po_id: int
    po_number: Optional[str] = None
    sequence_no: int
    label: str
    percentage: float
    amount_fx: float
    paid_amount_fx: float
    remaining_amount_fx: float
    currency_code: str
    trigger_event: str
    due_days: int
    fixed_due_date: Optional[date] = None
    computed_due_date: Optional[date] = None
    is_overdue: bool = False
    days_overdue: int = 0
    status: str
    payment_request_id: Optional[int] = None
    paid_at: Optional[datetime] = None
    notes: Optional[str] = None
    version: int
    is_active: bool
    created_at: datetime
    created_by: Optional[str] = None
    updated_at: datetime
    updated_by: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class POInstallmentSummary(BaseModel):
    po_id: int
    po_number: str
    currency_code: str
    po_total_amount_fx: float
    total_percentage: float
    total_scheduled_fx: float
    total_paid_fx: float
    open_balance_fx: float
    overdue_count: int


class POInstallmentListResponse(BaseModel):
    items: List[POInstallmentResponse]
    summary: POInstallmentSummary


class POInstallmentOverdueListResponse(BaseModel):
    items: List[POInstallmentResponse]
    total: int
