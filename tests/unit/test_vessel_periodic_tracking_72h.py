"""
Unit tests for Vessel Periodic Tracking (72-Hour SLA Review Cycle, Carrier Deep Links,
Container Track & Trace Timeline, and Egyptian Site Delivery Formula).
"""

from datetime import datetime, timezone, timedelta, date
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from database.database import Base
from main import app
from modules.vessel_tracking.model import Vessel, VesselPositionLog, ShipmentVesselTracking
from modules.vessel_tracking.service import (
    VesselTrackingService,
    compute_72h_sla_status,
    generate_carrier_deep_link,
    calculate_site_delivery_arrival,
    TOTAL_SITE_BUFFER_DAYS,
    BANK_FORM4_DAYS,
    CUSTOMS_CLEARANCE_DAYS,
    INLAND_TRANSPORT_DAYS,
)
from modules.vessel_tracking.schemas import RecordFollowUpRequest, VesselArrivalConfirmRequest
from modules.import_files.model import ImportFile
from modules.freight_booking.model import ShipmentBooking
from modules.demurrage_detention.model import DemurrageTracking
from modules.smart_tasks.model import SmartTask
from modules.notifications.model import SystemNotification
from modules.currencies.model import Currency, ExchangeRate


@pytest.fixture
def in_memory_db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()

    # Seed USD currency and exchange rates
    usd = Currency(currency_code="USD", currency_name="US Dollar", currency_symbol="$", is_active=True)
    session.add(usd)
    session.flush()
    for d_str in ("2026-10-26", "2026-10-31", str(date.today())):
        y, m, d = [int(x) for x in d_str.split("-")]
        rate_obj = ExchangeRate(
            currency_id=usd.currency_id,
            commercial_rate=48.5,
            customs_rate=48.5,
            effective_date=date(y, m, d),
            is_active=True,
        )
        session.add(rate_obj)
    session.commit()
    yield session
    session.close()


# ── 1. 72-Hour SLA Status Transitions ──────────────────────────────────────────

def test_72h_sla_status_transitions():
    now = datetime(2026, 11, 10, 12, 0, 0, tzinfo=timezone.utc)

    # A) None -> OVERDUE (🔴)
    status, badge, hours = compute_72h_sla_status(None, now=now)
    assert status == "OVERDUE"
    assert badge == "🔴"
    assert hours == float("inf")

    # B) Fresh follow-up (10 hours ago) -> UP_TO_DATE (🟢)
    ten_hrs_ago = now - timedelta(hours=10)
    status, badge, hours = compute_72h_sla_status(ten_hrs_ago, now=now)
    assert status == "UP_TO_DATE"
    assert badge == "🟢"
    assert hours == 10.0

    # C) Just under 48 hours (47.9 hours) -> UP_TO_DATE (🟢)
    status, badge, hours = compute_72h_sla_status(now - timedelta(hours=47.9), now=now)
    assert status == "UP_TO_DATE"
    assert badge == "🟢"
    assert hours == 47.9

    # D) Exactly 48.0 hours -> DUE_TODAY (🟡)
    status, badge, hours = compute_72h_sla_status(now - timedelta(hours=48.0), now=now)
    assert status == "DUE_TODAY"
    assert badge == "🟡"
    assert hours == 48.0

    # E) Mid-window (60 hours) -> DUE_TODAY (🟡)
    status, badge, hours = compute_72h_sla_status(now - timedelta(hours=60), now=now)
    assert status == "DUE_TODAY"
    assert badge == "🟡"
    assert hours == 60.0

    # F) Exactly 72.0 hours -> DUE_TODAY (🟡)
    status, badge, hours = compute_72h_sla_status(now - timedelta(hours=72.0), now=now)
    assert status == "DUE_TODAY"
    assert badge == "🟡"
    assert hours == 72.0

    # G) Past 72 hours (72.5 hours) -> OVERDUE (🔴)
    status, badge, hours = compute_72h_sla_status(now - timedelta(hours=72.5), now=now)
    assert status == "OVERDUE"
    assert badge == "🔴"
    assert hours == 72.5

    # H) Highly overdue (96 hours) -> OVERDUE (🔴)
    status, badge, hours = compute_72h_sla_status(now - timedelta(hours=96.0), now=now)
    assert status == "OVERDUE"
    assert badge == "🔴"
    assert hours == 96.0


