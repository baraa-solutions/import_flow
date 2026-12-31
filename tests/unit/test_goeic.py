"""
Unit tests for GOEIC Registrations & Tracker Module (modules/goeic)
Covers:
1. Registration models, steps, and default steps generation for DECREE_43 & WHITE_LIST_770.
2. Dynamic validity calculation engine:
   - Decree 43 (30-day grace period threshold, nearest cert bottleneck).
   - White List 770 (60-day grace period threshold on ISO cert).
3. Decree PDF upload workflow & auto-switch to ACTIVE + auto-completion of final step.
4. Tracker step updates and progress tracking.
5. RESTful router endpoints and permissions.
6. Validation and error handling (400, 404, 409).
"""
from datetime import date, timedelta
import pytest
from fastapi import FastAPI, status
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database.database import Base, get_db
from modules.import_companies.model import ImportCompany
from modules.users.model import User
from modules.auth.permissions import require_permission
from modules.auth.router import get_current_user

from modules.goeic.model import CompanyGoeicRegistration
from modules.goeic.schemas import (
    CompanyGoeicRegistrationCreate,
    CompanyRegistrationStepUpdate,
    GoeicRegistrationStatus,
    GoeicRegistrationType,
)
from modules.goeic.service import (
    compute_registration_status,
    create_registration_service,
    generate_default_steps,
    get_registration_steps_service,
    on_decree_pdf_uploaded,
    update_registration_step_service,
)
from modules.goeic.router import goeic_router


# ==================================================
# Fixtures
# ==================================================

