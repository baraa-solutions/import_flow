"""
modules/common/sequence_generator.py
Centralized business reference code generator for ImportFlow ERP.
Avoids race conditions by using max(id)+1 with proper fallback.
"""
from contextlib import contextmanager
from datetime import datetime
from typing import Any, Iterator, Optional, Type

from sqlalchemy import Integer, and_, cast, func
from sqlalchemy.orm import Session, SessionTransaction


@contextmanager
def savepoint(db: Session) -> Iterator[SessionTransaction]:
    """
    ``db.begin_nested()`` that stays inside the caller's transaction on SQLite too.

    pysqlite only opens a real transaction before the first write, so a SAVEPOINT taken after reads only is the
    outermost transaction and its RELEASE commits. The caller's later rollback then no longer drops the row.
    Opening the transaction first keeps the savepoint nested, as it already is on PostgreSQL.
    """
    connection = db.connection()
    if connection.dialect.name == "sqlite" and not connection.connection.dbapi_connection.in_transaction:
        connection.exec_driver_sql("BEGIN")
    with db.begin_nested() as nested:
        yield nested


def generate_reference_code(
    db: Session,
    model: Type,
    prefix: str,
    id_field: str = "id",
    zero_pad: int = 6,
) -> str:
    """
    Generate a sequential business reference code.
    Example: generate_reference_code(db, Supplier, "SUP") → "SUP-000017"

    Uses MAX(id) + 1 to avoid count() issues after deletions.
    Thread-safety note: unique DB constraint on code column is the final guard.
    """
    max_id = db.query(func.max(getattr(model, id_field))).scalar() or 0
    next_num = max_id + 1
    return f"{prefix}-{next_num:0{zero_pad}d}"


def _acquire_sqlite_write_lock(db: Session) -> None:
    """
    Acquire SQLite's RESERVED write lock via ``BEGIN IMMEDIATE`` before reading ``MAX(...)``.

    In SQLite WAL mode, pysqlite leaves ``in_transaction`` as ``False`` across ``SELECT`` queries, so two
    concurrent writers would otherwise read the same ``MAX(...)`` under ``BEGIN DEFERRED`` and collide on
    ``INSERT``. Starting ``BEGIN IMMEDIATE`` serializes concurrent code generators up front and honors
    ``PRAGMA busy_timeout`` cleanly.
    """
    connection = db.connection()
    if connection.dialect.name != "sqlite":
        return
    raw_outer = getattr(connection, "connection", None)
    dbapi_conn = getattr(raw_outer, "dbapi_connection", None) or raw_outer
    if dbapi_conn is not None and not getattr(dbapi_conn, "in_transaction", True):
        connection.exec_driver_sql("BEGIN IMMEDIATE")


def _next_prefixed_code(
    db: Session,
    column: Any,
    head: str,
    pad: int,
    acquire_lock: bool = True,
) -> str:
    """Compute the next sequentially numbered code matching ``<head><digits>``."""
    if acquire_lock:
        _acquire_sqlite_write_lock(db)
    suffix = func.substr(column, len(head) + 1)
    highest = (
        db.query(func.max(cast(suffix, Integer)))
        .filter(
            and_(
                column.like(f"{head}%"),
                suffix != "",
                suffix.op("NOT GLOB")("*[^0-9]*"),  # SQLite: digits only
            )
        )
        .scalar()
    )
    return f"{head}{(highest or 0) + 1:0{pad}d}"


def next_yearly_code(
    db: Session,
    column: Any,
    prefix: str,
    pad: int = 3,
    year: Optional[int] = None,
    acquire_lock: bool = True,
) -> str:
    """
    Next ``<prefix>-<year>-<NNN>`` code for a String column (e.g. ``PurchaseOrder.po_number`` -> "PO-2026-004").

    Acquires a SQLite ``BEGIN IMMEDIATE`` write lock when ``acquire_lock=True`` and no DB transaction is active yet
    so concurrent writers serialize before computing ``MAX(...) + 1``. Read-only previews should pass
    ``acquire_lock=False`` so they do not block writers. The sequence restarts every year and ignores non-digit
    suffixes ("PO-2026-REF01", "PO-2026-001-COPY"). Callers on non-SQLite backends or inside pre-opened deferred
    transactions keep ``IntegrityError`` retry as a secondary guard.
    """
    year = year or datetime.now().year
    return _next_prefixed_code(db, column, f"{prefix}-{year}-", pad, acquire_lock=acquire_lock)


def next_global_code(
    db: Session,
    column: Any,
    prefix: str,
    pad: int = 6,
    acquire_lock: bool = True,
) -> str:
    """
    Next ``<prefix>-<NNNNNN>`` code for a String column (e.g. ``Supplier.supplier_code`` -> "SUP-000017",
    ``ClearanceExpenseType.expense_code`` -> "EXP-001").

    Acquires a SQLite ``BEGIN IMMEDIATE`` write lock when ``acquire_lock=True`` and no DB transaction is active yet
    so concurrent writers serialize before computing ``MAX(...) + 1``. Read-only callers may pass
    ``acquire_lock=False``. Continues from the highest numeric suffix already used across all records,
    so user-typed codes in the same pattern are skipped and deletions never reuse a number.
    Suffixes that are not plain digits are ignored. The unique constraint on the column stays
    the final guard: callers retry on IntegrityError.
    """
    return _next_prefixed_code(db, column, f"{prefix}-", pad, acquire_lock=acquire_lock)

