"""batch4 stage 2 consultation approval snapshot, final exemption resolution, declaration lock & adjustments (PR-4B)

Revision ID: e1f3a5b7c9d2
Revises: d0e2f4a6b8c1
Create Date: 2026-12-28 20:15:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "e1f3a5b7c9d2"
down_revision: Union[str, Sequence[str], None] = "d0e2f4a6b8c1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_CONSULT_TABLE = "customs_consultation_sessions"
_BUDGET_TABLE = "import_budget_approvals"
_CLEARANCE_TABLE = "customs_clearance_records"
_SMART_TASKS_TABLE = "smart_tasks"
_IMPORT_FILES_TABLE = "import_files"
_ADJ_TABLE = "customs_declaration_adjustments"

_EXEMP_STATUS_CK = "ck_ccr_exemption_resolution_status"
_EXEMP_STATUS_VALUES = "('APPLIED','NOT_APPLIED','PARTIAL')"
_BUDGET_CONSULT_FK = "fk_iba_consultation_id"
_BUDGET_CONSULT_IX = "ix_import_budget_approvals_consultation_id"
_CCR_EXEMP_TASK_FK = "fk_ccr_exemption_resolution_task_id"

_ADJ_TYPE_VALUES = "('DUTY_DIFFERENCE','VALUATION','EXEMPTION_REVERSAL','OTHER')"
_ADJ_STATUS_VALUES = "('PENDING_APPROVAL','FINANCE_APPROVED','APPROVED','REJECTED')"


def _missing_fk_targets(
    inspector: sa.Inspector,
    existing_tables: set[str],
    table_name: str,
    extra_targets: Sequence[str] = (),
) -> set[str]:
    """Return any FK target table missing from the DB (batch_alter_table reflects all FK targets)."""
    targets = set(extra_targets)
    if table_name in existing_tables:
        for fk in inspector.get_foreign_keys(table_name):
            ref_table = fk.get("referred_table")
            if ref_table:
                targets.add(ref_table)
    return targets - existing_tables


def _matching_ck_names(existing_cks: set[str], target_name: str) -> list[str]:
    """Match a check constraint created either raw or with SQLAlchemy's ck_<table>_<name> convention."""
    return sorted(ck for ck in existing_cks if ck and (ck == target_name or ck.endswith(target_name)))


def _matching_fk_names(existing_fks: set[str], target_name: str) -> list[str]:
    """Match a foreign key constraint created either raw or with SQLAlchemy's naming convention."""
    return sorted(fk for fk in existing_fks if fk and (fk == target_name or fk.endswith(target_name)))


