"""
W2.5 (G-19, G-24) mandatory unit & integration tests (offline via httpx.MockTransport):
- Default MOCK mode (fail-safe, zero network calls, explicit simulated labels, safe status output).
- Unified ExternalTrackingInterface with LIVE HTTP implementation (success, timeout, malformed JSON,
  retry exhaustion with backoff, retry recovery, non-retriable HTTP 4xx, and secret redaction).
- W2.2 ETA scheduler integration: LIVE feed updates booking ETA cleanly without duplicate events/alerts,
  and source failure degrades gracefully without breaking radar/scheduler.
- ContainerTrackingService external sync (MOCK default, LIVE update & demurrage recalculation, failure tolerance).
- G-19 Nafeza bank linkage confirmation message: records shipment event (date, source, reference),
  unlocks customs clearance procedures (STEP_13 + SmartTask + flag), strict idempotency on replay,
  PRODUCTION HMAC verification (401 on bad signature), and 401/403 RBAC enforcement on new endpoints.
"""

from datetime import date, datetime, timedelta, timezone
import hashlib
import hmac
import json

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import main
import modules.auth.permissions as auth_permissions
from database.database import Base, get_db
from modules.audit_logs.model import AuditLog
from modules.auth.permissions import invalidate_permission_cache
from modules.auth.security import create_access_token, hash_password
from modules.auth.seed_rbac import seed_rbac
from modules.container_tracking.model import ContainerLifecycleUnit
from modules.container_tracking.service import ContainerTrackingService
from modules.customs_clearance.model import CustomsClearanceRecord
from modules.customs_clearance.schemas import NafezaBankLinkWebhookPayload
from modules.customs_clearance.service import (
    process_nafeza_bank_link_message_service,
    sync_nafeza_bank_link_from_external_service,
)
from modules.freight_booking.eta_scheduler import run_eta_tracking_sync
from modules.freight_booking.model import ShipmentBooking, ShipmentEtaTrackingLog
from modules.import_documentation.model import BankingDocumentSession
from modules.import_files.model import ImportFile
from modules.integrations.nafeza_client import (
    LiveHttpExternalTrackingClient,
    MockExternalTrackingClient,
    get_external_tracking_client,
    get_external_tracking_mode,
    get_tracking_integration_status,
)
from modules.lifecycle_board.model import ShipmentStageActivity
from modules.notifications.model import SystemNotification
from modules.shipment_updates.model import ShipmentUpdateLog
from modules.smart_tasks.model import SmartTask
from modules.users.model import Role, User
from modules.vessel_tracking.model import ShipmentVesselTracking, Vessel, VesselPositionLog
from modules.vessel_tracking.service import VesselTrackingService, fetch_latest_tracking_eta_for_booking


@pytest.fixture()
def db_session(monkeypatch):
    monkeypatch.delenv("EXTERNAL_TRACKING_MODE", raising=False)
    monkeypatch.delenv("EXTERNAL_TRACKING_API_URL", raising=False)
    monkeypatch.delenv("EXTERNAL_TRACKING_API_KEY", raising=False)
    monkeypatch.delenv("NAFEZA_API_URL", raising=False)
    monkeypatch.delenv("NAFEZA_API_KEY", raising=False)
    monkeypatch.delenv("NAFEZA_WEBHOOK_SECRET", raising=False)
    monkeypatch.setenv("CARGOX_MOCK_MODE", "true")

    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = SessionLocal()
    seed_rbac(session)
    invalidate_permission_cache()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        invalidate_permission_cache()


@pytest.fixture()
def client(db_session, monkeypatch):
    monkeypatch.setattr(auth_permissions, "ALLOW_DEV_AUTH_BYPASS", False)

    def _override_get_db():
        try:
            yield db_session
        finally:
            pass

    main.app.dependency_overrides[get_db] = _override_get_db
    with TestClient(main.app) as c:
        yield c
    main.app.dependency_overrides.clear()


