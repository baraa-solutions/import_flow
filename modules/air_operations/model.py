"""
SQLAlchemy Models for Air Freight Operations & Draft AWB Review (الشحن الجوي ومراجعة مسودة بوليصة الشحن)
Part of Axis 1 Modalities Architectural Standards.
"""

from datetime import datetime, date, timezone
from decimal import Decimal
from sqlalchemy import (
    Column,
    Integer,
    String,
    Float,
    Numeric,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    JSON,
    Text,
    Index,
    text,
)
from sqlalchemy.orm import relationship

from database.database import Base


class AirOperationRecord(Base):
    """
    Dedicated Air Freight shipment tracking entity.
    Stores complete flight, weight, handling, airport terminal, and customs release tracking details.
    """
    __tablename__ = "air_operation_records"

    record_id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    record_code = Column(String(50), unique=True, index=True, nullable=False)

    import_file_id = Column(
        Integer,
        ForeignKey("import_files.import_file_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    booking_id = Column(
        Integer,
        ForeignKey("shipment_bookings.booking_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    master_awb = Column(String(100), nullable=True, index=True)
    house_awb = Column(String(100), nullable=True, index=True)
    airline_name = Column(String(200), nullable=True)
    airline_code = Column(String(20), nullable=True)
    flight_number = Column(String(50), nullable=True)

    origin_airport = Column(String(100), nullable=True)
    destination_airport = Column(String(100), nullable=True)
    departure_date = Column(Date, nullable=True)
    arrival_date = Column(Date, nullable=True)

    actual_weight_kg = Column(Float, nullable=True, default=0.0)
    chargeable_weight_kg = Column(Float, nullable=True, default=0.0)
    rate_per_kg = Column(Numeric(20, 8), nullable=True, default=Decimal("0"))
    freight_total_amount = Column(Numeric(20, 6), nullable=True, default=Decimal("0"))
    currency = Column(String(10), nullable=True, default="USD")

    airport_terminal_name = Column(String(200), nullable=True)
    storage_start_date = Column(Date, nullable=True)
    free_storage_days = Column(Integer, nullable=True, default=0)
    daily_storage_rate = Column(Numeric(20, 8), nullable=True, default=Decimal("0"))
    handling_fee = Column(Numeric(20, 6), nullable=True, default=Decimal("0"))
    xray_fee = Column(Numeric(20, 6), nullable=True, default=Decimal("0"))

    air_release_number = Column(String(100), nullable=True)
    air_release_fee = Column(Numeric(20, 6), nullable=True, default=Decimal("0"))

    status = Column(String(50), nullable=False, default="DRAFT", index=True)  # DRAFT, BOOKED, IN_TRANSIT, ARRIVED, RELEASED, DELIVERED
    notes = Column(Text, nullable=True)

    is_active = Column(Boolean, default=True, nullable=False, index=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    created_by = Column(String(100), default="System", nullable=False)
    updated_by = Column(String(100), default="System", nullable=False)

    # Relationships
    import_file = relationship("ImportFile", foreign_keys=[import_file_id])
    booking = relationship("ShipmentBooking", foreign_keys=[booking_id])
    draft_review_sessions = relationship(
        "AirOperationReviewSession",
        back_populates="air_record",
        cascade="all, delete-orphan",
    )


class AirOperationReviewSession(Base):
    """
    Draft Air Waybill (AWB) Pre-Arrival Review & Dual-Approval Session.
    Enforces two-party sign-off (Customs Broker & Importer) before customs clearance can proceed.
    """
    __tablename__ = "air_operation_review_sessions"

    session_id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    session_code = Column(String(50), unique=True, index=True, nullable=False)

    import_file_id = Column(
        Integer,
        ForeignKey("import_files.import_file_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    air_record_id = Column(
        Integer,
        ForeignKey("air_operation_records.record_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    draft_awb_number = Column(String(100), nullable=True, index=True)
    awb_type = Column(String(20), nullable=False, default="MASTER")  # MASTER, HOUSE
    shipper_name = Column(String(255), nullable=True)
    consignee_name = Column(String(255), nullable=True)
    notify_party = Column(String(255), nullable=True)
    goods_description = Column(Text, nullable=True)
    gross_weight_kg = Column(Float, nullable=True, default=0.0)
    chargeable_weight_kg = Column(Float, nullable=True, default=0.0)
    flight_info = Column(String(255), nullable=True)

    comparison_matrix = Column(JSON, nullable=True)  # Comparison against PI, PL, and Purchase Order data

    broker_approval_status = Column(String(50), nullable=False, default="PENDING")  # PENDING, APPROVED, REJECTED
    broker_approved_at = Column(DateTime, nullable=True)
    broker_approved_by = Column(String(100), nullable=True)

    importer_approval_status = Column(String(50), nullable=False, default="PENDING")  # PENDING, APPROVED, REJECTED
    importer_approved_at = Column(DateTime, nullable=True)
    importer_approved_by = Column(String(100), nullable=True)

    is_blocked_for_clearance = Column(Boolean, default=True, server_default=text("1"), nullable=False)
    discrepancies = Column(JSON, nullable=True)  # Structured list of discrepancies found

    status = Column(String(50), nullable=False, default="PENDING_REVIEW", index=True)  # PENDING_REVIEW, APPROVED, REJECTED, SUPERSEDED
    notes = Column(Text, nullable=True)

    is_active = Column(Boolean, default=True, nullable=False, index=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    # Relationships
    import_file = relationship("ImportFile", foreign_keys=[import_file_id])
    air_record = relationship("AirOperationRecord", back_populates="draft_review_sessions")
