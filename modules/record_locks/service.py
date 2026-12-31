import logging
import random
import secrets
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

import settings
from database.database import get_db
from modules.audit_logs.service import AuditLogService
from modules.auth.router import get_current_user
from modules.common.concurrency import DatabaseBusyException, is_sqlite_busy_error
from modules.users.model import User

from .model import RecordLock
from .repository import RecordLockRepository
from .validators import (
    normalize_entity_id,
    normalize_entity_type,
    normalize_lock_token,
    normalize_reason,
)

logger = logging.getLogger(__name__)

EDIT_LOCK_HEADER = "X-Edit-Lock-Token"
_MAX_ACQUIRE_RETRIES = 4


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _iso_utc(dt: datetime) -> str:
    return _ensure_utc(dt).isoformat()


def _timeouts() -> tuple[int, int, int]:
    hb_timeout = int(settings.RECORD_LOCK_HEARTBEAT_TIMEOUT_SECONDS)
    idle_timeout = int(settings.RECORD_LOCK_IDLE_TIMEOUT_SECONDS)
    idle_warning = int(settings.RECORD_LOCK_IDLE_WARNING_SECONDS)
    return hb_timeout, idle_timeout, idle_warning


def _is_lock_expired(lock: RecordLock, now: datetime) -> bool:
    return now >= _ensure_utc(lock.expires_at) or now >= _ensure_utc(lock.idle_timeout_at)


def _actor_display_name(user: User) -> str:
    full_name = (getattr(user, "full_name", None) or "").strip()
    return full_name or user.username


def _serialize_lock(lock: RecordLock, *, is_owner: bool, include_token: bool) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "entity_type": lock.entity_type,
        "entity_id": lock.entity_id,
        "locked_by": lock.locked_by,
        "locked_by_name": lock.locked_by_name,
        "locked_at": _iso_utc(lock.locked_at),
        "last_heartbeat_at": _iso_utc(lock.last_heartbeat_at),
        "expires_at": _iso_utc(lock.expires_at),
        "idle_warning_at": _iso_utc(lock.idle_warning_at),
        "idle_timeout_at": _iso_utc(lock.idle_timeout_at),
        "is_owner": is_owner,
    }
    if include_token and is_owner:
        payload["lock_token"] = lock.lock_token
    return payload


def _raise_locked_by_another_user(lock: RecordLock) -> None:
    if lock.locked_by_name and lock.locked_by_name != lock.locked_by:
        holder = f"{lock.locked_by_name} ({lock.locked_by})"
    else:
        holder = lock.locked_by_name or lock.locked_by
    locked_at_iso = _iso_utc(lock.locked_at)
    since_display = _ensure_utc(lock.locked_at).strftime("%Y-%m-%d %H:%M:%S UTC")
    raise HTTPException(
        status_code=status.HTTP_423_LOCKED,
        detail={
            "code": "RECORD_LOCKED_BY_ANOTHER_USER",
            "message": f"مفتوح للتعديل حالياً بواسطة {holder} منذ {since_display}. يرجى المحاولة لاحقاً بعد انتهاء التعديل.",
            "message_en": f"Currently locked for editing by {holder} since {since_display}. Please try again after editing finishes.",
            "entity_type": lock.entity_type,
            "entity_id": lock.entity_id,
            "locked_by": lock.locked_by,
            "locked_by_name": lock.locked_by_name,
            "locked_at": locked_at_iso,
            "expires_at": _iso_utc(lock.expires_at),
        },
    )


def _raise_lock_expired(
    entity_type: str,
    entity_id: str,
    *,
    status_code: int = status.HTTP_409_CONFLICT,
) -> None:
    raise HTTPException(
        status_code=status_code,
        detail={
            "code": "RECORD_LOCK_EXPIRED",
            "message": "انتهت صلاحية قفل التعديل أو تم فكه. يرجى إعادة فتح السجل للحصول على قفل جديد.",
            "message_en": "Your edit lock has expired or was released. Please reopen the record to acquire a new lock.",
            "entity_type": entity_type,
            "entity_id": entity_id,
        },
    )


