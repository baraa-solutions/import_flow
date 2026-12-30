"""
W280 Owner Request #1 (MEDIUM #3) & #2 (MEDIUM #1) regression tests:

1. POST /api/v1/import-files/{id}/close-shipment enforces the exact same
   NON_OVERRIDABLE_BLOCKING_KEYS (supplier_refunds_open, po_installments_open)
   with NO override allowed (HTTP 400 FC_CLOSURE_BLOCKED).
   - Blocked by open SupplierRefund (DUE / REQUESTED / PENDING / RECEIVED unapproved
     / RECEIVED without settlement_type / CLOSED + REFUND unapproved), even if
     override/reason fields are supplied in the payload.
   - Blocked by open PO payment installment, even if override/reason fields are supplied.
   - Blocked with BOTH keys when both open refund and open PO installment exist.
   - Succeeds cleanly when no non-overridable blockers exist (including early-stage
     shipments without customs release / GRN / landed cost / dossier export, and when
     refunds are approved+CLOSED or soft-deleted).

2. CLOSED + REFUND + finance_approved_at IS NULL is treated as OPEN in closure checks:
   - Reported OPEN by summary_for_file and closure-precheck.
   - Hard-blocks BOTH official-close (even with manager_override=True) and close-shipment.
   - Matches supplier ledger (REF:* NOT posted).
   - Case/whitespace tolerant (" closed " / "refund").
   - Legacy pre-D02 CLOSED + settlement_type in (None, "") + finance_approved_at=None
     remains untouched (NOT OPEN, does NOT block closure).
"""
from __future__ import annotations

from datetime import date, datetime, timezone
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
from modules.incoterms.model import Incoterm
from modules.projects.model import Project
from modules.purchase_orders.model import POPaymentInstallment, PurchaseOrder
from modules.supplier_refunds.model import SupplierRefund
from modules.supplier_refunds.service import summary_for_file as supplier_refund_summary_for_file
from modules.suppliers import ledger_service as ls
from modules.suppliers.model import Supplier
from modules.users.model import Role, User
from modules.warehouse_receiving.model import WarehouseReceivingRecord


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
    inco = Incoterm(incoterm_code="FOB", incoterm_name="FOB", is_active=True)
    db.add_all([usd, egp, inco])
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
    for uname, rcode in [("admin_cb", "ADMIN"), ("gm_cb", "GENERAL_MANAGER")]:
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
        tokens[uname] = create_access_token({"sub": str(u.user_id), "role": rcode, "tv": u.token_version or 0})

    company = ImportCompany(
        importer_name="CB Importer Co",
        address="Cairo",
        country="Egypt",
        importer_id="IMP-CB",
        vat_id="VAT-CB",
        registration_number="REG-CB",
        is_active=True,
    )
    supplier = Supplier(
        supplier_code="SUP-CB-1",
        company_name="CB Supplier GmbH",
        supplier_type="Manufacturer",
        registration_type="Factory",
        foreign_exporter_id="EXP-CB-1",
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
        project_code="PRJ-CB-1",
        project_name="CB Project",
        project_owner="Owner",
        company_id=company.company_id,
        supplier_id=supplier.supplier_id,
        incoterm_id=inco.incoterm_id,
        is_active=True,
    )
    db.add(project)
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
            "company": company,
            "supplier": supplier,
            "project": project,
            "currency_usd": usd,
            "incoterm": inco,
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


def _seed_early_file(db, company, supplier, *, po_ids=None) -> ImportFile:
    seq = _next_seq()
    imp = ImportFile(
        import_file_code=f"IMP-CB-EARLY-{seq:03d}",
        company_id=company.company_id,
        company_name=company.importer_name,
        supplier_id=supplier.supplier_id,
        supplier_name=supplier.company_name,
        status="In Progress",
        shipment_mode="Sea FCL",
        incoterm_code="FOB",
        payment_term="ADVANCE_PAYMENT",
        file_opening_date=date(2026, 2, 1),
        po_ids=po_ids or [],
        is_active=True,
    )
    db.add(imp)
    db.commit()
    db.refresh(imp)
    return imp


