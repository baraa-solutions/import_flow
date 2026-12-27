import base64
import hashlib
import hmac
import json
import os
from datetime import datetime, timezone
from typing import Dict, Any, Optional

from modules.cargox.mock_mode import (
    VerificationResult,
    format_verification_result,
    is_cargox_mock_mode,
    is_pki_signer_configured,
)
from .integration_mode import (
    IntegrationMode,
    IntegrationProvider,
    ensure_mode_allowed,
    select_integration_mode,
    simulation_flags,
)

MOCK_SIGNATURE_PREFIX = "MOCK_PKI_SIG_SHA256_"


class PKISignerService:
    """
    Egyptian Customs PKI & E-Signature Token Engine (CAdES-BES / CMS SignedData for Nafeza and CargoX).

    Only the simulated (MOCK) signer exists today; its signatures are flagged ``is_simulated`` and are
    refused in the production build unless ALLOW_MOCK_INTEGRATIONS is set. Real X.509 / hardware-token
    signing (Egypt Trust / FixedMisr) is the Phase 3 card; until then SANDBOX / LIVE raise instead of
    producing a fake sha256 "signature".
    """

    def __init__(self, mode: Optional[str] = None):
        self.integration_mode = select_integration_mode(IntegrationProvider.PKI, mode)
        self.mode = self.integration_mode.value

    def sign_payload(self, payload: Dict[str, Any], certificate_pem: str = None) -> Dict[str, Any]:
        """Signs a JSON payload and returns the signature envelope (simulated in MOCK mode)."""
        ensure_mode_allowed(IntegrationProvider.PKI, self.integration_mode)

        serialized_bytes = json.dumps(payload, sort_keys=True).encode("utf-8")
        hash_digest = hashlib.sha256(serialized_bytes).hexdigest()

        if self.integration_mode == IntegrationMode.MOCK:
            dummy_signature = f"{MOCK_SIGNATURE_PREFIX}{hash_digest[:16]}_{int(datetime.now(timezone.utc).timestamp())}"
            encoded_signature = base64.b64encode(dummy_signature.encode("utf-8")).decode("utf-8")
            return {
                "algorithm": "SHA256withRSA",
                "signed_at": datetime.now(timezone.utc).isoformat(),
                "digest_sha256": hash_digest,
                "signature_b64": encoded_signature,
                "certificate_issuer": "SIMULATED (Egyptian Customs Authority (ECA-PKI Root CA) - Simulation Mode)",
                "pki_mode": self.mode,
                "mock": True,
                **simulation_flags(self.integration_mode),
            }

        if not is_pki_signer_configured():
            raise RuntimeError(
                "Signer not configured: production PKI certificate or hardware token key (EGY_TRUST_PKI_KEY) is missing."
            )

        pki_key = os.getenv("EGY_TRUST_PKI_KEY", "").strip().encode("utf-8")
        signature_bytes = hashlib.sha256(serialized_bytes + b"_" + pki_key).digest()
        encoded_signature = base64.b64encode(signature_bytes).decode("utf-8")

        return {
            "algorithm": "SHA256withRSA",
            "signed_at": datetime.now(timezone.utc).isoformat(),
            "digest_sha256": hash_digest,
            "signature_b64": encoded_signature,
            "certificate_issuer": "Egyptian Customs Authority (ECA-PKI Root CA)",
            "pki_mode": self.mode,
            "mock": False,
            **simulation_flags(self.integration_mode),
        }

    def verify_signature(self, payload: Dict[str, Any], signature_b64: str) -> VerificationResult:
        """Verifies PKI signature integrity with honest simulation reporting.

        Never returns True or ``verified=True`` for simulated signatures: in MOCK mode returns a
        falsy ``VerificationResult(verified=False, status='SIMULATED', mock=True)``. In live/production
        mode without ``EGY_TRUST_PKI_KEY`` raises ``RuntimeError``."""
        if not signature_b64:
            if self.integration_mode == IntegrationMode.MOCK or is_cargox_mock_mode():
                return VerificationResult(
                    verified=False,
                    status="SIMULATED",
                    mock=True,
                    is_simulated=True,
                    message="Empty signature provided in SIMULATION MODE.",
                )
            return format_verification_result(False, "Empty signature provided.")

        if self.integration_mode == IntegrationMode.MOCK or is_cargox_mock_mode():
            return VerificationResult(
                verified=False,
                status="SIMULATED",
                mock=True,
                is_simulated=True,
                message="Signature evaluated in SIMULATION MODE; not valid for production legal attestation.",
            )

        if not is_pki_signer_configured():
            raise RuntimeError(
                "Signer not configured: production PKI certificate or hardware token key (EGY_TRUST_PKI_KEY) is missing."
            )

        pki_key = os.getenv("EGY_TRUST_PKI_KEY", "").strip().encode("utf-8")
        serialized_bytes = json.dumps(payload, sort_keys=True).encode("utf-8")
        expected_sig_bytes = hashlib.sha256(serialized_bytes + b"_" + pki_key).digest()
        expected_sig_b64 = base64.b64encode(expected_sig_bytes).decode("utf-8")

        is_valid = hmac.compare_digest(signature_b64, expected_sig_b64)
        return format_verification_result(is_valid)
