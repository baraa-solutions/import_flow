"""M4 Phase 1 verification tests:
- Pure Decimal money helpers & remainder-to-last-eligible-positive allocation
- Explicit ROUND_HALF_UP across the 5 previously implicit ROUND_HALF_EVEN .quantize() sites
- scale_item_fobs_to_header pure Decimal (no IEEE-754 drift)
- _allocate remainder-to-last on unequal weights where largest fraction is NOT last
- Schema inspection confirming all 126 core-12 financial columns are Numeric (not Float)
"""
from __future__ import annotations

from decimal import Decimal
import inspect

import pytest
from sqlalchemy import Numeric

from modules.common.amount_words import amount_to_words
from modules.common.decimal_money import allocate_remainder_to_last, q_money, to_decimal
from modules.customs_tariff.tariff_calculation_service import _allocate
from modules.financial_settlement.actual_settlement_service import scale_item_fobs_to_header
from modules.import_documentation.amount_words_check import check_amount_words


# ---------------------------------------------------------------------------
# 1. Remainder-to-last allocation invariants
# ---------------------------------------------------------------------------


def test_allocate_remainder_to_last_equal_split():
    raw = [Decimal("100") / Decimal("3")] * 3
    out = allocate_remainder_to_last(raw, Decimal("100.00"))
    assert out == [Decimal("33.33"), Decimal("33.33"), Decimal("33.34")]
    assert sum(out) == Decimal("100.00")


def test_allocate_remainder_to_last_unequal_largest_fraction_not_last():
    # Shares: [0.009, 0.009, 0.002] -> floor = [0.00, 0.00, 0.00], target = 0.02.
    # Largest-remainder would assign [0.01, 0.01, 0.00].
    # M4 Remainder-to-last assigns the entire remainder to the LAST eligible positive item (index 2).
    out = allocate_remainder_to_last(
        [Decimal("0.009"), Decimal("0.009"), Decimal("0.002")],
        Decimal("0.02"),
    )
    assert out == [Decimal("0.00"), Decimal("0.00"), Decimal("0.02")]
    assert sum(out) == Decimal("0.02")

    # Same via customs tariff _allocate: weights [9, 9, 2] over total 0.02
    tariff_out = _allocate(Decimal("0.02"), [Decimal("9"), Decimal("9"), Decimal("2")])
    assert tariff_out == [Decimal("0.00"), Decimal("0.00"), Decimal("0.02")]
    assert sum(tariff_out) == Decimal("0.02")


def test_allocate_remainder_to_last_skips_trailing_zero_on_positive_deficit():
    out = allocate_remainder_to_last(
        [Decimal("10.005"), Decimal("10.005"), Decimal("0.00")],
        Decimal("20.01"),
    )
    assert out == [Decimal("10.00"), Decimal("10.01"), Decimal("0.00")]
    assert sum(out) == Decimal("20.01")


def test_allocate_remainder_to_last_zero_last_item_guard_negative_remainder():
    # Negative remainder must NEVER push trailing zero item to -0.01.
    out = allocate_remainder_to_last(
        [Decimal("10.00"), Decimal("0.02"), Decimal("0.00")],
        Decimal("9.99"),
    )
    assert out == [Decimal("9.99"), Decimal("0.00"), Decimal("0.00")]
    assert sum(out) == Decimal("9.99")
    assert all(v >= Decimal("0.00") for v in out)

    out_all_zero_pos_target = allocate_remainder_to_last(
        [Decimal("0"), Decimal("0"), Decimal("0")],
        Decimal("10.00"),
    )
    assert out_all_zero_pos_target == [Decimal("0.00"), Decimal("0.00"), Decimal("10.00")]


