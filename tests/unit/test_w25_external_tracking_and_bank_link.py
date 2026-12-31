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
from modules.currencies.model import Currency
from modules.customs_clearance.model import CustomsClearanceRecord
from modules.customs_clearance.schemas import NafezaBankLinkSubmit, NafezaBankLinkWebhookPayload
from modules.customs_clearance.service import (
    process_nafeza_bank_link_message_service,
    record_bank_link_accepted_service,
    sync_nafeza_bank_link_from_external_service,
)
from modules.financial_approval.model import PaymentRequestSession
from modules.freight_booking.eta_scheduler import run_eta_tracking_sync
from modules.freight_booking.model import ShipmentBooking, ShipmentEtaTrackingLog
from modules.import_companies.model import ImportCompany
from modules.import_documentation.model import BankingDocumentSession, POPackingReconciliationSession
from modules.import_files.model import ImportFile
from modules.incoterms.model import Incoterm
from modules.integrations.nafeza_client import (
    LiveHttpExternalTrackingClient,
    MockExternalTrackingClient,
    get_external_tracking_client,
    get_external_tracking_mode,
    get_tracking_integration_status,
)
from modules.lifecycle_board.lifecycle_kanban_service import ORDERED_STEP_CODES
from modules.lifecycle_board.model import ShipmentStageActivity
from modules.notifications.model import SystemNotification
from modules.projects.model import Project
from modules.purchase_orders.model import PurchaseOrder
from modules.shipment_updates.model import ShipmentUpdateLog
from modules.smart_tasks.model import SmartTask
from modules.suppliers.model import Supplier
from modules.users.model import Permission, Role, RolePermission, User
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
    monkeypatch.delenv("NAFEZA_INTEGRATION_MODE", raising=False)
    monkeypatch.delenv("ALLOW_MOCK_BANK_LINK", raising=False)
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


def _ensure_role(db, role_code: str) -> Role:
    role = db.query(Role).filter(Role.role_code == role_code).first()
    if role is not None:
        return role
    role = Role(
        role_code=role_code,
        name_en=role_code,
        name_ar=role_code,
        description=f"Test role {role_code}",
        is_system_role=False,
        is_active=True,
    )
    db.add(role)
    db.flush()
    if role_code == "CUSTOMS_BROKER":
        for pcode in ("customs_clearance.view", "customs_clearance.update"):
            perm = db.query(Permission).filter(Permission.permission_code == pcode).one()
            db.add(RolePermission(role_id=role.role_id, permission_id=perm.permission_id))
    db.commit()
    db.refresh(role)
    invalidate_permission_cache()
    return role


def _create_user_with_role(db, username: str, role_code: str) -> User:
    role = _ensure_role(db, role_code)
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
    return user


def _auth_headers(db, username: str, role_code: str) -> dict[str, str]:
    user = _create_user_with_role(db, username, role_code)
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


def _seed_bank_link_preconditions(
    db,
    imp: ImportFile,
    *,
    po_enforced: bool = True,
    link_po: bool = True,
    po_supplier_id: int = 1,
    invoice_approved: bool = True,
    invoice_amount: float = 10000.0,
    invoice_currency: str = "USD",
    swift_exception: bool = False,
    add_swift_payment: bool = True,
    swift_ref: str | None = "SWF-W25-001",
    swift_amount: float | None = 10000.0,
    swift_date: date | None = date(2026, 11, 15),
    swift_bank: str | None = "Commercial International Bank (CIB)",
    complete_prior_steps: bool = True,
    incomplete_step: str | None = None,
):
    """Helper to seed FIX-W2.5 bank-link prerequisites (PO, approved final invoice, SWIFT details, pre-STEP_12 stages)."""
    if db.query(ImportCompany).filter_by(company_id=1).first() is None:
        db.add(
            ImportCompany(
                company_id=1,
                importer_name="Sorour Industrial",
                vat_id="100-200-300",
                registration_number="REG-W25",
                address="Cairo",
                country="Egypt",
                importer_id="IMP-CO-1",
                importer_id_expiry=date(2029, 1, 1),
                vat_id_expiry=date(2029, 1, 1),
                registration_expiry=date(2029, 1, 1),
                is_active=True,
            )
        )
    if db.query(Supplier).filter_by(supplier_id=1).first() is None:
        db.add(
            Supplier(
                supplier_id=1,
                supplier_code="SUP-W25-1",
                company_name="Bologna Engineering",
                supplier_type="Manufacturer",
                registration_type="CargoX",
                foreign_exporter_id="IT-W25-1",
                foreign_exporter_country="Italy",
                foreign_exporter_country_code="IT",
                address="Bologna",
                is_active=True,
            )
        )
    if db.query(Supplier).filter_by(supplier_id=2).first() is None:
        db.add(
            Supplier(
                supplier_id=2,
                supplier_code="SUP-W25-2",
                company_name="Other Supplier GmbH",
                supplier_type="Manufacturer",
                registration_type="CargoX",
                foreign_exporter_id="DE-W25-2",
                foreign_exporter_country="Germany",
                foreign_exporter_country_code="DE",
                address="Munich",
                is_active=True,
            )
        )
    if db.query(Incoterm).filter_by(incoterm_id=1).first() is None:
        db.add(Incoterm(incoterm_id=1, incoterm_code="CIF", incoterm_name="Cost Insurance Freight", is_active=True))
    if db.query(Currency).filter_by(currency_id=1).first() is None:
        db.add(Currency(currency_id=1, currency_code="USD", currency_name="US Dollar", currency_symbol="$", is_active=True))
    if db.query(Project).filter_by(project_id=1).first() is None:
        db.add(
            Project(
                project_id=1,
                project_code="PRJ-W25-1",
                project_name="W25 Line",
                project_owner="Ops",
                company_id=1,
                supplier_id=1,
                incoterm_id=1,
                is_active=True,
            )
        )
    db.flush()

    imp.company_id = 1
    imp.supplier_id = 1
    imp.po_linkage_enforced = po_enforced
    if link_po:
        po_num = f"PO-W25-{imp.import_file_id}-{po_supplier_id}"
        if db.query(PurchaseOrder).filter_by(po_number=po_num).first() is None:
            db.add(
                PurchaseOrder(
                    po_number=po_num,
                    import_file_id=imp.import_file_id,
                    company_id=1,
                    supplier_id=po_supplier_id,
                    project_id=1,
                    incoterm_id=1,
                    currency_id=1,
                    total_amount_fob=invoice_amount,
                    fulfillment_status="OPEN",
                    is_active=True,
                )
            )

    if invoice_approved:
        recon = (
            db.query(POPackingReconciliationSession)
            .filter_by(import_file_id=imp.import_file_id)
            .first()
        )
        if recon is None:
            recon = POPackingReconciliationSession(
                session_code=f"RECON-W25-{imp.import_file_id}",
                import_file_id=imp.import_file_id,
                final_invoice_number="FINV-W25-001",
                total_invoice_amount=invoice_amount,
                currency=invoice_currency,
                overall_status="FULLY_MATCHED",
                certified_by="Auditor",
                swift_exception_approver="gm_approver" if swift_exception else None,
                swift_exception_reason="Approved FX fee variance" if swift_exception else None,
                swift_exception_date=date(2026, 11, 16) if swift_exception else None,
                is_active=True,
            )
            db.add(recon)

    if add_swift_payment:
        db.add(
            PaymentRequestSession(
                payment_code=f"PAY-W25-{imp.import_file_id}",
                title="W25 SWIFT Transfer",
                import_file_id=imp.import_file_id,
                supplier_id=1,
                supplier_name="Bologna Engineering",
                requested_amount=float(swift_amount or invoice_amount),
                currency_code="USD",
                exchange_rate=50.0,
                requested_amount_egp=float(swift_amount or invoice_amount) * 50.0,
                due_date=date(2026, 11, 10),
                status="Paid",
                bank_name=swift_bank,
                swift_reference_no=swift_ref,
                swift_receipt_date=swift_date,
                swift_transferred_amount=swift_amount,
                swift_transferred_currency="USD",
                is_active=True,
            )
        )

    if complete_prior_steps:
        prior_steps = ORDERED_STEP_CODES[: ORDERED_STEP_CODES.index("STEP_12")]
        for sc in prior_steps:
            st = "In-Progress" if sc == incomplete_step else "Completed"
            db.add(
                ShipmentStageActivity(
                    import_file_code=imp.import_file_code,
                    step_code=sc,
                    status=st,
                    started_at="2026-11-10T10:00:00",
                    completed_at=None if st != "Completed" else "2026-11-12T10:00:00",
                )
            )
    db.commit()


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


