"""add compliance and registration expiry dates to suppliers and import_companies

Revision ID: ff22bb33dd44
Revises: ee33aa44cc55
Create Date: 2026-11-10 21:30:00.000000

Adds expiry dates and compliance tracking:
- suppliers: iso_expiry, decree_43_expiry, white_list_expiry
- import_companies: has_iso, iso_expiry, registered_decree_43, decree_43_expiry, white_list_registered, white_list_expiry
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'ff22bb33dd44'
down_revision: Union[str, Sequence[str], None] = 'ee33aa44cc55'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = set(inspector.get_table_names())

    # 1. suppliers
    if 'suppliers' in tables:
        existing_cols = {col['name'] for col in inspector.get_columns('suppliers')}
        with op.batch_alter_table('suppliers') as batch_op:
            if 'iso_expiry' not in existing_cols:
                batch_op.add_column(sa.Column('iso_expiry', sa.Date(), nullable=True))
            if 'decree_43_expiry' not in existing_cols:
                batch_op.add_column(sa.Column('decree_43_expiry', sa.Date(), nullable=True))
            if 'white_list_expiry' not in existing_cols:
                batch_op.add_column(sa.Column('white_list_expiry', sa.Date(), nullable=True))

    # 2. import_companies
    if 'import_companies' in tables:
        existing_cols = {col['name'] for col in inspector.get_columns('import_companies')}
        with op.batch_alter_table('import_companies') as batch_op:
            if 'has_iso' not in existing_cols:
                batch_op.add_column(sa.Column('has_iso', sa.Boolean(), nullable=False, server_default='0'))
            if 'iso_expiry' not in existing_cols:
                batch_op.add_column(sa.Column('iso_expiry', sa.Date(), nullable=True))
            if 'registered_decree_43' not in existing_cols:
                batch_op.add_column(sa.Column('registered_decree_43', sa.Boolean(), nullable=False, server_default='0'))
            if 'decree_43_expiry' not in existing_cols:
                batch_op.add_column(sa.Column('decree_43_expiry', sa.Date(), nullable=True))
            if 'white_list_registered' not in existing_cols:
                batch_op.add_column(sa.Column('white_list_registered', sa.Boolean(), nullable=False, server_default='0'))
            if 'white_list_expiry' not in existing_cols:
                batch_op.add_column(sa.Column('white_list_expiry', sa.Date(), nullable=True))


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = set(inspector.get_table_names())

    if 'suppliers' in tables:
        existing_cols = {col['name'] for col in inspector.get_columns('suppliers')}
        with op.batch_alter_table('suppliers') as batch_op:
            for col_name in ['iso_expiry', 'decree_43_expiry', 'white_list_expiry']:
                if col_name in existing_cols:
                    batch_op.drop_column(col_name)

    if 'import_companies' in tables:
        existing_cols = {col['name'] for col in inspector.get_columns('import_companies')}
        with op.batch_alter_table('import_companies') as batch_op:
            for col_name in ['white_list_expiry', 'white_list_registered', 'decree_43_expiry', 'registered_decree_43', 'iso_expiry', 'has_iso']:
                if col_name in existing_cols:
                    batch_op.drop_column(col_name)
