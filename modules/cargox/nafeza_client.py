"""
ImportFlow ERP — Nafeza Customs Integration Client & Honest Webhook Verification
=============================================================================
Enforces cryptographic HMAC signature checks on incoming Nafeza webhooks in production,
and strict mock labeling in simulation mode. Never accepts signatures based on length.
"""

import base64
import hashlib
import hmac
import json
import os
import uuid
from datetime import datetime, timedelta, timezone
from typing import Dict, Any, Optional, List
from fastapi import HTTPException, status

from .mock_mode import is_cargox_mock_mode, get_nafeza_webhook_secret
from .pki_signer import CargoXPKISigner


class NafezaWebhookVerificationResult(dict):
    """
    Structured verification result for Nafeza webhooks.
    Evaluates truthy only when valid is True.
    """

    def __init__(
        self,
        valid: bool,
        status: str,
        mock: bool,
        message: str,
        is_simulated: Optional[bool] = None,
        **kwargs: Any,
    ):
        sim = is_simulated if is_simulated is not None else mock
        super().__init__(
            valid=valid,
            status=status,
            mock=mock,
            is_simulated=sim,
            message=message,
            **kwargs,
        )
        self.valid = valid
        self.status = status
        self.mock = mock
        self.is_simulated = sim
        self.message = message

    def __bool__(self) -> bool:
        return bool(self.valid)


def verify_nafeza_webhook(
    webhook_body: str,
    signature_header: str,
    is_mock_request: bool = False,
    mode: Optional[str] = None,
) -> NafezaWebhookVerificationResult:
    """
    Verifies HMAC signature on incoming Nafeza webhook payload.

    - When MOCK_MODE is ON: Accepts only requests explicitly flagged as mock, labeling them SIMULATED.
    - When MOCK_MODE is OFF: Requires real HMAC signature matching configured secret (constant-time compare).
    - NEVER accepts headers just because len > 10.
    """
    effective_mock = (mode == "MOCK") if mode else is_cargox_mock_mode()

    if effective_mock:
        # Must be explicitly flagged as mock
        flagged = is_mock_request
        if not flagged:
            # Check signature header or body for explicit mock markers
            sig_clean = (signature_header or "").strip().upper()
            if sig_clean.startswith("MOCK") or sig_clean.startswith("SIMULATED"):
                flagged = True
            elif webhook_body:
                try:
                    parsed = json.loads(webhook_body)
                    if isinstance(parsed, dict) and (parsed.get("mock") is True or parsed.get("is_mock") is True):
                        flagged = True
                except Exception:
                    pass

        if flagged:
            return NafezaWebhookVerificationResult(
                valid=True,
                status="SIMULATED",
                mock=True,
                is_simulated=True,
                message="Nafeza webhook accepted under SIMULATION MODE. Not an official customs dispatch.",
            )
        else:
            return NafezaWebhookVerificationResult(
                valid=False,
                status="REJECTED_UNFLAGGED_MOCK",
                mock=True,
                is_simulated=True,
                message="In simulation mode, incoming Nafeza webhooks must be explicitly flagged as mock.",
            )

    # PRODUCTION MODE (MOCK OFF)
    body_flagged_mock = False
    if webhook_body:
        try:
            parsed = json.loads(webhook_body)
            if isinstance(parsed, dict) and (parsed.get("mock") is True or parsed.get("is_mock") is True):
                body_flagged_mock = True
        except Exception:
            pass
    if is_mock_request or body_flagged_mock:
        return NafezaWebhookVerificationResult(
            valid=False,
            status="REJECTED_MOCK_IN_PRODUCTION",
            mock=False,
            is_simulated=False,
            message="Simulated Nafeza webhooks are strictly rejected in PRODUCTION mode.",
        )

    secret = get_nafeza_webhook_secret()
    if not secret:
        return NafezaWebhookVerificationResult(
            valid=False,
            status="REFUSED_NO_SECRET",
            mock=False,
            is_simulated=False,
            message="Nafeza webhook secret is not configured in settings. Webhook rejected fail-closed.",
        )

    if not signature_header or not signature_header.strip():
        return NafezaWebhookVerificationResult(
            valid=False,
            status="MISSING_SIGNATURE",
            mock=False,
            is_simulated=False,
            message="Missing signature header in incoming webhook.",
        )

    body_bytes = webhook_body.encode("utf-8") if isinstance(webhook_body, str) else bytes(webhook_body)
    secret_bytes = secret.encode("utf-8")

    expected_hex = hmac.new(secret_bytes, body_bytes, hashlib.sha256).hexdigest()
    expected_b64 = base64.b64encode(hmac.new(secret_bytes, body_bytes, hashlib.sha256).digest()).decode("utf-8")

    sig_clean = signature_header.strip()
    is_match = hmac.compare_digest(expected_hex, sig_clean) or hmac.compare_digest(expected_b64, sig_clean)

    if is_match:
        return NafezaWebhookVerificationResult(
            valid=True,
            status="VERIFIED",
            mock=False,
            is_simulated=False,
            message="Nafeza webhook HMAC signature verified cryptographically.",
        )

    return NafezaWebhookVerificationResult(
        valid=False,
        status="INVALID_SIGNATURE",
        mock=False,
        is_simulated=False,
        message="Nafeza webhook signature verification failed (digest mismatch).",
    )


