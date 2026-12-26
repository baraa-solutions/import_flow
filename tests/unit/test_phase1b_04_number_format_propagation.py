"""Phase 1B-04: Unified EU/US number parsing & end-to-end ambiguity warning propagation (synthetic data)."""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException

from modules.smart_document_upload.extractors.cargo_shipping import CargoShippingExtractor
from modules.smart_document_upload.schemas import ApplyInvoiceRequest, InvoiceApplyData
from modules.smart_document_upload.service import (
    apply_extracted_invoice_service,
    extract_commercial_invoice_service,
)


def test_cargo_shipping_parse_float_handles_eu_and_flags_ambiguous():
    ex = CargoShippingExtractor()
    ex._doc_number_format = "EU"
    ex._ambiguous_numbers = []
    assert ex._parse_float("1.262,569") == pytest.approx(1262.569)
    assert ex._ambiguous_numbers == []

    ex._doc_number_format = "AMBIGUOUS"
    ex._ambiguous_numbers = []
    ex._parse_float("2,000")
    assert "2,000" in ex._ambiguous_numbers


def test_cargo_shipping_surfaces_ambiguous_warning_on_extract():
    ex = CargoShippingExtractor()
    fake_bl = {
        "bl_number": "SYNBL123456",
        "total_gross_weight_kg": "2,000",
    }
    with patch(
        "modules.import_documentation.ai_document_parser._heuristic_multi_carrier_extractor",
        return_value=fake_bl,
    ):
        res = ex.extract("B/L No: SYNBL123456\nGross Weight: 2,000\n", {})
    assert res["number_format_ambiguous"] is True
    assert res["requires_review"] is True
    assert "2,000" in res["ambiguous_numbers"]
    assert any(w.get("code") == "NUMBER_FORMAT_AMBIGUOUS" for w in res.get("extraction_warnings", []))


def test_commercial_invoice_service_propagates_ambiguity_and_blocks_apply():
    raw = (
        "Invoice No: SYN-AMB-200\n"
        "Currency: USD\n"
        "Total Amount: 2,000\n"
        "Item Code: SYN-1\n"
        "Qty: 2,000\n"
        "Unit Price: 1\n"
        "Total Price: 2,000\n"
    )
    res = extract_commercial_invoice_service(filename="amb.txt", raw_text=raw)
    assert res["requires_review"] is True
    assert res["number_format_ambiguous"] is True
    assert any(w.get("code") == "NUMBER_FORMAT_AMBIGUOUS" for w in res["extraction_warnings"])

    fake_file = MagicMock()
    fake_file.import_file_id = 5
    fake_file.import_file_code = "IMP-SYN-5"
    fake_file.status = "Active"
    fake_file.acid_number = None
    fake_file.incoterm_code = None
    fake_file.port_of_loading = None
    fake_file.port_of_discharge = None
    fake_file.supplier_name = "Synthetic Co"
    fake_file.estimated_cost_currency = "USD"
    fake_file.invoices_data = []
    fake_file.invoices_count = 0

    payload = ApplyInvoiceRequest(
        import_file_id=5,
        invoice_data=InvoiceApplyData(
            invoice_number="SYN-AMB-200",
            invoice_value=2000.0,
            items=[{"item_code": "SYN-1", "total_price": 2000.0}],
            number_format_ambiguous=True,
            requires_review=True,
            extraction_warnings=res["extraction_warnings"],
        ),
    )
    with patch("modules.smart_document_upload.service.get_or_404", return_value=fake_file):
        with pytest.raises(HTTPException) as exc:
            apply_extracted_invoice_service(MagicMock(), payload, user="tester")
    assert exc.value.status_code == 422
    assert "NUMBER_FORMAT_AMBIGUOUS" in exc.value.detail["blocking_reasons"]