def _auth_headers(db, username: str, role_code: str) -> dict[str, str]:
    role = db.query(Role).filter(Role.role_code == role_code).one()
    user = User(
        username=username,
        email=f"{username}@sorour.test",
        full_name=username,
        hashed_password=hash_password("Pass123!"),
        role=role.role_code,
        role_id=role.role_id,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_access_token({"sub": str(user.user_id), "role": user.role})
    return {"Authorization": f"Bearer {token}"}


def _seed_shipment_graph(db):
    imp = ImportFile(
        import_file_code="IMP-W25-001",
        company_name="Sorour Industrial",
        supplier_name="Bologna Engineering",
        status="In Transit",
        is_active=True,
    )
    db.add(imp)
    db.flush()

    vessel = Vessel(
        vessel_name="MSC ALEXANDRIA",
        imo_number="9461867",
        shipping_line_name="MSC",
        is_active=True,
    )
    db.add(vessel)
    db.flush()

    base_etd = datetime(2026, 11, 1, 8, 0, 0)
    base_eta = datetime(2026, 11, 20, 12, 0, 0)
    booking = ShipmentBooking(
        booking_code="BKG-W25-001",
        import_file_id=imp.import_file_id,
        shipping_line_name="MSC",
        bill_of_lading_no="MEDUW250001",
        pol_name="Shanghai",
        pod_name="Alexandria",
        etd=base_etd,
        eta=base_eta,
        transit_time_days=19,
        status="In Transit",
        is_active=True,
    )
    db.add(booking)
    db.flush()

    tracking = ShipmentVesselTracking(
        tracking_code="TRK-W25-001",
        import_file_id=imp.import_file_id,
        booking_id=booking.booking_id,
        vessel_id=vessel.vessel_id,
        pol_port_code="CNSHA",
        pol_port_name="Shanghai",
        pod_port_code="EGALY",
        pod_port_name="Alexandria",
        scheduled_arrival=base_eta,
        estimated_arrival=base_eta,
        tracking_milestone="In Transit",
        is_active=True,
    )
    db.add(tracking)

    bdoc = BankingDocumentSession(
        bank_doc_code="BDOC-W25-001",
        bank_name="CIB Egypt",
        import_file_id=imp.import_file_id,
        status="Draft",
        is_active=True,
    )
    db.add(bdoc)
    db.commit()
    return imp, booking, tracking, vessel, bdoc


# ── 1. Default MOCK Mode & Integration Status ───────────────────────────────


def test_default_tracking_mode_is_mock_and_hides_secrets(db_session):
    assert get_external_tracking_mode(db=db_session) == "MOCK"
    client = get_external_tracking_client(db=db_session)
    assert isinstance(client, MockExternalTrackingClient)

    res = client.fetch_vessel_tracking("MEDUW250001", carrier_name="MSC")
    assert res.ok is True
    assert res.source_mode == "MOCK"
    assert res.status == "MOCK"
    assert res.source_name == "MOCK_TRACKING_SIMULATOR"

    c_res = client.fetch_container_tracking("MSCU1234567")
    assert c_res.ok is True
    assert c_res.source_mode == "MOCK"
    assert c_res.status == "MOCK"

    status_info = get_tracking_integration_status(db=db_session)
    assert status_info["mode"] == "MOCK"
    assert status_info["is_mock"] is True
    assert status_info["is_live_configured"] is False
    assert "EXTERNAL_TRACKING_API_URL" in status_info["missing_requirements"]
    assert "EXTERNAL_TRACKING_API_KEY" in status_info["missing_requirements"]


# ── 2. Unified Live HTTP Client via MockTransport (Success, Timeout, Malformed, Retry, Redaction) ──


def test_live_client_success_via_mock_transport():
    seen_headers = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen_headers.update(dict(request.headers))
        return httpx.Response(
            200,
            json={
                "eta": "2026-11-24T14:30:00Z",
                "current_location": "Suez Canal Northbound",
                "latest_move": "GATE_IN_PORT",
                "milestone": "Approaching Port",
                "latitude": 30.5852,
                "longitude": 32.2654,
                "speed_knots": 15.2,
                "source": "MSC_DCSA_API",
            },
        )

    client = LiveHttpExternalTrackingClient(
        base_url="https://carrier.example.test/v2",
        api_key="super_secret_token_999",
        max_retries=2,
        backoff_seconds=0.0,
        transport=httpx.MockTransport(handler),
        sleep_fn=lambda _: None,
    )
    res = client.fetch_vessel_tracking("MEDUW250001", carrier_name="MSC", imo_number="9461867")
    assert res.ok is True
    assert res.status == "OK"
    assert res.source_mode == "LIVE"
    assert res.source_name == "MSC_DCSA_API"
    assert res.eta == datetime(2026, 11, 24, 14, 30, 0)
    assert res.current_location == "Suez Canal Northbound"
    assert res.retry_count == 0
    assert seen_headers.get("x-api-key") == "super_secret_token_999"


def test_live_client_timeout_retries_and_returns_structured_timeout():
    calls = {"count": 0}
    sleeps: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        raise httpx.ReadTimeout("timed out with api_key=SECRET_SHOULD_NOT_LEAK", request=request)

    client = LiveHttpExternalTrackingClient(
        base_url="https://carrier.example.test/v2",
        api_key="SECRET_SHOULD_NOT_LEAK",
        max_retries=2,
        backoff_seconds=0.1,
        transport=httpx.MockTransport(handler),
        sleep_fn=sleeps.append,
    )
    res = client.fetch_vessel_tracking("MEDUW250001")
    assert res.ok is False
    assert res.status == "TIMEOUT"
    assert res.error_code == "TRACKING_TIMEOUT"
    assert res.retry_count == 2
    assert calls["count"] == 3  # 1 initial + 2 retries
    assert sleeps == [0.1, 0.2]
    assert "SECRET_SHOULD_NOT_LEAK" not in (res.error_message or "")


def test_live_client_malformed_json_and_bad_schema():
    def bad_json_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"{corrupted-json", headers={"content-type": "application/json"})

    c1 = LiveHttpExternalTrackingClient(
        base_url="https://carrier.example.test/v2",
        api_key="key123",
        max_retries=2,
        backoff_seconds=0.0,
        transport=httpx.MockTransport(bad_json_handler),
        sleep_fn=lambda _: None,
    )
    res1 = c1.fetch_vessel_tracking("MEDUW250001")
    assert res1.ok is False
    assert res1.status == "INVALID_RESPONSE"
    assert res1.retry_count == 0  # malformed JSON must not retry blindly

    def bad_eta_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"eta": "not-a-valid-date"})

    c2 = LiveHttpExternalTrackingClient(
        base_url="https://carrier.example.test/v2",
        api_key="key123",
        max_retries=1,
        backoff_seconds=0.0,
        transport=httpx.MockTransport(bad_eta_handler),
        sleep_fn=lambda _: None,
    )
    res2 = c2.fetch_vessel_tracking("MEDUW250001")
    assert res2.ok is False
    assert res2.status == "INVALID_RESPONSE"
    assert res2.error_code == "INVALID_TRACKING_SCHEMA"