def test_scale_item_fobs_to_header_pure_decimal():
    items = [
        {"qty": 1, "fob_total_egp": 100.0},
        {"qty": 1, "fob_total_egp": 100.0},
        {"qty": 1, "fob_total_egp": 100.0},
    ]
    scale_item_fobs_to_header(items, 100.00)
    totals = [to_decimal(i["fob_total_egp"]) for i in items]
    assert totals == [Decimal("33.33"), Decimal("33.33"), Decimal("33.34")]
    assert sum(totals) == Decimal("100.00")

    # Ensure IEEE-754 artifact 12345.599999999999 does not leak
    items2 = [
        {"qty": 10, "fob_total_egp": 12345.60},
        {"qty": 1, "fob_total_egp": 4000.00},
    ]
    scale_item_fobs_to_header(items2, 16345.60)
    assert items2[0]["fob_total_egp"] == 12345.6
    assert items2[1]["fob_total_egp"] == 4000.0
    assert items2[0]["fob_unit_egp"] == 1234.56


def test_to_decimal_and_q_money():
    assert q_money("2.005") == Decimal("2.01")
    assert q_money("2.015") == Decimal("2.02")
    assert q_money("2.675") == Decimal("2.68")
    assert q_money(15550.955) == Decimal("15550.96")
    with pytest.raises(TypeError):
        to_decimal(True)
    with pytest.raises(ValueError):
        to_decimal(float("nan"))


# ---------------------------------------------------------------------------
# 2. Explicit ROUND_HALF_UP across the 5 previously implicit .quantize() sites
# ---------------------------------------------------------------------------


def test_amount_to_words_uses_explicit_round_half_up():
    # Banker's rounding (ROUND_HALF_EVEN) would turn 2.005 -> 2.00 ("Zero Cents").
    # Explicit ROUND_HALF_UP turns 2.005 -> 2.01 ("One Cent").
    words = amount_to_words("2.005", currency="USD", lang="en")
    assert "One Cent" in words, f"Expected ROUND_HALF_UP 2.01, got: {words!r}"

    src = inspect.getsource(amount_to_words)
    assert "ROUND_HALF_UP" in src


def test_amount_words_check_uses_explicit_round_half_up():
    # Numeric 2.005 rounds to 2.01 under ROUND_HALF_UP -> matches "TWO DOLLARS AND ONE CENT".
    res = check_amount_words(
        "2.005",
        "USD",
        "SAY TOTAL USD TWO DOLLARS AND ONE CENT ONLY",
    )
    assert res is None

    # Whereas "TWO DOLLARS ONLY" (2.00) must mismatch 2.01!
    mismatch = check_amount_words(
        "2.005",
        "USD",
        "SAY TOTAL USD TWO DOLLARS ONLY",
    )
    assert mismatch is not None
    assert mismatch["expected_numeric"] == 2.01

    src = inspect.getsource(check_amount_words)
    assert src.count("ROUND_HALF_UP") >= 2


def test_customs_quantize_sites_declare_round_half_up():
    from modules.customs_clearance import adjustment_service, service as cc_service

    adj_src = inspect.getsource(adjustment_service.create_adjustment)
    assert "rounding=ROUND_HALF_UP" in adj_src

    ex_src = inspect.getsource(cc_service._apply_exemption_resolution)
    assert "rounding=ROUND_HALF_UP" in ex_src


# ---------------------------------------------------------------------------
# 3. Schema verification: all 126 core-12 financial columns are Numeric
# ---------------------------------------------------------------------------