@pytest.fixture
def db_session():
    """Provides a fresh in-memory SQLite database session for each test."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        echo=False,
    )
    Base.metadata.create_all(engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = TestingSessionLocal()

    # Seed test company
    company = ImportCompany(
        company_id=1,
        importer_name="Al-Nour Import & Export",
        address="10 Industrial Zone, 6th of October",
        country="Egypt",
        importer_id="IMP-GOEIC-001",
        importer_id_expiry=date.today() + timedelta(days=365),
        vat_id="VAT-GOEIC-001",
        vat_id_expiry=date.today() + timedelta(days=365),
        registration_number="CR-GOEIC-001",
        registration_expiry=date.today() + timedelta(days=365),
    )
    db.add(company)
    db.commit()

    try:
        yield db
    finally:
        db.close()


@pytest.fixture
def test_client(db_session):
    """FastAPI TestClient with overridden database session and permissions."""
    app = FastAPI()
    app.include_router(goeic_router)

    mock_user = User(
        user_id=1,
        username="admin_tester",
        email="admin@importflow.com",
        is_active=True,
    )

    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_current_user] = lambda: mock_user
    app.dependency_overrides[require_permission("master_data.view")] = lambda: mock_user
    app.dependency_overrides[require_permission("master_data.edit")] = lambda: mock_user

    client = TestClient(app)
    yield client
    app.dependency_overrides.clear()


# ==================================================
# Unit Tests: Default Steps Generation
# ==================================================

def test_generate_default_steps_decree_43(db_session):
    """Decree 43 must generate exactly 5 standard sequential steps."""
    reg = CompanyGoeicRegistration(
        company_id=1,
        registration_type=GoeicRegistrationType.DECREE_43,
        status=GoeicRegistrationStatus.IN_PROGRESS,
    )
    db_session.add(reg)
    db_session.commit()
    db_session.refresh(reg)

    steps = generate_default_steps(db_session, reg.id, GoeicRegistrationType.DECREE_43)
    assert len(steps) == 5

    titles = [s.step_title for s in steps]
    assert "ترخيص صناعي" in titles[0]
    assert "شهادة جودة IAF/ILAC وعلامة" in titles[1]
    assert "تصديق سفارة" in titles[2]
    assert "ترجمة وتقديم" in titles[3]
    assert "صدور القرار ورفع الـ PDF" in titles[4]

    assert all(not s.is_completed for s in steps)
    assert [s.step_order for s in steps] == [1, 2, 3, 4, 5]


def test_generate_default_steps_white_list_770(db_session):
    """White List 770 must generate exactly 4 standard sequential steps."""
    reg = CompanyGoeicRegistration(
        company_id=1,
        registration_type=GoeicRegistrationType.WHITE_LIST_770,
        status=GoeicRegistrationStatus.IN_PROGRESS,
    )
    db_session.add(reg)
    db_session.commit()
    db_session.refresh(reg)

    steps = generate_default_steps(db_session, reg.id, GoeicRegistrationType.WHITE_LIST_770)
    assert len(steps) == 4

    titles = [s.step_title for s in steps]
    assert "تحديد المصانع" in titles[0]
    assert "شهادات ISO والمطابقة" in titles[1]
    assert "تقديم إلكتروني وأصول" in titles[2]
    assert "قرار الفحص الظاهري ورفع PDF" in titles[3]

    assert all(not s.is_completed for s in steps)
    assert [s.step_order for s in steps] == [1, 2, 3, 4]


# ==================================================
# Unit Tests: Dynamic Validity Calculation Engine
# (Updated for source-of-truth columns & owner rule 1.1:
#  - Reads ImportCompany.registered_decree_43 / decree_43_expiry & white_list_registered / white_list_expiry
#  - Decree 43: >30d VALID, 0..30d EXPIRING_SOON (ACTIVE), -1..-30d GRACE_PERIOD, <-30d SUSPENDED_EXPIRED
#  - White List 770: >30d VALID, 0..30d EXPIRING_SOON (ACTIVE), <0d SUSPENDED_EXPIRED immediately (0 grace))
# ==================================================

def test_compute_registration_status_decree_43_active(db_session):
    """Decree 43 with decree_43_expiry > EXPIRY_WARNING_DAYS (30) is ACTIVE / VALID."""
    today = date.today()
    company = db_session.query(ImportCompany).filter(ImportCompany.company_id == 1).first()
    company.registered_decree_43 = True
    company.decree_43_expiry = today + timedelta(days=60)
    db_session.commit()

    result = compute_registration_status(db_session, 1, GoeicRegistrationType.DECREE_43, reference_date=today)
    assert result["computed_status"] == GoeicRegistrationStatus.ACTIVE
    assert result["validity_status"] == "VALID"
    assert result["alert_code"] is None
    assert result["effective_expiry"] == today + timedelta(days=60)
    assert result["days_remaining"] == 60
    assert "Decree 43" in result["blocking_cert"]


def test_compute_registration_status_decree_43_grace_period(db_session):
    """Decree 43 enters GRACE_PERIOD for 30 days AFTER expiry (-1..-30d); +15d is EXPIRING_SOON (ACTIVE)."""
    today = date.today()
    company = db_session.query(ImportCompany).filter(ImportCompany.company_id == 1).first()
    company.registered_decree_43 = True
    company.decree_43_expiry = today + timedelta(days=15)
    db_session.commit()

    soon = compute_registration_status(db_session, 1, GoeicRegistrationType.DECREE_43, reference_date=today)
    assert soon["computed_status"] == GoeicRegistrationStatus.ACTIVE
    assert soon["validity_status"] == "EXPIRING_SOON"
    assert soon["alert_code"] == "REGISTRATION_EXPIRING_SOON"
    assert soon["days_remaining"] == 15

    company.decree_43_expiry = today - timedelta(days=15)
    db_session.commit()

    result = compute_registration_status(db_session, 1, GoeicRegistrationType.DECREE_43, reference_date=today)
    assert result["computed_status"] == GoeicRegistrationStatus.GRACE_PERIOD
    assert result["validity_status"] == "GRACE"
    assert result["alert_code"] == "REGISTRATION_IN_GRACE"
    assert result["effective_expiry"] == today - timedelta(days=15)
    assert result["days_remaining"] == -15
    assert "Decree 43" in result["blocking_cert"]


def test_compute_registration_status_decree_43_suspended_expired(db_session):
    """Decree 43 expired past DECREE43_GRACE_DAYS (< -30 days) is SUSPENDED_EXPIRED."""
    today = date.today()
    company = db_session.query(ImportCompany).filter(ImportCompany.company_id == 1).first()
    company.registered_decree_43 = True
    company.decree_43_expiry = today - timedelta(days=31)
    db_session.commit()

    result = compute_registration_status(db_session, 1, GoeicRegistrationType.DECREE_43, reference_date=today)
    assert result["computed_status"] == GoeicRegistrationStatus.SUSPENDED_EXPIRED
    assert result["validity_status"] == "EXPIRED"
    assert result["alert_code"] == "REGISTRATION_EXPIRED"
    assert result["effective_expiry"] == today - timedelta(days=31)
    assert result["days_remaining"] == -31
    assert "Decree 43" in result["blocking_cert"]


def test_compute_registration_status_white_list_770_active(db_session):
    """White List 770 with white_list_expiry > 30 days is ACTIVE / VALID."""
    today = date.today()
    company = db_session.query(ImportCompany).filter(ImportCompany.company_id == 1).first()
    company.white_list_registered = True
    company.white_list_expiry = today + timedelta(days=90)
    db_session.commit()

    result = compute_registration_status(db_session, 1, GoeicRegistrationType.WHITE_LIST_770, reference_date=today)
    assert result["computed_status"] == GoeicRegistrationStatus.ACTIVE
    assert result["validity_status"] == "VALID"
    assert result["alert_code"] is None
    assert result["effective_expiry"] == today + timedelta(days=90)
    assert result["days_remaining"] == 90
    assert "White List" in result["blocking_cert"]


def test_compute_registration_status_white_list_770_no_grace_period(db_session):
    """White List 770 has 30-day EXPIRY_WARNING_DAYS (not 60-day grace) and NO post-expiry grace."""
    today = date.today()
    company = db_session.query(ImportCompany).filter(ImportCompany.company_id == 1).first()
    company.white_list_registered = True
    company.white_list_expiry = today + timedelta(days=45)
    db_session.commit()

    valid_45 = compute_registration_status(db_session, 1, GoeicRegistrationType.WHITE_LIST_770, reference_date=today)
    assert valid_45["computed_status"] == GoeicRegistrationStatus.ACTIVE
    assert valid_45["validity_status"] == "VALID"
    assert valid_45["alert_code"] is None

    company.white_list_expiry = today + timedelta(days=15)
    db_session.commit()

    soon_15 = compute_registration_status(db_session, 1, GoeicRegistrationType.WHITE_LIST_770, reference_date=today)
    assert soon_15["computed_status"] == GoeicRegistrationStatus.ACTIVE
    assert soon_15["validity_status"] == "EXPIRING_SOON"
    assert soon_15["alert_code"] == "REGISTRATION_EXPIRING_SOON"
    assert soon_15["days_remaining"] == 15

    company.white_list_expiry = today - timedelta(days=1)
    db_session.commit()

    expired_1 = compute_registration_status(db_session, 1, GoeicRegistrationType.WHITE_LIST_770, reference_date=today)
    assert expired_1["computed_status"] == GoeicRegistrationStatus.SUSPENDED_EXPIRED
    assert expired_1["validity_status"] == "EXPIRED"
    assert expired_1["alert_code"] == "REGISTRATION_EXPIRED"


def test_compute_registration_status_white_list_770_suspended_expired(db_session):
    """White List 770 with expired white_list_expiry (< 0 days) is SUSPENDED_EXPIRED immediately."""
    today = date.today()
    company = db_session.query(ImportCompany).filter(ImportCompany.company_id == 1).first()
    company.white_list_registered = True
    company.white_list_expiry = today - timedelta(days=2)
    db_session.commit()

    result = compute_registration_status(db_session, 1, GoeicRegistrationType.WHITE_LIST_770, reference_date=today)
    assert result["computed_status"] == GoeicRegistrationStatus.SUSPENDED_EXPIRED
    assert result["validity_status"] == "EXPIRED"
    assert result["alert_code"] == "REGISTRATION_EXPIRED"
    assert result["effective_expiry"] == today - timedelta(days=2)
    assert result["days_remaining"] == -2


# ==================================================
# Unit Tests: On Decree PDF Uploaded Workflow
# ==================================================

def test_on_decree_pdf_uploaded_auto_switch_and_complete_final_step(db_session):
    """
    Uploading the official decree PDF must:
    1. Update decree_pdf_url, decree_number, list_number, issue_date=today.
    2. Switch status to 'ACTIVE'.
    3. Auto-complete the final tracker step (step 5).
    """
    create_req = CompanyGoeicRegistrationCreate(
        registration_type=GoeicRegistrationType.DECREE_43,
        status=GoeicRegistrationStatus.IN_PROGRESS,
        generate_steps=True,
    )
    reg_resp = create_registration_service(db_session, 1, create_req, user_name="officer_1")
    assert reg_resp.status == GoeicRegistrationStatus.IN_PROGRESS
    assert len(reg_resp.steps) == 5
    assert not reg_resp.steps[-1].is_completed

    # Now upload the decree PDF
    pdf_url = "https://documents.sorourlogistics.com/decrees/decree_43_4321.pdf"
    updated = on_decree_pdf_uploaded(
        db=db_session,
        registration_id=reg_resp.id,
        pdf_url=pdf_url,
        decree_no="MIN-4321/2026",
        list_no="LIST-098",
        uploaded_by="officer_1",
    )

    assert updated.status == GoeicRegistrationStatus.ACTIVE
    assert updated.decree_pdf_url == pdf_url
    assert updated.decree_number == "MIN-4321/2026"
    assert updated.list_number == "LIST-098"
    assert updated.issue_date == date.today()

    # Verify final step auto-completed
    steps = get_registration_steps_service(db_session, 1, GoeicRegistrationType.DECREE_43)
    last_step = steps[-1]
    assert last_step.step_order == 5
    assert last_step.is_completed is True
    assert last_step.completed_at == date.today()
    assert last_step.completed_by == "officer_1"
    assert last_step.document_url == pdf_url


# ==================================================
# Unit Tests: Tracker Step Updates
# ==================================================

def test_update_registration_step_service(db_session):
    """Can update an individual step status, notes, and documentation."""
    create_req = CompanyGoeicRegistrationCreate(
        registration_type=GoeicRegistrationType.DECREE_43,
        generate_steps=True,
    )
    reg_resp = create_registration_service(db_session, 1, create_req)
    first_step_id = reg_resp.steps[0].id

    step_update = CompanyRegistrationStepUpdate(
        is_completed=True,
        completed_at=date.today(),
        notes="Industrial license verified with chamber of commerce.",
        document_url="https://docs.sorour.com/ind_lic.pdf",
        version=reg_resp.steps[0].version,
    )
    updated_step = update_registration_step_service(
        db_session,
        company_id=1,
        reg_type=GoeicRegistrationType.DECREE_43,
        step_id=first_step_id,
        data=step_update,
        user_name="inspector_ahmed",
    )

    assert updated_step.is_completed is True
    assert updated_step.completed_by == "inspector_ahmed"
    assert updated_step.notes == "Industrial license verified with chamber of commerce."
    assert updated_step.document_url == "https://docs.sorour.com/ind_lic.pdf"


# ==================================================
# API Router Integration Tests
# ==================================================

def test_api_create_and_get_goeic_registration(test_client):
    """Test POST and GET endpoints for company GOEIC registration."""
    payload = {
        "registration_type": "DECREE_43",
        "status": "IN_PROGRESS",
        "approved_brands": "BrandA, BrandB",
        "approved_factories_and_origins": [{"factory": "Factory 1", "country": "Germany"}],
        "approved_hs_codes": ["9403", "9401"],
        "notes": "Fast-track application",
        "generate_steps": True,
    }

    # POST create
    res = test_client.post("/api/v1/import-companies/1/goeic", json=payload)
    assert res.status_code == status.HTTP_201_CREATED
    data = res.json()
    assert data["registration_type"] == "DECREE_43"
    assert data["status"] == "IN_PROGRESS"
    assert len(data["steps"]) == 5
    assert data["approved_factories_and_origins"] == [{"factory": "Factory 1", "country": "Germany"}]
    assert data["approved_hs_codes"] == ["9403", "9401"]

    # GET by type
    res_get = test_client.get("/api/v1/import-companies/1/goeic/DECREE_43")
    assert res_get.status_code == status.HTTP_200_OK
    get_data = res_get.json()
    assert get_data["id"] == data["id"]
    assert len(get_data["steps"]) == 5

    # GET list
    res_list = test_client.get("/api/v1/import-companies/1/goeic")
    assert res_list.status_code == status.HTTP_200_OK
    list_data = res_list.json()
    assert len(list_data) == 1


def test_api_update_registration_and_upload_decree_pdf(test_client):
    """Test PUT registration metadata and POST decree-pdf endpoint."""
    # First create
    cr = test_client.post("/api/v1/import-companies/1/goeic", json={
        "registration_type": "WHITE_LIST_770",
        "status": "IN_PROGRESS",
        "generate_steps": True,
    })

    # Update metadata
    put_res = test_client.put("/api/v1/import-companies/1/goeic/WHITE_LIST_770", json={
        "notes": "Updated application notes",
        "list_number": "WL-770-001",
        "version": cr.json()["version"],
    })
    assert put_res.status_code == status.HTTP_200_OK
    assert put_res.json()["notes"] == "Updated application notes"
    assert put_res.json()["list_number"] == "WL-770-001"

    # Upload PDF
    pdf_res = test_client.post("/api/v1/import-companies/1/goeic/WHITE_LIST_770/decree-pdf", json={
        "decree_pdf_url": "https://gov.eg/decrees/wl770_approved.pdf",
        "decree_number": "DEC-770-99",
        "list_number": "WL-770-001",
        "version": put_res.json()["version"],
    })
    assert pdf_res.status_code == status.HTTP_200_OK
    pdf_data = pdf_res.json()
    assert pdf_data["status"] == "ACTIVE"
    assert pdf_data["decree_pdf_url"] == "https://gov.eg/decrees/wl770_approved.pdf"
    assert pdf_data["decree_number"] == "DEC-770-99"

    # Verify last step completed in steps list endpoint
    steps_res = test_client.get("/api/v1/import-companies/1/goeic/WHITE_LIST_770/steps")
    assert steps_res.status_code == status.HTTP_200_OK
    steps = steps_res.json()
    assert len(steps) == 4
    assert steps[-1]["is_completed"] is True


def test_api_update_step_endpoint(test_client):
    """Test PUT /steps/{step_id} endpoint."""
    res_create = test_client.post("/api/v1/import-companies/1/goeic", json={
        "registration_type": "DECREE_43",
        "generate_steps": True,
    })
    step_id = res_create.json()["steps"][0]["id"]
    step_ver = res_create.json()["steps"][0]["version"]

    res_put = test_client.put(
        f"/api/v1/import-companies/1/goeic/DECREE_43/steps/{step_id}",
        json={"is_completed": True, "notes": "Approved by supervisor", "version": step_ver},
    )
    assert res_put.status_code == status.HTTP_200_OK
    assert res_put.json()["is_completed"] is True
    assert res_put.json()["notes"] == "Approved by supervisor"


# ==================================================
# Validation & Error Handling Tests
# ==================================================

def test_validation_errors(test_client):
    """Tests 400 bad type, 404 company not found, and 409 conflict on duplicate."""
    # 400 Bad type in body
    res_bad_type = test_client.post("/api/v1/import-companies/1/goeic", json={
        "registration_type": "INVALID_TYPE",
    })
    assert res_bad_type.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY or res_bad_type.status_code == status.HTTP_400_BAD_REQUEST

    # 404 Non-existent company
    res_not_found = test_client.get("/api/v1/import-companies/9999/goeic")
    assert res_not_found.status_code == status.HTTP_404_NOT_FOUND

    # 409 Duplicate registration
    test_client.post("/api/v1/import-companies/1/goeic", json={
        "registration_type": "DECREE_43",
    })
    res_dup = test_client.post("/api/v1/import-companies/1/goeic", json={
        "registration_type": "DECREE_43",
    })
    assert res_dup.status_code == status.HTTP_409_CONFLICT


# ==================================================
# Industry & Factory Name Normalization Tests (W1.2-NORM)
# ==================================================

@pytest.mark.parametrize(
    "raw_a,raw_b",
    [
        # Alef variants (أ/إ/آ -> ا)
        ("أجهزة كهربائية وإلكترونية آلية", "اجهزه كهربائيه والكترونيه اليه"),
        ("إنتاج ألبان آلي", "انتاج البان الي"),
        # Taa Marbuta (ة -> ه) & Alef Maqsura (ى -> ي)
        ("صناعة كبرى", "صناعه كبري"),
        ("مستلزمات مستشفى", "مستلزمات مستشفي"),
        # Tashkeel (harakat) & Tatweel (kashida)
        ("أَجْهِزَةٌ كَهْرَبَائِيَّةٌ", "اجهزه كهربائيه"),
        ("صِـنَاعَـةُ الـأَغْـذِيَـةِ", "صناعه الاغذيه"),
        # Multiple, NBSP, ZWSP, tabs/newlines, invisible format marks
        ("الأجهزة\u00A0\u00A0الكهربائية", "الاجهزه الكهربائيه"),
        ("الأجهزة\u200Bالكهربائية", "الاجهزه الكهربائيه"),
        ("\uFEFF  الأجهزة\t\u200Fالكهربائية\n ", "الاجهزه الكهربائيه"),
        ("الأجه\u200Cزة\u202Fالكهربائية", "الاجهزه الكهربائيه"),
        # Arabic-Indic & Extended Arabic-Indic digits -> Western digits
        ("خط إنتاج ١٢٣", "خط انتاج 123"),
        ("خط إنتاج ۱۲۳", "خط انتاج 123"),
        # English/Unicode casefold
        ("Home Appliances", "HOME   APPLIANCES"),
        ("Weißware Division", "WEISSWARE division"),
    ],
)
def test_normalize_industry_name_variants(raw_a, raw_b):
    from modules.goeic.model import normalize_industry_name

    assert normalize_industry_name(raw_a) == normalize_industry_name(raw_b)


def test_normalize_industry_name_empty_and_none():
    from modules.goeic.model import normalize_industry_name

    assert normalize_industry_name(None) == ""
    assert normalize_industry_name("") == ""
    assert normalize_industry_name("   \u00A0\u200B\u200F  ") == ""


@pytest.mark.parametrize(
    "raw_a,raw_b",
    [
        ("أجهزة كهربائية", "أجهزة إلكترونية"),
        ("أجهزة", "أجهزة منزلية"),
        ("صناعة الحديد", "صناعة النحاس"),
        ("مواد غذائية", "مواد كيميائية"),
        ("خط إنتاج ١", "خط إنتاج ٢"),
        ("Home Appliances", "Home Electronics"),
    ],
)
def test_normalize_industry_name_rejects_misleading_similarity(raw_a, raw_b):
    from modules.goeic.model import normalize_industry_name

    assert normalize_industry_name(raw_a) != normalize_industry_name(raw_b)


def test_parse_registered_industries_preserves_display_and_storage_text():
    from modules.goeic.model import parse_registered_industries

    raw_entry = [{
        "factory": "مصنع الأمل الذهبي ١",
        "country": "Egypt",
        "industry": "أَجْهِزَةٌ كَهْرَبَائِيَّةٌ كُبْرَى",
        "hs_codes": ["8418.10"],
    }]
    parsed = parse_registered_industries(raw_entry)
    assert len(parsed) == 1
    assert parsed[0]["factory"] == "مصنع الأمل الذهبي ١"
    assert parsed[0]["industry"] == "أَجْهِزَةٌ كَهْرَبَائِيَّةٌ كُبْرَى"


def test_evaluate_whitelist_item_scope_arabic_normalization_and_legacy():
    from modules.goeic.model import evaluate_whitelist_item_scope

    # 1. LEGACY_UNRESTRICTED stays intact when no industries are recorded
    assert evaluate_whitelist_item_scope([], "8418.10.00", industry="أجهزة كهربائية") == (
        True,
        "LEGACY_UNRESTRICTED",
    )

    registered = [
        {
            "factory": "مصنع الأمل الذهبي ١",
            "country": "China",
            "industry": "أجهزة كهربائية منزلية كبرى",
            "hs_codes": ["8418"],
        }
    ]

    # 2. Matching Arabic variants across industry & factory
    assert evaluate_whitelist_item_scope(
        registered,
        "8418.10.00",
        factory_name="مَصْنَعُ\u00A0الاملِ\u200Bالذهبـي 1",
        country_of_origin="CN",
        industry="اجهزه\u00A0كهربائيه\u200Bمنزليه كبري",
    ) == (True, "MATCHED")

    # 3. Misleadingly similar industry/factory must NOT match
    assert evaluate_whitelist_item_scope(
        registered,
        "8418.10.00",
        factory_name="مصنع الأمل الذهبي ١",
        country_of_origin="China",
        industry="أجهزة إلكترونية منزلية كبرى",
    ) == (False, "FACTORY_MISMATCH")

    assert evaluate_whitelist_item_scope(
        registered,
        "8418.10.00",
        factory_name="مصنع الأمل الذهبي ١",
        country_of_origin="China",
        industry="أجهزة كهربائية",
    ) == (False, "FACTORY_MISMATCH")

    assert evaluate_whitelist_item_scope(
        registered,
        "8418.10.00",
        factory_name="مصنع الأمل الذهبي ٢",
        country_of_origin="China",
        industry="أجهزة كهربائية منزلية كبرى",
    ) == (False, "FACTORY_MISMATCH")

    # 4. Existing English matching keeps working
    english_reg = [
        {
            "factory": "Qingdao Cooling Plant",
            "country": "China",
            "industry": "Home Appliances",
            "hs_codes": ["8418.10"],
        }
    ]
    assert evaluate_whitelist_item_scope(
        english_reg,
        "8418.10.00",
        factory_name="Qingdao Cooling Plant",
        country_of_origin="China",
        industry="home appliances",
    ) == (True, "MATCHED")