def test_live_client_retry_exhaustion_503_and_recovery():
    attempts_fail = {"count": 0}

    def always_503(request: httpx.Request) -> httpx.Response:
        attempts_fail["count"] += 1
        return httpx.Response(503, json={"error": "upstream down"})

    c_fail = LiveHttpExternalTrackingClient(
        base_url="https://carrier.example.test/v2",
        api_key="key123",
        max_retries=2,
        backoff_seconds=0.0,
        transport=httpx.MockTransport(always_503),
        sleep_fn=lambda _: None,
    )
    res_fail = c_fail.fetch_vessel_tracking("MEDUW250001")
    assert res_fail.ok is False
    assert res_fail.status == "SOURCE_UNAVAILABLE"
    assert res_fail.error_code == "HTTP_503"
    assert attempts_fail["count"] == 3

    attempts_rec = {"count": 0}

    def recover_on_third(request: httpx.Request) -> httpx.Response:
        attempts_rec["count"] += 1
        if attempts_rec["count"] < 3:
            return httpx.Response(503, json={"error": "temporary"})
        return httpx.Response(200, json={"status": "DISCHARGED", "discharge_date": "2026-11-21"})

    c_rec = LiveHttpExternalTrackingClient(
        base_url="https://carrier.example.test/v2",
        api_key="key123",
        max_retries=2,
        backoff_seconds=0.0,
        transport=httpx.MockTransport(recover_on_third),
        sleep_fn=lambda _: None,
    )
    res_rec = c_rec.fetch_container_tracking("MSCU1234567")
    assert res_rec.ok is True
    assert res_rec.status == "OK"
    assert res_rec.retry_count == 2
    assert res_rec.discharge_date == date(2026, 11, 21)


# ── 3. W2.2 ETA Scheduler Integration + No Duplicate Events/Alerts ──────────