def test_all_126_core_financial_columns_are_numeric():
    import database.models  # noqa: F401
    from database.database import Base

    expected: dict[str, tuple[int, int]] = {
        # cargo_insurance_certificates (29)
        "cargo_insurance_certificates.exchange_rate": (20, 8),
        "cargo_insurance_certificates.invoice_value": (20, 6),
        "cargo_insurance_certificates.freight_cost": (20, 6),
        "cargo_insurance_certificates.other_logistics_costs": (20, 6),
        "cargo_insurance_certificates.cif_value": (20, 6),
        "cargo_insurance_certificates.markup_percentage": (20, 8),
        "cargo_insurance_certificates.insured_value": (20, 6),
        "cargo_insurance_certificates.base_rate": (20, 8),
        "cargo_insurance_certificates.war_rate": (20, 8),
        "cargo_insurance_certificates.base_premium": (20, 6),
        "cargo_insurance_certificates.war_strikes_premium": (20, 6),
        "cargo_insurance_certificates.minimum_premium": (20, 6),
        "cargo_insurance_certificates.net_premium": (20, 6),
        "cargo_insurance_certificates.issuance_fee": (20, 6),
        "cargo_insurance_certificates.tax_rate": (20, 8),
        "cargo_insurance_certificates.tax_amount": (20, 6),
        "cargo_insurance_certificates.total_payable_premium": (20, 6),
        "cargo_insurance_certificates.freight_exchange_rate": (20, 8),
        "cargo_insurance_certificates.cif_value_egp": (20, 6),
        "cargo_insurance_certificates.insured_value_egp": (20, 6),
        "cargo_insurance_certificates.net_premium_egp": (20, 6),
        "cargo_insurance_certificates.stamp_duty_egp": (20, 6),
        "cargo_insurance_certificates.specific_tax_egp": (20, 6),
        "cargo_insurance_certificates.supervisory_fees_egp": (20, 6),
        "cargo_insurance_certificates.issuance_fee_egp": (20, 6),
        "cargo_insurance_certificates.total_premium_egp": (20, 6),
        "cargo_insurance_certificates.deemed_insurance_rate": (20, 8),
        "cargo_insurance_certificates.deemed_insurance_amount_egp": (20, 6),
        "cargo_insurance_certificates.cif_premium_rate_pct": (20, 8),
        # clearance_expense_invoices (6)
        "clearance_expense_invoices.amount_fx": (20, 6),
        "clearance_expense_invoices.exchange_rate": (20, 8),
        "clearance_expense_invoices.amount_egp": (20, 6),
        "clearance_expense_invoices.vat_amount": (20, 6),
        "clearance_expense_invoices.wht_amount": (20, 6),
        "clearance_expense_invoices.net_payable_egp": (20, 6),
        # customs_clearance_records (34)
        "customs_clearance_records.cif_base_amount": (20, 6),
        "customs_clearance_records.commercial_cif_base_amount": (20, 6),
        "customs_clearance_records.customs_assessed_cif_egp": (20, 6),
        "customs_clearance_records.customs_assessed_cif_usd": (20, 6),
        "customs_clearance_records.valuation_uplift_amount_egp": (20, 6),
        "customs_clearance_records.customs_exchange_rate": (20, 8),
        "customs_clearance_records.import_duty_amount": (20, 6),
        "customs_clearance_records.vat_amount": (20, 6),
        "customs_clearance_records.schedule_tax_amount": (20, 6),
        "customs_clearance_records.development_fee_amount": (20, 6),
        "customs_clearance_records.customs_service_fees": (20, 6),
        "customs_clearance_records.wht_amount": (20, 6),
        "customs_clearance_records.lab_service_fees": (20, 6),
        "customs_clearance_records.total_duty_payable": (20, 6),
        "customs_clearance_records.estimated_duty_total": (20, 6),
        "customs_clearance_records.actual_duty_total": (20, 6),
        "customs_clearance_records.duty_variance_amount": (20, 6),
        "customs_clearance_records.duty_variance_percentage": (20, 8),
        "customs_clearance_records.revised_exchange_rate": (20, 8),
        "customs_clearance_records.revised_freight_egp": (20, 6),
        "customs_clearance_records.revised_insurance_egp": (20, 6),
        "customs_clearance_records.revised_unloading_egp": (20, 6),
        "customs_clearance_records.revised_duty_rate": (20, 8),
        "customs_clearance_records.revised_extra_fees_egp": (20, 6),
        "customs_clearance_records.revised_cif_egp": (20, 6),
        "customs_clearance_records.revised_import_duty_egp": (20, 6),
        "customs_clearance_records.revised_vat_egp": (20, 6),
        "customs_clearance_records.revised_total_duties_egp": (20, 6),
        "customs_clearance_records.delivery_order_fees": (20, 6),
        "customs_clearance_records.duty_paid_amount": (20, 6),
        "customs_clearance_records.demurrage_storage_fees": (20, 6),
        "customs_clearance_records.total_clearance_expenses_egp": (20, 6),
        "customs_clearance_records.total_port_expenses_egp": (20, 6),
        "customs_clearance_records.total_handling_expenses_egp": (20, 6),
        # demurrage_policies (1)
        "demurrage_policies.port_storage_daily_rate_egp": (20, 8),
        # demurrage_trackings (5)
        "demurrage_trackings.total_demurrage_fx": (20, 6),
        "demurrage_trackings.total_detention_fx": (20, 6),
        "demurrage_trackings.total_storage_egp": (20, 6),
        "demurrage_trackings.exchange_rate": (20, 8),
        "demurrage_trackings.total_cost_egp": (20, 6),
        # terminal_storage_rates (1)
        "terminal_storage_rates.imo_rate_multiplier": (20, 8),
        # budget_variance_logs (5)
        "budget_variance_logs.old_value": (20, 6),
        "budget_variance_logs.new_value": (20, 6),
        "budget_variance_logs.variance_amount": (20, 6),
        "budget_variance_logs.variance_percentage": (20, 8),
        "budget_variance_logs.threshold_percentage": (20, 8),
        # import_budget_approvals (8)
        "import_budget_approvals.invoice_amount_egp": (20, 6),
        "import_budget_approvals.invoice_amount_foreign": (20, 6),
        "import_budget_approvals.freight_cost_egp": (20, 6),
        "import_budget_approvals.freight_cost_foreign": (20, 6),
        "import_budget_approvals.customs_duties_egp": (20, 6),
        "import_budget_approvals.clearance_inland_egp": (20, 6),
        "import_budget_approvals.exchange_rate": (20, 8),
        "import_budget_approvals.total_budget_egp": (20, 6),
        # payment_request_sessions (13)
        "payment_request_sessions.requested_amount": (20, 6),
        "payment_request_sessions.advance_percentage": (20, 8),
        "payment_request_sessions.exchange_rate": (20, 8),
        "payment_request_sessions.requested_amount_egp": (20, 6),
        "payment_request_sessions.swift_transferred_amount": (20, 6),
        "payment_request_sessions.swift_variance_amount": (20, 6),
        "payment_request_sessions.gross_transferred_amount": (20, 6),
        "payment_request_sessions.our_bank_commission_amount": (20, 6),
        "payment_request_sessions.our_bank_commission_egp": (20, 6),
        "payment_request_sessions.supplier_deducted_fee_amount": (20, 6),
        "payment_request_sessions.net_received_amount": (20, 6),
        "payment_request_sessions.paid_amount_egp": (20, 6),
        "payment_request_sessions.paid_exchange_rate": (20, 8),
        # financial_settlement_records (4)
        "financial_settlement_records.total_fob_egp": (20, 6),
        "financial_settlement_records.total_expenses_egp": (20, 6),
        "financial_settlement_records.total_landed_cost_egp": (20, 6),
        "financial_settlement_records.average_markup_factor": (20, 8),
        # shipment_bookings (5)
        "shipment_bookings.stripping_fees_egp": (20, 6),
        "shipment_bookings.total_freight_cost_usd": (20, 6),
        "shipment_bookings.original_freight_cost_usd": (20, 6),
        "shipment_bookings.cost_savings_usd": (20, 6),
        "shipment_bookings.cost_variance_usd": (20, 6),
        # inland_transport_bookings (4)
        "inland_transport_bookings.transport_fare_egp": (20, 6),
        "inland_transport_bookings.waiting_rate_amount": (20, 8),
        "inland_transport_bookings.waiting_cost_amount": (20, 6),
        "inland_transport_bookings.waiting_cost_egp": (20, 6),
        # supplier_refunds (2)
        "supplier_refunds.amount": (20, 6),
        "supplier_refunds.received_amount": (20, 6),
        # supplier_credit_overrides (4)
        "supplier_credit_overrides.limit_amount": (20, 6),
        "supplier_credit_overrides.utilization_amount": (20, 6),
        "supplier_credit_overrides.requested_amount": (20, 6),
        "supplier_credit_overrides.projected_amount": (20, 6),
        # supplier_ledger_entries (4)
        "supplier_ledger_entries.amount_fx": (20, 6),
        "supplier_ledger_entries.exchange_rate": (20, 8),
        "supplier_ledger_entries.amount_egp": (20, 6),
        "supplier_ledger_entries.open_amount_fx": (20, 6),
        # suppliers (1)
        "suppliers.credit_limit": (20, 6),
    }

    assert len(expected) == 126
    for fqname, (prec, scale) in expected.items():
        tbl_name, col_name = fqname.split(".")
        assert tbl_name in Base.metadata.tables, f"Missing table {tbl_name}"
        col = Base.metadata.tables[tbl_name].columns[col_name]
        assert isinstance(col.type, Numeric), f"{fqname} is {type(col.type)}, expected Numeric"
        assert col.type.precision == prec, f"{fqname} precision={col.type.precision}, expected {prec}"
        assert col.type.scale == scale, f"{fqname} scale={col.type.scale}, expected {scale}"


