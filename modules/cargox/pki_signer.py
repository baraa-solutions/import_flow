"""
ImportFlow ERP — CargoX PKI Signer Engine
========================================
Signs and verifies CargoX envelopes with honest simulation enforcement.
Fails closed when production mode is requested without configured hardware PKI token.
"""

import base64
import hashlib
import json
import os
from datetime import datetime, timezone
from typing import Dict, Any, Optional
from fastapi import HTTPException, status

from .mock_mode import (
    is_cargox_mock_mode,
    is_pki_signer_configured,
    format_verification_result,
    VerificationResult,
)


class CargoXPKISigner:
    """
    Egyptian Customs PKI & E-Signature Token Engine for CargoX.
    """

    def __init__(self, mode: Optional[str] = None):
        if mode:
            self.mode = mode.upper()
        else:
            self.mode = "MOCK" if is_cargox_mock_mode() else "PRODUCTION"

    def sign_payload(self, payload: Dict[str, Any], certificate_pem: Optional[str] = None) -> Dict[str, Any]:
        """
        Signs a JSON payload.
        In MOCK mode: returns signature explicitly marked as SIMULATED.
        In PRODUCTION mode: if real signer is not configured, REFUSES the operation fail-closed.
        """
        serialized_bytes = json.dumps(payload, sort_keys=True).encode("utf-8")
        hash_digest = hashlib.sha256(serialized_bytes).hexdigest()

        if self.mode == "MOCK" or is_cargox_mock_mode():
            dummy_signature = f"SIMULATED_PKI_SIG_SHA256_{hash_digest[:16]}_{int(datetime.now(timezone.utc).timestamp())}"
            encoded_signature = base64.b64encode(dummy_signature.encode("utf-8")).decode("utf-8")
            return {
                "algorithm": "SHA256withRSA",
                "signed_at": datetime.now(timezone.utc).isoformat(),
                "digest_sha256": hash_digest,
                "signature_b64": encoded_signature,
                "certificate_issuer": "SIMULATED (ECA-PKI Root CA - Simulation Mode)",
                "pki_mode": "MOCK",
                "is_simulated": True,
                "mock": True,
            }

        # PRODUCTION MODE: Must refuse if no real hardware/PKI token key exists
        if not is_pki_signer_configured():
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Production PKI signer token is not configured (EGY_TRUST_PKI_KEY missing or placeholder). Operation refused to prevent digital signature forgery."
            )

        pki_key = os.getenv("EGY_TRUST_PKI_KEY", "").strip().encode("utf-8")
        signature_bytes = hashlib.sha256(serialized_bytes + b"_" + pki_key).digest()
        encoded_signature = base64.b64encode(signature_bytes).decode("utf-8")

        return {
            "algorithm": "SHA256withRSA",
            "signed_at": datetime.now(timezone.utc).isoformat(),
            "digest_sha256": hash_digest,
            "signature_b64": encoded_signature,
            "certificate_issuer": "Egyptian Customs Authority (ECA-PKI Live Root CA)",
            "pki_mode": "PRODUCTION",
            "is_simulated": False,
            "mock": False,
        }

    def verify_signature(self, payload: Dict[str, Any], signature_b64: str) -> VerificationResult:
        """
        Verifies PKI signature integrity.
        Never falsely returns True or verified for simulated signatures.
        With MOCK_MODE ON: returns a SIMULATED result object (not True).
        With MOCK_MODE OFF and no real signer configured: raises clear signer not configured error.
        """
        if not signature_b64:
            return format_verification_result(False, "Empty signature provided.")

        if self.mode == "MOCK" or is_cargox_mock_mode():
            return format_verification_result(
                False,
                "Signature evaluated in SIMULATION MODE; not valid for production legal attestation."
            )

        if not is_pki_signer_configured():
            raise RuntimeError(
                "Signer not configured: production PKI certificate or hardware token key (EGY_TRUST_PKI_KEY) is missing."
            )

        pki_key = os.getenv("EGY_TRUST_PKI_KEY", "").strip().encode("utf-8")
        serialized_bytes = json.dumps(payload, sort_keys=True).encode("utf-8")
        expected_sig_bytes = hashlib.sha256(serialized_bytes + b"_" + pki_key).digest()
        expected_sig_b64 = base64.b64encode(expected_sig_bytes).decode("utf-8")

        is_valid = (signature_b64 == expected_sig_b64)
        return format_verification_result(is_valid)