class NafezaIntegrationClient:
    """
    Official Nafeza (MTS - National Single Window for Egyptian Foreign Trade) Client.
    Supports ACID Application, Customs Declaration (Form 46) Polling, and Honest Webhook Verification.
    """

    def __init__(self, mode: Optional[str] = None, api_key: Optional[str] = None):
        if mode:
            self.mode = mode.upper()
        else:
            self.mode = "MOCK" if is_cargox_mock_mode() else "PRODUCTION"
        self.api_key = api_key or os.getenv("NAFEZA_API_KEY", "")
        self.signer = CargoXPKISigner(mode=self.mode)

    def request_acid_number(
        self,
        importer_id: str,
        exporter_id: str,
        exporter_country_code: str,
        tariff_hs_codes: List[str],
        invoice_value_usd: float,
    ) -> Dict[str, Any]:
        """
        Submits ACID Request to Nafeza Gate.
        """
        payload = {
            "importer_id": importer_id,
            "exporter_id": exporter_id,
            "exporter_country_code": exporter_country_code,
            "tariff_hs_codes": tariff_hs_codes,
            "invoice_value_usd": invoice_value_usd,
            "requested_at": datetime.now(timezone.utc).isoformat(),
        }

        pki_sig = self.signer.sign_payload(payload)
        is_mock = (self.mode == "MOCK" or is_cargox_mock_mode())
        if not is_mock:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=(
                    "Production Nafeza MTS ACID gateway is not connected/configured; "
                    "local fake ACID generation is refused fail-closed in PRODUCTION mode."
                ),
            )

        # Generate realistic 19-digit Egyptian ACID format (simulated only)
        clean_importer = importer_id.replace("-", "").strip()[:9].zfill(9)
        random_acid = f"{clean_importer}{datetime.now().strftime('%m%d')}{uuid.uuid4().hex[:6].upper()}"[:19]
        validity_end = (datetime.now(timezone.utc) + timedelta(days=90)).strftime("%Y-%m-%d")

        return {
            "status": "APPROVED",
            "acid_number": random_acid,
            "issue_date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "expiry_date": validity_end,
            "nafeza_reference_id": f"NAF-REQ-{uuid.uuid4().hex[:8].upper()}",
            "pki_signature": pki_sig,
            "integration_mode": "MOCK",
            "mock": True,
            "is_simulated": True,
            "message": "ACID Number issued under SIMULATION MODE.",
        }

    def verify_webhook_signature(
        self,
        webhook_body: str,
        signature_header: str,
        is_mock_request: bool = False,
    ) -> NafezaWebhookVerificationResult:
        """
        Verifies HMAC / RSA signature on incoming Nafeza webhook payloads.
        Rejects arbitrary headers based on length.
        """
        return verify_nafeza_webhook(
            webhook_body=webhook_body,
            signature_header=signature_header,
            is_mock_request=is_mock_request,
            mode=self.mode,
        )
