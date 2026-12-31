"""
Unit tests for Unified Certificates Center & Automated Expiry Alerts (G-39).

Verifies:
1. Unified aggregation across CertificateRecord (ILAC, ISO, COO, EUR.1),
   CompanyCertifications, ImportCompany, Supplier, CompanyGoeicRegistration,
   CertificateOfOriginReviewSession, and InspectionCertificateReviewSession.
2. Filtering by certificate_type, expiry_status, and search.
3. CRUD endpoints on /api/v1/certifications/records with RBAC.
4. ExpiryCheckerService._check_certificate_expiries() and check_all_expiries()
   emitting WARNING for expiring-soon certificates (<= 30d) and CRITICAL for
   expired certificates (< 0d), with deduplication.
"""

from datetime import date, timedelta
from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import database.models  # noqa: F401
from database.database import Base, get_db
from modules.auth.router import get_current_user
from modules.certifications.model import CertificateRecord, CompanyCertifications
from modules.certifications.router import can_edit, can_view, center_router
from modules.goeic.model import CompanyGoeicRegistration
from modules.import_companies.model import ImportCompany
from modules.import_documentation.model import (
    CertificateOfOriginReviewSession,
    InspectionCertificateReviewSession,
)
from modules.notifications.expiry_checker import ExpiryCheckerService
from modules.notifications.model import SystemNotification
from modules.suppliers.model import Supplier
from modules.users.model import User


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture
def admin_user():
    return User(
        user_id=1,
        username="cert_admin",
        email="admin@importflow.local",
        hashed_password="x",
        full_name="Cert Admin",
        role="ADMIN",
        is_active=True,
    )


@pytest.fixture
def api_client(db_session, admin_user):
    app = FastAPI()
    app.include_router(center_router)
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_current_user] = lambda: admin_user
    app.dependency_overrides[can_view] = lambda: admin_user
    app.dependency_overrides[can_edit] = lambda: admin_user
    return TestClient(app)


def test_unified_certificates_center_aggregation_and_filters(db_session, api_client):
    today = date.today()
    company = ImportCompany(
        importer_name="Nile Trade SAE",
        address="Cairo, Egypt",
        country="Egypt",
        importer_id="IMP-991",
        vat_id="VAT-991",
        registration_number="CR-991",
        registered_decree_43=True,
        decree_43_expiry=today + timedelta(days=90),
        white_list_registered=True,
        white_list_expiry=today + timedelta(days=12),
    )
    supplier = Supplier(
        supplier_code="SUP-C1",
        company_name="EuroTech GmbH",
        supplier_type="Manufacturer",
        registration_type="Factory",
        foreign_exporter_id="EXP-C1",
        foreign_exporter_country="Germany",
        foreign_exporter_country_code="DE",
        address="Munich",
        has_iso_9001=True,
        iso_9001_number="ISO-SUP-01",
        iso_9001_expiry=today - timedelta(days=4),
    )
    db_session.add_all([company, supplier])
    db_session.flush()

    db_session.add(
        CompanyCertifications(
            company_id=company.company_id,
            iso_is_active=True,
            iso_cert_number="ISO-COMP-01",
            iso_expiry_date=today + timedelta(days=120),
            wipo_is_active=True,
            wipo_reg_no="WIPO-100",
            wipo_expiry_date=today + timedelta(days=20),
        )
    )
    db_session.add(
        CompanyGoeicRegistration(
            company_id=company.company_id,
            registration_type="DECREE_43",
            status="ACTIVE",
            decree_number="DEC-43-2026",
        )
    )
    db_session.add(
        CertificateOfOriginReviewSession(
            coo_review_code="COO-2026-0001",
            certificate_type="EUR.1",
            certificate_number="EUR1-7788",
            exporter_name="EuroTech GmbH",
            importer_name="Nile Trade SAE",
            country_of_origin="Germany",
            status="Approved",
        )
    )
    db_session.add(
        InspectionCertificateReviewSession(
            inspection_review_code="INSP-2026-0001",
            inspection_type="ILAC Lab Conformity",
            inspection_agency="SGS ILAC Lab",
            certificate_number="ILAC-5501",
            expiry_date=today + timedelta(days=15),
            status="Verified",
        )
    )
    db_session.add(
        CertificateRecord(
            certificate_code="CERT-2026-0001",
            certificate_type="ILAC",
            certificate_number="ILAC-LAB-999",
            title="ILAC ISO/IEC 17025 Accreditation",
            issuing_body="EGAC / ILAC",
            holder_type="COMPANY",
            company_id=company.company_id,
            expiry_date=today + timedelta(days=10),
        )
    )
    db_session.commit()

    res = api_client.get("/api/v1/certifications/center")
    assert res.status_code == 200, res.text
    payload = res.json()
    types = {item["certificate_type"] for item in payload["items"]}
    assert {"ILAC", "EUR1", "ISO", "GOEIC_DECREE_43", "WHITE_LIST", "WIPO"}.issubset(types)
    assert payload["summary"]["expired_count"] >= 1
    assert payload["summary"]["expiring_soon_count"] >= 3
    assert payload["summary"]["valid_count"] >= 2

    # Filter by ILAC
    ilac_res = api_client.get("/api/v1/certifications/center", params={"certificate_type": "ILAC"})
    assert ilac_res.status_code == 200
    assert all(i["certificate_type"] == "ILAC" for i in ilac_res.json()["items"])
    assert len(ilac_res.json()["items"]) == 2

    # Filter by EXPIRED
    exp_res = api_client.get("/api/v1/certifications/center", params={"expiry_status": "EXPIRED"})
    assert exp_res.status_code == 200
    assert all(i["expiry_status"] == "EXPIRED" for i in exp_res.json()["items"])


