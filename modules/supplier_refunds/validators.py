from typing import Any, Dict, FrozenSet

from fastapi import HTTPException, status

from modules.common import system_messages as sm
from modules.financial_approval.validators import fa_error
from modules.supplier_refunds.model import SupplierRefund

REFUND_DUE = "DUE"
REFUND_REQUESTED = "REQUESTED"
REFUND_RECEIVED = "RECEIVED"
REFUND_CLOSED = "CLOSED"

REFUND_STATUSES: FrozenSet[str] = frozenset({REFUND_DUE, REFUND_REQUESTED, REFUND_RECEIVED, REFUND_CLOSED})

SETTLEMENT_REFUND = "REFUND"
SETTLEMENT_CREDIT_NOTE = "CREDIT_NOTE"
SETTLEMENT_CARRY_FORWARD = "CARRY_FORWARD"
SETTLEMENT_TYPES: FrozenSet[str] = frozenset({
    SETTLEMENT_REFUND,
    SETTLEMENT_CREDIT_NOTE,
    SETTLEMENT_CARRY_FORWARD,
})

REFUND_ATTACHMENT_EXTENSIONS: FrozenSet[str] = frozenset({".pdf", ".png", ".jpg", ".jpeg"})


def sr_error(status_code: int, code: str, **params: Any) -> HTTPException:
    """Build a coded HTTPException whose code is registered in system_messages.CATALOG."""
    detail: Dict[str, Any] = {
        "code": code,
        "message": sm.render_en(code, params, "note"),
    }
    if params:
        detail["params"] = params
    return HTTPException(status_code=status_code, detail=detail)


def validate_settlement_type(value: str) -> str:
    normalized = (value or "").strip().upper()
    if normalized not in SETTLEMENT_TYPES:
        raise sr_error(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "SUPPLIER_REFUND_SETTLEMENT_TYPE_INVALID",
            settlement_type=value or "",
        )
    return normalized


def require_refund_status(item: SupplierRefund, allowed: FrozenSet[str], action: str) -> None:
    if item.status not in allowed:
        raise fa_error(
            status.HTTP_400_BAD_REQUEST,
            "REFUND_STATUS_INVALID",
            f"لا يمكن تنفيذ الإجراء ({action}) على مرتجع المورد {item.refund_code} وهو بحالة '{item.status}'.",
            refund_code=item.refund_code,
            status=item.status,
            action=action,
        )


def validate_received_amount(item: SupplierRefund, received_amount: float) -> None:
    expected = round(float(item.amount or 0.0), 2)
    if round(float(received_amount), 2) > expected:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"المبلغ المستلم ({received_amount:.2f}) لا يمكن أن يتجاوز مبلغ المرتجع المستحق ({expected:.2f} {item.currency}).",
        )
