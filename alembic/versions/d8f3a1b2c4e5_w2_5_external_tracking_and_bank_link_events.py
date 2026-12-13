"""W2.5 external tracking status and Nafeza bank link event fields

Revision ID: d8f3a1b2c4e5
Revises: c7e2f8a1b3d9
Create Date: 2026-12-13 12:30:00.000000

- G-19: Record Nafeza bank link confirmation source, external reference, and customs procedures unlock status.
- G-24: Track external carrier sync mode/status/error/timestamp on vessel tracking sessions.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "d8f3a1b2c4e5"
down_revision: Union[str, Sequence[str], None] = "c7e2f8a1b3d9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = set(inspector.get_table_names())

    if "customs_clearance_records" in tables:
        cols = {c["name"] for c in inspector.get_columns("customs_clearance_records")}
        idxs = {i["name"] for i in inspector.get_indexes("customs_clearance_records")}
        with op.batch_alter_table("customs_clearance_records") as batch_op:
            if "bank_link_message_source" not in cols:
                batch_op.add_column(sa.Column("bank_link_message_source", sa.String(length=100), nullable=True))
            if "bank_link_external_ref" not in cols:
                batch_op.add_column(sa.Column("bank_link_external_ref", sa.String(length=150), nullable=True))
            if "customs_procedures_unlocked" not in cols:
                batch_op.add_column(
                    sa.Column(
                        "customs_procedures_unlocked",
                        sa.Boolean(),
                        nullable=False,
                        server_default=sa.text("0"),
                    )
                )
            if "customs_procedures_unlocked_at" not in cols:
                batch_op.add_column(sa.Column("customs_procedures_unlocked_at", sa.DateTime(), nullable=True))
        if "ix_customs_clearance_records_bank_link_external_ref" not in idxs:
            op.create_index(
                "ix_customs_clearance_records_bank_link_external_ref",
                "customs_clearance_records",
                ["bank_link_external_ref"],
            )

    if "shipment_vessel_trackings" in tables:
        cols = {c["name"] for c in inspector.get_columns("shipment_vessel_trackings")}
        with op.batch_alter_table("shipment_vessel_trackings") as batch_op:
            if "last_sync_source" not in cols:
                batch_op.add_column(sa.Column("last_sync_source", sa.String(length=30), nullable=True))
            if "last_sync_status" not in cols:
                batch_op.add_column(sa.Column("last_sync_status", sa.String(length=40), nullable=True))
            if "last_sync_error" not in cols:
                batch_op.add_column(sa.Column("last_sync_error", sa.String(length=300), nullable=True))
            if "last_sync_at" not in cols:
                batch_op.add_column(sa.Column("last_sync_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = set(inspector.get_table_names())

    if "shipment_vessel_trackings" in tables:
        cols = {c["name"] for c in inspector.get_columns("shipment_vessel_trackings")}
        with op.batch_alter_table("shipment_vessel_trackings") as batch_op:
            for col_name in ("last_sync_at", "last_sync_error", "last_sync_status", "last_sync_source"):
                if col_name in cols:
                    batch_op.drop_column(col_name)

    if "customs_clearance_records" in tables:
        idxs = {i["name"] for i in inspector.get_indexes("customs_clearance_records")}
        if "ix_customs_clearance_records_bank_link_external_ref" in idxs:
            op.drop_index("ix_customs_clearance_records_bank_link_external_ref", table_name="customs_clearance_records")
        cols = {c["name"] for c in inspector.get_columns("customs_clearance_records")}
        with op.batch_alter_table("customs_clearance_records") as batch_op:
            for col_name in (
                "customs_procedures_unlocked_at",
                "customs_procedures_unlocked",
                "bank_link_external_ref",
                "bank_link_message_source",
            ):
                if col_name in cols:
                    batch_op.drop_column(col_name)
