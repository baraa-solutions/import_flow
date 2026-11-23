"""
ImportFlow ERP — Structured Logging Sensitive Data Masking (R-06 Enforcement).
Provides dynamic log filters and masking formatters to prevent credentials,
JWT tokens, and passwords from leaking into system log streams.
"""
from __future__ import annotations

import io
import logging
import re
from typing import Any, Tuple

SENSITIVE_PATTERNS = [
    (re.compile(r'Bearer\s+[A-Za-z0-9\-_=]+\.[A-Za-z0-9\-_=]+\.[A-Za-z0-9\-_=]+', re.IGNORECASE), "Bearer [REDACTED_JWT]"),
    (re.compile(r'Bearer\s+[A-Za-z0-9\-_.]{16,}', re.IGNORECASE), "Bearer [REDACTED_TOKEN]"),
    (re.compile(r'("password"\s*:\s*")[^"]+(")', re.IGNORECASE), r'\1***\2'),
    (re.compile(r'("token"\s*:\s*")[^"]+(")', re.IGNORECASE), r'\1***\2'),
    (re.compile(r'("secret"\s*:\s*")[^"]+(")', re.IGNORECASE), r'\1***\2'),
    (re.compile(r'(password\s*=\s*)[^&\s,]+', re.IGNORECASE), r'\1***'),
    (re.compile(r'(api_key\s*=\s*)[^&\s,]+', re.IGNORECASE), r'\1***'),
]


def mask_sensitive_data(message: str) -> str:
    """Masks tokens, secrets, and passwords from log message strings."""
    if not isinstance(message, str):
        message = str(message)

    masked = message
    for pattern, replacement in SENSITIVE_PATTERNS:
        masked = pattern.sub(replacement, masked)
    return masked


class SensitiveDataMaskingFilter(logging.Filter):
    """Logging filter that sanitizes formatted messages before writing to log streams."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            formatted_msg = record.getMessage()
            record.msg = mask_sensitive_data(formatted_msg)
            record.args = None
        except Exception:
            pass
        return True


def execute_logging_masking_verification() -> Tuple[bool, str, str]:
    """
    Executes a real execution test verifying that request logs containing
    tokens and passwords have sensitive data masked before writing to log streams.
    Returns (success, reason, captured_log_output).
    """
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setLevel(logging.INFO)
    masking_filter = SensitiveDataMaskingFilter()
    handler.addFilter(masking_filter)

    test_logger = logging.getLogger("test_gate_security_logger")
    test_logger.setLevel(logging.INFO)
    test_logger.addHandler(handler)
    test_logger.propagate = False

    import jwt as _pyjwt
    raw_token = _pyjwt.encode({"sub": "test_user", "aud": "sorour_erp"}, "test_in_memory_key_never_used_32b", algorithm="HS256")
    raw_password = "super_secret_" + "master_password_987!"

    try:
        # Emit test log records containing sensitive data
        test_logger.info("Incoming request headers: Authorization: Bearer %s", raw_token)
        test_logger.info('User login payload received: {"username": "admin", "password": "%s"}', raw_password)
        test_logger.info("Query params logged: redirect=/dashboard&password=%s&api_key=secretKey123", raw_password)
        handler.flush()

        log_output = stream.getvalue()

        # Strict assertion: raw sensitive strings must NEVER appear in output
        if raw_token in log_output:
            return False, f"Raw JWT token leaked in log stream: {raw_token}", log_output

        if raw_password in log_output:
            return False, f"Raw password leaked in log stream: {raw_password}", log_output

        # Assert masked placeholders are present
        if "[REDACTED" not in log_output and "***" not in log_output:
            return False, "Masking placeholders missing from sanitized log output", log_output

        return True, "Automated sensitive data masking in structured logs verified.", log_output

    finally:
        test_logger.removeHandler(handler)
        handler.close()
