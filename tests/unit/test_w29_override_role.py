"""
W2.9-OVR tests:
- OPERATIONS_MANAGER role in ROLES_CONFIG (same permissions as LOGISTICS_OPERATOR, has_override=True,
  includes smart_checklists.override) without modifying any other role.
- Single source of truth for MANAGER_OVERRIDE_ROLE_CODES in
  modules.import_documentation.material_exception_authority imported by
  modules.customs_clearance.service and modules.customs_clearance.router (legacy MANAGER preserved).
- Exact authorization matrix across material exception and bank-link override endpoints:
  - Allowed (200): ADMIN, GENERAL_MANAGER, OPERATIONS_MANAGER
  - Denied (403): LOGISTICS_OPERATOR, CUSTOMS_OFFICER, CUSTOMS_BROKER, WAREHOUSE_KEEPER
  - OPERATIONS_MANAGER with manager_override=False on bank-link still denied (403, lacks customs_clearance.update).
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import main
import modules.auth.permissions as auth_permissions
from database.database import Base, get_db
from modules.audit_logs.model import AuditLog
from modules.auth.permissions import get_user_effective_permissions, invalidate_permission_cache
from modules.auth.security import create_access_token, hash_password
from modules.auth.seed_rbac import ROLES_CONFIG, seed_rbac
from modules.currencies.model import Currency
from modules.customs_clearance import router as cc_router
from modules.customs_clearance import service as cc_service
from modules.import_companies.model import ImportCompany
from modules.import_documentation.material_exception_authority import (
    MANAGER_OVERRIDE_ROLE_CODES,
    validate_manager_override_authority,
)
from modules.import_files.model import ImportFile
from modules.suppliers.model import Supplier
from modules.users.model import Role, User


@pytest.fixture()
def db_session():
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


def _create_user(db, username: str, role_code: str) -> User:
    role_obj = db.query(Role).filter(Role.role_code == role_code).one()
    user = User(
        username=username,
        email=f"{username}@sorour.test",
        full_name=username,
        hashed_password=hash_password("Pass123!"),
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


def _seed_file(db, code: str = "IMP-W29-001") -> ImportFile:
    if db.query(Currency).filter_by(currency_code="USD").first() is None:
        db.add(Currency(currency_code="USD", currency_name="US Dollar", currency_symbol="$", is_active=True))
    if db.query(ImportCompany).filter_by(company_id=1).first() is None:
        db.add(
            ImportCompany(
                company_id=1,
                importer_name="Delta Industrial SAE",
                address="Cairo",
                country="Egypt",
                is_active=True,
            )
        )
    if db.query(Supplier).filter_by(supplier_id=1).first() is None:
        db.add(
            Supplier(
                supplier_id=1,
                supplier_code="SUP-W29-1",
                company_name="Siemens Mobility GmbH",
                supplier_type="Manufacturer",
                registration_type="CargoX",
                foreign_exporter_id="DE-W29-1",
                foreign_exporter_country="Germany",
                foreign_exporter_country_code="DE",
                address="Munich",
                is_active=True,
            )
        )
    imp = ImportFile(
        import_file_code=code,
        company_id=1,
        company_name="Delta Industrial SAE",
        supplier_id=1,
        supplier_name="Siemens Mobility GmbH",
        status="In Progress",
        po_linkage_enforced=True,
        is_active=True,
    )
    db.add(imp)
    db.commit()
    db.refresh(imp)
    return imp


def test_operations_manager_role_config_and_seed_rbac(db_session):
    by_code = {r["code"]: r for r in ROLES_CONFIG}
    assert "OPERATIONS_MANAGER" in by_code
    op_mgr = by_code["OPERATIONS_MANAGER"]
    log_op = by_code["LOGISTICS_OPERATOR"]

    assert op_mgr["name_ar"] == "مدير العمليات"
    assert op_mgr.get("has_override") is True
    assert "smart_checklists.override" in op_mgr["permissions"]
    # RBAC-176 (owner decision 2026-12-14 / 2026-12-19): OPERATIONS_MANAGER intentionally differs
    # from LOGISTICS_OPERATOR by holding master_data.edit (while both hold master_data.create).
    assert set(op_mgr["permissions"]) - set(log_op["permissions"]) == {"master_data.edit"}
    assert set(log_op["permissions"]) - set(op_mgr["permissions"]) == set()

    role_row = db_session.query(Role).filter(Role.role_code == "OPERATIONS_MANAGER").first()
    assert role_row is not None
    assert role_row.name_ar == "مدير العمليات"

    # Idempotent re-seed
    second = seed_rbac(db_session)
    assert second["roles_added"] == 0
    assert second["role_permissions_linked"] == 0

    u_op_mgr = _create_user(db_session, "w29_op_mgr", "OPERATIONS_MANAGER")
    u_log_op = _create_user(db_session, "w29_log_op", "LOGISTICS_OPERATOR")
    op_mgr_perms = get_user_effective_permissions(db_session, u_op_mgr.user_id)
    log_op_perms = get_user_effective_permissions(db_session, u_log_op.user_id)
    assert op_mgr_perms - log_op_perms == {"master_data.edit"}
    assert log_op_perms - op_mgr_perms == set()
    assert "smart_checklists.override" in op_mgr_perms


def test_override_role_codes_single_source_of_truth():
    assert MANAGER_OVERRIDE_ROLE_CODES == frozenset(
        {"ADMIN", "MANAGER", "GENERAL_MANAGER", "OPERATIONS_MANAGER"}
    )
    assert cc_service._MANAGER_OVERRIDE_ROLE_CODES is MANAGER_OVERRIDE_ROLE_CODES
    assert cc_router._BANK_LINK_MANAGER_ROLES is MANAGER_OVERRIDE_ROLE_CODES


@pytest.mark.parametrize(
    ("role_code", "expected_status"),
    [
        ("ADMIN", 200),
        ("GENERAL_MANAGER", 200),
        ("OPERATIONS_MANAGER", 200),
        ("LOGISTICS_OPERATOR", 403),
        ("CUSTOMS_OFFICER", 403),
        ("CUSTOMS_BROKER", 403),
        ("WAREHOUSE_KEEPER", 403),
    ],
)
def test_material_exception_route_matrix(client, db_session, role_code, expected_status):
    imp = _seed_file(db_session, f"IMP-W29-ME-{role_code}")
    uploader = _create_user(db_session, f"uploader_{role_code}", "CUSTOMS_OFFICER")
    draft_res = client.post(
        "/api/v1/import-documentation/invoice-bl/sessions",
        headers=_headers(uploader),
        json={
            "import_file_id": imp.import_file_id,
            "is_draft": True,
            "invoice_data": {"invoice_number": "INV-1", "total_amount": 1000.0, "currency": "USD"},
            "bl_data": {"draft_bl_number": "BL-1", "total_amount": 900.0, "currency": "USD"},
        },
    )
    assert draft_res.status_code == 201, draft_res.text
    sid = draft_res.json()["session_id"]

    caller = _create_user(db_session, f"caller_{role_code}", role_code)
    res = client.post(
        f"/api/v1/import-documentation/invoice-bl/sessions/{sid}/material-exception",
        headers=_headers(caller),
        json={"reason": "Executive material discrepancy override approved"},
    )
    assert res.status_code == expected_status, f"{role_code}: {res.status_code} {res.text}"
    if expected_status == 200:
        assert res.json()["is_draft"] is False
        audit = (
            db_session.query(AuditLog)
            .filter_by(entity_type="InvoiceBLMatchSession", entity_id=sid, action="MATERIAL_EXCEPTION_APPROVED")
            .first()
        )
        assert audit is not None
    else:
        # Direct service-level guard check as well
        with pytest.raises(Exception) as exc:
            validate_manager_override_authority(
                db_session,
                reason="Direct service override attempt",
                actor=caller,
            )
        assert getattr(exc.value, "status_code", None) == 403


@pytest.mark.parametrize(
    ("role_code", "expected_status"),
    [
        ("ADMIN", 200),
        ("GENERAL_MANAGER", 200),
        ("OPERATIONS_MANAGER", 200),
        ("LOGISTICS_OPERATOR", 403),
        ("CUSTOMS_OFFICER", 403),
        ("CUSTOMS_BROKER", 403),
        ("WAREHOUSE_KEEPER", 403),
    ],
)
def test_bank_link_override_route_matrix(client, db_session, monkeypatch, role_code, expected_status):
    monkeypatch.setenv("ALLOW_MOCK_BANK_LINK", "true")
    imp = _seed_file(db_session, f"IMP-W29-BL-{role_code}")
    caller = _create_user(db_session, f"bl_caller_{role_code}", role_code)

    res = client.post(
        "/api/v1/customs-clearance/bank-link-message",
        headers=_headers(caller),
        json={
            "import_file_id": imp.import_file_id,
            "external_message_ref": f"REF-W29-{role_code}",
            "is_mock": True,
            "manager_override": True,
            "override_reason": "Executive override approved for urgent clearance",
        },
    )
    assert res.status_code == expected_status, f"{role_code}: {res.status_code} {res.text}"
    if expected_status == 200:
        assert res.json()["customs_procedures_unlocked"] is True
        assert res.json()["manager_override_applied"] is True


def test_operations_manager_denied_normal_bank_link_without_override(client, db_session, monkeypatch):
    monkeypatch.setenv("ALLOW_MOCK_BANK_LINK", "true")
    imp = _seed_file(db_session, "IMP-W29-NO-OVR")
    op_mgr = _create_user(db_session, "op_mgr_no_ovr", "OPERATIONS_MANAGER")
    res = client.post(
        "/api/v1/customs-clearance/bank-link-message",
        headers=_headers(op_mgr),
        json={
            "import_file_id": imp.import_file_id,
            "external_message_ref": "REF-W29-NO-OVR",
            "is_mock": True,
            "manager_override": False,
        },
    )
    assert res.status_code == 403
