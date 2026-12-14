"""
tests/unit/test_t42_eur1_validation.py
Unit tests for T42 EUR.1 Movement Certificate validations:
- Box 2: Preferential trade partners (English, Italian, French, Arabic).
- Box 4: Origin country acceptance (EU group vs Member States).
- Box 7: "REVISED RULES" compliance check for transitional PEM rules.
- Box 8: ACID number statutory cross-validation against importer Tax ID.
- Box 11/12 & Protocol 4: 4-month (122-day) certificate validity window.
- Anti-duplicate: Cross-file certified certificate number prevention (409 Conflict).
"""
from datetime import date, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import main  # noqa: F401 - ensures all SQLAlchemy models are registered
from database.database import Base
from modules.common.acid_rules import validate_acid_importer_tax_match
from modules.common.errors import CodedHTTPException
from modules.import_companies.model import ImportCompany
from modules.import_documentation.certificate_review_service import (
    compare_coo_service,
    create_coo_review_service,
    update_coo_review_service,
)
from modules.import_documentation.coo_sequence_rules import (
    validate_coo_validity_window,
    validate_eur1_box2_trade_partners,
)
from modules.import_documentation.schemas import (
    COOComparisonRequest,
    CertificateOfOriginReviewCreate,
    CertificateOfOriginReviewUpdate,
)
from modules.import_files.model import ImportFile
from modules.suppliers.model import Supplier


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine)
    session = TestingSession()

    company = ImportCompany(
        company_id=1,
        importer_name="Archi Brands For Corpet and Floor Trading",
        entity_type="LOCAL_IMPORTER",
        address="102 El-Nozha St, Heliopolis, Cairo, Egypt",
        country="Egypt",
        vat_id="759552827",
        is_active=True,
    )
    session.add(company)

    supplier = Supplier(
        supplier_id=1,
        supplier_code="SUP-EU-001",
        company_name="IMPACT ACOUSTIC S.R.L.",
        supplier_type="Manufacturer",
        registration_type="Corporation",
        foreign_exporter_id="IT09876543210",
        foreign_exporter_country="Italy",
        foreign_exporter_country_code="IT",
        address="Via Manzoni 14, 20121 Milano, Italy",
        is_active=True,
    )
    session.add(supplier)

    session.add(
        ImportFile(
            import_file_id=1,
            import_file_code="IMP-2026-EUR1-01",
            company_id=1,
            company_name=company.importer_name,
            supplier_id=1,
            supplier_name=supplier.company_name,
            pi_number="IT-DN26-00703",
            acid_number="7595528271029310019",
            hs_code="3925.90.00.00",
            is_active=True,
        )
    )
    session.add(
        ImportFile(
            import_file_id=2,
            import_file_code="IMP-2026-EUR1-02",
            company_id=1,
            company_name=company.importer_name,
            supplier_id=1,
            supplier_name=supplier.company_name,
            pi_number="IT-DN26-00800",
            acid_number="7595528271029310020",
            hs_code="3925.90.00.00",
            is_active=True,
        )
    )
    session.commit()
    yield session
    session.close()


def test_box2_preferential_trade_partners_valid_variations():
    assert validate_eur1_box2_trade_partners("EU and EGYPT", "EUR.1") is None
    assert validate_eur1_box2_trade_partners("EU e EGYPT", "EUR.1 Movement Certificate") is None
    assert validate_eur1_box2_trade_partners("COMMUNITÀ EUROPEA e EGITTO", "EUR.1") is None
    assert validate_eur1_box2_trade_partners("COMMUNAUTÉ EUROPÉENNE et ÉGYPTE", "EUR.1") is None
    assert validate_eur1_box2_trade_partners("الاتحاد الأوروبي وجمهورية مصر العربية", "EUR.1") is None


