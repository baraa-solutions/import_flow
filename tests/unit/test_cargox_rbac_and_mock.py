"""
Unit Tests for WP-1.4: CargoX RBAC, Honest Simulation, and PKI Signer Hardening
tests/unit/test_cargox_rbac_and_mock.py
"""

import hmac
import hashlib
import pytest
from unittest.mock import MagicMock
from fastapi import HTTPException
from fastapi.testclient import TestClient

from main import app
from modules.cargox.mock_mode import (
    is_cargox_mock_mode,
    is_pki_signer_configured,
    get_nafeza_webhook_secret,
)
from modules.cargox.pki_signer import CargoXPKISigner
from modules.integrations.pki_signer import PKISignerService
from modules.cargox.nafeza_client import (
    NafezaIntegrationClient,
    verify_nafeza_webhook,
    NafezaWebhookVerificationResult,
)
from modules.cargox.cargox_blockchain_service import CargoXBlockchainService
from modules.cargox.model import CargoXEnvelope
from modules.cargox.schemas import (
    CargoXEnvelopeResponse,
    CargoXSealAndTransferResponse,
    CargoXAcidVerificationReport,
    DigitalManifestResponse,
)


# ============================================================================
# 1. NEGATIVE TESTS: Authentication & RBAC (401 & 403)
# ============================================================================

def test_unauthenticated_cargox_call_rejected_with_no_token(monkeypatch):
    """Unauthenticated call with no Authorization header is rejected with 401 when dev bypass is disabled."""
    monkeypatch.setattr("modules.auth.permissions.ALLOW_DEV_AUTH_BYPASS", False)
    client = TestClient(app)
    resp = client.get("/api/v1/cargox/envelopes")
    assert resp.status_code == 401


def test_unauthenticated_cargox_call_rejected_with_invalid_token():
    """Access with invalid authorization token is rejected with 401."""
    client = TestClient(app)
    resp = client.get("/api/v1/cargox/envelopes", headers={"Authorization": "Bearer invalid_malformed_token_123"})
    assert resp.status_code == 401


def test_unauthorized_cargox_read_rejected():
    """User without cargox_nafeza.view permission is rejected with 403."""
    from modules.auth.permissions import require_permission
    from database.models import User

    dep = require_permission("cargox_nafeza.view")
    mock_request = MagicMock()
    mock_db = MagicMock()

    from modules.auth import permissions
    orig_has_perm = permissions.has_user_permission
    permissions.has_user_permission = lambda db, user, perm: False
    try:
        with pytest.raises(HTTPException) as exc_info:
            dep(request=mock_request, authorization=None, x_user_role="ACCOUNTANT", x_user_name="unauthorized_reader", db=mock_db)
        assert exc_info.value.status_code == 403
        assert "cargox_nafeza.view" in exc_info.value.detail
    finally:
        permissions.has_user_permission = orig_has_perm


def test_unauthorized_cargox_mutation_rejected():
    """User without cargox_nafeza.manage permission is rejected with 403."""
    from modules.auth.permissions import require_permission
    from database.models import User

    dep = require_permission("cargox_nafeza.manage")
    mock_request = MagicMock()
    mock_db = MagicMock()

    from modules.auth import permissions
    orig_has_perm = permissions.has_user_permission
    permissions.has_user_permission = lambda db, user, perm: False
    try:
        with pytest.raises(HTTPException) as exc_info:
            dep(request=mock_request, authorization=None, x_user_role="CUSTOMS_SPECIALIST", x_user_name="viewer_user", db=mock_db)
        assert exc_info.value.status_code == 403
        assert "cargox_nafeza.manage" in exc_info.value.detail
    finally:
        permissions.has_user_permission = orig_has_perm


