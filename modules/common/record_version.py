"""
Optimistic Locking Helper for ImportFlow ERP
============================================
Enforces version-based optimistic locking (lost-update prevention) on core models:
- import_files
- financial_settlement_records
- logistics_service_invoices
- currencies
- exchange_rates

Modes:
- Permissive (REQUIRE_RECORD_VERSION=False):
    Legacy requests omitting `version` are logged with a warning, auto-increment `version`,
    and proceed cleanly.
- Strict (default: REQUIRE_RECORD_VERSION=True):
    Requests omitting `version` are rejected with HTTP 422 Unprocessable Entity.

Mismatched versions always raise HTTP 409 Conflict with code 'RECORD_VERSION_CONFLICT'.
"""
from __future__ import annotations

import logging
import os
import time
from typing import Any, Callable, Optional, TypeVar
from fastapi import HTTPException, status
from sqlalchemy import inspect as sa_inspect
from sqlalchemy.exc import NoInspectionAvailable, OperationalError

_T = TypeVar("_T")

logger = logging.getLogger(__name__)

ENV_REQUIRE_RECORD_VERSION = "REQUIRE_RECORD_VERSION"

_FALLBACK_PK_ATTRS = (
    "import_file_id",
    "settlement_id",
    "invoice_id",
    "currency_id",
    "rate_id",
    "id",
)


def is_record_version_required() -> bool:
    """Check whether version parameter is strictly required for update requests."""
    val = os.getenv(ENV_REQUIRE_RECORD_VERSION, "true").strip().lower()
    return val in ("1", "true", "yes")


def _inspect_primary_key_attrs(record: Any) -> Optional[list[str]]:
    """Return mapped primary key attribute names via SQLAlchemy mapper, or None if unmapped."""
    if record is None:
        return None
    target = record if isinstance(record, type) else type(record)
    try:
        mapper = sa_inspect(target)
    except (NoInspectionAvailable, TypeError):
        return None
    pk_cols = getattr(mapper, "primary_key", None)
    if not pk_cols:
        return None
    attrs: list[str] = []
    for col in pk_cols:
        try:
            attrs.append(mapper.get_property_by_column(col).key)
        except Exception:
            attrs.append(col.key or col.name)
    return attrs


def get_record_id(record: Any) -> Any:
    """Extract primary key or identity attribute for logging and conflict reporting."""
    pk_attrs = _inspect_primary_key_attrs(record)
    if pk_attrs is not None:
        if len(pk_attrs) > 1:
            vals = tuple(getattr(record, attr, None) for attr in pk_attrs)
            return vals if all(v is not None for v in vals) else "unknown"
        val = getattr(record, pk_attrs[0], None)
        return val if val is not None else "unknown"
    for attr in _FALLBACK_PK_ATTRS:
        if hasattr(record, attr):
            val = getattr(record, attr)
            if val is not None:
                return val
    return "unknown"


def get_primary_key_name(record: Any) -> Optional[str]:
    """Find primary key attribute name on the record model."""
    pk_attrs = _inspect_primary_key_attrs(record)
    if pk_attrs is not None:
        if len(pk_attrs) > 1:
            target_name = record.__name__ if isinstance(record, type) else type(record).__name__
            raise ValueError(
                f"Composite primary key {pk_attrs} on '{target_name}' is not supported by get_primary_key_name()."
            )
        return pk_attrs[0]
    for attr in _FALLBACK_PK_ATTRS:
        if hasattr(record, attr):
            return attr
    return None


def _build_pk_filters(record: Any, model_cls: Any) -> Optional[list[Any]]:
    """Build SQLAlchemy WHERE filter expressions matching the record's full primary key."""
    pk_attrs = _inspect_primary_key_attrs(record)
    if pk_attrs is not None and len(pk_attrs) > 1:
        pk_vals = [getattr(record, attr, None) for attr in pk_attrs]
        if any(v is None for v in pk_vals):
            return None
        return [getattr(model_cls, attr) == val for attr, val in zip(pk_attrs, pk_vals)]
    pk_name = get_primary_key_name(record)
    pk_val = getattr(record, pk_name, None) if pk_name else None
    if pk_name and pk_val is not None:
        return [getattr(model_cls, pk_name) == pk_val]
    return None


def _build_conflict_detail(
    record: Any,
    tbl: str,
    rec_id: Any,
    expected_version: Optional[int],
    server_version: int,
) -> dict[str, Any]:
    if expected_version is None:
        message = (
            f"Record version is required for '{tbl}' with ID '{rec_id}' "
            f"(server version {server_version}). Please refresh and try again."
        )
    else:
        message = (
            f"Record in '{tbl}' with ID '{rec_id}' was modified by another user "
            f"(expected version {expected_version}, server version {server_version}). "
            "Please refresh and try again."
        )
    detail: dict[str, Any] = {
        "code": "RECORD_VERSION_CONFLICT",
        "message": message,
        "table": tbl,
        "record_id": rec_id,
        "server_version": server_version,
        "client_version": expected_version,
    }
    # Include audit fields ONLY if they exist on the model
    if record is not None and hasattr(record, "updated_at"):
        dt = getattr(record, "updated_at", None)
        if dt is not None:
            detail["last_updated_at"] = dt.isoformat() if hasattr(dt, "isoformat") else str(dt)
    if record is not None and hasattr(record, "updated_by"):
        updater = getattr(record, "updated_by", None)
        if updater is not None:
            detail["last_updated_by"] = updater
    return detail