# ── 2. Carrier Deep Links Generation ──────────────────────────────────────────

def test_carrier_deep_links_generation():
    ref = "MSKU1234567"

    # Maersk
    link_maersk = generate_carrier_deep_link("Maersk", ref)
    assert link_maersk == f"https://www.maersk.com/tracking/{ref}"

    link_maersk_line = generate_carrier_deep_link("Maersk Line", ref)
    assert link_maersk_line == f"https://www.maersk.com/tracking/{ref}"

    # MSC
    link_msc = generate_carrier_deep_link("MSC", ref)
    assert link_msc == f"https://www.msc.com/en/track-a-shipment?trackingNumber={ref}"

    link_msc_full = generate_carrier_deep_link("Mediterranean Shipping Company", ref)
    assert link_msc_full == f"https://www.msc.com/en/track-a-shipment?trackingNumber={ref}"

    # CMA CGM
    link_cma = generate_carrier_deep_link("CMA CGM", ref)
    assert link_cma == f"https://www.cma-cgm.com/ebusiness/tracking/search?SearchBy=BL&Reference={ref}"

    # Hapag-Lloyd
    link_hapag = generate_carrier_deep_link("Hapag-Lloyd", ref)
    assert link_hapag == f"https://www.hapag-lloyd.com/en/online-business/track/track-by-booking-solution.html?blno={ref}"

    # ONE (Ocean Network Express)
    link_one = generate_carrier_deep_link("ONE", ref)
    assert link_one == f"https://ecomm.one-line.com/one-ecom/manage-shipment/cargo-tracking?query={ref}"

    link_one_line = generate_carrier_deep_link("ONE Line", ref)
    assert link_one_line == f"https://ecomm.one-line.com/one-ecom/manage-shipment/cargo-tracking?query={ref}"

    # COSCO
    link_cosco = generate_carrier_deep_link("COSCO", ref)
    assert link_cosco == f"https://elines.coscoshipping.com/ebusiness/cargoTracking?trackingType=BL&number={ref}"

    # Evergreen
    link_evergreen = generate_carrier_deep_link("Evergreen", ref)
    assert link_evergreen == f"https://ct.shipmentlink.com/servlet/TTrnS_Seach?ct_no={ref}"

    # Generic Fallback
    link_unknown = generate_carrier_deep_link("Yang Ming", ref)
    assert "google.com/search?q=" in link_unknown
    assert "Yang%20Ming" in link_unknown

    # Missing Ref -> None
    assert generate_carrier_deep_link("Maersk", None) is None
    assert generate_carrier_deep_link("Maersk", "") is None


# ── 3. Site Delivery Calculation Engine (+13 Days) ───────────────────────────

def test_site_delivery_calculation_and_breakdown():
    # Base POD ETA
    pod_eta = datetime(2026, 11, 10, 8, 30, 0)
    site_arrival, breakdown = calculate_site_delivery_arrival(pod_eta)

    # 10 Nov + 13 days = 23 Nov
    expected_site_arrival = datetime(2026, 11, 23, 8, 30, 0)
    assert site_arrival == expected_site_arrival

    # Verify breakdown components
    assert breakdown["bank_form4_days"] == 5
    assert breakdown["customs_clearance_days"] == 7
    assert breakdown["inland_transport_days"] == 1
    assert breakdown["total_buffer_days"] == 13
    assert TOTAL_SITE_BUFFER_DAYS == 13
    assert BANK_FORM4_DAYS + CUSTOMS_CLEARANCE_DAYS + INLAND_TRANSPORT_DAYS == TOTAL_SITE_BUFFER_DAYS

    # Edge cases
    assert calculate_site_delivery_arrival(None)[0] is None


