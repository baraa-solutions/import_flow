"""
Unit tests for FIX-06 (financial) — Owner Decision OWN-01:

OUR bank commission is booked as a separate bank expense, the supplier ledger is
posted with the net supplier amount only, and the bank commission is added to the
shipment total cost exactly once. It never enters the customs value / duty base.

Owner example:
    10,000 USD + 25 USD OUR fee @ 50 EGP/USD
    - Supplier ledger entry: amount_fx == 10,000.00, amount_egp == 500,000.00
    - Separate bank commission expense: 1,250.00 EGP (emitted once)
    - Shipment total cost: 501,250.00 EGP (increases by 501,250.00, NOT 502,500.00, NOT 500,000.00)
    - Customs value / duty base: 500,000.00 EGP (does NOT include 1,250.00)

Covers BOTH the manual payment reconciliation path and the raw MT103 batch reconciliation path,
plus SHA, BEN, cross-currency commission, and missing FX rate handling.
"""
from datetime import date

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database.database import Base
from modules.auth.seed_rbac import seed_rbac
from modules.currencies.model import Currency, ExchangeRate
from modules.currencies.service import clear_currency_cache
from modules.financial_approval import service as fa_service
from modules.financial_approval.model import PaymentRequestSession
from modules.financial_approval.schemas import (
    PaymentRequestCreate,
    SmartSwiftReconcileRequest,
    SwiftBatchConfirmRequest,
    SwiftBatchReconcileRequest,
    SwiftReconciliationRequest,
)
from modules.financial_settlement.actual_settlement_service import (
    aggregate_shipment_invoices_service,
    calculate_actual_landed_cost_service,
)
from modules.financial_settlement.fob_valuation_service import resolve_fob_valuation
from modules.import_companies.model import ImportCompany
from modules.import_files.model import ImportFile
from modules.suppliers import ledger_service as ls
from modules.suppliers.model import Supplier, SupplierLedgerEntry


@pytest.fixture
def env():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = SessionLocal()
    clear_currency_cache()
    seed_rbac(session)

    usd = Currency(currency_code="USD", currency_name="US Dollar", currency_symbol="$", is_active=True)
    eur = Currency(currency_code="EUR", currency_name="Euro", currency_symbol="€", is_active=True)
    gbp = Currency(currency_code="GBP", currency_name="Pound Sterling", currency_symbol="£", is_active=True)
    egp = Currency(
        currency_code="EGP",
        currency_name="Egyptian Pound",
        currency_symbol="EGP",
        is_base_currency=True,
        is_active=True,
    )
    session.add_all([usd, eur, gbp, egp])
    session.flush()

    today = date.today()
    session.add_all([
        ExchangeRate(
            currency_id=usd.currency_id,
            effective_date=today,
            commercial_rate=50.0,
            customs_rate=50.0,
            is_active=True,
        ),
        ExchangeRate(
            currency_id=eur.currency_id,
            effective_date=today,
            commercial_rate=55.0,
            customs_rate=55.0,
            is_active=True,
        ),
        # Intentionally NO ExchangeRate for GBP (missing-rate tests).
    ])

    company = ImportCompany(
        importer_name="FIX-06 Imports",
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
        supplier_code="SUP-FIX06",
        company_name="FIX-06 Supplier Ltd",
        supplier_type="Manufacturer",
        registration_type="Factory",
        foreign_exporter_id="EXP-FIX06",
        foreign_exporter_country="Italy",
        foreign_exporter_country_code="IT",
        address="Milan",
        currency="USD",
        is_active=True,
    )
    session.add_all([company, supplier])
    session.commit()
    session.refresh(company)
    session.refresh(supplier)

    imp = ImportFile(
        import_file_code="IMP-FIX06-01",
        custom_file_number="FILE-FIX06-01",
        company_id=company.company_id,
        company_name=company.importer_name,
        supplier_id=supplier.supplier_id,
        supplier_name=supplier.company_name,
        estimated_cost=10000.0,
        estimated_cost_currency="USD",
        payment_term="ADVANCE_PAYMENT",
        file_opening_date=today,
        form46_date=today,
        invoices_data=[
            {
                "invoice_no": "INV-FIX06-001",
                "invoice_date": today.isoformat(),
                "amount": 10000.0,
                "currency": "USD",
                "exchange_rate": 50.0,
            }
        ],
        is_active=True,
    )
    session.add(imp)
    session.commit()
    session.refresh(imp)

    try:
        yield session, imp, supplier
    finally:
        session.close()
        clear_currency_cache()
        engine.dispose()


def _create_approved_payment(db, imp, supplier, *, amount=10000.0, charge_bearer="OUR"):
    created = fa_service.create_payment_request_service(
        db,
        PaymentRequestCreate(
            title="FIX-06 Supplier Transfer",
            import_file_id=imp.import_file_id,
            supplier_id=supplier.supplier_id,
            supplier_name=supplier.company_name,
            payment_type="ADVANCE_PAYMENT",
            requested_amount=amount,
            currency_code="USD",
            exchange_rate=50.0,
            due_date=date.today(),
            request_date=date.today(),
            charge_bearer=charge_bearer,
        ),
        current_user_name="finance_maker",
    )
    return fa_service.approve_payment_request_service(
        db, created.payment_id, current_user_name="finance_approver"
    )


