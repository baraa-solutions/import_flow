"""
Unit Tests for WP-1D: EXW Freight Rules and Accrual Sync
tests/unit/test_exw_freight_accrual.py
"""

from unittest.mock import MagicMock
import pytest

from modules.smart_document_upload.exw_freight_rules import check_blank_freight
from modules.financial_settlement.exw_freight_accrual import (
    resolve_awarded_freight_estimate,
    has_actual_freight_invoice,
    sync_exw_freight_accrual,
)


def test_check_blank_freight_exw_blank_emits_warning():
    """EXW with blank freight and no invoice -> emits XCHK_EXW_FREIGHT_BLANK warning."""
    finding = check_blank_freight(incoterm="EXW", freight_term="", has_freight_invoice=False)
    assert finding is not None
    assert finding["code"] == "XCHK_EXW_FREIGHT_BLANK"
    assert finding["severity"] == "warning"
    assert "EXW" in finding["message_en"]
    assert "EXW" in finding["message_ar"]


def test_check_blank_freight_exw_with_actual_invoice_silent():
    """EXW with blank freight but actual invoice exists -> passes silently."""
    finding = check_blank_freight(incoterm="EXW", freight_term="", has_freight_invoice=True)
    assert finding is None


def test_check_blank_freight_exw_collect_silent():
    """EXW with explicit COLLECT -> compliant, passes silently."""
    finding = check_blank_freight(incoterm="EXW", freight_term="FREIGHT COLLECT", has_freight_invoice=False)
    assert finding is None


def test_check_blank_freight_cif_blank_silent():
    """CIF with blank freight -> buyer does not pay freight, passes silently."""
    finding = check_blank_freight(incoterm="CIF", freight_term="", has_freight_invoice=False)
    assert finding is None


def test_resolve_awarded_freight_estimate_from_rfq():
    """Resolves awarded estimate from FreightRFQRequest and FreightQuotationItem."""
    db = MagicMock()

    mock_rfq = MagicMock()
    mock_rfq.selected_quotation_id = 42
    mock_rfq.rfq_id = 10

    mock_quote = MagicMock()
    mock_quote.ocean_freight_cost = 2450.0
    mock_quote.currency_code = "USD"
    mock_quote.provider_name = "Apex Maritime"

    def query_side_effect(model_cls):
        mock_query = MagicMock()
        if "FreightRFQRequest" in str(model_cls):
            mock_query.filter.return_value.order_by.return_value.first.return_value = mock_rfq
        elif "FreightQuotationItem" in str(model_cls):
            mock_query.filter.return_value.first.return_value = mock_quote
        else:
            mock_query.filter.return_value.first.return_value = None
        return mock_query

    db.query.side_effect = query_side_effect

    estimate = resolve_awarded_freight_estimate(db, import_file_id=101)
    assert estimate is not None
    assert estimate["amount"] == 2450.0
    assert estimate["currency"] == "USD"
    assert estimate["provider_name"] == "Apex Maritime"
    assert estimate["source"] == "FreightRFQ"


def test_resolve_awarded_freight_estimate_from_booking():
    """Falls back to ShipmentBooking when no awarded RFQ is present."""
    db = MagicMock()

    mock_booking = MagicMock()
    mock_booking.total_freight_cost_usd = 3100.0
    mock_booking.freight_forwarder_name = "Vertex Express"

    def query_side_effect(model_cls):
        mock_query = MagicMock()
        if "FreightRFQRequest" in str(model_cls):
            mock_query.filter.return_value.order_by.return_value.first.return_value = None
        elif "ShipmentBooking" in str(model_cls):
            mock_query.filter.return_value.order_by.return_value.first.return_value = mock_booking
        else:
            mock_query.filter.return_value.first.return_value = None
        return mock_query

    db.query.side_effect = query_side_effect

    estimate = resolve_awarded_freight_estimate(db, import_file_id=102)
    assert estimate is not None
    assert estimate["amount"] == 3100.0
    assert estimate["currency"] == "USD"
    assert estimate["provider_name"] == "Vertex Express"
    assert estimate["source"] == "ShipmentBooking"


