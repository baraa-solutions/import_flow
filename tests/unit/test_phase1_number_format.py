"""Phase 1 — Item 3: Document-level EU/US number-format detection and ambiguity warning (synthetic data only)."""
import pytest

from modules.import_documentation.ai_parser_core import (
    _parse_flexible_number,
    detect_document_number_format,
)
from modules.smart_document_upload.extractors.base_extractor import BaseExtractor


class _DummyEx(BaseExtractor):
    def required_fields(self):
        return ["invoice_number"]

    def extract(self, raw_text, spatial_boxes):
        return {}


def test_detect_and_parse_eu_format():
    eu_doc = "Total net: 37.741,00 EUR  Unit: 18.602,37500  Weight: 1.262,569 KG  Qty: 2,000"
    fmt = detect_document_number_format(eu_doc)
    assert fmt == "EU"
    amb = []
    assert _parse_flexible_number("2,000", doc_format=fmt, ambiguities=amb) == pytest.approx(2.0)
    assert _parse_flexible_number("37.741,00", doc_format=fmt, ambiguities=amb) == pytest.approx(37741.0)
    assert _parse_flexible_number("1.262", doc_format=fmt, ambiguities=amb) == pytest.approx(1262.0)
    assert amb == []


def test_detect_and_parse_us_format():
    us_doc = "Total: $15,375.50  Subtotal: 10,000.00  Freight: 536.25  Qty: 2,000"
    fmt = detect_document_number_format(us_doc)
    assert fmt == "US"
    amb = []
    assert _parse_flexible_number("2,000", doc_format=fmt, ambiguities=amb) == pytest.approx(2000.0)
    assert _parse_flexible_number("15,375.50", doc_format=fmt, ambiguities=amb) == pytest.approx(15375.50)
    assert _parse_flexible_number("1.262", doc_format=fmt, ambiguities=amb) == pytest.approx(1.262)
    assert amb == []


def test_ambiguous_document_flags_warning_and_caps_confidence():
    amb_doc = "Qty: 2,000  Weight: 1.500"
    fmt = detect_document_number_format(amb_doc)
    assert fmt == "AMBIGUOUS"
    amb = []
    _parse_flexible_number("2,000", doc_format=fmt, ambiguities=amb)
    _parse_flexible_number("1.500", doc_format=fmt, ambiguities=amb)
    assert "2,000" in amb
    assert "1.500" in amb

    ex = _DummyEx()
    assert ex.compute_confidence({"invoice_number": "SYN-1", "number_format_ambiguous": True}) <= 0.75