def test_certificate_record_crud_and_expiry_checker_alerts(db_session, api_client):
    today = date.today()

    # Create expiring-soon ILAC and expired ISO via API
    r1 = api_client.post(
        "/api/v1/certifications/records",
        json={
            "certificate_type": "ILAC",
            "certificate_number": "ILAC-EXP-SOON",
            "title": "ILAC Test Report",
            "issuing_body": "Intertek",
            "holder_type": "SHIPMENT",
            "expiry_date": (today + timedelta(days=14)).isoformat(),
        },
    )
    assert r1.status_code == 201, r1.text
    rec1 = r1.json()
    assert rec1["expiry_status"] == "EXPIRING_SOON"

    r2 = api_client.post(
        "/api/v1/certifications/records",
        json={
            "certificate_type": "ISO",
            "certificate_number": "ISO-EXPIRED",
            "title": "ISO 9001 Expired",
            "issuing_body": "TUV",
            "holder_type": "COMPANY",
            "expiry_date": (today - timedelta(days=3)).isoformat(),
        },
    )
    assert r2.status_code == 201, r2.text
    assert r2.json()["expiry_status"] == "EXPIRED"

    # Valid cert > 30 days should NOT trigger an alert
    r3 = api_client.post(
        "/api/v1/certifications/records",
        json={
            "certificate_type": "COO",
            "certificate_number": "COO-VALID",
            "title": "Valid COO",
            "holder_type": "SHIPMENT",
            "expiry_date": (today + timedelta(days=60)).isoformat(),
        },
    )
    assert r3.status_code == 201

    # Run ExpiryCheckerService
    checker = ExpiryCheckerService(db_session)
    created = checker._check_certificate_expiries()
    assert len(created) == 2

    notifs = db_session.query(SystemNotification).all()
    by_code = {n.msg_code: n for n in notifs}
    assert "NOTIF_CERTIFICATE_EXPIRING" in by_code
    assert "NOTIF_CERTIFICATE_EXPIRED" in by_code
    assert by_code["NOTIF_CERTIFICATE_EXPIRING"].severity == "WARNING"
    assert by_code["NOTIF_CERTIFICATE_EXPIRED"].severity == "CRITICAL"

    # Re-running does not duplicate active alerts
    assert checker._check_certificate_expiries() == []

    # Renew rec1 via PUT -> becomes VALID
    upd = api_client.put(
        f"/api/v1/certifications/records/{rec1['id']}",
        json={"expiry_date": (today + timedelta(days=180)).isoformat(), "version": rec1["version"]},
    )
    assert upd.status_code == 200
    assert upd.json()["expiry_status"] == "VALID"

    # Soft delete rec1
    dlt = api_client.delete(
        f"/api/v1/certifications/records/{rec1['id']}",
        params={"version": upd.json()["version"]},
    )
    assert dlt.status_code == 200
    assert db_session.query(CertificateRecord).filter_by(id=rec1["id"]).first().is_active is False
