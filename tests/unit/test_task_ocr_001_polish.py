"""TASK-OCR-001 polish: Arabic title free of English port BiDi & no hardcoded 3600.0 demurrage fallback."""
from __future__ import annotations

from modules.smart_document_upload.extractors.customs_broker_quotation import CustomsBrokerQuotationExtractor


def test_arabic_title_uses_arabic_port_label_without_english_bidi():
    ex = CustomsBrokerQuotationExtractor()
    title = ex._extract_title("عرض مخلص 2026", "Synthetic Broker", ["Alexandria Port", "El Dekheila Port"])
    assert "Alexandria" not in title
    assert "El Dekheila" not in title
    assert "الإسكندرية والدخيلة" in title


def test_40ft_demurrage_does_not_fabricate_3600_default():
    ex = CustomsBrokerQuotationExtractor()
    res = ex.extract(
        "مكتب تخليص جمركي\nميناء الإسكندرية\nأتعاب تخليص حاوية 40 قدم: 2500 جنيه\n",
        {},
    )
    demurrage_rows = [
        item for item in res.get("expenses_catalog", [])
        if "بياتة حاويات 40 قدم" in (item.get("item_name") or "")
    ]
    for row in demurrage_rows:
        assert row.get("price") != 3600.0
        assert row.get("amount") != 3600.0
