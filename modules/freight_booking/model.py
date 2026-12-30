from datetime import datetime, timezone
from decimal import Decimal
from sqlalchemy import Boolean, Column, Date, DateTime, Float, ForeignKey, Integer, Numeric, String, Text, JSON, text
from sqlalchemy.orm import relationship

from database.database import Base

# Referenced models for SQLAlchemy registry
from modules.import_files.model import ImportFile


class ShipmentBooking(Base):
    __tablename__ = "shipment_bookings"

    # Primary Key
    booking_id = Column(Integer, primary_key=True, autoincrement=True, index=True)

    # Business Reference Codes
    booking_code = Column(String(50), nullable=False, unique=True, index=True)
    booking_confirmation_no = Column(String(100), nullable=True, index=True)
    bill_of_lading_no = Column(String(100), nullable=True, index=True)

    # Relationships & Linked Entities
    import_file_id = Column(Integer, ForeignKey("import_files.import_file_id"), nullable=True, index=True)
    rfq_request_id = Column(Integer, ForeignKey("freight_rfq_requests.rfq_id"), nullable=True, index=True)
    scenario_session_id = Column(Integer, ForeignKey("shipping_evaluation_sessions.session_id"), nullable=True, index=True)
    scenario_item_id = Column(Integer, ForeignKey("shipping_scenario_items.item_id"), nullable=True, index=True)
    scenario_provider_name = Column(String(150), nullable=True)
    freight_forwarder_id = Column(Integer, ForeignKey("external_service_providers.provider_id"), nullable=True)
    freight_forwarder_name = Column(String(150), nullable=True)
    shipping_line_id = Column(Integer, ForeignKey("external_service_providers.provider_id"), nullable=True)
    shipping_line_name = Column(String(150), nullable=True)

    # Shipment Specifications & Transport Mode
    shipment_type = Column(String(50), nullable=False, default="Ocean FCL")  # Ocean FCL, Ocean LCL, Air
    transport_mode = Column(String(50), nullable=False, default="SEA_FCL", server_default=text("'SEA_FCL'"))  # SEA_FCL, SEA_LCL, AIR_FREIGHT
    master_air_waybill = Column(String(100), nullable=True, index=True)
    house_air_waybill = Column(String(100), nullable=True, index=True)
    flight_number = Column(String(50), nullable=True)
    airline_code = Column(String(50), nullable=True)
    airport_terminal_name = Column(String(150), nullable=True)
    cfs_terminal_name = Column(String(150), nullable=True)
    stripping_fees_egp = Column(Numeric(20, 6), nullable=True, default=Decimal("0"))
    chargeable_weight_kg = Column(Float, nullable=True, default=0.0)

    # Multi-Leg Transshipment Routing
    is_direct_route = Column(Boolean, nullable=False, default=True, server_default=text("1"))
    routing_legs_data = Column(JSON, nullable=True, default=list)
    total_transit_days = Column(Integer, nullable=True, default=0)

    # Origin Agent Suite
    origin_agent_name = Column(String(150), nullable=True)
    origin_agent_contact_person = Column(String(150), nullable=True)
    origin_agent_email = Column(String(150), nullable=True)
    origin_agent_phone = Column(String(50), nullable=True)
    empty_pickup_depot = Column(String(255), nullable=True)

    # Precision Cut-off Suite with Time (HH:mm) and Terminals/Ramps
    vgm_cutoff_date = Column(DateTime, nullable=True)
    doc_cutoff_date = Column(DateTime, nullable=True)
    fcl_cutoff_date = Column(DateTime, nullable=True)
    dg_cutoff_date = Column(DateTime, nullable=True)
    earliest_gate_in_date = Column(DateTime, nullable=True)

    # Port & Terminal Details
    pol_location_id = Column(Integer, ForeignKey("transport_locations.location_id"), nullable=True)
    pol_name = Column(String(150), nullable=True)
    pol_terminal_name = Column(String(150), nullable=True)
    pod_location_id = Column(Integer, ForeignKey("transport_locations.location_id"), nullable=True)
    pod_name = Column(String(150), nullable=True)
    pod_terminal_name = Column(String(150), nullable=True)

    # Schedule & Dates
    booking_request_date = Column(DateTime, nullable=True, default=lambda: datetime.now(timezone.utc))
    booking_confirmation_date = Column(DateTime, nullable=True)
    agent_data_received_date = Column(DateTime, nullable=True)
    agent_data_sent_to_supplier_date = Column(DateTime, nullable=True)
    factory_loading_date = Column(DateTime, nullable=True)
    etd = Column(DateTime, nullable=True)  # Estimated Time of Departure
    eta = Column(DateTime, nullable=True)  # Estimated Time of Arrival
    eta_source = Column(String(40), nullable=True)  # MANUAL, ESTIMATED, TRACKING
    eta_override_reason = Column(Text, nullable=True)  # Required when manually overriding tracking ETA (D07)
    atd = Column(DateTime, nullable=True)  # Actual Time of Departure
    ata = Column(DateTime, nullable=True)  # Actual Time of Arrival
    is_ata_confirmed = Column(Boolean, default=False, server_default=text("0"), nullable=False)
    shipped_on_board_date = Column(Date, nullable=True)  # Shipped On Board Date (BE45-T11)
    departure_delay_days = Column(Integer, nullable=True, default=0)
    expected_warehouse_days = Column(Integer, nullable=True, default=7)
    expected_warehouse_arrival_date = Column(DateTime, nullable=True)
    transit_time_days = Column(Integer, nullable=True, default=0)
    free_demurrage_days = Column(Integer, nullable=True)
    cargo_cutoff_date = Column(DateTime, nullable=True)
    si_cutoff_date = Column(DateTime, nullable=True)

    # Vessel & Equipment
    vessel_name = Column(String(150), nullable=True)
    voyage_number = Column(String(50), nullable=True)
    container_release_order_no = Column(String(100), nullable=True)
    freight_terms = Column(String(50), nullable=False, default="Collect")  # Prepaid, Collect
    container_mismatch_reason = Column(Text, nullable=True)

    # Complex JSON Structures
    containers_data = Column(JSON, nullable=True, default=list)
    cost_charges_data = Column(JSON, nullable=True, default=list)
    quotation_details_data = Column(JSON, nullable=True, default=dict)

    # Financials & Status
    total_freight_cost_usd = Column(Numeric(20, 6), nullable=False, default=Decimal("0"))
    original_freight_cost_usd = Column(Numeric(20, 6), nullable=False, default=Decimal("0"))
    cost_savings_usd = Column(Numeric(20, 6), nullable=False, default=Decimal("0"))
    cost_variance_usd = Column(Numeric(20, 6), nullable=False, default=Decimal("0"))
    savings_notes = Column(String(255), nullable=True)
    status = Column(String(50), nullable=False, default="Draft")  # Draft, Booking Requested, Confirmed, Amended, Cancelled, Sailed
    owner = Column(String(100), nullable=False, default="system")
    notes = Column(Text, nullable=True)

    # Soft Delete
    is_active = Column(Boolean, default=True, nullable=False)

    # Audit Trail
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc), nullable=False)
    created_by = Column(String(100), nullable=True)
    updated_by = Column(String(100), nullable=True)

    # Relationships
    import_file = relationship("ImportFile", backref="bookings")


class ShipmentEtaTrackingLog(Base):
    """
    Log of periodic ETA tracking updates for vessels in transit (every 3 days)
    and final port arrival (ATA) confirmation.
    """
    __tablename__ = "shipment_eta_tracking_logs"

    log_id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    booking_id = Column(Integer, ForeignKey("shipment_bookings.booking_id"), nullable=False, index=True)
    import_file_id = Column(Integer, ForeignKey("import_files.import_file_id"), nullable=False, index=True)

    tracking_date = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    vessel_location = Column(String(200), nullable=True)
    previous_eta = Column(DateTime, nullable=True)
    current_eta = Column(DateTime, nullable=False)
    eta_source = Column(String(40), nullable=True)
    delay_days = Column(Integer, nullable=False, default=0)
    remarks = Column(Text, nullable=True)

    is_ata_confirmed = Column(Boolean, default=False, server_default=text("0"), nullable=False)
    confirmed_ata = Column(DateTime, nullable=True)

    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    created_by = Column(String(100), nullable=True)

    # Relationships
    booking = relationship("ShipmentBooking", backref="eta_tracking_logs")
    import_file = relationship("ImportFile", backref="eta_tracking_logs")
