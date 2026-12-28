"""
Batch 4B: Post-lock immutable adjustment service for locked customs declarations.

Dual-approval workflow:
  PENDING_APPROVAL -> FINANCE_APPROVED (FINANCE_OFFICER role or financial_approval.approve)
                   -> APPROVED         (GENERAL_MANAGER or ADMIN role)
  PENDING_APPROVAL / FINANCE_APPROVED -> REJECTED (finance or GM authority, non-empty reason)

Strict segregation of duties (ZERO admin self-approval bypass):
  - finance_approved_by.casefold() != created_by.casefold()
  - gm_approved_by.casefold() != created_by.casefold()
  - gm_approved_by.casefold() != finance_approved_by.casefold()
  - Also enforced at DB level via CHECK constraints.

Every approval/reject endpoint enforces 403 BEFORE 404.
"""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import List, Optional

from fastapi import status
from sqlalchemy.orm import Session

from modules.audit_logs.service import AuditLogService
from modules.auth.permissions import effective_role_code, has_user_permission, is_admin_user
from modules.common.errors import CodedHTTPException, best_effort
from modules.common.sequence_generator import next_yearly_code
from modules.common.system_messages import msg, render_en
from modules.common.validators import ensure_file_open
from modules.users.model import User

from . import repository as repo
from .model import CustomsClearanceRecord, CustomsDeclarationAdjustment
from .schemas import CustomsDeclarationAdjustmentCreate

ADJUSTMENT_TYPES = ("DUTY_DIFFERENCE", "VALUATION", "EXEMPTION_REVERSAL", "OTHER")
STATUS_PENDING = "PENDING_APPROVAL"
STATUS_FINANCE_APPROVED = "FINANCE_APPROVED"
STATUS_APPROVED = "APPROVED"
STATUS_REJECTED = "REJECTED"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _actor_username(actor: Optional[User], fallback: str = "System") -> str:
    name = (getattr(actor, "username", None) or "").strip() if actor is not None else ""
    return name or fallback


def has_finance_approval_authority(db: Session, user: Optional[User]) -> bool:
    if user is None or not getattr(user, "is_active", True):
        return False
    role_code = (effective_role_code(user) or "").strip().upper()
    if role_code == "FINANCE_OFFICER":
        return True
    return has_user_permission(db, user, "financial_approval.approve")


def has_gm_approval_authority(db: Session, user: Optional[User]) -> bool:
    if user is None or not getattr(user, "is_active", True):
        return False
    role_code = (effective_role_code(user) or "").strip().upper()
    return role_code in ("GENERAL_MANAGER", "ADMIN") or is_admin_user(user)


def has_any_approval_authority(db: Session, user: Optional[User]) -> bool:
    return has_finance_approval_authority(db, user) or has_gm_approval_authority(db, user)


def _approval_required_error(required_role: str, adjustment_code: str = "-") -> CodedHTTPException:
    m = msg("CC_ADJUSTMENT_APPROVAL_REQUIRED", required_role=required_role, adjustment_code=adjustment_code)
    return CodedHTTPException(
        status.HTTP_403_FORBIDDEN,
        m.code,
        render_en(m.code, m.params, "note"),
        required_role=required_role,
        adjustment_code=adjustment_code,
    )


def _sod_denied_error(adjustment_code: str, reason: str) -> CodedHTTPException:
    m = msg("CC_ADJUSTMENT_SOD_DENIED", adjustment_code=adjustment_code, reason=reason)
    return CodedHTTPException(
        status.HTTP_403_FORBIDDEN,
        m.code,
        render_en(m.code, m.params, "note"),
        adjustment_code=adjustment_code,
        reason=reason,
    )


def _not_found_error(adjustment_id: int) -> CodedHTTPException:
    m = msg("CC_ADJUSTMENT_NOT_FOUND", adjustment_id=adjustment_id)
    return CodedHTTPException(
        status.HTTP_404_NOT_FOUND,
        m.code,
        render_en(m.code, m.params, "note"),
        adjustment_id=adjustment_id,
    )


def _invalid_status_error(action: str, adjustment_code: str, current_status: str) -> CodedHTTPException:
    m = msg(
        "CC_ADJUSTMENT_INVALID_STATUS",
        action=action,
        adjustment_code=adjustment_code,
        current_status=current_status,
    )
    return CodedHTTPException(
        status.HTTP_409_CONFLICT,
        m.code,
        render_en(m.code, m.params, "note"),
        action=action,
        adjustment_code=adjustment_code,
        current_status=current_status,
    )


