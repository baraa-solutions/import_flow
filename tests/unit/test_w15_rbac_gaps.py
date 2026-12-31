"""
W1.5 RBAC gap closures (G-28..G-32):
- Every endpoint in bank_form4, air_freight, compliance, container_loader, smart_checklists,
  and vessel_tracking enforces its catalogued permission (401 unauthenticated, 403 without permission).
- Built-in roles with the granted permission succeed (200/201/204), while read-only or unrelated
  roles are denied on writes.
"""

import importlib
from datetime import date

import pytest
from fastapi import FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import main  # noqa: F401  registers every SQLAlchemy model in Base.metadata
import modules.auth.permissions as auth_permissions
from database.database import Base, get_db
from modules.auth.permissions import invalidate_permission_cache
from modules.auth.security import create_access_token, hash_password
from modules.auth.seed_rbac import PERMISSIONS_CATALOG, ROLES_CONFIG, seed_rbac
from modules.import_companies.model import ImportCompany
from modules.import_files.model import ImportFile
from modules.suppliers.model import Supplier
from modules.users.model import Permission, Role, RolePermission, User

ROUTER_MODULES = [
    "modules.bank_form4.router",
    "modules.air_operations.router",
    "modules.compliance.router",
    "modules.container_loader.router",
    "modules.smart_checklists.router",
    "modules.vessel_tracking.router",
]

FILE_ID = 101