# ── 4. Record Follow-Up Service Action & SLA Timeline ─────────────────────────

def test_record_follow_up_service_action(in_memory_db):
    service = VesselTrackingService(in_memory_db)

    file_obj = ImportFile(
        import_file_code="IMP-2026-FOL01",
        company_name="Delta Electric Imports",
        supplier_name="Siemens AG",
        owner="Ahmed",
    )
    in_memory_db.add(file_obj)
    in_memory_db.commit()

    # Initialize tracking
    init_res = service.get_or_initialize_tracking_for_file(file_obj.import_file_id)
    assert init_res is not None
    assert init_res.follow_up_sla_status == "UP_TO_DATE"
    assert init_res.follow_up_sla_badge == "🟢"

    # Simulate follow-up submission
    new_eta = datetime(2026, 11, 25, 14, 0, 0, tzinfo=timezone.utc)
    req = RecordFollowUpRequest(
        import_file_id=file_obj.import_file_id,
        current_location_status="Transshipment Intermediate Port",
        equipment_handling_facility="Dekheila Container Terminal",
        latest_move="ANTWERP, BE",
        iso_type="40' HIGH CUBE",
        remarks="Customs pre-clearance documents received and verified with broker.",
        new_eta=new_eta,
        timeline_event={
            "date": "2026-11-09 14:00:00",
            "location": "Antwerp Terminal",
            "description": "Container loaded on feeder vessel for Alexandria transit",
            "vessel_voyage": "V.042W",
            "handling_facility": "Mpet Deurganck Terminal",
        },
    )

    res = service.record_follow_up(req, user="LogisticsManager")

    # Assert SLA updated
    assert res.follow_up_sla_status == "UP_TO_DATE"
    assert res.follow_up_sla_badge == "🟢"
    assert res.hours_since_follow_up < 1.0
    assert res.next_follow_up_due is not None
    assert res.next_follow_up_due > res.last_follow_up_at

    # Assert Status & Moves
    assert res.current_location_status == "Transshipment Intermediate Port"
    assert res.equipment_handling_facility == "Dekheila Container Terminal"
    assert res.latest_move == "ANTWERP, BE"
    assert res.iso_type == "40' HIGH CUBE"
    assert "verified with broker" in res.notes

    # Assert ETA & Site Arrival
    assert res.estimated_arrival == new_eta.replace(tzinfo=None)
    expected_site = new_eta.replace(tzinfo=None) + timedelta(days=13)
    assert res.estimated_site_arrival == expected_site
    assert res.site_delivery_breakdown is not None
    assert res.site_delivery_breakdown.total_buffer_days == 13

    # Assert Timeline Events
    assert len(res.timeline_events) >= 1
    last_event = res.timeline_events[-1]
    assert last_event["location"] == "Antwerp Terminal"
    assert last_event["description"] == "Container loaded on feeder vessel for Alexandria transit"

    # Assert Early Warning Notification was created
    notif = (
        in_memory_db.query(SystemNotification)
        .filter(SystemNotification.entity_id == file_obj.import_file_id)
        .first()
    )
    assert notif is not None
    assert "Site Delivery" in notif.title
    assert "LOG_SITE_DELIVERY_ETA_CHANGED" == notif.msg_code


# ── 5. Confirm Arrival Action & Demurrage / Financial Task ─────────────────────

