"""
Batch 4 Stage 2 (PR-4B) tests:
- Consultation explicit approval + audit log + keeping overall_status intact
- Budget prefill picking latest approved consultation (not max()) + legacy Clearance Ready fallback
- Budget approval freezing consultation snapshot JSON
- Final Nafeza claim exemption resolution (APPLIED / NOT_APPLIED / PARTIAL), idempotent SmartTask,
  CL-03 payment block when incomplete, legacy NULL unblocked
- Immutable locked declaration (explicit lock, auto-lock on release, legacy released rows) -> 409 CC_DECLARATION_LOCKED
- Post-lock adjustments dual approval (Finance + GM/Admin), strict SoD (zero admin bypass),
  403-before-404 on approve/reject, reject guard on APPROVED, DB CHECK & ON DELETE SET NULL FKs
- Alembic migration roundtrip (e1f3a5b7c9d2 <-> d0e2f4a6b8c1) + double upgrade
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import database.models  # noqa: F401
import modules.auth.permissions as auth_permissions
from database.database import Base, get_db
from modules.audit_logs.model import AuditLog
from modules.auth.permissions import invalidate_permission_cache
from modules.auth.security import create_access_token, hash_password
from modules.auth.seed_rbac import seed_rbac
from modules.currencies.model import Currency, ExchangeRate
from modules.customs_clearance.model import CustomsClearanceRecord, CustomsDeclarationAdjustment
from modules.customs_clearance.router import router as clearance_router
from modules.customs_clearance.schemas import (
    CustomsClearanceUpdate,
    CustomsDutyPaymentSubmit,
    DutyPaymentSubmit,
    ExemptionResolutionSubmit,
    FinalDutyAssessmentSubmit,
    RevisedEstimateSubmit,
)
from modules.customs_clearance.service import (
    assess_final_customs_duties_service,
    record_customs_duty_payment_service,
    record_exemption_resolution_service,
    save_revised_estimate_service,
    submit_duty_payment_service,
    update_customs_clearance_service,
)
from modules.customs_consultation.model import CustomsConsultationSession
from modules.customs_consultation.router import router as consultation_router
from modules.customs_tariff.model import CustomsTariff, PreferentialAgreement
from modules.financial_approval.budget_variance_service import (
    approve_import_budget_service,
    get_budget_prefill_service,
)
from modules.financial_approval.model import ImportBudgetApproval
from modules.financial_settlement.landed_cost_simulation_service import (
    simulate_estimated_landed_cost_service,
)
from modules.import_companies.model import ImportCompany
from modules.import_files.model import ImportFile
from modules.purchase_orders.model import POLineItem, PurchaseOrder
from modules.smart_tasks.model import SmartTask
from modules.suppliers.model import Supplier
from modules.users.model import Role, User

REPO_ROOT = Path(__file__).resolve().parents[2]
PREV_REV = "d0e2f4a6b8c1"
HEAD_REV = "e1f3a5b7c9d2"


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setattr(auth_permissions, "ALLOW_DEV_AUTH_BYPASS", False)
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON;")
        cur.close()

    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    invalidate_permission_cache()

    db = SessionLocal()
    seed_rbac(db)
    db.add_all([
        Currency(currency_id=1, currency_code="EGP", currency_name="Egyptian Pound", currency_symbol="EGP", is_active=True),
        Currency(currency_id=2, currency_code="USD", currency_name="US Dollar", currency_symbol="$", is_active=True),
    ])
    db.flush()
    db.add(ExchangeRate(
        currency_id=2,
        commercial_rate=Decimal("50.0000"),
        customs_rate=Decimal("50.0000"),
        effective_date=date.today(),
    ))
    db.add(ImportCompany(
        company_id=1,
        importer_id="IMP-B4B-001",
        importer_name="Batch 4B Co",
        vat_id="222-333-444",
        registration_number="REG-B4B",
        address="Cairo",
        country="Egypt",
        importer_id_expiry=date(2030, 1, 1),
        vat_id_expiry=date(2030, 1, 1),
        registration_expiry=date(2030, 1, 1),
    ))
    db.add(Supplier(
        supplier_id=1,
        supplier_code="SUP-B4B-001",
        company_name="Supplier B4B GmbH",
        supplier_type="Manufacturer",
        registration_type="VAT",
        foreign_exporter_id="DE999888777",
        foreign_exporter_country="Germany",
        foreign_exporter_country_code="DE",
        address="Munich",
        email="b4b@supplier.de",
    ))
    db.flush()
    db.add(ImportFile(
        import_file_id=10,
        import_file_code="IMP-2026-B4B01",
        company_id=1,
        company_name="Batch 4B Co",
        supplier_id=1,
        supplier_name="Supplier B4B GmbH",
        incoterm_code="FOB",
        hs_code="84713000",
        status="Open",
        acid_number="1234567890123456789",
        acid_expiry_date=date.today() + timedelta(days=90),
        estimated_cost=10000.0,
        estimated_cost_currency="USD",
        is_active=True,
    ))
    db.commit()
    db.close()

    app = FastAPI()
    app.include_router(consultation_router)
    app.include_router(clearance_router)

    def _override_db():
        s = SessionLocal()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _override_db
    client = TestClient(app, raise_server_exceptions=False)

    yield {"engine": engine, "SessionLocal": SessionLocal, "client": client}

    invalidate_permission_cache()
    engine.dispose()


def _make_user(db, username: str, role_code: str) -> dict:
    role = db.query(Role).filter(Role.role_code == role_code).one()
    user = User(
        username=username,
        email=f"{username}@test.com",
        full_name=username,
        hashed_password=hash_password("Pass12345!"),
        role=role.role_code,
        role_id=role.role_id,
        is_active=True,
    )
    db.add(user)
    db.commit()
    token = create_access_token({"sub": str(user.user_id), "role": user.role})
    return {"Authorization": f"Bearer {token}"}


def _seed_clearance(db, *, import_file_id: int = 10, code: str = "CLR-2026-0001", **kwargs) -> CustomsClearanceRecord:
    defaults = dict(
        clearance_code=code,
        import_file_id=import_file_id,
        declaration_46_no="D46-2026-100",
        declaration_46_date=datetime.now(timezone.utc),
        status="Under Customs Clearance",
        owner="tester",
        is_active=True,
    )
    defaults.update(kwargs)
    rec = CustomsClearanceRecord(**defaults)
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return rec


# ---------------------------------------------------------------------------
# 1. Consultation approval + budget prefill (no max()) + snapshot freeze
# ---------------------------------------------------------------------------

def test_consultation_approve_endpoint_and_audit(env):
    SessionLocal = env["SessionLocal"]
    client = env["client"]
    db = SessionLocal()
    try:
        headers = _make_user(db, "gm_consult", "GENERAL_MANAGER")
        cs = CustomsConsultationSession(
            consultation_code="CON-2026-001",
            title="Study 1",
            import_file_id=10,
            overall_status="In Progress",
            estimated_duties_egp=12500.0,
            total_broker_fees_egp=3000.0,
            is_active=True,
        )
        db.add(cs)
        db.commit()
        db.refresh(cs)
        cid = cs.consultation_id
        cver = cs.version
    finally:
        db.close()

    # Unauthenticated -> 401
    assert client.post(f"/api/v1/customs-consultations/{cid}/approve").status_code == 401

    res = client.post(
        f"/api/v1/customs-consultations/{cid}/approve",
        params={"version": cver},
        headers=headers,
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["approved_by"] == "gm_consult"
    assert body["approved_at"] is not None
    assert body["overall_status"] == "In Progress"  # preserved intact

    db = SessionLocal()
    try:
        audit = (
            db.query(AuditLog)
            .filter(
                AuditLog.entity_type == "CustomsConsultationSession",
                AuditLog.entity_id == cid,
                AuditLog.action == "APPROVE",
            )
            .first()
        )
        assert audit is not None
        assert audit.performed_by == "gm_consult"
    finally:
        db.close()


def test_budget_prefill_latest_approved_and_snapshot_freeze(env):
    db = env["SessionLocal"]()
    try:
        t1 = datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone.utc)
        t2 = datetime(2026, 12, 5, 10, 0, 0, tzinfo=timezone.utc)

        # Higher duties but UNAPPROVED -> must NOT win over approved!
        cs_unapproved_high = CustomsConsultationSession(
            consultation_code="CON-HIGH-UNAPP",
            title="Unapproved High",
            import_file_id=10,
            overall_status="In Progress",
            estimated_duties_egp=999999.0,
            total_broker_fees_egp=50000.0,
            is_active=True,
        )
        cs_old_approved = CustomsConsultationSession(
            consultation_code="CON-APP-OLD",
            title="Old Approved",
            import_file_id=10,
            overall_status="Clearance Ready",
            estimated_duties_egp=20000.0,
            total_broker_fees_egp=4000.0,
            approved_at=t1,
            approved_by="alice",
            is_active=True,
        )
        cs_new_approved = CustomsConsultationSession(
            consultation_code="CON-APP-NEW",
            title="New Approved",
            import_file_id=10,
            overall_status="In Progress",
            estimated_duties_egp=15000.0,
            total_broker_fees_egp=2500.0,
            duty_breakdown_json={"with_exemption_total_duty_egp": 5000.0, "without_exemption_total_duty_egp": 15000.0},
            broker_name="Prime Broker",
            approved_at=t2,
            approved_by="bob",
            is_active=True,
        )
        db.add_all([cs_unapproved_high, cs_old_approved, cs_new_approved])
        db.commit()

        prefill = get_budget_prefill_service(db, 10)
        assert prefill.estimated_customs_duties_egp == 15000.0
        assert prefill.estimated_clearance_fees_egp == 2500.0
        assert prefill.broker_name == "Prime Broker"
        assert prefill.consultation_id == cs_new_approved.consultation_id
        assert prefill.consultation_source == "LATEST_APPROVED"
        assert prefill.consultation_approved_by == "bob"

        # Approve budget -> freezes consultation snapshot
        budget = ImportBudgetApproval(
            budget_code="BDG-2026-0001",
            title="Test Budget",
            import_file_id=10,
            invoice_amount_egp=500000.0,
            total_budget_egp=517500.0,
            budget_status="Pending Review",
            is_active=True,
        )
        db.add(budget)
        db.commit()

        approved_budget = approve_import_budget_service(db, budget.budget_id, approved_by="cfo")
        assert approved_budget.consultation_id == cs_new_approved.consultation_id
        assert approved_budget.consultation_snapshot_at is not None
        snap = approved_budget.consultation_snapshot_json
        assert snap["source"] == "LATEST_APPROVED"
        assert snap["estimated_duties_egp"] == 15000.0
        assert snap["duty_breakdown_json"]["with_exemption_total_duty_egp"] == 5000.0

        # Mutate consultation later -> frozen snapshot remains untouched
        cs_new_approved.estimated_duties_egp = 88888.0
        db.commit()
        db.refresh(approved_budget)
        assert approved_budget.consultation_snapshot_json["estimated_duties_egp"] == 15000.0
    finally:
        db.close()


def test_budget_prefill_legacy_clearance_ready_fallback(env):
    db = env["SessionLocal"]()
    try:
        older = CustomsConsultationSession(
            consultation_code="CON-LEG-1",
            title="Legacy Ready Older",
            import_file_id=10,
            overall_status="Clearance Ready",
            estimated_duties_egp=50000.0,
            total_broker_fees_egp=1000.0,
            updated_at=datetime(2026, 12, 1, 8, 0, 0, tzinfo=timezone.utc),
            is_active=True,
        )
        newer = CustomsConsultationSession(
            consultation_code="CON-LEG-2",
            title="Legacy Ready Newer",
            import_file_id=10,
            overall_status="Clearance Ready",
            estimated_duties_egp=12000.0,
            total_broker_fees_egp=2200.0,
            updated_at=datetime(2026, 12, 3, 8, 0, 0, tzinfo=timezone.utc),
            is_active=True,
        )
        unready_max = CustomsConsultationSession(
            consultation_code="CON-UNREADY-MAX",
            title="Unready Higher",
            import_file_id=10,
            overall_status="Pending Review",
            estimated_duties_egp=777777.0,
            total_broker_fees_egp=99999.0,
            is_active=True,
        )
        db.add_all([older, newer, unready_max])
        db.commit()

        prefill = get_budget_prefill_service(db, 10)
        assert prefill.consultation_id == newer.consultation_id
        assert prefill.consultation_source == "LEGACY_CLEARANCE_READY"
        assert prefill.estimated_customs_duties_egp == 12000.0
        assert prefill.estimated_clearance_fees_egp == 2200.0
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 2. Final Nafeza claim exemption resolution (CL-02 / CL-03)
# ---------------------------------------------------------------------------

def test_exemption_resolution_validation_idempotent_task_and_payment_guard(env):
    db = env["SessionLocal"]()
    try:
        rec = _seed_clearance(db)

        # Missing reason on NOT_APPLIED -> 422 CC_EXEMPTION_REASON_REQUIRED
        with pytest.raises(HTTPException) as exc1:
            record_exemption_resolution_service(
                db,
                rec.customs_clearance_id,
                ExemptionResolutionSubmit(
                    version=rec.version,
                    exemption_resolution_status="NOT_APPLIED",
                    exemption_not_applied_reason="   ",
                    exemption_difference_egp=5000.0,
                ),
                user="customs1",
            )
        assert exc1.value.status_code == 422
        assert exc1.value.detail["code"] == "CC_EXEMPTION_REASON_REQUIRED"

        # Missing difference_egp on PARTIAL -> 422
        with pytest.raises(HTTPException) as exc2:
            record_exemption_resolution_service(
                db,
                rec.customs_clearance_id,
                ExemptionResolutionSubmit(
                    version=rec.version,
                    exemption_resolution_status="PARTIAL",
                    exemption_not_applied_reason="One line excluded from EUR.1",
                    exemption_difference_egp=None,
                ),
                user="customs1",
            )
        assert exc2.value.status_code == 422
        assert exc2.value.detail["code"] == "CC_EXEMPTION_REASON_REQUIRED"

        # Valid CL-02 assessment with NOT_APPLIED creates SmartTask atomically
        assessed = assess_final_customs_duties_service(
            db,
            FinalDutyAssessmentSubmit(
                version=rec.version,
                import_file_id=10,
                nafeza_claim_number="CLM-B4B-001",
                import_duty_amount=10000.0,
                vat_amount=1400.0,
                exemption_resolution_status="NOT_APPLIED",
                exemption_not_applied_reason="Revised rules wording missing",
                exemption_difference_egp=4500.0,
            ),
            user="customs1",
        )
        assert assessed.exemption_resolution_status == "NOT_APPLIED"
        assert float(assessed.exemption_difference_egp) == 4500.0
        first_task_id = assessed.exemption_resolution_task_id
        assert first_task_id is not None

        # Idempotent re-record does not duplicate SmartTask
        updated = record_exemption_resolution_service(
            db,
            assessed.customs_clearance_id,
            ExemptionResolutionSubmit(
                version=assessed.version,
                exemption_resolution_status="PARTIAL",
                exemption_not_applied_reason="Updated reason",
                exemption_difference_egp=3000.0,
            ),
            user="customs1",
        )
        assert updated.exemption_resolution_task_id == first_task_id
        task_count = db.query(SmartTask).filter(SmartTask.task_type == "EXEMPTION_RESOLUTION").count()
        assert task_count == 1

        # Simulate incomplete row (task_id cleared) -> CL-03 blocks with 409 CC_EXEMPTION_REASON_REQUIRED
        updated.exemption_resolution_task_id = None
        db.commit()
        with pytest.raises(HTTPException) as exc_pay1:
            record_customs_duty_payment_service(
                db,
                CustomsDutyPaymentSubmit(
                    import_file_id=10,
                    bank_receipt_no="RCP-001",
                    sadad_number="SAD-001",
                    paying_bank_name="NBE",
                    duty_paid_amount=11400.0,
                ),
                user="customs1",
            )
        assert exc_pay1.value.status_code == 409
        assert exc_pay1.value.detail["code"] == "CC_EXEMPTION_REASON_REQUIRED"

        with pytest.raises(HTTPException) as exc_pay2:
            submit_duty_payment_service(
                db,
                updated.customs_clearance_id,
                DutyPaymentSubmit(bank_receipt_no="RCP-001", duty_paid_amount=11400.0),
                user="customs1",
            )
        assert exc_pay2.value.status_code == 409
        assert exc_pay2.value.detail["code"] == "CC_EXEMPTION_REASON_REQUIRED"

        # Restore task_id -> CL-03 succeeds
        updated.exemption_resolution_task_id = first_task_id
        db.commit()
        paid = record_customs_duty_payment_service(
            db,
            CustomsDutyPaymentSubmit(
                version=updated.version,
                import_file_id=10,
                bank_receipt_no="RCP-001",
                sadad_number="SAD-001",
                paying_bank_name="NBE",
                duty_paid_amount=11400.0,
            ),
            user="customs1",
        )
        assert paid.payment_status == "Paid & Verified"
    finally:
        db.close()


def test_legacy_null_exemption_resolution_unblocked_for_payment(env):
    db = env["SessionLocal"]()
    try:
        rec = _seed_clearance(
            db,
            nafeza_claim_number="CLM-LEG-001",
            assessment_status="Assessed",
            actual_duty_source="NAFEZA_ACTUAL",
            import_duty_amount=5000.0,
            vat_amount=700.0,
            total_duty_payable=5700.0,
            actual_duty_total=5700.0,
            exemption_resolution_status=None,
        )
        paid = record_customs_duty_payment_service(
            db,
            CustomsDutyPaymentSubmit(
                version=rec.version,
                import_file_id=10,
                bank_receipt_no="RCP-LEG",
                sadad_number="SAD-LEG",
                paying_bank_name="CIB",
                duty_paid_amount=5700.0,
            ),
            user="customs1",
        )
        assert paid.payment_status == "Paid & Verified"
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 3. Immutable locked declaration & post-lock dual-approval adjustments
# ---------------------------------------------------------------------------

def test_declaration_lock_blocks_direct_edits_and_legacy_released(env):
    SessionLocal = env["SessionLocal"]
    client = env["client"]
    db = SessionLocal()
    try:
        gm_headers = _make_user(db, "gm_locker", "GENERAL_MANAGER")
        rec = _seed_clearance(db)
        rid = rec.customs_clearance_id
    finally:
        db.close()

    # Lock via flat endpoint (idempotent)
    r1 = client.post(f"/api/v1/customs-clearance/lock-declaration/{rid}", params={"version": 1}, headers=gm_headers)
    assert r1.status_code == 200, r1.text
    assert r1.json()["is_declaration_locked"] is True
    assert r1.json()["declaration_locked_by"] == "gm_locker"
    r2 = client.post(f"/api/v1/customs-clearance/lock-declaration/{rid}", params={"version": r1.json()["version"]}, headers=gm_headers)
    assert r2.status_code == 200

    db = SessionLocal()
    try:
        with pytest.raises(HTTPException) as exc_upd:
            update_customs_clearance_service(db, rid, CustomsClearanceUpdate(notes="hack"), user="gm_locker")
        assert exc_upd.value.status_code == 409
        assert exc_upd.value.detail["code"] == "CC_DECLARATION_LOCKED"

        with pytest.raises(HTTPException) as exc_assess:
            assess_final_customs_duties_service(
                db,
                FinalDutyAssessmentSubmit(
                    import_file_id=10,
                    nafeza_claim_number="CLM-LOCKED",
                    import_duty_amount=100.0,
                    vat_amount=14.0,
                ),
                user="gm_locker",
            )
        assert exc_assess.value.status_code == 409
        assert exc_assess.value.detail["code"] == "CC_DECLARATION_LOCKED"

        with pytest.raises(HTTPException) as exc_rev:
            save_revised_estimate_service(
                db,
                RevisedEstimateSubmit(import_file_id=10, revised_total_duties_egp=1234.0),
                user="gm_locker",
            )
        assert exc_rev.value.status_code == 409
        assert exc_rev.value.detail["code"] == "CC_DECLARATION_LOCKED"

        with pytest.raises(HTTPException) as exc_ex:
            record_exemption_resolution_service(
                db,
                rid,
                ExemptionResolutionSubmit(exemption_resolution_status="APPLIED"),
                user="gm_locker",
            )
        assert exc_ex.value.status_code == 409
        assert exc_ex.value.detail["code"] == "CC_DECLARATION_LOCKED"

        # Legacy released row with is_declaration_locked=False is STILL treated as locked on PUT
        rec_row = db.query(CustomsClearanceRecord).filter_by(customs_clearance_id=rid).one()
        rec_row.is_declaration_locked = False
        rec_row.status = "Final Release Granted"
        db.commit()
        with pytest.raises(HTTPException) as exc_leg:
            update_customs_clearance_service(db, rid, CustomsClearanceUpdate(notes="legacy hack"), user="gm_locker")
        assert exc_leg.value.status_code == 409
        assert exc_leg.value.detail["code"] == "CC_DECLARATION_LOCKED"
    finally:
        db.close()


def test_post_lock_adjustments_dual_approval_sod_and_403_before_404(env):
    SessionLocal = env["SessionLocal"]
    client = env["client"]
    db = SessionLocal()
    try:
        customs_h = _make_user(db, "creator_customs", "CUSTOMS_OFFICER")
        fin_h = _make_user(db, "fin_officer", "FINANCE_OFFICER")
        fm_h = _make_user(db, "fin_manager", "FINANCE_MANAGER")
        gm_h = _make_user(db, "gm_user", "GENERAL_MANAGER")
        admin_h = _make_user(db, "admin_user", "ADMIN")
        viewer_h = _make_user(db, "auditor_user", "AUDITOR_VIEWER")
        rec = _seed_clearance(db, is_declaration_locked=True)
        rid = rec.customs_clearance_id
    finally:
        db.close()

    # 403-before-404: unauthorized caller hitting non-existent adjustment ID gets 403 (NOT 404)
    assert client.post("/api/v1/customs-clearance/adjustments/999999/approve-finance", headers=customs_h).status_code == 403
    assert client.post("/api/v1/customs-clearance/adjustments/999999/approve-gm", headers=fin_h).status_code == 403
    assert (
        client.post(
            "/api/v1/customs-clearance/adjustments/999999/reject",
            headers=viewer_h,
            json={"rejection_reason": "no auth"},
        ).status_code
        == 403
    )

    # Creating an adjustment on a LOCKED declaration succeeds!
    create_res = client.post(
        f"/api/v1/customs-clearance/adjustments/{rid}",
        headers=customs_h,
        json={
            "adjustment_type": "DUTY_DIFFERENCE",
            "amount_delta_egp": "1250.50",
            "reason": "Post-clearance valuation audit delta",
            "supporting_document_ref": "AUD-2026-99",
        },
    )
    assert create_res.status_code == 201, create_res.text
    adj_id = create_res.json()["adjustment_id"]
    assert create_res.json()["status"] == "PENDING_APPROVAL"

    # GM cannot approve before finance
    assert client.post(f"/api/v1/customs-clearance/adjustments/{adj_id}/approve-gm", headers=gm_h).status_code == 409

    # Strict SoD: admin creates adjustment -> admin CANNOT self-approve finance or GM (zero admin bypass!)
    admin_adj = client.post(
        f"/api/v1/customs-clearance/adjustments/{rid}",
        headers=admin_h,
        json={"adjustment_type": "VALUATION", "amount_delta_egp": "500.00", "reason": "Admin created"},
    )
    assert admin_adj.status_code == 201
    admin_adj_id = admin_adj.json()["adjustment_id"]
    sod_fin = client.post(f"/api/v1/customs-clearance/adjustments/{admin_adj_id}/approve-finance", headers=admin_h)
    assert sod_fin.status_code == 403
    assert sod_fin.json()["detail"]["code"] == "CC_ADJUSTMENT_SOD_DENIED"

    # FINANCE_OFFICER is explicitly forbidden on step 1, step 2, and reject (OWN-03)
    assert client.post(f"/api/v1/customs-clearance/adjustments/{admin_adj_id}/approve-finance", headers=fin_h).status_code == 403
    # FINANCE_MANAGER approves admin's adjustment -> admin CANNOT approve step 2 (GENERAL_MANAGER only!)
    fin_ok_admin = client.post(
        f"/api/v1/customs-clearance/adjustments/{admin_adj_id}/approve-finance",
        headers=fm_h,
        json={"version": admin_adj.json()["version"]},
    )
    assert fin_ok_admin.status_code == 200
    sod_gm_creator = client.post(
        f"/api/v1/customs-clearance/adjustments/{admin_adj_id}/approve-gm",
        headers=admin_h,
        json={"version": fin_ok_admin.json()["version"]},
    )
    assert sod_gm_creator.status_code == 403
    assert sod_gm_creator.json()["detail"]["code"] == "CC_ADJUSTMENT_APPROVAL_REQUIRED"

    # Reject works on FINANCE_APPROVED
    rej_ok = client.post(
        f"/api/v1/customs-clearance/adjustments/{admin_adj_id}/reject",
        headers=gm_h,
        json={"version": fin_ok_admin.json()["version"], "rejection_reason": "Insufficient documentation"},
    )
    assert rej_ok.status_code == 200
    assert rej_ok.json()["status"] == "REJECTED"

    # Admin does finance approval on customs's adjustment -> Admin CANNOT also do GM approval (GENERAL_MANAGER only!)
    fin_by_admin = client.post(
        f"/api/v1/customs-clearance/adjustments/{adj_id}/approve-finance",
        headers=admin_h,
        json={"version": create_res.json()["version"]},
    )
    assert fin_by_admin.status_code == 200
    assert fin_by_admin.json()["status"] == "FINANCE_APPROVED"

    sod_same = client.post(
        f"/api/v1/customs-clearance/adjustments/{adj_id}/approve-gm",
        headers=admin_h,
        json={"version": fin_by_admin.json()["version"]},
    )
    assert sod_same.status_code == 403
    assert sod_same.json()["detail"]["code"] == "CC_ADJUSTMENT_APPROVAL_REQUIRED"

    # Independent GM completes step 2 -> APPROVED
    gm_ok = client.post(
        f"/api/v1/customs-clearance/adjustments/{adj_id}/approve-gm",
        headers=gm_h,
        json={"version": fin_by_admin.json()["version"]},
    )
    assert gm_ok.status_code == 200
    assert gm_ok.json()["status"] == "APPROVED"

    # Cannot reject an already-APPROVED adjustment
    rej_approved = client.post(
        f"/api/v1/customs-clearance/adjustments/{adj_id}/reject",
        headers=gm_h,
        json={"version": gm_ok.json()["version"], "rejection_reason": "Too late"},
    )
    assert rej_approved.status_code == 409
    assert rej_approved.json()["detail"]["code"] == "CC_ADJUSTMENT_INVALID_STATUS"

    # List returns both adjustments
    lst = client.get(f"/api/v1/customs-clearance/adjustments/{rid}", headers=viewer_h)
    assert lst.status_code == 200
    assert len(lst.json()) == 2


def test_db_constraints_and_on_delete_set_null_fks(env):
    db = env["SessionLocal"]()
    try:
        rec = _seed_clearance(db)

        # SoD CHECK: finance_approved_by == created_by fails at DB level
        bad = CustomsDeclarationAdjustment(
            adjustment_code="ADJ-BAD-1",
            customs_clearance_id=rec.customs_clearance_id,
            import_file_id=10,
            adjustment_type="OTHER",
            amount_delta_egp=Decimal("10.00"),
            reason="DB check test",
            created_by="same_user",
            finance_approved_by="same_user",
            status="FINANCE_APPROVED",
        )
        db.add(bad)
        with pytest.raises(IntegrityError):
            db.flush()
        db.rollback()

        # ON DELETE SET NULL on import_budget_approvals.consultation_id
        cs = CustomsConsultationSession(
            consultation_code="CON-DEL-1",
            title="Delete Me",
            import_file_id=10,
            overall_status="Pending Review",
            is_active=True,
        )
        db.add(cs)
        db.flush()
        budget = ImportBudgetApproval(
            budget_code="BDG-DEL-1",
            title="Budget FK test",
            import_file_id=10,
            consultation_id=cs.consultation_id,
            budget_status="Pending Review",
            is_active=True,
        )
        db.add(budget)
        db.commit()
        bid = budget.budget_id
        db.delete(cs)
        db.commit()
        db.expire_all()
        assert db.query(ImportBudgetApproval).filter_by(budget_id=bid).one().consultation_id is None

        # ON DELETE SET NULL on customs_clearance_records.exemption_resolution_task_id
        task = SmartTask(
            task_code="TSK-DEL-1",
            import_file_id=10,
            title="Follow up",
            task_type="EXEMPTION_RESOLUTION",
            status="Pending",
        )
        db.add(task)
        db.flush()
        rec2 = _seed_clearance(db, code="CLR-DEL-1", exemption_resolution_task_id=task.task_id)
        rec2_id = rec2.customs_clearance_id
        db.delete(task)
        db.commit()
        db.expire_all()
        assert db.query(CustomsClearanceRecord).filter_by(customs_clearance_id=rec2_id).one().exemption_resolution_task_id is None
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 4. Landed cost dual study passthrough & inspection independence
# ---------------------------------------------------------------------------

def test_landed_cost_simulation_dual_exemption_passthrough(env):
    from modules.incoterms.model import Incoterm
    from modules.projects.model import Project

    db = env["SessionLocal"]()
    try:
        inc = Incoterm(incoterm_id=1, incoterm_code="FOB", incoterm_name="Free On Board")
        db.add(inc)
        db.flush()
        prj = Project(
            project_id=1,
            project_code="PRJ-B4B-001",
            project_name="Batch 4B Project",
            project_owner="tester",
            company_id=1,
            supplier_id=1,
            incoterm_id=1,
        )
        db.add(prj)
        tariff = CustomsTariff(
            hs_code="84713000",
            hs_description="Portable automatic data processing machines",
            customs_duty_rate=Decimal("20.00"),
            vat_rate=Decimal("14.00"),
            customs_service_fee_rate=Decimal("1.00"),
            requires_inspection=True,
            effective_from=date(2020, 1, 1),
        )
        db.add(tariff)
        db.flush()
        db.add(PreferentialAgreement(
            hs_code="84713000",
            agreement_name="EU-Egypt Association",
            reduction_type="full_duty_exemption",
            reduction_percentage=Decimal("1.00"),
            origin_countries="DE",
            effective_from=date(2020, 1, 1),
        ))
        po = PurchaseOrder(
            po_id=50,
            po_number="PO-B4B-001",
            project_id=1,
            company_id=1,
            supplier_id=1,
            incoterm_id=1,
            import_file_id=10,
            currency_id=2,
            total_amount_fob=10000.0,
            status="Confirmed",
            is_active=True,
        )
        db.add(po)
        db.flush()
        db.add(POLineItem(
            po_id=50,
            item_code="LAP-1",
            main_description="Laptop",
            tariff_id=tariff.tariff_id,
            quantity=10.0,
            unit_price=1000.0,
            total_price=10000.0,
            country_of_origin="DE",
            preferential_status="PREFERENTIAL",
        ))
        db.commit()

        sim = simulate_estimated_landed_cost_service(db, 10)
        assert sim.without_exemption_total_duty_egp > 0
        assert sim.with_exemption_total_duty_egp == 0.0
        assert len(sim.items_breakdown) == 1
        line = sim.items_breakdown[0]
        assert line.preferential_status == "PREFERENTIAL"
        assert line.with_exemption_duty_egp == 0.0
        assert line.without_exemption_duty_egp > 0
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 5. Alembic migration roundtrip (e1f3a5b7c9d2 <-> d0e2f4a6b8c1)
# ---------------------------------------------------------------------------

def test_alembic_roundtrip_batch4b(tmp_path: Path):
    db_file = tmp_path / "b4b_mig.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    engine = create_engine(db_url)
    try:
        Base.metadata.create_all(engine)
    finally:
        engine.dispose()

    cfg = Config(str(REPO_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(REPO_ROOT / "alembic"))
    cfg.attributes["url"] = db_url
    cfg.attributes["configure_logger"] = False

    command.stamp(cfg, HEAD_REV)
    command.downgrade(cfg, PREV_REV)

    engine = create_engine(db_url)
    try:
        insp = inspect(engine)
        tables = set(insp.get_table_names())
        assert "customs_declaration_adjustments" not in tables
        consult_cols = {c["name"] for c in insp.get_columns("customs_consultation_sessions")}
        assert "approved_at" not in consult_cols
        assert "approved_by" not in consult_cols
        budget_cols = {c["name"] for c in insp.get_columns("import_budget_approvals")}
        assert "consultation_id" not in budget_cols
        assert "consultation_snapshot_json" not in budget_cols
        ccr_cols = {c["name"] for c in insp.get_columns("customs_clearance_records")}
        assert "is_declaration_locked" not in ccr_cols
        assert "exemption_resolution_status" not in ccr_cols
        ccr_cks = {c["name"] for c in insp.get_check_constraints("customs_clearance_records") if c.get("name")}
        assert not any("exemption_resolution_status" in ck for ck in ccr_cks)
    finally:
        engine.dispose()

    # Re-upgrade + double upgrade (idempotency)
    command.upgrade(cfg, HEAD_REV)
    command.upgrade(cfg, HEAD_REV)

    engine = create_engine(db_url)
    try:
        insp = inspect(engine)
        assert "customs_declaration_adjustments" in set(insp.get_table_names())
        ccr_cols = {c["name"] for c in insp.get_columns("customs_clearance_records")}
        assert "is_declaration_locked" in ccr_cols
        assert "exemption_resolution_status" in ccr_cols
        assert "exemption_resolution_task_id" in ccr_cols
        ccr_cks = {c["name"] for c in insp.get_check_constraints("customs_clearance_records") if c.get("name")}
        assert any("exemption_resolution_status" in ck for ck in ccr_cks)
        with engine.connect() as conn:
            rev = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
            assert rev == HEAD_REV
    finally:
        engine.dispose()


# ---------------------------------------------------------------------------
# 6. Review fix regression tests (locked-declaration bypasses, multi-PO
#    snapshot, soft-deleted consultation, non-zero delta, closed/deleted parent,
#    case-insensitive DB SoD CHECK)
# ---------------------------------------------------------------------------

def test_locked_declaration_blocks_all_mutation_endpoints(env):
    from modules.customs_clearance.schemas import (
        CustomsDeclaration46Submit,
        CustomsInspectionSamplingSubmit,
        DutyComponentsReconcileSubmit,
        DutyPaymentRequestSubmit,
    )
    from modules.customs_clearance.service import (
        delete_customs_clearance_service,
        reconcile_duty_components_service,
        record_customs_inspection_sampling_service,
        record_duty_payment_request_service,
        register_customs_declaration_46_service,
    )

    db = env["SessionLocal"]()
    try:
        rec = _seed_clearance(
            db,
            is_declaration_locked=True,
            nafeza_claim_number="CLM-LCK-ALL",
            assessment_status="Assessed",
            actual_duty_source="NAFEZA_ACTUAL",
            import_duty_amount=1000.0,
            vat_amount=140.0,
            total_duty_payable=1140.0,
            actual_duty_total=1140.0,
        )
        rid = rec.customs_clearance_id

        checks = [
            lambda: record_duty_payment_request_service(
                db, DutyPaymentRequestSubmit(import_file_id=10, total_duty_payable=1140.0), user="u"
            ),
            lambda: register_customs_declaration_46_service(
                db,
                CustomsDeclaration46Submit(
                    import_file_id=10,
                    declaration_46_no="D46-NEW-1",
                    customs_office_name="Alexandria",
                    channel_type="Green Channel",
                ),
                user="u",
            ),
            lambda: record_customs_inspection_sampling_service(
                db,
                CustomsInspectionSamplingSubmit(
                    import_file_id=10,
                    inspection_result="Conforming",
                    is_sample_drawn=False,
                ),
                user="u",
            ),
            lambda: delete_customs_clearance_service(db, rid, user="u"),
            lambda: reconcile_duty_components_service(
                db,
                rid,
                DutyComponentsReconcileSubmit(
                    import_duty_amount=1000.0,
                    vat_amount=140.0,
                    reason="Trying to reconcile locked record",
                ),
                user="u",
            ),
            lambda: record_customs_duty_payment_service(
                db,
                CustomsDutyPaymentSubmit(
                    import_file_id=10,
                    bank_receipt_no="RCP-LCK",
                    sadad_number="SAD-LCK",
                    paying_bank_name="NBE",
                    duty_paid_amount=1140.0,
                ),
                user="u",
            ),
            lambda: submit_duty_payment_service(
                db,
                rid,
                DutyPaymentSubmit(bank_receipt_no="RCP-LCK", duty_paid_amount=1140.0),
                user="u",
            ),
        ]
        for fn in checks:
            with pytest.raises(HTTPException) as exc:
                fn()
            assert exc.value.status_code == 409
            assert exc.value.detail["code"] == "CC_DECLARATION_LOCKED"
    finally:
        db.close()


def test_budget_approval_freezes_consultation_linked_only_via_po_id(env):
    from modules.incoterms.model import Incoterm
    from modules.projects.model import Project

    db = env["SessionLocal"]()
    try:
        db.add(Incoterm(incoterm_id=2, incoterm_code="CFR", incoterm_name="Cost and Freight"))
        db.flush()
        db.add(Project(
            project_id=2,
            project_code="PRJ-B4B-PO",
            project_name="Multi-PO Project",
            project_owner="tester",
            company_id=1,
            supplier_id=1,
            incoterm_id=2,
        ))
        db.add(PurchaseOrder(
            po_id=77,
            po_number="PO-B4B-77",
            project_id=2,
            company_id=1,
            supplier_id=1,
            incoterm_id=2,
            import_file_id=10,
            currency_id=2,
            total_amount_fob=5000.0,
            status="Confirmed",
            is_active=True,
        ))
        db.flush()
        # Consultation linked ONLY via po_id (import_file_id=None)
        cs = CustomsConsultationSession(
            consultation_code="CON-PO-ONLY",
            title="PO-Only Consultation",
            import_file_id=None,
            po_id=77,
            overall_status="In Progress",
            estimated_duties_egp=33000.0,
            total_broker_fees_egp=4500.0,
            approved_at=datetime.now(timezone.utc),
            approved_by="gm_po",
            is_active=True,
        )
        db.add(cs)
        budget = ImportBudgetApproval(
            budget_code="BDG-PO-ONLY",
            title="Budget for Multi-PO File",
            import_file_id=10,
            po_id=None,
            invoice_amount_egp=250000.0,
            total_budget_egp=287500.0,
            budget_status="Pending Review",
            is_active=True,
        )
        db.add(budget)
        db.commit()

        approved = approve_import_budget_service(db, budget.budget_id, approved_by="cfo")
        assert approved.consultation_id == cs.consultation_id
        assert approved.consultation_snapshot_json is not None
        assert approved.consultation_snapshot_json["source"] == "LATEST_APPROVED"
        assert approved.consultation_snapshot_json["estimated_duties_egp"] == 33000.0
    finally:
        db.close()


def test_soft_deleted_consultation_approve_returns_404(env):
    SessionLocal = env["SessionLocal"]
    client = env["client"]
    db = SessionLocal()
    try:
        gm_h = _make_user(db, "gm_del_cs", "GENERAL_MANAGER")
        cs = CustomsConsultationSession(
            consultation_code="CON-SOFTDEL",
            title="Deleted Study",
            import_file_id=10,
            overall_status="Pending Review",
            is_active=False,
        )
        db.add(cs)
        db.commit()
        cid = cs.consultation_id
    finally:
        db.close()

    res = client.post(f"/api/v1/customs-consultations/{cid}/approve", headers=gm_h)
    assert res.status_code == 404


def test_adjustment_zero_delta_rejected_and_closed_or_deleted_parent_blocked(env):
    SessionLocal = env["SessionLocal"]
    client = env["client"]
    db = SessionLocal()
    try:
        customs_h = _make_user(db, "adj_creator2", "CUSTOMS_OFFICER")
        fin_h = _make_user(db, "adj_fin2", "FINANCE_MANAGER")
        gm_h = _make_user(db, "adj_gm2", "GENERAL_MANAGER")
        rec = _seed_clearance(db, is_declaration_locked=True)
        rid = rec.customs_clearance_id

        # Case-insensitive DB SoD CHECK blocks 'Alice' vs 'alice'
        bad_ci = CustomsDeclarationAdjustment(
            adjustment_code="ADJ-CI-1",
            customs_clearance_id=rid,
            import_file_id=10,
            adjustment_type="OTHER",
            amount_delta_egp=Decimal("25.00"),
            reason="Case insensitive SoD test",
            created_by="Alice",
            finance_approved_by="alice",
            status="FINANCE_APPROVED",
        )
        db.add(bad_ci)
        with pytest.raises(IntegrityError):
            db.flush()
        db.rollback()
    finally:
        db.close()

    # amount_delta_egp == 0 rejected with 422
    zero_res = client.post(
        f"/api/v1/customs-clearance/adjustments/{rid}",
        headers=customs_h,
        json={"adjustment_type": "DUTY_DIFFERENCE", "amount_delta_egp": "0.00", "reason": "Zero delta"},
    )
    assert zero_res.status_code == 422

    # Valid adjustment created while file open
    ok_res = client.post(
        f"/api/v1/customs-clearance/adjustments/{rid}",
        headers=customs_h,
        json={"adjustment_type": "DUTY_DIFFERENCE", "amount_delta_egp": "750.00", "reason": "Valid delta"},
    )
    assert ok_res.status_code == 201
    adj_id = ok_res.json()["adjustment_id"]

    # Close parent ImportFile -> approve-finance / reject blocked (409)
    db = SessionLocal()
    try:
        imp = db.query(ImportFile).filter_by(import_file_id=10).one()
        imp.status = "Closed"
        db.commit()
    finally:
        db.close()

    assert client.post(f"/api/v1/customs-clearance/adjustments/{adj_id}/approve-finance", headers=fin_h).status_code == 409
    assert (
        client.post(
            f"/api/v1/customs-clearance/adjustments/{adj_id}/reject",
            headers=gm_h,
            json={"rejection_reason": "Closed file"},
        ).status_code
        == 409
    )

    # Reopen file, soft-delete clearance -> approve-finance / approve-gm / reject return 404
    db = SessionLocal()
    try:
        imp = db.query(ImportFile).filter_by(import_file_id=10).one()
        imp.status = "Open"
        rec_row = db.query(CustomsClearanceRecord).filter_by(customs_clearance_id=rid).one()
        rec_row.is_active = False
        db.commit()
    finally:
        db.close()

    assert client.post(f"/api/v1/customs-clearance/adjustments/{adj_id}/approve-finance", headers=fin_h).status_code == 404
    assert client.post(f"/api/v1/customs-clearance/adjustments/{adj_id}/approve-gm", headers=gm_h).status_code == 404
    assert (
        client.post(
            f"/api/v1/customs-clearance/adjustments/{adj_id}/reject",
            headers=gm_h,
            json={"rejection_reason": "Deleted parent"},
        ).status_code
        == 404
    )
