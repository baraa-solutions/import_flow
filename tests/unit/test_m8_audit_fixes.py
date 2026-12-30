"""Regression tests for M8 Financial Audit findings (2 HIGH + 1 MEDIUM).

Finding #1 (HIGH): get_shipment_fx_reconciliation uses realised paid principal
    (not request-time estimates, including OUR bundled fees) and never compares
    non-USD commercial rates against a scalar USD customs_exchange_rate.
Finding #2 (HIGH): ExpenseInvoiceSchema rejects NaN/Infinity on core numeric
    fields (including raw HTTP JSON), rejects spoofed notes='Auto-fetched...',
    and rejects conflicting FX vat/wht fields when exchange_rate is None.
Finding #3 (MEDIUM): Cross-file received SupplierRefund settles from file
    overpayments before unrelated other-file invoices so balance_fx ==
    open_payable_fx == aging.total_open_fx.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import database.models  # noqa: F401
import main
import modules.auth.permissions as auth_permissions
from database.database import Base, get_db
from modules.auth.permissions import invalidate_permission_cache
from modules.auth.security import create_access_token, hash_password
from modules.auth.seed_rbac import seed_rbac
from modules.currencies import service as currency_service
from modules.currencies.model import Currency, ExchangeRate
from modules.customs_clearance.model import CustomsClearanceRecord
from modules.financial_approval.model import PaymentRequestSession
from modules.financial_settlement.actual_settlement_service import get_shipment_fx_reconciliation
from modules.financial_settlement.model import LandedCostSettlementRecord
from modules.financial_settlement.schemas import ExpenseInvoiceSchema
from modules.import_files.model import ImportFile
from modules.supplier_refunds.model import SupplierRefund
from modules.suppliers import ledger_service as ls
from modules.suppliers.model import Supplier
from modules.users.model import Role, User


@pytest.fixture()
def db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(autocommit=False, autoflush=False, bind=engine)()
    seed_rbac(session)
    currency_service.clear_currency_cache()
    invalidate_permission_cache()
    try:
        yield session
    finally:
        session.close()
        currency_service.clear_currency_cache()
        invalidate_permission_cache()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def client(db, monkeypatch):
    monkeypatch.setattr(auth_permissions, "ALLOW_DEV_AUTH_BYPASS", False)

    def _override_get_db():
        try:
            yield db
        finally:
            pass

    main.app.dependency_overrides[get_db] = _override_get_db
    with TestClient(main.app) as c:
        yield c
    main.app.dependency_overrides.clear()


def _create_user(db, username: str, role_code: str = "ADMIN") -> User:
    role_obj = db.query(Role).filter(Role.role_code == role_code).one()
    user = User(
        username=username,
        email=f"{username}@sorour.test",
        full_name=username,
        hashed_password=hash_password("Pass123!"),
        role=role_obj.role_code,
        role_id=role_obj.role_id,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _auth_header(user: User) -> dict[str, str]:
    token = create_access_token({"sub": str(user.user_id), "role": user.role, "tv": user.token_version or 0})
    return {"Authorization": f"Bearer {token}"}


def _seed_import_file(db, code: str, supplier: Supplier | None = None, inv_amount: float | None = None,
                      ccy: str = "USD", rate: float = 50.0, inv_date: date = date(2026, 2, 1)) -> ImportFile:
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
        company_name="Delta Importer",
        supplier_id=supplier.supplier_id if supplier else None,
        supplier_name=supplier.company_name if supplier else "Global Exporter",
        incoterm_code="FOB",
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


def _seed_currencies(db, usd_customs: float = 48.0, eur_customs: float | None = None) -> None:
    usd = Currency(currency_code="USD", currency_name="US Dollar", currency_symbol="$", is_active=True)
    eur = Currency(currency_code="EUR", currency_name="Euro", currency_symbol="EUR", is_active=True)
    egp = Currency(
        currency_code="EGP",
        currency_name="Egyptian Pound",
        currency_symbol="EGP",
        is_base_currency=True,
        is_active=True,
    )
    db.add_all([usd, eur, egp])
    db.flush()
    db.add(ExchangeRate(
        currency_id=usd.currency_id,
        effective_date=date(2026, 1, 1),
        commercial_rate=Decimal("50.0"),
        customs_rate=Decimal(str(usd_customs)),
        is_active=True,
    ))
    if eur_customs is not None:
        db.add(ExchangeRate(
            currency_id=eur.currency_id,
            effective_date=date(2026, 1, 1),
            commercial_rate=Decimal("55.0"),
            customs_rate=Decimal(str(eur_customs)),
            is_active=True,
        ))
    db.commit()


def _base_item() -> dict:
    return {
        "item_code": "ITM-001",
        "item_name": "Industrial Valve",
        "qty": 10.0,
        "gross_weight_kg": 100.0,
        "cbm": 1.0,
        "fob_unit_egp": 1000.0,
        "fob_total_egp": 10000.0,
    }


def _base_expense(invoice_no: str = "INV-M8-1", amount: float = 1000.0, **extra) -> dict:
    row = {
        "invoice_no": invoice_no,
        "category": "Freight",
        "provider_name": "Carrier Co",
        "currency": "EGP",
        "amount_fx": amount,
        "exchange_rate": 1.0,
        "amount_egp": amount,
        "allocation_rule": "Value-Based",
    }
    row.update(extra)
    return row


def _seed_draft_settlement(db, imp: ImportFile, username: str = "admin") -> LandedCostSettlementRecord:
    rec = LandedCostSettlementRecord(
        settlement_code=f"LCS-{imp.import_file_code}",
        import_file_id=imp.import_file_id,
        incoterm_code="FOB",
        expense_invoices=[_base_expense("INV-INIT", amount=1000.0)],
        item_landed_costs=[_base_item()],
        total_fob_egp=10000.0,
        total_expenses_egp=1000.0,
        total_landed_cost_egp=11000.0,
        status="Draft",
        is_active=True,
        accountant_name=username,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return rec


# ── Finding #1 (HIGH): get_shipment_fx_reconciliation ─────────────────────────


def test_m8_h1_fx_reconciliation_uses_realised_paid_principal_and_rate(db):
    imp = _seed_import_file(db, "IMP-M8-H1-USD")
    db.add(CustomsClearanceRecord(
        clearance_code="CC-M8-H1-USD",
        import_file_id=imp.import_file_id,
        customs_exchange_rate=50.0,
        is_active=True,
    ))
    db.add(PaymentRequestSession(
        payment_code="PAY-M8-H1-USD",
        import_file_id=imp.import_file_id,
        title="USD wire settled at 52 vs requested 50",
        supplier_name="Global Exporter",
        status="Paid",
        currency_code="USD",
        requested_amount=1000.0,
        requested_amount_egp=50000.0,
        exchange_rate=50.0,
        swift_transferred_amount=1000.0,
        swift_transferred_currency="USD",
        paid_amount_egp=52000.0,
        paid_exchange_rate=52.0,
        due_date=date(2026, 2, 1),
        is_active=True,
    ))
    db.commit()

    recon = get_shipment_fx_reconciliation(db, imp.import_file_id)
    assert recon["commercial_bank_exchange_rate"] == pytest.approx(52.0)
    assert recon["fx_variance_rate"] == pytest.approx(2.0)
    assert recon["fx_variance_total_egp"] == pytest.approx(2000.0)
    assert recon["has_variance"] is True
    assert recon["by_currency"]["USD"]["total_foreign_currency_paid"] == pytest.approx(1000.0)
    assert recon["by_currency"]["USD"]["total_egp_paid"] == pytest.approx(52000.0)


def test_m8_h1_fx_reconciliation_excludes_bundled_our_bank_commission(db):
    imp = _seed_import_file(db, "IMP-M8-H1-OUR")
    db.add(CustomsClearanceRecord(
        clearance_code="CC-M8-H1-OUR",
        import_file_id=imp.import_file_id,
        customs_exchange_rate=50.0,
        is_active=True,
    ))
    # Pre-FIX-06 style OUR row: gross 10,000 USD + 50 USD bank fee = 10,050 USD transferred @ 52.0
    db.add(PaymentRequestSession(
        payment_code="PAY-M8-H1-OUR",
        import_file_id=imp.import_file_id,
        title="OUR bundled transfer",
        supplier_name="Global Exporter",
        status="Paid",
        currency_code="USD",
        requested_amount=10000.0,
        requested_amount_egp=500000.0,
        exchange_rate=50.0,
        swift_charge_bearer="OUR",
        gross_transferred_amount=10000.0,
        our_bank_commission_amount=50.0,
        our_bank_commission_currency="USD",
        swift_transferred_amount=10050.0,
        swift_transferred_currency="USD",
        paid_exchange_rate=52.0,
        paid_amount_egp=522600.0,
        due_date=date(2026, 2, 1),
        is_active=True,
    ))
    db.commit()

    recon = get_shipment_fx_reconciliation(db, imp.import_file_id)
    assert recon["commercial_bank_exchange_rate"] == pytest.approx(52.0)
    assert recon["total_foreign_currency_paid"] == pytest.approx(10000.0)
    assert recon["by_currency"]["USD"]["total_egp_paid"] == pytest.approx(520000.0)
    assert recon["fx_variance_rate"] == pytest.approx(2.0)
    assert recon["fx_variance_total_egp"] == pytest.approx(20000.0)
    assert recon["has_variance"] is True


def test_m8_h1_fx_reconciliation_never_compares_eur_to_scalar_usd_customs_rate(db):
    imp = _seed_import_file(db, "IMP-M8-H1-EUR")
    db.add(CustomsClearanceRecord(
        clearance_code="CC-M8-H1-EUR",
        import_file_id=imp.import_file_id,
        customs_exchange_rate=48.0,  # scalar USD customs rate
        is_active=True,
    ))
    db.add(PaymentRequestSession(
        payment_code="PAY-M8-H1-EUR",
        import_file_id=imp.import_file_id,
        title="Paid EUR transfer",
        supplier_name="EU Exporter",
        status="Paid",
        currency_code="EUR",
        requested_amount=1000.0,
        requested_amount_egp=55000.0,
        exchange_rate=55.0,
        swift_transferred_amount=1000.0,
        swift_transferred_currency="EUR",
        paid_amount_egp=55000.0,
        paid_exchange_rate=55.0,
        due_date=date(2026, 2, 1),
        is_active=True,
    ))
    db.commit()

    recon = get_shipment_fx_reconciliation(db, imp.import_file_id)
    eur = recon["by_currency"]["EUR"]
    assert eur["commercial_bank_exchange_rate"] == pytest.approx(55.0)
    assert eur["fx_variance_rate"] is None
    assert eur["fx_variance_total_egp"] is None
    assert eur["has_variance"] is None
    assert recon["fx_variance_rate"] is None
    assert recon["fx_variance_total_egp"] is None
    assert recon["has_variance"] is None


def test_m8_h1_fx_reconciliation_uses_eur_customs_rate_when_available(db):
    _seed_currencies(db, usd_customs=48.0, eur_customs=53.0)
    imp = _seed_import_file(db, "IMP-M8-H1-EUR-RATE")
    db.add(CustomsClearanceRecord(
        clearance_code="CC-M8-H1-EUR-RATE",
        import_file_id=imp.import_file_id,
        customs_exchange_rate=48.0,
        declaration_46_date=date(2026, 2, 1),
        is_active=True,
    ))
    db.add(PaymentRequestSession(
        payment_code="PAY-M8-H1-EUR-RATE",
        import_file_id=imp.import_file_id,
        title="Paid EUR transfer with EUR customs rate",
        supplier_name="EU Exporter",
        status="Paid",
        currency_code="EUR",
        requested_amount=1000.0,
        requested_amount_egp=55000.0,
        exchange_rate=55.0,
        swift_transferred_amount=1000.0,
        swift_transferred_currency="EUR",
        paid_amount_egp=55000.0,
        paid_exchange_rate=55.0,
        due_date=date(2026, 2, 1),
        is_active=True,
    ))
    db.commit()

    recon = get_shipment_fx_reconciliation(db, imp.import_file_id)
    eur = recon["by_currency"]["EUR"]
    assert eur["commercial_bank_exchange_rate"] == pytest.approx(55.0)
    assert eur["fx_variance_rate"] == pytest.approx(2.0)
    assert eur["fx_variance_total_egp"] == pytest.approx(2000.0)
    assert eur["has_variance"] is True


# ── Finding #2 (HIGH): ExpenseInvoiceSchema NaN/inf, notes prefix, FX tax ─────


@pytest.mark.parametrize("field_name", ["amount_fx", "exchange_rate", "amount_egp", "net_payable_egp"])
@pytest.mark.parametrize("bad_value", [float("nan"), float("inf"), float("-inf")])
def test_m8_h2_expense_invoice_rejects_nan_inf_core_fields(field_name, bad_value):
    with pytest.raises(ValidationError):
        ExpenseInvoiceSchema(**_base_expense(**{field_name: bad_value}))


@pytest.mark.parametrize("field_name", ["amount_egp", "amount_fx", "exchange_rate", "net_payable_egp"])
@pytest.mark.parametrize("raw_bad", ["NaN", "Infinity", "-Infinity"])
def test_m8_h2_put_settlement_rejects_raw_json_nan_inf_422(db, client, field_name, raw_bad):
    admin = _create_user(db, f"m8_nan_{field_name}_{raw_bad.replace('-', 'neg')}")
    imp = _seed_import_file(db, f"IMP-M8-{field_name}-{raw_bad}")
    rec = _seed_draft_settlement(db, imp, admin.username)

    fields = {
        "invoice_no": '"INV-NAN"',
        "category": '"Freight"',
        "provider_name": '"Carrier"',
        "currency": '"EGP"',
        "amount_fx": "100.0",
        "exchange_rate": "1.0",
        "amount_egp": "100.0",
        "allocation_rule": '"Value-Based"',
    }
    fields[field_name] = raw_bad
    fields_json = ", ".join(f'"{k}": {v}' for k, v in fields.items())
    raw_body = f'{{"version": {rec.version}, "expense_invoices": [{{{fields_json}}}]}}'
    resp = client.put(
        f"/api/v1/financial-settlement/{rec.settlement_id}",
        content=raw_body,
        headers={**_auth_header(admin), "Content-Type": "application/json"},
    )
    assert resp.status_code == 422, resp.text
    assert field_name in resp.text, resp.text
    assert ("finite_number" in resp.text or "greater_than" in resp.text), resp.text


@pytest.mark.parametrize(
    "bad_notes",
    [
        "Auto-fetched from Nafeza",
        "auto-fetched fake row",
        "  AUTO-FETCHED spoofing bypass",
    ],
)
def test_m8_h2_expense_invoice_rejects_auto_fetched_notes_prefix(bad_notes):
    with pytest.raises(ValidationError):
        ExpenseInvoiceSchema(**_base_expense(notes=bad_notes))


def test_m8_h2_put_settlement_rejects_auto_fetched_notes_422(db, client):
    admin = _create_user(db, "m8_admin_notes")
    imp = _seed_import_file(db, "IMP-M8-NOTES")
    rec = _seed_draft_settlement(db, imp, admin.username)

    resp = client.put(
        f"/api/v1/financial-settlement/{rec.settlement_id}",
        content=json.dumps({
            "version": rec.version,
            "expense_invoices": [_base_expense("INV-SPOOF", amount=1000.0, notes="Auto-fetched from Nafeza")],
        }),
        headers={**_auth_header(admin), "Content-Type": "application/json"},
    )
    assert resp.status_code == 422, resp.text


@pytest.mark.parametrize(
    "payload",
    [
        {"currency": "USD", "exchange_rate": None, "vat_amount": 10.0, "vat_amount_egp": 999999.0},
        {"currency": "USD", "exchange_rate": None, "wht_amount": 5.0, "wht_amount_egp": 888888.0},
    ],
)
def test_m8_h2_expense_invoice_rejects_fx_tax_pair_without_exchange_rate(payload):
    with pytest.raises(ValidationError):
        ExpenseInvoiceSchema(**_base_expense(**payload))


# ── Finding #3 (MEDIUM): Cross-file received SupplierRefund allocation ────────


def test_m8_m3_cross_file_received_refund_keeps_balance_equal_open_payable_and_aging(db):
    _seed_currencies(db, usd_customs=50.0)
    sup = Supplier(
        supplier_code="SUP-M8-M3",
        company_name="Cross File Vendor",
        supplier_type="Manufacturer",
        registration_type="Factory",
        foreign_exporter_id="EXP-M8-M3",
        foreign_exporter_country="Germany",
        foreign_exporter_country_code="DE",
        address="Hamburg",
        currency="USD",
        payment_terms="Net 60",
        is_active=True,
    )
    db.add(sup)
    db.commit()
    db.refresh(sup)

    imp1 = _seed_import_file(db, "IMP-M8-F1", supplier=sup, inv_amount=10000.0, ccy="USD", rate=50.0, inv_date=date(2026, 2, 1))
    imp2 = _seed_import_file(db, "IMP-M8-F2", supplier=sup, inv_amount=2000.0, ccy="USD", rate=50.0, inv_date=date(2026, 2, 10))
    pay1 = PaymentRequestSession(
        payment_code="PAY-M8-F1",
        title="Overpayment on file 1",
        supplier_id=sup.supplier_id,
        supplier_name=sup.company_name,
        import_file_id=imp1.import_file_id,
        payment_type="ADVANCE_PAYMENT",
        requested_amount=10500.0,
        currency_code="USD",
        exchange_rate=50.0,
        requested_amount_egp=525000.0,
        paid_amount_egp=525000.0,
        due_date=date(2026, 2, 5),
        request_date=date(2026, 2, 5),
        swift_receipt_date=date(2026, 2, 5),
        swift_reference_no="FT/M8/1",
        status="Paid",
        is_active=True,
    )
    db.add(pay1)
    db.flush()
    ref = SupplierRefund(
        refund_code="SRF-M8-001",
        import_file_id=imp2.import_file_id,  # linked to file 2!
        supplier_id=sup.supplier_id,
        supplier_name=sup.company_name,
        payment_id=pay1.payment_id,
        swift_reference_no=pay1.swift_reference_no,
        amount=500.0,
        currency="USD",
        due_date=date(2026, 2, 6),
        status="RECEIVED",
        received_amount=500.0,
        received_date=date(2026, 2, 12),
        settlement_type="REFUND",
        finance_approved_at=datetime(2026, 2, 12, 10, 0, tzinfo=timezone.utc),
        finance_approved_by="finance_approver",
        is_active=True,
    )
    db.add(ref)
    db.commit()

    drafts, warnings = ls.collect_ledger_drafts(db, sup)
    assert warnings == []
    bal = ls.summarize_balances(drafts, {"USD": 50.0})["USD"]
    aging = ls.build_aging(drafts, date(2026, 6, 1), {"USD": 50.0})["USD"]
    ref_entry = next(d for d in drafts if d.source_key == f"REF:{ref.refund_id}")

    assert bal.billed_fx == pytest.approx(12000.0)
    assert bal.paid_fx == pytest.approx(10000.0)
    assert bal.balance_fx == pytest.approx(2000.0)
    assert bal.open_payable_fx == pytest.approx(2000.0)
    assert aging.total_open_fx == pytest.approx(2000.0)
    assert bal.unapplied_fx == pytest.approx(0.0)
    assert ref_entry.status == ls.STATUS_SETTLED
    assert ref_entry.open_amount_fx == pytest.approx(0.0)


def test_m8_m3_cross_file_refund_without_payment_id_still_settles_from_overpayment():
    inv1 = ls.LedgerDraft(
        source_key="INV:1",
        entry_type=ls.INVOICE_BILLED,
        direction=ls.CREDIT,
        currency="USD",
        amount_fx=10000.0,
        amount_egp=500000.0,
        entry_date=date(2026, 2, 1),
        due_date=date(2026, 2, 1),
        import_file_id=1,
    )
    inv2 = ls.LedgerDraft(
        source_key="INV:2",
        entry_type=ls.INVOICE_BILLED,
        direction=ls.CREDIT,
        currency="USD",
        amount_fx=2000.0,
        amount_egp=100000.0,
        entry_date=date(2026, 2, 10),
        due_date=date(2026, 2, 10),
        import_file_id=2,
    )
    pay1 = ls.LedgerDraft(
        source_key="PAY:1",
        entry_type=ls.PAYMENT_SETTLED,
        direction=ls.DEBIT,
        currency="USD",
        amount_fx=10500.0,
        amount_egp=525000.0,
        entry_date=date(2026, 2, 5),
        import_file_id=1,
        payment_id=1,
    )
    ref1 = ls.LedgerDraft(
        source_key="REF:1",
        entry_type=ls.PAYMENT_SETTLED,
        direction=ls.CREDIT,
        currency="USD",
        amount_fx=500.0,
        amount_egp=25000.0,
        entry_date=date(2026, 2, 12),
        due_date=date(2026, 2, 12),
        import_file_id=2,
        payment_id=None,
    )
    ls.allocate_payments([inv1, inv2, pay1, ref1])
    bal = ls.summarize_balances([inv1, inv2, pay1, ref1], {"USD": 50.0})["USD"]
    aging = ls.build_aging([inv1, inv2, pay1, ref1], date(2026, 6, 1), {"USD": 50.0})["USD"]

    assert bal.balance_fx == pytest.approx(2000.0)
    assert bal.open_payable_fx == pytest.approx(2000.0)
    assert aging.total_open_fx == pytest.approx(2000.0)
    assert bal.unapplied_fx == pytest.approx(0.0)
    assert ref1.status == ls.STATUS_SETTLED
    assert ref1.open_amount_fx == pytest.approx(0.0)