def _assert_supplier_ledger_payment(db, supplier, *, expected_fx: float, expected_egp: float, expected_ccy: str = "USD"):
    entries, _ = ls.sync_supplier_ledger(db, supplier.supplier_id, "tester")
    pay_entries = [
        e for e in entries
        if e.entry_type in (ls.ADVANCE_PAID, ls.PAYMENT_SETTLED) and e.is_active
    ]
    assert len(pay_entries) == 1
    assert pay_entries[0].currency == expected_ccy
    assert pay_entries[0].amount_fx == pytest.approx(expected_fx, abs=0.01)
    assert pay_entries[0].amount_egp == pytest.approx(expected_egp, abs=0.01)
    return pay_entries[0]


def _assert_our_owner_example(db, imp, supplier, pay_id: int, *, expected_total_egp: float = 501250.0, expected_comm_egp: float = 1250.0):
    # 1. Supplier ledger posts NET supplier amount only (10,000 USD = 500,000 EGP).
    _assert_supplier_ledger_payment(db, supplier, expected_fx=10000.0, expected_egp=500000.0)

    # 2. Settlement emits separate bank commission row ONCE, and total is 501,250.00 (no double count).
    agg = aggregate_shipment_invoices_service(db, imp.import_file_id)
    comm_rows = [inv for inv in agg.invoices if inv.invoice_id == f"SWF-COMM-{pay_id}"]
    assert len(comm_rows) == 1
    assert comm_rows[0].party_type == "BANK"
    assert comm_rows[0].category == "Bank & Financing Charges"
    assert comm_rows[0].source_module == "SWIFT Bank Commission"
    assert comm_rows[0].amount_egp == pytest.approx(expected_comm_egp, abs=0.01)
    assert comm_rows[0].paid_amount_egp == pytest.approx(expected_comm_egp, abs=0.01)

    goods_rows = [inv for inv in agg.invoices if inv.category == "Commercial Goods"]
    assert len(goods_rows) == 1
    assert goods_rows[0].amount_egp == pytest.approx(500000.0, abs=0.01)
    assert goods_rows[0].paid_amount_egp == pytest.approx(500000.0, abs=0.01)
    assert goods_rows[0].remaining_amount_egp == pytest.approx(0.0, abs=0.01)
    assert goods_rows[0].payment_status == "PAID"

    assert agg.total_amount_egp == pytest.approx(expected_total_egp, abs=0.01)
    assert agg.total_paid_egp == pytest.approx(expected_total_egp, abs=0.01)
    assert agg.fx_difference_egp == pytest.approx(0.0, abs=0.01)

    # 3. Landed cost includes bank fee ONCE in Other & Admin, never in Customs Duty / VAT & Taxes.
    lc = calculate_actual_landed_cost_service(db, imp.import_file_id)
    assert lc.actual_total_fob_egp == pytest.approx(500000.0, abs=0.01)
    assert lc.actual_total_expenses_egp == pytest.approx(expected_comm_egp, abs=0.01)
    assert lc.actual_total_landed_cost_egp == pytest.approx(expected_total_egp, abs=0.01)
    by_cat = {c.category: c.actual_egp for c in lc.categories_breakdown}
    assert by_cat["Customs Duty"] == pytest.approx(0.0, abs=0.01)
    assert by_cat["VAT & Taxes"] == pytest.approx(0.0, abs=0.01)
    assert by_cat["Other & Admin"] == pytest.approx(expected_comm_egp, abs=0.01)

    # 4. Customs value / FOB valuation excludes the 1,250.00 bank fee.
    val = resolve_fob_valuation(db, imp.import_file_id)
    assert val.fob_total_egp == pytest.approx(500000.0, abs=0.01)
    assert val.fob_exchange_rate == pytest.approx(50.0, abs=1e-4)
    assert val.payable_total_egp == pytest.approx(500000.0, abs=0.01)
    assert val.customs_value_egp == pytest.approx(500000.0, abs=0.01)