def test_nafeza_bank_link_message_unlocks_customs_and_is_idempotent(db_session, monkeypatch):
    monkeypatch.setenv("ALLOW_MOCK_BANK_LINK", "true")
    imp, _, _, _, bdoc = _seed_shipment_graph(db_session)
    # FIX-W2.5: seed required lifecycle/PO/invoice/SWIFT prerequisites before valid bank-link unlock
    _seed_bank_link_preconditions(db_session, imp)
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
    assert first["is_simulated"] is True
    assert first["integration_mode"] == "MOCK"
    assert first["bank_link_message_source"] == "NAFEZA_MTS_MOCK"
    assert first["bank_link_external_ref"] == "NAF-BNK-MSG-2026-7788"

    clearance = db_session.query(CustomsClearanceRecord).filter_by(import_file_id=imp.import_file_id).one()
    assert clearance.customs_procedures_unlocked is True
    assert clearance.bank_link_message_source == "NAFEZA_MTS_MOCK"
    assert clearance.bank_link_external_ref == "NAF-BNK-MSG-2026-7788"
    assert clearance.mts_certificate_number == "MTS-2026-99001"

    # Simulated confirmation must leave BankingDocumentSession untouched (Option A)
    db_session.refresh(bdoc)
    assert bdoc.nafeza_bank_link_status == "PENDING"
    assert bdoc.nafeza_bank_link_date is None

    # Shipment event & Lifecycle unlock & SmartTask verification
    events = db_session.query(ShipmentUpdateLog).filter_by(import_file_id=imp.import_file_id, update_category="Nafeza Bank Link").all()
    assert len(events) == 1
    assert "NAFEZA_MTS_MOCK" in events[0].note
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
    # FIX-W2.5: seed required lifecycle/PO/invoice/SWIFT prerequisites for signature acceptance test
    _seed_bank_link_preconditions(db_session, imp)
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


def test_new_integration_and_tracking_endpoints_enforce_rbac_401_403(client, db_session, monkeypatch):
    monkeypatch.setenv("ALLOW_MOCK_BANK_LINK", "true")
    imp, _, _, _, _ = _seed_shipment_graph(db_session)
    # FIX-W2.5: seed required lifecycle/PO/invoice/SWIFT prerequisites for RBAC operator 200 verification
    _seed_bank_link_preconditions(db_session, imp)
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


# ---------------------------------------------------------------------------
# FIX-W2.5: Stage preconditions, pending event logging, lifecycle_step_service,
# audited manager override, security & closed/hold/released rejection tests
# ---------------------------------------------------------------------------


