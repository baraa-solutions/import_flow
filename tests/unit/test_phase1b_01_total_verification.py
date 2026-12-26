"""Phase 1B-01: Strict currency-precision total verification & server-side apply guard (synthetic data only)."""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException

from modules.smart_document_upload.extractors.base_extractor import BaseExtractor
from modules.smart_document_upload.schemas import ApplyInvoiceRequest, InvoiceApplyData, SmartUploadResponse
from modules.smart_document_upload.service import apply_extracted_invoice_service


class _StubExtractor(BaseExtractor):
    def required_fields(self):
        return ["invoice_number", "total_amount"]

    def extract(self, raw_text, spatial_boxes):
        return {}


def test_283_53_diff_on_60000_is_strictly_blocked_as_mismatch():
    data = {
        "invoice_number": "SYN-INV-60000",
        "total_amount": 60000.00,
        "items": [
            {"item_code": "SYN-1", "total_price": 30000.00},
            {"item_code": "SYN-2", "total_price": 29716.47},
        ],
    }
    res = BaseExtractor.verify_items_sum_status(data)
    assert res["status"] == "mismatch"
    assert res["warning"] is not None
    assert res["warning"]["code"] == "ITEMS_TOTAL_MISMATCH"
    assert res["warning"]["difference"] == pytest.approx(283.53)
    assert res["warning"]["tolerance"] <= 0.05

    # Original values must not be auto-corrected
    assert data["total_amount"] == 60000.00
    assert BaseExtractor.evaluate_items_sum_consistency(data) is not None


def test_tiny_cent_rounding_within_precision_matches():
    data = {
        "invoice_number": "SYN-INV-ROUND",
        "total_amount": 100.01,
        "items": [
            {"item_code": "SYN-1", "total_price": 33.33},
            {"item_code": "SYN-2", "total_price": 33.33},
            {"item_code": "SYN-3", "total_price": 33.34},
        ],
    }
    res = BaseExtractor.verify_items_sum_status(data)
    assert res["status"] == "matched"
    assert res["warning"] is None


def test_unverifiable_is_distinct_from_matched():
    missing_items = BaseExtractor.verify_items_sum_status({"invoice_value": 1000.0, "items": []})
    assert missing_items["status"] == "unverifiable"
    assert missing_items["status"] != "matched"
    assert missing_items["reason"] == "missing_items"

    missing_header = BaseExtractor.verify_items_sum_status({"items": [{"total_price": 500.0}]})
    assert missing_header["status"] == "unverifiable"
    assert missing_header["reason"] == "missing_header_total"

    missing_lines = BaseExtractor.verify_items_sum_status(
        {"invoice_value": 500.0, "items": [{"item_code": "SYN-1", "description": "Valve"}]}
    )
    assert missing_lines["status"] == "unverifiable"
    assert missing_lines["reason"] == "missing_line_totals"


def test_pydantic_schemas_preserve_warning_fields():
    req = InvoiceApplyData(
        invoice_number="SYN-INV-WARN",
        invoice_value=60000.0,
        requires_review=True,
        verification_status="mismatch",
        sum_mismatch_warning={"code": "ITEMS_TOTAL_MISMATCH", "difference": 283.53},
        extraction_warnings=[{"code": "ITEMS_TOTAL_MISMATCH", "message": "Mismatch"}],
        number_format_ambiguous=True,
    )
    assert req.requires_review is True
    assert req.verification_status == "mismatch"
    assert req.sum_mismatch_warning["difference"] == 283.53
    assert len(req.extraction_warnings) == 1
    assert req.number_format_ambiguous is True

    resp = SmartUploadResponse(
        module_name="commercial-invoice",
        filename="syn.pdf",
        file_type="pdf",
        extraction_status="PARTIAL",
        requires_review=True,
        verification_status="mismatch",
        sum_mismatch_warning={"code": "ITEMS_TOTAL_MISMATCH"},
        extraction_warnings=[{"code": "ITEMS_TOTAL_MISMATCH"}],
        number_format_ambiguous=True,
    )
    assert resp.requires_review is True
    assert resp.verification_status == "mismatch"
    assert resp.number_format_ambiguous is True


def _mock_open_file():
    f = MagicMock()
    f.import_file_id = 10
    f.import_file_code = "IMP-SYN-10"
    f.status = "Active"
    f.acid_number = None
    f.incoterm_code = None
    f.port_of_loading = None
    f.port_of_discharge = None
    f.supplier_name = "Synthetic Supplier"
    f.estimated_cost_currency = "USD"
    f.invoices_data = []
    f.invoices_count = 0
    return f


def test_server_blocks_final_apply_on_283_53_mismatch_even_if_client_clears_flags():
    fake_file = _mock_open_file()
    fake_db = MagicMock()
    payload = ApplyInvoiceRequest(
        import_file_id=10,
        invoice_data=InvoiceApplyData(
            invoice_number="SYN-60K",
            invoice_value=60000.00,
            items=[
                {"item_code": "A", "total_price": 30000.00},
                {"item_code": "B", "total_price": 29716.47},
            ],
            requires_review=False,
            sum_mismatch_warning=None,
            save_as_draft=False,
        ),
    )
    with patch("modules.smart_document_upload.service.get_or_404", return_value=fake_file):
        with pytest.raises(HTTPException) as exc:
            apply_extracted_invoice_service(fake_db, payload, user="tester")
    assert exc.value.status_code == 422
    assert exc.value.detail["code"] == "SDU_EXTRACTION_REVIEW_REQUIRED"
    assert "ITEMS_TOTAL_MISMATCH" in exc.value.detail["blocking_reasons"]


def test_server_allows_draft_save_with_warnings_preserved():
    fake_file = _mock_open_file()
    fake_db = MagicMock()
    payload = ApplyInvoiceRequest(
        import_file_id=10,
        invoice_data=InvoiceApplyData(
            invoice_number="SYN-60K-DRAFT",
            invoice_value=60000.00,
            items=[
                {"item_code": "A", "total_price": 30000.00},
                {"item_code": "B", "total_price": 29716.47},
            ],
            save_as_draft=True,
        ),
    )
    with (
        patch("modules.smart_document_upload.service.get_or_404", return_value=fake_file),
        patch("modules.smart_document_upload.service.flag_modified"),
    ):
        res = apply_extracted_invoice_service(fake_db, payload, user="tester")
    assert res["applied"] is True
    saved = fake_file.invoices_data[0]
    assert saved["approval_status"] == "DRAFT"
    assert saved["verification_status"] == "mismatch"
    assert saved["requires_review"] is True
    assert saved["sum_mismatch_warning"]["difference"] == pytest.approx(283.53)
