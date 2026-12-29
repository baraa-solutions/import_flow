"""
M2 Odoo Recoverable VAT & Schedule Tax Regression Tests.

Covers:
1. `duty_component == "vat_amount"` carrying `vat_amount_egp` MUST count once
   (not double-counted as both customs VAT and vendor VAT).
2. `duty_component == "schedule_tax_amount"` (Egyptian Schedule Tax / ضريبة الجدول)
   MUST NOT be counted as recoverable VAT Input — even if `category == "VAT"` or
   `vat_amount_egp` is populated.
3. Non-duty expense invoices (e.g. Brokerage) with `vat_amount_egp > 0` MUST still
   extract `vat_amount_egp` once.
4. Valuation uplift calculation keeps `schedule_tax_amount` in landed customs cost
   and only deducts true recoverable customs VAT (`vat_amount`).
5. `import_vat_recoverable=False` and `is_seller_paid=True` guards remain intact.
"""
from __future__ import annotations

from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import main  # noqa: F401 - register all SQLAlchemy models
from database.database import Base
from modules.customs_clearance.model import CustomsClearanceRecord
from modules.financial_settlement.model import LandedCostSettlementRecord
from modules.financial_settlement.odoo_export_service import (
    classify_odoo_cost_category,
    generate_odoo_journal_entry_service,
)
from modules.financial_settlement.schemas import OdooExportConfig
from modules.import_files.model import ImportFile

STRICT_TOL = Decimal("0.01")


def _assert_eq(actual: float, expected: float, label: str) -> None:
    a = Decimal(str(round(float(actual), 6)))
    e = Decimal(str(round(float(expected), 6)))
    assert abs(a - e) < STRICT_TOL, f"[{label}] actual={a}, expected={e}, diff={abs(a - e)}"


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(autocommit=False, autoflush=False, bind=engine)()
    try:
        yield db
    finally:
        db.close()
        engine.dispose()


def _make_import_file(db, code: str = "IMP-M2-VAT-001") -> ImportFile:
    imp = ImportFile(
        import_file_code=code,
        company_name="M2 VAT Test Importer",
        supplier_name="Global Exporter GmbH",
        project_names="M2 VAT Parity Project",
        is_active=True,
    )
    db.add(imp)
    db.commit()
    db.refresh(imp)
    return imp


def test_odoo_vat_no_double_count_and_excludes_schedule_tax(db_session):
    """Exact M2 repro: vat_amount(14k, vat_amount_egp=14k) + schedule_tax_amount(5k) -> VAT Input == 14,000."""
    imp = _make_import_file(db_session, "IMP-M2-VAT-REPRO")
    expenses = [
        {
            "invoice_no": "D46-1/vat_amount",
            "category": "VAT",
            "duty_component": "vat_amount",
            "provider_name": "Egypt Customs",
            "currency": "EGP",
            "amount_fx": 14000.0,
            "exchange_rate": 1.0,
            "amount_egp": 14000.0,
            "vat_amount_egp": 14000.0,
            "allocation_rule": "Value-Based",
        },
        {
            "invoice_no": "D46-1/schedule_tax_amount",
            "category": "Schedule Tax",
            "duty_component": "schedule_tax_amount",
            "provider_name": "Egypt Customs",
            "currency": "EGP",
            "amount_fx": 5000.0,
            "exchange_rate": 1.0,
            "amount_egp": 5000.0,
            "allocation_rule": "Value-Based",
        },
    ]
    rec = LandedCostSettlementRecord(
        settlement_code="LCS-M2-VAT-001",
        import_file_id=imp.import_file_id,
        incoterm_code="FOB",
        expense_invoices=expenses,
        item_landed_costs=[],
        total_fob_egp=100000.0,
        total_expenses_egp=19000.0,
        total_landed_cost_egp=119000.0,
        average_markup_factor=1.19,
        status="Approved",
        accountant_name="tester",
        is_active=True,
    )
    db_session.add(rec)
    db_session.commit()
    db_session.refresh(rec)

    je = generate_odoo_journal_entry_service(
        db_session,
        rec.settlement_id,
        OdooExportConfig(import_vat_recoverable=True),
    )

    vat_input_debit = sum(l.debit for l in je.lines if l.cost_category == "Tax")
    inv_debit = sum(l.debit for l in je.lines if l.account_code == "110400")

    _assert_eq(vat_input_debit, 14000.0, "VAT Input debit")
    _assert_eq(inv_debit, 105000.0, "Inventory debit (FOB 100k + Schedule Tax 5k)")
    _assert_eq(je.total_debit, 119000.0, "Total debit")
    _assert_eq(je.total_credit, 119000.0, "Total credit")
    assert je.is_balanced is True
    _assert_eq(je.difference, 0.0, "JE balance difference")