def test_bank_link_blocks_incomplete_shipment_no_po_and_reprocesses_when_fixed(client, db_session, monkeypatch):
    monkeypatch.setenv("ALLOW_MOCK_BANK_LINK", "true")
    imp, _, _, _, _ = _seed_shipment_graph(db_session)
    # All prerequisites EXCEPT linked PO (po_linkage_enforced=True)
    _seed_bank_link_preconditions(db_session, imp, po_enforced=True, link_po=False)
    customs = _auth_headers(db_session, "cus_nopop_w25", "CUSTOMS_OFFICER")

    res = client.post(
        "/api/v1/customs-clearance/bank-link-message",
        headers=customs,
        json={"import_file_id": imp.import_file_id, "external_message_ref": "REF-NOPO-01", "is_mock": True},
    )
    assert res.status_code == 409
    detail = res.json()["detail"]
    assert detail["code"] == "CC_BANK_LINK_PRECONDITIONS_FAILED"
    assert any(r["condition"] == "PO_REQUIRED" for r in detail["reasons"])

    # MUST NOT create premature CustomsClearanceRecord or set tariff_coding_date
    assert db_session.query(CustomsClearanceRecord).filter_by(import_file_id=imp.import_file_id).count() == 0
    pending_evt = (
        db_session.query(ShipmentUpdateLog)
        .filter_by(import_file_id=imp.import_file_id, update_category="Nafeza Bank Link")
        .one()
    )
    assert pending_evt.phase_status == "Received - Pending"
    assert db_session.query(AuditLog).filter_by(entity_id=imp.import_file_id, action="BANK_LINK_RECEIVED_PENDING").count() == 1
    assert db_session.query(ShipmentStageActivity).filter_by(import_file_code=imp.import_file_code, step_code="STEP_13").first() is None

    # Now add valid matching PO and replay exact same external_message_ref -> reprocessed & unlocked!
    db_session.add(
        PurchaseOrder(
            po_number="PO-W25-FIXED-1",
            import_file_id=imp.import_file_id,
            company_id=1,
            supplier_id=1,
            project_id=1,
            incoterm_id=1,
            currency_id=1,
            total_amount_fob=10000.0,
            fulfillment_status="OPEN",
            is_active=True,
        )
    )
    db_session.commit()

    ok = client.post(
        "/api/v1/customs-clearance/bank-link-message",
        headers=customs,
        json={"import_file_id": imp.import_file_id, "external_message_ref": "REF-NOPO-01", "is_mock": True},
    )
    assert ok.status_code == 200
    assert ok.json()["customs_procedures_unlocked"] is True
    assert ok.json()["idempotent_replay"] is False
    step12 = db_session.query(ShipmentStageActivity).filter_by(import_file_code=imp.import_file_code, step_code="STEP_12").one()
    step13 = db_session.query(ShipmentStageActivity).filter_by(import_file_code=imp.import_file_code, step_code="STEP_13").one()
    assert step12.status == "Completed"
    assert step13.status == "In-Progress"
    db_session.refresh(pending_evt)
    assert pending_evt.phase_status == "Completed"


def test_bank_link_blocks_mismatched_po_via_message_and_sync(client, db_session, monkeypatch):
    monkeypatch.setenv("ALLOW_MOCK_BANK_LINK", "true")
    imp, _, _, _, _ = _seed_shipment_graph(db_session)
    # PO linked to supplier_id=2 while ImportFile has supplier_id=1
    _seed_bank_link_preconditions(db_session, imp, po_enforced=True, link_po=True, po_supplier_id=2)
    customs = _auth_headers(db_session, "cus_mism_w25", "CUSTOMS_OFFICER")

    msg_res = client.post(
        "/api/v1/customs-clearance/bank-link-message",
        headers=customs,
        json={"import_file_id": imp.import_file_id, "external_message_ref": "REF-MISPO-01", "is_mock": True},
    )
    assert msg_res.status_code == 409
    assert any(r["condition"] == "PO_REQUIRED" for r in msg_res.json()["detail"]["reasons"])
    assert db_session.query(CustomsClearanceRecord).filter_by(import_file_id=imp.import_file_id).count() == 0

    sync_res = client.post(f"/api/v1/customs-clearance/bank-link-sync/{imp.import_file_id}", headers=customs)
    assert sync_res.status_code == 409
    assert any(r["condition"] == "PO_REQUIRED" for r in sync_res.json()["detail"]["reasons"])
    assert db_session.query(CustomsClearanceRecord).filter_by(import_file_id=imp.import_file_id).count() == 0


@pytest.mark.parametrize(
    "swift_kwargs",
    [
        {"add_swift_payment": False},
        {"swift_ref": None},
        {"swift_amount": 0.0},
        {"swift_date": None},
        {"swift_bank": None},
    ],
)
def test_bank_link_blocks_incomplete_swift_details(client, db_session, monkeypatch, swift_kwargs):
    monkeypatch.setenv("ALLOW_MOCK_BANK_LINK", "true")
    imp, _, _, _, _ = _seed_shipment_graph(db_session)
    bdoc = db_session.query(BankingDocumentSession).filter_by(import_file_id=imp.import_file_id).one()
    if "swift_bank" in swift_kwargs and swift_kwargs["swift_bank"] is None:
        bdoc.bank_name = ""
        db_session.commit()
    _seed_bank_link_preconditions(db_session, imp, **swift_kwargs)
    customs = _auth_headers(db_session, "cus_swf_w25", "CUSTOMS_OFFICER")

    res = client.post(
        "/api/v1/customs-clearance/bank-link-message",
        headers=customs,
        json={"import_file_id": imp.import_file_id, "external_message_ref": "REF-SWF-01", "is_mock": True},
    )
    assert res.status_code == 409
    assert any(r["condition"] == "SWIFT_DETAILS_INCOMPLETE" for r in res.json()["detail"]["reasons"])
    assert db_session.query(CustomsClearanceRecord).filter_by(import_file_id=imp.import_file_id).count() == 0