def _raise_lock_required(entity_type: str, entity_id: Optional[str]) -> None:
    raise HTTPException(
        status_code=status.HTTP_423_LOCKED,
        detail={
            "code": "RECORD_LOCK_REQUIRED",
            "message": "يجب الحصول على قفل تعديل نشط قبل حفظ التغييرات على هذا السجل.",
            "message_en": "An active edit lock is required before saving changes to this record.",
            "entity_type": entity_type,
            "entity_id": entity_id,
        },
    )


def _clear_if_expired(repo: RecordLockRepository, lock: Optional[RecordLock], now: datetime) -> Optional[RecordLock]:
    if lock is None:
        return None
    if not _is_lock_expired(lock, now):
        return lock
    lock_id = lock.lock_id
    lock_token = lock.lock_token
    repo.db.expunge(lock)
    repo.delete_if_matches(lock_id, lock_token)
    return None


class RecordLockService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = RecordLockRepository(db)

    def acquire(self, entity_type: str, entity_id: str, current_user: User) -> Dict[str, Any]:
        norm_type = normalize_entity_type(entity_type)
        norm_id = normalize_entity_id(entity_id)
        actor_username = current_user.username
        actor_name = _actor_display_name(current_user)
        hb_timeout, idle_timeout, idle_warning = _timeouts()

        for attempt in range(_MAX_ACQUIRE_RETRIES + 1):
            now = _utcnow()
            idle_warning_at = now + timedelta(seconds=idle_warning)
            idle_timeout_at = now + timedelta(seconds=idle_timeout)
            expires_at = min(now + timedelta(seconds=hb_timeout), idle_timeout_at)

            try:
                existing = self.repo.get_by_entity(norm_type, norm_id)
                existing = _clear_if_expired(self.repo, existing, now)

                if existing is not None:
                    if existing.locked_by == actor_username:
                        existing.locked_by_name = actor_name
                        existing.last_heartbeat_at = now
                        existing.last_activity_at = now
                        existing.idle_warning_at = idle_warning_at
                        existing.idle_timeout_at = idle_timeout_at
                        existing.expires_at = expires_at
                        refreshed = self.repo.save(existing)
                        return _serialize_lock(refreshed, is_owner=True, include_token=True)
                    _raise_locked_by_another_user(existing)

                new_lock = RecordLock(
                    entity_type=norm_type,
                    entity_id=norm_id,
                    lock_token=secrets.token_urlsafe(32),
                    locked_by=actor_username,
                    locked_by_name=actor_name,
                    locked_at=now,
                    last_heartbeat_at=now,
                    last_activity_at=now,
                    expires_at=expires_at,
                    idle_warning_at=idle_warning_at,
                    idle_timeout_at=idle_timeout_at,
                )
                created = self.repo.create(new_lock)
                return _serialize_lock(created, is_owner=True, include_token=True)

            except IntegrityError:
                self.db.rollback()
                if attempt >= _MAX_ACQUIRE_RETRIES:
                    existing = self.repo.get_by_entity(norm_type, norm_id)
                    if existing is not None and not _is_lock_expired(existing, _utcnow()):
                        if existing.locked_by != actor_username:
                            _raise_locked_by_another_user(existing)
                        return _serialize_lock(existing, is_owner=True, include_token=True)
                    raise
                time.sleep(random.uniform(0.01, 0.04))
            except OperationalError as exc:
                if not is_sqlite_busy_error(exc):
                    raise
                self.db.rollback()
                if attempt >= _MAX_ACQUIRE_RETRIES:
                    logger.warning("SQLite busy persisted acquiring lock %s:%s", norm_type, norm_id)
                    raise DatabaseBusyException() from exc
                time.sleep(random.uniform(0.02, 0.08))

        raise DatabaseBusyException()  # pragma: no cover

    def heartbeat(
        self,
        entity_type: str,
        entity_id: str,
        lock_token: str,
        current_user: User,
        is_user_active: bool = True,
    ) -> Dict[str, Any]:
        norm_type = normalize_entity_type(entity_type)
        norm_id = normalize_entity_id(entity_id)
        norm_token = normalize_lock_token(lock_token)
        now = _utcnow()
        hb_timeout, idle_timeout, idle_warning = _timeouts()

        existing = self.repo.get_by_entity(norm_type, norm_id)
        existing = _clear_if_expired(self.repo, existing, now)

        if existing is None or norm_token is None:
            _raise_lock_expired(norm_type, norm_id)
        if existing.locked_by != current_user.username or not secrets.compare_digest(existing.lock_token, norm_token):
            _raise_lock_expired(norm_type, norm_id)

        existing.last_heartbeat_at = now
        if is_user_active:
            existing.last_activity_at = now
            existing.idle_warning_at = now + timedelta(seconds=idle_warning)
            existing.idle_timeout_at = now + timedelta(seconds=idle_timeout)

        existing.expires_at = min(
            now + timedelta(seconds=hb_timeout),
            _ensure_utc(existing.idle_timeout_at),
        )
        updated = self.repo.save(existing)
        return _serialize_lock(updated, is_owner=True, include_token=True)

    def release(
        self,
        entity_type: str,
        entity_id: str,
        lock_token: str,
        current_user: User,
    ) -> Dict[str, bool]:
        norm_type = normalize_entity_type(entity_type)
        norm_id = normalize_entity_id(entity_id)
        norm_token = normalize_lock_token(lock_token)
        now = _utcnow()

        existing = self.repo.get_by_entity(norm_type, norm_id)
        existing = _clear_if_expired(self.repo, existing, now)
        if existing is None:
            return {"released": True}

        if (
            norm_token is not None
            and existing.locked_by == current_user.username
            and secrets.compare_digest(existing.lock_token, norm_token)
        ):
            self.repo.delete_if_matches(existing.lock_id, existing.lock_token)
            return {"released": True}

        return {"released": False}

    def status(
        self,
        entity_type: str,
        entity_id: str,
        current_user: User,
    ) -> Dict[str, Any]:
        norm_type = normalize_entity_type(entity_type)
        norm_id = normalize_entity_id(entity_id)
        now = _utcnow()

        existing = self.repo.get_by_entity(norm_type, norm_id)
        existing = _clear_if_expired(self.repo, existing, now)
        if existing is None:
            return {"is_locked": False, "lock": None}

        is_owner = existing.locked_by == current_user.username
        return {
            "is_locked": True,
            "lock": _serialize_lock(existing, is_owner=is_owner, include_token=is_owner),
        }

    def force_unlock(
        self,
        entity_type: str,
        entity_id: str,
        reason: str,
        current_user: User,
    ) -> Dict[str, Any]:
        norm_type = normalize_entity_type(entity_type)
        norm_id = normalize_entity_id(entity_id)
        norm_reason = normalize_reason(reason)

        existing = self.repo.get_by_entity(norm_type, norm_id)
        previous_locked_by: Optional[str] = None
        old_data: Dict[str, Any] = {"locked_by": None}

        if existing is not None:
            previous_locked_by = existing.locked_by
            old_data = {
                "entity_type": existing.entity_type,
                "entity_id": existing.entity_id,
                "locked_by": existing.locked_by,
                "locked_by_name": existing.locked_by_name,
                "locked_at": _iso_utc(existing.locked_at),
                "last_heartbeat_at": _iso_utc(existing.last_heartbeat_at),
                "expires_at": _iso_utc(existing.expires_at),
            }
            lock_id = existing.lock_id
            lock_token = existing.lock_token
            self.db.expunge(existing)
            self.repo.delete_if_matches(lock_id, lock_token)

        audit_entity_id = int(norm_id) if norm_id.isdigit() else 0
        AuditLogService(self.db).log_activity(
            entity_type=norm_type,
            entity_id=audit_entity_id,
            action="FORCE_UNLOCK",
            performed_by=current_user.username,
            entity_code=f"{norm_type}:{norm_id}",
            old_data=old_data,
            new_data={
                "unlocked": True,
                "previous_locked_by": previous_locked_by,
                "reason": norm_reason,
            },
            changes_summary=(
                f"Force-unlocked {norm_type}:{norm_id} "
                f"(previous owner: {previous_locked_by or 'none'}). Reason: {norm_reason}"
            ),
        )
        return {"unlocked": True, "previous_locked_by": previous_locked_by}