# (method, path, required_permission) for every endpoint in scope.
ROUTE_PERMISSION_MATRIX = [
    # G-28: Bank Form 4
    ("POST", "/api/v1/bank-form4", "bank_form4.manage"),
    ("GET", "/api/v1/bank-form4", "bank_form4.view"),
    ("GET", f"/api/v1/bank-form4/bank-package/{FILE_ID}", "bank_form4.view"),
    ("POST", f"/api/v1/bank-form4/bank-package/{FILE_ID}/override", "bank_form4.manage"),
    ("GET", f"/api/v1/bank-form4/value-match/{FILE_ID}", "bank_form4.view"),
    ("GET", f"/api/v1/bank-form4/by-file/{FILE_ID}", "bank_form4.view"),
    ("GET", "/api/v1/bank-form4/by-number/F4-W15-001", "bank_form4.view"),
    ("GET", "/api/v1/bank-form4/exemption-rules", "bank_form4.view"),
    ("POST", "/api/v1/bank-form4/exemption-rules", "bank_form4.manage"),
    ("PUT", "/api/v1/bank-form4/exemption-rules/1", "bank_form4.manage"),
    ("GET", f"/api/v1/bank-form4/classification/{FILE_ID}", "bank_form4.view"),
    ("POST", f"/api/v1/bank-form4/classification/{FILE_ID}", "bank_form4.manage"),
    ("POST", "/api/v1/bank-form4/exemptions/1/attachment", "bank_form4.manage"),
    ("POST", "/api/v1/bank-form4/exemptions/1/approve", "bank_form4.manage"),
    ("POST", "/api/v1/bank-form4/exemptions/1/reject", "bank_form4.manage"),
    ("POST", "/api/v1/bank-form4/exemptions/1/revoke", "bank_form4.manage"),
    ("GET", f"/api/v1/bank-form4/foc-check/{FILE_ID}", "bank_form4.view"),
    ("GET", "/api/v1/bank-form4/bank-holidays", "bank_form4.view"),
    ("POST", "/api/v1/bank-form4/bank-holidays", "bank_form4.manage"),
    ("PUT", "/api/v1/bank-form4/bank-holidays/1", "bank_form4.manage"),
    ("DELETE", "/api/v1/bank-form4/bank-holidays/1", "bank_form4.manage"),
    ("POST", "/api/v1/bank-form4/sla/check-alerts", "bank_form4.manage"),
    ("POST", "/api/v1/bank-form4/sla/pauses/1/resume", "bank_form4.manage"),
    ("GET", f"/api/v1/bank-form4/sla/{FILE_ID}", "bank_form4.view"),
    ("GET", f"/api/v1/bank-form4/sla/{FILE_ID}/pauses", "bank_form4.view"),
    ("POST", f"/api/v1/bank-form4/sla/{FILE_ID}/pause", "bank_form4.manage"),
    ("GET", f"/api/v1/bank-form4/pre-send-match/{FILE_ID}", "bank_form4.view"),
    ("GET", f"/api/v1/bank-form4/pre-send-attestation/{FILE_ID}", "bank_form4.view"),
    ("POST", f"/api/v1/bank-form4/pre-send-attestation/{FILE_ID}", "bank_form4.manage"),
    ("GET", "/api/v1/bank-form4/1", "bank_form4.view"),
    ("PUT", "/api/v1/bank-form4/1", "bank_form4.manage"),
    ("POST", "/api/v1/bank-form4/1/calculate-delay-cost", "bank_form4.manage"),
    ("POST", "/api/v1/bank-form4/1/nafeza-transmission", "bank_form4.manage"),
    ("POST", "/api/v1/bank-form4/1/advance", "bank_form4.manage"),
    ("DELETE", "/api/v1/bank-form4/1", "bank_form4.manage"),
    # G-29: Air Freight Operations & Draft AWB (modules.air_operations.router)
    ("POST", "/api/v1/air-freight/operations/records", "air_freight.manage"),
    ("GET", "/api/v1/air-freight/operations/records", "air_freight.view"),
    ("GET", "/api/v1/air-freight/operations/records/1", "air_freight.view"),
    ("PUT", "/api/v1/air-freight/operations/records/1", "air_freight.manage"),
    ("DELETE", "/api/v1/air-freight/operations/records/1", "air_freight.manage"),
    ("POST", "/api/v1/air-freight/draft-awb-sessions", "air_freight.manage"),
    ("GET", "/api/v1/air-freight/draft-awb-sessions", "air_freight.view"),
    ("GET", "/api/v1/air-freight/draft-awb-sessions/1", "air_freight.view"),
    ("PUT", "/api/v1/air-freight/draft-awb-sessions/1", "air_freight.manage"),
    ("POST", "/api/v1/air-freight/draft-awb-sessions/1/approve", "air_freight.approve"),
    # G-30: Compliance
    ("POST", "/api/v1/compliance/pre-acid-check", "compliance.view"),
    # G-31: Container Loader
    ("POST", "/api/v1/container-loader/evaluate", "container_loader.view"),
    ("GET", "/api/v1/container-loader/specs", "container_loader.view"),
    # G-31: Smart Checklists
    ("GET", f"/api/v1/import-files/{FILE_ID}/checklist", "smart_checklists.view"),
    ("POST", f"/api/v1/import-files/{FILE_ID}/checklist/initialize", "smart_checklists.manage"),
    ("POST", f"/api/v1/import-files/{FILE_ID}/checklist/auto-sync", "smart_checklists.manage"),
    ("PATCH", f"/api/v1/import-files/{FILE_ID}/checklist/1/toggle", "smart_checklists.manage"),
    ("POST", f"/api/v1/import-files/{FILE_ID}/checklist/1/override", "smart_checklists.override"),
    ("GET", f"/api/v1/import-files/{FILE_ID}/checklist/gatekeeper-status?target_phase=IN_TRANSIT", "smart_checklists.view"),
    ("POST", f"/api/v1/import-files/{FILE_ID}/checklist/enforce-gate?target_phase=IN_TRANSIT", "smart_checklists.view"),
    ("POST", f"/api/v1/import-files/{FILE_ID}/checklist/resolve-all", "smart_checklists.manage"),
    # G-32: Vessel Tracking
    ("GET", "/api/v1/vessel-tracking/radar/overview", "vessel_tracking.view"),
    ("GET", f"/api/v1/vessel-tracking/shipment/{FILE_ID}", "vessel_tracking.view"),
    ("POST", "/api/v1/vessel-tracking/record-followup", "vessel_tracking.manage"),
    ("POST", "/api/v1/vessel-tracking/confirm-on-schedule", "vessel_tracking.manage"),
    ("POST", "/api/v1/vessel-tracking/confirm-arrival", "vessel_tracking.manage"),
    ("POST", f"/api/v1/vessel-tracking/confirm-arrival/{FILE_ID}", "vessel_tracking.manage"),
    ("POST", "/api/v1/vessel-tracking/telemetry", "vessel_tracking.manage"),
    ("POST", f"/api/v1/vessel-tracking/simulate-step/{FILE_ID}", "vessel_tracking.manage"),
    ("POST", f"/api/v1/vessel-tracking/sync-demurrage/{FILE_ID}", "vessel_tracking.manage"),
    ("POST", "/api/v1/vessel-tracking/vessels", "vessel_tracking.manage"),
    ("GET", "/api/v1/vessel-tracking/vessels/1/history", "vessel_tracking.view"),
]

