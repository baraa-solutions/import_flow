"""
Unit Tests for WP-1.7: EXW Freight Rules, Accrual Sync, and Settlement Wiring
tests/unit/test_exw_freight_accrual.py
"""

from unittest.mock import MagicMock, patch
import pytest

from modules.smart_document_upload.exw_freight_rules import check_blank_freight
from modules.financial_settlement.exw_freight_accrual import (
    resolve_awarded_freight_estimate,
    has_actual_freight_invoice,
    sync_exw_freight_accrual,
)
from modules.financial_settlement.actual_settlement_service import aggregate_shipment_invoices_service
from modules.financial_settlement.schemas import AggregatedInvoiceItemSchema
from modules.import_files.model import ImportFile


# ─── Part 1: Smart Document Upload EXW Check Rules ───────────────────────────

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


# ─── Part 2: Awarded Estimate Resolution ─────────────────────────────────────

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
            mock_query.filter.return_value.order_by.return_value.first.return_value = mock_rfq_none = None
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


# ─── Part 3: sync_exw_freight_accrual Unit Tests ─────────────────────────────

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

    mock_fx = MagicMock()
    mock_fx.rate_or_none.return_value = 50.0
    updated = sync_exw_freight_accrual(db, import_file_id=200, incoterm="EXW", existing_expenses=existing_expenses, fx=mock_fx)

    assert len(updated) == 2
    est_item = next(item for item in updated if item.get("invoice_number") == "EST-FRT-ACCRUAL")
    assert est_item["is_estimated"] is True
    assert est_item["amount"] == 1850.0
    assert est_item["currency"] == "USD"
    assert est_item["category"] == "Freight"
    assert "[ESTIMATED]" in est_item["notes"]


def test_sync_exw_freight_accrual_auto_replaces_on_actual_invoice():
    """Test 2: Actual freight invoice posted -> auto-replaces/removes the estimated accrual."""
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
        {"invoice_number": "EST-FRT-ACCRUAL", "category": "Freight", "amount": 1850.0, "currency": "USD", "is_estimated": True},
        {"invoice_number": "ACT-FRT-9001", "category": "Ocean Freight", "amount": 1900.0, "currency": "USD", "exchange_rate": 50.0, "is_estimated": False},
    ]

    mock_fx = MagicMock()
    mock_fx.rate_or_none.return_value = 50.0
    updated = sync_exw_freight_accrual(db, import_file_id=200, incoterm="EXW", existing_expenses=existing_expenses, fx=mock_fx)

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

    assert len(updated) == 1
    assert updated[0]["invoice_number"] == "INV-GOODS-01"


def test_sync_exw_freight_accrual_called_twice_idempotent():
    """Test 5: Calling sync_exw_freight_accrual twice produces no duplicate accrual lines."""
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

    initial_expenses = [
        {"invoice_number": "INV-CUSTOMS-01", "category": "Customs", "amount": 50000.0, "currency": "EGP"}
    ]

    mock_fx = MagicMock()
    mock_fx.rate_or_none.return_value = 50.0
    updated1 = sync_exw_freight_accrual(db, import_file_id=200, incoterm="EXW", existing_expenses=initial_expenses, fx=mock_fx)
    updated2 = sync_exw_freight_accrual(db, import_file_id=200, incoterm="EXW", existing_expenses=updated1, fx=mock_fx)

    assert len(updated2) == 2
    est_lines = [item for item in updated2 if item.get("invoice_number") == "EST-FRT-ACCRUAL"]
    assert len(est_lines) == 1
    assert est_lines[0]["amount"] == 1850.0


# ─── Part 4: Production Settlement Aggregation Wiring Tests ─────────────────

@pytest.fixture
def mock_settlement_env():
    db = MagicMock()
    imp = ImportFile(
        import_file_id=101,
        import_file_code="IMP-2026-101",
        incoterm_code="EXW",
        supplier_name="Global Steel Mills",
        company_name="Alpha Corp",
        is_active=True,
    )
    return db, imp