# ---------------------------------------------------------------------------
# 4. Review regression tests (6 HIGH Decimal/float crashes + 2 MEDIUM fixes)
# ---------------------------------------------------------------------------


def test_review_high1_clearance_invoice_aggregator_decimal_fx():
    from types import SimpleNamespace
    from modules.financial_settlement.settlement_invoice_aggregators import aggregate_clearance_invoices

    class _FakeFx:
        def rate(self, currency, ref_date=None, item_ref=None):
            return 50.0

    def _make_inv(currency, amount_fx, exchange_rate, amount_egp=None):
        return SimpleNamespace(
            invoice_id=1,
            invoice_number="INV-CL-1",
            invoice_code="CLI-2026-0001",
            expense_category="BROKER_FEE",
            provider_id=None,
            provider_name="Broker Co",
            provider=None,
            vat_included=False,
            currency=currency,
            amount_fx=amount_fx,
            exchange_rate=exchange_rate,
            amount_egp=amount_egp,
            vat_amount=Decimal("0.000000"),
            wht_amount=Decimal("0.000000"),
            wht_deducted=False,
            wht_subject=None,
            net_payable_egp=Decimal("0.000000"),
            payment_status="Unpaid",
            payment_ref=None,
            invoice_date=None,
            notes=None,
            is_active=True,
        )

    class _FakeQuery:
        def __init__(self, rows):
            self._rows = rows

        def filter(self, *args, **kwargs):
            return self

        def all(self):
            return self._rows

    class _FakeDB:
        def __init__(self, rows):
            self._rows = rows

        def query(self, *args, **kwargs):
            return _FakeQuery(self._rows)

    inv_egp = _make_inv("EGP", Decimal("123.450000"), Decimal("1.00000000"), None)
    inv_stored = _make_inv("USD", Decimal("10.000000"), Decimal("48.50000000"), None)
    inv_resolved = _make_inv("EUR", Decimal("20.000000"), Decimal("0.00000000"), None)
    messages = []
    warnings = []
    items = aggregate_clearance_invoices(
        _FakeDB([inv_egp, inv_stored, inv_resolved]),
        1,
        _FakeFx(),
        SimpleNamespace(import_file_code="IMP-1"),
        messages,
        warnings,
        preview=True,
    )
    assert [i.amount_egp for i in items] == [123.45, 485.0, 1000.0]


