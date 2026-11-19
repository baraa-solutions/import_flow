"""
Unit Tests for WP-1A: Draft B/L Number of Originals Issued
tests/unit/test_draft_bl_originals.py
"""

import pytest
from modules.import_documentation.ai_bl_parser import (
    extract_number_of_originals,
    _heuristic_multi_carrier_extractor,
)
from modules.import_documentation.model import DraftBLReviewSession
from modules.import_documentation.schemas import DraftBLReviewCreate, DraftBLReviewResponse


def test_extract_originals_word_three():
    text = "Bill of Lading Details\nNumber of original B/Ls: THREE\nPort of Loading: Shanghai"
    assert extract_number_of_originals(text) == 3


def test_extract_originals_digit_three():
    text = "Bill of Lading NBCY2609067\nNumber of original B/L: 3\nShipper: Suzhou Yuheng"
    assert extract_number_of_originals(text) == 3


def test_extract_originals_fraction_three():
    text = "Ocean Bill of Lading\nNo. of original Bs/L: 3/3\nDestination: Port Said"
    assert extract_number_of_originals(text) == 3


def test_extract_originals_paren_three():
    text = "MSC Mediterranean Shipping Company\nTotal number of original B/Ls: THREE (3)\nFreight: Prepaid"
    assert extract_number_of_originals(text) == 3


def test_extract_originals_arabic_word_and_numeral():
    text_ar_word = "بوليصة شحن بحري\nعدد بوالص الشحن الأصلية: ثلاثة\nالمستورد: سكاس"
    assert extract_number_of_originals(text_ar_word) == 3

    text_ar_num = "عدد النسخ الأصلية: ٣"
    assert extract_number_of_originals(text_ar_num) == 3


def test_extract_originals_missing_value():
    text = "Bill of Lading NBCY2609067\nPort of Loading: Qingdao\nPort of Discharge: Alexandria"
    assert extract_number_of_originals(text) is None


def test_extract_originals_garbage_text():
    text = "Number of original B/Ls: AS AGREED BY PARTIES"
    assert extract_number_of_originals(text) is None

    text_non_num = "Number of original B/Ls: ZERO"
    assert extract_number_of_originals(text_non_num) is None


def test_reference_shipment_bl_extraction():
    """
    Reference shipment:
    ACID 5281534391025810014
    B/L NBCY2609067, on-board 2026-10-14, 3 original B/Ls, freight section blank
    """
    raw_reference_bl = """
    BILL OF LADING FOR OCEAN TRANSPORT
    B/L NO: NBCY2609067
    ACID: 5281534391025810014
    SHIPPER: Suzhou Yuheng Textile Co., Ltd.
    CONSIGNEE: SCAS FOR CONSTRUCTION AND FINISHING
    EGYPTIAN IMPORTER TAX ID: 528153439
    VESSEL: EVER GIVEN V.014W
    CONTAINER: NZLU4212407 / SEAL: NZL124852 / 40'HQ
    GROSS WEIGHT: 12,840 KGS
    PACKAGES: 180 CARTONS
    NUMBER OF ORIGINAL B/Ls: THREE (3)
    FREIGHT TERMS: 
    SHIPPED ON BOARD DATE: 2026-10-14
    """
    extracted = _heuristic_multi_carrier_extractor(raw_reference_bl)
    assert extracted.get("draft_bl_number") == "NBCY2609067"
    assert extracted.get("acid_number") == "5281534391025810014"
    assert extracted.get("importer_tax_id") == "528153439"
    assert extracted.get("originals_issued") == 3


def test_draft_bl_model_originals_issued_field():
    session = DraftBLReviewSession(
        bl_review_code="BL-REV-TEST-001",
        draft_bl_number="NBCY2609067",
        originals_issued=3,
        packages_count=180,
    )
    assert session.originals_issued == 3

    # Nullable by default
    session_empty = DraftBLReviewSession(
        bl_review_code="BL-REV-TEST-002",
        draft_bl_number="NBCY2609068",
    )
    assert session_empty.originals_issued is None


def test_draft_bl_schema_originals_issued():
    create_schema = DraftBLReviewCreate(
        import_file_id=1,
        draft_bl_number="NBCY2609067",
        originals_issued=3,
    )
    assert create_schema.originals_issued == 3
    dumped = create_schema.model_dump()
    assert dumped["originals_issued"] == 3