def _seed_closure_ready_file(db, company, supplier, *, status: str = "In Progress", with_invoice: bool = False) -> ImportFile:
    seq = _next_seq()
    file_code = f"IMP-CB-RDY-{seq:03d}"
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
        status=status,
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
        dossier_exported_by="admin_cb",
        is_active=True,
    )
    db.add(imp)
    db.flush()
    db.add(
        CustomsClearanceRecord(
            import_file_id=imp.import_file_id,
            clearance_code=f"CLR-CB-{seq}",
            status="Final Release Granted",
            release_permit_no=f"REL-{seq}",
            duty_paid_amount=10000.0,
            is_active=True,
        )
    )
    db.add(
        WarehouseReceivingRecord(
            import_file_id=imp.import_file_id,
            grn_code=f"GRN-CB-{seq}",
            warehouse_name="Main Warehouse",
            quarantine_lock_active=False,
            is_active=True,
        )
    )
    db.add(
        LandedCostSettlementRecord(
            import_file_id=imp.import_file_id,
            settlement_code=f"LCS-CB-{seq}",
            total_landed_cost_egp=125000.0,
            average_markup_factor=1.25,
            status="Approved",
            is_active=True,
        )
    )
    db.commit()
    db.refresh(imp)
    return imp


def _seed_refund(
    db,
    imp: ImportFile,
    *,
    status: str = "DUE",
    settlement_type: str | None = None,
    finance_approved_at=None,
    received_amount: float | None = None,
    amount: float = 2000.0,
    is_active: bool = True,
) -> SupplierRefund:
    seq = _next_seq()
    ref = SupplierRefund(
        refund_code=f"REF-CB-{seq:03d}",
        import_file_id=imp.import_file_id,
        supplier_id=imp.supplier_id,
        supplier_name=imp.supplier_name,
        swift_reference_no=f"SWF-CB-{seq:03d}",
        bank_name="CIB Egypt",
        amount=amount,
        currency="USD",
        due_date=date(2026, 2, 10),
        received_amount=received_amount,
        received_date=date(2026, 2, 15) if received_amount is not None else None,
        status=status,
        settlement_type=settlement_type,
        finance_approved_by="finance_cb" if finance_approved_at else None,
        finance_approved_at=finance_approved_at,
        closed_date=date(2026, 2, 16) if (status or "").strip().upper() == "CLOSED" else None,
        is_active=is_active,
    )
    db.add(ref)
    db.commit()
    db.refresh(ref)
    return ref


def _seed_po_with_open_installment(env) -> PurchaseOrder:
    db = env["db"]
    seq = _next_seq()
    po = PurchaseOrder(
        po_number=f"PO-CB-{seq:03d}",
        project_id=env["project"].project_id,
        company_id=env["company"].company_id,
        supplier_id=env["supplier"].supplier_id,
        incoterm_id=env["incoterm"].incoterm_id,
        currency_id=env["currency_usd"].currency_id,
        exchange_rate=50.0,
        total_amount_fob=10000.0,
        status="CONFIRMED",
        is_active=True,
    )
    db.add(po)
    db.flush()
    db.add(
        POPaymentInstallment(
            po_id=po.po_id,
            sequence_no=1,
            label="Balance 50%",
            percentage=Decimal("50.00"),
            amount_fx=Decimal("5000.00"),
            paid_amount_fx=Decimal("0.00"),
            currency_code="USD",
            trigger_event="BILL_OF_LADING",
            due_days=0,
            status="PENDING",
            is_active=True,
        )
    )
    db.commit()
    db.refresh(po)
    return po


# ---------------------------------------------------------------------------
# Requirement #1 (MEDIUM #3): close-shipment hard-blocks non-overridable keys
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "ref_status,stype,approved",
    [
        ("DUE", None, False),
        ("REQUESTED", None, False),
        ("PENDING", None, False),
        ("RECEIVED", None, False),
        ("RECEIVED", "REFUND", False),
        ("CLOSED", "REFUND", False),
    ],
)
def test_close_shipment_blocked_by_open_supplier_refund(env, ref_status, stype, approved):
    db = env["db"]
    imp = _seed_early_file(db, env["company"], env["supplier"])
    _seed_refund(
        db,
        imp,
        status=ref_status,
        settlement_type=stype,
        received_amount=2000.0 if ref_status in ("RECEIVED", "CLOSED") else None,
        finance_approved_at=datetime.now(timezone.utc) if approved else None,
    )

    resp = env["client"].post(
        f"/api/v1/import-files/{imp.import_file_id}/close-shipment",
        headers=_hdr(env["tokens"]["gm_cb"]),
        json={
            "closure_reason": "Early commercial cancellation",
            "closed_at_phase": "Phase 3 - Import Documentation",
            # Attempt override / bypass fields — must be ignored and fail closed
            "manager_override": True,
            "override_reason": "GM override attempt",
            "expected_resolution_date": "2026-12-31",
        },
    )
    assert resp.status_code == 400, resp.text
    detail = resp.json()["detail"]
    assert detail["code"] == "FC_CLOSURE_BLOCKED"
    assert "supplier_refunds_open" in detail["blocking"]
    assert "customs_cleared" not in detail["blocking"]
    assert "warehouse_received" not in detail["blocking"]

    db.expire_all()
    refreshed = db.query(ImportFile).filter_by(import_file_id=imp.import_file_id).one()
    assert refreshed.status == "In Progress"


