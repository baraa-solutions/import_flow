"""
tests/unit/test_wp2a_draft_bl.py
Unit tests for WP-2A: Draft B/L Review - on-board date, issuance data, and transit fields.

Tests:
1. Flexible date parser and parser extractions across required date formats:
   - "Oct.14,2026", "14-OCT-2026", "2026/10/14", "2026-10-14", "14/10/2026"
   - Labels: "ON BOARD DATE", "O/B DATE", "SHIPPED ON BOARD", "LADEN ON BOARD DATE"
   - Compound: "PLACE AND DATE OF ISSUE: SHANGHAI, 14-OCT-2026"
2. Blank pre-carriage / final destination accepted without error or blocker.
3. Booking on-board date mismatch generates a WARNING (never a BLOCKER).
4. Reference shipment B/L full parse, comparison, session lifecycle, and doc_sequence resolution:
   - ACID 5281534391025810014
   - Importer SCAS FOR CONSTRUCTION AND FINISHING
   - Exporter Suzhou Yuheng Textile Co., Ltd.
   - B/L NBCY2609067, on-board 2026-10-14
   - Container NZLU4212407 / seal NZL124852 / 40'HQ
"""

from datetime import date, datetime, timezone
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from database.database import Base
from modules.common.doc_sequence import parse_flexible_date, resolve_on_board_date
from modules.import_files.model import ImportFile
from modules.purchase_orders.model import PurchaseOrder
from modules.freight_booking.model import ShipmentBooking
from modules.import_documentation.model import DraftBLReviewSession
from modules.import_documentation.ai_bl_parser import (
    extract_draft_bl_with_ai,
    _heuristic_multi_carrier_extractor,
)
from modules.import_documentation.schemas import (
    DraftBLReviewCreate,
    DraftBLComparisonRequest,
    DualApprovalRequest,
)
from modules.import_documentation.service import (
    compare_draft_bl_service,
    create_draft_bl_review_service,
    process_dual_approval_service,
)


