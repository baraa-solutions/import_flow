from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from database.database import get_db
from modules.auth.permissions import require_permission
from modules.supplier_refunds.schemas import (
    SupplierRefundCreate,
    SupplierRefundReceiveUpdate,
    SupplierRefundRequestUpdate,
    SupplierRefundResponse,
)
from modules.supplier_refunds.service import (
    close_supplier_refund_service,
    create_supplier_refund_service,
    get_supplier_refund_service,
    list_supplier_refunds_service,
    receive_supplier_refund_service,
    request_supplier_refund_service,
    summary_for_file,
)
from modules.users.model import User

router = APIRouter(
    prefix="/api/v1/supplier-refunds",
    tags=["Supplier Refunds"],
    dependencies=[Depends(require_permission("financial_approval.view"))],
)

can_view = require_permission("financial_approval.view")
can_manage = require_permission("financial_approval.manage")


@router.get("", response_model=List[SupplierRefundResponse])
def list_supplier_refunds(
    import_file_id: Optional[int] = Query(None),
    status: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    _: User = Depends(can_view),
):
    return list_supplier_refunds_service(db, import_file_id=import_file_id, status_filter=status)


@router.post("", response_model=SupplierRefundResponse, status_code=status.HTTP_201_CREATED)
def create_supplier_refund(
    payload: SupplierRefundCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_manage),
):
    return create_supplier_refund_service(db, payload, actor=current_user.username)


@router.get("/by-file/{import_file_id}/summary", response_model=Dict[str, Any])
def get_supplier_refund_summary_by_file(
    import_file_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(can_view),
):
    return summary_for_file(db, import_file_id)


@router.get("/{refund_id}", response_model=SupplierRefundResponse)
def get_supplier_refund(
    refund_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(can_view),
):
    return get_supplier_refund_service(db, refund_id)


@router.post("/{refund_id}/request", response_model=SupplierRefundResponse)
def request_supplier_refund(
    refund_id: int,
    payload: SupplierRefundRequestUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_manage),
):
    return request_supplier_refund_service(db, refund_id, notes=payload.notes, actor=current_user.username)


@router.post("/{refund_id}/receive", response_model=SupplierRefundResponse)
def receive_supplier_refund(
    refund_id: int,
    payload: SupplierRefundReceiveUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_manage),
):
    return receive_supplier_refund_service(db, refund_id, payload, actor=current_user.username)


@router.post("/{refund_id}/close", response_model=SupplierRefundResponse)
def close_supplier_refund(
    refund_id: int,
    payload: Optional[SupplierRefundRequestUpdate] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_manage),
):
    return close_supplier_refund_service(db, refund_id, notes=payload.notes if payload else None, actor=current_user.username)