def test_review_high2_demurrage_settlement_rows_decimal():
    from types import SimpleNamespace
    from modules.demurrage_detention.demurrage_calculation_service import _settlement_rows

    tracking = SimpleNamespace(
        tracking_code="DEM-2026-0001",
        carrier_name="Maersk",
        port_name="Alexandria",
        bill_of_lading_no="BL-123",
        currency="USD",
        exchange_rate=Decimal("50.00000000"),
        total_demurrage_fx=Decimal("100.250000"),
        total_detention_fx=Decimal("50.750000"),
        total_storage_egp=Decimal("1200.000000"),
        ancillary_fees=[],
    )
    rows = _settlement_rows(tracking)
    assert rows[0]["amount_fx"] == 151.0
    assert rows[0]["amount_egp"] == 7550.0
    assert rows[1]["amount_egp"] == 1200.0


def test_s5_demurrage_simulate_accepts_decimal_policy_rate_and_fx():
    from datetime import date
    from modules.demurrage_detention.demurrage_calculation_service import (
        simulate_demurrage_and_detention,
    )
    from modules.demurrage_detention.schemas import DemurrageSimulationRequest

    base = DemurrageSimulationRequest(
        carrier_name="Maersk",
        container_type="40ft High Cube",
        containers_count=1,
        demurrage_free_days=5,
        detention_free_days=7,
        port_storage_free_days=7,
        port_storage_daily_rate_egp=250.0,
        discharge_date=date(2026, 1, 1),
        calculation_date=date(2026, 1, 15),
        currency="USD",
        exchange_rate=50.0,
    )
    req = base.model_copy(update={
        "port_storage_daily_rate_egp": Decimal("250.00000000"),
        "exchange_rate": Decimal("50.00000000"),
    })
    res = simulate_demurrage_and_detention(req)
    assert res.storage_fee_egp == 1750.0
    assert res.total_cost_egp > 0


