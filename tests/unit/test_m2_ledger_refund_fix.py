"""
Regression & parity tests for M2 SupplierRefund ledger integration.

Covers:
  - RECEIVED / CLOSED cash refunds (settlement_type='REFUND' or None with received_amount > 0)
  - Exact M2 parity repro: 10,000 USD invoice, 10,500 USD paid, 500 USD RECEIVED refund -> 0.00 USD
  - Partial receipt uses received_amount (never expected amount)
  - Non-received statuses (DUE, REQUESTED, PENDING, CANCELLED) excluded
  - Non-cash D02 settlements (CREDIT_NOTE, CARRY_FORWARD) and unknown settlement_type excluded
  - Soft-deleted (is_active=False) and null/zero received_amount excluded
  - Missing FX rate fails closed with WARNING_REFUND_FX_MISSING (never silently books 0.0 EGP)
  - EGP refund books at rate 1.0
  - Multi-currency isolation (USD refund never touches EUR)
  - Statement, summary, aging, DB persistence (CheckConstraints), idempotent re-sync & soft-delete
  - Credit-limit PO netting does not mistake a refund entry for an invoiced amount
  - Legacy refund with supplier_id=None linked via import_file_id is included
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import main  # noqa: F401 - register all SQLAlchemy models
from database.database import Base
from modules.currencies.model import Currency, ExchangeRate
from modules.currencies.service import clear_currency_cache
from modules.financial_approval.model import PaymentRequestSession
from modules.import_companies.model import ImportCompany
from modules.import_files.model import ImportFile
from modules.incoterms.model import Incoterm
from modules.projects.model import Project
from modules.purchase_orders.model import PurchaseOrder
from modules.supplier_refunds.model import SupplierRefund
from modules.suppliers import ledger_service as ls
from modules.suppliers.model import Supplier, SupplierLedgerEntry

STRICT_TOL = Decimal("0.01")


def assert_parity(actual, expected, label: str = "value") -> None:
    a = Decimal(str(round(float(actual), 6)))
    e = Decimal(str(round(float(expected), 6)))
    diff = abs(a - e)
    assert diff < STRICT_TOL, (
        f"PARITY VIOLATION [{label}]: actual={a}, expected={e}, diff={diff} >= {STRICT_TOL}"
    )


@pytest.fixture
def db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(autocommit=False, autoflush=False, bind=engine)()
    clear_currency_cache()

    usd = Currency(currency_code="USD", currency_name="US Dollar", currency_symbol="$", is_active=True)
    eur = Currency(currency_code="EUR", currency_name="Euro", currency_symbol="EUR", is_active=True)
    egp = Currency(
        currency_code="EGP",
        currency_name="Egyptian Pound",
        currency_symbol="EGP",
        is_base_currency=True,
        is_active=True,
    )
    session.add_all([usd, eur, egp])
    session.flush()
    session.add_all([
        ExchangeRate(
            currency_id=usd.currency_id,
            effective_date=date(2025, 1, 1),
            commercial_rate=Decimal("50.0"),
            customs_rate=Decimal("50.0"),
            is_active=True,
        ),
        ExchangeRate(
            currency_id=eur.currency_id,
            effective_date=date(2025, 1, 1),
            commercial_rate=Decimal("55.0"),
            customs_rate=Decimal("55.0"),
            is_active=True,
        ),
    ])
    session.commit()
    try:
        yield session
    finally:
        session.close()
        clear_currency_cache()
        engine.dispose()


def _supplier(db, code="SUP-REF-1", limit=0.0, limit_ccy="USD") -> Supplier:
    s = Supplier(
        supplier_code=code,
        company_name=f"Refund Test Supplier {code}",
        supplier_type="Manufacturer",
        registration_type="Factory",
        foreign_exporter_id=f"EXP-{code}",
        foreign_exporter_country="Germany",
        foreign_exporter_country_code="DE",
        address="Hamburg",
        currency="USD",
        payment_terms="Net 60",
        credit_limit=limit,
        credit_limit_currency=limit_ccy,
        credit_limit_policy="BLOCK",
        is_active=True,
    )
    db.add(s)
    db.commit()
    db.refresh(s)
    return s


def _file(db, supplier, code="IMP-REF-1", inv_amount=10000.0, ccy="USD", rate=50.0, inv_date=date(2026, 2, 1)) -> ImportFile:
    invoices = None
    if inv_amount is not None:
        invoices = [{
            "invoice_no": f"INV-{code}",
            "invoice_date": inv_date.isoformat(),
            "amount": inv_amount,
            "currency": ccy,
            "exchange_rate": rate,
        }]
    imp = ImportFile(
        import_file_code=code,
        company_name="Sorour Logistics",
        supplier_id=supplier.supplier_id,
        supplier_name=supplier.company_name,
        estimated_cost=inv_amount or 0.0,
        estimated_cost_currency=ccy,
        payment_term="ADVANCE_PAYMENT",
        file_opening_date=inv_date,
        invoices_data=invoices,
        is_active=True,
    )
    db.add(imp)
    db.commit()
    db.refresh(imp)
    return imp


_SEQ = [0]


def _payment(db, supplier, imp, amount=10500.0, ccy="USD", rate=50.0, day=date(2026, 2, 5)) -> PaymentRequestSession:
    _SEQ[0] += 1
    egp = round(amount * rate, 2)
    req = PaymentRequestSession(
        payment_code=f"PAY-REF-{_SEQ[0]}",
        title="Overpayment SWIFT",
        supplier_id=supplier.supplier_id,
        supplier_name=supplier.company_name,
        import_file_id=imp.import_file_id if imp else None,
        payment_type="ADVANCE_PAYMENT",
        requested_amount=amount,
        currency_code=ccy,
        exchange_rate=rate,
        requested_amount_egp=egp,
        paid_amount_egp=egp,
        due_date=day,
        request_date=day,
        swift_receipt_date=day,
        swift_reference_no=f"FT/REF/{_SEQ[0]}",
        status="Paid",
        is_active=True,
    )
    db.add(req)
    db.commit()
    db.refresh(req)
    return req


def _refund(
    db,
    supplier,
    imp,
    pay=None,
    *,
    amount=500.0,
    received_amount=500.0,
    ccy="USD",
    status="RECEIVED",
    settlement_type="REFUND",
    received_date=date(2026, 2, 10),
    closed_date=None,
    is_active=True,
    supplier_id_override="USE_SUPPLIER",
    finance_approved_at="AUTO",
) -> SupplierRefund:
    _SEQ[0] += 1
    sid = supplier.supplier_id if supplier_id_override == "USE_SUPPLIER" else supplier_id_override
    if finance_approved_at == "AUTO":
        approved_at = (
            datetime(2026, 2, 11, 10, 0, tzinfo=timezone.utc)
            if status in ("RECEIVED", "CLOSED") and settlement_type == "REFUND"
            else None
        )
    else:
        approved_at = finance_approved_at
    row = SupplierRefund(
        refund_code=f"SRF-T-{_SEQ[0]:03d}",
        import_file_id=imp.import_file_id,
        supplier_id=sid,
        supplier_name=supplier.company_name if sid is not None else None,
        payment_id=pay.payment_id if pay else None,
        swift_reference_no=pay.swift_reference_no if pay else f"FT/REF/{_SEQ[0]}",
        amount=amount,
        currency=ccy,
        due_date=date(2026, 2, 6),
        status=status,
        received_amount=received_amount,
        received_date=received_date,
        closed_date=closed_date,
        settlement_type=settlement_type,
        finance_approved_at=approved_at,
        finance_approved_by="finance_approver" if approved_at is not None else None,
        is_active=is_active,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def test_repro_received_cash_refund_zeroes_supplier_balance(db):
    s = _supplier(db)
    imp = _file(db, s, inv_amount=10000.0, ccy="USD", rate=50.0, inv_date=date(2026, 2, 1))
    pay = _payment(db, s, imp, amount=10500.0, ccy="USD", rate=50.0, day=date(2026, 2, 5))
    ref = _refund(db, s, imp, pay, amount=500.0, received_amount=500.0, status="RECEIVED", settlement_type="REFUND")

    drafts, warnings = ls.collect_ledger_drafts(db, s)
    assert warnings == []

    bal = ls.summarize_balances(drafts, {"USD": 50.0})["USD"]
    assert_parity(bal.billed_fx, 10000.0, "billed_fx stays invoice total")
    assert_parity(bal.paid_fx, 10000.0, "paid_fx is net of cash refund")
    assert_parity(bal.balance_fx, 0.0, "balance_fx after 500 USD refund")
    assert_parity(bal.open_payable_fx, 0.0, "open_payable_fx")
    assert_parity(bal.unapplied_fx, 0.0, "unapplied_fx")
    assert_parity(bal.book_balance_egp, 0.0, "book_balance_egp")
    assert_parity(bal.current_balance_egp, 0.0, "current_balance_egp")

    stmt = ls.build_statement(drafts)["USD"]
    assert [ln.balance_fx for ln in stmt] == [10000.0, -500.0, 0.0]
    assert [ln.balance_egp for ln in stmt] == [500000.0, -25000.0, 0.0]
    assert stmt[-1].entry.source_key == f"REF:{ref.refund_id}"
    assert stmt[-1].entry.reference == ref.refund_code
    assert stmt[-1].entry.status == ls.STATUS_SETTLED

    # Sync persists cleanly respecting SupplierLedgerEntry CheckConstraints and is idempotent.
    entries, sync_warnings = ls.sync_supplier_ledger(db, s.supplier_id, "tester")
    assert sync_warnings == []
    ref_entries = [e for e in entries if e.source_key == f"REF:{ref.refund_id}"]
    assert len(ref_entries) == 1
    assert ref_entries[0].entry_type == ls.PAYMENT_SETTLED
    assert ref_entries[0].direction == ls.CREDIT
    assert ref_entries[0].amount_fx == 500.0
    assert ref_entries[0].amount_egp == 25000.0
    assert ref_entries[0].payment_id is None  # never collides with PAY:{id} lookups
    assert ref_entries[0].status == ls.STATUS_SETTLED

    # Re-sync idempotency
    again, _ = ls.sync_supplier_ledger(db, s.supplier_id, "tester")
    assert len(again) == len(entries)
    assert sorted(e.entry_code for e in again) == sorted(e.entry_code for e in entries)


def test_closed_refund_included_and_statement_date_window(db):
    s = _supplier(db, code="SUP-REF-CLS")
    imp = _file(db, s, code="IMP-REF-CLS", inv_amount=10000.0, inv_date=date(2026, 1, 10))
    pay = _payment(db, s, imp, amount=10500.0, day=date(2026, 1, 15))
    _refund(
        db, s, imp, pay,
        amount=500.0, received_amount=500.0,
        status="CLOSED", settlement_type="REFUND",
        received_date=date(2026, 2, 10), closed_date=date(2026, 2, 12),
    )

    st = ls.supplier_statement_service(db, s.supplier_id, "tester", currency="USD", date_from=date(2026, 2, 1))
    usd = st.statements[0]
    assert_parity(usd.opening_balance_fx, -500.0, "opening before refund")
    assert len(usd.lines) == 1
    assert_parity(usd.lines[0].amount_fx, 500.0, "refund line amount")
    assert_parity(usd.closing_balance_fx, 0.0, "closing after refund")
    assert_parity(st.balances[0].balance_fx, 0.0, "summary balance after refund")


def test_partial_refund_uses_received_amount_not_expected_amount(db):
    s = _supplier(db, code="SUP-REF-PART")
    imp = _file(db, s, code="IMP-REF-PART", inv_amount=10000.0)
    pay = _payment(db, s, imp, amount=11000.0)
    _refund(db, s, imp, pay, amount=1000.0, received_amount=400.0, status="RECEIVED", settlement_type="REFUND")

    drafts, _ = ls.collect_ledger_drafts(db, s)
    bal = ls.summarize_balances(drafts, {"USD": 50.0})["USD"]
    assert_parity(bal.billed_fx, 10000.0, "billed_fx")
    assert_parity(bal.paid_fx, 10600.0, "net paid after partial 400 refund")
    assert_parity(bal.balance_fx, -600.0, "remaining supplier credit")
    assert_parity(bal.unapplied_fx, 600.0, "unapplied overpayment")


def test_received_refund_without_settlement_type_is_excluded_until_d02_classified(db):
    """H-1: Under D02/FIX-05, RECEIVED with settlement_type=None is still open and could close as CREDIT_NOTE or CARRY_FORWARD."""
    s = _supplier(db, code="SUP-REF-NONE")
    imp = _file(db, s, code="IMP-REF-NONE", inv_amount=10000.0)
    pay = _payment(db, s, imp, amount=10500.0)
    _refund(db, s, imp, pay, amount=500.0, received_amount=500.0, status="RECEIVED", settlement_type=None)

    drafts, _ = ls.collect_ledger_drafts(db, s)
    bal = ls.summarize_balances(drafts, {"USD": 50.0})["USD"]
    assert_parity(bal.balance_fx, -500.0, "RECEIVED with settlement_type=None must NOT post prematurely")


def test_legacy_closed_refund_without_settlement_type_is_included(db):
    """H-1: Pre-D02 legacy CLOSED rows with settlement_type=None and positive received_amount are included."""
    s = _supplier(db, code="SUP-REF-LEGCLS")
    imp = _file(db, s, code="IMP-REF-LEGCLS", inv_amount=10000.0)
    pay = _payment(db, s, imp, amount=10500.0)
    _refund(
        db, s, imp, pay,
        amount=500.0, received_amount=500.0,
        status="CLOSED", settlement_type=None,
        received_date=date(2026, 2, 10), closed_date=date(2026, 2, 12),
    )

    drafts, _ = ls.collect_ledger_drafts(db, s)
    bal = ls.summarize_balances(drafts, {"USD": 50.0})["USD"]
    assert_parity(bal.balance_fx, 0.0, "legacy CLOSED refund with settlement_type=None")


@pytest.mark.parametrize("status", ["DUE", "REQUESTED", "PENDING", "CANCELLED"])
def test_non_received_statuses_excluded(db, status):
    s = _supplier(db, code=f"SUP-ST-{status}")
    imp = _file(db, s, code=f"IMP-ST-{status}", inv_amount=10000.0)
    pay = _payment(db, s, imp, amount=10500.0)
    _refund(db, s, imp, pay, amount=500.0, received_amount=500.0, status=status, settlement_type="REFUND")

    drafts, _ = ls.collect_ledger_drafts(db, s)
    bal = ls.summarize_balances(drafts, {"USD": 50.0})["USD"]
    assert_parity(bal.balance_fx, -500.0, f"status={status} must be excluded")


@pytest.mark.parametrize("stype", ["CREDIT_NOTE", "CARRY_FORWARD"])
def test_non_cash_settlement_types_excluded(db, stype):
    s = _supplier(db, code=f"SUP-TY-{stype}")
    imp = _file(db, s, code=f"IMP-TY-{stype}", inv_amount=10000.0)
    pay = _payment(db, s, imp, amount=10500.0)
    _refund(db, s, imp, pay, amount=500.0, received_amount=500.0, status="CLOSED", settlement_type=stype)

    drafts, _ = ls.collect_ledger_drafts(db, s)
    bal = ls.summarize_balances(drafts, {"USD": 50.0})["USD"]
    assert_parity(bal.balance_fx, -500.0, f"settlement_type={stype} must be excluded")


def test_unknown_settlement_type_fails_closed_even_without_db_check():
    """L-3: Exercise _refund_drafts directly with a stub row carrying settlement_type='OTHER_UNKNOWN'."""
    from types import SimpleNamespace

    class _FakeQuery:
        def __init__(self, rows):
            self._rows = rows

        def filter(self, *args, **kwargs):
            return self

        def order_by(self, *args, **kwargs):
            return self

        def all(self):
            return self._rows

    class _FakeDb:
        def __init__(self, rows):
            self._rows = rows

        def query(self, *args, **kwargs):
            return _FakeQuery(self._rows)

    class _FakeFx:
        def rate_or_none(self, ccy, day):
            return 50.0

    bad_row = SimpleNamespace(
        refund_id=99,
        refund_code="SRF-BAD-99",
        import_file_id=1,
        supplier_id=1,
        payment_id=None,
        swift_reference_no="FT/BAD/99",
        amount=500.0,
        received_amount=500.0,
        currency="USD",
        status="CLOSED",
        settlement_type="OTHER_UNKNOWN",
        received_date=date(2026, 2, 10),
        closed_date=date(2026, 2, 11),
        due_date=date(2026, 2, 6),
        finance_approved_at=None,
        is_active=True,
    )
    warnings = []
    drafts = ls._refund_drafts(_FakeDb([bad_row]), 1, {}, [], _FakeFx(), warnings)
    assert drafts == []
    assert warnings == []


@pytest.mark.parametrize("bad_received", [float("inf"), float("-inf"), float("nan")])
def test_non_finite_received_amount_rejected_in_refund_drafts(bad_received):
    """L-1: math.isfinite() guard rejects inf / -inf / nan received_amount."""
    from types import SimpleNamespace

    class _FakeQuery:
        def __init__(self, rows):
            self._rows = rows

        def filter(self, *args, **kwargs):
            return self

        def order_by(self, *args, **kwargs):
            return self

        def all(self):
            return self._rows

    class _FakeDb:
        def __init__(self, rows):
            self._rows = rows

        def query(self, *args, **kwargs):
            return _FakeQuery(self._rows)

    class _FakeFx:
        def rate_or_none(self, ccy, day):
            return 50.0

    row = SimpleNamespace(
        refund_id=100,
        refund_code="SRF-INF-100",
        import_file_id=1,
        supplier_id=1,
        payment_id=None,
        swift_reference_no="FT/INF/100",
        amount=500.0,
        received_amount=bad_received,
        currency="USD",
        status="RECEIVED",
        settlement_type="REFUND",
        finance_approved_at=datetime(2026, 2, 11, 10, 0, tzinfo=timezone.utc),
        received_date=date(2026, 2, 10),
        closed_date=None,
        due_date=date(2026, 2, 6),
        is_active=True,
    )
    warnings = []
    drafts = ls._refund_drafts(_FakeDb([row]), 1, {}, [], _FakeFx(), warnings)
    assert drafts == []
    assert warnings == []


def test_fifo_prioritizes_invoices_over_refunds_and_open_payable_matches_aging(db):
    """M-1: INVOICE_BILLED allocates before REF in FIFO, and open_payable_fx == aging.total_open_fx."""
    # Case 5 (pure FIFO with unlinked payment): earlier-dated REF must NOT displace later-dated INV.
    inv = ls.LedgerDraft(
        source_key="INV:1:USD:A",
        entry_type=ls.INVOICE_BILLED,
        direction=ls.CREDIT,
        currency="USD",
        amount_fx=1000.0,
        amount_egp=50000.0,
        entry_date=date(2026, 3, 1),
        due_date=date(2026, 3, 1),
        import_file_id=1,
    )
    ref_draft = ls.LedgerDraft(
        source_key="REF:1",
        entry_type=ls.PAYMENT_SETTLED,
        direction=ls.CREDIT,
        currency="USD",
        amount_fx=500.0,
        amount_egp=25000.0,
        entry_date=date(2026, 1, 1),
        due_date=date(2026, 1, 1),
        import_file_id=2,
    )
    unlinked_pay = ls.LedgerDraft(
        source_key="PAY:99",
        entry_type=ls.PAYMENT_SETTLED,
        direction=ls.DEBIT,
        currency="USD",
        amount_fx=1000.0,
        amount_egp=50000.0,
        entry_date=date(2026, 3, 5),
        import_file_id=None,
    )
    ls.allocate_payments([inv, ref_draft, unlinked_pay])
    assert (inv.open_amount_fx, inv.status) == (0.0, ls.STATUS_SETTLED)
    assert (ref_draft.open_amount_fx, ref_draft.status) == (500.0, ls.STATUS_OPEN)
    bal_c5 = ls.summarize_balances([inv, ref_draft, unlinked_pay], {"USD": 50.0})["USD"]
    aging_c5 = ls.build_aging([inv, ref_draft, unlinked_pay], date(2026, 6, 1), {"USD": 50.0})
    assert_parity(bal_c5.open_payable_fx, 0.0, "Case 5 open_payable_fx excludes unmatched REF")
    assert aging_c5 == {}

    # Case 6 (multi-file): File 1 overpaid + refunded settles cleanly; File 2 invoice stays open.
    s6 = _supplier(db, code="SUP-REF-M1-6")
    imp1 = _file(db, s6, code="IMP-M1-1", inv_amount=10000.0, inv_date=date(2026, 2, 1))
    pay1 = _payment(db, s6, imp1, amount=10500.0, day=date(2026, 2, 5))
    _refund(db, s6, imp1, pay1, amount=500.0, received_amount=500.0, received_date=date(2026, 2, 6))
    _file(db, s6, code="IMP-M1-2", inv_amount=3000.0, inv_date=date(2026, 2, 10))
    drafts6, _ = ls.collect_ledger_drafts(db, s6)
    bal6 = ls.summarize_balances(drafts6, {"USD": 50.0})["USD"]
    aging6 = ls.build_aging(drafts6, date(2026, 6, 1), {"USD": 50.0})["USD"]
    assert_parity(bal6.balance_fx, 3000.0, "Case 6 balance_fx")
    assert_parity(bal6.open_payable_fx, aging6.total_open_fx, "Case 6 open_payable_fx == aging.total_open_fx")
    assert_parity(bal6.open_payable_fx, 3000.0, "Case 6 open_payable_fx")

    # Case 9 (standalone unmatched refund): open_payable_fx == aging.total_open_fx == 0.0.
    s9 = _supplier(db, code="SUP-REF-M1-9")
    imp9 = _file(db, s9, code="IMP-M1-9", inv_amount=None)
    _refund(db, s9, imp9, pay=None, amount=300.0, received_amount=300.0, received_date=date(2026, 2, 1))
    drafts9, _ = ls.collect_ledger_drafts(db, s9)
    bal9 = ls.summarize_balances(drafts9, {"USD": 50.0})["USD"]
    aging9 = ls.build_aging(drafts9, date(2026, 6, 1), {"USD": 50.0})
    assert_parity(bal9.open_payable_fx, 0.0, "Case 9 standalone refund open_payable_fx == 0.0")
    assert aging9 == {}


@pytest.mark.parametrize("received_amount", [None, 0.0, -50.0])
def test_missing_or_non_positive_received_amount_excluded(db, received_amount):
    s = _supplier(db, code=f"SUP-AMT-{received_amount}")
    imp = _file(db, s, code=f"IMP-AMT-{received_amount}", inv_amount=10000.0)
    pay = _payment(db, s, imp, amount=10500.0)
    _refund(db, s, imp, pay, amount=500.0, received_amount=received_amount, status="RECEIVED", settlement_type="REFUND")

    drafts, _ = ls.collect_ledger_drafts(db, s)
    bal = ls.summarize_balances(drafts, {"USD": 50.0})["USD"]
    assert_parity(bal.balance_fx, -500.0, f"received_amount={received_amount} must be excluded")


def test_inactive_refund_excluded_and_resync_soft_deletes(db):
    s = _supplier(db, code="SUP-REF-DEL")
    imp = _file(db, s, code="IMP-REF-DEL", inv_amount=10000.0)
    pay = _payment(db, s, imp, amount=10500.0)
    ref = _refund(db, s, imp, pay, amount=500.0, received_amount=500.0, status="RECEIVED", settlement_type="REFUND")

    entries, _ = ls.sync_supplier_ledger(db, s.supplier_id, "tester")
    assert any(e.source_key == f"REF:{ref.refund_id}" for e in entries)
    assert_parity(ls.get_supplier_realtime_balance(db, s.supplier_id)["USD"].balance_fx, 0.0, "active refund")

    ref.is_active = False
    db.commit()

    entries_after, _ = ls.sync_supplier_ledger(db, s.supplier_id, "tester")
    assert not any(e.source_key == f"REF:{ref.refund_id}" for e in entries_after)
    gone = db.query(SupplierLedgerEntry).filter_by(source_key=f"REF:{ref.refund_id}").one()
    assert gone.is_active is False and gone.deleted_by == "tester"
    assert_parity(ls.get_supplier_realtime_balance(db, s.supplier_id)["USD"].balance_fx, -500.0, "inactive refund")


def test_missing_fx_rate_fails_closed_with_warning_never_books_zero_egp(db):
    gbp = Currency(currency_code="GBP", currency_name="British Pound", currency_symbol="GBP", is_active=True)
    db.add(gbp)
    db.commit()

    s = _supplier(db, code="SUP-REF-GBP")
    imp = _file(db, s, code="IMP-REF-GBP", inv_amount=None, ccy="GBP")
    _refund(db, s, imp, pay=None, amount=500.0, received_amount=500.0, ccy="GBP", status="RECEIVED", settlement_type="REFUND")

    drafts, warnings = ls.collect_ledger_drafts(db, s)
    assert [d for d in drafts if d.source_key.startswith("REF:")] == []
    assert any(w.get("code") == ls.WARNING_REFUND_FX_MISSING and w.get("currency") == "GBP" for w in warnings)


def test_egp_refund_and_multicurrency_isolation(db):
    s = _supplier(db, code="SUP-REF-MC")
    imp_usd = _file(db, s, code="IMP-REF-USD", inv_amount=10000.0, ccy="USD", rate=50.0)
    pay_usd = _payment(db, s, imp_usd, amount=10500.0, ccy="USD", rate=50.0)
    _refund(db, s, imp_usd, pay_usd, amount=500.0, received_amount=500.0, ccy="USD")

    _file(db, s, code="IMP-REF-EUR", inv_amount=4000.0, ccy="EUR", rate=55.0)

    imp_egp = _file(db, s, code="IMP-REF-EGP", inv_amount=20000.0, ccy="EGP", rate=1.0)
    pay_egp = _payment(db, s, imp_egp, amount=25000.0, ccy="EGP", rate=1.0)
    _refund(db, s, imp_egp, pay_egp, amount=5000.0, received_amount=5000.0, ccy="EGP")

    drafts, warnings = ls.collect_ledger_drafts(db, s)
    assert warnings == []
    balances = ls.summarize_balances(drafts, {"USD": 50.0, "EUR": 55.0, "EGP": 1.0})
    assert_parity(balances["USD"].balance_fx, 0.0, "USD settled")
    assert_parity(balances["EUR"].balance_fx, 4000.0, "EUR untouched")
    assert_parity(balances["EGP"].balance_fx, 0.0, "EGP settled")
    assert_parity(balances["EGP"].book_balance_egp, 0.0, "EGP book balance")


def test_aging_excludes_refund_entries_and_legacy_null_supplier_id_is_picked_up(db):
    s = _supplier(db, code="SUP-REF-LEG")
    imp = _file(db, s, code="IMP-REF-LEG", inv_amount=10000.0, inv_date=date(2026, 2, 1))
    pay = _payment(db, s, imp, amount=10500.0, day=date(2026, 2, 5))
    # Legacy refund row with supplier_id=None linked via import_file_id
    _refund(
        db, s, imp, pay,
        amount=500.0, received_amount=500.0,
        status="RECEIVED", settlement_type="REFUND",
        supplier_id_override=None,
    )
    drafts, _ = ls.collect_ledger_drafts(db, s)
    bal = ls.summarize_balances(drafts, {"USD": 50.0})["USD"]
    assert_parity(bal.balance_fx, 0.0, "legacy null supplier_id refund applied")
    aging = ls.build_aging(drafts, date(2026, 6, 1), {"USD": 50.0})
    assert aging == {}  # nothing open or unapplied

    # Even an unmatched standalone refund must NEVER appear as an overdue invoice in aging.
    s2 = _supplier(db, code="SUP-REF-UNM")
    imp2 = _file(db, s2, code="IMP-REF-UNM", inv_amount=None)
    _refund(db, s2, imp2, pay=None, amount=300.0, received_amount=300.0, received_date=date(2026, 1, 1))
    drafts2, _ = ls.collect_ledger_drafts(db, s2)
    assert ls.build_aging(drafts2, date(2026, 6, 1), {"USD": 50.0}) == {}


def test_credit_limit_po_netting_does_not_count_refund_as_invoiced(db):
    s = _supplier(db, code="SUP-REF-CL", limit=20000.0, limit_ccy="USD")
    company = ImportCompany(
        importer_name="CL Co", address="Cairo", country="Egypt", importer_id="IMP-CL",
        importer_id_expiry=date.today() + timedelta(days=120), vat_id="VAT-CL",
        vat_id_expiry=date.today() + timedelta(days=90), registration_number="REG-CL",
        registration_expiry=date.today() + timedelta(days=60), is_active=True,
    )
    inco = Incoterm(incoterm_code="FOB", incoterm_name="Free On Board", is_active=True)
    db.add_all([company, inco])
    db.flush()
    project = Project(
        project_name="CL Proj", project_code="PRJ-REF-CL", project_owner="QA",
        company_id=company.company_id, supplier_id=s.supplier_id, incoterm_id=inco.incoterm_id, is_active=True,
    )
    db.add(project)
    db.flush()
    usd = db.query(Currency).filter_by(currency_code="USD").one()
    imp = _file(db, s, code="IMP-REF-CL", inv_amount=10000.0)
    pay = _payment(db, s, imp, amount=10500.0)
    _refund(db, s, imp, pay, amount=500.0, received_amount=500.0)
    po = PurchaseOrder(
        po_number="PO-REF-CL", import_file_id=imp.import_file_id, project_id=project.project_id,
        company_id=company.company_id, supplier_id=s.supplier_id, incoterm_id=inco.incoterm_id,
        currency_id=usd.currency_id, total_amount_fob=12000.0, country_of_origin="DE",
        status="Approved", is_active=True,
    )
    db.add(po)
    db.commit()

    # Open PO = 12,000 - 10,000 invoiced = 2,000 (MUST NOT subtract the 500 refund!)
    check = ls.check_supplier_credit_limit(db, s.supplier_id, 0.0, "USD")
    assert_parity(check.open_po_amount, 2000.0, "open PO netted by invoice only, not refund")
    assert_parity(check.utilization_amount, 2000.0, "utilization = balance(0) + open_po(2000)")
