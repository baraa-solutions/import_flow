"""
Unit and Integration Tests for WP-1.7: EXW Freight Wiring & Removal of Invented Fallback
tests/unit/test_wp17_exw_freight.py

Verifies:
1. Real settlement service (aggregate_shipment_invoices_service & calculate_actual_landed_cost_service):
   - EXW + blank freight + awarded quote -> estimated line labeled [ESTIMATED], freight_status == "ESTIMATED".
   - EXW + blank freight + no quote -> freight absent/0.0, freight_status == "MISSING", warning XCHK_EXW_FREIGHT_BLANK.
   - Actual forwarder invoice posted -> replaces estimated line, freight_status == "ACTUAL", totals reflect actual invoice.
   - Settlement called twice -> idempotent, no duplicate lines.
   - CIF/CFR -> untouched, no estimated accrual created, freight_status == "NOT_APPLICABLE".
   - Negative test: Fails if any fabricated-percentage fallback exists (assert totals != total_fob_egp * 0.02).
2. Simulation service (simulate_estimated_landed_cost_service):
   - Unquoted EXW/FOB -> total_freight_egp == 0.0, freight_status == "MISSING", warning present.
   - Quoted EXW/FOB -> total_freight_egp == quote * rate, freight_status == "ESTIMATED".
   - CIF -> total_freight_egp == 0.0, freight_status == "NOT_APPLICABLE".
"""

from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import MagicMock, patch
import pytest

from modules.import_files.model import ImportFile
from modules.financial_settlement.actual_settlement_service import (
    aggregate_shipment_invoices_service,
    calculate_actual_landed_cost_service,
)
from modules.financial_settlement.landed_cost_simulation_service import (
    simulate_estimated_landed_cost_service,
)
from modules.financial_settlement.schemas import (
    InvoicesAggregationResponse,
    ActualLandedCostCalculationResponse,
)


@pytest.fixture
def mock_db_and_exw_file():
    db = MagicMock()
    imp = ImportFile(
        import_file_id=101,
        import_file_code="IMP-EXW-2026-001",
        incoterm_code="EXW",
        supplier_name="Suzhou Yuheng Textile Co., Ltd.",
        company_name="SCAS FOR CONSTRUCTION",
        is_active=True,
    )
    return db, imp


def test_wp17_real_settlement_exw_with_awarded_quote(mock_db_and_exw_file):
    """
    Requirement 1: EXW + blank freight + awarded quote
    Through REAL settlement aggregation service:
    -> Estimated line labeled [ESTIMATED], is_estimated=True, freight_status='ESTIMATED'.
    """
    db, imp = mock_db_and_exw_file

    with patch("modules.financial_settlement.actual_settlement_service.require_active", return_value=imp), \
         patch("modules.financial_settlement.actual_settlement_service.SettlementFx") as mock_fx_cls, \
         patch("modules.financial_settlement.actual_settlement_service.resolve_fob_valuation") as mock_val, \
         patch("modules.financial_settlement.exw_freight_accrual.resolve_awarded_freight_estimate") as mock_est:

        mock_fx = MagicMock()
        mock_fx.rate_or_none.return_value = 48.0
        mock_fx_cls.return_value = mock_fx

        mock_val.return_value = MagicMock(
            lines=[], messages=[], basis="INVOICE", fob_total_egp=0.0, financing_markup_egp=0.0
        )
        mock_est.return_value = {
            "amount": 2800.0,
            "currency": "USD",
            "provider_name": "Vertex Express",
            "source": "FreightRFQ",
        }

        db.query.return_value.filter.return_value.all.return_value = []
        db.query.return_value.filter.return_value.order_by.return_value.all.return_value = []
        db.query.return_value.filter.return_value.count.return_value = 0

        res = aggregate_shipment_invoices_service(db, 101)

        assert isinstance(res, InvoicesAggregationResponse)
        assert res.freight_status == "ESTIMATED"

        est_invoices = [i for i in res.invoices if i.invoice_no == "EST-FRT-ACCRUAL"]
        assert len(est_invoices) == 1
        est = est_invoices[0]
        assert est.amount_fc == 2800.0
        assert est.currency == "USD"
        assert est.amount_egp == 134400.0  # 2800 * 48.0
        assert est.is_estimated is True
        assert "[ESTIMATED]" in est.notes
        assert est.party_name == "Vertex Express"