class TestFix06BatchMt103Path:
    def test_batch_our_32a_10025_33b_10000_71g_25_at_50(self, env):
        db, imp, supplier = env
        yymmdd = date.today().strftime("%y%m%d")
        pay = _create_approved_payment(db, imp, supplier, amount=10000.0, charge_bearer="OUR")
        raw = (
            ":20:FT/FIX06/OUR01\n"
            f":32A:{yymmdd}USD10025,00\n"
            ":33B:USD10000,00\n"
            ":59:/1234567890\n"
            "FIX-06 Supplier Ltd\n"
            ":71A:OUR\n"
            ":71G:USD25,00\n"
        )
        batch = fa_service.extract_swift_for_review_service(db, raw, "our.txt", "Text File")
        fa_service.confirm_swift_batch_review_service(
            db, batch.batch_id, SwiftBatchConfirmRequest(), acting_user="finance_approver"
        )
        rec = fa_service.reconcile_reviewed_batch_service(
            db,
            batch.batch_id,
            SwiftBatchReconcileRequest(payment_id=pay.payment_id, auto_execute=True),
            acting_user="finance_approver",
        )
        assert rec.status == "Paid"
        assert rec.swift_charge_bearer == "OUR"
        assert rec.gross_transferred_amount == 10000.0
        assert rec.net_received_amount == 10000.0
        assert rec.supplier_deducted_fee_amount == 0.0
        assert rec.our_bank_commission_amount == 25.0
        assert rec.our_bank_commission_currency == "USD"
        assert rec.our_bank_commission_egp == 1250.0
        assert rec.paid_exchange_rate == pytest.approx(50.0, abs=1e-6)
        # paid_amount_egp represents the supplier principal in EGP (excluding separate OUR bank commission).
        assert rec.paid_amount_egp == pytest.approx(500000.0, abs=0.01)

        _assert_our_owner_example(db, imp, supplier, pay.payment_id)

    def test_batch_our_with_cross_currency_71g_eur(self, env):
        db, imp, supplier = env
        yymmdd = date.today().strftime("%y%m%d")
        pay = _create_approved_payment(db, imp, supplier, amount=10000.0, charge_bearer="OUR")
        raw = (
            ":20:FT/FIX06/OUREUR\n"
            f":32A:{yymmdd}USD10000,00\n"
            ":33B:USD10000,00\n"
            ":59:/1234567890\n"
            "FIX-06 Supplier Ltd\n"
            ":71A:OUR\n"
            ":71G:EUR12,00\n"
        )
        batch = fa_service.extract_swift_for_review_service(db, raw, "our_eur.txt", "Text File")
        fa_service.confirm_swift_batch_review_service(
            db, batch.batch_id, SwiftBatchConfirmRequest(), acting_user="finance_approver"
        )
        rec = fa_service.reconcile_reviewed_batch_service(
            db,
            batch.batch_id,
            SwiftBatchReconcileRequest(payment_id=pay.payment_id, auto_execute=True),
            acting_user="finance_approver",
        )
        assert rec.our_bank_commission_amount == 12.0
        assert rec.our_bank_commission_currency == "EUR"
        assert rec.our_bank_commission_egp == pytest.approx(660.0, abs=0.01)
        assert rec.paid_amount_egp == pytest.approx(500000.0, abs=0.01)

        _assert_our_owner_example(db, imp, supplier, pay.payment_id, expected_total_egp=500660.0, expected_comm_egp=660.0)

    def test_batch_sha_keeps_net_and_no_bank_commission(self, env):
        db, imp, supplier = env
        yymmdd = date.today().strftime("%y%m%d")
        pay = _create_approved_payment(db, imp, supplier, amount=10000.0, charge_bearer="SHA")
        raw = (
            ":20:FT/FIX06/SHA01\n"
            f":32A:{yymmdd}USD9950,00\n"
            ":33B:USD10000,00\n"
            ":59:/1234567890\n"
            "FIX-06 Supplier Ltd\n"
            ":71A:SHA\n"
            ":71F:USD50,00\n"
        )
        batch = fa_service.extract_swift_for_review_service(db, raw, "sha.txt", "Text File")
        fa_service.confirm_swift_batch_review_service(
            db, batch.batch_id, SwiftBatchConfirmRequest(), acting_user="finance_approver"
        )
        rec = fa_service.reconcile_reviewed_batch_service(
            db,
            batch.batch_id,
            SwiftBatchReconcileRequest(payment_id=pay.payment_id, auto_execute=True),
            acting_user="finance_approver",
        )
        assert rec.gross_transferred_amount == 10000.0
        assert rec.supplier_deducted_fee_amount == 50.0
        assert rec.net_received_amount == 9950.0
        assert rec.our_bank_commission_amount is None
        assert rec.paid_amount_egp == pytest.approx(497500.0, abs=0.01)

        _assert_supplier_ledger_payment(db, supplier, expected_fx=9950.0, expected_egp=497500.0)

        agg = aggregate_shipment_invoices_service(db, imp.import_file_id)
        assert not [inv for inv in agg.invoices if inv.invoice_id.startswith("SWF-COMM-")]
        goods = [inv for inv in agg.invoices if inv.category == "Commercial Goods"][0]
        assert goods.amount_egp == pytest.approx(500000.0, abs=0.01)
        assert goods.paid_amount_egp == pytest.approx(497500.0, abs=0.01)
        assert goods.remaining_amount_egp == pytest.approx(2500.0, abs=0.01)

        val = resolve_fob_valuation(db, imp.import_file_id)
        assert val.fob_exchange_rate == pytest.approx(50.0, abs=1e-4)
        assert val.fob_total_egp == pytest.approx(500000.0, abs=0.01)

    def test_batch_ben_keeps_net_and_no_bank_commission(self, env):
        db, imp, supplier = env
        yymmdd = date.today().strftime("%y%m%d")
        pay = _create_approved_payment(db, imp, supplier, amount=10000.0, charge_bearer="BEN")
        raw = (
            ":20:FT/FIX06/BEN01\n"
            f":32A:{yymmdd}USD9960,00\n"
            ":59:/1234567890\n"
            "FIX-06 Supplier Ltd\n"
            ":71A:BEN\n"
            ":71F:USD40,00\n"
        )
        batch = fa_service.extract_swift_for_review_service(db, raw, "ben.txt", "Text File")
        fa_service.confirm_swift_batch_review_service(
            db, batch.batch_id, SwiftBatchConfirmRequest(), acting_user="finance_approver"
        )
        rec = fa_service.reconcile_reviewed_batch_service(
            db,
            batch.batch_id,
            SwiftBatchReconcileRequest(payment_id=pay.payment_id, auto_execute=True),
            acting_user="finance_approver",
        )
        assert rec.gross_transferred_amount == 10000.0
        assert rec.supplier_deducted_fee_amount == 40.0
        assert rec.net_received_amount == 9960.0
        assert rec.our_bank_commission_amount is None
        assert rec.paid_amount_egp == pytest.approx(498000.0, abs=0.01)

        _assert_supplier_ledger_payment(db, supplier, expected_fx=9960.0, expected_egp=498000.0)

        agg = aggregate_shipment_invoices_service(db, imp.import_file_id)
        assert not [inv for inv in agg.invoices if inv.invoice_id.startswith("SWF-COMM-")]
        goods = [inv for inv in agg.invoices if inv.category == "Commercial Goods"][0]
        assert goods.amount_egp == pytest.approx(500000.0, abs=0.01)
        assert goods.paid_amount_egp == pytest.approx(498000.0, abs=0.01)
        assert goods.remaining_amount_egp == pytest.approx(2000.0, abs=0.01)

        val = resolve_fob_valuation(db, imp.import_file_id)
        assert val.fob_exchange_rate == pytest.approx(50.0, abs=1e-4)


