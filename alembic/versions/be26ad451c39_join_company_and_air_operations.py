"""Create air_operation_records and air_operation_review_sessions on top of the linear chain."""
from alembic import op
import sqlalchemy as sa

revision = "be26ad451c39"
down_revision = "d5f1a3c7e9b2"
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table("air_operation_records"):
        op.create_table(
            "air_operation_records",
            sa.Column('record_id', sa.Integer, primary_key=True, autoincrement=True),
            sa.Column('record_code', sa.String(50), nullable=False),
            sa.Column('import_file_id', sa.Integer, sa.ForeignKey('import_files.import_file_id', ondelete='CASCADE'), nullable=False),
            sa.Column('booking_id', sa.Integer, sa.ForeignKey('shipment_bookings.booking_id', ondelete='SET NULL'), nullable=True),
            sa.Column('master_awb', sa.String(100), nullable=True),
            sa.Column('house_awb', sa.String(100), nullable=True),
            sa.Column('airline_name', sa.String(200), nullable=True),
            sa.Column('airline_code', sa.String(20), nullable=True),
            sa.Column('flight_number', sa.String(50), nullable=True),
            sa.Column('origin_airport', sa.String(100), nullable=True),
            sa.Column('destination_airport', sa.String(100), nullable=True),
            sa.Column('departure_date', sa.Date, nullable=True),
            sa.Column('arrival_date', sa.Date, nullable=True),
            sa.Column('actual_weight_kg', sa.Float, nullable=True),
            sa.Column('chargeable_weight_kg', sa.Float, nullable=True),
            sa.Column('rate_per_kg', sa.Float, nullable=True),
            sa.Column('freight_total_amount', sa.Float, nullable=True),
            sa.Column('currency', sa.String(10), nullable=True),
            sa.Column('airport_terminal_name', sa.String(200), nullable=True),
            sa.Column('storage_start_date', sa.Date, nullable=True),
            sa.Column('free_storage_days', sa.Integer, nullable=True),
            sa.Column('daily_storage_rate', sa.Float, nullable=True),
            sa.Column('handling_fee', sa.Float, nullable=True),
            sa.Column('xray_fee', sa.Float, nullable=True),
            sa.Column('air_release_number', sa.String(100), nullable=True),
            sa.Column('air_release_fee', sa.Float, nullable=True),
            sa.Column('status', sa.String(50), nullable=False),
            sa.Column('notes', sa.Text, nullable=True),
            sa.Column('is_active', sa.Boolean, nullable=False),
            sa.Column('created_at', sa.DateTime, nullable=False),
            sa.Column('updated_at', sa.DateTime, nullable=False),
            sa.Column('created_by', sa.String(100), nullable=False),
            sa.Column('updated_by', sa.String(100), nullable=False),
        )
        op.create_index("ix_air_operation_records_record_id", "air_operation_records", ["record_id"], unique=False)
        op.create_index("ix_air_operation_records_record_code", "air_operation_records", ["record_code"], unique=True)
        op.create_index("ix_air_operation_records_import_file_id", "air_operation_records", ["import_file_id"], unique=False)
        op.create_index("ix_air_operation_records_booking_id", "air_operation_records", ["booking_id"], unique=False)
        op.create_index("ix_air_operation_records_master_awb", "air_operation_records", ["master_awb"], unique=False)
        op.create_index("ix_air_operation_records_house_awb", "air_operation_records", ["house_awb"], unique=False)
        op.create_index("ix_air_operation_records_status", "air_operation_records", ["status"], unique=False)
        op.create_index("ix_air_operation_records_is_active", "air_operation_records", ["is_active"], unique=False)
    if not inspector.has_table("air_operation_review_sessions"):
        op.create_table(
            "air_operation_review_sessions",
            sa.Column('session_id', sa.Integer, primary_key=True, autoincrement=True),
            sa.Column('session_code', sa.String(50), nullable=False),
            sa.Column('import_file_id', sa.Integer, sa.ForeignKey('import_files.import_file_id', ondelete='CASCADE'), nullable=False),
            sa.Column('air_record_id', sa.Integer, sa.ForeignKey('air_operation_records.record_id', ondelete='SET NULL'), nullable=True),
            sa.Column('draft_awb_number', sa.String(100), nullable=True),
            sa.Column('awb_type', sa.String(20), nullable=False),
            sa.Column('shipper_name', sa.String(255), nullable=True),
            sa.Column('consignee_name', sa.String(255), nullable=True),
            sa.Column('notify_party', sa.String(255), nullable=True),
            sa.Column('goods_description', sa.Text, nullable=True),
            sa.Column('gross_weight_kg', sa.Float, nullable=True),
            sa.Column('chargeable_weight_kg', sa.Float, nullable=True),
            sa.Column('flight_info', sa.String(255), nullable=True),
            sa.Column('comparison_matrix', sa.JSON, nullable=True),
            sa.Column('broker_approval_status', sa.String(50), nullable=False),
            sa.Column('broker_approved_at', sa.DateTime, nullable=True),
            sa.Column('broker_approved_by', sa.String(100), nullable=True),
            sa.Column('importer_approval_status', sa.String(50), nullable=False),
            sa.Column('importer_approved_at', sa.DateTime, nullable=True),
            sa.Column('importer_approved_by', sa.String(100), nullable=True),
            sa.Column('is_blocked_for_clearance', sa.Boolean, server_default=sa.text('1'), nullable=False),
            sa.Column('discrepancies', sa.JSON, nullable=True),
            sa.Column('status', sa.String(50), nullable=False),
            sa.Column('notes', sa.Text, nullable=True),
            sa.Column('is_active', sa.Boolean, nullable=False),
            sa.Column('created_at', sa.DateTime, nullable=False),
            sa.Column('updated_at', sa.DateTime, nullable=False),
        )
        op.create_index("ix_air_operation_review_sessions_session_id", "air_operation_review_sessions", ["session_id"], unique=False)
        op.create_index("ix_air_operation_review_sessions_session_code", "air_operation_review_sessions", ["session_code"], unique=True)
        op.create_index("ix_air_operation_review_sessions_import_file_id", "air_operation_review_sessions", ["import_file_id"], unique=False)
        op.create_index("ix_air_operation_review_sessions_air_record_id", "air_operation_review_sessions", ["air_record_id"], unique=False)
        op.create_index("ix_air_operation_review_sessions_draft_awb_number", "air_operation_review_sessions", ["draft_awb_number"], unique=False)
        op.create_index("ix_air_operation_review_sessions_status", "air_operation_review_sessions", ["status"], unique=False)
        op.create_index("ix_air_operation_review_sessions_is_active", "air_operation_review_sessions", ["is_active"], unique=False)


def downgrade():
    inspector = sa.inspect(op.get_bind())
    if inspector.has_table("air_operation_review_sessions"):
        op.drop_table("air_operation_review_sessions")
    if inspector.has_table("air_operation_records"):
        op.drop_table("air_operation_records")
