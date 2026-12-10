"""
ImportFlow ERP — Optimistic Concurrency Control & Conflict Logging Subsystem
=============================================================================
Provides model-level optimistic concurrency protection, standardized conflict
exceptions (mapped to HTTP 409), write-transaction lock acquisition
(``begin_write_tx``), atomic SQL CAS updates (``cas_update``), bounded
``SQLITE_BUSY`` / ``SQLITE_BUSY_SNAPSHOT`` handling (HTTP 503), and database
audit logging for collision events.
"""

from datetime import datetime, timezone
import logging
import random
import threading
import time
from typing import Any, Callable, Dict, Optional, Sequence, Tuple, Type, TypeVar
from sqlalchemy import Column, DateTime, Integer, String, Text, inspect as sa_inspect, select, update as sa_update
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session
from fastapi import HTTPException, status

from database.database import Base
from modules.common.sequence_generator import _acquire_sqlite_write_lock

logger = logging.getLogger(__name__)

_T = TypeVar("_T")

SQLITE_BUSY_CODES = (5, 517)  # SQLITE_BUSY, SQLITE_BUSY_SNAPSHOT

_MISSING_VERSION_LOCK = threading.Lock()
_MISSING_VERSION_COUNTS: Dict[Tuple[str, str], int] = {}


def is_sqlite_busy_error(exc: BaseException) -> bool:
    """Return True when ``exc`` represents SQLite lock contention (5 / 517)."""
    orig = getattr(exc, "orig", exc)
    code = getattr(orig, "sqlite_errorcode", None)
    if code is None:
        code = getattr(exc, "sqlite_errorcode", None)
    if code in SQLITE_BUSY_CODES:
        return True
    msg = f"{orig} {exc}".lower()
    return "database is locked" in msg or "database table is locked" in msg


def record_missing_version(entity: str, action: str = "update") -> int:
    """Thread-safe counter for write requests omitting ``version`` (observability)."""
    key = (entity, action)
    with _MISSING_VERSION_LOCK:
        new_count = _MISSING_VERSION_COUNTS.get(key, 0) + 1
        _MISSING_VERSION_COUNTS[key] = new_count
    logger.info("Write request omitted version: entity=%s action=%s count=%d", entity, action, new_count)
    return new_count


def get_missing_version_counts() -> Dict[Tuple[str, str], int]:
    """Return a snapshot of missing-version counts keyed by ``(entity, action)``."""
    with _MISSING_VERSION_LOCK:
        return dict(_MISSING_VERSION_COUNTS)


def get_missing_version_count(entity: Optional[str] = None, action: Optional[str] = None) -> int:
    """Return total missing-version count, optionally filtered by entity and/or action."""
    with _MISSING_VERSION_LOCK:
        return sum(
            count
            for (ent, act), count in _MISSING_VERSION_COUNTS.items()
            if (entity is None or ent == entity) and (action is None or act == action)
        )


def reset_missing_version_counts() -> None:
    """Clear the missing-version counter (intended for unit tests)."""
    with _MISSING_VERSION_LOCK:
        _MISSING_VERSION_COUNTS.clear()


class DatabaseBusyException(HTTPException):
    """
    Exception raised when SQLite remains locked/busy after bounded retries.
    Maps to HTTP 503 Service Unavailable with ``Retry-After: 1``.
    """

    def __init__(self, message: Optional[str] = None, retry_after: int = 1):
        super().__init__(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "DATABASE_BUSY",
                "error": "DATABASE_BUSY",
                "message": message or "قاعدة البيانات مشغولة مؤقتاً. يرجى إعادة المحاولة بعد لحظات.",
            },
            headers={"Retry-After": str(retry_after)},
        )


class ConcurrencyConflictException(HTTPException):
    """
    Exception raised when an optimistic concurrency version mismatch is detected.
    Maps directly to HTTP 409 Conflict with structured metadata.
    """
    def __init__(
        self,
        entity: str,
        record_id: int,
        current_version: int,
        submitted_version: Optional[int],
        updated_at: Optional[datetime] = None,
        updated_by: Optional[str] = None,
        custom_message: Optional[str] = None,
    ):
        updated_at_iso = updated_at.isoformat() if updated_at else None
        modifier = updated_by or "مستخدم آخر"
        default_msg = (
            f"تعذر حفظ التعديلات لأن السجل تم تعديله وحفظه مسبقاً بواسطة ({modifier}) "
            f"في {updated_at_iso or 'وقت سابق'}. يرجى إعادة تحميل أحدث نسخة من السجل لتجنب مسح تعديلات الطرف الآخر."
        )
        self.entity = entity
        self.record_id = record_id
        self.current_version = current_version
        self.submitted_version = submitted_version
        self.updated_at = updated_at_iso
        self.updated_by = updated_by

        detail_payload = {
            "code": "CONCURRENCY_CONFLICT",
            "error": "CONCURRENCY_CONFLICT",
            "message": custom_message or default_msg,
            "entity": entity,
            "record_id": record_id,
            "current_version": current_version,
            "submitted_version": submitted_version,
            "updated_at": updated_at_iso,
            "updated_by": updated_by,
        }
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            detail=detail_payload,
        )


