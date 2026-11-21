"""
ImportFlow ERP — CargoX Mock Mode & Honest Simulation Engine
============================================================
Enforces clear distinction between live integration and simulation mode.
Defaults to MOCK_MODE = True until verified live credentials and hardware
tokens (FixedMisr / Egypt Trust PKI) are explicitly configured.
"""

import os
from typing import Dict, Any, Optional


def is_mock_mode() -> bool:
    """
    Returns True if CargoX is operating in MOCK / SIMULATION mode.
    Defaults to True (fail-safe simulation).
    Reads os.getenv("CARGOX_MOCK_MODE", "true").lower() in ("true", "1", "yes").
    """
    return os.getenv("CARGOX_MOCK_MODE", "true").strip().lower() in ("true", "1", "yes")


# Backward compatibility alias
is_cargox_mock_mode = is_mock_mode


def is_pki_signer_configured() -> bool:
    """
    Checks if a real production PKI signer key or hardware token is configured.
    Placeholder or demo constants ('EGY_TRUST_PKI_KEY') are treated as unconfigured.
    """
    pki_key = os.getenv("EGY_TRUST_PKI_KEY", "").strip()
    if not pki_key or pki_key == "EGY_TRUST_PKI_KEY":
        return False
    return True


def format_verification_result(
    is_valid: bool,
    details: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Formats signature or blockchain verification result honestly.
    If in mock mode, labels result as SIMULATED, never falsely claiming 'verified'.
    """
    mock = is_cargox_mock_mode()
    if mock:
        return {
            "verified": False,
            "status": "SIMULATED",
            "mock": True,
            "message": details or "Operation executed in SIMULATION MODE. Not valid for official customs submission.",
        }
    return {
        "verified": is_valid,
        "status": "VERIFIED" if is_valid else "FAILED",
        "mock": False,
        "message": details or ("Cryptographic attestation verified." if is_valid else "Verification failed."),
    }
