"""
Batch 2 Stage 4 (PR-2D / D21) tests:
Third-Party Payment Authorizations, Intermediary Bank/Party Fields, Strict SoD,
Bounded Document Uploads, Payment/SWIFT Gates, RBAC, CAS, Audit Logs, and Alembic Roundtrip.
"""

from __future__ import annotations

import io
import sqlite3
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import main
import modules.auth.permissions as auth_permissions
from database.database import Base, get_db
from modules.audit_logs.model import AuditLog
from modules.auth.permissions import invalidate_permission_cache
from modules.auth.security import create_access_token, hash_password
from modules.auth.seed_rbac import seed_rbac
from modules.common import upload_guard
from modules.currencies.model import Currency, ExchangeRate
from modules.financial_approval import third_party_payment_service as tpa_svc
from modules.financial_approval.model import PaymentRequestSession, PaymentThirdPartyAuthorization
from modules.financial_approval.schemas import (
    PaymentRequestCreate,
    SwiftReconciliationRequest,
)
from modules.financial_approval.service import (
    approve_payment_request_service,
    create_payment_request_service,
    reconcile_swift_service,
)
from modules.financial_approval.swift_mt103_parser import match_swift_against_payment_request
from modules.import_companies.model import ImportCompany
from modules.suppliers.model import Supplier
from modules.users.model import Role, User

REPO_ROOT = Path(__file__).resolve().parents[2]
PREV_REVISION = "f1a3b6c9d2e5"
NEW_REVISION = "a7b9c1d3e5f8"
PDF_BYTES = b"%PDF-1.4\n% Written third-party authorization\n%%EOF\n"
PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


@pytest.fixture()
def isolated_uploads(tmp_path, monkeypatch):
    root = tmp_path / "uploads" / "third_party_authorizations"
    root.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(tpa_svc, "_upload_root", lambda: root)
    return root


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
def client(db_session, monkeypatch, isolated_uploads):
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


def _seed_master_and_payment(
    db,
    *,
    is_third_party: bool = True,
    third_party_name: str | None = "Global Payee LLC",
    supplier_iban: str | None = "DE89370400440532013000",
    supplier_swift: str | None = "COBADEFFXXX",
    intermediary_bank_name: str | None = "Citibank NY",
    intermediary_bank_swift: str | None = "CITIUS33XXX",
    intermediary_party_name: str | None = "Clearing Agent Ltd",
    actor: str = "recorder_user",
    beneficiary_name: str | None = None,
    payment_iban: str | None = None,
    payment_swift: str | None = None,
) -> tuple[Supplier, PaymentRequestSession]:
    usd = db.query(Currency).filter_by(currency_code="USD").first()
    if usd is None:
        usd = Currency(currency_code="USD", currency_name="US Dollar", currency_symbol="$", is_active=True)
        db.add(usd)
        db.flush()
        db.add(
            ExchangeRate(
                currency_id=usd.currency_id,
                commercial_rate=50.0,
                customs_rate=50.0,
                effective_date=date.today(),
                is_active=True,
            )
        )
    if db.query(ImportCompany).filter_by(company_id=1).first() is None:
        db.add(
            ImportCompany(
                company_id=1,
                importer_name="Delta Industrial SAE",
                address="Cairo",
                country="Egypt",
                is_active=True,
            )
        )
    sup = Supplier(
        supplier_code=f"SUP-D21-{db.query(Supplier).count() + 1}",
        company_name="Siemens Mobility GmbH",
        supplier_type="Manufacturer",
        registration_type="CargoX",
        foreign_exporter_id=f"DE-D21-{db.query(Supplier).count() + 1}",
        foreign_exporter_country="Germany",
        foreign_exporter_country_code="DE",
        address="Munich",
        iban=supplier_iban,
        swift_code=supplier_swift,
        is_active=True,
    )
    db.add(sup)
    db.commit()
    db.refresh(sup)

    payload = PaymentRequestCreate(
        title="Third Party Test Payment",
        supplier_id=sup.supplier_id,
        supplier_name=sup.company_name,
        payment_type="ADVANCE_PAYMENT",
        requested_amount=10000.0,
        currency_code="USD",
        exchange_rate=50.0,
        due_date=date.today() + timedelta(days=10),
        beneficiary_name=beneficiary_name,
        iban_account_no=payment_iban,
        swift_code=payment_swift,
        is_third_party_payment=is_third_party,
        third_party_beneficiary_name=third_party_name,
        intermediary_bank_name=intermediary_bank_name,
        intermediary_bank_swift=intermediary_bank_swift,
        intermediary_party_name=intermediary_party_name,
    )
    pay = create_payment_request_service(db, payload, current_user_name=actor)
    return sup, pay