FORM4_PAYLOAD = {
    "import_file_id": FILE_ID,
    "bank_name": "Commercial International Bank",
    "financing_mode": "CAD",
    "currency": "USD",
    "fx_amount": 25000.0,
    "fx_allotment_status": "ALLOTTED",
    "swift_reference": "FT/26228/W15",
    "form4_number": "F4-W15-001",
    "bank_delay_days": 2,
    "daily_financing_cost": 10.0,
}

PRE_ACID_PAYLOAD = {
    "company_id": 1,
    "hs_codes": ["4901.99.00"],
    "country_of_origin": "UK",
    "import_purpose": "COMMERCIAL",
}

LOADER_PAYLOAD = {
    "packages": [
        {"length": 120.0, "width": 80.0, "height": 100.0, "qty": 10, "weight_kg": 200.0, "stackable": True, "unit": "cm"}
    ]
}


@pytest.fixture
def session_factory():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    invalidate_permission_cache()
    session = factory()
    seed_rbac(session)
    session.add_all([
        ImportCompany(
            company_id=1,
            importer_id="IMP-W15-001",
            importer_name="Sorour W15 Trading",
            vat_id="111-222-333",
            registration_number="REG-W15",
            address="Cairo, Egypt",
            country="Egypt",
            importer_id_expiry=date(2030, 1, 1),
            vat_id_expiry=date(2030, 1, 1),
            registration_expiry=date(2030, 1, 1),
        ),
        Supplier(
            supplier_id=1,
            supplier_code="SUP-W15-001",
            company_name="W15 Supplier GmbH",
            supplier_type="Manufacturer",
            registration_type="VAT",
            foreign_exporter_id="DE123456789",
            foreign_exporter_country="Germany",
            foreign_exporter_country_code="DE",
            address="Hamburg, Germany",
            email="w15@supplier.de",
        ),
    ])
    session.flush()
    session.add(
        ImportFile(
            import_file_id=FILE_ID,
            import_file_code="IMP-2026-W1501",
            company_id=1,
            company_name="Sorour W15 Trading",
            supplier_id=1,
            supplier_name="W15 Supplier GmbH",
            incoterm_code="FOB",
            hs_code="49019900",
            status="Open",
        )
    )
    session.commit()
    session.close()
    yield factory
    invalidate_permission_cache()
    engine.dispose()


def _user_headers(factory, username: str, role_code: str) -> dict:
    db = factory()
    try:
        role = db.query(Role).filter(Role.role_code == role_code).one()
        user = User(
            username=username,
            email=f"{username}@test.com",
            full_name=username,
            hashed_password=hash_password("Password123"),
            role=role.role_code,
            role_id=role.role_id,
            is_active=True,
        )
        db.add(user)
        db.commit()
        token = create_access_token({"sub": str(user.user_id), "role": user.role})
        return {"Authorization": f"Bearer {token}"}
    finally:
        db.close()


@pytest.fixture
def app(session_factory, monkeypatch):
    monkeypatch.setattr(auth_permissions, "ALLOW_DEV_AUTH_BYPASS", False)
    application = FastAPI()
    for name in ROUTER_MODULES:
        module = importlib.import_module(name)
        router = getattr(module, "router", None) or module.container_loader_router
        application.include_router(router)

    def override_get_db():
        session = session_factory()
        try:
            yield session
        finally:
            session.close()

    application.dependency_overrides[get_db] = override_get_db
    return application


