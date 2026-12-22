"""Phase 1 — Item 6: Non-preferential origin warning & synthetic 1-item/7-color/dual-unit scanned-PDF test (100% synthetic)."""
import pytest

from modules.import_documentation.packing_variants_service import (
    extract_variant_rows_from_text,
    validate_variant_sums,
)
from modules.smart_document_upload.extractors.purchase_order import PurchaseOrderExtractor
from modules.smart_document_upload.service import parse_raw_text_directly


SYNTHETIC_MIXED_ORIGIN_INVOICE = """
Invoice No SYN-INV-7701
ACID : 9999999999999999902
The exporter declares that, except where otherwise clearly indicated, these products are of EU preferential origin.

  Item   Product   Qty   Unit price   Net price   Customs value
   1     SYNPF001   5    100,00       500,00      500,00
         SYNTHETIC PREFERENTIAL ITEM
         Gross weight=50,000 KG Net weight=45,000 KG
         Unit net weight=9,000 KG V=0,500 M3
         HTS 94013900 Country of Origin France
         Item N°: 000100

   2     SYNNP002   1    200,00       200,00      203,40
         SYNTHETIC NON-PREFERENTIAL ITEM
         Non preferential origin
         Gross weight=20,000 KG Net weight=18,000 KG
         Unit net weight=18,000 KG V=0,250 M3
         HTS 94013900 Country of Origin France
         Item N°: 000200

 Total net   700,00   703,40
 Surcharge 1.70%   3,40
 Net to pay EUR 703,40   703,40
Nb of parcel : 6  Gross weight : 70,000  Net Weight : 63,000 KG  Gross volume : 0,750 M3
"""

# Synthetic OCR text simulating a scanned PDF packing list with 1 item, 7 colors, and dual units (carton + piece)
SYNTHETIC_SCANNED_7_COLOR_OCR = """
PACKING LIST
Packing List No: SYN-PL-700
Item: SYN-FABRIC-01  Woven Textile Panel
Color Numbers:
COL-101 10 100 140.0 146.0 0.90
COL-102 10 100 140.0 146.0 0.90
COL-103 12 120 168.0 175.2 1.08
COL-104 8 80 112.0 116.8 0.72
COL-105 10 100 140.0 146.0 0.90
COL-106 10 100 140.0 146.0 0.90
COL-107 12 120 168.0 175.2 1.08
TOTAL 72 Cartons 720 Pcs
"""


def test_non_preferential_origin_flags_line_blocks_exemption_and_caps_confidence(db_session):
    ex = PurchaseOrderExtractor()
    extracted = ex.extract(SYNTHETIC_MIXED_ORIGIN_INVOICE, {})

    assert extracted["has_non_preferential_origin"] is True
    assert extracted["preferential_exemption_blocked"] is True
    assert extracted["requires_review"] is True
    assert extracted["non_preferential_origin_warning"]["code"] == "NON_PREFERENTIAL_ORIGIN_DETECTED"
    assert "SYNNP002" in extracted["non_preferential_origin_warning"]["line_codes"]

    by_code = {it["item_code"]: it for it in extracted["items"]}
    assert by_code["SYNNP002"]["non_preferential_origin"] is True
    assert by_code["SYNNP002"]["is_preferential_eligible"] is False
    assert by_code["SYNPF001"].get("non_preferential_origin") is not True

    assert ex.compute_confidence(extracted) <= 0.75

    api_res = parse_raw_text_directly(db_session, "purchase-order", SYNTHETIC_MIXED_ORIGIN_INVOICE, save_session=False)
    assert api_res["confidence_score"] < 0.80
    assert api_res["extraction_status"] != "SUCCESS"


def test_synthetic_scanned_pdf_1_item_7_colors_dual_units_carton_and_pcs():
    variants = extract_variant_rows_from_text(SYNTHETIC_SCANNED_7_COLOR_OCR)
    assert len(variants) == 7
    assert [v["variant_code"] for v in variants] == [
        "COL-101", "COL-102", "COL-103", "COL-104", "COL-105", "COL-106", "COL-107",
    ]
    total_cartons = sum(v["cartons"] for v in variants)
    total_pcs = sum(v["pcs"] for v in variants)
    assert total_cartons == pytest.approx(72.0)
    assert total_pcs == pytest.approx(720.0)

    # Validate variant sums reconcile cleanly against dual-unit parent totals
    assert sum(v["net_weight_kg"] for v in variants) == pytest.approx(1008.0)
    assert sum(v["gross_weight_kg"] for v in variants) == pytest.approx(1051.2)
    assert sum(v["cbm"] for v in variants) == pytest.approx(6.48)

    parent_item = {"item_code": "SYN-FABRIC-01", "qty_pkg": 72, "qty_pcs": 720}
    assert validate_variant_sums(parent_item, variants) is None

    mismatch = validate_variant_sums({"item_code": "SYN-FABRIC-01", "qty_pkg": 70, "qty_pcs": 720}, variants)
    assert mismatch is not None
    assert mismatch["code"] == "PL_VARIANT_SUM_MISMATCH"
    assert mismatch["severity"] == "WARNING"