def _create_auth_via_api(client, user, payment_id: int, **overrides) -> dict:
    body = {
        "payment_id": payment_id,
        "third_party_name": "Global Payee LLC",
        "third_party_country": "UAE",
        "third_party_iban": "AE070331234567890123456",
        "third_party_swift_code": "EBILAEADXXX",
        "third_party_bank_name": "Emirates NBD",
        "relationship_to_supplier": "Authorized regional collection agent",
        "reason": "Supplier instructed payment through treasury entity",
        "valid_from": (date.today() - timedelta(days=1)).isoformat(),
        "valid_until": (date.today() + timedelta(days=30)).isoformat(),
    }
    body.update(overrides)
    res = client.post(
        "/api/v1/financial-approval/third-party-authorizations",
        headers=_headers(user),
        json=body,
    )
    assert res.status_code == 201, res.text
    return res.json()


def _upload_doc(client, user, auth_id: int, *, filename="auth.pdf", content=PDF_BYTES, content_type="application/pdf"):
    return client.post(
        f"/api/v1/financial-approval/third-party-authorizations/{auth_id}/attachment",
        headers=_headers(user),
        files={"file": (filename, io.BytesIO(content), content_type)},
    )


# ------------------------------------------------------------------ 1. Bounded Upload & Containment


def test_attachment_upload_security_and_retention(client, db_session, isolated_uploads):
    recorder = _create_user(db_session, "d21_up_rec", "LOGISTICS_OPERATOR")
    _, pay = _seed_master_and_payment(db_session)
    auth = _create_auth_via_api(client, recorder, pay.payment_id)
    auth_id = auth["auth_id"]

    # Disallowed extension -> 415
    bad_ext = _upload_doc(client, recorder, auth_id, filename="evil.exe", content=b"MZ\x90\x00", content_type="application/octet-stream")
    assert bad_ext.status_code == 415
    assert bad_ext.json()["detail"]["code"] == "FA_THIRD_PARTY_DOC_INVALID_TYPE"

    # Spoofed magic bytes -> 415
    bad_magic = _upload_doc(client, recorder, auth_id, filename="fake.pdf", content=b"NOT_A_PDF_AT_ALL")
    assert bad_magic.status_code == 415
    assert bad_magic.json()["detail"]["code"] == "FA_THIRD_PARTY_DOC_INVALID_TYPE"

    # Empty file -> 400
    empty = _upload_doc(client, recorder, auth_id, filename="empty.pdf", content=b"")
    assert empty.status_code == 400

    # Oversized file -> 413
    oversized = _upload_doc(
        client,
        recorder,
        auth_id,
        filename="big.pdf",
        content=b"%PDF-1.4\n" + b"A" * (upload_guard.DEFAULT_MAX_UPLOAD_BYTES + 10),
    )
    assert oversized.status_code == 413
    assert oversized.json()["detail"]["code"] == "FA_THIRD_PARTY_DOC_TOO_LARGE"

    # Path traversal filename is sanitized inside auth_id dir
    trav = _upload_doc(client, recorder, auth_id, filename="../../escape/auth1.pdf", content=PDF_BYTES)
    assert trav.status_code == 200, trav.text
    first_rel = trav.json()["authorization_doc_path"]
    assert first_rel.startswith(f"{auth_id}/")
    assert ".." not in first_rel
    first_path = (isolated_uploads / first_rel).resolve()
    assert first_path.is_file()
    assert trav.json()["authorization_doc_uploaded_by"] == recorder.username

    # Uploading a second doc retains the first file on disk for auditability
    second = _upload_doc(client, recorder, auth_id, filename="auth2.png", content=PNG_BYTES, content_type="image/png")
    assert second.status_code == 200, second.text
    second_rel = second.json()["authorization_doc_path"]
    assert second_rel != first_rel
    assert first_path.is_file()
    assert (isolated_uploads / second_rel).is_file()

    # Cross-auth file path injected directly into DB is rejected on approval
    auth2 = _create_auth_via_api(client, recorder, pay.payment_id)
    finance = _create_user(db_session, "d21_up_fin", "FINANCE_OFFICER")
    row2 = db_session.query(PaymentThirdPartyAuthorization).filter_by(auth_id=auth2["auth_id"]).one()
    row2.authorization_doc_path = first_rel  # points to auth1's directory
    db_session.commit()

    cross = client.post(
        f"/api/v1/financial-approval/third-party-authorizations/{auth2['auth_id']}/approve",
        headers=_headers(finance),
    )
    assert cross.status_code == 422, cross.text
    assert cross.json()["detail"]["code"] == "FA_THIRD_PARTY_DOC_INVALID"


