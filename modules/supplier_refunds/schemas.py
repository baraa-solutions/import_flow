from datetime import date, datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

from modules.common.legacy_rows import LegacyRowTolerantModel, read_model


class _VersionedActionModel(BaseModel):
    expected_version: Optional[int] = Field(default=None, ge=1)

    @model_validator(mode="before")
    @classmethod
    def _accept_version_alias(cls, values: Any) -> Any:
        if isinstance(values, dict) and values.get("expected_version") is None and values.get("version") is not None:
            values = dict(values)
            values["expected_version"] = values["version"]
        return values


class SupplierRefundCreate(BaseModel):
    import_file_id: int
    po_id: Optional[int] = None
    supplier_id: Optional[int] = None
    supplier_name: Optional[str] = None
    payment_id: Optional[int] = None
    swift_reference_no: str = Field(..., min_length=1, max_length=100)
    bank_id: Optional[int] = None
    bank_name: Optional[str] = None
    amount: float = Field(..., gt=0.0)
    currency: str = Field(..., min_length=3, max_length=10)
    due_date: Optional[date] = None
    notes: Optional[str] = None


class SupplierRefundRequestUpdate(_VersionedActionModel):
    notes: Optional[str] = None


class SupplierRefundReceiveUpdate(_VersionedActionModel):
    received_amount: float = Field(..., gt=0.0)
    received_date: Optional[date] = None
    close_refund: bool = False
    notes: Optional[str] = None


class SupplierRefundProposeSettlementRequest(_VersionedActionModel):
    settlement_type: str = Field(..., min_length=1, max_length=30)
    settlement_attachment_path: Optional[str] = Field(default=None, max_length=500)
    credit_note_invoice_id: Optional[int] = Field(default=None, ge=1)
    carried_to_import_file_id: Optional[int] = Field(default=None, ge=1)
    notes: Optional[str] = None


class SupplierRefundApproveSettlementRequest(_VersionedActionModel):
    received_amount: Optional[float] = Field(default=None, gt=0.0)
    received_date: Optional[date] = None
    notes: Optional[str] = None


class SupplierRefundCloseRequest(_VersionedActionModel):
    notes: Optional[str] = None


@read_model
class SupplierRefundResponse(LegacyRowTolerantModel):
    refund_id: int
    refund_code: str
    import_file_id: int
    import_file_code: Optional[str] = None
    po_id: Optional[int] = None
    supplier_id: Optional[int] = None
    supplier_name: Optional[str] = None
    payment_id: Optional[int] = None
    swift_reference_no: str
    bank_id: Optional[int] = None
    bank_name: Optional[str] = None
    amount: Optional[float] = None
    currency: str
    due_date: Optional[date] = None
    status: str
    requested_date: Optional[date] = None
    requested_by: Optional[str] = None
    received_amount: Optional[float] = None
    received_date: Optional[date] = None
    closed_date: Optional[date] = None
    notes: Optional[str] = None
    settlement_type: Optional[str] = None
    settlement_attachment_path: Optional[str] = None
    settlement_attachment_uploaded_by: Optional[str] = None
    credit_note_invoice_id: Optional[int] = None
    carried_to_import_file_id: Optional[int] = None
    finance_approved_by: Optional[str] = None
    finance_approved_at: Optional[datetime] = None
    alert_notification_id: Optional[int] = None
    smart_task_id: Optional[int] = None
    settlement_proposed_by: Optional[str] = None
    settlement_proposed_at: Optional[datetime] = None
    is_finance_approved: bool = False
    version: int = 1
    is_active: bool = True
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    created_by: Optional[str] = None
    updated_by: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)
