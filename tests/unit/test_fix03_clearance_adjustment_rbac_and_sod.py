"""
FIX-03 (OWN-03) comprehensive verification suite:
- Full 10 built-in roles x 5 actions matrix on post-lock customs declaration adjustments
- Custom role / direct UserPermission with financial_approval.approve denied (explicit role only)
- Deactivated user & deactivated assigned_role denied (_explicit_active_role_code)
- Triple SoD by stable users.user_id (ZERO admin bypass), username rename, casefold
- Legacy unmapped rows (*_user_id IS NULL) fail closed with 409 CC_ADJUSTMENT_LEGACY_IDENTITY_UNMAPPED
- 403-before-404 on approve-finance, approve-gm, reject
- Stage-bound rejection (DEC-F03-01) + creator/step-1 self-rejection denied
- SystemNotification rows per target role & AuditLog import_file_id/reason_note linkage
- DB CHECK constraints (uid SoD + allowed role snapshots) & ON DELETE SET NULL preserving snapshots
- seed_rbac: FINANCE_MANAGER permissions (includes customs_clearance.view & audit_logs.view,
  excludes payment_third_party.approve), zero auto-promotion
- Alembic single head (e7f9a1b3c5d8 over d6e8f0a2b4c7) + upgrade -> downgrade -> upgrade -> upgrade
- 4-catalog parity for the 5 new message codes
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import database.models  # noqa: F401
import modules.auth.permissions as auth_permissions
from database.database import Base, get_db
from modules.audit_logs.model import AuditLog
from modules.auth.permissions import invalidate_permission_cache
from modules.auth.security import create_access_token, hash_password
from modules.auth.seed_rbac import seed_rbac
from modules.common import system_messages as sm
from modules.currencies.model import Currency
from modules.customs_clearance import adjustment_service
from modules.customs_clearance.model import CustomsClearanceRecord, CustomsDeclarationAdjustment
from modules.customs_clearance.router import router as clearance_router
from modules.customs_clearance.schemas import CustomsDeclarationAdjustmentCreate
from modules.import_companies.model import ImportCompany
from modules.import_files.model import ImportFile
from modules.notifications.model import SystemNotification
from modules.users.model import Permission, Role, RolePermission, User, UserPermission

REPO_ROOT = Path(__file__).resolve().parents[2]
PREV_REV = "d6e8f0a2b4c7"
HEAD_REV = "e7f9a1b3c5d8"

ALL_10_ROLES = (
    "ADMIN",
    "GENERAL_MANAGER",
    "FINANCE_MANAGER",
    "OPERATIONS_MANAGER",
    "FINANCE_OFFICER",
    "LOGISTICS_OPERATOR",
    "CUSTOMS_OFFICER",
    "CUSTOMS_BROKER",
    "AUDITOR_VIEWER",
    "WAREHOUSE_KEEPER",
)

NEW_MSG_CODES = (
    "CC_ADJUSTMENT_CREATED_NOTIFY",
    "CC_ADJUSTMENT_FINANCE_APPROVED_NOTIFY",
    "CC_ADJUSTMENT_FINAL_APPROVED_NOTIFY",
    "CC_ADJUSTMENT_REJECTED_NOTIFY",
    "CC_ADJUSTMENT_LEGACY_IDENTITY_UNMAPPED",
)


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
    db.add(
        Currency(
            currency_id=1,
            currency_code="EGP",
            currency_name="Egyptian Pound",
            currency_symbol="EGP",
            is_active=True,
        )
    )
    db.add(
        ImportCompany(
            company_id=1,
            importer_name="Sorour Fix03 Co",
            entity_type="LOCAL_IMPORTER",
            address="Cairo",
            country="Egypt",
            importer_id="IMP-FIX03-001",
            registration_number="REG-FIX03",
            is_active=True,
        )
    )
    db.flush()
    db.add(
        ImportFile(
            import_file_id=10,
            import_file_code="IMP-FIX03-010",
            company_id=1,
            company_name="Sorour Fix03 Co",
            supplier_name="Fix03 Supplier",
            status="Open",
            is_active=True,
        )
    )
    db.add(
        CustomsClearanceRecord(
            customs_clearance_id=100,
            clearance_code="CC-FIX03-100",
            import_file_id=10,
            declaration_46_no="DEC46-FIX03-100",
            is_declaration_locked=True,
            is_active=True,
        )
    )
    db.commit()
    db.close()

    app = FastAPI()
    app.include_router(clearance_router)

    def _override_get_db():
        s = SessionLocal()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _override_get_db
    client = TestClient(app)
    yield {"engine": engine, "SessionLocal": SessionLocal, "client": client}
    invalidate_permission_cache()
    engine.dispose()


def _make_user(db, username: str, role_code: str, is_active: bool = True) -> tuple[User, dict]:
    role = db.query(Role).filter_by(role_code=role_code).one()
    legacy_role = "ADMIN" if role_code == "ADMIN" else ("MANAGER" if "MANAGER" in role_code else "OPERATOR")
    u = User(
        username=username,
        email=f"{username}@fix03.local",
        hashed_password=hash_password("Fix03Pass!"),
        full_name=username,
        role=legacy_role,
        role_id=role.role_id,
        is_active=is_active,
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    token = create_access_token(
        data={"sub": str(u.user_id), "role": u.role, "tv": u.token_version or 0}
    )
    return u, {"Authorization": f"Bearer {token}"}


def _create_adj(client, headers, cc_id: int = 100, amount: str = "250.00", reason: str = "FIX-03 adjustment"):
    return client.post(
        f"/api/v1/customs-clearance/adjustments/{cc_id}",
        headers=headers,
        json={
            "adjustment_type": "DUTY_DIFFERENCE",
            "amount_delta_egp": amount,
            "reason": reason,
        },
    )


def test_full_10_role_matrix_5_actions(env):
    SessionLocal = env["SessionLocal"]
    client = env["client"]

    expected_view = {
        "ADMIN",
        "GENERAL_MANAGER",
        "FINANCE_MANAGER",
        "OPERATIONS_MANAGER",
        "LOGISTICS_OPERATOR",
        "CUSTOMS_OFFICER",
        "CUSTOMS_BROKER",
        "AUDITOR_VIEWER",
    }
    expected_create = {"ADMIN", "CUSTOMS_OFFICER", "CUSTOMS_BROKER"}
    expected_step1 = {"FINANCE_MANAGER", "ADMIN", "OPERATIONS_MANAGER"}
    expected_step2 = {"GENERAL_MANAGER"}
    expected_reject_pending = expected_step1 | expected_step2
    expected_reject_fin_approved = {"GENERAL_MANAGER"}

    db = SessionLocal()
    try:
        users = {}
        for rc in ALL_10_ROLES:
            users[rc] = _make_user(db, f"u_{rc.lower()}", rc)
        _, seed_creator_h = _make_user(db, "seed_creator", "CUSTOMS_OFFICER")
        _, seed_step1_h = _make_user(db, "seed_step1", "FINANCE_MANAGER")
    finally:
        db.close()

    for rc in ALL_10_ROLES:
        _, h = users[rc]

        # 1. GET /adjustments/{cc_id}
        res_view = client.get("/api/v1/customs-clearance/adjustments/100", headers=h)
        assert (res_view.status_code == 200) == (rc in expected_view), (rc, res_view.status_code)
        if rc not in expected_view:
            assert res_view.status_code == 403

        # 2. POST /adjustments/{cc_id}
        res_create = _create_adj(client, h, reason=f"create by {rc}")
        assert (res_create.status_code == 201) == (rc in expected_create), (rc, res_create.status_code)
        if rc not in expected_create:
            assert res_create.status_code == 403

        # 3. approve-finance on fresh PENDING_APPROVAL adj created by seed_creator
        p1_data = _create_adj(client, seed_creator_h, reason=f"step1 target {rc}").json()
        p1 = p1_data["adjustment_id"]
        res_s1 = client.post(
            f"/api/v1/customs-clearance/adjustments/{p1}/approve-finance",
            headers=h,
            json={"version": p1_data["version"]},
        )
        assert (res_s1.status_code == 200) == (rc in expected_step1), (rc, res_s1.status_code)
        if rc not in expected_step1:
            assert res_s1.status_code == 403
            assert res_s1.json()["detail"]["code"] == "CC_ADJUSTMENT_APPROVAL_REQUIRED"

        # 4. approve-gm on fresh FINANCE_APPROVED adj
        p2_data = _create_adj(client, seed_creator_h, reason=f"step2 target {rc}").json()
        p2 = p2_data["adjustment_id"]
        p2_s1 = client.post(
            f"/api/v1/customs-clearance/adjustments/{p2}/approve-finance",
            headers=seed_step1_h,
            json={"version": p2_data["version"]},
        )
        assert p2_s1.status_code == 200
        res_s2 = client.post(
            f"/api/v1/customs-clearance/adjustments/{p2}/approve-gm",
            headers=h,
            json={"version": p2_s1.json()["version"]},
        )
        assert (res_s2.status_code == 200) == (rc in expected_step2), (rc, res_s2.status_code)
        if rc not in expected_step2:
            assert res_s2.status_code == 403
            assert res_s2.json()["detail"]["code"] == "CC_ADJUSTMENT_APPROVAL_REQUIRED"

        # 5a. reject on PENDING_APPROVAL
        rp_data = _create_adj(client, seed_creator_h, reason=f"reject pending {rc}").json()
        rp = rp_data["adjustment_id"]
        res_rp = client.post(
            f"/api/v1/customs-clearance/adjustments/{rp}/reject",
            headers=h,
            json={"version": rp_data["version"], "rejection_reason": "Reject pending check"},
        )
        assert (res_rp.status_code == 200) == (rc in expected_reject_pending), (rc, res_rp.status_code)

        # 5b. reject on FINANCE_APPROVED (DEC-F03-01: GENERAL_MANAGER ONLY)
        rf_data = _create_adj(client, seed_creator_h, reason=f"reject fin {rc}").json()
        rf = rf_data["adjustment_id"]
        rf_s1 = client.post(
            f"/api/v1/customs-clearance/adjustments/{rf}/approve-finance",
            headers=seed_step1_h,
            json={"version": rf_data["version"]},
        )
        assert rf_s1.status_code == 200
        res_rf = client.post(
            f"/api/v1/customs-clearance/adjustments/{rf}/reject",
            headers=h,
            json={"version": rf_s1.json()["version"], "rejection_reason": "Reject finance approved check"},
        )
        assert (res_rf.status_code == 200) == (rc in expected_reject_fin_approved), (rc, res_rf.status_code)


def test_custom_role_with_financial_approval_permission_denied(env):
    SessionLocal = env["SessionLocal"]
    client = env["client"]
    db = SessionLocal()
    try:
        perm = db.query(Permission).filter_by(permission_code="financial_approval.approve").one()
        custom_role = Role(
            role_code="CUSTOM_FIN_DELEGATE",
            name_en="Custom Finance Delegate",
            name_ar="مفوض مالي مخصص",
            is_system_role=False,
            is_active=True,
        )
        db.add(custom_role)
        db.flush()
        db.add(RolePermission(role_id=custom_role.role_id, permission_id=perm.permission_id))
        db.commit()

        _, custom_h = _make_user(db, "custom_delegate", "CUSTOM_FIN_DELEGATE")
        _, fin_off_h = _make_user(db, "fin_off_direct", "FINANCE_OFFICER")
        log_u, log_h = _make_user(db, "log_direct", "LOGISTICS_OPERATOR")
        db.add(UserPermission(user_id=log_u.user_id, permission_id=perm.permission_id, is_granted=True))
        db.commit()
        _, creator_h = _make_user(db, "creator_perm_test", "CUSTOMS_OFFICER")
    finally:
        db.close()

    adj_id = _create_adj(client, creator_h).json()["adjustment_id"]
    for label, h in (("custom_role", custom_h), ("finance_officer", fin_off_h), ("logistics_grant", log_h)):
        assert client.post(f"/api/v1/customs-clearance/adjustments/{adj_id}/approve-finance", headers=h).status_code == 403, label
        assert client.post(f"/api/v1/customs-clearance/adjustments/{adj_id}/approve-gm", headers=h).status_code == 403, label
        assert (
            client.post(
                f"/api/v1/customs-clearance/adjustments/{adj_id}/reject",
                headers=h,
                json={"rejection_reason": "No explicit role"},
            ).status_code
            == 403
        ), label


def test_deactivated_user_and_deactivated_role_denied(env):
    SessionLocal = env["SessionLocal"]
    client = env["client"]
    db = SessionLocal()
    try:
        inactive_fm, inactive_fm_h = _make_user(db, "inactive_fm", "FINANCE_MANAGER", is_active=False)
        assert adjustment_service._explicit_active_role_code(inactive_fm) is None
        assert adjustment_service.has_finance_approval_authority(db, inactive_fm) is False
        assert adjustment_service.has_gm_approval_authority(db, inactive_fm) is False
        assert adjustment_service.has_any_approval_authority(db, inactive_fm) is False

        # Active user whose assigned_role is deactivated
        gm_role = db.query(Role).filter_by(role_code="GENERAL_MANAGER").one()
        gm_u, gm_h = _make_user(db, "gm_with_dead_role", "GENERAL_MANAGER", is_active=True)
        gm_role.is_active = False
        db.commit()
        db.refresh(gm_u)
        assert adjustment_service._explicit_active_role_code(gm_u) is None
        assert adjustment_service.has_gm_approval_authority(db, gm_u) is False
        assert adjustment_service.has_any_approval_authority(db, gm_u) is False

        _, creator_h = _make_user(db, "creator_deact", "CUSTOMS_OFFICER")

        # Detached/mock role with is_active=None must fail closed
        from types import SimpleNamespace
        none_role_user = SimpleNamespace(
            is_active=True,
            assigned_role=SimpleNamespace(is_active=None, role_code="GENERAL_MANAGER"),
            role_id=99,
            role="GENERAL_MANAGER",
        )
        assert adjustment_service._explicit_active_role_code(none_role_user) is None
        assert adjustment_service.has_gm_approval_authority(db, none_role_user) is False
        assert adjustment_service.has_finance_approval_authority(db, none_role_user) is False
    finally:
        db.close()

    adj_id = _create_adj(client, creator_h).json()["adjustment_id"]
    assert client.post(f"/api/v1/customs-clearance/adjustments/{adj_id}/approve-finance", headers=inactive_fm_h).status_code in (401, 403)
    assert client.post(f"/api/v1/customs-clearance/adjustments/{adj_id}/approve-gm", headers=gm_h).status_code == 403
    assert (
        client.post(
            f"/api/v1/customs-clearance/adjustments/{adj_id}/reject",
            headers=gm_h,
            json={"rejection_reason": "Inactive role"},
        ).status_code
        == 403
    )


def test_triple_sod_username_rename_casefold_and_self_rejection(env):
    SessionLocal = env["SessionLocal"]
    client = env["client"]
    db = SessionLocal()
    try:
        admin_u, admin_h = _make_user(db, "alice_admin", "ADMIN")
        _, ops_h = _make_user(db, "ops_mgr", "OPERATIONS_MANAGER")
        gm_u, gm_h = _make_user(db, "gm_final", "GENERAL_MANAGER")
        _, creator_h = _make_user(db, "customs_maker", "CUSTOMS_OFFICER")
        admin_id = admin_u.user_id
        gm_id = gm_u.user_id
    finally:
        db.close()

    # Admin creates -> Admin renames username -> STILL blocked on approve-finance & reject by user_id!
    adj_id = _create_adj(client, admin_h, reason="Admin created adjustment").json()["adjustment_id"]
    db = SessionLocal()
    try:
        u = db.query(User).filter_by(user_id=admin_id).one()
        u.username = "alice_renamed"
        db.commit()
        renamed_token = create_access_token(
            data={"sub": str(u.user_id), "role": u.role, "tv": u.token_version or 0}
        )
        renamed_h = {"Authorization": f"Bearer {renamed_token}"}
    finally:
        db.close()

    sod_step1 = client.post(f"/api/v1/customs-clearance/adjustments/{adj_id}/approve-finance", headers=renamed_h)
    assert sod_step1.status_code == 403
    assert sod_step1.json()["detail"]["code"] == "CC_ADJUSTMENT_SOD_DENIED"

    sod_self_rej = client.post(
        f"/api/v1/customs-clearance/adjustments/{adj_id}/reject",
        headers=renamed_h,
        json={"rejection_reason": "Self reject attempt"},
    )
    assert sod_self_rej.status_code == 403
    assert sod_self_rej.json()["detail"]["code"] == "CC_ADJUSTMENT_SOD_DENIED"

    # OPERATIONS_MANAGER approves step 1 without any absence condition, then GM completes step 2
    ok1 = client.post(
        f"/api/v1/customs-clearance/adjustments/{adj_id}/approve-finance",
        headers=ops_h,
        json={"version": 1},
    )
    assert ok1.status_code == 200
    assert ok1.json()["finance_approved_by_role_code"] == "OPERATIONS_MANAGER"
    ok2 = client.post(
        f"/api/v1/customs-clearance/adjustments/{adj_id}/approve-gm",
        headers=gm_h,
        json={"version": ok1.json()["version"]},
    )
    assert ok2.status_code == 200
    assert ok2.json()["status"] == "APPROVED"
    assert ok2.json()["gm_approved_by_role_code"] == "GENERAL_MANAGER"

    # Direct service SoD check: creator == step-2 (GM) and step-1 == step-2 (GM) + casefold
    db = SessionLocal()
    try:
        gm_row = db.query(User).filter_by(user_id=gm_id).one()
        adj_gm_creator = CustomsDeclarationAdjustment(
            adjustment_code="ADJ-SOD-GM-C",
            customs_clearance_id=100,
            import_file_id=10,
            adjustment_type="OTHER",
            amount_delta_egp=Decimal("10.00"),
            reason="GM creator row",
            created_by="GM_FINAL",
            created_by_user_id=gm_id,
            created_by_role_code="GENERAL_MANAGER",
            finance_approved_by="someone_else",
            finance_approved_by_user_id=admin_id,
            finance_approved_by_role_code="ADMIN",
            status="FINANCE_APPROVED",
            is_active=True,
        )
        db.add(adj_gm_creator)
        db.commit()
        db.refresh(adj_gm_creator)
        with pytest.raises(Exception) as exc1:
            adjustment_service.approve_gm(db, adj_gm_creator.adjustment_id, gm_row)
        assert exc1.value.status_code == 403
        assert exc1.value.detail["code"] == "CC_ADJUSTMENT_SOD_DENIED"
        with pytest.raises(Exception) as exc2:
            adjustment_service.reject_adjustment(db, adj_gm_creator.adjustment_id, gm_row, "self reject gm")
        assert exc2.value.status_code == 403
        assert exc2.value.detail["code"] == "CC_ADJUSTMENT_SOD_DENIED"

        # Step-1 == Step-2 (via direct row with same user_id, different username)
        adj_gm_s1 = CustomsDeclarationAdjustment(
            adjustment_code="ADJ-SOD-GM-F",
            customs_clearance_id=100,
            import_file_id=10,
            adjustment_type="OTHER",
            amount_delta_egp=Decimal("10.00"),
            reason="GM step1 row",
            created_by="customs_maker",
            created_by_user_id=1,
            created_by_role_code="CUSTOMS_OFFICER",
            finance_approved_by="different_name",
            finance_approved_by_user_id=gm_id,
            finance_approved_by_role_code="OPERATIONS_MANAGER",
            status="FINANCE_APPROVED",
            is_active=True,
        )
        db.add(adj_gm_s1)
        db.commit()
        db.refresh(adj_gm_s1)
        with pytest.raises(Exception) as exc3:
            adjustment_service.approve_gm(db, adj_gm_s1.adjustment_id, gm_row)
        assert exc3.value.status_code == 403
        assert exc3.value.detail["code"] == "CC_ADJUSTMENT_SOD_DENIED"
        with pytest.raises(Exception) as exc4:
            adjustment_service.reject_adjustment(db, adj_gm_s1.adjustment_id, gm_row, "self reject s1")
        assert exc4.value.status_code == 403
        assert exc4.value.detail["code"] == "CC_ADJUSTMENT_SOD_DENIED"
    finally:
        db.close()

    # Keep creator_h used: verify 403-before-404 on unknown adjustment id
    assert client.post("/api/v1/customs-clearance/adjustments/999999/approve-finance", headers=creator_h).status_code == 403
    assert client.post("/api/v1/customs-clearance/adjustments/999999/approve-gm", headers=renamed_h).status_code == 403
    assert (
        client.post(
            "/api/v1/customs-clearance/adjustments/999999/reject",
            headers=creator_h,
            json={"rejection_reason": "Not allowed"},
        ).status_code
        == 403
    )


def test_legacy_unmapped_rows_fail_closed_with_409(env):
    SessionLocal = env["SessionLocal"]
    client = env["client"]
    db = SessionLocal()
    try:
        _, fm_h = _make_user(db, "fm_legacy", "FINANCE_MANAGER")
        _, gm_h = _make_user(db, "gm_legacy", "GENERAL_MANAGER")
        _, viewer_h = _make_user(db, "viewer_legacy", "AUDITOR_VIEWER")

        legacy_p = CustomsDeclarationAdjustment(
            adjustment_code="ADJ-LEG-P",
            customs_clearance_id=100,
            import_file_id=10,
            adjustment_type="OTHER",
            amount_delta_egp=Decimal("50.00"),
            reason="Legacy pending",
            created_by="old_user",
            created_by_user_id=None,
            status="PENDING_APPROVAL",
            is_active=True,
        )
        legacy_f_no_creator = CustomsDeclarationAdjustment(
            adjustment_code="ADJ-LEG-FC",
            customs_clearance_id=100,
            import_file_id=10,
            adjustment_type="OTHER",
            amount_delta_egp=Decimal("50.00"),
            reason="Legacy fin approved no creator uid",
            created_by="old_creator",
            created_by_user_id=None,
            finance_approved_by="old_fin",
            finance_approved_by_user_id=1,
            status="FINANCE_APPROVED",
            is_active=True,
        )
        legacy_f_no_fin = CustomsDeclarationAdjustment(
            adjustment_code="ADJ-LEG-FF",
            customs_clearance_id=100,
            import_file_id=10,
            adjustment_type="OTHER",
            amount_delta_egp=Decimal("50.00"),
            reason="Legacy fin approved no fin uid",
            created_by="old_creator",
            created_by_user_id=1,
            finance_approved_by="old_fin",
            finance_approved_by_user_id=None,
            status="FINANCE_APPROVED",
            is_active=True,
        )
        db.add_all([legacy_p, legacy_f_no_creator, legacy_f_no_fin])
        db.commit()
        p_id, fc_id, ff_id = legacy_p.adjustment_id, legacy_f_no_creator.adjustment_id, legacy_f_no_fin.adjustment_id
    finally:
        db.close()

    r1 = client.post(f"/api/v1/customs-clearance/adjustments/{p_id}/approve-finance", headers=fm_h)
    assert r1.status_code == 409
    assert r1.json()["detail"]["code"] == "CC_ADJUSTMENT_LEGACY_IDENTITY_UNMAPPED"

    r2 = client.post(f"/api/v1/customs-clearance/adjustments/{fc_id}/approve-gm", headers=gm_h)
    assert r2.status_code == 409
    assert r2.json()["detail"]["code"] == "CC_ADJUSTMENT_LEGACY_IDENTITY_UNMAPPED"

    r3 = client.post(f"/api/v1/customs-clearance/adjustments/{ff_id}/approve-gm", headers=gm_h)
    assert r3.status_code == 409
    assert r3.json()["detail"]["code"] == "CC_ADJUSTMENT_LEGACY_IDENTITY_UNMAPPED"

    # Reject must also fail closed on unmapped legacy rows (prevents self-reject after username rename)
    # 1) PENDING_APPROVAL with created_by_user_id=None (caller is renamed creator with FINANCE_MANAGER role)
    db = SessionLocal()
    try:
        renamed_creator, renamed_creator_h = _make_user(db, "fm_renamed_from_old_user", "FINANCE_MANAGER")
        renamed_gm, renamed_gm_h = _make_user(db, "gm_renamed_from_old_fin", "GENERAL_MANAGER")
        assert renamed_creator.username != "old_user"
        assert renamed_gm.username != "old_fin"
    finally:
        db.close()

    rr1 = client.post(
        f"/api/v1/customs-clearance/adjustments/{p_id}/reject",
        headers=renamed_creator_h,
        json={"rejection_reason": "Reject legacy pending"},
    )
    assert rr1.status_code == 409
    assert rr1.json()["detail"]["code"] == "CC_ADJUSTMENT_LEGACY_IDENTITY_UNMAPPED"

    # 2) FINANCE_APPROVED with created_by_user_id=None
    rr2 = client.post(
        f"/api/v1/customs-clearance/adjustments/{fc_id}/reject",
        headers=gm_h,
        json={"rejection_reason": "Reject legacy fin no creator"},
    )
    assert rr2.status_code == 409
    assert rr2.json()["detail"]["code"] == "CC_ADJUSTMENT_LEGACY_IDENTITY_UNMAPPED"

    # 3) FINANCE_APPROVED with finance_approved_by_user_id=None (caller is renamed step-1 approver)
    rr3 = client.post(
        f"/api/v1/customs-clearance/adjustments/{ff_id}/reject",
        headers=renamed_gm_h,
        json={"rejection_reason": "Reject legacy fin no step1"},
    )
    assert rr3.status_code == 409
    assert rr3.json()["detail"]["code"] == "CC_ADJUSTMENT_LEGACY_IDENTITY_UNMAPPED"

    # Read still works cleanly with null *_user_id
    lst = client.get("/api/v1/customs-clearance/adjustments/100", headers=viewer_h)
    assert lst.status_code == 200
    assert len(lst.json()) == 3
    assert all(row["created_by_user_id"] is None or row["finance_approved_by_user_id"] is None for row in lst.json())


def test_notifications_per_role_and_audit_log_linkage(env):
    SessionLocal = env["SessionLocal"]
    client = env["client"]
    db = SessionLocal()
    try:
        _, creator_h = _make_user(db, "notif_creator", "CUSTOMS_OFFICER")
        _, fm_h = _make_user(db, "notif_fm", "FINANCE_MANAGER")
        _, gm_h = _make_user(db, "notif_gm", "GENERAL_MANAGER")
    finally:
        db.close()

    adj_data = _create_adj(client, creator_h, reason="Notification flow reason").json()
    adj_id = adj_data["adjustment_id"]
    s1_res = client.post(
        f"/api/v1/customs-clearance/adjustments/{adj_id}/approve-finance",
        headers=fm_h,
        json={"version": adj_data["version"]},
    )
    assert s1_res.status_code == 200
    assert (
        client.post(
            f"/api/v1/customs-clearance/adjustments/{adj_id}/approve-gm",
            headers=gm_h,
            json={"version": s1_res.json()["version"]},
        ).status_code
        == 200
    )

    adj2_data = _create_adj(client, creator_h, reason="Rejection flow reason").json()
    adj2_id = adj2_data["adjustment_id"]
    assert (
        client.post(
            f"/api/v1/customs-clearance/adjustments/{adj2_id}/reject",
            headers=fm_h,
            json={"version": adj2_data["version"], "rejection_reason": "Missing signed annex"},
        ).status_code
        == 200
    )

    db = SessionLocal()
    try:
        created_notifs = (
            db.query(SystemNotification)
            .filter_by(entity_id=adj_id, msg_code="CC_ADJUSTMENT_CREATED_NOTIFY")
            .all()
        )
        assert {n.target_role for n in created_notifs} == {"FINANCE_MANAGER", "OPERATIONS_MANAGER", "ADMIN"}

        s1_notifs = (
            db.query(SystemNotification)
            .filter_by(entity_id=adj_id, msg_code="CC_ADJUSTMENT_FINANCE_APPROVED_NOTIFY")
            .all()
        )
        assert [n.target_role for n in s1_notifs] == ["GENERAL_MANAGER"]

        s2_notifs = (
            db.query(SystemNotification)
            .filter_by(entity_id=adj_id, msg_code="CC_ADJUSTMENT_FINAL_APPROVED_NOTIFY")
            .all()
        )
        assert {n.target_role for n in s2_notifs} == {"CUSTOMS_OFFICER", "FINANCE_MANAGER"}

        rej_notifs = (
            db.query(SystemNotification)
            .filter_by(entity_id=adj2_id, msg_code="CC_ADJUSTMENT_REJECTED_NOTIFY")
            .all()
        )
        assert [n.target_role for n in rej_notifs] == ["CUSTOMS_OFFICER"]
        assert rej_notifs[0].severity == "WARNING"

        audits = (
            db.query(AuditLog)
            .filter_by(entity_type="CustomsDeclarationAdjustment", entity_id=adj_id)
            .all()
        )
        assert {a.action for a in audits} == {
            "ADJUSTMENT_CREATED",
            "ADJUSTMENT_FINANCE_APPROVED",
            "ADJUSTMENT_GM_APPROVED",
        }
        assert all(a.import_file_id == 10 for a in audits)
        assert all(a.reason_note == "Notification flow reason" for a in audits)
    finally:
        db.close()


def test_db_check_constraints_and_on_delete_set_null(env):
    db = env["SessionLocal"]()
    try:
        u1, _ = _make_user(db, "ck_u1", "CUSTOMS_OFFICER")
        u2, _ = _make_user(db, "ck_u2", "FINANCE_MANAGER")
        u1_id, u2_id = u1.user_id, u2.user_id

        bad_cases = [
            # uid SoD: finance == creator (even with different usernames!)
            dict(
                adjustment_code="CK-1",
                created_by="a",
                created_by_user_id=u1_id,
                finance_approved_by="b",
                finance_approved_by_user_id=u1_id,
                status="FINANCE_APPROVED",
            ),
            # uid SoD: gm == creator
            dict(
                adjustment_code="CK-2",
                created_by="a",
                created_by_user_id=u1_id,
                finance_approved_by="b",
                finance_approved_by_user_id=u2_id,
                gm_approved_by="c",
                gm_approved_by_user_id=u1_id,
                status="APPROVED",
            ),
            # uid SoD: gm == finance
            dict(
                adjustment_code="CK-3",
                created_by="a",
                created_by_user_id=u1_id,
                finance_approved_by="b",
                finance_approved_by_user_id=u2_id,
                gm_approved_by="c",
                gm_approved_by_user_id=u2_id,
                status="APPROVED",
            ),
            # disallowed finance role snapshot
            dict(
                adjustment_code="CK-4",
                created_by="a",
                finance_approved_by="b",
                finance_approved_by_role_code="FINANCE_OFFICER",
                status="FINANCE_APPROVED",
            ),
            # disallowed gm role snapshot
            dict(
                adjustment_code="CK-5",
                created_by="a",
                gm_approved_by="c",
                gm_approved_by_role_code="ADMIN",
                status="APPROVED",
            ),
        ]
        for kwargs in bad_cases:
            row = CustomsDeclarationAdjustment(
                customs_clearance_id=100,
                import_file_id=10,
                adjustment_type="OTHER",
                amount_delta_egp=Decimal("10.00"),
                reason="check constraint test",
                **kwargs,
            )
            db.add(row)
            with pytest.raises(IntegrityError):
                db.flush()
            db.rollback()

        # ON DELETE SET NULL preserves *_by text and *_role_code snapshots
        ok = adjustment_service.create_adjustment(
            db,
            100,
            CustomsDeclarationAdjustmentCreate(
                adjustment_type="OTHER",
                amount_delta_egp=Decimal("33.00"),
                reason="Delete user test",
            ),
            actor_user=u1,
        )
        ok_id = ok.adjustment_id
        db.delete(u1)
        db.commit()
        db.expire_all()
        reloaded = db.query(CustomsDeclarationAdjustment).filter_by(adjustment_id=ok_id).one()
        assert reloaded.created_by_user_id is None
        assert reloaded.updated_by_user_id is None
        assert reloaded.created_by == "ck_u1"
        assert reloaded.created_by_role_code == "CUSTOMS_OFFICER"
    finally:
        db.close()


def test_seed_rbac_finance_manager_and_zero_auto_promotion():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    db = SessionLocal()
    try:
        # Pre-seed an existing user with legacy MANAGER role & NULL role_id
        legacy_u = User(
            username="legacy_mgr",
            email="legacy_mgr@test.local",
            hashed_password=hash_password("pass123"),
            full_name="Legacy Manager",
            role="MANAGER",
            role_id=None,
            is_active=True,
        )
        db.add(legacy_u)
        db.commit()

        seed_rbac(db)
        fm_role = db.query(Role).filter_by(role_code="FINANCE_MANAGER").one()
        fo_role = db.query(Role).filter_by(role_code="FINANCE_OFFICER").one()

        fm_perms = {
            p.permission_code
            for rp in db.query(RolePermission).filter_by(role_id=fm_role.role_id).all()
            for p in [db.query(Permission).filter_by(permission_id=rp.permission_id).one()]
        }
        fo_perms = {
            p.permission_code
            for rp in db.query(RolePermission).filter_by(role_id=fo_role.role_id).all()
            for p in [db.query(Permission).filter_by(permission_id=rp.permission_id).one()]
        }
        assert "customs_clearance.view" in fm_perms
        assert "audit_logs.view" in fm_perms
        assert "payment_third_party.approve" not in fm_perms
        assert "payment_third_party.approve" in fo_perms

        # Zero users assigned to FINANCE_MANAGER automatically
        assert db.query(User).filter_by(role_id=fm_role.role_id).count() == 0
        # Idempotent second run
        res2 = seed_rbac(db)
        assert res2["roles_added"] == 0
        assert db.query(User).filter_by(role_id=fm_role.role_id).count() == 0
    finally:
        db.close()
        engine.dispose()


def test_alembic_single_head_and_upgrade_downgrade_idempotency(tmp_path):
    cfg = Config(str(REPO_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(REPO_ROOT / "alembic"))
    script = ScriptDirectory.from_config(cfg)
    heads = script.get_heads()
    assert len(heads) == 1
    assert HEAD_REV in {rev.revision for rev in script.walk_revisions()}

    db_path = tmp_path / "fix03_migration.db"
    db_url = f"sqlite:///{db_path.as_posix()}"
    cfg.attributes["url"] = db_url
    cfg.attributes["configure_logger"] = False

    engine = create_engine(db_url)
    try:
        # Build base schema at PREV_REV shape (without the 9 new columns)
        Base.metadata.create_all(engine)
        SessionLocal = sessionmaker(bind=engine)
        with SessionLocal() as seed_db:
            seed_db.add(
                ImportCompany(
                    company_id=1,
                    importer_name="MigCo",
                    entity_type="LOCAL_IMPORTER",
                    address="Cairo",
                    country="Egypt",
                    importer_id="IMP-MIG-001",
                    is_active=True,
                )
            )
            seed_db.flush()
            seed_db.add(
                ImportFile(
                    import_file_id=10,
                    import_file_code="IMP-MIG",
                    company_id=1,
                    company_name="MigCo",
                    supplier_name="MigSupplier",
                    status="Open",
                    is_active=True,
                )
            )
            seed_db.flush()
            seed_db.add(
                CustomsClearanceRecord(
                    customs_clearance_id=100,
                    clearance_code="CC-MIG",
                    import_file_id=10,
                    is_declaration_locked=True,
                    is_active=True,
                )
            )
            seed_db.commit()
        with engine.begin() as conn:
            conn.execute(text(
                "INSERT INTO customs_declaration_adjustments "
                "(adjustment_id, adjustment_code, customs_clearance_id, import_file_id, adjustment_type, amount_delta_egp, reason, created_by, status, is_active, created_at, updated_at) "
                "VALUES (1, 'ADJ-LEGACY', 100, 10, 'OTHER', 100.00, 'legacy row', 'legacy_user', 'PENDING_APPROVAL', 1, '2026-01-01 00:00:00', '2026-01-01 00:00:00')"
            ))
    finally:
        engine.dispose()

    command.stamp(cfg, HEAD_REV)
    command.downgrade(cfg, PREV_REV)

    engine = create_engine(db_url)
    try:
        insp = inspect(engine)
        cols = {c["name"] for c in insp.get_columns("customs_declaration_adjustments")}
        assert "created_by_user_id" not in cols
        assert "gm_approved_by_role_code" not in cols
        idxs = {i["name"] for i in insp.get_indexes("customs_declaration_adjustments") if i.get("name")}
        assert "ix_cda_created_by_user_id" not in idxs
    finally:
        engine.dispose()

    # upgrade -> upgrade idempotency
    command.upgrade(cfg, HEAD_REV)
    command.upgrade(cfg, HEAD_REV)

    engine = create_engine(db_url)
    try:
        insp = inspect(engine)
        cols = {c["name"] for c in insp.get_columns("customs_declaration_adjustments")}
        for expected in (
            "created_by_user_id",
            "created_by_role_code",
            "finance_approved_by_user_id",
            "finance_approved_by_role_code",
            "gm_approved_by_user_id",
            "gm_approved_by_role_code",
            "rejected_by_user_id",
            "rejected_by_role_code",
            "updated_by_user_id",
        ):
            assert expected in cols
        idxs = {i["name"] for i in insp.get_indexes("customs_declaration_adjustments") if i.get("name")}
        for expected_idx in (
            "ix_cda_created_by_user_id",
            "ix_cda_finance_approved_by_user_id",
            "ix_cda_gm_approved_by_user_id",
            "ix_cda_rejected_by_user_id",
        ):
            assert expected_idx in idxs
        fks = {fk["name"]: fk for fk in insp.get_foreign_keys("customs_declaration_adjustments") if fk.get("name")}
        for expected_fk in (
            "fk_cda_created_by_user_id",
            "fk_cda_finance_approved_by_user_id",
            "fk_cda_gm_approved_by_user_id",
            "fk_cda_rejected_by_user_id",
            "fk_cda_updated_by_user_id",
        ):
            match = [k for k in fks if k == expected_fk or k.endswith(expected_fk)]
            assert match, f"missing FK {expected_fk} in {sorted(fks)}"
            assert fks[match[0]]["options"].get("ondelete") == "SET NULL"
        cks = {c["name"] for c in insp.get_check_constraints("customs_declaration_adjustments") if c.get("name")}
        for expected_ck in (
            "ck_cda_sod_uid_finance_not_creator",
            "ck_cda_sod_uid_gm_not_creator",
            "ck_cda_sod_uid_gm_not_finance",
            "ck_cda_finance_role_allowed",
            "ck_cda_gm_role_allowed",
        ):
            assert any(c == expected_ck or c.endswith(expected_ck) for c in cks), (
                f"missing CHECK {expected_ck} in {sorted(cks)}"
            )
        with engine.connect() as conn:
            row = conn.execute(text("SELECT created_by, created_by_user_id, created_by_role_code FROM customs_declaration_adjustments WHERE adjustment_id = 1")).one()
            assert row == ("legacy_user", None, None)
            rev = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
            assert rev == HEAD_REV
    finally:
        engine.dispose()


def test_five_new_message_codes_registered_across_all_4_catalogs():
    json_contract = json.loads((REPO_ROOT / "docs" / "system_message_codes.json").read_text(encoding="utf-8"))
    ar_dart = (REPO_ROOT / "frontend" / "lib" / "core" / "localization" / "system_messages" / "system_message_catalog_ar.dart").read_text(encoding="utf-8")
    en_dart = (REPO_ROOT / "frontend" / "lib" / "core" / "localization" / "system_messages" / "system_message_catalog_en.dart").read_text(encoding="utf-8")
    for code in NEW_MSG_CODES:
        assert code in sm.CATALOG, code
        assert code in json_contract, code
        assert f"'{code}':" in ar_dart, code
        assert f"'{code}':" in en_dart, code
