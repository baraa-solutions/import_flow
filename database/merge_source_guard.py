"""Reject incompatible legacy layouts before either migration branch can write."""
import re
from typing import Dict, List, Optional

from sqlalchemy import inspect, text

LEGACY_AIR_FREIGHT_PKS: Dict[str, str] = {
    "air_shipment_records": "record_id",
    "draft_awb_review_sessions": "session_id",
}
# Child table must always be dropped before parent table.
LEGACY_AIR_FREIGHT_DROP_ORDER = (
    "draft_awb_review_sessions",
    "air_shipment_records",
)
AMBIGUOUS_LEGACY_REVISION = "d5f1a3c7e9b2"


def check_merge_source(connection):
    inspector = inspect(connection)
    tables = set(inspector.get_table_names())
    required = {
        "air_shipment_records": "air_record_id",
        "draft_awb_review_sessions": "awb_review_id",
    }
    for table, key in required.items():
        if table in tables and key not in inspector.get_pk_constraint(table)["constrained_columns"]:
            raise RuntimeError(
                f"Legacy air freight layout in {table}. Preserve the database and migrate "
                "operations records and review links before upgrading."
            )
    if "alembic_version" in tables:
        revisions = set(connection.execute(text("SELECT version_num FROM alembic_version")).scalars())
        if "d5f1a3c7e9b2" in revisions and not required.keys() <= tables:
            raise RuntimeError(
                "Ambiguous legacy revision d5f1a3c7e9b2. Verify the source schema before migration."
            )


def _quote_ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def inspect_empty_legacy_air_freight_layout(connection) -> Optional[Dict[str, object]]:
    """Return metadata if and only if the DB has the exact EMPTY legacy air-freight table pair.

    Read-only classifier used by ``SchemaUpgradeService`` AFTER refusing normal preflight,
    strictly to decide whether a verified backup-first cleanup is safe. Returns ``None`` for
    every partial, populated, externally referenced, or ambiguous layout so the caller fails
    closed identically to ``check_merge_source``.
    """
    inspector = inspect(connection)
    tables = set(inspector.get_table_names())
    target_names = set(LEGACY_AIR_FREIGHT_PKS.keys())
    target_lower = {t.lower() for t in target_names}

    # Both legacy tables must exist together (partial / single-table layouts stay refused).
    if not target_names <= tables:
        return None

    # Must have exactly one alembic_version row and it must not be the ambiguous revision.
    if "alembic_version" not in tables:
        return None
    revisions = list(connection.execute(text("SELECT version_num FROM alembic_version")).scalars())
    if len(revisions) != 1 or not revisions[0] or revisions[0] == AMBIGUOUS_LEGACY_REVISION:
        return None

    # Exact primary-key signature and strict emptiness check on both tables.
    for table, expected_pk in LEGACY_AIR_FREIGHT_PKS.items():
        pk_cols = list(inspector.get_pk_constraint(table).get("constrained_columns") or [])
        if pk_cols != [expected_pk]:
            return None
        row_count = int(connection.execute(text(f"SELECT COUNT(*) FROM {_quote_ident(table)}")).scalar_one())
        if row_count != 0:
            return None

    # Refuse if any other table holds a foreign key pointing to either legacy table.
    for other_table in sorted(tables - target_names):
        for fk in inspector.get_foreign_keys(other_table):
            referred = str(fk.get("referred_table") or "").lower()
            if referred in target_lower:
                return None

    # On SQLite, also refuse if any view or trigger references either legacy table.
    if connection.dialect.name == "sqlite":
        deps = connection.exec_driver_sql(
            "SELECT name, type, tbl_name, sql FROM sqlite_master WHERE type IN ('trigger', 'view')"
        ).fetchall()
        for name, obj_type, tbl_name, sql in deps:
            tbl_low = str(tbl_name or "").lower()
            sql_low = str(sql or "").lower()
            if tbl_low in target_lower or any(re.search(rf"\b{re.escape(t)}\b", sql_low) for t in target_lower):
                return None

    return {
        "from_revision": str(revisions[0]),
        "tables": list(LEGACY_AIR_FREIGHT_DROP_ORDER),
    }


