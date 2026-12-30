"""Targeted regression tests for M2 rounded 2dp item sum drift (0.01) parity violations.

Covers all 11 confirmed repro cases from F:\\wt\\tmp\\m2-parity\\repro_m2_failures.py:
- 4 calculate_landed_cost_engine cases (7 Weight-Based, 7 Equal, 3 Equal 100.00, 3 Equal 10.00)
- 7 CLO-02 calculate_actual_landed_cost_service cases (3/7 x Value/Weight/Volume/Equal)

Plus edge cases: negative adjustment rows, fractional FOB totals, component/bucket
consistency, determinism, and zero negative unit costs.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import main  # noqa: F401 - register all SQLAlchemy models
from database.database import Base
from modules.auth.seed_rbac import seed_rbac
from modules.cargo_insurance.model import CargoInsuranceCertificate
from modules.currencies.model import Currency, ExchangeRate
from modules.currencies.service import clear_currency_cache
from modules.customs_clearance.model import ClearanceExpenseInvoice, CustomsClearanceRecord
from modules.customs_tariff.model import CustomsTariff
from modules.demurrage_detention.model import DemurrageTracking
from modules.financial_settlement.actual_settlement_service import (
    calculate_actual_landed_cost_service,
)
from modules.financial_settlement.landed_cost_engine_service import (
    calculate_landed_cost_engine,
)
from modules.financial_settlement.schemas import ActualLandedCostCalculationRequest
from modules.freight_booking.model import ShipmentBooking
from modules.import_companies.model import ImportCompany
from modules.import_files.model import ImportFile
from modules.incoterms.model import Incoterm
from modules.inland_transport.model import InlandTransportBooking
from modules.projects.model import Project
from modules.purchase_orders.model import POLineItem, PurchaseOrder
from modules.suppliers.model import Supplier


def _d2(val: float | Decimal) -> Decimal:
    return Decimal(f"{round(float(val), 2):.2f}")


@pytest.fixture
def env():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(autocommit=False, autoflush=False, bind=engine)()
    clear_currency_cache()
    seed_rbac(db)
    today = date.today()
    usd = Currency(currency_code="USD", currency_name="US Dollar", currency_symbol="$", is_active=True)
    egp = Currency(
        currency_code="EGP",
        currency_name="Egyptian Pound",
        currency_symbol="EGP",
        is_base_currency=True,
        is_active=True,
    )
    db.add_all([usd, egp])
    db.flush()
    db.add(
        ExchangeRate(
            currency_id=usd.currency_id,
            effective_date=today,
            commercial_rate=50.0,
            customs_rate=50.0,
            is_active=True,
        )
    )
    fob = Incoterm(incoterm_code="FOB", incoterm_name="Free On Board", is_active=True)
    db.add(fob)
    company = ImportCompany(
        importer_name="Alloc Cents Co",
        vat_id="200183044",
        registration_number="112233",
        address="Cairo",
        country="Egypt",
        importer_id="100200300",
        importer_id_expiry=date(2029, 1, 1),
        vat_id_expiry=date(2029, 1, 1),
        registration_expiry=date(2029, 1, 1),
    )
    supplier = Supplier(
        supplier_code="SUP-AC",
        company_name="Alloc Cents Supplier",
        supplier_type="Manufacturer",
        registration_type="Factory",
        foreign_exporter_id="EXP-AC",
        foreign_exporter_country="Germany",
        foreign_exporter_country_code="DE",
        address="Hamburg",
        currency="USD",
        payment_terms="Net 60",
        is_active=True,
    )
    db.add_all([company, supplier])
    db.flush()
    project = Project(
        project_code="PRJ-AC",
        project_name="Alloc Cents Project",
        project_owner="QA",
        company_id=company.company_id,
        supplier_id=supplier.supplier_id,
        incoterm_id=fob.incoterm_id,
        is_active=True,
    )
    db.add(project)
    db.add(
        CustomsTariff(
            hs_code="8471.30.00",
            hs_description="Laptops",
            customs_duty_rate=Decimal("10.00"),
            vat_rate=Decimal("14.00"),
            schedule_tax_rate=Decimal("0.00"),
            development_fee_rate=Decimal("0.00"),
            import_fee_rate=Decimal("0.00"),
            customs_service_fee_rate=Decimal("1.00"),
            effective_from=date(2025, 1, 1),
            is_active=True,
        )
    )
    db.commit()
    try:
        yield {
            "db": db,
            "usd": usd,
            "fob": fob,
            "company": company,
            "supplier": supplier,
            "project": project,
            "today": today,
        }
    finally:
        db.close()
        clear_currency_cache()
        engine.dispose()


def _seed_clo02_items(env, n_items: int, rule: str):
    db, today = env["db"], env["today"]
    po_items = [
        (
            f"ITM-{i+1}",
            f"Item {i+1}",
            float(i + 1),
            100.0 + i * 17.0,
            round(float(i + 1) * (100.0 + i * 17.0), 2),
            13.0 + i * 7.0,
            1.1 + i * 0.3,
        )
        for i in range(n_items)
    ]
    total_fob_usd = round(sum(r[4] for r in po_items), 2)
    imp = ImportFile(
        import_file_code=f"IMP-AC-{n_items}-{rule[0]}",
        company_id=env["company"].company_id,
        company_name=env["company"].importer_name,
        supplier_id=env["supplier"].supplier_id,
        supplier_name=env["supplier"].company_name,
        incoterm_code="FOB",
        estimated_cost=total_fob_usd,
        estimated_cost_currency="USD",
        payment_term="ADVANCE_PAYMENT",
        file_opening_date=today,
        form46_date=today,
        broker_name="Broker",
        invoices_data=[
            {
                "invoice_no": f"INV-AC-{n_items}-{rule[0]}",
                "invoice_date": today.isoformat(),
                "amount": total_fob_usd,
                "currency": "USD",
                "exchange_rate": 50.0,
                "payment_status": "PAID",
            }
        ],
        is_active=True,
    )
    db.add(imp)
    db.flush()
    po = PurchaseOrder(
        po_number=f"PO-AC-{n_items}-{rule[0]}",
        import_file_id=imp.import_file_id,
        project_id=env["project"].project_id,
        company_id=env["company"].company_id,
        supplier_id=env["supplier"].supplier_id,
        incoterm_id=env["fob"].incoterm_id,
        currency_id=env["usd"].currency_id,
        total_amount_fob=total_fob_usd,
        country_of_origin="DE",
        status="Approved",
        is_active=True,
    )
    db.add(po)
    db.flush()
    for code, desc, qty, price, total, weight, cbm in po_items:
        db.add(
            POLineItem(
                po_id=po.po_id,
                item_code=code,
                description_ar=desc,
                quantity=qty,
                unit_price=price,
                total_price=total,
                gross_weight_kg=weight,
                total_cbm=cbm,
                country_of_origin="DE",
            )
        )
    db.add(
        ShipmentBooking(
            booking_code=f"FRT-AC-{n_items}-{rule[0]}",
            booking_confirmation_no=f"BKG-AC-{n_items}-{rule[0]}",
            bill_of_lading_no=f"BL-AC-{n_items}",
            import_file_id=imp.import_file_id,
            freight_forwarder_name="Line",
            total_freight_cost_usd=3000.0,
            booking_confirmation_date=datetime.now(timezone.utc),
            status="Confirmed",
            is_active=True,
        )
    )
    db.add(
        CargoInsuranceCertificate(
            certificate_code=f"INS-AC-{n_items}-{rule[0]}",
            policy_number=f"POL-AC-{n_items}-{rule[0]}",
            import_file_id=imp.import_file_id,
            insurance_company_name="Ins",
            insured_entity_name="Co",
            currency="USD",
            exchange_rate=50.0,
            total_payable_premium=200.0,
            port_of_loading="HAM",
            port_of_discharge="ALX",
            is_active=True,
        )
    )
    cif_egp = total_fob_usd * 50.0
    duty = round(cif_egp * 0.10, 2)
    ats = round(cif_egp * 0.01, 2)
    vat = round((cif_egp + duty) * 0.14, 2)
    tot = round(duty + ats + vat, 2)
    db.add(
        CustomsClearanceRecord(
            clearance_code=f"CLR-AC-{n_items}-{rule[0]}",
            import_file_id=imp.import_file_id,
            declaration_46_no=f"D46-AC-{n_items}-{rule[0]}",
            actual_duty_source="NAFEZA_ACTUAL",
            actual_duty_total=tot,
            total_duty_payable=tot,
            duty_paid_amount=tot,
            import_duty_amount=duty,
            customs_service_fees=ats,
            vat_amount=vat,
            delivery_order_fees=15000.0,
            delivery_order_number="DO-1",
            status="Final Release Granted",
            is_active=True,
        )
    )
    db.add(
        ClearanceExpenseInvoice(
            invoice_code=f"ICLR-AC-{n_items}-{rule[0]}",
            import_file_id=imp.import_file_id,
            provider_name="Brk",
            invoice_number=f"BRK-AC-{n_items}-{rule[0]}",
            expense_category="Customs Brokerage Fees",
            currency="EGP",
            amount_egp=12000.0,
            payment_status="Paid",
            is_active=True,
        )
    )
    db.add(
        InlandTransportBooking(
            transport_code=f"TRP-AC-{n_items}-{rule[0]}",
            waybill_number=f"WB-AC-{n_items}-{rule[0]}",
            import_file_id=imp.import_file_id,
            carrier_name="Trk",
            truck_plate_number="A 1",
            driver_name="D",
            driver_phone="01012345678",
            driver_national_id="29001011234567",
            pickup_port_location="ALX",
            destination_warehouse="CAI",
            planned_departure_at=datetime.now(timezone.utc),
            expected_arrival_at=datetime.now(timezone.utc),
            transport_fare_egp=18000.0,
            status="Delivered",
            is_active=True,
        )
    )
    db.add(
        DemurrageTracking(
            tracking_code=f"DND-AC-{n_items}-{rule[0]}",
            import_file_id=imp.import_file_id,
            import_file_code=imp.import_file_code,
            carrier_name="MSC",
            bill_of_lading_no=f"BL-AC-{n_items}",
            port_name="ALX",
            discharge_date=today,
            currency="EGP",
            exchange_rate=1.0,
            total_cost_egp=5000.0,
            status="Demurrage Incurred",
            is_active=True,
        )
    )
    db.commit()
    return imp


# ==============================================================================
# 1. CLO-02 actual_settlement_service.py — 7/7 repro cases
# ==============================================================================


@pytest.mark.parametrize(
    "n_items,rule",
    [
        (3, "Value-Based"),
        (7, "Value-Based"),
        (3, "Weight-Based"),
        (7, "Weight-Based"),
        (3, "Volume-Based"),
        (3, "Equal"),
        (7, "Equal"),
    ],
)
def test_clo02_exact_zero_cent_reconciliation(env, n_items, rule):
    imp = _seed_clo02_items(env, n_items, rule)
    lc = calculate_actual_landed_cost_service(
        env["db"],
        imp.import_file_id,
        ActualLandedCostCalculationRequest(allocation_preference=rule),
    )

    items_sum = sum(_d2(i.actual_total_landed_cost_egp) for i in lc.items_breakdown)
    header_total = _d2(lc.actual_total_landed_cost_egp)
    assert items_sum == header_total, f"CLO-02 ({n_items}, {rule}): {items_sum} != {header_total}"
    assert _d2(lc.reconciliation_difference_egp) == Decimal("0.00")

    # Expenses sum & per-bucket sums reconcile exactly
    exp_sum = sum(_d2(i.total_allocated_expenses_egp) for i in lc.items_breakdown)
    assert exp_sum == _d2(lc.actual_total_expenses_egp)

    bucket_attr_map = {
        "Freight": "allocated_freight_egp",
        "Insurance": "allocated_insurance_egp",
        "Customs Duty": "allocated_customs_duty_egp",
        "VAT & Taxes": "allocated_vat_egp",
        "Clearance & Port": "allocated_clearance_egp",
        "Inland Transport": "allocated_inland_transport_egp",
        "Demurrage & Storage": "allocated_demurrage_egp",
        "Other & Admin": "allocated_other_egp",
    }
    cats = {c.category: _d2(c.actual_egp) for c in lc.categories_breakdown}
    for cat_name, attr in bucket_attr_map.items():
        b_sum = sum(_d2(getattr(i, attr)) for i in lc.items_breakdown)
        assert b_sum == cats[cat_name], f"Bucket {cat_name}: {b_sum} != {cats[cat_name]}"

    # Vertical per-item consistency & non-negative unit cost
    for item in lc.items_breakdown:
        line_buckets = sum(_d2(getattr(item, attr)) for attr in bucket_attr_map.values())
        assert line_buckets == _d2(item.total_allocated_expenses_egp)
        assert _d2(item.fob_total_egp) + _d2(item.total_allocated_expenses_egp) == _d2(
            item.actual_total_landed_cost_egp
        )
        assert item.actual_unit_landed_cost_egp >= 0.0


# ==============================================================================
# 2. calculate_landed_cost_engine — 4/4 repro cases + edge cases
# ==============================================================================


@pytest.mark.parametrize("rule", ["Weight-Based", "Equal"])
def test_engine_7_items_prime_exact_sum(rule):
    primes = [101.03, 103.07, 107.11, 109.13, 113.17, 127.19, 131.23]
    items = [
        {
            "item_code": f"ITM-{i+1}",
            "qty": i + 1,
            "fob_unit_egp": p,
            "gross_weight_kg": 17.0 + i * 3.0,
            "cbm": 1.3 + i * 0.7,
        }
        for i, p in enumerate(primes)
    ]
    expenses = [
        {
            "invoice_no": "FRT-1",
            "category": "Freight",
            "currency": "EGP",
            "amount_fx": 10000.01,
            "exchange_rate": 1.0,
            "amount_egp": 10000.01,
            "allocation_rule": rule,
        },
        {
            "invoice_no": "CLR-1",
            "category": "Brokerage",
            "currency": "EGP",
            "amount_fx": 3333.37,
            "exchange_rate": 1.0,
            "amount_egp": 3333.37,
            "allocation_rule": rule,
        },
    ]
    res = calculate_landed_cost_engine(expenses, items, incoterm="FOB")
    rounded_sum = sum(_d2(i["total_landed_cost_egp"]) for i in res["item_landed_costs"])
    assert rounded_sum == _d2(res["total_landed_cost_egp"])

    freight_sum = sum(_d2(i["allocated_freight_egp"]) for i in res["item_landed_costs"])
    clearance_sum = sum(_d2(i["allocated_clearance_egp"]) for i in res["item_landed_costs"])
    assert freight_sum == Decimal("10000.01")
    assert clearance_sum == Decimal("3333.37")

    for i in res["item_landed_costs"]:
        buckets = (
            _d2(i["allocated_freight_egp"])
            + _d2(i["allocated_customs_egp"])
            + _d2(i["allocated_clearance_egp"])
            + _d2(i["allocated_transport_egp"])
            + _d2(i["allocated_demurrage_egp"])
            + _d2(i["allocated_other_egp"])
        )
        assert _d2(i["fob_total_egp"]) + buckets == _d2(i["total_landed_cost_egp"])
        assert i["unit_landed_cost_egp"] >= 0.0


@pytest.mark.parametrize("amount", [100.00, 10.00])
def test_engine_3_equal_split_exact_sum(amount):
    items = [
        {"item_code": f"I{i}", "qty": 1, "fob_unit_egp": 100.0, "gross_weight_kg": 10.0, "cbm": 1.0}
        for i in range(3)
    ]
    expenses = [
        {
            "invoice_no": "FRT-1",
            "category": "Freight",
            "currency": "EGP",
            "amount_fx": amount,
            "exchange_rate": 1.0,
            "amount_egp": amount,
            "allocation_rule": "Equal",
        },
    ]
    res = calculate_landed_cost_engine(expenses, items, incoterm="FOB")
    rounded_sum = sum(_d2(i["total_landed_cost_egp"]) for i in res["item_landed_costs"])
    assert rounded_sum == _d2(res["total_landed_cost_egp"])
    # M4 owner directive (remainder-to-last eligible positive item): last item receives the extra +0.01 cent
    totals = [_d2(i["total_landed_cost_egp"]) for i in res["item_landed_costs"]]
    if amount == 100.00:
        assert totals == [Decimal("133.33"), Decimal("133.33"), Decimal("133.34")]
    else:
        assert totals == [Decimal("103.33"), Decimal("103.33"), Decimal("103.34")]


def test_engine_negative_adjustment_exact_sum_and_non_negative_unit_cost():
    items = [
        {"item_code": f"I{i}", "qty": 1, "fob_unit_egp": 100.0, "gross_weight_kg": 10.0, "cbm": 1.0}
        for i in range(3)
    ]
    expenses = [
        {"invoice_no": "FRT-1", "category": "Freight", "currency": "EGP", "amount_egp": 100.00, "allocation_rule": "Equal"},
        {"invoice_no": "ADJ-1", "category": "Freight", "currency": "EGP", "amount_egp": -10.00, "allocation_rule": "Equal"},
    ]
    res = calculate_landed_cost_engine(expenses, items, incoterm="FOB")
    rounded_sum = sum(_d2(i["total_landed_cost_egp"]) for i in res["item_landed_costs"])
    assert rounded_sum == _d2(res["total_landed_cost_egp"]) == Decimal("390.00")
    assert all(i["unit_landed_cost_egp"] >= 0.0 for i in res["item_landed_costs"])


def test_engine_fractional_fob_exact_sum():
    items = [
        {"item_code": f"I{i}", "qty": 1, "fob_unit_egp": 100.003, "gross_weight_kg": 10.0, "cbm": 1.0}
        for i in range(3)
    ]
    expenses = [
        {"invoice_no": "FRT-1", "category": "Freight", "currency": "EGP", "amount_egp": 10.00, "allocation_rule": "Equal"},
    ]
    res = calculate_landed_cost_engine(expenses, items, incoterm="FOB")
    rounded_sum = sum(_d2(i["total_landed_cost_egp"]) for i in res["item_landed_costs"])
    assert rounded_sum == _d2(res["total_landed_cost_egp"])


# ==============================================================================
# 3. Review regressions: O(n), non-negative floor, Decimal tie-break, guards
# ==============================================================================


def test_redistribute_deficit_never_pushes_zero_negative():
    from modules.financial_settlement.landed_cost_engine_service import (
        _redistribute_cents_largest_remainder,
    )

    out = _redistribute_cents_largest_remainder([100.0, 0.0, 0.0], 99.97)
    assert out == [99.97, 0.0, 0.0]

    # Boundary: equal capacity across two items reaching exact zero
    out_zero = _redistribute_cents_largest_remainder([0.02, 0.02, 0.0], 0.0)
    assert out_zero == [0.0, 0.0, 0.0]

    # Case where remaining=3 across [1.00, 0.02, 0.0] drains 0.02 safely without going negative (M4 remainder-to-last):
    # Zero item stays 0.0, last eligible positive item (index 1) yields 0.02 -> 0.0, index 0 yields remaining 0.01 -> 0.99.
    out_band = _redistribute_cents_largest_remainder([1.00, 0.02, 0.0], 0.99)
    assert out_band == [0.99, 0.0, 0.0]
    assert sum(_d2(v) for v in out_band) == Decimal("0.99")
    assert all(v >= 0.0 for v in out_band)


def test_redistribute_large_deficit_is_o_n():
    import time

    from modules.financial_settlement.landed_cost_engine_service import (
        _redistribute_cents_largest_remainder,
    )

    t0 = time.perf_counter()
    pos_out = _redistribute_cents_largest_remainder([0.0, 0.0, 0.0], 50_000_000.0)
    neg_out = _redistribute_cents_largest_remainder([50_000_000.0, 100.0, 0.0], 0.0)
    elapsed = time.perf_counter() - t0

    assert elapsed < 0.5, f"Expected O(n), took {elapsed:.3f}s"
    assert sum(_d2(v) for v in pos_out) == Decimal("50000000.00")
    assert neg_out == [0.0, 0.0, 0.0]


def test_redistribute_decimal_exact_tie_break():
    from modules.financial_settlement.landed_cost_engine_service import (
        _redistribute_cents_largest_remainder,
    )

    # M4 owner directive: pure Decimal ROUND_FLOOR + remainder assigned to the last eligible positive item.
    out = _redistribute_cents_largest_remainder([185.185, 555.555], 740.75)
    assert out == [185.18, 555.57]
    assert sum(_d2(v) for v in out) == Decimal("740.75")

    # Exact 1-cent remainder goes to the last eligible positive item deterministically regardless of order.
    out_tie = _redistribute_cents_largest_remainder([185.185, 555.555], 740.74)
    assert out_tie == [185.18, 555.56]
    assert sum(_d2(v) for v in out_tie) == Decimal("740.74")
    out_tie_rev = _redistribute_cents_largest_remainder([555.555, 185.185], 740.74)
    assert out_tie_rev == [555.55, 185.19]
    assert sum(_d2(v) for v in out_tie_rev) == Decimal("740.74")

    # Remainder across three positive sub-cent shares goes to the last eligible positive item.
    out_three = _redistribute_cents_largest_remainder([0.005, 0.005, 0.005], 0.01)
    assert out_three == [0.0, 0.0, 0.01]
    assert sum(_d2(v) for v in out_three) == Decimal("0.01")


def test_clo02_structural_fob_mismatch_not_masked(env):
    """0-price PO lines vs 500.00 goods invoice is a structural mismatch and MUST NOT be fabricated into items."""
    db, today = env["db"], env["today"]
    imp = ImportFile(
        import_file_code="IMP-AC-STRUCT-500",
        company_id=env["company"].company_id,
        company_name=env["company"].importer_name,
        supplier_id=env["supplier"].supplier_id,
        supplier_name=env["supplier"].company_name,
        incoterm_code="FOB",
        estimated_cost=10.0,
        estimated_cost_currency="USD",
        payment_term="ADVANCE_PAYMENT",
        file_opening_date=today,
        form46_date=today,
        broker_name="Broker",
        invoices_data=[
            {
                "invoice_no": "INV-AC-STRUCT-500",
                "invoice_date": today.isoformat(),
                "amount": 10.0,
                "currency": "USD",
                "exchange_rate": 50.0,
                "payment_status": "PAID",
            }
        ],
        is_active=True,
    )
    db.add(imp)
    db.flush()
    po = PurchaseOrder(
        po_number="PO-AC-STRUCT-500",
        import_file_id=imp.import_file_id,
        project_id=env["project"].project_id,
        company_id=env["company"].company_id,
        supplier_id=env["supplier"].supplier_id,
        incoterm_id=env["fob"].incoterm_id,
        currency_id=env["usd"].currency_id,
        total_amount_fob=0.0,
        country_of_origin="DE",
        status="Approved",
        is_active=True,
    )
    db.add(po)
    db.flush()
    # Two 0-price PO lines: scale_item_fobs_to_header returns early (total_fob <= 0).
    for i in range(2):
        db.add(
            POLineItem(
                po_id=po.po_id,
                item_code=f"ZERO-{i+1}",
                description_ar=f"Zero Price {i+1}",
                quantity=1.0,
                unit_price=0.0,
                total_price=0.0,
                gross_weight_kg=10.0,
                total_cbm=1.0,
                country_of_origin="DE",
            )
        )
    db.commit()

    lc = calculate_actual_landed_cost_service(
        db,
        imp.import_file_id,
        ActualLandedCostCalculationRequest(allocation_preference="Equal"),
    )
    assert _d2(lc.actual_total_landed_cost_egp) == Decimal("500.00")
    assert sum(_d2(i.actual_total_landed_cost_egp) for i in lc.items_breakdown) == Decimal("0.00")
    assert _d2(lc.reconciliation_difference_egp) == Decimal("500.00")


def test_clo02_cross_bucket_fx_residual_preserves_bucket_parity(env, monkeypatch):
    """Fractional-cent FX sums across buckets keep categories_breakdown, item buckets, and header in 0.00 parity."""
    from modules.financial_settlement import actual_settlement_service as ass
    from modules.financial_settlement.schemas import AggregatedInvoiceItemSchema

    db, today = env["db"], env["today"]
    imp = ImportFile(
        import_file_code="IMP-AC-XBUCKET",
        company_id=env["company"].company_id,
        company_name=env["company"].importer_name,
        supplier_id=env["supplier"].supplier_id,
        supplier_name=env["supplier"].company_name,
        incoterm_code="FOB",
        estimated_cost=200.0,
        estimated_cost_currency="USD",
        payment_term="ADVANCE_PAYMENT",
        file_opening_date=today,
        form46_date=today,
        broker_name="Broker",
        invoices_data=[
            {
                "invoice_no": "INV-AC-XB",
                "invoice_date": today.isoformat(),
                "amount": 200.0,
                "currency": "USD",
                "exchange_rate": 50.0,
                "payment_status": "PAID",
            }
        ],
        is_active=True,
    )
    db.add(imp)
    db.flush()
    po = PurchaseOrder(
        po_number="PO-AC-XB",
        import_file_id=imp.import_file_id,
        project_id=env["project"].project_id,
        company_id=env["company"].company_id,
        supplier_id=env["supplier"].supplier_id,
        incoterm_id=env["fob"].incoterm_id,
        currency_id=env["usd"].currency_id,
        total_amount_fob=200.0,
        country_of_origin="DE",
        status="Approved",
        is_active=True,
    )
    db.add(po)
    db.flush()
    for i in range(3):
        db.add(
            POLineItem(
                po_id=po.po_id,
                item_code=f"XB-{i+1}",
                description_ar=f"Item {i+1}",
                quantity=1.0,
                unit_price=100.0 if i == 0 else 50.0,
                total_price=100.0 if i == 0 else 50.0,
                gross_weight_kg=10.0,
                total_cbm=1.0,
                country_of_origin="DE",
            )
        )
    db.commit()

    orig_agg = ass.aggregate_shipment_invoices_service

    def _agg_with_fractional_cents(*args, **kwargs):
        resp = orig_agg(*args, **kwargs)
        resp.invoices.extend([
            AggregatedInvoiceItemSchema(
                source_module="customs_clearance",
                source_record_id=9901,
                invoice_no="BRK-XB-FRAC",
                category="Customs Brokerage Fees",
                category_ar="أتعاب تخليص جمركي",
                party_name="Broker",
                party_type="Customs Broker",
                party_type_ar="مخلص جمركي",
                currency="EGP",
                amount_fx=100.004,
                exchange_rate=1.0,
                amount_egp=100.004,
                payment_status="Paid",
            ),
            AggregatedInvoiceItemSchema(
                source_module="inland_transport",
                source_record_id=9902,
                invoice_no="TRK-XB-FRAC",
                category="Inland Transport",
                category_ar="نقل داخلي",
                party_name="Carrier",
                party_type="Transporter",
                party_type_ar="شركة نقل",
                currency="EGP",
                amount_fx=100.004,
                exchange_rate=1.0,
                amount_egp=100.004,
                payment_status="Paid",
            ),
        ])
        return resp

    monkeypatch.setattr(ass, "aggregate_shipment_invoices_service", _agg_with_fractional_cents)

    lc = calculate_actual_landed_cost_service(
        db,
        imp.import_file_id,
        ActualLandedCostCalculationRequest(allocation_preference="Equal"),
    )
    cats = {c.category: _d2(c.actual_egp) for c in lc.categories_breakdown}
    # 100.004 + 100.004 = 200.008 -> header 200.01; category redistribution assigns +0.01 cleanly
    assert _d2(lc.actual_total_expenses_egp) == Decimal("200.01")
    assert sum(cats.values()) == _d2(lc.actual_total_expenses_egp)
    assert _d2(lc.reconciliation_difference_egp) == Decimal("0.00")

    bucket_attr_map = {
        "Freight": "allocated_freight_egp",
        "Insurance": "allocated_insurance_egp",
        "Customs Duty": "allocated_customs_duty_egp",
        "VAT & Taxes": "allocated_vat_egp",
        "Clearance & Port": "allocated_clearance_egp",
        "Inland Transport": "allocated_inland_transport_egp",
        "Demurrage & Storage": "allocated_demurrage_egp",
        "Other & Admin": "allocated_other_egp",
    }
    for cat_name, attr in bucket_attr_map.items():
        b_sum = sum(_d2(getattr(i, attr)) for i in lc.items_breakdown)
        assert b_sum == cats[cat_name], f"Bucket {cat_name}: {b_sum} != {cats[cat_name]}"
        assert all(getattr(i, attr) >= 0.0 for i in lc.items_breakdown)
    # Empty buckets stayed exactly 0.00
    assert cats["Demurrage & Storage"] == Decimal("0.00")
    assert cats["Other & Admin"] == Decimal("0.00")
