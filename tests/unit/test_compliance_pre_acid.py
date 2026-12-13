"""
Unit tests for Pre-ACID Compliance Gate & Customs Tariff Regulatory Flags.
(modules/compliance and modules/customs_tariff)

Covers the 4 canonical scenarios and edge cases:
1. Commercial goods subject to Decree 43/2016 and unregistered supplier -> BLOCKED.
2. Registered supplier but country of origin / manufacturer not approved -> BLOCKED (Origin Mismatch).
3. Registered supplier fully compliant with approved origins and HS codes -> COMPLIANT.
4. Supplier listed on GOEIC White List (Decree 770/2005) -> Visual inspection benefit (WHITE_LIST_ACTIVE).
5. Registered supplier in GRACE_PERIOD -> WARNING with can_issue_acid = True.
6. Non-commercial import (PERSONAL / FACTORY_USE) -> Exempt from Decree 43 restrictions.
7. Registered supplier but HS code mismatch -> BLOCKED (HS_MISMATCH).
8. End-to-end API endpoint verification via FastAPI TestClient (POST /api/v1/compliance/pre-acid-check).
"""
import json
from datetime import date, timedelta
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database.database import Base, get_db
from modules.auth.router import get_current_user
from modules.compliance.router import compliance_router
from modules.compliance.schemas import (
    PreAcidCheckRequest,
    PreAcidCheckResponse,
)
from modules.compliance.service import pre_acid_compliance_check
from modules.customs_tariff.model import CustomsTariff
from modules.goeic.model import CompanyGoeicRegistration
from modules.import_companies.model import ImportCompany
from modules.users.model import User


# =========================================================================
# Fixtures
# =========================================================================

