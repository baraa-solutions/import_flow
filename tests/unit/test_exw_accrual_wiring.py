"""
Unit Tests for WP-1.7: EXW Freight Accrual Wiring into Settlement
tests/unit/test_exw_accrual_wiring.py
"""

from unittest.mock import MagicMock, patch
import pytest

from modules.financial_settlement.actual_settlement_service import aggregate_shipment_invoices_service
from modules.import_files.model import ImportFile


@pytest.fixture
def mock_db_and_import_file():
    db = MagicMock()
    imp = ImportFile(
        import_file_id=101,
        import_file_code="IMP-2026-101",
        incoterm_code="EXW",
        supplier_name="Global Steel Mills",
        company_name="Alpha Corp",
        is_active=True,
    )
    # Configure require_active to return imp
    return db, imp


def test_exw_no_invoice_with_quote_creates_estimated_line(mock_db_and_import_file):
    """Test 1: EXW + no invoice + quote -> estimated line."""
    db, imp = mock_db_and_import_file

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

        # Mock db queries for bookings, clearances, etc. returning empty lists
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
        assert "[ESTIMATED]" in est.notes


def test_exw_actual_invoice_posted_replaces_accrual(mock_db_and_import_file):
    """Test 2: Actual forwarder invoice posted -> replaces/omits estimated line."""
    db, imp = mock_db_and_import_file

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

        # Return actual booking with total_freight_cost_usd > 0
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

        # No estimated accrual line because actual booking freight was recorded
        est_invoices = [i for i in res.invoices if i.invoice_no == "EST-FRT-ACCRUAL"]
        assert len(est_invoices) == 0

        # Actual booking freight invoice present
        actual_invoices = [i for i in res.invoices if i.invoice_no == "CONF-999"]
        assert len(actual_invoices) == 1
        assert actual_invoices[0].amount_fc == 2800.0


def test_exw_no_quote_never_fabricates_number(mock_db_and_import_file):
    """Test 3: EXW + no quote -> no number fabricated (no accrual line created)."""
    db, imp = mock_db_and_import_file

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


def test_cif_shipment_creates_nothing(mock_db_and_import_file):
    """Test 4: CIF -> freight paid by supplier, nothing created."""
    db, imp = mock_db_and_import_file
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


def test_called_twice_idempotent_no_duplicates(mock_db_and_import_file):
    """Test 5: Calling aggregate_shipment_invoices_service twice produces no duplicates."""
    db, imp = mock_db_and_import_file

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
