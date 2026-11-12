import pytest
import os
from datetime import date, datetime, timezone, timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database.database import Base
from modules.import_files.model import ImportFile
from modules.freight_booking.model import ShipmentBooking, ShipmentEtaTrackingLog
from modules.vessel_tracking.model import Vessel, ShipmentVesselTracking
from modules.currencies.model import Currency, ExchangeRate
from modules.suppliers.model import Supplier
from modules.projects.model import Project
from modules.file_closure.schemas import (
    OriginAgentDossier,
    CutOffDatesDossier,
    MultiLegScheduleItem,
    CarrierBookingDossier,
    PeriodicTrackingDossier,
    SiteDeliveryEngineDossier,
    ComprehensiveShipmentDossierResponse,
)
from modules.file_closure.service import get_comprehensive_shipment_dossier_service
from scripts.generate_comprehensive_excel import generate_excel_dossier
from scripts.generate_comprehensive_pdf import generate_pdf_dossier

SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"
engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(scope="function")
def db_session():
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)


def _seed_base_file(db_session, file_code="IMP-2026-TRK-01"):
    supplier = Supplier(
        supplier_code=f"SUP-{file_code}",
        company_name="Shanghai Machinery Export Co.",
        supplier_type="Manufacturer",
        registration_type="CargoX",
        foreign_exporter_id="EXP-CN-8899",
        foreign_exporter_country="China",
        foreign_exporter_country_code="CN",
        address="Shanghai, China",
        is_active=True,
    )
    db_session.add(supplier)
    db_session.flush()

    imp = ImportFile(
        import_file_code=file_code,
        custom_file_number="FL-2026-9901",
        status="Under Processing",
        current_stage="Phase 5: International Freight",
        current_module="freight_booking",
        progress_percent=55.0,
        supplier_id=supplier.supplier_id,
        supplier_name=supplier.company_name,
        company_name="Sorour Logistics Trading SAE",
        shipment_mode="Ocean FCL",
        incoterm_code="FOB",
        shipment_category="Machinery",
        priority="High",
        port_of_loading="Shanghai",
        port_of_discharge="Alexandria",
        bl_number="MEDU88991234",
        booking_no="BKG-SH-2026-009",
        vessel_name="MSC ISABELLA",
        required_eta=date(2026, 11, 20),
        is_active=True,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    db_session.add(imp)
    db_session.flush()
    return imp


def test_dossier_with_confirmed_booking_and_multi_leg_routing(db_session):
    """Verify carrier booking, origin agent, cut-offs, and multi-leg schedule extraction."""
    imp = _seed_base_file(db_session, "IMP-2026-BKG-01")

    # Seed ShipmentBooking with multi-leg routing
    legs = [
        {
            "leg_sequence": 1,
            "leg_type": "Mother Vessel",
            "pol_port_code": "CNSHA",
            "pol_port_name": "Shanghai Port Terminal",
            "pod_port_code": "SGSIN",
            "pod_port_name": "Singapore Port Terminal",
            "vessel_name": "MSC ISABELLA",
            "voyage_number": "FA2611A",
            "planned_etd": "2026-10-20T10:00:00",
            "planned_eta": "2026-10-28T18:00:00",
            "actual_atd": "2026-10-21T14:00:00",
            "actual_ata": "2026-10-29T20:00:00",
            "delay_days": 1,
            "status": "Completed",
        },
        {
            "leg_sequence": 2,
            "leg_type": "Connecting Vessel",
            "pol_port_code": "SGSIN",
            "pol_port_name": "Singapore Port Terminal",
            "pod_port_code": "EGALY",
            "pod_port_name": "Alexandria Old Port",
            "vessel_name": "MSC PALOMA",
            "voyage_number": "EG2612B",
            "planned_etd": "2026-10-31T08:00:00",
            "planned_eta": "2026-11-18T16:00:00",
            "actual_atd": "2026-10-31T12:00:00",
            "actual_ata": None,
            "delay_days": 0,
            "status": "In Transit",
        },
    ]

    booking = ShipmentBooking(
        booking_code="BKG-CONF-001",
        booking_confirmation_no="CN-MSC-992019",
        bill_of_lading_no="MEDU88991234",
        import_file_id=imp.import_file_id,
        shipping_line_name="MSC Mediterranean Shipping",
        freight_forwarder_name="Apex Logistics Int.",
        shipment_type="Ocean FCL",
        transport_mode="SEA_FCL",
        is_direct_route=False,
        routing_legs_data=legs,
        total_transit_days=29,
        # Origin Agent Suite
        origin_agent_name="Orient Star Forwarding Shanghai",
        origin_agent_contact_person="David Chen",
        origin_agent_email="dchen@orientstar.com",
        origin_agent_phone="+86 21 6888 1234",
        empty_pickup_depot="Shanghai Baoshan Logistics Park - Depot B",
        # Cut-Off Dates Suite
        doc_cutoff_date=datetime(2026, 10, 17, 18, 0, 0),
        vgm_cutoff_date=datetime(2026, 10, 18, 12, 0, 0),
        fcl_cutoff_date=datetime(2026, 10, 19, 22, 0, 0),
        dg_cutoff_date=datetime(2026, 10, 16, 17, 0, 0),
        earliest_gate_in_date=datetime(2026, 10, 15, 8, 0, 0),
        pol_name="Shanghai Yangshan Terminal",
        pol_terminal_name="Yangshan Phase 4 Automated Terminal",
        pod_name="Alexandria Port",
        pod_terminal_name="Alexandria Container Terminal - Old Port",
        etd=datetime(2026, 10, 20, 10, 0, 0),
        eta=datetime(2026, 11, 18, 16, 0, 0),
        atd=datetime(2026, 10, 21, 14, 0, 0),
        ata=None,
        vessel_name="MSC ISABELLA",
        voyage_number="FA2611A",
        status="Confirmed",
        is_active=True,
    )
    db_session.add(booking)
    db_session.flush()

    dossier = get_comprehensive_shipment_dossier_service(db_session, imp.import_file_id)

    # 1. Carrier Booking Dossier assertions
    assert dossier.carrier_booking is not None
    assert dossier.carrier_booking.booking_code == "BKG-CONF-001"
    assert dossier.carrier_booking.booking_confirmation_no == "CN-MSC-992019"
    assert dossier.carrier_booking.bill_of_lading_no == "MEDU88991234"
    assert dossier.carrier_booking.shipping_line_name == "MSC Mediterranean Shipping"
    assert dossier.carrier_booking.freight_forwarder_name == "Apex Logistics Int."
    assert dossier.carrier_booking.is_direct_route is False

    # 2. Origin Agent assertions
    assert dossier.carrier_booking.origin_agent is not None
    assert dossier.carrier_booking.origin_agent.origin_agent_name == "Orient Star Forwarding Shanghai"
    assert dossier.carrier_booking.origin_agent.contact_person == "David Chen"
    assert dossier.carrier_booking.origin_agent.email == "dchen@orientstar.com"
    assert dossier.carrier_booking.origin_agent.empty_pickup_depot == "Shanghai Baoshan Logistics Park - Depot B"

    # 3. Precision Cut-offs assertions
    assert dossier.carrier_booking.cut_offs is not None
    assert "2026-10-17" in dossier.carrier_booking.cut_offs.doc_cutoff_date
    assert "2026-10-18" in dossier.carrier_booking.cut_offs.vgm_cutoff_date
    assert "2026-10-19" in dossier.carrier_booking.cut_offs.fcl_cutoff_date
    assert "2026-10-16" in dossier.carrier_booking.cut_offs.dg_cutoff_date
    assert "2026-10-15" in dossier.carrier_booking.cut_offs.earliest_gate_in_date

    # 4. Multi-Leg Schedule assertions
    assert len(dossier.carrier_booking.multi_leg_schedule) == 2
    assert len(dossier.multi_leg_schedule) == 2

    leg1 = dossier.multi_leg_schedule[0]
    assert leg1["leg_number"] == 1
    assert leg1["leg_type"] == "Mother Vessel"
    assert leg1["from_port"] == "Shanghai Port Terminal"
    assert leg1["to_port"] == "Singapore Port Terminal"
    assert leg1["vessel_name"] == "MSC ISABELLA"
    assert leg1["voyage_number"] == "FA2611A"
    assert leg1["delay_days"] == 1
    assert leg1["status_ar"] == "مكتمل ووصل"

    leg2 = dossier.multi_leg_schedule[1]
    assert leg2["leg_number"] == 2
    assert leg2["leg_type"] == "Connecting Vessel"
    assert leg2["from_port"] == "Singapore Port Terminal"
    assert leg2["to_port"] == "Alexandria Old Port"
    assert leg2["vessel_name"] == "MSC PALOMA"
    assert leg2["status_ar"] == "مبحر في البحر"

    # 5. Dict summaries
    assert dossier.carrier_booking_details is not None
    assert dossier.carrier_booking_details["booking_confirmation_no"] == "CN-MSC-992019"


def test_dossier_with_direct_route_default_leg(db_session):
    """Verify that a direct single route constructs a sensible default leg with POL and POD."""
    imp = _seed_base_file(db_session, "IMP-2026-DIR-01")

    booking = ShipmentBooking(
        booking_code="BKG-DIR-002",
        booking_confirmation_no="CN-MSK-4410",
        bill_of_lading_no="MAEU12345678",
        import_file_id=imp.import_file_id,
        shipping_line_name="Maersk Line",
        is_direct_route=True,
        routing_legs_data=[],
        pol_name="Ningbo Port",
        pod_name="Dekheila Port",
        etd=datetime(2026, 9, 15, 12, 0, 0),
        eta=datetime(2026, 10, 15, 12, 0, 0),
        atd=datetime(2026, 9, 16, 12, 0, 0),
        ata=datetime(2026, 10, 18, 12, 0, 0),
        departure_delay_days=1,
        vessel_name="MAERSK MC-KINNEY MOLLER",
        voyage_number="2610N",
        status="Sailed",
        is_active=True,
    )
    db_session.add(booking)
    db_session.flush()

    dossier = get_comprehensive_shipment_dossier_service(db_session, imp.import_file_id)

    assert len(dossier.multi_leg_schedule) == 1
    default_leg = dossier.multi_leg_schedule[0]
    assert default_leg["leg_number"] == 1
    assert default_leg["leg_type"] == "Direct Ocean"
    assert default_leg["from_port"] == "Ningbo Port"
    assert default_leg["to_port"] == "Dekheila Port"
    assert default_leg["vessel_name"] == "MAERSK MC-KINNEY MOLLER"
    assert default_leg["voyage_number"] == "2610N"
    assert default_leg["status_ar"] == "مكتمل ووصل"


def test_dossier_72h_tracking_pulse_and_carrier_deep_link(db_session):
    """Verify 72-hour periodic tracking SLA status, badge, and ocean carrier tracking deep link."""
    imp = _seed_base_file(db_session, "IMP-2026-SLA-01")

    # 1. Seed Vessel
    vessel = Vessel(
        vessel_name="MAERSK MC-KINNEY MOLLER",
        imo_number="IMO9619907",
        shipping_line_name="Maersk",
        flag_country="Denmark",
        is_active=True,
    )
    db_session.add(vessel)
    db_session.flush()

    # 2. Seed Tracking session updated 12 hours ago -> 🟢 UP_TO_DATE
    now = datetime.now(timezone.utc)
    twelve_hours_ago = now - timedelta(hours=12)
    next_due = twelve_hours_ago + timedelta(hours=72)

    tracking = ShipmentVesselTracking(
        tracking_code="TRK-MSK-2026-001",
        import_file_id=imp.import_file_id,
        vessel_id=vessel.vessel_id,
        pol_port_code="CNNGB",
        pol_port_name="Ningbo",
        pod_port_code="EGALY",
        pod_port_name="Alexandria",
        tracking_milestone="In Transit",
        estimated_arrival=now + timedelta(days=10),
        last_follow_up_at=twelve_hours_ago,
        next_follow_up_due=next_due,
        current_location_status="Red Sea passing Bab-el-Mandeb",
        equipment_handling_facility="Alexandria Container Terminal",
        latest_move="Vessel Departure from Port of Ningbo",
        iso_type="40' HIGH CUBE",
        notes="Vessel proceeding at 15.5 knots on direct course.",
        is_active=True,
    )
    db_session.add(tracking)
    db_session.flush()

    dossier = get_comprehensive_shipment_dossier_service(db_session, imp.import_file_id)

    # Assertions on PeriodicTrackingDossier
    trk_dossier = dossier.periodic_tracking
    assert trk_dossier is not None
    assert trk_dossier.sla_status == "UP_TO_DATE"
    assert trk_dossier.sla_badge == "🟢"
    assert trk_dossier.sla_hours is not None
    assert 11.0 <= trk_dossier.sla_hours <= 13.0
    assert trk_dossier.current_location_status == "Red Sea passing Bab-el-Mandeb"
    assert trk_dossier.equipment_handling_facility == "Alexandria Container Terminal"
    assert trk_dossier.iso_type == "40' HIGH CUBE"
    # Carrier Deep Link for Maersk using bl_number MEDU88991234
    assert trk_dossier.carrier_deep_link is not None
    assert "maersk.com/tracking" in trk_dossier.carrier_deep_link


def test_dossier_72h_sla_due_today_and_overdue(db_session):
    """Verify SLA status transitions to DUE_TODAY (55 hours) and OVERDUE (>72 hours)."""
    imp = _seed_base_file(db_session, "IMP-2026-SLA-02")

    vessel = Vessel(vessel_name="MSC OSCAR", shipping_line_name="MSC", is_active=True)
    db_session.add(vessel)
    db_session.flush()

    now = datetime.now(timezone.utc)

    # 1. 55 hours ago -> 🟡 DUE_TODAY
    tracking = ShipmentVesselTracking(
        tracking_code="TRK-DUE-01",
        import_file_id=imp.import_file_id,
        vessel_id=vessel.vessel_id,
        pol_port_code="CNSHA",
        pol_port_name="Shanghai",
        pod_port_code="EGALY",
        pod_port_name="Alexandria",
        last_follow_up_at=now - timedelta(hours=55),
        is_active=True,
    )
    db_session.add(tracking)
    db_session.flush()

    dossier = get_comprehensive_shipment_dossier_service(db_session, imp.import_file_id)
    assert dossier.periodic_tracking.sla_status == "DUE_TODAY"
    assert dossier.periodic_tracking.sla_badge == "🟡"
    assert 54.0 <= dossier.periodic_tracking.sla_hours <= 56.0

    # 2. Update to 75 hours ago -> 🔴 OVERDUE
    tracking.last_follow_up_at = now - timedelta(hours=75)
    db_session.flush()

    dossier_overdue = get_comprehensive_shipment_dossier_service(db_session, imp.import_file_id)
    assert dossier_overdue.periodic_tracking.sla_status == "OVERDUE"
    assert dossier_overdue.periodic_tracking.sla_badge == "🔴"
    assert 74.0 <= dossier_overdue.periodic_tracking.sla_hours <= 76.0


def test_dossier_site_delivery_engine_formula_pod_plus_13(db_session):
    """Verify Egyptian Site Delivery calculation formula: POD ETA + 5 (Form 4) + 7 (Customs) + 1 (Inland) = POD ETA + 13 days."""
    imp = _seed_base_file(db_session, "IMP-2026-CALC-01")

    # Set Booking ETA to 2026-11-10 12:00:00
    booking_eta = datetime(2026, 11, 10, 12, 0, 0)
    booking = ShipmentBooking(
        booking_code="BKG-CALC-001",
        import_file_id=imp.import_file_id,
        eta=booking_eta,
        is_active=True,
    )
    db_session.add(booking)
    db_session.flush()

    dossier = get_comprehensive_shipment_dossier_service(db_session, imp.import_file_id)

    # Expected On-Site Arrival = 2026-11-10 + 13 days = 2026-11-23 12:00:00
    s_engine = dossier.site_delivery_engine
    assert s_engine is not None
    assert s_engine.bank_form4_days == 5
    assert s_engine.customs_clearance_days == 7
    assert s_engine.inland_transport_days == 1
    assert s_engine.total_buffer_days == 13
    assert "POD ETA + 5" in s_engine.formula
    assert "2026-11-10" in s_engine.pod_eta
    assert "2026-11-23" in s_engine.estimated_on_site_arrival

    # Verify dictionary export
    assert dossier.site_delivery_calculation is not None
    assert "2026-11-23" in dossier.site_delivery_calculation["estimated_on_site_arrival"]


def test_dossier_sec04_summary_details_enriched(db_session):
    """Verify that Dossier Section 4 (SEC-04) includes carrier booking, 72h SLA, and site delivery metadata."""
    imp = _seed_base_file(db_session, "IMP-2026-SEC04-01")

    now = datetime.now(timezone.utc)
    booking = ShipmentBooking(
        booking_code="BKG-SEC04-99",
        booking_confirmation_no="MSC-CONF-777",
        bill_of_lading_no="MEDU999888",
        import_file_id=imp.import_file_id,
        shipping_line_name="MSC",
        freight_forwarder_name="Apex Logistics",
        vessel_name="MSC ISABELLA",
        voyage_number="FA2611A",
        eta=now + timedelta(days=10),
        status="Confirmed",
        is_active=True,
    )
    db_session.add(booking)
    db_session.flush()

    dossier = get_comprehensive_shipment_dossier_service(db_session, imp.import_file_id)

    # Find SEC-04
    sec04 = next((s for s in dossier.sections if s.section_code == "SEC-04"), None)
    assert sec04 is not None
    assert sec04.status == "COMPLETED"
    assert sec04.status_ar == "مشحون ومؤكد"

    details = sec04.details
    assert details["booking_code"] == "BKG-SEC04-99"
    assert details["booking_confirmation_no"] == "MSC-CONF-777"
    assert details["bl_number"] == "MEDU999888"
    assert details["shipping_line_name"] == "MSC"
    assert details["freight_forwarder_name"] == "Apex Logistics"
    assert details["vessel_name"] == "MSC ISABELLA"
    assert details["sla_status"] == "OVERDUE"  # no tracking record yet
    assert details["sla_badge"] == "🔴"
    assert details["estimated_on_site_arrival"] is not None
    assert details["legs_count"] == 1


def test_dossier_eta_tracking_log_integration(db_session):
    """Verify that periodic ETA tracking logs feed into schedule drift days and location status."""
    imp = _seed_base_file(db_session, "IMP-2026-LOG-01")

    booking = ShipmentBooking(
        booking_code="BKG-LOG-001",
        import_file_id=imp.import_file_id,
        is_active=True,
    )
    db_session.add(booking)
    db_session.flush()

    # Seed ShipmentEtaTrackingLog with 4 days delay drift
    eta_log = ShipmentEtaTrackingLog(
        booking_id=booking.booking_id,
        import_file_id=imp.import_file_id,
        tracking_date=datetime(2026, 10, 25, 14, 0, 0),
        vessel_location="Approaching Suez Canal Entrance",
        current_eta=datetime(2026, 11, 24, 18, 0, 0),
        delay_days=4,
        remarks="Delayed due to Red Sea congestion and bad weather.",
    )
    db_session.add(eta_log)
    db_session.flush()

    dossier = get_comprehensive_shipment_dossier_service(db_session, imp.import_file_id)

    trk = dossier.periodic_tracking
    assert trk is not None
    assert trk.total_schedule_drift_days == 4
    assert trk.current_location_status == "Approaching Suez Canal Entrance"
    assert trk.remarks == "Delayed due to Red Sea congestion and bad weather."


def test_dossier_excel_and_pdf_export_generation(db_session, tmp_path):
    """Verify that comprehensive Excel and PDF dossiers render successfully with booking & tracking."""
    imp = _seed_base_file(db_session, "IMP-2026-EXP-01")

    booking = ShipmentBooking(
        booking_code="BKG-EXP-2026",
        booking_confirmation_no="MSC-CONF-992211",
        bill_of_lading_no="MEDU992211",
        shipping_line_name="Mediterranean Shipping Company (MSC)",
        freight_forwarder_name="Kuehne+Nagel Logistics",
        shipment_type="FCL",
        transport_mode="Ocean",
        is_direct_route=False,
        pol_name="Shanghai Port",
        pod_name="Alexandria Port",
        vessel_name="MSC ISABELLA",
        voyage_number="FA2611A",
        etd=datetime(2026, 11, 1, 10, 0, 0),
        eta=datetime(2026, 11, 20, 18, 0, 0),
        import_file_id=imp.import_file_id,
        is_active=True,
    )
    db_session.add(booking)
    db_session.flush()

    vessel = Vessel(
        vessel_name="MSC ISABELLA",
        imo_number="9778800",
        mmsi_number="355906000",
        call_sign="3FDA8",
        flag_country="Panama",
        is_active=True,
    )
    db_session.add(vessel)
    db_session.flush()

    tracking = ShipmentVesselTracking(
        tracking_code="TRK-EXP-2026-001",
        import_file_id=imp.import_file_id,
        booking_id=booking.booking_id,
        vessel_id=vessel.vessel_id,
        pol_port_code="CNSHA",
        pol_port_name="Shanghai Port",
        pod_port_code="EGALY",
        pod_port_name="Alexandria Port",
        iso_type="40HC",
        last_follow_up_at=datetime.now(timezone.utc) - timedelta(hours=12),
        current_location_status="Red Sea Transit",
        equipment_handling_facility="Sokhna Terminal",
        latest_move="Vessel in Transit",
        is_active=True,
    )
    db_session.add(tracking)
    db_session.flush()

    dossier = get_comprehensive_shipment_dossier_service(db_session, imp.import_file_id)

    # 1. Excel Generation
    excel_file = tmp_path / "comprehensive_dossier.xlsx"
    generate_excel_dossier(imp.import_file_id, str(excel_file), db=db_session)
    assert excel_file.exists()
    assert excel_file.stat().st_size > 5000

    # 2. PDF Generation
    pdf_file = tmp_path / "comprehensive_dossier.pdf"
    generate_pdf_dossier(imp.import_file_id, str(pdf_file), db=db_session)
    assert pdf_file.exists()
    assert pdf_file.stat().st_size > 2000