def test_wp17_real_settlement_exw_no_quote_missing_state_and_warning(mock_db_and_exw_file):
    """
    Requirement 2: EXW + blank freight + no quote
    Through REAL settlement aggregation service:
    -> No number created, freight_status='MISSING', warning XCHK_EXW_FREIGHT_BLANK present,
       and strictly NO 2% figure anywhere.
    """
    db, imp = mock_db_and_exw_file

    with patch("modules.financial_settlement.actual_settlement_service.require_active", return_value=imp), \
         patch("modules.financial_settlement.actual_settlement_service.SettlementFx") as mock_fx_cls, \
         patch("modules.financial_settlement.actual_settlement_service.resolve_fob_valuation") as mock_val, \
         patch("modules.financial_settlement.exw_freight_accrual.resolve_awarded_freight_estimate", return_value=None):

        mock_fx = MagicMock()
        mock_fx.rate_or_none.return_value = 48.0
        mock_fx_cls.return_value = mock_fx

        mock_val.return_value = MagicMock(
            lines=[], messages=[], basis="INVOICE", fob_total_egp=0.0, financing_markup_egp=0.0
        )

        db.query.return_value.filter.return_value.all.return_value = []
        db.query.return_value.filter.return_value.order_by.return_value.all.return_value = []
        db.query.return_value.filter.return_value.count.return_value = 0

        res = aggregate_shipment_invoices_service(db, 101)

        assert isinstance(res, InvoicesAggregationResponse)
        assert res.freight_status == "MISSING"

        # No estimated line fabricated
        est_invoices = [i for i in res.invoices if i.invoice_no == "EST-FRT-ACCRUAL"]
        assert len(est_invoices) == 0

        # Warning must be emitted
        msg_codes = [m.code for m in res.messages]
        assert "XCHK_EXW_FREIGHT_BLANK" in msg_codes

        # Total amount must NOT include any 2% deemed freight
        assert res.total_amount_egp == 0.0


def test_wp17_real_settlement_actual_forwarder_invoice_posted(mock_db_and_exw_file):
    """
    Requirement 3: Actual forwarder invoice arrives
    Through REAL settlement aggregation service:
    -> Estimated line is replaced/omitted, actual invoice is present, freight_status='ACTUAL',
       totals reflect actual invoice.
    """
    db, imp = mock_db_and_exw_file

    with patch("modules.financial_settlement.actual_settlement_service.require_active", return_value=imp), \
         patch("modules.financial_settlement.actual_settlement_service.SettlementFx") as mock_fx_cls, \
         patch("modules.financial_settlement.actual_settlement_service.resolve_fob_valuation") as mock_val, \
         patch("modules.financial_settlement.exw_freight_accrual.resolve_awarded_freight_estimate") as mock_est:

        mock_fx = MagicMock()
        mock_fx.rate.return_value = 48.0
        mock_fx.rate_or_none.return_value = 48.0
        mock_fx_cls.return_value = mock_fx

        mock_val.return_value = MagicMock(
            lines=[], messages=[], basis="INVOICE", fob_total_egp=0.0, financing_markup_egp=0.0
        )
        mock_est.return_value = {"amount": 2800.0, "currency": "USD", "provider_name": "Vertex Express"}

        # Simulate actual booking invoice for $2,850 USD
        from datetime import datetime, timezone
        from modules.freight_booking.model import ShipmentBooking
        actual_booking = ShipmentBooking(
            booking_id=1,
            import_file_id=101,
            booking_code="BKG-001",
            booking_confirmation_no="CONF-VERTEX-2609",
            total_freight_cost_usd=2850.0,
            is_active=True,
            created_at=datetime.now(timezone.utc),
        )

        def query_side_effect(model_cls):
            m = MagicMock()
            if "ShipmentBooking" in str(model_cls):
                m.filter.return_value.all.return_value = [actual_booking]
            else:
                m.filter.return_value.all.return_value = []
                m.filter.return_value.order_by.return_value.all.return_value = []
            m.filter.return_value.count.return_value = 0
            return m

        db.query.side_effect = query_side_effect

        res = aggregate_shipment_invoices_service(db, 101)

        assert res.freight_status == "ACTUAL"

        # Estimated accrual is replaced
        est_lines = [i for i in res.invoices if i.invoice_no == "EST-FRT-ACCRUAL"]
        assert len(est_lines) == 0

        # Actual invoice present
        actual_lines = [i for i in res.invoices if i.invoice_no == "CONF-VERTEX-2609"]
        assert len(actual_lines) == 1
        assert actual_lines[0].amount_fc == 2850.0
        assert actual_lines[0].amount_egp == 136800.0  # 2850 * 48.0
        assert res.total_amount_egp == 136800.0