# ------------------------------------------------------------------ 2. Strict SoD (No Admin Bypass)


def test_strict_sod_blocks_admin_recorder_uploader_and_casefold(client, db_session):
    admin = _create_user(db_session, "AdminSoD", "ADMIN")
    admin_case_dup = _create_user(db_session, "adminsod", "FINANCE_OFFICER")
    uploader = _create_user(db_session, "UploaderFin", "FINANCE_OFFICER")
    editor = _create_user(db_session, "EditorOps", "LOGISTICS_OPERATOR")
    gm = _create_user(db_session, "DistinctGM", "GENERAL_MANAGER")

    _, pay = _seed_master_and_payment(db_session)
    auth = _create_auth_via_api(client, admin, pay.payment_id)
    auth_id = auth["auth_id"]

    # Admin records + distinct user uploads doc -> Admin STILL blocked (no admin bypass!)
    up = _upload_doc(client, uploader, auth_id)
    assert up.status_code == 200, up.text

    # Another user edits notes -> Admin STILL blocked
    upd = client.put(
        f"/api/v1/financial-approval/third-party-authorizations/{auth_id}",
        headers=_headers(editor),
        json={"reason": "Edited reason text by another user"},
    )
    assert upd.status_code == 200, upd.text

    # Recorder (ADMIN) blocked
    res_admin = client.post(
        f"/api/v1/financial-approval/third-party-authorizations/{auth_id}/approve",
        headers=_headers(admin),
    )
    assert res_admin.status_code == 403
    assert res_admin.json()["detail"]["code"] == "FA_THIRD_PARTY_SOD_VIOLATION"

    # Casefolded equivalent blocked
    res_case = client.post(
        f"/api/v1/financial-approval/third-party-authorizations/{auth_id}/approve",
        headers=_headers(admin_case_dup),
    )
    assert res_case.status_code == 403
    assert res_case.json()["detail"]["code"] == "FA_THIRD_PARTY_SOD_VIOLATION"

    # Document uploader blocked
    res_uploader = client.post(
        f"/api/v1/financial-approval/third-party-authorizations/{auth_id}/approve",
        headers=_headers(uploader),
    )
    assert res_uploader.status_code == 403
    assert res_uploader.json()["detail"]["code"] == "FA_THIRD_PARTY_SOD_VIOLATION"

    # Distinct GENERAL_MANAGER allowed
    res_gm = client.post(
        f"/api/v1/financial-approval/third-party-authorizations/{auth_id}/approve",
        headers=_headers(gm),
    )
    assert res_gm.status_code == 200, res_gm.text
    assert res_gm.json()["status"] == "APPROVED"
    assert res_gm.json()["approved_by"] == gm.username

    # Audit log recorded with real actor usernames
    actions = {
        a.action: a.performed_by
        for a in db_session.query(AuditLog)
        .filter_by(entity_type="PaymentThirdPartyAuthorization", entity_id=auth_id)
        .all()
    }
    assert actions["CREATE"] == admin.username
    assert actions["UPLOAD_DOC"] == uploader.username
    assert actions["UPDATE"] == editor.username
    assert actions["APPROVE"] == gm.username


# ------------------------------------------------------------------ 3. RBAC Matrix


