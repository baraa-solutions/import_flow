"""create supplier_refunds table and add SWIFT exception columns to PO reconciliation sessions

Revision ID: w11a2b3c4d5e6
Revises: f9a1b2c3d4e5
Create Date: 2026-12-12 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "w11a2b3c4d5e6"
down_revision: Union[str, Sequence[str], None] = "f9a1b2c3d4e5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    if "supplier_refunds" not in existing_tables:
        op.create_table(
            "supplier_refunds",
            sa.Column("refund_id", sa.Integer(), primary_key=True, autoincrement=True, nullable=False),
            sa.Column("refund_code", sa.String(length=50), nullable=False),
            sa.Column("import_file_id", sa.Integer(), sa.ForeignKey("import_files.import_file_id"), nullable=False),
            sa.Column("po_id", sa.Integer(), sa.ForeignKey("purchase_orders.po_id"), nullable=True),
            sa.Column("supplier_id", sa.Integer(), sa.ForeignKey("suppliers.supplier_id"), nullable=True),
            sa.Column("supplier_name", sa.String(length=200), nullable=True),
            sa.Column("payment_id", sa.Integer(), sa.ForeignKey("payment_request_sessions.payment_id"), nullable=True),
            sa.Column("swift_reference_no", sa.String(length=100), nullable=False),
            sa.Column("bank_id", sa.Integer(), sa.ForeignKey("external_service_providers.provider_id"), nullable=True),
            sa.Column("bank_name", sa.String(length=200), nullable=True),
            sa.Column("amount", sa.Float(), nullable=False),
            sa.Column("currency", sa.String(length=10), nullable=False),
            sa.Column("due_date", sa.Date(), nullable=False),
            sa.Column("status", sa.String(length=30), nullable=False, server_default=sa.text("'DUE'")),
            sa.Column("requested_date", sa.Date(), nullable=True),
            sa.Column("requested_by", sa.String(length=100), nullable=True),
            sa.Column("received_amount", sa.Float(), nullable=True),
            sa.Column("received_date", sa.Date(), nullable=True),
            sa.Column("closed_date", sa.Date(), nullable=True),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("1")),
            sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("1")),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column("created_by", sa.String(length=100), nullable=True),
            sa.Column("updated_by", sa.String(length=100), nullable=True),
        )
        op.create_index("ix_supplier_refunds_refund_id", "supplier_refunds", ["refund_id"])
        op.create_index("ix_supplier_refunds_refund_code", "supplier_refunds", ["refund_code"], unique=True)
        op.create_index("ix_supplier_refunds_import_file_id", "supplier_refunds", ["import_file_id"])
        op.create_index("ix_supplier_refunds_po_id", "supplier_refunds", ["po_id"])
        op.create_index("ix_supplier_refunds_supplier_id", "supplier_refunds", ["supplier_id"])
        op.create_index("ix_supplier_refunds_payment_id", "supplier_refunds", ["payment_id"])
        op.create_index("ix_supplier_refunds_swift_reference_no", "supplier_refunds", ["swift_reference_no"])
        op.create_index("ix_supplier_refunds_bank_id", "supplier_refunds", ["bank_id"])
        op.create_index("ix_supplier_refunds_status", "supplier_refunds", ["status"])
        op.create_index("ix_supplier_refunds_is_active", "supplier_refunds", ["is_active"])

    if "po_packing_reconciliation_sessions" in existing_tables:
        existing_cols = {c["name"] for c in inspector.get_columns("po_packing_reconciliation_sessions")}
        new_cols = [
            sa.Column("swift_exception_approver", sa.String(length=100), nullable=True),
            sa.Column("swift_exception_reason", sa.Text(), nullable=True),
            sa.Column("swift_exception_date", sa.Date(), nullable=True),
            sa.Column("swift_total_at_approval", sa.Float(), nullable=True),
            sa.Column("swift_difference_amount", sa.Float(), nullable=True),
            sa.Column("swift_difference_pct", sa.Float(), nullable=True),
        ]
        for col in new_cols:
            if col.name not in existing_cols:
                op.add_column("po_packing_reconciliation_sessions", col)


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    if "po_packing_reconciliation_sessions" in existing_tables:
        existing_cols = {c["name"] for c in inspector.get_columns("po_packing_reconciliation_sessions")}
        for name in (
            "swift_difference_pct", "swift_difference_amount", "swift_total_at_approval",
            "swift_exception_date", "swift_exception_reason", "swift_exception_approver",
        ):
            if name in existing_cols:
                op.execute(f"ALTER TABLE po_packing_reconciliation_sessions DROP COLUMN {name}")

    if "supplier_refunds" in existing_tables:
        op.drop_table("supplier_refunds")
