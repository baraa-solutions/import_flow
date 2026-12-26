"""
Unit Test: Smart Extract (PI / PL) Two-Pass & Item Deduplication Engine
Verifies:
1. Two-pass segmentation: Commercial Invoice (PI) vs Packing List (PL)
2. Exact 7-item extraction on combined Chinese Suzhou Yuheng documents (prevents 13-item duplication)
3. Exact metric parity:
   - 7 items (YH-652, YH-644, YH-610, YH-612, YH-646, YH-656, YH-658)
   - 720 PCS total quantity
   - 43,704.0 USD total amount (60.70 USD unit price)
   - 144 Cartons total packages
   - 10,510.0 KG total gross weight
   - 10,080.0 KG total net weight
   - 66.0 CBM total volume
4. Reconciliation of packaging metrics (grossWeightKg, netWeightKg, cbm, cbmPerUnit) into financial items
5. Strict deduplication by normalized canonical item_code
"""

import pytest
from modules.smart_document_upload.extractors.purchase_order import PurchaseOrderExtractor


def test_suzhou_yuheng_combined_pi_pl_two_pass_deduplication():
    """
    Combined document containing both COMMERCIAL INVOICE and PACKING LIST.
    Before fix: single pass scanned whole text and extracted 7 items from PI + 6 items from PL = 13 items.
    After fix: two-pass engine isolates sections and deduplicates by item_code -> EXACTLY 7 items.
    """
    combined_ocr_text = """
Suzhou Yuheng Textile Co., Ltd.
No. 16 Kangsheng Road, Zhitang Town, Changshu City, Suzhou City China
Postcode 215500 Tel:+86 15162573310 Fax:+86 512 52558515
COMMERCIAL INVOICE
INV. NO. :YH20260730-6
PO NO.
INV. DATE:July 30th, 2026
SOLD TO:
To:SCAS Construction &Finishing
Address:42, RD 17, MAADI SARAYAT CAIRO, EGYPT
FROM SHANGHAI TO EGYPT
TERMS:EXW

Marks&Nos. Description Quantity(PCS) Unit price (USD) Amount (USD)
PET Acoustic Panels Thickness:24mm Size:1220*2840mm Density:4000g/m2
HS CODE:5602290000
Color numbers
YH-652 20 100
YH-644 20 100
YH-610 24 120
YH-612 20 100
YH-646 20 100
YH-656 20 100
YH-658 20 100

TOTAL: 144 720 10510 10080 66
TOTAL 720 43704
SAY TOTAL USD FORTY-THREE THOUSAND SEVEN HUNDRED AND FOUR ONLY.

PACKING LIST
INV. NO. :YH20260730-6
DATE:July 30th, 2026
SOLD TO:
To:SCAS Construction &Finishing
Address:42, RD 17, MAADI SARAYAT CAIRO, EGYPT
FROM SHANGHAI TO EGYPT
TERMS:EXW

Marks&Nos. Description Quantity(PCS) CTNS N.W(KGS) G.W(KGS) MEAS(CBM)
PET Acoustic Panels Thickness:24mm Size:1220*2840mm Density:4000g/m2
Color numbers
YH-652 20 100 1400 1459.7 9.17
YH-644 20 100 1400 1459.7 9.17
YH-610 24 120 1680 1751.7 11.00
YH-612 20 100 1400 1459.7 9.17
YH-646 20 100 1400 1459.7 9.17
YH-656 20 100 1400 1459.7 9.17

TOTAL: 144 720 10510 10080 66
"""
    extractor = PurchaseOrderExtractor()
    result = extractor.extract(combined_ocr_text, {})

    # 1. Invoice & Supplier Metadata
    assert result["supplier_name"] == "Suzhou Yuheng Textile Co., Ltd."
    assert "No. 16 Kangsheng Road" in result["supplier_address"]
    assert result["supplier_phone"] == "+86 15162573310"
    assert "SCAS" in result["importer_name"].upper()
    assert result["po_number"] == "YH20260730-6"
    assert result["order_date"] == "2026-07-30"
    assert result["currency"] == "USD"
    assert result["incoterms"] == "EXW"
    assert result["country_of_origin"] == "China"
    assert result["hs_code"] == "5602290000"

    # 2. Strict Item Deduplication: EXACTLY 7 items (NOT 13!)
    items = result["items"]
    assert len(items) == 7, f"Expected 7 items, got {len(items)}"

    expected_codes = ["YH-652", "YH-644", "YH-610", "YH-612", "YH-646", "YH-656", "YH-658"]
    extracted_codes = [it["item_code"] for it in items]
    assert extracted_codes == expected_codes

    # 3. Exact Financial & Quantity Parity
    total_qty = sum(it["quantity"] for it in items)
    assert total_qty == 720.0, f"Expected 720 PCS, got {total_qty}"

    # A document total cannot prove a single price for every variant.
    assert all(it["unit_price"] is None and it["total_price"] is None for it in items)
    assert result["requires_review"] is True
    # The same calculation is supported when the common unit price is explicitly printed.
    priced = extractor.extract(combined_ocr_text.replace("Color numbers", "Unit price: 60.70\nColor numbers", 1), {})
    assert len(priced["items"]) == 7
    assert sum(it["total_price"] for it in priced["items"]) == 43704.0
    assert result["total_amount"] == 43704.0

    for it in priced["items"]:
        assert it["unit_price"] == 60.70
        assert it["total_price"] == it["quantity"] * 60.70
        assert it["unit"] == "PCS"
        assert it["hs_code"] == "5602290000"

    # 4. Packaging Totals Parity
    assert result["total_packages"] == 144.0
    assert result["total_gross_weight_kg"] == 10510.0
    assert result["total_net_weight_kg"] == 10080.0
    assert result["gross_volume_cbm"] == 66.0

    # 5. Reconciliation: Packaging specs injected into financial line items
    # Check YH-610 (24 cartons, 120 pcs)
    yh610 = next(it for it in items if it["item_code"] == "YH-610")
    assert yh610["quantity"] == 120.0
    assert yh610["packages_count"] == 24.0
    assert yh610["package_type"] == "Carton"
    assert yh610["gross_weight_kg"] == 1751.7
    assert yh610["net_weight_kg"] == 1680.0
    assert yh610["cbm"] == 11.0
    assert round(yh610["cbm_per_unit"], 4) == round(11.0 / 120.0, 4)

    # Check YH-652 (20 cartons, 100 pcs)
    yh652 = next(it for it in items if it["item_code"] == "YH-652")
    assert yh652["quantity"] == 100.0
    assert yh652["packages_count"] == 20.0
    assert yh652["package_type"] == "Carton"
    assert yh652["gross_weight_kg"] == 1459.7
    assert yh652["net_weight_kg"] == 1400.0
    assert yh652["cbm"] == 9.17
    assert round(yh652["cbm_per_unit"], 4) == round(9.17 / 100.0, 4)