def test_review_high3_lifecycle_tracking_demurrage_decimal():
    from types import SimpleNamespace
    from modules.common.decimal_money import to_decimal

    dem = SimpleNamespace(
        total_demurrage_fx=Decimal("100.500000"),
        total_detention_fx=Decimal("25.250000"),
        total_cost_egp=Decimal("6287.500000"),
    )
    # Also ensure the module source uses to_decimal for both fields (no Decimal + 0.0 crash).
    from modules.lifecycle_board import lifecycle_tracking_service
    src = inspect.getsource(lifecycle_tracking_service.get_live_logistics_tracking_service)
    assert "to_decimal(dem.total_demurrage_fx) + to_decimal(dem.total_detention_fx)" in src
    assert "to_decimal(dem.total_cost_egp)" in src
    assert float(to_decimal(dem.total_demurrage_fx) + to_decimal(dem.total_detention_fx)) == 125.75


def test_review_high4_cargo_insurance_damage_claim_eligibility_decimal():
    from types import SimpleNamespace
    from modules.cargo_insurance.service import CargoInsuranceService

    cert = SimpleNamespace(
        is_uninsured=False,
        status="ISSUED",
        policy_number="POL-1",
        certificate_code="INS-1",
        insurance_company_name="Misr Insurance",
        insured_value_egp=Decimal("0.000000"),
        insured_value=Decimal("1100.000000"),
        exchange_rate=Decimal("49.50000000"),
    )
    imp = SimpleNamespace(import_file_id=1, is_uninsured=False)

    class _FakeQuery:
        def filter(self, *args, **kwargs):
            return self

        def first(self):
            return imp

    class _FakeDB:
        def query(self, *args, **kwargs):
            return _FakeQuery()

    svc = CargoInsuranceService(_FakeDB())
    svc.repo = SimpleNamespace(get_active_for_file=lambda _fid: cert)
    res = svc.validate_damage_claim_eligibility(1)
    assert res.eligible is True
    assert res.max_claim_limit_egp == 54450.0


