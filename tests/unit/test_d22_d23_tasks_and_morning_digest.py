"""Comprehensive tests for D22/D23: Smart Tasks Evidence/N-A Rules, 48h Reminders & Manager Morning Digest."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import database.models  # noqa: F401
import main
import modules.auth.permissions as auth_permissions
from database.database import Base, get_db
from modules.auth.permissions import invalidate_permission_cache
from modules.auth.security import create_access_token, hash_password
from modules.auth.seed_rbac import seed_rbac
from modules.common.clock import cairo_today
from modules.import_files.model import ImportFile
from modules.inspection_requests.d04_service import PSI_DAILY_CATEGORY
from modules.inspection_requests.model import InspectionRequest
from modules.notifications.model import MorningDigestRun, SystemNotification
from modules.notifications.morning_digest_service import (
    MANAGER_MORNING_DIGEST_CATEGORY,
    TASK_DUE_48H_CATEGORY,
    build_manager_morning_digest,
    check_48h_task_reminders,
)
from modules.smart_tasks.model import SmartTask
from modules.smart_tasks.schemas import SmartTaskCreate
from modules.smart_tasks.service import create_task_service
from modules.users.model import Role, User


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    db = Session()
    seed_rbac(db)
    invalidate_permission_cache()
    try:
        yield db
    finally:
        invalidate_permission_cache()
        db.close()
        engine.dispose()


def _make_user(db, username: str, role_code: str) -> User:
    role = db.query(Role).filter(Role.role_code == role_code).one()
    user = User(
        username=username,
        email=f"{username}@example.com",
        full_name=username,
        hashed_password=hash_password("Passw0rd!23"),
        role=role.role_code,
        role_id=role.role_id,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _auth_header(user: User) -> dict[str, str]:
    token = create_access_token({"sub": str(user.user_id), "role": user.role})
    return {"Authorization": f"Bearer {token}"}


def _client_for(db, monkeypatch):
    monkeypatch.setattr(auth_permissions, "ALLOW_DEV_AUTH_BYPASS", False)

    def _override_db():
        yield db

    main.app.dependency_overrides[get_db] = _override_db
    return TestClient(main.app, raise_server_exceptions=False)


def test_execution_kind_validation_and_evidence_closure_rule(db_session, monkeypatch):
    op = _make_user(db_session, "op_d22", "LOGISTICS_OPERATOR")
    client = _client_for(db_session, monkeypatch)
    try:
        # Invalid execution_kind -> 422
        r_bad = client.post(
            "/api/v1/smart-tasks",
            headers=_auth_header(op),
            json={"title": "Bad kind", "execution_kind": "EXTERNAL_LOGIN"},
        )
        assert r_bad.status_code == 422

        # Evidence required task blocks completion without attachment_url or evidence_note
        r_req = client.post(
            "/api/v1/smart-tasks",
            headers=_auth_header(op),
            json={
                "title": "Follow up carrier BL",
                "execution_kind": "EXTERNAL_FOLLOW_UP",
                "evidence_required": True,
            },
        )
        assert r_req.status_code == 201
        task_id = r_req.json()["task_id"]
        task_ver = r_req.json()["version"]
        assert r_req.json()["execution_kind"] == "EXTERNAL_FOLLOW_UP"

        r_block = client.put(
            f"/api/v1/smart-tasks/{task_id}",
            headers=_auth_header(op),
            json={"status": "Completed", "version": task_ver},
        )
        assert r_block.status_code == 422
        assert r_block.json()["detail"]["code"] == "SMART_TASK_EVIDENCE_REQUIRED"

        # Succeeds when evidence_note provided
        r_ok = client.put(
            f"/api/v1/smart-tasks/{task_id}",
            headers=_auth_header(op),
            json={"status": "Completed", "evidence_note": "Carrier email ref #9988", "version": task_ver},
        )
        assert r_ok.status_code == 200
        assert r_ok.json()["status"] == "Completed"

        # Succeeds when attachment_url provided
        r_req2 = client.post(
            "/api/v1/smart-tasks",
            headers=_auth_header(op),
            json={"title": "Upload swift", "evidence_required": True},
        )
        tid2 = r_req2.json()["task_id"]
        ver2 = r_req2.json()["version"]
        r_ok2 = client.put(
            f"/api/v1/smart-tasks/{tid2}",
            headers=_auth_header(op),
            json={"status": "Completed", "attachment_url": "https://files.local/swift.pdf", "version": ver2},
        )
        assert r_ok2.status_code == 200

        # Legacy task with evidence_required=NULL completes normally
        legacy = create_task_service(
            db_session,
            SmartTaskCreate(title="Legacy manual task", evidence_required=None),
            user_name="legacy",
        )
        r_legacy = client.put(
            f"/api/v1/smart-tasks/{legacy.task_id}",
            headers=_auth_header(op),
            json={"status": "Completed", "version": legacy.version},
        )
        assert r_legacy.status_code == 200
    finally:
        main.app.dependency_overrides.clear()


def test_not_applicable_requires_reason_and_manager_override(db_session, monkeypatch):
    op = _make_user(db_session, "op_na", "LOGISTICS_OPERATOR")
    mgr = _make_user(db_session, "mgr_na", "GENERAL_MANAGER")
    client = _client_for(db_session, monkeypatch)
    try:
        req_task = create_task_service(
            db_session,
            SmartTaskCreate(title="Required inspection check", evidence_required=True),
            user_name="system",
        )
        sys_task = create_task_service(
            db_session,
            SmartTaskCreate(title="System Phase 3 task", task_type="System Generated"),
            user_name="system",
        )

        # Short/missing reason -> 422
        r_short = client.post(
            f"/api/v1/smart-tasks/{req_task.task_id}/mark-na",
            headers=_auth_header(op),
            json={"na_reason": "no", "version": req_task.version},
        )
        assert r_short.status_code == 422
        assert r_short.json()["detail"]["code"] == "SMART_TASK_NA_REASON_REQUIRED"

        # Non-manager blocked -> 403 on required and system-generated tasks
        assert client.post(
            f"/api/v1/smart-tasks/{req_task.task_id}/mark-na",
            headers=_auth_header(op),
            json={"na_reason": "Not applicable for this shipment", "version": req_task.version},
        ).status_code == 403
        assert client.post(
            f"/api/v1/smart-tasks/{sys_task.task_id}/mark-na",
            headers=_auth_header(op),
            json={"na_reason": "Not applicable for this shipment", "version": sys_task.version},
        ).status_code == 403

        # GENERAL_MANAGER succeeds
        r_mgr = client.post(
            f"/api/v1/smart-tasks/{req_task.task_id}/mark-na",
            headers=_auth_header(mgr),
            json={"na_reason": "Exempt under local trade agreement", "version": req_task.version},
        )
        assert r_mgr.status_code == 200
        assert r_mgr.json()["status"] == "Not Applicable"
        assert r_mgr.json()["na_approved_by"] == "mgr_na"
        assert r_mgr.json()["na_approved_at"] is not None

        # Non-required manual task can be marked N/A by operator with valid reason
        manual = create_task_service(
            db_session,
            SmartTaskCreate(title="Optional follow-up", evidence_required=False),
            user_name="op_na",
        )
        r_man = client.post(
            f"/api/v1/smart-tasks/{manual.task_id}/mark-na",
            headers=_auth_header(op),
            json={"na_reason": "Supplier confirmed already handled", "version": manual.version},
        )
        assert r_man.status_code == 200
        assert r_man.json()["status"] == "Not Applicable"
    finally:
        main.app.dependency_overrides.clear()


def test_two_step_bypass_and_create_terminal_status_blocked(db_session, monkeypatch):
    op = _make_user(db_session, "op_bypass", "LOGISTICS_OPERATOR")
    client = _client_for(db_session, monkeypatch)
    try:
        # POST with status=Completed + evidence_required=True and no evidence -> 422
        r_post_term = client.post(
            "/api/v1/smart-tasks",
            headers=_auth_header(op),
            json={
                "title": "Bypass via create",
                "evidence_required": True,
                "status": "Completed",
            },
        )
        assert r_post_term.status_code == 422
        assert r_post_term.json()["detail"]["code"] == "SMART_TASK_EVIDENCE_REQUIRED"

        # Non-manager PUT relaxing evidence_required True -> False (without status) -> 403
        req_task = create_task_service(
            db_session,
            SmartTaskCreate(title="Required task", evidence_required=True),
            user_name="system",
        )
        r_flip_ev = client.put(
            f"/api/v1/smart-tasks/{req_task.task_id}",
            headers=_auth_header(op),
            json={"evidence_required": False, "version": req_task.version},
        )
        assert r_flip_ev.status_code == 403
        assert r_flip_ev.json()["detail"]["code"] == "SMART_TASK_NA_MANAGER_REQUIRED"

        # Non-manager PUT changing task_type away from System Generated (without status) -> 403
        sys_task = create_task_service(
            db_session,
            SmartTaskCreate(title="System task", task_type="System Generated"),
            user_name="system",
        )
        r_flip_type = client.put(
            f"/api/v1/smart-tasks/{sys_task.task_id}",
            headers=_auth_header(op),
            json={"task_type": "Manual To-Do", "version": sys_task.version},
        )
        assert r_flip_type.status_code == 403
        assert r_flip_type.json()["detail"]["code"] == "SMART_TASK_NA_MANAGER_REQUIRED"
    finally:
        main.app.dependency_overrides.clear()


def test_morning_digest_skips_cancelled_and_completed_psi_notifications(db_session):
    today = cairo_today()
    imp = ImportFile(
        import_file_code="IMP-DIGEST-PSI-FILTER",
        company_name="Active Co",
        supplier_name="Sup",
        status="Open",
        is_active=True,
    )
    db_session.add(imp)
    db_session.flush()

    req_cancelled = InspectionRequest(
        request_code="PSI-CAN-1",
        import_file_id=imp.import_file_id,
        import_file_code=imp.import_file_code,
        request_date=today,
        status="Cancelled",
        is_active=True,
    )
    req_done = InspectionRequest(
        request_code="PSI-DONE-1",
        import_file_id=imp.import_file_id,
        import_file_code=imp.import_file_code,
        request_date=today,
        actual_inspection_date=today,
        status="Completed",
        is_active=True,
    )
    db_session.add_all([req_cancelled, req_done])
    db_session.flush()

    db_session.add_all(
        [
            SystemNotification(
                title="Stale cancelled alert",
                message="Should be excluded",
                severity="WARNING",
                category=PSI_DAILY_CATEGORY,
                entity_type="InspectionRequest",
                entity_id=req_cancelled.request_id,
                target_role="OPERATIONS_MANAGER",
                is_read=False,
            ),
            SystemNotification(
                title="Stale completed alert",
                message="Should be excluded",
                severity="WARNING",
                category=PSI_DAILY_CATEGORY,
                entity_type="InspectionRequest",
                entity_id=req_done.request_id,
                target_role="OPERATIONS_MANAGER",
                is_read=False,
            ),
        ]
    )
    db_session.commit()

    run = build_manager_morning_digest(db_session, target_role="MANAGER", digest_date=today)
    assert run.daily_inspections_count == 0


def test_48h_reminder_dedup_and_window(db_session):
    now = datetime(2026, 12, 29, 8, 0, 0)
    t_due_soon = create_task_service(
        db_session,
        SmartTaskCreate(
            title="Due within 48h",
            due_date=(now + timedelta(hours=24)).isoformat(),
            status="Pending",
        ),
    )
    create_task_service(
        db_session,
        SmartTaskCreate(
            title="Due far future",
            due_date=(now + timedelta(days=5)).isoformat(),
            status="Pending",
        ),
    )
    create_task_service(
        db_session,
        SmartTaskCreate(
            title="Already completed soon",
            due_date=(now + timedelta(hours=12)).isoformat(),
            status="Completed",
        ),
    )

    first = check_48h_task_reminders(db_session, now=now)
    assert len(first) == 1
    assert first[0].category == TASK_DUE_48H_CATEGORY
    assert first[0].entity_id == t_due_soon.task_id

    db_session.refresh(t_due_soon)
    assert t_due_soon.reminder_48h_sent_at is not None

    # Second run emits nothing
    second = check_48h_task_reminders(db_session, now=now)
    assert second == []


def test_manager_morning_digest_combines_overdue_and_psi_and_is_idempotent(db_session, monkeypatch):
    admin = _make_user(db_session, "admin_digest", "ADMIN")
    op = _make_user(db_session, "op_digest", "LOGISTICS_OPERATOR")
    today = cairo_today()

    active_file = ImportFile(
        import_file_code="IMP-DIGEST-ACTIVE",
        company_name="Active Co",
        supplier_name="Sup",
        status="Open",
        is_active=True,
    )
    deleted_file = ImportFile(
        import_file_code="IMP-DIGEST-DEL",
        company_name="Deleted Co",
        supplier_name="Sup",
        status="Open",
        is_active=False,
    )
    db_session.add_all([active_file, deleted_file])
    db_session.flush()

    # Overdue task on active file
    db_session.add(
        SmartTask(
            task_code="TSK-DIG-1",
            title="Overdue active task",
            task_type="Manual To-Do",
            import_file_id=active_file.import_file_id,
            import_file_code=active_file.import_file_code,
            assigned_user="op_digest",
            priority="High",
            reminder_type="General",
            due_date=(today - timedelta(days=2)).isoformat(),
            status="Pending",
            is_active=True,
        )
    )
    # Overdue task on soft-deleted file (MUST be skipped)
    db_session.add(
        SmartTask(
            task_code="TSK-DIG-2",
            title="Overdue deleted task",
            task_type="Manual To-Do",
            import_file_id=deleted_file.import_file_id,
            import_file_code=deleted_file.import_file_code,
            assigned_user="op_digest",
            priority="High",
            reminder_type="General",
            due_date=(today - timedelta(days=3)).isoformat(),
            status="Pending",
            is_active=True,
        )
    )
    # Active inspection request needing agreed date
    req_active = InspectionRequest(
        request_code="PSI-DIG-1",
        import_file_id=active_file.import_file_id,
        import_file_code=active_file.import_file_code,
        request_date=today,
        status="Pending",
        is_active=True,
    )
    # Inspection request on soft-deleted file (MUST be skipped)
    req_deleted = InspectionRequest(
        request_code="PSI-DIG-2",
        import_file_id=deleted_file.import_file_id,
        import_file_code=deleted_file.import_file_code,
        request_date=today,
        status="Pending",
        is_active=True,
    )
    db_session.add_all([req_active, req_deleted])
    db_session.flush()

    db_session.add(
        SystemNotification(
            title="Set inspection date: PSI-DIG-1",
            message="Please set agreed inspection date",
            severity="WARNING",
            category=PSI_DAILY_CATEGORY,
            entity_type="InspectionRequest",
            entity_id=req_active.request_id,
            target_role="OPERATIONS_MANAGER",
            is_read=False,
        )
    )
    db_session.commit()

    run1 = build_manager_morning_digest(db_session, target_role="MANAGER", digest_date=today)
    assert run1.overdue_tasks_count == 1
    assert run1.daily_inspections_count == 1
    assert run1.notification_id is not None

    # Idempotent re-run returns exact same run and creates no duplicate notification
    run2 = build_manager_morning_digest(db_session, target_role="MANAGER", digest_date=today)
    assert run2.digest_id == run1.digest_id
    assert (
        db_session.query(SystemNotification)
        .filter(SystemNotification.category == MANAGER_MORNING_DIGEST_CATEGORY)
        .count()
        == 1
    )
    assert db_session.query(MorningDigestRun).count() == 1

    # Endpoint RBAC: non-admin -> 403, admin -> 200
    client = _client_for(db_session, monkeypatch)
    try:
        assert (
            client.post("/api/v1/notifications/morning-digest/trigger", headers=_auth_header(op)).status_code == 403
        )
        r_admin = client.post("/api/v1/notifications/morning-digest/trigger", headers=_auth_header(admin))
        assert r_admin.status_code == 200
        assert r_admin.json()["digest_id"] == run1.digest_id
    finally:
        main.app.dependency_overrides.clear()