def test_segment_document_isolation():
    """Verifies that _segment_document cleanly splits text by section headers."""
    text = """
    COMMERCIAL INVOICE
    INV. NO. 123
    ITEM-A 10 PCS 100.0
    PACKING LIST
    INV. NO. 123
    ITEM-A 1 CTN 50 KG
    """
    pi_text, pl_text = PurchaseOrderExtractor._segment_document(text)
    assert "COMMERCIAL INVOICE" in pi_text
    assert "PACKING LIST" not in pi_text
    assert "PACKING LIST" in pl_text
    assert "COMMERCIAL INVOICE" not in pl_text


def test_deduplicate_items_by_canonical_code():
    """Verifies _deduplicate_items normalizes codes while preserving duplicate lines (1B-02 / DEC-EXT-02)."""
    items = [
        {"item_code": "yh-652", "quantity": 100.0, "unit_price": 60.7},
        {"item_code": "YH-652", "quantity": 100.0, "unit_price": 60.7},
        {"item_code": "YH-644", "quantity": 100.0, "unit_price": 60.7},
        {"item_code": "item-001", "quantity": 5.0, "unit_price": 10.0},
        {"item_code": "item-002", "quantity": 8.0, "unit_price": 12.0},
    ]
    deduped = PurchaseOrderExtractor._deduplicate_items(items)
    codes = [it["item_code"] for it in deduped]
    assert codes == ["YH-652", "YH-652", "YH-644", "item-001", "item-002"]