def _audit_adjustment(
    db: Session,
    adj: CustomsDeclarationAdjustment,
    action: str,
    performed_by: str,
    old_data: Optional[dict] = None,
    new_data: Optional[dict] = None,
) -> None:
    def _write() -> None:
        AuditLogService(db).log_activity(
            entity_type="CustomsDeclarationAdjustment",
            entity_id=adj.adjustment_id,
            entity_code=adj.adjustment_code,
            action=action,
            old_data=old_data,
            new_data=new_data,
            performed_by=performed_by,
        )
        db.commit()

    best_effort(db, _write, f"Adjustment audit log {action} {adj.adjustment_code}")


def _get_active_clearance_or_404(db: Session, customs_clearance_id: int) -> CustomsClearanceRecord:
    record = repo.get_customs_clearance_by_id(db, customs_clearance_id)
    if record is None:
        raise CodedHTTPException(
            status.HTTP_404_NOT_FOUND,
            "CC_CLEARANCE_NOT_FOUND",
            "سجل التخليص الجمركي غير موجود.",
        )
    return record


def _get_active_adjustment_or_404(db: Session, adjustment_id: int) -> CustomsDeclarationAdjustment:
    adj = (
        db.query(CustomsDeclarationAdjustment)
        .filter(
            CustomsDeclarationAdjustment.adjustment_id == adjustment_id,
            CustomsDeclarationAdjustment.is_active == True,  # noqa: E712
        )
        .first()
    )
    if adj is None:
        raise _not_found_error(adjustment_id)
    return adj


def list_adjustments(db: Session, customs_clearance_id: int) -> List[CustomsDeclarationAdjustment]:
    """Read-only list of active post-lock adjustments for a customs clearance record."""
    _get_active_clearance_or_404(db, customs_clearance_id)
    return (
        db.query(CustomsDeclarationAdjustment)
        .filter(
            CustomsDeclarationAdjustment.customs_clearance_id == customs_clearance_id,
            CustomsDeclarationAdjustment.is_active == True,  # noqa: E712
        )
        .order_by(CustomsDeclarationAdjustment.adjustment_id.desc())
        .all()
    )


def create_adjustment(
    db: Session,
    customs_clearance_id: int,
    payload: CustomsDeclarationAdjustmentCreate,
    user: str,
) -> CustomsDeclarationAdjustment:
    """Create a post-lock declaration adjustment entry (explicitly allowed on locked declarations)."""
    record = _get_active_clearance_or_404(db, customs_clearance_id)
    ensure_file_open(db, record.import_file_id)

    adj_type = (payload.adjustment_type or "").strip().upper()
    if adj_type not in ADJUSTMENT_TYPES:
        raise CodedHTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "CC_ADJUSTMENT_INVALID_TYPE",
            f"نوع التعديل غير صالح: {adj_type}",
        )
    reason = (payload.reason or "").strip()
    if not reason:
        raise CodedHTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "CC_ADJUSTMENT_REASON_REQUIRED",
            "سبب التعديل الجمركي إلزامي ولا يمكن أن يكون فارغاً.",
        )

    actor = (user or "").strip() or "System"
    now = _now()
    code = next_yearly_code(db, CustomsDeclarationAdjustment.adjustment_code, "ADJ", pad=4)
    adj = CustomsDeclarationAdjustment(
        adjustment_code=code,
        customs_clearance_id=record.customs_clearance_id,
        import_file_id=record.import_file_id,
        adjustment_type=adj_type,
        amount_delta_egp=Decimal(str(payload.amount_delta_egp)).quantize(Decimal("0.01")),
        reason=reason,
        supporting_document_ref=(payload.supporting_document_ref or "").strip() or None,
        created_by=actor,
        status=STATUS_PENDING,
        is_active=True,
        created_at=now,
        updated_at=now,
        updated_by=actor,
    )
    db.add(adj)
    db.commit()
    db.refresh(adj)

    _audit_adjustment(
        db,
        adj,
        "ADJUSTMENT_CREATED",
        actor,
        new_data={
            "customs_clearance_id": adj.customs_clearance_id,
            "adjustment_type": adj.adjustment_type,
            "amount_delta_egp": str(adj.amount_delta_egp),
            "reason": adj.reason,
            "supporting_document_ref": adj.supporting_document_ref,
            "status": adj.status,
        },
    )
    db.refresh(adj)
    return adj


def _ensure_parent_clearance_and_file_open(db: Session, customs_clearance_id: int) -> CustomsClearanceRecord:
    record = _get_active_clearance_or_404(db, customs_clearance_id)
    ensure_file_open(db, record.import_file_id)
    return record


