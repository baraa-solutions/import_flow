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
- Permissive (default: REQUIRE_RECORD_VERSION=False):
    Legacy requests omitting `version` are logged with a warning, auto-increment `version`,
    and proceed cleanly.
- Strict (REQUIRE_RECORD_VERSION=True):
    Requests omitting `version` are rejected with HTTP 422 Unprocessable Entity.

Mismatched versions always raise HTTP 409 Conflict with code 'RECORD_VERSION_CONFLICT'.
"""
from __future__ import annotations

import logging
import os
from typing import Any, Optional
from fastapi import HTTPException, status

logger = logging.getLogger(__name__)

ENV_REQUIRE_RECORD_VERSION = "REQUIRE_RECORD_VERSION"


def is_record_version_required() -> bool:
    """Check whether version parameter is strictly required for update requests."""
    val = os.getenv(ENV_REQUIRE_RECORD_VERSION, "false").strip().lower()
    return val in ("1", "true", "yes")


def get_record_id(record: Any) -> Any:
    """Extract primary key or identity attribute for logging and conflict reporting."""
    for attr in (
        "import_file_id",
        "settlement_id",
        "invoice_id",
        "currency_id",
        "rate_id",
        "id",
    ):
        if hasattr(record, attr):
            val = getattr(record, attr)
            if val is not None:
                return val
    return "unknown"


def get_primary_key_name(record: Any) -> Optional[str]:
    """Find primary key attribute name on the record model."""
    for attr in (
        "import_file_id",
        "settlement_id",
        "invoice_id",
        "currency_id",
        "rate_id",
        "id",
    ):
        if hasattr(record, attr):
            return attr
    return None


def _build_conflict_detail(
    record: Any,
    tbl: str,
    rec_id: Any,
    expected_version: int,
    server_version: int,
) -> dict[str, Any]:
    detail: dict[str, Any] = {
        "code": "RECORD_VERSION_CONFLICT",
        "message": (
            f"Record in '{tbl}' with ID '{rec_id}' was modified by another user "
            f"(expected version {expected_version}, server version {server_version}). "
            "Please refresh and try again."
        ),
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


def check_version_precondition(
    record: Any,
    expected_version: Optional[int] = None,
    table_name: Optional[str] = None,
) -> None:
    """Read-only check for expected_version before running validations or writes."""
    tbl = table_name or getattr(record, "__tablename__", type(record).__name__)
    rec_id = get_record_id(record)
    current_version = getattr(record, "version", 1) or 1

    if expected_version is None:
        if is_record_version_required():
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
) -> int:
    """
    Validate expected_version against record.version and increment atomically via CAS.

    - If expected_version is None:
        - If REQUIRE_RECORD_VERSION=True: raises HTTP 422.
        - If REQUIRE_RECORD_VERSION=False: logs a warning and increments version.
    - If expected_version is provided:
        - If expected_version != record.version: raises HTTP 409 Conflict.
        - If matched and db is provided: executes atomic UPDATE ... WHERE pk = :id AND version = :v
          and checks rowcount; if 0, rolls back read snapshot, reads fresh version, and raises HTTP 409.
    """
    tbl = table_name or getattr(record, "__tablename__", type(record).__name__)
    rec_id = get_record_id(record)
    current_version = getattr(record, "version", 1) or 1

    check_version_precondition(record, expected_version=expected_version, table_name=tbl)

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
            pk_name = get_primary_key_name(record)
            pk_val = getattr(record, pk_name, None) if pk_name else None
            if pk_name and pk_val is not None:
                model_cls = type(record)
                pk_col = getattr(model_cls, pk_name)
                db.query(model_cls).filter(pk_col == pk_val).update(
                    {"version": model_cls.version + 1}, synchronize_session=False
                )
                db.refresh(record, attribute_names=["version"])
                return getattr(record, "version", current_version + 1) or (current_version + 1)

        new_version = current_version + 1
        record.version = new_version
        return new_version

    # Atomic CAS check when Session is provided and record has mapped table
    if db is not None and hasattr(db, "query") and hasattr(record, "__tablename__"):
        pk_name = get_primary_key_name(record)
        pk_val = getattr(record, pk_name, None) if pk_name else None
        if pk_name and pk_val is not None:
            model_cls = type(record)
            pk_col = getattr(model_cls, pk_name)
            cas_query = db.query(model_cls).filter(pk_col == pk_val, model_cls.version == expected_version)
            if tbl == "exchange_rates" and hasattr(model_cls, "is_active"):
                cas_query = cas_query.filter(model_cls.is_active.is_(True))
            rows_updated = cas_query.update({"version": expected_version + 1}, synchronize_session=False)
            if rows_updated == 0:
                # Concurrent update won the race! End read snapshot so we inspect latest committed row.
                db.rollback()
                fresh_row = db.query(model_cls).filter(pk_col == pk_val).first()
                fresh_version = getattr(fresh_row, "version", current_version) if fresh_row else current_version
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
        pk_name = get_primary_key_name(record)
        pk_val = getattr(record, pk_name, None) if pk_name else None
        if pk_name and pk_val is not None:
            model_cls = type(record)
            pk_col = getattr(model_cls, pk_name)
            sess.query(model_cls).filter(pk_col == pk_val).update(
                {"version": model_cls.version + 1}, synchronize_session=False
            )
            sess.refresh(record, attribute_names=["version"])
            return getattr(record, "version", 1) or 1

    current_version = getattr(record, "version", 1) or 1
    new_version = current_version + 1
    record.version = new_version
    return new_version