def test_aggregate_shipment_invoices_exw_with_awarded_quote(mock_settlement_env):
    """
    Production aggregation: EXW + no invoice + awarded quote
    -> Estimated freight line present with is_estimated=True and [ESTIMATED] label.
    """
    db, imp = mock_settlement_env

    with patch("modules.financial_settlement.actual_settlement_service.require_active", return_value=imp), \
         patch("modules.financial_settlement.actual_settlement_service.SettlementFx") as mock_fx_cls, \
         patch("modules.financial_settlement.actual_settlement_service.resolve_fob_valuation") as mock_val, \
         patch("modules.financial_settlement.exw_freight_accrual.resolve_awarded_freight_estimate") as mock_est:

        mock_fx = MagicMock()
        mock_fx.rate_or_none.return_value = 50.0
        mock_fx_cls.return_value = mock_fx

        mock_val.return_value = MagicMock(lines=[], messages=[], basis="INVOICE", fob_total_egp=0.0, financing_markup_egp=0.0)
        mock_est.return_value = {
            "amount": 2500.0,
            "currency": "USD",
            "provider_name": "Apex Forwarding",
            "source": "FreightRFQ",
        }

        db.query.return_value.filter.return_value.all.return_value = []
        db.query.return_value.filter.return_value.order_by.return_value.all.return_value = []
        db.query.return_value.filter.return_value.count.return_value = 0

        res = aggregate_shipment_invoices_service(db, 101)

        est_invoices = [i for i in res.invoices if i.invoice_no == "EST-FRT-ACCRUAL"]
        assert len(est_invoices) == 1
        est = est_invoices[0]
        assert est.amount_fc == 2500.0
        assert est.currency == "USD"
        assert est.amount_egp == 125000.0  # 2500 * 50.0
        assert est.is_estimated is True
        assert "[ESTIMATED]" in est.notes
        assert est.payment_reference == "ESTIMATED-ACCRUAL"
        assert est.payment_status == "UNPAID"
        assert est.remaining_amount_egp == 125000.0


def test_aggregate_shipment_invoices_replaced_when_invoice_posted(mock_settlement_env):
    """
    Production aggregation: Actual forwarder invoice posted
    -> Replaces/omits the estimated line; actual invoice is present.
    """
    db, imp = mock_settlement_env

    with patch("modules.financial_settlement.actual_settlement_service.require_active", return_value=imp), \
         patch("modules.financial_settlement.actual_settlement_service.SettlementFx") as mock_fx_cls, \
         patch("modules.financial_settlement.actual_settlement_service.resolve_fob_valuation") as mock_val, \
         patch("modules.financial_settlement.exw_freight_accrual.resolve_awarded_freight_estimate") as mock_est:

        mock_fx = MagicMock()
        mock_fx.rate.return_value = 50.0
        mock_fx.rate_or_none.return_value = 50.0
        mock_fx_cls.return_value = mock_fx

        mock_val.return_value = MagicMock(lines=[], messages=[], basis="INVOICE", fob_total_egp=0.0, financing_markup_egp=0.0)
        mock_est.return_value = {"amount": 2500.0, "currency": "USD", "provider_name": "Apex Forwarding"}

        from datetime import datetime, timezone
        from modules.freight_booking.model import ShipmentBooking
        actual_booking = ShipmentBooking(
            booking_id=1,
            import_file_id=101,
            booking_code="BKG-001",
            booking_confirmation_no="CONF-999",
            total_freight_cost_usd=2800.0,
            is_active=True,
            created_at=datetime.now(timezone.utc),
        )

        def query_side_effect(model_cls):
            mock_query = MagicMock()
            if "ShipmentBooking" in str(model_cls):
                mock_query.filter.return_value.all.return_value = [actual_booking]
            else:
                mock_query.filter.return_value.all.return_value = []
                mock_query.filter.return_value.order_by.return_value.all.return_value = []
            mock_query.filter.return_value.count.return_value = 0
            return mock_query

        db.query.side_effect = query_side_effect

        res = aggregate_shipment_invoices_service(db, 101)

        # Estimated line must be omitted
        est_invoices = [i for i in res.invoices if i.invoice_no == "EST-FRT-ACCRUAL"]
        assert len(est_invoices) == 0

        # Actual booking freight invoice present
        actual_invoices = [i for i in res.invoices if i.invoice_no == "CONF-999"]
        assert len(actual_invoices) == 1
        assert actual_invoices[0].amount_fc == 2800.0