def test_bank_link_blocks_unapproved_invoice_and_swift_variance_without_exception(client, db_session, monkeypatch):
    monkeypatch.setenv("ALLOW_MOCK_BANK_LINK", "true")
    imp, _, _, _, _ = _seed_shipment_graph(db_session)
    _seed_bank_link_preconditions(db_session, imp, invoice_approved=False)
    customs = _auth_headers(db_session, "cus_inv_w25", "CUSTOMS_OFFICER")

    res_no_inv = client.post(
        "/api/v1/customs-clearance/bank-link-message",
        headers=customs,
        json={"import_file_id": imp.import_file_id, "external_message_ref": "REF-INV-01", "is_mock": True},
    )
    assert res_no_inv.status_code == 409
    assert any(r["condition"] == "FINAL_INVOICE_NOT_APPROVED" for r in res_no_inv.json()["detail"]["reasons"])
    assert db_session.query(CustomsClearanceRecord).filter_by(import_file_id=imp.import_file_id).count() == 0

    # Approve final invoice with $500 SWIFT variance ($10,000 invoice vs $9,500 SWIFT) and NO W1.1 exception
    db_session.add(
        POPackingReconciliationSession(
            session_code="RECON-W25-VAR",
            import_file_id=imp.import_file_id,
            final_invoice_number="FINV-W25-VAR",
            total_invoice_amount=10000.0,
            currency="USD",
            overall_status="FULLY_MATCHED",
            certified_by="Auditor",
            is_active=True,
        )
    )
    pay = db_session.query(PaymentRequestSession).filter_by(import_file_id=imp.import_file_id).one()
    pay.swift_transferred_amount = 9500.0
    db_session.commit()

    res_var = client.post(
        "/api/v1/customs-clearance/bank-link-message",
        headers=customs,
        json={"import_file_id": imp.import_file_id, "external_message_ref": "REF-INV-01", "is_mock": True},
    )
    assert res_var.status_code == 409
    assert any(r["condition"] == "FINAL_INVOICE_SWIFT_MISMATCH" for r in res_var.json()["detail"]["reasons"])
    assert db_session.query(CustomsClearanceRecord).filter_by(import_file_id=imp.import_file_id).count() == 0

    # Approve W1.1 SWIFT exception -> bank link succeeds!
    recon = db_session.query(POPackingReconciliationSession).filter_by(import_file_id=imp.import_file_id).one()
    recon.swift_exception_approver = "gm_user"
    recon.swift_exception_reason = "Approved partial bank wire charge variance"
    recon.swift_exception_date = date(2026, 11, 16)
    db_session.commit()

    res_ok = client.post(
        "/api/v1/customs-clearance/bank-link-message",
        headers=customs,
        json={"import_file_id": imp.import_file_id, "external_message_ref": "REF-INV-01", "is_mock": True},
    )
    assert res_ok.status_code == 200
    assert res_ok.json()["customs_procedures_unlocked"] is True


def test_bank_link_blocks_incomplete_preceding_lifecycle_steps(client, db_session, monkeypatch):
    monkeypatch.setenv("ALLOW_MOCK_BANK_LINK", "true")
    imp, _, _, _, _ = _seed_shipment_graph(db_session)
    _seed_bank_link_preconditions(db_session, imp, incomplete_step="STEP_11")
    customs = _auth_headers(db_session, "cus_step_w25", "CUSTOMS_OFFICER")

    res = client.post(
        "/api/v1/customs-clearance/bank-link-message",
        headers=customs,
        json={"import_file_id": imp.import_file_id, "external_message_ref": "REF-STP-01", "is_mock": True},
    )
    assert res.status_code == 409
    pre_reasons = [r for r in res.json()["detail"]["reasons"] if r["condition"] == "PRECEDING_STAGES_INCOMPLETE"]
    assert len(pre_reasons) == 1
    assert "STEP_11" in pre_reasons[0]["incomplete_steps"]
    assert db_session.query(CustomsClearanceRecord).filter_by(import_file_id=imp.import_file_id).count() == 0


def test_bank_link_manager_override_rbac_reason_and_audit_via_message_and_sync(client, db_session, monkeypatch):
    monkeypatch.setenv("ALLOW_MOCK_BANK_LINK", "true")
    imp, _, _, _, _ = _seed_shipment_graph(db_session)
    # Missing PO + missing invoice + missing SWIFT + incomplete prior stages
    _seed_bank_link_preconditions(
        db_session,
        imp,
        po_enforced=True,
        link_po=False,
        invoice_approved=False,
        add_swift_payment=False,
        complete_prior_steps=False,
    )
    # Non-managers (even LOGISTICS_OPERATOR who holds smart_checklists.override!) MUST get 403
    logistics = _auth_headers(db_session, "log_ovr_w25", "LOGISTICS_OPERATOR")
    customs = _auth_headers(db_session, "cus_ovr_w25", "CUSTOMS_OFFICER")
    gm = _auth_headers(db_session, "gm_ovr_w25", "GENERAL_MANAGER")

    for hdrs in (logistics, customs):
        r1 = client.post(
            "/api/v1/customs-clearance/bank-link-message",
            headers=hdrs,
            json={
                "import_file_id": imp.import_file_id,
                "external_message_ref": "REF-OVR-01",
                "is_mock": True,
                "manager_override": True,
                "override_reason": "Attempting non-manager override",
            },
        )
        assert r1.status_code == 403
        r2 = client.post(
            f"/api/v1/customs-clearance/bank-link-sync/{imp.import_file_id}",
            headers=hdrs,
            params={"manager_override": True, "override_reason": "Attempting non-manager sync override"},
        )
        assert r2.status_code == 403

    # Empty / too short reason -> 400
    bad_reason = client.post(
        "/api/v1/customs-clearance/bank-link-message",
        headers=gm,
        json={
            "import_file_id": imp.import_file_id,
            "external_message_ref": "REF-OVR-01",
            "is_mock": True,
            "manager_override": True,
            "override_reason": "  no  ",
        },
    )
    assert bad_reason.status_code == 400

    # Valid GENERAL_MANAGER override with reason -> 200, STEP_12->STEP_13, full audit/update logs
    ok = client.post(
        "/api/v1/customs-clearance/bank-link-message",
        headers=gm,
        json={
            "import_file_id": imp.import_file_id,
            "external_message_ref": "REF-OVR-01",
            "is_mock": True,
            "manager_override": True,
            "override_reason": "Urgent executive customs release approved pending PO reconciliation",
        },
    )
    assert ok.status_code == 200
    body = ok.json()
    assert body["customs_procedures_unlocked"] is True
    assert body["manager_override_applied"] is True
    assert "PO_REQUIRED" in body["overridden_conditions"]

    step12 = db_session.query(ShipmentStageActivity).filter_by(import_file_code=imp.import_file_code, step_code="STEP_12").one()
    step13 = db_session.query(ShipmentStageActivity).filter_by(import_file_code=imp.import_file_code, step_code="STEP_13").one()
    assert step12.status == "Completed"
    assert step13.status == "In-Progress"

    evt = db_session.query(ShipmentUpdateLog).filter_by(import_file_id=imp.import_file_id, phase_status="Completed").first()
    assert evt is not None
    assert "MANAGER OVERRIDE by gm_ovr_w25 (GENERAL_MANAGER)" in evt.note
    assert "Urgent executive customs release approved" in evt.note

    audit = db_session.query(AuditLog).filter_by(action="BANK_LINK_CONFIRMED").order_by(AuditLog.log_id.desc()).first()
    assert audit is not None
    audit_json = json.loads(audit.new_values)
    assert audit_json["override_by"] == "gm_ovr_w25"
    assert audit_json["override_role"] == "GENERAL_MANAGER"
    assert audit_json["override_reason"] == "Urgent executive customs release approved pending PO reconciliation"
    assert "override_at" in audit_json
    assert "SWIFT_DETAILS_INCOMPLETE" in audit_json["overridden_conditions"]

    # Second shipment verifies manager override via POST /bank-link-sync/{id}
    imp2 = ImportFile(
        import_file_code="IMP-W25-SYNC-OVR",
        company_name="Sorour Industrial",
        supplier_name="Bologna Engineering",
        status="In Transit",
        po_linkage_enforced=True,
        is_active=True,
    )
    db_session.add(imp2)
    db_session.commit()
    db_session.refresh(imp2)

    sync_ok = client.post(
        f"/api/v1/customs-clearance/bank-link-sync/{imp2.import_file_id}",
        headers=gm,
        params={"manager_override": True, "override_reason": "GM override approved for external sync workflow"},
    )
    assert sync_ok.status_code == 200
    assert sync_ok.json()["confirmed"] is True
    assert sync_ok.json()["customs_procedures_unlocked"] is True
    assert sync_ok.json()["manager_override_applied"] is True


