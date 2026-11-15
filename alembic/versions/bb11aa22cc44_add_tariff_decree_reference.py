"""add decree_reference to customs_tariffs

Revision ID: bb11aa22cc44
Revises: aa11bb22cc33
Create Date: 2026-11-08 22:30:00.000000

Adds decree_reference column (VARCHAR(150), nullable=True) to customs_tariffs
for tracking ministerial and presidential decrees regulating customs tariff amendments.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'bb11aa22cc44'
down_revision: Union[str, Sequence[str], None] = 'aa11bb22cc33'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)

    if 'customs_tariffs' in inspector.get_table_names():
        existing_cols = {col['name'] for col in inspector.get_columns('customs_tariffs')}
        if 'decree_reference' not in existing_cols:
            op.add_column(
                'customs_tariffs',
                sa.Column('decree_reference', sa.String(150), nullable=True),
            )


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)

    if 'customs_tariffs' in inspector.get_table_names():
        existing_cols = {col['name'] for col in inspector.get_columns('customs_tariffs')}
        if 'decree_reference' in existing_cols:
            with op.batch_alter_table('customs_tariffs') as batch_op:
                batch_op.drop_column('decree_reference')
