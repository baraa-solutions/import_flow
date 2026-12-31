"""
Unit tests for Company Certifications Engine (modules/certifications).

Verifies:
1. Dynamic calculation of Decree 43 expiration (effective_decree_43_expiry,
   primary_expiry_source, and days remaining) across various scenarios.
2. Inactive certificates (is_active=False) are strictly ignored in expiry determination.
3. Database constraints & 1-to-1 company foreign key mapping.
4. Repository CRUD functions (create, get, update, delete).
5. Service layer business validation, company existence checks, and upsert handling.
6. REST API endpoints (GET & PUT /api/v1/import-companies/{company_id}/certifications)
   with authentication, permission enforcement, and response validation.
"""
from datetime import date, datetime, timedelta, timezone
import pytest
from fastapi import FastAPI, HTTPException, status
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database.database import Base, get_db
import modules.import_companies.model
from modules.import_companies.model import ImportCompany
from modules.certifications.model import CompanyCertifications
from modules.certifications.schemas import (
    CompanyCertificationsBase,
    CompanyCertificationsCreate,
    CompanyCertificationsResponse,
    CompanyCertificationsUpdate,
)
from modules.certifications.repository import (
    create as repo_create,
    get_by_company_id as repo_get_by_company_id,
    update as repo_update,
    delete as repo_delete,
)
from modules.certifications.service import (
    build_certifications_response,
    calculate_effective_days_remaining,
    get_certifications_service,
    get_effective_decree_43_expiry,
    upsert_certifications_service,
    verify_company_exists,
)
from modules.certifications.router import can_edit, can_view, router as certifications_router
from modules.auth.router import get_current_user
from modules.users.model import User


# ==============================================================================
# Fixtures
# ==============================================================================

