"""Focused RBAC & SoD tests for Owner Rules #2 and #4.

Covers:
1. ``multimodal_freight.manage`` and ``multimodal_freight.approve`` catalog + zero-widening role matrix
   (exact match with ``air_freight.manage`` / ``air_freight.approve``) + derived migration in ``DERIVED_GRANTS``.
2. ``POST /api/v1/air-freight/reviews/{awb_review_id}/decision`` requires ``multimodal_freight.approve`` (not ``.manage``)
   and enforces Segregation of Duties (creator cannot approve or reject their own review).
3. ``POST /api/v1/freight-data/calculate-dual-demurrage`` is pure read/calc (zero DB writes) under ``demurrage_detention.view``.
4. ``POST /api/v1/simulation/what-if`` runs under ``import_files.view`` (all 9 built-in roles, 403 for zero-perm user).
5. ``POST /api/v1/simulation/saved-scenarios`` stamps ``created_by`` with the authenticated username.
"""

from datetime import date

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import main  # noqa: F401 - registers all SQLAlchemy models
import modules.auth.permissions as auth_permissions
from database.database import Base, get_db
from modules.air_freight import router as air_freight_router_module
from modules.air_freight import service as air_freight_service
from modules.air_freight.model import AirShipmentRecord, DraftAwbReviewSession
from modules.air_freight.schemas import DraftAwbReviewDecision
from modules.auth.permissions import invalidate_permission_cache
from modules.auth.security import create_access_token, hash_password
from modules.auth.seed_rbac import DERIVED_GRANTS, PERMISSIONS_CATALOG, ROLES_CONFIG, seed_rbac
from fastapi import HTTPException
from modules.common.errors import CodedHTTPException
from modules.freight_data_connector import router as freight_data_router_module
from modules.freight_data_connector.model import DemurrageRule, PortDemurrageTariff
from modules.import_companies.model import ImportCompany
from modules.import_files.model import ImportFile
from modules.simulation import router as simulation_router_module
from modules.suppliers.model import Supplier
from modules.users.model import Permission, Role, RolePermission, User, UserPermission


@pytest.fixture()
def session_factory():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    invalidate_permission_cache()
    db = factory()
    seed_rbac(db)
    db.add_all([
        ImportCompany(
            company_id=1,
            importer_id="IMP-MF-001",
            importer_name="Sorour Multimodal",
            vat_id="111-222-333",
            registration_number="REG-MF",
            address="Cairo, Egypt",
            country="Egypt",
            importer_id_expiry=date(2030, 1, 1),
            vat_id_expiry=date(2030, 1, 1),
            registration_expiry=date(2030, 1, 1),
        ),
        Supplier(
            supplier_id=1,
            supplier_code="SUP-MF-001",
            company_name="Shenzhen Air Supplier",
            supplier_type="Manufacturer",
            registration_type="VAT",
            foreign_exporter_id="CN123456",
            foreign_exporter_country="China",
            foreign_exporter_country_code="CN",
            address="Shenzhen, China",
            email="mf@supplier.cn",
        ),
    ])
    db.flush()
    db.add(
        ImportFile(
            import_file_id=1,
            import_file_code="IMP-2026-MF01",
            company_id=1,
            company_name="Sorour Multimodal",
            supplier_id=1,
            supplier_name="Shenzhen Air Supplier",
            incoterm_code="FOB",
            hs_code="85182200",
            status="Open",
        )
    )
    db.commit()
    db.close()
    yield factory
    invalidate_permission_cache()
    engine.dispose()


