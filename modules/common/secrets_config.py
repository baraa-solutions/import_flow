"""
ImportFlow ERP — Central Secrets Configuration & Safe Redaction
==============================================================
Provides secure retrieval of system secret keys from the environment or settings.
Enforces fail-closed behavior when required encryption keys are missing.
Ensures secrets and sensitive keys are never exposed in logs or exception messages.
"""

import os
import re
from typing import Optional


def get_secret_key() -> str:
    """
    Retrieve the system SECRET_KEY from the environment.
    Fails closed with a clear RuntimeError if the key is missing or blank.
    """
    secret = os.getenv("SECRET_KEY", "").strip()
    if not secret:
        raise RuntimeError(
            "CRITICAL SECURITY CONFIGURATION ERROR: SECRET_KEY is not set or empty in the environment. "
            "System fails closed to prevent unencrypted or insecure data storage."
        )
    return secret


def mask_secret(value: Optional[str], visible_chars: int = 4) -> str:
    """
    Safely masks a secret string for logging or UI display.
    Never exposes full credentials or tokens.
    """
    if not value:
        return "[EMPTY]"
    clean = str(value).strip()
    if len(clean) <= visible_chars * 2:
        return "********"
    return f"{clean[:visible_chars]}...{clean[-visible_chars:]}"


def sanitize_log_message(message: str) -> str:
    """
    Sanitize log messages by redacting common secret tokens, passwords, and keys.
    """
    return re.sub(
        r'((?:password|secret|token|api_key|pki_key)\s*[:=]\s*["\']?)([^"\'\s,;]+)(["\']?)',
        r'\1[REDACTED]\3',
        message,
        flags=re.IGNORECASE,
    )