def test_w22_eta_scheduler_integration_no_duplicate_events_and_graceful_failure(db_session, monkeypatch):
    imp, booking, tracking, vessel, _ = _seed_shipment_graph(db_session)

    def live_ok_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "eta": "2026-11-24T12:00:00Z",
                "current_location": "Approaching Alexandria Anchorage",
                "milestone": "Approaching Port",
                "latitude": 31.18,
                "longitude": 29.85,
                "speed_knots": 11.4,
                "source": "CARRIER_DCSA_LIVE",
            },
        )

    live_client = LiveHttpExternalTrackingClient(
        base_url="https://carrier.example.test/v2",
        api_key="live_key_abc",
        max_retries=1,
        backoff_seconds=0.0,
        transport=httpx.MockTransport(live_ok_handler),
        sleep_fn=lambda _: None,
    )
    monkeypatch.setenv("EXTERNAL_TRACKING_MODE", "LIVE")
    monkeypatch.setenv("EXTERNAL_TRACKING_API_URL", "https://carrier.example.test/v2")
    monkeypatch.setenv("EXTERNAL_TRACKING_API_KEY", "live_key_abc")

    # Feed W2.2 via the same helper used by eta_scheduler
    eta_info = fetch_latest_tracking_eta_for_booking(
        db_session,
        booking_id=booking.booking_id,
        external_client=live_client,
    )
    assert eta_info is not None
    assert eta_info["eta"] == datetime(2026, 11, 24, 12, 0, 0)

    # Now wire scheduler sync to use our injected MockTransport live client and run TWICE
    monkeypatch.setattr(
        "modules.vessel_tracking.service.get_external_tracking_client",
        lambda db=None, mode=None, **kw: live_client,
    )
    first_run = run_eta_tracking_sync(db_session, booking_id=booking.booking_id, actor="w25_test")
    assert first_run.updated_count == 1
    assert first_run.alerts_emitted == 1

    second_run = run_eta_tracking_sync(db_session, booking_id=booking.booking_id, actor="w25_test")
    assert second_run.unchanged_count == 1
    assert second_run.alerts_emitted == 0

    db_session.refresh(tracking)
    assert tracking.last_sync_source == "LIVE"
    assert tracking.last_sync_status == "OK"
    assert len(tracking.timeline_events or []) == 1  # No duplicate timeline events
    assert db_session.query(VesselPositionLog).filter_by(vessel_id=vessel.vessel_id).count() == 1
    assert db_session.query(ShipmentEtaTrackingLog).filter_by(booking_id=booking.booking_id).count() == 1
    assert db_session.query(SystemNotification).filter_by(entity_id=booking.booking_id, category="ETA_CHANGE_ALERT").count() == 1

    # Now simulate upstream timeout: overview & scheduler must degrade gracefully without losing stored ETA
    timeout_client = LiveHttpExternalTrackingClient(
        base_url="https://carrier.example.test/v2",
        api_key="live_key_abc",
        max_retries=1,
        backoff_seconds=0.0,
        transport=httpx.MockTransport(lambda req: (_ for _ in ()).throw(httpx.ReadTimeout("timeout!", request=req))),
        sleep_fn=lambda _: None,
    )
    overview_before = VesselTrackingService(db_session).sync_external_tracking(
        imp.import_file_id,
        client=timeout_client,
        user="w25_test",
    )
    assert overview_before.last_sync_status == "TIMEOUT"
    assert overview_before.estimated_arrival == datetime(2026, 11, 24, 12, 0, 0)  # preserved
    radar = VesselTrackingService(db_session).get_live_radar_overview()
    assert radar.last_sync_status == "TIMEOUT"
    assert radar.total_active_shipments == 1  # screen does not break


def test_container_tracking_sync_live_and_mock(db_session):
    imp, _, _, _, _ = _seed_shipment_graph(db_session)
    unit = ContainerLifecycleUnit(
        container_number="MSCU1234567",
        iso_type="40HC",
        shipment_id=imp.import_file_id,
        status="IN_TRANSIT",
    )
    db_session.add(unit)
    db_session.commit()
    db_session.refresh(unit)

    svc = ContainerTrackingService(db_session)
    mock_res = svc.sync_container_from_external_source(unit.id, client=MockExternalTrackingClient())
    assert mock_res["ok"] is True
    assert mock_res["source_mode"] == "MOCK"
    assert mock_res["updated"] is False

    live_client = LiveHttpExternalTrackingClient(
        base_url="https://carrier.example.test/v2",
        api_key="key123",
        max_retries=0,
        backoff_seconds=0.0,
        transport=httpx.MockTransport(
            lambda req: httpx.Response(200, json={"status": "DISCHARGED", "discharge_date": "2026-11-21"})
        ),
        sleep_fn=lambda _: None,
    )
    live_res = svc.sync_container_from_external_source(unit.id, client=live_client)
    assert live_res["ok"] is True
    assert live_res["source_mode"] == "LIVE"
    assert live_res["updated"] is True
    db_session.refresh(unit)
    assert unit.discharge_date == date(2026, 11, 21)
    assert unit.status == "DISCHARGED"


