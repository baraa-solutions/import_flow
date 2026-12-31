"""add financial_settlement_fx_snapshot to import_files

Revision ID: b1d2e3f4a5c6
Revises: a9c1e3f5b7d9
Create Date: 2026-12-31

Stores exact Decimal FX rate lookups locked at CLO-01 invoice settlement
confirmation so CLO-02 actual landed cost approval rejects stale or missing
rates against live database values (FX-APPROVAL-GUARD).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b1d2e3f4a5c6"
down_revision: Union[str, Sequence[str], None] = "a9c1e3f5b7d9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    if "import_files" not in set(inspector.get_table_names()):
        return
    existing_cols = {col["name"] for col in inspector.get_columns("import_files")}
    if "financial_settlement_fx_snapshot" not in existing_cols:
        # Direct ADD/DROP avoids SQLite batch rebuilds that promote inline CHECKs to table-level CHECKs.
        op.add_column("import_files", sa.Column("financial_settlement_fx_snapshot", sa.JSON(), nullable=True))


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    if "import_files" not in set(inspector.get_table_names()):
        return
    existing_cols = {col["name"] for col in inspector.get_columns("import_files")}
    if "financial_settlement_fx_snapshot" in existing_cols:
        op.drop_column("import_files", "financial_settlement_fx_snapshot")
