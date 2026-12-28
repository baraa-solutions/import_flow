"""batch2 stage 1 PO payment installments and confirmed_at (PR-2A / D01)

Revision ID: d8e1f4a7b9c3
Revises: c7d0e3f6a8b2
Create Date: 2026-12-28 00:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "d8e1f4a7b9c3"
down_revision: Union[str, Sequence[str], None] = "c7d0e3f6a8b2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _create_index_if_missing(inspector, table_name: str, index_name: str, columns, **kwargs) -> None:
    existing_indexes = {idx["name"] for idx in inspector.get_indexes(table_name)}
    if index_name not in existing_indexes:
        op.create_index(index_name, table_name, columns, **kwargs)


def _drop_index_if_exists(inspector, table_name: str, index_name: str) -> None:
    existing_indexes = {idx["name"] for idx in inspector.get_indexes(table_name)}
    if index_name in existing_indexes:
        op.drop_index(index_name, table_name=table_name)


def upgrade() -> None:
    """Add purchase_orders.confirmed_at and create po_payment_installments table."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    if "purchase_orders" in existing_tables:
        po_cols = {col["name"] for col in inspector.get_columns("purchase_orders")}
        if "confirmed_at" not in po_cols:
            op.add_column("purchase_orders", sa.Column("confirmed_at", sa.DateTime(), nullable=True))
            inspector = sa.inspect(conn)

    if "po_payment_installments" not in existing_tables:
        op.create_table(
            "po_payment_installments",
            sa.Column("installment_id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("po_id", sa.Integer(), nullable=False),
            sa.Column("sequence_no", sa.Integer(), nullable=False),
            sa.Column("label", sa.String(length=150), nullable=False),
            sa.Column("percentage", sa.Numeric(precision=6, scale=2), nullable=False),
            sa.Column("amount_fx", sa.Numeric(precision=14, scale=2), nullable=False),
            sa.Column("paid_amount_fx", sa.Numeric(precision=14, scale=2), server_default=sa.text("0"), nullable=False),
            sa.Column("currency_code", sa.String(length=10), nullable=False),
            sa.Column("trigger_event", sa.String(length=30), nullable=False),
            sa.Column("due_days", sa.Integer(), server_default=sa.text("0"), nullable=False),
            sa.Column("fixed_due_date", sa.Date(), nullable=True),
            sa.Column("computed_due_date", sa.Date(), nullable=True),
            sa.Column("status", sa.String(length=20), server_default=sa.text("'PENDING'"), nullable=False),
            sa.Column("payment_request_id", sa.Integer(), nullable=True),
            sa.Column("paid_at", sa.DateTime(), nullable=True),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
            sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("created_by", sa.String(length=100), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("updated_by", sa.String(length=100), nullable=True),
            sa.CheckConstraint("sequence_no >= 1", name="ck_po_installment_sequence_no"),
            sa.CheckConstraint("percentage > 0 AND percentage <= 100", name="ck_po_installment_percentage"),
            sa.CheckConstraint("amount_fx >= 0", name="ck_po_installment_amount_fx"),
            sa.CheckConstraint("paid_amount_fx >= 0", name="ck_po_installment_paid_amount_fx"),
            sa.CheckConstraint(
                "trigger_event IN ('PO_CONFIRMED','BILL_OF_LADING','ARRIVAL','CUSTOM_DATE')",
                name="ck_po_installment_trigger_event",
            ),
            sa.CheckConstraint("due_days >= 0", name="ck_po_installment_due_days"),
            sa.CheckConstraint(
                "status IN ('PENDING','PARTIALLY_PAID','PAID','WAIVED')",
                name="ck_po_installment_status",
            ),
            sa.ForeignKeyConstraint(["po_id"], ["purchase_orders.po_id"], name="fk_po_payment_installments_po_id"),
            sa.ForeignKeyConstraint(
                ["payment_request_id"],
                ["payment_request_sessions.payment_id"],
                ondelete="SET NULL",
                name="fk_po_payment_installments_payment_request_id",
            ),
            sa.PrimaryKeyConstraint("installment_id", name="pk_po_payment_installments"),
        )
        inspector = sa.inspect(conn)

    for idx_name, cols in (
        ("ix_po_payment_installments_installment_id", ["installment_id"]),
        ("ix_po_payment_installments_po_id", ["po_id"]),
        ("ix_po_payment_installments_status", ["status"]),
        ("ix_po_payment_installments_payment_request_id", ["payment_request_id"]),
        ("ix_po_payment_installments_is_active", ["is_active"]),
    ):
        _create_index_if_missing(inspector, "po_payment_installments", idx_name, cols, unique=False)


def downgrade() -> None:
    """Revert po_payment_installments table and purchase_orders.confirmed_at."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    if "po_payment_installments" in existing_tables:
        for idx_name in (
            "ix_po_payment_installments_is_active",
            "ix_po_payment_installments_payment_request_id",
            "ix_po_payment_installments_status",
            "ix_po_payment_installments_po_id",
            "ix_po_payment_installments_installment_id",
        ):
            _drop_index_if_exists(inspector, "po_payment_installments", idx_name)
        op.drop_table("po_payment_installments")
        inspector = sa.inspect(conn)

    if "purchase_orders" in existing_tables:
        po_cols = {col["name"] for col in inspector.get_columns("purchase_orders")}
        if "confirmed_at" in po_cols:
            with op.batch_alter_table("purchase_orders") as batch_op:
                batch_op.drop_column("confirmed_at")
