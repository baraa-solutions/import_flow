"""
T24 + T13 Regression & Verification Suite for Financial Approval Audit Fields.

Covers:
1. Token-derived actor enforcement & payload-spoofing immunity across all
   Payment Request, Import Budget, Variance/Sync/Threshold, and SWIFT review/reconcile endpoints.
2. Empty, whitespace, and ``None`` ``created_by`` / ``updated_by`` normalization across
   all service and repository create/update/approve/disburse/reconcile/clone/delete/restore/sync/override paths.
3. T13 legacy-row tolerance: existing DB rows with ``created_by = NULL`` and ``updated_by = NULL``
   serialize cleanly through all response schemas and GET endpoints without HTTP 500, and subsequent
   mutations preserve ``created_by = NULL`` while populating ``updated_by``.
"""
from datetime import date, timedelta
import importlib

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text

import modules.auth.permissions as auth_permissions
import modules.financial_approval.repository as repo
import modules.financial_approval.service as service
from database.database import get_db
from modules.auth.permissions import invalidate_permission_cache
from modules.auth.security import create_access_token, hash_password
from modules.auth.seed_rbac import seed_rbac
from modules.financial_approval.model import (
    BudgetVarianceLog,
    BudgetVarianceSetting,
    ImportBudgetApproval,
    OcrCorrectionsLog,
    PaymentRequestSession,
    SwiftExtractionBatch,
)
from modules.financial_approval.schemas import (
    BudgetVarianceLogResponse,
    BudgetVarianceSettingResponse,
    CloneImportBudgetRequest,
    ClonePaymentRequestRequest,
    ImportBudgetCreate,
    ImportBudgetResponse,
    ImportBudgetUpdate,
    PaymentRequestCreate,
    PaymentRequestResponse,
    PaymentRequestUpdate,
    SmartSwiftReconcileRequest,
    SwiftBatchConfirmRequest,
    SwiftBatchReconcileRequest,
    SwiftBatchResponse,
    SwiftFieldUpdateRequest,
    SwiftReconciliationRequest,
)
from modules.users.model import Role, User
from test_phase02_support import (
    make_session,
    seed_budget,
    seed_consultation,
    seed_file,
    seed_rate,
)

fa_router = importlib.import_module("modules.financial_approval.router")
BASE = "/api/v1/financial-approval"

SWIFT_TEXT = """
(1:F01ARAIEGCXXXXX.SN...ISN.)(2:I103CITIUS33XXXXN)(3:(108:XXXXX))(4:
:2O/TRANSACTION REFERENCE NUMBER
FT/26228/AUD99
:2BB/BANKOPERATIONCODE
:CRED
:B2A/Value Date,CCY,Amount
260818U5D1500,00
:5OK/ORDERING CUST
/EG780057004001017153610010101
SCAS FOR CONSTRUCTION
57A/Accountwith Bank
PCBCCNBJJSS
59/BeneficiaryCustomer
/32250198613609841015
Audit Supplier
7O/DETAILS OFPAYMENT
PI-001
ZA/DETAILS OF CHARGES
:SHA
"""


@pytest.fixture
def db():
    session = make_session()
    seed_rate(session, "EGP", 1.0, base=True)
    seed_rate(session, "USD", 50.0)
    seed_rate(session, "EUR", 55.0)
    invalidate_permission_cache()
    try:
        yield session
    finally:
        invalidate_permission_cache()
        session.close()


@pytest.fixture
def api(db, monkeypatch):
    monkeypatch.setattr(auth_permissions, "ALLOW_DEV_AUTH_BYPASS", False)
    seed_rbac(db)
    app = FastAPI()
    app.include_router(fa_router.router)

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app, raise_server_exceptions=False)