def test_odoo_schedule_tax_excluded_even_with_vat_category_or_vat_amount_egp(db_session):
    """schedule_tax_amount must stay non-recoverable even if category='VAT' or vat_amount_egp > 0."""
    imp = _make_import_file(db_session, "IMP-M2-SCHED-TRAP")
    expenses = [
        {
            "invoice_no": "D46-2/schedule_tax_amount",
            "category": "VAT",
            "duty_component": "schedule_tax_amount",
            "provider_name": "Egypt Customs",
            "currency": "EGP",
            "amount_fx": 5000.0,
            "exchange_rate": 1.0,
            "amount_egp": 5000.0,
            "vat_amount_egp": 5000.0,
            "allocation_rule": "Value-Based",
        },
    ]
    rec = LandedCostSettlementRecord(
        settlement_code="LCS-M2-VAT-002",
        import_file_id=imp.import_file_id,
        incoterm_code="FOB",
        expense_invoices=expenses,
        item_landed_costs=[],
        total_fob_egp=100000.0,
        total_expenses_egp=5000.0,
        total_landed_cost_egp=105000.0,
        average_markup_factor=1.05,
        status="Approved",
        accountant_name="tester",
        is_active=True,
    )
    db_session.add(rec)
    db_session.commit()

    je = generate_odoo_journal_entry_service(
        db_session,
        rec.settlement_id,
        OdooExportConfig(import_vat_recoverable=True),
    )

    vat_lines = [l for l in je.lines if l.cost_category == "Tax"]
    assert vat_lines == []
    inv_debit = sum(l.debit for l in je.lines if l.account_code == "110400")
    _assert_eq(inv_debit, 105000.0, "Inventory debit includes schedule tax")
    assert je.is_balanced is True
    _assert_eq(je.difference, 0.0, "JE difference")