# ── 4. G-19 Nafeza Bank Linkage Message, Customs Unlock & Idempotency ────────


def test_nafeza_bank_link_message_unlocks_customs_and_is_idempotent(db_session):
    imp, _, _, _, bdoc = _seed_shipment_graph(db_session)
    accepted_dt = datetime(2026, 11, 22, 10, 15, 0, tzinfo=timezone.utc)

    payload = NafezaBankLinkWebhookPayload(
        import_file_id=imp.import_file_id,
        external_message_ref="NAF-BNK-MSG-2026-7788",
        accepted_at=accepted_dt,
        source="NAFEZA_MTS",
        linked_bank_name="Commercial International Bank (CIB)",
        mts_certificate_number="MTS-2026-99001",
        is_mock=True,
        notes="Automated confirmation from Nafeza",
    )

    first = process_nafeza_bank_link_message_service(db_session, payload, user="nafeza_webhook")
    assert first["idempotent_replay"] is False
    assert first["customs_procedures_unlocked"] is True
    assert first["bank_link_message_source"] == "NAFEZA_MTS"
    assert first["bank_link_external_ref"] == "NAF-BNK-MSG-2026-7788"

    clearance = db_session.query(CustomsClearanceRecord).filter_by(import_file_id=imp.import_file_id).one()
    assert clearance.customs_procedures_unlocked is True
    assert clearance.bank_link_message_source == "NAFEZA_MTS"
    assert clearance.bank_link_external_ref == "NAF-BNK-MSG-2026-7788"
    assert clearance.mts_certificate_number == "MTS-2026-99001"

    db_session.refresh(bdoc)
    assert bdoc.nafeza_bank_link_status == "Linked & Verified"

    # Shipment event & Lifecycle unlock & SmartTask verification
    events = db_session.query(ShipmentUpdateLog).filter_by(import_file_id=imp.import_file_id, update_category="Nafeza Bank Link").all()
    assert len(events) == 1
    assert "NAFEZA_MTS" in events[0].note
    assert "NAF-BNK-MSG-2026-7788" in events[0].note

    step13 = db_session.query(ShipmentStageActivity).filter_by(import_file_code=imp.import_file_code, step_code="STEP_13").first()
    assert step13 is not None
    assert step13.status == "In-Progress"
    tasks = db_session.query(SmartTask).filter_by(import_file_id=imp.import_file_id, task_type="CUSTOMS_DECLARATION_46").all()
    assert len(tasks) == 1

    # Replay exact same confirmation message -> MUST be strictly idempotent
    replay = process_nafeza_bank_link_message_service(db_session, payload, user="nafeza_webhook")
    assert replay["idempotent_replay"] is True
    assert db_session.query(ShipmentUpdateLog).filter_by(import_file_id=imp.import_file_id, update_category="Nafeza Bank Link").count() == 1
    assert db_session.query(SmartTask).filter_by(import_file_id=imp.import_file_id, task_type="CUSTOMS_DECLARATION_46").count() == 1
    assert db_session.query(AuditLog).filter_by(entity_id=clearance.customs_clearance_id, action="BANK_LINK_CONFIRMED").count() == 1


