"""
RBAC-176 verification suite (owner decision 2026-12-19):
1. Master data permission matrix (master_data.view/create/edit/delete) across all 9 built-in roles.
2. Live HTTP enforcement across all 5 RBAC-176 batches (401 without token, 403 for denied roles,
   non-403/authorized for allowed roles).
3. Notification role-isolation (non-admin cannot read or mark another role's notifications read).
4. Smart upload master-data extraction accepts master_data.create OR master_data.edit (LOGISTICS_OPERATOR).
5. Automated write-route inventory guard detects a newly mounted unprotected POST route.
6. Upgrade test on a pre-RBAC-176 SQLite database copy containing custom non-system roles, users on
   custom roles, and explicit UserPermission grant/revoke overrides.
"""

from datetime import datetime, timezone

import pytest
from fastapi import APIRouter, Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import main
import modules.auth.permissions as auth_permissions
from database.database import Base, get_db
from modules.auth.permissions import get_user_effective_permissions, invalidate_permission_cache
from modules.auth.router import get_current_user
from modules.auth.security import create_access_token, hash_password
from modules.auth.seed_rbac import (
    ONE_TIME_ROLE_GRANTS,
    PERMISSIONS_CATALOG,
    RBAC_GRANT_BATCHES_KEY,
    ROLES_CONFIG,
    seed_rbac,
)
from modules.common.system_parameters import SystemParameter
from modules.notifications.model import SystemNotification
from modules.smart_document_upload.router import check_module_extract_permission
from modules.users.model import Permission, Role, RolePermission, User, UserPermission
from tests.unit import test_route_auth_coverage as coverage_guard


ALL_9 = (
    "ADMIN",
    "GENERAL_MANAGER",
    "OPERATIONS_MANAGER",
    "LOGISTICS_OPERATOR",
    "CUSTOMS_OFFICER",
    "FINANCE_OFFICER",
    "AUDITOR_VIEWER",
    "CUSTOMS_BROKER",
    "WAREHOUSE_KEEPER",
)
MD_CREATE_5 = {"ADMIN", "GENERAL_MANAGER", "OPERATIONS_MANAGER", "LOGISTICS_OPERATOR", "FINANCE_OFFICER"}
MD_EDIT_4 = {"ADMIN", "GENERAL_MANAGER", "OPERATIONS_MANAGER", "FINANCE_OFFICER"}
ADMIN_ONLY = {"ADMIN"}


@pytest.fixture()
def rbac_db():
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
def client(rbac_db, monkeypatch):
    monkeypatch.setattr(auth_permissions, "ALLOW_DEV_AUTH_BYPASS", False)

    def _override_get_db():
        try:
            yield rbac_db
        finally:
            pass

    main.app.dependency_overrides[get_db] = _override_get_db
    with TestClient(main.app, raise_server_exceptions=False) as c:
        yield c
    main.app.dependency_overrides.clear()


_TEST_PASSWORD_HASH = hash_password("Pass123!")