def test_odoo_mixed_customs_vat_schedule_tax_and_vendor_vat(db_session):
    """Combined case: customs VAT (with duplicate vat_amount_egp) + schedule tax + vendor invoice VAT + WHT."""
    imp = _make_import_file(db_session, "IMP-M2-MIXED-VAT")
    expenses = [
        {
            "invoice_no": "D46-3/import_duty_amount",
            "category": "Customs Duty",
            "duty_component": "import_duty_amount",
            "provider_name": "Egypt Customs",
            "currency": "EGP",
            "amount_fx": 10000.0,
            "exchange_rate": 1.0,
            "amount_egp": 10000.0,
            "allocation_rule": "Value-Based",
        },
        {
            "invoice_no": "D46-3/vat_amount",
            "category": "VAT",
            "duty_component": "vat_amount",
            "provider_name": "Egypt Customs",
            "currency": "EGP",
            "amount_fx": 14000.0,
            "exchange_rate": 1.0,
            "amount_egp": 14000.0,
            "vat_amount_egp": 14000.0,
            "allocation_rule": "Value-Based",
        },
        {
            "invoice_no": "D46-3/schedule_tax_amount",
            "category": "Taxes",
            "duty_component": "schedule_tax_amount",
            "provider_name": "Egypt Customs",
            "currency": "EGP",
            "amount_fx": 5000.0,
            "exchange_rate": 1.0,
            "amount_egp": 5000.0,
            "allocation_rule": "Value-Based",
        },
        {
            "invoice_no": "BRK-301",
            "category": "Brokerage",
            "provider_name": "El-Nour Broker",
            "currency": "EGP",
            "amount_fx": 11400.0,
            "exchange_rate": 1.0,
            "amount_egp": 11400.0,
            "vat_amount_egp": 1400.0,
            "wht_amount_egp": 300.0,
            "net_payable_egp": 11100.0,
            "allocation_rule": "Value-Based",
        },
        {
            "invoice_no": "SELLER-VAT-IGN",
            "category": "VAT",
            "duty_component": "vat_amount",
            "provider_name": "Seller Paid Customs",
            "currency": "EGP",
            "amount_fx": 3000.0,
            "exchange_rate": 1.0,
            "amount_egp": 3000.0,
            "vat_amount_egp": 3000.0,
            "is_seller_paid": True,
            "allocation_rule": "Value-Based",
        },
    ]
    # Included expenses: 10,000 + 14,000 + 5,000 + 11,400 = 40,400 (seller-paid 3,000 excluded)
    rec = LandedCostSettlementRecord(
        settlement_code="LCS-M2-VAT-003",
        import_file_id=imp.import_file_id,
        incoterm_code="FOB",
        expense_invoices=expenses,
        item_landed_costs=[],
        total_fob_egp=100000.0,
        total_expenses_egp=40400.0,
        total_landed_cost_egp=140400.0,
        average_markup_factor=1.404,
        status="Approved",
        accountant_name="tester",
        is_active=True,
    )
    db_session.add(rec)
    db_session.commit()

    je = generate_odoo_journal_entry_service(
        db_session,
        rec.settlement_id,
        OdooExportConfig(import_vat_recoverable=True),
    )

    # Recoverable VAT Input = 14,000 (customs VAT once) + 1,400 (broker VAT once) = 15,400
    vat_input_debit = sum(l.debit for l in je.lines if l.account_code == "110500")
    inv_debit = sum(l.debit for l in je.lines if l.account_code == "110400")
    broker_credit = sum(l.credit for l in je.lines if l.account_code == "210300")
    wht_credit = sum(l.credit for l in je.lines if l.account_code == "210900")

    _assert_eq(vat_input_debit, 15400.0, "Mixed VAT Input debit")
    _assert_eq(inv_debit, 125000.0, "Inventory debit = 140,400 - 15,400")
    _assert_eq(broker_credit, 11100.0, "Broker net payable credit")
    _assert_eq(wht_credit, 300.0, "WHT payable credit")
    _assert_eq(je.total_debit, 140400.0, "Total debit")
    _assert_eq(je.total_credit, 140400.0, "Total credit")
    assert je.is_balanced is True
    _assert_eq(je.difference, 0.0, "JE difference")


