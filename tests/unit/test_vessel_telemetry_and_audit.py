"""
Unit tests for Vessel Tracking Telemetry and Operational Audit Engine.
Validates:
1. 1-Click Confirm On-Schedule 72h SLA Pulse endpoint & service logic.
2. Automatic Phase 5 ShipmentUpdateLog creation upon follow-up save (zero double-entry).
3. Collision-free update_code generation and timeline audit events.
"""

from datetime import datetime, timezone, timedelta, date
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database.database import Base, get_db
from main import app
from modules.vessel_tracking.router import can_manage as vessel_can_manage
from modules.users.model import User
from modules.vessel_tracking.model import Vessel, VesselPositionLog, ShipmentVesselTracking
from modules.vessel_tracking.service import VesselTrackingService
from modules.vessel_tracking.schemas import (
    ConfirmOnScheduleRequest,
    RecordFollowUpRequest,
)
from modules.shipment_updates.model import ShipmentUpdateLog
from modules.import_files.model import ImportFile
from modules.currencies.model import Currency, ExchangeRate


@pytest.fixture
def in_memory_db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = TestingSessionLocal()

    # Seed currency and exchange rate for demurrage/tracking integrations
    usd = Currency(currency_code="USD", currency_name="US Dollar", currency_symbol="$", is_active=True)
    session.add(usd)
    session.flush()

    today = date.today()
    for d_str in ("2026-10-26", "2026-11-01", str(today)):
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


@pytest.fixture
def sample_file(in_memory_db):
    file_obj = ImportFile(
        import_file_code="IMP-2026-VTA01",
        custom_file_number="6701099881",
        company_name="Alexandria Global Trade",
        supplier_name="Bayer AG",
        owner="AhmedLogistics",
    )
    in_memory_db.add(file_obj)
    in_memory_db.commit()
    in_memory_db.refresh(file_obj)
    return file_obj


# ── 1. Confirm On-Schedule Service Tests ─────────────────────────────────────

def test_confirm_on_schedule_resets_sla_and_creates_phase5_log(in_memory_db, sample_file):
    service = VesselTrackingService(in_memory_db)

    # Initialize tracking
    service.get_or_initialize_tracking_for_file(sample_file.import_file_id, user="System")
    tracking = service.repo.get_tracking_by_file_id(sample_file.import_file_id)
    assert tracking is not None

    # Simulate past follow-up (55 hours ago -> DUE_TODAY)
    past_time = datetime.now(timezone.utc) - timedelta(hours=55)
    tracking.last_follow_up_at = past_time.replace(tzinfo=None)
    tracking.current_location_status = "Approaching Suez Canal"
    tracking.estimated_arrival = (datetime.now(timezone.utc) + timedelta(days=5)).replace(tzinfo=None)
    in_memory_db.commit()

    # Verify initial status is DUE_TODAY before pulse
    pre_resp = service._build_tracking_response(tracking)
    assert pre_resp.follow_up_sla_status == "DUE_TODAY"
    assert pre_resp.follow_up_sla_badge == "🟡"

    # Action: 1-Click Confirm On-Schedule
    start_time = datetime.now(timezone.utc).replace(tzinfo=None)
    resp = service.confirm_on_schedule(sample_file.import_file_id, user="AhmedLogistics")

    # 1. Verify SLA Reset
    assert resp.follow_up_sla_status == "UP_TO_DATE"
    assert resp.follow_up_sla_badge == "🟢"
    assert resp.hours_since_follow_up < 0.1
    assert resp.last_follow_up_at is not None
    assert resp.last_follow_up_at >= start_time - timedelta(seconds=2)
    assert resp.next_follow_up_due is not None
    expected_due = resp.last_follow_up_at + timedelta(hours=72)
    assert abs((resp.next_follow_up_due - expected_due).total_seconds()) < 1.0

    # 2. Verify Timeline Event
    assert len(resp.timeline_events) >= 1
    last_event = resp.timeline_events[-1]
    assert last_event["milestone"] == "72H_PULSE_ON_SCHEDULE"
    assert last_event["location"] == "Approaching Suez Canal"
    assert last_event["note"] == "Periodic 72h review confirmed on-schedule by user"

    # 3. Verify Phase 5 ShipmentUpdateLog created in Database
    logs = (
        in_memory_db.query(ShipmentUpdateLog)
        .filter(ShipmentUpdateLog.import_file_id == sample_file.import_file_id)
        .all()
    )
    assert len(logs) == 1
    log = logs[0]
    assert log.target_phase == "Phase 5"
    assert log.update_category == "Follow-up & Notes"
    assert log.phase_status == "Completed"
    assert log.import_file_code == sample_file.import_file_code
    assert log.created_by == "AhmedLogistics"
    assert log.alert_priority == "Normal"
    assert "Periodic 72h carrier audit" in log.note
    assert "Vessel on schedule and sailing without delay" in log.note
    assert log.update_code.startswith(f"LOG-SLA-{sample_file.import_file_id}-")
    assert log.log_date == start_time.strftime("%Y-%m-%d")


