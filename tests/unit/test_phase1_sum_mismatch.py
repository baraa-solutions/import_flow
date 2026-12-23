"""Phase 1 — Item 1: Universal line-item sum mismatch warning & confidence cap (synthetic data only)."""
from modules.smart_document_upload.extractors.base_extractor import BaseExtractor
from modules.smart_document_upload.extractors.commercial_invoice import CommercialInvoiceExtractor


class _DummyExtractor(BaseExtractor):
    def required_fields(self):
        return ["invoice_number", "total_amount"]

    def extract(self, raw_text, spatial_boxes):
        return {}


def test_sum_mismatch_emits_warning_and_caps_confidence_without_auto_correction():
    ex = _DummyExtractor()
    data = {
        "invoice_number": "SYN-INV-1001",
        "total_amount": 1000.00,
        "items": [
            {"item_code": "SYN-A", "total_price": 400.00},
            {"item_code": "SYN-B", "total_price": 300.00},
        ],
    }
    warn = BaseExtractor.evaluate_items_sum_consistency(data)
    assert warn is not None
    assert warn["code"] == "ITEMS_TOTAL_MISMATCH"
    assert warn["header_total"] == 1000.00
    assert warn["items_total"] == 700.00
    assert warn["difference"] == 300.00

    # Original extracted values MUST remain untouched (no auto-correction)
    assert data["total_amount"] == 1000.00
    assert sum(i["total_price"] for i in data["items"]) == 700.00

    data["sum_mismatch_warning"] = warn
    conf = ex.compute_confidence(data)
    assert conf <= 0.75
    assert conf < 1.0


def test_matching_items_sum_returns_no_warning_and_full_confidence():
    ex = _DummyExtractor()
    data = {
        "invoice_number": "SYN-INV-1002",
        "total_amount": 1000.00,
        "items": [
            {"item_code": "SYN-A", "total_price": 600.00},
            {"item_code": "SYN-B", "total_price": 400.00},
        ],
    }
    assert BaseExtractor.evaluate_items_sum_consistency(data) is None
    assert ex.compute_confidence(data) == 1.0


def test_matching_customs_value_sum_with_surcharge_passes():
    data = {
        "invoice_number": "SYN-INV-1003",
        "total_amount": 1017.00,
        "items": [
            {"item_code": "SYN-A", "total_price": 600.00, "customs_value": 610.20},
            {"item_code": "SYN-B", "total_price": 400.00, "customs_value": 406.80},
        ],
    }
    assert BaseExtractor.evaluate_items_sum_consistency(data) is None


def test_commercial_invoice_extractor_also_capped_on_mismatch():
    ex = CommercialInvoiceExtractor()
    data = {
        "invoice_number": "SYN-INV-1004",
        "invoice_date": "2026-01-15",
        "supplier_name": "Synthetic Exporter Ltd",
        "invoice_value": 500.00,
        "items": [{"item_code": "SYN-X", "total_price": 200.00}],
    }
    warn = BaseExtractor.evaluate_items_sum_consistency(data)
    assert warn is not None
    data["sum_mismatch_warning"] = warn
    assert ex.compute_confidence(data) < 0.80