@pytest.fixture
def db_session():
    """Provides a fresh in-memory SQLite database session for each test."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture
def sample_company(db_session):
    """Creates a sample foreign supplier / import company."""
    company = ImportCompany(
        importer_name="Global Electrical Manufacturing Ltd",
        address="100 Tech Park, Shenzhen",
        country="China",
        importer_id="IMP-FOREIGN-9901",
        importer_id_expiry=date.today() + timedelta(days=365),
        vat_id="VAT-FOREIGN-9901",
        vat_id_expiry=date.today() + timedelta(days=365),
        registration_number="REG-FOREIGN-9901",
        registration_expiry=date.today() + timedelta(days=365),
    )
    db_session.add(company)
    db_session.commit()
    db_session.refresh(company)
    return company


@pytest.fixture
def sample_tariffs(db_session):
    """Sets up CustomsTariff items with regulatory flags."""
    # 1. Household Refrigerator - Subject to Decree 43 & GOEIC inspection
    t1 = CustomsTariff(
        hs_code="8418.10.00",
        hs_description="Combined refrigerator-freezers",
        customs_category="Household Appliances",
        customs_duty_rate=40.0,
        vat_rate=14.0,
        requires_decree_43=True,
        subject_to_goeic_inspection=True,
        regulatory_authority="GOEIC",
        is_active=True,
    )

    # 2. Electric water heater - Subject to Decree 43 but not GOEIC inspection
    t2 = CustomsTariff(
        hs_code="8516.10.00",
        hs_description="Electric instantaneous or storage water heaters",
        customs_category="Appliances",
        customs_duty_rate=40.0,
        vat_rate=14.0,
        requires_decree_43=True,
        subject_to_goeic_inspection=False,
        regulatory_authority="GOEIC",
        is_active=True,
    )

    # 3. Steel Bars - Subject to GOEIC inspection only (not Decree 43)
    t3 = CustomsTariff(
        hs_code="7214.20.00",
        hs_description="Bars and rods of iron or non-alloy steel",
        customs_category="Metals",
        customs_duty_rate=10.0,
        vat_rate=14.0,
        requires_decree_43=False,
        subject_to_goeic_inspection=True,
        regulatory_authority="GOEIC",
        is_active=True,
    )

    # 4. Raw Books / Printed Matter - Completely unrestricted
    t4 = CustomsTariff(
        hs_code="4901.99.00",
        hs_description="Printed books, brochures and similar printed matter",
        customs_category="Books",
        customs_duty_rate=0.0,
        vat_rate=0.0,
        requires_decree_43=False,
        subject_to_goeic_inspection=False,
        is_active=True,
    )

    db_session.add_all([t1, t2, t3, t4])
    db_session.commit()
    return {"refrigerator": t1, "heater": t2, "steel": t3, "books": t4}


@pytest.fixture
def test_client(db_session):
    """Provides a TestClient with overridden get_db and get_current_user dependencies."""
    app = FastAPI()
    app.include_router(compliance_router)

    mock_user = User(
        username="compliance_officer",
        email="officer@importflow.eg",
        full_name="Compliance Officer",
        role="LOGISTICS_OFFICER",
        is_active=True,
        hashed_password="hashed_test_password",
    )

    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_current_user] = lambda: mock_user

    return TestClient(app)


# =========================================================================
# Scenario 1: Commercial goods subject to Decree 43 & Unregistered supplier
# =========================================================================

def test_scenario_1_decree_43_unregistered_supplier_blocked(db_session, sample_company, sample_tariffs):
    """Scenario 1: Commercial shipment of Decree 43 item without company registration -> BLOCKED."""
    request = PreAcidCheckRequest(
        company_id=sample_company.company_id,
        hs_codes=["8418.10.00"],
        country_of_origin="China",
        manufacturer_name="Global Electrical Manufacturing Ltd",
        import_purpose="COMMERCIAL",
    )

    response = pre_acid_compliance_check(db_session, request)

    assert response.can_issue_acid is False
    assert response.overall_status == "BLOCKED"
    assert response.decree_43_covered is False
    assert response.white_list_benefited is False

    error_alerts = [a for a in response.alerts if a.level == "ERROR"]
    assert len(error_alerts) == 1
    assert error_alerts[0].code == "DECREE_43_NOT_REGISTERED"
    assert error_alerts[0].hs_code == "8418.10.00"
    assert "خاضع للقرار 43" in error_alerts[0].message_ar


# =========================================================================
# Scenario 2: Registered supplier but Origin / Manufacturer Mismatch
# =========================================================================

def test_scenario_2_origin_mismatch_blocked(db_session, sample_company, sample_tariffs):
    """Scenario 2: Registered supplier but origin country is not among approved origins -> BLOCKED."""
    # Register company for Decree 43 approved only in Germany
    reg_43 = CompanyGoeicRegistration(
        company_id=sample_company.company_id,
        registration_type="DECREE_43",
        status="ACTIVE",
        decree_number="DEC-2024-4310",
        approved_factories_and_origins=json.dumps([
            {"factory": "German HighTech Werk", "country": "Germany"}
        ]),
        approved_hs_codes=json.dumps(["8418.10"]),
        is_active=True,
    )
    db_session.add(reg_43)
    db_session.commit()

    # Importer attempts to import from Vietnam instead
    request = PreAcidCheckRequest(
        company_id=sample_company.company_id,
        hs_codes=["8418.10.00"],
        country_of_origin="Vietnam",
        manufacturer_name="Vietnam Assembly Plant",
        import_purpose="COMMERCIAL",
    )

    response = pre_acid_compliance_check(db_session, request)

    assert response.can_issue_acid is False
    assert response.overall_status == "BLOCKED"
    assert response.decree_43_covered is False

    error_alerts = [a for a in response.alerts if a.level == "ERROR"]
    assert any(a.code == "ORIGIN_MISMATCH" for a in error_alerts)
    mismatch_alert = next(a for a in error_alerts if a.code == "ORIGIN_MISMATCH")
    assert mismatch_alert.hs_code == "8418.10.00"
    assert "Vietnam" in mismatch_alert.message


# =========================================================================
# Scenario 3: Registered supplier fully compliant
# =========================================================================

def test_scenario_3_fully_compliant(db_session, sample_company, sample_tariffs):
    """Scenario 3: Registered supplier, origin and HS code match -> COMPLIANT."""
    reg_43 = CompanyGoeicRegistration(
        company_id=sample_company.company_id,
        registration_type="DECREE_43",
        status="ACTIVE",
        decree_number="DEC-2024-8843",
        list_number="LIST-12",
        approved_factories_and_origins=json.dumps([
            {"factory": "Global Electrical Manufacturing Ltd", "country": "China"}
        ]),
        approved_hs_codes=json.dumps(["8418", "8516"]),
        is_active=True,
    )
    db_session.add(reg_43)
    db_session.commit()

    request = PreAcidCheckRequest(
        company_id=sample_company.company_id,
        hs_codes=["8418.10.00", "8516.10.00"],
        country_of_origin="CN",
        manufacturer_name="Global Electrical Manufacturing Ltd",
        import_purpose="COMMERCIAL",
    )

    response = pre_acid_compliance_check(db_session, request)

    assert response.can_issue_acid is True
    assert response.overall_status == "COMPLIANT"
    assert response.decree_43_covered is True

    success_alerts = [a for a in response.alerts if a.level == "SUCCESS"]
    assert len(success_alerts) == 2
    assert all(a.code == "DECREE_43_COMPLIANT" for a in success_alerts)


# =========================================================================
# Scenario 4: Listed on White List (Decree 770/2005)
# =========================================================================

def test_scenario_4_white_list_benefited(db_session, sample_company, sample_tariffs):
    """Scenario 4: Company listed on White List -> Visual inspection without routine lab testing."""
    # Active White List registration
    white_list = CompanyGoeicRegistration(
        company_id=sample_company.company_id,
        registration_type="WHITE_LIST_770",
        status="ACTIVE",
        decree_number="WL-770-2025",
        is_active=True,
    )
    db_session.add(white_list)
    db_session.commit()

    # Import steel bars (subject_to_goeic_inspection = True, requires_decree_43 = False)
    request = PreAcidCheckRequest(
        company_id=sample_company.company_id,
        hs_codes=["7214.20.00"],
        country_of_origin="Turkey",
        import_purpose="COMMERCIAL",
    )

    response = pre_acid_compliance_check(db_session, request)

    assert response.can_issue_acid is True
    assert response.overall_status == "COMPLIANT"
    assert response.white_list_benefited is True

    info_alerts = [a for a in response.alerts if a.level == "INFO"]
    assert any(a.code == "WHITE_LIST_ACTIVE" for a in info_alerts)
    wl_alert = next(a for a in info_alerts if a.code == "WHITE_LIST_ACTIVE")
    assert "القائمة البيضاء" in wl_alert.message_ar
    assert "visual inspection" in wl_alert.message


# =========================================================================
# Scenario 5: Legal Grace Period (GRACE_PERIOD)
# =========================================================================

def test_scenario_5_decree_43_grace_period_warning(db_session, sample_company, sample_tariffs):
    """Grace period permits ACID declaration (can_issue_acid = True) but triggers WARNING."""
    reg_43 = CompanyGoeicRegistration(
        company_id=sample_company.company_id,
        registration_type="DECREE_43",
        status="GRACE_PERIOD",
        decree_number="DEC-2023-1122",
        approved_factories_and_origins=json.dumps([{"country": "China"}]),
        approved_hs_codes=json.dumps(["8418"]),
        is_active=True,
    )
    db_session.add(reg_43)
    db_session.commit()

    request = PreAcidCheckRequest(
        company_id=sample_company.company_id,
        hs_codes=["8418.10.00"],
        country_of_origin="China",
        import_purpose="COMMERCIAL",
    )

    response = pre_acid_compliance_check(db_session, request)

    assert response.can_issue_acid is True
    assert response.overall_status == "WARNING"
    assert response.decree_43_covered is True

    warning_alerts = [a for a in response.alerts if a.level == "WARNING"]
    assert any(a.code == "GRACE_PERIOD" for a in warning_alerts)
    assert "مهلة السماح" in warning_alerts[0].message_ar


# =========================================================================
# Scenario 6: Non-commercial Exemption (PERSONAL & FACTORY_USE)
# =========================================================================

@pytest.mark.parametrize("purpose", ["PERSONAL", "FACTORY_USE"])
def test_scenario_6_non_commercial_exemption(db_session, sample_company, sample_tariffs, purpose):
    """Personal or Factory-use imports are exempt from Decree 43 blocking."""
    request = PreAcidCheckRequest(
        company_id=sample_company.company_id,
        hs_codes=["8418.10.00"],
        country_of_origin="China",
        import_purpose=purpose,
    )

    response = pre_acid_compliance_check(db_session, request)

    assert response.can_issue_acid is True
    assert response.overall_status == "COMPLIANT"
    assert response.decree_43_covered is True

    info_alerts = [a for a in response.alerts if a.level == "INFO"]
    assert any(a.code == "DECREE_43_EXEMPT" for a in info_alerts)


# =========================================================================
# Scenario 7: HS Code Mismatch
# =========================================================================

def test_scenario_7_hs_mismatch_blocked(db_session, sample_company, sample_tariffs):
    """Supplier registered for furniture (9403), but declaration contains refrigerators (8418) -> BLOCKED."""
    reg_43 = CompanyGoeicRegistration(
        company_id=sample_company.company_id,
        registration_type="DECREE_43",
        status="ACTIVE",
        approved_factories_and_origins=json.dumps([{"country": "China"}]),
        approved_hs_codes=json.dumps(["9403"]),
        is_active=True,
    )
    db_session.add(reg_43)
    db_session.commit()

    request = PreAcidCheckRequest(
        company_id=sample_company.company_id,
        hs_codes=["8418.10.00"],
        country_of_origin="China",
        import_purpose="COMMERCIAL",
    )

    response = pre_acid_compliance_check(db_session, request)

    assert response.can_issue_acid is False
    assert response.overall_status == "BLOCKED"
    assert response.decree_43_covered is False

    error_alerts = [a for a in response.alerts if a.level == "ERROR"]
    assert any(a.code == "HS_MISMATCH" for a in error_alerts)


# =========================================================================
# Scenario 8: Full API Endpoint Integration Test via TestClient
# =========================================================================

def test_scenario_8_api_endpoint(test_client, sample_company, sample_tariffs):
    """POST /api/v1/compliance/pre-acid-check returns structured response."""
    payload = {
        "company_id": sample_company.company_id,
        "hs_codes": ["4901.99.00"],  # Unrestricted books
        "country_of_origin": "UK",
        "import_purpose": "COMMERCIAL",
    }

    res = test_client.post("/api/v1/compliance/pre-acid-check", json=payload)
    assert res.status_code == 200

    data = res.json()
    assert data["can_issue_acid"] is True
    assert data["overall_status"] == "COMPLIANT"
    assert data["white_list_benefited"] is False
    assert isinstance(data["alerts"], list)


def test_whitelist_scope_and_iso_expiry_pre_acid(db_session, sample_company, sample_tariffs):
    """White List scope checks registered industries/factories and denies exemption on expired ISO."""
    today = date(2026, 6, 1)
    sample_company.registered_decree_43 = True
    sample_company.decree_43_expiry = today + timedelta(days=180)
    sample_company.white_list_registered = True
    sample_company.white_list_expiry = today + timedelta(days=180)
    sample_company.has_iso = True
    sample_company.iso_expiry = today + timedelta(days=180)
    sample_company.white_list_registered_industries = json.dumps([
        {
            "factory": "Global Electrical Manufacturing Ltd",
            "country": "China",
            "industry": "Metals",
            "hs_codes": ["7214"],
        }
    ])
    db_session.commit()

    # 1. Item inside scope -> WHITE_LIST_ACTIVE
    res_in = pre_acid_compliance_check(
        db_session,
        PreAcidCheckRequest(
            company_id=sample_company.company_id,
            hs_codes=["7214.20.00"],
            country_of_origin="China",
            manufacturer_name="Global Electrical Manufacturing Ltd",
            import_purpose="COMMERCIAL",
        ),
        reference_date=today,
    )
    assert res_in.white_list_benefited is True
    assert any(a.code == "WHITE_LIST_ACTIVE" for a in res_in.alerts)

    # 2. Factory outside scope -> WHITE_LIST_OUT_OF_SCOPE
    res_out = pre_acid_compliance_check(
        db_session,
        PreAcidCheckRequest(
            company_id=sample_company.company_id,
            hs_codes=["7214.20.00"],
            country_of_origin="China",
            manufacturer_name="Other Unregistered Mill",
            import_purpose="COMMERCIAL",
        ),
        reference_date=today,
    )
    assert res_out.white_list_benefited is False
    assert res_out.overall_status == "WARNING"
    assert any(a.code == "WHITE_LIST_OUT_OF_SCOPE" for a in res_out.alerts)

    # 3. Expired ISO -> ISO_EXPIRED
    sample_company.iso_expiry = today - timedelta(days=2)
    db_session.commit()
    res_iso = pre_acid_compliance_check(
        db_session,
        PreAcidCheckRequest(
            company_id=sample_company.company_id,
            hs_codes=["7214.20.00"],
            country_of_origin="China",
            manufacturer_name="Global Electrical Manufacturing Ltd",
            import_purpose="COMMERCIAL",
        ),
        reference_date=today,
    )
    assert res_iso.white_list_benefited is False
    assert res_iso.overall_status == "WARNING"
    assert any(a.code == "ISO_EXPIRED" for a in res_iso.alerts)


def test_pre_acid_arabic_factory_normalization_decree43_and_whitelist(db_session, sample_company, sample_tariffs):
    """Arabic variants match in both Decree 43 origin/factory check and White List scope; misleading ones do not."""
    today = date(2026, 6, 1)
    sample_company.registered_decree_43 = True
    sample_company.decree_43_expiry = today + timedelta(days=180)
    sample_company.white_list_registered = True
    sample_company.white_list_expiry = today + timedelta(days=180)
    sample_company.has_iso = True
    sample_company.iso_expiry = today + timedelta(days=180)
    sample_company.white_list_registered_industries = json.dumps([
        {
            "factory": "مصنع الأمل الذهبي ١",
            "country": "China",
            "industry": "صناعة الأجهزة الكهربائية",
            "hs_codes": ["8418"],
        }
    ], ensure_ascii=False)
    db_session.add(
        CompanyGoeicRegistration(
            company_id=sample_company.company_id,
            registration_type="DECREE_43",
            status="ACTIVE",
            approved_factories_and_origins=json.dumps([
                {"factory": "مصنع الأمل الذهبي ١", "country": "China"}
            ], ensure_ascii=False),
            approved_hs_codes=json.dumps(["8418"]),
            is_active=True,
        )
    )
    db_session.commit()

    # 1. Variant Arabic factory spelling -> COMPLIANT + WHITE_LIST_ACTIVE
    ok_res = pre_acid_compliance_check(
        db_session,
        PreAcidCheckRequest(
            company_id=sample_company.company_id,
            hs_codes=["8418.10.00"],
            country_of_origin="China",
            manufacturer_name="مَصْنَعُ\u00A0الاملِ\u200Bالذهبـي 1",
            import_purpose="COMMERCIAL",
        ),
        reference_date=today,
    )
    assert ok_res.can_issue_acid is True
    assert ok_res.overall_status == "COMPLIANT"
    assert ok_res.decree_43_covered is True
    assert ok_res.white_list_benefited is True
    assert any(a.code == "WHITE_LIST_ACTIVE" for a in ok_res.alerts)

    # 2. Misleadingly similar Arabic factory -> BLOCKED (ORIGIN_MISMATCH) + WHITE_LIST_OUT_OF_SCOPE
    bad_res = pre_acid_compliance_check(
        db_session,
        PreAcidCheckRequest(
            company_id=sample_company.company_id,
            hs_codes=["8418.10.00"],
            country_of_origin="China",
            manufacturer_name="مصنع الأمل الذهبي ٢",
            import_purpose="COMMERCIAL",
        ),
        reference_date=today,
    )
    assert bad_res.can_issue_acid is False
    assert bad_res.overall_status == "BLOCKED"
    assert bad_res.decree_43_covered is False
    assert bad_res.white_list_benefited is False
    assert any(a.code == "ORIGIN_MISMATCH" for a in bad_res.alerts)
    assert any(a.code == "WHITE_LIST_OUT_OF_SCOPE" for a in bad_res.alerts)
