"""FastAPI router for PO Payment Installments (D01)."""

from typing import Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from database.database import get_db
from modules.auth.permissions import require_any_permission, require_permission
from modules.auth.router import get_current_user
from modules.purchase_orders.installment_schemas import (
    POInstallmentCreate,
    POInstallmentListResponse,
    POInstallmentOverdueListResponse,
    POInstallmentRecordPaymentRequest,
    POInstallmentResponse,
    POInstallmentScheduleReplace,
    POInstallmentUpdate,
    POInstallmentWaiveRequest,
)
from modules.purchase_orders.installment_service import POInstallmentService
from modules.users.model import User

po_installments_router = APIRouter(
    prefix="/api/v1",
    tags=["PO Payment Installments"],
    dependencies=[Depends(get_current_user)],
)


@po_installments_router.get(
    "/purchase-orders/{po_id}/installments",
    response_model=POInstallmentListResponse,
)
def list_po_installments(
    po_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_any_permission("purchase_orders.view", "financial_approval.view")),
):
    return POInstallmentService(db).list_for_po(po_id)


@po_installments_router.post(
    "/purchase-orders/{po_id}/installments",
    response_model=POInstallmentResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_po_installment(
    po_id: int,
    data: POInstallmentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_any_permission("purchase_orders.edit", "financial_approval.manage")),
):
    return POInstallmentService(db).add_installment(po_id, data, actor=current_user.username)


@po_installments_router.put(
    "/purchase-orders/{po_id}/installments/schedule",
    response_model=POInstallmentListResponse,
)
def replace_po_installment_schedule(
    po_id: int,
    data: POInstallmentScheduleReplace,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_any_permission("purchase_orders.edit", "financial_approval.manage")),
):
    return POInstallmentService(db).replace_schedule(po_id, data, actor=current_user.username)


@po_installments_router.get(
    "/po-installments/overdue",
    response_model=POInstallmentOverdueListResponse,
)
def list_overdue_po_installments(
    po_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_any_permission("purchase_orders.view", "financial_approval.view")),
):
    return POInstallmentService(db).list_overdue(po_id=po_id)


@po_installments_router.put(
    "/po-installments/{installment_id}",
    response_model=POInstallmentResponse,
)
def update_po_installment(
    installment_id: int,
    data: POInstallmentUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_any_permission("purchase_orders.edit", "financial_approval.manage")),
):
    return POInstallmentService(db).update_installment(installment_id, data, actor=current_user.username)


@po_installments_router.delete(
    "/po-installments/{installment_id}",
    response_model=POInstallmentResponse,
)
def delete_po_installment(
    installment_id: int,
    expected_version: Optional[int] = Query(None, ge=1),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_any_permission("purchase_orders.edit", "financial_approval.manage")),
):
    return POInstallmentService(db).delete_installment(
        installment_id, actor=current_user.username, expected_version=expected_version
    )


@po_installments_router.post(
    "/po-installments/{installment_id}/record-payment",
    response_model=POInstallmentResponse,
)
def record_po_installment_payment(
    installment_id: int,
    data: POInstallmentRecordPaymentRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_any_permission("financial_approval.manage", "purchase_orders.edit")),
):
    return POInstallmentService(db).record_payment(installment_id, data, actor=current_user.username)


@po_installments_router.post(
    "/po-installments/{installment_id}/waive",
    response_model=POInstallmentResponse,
)
def waive_po_installment(
    installment_id: int,
    data: POInstallmentWaiveRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("financial_approval.approve")),
):
    return POInstallmentService(db).waive_installment(installment_id, data, actor=current_user.username)