@pytest.fixture
def db_session():
    """In-memory SQLite database session isolated for WP-2A testing."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    session.close()


# -------------------------------------------------------------------------
# Test Suite 1: Flexible Date Parsing & Carrier B/L Date Labels
# -------------------------------------------------------------------------

def test_flexible_date_parser_formats():
    """Validates parse_flexible_date handles all standard formats specified in WP-2A."""
    expected = date(2026, 10, 14)

    assert parse_flexible_date("Oct.14,2026") == expected
    assert parse_flexible_date("14-OCT-2026") == expected
    assert parse_flexible_date("2026/10/14") == expected
    assert parse_flexible_date("2026-10-14") == expected
    assert parse_flexible_date("14/10/2026") == expected
    assert parse_flexible_date("14-Oct-2026") == expected
    assert parse_flexible_date("October 14, 2026") == expected
    assert parse_flexible_date("14 Oct 2026") == expected
    assert parse_flexible_date("Oct 14, 2026") == expected
    assert parse_flexible_date("") is None
    assert parse_flexible_date(None) is None


@pytest.mark.parametrize(
    "label, date_str",
    [
        ("ON BOARD DATE", "Oct.14,2026"),
        ("O/B DATE", "14-OCT-2026"),
        ("SHIPPED ON BOARD", "2026/10/14"),
        ("LADEN ON BOARD DATE", "2026-10-14"),
        ("SHIPPED ON BOARD DATE", "14/10/2026"),
    ],
)
def test_ai_bl_parser_extracts_on_board_date_formats(label, date_str):
    """Asserts that ai_bl_parser extracts on-board dates under all required labels and formats."""
    raw_text = f"""
    BILL OF LADING FOR OCEAN TRANSPORT
    B/L NO: MEDU1234567
    BOOKING NO: BKG-998877
    {label}: {date_str}
    PORT OF LOADING: SHANGHAI
    PORT OF DISCHARGE: ALEXANDRIA
    """
    extracted = _heuristic_multi_carrier_extractor(raw_text)
    assert extracted.get("shipped_on_board_date") == "2026-10-14"
    assert extracted.get("on_board_date") == "2026-10-14"


def test_ai_bl_parser_compound_place_and_date_of_issue():
    """Asserts compound 'PLACE AND DATE OF ISSUE: SHANGHAI, 14-OCT-2026' splits place and date."""
    raw_text = """
    BILL OF LADING
    B/L NUMBER: MSCU9918273
    PLACE AND DATE OF ISSUE: SHANGHAI, 14-OCT-2026
    SHIPPED ON BOARD DATE: 14-OCT-2026
    """
    extracted = extract_draft_bl_with_ai(raw_text)
    assert extracted.get("bl_issue_place") == "SHANGHAI"
    assert extracted.get("bl_issue_date") == "2026-10-14"
    assert extracted.get("shipped_on_board_date") == "2026-10-14"


# -------------------------------------------------------------------------
# Test Suite 2: Blank Pre-Carriage and Final Destination Accepted
# -------------------------------------------------------------------------

def test_blank_pre_carriage_and_final_destination_accepted():
    """Asserts pre_carriage_by and final_destination accept blank values without blocking or error."""
    raw_text = """
    BILL OF LADING
    B/L NO: COSU61234567
    PRE-CARRIAGE BY: 
    FINAL DESTINATION: 
    SHIPPED ON BOARD DATE: 14-OCT-2026
    """
    extracted = extract_draft_bl_with_ai(raw_text)
    assert extracted.get("pre_carriage_by") == ""
    assert extracted.get("final_destination") == ""
    assert extracted.get("shipped_on_board_date") == "2026-10-14"


def test_na_pre_carriage_and_final_destination_normalized():
    """Asserts N/A or NONE pre-carriage and final destination are treated as blank."""
    raw_text = """
    BILL OF LADING
    B/L NO: COSU61234568
    PRE-CARRIAGE BY: N/A
    FINAL DESTINATION: NONE
    SHIPPED ON BOARD DATE: 14-OCT-2026
    """
    extracted = extract_draft_bl_with_ai(raw_text)
    assert extracted.get("pre_carriage_by") == ""
    assert extracted.get("final_destination") == ""


def test_populated_pre_carriage_and_final_destination():
    """Asserts populated pre-carriage and final destination are captured properly."""
    raw_text = """
    BILL OF LADING
    B/L NO: COSU61234569
    PRE-CARRIAGE BY: Inland Feeder Suzhou
    FINAL DESTINATION: Cairo Dry Port 6th October
    SHIPPED ON BOARD DATE: 14-OCT-2026
    """
    extracted = extract_draft_bl_with_ai(raw_text)
    assert extracted.get("pre_carriage_by") == "Inland Feeder Suzhou"
    assert extracted.get("final_destination") == "Cairo Dry Port 6th October"


# -------------------------------------------------------------------------
# Test Suite 3: Booking Mismatch Warning (Never a Blocker)
# -------------------------------------------------------------------------

def test_booking_on_board_date_mismatch_warning(db_session):
    """
    Asserts that mismatch between booking on-board date and draft B/L on-board date:
    - Results in severity = WARNING (NOT BLOCKING)
    - has_blocking_mismatch remains False
    - match_status is MISMATCH_MINOR
    """
    imp_file = ImportFile(
        import_file_code="IMP-2026-TEST1",
        company_name="SCAS",
        supplier_name="Suzhou Yuheng",
        current_step_code="STEP_08_BL",
        progress_percent=60.0,
    )
    db_session.add(imp_file)
    db_session.commit()

    # Booking with on-board date = 2026-10-10
    booking = ShipmentBooking(
        booking_code="BKG-TEST-001",
        booking_confirmation_no="BKG12345",
        import_file_id=imp_file.import_file_id,
        shipped_on_board_date=date(2026, 10, 10),
        status="Confirmed",
    )
    db_session.add(booking)
    db_session.commit()

    # Draft B/L with on-board date = 2026-10-14 (Mismatch of 4 days)
    req = DraftBLComparisonRequest(
        import_file_id=imp_file.import_file_id,
        draft_fields={
            "draft_bl_number": "NBCY2609067",
            "booking_no": "BKG12345",
            "shipped_on_board_date": "2026-10-14",
        },
    )
    res = compare_draft_bl_service(db_session, req)

    # Locate shipped_on_board_date in comparison matrix
    ob_item = next((item for item in res["comparison_matrix"] if item["field_key"] == "shipped_on_board_date"), None)
    assert ob_item is not None, "shipped_on_board_date must be present in comparison_matrix"
    assert ob_item["match_status"] == "MISMATCH_MINOR"
    assert ob_item["severity"] == "WARNING", "On-board date mismatch must be WARNING, not BLOCKING"

    # Crucial check: has_blocking_mismatch must NOT be triggered by date mismatch
    assert res["has_blocking_mismatch"] is False, "Booking on-board date mismatch must never be a blocker"


def test_booking_on_board_date_match(db_session):
    """Asserts that matching dates in different formats result in match_status = MATCH and severity = NONE."""
    imp_file = ImportFile(
        import_file_code="IMP-2026-TEST2",
        company_name="SCAS",
        supplier_name="Suzhou Yuheng",
        current_step_code="STEP_08_BL",
        progress_percent=60.0,
    )
    db_session.add(imp_file)
    db_session.commit()

    booking = ShipmentBooking(
        booking_code="BKG-TEST-002",
        booking_confirmation_no="BKG9999",
        import_file_id=imp_file.import_file_id,
        shipped_on_board_date=date(2026, 10, 14),
        status="Confirmed",
    )
    db_session.add(booking)
    db_session.commit()

    # Draft B/L provides flexible format "14-OCT-2026"
    req = DraftBLComparisonRequest(
        import_file_id=imp_file.import_file_id,
        draft_fields={
            "draft_bl_number": "NBCY2609067",
            "booking_no": "BKG9999",
            "shipped_on_board_date": "14-OCT-2026",
        },
    )
    res = compare_draft_bl_service(db_session, req)

    ob_item = next((item for item in res["comparison_matrix"] if item["field_key"] == "shipped_on_board_date"), None)
    assert ob_item is not None
    assert ob_item["match_status"] == "MATCH"
    assert ob_item["severity"] == "NONE"


# -------------------------------------------------------------------------
# Test Suite 4: Reference Shipment B/L & End-to-End Persistence
# -------------------------------------------------------------------------

def test_reference_shipment_draft_bl_parse_and_persist(db_session):
    """
    Reference Shipment validation:
    - ACID 5281534391025810014
    - Importer SCAS FOR CONSTRUCTION AND FINISHING
    - Exporter Suzhou Yuheng Textile Co., Ltd.
    - Invoice YH20260901-3 dated 2026-09-01
    - Packing list 180 cartons, 1,800 pcs, GW 12,840 kg, NW 12,480 kg, 60 CBM
    - B/L NBCY2609067, on-board 2026-10-14, container NZLU4212407 / seal NZL124852 / 40'HQ
    """
    ref_bl_text = """
    BILL OF LADING FOR OCEAN TRANSPORT
    B/L No: NBCY2609067
    Booking Ref: BKG-2026-0002

    Shipper:
    Suzhou Yuheng Textile Co., Ltd.
    No. 88 Textile Road, Suzhou, Jiangsu, China

    Consignee:
    SCAS FOR CONSTRUCTION AND FINISHING
    44, RD 108 Maadi, Cairo, Egypt
    Egyptian Importer Tax ID: 100-200-300

    Notify Party:
    SCAS FOR CONSTRUCTION AND FINISHING
    44, RD 108 Maadi, Cairo, Egypt

    Pre-Carriage by:
    Truck / Suzhou Inland Feeder

    Ocean Vessel: MSC ALTAIR - 2609E
    Port of Loading: Shanghai, China
    Port of Discharge: Alexandria El Dekheila, EGYPT
    Place of Delivery: 6th of October Dry Port
    Final Destination: Cairo Industrial City

    Containers & Seals:
    NZLU4212407 / Seal: NZL124852 (40' HIGH CUBE)

    Particulars:
    180 CARTONS (1800 PCS)
    ACID NO: 5281534391025810014
    COMMODITY: NON-WOVEN FABRIC HS 5602

    Gross Cargo Weight: 12,840 KGS
    Net Weight: 12,480 KGS
    Measurement: 60 CBM

    SHIPPED ON BOARD DATE: 14-OCT-2026
    PLACE AND DATE OF ISSUE: SHANGHAI, 2026-10-14
    """

    # 1. Parse raw text
    parsed = extract_draft_bl_with_ai(ref_bl_text)
    assert parsed.get("draft_bl_number") == "NBCY2609067"
    assert parsed.get("shipped_on_board_date") == "2026-10-14"
    assert parsed.get("bl_issue_date") == "2026-10-14"
    assert parsed.get("bl_issue_place") == "SHANGHAI"
    assert parsed.get("pre_carriage_by") == "Truck / Suzhou Inland Feeder"
    assert parsed.get("final_destination") == "Cairo Industrial City"
    assert parsed.get("total_gross_weight_kg") == 12840.0
    assert parsed.get("total_net_weight_kg") == 12480.0
    assert parsed.get("cbm") == 60.0
    assert parsed.get("qty_pkg") == 180

    # 2. Setup DB entities for reference shipment
    imp_file = ImportFile(
        import_file_code="IMP-2026-REF-001",
        acid_number="5281534391025810014",
        company_name="SCAS FOR CONSTRUCTION AND FINISHING",
        supplier_name="Suzhou Yuheng Textile Co., Ltd.",
        current_step_code="STEP_08_BL",
        progress_percent=60.0,
    )
    db_session.add(imp_file)
    db_session.commit()

    po = PurchaseOrder(
        po_number="YH20260901-3",
        import_file_id=imp_file.import_file_id,
        supplier_id=1,
        company_id=1,
        project_id=1,
        incoterm_id=1,
        total_amount_fob=39820.0,
        currency_id=1,
        status="Approved",
    )
    booking = ShipmentBooking(
        booking_code="BKG-2026-0002",
        booking_confirmation_no="BKG-2026-0002",
        import_file_id=imp_file.import_file_id,
        shipped_on_board_date=date(2026, 10, 14),
        status="Confirmed",
    )
    db_session.add_all([po, booking])
    db_session.commit()

    # 3. Create Draft B/L Review Session via service
    create_schema = DraftBLReviewCreate(
        import_file_id=imp_file.import_file_id,
        po_id=po.po_id,
        booking_id=booking.booking_id,
        draft_bl_number=parsed["draft_bl_number"],
        shipping_line="Mediterranean Shipping Company",
        vessel_name=parsed.get("vessel_name", "MSC ALTAIR"),
        voyage_number=parsed.get("voyage_number", "2609E"),
        booking_no=parsed.get("booking_no", "BKG-2026-0002"),
        freight_terms="Prepaid",
        stage="Stage 1: Draft Review",
        status="AUTO_COMPARISON_RUN",
        is_draft=False,
        draft_input_data=parsed,
    )

    review_session = create_draft_bl_review_service(db_session, create_schema, user="Logistics Lead")
    db_session.commit()
    db_session.refresh(review_session)

    # 4. Verify model columns were persisted correctly on DraftBLReviewSession
    assert review_session.bl_review_id is not None
    assert review_session.shipped_on_board_date == date(2026, 10, 14)
    assert review_session.bl_issue_date == date(2026, 10, 14)
    assert review_session.bl_issue_place == "SHANGHAI"
    assert review_session.pre_carriage_by == "Truck / Suzhou Inland Feeder"
    assert review_session.final_destination == "Cairo Industrial City"

    # 5. Verify resolve_on_board_date retrieves date from review session directly
    resolved_date = resolve_on_board_date(db=db_session, import_file_id=imp_file.import_file_id)
    assert resolved_date == date(2026, 10, 14)

    resolved_from_review = resolve_on_board_date(review=review_session)
    assert resolved_from_review == date(2026, 10, 14)
