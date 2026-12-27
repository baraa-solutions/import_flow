"""Comprehensive tests for Batch 1 Stage 2 (PR-1B: DEC-EXT-06/07 Supplier Invoices & All Owner Rules)."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

import main
import modules.auth.permissions as auth_permissions
from database import migration_runner
from database.database import Base, get_db
from modules.auth.permissions import invalidate_permission_cache
from modules.auth.security import create_access_token
from modules.auth.seed_rbac import seed_rbac
from modules.bank_form4.model import BankForm4Record
from modules.currencies.model import Currency
from modules.financial_approval.model import PaymentRequestSession
from modules.import_companies.model import ImportCompany
from modules.import_files.model import ImportFile
from modules.incoterms.model import Incoterm
from modules.notifications.model import SystemNotification
from modules.projects.model import Project
from modules.purchase_orders.model import POLineItem, PurchaseOrder
from modules.smart_tasks.model import SmartTask
from modules.supplier_invoices.model import (
    PoLineInvoiceAllocation,
    SupplierInvoice,
    SupplierInvoiceCharge,
    SupplierInvoiceLine,
    SupplierInvoiceSwiftException,
)
from modules.supplier_refunds.model import SupplierRefund
from modules.suppliers.ledger_service import compute_approved_final_invoice_balance
from modules.suppliers.model import Supplier
from modules.users.model import Role, User
from utils.cache_manager import memory_cache

PREV_REV = "e3f6a9b2c4d8"
NEW_REV = "f4a7b0c3d5e9"


@pytest.fixture
def env(tmp_path: Path, monkeypatch):
    memory_cache.clear_all()
    invalidate_permission_cache()
    monkeypatch.setattr(auth_permissions, "ALLOW_DEV_AUTH_BYPASS", False)

    db_file = tmp_path / "stage2_supplier_invoices.db"
    engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False},
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    db = TestingSessionLocal()
    seed_rbac(db)
    roles = {r.role_code: r for r in db.query(Role).all()}

    def _add_user(username: str, role_code: str) -> tuple[User, dict[str, str]]:
        u = User(
            username=username,
            email=f"{username}@test.local",
            hashed_password="x",
            full_name=username,
            role=role_code,
            role_id=roles[role_code].role_id,
            is_active=True,
        )
        db.add(u)
        db.commit()
        db.refresh(u)
        tok = create_access_token(
            {"sub": str(u.user_id), "username": u.username, "role": u.role, "tv": u.token_version or 0}
        )
        return u, {"Authorization": f"Bearer {tok}"}

    admin_user, admin_headers = _add_user("s2_admin", "ADMIN")
    gm_user, gm_headers = _add_user("s2_gm", "GENERAL_MANAGER")
    ops_user, ops_headers = _add_user("s2_ops", "OPERATIONS_MANAGER")
    fin_user, fin_headers = _add_user("s2_fin", "FINANCE_OFFICER")
    viewer_user, viewer_headers = _add_user("s2_viewer", "AUDITOR_VIEWER")

    uid = uuid.uuid4().hex[:6].upper()
    sup = Supplier(
        supplier_code=f"SUP-{uid}",
        company_name="Stage2 Test Supplier",
        supplier_type="MANUFACTURER",
        registration_type="FACTORY",
        foreign_exporter_id=f"EXP-{uid}",
        foreign_exporter_country="Germany",
        foreign_exporter_country_code="DE",
        address="10 Industrial Ave, Hamburg",
    )
    db.add(sup)
    db.commit()
    db.refresh(sup)

    imp = ImportFile(
        import_file_code=f"IMP-S2-{uid}",
        company_name="Sorour Import Co",
        supplier_id=sup.supplier_id,
        supplier_name=sup.company_name,
        pi_number="PI-LEGACY-100",
        invoices_data=[
            {"invoice_no": "INV-LEG-01", "amount": 5000, "currency": "USD", "date": "2026-06-01"},
            {"invoice_no": "INV-LEG-01", "amount": 5000, "currency": "USD", "date": "2026-06-01"},
            {"invoice_no": "PI-LEGACY-100", "amount": 7500, "currency": "USD", "date": "2026-05-01"},
            {
                "invoice_no": "INV-CONFLICT-02",
                "amount": 3000,
                "currency": "USD",
                "date": "2026-06-01",
                "invoice_date": "2026-06-15",
            },
        ],
    )
    db.add(imp)
    db.commit()
    db.refresh(imp)

    # Seed PO + PO line for allocation test
    comp = ImportCompany(
        importer_name=f"Sorour Co {uid}",
        entity_type="LOCAL_IMPORTER",
        address="Cairo",
        country="Egypt",
        registration_number=f"REG-{uid}",
        vat_id=f"VAT-{uid}",
        importer_id=f"IMPID-{uid}",
        email=f"co-{uid}@test.local",
        phone="01000000000",
    )
    curr = Currency(currency_code="USD", currency_name="US Dollar", currency_symbol="$")
    inc = Incoterm(incoterm_code="FOB", incoterm_name="Free On Board")
    db.add_all([comp, curr, inc])
    db.commit()
    db.refresh(comp)
    db.refresh(curr)
    db.refresh(inc)

    proj = Project(
        project_code=f"PRJ-{uid}",
        project_name=f"Project {uid}",
        project_owner="test_owner",
        company_id=comp.company_id,
        supplier_id=sup.supplier_id,
        incoterm_id=inc.incoterm_id,
        budget_currency="USD",
    )
    db.add(proj)
    db.commit()
    db.refresh(proj)

    po = PurchaseOrder(
        po_number=f"PO-S2-{uid}",
        project_id=proj.project_id,
        company_id=comp.company_id,
        supplier_id=sup.supplier_id,
        incoterm_id=inc.incoterm_id,
        currency_id=curr.currency_id,
        total_amount_fob=Decimal("10000.00"),
    )
    db.add(po)
    db.commit()
    db.refresh(po)

    po_line = POLineItem(
        po_id=po.po_id,
        item_code="ITM-01",
        main_description="Test Valve",
        quantity=Decimal("100.00"),
        unit_of_measure="PCS",
        unit_price=Decimal("100.00"),
        total_price=Decimal("10000.00"),
    )
    db.add(po_line)
    db.commit()
    db.refresh(po_line)

    def _override_get_db():
        session = TestingSessionLocal()
        try:
            yield session
        finally:
            session.close()

    prev_overrides = dict(main.app.dependency_overrides)
    main.app.dependency_overrides[get_db] = _override_get_db
    client = TestClient(main.app)

    try:
        yield {
            "client": client,
            "db_file": db_file,
            "engine": engine,
            "SessionLocal": TestingSessionLocal,
            "db": db,
            "sup": sup,
            "imp": imp,
            "po": po,
            "po_line": po_line,
            "users": {
                "admin": admin_user,
                "gm": gm_user,
                "ops": ops_user,
                "fin": fin_user,
                "viewer": viewer_user,
            },
            "headers": {
                "admin": admin_headers,
                "gm": gm_headers,
                "ops": ops_headers,
                "fin": fin_headers,
                "viewer": viewer_headers,
            },
        }
    finally:
        main.app.dependency_overrides.clear()
        main.app.dependency_overrides.update(prev_overrides)
        db.close()
        engine.dispose()
        memory_cache.clear_all()
        invalidate_permission_cache()


def _create_swift_payment(db, *, import_file_id: int, supplier_id: int, amount: float, currency: str = "USD"):
    pay = PaymentRequestSession(
        payment_code=f"PAY-{uuid.uuid4().hex[:6].upper()}",
        title="Supplier SWIFT Transfer",
        import_file_id=import_file_id,
        supplier_id=supplier_id,
        supplier_name="Stage2 Test Supplier",
        payment_type="Advance Payment",
        requested_amount=amount,
        currency_code=currency,
        exchange_rate=50.0,
        requested_amount_egp=amount * 50.0,
        due_date=date.today(),
        request_date=date.today(),
        status="Paid",
        swift_reference_no=f"SWFT-{uuid.uuid4().hex[:6].upper()}",
        swift_receipt_date=date.today(),
        swift_transferred_amount=amount,
        swift_transferred_currency=currency,
    )
    db.add(pay)
    db.commit()
    db.refresh(pay)
    return pay


def test_proforma_immutability_revisions_and_balance_exclusion(env):
    c = env["client"]
    h_ops = env["headers"]["ops"]
    h_fin = env["headers"]["fin"]
    sup_id = env["sup"].supplier_id
    imp_id = env["imp"].import_file_id
    db = env["db"]

    # Create PROFORMA invoice (10,000 USD)
    r_pi = c.post(
        "/api/v1/supplier-invoices",
        json={
            "supplier_id": sup_id,
            "import_file_id": imp_id,
            "invoice_role": "PROFORMA",
            "invoice_number": "PI-100",
            "currency_code": "USD",
            "lines": [
                {"line_no": 1, "quantity": "10", "uom_code": "PCS", "unit_price_fx": "1000"},
            ],
        },
        headers=h_ops,
    )
    assert r_pi.status_code == 201, r_pi.text
    pi_id = r_pi.json()["invoice_id"]
    assert Decimal(r_pi.json()["computed_total_fx"]) == Decimal("10000.00")

    # Cannot convert PROFORMA into COMMERCIAL/FINAL in place
    r_convert = c.put(
        f"/api/v1/supplier-invoices/{pi_id}",
        json={"invoice_role": "FINAL"},
        headers=h_ops,
    )
    assert r_convert.status_code == 409
    assert r_convert.json()["detail"]["code"] == "SUPPLIER_INVOICE_PROFORMA_IMMUTABLE"

    # Cannot soft-delete PROFORMA
    r_del_pi = c.delete(f"/api/v1/supplier-invoices/{pi_id}", headers=h_ops)
    assert r_del_pi.status_code == 409
    assert r_del_pi.json()["detail"]["code"] == "SUPPLIER_INVOICE_PROFORMA_IMMUTABLE"

    # Approve PROFORMA -> MUST STILL BE EXCLUDED from supplier balance!
    r_pi_app = c.post(f"/api/v1/supplier-invoices/{pi_id}/approve", headers=h_fin)
    assert r_pi_app.status_code == 200
    assert compute_approved_final_invoice_balance(db, sup_id) == {}

    # Cannot edit APPROVED invoice in place
    r_edit_locked = c.put(
        f"/api/v1/supplier-invoices/{pi_id}",
        json={"variance_reason_notes": "try overwrite"},
        headers=h_ops,
    )
    assert r_edit_locked.status_code == 409
    assert r_edit_locked.json()["detail"]["code"] == "SUPPLIER_INVOICE_LOCKED"

    # Create SWIFT covering 12,000 USD, then FINAL invoice (10,000 USD) and revise to 10,500 USD
    _create_swift_payment(db, import_file_id=imp_id, supplier_id=sup_id, amount=12000.0)
    r_fin = c.post(
        "/api/v1/supplier-invoices",
        json={
            "supplier_id": sup_id,
            "import_file_id": imp_id,
            "invoice_role": "FINAL",
            "invoice_number": "INV-100",
            "parent_proforma_invoice_id": pi_id,
            "currency_code": "USD",
            "lines": [
                {"line_no": 1, "quantity": "10", "uom_code": "PCS", "unit_price_fx": "1000"},
            ],
        },
        headers=h_ops,
    )
    assert r_fin.status_code == 201
    fin_id = r_fin.json()["invoice_id"]

    # Revise invoice -> creates revision_no=2, marks old as SUPERSEDED
    r_rev = c.post(
        f"/api/v1/supplier-invoices/{fin_id}/revise",
        json={
            "procurement_request_ref": "PR-2026-01",
            "correspondence_attachment_path": "/docs/email_increase.pdf",
            "lines": [
                {"line_no": 1, "quantity": "10", "uom_code": "PCS", "unit_price_fx": "1050"},
            ],
        },
        headers=h_ops,
    )
    assert r_rev.status_code == 201, r_rev.text
    rev_data = r_rev.json()
    assert rev_data["revision_no"] == 2
    assert rev_data["supersedes_invoice_id"] == fin_id
    assert Decimal(rev_data["computed_total_fx"]) == Decimal("10500.00")

    old_after = c.get(f"/api/v1/supplier-invoices/{fin_id}", headers=h_fin).json()
    assert old_after["approval_status"] == "SUPERSEDED"

    # Approve revision 2 -> supplier balance includes FINAL (10,500), excludes PROFORMA (10,000)
    r_app2 = c.post(f"/api/v1/supplier-invoices/{rev_data['invoice_id']}/approve", headers=h_fin)
    assert r_app2.status_code == 200, r_app2.text
    assert compute_approved_final_invoice_balance(db, sup_id) == {"USD": Decimal("10500.00")}

    # Credit note reduces approved supplier balance
    r_cn = c.post(
        "/api/v1/supplier-invoices",
        json={
            "supplier_id": sup_id,
            "import_file_id": imp_id,
            "invoice_role": "CREDIT_NOTE",
            "invoice_number": "CN-100",
            "currency_code": "USD",
            "lines": [
                {"line_no": 1, "quantity": "1", "uom_code": "LOT", "unit_price_fx": "500"},
            ],
        },
        headers=h_ops,
    )
    assert r_cn.status_code == 201
    assert c.post(f"/api/v1/supplier-invoices/{r_cn.json()['invoice_id']}/approve", headers=h_fin).status_code == 200
    assert compute_approved_final_invoice_balance(db, sup_id) == {"USD": Decimal("10000.00")}


def test_cif_and_ddp_split_enforcement_without_inventing(env):
    c = env["client"]
    h = env["headers"]["ops"]
    sup_id = env["sup"].supplier_id

    for incoterm in ("CIF", "DDP"):
        r = c.post(
            "/api/v1/supplier-invoices",
            json={
                "supplier_id": sup_id,
                "invoice_role": "COMMERCIAL",
                "invoice_number": f"INV-{incoterm}-1",
                "currency_code": "USD",
                "incoterm_code": incoterm,
                "lines": [{"line_no": 1, "quantity": "5", "uom_code": "PCS", "unit_price_fx": "100"}],
            },
            headers=h,
        )
        assert r.status_code == 201, r.text
        body = r.json()
        assert body["missing_doc_flag"] is True
        assert "MISSING_DOCUMENT_SPLIT" in body["warnings"]
        assert Decimal(body["total_charges_fx"]) == Decimal("0.00")  # Never invented!
        assert Decimal(body["computed_total_fx"]) == Decimal("500.00")

        inv_id = body["invoice_id"]
        # Add only FREIGHT -> still missing INSURANCE!
        rf = c.post(
            f"/api/v1/supplier-invoices/{inv_id}/charges",
            json={"charge_type": "FREIGHT", "amount_fx": "100.00"},
            headers=h,
        )
        assert rf.status_code == 201
        mid = c.get(f"/api/v1/supplier-invoices/{inv_id}", headers=h).json()
        assert mid["missing_doc_flag"] is True
        assert "MISSING_DOCUMENT_SPLIT" in mid["warnings"]

        # Add INSURANCE -> split complete!
        ri = c.post(
            f"/api/v1/supplier-invoices/{inv_id}/charges",
            json={"charge_type": "INSURANCE", "amount_fx": "25.00"},
            headers=h,
        )
        assert ri.status_code == 201
        done = c.get(f"/api/v1/supplier-invoices/{inv_id}", headers=h).json()
        assert done["missing_doc_flag"] is False
        assert "MISSING_DOCUMENT_SPLIT" not in done["warnings"]
        assert Decimal(done["subtotal_goods_fx"]) == Decimal("500.00")
        assert Decimal(done["total_charges_fx"]) == Decimal("125.00")
        assert Decimal(done["computed_total_fx"]) == Decimal("625.00")


def test_swift_mismatch_blocks_creates_alert_task_override_sod_and_form4_visibility(env):
    c = env["client"]
    db = env["db"]
    sup_id = env["sup"].supplier_id
    imp_id = env["imp"].import_file_id
    h_ops = env["headers"]["ops"]
    h_fin = env["headers"]["fin"]
    h_gm = env["headers"]["gm"]
    h_admin = env["headers"]["admin"]

    _create_swift_payment(db, import_file_id=imp_id, supplier_id=sup_id, amount=8000.0)

    # Create Bank Form 4 record for this import file
    f4 = BankForm4Record(
        import_file_id=imp_id,
        import_file_code=env["imp"].import_file_code,
        bank_name="NBE Cairo",
        financing_mode="ADVANCE",
        currency="USD",
        fx_amount=8000.0,
        fx_allotment_status="TRANSFERRED",
        nafeza_transmission_status="AWAITING_BANK",
    )
    db.add(f4)
    db.commit()
    db.refresh(f4)

    # Invoice created by OPS (10,000 USD > 8,000 USD SWIFT)
    r_inv = c.post(
        "/api/v1/supplier-invoices",
        json={
            "supplier_id": sup_id,
            "import_file_id": imp_id,
            "invoice_role": "FINAL",
            "invoice_number": "INV-SWF-01",
            "currency_code": "USD",
            "lines": [{"line_no": 1, "quantity": "10", "uom_code": "PCS", "unit_price_fx": "1000"}],
        },
        headers=h_ops,
    )
    assert r_inv.status_code == 201
    inv_id = r_inv.json()["invoice_id"]

    # Approve without override -> 409, stays DRAFT, creates persistent CRITICAL alert + task
    r_app = c.post(f"/api/v1/supplier-invoices/{inv_id}/approve", headers=h_fin)
    assert r_app.status_code == 409
    detail = r_app.json()["detail"]
    assert detail["code"] == "SUPPLIER_INVOICE_EXCEEDS_SWIFT"
    notif_id = detail["alert_notification_id"]
    task_code = detail["task_code"]

    assert c.get(f"/api/v1/supplier-invoices/{inv_id}", headers=h_fin).json()["approval_status"] == "DRAFT"
    db.expire_all()
    notif = db.query(SystemNotification).filter_by(notification_id=notif_id).one()
    assert notif.severity == "CRITICAL"
    assert notif.category == "INVOICE_SWIFT_MISMATCH"
    assert notif.is_read is False
    task = db.query(SmartTask).filter_by(task_code=task_code).one()
    assert task.status == "Pending"

    # Re-attempt approve -> idempotent (no duplicate alert/task)
    r_app_again = c.post(f"/api/v1/supplier-invoices/{inv_id}/approve", headers=h_fin)
    assert r_app_again.status_code == 409
    assert db.query(SystemNotification).filter_by(category="INVOICE_SWIFT_MISMATCH", entity_id=inv_id).count() == 1
    assert db.query(SmartTask).filter_by(task_code=task_code).count() == 1

    # Non-GM / non-ADMIN (FINANCE_OFFICER, OPERATIONS_MANAGER) -> 403 on independent swift_override perm
    for bad_hdr in (h_fin, h_ops, env["headers"]["viewer"]):
        r_forbid = c.post(
            f"/api/v1/supplier-invoices/{inv_id}/swift-override",
            json={"reason": "Executive approval", "attachment_path": "/docs/exec.pdf"},
            headers=bad_hdr,
        )
        assert r_forbid.status_code == 403

    # Missing reason or attachment -> 422
    assert (
        c.post(
            f"/api/v1/supplier-invoices/{inv_id}/swift-override",
            json={"reason": "   ", "attachment_path": "/docs/exec.pdf"},
            headers=h_gm,
        ).status_code
        == 422
    )
    assert (
        c.post(
            f"/api/v1/supplier-invoices/{inv_id}/swift-override",
            json={"reason": "Valid reason", "attachment_path": ""},
            headers=h_gm,
        ).status_code
        == 422
    )

    # SoD: create invoice by GM, GM tries to override own invoice -> 403!
    r_gm_inv = c.post(
        "/api/v1/supplier-invoices",
        json={
            "supplier_id": sup_id,
            "import_file_id": imp_id,
            "invoice_role": "FINAL",
            "invoice_number": "INV-SWF-SOD",
            "currency_code": "USD",
            "lines": [{"line_no": 1, "quantity": "9", "uom_code": "PCS", "unit_price_fx": "1000"}],
        },
        headers=h_gm,
    )
    assert r_gm_inv.status_code == 201
    r_sod = c.post(
        f"/api/v1/supplier-invoices/{r_gm_inv.json()['invoice_id']}/swift-override",
        json={"reason": "Self override", "attachment_path": "/docs/self.pdf"},
        headers=h_gm,
    )
    assert r_sod.status_code == 403
    assert r_sod.json()["detail"]["code"] == "SUPPLIER_INVOICE_OVERRIDE_SOD_VIOLATION"

    # Valid executive override by GM on OPS's invoice
    r_ovr = c.post(
        f"/api/v1/supplier-invoices/{inv_id}/swift-override",
        json={"reason": "GM authorized prior to balance wire", "attachment_path": "/docs/gm_approval.pdf"},
        headers=h_gm,
    )
    assert r_ovr.status_code == 201, r_ovr.text
    assert r_ovr.json()["alert_notification_id"] == notif_id
    assert r_ovr.json()["approved_by"] == "s2_gm"
    assert r_ovr.json()["invoice_created_by"] == "s2_ops"

    # Alert MUST stay persistent (unread/active!)
    db.expire_all()
    notif_after = db.query(SystemNotification).filter_by(notification_id=notif_id).one()
    assert notif_after.is_read is False

    # Now approve succeeds!
    r_app_ok = c.post(f"/api/v1/supplier-invoices/{inv_id}/approve", headers=h_fin)
    assert r_app_ok.status_code == 200
    assert r_app_ok.json()["approval_status"] == "APPROVED"

    # Form 4 GET detail & list expose active executive override!
    r_f4 = c.get(f"/api/v1/bank-form4/{f4.form4_id}", headers=h_admin)
    assert r_f4.status_code == 200, r_f4.text
    excs = r_f4.json()["supplier_invoice_swift_exceptions"]
    assert len(excs) == 1
    assert excs[0]["invoice_number"] == "INV-SWF-01"
    assert excs[0]["approved_by"] == "s2_gm"
    assert excs[0]["alert_notification_id"] == notif_id


def test_proforma_increase_and_shortfall_rules(env):
    c = env["client"]
    db = env["db"]
    sup_id = env["sup"].supplier_id
    imp_id = env["imp"].import_file_id
    h_ops = env["headers"]["ops"]
    h_fin = env["headers"]["fin"]

    _create_swift_payment(db, import_file_id=imp_id, supplier_id=sup_id, amount=20000.0)

    pi = c.post(
        "/api/v1/supplier-invoices",
        json={
            "supplier_id": sup_id,
            "import_file_id": imp_id,
            "invoice_role": "PROFORMA",
            "invoice_number": "PI-VAR-1",
            "currency_code": "USD",
            "lines": [{"line_no": 1, "quantity": "10", "uom_code": "PCS", "unit_price_fx": "1000"}],
        },
        headers=h_ops,
    ).json()
    pi_id = pi["invoice_id"]

    # Increase over Proforma (11,000 > 10,000) blocked without procurement_request_ref + correspondence_attachment_path
    inv_inc = c.post(
        "/api/v1/supplier-invoices",
        json={
            "supplier_id": sup_id,
            "import_file_id": imp_id,
            "invoice_role": "FINAL",
            "invoice_number": "INV-INC-1",
            "parent_proforma_invoice_id": pi_id,
            "currency_code": "USD",
            "lines": [{"line_no": 1, "quantity": "11", "uom_code": "PCS", "unit_price_fx": "1000"}],
        },
        headers=h_ops,
    ).json()
    r_inc_block = c.post(f"/api/v1/supplier-invoices/{inv_inc['invoice_id']}/approve", headers=h_fin)
    assert r_inc_block.status_code == 409
    assert r_inc_block.json()["detail"]["code"] == "SUPPLIER_INVOICE_PROFORMA_INCREASE_DOCS_REQUIRED"

    # Provide both docs -> passes!
    c.put(
        f"/api/v1/supplier-invoices/{inv_inc['invoice_id']}",
        json={
            "procurement_request_ref": "PR-2026-99",
            "correspondence_attachment_path": "/docs/supplier_email.pdf",
        },
        headers=h_ops,
    )
    assert c.post(f"/api/v1/supplier-invoices/{inv_inc['invoice_id']}/approve", headers=h_fin).status_code == 200

    # Shortfall vs Proforma (7,000 < 10,000) with REFUND -> blocked without reason + resolution
    inv_sf_ref = c.post(
        "/api/v1/supplier-invoices",
        json={
            "supplier_id": sup_id,
            "import_file_id": imp_id,
            "invoice_role": "FINAL",
            "invoice_number": "INV-SF-REF",
            "parent_proforma_invoice_id": pi_id,
            "currency_code": "USD",
            "lines": [{"line_no": 1, "quantity": "7", "uom_code": "PCS", "unit_price_fx": "1000"}],
        },
        headers=h_ops,
    ).json()
    r_sf_block = c.post(f"/api/v1/supplier-invoices/{inv_sf_ref['invoice_id']}/approve", headers=h_fin)
    assert r_sf_block.status_code == 409
    assert r_sf_block.json()["detail"]["code"] == "SUPPLIER_INVOICE_SHORTFALL_RESOLUTION_REQUIRED"

    c.put(
        f"/api/v1/supplier-invoices/{inv_sf_ref['invoice_id']}",
        json={
            "variance_reason_notes": "Supplier short-shipped 3 units, refund agreed",
            "shortfall_resolution_type": "REFUND",
        },
        headers=h_ops,
    )
    r_sf_ok = c.post(f"/api/v1/supplier-invoices/{inv_sf_ref['invoice_id']}/approve", headers=h_fin)
    assert r_sf_ok.status_code == 200, r_sf_ok.text
    ref_code = r_sf_ok.json()["created_refund_code"]
    assert ref_code == f"REF-INV-{inv_sf_ref['invoice_id']}"
    refund_row = db.query(SupplierRefund).filter_by(refund_code=ref_code).one()
    assert refund_row.status == "DUE"
    assert refund_row.amount == pytest.approx(3000.0)

    # Shortfall with SECOND_SHIPMENT -> spawn draft linked to SAME parent_proforma_invoice_id!
    inv_sf_2 = c.post(
        "/api/v1/supplier-invoices",
        json={
            "supplier_id": sup_id,
            "import_file_id": imp_id,
            "invoice_role": "FINAL",
            "invoice_number": "INV-SF-2ND",
            "parent_proforma_invoice_id": pi_id,
            "currency_code": "USD",
            "variance_reason_notes": "Remaining 3 units in second shipment",
            "shortfall_resolution_type": "SECOND_SHIPMENT",
            "lines": [{"line_no": 1, "quantity": "7", "uom_code": "PCS", "unit_price_fx": "1000"}],
        },
        headers=h_ops,
    ).json()
    r_spawn = c.post(
        f"/api/v1/supplier-invoices/{inv_sf_2['invoice_id']}/spawn-shortfall-shipment",
        json={
            "invoice_number": "INV-SF-2ND-B",
            "lines": [{"line_no": 1, "quantity": "3", "uom_code": "PCS", "unit_price_fx": "1000"}],
        },
        headers=h_ops,
    )
    assert r_spawn.status_code == 201, r_spawn.text
    assert r_spawn.json()["parent_proforma_invoice_id"] == pi_id
    assert r_spawn.json()["approval_status"] == "DRAFT"


def test_open_balances_aging_buckets_and_legacy_backfill_dry_run_and_null_rejection(env):
    c = env["client"]
    db = env["db"]
    sup_id = env["sup"].supplier_id
    h_ops = env["headers"]["ops"]
    h_view = env["headers"]["viewer"]

    today = date.today()
    for idx, (inv_no, age_days, expected_bucket) in enumerate(
        [
            ("INV-AGE-0", 10, "0_30"),
            ("INV-AGE-1", 45, "31_60"),
            ("INV-AGE-2", 75, "61_90"),
            ("INV-AGE-3", 120, "90_PLUS"),
        ]
    ):
        r = c.post(
            "/api/v1/supplier-invoices",
            json={
                "supplier_id": sup_id,
                "invoice_role": "COMMERCIAL",
                "invoice_number": inv_no,
                "invoice_date": (today - timedelta(days=age_days)).isoformat(),
                "currency_code": "USD",
                "lines": [{"line_no": 1, "quantity": "1", "uom_code": "PCS", "unit_price_fx": str(100 * (idx + 1))}],
            },
            headers=h_ops,
        )
        assert r.status_code == 201

    aging = c.get(
        "/api/v1/supplier-invoices/open-balances-aging",
        params={"as_of_date": today.isoformat()},
        headers=h_view,
    )
    assert aging.status_code == 200, aging.text
    data = aging.json()
    assert data["bucket_counts"] == {"0_30": 1, "31_60": 1, "61_90": 1, "90_PLUS": 1}
    by_no = {it["invoice_number"]: it for it in data["items"]}
    assert by_no["INV-AGE-0"]["bucket"] == "0_30"
    assert by_no["INV-AGE-1"]["bucket"] == "31_60"
    assert by_no["INV-AGE-2"]["bucket"] == "61_90"
    assert by_no["INV-AGE-3"]["bucket"] == "90_PLUS"

    # Explicit JSON null on NOT NULL PUT fields returns 422
    sample_id = data["items"][0]["invoice_id"]
    for field in ("invoice_role", "invoice_number", "currency_code", "data_completeness"):
        r_null = c.put(
            f"/api/v1/supplier-invoices/{sample_id}",
            json={field: None},
            headers=h_ops,
        )
        assert r_null.status_code == 422, f"{field}: {r_null.text}"

    # Allocation CRUD against po_line_items.item_id
    inv_row = c.get(f"/api/v1/supplier-invoices/{sample_id}", headers=h_ops).json()
    inv_line_id = inv_row["lines"][0]["invoice_line_id"]
    r_alloc = c.post(
        "/api/v1/supplier-invoices/allocations",
        json={
            "po_id": env["po"].po_id,
            "po_line_item_id": env["po_line"].item_id,
            "invoice_line_id": inv_line_id,
            "allocated_qty": "1.0000",
            "allocated_uom_code": "PCS",
        },
        headers=h_ops,
    )
    assert r_alloc.status_code == 201, r_alloc.text

    # Legacy backfill dry-run is strictly read-only
    count_before = db.query(SupplierInvoice).count()
    r_dry = c.get("/api/v1/supplier-invoices/legacy-backfill/dry-run", headers=h_view)
    assert r_dry.status_code == 200, r_dry.text
    dry = r_dry.json()
    assert dry["read_only"] is True
    assert dry["classification_counts"]["CANDIDATE_HEADER_ONLY"] == 1
    assert dry["classification_counts"]["DUPLICATE_SUSPECT"] == 1
    assert dry["classification_counts"]["PROFORMA_SUSPECT"] == 1
    assert dry["classification_counts"]["DATE_KEY_CONFLICT"] == 1
    assert db.query(SupplierInvoice).count() == count_before


def test_alembic_roundtrip_and_db_constraints(tmp_path: Path):
    db_file = tmp_path / "alembic_s2.db"
    engine = create_engine(f"sqlite:///{db_file.as_posix()}")
    Base.metadata.create_all(bind=engine)
    # Insert existing supplier row via ORM so all NOT NULL defaults are populated
    _SL = sessionmaker(bind=engine)
    with _SL() as s_init:
        s_init.add(
            Supplier(
                supplier_code="SUP-RT",
                company_name="Roundtrip Sup",
                supplier_type="MANUFACTURER",
                registration_type="FACTORY",
                foreign_exporter_id="EXP-RT",
                foreign_exporter_country="Germany",
                foreign_exporter_country_code="DE",
                address="Addr",
            )
        )
        s_init.commit()

    # Stamp at PREV_REV and drop only Stage 2 tables to simulate real upgrade from PR-1A
    with engine.begin() as conn:
        for tbl in (
            "supplier_invoice_swift_exceptions",
            "po_line_invoice_allocations",
            "supplier_invoice_charges",
            "supplier_invoice_lines",
            "supplier_invoices",
        ):
            conn.execute(text(f"DROP TABLE IF EXISTS {tbl}"))
        conn.execute(text("CREATE TABLE IF NOT EXISTS alembic_version (version_num VARCHAR(32) NOT NULL)"))
        conn.execute(text("DELETE FROM alembic_version"))
        conn.execute(text(f"INSERT INTO alembic_version (version_num) VALUES ('{PREV_REV}')"))

    cfg = migration_runner.build_alembic_config()
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_file.as_posix()}")
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        # upgrade -> downgrade -> upgrade
        command.upgrade(cfg, NEW_REV)
        insp = inspect(conn)
        for tbl in (
            "supplier_invoices",
            "supplier_invoice_lines",
            "supplier_invoice_charges",
            "po_line_invoice_allocations",
            "supplier_invoice_swift_exceptions",
        ):
            assert tbl in insp.get_table_names()

        # Verify DB CHECK constraint on SoD (approved_by <> invoice_created_by)
        sup_id = conn.execute(text("SELECT supplier_id FROM suppliers WHERE supplier_code='SUP-RT'")).scalar_one()
        conn.execute(
            text(
                "INSERT INTO supplier_invoices (supplier_id, invoice_role, invoice_number, normalized_invoice_number, "
                "currency_code, created_at, updated_at) VALUES (:sid, 'FINAL', 'INV-RT', 'INV-RT', 'USD', '2026-01-01', '2026-01-01')"
            ),
            {"sid": sup_id},
        )
        inv_id = conn.execute(text("SELECT invoice_id FROM supplier_invoices WHERE invoice_number='INV-RT'")).scalar_one()
        with pytest.raises(IntegrityError):
            conn.execute(
                text(
                    "INSERT INTO supplier_invoice_swift_exceptions (invoice_id, invoice_amount_fx, swift_amount_fx, "
                    "difference_fx, currency_code, reason, attachment_path, invoice_created_by, approved_by, "
                    "approved_at, created_at, updated_at) VALUES (:iid, 100, 50, 50, 'USD', 'r', '/p', 'same', 'same', '2026-01-01', '2026-01-01', '2026-01-01')"
                ),
                {"iid": inv_id},
            )

        command.downgrade(cfg, PREV_REV)
        insp_down = inspect(conn)
        assert "supplier_invoices" not in insp_down.get_table_names()
        # Existing supplier row preserved!
        assert conn.execute(text("SELECT COUNT(*) FROM suppliers WHERE supplier_code='SUP-RT'")).scalar_one() == 1

        command.upgrade(cfg, NEW_REV)
        insp_up2 = inspect(conn)
        assert "supplier_invoices" in insp_up2.get_table_names()
        assert conn.execute(text("SELECT COUNT(*) FROM suppliers WHERE supplier_code='SUP-RT'")).scalar_one() == 1
    engine.dispose()


# ── Regression tests for Reviewer findings (HIGH-1..3, MEDIUM-4..8, LOW-9/11/13) ──


def test_swift_override_stale_after_amount_currency_file_or_swift_change(env):
    c = env["client"]
    db = env["db"]
    sup_id = env["sup"].supplier_id
    imp_id = env["imp"].import_file_id
    h_ops = env["headers"]["ops"]
    h_fin = env["headers"]["fin"]
    h_gm = env["headers"]["gm"]
    h_admin = env["headers"]["admin"]

    imp2 = ImportFile(
        import_file_code=f"IMP-S2-B-{uuid.uuid4().hex[:6].upper()}",
        company_name="Sorour Import Co",
        supplier_id=sup_id,
        supplier_name=env["sup"].company_name,
    )
    db.add(imp2)
    db.commit()
    db.refresh(imp2)

    _create_swift_payment(db, import_file_id=imp_id, supplier_id=sup_id, amount=5000.0)

    # Create FINAL invoice (8,000 > 5,000 SWIFT)
    r_inv = c.post(
        "/api/v1/supplier-invoices",
        json={
            "supplier_id": sup_id,
            "import_file_id": imp_id,
            "invoice_role": "FINAL",
            "invoice_number": "INV-OVR-SCOPE",
            "currency_code": "USD",
            "lines": [{"line_no": 1, "quantity": "8", "uom_code": "PCS", "unit_price_fx": "1000"}],
        },
        headers=h_ops,
    )
    assert r_inv.status_code == 201, r_inv.text
    inv_id = r_inv.json()["invoice_id"]
    ver_initial = r_inv.json()["version"]

    # ADMIN (non-creator) can grant executive override
    r_ovr = c.post(
        f"/api/v1/supplier-invoices/{inv_id}/swift-override",
        json={"reason": "Admin authorized pending wire", "attachment_path": "/docs/admin_ovr.pdf"},
        headers=h_admin,
    )
    assert r_ovr.status_code == 201, r_ovr.text
    assert r_ovr.json()["approved_by"] == "s2_admin"
    assert c.get(f"/api/v1/supplier-invoices/{inv_id}", headers=h_fin).json()["version"] > ver_initial

    # Aging report keeps alert_persistent=True even with an active override
    aging = c.get("/api/v1/supplier-invoices/open-balances-aging", headers=env["headers"]["viewer"]).json()
    ag_item = next(it for it in aging["items"] if it["invoice_id"] == inv_id)
    assert ag_item["has_active_override"] is True
    assert ag_item["alert_persistent"] is True

    # 1) Inflating invoice total after override invalidates override -> 409 SUPPLIER_INVOICE_EXCEEDS_SWIFT
    r_add = c.post(
        f"/api/v1/supplier-invoices/{inv_id}/lines",
        json={"line_no": 2, "quantity": "1", "uom_code": "PCS", "unit_price_fx": "500"},
        headers=h_ops,
    )
    assert r_add.status_code == 201
    line2_id = r_add.json()["invoice_line_id"]
    r_inf = c.post(f"/api/v1/supplier-invoices/{inv_id}/approve", headers=h_fin)
    assert r_inf.status_code == 409
    assert r_inf.json()["detail"]["code"] == "SUPPLIER_INVOICE_EXCEEDS_SWIFT"
    assert c.get(f"/api/v1/supplier-invoices/{inv_id}", headers=h_fin).json()["approval_status"] == "DRAFT"

    # Revert line 2 so total is back to 8,000
    assert c.delete(f"/api/v1/supplier-invoices/lines/{line2_id}", headers=h_ops).status_code == 200

    # 2) Changing currency via PUT on invoice with lines/override is blocked (409)
    r_ccy_put = c.put(
        f"/api/v1/supplier-invoices/{inv_id}",
        json={"currency_code": "EUR"},
        headers=h_ops,
    )
    assert r_ccy_put.status_code == 409
    # Matching currency via PUT is allowed
    assert (
        c.put(f"/api/v1/supplier-invoices/{inv_id}", json={"currency_code": "USD"}, headers=h_ops).status_code
        == 200
    )

    # Even if currency drifted out-of-band (DB), approve treats override as stale -> 409 SUPPLIER_INVOICE_EXCEEDS_SWIFT
    db.execute(text("UPDATE supplier_invoices SET currency_code='EUR' WHERE invoice_id=:id"), {"id": inv_id})
    db.commit()
    r_ccy_stale = c.post(f"/api/v1/supplier-invoices/{inv_id}/approve", headers=h_fin)
    assert r_ccy_stale.status_code == 409
    assert r_ccy_stale.json()["detail"]["code"] == "SUPPLIER_INVOICE_EXCEEDS_SWIFT"
    db.execute(text("UPDATE supplier_invoices SET currency_code='USD' WHERE invoice_id=:id"), {"id": inv_id})
    db.commit()

    # 3) Changing import_file_id after override invalidates override -> 409 SUPPLIER_INVOICE_EXCEEDS_SWIFT
    assert (
        c.put(
            f"/api/v1/supplier-invoices/{inv_id}",
            json={"import_file_id": imp2.import_file_id},
            headers=h_ops,
        ).status_code
        == 200
    )
    r_file_stale = c.post(f"/api/v1/supplier-invoices/{inv_id}/approve", headers=h_fin)
    assert r_file_stale.status_code == 409
    assert r_file_stale.json()["detail"]["code"] == "SUPPLIER_INVOICE_EXCEEDS_SWIFT"

    # Restore import_file_id back to imp_id
    assert (
        c.put(f"/api/v1/supplier-invoices/{inv_id}", json={"import_file_id": imp_id}, headers=h_ops).status_code
        == 200
    )

    # 4) Changing swift_total (adding another SWIFT payment so total=6,000, still < 8,000) invalidates override
    _create_swift_payment(db, import_file_id=imp_id, supplier_id=sup_id, amount=1000.0)
    r_swift_stale = c.post(f"/api/v1/supplier-invoices/{inv_id}/approve", headers=h_fin)
    assert r_swift_stale.status_code == 409
    assert r_swift_stale.json()["detail"]["code"] == "SUPPLIER_INVOICE_EXCEEDS_SWIFT"

    # Re-grant override with GM matching current (8,000 vs 6,000) -> approve succeeds!
    r_ovr2 = c.post(
        f"/api/v1/supplier-invoices/{inv_id}/swift-override",
        json={"reason": "GM re-approved updated SWIFT gap", "attachment_path": "/docs/gm_ovr2.pdf"},
        headers=h_gm,
    )
    assert r_ovr2.status_code == 201
    r_ok = c.post(f"/api/v1/supplier-invoices/{inv_id}/approve", headers=h_fin)
    assert r_ok.status_code == 200, r_ok.text
    assert r_ok.json()["approval_status"] == "APPROVED"


def test_proforma_currency_supplier_mismatch_and_self_ref_guards(env):
    c = env["client"]
    db = env["db"]
    sup1 = env["sup"]
    h_ops = env["headers"]["ops"]
    h_fin = env["headers"]["fin"]

    uid = uuid.uuid4().hex[:6].upper()
    sup2 = Supplier(
        supplier_code=f"SUP2-{uid}",
        company_name="Other Supplier",
        supplier_type="MANUFACTURER",
        registration_type="FACTORY",
        foreign_exporter_id=f"EXP2-{uid}",
        foreign_exporter_country="Italy",
        foreign_exporter_country_code="IT",
        address="Milan",
    )
    db.add(sup2)
    db.commit()
    db.refresh(sup2)

    pi = c.post(
        "/api/v1/supplier-invoices",
        json={
            "supplier_id": sup1.supplier_id,
            "invoice_role": "PROFORMA",
            "invoice_number": "PI-MATCH-1",
            "currency_code": "USD",
            "lines": [{"line_no": 1, "quantity": "5", "uom_code": "PCS", "unit_price_fx": "100"}],
        },
        headers=h_ops,
    ).json()
    pi_id = pi["invoice_id"]

    # Currency mismatch on create
    r_ccy = c.post(
        "/api/v1/supplier-invoices",
        json={
            "supplier_id": sup1.supplier_id,
            "invoice_role": "FINAL",
            "invoice_number": "INV-CCY-MIS",
            "parent_proforma_invoice_id": pi_id,
            "currency_code": "EUR",
        },
        headers=h_ops,
    )
    assert r_ccy.status_code == 422
    assert r_ccy.json()["detail"]["code"] == "SUPPLIER_INVOICE_PROFORMA_REF_INVALID"

    # Supplier mismatch on create
    r_sup = c.post(
        "/api/v1/supplier-invoices",
        json={
            "supplier_id": sup2.supplier_id,
            "invoice_role": "FINAL",
            "invoice_number": "INV-SUP-MIS",
            "parent_proforma_invoice_id": pi_id,
            "currency_code": "USD",
        },
        headers=h_ops,
    )
    assert r_sup.status_code == 422
    assert r_sup.json()["detail"]["code"] == "SUPPLIER_INVOICE_PROFORMA_REF_INVALID"

    # Self-reference on update (LOW-13)
    r_self = c.put(
        f"/api/v1/supplier-invoices/{pi_id}",
        json={"parent_proforma_invoice_id": pi_id},
        headers=h_ops,
    )
    assert r_self.status_code == 422
    assert r_self.json()["detail"]["code"] == "SUPPLIER_INVOICE_PROFORMA_REF_INVALID"

    # Header-only EUR invoice cannot be linked to USD proforma via PUT
    eur_inv = c.post(
        "/api/v1/supplier-invoices",
        json={
            "supplier_id": sup1.supplier_id,
            "invoice_role": "COMMERCIAL",
            "invoice_number": "INV-EUR-HDR",
            "currency_code": "EUR",
        },
        headers=h_ops,
    ).json()
    r_link_bad = c.put(
        f"/api/v1/supplier-invoices/{eur_inv['invoice_id']}",
        json={"parent_proforma_invoice_id": pi_id},
        headers=h_ops,
    )
    assert r_link_bad.status_code == 422
    assert r_link_bad.json()["detail"]["code"] == "SUPPLIER_INVOICE_PROFORMA_REF_INVALID"

    # Header-only USD invoice linked to USD proforma cannot switch currency to EUR via PUT
    usd_inv = c.post(
        "/api/v1/supplier-invoices",
        json={
            "supplier_id": sup1.supplier_id,
            "invoice_role": "COMMERCIAL",
            "invoice_number": "INV-USD-HDR",
            "parent_proforma_invoice_id": pi_id,
            "currency_code": "USD",
        },
        headers=h_ops,
    ).json()
    r_ccy_upd = c.put(
        f"/api/v1/supplier-invoices/{usd_inv['invoice_id']}",
        json={"currency_code": "EUR"},
        headers=h_ops,
    )
    assert r_ccy_upd.status_code == 422
    assert r_ccy_upd.json()["detail"]["code"] == "SUPPLIER_INVOICE_PROFORMA_REF_INVALID"

    # Defensive check inside approve_invoice() when proforma currency mismatches (out-of-band DB edit)
    db.execute(
        text("UPDATE supplier_invoices SET currency_code='GBP' WHERE invoice_id=:id"),
        {"id": usd_inv["invoice_id"]},
    )
    db.commit()
    r_app_mis = c.post(f"/api/v1/supplier-invoices/{usd_inv['invoice_id']}/approve", headers=h_fin)
    assert r_app_mis.status_code == 422
    assert r_app_mis.json()["detail"]["code"] == "SUPPLIER_INVOICE_PROFORMA_REF_INVALID"


def test_negative_amounts_zero_split_and_incoterm_put_update(env):
    c = env["client"]
    sup_id = env["sup"].supplier_id
    h_ops = env["headers"]["ops"]

    # Negative line_total_fx rejected (422)
    assert (
        c.post(
            "/api/v1/supplier-invoices",
            json={
                "supplier_id": sup_id,
                "invoice_role": "COMMERCIAL",
                "invoice_number": "INV-NEG-LN",
                "currency_code": "USD",
                "lines": [{"line_no": 1, "quantity": "1", "uom_code": "PCS", "line_total_fx": "-10.00"}],
            },
            headers=h_ops,
        ).status_code
        == 422
    )

    # GOODS with quantity=0 rejected (422)
    assert (
        c.post(
            "/api/v1/supplier-invoices",
            json={
                "supplier_id": sup_id,
                "invoice_role": "COMMERCIAL",
                "invoice_number": "INV-ZERO-GOODS",
                "currency_code": "USD",
                "lines": [{"line_no": 1, "line_kind": "GOODS", "quantity": "0", "uom_code": "PCS", "unit_price_fx": "10"}],
            },
            headers=h_ops,
        ).status_code
        == 422
    )

    # Negative charge amount_fx rejected (422)
    assert (
        c.post(
            "/api/v1/supplier-invoices",
            json={
                "supplier_id": sup_id,
                "invoice_role": "COMMERCIAL",
                "invoice_number": "INV-NEG-CH",
                "currency_code": "USD",
                "charges": [{"charge_type": "FREIGHT", "amount_fx": "-5.00"}],
            },
            headers=h_ops,
        ).status_code
        == 422
    )

    # FREE_OF_CHARGE with quantity=0 allowed, start as FOB then PUT incoterm_code -> CIF
    r = c.post(
        "/api/v1/supplier-invoices",
        json={
            "supplier_id": sup_id,
            "invoice_role": "COMMERCIAL",
            "invoice_number": "INV-SPLIT-ZERO",
            "currency_code": "USD",
            "incoterm_code": "FOB",
            "lines": [
                {"line_no": 1, "line_kind": "FREE_OF_CHARGE", "is_free_of_charge": True, "quantity": "0", "uom_code": "PCS"},
            ],
        },
        headers=h_ops,
    )
    assert r.status_code == 201, r.text
    assert r.json()["missing_doc_flag"] is False
    inv_id = r.json()["invoice_id"]

    # Switch incoterm FOB -> CIF via PUT -> missing_doc_flag becomes True immediately!
    r_put = c.put(f"/api/v1/supplier-invoices/{inv_id}", json={"incoterm_code": "CIF"}, headers=h_ops)
    assert r_put.status_code == 200
    assert r_put.json()["missing_doc_flag"] is True
    assert "MISSING_DOCUMENT_SPLIT" in r_put.json()["warnings"]

    # Zero FREIGHT and zero INSURANCE MUST keep missing_doc_flag = True!
    assert (
        c.post(
            f"/api/v1/supplier-invoices/{inv_id}/charges",
            json={"charge_type": "FREIGHT", "amount_fx": "0.00"},
            headers=h_ops,
        ).status_code
        == 201
    )
    assert (
        c.post(
            f"/api/v1/supplier-invoices/{inv_id}/charges",
            json={"charge_type": "INSURANCE", "amount_fx": "0.00"},
            headers=h_ops,
        ).status_code
        == 201
    )
    after_zero = c.get(f"/api/v1/supplier-invoices/{inv_id}", headers=h_ops).json()
    assert after_zero["missing_doc_flag"] is True
    assert "MISSING_DOCUMENT_SPLIT" in after_zero["warnings"]

    # Negative charge on PUT rejected (422)
    ch_id = after_zero["charges"][0]["charge_id"]
    assert (
        c.put(f"/api/v1/supplier-invoices/charges/{ch_id}", json={"amount_fx": "-1.00"}, headers=h_ops).status_code
        == 422
    )
    # Updating both to positive satisfies split!
    assert (
        c.put(f"/api/v1/supplier-invoices/charges/{ch_id}", json={"amount_fx": "100.00"}, headers=h_ops).status_code
        == 200
    )
    ch2_id = after_zero["charges"][1]["charge_id"]
    assert (
        c.put(f"/api/v1/supplier-invoices/charges/{ch2_id}", json={"amount_fx": "20.00"}, headers=h_ops).status_code
        == 200
    )
    assert c.get(f"/api/v1/supplier-invoices/{inv_id}", headers=h_ops).json()["missing_doc_flag"] is False


def test_lifecycle_guards_allocations_concurrency_nulls_and_refund_guard(env):
    c = env["client"]
    db = env["db"]
    sup_id = env["sup"].supplier_id
    imp_id = env["imp"].import_file_id
    h_ops = env["headers"]["ops"]
    h_fin = env["headers"]["fin"]
    h_gm = env["headers"]["gm"]

    _create_swift_payment(db, import_file_id=imp_id, supplier_id=sup_id, amount=20000.0)

    # Create DRAFT invoice with 2 lines and 1 charge
    r = c.post(
        "/api/v1/supplier-invoices",
        json={
            "supplier_id": sup_id,
            "import_file_id": imp_id,
            "invoice_role": "COMMERCIAL",
            "invoice_number": "INV-LIFE-1",
            "currency_code": "USD",
            "lines": [
                {"line_no": 1, "quantity": "2", "uom_code": "PCS", "unit_price_fx": "100"},
                {"line_no": 2, "quantity": "3", "uom_code": "PCS", "unit_price_fx": "100"},
            ],
            "charges": [{"charge_type": "PACKING", "amount_fx": "10.00"}],
        },
        headers=h_ops,
    )
    assert r.status_code == 201
    inv_data = r.json()
    inv_id = inv_data["invoice_id"]
    v0 = inv_data["version"]
    ln1_id = inv_data["lines"][0]["invoice_line_id"]
    ln2_id = inv_data["lines"][1]["invoice_line_id"]
    ch_id = inv_data["charges"][0]["charge_id"]

    # Explicit JSON null rejected on line, charge, allocation PUT endpoints (422)
    assert (
        c.put(f"/api/v1/supplier-invoices/lines/{ln1_id}", json={"quantity": None}, headers=h_ops).status_code == 422
    )
    assert (
        c.put(f"/api/v1/supplier-invoices/charges/{ch_id}", json={"amount_fx": None}, headers=h_ops).status_code == 422
    )

    # Duplicate line_no on update_line -> 409 SUPPLIER_INVOICE_LINE_DUPLICATE_NO
    r_dup_ln = c.put(f"/api/v1/supplier-invoices/lines/{ln2_id}", json={"line_no": 1}, headers=h_ops)
    assert r_dup_ln.status_code == 409
    assert r_dup_ln.json()["detail"]["code"] == "SUPPLIER_INVOICE_LINE_DUPLICATE_NO"

    # Line update bumps inv.version -> stale expected_version on PUT returns 409
    assert c.put(f"/api/v1/supplier-invoices/lines/{ln1_id}", json={"quantity": "4"}, headers=h_ops).status_code == 200
    r_stale = c.put(
        f"/api/v1/supplier-invoices/{inv_id}",
        json={"variance_reason_notes": "stale", "expected_version": v0},
        headers=h_ops,
    )
    assert r_stale.status_code == 409

    # Create allocation (also bumps inv.version)
    v_before_alloc = c.get(f"/api/v1/supplier-invoices/{inv_id}", headers=h_ops).json()["version"]
    r_alloc = c.post(
        "/api/v1/supplier-invoices/allocations",
        json={
            "po_id": env["po"].po_id,
            "po_line_item_id": env["po_line"].item_id,
            "invoice_line_id": ln1_id,
            "allocated_qty": "2.0000",
            "allocated_uom_code": "PCS",
        },
        headers=h_ops,
    )
    assert r_alloc.status_code == 201, r_alloc.text
    alloc_id = r_alloc.json()["allocation_id"]
    assert c.get(f"/api/v1/supplier-invoices/{inv_id}", headers=h_ops).json()["version"] > v_before_alloc
    assert (
        c.put(
            f"/api/v1/supplier-invoices/allocations/{alloc_id}",
            json={"allocated_qty": None},
            headers=h_ops,
        ).status_code
        == 422
    )

    # Case-insensitive SoD check on swift-override (LOW-11)
    db.execute(text("UPDATE supplier_invoices SET created_by='S2_GM' WHERE invoice_id=:id"), {"id": inv_id})
    db.commit()
    r_sod_ci = c.post(
        f"/api/v1/supplier-invoices/{inv_id}/swift-override",
        json={"reason": "case check", "attachment_path": "/docs/a.pdf"},
        headers=h_gm,
    )
    assert r_sod_ci.status_code == 403
    assert r_sod_ci.json()["detail"]["code"] == "SUPPLIER_INVOICE_OVERRIDE_SOD_VIOLATION"
    db.execute(text("UPDATE supplier_invoices SET created_by='s2_ops' WHERE invoice_id=:id"), {"id": inv_id})
    db.commit()

    # Approve invoice -> locked! Lines, charges, allocations, override all rejected with 409!
    assert c.post(f"/api/v1/supplier-invoices/{inv_id}/approve", headers=h_fin).status_code == 200
    for resp in (
        c.post(
            f"/api/v1/supplier-invoices/{inv_id}/lines",
            json={"line_no": 9, "quantity": "1", "uom_code": "PCS"},
            headers=h_ops,
        ),
        c.put(f"/api/v1/supplier-invoices/lines/{ln1_id}", json={"quantity": "5"}, headers=h_ops),
        c.delete(f"/api/v1/supplier-invoices/lines/{ln1_id}", headers=h_ops),
        c.post(
            f"/api/v1/supplier-invoices/{inv_id}/charges",
            json={"charge_type": "OTHER", "amount_fx": "5.00"},
            headers=h_ops,
        ),
        c.put(f"/api/v1/supplier-invoices/charges/{ch_id}", json={"amount_fx": "20.00"}, headers=h_ops),
        c.delete(f"/api/v1/supplier-invoices/charges/{ch_id}", headers=h_ops),
        c.post(
            "/api/v1/supplier-invoices/allocations",
            json={
                "po_id": env["po"].po_id,
                "po_line_item_id": env["po_line"].item_id,
                "invoice_line_id": ln2_id,
                "allocated_qty": "1.0000",
                "allocated_uom_code": "PCS",
            },
            headers=h_ops,
        ),
        c.put(
            f"/api/v1/supplier-invoices/allocations/{alloc_id}",
            json={"allocated_qty": "1.0000"},
            headers=h_ops,
        ),
        c.delete(f"/api/v1/supplier-invoices/allocations/{alloc_id}", headers=h_ops),
        c.post(
            f"/api/v1/supplier-invoices/{inv_id}/swift-override",
            json={"reason": "after approve", "attachment_path": "/docs/a.pdf"},
            headers=h_gm,
        ),
    ):
        assert resp.status_code == 409, f"Expected 409, got {resp.status_code}: {resp.text}"

    # Revise invoice -> old becomes SUPERSEDED -> cannot soft-delete SUPERSEDED (409)!
    r_rev = c.post(f"/api/v1/supplier-invoices/{inv_id}/revise", json={}, headers=h_ops)
    assert r_rev.status_code == 201
    assert c.delete(f"/api/v1/supplier-invoices/{inv_id}", headers=h_ops).status_code == 409
    assert (
        c.post(
            f"/api/v1/supplier-invoices/{inv_id}/lines",
            json={"line_no": 10, "quantity": "1", "uom_code": "PCS"},
            headers=h_ops,
        ).status_code
        == 409
    )

    # CANCELLED invoice rejects soft-delete, line mutation, and swift-override
    r_can = c.post(
        "/api/v1/supplier-invoices",
        json={
            "supplier_id": sup_id,
            "invoice_role": "COMMERCIAL",
            "invoice_number": "INV-CANCEL-1",
            "currency_code": "USD",
            "lines": [{"line_no": 1, "quantity": "1", "uom_code": "PCS", "unit_price_fx": "50"}],
        },
        headers=h_ops,
    ).json()
    can_id = r_can["invoice_id"]
    can_ln_id = r_can["lines"][0]["invoice_line_id"]
    db.execute(text("UPDATE supplier_invoices SET approval_status='CANCELLED' WHERE invoice_id=:id"), {"id": can_id})
    db.commit()
    assert c.delete(f"/api/v1/supplier-invoices/{can_id}", headers=h_ops).status_code == 409
    assert c.put(f"/api/v1/supplier-invoices/lines/{can_ln_id}", json={"quantity": "2"}, headers=h_ops).status_code == 409
    assert (
        c.post(
            f"/api/v1/supplier-invoices/{can_id}/swift-override",
            json={"reason": "cancelled", "attachment_path": "/docs/a.pdf"},
            headers=h_gm,
        ).status_code
        == 409
    )

    # PROFORMA rejects swift-override (409)
    pi = c.post(
        "/api/v1/supplier-invoices",
        json={
            "supplier_id": sup_id,
            "invoice_role": "PROFORMA",
            "invoice_number": "PI-NO-OVR",
            "currency_code": "USD",
            "lines": [{"line_no": 1, "quantity": "10", "uom_code": "PCS", "unit_price_fx": "100"}],
        },
        headers=h_ops,
    ).json()
    assert (
        c.post(
            f"/api/v1/supplier-invoices/{pi['invoice_id']}/swift-override",
            json={"reason": "no proforma override", "attachment_path": "/docs/a.pdf"},
            headers=h_gm,
        ).status_code
        == 409
    )

    # Soft-deleted DRAFT rejects update, approve, override, delete, spawn-shortfall-shipment (404)
    sf_del = c.post(
        "/api/v1/supplier-invoices",
        json={
            "supplier_id": sup_id,
            "invoice_role": "FINAL",
            "invoice_number": "INV-SOFTDEL-1",
            "parent_proforma_invoice_id": pi["invoice_id"],
            "currency_code": "USD",
            "variance_reason_notes": "short shipped",
            "shortfall_resolution_type": "SECOND_SHIPMENT",
            "lines": [{"line_no": 1, "quantity": "5", "uom_code": "PCS", "unit_price_fx": "100"}],
        },
        headers=h_ops,
    ).json()
    sd_id = sf_del["invoice_id"]
    sd_ln_id = sf_del["lines"][0]["invoice_line_id"]
    assert c.delete(f"/api/v1/supplier-invoices/{sd_id}", headers=h_ops).status_code == 200
    assert c.delete(f"/api/v1/supplier-invoices/{sd_id}", headers=h_ops).status_code == 404
    assert c.put(f"/api/v1/supplier-invoices/{sd_id}", json={"variance_reason_notes": "x"}, headers=h_ops).status_code == 404
    assert c.post(f"/api/v1/supplier-invoices/{sd_id}/approve", headers=h_fin).status_code == 404
    assert c.put(f"/api/v1/supplier-invoices/lines/{sd_ln_id}", json={"quantity": "6"}, headers=h_ops).status_code == 404
    assert (
        c.post(
            f"/api/v1/supplier-invoices/{sd_id}/swift-override",
            json={"reason": "deleted", "attachment_path": "/docs/a.pdf"},
            headers=h_gm,
        ).status_code
        == 404
    )
    assert (
        c.post(
            f"/api/v1/supplier-invoices/{sd_id}/spawn-shortfall-shipment",
            json={"invoice_number": "INV-SPAWN-DEL"},
            headers=h_ops,
        ).status_code
        == 404
    )

    # REFUND shortfall with import_file_id=None MUST be blocked (never silently skip SupplierRefund)!
    sf_no_file = c.post(
        "/api/v1/supplier-invoices",
        json={
            "supplier_id": sup_id,
            "invoice_role": "FINAL",
            "invoice_number": "INV-REF-NOFILE",
            "parent_proforma_invoice_id": pi["invoice_id"],
            "currency_code": "USD",
            "variance_reason_notes": "supplier owes refund",
            "shortfall_resolution_type": "REFUND",
            "lines": [{"line_no": 1, "quantity": "5", "uom_code": "PCS", "unit_price_fx": "100"}],
        },
        headers=h_ops,
    ).json()
    r_ref_block = c.post(f"/api/v1/supplier-invoices/{sf_no_file['invoice_id']}/approve", headers=h_fin)
    assert r_ref_block.status_code == 409
    assert r_ref_block.json()["detail"]["code"] == "SUPPLIER_INVOICE_SHORTFALL_RESOLUTION_REQUIRED"
    assert db.query(SupplierRefund).filter_by(refund_code=f"REF-INV-{sf_no_file['invoice_id']}").count() == 0

    # With import_file_id set -> approve creates SupplierRefund, and re-approve is blocked (409) without duplicating!
    assert (
        c.put(
            f"/api/v1/supplier-invoices/{sf_no_file['invoice_id']}",
            json={"import_file_id": imp_id},
            headers=h_ops,
        ).status_code
        == 200
    )
    r_ref_ok = c.post(f"/api/v1/supplier-invoices/{sf_no_file['invoice_id']}/approve", headers=h_fin)
    assert r_ref_ok.status_code == 200, r_ref_ok.text
    ref_code = f"REF-INV-{sf_no_file['invoice_id']}"
    assert r_ref_ok.json()["created_refund_code"] == ref_code
    assert c.post(f"/api/v1/supplier-invoices/{sf_no_file['invoice_id']}/approve", headers=h_fin).status_code == 409
    assert db.query(SupplierRefund).filter_by(refund_code=ref_code).count() == 1