def test_rbac_matrix_for_third_party_authorizations(client, db_session):
    recorder = _create_user(db_session, "rbac_rec", "LOGISTICS_OPERATOR")
    op_mgr = _create_user(db_session, "rbac_op_mgr", "OPERATIONS_MANAGER")
    log_op = _create_user(db_session, "rbac_log_op", "LOGISTICS_OPERATOR")
    auditor = _create_user(db_session, "rbac_auditor", "AUDITOR_VIEWER")
    customs = _create_user(db_session, "rbac_customs", "CUSTOMS_OFFICER")
    finance = _create_user(db_session, "rbac_finance", "FINANCE_OFFICER")

    _, pay = _seed_master_and_payment(db_session)
    auth = _create_auth_via_api(client, recorder, pay.payment_id)
    auth_id = auth["auth_id"]
    assert _upload_doc(client, recorder, auth_id).status_code == 200

    # Auditor cannot write
    assert client.post(
        "/api/v1/financial-approval/third-party-authorizations",
        headers=_headers(auditor),
        json={
            "payment_id": pay.payment_id,
            "third_party_name": "X Ltd",
            "relationship_to_supplier": "Agent",
            "reason": "Test",
        },
    ).status_code == 403
    assert client.put(
        f"/api/v1/financial-approval/third-party-authorizations/{auth_id}",
        headers=_headers(auditor),
        json={"reason": "No write"},
    ).status_code == 403
    assert _upload_doc(client, auditor, auth_id).status_code == 403

    # Auditor can read
    assert client.get("/api/v1/financial-approval/third-party-authorizations", headers=_headers(auditor)).status_code == 200
    assert client.get(f"/api/v1/financial-approval/third-party-authorizations/{auth_id}", headers=_headers(auditor)).status_code == 200

    # Restricted roles cannot approve / reject / revoke
    for denied_user in (op_mgr, log_op, auditor, customs):
        assert client.post(
            f"/api/v1/financial-approval/third-party-authorizations/{auth_id}/approve",
            headers=_headers(denied_user),
        ).status_code == 403
        assert client.post(
            f"/api/v1/financial-approval/third-party-authorizations/{auth_id}/reject",
            headers=_headers(denied_user),
            json={"rejection_reason": "Unauthorized attempt"},
        ).status_code == 403
        assert client.post(
            f"/api/v1/financial-approval/third-party-authorizations/{auth_id}/revoke",
            headers=_headers(denied_user),
            json={"reason": "Unauthorized attempt"},
        ).status_code == 403

    # FINANCE_OFFICER succeeds
    assert client.post(
        f"/api/v1/financial-approval/third-party-authorizations/{auth_id}/approve",
        headers=_headers(finance),
    ).status_code == 200


# ------------------------------------------------------------------ 4. Payment Gate, Revoke, Expiry, Intermediary & CAS


