"""Phase 1 — Item 2: Fix premature newline split and suppress implausible fallback packing rows (100% synthetic)."""
import pytest

from modules.smart_document_upload.extractors.purchase_order import PurchaseOrderExtractor

SYNTHETIC_MULTI_ORDER_INVOICE = """
Invoice No SYN-INV-9001
ACID : 9999999999999999901

  Item   Product   Qty   Unit price   Net price   Customs value
   1     SYNMOD001  2    100,00       200,00      203,40
         SPEC LINE A
         04
         SYNTHETIC CHAIR MODEL ONE
         Gross weight=20,000 KG Net weight=16,000 KG
         Unit net weight=8,000 KG V=0,300 M3
         Parcels : 9000000001 9000000002
         HTS 94013900 Country of Origin France
         Item N°: 000100

   2     SYNMOD002  1    150,00       150,00      152,55
         SPEC LINE B
         04
         SYNTHETIC CHAIR MODEL TWO
         Gross weight=15,000 KG Net weight=12,000 KG
         Unit net weight=12,000 KG V=0,250 M3
         Parcels : 9000000003
         HTS 94013900 Country of Origin France
         Item N°: 000200

   3     SYNMOD003  1    250,00       250,00      254,25
         SYNTHETIC CHAIR MODEL THREE
         Gross weight=25,000 KG Net weight=21,000 KG
         Unit net weight=21,000 KG V=0,400 M3
         Parcels : 9000000004 9000000005 9000000006 9000000007
         9000000008 9000000009 9000000010 9000000011
         HTS 94013900 Country of Origin Spain
         Item N°: 000300

 Total net   600,00   610,20
 Surcharge 1.70%   10,20
 Net to pay EUR 610,20   610,20
Nb of parcel : 11  Gross weight : 60,000  Net Weight : 49,000 KG  Gross volume : 1,250 M3
"""


def test_spec_line_ending_with_digits_does_not_drop_items():
    ex = PurchaseOrderExtractor()
    res = ex.extract(SYNTHETIC_MULTI_ORDER_INVOICE, {})
    items = res["items"]
    codes = [it["item_code"] for it in items]
    assert codes == ["SYNMOD001", "SYNMOD002", "SYNMOD003"]
    assert sum(it["total_price"] for it in items) == pytest.approx(600.00)
    assert sum(it["customs_value"] for it in items) == pytest.approx(610.20)
    assert res["total_gross_weight_kg"] == pytest.approx(60.0)
    assert res["total_net_weight_kg"] == pytest.approx(49.0)
    assert res["gross_volume_cbm"] == pytest.approx(1.25)
    assert res["total_packages"] == 11


def test_no_implausible_parcel_number_rows_injected_from_fallback():
    ex = PurchaseOrderExtractor()
    res = ex.extract(SYNTHETIC_MULTI_ORDER_INVOICE, {})
    for row in res.get("packing_list_items") or []:
        assert (row.get("quantity") or 0) < 1e7
        assert (row.get("gross_weight_kg") or 0) < 1e6
        assert (row.get("net_weight_kg") or 0) < 1e6
        assert (row.get("packages_count") or 0) < 1e6
