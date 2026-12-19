"""
Targeted security & honesty tests for Nafeza bank-link mock guards (fix/mock-bank-link).

Covers:
A. get_external_tracking_mode reads EXTERNAL_TRACKING_MODE from system_parameters (2-arg get_parameter),
   and DB read failures log a warning and fail closed as production (blocking mock even with ALLOW_MOCK_BANK_LINK=true).
B. Production: bank-link-sync with simulated result returns 503 CC_BANK_LINK_MOCK_DISABLED before any DB write
   (even if ALLOW_MOCK_BANK_LINK=true).
C. Production: webhook with is_mock=True and valid HMAC returns 503 CC_BANK_LINK_MOCK_DISABLED (with or without
   manager_override=True, and even if ALLOW_MOCK_BANK_LINK=true); verify_nafeza_webhook rejects is_mock in PRODUCTION.
D. Non-production without ALLOW_MOCK_BANK_LINK=true: both sync and webhook reject mock; webhook without
   signature_header in MOCK mode is NOT skipped (returns 401 when unflagged, 503 when flagged is_mock=True).
E. Non-production with ALLOW_MOCK_BANK_LINK=true: both sync and webhook succeed when W2.5 preconditions pass,
   and tag bank_link_message_source with MOCK, AuditLog.new_values with is_simulated=True & integration_mode='MOCK',
   and leave BankingDocumentSession untouched (not 'Linked & Verified').
F. W2.5 guards remain enforced on simulated confirmations (_authorize_bank_link_actor,
   _validate_bank_link_file_eligible, _evaluate_bank_link_preconditions).
G. Real production webhook with valid HMAC and is_mock=False succeeds normally and syncs BankingDocumentSession.
"""

from datetime import date, datetime, timezone
import hashlib
import hmac
import json
import logging

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import main
import modules.auth.permissions as auth_permissions
import settings
from database.database import Base, get_db
from modules.audit_logs.model import AuditLog
from modules.auth.permissions import invalidate_permission_cache
from modules.auth.security import create_access_token, hash_password
from modules.auth.seed_rbac import seed_rbac
from modules.cargox.nafeza_client import verify_nafeza_webhook
from modules.common.system_parameters import SystemParameter
from modules.customs_clearance.model import CustomsClearanceRecord
from modules.customs_clearance.schemas import NafezaBankLinkWebhookPayload
from modules.customs_clearance.service import (
    process_nafeza_bank_link_message_service,
    sync_nafeza_bank_link_from_external_service,
)
from modules.financial_approval.model import PaymentRequestSession
from modules.import_companies.model import ImportCompany
from modules.import_documentation.model import BankingDocumentSession, POPackingReconciliationSession
from modules.import_files.model import ImportFile
from modules.incoterms.model import Incoterm
from modules.integrations.nafeza_client import get_external_tracking_mode
from modules.lifecycle_board.lifecycle_kanban_service import ORDERED_STEP_CODES
from modules.lifecycle_board.model import ShipmentStageActivity
from modules.projects.model import Project
from modules.purchase_orders.model import PurchaseOrder
from modules.shipment_updates.model import ShipmentUpdateLog
from modules.suppliers.model import Supplier
from modules.users.model import Role, User
from modules.currencies.model import Currency


def _clear_integration_env(monkeypatch):
    for key in (
        "EXTERNAL_TRACKING_MODE",
        "EXTERNAL_TRACKING_API_URL",
        "EXTERNAL_TRACKING_API_KEY",
        "NAFEZA_API_URL",
        "NAFEZA_API_KEY",
        "NAFEZA_WEBHOOK_SECRET",
        "NAFEZA_INTEGRATION_MODE",
        "ALLOW_MOCK_BANK_LINK",
    ):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("CARGOX_MOCK_MODE", "true")
    monkeypatch.setattr(settings, "IS_PRODUCTION_BUILD", False)


@pytest.fixture()
def db_session(monkeypatch):
    _clear_integration_env(monkeypatch)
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


