"""M4-BATCH2A (Wave 1) verification tests:
- All 52 RELEASE_BLOCKER columns across 11 tables are exact Numeric(p, s) in SQLAlchemy models
- Non-financial quantity column (logistics_invoice_lines.quantity) remains Float
- ORM roundtrip preserves exact Decimal precision (no IEEE-754 float drift)
- Service math uses pure Decimal + explicit ROUND_HALF_UP (no Decimal/float TypeError)
- Alembic b1d3f5a7c9e1 roundtrip: b1d2e3f4a5c6 -> upgrade -> upgrade (idempotent) -> downgrade -> upgrade
  with PRAGMA foreign_keys=ON, row counts, exact per-currency totals, indexes, triggers,
  sqlite_sequence, integrity_check=ok, and foreign_key_check=[]
"""
from __future__ import annotations

import os
import sqlite3
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Float, Numeric, create_engine, event, inspect, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import database.models  # noqa: F401 - register all models
from database.database import Base
from modules.broker_custody.model import (
    BrokerCustodyAdvance,
    BrokerExpenseItem,
    BrokerSettlementReceipt,
    CustomsBrokerAdvance,
)
from modules.broker_custody.schemas import (
    BrokerCustodyAdvanceCreate,
    BrokerCustodyAdvanceUpdate,
    BrokerExpenseItemCreate,
    BrokerExpenseItemUpdate,
    BrokerSettlementReceiptCreate,
    BrokerSettlementReceiptUpdate,
    CustomsBrokerAdvanceCreate,
    CustomsBrokerAdvanceUpdate,
)
from modules.broker_custody.service import BrokerCustodyService
from modules.currencies.model import Currency, ExchangeRate
from modules.external_service_providers.model import ExternalServiceProvider
from modules.import_files.model import ImportFile
from modules.logistics_invoices.model import (
    ClearanceAdvancePayment,
    ClearanceAdvanceSettlement,
    InsurancePolicy,
    InvoiceKnockoff,
    LogisticsInvoiceLine,
    LogisticsPaymentVoucher,
    LogisticsServiceInvoice,
)
from modules.logistics_invoices.schemas import (
    ClearanceAdvancePaymentCreate,
    ClearanceAdvanceSettlementCreate,
    InsurancePolicyCreate,
    InvoiceKnockoffItem,
    LogisticsInvoiceCreate,
    LogisticsInvoiceLineCreate,
    LogisticsInvoiceUpdate,
    LogisticsPaymentVoucherCreate,
)
from modules.logistics_invoices.service import LogisticsInvoicesService

REPO_ROOT = Path(__file__).resolve().parents[2]
OLD_REV = "b1d2e3f4a5c6"
NEW_REV = "b1d3f5a7c9e1"

EXPECTED_TARGET_COLUMNS: dict[str, list[tuple[str, int, int]]] = {
    "logistics_service_invoices": [
        ("total_amount_fx", 20, 6),
        ("exchange_rate", 20, 8),
        ("total_amount_egp", 20, 6),
        ("vat_amount", 20, 6),
        ("wht_amount", 20, 6),
        ("net_payable_egp", 20, 6),
        ("paid_amount_egp", 20, 6),
        ("remaining_amount_egp", 20, 6),
    ],
    "logistics_invoice_lines": [
        ("unit_price_fx", 20, 6),
        ("amount_fx", 20, 6),
        ("exchange_rate", 20, 8),
        ("amount_egp", 20, 6),
        ("vat_rate", 20, 8),
        ("vat_amount", 20, 6),
        ("wht_rate", 20, 8),
        ("wht_amount", 20, 6),
        ("net_amount_egp", 20, 6),
    ],
    "insurance_policies": [
        ("insured_value_fx", 20, 6),
        ("premium_rate", 20, 8),
        ("premium_amount_fx", 20, 6),
        ("exchange_rate", 20, 8),
        ("premium_amount_egp", 20, 6),
        ("stamp_duty_egp", 20, 6),
        ("supervisory_fee_egp", 20, 6),
        ("net_premium_egp", 20, 6),
        ("claim_amount_egp", 20, 6),
    ],
    "clearance_advance_payments": [
        ("amount", 20, 6),
        ("exchange_rate", 20, 8),
        ("amount_egp", 20, 6),
        ("settled_amount_egp", 20, 6),
        ("remaining_amount_egp", 20, 6),
    ],
    "clearance_advance_settlements": [
        ("settled_amount_egp", 20, 6),
    ],
    "logistics_payment_vouchers": [
        ("amount", 20, 6),
        ("exchange_rate", 20, 8),
        ("amount_egp", 20, 6),
        ("allocated_amount_egp", 20, 6),
        ("unallocated_amount_egp", 20, 6),
    ],
    "invoice_knockoffs": [
        ("knocked_amount_egp", 20, 6),
    ],
    "customs_broker_advances": [
        ("advance_amount", 20, 6),
        ("settled_amount", 20, 6),
        ("remaining_balance", 20, 6),
    ],
    "broker_settlement_receipts": [
        ("amount", 20, 6),
        ("tax_withholding_rate", 20, 8),
        ("tax_withheld_amount", 20, 6),
        ("net_amount", 20, 6),
    ],
    "broker_custody_advances": [
        ("advance_amount", 20, 6),
        ("settled_amount", 20, 6),
        ("remaining_balance", 20, 6),
    ],
    "broker_expense_items": [
        ("amount", 20, 6),
        ("tax_withholding_rate", 20, 8),
        ("tax_withheld_amount", 20, 6),
        ("net_settled_amount", 20, 6),
    ],
}