def test_box2_preferential_trade_partners_mismatches():
    f1 = validate_eur1_box2_trade_partners("EGYPT only", "EUR.1")
    assert f1 is not None
    assert f1["code"] == "COO_BOX2_PREFERENTIAL_TRADE_MISMATCH"
    assert f1["severity"] == "WARNING"

    f2 = validate_eur1_box2_trade_partners("EU and TURKEY", "EUR.1")
    assert f2 is not None
    assert f2["code"] == "COO_BOX2_PREFERENTIAL_TRADE_MISMATCH"

    f3 = validate_eur1_box2_trade_partners("", "EUR.1")
    assert f3 is not None
    assert f3["code"] == "COO_BOX2_PREFERENTIAL_TRADE_MISMATCH"

    assert validate_eur1_box2_trade_partners("", "China Certificate of Origin (CCPIT)") is None


def test_coo_validity_window():
    base_issue = date(2026, 1, 1)
    assert validate_coo_validity_window(base_issue, presentation_date=base_issue + timedelta(days=60), certificate_type="EUR.1") is None
    assert validate_coo_validity_window(base_issue, presentation_date=base_issue + timedelta(days=120), certificate_type="EUR.1") is None

    f_expired = validate_coo_validity_window(base_issue, presentation_date=base_issue + timedelta(days=130), certificate_type="EUR.1")
    assert f_expired is not None
    assert f_expired["code"] == "COO_VALIDITY_WINDOW_EXPIRED"
    assert f_expired["severity"] == "WARNING"

    assert validate_coo_validity_window(base_issue, presentation_date=base_issue + timedelta(days=200), certificate_type="Standard COO") is None


def test_acid_importer_tax_id_cross_validation():
    assert validate_acid_importer_tax_match("7595528271029310019", "759-552-827") is None
    finding = validate_acid_importer_tax_match("9998887771029310019", "759-552-827")
    assert finding is not None
    assert finding["code"] == "ACID_TAX_ID_MISMATCH"
    assert finding["severity"] in ("WARNING", "BLOCKING")


def test_compare_coo_service_eur1_full_flow(db_session):
    today = date.today()
    req = COOComparisonRequest(
        import_file_id=1,
        certificate_type="EUR.1 Movement Certificate",
        draft_fields={
            "certificate_number": "MI O 391806",
            "exporter_name": "IMPACT ACOUSTIC S.R.L.",
            "importer_name": "Archi Brands For Corpet and Floor Trading",
            "country_of_origin": "EU",
            "destination_country": "EGYPT",
            "preferential_trade_between": "EU e EGYPT",
            "box_7_remarks": "REVISED RULES",
            "remarks": "REVISED RULES",
            "acid_number": "7595528271029310019",
            "hs_code": "3925.90",
            "invoice_number": "IT-DN26-00703",
            "invoice_date": str(today - timedelta(days=10)),
            "exporter_declaration_date": str(today - timedelta(days=7)),
            "certification_date": str(today - timedelta(days=3)),
            "issue_date": str(today - timedelta(days=3)),
        },
    )
    result = compare_coo_service(db_session, req)
    matrix = {row["field_key"]: row for row in result["comparison_matrix"]}

    assert matrix["preferential_trade_between"]["match_status"] == "MATCH"
    assert matrix["country_of_origin"]["match_status"] == "MATCH"
    assert matrix["box_7_remarks"]["match_status"] == "MATCH"
    assert matrix["acid_number"]["match_status"] == "MATCH"
    assert not result["has_critical_mismatch"]


def test_compare_coo_service_eur1_flags_box2_box7_acid_and_validity(db_session):
    req = COOComparisonRequest(
        import_file_id=1,
        certificate_type="EUR.1 Movement Certificate",
        draft_fields={
            "certificate_number": "MI O 391806",
            "exporter_name": "IMPACT ACOUSTIC S.R.L.",
            "importer_name": "Archi Brands For Corpet and Floor Trading",
            "country_of_origin": "EU",
            "destination_country": "EGYPT",
            "preferential_trade_between": "EGYPT",
            "box_7_remarks": "STANDARD SHIPMENT",
            "remarks": "STANDARD SHIPMENT",
            "acid_number": "1112223331029310019",
            "invoice_number": "IT-DN26-00703",
            "issue_date": "2026-01-01",
            "presentation_date": "2026-06-01",
        },
    )
    result = compare_coo_service(db_session, req)
    matrix = {row["field_key"]: row for row in result["comparison_matrix"]}

    assert matrix["preferential_trade_between"]["match_status"] == "MISMATCH_MINOR"
    assert matrix["preferential_trade_between"]["severity"] == "WARNING"
    assert matrix["box_7_remarks"]["match_status"] == "MISMATCH_MINOR"
    assert matrix["box_7_remarks"]["severity"] == "WARNING"

    finding_codes = [f.get("code") for f in result["sequence_findings"]]
    assert "ACID_TAX_ID_MISMATCH" in finding_codes
    assert "COO_BOX2_PREFERENTIAL_TRADE_MISMATCH" in finding_codes
    assert "COO_VALIDITY_WINDOW_EXPIRED" in finding_codes