def test_payment_gate_intermediary_fields_expiry_revoke_and_cas(client, db_session):
    recorder = _create_user(db_session, "gate_rec", "LOGISTICS_OPERATOR")
    finance = _create_user(db_session, "gate_fin", "FINANCE_OFFICER")

    _, pay = _seed_master_and_payment(
        db_session,
        is_third_party=True,
        third_party_name="Global Payee LLC",
        intermediary_bank_name="JPMorgan Chase NY",
        intermediary_bank_swift="CHASUS33XXX",
        intermediary_party_name="FX Clearing Hub",
    )

    # Intermediary fields returned cleanly
    pay_res = client.get(f"/api/v1/financial-approval/payment-requests/{pay.payment_id}", headers=_headers(recorder))
    assert pay_res.status_code == 200
    assert pay_res.json()["is_third_party_payment"] is True
    assert pay_res.json()["third_party_beneficiary_name"] == "Global Payee LLC"
    assert pay_res.json()["intermediary_bank_name"] == "JPMorgan Chase NY"
    assert pay_res.json()["intermediary_bank_swift"] == "CHASUS33XXX"
    assert pay_res.json()["intermediary_party_name"] == "FX Clearing Hub"
    assert pay_res.json()["third_party_auth_id"] is None

    # Approval blocked without approved authorization
    blk = client.post(f"/api/v1/financial-approval/payment-requests/{pay.payment_id}/approve", headers=_headers(finance))
    assert blk.status_code == 422
    assert blk.json()["detail"]["code"] == "FA_THIRD_PARTY_AUTH_REQUIRED"

    # Attempt to forge third_party_auth_id via PUT is silently ignored (server-owned)
    forge = client.put(
        f"/api/v1/financial-approval/payment-requests/{pay.payment_id}",
        headers=_headers(recorder),
        json={"third_party_auth_id": 9999},
    )
    assert forge.status_code == 200
    assert forge.json()["third_party_auth_id"] is None

    # Create authorization, test CAS conflict on PUT
    auth = _create_auth_via_api(client, recorder, pay.payment_id)
    auth_id = auth["auth_id"]
    up = _upload_doc(client, recorder, auth_id)
    assert up.status_code == 200
    current_ver = up.json()["version"]

    stale = client.put(
        f"/api/v1/financial-approval/third-party-authorizations/{auth_id}",
        headers=_headers(recorder),
        json={"reason": "Stale version update", "expected_version": current_ver - 1},
    )
    assert stale.status_code == 409

    # Still blocked while PENDING
    blk_pending = client.post(f"/api/v1/financial-approval/payment-requests/{pay.payment_id}/approve", headers=_headers(finance))
    assert blk_pending.status_code == 422

    # Approve authorization -> links payment.third_party_auth_id
    app_res = client.post(
        f"/api/v1/financial-approval/third-party-authorizations/{auth_id}/approve",
        headers=_headers(finance),
    )
    assert app_res.status_code == 200, app_res.text

    # Payment approval now succeeds
    pay_ok = client.post(f"/api/v1/financial-approval/payment-requests/{pay.payment_id}/approve", headers=_headers(finance))
    assert pay_ok.status_code == 200, pay_ok.text
    assert pay_ok.json()["status"] == "Approved"
    assert pay_ok.json()["third_party_auth_id"] == auth_id

    # Revoke authorization -> clears link on un-paid payment and re-blocks execution
    rev = client.post(
        f"/api/v1/financial-approval/third-party-authorizations/{auth_id}/revoke",
        headers=_headers(finance),
        json={"reason": "Supplier cancelled third-party instruction"},
    )
    assert rev.status_code == 200
    assert rev.json()["status"] == "REVOKED"

    exec_blk = client.post(
        f"/api/v1/financial-approval/payment-requests/{pay.payment_id}/pay?swift_reference_no=SWF-REV-1",
        headers=_headers(finance),
    )
    assert exec_blk.status_code == 422
    assert exec_blk.json()["detail"]["code"] == "FA_THIRD_PARTY_AUTH_REQUIRED"

    # Expired authorization cannot be approved
    exp_auth = _create_auth_via_api(
        client,
        recorder,
        pay.payment_id,
        valid_from=(date.today() - timedelta(days=20)).isoformat(),
        valid_until=(date.today() - timedelta(days=2)).isoformat(),
    )
    assert _upload_doc(client, recorder, exp_auth["auth_id"]).status_code == 200
    exp_app = client.post(
        f"/api/v1/financial-approval/third-party-authorizations/{exp_auth['auth_id']}/approve",
        headers=_headers(finance),
    )
    assert exp_app.status_code == 422
    assert exp_app.json()["detail"]["code"] == "FA_THIRD_PARTY_AUTH_EXPIRED"

    # Reject flow clears any link
    rej_auth = _create_auth_via_api(client, recorder, pay.payment_id)
    rej = client.post(
        f"/api/v1/financial-approval/third-party-authorizations/{rej_auth['auth_id']}/reject",
        headers=_headers(finance),
        json={"rejection_reason": "Missing company stamp"},
    )
    assert rej.status_code == 200
    assert rej.json()["status"] == "REJECTED"


