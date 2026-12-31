"""Batch A (#4 + #6 / OD-07): Family-aware ACID DB guard & reopened_after_export flag.

Revision ID: a8c4e2f1b9d3
Revises: d9f1b3c5e7a9
Create Date: 2026-12-31

Changes:
- Add ``import_files.reopened_after_export BOOLEAN NOT NULL DEFAULT 0`` (OD-07).
- Add partial unique index ``uq_import_files_root_acid`` on active, non-split root
  rows with non-placeholder ``acid_number`` values.
- Add SQLite ``BEFORE INSERT`` and ``BEFORE UPDATE OF acid_number, parent_import_file_id, is_active``
  triggers enforcing family-aware uniqueness of normalized 19-digit ``acid_number``
  (converting Arabic-Indic/Persian digits and stripping whitespace/hyphens) while allowing
  split-shipment families linked via ``parent_import_file_id`` to share the same ACID.
- Reversible ``downgrade()`` drops both triggers, the partial unique index, and
  ``reopened_after_export``.
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a8c4e2f1b9d3"
down_revision: Union[str, Sequence[str], None] = "d9f1b3c5e7a9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

INDEX_NAME = "uq_import_files_root_acid"
TRG_INS = "trg_import_files_acid_unique_ins"
TRG_UPD = "trg_import_files_acid_unique_upd"

# Digit translation matching modules/common/acid_rules.py (_ARABIC_INDIC_MAP)
_DIGIT_MAP = (
    ("٠", "0"), ("١", "1"), ("٢", "2"), ("٣", "3"), ("٤", "4"),
    ("٥", "5"), ("٦", "6"), ("٧", "7"), ("٨", "8"), ("٩", "9"),
    ("۰", "0"), ("۱", "1"), ("۲", "2"), ("۳", "3"), ("۴", "4"),
    ("۵", "5"), ("۶", "6"), ("۷", "7"), ("۸", "8"), ("۹", "9"),
)
_STRIP_CHARS = (" ", "-", "–", "—", "\u00a0")


def _sql_normalize_acid(col_expr: str) -> str:
    """Return a pure SQLite expression normalizing whitespace, hyphens, and Arabic-Indic/Persian digits."""
    expr = f"TRIM(COALESCE({col_expr}, ''))"
    expr = (
        f"REPLACE(REPLACE(REPLACE(REPLACE(REPLACE({expr}, "
        f"CHAR(9), ''), CHAR(10), ''), CHAR(11), ''), CHAR(12), ''), CHAR(13), '')"
    )
    for ch in _STRIP_CHARS:
        expr = f"REPLACE({expr}, '{ch}', '')"
    for src, dst in _DIGIT_MAP:
        expr = f"REPLACE({expr}, '{src}', '{dst}')"
    return f"UPPER({expr})"


def _is_valid_issued_expr(norm_expr: str) -> str:
    """True when normalized expression is a 19-digit ASCII numeric ACID (not a waiting placeholder)."""
    return (
        f"({norm_expr} <> '' "
        f"AND {norm_expr} NOT IN ('PENDING', 'REQUESTED', 'DRAFT') "
        f"AND LENGTH({norm_expr}) = 19 "
        f"AND {norm_expr} NOT GLOB '*[^0-9]*')"
    )


def _table_exists(conn: sa.Connection, table_name: str) -> bool:
    row = conn.execute(
        sa.text("SELECT 1 FROM sqlite_master WHERE type='table' AND name=:t")
        if conn.dialect.name == "sqlite"
        else sa.text(
            "SELECT 1 FROM information_schema.tables WHERE table_name = :t"
        ),
        {"t": table_name},
    ).scalar()
    return bool(row)


def _column_exists(conn: sa.Connection, table_name: str, column_name: str) -> bool:
    rows = conn.execute(sa.text(f'PRAGMA table_info("{table_name}")')).fetchall()
    return any(r[1] == column_name for r in rows)


def _build_insert_trigger_sql() -> str:
    new_norm = _sql_normalize_acid("NEW.acid_number")
    other_norm = _sql_normalize_acid("other.acid_number")
    new_valid = _is_valid_issued_expr(new_norm)
    return f"""
