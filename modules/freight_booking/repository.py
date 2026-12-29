from datetime import datetime, timezone
from typing import List, Optional, Tuple
from sqlalchemy.orm import Session

from modules.common.sequence_generator import next_yearly_code
from modules.common.validators import not_null_columns
from modules.freight_booking.model import ShipmentBooking
from modules.freight_booking.schemas import ShipmentBookingCreate, ShipmentBookingUpdate


def generate_booking_code(db: Session) -> str:
    """Next ``BKG-YYYY-NNNN`` (highest suffix of the year + 1; the unique constraint stays the final guard)."""
    return next_yearly_code(db, ShipmentBooking.booking_code, "BKG", pad=4)


def create_booking(db: Session, payload: ShipmentBookingCreate, owner: str, user: Optional[str] = None) -> ShipmentBooking:
    """Adds and flushes the booking (the service commits)."""
    code = generate_booking_code(db)
    containers_json = [c.model_dump() for c in payload.containers_data]
    costs_json = [c.model_dump() for c in payload.cost_charges_data]
    legs_json = [l.model_dump(mode="json") if hasattr(l, "model_dump") else l for l in payload.routing_legs_data] if payload.routing_legs_data else []
    actor = user or owner or "system"

    booking = ShipmentBooking(
        booking_code=code,
        booking_confirmation_no=payload.booking_confirmation_no,
        bill_of_lading_no=payload.bill_of_lading_no,
        import_file_id=payload.import_file_id,
        rfq_request_id=payload.rfq_request_id,
        scenario_session_id=payload.scenario_session_id,
        scenario_item_id=payload.scenario_item_id,
        scenario_provider_name=payload.scenario_provider_name,
        freight_forwarder_id=payload.freight_forwarder_id,
        freight_forwarder_name=payload.freight_forwarder_name,
        shipping_line_id=payload.shipping_line_id,
        shipping_line_name=payload.shipping_line_name,
        shipment_type=payload.shipment_type,
        transport_mode=payload.transport_mode or "SEA_FCL",
        master_air_waybill=payload.master_air_waybill,
        house_air_waybill=payload.house_air_waybill,
        flight_number=payload.flight_number,
        airline_code=payload.airline_code,
        airport_terminal_name=payload.airport_terminal_name,
        cfs_terminal_name=payload.cfs_terminal_name,
        stripping_fees_egp=payload.stripping_fees_egp or 0.0,
        chargeable_weight_kg=payload.chargeable_weight_kg or 0.0,
        pol_location_id=payload.pol_location_id,
        pol_name=payload.pol_name,
        pol_terminal_name=payload.pol_terminal_name,
        pod_location_id=payload.pod_location_id,
        pod_name=payload.pod_name,
        pod_terminal_name=payload.pod_terminal_name,

        # Multi-Leg Transshipment Routing
        is_direct_route=payload.is_direct_route if payload.is_direct_route is not None else True,
        routing_legs_data=legs_json,
        total_transit_days=payload.total_transit_days or 0,

        # Origin Agent Suite
        origin_agent_name=payload.origin_agent_name,
        origin_agent_contact_person=payload.origin_agent_contact_person,
        origin_agent_email=payload.origin_agent_email,
        origin_agent_phone=payload.origin_agent_phone,
        empty_pickup_depot=payload.empty_pickup_depot,

        # Precision Cut-off Suite with Time (HH:mm) and Terminals/Ramps
        vgm_cutoff_date=payload.vgm_cutoff_date,
        doc_cutoff_date=payload.doc_cutoff_date,
        fcl_cutoff_date=payload.fcl_cutoff_date,
        dg_cutoff_date=payload.dg_cutoff_date,
        earliest_gate_in_date=payload.earliest_gate_in_date,

        etd=payload.etd,
        eta=payload.eta,
        eta_source=payload.eta_source,
        eta_override_reason=payload.eta_override_reason,
        atd=payload.atd,
        transit_time_days=payload.transit_time_days or 0,
        departure_delay_days=payload.departure_delay_days or 0,
        expected_warehouse_days=payload.expected_warehouse_days or 7,
        expected_warehouse_arrival_date=payload.expected_warehouse_arrival_date,
        free_demurrage_days=payload.free_demurrage_days,
        cargo_cutoff_date=payload.cargo_cutoff_date,
        si_cutoff_date=payload.si_cutoff_date,
        vessel_name=payload.vessel_name,
        voyage_number=payload.voyage_number,
        container_release_order_no=payload.container_release_order_no,
        freight_terms=payload.freight_terms,
        container_mismatch_reason=payload.container_mismatch_reason,
        containers_data=containers_json,
        cost_charges_data=costs_json,
        quotation_details_data=payload.quotation_details_data or {},
        original_freight_cost_usd=payload.original_freight_cost_usd or 0.0,
        cost_savings_usd=payload.cost_savings_usd or 0.0,
        cost_variance_usd=payload.cost_variance_usd or 0.0,
        savings_notes=payload.savings_notes,
        status=payload.status,
        owner=owner,
        created_by=actor,
        updated_by=actor,
        notes=payload.notes,
    )

    db.add(booking)
    db.flush()
    return booking


