"""Batch D (Backend) — P0 Record Edit Lock Enforcement Tests.

Covers all 2-user pessimistic edit lock scenarios across P0 routers:
- Acquire / conflict (423) with holder display name, username, locked_at & Arabic/English messages
- Valid X-Edit-Lock-Token succeeds on real DB records (import_files, customs_clearance_records, financial_settlement_records)
- Invalid / expired / released / force-unlocked / wrong-user tokens are ALWAYS rejected (423), never bypassed
- Strict mode config flag `settings.REQUIRE_EDIT_LOCK_TOKEN`
- Heartbeat extends lock; idle timeout & heartbeat expiry auto-clear and allow User B to acquire & edit
- Admin force-unlock clears lock, writes AuditLog (without leaking token), rejects non-admin with 403, unblocks User B
- Canonical entity_type parity for all 7 P0 routers (PUT/PATCH/DELETE + state-changing POST endpoints)
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import main
import settings
from database.database import Base, get_db
from modules.audit_logs.model import AuditLog
from modules.auth.security import create_access_token
from modules.auth.seed_rbac import seed_rbac
from modules.customs_clearance.model import CustomsClearanceRecord
from modules.financial_settlement.model import LandedCostSettlementRecord
from modules.import_files.model import ImportFile
from modules.record_locks.model import RecordLock
from modules.record_locks.route_guard import derive_lock_target
from modules.record_locks.service import EDIT_LOCK_HEADER
from modules.users.model import Role, User
from utils.cache_manager import memory_cache


def _auth(token: str, lock_token: str | None = None) -> dict[str, str]:
    headers = {"Authorization": f"Bearer {token}"}
    if lock_token is not None:
        headers[EDIT_LOCK_HEADER] = lock_token
    return headers


@pytest.fixture
def lock_app_env(tmp_path: Path):
    memory_cache.clear_all()
    db_file = tmp_path / "batch_d_locks.db"
    engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False},
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    db = TestingSessionLocal()
    seed_rbac(db)
    roles = {r.role_code: r for r in db.query(Role).all()}

    admin = User(
        username="d_admin",
        email="d_admin@example.com",
        hashed_password="x",
        full_name="Admin User",
        role="ADMIN",
        role_id=roles["ADMIN"].role_id,
        is_active=True,
    )
    user_a = User(
        username="d_alice",
        email="d_alice@example.com",
        hashed_password="x",
        full_name="Alice Operator",
        role="ADMIN",
        role_id=roles["ADMIN"].role_id,
        is_active=True,
    )
    user_b = User(
        username="d_bob",
        email="d_bob@example.com",
        hashed_password="x",
        full_name="Bob Manager",
        role="GENERAL_MANAGER",
        role_id=roles["GENERAL_MANAGER"].role_id,
        is_active=True,
    )
    user_b_edit = User(
        username="d_carol",
        email="d_carol@example.com",
        hashed_password="x",
        full_name="Carol Ops",
        role="ADMIN",
        role_id=roles["ADMIN"].role_id,
        is_active=True,
    )
    db.add_all([admin, user_a, user_b, user_b_edit])
    db.commit()
    for u in (admin, user_a, user_b, user_b_edit):
        db.refresh(u)

    # Seed real P0 records for end-to-end 200 OK mutation tests
    imp = ImportFile(
        import_file_code="IMP-D-001",
        company_name="Sorour Co",
        supplier_name="Acme Supplier",
        shipment_mode="SEA_FCL",
        incoterm_code="FOB",
        priority="High",
        shipment_category="New Purchase",
        estimated_cost=Decimal("10000"),
        estimated_cost_currency="USD",
    )
    db.add(imp)
    db.flush()

    cc = CustomsClearanceRecord(
        clearance_code="CLR-D-001",
        import_file_id=imp.import_file_id,
        delegation_status="Authorized",
        owner="d_alice",
    )
    fs = LandedCostSettlementRecord(
        settlement_code="LCS-D-001",
        import_file_id=imp.import_file_id,
        incoterm_code="FOB",
        accountant_name="d_alice",
    )
    db.add_all([cc, fs])
    db.commit()
    db.refresh(imp)
    db.refresh(cc)
    db.refresh(fs)

    ids = {
        "import_file_id": imp.import_file_id,
        "customs_clearance_id": cc.customs_clearance_id,
        "settlement_id": fs.settlement_id,
    }
    tokens = {
        "admin": create_access_token({"sub": str(admin.user_id), "tv": admin.token_version or 0}),
        "alice": create_access_token({"sub": str(user_a.user_id), "tv": user_a.token_version or 0}),
        "gm_bob": create_access_token({"sub": str(user_b.user_id), "tv": user_b.token_version or 0}),
        "carol": create_access_token({"sub": str(user_b_edit.user_id), "tv": user_b_edit.token_version or 0}),
    }
    db.close()

    def override_get_db():
        session = TestingSessionLocal()
        try:
            yield session
        finally:
            session.close()

    previous_overrides = dict(main.app.dependency_overrides)
    main.app.dependency_overrides[get_db] = override_get_db
    client = TestClient(main.app)
    try:
        yield {
            "client": client,
            "SessionLocal": TestingSessionLocal,
            "tokens": tokens,
            "ids": ids,
        }
    finally:
        main.app.dependency_overrides.clear()
        main.app.dependency_overrides.update(previous_overrides)
        memory_cache.clear_all()
        engine.dispose()


def _assert_locked_payload(resp, expected_entity_type: str, expected_entity_id: int | str) -> dict:
    assert resp.status_code == 423, resp.text
    detail = resp.json()["detail"]
    assert detail["code"] == "RECORD_LOCKED_BY_ANOTHER_USER"
    assert detail["entity_type"] == expected_entity_type
    assert detail["entity_id"] == str(expected_entity_id)
    assert detail["locked_by"] == "d_alice"
    assert detail["locked_by_name"] == "Alice Operator"
    assert detail["locked_at"]
    assert detail["expires_at"]
    # Message must include holder name/username AND timestamp (Arabic & English)
    assert "Alice Operator" in detail["message"]
    assert "d_alice" in detail["message"]
    assert "UTC" in detail["message"]
    assert "Alice Operator" in detail["message_en"]
    assert "d_alice" in detail["message_en"]
    assert "UTC" in detail["message_en"]
    assert "lock_token" not in detail
    return detail


def _acquire(client: TestClient, auth_token: str, entity_type: str, entity_id: int | str) -> dict:
    res = client.post(
        "/api/v1/record-locks/acquire",
        json={"entity_type": entity_type, "entity_id": str(entity_id)},
        headers=_auth(auth_token),
    )
    assert res.status_code == 200, res.text
    return res.json()


def test_p0_canonical_route_guard_overrides():
    assert derive_lock_target("PUT", "/api/v1/import-files/{import_file_id}", {"import_file_id": 1}) == ("import_files", "1")
    assert derive_lock_target("PUT", "/api/v1/customs-clearance/{record_id}", {"record_id": 2}) == ("customs_clearance_records", "2")
    assert derive_lock_target("DELETE", "/api/v1/customs-clearance/invoices/{invoice_id}", {"invoice_id": 3}) == ("clearance_expense_invoices", "3")
    assert derive_lock_target("PUT", "/api/v1/import-documentation/acid-sessions/{acid_id}", {"acid_id": 4}) == ("acid_registration_sessions", "4")
    assert derive_lock_target("PUT", "/api/v1/import-documentation/banking-documents/{bank_doc_id}", {"bank_doc_id": 5}) == ("banking_document_sessions", "5")
    assert derive_lock_target("PUT", "/api/v1/bank-form4/{form4_id}", {"form4_id": 6}) == ("bank_form4_records", "6")
    assert derive_lock_target("PATCH", "/api/v1/logistics-invoices/{id}", {"id": 7}) == ("logistics_service_invoices", "7")
    assert derive_lock_target("PUT", "/api/v1/file-closure/{closure_id}", {"closure_id": 8}) == ("file_closure_records", "8")
    assert derive_lock_target("PUT", "/api/v1/financial-settlement/{settlement_id}", {"settlement_id": 9}) == ("financial_settlement_records", "9")


def test_user_b_blocked_across_all_p0_routers_put_delete_status(lock_app_env):
    client = lock_app_env["client"]
    tokens = lock_app_env["tokens"]
    ids = lock_app_env["ids"]

    imp_id = ids["import_file_id"]
    cc_id = ids["customs_clearance_id"]
    fs_id = ids["settlement_id"]

    # 1. import_files (PUT, DELETE, status POSTs)
    _acquire(client, tokens["alice"], "import_files", imp_id)
    for method, url, body in [
        ("PUT", f"/api/v1/import-files/{imp_id}", {"priority": "Low"}),
        ("DELETE", f"/api/v1/import-files/{imp_id}", None),
        ("POST", f"/api/v1/import-files/{imp_id}/hold", {"hold_reason": "Wait"}),
        ("POST", f"/api/v1/import-files/{imp_id}/resume", {"resume_notes": "Go"}),
        ("POST", f"/api/v1/import-files/{imp_id}/close-shipment", {"close_reason": "Done"}),
        ("POST", f"/api/v1/import-files/{imp_id}/reopen-shipment", {"reopen_reason": "Fix"}),
    ]:
        res = client.request(method, url, json=body, headers=_auth(tokens["carol"]))
        _assert_locked_payload(res, "import_files", imp_id)

    # 2. customs_clearance_records (PUT, DELETE, PATCH restore, status POSTs)
    _acquire(client, tokens["alice"], "customs_clearance_records", cc_id)
    for method, url, body in [
        ("PUT", f"/api/v1/customs-clearance/{cc_id}", {"owner": "d_carol"}),
        ("DELETE", f"/api/v1/customs-clearance/{cc_id}", None),
        ("PATCH", f"/api/v1/customs-clearance/{cc_id}/restore", None),
        ("POST", f"/api/v1/customs-clearance/{cc_id}/pay-duty", {}),
        ("POST", f"/api/v1/customs-clearance/{cc_id}/complete-release", {}),
        ("POST", f"/api/v1/customs-clearance/{cc_id}/under-bond-release", {}),
        ("POST", f"/api/v1/customs-clearance/{cc_id}/lab-test-result", {}),
        ("POST", f"/api/v1/customs-clearance/{cc_id}/reconcile-duty-components", {}),
        ("POST", f"/api/v1/customs-clearance/lock-declaration/{cc_id}", None),
        ("POST", f"/api/v1/customs-clearance/exemption-resolution/{cc_id}", {}),
    ]:
        res = client.request(method, url, json=body, headers=_auth(tokens["carol"]))
        _assert_locked_payload(res, "customs_clearance_records", cc_id)

    # 3. financial_settlement_records (PUT, DELETE, PATCH restore, POST recalculate)
    _acquire(client, tokens["alice"], "financial_settlement_records", fs_id)
    for method, url, body in [
        ("PUT", f"/api/v1/financial-settlement/{fs_id}", {"notes": "hi"}),
        ("DELETE", f"/api/v1/financial-settlement/{fs_id}", None),
        ("PATCH", f"/api/v1/financial-settlement/{fs_id}/restore", None),
        ("POST", f"/api/v1/financial-settlement/{fs_id}/recalculate", None),
    ]:
        res = client.request(method, url, json=body, headers=_auth(tokens["carol"]))
        _assert_locked_payload(res, "financial_settlement_records", fs_id)

    # 4. Remaining P0 entity types (middleware + dependency enforcement)
    other_cases = [
        ("clearance_expense_invoices", 101, [("DELETE", "/api/v1/customs-clearance/invoices/101", None)]),
        ("customs_declaration_adjustments", 102, [
            ("POST", "/api/v1/customs-clearance/adjustments/102/approve-finance", {}),
            ("POST", "/api/v1/customs-clearance/adjustments/102/approve-gm", {}),
            ("POST", "/api/v1/customs-clearance/adjustments/102/reject", {"rejection_reason": "No"}),
        ]),
        ("acid_registration_sessions", 103, [
            ("PUT", "/api/v1/import-documentation/acid-sessions/103", {}),
            ("DELETE", "/api/v1/import-documentation/acid-sessions/103", None),
            ("PATCH", "/api/v1/import-documentation/acid-sessions/103/restore", None),
        ]),
        ("banking_document_sessions", 104, [
            ("PUT", "/api/v1/import-documentation/banking-documents/104", {}),
            ("DELETE", "/api/v1/import-documentation/banking-documents/104", None),
            ("POST", "/api/v1/import-documentation/banking-documents/104/receive", {}),
            ("POST", "/api/v1/import-documentation/banking-documents/104/nafeza-bank-link", {}),
        ]),
        ("bank_form4_records", 105, [
            ("PUT", "/api/v1/bank-form4/105", {}),
            ("DELETE", "/api/v1/bank-form4/105", None),
            ("POST", "/api/v1/bank-form4/105/calculate-delay-cost", {}),
            ("POST", "/api/v1/bank-form4/105/nafeza-transmission", {}),
            ("POST", "/api/v1/bank-form4/105/advance", {}),
        ]),
        ("logistics_service_invoices", 106, [
            ("PATCH", "/api/v1/logistics-invoices/106", {}),
            ("POST", "/api/v1/logistics-invoices/106/submit", None),
            ("POST", "/api/v1/logistics-invoices/106/approve", None),
            ("POST", "/api/v1/logistics-invoices/106/cancel", None),
        ]),
        ("clearance_advance_payments", 107, [
            ("POST", "/api/v1/logistics-invoices/advances/107/settle", {}),
        ]),
        ("file_closure_records", 108, [
            ("PUT", "/api/v1/file-closure/108", {}),
            ("DELETE", "/api/v1/file-closure/108", None),
            ("PATCH", "/api/v1/file-closure/108/restore", None),
        ]),
    ]
    for entity_type, eid, calls in other_cases:
        _acquire(client, tokens["alice"], entity_type, eid)
        for method, url, body in calls:
            res = client.request(method, url, json=body, headers=_auth(tokens["carol"]))
            _assert_locked_payload(res, entity_type, eid)


def test_owner_valid_token_succeeds_and_bad_or_expired_tokens_rejected(lock_app_env, monkeypatch):
    client = lock_app_env["client"]
    tokens = lock_app_env["tokens"]
    SessionLocal = lock_app_env["SessionLocal"]
    imp_id = lock_app_env["ids"]["import_file_id"]
    cc_id = lock_app_env["ids"]["customs_clearance_id"]
    fs_id = lock_app_env["ids"]["settlement_id"]

    # Acquire locks as Alice
    imp_tok = _acquire(client, tokens["alice"], "import_files", imp_id)["lock_token"]
    cc_tok = _acquire(client, tokens["alice"], "customs_clearance_records", cc_id)["lock_token"]
    fs_tok = _acquire(client, tokens["alice"], "financial_settlement_records", fs_id)["lock_token"]

    # 1. Valid owner token -> succeeds with 200 OK on all three P0 records
    r_imp = client.put(
        f"/api/v1/import-files/{imp_id}",
        json={"priority": "Medium", "version": 1},
        headers=_auth(tokens["alice"], lock_token=imp_tok),
    )
    assert r_imp.status_code == 200, r_imp.text
    assert r_imp.json()["priority"] == "Medium"

    r_cc = client.put(
        f"/api/v1/customs-clearance/{cc_id}",
        json={"owner": "d_alice", "version": 1},
        headers=_auth(tokens["alice"], lock_token=cc_tok),
    )
    assert r_cc.status_code == 200, r_cc.text

    r_fs = client.put(
        f"/api/v1/financial-settlement/{fs_id}",
        json={"notes": "updated with lock", "version": 1},
        headers=_auth(tokens["alice"], lock_token=fs_tok),
    )
    assert r_fs.status_code == 200, r_fs.text
    assert r_fs.json()["notes"] == "updated with lock"

    # 2. Invalid/wrong token while lock is active -> 423 RECORD_LOCK_EXPIRED
    r_bad = client.put(
        f"/api/v1/import-files/{imp_id}",
        json={"priority": "Low", "version": 2},
        headers=_auth(tokens["alice"], lock_token="wrong-token"),
    )
    assert r_bad.status_code == 423
    assert r_bad.json()["detail"]["code"] == "RECORD_LOCK_EXPIRED"

    # 3. Other user sending Alice's valid token -> 423 RECORD_LOCKED_BY_ANOTHER_USER
    r_stolen = client.put(
        f"/api/v1/import-files/{imp_id}",
        json={"priority": "Low", "version": 2},
        headers=_auth(tokens["carol"], lock_token=imp_tok),
    )
    _assert_locked_payload(r_stolen, "import_files", imp_id)

    # 4. Expire Alice's lock -> Alice sending the now-EXPIRED token MUST be rejected (423), not bypassed!
    db = SessionLocal()
    try:
        row = db.query(RecordLock).filter_by(entity_type="import_files", entity_id=str(imp_id)).first()
        row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=10)
        db.commit()
    finally:
        db.close()

    r_expired = client.put(
        f"/api/v1/import-files/{imp_id}",
        json={"priority": "Low", "version": 2},
        headers=_auth(tokens["alice"], lock_token=imp_tok),
    )
    assert r_expired.status_code == 423
    assert r_expired.json()["detail"]["code"] == "RECORD_LOCK_EXPIRED"

    # 5. Bogus token on an unlocked record -> 423 RECORD_LOCK_EXPIRED (never silent pass)
    r_bogus_unlocked = client.put(
        f"/api/v1/import-files/{imp_id}",
        json={"priority": "Low", "version": 2},
        headers=_auth(tokens["carol"], lock_token="never-existed-token"),
    )
    assert r_bogus_unlocked.status_code == 423
    assert r_bogus_unlocked.json()["detail"]["code"] == "RECORD_LOCK_EXPIRED"

    # 6. Strict mode flag REQUIRE_EDIT_LOCK_TOKEN=True requires header even when unlocked
    monkeypatch.setattr(settings, "REQUIRE_EDIT_LOCK_TOKEN", True)
    r_strict_missing = client.put(
        f"/api/v1/import-files/{imp_id}",
        json={"priority": "Low", "version": 2},
        headers=_auth(tokens["carol"]),
    )
    assert r_strict_missing.status_code == 423
    assert r_strict_missing.json()["detail"]["code"] == "RECORD_LOCK_REQUIRED"

    carol_tok = _acquire(client, tokens["carol"], "import_files", imp_id)["lock_token"]
    r_strict_ok = client.put(
        f"/api/v1/import-files/{imp_id}",
        json={"priority": "Low", "version": 2},
        headers=_auth(tokens["carol"], lock_token=carol_tok),
    )
    assert r_strict_ok.status_code == 200, r_strict_ok.text
    assert r_strict_ok.json()["priority"] == "Low"


def test_heartbeat_extends_and_idle_expiry_allows_user_b(lock_app_env):
    client = lock_app_env["client"]
    tokens = lock_app_env["tokens"]
    SessionLocal = lock_app_env["SessionLocal"]
    imp_id = lock_app_env["ids"]["import_file_id"]

    acq = _acquire(client, tokens["alice"], "import_files", imp_id)
    alice_tok = acq["lock_token"]
    old_expires = datetime.fromisoformat(acq["expires_at"])

    # Backdate expires_at close to expiry, then heartbeat extends it forward
    db = SessionLocal()
    try:
        row = db.query(RecordLock).filter_by(entity_type="import_files", entity_id=str(imp_id)).first()
        row.expires_at = datetime.now(timezone.utc) + timedelta(seconds=15)
        db.commit()
    finally:
        db.close()

    hb = client.post(
        "/api/v1/record-locks/heartbeat",
        json={
            "entity_type": "import_files",
            "entity_id": str(imp_id),
            "lock_token": alice_tok,
            "is_user_active": True,
        },
        headers=_auth(tokens["alice"]),
    )
    assert hb.status_code == 200, hb.text
    new_expires = datetime.fromisoformat(hb.json()["expires_at"])
    assert new_expires >= old_expires

    # Carol is still blocked while heartbeat keeps lock alive
    blocked = client.put(
        f"/api/v1/import-files/{imp_id}",
        json={"priority": "Low", "version": 1},
        headers=_auth(tokens["carol"]),
    )
    _assert_locked_payload(blocked, "import_files", imp_id)

    # Simulate crash/idle timeout: backdate idle_timeout_at into the past
    db = SessionLocal()
    try:
        row = db.query(RecordLock).filter_by(entity_type="import_files", entity_id=str(imp_id)).first()
        row.idle_timeout_at = datetime.now(timezone.utc) - timedelta(seconds=5)
        db.commit()
    finally:
        db.close()

    # Carol can now acquire a brand new lock AND edit successfully
    carol_acq = _acquire(client, tokens["carol"], "import_files", imp_id)
    assert carol_acq["locked_by"] == "d_carol"
    assert carol_acq["lock_token"] != alice_tok

    ok = client.put(
        f"/api/v1/import-files/{imp_id}",
        json={"priority": "Critical", "version": 1},
        headers=_auth(tokens["carol"], lock_token=carol_acq["lock_token"]),
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["priority"] == "Critical"


def test_admin_force_unlock_audit_log_and_unblocks_user_b(lock_app_env):
    client = lock_app_env["client"]
    tokens = lock_app_env["tokens"]
    SessionLocal = lock_app_env["SessionLocal"]
    cc_id = lock_app_env["ids"]["customs_clearance_id"]

    alice_tok = _acquire(client, tokens["alice"], "customs_clearance_records", cc_id)["lock_token"]

    # Non-admin (GENERAL_MANAGER) must get 403
    denied = client.post(
        "/api/v1/record-locks/force-unlock",
        json={
            "entity_type": "customs_clearance_records",
            "entity_id": str(cc_id),
            "reason": "Need urgent edit",
        },
        headers=_auth(tokens["gm_bob"]),
    )
    assert denied.status_code == 403, denied.text

    # Admin force-unlocks -> 200, clears lock, writes AuditLog without token leak
    unlocked = client.post(
        "/api/v1/record-locks/force-unlock",
        json={
            "entity_type": "customs_clearance_records",
            "entity_id": str(cc_id),
            "reason": "Alice disconnected",
        },
        headers=_auth(tokens["admin"]),
    )
    assert unlocked.status_code == 200, unlocked.text
    assert unlocked.json() == {"unlocked": True, "previous_locked_by": "d_alice"}

    db = SessionLocal()
    try:
        assert (
            db.query(RecordLock)
            .filter_by(entity_type="customs_clearance_records", entity_id=str(cc_id))
            .first()
            is None
        )
        log = (
            db.query(AuditLog)
            .filter_by(
                entity_type="customs_clearance_records",
                entity_id=cc_id,
                action="FORCE_UNLOCK",
            )
            .first()
        )
        assert log is not None
        assert log.performed_by == "d_admin"
        assert log.entity_code == f"customs_clearance_records:{cc_id}"
        assert alice_tok not in (log.old_values or "")
        assert json.loads(log.old_values)["locked_by"] == "d_alice"
        assert json.loads(log.new_values)["reason"] == "Alice disconnected"
    finally:
        db.close()

    # Alice's revoked token is rejected
    stale = client.put(
        f"/api/v1/customs-clearance/{cc_id}",
        json={"owner": "d_alice", "version": 1},
        headers=_auth(tokens["alice"], lock_token=alice_tok),
    )
    assert stale.status_code == 423
    assert stale.json()["detail"]["code"] == "RECORD_LOCK_EXPIRED"

    # Carol can now edit cleanly
    carol_ok = client.put(
        f"/api/v1/customs-clearance/{cc_id}",
        json={"owner": "d_carol", "version": 1},
        headers=_auth(tokens["carol"]),
    )
    assert carol_ok.status_code == 200, carol_ok.text
    assert carol_ok.json()["owner"] == "d_carol"


def test_round2_body_keyed_and_path_post_routes_and_subresource_overrides(lock_app_env):
    client = lock_app_env["client"]
    tokens = lock_app_env["tokens"]
    imp_id = lock_app_env["ids"]["import_file_id"]
    cc_id = lock_app_env["ids"]["customs_clearance_id"]
    fs_id = lock_app_env["ids"]["settlement_id"]

    # 1. All 9 sub-resource canonical DB table overrides
    assert derive_lock_target("PATCH", "/api/v1/customs-clearance/followup-logs/{log_id}/complete", {"log_id": 1}) == ("clearance_followup_logs", "1")
    assert derive_lock_target("PUT", "/api/v1/bank-form4/exemption-rules/{rule_id}", {"rule_id": 2}) == ("form4_exemption_rules", "2")
    assert derive_lock_target("PUT", "/api/v1/bank-form4/bank-holidays/{holiday_id}", {"holiday_id": 3}) == ("cairo_bank_holidays", "3")
    assert derive_lock_target("DELETE", "/api/v1/bank-form4/bank-holidays/{holiday_id}", {"holiday_id": 3}) == ("cairo_bank_holidays", "3")
    assert derive_lock_target("PATCH", "/api/v1/logistics-invoices/insurance/policies/{id}/claim-status", {"id": 4}) == ("insurance_policies", "4")
    assert derive_lock_target("PUT", "/api/v1/import-documentation/po-reconciliation/sessions/{session_id}", {"session_id": 5}) == ("po_packing_reconciliation_sessions", "5")
    assert derive_lock_target("PUT", "/api/v1/import-documentation/draft-bl/{review_id}", {"review_id": 6}) == ("draft_bl_review_sessions", "6")
    assert derive_lock_target("PUT", "/api/v1/import-documentation/draft-bl/{review_id}/checklist", {"review_id": 6}) == ("draft_bl_review_sessions", "6")
    assert derive_lock_target("PUT", "/api/v1/import-documentation/coo/{review_id}", {"review_id": 7}) == ("certificate_of_origin_review_sessions", "7")
    assert derive_lock_target("PUT", "/api/v1/import-documentation/coo/items/{review_id}", {"review_id": 7}) == ("certificate_of_origin_review_sessions", "7")
    assert derive_lock_target("DELETE", "/api/v1/import-documentation/coo/items/{review_id}/{item_id}", {"review_id": 7, "item_id": 8}) == ("coo_certificate_items", "8")
    assert derive_lock_target("PUT", "/api/v1/import-documentation/inspection/{review_id}", {"review_id": 9}) == ("inspection_certificate_review_sessions", "9")
    assert derive_lock_target("DELETE", "/api/v1/import-documentation/readiness-clearance/waivers/{waiver_id}", {"waiver_id": 10}) == ("document_readiness_waivers", "10")

    # 2. Alice locks customs_clearance_records:{cc_id} -> Bob blocked on body-keyed POSTs!
    _acquire(client, tokens["alice"], "customs_clearance_records", cc_id)
    r_pay = client.post(
        "/api/v1/customs-clearance/record-duty-payment",
        json={
            "import_file_id": imp_id,
            "bank_receipt_no": "BR-12345",
            "sadad_number": "SAD-12345",
            "paying_bank_name": "NBE",
            "duty_paid_amount": 5000.0,
        },
        headers=_auth(tokens["carol"]),
    )
    _assert_locked_payload(r_pay, "customs_clearance_records", cc_id)

    r_rel = client.post(
        "/api/v1/customs-clearance/issue-final-release",
        json={
            "import_file_id": imp_id,
            "release_permit_no": "REL-12345",
        },
        headers=_auth(tokens["carol"]),
    )
    _assert_locked_payload(r_rel, "customs_clearance_records", cc_id)

    # 3. Alice locks import_files:{imp_id} -> Bob blocked on path-param POST routes!
    _acquire(client, tokens["alice"], "import_files", imp_id)
    r_fob = client.post(
        f"/api/v1/financial-settlement/fob-valuation/{imp_id}/revalue",
        headers=_auth(tokens["carol"]),
    )
    _assert_locked_payload(r_fob, "import_files", imp_id)

    r_dir = client.post(
        f"/api/v1/file-closure/audit-timeline/{imp_id}/directives",
        json={"meeting_directives": "Hold shipment"},
        headers=_auth(tokens["carol"]),
    )
    _assert_locked_payload(r_dir, "import_files", imp_id)

    r_sync = client.post(
        f"/api/v1/customs-clearance/bank-link-sync/{imp_id}",
        headers=_auth(tokens["carol"]),
    )
    _assert_locked_payload(r_sync, "import_files", imp_id)

    r_confirm_closure = client.post(
        "/api/v1/file-closure/confirm-dossier-export",
        json={"import_file_id": imp_id},
        headers=_auth(tokens["carol"]),
    )
    _assert_locked_payload(r_confirm_closure, "import_files", imp_id)

    # 4. Alice locks financial_settlement_records:{fs_id} -> Bob blocked on body-keyed POSTs!
    _acquire(client, tokens["alice"], "financial_settlement_records", fs_id)
    r_conf_inv = client.post(
        "/api/v1/financial-settlement/confirm-invoices-settlement",
        json={"import_file_id": imp_id},
        headers=_auth(tokens["carol"]),
    )
    _assert_locked_payload(r_conf_inv, "financial_settlement_records", fs_id)

    r_approve_alc = client.post(
        "/api/v1/financial-settlement/approve-actual-landed-cost",
        json={"import_file_id": imp_id},
        headers=_auth(tokens["carol"]),
    )
    _assert_locked_payload(r_approve_alc, "financial_settlement_records", fs_id)


def test_round2_whitespace_token_rejected_and_message_en_parity(lock_app_env, monkeypatch):
    client = lock_app_env["client"]
    tokens = lock_app_env["tokens"]
    imp_id = lock_app_env["ids"]["import_file_id"]

    # Whitespace-only X-Edit-Lock-Token MUST be rejected with 423 RECORD_LOCK_EXPIRED (not treated as None!)
    r_ws = client.put(
        f"/api/v1/import-files/{imp_id}",
        json={"priority": "Low", "version": 1},
        headers=_auth(tokens["alice"], lock_token="   "),
    )
    assert r_ws.status_code == 423, r_ws.text
    detail_ws = r_ws.json()["detail"]
    assert detail_ws["code"] == "RECORD_LOCK_EXPIRED"
    assert detail_ws["message"]
    assert detail_ws["message_en"]

    # Strict mode RECORD_LOCK_REQUIRED also carries message_en parity
    monkeypatch.setattr(settings, "REQUIRE_EDIT_LOCK_TOKEN", True)
    r_req = client.put(
        f"/api/v1/import-files/{imp_id}",
        json={"priority": "Low", "version": 1},
        headers=_auth(tokens["alice"]),
    )
    assert r_req.status_code == 423, r_req.text
    detail_req = r_req.json()["detail"]
    assert detail_req["code"] == "RECORD_LOCK_REQUIRED"
    assert detail_req["message"]
    assert detail_req["message_en"]


def test_round2_high1_clearance_id_fallback_and_mismatch(lock_app_env):
    """HIGH #1: falsy/non-existent/inactive clearance_id falls back to active clearance; mismatch returns 400."""
    client = lock_app_env["client"]
    tokens = lock_app_env["tokens"]
    SessionLocal = lock_app_env["SessionLocal"]
    imp_id = lock_app_env["ids"]["import_file_id"]
    cc_id = lock_app_env["ids"]["customs_clearance_id"]

    db = SessionLocal()
    try:
        inactive_cc = CustomsClearanceRecord(
            clearance_code="CLR-D-INACTIVE",
            import_file_id=imp_id,
            delegation_status="Authorized",
            owner="d_alice",
            is_active=False,
        )
        other_imp = ImportFile(
            import_file_code="IMP-D-OTHER",
            company_name="Sorour Co",
            supplier_name="Other Supplier",
            shipment_mode="SEA_FCL",
            incoterm_code="FOB",
            priority="Medium",
            shipment_category="New Purchase",
            estimated_cost=Decimal("5000"),
            estimated_cost_currency="USD",
        )
        db.add_all([inactive_cc, other_imp])
        db.flush()
        other_cc = CustomsClearanceRecord(
            clearance_code="CLR-D-OTHER",
            import_file_id=other_imp.import_file_id,
            delegation_status="Authorized",
            owner="d_alice",
        )
        db.add(other_cc)
        db.commit()
        inactive_cc_id = inactive_cc.customs_clearance_id
        other_cc_id = other_cc.customs_clearance_id
    finally:
        db.close()

    # Alice locks the active clearance for imp_id AND the foreign clearance for other_imp
    _acquire(client, tokens["alice"], "customs_clearance_records", cc_id)
    _acquire(client, tokens["alice"], "customs_clearance_records", other_cc_id)

    for bad_clearance_id in (0, 999999, inactive_cc_id):
        res = client.post(
            "/api/v1/customs-clearance/issue-final-release",
            json={
                "import_file_id": imp_id,
                "clearance_id": bad_clearance_id,
                "release_permit_no": "REL-FALLBACK",
            },
            headers=_auth(tokens["carol"]),
        )
        _assert_locked_payload(res, "customs_clearance_records", cc_id)

    # Foreign active clearance_id must return 400 CC_RELEASE_RECORD_FILE_MISMATCH (no 423 oracle)
    mismatch = client.post(
        "/api/v1/customs-clearance/issue-final-release",
        json={
            "import_file_id": imp_id,
            "clearance_id": other_cc_id,
            "release_permit_no": "REL-MISMATCH",
        },
        headers=_auth(tokens["carol"]),
    )
    assert mismatch.status_code == 400, mismatch.text
    assert mismatch.json()["detail"]["code"] == "CC_RELEASE_RECORD_FILE_MISMATCH"


