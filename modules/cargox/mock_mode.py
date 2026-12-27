"""
ImportFlow ERP — CargoX Mock Mode & Honest Simulation Engine
============================================================
Enforces clear distinction between live integration and simulation mode.
Defaults to MOCK_MODE = True until verified live credentials and hardware
tokens (FixedMisr / Egypt Trust PKI) are explicitly configured.
"""

import os
from typing import Dict, Any, Optional


class VerificationResult(dict):
    """
    Structured verification result that evaluates truthy only if verified=True.
    When mock=True, status is 'SIMULATED' and verified is False.
    """

    def __init__(
        self,
        verified: bool,
        status: str,
        mock: bool,
        message: str,
        is_simulated: Optional[bool] = None,
        **kwargs: Any,
    ):
        sim = is_simulated if is_simulated is not None else mock
        super().__init__(
            verified=verified,
            status=status,
            mock=mock,
            is_simulated=sim,
            message=message,
            **kwargs,
        )
        self.verified = verified
        self.status = status
        self.mock = mock
        self.is_simulated = sim
        self.message = message

    def __bool__(self) -> bool:
        return bool(self.verified)


def is_mock_mode() -> bool:
    """
    Returns True if CargoX is operating in MOCK / SIMULATION mode.
    Defaults to True (fail-safe simulation).
    Reads os.getenv("CARGOX_MOCK_MODE", "true").lower() in ("true", "1", "yes").
    """
    return os.getenv("CARGOX_MOCK_MODE", "true").strip().lower() in ("true", "1", "yes")


# Backward compatibility alias
is_cargox_mock_mode = is_mock_mode


def is_effective_mock_mode(mode: Optional[str] = None) -> bool:
    """
    Returns True if CargoX/Nafeza is operating in mock/simulation mode either via
    the environment toggle (CARGOX_MOCK_MODE) or an explicit request mode='MOCK'.
    Environment mock mode is fail-safe and overrides request mode='PRODUCTION'.
    """
    if is_cargox_mock_mode():
        return True
    if mode is not None and str(mode).strip().upper() == "MOCK":
        return True
    return False


_CARGOX_PLACEHOLDER_TOKENS = frozenset({
    "CARGOX_DEMO_TOKEN",
    "DEMO_TOKEN",
    "PLACEHOLDER",
    "CHANGEME",
})


def is_cargox_live_configured(api_token: Optional[str] = None) -> bool:
    """
    Checks if live CargoX blockchain gateway credentials & endpoint are configured.
    Placeholder demo tokens are treated as unconfigured.
    """
    url = os.getenv("CARGOX_API_URL", "").strip()
    raw_token = api_token if api_token is not None else os.getenv("CARGOX_API_TOKEN", "")
    token = (raw_token or "").strip()
    upper = token.upper()
    if not url or not token or upper in _CARGOX_PLACEHOLDER_TOKENS or upper.startswith("CARGOX_DEMO_"):
        return False
    return True


def is_nafeza_live_configured() -> bool:
    """
    Checks if live Nafeza MTS gateway credentials & endpoint are configured.
    Placeholder demo keys are treated as unconfigured.
    """
    url = os.getenv("NAFEZA_API_URL", "").strip()
    api_key = os.getenv("NAFEZA_API_KEY", "").strip()
    if not url or not api_key or api_key == "NAFEZA_DEMO_API_KEY_2026":
        return False
    return True


def is_pki_signer_configured() -> bool:
    """
    Checks if a real production PKI signer key or hardware token is configured.
    Placeholder or demo constants ('EGY_TRUST_PKI_KEY') are treated as unconfigured.
    """
    pki_key = os.getenv("EGY_TRUST_PKI_KEY", "").strip()
    if not pki_key or pki_key == "EGY_TRUST_PKI_KEY":
        return False
    return True


def get_nafeza_webhook_secret() -> str:
    """
    Retrieve configured shared secret for Nafeza incoming webhooks.
    Placeholder demo secrets are rejected in production mode.
    """
    secret = os.getenv("NAFEZA_WEBHOOK_SECRET", "").strip()
    if secret in ("NAFEZA_DEMO_SECRET", "DEMO_SECRET", ""):
        return ""
    return secret


def format_verification_result(
    is_valid: bool,
    details: Optional[str] = None,
) -> VerificationResult:
    """
    Formats signature or blockchain verification result honestly.
    If in mock mode, labels result as SIMULATED, never falsely claiming 'verified'.
    """
    mock = is_mock_mode()
    if mock:
        return VerificationResult(
            verified=False,
            status="SIMULATED",
            mock=True,
            is_simulated=True,
            message=details or "Operation executed in SIMULATION MODE. Not valid for official customs submission.",
        )
    return VerificationResult(
        verified=is_valid,
        status="VERIFIED" if is_valid else "FAILED",
        mock=False,
        is_simulated=False,
        message=details or ("Cryptographic attestation verified." if is_valid else "Verification failed."),
    )