def test_close_shipment_blocked_by_open_po_installment(env):
    db = env["db"]
    po = _seed_po_with_open_installment(env)
    imp = _seed_early_file(db, env["company"], env["supplier"], po_ids=[po.po_id])

    resp = env["client"].post(
        f"/api/v1/import-files/{imp.import_file_id}/close-shipment",
        headers=_hdr(env["tokens"]["gm_cb"]),
        json={
            "closure_reason": "Early cancellation attempt",
            "closed_at_phase": "Phase 2 - Supplier & PO",
            "manager_override": True,
            "override_reason": "Try bypass",
        },
    )
    assert resp.status_code == 400, resp.text
    detail = resp.json()["detail"]
    assert detail["code"] == "FC_CLOSURE_BLOCKED"
    assert detail["blocking"] == ["po_installments_open"]

    db.expire_all()
    assert db.query(ImportFile).filter_by(import_file_id=imp.import_file_id).one().status == "In Progress"


def test_close_shipment_blocked_by_both_refund_and_po_installment(env):
    db = env["db"]
    po = _seed_po_with_open_installment(env)
    imp = _seed_early_file(db, env["company"], env["supplier"], po_ids=[po.po_id])
    _seed_refund(db, imp, status="DUE")

    resp = env["client"].post(
        f"/api/v1/import-files/{imp.import_file_id}/close-shipment",
        headers=_hdr(env["tokens"]["admin_cb"]),
        json={
            "closure_reason": "Cancel with both blockers",
            "closed_at_phase": "Phase 3 - Import Documentation",
        },
    )
    assert resp.status_code == 400, resp.text
    detail = resp.json()["detail"]
    assert detail["code"] == "FC_CLOSURE_BLOCKED"
    assert set(detail["blocking"]) == {"po_installments_open", "supplier_refunds_open"}