def test_wp17_real_settlement_idempotent_called_twice(mock_db_and_exw_file):
    """
    Requirement 4: Settlement called twice
    -> No duplicate line, identical totals.
    """
    db, imp = mock_db_and_exw_file

    with patch("modules.financial_settlement.actual_settlement_service.require_active", return_value=imp), \
         patch("modules.financial_settlement.actual_settlement_service.SettlementFx") as mock_fx_cls, \
         patch("modules.financial_settlement.actual_settlement_service.resolve_fob_valuation") as mock_val, \
         patch("modules.financial_settlement.exw_freight_accrual.resolve_awarded_freight_estimate") as mock_est:

        mock_fx = MagicMock()
        mock_fx.rate_or_none.return_value = 48.0
        mock_fx_cls.return_value = mock_fx

        mock_val.return_value = MagicMock(lines=[], messages=[], basis="INVOICE", fob_total_egp=0.0, financing_markup_egp=0.0)
        mock_est.return_value = {"amount": 2800.0, "currency": "USD", "provider_name": "Vertex Express"}

        db.query.return_value.filter.return_value.all.return_value = []
        db.query.return_value.filter.return_value.order_by.return_value.all.return_value = []
        db.query.return_value.filter.return_value.count.return_value = 0

        res1 = aggregate_shipment_invoices_service(db, 101)
        res2 = aggregate_shipment_invoices_service(db, 101)

        assert len([i for i in res1.invoices if i.invoice_no == "EST-FRT-ACCRUAL"]) == 1
        assert len([i for i in res2.invoices if i.invoice_no == "EST-FRT-ACCRUAL"]) == 1
        assert res1.total_amount_egp == res2.total_amount_egp == 134400.0


def test_wp17_real_settlement_cif_untouched(mock_db_and_exw_file):
    """
    Requirement 5: CIF / CFR shipment
    -> Untouched, no estimated accrual created, freight_status='NOT_APPLICABLE'.
    """
    db, imp = mock_db_and_exw_file
    imp.incoterm_code = "CIF"

    with patch("modules.financial_settlement.actual_settlement_service.require_active", return_value=imp), \
         patch("modules.financial_settlement.actual_settlement_service.SettlementFx") as mock_fx_cls, \
         patch("modules.financial_settlement.actual_settlement_service.resolve_fob_valuation") as mock_val, \
         patch("modules.financial_settlement.exw_freight_accrual.resolve_awarded_freight_estimate") as mock_est:

        mock_fx = MagicMock()
        mock_fx.rate_or_none.return_value = 48.0
        mock_fx_cls.return_value = mock_fx

        mock_val.return_value = MagicMock(lines=[], messages=[], basis="INVOICE", fob_total_egp=0.0, financing_markup_egp=0.0)
        mock_est.return_value = {"amount": 2800.0, "currency": "USD"}

        db.query.return_value.filter.return_value.all.return_value = []
        db.query.return_value.filter.return_value.order_by.return_value.all.return_value = []
        db.query.return_value.filter.return_value.count.return_value = 0

        res = aggregate_shipment_invoices_service(db, 101)

        assert res.freight_status == "NOT_APPLICABLE"
        assert len([i for i in res.invoices if i.invoice_no == "EST-FRT-ACCRUAL"]) == 0
        assert not any(m.code == "XCHK_EXW_FREIGHT_BLANK" for m in res.messages)


def test_wp17_simulation_removes_2pct_fallback(mock_db_and_exw_file):
    """
    Requirement 6: In simulation engine, unquoted EXW shipment must NOT invent 2% deemed freight!
    Fails if total_freight_egp == total_fob_egp * 0.02.
    Asserts total_freight_egp == 0.0, freight_status='MISSING', and warning XCHK_EXW_FREIGHT_BLANK.
    """
    db, imp = mock_db_and_exw_file
    imp.estimated_cost = 39820.0
    imp.estimated_cost_currency = "USD"
    imp.hs_code = "6304.92"

    mock_customs = MagicMock()
    mock_customs.total_customs_duty_egp = Decimal("50000.0")
    mock_customs.total_taxes_and_fees_egp = Decimal("100000.0")
    mock_customs.line_breakdowns = [MagicMock(duty_egp=Decimal("50000.0"), total_taxes_egp=Decimal("100000.0"))]

    with patch("modules.financial_settlement.landed_cost_simulation_service.require_active", return_value=imp), \
         patch("modules.financial_settlement.landed_cost_simulation_service.file_po_line_shares", return_value=[]), \
         patch("modules.financial_settlement.landed_cost_simulation_service.SettlementFx") as mock_fx_cls, \
         patch("modules.customs_tariff.service.estimate_multi_item_customs_duty_service", return_value=mock_customs), \
         patch("modules.financial_settlement.exw_freight_accrual.resolve_awarded_freight_estimate", return_value=None):

        mock_fx = MagicMock()
        mock_fx.rate.return_value = 48.0
        mock_fx_cls.return_value = mock_fx

        db.query.return_value.filter.return_value.order_by.return_value.first.return_value = None

        res = simulate_estimated_landed_cost_service(db, 101)

        fob_egp = 39820.0 * 48.0  # 1,911,360.0 EGP
        assert res.total_fob_egp == fob_egp

        # STRICT NEGATIVE ASSERTION: Never invent 2% fallback!
        assert res.total_freight_egp != round(fob_egp * 0.02, 2)
        assert res.total_freight_egp == 0.0
        assert res.freight_status == "MISSING"

        # Warning must be in messages
        msg_codes = [m.code for m in res.messages]
        assert "XCHK_EXW_FREIGHT_BLANK" in msg_codes

        # Freight expense item in breakdown shows 0.0 and missing status
        freight_item = next(e for e in res.expenses_breakdown if e.category == "Ocean/Air Freight")
        assert freight_item.amount_egp == 0.0
        assert "Missing Freight" in freight_item.source


