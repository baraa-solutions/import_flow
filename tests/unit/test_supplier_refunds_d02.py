"""Comprehensive tests for Batch 2 Stage 2 (PR-2B / D02):
Overpayment settlement on supplier_refunds, bounded attachments, credit note / carry-forward,
finance approval + strict SoD, CAS + AuditLog, persistent alerts & SmartTasks, closure visibility,
and Alembic upgrade/downgrade roundtrip.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

import main
from database import migration_runner
from database.database import Base, get_db
from modules.audit_logs.model import AuditLog
from modules.auth.security import create_access_token
from modules.auth.seed_rbac import seed_rbac
from modules.currencies.model import Currency, ExchangeRate
from modules.external_service_providers.model import ExternalServiceProvider
from modules.file_closure.service import get_closure_precheck_service
from modules.financial_approval.model import PaymentRequestSession
from modules.import_companies.model import ImportCompany
from modules.import_documentation.schemas import POReconciliationSessionCreate, POReconciliationSessionUpdate
from modules.import_documentation.service import (
    create_po_reconciliation_session_service,
    update_po_reconciliation_session_service,
)
from modules.import_files.model import ImportFile
from modules.notifications.model import SystemNotification
from modules.smart_tasks.model import SmartTask
from modules.supplier_invoices.model import SupplierInvoice
from modules.supplier_invoices.service import SupplierInvoicesService
from modules.supplier_refunds.model import SupplierRefund
from modules.supplier_refunds.schemas import SupplierRefundCreate
from modules.supplier_refunds.service import create_supplier_refund_service
from modules.suppliers.model import Supplier
from modules.users.model import Role, User


def _make_user(db, username: str, role_code: str) -> User:
    role = db.query(Role).filter(Role.role_code == role_code).first()
    u = User(
        username=username,
        email=f"{username}@test.local",
        hashed_password="hashed",
        full_name=username,
        role=role_code,
        role_id=role.role_id if role else None,
        is_active=True,
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


def _auth_headers(user: User) -> dict:
    token = create_access_token({"sub": str(user.user_id), "tv": user.token_version or 0})
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def env(tmp_path: Path, monkeypatch):
    db_file = tmp_path / "d02_test.db"
    engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = SessionLocal()

    monkeypatch.setattr("modules.supplier_refunds.service.app_base_dir", lambda: tmp_path)
    seed_rbac(db)

    usd = Currency(currency_code="USD", currency_name="US Dollar", currency_symbol="$", is_active=True)
    eur = Currency(currency_code="EUR", currency_name="Euro", currency_symbol="€", is_active=True)
    egp = Currency(
        currency_code="EGP",
        currency_name="Egyptian Pound",
        currency_symbol="EGP",
        is_base_currency=True,
        is_active=True,
    )
    db.add_all([usd, eur, egp])
    db.flush()

    db.add_all(
        [
            ExchangeRate(
                currency_id=usd.currency_id,
                effective_date=date.today(),
                commercial_rate=50.0,
                customs_rate=50.0,
                is_active=True,
            ),
            ExchangeRate(
                currency_id=eur.currency_id,
                effective_date=date.today(),
                commercial_rate=55.0,
                customs_rate=55.0,
                is_active=True,
            ),
        ]
    )

    sup1 = Supplier(
        supplier_code="SUP-D02-1",
        company_name="Supplier One GmbH",
        supplier_type="Manufacturer",
        registration_type="CargoX",
        foreign_exporter_id="EXP-D02-1",
        foreign_exporter_country="Germany",
        foreign_exporter_country_code="DE",
        address="Berlin",
        is_active=True,
    )
    sup2 = Supplier(
        supplier_code="SUP-D02-2",
        company_name="Supplier Two Ltd",
        supplier_type="Manufacturer",
        registration_type="CargoX",
        foreign_exporter_id="EXP-D02-2",
        foreign_exporter_country="Italy",
        foreign_exporter_country_code="IT",
        address="Milan",
        is_active=True,
    )
    bank = ExternalServiceProvider(
        partner_code="BNK-D02-1",
        partner_name="Commercial International Bank (CIB)",
        partner_type="Bank",
        is_active=True,
    )
    company = ImportCompany(
        importer_name="Al Sorour Imports",
        vat_id="200183044",
        registration_number="123456",
        address="Cairo",
        country="Egypt",
        importer_id="100200300",
        importer_id_expiry=date(2029, 1, 1),
        vat_id_expiry=date(2029, 1, 1),
        registration_expiry=date(2029, 1, 1),
    )
    db.add_all([sup1, sup2, bank, company])
    db.flush()

    imp1 = ImportFile(
        import_file_code="IMP-2026-D02-1",
        company_id=company.company_id,
        company_name=company.importer_name,
        supplier_id=sup1.supplier_id,
        supplier_name=sup1.company_name,
        estimated_cost=10000.0,
        estimated_cost_currency="USD",
        swift_no="SW-D02-001",
        is_active=True,
    )
    imp2 = ImportFile(
        import_file_code="IMP-2026-D02-2",
        company_id=company.company_id,
        company_name=company.importer_name,
        supplier_id=sup1.supplier_id,
        supplier_name=sup1.company_name,
        estimated_cost=15000.0,
        estimated_cost_currency="USD",
        is_active=True,
    )
    imp_other_sup = ImportFile(
        import_file_code="IMP-2026-D02-3",
        company_id=company.company_id,
        company_name=company.importer_name,
        supplier_id=sup2.supplier_id,
        supplier_name=sup2.company_name,
        estimated_cost=5000.0,
        estimated_cost_currency="USD",
        is_active=True,
    )
    imp_inactive = ImportFile(
        import_file_code="IMP-2026-D02-4",
        company_id=company.company_id,
        company_name=company.importer_name,
        supplier_id=sup1.supplier_id,
        supplier_name=sup1.company_name,
        estimated_cost=5000.0,
        estimated_cost_currency="USD",
        is_active=False,
    )
    db.add_all([imp1, imp2, imp_other_sup, imp_inactive])
    db.flush()

    payment = PaymentRequestSession(
        payment_code="PAY-2026-D02-1",
        title="Advance SWIFT",
        import_file_id=imp1.import_file_id,
        supplier_name=sup1.company_name,
        payment_type="ADVANCE_PAYMENT",
        requested_amount=12000.0,
        currency_code="USD",
        exchange_rate=50.0,
        requested_amount_egp=600000.0,
        due_date=date.today(),
        status="Paid",
        swift_reference_no="SW-D02-001",
        swift_transferred_amount=12000.0,
        swift_transferred_currency="USD",
        swift_reconciliation_notes="Executing bank in Egypt: Commercial International Bank (CIB) (SWIFT verified)",
        is_active=True,
    )
    db.add(payment)
    db.commit()

    viewer = _make_user(db, "viewer_d02", "AUDITOR_VIEWER")
    logistics = _make_user(db, "logistics_d02", "LOGISTICS_OPERATOR")
    finance = _make_user(db, "finance_d02", "FINANCE_OFFICER")
    gm = _make_user(db, "gm_d02", "GENERAL_MANAGER")
    admin = _make_user(db, "admin_d02", "ADMIN")

    def override_get_db():
        yield db

    main.app.dependency_overrides[get_db] = override_get_db
    client = TestClient(main.app)
    try:
        yield {
            "db": db,
            "client": client,
            "tmp_path": tmp_path,
            "sup1": sup1,
            "sup2": sup2,
            "imp1": imp1,
            "imp2": imp2,
            "imp_other_sup": imp_other_sup,
            "imp_inactive": imp_inactive,
            "headers": {
                "viewer": _auth_headers(viewer),
                "logistics": _auth_headers(logistics),
                "finance": _auth_headers(finance),
                "gm": _auth_headers(gm),
                "admin": _auth_headers(admin),
            },
        }
    finally:
        main.app.dependency_overrides.clear()
        db.close()
        engine.dispose()


def _create_refund(env, *, actor: str = "System", amount: float = 2000.0, currency: str = "USD") -> int:
    res = create_supplier_refund_service(
        env["db"],
        SupplierRefundCreate(
            import_file_id=env["imp1"].import_file_id,
            supplier_id=env["sup1"].supplier_id,
            supplier_name=env["sup1"].company_name,
            swift_reference_no="SW-D02-MAN-1",
            amount=amount,
            currency=currency,
        ),
        actor=actor,
    )
    return res.refund_id


def test_attachment_upload_bounds_magic_bytes_and_traversal_blocked(env, monkeypatch):
    client: TestClient = env["client"]
    db = env["db"]
    log_h = env["headers"]["logistics"]
    refund_id = _create_refund(env)

    # 1. Invalid extension (.exe) -> 415
    r_exe = client.post(
        f"/api/v1/supplier-refunds/{refund_id}/attachment",
        files={"file": ("malware.exe", b"MZ\x90\x00", "application/octet-stream")},
        headers=log_h,
    )
    assert r_exe.status_code == 415
    assert r_exe.json()["detail"]["code"] == "SUPPLIER_REFUND_ATTACHMENT_INVALID_TYPE"

    # 2. Spoofed PDF magic bytes -> 415
    r_spoof = client.post(
        f"/api/v1/supplier-refunds/{refund_id}/attachment",
        files={"file": ("fake.pdf", b"MZ\x90\x00not-a-pdf", "application/pdf")},
        headers=log_h,
    )
    assert r_spoof.status_code == 415
    assert r_spoof.json()["detail"]["code"] == "SUPPLIER_REFUND_ATTACHMENT_INVALID_TYPE"

    # 3. Empty file -> 400
    r_empty = client.post(
        f"/api/v1/supplier-refunds/{refund_id}/attachment",
        files={"file": ("empty.pdf", b"", "application/pdf")},
        headers=log_h,
    )
    assert r_empty.status_code == 400

    # 4. Oversized file -> 413
    monkeypatch.setattr("modules.supplier_refunds.router.DEFAULT_MAX_UPLOAD_BYTES", 16)
    r_big = client.post(
        f"/api/v1/supplier-refunds/{refund_id}/attachment",
        files={"file": ("big.pdf", b"%PDF-1.4\n" + b"A" * 64, "application/pdf")},
        headers=log_h,
    )
    assert r_big.status_code == 413
    assert r_big.json()["detail"]["code"] == "SUPPLIER_REFUND_ATTACHMENT_TOO_LARGE"
    monkeypatch.setattr("modules.supplier_refunds.router.DEFAULT_MAX_UPLOAD_BYTES", 20 * 1024 * 1024)

    # 5. Valid PDF, PNG, JPG uploads succeed and store safely under uploads/supplier_refunds
    for fname, payload in (
        ("receipt.pdf", b"%PDF-1.4\n%test"),
        ("proof.png", b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"),
        ("scan.jpg", b"\xff\xd8\xff\xe0\x00\x10JFIF"),
    ):
        r_ok = client.post(
            f"/api/v1/supplier-refunds/{refund_id}/attachment",
            files={"file": (f"../../{fname}", payload, "application/octet-stream")},
            headers=log_h,
        )
        assert r_ok.status_code == 200
        body = r_ok.json()
        att = body["settlement_attachment_path"]
        assert att.startswith(f"{refund_id}/")
        assert ".." not in att
        stored_file = env["tmp_path"] / "uploads" / "supplier_refunds" / att
        assert stored_file.is_file()

    # 6. Path traversal attempts on propose-settlement rejected -> 422
    for bad_path in (
        "../secret.pdf",
        "../../etc/passwd",
        r"C:\Windows\win.ini",
        r"\\evil-server\share\doc.pdf",
        "%2e%2e/escape.pdf",
        f"{refund_id}/does_not_exist.pdf",
        f"{refund_id + 999}/other_refund.pdf",
    ):
        r_trav = client.post(
            f"/api/v1/supplier-refunds/{refund_id}/propose-settlement",
            json={
                "settlement_type": "REFUND",
                "settlement_attachment_path": bad_path,
            },
            headers=log_h,
        )
        assert r_trav.status_code == 422, bad_path
        assert r_trav.json()["detail"]["code"] == "SUPPLIER_REFUND_ATTACHMENT_INVALID"

    # Cross-refund real file and disallowed extension inside refund dir -> 422
    other_refund_id = _create_refund(env)
    r_other = client.post(
        f"/api/v1/supplier-refunds/{other_refund_id}/attachment",
        files={"file": ("other.pdf", b"%PDF-1.4\nother", "application/pdf")},
        headers=log_h,
    )
    assert r_other.status_code == 200
    r_cross = client.post(
        f"/api/v1/supplier-refunds/{refund_id}/propose-settlement",
        json={
            "settlement_type": "REFUND",
            "settlement_attachment_path": r_other.json()["settlement_attachment_path"],
        },
        headers=log_h,
    )
    assert r_cross.status_code == 422
    assert r_cross.json()["detail"]["code"] == "SUPPLIER_REFUND_ATTACHMENT_INVALID"

    bad_ext_file = env["tmp_path"] / "uploads" / "supplier_refunds" / str(refund_id) / "note.txt"
    bad_ext_file.parent.mkdir(parents=True, exist_ok=True)
    bad_ext_file.write_text("not allowed", encoding="utf-8")
    r_bad_ext = client.post(
        f"/api/v1/supplier-refunds/{refund_id}/propose-settlement",
        json={
            "settlement_type": "REFUND",
            "settlement_attachment_path": f"{refund_id}/note.txt",
        },
        headers=log_h,
    )
    assert r_bad_ext.status_code == 422
    assert r_bad_ext.json()["detail"]["code"] == "SUPPLIER_REFUND_ATTACHMENT_INVALID"

    # AuditLog captured UPLOAD_ATTACHMENT with current_user.username
    logs = (
        db.query(AuditLog)
        .filter(AuditLog.entity_type == "SupplierRefund", AuditLog.entity_id == refund_id, AuditLog.action == "UPLOAD_ATTACHMENT")
        .all()
    )
    assert len(logs) == 3
    assert all(log.performed_by == "logistics_d02" for log in logs)


def test_refund_settlement_type_path_cas_sod_and_audit(env):
    client: TestClient = env["client"]
    db = env["db"]
    log_h = env["headers"]["logistics"]
    fin_h = env["headers"]["finance"]
    admin_h = env["headers"]["admin"]
    viewer_h = env["headers"]["viewer"]

    refund_id = _create_refund(env, actor="System", amount=2000.0)

    # Cannot approve before proposing settlement or uploading attachment
    r_no_prop = client.post(
        f"/api/v1/supplier-refunds/{refund_id}/approve-settlement",
        json={},
        headers=fin_h,
    )
    assert r_no_prop.status_code == 422
    assert r_no_prop.json()["detail"]["code"] == "SUPPLIER_REFUND_SETTLEMENT_REQUIRED"

    # Cannot propose without attachment -> 422
    r_no_att = client.post(
        f"/api/v1/supplier-refunds/{refund_id}/propose-settlement",
        json={"settlement_type": "REFUND"},
        headers=log_h,
    )
    assert r_no_att.status_code == 422
    assert r_no_att.json()["detail"]["code"] == "SUPPLIER_REFUND_ATTACHMENT_REQUIRED"

    # Viewer blocked on write endpoints -> 403
    assert (
        client.post(
            f"/api/v1/supplier-refunds/{refund_id}/propose-settlement",
            json={"settlement_type": "REFUND", "settlement_attachment_path": "1/a.pdf"},
            headers=viewer_h,
        ).status_code
        == 403
    )

    # Upload attachment as logistics operator
    r_up = client.post(
        f"/api/v1/supplier-refunds/{refund_id}/attachment",
        files={"file": ("swift_refund.pdf", b"%PDF-1.4\nok", "application/pdf")},
        headers=log_h,
    )
    assert r_up.status_code == 200
    v_after_up = r_up.json()["version"]

    # Stale version -> 409 CAS conflict
    r_stale = client.post(
        f"/api/v1/supplier-refunds/{refund_id}/propose-settlement",
        json={"settlement_type": "REFUND", "version": v_after_up + 99},
        headers=log_h,
    )
    assert r_stale.status_code == 409

    # Propose REFUND as logistics (using "version" alias)
    r_prop = client.post(
        f"/api/v1/supplier-refunds/{refund_id}/propose-settlement",
        json={"settlement_type": "REFUND", "notes": "Bank wire refund confirmed", "version": v_after_up},
        headers=log_h,
    )
    assert r_prop.status_code == 200
    prop_data = r_prop.json()
    assert prop_data["settlement_type"] == "REFUND"
    assert prop_data["settlement_proposed_by"] == "logistics_d02"
    assert prop_data["version"] == v_after_up + 1

    # Logistics cannot approve (lacks financial_approval.approve) -> 403
    r_log_app = client.post(
        f"/api/v1/supplier-refunds/{refund_id}/approve-settlement",
        json={"received_amount": 2000.0},
        headers=log_h,
    )
    assert r_log_app.status_code == 403

    # /close cannot bypass D02 finance approval once settlement_type is proposed
    r_rec = client.post(
        f"/api/v1/supplier-refunds/{refund_id}/receive",
        json={"received_amount": 2000.0, "expected_version": prop_data["version"]},
        headers=log_h,
    )
    assert r_rec.status_code == 200
    assert r_rec.json()["status"] == "RECEIVED"  # NOT auto-closed without finance approval!

    # Closure precheck STILL flags unapproved RECEIVED refund!
    pre_unapproved = get_closure_precheck_service(db, env["imp1"].import_file_id)
    assert pre_unapproved.checklist_status["supplier_refunds_settled"] is False
    assert len(pre_unapproved.open_supplier_refunds) == 1

    r_close_bypass = client.post(
        f"/api/v1/supplier-refunds/{refund_id}/close",
        json={"expected_version": r_rec.json()["version"]},
        headers=fin_h,
    )
    assert r_close_bypass.status_code == 422
    assert r_close_bypass.json()["detail"]["code"] == "SUPPLIER_REFUND_APPROVAL_REQUIRED"

    # Strict SoD: even ADMIN cannot approve if ADMIN re-proposed the settlement,
    # even after another user calls /receive or /attachment (overwriting updated_by)!
    r_admin_prop = client.post(
        f"/api/v1/supplier-refunds/{refund_id}/propose-settlement",
        json={"settlement_type": "REFUND", "expected_version": r_rec.json()["version"]},
        headers=admin_h,
    )
    assert r_admin_prop.status_code == 200
    assert r_admin_prop.json()["settlement_proposed_by"] == "admin_d02"
    assert r_admin_prop.json()["settlement_proposed_at"] is not None

    r_log_rec_after = client.post(
        f"/api/v1/supplier-refunds/{refund_id}/receive",
        json={"received_amount": 2000.0, "expected_version": r_admin_prop.json()["version"]},
        headers=log_h,
    )
    assert r_log_rec_after.status_code == 200
    assert r_log_rec_after.json()["settlement_proposed_by"] == "admin_d02"

    r_log_up_after = client.post(
        f"/api/v1/supplier-refunds/{refund_id}/attachment",
        files={"file": ("swift_refund_v2.pdf", b"%PDF-1.4\nok-v2", "application/pdf")},
        params={"expected_version": r_log_rec_after.json()["version"]},
        headers=log_h,
    )
    assert r_log_up_after.status_code == 200
    assert r_log_up_after.json()["settlement_proposed_by"] == "admin_d02"

    r_admin_self_app = client.post(
        f"/api/v1/supplier-refunds/{refund_id}/approve-settlement",
        json={"expected_version": r_log_up_after.json()["version"]},
        headers=admin_h,
    )
    assert r_admin_self_app.status_code == 403
    assert r_admin_self_app.json()["detail"]["code"] == "SUPPLIER_REFUND_APPROVAL_SOD_VIOLATION"

    # Different user with financial_approval.approve (finance_d02) approves,
    # and received_date is applied even when received_amount is omitted.
    custom_rec_date = date(2026, 12, 15)
    r_app = client.post(
        f"/api/v1/supplier-refunds/{refund_id}/approve-settlement",
        json={
            "received_date": custom_rec_date.isoformat(),
            "notes": "Verified SWIFT credit on bank statement",
            "expected_version": r_log_up_after.json()["version"],
        },
        headers=fin_h,
    )
    assert r_app.status_code == 200
    app_body = r_app.json()
    assert app_body["status"] == "CLOSED"
    assert app_body["received_date"] == custom_rec_date.isoformat()
    assert app_body["finance_approved_by"] == "finance_d02"
    assert app_body["finance_approved_at"] is not None
    assert app_body["is_finance_approved"] is True

    # Closure precheck now clear
    pre_after = get_closure_precheck_service(db, env["imp1"].import_file_id)
    assert pre_after.checklist_status["supplier_refunds_settled"] is True
    assert pre_after.open_supplier_refunds == []

    # Post-proposal attachment swap by dual-permission user (admin_d02) must NOT allow self-approval
    # and must preserve the previously proposed evidence file on disk.
    r_swap_refund = _create_refund(env, actor="System", amount=500.0)
    r_swap_up1 = client.post(
        f"/api/v1/supplier-refunds/{r_swap_refund}/attachment",
        files={"file": ("orig.pdf", b"%PDF-1.4\norig", "application/pdf")},
        headers=log_h,
    )
    assert r_swap_up1.status_code == 200
    orig_path = r_swap_up1.json()["settlement_attachment_path"]
    r_swap_prop = client.post(
        f"/api/v1/supplier-refunds/{r_swap_refund}/propose-settlement",
        json={"settlement_type": "REFUND", "expected_version": r_swap_up1.json()["version"]},
        headers=log_h,
    )
    assert r_swap_prop.status_code == 200
    r_swap_up2 = client.post(
        f"/api/v1/supplier-refunds/{r_swap_refund}/attachment",
        files={"file": ("swapped.pdf", b"%PDF-1.4\nswap", "application/pdf")},
        params={"expected_version": r_swap_prop.json()["version"]},
        headers=admin_h,
    )
    assert r_swap_up2.status_code == 200
    assert r_swap_up2.json()["settlement_attachment_uploaded_by"] == "admin_d02"
    assert (env["tmp_path"] / "uploads" / "supplier_refunds" / orig_path).is_file()
    r_swap_self = client.post(
        f"/api/v1/supplier-refunds/{r_swap_refund}/approve-settlement",
        json={"received_amount": 500.0, "expected_version": r_swap_up2.json()["version"]},
        headers=admin_h,
    )
    assert r_swap_self.status_code == 403
    assert r_swap_self.json()["detail"]["code"] == "SUPPLIER_REFUND_APPROVAL_SOD_VIOLATION"
    # Independent finance officer can approve after the swap
    r_swap_fin = client.post(
        f"/api/v1/supplier-refunds/{r_swap_refund}/approve-settlement",
        json={"received_amount": 500.0, "expected_version": r_swap_up2.json()["version"]},
        headers=fin_h,
    )
    assert r_swap_fin.status_code == 200
    assert r_swap_fin.json()["status"] == "CLOSED"

    # Subsequent propose or approve on CLOSED -> 409
    r_closed_prop = client.post(
        f"/api/v1/supplier-refunds/{refund_id}/propose-settlement",
        json={"settlement_type": "REFUND"},
        headers=log_h,
    )
    assert r_closed_prop.status_code == 409
    assert r_closed_prop.json()["detail"]["code"] == "SUPPLIER_REFUND_ALREADY_CLOSED"

    r_closed_app = client.post(
        f"/api/v1/supplier-refunds/{refund_id}/approve-settlement",
        json={},
        headers=fin_h,
    )
    assert r_closed_app.status_code == 409
    assert r_closed_app.json()["detail"]["code"] == "SUPPLIER_REFUND_ALREADY_CLOSED"

    # Persistent notification read and SmartTask Completed
    notif = db.query(SystemNotification).filter(SystemNotification.notification_id == app_body["alert_notification_id"]).first()
    task = db.query(SmartTask).filter(SmartTask.task_id == app_body["smart_task_id"]).first()
    assert notif.is_read is True
    assert task.status == "Completed"

    # AuditLog has CREATE, PROPOSE_SETTLEMENT, RECEIVE, APPROVE_SETTLEMENT
    actions = [
        a.action
        for a in db.query(AuditLog)
        .filter(AuditLog.entity_type == "SupplierRefund", AuditLog.entity_id == refund_id)
        .order_by(AuditLog.log_id.asc())
        .all()
    ]
    assert "CREATE" in actions
    assert "PROPOSE_SETTLEMENT" in actions
    assert "APPROVE_SETTLEMENT" in actions


def test_refund_approve_requires_received_amount_if_not_received(env):
    client: TestClient = env["client"]
    log_h = env["headers"]["logistics"]
    fin_h = env["headers"]["finance"]

    refund_id = _create_refund(env, actor="System", amount=1000.0)
    client.post(
        f"/api/v1/supplier-refunds/{refund_id}/attachment",
        files={"file": ("ev.pdf", b"%PDF-1.4\n1", "application/pdf")},
        headers=log_h,
    )
    client.post(
        f"/api/v1/supplier-refunds/{refund_id}/propose-settlement",
        json={"settlement_type": "REFUND"},
        headers=log_h,
    )

    # Approve REFUND without received_amount -> 422
    r_missing = client.post(
        f"/api/v1/supplier-refunds/{refund_id}/approve-settlement",
        json={},
        headers=fin_h,
    )
    assert r_missing.status_code == 422
    assert r_missing.json()["detail"]["code"] == "SUPPLIER_REFUND_RECEIVED_AMOUNT_REQUIRED"

    # Over-received on approve -> 400
    r_over = client.post(
        f"/api/v1/supplier-refunds/{refund_id}/approve-settlement",
        json={"received_amount": 1500.0},
        headers=fin_h,
    )
    assert r_over.status_code == 400

    # Valid received_amount in approve-settlement -> 200 CLOSED
    r_ok = client.post(
        f"/api/v1/supplier-refunds/{refund_id}/approve-settlement",
        json={"received_amount": 1000.0},
        headers=fin_h,
    )
    assert r_ok.status_code == 200
    assert r_ok.json()["status"] == "CLOSED"
    assert r_ok.json()["received_amount"] == 1000.0


def test_credit_note_and_carry_forward_settlement_validation_and_approval(env):
    client: TestClient = env["client"]
    db = env["db"]
    log_h = env["headers"]["logistics"]
    fin_h = env["headers"]["finance"]

    sup1 = env["sup1"]
    sup2 = env["sup2"]
    imp1 = env["imp1"]
    imp2 = env["imp2"]

    cn_valid = SupplierInvoice(
        supplier_id=sup1.supplier_id,
        import_file_id=imp1.import_file_id,
        invoice_role="CREDIT_NOTE",
        invoice_number="CN-VALID-01",
        normalized_invoice_number="CN-VALID-01",
        currency_code="USD",
        computed_total_fx=Decimal("2000.00"),
        approval_status="APPROVED",
        is_active=True,
    )
    cn_wrong_role = SupplierInvoice(
        supplier_id=sup1.supplier_id,
        import_file_id=imp1.import_file_id,
        invoice_role="COMMERCIAL",
        invoice_number="INV-COMM-01",
        normalized_invoice_number="INV-COMM-01",
        currency_code="USD",
        computed_total_fx=Decimal("2000.00"),
        approval_status="APPROVED",
        is_active=True,
    )
    cn_wrong_sup = SupplierInvoice(
        supplier_id=sup2.supplier_id,
        import_file_id=imp1.import_file_id,
        invoice_role="CREDIT_NOTE",
        invoice_number="CN-SUP2-01",
        normalized_invoice_number="CN-SUP2-01",
        currency_code="USD",
        computed_total_fx=Decimal("2000.00"),
        approval_status="APPROVED",
        is_active=True,
    )
    cn_wrong_ccy = SupplierInvoice(
        supplier_id=sup1.supplier_id,
        import_file_id=imp1.import_file_id,
        invoice_role="CREDIT_NOTE",
        invoice_number="CN-EUR-01",
        normalized_invoice_number="CN-EUR-01",
        currency_code="EUR",
        computed_total_fx=Decimal("2000.00"),
        approval_status="APPROVED",
        is_active=True,
    )
    cn_zero = SupplierInvoice(
        supplier_id=sup1.supplier_id,
        import_file_id=imp1.import_file_id,
        invoice_role="CREDIT_NOTE",
        invoice_number="CN-ZERO-01",
        normalized_invoice_number="CN-ZERO-01",
        currency_code="USD",
        computed_total_fx=Decimal("0.00"),
        approval_status="APPROVED",
        is_active=True,
    )
    cn_draft = SupplierInvoice(
        supplier_id=sup1.supplier_id,
        import_file_id=imp1.import_file_id,
        invoice_role="CREDIT_NOTE",
        invoice_number="CN-DRAFT-01",
        normalized_invoice_number="CN-DRAFT-01",
        currency_code="USD",
        computed_total_fx=Decimal("2000.00"),
        approval_status="DRAFT",
        is_active=True,
    )
    cn_review = SupplierInvoice(
        supplier_id=sup1.supplier_id,
        import_file_id=imp1.import_file_id,
        invoice_role="CREDIT_NOTE",
        invoice_number="CN-REV-01",
        normalized_invoice_number="CN-REV-01",
        currency_code="USD",
        computed_total_fx=Decimal("2000.00"),
        approval_status="NEEDS_REVIEW",
        is_active=True,
    )
    imp_closed = ImportFile(
        import_file_code="IMP-2026-D02-CLOSED",
        company_id=imp1.company_id,
        company_name=imp1.company_name,
        supplier_id=sup1.supplier_id,
        supplier_name=sup1.company_name,
        estimated_cost=5000.0,
        estimated_cost_currency="USD",
        status="Closed",
        is_active=True,
    )
    imp_archived = ImportFile(
        import_file_code="IMP-2026-D02-ARCH",
        company_id=imp1.company_id,
        company_name=imp1.company_name,
        supplier_id=sup1.supplier_id,
        supplier_name=sup1.company_name,
        estimated_cost=5000.0,
        estimated_cost_currency="USD",
        status="Archived",
        is_active=True,
    )
    imp_no_sup = ImportFile(
        import_file_code="IMP-2026-D02-NOSUP",
        company_id=imp1.company_id,
        company_name=imp1.company_name,
        supplier_id=None,
        supplier_name="Unknown Supplier",
        estimated_cost=5000.0,
        estimated_cost_currency="USD",
        is_active=True,
    )
    db.add_all([cn_valid, cn_wrong_role, cn_wrong_sup, cn_wrong_ccy, cn_zero, cn_draft, cn_review, imp_closed, imp_archived, imp_no_sup])
    db.commit()

    # --- CREDIT_NOTE ---
    r_id_cn = _create_refund(env, actor="System", amount=2000.0)
    client.post(
        f"/api/v1/supplier-refunds/{r_id_cn}/attachment",
        files={"file": ("cn.pdf", b"%PDF-1.4\ncn", "application/pdf")},
        headers=log_h,
    )

    assert (
        client.post(
            f"/api/v1/supplier-refunds/{r_id_cn}/propose-settlement",
            json={"settlement_type": "CREDIT_NOTE"},
            headers=log_h,
        ).status_code
        == 422
    )
    for bad_cn in (
        cn_wrong_role.invoice_id,
        cn_wrong_sup.invoice_id,
        cn_wrong_ccy.invoice_id,
        cn_zero.invoice_id,
        cn_draft.invoice_id,
        cn_review.invoice_id,
    ):
        resp = client.post(
            f"/api/v1/supplier-refunds/{r_id_cn}/propose-settlement",
            json={"settlement_type": "CREDIT_NOTE", "credit_note_invoice_id": bad_cn},
            headers=log_h,
        )
        assert resp.status_code == 422
        assert resp.json()["detail"]["code"] == "SUPPLIER_REFUND_CREDIT_NOTE_INVALID"

    # Refund with NULL supplier_id cannot link a credit note
    r_null_sup = create_supplier_refund_service(
        db,
        SupplierRefundCreate(
            import_file_id=imp1.import_file_id,
            supplier_id=None,
            swift_reference_no="SW-D02-NULL-SUP",
            amount=500.0,
            currency="USD",
        ),
        actor="System",
    )
    client.post(
        f"/api/v1/supplier-refunds/{r_null_sup.refund_id}/attachment",
        files={"file": ("ns.pdf", b"%PDF-1.4\nns", "application/pdf")},
        headers=log_h,
    )
    r_ns_cn = client.post(
        f"/api/v1/supplier-refunds/{r_null_sup.refund_id}/propose-settlement",
        json={"settlement_type": "CREDIT_NOTE", "credit_note_invoice_id": cn_valid.invoice_id},
        headers=log_h,
    )
    assert r_ns_cn.status_code == 422
    assert r_ns_cn.json()["detail"]["code"] == "SUPPLIER_REFUND_CREDIT_NOTE_INVALID"

    r_cn_ok = client.post(
        f"/api/v1/supplier-refunds/{r_id_cn}/propose-settlement",
        json={"settlement_type": "CREDIT_NOTE", "credit_note_invoice_id": cn_valid.invoice_id},
        headers=log_h,
    )
    assert r_cn_ok.status_code == 200
    assert r_cn_ok.json()["credit_note_invoice_id"] == cn_valid.invoice_id
    assert r_cn_ok.json()["carried_to_import_file_id"] is None

    # Second refund trying to over-allocate the same credit note -> 422
    r_id_cn_dup = _create_refund(env, actor="System", amount=100.0)
    client.post(
        f"/api/v1/supplier-refunds/{r_id_cn_dup}/attachment",
        files={"file": ("cn2.pdf", b"%PDF-1.4\ncn2", "application/pdf")},
        headers=log_h,
    )
    r_cn_dup = client.post(
        f"/api/v1/supplier-refunds/{r_id_cn_dup}/propose-settlement",
        json={"settlement_type": "CREDIT_NOTE", "credit_note_invoice_id": cn_valid.invoice_id},
        headers=log_h,
    )
    assert r_cn_dup.status_code == 422
    assert r_cn_dup.json()["detail"]["code"] == "SUPPLIER_REFUND_CREDIT_NOTE_INVALID"

    r_cn_app = client.post(
        f"/api/v1/supplier-refunds/{r_id_cn}/approve-settlement",
        json={},
        headers=fin_h,
    )
    assert r_cn_app.status_code == 200
    assert r_cn_app.json()["status"] == "CLOSED"

    # --- CARRY_FORWARD ---
    r_id_cf = _create_refund(env, actor="System", amount=1500.0)
    client.post(
        f"/api/v1/supplier-refunds/{r_id_cf}/attachment",
        files={"file": ("cf.png", b"\x89PNG\r\n\x1a\ncf", "image/png")},
        headers=log_h,
    )

    assert (
        client.post(
            f"/api/v1/supplier-refunds/{r_id_cf}/propose-settlement",
            json={"settlement_type": "CARRY_FORWARD"},
            headers=log_h,
        ).status_code
        == 422
    )
    for bad_file_id in (
        imp1.import_file_id,
        env["imp_other_sup"].import_file_id,
        env["imp_inactive"].import_file_id,
        imp_closed.import_file_id,
        imp_archived.import_file_id,
        imp_no_sup.import_file_id,
        999999,
    ):
        resp = client.post(
            f"/api/v1/supplier-refunds/{r_id_cf}/propose-settlement",
            json={"settlement_type": "CARRY_FORWARD", "carried_to_import_file_id": bad_file_id},
            headers=log_h,
        )
        assert resp.status_code == 422
        assert resp.json()["detail"]["code"] == "SUPPLIER_REFUND_CARRY_FORWARD_INVALID"

    r_cf_ok = client.post(
        f"/api/v1/supplier-refunds/{r_id_cf}/propose-settlement",
        json={"settlement_type": "CARRY_FORWARD", "carried_to_import_file_id": imp2.import_file_id},
        headers=log_h,
    )
    assert r_cf_ok.status_code == 200
    assert r_cf_ok.json()["carried_to_import_file_id"] == imp2.import_file_id
    assert r_cf_ok.json()["credit_note_invoice_id"] is None

    # Switching from CARRY_FORWARD to REFUND clears carried_to_import_file_id
    r_switch_refund = client.post(
        f"/api/v1/supplier-refunds/{r_id_cf}/propose-settlement",
        json={"settlement_type": "REFUND"},
        headers=log_h,
    )
    assert r_switch_refund.status_code == 200
    assert r_switch_refund.json()["carried_to_import_file_id"] is None
    assert r_switch_refund.json()["credit_note_invoice_id"] is None

    # Re-propose CARRY_FORWARD and approve
    r_cf_ok2 = client.post(
        f"/api/v1/supplier-refunds/{r_id_cf}/propose-settlement",
        json={"settlement_type": "CARRY_FORWARD", "carried_to_import_file_id": imp2.import_file_id},
        headers=log_h,
    )
    assert r_cf_ok2.status_code == 200

    r_cf_app = client.post(
        f"/api/v1/supplier-refunds/{r_id_cf}/approve-settlement",
        json={},
        headers=fin_h,
    )
    assert r_cf_app.status_code == 200
    assert r_cf_app.json()["status"] == "CLOSED"


def test_surplus_alert_and_smart_task_sync_deactivation_and_invoice_shortfall(env):
    db = env["db"]
    imp1 = env["imp1"]
    sup1 = env["sup1"]

    # 1. PO reconciliation surplus creates alert & SmartTask; zero diff cancels & marks read
    recon = create_po_reconciliation_session_service(
        db,
        POReconciliationSessionCreate(
            import_file_id=imp1.import_file_id,
            final_invoice_number="INV-SYNC-1",
            total_invoice_amount=9000.0,
            currency="USD",
            swift_exception_reason="Short shipped",
        ),
        user="logistics_d02",
        can_approve_exception=True,
    )
    refund = db.query(SupplierRefund).filter(SupplierRefund.import_file_id == imp1.import_file_id).first()
    assert refund is not None
    assert refund.alert_notification_id is not None
    assert refund.smart_task_id is not None

    notif = db.query(SystemNotification).filter(SystemNotification.notification_id == refund.alert_notification_id).first()
    task = db.query(SmartTask).filter(SmartTask.task_id == refund.smart_task_id).first()
    assert notif.category == "SUPPLIER_REFUND_OPEN"
    assert notif.severity == "WARNING"
    assert notif.target_role == "FINANCE_OFFICER"
    assert notif.is_read is False
    assert task.task_code == f"REF-TSK-{refund.refund_id}"
    assert task.priority == "High"
    assert task.status == "Pending"

    update_po_reconciliation_session_service(
        db,
        recon.session_id,
        POReconciliationSessionUpdate(total_invoice_amount=12000.0, currency="USD"),
        user="logistics_d02",
        can_approve_exception=True,
    )
    db.refresh(refund)
    db.refresh(notif)
    db.refresh(task)
    assert refund.is_active is False
    assert notif.is_read is True
    assert task.status == "Cancelled"

    # 2. Invoice shortfall REFUND approval also attaches persistent alert & SmartTask
    proforma = SupplierInvoice(
        supplier_id=sup1.supplier_id,
        import_file_id=imp1.import_file_id,
        invoice_role="PROFORMA",
        invoice_number="PI-SF-01",
        normalized_invoice_number="PI-SF-01",
        currency_code="USD",
        computed_total_fx=Decimal("10000.00"),
        approval_status="APPROVED",
        is_active=True,
    )
    db.add(proforma)
    db.flush()
    final_inv = SupplierInvoice(
        supplier_id=sup1.supplier_id,
        import_file_id=imp1.import_file_id,
        parent_proforma_invoice_id=proforma.invoice_id,
        invoice_role="FINAL",
        invoice_number="FI-SF-01",
        normalized_invoice_number="FI-SF-01",
        currency_code="USD",
        printed_total_fx=Decimal("8500.00"),
        computed_total_fx=Decimal("8500.00"),
        subtotal_goods_fx=Decimal("8500.00"),
        variance_reason_notes="Supplier shorted 1500 USD",
        shortfall_resolution_type="REFUND",
        approval_status="DRAFT",
        is_active=True,
    )
    db.add(final_inv)
    db.commit()

    SupplierInvoicesService(db).approve_invoice(final_inv.invoice_id, actor="finance_d02")
    sf_refund = db.query(SupplierRefund).filter(SupplierRefund.refund_code == f"REF-INV-{final_inv.invoice_id}").first()
    assert sf_refund is not None
    assert sf_refund.alert_notification_id is not None
    assert sf_refund.smart_task_id is not None


def test_alembic_upgrade_downgrade_roundtrip_preserves_rows_and_checks(tmp_path: Path):
    db_file = tmp_path / "alembic_d02.db"
    engine = create_engine(f"sqlite:///{db_file.as_posix()}")

    prev_rev = "d8e1f4a7b9c3"
    target_rev = "e9f2a5b8c0d4"

    # Build schema up to head, then reset supplier_refunds back to pre-D02 schema with an existing row
    Base.metadata.create_all(bind=engine)
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS supplier_refunds"))
        conn.execute(
            text(
                """
                CREATE TABLE supplier_refunds (
                    refund_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    refund_code VARCHAR(50) NOT NULL UNIQUE,
                    import_file_id INTEGER NOT NULL,
                    po_id INTEGER,
                    supplier_id INTEGER,
                    supplier_name VARCHAR(200),
                    payment_id INTEGER,
                    swift_reference_no VARCHAR(100) NOT NULL,
                    bank_id INTEGER,
                    bank_name VARCHAR(200),
                    amount FLOAT NOT NULL,
                    currency VARCHAR(10) NOT NULL,
                    due_date DATE NOT NULL,
                    status VARCHAR(30) NOT NULL,
                    requested_date DATE,
                    requested_by VARCHAR(100),
                    received_amount FLOAT,
                    received_date DATE,
                    closed_date DATE,
                    notes TEXT,
                    is_active BOOLEAN NOT NULL DEFAULT 1,
                    version INTEGER NOT NULL DEFAULT 1,
                    created_at DATETIME NOT NULL,
                    updated_at DATETIME NOT NULL,
                    created_by VARCHAR(100),
                    updated_by VARCHAR(100)
                )
                """
            )
        )
        conn.execute(
            text(
                """
                INSERT INTO supplier_refunds
                (refund_code, import_file_id, swift_reference_no, amount, currency, due_date, status, is_active, version, created_at, updated_at)
                VALUES ('REF-2026-001', 1, 'SW-PRE-1', 500.0, 'USD', '2026-12-01', 'DUE', 1, 1, '2026-12-01', '2026-12-01')
                """
            )
        )
        conn.execute(text("CREATE TABLE IF NOT EXISTS alembic_version (version_num VARCHAR(32) NOT NULL)"))
        conn.execute(text("DELETE FROM alembic_version"))
        conn.execute(text("INSERT INTO alembic_version (version_num) VALUES (:rev)"), {"rev": prev_rev})

    cfg = migration_runner.build_alembic_config()
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_file.as_posix()}")

    expected_cols = {
        "settlement_type",
        "settlement_attachment_path",
        "settlement_attachment_uploaded_by",
        "credit_note_invoice_id",
        "carried_to_import_file_id",
        "settlement_proposed_by",
        "settlement_proposed_at",
        "finance_approved_by",
        "finance_approved_at",
        "alert_notification_id",
        "smart_task_id",
    }

    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, target_rev)
        # Idempotent double-upgrade
        command.upgrade(cfg, target_rev)
        insp = inspect(conn)
        cols = {c["name"] for c in insp.get_columns("supplier_refunds")}
        assert expected_cols.issubset(cols)
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == target_rev
        assert conn.execute(text("SELECT COUNT(*) FROM supplier_refunds WHERE refund_code='REF-2026-001'")).scalar_one() == 1

        # CHECK constraint rejects invalid settlement_type
        with pytest.raises(IntegrityError):
            conn.execute(
                text(
                    """
                    INSERT INTO supplier_refunds
                    (refund_code, import_file_id, swift_reference_no, amount, currency, due_date, status, settlement_type, is_active, version, created_at, updated_at)
                    VALUES ('REF-BAD-CK', 1, 'SW-BAD', 100.0, 'USD', '2026-12-01', 'DUE', 'BOGUS', 1, 1, '2026-12-01', '2026-12-01')
                    """
                )
            )

    # FK ON DELETE SET NULL verified outside transaction so PRAGMA foreign_keys takes effect in SQLite
    with engine.connect() as fk_conn:
        fk_conn.execute(text("PRAGMA foreign_keys = ON"))
        fk_conn.execute(
            text(
                """
                INSERT INTO system_notifications
                (title, message, severity, category, target_role, is_read, created_at, updated_at)
                VALUES ('Test Alert', 'Body', 'WARNING', 'SUPPLIER_REFUND_OPEN', 'FINANCE_OFFICER', 0, '2026-12-01', '2026-12-01')
                """
            )
        )
        notif_id = fk_conn.execute(text("SELECT last_insert_rowid()")).scalar_one()
        fk_conn.execute(
            text("UPDATE supplier_refunds SET alert_notification_id = :nid WHERE refund_code='REF-2026-001'"),
            {"nid": notif_id},
        )
        fk_conn.execute(text("DELETE FROM system_notifications WHERE notification_id = :nid"), {"nid": notif_id})
        fk_conn.commit()
        assert (
            fk_conn.execute(
                text("SELECT alert_notification_id FROM supplier_refunds WHERE refund_code='REF-2026-001'")
            ).scalar_one()
            is None
        )

    # Verify remaining 3 FKs (smart_task_id, credit_note_invoice_id, carried_to_import_file_id) ON DELETE SET NULL
    FKSession = sessionmaker(bind=engine)
    with FKSession() as fk_db:
        fk_db.execute(text("PRAGMA foreign_keys = ON"))
        t = SmartTask(task_code="TSK-FK-1", title="FK Task", task_type="System Generated", priority="High", status="Pending")
        imp_fk = ImportFile(import_file_code="IMP-FK-1", company_name="Co", supplier_name="Sup", is_active=True)
        sup_fk = Supplier(
            supplier_code="SUP-FK-1",
            company_name="Sup",
            supplier_type="Manufacturer",
            registration_type="CargoX",
            foreign_exporter_id="EXP-FK",
            foreign_exporter_country="Germany",
            foreign_exporter_country_code="DE",
            address="Berlin",
            is_active=True,
        )
        fk_db.add_all([t, imp_fk, sup_fk])
        fk_db.flush()
        cn_fk = SupplierInvoice(
            supplier_id=sup_fk.supplier_id,
            import_file_id=imp_fk.import_file_id,
            invoice_role="CREDIT_NOTE",
            invoice_number="CN-FK-1",
            normalized_invoice_number="CN-FK-1",
            currency_code="USD",
            computed_total_fx=Decimal("100.00"),
            approval_status="APPROVED",
            is_active=True,
        )
        fk_db.add(cn_fk)
        fk_db.flush()
        fk_db.execute(
            text(
                """
                UPDATE supplier_refunds
                SET smart_task_id = :tid, credit_note_invoice_id = :cid, carried_to_import_file_id = :fid
                WHERE refund_code='REF-2026-001'
                """
            ),
            {"tid": t.task_id, "cid": cn_fk.invoice_id, "fid": imp_fk.import_file_id},
        )
        fk_db.commit()
        fk_db.execute(text("PRAGMA foreign_keys = ON"))
        fk_db.execute(text("DELETE FROM smart_tasks WHERE task_id = :tid"), {"tid": t.task_id})
        fk_db.execute(text("DELETE FROM supplier_invoices WHERE invoice_id = :cid"), {"cid": cn_fk.invoice_id})
        fk_db.execute(text("DELETE FROM import_files WHERE import_file_id = :fid"), {"fid": imp_fk.import_file_id})
        fk_db.commit()
        row_after_fk = fk_db.execute(
            text(
                "SELECT smart_task_id, credit_note_invoice_id, carried_to_import_file_id FROM supplier_refunds WHERE refund_code='REF-2026-001'"
            )
        ).one()
        assert row_after_fk == (None, None, None)

    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        # Downgrade -> columns removed, row preserved
        command.downgrade(cfg, prev_rev)
        insp = inspect(conn)
        cols_after_down = {c["name"] for c in insp.get_columns("supplier_refunds")}
        assert expected_cols.isdisjoint(cols_after_down)
        assert conn.execute(text("SELECT COUNT(*) FROM supplier_refunds WHERE refund_code='REF-2026-001'")).scalar_one() == 1

        # Re-upgrade -> columns restored, row still preserved
        command.upgrade(cfg, target_rev)
        insp = inspect(conn)
        cols_after_up2 = {c["name"] for c in insp.get_columns("supplier_refunds")}
        assert expected_cols.issubset(cols_after_up2)
        assert conn.execute(text("SELECT COUNT(*) FROM supplier_refunds WHERE refund_code='REF-2026-001'")).scalar_one() == 1

    engine.dispose()


def test_legacy_null_settlement_type_cannot_auto_close_or_bypass_approval(env):
    """FIX-05: Uncategorized (settlement_type IS NULL) refunds must never auto-close or bypass D02 approval."""
    from modules.supplier_refunds.service import summary_for_file

    client: TestClient = env["client"]
    db = env["db"]
    log_h = env["headers"]["logistics"]
    fin_h = env["headers"]["finance"]

    refund_id = _create_refund(env, actor="System", amount=2000.0)
    row = db.query(SupplierRefund).filter(SupplierRefund.refund_id == refund_id).one()
    assert row.settlement_type is None
    notif_id = row.alert_notification_id
    task_id = row.smart_task_id
    assert notif_id is not None and task_id is not None

    # 1. Full /receive (received_amount == amount, close_refund=False) must NOT auto-close
    r_full = client.post(
        f"/api/v1/supplier-refunds/{refund_id}/receive",
        json={"received_amount": 2000.0, "close_refund": False, "notes": "Full wire received"},
        headers=log_h,
    )
    assert r_full.status_code == 200
    assert r_full.json()["status"] == "RECEIVED"
    assert r_full.json()["closed_date"] is None
    assert r_full.json()["settlement_type"] is None

    # 2. /receive with close_refund=True must STILL NOT auto-close (field tolerated for backwards compat)
    r_flag = client.post(
        f"/api/v1/supplier-refunds/{refund_id}/receive",
        json={
            "received_amount": 2000.0,
            "close_refund": True,
            "notes": "Attempt legacy close_refund flag",
            "expected_version": r_full.json()["version"],
        },
        headers=log_h,
    )
    assert r_flag.status_code == 200
    assert r_flag.json()["status"] == "RECEIVED"
    assert r_flag.json()["closed_date"] is None
    assert r_flag.json()["settlement_type"] is None

    # Alert & SmartTask remain open
    db.expire_all()
    notif = db.query(SystemNotification).filter(SystemNotification.notification_id == notif_id).one()
    task = db.query(SmartTask).filter(SmartTask.task_id == task_id).one()
    assert notif.is_read is False
    assert task.status == "Pending"

    # 3. summary_for_file and closure precheck still count uncategorized RECEIVED refund as open
    summary = summary_for_file(db, env["imp1"].import_file_id)
    assert summary["open_count"] == 1
    assert summary["open_amount_by_currency"] == {"USD": 2000.0}
    pre = get_closure_precheck_service(db, env["imp1"].import_file_id)
    assert pre.checklist_status["supplier_refunds_settled"] is False
    assert len(pre.open_supplier_refunds) == 1

    # 4. /close without settlement_type / finance approval is REJECTED (both logistics & finance)
    for headers in (log_h, fin_h):
        r_close_null = client.post(
            f"/api/v1/supplier-refunds/{refund_id}/close",
            json={"notes": "Try legacy close", "expected_version": r_flag.json()["version"]},
            headers=headers,
        )
        assert r_close_null.status_code == 422
        assert r_close_null.json()["detail"]["code"] == "SUPPLIER_REFUND_SETTLEMENT_REQUIRED"

    db.expire_all()
    still_open = db.query(SupplierRefund).filter(SupplierRefund.refund_id == refund_id).one()
    assert still_open.status == "RECEIVED"
    assert still_open.closed_date is None
    assert still_open.settlement_type is None

    # 5. Properly proposed + attached + SoD-approved D02 refund still closes cleanly
    r_up = client.post(
        f"/api/v1/supplier-refunds/{refund_id}/attachment",
        files={"file": ("swift_evidence.pdf", b"%PDF-1.4\nok", "application/pdf")},
        params={"expected_version": r_flag.json()["version"]},
        headers=log_h,
    )
    assert r_up.status_code == 200
    r_prop = client.post(
        f"/api/v1/supplier-refunds/{refund_id}/propose-settlement",
        json={"settlement_type": "REFUND", "expected_version": r_up.json()["version"]},
        headers=log_h,
    )
    assert r_prop.status_code == 200

    # Before finance approval, /close is still refused with SUPPLIER_REFUND_APPROVAL_REQUIRED
    r_close_unapproved = client.post(
        f"/api/v1/supplier-refunds/{refund_id}/close",
        json={"expected_version": r_prop.json()["version"]},
        headers=fin_h,
    )
    assert r_close_unapproved.status_code == 422
    assert r_close_unapproved.json()["detail"]["code"] == "SUPPLIER_REFUND_APPROVAL_REQUIRED"

    r_app = client.post(
        f"/api/v1/supplier-refunds/{refund_id}/approve-settlement",
        json={"notes": "Approved per bank credit", "expected_version": r_prop.json()["version"]},
        headers=fin_h,
    )
    assert r_app.status_code == 200
    assert r_app.json()["status"] == "CLOSED"
    assert r_app.json()["is_finance_approved"] is True
    assert r_app.json()["closed_date"] is not None

    summary_after = summary_for_file(db, env["imp1"].import_file_id)
    assert summary_after["open_count"] == 0
    assert summary_after["open_amount_by_currency"] == {}

    db.expire_all()
    assert db.query(SystemNotification).filter(SystemNotification.notification_id == notif_id).one().is_read is True
    assert db.query(SmartTask).filter(SmartTask.task_id == task_id).one().status == "Completed"


def test_legacy_null_settlement_type_with_finance_approved_at_still_blocked(env):
    """Defensive: even a malformed row with settlement_type IS NULL and finance_approved_at set stays open and cannot /close."""
    from modules.supplier_refunds.service import summary_for_file

    client: TestClient = env["client"]
    db = env["db"]
    fin_h = env["headers"]["finance"]

    refund_id = _create_refund(env, actor="System", amount=750.0)
    row = db.query(SupplierRefund).filter(SupplierRefund.refund_id == refund_id).one()
    row.status = "RECEIVED"
    row.received_amount = 750.0
    row.received_date = date.today()
    row.settlement_type = None
    row.finance_approved_at = datetime.now(timezone.utc)
    row.finance_approved_by = "legacy_user"
    db.commit()

    summary = summary_for_file(db, env["imp1"].import_file_id)
    assert summary["open_count"] == 1
    assert summary["open_amount_by_currency"] == {"USD": 750.0}

    r_close = client.post(
        f"/api/v1/supplier-refunds/{refund_id}/close",
        json={"notes": "Attempt close without settlement_type"},
        headers=fin_h,
    )
    assert r_close.status_code == 422
    assert r_close.json()["detail"]["code"] == "SUPPLIER_REFUND_SETTLEMENT_REQUIRED"


def test_is_open_supplier_refund_flags_missing_settlement_type(env):
    """FIX-05 follow-up: align _is_open_supplier_refund with summary_for_file without trapping pre-D02 CLOSED rows."""
    from modules.file_closure.file_closure_audit_service import _is_open_supplier_refund
    from modules.supplier_refunds.service import summary_for_file

    approved_ts = "2026-12-29T12:00:00+00:00"
    assert _is_open_supplier_refund({"status": "DUE", "settlement_type": None, "finance_approved_at": None}) is True
    assert _is_open_supplier_refund({"status": "REQUESTED", "settlement_type": None, "finance_approved_at": None}) is True
    assert _is_open_supplier_refund({"status": "RECEIVED", "settlement_type": "REFUND", "finance_approved_at": None}) is True
    assert _is_open_supplier_refund({"status": "RECEIVED", "settlement_type": None, "finance_approved_at": approved_ts}) is True
    assert _is_open_supplier_refund({"status": "RECEIVED", "settlement_type": "", "finance_approved_at": approved_ts}) is True
    assert _is_open_supplier_refund({"status": "RECEIVED", "settlement_type": "   ", "finance_approved_at": approved_ts}) is True
    assert _is_open_supplier_refund({"status": "RECEIVED", "settlement_type": "REFUND", "finance_approved_at": approved_ts}) is False
    # Pre-D02 legitimately CLOSED rows with settlement_type=NULL must NOT be trapped open.
    assert _is_open_supplier_refund({"status": "CLOSED", "settlement_type": None, "finance_approved_at": None}) is False
    assert _is_open_supplier_refund({"status": "CLOSED", "settlement_type": None, "finance_approved_at": approved_ts}) is False
    assert _is_open_supplier_refund({"status": "CLOSED", "settlement_type": "", "finance_approved_at": approved_ts}) is False
    assert _is_open_supplier_refund({"status": "CLOSED", "settlement_type": "REFUND", "finance_approved_at": approved_ts}) is False

    # End-to-end check asserting exact agreement between summary_for_file and closure precheck
    # (DB CHECK constraint allows only NULL or valid settlement types, never empty string).
    db = env["db"]
    cases = [
        ("RECEIVED", None, True),
        ("CLOSED", None, False),
    ]
    for malformed_status, stype, expected_open in cases:
        refund_id = _create_refund(env, actor="System", amount=300.0)
        row = db.query(SupplierRefund).filter(SupplierRefund.refund_id == refund_id).one()
        row.status = malformed_status
        row.received_amount = 300.0
        row.received_date = date.today()
        row.settlement_type = stype
        row.finance_approved_at = datetime.now(timezone.utc)
        row.finance_approved_by = "legacy_user"
        db.commit()

        summary = summary_for_file(db, env["imp1"].import_file_id)
        pre = get_closure_precheck_service(db, env["imp1"].import_file_id)
        expected_count = 1 if expected_open else 0
        assert summary["open_count"] == expected_count
        assert len(pre.open_supplier_refunds) == summary["open_count"]
        assert pre.checklist_status["supplier_refunds_settled"] is (not expected_open)
        if expected_open:
            assert any(r["refund_id"] == refund_id for r in pre.open_supplier_refunds)

        # Clean up so each iteration tests its case independently
        row.is_active = False
        db.commit()

