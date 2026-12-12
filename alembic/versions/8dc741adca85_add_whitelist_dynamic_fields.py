"""add whitelist dynamic fields for distribution centers and registered industries

Revision ID: 8dc741adca85
Revises: f9a1b2c3d4e5
Create Date: 2026-12-12 18:00:00.000000

Adds nullable JSON-text columns for White List (Decree 770/2005) dynamic scope:
- suppliers: white_list_distribution_centers, white_list_registered_industries
- import_companies: white_list_distribution_centers, white_list_registered_industries
- company_goeic_registrations: approved_distribution_centers
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "8dc741adca85"
down_revision: Union[str, Sequence[str], None] = "f9a1b2c3d4e5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE_COLUMNS = {
    "suppliers": ("white_list_distribution_centers", "white_list_registered_industries"),
    "import_companies": ("white_list_distribution_centers", "white_list_registered_industries"),
    "company_goeic_registrations": ("approved_distribution_centers",),
}


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    for table_name, col_names in TABLE_COLUMNS.items():
        if table_name not in existing_tables:
            continue
        existing_cols = {col["name"] for col in inspector.get_columns(table_name)}
        with op.batch_alter_table(table_name) as batch_op:
            for col_name in col_names:
                if col_name not in existing_cols:
                    batch_op.add_column(sa.Column(col_name, sa.Text(), nullable=True))


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    for table_name, col_names in TABLE_COLUMNS.items():
        if table_name not in existing_tables:
            continue
        existing_cols = {col["name"] for col in inspector.get_columns(table_name)}
        with op.batch_alter_table(table_name) as batch_op:
            for col_name in col_names:
                if col_name in existing_cols:
                    batch_op.drop_column(col_name)