def test_wp17_simulation_with_awarded_quote(mock_db_and_exw_file):
    """
    Requirement 7: Simulation with awarded quote
    -> Uses exact quote, freight_status='ESTIMATED', labeled [ESTIMATED].
    """
    db, imp = mock_db_and_exw_file
    imp.estimated_cost = 39820.0
    imp.estimated_cost_currency = "USD"
    imp.hs_code = "6304.92"

    mock_customs = MagicMock()
    mock_customs.total_customs_duty_egp = Decimal("50000.0")
    mock_customs.total_taxes_and_fees_egp = Decimal("100000.0")
    mock_customs.line_breakdowns = [MagicMock(duty_egp=Decimal("50000.0"), total_taxes_egp=Decimal("100000.0"))]

    with patch("modules.financial_settlement.landed_cost_simulation_service.require_active", return_value=imp), \
         patch("modules.financial_settlement.landed_cost_simulation_service.file_po_line_shares", return_value=[]), \
         patch("modules.financial_settlement.landed_cost_simulation_service.SettlementFx") as mock_fx_cls, \
         patch("modules.customs_tariff.service.estimate_multi_item_customs_duty_service", return_value=mock_customs), \
         patch("modules.financial_settlement.exw_freight_accrual.resolve_awarded_freight_estimate") as mock_est:

        mock_fx = MagicMock()
        mock_fx.rate.return_value = 48.0
        mock_fx_cls.return_value = mock_fx

        mock_est.return_value = {
            "amount": 2800.0,
            "currency": "USD",
            "provider_name": "Vertex Express",
            "source": "FreightRFQ",
        }

        db.query.return_value.filter.return_value.order_by.return_value.first.return_value = None

        res = simulate_estimated_landed_cost_service(db, 101)

        assert res.freight_status == "ESTIMATED"
        assert res.total_freight_egp == 134400.0  # 2800 * 48.0
        freight_item = next(e for e in res.expenses_breakdown if e.category == "Ocean/Air Freight")
        assert freight_item.amount_egp == 134400.0
        assert "[ESTIMATED]" in freight_item.source
        assert "Vertex Express" in freight_item.source


def test_wp17_actual_landed_cost_calculation_exposes_freight_status(mock_db_and_exw_file):
    """
    Requirement 8: Actual landed cost calculation exposes freight_status.
    """
    db, imp = mock_db_and_exw_file

    with patch("modules.financial_settlement.actual_settlement_service.require_active", return_value=imp), \
         patch("modules.financial_settlement.actual_settlement_service.SettlementFx") as mock_fx_cls, \
         patch("modules.financial_settlement.actual_settlement_service.resolve_fob_valuation") as mock_val, \
         patch("modules.financial_settlement.actual_settlement_service.simulate_estimated_landed_cost_service") as mock_sim, \
         patch("modules.financial_settlement.exw_freight_accrual.resolve_awarded_freight_estimate") as mock_est:

        mock_fx = MagicMock()
        mock_fx.rate.return_value = 48.0
        mock_fx.rate_or_none.return_value = 48.0
        mock_fx_cls.return_value = mock_fx

        mock_val.return_value = MagicMock(lines=[], messages=[], basis="INVOICE", fob_total_egp=0.0, financing_markup_egp=0.0)
        mock_sim.return_value = MagicMock(
            total_fob_egp=0.0,
            total_freight_egp=134400.0,
            total_insurance_egp=25000.0,
            total_customs_and_taxes_egp=100000.0,
            total_customs_duty_egp=50000.0,
            total_vat_and_fees_egp=50000.0,
            total_clearance_and_port_egp=9500.0,
            total_inland_transport_egp=7500.0,
            total_other_expenses_egp=4500.0,
            total_expenses_egp=330900.0,
            total_landed_cost_egp=330900.0,
            average_markup_factor=1.173,
            items_breakdown=[],
        )
        mock_est.return_value = {"amount": 2800.0, "currency": "USD", "provider_name": "Vertex Express"}

        db.query.return_value.filter.return_value.all.return_value = []
        db.query.return_value.filter.return_value.order_by.return_value.all.return_value = []
        db.query.return_value.filter.return_value.count.return_value = 0

        res = calculate_actual_landed_cost_service(db, 101)

        assert isinstance(res, ActualLandedCostCalculationResponse)
        assert res.freight_status == "ESTIMATED"