def test_odoo_valuation_uplift_keeps_schedule_tax_in_customs_base(db_session):
    """When valuation uplift applies, schedule tax stays in net_customs_in_landed."""
    imp = _make_import_file(db_session, "IMP-M2-UPLIFT-SCHED")
    db_session.add(
        CustomsClearanceRecord(
            clearance_code="CLR-UPLIFT-01",
            import_file_id=imp.import_file_id,
            declaration_46_no="D46-UPLIFT-01",
            is_valuation_uplifted=True,
            customs_assessed_cif_egp=100000.0,
            valuation_uplift_amount_egp=20000.0,  # 20% uplift ratio
            actual_duty_source="NAFEZA_ACTUAL",
            status="Final Release Granted",
            is_active=True,
        )
    )
    expenses = [
        {
            "invoice_no": "D46-U/duty",
            "category": "Customs Duty",
            "duty_component": "import_duty_amount",
            "provider_name": "Egypt Customs",
            "currency": "EGP",
            "amount_fx": 10000.0,
            "exchange_rate": 1.0,
            "amount_egp": 10000.0,
            "allocation_rule": "Value-Based",
        },
        {
            "invoice_no": "D46-U/vat",
            "category": "VAT",
            "duty_component": "vat_amount",
            "provider_name": "Egypt Customs",
            "currency": "EGP",
            "amount_fx": 14000.0,
            "exchange_rate": 1.0,
            "amount_egp": 14000.0,
            "vat_amount_egp": 14000.0,
            "allocation_rule": "Value-Based",
        },
        {
            "invoice_no": "D46-U/schedule",
            "category": "Taxes",
            "duty_component": "schedule_tax_amount",
            "provider_name": "Egypt Customs",
            "currency": "EGP",
            "amount_fx": 5000.0,
            "exchange_rate": 1.0,
            "amount_egp": 5000.0,
            "allocation_rule": "Value-Based",
        },
    ]
    rec = LandedCostSettlementRecord(
        settlement_code="LCS-M2-VAT-004",
        import_file_id=imp.import_file_id,
        incoterm_code="FOB",
        expense_invoices=expenses,
        item_landed_costs=[],
        total_fob_egp=80000.0,
        total_expenses_egp=29000.0,
        total_landed_cost_egp=109000.0,
        average_markup_factor=1.3625,
        status="Approved",
        accountant_name="tester",
        is_active=True,
    )
    db_session.add(rec)
    db_session.commit()

    je = generate_odoo_journal_entry_service(
        db_session,
        rec.settlement_id,
        OdooExportConfig(import_vat_recoverable=True),
    )

    # total_customs_exp = 10k + 14k + 5k = 29k; recoverable VAT = 14k -> net_customs = 15k
    # 20% uplift ratio -> uplift_duty_addition = 3,000.00
    uplift_line = next(l for l in je.lines if l.account_code == "110400" and l.cost_category == "Customs")
    _assert_eq(uplift_line.debit, 3000.0, "Valuation uplift duty addition")
    sched_payable = next(l for l in je.lines if "D46-U/schedule" in l.label)
    assert sched_payable.account_code == "210500"
    assert sched_payable.cost_category == "Customs"
    vat_input = sum(l.debit for l in je.lines if l.account_code == "110500")
    _assert_eq(vat_input, 14000.0, "VAT Input debit")
    assert je.is_balanced is True
    _assert_eq(je.difference, 0.0, "JE difference")


def test_odoo_classify_taxes_and_schedule_tax_to_customs():
    """M-1: 'Taxes' and 'Schedule Tax' map to Customs (210500), not Other (210800)."""
    assert classify_odoo_cost_category("Taxes") == "Customs"
    assert classify_odoo_cost_category("Schedule Tax") == "Customs"
    assert classify_odoo_cost_category("taxes") == "Customs"
    assert classify_odoo_cost_category("Clearance / Taxes") == "Clearance"
    assert classify_odoo_cost_category("Income Tax") == "Other"
    assert classify_odoo_cost_category("Bank Charges") == "Other"


def test_odoo_negative_vat_input_stays_balanced(db_session):
    """M-2: Negative total_vat_input (downward VAT adj) credits VAT Input account symmetrically."""
    imp = _make_import_file(db_session, "IMP-M2-NEG-VAT")
    expenses = [
        {
            "invoice_no": "RECALC-ADJ-vat_amount",
            "category": "VAT",
            "duty_component": "vat_amount",
            "provider_name": "Egypt Customs",
            "currency": "EGP",
            "amount_fx": -2000.0,
            "exchange_rate": 1.0,
            "amount_egp": -2000.0,
            "allocation_rule": "Value-Based",
        },
    ]
    rec = LandedCostSettlementRecord(
        settlement_code="LCS-M2-VAT-NEG",
        import_file_id=imp.import_file_id,
        incoterm_code="FOB",
        expense_invoices=expenses,
        item_landed_costs=[],
        total_fob_egp=100000.0,
        total_expenses_egp=-2000.0,
        total_landed_cost_egp=98000.0,
        average_markup_factor=0.98,
        status="Approved",
        accountant_name="tester",
        is_active=True,
    )
    db_session.add(rec)
    db_session.commit()

    je = generate_odoo_journal_entry_service(
        db_session,
        rec.settlement_id,
        OdooExportConfig(import_vat_recoverable=True),
    )

    vat_line = next(l for l in je.lines if l.account_code == "110500")
    _assert_eq(vat_line.debit, 0.0, "Negative VAT adjustment debit")
    _assert_eq(vat_line.credit, 2000.0, "Negative VAT adjustment credit")
    inv_debit = sum(l.debit for l in je.lines if l.account_code == "110400")
    _assert_eq(inv_debit, 100000.0, "Inventory debit excludes VAT adjustment")
    _assert_eq(je.total_debit, 102000.0, "Total debit")
    _assert_eq(je.total_credit, 102000.0, "Total credit")
    assert je.is_balanced is True
    _assert_eq(je.difference, 0.0, "JE balance difference")


