"""add pending items and override tracking fields to file_closure_records

Revision ID: aa33cc55ee77
Revises: ff22bb33dd44
Create Date: 2026-11-12 16:16:00.000000

Adds Level-2 closure gate tracking fields:
- file_closure_records: pending_items, override_reason, overridden_by, expected_resolution_date, closure_level
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'aa33cc55ee77'
down_revision: Union[str, Sequence[str], None] = 'ff22bb33dd44'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = set(inspector.get_table_names())

    if 'file_closure_records' in tables:
        existing_cols = {col['name'] for col in inspector.get_columns('file_closure_records')}
        with op.batch_alter_table('file_closure_records') as batch_op:
            if 'pending_items' not in existing_cols:
                batch_op.add_column(sa.Column('pending_items', sa.JSON(), nullable=True))
            if 'override_reason' not in existing_cols:
                batch_op.add_column(sa.Column('override_reason', sa.Text(), nullable=True))
            if 'overridden_by' not in existing_cols:
                batch_op.add_column(sa.Column('overridden_by', sa.String(length=100), nullable=True))
            if 'expected_resolution_date' not in existing_cols:
                batch_op.add_column(sa.Column('expected_resolution_date', sa.Date(), nullable=True))
            if 'closure_level' not in existing_cols:
                batch_op.add_column(sa.Column('closure_level', sa.String(length=30), nullable=True, server_default='FULL'))


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = set(inspector.get_table_names())

    if 'file_closure_records' in tables:
        existing_cols = {col['name'] for col in inspector.get_columns('file_closure_records')}
        with op.batch_alter_table('file_closure_records') as batch_op:
            for col_name in [
                'closure_level',
                'expected_resolution_date',
                'overridden_by',
                'override_reason',
                'pending_items',
            ]:
                if col_name in existing_cols:
                    batch_op.drop_column(col_name)