def test_round2_high2_bank_link_webhook_code_and_normalized_active_acid(lock_app_env):
    """HIGH #2: bank-link-message resolves import_file_code and normalized active acid_number."""
    from datetime import date as _date

    from modules.import_documentation.model import AcidRegistrationSession

    client = lock_app_env["client"]
    tokens = lock_app_env["tokens"]
    SessionLocal = lock_app_env["SessionLocal"]
    imp_id = lock_app_env["ids"]["import_file_id"]
    cc_id = lock_app_env["ids"]["customs_clearance_id"]

    canonical_acid = "1234567890123456789"
    formatted_arabic_acid = "١٢٣٤-٥٦٧٨ ٩٠١٢-٣٤٥٦٧٨٩"

    db = SessionLocal()
    try:
        other_imp = ImportFile(
            import_file_code="IMP-D-ACID-OTHER",
            company_name="Sorour Co",
            supplier_name="Other Supplier",
            shipment_mode="SEA_FCL",
            incoterm_code="FOB",
            priority="Low",
            shipment_category="New Purchase",
            estimated_cost=Decimal("1000"),
            estimated_cost_currency="USD",
        )
        db.add(other_imp)
        db.flush()

        # Older ACTIVE ACID session belongs to the locked file imp_id
        common_acid_fields = dict(
            acid_number=canonical_acid,
            importer_name="Sorour Co",
            importer_tax_id="123456789",
            exporter_name="Acme Supplier",
            exporter_reg_id="VAT-001",
            exporter_country="China",
            proforma_invoice_no="PI-D-001",
            pol_name="Shanghai",
            pod_name="Alexandria",
            expiry_date=_date.today() + timedelta(days=90),
        )
        active_acid = AcidRegistrationSession(
            acid_code="ACID-D-ACT",
            import_file_id=imp_id,
            is_active=True,
            **common_acid_fields,
        )
        db.add(active_acid)
        db.flush()

        # Newer INACTIVE ACID session with same number belongs to another unlocked file
        inactive_acid = AcidRegistrationSession(
            acid_code="ACID-D-INACT",
            import_file_id=other_imp.import_file_id,
            is_active=False,
            **common_acid_fields,
        )
        db.add(inactive_acid)
        db.commit()
    finally:
        db.close()

    _acquire(client, tokens["alice"], "customs_clearance_records", cc_id)

    # 1. import_file_code only -> 423 on customs_clearance_records:{cc_id}
    r_code = client.post(
        "/api/v1/customs-clearance/bank-link-message",
        json={
            "import_file_code": " IMP-D-001 ",
            "external_message_ref": "MSG-CODE-001",
        },
        headers=_auth(tokens["carol"]),
    )
    _assert_locked_payload(r_code, "customs_clearance_records", cc_id)

    # 2. Arabic-Indic + hyphen/space acid_number resolves active row (ignoring newer inactive row)
    r_acid = client.post(
        "/api/v1/customs-clearance/bank-link-message",
        json={
            "acid_number": formatted_arabic_acid,
            "external_message_ref": "MSG-ACID-001",
        },
        headers=_auth(tokens["carol"]),
    )
    _assert_locked_payload(r_acid, "customs_clearance_records", cc_id)