def drop_empty_legacy_air_freight_tables(connection) -> List[str]:
    """Atomically re-verify and drop the EMPTY legacy air-freight table pair.

    On SQLite, explicitly switches the DBAPI connection to manual transaction mode
    (``isolation_level = None``), enables ``PRAGMA foreign_keys = ON`` *before*
    ``BEGIN IMMEDIATE``, re-checks emptiness and external references under the write
    lock, runs both ``DROP TABLE`` statements and ``PRAGMA foreign_key_check``, and
    commits or rolls back atomically so a mid-drop failure leaves BOTH tables intact.

    Callers MUST hold a verified pre-migration backup and receipt BEFORE invoking this
    helper. Raises ``RuntimeError`` without modifying the schema if any invariant fails.
    """
    is_sqlite = connection.dialect.name == "sqlite"
    if not is_sqlite:
        eligibility = inspect_empty_legacy_air_freight_layout(connection)
        if eligibility is None:
            raise RuntimeError(
                "Refusing to drop legacy air freight tables: layout is not strictly empty, "
                "has external references, or does not match the exact legacy schema."
            )
        for table in LEGACY_AIR_FREIGHT_DROP_ORDER:
            cnt = int(connection.execute(text(f"SELECT COUNT(*) FROM {_quote_ident(table)}")).scalar_one())
            if cnt != 0:
                raise RuntimeError(f"Refusing to drop non-empty legacy table {table} ({cnt} rows).")
            connection.exec_driver_sql(f"DROP TABLE {_quote_ident(table)}")
        return list(LEGACY_AIR_FREIGHT_DROP_ORDER)

    # SQLite: avoid SQLAlchemy/pysqlite implicit autocommit on DROP TABLE by controlling
    # the DBAPI transaction directly with BEGIN IMMEDIATE.
    raw = connection.connection.dbapi_connection
    prev_isolation = raw.isolation_level
    prev_fk: Optional[int] = None
    in_explicit_tx = False
    try:
        if raw.in_transaction:
            raise RuntimeError(
                "Refusing to drop legacy air freight tables inside a pre-existing SQLite transaction."
            )
        raw.isolation_level = None
        fk_row = raw.execute("PRAGMA foreign_keys").fetchone()
        prev_fk = int(fk_row[0]) if fk_row else None
        if prev_fk != 1:
            raw.execute("PRAGMA foreign_keys = ON")

        raw.execute("BEGIN IMMEDIATE")
        in_explicit_tx = True

        eligibility = inspect_empty_legacy_air_freight_layout(connection)
        if eligibility is None:
            raise RuntimeError(
                "Refusing to drop legacy air freight tables: layout is not strictly empty, "
                "has external references, or does not match the exact legacy schema."
            )

        for table in LEGACY_AIR_FREIGHT_DROP_ORDER:
            # Final defense-in-depth count guard immediately prior to DDL under write lock.
            cnt = int(raw.execute(f"SELECT COUNT(*) FROM {_quote_ident(table)}").fetchone()[0])
            if cnt != 0:
                raise RuntimeError(f"Refusing to drop non-empty legacy table {table} ({cnt} rows).")
            raw.execute(f"DROP TABLE {_quote_ident(table)}")

        violations = raw.execute("PRAGMA foreign_key_check").fetchall()
        if violations:
            raise RuntimeError(
                f"Foreign key violations detected after dropping legacy air freight tables: {violations}"
            )

        raw.execute("COMMIT")
        in_explicit_tx = False
        return list(LEGACY_AIR_FREIGHT_DROP_ORDER)
    except Exception:
        if in_explicit_tx or getattr(raw, "in_transaction", False):
            try:
                raw.execute("ROLLBACK")
            except Exception:
                pass
        raise
    finally:
        # Restore PRAGMA foreign_keys ONLY after COMMIT/ROLLBACK (SQLite ignores it mid-tx).
        if prev_fk is not None and prev_fk != 1:
            try:
                raw.execute(f"PRAGMA foreign_keys = {prev_fk}")
            except Exception:
                pass
        raw.isolation_level = prev_isolation