def test_odoo_zero_amount_vendor_row_ignores_vat_amount_egp(db_session):
    """L-1: Zero-amount vendor row with stray vat_amount_egp must not shift Inventory to VAT Input."""
    imp = _make_import_file(db_session, "IMP-M2-ZERO-VAT")
    expenses = [
        {
            "invoice_no": "BRK-ZERO-01",
            "category": "Brokerage",
            "provider_name": "El-Nour Broker",
            "currency": "EGP",
            "amount_fx": 0.0,
            "exchange_rate": 1.0,
            "amount_egp": 0.0,
            "vat_amount_egp": 1400.0,
            "allocation_rule": "Value-Based",
        },
    ]
    rec = LandedCostSettlementRecord(
        settlement_code="LCS-M2-VAT-ZERO",
        import_file_id=imp.import_file_id,
        incoterm_code="FOB",
        expense_invoices=expenses,
        item_landed_costs=[],
        total_fob_egp=100000.0,
        total_expenses_egp=0.0,
        total_landed_cost_egp=100000.0,
        average_markup_factor=1.0,
        status="Approved",
        accountant_name="tester",
        is_active=True,
    )
    db_session.add(rec)
    db_session.commit()

    je = generate_odoo_journal_entry_service(
        db_session,
        rec.settlement_id,
        OdooExportConfig(import_vat_recoverable=True),
    )

    assert [l for l in je.lines if l.account_code == "110500"] == []
    inv_debit = sum(l.debit for l in je.lines if l.account_code == "110400")
    _assert_eq(inv_debit, 100000.0, "Full FOB stays in Inventory")
    assert je.is_balanced is True
    _assert_eq(je.difference, 0.0, "JE balance difference")


def test_odoo_non_recoverable_vat_flag_unchanged(db_session):
    """When import_vat_recoverable=False, no VAT Input line is emitted."""
    imp = _make_import_file(db_session, "IMP-M2-NON-REC")
    expenses = [
        {
            "invoice_no": "D46-4/vat_amount",
            "category": "VAT",
            "duty_component": "vat_amount",
            "provider_name": "Egypt Customs",
            "currency": "EGP",
            "amount_fx": 14000.0,
            "exchange_rate": 1.0,
            "amount_egp": 14000.0,
            "vat_amount_egp": 14000.0,
            "allocation_rule": "Value-Based",
        },
        {
            "invoice_no": "D46-4/schedule_tax_amount",
            "category": "Schedule Tax",
            "duty_component": "schedule_tax_amount",
            "provider_name": "Egypt Customs",
            "currency": "EGP",
            "amount_fx": 5000.0,
            "exchange_rate": 1.0,
            "amount_egp": 5000.0,
            "allocation_rule": "Value-Based",
        },
    ]
    rec = LandedCostSettlementRecord(
        settlement_code="LCS-M2-VAT-005",
        import_file_id=imp.import_file_id,
        incoterm_code="FOB",
        expense_invoices=expenses,
        item_landed_costs=[],
        total_fob_egp=100000.0,
        total_expenses_egp=19000.0,
        total_landed_cost_egp=119000.0,
        average_markup_factor=1.19,
        status="Approved",
        accountant_name="tester",
        is_active=True,
    )
    db_session.add(rec)
    db_session.commit()

    je = generate_odoo_journal_entry_service(
        db_session,
        rec.settlement_id,
        OdooExportConfig(import_vat_recoverable=False),
    )
    assert [l for l in je.lines if l.cost_category == "Tax"] == []
    inv_debit = sum(l.debit for l in je.lines if l.account_code == "110400")
    _assert_eq(inv_debit, 119000.0, "Full landed cost in Inventory")
    assert je.is_balanced is True