@pytest.mark.parametrize(
    "file_status,is_released",
    [
        ("Closed", False),
        ("On Hold", False),
        ("Under Customs Clearance", True),
    ],
)
def test_bank_link_rejects_closed_hold_released_even_with_manager_override(client, db_session, monkeypatch, file_status, is_released):
    monkeypatch.setenv("ALLOW_MOCK_BANK_LINK", "true")
    imp, _, _, _, _ = _seed_shipment_graph(db_session)
    _seed_bank_link_preconditions(db_session, imp)
    imp.status = file_status
    imp.is_customs_released = is_released
    db_session.commit()

    gm = _auth_headers(db_session, f"gm_{file_status.replace(' ', '_')}_{is_released}", "GENERAL_MANAGER")
    res_msg = client.post(
        "/api/v1/customs-clearance/bank-link-message",
        headers=gm,
        json={
            "import_file_id": imp.import_file_id,
            "external_message_ref": "REF-LOCKED-01",
            "is_mock": True,
            "manager_override": True,
            "override_reason": "Override must not bypass closed/hold/released guard",
        },
    )
    assert res_msg.status_code == 409

    res_sync = client.post(
        f"/api/v1/customs-clearance/bank-link-sync/{imp.import_file_id}",
        headers=gm,
        params={
            "manager_override": True,
            "override_reason": "Override must not bypass closed/hold/released sync guard",
        },
    )
    assert res_sync.status_code == 409
    assert db_session.query(CustomsClearanceRecord).filter_by(import_file_id=imp.import_file_id).count() == 0


def test_production_missing_signature_returns_401_and_sync_enforces_rbac_and_preconditions(client, db_session, monkeypatch):
    imp, _, _, _, _ = _seed_shipment_graph(db_session)
    _seed_bank_link_preconditions(db_session, imp, po_enforced=True, link_po=False)
    customs = _auth_headers(db_session, "cus_sec_w25", "CUSTOMS_OFFICER")
    finance = _auth_headers(db_session, "fin_sec_w25", "FINANCE_OFFICER")

    # 1. PRODUCTION mode missing X-Nafeza-Signature -> 401
    monkeypatch.setenv("CARGOX_MOCK_MODE", "false")
    monkeypatch.setenv("NAFEZA_INTEGRATION_MODE", "PRODUCTION")
    monkeypatch.setenv("NAFEZA_WEBHOOK_SECRET", "prod_hmac_secret_w25")
    res_nosig = client.post(
        "/api/v1/customs-clearance/bank-link-message",
        headers=customs,
        json={"import_file_id": imp.import_file_id, "external_message_ref": "REF-NOSIG-01", "is_mock": False},
    )
    assert res_nosig.status_code == 401

    # Restore MOCK with explicit opt-in for bank-link-sync test
    monkeypatch.setenv("CARGOX_MOCK_MODE", "true")
    monkeypatch.setenv("NAFEZA_INTEGRATION_MODE", "MOCK")
    monkeypatch.setenv("ALLOW_MOCK_BANK_LINK", "true")
    assert client.post(f"/api/v1/customs-clearance/bank-link-sync/{imp.import_file_id}", headers=finance).status_code == 403

    sync_blocked = client.post(f"/api/v1/customs-clearance/bank-link-sync/{imp.import_file_id}", headers=customs)
    assert sync_blocked.status_code == 409
    assert db_session.query(CustomsClearanceRecord).filter_by(import_file_id=imp.import_file_id).count() == 0

    # Complete missing PO and re-run bank-link-sync -> 200 + STEP_12 Completed + STEP_13 In-Progress
    db_session.add(
        PurchaseOrder(
            po_number="PO-W25-SYNC-OK",
            import_file_id=imp.import_file_id,
            company_id=1,
            supplier_id=1,
            project_id=1,
            incoterm_id=1,
            currency_id=1,
            total_amount_fob=10000.0,
            fulfillment_status="OPEN",
            is_active=True,
        )
    )
    db_session.commit()

    sync_ok = client.post(f"/api/v1/customs-clearance/bank-link-sync/{imp.import_file_id}", headers=customs)
    assert sync_ok.status_code == 200
    assert sync_ok.json()["confirmed"] is True
    assert sync_ok.json()["customs_procedures_unlocked"] is True
    step12 = db_session.query(ShipmentStageActivity).filter_by(import_file_code=imp.import_file_code, step_code="STEP_12").one()
    step13 = db_session.query(ShipmentStageActivity).filter_by(import_file_code=imp.import_file_code, step_code="STEP_13").one()
    assert step12.status == "Completed"
    assert step13.status == "In-Progress"