class TestFix06ManualPaymentPath:
    def test_manual_our_explicit_gross_net_and_debit_501250(self, env):
        db, imp, supplier = env
        pay = _create_approved_payment(db, imp, supplier, amount=10000.0, charge_bearer="OUR")
        rec = fa_service.reconcile_swift_service(
            db,
            pay.payment_id,
            SwiftReconciliationRequest(
                swift_reference_no="SWF-MAN-OUR-01",
                swift_receipt_date=date.today(),
                swift_transferred_amount=10025.0,
                swift_transferred_currency="USD",
                swift_debit_amount_egp=501250.0,
                swift_charge_bearer="OUR",
                gross_transferred_amount=10000.0,
                supplier_deducted_fee_amount=0.0,
                net_received_amount=10000.0,
                our_bank_commission_amount=25.0,
                our_bank_commission_currency="USD",
                variance_reason_code="BANK_FEE",
            ),
            current_user_name="finance_approver",
        )
        assert rec.paid_exchange_rate == pytest.approx(50.0, abs=1e-6)
        assert rec.paid_amount_egp == pytest.approx(500000.0, abs=0.01)
        assert rec.our_bank_commission_egp == pytest.approx(1250.0, abs=0.01)

        _assert_our_owner_example(db, imp, supplier, pay.payment_id)

    def test_manual_our_bundled_without_explicit_gross_or_net(self, env):
        db, imp, supplier = env
        pay = _create_approved_payment(db, imp, supplier, amount=10000.0, charge_bearer="OUR")
        rec = fa_service.reconcile_swift_service(
            db,
            pay.payment_id,
            SwiftReconciliationRequest(
                swift_reference_no="SWF-MAN-OUR-02",
                swift_receipt_date=date.today(),
                swift_transferred_amount=10025.0,
                swift_transferred_currency="USD",
                swift_debit_amount_egp=501250.0,
                swift_charge_bearer="OUR",
                our_bank_commission_amount=25.0,
                our_bank_commission_currency="USD",
                variance_reason_code="BANK_FEE",
            ),
            current_user_name="finance_approver",
        )
        assert rec.gross_transferred_amount == 10000.0
        assert rec.net_received_amount == 10000.0
        assert rec.supplier_deducted_fee_amount == 0.0
        assert rec.paid_exchange_rate == pytest.approx(50.0, abs=1e-6)
        assert rec.paid_amount_egp == pytest.approx(500000.0, abs=0.01)
        assert rec.our_bank_commission_egp == pytest.approx(1250.0, abs=0.01)

        _assert_our_owner_example(db, imp, supplier, pay.payment_id)

    def test_manual_our_principal_10000_plus_separate_fee_25(self, env):
        db, imp, supplier = env
        pay = _create_approved_payment(db, imp, supplier, amount=10000.0, charge_bearer="OUR")
        rec = fa_service.reconcile_swift_service(
            db,
            pay.payment_id,
            SwiftReconciliationRequest(
                swift_reference_no="SWF-MAN-OUR-03",
                swift_receipt_date=date.today(),
                swift_transferred_amount=10000.0,
                swift_transferred_currency="USD",
                swift_charge_bearer="OUR",
                our_bank_commission_amount=25.0,
                our_bank_commission_currency="USD",
            ),
            current_user_name="finance_approver",
        )
        assert rec.paid_exchange_rate == pytest.approx(50.0, abs=1e-6)
        assert rec.paid_amount_egp == pytest.approx(500000.0, abs=0.01)
        assert rec.our_bank_commission_egp == pytest.approx(1250.0, abs=0.01)

        _assert_our_owner_example(db, imp, supplier, pay.payment_id)

    def test_smart_reconcile_manual_our_bundled(self, env):
        db, imp, supplier = env
        pay = _create_approved_payment(db, imp, supplier, amount=10000.0, charge_bearer="OUR")
        rec = fa_service.smart_reconcile_swift_service(
            db,
            SmartSwiftReconcileRequest(
                payment_id=pay.payment_id,
                swift_reference_no="SWF-SMART-OUR-01",
                swift_receipt_date=date.today(),
                swift_transferred_amount=10025.0,
                swift_transferred_currency="USD",
                swift_debit_amount_egp=501250.0,
                swift_charge_bearer="OUR",
                gross_transferred_amount=10000.0,
                supplier_deducted_fee_amount=0.0,
                net_received_amount=10000.0,
                our_bank_commission_amount=25.0,
                our_bank_commission_currency="USD",
                variance_reason_code="BANK_FEE",
                auto_execute=True,
            ),
            current_user_name="finance_approver",
        )
        assert rec.paid_exchange_rate == pytest.approx(50.0, abs=1e-6)
        assert rec.paid_amount_egp == pytest.approx(500000.0, abs=0.01)
        assert rec.our_bank_commission_egp == pytest.approx(1250.0, abs=0.01)

        _assert_our_owner_example(db, imp, supplier, pay.payment_id)

    def test_missing_cross_currency_commission_rate_fails_closed(self, env):
        db, imp, supplier = env
        pay = _create_approved_payment(db, imp, supplier, amount=10000.0, charge_bearer="OUR")
        with pytest.raises(HTTPException) as exc:
            fa_service.reconcile_swift_service(
                db,
                pay.payment_id,
                SwiftReconciliationRequest(
                    swift_reference_no="SWF-NO-GBP-RATE",
                    swift_receipt_date=date.today(),
                    swift_transferred_amount=10000.0,
                    swift_transferred_currency="USD",
                    swift_charge_bearer="OUR",
                    our_bank_commission_amount=20.0,
                    our_bank_commission_currency="GBP",
                ),
                current_user_name="finance_approver",
            )
        assert exc.value.status_code == 400
        assert exc.value.detail["code"] == "FA_FX_RATE_MISSING"

        # Settlement also must NOT silently swallow a stored cross-currency commission with no rate.
        direct = PaymentRequestSession(
            payment_code="PAY-FIX06-MISS",
            title="Direct missing FX commission",
            import_file_id=imp.import_file_id,
            supplier_id=supplier.supplier_id,
            supplier_name=supplier.company_name,
            payment_type="ADVANCE_PAYMENT",
            requested_amount=10000.0,
            currency_code="USD",
            exchange_rate=50.0,
            requested_amount_egp=500000.0,
            due_date=date.today(),
            request_date=date.today(),
            status="Paid",
            swift_reference_no="SWF-DIRECT-GBP",
            swift_receipt_date=date.today(),
            swift_transferred_amount=10000.0,
            swift_transferred_currency="USD",
            swift_charge_bearer="OUR",
            gross_transferred_amount=10000.0,
            net_received_amount=10000.0,
            our_bank_commission_amount=20.0,
            our_bank_commission_currency="GBP",
            our_bank_commission_egp=None,
            paid_amount_egp=500000.0,
            paid_exchange_rate=50.0,
            is_active=True,
        )
        db.add(direct)
        db.commit()

        with pytest.raises(HTTPException) as s_exc:
            aggregate_shipment_invoices_service(db, imp.import_file_id, preview=False)
        assert s_exc.value.status_code == 409
        assert s_exc.value.detail["code"] == "SETTLEMENT_FX_RATE_MISSING"

        agg_preview = aggregate_shipment_invoices_service(db, imp.import_file_id, preview=True)
        assert any(m.code == "SETTLEMENT_FX_RATE_MISSING" for m in agg_preview.messages)
        comm_rows = [inv for inv in agg_preview.invoices if inv.invoice_id == f"SWF-COMM-{direct.payment_id}"]
        assert len(comm_rows) == 1
        assert comm_rows[0].amount_egp is None
        assert agg_preview.total_amount_egp is None