class ConcurrencyConflictLog(Base):
    """
    Audit table capturing all concurrent edit collisions across the ERP system.
    Used for telemetry and identifying contentious records.
    """
    __tablename__ = "concurrency_conflict_logs"

    conflict_id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    entity_name = Column(String(100), nullable=False, index=True)
    record_id = Column(Integer, nullable=False, index=True)
    attempted_by = Column(String(100), nullable=True)
    conflicting_user = Column(String(100), nullable=True)
    submitted_version = Column(Integer, nullable=True)
    current_version = Column(Integer, nullable=False)
    details = Column(Text, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "conflict_id": self.conflict_id,
            "entity_name": self.entity_name,
            "record_id": self.record_id,
            "attempted_by": self.attempted_by,
            "conflicting_user": self.conflicting_user,
            "submitted_version": self.submitted_version,
            "current_version": self.current_version,
            "details": self.details,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


def log_concurrency_conflict(
    db: Session,
    entity_name: str,
    record_id: int,
    current_version: int,
    submitted_version: Optional[int],
    attempted_by: Optional[str] = None,
    conflicting_user: Optional[str] = None,
    details: Optional[str] = None,
) -> Optional[ConcurrencyConflictLog]:
    """Safely logs a collision event into the database audit trail."""
    try:
        conflict_entry = ConcurrencyConflictLog(
            entity_name=entity_name,
            record_id=record_id,
            current_version=current_version,
            submitted_version=submitted_version,
            attempted_by=attempted_by,
            conflicting_user=conflicting_user,
            details=details,
        )
        db.add(conflict_entry)
        db.commit()
        db.refresh(conflict_entry)
        return conflict_entry
    except Exception:
        db.rollback()
        return None


def _get_sqlite_dbapi_conn(connection: Any) -> Any:
    raw_outer = getattr(connection, "connection", None)
    return getattr(raw_outer, "dbapi_connection", None) or raw_outer


def begin_write_tx(
    db: Session,
    *,
    max_retries: int = 3,
    retry_min_delay: float = 0.05,
    retry_max_delay: float = 0.15,
) -> None:
    """
    Start a serialized write transaction safely on a clean Session.

    1. Rejects dirty/new/deleted sessions with ``RuntimeError`` so pending ORM edits
       are never discarded silently by ``rollback()``.
    2. Closes any idle read snapshot (e.g. from ``get_current_user`` or a prior
       ``BEGIN DEFERRED``) via ``db.rollback()``.
    3. On SQLite, acquires ``BEGIN IMMEDIATE`` via ``_acquire_sqlite_write_lock(db)``
       and verifies ``dbapi_conn.in_transaction`` is active.
    4. Retries ``SQLITE_BUSY`` / ``SQLITE_BUSY_SNAPSHOT`` (codes 5 / 517) up to
       ``max_retries`` times with random backoff, then raises
       ``DatabaseBusyException`` (HTTP 503 with ``Retry-After: 1``) instead of 500.
    """
    if db.dirty or db.new or db.deleted:
        raise RuntimeError(
            "begin_write_tx() called on a dirty Session with uncommitted changes; "
            "acquire the write lock at the start of the write transaction before mutating objects."
        )

    for attempt in range(max_retries + 1):
        try:
            if db.in_transaction():
                db.rollback()

            connection = db.connection()
            if connection.dialect.name != "sqlite":
                return

            dbapi_conn = _get_sqlite_dbapi_conn(connection)
            if dbapi_conn is not None and getattr(dbapi_conn, "in_transaction", False):
                db.rollback()
                connection = db.connection()
                dbapi_conn = _get_sqlite_dbapi_conn(connection)

            _acquire_sqlite_write_lock(db)

            if dbapi_conn is not None and not getattr(dbapi_conn, "in_transaction", False):
                raise RuntimeError(
                    "begin_write_tx() failed to enter an active SQLite write transaction (BEGIN IMMEDIATE)."
                )
            return
        except OperationalError as exc:
            if not is_sqlite_busy_error(exc):
                raise
            db.rollback()
            if attempt >= max_retries:
                logger.warning("SQLite busy persisted after %d retries in begin_write_tx", max_retries)
                raise DatabaseBusyException() from exc
            time.sleep(random.uniform(retry_min_delay, retry_max_delay))


def run_write_tx(
    db: Session,
    fn: Callable[[Session], _T],
    *,
    max_retries: int = 3,
    retry_min_delay: float = 0.05,
    retry_max_delay: float = 0.15,
) -> _T:
    """
    Execute a clean write-transaction callback with bounded retry on SQLite busy errors.

    If ``fn(db)`` raises ``DatabaseBusyException`` or a SQLite-busy ``OperationalError``,
    the session is rolled back and retried up to ``max_retries`` times before surfacing
    HTTP 503 (``DATABASE_BUSY``).
    """
    for attempt in range(max_retries + 1):
        try:
            return fn(db)
        except DatabaseBusyException:
            db.rollback()
            if attempt >= max_retries:
                raise
            time.sleep(random.uniform(retry_min_delay, retry_max_delay))
        except OperationalError as exc:
            if not is_sqlite_busy_error(exc):
                raise
            db.rollback()
            if attempt >= max_retries:
                logger.warning("SQLite busy persisted after %d retries in run_write_tx", max_retries)
                raise DatabaseBusyException() from exc
            time.sleep(random.uniform(retry_min_delay, retry_max_delay))
    raise DatabaseBusyException()  # pragma: no cover


def _resolve_single_pk(model: Type[Any], pk_column: Optional[Any]) -> Tuple[Any, str]:
    mapper = sa_inspect(model)
    if pk_column is not None:
        return pk_column, pk_column.key
    pk_cols = mapper.primary_key
    if len(pk_cols) != 1:
        raise ValueError(
            f"cas_update() requires a single-column primary key or explicit pk_column on {model.__name__}."
        )
    prop = mapper.get_property_by_column(pk_cols[0])
    return getattr(model, prop.key), prop.key


def cas_update(
    db: Session,
    model: Type[Any],
    record_id: Any,
    values: Dict[str, Any],
    *,
    expected_version: Optional[int],
    entity_name: Optional[str] = None,
    pk_column: Optional[Any] = None,
    version_column: Optional[Any] = None,
    extra_where: Optional[Sequence[Any]] = None,
    action: str = "update",
    current_user_name: Optional[str] = None,
    not_found_detail: Optional[Any] = None,
    conflict_details: Optional[str] = None,
    log_conflict: bool = True,
    on_predicate_mismatch: Optional[Callable[[Any], None]] = None,
) -> int:
    """
    Atomically update ``model`` and increment ``version = version + 1`` in SQL.

    - When ``expected_version is not None``: enforces ``WHERE pk = :id AND version = :expected``.
      If 0 rows match because ``version`` changed, rolls back, logs to
      ``concurrency_conflict_logs``, and raises ``ConcurrencyConflictException`` (HTTP 409).
    - When ``expected_version is None``: records ``record_missing_version(entity, action)``,
      does NOT reject, and atomically increments ``version = version + 1``.
    - Converts ``SQLITE_BUSY`` / ``SQLITE_BUSY_SNAPSHOT`` into ``DatabaseBusyException`` (503).
    - Returns the new integer ``version`` and expires any cached ORM instance in ``db``.
    """
    pk_col, _ = _resolve_single_pk(model, pk_column)
    ver_col = version_column if version_column is not None else getattr(model, "version")
    ent_name = entity_name or model.__name__

    if expected_version is None:
        record_missing_version(ent_name, action)

    where_clauses = [pk_col == record_id]
    if expected_version is not None:
        where_clauses.append(ver_col == expected_version)
    if extra_where:
        where_clauses.extend(extra_where)

    update_values = {**values, ver_col.key: ver_col + 1}
    stmt = (
        sa_update(model)
        .where(*where_clauses)
        .values(**update_values)
        .execution_options(synchronize_session=False)
    )

    try:
        result = db.execute(stmt)
    except OperationalError as exc:
        if is_sqlite_busy_error(exc):
            db.rollback()
            logger.warning("SQLite busy during cas_update(%s, %s)", ent_name, record_id)
            raise DatabaseBusyException() from exc
        raise

    if result.rowcount == 1:
        mapper = sa_inspect(model)
        identity_key = mapper.identity_key_from_primary_key((record_id,))
        cached_obj = db.identity_map.get(identity_key)
        if cached_obj is not None:
            db.expire(cached_obj)

        if expected_version is not None:
            return int(expected_version) + 1
        try:
            new_ver = db.execute(select(ver_col).where(pk_col == record_id)).scalar_one()
        except OperationalError as exc:
            if is_sqlite_busy_error(exc):
                db.rollback()
                raise DatabaseBusyException() from exc
            raise
        return int(new_ver)

    try:
        current_row = db.execute(select(model).where(pk_col == record_id)).scalar_one_or_none()
    except OperationalError as exc:
        if is_sqlite_busy_error(exc):
            db.rollback()
            raise DatabaseBusyException() from exc
        raise

    if current_row is None:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=not_found_detail or f"{ent_name} رقم {record_id} غير موجود.",
        )

    current_ver = int(getattr(current_row, ver_col.key, 1) or 1)
    updated_at = getattr(current_row, "updated_at", None)
    updated_by = getattr(current_row, "updated_by", None)
    db.rollback()

    if expected_version is not None and current_ver != expected_version:
        if log_conflict:
            log_concurrency_conflict(
                db,
                entity_name=ent_name,
                record_id=record_id,
                current_version=current_ver,
                submitted_version=expected_version,
                attempted_by=current_user_name,
                conflicting_user=updated_by,
                details=conflict_details,
            )
        raise ConcurrencyConflictException(
            entity=ent_name,
            record_id=record_id,
            current_version=current_ver,
            submitted_version=expected_version,
            updated_at=updated_at,
            updated_by=updated_by,
        )

    if on_predicate_mismatch is not None:
        on_predicate_mismatch(current_row)

    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=not_found_detail or f"{ent_name} رقم {record_id} غير موجود أو غير نشط.",
    )
