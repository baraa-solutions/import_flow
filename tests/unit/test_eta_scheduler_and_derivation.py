"""
Unit tests for W2.2 (G-06 ETA calculation & source tracking, G-16 3-day ETA scheduler).
"""
import asyncio
from datetime import datetime, timedelta, timezone
import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database.database import Base, get_db
import main
from main import app
import modules.auth.permissions as auth_permissions
from modules.audit_logs.model import AuditLog
from modules.auth.security import create_access_token
from modules.common.system_parameters import ETA_ALERT_THRESHOLD_DAYS, SystemParameter
from modules.freight_booking.eta_scheduler import eta_scheduler_loop, run_eta_tracking_sync
from modules.freight_booking.model import ShipmentBooking, ShipmentEtaTrackingLog
from modules.freight_booking.schemas import (
    ContainerAllocationItem,
    ShipmentBookingCreate,
    ShipmentBookingUpdate,
)
from modules.freight_booking.service import (
    ETA_SOURCE_ESTIMATED,
    ETA_SOURCE_MANUAL,
    ETA_SOURCE_TRACKING,
    create_booking_service,
    update_booking_service,
)
from modules.import_files.model import ImportFile
from modules.notifications.model import SystemNotification
from modules.users.model import Permission, Role, RolePermission, User
from modules.vessel_tracking.model import ShipmentVesselTracking, Vessel, VesselPositionLog
from modules.vessel_tracking.service import fetch_latest_tracking_eta_for_booking


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        echo=False,
    )
    Base.metadata.create_all(engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        engine.dispose()


def _make_file(
    db,
    *,
    code: str,
    status: str = "Open",
    is_customs_released: bool = False,
    is_active: bool = True,
) -> ImportFile:
    imp = ImportFile(
        import_file_code=code,
        company_name="Sorour Import Co",
        supplier_name="Shanghai Supplier",
        shipment_mode="SEA_FCL",
        acid_number="1234567890123456789",
        status=status,
        is_customs_released=is_customs_released,
        is_active=is_active,
        owner="Kamal",
    )
    db.add(imp)
    db.flush()
    return imp


def _make_vessel_tracking(
    db,
    *,
    booking: ShipmentBooking,
    imp: ImportFile,
    predicted_eta: datetime,
    vessel_name: str = "MSC OSCAR",
    imo: str = "9703291",
    source: str = "AIS_LIVE",
    actual_arrival: datetime | None = None,
) -> ShipmentVesselTracking:
    vessel = Vessel(
        vessel_name=vessel_name,
        imo_number=imo,
        shipping_line_name="MSC",
        is_active=True,
    )
    db.add(vessel)
    db.flush()

    pos = VesselPositionLog(
        vessel_id=vessel.vessel_id,
        timestamp=datetime(2026, 11, 10, 12, 0, 0),
        latitude=32.1,
        longitude=28.4,
        speed_knots=15.0,
        distance_remaining_nm=180.0,
        eta_predicted=predicted_eta,
        source=source,
        current_zone="Eastern Mediterranean",
    )
    db.add(pos)

    trk = ShipmentVesselTracking(
        tracking_code=f"TRK-{booking.booking_id}",
        import_file_id=imp.import_file_id,
        booking_id=booking.booking_id,
        vessel_id=vessel.vessel_id,
        voyage_number="2608W",
        pol_port_code="CNSHA",
        pol_port_name="Shanghai",
        pod_port_code="EGALY",
        pod_port_name="Alexandria",
        estimated_arrival=predicted_eta,
        actual_arrival=actual_arrival,
        tracking_milestone="In Port / Berthed" if actual_arrival else "In Transit (Ocean)",
        is_active=True,
    )
    db.add(trk)
    db.commit()
    return trk


class TestEtaDerivationG06:
    def test_booking_derives_eta_from_etd_and_transit_time_days(self, db_session):
        imp = _make_file(db_session, code="IMP-ETA-G06-1")
        etd = datetime(2026, 11, 1, 8, 0, tzinfo=timezone.utc)

        booking = create_booking_service(
            db_session,
            ShipmentBookingCreate(
                import_file_id=imp.import_file_id,
                shipment_type="Ocean FCL",
                etd=etd,
                transit_time_days=18,
                containers_data=[ContainerAllocationItem(container_type="40HC", quantity=1)],
            ),
            user="planner",
        )

        assert booking.eta is not None
        assert booking.eta.replace(tzinfo=None) == datetime(2026, 11, 19, 8, 0)
        assert booking.transit_time_days == 18
        assert booking.eta_source == ETA_SOURCE_ESTIMATED
        db_session.refresh(imp)
        assert imp.required_eta == datetime(2026, 11, 19).date()

    def test_booking_manual_eta_and_update_recalculation(self, db_session):
        imp = _make_file(db_session, code="IMP-ETA-G06-2")
        etd = datetime(2026, 11, 1, 8, 0, tzinfo=timezone.utc)
        manual_eta = datetime(2026, 11, 22, 8, 0, tzinfo=timezone.utc)

        booking = create_booking_service(
            db_session,
            ShipmentBookingCreate(
                import_file_id=imp.import_file_id,
                shipment_type="Ocean FCL",
                etd=etd,
                eta=manual_eta,
                containers_data=[ContainerAllocationItem(container_type="40HC", quantity=1)],
            ),
            user="planner",
        )
        assert booking.eta_source == ETA_SOURCE_MANUAL
        assert booking.transit_time_days == 21

        # Switch to estimated by clearing/deriving via transit_time_days update when eta_source is ESTIMATED
        b2_file = _make_file(db_session, code="IMP-ETA-G06-3")
        est_booking = create_booking_service(
            db_session,
            ShipmentBookingCreate(
                import_file_id=b2_file.import_file_id,
                shipment_type="Ocean FCL",
                etd=etd,
                transit_time_days=10,
                containers_data=[ContainerAllocationItem(container_type="20GP", quantity=1)],
            ),
        )
        assert est_booking.eta_source == ETA_SOURCE_ESTIMATED
        assert est_booking.eta.replace(tzinfo=None) == datetime(2026, 11, 11, 8, 0)

        # Updating ETD recalculates ETA and retains ESTIMATED source
        updated = update_booking_service(
            db_session,
            est_booking.booking_id,
            ShipmentBookingUpdate(etd=datetime(2026, 11, 5, 8, 0, tzinfo=timezone.utc)),
        )
        assert updated.eta.replace(tzinfo=None) == datetime(2026, 11, 15, 8, 0)
        assert updated.eta_source == ETA_SOURCE_ESTIMATED

        # Explicit ETA override marks source MANUAL
        overridden = update_booking_service(
            db_session,
            est_booking.booking_id,
            ShipmentBookingUpdate(eta=datetime(2026, 11, 28, 8, 0, tzinfo=timezone.utc)),
        )
        assert overridden.eta_source == ETA_SOURCE_MANUAL
        assert overridden.transit_time_days == 23


class TestEtaSchedulerG16:
    def test_eta_changed_updates_logs_and_triggers_alert_above_threshold(self, db_session):
        imp = _make_file(db_session, code="IMP-SCHED-01")
        initial_eta = datetime(2026, 11, 20, 10, 0, tzinfo=timezone.utc)
        booking = create_booking_service(
            db_session,
            ShipmentBookingCreate(
                import_file_id=imp.import_file_id,
                shipment_type="Ocean FCL",
                etd=datetime(2026, 11, 1, 10, 0, tzinfo=timezone.utc),
                eta=initial_eta,
                containers_data=[ContainerAllocationItem(container_type="40HC", quantity=1)],
                status="Booking Requested",
            ),
        )
        new_eta = datetime(2026, 11, 23, 10, 0)  # +3 days > default 1 day threshold
        _make_vessel_tracking(db_session, booking=booking, imp=imp, predicted_eta=new_eta)

        run_ts = datetime(2026, 11, 12, 9, 0, tzinfo=timezone.utc)
        summary = run_eta_tracking_sync(db_session, actor="scheduler_test", now=run_ts)

        assert summary.checked_count == 1
        assert summary.updated_count == 1
        assert summary.alerts_emitted == 1
        assert summary.threshold_days == 1.0

        db_session.refresh(booking)
        assert booking.eta.replace(tzinfo=None) == new_eta
        assert booking.eta_source == ETA_SOURCE_TRACKING

        db_session.refresh(imp)
        assert imp.required_eta == new_eta.date()

        logs = db_session.query(ShipmentEtaTrackingLog).filter_by(booking_id=booking.booking_id).all()
        assert len(logs) == 1
        assert logs[0].previous_eta == initial_eta.replace(tzinfo=None)
        assert logs[0].current_eta == new_eta
        assert logs[0].eta_source == "AIS_LIVE"
        assert logs[0].tracking_date == run_ts.replace(tzinfo=None)
        assert logs[0].delay_days == 3

        audits = db_session.query(AuditLog).filter_by(
            entity_type="ShipmentBooking",
            entity_id=booking.booking_id,
            action="ETA_AUTO_SYNC",
        ).all()
        assert len(audits) == 1
        old_vals = json.loads(audits[0].old_values)
        new_vals = json.loads(audits[0].new_values)
        assert old_vals["eta"].startswith("2026-11-20")
        assert new_vals["eta"].startswith("2026-11-23")
        assert new_vals["tracking_source"] == "AIS_LIVE"

        notifs = db_session.query(SystemNotification).filter_by(
            entity_type="ShipmentBooking",
            entity_id=booking.booking_id,
            category="ETA_CHANGE_ALERT",
        ).all()
        assert len(notifs) == 1
        assert notifs[0].msg_code == "FB_ETA_AUTO_CHANGED_ALERT"
        assert notifs[0].severity == "CRITICAL"

    def test_no_eta_change_is_idempotent_no_duplicate_event_or_alert(self, db_session):
        imp = _make_file(db_session, code="IMP-SCHED-IDEM")
        booking = create_booking_service(
            db_session,
            ShipmentBookingCreate(
                import_file_id=imp.import_file_id,
                shipment_type="Ocean FCL",
                etd=datetime(2026, 11, 1, 10, 0, tzinfo=timezone.utc),
                eta=datetime(2026, 11, 20, 10, 0, tzinfo=timezone.utc),
                containers_data=[ContainerAllocationItem(container_type="40HC", quantity=1)],
            ),
        )
        new_eta = datetime(2026, 11, 22, 10, 0)
        _make_vessel_tracking(db_session, booking=booking, imp=imp, predicted_eta=new_eta)

        first = run_eta_tracking_sync(db_session, actor="scheduler")
        assert first.updated_count == 1
        assert first.alerts_emitted == 1

        # Second run with identical tracking ETA -> completely idempotent
        second = run_eta_tracking_sync(db_session, actor="scheduler")
        assert second.checked_count == 1
        assert second.updated_count == 0
        assert second.unchanged_count == 1
        assert second.alerts_emitted == 0

        assert db_session.query(ShipmentEtaTrackingLog).filter_by(booking_id=booking.booking_id).count() == 1
        assert db_session.query(AuditLog).filter_by(
            entity_type="ShipmentBooking", entity_id=booking.booking_id, action="ETA_AUTO_SYNC"
        ).count() == 1
        assert db_session.query(SystemNotification).filter_by(
            entity_type="ShipmentBooking", entity_id=booking.booking_id, category="ETA_CHANGE_ALERT"
        ).count() == 1

    def test_configurable_threshold_suppresses_or_triggers_alert(self, db_session):
        db_session.add(
            SystemParameter(param_key=ETA_ALERT_THRESHOLD_DAYS, param_value="3.0", is_active=True)
        )
        db_session.commit()

        imp = _make_file(db_session, code="IMP-SCHED-THRESH")
        booking = create_booking_service(
            db_session,
            ShipmentBookingCreate(
                import_file_id=imp.import_file_id,
                shipment_type="Ocean FCL",
                etd=datetime(2026, 11, 1, 10, 0, tzinfo=timezone.utc),
                eta=datetime(2026, 11, 20, 10, 0, tzinfo=timezone.utc),
                containers_data=[ContainerAllocationItem(container_type="40HC", quantity=1)],
            ),
        )
        # 2-day shift <= 3.0 threshold -> updates ETA, logs event, NO alert
        trk = _make_vessel_tracking(db_session, booking=booking, imp=imp, predicted_eta=datetime(2026, 11, 22, 10, 0))
        res1 = run_eta_tracking_sync(db_session)
        assert res1.updated_count == 1
        assert res1.alerts_emitted == 0
        assert res1.threshold_days == 3.0
        assert db_session.query(SystemNotification).filter_by(category="ETA_CHANGE_ALERT").count() == 0

        # Next shift of 4 days (> 3.0) -> emits alert
        pos2 = VesselPositionLog(
            vessel_id=trk.vessel_id,
            timestamp=datetime(2026, 11, 13, 12, 0, 0),
            latitude=31.9,
            longitude=29.0,
            speed_knots=12.0,
            eta_predicted=datetime(2026, 11, 26, 10, 0),
            source="AIS_LIVE",
        )
        db_session.add(pos2)
        db_session.commit()

        res2 = run_eta_tracking_sync(db_session)
        assert res2.updated_count == 1
        assert res2.alerts_emitted == 1
        assert db_session.query(SystemNotification).filter_by(category="ETA_CHANGE_ALERT").count() == 1

    def test_tracking_unavailable_falls_back_to_booking_calculation(self, db_session, monkeypatch):
        imp = _make_file(db_session, code="IMP-SCHED-FALLBACK")
        booking = ShipmentBooking(
            booking_code="BKG-2026-FB01",
            import_file_id=imp.import_file_id,
            shipment_type="Ocean FCL",
            etd=datetime(2026, 11, 2, 6, 0, 0),
            eta=None,
            eta_source=None,
            transit_time_days=14,
            total_transit_days=14,
            status="Confirmed",
            is_active=True,
        )
        db_session.add(booking)
        db_session.commit()

        # Also verify exception from tracking helper gracefully triggers fallback
        def _boom(*args, **kwargs):
            raise RuntimeError("AIS provider offline")

        monkeypatch.setattr("modules.freight_booking.eta_scheduler.fetch_latest_tracking_eta_for_booking", _boom)

        summary = run_eta_tracking_sync(db_session, actor="scheduler")
        assert summary.fallback_count == 1
        assert summary.updated_count == 0

        db_session.refresh(booking)
        assert booking.eta == datetime(2026, 11, 16, 6, 0, 0)
        assert booking.eta_source == ETA_SOURCE_ESTIMATED

        logs = db_session.query(ShipmentEtaTrackingLog).filter_by(booking_id=booking.booking_id).all()
        assert len(logs) == 1
        assert logs[0].eta_source == ETA_SOURCE_ESTIMATED

        # Idempotent on repeat run
        summary2 = run_eta_tracking_sync(db_session, actor="scheduler")
        assert summary2.fallback_count == 0
        assert summary2.unchanged_count == 1
        assert db_session.query(ShipmentEtaTrackingLog).filter_by(booking_id=booking.booking_id).count() == 1

    def test_arrived_released_closed_shipments_are_skipped(self, db_session):
        f_arrived = _make_file(db_session, code="IMP-SKIP-ARR")
        f_released = _make_file(db_session, code="IMP-SKIP-REL", is_customs_released=True)
        f_closed = _make_file(db_session, code="IMP-SKIP-CLS", status="Closed")
        f_trk_arr = _make_file(db_session, code="IMP-SKIP-TRK")

        b_arrived = ShipmentBooking(
            booking_code="BKG-SKIP-1",
            import_file_id=f_arrived.import_file_id,
            shipment_type="Ocean FCL",
            etd=datetime(2026, 11, 1, 0, 0),
            eta=datetime(2026, 11, 15, 0, 0),
            ata=datetime(2026, 11, 15, 5, 0),
            is_ata_confirmed=True,
            status="Arrived",
            is_active=True,
        )
        b_released = ShipmentBooking(
            booking_code="BKG-SKIP-2",
            import_file_id=f_released.import_file_id,
            shipment_type="Ocean FCL",
            etd=datetime(2026, 11, 1, 0, 0),
            eta=datetime(2026, 11, 15, 0, 0),
            status="Sailed",
            is_active=True,
        )
        b_closed = ShipmentBooking(
            booking_code="BKG-SKIP-3",
            import_file_id=f_closed.import_file_id,
            shipment_type="Ocean FCL",
            etd=datetime(2026, 11, 1, 0, 0),
            eta=datetime(2026, 11, 15, 0, 0),
            status="Confirmed",
            is_active=True,
        )
        b_trk_arr = ShipmentBooking(
            booking_code="BKG-SKIP-4",
            import_file_id=f_trk_arr.import_file_id,
            shipment_type="Ocean FCL",
            etd=datetime(2026, 11, 1, 0, 0),
            eta=datetime(2026, 11, 15, 0, 0),
            status="Sailed",
            is_active=True,
        )
        db_session.add_all([b_arrived, b_released, b_closed, b_trk_arr])
        db_session.flush()

        _make_vessel_tracking(
            db_session,
            booking=b_trk_arr,
            imp=f_trk_arr,
            predicted_eta=datetime(2026, 11, 20, 0, 0),
            actual_arrival=datetime(2026, 11, 15, 9, 0),
        )

        summary = run_eta_tracking_sync(db_session)
        assert summary.checked_count == 4
        assert summary.skipped_count == 4
        assert summary.updated_count == 0
        assert summary.fallback_count == 0
        assert summary.alerts_emitted == 0
        assert db_session.query(ShipmentEtaTrackingLog).count() == 0

    def test_isolated_vessel_tracking_helper(self, db_session):
        imp = _make_file(db_session, code="IMP-HELPER-1")
        booking = create_booking_service(
            db_session,
            ShipmentBookingCreate(
                import_file_id=imp.import_file_id,
                shipment_type="Ocean FCL",
                etd=datetime(2026, 11, 1, 0, 0, tzinfo=timezone.utc),
                transit_time_days=15,
                containers_data=[ContainerAllocationItem(container_type="40HC", quantity=1)],
            ),
        )
        assert fetch_latest_tracking_eta_for_booking(db_session, booking_id=booking.booking_id) is None

        eta_pred = datetime(2026, 11, 19, 12, 0)
        _make_vessel_tracking(db_session, booking=booking, imp=imp, predicted_eta=eta_pred)
        info = fetch_latest_tracking_eta_for_booking(db_session, booking_id=booking.booking_id)
        assert info is not None
        assert info["eta"] == eta_pred
        assert info["source"] == "AIS_LIVE"
        assert info["is_arrived"] is False

    def test_manual_trigger_endpoint_rbac_and_execution(self, db_session, monkeypatch):
        monkeypatch.setattr(auth_permissions, "ALLOW_DEV_AUTH_BYPASS", False)

        # Seed roles & users
        perm_confirm = Permission(
            permission_code="freight_booking.confirm",
            module_name="freight_booking",
            action="confirm",
            name_en="Confirm Freight Booking",
            name_ar="تأكيد حجز الشحن",
            description="Confirm Freight Booking",
        )
        perm_view = Permission(
            permission_code="freight_booking.view",
            module_name="freight_booking",
            action="view",
            name_en="View Freight Bookings",
            name_ar="عرض حجوزات الشحن",
            description="View Freight Bookings",
        )
        role_op = Role(role_code="LOGISTICS_OPERATOR", name_en="Operator", name_ar="أخصائي", is_active=True)
        role_aud = Role(role_code="AUDITOR_VIEWER", name_en="Auditor", name_ar="مراجع", is_active=True)
        db_session.add_all([perm_confirm, perm_view, role_op, role_aud])
        db_session.flush()
        db_session.add_all([
            RolePermission(role_id=role_op.role_id, permission_id=perm_confirm.permission_id),
            RolePermission(role_id=role_op.role_id, permission_id=perm_view.permission_id),
            RolePermission(role_id=role_aud.role_id, permission_id=perm_view.permission_id),
        ])
        op_user = User(
            username="operator1",
            email="op1@test.local",
            hashed_password="x",
            full_name="Operator One",
            role="OPERATOR",
            role_id=role_op.role_id,
            is_active=True,
        )
        aud_user = User(
            username="auditor1",
            email="aud1@test.local",
            hashed_password="x",
            full_name="Auditor One",
            role="AUDITOR",
            role_id=role_aud.role_id,
            is_active=True,
        )
        db_session.add_all([op_user, aud_user])
        db_session.flush()

        imp = _make_file(db_session, code="IMP-API-SCHED")
        booking = ShipmentBooking(
            booking_code="BKG-2026-API1",
            import_file_id=imp.import_file_id,
            shipment_type="Ocean FCL",
            etd=datetime(2026, 11, 1, 8, 0, 0),
            eta=None,
            transit_time_days=12,
            total_transit_days=12,
            status="Confirmed",
            is_active=True,
        )
        db_session.add(booking)
        db_session.commit()

        def _override_db():
            try:
                yield db_session
            finally:
                pass

        app.dependency_overrides[get_db] = _override_db
        try:
            client = TestClient(app)

            # 1. Unauthenticated -> 401
            r_unauth = client.post("/api/v1/freight-booking/eta-scheduler/run")
            assert r_unauth.status_code == 401

            # 2. Auditor without freight_booking.confirm -> 403
            aud_token = create_access_token({"sub": str(aud_user.user_id), "username": aud_user.username, "role": "AUDITOR", "tv": 0})
            r_forbid = client.post(
                "/api/v1/freight-booking/eta-scheduler/run",
                headers={"Authorization": f"Bearer {aud_token}"},
            )
            assert r_forbid.status_code == 403

            # 3. Operator with freight_booking.confirm -> 200
            op_token = create_access_token({"sub": str(op_user.user_id), "username": op_user.username, "role": "OPERATOR", "tv": 0})
            r_ok = client.post(
                "/api/v1/freight-booking/eta-scheduler/run",
                headers={"Authorization": f"Bearer {op_token}"},
            )
            assert r_ok.status_code == 200
            body = r_ok.json()
            assert body["checked_count"] == 1
            assert body["fallback_count"] == 1
            assert body["results"][0]["eta_source"] == ETA_SOURCE_ESTIMATED
            assert body["results"][0]["new_eta"].startswith("2026-11-13")
        finally:
            app.dependency_overrides.clear()

    def test_eta_scheduler_loop_stops_cleanly(self):
        async def _run():
            stop_event = asyncio.Event()
            task = asyncio.create_task(eta_scheduler_loop(stop_event, interval_seconds=3600))
            await asyncio.sleep(0.02)
            stop_event.set()
            await asyncio.wait_for(task, timeout=1.0)

        asyncio.run(_run())