def test_round2_medium3_sibling_entity_holder_conflict_check(lock_app_env):
    """MEDIUM #3: sibling entity lock blocks other user (423) without rejecting primary owner."""
    from modules.file_closure.model import ImportFileClosureRecord

    client = lock_app_env["client"]
    tokens = lock_app_env["tokens"]
    SessionLocal = lock_app_env["SessionLocal"]
    imp_id = lock_app_env["ids"]["import_file_id"]
    cc_id = lock_app_env["ids"]["customs_clearance_id"]
    fs_id = lock_app_env["ids"]["settlement_id"]

    db = SessionLocal()
    try:
        closure = ImportFileClosureRecord(
            closure_code="CLS-D-001",
            import_file_id=imp_id,
            status="Closed",
            is_active=True,
        )
        db.add(closure)
        db.commit()
        db.refresh(closure)
        cl_id = closure.closure_id
    finally:
        db.close()

    # A. Lock import_files:{imp_id} as Alice; child rows (settlement + closure) are unlocked.
    imp_tok = _acquire(client, tokens["alice"], "import_files", imp_id)["lock_token"]

    # Carol blocked by sibling import_files lock on financial_settlement endpoints
    for url in (
        "/api/v1/financial-settlement/confirm-invoices-settlement",
        "/api/v1/financial-settlement/approve-actual-landed-cost",
    ):
        res = client.post(url, json={"import_file_id": imp_id}, headers=_auth(tokens["carol"]))
        _assert_locked_payload(res, "import_files", imp_id)

    # Carol blocked by sibling import_files lock on file_closure endpoints
    for url, body in (
        ("/api/v1/file-closure/confirm-dossier-export", {"import_file_id": imp_id}),
        ("/api/v1/file-closure/official-close", {"import_file_id": imp_id}),
    ):
        res = client.post(url, json=body, headers=_auth(tokens["carol"]))
        _assert_locked_payload(res, "import_files", imp_id)

    # Alice holds BOTH primary and sibling locks -> passing only primary token must NOT return 423
    fs_tok = _acquire(client, tokens["alice"], "financial_settlement_records", fs_id)["lock_token"]
    cl_tok = _acquire(client, tokens["alice"], "file_closure_records", cl_id)["lock_token"]

    r_owner_fs = client.post(
        "/api/v1/financial-settlement/confirm-invoices-settlement",
        json={"import_file_id": imp_id},
        headers=_auth(tokens["alice"], lock_token=fs_tok),
    )
    assert r_owner_fs.status_code != 423, r_owner_fs.text

    r_owner_cl = client.post(
        "/api/v1/file-closure/confirm-dossier-export",
        json={"import_file_id": imp_id},
        headers=_auth(tokens["alice"], lock_token=cl_tok),
    )
    assert r_owner_cl.status_code != 423, r_owner_cl.text

    # B. sync_nafeza_bank_link: release import_files lock, lock customs_clearance_records:{cc_id}
    rel = client.post(
        "/api/v1/record-locks/release",
        json={"entity_type": "import_files", "entity_id": str(imp_id), "lock_token": imp_tok},
        headers=_auth(tokens["alice"]),
    )
    assert rel.status_code == 200, rel.text

    _acquire(client, tokens["alice"], "customs_clearance_records", cc_id)
    r_sync_blocked = client.post(
        f"/api/v1/customs-clearance/bank-link-sync/{imp_id}",
        headers=_auth(tokens["carol"]),
    )
    _assert_locked_payload(r_sync_blocked, "customs_clearance_records", cc_id)

    # Alice holds BOTH import_files + customs_clearance_records -> passing only import_files token must NOT 423
    imp_tok_2 = _acquire(client, tokens["alice"], "import_files", imp_id)["lock_token"]
    r_sync_owner = client.post(
        f"/api/v1/customs-clearance/bank-link-sync/{imp_id}",
        headers=_auth(tokens["alice"], lock_token=imp_tok_2),
    )
    assert r_sync_owner.status_code != 423, r_sync_owner.text