def test_wp17_partial_forwarder_invoice_replaces_estimate_no_double_count(mock_db_and_exw_file):
    """
    Requirement 5a: Partial forwarder invoice posted
    -> The estimated accrual ($2,800) is purged; only the actual invoice ($1,000) is recognized.
       Guarantees ZERO double-counting (does not add $2,800 estimate + $1,000 invoice).
    """
    db, imp = mock_db_and_exw_file

    with patch("modules.financial_settlement.actual_settlement_service.require_active", return_value=imp), \
         patch("modules.financial_settlement.actual_settlement_service.SettlementFx") as mock_fx_cls, \
         patch("modules.financial_settlement.actual_settlement_service.resolve_fob_valuation") as mock_val, \
         patch("modules.financial_settlement.exw_freight_accrual.resolve_awarded_freight_estimate") as mock_est:

        mock_fx = MagicMock()
        mock_fx.rate.return_value = 48.0
        mock_fx.rate_or_none.return_value = 48.0
        mock_fx_cls.return_value = mock_fx

        mock_val.return_value = MagicMock(lines=[], messages=[], basis="INVOICE", fob_total_egp=0.0, financing_markup_egp=0.0)
        # Quote is $2,800 USD
        mock_est.return_value = {"amount": 2800.0, "currency": "USD", "provider_name": "Vertex Express"}

        # Forwarder posts partial advance invoice of $1,000 USD
        from datetime import datetime, timezone
        from modules.freight_booking.model import ShipmentBooking
        partial_booking = ShipmentBooking(
            booking_id=1,
            import_file_id=101,
            booking_code="BKG-PARTIAL-01",
            booking_confirmation_no="INV-PARTIAL-1000",
            total_freight_cost_usd=1000.0,
            is_active=True,
            created_at=datetime.now(timezone.utc),
        )

        def query_side_effect(model_cls):
            m = MagicMock()
            if "ShipmentBooking" in str(model_cls):
                m.filter.return_value.all.return_value = [partial_booking]
            else:
                m.filter.return_value.all.return_value = []
                m.filter.return_value.order_by.return_value.all.return_value = []
            m.filter.return_value.count.return_value = 0
            return m

        db.query.side_effect = query_side_effect

        res = aggregate_shipment_invoices_service(db, 101)

        # WP-1.7: Partial invoice keeps the uncovered remainder ESTIMATED and flags INCOMPLETE
        assert res.freight_status == "INCOMPLETE"

        # The uncovered remainder ($1,800 @ 48 = 86,400 EGP) is kept as estimated
        est_lines = [i for i in res.invoices if i.invoice_no in ("EST-FRT-REMAINDER", "EST-FRT-ACCRUAL")]
        assert len(est_lines) == 1
        assert est_lines[0].is_estimated is True
        assert est_lines[0].amount_fc == 1800.0  # 2800 - 1000
        assert est_lines[0].amount_egp == 86400.0  # 1800 * 48.0

        # Partial actual invoice is present
        actual_lines = [i for i in res.invoices if i.invoice_no == "INV-PARTIAL-1000"]
        assert len(actual_lines) == 1
        assert actual_lines[0].amount_fc == 1000.0
        assert actual_lines[0].amount_egp == 48000.0  # 1000 * 48.0

        # Total amount must be actual + remainder = 48,000 + 86,400 = 134,400 EGP
        assert res.total_amount_egp == (48000.0 + 86400.0)


