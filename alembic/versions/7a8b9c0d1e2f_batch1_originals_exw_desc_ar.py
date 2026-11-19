"""batch1_originals_exw_desc_ar

Revision ID: 7a8b9c0d1e2f
Revises: b4e8a1d7c2f0
Create Date: 2026-11-19 10:15:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '7a8b9c0d1e2f'
down_revision: Union[str, Sequence[str], None] = 'b4e8a1d7c2f0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema for Batch 1: Originals tracking & optional PO line description_ar."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = set(inspector.get_table_names())

    # 1. WP-1A: draft_bl_review_sessions.originals_issued
    if "draft_bl_review_sessions" in tables:
        bl_cols = {c["name"].lower() for c in inspector.get_columns("draft_bl_review_sessions")}
        if "originals_issued" not in bl_cols:
            with op.batch_alter_table("draft_bl_review_sessions") as batch_op:
                batch_op.add_column(sa.Column("originals_issued", sa.Integer(), nullable=True))

    # 2. WP-1C: po_line_items.description_ar altered to nullable=True
    if "po_line_items" in tables:
        with op.batch_alter_table("po_line_items") as batch_op:
            batch_op.alter_column(
                "description_ar",
                existing_type=sa.String(length=250),
                nullable=True,
            )


def downgrade() -> None:
    """Downgrade schema for Batch 1."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = set(inspector.get_table_names())

    if "po_line_items" in tables:
        with op.batch_alter_table("po_line_items") as batch_op:
            batch_op.alter_column(
                "description_ar",
                existing_type=sa.String(length=250),
                nullable=False,
            )

    if "draft_bl_review_sessions" in tables:
        bl_cols = {c["name"].lower() for c in inspector.get_columns("draft_bl_review_sessions")}
        if "originals_issued" in bl_cols:
            with op.batch_alter_table("draft_bl_review_sessions") as batch_op:
                batch_op.drop_column("originals_issued")