def test_confirm_arrival_triggers_demurrage_and_financial_task(in_memory_db):
    service = VesselTrackingService(in_memory_db)

    file_obj = ImportFile(
        import_file_code="IMP-2026-CONFIRM01",
        company_name="Alexandria Metal Works",
        supplier_name="Baosteel Group",
        owner="Mostafa",
    )
    in_memory_db.add(file_obj)
    in_memory_db.commit()

    service.get_or_initialize_tracking_for_file(file_obj.import_file_id)

    arrival_dt = datetime(2026, 11, 5, 10, 0, 0, tzinfo=timezone.utc)
    res = service.confirm_vessel_port_arrival(
        import_file_id=file_obj.import_file_id,
        actual_arrival_date=arrival_dt,
        user="PortOfficer",
    )

    # 1. Milestone & Location
    assert res.tracking_milestone == "In Port / Berthed"
    assert res.current_location_status == "Berthed at Quay"
    assert res.voyage_progress_pct == 100.0

    # 2. SLA Timestamps
    assert res.last_follow_up_at is not None
    assert res.follow_up_sla_status == "UP_TO_DATE"
    assert res.follow_up_sla_badge == "🟢"

    # 3. Demurrage Free Time Clock Triggered
    assert res.demurrage_clock_started is True
    assert res.demurrage_discharge_date == arrival_dt.date().strftime("%Y-%m-%d")

    dem = (
        in_memory_db.query(DemurrageTracking)
        .filter(DemurrageTracking.import_file_id == file_obj.import_file_id)
        .first()
    )
    assert dem is not None
    assert dem.discharge_date == arrival_dt.date()
    assert dem.status == "Free Time Active"

    # 4. Financial SmartTask created for Delivery Order Fees
    financial_task = (
        in_memory_db.query(SmartTask)
        .filter(
            SmartTask.import_file_id == file_obj.import_file_id,
            SmartTask.task_type == "Financial / Settlement",
        )
        .first()
    )
    assert financial_task is not None
    assert financial_task.msg_code == "LOG_TASK_DELIVERY_ORDER"
    assert "Pay Delivery Order & Port Charges" in financial_task.title
    assert financial_task.priority == "Critical"

    # 5. Timeline Event Appended
    assert any("berthed" in ev.get("description", "").lower() for ev in res.timeline_events)


# ── 6. FastAPI Endpoints Integration ──────────────────────────────────────────

def test_record_followup_and_confirm_arrival_api():
    client = TestClient(app)

    # Test record follow-up endpoint
    followup_payload = {
        "import_file_id": 1,
        "current_location_status": "Outer Anchorage",
        "equipment_handling_facility": "Alexandria Container Terminal",
        "latest_move": "ALEXANDRIA ANCHORAGE",
        "remarks": "Vessel awaiting berth assignment",
        "new_eta": "2026-11-15T08:00:00",
        "timeline_event": {
            "date": "2026-11-09 16:00:00",
            "location": "Alexandria Anchorage",
            "description": "Vessel dropped anchor in outer roadstead",
        },
    }
    f_resp = client.post("/api/v1/vessel-tracking/record-followup", json=followup_payload)
    assert f_resp.status_code in (200, 404)
    if f_resp.status_code == 200:
        f_data = f_resp.json()
        assert f_data["current_location_status"] == "Outer Anchorage"
        assert f_data["follow_up_sla_status"] == "UP_TO_DATE"
        assert f_data["follow_up_sla_badge"] == "🟢"
        assert f_data["site_delivery_breakdown"]["total_buffer_days"] == 13

    # Test confirm arrival via POST /confirm-arrival with body
    body_payload = {
        "import_file_id": 1,
        "actual_arrival_date": "2026-11-10T09:00:00",
        "notes": "Berth confirmed by port authority",
    }
    c_resp = client.post("/api/v1/vessel-tracking/confirm-arrival", json=body_payload)
    assert c_resp.status_code in (200, 404)
    if c_resp.status_code == 200:
        c_data = c_resp.json()
        assert c_data["tracking_milestone"] == "In Port / Berthed"
        assert c_data["current_location_status"] == "Berthed at Quay"

    # Validation error if import_file_id omitted in body
    err_resp = client.post("/api/v1/vessel-tracking/confirm-arrival", json={})
    assert err_resp.status_code == 422