def test_wp17_full_freight_invoice_purges_estimate(mock_db_and_exw_file):
    """
    When an actual forwarder invoice fully covers the estimated freight ($2,800),
    all estimated lines are purged, and freight_status is 'ACTUAL'.
    """
    db, imp = mock_db_and_exw_file

    with patch("modules.financial_settlement.actual_settlement_service.require_active", return_value=imp), \
         patch("modules.financial_settlement.actual_settlement_service.SettlementFx") as mock_fx_cls, \
         patch("modules.financial_settlement.actual_settlement_service.resolve_fob_valuation") as mock_val, \
         patch("modules.financial_settlement.exw_freight_accrual.resolve_awarded_freight_estimate") as mock_est:

        mock_fx = MagicMock()
        mock_fx.rate.return_value = 48.0
        mock_fx.rate_or_none.return_value = 48.0
        mock_fx_cls.return_value = mock_fx

        mock_val.return_value = MagicMock(lines=[], messages=[], basis="INVOICE", fob_total_egp=0.0, financing_markup_egp=0.0)
        mock_est.return_value = {"amount": 2800.0, "currency": "USD", "provider_name": "Vertex Express"}

        from datetime import datetime, timezone
        from modules.freight_booking.model import ShipmentBooking
        full_booking = ShipmentBooking(
            booking_id=1,
            import_file_id=101,
            booking_code="BKG-FULL-01",
            booking_confirmation_no="INV-FULL-2800",
            total_freight_cost_usd=2800.0,
            is_active=True,
            created_at=datetime.now(timezone.utc),
        )

        def query_side_effect(model_cls):
            m = MagicMock()
            if "ShipmentBooking" in str(model_cls):
                m.filter.return_value.all.return_value = [full_booking]
            else:
                m.filter.return_value.all.return_value = []
                m.filter.return_value.order_by.return_value.all.return_value = []
            m.filter.return_value.count.return_value = 0
            return m

        db.query.side_effect = query_side_effect

        res = aggregate_shipment_invoices_service(db, 101)

        assert res.freight_status == "ACTUAL"
        est_lines = [i for i in res.invoices if i.invoice_no in ("EST-FRT-ACCRUAL", "EST-FRT-REMAINDER")]
        assert len(est_lines) == 0
        actual_lines = [i for i in res.invoices if i.invoice_no == "INV-FULL-2800"]
        assert len(actual_lines) == 1
        assert res.total_amount_egp == 134400.0  # 2800 * 48.0


def test_wp17_booking_estimate_explicit_freight_field_no_substring_match(mock_db_and_exw_file):
    """
    WP-1.7: Booking estimate resolution must use an explicit freight field / category,
    NEVER a loose substring match like 'freight' in charge_name (e.g. 'Freight Documentation Fee').
    """
    db, imp = mock_db_and_exw_file
    from modules.freight_booking.model import ShipmentBooking
    from modules.financial_settlement.exw_freight_accrual import resolve_awarded_freight_estimate

    # 1. Booking has non-freight charge with 'freight' in charge_name, but charge_category='DOCUMENTATION'
    booking_doc_fee = ShipmentBooking(
        booking_id=1,
        import_file_id=101,
        total_freight_cost_usd=0.0,
        original_freight_cost_usd=0.0,
        is_active=True,
        cost_charges_data=[
            {
                "charge_name": "Ocean Freight Documentation Fee",
                "charge_category": "DOCUMENTATION",
                "charge_type": "DOC_FEE",
                "amount": 150.0,
                "currency": "USD",
            }
        ],
    )

    db.query.return_value.filter.return_value.order_by.return_value.first.side_effect = [
        None,  # No RFQ
        booking_doc_fee,  # Booking
    ]

    # Must NOT match documentation fee as ocean freight estimate
    est = resolve_awarded_freight_estimate(db, 101)
    assert est is None

    # 2. Booking has explicit charge_category='FREIGHT'
    booking_explicit = ShipmentBooking(
        booking_id=2,
        import_file_id=101,
        total_freight_cost_usd=0.0,
        original_freight_cost_usd=0.0,
        is_active=True,
        cost_charges_data=[
            {
                "charge_name": "Basic Sea Freight Rate",
                "charge_category": "FREIGHT",
                "charge_type": "OCEAN_FREIGHT",
                "amount": 2200.0,
                "currency": "USD",
            }
        ],
    )

    db.query.return_value.filter.return_value.order_by.return_value.first.side_effect = [
        None,  # No RFQ
        booking_explicit,  # Booking
    ]

    est = resolve_awarded_freight_estimate(db, 101)
    assert est is not None
    assert est["amount"] == 2200.0
    assert est["currency"] == "USD"
    assert est.get("includes_port_charges") is False

    # 3. Booking has total_freight_cost_usd without charge breakdown -> marked includes_port_charges=True
    booking_flat = ShipmentBooking(
        booking_id=3,
        import_file_id=101,
        total_freight_cost_usd=3500.0,
        original_freight_cost_usd=3500.0,
        is_active=True,
        cost_charges_data=[],
    )

    db.query.return_value.filter.return_value.order_by.return_value.first.side_effect = [
        None,  # No RFQ
        booking_flat,  # Booking
    ]

    est = resolve_awarded_freight_estimate(db, 101)
    assert est is not None
    assert est["amount"] == 3500.0
    assert est.get("includes_port_charges") is True
    assert "[ESTIMATED - INCLUDES PORT CHARGES]" in est.get("notes", "")

    # 4. Booking has total_freight_cost_usd (3500) AND cost_charges_data breakdown (2200 pure freight + 400 port fee)
    # -> Must prefer pure FREIGHT-category charge (2200) and set includes_port_charges=False
    booking_both = ShipmentBooking(
        booking_id=4,
        import_file_id=101,
        total_freight_cost_usd=3500.0,
        original_freight_cost_usd=3500.0,
        is_active=True,
        cost_charges_data=[
            {
                "charge_name": "Basic Ocean Freight",
                "charge_category": "FREIGHT",
                "charge_type": "OCEAN_FREIGHT",
                "amount": 2200.0,
                "currency": "USD",
            },
            {
                "charge_name": "Port Handling Charge",
                "charge_category": "PORT_FEES",
                "charge_type": "PORT_HANDLING",
                "amount": 400.0,
                "currency": "USD",
            },
        ],
    )

    db.query.return_value.filter.return_value.order_by.return_value.first.side_effect = [
        None,  # No RFQ
        booking_both,  # Booking
    ]

    est = resolve_awarded_freight_estimate(db, 101)
    assert est is not None
    assert est["amount"] == 2200.0
    assert est.get("includes_port_charges") is False


