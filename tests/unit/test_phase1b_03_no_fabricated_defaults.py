"""Phase 1B-03: Remove fabricated defaults in commercial invoice fallback line extraction (synthetic data)."""
from __future__ import annotations

from modules.smart_document_upload.extractors.commercial_invoice import CommercialInvoiceExtractor


def test_fallback_labeled_item_does_not_fabricate_description_or_uom():
    ex = CommercialInvoiceExtractor()
    raw = "Item Code: SYN-900\nQty: 5\nUnit Price: 12.50\nTotal Price: 62.50\n"
    items = ex._fallback_extract_line_items(raw, doc_format="US")
    assert len(items) == 1
    assert items[0]["item_code"] == "SYN-900"
    assert items[0]["description"] is None
    assert items[0]["unit_of_measure"] is None


def test_fallback_respects_european_number_format():
    ex = CommercialInvoiceExtractor()
    amb: list[str] = []
    raw = "Item Code: SYN-EU\nQty: 2,000\nUnit Price: 1.500,50\nTotal Price: 3.001,00\n"
    items = ex._fallback_extract_line_items(raw, doc_format="EU", ambiguities=amb)
    assert len(items) == 1
    assert items[0]["quantity"] == 2.0
    assert items[0]["unit_price"] == 1500.50
    assert items[0]["total_price"] == 3001.00
    assert amb == []


def test_fallback_flags_ambiguous_2_000_without_guessing():
    ex = CommercialInvoiceExtractor()
    amb: list[str] = []
    raw = "Item Code: SYN-AMB\nQty: 2,000\nUnit Price: 10\nTotal Price: 20\n"
    items = ex._fallback_extract_line_items(raw, doc_format="AMBIGUOUS", ambiguities=amb)
    assert len(items) == 1
    assert "2,000" in amb
