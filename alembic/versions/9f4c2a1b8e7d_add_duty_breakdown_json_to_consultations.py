"""Add nullable duty_breakdown_json column to customs_consultation_sessions

Revision ID: 9f4c2a1b8e7d
Revises: e9b4c2d1f0a3
Create Date: 2026-12-18 17:40:00.000000

- Stores actual engine duty/VAT/fee breakdown on consultation sessions without
  backfilling or altering legacy records (legacy rows stay NULL).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "9f4c2a1b8e7d"
down_revision: Union[str, Sequence[str], None] = "e9b4c2d1f0a3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = set(inspector.get_table_names())

    if "customs_consultation_sessions" in tables:
        cols = {c["name"] for c in inspector.get_columns("customs_consultation_sessions")}
        if "duty_breakdown_json" not in cols:
            with op.batch_alter_table("customs_consultation_sessions") as batch_op:
                batch_op.add_column(sa.Column("duty_breakdown_json", sa.JSON(), nullable=True))


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = set(inspector.get_table_names())

    if "customs_consultation_sessions" in tables:
        cols = {c["name"] for c in inspector.get_columns("customs_consultation_sessions")}
        if "duty_breakdown_json" in cols:
            with op.batch_alter_table("customs_consultation_sessions") as batch_op:
                batch_op.drop_column("duty_breakdown_json")