# ---------------------------------------------------------------------------
# FIX-W2.5-b: Service-layer & 4-route RBAC matrix (customs_clearance.update vs
# manager_override, non-manager override rejection, and unnecessary override)
# ---------------------------------------------------------------------------


def _seed_tariff_coding_for_accepted(db, imp: ImportFile) -> None:
    rec = db.query(CustomsClearanceRecord).filter_by(import_file_id=imp.import_file_id, is_active=True).first()
    if rec is None:
        rec = CustomsClearanceRecord(
            clearance_code=f"CLR-W25B-{imp.import_file_id}",
            import_file_id=imp.import_file_id,
            tariff_coding_date=datetime(2026, 11, 18, 9, 0, 0),
            status="Pending",
            is_active=True,
        )
        db.add(rec)
    elif rec.tariff_coding_date is None:
        rec.tariff_coding_date = datetime(2026, 11, 18, 9, 0, 0)
    db.commit()


def _call_bank_link_route(
    client,
    route_kind: str,
    import_file_id: int,
    headers: dict[str, str],
    *,
    ref: str,
    manager_override: bool = False,
    override_reason: str | None = None,
):
    if route_kind == "bank-link-message":
        body = {
            "import_file_id": import_file_id,
            "external_message_ref": ref,
            "is_mock": True,
            "manager_override": manager_override,
        }
        if override_reason is not None:
            body["override_reason"] = override_reason
        return client.post("/api/v1/customs-clearance/bank-link-message", headers=headers, json=body)

    if route_kind == "integrations-bank-link-message":
        body = {
            "import_file_id": import_file_id,
            "external_message_ref": ref,
            "is_mock": True,
            "manager_override": manager_override,
        }
        if override_reason is not None:
            body["override_reason"] = override_reason
        return client.post("/api/v1/integrations/nafeza/bank-link-message", headers=headers, json=body)

    if route_kind == "bank-link-accepted":
        body = {
            "import_file_id": import_file_id,
            "nafeza_bank_link_ref": ref,
            "linked_bank_name": "Commercial International Bank (CIB)",
            "manager_override": manager_override,
            "version": 1,
        }
        if override_reason is not None:
            body["override_reason"] = override_reason
        return client.post("/api/v1/customs-clearance/bank-link-accepted", headers=headers, json=body)

    if route_kind == "bank-link-sync":
        params: dict[str, object] = {"manager_override": manager_override}
        if override_reason is not None:
            params["override_reason"] = override_reason
        return client.post(
            f"/api/v1/customs-clearance/bank-link-sync/{import_file_id}",
            headers=headers,
            params=params,
        )

    raise AssertionError(f"Unknown route_kind: {route_kind}")