def _user(db, username: str, role_code: str) -> User:
    role = db.query(Role).filter(Role.role_code == role_code).one()
    user = User(
        username=username,
        email=f"{username}@test.com",
        full_name=username,
        hashed_password=hash_password("Password123"),
        role=role.role_code,
        role_id=role.role_id,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _bearer(user: User) -> dict:
    return {"Authorization": f"Bearer {create_access_token({'sub': str(user.user_id), 'role': user.role})}"}


def _payment_schema(**extra) -> PaymentRequestCreate:
    return PaymentRequestCreate(
        title=extra.pop("title", "Audit Test Payment"),
        supplier_name=extra.pop("supplier_name", "Audit Supplier"),
        payment_type=extra.pop("payment_type", "FINAL_SETTLEMENT"),
        requested_amount=extra.pop("requested_amount", 1500.0),
        currency_code=extra.pop("currency_code", "USD"),
        exchange_rate=extra.pop("exchange_rate", 50.0),
        due_date=extra.pop("due_date", date.today() + timedelta(days=7)),
        request_date=extra.pop("request_date", date(2026, 8, 10)),
        **extra,
    )


def _budget_schema(**extra) -> ImportBudgetCreate:
    return ImportBudgetCreate(
        title=extra.pop("title", "Audit Test Budget"),
        exchange_rate=extra.pop("exchange_rate", 50.0),
        invoice_amount_foreign=extra.pop("invoice_amount_foreign", 1000.0),
        invoice_currency=extra.pop("invoice_currency", "USD"),
        freight_cost_foreign=extra.pop("freight_cost_foreign", 200.0),
        freight_currency=extra.pop("freight_currency", "USD"),
        customs_duties_egp=extra.pop("customs_duties_egp", 5000.0),
        clearance_inland_egp=extra.pop("clearance_inland_egp", 1500.0),
        **extra,
    )


# ─── 1. API Token-Derived Actor & Spoof Resistance Across All Flows ──────────


def test_api_payment_request_full_lifecycle_audit_actors(api, db):
    creator = _user(db, "pay_creator", "FINANCE_OFFICER")
    editor = _user(db, "pay_editor", "FINANCE_OFFICER")
    approver = _user(db, "pay_approver", "GENERAL_MANAGER")
    payer = _user(db, "pay_disburser", "GENERAL_MANAGER")
    cloner = _user(db, "pay_cloner", "FINANCE_OFFICER")
    deleter = _user(db, "pay_deleter", "FINANCE_OFFICER")
    restorer = _user(db, "pay_restorer", "FINANCE_OFFICER")

    # Create (attempt to spoof created_by / updated_by in JSON body)
    resp = api.post(
        f"{BASE}/payment-requests",
        headers=_bearer(creator),
        json={
            "title": "Lifecycle Payment",
            "supplier_name": "Audit Supplier",
            "payment_type": "Against B/L",
            "requested_amount": 1500.0,
            "currency_code": "USD",
            "exchange_rate": 50.0,
            "due_date": str(date.today() + timedelta(days=7)),
            "created_by": "spoofed_creator",
            "updated_by": "spoofed_updater",
        },
    )
    assert resp.status_code == 201, resp.text
    pid = resp.json()["payment_id"]
    assert resp.json()["created_by"] == "pay_creator"
    assert resp.json()["updated_by"] is None

    # Update (attempt to spoof created_by / updated_by)
    upd = api.put(
        f"{BASE}/payment-requests/{pid}",
        headers=_bearer(editor),
        json={"notes": "Updated notes", "created_by": "spoofed", "updated_by": "spoofed"},
    )
    assert upd.status_code == 200, upd.text
    assert upd.json()["created_by"] == "pay_creator"
    assert upd.json()["updated_by"] == "pay_editor"

    # Approve
    app_resp = api.post(f"{BASE}/payment-requests/{pid}/approve", headers=_bearer(approver))
    assert app_resp.status_code == 200, app_resp.text
    assert app_resp.json()["created_by"] == "pay_creator"
    assert app_resp.json()["updated_by"] == "pay_approver"

    # Pay / Disburse
    pay_resp = api.post(
        f"{BASE}/payment-requests/{pid}/pay",
        headers=_bearer(payer),
        params={"swift_reference_no": "SWF-AUD-PAY-1"},
    )
    assert pay_resp.status_code == 200, pay_resp.text
    assert pay_resp.json()["created_by"] == "pay_creator"
    assert pay_resp.json()["updated_by"] == "pay_disburser"

    # Clone (new Draft must set created_by=cloner, updated_by=None)
    clone_resp = api.post(
        f"{BASE}/payment-requests/{pid}/clone",
        headers=_bearer(cloner),
        json={"unlink_import_file": True},
    )
    assert clone_resp.status_code == 201, clone_resp.text
    cloned_id = clone_resp.json()["payment_id"]
    assert clone_resp.json()["created_by"] == "pay_cloner"
    assert clone_resp.json()["updated_by"] is None

    # Soft delete & Restore on the cloned Draft
    del_resp = api.delete(f"{BASE}/payment-requests/{cloned_id}", headers=_bearer(deleter))
    assert del_resp.status_code == 204, del_resp.text
    row = db.query(PaymentRequestSession).filter_by(payment_id=cloned_id).one()
    assert row.is_active is False
    assert row.created_by == "pay_cloner"
    assert row.updated_by == "pay_deleter"

    res_resp = api.post(f"{BASE}/payment-requests/{cloned_id}/restore", headers=_bearer(restorer))
    assert res_resp.status_code == 200, res_resp.text
    db.refresh(row)
    assert row.is_active is True
    assert row.created_by == "pay_cloner"
    assert row.updated_by == "pay_restorer"


def test_api_reconcile_swift_and_smart_reconcile_audit_actors(api, db):
    creator = _user(db, "rec_creator", "FINANCE_OFFICER")
    approver = _user(db, "rec_approver", "GENERAL_MANAGER")
    reconciler1 = _user(db, "rec_actor_1", "FINANCE_OFFICER")
    reconciler2 = _user(db, "rec_actor_2", "FINANCE_OFFICER")
    reconciler3 = _user(db, "rec_actor_3", "FINANCE_OFFICER")

    # 1. Direct /reconcile-swift
    p1 = service.create_payment_request_service(db, _payment_schema(title="Direct Reconcile"), current_user_name=creator.username)
    service.approve_payment_request_service(db, p1.payment_id, current_user_name=approver.username)
    r1 = api.post(
        f"{BASE}/payment-requests/{p1.payment_id}/reconcile-swift",
        headers=_bearer(reconciler1),
        json={
            "swift_reference_no": "SWF-DIR-001",
            "swift_receipt_date": "2026-08-14",
            "swift_transferred_amount": 1500.0,
            "swift_transferred_currency": "USD",
        },
    )
    assert r1.status_code == 200, r1.text
    assert r1.json()["created_by"] == "rec_creator"
    assert r1.json()["updated_by"] == "rec_actor_1"

    # 2. /swift/smart-reconcile (auto_execute=True)
    p2 = service.create_payment_request_service(db, _payment_schema(title="Smart Reconcile Auto"), current_user_name=creator.username)
    service.approve_payment_request_service(db, p2.payment_id, current_user_name=approver.username)
    r2 = api.post(
        f"{BASE}/swift/smart-reconcile",
        headers=_bearer(reconciler2),
        json={
            "payment_id": p2.payment_id,
            "swift_reference_no": "SWF-SMRT-002",
            "swift_receipt_date": "2026-08-14",
            "swift_transferred_amount": 1500.0,
            "swift_transferred_currency": "USD",
            "auto_execute": True,
        },
    )
    assert r2.status_code == 200, r2.text
    assert r2.json()["updated_by"] == "rec_actor_2"

    # 3. /swift/smart-reconcile (auto_execute=False)
    p3 = service.create_payment_request_service(db, _payment_schema(title="Smart Reconcile NonAuto"), current_user_name=creator.username)
    service.approve_payment_request_service(db, p3.payment_id, current_user_name=approver.username)
    r3 = api.post(
        f"{BASE}/swift/smart-reconcile",
        headers=_bearer(reconciler3),
        json={
            "payment_id": p3.payment_id,
            "swift_reference_no": "SWF-SMRT-003",
            "swift_receipt_date": "2026-08-14",
            "swift_transferred_amount": 1500.0,
            "swift_transferred_currency": "USD",
            "auto_execute": False,
        },
    )
    assert r3.status_code == 200, r3.text
    assert r3.json()["updated_by"] == "rec_actor_3"


@pytest.mark.parametrize("auto_execute", [True, False])
def test_api_swift_batch_reconcile_sets_updated_by_from_token(api, db, auto_execute):
    creator = _user(db, f"bat_creator_{auto_execute}", "FINANCE_OFFICER")
    reviewer = _user(db, f"bat_reviewer_{auto_execute}", "FINANCE_OFFICER")
    reconciler = _user(db, f"bat_reconciler_{auto_execute}", "GENERAL_MANAGER")

    p = service.create_payment_request_service(
        db, _payment_schema(title=f"Batch Recon {auto_execute}"), current_user_name=creator.username
    )
    service.approve_payment_request_service(db, p.payment_id, current_user_name=creator.username)

    batch_resp = service.extract_swift_for_review_service(db, SWIFT_TEXT, "s.txt", "Text File")
    upd_date = api.put(
        f"{BASE}/swift/review-batch/{batch_resp.batch_id}/field/value_date",
        headers=_bearer(reviewer),
        json={"value": "2026-08-18", "user_name": "spoof_editor"},
    )
    assert upd_date.status_code == 200, upd_date.text

    upd_ref = api.put(
        f"{BASE}/swift/review-batch/{batch_resp.batch_id}/field/transaction_reference",
        headers=_bearer(reviewer),
        json={"value": f"FT/26228/AUD_{auto_execute}", "user_name": "spoof_editor"},
    )
    assert upd_ref.status_code == 200, upd_ref.text

    conf = api.post(
        f"{BASE}/swift/review-batch/{batch_resp.batch_id}/confirm",
        headers=_bearer(reviewer),
        json={"user_name": "spoof_reviewer"},
    )
    assert conf.status_code == 200, conf.text
    assert conf.json()["batch"]["reviewed_by"] == reviewer.username

    rec = api.post(
        f"{BASE}/swift/review-batch/{batch_resp.batch_id}/reconcile",
        headers=_bearer(reconciler),
        json={"payment_id": p.payment_id, "auto_execute": auto_execute, "user_name": "spoof_reconciler"},
    )
    assert rec.status_code == 200, rec.text
    data = rec.json()
    assert data["created_by"] == creator.username
    assert data["updated_by"] == reconciler.username

    db_item = db.query(PaymentRequestSession).filter_by(payment_id=p.payment_id).one()
    assert db_item.updated_by == reconciler.username


def test_api_import_budget_full_lifecycle_audit_actors(api, db):
    creator = _user(db, "bgt_creator", "FINANCE_OFFICER")
    editor = _user(db, "bgt_editor", "FINANCE_OFFICER")
    approver = _user(db, "bgt_approver", "GENERAL_MANAGER")
    syncer = _user(db, "bgt_syncer", "FINANCE_OFFICER")
    overrider = _user(db, "bgt_overrider", "FINANCE_OFFICER")
    cloner = _user(db, "bgt_cloner", "FINANCE_OFFICER")
    deleter = _user(db, "bgt_deleter", "FINANCE_OFFICER")
    restorer = _user(db, "bgt_restorer", "FINANCE_OFFICER")
    admin = _user(db, "bgt_admin", "ADMIN")

    imp = seed_file(db, import_file_code="IMP-AUD-BGT-1")
    seed_consultation(db, imp.import_file_id, duties=5000.0, fees=1500.0)

    # Create (spoof ignored)
    c_resp = api.post(
        f"{BASE}/import-budgets",
        headers=_bearer(creator),
        json={
            "title": "Audit Budget Lifecycle",
            "import_file_id": imp.import_file_id,
            "exchange_rate": 50.0,
            "invoice_amount_foreign": 1000.0,
            "invoice_currency": "USD",
            "freight_cost_foreign": 200.0,
            "freight_currency": "USD",
            "customs_duties_egp": 5000.0,
            "clearance_inland_egp": 1500.0,
            "created_by": "spoof_creator",
            "updated_by": "spoof_updater",
        },
    )
    assert c_resp.status_code == 201, c_resp.text
    bid = c_resp.json()["budget_id"]
    assert c_resp.json()["created_by"] == "bgt_creator"
    assert c_resp.json()["updated_by"] is None

    # Update (spoof approved_by / updated_by ignored)
    u_resp = api.put(
        f"{BASE}/import-budgets/{bid}",
        headers=_bearer(editor),
        json={"notes": "Budget edited", "approved_by": "spoof_approver", "updated_by": "spoof_updater"},
    )
    assert u_resp.status_code == 200, u_resp.text
    assert u_resp.json()["created_by"] == "bgt_creator"
    assert u_resp.json()["updated_by"] == "bgt_editor"
    assert u_resp.json()["approved_by"] is None

    # Approve (query param spoof ignored)
    a_resp = api.post(
        f"{BASE}/import-budgets/{bid}/approve",
        headers=_bearer(approver),
        params={"approved_by": "spoof_approver"},
    )
    assert a_resp.status_code == 200, a_resp.text
    assert a_resp.json()["created_by"] == "bgt_creator"
    assert a_resp.json()["approved_by"] == "bgt_approver"
    assert a_resp.json()["updated_by"] == "bgt_approver"

    # Trigger upstream variance (increases fees -> hard block on Approved budget)
    seed_consultation(db, imp.import_file_id, duties=5000.0, fees=9500.0)
    service.evaluate_and_record_budget_variance_service(db, imp.import_file_id, modified_by="upstream_user")

    # Override variance on original budget
    ov_resp = api.post(
        f"{BASE}/import-budgets/{bid}/override-variance",
        headers=_bearer(overrider),
        json={"justification_note": "Valid operational increase approved by CFO"},
    )
    assert ov_resp.status_code == 200, ov_resp.text
    assert ov_resp.json()["updated_by"] == "bgt_overrider"
    assert ov_resp.json()["variance_overridden_by"] == "bgt_overrider"

    # Sync Approved budget -> supersedes old (updated_by=syncer) and creates REV2 (created_by=syncer, updated_by=syncer)
    s_resp = api.post(
        f"{BASE}/import-budgets/{bid}/sync",
        headers=_bearer(syncer),
        params={"justification_note": "Sync after upstream fee change"},
    )
    assert s_resp.status_code == 200, s_resp.text
    rev2 = s_resp.json()["budget"]
    assert rev2["created_by"] == "bgt_syncer"
    assert rev2["updated_by"] == "bgt_syncer"
    old_row = db.query(ImportBudgetApproval).filter_by(budget_id=bid).one()
    assert old_row.budget_status == "Superseded"
    assert old_row.updated_by == "bgt_syncer"

    # Clone
    cl_resp = api.post(
        f"{BASE}/import-budgets/{rev2['budget_id']}/clone",
        headers=_bearer(cloner),
        json={"unlink_import_file": True},
    )
    assert cl_resp.status_code == 201, cl_resp.text
    cloned_bid = cl_resp.json()["budget_id"]
    assert cl_resp.json()["created_by"] == "bgt_cloner"
    assert cl_resp.json()["updated_by"] is None

    # Soft delete & Restore
    del_resp = api.delete(f"{BASE}/import-budgets/{cloned_bid}", headers=_bearer(deleter))
    assert del_resp.status_code == 204, del_resp.text
    cloned_row = db.query(ImportBudgetApproval).filter_by(budget_id=cloned_bid).one()
    assert cloned_row.is_active is False
    assert cloned_row.updated_by == "bgt_deleter"

    res_resp = api.post(f"{BASE}/import-budgets/{cloned_bid}/restore", headers=_bearer(restorer))
    assert res_resp.status_code == 200, res_resp.text
    db.refresh(cloned_row)
    assert cloned_row.is_active is True
    assert cloned_row.updated_by == "bgt_restorer"

    # Update variance threshold setting
    thr_resp = api.put(
        f"{BASE}/settings/variance-threshold",
        headers=_bearer(admin),
        json={"threshold_percentage": 7.5},
    )
    assert thr_resp.status_code == 200, thr_resp.text
    assert thr_resp.json()["updated_by"] == "bgt_admin"


# ─── 2. Empty / Whitespace / None Actor Normalization Across All Services ────


@pytest.mark.parametrize("blank_actor", [None, "", "   ", "\t\n"])
def test_payment_request_services_reject_blank_or_none_audit_actors(db, blank_actor):
    created = service.create_payment_request_service(db, _payment_schema(), current_user_name=blank_actor)
    assert created.created_by == "System"
    assert created.updated_by is None

    updated = service.update_payment_request_service(
        db, created.payment_id, PaymentRequestUpdate(notes="Edit 1"), current_user_name=blank_actor
    )
    assert updated.updated_by == "System"

    approved = service.approve_payment_request_service(db, created.payment_id, current_user_name=blank_actor)
    assert approved.updated_by == "System"

    paid = service.execute_payment_service(
        db, created.payment_id, swift_reference_no=f"SWF-BLNK-{id(blank_actor)}", current_user_name=blank_actor
    )
    assert paid.updated_by == "System"

    cloned = service.clone_payment_request_service(
        db, created.payment_id, ClonePaymentRequestRequest(unlink_import_file=True), current_user_name=blank_actor
    )
    assert cloned.created_by == "System"
    assert cloned.updated_by is None

    service.soft_delete_payment_request_service(db, cloned.payment_id, current_user_name=blank_actor)
    row = db.query(PaymentRequestSession).filter_by(payment_id=cloned.payment_id).one()
    assert row.updated_by == "System"

    service.restore_payment_request_service(db, cloned.payment_id, current_user_name=blank_actor)
    db.refresh(row)
    assert row.updated_by == "System"


@pytest.mark.parametrize("blank_actor", [None, "", "   "])
def test_swift_reconcile_services_reject_blank_or_none_audit_actors(db, blank_actor):
    p1 = service.create_payment_request_service(db, _payment_schema(title="Blank Rec 1"), current_user_name="fin_a")
    service.approve_payment_request_service(db, p1.payment_id, current_user_name="gm_a")
    r1 = service.reconcile_swift_service(
        db,
        p1.payment_id,
        SwiftReconciliationRequest(
            swift_reference_no=f"SWF-R1-{p1.payment_id}",
            swift_receipt_date=date(2026, 8, 14),
            swift_transferred_amount=1500.0,
            swift_transferred_currency="USD",
        ),
        current_user_name=blank_actor,
    )
    assert r1.updated_by == "System"

    p2 = service.create_payment_request_service(db, _payment_schema(title="Blank Smart Rec"), current_user_name="fin_a")
    service.approve_payment_request_service(db, p2.payment_id, current_user_name="gm_a")
    r2 = service.smart_reconcile_swift_service(
        db,
        SmartSwiftReconcileRequest(
            payment_id=p2.payment_id,
            swift_reference_no=f"SWF-R2-{p2.payment_id}",
            swift_receipt_date=date(2026, 8, 14),
            swift_transferred_amount=1500.0,
            swift_transferred_currency="USD",
            auto_execute=False,
        ),
        current_user_name=blank_actor,
    )
    assert r2.updated_by == "System"

    p3 = service.create_payment_request_service(db, _payment_schema(title="Blank Batch Rec"), current_user_name="fin_a")
    service.approve_payment_request_service(db, p3.payment_id, current_user_name="gm_a")
    batch = service.extract_swift_for_review_service(db, SWIFT_TEXT, "s.txt", "Text File")
    service.update_swift_batch_field_service(
        db, batch.batch_id, "value_date", SwiftFieldUpdateRequest(value="2026-08-18"), acting_user=blank_actor
    )
    service.update_swift_batch_field_service(
        db,
        batch.batch_id,
        "transaction_reference",
        SwiftFieldUpdateRequest(value=f"FT/BLNK/{p3.payment_id}"),
        acting_user=blank_actor,
    )
    log_row = db.query(OcrCorrectionsLog).filter_by(batch_id=batch.batch_id).first()
    assert log_row.corrected_by == "System"

    conf = service.confirm_swift_batch_review_service(db, batch.batch_id, SwiftBatchConfirmRequest(), acting_user=blank_actor)
    assert conf.batch.reviewed_by == "System"

    r3 = service.reconcile_reviewed_batch_service(
        db, batch.batch_id, SwiftBatchReconcileRequest(payment_id=p3.payment_id, auto_execute=True), acting_user=blank_actor
    )
    assert r3.updated_by == "System"


@pytest.mark.parametrize("blank_actor", [None, "", "   "])
def test_budget_services_reject_blank_or_none_audit_actors(db, blank_actor):
    imp = seed_file(db)
    seed_consultation(db, imp.import_file_id, duties=5000.0, fees=1500.0)

    b = service.create_import_budget_service(db, _budget_schema(import_file_id=imp.import_file_id), current_user_name=blank_actor)
    assert b.created_by == "System"
    assert b.updated_by is None

    u = service.update_import_budget_service(db, b.budget_id, ImportBudgetUpdate(notes="Edit"), current_user_name=blank_actor)
    assert u.updated_by == "System"

    # Upstream variance check with blank actor
    seed_consultation(db, imp.import_file_id, duties=5000.0, fees=4000.0)
    logs = service.evaluate_and_record_budget_variance_service(db, imp.import_file_id, modified_by=blank_actor)
    assert len(logs) >= 1
    assert all(l.modified_by == "System" for l in logs)
    db.refresh(b)
    assert b.upstream_modified_by == "System"
    assert b.updated_by == "System"

    # Sync with user whose username is blank
    blank_user = User(user_id=888, username=blank_actor or "", role="ADMIN", is_active=True)
    ov = service.override_budget_variance_service(
        db, b.budget_id, current_user=blank_user, justification_note="Override valid reason"
    )
    assert ov.updated_by == "System"
    assert ov.variance_overridden_by == "System"

    ap = service.approve_import_budget_service(db, b.budget_id, approved_by=blank_actor)
    assert ap.approved_by == "Finance Manager"
    assert ap.updated_by == "Finance Manager"

    # Sync Approved budget -> creates REV2 with blank_user
    seed_consultation(db, imp.import_file_id, duties=5000.0, fees=8000.0)
    sync_res = service.sync_budget_with_upstream_service(
        db, b.budget_id, current_user=blank_user, override_justification="Sync override reason"
    )
    assert sync_res.budget.created_by == "System"
    assert sync_res.budget.updated_by == "System"
    db.refresh(b)
    assert b.updated_by == "System"

    cloned = service.clone_import_budget_service(
        db, sync_res.budget.budget_id, CloneImportBudgetRequest(unlink_import_file=True), current_user_name=blank_actor
    )
    assert cloned.created_by == "System"
    assert cloned.updated_by is None

    service.soft_delete_import_budget_service(db, cloned.budget_id, current_user_name=blank_actor)
    crow = db.query(ImportBudgetApproval).filter_by(budget_id=cloned.budget_id).one()
    assert crow.updated_by == "System"

    service.restore_import_budget_service(db, cloned.budget_id, current_user_name=blank_actor)
    db.refresh(crow)
    assert crow.updated_by == "System"

    setting = service.update_variance_threshold_service(db, 10.0, updated_by=blank_actor)
    assert setting.updated_by == "Admin"


def test_actor_whitespace_is_trimmed_and_repository_guards_blank(db):
    p = repo.add_payment_request(db, _payment_schema(), "PAY-2026-9901", "Draft", created_by="  ")
    assert p.created_by == "System"
    repo.apply_payment_changes(db, p, {"notes": "hi"}, p.version, updated_by="  fin_trim  ")
    assert p.updated_by == "fin_trim"
    repo.set_payment_active(db, p, False, updated_by="")
    assert p.updated_by == "System"

    b = repo.add_import_budget(db, _budget_schema(), "BGT-2026-9901", 50000.0, 10000.0, created_by="\t")
    assert b.created_by == "System"
    repo.apply_budget_changes(db, b, {"notes": "hi"}, b.version, updated_by="  bgt_trim  ")
    assert b.updated_by == "bgt_trim"
    repo.set_budget_active(db, b, False, updated_by="   ")
    assert b.updated_by == "System"
    db.commit()


def test_update_payment_request_derives_actor_from_current_user_when_name_omitted(db):
    p = service.create_payment_request_service(db, _payment_schema(), current_user_name="fin_orig")
    actor_user = User(user_id=777, username="  fin_from_user  ", role="ADMIN", is_active=True)
    updated = service.update_payment_request_service(
        db, p.payment_id, PaymentRequestUpdate(notes="Updated via current_user"), current_user_name=None, current_user=actor_user
    )
    assert updated.updated_by == "fin_from_user"


# ─── 3. T13 Legacy NULL created_by / updated_by Response Tolerance ───────────


def test_t13_legacy_null_audit_columns_serialize_cleanly_in_schemas_and_api(api, db):
    viewer = _user(db, "legacy_viewer", "AUDITOR_VIEWER")
    editor = _user(db, "legacy_editor", "FINANCE_OFFICER")

    # Insert legacy PaymentRequestSession and ImportBudgetApproval with NULL created_by & updated_by
    pay = PaymentRequestSession(
        payment_code="PAY-LEG-NULL-1",
        title="Legacy Payment Null Audit",
        supplier_name="Legacy Supplier",
        payment_type="Advance Payment",
        requested_amount=500.0,
        currency_code="USD",
        exchange_rate=50.0,
        requested_amount_egp=25000.0,
        due_date=date(2026, 9, 1),
        request_date=date(2026, 8, 1),
        status="Draft",
        is_active=True,
        created_by=None,
        updated_by=None,
    )
    bgt = ImportBudgetApproval(
        budget_code="BGT-LEG-NULL-1",
        title="Legacy Budget Null Audit",
        exchange_rate=50.0,
        invoice_amount_egp=50000.0,
        total_budget_egp=50000.0,
        budget_status="Pending Review",
        is_active=True,
        created_by=None,
        updated_by=None,
    )
    db.add_all([pay, bgt])
    db.commit()
    db.refresh(pay)
    db.refresh(bgt)

    # Explicitly verify NULL in SQL
    db.execute(text("UPDATE payment_request_sessions SET created_by = NULL, updated_by = NULL WHERE payment_id = :id"), {"id": pay.payment_id})
    db.execute(text("UPDATE import_budget_approvals SET created_by = NULL, updated_by = NULL WHERE budget_id = :id"), {"id": bgt.budget_id})
    db.commit()
    db.expire_all()

    # Direct Pydantic response model validation
    p_resp = PaymentRequestResponse.model_validate(db.get(PaymentRequestSession, pay.payment_id))
    assert p_resp.created_by is None
    assert p_resp.updated_by is None

    b_resp = ImportBudgetResponse.model_validate(db.get(ImportBudgetApproval, bgt.budget_id))
    assert b_resp.created_by is None
    assert b_resp.updated_by is None

    imp = seed_file(db)
    v_log = BudgetVarianceLog(
        budget_id=bgt.budget_id,
        import_file_id=imp.import_file_id,
        field_name="invoice_amount_egp",
        old_value=100.0,
        new_value=200.0,
        variance_amount=100.0,
        variance_percentage=100.0,
        threshold_percentage=5.0,
        is_hard_block=True,
        modified_by=None,
        resolved_by=None,
    )
    db.add(v_log)
    v_set = BudgetVarianceSetting(setting_key="legacy_test_key", setting_value="5.0", updated_by=None)
    db.add(v_set)
    s_batch = SwiftExtractionBatch(batch_code="SWF-LEG-1", raw_source_text="raw", reviewed_by=None)
    db.add(s_batch)
    db.commit()

    assert BudgetVarianceLogResponse.model_validate(v_log).modified_by is None
    assert BudgetVarianceSettingResponse.model_validate(v_set).updated_by is None
    assert SwiftBatchResponse.model_validate(s_batch).reviewed_by is None

    # API list & detail endpoints return 200 (never 500)
    r_pay_list = api.get(f"{BASE}/payment-requests", headers=_bearer(viewer))
    assert r_pay_list.status_code == 200, r_pay_list.text
    p_row = next(r for r in r_pay_list.json() if r["payment_code"] == "PAY-LEG-NULL-1")
    assert p_row["created_by"] is None and p_row["updated_by"] is None

    r_pay_get = api.get(f"{BASE}/payment-requests/{pay.payment_id}", headers=_bearer(viewer))
    assert r_pay_get.status_code == 200, r_pay_get.text
    assert r_pay_get.json()["created_by"] is None

    r_bgt_list = api.get(f"{BASE}/import-budgets", headers=_bearer(viewer))
    assert r_bgt_list.status_code == 200, r_bgt_list.text
    b_row = next(r for r in r_bgt_list.json() if r["budget_code"] == "BGT-LEG-NULL-1")
    assert b_row["created_by"] is None and b_row["updated_by"] is None

    r_bgt_get = api.get(f"{BASE}/import-budgets/{bgt.budget_id}", headers=_bearer(viewer))
    assert r_bgt_get.status_code == 200, r_bgt_get.text
    assert r_bgt_get.json()["created_by"] is None

    # Mutating a legacy row keeps created_by=None (does not fabricate historical creator) and sets updated_by
    r_pay_upd = api.put(
        f"{BASE}/payment-requests/{pay.payment_id}",
        headers=_bearer(editor),
        json={"notes": "Updated legacy payment"},
    )
    assert r_pay_upd.status_code == 200, r_pay_upd.text
    assert r_pay_upd.json()["created_by"] is None
    assert r_pay_upd.json()["updated_by"] == "legacy_editor"

    r_bgt_upd = api.put(
        f"{BASE}/import-budgets/{bgt.budget_id}",
        headers=_bearer(editor),
        json={"notes": "Updated legacy budget"},
    )
    assert r_bgt_upd.status_code == 200, r_bgt_upd.text
    assert r_bgt_upd.json()["created_by"] is None
    assert r_bgt_upd.json()["updated_by"] == "legacy_editor"