@pytest.fixture
def client(app):
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture
def unprivileged(session_factory):
    db = session_factory()
    try:
        role = Role(role_code="W15_NO_PERMS", name_en="No Permissions", name_ar="بدون صلاحيات", is_active=True)
        db.add(role)
        db.flush()
        user = User(
            username="w15_unprivileged",
            email="w15_unprivileged@test.com",
            full_name="Unprivileged User",
            hashed_password=hash_password("Password123"),
            role=role.role_code,
            role_id=role.role_id,
            is_active=True,
        )
        db.add(user)
        db.commit()
        token = create_access_token({"sub": str(user.user_id), "role": user.role})
        return {"Authorization": f"Bearer {token}"}
    finally:
        db.close()


@pytest.fixture
def operator(session_factory):
    return _user_headers(session_factory, "w15_operator", "LOGISTICS_OPERATOR")


@pytest.fixture
def finance(session_factory):
    return _user_headers(session_factory, "w15_finance", "FINANCE_OFFICER")


@pytest.fixture
def customs(session_factory):
    return _user_headers(session_factory, "w15_customs", "CUSTOMS_OFFICER")


@pytest.fixture
def auditor(session_factory):
    return _user_headers(session_factory, "w15_auditor", "AUDITOR_VIEWER")


@pytest.mark.parametrize("method,path,permission", ROUTE_PERMISSION_MATRIX)
def test_user_without_permission_gets_403_on_all_routes(client, unprivileged, method, path, permission):
    response = client.request(method, path, headers=unprivileged, json={})
    assert response.status_code == 403, f"{method} {path}: {response.text}"
    assert permission in response.json()["detail"]


@pytest.mark.parametrize("method,path,permission", ROUTE_PERMISSION_MATRIX)
def test_unauthenticated_request_gets_401_on_all_routes(client, method, path, permission):
    assert client.request(method, path, json={}).status_code == 401


def test_route_matrix_matches_actual_route_permissions(app):
    catalog = {entry["code"] for entry in PERMISSIONS_CATALOG}

    def _walk_dependant(dependant):
        for dep in dependant.dependencies:
            call = dep.call
            code_obj = getattr(call, "__code__", None)
            if code_obj is not None and "permission_code" in code_obj.co_freevars and call.__closure__:
                code = call.__closure__[code_obj.co_freevars.index("permission_code")].cell_contents
                if isinstance(code, str):
                    yield code
            yield from _walk_dependant(dep)

    def _iter_api_routes(routes, prefix=""):
        for route in routes:
            if type(route).__name__ == "_IncludedRouter":
                ctx = route.include_context
                yield from _iter_api_routes(ctx.included_router.routes, prefix + (ctx.prefix or ""))
            elif isinstance(route, APIRoute):
                yield route, prefix + route.path

    concrete_samples = {
        "{import_file_id}": str(FILE_ID),
        "{file_id}": str(FILE_ID),
        "{form4_number}": "F4-W15-001",
        "{form4_id}": "1",
        "{rule_id}": "1",
        "{exemption_id}": "1",
        "{holiday_id}": "1",
        "{pause_id}": "1",
        "{record_id}": "1",
        "{session_id}": "1",
        "{item_id}": "1",
        "{vessel_id}": "1",
    }

    actual = {}
    for route, full_path in _iter_api_routes(app.routes):
        sample_path = full_path
        for placeholder, value in concrete_samples.items():
            sample_path = sample_path.replace(placeholder, value)
        perms = list(_walk_dependant(route.dependant))
        assert perms, f"Route {sorted(route.methods)} {full_path} has no require_permission dependency"
        for code in perms:
            for method in route.methods:
                actual[(method, sample_path)] = code
    expected = {(method, path.split("?")[0]): perm for method, path, perm in ROUTE_PERMISSION_MATRIX}
    assert len(actual) == 67
    assert actual == expected
    assert set(expected.values()) <= catalog


