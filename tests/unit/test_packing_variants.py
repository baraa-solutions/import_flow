"""
Unit Tests for WP-4G: Packing List Color/Variant Breakdown
tests/unit/test_packing_variants.py
"""

import pytest
from modules.import_documentation.packing_variants_service import (
    validate_variant_sums,
    extract_variant_rows_from_text,
)
from modules.smart_document_upload.extractors.packing_list import PackingListExtractor


def test_reference_shipment_11_colors_sum_pass():
    """
    Reference shipment 12mm acoustic panels line:
    140 cartons, 1,400 pcs.
    11 color rows:
      YH-808 10/100, YH-658 10/100, YH-815 10/100, YH-833 10/100, YH-647 10/100,
      YH-810 20/200, YH-656 20/200, YH-657 20/200, YH-646 10/100, YH-605 10/100, YH-628 10/100
      Total = 140 cartons / 1,400 pcs.
    """
    parent_item = {
        "item_code": "PET Acoustic Panels 12mm",
        "qty_pkg": 140,
        "qty_pcs": 1400,
    }

    variants = [
        {"variant_code": "YH-808", "cartons": 10, "pcs": 100},
        {"variant_code": "YH-658", "cartons": 10, "pcs": 100},
        {"variant_code": "YH-815", "cartons": 10, "pcs": 100},
        {"variant_code": "YH-833", "cartons": 10, "pcs": 100},
        {"variant_code": "YH-647", "cartons": 10, "pcs": 100},
        {"variant_code": "YH-810", "cartons": 20, "pcs": 200},
        {"variant_code": "YH-656", "cartons": 20, "pcs": 200},
        {"variant_code": "YH-657", "cartons": 20, "pcs": 200},
        {"variant_code": "YH-646", "cartons": 10, "pcs": 100},
        {"variant_code": "YH-605", "cartons": 10, "pcs": 100},
        {"variant_code": "YH-628", "cartons": 10, "pcs": 100},
    ]

    finding = validate_variant_sums(parent_item, variants)
    assert finding is None, f"Expected no discrepancy, but got: {finding}"


def test_variant_sum_mismatch_warning():
    """
    When one color row changes to 15 cartons (145 cartons total vs 140 on parent),
    must return PL_VARIANT_SUM_MISMATCH with WARNING severity.
    """
    parent_item = {
        "item_code": "PET Acoustic Panels 12mm",
        "qty_pkg": 140,
        "qty_pcs": 1400,
    }

    # First variant modified from 10 to 15 cartons
    variants = [
        {"variant_code": "YH-808", "cartons": 15, "pcs": 100},
        {"variant_code": "YH-658", "cartons": 10, "pcs": 100},
        {"variant_code": "YH-815", "cartons": 10, "pcs": 100},
        {"variant_code": "YH-833", "cartons": 10, "pcs": 100},
        {"variant_code": "YH-647", "cartons": 10, "pcs": 100},
        {"variant_code": "YH-810", "cartons": 20, "pcs": 200},
        {"variant_code": "YH-656", "cartons": 20, "pcs": 200},
        {"variant_code": "YH-657", "cartons": 20, "pcs": 200},
        {"variant_code": "YH-646", "cartons": 10, "pcs": 100},
        {"variant_code": "YH-605", "cartons": 10, "pcs": 100},
        {"variant_code": "YH-628", "cartons": 10, "pcs": 100},
    ]

    finding = validate_variant_sums(parent_item, variants)
    assert finding is not None
    assert finding["code"] == "PL_VARIANT_SUM_MISMATCH"
    assert finding["severity"] == "WARNING"
    assert finding["variants_cartons"] == 145.0
    assert finding["parent_cartons"] == 140.0
    assert "145" in finding["message_en"]
    assert "140" in finding["message_en"]


def test_item_with_no_variants():
    """An item with no variants should never produce any finding."""
    parent_item = {
        "item_code": "Standard Line",
        "qty_pkg": 50,
        "qty_pcs": 500,
    }
    assert validate_variant_sums(parent_item, []) is None
    assert validate_variant_sums(parent_item, None) is None


def test_extractor_parses_color_rows():
    """PackingListExtractor parses color breakdown beneath line item."""
    raw_ocr = """
SUZHOU YUHENG TEXTILE CO., LTD.
PACKING LIST
ACID: 5281534391025810014
TAX ID: 528153439
CONSIGNEE: SCAS FOR CONSTRUCTION AND FINISHING

Marks&Nos. Description Quantity(PCS) CTNS N.W(KGS) G.W(KGS) MEAS(CBM)
PET Acoustic Panels Thickness:12mm Size:1220*2840mm
Color numbers
YH-808 10 100
YH-658 10 100
YH-815 10 100
TOTAL: 30 300 2100 2200 12.5
TOTAL PACKAGES: 30
TOTAL GROSS WEIGHT: 2200
"""
    extractor = PackingListExtractor()
    extracted = extractor.extract(raw_ocr, {})

    assert len(extracted["items"]) >= 1
    item = extracted["items"][0]
    assert "variants" in item
    variants = item["variants"]
    assert len(variants) == 3
    assert variants[0]["variant_code"] == "YH-808"
    assert variants[0]["cartons"] == 10.0
    assert variants[0]["pcs"] == 100.0
