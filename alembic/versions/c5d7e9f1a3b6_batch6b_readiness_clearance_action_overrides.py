"""batch6 stage 2 D19 7-document readiness clearance & D25 action block overrides (PR-6B)

Revision ID: c5d7e9f1a3b6
Revises: b4c6d8e0f2a5
Create Date: 2026-12-29 12:00:00.000000

"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "c5d7e9f1a3b6"
down_revision: Union[str, Sequence[str], None] = "b4c6d8e0f2a5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_DRC_TABLE = "document_readiness_clearances"
_DRW_TABLE = "document_readiness_waivers"
_ABO_TABLE = "action_block_overrides"

_DRC_STATUS_VALUES = "('ISSUED','BLOCKED','EXCEPTION_ISSUED','REVOKED')"
_DRW_DOC_KEY_VALUES = "('COC_COI','HBL_MBL','EUR1','COO','COMMERCIAL_INVOICE','PACKING_LIST','E_INVOICE')"
_ABO_ACTION_VALUES = "('START_CLEARANCE','APPROVE_PAYMENT','CLOSE_FILE')"

_CK_DRC_STATUS = "ck_drc_status"
_CK_DRC_DISTINCT_MANAGERS = "ck_drc_distinct_managers"
_CK_DRW_DOC_KEY = "ck_drw_doc_key"
_CK_ABO_ACTION_TYPE = "ck_abo_action_type"

_FK_DRC_IMPORT_FILE = "fk_drc_import_file_id"
_FK_DRW_IMPORT_FILE = "fk_drw_import_file_id"
_FK_ABO_IMPORT_FILE = "fk_abo_import_file_id"
_FK_ABO_TASK = "fk_abo_follow_up_task_id"


def _matching_names(existing: set[str], target: str) -> list[str]:
    return sorted(name for name in existing if name and (name == target or name.endswith(target)))


def _drop_constraints_then_table(
    conn,
    inspector: sa.Inspector,
    existing_tables: set[str],
    table_name: str,
    ck_targets: Sequence[str],
    fk_targets: Sequence[str],
    idx_names: Sequence[str],
) -> None:
    if table_name not in existing_tables:
        return
    is_sqlite = conn.dialect.name == "sqlite"
    existing_cks = {c["name"] for c in inspector.get_check_constraints(table_name) if c.get("name")}
    existing_fks = {f["name"] for f in inspector.get_foreign_keys(table_name) if f.get("name")}
    cks_to_drop = []
    for target in ck_targets:
        cks_to_drop.extend(_matching_names(existing_cks, target))
    fks_to_drop = []
    for target in fk_targets:
        fks_to_drop.extend(_matching_names(existing_fks, target))

    # Drop explicit CHECK constraints and named FKs before dropping the table (portable SQLite/PG).
    if not is_sqlite and (cks_to_drop or fks_to_drop):
        with op.batch_alter_table(table_name, schema=None) as batch_op:
            for fk_name in dict.fromkeys(fks_to_drop):
                batch_op.drop_constraint(op.f(fk_name), type_="foreignkey")
            for ck_name in dict.fromkeys(cks_to_drop):
                batch_op.drop_constraint(op.f(ck_name), type_="check")
    elif is_sqlite and (cks_to_drop or fks_to_drop):
        # Verify FK targets exist before batch_alter_table rebuild (prevents crash on synthetic partial DBs).
        fk_refs = {fk.get("referred_table") for fk in inspector.get_foreign_keys(table_name) if fk.get("referred_table")}
        if not (fk_refs - existing_tables):
            with op.batch_alter_table(table_name, schema=None) as batch_op:
                for fk_name in dict.fromkeys(fks_to_drop):
                    batch_op.drop_constraint(op.f(fk_name), type_="foreignkey")
                for ck_name in dict.fromkeys(cks_to_drop):
                    batch_op.drop_constraint(op.f(ck_name), type_="check")

    existing_idxs = {i["name"] for i in inspector.get_indexes(table_name) if i.get("name")}
    for idx_name in idx_names:
        if idx_name in existing_idxs:
            op.drop_index(idx_name, table_name=table_name)
    op.drop_table(table_name)


def upgrade() -> None:
    """Create document_readiness_clearances, document_readiness_waivers, and action_block_overrides."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    # 1. document_readiness_clearances (OPERATIONAL)
    if _DRC_TABLE not in existing_tables:
        drc_items = [
            sa.Column("clearance_id", sa.Integer(), primary_key=True, autoincrement=True, nullable=False),
            sa.Column("clearance_code", sa.String(length=50), nullable=False),
            sa.Column("import_file_id", sa.Integer(), nullable=False),
            sa.Column("status", sa.String(length=30), nullable=False),
            sa.Column("required_docs_snapshot", sa.Text(), nullable=True),
            sa.Column("manifest_files_json", sa.Text(), nullable=True),
            sa.Column("supplier_message_draft", sa.Text(), nullable=True),
            sa.Column("is_exception", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            sa.Column("exception_reason", sa.Text(), nullable=True),
            sa.Column("approved_by_1", sa.String(length=100), nullable=True),
            sa.Column("approved_by_1_role", sa.String(length=50), nullable=True),
            sa.Column("approved_by_2", sa.String(length=100), nullable=True),
            sa.Column("approved_by_2_role", sa.String(length=50), nullable=True),
            sa.Column("approved_at", sa.DateTime(), nullable=True),
            sa.Column("revoked_reason", sa.Text(), nullable=True),
            sa.Column("revoked_at", sa.DateTime(), nullable=True),
            sa.Column("source_version_fingerprint", sa.String(length=64), nullable=True),
            sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("1")),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("1")),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("created_by", sa.String(length=100), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
            sa.Column("updated_by", sa.String(length=100), nullable=True),
            sa.CheckConstraint(f"status IN {_DRC_STATUS_VALUES}", name=_CK_DRC_STATUS),
            sa.CheckConstraint(
                "approved_by_2 IS NULL OR (approved_by_1 IS NOT NULL AND LOWER(approved_by_1) <> LOWER(approved_by_2))",
                name=_CK_DRC_DISTINCT_MANAGERS,
            ),
        ]
        if "import_files" in existing_tables:
            drc_items.append(
                sa.ForeignKeyConstraint(
                    ["import_file_id"],
                    ["import_files.import_file_id"],
                    name=_FK_DRC_IMPORT_FILE,
                    ondelete="CASCADE",
                )
            )
        op.create_table(_DRC_TABLE, *drc_items)
        op.create_index("ix_document_readiness_clearances_clearance_id", _DRC_TABLE, ["clearance_id"], unique=False)
        op.create_index("ix_document_readiness_clearances_clearance_code", _DRC_TABLE, ["clearance_code"], unique=True)
        op.create_index("ix_document_readiness_clearances_import_file_id", _DRC_TABLE, ["import_file_id"], unique=False)
        op.create_index("ix_document_readiness_clearances_status", _DRC_TABLE, ["status"], unique=False)
        op.create_index("ix_document_readiness_clearances_is_active", _DRC_TABLE, ["is_active"], unique=False)
        existing_tables.add(_DRC_TABLE)

    # 2. document_readiness_waivers (OPERATIONAL)
    if _DRW_TABLE not in existing_tables:
        drw_items = [
            sa.Column("waiver_id", sa.Integer(), primary_key=True, autoincrement=True, nullable=False),
            sa.Column("import_file_id", sa.Integer(), nullable=False),
            sa.Column("doc_key", sa.String(length=40), nullable=False),
            sa.Column("reason", sa.Text(), nullable=False),
            sa.Column("system_considers_required", sa.Boolean(), nullable=False, server_default=sa.text("1")),
            sa.Column("requested_by", sa.String(length=100), nullable=True),
            sa.Column("approved_by", sa.String(length=100), nullable=True),
            sa.Column("approved_by_role", sa.String(length=50), nullable=True),
            sa.Column("approved_at", sa.DateTime(), nullable=True),
            sa.Column("revoked_at", sa.DateTime(), nullable=True),
            sa.Column("revoked_by", sa.String(length=100), nullable=True),
            sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("1")),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("1")),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("created_by", sa.String(length=100), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
            sa.Column("updated_by", sa.String(length=100), nullable=True),
            sa.CheckConstraint(f"doc_key IN {_DRW_DOC_KEY_VALUES}", name=_CK_DRW_DOC_KEY),
        ]
        if "import_files" in existing_tables:
            drw_items.append(
                sa.ForeignKeyConstraint(
                    ["import_file_id"],
                    ["import_files.import_file_id"],
                    name=_FK_DRW_IMPORT_FILE,
                    ondelete="CASCADE",
                )
            )
        op.create_table(_DRW_TABLE, *drw_items)
        op.create_index("ix_document_readiness_waivers_waiver_id", _DRW_TABLE, ["waiver_id"], unique=False)
        op.create_index("ix_document_readiness_waivers_import_file_id", _DRW_TABLE, ["import_file_id"], unique=False)
        op.create_index("ix_document_readiness_waivers_doc_key", _DRW_TABLE, ["doc_key"], unique=False)
        op.create_index("ix_document_readiness_waivers_is_active", _DRW_TABLE, ["is_active"], unique=False)
        existing_tables.add(_DRW_TABLE)

    # 3. action_block_overrides (OPERATIONAL)
    if _ABO_TABLE not in existing_tables:
        abo_items = [
            sa.Column("override_id", sa.Integer(), primary_key=True, autoincrement=True, nullable=False),
            sa.Column("import_file_id", sa.Integer(), nullable=False),
            sa.Column("action_type", sa.String(length=40), nullable=False),
            sa.Column("entity_type", sa.String(length=60), nullable=False),
            sa.Column("entity_id", sa.Integer(), nullable=True),
            sa.Column("blocking_reasons_json", sa.Text(), nullable=True),
            sa.Column("override_reason", sa.Text(), nullable=False),
            sa.Column("approved_by", sa.String(length=100), nullable=False),
            sa.Column("approved_by_role", sa.String(length=50), nullable=False),
            sa.Column("follow_up_task_id", sa.Integer(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.CheckConstraint(f"action_type IN {_ABO_ACTION_VALUES}", name=_CK_ABO_ACTION_TYPE),
        ]
        if "import_files" in existing_tables:
            abo_items.append(
                sa.ForeignKeyConstraint(
                    ["import_file_id"],
                    ["import_files.import_file_id"],
                    name=_FK_ABO_IMPORT_FILE,
                    ondelete="CASCADE",
                )
            )
        if "smart_tasks" in existing_tables:
            abo_items.append(
                sa.ForeignKeyConstraint(
                    ["follow_up_task_id"],
                    ["smart_tasks.task_id"],
                    name=_FK_ABO_TASK,
                    ondelete="RESTRICT",
                )
            )
        op.create_table(_ABO_TABLE, *abo_items)
        op.create_index("ix_action_block_overrides_override_id", _ABO_TABLE, ["override_id"], unique=False)
        op.create_index("ix_action_block_overrides_import_file_id", _ABO_TABLE, ["import_file_id"], unique=False)
        op.create_index("ix_action_block_overrides_action_type", _ABO_TABLE, ["action_type"], unique=False)
        op.create_index("ix_action_block_overrides_follow_up_task_id", _ABO_TABLE, ["follow_up_task_id"], unique=False)


def downgrade() -> None:
    """Cleanly reverse PR-6B: drop CHECK constraints and named FKs before dropping tables."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    _drop_constraints_then_table(
        conn,
        inspector,
        existing_tables,
        _ABO_TABLE,
        ck_targets=(_CK_ABO_ACTION_TYPE,),
        fk_targets=(_FK_ABO_TASK, _FK_ABO_IMPORT_FILE),
        idx_names=(
            "ix_action_block_overrides_follow_up_task_id",
            "ix_action_block_overrides_action_type",
            "ix_action_block_overrides_import_file_id",
            "ix_action_block_overrides_override_id",
        ),
    )
    _drop_constraints_then_table(
        conn,
        inspector,
        existing_tables,
        _DRW_TABLE,
        ck_targets=(_CK_DRW_DOC_KEY,),
        fk_targets=(_FK_DRW_IMPORT_FILE,),
        idx_names=(
            "ix_document_readiness_waivers_is_active",
            "ix_document_readiness_waivers_doc_key",
            "ix_document_readiness_waivers_import_file_id",
            "ix_document_readiness_waivers_waiver_id",
        ),
    )
    _drop_constraints_then_table(
        conn,
        inspector,
        existing_tables,
        _DRC_TABLE,
        ck_targets=(_CK_DRC_DISTINCT_MANAGERS, _CK_DRC_STATUS),
        fk_targets=(_FK_DRC_IMPORT_FILE,),
        idx_names=(
            "ix_document_readiness_clearances_is_active",
            "ix_document_readiness_clearances_status",
            "ix_document_readiness_clearances_import_file_id",
            "ix_document_readiness_clearances_clearance_code",
            "ix_document_readiness_clearances_clearance_id",
        ),
    )