def test_round2_low4_clearance_lookup_matches_asc_ordering(lock_app_env):
    """LOW #4: _assert_clearance_edit_lock selects oldest active clearance (ASC) matching repository."""
    client = lock_app_env["client"]
    tokens = lock_app_env["tokens"]
    SessionLocal = lock_app_env["SessionLocal"]
    imp_id = lock_app_env["ids"]["import_file_id"]
    first_cc_id = lock_app_env["ids"]["customs_clearance_id"]

    db = SessionLocal()
    try:
        second_cc = CustomsClearanceRecord(
            clearance_code="CLR-D-SECOND",
            import_file_id=imp_id,
            delegation_status="Authorized",
            owner="d_alice",
            is_active=True,
        )
        db.add(second_cc)
        db.commit()
        db.refresh(second_cc)
        assert second_cc.customs_clearance_id > first_cc_id
    finally:
        db.close()

    # Lock only the FIRST (lowest ID) active clearance; second (highest ID) is unlocked
    _acquire(client, tokens["alice"], "customs_clearance_records", first_cc_id)

    res = client.post(
        "/api/v1/customs-clearance/record-duty-payment",
        json={
            "import_file_id": imp_id,
            "bank_receipt_no": "BR-ASC-1",
            "sadad_number": "SAD-ASC-1",
            "paying_bank_name": "NBE",
            "duty_paid_amount": 5000.0,
        },
        headers=_auth(tokens["carol"]),
    )
    _assert_locked_payload(res, "customs_clearance_records", first_cc_id)


def test_round2_low5_lock_service_unavailable_has_message_en(lock_app_env, monkeypatch):
    """LOW #5: LOCK_SERVICE_UNAVAILABLE (503) includes English message_en parity."""
    from modules.record_locks import route_guard

    def _boom(*args, **kwargs):
        raise RuntimeError("simulated lock store failure")

    monkeypatch.setattr(route_guard, "assert_edit_lock_valid", _boom)

    client = lock_app_env["client"]
    tokens = lock_app_env["tokens"]
    imp_id = lock_app_env["ids"]["import_file_id"]

    res = client.put(
        f"/api/v1/import-files/{imp_id}",
        json={"priority": "Low", "version": 1},
        headers=_auth(tokens["alice"]),
    )
    assert res.status_code == 503, res.text
    detail = res.json()["detail"]
    assert detail["code"] == "LOCK_SERVICE_UNAVAILABLE"
    assert detail["message"]
    assert detail["message_en"]