def _make_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    return engine, Session()


def _seed_refs(session):
    curr = Currency(
        currency_code="USD",
        currency_name="US Dollar",
        currency_symbol="$",
        is_base_currency=False,
    )
    session.add(curr)
    session.flush()
    session.add(
        ExchangeRate(
            currency_id=curr.currency_id,
            commercial_rate=Decimal("48.50123456"),
            customs_rate=Decimal("48.50123456"),
            effective_date=date.today(),
        )
    )
    imp = ImportFile(
        import_file_id=1,
        import_file_code="IMP-2026-M4B2A",
        company_name="Sorour Logistics",
        supplier_name="Supplier Co",
        estimated_cost=10000.0,
        estimated_cost_currency="USD",
        is_active=True,
    )
    broker = ExternalServiceProvider(
        provider_id=1,
        partner_code="BRK-M4-01",
        partner_name="Broker Co",
        partner_type="Customs Broker",
        is_active=True,
    )
    ins_co = ExternalServiceProvider(
        provider_id=2,
        partner_code="INS-M4-01",
        partner_name="Insurance Co",
        partner_type="Insurance Company",
        is_active=True,
    )
    session.add_all([imp, broker, ins_co])
    session.commit()


def _alembic_cfg(db_path: Path) -> Config:
    cfg = Config(str(REPO_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(REPO_ROOT / "alembic"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_path.as_posix()}")
    return cfg


def _sqlite_connect_fk_on(db_path: Path):
    engine = create_engine(f"sqlite:///{db_path.as_posix()}")

    @event.listens_for(engine, "connect")
    def _set_fk(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    return engine


def test_all_52_model_columns_are_exact_numeric_and_quantity_stays_float():
    total = 0
    for table_name, cols in EXPECTED_TARGET_COLUMNS.items():
        table = Base.metadata.tables[table_name]
        for col_name, prec, scale in cols:
            col = table.c[col_name]
            assert isinstance(col.type, Numeric), f"{table_name}.{col_name} is {col.type!r}, expected Numeric"
            assert col.type.precision == prec, f"{table_name}.{col_name} precision {col.type.precision} != {prec}"
            assert col.type.scale == scale, f"{table_name}.{col_name} scale {col.type.scale} != {scale}"
            total += 1
    assert total == 52

    qty_col = Base.metadata.tables["logistics_invoice_lines"].c["quantity"]
    assert isinstance(qty_col.type, Float)


def test_orm_roundtrip_preserves_exact_decimal_precision():
    engine, session = _make_session()
    try:
        _seed_refs(session)
        now = datetime.now(timezone.utc)

        inv = LogisticsServiceInvoice(
            invoice_code="LSI-M4-0001",
            shipment_id=1,
            partner_id=1,
            partner_type="clearance",
            partner_name="Broker Co",
            invoice_number="INV-PREC-1",
            invoice_date=now,
            currency="USD",
            total_amount_fx=Decimal("123456.123456"),
            exchange_rate=Decimal("48.50123456"),
            total_amount_egp=Decimal("5987774.261234"),
            vat_amount=Decimal("0.015000"),
            wht_amount=Decimal("59877.742612"),
            net_payable_egp=Decimal("5927896.533622"),
            paid_amount_egp=Decimal("1000000.111111"),
            remaining_amount_egp=Decimal("4927896.422511"),
        )
        inv.lines.append(
            LogisticsInvoiceLine(
                line_description="Line precision",
                quantity=2.5,
                unit_price_fx=Decimal("12.345678"),
                currency="USD",
                amount_fx=Decimal("30.864195"),
                exchange_rate=Decimal("48.50123456"),
                amount_egp=Decimal("1496.951565"),
                vat_rate=Decimal("14.12345678"),
                vat_amount=Decimal("211.421401"),
                wht_rate=Decimal("1.00500001"),
                wht_amount=Decimal("15.044363"),
                net_amount_egp=Decimal("1693.328603"),
            )
        )
        pol = InsurancePolicy(
            policy_code="POL-M4-0001",
            shipment_id=1,
            insurance_company_id=2,
            insurance_company_name="Insurance Co",
            policy_number="POL-PREC-1",
            policy_date=now,
            insured_value_fx=Decimal("55000.123456"),
            insured_value_currency="USD",
            premium_rate=Decimal("0.35123456"),
            premium_amount_fx=Decimal("193.179441"),
            exchange_rate=Decimal("48.50123456"),
            premium_amount_egp=Decimal("9369.441341"),
            stamp_duty_egp=Decimal("9.369441"),
            supervisory_fee_egp=Decimal("1124.332961"),
            net_premium_egp=Decimal("10503.143743"),
            claim_amount_egp=Decimal("250.654321"),
        )
        cadv = CustomsBrokerAdvance(
            advance_code="CADV-M4-0001",
            import_file_id=1,
            broker_id=1,
            broker_name="Broker Co",
            advance_amount=Decimal("50000.123456"),
            disbursement_date=date.today(),
            settled_amount=Decimal("100.005000"),
            remaining_balance=Decimal("49900.118456"),
        )
        cadv.receipts.append(
            BrokerSettlementReceipt(
                receipt_type="BROKER_SERVICE_FEE",
                receipt_number="RCPT-1",
                receipt_date=date.today(),
                issuing_entity="Broker Co",
                amount=Decimal("1000.500000"),
                tax_withholding_rate=Decimal("0.01234567"),
                tax_withheld_amount=Decimal("12.351843"),
                net_amount=Decimal("988.148157"),
            )
        )
        session.add_all([inv, pol, cadv])
        session.commit()
        session.expire_all()

        got_inv = session.query(LogisticsServiceInvoice).one()
        assert isinstance(got_inv.total_amount_fx, Decimal)
        assert got_inv.total_amount_fx == Decimal("123456.123456")
        assert got_inv.exchange_rate == Decimal("48.50123456")
        assert got_inv.lines[0].vat_rate == Decimal("14.12345678")
        assert got_inv.lines[0].unit_price_fx == Decimal("12.345678")

        got_pol = session.query(InsurancePolicy).one()
        assert isinstance(got_pol.premium_rate, Decimal)
        assert got_pol.premium_rate == Decimal("0.35123456")
        assert got_pol.net_premium_egp == Decimal("10503.143743")

        got_cadv = session.query(CustomsBrokerAdvance).one()
        assert isinstance(got_cadv.advance_amount, Decimal)
        assert got_cadv.advance_amount == Decimal("50000.123456")
        assert got_cadv.receipts[0].tax_withholding_rate == Decimal("0.01234567")
    finally:
        session.close()
        engine.dispose()


def test_services_use_decimal_round_half_up_and_no_mixed_type_errors():
    engine, session = _make_session()
    try:
        _seed_refs(session)

        # --- Broker Custody (Wave 1 + Legacy) ---
        bc_svc = BrokerCustodyService(session)
        cadv = bc_svc.create_customs_advance(
            CustomsBrokerAdvanceCreate(
                import_file_id=1,
                broker_id=1,
                advance_amount=1000.0,
                disbursement_date=date.today(),
            )
        )
        # 100.50 * 0.01 = 1.005 -> ROUND_HALF_UP => 1.01 (NOT banker's 1.00)
        rcpt = bc_svc.add_settlement_receipt(
            cadv.id,
            BrokerSettlementReceiptCreate(
                receipt_type="BROKER_SERVICE_FEE",
                receipt_number="R-HALF-UP",
                receipt_date=date.today(),
                issuing_entity="Broker Co",
                amount=100.50,
                tax_withholding_rate=0.01,
            ),
        )
        assert rcpt.tax_withheld_amount == Decimal("1.01")
        assert rcpt.net_amount == Decimal("99.49")

        # Update with float input must NOT raise TypeError against Decimal column
        rcpt_upd = bc_svc.update_settlement_receipt(
            rcpt.id,
            BrokerSettlementReceiptUpdate(amount=200.50, tax_withholding_rate=0.01, version=rcpt.version),
        )
        assert rcpt_upd.tax_withheld_amount == Decimal("2.01")
        assert rcpt_upd.net_amount == Decimal("198.49")

        session.refresh(cadv)
        cadv_upd = bc_svc.update_customs_advance(
            cadv.id, CustomsBrokerAdvanceUpdate(advance_amount=1200.0, version=cadv.version)
        )
        assert cadv_upd.remaining_balance == Decimal("1001.51")

        var = bc_svc.reconcile_customs_settlement(cadv.id)
        assert var.total_tax_withheld == 2.01
        assert var.variance_amount == 1001.51

        # Legacy BrokerCustodyAdvance / BrokerExpenseItem
        ladv = bc_svc.create_advance(
            BrokerCustodyAdvanceCreate(
                import_file_id=1,
                broker_id=1,
                advance_amount=500.0,
                disbursement_date=date.today(),
            )
        )
        exp = bc_svc.add_expense_item(
            ladv.advance_id,
            BrokerExpenseItemCreate(
                expense_category="HANDLING_AND_PORTERAGE",
                amount=100.50,
                tax_withholding_rate=0.01,
                approval_status="APPROVED",
            ),
        )
        assert exp.tax_withheld_amount == Decimal("1.01")
        assert exp.net_settled_amount == Decimal("99.49")
        exp_upd = bc_svc.update_expense_item(
            exp.item_id, BrokerExpenseItemUpdate(amount=200.50)
        )
        assert exp_upd.tax_withheld_amount == Decimal("2.01")
        session.refresh(ladv)
        ladv_upd = bc_svc.update_advance(
            ladv.advance_id, BrokerCustodyAdvanceUpdate(advance_amount=600.0, version=ladv.version)
        )
        assert ladv_upd.remaining_balance == Decimal("401.51")
        recon = bc_svc.reconcile_settlement(ladv.advance_id)
        assert recon.balance_remaining == 401.51

        # --- Logistics Service Invoices ---
        lsi_svc = LogisticsInvoicesService(session)
        inv = lsi_svc.create_invoice(
            LogisticsInvoiceCreate(
                shipment_id=1,
                partner_id=1,
                partner_type="clearance",
                partner_name="Broker Co",
                invoice_number="INV-LSI-1",
                currency="EGP",
                total_amount_fx=1000.0,
                exchange_rate=1.0,
                total_amount_egp=1000.0,
                vat_amount=140.0,
                wht_amount=10.0,
                net_payable_egp=1130.0,
                lines=[
                    LogisticsInvoiceLineCreate(
                        line_description="Clearance Fee",
                        quantity=1.0,
                        unit_price_fx=1000.0,
                        currency="EGP",
                        amount_fx=1000.0,
                        exchange_rate=1.0,
                        amount_egp=1000.0,
                        vat_rate=14.0,
                        vat_amount=140.0,
                        wht_rate=1.0,
                        wht_amount=10.0,
                        net_amount_egp=1130.0,
                    )
                ],
            )
        )
        # Update with float net_payable_egp must NOT raise TypeError against Decimal paid_amount_egp
        inv = lsi_svc.update_invoice(
            inv.invoice_id, LogisticsInvoiceUpdate(
                version=inv.version, net_payable_egp=1200.0, vat_amount=210.0,
                lines=[LogisticsInvoiceLineCreate(
                    line_description="Clearance Fee", amount_egp=1000.0, vat_amount=210.0,
                    vat_rate=21.0, wht_rate=1.0,
                )],
            )
        )
        assert inv.remaining_amount_egp == Decimal("1200.00")

        # Advance & settlement
        adv = lsi_svc.create_advance(
            ClearanceAdvancePaymentCreate(
                shipment_id=1,
                clearance_partner_id=1,
                clearance_partner_name="Broker Co",
                amount=300.0,
                currency="EGP",
                exchange_rate=1.0,
                amount_egp=300.0,
            )
        )
        lsi_svc.settle_advance(
            adv.advance_id,
            ClearanceAdvanceSettlementCreate(invoice_id=inv.invoice_id, settled_amount_egp=300.0, version=adv.version),
        )
        session.refresh(inv)
        assert inv.paid_amount_egp == Decimal("300.00")
        assert inv.remaining_amount_egp == Decimal("900.00")

        # Voucher & knockoff (validator + service float vs Decimal)
        voucher = lsi_svc.create_payment_voucher(
            LogisticsPaymentVoucherCreate(
                shipment_id=1,
                partner_id=1,
                partner_name="Broker Co",
                amount=400.0,
                currency="EGP",
                exchange_rate=1.0,
                amount_egp=400.0,
                knockoffs=[InvoiceKnockoffItem(invoice_id=inv.invoice_id, knocked_amount_egp=400.0)],
            )
        )
        session.refresh(inv)
        assert voucher.unallocated_amount_egp == Decimal("0.00")
        assert inv.paid_amount_egp == Decimal("700.00")
        assert inv.remaining_amount_egp == Decimal("500.00")

        # Balance card, ledger, WHT report, 3-way match, insurance preview
        card = lsi_svc.get_partner_balance_card(1)
        assert card.total_invoiced_egp == 1200.0
        assert card.total_paid_egp == 700.0
        assert card.balance_due_egp == 500.0

        ledger = lsi_svc.get_partner_ledger(1)
        assert ledger.total_invoiced_egp == 1200.0
        assert ledger.total_paid_egp == 400.0
        assert ledger.closing_balance_egp == 800.0

        wht = lsi_svc.get_wht_form41_report(datetime.now(timezone.utc).year)
        assert wht.total_wht_amount_egp == 10.0

        match = lsi_svc.validate_three_way_match(inv.invoice_id)
        assert match.total_invoiced_egp == 1200.0

        preview = lsi_svc.calculate_insurance_preview(1, premium_rate=0.35)
        assert preview.insured_value_fx == 11000.0
    finally:
        session.close()
        engine.dispose()


def _seed_11_tables_via_sqlite(db_path: Path) -> None:
    """Use SQLAlchemy metadata rows directly (bypassing brittle raw column lists on unrelated tables)."""
    engine = create_engine(f"sqlite:///{db_path.as_posix()}")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    s = Session()
    imp = ImportFile(
        import_file_id=1,
        import_file_code="IMP-MIG-1",
        company_name="Sorour",
        supplier_name="Supp",
        is_active=True,
    )
    p1 = ExternalServiceProvider(provider_id=1, partner_code="P1", partner_name="Partner 1", partner_type="Customs Broker")
    p2 = ExternalServiceProvider(provider_id=2, partner_code="P2", partner_name="Partner 2", partner_type="Insurance Company")
    s.add_all([imp, p1, p2])
    s.flush()

    now = datetime(2026, 12, 30, 10, 0, 0)
    pol = InsurancePolicy(
        policy_id=1, policy_code="POL-1", shipment_id=1, insurance_company_id=2,
        insurance_company_name="Partner 2", policy_number="PN-1", policy_date=now,
        insured_value_fx=Decimal("10000.25"), insured_value_currency="USD",
        premium_rate=Decimal("0.35123456"), premium_amount_fx=Decimal("35.12"),
        exchange_rate=Decimal("48.50123456"), premium_amount_egp=Decimal("1703.36"),
        stamp_duty_egp=Decimal("1.70"), supervisory_fee_egp=Decimal("204.40"),
        net_premium_egp=Decimal("1909.46"), claim_amount_egp=Decimal("0"),
    )
    s.add(pol)
    s.flush()

    inv_usd = LogisticsServiceInvoice(
        invoice_id=1, invoice_code="LSI-1", shipment_id=1, partner_id=1, partner_type="freight",
        partner_name="Partner 1", invoice_number="INV-USD", invoice_date=now, currency="USD",
        total_amount_fx=Decimal("1000.50"), exchange_rate=Decimal("48.50"),
        total_amount_egp=Decimal("48524.25"), vat_amount=Decimal("0"), wht_amount=Decimal("485.24"),
        net_payable_egp=Decimal("48039.01"), paid_amount_egp=Decimal("10000.00"),
        remaining_amount_egp=Decimal("38039.01"),
    )
    inv_egp = LogisticsServiceInvoice(
        invoice_id=2, invoice_code="LSI-2", shipment_id=1, partner_id=1, partner_type="clearance",
        partner_name="Partner 1", invoice_number="INV-EGP", invoice_date=now, currency="EGP",
        total_amount_fx=Decimal("2500.75"), exchange_rate=Decimal("1.00"),
        total_amount_egp=Decimal("2500.75"), vat_amount=Decimal("350.11"), wht_amount=Decimal("25.01"),
        net_payable_egp=Decimal("2825.85"), paid_amount_egp=Decimal("500.00"),
        remaining_amount_egp=Decimal("2325.85"), insurance_policy_id=1,
    )
    s.add_all([inv_usd, inv_egp])
    s.flush()

    s.add(LogisticsInvoiceLine(
        line_id=1, invoice_id=1, line_description="Ocean", quantity=2.0,
        unit_price_fx=Decimal("500.25"), currency="USD", amount_fx=Decimal("1000.50"),
        exchange_rate=Decimal("48.50"), amount_egp=Decimal("48524.25"),
        vat_rate=Decimal("0"), vat_amount=Decimal("0"), wht_rate=Decimal("1.0"),
        wht_amount=Decimal("485.24"), net_amount_egp=Decimal("48039.01"),
    ))
    adv = ClearanceAdvancePayment(
        advance_id=1, advance_code="ADV-1", shipment_id=1, clearance_partner_id=1,
        clearance_partner_name="Partner 1", amount=Decimal("1000.00"), currency="EGP",
        exchange_rate=Decimal("1.0"), amount_egp=Decimal("1000.00"),
        payment_date=now, settled_amount_egp=Decimal("500.00"), remaining_amount_egp=Decimal("500.00"),
    )
    s.add(adv)
    s.flush()
    s.add(ClearanceAdvanceSettlement(settlement_id=1, advance_id=1, invoice_id=2, settled_amount_egp=Decimal("500.00"), settlement_date=now))

    v = LogisticsPaymentVoucher(
        voucher_id=1, voucher_code="LPV-1", shipment_id=1, partner_id=1,
        partner_name="Partner 1", payment_date=now, amount=Decimal("206.18"),
        currency="USD", exchange_rate=Decimal("48.50"), amount_egp=Decimal("10000.00"),
        allocated_amount_egp=Decimal("10000.00"), unallocated_amount_egp=Decimal("0"),
    )
    s.add(v)
    s.flush()
    s.add(InvoiceKnockoff(knockoff_id=1, voucher_id=1, invoice_id=1, knocked_amount_egp=Decimal("10000.00"), knock_date=now))

    ca = CustomsBrokerAdvance(
        id=1, advance_code="CADV-1", import_file_id=1, broker_id=1, broker_name="Partner 1",
        advance_amount=Decimal("5000.00"), disbursement_date=date(2026, 12, 30),
        settled_amount=Decimal("990.00"), remaining_balance=Decimal("4010.00"),
    )
    s.add(ca)
    s.flush()
    s.add(BrokerSettlementReceipt(
        id=1, advance_id=1, receipt_type="BROKER_SERVICE_FEE", receipt_number="R-1",
        receipt_date=date(2026, 12, 30), issuing_entity="Partner 1",
        amount=Decimal("1000.00"), tax_withholding_rate=Decimal("0.01"),
        tax_withheld_amount=Decimal("10.00"), net_amount=Decimal("990.00"),
    ))

    ba = BrokerCustodyAdvance(
        advance_id=1, advance_code="BADV-1", import_file_id=1, import_file_code="IMP-MIG-1",
        broker_id=1, broker_name="Partner 1", advance_amount=Decimal("4000.00"),
        disbursement_date=date(2026, 12, 30), settled_amount=Decimal("495.00"),
        remaining_balance=Decimal("3505.00"),
    )
    s.add(ba)
    s.flush()
    s.add(BrokerExpenseItem(
        item_id=1, advance_id=1, expense_category="HANDLING_AND_PORTERAGE",
        amount=Decimal("500.00"), tax_withholding_rate=Decimal("0.01"),
        tax_withheld_amount=Decimal("5.00"), net_settled_amount=Decimal("495.00"),
    ))
    s.commit()
    s.close()
    engine.dispose()

    # Convert the 11 tables back to FLOAT (with AUTOINCREMENT + trigger) and stamp OLD_REV
    import re
    con = sqlite3.connect(db_path)
    con.execute("PRAGMA foreign_keys=OFF")
    for table_name in EXPECTED_TARGET_COLUMNS:
        orig_sql = con.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (table_name,)
        ).fetchone()[0]
        rows = con.execute(f'SELECT * FROM "{table_name}"').fetchall()
        col_names = [r[1] for r in con.execute(f'PRAGMA table_info("{table_name}")').fetchall()]
        objs = con.execute(
            "SELECT sql FROM sqlite_master WHERE tbl_name=? AND type='index' AND sql IS NOT NULL",
            (table_name,),
        ).fetchall()
        float_sql = orig_sql.replace("NUMERIC(20, 6)", "FLOAT").replace("NUMERIC(20, 8)", "FLOAT")
        if table_name == "logistics_service_invoices":
            float_sql, pk_col_replaced = re.subn(
                r"\binvoice_id\s+INTEGER\s+NOT\s+NULL\s*,",
                "invoice_id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,",
                float_sql,
                count=1,
            )
            assert pk_col_replaced == 1, float_sql
            float_sql, pk_constraint_removed = re.subn(
                r"\s*CONSTRAINT\s+pk_logistics_service_invoices\s+PRIMARY\s+KEY\s*\(\s*invoice_id\s*\)\s*,",
                "",
                float_sql,
                count=1,
            )
            assert pk_constraint_removed == 1, float_sql
        con.execute(f'DROP TABLE "{table_name}"')
        con.execute(float_sql)
        if rows:
            placeholders = ",".join("?" for _ in col_names)
            quoted = ",".join(f'"{c}"' for c in col_names)
            con.executemany(f'INSERT INTO "{table_name}" ({quoted}) VALUES ({placeholders})', rows)
        for (idx_sql,) in objs:
            con.execute(idx_sql)

    # Seed sqlite_sequence with seq > max rowid (max invoice_id is 2) to prove preservation.
    cur = con.execute(
        "UPDATE sqlite_sequence SET seq = 42 WHERE name = 'logistics_service_invoices'"
    )
    assert cur.rowcount == 1

    con.execute(
        "CREATE TRIGGER trg_lsi_test_preserve AFTER INSERT ON logistics_service_invoices "
        "BEGIN SELECT 1; END"
    )
    con.execute("CREATE TABLE IF NOT EXISTS alembic_version (version_num VARCHAR(32) NOT NULL)")
    con.execute("DELETE FROM alembic_version")
    con.execute("INSERT INTO alembic_version (version_num) VALUES (?)", (OLD_REV,))
    con.commit()
    con.close()


def _snapshot_metrics(db_path: Path):
    con = sqlite3.connect(db_path)
    try:
        counts = {
            t: con.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
            for t in EXPECTED_TARGET_COLUMNS
        }
        lsi_totals = {
            row[0]: (row[1], row[2], row[3])
            for row in con.execute(
                "SELECT currency, SUM(total_amount_fx), SUM(total_amount_egp), SUM(net_payable_egp) "
                "FROM logistics_service_invoices GROUP BY currency"
            ).fetchall()
        }
        triggers = {
            r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='trigger'").fetchall()
        }
        indexes = {
            t: sorted(
                r[0]
                for r in con.execute(
                    "SELECT name FROM sqlite_master WHERE tbl_name=? AND type='index' AND sql IS NOT NULL",
                    (t,),
                ).fetchall()
            )
            for t in EXPECTED_TARGET_COLUMNS
        }
        has_seq = con.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='sqlite_sequence'"
        ).fetchone()
        sequences = (
            dict(con.execute("SELECT name, seq FROM sqlite_sequence ORDER BY name").fetchall())
            if has_seq
            else {}
        )
        return counts, lsi_totals, triggers, indexes, sequences
    finally:
        con.close()


def test_alembic_roundtrip_upgrade_idempotent_downgrade_upgrade(tmp_path):
    db_path = tmp_path / "m4_batch2a_roundtrip.db"
    _seed_11_tables_via_sqlite(db_path)
    counts_0, totals_0, triggers_0, indexes_0, seq_0 = _snapshot_metrics(db_path)
    assert all(c >= 1 for c in counts_0.values())
    assert "trg_lsi_test_preserve" in triggers_0
    assert seq_0.get("logistics_service_invoices") == 42

    cfg = _alembic_cfg(db_path)
    prev_env = os.environ.get("DATABASE_PATH")
    os.environ["DATABASE_PATH"] = str(db_path)
    try:
        # 1. Upgrade with PRAGMA foreign_keys=ON enforced on the migration connection
        eng = _sqlite_connect_fk_on(db_path)
        with eng.connect() as conn:
            cfg.attributes["connection"] = conn
            command.upgrade(cfg, NEW_REV)
        eng.dispose()

        # Verify types, counts, totals, triggers, indexes, sqlite_sequence, integrity, fk_check
        eng = create_engine(f"sqlite:///{db_path.as_posix()}")
        insp = inspect(eng)
        for table_name, cols in EXPECTED_TARGET_COLUMNS.items():
            cmap = {c["name"]: c["type"] for c in insp.get_columns(table_name)}
            for col_name, prec, scale in cols:
                t = cmap[col_name]
                assert isinstance(t, Numeric) and t.precision == prec and t.scale == scale, (
                    f"{table_name}.{col_name} expected NUMERIC({prec}, {scale}), got {t!r}"
                )
        with eng.connect() as conn:
            assert conn.execute(text("PRAGMA integrity_check")).scalar() == "ok"
            assert conn.execute(text("PRAGMA foreign_key_check")).fetchall() == []
            assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == NEW_REV
        eng.dispose()

        counts_1, totals_1, triggers_1, indexes_1, seq_1 = _snapshot_metrics(db_path)
        assert counts_1 == counts_0
        assert totals_1 == totals_0
        assert triggers_1 == triggers_0
        assert indexes_1 == indexes_0
        assert seq_1 == seq_0
        assert seq_1["logistics_service_invoices"] == 42

        # 2. Idempotent re-run of upgrade() logic (direct call on already-migrated schema)
        import importlib.util
        mig_files = list((REPO_ROOT / "alembic" / "versions").glob(f"{NEW_REV}_*.py"))
        assert len(mig_files) == 1
        spec = importlib.util.spec_from_file_location("m4_b2a_mig", mig_files[0])
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        eng = _sqlite_connect_fk_on(db_path)
        with eng.connect() as conn:
            from alembic.runtime.migration import MigrationContext
            from alembic.operations import Operations
            ctx = MigrationContext.configure(conn)
            with Operations.context(ctx):
                mod.upgrade()
            conn.commit()
            assert conn.execute(text("PRAGMA integrity_check")).scalar() == "ok"
            assert conn.execute(text("PRAGMA foreign_key_check")).fetchall() == []
        eng.dispose()

        # 3. Downgrade back to OLD_REV (FLOAT)
        eng = _sqlite_connect_fk_on(db_path)
        with eng.connect() as conn:
            cfg.attributes["connection"] = conn
            command.downgrade(cfg, OLD_REV)
        eng.dispose()

        eng = create_engine(f"sqlite:///{db_path.as_posix()}")
        insp = inspect(eng)
        for table_name, cols in EXPECTED_TARGET_COLUMNS.items():
            cmap = {c["name"]: c["type"] for c in insp.get_columns(table_name)}
            for col_name, _p, _s in cols:
                assert isinstance(cmap[col_name], Float), f"Expected Float after downgrade on {table_name}.{col_name}"
        with eng.connect() as conn:
            assert conn.execute(text("PRAGMA integrity_check")).scalar() == "ok"
            assert conn.execute(text("PRAGMA foreign_key_check")).fetchall() == []
            assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == OLD_REV
        eng.dispose()

        # 4. Re-upgrade to NEW_REV
        eng = _sqlite_connect_fk_on(db_path)
        with eng.connect() as conn:
            cfg.attributes["connection"] = conn
            command.upgrade(cfg, NEW_REV)
        eng.dispose()

        counts_2, totals_2, triggers_2, indexes_2, seq_2 = _snapshot_metrics(db_path)
        assert counts_2 == counts_0
        assert totals_2 == totals_0
        assert triggers_2 == triggers_0
        assert indexes_2 == indexes_0
        assert seq_2 == seq_0
        assert seq_2["logistics_service_invoices"] == 42
    finally:
        if prev_env is None:
            os.environ.pop("DATABASE_PATH", None)
        else:
            os.environ["DATABASE_PATH"] = prev_env