def test_aggregate_shipment_invoices_exw_no_quote_never_fabricates(mock_settlement_env):
    """
    Negative Test: EXW + no quote -> Never invent figures, accrual is 0 or absent.
    """
    db, imp = mock_settlement_env

    with patch("modules.financial_settlement.actual_settlement_service.require_active", return_value=imp), \
         patch("modules.financial_settlement.actual_settlement_service.SettlementFx"), \
         patch("modules.financial_settlement.actual_settlement_service.resolve_fob_valuation") as mock_val, \
         patch("modules.financial_settlement.exw_freight_accrual.resolve_awarded_freight_estimate", return_value=None):

        mock_val.return_value = MagicMock(lines=[], messages=[], basis="INVOICE", fob_total_egp=0.0, financing_markup_egp=0.0)
        db.query.return_value.filter.return_value.all.return_value = []
        db.query.return_value.filter.return_value.order_by.return_value.all.return_value = []
        db.query.return_value.filter.return_value.count.return_value = 0

        res = aggregate_shipment_invoices_service(db, 101)

        est_invoices = [i for i in res.invoices if i.invoice_no == "EST-FRT-ACCRUAL"]
        assert len(est_invoices) == 0


def test_aggregate_shipment_invoices_cif_adds_no_freight(mock_settlement_env):
    """
    Negative Test: CIF shipment -> Freight is included by supplier, no accrual line added.
    """
    db, imp = mock_settlement_env
    imp.incoterm_code = "CIF"

    with patch("modules.financial_settlement.actual_settlement_service.require_active", return_value=imp), \
         patch("modules.financial_settlement.actual_settlement_service.SettlementFx"), \
         patch("modules.financial_settlement.actual_settlement_service.resolve_fob_valuation") as mock_val, \
         patch("modules.financial_settlement.exw_freight_accrual.resolve_awarded_freight_estimate") as mock_est:

        mock_val.return_value = MagicMock(lines=[], messages=[], basis="INVOICE", fob_total_egp=0.0, financing_markup_egp=0.0)
        mock_est.return_value = {"amount": 2500.0, "currency": "USD"}
        db.query.return_value.filter.return_value.all.return_value = []
        db.query.return_value.filter.return_value.order_by.return_value.all.return_value = []
        db.query.return_value.filter.return_value.count.return_value = 0

        res = aggregate_shipment_invoices_service(db, 101)

        est_invoices = [i for i in res.invoices if i.invoice_no == "EST-FRT-ACCRUAL"]
        assert len(est_invoices) == 0


def test_aggregate_shipment_invoices_called_twice_idempotent(mock_settlement_env):
    """
    Idempotency Test: Calling aggregation twice produces no duplicate accrual lines.
    """
    db, imp = mock_settlement_env

    with patch("modules.financial_settlement.actual_settlement_service.require_active", return_value=imp), \
         patch("modules.financial_settlement.actual_settlement_service.SettlementFx") as mock_fx_cls, \
         patch("modules.financial_settlement.actual_settlement_service.resolve_fob_valuation") as mock_val, \
         patch("modules.financial_settlement.exw_freight_accrual.resolve_awarded_freight_estimate") as mock_est:

        mock_fx = MagicMock()
        mock_fx.rate_or_none.return_value = 50.0
        mock_fx_cls.return_value = mock_fx

        mock_val.return_value = MagicMock(lines=[], messages=[], basis="INVOICE", fob_total_egp=0.0, financing_markup_egp=0.0)
        mock_est.return_value = {"amount": 2500.0, "currency": "USD", "provider_name": "Apex"}

        db.query.return_value.filter.return_value.all.return_value = []
        db.query.return_value.filter.return_value.order_by.return_value.all.return_value = []
        db.query.return_value.filter.return_value.count.return_value = 0

        res1 = aggregate_shipment_invoices_service(db, 101)
        res2 = aggregate_shipment_invoices_service(db, 101)

        assert len([i for i in res1.invoices if i.invoice_no == "EST-FRT-ACCRUAL"]) == 1
        assert len([i for i in res2.invoices if i.invoice_no == "EST-FRT-ACCRUAL"]) == 1
        assert res1.total_amount_egp == res2.total_amount_egp
