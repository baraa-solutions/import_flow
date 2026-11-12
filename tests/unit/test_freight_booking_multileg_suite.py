from datetime import datetime, date, timedelta, timezone
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from database.database import Base
from modules.freight_booking.model import ShipmentBooking
from modules.freight_booking.schemas import (
    ShipmentBookingCreate,
    ShipmentBookingUpdate,
    RoutingLegItem,
    ContainerAllocationItem,
    BookingChargeItem,
)
from modules.freight_booking.service import (
    create_booking_service,
    get_booking_service,
    update_booking_service,
    confirm_leg_actual_schedule,
)
from modules.import_files.model import ImportFile
from modules.currencies.model import Currency
from modules.vessel_tracking.model import Vessel, ShipmentVesselTracking
from modules.notifications.model import SystemNotification


@pytest.fixture
def db_session():
    """Sets up an isolated in-memory SQLite database for testing the multi-leg routing suite."""
    engine = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = TestingSession()

    curr_usd = Currency(currency_code="USD", currency_name="US Dollar", currency_symbol="$", is_active=True)
    curr_egp = Currency(currency_code="EGP", currency_name="Egyptian Pound", currency_symbol="EGP", is_base_currency=True, is_active=True)
    file1 = ImportFile(
        import_file_id=1,
        import_file_code="IMP-2026-0099",
        custom_file_number="9988776655",
        acid_number="1234567890123456789",
        company_name="Egyptian Import Co",
        supplier_name="ABC Global Shipping",
        owner="Logistics Officer",
        current_step_code="STEP_06",
        is_active=True,
    )
    db.add_all([curr_usd, curr_egp, file1])
    db.commit()

    try:
        yield db
    finally:
        db.close()


def test_direct_route_booking_creation(db_session):
    """Verifies standard direct route booking creation (is_direct_route=True, baseline transit days)."""
    etd = datetime(2026, 12, 1, 10, 0, 0)
    eta = datetime(2026, 12, 15, 18, 0, 0)

    payload = ShipmentBookingCreate(
        import_file_id=1,
        is_direct_route=True,
        pol_name="Shanghai Port",
        pod_name="Alexandria Port",
        vessel_name="CMA CGM ANTOINE",
        voyage_number="0MEH4W1MA",
        etd=etd,
        eta=eta,
        expected_warehouse_days=7,
        containers_data=[ContainerAllocationItem(container_type="40HC", quantity=1)],
        cost_charges_data=[BookingChargeItem(charge_type="Sea Freight", rate=2500.0, total=2500.0, currency="USD")],
    )

    booking = create_booking_service(db_session, payload, user="test_user")

    assert booking.booking_id is not None
    assert booking.is_direct_route is True
    assert booking.routing_legs_data == []
    assert booking.transit_time_days == 14
    assert booking.total_transit_days == 14
    assert booking.expected_warehouse_arrival_date == eta + timedelta(days=7)


