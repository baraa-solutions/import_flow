"""marine_insurance_egyptian_blueprint

Revision ID: cc11aa22bb33
Revises: bb11aa22cc44
Create Date: 2026-11-09 15:30:00.000000

Adds Egyptian statutory insurance columns, mixed-currency settlement fields,
and customs deemed insurance columns (0.5% statutory rate) to import_files
and cargo_insurance_certificates.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'cc11aa22bb33'
down_revision: Union[str, Sequence[str], None] = 'bb11aa22cc44'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = set(inspector.get_table_names())

    if 'import_files' in tables:
        existing_cols = {col['name'] for col in inspector.get_columns('import_files')}
        with op.batch_alter_table('import_files') as batch_op:
            if 'is_uninsured' not in existing_cols:
                batch_op.add_column(
                    sa.Column('is_uninsured', sa.Boolean(), server_default=sa.text('0'), nullable=False)
                )
            if 'deemed_insurance_rate' not in existing_cols:
                batch_op.add_column(
                    sa.Column('deemed_insurance_rate', sa.Float(), server_default=sa.text('0.005'), nullable=False)
                )
            if 'deemed_insurance_amount_egp' not in existing_cols:
                batch_op.add_column(
                    sa.Column('deemed_insurance_amount_egp', sa.Float(), server_default=sa.text('0.0'), nullable=False)
                )

    if 'cargo_insurance_certificates' in tables:
        existing_cols = {col['name'] for col in inspector.get_columns('cargo_insurance_certificates')}
        with op.batch_alter_table('cargo_insurance_certificates') as batch_op:
            if 'freight_currency' not in existing_cols:
                batch_op.add_column(sa.Column('freight_currency', sa.String(10), nullable=True))
            if 'freight_exchange_rate' not in existing_cols:
                batch_op.add_column(sa.Column('freight_exchange_rate', sa.Float(), nullable=True))
            if 'cif_value_egp' not in existing_cols:
                batch_op.add_column(
                    sa.Column('cif_value_egp', sa.Float(), server_default=sa.text('0.0'), nullable=False)
                )
            if 'insured_value_egp' not in existing_cols:
                batch_op.add_column(
                    sa.Column('insured_value_egp', sa.Float(), server_default=sa.text('0.0'), nullable=False)
                )
            if 'net_premium_egp' not in existing_cols:
                batch_op.add_column(
                    sa.Column('net_premium_egp', sa.Float(), server_default=sa.text('0.0'), nullable=False)
                )
            if 'stamp_duty_egp' not in existing_cols:
                batch_op.add_column(
                    sa.Column('stamp_duty_egp', sa.Float(), server_default=sa.text('0.0'), nullable=False)
                )
            if 'specific_tax_egp' not in existing_cols:
                batch_op.add_column(
                    sa.Column('specific_tax_egp', sa.Float(), server_default=sa.text('3.0'), nullable=False)
                )
            if 'supervisory_fees_egp' not in existing_cols:
                batch_op.add_column(
                    sa.Column('supervisory_fees_egp', sa.Float(), server_default=sa.text('0.0'), nullable=False)
                )
            if 'issuance_fee_egp' not in existing_cols:
                batch_op.add_column(
                    sa.Column('issuance_fee_egp', sa.Float(), server_default=sa.text('50.0'), nullable=False)
                )
            if 'total_premium_egp' not in existing_cols:
                batch_op.add_column(
                    sa.Column('total_premium_egp', sa.Float(), server_default=sa.text('0.0'), nullable=False)
                )
            if 'is_uninsured' not in existing_cols:
                batch_op.add_column(
                    sa.Column('is_uninsured', sa.Boolean(), server_default=sa.text('0'), nullable=False)
                )
            if 'deemed_insurance_rate' not in existing_cols:
                batch_op.add_column(
                    sa.Column('deemed_insurance_rate', sa.Float(), server_default=sa.text('0.005'), nullable=False)
                )
            if 'deemed_insurance_amount_egp' not in existing_cols:
                batch_op.add_column(
                    sa.Column('deemed_insurance_amount_egp', sa.Float(), server_default=sa.text('0.0'), nullable=False)
                )


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = set(inspector.get_table_names())

    if 'cargo_insurance_certificates' in tables:
        existing_cols = {col['name'] for col in inspector.get_columns('cargo_insurance_certificates')}
        cols_to_drop = [
            'freight_currency', 'freight_exchange_rate', 'cif_value_egp', 'insured_value_egp',
            'net_premium_egp', 'stamp_duty_egp', 'specific_tax_egp', 'supervisory_fees_egp',
            'issuance_fee_egp', 'total_premium_egp', 'is_uninsured', 'deemed_insurance_rate',
            'deemed_insurance_amount_egp'
        ]
        with op.batch_alter_table('cargo_insurance_certificates') as batch_op:
            for c in cols_to_drop:
                if c in existing_cols:
                    batch_op.drop_column(c)

    if 'import_files' in tables:
        existing_cols = {col['name'] for col in inspector.get_columns('import_files')}
        cols_to_drop = ['is_uninsured', 'deemed_insurance_rate', 'deemed_insurance_amount_egp']
        with op.batch_alter_table('import_files') as batch_op:
            for c in cols_to_drop:
                if c in existing_cols:
                    batch_op.drop_column(c)
