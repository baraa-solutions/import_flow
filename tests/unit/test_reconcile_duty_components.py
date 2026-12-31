"""
Focused tests for POST /api/v1/customs-clearance/{record_id}/reconcile-duty-components
and the tightened validators.py empty-components rule:
- Independent RBAC permission ``customs_clearance.reconcile_components`` (ADMIN, GENERAL_MANAGER,
  FINANCE_OFFICER allowed; CUSTOMS_OFFICER, CUSTOMS_BROKER, LOGISTICS_OPERATOR, OPERATIONS_MANAGER,
  AUDITOR_VIEWER denied with 403).
- Conditional SQL CAS (updated_at + previous 7 component values + actual_duty_source +
  actual_duty_total) returning 409 RECORD_VERSION_CONFLICT when rowcount == 0 or stale timestamp.
- Same-transaction AuditLog with full before/after + user + reason + supporting_ref + idempotency_key
  (and atomic rollback if AuditLog fails).
- Source rules: LOCAL_ESTIMATE rejected (409), NULL never auto-upgraded, upgraded to NAFEZA_ACTUAL
  only when confirm_nafeza_source=True with Nafeza claim/Sadad ref, kept NULL on
  confirm_legacy_null_review=True (documented in AuditLog).
- Never mutates actual_duty_total, total_duty_payable, duty_paid_amount, payment_status,
  release_date, status, or locked settlements (SKIPPED_LOCKED).
- Tightened validators.py: NAFEZA_ACTUAL with c_duty > 0 and empty components raises 409;
  legacy NULL with empty components remains allowed; partial non-empty components always raise 409.
"""

from datetime import date, datetime, timezone
import json
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import main
import modules.auth.permissions as auth_permissions
from database.database import Base, get_db
from modules.audit_logs.model import AuditLog
from modules.auth.permissions import invalidate_permission_cache
from modules.auth.security import create_access_token, hash_password
from modules.auth.seed_rbac import seed_rbac
from modules.customs_clearance.model import CustomsClearanceRecord
from modules.customs_clearance.schemas import DutyComponentsReconcileSubmit
from modules.customs_clearance.service import reconcile_duty_components_service
from modules.financial_settlement.model import LandedCostSettlementRecord
from modules.financial_settlement.odoo_export_service import generate_odoo_journal_entry_service
from modules.financial_settlement.schemas import OdooExportConfig
from modules.financial_settlement.validators import (
    SETTLEMENT_CUSTOMS_COMPONENTS_INCOMPLETE,
    customs_components_mismatch_info,
    ensure_customs_components_reconciled,
)
from modules.financial_settlement.actual_settlement_service import DUTY_COMPONENT_CATEGORIES
from modules.import_companies.model import ImportCompany
from modules.import_files.model import ImportFile
from modules.users.model import Role, User


@pytest.fixture()
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = SessionLocal()
    seed_rbac(session)
    invalidate_permission_cache()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        invalidate_permission_cache()


@pytest.fixture()
def client(db_session, monkeypatch):
    monkeypatch.setattr(auth_permissions, "ALLOW_DEV_AUTH_BYPASS", False)

    def _override_get_db():
        try:
            yield db_session
        finally:
            pass

    main.app.dependency_overrides[get_db] = _override_get_db
    with TestClient(main.app) as c:
        yield c
    main.app.dependency_overrides.clear()


def _create_user(db, username: str, role_code: str) -> User:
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


def _headers(user: User) -> dict[str, str]:
    token = create_access_token({"sub": str(user.user_id), "role": user.role, "tv": user.token_version or 0})
    return {"Authorization": f"Bearer {token}"}


