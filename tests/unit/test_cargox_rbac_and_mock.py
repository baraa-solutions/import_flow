"""
Unit Tests for WP-1.4: CargoX RBAC, Honest Simulation, and PKI Signer Hardening
tests/unit/test_cargox_rbac_and_mock.py
"""

import pytest
from unittest.mock import MagicMock
from fastapi import HTTPException
from fastapi.testclient import TestClient

from main import app
from modules.cargox.mock_mode import is_cargox_mock_mode, is_pki_signer_configured
from modules.cargox.pki_signer import CargoXPKISigner
from modules.cargox.cargox_blockchain_service import CargoXBlockchainService
from modules.cargox.model import CargoXEnvelope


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


def test_unauthenticated_cargox_call_rejected_with_invalid_token():
    """Access with invalid authorization token is rejected with 401."""
    client = TestClient(app)
    resp = client.get("/api/v1/cargox/envelopes", headers={"Authorization": "Bearer invalid_malformed_token_123"})
    assert resp.status_code == 401


def test_unauthorized_cargox_mutation_rejected():
    """User without cargox_nafeza.manage permission is rejected with 403."""
    from modules.auth.permissions import require_permission
    from database.models import User
    from unittest.mock import MagicMock

    dep = require_permission("cargox_nafeza.manage")
    mock_request = MagicMock()
    mock_db = MagicMock()

    viewer_user = User(
        user_id=888,
        username="viewer_user",
        email="viewer@test.com",
        role="CUSTOMS_SPECIALIST",
        is_active=True,
    )
    # Mock has_user_permission to return False for viewer
    from modules.auth import permissions
    orig_has_perm = permissions.has_user_permission
    permissions.has_user_permission = lambda db, user, perm: False
    try:
        with pytest.raises(HTTPException) as exc_info:
            # Call dependency function with viewer_user
            dep(request=mock_request, authorization=None, x_user_role="CUSTOMS_SPECIALIST", x_user_name="viewer_user", db=mock_db)
        assert exc_info.value.status_code == 403
        assert "cargox_nafeza.manage" in exc_info.value.detail
    finally:
        permissions.has_user_permission = orig_has_perm


def test_authorized_cargox_mutation_records_audit_username():
    """Authorized mutation records the authenticated user's username, not hardcoded ADMIN."""
    from modules.cargox.service import CargoXService
    from modules.auth import permissions
    from database.models import User

    client = TestClient(app)
    orig_create = CargoXService.create_envelope
    orig_fallback = permissions._dev_bypass_fallback_user
    captured_actor = {}

    def mock_create(db, payload, created_by="ADMIN"):
        captured_actor["actor"] = created_by
        from modules.cargox.schemas import CargoXEnvelopeResponse
        from datetime import datetime, timezone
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