def test_swift_auto_detection_vs_supplier_bank_fields(db_session):
    # 1. Supplier with populated IBAN/SWIFT: mismatched payment SWIFT blocked
    sup_mismatch, pay_mismatch = _seed_master_and_payment(
        db_session,
        is_third_party=False,
        third_party_name=None,
        supplier_iban="DE89370400440532013000",
        supplier_swift="COBADEFFXXX",
        payment_iban="AE070331234567890123456",
        payment_swift="EBILAEADXXX",
    )
    approve_payment_request_service(db_session, pay_mismatch.payment_id, current_user_name="fin_user")

    with pytest.raises(Exception) as exc:
        reconcile_swift_service(
            db_session,
            pay_mismatch.payment_id,
            SwiftReconciliationRequest(
                swift_reference_no="SWF-MISMATCH-001",
                swift_receipt_date=date.today(),
                swift_transferred_amount=10000.0,
                swift_transferred_currency="USD",
            ),
            current_user_name="fin_user",
        )
    assert getattr(exc.value, "status_code", None) == 422
    assert exc.value.detail["code"] == "FA_THIRD_PARTY_AUTH_REQUIRED"

    # Parser informational detection
    parsed_info = match_swift_against_payment_request(
        {
            "amount": 10000.0,
            "currency": "USD",
            "beneficiary_name": "Other Beneficiary LLC",
            "beneficiary_account_or_iban": "AE070331234567890123456",
            "beneficiary_bank_swift": "EBILAEADXXX",
            "transaction_reference": "SWF-INFO-1",
        },
        pay_mismatch,
        supplier=sup_mismatch,
    )
    assert parsed_info["third_party_detection"]["is_suspected_third_party"] is True
    assert "IBAN_MISMATCH" in parsed_info["third_party_detection"]["mismatch_reasons"]
    assert "SWIFT_CODE_MISMATCH" in parsed_info["third_party_detection"]["mismatch_reasons"]
    assert "BENEFICIARY_NAME_MISMATCH" in parsed_info["third_party_detection"]["mismatch_reasons"]

    # HIGH #1: execute_payment_service must also block mismatched IBAN/SWIFT/beneficiary
    from modules.financial_approval.payment_request_service import execute_payment_service
    with pytest.raises(Exception) as exc_exec:
        execute_payment_service(db_session, pay_mismatch.payment_id, swift_reference_no="SWF-EXEC-BLK", current_user_name="fin_user")
    assert getattr(exc_exec.value, "status_code", None) == 422
    assert exc_exec.value.detail["code"] == "FA_THIRD_PARTY_AUTH_REQUIRED"

    # MEDIUM #4: Arabic supplier name vs Latin SWIFT name & legal suffixes do not false-positive
    from modules.financial_approval.third_party_payment_service import detect_third_party_mismatch
    sup_mismatch.company_name = "شركة النور للتوريدات"
    sup_mismatch.iban = None
    sup_mismatch.swift_code = None
    db_session.commit()
    assert detect_third_party_mismatch(db_session, pay_mismatch, beneficiary_name="Al Nour Trading Co.")["is_mismatch"] is False
    sup_mismatch.company_name = "Acme Trading Co., Ltd."
    db_session.commit()
    assert detect_third_party_mismatch(db_session, pay_mismatch, beneficiary_name="Acme Trading Limited")["is_mismatch"] is False