def _seed_clearance(
    db,
    *,
    code: str = "CLR-REC-001",
    file_code: str = "IMP-REC-001",
    actual_duty_total: float = 1000.0,
    actual_duty_source: str | None = "NAFEZA_ACTUAL",
    payment_status: str = "Paid & Verified",
    status_val: str = "Final Release Granted",
    nafeza_claim_number: str | None = "CLM-2026-01",
    sadad_number: str | None = "SAD-2026-01",
    duty_paid_amount: float | None = None,
    import_duty_amount: float = 0.0,
    vat_amount: float = 0.0,
) -> tuple[ImportFile, CustomsClearanceRecord]:
    company = db.query(ImportCompany).filter_by(company_id=1).first()
    if company is None:
        company = ImportCompany(
            company_id=1,
            importer_name="Delta Import Ltd",
            vat_id="100-200-300",
            registration_number="12345",
            address="Alexandria, Egypt",
            country="Egypt",
            importer_id="IMP-REC-CO",
            importer_id_expiry=date(2028, 1, 1),
            vat_id_expiry=date(2028, 1, 1),
            registration_expiry=date(2028, 1, 1),
        )
        db.add(company)
        db.commit()

    imp = ImportFile(
        import_file_code=file_code,
        company_id=company.company_id,
        company_name=company.importer_name,
        supplier_name="Sino Cargo Ltd",
        po_number="PO-REC-01",
    )
    db.add(imp)
    db.commit()
    db.refresh(imp)

    rec = CustomsClearanceRecord(
        clearance_code=code,
        import_file_id=imp.import_file_id,
        declaration_46_no="DECL-46-REC-1",
        actual_duty_total=actual_duty_total,
        total_duty_payable=actual_duty_total,
        actual_duty_source=actual_duty_source,
        duty_paid_amount=actual_duty_total if duty_paid_amount is None else duty_paid_amount,
        payment_status=payment_status,
        status=status_val,
        release_date=datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc) if status_val == "Final Release Granted" else None,
        nafeza_claim_number=nafeza_claim_number,
        sadad_number=sadad_number,
        import_duty_amount=import_duty_amount,
        vat_amount=vat_amount,
        updated_at=datetime(2026, 12, 19, 1, 0, 0),
        is_active=True,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return imp, rec


def _base_payload(total: float = 1000.0, **overrides) -> dict:
    body = {
        "version": 1,
        "import_duty_amount": round(total * 0.4, 2),
        "vat_amount": round(total * 0.5, 2),
        "schedule_tax_amount": 0.0,
        "development_fee_amount": 0.0,
        "customs_service_fees": round(total - round(total * 0.4, 2) - round(total * 0.5, 2), 2),
        "wht_amount": 0.0,
        "lab_service_fees": 0.0,
        "reason": "Complete duty components from Nafeza claim breakdown",
        "supporting_ref": "NAF-REF-9001",
    }
    body.update(overrides)
    return body


@pytest.mark.parametrize(
    "role_code,expected_status",
    [
        ("ADMIN", 200),
        ("GENERAL_MANAGER", 200),
        ("FINANCE_OFFICER", 200),
        ("CUSTOMS_OFFICER", 403),
        ("CUSTOMS_BROKER", 403),
        ("LOGISTICS_OPERATOR", 403),
        ("OPERATIONS_MANAGER", 403),
        ("AUDITOR_VIEWER", 403),
    ],
)
def test_reconcile_rbac_matrix(client, db_session, role_code, expected_status):
    user = _create_user(db_session, f"u_{role_code.lower()}", role_code)
    _imp, rec = _seed_clearance(db_session, code=f"CLR-RBAC-{role_code}", file_code=f"IMP-RBAC-{role_code}")
    resp = client.post(
        f"/api/v1/customs-clearance/{rec.customs_clearance_id}/reconcile-duty-components",
        json=_base_payload(1000.0),
        headers=_headers(user),
    )
    assert resp.status_code == expected_status, resp.text


