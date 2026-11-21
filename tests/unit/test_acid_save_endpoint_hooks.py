"""
Tests for ACID Importer Tax ID Match Rule wired into real production save endpoints.
- POST /api/v1/import-documentation/acid-sessions (ACID Session Save)
- POST /api/v1/import-files (Import File Save)
"""

import pytest
from datetime import date, timedelta
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from main import app
from database.database import Base, get_db
from modules.auth.service import create_access_token
from modules.import_companies.model import ImportCompany
from modules.suppliers.model import Supplier
from modules.incoterms.model import Incoterm
from modules.projects.model import Project
from modules.import_files.model import ImportFile


@pytest.fixture
def isolated_db():
    """Sets up an isolated SQLite in-memory database."""
    engine = create_engine(
        "sqlite:///:memory:",
        echo=False,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = TestingSession()
    try:
        # Seed company with vat_id="100-200-300" (normalized: 100200300)
        company = ImportCompany(
            company_id=1,
            importer_name="Delta Industrial Manufacturing SAE",
            vat_id="100-200-300",
            registration_number="CR-778899",
            address="Industrial Zone, 10th of Ramadan",
            country="Egypt",
            importer_id="IMP-EG-100200",
            importer_id_expiry=date(2028, 1, 1),
            vat_id_expiry=date(2028, 1, 1),
            registration_expiry=date(2028, 1, 1),
            is_active=True,
        )
        db.add(company)

        supplier = Supplier(
            supplier_id=1,
            supplier_code="SUP-CN-001",
            company_name="Shanghai Extrusion Machinery Co., Ltd",
            supplier_type="Manufacturer",
            registration_type="Direct",
            foreign_exporter_id="EXP-CN-889911",
            cargox_platform_id="CGX-CN-889911",
            foreign_exporter_country="China",
            foreign_exporter_country_code="CN",
            address="Pudong New District, Shanghai, China",
            email="export@shanghaiextrusion.cn",
            is_active=True,
        )
        db.add(supplier)

        incoterm = Incoterm(incoterm_id=1, incoterm_code="FOB", incoterm_name="Free on Board")
        db.add(incoterm)

        project = Project(
            project_id=1,
            project_code="PRJ-2026-001",
            project_name="Extruder Line Expansion",
            project_owner="Logistics Manager",
            company_id=1,
            supplier_id=1,
            incoterm_id=1,
            total_budget_usd=500000.0,
            is_active=True,
        )
        db.add(project)

        import_file = ImportFile(
            import_file_id=1,
            import_file_code="IMP-2026-0001",
            custom_file_number="FILE-2026-001",
            company_id=1,
            company_name="Delta Industrial Manufacturing SAE",
            supplier_id=1,
            supplier_name="Shanghai Extrusion Machinery Co., Ltd",
            po_number="PO-2026-001",
            pi_number="PI-2026-8899",
            shipment_mode="Sea FCL",
            current_module="Phase 2 - Shipment Initiation",
            current_stage="STEP_05 إصدار رقم ACID نافذة",
            progress_percent=35.0,
            next_action="استخراج وتدقيق الرقم التعريفي المبدئي ACID عبر منظومة نافذة",
            is_active=True,
        )
        db.add(import_file)

        from modules.users.model import User
        admin = User(
            user_id=1,
            username="admin",
            email="admin@test.com",
            hashed_password="hashed_placeholder_123",
            full_name="Administrator",
            role="ADMIN",
            is_active=True,
            must_change_password=False,
            token_version=0,
        )
        db.add(admin)
        db.commit()

        yield db
    finally:
        db.close()


@pytest.fixture
def client(isolated_db):
    def override_get_db():
        try:
            yield isolated_db
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    token = create_access_token(data={"sub": "1", "role": "ADMIN", "tv": 0})
    test_client = TestClient(app)
    test_client.headers.update({"Authorization": f"Bearer {token}"})
    yield test_client
    app.dependency_overrides.pop(get_db, None)


def _acid_payload(acid_number: str) -> dict:
    return {
        "import_file_id": 1,
        "acid_number": acid_number,
        "importer_name": "Delta Industrial Manufacturing SAE",
        "importer_tax_id": "100-200-300",
        "exporter_name": "Shanghai Extrusion Machinery Co., Ltd",
        "exporter_reg_id": "EXP-CN-889911",
        "exporter_country": "China",
        "proforma_invoice_no": "PI-2026-8899",
        "pol_name": "Shanghai Port",
        "pod_name": "Alexandria Port",
        "requested_date": "2026-06-01",
        "generated_date": "2026-06-04",
        "expiry_date": "2026-11-30",
    }


def test_acid_session_save_matching_prefix_passes(client):
    """When first 9 digits of ACID match importer vat_id (100200300), session save succeeds."""
    matching_acid = "1002003001025810014"
    resp = client.post("/api/v1/import-documentation/acid-sessions", json=_acid_payload(matching_acid))
    assert resp.status_code in [200, 201], resp.text
    assert resp.json()["acid_number"] == matching_acid


def test_acid_session_save_mismatch_warning_default_allows_save(client, caplog):
    """Under default severity (WARNING), mismatch allows session save and logs warning."""
    mismatch_acid = "7000120121025810014"  # Prefix 700012012 != 100200300

    with caplog.at_level("WARNING"):
        resp = client.post("/api/v1/import-documentation/acid-sessions", json=_acid_payload(mismatch_acid))
    assert resp.status_code in [200, 201], resp.text
    assert resp.json()["acid_number"] == mismatch_acid
    assert any("ACID Importer Tax ID Match Warning" in r.message for r in caplog.records)


def test_acid_session_save_mismatch_blocking_blocks_save(client, monkeypatch):
    """When ACID_TAX_ID_MISMATCH_SEVERITY=BLOCKING, mismatch rejects session save with HTTP 400."""
    monkeypatch.setenv("ACID_TAX_ID_MISMATCH_SEVERITY", "BLOCKING")
    mismatch_acid = "7000120121025810014"

    resp = client.post("/api/v1/import-documentation/acid-sessions", json=_acid_payload(mismatch_acid))
    assert resp.status_code == 400
    err = resp.json()["detail"]
    assert err["code"] == "ACID_TAX_ID_MISMATCH"
    assert err["severity"] == "BLOCKING"
    assert "الضريبية" in err["message_ar"]


def test_import_file_save_mismatch_blocking_blocks_save(client, monkeypatch):
    """When ACID_TAX_ID_MISMATCH_SEVERITY=BLOCKING, mismatch rejects import file save with HTTP 400."""
    monkeypatch.setenv("ACID_TAX_ID_MISMATCH_SEVERITY", "BLOCKING")
    mismatch_acid = "7000120121025810014"

    payload = {
        "company_id": 1,
        "company_name": "Delta Industrial Manufacturing SAE",
        "supplier_id": 1,
        "supplier_name": "Shanghai Extrusion Machinery Co., Ltd",
        "acid_number": mismatch_acid,
        "custom_file_number": "FILE-NEW-TEST-99",
        "shipment_mode": "SEA",
    }
    resp = client.post("/api/v1/import-files", json=payload)
    assert resp.status_code == 400
    err = resp.json()["detail"]
    assert err["code"] == "ACID_TAX_ID_MISMATCH"
    assert err["severity"] == "BLOCKING"


def test_import_file_save_matching_prefix_passes(client):
    """When first 9 digits of ACID match importer vat_id (100200300), import file save succeeds."""
    matching_acid = "1002003001025810014"

    payload = {
        "company_id": 1,
        "company_name": "Delta Industrial Manufacturing SAE",
        "supplier_id": 1,
        "supplier_name": "Shanghai Extrusion Machinery Co., Ltd",
        "acid_number": matching_acid,
        "custom_file_number": "FILE-NEW-TEST-100",
        "shipment_mode": "SEA",
    }
    resp = client.post("/api/v1/import-files", json=payload)
    assert resp.status_code in [200, 201], resp.text
    assert resp.json()["acid_number"] == matching_acid
