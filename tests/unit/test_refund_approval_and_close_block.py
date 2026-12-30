"""
Policy #6 regression tests:
1. Unapproved SupplierRefund MUST NOT post to the supplier ledger.
   - RECEIVED + REFUND + finance_approved_at=None -> excluded (REF:* absent).
   - CLOSED + REFUND + finance_approved_at=None -> excluded (REF:* absent).
   - RECEIVED + REFUND + finance_approved_at=<ts> -> included (balance_fx == 0.00).
   - CLOSED + REFUND + finance_approved_at=<ts> -> included (balance_fx == 0.00).
   - Legacy CLOSED + settlement_type=None + finance_approved_at=None -> still included.
2. Open SupplierRefund HARD BLOCKS file closure (non-overridable Level-1 block).
   - DUE / REQUESTED / PENDING / RECEIVED (unapproved or settlement_type=None)
     hard block closure-precheck, official-close (even with manager_override=True,
     override_reason, expected_resolution_date, skipped_stages), and D25 evaluate
     reports overridable=False.
   - Approved & CLOSED refund unblocks closure-precheck and official-close.
   - Soft-deleted (is_active=False) open refund does NOT block closure.
   - Pre-D02 legacy CLOSED refund (settlement_type=None, finance_approved_at=None)
     does NOT block closure.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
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
from modules.currencies.model import Currency, ExchangeRate
from modules.currencies.service import clear_currency_cache
from modules.customs_clearance.model import CustomsClearanceRecord
from modules.financial_approval.model import PaymentRequestSession
from modules.financial_settlement.model import LandedCostSettlementRecord
from modules.import_companies.model import ImportCompany
from modules.import_files.model import ImportFile
from modules.supplier_refunds.model import SupplierRefund
from modules.suppliers import ledger_service as ls
from modules.suppliers.model import Supplier
from modules.users.model import Role, User
from modules.warehouse_receiving.model import WarehouseReceivingRecord

STRICT_TOL = Decimal("0.01")


def assert_parity(actual, expected, label: str = "value") -> None:
    a = Decimal(str(round(float(actual), 6)))
    e = Decimal(str(round(float(expected), 6)))
    assert abs(a - e) < STRICT_TOL, f"PARITY [{label}]: actual={a} != expected={e}"


@pytest.fixture()
def env(monkeypatch):
    monkeypatch.setattr(auth_permissions, "ALLOW_DEV_AUTH_BYPASS", False)
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = SessionLocal()
    clear_currency_cache()
    invalidate_permission_cache()
    seed_rbac(db)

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
            effective_date=date(2025, 1, 1),
            commercial_rate=Decimal("50.0"),
            customs_rate=Decimal("50.0"),
            is_active=True,
        )
    )

    roles_by_code = {r.role_code: r for r in db.query(Role).all()}
    tokens = {}
    users = {}
    for uname, rcode in [("admin_rp", "ADMIN"), ("gm_rp", "GENERAL_MANAGER")]:
        u = User(
            username=uname,
            email=f"{uname}@test.local",
            hashed_password=hash_password("TestPass123!"),
            full_name=uname,
            role=rcode,
            role_id=roles_by_code[rcode].role_id,
            is_active=True,
            must_change_password=False,
        )
        db.add(u)
        db.flush()
        users[uname] = u
        tokens[uname] = create_access_token({"sub": str(u.user_id), "role": rcode, "tv": u.token_version or 0})

    company = ImportCompany(
        importer_name="RP Importer Co",
        address="Cairo",
        country="Egypt",
        importer_id="IMP-RP",
        vat_id="VAT-RP",
        registration_number="REG-RP",
        is_active=True,
    )
    supplier = Supplier(
        supplier_code="SUP-RP-1",
        company_name="RP Supplier GmbH",
        supplier_type="Manufacturer",
        registration_type="Factory",
        foreign_exporter_id="EXP-RP-1",
        foreign_exporter_country="Germany",
        foreign_exporter_country_code="DE",
        address="Hamburg",
        currency="USD",
        payment_terms="Net 60",
        is_active=True,
    )
    db.add_all([company, supplier])
    db.commit()

    def override_get_db():
        s = SessionLocal()
        try:
            yield s
        finally:
            s.close()

    prev = dict(main.app.dependency_overrides)
    main.app.dependency_overrides[get_db] = override_get_db
    client = TestClient(main.app)

    try:
        yield {
            "db": db,
            "client": client,
            "tokens": tokens,
            "users": users,
            "company": company,
            "supplier": supplier,
        }
    finally:
        main.app.dependency_overrides.clear()
        main.app.dependency_overrides.update(prev)
        clear_currency_cache()
        invalidate_permission_cache()
        db.close()
        engine.dispose()


_SEQ = [0]


def _next_seq() -> int:
    _SEQ[0] += 1
    return _SEQ[0]


def _hdr(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _seed_closure_ready_file(db, company, supplier, *, code: str | None = None, with_invoice: bool = False) -> ImportFile:
    seq = _next_seq()
    file_code = code or f"IMP-RP-{seq:03d}"
    now_utc = datetime.now(timezone.utc)
    inv_date = date(2026, 2, 1)
    invoices = None
    if with_invoice:
        invoices = [{
            "invoice_no": f"INV-{file_code}",
            "invoice_date": inv_date.isoformat(),
            "amount": 10000.0,
            "currency": "USD",
            "exchange_rate": 50.0,
        }]
    imp = ImportFile(
        import_file_code=file_code,
        company_id=company.company_id,
        company_name=company.importer_name,
        supplier_id=supplier.supplier_id,
        supplier_name=supplier.company_name,
        status="Under Settlement",
        shipment_mode="Sea FCL",
        incoterm_code="FOB",
        payment_term="ADVANCE_PAYMENT",
        file_opening_date=inv_date,
        estimated_cost=10000.0,
        estimated_cost_currency="USD",
        invoices_data=invoices,
        acid_number="1234567890123456789",
        form46_no=f"DEC46-{seq}",
        customs_release_permit_no=f"REL-{seq}",
        customs_released_at=now_utc,
        is_customs_released=True,
        empty_containers_returned_at=now_utc,
        empty_containers_eir_numbers=f"EIR-{seq}",
        financial_settlement_status="SETTLED",
        actual_landed_cost_total_egp=125000.0,
        actual_landed_cost_markup_factor=1.25,
        actual_landed_cost_calculated_at=now_utc,
        dossier_exported_at=now_utc,
        dossier_exported_by="admin_rp",
        is_active=True,
    )
    db.add(imp)
    db.flush()
    db.add(
        CustomsClearanceRecord(
            import_file_id=imp.import_file_id,
            clearance_code=f"CLR-RP-{seq}",
            status="Final Release Granted",
            release_permit_no=f"REL-{seq}",
            duty_paid_amount=10000.0,
            is_active=True,
        )
    )
    db.add(
        WarehouseReceivingRecord(
            import_file_id=imp.import_file_id,
            grn_code=f"GRN-RP-{seq}",
            warehouse_name="Main Warehouse",
            quarantine_lock_active=False,
            is_active=True,
        )
    )
    db.add(
        LandedCostSettlementRecord(
            import_file_id=imp.import_file_id,
            settlement_code=f"LCS-RP-{seq}",
            total_landed_cost_egp=125000.0,
            average_markup_factor=1.25,
            status="Approved",
            is_active=True,
        )
    )
    db.commit()
    db.refresh(imp)
    return imp


def _seed_overpayment(db, supplier, imp, amount: float = 10500.0) -> PaymentRequestSession:
    seq = _next_seq()
    day = date(2026, 2, 5)
    egp = round(amount * 50.0, 2)
    pay = PaymentRequestSession(
        payment_code=f"PAY-RP-{seq}",
        title="Overpayment SWIFT",
        supplier_id=supplier.supplier_id,
        supplier_name=supplier.company_name,
        import_file_id=imp.import_file_id,
        payment_type="ADVANCE_PAYMENT",
        requested_amount=amount,
        currency_code="USD",
        exchange_rate=50.0,
        requested_amount_egp=egp,
        paid_amount_egp=egp,
        due_date=day,
        request_date=day,
        swift_receipt_date=day,
        swift_reference_no=f"FT/RP/{seq}",
        status="Paid",
        is_active=True,
    )
    db.add(pay)
    db.commit()
    db.refresh(pay)
    return pay


def _seed_refund(
    db,
    imp,
    supplier,
    pay=None,
    *,
    status: str = "RECEIVED",
    settlement_type: str | None = "REFUND",
    finance_approved_at: datetime | None = None,
    finance_approved_by: str | None = None,
    received_amount: float | None = 500.0,
    is_active: bool = True,
) -> SupplierRefund:
    seq = _next_seq()
    row = SupplierRefund(
        refund_code=f"SRF-RP-{seq:03d}",
        import_file_id=imp.import_file_id,
        supplier_id=supplier.supplier_id,
        supplier_name=supplier.company_name,
        payment_id=pay.payment_id if pay else None,
        swift_reference_no=pay.swift_reference_no if pay else f"FT/RP/{seq}",
        amount=500.0,
        currency="USD",
        due_date=date(2026, 2, 6),
        status=status,
        received_amount=received_amount,
        received_date=date(2026, 2, 10) if received_amount is not None else None,
        closed_date=date(2026, 2, 12) if status == "CLOSED" else None,
        settlement_type=settlement_type,
        finance_approved_at=finance_approved_at,
        finance_approved_by=finance_approved_by,
        is_active=is_active,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


# ── Requirement 1: Unapproved refund MUST NOT post to supplier ledger ──────────


@pytest.mark.parametrize("status", ["RECEIVED", "CLOSED"])
def test_unapproved_d02_refund_does_not_post_to_supplier_ledger(env, status):
    db, company, supplier = env["db"], env["company"], env["supplier"]
    imp = _seed_closure_ready_file(db, company, supplier, with_invoice=True)
    pay = _seed_overpayment(db, supplier, imp, amount=10500.0)
    ref = _seed_refund(
        db,
        imp,
        supplier,
        pay,
        status=status,
        settlement_type="REFUND",
        finance_approved_at=None,
        received_amount=500.0,
    )

    drafts, _ = ls.collect_ledger_drafts(db, supplier)
    assert not any(d.source_key == f"REF:{ref.refund_id}" for d in drafts)
    bal = ls.summarize_balances(drafts, {"USD": 50.0})["USD"]
    assert_parity(bal.balance_fx, -500.0, f"{status}+REFUND without finance approval must not post")


@pytest.mark.parametrize("status", ["RECEIVED", "CLOSED"])
def test_approved_d02_refund_posts_to_supplier_ledger(env, status):
    db, company, supplier = env["db"], env["company"], env["supplier"]
    imp = _seed_closure_ready_file(db, company, supplier, with_invoice=True)
    pay = _seed_overpayment(db, supplier, imp, amount=10500.0)
    ref = _seed_refund(
        db,
        imp,
        supplier,
        pay,
        status=status,
        settlement_type="REFUND",
        finance_approved_at=datetime(2026, 2, 11, 10, 0, tzinfo=timezone.utc),
        finance_approved_by="finance_approver",
        received_amount=500.0,
    )

    drafts, warnings = ls.collect_ledger_drafts(db, supplier)
    assert warnings == []
    assert any(d.source_key == f"REF:{ref.refund_id}" for d in drafts)
    bal = ls.summarize_balances(drafts, {"USD": 50.0})["USD"]
    assert_parity(bal.balance_fx, 0.0, f"{status}+REFUND with finance approval posts and zeroes balance")


def test_legacy_closed_refund_without_settlement_type_still_posts(env):
    db, company, supplier = env["db"], env["company"], env["supplier"]
    imp = _seed_closure_ready_file(db, company, supplier, with_invoice=True)
    pay = _seed_overpayment(db, supplier, imp, amount=10500.0)
    ref = _seed_refund(
        db,
        imp,
        supplier,
        pay,
        status="CLOSED",
        settlement_type=None,
        finance_approved_at=None,
        received_amount=500.0,
    )

    drafts, _ = ls.collect_ledger_drafts(db, supplier)
    assert any(d.source_key == f"REF:{ref.refund_id}" for d in drafts)
    bal = ls.summarize_balances(drafts, {"USD": 50.0})["USD"]
    assert_parity(bal.balance_fx, 0.0, "legacy CLOSED without settlement_type remains posted")


# ── Requirement 2: Open refund HARD BLOCKS file closure ────────────────────────


@pytest.mark.parametrize(
    "status,settlement_type,approved",
    [
        ("DUE", None, False),
        ("REQUESTED", None, False),
        ("PENDING", None, False),
        ("RECEIVED", "REFUND", False),
        ("RECEIVED", None, False),
        ("RECEIVED", None, True),
    ],
)
def test_open_refund_hard_blocks_precheck_and_official_close(env, status, settlement_type, approved):
    db, client, company, supplier = env["db"], env["client"], env["company"], env["supplier"]
    admin_h = _hdr(env["tokens"]["admin_rp"])
    gm_h = _hdr(env["tokens"]["gm_rp"])

    imp = _seed_closure_ready_file(db, company, supplier)
    # Attempting to bypass via skipped_stages must NOT skip the hard block.
    imp.skipped_stages = ["supplier_refunds_open", "STEP_20", "STEP_21"]
    db.commit()

    ref = _seed_refund(
        db,
        imp,
        supplier,
        status=status,
        settlement_type=settlement_type,
        finance_approved_at=datetime(2026, 2, 11, 10, 0, tzinfo=timezone.utc) if approved else None,
        finance_approved_by="finance_approver" if approved else None,
        received_amount=500.0 if status == "RECEIVED" else None,
    )

    # 1. Precheck hard-blocks and does NOT downgrade to WARNING_ONLY / pending override.
    r_pre = client.get(f"/api/v1/file-closure/closure-precheck/{imp.import_file_id}", headers=admin_h)
    assert r_pre.status_code == 200, r_pre.text
    pre = r_pre.json()
    assert pre["can_close"] is False
    assert pre["checklist_status"]["supplier_refunds_settled"] is False
    assert "supplier_refunds_open" in pre["blocking_keys"]
    assert any(ref.refund_code in msg for msg in pre["blocking_reasons"])
    assert pre["warnings"] == []
    assert pre["requires_pending_override"] is False
    assert len(pre["open_supplier_refunds"]) == 1

    # 2. official-close rejects EVEN with manager_override=True and override metadata.
    r_close = client.post(
        "/api/v1/file-closure/official-close",
        json={
            "import_file_id": imp.import_file_id,
            "manager_override": True,
            "override_reason": "Attempt to bypass open refund policy",
            "follow_up_owner": "finance_lead",
            "follow_up_due_date": (date.today() + timedelta(days=7)).isoformat(),
            "expected_resolution_date": (date.today() + timedelta(days=14)).isoformat(),
        },
        headers=gm_h,
    )
    assert r_close.status_code == 400, r_close.text
    detail = r_close.json()["detail"]
    assert detail["code"] == "FC_CLOSURE_BLOCKED"
    assert "supplier_refunds_open" in detail["blocking"]

    # 3. D25 evaluate endpoint marks CLOSE_FILE as non-overridable.
    r_eval = client.post(
        "/api/v1/import-documentation/action-block-overrides/evaluate",
        json={
            "import_file_id": imp.import_file_id,
            "action_type": "CLOSE_FILE",
            "manager_override": True,
        },
        headers=gm_h,
    )
    assert r_eval.status_code == 200, r_eval.text
    ev = r_eval.json()
    assert ev["allowed"] is False
    assert ev["overridable"] is False
    assert "supplier_refunds_open" in ev["blocking_keys"]


def test_approved_closed_refund_unblocks_precheck_and_official_close(env):
    db, client, company, supplier = env["db"], env["client"], env["company"], env["supplier"]
    admin_h = _hdr(env["tokens"]["admin_rp"])

    imp = _seed_closure_ready_file(db, company, supplier)
    ref = _seed_refund(
        db,
        imp,
        supplier,
        status="RECEIVED",
        settlement_type="REFUND",
        finance_approved_at=None,
        received_amount=500.0,
    )

    # Blocked while open
    r_pre_blocked = client.get(f"/api/v1/file-closure/closure-precheck/{imp.import_file_id}", headers=admin_h)
    assert r_pre_blocked.json()["can_close"] is False
    assert "supplier_refunds_open" in r_pre_blocked.json()["blocking_keys"]

    # Mark approved and CLOSED
    ref.status = "CLOSED"
    ref.finance_approved_at = datetime.now(timezone.utc)
    ref.finance_approved_by = "finance_approver"
    ref.closed_date = date.today()
    db.commit()

    r_pre_ok = client.get(f"/api/v1/file-closure/closure-precheck/{imp.import_file_id}", headers=admin_h)
    assert r_pre_ok.status_code == 200
    pre_ok = r_pre_ok.json()
    assert pre_ok["can_close"] is True
    assert pre_ok["checklist_status"]["supplier_refunds_settled"] is True
    assert "supplier_refunds_open" not in pre_ok["blocking_keys"]
    assert pre_ok["open_supplier_refunds"] == []

    r_close = client.post(
        "/api/v1/file-closure/official-close",
        json={"import_file_id": imp.import_file_id},
        headers=admin_h,
    )
    assert r_close.status_code == 201, r_close.text
    assert r_close.json()["status"] == "Closed"


def test_soft_deleted_open_refund_does_not_block_closure(env):
    db, client, company, supplier = env["db"], env["client"], env["company"], env["supplier"]
    admin_h = _hdr(env["tokens"]["admin_rp"])

    imp = _seed_closure_ready_file(db, company, supplier)
    _seed_refund(
        db,
        imp,
        supplier,
        status="DUE",
        settlement_type=None,
        finance_approved_at=None,
        received_amount=None,
        is_active=False,
    )

    r_pre = client.get(f"/api/v1/file-closure/closure-precheck/{imp.import_file_id}", headers=admin_h)
    assert r_pre.status_code == 200
    pre = r_pre.json()
    assert pre["can_close"] is True
    assert pre["checklist_status"]["supplier_refunds_settled"] is True
    assert pre["open_supplier_refunds"] == []

    r_close = client.post(
        "/api/v1/file-closure/official-close",
        json={"import_file_id": imp.import_file_id},
        headers=admin_h,
    )
    assert r_close.status_code == 201, r_close.text
    assert r_close.json()["status"] == "Closed"