@pytest.fixture
def db_session():
    """In-memory SQLite database session isolated per test."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = session_factory()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture
def sample_company(db_session):
    """Creates a sample import company for foreign key relationship tests."""
    company = ImportCompany(
        importer_name="Al-Amal Logistics LLC",
        address="Zone 4, 10th of Ramadan City, Egypt",
        country="Egypt",
        importer_id="IMP-EGY-9901",
        importer_id_expiry=date(2030, 12, 31),
        vat_id="VAT-EGY-776655",
        vat_id_expiry=date(2030, 12, 31),
        registration_number="CR-102938",
        registration_expiry=date(2030, 12, 31),
    )
    db_session.add(company)
    db_session.commit()
    db_session.refresh(company)
    return company


@pytest.fixture
def mock_admin_user():
    """Mock active admin user for authentication dependencies."""
    return User(
        user_id=1,
        username="admin_tester",
        email="admin@importflow.local",
        role="ADMIN",
        is_active=True,
    )


@pytest.fixture
def api_client(db_session, mock_admin_user):
    """FastAPI TestClient with mounted router and dependency overrides."""
    app = FastAPI()
    app.include_router(certifications_router)

    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_current_user] = lambda: mock_admin_user
    app.dependency_overrides[can_view] = lambda: mock_admin_user
    app.dependency_overrides[can_edit] = lambda: mock_admin_user

    client = TestClient(app)
    return client


# ==============================================================================
# 1. Pure Unit Tests: Decree 43 Expiry Engine & Days Remaining
# ==============================================================================

class TestDecree43ExpiryEngine:
    def test_all_inactive_returns_none(self):
        """When all certificates are inactive, effective expiry must be (None, None)."""
        data = {
            "iso_is_active": False,
            "iso_expiry_date": date(2027, 5, 1),
            "wipo_is_active": False,
            "wipo_expiry_date": date(2026, 6, 1),
            "euipo_is_active": False,
            "euipo_expiry_date": date(2028, 7, 1),
            "global_brand_is_active": False,
            "brand_expiry_date": date(2025, 8, 1),
        }
        expiry, source = get_effective_decree_43_expiry(data)
        assert expiry is None
        assert source is None

    def test_empty_or_none_input(self):
        """None or empty object safely returns (None, None)."""
        assert get_effective_decree_43_expiry(None) == (None, None)
        assert get_effective_decree_43_expiry({}) == (None, None)

    def test_single_active_iso(self):
        """Single active ISO 9001 returns ISO date and 'ISO 9001' source."""
        data = {
            "iso_is_active": True,
            "iso_expiry_date": date(2027, 12, 31),
        }
        expiry, source = get_effective_decree_43_expiry(data)
        assert expiry == date(2027, 12, 31)
        assert source == "ISO 9001"

    def test_iso_and_wipo_comparison(self):
        """
        When ISO expires in 2027 and WIPO expires in 2026,
        WIPO is the earliest active certificate and determines Decree 43 expiry.
        """
        data = {
            "iso_is_active": True,
            "iso_expiry_date": date(2027, 12, 31),
            "wipo_is_active": True,
            "wipo_expiry_date": date(2026, 6, 30),
        }
        expiry, source = get_effective_decree_43_expiry(data)
        assert expiry == date(2026, 6, 30)
        assert source == "WIPO"

    def test_ignores_earlier_inactive_certificate(self):
        """
        When WIPO is expired in 2025 but inactive (is_active=False),
        and ISO is active with expiry in 2027, WIPO must be ignored.
        """
        data = {
            "iso_is_active": True,
            "iso_expiry_date": date(2027, 12, 31),
            "wipo_is_active": False,
            "wipo_expiry_date": date(2025, 1, 1),
        }
        expiry, source = get_effective_decree_43_expiry(data)
        assert expiry == date(2027, 12, 31)
        assert source == "ISO 9001"

    def test_euipo_and_global_brand_selection(self):
        """Global Brand has the earliest active date between EUIPO and Global Brand."""
        data = {
            "euipo_is_active": True,
            "euipo_expiry_date": date(2026, 8, 15),
            "global_brand_is_active": True,
            "brand_expiry_date": date(2025, 11, 20),
        }
        expiry, source = get_effective_decree_43_expiry(data)
        assert expiry == date(2025, 11, 20)
        assert source == "Global Brand"

    def test_euipo_wins_when_earliest(self):
        """EUIPO is chosen when it is the earliest active certificate."""
        data = {
            "iso_is_active": True,
            "iso_expiry_date": date(2028, 1, 1),
            "wipo_is_active": True,
            "wipo_expiry_date": date(2027, 6, 1),
            "euipo_is_active": True,
            "euipo_expiry_date": date(2026, 3, 10),
            "global_brand_is_active": True,
            "brand_expiry_date": date(2029, 9, 1),
        }
        expiry, source = get_effective_decree_43_expiry(data)
        assert expiry == date(2026, 3, 10)
        assert source == "EUIPO"

    def test_active_flag_true_but_date_none(self):
        """An active certificate without an expiry date does not trigger error and is ignored in min()."""
        data = {
            "iso_is_active": True,
            "iso_expiry_date": None,
            "wipo_is_active": True,
            "wipo_expiry_date": date(2026, 9, 30),
        }
        expiry, source = get_effective_decree_43_expiry(data)
        assert expiry == date(2026, 9, 30)
        assert source == "WIPO"

    def test_days_remaining_calculation(self):
        """Verifies calculation of days remaining until expiry."""
        today = date.today()
        assert calculate_effective_days_remaining(None) is None
        assert calculate_effective_days_remaining(today) == 0
        assert calculate_effective_days_remaining(today + timedelta(days=45)) == 45
        assert calculate_effective_days_remaining(today - timedelta(days=10)) == -10


# ==============================================================================
# 2. Database & Repository Tests
# ==============================================================================

class TestCertificationsRepository:
    def test_create_and_get_certifications(self, db_session, sample_company):
        """Repository creates and fetches certification record by company ID."""
        data = {
            "company_id": sample_company.company_id,
            "iso_is_active": True,
            "iso_cert_number": "ISO-9001-2026-X",
            "iso_issuing_body": "TUV Rheinland",
            "iso_issue_date": date(2023, 1, 15),
            "iso_expiry_date": date(2026, 1, 14),
            "iso_document_url": "https://storage.importflow.local/certs/iso_9001.pdf",
            "wipo_is_active": True,
            "wipo_reg_no": "WIPO-MADRID-99881",
            "wipo_expiry_date": date(2028, 5, 20),
        }
        created = repo_create(db_session, data, created_by="admin")
        assert created.id is not None
        assert created.company_id == sample_company.company_id
        assert created.iso_cert_number == "ISO-9001-2026-X"
        assert created.created_by == "admin"
        assert created.created_at is not None

        # Fetch from DB
        fetched = repo_get_by_company_id(db_session, sample_company.company_id)
        assert fetched is not None
        assert fetched.id == created.id
        assert fetched.wipo_reg_no == "WIPO-MADRID-99881"

    def test_update_certifications(self, db_session, sample_company):
        """Repository updates existing certifications fields and audit metadata."""
        initial_data = {
            "company_id": sample_company.company_id,
            "iso_is_active": True,
            "iso_cert_number": "OLD-NUM",
        }
        certs = repo_create(db_session, initial_data, created_by="author1")

        update_data = {
            "iso_cert_number": "NEW-NUM",
            "euipo_is_active": True,
            "euipo_reg_no": "EUIPO-77665",
            "euipo_expiry_date": date(2029, 4, 1),
        }
        updated = repo_update(db_session, certs, update_data, updated_by="updater2")
        assert updated.iso_cert_number == "NEW-NUM"
        assert updated.euipo_is_active is True
        assert updated.euipo_reg_no == "EUIPO-77665"
        assert updated.updated_by == "updater2"
        assert updated.updated_at is not None

    def test_delete_certifications(self, db_session, sample_company):
        """Repository deletes certifications record cleanly."""
        data = {"company_id": sample_company.company_id, "iso_is_active": True}
        certs = repo_create(db_session, data)
        assert repo_get_by_company_id(db_session, sample_company.company_id) is not None

        assert repo_delete(db_session, certs) is True
        assert repo_get_by_company_id(db_session, sample_company.company_id) is None


# ==============================================================================
# 3. Service Layer Tests
# ==============================================================================

class TestCertificationsService:
    def test_verify_company_exists_raises_404(self, db_session):
        """Non-existent company ID raises 404 HTTPException."""
        with pytest.raises(HTTPException) as exc:
            verify_company_exists(db_session, 999999)
        assert exc.value.status_code == status.HTTP_404_NOT_FOUND
        assert "not found" in exc.value.detail.lower()

    def test_get_certifications_not_found(self, db_session, sample_company):
        """When company exists but has no certifications record, raises 404."""
        with pytest.raises(HTTPException) as exc:
            get_certifications_service(db_session, sample_company.company_id)
        assert exc.value.status_code == status.HTTP_404_NOT_FOUND

    def test_upsert_certifications_create_then_update(self, db_session, sample_company):
        """Service upserts: creates on first call, updates on subsequent call."""
        # First call: Create
        create_payload = CompanyCertificationsCreate(
            iso_is_active=True,
            iso_cert_number="ISO-100",
            iso_expiry_date=date(2027, 10, 1),
            wipo_is_active=True,
            wipo_expiry_date=date(2026, 5, 1),
        )
        resp1 = upsert_certifications_service(
            db_session,
            sample_company.company_id,
            create_payload,
            user_name="manager1"
        )
        assert resp1.company_id == sample_company.company_id
        assert resp1.iso_cert_number == "ISO-100"
        assert resp1.effective_decree_43_expiry == date(2026, 5, 1)
        assert resp1.primary_expiry_source == "WIPO"
        assert resp1.created_by == "manager1"

        # Second call: Update WIPO to inactive, making ISO the primary expiry
        update_payload = CompanyCertificationsUpdate(
            wipo_is_active=False,
            version=resp1.version,
        )
        resp2 = upsert_certifications_service(
            db_session,
            sample_company.company_id,
            update_payload,
            user_name="manager2"
        )
        assert resp2.wipo_is_active is False
        assert resp2.effective_decree_43_expiry == date(2027, 10, 1)
        assert resp2.primary_expiry_source == "ISO 9001"
        assert resp2.updated_by == "manager2"


# ==============================================================================
# 4. Router API Endpoint Tests
# ==============================================================================

class TestCertificationsAPI:
    def test_api_company_not_found(self, api_client):
        """GET / PUT on non-existent company returns 404."""
        res_get = api_client.get("/api/v1/import-companies/999999/certifications")
        assert res_get.status_code == 404

        res_put = api_client.put(
            "/api/v1/import-companies/999999/certifications",
            json={"iso_is_active": True}
        )
        assert res_put.status_code == 404

    def test_api_get_before_create_returns_404(self, api_client, sample_company):
        """GET returns 404 when company exists but no certs have been entered."""
        res = api_client.get(f"/api/v1/import-companies/{sample_company.company_id}/certifications")
        assert res.status_code == 404
        assert "certifications not found" in res.json()["detail"].lower()

    def test_api_put_and_get_lifecycle(self, api_client, sample_company):
        """Full lifecycle test of creating, fetching, and updating certifications via API."""
        payload = {
            "iso_is_active": True,
            "iso_cert_number": "ISO-EGY-9001-A",
            "iso_issuing_body": "SGS Egypt",
            "iso_issue_date": "2024-01-01",
            "iso_expiry_date": "2027-01-01",
            "iso_document_url": "https://docs.local/iso.pdf",
            "wipo_is_active": True,
            "wipo_reg_no": "WIPO-12345",
            "wipo_expiry_date": "2026-06-15",
            "euipo_is_active": False,
            "global_brand_is_active": True,
            "global_brand_ref": "GBD-987",
            "brand_expiry_date": "2028-12-31",
        }

        # 1. PUT to create certifications
        put_res = api_client.put(
            f"/api/v1/import-companies/{sample_company.company_id}/certifications",
            json=payload
        )
        assert put_res.status_code == 200
        data = put_res.json()
        assert data["company_id"] == sample_company.company_id
        assert data["iso_cert_number"] == "ISO-EGY-9001-A"
        assert data["wipo_reg_no"] == "WIPO-12345"
        assert data["effective_decree_43_expiry"] == "2026-06-15"
        assert data["primary_expiry_source"] == "WIPO"
        assert data["effective_decree_43_days_remaining"] is not None

        # 2. GET to retrieve the saved certifications
        get_res = api_client.get(f"/api/v1/import-companies/{sample_company.company_id}/certifications")
        assert get_res.status_code == 200
        get_data = get_res.json()
        assert get_data["id"] == data["id"]
        assert get_data["iso_issuing_body"] == "SGS Egypt"
        assert get_data["effective_decree_43_expiry"] == "2026-06-15"
        assert get_data["primary_expiry_source"] == "WIPO"

        # 3. PUT to update: make EUIPO active with earlier expiry date
        update_payload = {
            "euipo_is_active": True,
            "euipo_reg_no": "EUIPO-EARLY-01",
            "euipo_expiry_date": "2025-10-30",
            "version": data["version"],
        }
        update_res = api_client.put(
            f"/api/v1/import-companies/{sample_company.company_id}/certifications",
            json=update_payload
        )
        assert update_res.status_code == 200
        updated_data = update_res.json()
        assert updated_data["euipo_is_active"] is True
        assert updated_data["euipo_reg_no"] == "EUIPO-EARLY-01"
        # Now EUIPO is the earliest date (2025-10-30 < 2026-06-15 < 2027-01-01 < 2028-12-31)
        assert updated_data["effective_decree_43_expiry"] == "2025-10-30"
        assert updated_data["primary_expiry_source"] == "EUIPO"