@pytest.mark.parametrize(
    "route_kind",
    [
        "bank-link-message",
        "bank-link-sync",
        "bank-link-accepted",
        "integrations-bank-link-message",
    ],
)
def test_fix_w25b_bank_link_rbac_matrix_across_all_four_routes(client, db_session, monkeypatch, route_kind):
    monkeypatch.setenv("ALLOW_MOCK_BANK_LINK", "true")
    imp_ok_1, _, _, _, _ = _seed_shipment_graph(db_session)
    _seed_bank_link_preconditions(db_session, imp_ok_1)
    if route_kind == "bank-link-accepted":
        _seed_tariff_coding_for_accepted(db_session, imp_ok_1)

    gm = _auth_headers(db_session, f"gm_b_{route_kind}", "GENERAL_MANAGER")
    customs_officer = _auth_headers(db_session, f"cus_off_{route_kind}", "CUSTOMS_OFFICER")
    customs_broker = _auth_headers(db_session, f"cus_brk_{route_kind}", "CUSTOMS_BROKER")
    logistics = _auth_headers(db_session, f"log_b_{route_kind}", "LOGISTICS_OPERATOR")
    no_perms = _auth_headers(db_session, f"noperms_{route_kind}", "NO_PERMS")

    # 1. GENERAL_MANAGER without override (manager_override=False) -> 403 even when preconditions met
    res_gm_no_ovr = _call_bank_link_route(
        client, route_kind, imp_ok_1.import_file_id, gm,
        ref=f"REF-GM-NOOVR-{route_kind}", manager_override=False,
    )
    assert res_gm_no_ovr.status_code == 403

    # 2. User with no permissions -> 403 (with and without override)
    assert _call_bank_link_route(
        client, route_kind, imp_ok_1.import_file_id, no_perms,
        ref=f"REF-NOPERM-1-{route_kind}", manager_override=False,
    ).status_code == 403
    assert _call_bank_link_route(
        client, route_kind, imp_ok_1.import_file_id, no_perms,
        ref=f"REF-NOPERM-2-{route_kind}", manager_override=True, override_reason="Unauthorized override attempt",
    ).status_code == 403

    # 3. Non-manager roles with manager_override=True -> 403 (LOGISTICS_OPERATOR, CUSTOMS_OFFICER, CUSTOMS_BROKER)
    for non_mgr_hdrs in (logistics, customs_officer, customs_broker):
        res_non_mgr_ovr = _call_bank_link_route(
            client, route_kind, imp_ok_1.import_file_id, non_mgr_hdrs,
            ref=f"REF-NONMGR-OVR-{route_kind}",
            manager_override=True,
            override_reason="Non-manager attempting override",
        )
        assert res_non_mgr_ovr.status_code == 403

    # 4. GENERAL_MANAGER with override=True and missing or short (<5 chars) reason -> 400
    assert _call_bank_link_route(
        client, route_kind, imp_ok_1.import_file_id, gm,
        ref=f"REF-GM-NOREASON-{route_kind}", manager_override=True, override_reason=None,
    ).status_code == 400
    assert _call_bank_link_route(
        client, route_kind, imp_ok_1.import_file_id, gm,
        ref=f"REF-GM-SHORT-{route_kind}", manager_override=True, override_reason=" ab ",
    ).status_code == 400

    # 5. CUSTOMS_OFFICER without override & preconditions satisfied -> 200
    res_officer_ok = _call_bank_link_route(
        client, route_kind, imp_ok_1.import_file_id, customs_officer,
        ref=f"REF-OFF-OK-{route_kind}", manager_override=False,
    )
    assert res_officer_ok.status_code == 200
    assert res_officer_ok.json()["customs_procedures_unlocked"] is True

    # 6. CUSTOMS_BROKER without override & preconditions satisfied -> 200 (fresh shipment)
    imp_ok_2 = ImportFile(
        import_file_code=f"IMP-BRK-{route_kind}",
        company_name="Sorour Industrial",
        supplier_name="Bologna Engineering",
        status="In Transit",
        is_active=True,
    )
    db_session.add(imp_ok_2)
    db_session.commit()
    db_session.refresh(imp_ok_2)
    _seed_bank_link_preconditions(db_session, imp_ok_2)
    if route_kind == "bank-link-accepted":
        _seed_tariff_coding_for_accepted(db_session, imp_ok_2)

    res_broker_ok = _call_bank_link_route(
        client, route_kind, imp_ok_2.import_file_id, customs_broker,
        ref=f"REF-BRK-OK-{route_kind}", manager_override=False,
    )
    assert res_broker_ok.status_code == 200
    assert res_broker_ok.json()["customs_procedures_unlocked"] is True

    # 7. GENERAL_MANAGER with override=True + valid reason + missing preconditions -> 200 & logged
    imp_missing = ImportFile(
        import_file_code=f"IMP-MISS-{route_kind}",
        company_name="Sorour Industrial",
        supplier_name="Bologna Engineering",
        status="In Transit",
        po_linkage_enforced=True,
        is_active=True,
    )
    db_session.add(imp_missing)
    db_session.commit()
    db_session.refresh(imp_missing)
    _seed_bank_link_preconditions(
        db_session,
        imp_missing,
        po_enforced=True,
        link_po=False,
        invoice_approved=False,
        add_swift_payment=False,
        complete_prior_steps=False,
    )
    if route_kind == "bank-link-accepted":
        _seed_tariff_coding_for_accepted(db_session, imp_missing)

    res_gm_ovr_ok = _call_bank_link_route(
        client, route_kind, imp_missing.import_file_id, gm,
        ref=f"REF-GM-OVR-{route_kind}",
        manager_override=True,
        override_reason="Approved executive exception for incomplete shipment",
    )
    assert res_gm_ovr_ok.status_code == 200
    assert res_gm_ovr_ok.json()["customs_procedures_unlocked"] is True
    if route_kind != "bank-link-accepted":
        assert res_gm_ovr_ok.json()["manager_override_applied"] is True
        assert "PO_REQUIRED" in res_gm_ovr_ok.json()["overridden_conditions"]

    upd = (
        db_session.query(ShipmentUpdateLog)
        .filter_by(import_file_id=imp_missing.import_file_id, phase_status="Completed")
        .first()
    )
    assert upd is not None
    assert f"MANAGER OVERRIDE by gm_b_{route_kind} (GENERAL_MANAGER)" in upd.note

    rec_missing = db_session.query(CustomsClearanceRecord).filter_by(import_file_id=imp_missing.import_file_id).one()
    audit = (
        db_session.query(AuditLog)
        .filter_by(entity_id=rec_missing.customs_clearance_id, action="BANK_LINK_CONFIRMED")
        .order_by(AuditLog.log_id.desc())
        .first()
    )
    assert audit is not None
    audit_data = json.loads(audit.new_values)
    assert audit_data["override_by"] == f"gm_b_{route_kind}"
    assert audit_data["override_reason"] == "Approved executive exception for incomplete shipment"
    assert "PO_REQUIRED" in audit_data["overridden_conditions"]


@pytest.mark.parametrize(
    "route_kind",
    [
        "bank-link-message",
        "bank-link-sync",
        "bank-link-accepted",
        "integrations-bank-link-message",
    ],
)
def test_fix_w25b_override_when_all_preconditions_met_logs_unnecessary(client, db_session, monkeypatch, route_kind):
    monkeypatch.setenv("ALLOW_MOCK_BANK_LINK", "true")
    imp, _, _, _, _ = _seed_shipment_graph(db_session)
    _seed_bank_link_preconditions(db_session, imp)
    if route_kind == "bank-link-accepted":
        _seed_tariff_coding_for_accepted(db_session, imp)

    gm = _auth_headers(db_session, f"gm_unnec_{route_kind}", "GENERAL_MANAGER")

    res = _call_bank_link_route(
        client, route_kind, imp.import_file_id, gm,
        ref=f"REF-UNNEC-{route_kind}",
        manager_override=True,
        override_reason="Manager confirming already-complete shipment",
    )
    assert res.status_code == 200
    body = res.json()
    assert body["customs_procedures_unlocked"] is True
    if route_kind != "bank-link-accepted":
        assert body["manager_override_applied"] is False
        assert body["override_not_needed"] is True
        assert body["overridden_conditions"] == []

    upd = (
        db_session.query(ShipmentUpdateLog)
        .filter_by(import_file_id=imp.import_file_id, phase_status="Completed")
        .first()
    )
    assert upd is not None
    assert upd.alert_priority == "Normal"
    assert "MANAGER OVERRIDE NOT NEEDED" in upd.note

    rec = db_session.query(CustomsClearanceRecord).filter_by(import_file_id=imp.import_file_id).one()
    audit = (
        db_session.query(AuditLog)
        .filter_by(entity_id=rec.customs_clearance_id, action="BANK_LINK_CONFIRMED")
        .order_by(AuditLog.log_id.desc())
        .first()
    )
    assert audit is not None
    audit_data = json.loads(audit.new_values)
    assert audit_data["manager_override"] is True
    assert audit_data["override_applied"] is False
    assert audit_data["override_not_needed"] is True
    assert audit_data["overridden_conditions"] == []
    assert audit_data["override_by"] == f"gm_unnec_{route_kind}"


