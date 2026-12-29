"""create partial unique index uq_acid_sessions_active_number on acid_registration_sessions (F32:13)

Revision ID: d6e8f0a2b4c7
Revises: c5d7e9f1a3b6
Create Date: 2026-12-29

Notes (OWN-02):
- Excludes empty/pending placeholders ('', 'PENDING', 'REQUESTED', 'DRAFT').
- Pre-check fails loudly if active duplicate issued ACID numbers already exist; NO automatic
  deduplication or row deletion is performed.
- `import_files.acid_number` is intentionally NOT given a unique index here because split/partial
  shipments linked via `parent_import_file_id` can share an ACID number and SQLite cannot express
  connected-component equality in a partial unique index (marked BLOCKED).
"""

from __future__ import annotations

from collections import Counter
import re
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "d6e8f0a2b4c7"
down_revision: Union[str, Sequence[str], None] = "c5d7e9f1a3b6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE_NAME = "acid_registration_sessions"
INDEX_NAME = "uq_acid_sessions_active_number"
WHERE_SQL = (
    "is_active = 1 "
    "AND UPPER(TRIM(acid_number)) NOT IN ('', 'PENDING', 'REQUESTED', 'DRAFT')"
)

_ARABIC_INDIC_MAP = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_ACID_PENDING_VALUES = frozenset({"", "PENDING", "REQUESTED", "DRAFT"})


def _normalize_acid_value(value: str | None) -> str:
    """Self-contained mirror of normalize_acid_value so migration never breaks on app refactors."""
    if value is None:
        return ""
    s = str(value).strip()
    if not s:
        return ""
    upper = s.upper()
    if upper in _ACID_PENDING_VALUES:
        return upper
    return re.sub(r"[\s\-–—]+", "", s.translate(_ARABIC_INDIC_MAP))


def _mask_acid(value: str) -> str:
    s = (value or "").strip()
    if len(s) <= 8:
        return "***"
    return f"{s[:4]}***{s[-4:]}"


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if TABLE_NAME not in set(inspector.get_table_names()):
        return

    existing_indexes = {idx["name"] for idx in inspector.get_indexes(TABLE_NAME) if idx.get("name")}
    if INDEX_NAME in existing_indexes:
        return

    # Fail loudly on existing active duplicate issued ACID numbers (after normalization) —
    # never auto-fix or delete rows.
    rows = bind.execute(
        sa.text(
            f"""
            SELECT acid_number
            FROM {TABLE_NAME}
            WHERE {WHERE_SQL}
            """
        )
    ).fetchall()
    counts: Counter[str] = Counter()
    for (raw_acid,) in rows:
        norm = _normalize_acid_value(raw_acid)
        if norm in _ACID_PENDING_VALUES:
            continue
        counts[norm] += 1
    dups = sorted(
        ((norm, cnt) for norm, cnt in counts.items() if cnt > 1),
        key=lambda item: (-item[1], item[0]),
    )
    if dups:
        summary = ", ".join(f"{_mask_acid(norm)} (x{cnt})" for norm, cnt in dups[:10])
        if len(dups) > 10:
            summary += f", ... (+{len(dups) - 10} more)"
        raise RuntimeError(
            f"F32:13 pre-check failed: found {len(dups)} duplicate active issued ACID value(s) in "
            f"{TABLE_NAME}: {summary}. Manual remediation is required before creating {INDEX_NAME}; "
            f"no rows were modified or deleted."
        )

    # Note: SQLite lacks a native Arabic-Indic/Persian TRANSLATE() function, so raw SQL writes
    # bypassing the application cannot be normalized inside the index expression itself.
    # That gap is mitigated by the Python normalized pre-check above plus ORM/service-layer
    # normalization (and UPPER/TRIM placeholder filtering in WHERE_SQL).
    op.create_index(
        INDEX_NAME,
        TABLE_NAME,
        ["acid_number"],
        unique=True,
        sqlite_where=sa.text(WHERE_SQL),
        postgresql_where=sa.text(WHERE_SQL),
    )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if TABLE_NAME not in set(inspector.get_table_names()):
        return
    existing_indexes = {idx["name"] for idx in inspector.get_indexes(TABLE_NAME) if idx.get("name")}
    if INDEX_NAME in existing_indexes:
        op.drop_index(INDEX_NAME, table_name=TABLE_NAME)