def test_indirect_3leg_route_with_dwell_windows(db_session):
    """
    Verifies creation of an indirect 3-leg transshipment route:
    Leg 1: Antwerp -> Piraeus (8 transit + 3 dwell)
    Leg 2: Piraeus -> Port Said (3 transit + 2 dwell)
    Leg 3: Port Said -> Alexandria (2 transit + 0 dwell)
    Total transit days = 18 days.
    Final POD ETA and Egyptian site delivery arrival date (+13 days) are verified.
    """
    leg1_etd = datetime(2026, 12, 1, 10, 0, 0)
    leg1_eta = datetime(2026, 12, 9, 10, 0, 0)

    leg2_etd = datetime(2026, 12, 12, 8, 0, 0)
    leg2_eta = datetime(2026, 12, 15, 8, 0, 0)

    leg3_etd = datetime(2026, 12, 17, 14, 0, 0)
    leg3_eta = datetime(2026, 12, 19, 14, 0, 0)

    legs = [
        RoutingLegItem(
            leg_sequence=1,
            leg_type="Mother Vessel",
            pol_port_code="BEANR",
            pol_port_name="Antwerp Port",
            pod_port_code="GRPIR",
            pod_port_name="Piraeus Port",
            vessel_name="MSC LAUREN",
            voyage_number="2601E",
            service_loop_code="EMX",
            transit_days=8,
            dwell_days=3,
            transshipment_hub_name="Piraeus Hub",
            planned_etd=leg1_etd,
            planned_eta=leg1_eta,
            status="Scheduled",
        ),
        RoutingLegItem(
            leg_sequence=2,
            leg_type="Connecting Vessel",
            pol_port_code="GRPIR",
            pol_port_name="Piraeus Port",
            pod_port_code="EGPSD",
            pod_port_name="Port Said Port",
            vessel_name="MSC NOA",
            voyage_number="2602E",
            service_loop_code="EM1",
            transit_days=3,
            dwell_days=2,
            transshipment_hub_name="Port Said East Hub",
            planned_etd=leg2_etd,
            planned_eta=leg2_eta,
            status="Scheduled",
        ),
        RoutingLegItem(
            leg_sequence=3,
            leg_type="Feeder Vessel",
            pol_port_code="EGPSD",
            pol_port_name="Port Said Port",
            pod_port_code="EGALY",
            pod_port_name="Alexandria Port",
            vessel_name="MSC MEKONG",
            voyage_number="2603E",
            service_loop_code="FEEDER-EG",
            transit_days=2,
            dwell_days=0,
            planned_etd=leg3_etd,
            planned_eta=leg3_eta,
            status="Scheduled",
        ),
    ]

    payload = ShipmentBookingCreate(
        import_file_id=1,
        is_direct_route=False,
        pol_name="Antwerp Port",
        pod_name="Alexandria Port",
        vessel_name="MSC LAUREN / MSC NOA / MSC MEKONG",
        routing_legs_data=legs,
        containers_data=[ContainerAllocationItem(container_type="40HC", quantity=1)],
        cost_charges_data=[BookingChargeItem(charge_type="Sea Freight", rate=3200.0, total=3200.0, currency="USD")],
    )

    booking = create_booking_service(db_session, payload, user="test_user")

    assert booking.is_direct_route is False
    assert len(booking.routing_legs_data) == 3
    # (8+3) + (3+2) + (2+0) = 18 days
    assert booking.total_transit_days == 18
    assert booking.transit_time_days == 18
    assert booking.etd == leg1_etd
    assert booking.eta == leg3_eta

    # Egyptian site delivery formula: POD ETA + 13 days
    assert booking.expected_warehouse_days == 13
    assert booking.expected_warehouse_arrival_date == leg3_eta + timedelta(days=13)


def test_origin_agent_suite_persistence(db_session):
    """Verifies that the 5 fields of Origin Agent Suite are persisted and returned accurately."""
    payload = ShipmentBookingCreate(
        import_file_id=1,
        is_direct_route=True,
        pol_name="Hamburg Port",
        pod_name="Alexandria Port",
        vessel_name="HAPAG LLOYD BERLIN",
        origin_agent_name="Antwerp Maritime Services BV",
        origin_agent_contact_person="Jan De Smet",
        origin_agent_email="jan.desmet@antwerpmaritime.be",
        origin_agent_phone="+32 3 555 1234",
        empty_pickup_depot="Mainland Depot 4, Haven 200, Antwerp",
        etd=datetime(2026, 12, 5),
        eta=datetime(2026, 12, 20),
        containers_data=[ContainerAllocationItem(container_type="20GP", quantity=1)],
    )

    booking = create_booking_service(db_session, payload, user="test_user")
    fetched = get_booking_service(db_session, booking.booking_id)

    assert fetched.origin_agent_name == "Antwerp Maritime Services BV"
    assert fetched.origin_agent_contact_person == "Jan De Smet"
    assert fetched.origin_agent_email == "jan.desmet@antwerpmaritime.be"
    assert fetched.origin_agent_phone == "+32 3 555 1234"
    assert fetched.empty_pickup_depot == "Mainland Depot 4, Haven 200, Antwerp"


