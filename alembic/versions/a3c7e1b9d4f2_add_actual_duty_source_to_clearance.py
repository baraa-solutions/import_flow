"""Add nullable actual_duty_source column to customs_clearance_records

Revision ID: a3c7e1b9d4f2
Revises: 9f4c2a1b8e7d
Create Date: 2026-12-19 03:45:00.000000

- Tracks the backend-verified source of Form 46 / clearance duty values
  (NAFEZA_ACTUAL, ENGINE_ESTIMATE, LOCAL_ESTIMATE) without modifying the
  default of actual_duty_total or backfilling legacy rows (legacy stay NULL).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a3c7e1b9d4f2"
down_revision: Union[str, Sequence[str], None] = "9f4c2a1b8e7d"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = set(inspector.get_table_names())

    if "customs_clearance_records" in tables:
        cols = {c["name"] for c in inspector.get_columns("customs_clearance_records")}
        if "actual_duty_source" not in cols:
            with op.batch_alter_table("customs_clearance_records") as batch_op:
                batch_op.add_column(sa.Column("actual_duty_source", sa.String(length=32), nullable=True))


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = set(inspector.get_table_names())

    if "customs_clearance_records" in tables:
        cols = {c["name"] for c in inspector.get_columns("customs_clearance_records")}
        if "actual_duty_source" in cols:
            with op.batch_alter_table("customs_clearance_records") as batch_op:
                batch_op.drop_column("actual_duty_source")
