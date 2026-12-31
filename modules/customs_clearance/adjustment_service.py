"""
FIX-03 (OWN-03): Post-lock immutable adjustment service for locked customs declarations.

Dual-approval workflow (explicit active role codes ONLY — no permission/admin bypass):
  PENDING_APPROVAL -> FINANCE_APPROVED (FINANCE_MANAGER | ADMIN | OPERATIONS_MANAGER)
                   -> APPROVED         (GENERAL_MANAGER ONLY — NO ADMIN!)
  PENDING_APPROVAL -> REJECTED         (step-1 roles OR GENERAL_MANAGER; no creator self-reject)
  FINANCE_APPROVED -> REJECTED         (GENERAL_MANAGER ONLY; no creator/step-1 self-reject)

Strict triple segregation of duties by stable users.user_id (ZERO admin bypass):
  - finance_approved_by_user_id != created_by_user_id (plus legacy casefold fallback)
  - gm_approved_by_user_id      != created_by_user_id (plus legacy casefold fallback)
  - gm_approved_by_user_id      != finance_approved_by_user_id (plus legacy casefold fallback)
  - Legacy unmapped rows (*_user_id IS NULL) fail closed with 409 CC_ADJUSTMENT_LEGACY_IDENTITY_UNMAPPED.
  - Also enforced at DB level via CHECK constraints.

Every approval/reject endpoint enforces 403 BEFORE 404.
"""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Iterable, List, Optional

from fastapi import status
from sqlalchemy.orm import Session

from modules.audit_logs.service import AuditLogService
from modules.common.errors import CodedHTTPException, best_effort
from modules.common.record_version import verify_and_bump_version_or_409
from modules.common.sequence_generator import next_yearly_code
from modules.common.system_messages import SysMsg, msg, render_en
from modules.common.validators import ensure_file_open
from modules.notifications.model import SystemNotification
from modules.users.model import User

from . import repository as repo
from .model import CustomsClearanceRecord, CustomsDeclarationAdjustment
from .schemas import CustomsDeclarationAdjustmentCreate

ADJUSTMENT_TYPES = ("DUTY_DIFFERENCE", "VALUATION", "EXEMPTION_REVERSAL", "OTHER")
STATUS_PENDING = "PENDING_APPROVAL"
STATUS_FINANCE_APPROVED = "FINANCE_APPROVED"
STATUS_APPROVED = "APPROVED"
STATUS_REJECTED = "REJECTED"

FIRST_APPROVER_ROLES = frozenset({"FINANCE_MANAGER", "ADMIN", "OPERATIONS_MANAGER"})
SECOND_APPROVER_ROLES = frozenset({"GENERAL_MANAGER"})

FIRST_APPROVER_LABEL = "FINANCE_MANAGER / ADMIN / OPERATIONS_MANAGER"
SECOND_APPROVER_LABEL = "GENERAL_MANAGER"
ANY_APPROVER_LABEL = "FINANCE_MANAGER / ADMIN / OPERATIONS_MANAGER / GENERAL_MANAGER"
STEP1_NOTIFY_ROLES = ("FINANCE_MANAGER", "OPERATIONS_MANAGER", "ADMIN")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _explicit_active_role_code(user: Optional[User]) -> Optional[str]:
    """Return the user's active explicit role code without any permission/admin bypass.

    Checks both ``user.is_active`` and ``assigned_role.is_active`` (not delegated to
    ``effective_role_code`` because that helper does not reject inactive assigned roles).
    """
    if user is None or not getattr(user, "is_active", False):
        return None
    assigned_role = getattr(user, "assigned_role", None)
    if assigned_role is not None:
        if not getattr(assigned_role, "is_active", False):
            return None
        code = (getattr(assigned_role, "role_code", None) or "").strip().upper()
        return code or None
    if getattr(user, "role_id", None) is not None:
        return None
    legacy = (getattr(user, "role", None) or "").strip().upper()
    return legacy or None


def _actor_username(actor: Optional[User], fallback: str = "System") -> str:
    name = (getattr(actor, "username", None) or "").strip() if actor is not None else ""
    return name or fallback


def _actor_user_id(actor: Optional[User]) -> Optional[int]:
    if actor is None:
        return None
    uid = getattr(actor, "user_id", None)
    return int(uid) if uid is not None else None


def _require_actor_identity(actor: Optional[User]) -> tuple[int, str, Optional[str]]:
    if actor is None or not getattr(actor, "is_active", False):
        raise _approval_required_error("authenticated active user")
    uid = _actor_user_id(actor)
    if uid is None:
        raise _approval_required_error("authenticated user with user_id")
    username = _actor_username(actor, fallback="")
    if not username:
        raise _approval_required_error("authenticated user with username")
    return uid, username, _explicit_active_role_code(actor)