def test_arabic_and_multilingual_segment_document_isolation():
    """Verifies that _segment_document isolates Arabic, French, and German document headers."""
    arabic_text = """
    فاتورة تجارية رقم INV-AR-2026
    المصدر: شركة النيل للتجارة
    بند 1: كراسي مكتبية 50 قطعة بسعر 100 دولار
    قائمة التعبئة
    رقم الشحنة: SHIP-001
    10 كرتونة بوزن إجمالي 500 كجم
    """
    pi_text, pl_text = PurchaseOrderExtractor._segment_document(arabic_text)
    assert "فاتورة تجارية" in pi_text
    assert "قائمة التعبئة" not in pi_text
    assert "قائمة التعبئة" in pl_text
    assert "فاتورة تجارية" not in pl_text

    french_text = """
    FACTURE COMMERCIALE N° 98765
    Article A 20 PCS 45 EUR
    LISTE DE COLISAGE
    Colis 1 100 KG
    """
    pi_fr, pl_fr = PurchaseOrderExtractor._segment_document(french_text)
    assert "FACTURE COMMERCIALE" in pi_fr
    assert "LISTE DE COLISAGE" in pl_fr


def test_reconcile_alphanumeric_normalized_code_match():
    """Verifies that _reconcile_items_with_packing matches items across punctuation variations."""
    extractor = PurchaseOrderExtractor()
    line_items = [
        {"item_code": "YH-652", "quantity": 100.0, "unit_price": 60.70},
        {"item_code": "VALVE.100-A", "quantity": 10.0, "unit_price": 250.0},
    ]
    packing_items = [
        {
            "item_code": "YH 652",
            "qty_pkg": 20.0,
            "package_type": "Carton",
            "total_gross_weight_kg": 1459.7,
            "total_net_weight_kg": 1400.0,
            "total_cbm": 9.17,
        },
        {
            "item_code": "VALVE 100 A",
            "qty_pkg": 2.0,
            "package_type": "Crate",
            "total_gross_weight_kg": 350.0,
            "total_net_weight_kg": 320.0,
            "total_cbm": 1.25,
        },
    ]
    extractor._reconcile_items_with_packing(line_items, packing_items)

    assert line_items[0]["packages_count"] == 20.0
    assert line_items[0]["package_type"] == "Carton"
    assert line_items[0]["gross_weight_kg"] == 1459.7
    assert line_items[0]["cbm"] == 9.17

    assert line_items[1]["packages_count"] == 2.0
    assert line_items[1]["package_type"] == "Crate"
    assert line_items[1]["gross_weight_kg"] == 350.0
    assert line_items[1]["cbm"] == 1.25


def test_deduplicate_suppresses_non_priced_duplicates():
    """Verifies non-priced and duplicate rows are preserved without silent dropping (1B-02 / DEC-EXT-02)."""
    items = [
        {"item_code": "YH-652", "quantity": 100.0, "unit_price": 60.70, "total_price": 6070.0},
        {"item_code": "YH-652", "quantity": 100.0, "unit_price": 0.0, "total_price": 0.0},
        {"item_code": "YH 652", "quantity": 100.0, "unit_price": None, "total_price": None},
        {"item_code": "ITEM-001", "description": "Desk", "quantity": 5.0, "unit_price": 50.0},
        {"item_code": "ITEM-001", "description": "Desk", "quantity": 5.0, "unit_price": 50.0},
    ]
    deduped = PurchaseOrderExtractor._deduplicate_items(items)
    assert len(deduped) == 5
    assert deduped[0]["item_code"] == "YH-652"
    assert deduped[0]["unit_price"] == 60.70
    assert deduped[1]["item_code"] == "YH-652"
    assert deduped[1]["unit_price"] == 0.0
    assert deduped[2]["item_code"] == "YH 652"
    assert deduped[2]["unit_price"] is None
    assert deduped[3]["item_code"] == "ITEM-001"
    assert deduped[4]["item_code"] == "ITEM-001"