def _auth_headers(db, username: str, role_code: str) -> dict[str, str]:
    role = db.query(Role).filter_by(role_code=role_code).one()
    user = User(
        username=username,
        email=f"{username}@sorour.test",
        hashed_password=hash_password("StrongPass123!"),
        full_name=username,
        role=role_code,
        role_id=role.role_id,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    invalidate_permission_cache()
    token = create_access_token({"sub": str(user.user_id), "role": role_code})
    return {"Authorization": f"Bearer {token}"}


def _seed_ready_shipment(db, *, code: str = "IMP-MOCK-001", po_enforced: bool = True, link_po: bool = True):
    if not db.query(ImportCompany).filter_by(company_id=1).first():
        db.add(
            ImportCompany(
                company_id=1,
                importer_name="Sorour Industrial",
                vat_id="100-200-300",
                registration_number="REG-MOCK",
                address="Cairo",
                country="Egypt",
                importer_id="IMP-CO-1",
                importer_id_expiry=date(2029, 1, 1),
                vat_id_expiry=date(2029, 1, 1),
                registration_expiry=date(2029, 1, 1),
                is_active=True,
            )
        )
    if not db.query(Supplier).filter_by(supplier_id=1).first():
        db.add(
            Supplier(
                supplier_id=1,
                supplier_code="SUP-M1",
                company_name="Supplier One",
                supplier_type="Manufacturer",
                registration_type="CargoX",
                foreign_exporter_id="IT-M1",
                foreign_exporter_country="Italy",
                foreign_exporter_country_code="IT",
                address="Bologna",
                is_active=True,
            )
        )
    if not db.query(Incoterm).filter_by(incoterm_id=1).first():
        db.add(Incoterm(incoterm_id=1, incoterm_code="CIF", incoterm_name="Cost Insurance Freight", is_active=True))
    if not db.query(Currency).filter_by(currency_id=1).first():
        db.add(Currency(currency_id=1, currency_code="USD", currency_name="US Dollar", currency_symbol="$", is_active=True))
    if not db.query(Project).filter_by(project_id=1).first():
        db.add(
            Project(
                project_id=1,
                project_code="PRJ-M1",
                project_name="Project One",
                project_owner="Ops",
                company_id=1,
                supplier_id=1,
                incoterm_id=1,
                is_active=True,
            )
        )
    db.flush()

    imp = ImportFile(
        import_file_code=code,
        company_id=1,
        company_name="Sorour Industrial",
        supplier_id=1,
        supplier_name="Supplier One",
        status="In Transit",
        po_linkage_enforced=po_enforced,
        is_active=True,
    )
    db.add(imp)
    db.flush()

    bdoc = BankingDocumentSession(
        bank_doc_code=f"BDOC-{code}",
        bank_name="CIB",
        import_file_id=imp.import_file_id,
        status="Draft",
        nafeza_bank_link_status="PENDING",
        is_active=True,
    )
    db.add(bdoc)

    if link_po:
        db.add(
            PurchaseOrder(
                po_number=f"PO-{code}",
                import_file_id=imp.import_file_id,
                company_id=1,
                supplier_id=1,
                project_id=1,
                incoterm_id=1,
                currency_id=1,
                total_amount_fob=10000.0,
                fulfillment_status="OPEN",
                is_active=True,
            )
        )

    db.add(
        POPackingReconciliationSession(
            session_code=f"RECON-{code}",
            import_file_id=imp.import_file_id,
            final_invoice_number=f"FINV-{code}",
            total_invoice_amount=10000.0,
            currency="USD",
            overall_status="FULLY_MATCHED",
            certified_by="Auditor",
            is_active=True,
        )
    )
    db.add(
        PaymentRequestSession(
            payment_code=f"PAY-{code}",
            title="Full SWIFT",
            import_file_id=imp.import_file_id,
            supplier_id=1,
            supplier_name="Supplier One",
            payment_type="Advance",
            requested_amount=10000.0,
            currency_code="USD",
            exchange_rate=50.0,
            requested_amount_egp=500000.0,
            due_date=date(2026, 11, 1),
            status="Approved",
            swift_reference_no=f"SWFT-{code}",
            swift_transferred_amount=10000.0,
            swift_receipt_date=date(2026, 11, 2),
            bank_name="CIB",
            is_active=True,
        )
    )
    for sc in ORDERED_STEP_CODES:
        if sc == "STEP_12":
            break
        db.add(
            ShipmentStageActivity(
                import_file_code=code,
                step_code=sc,
                status="Completed",
                started_at="2026-11-10T10:00:00",
                completed_at="2026-11-12T10:00:00",
            )
        )
    db.commit()
    db.refresh(imp)
    db.refresh(bdoc)
    return imp, bdoc


def _sign(body_text: str, secret: str) -> str:
    return hmac.new(secret.encode("utf-8"), body_text.encode("utf-8"), hashlib.sha256).hexdigest()


def _assert_zero_bank_link_writes(db, imp: ImportFile, bdoc: BankingDocumentSession):
    assert db.query(CustomsClearanceRecord).filter_by(import_file_id=imp.import_file_id).count() == 0
    assert db.query(ShipmentUpdateLog).filter_by(import_file_id=imp.import_file_id).count() == 0
    assert db.query(AuditLog).filter_by(action="BANK_LINK_CONFIRMED").count() == 0
    db.refresh(bdoc)
    assert bdoc.nafeza_bank_link_status == "PENDING"
    assert bdoc.nafeza_bank_link_date is None
    assert bdoc.nafeza_linked_bank_id is None
    assert bdoc.nafeza_linked_bank_name is None


# ── A. system_parameters read + fail-closed error handling ──────────────────


def test_a_get_external_tracking_mode_reads_system_parameters(db_session):
    db_session.add(
        SystemParameter(
            param_key="EXTERNAL_TRACKING_MODE",
            param_value="LIVE",
            description="Test tracking mode parameter",
            is_active=True,
        )
    )
    db_session.commit()

    assert get_external_tracking_mode(db=db_session) == "LIVE"


def test_a_system_parameters_failure_logs_warning_and_fails_closed(
    client, db_session, monkeypatch, caplog
):
    imp, bdoc = _seed_ready_shipment(db_session, code="IMP-SP-FAIL")
    customs = _auth_headers(db_session, "cus_sp_fail", "CUSTOMS_OFFICER")
    monkeypatch.setenv("ALLOW_MOCK_BANK_LINK", "true")

    import modules.common.system_parameters as sp

    def _boom(db, key):
        raise RuntimeError("DB param read exploded")

    monkeypatch.setattr(sp, "get_parameter", _boom)

    with caplog.at_level(logging.WARNING):
        res_sync = client.post(
            f"/api/v1/customs-clearance/bank-link-sync/{imp.import_file_id}",
            headers=customs,
        )
    assert res_sync.status_code == 503
    assert res_sync.json()["detail"]["code"] == "CC_BANK_LINK_MOCK_DISABLED"
    assert any("EXTERNAL_TRACKING_MODE" in rec.getMessage() for rec in caplog.records)
    _assert_zero_bank_link_writes(db_session, imp, bdoc)

    res_msg = client.post(
        "/api/v1/customs-clearance/bank-link-message",
        headers=customs,
        json={"import_file_id": imp.import_file_id, "external_message_ref": "REF-SP-FAIL", "is_mock": True},
    )
    assert res_msg.status_code == 503
    assert res_msg.json()["detail"]["code"] == "CC_BANK_LINK_MOCK_DISABLED"
    _assert_zero_bank_link_writes(db_session, imp, bdoc)


# ── B. Production rejects bank-link-sync mock before any write ──────────────


@pytest.mark.parametrize(
    "signal",
    [
        "is_production_build",
        "cargox_mock_false",
        "nafeza_mode_production",
        "nafeza_mode_live",
        "tracking_mode_live_env",
        "tracking_mode_live_db",
    ],
)
def test_b_production_rejects_mock_bank_link_sync_before_any_write(
    client, db_session, monkeypatch, signal
):
    imp, bdoc = _seed_ready_shipment(db_session, code=f"IMP-B-{signal[:12]}")
    customs = _auth_headers(db_session, f"cus_b_{signal[:12]}", "CUSTOMS_OFFICER")
    # Even explicit opt-in MUST NOT bypass production guard
    monkeypatch.setenv("ALLOW_MOCK_BANK_LINK", "true")

    if signal == "is_production_build":
        monkeypatch.setattr(settings, "IS_PRODUCTION_BUILD", True)
    elif signal == "cargox_mock_false":
        monkeypatch.setenv("CARGOX_MOCK_MODE", "false")
    elif signal == "nafeza_mode_production":
        monkeypatch.setenv("NAFEZA_INTEGRATION_MODE", "PRODUCTION")
    elif signal == "nafeza_mode_live":
        monkeypatch.setenv("NAFEZA_INTEGRATION_MODE", "LIVE")
    elif signal == "tracking_mode_live_env":
        monkeypatch.setenv("EXTERNAL_TRACKING_MODE", "LIVE")
    elif signal == "tracking_mode_live_db":
        db_session.add(
            SystemParameter(
                param_key="EXTERNAL_TRACKING_MODE",
                param_value="LIVE",
                description="Force live mode",
                is_active=True,
            )
        )
        db_session.commit()

    class _FakeMockClient:
        source_mode = "MOCK"

        def fetch_nafeza_bank_link_confirmation(self, *, import_file_code, acid_number=None):
            from modules.integrations.nafeza_client import NafezaBankLinkEventMessage

            return NafezaBankLinkEventMessage(
                import_file_code=import_file_code,
                external_message_ref=f"NAF-BNK-MOCK-{import_file_code}",
                accepted_at=datetime.now(timezone.utc),
                source="NAFEZA_MTS_MOCK",
                integration_mode="MOCK",
                is_simulated=True,
            )

    if signal in ("tracking_mode_live_env", "tracking_mode_live_db"):
        with pytest.raises(Exception) as exc_info:
            sync_nafeza_bank_link_from_external_service(
                db_session,
                imp.import_file_id,
                client=_FakeMockClient(),
                user="cus_direct",
            )
        assert getattr(exc_info.value, "status_code", None) == 503
        assert exc_info.value.detail["code"] == "CC_BANK_LINK_MOCK_DISABLED"
    else:
        res = client.post(
            f"/api/v1/customs-clearance/bank-link-sync/{imp.import_file_id}",
            headers=customs,
        )
        assert res.status_code == 503
        assert res.json()["detail"]["code"] == "CC_BANK_LINK_MOCK_DISABLED"

    _assert_zero_bank_link_writes(db_session, imp, bdoc)


# ── C. Production rejects webhook with is_mock=True even with valid HMAC ────


@pytest.mark.parametrize("manager_override", [False, True])
def test_c_production_webhook_rejects_is_mock_even_with_valid_hmac(
    client, db_session, monkeypatch, manager_override
):
    secret = "prod_hmac_secret_mock_guard_2026"
    imp, bdoc = _seed_ready_shipment(db_session, code=f"IMP-C-{manager_override}")
    monkeypatch.setenv("CARGOX_MOCK_MODE", "false")
    monkeypatch.setenv("NAFEZA_INTEGRATION_MODE", "PRODUCTION")
    monkeypatch.setenv("NAFEZA_WEBHOOK_SECRET", secret)
    monkeypatch.setenv("ALLOW_MOCK_BANK_LINK", "true")

    role_code = "GENERAL_MANAGER" if manager_override else "CUSTOMS_OFFICER"
    headers = _auth_headers(db_session, f"usr_c_{manager_override}", role_code)

    body = {
        "import_file_id": imp.import_file_id,
        "external_message_ref": f"NAF-PROD-MOCK-{manager_override}",
        "source": "NAFEZA_MTS",
        "is_mock": True,
        "manager_override": manager_override,
    }
    if manager_override:
        body["override_reason"] = "Attempted executive bypass of mock guard in production"

    raw = json.dumps(body, sort_keys=True)
    headers["X-Nafeza-Signature"] = _sign(raw, secret)
    headers["Content-Type"] = "application/json"

    res = client.post(
        "/api/v1/customs-clearance/bank-link-message",
        headers=headers,
        content=raw,
    )
    assert res.status_code == 503
    assert res.json()["detail"]["code"] == "CC_BANK_LINK_MOCK_DISABLED"
    _assert_zero_bank_link_writes(db_session, imp, bdoc)

    # verify_nafeza_webhook itself also rejects is_mock in PRODUCTION even with valid HMAC
    ver = verify_nafeza_webhook(
        webhook_body=raw,
        signature_header=headers["X-Nafeza-Signature"],
        is_mock_request=True,
        mode="PRODUCTION",
    )
    assert ver.valid is False
    assert ver.status == "REJECTED_MOCK_IN_PRODUCTION"


# ── D. Non-prod without ALLOW_MOCK_BANK_LINK rejects both paths ─────────────


def test_d_non_prod_without_opt_in_rejects_sync_and_webhook_including_missing_sig(
    client, db_session
):
    imp, bdoc = _seed_ready_shipment(db_session, code="IMP-D-NOOPT")
    customs = _auth_headers(db_session, "cus_d_noopt", "CUSTOMS_OFFICER")

    # 1. bank-link-sync -> 503
    res_sync = client.post(
        f"/api/v1/customs-clearance/bank-link-sync/{imp.import_file_id}",
        headers=customs,
    )
    assert res_sync.status_code == 503
    assert res_sync.json()["detail"]["code"] == "CC_BANK_LINK_MOCK_DISABLED"
    _assert_zero_bank_link_writes(db_session, imp, bdoc)

    # 2. bank-link-message with is_mock=True and no signature -> 503
    res_flag = client.post(
        "/api/v1/customs-clearance/bank-link-message",
        headers=customs,
        json={"import_file_id": imp.import_file_id, "external_message_ref": "REF-D-1", "is_mock": True},
    )
    assert res_flag.status_code == 503
    assert res_flag.json()["detail"]["code"] == "CC_BANK_LINK_MOCK_DISABLED"
    _assert_zero_bank_link_writes(db_session, imp, bdoc)

    # 3. bank-link-message with is_mock=False and NO signature_header in MOCK mode -> NOT skipped (401)
    res_nosig = client.post(
        "/api/v1/customs-clearance/bank-link-message",
        headers=customs,
        json={"import_file_id": imp.import_file_id, "external_message_ref": "REF-D-2", "is_mock": False},
    )
    assert res_nosig.status_code == 401
    _assert_zero_bank_link_writes(db_session, imp, bdoc)

    # 4. integrations/nafeza/bank-link-message without signature_header in MOCK mode -> NOT skipped (401)
    res_int_nosig = client.post(
        "/api/v1/integrations/nafeza/bank-link-message",
        headers=customs,
        json={"import_file_id": imp.import_file_id, "external_message_ref": "REF-D-3", "is_mock": False},
    )
    assert res_int_nosig.status_code == 401
    _assert_zero_bank_link_writes(db_session, imp, bdoc)


# ── E. Non-prod with ALLOW_MOCK_BANK_LINK=true works and tags cleanly ───────


def test_e_non_prod_with_opt_in_tags_sync_and_webhook_without_touching_bdoc(
    client, db_session, monkeypatch
):
    monkeypatch.setenv("ALLOW_MOCK_BANK_LINK", "true")
    customs = _auth_headers(db_session, "cus_e_optin", "CUSTOMS_OFFICER")

    # 1. Sync path
    imp_sync, bdoc_sync = _seed_ready_shipment(db_session, code="IMP-E-SYNC")
    res_sync = client.post(
        f"/api/v1/customs-clearance/bank-link-sync/{imp_sync.import_file_id}",
        headers=customs,
    )
    assert res_sync.status_code == 200
    body_sync = res_sync.json()
    assert body_sync["confirmed"] is True
    assert "MOCK" in body_sync["bank_link_message_source"]
    assert body_sync["is_simulated"] is True
    assert body_sync["integration_mode"] == "MOCK"

    rec_sync = db_session.query(CustomsClearanceRecord).filter_by(import_file_id=imp_sync.import_file_id).one()
    assert "MOCK" in rec_sync.bank_link_message_source
    audit_sync = (
        db_session.query(AuditLog)
        .filter_by(entity_id=rec_sync.customs_clearance_id, action="BANK_LINK_CONFIRMED")
        .one()
    )
    audit_sync_data = json.loads(audit_sync.new_values)
    assert audit_sync_data["is_simulated"] is True
    assert audit_sync_data["integration_mode"] == "MOCK"
    assert audit_sync_data["external_ref"] == rec_sync.bank_link_external_ref

    db_session.refresh(bdoc_sync)
    assert bdoc_sync.nafeza_bank_link_status == "PENDING"
    assert bdoc_sync.nafeza_bank_link_date is None

    # 2. Webhook path with default source='NAFEZA_MTS' and is_mock=True
    imp_wh, bdoc_wh = _seed_ready_shipment(db_session, code="IMP-E-WH")
    res_wh = client.post(
        "/api/v1/customs-clearance/bank-link-message",
        headers=customs,
        json={
            "import_file_id": imp_wh.import_file_id,
            "external_message_ref": "REF-E-WH-01",
            "source": "NAFEZA_MTS",
            "linked_bank_id": 5,
            "linked_bank_name": "CIB",
            "is_mock": True,
        },
    )
    assert res_wh.status_code == 200
    body_wh = res_wh.json()
    assert body_wh["bank_link_message_source"] == "NAFEZA_MTS_MOCK"
    assert body_wh["is_simulated"] is True
    assert body_wh["integration_mode"] == "MOCK"

    rec_wh = db_session.query(CustomsClearanceRecord).filter_by(import_file_id=imp_wh.import_file_id).one()
    assert rec_wh.bank_link_message_source == "NAFEZA_MTS_MOCK"
    audit_wh = (
        db_session.query(AuditLog)
        .filter_by(entity_id=rec_wh.customs_clearance_id, action="BANK_LINK_CONFIRMED")
        .one()
    )
    audit_wh_data = json.loads(audit_wh.new_values)
    assert audit_wh_data["is_simulated"] is True
    assert audit_wh_data["integration_mode"] == "MOCK"
    assert audit_wh_data["source"] == "NAFEZA_MTS_MOCK"

    db_session.refresh(bdoc_wh)
    assert bdoc_wh.nafeza_bank_link_status == "PENDING"
    assert bdoc_wh.nafeza_bank_link_date is None
    assert bdoc_wh.nafeza_linked_bank_id is None
    assert bdoc_wh.nafeza_linked_bank_name is None

    # 3. Webhook path with no signature_header and is_mock=False in non-prod WITH opt-in -> still tagged simulated!
    imp_nosig, bdoc_nosig = _seed_ready_shipment(db_session, code="IMP-E-NOSIG")
    res_nosig = client.post(
        "/api/v1/customs-clearance/bank-link-message",
        headers=customs,
        json={
            "import_file_id": imp_nosig.import_file_id,
            "external_message_ref": "REF-E-NOSIG-01",
            "is_mock": False,
        },
    )
    assert res_nosig.status_code == 200
    assert res_nosig.json()["is_simulated"] is True
    assert res_nosig.json()["integration_mode"] == "MOCK"
    assert "MOCK" in res_nosig.json()["bank_link_message_source"]
    db_session.refresh(bdoc_nosig)
    assert bdoc_nosig.nafeza_bank_link_status == "PENDING"


# ── F. W2.5 rules stay enforced even when ALLOW_MOCK_BANK_LINK=true ────────


def test_f_w25_guards_preserved_with_explicit_mock_opt_in(client, db_session, monkeypatch):
    monkeypatch.setenv("ALLOW_MOCK_BANK_LINK", "true")
    imp, bdoc = _seed_ready_shipment(db_session, code="IMP-F-W25", po_enforced=True, link_po=False)

    finance = _auth_headers(db_session, "fin_f_w25", "FINANCE_OFFICER")
    customs = _auth_headers(db_session, "cus_f_w25", "CUSTOMS_OFFICER")
    gm = _auth_headers(db_session, "gm_f_w25", "GENERAL_MANAGER")

    # _authorize_bank_link_actor -> 403
    assert client.post(f"/api/v1/customs-clearance/bank-link-sync/{imp.import_file_id}", headers=finance).status_code == 403
    assert (
        client.post(
            "/api/v1/customs-clearance/bank-link-message",
            headers=finance,
            json={"import_file_id": imp.import_file_id, "external_message_ref": "REF-F-1", "is_mock": True},
        ).status_code
        == 403
    )

    # _evaluate_bank_link_preconditions -> 409 (no CustomsClearanceRecord)
    res_pre = client.post(
        f"/api/v1/customs-clearance/bank-link-sync/{imp.import_file_id}",
        headers=customs,
    )
    assert res_pre.status_code == 409
    assert res_pre.json()["detail"]["code"] == "CC_BANK_LINK_PRECONDITIONS_FAILED"
    assert db_session.query(CustomsClearanceRecord).filter_by(import_file_id=imp.import_file_id).count() == 0

    # _validate_bank_link_file_eligible -> 409 even with manager_override=True
    imp.status = "On Hold"
    db_session.commit()
    res_hold = client.post(
        "/api/v1/customs-clearance/bank-link-message",
        headers=gm,
        json={
            "import_file_id": imp.import_file_id,
            "external_message_ref": "REF-F-HOLD",
            "is_mock": True,
            "manager_override": True,
            "override_reason": "Override must never bypass eligibility guard",
        },
    )
    assert res_hold.status_code == 409
    assert db_session.query(CustomsClearanceRecord).filter_by(import_file_id=imp.import_file_id).count() == 0
    db_session.refresh(bdoc)
    assert bdoc.nafeza_bank_link_status == "PENDING"


# ── G. Real verified production confirmation still works normally ───────────


def test_g_real_production_webhook_with_valid_hmac_still_succeeds_and_syncs_bdoc(
    db_session, monkeypatch
):
    secret = "prod_real_hmac_secret_2026"
    imp, bdoc = _seed_ready_shipment(db_session, code="IMP-G-REAL")
    monkeypatch.setenv("CARGOX_MOCK_MODE", "false")
    monkeypatch.setenv("NAFEZA_INTEGRATION_MODE", "PRODUCTION")
    monkeypatch.setenv("NAFEZA_WEBHOOK_SECRET", secret)

    payload = NafezaBankLinkWebhookPayload(
        import_file_id=imp.import_file_id,
        external_message_ref="NAF-REAL-9001",
        source="NAFEZA_MTS",
        linked_bank_name="CIB",
        is_mock=False,
    )
    raw = json.dumps(payload.model_dump(mode="json"), sort_keys=True)
    sig = _sign(raw, secret)

    res = process_nafeza_bank_link_message_service(
        db_session,
        payload,
        signature_header=sig,
        raw_body=raw,
    )
    assert res["customs_procedures_unlocked"] is True
    assert res["is_simulated"] is False
    assert res["integration_mode"] == "LIVE"
    assert res["bank_link_message_source"] == "NAFEZA_MTS"

    db_session.refresh(bdoc)
    assert bdoc.nafeza_bank_link_status == "Linked & Verified"
    audit = db_session.query(AuditLog).filter_by(action="BANK_LINK_CONFIRMED").one()
    audit_data = json.loads(audit.new_values)
    assert audit_data["is_simulated"] is False
    assert audit_data["integration_mode"] == "LIVE"