def test_coo_cross_file_anti_duplicate_prevention(db_session):
    base_draft = {
        "exporter_reg_id": "IT09876543210",
        "exporter_name": "IMPACT ACOUSTIC S.R.L.",
        "importer_name": "Archi Brands For Corpet and Floor Trading",
        "country_of_origin": "Italy",
        "destination_country": "Egypt",
        "invoice_number": "IT-DN26-00703",
        "hs_code": "3925.90.00.00",
        "pod": "El Dekheila Port (non TMT)",
        "certificate_type": "EUR.1 Movement Certificate",
        "preferential_trade_between": "EU and EGYPT",
        "box_7_remarks": "REVISED RULES",
        "remarks": "REVISED RULES",
        "acid_number": "7595528271029310019",
    }
    saved1 = create_coo_review_service(
        db_session,
        CertificateOfOriginReviewCreate(
            import_file_id=1,
            certificate_type="EUR.1 Movement Certificate",
            certificate_number="MI O 391806",
            country_of_origin="Italy",
            is_draft=False,
            status="Verified",
            override_reason="Audited against invoice and B/L",
            draft_input_data=base_draft,
        ),
    )
    assert saved1.coo_review_id is not None and not saved1.is_draft

    # Draft on File 2 with same certificate number is allowed
    draft2 = create_coo_review_service(
        db_session,
        CertificateOfOriginReviewCreate(
            import_file_id=2,
            certificate_type="EUR.1 Movement Certificate",
            certificate_number="MI O 391806",
            country_of_origin="Italy",
            is_draft=True,
            status="Draft Generated",
            draft_input_data={**base_draft, "invoice_number": "IT-DN26-00800", "acid_number": "7595528271029310020"},
        ),
    )
    assert draft2.is_draft

    # Certifying File 2 via create_coo_review_service raises 409 CodedHTTPException
    with pytest.raises(CodedHTTPException) as exc_create:
        create_coo_review_service(
            db_session,
            CertificateOfOriginReviewCreate(
                import_file_id=2,
                certificate_type="EUR.1 Movement Certificate",
                certificate_number="mi  o  391806",
                country_of_origin="Italy",
                is_draft=False,
                status="Verified",
                override_reason="Audited against invoice and B/L",
                draft_input_data={**base_draft, "invoice_number": "IT-DN26-00800", "acid_number": "7595528271029310020"},
            ),
        )
    assert exc_create.value.status_code == 409
    assert exc_create.value.code == "COO_CERTIFICATE_NUMBER_ALREADY_USED"
    assert exc_create.value.detail["code"] == "COO_CERTIFICATE_NUMBER_ALREADY_USED"
    assert exc_create.value.detail["existing_import_file_id"] == 1

    # Promoting File 2 draft to certified via update_coo_review_service also raises 409 CodedHTTPException
    with pytest.raises(CodedHTTPException) as exc_update:
        update_coo_review_service(
            db_session,
            draft2.coo_review_id,
            CertificateOfOriginReviewUpdate(
                is_draft=False,
                override_reason="Audited",
            ),
        )
    assert exc_update.value.status_code == 409
    assert exc_update.value.code == "COO_CERTIFICATE_NUMBER_ALREADY_USED"
    assert exc_update.value.detail["code"] == "COO_CERTIFICATE_NUMBER_ALREADY_USED"
    assert exc_update.value.detail["existing_import_file_id"] == 1