CREATE TRIGGER {TRG_INS}
BEFORE INSERT ON import_files
WHEN NEW.is_active = 1 AND {new_valid}
BEGIN
    SELECT RAISE(ABORT, 'ACID_NUMBER_CONFLICT')
    WHERE EXISTS (
        SELECT 1
        FROM import_files other
        WHERE other.is_active = 1
          AND {other_norm} = {new_norm}
          AND (
              WITH RECURSIVE
              other_anc(id, parent_id, depth) AS (
                  SELECT other.import_file_id, other.parent_import_file_id, 0
                  UNION ALL
                  SELECT p.import_file_id, p.parent_import_file_id, other_anc.depth + 1
                  FROM import_files p
                  JOIN other_anc ON p.import_file_id = other_anc.parent_id
                  WHERE p.is_active = 1 AND other_anc.depth < 32
              ),
              new_anc(id, parent_id, depth) AS (
                  SELECT NEW.parent_import_file_id,
                         (SELECT p0.parent_import_file_id FROM import_files p0
                          WHERE p0.import_file_id = NEW.parent_import_file_id AND p0.is_active = 1),
                         0
                  WHERE NEW.parent_import_file_id IS NOT NULL
                  UNION ALL
                  SELECT p.import_file_id, p.parent_import_file_id, new_anc.depth + 1
                  FROM import_files p
                  JOIN new_anc ON p.import_file_id = new_anc.parent_id
                  WHERE p.is_active = 1 AND new_anc.depth < 32
              )
              SELECT COALESCE(
                  (SELECT id FROM other_anc WHERE parent_id IS NULL LIMIT 1),
                  (SELECT id FROM other_anc ORDER BY depth DESC LIMIT 1)
              )
              <>
              COALESCE(
                  (SELECT id FROM new_anc WHERE parent_id IS NULL LIMIT 1),
                  (SELECT id FROM new_anc ORDER BY depth DESC LIMIT 1),
                  -1
              )
          )
    );
END;
"""


def _build_update_trigger_sql() -> str:
    new_norm = _sql_normalize_acid("NEW.acid_number")
    other_norm = _sql_normalize_acid("other.acid_number")
    new_valid = _is_valid_issued_expr(new_norm)
    return f"""
CREATE TRIGGER {TRG_UPD}
BEFORE UPDATE OF acid_number, parent_import_file_id, is_active ON import_files
WHEN NEW.is_active = 1 AND {new_valid}
BEGIN
    SELECT RAISE(ABORT, 'ACID_NUMBER_CONFLICT')
    WHERE EXISTS (
        SELECT 1
        FROM import_files other
        WHERE other.is_active = 1
          AND other.import_file_id <> NEW.import_file_id
          AND {other_norm} = {new_norm}
          AND (
              WITH RECURSIVE
              other_anc(id, parent_id, depth) AS (
                  SELECT other.import_file_id, other.parent_import_file_id, 0
                  UNION ALL
                  SELECT p.import_file_id, p.parent_import_file_id, other_anc.depth + 1
                  FROM import_files p
                  JOIN other_anc ON p.import_file_id = other_anc.parent_id
                  WHERE p.is_active = 1 AND other_anc.depth < 32
              ),
              new_anc(id, parent_id, depth) AS (
                  SELECT CASE
                             WHEN NEW.parent_import_file_id IS NOT NULL THEN NEW.parent_import_file_id
                             ELSE NEW.import_file_id
                         END,
                         CASE
                             WHEN NEW.parent_import_file_id IS NOT NULL THEN (
                                 SELECT p0.parent_import_file_id FROM import_files p0
                                 WHERE p0.import_file_id = NEW.parent_import_file_id AND p0.is_active = 1
                             )
                             ELSE NULL
                         END,
                         0
                  UNION ALL
                  SELECT p.import_file_id, p.parent_import_file_id, new_anc.depth + 1
                  FROM import_files p
                  JOIN new_anc ON p.import_file_id = new_anc.parent_id
                  WHERE p.is_active = 1 AND new_anc.depth < 32
              )
              SELECT COALESCE(
                  (SELECT id FROM other_anc WHERE parent_id IS NULL LIMIT 1),
                  (SELECT id FROM other_anc ORDER BY depth DESC LIMIT 1)
              )
              <>
              COALESCE(
                  (SELECT id FROM new_anc WHERE parent_id IS NULL LIMIT 1),
                  (SELECT id FROM new_anc ORDER BY depth DESC LIMIT 1),
                  -1
              )
          )
    );