def test_seeded_admin_user_has_full_cargox_access_via_bearer_token(monkeypatch):
    """Real seeded admin user accesses CargoX endpoints successfully via authentic Bearer token."""
    from database.database import SessionLocal
    from modules.users.model import User, Role
    from modules.auth.security import create_access_token, hash_password
    from modules.auth.seed_rbac import seed_rbac

    monkeypatch.setattr("modules.auth.permissions.ALLOW_DEV_AUTH_BYPASS", False)
    db = SessionLocal()
    try:
        seed_rbac(db)
        admin = db.query(User).filter(User.username == "admin").first()
        if not admin:
            admin_role = db.query(Role).filter(Role.role_code == "ADMIN").first()
            admin = User(
                username="admin",
                email="admin@importflow.internal",
                hashed_password=hash_password("AdminSecurePassword123!"),
                full_name="System Administrator",
                role="ADMIN",
                role_id=admin_role.role_id if admin_role else None,
                is_active=True,
                must_change_password=False,
                token_version=0,
            )
            db.add(admin)
            db.commit()
            db.refresh(admin)
        elif admin.must_change_password:
            admin.must_change_password = False
            db.commit()
            db.refresh(admin)

        token = create_access_token({"sub": str(admin.user_id), "role": admin.role, "tv": admin.token_version or 0})
        client = TestClient(app)
        resp = client.get("/api/v1/cargox/envelopes", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 200, f"Got {resp.status_code}: {resp.json()}"
    finally:
        db.close()


def test_seeded_roles_permission_linkage_in_database():
    """Verify that cargox_nafeza permissions are properly seeded in standard DB roles."""
    from database.database import SessionLocal
    from modules.users.model import Role, Permission
    from modules.auth.seed_rbac import seed_rbac

    db = SessionLocal()
    try:
        seed_rbac(db)
        # Check permissions exist in DB catalog
        perms = {p.permission_code for p in db.query(Permission).filter(Permission.permission_code.like("cargox_nafeza.%")).all()}
        assert "cargox_nafeza.view" in perms
        assert "cargox_nafeza.manage" in perms

        # Check role permissions in DB for CUSTOMS_OFFICER
        customs_role = db.query(Role).filter(Role.role_code == "CUSTOMS_OFFICER").first()
        assert customs_role is not None
        customs_perm_codes = {rp.permission.permission_code for rp in customs_role.role_permissions if rp.permission}
        assert "cargox_nafeza.view" in customs_perm_codes
        assert "cargox_nafeza.manage" in customs_perm_codes

        # Check role permissions in DB for GENERAL_MANAGER (view only)
        gm_role = db.query(Role).filter(Role.role_code == "GENERAL_MANAGER").first()
        assert gm_role is not None
        gm_perm_codes = {rp.permission.permission_code for rp in gm_role.role_permissions if rp.permission}
        assert "cargox_nafeza.view" in gm_perm_codes
        assert "cargox_nafeza.manage" not in gm_perm_codes
    finally:
        db.close()


def test_real_seeded_customs_officer_and_logistics_operator_tokens_against_routes(monkeypatch):
    """
    Real seeded CUSTOMS_OFFICER token is allowed (200 on read, 201 on create)
    while LOGISTICS_OPERATOR token receives 403 on both routes.
    """
    from database.database import SessionLocal
    from modules.users.model import User, Role
    from modules.auth.security import create_access_token, hash_password
    from modules.auth.seed_rbac import seed_rbac
    from unittest.mock import patch
    from modules.cargox.schemas import CargoXEnvelopeResponse
    from datetime import datetime, timezone

    monkeypatch.setattr("modules.auth.permissions.ALLOW_DEV_AUTH_BYPASS", False)
    db = SessionLocal()
    try:
        seed_rbac(db)
        customs_role = db.query(Role).filter(Role.role_code == "CUSTOMS_OFFICER").first()
        op_role = db.query(Role).filter(Role.role_code == "LOGISTICS_OPERATOR").first()
        assert customs_role is not None
        assert op_role is not None

        # Seed or get CUSTOMS_OFFICER user
        officer = db.query(User).filter(User.username == "seeded_customs_officer").first()
        if not officer:
            officer = User(
                username="seeded_customs_officer",
                email="officer@importflow.internal",
                hashed_password=hash_password("OfficerPass123!"),
                full_name="Customs Clearance Officer",
                role="CUSTOMS_OFFICER",
                role_id=customs_role.role_id,
                is_active=True,
                must_change_password=False,
                token_version=0,
            )
            db.add(officer)
            db.commit()
            db.refresh(officer)

        # Seed or get LOGISTICS_OPERATOR user
        operator = db.query(User).filter(User.username == "seeded_logistics_operator").first()
        if not operator:
            operator = User(
                username="seeded_logistics_operator",
                email="operator@importflow.internal",
                hashed_password=hash_password("OperatorPass123!"),
                full_name="Logistics Operations Specialist",
                role="LOGISTICS_OPERATOR",
                role_id=op_role.role_id,
                is_active=True,
                must_change_password=False,
                token_version=0,
            )
            db.add(operator)
            db.commit()
            db.refresh(operator)

        officer_token = create_access_token({"sub": str(officer.user_id), "role": officer.role, "tv": officer.token_version or 0})
        op_token = create_access_token({"sub": str(operator.user_id), "role": operator.role, "tv": operator.token_version or 0})

        client = TestClient(app)

        # 1. READ ROUTE: GET /api/v1/cargox/envelopes (requires cargox_nafeza.view)
        # CUSTOMS_OFFICER -> Allowed (200)
        resp_officer_read = client.get("/api/v1/cargox/envelopes", headers={"Authorization": f"Bearer {officer_token}"})
        assert resp_officer_read.status_code == 200, f"Expected 200 for officer, got {resp_officer_read.status_code}: {resp_officer_read.json()}"

        # LOGISTICS_OPERATOR -> Forbidden (403)
        resp_op_read = client.get("/api/v1/cargox/envelopes", headers={"Authorization": f"Bearer {op_token}"})
        assert resp_op_read.status_code == 403, f"Expected 403 for operator, got {resp_op_read.status_code}: {resp_op_read.json()}"

        # 2. WRITE ROUTE: POST /api/v1/cargox/envelopes (requires cargox_nafeza.manage)
        payload = {
            "acid_number": "2026112100000000001",
            "importer_company_name": "El-Nasr Trading",
            "supplier_name": "Shanghai Global",
            "supplier_cargox_id": "CGX-CN-8877",
            "notes": "Test envelope"
        }

        # LOGISTICS_OPERATOR -> Forbidden (403)
        resp_op_write = client.post("/api/v1/cargox/envelopes", json=payload, headers={"Authorization": f"Bearer {op_token}"})
        assert resp_op_write.status_code == 403, f"Expected 403 for operator write, got {resp_op_write.status_code}: {resp_op_write.json()}"

        # CUSTOMS_OFFICER -> Allowed (201)
        mock_resp = CargoXEnvelopeResponse(
            envelope_id=999,
            envelope_code="CGX-ENV-999",
            acid_number=payload["acid_number"],
            importer_company_name=payload["importer_company_name"],
            supplier_name=payload["supplier_name"],
            supplier_cargox_id=payload["supplier_cargox_id"],
            status="DRAFT",
            is_acid_verified=False,
            all_documents_sealed=False,
            is_active=True,
            created_at=datetime.now(timezone.utc),
            created_by=officer.username,
            updated_at=datetime.now(timezone.utc),
            updated_by=officer.username,
            documents=[],
            mock=True,
            is_simulated=True,
        )
        with patch("modules.cargox.service.CargoXService.create_envelope", return_value=mock_resp) as mock_create:
            resp_officer_write = client.post("/api/v1/cargox/envelopes", json=payload, headers={"Authorization": f"Bearer {officer_token}"})
            assert resp_officer_write.status_code == 201, f"Expected 201 for officer write, got {resp_officer_write.status_code}: {resp_officer_write.json()}"
            mock_create.assert_called_once()
            assert mock_create.call_args[1].get("created_by") == "seeded_customs_officer"
    finally:
        db.close()


def test_authorized_cargox_mutation_records_audit_username():
    """Authorized mutation records the authenticated user's username, never hardcoded ADMIN."""
    from modules.cargox.service import CargoXService
    from modules.auth import permissions
    from database.models import User
    from datetime import datetime, timezone

    client = TestClient(app)
    orig_create = CargoXService.create_envelope
    orig_fallback = permissions._dev_bypass_fallback_user
    captured_actor = {}

    def mock_create(db, payload, created_by="ADMIN"):
        captured_actor["actor"] = created_by
        return CargoXEnvelopeResponse(
            envelope_id=10,
            envelope_code="ENV-TEST",
            acid_number=payload.acid_number,
            importer_company_name=payload.importer_company_name,
            supplier_name=payload.supplier_name,
            supplier_cargox_id=payload.supplier_cargox_id,
            status="DRAFT",
            is_acid_verified=False,
            all_documents_sealed=False,
            is_active=True,
            created_at=datetime.now(timezone.utc),
            created_by=created_by,
            updated_at=datetime.now(timezone.utc),
            updated_by=created_by,
            documents=[],
            mock=True,
            is_simulated=True,
        )

    CargoXService.create_envelope = mock_create
    permissions._dev_bypass_fallback_user = lambda db, r, n: User(user_id=42, username="officer_samir", role="ADMIN", is_active=True)
    try:
        resp = client.post(
            "/api/v1/cargox/envelopes",
            json={
                "acid_number": "1234567890123456789",
                "importer_company_name": "Test Importer",
                "supplier_name": "Test Supplier",
                "supplier_cargox_id": "SUP-123",
            },
        )
        assert resp.status_code == 201
        assert captured_actor["actor"] == "officer_samir"
        assert captured_actor["actor"] != "ADMIN"
    finally:
        CargoXService.create_envelope = orig_create
        permissions._dev_bypass_fallback_user = orig_fallback


# ============================================================================
# 2. PKI SIGNER & HONEST SIGNATURE VERIFICATION TESTS
# ============================================================================

def test_mock_mode_defaults_to_true_when_unset(monkeypatch):
    """CargoX mock mode defaults to True for safety."""
    monkeypatch.delenv("CARGOX_MOCK_MODE", raising=False)
    assert is_cargox_mock_mode() is True

    monkeypatch.setenv("CARGOX_MOCK_MODE", "false")
    assert is_cargox_mock_mode() is False


def test_pki_signer_configured_detects_demo_key(monkeypatch):
    """Placeholder demo keys are recognized as unconfigured."""
    monkeypatch.setenv("EGY_TRUST_PKI_KEY", "EGY_TRUST_PKI_KEY")
    assert is_pki_signer_configured() is False

    monkeypatch.delenv("EGY_TRUST_PKI_KEY", raising=False)
    assert is_pki_signer_configured() is False

    monkeypatch.setenv("EGY_TRUST_PKI_KEY", "real_production_pki_hardware_secret_token_12345")
    assert is_pki_signer_configured() is True


def test_verify_signature_with_garbage_text_does_not_return_true(monkeypatch):
    """verify_signature with garbage text must NEVER return True."""
    monkeypatch.setenv("CARGOX_MOCK_MODE", "true")

    signer = CargoXPKISigner(mode="MOCK")
    payload = {"invoice_number": "INV-2026-001", "total_usd": 50000.0}

    # Test with CargoXPKISigner
    result = signer.verify_signature(payload, "garbage_fake_signature_abc12345")
    assert result != True
    assert result is not True
    assert bool(result) is False
    assert isinstance(result, dict)
    assert result["verified"] is False
    assert result["status"] == "SIMULATED"
    assert result["mock"] is True

    # Test with PKISignerService (integrations)
    legacy_signer = PKISignerService(mode="MOCK")
    legacy_res = legacy_signer.verify_signature(payload, "garbage_fake_signature_abc12345")
    assert legacy_res != True
    assert legacy_res is not True
    assert bool(legacy_res) is False
    assert legacy_res["verified"] is False
    assert legacy_res["status"] == "SIMULATED"


def test_verify_signature_production_without_key_raises_error(monkeypatch):
    """In production mode without configured PKI hardware key, verify_signature raises clear error."""
    monkeypatch.setenv("CARGOX_MOCK_MODE", "false")
    monkeypatch.delenv("EGY_TRUST_PKI_KEY", raising=False)

    signer = CargoXPKISigner(mode="PRODUCTION")
    with pytest.raises(RuntimeError) as exc_info:
        signer.verify_signature({"doc": "data"}, "any_signature")
    assert "Signer not configured" in str(exc_info.value)


def test_pki_signer_in_mock_mode_returns_simulated_payload(monkeypatch):
    """In mock mode, signature is honestly labeled SIMULATED and mock=True."""
    monkeypatch.setenv("CARGOX_MOCK_MODE", "true")
    signer = CargoXPKISigner(mode="MOCK")
    payload = {"test": 123}
    sig = signer.sign_payload(payload)

    assert sig["pki_mode"] == "MOCK"
    assert sig["is_simulated"] is True
    assert sig["mock"] is True
    assert "SIMULATED" in sig["certificate_issuer"]


def test_pki_signer_production_without_key_refuses(monkeypatch):
    """In production mode without configured key, signing raises 503 Service Unavailable."""
    monkeypatch.setenv("CARGOX_MOCK_MODE", "false")
    monkeypatch.delenv("EGY_TRUST_PKI_KEY", raising=False)

    signer = CargoXPKISigner(mode="PRODUCTION")
    with pytest.raises(HTTPException) as exc_info:
        signer.sign_payload({"test": "invoice"})
    assert exc_info.value.status_code == 503
    assert "Operation refused" in exc_info.value.detail


def test_verify_cryptographic_attestation_in_mock_mode_labels_simulated(monkeypatch):
    """In mock mode, verify_cryptographic_attestation returns SIMULATED and mock=True."""
    monkeypatch.setenv("CARGOX_MOCK_MODE", "true")

    env = CargoXEnvelope(
        envelope_id=1,
        envelope_code="ENV-TEST-001",
        acid_number="1234567890123456789",
        importer_company_name="Test Company",
        supplier_name="Test Supplier",
        supplier_cargox_id="SUP-001",
        pki_signature="MOCK_SIG",
        all_documents_sealed=True,
        customs_confirmation_receipt="MTS-REC-001",
    )

    result = CargoXBlockchainService.verify_cryptographic_attestation(env)
    assert isinstance(result, dict)
    assert result["verified"] is False
    assert result["status"] == "SIMULATED"
    assert result["mock"] is True
    assert result["is_simulated"] is True


# ============================================================================
# 3. NAFEZA WEBHOOK CRYPTOGRAPHIC VERIFICATION TESTS
# ============================================================================

def test_nafeza_webhook_junk_header_rejected_when_mock_off(monkeypatch):
    """When MOCK is OFF, a 12-character junk header is rejected (never accepted just because len > 10)."""
    monkeypatch.setenv("CARGOX_MOCK_MODE", "false")
    monkeypatch.setenv("NAFEZA_WEBHOOK_SECRET", "super_secret_webhook_key_2026")

    client = NafezaIntegrationClient(mode="PRODUCTION")
    junk_12_char_header = "123456789012"
    body = '{"event": "CUSTOMS_DISPATCH_CONFIRMED", "acid": "1234567890123456789"}'

    res = client.verify_webhook_signature(body, junk_12_char_header)
    assert res != True
    assert res is not True
    assert bool(res) is False
    assert res["valid"] is False
    assert res["status"] == "INVALID_SIGNATURE"
    assert res["mock"] is False


def test_nafeza_webhook_rejected_when_mock_off_and_no_secret_configured(monkeypatch):
    """When MOCK is OFF and no webhook secret is configured, webhook is refused fail-closed."""
    monkeypatch.setenv("CARGOX_MOCK_MODE", "false")
    monkeypatch.delenv("NAFEZA_WEBHOOK_SECRET", raising=False)

    client = NafezaIntegrationClient(mode="PRODUCTION")
    res = client.verify_webhook_signature('{"test": 1}', "any_sig_header")
    assert bool(res) is False
    assert res["valid"] is False
    assert res["status"] == "REFUSED_NO_SECRET"


def test_nafeza_webhook_mock_request_accepted_and_labeled_when_mock_on(monkeypatch):
    """When MOCK is ON, explicitly flagged mock requests are accepted and honestly labeled SIMULATED."""
    monkeypatch.setenv("CARGOX_MOCK_MODE", "true")

    client = NafezaIntegrationClient(mode="MOCK")
    body = '{"event": "ACID_ISSUED", "mock": true}'

    # Flagged via is_mock_request parameter
    res = client.verify_webhook_signature(body, "MOCK_SIG", is_mock_request=True)
    assert res["valid"] is True
    assert bool(res) is True
    assert res["status"] == "SIMULATED"
    assert res["mock"] is True
    assert res["is_simulated"] is True

    # Flagged via header prefix
    res2 = client.verify_webhook_signature('{"event": "ACID_ISSUED"}', "SIMULATED_HEADER_TOKEN")
    assert res2["valid"] is True
    assert res2["status"] == "SIMULATED"


def test_nafeza_webhook_unflagged_rejected_when_mock_on(monkeypatch):
    """When MOCK is ON, unflagged requests are rejected to prevent unverified data ingestion."""
    monkeypatch.setenv("CARGOX_MOCK_MODE", "true")

    client = NafezaIntegrationClient(mode="MOCK")
    body = '{"event": "ACID_ISSUED", "acid": "1234567890123456789"}'

    res = client.verify_webhook_signature(body, "arbitrary_unflagged_header")
    assert bool(res) is False
    assert res["valid"] is False
    assert res["status"] == "REJECTED_UNFLAGGED_MOCK"


def test_nafeza_webhook_valid_hmac_accepted_when_mock_off(monkeypatch):
    """When MOCK is OFF and valid HMAC-SHA256 signature is provided, it is verified."""
    secret = "production_nafeza_customs_shared_hmac_secret_44"
    monkeypatch.setenv("CARGOX_MOCK_MODE", "false")
    monkeypatch.setenv("NAFEZA_WEBHOOK_SECRET", secret)

    client = NafezaIntegrationClient(mode="PRODUCTION")
    body = '{"event": "DECLARATION_CLEARED", "declaration_46": "46-2026-9901"}'
    valid_sig = hmac.new(secret.encode("utf-8"), body.encode("utf-8"), hashlib.sha256).hexdigest()

    res = client.verify_webhook_signature(body, valid_sig)
    assert res["valid"] is True
    assert bool(res) is True
    assert res["status"] == "VERIFIED"
    assert res["mock"] is False


# ============================================================================
# 4. RESPONSE MODELS MOCK LABELS
# ============================================================================

def test_cargox_response_schemas_carry_mock_flag():
    """All CargoX API response schemas carry mock=True and is_simulated=True."""
    from datetime import datetime, timezone

    env_resp = CargoXEnvelopeResponse(
        envelope_id=1,
        envelope_code="CGX-ENV-001",
        acid_number="1234567890123456789",
        importer_company_name="Test Importer",
        supplier_name="Test Supplier",
        supplier_cargox_id="SUP-001",
        status="DRAFT",
        is_acid_verified=False,
        all_documents_sealed=False,
        is_active=True,
        created_at=datetime.now(timezone.utc),
        created_by="officer_samir",
        updated_at=datetime.now(timezone.utc),
        updated_by="officer_samir",
        documents=[],
    )
    assert env_resp.mock is True
    assert env_resp.is_simulated is True

    manifest_resp = DigitalManifestResponse(
        envelope_id=1,
        envelope_code="CGX-ENV-001",
        acid_number="1234567890123456789",
        manifest_json={"blockchain": {"status": "SIMULATED", "mock": True}},
        exported_at=datetime.now(timezone.utc),
        formatted_summary="Summary",
    )
    assert manifest_resp.mock is True
    assert manifest_resp.is_simulated is True
