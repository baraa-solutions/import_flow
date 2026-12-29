"""
Unit tests for Batch 5 Stage 2 — D06 Route Preference (suggestion only, no auto-select).
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import main
from database.database import Base, get_db
from modules.auth.router import get_current_user
from modules.auth.security import hash_password
from modules.common.system_parameters import ROUTE_PREF_MIN_SHIPMENTS, SystemParameter
from modules.customs_clearance.model import CustomsClearanceRecord
from modules.freight_booking.model import ShipmentBooking
from modules.import_companies.model import ImportCompany
from modules.import_files.model import ImportFile
from modules.route_intelligence.service import recommend_routes_for_supplier_service
from modules.suppliers.model import Supplier
from modules.users.model import Permission, Role, RolePermission, User


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = Session()
    try:
        yield db
    finally:
        db.close()
        engine.dispose()


def _seed_base(db):
    company = ImportCompany(
        importer_name="El-Sorour Test Co",
        country="Egypt",
        address="Cairo",
        importer_id="IMP-D06-001",
        importer_id_expiry=date(2030, 1, 1),
        vat_id="200300400",
        vat_id_expiry=date(2030, 1, 1),
        registration_number="REG-D06-001",
        registration_expiry=date(2030, 1, 1),
    )
    supplier = Supplier(
        company_name="Shanghai Audio Tech",
        supplier_code="SUP-D06-01",
        supplier_type="Manufacturer",
        registration_type="Commercial Registration",
        foreign_exporter_id="CN-D06-111",
        foreign_exporter_country="China",
        foreign_exporter_country_code="CN",
        address="Shanghai, China",
    )
    db.add_all([company, supplier])
    db.commit()
    db.refresh(company)
    db.refresh(supplier)
    return company, supplier


def _add_shipment(
    db,
    company_id: int,
    supplier_id: int,
    code: str,
    *,
    pol: str,
    pod: str,
    line: str,
    transit_days: int | None,
    freight_usd: float | None,
    free_days: int | None = None,
    clearance_days: int | None = None,
    product_category: str = "Audio",
    hs_code: str = "85182200",
    shipment_mode: str = "SEA_FCL",
    status: str = "Completed",
    is_active: bool = True,
    is_direct: bool = True,
):
    imp = ImportFile(
        import_file_code=code,
        company_id=company_id,
        company_name="El-Sorour Test Co",
        supplier_id=supplier_id,
        supplier_name="Shanghai Audio Tech",
        shipment_mode=shipment_mode,
        product_category=product_category,
        hs_code=hs_code,
        port_of_loading=pol,
        port_of_discharge=pod,
        status=status,
        is_active=is_active,
    )
    db.add(imp)
    db.flush()

    now = datetime(2026, 6, 1, tzinfo=timezone.utc)
    bkg = ShipmentBooking(
        booking_code=f"BKG-{code}",
        import_file_id=imp.import_file_id,
        shipping_line_name=line,
        pol_name=pol,
        pod_name=pod,
        shipment_type="Ocean FCL" if shipment_mode == "SEA_FCL" else "Air",
        transport_mode=shipment_mode,
        is_direct_route=is_direct,
        atd=now if transit_days is not None else None,
        ata=(now + timedelta(days=transit_days)) if transit_days is not None else None,
        total_freight_cost_usd=freight_usd if freight_usd is not None else 0.0,
        free_demurrage_days=free_days,
        status="Confirmed",
        is_active=is_active,
    )
    db.add(bkg)

    if clearance_days is not None:
        clr = CustomsClearanceRecord(
            clearance_code=f"CLR-{code}",
            import_file_id=imp.import_file_id,
            inspection_date=now,
            release_date=now + timedelta(days=clearance_days),
            is_active=is_active,
        )
        db.add(clr)

    db.commit()
    db.refresh(imp)
    db.refresh(bkg)
    return imp, bkg


def test_insufficient_data_returns_no_fabricated_numbers(db_session):
    company, supplier = _seed_base(db_session)
    _add_shipment(
        db_session,
        company.company_id,
        supplier.supplier_id,
        "IMP-D06-ONE",
        pol="Shanghai",
        pod="Alexandria",
        line="MSC",
        transit_days=None,
        freight_usd=None,
        free_days=None,
        clearance_days=None,
    )

    resp = recommend_routes_for_supplier_service(db_session, supplier.supplier_id)
    assert resp.status == "INSUFFICIENT_DATA"
    assert resp.status_label_en == "Insufficient Data"
    assert resp.status_label_ar == "بيانات غير كافية"
    assert resp.matched_shipments_count == 1
    assert resp.min_shipments_required == 2
    assert resp.recommended_route is None
    assert resp.candidates == []
    assert resp.suggestion_only is True
    assert resp.auto_selected is False

    # Confirm none of the legacy fabricated defaults appear anywhere in payload
    raw = resp.model_dump()
    for forbidden in (28, 14, 4, 50.0, 35):
        assert forbidden not in raw.values()


def test_sufficient_history_ranks_without_mutating_bookings(db_session):
    company, supplier = _seed_base(db_session)
    # Route A (MSC, faster: 18d & 20d -> avg 19d, freight 2100)
    _, b1 = _add_shipment(
        db_session,
        company.company_id,
        supplier.supplier_id,
        "IMP-D06-A1",
        pol="Shanghai",
        pod="Alexandria",
        line="MSC",
        transit_days=18,
        freight_usd=2000.0,
        free_days=14,
        clearance_days=3,
        hs_code="85182200",
        product_category="Audio",
    )
    _add_shipment(
        db_session,
        company.company_id,
        supplier.supplier_id,
        "IMP-D06-A2",
        pol="Shanghai",
        pod="Alexandria",
        line="MSC",
        transit_days=20,
        freight_usd=2200.0,
        free_days=14,
        clearance_days=5,
        hs_code="85189900",
        product_category="Audio",
    )
    # Route B (Maersk, slower: 26d, freight 1900)
    _add_shipment(
        db_session,
        company.company_id,
        supplier.supplier_id,
        "IMP-D06-B1",
        pol="Ningbo",
        pod="Dekheila",
        line="Maersk",
        transit_days=26,
        freight_usd=1900.0,
        free_days=21,
        clearance_days=6,
        hs_code="85182210",
        product_category="Audio",
    )
    # Cancelled & soft-deleted & different HS4 should be excluded
    _add_shipment(
        db_session,
        company.company_id,
        supplier.supplier_id,
        "IMP-D06-CANC",
        pol="Shanghai",
        pod="Port Said",
        line="CMA CGM",
        transit_days=10,
        freight_usd=100.0,
        status="Cancelled",
        hs_code="85182200",
    )
    _add_shipment(
        db_session,
        company.company_id,
        supplier.supplier_id,
        "IMP-D06-DEL",
        pol="Shanghai",
        pod="Port Said",
        line="ONE",
        transit_days=9,
        freight_usd=100.0,
        is_active=False,
        hs_code="85182200",
    )
    _add_shipment(
        db_session,
        company.company_id,
        supplier.supplier_id,
        "IMP-D06-OTHER",
        pol="Hamburg",
        pod="Damietta",
        line="Hapag",
        transit_days=8,
        freight_usd=500.0,
        hs_code="94036000",
        product_category="Furniture",
    )

    resp = recommend_routes_for_supplier_service(
        db_session,
        supplier.supplier_id,
        hs_code="851822",
        product_category="Audio",
    )
    assert resp.status == "RECOMMENDED"
    assert resp.hs_code_prefix == "8518"
    assert resp.matched_shipments_count == 3
    assert resp.auto_selected is False
    assert resp.suggestion_only is True
    assert resp.recommended_route is not None
    assert resp.recommended_route.shipping_line == "MSC"
    assert resp.recommended_route.is_recommended is True
    assert resp.recommended_route.rank == 1
    assert resp.recommended_route.avg_transit_days == 19.0
    assert resp.recommended_route.avg_freight_usd == 2100.0
    assert resp.recommended_route.avg_clearance_days == 4.0
    assert resp.recommended_route.reason_code == "LOWEST_AVG_TRANSIT"
    assert resp.candidates[1].shipping_line == "Maersk"
    assert resp.candidates[1].is_recommended is False

    # Verify booking was NOT mutated
    db_session.refresh(b1)
    assert b1.shipping_line_name == "MSC"
    assert b1.status == "Confirmed"


def test_configurable_min_shipments_threshold(db_session):
    company, supplier = _seed_base(db_session)
    _add_shipment(
        db_session,
        company.company_id,
        supplier.supplier_id,
        "IMP-D06-T1",
        pol="Shanghai",
        pod="Alexandria",
        line="COSCO",
        transit_days=22,
        freight_usd=2500.0,
    )
    db_session.add(
        SystemParameter(
            param_key=ROUTE_PREF_MIN_SHIPMENTS,
            param_value="1",
            description="Test override",
            is_active=True,
        )
    )
    db_session.commit()

    resp = recommend_routes_for_supplier_service(db_session, supplier.supplier_id)
    assert resp.status == "RECOMMENDED"
    assert resp.min_shipments_required == 1
    assert resp.recommended_route.shipping_line == "COSCO"


def test_invalid_non_blank_hs_code_matches_nothing(db_session):
    company, supplier = _seed_base(db_session)
    _add_shipment(
        db_session,
        company.company_id,
        supplier.supplier_id,
        "IMP-D06-HS1",
        pol="Shanghai",
        pod="Alexandria",
        line="MSC",
        transit_days=20,
        freight_usd=2100.0,
        hs_code="85182200",
    )
    _add_shipment(
        db_session,
        company.company_id,
        supplier.supplier_id,
        "IMP-D06-HS2",
        pol="Shanghai",
        pod="Alexandria",
        line="MSC",
        transit_days=21,
        freight_usd=2200.0,
        hs_code="85182200",
    )
    # Non-blank invalid HS code must NOT drop the filter and broaden results
    resp = recommend_routes_for_supplier_service(db_session, supplier.supplier_id, hs_code="abc")
    assert resp.status == "INSUFFICIENT_DATA"
    assert resp.matched_shipments_count == 0
    assert resp.recommended_route is None


def test_recommendations_endpoint_rbac_401_403_200(db_session, monkeypatch):
    import modules.auth.permissions as auth_permissions

    company, supplier = _seed_base(db_session)
    _add_shipment(
        db_session, company.company_id, supplier.supplier_id, "IMP-D06-E1",
        pol="Shanghai", pod="Alexandria", line="MSC", transit_days=19, freight_usd=2100.0,
    )

    def _override_db():
        yield db_session

    # 1. Unauthenticated -> 401 (disable conftest dev-auth bypass for strict check)
    monkeypatch.setattr(auth_permissions, "ALLOW_DEV_AUTH_BYPASS", False)
    prev_overrides = dict(main.app.dependency_overrides)
    main.app.dependency_overrides.pop(get_current_user, None)
    main.app.dependency_overrides[get_db] = _override_db
    client = TestClient(main.app)
    try:
        r401 = client.get(f"/api/v1/route-intelligence/recommendations?supplier_id={supplier.supplier_id}")
        assert r401.status_code == 401

        # 2. Authenticated without master_data.view -> 403
        no_perm_role = Role(
            role_code="D06_NOPERM",
            name_en="No Perm Role",
            name_ar="دور بدون صلاحية",
            is_active=True,
        )
        db_session.add(no_perm_role)
        db_session.flush()
        no_perm_user = User(
            username="d06_noperm",
            email="d06_noperm@test.local",
            hashed_password=hash_password("Pass1234!"),
            full_name="No Perm",
            role="VIEWER",
            role_id=no_perm_role.role_id,
            is_active=True,
        )
        db_session.add(no_perm_user)
        db_session.commit()
        db_session.refresh(no_perm_user)

        from modules.auth.security import create_access_token

        token = create_access_token(
            {"sub": str(no_perm_user.user_id), "user_id": no_perm_user.user_id, "username": no_perm_user.username, "role": no_perm_user.role}
        )
        headers = {"Authorization": f"Bearer {token}"}
        r403 = client.get(
            f"/api/v1/route-intelligence/recommendations?supplier_id={supplier.supplier_id}",
            headers=headers,
        )
        assert r403.status_code == 403

        # 3. Authenticated with master_data.view -> 200
        perm = Permission(
            permission_code="master_data.view",
            module_name="master_data",
            action="view",
            name_en="View Master Data",
            name_ar="عرض البيانات الأساسية",
        )
        role = Role(
            role_code="D06_VIEWER",
            name_en="D06 Viewer",
            name_ar="عارض المسارات",
            is_active=True,
        )
        db_session.add_all([perm, role])
        db_session.flush()
        db_session.add(RolePermission(role_id=role.role_id, permission_id=perm.permission_id))
        no_perm_user.role_id = role.role_id
        db_session.commit()

        r200 = client.get(
            f"/api/v1/route-intelligence/recommendations?supplier_id={supplier.supplier_id}",
            headers=headers,
        )
        assert r200.status_code == 200
        body = r200.json()
        assert body["status"] == "INSUFFICIENT_DATA"
        assert body["status_label_ar"] == "بيانات غير كافية"
        assert body["auto_selected"] is False
    finally:
        main.app.dependency_overrides.clear()
        main.app.dependency_overrides.update(prev_overrides)
