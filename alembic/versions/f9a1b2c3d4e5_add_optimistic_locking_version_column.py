"""add optimistic locking version column to core tables

Revision ID: f9a1b2c3d4e5
Revises: f9c1d2e3a4b5
Create Date: 2026-12-03 12:10:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "f9a1b2c3d4e5"
down_revision: Union[str, Sequence[str], None] = "f9c1d2e3a4b5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLES = (
    "import_files",
    "financial_settlement_records",
    "logistics_service_invoices",
    "currencies",
    "exchange_rates",
)


def upgrade() -> None:
    """Add version column (Integer NOT NULL server_default 1) to core tables for optimistic locking."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    for table_name in TABLES:
        if table_name in existing_tables:
            columns = {col["name"].lower() for col in inspector.get_columns(table_name)}
            if "version" not in columns:
                op.add_column(
                    table_name,
                    sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("1")),
                )


def downgrade() -> None:
    """Drop version column from core tables using direct SQL (requires SQLite >= 3.35)."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    for table_name in TABLES:
        if table_name in existing_tables:
            columns = {col["name"].lower() for col in inspector.get_columns(table_name)}
            if "version" in columns:
                op.execute(f"ALTER TABLE {table_name} DROP COLUMN version")