def test_role_config_grants_match_expected_matrix():
    role_perms = {r["code"]: set(r["permissions"]) for r in ROLES_CONFIG}
    w15_codes = {perm for _, _, perm in ROUTE_PERMISSION_MATRIX}
    for code in w15_codes:
        assert code in role_perms["GENERAL_MANAGER"]
        assert code in role_perms["LOGISTICS_OPERATOR"]
        assert code in role_perms["ADMIN"] or "*" in role_perms["ADMIN"]
    for read_code in [c for c in w15_codes if c.endswith(".view")]:
        assert read_code in role_perms["AUDITOR_VIEWER"]
    for write_code in [c for c in w15_codes if not c.endswith(".view")]:
        assert write_code not in role_perms["AUDITOR_VIEWER"]
    assert "smart_checklists.override" not in role_perms["CUSTOMS_OFFICER"]
    assert "air_freight.manage" not in role_perms["FINANCE_OFFICER"]


def test_bank_form4_operator_full_lifecycle(client, operator, session_factory):
    created = client.post("/api/v1/bank-form4", headers=operator, json=FORM4_PAYLOAD)
    assert created.status_code == 201, created.text
    form4_id = created.json()["form4_id"]

    assert client.get("/api/v1/bank-form4", headers=operator).status_code == 200
    assert client.get(f"/api/v1/bank-form4/{form4_id}", headers=operator).status_code == 200
    assert client.get(f"/api/v1/bank-form4/by-file/{FILE_ID}", headers=operator).status_code == 200
    assert client.get("/api/v1/bank-form4/by-number/F4-W15-001", headers=operator).status_code == 200

    updated = client.put(
        f"/api/v1/bank-form4/{form4_id}",
        headers=operator,
        json={"bank_branch": "Cairo Main", "version": created.json()["version"]},
    )
    assert updated.status_code == 200
    assert updated.json()["bank_branch"] == "Cairo Main"

    calc = client.post(
        f"/api/v1/bank-form4/{form4_id}/calculate-delay-cost",
        headers=operator,
        json={"bank_delay_days": 5, "daily_financing_cost": 20.0, "version": updated.json()["version"]},
    )
    assert calc.status_code == 200
    assert calc.json()["total_financing_delay_cost"] == 100.0

    gm_headers = _user_headers(session_factory, "w15_gm_pkg", "GENERAL_MANAGER")
    ovr = client.post(
        f"/api/v1/bank-form4/bank-package/{FILE_ID}/override",
        headers=gm_headers,
        json={"reason": "W15 operator lifecycle test bank package override"},
    )
    assert ovr.status_code == 200

    transmitted = client.post(
        f"/api/v1/bank-form4/{form4_id}/nafeza-transmission",
        headers=operator,
        json={"nafeza_transmission_status": "TRANSMITTED", "version": calc.json()["version"]},
    )
    assert transmitted.status_code == 200
    assert transmitted.json()["nafeza_transmission_status"] == "TRANSMITTED"

    assert (
        client.delete(
            f"/api/v1/bank-form4/{form4_id}",
            params={"version": transmitted.json()["version"]},
            headers=operator,
        ).status_code
        == 204
    )


def test_bank_form4_finance_can_manage_and_customs_is_read_only(client, finance, customs):
    payload = {**FORM4_PAYLOAD, "form4_number": "F4-W15-FIN"}
    created = client.post("/api/v1/bank-form4", headers=finance, json=payload)
    assert created.status_code == 201, created.text

    assert client.get("/api/v1/bank-form4", headers=customs).status_code == 200
    assert client.get(f"/api/v1/bank-form4/{created.json()['form4_id']}", headers=customs).status_code == 200
    denied = client.post("/api/v1/bank-form4", headers=customs, json={**FORM4_PAYLOAD, "form4_number": "F4-W15-CUS"})
    assert denied.status_code == 403
    assert client.delete(f"/api/v1/bank-form4/{created.json()['form4_id']}", headers=customs).status_code == 403


