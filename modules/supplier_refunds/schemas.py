from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from modules.common.legacy_rows import LegacyRowTolerantModel, read_model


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


class SupplierRefundRequestUpdate(BaseModel):
    notes: Optional[str] = None


class SupplierRefundReceiveUpdate(BaseModel):
    received_amount: float = Field(..., gt=0.0)
    received_date: Optional[date] = None
    close_refund: bool = False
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
    is_active: bool = True
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    created_by: Optional[str] = None
    updated_by: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)
