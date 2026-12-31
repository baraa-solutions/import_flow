"""Q2 Red->Green tests: vat_included=True must NOT double-add vat_amount to net_payable_egp.

Scope:
- modules/customs_clearance/service.py (record_clearance_invoice_service)
- Downstream clearance aggregates, summary, settlement snapshot, invoice aggregation, and Odoo export parity.
- Explicit domestic master and effective-dated rates keep the 10 EGP deduction on the pre-VAT base.
"""
from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import main  # noqa: F401  (register all ORM models)
from database.database import Base
from modules.customs_clearance.model import CustomsClearanceRecord
from modules.customs_clearance.schemas import ClearanceExpenseInvoiceCreate
from modules.customs_clearance.service import (
    get_clearance_invoices_by_file_service,
    record_clearance_invoice_service,
)
from modules.financial_settlement.actual_settlement_service import (
    aggregate_shipment_invoices_service,
    settlement_expense_row,
)
from modules.financial_settlement.model import LandedCostSettlementRecord
from modules.financial_settlement.odoo_export_service import generate_odoo_journal_entry_service
from modules.import_files.model import ImportFile

engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture()
def db():
    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


def _setup_file_and_clearance(db, code="IMP-Q2-001"):
    from modules.external_service_providers.model import ExternalServiceProvider
    from modules.financial_settlement.model import TaxRate, WHT_CLEARANCE_SERVICES

    db.add(ExternalServiceProvider(
        provider_id=1, partner_code="CL-Q2", partner_name="Al-Safa Brokerage", partner_type="Customs Broker",
        country="Egypt", wht_subject=True,
    ))
    # 860 * 1.1628% = 10.00008, posted as 10.00. Exclusive base is 1000 at 1%.
    db.add(TaxRate(tax_code=WHT_CLEARANCE_SERVICES, effective_from=datetime(2026, 1, 1).date(),
                   rate_percent=1 if code.endswith("FALSE") else 1.1628))
    imp = ImportFile(
        import_file_code=code,
        company_name="Sorour Logistics Co.",
        supplier_name="Global Supplier Ltd",
        incoterm_code="FOB",
        estimated_cost=0.0,
        estimated_cost_currency="EGP",
        invoices_data=[],
    )
    db.add(imp)
    db.commit()
    db.refresh(imp)

    rec = CustomsClearanceRecord(
        clearance_code=f"CLR-{code}",
        import_file_id=imp.import_file_id,
        declaration_46_no=f"DEC-{code}",
        customs_office_name="Alexandria Port Customs",
        broker_name="Al-Safa Brokerage",
        status="Final Release Granted",
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return imp, rec


def test_vat_included_true_does_not_double_add_vat(db):
    imp, rec = _setup_file_and_clearance(db, "IMP-Q2-TRUE")
    inv = record_clearance_invoice_service(
        db,
        ClearanceExpenseInvoiceCreate(
            import_file_id=imp.import_file_id,
            customs_clearance_id=rec.customs_clearance_id,
            invoice_number="INV-Q2-1",
            invoice_date=datetime(2026, 6, 1, tzinfo=timezone.utc),
            provider_name="Al-Safa Brokerage",
            expense_category="BROKER_FEES",
            currency="EGP",
            amount_egp=1000.0,
            vat_included=True,
            vat_amount=140.0,
            provider_id=1,
            wht_deducted=True,
            wht_amount=10.0,
        ),
        current_user="tester",
    )
    assert inv.amount_egp == 1000.0
    assert inv.vat_included is True
    assert inv.vat_amount == 140.0
    assert inv.wht_amount == 10.0
    assert inv.net_payable_egp == 990.00


def test_vat_included_false_adds_vat_and_subtracts_wht(db):
    imp, rec = _setup_file_and_clearance(db, "IMP-Q2-FALSE")
    inv = record_clearance_invoice_service(
        db,
        ClearanceExpenseInvoiceCreate(
            import_file_id=imp.import_file_id,
            customs_clearance_id=rec.customs_clearance_id,
            invoice_number="INV-Q2-2",
            invoice_date=datetime(2026, 6, 1, tzinfo=timezone.utc),
            provider_name="Al-Safa Brokerage",
            expense_category="BROKER_FEES",
            currency="EGP",
            amount_egp=1000.0,
            vat_included=False,
            vat_amount=140.0,
            provider_id=1,
            wht_deducted=True,
            wht_amount=10.0,
        ),
        current_user="tester",
    )
    assert inv.amount_egp == 1000.0
    assert inv.vat_included is False
    assert inv.vat_amount == 140.0
    assert inv.wht_amount == 10.0
    assert inv.net_payable_egp == 1130.00


def test_vat_included_true_with_zero_wht_equals_amount_egp(db):
    imp, rec = _setup_file_and_clearance(db, "IMP-Q2-ZERO-WHT")
    inv = record_clearance_invoice_service(
        db,
        ClearanceExpenseInvoiceCreate(
            import_file_id=imp.import_file_id,
            customs_clearance_id=rec.customs_clearance_id,
            invoice_number="INV-Q2-3",
            invoice_date=datetime(2026, 6, 1, tzinfo=timezone.utc),
            provider_name="Al-Safa Brokerage",
            expense_category="PORT_DUES_WHARFAGE",
            currency="EGP",
            amount_egp=1000.0,
            vat_included=True,
            vat_amount=140.0,
            wht_deducted=False,
            wht_amount=0.0,
        ),
        current_user="tester",
    )
    assert inv.net_payable_egp == 1000.00


def test_vat_included_true_downstream_aggregates_settlement_and_odoo_parity(db):
    imp, rec = _setup_file_and_clearance(db, "IMP-Q2-DOWNSTREAM")
    settlement = LandedCostSettlementRecord(
        settlement_code="LCS-Q2-1",
        import_file_id=imp.import_file_id,
        incoterm_code="FOB",
        expense_invoices=[],
        item_landed_costs=[],
        total_fob_egp=0.0,
        total_expenses_egp=0.0,
        total_landed_cost_egp=0.0,
        status="Draft",
    )
    db.add(settlement)
    db.commit()

    inv = record_clearance_invoice_service(
        db,
        ClearanceExpenseInvoiceCreate(
            import_file_id=imp.import_file_id,
            customs_clearance_id=rec.customs_clearance_id,
            invoice_number="INV-Q2-DOWN",
            invoice_date=datetime(2026, 6, 1, tzinfo=timezone.utc),
            provider_name="Al-Safa Brokerage",
            expense_category="BROKER_FEES",
            currency="EGP",
            amount_egp=1000.0,
            vat_included=True,
            vat_amount=140.0,
            provider_id=1,
            wht_deducted=True,
            wht_amount=10.0,
        ),
        current_user="tester",
    )

    # 1. Clearance record + ImportFile aggregates
    db.refresh(rec)
    db.refresh(imp)
    assert rec.total_clearance_expenses_egp == 990.00
    assert imp.total_clearance_expenses_egp == 990.00

    # 2. CL-05 summary endpoint service
    summary = get_clearance_invoices_by_file_service(db, imp.import_file_id)
    assert summary.total_amount_egp == 1000.00
    assert summary.total_vat_egp == 140.00
    assert summary.total_wht_egp == 10.00
    assert summary.net_payable_egp == 990.00
    assert summary.total_clearance_fees_egp == 990.00
    assert summary.total_other_expenses_egp == 0.00

    # 3. Settlement snapshot synced from CL-05
    db.refresh(settlement)
    assert len(settlement.expense_invoices) == 1
    snap_row = settlement.expense_invoices[0]
    assert snap_row["amount_egp"] == 1000.00
    assert snap_row["vat_amount"] == 140.00
    assert snap_row["wht_amount"] == 10.00
    assert snap_row["net_payable_egp"] == 990.00
    assert settlement.total_expenses_egp == 1000.00

    # 4. Invoice aggregation (CLO-01 / actual_settlement_service)
    agg = aggregate_shipment_invoices_service(db, imp.import_file_id)
    broker_item = next(i for i in agg.invoices if i.invoice_id == f"BROKER-{inv.invoice_id}")
    assert broker_item.amount_egp == 1000.00
    assert broker_item.withholding_tax_amount_egp == 10.00
    assert broker_item.net_payable_egp == 990.00
    assert broker_item.remaining_amount_egp == 990.00
    assert agg.total_net_payable_egp == 990.00

    # 5. Odoo journal entry parity using settlement_expense_row (reuse the one settlement per file)
    settlement.expense_invoices = [settlement_expense_row(broker_item, "Value-Based")]
    settlement.total_expenses_egp = 1000.00
    settlement.total_landed_cost_egp = 1000.00
    settlement.status = "Calculated"
    db.commit()
    db.refresh(settlement)

    journal = generate_odoo_journal_entry_service(db, settlement.settlement_id)
    broker_line = next(l for l in journal.lines if l.cost_category == "Clearance")
    wht_line = next(l for l in journal.lines if l.cost_category == "Tax")
    assert broker_line.credit == 990.00
    assert wht_line.credit == 10.00
    assert journal.total_debit == 1000.00
    assert journal.total_credit == 1000.00
    assert journal.is_balanced is True