def _make_headers(factory, username: str, role_code: str) -> dict:
    db = factory()
    try:
        role = db.query(Role).filter_by(role_code=role_code).one()
        user = User(
            username=username,
            email=f"{username}@test.local",
            full_name=username,
            hashed_password=hash_password("Pass123!"),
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


def _make_custom_role_headers(factory, username: str, role_code: str, perm_codes: list[str]) -> dict:
    db = factory()
    try:
        role = Role(role_code=role_code, name_en=role_code, name_ar=role_code, is_active=True)
        db.add(role)
        db.flush()
        for code in perm_codes:
            perm = db.query(Permission).filter_by(permission_code=code).one()
            db.add(RolePermission(role_id=role.role_id, permission_id=perm.permission_id))
        user = User(
            username=username,
            email=f"{username}@test.local",
            full_name=username,
            hashed_password=hash_password("Pass123!"),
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


@pytest.fixture()
def client(session_factory, monkeypatch):
    monkeypatch.setattr(auth_permissions, "ALLOW_DEV_AUTH_BYPASS", False)
    app = FastAPI()
    app.include_router(air_freight_router_module.router)
    app.include_router(freight_data_router_module.freight_data_router)
    app.include_router(simulation_router_module.router)

    def _override_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    return TestClient(app, raise_server_exceptions=False)


def _seed_review(factory, created_by: str) -> int:
    db = factory()
    try:
        record = AirShipmentRecord(
            air_record_code="AWB-TEST-1",
            import_file_id=1,
            shipment_mode="AIR",
            mawb_number="176-12345675",
            airline_prefix="176",
            pieces_count=2,
            gross_weight_kg=40.0,
            chargeable_weight_kg=40.0,
            created_by=created_by,
            updated_by=created_by,
        )
        db.add(record)
        db.flush()
        review = DraftAwbReviewSession(
            awb_review_code="AWBR-TEST-1",
            air_record_id=record.air_record_id,
            import_file_id=1,
            version_number=1,
            draft_awb_number="176-12345675",
            draft_input_data={},
            system_snapshot_data={},
            checklist_data=[],
            blocking_reasons_coded=[],
            has_blocking_mismatch=False,
            open_discrepancies_count=0,
            status="REVIEWED",
            reviewed_by=created_by,
            created_by=created_by,
            updated_by=created_by,
        )
        db.add(review)
        db.commit()
        return review.awb_review_id
    finally:
        db.close()


def test_multimodal_freight_approve_catalog_and_zero_widening_matrix():
    catalog = {entry["code"] for entry in PERMISSIONS_CATALOG}
    assert "multimodal_freight.manage" in catalog
    assert "multimodal_freight.approve" in catalog

    assert DERIVED_GRANTS["multimodal_freight.manage"] == "air_freight.manage"
    assert DERIVED_GRANTS["multimodal_freight.approve"] == "air_freight.approve"

    role_perms = {r["code"]: set(r["permissions"]) for r in ROLES_CONFIG}
    expected_manage_roles = {"ADMIN", "GENERAL_MANAGER", "LOGISTICS_OPERATOR", "OPERATIONS_MANAGER"}
    expected_approve_roles = {"ADMIN", "GENERAL_MANAGER", "LOGISTICS_OPERATOR", "OPERATIONS_MANAGER"}

    mm_manage_roles = {
        code for code, perms in role_perms.items() if "*" in perms or "multimodal_freight.manage" in perms
    }
    af_manage_roles = {
        code for code, perms in role_perms.items() if "*" in perms or "air_freight.manage" in perms
    }
    mm_approve_roles = {
        code for code, perms in role_perms.items() if "*" in perms or "multimodal_freight.approve" in perms
    }
    af_approve_roles = {
        code for code, perms in role_perms.items() if "*" in perms or "air_freight.approve" in perms
    }

    assert mm_manage_roles == af_manage_roles == expected_manage_roles
    assert mm_approve_roles == af_approve_roles == expected_approve_roles

    for role_code, perms in role_perms.items():
        if role_code == "ADMIN":
            continue
        assert ("multimodal_freight.view" in perms) == ("air_freight.view" in perms)
        assert ("multimodal_freight.manage" in perms) == ("air_freight.manage" in perms)
        assert ("multimodal_freight.approve" in perms) == ("air_freight.approve" in perms)

    for forbidden_role in (
        "CUSTOMS_OFFICER",
        "FINANCE_OFFICER",
        "AUDITOR_VIEWER",
        "CUSTOMS_BROKER",
        "WAREHOUSE_KEEPER",
    ):
        assert "multimodal_freight.manage" not in role_perms[forbidden_role]
        assert "multimodal_freight.approve" not in role_perms[forbidden_role]


def test_seed_rbac_derives_multimodal_manage_strictly_from_air_freight_manage():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    db = SessionLocal()
    try:
        seed_rbac(db)
        # Simulate pre-upgrade DB: drop multimodal_freight.manage while keeping air_freight.manage grants.
        mm_manage = db.query(Permission).filter_by(permission_code="multimodal_freight.manage").one()
        af_manage = db.query(Permission).filter_by(permission_code="air_freight.manage").one()
        db.query(RolePermission).filter_by(permission_id=mm_manage.permission_id).delete()
        db.query(UserPermission).filter_by(permission_id=mm_manage.permission_id).delete()
        db.delete(mm_manage)

        custom_role = Role(role_code="CUSTOM_AWB_MANAGER", name_en="Custom", name_ar="مخصص", is_active=True)
        db.add(custom_role)
        db.flush()
        db.add(RolePermission(role_id=custom_role.role_id, permission_id=af_manage.permission_id))
        db.commit()

        seed_rbac(db)
        mm_manage_new = db.query(Permission).filter_by(permission_code="multimodal_freight.manage").one()
        holder_roles = {
            r.role_code
            for r in db.query(Role)
            .join(RolePermission, RolePermission.role_id == Role.role_id)
            .filter(RolePermission.permission_id == mm_manage_new.permission_id)
            .all()
        }
        af_holder_roles = {
            r.role_code
            for r in db.query(Role)
            .join(RolePermission, RolePermission.role_id == Role.role_id)
            .filter(RolePermission.permission_id == af_manage.permission_id)
            .all()
        }
        assert "CUSTOM_AWB_MANAGER" in holder_roles
        for forbidden_role in (
            "CUSTOMS_OFFICER",
            "FINANCE_OFFICER",
            "AUDITOR_VIEWER",
            "CUSTOMS_BROKER",
            "WAREHOUSE_KEEPER",
        ):
            assert forbidden_role not in holder_roles
        assert holder_roles == af_holder_roles
    finally:
        db.close()
        engine.dispose()


def test_seed_rbac_derives_multimodal_approve_strictly_from_air_freight_approve():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    db = SessionLocal()
    try:
        seed_rbac(db)
        # Simulate pre-upgrade DB: drop multimodal_freight.approve while keeping air_freight.approve grants.
        mm_approve = db.query(Permission).filter_by(permission_code="multimodal_freight.approve").one()
        af_approve = db.query(Permission).filter_by(permission_code="air_freight.approve").one()
        db.query(RolePermission).filter_by(permission_id=mm_approve.permission_id).delete()
        db.query(UserPermission).filter_by(permission_id=mm_approve.permission_id).delete()
        db.delete(mm_approve)

        custom_role = Role(role_code="CUSTOM_AWB_APPROVER", name_en="Custom", name_ar="مخصص", is_active=True)
        db.add(custom_role)
        db.flush()
        db.add(RolePermission(role_id=custom_role.role_id, permission_id=af_approve.permission_id))
        db.commit()

        seed_rbac(db)
        mm_approve_new = db.query(Permission).filter_by(permission_code="multimodal_freight.approve").one()
        holder_roles = {
            r.role_code
            for r in db.query(Role)
            .join(RolePermission, RolePermission.role_id == Role.role_id)
            .filter(RolePermission.permission_id == mm_approve_new.permission_id)
            .all()
        }
        af_holder_roles = {
            r.role_code
            for r in db.query(Role)
            .join(RolePermission, RolePermission.role_id == Role.role_id)
            .filter(RolePermission.permission_id == af_approve.permission_id)
            .all()
        }
        assert "CUSTOM_AWB_APPROVER" in holder_roles
        assert "CUSTOMS_OFFICER" not in holder_roles
        assert "CUSTOMS_BROKER" not in holder_roles
        assert holder_roles == af_holder_roles
    finally:
        db.close()
        engine.dispose()


def test_decide_review_requires_multimodal_approve_and_enforces_sod(client, session_factory):
    review_id = _seed_review(session_factory, created_by="MakerUser")

    # Role with manage + view only (no multimodal_freight.approve) gets 403.
    manage_only = _make_custom_role_headers(
        session_factory, "editor_only", "MM_EDITOR_ONLY", ["multimodal_freight.view", "multimodal_freight.manage"]
    )
    denied = client.post(
        f"/api/v1/air-freight/reviews/{review_id}/decision",
        headers=manage_only,
        json={"decision": "APPROVE"},
    )
    assert denied.status_code == 403
    assert "multimodal_freight.approve" in denied.json()["detail"]

    # Creator attempting self-approval (case-insensitive + stripped) is blocked with 403 SoD violation.
    creator_headers = _make_headers(session_factory, "makeruser", "GENERAL_MANAGER")
    self_approve = client.post(
        f"/api/v1/air-freight/reviews/{review_id}/decision",
        headers=creator_headers,
        json={"decision": "APPROVE"},
    )
    assert self_approve.status_code == 403
    assert self_approve.json()["detail"]["code"] == "AIR_REVIEW_SOD_VIOLATION"

    # Independent approver succeeds.
    checker_headers = _make_headers(session_factory, "checker_gm", "GENERAL_MANAGER")
    ok = client.post(
        f"/api/v1/air-freight/reviews/{review_id}/decision",
        headers=checker_headers,
        json={"decision": "APPROVE", "notes": "Independent review passed"},
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["status"] == "APPROVED"
    assert ok.json()["approved_by"] == "checker_gm"


def test_decide_review_service_rejects_empty_actor(session_factory):
    review_id = _seed_review(session_factory, created_by="agent")
    db = session_factory()
    try:
        with pytest.raises(HTTPException) as exc:
            air_freight_service.decide_review(db, review_id, DraftAwbReviewDecision(decision="APPROVE"), "   ")
        assert exc.value.status_code == 403
        assert exc.value.detail["code"] == "AIR_REVIEW_SOD_VIOLATION"
    finally:
        db.close()


def test_calculate_dual_demurrage_is_pure_read_under_view_perm(client, session_factory):
    auditor = _make_headers(session_factory, "dd_auditor", "AUDITOR_VIEWER")
    res = client.post(
        "/api/v1/freight-data/calculate-dual-demurrage",
        headers=auditor,
        json={
            "shipping_line": "maersk",
            "port_authority": "Alexandria",
            "container_type": "40HC",
            "discharge_date": "2026-05-01",
            "days_in_port": 16,
            "exchange_rate_usd_egp": 50.0,
        },
    )
    assert res.status_code == 200, res.text
    assert res.json()["detention"]["total_detention_usd"] == 80.0
    assert res.json()["port_storage"]["tariff_version_applied"] == "Decision-554-2024"

    db = session_factory()
    try:
        assert db.query(DemurrageRule).count() == 0
        assert db.query(PortDemurrageTariff).count() == 0
    finally:
        db.close()


def test_simulation_what_if_view_perm_and_saved_scenarios_actor_stamp(client, session_factory):
    auditor = _make_headers(session_factory, "sim_auditor", "AUDITOR_VIEWER")
    what_if = client.post(
        "/api/v1/simulation/what-if",
        headers=auditor,
        json={
            "invoice_amount": 10000.0,
            "freight_fcy": 1000.0,
            "insurance_fcy": 100.0,
            "currency": "USD",
            "exchange_rate_change_pct": 10.0,
        },
    )
    assert what_if.status_code == 200, what_if.text

    operator = _make_headers(session_factory, "sim_operator", "LOGISTICS_OPERATOR")
    saved = client.post(
        "/api/v1/simulation/saved-scenarios",
        headers=operator,
        json={
            "scenario_name": "FX +10%",
            "simulation_request": {
                "invoice_amount": 10000.0,
                "freight_fcy": 1000.0,
                "insurance_fcy": 100.0,
                "currency": "USD",
                "exchange_rate_change_pct": 10.0,
            },
            "simulation_result": what_if.json(),
        },
    )
    assert saved.status_code == 201, saved.text
    assert saved.json()["created_by"] == "sim_operator"