def test_precision_cutoff_suite_with_times_and_terminals(db_session):
    """Verifies precision cut-off suite with exact HH:mm times and terminal/ramp names."""
    vgm_cutoff = datetime(2026, 12, 1, 16, 30, 0)
    doc_cutoff = datetime(2026, 12, 1, 12, 0, 0)
    fcl_cutoff = datetime(2026, 12, 2, 18, 0, 0)
    dg_cutoff = datetime(2026, 11, 30, 14, 15, 0)
    earliest_gate_in = datetime(2026, 11, 26, 8, 0, 0)

    payload = ShipmentBookingCreate(
        import_file_id=1,
        is_direct_route=True,
        pol_name="Antwerp Port",
        pol_terminal_name="Antwerp Gateway Terminal Q1700",
        pod_name="Alexandria Port",
        pod_terminal_name="Alexandria Container Terminal Quay 23",
        vgm_cutoff_date=vgm_cutoff,
        doc_cutoff_date=doc_cutoff,
        fcl_cutoff_date=fcl_cutoff,
        dg_cutoff_date=dg_cutoff,
        earliest_gate_in_date=earliest_gate_in,
        etd=datetime(2026, 12, 3),
        eta=datetime(2026, 12, 18),
        containers_data=[ContainerAllocationItem(container_type="40HC", quantity=1)],
    )

    booking = create_booking_service(db_session, payload, user="test_user")
    fetched = get_booking_service(db_session, booking.booking_id)

    assert fetched.vgm_cutoff_date == vgm_cutoff
    assert fetched.doc_cutoff_date == doc_cutoff
    assert fetched.fcl_cutoff_date == fcl_cutoff
    assert fetched.dg_cutoff_date == dg_cutoff
    assert fetched.earliest_gate_in_date == earliest_gate_in
    assert fetched.pol_terminal_name == "Antwerp Gateway Terminal Q1700"
    assert fetched.pod_terminal_name == "Alexandria Container Terminal Quay 23"