def test_approved_auth_iban_swift_enforced_and_no_overwrite_or_paid_link(db_session, tmp_path, monkeypatch):
    monkeypatch.setattr("modules.financial_approval.third_party_payment_service.app_base_dir", lambda: tmp_path)
    from modules.financial_approval.third_party_payment_service import (
        approve_third_party_authorization_service,
        create_third_party_authorization_service,
        require_valid_third_party_authorization,
        upload_third_party_auth_doc_service,
    )
    from modules.financial_approval.schemas import ThirdPartyAuthCreate

    _, pay = _seed_master_and_payment(
        db_session,
        is_third_party=True,
        third_party_name="Trusted Agent LLC",
        payment_iban="AE1111111111",
        payment_swift="EBILAEADXXX",
    )
    auth1 = create_third_party_authorization_service(
        db_session,
        ThirdPartyAuthCreate(
            payment_id=pay.payment_id,
            third_party_name="Trusted Agent LLC",
            third_party_iban="AE1111111111",
            third_party_swift_code="EBILAEADXXX",
            relationship_to_supplier="Authorized Sales Agent",
            reason="Written supplier mandate",
        ),
        actor="log_user",
    )
    upload_third_party_auth_doc_service(
        db_session, auth1.auth_id, filename="mandate1.pdf", content=b"%PDF-1.4\n1", actor="log_user"
    )
    approve_third_party_authorization_service(db_session, auth1.auth_id, actor="fin_user")

    # MEDIUM #2: different IBAN or BIC fails even when third_party_name matches
    db_session.refresh(pay)
    with pytest.raises(Exception) as exc_iban:
        require_valid_third_party_authorization(
            db_session, pay, incoming_beneficiary_name="Trusted Agent LLC", incoming_iban="AE9999999999", incoming_swift="EBILAEADXXX"
        )
    assert exc_iban.value.status_code == 422
    assert exc_iban.value.detail["code"] == "FA_THIRD_PARTY_NAME_MISMATCH"

    with pytest.raises(Exception) as exc_bic:
        require_valid_third_party_authorization(
            db_session, pay, incoming_beneficiary_name="Trusted Agent LLC", incoming_iban="AE1111111111", incoming_swift="DEUTDEFFXXX"
        )
    assert exc_bic.value.status_code == 422
    assert exc_bic.value.detail["code"] == "FA_THIRD_PARTY_NAME_MISMATCH"

    # MEDIUM #3a: second auth cannot silently overwrite already-approved linked auth
    auth2 = create_third_party_authorization_service(
        db_session,
        ThirdPartyAuthCreate(
            payment_id=pay.payment_id,
            third_party_name="Trusted Agent LLC",
            relationship_to_supplier="Authorized Sales Agent",
            reason="Duplicate mandate",
        ),
        actor="log_user",
    )
    upload_third_party_auth_doc_service(
        db_session, auth2.auth_id, filename="mandate2.pdf", content=b"%PDF-1.4\n2", actor="log_user"
    )
    with pytest.raises(Exception) as exc_dup:
        approve_third_party_authorization_service(db_session, auth2.auth_id, actor="fin_user")
    assert exc_dup.value.status_code == 409
    assert exc_dup.value.detail["code"] == "FA_THIRD_PARTY_AUTH_LOCKED"

    # MEDIUM #3b: cannot approve/link auth against Paid payment
    _, pay_paid = _seed_master_and_payment(db_session, is_third_party=False, third_party_name=None)
    auth_paid = create_third_party_authorization_service(
        db_session,
        ThirdPartyAuthCreate(
            payment_id=pay_paid.payment_id,
            third_party_name="Late Third Party",
            relationship_to_supplier="Agent",
            reason="Late entry",
        ),
        actor="log_user",
    )
    upload_third_party_auth_doc_service(
        db_session, auth_paid.auth_id, filename="late.pdf", content=b"%PDF-1.4\nlate", actor="log_user"
    )
    pay_paid.status = "Paid"
    db_session.commit()
    with pytest.raises(Exception) as exc_paid:
        approve_third_party_authorization_service(db_session, auth_paid.auth_id, actor="fin_user")
    assert exc_paid.value.status_code == 409
    assert exc_paid.value.detail["code"] == "FA_THIRD_PARTY_AUTH_LOCKED"

    # 2. Supplier with NULL bank fields: reconciliation succeeds cleanly (no false positive)
    _, pay_null = _seed_master_and_payment(
        db_session,
        is_third_party=False,
        third_party_name=None,
        supplier_iban=None,
        supplier_swift=None,
        payment_iban="CN999888777",
        payment_swift="BKCHCNBJXXX",
    )
    approve_payment_request_service(db_session, pay_null.payment_id, current_user_name="fin_user")
    paid = reconcile_swift_service(
        db_session,
        pay_null.payment_id,
        SwiftReconciliationRequest(
            swift_reference_no="SWF-NULLSUP-001",
            swift_receipt_date=date.today(),
            swift_transferred_amount=10000.0,
            swift_transferred_currency="USD",
        ),
        current_user_name="fin_user",
    )
    assert paid.status == "Paid"


# ------------------------------------------------------------------ 5. Alembic Migration Roundtrip & DB Constraints