def test_fix_w25b_service_layer_enforces_rbac_directly_without_router(db_session, monkeypatch):
    monkeypatch.setenv("ALLOW_MOCK_BANK_LINK", "true")
    imp, _, _, _, _ = _seed_shipment_graph(db_session)
    _seed_bank_link_preconditions(db_session, imp)
    _seed_tariff_coding_for_accepted(db_session, imp)

    gm_user = _create_user_with_role(db_session, "svc_gm", "GENERAL_MANAGER")
    officer_user = _create_user_with_role(db_session, "svc_officer", "CUSTOMS_OFFICER")
    broker_user = _create_user_with_role(db_session, "svc_broker", "CUSTOMS_BROKER")
    logistics_user = _create_user_with_role(db_session, "svc_logistics", "LOGISTICS_OPERATOR")
    no_perm_user = _create_user_with_role(db_session, "svc_noperms", "NO_PERMS")

    # 1. Direct service calls with GENERAL_MANAGER & manager_override=False -> 403
    for fn_call in (
        lambda: record_bank_link_accepted_service(
            db_session,
            NafezaBankLinkSubmit(import_file_id=imp.import_file_id, nafeza_bank_link_ref="SVC-1", manager_override=False),
            user=gm_user.username,
            actor=gm_user,
        ),
        lambda: process_nafeza_bank_link_message_service(
            db_session,
            NafezaBankLinkWebhookPayload(
                import_file_id=imp.import_file_id,
                external_message_ref="SVC-2",
                is_mock=True,
                manager_override=False,
            ),
            user=gm_user.username,
            actor=gm_user,
        ),
        lambda: sync_nafeza_bank_link_from_external_service(
            db_session,
            imp.import_file_id,
            user=gm_user.username,
            manager_override=False,
            actor=gm_user,
        ),
    ):
        with pytest.raises(Exception) as exc:
            fn_call()
        assert getattr(exc.value, "status_code", None) == 403

    # 2. Direct service calls with non-manager roles + manager_override=True -> 403
    for non_mgr in (logistics_user, officer_user, broker_user, no_perm_user):
        with pytest.raises(Exception) as exc:
            record_bank_link_accepted_service(
                db_session,
                NafezaBankLinkSubmit(
                    import_file_id=imp.import_file_id,
                    nafeza_bank_link_ref="SVC-NONMGR",
                    manager_override=True,
                    override_reason="Attempting direct service override",
                ),
                user=non_mgr.username,
                actor=non_mgr,
            )
        assert getattr(exc.value, "status_code", None) == 403

    # 3. Direct service call with no_perm_user & manager_override=False -> 403
    with pytest.raises(Exception) as exc_noperm:
        process_nafeza_bank_link_message_service(
            db_session,
            NafezaBankLinkWebhookPayload(import_file_id=imp.import_file_id, external_message_ref="SVC-NP", is_mock=True),
            user=no_perm_user.username,
            actor=no_perm_user,
        )
    assert getattr(exc_noperm.value, "status_code", None) == 403

    # 4. Direct service call with CUSTOMS_BROKER & manager_override=False -> succeeds
    existing_cc = db_session.query(CustomsClearanceRecord).filter_by(import_file_id=imp.import_file_id, is_active=True).one()
    rec = record_bank_link_accepted_service(
        db_session,
        NafezaBankLinkSubmit(
            import_file_id=imp.import_file_id,
            nafeza_bank_link_ref="SVC-BRK-OK",
            manager_override=False,
            version=existing_cc.version,
        ),
        user=broker_user.username,
        actor=broker_user,
    )
    assert rec.customs_procedures_unlocked is True


def test_bank_link_pending_note_and_incomplete_swift_message_en_are_english_only(client, db_session, monkeypatch):
    import re
    monkeypatch.setenv("ALLOW_MOCK_BANK_LINK", "true")

    imp, _, _, _, _ = _seed_shipment_graph(db_session)
    # Seed incomplete SWIFT payment (missing swift_reference_no and bank_name) + missing PO/stages
    db_session.add(
        PaymentRequestSession(
            payment_code="PAY-W25-INCOMPLETE-SWIFT",
            title="Incomplete SWIFT payment",
            import_file_id=imp.import_file_id,
            supplier_id=1,
            supplier_name="Bologna Engineering",
            payment_type="Advance",
            requested_amount=5000.0,
            currency_code="USD",
            exchange_rate=50.0,
            requested_amount_egp=250000.0,
            due_date=date(2026, 11, 1),
            status="Approved",
            swift_reference_no=None,
            swift_transferred_amount=5000.0,
            swift_receipt_date=date(2026, 11, 2),
            bank_name=None,
            is_active=True,
        )
    )
    db_session.commit()

    customs = _auth_headers(db_session, "cus_en_note_w25", "CUSTOMS_OFFICER")
    res = client.post(
        "/api/v1/customs-clearance/bank-link-message",
        headers=customs,
        json={
            "import_file_id": imp.import_file_id,
            "external_message_ref": "REF-EN-NOTE-01",
            "is_mock": True,
        },
    )
    assert res.status_code == 409
    reasons = res.json()["detail"]["reasons"]
    swift_reason = next(r for r in reasons if r["condition"] == "SWIFT_DETAILS_INCOMPLETE")
    assert "بيانات السويفت غير مكتملة" in swift_reason["message_ar"]
    assert "SWIFT reference" in swift_reason["message_en"]
    assert "bank" in swift_reason["message_en"]
    assert not re.search(r"[\u0600-\u06FF]", swift_reason["message_en"])

    pending_evt = (
        db_session.query(ShipmentUpdateLog)
        .filter_by(import_file_id=imp.import_file_id, update_category="Nafeza Bank Link")
        .one()
    )
    assert pending_evt.phase_status == "Received - Pending"
    assert pending_evt.note.startswith("Received - Pending: Bank link message from ")
    assert "Complete SWIFT details" in pending_evt.note
    assert "SWIFT reference" in pending_evt.note
    assert not re.search(r"[\u0600-\u06FF]", pending_evt.note)
