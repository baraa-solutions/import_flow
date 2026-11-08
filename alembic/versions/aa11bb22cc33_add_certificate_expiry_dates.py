"""add certificate expiry dates to import_companies and suppliers

Revision ID: aa11bb22cc33
Revises: ff11aa22bb33
Create Date: 2026-11-08 20:00:00.000000

Adds certificate expiry date tracking (DATE, nullable):
- nafeza_token_expiry
- wipo_expiry
- euipo_expiry
- global_brand_expiry
- iso_9001_expiry
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'aa11bb22cc33'
down_revision: Union[str, Sequence[str], None] = 'ff11aa22bb33'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

CERT_DATE_COLUMNS = [
    'nafeza_token_expiry',
    'wipo_expiry',
    'euipo_expiry',
    'global_brand_expiry',
    'iso_9001_expiry',
]


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)

    # 1. import_companies
    if 'import_companies' in inspector.get_table_names():
        existing_cols = {col['name'] for col in inspector.get_columns('import_companies')}
        for col_name in CERT_DATE_COLUMNS:
            if col_name not in existing_cols:
                op.add_column(
                    'import_companies',
                    sa.Column(col_name, sa.Date(), nullable=True),
                )

    # 2. suppliers
    if 'suppliers' in inspector.get_table_names():
        existing_cols = {col['name'] for col in inspector.get_columns('suppliers')}
        for col_name in CERT_DATE_COLUMNS:
            if col_name not in existing_cols:
                op.add_column(
                    'suppliers',
                    sa.Column(col_name, sa.Date(), nullable=True),
                )


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)

    if 'import_companies' in inspector.get_table_names():
        existing_cols = {col['name'] for col in inspector.get_columns('import_companies')}
        with op.batch_alter_table('import_companies') as batch_op:
            for col_name in CERT_DATE_COLUMNS:
                if col_name in existing_cols:
                    batch_op.drop_column(col_name)

    if 'suppliers' in inspector.get_table_names():
        existing_cols = {col['name'] for col in inspector.get_columns('suppliers')}
        with op.batch_alter_table('suppliers') as batch_op:
            for col_name in CERT_DATE_COLUMNS:
                if col_name in existing_cols:
                    batch_op.drop_column(col_name)