def get_booking_by_id(db: Session, booking_id: int, include_inactive: bool = False) -> Optional[ShipmentBooking]:
    query = db.query(ShipmentBooking).filter(ShipmentBooking.booking_id == booking_id)
    if not include_inactive:
        query = query.filter(ShipmentBooking.is_active == True)
    return query.first()


def list_bookings(
    db: Session,
    include_inactive: bool = False,
    import_file_id: Optional[int] = None,
    status: Optional[str] = None,
    search: Optional[str] = None,
    skip: int = 0,
    limit: int = 200,
) -> Tuple[List[ShipmentBooking], int]:
    query = db.query(ShipmentBooking)
    if not include_inactive:
        query = query.filter(ShipmentBooking.is_active == True)
    if import_file_id is not None:
        query = query.filter(ShipmentBooking.import_file_id == import_file_id)
    if status is not None and status != "All":
        query = query.filter(ShipmentBooking.status == status)
    if search:
        pattern = f"%{search}%"
        query = query.filter(
            (ShipmentBooking.booking_code.like(pattern)) |
            (ShipmentBooking.booking_confirmation_no.like(pattern)) |
            (ShipmentBooking.bill_of_lading_no.like(pattern)) |
            (ShipmentBooking.vessel_name.like(pattern)) |
            (ShipmentBooking.freight_forwarder_name.like(pattern)) |
            (ShipmentBooking.origin_agent_name.like(pattern)) |
            (ShipmentBooking.pol_terminal_name.like(pattern)) |
            (ShipmentBooking.pod_terminal_name.like(pattern)) |
            (ShipmentBooking.master_air_waybill.like(pattern)) |
            (ShipmentBooking.house_air_waybill.like(pattern)) |
            (ShipmentBooking.flight_number.like(pattern)) |
            (ShipmentBooking.airport_terminal_name.like(pattern)) |
            (ShipmentBooking.cfs_terminal_name.like(pattern))
        )
    total = query.count()
    items = query.order_by(ShipmentBooking.created_at.desc()).offset(skip).limit(limit).all()
    return items, total


def apply_booking_update(booking: ShipmentBooking, payload: ShipmentBookingUpdate, user: Optional[str] = None) -> None:
    """Copies the sent fields onto the booking (no commit). An explicit null on a NOT NULL column is skipped."""
    required = not_null_columns(ShipmentBooking)
    data = {k: v for k, v in payload.model_dump(exclude_unset=True).items() if not (v is None and k in required)}
    if "containers_data" in data and data["containers_data"] is not None:
        data["containers_data"] = [c.model_dump() if hasattr(c, "model_dump") else c for c in data["containers_data"]]
    if "cost_charges_data" in data and data["cost_charges_data"] is not None:
        data["cost_charges_data"] = [c.model_dump() if hasattr(c, "model_dump") else c for c in data["cost_charges_data"]]
    if "routing_legs_data" in data and data["routing_legs_data"] is not None:
        data["routing_legs_data"] = [c.model_dump(mode="json") if hasattr(c, "model_dump") else c for c in data["routing_legs_data"]]

    for key, val in data.items():
        setattr(booking, key, val)

    booking.updated_at = datetime.now(timezone.utc)
    if user:
        booking.updated_by = user


def set_booking_active(booking: ShipmentBooking, is_active: bool, user: Optional[str] = None) -> None:
    booking.is_active = is_active
    booking.updated_at = datetime.now(timezone.utc)
    if user:
        booking.updated_by = user