def test_review_high5_declaration_46_valuation_fields_decimal():
    from types import SimpleNamespace
    from modules.customs_clearance.declaration_46_service import apply_declaration_46_valuation_fields

    record = SimpleNamespace(
        commercial_cif_base_amount=Decimal("100000.000000"),
        customs_assessed_cif_egp=Decimal("125500.550000"),
        cif_base_amount=Decimal("100000.000000"),
        customs_assessed_cif_usd=None,
        is_valuation_uplifted=False,
        valuation_uplift_amount_egp=None,
        valuation_uplift_reason=None,
    )
    payload = SimpleNamespace(
        commercial_cif_base_amount=None,
        customs_assessed_cif_egp=130000.25,
        customs_assessed_cif_usd=None,
        is_valuation_uplifted=None,
        valuation_uplift_amount_egp=None,
        valuation_uplift_reason="Ref pricing",
    )
    apply_declaration_46_valuation_fields(record, payload)
    assert record.is_valuation_uplifted is True
    assert record.valuation_uplift_amount_egp == Decimal("30000.25")
    assert record.cif_base_amount == Decimal("130000.25")


def test_review_high6_customs_clearance_service_uplift_uses_to_decimal():
    from modules.customs_clearance import service as cc_service

    upd_src = inspect.getsource(cc_service.update_customs_clearance_service)
    assert "to_decimal(target.customs_assessed_cif_egp) - to_decimal(target.commercial_cif_base_amount)" in upd_src
    reg_src = inspect.getsource(cc_service.register_customs_declaration_46_service)
    assert "to_decimal(record.customs_assessed_cif_egp) - to_decimal(record.commercial_cif_base_amount)" in reg_src


def test_review_medium7_migration_restores_sqlite_pragma_foreign_keys():
    import importlib.util
    import pathlib
    import sqlalchemy as sa
    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    mig_path = (
        pathlib.Path(__file__).resolve().parents[2]
        / "alembic"
        / "versions"
        / "f8a0b2c4d6e9_m4_core_financial_float_to_numeric.py"
    )
    spec = importlib.util.spec_from_file_location("m4_mig_mod", mig_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    eng = sa.create_engine("sqlite:///:memory:")
    with eng.connect() as conn:
        conn.execute(sa.text("PRAGMA foreign_keys = ON"))
        conn.execute(sa.text("CREATE TABLE suppliers (id INTEGER PRIMARY KEY, credit_limit FLOAT)"))
        conn.execute(
            sa.text(
                "CREATE TABLE purchase_orders (id INTEGER PRIMARY KEY, supplier_id INTEGER REFERENCES suppliers(id))"
            )
        )
        conn.execute(sa.text("INSERT INTO suppliers (id, credit_limit) VALUES (1, 2500.5)"))
        conn.commit()
        assert conn.execute(sa.text("PRAGMA foreign_keys")).scalar() == 1

        ctx = MigrationContext.configure(conn, opts={"render_as_batch": True, "transaction_per_migration": True})
        mod.op = Operations(ctx)
        with ctx.begin_transaction():
            mod.upgrade()
        assert conn.execute(sa.text("PRAGMA foreign_keys")).scalar() == 1
        assert conn.execute(sa.text("SELECT credit_limit FROM suppliers WHERE id = 1")).scalar() == 2500.5

        with ctx.begin_transaction():
            mod.downgrade()
        assert conn.execute(sa.text("PRAGMA foreign_keys")).scalar() == 1
        assert conn.execute(sa.text("SELECT credit_limit FROM suppliers WHERE id = 1")).scalar() == 2500.5


def test_review_medium8_allocate_all_negative_with_trailing_zero():
    # Positive deficit with no positive items must credit the last non-zero item (-5.00),
    # never a trailing 0.00 item.
    out = allocate_remainder_to_last(
        [Decimal("-10.00"), Decimal("-5.00"), Decimal("0.00")],
        Decimal("-14.99"),
    )
    assert out == [Decimal("-10.00"), Decimal("-4.99"), Decimal("0.00")]
    assert sum(out) == Decimal("-14.99")
    assert out[2] == Decimal("0.00")
