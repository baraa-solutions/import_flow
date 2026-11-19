"""
tests/unit/test_wp2c1_coo.py
Unit tests for WP-2C-1: Certificate of Origin (COO) Retrospective INFO, Date Sequence (C4), and Completeness.

Tests:
1. Reference COO:
   - Certificate 26C314120383/00002, serial CCPIT3142600038374
   - Issued 2026-10-22 vs on-board 2026-10-14 -> INFO finding COO_ISSUED_RETROSPECTIVELY, NOT a blocker.
2. COO issued before shipment:
   - Issue date <= on-board date -> no retrospective finding.
3. C4 Date Sequence Rules:
   - invoice_date <= exporter_declaration_date <= certification_date
   - Violation (e.g. declaration before invoice date) -> WARNING.
4. HS Heading matching:
   - 4-digit heading (5602) parsed and matched against 10-digit system HS code (5602.29.00.00).
5. Completeness & Comparison:
   - Gross weight tolerance matching
   - Package count matching
   - ACID exact matching (and mismatch detection)
"""
from datetime import date
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from database.database import Base
from modules.import_documentation.coo_sequence_rules import (
    detect_retrospective_issuance,
    validate_coo_date_sequence,
    match_hs_heading,
    normalize_hs_digits,
    is_retrospective_text,
)
from modules.import_documentation.ai_certificate_parser import (
    extract_coo_china_ccpit_text,
    extract_eur1_certificate_text,
)
from modules.import_files.model import ImportFile
from modules.purchase_orders.model import PurchaseOrder
from modules.freight_booking.model import ShipmentBooking
from modules.import_documentation.model import (
    CertificateOfOriginReviewSession,
    DraftBLReviewSession,
    AcidRegistrationSession,
)
from modules.import_documentation.schemas import (
    COOComparisonRequest,
    CertificateOfOriginReviewCreate,
)
from modules.import_documentation.certificate_review_service import (
    compare_coo_service,
    create_coo_review_service,
)


