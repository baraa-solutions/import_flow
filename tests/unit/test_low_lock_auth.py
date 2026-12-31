"""Tests for LOW-LOCK-AUTH: effective_role_code inactive-role guard and require_lock_declaration_actor."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import database.models  # noqa: F401
import modules.auth.permissions as auth_permissions
from database.database import Base, get_db
from modules.auth.permissions import effective_role_code, invalidate_permission_cache
from modules.auth.security import create_access_token, hash_password
from modules.auth.seed_rbac import seed_rbac
from modules.customs_clearance.model import CustomsClearanceRecord
from modules.customs_clearance.router import (
    require_lock_declaration_actor,
    router as clearance_router,
)
from modules.import_companies.model import ImportCompany
from modules.import_files.model import ImportFile
from modules.suppliers.model import Supplier
from modules.users.model import Role, User


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setattr(auth_permissions, "ALLOW_DEV_AUTH_BYPASS", False)
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON;")
        cur.close()

    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    invalidate_permission_cache()

    db = SessionLocal()
    seed_rbac(db)
    db.add(ImportCompany(
        company_id=1,
        importer_id="IMP-LLA-001",
        importer_name="Lock Auth Co",
        vat_id="111-222-333",
        registration_number="REG-LLA",
        address="Cairo",
        country="Egypt",
        importer_id_expiry=date(2030, 1, 1),
        vat_id_expiry=date(2030, 1, 1),
        registration_expiry=date(2030, 1, 1),
    ))
    db.add(Supplier(
        supplier_id=1,
        supplier_code="SUP-LLA-001",
        company_name="Supplier LLA",
        supplier_type="Manufacturer",
        registration_type="VAT",
        foreign_exporter_id="DE111222333",
        foreign_exporter_country="Germany",
        foreign_exporter_country_code="DE",
        address="Hamburg",
        email="lla@supplier.de",
    ))
    db.flush()
    db.add(ImportFile(
        import_file_id=1,
        import_file_code="IMP-2026-LLA01",
        company_id=1,
        company_name="Lock Auth Co",
        supplier_id=1,
        supplier_name="Supplier LLA",
        incoterm_code="FOB",
        hs_code="84713000",
        status="Open",
        acid_number="9876543210987654321",
        acid_expiry_date=date.today() + timedelta(days=90),
        is_active=True,
    ))
    db.commit()
    db.close()

    app = FastAPI()
    app.include_router(clearance_router)

    def _override_db():
        s = SessionLocal()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _override_db
    client = TestClient(app, raise_server_exceptions=False)

    yield {"SessionLocal": SessionLocal, "client": client}

    invalidate_permission_cache()
    engine.dispose()


def _make_user(db, username: str, role_code: str, *, is_active: bool = True) -> tuple[User, dict]:
    role = db.query(Role).filter(Role.role_code == role_code).one()
    user = User(
        username=username,
        email=f"{username}@test.com",
        full_name=username,
        hashed_password=hash_password("Pass12345!"),
        role=role.role_code,
        role_id=role.role_id,
        is_active=is_active,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_access_token({"sub": str(user.user_id), "role": user.role, "tv": user.token_version})
    return user, {"Authorization": f"Bearer {token}"}


def _seed_clearance(db, code: str) -> CustomsClearanceRecord:
    rec = CustomsClearanceRecord(
        clearance_code=code,
        import_file_id=1,
        declaration_46_no=f"D46-{code}",
        declaration_46_date=datetime.now(timezone.utc),
        status="Under Customs Clearance",
        owner="tester",
        is_active=True,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return rec


def test_effective_role_code_deactivated_assigned_role_returns_none(env):
    db = env["SessionLocal"]()
    try:
        assert effective_role_code(None) is None

        # Active assigned roles work (assigned role wins over stale legacy role string).
        active_gm, _ = _make_user(db, "gm_active", "GENERAL_MANAGER")
        assert effective_role_code(active_gm) == "GENERAL_MANAGER"

        active_admin, _ = _make_user(db, "admin_active", "ADMIN")
        active_admin.role = "OPERATOR"
        db.commit()
        db.refresh(active_admin)
        assert effective_role_code(active_admin) == "ADMIN"

        # Deactivated assigned roles must return None (even for ADMIN / GENERAL_MANAGER with matching legacy role).
        for role_code in ("ADMIN", "GENERAL_MANAGER", "CUSTOMS_OFFICER"):
            role = db.query(Role).filter(Role.role_code == role_code).one()
            user, _ = _make_user(db, f"user_dead_{role_code.lower()}", role_code)
            role.is_active = False
            db.commit()
            db.refresh(user)
            assert effective_role_code(user) is None, f"deactivated {role_code} must return None"
            role.is_active = True
            db.commit()

        # Detached/mock assigned_role with is_active=None or missing is_active fails closed.
        none_active = SimpleNamespace(
            is_active=True,
            role="GENERAL_MANAGER",
            assigned_role=SimpleNamespace(is_active=None, role_code="GENERAL_MANAGER"),
        )
        assert effective_role_code(none_active) is None

        missing_active = SimpleNamespace(
            is_active=True,
            role="ADMIN",
            assigned_role=SimpleNamespace(role_code="ADMIN"),
        )
        assert effective_role_code(missing_active) is None

        # Legacy unlinked user (no assigned_role) still falls back to users.role.
        legacy = User(username="legacy_mgr", role="MANAGER", is_active=True)
        assert effective_role_code(legacy) == "MANAGER"
    finally:
        db.close()


@pytest.mark.parametrize("role_code", ["GENERAL_MANAGER", "ADMIN", "CUSTOMS_OFFICER"])
def test_require_lock_declaration_actor_allows_authorized_roles(env, role_code):
    from modules.audit_logs.model import AuditLog

    db = env["SessionLocal"]()
    try:
        user, headers = _make_user(db, f"allow_{role_code.lower()}", role_code)
        rec = _seed_clearance(db, f"CLR-ALLOW-{role_code}")
        assert require_lock_declaration_actor(db=db, current_user=user) is user
        rec_id = rec.customs_clearance_id
        rec_version = rec.version
    finally:
        db.close()

    resp = env["client"].post(f"/api/v1/customs-clearance/lock-declaration/{rec_id}?version={rec_version}", headers=headers)
    assert resp.status_code == 200, resp.text
    assert resp.json()["is_declaration_locked"] is True

    db = env["SessionLocal"]()
    try:
        audit = (
            db.query(AuditLog)
            .filter(
                AuditLog.entity_type == "CustomsClearanceRecord",
                AuditLog.entity_id == rec_id,
                AuditLog.action == "DECLARATION_LOCKED",
            )
            .first()
        )
        assert audit is not None, f"DECLARATION_LOCKED audit log missing for {role_code}"
        assert audit.performed_by == f"allow_{role_code.lower()}"
    finally:
        db.close()


@pytest.mark.parametrize("role_code", ["CUSTOMS_BROKER", "FINANCE_OFFICER", "LOGISTICS_OPERATOR", "AUDITOR_VIEWER", "WAREHOUSE_KEEPER"])
def test_require_lock_declaration_actor_denies_unauthorized_roles(env, role_code):
    db = env["SessionLocal"]()
    try:
        user, headers = _make_user(db, f"deny_{role_code.lower()}", role_code)
        rec = _seed_clearance(db, f"CLR-DENY-{role_code}")
        with pytest.raises(HTTPException) as exc:
            require_lock_declaration_actor(db=db, current_user=user)
        assert exc.value.status_code == 403
        rec_id = rec.customs_clearance_id
        rec_version = rec.version
    finally:
        db.close()

    resp = env["client"].post(f"/api/v1/customs-clearance/lock-declaration/{rec_id}?version={rec_version}", headers=headers)
    assert resp.status_code == 403, resp.text


def test_require_lock_declaration_actor_denies_update_only_perm_and_allows_release(env):
    from modules.audit_logs.model import AuditLog
    from modules.users.model import Permission, UserPermission

    db = env["SessionLocal"]()
    try:
        upd_perm = db.query(Permission).filter(Permission.permission_code == "customs_clearance.update").one()
        rel_perm = db.query(Permission).filter(Permission.permission_code == "customs_clearance.release").one()

        upd_user, upd_headers = _make_user(db, "upd_only_user", "AUDITOR_VIEWER")
        db.add(UserPermission(user_id=upd_user.user_id, permission_id=upd_perm.permission_id, is_granted=True))

        rel_user, rel_headers = _make_user(db, "rel_only_user", "AUDITOR_VIEWER")
        db.add(UserPermission(user_id=rel_user.user_id, permission_id=rel_perm.permission_id, is_granted=True))

        rec = _seed_clearance(db, "CLR-PERM-SPLIT")
        rec_id = rec.customs_clearance_id
        rec_version = rec.version
        db.commit()
        invalidate_permission_cache()
    finally:
        db.close()

    resp_upd = env["client"].post(f"/api/v1/customs-clearance/lock-declaration/{rec_id}?version={rec_version}", headers=upd_headers)
    assert resp_upd.status_code == 403, resp_upd.text

    resp_rel = env["client"].post(f"/api/v1/customs-clearance/lock-declaration/{rec_id}?version={rec_version}", headers=rel_headers)
    assert resp_rel.status_code == 200, resp_rel.text
    assert resp_rel.json()["is_declaration_locked"] is True

    db = env["SessionLocal"]()
    try:
        audit = (
            db.query(AuditLog)
            .filter(
                AuditLog.entity_type == "CustomsClearanceRecord",
                AuditLog.entity_id == rec_id,
                AuditLog.action == "DECLARATION_LOCKED",
            )
            .first()
        )
        assert audit is not None
        assert audit.performed_by == "rel_only_user"
    finally:
        db.close()


@pytest.mark.parametrize("role_code", ["ADMIN", "GENERAL_MANAGER"])
def test_require_lock_declaration_actor_denies_deactivated_assigned_role(env, role_code):
    db = env["SessionLocal"]()
    try:
        role = db.query(Role).filter(Role.role_code == role_code).one()
        user, headers = _make_user(db, f"dead_role_{role_code.lower()}", role_code)
        rec = _seed_clearance(db, f"CLR-DEADROLE-{role_code}")
        role.is_active = False
        db.commit()
        db.refresh(user)
        invalidate_permission_cache()

        with pytest.raises(HTTPException) as exc:
            require_lock_declaration_actor(db=db, current_user=user)
        assert exc.value.status_code == 403
        rec_id = rec.customs_clearance_id
        rec_version = rec.version
    finally:
        db.close()

    resp = env["client"].post(f"/api/v1/customs-clearance/lock-declaration/{rec_id}?version={rec_version}", headers=headers)
    assert resp.status_code == 403, resp.text


@pytest.mark.parametrize("role_code", ["ADMIN", "GENERAL_MANAGER", "CUSTOMS_OFFICER"])
def test_require_lock_declaration_actor_denies_inactive_user(env, role_code):
    db = env["SessionLocal"]()
    try:
        user, headers = _make_user(db, f"inactive_{role_code.lower()}", role_code, is_active=False)
        rec = _seed_clearance(db, f"CLR-INACT-{role_code}")

        with pytest.raises(HTTPException) as exc:
            require_lock_declaration_actor(db=db, current_user=user)
        assert exc.value.status_code == 403
        rec_id = rec.customs_clearance_id
        rec_version = rec.version
    finally:
        db.close()

    resp = env["client"].post(f"/api/v1/customs-clearance/lock-declaration/{rec_id}?version={rec_version}", headers=headers)
    assert resp.status_code in (401, 403), resp.text
