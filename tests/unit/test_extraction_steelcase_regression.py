"""Regression tests for the Steelcase-style multi-order invoice extraction (SIM-H findings).

The fixture is sanitized text exactly as produced by extract_text_and_boxes_from_uploaded_file
(the text the extractor receives in production).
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
EXPECTED_NET_KG = 3720.827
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


def test_total_cbm_uses_european_decimal(result):
    assert result["gross_volume_cbm"] == pytest.approx(EXPECTED_CBM)


def test_total_gross_and_net_weight_from_footer(result):
    assert result["total_gross_weight_kg"] == pytest.approx(EXPECTED_GROSS_KG)
    assert result["total_net_weight_kg"] == pytest.approx(EXPECTED_NET_KG)


def test_total_packages_from_footer(result):
    assert result["total_packages"] == EXPECTED_PACKAGES


def test_parcel_numbers_are_not_read_as_weights_or_volume(result):
    for it in result["items"]:
        assert (it.get("gross_weight_kg") or 0) <= EXPECTED_GROSS_KG, it["item_code"]
        assert (it.get("cbm") or 0) <= EXPECTED_CBM, it["item_code"]