def test_reconcile_post_release_preserves_totals_and_writes_audit_log(client, db_session):
    fin = _create_user(db_session, "fin_rec_ok", "FINANCE_OFFICER")
    _imp, rec = _seed_clearance(db_session, actual_duty_total=1000.0)
    orig_release = rec.release_date

    resp = client.post(
        f"/api/v1/customs-clearance/{rec.customs_clearance_id}/reconcile-duty-components",
        json=_base_payload(
            1000.0,
            expected_updated_at=rec.updated_at.replace(tzinfo=timezone.utc).isoformat(),
            idempotency_key="idem-rec-001",
        ),
        headers=_headers(fin),
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["actual_duty_total"] == 1000.0
    assert data["components_sum"] == 1000.0
    assert data["actual_duty_source"] == "NAFEZA_ACTUAL"
    assert data["source_review_mode"] == "NAFEZA_ALREADY_VERIFIED"
    assert data["settlement_sync_status"] == "NO_SETTLEMENT"
    assert data["reconciled_by"] == "fin_rec_ok"
    assert data["idempotency_key"] == "idem-rec-001"

    db_session.expire_all()
    after = db_session.get(CustomsClearanceRecord, rec.customs_clearance_id)
    assert after.actual_duty_total == 1000.0
    assert after.total_duty_payable == 1000.0
    assert after.duty_paid_amount == 1000.0
    assert after.payment_status == "Paid & Verified"
    assert after.status == "Final Release Granted"
    assert after.release_date == orig_release
    assert after.import_duty_amount == 400.0
    assert after.vat_amount == 500.0
    assert after.customs_service_fees == 100.0

    logs = db_session.query(AuditLog).filter_by(
        entity_type="CustomsClearanceRecord",
        entity_id=rec.customs_clearance_id,
        action="DUTY_COMPONENTS_RECONCILED",
    ).all()
    assert len(logs) == 1
    assert logs[0].performed_by == "fin_rec_ok"
    old_snap = json.loads(logs[0].old_values)
    new_snap = json.loads(logs[0].new_values)
    assert old_snap["components"]["vat_amount"] == 0.0
    assert new_snap["components"]["vat_amount"] == 500.0
    assert new_snap["idempotency_key"] == "idem-rec-001"
    assert new_snap["supporting_ref"] == "NAF-REF-9001"

    # Duplicate idempotency_key rejected with 409
    dup = client.post(
        f"/api/v1/customs-clearance/{rec.customs_clearance_id}/reconcile-duty-components",
        json=_base_payload(1000.0, idempotency_key="idem-rec-001"),
        headers=_headers(fin),
    )
    assert dup.status_code == 409
    assert dup.json()["detail"]["code"] == "CC_RECONCILE_DUPLICATE_REQUEST"


def test_reconcile_rejects_forbidden_fields_and_mismatch(client, db_session):
    fin = _create_user(db_session, "fin_rec_bad", "FINANCE_OFFICER")
    _imp, rec = _seed_clearance(db_session, actual_duty_total=1000.0)

    # extra='forbid' blocks mutating totals/payment/release
    for field, val in [
        ("actual_duty_total", 999.0),
        ("duty_paid_amount", 999.0),
        ("payment_status", "Unpaid"),
        ("release_date", "2026-12-20T00:00:00Z"),
    ]:
        r = client.post(
            f"/api/v1/customs-clearance/{rec.customs_clearance_id}/reconcile-duty-components",
            json=_base_payload(1000.0, **{field: val}),
            headers=_headers(fin),
        )
        assert r.status_code == 422, f"{field} should be rejected: {r.text}"

    # Sum mismatch beyond 0.01 rejected with 409
    mm = client.post(
        f"/api/v1/customs-clearance/{rec.customs_clearance_id}/reconcile-duty-components",
        json=_base_payload(1000.0, vat_amount=501.0),
        headers=_headers(fin),
    )
    assert mm.status_code == 409
    assert mm.json()["detail"]["code"] == "CC_RECONCILE_TOTAL_MISMATCH"


def test_reconcile_source_policies_local_null_upgrade_and_admin_review(client, db_session):
    fin = _create_user(db_session, "fin_rec_src", "FINANCE_OFFICER")

    # 1. LOCAL_ESTIMATE always forbidden
    _i1, rec_local = _seed_clearance(db_session, code="CLR-LOC", file_code="IMP-LOC", actual_duty_source="LOCAL_ESTIMATE")
    r_local = client.post(
        f"/api/v1/customs-clearance/{rec_local.customs_clearance_id}/reconcile-duty-components",
        json=_base_payload(1000.0),
        headers=_headers(fin),
    )
    assert r_local.status_code == 409
    assert r_local.json()["detail"]["code"] == "CC_RECONCILE_LOCAL_ESTIMATE_FORBIDDEN"

    # 2. NULL without confirmation rejected
    _i2, rec_null = _seed_clearance(
        db_session, code="CLR-NUL1", file_code="IMP-NUL1",
        actual_duty_source=None, nafeza_claim_number=None, sadad_number=None,
    )
    r_no_conf = client.post(
        f"/api/v1/customs-clearance/{rec_null.customs_clearance_id}/reconcile-duty-components",
        json=_base_payload(1000.0),
        headers=_headers(fin),
    )
    assert r_no_conf.status_code == 409
    assert r_no_conf.json()["detail"]["code"] == "CC_RECONCILE_NULL_SOURCE_NEEDS_REVIEW"

    # 3. confirm_nafeza_source=True WITHOUT claim/sadad ref rejected
    r_no_ref = client.post(
        f"/api/v1/customs-clearance/{rec_null.customs_clearance_id}/reconcile-duty-components",
        json=_base_payload(1000.0, confirm_nafeza_source=True),
        headers=_headers(fin),
    )
    assert r_no_ref.status_code == 409
    assert r_no_ref.json()["detail"]["code"] == "CC_RECONCILE_NULL_SOURCE_NEEDS_REVIEW"

    # 4. Administrative review keeps source=None and documents in AuditLog
    r_admin = client.post(
        f"/api/v1/customs-clearance/{rec_null.customs_clearance_id}/reconcile-duty-components",
        json=_base_payload(1000.0, confirm_legacy_null_review=True),
        headers=_headers(fin),
    )
    assert r_admin.status_code == 200, r_admin.text
    assert r_admin.json()["actual_duty_source"] is None
    assert r_admin.json()["source_review_mode"] == "LEGACY_NULL_ADMIN_REVIEW"

    # 5. confirm_nafeza_source=True WITH sadad_number upgrades NULL -> NAFEZA_ACTUAL
    _i3, rec_upg = _seed_clearance(
        db_session, code="CLR-UPG", file_code="IMP-UPG",
        actual_duty_source=None, nafeza_claim_number=None, sadad_number=None,
    )
    r_upg = client.post(
        f"/api/v1/customs-clearance/{rec_upg.customs_clearance_id}/reconcile-duty-components",
        json=_base_payload(1000.0, confirm_nafeza_source=True, sadad_number="SAD-VERIFIED-77"),
        headers=_headers(fin),
    )
    assert r_upg.status_code == 200, r_upg.text
    assert r_upg.json()["actual_duty_source"] == "NAFEZA_ACTUAL"
    assert r_upg.json()["source_review_mode"] == "NAFEZA_CONFIRMED_UPGRADE"
    db_session.expire_all()
    upg_row = db_session.get(CustomsClearanceRecord, rec_upg.customs_clearance_id)
    assert upg_row.actual_duty_source == "NAFEZA_ACTUAL"
    assert upg_row.sadad_number == "SAD-VERIFIED-77"


def test_reconcile_zero_exemption_preserved(client, db_session):
    fin = _create_user(db_session, "fin_rec_zero", "FINANCE_OFFICER")
    _imp, rec = _seed_clearance(db_session, code="CLR-ZERO", file_code="IMP-ZERO", actual_duty_total=0.0, duty_paid_amount=0.0)
    r_ok = client.post(
        f"/api/v1/customs-clearance/{rec.customs_clearance_id}/reconcile-duty-components",
        json=_base_payload(0.0),
        headers=_headers(fin),
    )
    assert r_ok.status_code == 200, r_ok.text
    assert r_ok.json()["actual_duty_total"] == 0.0
    assert r_ok.json()["components_sum"] == 0.0

    r_bad = client.post(
        f"/api/v1/customs-clearance/{rec.customs_clearance_id}/reconcile-duty-components",
        json=_base_payload(0.0, vat_amount=10.0),
        headers=_headers(fin),
    )
    assert r_bad.status_code == 409
    assert r_bad.json()["detail"]["code"] == "CC_RECONCILE_TOTAL_MISMATCH"


def test_reconcile_cas_conflict_and_audit_rollback(db_session):
    _imp, rec = _seed_clearance(db_session, code="CLR-CAS", file_code="IMP-CAS", actual_duty_total=1000.0)

    # 1. Stale expected_updated_at -> 409 RECORD_VERSION_CONFLICT
    with pytest.raises(HTTPException) as exc_stale:
        reconcile_duty_components_service(
            db_session,
            rec.customs_clearance_id,
            DutyComponentsReconcileSubmit(**_base_payload(1000.0, expected_updated_at=datetime(2026, 1, 1, 0, 0, 0))),
            user="fin_cas",
        )
    assert exc_stale.value.status_code == 409
    assert exc_stale.value.detail["code"] == "RECORD_VERSION_CONFLICT"

    # 2. Simulate concurrent modification right before conditional UPDATE -> rowcount == 0 -> 409
    orig_execute = db_session.execute
    state = {"bumped": False}

    def racing_execute(stmt, *args, **kwargs):
        if not state["bumped"] and getattr(stmt, "is_update", False):
            state["bumped"] = True
            # Concurrent writer changes vat_amount underneath us
            db_session.connection().exec_driver_sql(
                "UPDATE customs_clearance_records SET vat_amount = 123.0 WHERE customs_clearance_id = ?",
                (rec.customs_clearance_id,),
            )
        return orig_execute(stmt, *args, **kwargs)

    db_session.execute = racing_execute
    try:
        with pytest.raises(HTTPException) as exc_race:
            reconcile_duty_components_service(
                db_session,
                rec.customs_clearance_id,
                DutyComponentsReconcileSubmit(**_base_payload(1000.0)),
                user="fin_cas",
            )
    finally:
        db_session.execute = orig_execute
    assert exc_race.value.status_code == 409
    assert exc_race.value.detail["code"] == "RECORD_VERSION_CONFLICT"
    assert db_session.query(AuditLog).filter_by(action="DUTY_COMPONENTS_RECONCILED").count() == 0

    # 3. AuditLog insert failure rolls back the UPDATE atomically
    def fail_audit(mapper, connection, target):
        raise RuntimeError("AuditLog write failed")

    event.listen(AuditLog, "before_insert", fail_audit)
    try:
        with pytest.raises(RuntimeError, match="AuditLog write failed"):
            reconcile_duty_components_service(
                db_session,
                rec.customs_clearance_id,
                DutyComponentsReconcileSubmit(**_base_payload(1000.0)),
                user="fin_cas",
            )
    finally:
        event.remove(AuditLog, "before_insert", fail_audit)

    db_session.expire_all()
    after_rb = db_session.get(CustomsClearanceRecord, rec.customs_clearance_id)
    assert after_rb.import_duty_amount == 0.0
    assert after_rb.vat_amount == 0.0  # transaction rolled back completely on both CAS conflict and AuditLog failure


def test_reconcile_skips_locked_settlement_and_reports_status(client, db_session):
    fin = _create_user(db_session, "fin_rec_lock", "FINANCE_OFFICER")
    imp, rec = _seed_clearance(db_session, code="CLR-LCK", file_code="IMP-LCK", actual_duty_total=1000.0)
    settlement = LandedCostSettlementRecord(
        settlement_code="LCS-LCK-001",
        import_file_id=imp.import_file_id,
        incoterm_code="CIF",
        expense_invoices=[{"invoice_no": "SAD-2026-01", "category": "Customs Duties & Taxes", "amount_egp": 1000.0}],
        total_fob_egp=10000.0,
        total_expenses_egp=1000.0,
        total_landed_cost_egp=11000.0,
        status="Approved",
        is_active=True,
    )
    db_session.add(settlement)
    db_session.commit()

    resp = client.post(
        f"/api/v1/customs-clearance/{rec.customs_clearance_id}/reconcile-duty-components",
        json=_base_payload(1000.0),
        headers=_headers(fin),
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["settlement_sync_status"] == "SKIPPED_LOCKED"

    db_session.expire_all()
    s_after = db_session.get(LandedCostSettlementRecord, settlement.settlement_id)
    assert s_after.status == "Approved"
    assert s_after.total_landed_cost_egp == 11000.0
    assert s_after.expense_invoices[0]["invoice_no"] == "SAD-2026-01"


def test_validators_tightened_for_nafeza_actual_and_legacy_null_exception():
    # NAFEZA_ACTUAL with c_duty > 0 and empty components -> MUST fail
    info = customs_components_mismatch_info(
        1000.0, [], DUTY_COMPONENT_CATEGORIES, actual_duty_source="NAFEZA_ACTUAL",
    )
    assert info is not None
    assert info["c_duty"] == 1000.0
    assert info["components_sum"] == 0.0
    assert info["difference_egp"] == 1000.0
    assert len(info["missing_components"]) == 7

    inv_nafeza_empty = SimpleNamespace(
        party_type="CUSTOMS", invoice_no="CLM-1", amount_egp=1000.0,
        components=[], actual_duty_source="NAFEZA_ACTUAL",
    )
    with pytest.raises(HTTPException) as exc:
        ensure_customs_components_reconciled([inv_nafeza_empty], DUTY_COMPONENT_CATEGORIES)
    assert exc.value.status_code == 409
    assert exc.value.detail["code"] == SETTLEMENT_CUSTOMS_COMPONENTS_INCOMPLETE

    # Legacy NULL with empty components -> allowed exception
    assert customs_components_mismatch_info(
        1000.0, [], DUTY_COMPONENT_CATEGORIES, actual_duty_source=None,
    ) is None
    inv_legacy_empty = SimpleNamespace(
        party_type="CUSTOMS", invoice_no="OLD-1", amount_egp=1000.0,
        components=[], actual_duty_source=None,
    )
    ensure_customs_components_reconciled([inv_legacy_empty], DUTY_COMPONENT_CATEGORIES)

    # Legacy NULL with PARTIAL non-empty components -> STILL rejected
    partial_comp = SimpleNamespace(component="import_duty_amount", amount_egp=400.0)
    inv_legacy_partial = SimpleNamespace(
        party_type="CUSTOMS", invoice_no="OLD-2", amount_egp=1000.0,
        components=[partial_comp], actual_duty_source=None,
    )
    with pytest.raises(HTTPException) as exc_p:
        ensure_customs_components_reconciled([inv_legacy_partial], DUTY_COMPONENT_CATEGORIES)
    assert exc_p.value.status_code == 409


def test_odoo_export_extracts_recoverable_vat_after_split(db_session):
    imp, _rec = _seed_clearance(db_session, code="CLR-ODOO", file_code="IMP-ODOO", actual_duty_total=1000.0)
    settlement = LandedCostSettlementRecord(
        settlement_code="LCS-ODOO-001",
        import_file_id=imp.import_file_id,
        incoterm_code="CIF",
        expense_invoices=[
            {
                "invoice_no": "SAD-2026-01/import_duty_amount",
                "category": "Customs Duty",
                "duty_component": "import_duty_amount",
                "party_type": "CUSTOMS",
                "currency": "EGP",
                "amount_egp": 400.0,
                "exchange_rate": 1.0,
                "is_seller_paid": False,
            },
            {
                "invoice_no": "SAD-2026-01/vat_amount",
                "category": "VAT",
                "duty_component": "vat_amount",
                "party_type": "CUSTOMS",
                "currency": "EGP",
                "amount_egp": 500.0,
                "exchange_rate": 1.0,
                "is_seller_paid": False,
            },
            {
                "invoice_no": "SAD-2026-01/customs_service_fees",
                "category": "Customs Service Fee",
                "duty_component": "customs_service_fees",
                "party_type": "CUSTOMS",
                "currency": "EGP",
                "amount_egp": 100.0,
                "exchange_rate": 1.0,
                "is_seller_paid": False,
            },
        ],
        total_fob_egp=10000.0,
        total_expenses_egp=1000.0,
        total_landed_cost_egp=11000.0,
        status="Approved",
        is_active=True,
    )
    db_session.add(settlement)
    db_session.commit()

    entry = generate_odoo_journal_entry_service(
        db_session,
        settlement.settlement_id,
        config=OdooExportConfig(import_vat_recoverable=True),
    )
    vat_lines = [line for line in entry.lines if line.cost_category == "Tax"]
    assert len(vat_lines) == 1
    assert vat_lines[0].debit == 500.0