def assert_edit_lock_valid(
    db: Session,
    *,
    entity_type: str,
    entity_id: Any,
    user: User,
    lock_token: Optional[str],
    require_lock: Optional[bool] = None,
) -> Optional[RecordLock]:
    """Validate pessimistic edit lock state before executing a mutation.

    Mode semantics:
    - Active lock held by another user -> ALWAYS 423 RECORD_LOCKED_BY_ANOTHER_USER.
    - Non-empty X-Edit-Lock-Token that is expired, released, invalid, or wrong -> ALWAYS 423 RECORD_LOCK_EXPIRED.
    - When `require_lock` is None, defaults to `settings.REQUIRE_EDIT_LOCK_TOKEN` (strict mode flag).
    """
    effective_require_lock = settings.REQUIRE_EDIT_LOCK_TOKEN if require_lock is None else require_lock
    norm_type = normalize_entity_type(entity_type)
    norm_id = normalize_entity_id(str(entity_id))
    norm_token = normalize_lock_token(lock_token)
    repo = RecordLockRepository(db)

    existing = repo.get_by_entity(norm_type, norm_id)
    existing = _clear_if_expired(repo, existing, _utcnow())

    if existing is not None:
        if existing.locked_by != user.username:
            _raise_locked_by_another_user(existing)
        if norm_token is not None and not secrets.compare_digest(existing.lock_token, norm_token):
            _raise_lock_expired(norm_type, norm_id, status_code=status.HTTP_423_LOCKED)
        if effective_require_lock and norm_token is None:
            _raise_lock_required(norm_type, norm_id)
        return existing

    # No active lock exists, yet caller presented a token (expired/released/force-unlocked/bogus) -> reject!
    if norm_token is not None:
        _raise_lock_expired(norm_type, norm_id, status_code=status.HTTP_423_LOCKED)

    if effective_require_lock:
        _raise_lock_required(norm_type, norm_id)
    return None


def require_record_edit_lock(
    entity_type: str,
    id_param: Optional[str] = None,
    require_lock: Optional[bool] = None,
):
    """FastAPI dependency factory validating X-Edit-Lock-Token against record_locks."""

    def dependency(
        request: Request,
        x_edit_lock_token: Optional[str] = Header(None, alias=EDIT_LOCK_HEADER),
        current_user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> Optional[RecordLock]:
        raw_id: Any = None
        if id_param is not None:
            raw_id = request.path_params.get(id_param)
        elif len(request.path_params) == 1:
            raw_id = next(iter(request.path_params.values()))

        effective_require_lock = settings.REQUIRE_EDIT_LOCK_TOKEN if require_lock is None else require_lock
        if raw_id is None or str(raw_id).strip() == "":
            if effective_require_lock:
                _raise_lock_required(normalize_entity_type(entity_type), None)
            return None

        return assert_edit_lock_valid(
            db,
            entity_type=entity_type,
            entity_id=str(raw_id),
            user=current_user,
            lock_token=x_edit_lock_token,
            require_lock=require_lock,
        )

    return dependency