def test_leg_delay_variance_calculation_and_cascading_ripple(db_session):
    """
    Verifies that confirming an actual schedule with delay on Leg 1:
    1. Computes delay_days = (actual_ata - planned_eta).days = +2 days.
    2. Cascades the 2-day ripple to shift Leg 2 and Leg 3 planned ETD & ETA forward by 2 days.
    3. Re-computes the final POD ETA (+2 days) and Egyptian site delivery arrival date (+13 days).
    4. Synchronizes with linked ShipmentVesselTracking and creates LOG_SITE_DELIVERY_ETA_CHANGED notification.
    """
    leg1_etd = datetime(2026, 12, 1, 10, 0, 0)
    leg1_eta = datetime(2026, 12, 9, 10, 0, 0)
    leg2_etd = datetime(2026, 12, 12, 8, 0, 0)
    leg2_eta = datetime(2026, 12, 15, 8, 0, 0)
    leg3_etd = datetime(2026, 12, 17, 14, 0, 0)
    leg3_eta = datetime(2026, 12, 19, 14, 0, 0)

    legs = [
        RoutingLegItem(
            leg_sequence=1,
            leg_type="Mother Vessel",
            pol_port_code="BEANR",
            pol_port_name="Antwerp Port",
            pod_port_code="GRPIR",
            pod_port_name="Piraeus Port",
            vessel_name="MSC LAUREN",
            transit_days=8,
            dwell_days=3,
            planned_etd=leg1_etd,
            planned_eta=leg1_eta,
            status="Scheduled",
        ),
        RoutingLegItem(
            leg_sequence=2,
            leg_type="Connecting Vessel",
            pol_port_code="GRPIR",
            pol_port_name="Piraeus Port",
            pod_port_code="EGPSD",
            pod_port_name="Port Said Port",
            vessel_name="MSC NOA",
            transit_days=3,
            dwell_days=2,
            planned_etd=leg2_etd,
            planned_eta=leg2_eta,
            status="Scheduled",
        ),
        RoutingLegItem(
            leg_sequence=3,
            leg_type="Feeder Vessel",
            pol_port_code="EGPSD",
            pol_port_name="Port Said Port",
            pod_port_code="EGALY",
            pod_port_name="Alexandria Port",
            vessel_name="MSC MEKONG",
            transit_days=2,
            dwell_days=0,
            planned_etd=leg3_etd,
            planned_eta=leg3_eta,
            status="Scheduled",
        ),
    ]

    booking = create_booking_service(
        db_session,
        ShipmentBookingCreate(
            import_file_id=1,
            is_direct_route=False,
            pol_name="Antwerp Port",
            pod_name="Alexandria Port",
            vessel_name="MSC LAUREN",
            routing_legs_data=legs,
            containers_data=[ContainerAllocationItem(container_type="40HC", quantity=1)],
        ),
        user="test_user",
    )

    # Link with ShipmentVesselTracking session
    vessel = Vessel(vessel_name="MSC LAUREN", shipping_line_name="MSC", is_active=True)
    db_session.add(vessel)
    db_session.flush()

    tracking = ShipmentVesselTracking(
        tracking_code="TRK-2026-0099",
        import_file_id=1,
        booking_id=booking.booking_id,
        vessel_id=vessel.vessel_id,
        pol_port_code="BEANR",
        pol_port_name="Antwerp Port",
        pod_port_code="EGALY",
        pod_port_name="Alexandria Port",
        scheduled_arrival=leg3_eta,
        estimated_arrival=leg3_eta,
        estimated_site_arrival=leg3_eta + timedelta(days=13),
        tracking_milestone="In Transit (Ocean)",
        is_active=True,
    )
    db_session.add(tracking)
    db_session.commit()

    # Now confirm Leg 1 actual arrival at Piraeus with 2 days delay (Dec 11 instead of Dec 9)
    actual_leg1_ata = datetime(2026, 12, 11, 10, 0, 0)
    actual_leg1_atd = datetime(2026, 12, 1, 14, 0, 0)

    updated_booking = confirm_leg_actual_schedule(
        db=db_session,
        booking_id=booking.booking_id,
        leg_sequence=1,
        actual_atd=actual_leg1_atd,
        actual_ata=actual_leg1_ata,
        status="Discharged",
    )

    legs_res = updated_booking.routing_legs_data
    assert len(legs_res) == 3

    # Leg 1: actual dates saved, status = Discharged
    assert legs_res[0]["status"] == "Discharged"
    assert legs_res[0]["actual_ata"].startswith("2026-12-11")

    # Leg 2: shifted forward by 2 days (Dec 12 -> Dec 14, Dec 15 -> Dec 17)
    assert legs_res[1]["planned_etd"].startswith("2026-12-14")
    assert legs_res[1]["planned_eta"].startswith("2026-12-17")

    # Leg 3: shifted forward by 2 days (Dec 17 -> Dec 19, Dec 19 -> Dec 21)
    assert legs_res[2]["planned_etd"].startswith("2026-12-19")
    assert legs_res[2]["planned_eta"].startswith("2026-12-21")

    # Final POD ETA shifted to Leg 3's new ETA (Dec 21)
    expected_new_pod_eta = datetime(2026, 12, 21, 14, 0, 0)
    assert updated_booking.eta == expected_new_pod_eta
    assert updated_booking.expected_warehouse_arrival_date == expected_new_pod_eta + timedelta(days=13)

    # Verify synchronization with ShipmentVesselTracking
    db_session.refresh(tracking)
    assert tracking.estimated_arrival == expected_new_pod_eta
    assert tracking.estimated_site_arrival == expected_new_pod_eta + timedelta(days=13)
    assert tracking.delay_hours == 48.0
    assert tracking.delay_severity == "MINOR_DELAY"

    # Verify LOG_SITE_DELIVERY_ETA_CHANGED system notification was issued
    notifs = db_session.query(SystemNotification).filter(
        SystemNotification.msg_code == "LOG_SITE_DELIVERY_ETA_CHANGED"
    ).all()
    assert len(notifs) >= 1
    latest_notif = notifs[-1]
    assert latest_notif.msg_params["new_eta"] == "2026-12-21"
    assert latest_notif.msg_params["site_arrival"] == (expected_new_pod_eta + timedelta(days=13)).strftime("%Y-%m-%d")
    assert latest_notif.msg_params["total_buffer_days"] == 13
