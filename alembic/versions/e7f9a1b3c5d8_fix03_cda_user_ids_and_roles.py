"""FIX-03: Add stable user_id FKs, role_code snapshots, and SoD/role CHECKs on customs_declaration_adjustments

Revision ID: e7f9a1b3c5d8
Revises: d6e8f0a2b4c7
Create Date: 2026-12-29

Owner decisions (OWN-03 / DEC-F03-04 / DEC-F03-05):
- Expand-only migration: all 9 new columns are nullable=True so legacy rows are preserved untouched.
- ON DELETE SET NULL on all 5 *_user_id FK columns referencing users.user_id while keeping legacy
  *_by text columns and *_role_code snapshots intact forever.
- New CHECK constraints enforce triple SoD by users.user_id and restrict finance/gm role snapshots,
  allowing NULL for unmapped legacy rows.
- Zero automatic user backfill, zero role promotion, zero deletion of legacy rows.
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "e7f9a1b3c5d8"
down_revision: Union[str, Sequence[str], None] = "d6e8f0a2b4c7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_ADJ_TABLE = "customs_declaration_adjustments"
_USERS_TABLE = "users"

_NEW_COLUMNS: tuple[tuple[str, sa.types.TypeEngine], ...] = (
    ("created_by_user_id", sa.Integer()),
    ("created_by_role_code", sa.String(length=50)),
    ("finance_approved_by_user_id", sa.Integer()),
    ("finance_approved_by_role_code", sa.String(length=50)),
    ("gm_approved_by_user_id", sa.Integer()),
    ("gm_approved_by_role_code", sa.String(length=50)),
    ("rejected_by_user_id", sa.Integer()),
    ("rejected_by_role_code", sa.String(length=50)),
    ("updated_by_user_id", sa.Integer()),
)

_NEW_FKS: tuple[tuple[str, str], ...] = (
    ("fk_cda_created_by_user_id", "created_by_user_id"),
    ("fk_cda_finance_approved_by_user_id", "finance_approved_by_user_id"),
    ("fk_cda_gm_approved_by_user_id", "gm_approved_by_user_id"),
    ("fk_cda_rejected_by_user_id", "rejected_by_user_id"),
    ("fk_cda_updated_by_user_id", "updated_by_user_id"),
)

_NEW_INDEXES: tuple[tuple[str, str], ...] = (
    ("ix_cda_created_by_user_id", "created_by_user_id"),
    ("ix_cda_finance_approved_by_user_id", "finance_approved_by_user_id"),
    ("ix_cda_gm_approved_by_user_id", "gm_approved_by_user_id"),
    ("ix_cda_rejected_by_user_id", "rejected_by_user_id"),
)

_NEW_CHECKS: tuple[tuple[str, str], ...] = (
    (
        "ck_cda_sod_uid_finance_not_creator",
        "finance_approved_by_user_id IS NULL OR created_by_user_id IS NULL "
        "OR finance_approved_by_user_id <> created_by_user_id",
    ),
    (
        "ck_cda_sod_uid_gm_not_creator",
        "gm_approved_by_user_id IS NULL OR created_by_user_id IS NULL "
        "OR gm_approved_by_user_id <> created_by_user_id",
    ),
    (
        "ck_cda_sod_uid_gm_not_finance",
        "finance_approved_by_user_id IS NULL OR gm_approved_by_user_id IS NULL "
        "OR gm_approved_by_user_id <> finance_approved_by_user_id",
    ),
    (
        "ck_cda_finance_role_allowed",
        "finance_approved_by_role_code IS NULL "
        "OR finance_approved_by_role_code IN ('FINANCE_MANAGER', 'ADMIN', 'OPERATIONS_MANAGER')",
    ),
    (
        "ck_cda_gm_role_allowed",
        "gm_approved_by_role_code IS NULL OR gm_approved_by_role_code = 'GENERAL_MANAGER'",
    ),
)


def _matching_names(existing: set[str], target: str) -> list[str]:
    return sorted(name for name in existing if name and (name == target or name.endswith(target)))


def _missing_fk_targets(inspector: sa.Inspector, table_name: str, existing_tables: set[str]) -> set[str]:
    refs = {
        fk.get("referred_table")
        for fk in inspector.get_foreign_keys(table_name)
        if fk.get("referred_table")
    }
    return refs - existing_tables


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())
    if _ADJ_TABLE not in existing_tables:
        return

    existing_cols = {c["name"] for c in inspector.get_columns(_ADJ_TABLE)}
    existing_fks = {f["name"] for f in inspector.get_foreign_keys(_ADJ_TABLE) if f.get("name")}
    existing_cks = {c["name"] for c in inspector.get_check_constraints(_ADJ_TABLE) if c.get("name")}
    existing_idxs = {i["name"] for i in inspector.get_indexes(_ADJ_TABLE) if i.get("name")}

    cols_to_add = [(name, col_type) for name, col_type in _NEW_COLUMNS if name not in existing_cols]
    has_users = _USERS_TABLE in existing_tables
    fks_to_add = (
        [(fk_name, col_name) for fk_name, col_name in _NEW_FKS if not _matching_names(existing_fks, fk_name)]
        if has_users
        else []
    )
    cks_to_add = [
        (ck_name, expr) for ck_name, expr in _NEW_CHECKS if not _matching_names(existing_cks, ck_name)
    ]

    is_sqlite = conn.dialect.name == "sqlite"
    if cols_to_add or fks_to_add or cks_to_add:
        if is_sqlite and _missing_fk_targets(inspector, _ADJ_TABLE, existing_tables):
            # Partial synthetic SQLite DB missing a referenced parent table: add columns only.
            for name, col_type in cols_to_add:
                op.add_column(_ADJ_TABLE, sa.Column(name, col_type, nullable=True))
        else:
            with op.batch_alter_table(_ADJ_TABLE, schema=None) as batch_op:
                for name, col_type in cols_to_add:
                    batch_op.add_column(sa.Column(name, col_type, nullable=True))
                for fk_name, col_name in fks_to_add:
                    batch_op.create_foreign_key(
                        fk_name,
                        _USERS_TABLE,
                        [col_name],
                        ["user_id"],
                        ondelete="SET NULL",
                    )
                for ck_name, expr in cks_to_add:
                    batch_op.create_check_constraint(ck_name, expr)

    # Refresh column/index metadata after alter before creating indexes.
    refreshed_inspector = sa.inspect(conn)
    refreshed_cols = {c["name"] for c in refreshed_inspector.get_columns(_ADJ_TABLE)}
    refreshed_idxs = {i["name"] for i in refreshed_inspector.get_indexes(_ADJ_TABLE) if i.get("name")}
    for idx_name, col_name in _NEW_INDEXES:
        if col_name in refreshed_cols and idx_name not in refreshed_idxs and idx_name not in existing_idxs:
            op.create_index(idx_name, _ADJ_TABLE, [col_name], unique=False)


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())
    if _ADJ_TABLE not in existing_tables:
        return

    target_col_names = {name for name, _col_type in _NEW_COLUMNS}
    target_idx_names = {idx_name for idx_name, _col_name in _NEW_INDEXES}
    for idx in inspector.get_indexes(_ADJ_TABLE):
        idx_name = idx.get("name")
        if not idx_name:
            continue
        idx_cols = set(idx.get("column_names") or ())
        if idx_name in target_idx_names or (idx_cols & target_col_names):
            op.drop_index(idx_name, table_name=_ADJ_TABLE)

    refreshed_inspector = sa.inspect(conn)
    existing_cols = {c["name"] for c in refreshed_inspector.get_columns(_ADJ_TABLE)}
    existing_fks = {f["name"] for f in refreshed_inspector.get_foreign_keys(_ADJ_TABLE) if f.get("name")}
    existing_cks = {c["name"] for c in refreshed_inspector.get_check_constraints(_ADJ_TABLE) if c.get("name")}

    cks_to_drop: list[str] = []
    for ck_name, _expr in _NEW_CHECKS:
        cks_to_drop.extend(_matching_names(existing_cks, ck_name))
    fks_to_drop: list[str] = []
    for fk_name, _col_name in _NEW_FKS:
        fks_to_drop.extend(_matching_names(existing_fks, fk_name))
    cols_to_drop = [name for name, _col_type in _NEW_COLUMNS if name in existing_cols]

    if not (cks_to_drop or fks_to_drop or cols_to_drop):
        return

    is_sqlite = conn.dialect.name == "sqlite"
    if is_sqlite and _missing_fk_targets(refreshed_inspector, _ADJ_TABLE, existing_tables):
        return

    with op.batch_alter_table(_ADJ_TABLE, schema=None) as batch_op:
        for ck_name in dict.fromkeys(cks_to_drop):
            batch_op.drop_constraint(op.f(ck_name), type_="check")
        for fk_name in dict.fromkeys(fks_to_drop):
            batch_op.drop_constraint(op.f(fk_name), type_="foreignkey")
        for col_name in cols_to_drop:
            batch_op.drop_column(col_name)