def _is_db_locked_error(exc: OperationalError) -> bool:
    """Return True when OperationalError represents SQLite/DB lock contention."""
    return "locked" in str(exc).lower()


def _raise_lock_conflict(
    sess: Any,
    record: Any,
    model_cls: Any,
    pk_filters: list[Any],
    tbl: str,
    rec_id: Any,
    expected_version: int,
) -> None:
    """Roll back and raise HTTP 409 RECORD_VERSION_CONFLICT after lock contention or zero-row CAS."""
    if hasattr(sess, "rollback"):
        sess.rollback()
    fresh_row = None
    try:
        fresh_row = sess.query(model_cls).filter(*pk_filters).first()
    except OperationalError as read_exc:
        if not _is_db_locked_error(read_exc):
            raise
    fresh_version = getattr(fresh_row, "version", expected_version) if fresh_row else expected_version
    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail=_build_conflict_detail(
            fresh_row or record,
            tbl,
            rec_id,
            expected_version,
            fresh_version,
        ),
    )


def _run_with_lock_retry(
    sess: Any,
    op_fn: Callable[[], _T],
    record: Any,
    model_cls: Any,
    pk_filters: list[Any],
    tbl: str,
    rec_id: Any,
    expected_version: int,
) -> _T:
    """Execute a DB operation with one short retry on lock contention, mapping persistent locks to HTTP 409."""
    try:
        return op_fn()
    except OperationalError as exc:
        if not _is_db_locked_error(exc):
            raise
        logger.warning(
            "OptimisticLocking [DB_LOCKED_RETRY]: Table '%s' record id '%s' hit lock contention (%s); retrying once.",
            tbl,
            rec_id,
            exc,
        )
        time.sleep(0.02)
        try:
            return op_fn()
        except OperationalError as retry_exc:
            if not _is_db_locked_error(retry_exc):
                raise
            logger.warning(
                "OptimisticLocking [DB_LOCKED_CONFLICT]: Table '%s' record id '%s' remained locked (%s); raising 409.",
                tbl,
                rec_id,
                retry_exc,
            )
            _raise_lock_conflict(sess, record, model_cls, pk_filters, tbl, rec_id, expected_version)
            raise  # unreachable; keeps static type-checkers happy


def check_version_precondition(
    record: Any,
    expected_version: Optional[int] = None,
    table_name: Optional[str] = None,
    *,
    missing_version_conflict: bool = False,
) -> None:
    """Read-only check for expected_version before running validations or writes."""
    tbl = table_name or getattr(record, "__tablename__", type(record).__name__)
    rec_id = get_record_id(record)
    current_version = getattr(record, "version", 1) or 1

    if expected_version is None:
        if is_record_version_required():
            if missing_version_conflict:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=_build_conflict_detail(record, tbl, rec_id, None, current_version),
                )
            raise HTTPException(
                status_code=getattr(status, "HTTP_422_UNPROCESSABLE_CONTENT", 422),
                detail={
                    "code": "VERSION_REQUIRED",
                    "message": f"Record version is required for updating table '{tbl}'.",
                    "table": tbl,
                    "record_id": rec_id,
                },
            )
        return

    if expected_version != current_version:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=_build_conflict_detail(record, tbl, rec_id, expected_version, current_version),
        )