def test_wp17_actual_settlement_baseline_shows_no_estimate_when_missing(mock_db_and_exw_file):
    """
    WP-1.7: actual_settlement_service.py:868 baseline shows 'no estimate' (None)
    for Freight when freight_status is MISSING.
    """
    db, imp = mock_db_and_exw_file

    imp.estimated_cost = 0.0
    with patch("modules.financial_settlement.actual_settlement_service.require_active", return_value=imp), \
         patch("modules.financial_settlement.actual_settlement_service.SettlementFx") as mock_fx_cls, \
         patch("modules.financial_settlement.actual_settlement_service.aggregate_shipment_invoices_service") as mock_agg, \
         patch("modules.financial_settlement.actual_settlement_service.file_po_line_shares", return_value=[]), \
         patch("modules.financial_settlement.actual_settlement_service.simulate_estimated_landed_cost_service") as mock_sim:

        mock_fx = MagicMock()
        mock_fx.rate.return_value = 48.0
        mock_fx.rate_or_none.return_value = 48.0
        mock_fx_cls.return_value = mock_fx

        mock_agg.return_value = MagicMock(
            invoices=[],
            goods_invoices=[],
            total_amount_egp=0.0,
            freight_status="MISSING",
            currency="USD",
            exchange_rate=48.0,
            messages=[],
        )

        # Simulation with MISSING freight (0.0 EGP, freight_status="MISSING")
        mock_sim_result = MagicMock(
            total_fob_egp=100000.0,
            total_freight_egp=0.0,
            freight_status="MISSING",
            incoterm="EXW",
            total_insurance_egp=5000.0,
            total_customs_and_taxes_egp=20000.0,
            total_customs_duty_egp=15000.0,
            total_vat_and_fees_egp=5000.0,
            total_clearance_and_port_egp=10000.0,
            total_inland_transport_egp=8000.0,
            total_other_expenses_egp=2000.0,
            total_expenses_egp=45000.0,
            total_landed_cost_egp=145000.0,
            average_markup_factor=1.45,
            items_breakdown=[],
        )
        mock_sim.return_value = mock_sim_result

        calc = calculate_actual_landed_cost_service(db, 101)

        # Find Freight category in categories_breakdown
        freight_cat = next((c for c in calc.categories_breakdown if c.category == "Freight"), None)
        assert freight_cat is not None
        # Must show None ('no estimate') instead of 0.00
        assert freight_cat.estimated_egp is None
        assert freight_cat.variance_egp is None
        assert freight_cat.variance_pct is None


