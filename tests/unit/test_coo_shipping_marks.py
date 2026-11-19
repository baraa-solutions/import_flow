"""
Unit Tests for WP-4C: COO Shipping Marks (N/M vs B/L Marks)
tests/unit/test_coo_shipping_marks.py
"""

import pytest

from modules.import_documentation.certificate_review_service import (
    normalize_shipping_marks,
    check_coo_bl_marks,
)
from modules.import_documentation.ai_certificate_parser import extract_coo_china_ccpit_text


def test_nm_on_both_passes():
    """When both COO and B/L have N/M (or equivalent), passes with no finding."""
    assert check_coo_bl_marks("N/M", "N/M") is None
    assert check_coo_bl_marks("NM", "NO MARKS") is None
    assert check_coo_bl_marks("N / M", "n/m") is None
    assert check_coo_bl_marks(None, "N/M") is None
    assert check_coo_bl_marks("N/M", None) is None


def test_one_side_nm_one_side_real_passes():
    """
    Per business decision / requirements:
    Compare with B/L marks ONLY when BOTH are real marks (not N/M).
    If either is N/M, no discrepancy is raised.
    """
    assert check_coo_bl_marks("N/M", "SCAS / CAIRO / 1-180") is None
    assert check_coo_bl_marks("SCAS / CAIRO / 1-180", "N/M") is None
    assert check_coo_bl_marks("NO MARKS", "NZLU4212407") is None


def test_real_marks_equal_passes():
    """When both are real marks and identical, passes."""
    coo_m = "SCAS / CAIRO / EGYPT / CTNS 1-180"
    bl_m = "scas / cairo / egypt / ctns 1-180"
    assert check_coo_bl_marks(coo_m, bl_m) is None


def test_real_marks_differ_warning():
    """When both are real marks but differ, raises COO_BL_MARKS_MISMATCH (WARNING)."""
    coo_m = "SCAS / CAIRO / EGYPT / 1-180"
    bl_m = "SUZHOU YUHENG / ALEXANDRIA / 1-180"
    finding = check_coo_bl_marks(coo_m, bl_m)

    assert finding is not None
    assert finding["code"] == "COO_BL_MARKS_MISMATCH"
    assert finding["severity"] == "WARNING"
    assert finding["coo_marks"] == coo_m
    assert finding["bl_marks"] == bl_m
    assert "SCAS" in finding["message_en"]
    assert "SUZHOU" in finding["message_en"]


def test_reference_shipment_coo_marks_nm():
    """
    Reference shipment COO 26C314120383/00002:
    marks: N/M.
    B/L: freight section blank, marks N/M or absent.
    Passes without discrepancy.
    """
    coo_raw = """
CERTIFICATE OF ORIGIN
1. Exporter: Suzhou Yuheng Textile Co., Ltd.
2. Consignee: SCAS FOR CONSTRUCTION AND FINISHING
6. Marks and numbers: N/M
7. Number and kind of packages; description of goods: PET Acoustic Panels
8. H.S. Code: 5602.29
9. Quantity: 180 CARTONS
10. Gross weight: 12840 KGS
11. Invoice No. and date: YH20260901-3  SEP.01,2026
"""
    extracted = extract_coo_china_ccpit_text(coo_raw)
    assert extracted["marks_and_numbers"] == "N/M"

    # Against B/L marks (N/M)
    finding = check_coo_bl_marks(extracted["marks_and_numbers"], "N/M")
    assert finding is None


def test_normalizer_variations():
    """Checks normalizer handles variants of no-marks."""
    assert normalize_shipping_marks("N/M") is None
    assert normalize_shipping_marks("N / M") is None
    assert normalize_shipping_marks("n/m") is None
    assert normalize_shipping_marks("NO MARKS") is None
    assert normalize_shipping_marks("no mark") is None
    assert normalize_shipping_marks("NONE") is None
    assert normalize_shipping_marks("NIL") is None
    assert normalize_shipping_marks("   ") is None
    assert normalize_shipping_marks(None) is None
    assert normalize_shipping_marks("SCAS-001") == "SCAS-001"
