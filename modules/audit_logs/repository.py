"""Repository helpers for editable audit change reasons."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from modules.common.concurrency import begin_write_tx, cas_update

from .model import AuditChangeReason


def is_unique_violation(exc: IntegrityError) -> bool:
    orig = getattr(exc, "orig", exc)
    msg = str(orig).lower()
    return "unique constraint" in msg or "duplicate key" in msg or "unique failed" in msg


_is_unique_violation = is_unique_violation


def list_change_reasons(db: Session, *, include_inactive: bool = False) -> List[AuditChangeReason]:
    query = db.query(AuditChangeReason)
    if not include_inactive:
        query = query.filter(AuditChangeReason.is_active.is_(True))
    return query.order_by(AuditChangeReason.sort_order.asc(), AuditChangeReason.reason_id.asc()).all()


def get_change_reason_by_id(db: Session, reason_id: int) -> Optional[AuditChangeReason]:
    return db.query(AuditChangeReason).filter(AuditChangeReason.reason_id == reason_id).first()


def get_change_reason_by_code(
    db: Session, reason_code: str, *, active_only: bool = False
) -> Optional[AuditChangeReason]:
    normalized = (reason_code or "").strip().upper()
    if not normalized:
        return None
    query = db.query(AuditChangeReason).filter(AuditChangeReason.reason_code == normalized)
    if active_only:
        query = query.filter(AuditChangeReason.is_active.is_(True))
    return query.first()


def create_change_reason(
    db: Session,
    *,
    reason_code: str,
    label_en: str,
    label_ar: str,
    sort_order: int = 0,
    is_active: bool = True,
    actor: str = "System Admin",
) -> AuditChangeReason:
    now = datetime.now(timezone.utc)
    obj = AuditChangeReason(
        reason_code=reason_code.strip().upper(),
        label_en=label_en.strip(),
        label_ar=label_ar.strip(),
        sort_order=sort_order,
        is_active=is_active,
        version=1,
        created_at=now,
        created_by=actor,
        updated_at=now,
        updated_by=actor,
    )
    begin_write_tx(db)
    db.add(obj)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise
    db.refresh(obj)
    return obj


def update_change_reason(
    db: Session,
    reason_id: int,
    values: dict,
    *,
    expected_version: Optional[int],
    actor: str = "System Admin",
) -> AuditChangeReason:
    update_vals = {
        **values,
        "updated_at": datetime.now(timezone.utc),
        "updated_by": actor,
    }
    begin_write_tx(db)
    cas_update(
        db,
        AuditChangeReason,
        reason_id,
        update_vals,
        expected_version=expected_version,
        entity_name="AuditChangeReason",
        action="update",
        current_user_name=actor,
    )
    db.commit()
    obj = get_change_reason_by_id(db, reason_id)
    assert obj is not None
    return obj


def soft_disable_change_reason(
    db: Session,
    reason_id: int,
    *,
    expected_version: Optional[int] = None,
    actor: str = "System Admin",
) -> AuditChangeReason:
    return update_change_reason(
        db,
        reason_id,
        {"is_active": False},
        expected_version=expected_version,
        actor=actor,
    )
