"""
Unit tests for Certificate Expiry Tracking and Renewal Calculations
Tests both ImportCompany and Supplier models, schemas, and services:
1. ISO Certified (iso_expiry, iso_days_to_renew)
2. Registered under Decree 43 / GOEIC (decree_43_expiry, decree_43_days_to_renew)
3. White List Registered Exporter (white_list_expiry, white_list_days_to_renew)
4. WIPO Madrid Monitor Certificate (wipo_expiry, wipo_days_to_renew)
5. EUIPO Certificate (euipo_expiry, euipo_days_to_renew)
6. Global Brand Database (global_brand_expiry, global_brand_days_to_renew)
7. ISO 9001 Certificate (iso_9001_expiry, iso_9001_days_to_renew)
8. Nafeza Token (nafeza_token_expiry, nafeza_token_days_to_renew)
"""
from datetime import date, timedelta
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from database.database import Base
from modules.import_companies.model import ImportCompany
from modules.import_companies.schemas import ImportCompanyCreate, ImportCompanyResponse
from modules.import_companies.service import (
    create_import_company,
    get_all_companies,
    add_days_to_renew as add_company_days_to_renew,
)
from modules.suppliers.model import Supplier
from modules.suppliers.schemas import SupplierCreate, SupplierResponse
from modules.suppliers.service import (
    create_supplier_service,
    get_all_suppliers_service,
    add_days_to_renew as add_supplier_days_to_renew,
)


@pytest.fixture(scope="module")
def cert_db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    session.close()


def test_import_company_certificate_days_to_renew_calculation(cert_db):
    today = date.today()
    valid_date = today + timedelta(days=60)      # > 30 days -> active/valid
    warning_date = today + timedelta(days=15)    # 0..30 days -> warning/expiring soon
    expired_date = today - timedelta(days=5)     # < 0 days -> expired

    company = ImportCompany(
        importer_name="Al-Ahram Trade & Import",
        address="123 Nile Corniche, Cairo",
        country="Egypt",
        importer_id="IMP-CERT-001",
        importer_id_expiry=valid_date,
        vat_id="VAT-CERT-001",
        vat_id_expiry=valid_date,
        registration_number="CR-CERT-001",
        registration_expiry=valid_date,
        nafeza_token="SEC-TOKEN-XYZ-123456",
        nafeza_token_expiry=warning_date,
        has_wipo=True,
        wipo_number="WIPO-111",
        wipo_expiry=valid_date,
        has_euipo=True,
        euipo_number="EUIPO-222",
        euipo_expiry=expired_date,
        has_global_brand=True,
        global_brand_number="GB-333",
        global_brand_expiry=warning_date,
        has_iso_9001=True,
        iso_9001_number="ISO-9001-444",
        iso_9001_expiry=valid_date,
        has_iso=True,
        iso_expiry=valid_date,
        registered_decree_43=True,
        decree_43_expiry=warning_date,
        white_list_registered=True,
        white_list_expiry=expired_date,
    )
    cert_db.add(company)
    cert_db.commit()
    cert_db.refresh(company)

    # Compute days to renew
    add_company_days_to_renew(company)

    assert company.nafeza_token_days_to_renew == 15
    assert company.wipo_days_to_renew == 60
    assert company.euipo_days_to_renew == -5
    assert company.global_brand_days_to_renew == 15
    assert company.iso_9001_days_to_renew == 60
    assert company.iso_days_to_renew == 60
    assert company.decree_43_days_to_renew == 15
    assert company.white_list_days_to_renew == -5

    # Test Pydantic response serialization & token masking
    resp = ImportCompanyResponse.model_validate(company)
    assert resp.nafeza_token_days_to_renew == 15
    assert resp.wipo_days_to_renew == 60
    assert resp.euipo_days_to_renew == -5
    assert resp.iso_days_to_renew == 60
    assert resp.decree_43_days_to_renew == 15
    assert resp.white_list_days_to_renew == -5
    assert resp.has_nafeza_token is True
    assert resp.nafeza_token is None  # plaintext token never exposed
    assert resp.masked_nafeza_token is not None


def test_supplier_certificate_days_to_renew_calculation(cert_db):
    today = date.today()
    valid_date = today + timedelta(days=90)      # > 30 days -> active/valid
    warning_date = today + timedelta(days=10)    # 0..30 days -> warning/expiring soon
    expired_date = today - timedelta(days=20)    # < 0 days -> expired

    supplier = Supplier(
        supplier_code="SUP-CERT-001",
        company_name="Global Steel GmbH",
        supplier_type="Manufacturer",
        registration_type="Factory Registration",
        foreign_exporter_id="EXP-SUP-CERT-001",
        foreign_exporter_country="Germany",
        foreign_exporter_country_code="DE",
        address="Industriestrasse 10, Berlin",
        has_wipo=True,
        wipo_number="WIPO-SUP-555",
        wipo_expiry=valid_date,
        has_euipo=True,
        euipo_number="EUIPO-SUP-666",
        euipo_expiry=warning_date,
        has_global_brand=True,
        global_brand_number="GB-SUP-777",
        global_brand_expiry=expired_date,
        has_iso_9001=True,
        iso_9001_number="ISO-SUP-888",
        iso_9001_expiry=valid_date,
        has_iso=True,
        iso_expiry=valid_date,
        registered_decree_43=True,
        decree_43_expiry=warning_date,
        white_list_registered=True,
        white_list_expiry=expired_date,
        nafeza_token_expiry=warning_date,
    )
    cert_db.add(supplier)
    cert_db.commit()
    cert_db.refresh(supplier)

    # Compute days to renew
    add_supplier_days_to_renew(supplier)

    assert supplier.wipo_days_to_renew == 90
    assert supplier.euipo_days_to_renew == 10
    assert supplier.global_brand_days_to_renew == -20
    assert supplier.iso_9001_days_to_renew == 90
    assert supplier.iso_days_to_renew == 90
    assert supplier.decree_43_days_to_renew == 10
    assert supplier.white_list_days_to_renew == -20
    assert supplier.nafeza_token_days_to_renew == 10

    # Test Pydantic response serialization
    resp = SupplierResponse.model_validate(supplier)
    assert resp.wipo_days_to_renew == 90
    assert resp.euipo_days_to_renew == 10
    assert resp.global_brand_days_to_renew == -20
    assert resp.iso_9001_days_to_renew == 90
    assert resp.iso_days_to_renew == 90
    assert resp.decree_43_days_to_renew == 10
    assert resp.white_list_days_to_renew == -20
    assert resp.nafeza_token_days_to_renew == 10