def test_air_freight_operator_crud_and_draft_awb_dual_approval(client, session_factory, operator):
    record = client.post(
        "/api/v1/air-freight/operations/records",
        headers=operator,
        json={"import_file_id": FILE_ID, "master_awb": "MSW15-001", "airline_name": "EgyptAir", "actual_weight_kg": 500.0},
    )
    assert record.status_code == 201, record.text
    record_id = record.json()["record_id"]
    assert client.get("/api/v1/air-freight/operations/records", headers=operator).status_code == 200
    assert client.get(f"/api/v1/air-freight/operations/records/{record_id}", headers=operator).status_code == 200
    assert client.put(f"/api/v1/air-freight/operations/records/{record_id}", headers=operator, json={"status": "BOOKED"}).status_code == 200

    session = client.post(
        "/api/v1/air-freight/draft-awb-sessions",
        headers=operator,
        json={"import_file_id": FILE_ID, "air_record_id": record_id, "draft_awb_number": "DRAFT-W15-001"},
    )
    assert session.status_code == 201, session.text
    session_id = session.json()["session_id"]
    assert session.json()["is_blocked_for_clearance"] is True

    assert client.get("/api/v1/air-freight/draft-awb-sessions", headers=operator).status_code == 200
    assert client.get(f"/api/v1/air-freight/draft-awb-sessions/{session_id}", headers=operator).status_code == 200
    assert client.put(f"/api/v1/air-freight/draft-awb-sessions/{session_id}", headers=operator, json={"notes": "Checked"}).status_code == 200

    # Operator (IMPORTER side) cannot submit BROKER approval (SoD + role match).
    wrong_role = client.post(
        f"/api/v1/air-freight/draft-awb-sessions/{session_id}/approve",
        headers=operator,
        json={"approver_role": "BROKER", "decision": "APPROVED"},
    )
    assert wrong_role.status_code == 403

    imp_ok = client.post(
        f"/api/v1/air-freight/draft-awb-sessions/{session_id}/approve",
        headers=operator,
        json={"approver_role": "IMPORTER", "decision": "APPROVED"},
    )
    assert imp_ok.status_code == 200, imp_ok.text
    assert imp_ok.json()["is_blocked_for_clearance"] is True

    # Independent CUSTOMS_BROKER user with explicit air_freight.approve completes dual approval.
    from modules.users.model import UserPermission

    db = session_factory()
    try:
        broker_role = db.query(Role).filter(Role.role_code == "CUSTOMS_BROKER").one()
        approve_perm = db.query(Permission).filter(Permission.permission_code == "air_freight.approve").one()
        broker_user = User(
            username="w15_broker_awb",
            email="w15_broker_awb@test.com",
            full_name="W15 Broker",
            hashed_password=hash_password("Password123"),
            role=broker_role.role_code,
            role_id=broker_role.role_id,
            is_active=True,
        )
        db.add(broker_user)
        db.flush()
        db.add(UserPermission(user_id=broker_user.user_id, permission_id=approve_perm.permission_id, is_granted=True))
        db.commit()
        broker_headers = {"Authorization": f"Bearer {create_access_token({'sub': str(broker_user.user_id), 'role': broker_user.role})}"}
    finally:
        db.close()

    approved = client.post(
        f"/api/v1/air-freight/draft-awb-sessions/{session_id}/approve",
        headers=broker_headers,
        json={"approver_role": "BROKER", "decision": "APPROVED"},
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "APPROVED"
    assert approved.json()["is_blocked_for_clearance"] is False

    assert client.delete(f"/api/v1/air-freight/operations/records/{record_id}", headers=operator).status_code == 204


def test_air_freight_approval_requires_approve_permission(client, session_factory, operator):
    session = client.post("/api/v1/air-freight/draft-awb-sessions", headers=operator, json={"import_file_id": FILE_ID})
    session_id = session.json()["session_id"]
    db = session_factory()
    try:
        manage_only = db.query(Permission).filter(Permission.permission_code == "air_freight.manage").one()
        view_only = db.query(Permission).filter(Permission.permission_code == "air_freight.view").one()
        role = Role(role_code="W15_AWB_EDITOR", name_en="AWB Editor", name_ar="محرر بوليصة", is_active=True)
        db.add(role)
        db.flush()
        db.add_all([
            RolePermission(role_id=role.role_id, permission_id=manage_only.permission_id),
            RolePermission(role_id=role.role_id, permission_id=view_only.permission_id),
        ])
        user = User(username="awb_editor", email="awb@test.com", full_name="AWB Editor", hashed_password="x", role=role.role_code, role_id=role.role_id, is_active=True)
        db.add(user)
        db.commit()
        headers = {"Authorization": f"Bearer {create_access_token({'sub': str(user.user_id), 'role': user.role})}"}
    finally:
        db.close()

    res = client.post(f"/api/v1/air-freight/draft-awb-sessions/{session_id}/approve", headers=headers, json={"approver_role": "BROKER", "decision": "APPROVED"})
    assert res.status_code == 403
    assert "air_freight.approve" in res.json()["detail"]


def test_compliance_and_container_loader_permitted_roles(client, customs, auditor, finance):
    for headers in (customs, auditor):
        res = client.post("/api/v1/compliance/pre-acid-check", headers=headers, json=PRE_ACID_PAYLOAD)
        assert res.status_code == 200, res.text
        assert "overall_status" in res.json()

    for headers in (auditor, finance):
        specs = client.get("/api/v1/container-loader/specs", headers=headers)
        assert specs.status_code == 200
        assert len(specs.json()) >= 4

        evaluated = client.post("/api/v1/container-loader/evaluate", headers=headers, json=LOADER_PAYLOAD)
        assert evaluated.status_code == 200, evaluated.text
        assert evaluated.json()["recommended_container"]

    # Finance Officer has no compliance grant, and Customs Officer has no container-loader grant.
    assert client.post("/api/v1/compliance/pre-acid-check", headers=finance, json=PRE_ACID_PAYLOAD).status_code == 403
    assert client.get("/api/v1/container-loader/specs", headers=customs).status_code == 403


def test_smart_checklists_read_manage_and_override_separation(client, operator, customs, auditor):
    # Read-only GET on uninitialized file does NOT seed and fails closed.
    uninit = client.get(f"/api/v1/import-files/{FILE_ID}/checklist", headers=auditor)
    assert uninit.status_code == 200, uninit.text
    assert uninit.json()["total_items"] == 0
    assert uninit.json()["is_gate_blocked"] is True

    # Read-only enforce-gate fails closed (409) without seeding on uninitialized file.
    uninit_gate = client.post(f"/api/v1/import-files/{FILE_ID}/checklist/enforce-gate?target_phase=IN_TRANSIT", headers=auditor)
    assert uninit_gate.status_code == 409
    assert uninit_gate.json()["detail"]["code"] == "CHECKLIST_NOT_INITIALIZED"

    # AUDITOR_VIEWER cannot initialize checklists (requires smart_checklists.manage).
    assert client.post(f"/api/v1/import-files/{FILE_ID}/checklist/initialize", headers=auditor).status_code == 403

    # Explicit initialization by operator seeds the checklist.
    summary = client.post(f"/api/v1/import-files/{FILE_ID}/checklist/initialize", headers=operator)
    assert summary.status_code == 200, summary.text
    assert summary.json()["total_items"] > 0
    item_id = summary.json()["items"][0]["item_id"]

    assert client.get(f"/api/v1/import-files/{FILE_ID}/checklist/gatekeeper-status?target_phase=IN_TRANSIT", headers=customs).status_code == 200
    gate = client.post(f"/api/v1/import-files/{FILE_ID}/checklist/enforce-gate?target_phase=IN_TRANSIT", headers=auditor)
    assert gate.status_code == 409  # blocked by pending mandatory items, proving view auth passed
    assert gate.json()["detail"]["code"] == "CHECKLIST_GATE_BLOCKED"

    toggled = client.patch(f"/api/v1/import-files/{FILE_ID}/checklist/{item_id}/toggle", headers=customs, json={"status": "PASSED", "notes": "Verified"})
    assert toggled.status_code == 200
    synced = client.post(f"/api/v1/import-files/{FILE_ID}/checklist/auto-sync", headers=operator)
    assert synced.status_code == 200

    # Customs Officer manages checklist items but cannot waive mandatory gates.
    override_denied = client.post(f"/api/v1/import-files/{FILE_ID}/checklist/{item_id}/override", headers=customs, json={"reason": "Supplier delay"})
    assert override_denied.status_code == 403
    assert "smart_checklists.override" in override_denied.json()["detail"]

    overridden = client.post(f"/api/v1/import-files/{FILE_ID}/checklist/{item_id}/override", headers=operator, json={"reason": "Approved exception"})
    assert overridden.status_code == 200, overridden.text
    assert overridden.json()["status"] == "WAIVED"

    resolved = client.post(f"/api/v1/import-files/{FILE_ID}/checklist/resolve-all", headers=operator)
    assert resolved.status_code == 200
    assert resolved.json()["is_gate_blocked"] is False

    # After initialization + resolving all mandatory items, enforce-gate passes read-only under view permission.
    gate_clear = client.post(f"/api/v1/import-files/{FILE_ID}/checklist/enforce-gate?target_phase=IN_TRANSIT", headers=auditor)
    assert gate_clear.status_code == 200, gate_clear.text
    assert gate_clear.json()["can_advance"] is True


def test_vessel_tracking_operator_lifecycle_and_customs_read_only(client, operator, customs):
    vessel = client.post("/api/v1/vessel-tracking/vessels", headers=operator, json={"vessel_name": "MV W15 TEST", "imo_number": "9776432"})
    assert vessel.status_code == 201, vessel.text
    vessel_id = vessel.json()["vessel_id"]

    telemetry = client.post(
        "/api/v1/vessel-tracking/telemetry",
        headers=operator,
        json={"vessel_id": vessel_id, "latitude": 31.2, "longitude": 29.9, "speed_knots": 14.0},
    )
    assert telemetry.status_code == 201, telemetry.text

    assert client.get("/api/v1/vessel-tracking/vessels/1/history", headers=customs).status_code == 200
    assert client.get("/api/v1/vessel-tracking/radar/overview", headers=customs).status_code == 200
    tracking = client.get(f"/api/v1/vessel-tracking/shipment/{FILE_ID}", headers=customs)
    assert tracking.status_code == 200, tracking.text

    for payload in ({"import_file_id": FILE_ID, "notes": "On track"}, {"import_file_id": FILE_ID}):
        endpoint = "/api/v1/vessel-tracking/record-followup" if "notes" in payload else "/api/v1/vessel-tracking/confirm-on-schedule"
        assert client.post(endpoint, headers=operator, json=payload).status_code == 200
    assert client.post(f"/api/v1/vessel-tracking/simulate-step/{FILE_ID}", headers=operator).status_code == 200
    assert client.post(f"/api/v1/vessel-tracking/sync-demurrage/{FILE_ID}", headers=operator).status_code == 200
    arrived = client.post(f"/api/v1/vessel-tracking/confirm-arrival/{FILE_ID}", headers=operator, json={})
    assert arrived.status_code == 200, arrived.text

    # Customs Officer can view tracking but cannot mutate vessel state.
    assert client.post("/api/v1/vessel-tracking/vessels", headers=customs, json={"vessel_name": "MV DENIED"}).status_code == 403
    assert client.post(f"/api/v1/vessel-tracking/confirm-arrival/{FILE_ID}", headers=customs, json={}).status_code == 403
    assert client.post(f"/api/v1/vessel-tracking/sync-demurrage/{FILE_ID}", headers=customs).status_code == 403


def test_auditor_viewer_can_read_but_cannot_write_any_module(client, auditor):
    assert client.get("/api/v1/bank-form4", headers=auditor).status_code == 200
    assert client.get("/api/v1/air-freight/operations/records", headers=auditor).status_code == 200
    assert client.get("/api/v1/vessel-tracking/radar/overview", headers=auditor).status_code == 200

    for method, path, permission in ROUTE_PERMISSION_MATRIX:
        if permission.endswith(".view") or method == "GET":
            continue
        res = client.request(method, path, headers=auditor, json={})
        assert res.status_code == 403, f"AUDITOR_VIEWER unexpectedly allowed on {method} {path}"
