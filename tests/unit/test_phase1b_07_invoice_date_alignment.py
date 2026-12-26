"""Phase 1B-07: Align invoice_date key between smart upload and FOB valuation (synthetic data)."""
from __future__ import annotations

from datetime import date
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException

from modules.financial_settlement.fob_valuation_service import _resolve_invoice_date, invoice_fallback_rate
from modules.smart_document_upload.schemas import ApplyInvoiceRequest, InvoiceApplyData
from modules.smart_document_upload.service import apply_extracted_invoice_service


def test_apply_invoice_writes_both_invoice_date_and_legacy_date():
    fake_file = MagicMock()
    fake_file.import_file_id = 77
    fake_file.import_file_code = "IMP-SYN-77"
    fake_file.status = "Active"
    fake_file.acid_number = None
    fake_file.incoterm_code = None
    fake_file.port_of_loading = None
    fake_file.port_of_discharge = None
    fake_file.supplier_name = "Synthetic Supplier"
    fake_file.estimated_cost_currency = "USD"
    fake_file.invoices_data = []
    fake_file.invoices_count = 0

    payload = ApplyInvoiceRequest(
        import_file_id=77,
        invoice_data=InvoiceApplyData(
            invoice_number="SYN-DATE-1",
            invoice_date="2026-06-15",
            invoice_value=1000.0,
            items=[{"item_code": "A", "total_price": 1000.0}],
        ),
    )
    with (
        patch("modules.smart_document_upload.service.get_or_404", return_value=fake_file),
        patch("modules.smart_document_upload.service.flag_modified"),
    ):
        res = apply_extracted_invoice_service(MagicMock(), payload, user="tester")

    assert res["applied"] is True
    saved = fake_file.invoices_data[0]
    assert saved["invoice_date"] == "2026-06-15"
    assert saved["date"] == "2026-06-15"


def test_fob_reads_invoice_date_falls_back_to_date_and_rejects_conflict():
    assert _resolve_invoice_date({"invoice_date": "2026-06-15"}, "SYN-1") == date(2026, 6, 15)
    assert _resolve_invoice_date({"date": "2026-06-10"}, "SYN-1") == date(2026, 6, 10)
    assert _resolve_invoice_date({"invoice_date": "2026-06-15", "date": "2026-06-15"}, "SYN-1") == date(2026, 6, 15)

    with pytest.raises(HTTPException) as exc:
        _resolve_invoice_date({"invoice_date": "2026-06-15", "date": "2026-06-10"}, "SYN-CONFLICT")
    assert exc.value.status_code == 409
    assert exc.value.detail["code"] == "FOB_INVOICE_DATE_CONFLICT"

    fx = MagicMock()
    fx.rate.return_value = 50.0
    rate, _ = invoice_fallback_rate({"date": "2026-06-10"}, "USD", fx, item_ref="SYN-LEGACY")
    assert rate == 50.0
    fx.rate.assert_called_once_with("USD", date(2026, 6, 10), item_ref="SYN-LEGACY")