def upgrade() -> None:
    """Add consultation approval, budget snapshot, exemption resolution, declaration lock, and adjustments table."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    # 1. customs_consultation_sessions: approved_at, approved_by
    if _CONSULT_TABLE in existing_tables:
        existing_cols = {c["name"] for c in inspector.get_columns(_CONSULT_TABLE)}
        needs_col = any(col not in existing_cols for col in ("approved_at", "approved_by"))
        if needs_col and not _missing_fk_targets(inspector, existing_tables, _CONSULT_TABLE):
            with op.batch_alter_table(_CONSULT_TABLE, schema=None) as batch_op:
                if "approved_at" not in existing_cols:
                    batch_op.add_column(sa.Column("approved_at", sa.DateTime(), nullable=True))
                if "approved_by" not in existing_cols:
                    batch_op.add_column(sa.Column("approved_by", sa.String(length=100), nullable=True))

    # 2. import_budget_approvals: consultation_id (ON DELETE SET NULL), consultation_snapshot_json, consultation_snapshot_at
    if _BUDGET_TABLE in existing_tables:
        existing_cols = {c["name"] for c in inspector.get_columns(_BUDGET_TABLE)}
        existing_fks = {fk["name"] for fk in inspector.get_foreign_keys(_BUDGET_TABLE) if fk.get("name")}
        existing_ixs = {ix["name"] for ix in inspector.get_indexes(_BUDGET_TABLE) if ix.get("name")}
        needs_col = any(
            col not in existing_cols
            for col in ("consultation_id", "consultation_snapshot_json", "consultation_snapshot_at")
        )
        can_add_fk = _CONSULT_TABLE in existing_tables
        needs_fk = can_add_fk and not _matching_fk_names(existing_fks, _BUDGET_CONSULT_FK)
        needs_ix = _BUDGET_CONSULT_IX not in existing_ixs and op.f(_BUDGET_CONSULT_IX) not in existing_ixs
        if (needs_col or needs_fk or needs_ix) and not _missing_fk_targets(
            inspector, existing_tables, _BUDGET_TABLE, (_CONSULT_TABLE,) if can_add_fk else ()
        ):
            with op.batch_alter_table(_BUDGET_TABLE, schema=None) as batch_op:
                if "consultation_id" not in existing_cols:
                    batch_op.add_column(sa.Column("consultation_id", sa.Integer(), nullable=True))
                if "consultation_snapshot_json" not in existing_cols:
                    batch_op.add_column(sa.Column("consultation_snapshot_json", sa.JSON(), nullable=True))
                if "consultation_snapshot_at" not in existing_cols:
                    batch_op.add_column(sa.Column("consultation_snapshot_at", sa.DateTime(), nullable=True))
                if needs_fk:
                    batch_op.create_foreign_key(
                        _BUDGET_CONSULT_FK,
                        _CONSULT_TABLE,
                        ["consultation_id"],
                        ["consultation_id"],
                        ondelete="SET NULL",
                    )
                if needs_ix:
                    batch_op.create_index(op.f(_BUDGET_CONSULT_IX), ["consultation_id"], unique=False)

    # 3. customs_clearance_records: declaration lock + exemption resolution fields
    if _CLEARANCE_TABLE in existing_tables:
        existing_cols = {c["name"] for c in inspector.get_columns(_CLEARANCE_TABLE)}
        existing_cks = {c["name"] for c in inspector.get_check_constraints(_CLEARANCE_TABLE) if c.get("name")}
        existing_fks = {fk["name"] for fk in inspector.get_foreign_keys(_CLEARANCE_TABLE) if fk.get("name")}
        col_names = (
            "is_declaration_locked",
            "declaration_locked_at",
            "declaration_locked_by",
            "exemption_resolution_status",
            "exemption_not_applied_reason",
            "exemption_difference_egp",
            "exemption_resolution_task_id",
        )
        needs_col = any(col not in existing_cols for col in col_names)
        needs_ck = not _matching_ck_names(existing_cks, _EXEMP_STATUS_CK)
        can_add_task_fk = _SMART_TASKS_TABLE in existing_tables
        needs_fk = can_add_task_fk and not _matching_fk_names(existing_fks, _CCR_EXEMP_TASK_FK)
        if (needs_col or needs_ck or needs_fk) and not _missing_fk_targets(
            inspector, existing_tables, _CLEARANCE_TABLE, (_SMART_TASKS_TABLE,) if can_add_task_fk else ()
        ):
            with op.batch_alter_table(_CLEARANCE_TABLE, schema=None) as batch_op:
                if "is_declaration_locked" not in existing_cols:
                    batch_op.add_column(
                        sa.Column(
                            "is_declaration_locked",
                            sa.Boolean(),
                            nullable=False,
                            server_default=sa.text("0"),
                        )
                    )
                if "declaration_locked_at" not in existing_cols:
                    batch_op.add_column(sa.Column("declaration_locked_at", sa.DateTime(), nullable=True))
                if "declaration_locked_by" not in existing_cols:
                    batch_op.add_column(sa.Column("declaration_locked_by", sa.String(length=100), nullable=True))
                if "exemption_resolution_status" not in existing_cols:
                    batch_op.add_column(sa.Column("exemption_resolution_status", sa.String(length=25), nullable=True))
                if "exemption_not_applied_reason" not in existing_cols:
                    batch_op.add_column(sa.Column("exemption_not_applied_reason", sa.Text(), nullable=True))
                if "exemption_difference_egp" not in existing_cols:
                    batch_op.add_column(
                        sa.Column("exemption_difference_egp", sa.Numeric(precision=14, scale=2), nullable=True)
                    )
                if "exemption_resolution_task_id" not in existing_cols:
                    batch_op.add_column(sa.Column("exemption_resolution_task_id", sa.Integer(), nullable=True))
                if needs_ck:
                    batch_op.create_check_constraint(
                        _EXEMP_STATUS_CK,
                        f"exemption_resolution_status IS NULL OR exemption_resolution_status IN {_EXEMP_STATUS_VALUES}",
                    )
                if needs_fk:
                    batch_op.create_foreign_key(
                        _CCR_EXEMP_TASK_FK,
                        _SMART_TASKS_TABLE,
                        ["exemption_resolution_task_id"],
                        ["task_id"],
                        ondelete="SET NULL",
                    )

    # 4. New table: customs_declaration_adjustments
    if (
        _ADJ_TABLE not in existing_tables
        and _CLEARANCE_TABLE in existing_tables
        and _IMPORT_FILES_TABLE in existing_tables
    ):
        op.create_table(
            _ADJ_TABLE,
            sa.Column("adjustment_id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("adjustment_code", sa.String(length=50), nullable=False),
            sa.Column("customs_clearance_id", sa.Integer(), nullable=False),
            sa.Column("import_file_id", sa.Integer(), nullable=False),
            sa.Column("adjustment_type", sa.String(length=30), nullable=False),
            sa.Column("amount_delta_egp", sa.Numeric(precision=14, scale=2), nullable=False),
            sa.Column("reason", sa.Text(), nullable=False),
            sa.Column("supporting_document_ref", sa.String(length=255), nullable=True),
            sa.Column("created_by", sa.String(length=100), nullable=False),
            sa.Column("finance_approved_by", sa.String(length=100), nullable=True),
            sa.Column("finance_approved_at", sa.DateTime(), nullable=True),
            sa.Column("gm_approved_by", sa.String(length=100), nullable=True),
            sa.Column("gm_approved_at", sa.DateTime(), nullable=True),
            sa.Column("rejected_by", sa.String(length=100), nullable=True),
            sa.Column("rejected_at", sa.DateTime(), nullable=True),
            sa.Column("rejection_reason", sa.Text(), nullable=True),
            sa.Column(
                "status",
                sa.String(length=25),
                server_default="PENDING_APPROVAL",
                nullable=False,
            ),
            sa.Column("is_active", sa.Boolean(), server_default=sa.text("1"), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("updated_by", sa.String(length=100), nullable=True),
            sa.CheckConstraint(
                f"adjustment_type IN {_ADJ_TYPE_VALUES}",
                name="ck_cda_adjustment_type",
            ),
            sa.CheckConstraint(
                f"status IN {_ADJ_STATUS_VALUES}",
                name="ck_cda_status",
            ),
            sa.CheckConstraint(
                "finance_approved_by IS NULL OR LOWER(finance_approved_by) <> LOWER(created_by)",
                name="ck_cda_sod_finance_not_creator",
            ),
            sa.CheckConstraint(
                "gm_approved_by IS NULL OR LOWER(gm_approved_by) <> LOWER(created_by)",
                name="ck_cda_sod_gm_not_creator",
            ),
            sa.CheckConstraint(
                "finance_approved_by IS NULL OR gm_approved_by IS NULL OR LOWER(finance_approved_by) <> LOWER(gm_approved_by)",
                name="ck_cda_sod_gm_not_finance",
            ),
            sa.ForeignKeyConstraint(
                ["customs_clearance_id"],
                [f"{_CLEARANCE_TABLE}.customs_clearance_id"],
                name="fk_cda_customs_clearance_id",
            ),
            sa.ForeignKeyConstraint(
                ["import_file_id"],
                [f"{_IMPORT_FILES_TABLE}.import_file_id"],
                name="fk_cda_import_file_id",
            ),
            sa.PrimaryKeyConstraint("adjustment_id"),
            sa.UniqueConstraint("adjustment_code", name="uq_cda_adjustment_code"),
        )
        op.create_index(op.f("ix_customs_declaration_adjustments_adjustment_id"), _ADJ_TABLE, ["adjustment_id"], unique=False)
        op.create_index(op.f("ix_customs_declaration_adjustments_adjustment_code"), _ADJ_TABLE, ["adjustment_code"], unique=True)
        op.create_index(
            op.f("ix_customs_declaration_adjustments_customs_clearance_id"),
            _ADJ_TABLE,
            ["customs_clearance_id"],
            unique=False,
        )
        op.create_index(
            op.f("ix_customs_declaration_adjustments_import_file_id"),
            _ADJ_TABLE,
            ["import_file_id"],
            unique=False,
        )
        op.create_index(op.f("ix_customs_declaration_adjustments_status"), _ADJ_TABLE, ["status"], unique=False)
        op.create_index(op.f("ix_customs_declaration_adjustments_is_active"), _ADJ_TABLE, ["is_active"], unique=False)


def downgrade() -> None:
    """Drop customs_declaration_adjustments and remove added PR-4B columns and constraints."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    # 1. Drop customs_declaration_adjustments
    if _ADJ_TABLE in existing_tables:
        existing_ixs = {ix["name"] for ix in inspector.get_indexes(_ADJ_TABLE) if ix.get("name")}
        for ix_name in (
            "ix_customs_declaration_adjustments_is_active",
            "ix_customs_declaration_adjustments_status",
            "ix_customs_declaration_adjustments_import_file_id",
            "ix_customs_declaration_adjustments_customs_clearance_id",
            "ix_customs_declaration_adjustments_adjustment_code",
            "ix_customs_declaration_adjustments_adjustment_id",
        ):
            if ix_name in existing_ixs:
                op.drop_index(op.f(ix_name), table_name=_ADJ_TABLE)
        op.drop_table(_ADJ_TABLE)
        existing_tables.discard(_ADJ_TABLE)

    # 2. customs_clearance_records
    if _CLEARANCE_TABLE in existing_tables:
        existing_cols = {c["name"] for c in inspector.get_columns(_CLEARANCE_TABLE)}
        existing_cks = {c["name"] for c in inspector.get_check_constraints(_CLEARANCE_TABLE) if c.get("name")}
        existing_fks = {fk["name"] for fk in inspector.get_foreign_keys(_CLEARANCE_TABLE) if fk.get("name")}
        cks_to_drop = _matching_ck_names(existing_cks, _EXEMP_STATUS_CK)
        fks_to_drop = _matching_fk_names(existing_fks, _CCR_EXEMP_TASK_FK)
        cols_to_drop = [
            col
            for col in (
                "exemption_resolution_task_id",
                "exemption_difference_egp",
                "exemption_not_applied_reason",
                "exemption_resolution_status",
                "declaration_locked_by",
                "declaration_locked_at",
                "is_declaration_locked",
            )
            if col in existing_cols
        ]
        if (cols_to_drop or cks_to_drop or fks_to_drop) and not _missing_fk_targets(
            inspector, existing_tables, _CLEARANCE_TABLE
        ):
            with op.batch_alter_table(_CLEARANCE_TABLE, schema=None) as batch_op:
                for ck_name in cks_to_drop:
                    batch_op.drop_constraint(op.f(ck_name), type_="check")
                for fk_name in fks_to_drop:
                    batch_op.drop_constraint(op.f(fk_name), type_="foreignkey")
                for col in cols_to_drop:
                    batch_op.drop_column(col)

    # 3. import_budget_approvals
    if _BUDGET_TABLE in existing_tables:
        existing_cols = {c["name"] for c in inspector.get_columns(_BUDGET_TABLE)}
        existing_fks = {fk["name"] for fk in inspector.get_foreign_keys(_BUDGET_TABLE) if fk.get("name")}
        existing_ixs = {ix["name"] for ix in inspector.get_indexes(_BUDGET_TABLE) if ix.get("name")}
        fks_to_drop = _matching_fk_names(existing_fks, _BUDGET_CONSULT_FK)
        ix_to_drop = [ix for ix in (_BUDGET_CONSULT_IX, op.f(_BUDGET_CONSULT_IX)) if ix in existing_ixs]
        cols_to_drop = [
            col
            for col in ("consultation_snapshot_at", "consultation_snapshot_json", "consultation_id")
            if col in existing_cols
        ]
        if (cols_to_drop or fks_to_drop or ix_to_drop) and not _missing_fk_targets(
            inspector, existing_tables, _BUDGET_TABLE
        ):
            with op.batch_alter_table(_BUDGET_TABLE, schema=None) as batch_op:
                for ix_name in dict.fromkeys(ix_to_drop):
                    batch_op.drop_index(op.f(ix_name))
                for fk_name in fks_to_drop:
                    batch_op.drop_constraint(op.f(fk_name), type_="foreignkey")
                for col in cols_to_drop:
                    batch_op.drop_column(col)

    # 4. customs_consultation_sessions
    if _CONSULT_TABLE in existing_tables:
        existing_cols = {c["name"] for c in inspector.get_columns(_CONSULT_TABLE)}
        cols_to_drop = [col for col in ("approved_by", "approved_at") if col in existing_cols]
        if cols_to_drop and not _missing_fk_targets(inspector, existing_tables, _CONSULT_TABLE):
            with op.batch_alter_table(_CONSULT_TABLE, schema=None) as batch_op:
                for col in cols_to_drop:
                    batch_op.drop_column(col)