def test_confirm_on_schedule_collision_resilience(in_memory_db, sample_file):
    service = VesselTrackingService(in_memory_db)
    service.get_or_initialize_tracking_for_file(sample_file.import_file_id, user="System")

    # Trigger confirm_on_schedule twice in rapid succession (simulates immediate duplicate pulse)
    resp1 = service.confirm_on_schedule(sample_file.import_file_id, user="UserA")
    resp2 = service.confirm_on_schedule(sample_file.import_file_id, user="UserB")

    assert resp1 is not None
    assert resp2 is not None

    logs = (
        in_memory_db.query(ShipmentUpdateLog)
        .filter(ShipmentUpdateLog.import_file_id == sample_file.import_file_id)
        .order_by(ShipmentUpdateLog.update_id.asc())
        .all()
    )
    assert len(logs) == 2
    assert logs[0].update_code != logs[1].update_code
    assert logs[0].created_by == "UserA"
    assert logs[1].created_by == "UserB"


def test_confirm_on_schedule_raises_for_nonexistent_file(in_memory_db):
    service = VesselTrackingService(in_memory_db)
    with pytest.raises(ValueError, match="Import file #999999 not found"):
        service.confirm_on_schedule(999999, user="System")


# ── 2. Automatic Phase 5 Log on Record Follow-up Tests ───────────────────────

def test_record_follow_up_creates_phase5_log_without_double_entry(in_memory_db, sample_file):
    service = VesselTrackingService(in_memory_db)
    service.get_or_initialize_tracking_for_file(sample_file.import_file_id, user="System")

    # Record follow-up with detailed moves & remarks
    new_eta = datetime(2026, 11, 28, 16, 0, 0, tzinfo=timezone.utc)
    req = RecordFollowUpRequest(
        import_file_id=sample_file.import_file_id,
        current_location_status="Transshipment Intermediate Port",
        equipment_handling_facility="Marsaxlokk Terminal, Malta",
        latest_move="MALTA FEEDER TRANSSHIPMENT",
        iso_type="40ft High Cube",
        remarks="Feedering connection confirmed on schedule with Maersk agent.",
        new_eta=new_eta,
    )

    resp = service.record_follow_up(req, user="LogisticsCoordinator")

    # 1. Verify tracking fields updated
    assert resp.current_location_status == "Transshipment Intermediate Port"
    assert resp.equipment_handling_facility == "Marsaxlokk Terminal, Malta"
    assert resp.latest_move == "MALTA FEEDER TRANSSHIPMENT"
    assert resp.follow_up_sla_status == "UP_TO_DATE"
    assert resp.follow_up_sla_badge == "🟢"

    # 2. Verify automatic Phase 5 ShipmentUpdateLog created
    logs = (
        in_memory_db.query(ShipmentUpdateLog)
        .filter(ShipmentUpdateLog.import_file_id == sample_file.import_file_id)
        .all()
    )
    assert len(logs) == 1
    log = logs[0]
    assert log.target_phase == "Phase 5"
    assert log.update_category == "Follow-up & Notes"
    assert log.phase_status == "Completed"
    assert log.import_file_code == sample_file.import_file_code
    assert log.created_by == "LogisticsCoordinator"
    assert "Periodic 72h follow-up" in log.note
    assert "Transshipment Intermediate Port" in log.note
    assert "Marsaxlokk Terminal, Malta" in log.note
    assert "Remarks: Feedering connection confirmed on schedule with Maersk agent." in log.note
    assert log.update_code.startswith(f"LOG-FOL-{sample_file.import_file_id}-")


# ── 3. FastAPI API Router Integration Tests ──────────────────────────────────

def test_confirm_on_schedule_api_router(in_memory_db, sample_file):
    def override_get_db():
        try:
            yield in_memory_db
        finally:
            pass

    mock_user = User(
        user_id=1,
        username="dispatcher_user",
        email="dispatcher@sorour.com",
        full_name="Dispatcher Kamal",
        role="LOGISTICS_OPERATOR",
        is_active=True,
    )

    def override_get_current_user():
        return mock_user

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[vessel_can_manage] = override_get_current_user

    client = TestClient(app, raise_server_exceptions=False)

    try:
        # First ensure tracking exists
        service = VesselTrackingService(in_memory_db)
        service.get_or_initialize_tracking_for_file(sample_file.import_file_id, user="System")

        # Call POST /api/v1/vessel-tracking/confirm-on-schedule
        payload = {"import_file_id": sample_file.import_file_id}
        res = client.post("/api/v1/vessel-tracking/confirm-on-schedule", json=payload)
        assert res.status_code == 200
        data = res.json()
        assert data["import_file_id"] == sample_file.import_file_id
        assert data["follow_up_sla_status"] == "UP_TO_DATE"
        assert data["follow_up_sla_badge"] == "🟢"

        # Check DB log created with current_user username
        log = (
            in_memory_db.query(ShipmentUpdateLog)
            .filter(ShipmentUpdateLog.import_file_id == sample_file.import_file_id)
            .first()
        )
        assert log is not None
        assert log.created_by == "dispatcher_user"
        assert log.target_phase == "Phase 5"

        # Nonexistent file returns 404
        err_res = client.post("/api/v1/vessel-tracking/confirm-on-schedule", json={"import_file_id": 999999})
        assert err_res.status_code == 404
        assert "not found" in err_res.json()["detail"].lower()

    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(vessel_can_manage, None)
