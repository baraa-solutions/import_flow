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
            "CRITICAL SECURITY CONFIGURATION ERROR: SECRET_KEY is not configured in the environment. "
            "System fails closed to prevent unencrypted or insecure data storage."
        )
    return secret


def get_previous_secret_keys() -> list[str]:
    """
    Retrieve optional previous secret keys for decrypt-only key rotation.
    Reads from PREVIOUS_SECRET_KEYS or SECRET_KEY_FALLBACKS (comma-separated list).
    Filters out empty values and current SECRET_KEY duplicates.
    """
    raw = os.getenv("PREVIOUS_SECRET_KEYS") or os.getenv("SECRET_KEY_FALLBACKS") or ""
    current = os.getenv("SECRET_KEY", "").strip()
    keys: list[str] = []
    for item in raw.split(","):
        k = item.strip()
        if k and k != current and k not in keys:
            keys.append(k)
    return keys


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
    if not message:
        return ""
    # 1. Bearer tokens
    sanitized = re.sub(
        r'(Bearer\s+)[A-Za-z0-9\-_.]+',
        r'\1[REDACTED]',
        message,
        flags=re.IGNORECASE,
    )
    # 2. Key-value credentials (e.g. password=..., secret: ..., token: ..., api_key=...)
    sanitized = re.sub(
        r'((?:password|secret|token|api_key|api-key|pki_key|private_key|auth_token)\s*[:=]\s*["\']?)([^"\'\s,;]+)(["\']?)',
        r'\1[REDACTED]\3',
        sanitized,
        flags=re.IGNORECASE,
    )
    # 3. PEM Private keys
    sanitized = re.sub(
        r'-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----',
        r'[REDACTED PRIVATE KEY]',
        sanitized,
    )
    return sanitized