class TestFix06LedgerDefenseInDepth:
    def test_ledger_excludes_bundled_our_commission_even_if_paid_egp_was_gross(self, env):
        db, imp, supplier = env
        row = PaymentRequestSession(
            payment_code="PAY-FIX06-LEGDEF",
            title="Bundled OUR row",
            import_file_id=imp.import_file_id,
            supplier_id=supplier.supplier_id,
            supplier_name=supplier.company_name,
            payment_type="ADVANCE_PAYMENT",
            requested_amount=10000.0,
            currency_code="USD",
            exchange_rate=50.0,
            requested_amount_egp=500000.0,
            due_date=date.today(),
            request_date=date.today(),
            status="Paid",
            swift_reference_no="SWF-LEGDEF-01",
            swift_receipt_date=date.today(),
            swift_transferred_amount=10025.0,
            swift_transferred_currency="USD",
            swift_charge_bearer="OUR",
            gross_transferred_amount=10000.0,
            supplier_deducted_fee_amount=0.0,
            net_received_amount=10000.0,
            our_bank_commission_amount=25.0,
            our_bank_commission_currency="USD",
            our_bank_commission_egp=1250.0,
            paid_amount_egp=501250.0,
            paid_exchange_rate=50.0,
            is_active=True,
        )
        db.add(row)
        db.commit()

        _assert_supplier_ledger_payment(db, supplier, expected_fx=10000.0, expected_egp=500000.0)