def verify_and_bump_version(
    record: Any,
    expected_version: Optional[int] = None,
    table_name: Optional[str] = None,
    db: Optional[Any] = None,
    *,
    missing_version_conflict: bool = False,
) -> int:
    """
    Validate expected_version against record.version and increment atomically via CAS.

    - If expected_version is None:
        - If REQUIRE_RECORD_VERSION=True: raises HTTP 422 (or HTTP 409 RECORD_VERSION_CONFLICT when missing_version_conflict=True).
        - If REQUIRE_RECORD_VERSION=False: logs a warning and increments version.
    - If expected_version is provided:
        - If expected_version != record.version: raises HTTP 409 Conflict.
        - If matched and db is provided: executes atomic UPDATE ... WHERE pk = :id AND version = :v
          and checks rowcount; if 0, rolls back read snapshot, reads fresh version, and raises HTTP 409.
    """
    tbl = table_name or getattr(record, "__tablename__", type(record).__name__)
    rec_id = get_record_id(record)
    current_version = getattr(record, "version", 1) or 1

    check_version_precondition(
        record,
        expected_version=expected_version,
        table_name=tbl,
        missing_version_conflict=missing_version_conflict,
    )

    if expected_version is None:
        logger.warning(
            "OptimisticLocking [LEGACY_UNVERSIONED]: Table '%s' record id '%s' "
            "updated without expected_version (REQUIRE_RECORD_VERSION=False). "
            "Auto-bumping version from %s to %s.",
            tbl,
            rec_id,
            current_version,
            current_version + 1,
        )
        if db is not None and hasattr(db, "query") and hasattr(record, "__tablename__"):
            model_cls = type(record)
            pk_filters = _build_pk_filters(record, model_cls)
            if pk_filters:
                _run_with_lock_retry(
                    db,
                    lambda: db.query(model_cls).filter(*pk_filters).update(
                        {"version": model_cls.version + 1}, synchronize_session=False
                    ),
                    record,
                    model_cls,
                    pk_filters,
                    tbl,
                    rec_id,
                    current_version,
                )
                _run_with_lock_retry(
                    db,
                    lambda: db.refresh(record, attribute_names=["version"]),
                    record,
                    model_cls,
                    pk_filters,
                    tbl,
                    rec_id,
                    current_version,
                )
                return getattr(record, "version", current_version + 1) or (current_version + 1)

        new_version = current_version + 1
        record.version = new_version
        return new_version

    # Atomic CAS check when Session is provided and record has mapped table
    if db is not None and hasattr(db, "query") and hasattr(record, "__tablename__"):
        model_cls = type(record)
        pk_filters = _build_pk_filters(record, model_cls)
        if pk_filters:
            cas_query = db.query(model_cls).filter(*pk_filters, model_cls.version == expected_version)
            rows_updated = _run_with_lock_retry(
                db,
                lambda: cas_query.update({"version": expected_version + 1}, synchronize_session=False),
                record,
                model_cls,
                pk_filters,
                tbl,
                rec_id,
                expected_version,
            )
            if rows_updated == 0:
                # Concurrent update won the race! End read snapshot so we inspect latest committed row.
                _raise_lock_conflict(db, record, model_cls, pk_filters, tbl, rec_id, expected_version)
            # Mark in-memory `version` as committed to the CAS value so db.commit() does not emit a second unguarded UPDATE.
            from sqlalchemy.orm.attributes import set_committed_value
            new_version = expected_version + 1
            set_committed_value(record, "version", new_version)
            return new_version

    new_version = current_version + 1
    record.version = new_version
    return new_version


def bump_version_only(
    record: Any,
    table_name: Optional[str] = None,
    db: Optional[Any] = None,
) -> int:
    """
    Increment record.version unconditionally for internal workflows and service transitions
    (e.g., advance_stage, approve_actual_landed_cost, recalculate_settlement, payment vouchers).
    Uses atomic SQL ``version = version + 1`` when bound to a SQLAlchemy Session.
    """
    from sqlalchemy.orm import object_session

    sess = db or (object_session(record) if hasattr(record, "__tablename__") else None)
    if sess is not None and hasattr(sess, "query") and hasattr(record, "__tablename__"):
        model_cls = type(record)
        pk_filters = _build_pk_filters(record, model_cls)
        if pk_filters:
            tbl = table_name or getattr(record, "__tablename__", model_cls.__name__)
            rec_id = get_record_id(record)
            current_version = getattr(record, "version", 1) or 1
            _run_with_lock_retry(
                sess,
                lambda: sess.query(model_cls).filter(*pk_filters).update(
                    {"version": model_cls.version + 1}, synchronize_session=False
                ),
                record,
                model_cls,
                pk_filters,
                tbl,
                rec_id,
                current_version,
            )
            _run_with_lock_retry(
                sess,
                lambda: sess.refresh(record, attribute_names=["version"]),
                record,
                model_cls,
                pk_filters,
                tbl,
                rec_id,
                current_version,
            )
            return getattr(record, "version", 1) or 1

    current_version = getattr(record, "version", 1) or 1
    new_version = current_version + 1
    record.version = new_version
    return new_version


def check_version_conflict(
    record: Any,
    expected_version: Optional[int] = None,
    table_name: Optional[str] = None,
) -> None:
    """Batch C helper: reject both missing (in strict mode) and stale versions with HTTP 409 RECORD_VERSION_CONFLICT."""
    check_version_precondition(
        record,
        expected_version=expected_version,
        table_name=table_name,
        missing_version_conflict=True,
    )


def verify_and_bump_version_or_409(
    record: Any,
    expected_version: Optional[int] = None,
    table_name: Optional[str] = None,
    db: Optional[Any] = None,
) -> int:
    """Batch C helper: verify expected_version (409 RECORD_VERSION_CONFLICT if missing or stale) and CAS-bump."""
    return verify_and_bump_version(
        record,
        expected_version=expected_version,
        table_name=table_name,
        db=db,
        missing_version_conflict=True,
    )
