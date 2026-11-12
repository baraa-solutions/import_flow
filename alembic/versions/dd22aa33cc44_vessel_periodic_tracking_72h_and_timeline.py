"""vessel_periodic_tracking_72h_and_timeline

Revision ID: dd22aa33cc44
Revises: cc11aa22bb33
Create Date: 2026-11-09 16:45:00.000000

Adds Pragmatic 72-Hour periodic review SLA columns, carrier deep links,
container track & trace timeline, and estimated site arrival to shipment_vessel_trackings.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'dd22aa33cc44'
down_revision: Union[str, Sequence[str], None] = 'cc11aa22bb33'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = set(inspector.get_table_names())

    if 'shipment_vessel_trackings' in tables:
        existing_cols = {col['name'] for col in inspector.get_columns('shipment_vessel_trackings')}
        with op.batch_alter_table('shipment_vessel_trackings') as batch_op:
            if 'last_follow_up_at' not in existing_cols:
                batch_op.add_column(sa.Column('last_follow_up_at', sa.DateTime(), nullable=True))
            if 'next_follow_up_due' not in existing_cols:
                batch_op.add_column(sa.Column('next_follow_up_due', sa.DateTime(), nullable=True))
            if 'current_location_status' not in existing_cols:
                batch_op.add_column(sa.Column('current_location_status', sa.String(120), nullable=True))
            if 'equipment_handling_facility' not in existing_cols:
                batch_op.add_column(sa.Column('equipment_handling_facility', sa.String(150), nullable=True))
            if 'estimated_site_arrival' not in existing_cols:
                batch_op.add_column(sa.Column('estimated_site_arrival', sa.DateTime(), nullable=True))
            if 'timeline_events' not in existing_cols:
                batch_op.add_column(sa.Column('timeline_events', sa.JSON(), nullable=True))
            if 'latest_move' not in existing_cols:
                batch_op.add_column(sa.Column('latest_move', sa.String(120), nullable=True))
            if 'iso_type' not in existing_cols:
                batch_op.add_column(sa.Column('iso_type', sa.String(50), nullable=True))
            if 'carrier_deep_link' not in existing_cols:
                batch_op.add_column(sa.Column('carrier_deep_link', sa.String(500), nullable=True))


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = set(inspector.get_table_names())

    if 'shipment_vessel_trackings' in tables:
        existing_cols = {col['name'] for col in inspector.get_columns('shipment_vessel_trackings')}
        cols_to_drop = [
            'carrier_deep_link',
            'iso_type',
            'latest_move',
            'timeline_events',
            'estimated_site_arrival',
            'equipment_handling_facility',
            'current_location_status',
            'next_follow_up_due',
            'last_follow_up_at',
        ]
        with op.batch_alter_table('shipment_vessel_trackings') as batch_op:
            for c in cols_to_drop:
                if c in existing_cols:
                    batch_op.drop_column(c)