def test_close_shipment_succeeds_without_non_overridable_blockers(env):
    db = env["db"]
    imp = _seed_early_file(db, env["company"], env["supplier"])
    # One approved+closed refund and one soft-deleted DUE refund must NOT block.
    _seed_refund(
        db,
        imp,
        status="CLOSED",
        settlement_type="REFUND",
        received_amount=1000.0,
        finance_approved_at=datetime.now(timezone.utc),
    )
    _seed_refund(db, imp, status="DUE", is_active=False)

    resp = env["client"].post(
        f"/api/v1/import-files/{imp.import_file_id}/close-shipment",
        headers=_hdr(env["tokens"]["admin_cb"]),
        json={
            "closure_reason": "Cancelled cleanly with supplier",
            "closed_at_phase": "Phase 3 - Import Documentation",
        },
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "Closed"


# ---------------------------------------------------------------------------
# Requirement #2 (MEDIUM #1): CLOSED + REFUND + unapproved treated as OPEN
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("ref_status,stype", [("CLOSED", "REFUND")])
def test_closed_unapproved_refund_is_open_everywhere_and_excluded_from_ledger(env, ref_status, stype):
    db = env["db"]
    imp = _seed_closure_ready_file(db, env["company"], env["supplier"], status="In Progress", with_invoice=True)
    day = date(2026, 2, 2)
    db.add(
        PaymentRequestSession(
            payment_code=f"PAY-CB-{_next_seq()}",
            title="Overpayment SWIFT",
            import_file_id=imp.import_file_id,
            supplier_id=env["supplier"].supplier_id,
            supplier_name=env["supplier"].company_name,
            payment_type="ADVANCE_PAYMENT",
            currency_code="USD",
            requested_amount=12000.0,
            exchange_rate=50.0,
            requested_amount_egp=600000.0,
            paid_amount_egp=600000.0,
            status="Paid",
            due_date=day,
            request_date=day,
            swift_receipt_date=day,
            swift_reference_no="SWF-PAY-CB-1",
            is_active=True,
        )
    )
    db.commit()

    ref = _seed_refund(
        db,
        imp,
        status=ref_status,
        settlement_type=stype,
        received_amount=2000.0,
        amount=2000.0,
        finance_approved_at=None,
    )

    # 1. summary_for_file treats it as OPEN
    summary = supplier_refund_summary_for_file(db, imp.import_file_id)
    assert summary["open_count"] == 1
    assert summary["open_amount_by_currency"] == {"USD": 2000.0}

    # 2. closure-precheck treats it as OPEN and blocks
    pre = env["client"].get(
        f"/api/v1/file-closure/closure-precheck/{imp.import_file_id}",
        headers=_hdr(env["tokens"]["admin_cb"]),
    )
    assert pre.status_code == 200, pre.text
    pre_data = pre.json()
    assert pre_data["can_close"] is False
    assert "supplier_refunds_open" in pre_data["blocking_keys"]
    assert any(r["refund_id"] == ref.refund_id for r in pre_data["open_supplier_refunds"])

    # 3. official-close blocked even with manager_override=True
    off = env["client"].post(
        "/api/v1/file-closure/official-close",
        headers=_hdr(env["tokens"]["gm_cb"]),
        json={
            "import_file_id": imp.import_file_id,
            "archive_location": "Shelf-CB",
            "manager_override": True,
            "override_reason": "Override attempt",
            "expected_resolution_date": "2026-12-31",
        },
    )
    assert off.status_code == 400, off.text
    assert off.json()["detail"]["code"] == "FC_CLOSURE_BLOCKED"
    assert "supplier_refunds_open" in off.json()["detail"]["blocking"]

    # 4. close-shipment blocked too
    cs = env["client"].post(
        f"/api/v1/import-files/{imp.import_file_id}/close-shipment",
        headers=_hdr(env["tokens"]["gm_cb"]),
        json={
            "closure_reason": "Try early close bypass",
            "closed_at_phase": "Phase 9 - Settlement",
        },
    )
    assert cs.status_code == 400, cs.text
    assert cs.json()["detail"]["code"] == "FC_CLOSURE_BLOCKED"
    assert "supplier_refunds_open" in cs.json()["detail"]["blocking"]

    # 5. Supplier ledger parity: unapproved CLOSED + REFUND is NOT posted
    drafts, _ = ls.collect_ledger_drafts(db, env["supplier"])
    assert f"REF:{ref.refund_id}" not in {d.source_key for d in drafts}


def test_is_open_supplier_refund_case_whitespace_and_legacy_variants():
    from modules.file_closure.file_closure_audit_service import _is_open_supplier_refund

    assert _is_open_supplier_refund({"status": "CLOSED", "settlement_type": "REFUND", "finance_approved_at": None}) is True
    assert _is_open_supplier_refund({"status": " closed ", "settlement_type": " refund ", "finance_approved_at": None}) is True
    assert _is_open_supplier_refund({"status": "CLOSED", "settlement_type": "REFUND", "finance_approved_at": "2026-02-16T10:00:00"}) is False
    assert _is_open_supplier_refund({"status": "CLOSED", "settlement_type": "CREDIT_NOTE", "finance_approved_at": None}) is False
    assert _is_open_supplier_refund({"status": "CLOSED", "settlement_type": "CARRY_FORWARD", "finance_approved_at": None}) is False
    assert _is_open_supplier_refund({"status": "CLOSED", "settlement_type": None, "finance_approved_at": None}) is False
    assert _is_open_supplier_refund({"status": "CLOSED", "settlement_type": "", "finance_approved_at": None}) is False


def test_legacy_closed_refund_without_settlement_type_remains_untouched(env):
    legacy_stype = None
    db = env["db"]
    imp = _seed_closure_ready_file(db, env["company"], env["supplier"], status="In Progress")
    _seed_refund(
        db,
        imp,
        status="CLOSED",
        settlement_type=legacy_stype,
        received_amount=2000.0,
        amount=2000.0,
        finance_approved_at=None,
    )

    summary = supplier_refund_summary_for_file(db, imp.import_file_id)
    assert summary["open_count"] == 0
    assert summary["open_amount_by_currency"] == {}

    pre = env["client"].get(
        f"/api/v1/file-closure/closure-precheck/{imp.import_file_id}",
        headers=_hdr(env["tokens"]["admin_cb"]),
    )
    assert pre.status_code == 200, pre.text
    assert pre.json()["can_close"] is True
    assert pre.json()["open_supplier_refunds"] == []

    off = env["client"].post(
        "/api/v1/file-closure/official-close",
        headers=_hdr(env["tokens"]["admin_cb"]),
        json={
            "import_file_id": imp.import_file_id,
            "archive_location": "Shelf-Legacy",
        },
    )
    assert off.status_code == 201, off.text