def _create_user(db, username: str, role_code: str) -> User:
    role_obj = db.query(Role).filter(Role.role_code == role_code).one()
    user = User(
        username=username,
        email=f"{username}@sorour.test",
        full_name=username,
        hashed_password=_TEST_PASSWORD_HASH,
        role=role_obj.role_code,
        role_id=role_obj.role_id,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _headers(user: User) -> dict[str, str]:
    token = create_access_token({"sub": str(user.user_id), "role": user.role, "tv": user.token_version or 0})
    return {"Authorization": f"Bearer {token}"}


def _role_headers_map(db, prefix: str) -> dict[str, dict[str, str]]:
    return {rc: _headers(_create_user(db, f"{prefix}_{rc.lower()}", rc)) for rc in ALL_9}


def _no_perm_headers(db, prefix: str) -> dict[str, str]:
    """Create a real non-system zero-permission role & user in DB (no auth overrides)."""
    role_code = f"NO_PERM_{prefix.upper()}"
    role_obj = db.query(Role).filter(Role.role_code == role_code).first()
    if role_obj is None:
        role_obj = Role(
            role_code=role_code,
            name_en="No Permission Test Role",
            name_ar="دور بلا صلاحيات للاختبار",
            is_system_role=False,
            is_active=True,
        )
        db.add(role_obj)
        db.flush()
    user = User(
        username=f"{prefix}_noperm",
        email=f"{prefix}_noperm@sorour.test",
        full_name="No Perm User",
        hashed_password=_TEST_PASSWORD_HASH,
        role=role_obj.role_code,
        role_id=role_obj.role_id,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return _headers(user)


_VALID_ALLOWED_STATUSES = {200, 201, 204, 400, 404, 409, 422}


def _assert_allowed_response(res, method: str, path: str, role_label: str) -> None:
    assert res.status_code in _VALID_ALLOWED_STATUSES, (
        f"{method} {path} returned unexpected status {res.status_code} for {role_label} "
        f"(allowed set={sorted(_VALID_ALLOWED_STATUSES)}): {res.text[:200]}"
    )
    if res.status_code == 404:
        try:
            detail = res.json().get("detail")
        except Exception:
            detail = None
        assert detail != "Not Found", f"{method} {path} returned router-level 404 for {role_label}"


def test_master_data_catalog_and_role_matrix(rbac_db):
    catalog_codes = {p["code"] for p in PERMISSIONS_CATALOG}
    assert {"master_data.view", "master_data.create", "master_data.edit", "master_data.delete"} <= catalog_codes

    for rc in ALL_9:
        u = _create_user(rbac_db, f"md_mat_{rc.lower()}", rc)
        eff = get_user_effective_permissions(rbac_db, u.user_id)
        assert "master_data.view" in eff, f"{rc} must have master_data.view"
        assert ("master_data.create" in eff) == (rc in MD_CREATE_5), f"{rc} create mismatch"
        assert ("master_data.edit" in eff) == (rc in MD_EDIT_4), f"{rc} edit mismatch"
        assert ("master_data.delete" in eff) == (rc in ADMIN_ONLY), f"{rc} delete mismatch"

    # Idempotent re-seed
    second = seed_rbac(rbac_db)
    assert second["permissions_added"] == 0
    assert second["roles_added"] == 0
    assert second["role_permissions_linked"] == 0
    assert second["users_migrated"] == 0


def test_batch1_email_observability_and_notifications_rbac(client, rbac_db):
    hdrs = _role_headers_map(rbac_db, "b1")

    # smart_email_listener: write routes require import_files.edit (ADMIN, LO, OM)
    email_writers = {"ADMIN", "LOGISTICS_OPERATOR", "OPERATIONS_MANAGER"}
    for path in (
        "/api/v1/smart-email/incoming",
        "/smart-email/incoming",
        "/api/v1/smart-email/fetch-inbox",
        "/smart-email/fetch-inbox",
        "/api/v1/smart-email/approve-and-route-tasks",
        "/smart-email/approve-and-route-tasks",
    ):
        assert client.post(path, json={}).status_code == 401
        for rc in ALL_9:
            res = client.post(path, headers=hdrs[rc], json={})
            if rc in email_writers:
                _assert_allowed_response(res, "POST", path, rc)
            else:
                assert res.status_code == 403, f"{path} expected 403 for {rc}, got {res.status_code}"

    # smart_email_listener read/preview routes open to all 9 via import_files.view
    for rc in ALL_9:
        assert client.get("/api/v1/smart-email/local-outlook-status", headers=hdrs[rc]).status_code == 200
        assert client.get("/smart-email/local-outlook-status", headers=hdrs[rc]).status_code == 200

    # system_observability: reads require audit_logs.view (ADMIN, GM, AV); alerts/evaluate is ADMIN only
    obs_readers = {"ADMIN", "GENERAL_MANAGER", "AUDITOR_VIEWER"}
    for path in (
        "/api/v1/system/observability/metrics",
        "/api/v1/system/observability/database",
        "/api/v1/system/observability/domain-radar",
        "/api/v1/system/observability/recent-traffic",
        "/api/v1/system/observability/alerts/history",
        "/api/v1/system/observability/daily-report/history",
    ):
        for rc in ALL_9:
            res = client.get(path, headers=hdrs[rc])
            if rc in obs_readers:
                _assert_allowed_response(res, "GET", path, rc)
            else:
                assert res.status_code == 403, f"{path} expected 403 for {rc}, got {res.status_code}"

    for force_val in ("false", "true"):
        assert client.post(f"/api/v1/system/observability/alerts/evaluate?force={force_val}").status_code == 401
        for rc in ALL_9:
            res = client.post(
                f"/api/v1/system/observability/alerts/evaluate?force={force_val}",
                headers=hdrs[rc],
            )
            if rc == "ADMIN":
                _assert_allowed_response(res, "POST", f"/api/v1/system/observability/alerts/evaluate?force={force_val}", rc)
            else:
                assert res.status_code == 403, f"alerts/evaluate?force={force_val} expected 403 for {rc}, got {res.status_code}"

    # notifications role isolation: LO cannot read or mark read FINANCE_OFFICER notification
    now = datetime.now(timezone.utc)
    n_fin = SystemNotification(
        title="Finance alert",
        message="Private finance alert",
        severity="WARNING",
        category="FINANCIAL",
        target_role="FINANCE_OFFICER",
        is_read=False,
        created_at=now,
        updated_at=now,
    )
    n_all = SystemNotification(
        title="Global alert",
        message="All roles",
        severity="INFO",
        category="SYSTEM",
        target_role="ALL",
        is_read=False,
        created_at=now,
        updated_at=now,
    )
    rbac_db.add_all([n_fin, n_all])
    rbac_db.commit()
    rbac_db.refresh(n_fin)
    rbac_db.refresh(n_all)

    lo_list = client.get("/api/v1/notifications?target_role=FINANCE_OFFICER", headers=hdrs["LOGISTICS_OPERATOR"])
    assert lo_list.status_code == 200
    lo_ids = {row["notification_id"] for row in lo_list.json()}
    assert n_fin.notification_id not in lo_ids
    assert n_all.notification_id in lo_ids

    assert client.patch(f"/api/v1/notifications/{n_fin.notification_id}/read").status_code == 401
    assert (
        client.patch(f"/api/v1/notifications/{n_fin.notification_id}/read", headers=hdrs["LOGISTICS_OPERATOR"]).status_code
        == 404
    )
    assert client.post("/api/v1/notifications/mark-all-read?target_role=FINANCE_OFFICER").status_code == 401
    assert client.post("/api/v1/notifications/mark-all-read?target_role=FINANCE_OFFICER", headers=hdrs["LOGISTICS_OPERATOR"]).status_code == 200
    rbac_db.refresh(n_fin)
    assert n_fin.is_read is False

    # ADMIN can still see and mark the finance notification read
    admin_ids = {row["notification_id"] for row in client.get("/api/v1/notifications", headers=hdrs["ADMIN"]).json()}
    assert n_fin.notification_id in admin_ids
    assert client.patch(f"/api/v1/notifications/{n_fin.notification_id}/read", headers=hdrs["ADMIN"]).status_code == 200


def test_batches_2_3_4_5_rbac_matrix(client, rbac_db):
    hdrs = _role_headers_map(rbac_db, "b25")

    # Master data write routes: create=MD_CREATE_5, edit=MD_EDIT_4, delete/restore=ADMIN_ONLY
    write_specs = [
        # (method, path, allowed_roles)
        ("POST", "/api/v1/external-service-providers", MD_CREATE_5),
        ("PUT", "/api/v1/external-service-providers/999999", MD_EDIT_4),
        ("DELETE", "/api/v1/external-service-providers/999999", ADMIN_ONLY),
        ("PATCH", "/api/v1/external-service-providers/999999/restore", ADMIN_ONLY),
        ("POST", "/api/v1/suppliers", MD_CREATE_5),
        ("PUT", "/api/v1/suppliers/999999", MD_EDIT_4),
        ("DELETE", "/api/v1/suppliers/999999", ADMIN_ONLY),
        ("PATCH", "/api/v1/suppliers/999999/restore", ADMIN_ONLY),
        ("POST", "/api/v1/import-companies", MD_CREATE_5),
        ("PUT", "/api/v1/import-companies/999999", MD_EDIT_4),
        ("DELETE", "/api/v1/import-companies/999999", ADMIN_ONLY),
        ("PATCH", "/api/v1/import-companies/999999/restore", ADMIN_ONLY),
        ("POST", "/api/v1/currencies", MD_CREATE_5),
        ("PUT", "/api/v1/currencies/999999", MD_EDIT_4),
        ("DELETE", "/api/v1/currencies/999999", ADMIN_ONLY),
        ("POST", "/api/v1/currencies/999999/restore", ADMIN_ONLY),
        ("POST", "/api/v1/incoterms", MD_EDIT_4),
        ("POST", "/api/v1/incoterms/", MD_EDIT_4),
        ("PUT", "/api/v1/incoterms/999999", MD_EDIT_4),
        ("DELETE", "/api/v1/incoterms/999999", ADMIN_ONLY),
        ("PATCH", "/api/v1/incoterms/999999/restore", ADMIN_ONLY),
        ("POST", "/api/v1/cost-items", MD_CREATE_5),
        ("PUT", "/api/v1/cost-items/999999", MD_EDIT_4),
        ("DELETE", "/api/v1/cost-items/999999", ADMIN_ONLY),
        ("PATCH", "/api/v1/cost-items/999999/restore", ADMIN_ONLY),
        ("POST", "/api/v1/incoterm-responsibilities", MD_CREATE_5),
        ("PUT", "/api/v1/incoterm-responsibilities/999999", MD_EDIT_4),
        ("DELETE", "/api/v1/incoterm-responsibilities/999999", ADMIN_ONLY),
        ("POST", "/api/v1/expense-catalog", MD_CREATE_5),
        ("PUT", "/api/v1/expense-catalog/NO_SUCH", MD_EDIT_4),
        ("POST", "/api/v1/expense-catalog/NO_SUCH/patterns", MD_EDIT_4),
        ("DELETE", "/api/v1/expense-catalog/NO_SUCH", ADMIN_ONLY),
        # Sensitive financial / operational / simulation / connector routes
        ("GET", "/api/v1/external-service-providers/999999/statement-of-account", {"ADMIN", "GENERAL_MANAGER", "FINANCE_OFFICER", "AUDITOR_VIEWER"}),
        ("GET", "/api/v1/projects/999999/financial-commitments", {"ADMIN", "GENERAL_MANAGER", "OPERATIONS_MANAGER", "LOGISTICS_OPERATOR", "CUSTOMS_OFFICER", "FINANCE_OFFICER", "AUDITOR_VIEWER"}),
        ("GET", "/api/v1/projects/export-csv", {"ADMIN", "GENERAL_MANAGER", "OPERATIONS_MANAGER", "LOGISTICS_OPERATOR", "CUSTOMS_OFFICER", "FINANCE_OFFICER", "AUDITOR_VIEWER"}),
        ("POST", "/api/v1/simulation/saved-scenarios", {"ADMIN", "GENERAL_MANAGER", "OPERATIONS_MANAGER", "LOGISTICS_OPERATOR"}),
        ("GET", "/api/v1/simulation/fx-exposure", {"ADMIN", "GENERAL_MANAGER", "OPERATIONS_MANAGER", "LOGISTICS_OPERATOR", "CUSTOMS_OFFICER", "FINANCE_OFFICER", "AUDITOR_VIEWER"}),
        ("GET", "/api/v1/simulation/saved-scenarios", {"ADMIN", "GENERAL_MANAGER", "OPERATIONS_MANAGER", "LOGISTICS_OPERATOR", "CUSTOMS_OFFICER", "FINANCE_OFFICER", "AUDITOR_VIEWER"}),
        ("POST", "/api/v1/formal-letters/generate", {"ADMIN", "GENERAL_MANAGER", "OPERATIONS_MANAGER", "LOGISTICS_OPERATOR", "CUSTOMS_OFFICER", "FINANCE_OFFICER", "CUSTOMS_BROKER"}),
        ("POST", "/api/v1/formal-letters/mark-supplier-request-sent", {"ADMIN", "OPERATIONS_MANAGER", "LOGISTICS_OPERATOR", "CUSTOMS_OFFICER", "CUSTOMS_BROKER"}),
        ("GET", "/api/v1/formal-letters/templates", {"ADMIN", "GENERAL_MANAGER", "OPERATIONS_MANAGER", "LOGISTICS_OPERATOR", "CUSTOMS_OFFICER", "FINANCE_OFFICER", "AUDITOR_VIEWER", "CUSTOMS_BROKER"}),
        ("GET", "/api/v1/freight-data/status", {"ADMIN", "GENERAL_MANAGER", "OPERATIONS_MANAGER", "LOGISTICS_OPERATOR", "CUSTOMS_OFFICER", "AUDITOR_VIEWER", "CUSTOMS_BROKER", "WAREHOUSE_KEEPER"}),
        ("POST", "/api/v1/freight-data/port-tariffs", {"ADMIN", "OPERATIONS_MANAGER", "LOGISTICS_OPERATOR"}),
        ("POST", "/api/v1/freight-data/snapshots/sync", {"ADMIN", "OPERATIONS_MANAGER", "LOGISTICS_OPERATOR"}),
        ("POST", "/api/v1/route-intelligence/notes", {"ADMIN", "GENERAL_MANAGER", "OPERATIONS_MANAGER", "LOGISTICS_OPERATOR", "FINANCE_OFFICER"}),
        ("GET", "/api/v1/production-sync/version-info", ADMIN_ONLY),
        ("GET", "/api/v1/production-sync/check-updates", set(ALL_9)),
        ("GET", "/api/v1/pulse/today", set(ALL_9)),
        ("GET", "/api/v1/transport-locations", set(ALL_9)),
        ("POST", "/api/v1/recalculation/preview?target_entity_type=import_budget&target_entity_id=1", {"ADMIN", "GENERAL_MANAGER", "OPERATIONS_MANAGER", "LOGISTICS_OPERATOR", "CUSTOMS_OFFICER", "FINANCE_OFFICER", "AUDITOR_VIEWER"}),
    ]

    no_perm_hdr = _no_perm_headers(rbac_db, "b25")
    for method, path, allowed in write_specs:
        assert client.request(method, path).status_code == 401, f"{method} {path} must return 401 without token"
        clean_path = path.split("?", 1)[0]
        if (method, clean_path) not in coverage_guard.AUTH_ONLY_ALLOWLIST:
            assert client.request(
                method,
                path,
                headers=no_perm_hdr,
                json={} if method in {"POST", "PUT", "PATCH"} else None,
            ).status_code == 403, f"{method} {path} must return 403 for zero-permission user"
        for rc in ALL_9:
            res = client.request(method, path, headers=hdrs[rc], json={} if method in {"POST", "PUT", "PATCH"} else None)
            if rc in allowed:
                _assert_allowed_response(res, method, path, rc)
            else:
                assert res.status_code == 403, f"{method} {path} expected 403 for {rc}, got {res.status_code}"

    # Smart upload: LOGISTICS_OPERATOR has master_data.create (no .edit) and MUST be allowed to extract supplier entities
    lo_user = rbac_db.query(User).filter_by(username="b25_logistics_operator").one()
    co_user = rbac_db.query(User).filter_by(username="b25_customs_officer").one()
    check_module_extract_permission(rbac_db, lo_user, "supplier-entity")  # must not raise
    with pytest.raises(Exception) as exc_info:
        check_module_extract_permission(rbac_db, co_user, "supplier-entity")
    assert getattr(exc_info.value, "status_code", None) == 403


def test_write_route_inventory_guard_detects_unprotected_post():
    """Verify the automated inventory guard fails when an unprotected POST route is mounted."""
    dummy_app = FastAPI()
    dummy_router = APIRouter(prefix="/api/v1/test-guard", dependencies=[Depends(get_current_user)])

    @dummy_router.post("/leaky-write")
    def leaky_write():
        return {"ok": True}

    dummy_app.include_router(dummy_router)

    found_unprotected_writes = [
        f"{m} {p}"
        for route, p, _prot, rbac_prot in coverage_guard._walk(dummy_app.routes)
        for m in sorted(route.methods or [])
        if m in coverage_guard.WRITE_METHODS
        and (m, p) not in coverage_guard.PUBLIC_ROUTES
        and (m, p) not in coverage_guard.AUTH_ONLY_ALLOWLIST
        and not rbac_prot
    ]
    assert found_unprotected_writes == ["POST /api/v1/test-guard/leaky-write"]


def test_upgrade_database_with_custom_roles_and_user_overrides_preserves_customizations(tmp_path):
    """
    Requirement (c): Simulate upgrading a pre-RBAC-176 SQLite DB copy containing custom non-system roles,
    users assigned to those custom roles, and explicit UserPermission grant/revoke overrides.
    """
    db_file = tmp_path / "pre_rbac_176_custom_roles.db"
    engine = create_engine(f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = SessionLocal()
    try:
        # 1. Seed a pre-RBAC-176 state (remove master_data.create, master_data.delete, and the new batch marker)
        seed_rbac(db)
        new_codes = {"master_data.create", "master_data.delete", "customs_clearance.reconcile_components"}
        for p in db.query(Permission).filter(Permission.permission_code.in_(new_codes)).all():
            db.query(RolePermission).filter_by(permission_id=p.permission_id).delete()
            db.query(UserPermission).filter_by(permission_id=p.permission_id).delete()
            db.delete(p)

        # Simulate pre-RBAC-176 built-in roles not having master_data.edit yet
        md_edit = db.query(Permission).filter_by(permission_code="master_data.edit").one()
        for rc in ("GENERAL_MANAGER", "OPERATIONS_MANAGER", "FINANCE_OFFICER", "LOGISTICS_OPERATOR"):
            role = db.query(Role).filter_by(role_code=rc).one()
            db.query(RolePermission).filter_by(role_id=role.role_id, permission_id=md_edit.permission_id).delete()

        marker = db.query(SystemParameter).filter_by(param_key=RBAC_GRANT_BATCHES_KEY).one()
        pre_batches = [
            b for b in (marker.param_value or "").split(",")
            if b and b != "2026-12-19-rbac176-master-data-edit-grants"
        ]
        marker.param_value = ",".join(sorted(pre_batches))
        db.commit()

        # 2. Add two custom non-system roles + assigned users
        p_md_view = db.query(Permission).filter_by(permission_code="master_data.view").one()
        p_reports_view = db.query(Permission).filter_by(permission_code="reports.view").one()
        p_if_view = db.query(Permission).filter_by(permission_code="import_files.view").one()

        custom_analyst = Role(
            role_code="CUSTOM_PRICING_ANALYST",
            name_en="Custom Pricing Analyst",
            name_ar="محلل تسعير مخصص",
            description="Custom role that must survive seed_rbac unchanged",
            is_system_role=False,
            is_active=True,
        )
        custom_regional = Role(
            role_code="CUSTOM_REGIONAL_VIEWER",
            name_en="Custom Regional Viewer",
            name_ar="مشاهد إقليمي مخصص",
            description="Second custom role",
            is_system_role=False,
            is_active=True,
        )
        db.add_all([custom_analyst, custom_regional])
        db.flush()

        db.add_all([
            RolePermission(role_id=custom_analyst.role_id, permission_id=p_md_view.permission_id),
            RolePermission(role_id=custom_analyst.role_id, permission_id=md_edit.permission_id),
            RolePermission(role_id=custom_analyst.role_id, permission_id=p_reports_view.permission_id),
            RolePermission(role_id=custom_regional.role_id, permission_id=p_md_view.permission_id),
            RolePermission(role_id=custom_regional.role_id, permission_id=p_if_view.permission_id),
        ])

        analyst_user = User(
            username="custom_analyst_u1",
            email="analyst@sorour.test",
            full_name="Analyst User",
            hashed_password=hash_password("Pass123!"),
            role="CUSTOM_PRICING_ANALYST",
            role_id=custom_analyst.role_id,
            is_active=True,
        )
        regional_user = User(
            username="custom_regional_u1",
            email="regional@sorour.test",
            full_name="Regional User",
            hashed_password=hash_password("Pass123!"),
            role="CUSTOM_REGIONAL_VIEWER",
            role_id=custom_regional.role_id,
            is_active=True,
        )
        lo_user = _create_user(db, "upgrade_lo_override", "LOGISTICS_OPERATOR")
        fo_user = _create_user(db, "upgrade_fo_revoke", "FINANCE_OFFICER")
        db.add_all([analyst_user, regional_user])
        db.flush()

        # Explicit per-user grant (LO gets master_data.edit individually) & revoke (FO loses reports.view individually)
        db.add_all([
            UserPermission(user_id=lo_user.user_id, permission_id=md_edit.permission_id, is_granted=True),
            UserPermission(user_id=fo_user.user_id, permission_id=p_reports_view.permission_id, is_granted=False),
        ])
        db.commit()

        invalidate_permission_cache()
        assert get_user_effective_permissions(db, analyst_user.user_id) == {
            "master_data.view", "master_data.edit", "reports.view"
        }
        assert get_user_effective_permissions(db, regional_user.user_id) == {
            "master_data.view", "import_files.view"
        }

        # 3. Run RBAC-176 upgrade (seed_rbac) twice
        first = seed_rbac(db)
        assert first["permissions_added"] == 3
        assert first["roles_added"] == 0

        second = seed_rbac(db)
        assert second["permissions_added"] == 0
        assert second["roles_added"] == 0
        assert second["role_permissions_linked"] == 0
        assert second["users_migrated"] == 0

        invalidate_permission_cache()

        # 4. Assert custom roles & users are 100% preserved
        db.refresh(custom_analyst)
        db.refresh(custom_regional)
        assert custom_analyst.is_system_role is False
        assert custom_analyst.is_active is True
        assert custom_regional.is_system_role is False
        assert get_user_effective_permissions(db, analyst_user.user_id) == {
            "master_data.view", "master_data.edit", "reports.view"
        }
        assert get_user_effective_permissions(db, regional_user.user_id) == {
            "master_data.view", "import_files.view"
        }

        # 5. Assert explicit UserPermission grant/revoke overrides survived untouched
        lo_eff = get_user_effective_permissions(db, lo_user.user_id)
        fo_eff = get_user_effective_permissions(db, fo_user.user_id)
        assert "master_data.create" in lo_eff
        assert "master_data.edit" in lo_eff  # preserved explicit grant override
        assert "reports.view" not in fo_eff  # preserved explicit revoke override
        assert "master_data.create" in fo_eff
        assert "master_data.edit" in fo_eff

        # 6. Assert built-in roles received owner-approved grants (and LO role itself did NOT get .edit)
        lo_role = db.query(Role).filter_by(role_code="LOGISTICS_OPERATOR").one()
        lo_role_codes = {
            rp.permission.permission_code for rp in db.query(RolePermission).filter_by(role_id=lo_role.role_id).all()
        }
        assert "master_data.create" in lo_role_codes
        assert "master_data.edit" not in lo_role_codes
        assert "master_data.delete" not in lo_role_codes

        for rc in ("GENERAL_MANAGER", "OPERATIONS_MANAGER", "FINANCE_OFFICER"):
            r = db.query(Role).filter_by(role_code=rc).one()
            codes = {rp.permission.permission_code for rp in db.query(RolePermission).filter_by(role_id=r.role_id).all()}
            assert {"master_data.view", "master_data.create", "master_data.edit"} <= codes
            assert "master_data.delete" not in codes

        assert "2026-12-19-rbac176-master-data-edit-grants" in (
            db.query(SystemParameter).filter_by(param_key=RBAC_GRANT_BATCHES_KEY).one().param_value or ""
        )
    finally:
        db.close()
        engine.dispose()
        invalidate_permission_cache()


# ---------------------------------------------------------------------------
# Parametrized real-seed coverage for the 22 RBAC-176 write routes that were
# missing from the initial matrix above (401 / 403 / non-403 via real JWTs).
# ---------------------------------------------------------------------------
_ALL_EXTRACT_ROLES = {
    "ADMIN",
    "GENERAL_MANAGER",
    "OPERATIONS_MANAGER",
    "LOGISTICS_OPERATOR",
    "CUSTOMS_OFFICER",
    "FINANCE_OFFICER",
    "CUSTOMS_BROKER",
}
_OPERATIONAL_EXTRACT_ROLES = {
    "ADMIN",
    "GENERAL_MANAGER",
    "OPERATIONS_MANAGER",
    "LOGISTICS_OPERATOR",
    "CUSTOMS_OFFICER",
    "CUSTOMS_BROKER",
}
_DEMURRAGE_VIEW_ROLES = set(ALL_9) - {"FINANCE_OFFICER"}
_DEMURRAGE_MANAGE_ROLES = {"ADMIN", "OPERATIONS_MANAGER", "LOGISTICS_OPERATOR"}

MISSING_22_WRITE_SPECS = [
    # Batch 1 — smart_email_listener preview aliases (import_files.view -> ALL_9)
    ("POST", "/api/v1/smart-email/parse-preview", set(ALL_9)),
    ("POST", "/smart-email/parse-preview", set(ALL_9)),
    # Batch 2 — external_service_providers import & simulation what-if
    ("POST", "/api/v1/external-service-providers/import-excel", MD_EDIT_4),
    ("POST", "/api/v1/simulation/what-if", set(ALL_9)),
    # Batch 3 — import_companies & suppliers import-excel, currencies calculators
    ("POST", "/api/v1/import-companies/import-excel", MD_EDIT_4),
    ("POST", "/api/v1/suppliers/import-excel", MD_EDIT_4),
    ("POST", "/api/v1/currencies/convert", set(ALL_9)),
    ("POST", "/api/v1/currencies/gain-loss", set(ALL_9)),
    # Batch 4 — incoterms compat trailing slashes & freight_data_connector remaining writes
    ("POST", "/api/v1/cost-items/", MD_CREATE_5),
    ("POST", "/api/v1/incoterm-responsibilities/", MD_CREATE_5),
    ("POST", "/api/v1/freight-data/sync-shaq-freight", _DEMURRAGE_MANAGE_ROLES),
    ("POST", "/api/v1/freight-data/demurrage-rules/sync", _DEMURRAGE_MANAGE_ROLES),
    ("POST", "/api/v1/freight-data/calculate-dual-demurrage", _DEMURRAGE_VIEW_ROLES),
    # Batch 5 — smart_document_upload (all 9 write routes, require_any_permission)
    ("POST", "/api/v1/smart-upload/upload", _ALL_EXTRACT_ROLES),
    ("POST", "/api/v1/smart-upload/upload/commercial_invoice", _ALL_EXTRACT_ROLES),
    ("POST", "/api/v1/smart-upload/parse/commercial_invoice", _ALL_EXTRACT_ROLES),
    ("POST", "/api/v1/smart-upload/parse-multi/commercial_invoice", _ALL_EXTRACT_ROLES),
    ("POST", "/api/v1/smart-upload/parse-text/commercial_invoice", _ALL_EXTRACT_ROLES),
    ("POST", "/api/v1/smart-upload/extract/commercial-invoice", _OPERATIONAL_EXTRACT_ROLES),
    ("POST", "/api/v1/smart-upload/extract/bill-of-lading", _OPERATIONAL_EXTRACT_ROLES),
    ("POST", "/api/v1/smart-upload/extract/packing-list", _OPERATIONAL_EXTRACT_ROLES),
    ("POST", "/api/v1/smart-upload/cross-check/invoice-vs-bl", _OPERATIONAL_EXTRACT_ROLES),
]


@pytest.mark.parametrize(
    "method,path,allowed_roles",
    MISSING_22_WRITE_SPECS,
    ids=[f"{m}:{p}" for m, p, _ in MISSING_22_WRITE_SPECS],
)
def test_missing_22_rbac176_write_routes_real_seed(client, rbac_db, method, path, allowed_roles):
    """Every one of the 22 previously unparametrized RBAC-176 write routes: 401 / 403 (incl. zero-perm) / valid allowed."""
    hdrs = _role_headers_map(rbac_db, "m22")
    no_perm_hdr = _no_perm_headers(rbac_db, "m22")
    assert client.request(method, path).status_code == 401, f"{method} {path} must return 401 without token"
    assert client.request(method, path, headers=no_perm_hdr, json={}).status_code == 403, (
        f"{method} {path} must return 403 for zero-permission user"
    )
    for rc in ALL_9:
        res = client.request(method, path, headers=hdrs[rc], json={})
        if rc in allowed_roles:
            _assert_allowed_response(res, method, path, rc)
        else:
            assert res.status_code == 403, f"{method} {path} expected 403 for {rc}, got {res.status_code}"


def test_notifications_full_http_isolation(client, rbac_db):
    """Role isolation across /notifications, /paginated, /summary, /read, and /mark-all-read."""
    hdrs = _role_headers_map(rbac_db, "niso")
    now = datetime.now(timezone.utc)

    n_fin_crit = SystemNotification(
        title="Finance critical",
        message="Only finance and admin",
        severity="CRITICAL",
        category="FINANCIAL",
        target_role="FINANCE_OFFICER",
        is_read=False,
        created_at=now,
        updated_at=now,
    )
    n_lo_warn = SystemNotification(
        title="Logistics warning",
        message="Only logistics and admin",
        severity="WARNING",
        category="OPERATIONS",
        target_role="LOGISTICS_OPERATOR",
        is_read=False,
        created_at=now,
        updated_at=now,
    )
    n_all_info = SystemNotification(
        title="System info",
        message="Visible to all roles",
        severity="INFO",
        category="SYSTEM",
        target_role="ALL",
        is_read=False,
        created_at=now,
        updated_at=now,
    )
    rbac_db.add_all([n_fin_crit, n_lo_warn, n_all_info])
    rbac_db.commit()
    for obj in (n_fin_crit, n_lo_warn, n_all_info):
        rbac_db.refresh(obj)

    # 1. GET /notifications (list) + ?target_role= spoofing (returns intersection with allowed_roles -> ALL only, never FINANCE_OFFICER)
    lo_ids = {r["notification_id"] for r in client.get("/api/v1/notifications", headers=hdrs["LOGISTICS_OPERATOR"]).json()}
    assert lo_ids == {n_lo_warn.notification_id, n_all_info.notification_id}
    lo_spoof_ids = {
        r["notification_id"]
        for r in client.get("/api/v1/notifications?target_role=FINANCE_OFFICER", headers=hdrs["LOGISTICS_OPERATOR"]).json()
    }
    assert lo_spoof_ids == {n_all_info.notification_id}
    assert n_fin_crit.notification_id not in lo_spoof_ids
    admin_ids = {r["notification_id"] for r in client.get("/api/v1/notifications", headers=hdrs["ADMIN"]).json()}
    assert admin_ids == {n_fin_crit.notification_id, n_lo_warn.notification_id, n_all_info.notification_id}

    # 2. GET /notifications/paginated
    lo_page = client.get("/api/v1/notifications/paginated", headers=hdrs["LOGISTICS_OPERATOR"])
    assert lo_page.status_code == 200
    assert {r["notification_id"] for r in lo_page.json()["items"]} == {n_lo_warn.notification_id, n_all_info.notification_id}
    lo_spoof_page = client.get(
        "/api/v1/notifications/paginated?target_role=FINANCE_OFFICER",
        headers=hdrs["LOGISTICS_OPERATOR"],
    )
    assert lo_spoof_page.status_code == 200
    assert {r["notification_id"] for r in lo_spoof_page.json()["items"]} == {n_all_info.notification_id}
    admin_page = client.get("/api/v1/notifications/paginated", headers=hdrs["ADMIN"])
    assert admin_page.status_code == 200
    assert {r["notification_id"] for r in admin_page.json()["items"]} == {
        n_fin_crit.notification_id,
        n_lo_warn.notification_id,
        n_all_info.notification_id,
    }

    # 3. GET /notifications/summary
    lo_sum = client.get("/api/v1/notifications/summary", headers=hdrs["LOGISTICS_OPERATOR"]).json()
    assert lo_sum["total_count"] == 2
    assert lo_sum["unread_count"] == 2
    assert lo_sum["critical_count"] == 0
    assert lo_sum["warning_count"] == 1
    lo_spoof_sum = client.get(
        "/api/v1/notifications/summary?target_role=FINANCE_OFFICER",
        headers=hdrs["LOGISTICS_OPERATOR"],
    ).json()
    assert lo_spoof_sum["total_count"] == 1  # ALL only; FINANCE_OFFICER critical excluded
    assert lo_spoof_sum["unread_count"] == 1
    assert lo_spoof_sum["critical_count"] == 0
    admin_sum = client.get("/api/v1/notifications/summary", headers=hdrs["ADMIN"]).json()
    assert admin_sum["total_count"] == 3
    assert admin_sum["unread_count"] == 3
    assert admin_sum["critical_count"] == 1
    assert admin_sum["warning_count"] == 1

    # 4. PATCH /notifications/{id}/read (anti-IDOR: 404 hides existence of other roles' notifications)
    assert client.patch(f"/api/v1/notifications/{n_fin_crit.notification_id}/read", headers=hdrs["LOGISTICS_OPERATOR"]).status_code == 404
    assert client.patch(f"/api/v1/notifications/{n_lo_warn.notification_id}/read", headers=hdrs["FINANCE_OFFICER"]).status_code == 404
    assert client.patch(f"/api/v1/notifications/{n_lo_warn.notification_id}/read", headers=hdrs["LOGISTICS_OPERATOR"]).status_code == 200
    rbac_db.refresh(n_fin_crit)
    rbac_db.refresh(n_lo_warn)
    assert n_lo_warn.is_read is True
    assert n_fin_crit.is_read is False

    # 5. POST /notifications/mark-all-read (spoofed target_role marks only ALL, never FINANCE_OFFICER)
    spoof_res = client.post(
        "/api/v1/notifications/mark-all-read?target_role=FINANCE_OFFICER",
        headers=hdrs["LOGISTICS_OPERATOR"],
    )
    assert spoof_res.status_code == 200
    assert spoof_res.json()["count"] == 1  # only n_all_info
    rbac_db.refresh(n_fin_crit)
    rbac_db.refresh(n_all_info)
    assert n_all_info.is_read is True
    assert n_fin_crit.is_read is False

    # Repeat mark-all-read by LO touches 0 rows (n_fin_crit remains unread)
    own_res = client.post("/api/v1/notifications/mark-all-read", headers=hdrs["LOGISTICS_OPERATOR"])
    assert own_res.status_code == 200
    assert own_res.json()["count"] == 0
    rbac_db.refresh(n_fin_crit)
    assert n_fin_crit.is_read is False

    # ADMIN marks remaining finance notification read
    adm_res = client.post("/api/v1/notifications/mark-all-read", headers=hdrs["ADMIN"])
    assert adm_res.status_code == 200
    assert adm_res.json()["count"] == 1
    rbac_db.refresh(n_fin_crit)
    assert n_fin_crit.is_read is True


def test_notifications_ws_broadcast_role_isolation(client, rbac_db, monkeypatch):
    """WebSocket broadcast must deliver FINANCE_OFFICER alerts to FINANCE_OFFICER and ADMIN only, never LOGISTICS_OPERATOR."""
    import json
    from modules.notifications.websocket_manager import websocket_manager

    # authenticate_ws_token opens its own SessionLocal: bind it to the in-memory test DB
    monkeypatch.setattr(auth_permissions, "SessionLocal", sessionmaker(bind=rbac_db.get_bind()))

    hdrs = _role_headers_map(rbac_db, "wsiso")
    fin_token = hdrs["FINANCE_OFFICER"]["Authorization"].split()[1]
    lo_token = hdrs["LOGISTICS_OPERATOR"]["Authorization"].split()[1]
    adm_token = hdrs["ADMIN"]["Authorization"].split()[1]

    with (
        client.websocket_connect("/api/v1/notifications/ws") as ws_fin,
        client.websocket_connect("/api/v1/notifications/ws") as ws_lo,
        client.websocket_connect("/api/v1/notifications/ws") as ws_adm,
    ):
        for ws, tok in ((ws_fin, fin_token), (ws_lo, lo_token), (ws_adm, adm_token)):
            ws.send_text(json.dumps({"type": "auth", "token": tok}))
            assert ws.receive_json() == {"event": "auth_ok"}

        # ADMIN creates a FINANCE_OFFICER-only notification -> triggers websocket_manager.broadcast
        create_res = client.post(
            "/api/v1/notifications",
            headers=hdrs["ADMIN"],
            json={
                "title": "Secret Finance Alert",
                "message": "Only finance and admin should receive this",
                "severity": "CRITICAL",
                "category": "FINANCIAL",
                "target_role": "FINANCE_OFFICER",
            },
        )
        assert create_res.status_code == 201

        fin_msg = ws_fin.receive_json()
        adm_msg = ws_adm.receive_json()
        assert fin_msg["event"] == "NEW_NOTIFICATION"
        assert adm_msg["event"] == "NEW_NOTIFICATION"

        # Send ping on LO socket: if a leaked broadcast was queued ahead of pong, we receive it instead of pong!
        ws_lo.send_text("ping")
        lo_next = ws_lo.receive_json()
        assert lo_next == {"event": "pong"}, f"WebSocket leaked FINANCE_OFFICER notification to LOGISTICS_OPERATOR: {lo_next}"

    assert len(websocket_manager.active_connections) == 0


def test_system_alert_ws_broadcast_admin_only_isolation(client, rbac_db, monkeypatch):
    """SYSTEM_ALERT dispatched by alert_dispatcher.send_toast must go to ADMIN only, matching target_role='ADMIN' storage."""
    import json
    import subprocess
    from modules.notifications.websocket_manager import websocket_manager
    from modules.system_observability.alert_dispatcher import AlertPayload, alert_dispatcher

    monkeypatch.setattr(auth_permissions, "SessionLocal", sessionmaker(bind=rbac_db.get_bind()))
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: subprocess.CompletedProcess(a, 0, stdout="", stderr=""))

    captured_targets = []
    orig_broadcast = websocket_manager.broadcast

    async def _spy_broadcast(message, target_role=None):
        captured_targets.append((message.get("type"), target_role))
        return await orig_broadcast(message, target_role=target_role)

    monkeypatch.setattr(websocket_manager, "broadcast", _spy_broadcast)

    hdrs = _role_headers_map(rbac_db, "sysalert")
    adm_token = hdrs["ADMIN"]["Authorization"].split()[1]
    gm_token = hdrs["GENERAL_MANAGER"]["Authorization"].split()[1]
    lo_token = hdrs["LOGISTICS_OPERATOR"]["Authorization"].split()[1]

    with (
        client.websocket_connect("/api/v1/notifications/ws") as ws_adm,
        client.websocket_connect("/api/v1/notifications/ws") as ws_gm,
        client.websocket_connect("/api/v1/notifications/ws") as ws_lo,
    ):
        for ws, tok in ((ws_adm, adm_token), (ws_gm, gm_token), (ws_lo, lo_token)):
            ws.send_text(json.dumps({"type": "auth", "token": tok}))
            assert ws.receive_json() == {"event": "auth_ok"}

        payload = AlertPayload(
            condition_key="TEST_SYS_ALERT_ISO",
            title="Admin Only Health Alert",
            message="Internal DB diagnostics",
            severity="CRITICAL",
            channels=["TOAST"],
            target_tab="deep-health",
        )

        async def _send_in_loop():
            import asyncio
            alert_dispatcher.send_toast(payload)
            await asyncio.sleep(0.05)

        client.portal.call(_send_in_loop)

        assert captured_targets == [("SYSTEM_ALERT", "ADMIN")]
        adm_msg = ws_adm.receive_json()
        assert adm_msg["type"] == "SYSTEM_ALERT"
        assert adm_msg["alert"]["condition_key"] == "TEST_SYS_ALERT_ISO"

        for role_label, ws in (("GENERAL_MANAGER", ws_gm), ("LOGISTICS_OPERATOR", ws_lo)):
            ws.send_text("ping")
            nxt = ws.receive_json()
            assert nxt == {"event": "pong"}, f"SYSTEM_ALERT leaked to {role_label}: {nxt}"

    assert len(websocket_manager.active_connections) == 0


# ---------------------------------------------------------------------------
# Parametrized real-seed coverage for the remaining 37 write routes across
# the 5 batches (bringing test_rbac_176_coverage_and_upgrade.py to 107/107).
# ---------------------------------------------------------------------------
_TRADE_FINANCE_VIEW_ROLES = {"ADMIN", "GENERAL_MANAGER", "FINANCE_OFFICER", "AUDITOR_VIEWER"}
_IMPORT_DOC_UPLOAD_ROLES = {
    "ADMIN",
    "OPERATIONS_MANAGER",
    "LOGISTICS_OPERATOR",
    "CUSTOMS_OFFICER",
    "CUSTOMS_BROKER",
}
_IMPORT_FILES_EDIT_ROLES = {"ADMIN", "OPERATIONS_MANAGER", "LOGISTICS_OPERATOR"}
_CARGO_SHIPPING_UPDATE_ROLES = {"ADMIN", "OPERATIONS_MANAGER", "LOGISTICS_OPERATOR"}
_MANAGER_OR_ADMIN_ROLES = {"ADMIN", "GENERAL_MANAGER"}

REMAINING_37_WRITE_SPECS = [
    # Batch 1 — smart_email_listener (6), system_observability (3), notifications (2)
    ("POST", "/api/v1/smart-email/settings", ADMIN_ONLY),
    ("POST", "/api/v1/smart-email/test-connection", ADMIN_ONLY),
    ("POST", "/api/v1/smart-email/send-email", ADMIN_ONLY),
    ("POST", "/smart-email/settings", ADMIN_ONLY),
    ("POST", "/smart-email/test-connection", ADMIN_ONLY),
    ("POST", "/smart-email/send-email", ADMIN_ONLY),
    ("POST", "/api/v1/system/observability/alerts/test-trigger", ADMIN_ONLY),
    ("POST", "/api/v1/system/observability/alerts/reset-cooldown", ADMIN_ONLY),
    ("POST", "/api/v1/system/observability/daily-report/generate?deliver=false", ADMIN_ONLY),
    ("POST", "/api/v1/notifications", ADMIN_ONLY),
    ("POST", "/api/v1/notifications/trigger-expiry-check?force=false", ADMIN_ONLY),
    # Batch 2 — projects (5): create=MD_CREATE_5, edit/import=MD_EDIT_4, delete/restore=ADMIN_ONLY
    ("POST", "/api/v1/projects/import-excel", MD_EDIT_4),
    ("POST", "/api/v1/projects", MD_CREATE_5),
    ("PUT", "/api/v1/projects/999999", MD_EDIT_4),
    ("DELETE", "/api/v1/projects/999999", ADMIN_ONLY),
    ("POST", "/api/v1/projects/999999/restore", ADMIN_ONLY),
    # Batch 3 — suppliers (3), currencies (3)
    ("POST", "/api/v1/suppliers/999999/ledger/sync", ADMIN_ONLY),
    ("POST", "/api/v1/suppliers/999999/credit-limit/check", _TRADE_FINANCE_VIEW_ROLES),
    ("PUT", "/api/v1/suppliers/999999/credit-limit", ADMIN_ONLY),
    ("POST", "/api/v1/currencies/rates", MD_EDIT_4),
    ("POST", "/api/v1/currencies/sync-cbe", MD_EDIT_4),
    ("POST", "/api/v1/currencies/import-cbe-excel", MD_EDIT_4),
    # Batch 4 — expense_catalog (2), transport_locations (5), master_items (3), certifications (3)
    ("POST", "/api/v1/expense-catalog/broker-mappings/remember", MD_EDIT_4),
    ("DELETE", "/api/v1/expense-catalog/broker-mappings/forget?raw_item_name=NO_SUCH", ADMIN_ONLY),
    ("POST", "/api/v1/transport-locations/import-excel", MD_EDIT_4),
    ("POST", "/api/v1/transport-locations", MD_CREATE_5),
    ("PUT", "/api/v1/transport-locations/999999", MD_EDIT_4),
    ("DELETE", "/api/v1/transport-locations/999999", ADMIN_ONLY),
    ("POST", "/api/v1/transport-locations/999999/restore", ADMIN_ONLY),
    ("POST", "/api/v1/master-items", MD_CREATE_5),
    ("PUT", "/api/v1/master-items/999999", MD_EDIT_4),
    ("DELETE", "/api/v1/master-items/999999", ADMIN_ONLY),
    ("POST", "/api/v1/certifications/records", MD_CREATE_5),
    ("PUT", "/api/v1/certifications/records/999999", MD_EDIT_4),
    ("DELETE", "/api/v1/certifications/records/999999", ADMIN_ONLY),
    # Batch 5 — production_sync (4), smart_document_upload (3), recalculation (1)
    ("POST", "/api/v1/production-sync/sync-to-prod", ADMIN_ONLY),
    ("POST", "/api/v1/production-sync/pull-to-dev", ADMIN_ONLY),
    ("POST", "/api/v1/production-sync/backup?target=dev", ADMIN_ONLY),
    ("POST", "/api/v1/production-sync/restore?filename=nope.db&target=dev", ADMIN_ONLY),
    ("DELETE", "/api/v1/smart-upload/sessions/999999", _IMPORT_DOC_UPLOAD_ROLES),
    ("POST", "/api/v1/smart-upload/apply/commercial-invoice", _IMPORT_FILES_EDIT_ROLES),
    ("POST", "/api/v1/smart-upload/apply/bill-of-lading", _CARGO_SHIPPING_UPDATE_ROLES),
    ("POST", "/api/v1/recalculation/apply", _MANAGER_OR_ADMIN_ROLES),
]


@pytest.mark.parametrize(
    "method,path,allowed_roles",
    REMAINING_37_WRITE_SPECS,
    ids=[f"{m}:{p}" for m, p, _ in REMAINING_37_WRITE_SPECS],
)
def test_remaining_37_batch_write_routes_real_seed(client, rbac_db, monkeypatch, method, path, allowed_roles):
    """Real-seed 401 / 403 / non-403 matrix for the remaining 37 write routes across all 5 batches."""
    from fastapi import HTTPException
    from modules.currencies.service import CurrencyService
    from modules.production_sync.service import ProductionSyncService
    from modules.system_observability.alert_dispatcher import alert_dispatcher
    from modules.system_observability.daily_report_service import DailyReportService

    # Stub only side-effectful external/disk service bodies (never auth or DB permission checks).
    def _stub_400(*_args, **_kwargs):
        raise HTTPException(status_code=400, detail="stubbed side effect for auth test")

    monkeypatch.setattr(ProductionSyncService, "sync_dev_to_prod", _stub_400)
    monkeypatch.setattr(ProductionSyncService, "pull_prod_to_dev", _stub_400)
    monkeypatch.setattr(ProductionSyncService, "create_manual_backup", _stub_400)
    monkeypatch.setattr(ProductionSyncService, "restore_backup", _stub_400)
    monkeypatch.setattr(CurrencyService, "sync_from_cbe", _stub_400)
    monkeypatch.setattr(alert_dispatcher, "dispatch_alert", _stub_400)
    monkeypatch.setattr(alert_dispatcher, "reset_cooldown", _stub_400)
    monkeypatch.setattr(DailyReportService, "generate_report", _stub_400)

    hdrs = _role_headers_map(rbac_db, "r37")
    no_perm_hdr = _no_perm_headers(rbac_db, "r37")
    assert client.request(method, path).status_code == 401, f"{method} {path} must return 401 without token"
    assert client.request(
        method,
        path,
        headers=no_perm_hdr,
        json={} if method in {"POST", "PUT", "PATCH"} else None,
    ).status_code == 403, f"{method} {path} must return 403 for zero-permission user"
    for rc in ALL_9:
        res = client.request(
            method,
            path,
            headers=hdrs[rc],
            json={} if method in {"POST", "PUT", "PATCH"} else None,
        )
        if rc in allowed_roles:
            _assert_allowed_response(res, method, path, rc)
        else:
            assert res.status_code == 403, f"{method} {path} expected 403 for {rc}, got {res.status_code}"


def test_is_admin_user_fails_closed_on_legacy_role_conflict(client, rbac_db):
    """P0: When an RBAC Role is linked, assigned_role is authoritative over a stale legacy users.role='ADMIN'."""
    from modules.auth.permissions import is_admin_user

    # 1. Legacy/unsaved ADMIN without role_id still passes (backwards compatibility)
    transient_admin = User(username="tmp_admin", role="ADMIN", is_active=True)
    assert is_admin_user(transient_admin) is True

    # 2. Assigned non-ADMIN role overrides stale legacy users.role='ADMIN'
    lo_role = rbac_db.query(Role).filter_by(role_code="LOGISTICS_OPERATOR").one()
    stale_admin = User(
        username="stale_legacy_admin",
        email="stale_admin@sorour.test",
        full_name="Stale Admin",
        hashed_password=_TEST_PASSWORD_HASH,
        role="ADMIN",
        role_id=lo_role.role_id,
        is_active=True,
    )
    rbac_db.add(stale_admin)
    rbac_db.commit()
    rbac_db.refresh(stale_admin)
    assert is_admin_user(stale_admin) is False
    hdr_stale = _headers(stale_admin)
    assert client.delete("/api/v1/currencies/999999", headers=hdr_stale).status_code == 403
    assert client.get("/api/v1/production-sync/version-info", headers=hdr_stale).status_code == 403

    # 3. Assigned ADMIN role grants admin even if legacy string is non-ADMIN
    admin_role = rbac_db.query(Role).filter_by(role_code="ADMIN").one()
    real_admin = User(
        username="real_role_admin",
        email="real_admin@sorour.test",
        full_name="Real Admin",
        hashed_password=_TEST_PASSWORD_HASH,
        role="OPERATOR",
        role_id=admin_role.role_id,
        is_active=True,
    )
    rbac_db.add(real_admin)
    rbac_db.commit()
    rbac_db.refresh(real_admin)
    assert is_admin_user(real_admin) is True

    # 4. Inactive assigned ADMIN role fails closed
    inactive_admin_role = Role(
        role_code="ADMIN",
        name_en="Inactive Admin",
        name_ar="مدير معطل",
        is_system_role=True,
        is_active=False,
    )
    inact_user = User(username="inactive_role_admin", role="ADMIN", is_active=True)
    inact_user.assigned_role = inactive_admin_role
    assert is_admin_user(inact_user) is False


def test_authorized_crud_returns_exact_success_codes(client, rbac_db):
    """P0: Exact 200/201 acceptance checks on valid payloads (not just status_code != 403)."""
    hdrs = _role_headers_map(rbac_db, "exact")

    # 1. Transport Locations: LO creates (201), cannot edit (403) or delete (403);
    #    OM edits (200), cannot delete (403); ADMIN deletes (200) & restores (200).
    loc_create = client.post(
        "/api/v1/transport-locations",
        headers=hdrs["LOGISTICS_OPERATOR"],
        json={
            "un_locode": "EGPSD",
            "location_name": "Port Said East",
            "location_type": "Sea Port",
            "country": "Egypt",
            "city": "Port Said",
        },
    )
    assert loc_create.status_code == 201, loc_create.text
    loc_id = loc_create.json()["location_id"]
    loc_version = loc_create.json()["version"]

    assert (
        client.put(
            f"/api/v1/transport-locations/{loc_id}",
            headers=hdrs["LOGISTICS_OPERATOR"],
            json={"location_name": "Blocked Edit", "version": loc_version},
        ).status_code
        == 403
    )
    loc_update = client.put(
        f"/api/v1/transport-locations/{loc_id}",
        headers=hdrs["OPERATIONS_MANAGER"],
        json={"location_name": "Port Said Updated", "version": loc_version},
    )
    assert loc_update.status_code == 200
    loc_version = loc_update.json()["version"]
    assert client.delete(
        f"/api/v1/transport-locations/{loc_id}",
        params={"version": loc_version},
        headers=hdrs["OPERATIONS_MANAGER"],
    ).status_code == 403
    assert client.delete(
        f"/api/v1/transport-locations/{loc_id}",
        params={"version": loc_version},
        headers=hdrs["LOGISTICS_OPERATOR"],
    ).status_code == 403
    loc_delete = client.delete(
        f"/api/v1/transport-locations/{loc_id}",
        params={"version": loc_version},
        headers=hdrs["ADMIN"],
    )
    assert loc_delete.status_code == 200
    assert client.post(
        f"/api/v1/transport-locations/{loc_id}/restore",
        params={"version": loc_delete.json()["version"]},
        headers=hdrs["ADMIN"],
    ).status_code == 200

    # 2. Currencies: LO creates (201), FO edits (200), LO cannot edit/delete (403), ADMIN deletes/restores (200).
    cur_create = client.post(
        "/api/v1/currencies",
        headers=hdrs["LOGISTICS_OPERATOR"],
        json={"currency_code": "JPY", "currency_name": "Japanese Yen", "currency_symbol": "¥", "decimal_places": 0},
    )
    assert cur_create.status_code == 201, cur_create.text
    cur_id = cur_create.json()["currency_id"]

    assert (
        client.put(
            f"/api/v1/currencies/{cur_id}",
            headers=hdrs["LOGISTICS_OPERATOR"],
            json={"currency_name": "Blocked Yen"},
        ).status_code
        == 403
    )
    assert (
        client.put(
            f"/api/v1/currencies/{cur_id}",
            headers=hdrs["FINANCE_OFFICER"],
            json={"currency_name": "Japanese Yen Updated", "version": cur_create.json()["version"]},
        ).status_code
        == 200
    )
    assert client.delete(f"/api/v1/currencies/{cur_id}", headers=hdrs["FINANCE_OFFICER"]).status_code == 403
    assert client.delete(f"/api/v1/currencies/{cur_id}", headers=hdrs["ADMIN"]).status_code == 200
    assert client.post(f"/api/v1/currencies/{cur_id}/restore", headers=hdrs["ADMIN"]).status_code == 200

    # 3. Master Items: LO creates (201), cannot edit/delete (403); FO edits (200), cannot delete (403); ADMIN deletes (200).
    mi_create = client.post(
        "/api/v1/master-items",
        headers=hdrs["LOGISTICS_OPERATOR"],
        json={
            "item_code": "ITM-RBAC-001",
            "description_ar": "صمام اختبار",
            "description_en": "Test Valve",
        },
    )
    assert mi_create.status_code == 201, mi_create.text
    item_id = mi_create.json()["item_id"]
    item_version = mi_create.json()["version"]

    assert (
        client.put(
            f"/api/v1/master-items/{item_id}",
            headers=hdrs["LOGISTICS_OPERATOR"],
            json={"description_en": "Blocked Valve", "version": item_version},
        ).status_code
        == 403
    )
    mi_update = client.put(
        f"/api/v1/master-items/{item_id}",
        headers=hdrs["FINANCE_OFFICER"],
        json={"description_en": "Updated Valve", "version": item_version},
    )
    assert mi_update.status_code == 200
    item_version = mi_update.json()["version"]
    assert client.delete(
        f"/api/v1/master-items/{item_id}",
        params={"version": item_version},
        headers=hdrs["FINANCE_OFFICER"],
    ).status_code == 403
    assert client.delete(
        f"/api/v1/master-items/{item_id}",
        params={"version": item_version},
        headers=hdrs["LOGISTICS_OPERATOR"],
    ).status_code == 403
    assert client.delete(
        f"/api/v1/master-items/{item_id}",
        params={"version": item_version},
        headers=hdrs["ADMIN"],
    ).status_code == 200
