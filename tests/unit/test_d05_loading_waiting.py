"""
Unit tests for Batch 5 Stage 1 — D05 Loading Waiting / Detention (separate from inland freight).

Covers:
1. Missing any required term -> `UNDETERMINED`, cost=None (NEVER 0).
2. All 4 rounding rules: `EXACT`, `CEIL_30MIN`, `CEIL_HOUR`, `CEIL_DAY`.
3. `HOUR` vs `DAY` unit calculation.
4. Invalid ranges (end < arrival), negative allowance/rate, non-finite floats, invalid enum values rejected.
5. `aggregate_inland_transport_invoices` emits separate `TR-WAIT-{id}` line item distinct from
   `transport_fare_egp`, and ignores legacy NULL rows cleanly.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import database.models  # noqa: F401
from database.database import Base
from modules.currencies.model import Currency, ExchangeRate
from modules.financial_settlement.landed_cost_engine_service import (
    actual_expense_bucket,
    calculate_landed_cost_engine,
)
from modules.financial_settlement.odoo_export_service import classify_odoo_cost_category
from modules.financial_settlement.settlement_invoice_aggregators import aggregate_inland_transport_invoices
from modules.import_files.model import ImportFile
from modules.inland_transport.model import InlandTransportBooking
from modules.inland_transport.schemas import InlandLoadingWaitingSubmit
from modules.inland_transport.service import record_loading_waiting_service
from modules.inland_transport.waiting_calculator import calculate_loading_waiting


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    try:
        usd = Currency(currency_id=1, currency_code="USD", currency_name="USD", currency_symbol="$", is_active=True)
        session.add(usd)
        session.flush()
        session.add(
            ExchangeRate(
                currency_id=usd.currency_id,
                effective_date=datetime.now(timezone.utc).date(),
                commercial_rate=50.0,
                customs_rate=49.5,
                is_active=True,
            )
        )
        session.commit()
        yield session
    finally:
        session.close()


def _base_booking(db, *, code="TR-D05-001", fare=3000.0):
    imp = ImportFile(
        import_file_code=f"IMP-{code}",
        company_name="Test Co",
        supplier_name="Supplier",
        status="Open",
        is_active=True,
    )
    db.add(imp)
    db.flush()
    now = datetime(2026, 12, 20, 8, 0, tzinfo=timezone.utc)
    bk = InlandTransportBooking(
        transport_code=code,
        import_file_id=imp.import_file_id,
        waybill_number=f"WB-{code}",
        carrier_name="Delta Trucking",
        truck_plate_number="ABC 123",
        truck_type="FLATBED",
        driver_name="Ahmed",
        driver_phone="01000000000",
        pickup_port_location="Alexandria Port",
        destination_warehouse="6th October WH",
        planned_departure_at=now,
        expected_arrival_at=now + timedelta(hours=5),
        transport_fare_egp=fare,
        status="Booking Confirmed",
        is_active=True,
    )
    db.add(bk)
    db.commit()
    db.refresh(bk)
    return imp, bk


def test_missing_term_returns_undetermined_never_zero():
    t0 = datetime(2026, 12, 20, 8, 0, tzinfo=timezone.utc)
    t1 = t0 + timedelta(hours=5)

    for missing_key in (
        "loading_arrival_at",
        "loading_end_at",
        "waiting_free_allowance_minutes",
        "waiting_rate_amount",
        "waiting_rate_unit",
        "waiting_rounding_rule",
        "waiting_currency",
    ):
        kwargs = dict(
            loading_arrival_at=t0,
            loading_end_at=t1,
            waiting_free_allowance_minutes=60,
            waiting_rate_amount=200.0,
            waiting_rate_unit="HOUR",
            waiting_rounding_rule="EXACT",
            waiting_currency="EGP",
        )
        kwargs[missing_key] = None
        res = calculate_loading_waiting(**kwargs)
        assert res.waiting_term_status == "UNDETERMINED"
        assert res.waiting_cost_amount is None
        assert res.waiting_cost_egp is None
        assert missing_key in res.missing_terms


@pytest.mark.parametrize(
    "rule,rate_unit,rate,expected_cost",
    [
        # total=155m, allowance=60m -> chargeable=95m
        ("EXACT", "HOUR", 120.0, 190.0),       # 95/60 * 120 = 190.0
        ("CEIL_30MIN", "HOUR", 120.0, 240.0),  # 120m = 2h * 120 = 240.0
        ("CEIL_HOUR", "HOUR", 120.0, 240.0),   # 120m = 2h * 120 = 240.0
        ("CEIL_DAY", "DAY", 1000.0, 1000.0),   # 1440m = 1d * 1000 = 1000.0
        ("EXACT", "DAY", 1440.0, 95.0),        # 95/1440 * 1440 = 95.0
    ],
)
def test_rounding_rules_and_units(rule, rate_unit, rate, expected_cost):
    t0 = datetime(2026, 12, 20, 8, 0, tzinfo=timezone.utc)
    t1 = t0 + timedelta(minutes=155)
    res = calculate_loading_waiting(
        loading_arrival_at=t0,
        loading_end_at=t1,
        waiting_free_allowance_minutes=60,
        waiting_rate_amount=rate,
        waiting_rate_unit=rate_unit,
        waiting_rounding_rule=rule,
        waiting_currency="EGP",
    )
    assert res.waiting_term_status == "CALCULATED"
    assert res.waiting_cost_amount == pytest.approx(expected_cost, abs=0.01)
    assert res.waiting_cost_egp == pytest.approx(expected_cost, abs=0.01)


@pytest.mark.parametrize(
    "bad_kwargs",
    [
        dict(loading_end_at=datetime(2026, 12, 20, 7, 0, tzinfo=timezone.utc)),
        dict(waiting_free_allowance_minutes=-1),
        dict(waiting_rate_amount=-10.0),
        dict(waiting_rate_amount=float("nan")),
        dict(waiting_rate_amount=float("inf")),
        dict(waiting_rate_unit="WEEK"),
        dict(waiting_rounding_rule="FLOOR_HOUR"),
    ],
)
def test_invalid_terms_rejected(bad_kwargs):
    t0 = datetime(2026, 12, 20, 8, 0, tzinfo=timezone.utc)
    kwargs = dict(
        loading_arrival_at=t0,
        loading_end_at=t0 + timedelta(hours=3),
        waiting_free_allowance_minutes=60,
        waiting_rate_amount=100.0,
        waiting_rate_unit="HOUR",
        waiting_rounding_rule="EXACT",
        waiting_currency="EGP",
    )
    kwargs.update(bad_kwargs)
    with pytest.raises(ValueError):
        calculate_loading_waiting(**kwargs)


def test_separate_settlement_line_item_and_legacy_null_tolerance(db_session):
    imp_wait, bk_wait = _base_booking(db_session, code="TR-WAIT-1", fare=5000.0)
    t0 = datetime(2026, 12, 20, 8, 0, tzinfo=timezone.utc)
    updated = record_loading_waiting_service(
        db_session,
        bk_wait.transport_id,
        InlandLoadingWaitingSubmit(
            loading_arrival_at=t0,
            loading_end_at=t0 + timedelta(hours=3),
            waiting_free_allowance_minutes=60,
            waiting_rate_amount=10.0,
            waiting_rate_unit="HOUR",
            waiting_currency="USD",
            waiting_rounding_rule="EXACT",
            waiting_document_ref="WAIT-SLIP-99",
            waiting_document_url="https://docs.example/wait-99.pdf",
        ),
        user="ops",
    )
    assert updated.transport_fare_egp == 5000.0  # untouched!
    assert updated.waiting_term_status == "CALCULATED"
    assert updated.waiting_cost_amount == 20.0
    assert updated.waiting_cost_egp == 1000.0  # 20 USD * 50.0

    messages = []
    wht_warnings = []
    items = aggregate_inland_transport_invoices(db_session, imp_wait.import_file_id, imp_wait, messages, wht_warnings)
    by_id = {it.invoice_id: it for it in items}
    assert f"TR-{bk_wait.transport_id}" in by_id
    assert f"TR-WAIT-{bk_wait.transport_id}" in by_id
    assert by_id[f"TR-{bk_wait.transport_id}"].category == "Inland Trucking"
    assert by_id[f"TR-{bk_wait.transport_id}"].amount_egp == 5000.0
    wait_item = by_id[f"TR-WAIT-{bk_wait.transport_id}"]
    assert wait_item.category == "Inland Transport - Loading Waiting"
    assert "detention" not in wait_item.category.lower()
    assert not any("\u0600" <= ch <= "\u06FF" for ch in wait_item.category)
    assert wait_item.amount_egp == 1000.0
    assert wait_item.invoice_no == "WAIT-SLIP-99"

    # FIX-08: Both new label and legacy label map strictly to Inland Transport (never Demurrage & Storage)
    assert actual_expense_bucket(wait_item.category, wait_item.party_type) == "Inland Transport"
    assert actual_expense_bucket("Loading Waiting / Detention", "TRANSPORT") == "Inland Transport"
    assert actual_expense_bucket("Loading Waiting", "TRANSPORT") == "Inland Transport"

    # Engine allocates Loading Waiting to allocated_transport_egp (never allocated_demurrage_egp)
    calc = calculate_landed_cost_engine(
        [
            {
                "invoice_no": wait_item.invoice_no,
                "category": wait_item.category,
                "party_type": wait_item.party_type,
                "amount_egp": wait_item.amount_egp,
                "allocation_rule": "Value-Based",
            }
        ],
        [
            {
                "item_code": "ITM-01",
                "item_name": "Item",
                "qty": 1,
                "gross_weight_kg": 100.0,
                "cbm": 1.0,
                "fob_unit_egp": 10000.0,
                "fob_total_egp": 10000.0,
            }
        ],
    )
    assert calc["item_landed_costs"][0]["allocated_transport_egp"] == 1000.0
    assert calc["item_landed_costs"][0]["allocated_demurrage_egp"] == 0.0

    # Odoo classification maps the new label to Transport
    assert classify_odoo_cost_category(wait_item.category) == "Transport"

    # Legacy NULL waiting row emits ONLY freight line item (no bogus 0 waiting line)
    imp_leg, bk_leg = _base_booking(db_session, code="TR-LEG-1", fare=2500.0)
    leg_items = aggregate_inland_transport_invoices(db_session, imp_leg.import_file_id, imp_leg, [], [])
    assert [it.invoice_id for it in leg_items] == [f"TR-{bk_leg.transport_id}"]


def test_calculated_non_egp_waiting_missing_fx_emits_warning_no_line(db_session):
    imp, bk = _base_booking(db_session, code="TR-NOFX-1", fare=1500.0)
    t0 = datetime(2026, 12, 20, 8, 0, tzinfo=timezone.utc)
    # EUR has no ExchangeRate row seeded in fixture
    updated = record_loading_waiting_service(
        db_session,
        bk.transport_id,
        InlandLoadingWaitingSubmit(
            loading_arrival_at=t0,
            loading_end_at=t0 + timedelta(hours=3),
            waiting_free_allowance_minutes=60,
            waiting_rate_amount=25.0,
            waiting_rate_unit="HOUR",
            waiting_currency="EUR",
            waiting_rounding_rule="EXACT",
            waiting_document_ref="WAIT-EUR-1",
        ),
        user="ops",
    )
    assert updated.waiting_term_status == "CALCULATED"
    assert updated.waiting_cost_amount == 50.0
    assert updated.waiting_cost_egp is None

    messages = []
    items = aggregate_inland_transport_invoices(db_session, imp.import_file_id, imp, messages, [])
    assert [it.invoice_id for it in items] == [f"TR-{bk.transport_id}"]
    fx_warnings = [m for m in messages if m.code == "SETTLEMENT_FX_RATE_MISSING"]
    assert len(fx_warnings) == 1
    assert fx_warnings[0].severity == "warning"
    assert fx_warnings[0].params["currency"] == "EUR"
    assert fx_warnings[0].params["item_ref"] == "WAIT-EUR-1"
    assert "on_date" in fx_warnings[0].params