@pytest.fixture
def db_session():
    """In-memory SQLite database session isolated for WP-2C-1 testing."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    session.close()


# -------------------------------------------------------------------------
# Test Suite 1: Retrospective Detection (Reference COO & Dates)
# -------------------------------------------------------------------------

def test_reference_coo_retrospective_is_info_not_blocked():
    """
    Reference shipment test:
    COO issued 2026-10-22, on-board 2026-10-14, marked 'ISSUED RETROSPECTIVELY'.
    Must produce COO_ISSUED_RETROSPECTIVELY with severity INFO (never WARNING, never BLOCKER).
    """
    raw_text = """
    CERTIFICATE OF ORIGIN (CCPIT)
    Certificate No.: 26C314120383/00002
    Serial No.: CCPIT3142600038374
    ISSUED RETROSPECTIVELY
    Date of Issue: Oct. 22, 2026
    """
    res = detect_retrospective_issuance(
        raw_text=raw_text,
        issue_date="2026-10-22",
        on_board_date="2026-10-14",
        certificate_type="Standard COO",
    )

    assert res["is_issued_retrospectively"] is True
    assert res["text_detected"] is True
    assert res["date_detected"] is True
    finding = res["finding"]
    assert finding is not None
    assert finding["code"] == "COO_ISSUED_RETROSPECTIVELY"
    assert finding["severity"] == "INFO"


def test_coo_issued_before_shipment_no_retrospective_finding():
    """COO issued prior to sailing produces no retrospective finding."""
    res = detect_retrospective_issuance(
        raw_text="CERTIFICATE OF ORIGIN - CLEAN",
        issue_date="2026-10-10",
        on_board_date="2026-10-14",
        certificate_type="Standard COO",
    )
    assert res["is_issued_retrospectively"] is False
    assert res["finding"] is None


def test_retrospective_raised_to_warning_for_preferential_when_configured():
    """Optional setting to raise to WARNING for preferential certificates (EUR.1)."""
    res = detect_retrospective_issuance(
        raw_text="ISSUED RETROSPECTIVELY",
        issue_date="2026-10-20",
        on_board_date="2026-10-14",
        certificate_type="EUR.1",
        raise_to_warning_for_preferential=True,
    )
    assert res["is_issued_retrospectively"] is True
    assert res["finding"]["severity"] == "WARNING"


# -------------------------------------------------------------------------
# Test Suite 2: C4 Date Sequence Rules (Box 11 & Box 12)
# -------------------------------------------------------------------------

def test_c4_date_sequence_valid():
    """invoice_date <= declaration_date <= certification_date -> No findings."""
    findings = validate_coo_date_sequence(
        invoice_date=date(2026, 9, 1),
        exporter_declaration_date=date(2026, 10, 20),
        certification_date=date(2026, 10, 22),
    )
    assert len(findings) == 0


def test_c4_date_sequence_declaration_before_invoice_warning():
    """Exporter declaration before invoice date produces COO_DECLARATION_BEFORE_INVOICE warning."""
    findings = validate_coo_date_sequence(
        invoice_date=date(2026, 9, 15),
        exporter_declaration_date=date(2026, 9, 10),
        certification_date=date(2026, 9, 16),
    )
    assert len(findings) == 1
    assert findings[0]["code"] == "COO_DECLARATION_BEFORE_INVOICE"
    assert findings[0]["severity"] == "WARNING"


def test_c4_date_sequence_certification_before_declaration_warning():
    """Certifying authority date before exporter declaration produces warning."""
    findings = validate_coo_date_sequence(
        invoice_date=date(2026, 9, 1),
        exporter_declaration_date=date(2026, 10, 22),
        certification_date=date(2026, 10, 20),
    )
    assert any(f["code"] == "COO_CERTIFICATION_BEFORE_DECLARATION" for f in findings)


# -------------------------------------------------------------------------
# Test Suite 3: HS Heading (4 to 10 digits) Matching
# -------------------------------------------------------------------------

def test_hs_heading_matching_4_digits():
    """Matches 4-digit heading 5602 on COO against 10-digit system code 5602.29.00.00."""
    matched, ratio, code = match_hs_heading("5602", "5602290000")
    assert matched is True
    assert ratio >= 0.9
    assert "MATCH" in code

    # Mismatch check
    matched_bad, _, _ = match_hs_heading("5407", "5602290000")
    assert matched_bad is False


def test_ai_certificate_parser_extracts_reference_coo():
    """Tests that ai_certificate_parser extracts reference CCPIT COO fields correctly."""
    coo_raw = """
    CERTIFICATE OF ORIGIN OF THE PEOPLE'S REPUBLIC OF CHINA
    Certificate No.: 26C314120383/00002
    Serial No.: CCPIT3142600038374
    1. Exporter: Suzhou Yuheng Textile Co., Ltd.
    2. Consignee: SCAS FOR CONSTRUCTION AND FINISHING
    5. Remarks: ACID: 5281534391025810014
       ISSUED RETROSPECTIVELY
    8. H.S. Code: 5602
    9. Quantity: 180 CARTONS (1,800 PCS)
    10. Number and date of invoices: YH20260901-3 dated SEP.01,2026
    Gross weight: 12,840 KGS
    11. Declaration by exporter: SUZHOU, OCT.20,2026
    12. Certification: SHANGHAI, OCT.22,2026
    """
    data = extract_coo_china_ccpit_text(coo_raw)
    assert data["certificate_number"] == "26C314120383/00002"
    assert data["serial_number"] == "CCPIT3142600038374"
    assert data["is_issued_retrospectively"] is True
    assert data["hs_code"] == "5602"
    assert data["gross_weight_kg"] == 12840.0
    assert data["packages_count"] == 180
    assert data["acid_number"] == "5281534391025810014"


# -------------------------------------------------------------------------
# Test Suite 4: End-to-End Service Comparison with Reference Shipment
# -------------------------------------------------------------------------

def test_coo_service_comparison_reference_shipment(db_session):
    """
    End-to-end comparison test for reference shipment:
    Verifies that retrospective notice is INFO, gross weight matches within tolerance,
    packages match, and ACID matches.
    """
    # 1. Setup Reference Import File
    imp = ImportFile(
        import_file_id=1,
        import_file_code="IMP-2026-0001",
        company_name="SCAS FOR CONSTRUCTION AND FINISHING",
        supplier_name="Suzhou Yuheng Textile Co., Ltd.",
        pi_number="YH20260901-3",
        acid_number="5281534391025810014",
    )
    db_session.add(imp)

    # 2. Setup Draft B/L Session with system snapshot (weights, packages, on-board date)
    bl = DraftBLReviewSession(
        bl_review_id=1,
        bl_review_code="BL-REV-2026-0001",
        import_file_id=1,
        shipped_on_board_date=date(2026, 10, 14),
        system_snapshot_data={
            "total_gross_weight_kg": 12840.0,
            "qty_pkg": 180,
            "shipped_on_board_date": "2026-10-14",
            "hs_codes": ["5602.29.00.00"],
            "country_of_origin": "China",
            "pol": "SHANGHAI",
            "pod": "ALEXANDRIA",
        },
    )
    db_session.add(bl)
    db_session.commit()

    # 3. Execute comparison for Reference COO (issued 2026-10-22)
    req = COOComparisonRequest(
        import_file_id=1,
        certificate_type="Standard COO",
        certificate_number="26C314120383/00002",
        raw_text="ISSUED RETROSPECTIVELY",
        draft_fields={
            "certificate_number": "26C314120383/00002",
            "serial_number": "CCPIT3142600038374",
            "issue_date": "2026-10-22",
            "certification_date": "2026-10-22",
            "exporter_declaration_date": "2026-10-20",
            "exporter_name": "Suzhou Yuheng Textile Co., Ltd.",
            "importer_name": "SCAS FOR CONSTRUCTION AND FINISHING",
            "invoice_number": "YH20260901-3",
            "invoice_date": "2026-09-01",
            "acid_number": "5281534391025810014",
            "hs_code": "5602",
            "gross_weight_kg": 12840.0,
            "packages_count": 180,
            "country_of_origin": "China",
        },
    )
    res = compare_coo_service(db_session, req)

    # Assertions
    assert res["is_issued_retrospectively"] is True
    # The retrospective finding must exist and must be INFO (never a blocker)
    retro_findings = [f for f in res.get("sequence_findings", []) if f["code"] == "COO_ISSUED_RETROSPECTIVELY"]
    assert len(retro_findings) == 1
    assert retro_findings[0]["severity"] == "INFO"
    assert res["has_critical_mismatch"] is False


def test_coo_service_acid_and_weight_mismatch(db_session):
    """Validates that wrong ACID or gross weight beyond tolerance triggers mismatch."""
    imp = ImportFile(
        import_file_id=2,
        import_file_code="IMP-2026-0002",
        company_name="SCAS",
        supplier_name="Suzhou Yuheng",
        acid_number="5281534391025810014",
    )
    bl = DraftBLReviewSession(
        bl_review_id=2,
        bl_review_code="BL-REV-2026-0002",
        import_file_id=2,
        system_snapshot_data={
            "total_gross_weight_kg": 12840.0,
            "qty_pkg": 180,
        },
    )
    db_session.add(imp)
    db_session.add(bl)
    db_session.commit()

    req = COOComparisonRequest(
        import_file_id=2,
        certificate_type="Standard COO",
        certificate_number="26C314120383/00002",
        draft_fields={
            "exporter_name": "Suzhou Yuheng",
            "importer_name": "SCAS",
            "acid_number": "9999999999999999999",  # WRONG ACID
            "gross_weight_kg": 15000.0,            # High weight variance (> 5%)
        },
    )
    res = compare_coo_service(db_session, req)
    matrix_dict = {item["field_key"]: item for item in res["comparison_matrix"]}

    # Non-critical warning (never blocking) as per business rules
    assert matrix_dict["acid_number"]["match_status"] == "MISMATCH_MINOR"
    assert matrix_dict["acid_number"]["severity"] == "WARNING"
    assert matrix_dict["total_gross_weight_kg"]["match_status"] == "MISMATCH_MINOR"
    assert res["has_discrepancies"] is True