END;
"""


def _check_existing_root_acid_duplicates(conn: sa.Connection) -> None:
    """Fail loudly (with masked ACIDs) if duplicate active root non-placeholder ACIDs exist.

    Predicate matches ``uq_import_files_root_acid`` (all non-empty active root values
    outside ``ACID_PENDING_VALUES`` — including non-19-digit strings like ``'TBD'``).
    """
    rows = conn.execute(
        sa.text(
            "SELECT import_file_id, acid_number FROM import_files "
            "WHERE is_active = 1 AND parent_import_file_id IS NULL AND acid_number IS NOT NULL"
        )
    ).fetchall()
    from collections import defaultdict
    from modules.common.acid_rules import ACID_PENDING_VALUES, mask_acid, normalize_acid_value

    buckets: dict[str, list[int]] = defaultdict(list)
    for fid, acid in rows:
        norm = normalize_acid_value(acid).upper()
        if norm and norm not in ACID_PENDING_VALUES:
            buckets[norm].append(fid)
    dups = {k: v for k, v in buckets.items() if len(v) > 1}
    if dups:
        details = ", ".join(f"{mask_acid(k)} (ids={v})" for k, v in sorted(dups.items()))
        raise RuntimeError(f"Duplicate active root ACID numbers block migration: {details}")


def upgrade() -> None:
    conn = op.get_bind()
    if not _table_exists(conn, "import_files"):
        return

    # 1. Pre-flight check BEFORE any schema DDL so failure leaves the DB untouched.
    if conn.dialect.name == "sqlite":
        _check_existing_root_acid_duplicates(conn)

    # 2. OD-07: Add reopened_after_export flag idempotently.
    if not _column_exists(conn, "import_files", "reopened_after_export"):
        with op.batch_alter_table("import_files") as batch_op:
            batch_op.add_column(
                sa.Column(
                    "reopened_after_export",
                    sa.Boolean(),
                    nullable=False,
                    server_default=sa.text("0"),
                )
            )

    if conn.dialect.name != "sqlite":
        return

    # 3. Partial unique index on active root rows (excluding waiting/placeholder values).
    conn.exec_driver_sql(f"DROP INDEX IF EXISTS {INDEX_NAME}")
    conn.exec_driver_sql(
        f"""
        CREATE UNIQUE INDEX {INDEX_NAME}
        ON import_files (acid_number)
        WHERE acid_number IS NOT NULL
          AND TRIM(acid_number) <> ''
          AND UPPER(TRIM(acid_number)) NOT IN ('PENDING', 'REQUESTED', 'DRAFT')
          AND parent_import_file_id IS NULL
          AND is_active = 1;
        """
    )

    # 4. Family-aware BEFORE INSERT / BEFORE UPDATE triggers (normalized 19-digit ACID).
    conn.exec_driver_sql(f"DROP TRIGGER IF EXISTS {TRG_INS}")
    conn.exec_driver_sql(f"DROP TRIGGER IF EXISTS {TRG_UPD}")
    conn.exec_driver_sql(_build_insert_trigger_sql())
    conn.exec_driver_sql(_build_update_trigger_sql())


def downgrade() -> None:
    conn = op.get_bind()
    if not _table_exists(conn, "import_files"):
        return
    if conn.dialect.name == "sqlite":
        conn.exec_driver_sql(f"DROP TRIGGER IF EXISTS {TRG_INS}")
        conn.exec_driver_sql(f"DROP TRIGGER IF EXISTS {TRG_UPD}")
        conn.exec_driver_sql(f"DROP INDEX IF EXISTS {INDEX_NAME}")

    if _column_exists(conn, "import_files", "reopened_after_export"):
        with op.batch_alter_table("import_files") as batch_op:
            batch_op.drop_column("reopened_after_export")  # safe-drop-approved
