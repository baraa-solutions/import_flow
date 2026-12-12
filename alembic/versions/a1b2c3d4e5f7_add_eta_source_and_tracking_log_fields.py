"""add eta_source to shipment_bookings and previous_eta / eta_source to shipment_eta_tracking_logs

Revision ID: a1b2c3d4e5f7
Revises: f9a1b2c3d4e5
Create Date: 2026-12-12 19:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "a1b2c3d4e5f7"
down_revision: Union[str, Sequence[str], None] = "f9a1b2c3d4e5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add nullable eta_source / previous_eta columns to freight booking tables."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    if "shipment_bookings" in existing_tables:
        cols = {col["name"].lower() for col in inspector.get_columns("shipment_bookings")}
        if "eta_source" not in cols:
            op.add_column(
                "shipment_bookings",
                sa.Column("eta_source", sa.String(length=40), nullable=True),
            )

    if "shipment_eta_tracking_logs" in existing_tables:
        cols = {col["name"].lower() for col in inspector.get_columns("shipment_eta_tracking_logs")}
        if "previous_eta" not in cols:
            op.add_column(
                "shipment_eta_tracking_logs",
                sa.Column("previous_eta", sa.DateTime(), nullable=True),
            )
        if "eta_source" not in cols:
            op.add_column(
                "shipment_eta_tracking_logs",
                sa.Column("eta_source", sa.String(length=40), nullable=True),
            )


def downgrade() -> None:
    """Remove eta_source / previous_eta columns added in upgrade()."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    if "shipment_eta_tracking_logs" in existing_tables:
        cols = {col["name"].lower() for col in inspector.get_columns("shipment_eta_tracking_logs")}
        with op.batch_alter_table("shipment_eta_tracking_logs") as batch_op:
            if "eta_source" in cols:
                batch_op.drop_column("eta_source")
            if "previous_eta" in cols:
                batch_op.drop_column("previous_eta")

    if "shipment_bookings" in existing_tables:
        cols = {col["name"].lower() for col in inspector.get_columns("shipment_bookings")}
        with op.batch_alter_table("shipment_bookings") as batch_op:
            if "eta_source" in cols:
                batch_op.drop_column("eta_source")