def test_alembic_roundtrip_checks_and_fk_set_null(tmp_path):
    db_file = tmp_path / "d21_migration.db"
    cfg = Config(str(REPO_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(REPO_ROOT / "alembic"))
    cfg.attributes["url"] = f"sqlite:///{db_file.as_posix()}"
    cfg.attributes["configure_logger"] = False

    # Seed full schema at HEAD via SQLAlchemy metadata, stamp at NEW_REVISION, downgrade to PREV_REVISION
    # so we test a real pre-D21 database with all FK target tables present.
    engine = create_engine(f"sqlite:///{db_file.as_posix()}")
    Base.metadata.create_all(bind=engine)
    engine.dispose()

    command.stamp(cfg, NEW_REVISION)
    command.downgrade(cfg, PREV_REVISION)

    conn = sqlite3.connect(db_file)
    assert "payment_third_party_authorizations" not in {
        r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }
    now_iso = datetime.now(timezone.utc).isoformat()
    conn.execute(
        """
        INSERT INTO payment_request_sessions (
            payment_code, title, supplier_name, payment_type, requested_amount,
            currency_code, exchange_rate, requested_amount_egp, due_date, request_date,
            status, is_active, version, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "PAY-2026-001", "Legacy Payment", "Old Supplier", "ADVANCE_PAYMENT", 500.0,
            "USD", 50.0, 25000.0, date.today().isoformat(), date.today().isoformat(),
            "Draft", 1, 1, now_iso, now_iso,
        ),
    )
    conn.commit()
    conn.close()

    # Upgrade to D21 head and double-upgrade (idempotent)
    command.upgrade(cfg, NEW_REVISION)
    command.upgrade(cfg, NEW_REVISION)

    conn = sqlite3.connect(db_file)
    conn.execute("PRAGMA foreign_keys = ON")

    # Legacy row preserved with default is_third_party_payment=0
    row = conn.execute(
        "SELECT payment_id, is_third_party_payment, third_party_auth_id FROM payment_request_sessions WHERE payment_code='PAY-2026-001'"
    ).fetchone()
    assert row is not None
    payment_id, is_tp, tp_auth_id = row
    assert is_tp == 0
    assert tp_auth_id is None

    # DB CHECK rejects invalid status
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            """
            INSERT INTO payment_third_party_authorizations (
                auth_code, payment_id, third_party_name, relationship_to_supplier,
                reason, status, recorded_by, recorded_at, version, is_active, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, 1, ?, ?)
            """,
            ("TPA-BAD-1", payment_id, "X Co", "Agent", "Reason", "INVALID", "alice", now_iso, now_iso, now_iso),
        )

    # DB CHECK rejects approved_by == recorded_by
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            """
            INSERT INTO payment_third_party_authorizations (
                auth_code, payment_id, third_party_name, relationship_to_supplier,
                reason, status, recorded_by, recorded_at, approved_by, approved_at,
                version, is_active, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 1, ?, ?)
            """,
            ("TPA-SOD-1", payment_id, "X Co", "Agent", "Reason", "APPROVED", "alice", now_iso, "alice", now_iso, now_iso, now_iso),
        )

    # Valid row + FK ON DELETE SET NULL verification
    conn.execute(
        """
        INSERT INTO payment_third_party_authorizations (
            auth_code, payment_id, third_party_name, relationship_to_supplier,
            reason, status, recorded_by, recorded_at, approved_by, approved_at,
            version, is_active, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 1, ?, ?)
        """,
        ("TPA-OK-1", payment_id, "X Co", "Agent", "Reason", "APPROVED", "alice", now_iso, "bob", now_iso, now_iso, now_iso),
    )
    auth_id = conn.execute("SELECT auth_id FROM payment_third_party_authorizations WHERE auth_code='TPA-OK-1'").fetchone()[0]
    conn.execute("UPDATE payment_request_sessions SET third_party_auth_id = ? WHERE payment_id = ?", (auth_id, payment_id))
    conn.execute("DELETE FROM payment_third_party_authorizations WHERE auth_id = ?", (auth_id,))
    null_check = conn.execute("SELECT third_party_auth_id FROM payment_request_sessions WHERE payment_id = ?", (payment_id,)).fetchone()[0]
    assert null_check is None
    conn.commit()
    conn.close()

    # Downgrade preserves existing payment row
    command.downgrade(cfg, PREV_REVISION)
    conn = sqlite3.connect(db_file)
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert "payment_third_party_authorizations" not in tables
    cols = {r[1] for r in conn.execute("PRAGMA table_info(payment_request_sessions)")}
    assert "is_third_party_payment" not in cols
    assert conn.execute("SELECT COUNT(*) FROM payment_request_sessions WHERE payment_code='PAY-2026-001'").fetchone()[0] == 1
    conn.close()

    # Re-upgrade cleanly
    command.upgrade(cfg, NEW_REVISION)
    conn = sqlite3.connect(db_file)
    assert conn.execute("SELECT COUNT(*) FROM payment_request_sessions WHERE payment_code='PAY-2026-001'").fetchone()[0] == 1
    conn.close()
