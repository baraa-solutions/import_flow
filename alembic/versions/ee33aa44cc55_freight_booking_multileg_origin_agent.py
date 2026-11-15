"""freight_booking_multileg_origin_agent

Revision ID: ee33aa44cc55
Revises: dd22aa33cc44
Create Date: 2026-11-09 17:30:00.000000

Adds Multi-Leg Transshipment Routing, Origin Agent Suite,
and Precision Cut-off Suite with Terminals to shipment_bookings.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'ee33aa44cc55'
down_revision: Union[str, Sequence[str], None] = 'dd22aa33cc44'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = set(inspector.get_table_names())

    if 'shipment_bookings' in tables:
        existing_cols = {col['name'] for col in inspector.get_columns('shipment_bookings')}
        with op.batch_alter_table('shipment_bookings') as batch_op:
            if 'is_direct_route' not in existing_cols:
                batch_op.add_column(sa.Column('is_direct_route', sa.Boolean(), nullable=False, server_default=sa.text('1')))
            if 'routing_legs_data' not in existing_cols:
                batch_op.add_column(sa.Column('routing_legs_data', sa.JSON(), nullable=True))
            if 'total_transit_days' not in existing_cols:
                batch_op.add_column(sa.Column('total_transit_days', sa.Integer(), nullable=True, server_default=sa.text('0')))
            if 'origin_agent_name' not in existing_cols:
                batch_op.add_column(sa.Column('origin_agent_name', sa.String(150), nullable=True))
            if 'origin_agent_contact_person' not in existing_cols:
                batch_op.add_column(sa.Column('origin_agent_contact_person', sa.String(150), nullable=True))
            if 'origin_agent_email' not in existing_cols:
                batch_op.add_column(sa.Column('origin_agent_email', sa.String(150), nullable=True))
            if 'origin_agent_phone' not in existing_cols:
                batch_op.add_column(sa.Column('origin_agent_phone', sa.String(50), nullable=True))
            if 'empty_pickup_depot' not in existing_cols:
                batch_op.add_column(sa.Column('empty_pickup_depot', sa.String(255), nullable=True))
            if 'vgm_cutoff_date' not in existing_cols:
                batch_op.add_column(sa.Column('vgm_cutoff_date', sa.DateTime(), nullable=True))
            if 'doc_cutoff_date' not in existing_cols:
                batch_op.add_column(sa.Column('doc_cutoff_date', sa.DateTime(), nullable=True))
            if 'fcl_cutoff_date' not in existing_cols:
                batch_op.add_column(sa.Column('fcl_cutoff_date', sa.DateTime(), nullable=True))
            if 'dg_cutoff_date' not in existing_cols:
                batch_op.add_column(sa.Column('dg_cutoff_date', sa.DateTime(), nullable=True))
            if 'earliest_gate_in_date' not in existing_cols:
                batch_op.add_column(sa.Column('earliest_gate_in_date', sa.DateTime(), nullable=True))
            if 'pol_terminal_name' not in existing_cols:
                batch_op.add_column(sa.Column('pol_terminal_name', sa.String(150), nullable=True))
            if 'pod_terminal_name' not in existing_cols:
                batch_op.add_column(sa.Column('pod_terminal_name', sa.String(150), nullable=True))


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = set(inspector.get_table_names())

    if 'shipment_bookings' in tables:
        existing_cols = {col['name'] for col in inspector.get_columns('shipment_bookings')}
        cols_to_drop = [
            'pod_terminal_name',
            'pol_terminal_name',
            'earliest_gate_in_date',
            'dg_cutoff_date',
            'fcl_cutoff_date',
            'doc_cutoff_date',
            'vgm_cutoff_date',
            'empty_pickup_depot',
            'origin_agent_phone',
            'origin_agent_email',
            'origin_agent_contact_person',
            'origin_agent_name',
            'total_transit_days',
            'routing_legs_data',
            'is_direct_route',
        ]
        with op.batch_alter_table('shipment_bookings') as batch_op:
            for c in cols_to_drop:
                if c in existing_cols:
                    batch_op.drop_column(c)