def has_finance_approval_authority(db: Session, user: Optional[User]) -> bool:
    del db  # explicit active role check only; never query permission grants
    return _explicit_active_role_code(user) in FIRST_APPROVER_ROLES


def has_gm_approval_authority(db: Session, user: Optional[User]) -> bool:
    del db  # explicit active role check only; NO ADMIN / is_admin_user bypass
    return _explicit_active_role_code(user) in SECOND_APPROVER_ROLES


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


def _legacy_identity_unmapped_error(adjustment_code: str, missing_field: str) -> CodedHTTPException:
    m = msg(
        "CC_ADJUSTMENT_LEGACY_IDENTITY_UNMAPPED",
        adjustment_code=adjustment_code,
        missing_field=missing_field,
    )
    return CodedHTTPException(
        status.HTTP_409_CONFLICT,
        m.code,
        render_en(m.code, m.params, "note"),
        adjustment_code=adjustment_code,
        missing_field=missing_field,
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
    reason_note: Optional[str] = None,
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
            import_file_id=adj.import_file_id,
            reason_note=reason_note,
            commit=False,
        )
        db.commit()

    best_effort(db, _write, f"Adjustment audit log {action} {adj.adjustment_code}")


def _notify_roles(
    db: Session,
    adj: CustomsDeclarationAdjustment,
    m: SysMsg,
    target_roles: Iterable[Optional[str]],
    severity: str = "INFO",
) -> None:
    deduped = list(dict.fromkeys(r.strip().upper() for r in target_roles if r and r.strip()))
    if not deduped:
        deduped = ["ALL"]

    title = render_en(m.code, m.params, "title")[:200]
    body = render_en(m.code, m.params, "body")

    def _write() -> None:
        for role_code in deduped:
            db.add(
                SystemNotification(
                    title=title,
                    message=body,
                    severity=severity,
                    category="CUSTOMS_ADJUSTMENT",
                    entity_type="CustomsDeclarationAdjustment",
                    entity_id=adj.adjustment_id,
                    target_role=role_code,
                    msg_code=m.code,
                    msg_params=m.params,
                )
            )
        db.commit()

    best_effort(db, _write, f"Adjustment notification {m.code} {adj.adjustment_code}")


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
    actor_user: User,
) -> CustomsDeclarationAdjustment:
    """Create a post-lock declaration adjustment entry (explicitly allowed on locked declarations)."""
    actor_uid, actor_name, actor_role = _require_actor_identity(actor_user)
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

    now = _now()
    code = next_yearly_code(db, CustomsDeclarationAdjustment.adjustment_code, "ADJ", pad=4)
    adj = CustomsDeclarationAdjustment(
        adjustment_code=code,
        customs_clearance_id=record.customs_clearance_id,
        import_file_id=record.import_file_id,
        adjustment_type=adj_type,
        amount_delta_egp=Decimal(str(payload.amount_delta_egp)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
        reason=reason,
        supporting_document_ref=(payload.supporting_document_ref or "").strip() or None,
        created_by=actor_name,
        created_by_user_id=actor_uid,
        created_by_role_code=actor_role,
        status=STATUS_PENDING,
        is_active=True,
        created_at=now,
        updated_at=now,
        updated_by=actor_name,
        updated_by_user_id=actor_uid,
    )
    db.add(adj)
    db.commit()
    db.refresh(adj)

    _audit_adjustment(
        db,
        adj,
        "ADJUSTMENT_CREATED",
        actor_name,
        new_data={
            "customs_clearance_id": adj.customs_clearance_id,
            "adjustment_type": adj.adjustment_type,
            "amount_delta_egp": str(adj.amount_delta_egp),
            "reason": adj.reason,
            "supporting_document_ref": adj.supporting_document_ref,
            "status": adj.status,
            "created_by_user_id": actor_uid,
            "created_by_role_code": actor_role,
        },
        reason_note=adj.reason,
    )
    _notify_roles(
        db,
        adj,
        msg(
            "CC_ADJUSTMENT_CREATED_NOTIFY",
            adjustment_code=adj.adjustment_code,
            adjustment_type=adj.adjustment_type,
            amount_delta_egp=str(adj.amount_delta_egp),
            created_by=actor_name,
        ),
        STEP1_NOTIFY_ROLES,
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
    expected_version: Optional[int] = None,
) -> CustomsDeclarationAdjustment:
    """Step 1 approval: explicit active FINANCE_MANAGER / ADMIN / OPERATIONS_MANAGER only.

    Enforces 403-before-404, fail-closed legacy identity check, and strict SoD by users.user_id.
    """
    if not has_finance_approval_authority(db, actor_user):
        raise _approval_required_error(required_role=FIRST_APPROVER_LABEL)

    adj = _get_active_adjustment_or_404(db, adjustment_id)
    _ensure_parent_clearance_and_file_open(db, adj.customs_clearance_id)
    if adj.status != STATUS_PENDING:
        raise _invalid_status_error("approve-finance", adj.adjustment_code, adj.status)

    if adj.created_by_user_id is None:
        raise _legacy_identity_unmapped_error(adj.adjustment_code, "created_by_user_id")

    actor_uid, actor_name, actor_role = _require_actor_identity(actor_user)
    if actor_uid == adj.created_by_user_id or actor_name.casefold() == (adj.created_by or "").casefold():
        raise _sod_denied_error(adj.adjustment_code, "creator cannot perform finance approval")

    verify_and_bump_version_or_409(
        adj, expected_version, table_name="customs_declaration_adjustments", db=db
    )

    old_status = adj.status
    now = _now()
    adj.finance_approved_by = actor_name
    adj.finance_approved_by_user_id = actor_uid
    adj.finance_approved_by_role_code = actor_role
    adj.finance_approved_at = now
    adj.status = STATUS_FINANCE_APPROVED
    adj.updated_at = now
    adj.updated_by = actor_name
    adj.updated_by_user_id = actor_uid
    db.commit()
    db.refresh(adj)

    _audit_adjustment(
        db,
        adj,
        "ADJUSTMENT_FINANCE_APPROVED",
        actor_name,
        old_data={"status": old_status},
        new_data={
            "status": adj.status,
            "finance_approved_by": actor_name,
            "finance_approved_by_user_id": actor_uid,
            "finance_approved_by_role_code": actor_role,
            "finance_approved_at": now.isoformat(),
        },
        reason_note=adj.reason,
    )
    _notify_roles(
        db,
        adj,
        msg(
            "CC_ADJUSTMENT_FINANCE_APPROVED_NOTIFY",
            adjustment_code=adj.adjustment_code,
            finance_approved_by=actor_name,
        ),
        ("GENERAL_MANAGER",),
    )
    db.refresh(adj)
    return adj


def approve_gm(
    db: Session,
    adjustment_id: int,
    actor_user: User,
    expected_version: Optional[int] = None,
) -> CustomsDeclarationAdjustment:
    """Step 2 approval: explicit active GENERAL_MANAGER ONLY (NO ADMIN!).

    ZERO self-approval bypass. Enforces 403-before-404, fail-closed legacy identity checks,
    and strict triple SoD by users.user_id.
    """
    if not has_gm_approval_authority(db, actor_user):
        raise _approval_required_error(required_role=SECOND_APPROVER_LABEL)

    adj = _get_active_adjustment_or_404(db, adjustment_id)
    _ensure_parent_clearance_and_file_open(db, adj.customs_clearance_id)
    if adj.status != STATUS_FINANCE_APPROVED:
        raise _invalid_status_error("approve-gm", adj.adjustment_code, adj.status)

    if adj.created_by_user_id is None:
        raise _legacy_identity_unmapped_error(adj.adjustment_code, "created_by_user_id")
    if adj.finance_approved_by_user_id is None:
        raise _legacy_identity_unmapped_error(adj.adjustment_code, "finance_approved_by_user_id")

    actor_uid, actor_name, actor_role = _require_actor_identity(actor_user)
    if actor_uid == adj.created_by_user_id or actor_name.casefold() == (adj.created_by or "").casefold():
        raise _sod_denied_error(adj.adjustment_code, "creator cannot perform GM approval")
    if actor_uid == adj.finance_approved_by_user_id or (
        adj.finance_approved_by and actor_name.casefold() == adj.finance_approved_by.casefold()
    ):
        raise _sod_denied_error(adj.adjustment_code, "finance approver cannot perform GM approval")

    verify_and_bump_version_or_409(
        adj, expected_version, table_name="customs_declaration_adjustments", db=db
    )

    old_status = adj.status
    now = _now()
    adj.gm_approved_by = actor_name
    adj.gm_approved_by_user_id = actor_uid
    adj.gm_approved_by_role_code = actor_role
    adj.gm_approved_at = now
    adj.status = STATUS_APPROVED
    adj.updated_at = now
    adj.updated_by = actor_name
    adj.updated_by_user_id = actor_uid
    db.commit()
    db.refresh(adj)

    _audit_adjustment(
        db,
        adj,
        "ADJUSTMENT_GM_APPROVED",
        actor_name,
        old_data={"status": old_status},
        new_data={
            "status": adj.status,
            "gm_approved_by": actor_name,
            "gm_approved_by_user_id": actor_uid,
            "gm_approved_by_role_code": actor_role,
            "gm_approved_at": now.isoformat(),
        },
        reason_note=adj.reason,
    )
    _notify_roles(
        db,
        adj,
        msg(
            "CC_ADJUSTMENT_FINAL_APPROVED_NOTIFY",
            adjustment_code=adj.adjustment_code,
            gm_approved_by=actor_name,
        ),
        (adj.created_by_role_code, adj.finance_approved_by_role_code),
    )
    db.refresh(adj)
    return adj


def reject_adjustment(
    db: Session,
    adjustment_id: int,
    actor_user: User,
    rejection_reason: str,
    expected_version: Optional[int] = None,
) -> CustomsDeclarationAdjustment:
    """Reject a PENDING_APPROVAL or FINANCE_APPROVED adjustment (stage-bound, DEC-F03-01).

    - PENDING_APPROVAL: step-1 roles or GENERAL_MANAGER.
    - FINANCE_APPROVED: GENERAL_MANAGER only.
    - Creator (and step-1 approver on FINANCE_APPROVED) cannot self-reject.
    Enforces 403-before-404.
    """
    if not has_any_approval_authority(db, actor_user):
        raise _approval_required_error(required_role=ANY_APPROVER_LABEL)

    adj = _get_active_adjustment_or_404(db, adjustment_id)
    _ensure_parent_clearance_and_file_open(db, adj.customs_clearance_id)
    if adj.status not in (STATUS_PENDING, STATUS_FINANCE_APPROVED):
        raise _invalid_status_error("reject", adj.adjustment_code, adj.status)

    if adj.status == STATUS_FINANCE_APPROVED and not has_gm_approval_authority(db, actor_user):
        raise _approval_required_error(required_role=SECOND_APPROVER_LABEL, adjustment_code=adj.adjustment_code)

    clean_reason = (rejection_reason or "").strip()
    if len(clean_reason) < 3:
        raise CodedHTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "CC_ADJUSTMENT_REJECTION_REASON_REQUIRED",
            "سبب رفض قيد التعديل الجمركي إلزامي (3 أحرف على الأقل).",
        )

    if adj.created_by_user_id is None:
        raise _legacy_identity_unmapped_error(adj.adjustment_code, "created_by_user_id")
    if adj.status == STATUS_FINANCE_APPROVED and adj.finance_approved_by_user_id is None:
        raise _legacy_identity_unmapped_error(adj.adjustment_code, "finance_approved_by_user_id")

    actor_uid, actor_name, actor_role = _require_actor_identity(actor_user)
    if (adj.created_by_user_id is not None and actor_uid == adj.created_by_user_id) or (
        actor_name.casefold() == (adj.created_by or "").casefold()
    ):
        raise _sod_denied_error(adj.adjustment_code, "creator cannot reject their own adjustment")
    if adj.status == STATUS_FINANCE_APPROVED and (
        (adj.finance_approved_by_user_id is not None and actor_uid == adj.finance_approved_by_user_id)
        or (adj.finance_approved_by and actor_name.casefold() == adj.finance_approved_by.casefold())
    ):
        raise _sod_denied_error(
            adj.adjustment_code,
            "finance approver cannot reject their own finance-approved adjustment",
        )

    verify_and_bump_version_or_409(
        adj, expected_version, table_name="customs_declaration_adjustments", db=db
    )

    old_status = adj.status
    now = _now()
    adj.rejected_by = actor_name
    adj.rejected_by_user_id = actor_uid
    adj.rejected_by_role_code = actor_role
    adj.rejected_at = now
    adj.rejection_reason = clean_reason
    adj.status = STATUS_REJECTED
    adj.updated_at = now
    adj.updated_by = actor_name
    adj.updated_by_user_id = actor_uid
    db.commit()
    db.refresh(adj)

    _audit_adjustment(
        db,
        adj,
        "ADJUSTMENT_REJECTED",
        actor_name,
        old_data={"status": old_status},
        new_data={
            "status": adj.status,
            "rejected_by": actor_name,
            "rejected_by_user_id": actor_uid,
            "rejected_by_role_code": actor_role,
            "rejected_at": now.isoformat(),
            "rejection_reason": clean_reason,
        },
        reason_note=clean_reason,
    )
    notify_targets = (
        (adj.created_by_role_code,)
        if old_status == STATUS_PENDING
        else (adj.created_by_role_code, adj.finance_approved_by_role_code)
    )
    _notify_roles(
        db,
        adj,
        msg(
            "CC_ADJUSTMENT_REJECTED_NOTIFY",
            adjustment_code=adj.adjustment_code,
            rejected_by=actor_name,
            reason=clean_reason,
        ),
        notify_targets,
        severity="WARNING",
    )
    db.refresh(adj)
    return adj
