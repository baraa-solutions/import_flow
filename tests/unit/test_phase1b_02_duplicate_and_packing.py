"""Phase 1B-02 & TASK-EXTRACT-001: Preserve duplicate lines & reject fabricated packing rows (synthetic data)."""
from __future__ import annotations

from unittest.mock import patch

from modules.smart_document_upload.extractors.purchase_order import PurchaseOrderExtractor


def test_deduplicate_preserves_duplicate_and_non_priced_rows():
    items = [
        {"item_code": "SYN-100", "quantity": 10.0, "unit_price": 50.0, "total_price": 500.0},
        {"item_code": "syn-100", "quantity": 10.0, "unit_price": 50.0, "total_price": 500.0},
        {"item_code": "SYN 100", "quantity": 5.0, "unit_price": None, "total_price": None},
    ]
    out = PurchaseOrderExtractor._deduplicate_items(items)
    assert len(out) == 3
    assert [r["item_code"] for r in out] == ["SYN-100", "SYN-100", "SYN 100"]
    assert out[2]["unit_price"] is None


def test_italian_packing_template_without_numbers_emits_no_fabricated_row():
    ex = PurchaseOrderExtractor()
    raw = "PACKING AND WEIGHT LIST\nSupplier: Synthetic Exporter SRL\nNo dimensions or totals printed."
    rows = ex._extract_packing_list_items(raw)
    assert rows == []


def test_delivery_summary_without_package_count_emits_no_fabricated_142_or_13():
    ex = PurchaseOrderExtractor()
    raw = "Volume 12.5\nWeight brutto 1200\n"
    rows = ex._extract_packing_list_items(raw)
    assert rows == []


def test_implausible_fallback_packing_rows_are_suppressed():
    ex = PurchaseOrderExtractor()
    fake_pl = {
        "packing_items": [
            {"item_code": "SYN-BAD", "qty_pcs": 202600001, "gross_weight_kg": 10.0},
            {"item_code": "SYN-ZERO", "qty_pcs": 0, "gross_weight_kg": 0, "net_weight_kg": 0, "total_cbm": 0},
        ]
    }
    with (
        patch("modules.import_documentation.ai_document_parser.extract_commercial_invoice_data", return_value={}),
        patch("modules.import_documentation.ai_document_parser.extract_packing_list_data", return_value=fake_pl),
    ):
        res = ex.extract("Supplier: Synthetic Ltd\nInvoice No: SYN-1\nCurrency: USD\n", {})
    assert res["packing_list_items"] == []
    assert res["requires_review"] is True
    assert any(w.get("code") == "FALLBACK_PACKING_ROWS_SUPPRESSED" for w in res.get("extraction_warnings", []))