def approve_finance(
    db: Session,
    adjustment_id: int,
    actor_user: User,
) -> CustomsDeclarationAdjustment:
    """Step 1 approval: Finance Officer or financial_approval.approve. Enforces 403-before-404 and strict SoD."""
    if not has_finance_approval_authority(db, actor_user):
        raise _approval_required_error("FINANCE_OFFICER / financial_approval.approve")

    adj = _get_active_adjustment_or_404(db, adjustment_id)
    _ensure_parent_clearance_and_file_open(db, adj.customs_clearance_id)
    if adj.status != STATUS_PENDING:
        raise _invalid_status_error("approve-finance", adj.adjustment_code, adj.status)

    actor = _actor_username(actor_user)
    if actor.casefold() == (adj.created_by or "").casefold():
        raise _sod_denied_error(adj.adjustment_code, "creator cannot perform finance approval")

    old_status = adj.status
    now = _now()
    adj.finance_approved_by = actor
    adj.finance_approved_at = now
    adj.status = STATUS_FINANCE_APPROVED
    adj.updated_at = now
    adj.updated_by = actor
    db.commit()
    db.refresh(adj)

    _audit_adjustment(
        db,
        adj,
        "ADJUSTMENT_FINANCE_APPROVED",
        actor,
        old_data={"status": old_status},
        new_data={
            "status": adj.status,
            "finance_approved_by": actor,
            "finance_approved_at": now.isoformat(),
        },
    )
    db.refresh(adj)
    return adj


def approve_gm(
    db: Session,
    adjustment_id: int,
    actor_user: User,
) -> CustomsDeclarationAdjustment:
    """Step 2 approval: General Manager or Admin. ZERO admin self-approval bypass! Enforces 403-before-404 and strict SoD."""
    if not has_gm_approval_authority(db, actor_user):
        raise _approval_required_error("GENERAL_MANAGER / ADMIN")

    adj = _get_active_adjustment_or_404(db, adjustment_id)
    _ensure_parent_clearance_and_file_open(db, adj.customs_clearance_id)
    if adj.status != STATUS_FINANCE_APPROVED:
        raise _invalid_status_error("approve-gm", adj.adjustment_code, adj.status)

    actor = _actor_username(actor_user)
    if actor.casefold() == (adj.created_by or "").casefold():
        raise _sod_denied_error(adj.adjustment_code, "creator cannot perform GM approval")
    if adj.finance_approved_by and actor.casefold() == adj.finance_approved_by.casefold():
        raise _sod_denied_error(adj.adjustment_code, "finance approver cannot perform GM approval")

    old_status = adj.status
    now = _now()
    adj.gm_approved_by = actor
    adj.gm_approved_at = now
    adj.status = STATUS_APPROVED
    adj.updated_at = now
    adj.updated_by = actor
    db.commit()
    db.refresh(adj)

    _audit_adjustment(
        db,
        adj,
        "ADJUSTMENT_GM_APPROVED",
        actor,
        old_data={"status": old_status},
        new_data={
            "status": adj.status,
            "gm_approved_by": actor,
            "gm_approved_at": now.isoformat(),
        },
    )
    db.refresh(adj)
    return adj


def reject_adjustment(
    db: Session,
    adjustment_id: int,
    actor_user: User,
    rejection_reason: str,
) -> CustomsDeclarationAdjustment:
    """Reject a PENDING_APPROVAL or FINANCE_APPROVED adjustment. Enforces 403-before-404."""
    if not has_any_approval_authority(db, actor_user):
        raise _approval_required_error("FINANCE_OFFICER / GENERAL_MANAGER / ADMIN")

    adj = _get_active_adjustment_or_404(db, adjustment_id)
    _ensure_parent_clearance_and_file_open(db, adj.customs_clearance_id)
    if adj.status not in (STATUS_PENDING, STATUS_FINANCE_APPROVED):
        raise _invalid_status_error("reject", adj.adjustment_code, adj.status)

    clean_reason = (rejection_reason or "").strip()
    if len(clean_reason) < 3:
        raise CodedHTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "CC_ADJUSTMENT_REJECTION_REASON_REQUIRED",
            "سبب رفض قيد التعديل الجمركي إلزامي (3 أحرف على الأقل).",
        )

    old_status = adj.status
    actor = _actor_username(actor_user)
    now = _now()
    adj.rejected_by = actor
    adj.rejected_at = now
    adj.rejection_reason = clean_reason
    adj.status = STATUS_REJECTED
    adj.updated_at = now
    adj.updated_by = actor
    db.commit()
    db.refresh(adj)

    _audit_adjustment(
        db,
        adj,
        "ADJUSTMENT_REJECTED",
        actor,
        old_data={"status": old_status},
        new_data={
            "status": adj.status,
            "rejected_by": actor,
            "rejected_at": now.isoformat(),
            "rejection_reason": clean_reason,
        },
    )
    db.refresh(adj)
    return adj