def test_sync_exw_freight_accrual_generates_line_when_awarded():
    """Test 1: EXW + blank freight + awarded quote -> generates estimated freight accrual line."""
    db = MagicMock()

    mock_rfq = MagicMock()
    mock_rfq.selected_quotation_id = 99
    mock_rfq.rfq_id = 15

    mock_quote = MagicMock()
    mock_quote.ocean_freight_cost = 1850.0
    mock_quote.currency_code = "USD"
    mock_quote.provider_name = "Global Freight Lines"

    def query_side_effect(model_cls):
        mock_query = MagicMock()
        if "FreightRFQRequest" in str(model_cls):
            mock_query.filter.return_value.order_by.return_value.first.return_value = mock_rfq
        elif "FreightQuotationItem" in str(model_cls):
            mock_query.filter.return_value.first.return_value = mock_quote
        elif "LogisticsServiceInvoice" in str(model_cls):
            mock_query.filter.return_value.count.return_value = 0
        return mock_query

    db.query.side_effect = query_side_effect

    existing_expenses = [
        {"invoice_number": "INV-CUSTOMS-01", "category": "Customs", "amount": 50000.0, "currency": "EGP"}
    ]

    updated = sync_exw_freight_accrual(db, import_file_id=200, incoterm="EXW", existing_expenses=existing_expenses)

    assert len(updated) == 2
    est_item = next(item for item in updated if item.get("invoice_number") == "EST-FRT-ACCRUAL")
    assert est_item["is_estimated"] is True
    assert est_item["amount"] == 1850.0
    assert est_item["currency"] == "USD"
    assert est_item["category"] == "Freight"


def test_sync_exw_freight_accrual_auto_replaces_on_actual_invoice():
    """Test 2: Actual freight invoice posted -> auto-replaces/removes the estimated accrual."""
    db = MagicMock()
    # LogisticsServiceInvoice has count 0 in DB, but existing_expenses already contains an actual invoice
    def query_side_effect(model_cls):
        mock_query = MagicMock()
        if "LogisticsServiceInvoice" in str(model_cls):
            mock_query.filter.return_value.count.return_value = 0
        return mock_query

    db.query.side_effect = query_side_effect

    existing_expenses = [
        {"invoice_number": "EST-FRT-ACCRUAL", "category": "Freight", "amount": 1850.0, "currency": "USD", "is_estimated": True},
        {"invoice_number": "ACT-FRT-9001", "category": "Ocean Freight", "amount": 1900.0, "currency": "USD", "is_estimated": False},
    ]

    updated = sync_exw_freight_accrual(db, import_file_id=200, incoterm="EXW", existing_expenses=existing_expenses)

    # The estimated line must be removed, leaving only the actual invoice
    assert len(updated) == 1
    assert updated[0]["invoice_number"] == "ACT-FRT-9001"
    assert not any(item.get("invoice_number") == "EST-FRT-ACCRUAL" for item in updated)


def test_sync_exw_freight_accrual_no_quote_never_fabricates():
    """Test 3: EXW + blank freight + no awarded quote -> warning only, no fabricated numbers."""
    db = MagicMock()

    def query_side_effect(model_cls):
        mock_query = MagicMock()
        mock_query.filter.return_value.order_by.return_value.first.return_value = None
        mock_query.filter.return_value.count.return_value = 0
        return mock_query

    db.query.side_effect = query_side_effect

    existing_expenses = [
        {"invoice_number": "INV-PORT-01", "category": "Port", "amount": 12000.0, "currency": "EGP"}
    ]

    updated = sync_exw_freight_accrual(db, import_file_id=300, incoterm="EXW", existing_expenses=existing_expenses)

    # Must NOT fabricate any estimate
    assert len(updated) == 1
    assert updated[0]["invoice_number"] == "INV-PORT-01"
    assert not any(item.get("invoice_number") == "EST-FRT-ACCRUAL" for item in updated)


def test_sync_exw_freight_accrual_cif_nothing_created():
    """Test 4: CIF shipment -> buyer does not pay freight, nothing created / purged."""
    db = MagicMock()

    existing_expenses = [
        {"invoice_number": "EST-FRT-ACCRUAL", "category": "Freight", "amount": 2000.0, "currency": "USD", "is_estimated": True},
        {"invoice_number": "INV-GOODS-01", "category": "Goods", "amount": 40000.0, "currency": "USD"}
    ]

    updated = sync_exw_freight_accrual(db, import_file_id=400, incoterm="CIF", existing_expenses=existing_expenses)

    # EST-FRT-ACCRUAL must be purged for CIF
    assert len(updated) == 1
    assert updated[0]["invoice_number"] == "INV-GOODS-01"
