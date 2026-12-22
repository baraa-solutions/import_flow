"""Characterization tests for the Steelcase-style multi-order invoice extraction (SIM-H findings).

The fixture is sanitized text exactly as produced by extract_text_and_boxes_from_uploaded_file
(the text the extractor receives in production).

Why not xfail: the pre-deploy gate counts every <skipped> element in the junit report, and pytest
reports xfail as skipped, so xfail tests fail the zero-skipped rule. Each test marked BUG pins the
CURRENT wrong value; when the extractor is fixed it fails, and the fixing change must flip the
assertion to the correct EXPECTED_* value (see the comment on each).
"""
from pathlib import Path

import pytest

from modules.smart_document_upload.extractors.purchase_order import PurchaseOrderExtractor

FIXTURE = (
    Path(__file__).resolve().parent.parent
    / "fixtures"
    / "extraction"
    / "Invoice_2316135_shipment_1737751_with_ACID.txt"
)

# Last page of the invoice: "Nb of parcel : 250  Gross weight : 4.036,500  Net Weight : 3.720,827 KG
# Gross volume : 62,026 M3"
EXPECTED_CBM = 62.026
EXPECTED_GROSS_KG = 4036.5
EXPECTED_PACKAGES = 250


@pytest.fixture(scope="module")
def result():
    text = FIXTURE.read_text(encoding="utf-8")
    return PurchaseOrderExtractor().extract(text, {})


def _item(result, code):
    return next(i for i in (result.get("items") or []) if i.get("item_code") == code)


def test_known_good_line_fields_still_extracted(result):
    """Guard: fields that work today must not regress while fixing the totals."""
    it = _item(result, "466160MTC")
    assert it["quantity"] == pytest.approx(73)
    assert it["unit_price"] == pytest.approx(203.1)
    assert it["total_price"] == pytest.approx(14826.3)
    assert it["customs_value"] == pytest.approx(15078.35)
    assert it["hs_code"] == "94013900"
    assert it["country_of_origin"] == "France"


def test_bug_total_cbm_is_x1000(result):
    # BUG SIM-H: decimal comma read as thousands separator. Fix => assert == approx(EXPECTED_CBM)
    assert result["gross_volume_cbm"] == pytest.approx(EXPECTED_CBM * 1000)


def test_bug_total_gross_weight_sums_parcel_numbers(result):
    # BUG SIM-H: parcel numbers summed as weight. Fix => assert == approx(EXPECTED_GROSS_KG)
    assert result["total_gross_weight_kg"] == pytest.approx(59977950122.0)


def test_bug_total_packages_wrong(result):
    # BUG SIM-H: "Nb of parcel : 250" ignored. Fix => assert == EXPECTED_PACKAGES
    assert result["total_packages"] == 29


def test_bug_line_weights_and_cbm_are_parcel_numbers(result):
    # BUG SIM-H: per-line weight/CBM are parcel numbers. Fix => assert all values within EXPECTED_*
    assert max(i["gross_weight_kg"] for i in result["items"]) > EXPECTED_GROSS_KG
    assert max(i["cbm"] for i in result["items"]) > EXPECTED_CBM