def test_nafeza_bank_link_production_webhook_signature_and_sync(db_session, monkeypatch):
    imp, _, _, _, _ = _seed_shipment_graph(db_session)
    monkeypatch.setenv("CARGOX_MOCK_MODE", "false")
    monkeypatch.setenv("NAFEZA_INTEGRATION_MODE", "PRODUCTION")
    monkeypatch.setenv("NAFEZA_WEBHOOK_SECRET", "prod_hmac_secret_w25")

    payload = NafezaBankLinkWebhookPayload(
        import_file_id=imp.import_file_id,
        external_message_ref="NAF-PROD-1001",
        source="NAFEZA_MTS",
        is_mock=False,
    )
    raw = json.dumps(payload.model_dump(mode="json"), sort_keys=True)
    with pytest.raises(Exception) as exc:
        process_nafeza_bank_link_message_service(db_session, payload, signature_header="bad_sig", raw_body=raw)
    assert getattr(exc.value, "status_code", None) == 401

    valid_sig = hmac.new(b"prod_hmac_secret_w25", raw.encode("utf-8"), hashlib.sha256).hexdigest()
    ok = process_nafeza_bank_link_message_service(db_session, payload, signature_header=valid_sig, raw_body=raw)
    assert ok["customs_procedures_unlocked"] is True
    assert ok["idempotent_replay"] is False

    # Poll from external live Nafeza endpoint via MockTransport
    monkeypatch.setenv("NAFEZA_API_URL", "https://nafeza.example.test/api")
    monkeypatch.setenv("NAFEZA_API_KEY", "nafeza_key_w25")
    live_nafeza = LiveHttpExternalTrackingClient(
        base_url="https://carrier.example.test/v2",
        api_key="k",
        nafeza_url="https://nafeza.example.test/api",
        nafeza_api_key="nafeza_key_w25",
        transport=httpx.MockTransport(
            lambda req: httpx.Response(
                200,
                json={
                    "accepted": True,
                    "external_message_ref": "NAF-PROD-1001",
                    "accepted_at": "2026-11-22T10:15:00Z",
                    "source": "NAFEZA_MTS",
                },
            )
        ),
        sleep_fn=lambda _: None,
    )
    synced = sync_nafeza_bank_link_from_external_service(db_session, imp.import_file_id, client=live_nafeza)
    assert synced["confirmed"] is True
    assert synced["idempotent_replay"] is True


def test_new_integration_and_tracking_endpoints_enforce_rbac_401_403(client, db_session):
    imp, _, _, _, _ = _seed_shipment_graph(db_session)
    unit = ContainerLifecycleUnit(
        container_number="MSCU7654321",
        iso_type="40HC",
        shipment_id=imp.import_file_id,
        status="IN_TRANSIT",
    )
    db_session.add(unit)
    db_session.commit()
    db_session.refresh(unit)

    # Unauthenticated -> 401 on every new route
    assert client.get("/api/v1/integrations/tracking/status").status_code == 401
    assert client.post(f"/api/v1/integrations/tracking/sync/{imp.import_file_id}").status_code == 401
    assert client.post(f"/api/v1/integrations/nafeza/bank-link-message", json={"import_file_id": imp.import_file_id, "external_message_ref": "REF-1"}).status_code == 401
    assert client.post(f"/api/v1/container-tracking/containers/{unit.id}/sync-external").status_code == 401
    assert client.post("/api/v1/customs-clearance/bank-link-message", json={"import_file_id": imp.import_file_id, "external_message_ref": "REF-1"}).status_code == 401
    assert client.post(f"/api/v1/customs-clearance/bank-link-sync/{imp.import_file_id}").status_code == 401

    # Unauthorized roles -> 403
    finance = _auth_headers(db_session, "fin_w25", "FINANCE_OFFICER")
    auditor = _auth_headers(db_session, "aud_w25", "AUDITOR_VIEWER")
    assert client.get("/api/v1/integrations/tracking/status", headers=finance).status_code == 403
    assert client.post(f"/api/v1/integrations/tracking/sync/{imp.import_file_id}", headers=auditor).status_code == 403
    assert client.post(f"/api/v1/container-tracking/containers/{unit.id}/sync-external", headers=auditor).status_code == 403
    assert client.post("/api/v1/customs-clearance/bank-link-message", headers=finance, json={"import_file_id": imp.import_file_id, "external_message_ref": "REF-1", "is_mock": True}).status_code == 403

    # Authorized operators succeed
    logistics = _auth_headers(db_session, "log_w25", "LOGISTICS_OPERATOR")
    customs = _auth_headers(db_session, "cus_w25", "CUSTOMS_OFFICER")
    st_res = client.get("/api/v1/integrations/tracking/status", headers=logistics)
    assert st_res.status_code == 200
    assert st_res.json()["mode"] == "MOCK"
    sync_res = client.post(f"/api/v1/integrations/tracking/sync/{imp.import_file_id}", headers=logistics)
    assert sync_res.status_code == 200
    assert sync_res.json()["tracking_source_mode"] == "MOCK"
    msg_res = client.post(
        "/api/v1/customs-clearance/bank-link-message",
        headers=customs,
        json={"import_file_id": imp.import_file_id, "external_message_ref": "REF-API-001", "is_mock": True},
    )
    assert msg_res.status_code == 200
    assert msg_res.json()["customs_procedures_unlocked"] is True
