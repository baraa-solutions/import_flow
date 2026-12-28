"""batch2 stage 2 supplier refund overpayment settlement (PR-2B / D02)

Revision ID: e9f2a5b8c0d4
Revises: d8e1f4a7b9c3
Create Date: 2026-12-28 02:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "e9f2a5b8c0d4"
down_revision: Union[str, Sequence[str], None] = "d8e1f4a7b9c3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_SETTLEMENT_CHECK_EXPR = "settlement_type IS NULL OR settlement_type IN ('REFUND','CREDIT_NOTE','CARRY_FORWARD')"
_TARGET_FK_COLUMNS = {
    "credit_note_invoice_id",
    "carried_to_import_file_id",
    "alert_notification_id",
    "smart_task_id",
}


_NEW_FK_TARGET_TABLES = frozenset({
    "supplier_invoices",
    "import_files",
    "system_notifications",
    "smart_tasks",
})


def _missing_fk_targets(inspector: sa.Inspector, existing_tables: set[str]) -> set[str]:
    """Return any FK target table missing from the DB (batch_alter_table reflects all FK targets)."""
    targets = set(_NEW_FK_TARGET_TABLES)
    for fk in inspector.get_foreign_keys("supplier_refunds"):
        ref_table = fk.get("referred_table")
        if ref_table:
            targets.add(ref_table)
    return targets - existing_tables


def upgrade() -> None:
    """Add D02 settlement, attachment, link, finance approval, and alert/task columns to supplier_refunds."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    if "supplier_refunds" not in existing_tables:
        return
    if _missing_fk_targets(inspector, existing_tables):
        # Partial/incomplete DB missing FK target tables; skip batch_alter_table so drift check reports missing core schema.
        return

    cols = {c["name"] for c in inspector.get_columns("supplier_refunds")}
    raw_cks = inspector.get_check_constraints("supplier_refunds")
    existing_ck_names = {c["name"] for c in raw_cks if c.get("name")}
    has_settlement_ck = (
        "ck_sr_settlement_type" in existing_ck_names
        or "ck_supplier_refunds_ck_sr_settlement_type" in existing_ck_names
        or any("settlement_type" in (c.get("sqltext") or "") for c in raw_cks)
    )
    existing_fk_cols = {
        tuple(fk.get("constrained_columns") or [])
        for fk in inspector.get_foreign_keys("supplier_refunds")
    }
    literal_naming = {"ck": "%(constraint_name)s", "fk": "%(constraint_name)s"}

    with op.batch_alter_table("supplier_refunds", naming_convention=literal_naming) as batch_op:
        if "settlement_type" not in cols:
            batch_op.add_column(sa.Column("settlement_type", sa.String(length=30), nullable=True))
        if "settlement_attachment_path" not in cols:
            batch_op.add_column(sa.Column("settlement_attachment_path", sa.String(length=500), nullable=True))
        if "settlement_attachment_uploaded_by" not in cols:
            batch_op.add_column(sa.Column("settlement_attachment_uploaded_by", sa.String(length=100), nullable=True))
        if "credit_note_invoice_id" not in cols:
            batch_op.add_column(sa.Column("credit_note_invoice_id", sa.Integer(), nullable=True))
        if "carried_to_import_file_id" not in cols:
            batch_op.add_column(sa.Column("carried_to_import_file_id", sa.Integer(), nullable=True))
        if "settlement_proposed_by" not in cols:
            batch_op.add_column(sa.Column("settlement_proposed_by", sa.String(length=100), nullable=True))
        if "settlement_proposed_at" not in cols:
            batch_op.add_column(sa.Column("settlement_proposed_at", sa.DateTime(), nullable=True))
        if "finance_approved_by" not in cols:
            batch_op.add_column(sa.Column("finance_approved_by", sa.String(length=100), nullable=True))
        if "finance_approved_at" not in cols:
            batch_op.add_column(sa.Column("finance_approved_at", sa.DateTime(), nullable=True))
        if "alert_notification_id" not in cols:
            batch_op.add_column(sa.Column("alert_notification_id", sa.Integer(), nullable=True))
        if "smart_task_id" not in cols:
            batch_op.add_column(sa.Column("smart_task_id", sa.Integer(), nullable=True))

        if not has_settlement_ck:
            batch_op.create_check_constraint("ck_sr_settlement_type", _SETTLEMENT_CHECK_EXPR)

        if ("credit_note_invoice_id",) not in existing_fk_cols:
            batch_op.create_foreign_key(
                "fk_supplier_refunds_credit_note_invoice_id",
                "supplier_invoices",
                ["credit_note_invoice_id"],
                ["invoice_id"],
                ondelete="SET NULL",
            )
        if ("carried_to_import_file_id",) not in existing_fk_cols:
            batch_op.create_foreign_key(
                "fk_supplier_refunds_carried_to_import_file_id",
                "import_files",
                ["carried_to_import_file_id"],
                ["import_file_id"],
                ondelete="SET NULL",
            )
        if ("alert_notification_id",) not in existing_fk_cols:
            batch_op.create_foreign_key(
                "fk_supplier_refunds_alert_notification_id",
                "system_notifications",
                ["alert_notification_id"],
                ["notification_id"],
                ondelete="SET NULL",
            )
        if ("smart_task_id",) not in existing_fk_cols:
            batch_op.create_foreign_key(
                "fk_supplier_refunds_smart_task_id",
                "smart_tasks",
                ["smart_task_id"],
                ["task_id"],
                ondelete="SET NULL",
            )


def downgrade() -> None:
    """Revert D02 settlement columns and constraints on supplier_refunds."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    if "supplier_refunds" not in existing_tables:
        return
    if _missing_fk_targets(inspector, existing_tables):
        return

    cols = {c["name"] for c in inspector.get_columns("supplier_refunds")}
    existing_cks = inspector.get_check_constraints("supplier_refunds")
    existing_fks = inspector.get_foreign_keys("supplier_refunds")
    literal_naming = {"ck": "%(constraint_name)s", "fk": "%(constraint_name)s"}

    with op.batch_alter_table("supplier_refunds", naming_convention=literal_naming) as batch_op:
        for ck in existing_cks:
            ck_name = ck.get("name")
            sqltext = ck.get("sqltext") or ""
            if ck_name and (
                ck_name in ("ck_sr_settlement_type", "ck_supplier_refunds_ck_sr_settlement_type")
                or "settlement_type" in sqltext
            ):
                batch_op.drop_constraint(op.f(ck_name), type_="check")

        for fk in existing_fks:
            fk_name = fk.get("name")
            if fk_name and (set(fk.get("constrained_columns") or []) & _TARGET_FK_COLUMNS):
                batch_op.drop_constraint(op.f(fk_name), type_="foreignkey")

        for col_name in (
            "smart_task_id",
            "alert_notification_id",
            "finance_approved_at",
            "finance_approved_by",
            "settlement_proposed_at",
            "settlement_proposed_by",
            "carried_to_import_file_id",
            "credit_note_invoice_id",
            "settlement_attachment_uploaded_by",
            "settlement_attachment_path",
            "settlement_type",
        ):
            if col_name in cols:
                batch_op.drop_column(col_name)
