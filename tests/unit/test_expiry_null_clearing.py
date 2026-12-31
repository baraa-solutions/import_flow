"""Backend PUT null-clearing vs omitted-preservation tests for suppliers & import_companies."""
from datetime import date
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database.database import Base, get_db
from modules.auth.permissions import require_permission
from modules.auth.router import get_current_user
from modules.import_companies.model import ImportCompany
from modules.import_companies.router import import_router
from modules.suppliers.model import Supplier
from modules.suppliers.router import supplier_router
from modules.users.model import User


@pytest.fixture
def client():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = SessionLocal()

    app = FastAPI()
    app.include_router(supplier_router)
    app.include_router(import_router)

    mock_user = User(user_id=1, username="tester", email="t@test.eg", is_active=True, hashed_password="x")
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: mock_user
    app.dependency_overrides[require_permission("master_data.edit")] = lambda: mock_user

    try:
        yield TestClient(app), db
    finally:
        app.dependency_overrides.clear()
        db.close()
        Base.metadata.drop_all(bind=engine)


def test_supplier_put_null_clears_and_omitted_preserves(client):
    tc, db = client
    sup = Supplier(
        supplier_code="SUP-CLR-1",
        company_name="Clear Test Supplier",
        supplier_type="Manufacturer",
        registration_type="Factory",
        foreign_exporter_id="EXP-CLR-1",
        foreign_exporter_country="Germany",
        foreign_exporter_country_code="DE",
        address="Berlin",
        registered_decree_43=True,
        decree_43_expiry=date(2028, 5, 1),
        white_list_registered=True,
        white_list_expiry=date(2028, 6, 1),
    )
    db.add(sup)
    db.commit()
    db.refresh(sup)

    # 1. Omitted fields must preserve values
    res_keep = tc.put(
        f"/api/v1/suppliers/{sup.supplier_id}",
        json={"notes": "keep dates", "version": sup.version},
    )
    assert res_keep.status_code == 200
    assert res_keep.json()["decree_43_expiry"] == "2028-05-01"
    assert res_keep.json()["white_list_expiry"] == "2028-06-01"

    # 2. Explicit null MUST clear dates in DB
    res_clear = tc.put(
        f"/api/v1/suppliers/{sup.supplier_id}",
        json={"decree_43_expiry": None, "white_list_expiry": None, "version": res_keep.json()["version"]},
    )
    assert res_clear.status_code == 200
    assert res_clear.json()["decree_43_expiry"] is None
    assert res_clear.json()["white_list_expiry"] is None


def test_import_company_put_null_clears_and_omitted_preserves(client):
    tc, db = client
    comp = ImportCompany(
        importer_name="Clear Test Importer",
        address="Cairo",
        country="Egypt",
        importer_id="IMP-CLR-1",
        importer_id_expiry=date(2029, 1, 1),
        vat_id="VAT-CLR-1",
        vat_id_expiry=date(2029, 1, 1),
        registration_number="CR-CLR-1",
        registration_expiry=date(2029, 1, 1),
        registered_decree_43=True,
        decree_43_expiry=date(2028, 7, 1),
        white_list_registered=True,
        white_list_expiry=date(2028, 8, 1),
    )
    db.add(comp)
    db.commit()
    db.refresh(comp)

    # 1. Omitted fields preserve existing dates
    res_keep = tc.put(
        f"/api/v1/import-companies/{comp.company_id}",
        json={"website": "https://example.com", "version": comp.version},
    )
    assert res_keep.status_code == 200
    assert res_keep.json()["decree_43_expiry"] == "2028-07-01"
    assert res_keep.json()["white_list_expiry"] == "2028-08-01"

    # 2. Explicit null clears dates
    res_clear = tc.put(
        f"/api/v1/import-companies/{comp.company_id}",
        json={"decree_43_expiry": None, "white_list_expiry": None, "version": res_keep.json()["version"]},
    )
    assert res_clear.status_code == 200
    assert res_clear.json()["decree_43_expiry"] is None
    assert res_clear.json()["white_list_expiry"] is None