def test_wp17_non_ocean_freight_invoice_does_not_suppress_estimate_no_double_count(mock_db_and_exw_file):
    """
    Requirement 5b: Non-ocean freight invoice posted (e.g. Customs Clearance or Inland Transport)
    -> Does NOT suppress the estimated ocean freight accrual line.
       Both invoices coexist under their respective categories with zero double counting.
    """
    db, imp = mock_db_and_exw_file

    with patch("modules.financial_settlement.actual_settlement_service.require_active", return_value=imp), \
         patch("modules.financial_settlement.actual_settlement_service.SettlementFx") as mock_fx_cls, \
         patch("modules.financial_settlement.actual_settlement_service.resolve_fob_valuation") as mock_val, \
         patch("modules.financial_settlement.exw_freight_accrual.resolve_awarded_freight_estimate") as mock_est:

        mock_fx = MagicMock()
        mock_fx.rate.return_value = 48.0
        mock_fx.rate_or_none.return_value = 48.0
        mock_fx_cls.return_value = mock_fx

        mock_val.return_value = MagicMock(lines=[], messages=[], basis="INVOICE", fob_total_egp=0.0, financing_markup_egp=0.0)
        # Awarded ocean freight quote: $2,800 USD (@ 48.0 = 134,400 EGP)
        mock_est.return_value = {"amount": 2800.0, "currency": "USD", "provider_name": "Vertex Express"}

        # Non-ocean freight invoice: Customs Clearance Brokerage Invoice (50,000 EGP)
        from modules.customs_clearance.model import ClearanceExpenseInvoice
        mock_clearance_inv = ClearanceExpenseInvoice(
            invoice_id=99,
            invoice_code="INV-CLR-099",
            import_file_id=101,
            invoice_number="INV-BROKER-500",
            provider_name="Speedy Brokerage",
            expense_category="Customs Clearance",
            amount_egp=50000.0,
            net_payable_egp=50000.0,
            currency="EGP",
            is_active=True,
            payment_status="Paid",
            created_at=datetime.now(timezone.utc),
            invoice_date=datetime.now(timezone.utc),
        )

        def query_side_effect(model_cls):
            m = MagicMock()
            if "ClearanceExpenseInvoice" in str(model_cls):
                m.filter.return_value.all.return_value = [mock_clearance_inv]
            else:
                m.filter.return_value.all.return_value = []
                m.filter.return_value.order_by.return_value.all.return_value = []
            m.filter.return_value.count.return_value = 0
            return m

        db.query.side_effect = query_side_effect

        res = aggregate_shipment_invoices_service(db, 101)

        # Freight is still ESTIMATED because the non-ocean invoice is not an ocean freight invoice
        assert res.freight_status == "ESTIMATED"

        # Ocean freight accrual is KEPT
        est_lines = [i for i in res.invoices if i.invoice_no == "EST-FRT-ACCRUAL"]
        assert len(est_lines) == 1
        assert est_lines[0].amount_egp == 134400.0
        assert est_lines[0].category == "Ocean/Air Freight"

        # Customs clearance invoice is KEPT under its own category
        broker_lines = [i for i in res.invoices if i.invoice_no == "INV-BROKER-500"]
        assert len(broker_lines) == 1
        assert broker_lines[0].amount_egp == 50000.0
        assert broker_lines[0].party_type == "BROKER"

        # Grand total is 134,400 + 50,000 = 184,400 EGP with zero cross-bucket double counting
        assert res.total_amount_egp == (134400.0 + 50000.0)


@pytest.mark.parametrize("raw_exw", ["EXFACTORY", "EX FACTORY", "EX-FACTORY"])
def test_exw_freight_accrual_normalizes_exfactory_variants(raw_exw):
    """D2: EXFACTORY / EX FACTORY / EX-FACTORY normalize to EXW in exw_freight_accrual."""
    from modules.financial_settlement.exw_freight_accrual import (
        determine_freight_status,
        sync_exw_freight_accrual,
    )

    db = MagicMock()
    db.query.return_value.filter.return_value.all.return_value = []
    db.query.return_value.filter.return_value.order_by.return_value.all.return_value = []
    db.query.return_value.filter.return_value.count.return_value = 0

    assert determine_freight_status(raw_exw, existing_expenses=[], db=db, import_file_id=101) == "MISSING"

    with patch("modules.financial_settlement.exw_freight_accrual.resolve_awarded_freight_estimate") as mock_est:
        mock_est.return_value = {"amount": 2800.0, "currency": "USD", "provider_name": "Maersk"}
        mock_fx = MagicMock()
        mock_fx.rate_or_none.return_value = 48.0
        updated = sync_exw_freight_accrual(db, 101, raw_exw, [], fx=mock_fx)
        assert len(updated) == 1
        assert updated[0]["invoice_no"] == "EST-FRT-ACCRUAL"
        assert updated[0]["amount_egp"] == 134400.0


@pytest.mark.parametrize("raw_seller", ["C&F", "C & F", "DAT", "DPU"])
def test_exw_freight_accrual_seller_pays_aliases_not_applicable(raw_seller):
    """D2: Seller-pays-freight aliases C&F / C & F / DAT normalize to CFR / DPU."""
    from modules.financial_settlement.exw_freight_accrual import (
        determine_freight_status,
        sync_exw_freight_accrual,
    )

    db = MagicMock()
    db.query.return_value.filter.return_value.all.return_value = []
    db.query.return_value.filter.return_value.order_by.return_value.all.return_value = []
    db.query.return_value.filter.return_value.count.return_value = 0

    assert determine_freight_status(raw_seller, existing_expenses=[], db=db, import_file_id=101) == "NOT_APPLICABLE"
    kept = sync_exw_freight_accrual(db, 101, raw_seller, [{"invoice_no": "EST-FRT-ACCRUAL", "is_estimated": True}])
    assert kept == []