class TestFix06ReviewRegressions:
    def test_probe1_pre_fix06_bundled_our_row_no_double_count_in_fob_or_fx_diff(self, env):
        """HIGH #1: Pre-FIX-06 bundled OUR row (paid_amount_egp=501250, paid_exchange_rate=50.0)
        must yield FOB 500000, settlement total 501250, and fx_difference_egp 0.0."""
        db, imp, supplier = env
        row = PaymentRequestSession(
            payment_code="PAY-FIX06-PROBE1",
            title="Pre-FIX-06 bundled OUR row",
            import_file_id=imp.import_file_id,
            supplier_id=supplier.supplier_id,
            supplier_name=supplier.company_name,
            payment_type="ADVANCE_PAYMENT",
            requested_amount=10000.0,
            currency_code="USD",
            exchange_rate=50.0,
            requested_amount_egp=500000.0,
            due_date=date.today(),
            request_date=date.today(),
            status="Paid",
            swift_reference_no="SWF-PROBE1-01",
            swift_receipt_date=date.today(),
            swift_transferred_amount=10025.0,
            swift_transferred_currency="USD",
            swift_charge_bearer="OUR",
            gross_transferred_amount=10000.0,
            supplier_deducted_fee_amount=0.0,
            net_received_amount=10000.0,
            our_bank_commission_amount=25.0,
            our_bank_commission_currency="USD",
            our_bank_commission_egp=1250.0,
            paid_amount_egp=501250.0,
            paid_exchange_rate=50.0,
            is_active=True,
        )
        db.add(row)
        db.commit()
        db.refresh(row)

        _assert_our_owner_example(db, imp, supplier, row.payment_id)

    def test_probe2_manual_bundled_our_with_gross_and_net_none(self, env):
        """HIGH #2: Bundled OUR with gross=5000 and net=None must derive net=5000,
        post supplier ledger (5000 USD, 250000 EGP), and keep goods_paid=250000."""
        db, imp, supplier = env
        imp.invoices_data = [
            {
                "invoice_no": "INV-FIX06-5K",
                "invoice_date": date.today().isoformat(),
                "amount": 5000.0,
                "currency": "USD",
                "exchange_rate": 50.0,
            }
        ]
        db.commit()

        pay = _create_approved_payment(db, imp, supplier, amount=5000.0, charge_bearer="OUR")
        rec = fa_service.reconcile_swift_service(
            db,
            pay.payment_id,
            SwiftReconciliationRequest(
                swift_reference_no="SWF-PROBE2-01",
                swift_receipt_date=date.today(),
                swift_transferred_amount=5025.0,
                swift_transferred_currency="USD",
                swift_debit_amount_egp=251250.0,
                swift_charge_bearer="OUR",
                gross_transferred_amount=5000.0,
                net_received_amount=None,
                our_bank_commission_amount=25.0,
                our_bank_commission_currency="USD",
                variance_reason_code="BANK_FEE",
            ),
            current_user_name="finance_approver",
        )
        assert rec.gross_transferred_amount == 5000.0
        assert rec.net_received_amount == 5000.0
        assert rec.supplier_deducted_fee_amount == 0.0
        assert rec.paid_amount_egp == pytest.approx(250000.0, abs=0.01)
        assert rec.our_bank_commission_egp == pytest.approx(1250.0, abs=0.01)

        _assert_supplier_ledger_payment(db, supplier, expected_fx=5000.0, expected_egp=250000.0)

        agg = aggregate_shipment_invoices_service(db, imp.import_file_id)
        goods = [inv for inv in agg.invoices if inv.category == "Commercial Goods"][0]
        assert goods.paid_amount_egp == pytest.approx(250000.0, abs=0.01)
        assert agg.total_amount_egp == pytest.approx(251250.0, abs=0.01)

    def test_probe2b_direct_bundled_our_with_net_none_uses_principal_fx(self, env):
        """HIGH #2: payment_currency_and_amount and settlement paid_fc_by_curr must use
        principal foreign amount (5000) when net_received_amount is None on a bundled OUR row."""
        db, imp, supplier = env
        imp.invoices_data = [
            {
                "invoice_no": "INV-FIX06-5KB",
                "invoice_date": date.today().isoformat(),
                "amount": 5000.0,
                "currency": "USD",
                "exchange_rate": 50.0,
            }
        ]
        direct = PaymentRequestSession(
            payment_code="PAY-FIX06-PROBE2B",
            title="Bundled OUR net None",
            import_file_id=imp.import_file_id,
            supplier_id=supplier.supplier_id,
            supplier_name=supplier.company_name,
            payment_type="ADVANCE_PAYMENT",
            requested_amount=5000.0,
            currency_code="USD",
            exchange_rate=50.0,
            requested_amount_egp=250000.0,
            due_date=date.today(),
            request_date=date.today(),
            status="Paid",
            swift_reference_no="SWF-PROBE2B-01",
            swift_receipt_date=date.today(),
            swift_transferred_amount=5025.0,
            swift_transferred_currency="USD",
            swift_charge_bearer="OUR",
            gross_transferred_amount=5000.0,
            net_received_amount=None,
            our_bank_commission_amount=25.0,
            our_bank_commission_currency="USD",
            our_bank_commission_egp=1250.0,
            paid_amount_egp=250000.0,
            paid_exchange_rate=50.0,
            is_active=True,
        )
        db.add(direct)
        db.commit()
        db.refresh(direct)

        assert ls.payment_currency_and_amount(direct) == ("USD", 5000.0)
        _assert_supplier_ledger_payment(db, supplier, expected_fx=5000.0, expected_egp=250000.0)

        agg = aggregate_shipment_invoices_service(db, imp.import_file_id)
        goods = [inv for inv in agg.invoices if inv.category == "Commercial Goods"][0]
        assert goods.paid_amount_egp == pytest.approx(250000.0, abs=0.01)

    @pytest.mark.parametrize("comm_egp", [1250.0, None])
    def test_probe3_post_fix06_ledger_no_double_subtraction_when_paid_rate_none(self, env, comm_egp):
        """HIGH #3: When paid_exchange_rate is None on a post-FIX-06 bundled OUR row
        (paid_amount_egp already 500000), ledger must NOT subtract commission or prorate."""
        db, imp, supplier = env
        row = PaymentRequestSession(
            payment_code=f"PAY-FIX06-PROBE3-{comm_egp}",
            title="Post-FIX-06 paid_rate None",
            import_file_id=imp.import_file_id,
            supplier_id=supplier.supplier_id,
            supplier_name=supplier.company_name,
            payment_type="ADVANCE_PAYMENT",
            requested_amount=10000.0,
            currency_code="USD",
            exchange_rate=50.0,
            requested_amount_egp=500000.0,
            due_date=date.today(),
            request_date=date.today(),
            status="Paid",
            swift_reference_no=f"SWF-PROBE3-{comm_egp}",
            swift_receipt_date=date.today(),
            swift_transferred_amount=10025.0,
            swift_transferred_currency="USD",
            swift_charge_bearer="OUR",
            gross_transferred_amount=10000.0,
            supplier_deducted_fee_amount=0.0,
            net_received_amount=10000.0,
            our_bank_commission_amount=25.0,
            our_bank_commission_currency="USD",
            our_bank_commission_egp=comm_egp,
            paid_amount_egp=500000.0,
            paid_exchange_rate=None,
            is_active=True,
        )
        db.add(row)
        db.commit()

        _assert_supplier_ledger_payment(db, supplier, expected_fx=10000.0, expected_egp=500000.0)

    def test_probe6_cross_currency_commission_uses_swift_receipt_date_rate(self, env):
        """MEDIUM #2a: Cross-currency :71G: EUR commission must use the rate effective on
        swift_receipt_date (52.0 on 2026-01-15), not today's rate (55.0)."""
        db, imp, supplier = env
        usd = db.query(Currency).filter(Currency.currency_code == "USD").first()
        eur = db.query(Currency).filter(Currency.currency_code == "EUR").first()
        hist_date = date(2026, 1, 15)
        db.add_all([
            ExchangeRate(
                currency_id=usd.currency_id,
                effective_date=hist_date,
                commercial_rate=50.0,
                customs_rate=50.0,
                is_active=True,
            ),
            ExchangeRate(
                currency_id=eur.currency_id,
                effective_date=hist_date,
                commercial_rate=52.0,
                customs_rate=52.0,
                is_active=True,
            ),
        ])
        db.commit()
        clear_currency_cache()

        pay = _create_approved_payment(db, imp, supplier, amount=10000.0, charge_bearer="OUR")
        raw = (
            ":20:FT/FIX06/PROBE6\n"
            f":32A:{hist_date.strftime('%y%m%d')}USD10000,00\n"
            ":33B:USD10000,00\n"
            ":59:/1234567890\n"
            "FIX-06 Supplier Ltd\n"
            ":71A:OUR\n"
            ":71G:EUR12,00\n"
        )
        batch = fa_service.extract_swift_for_review_service(db, raw, "probe6.txt", "Text File")
        fa_service.confirm_swift_batch_review_service(
            db, batch.batch_id, SwiftBatchConfirmRequest(), acting_user="finance_approver"
        )
        rec = fa_service.reconcile_reviewed_batch_service(
            db,
            batch.batch_id,
            SwiftBatchReconcileRequest(payment_id=pay.payment_id, auto_execute=True),
            acting_user="finance_approver",
        )
        assert rec.our_bank_commission_currency == "EUR"
        assert rec.our_bank_commission_amount == 12.0
        assert rec.our_bank_commission_egp == pytest.approx(624.0, abs=0.01)

    def test_probe7_two_step_smart_reconcile_then_execute_uses_paid_rate(self, env):
        """MEDIUM #2b: smart_reconcile(auto_execute=False) must NOT freeze derived
        our_bank_commission_egp before execute_payment_service runs at the realised rate."""
        db, imp, supplier = env
        usd = db.query(Currency).filter(Currency.currency_code == "USD").first()
        pay = _create_approved_payment(db, imp, supplier, amount=10000.0, charge_bearer="OUR")

        staged = fa_service.smart_reconcile_swift_service(
            db,
            SmartSwiftReconcileRequest(
                payment_id=pay.payment_id,
                swift_reference_no="SWF-PROBE7-01",
                swift_receipt_date=date.today(),
                swift_transferred_amount=10025.0,
                swift_transferred_currency="USD",
                swift_charge_bearer="OUR",
                gross_transferred_amount=10000.0,
                supplier_deducted_fee_amount=0.0,
                net_received_amount=10000.0,
                our_bank_commission_amount=25.0,
                our_bank_commission_currency="USD",
                variance_reason_code="BANK_FEE",
                auto_execute=False,
            ),
            current_user_name="finance_approver",
        )
        assert staged.status == "Approved"

        # Rate changes before actual payment execution.
        rate_row = db.query(ExchangeRate).filter(ExchangeRate.currency_id == usd.currency_id).first()
        rate_row.commercial_rate = 52.0
        db.commit()
        clear_currency_cache()

        paid = fa_service.execute_payment_service(
            db, pay.payment_id, current_user_name="finance_approver"
        )
        assert paid.status == "Paid"
        assert paid.paid_exchange_rate == pytest.approx(52.0, abs=1e-6)
        assert paid.paid_amount_egp == pytest.approx(520000.0, abs=0.01)
        assert paid.our_bank_commission_egp == pytest.approx(1300.0, abs=0.01)

    def test_settlement_commission_ignores_non_positive_paid_exchange_rate(self, env):
        """LOW: actual_settlement_service must require paid_exchange_rate > 0 before using it."""
        db, imp, supplier = env
        row = PaymentRequestSession(
            payment_code="PAY-FIX06-LOWRATE",
            title="Zero paid_exchange_rate",
            import_file_id=imp.import_file_id,
            supplier_id=supplier.supplier_id,
            supplier_name=supplier.company_name,
            payment_type="ADVANCE_PAYMENT",
            requested_amount=10000.0,
            currency_code="USD",
            exchange_rate=50.0,
            requested_amount_egp=500000.0,
            due_date=date.today(),
            request_date=date.today(),
            status="Paid",
            swift_reference_no="SWF-LOWRATE-01",
            swift_receipt_date=date.today(),
            swift_transferred_amount=10000.0,
            swift_transferred_currency="USD",
            swift_charge_bearer="OUR",
            our_bank_commission_amount=25.0,
            our_bank_commission_currency="USD",
            our_bank_commission_egp=None,
            paid_amount_egp=500000.0,
            paid_exchange_rate=-5.0,
            is_active=True,
        )
        db.add(row)
        db.commit()

        agg = aggregate_shipment_invoices_service(db, imp.import_file_id)
        comm_rows = [inv for inv in agg.invoices if inv.invoice_id == f"SWF-COMM-{row.payment_id}"]
        assert len(comm_rows) == 1
        assert comm_rows[0].amount_egp == pytest.approx(1250.0, abs=0.01)

