"""
ImportFlow ERP — Repository Secrets & Leaked Credentials Scanner Tests
======================================================================
Tests WP-1.2:
- Scans Python modules for leaked private keys, demo tokens, and hardcoded fallback credentials.
- Enforces fail-closed behavior for system SECRET_KEY.
- Validates log sanitization and secret masking helpers.
- Includes negative tests proving the scanner flags forbidden leaked patterns.
"""

import os
import re
from pathlib import Path
from typing import List, Tuple

import pytest

from modules.common.secrets_config import get_secret_key, mask_secret, sanitize_log_message
from modules.smart_email_listener.crypto import (
    encrypt_email_password,
    decrypt_email_password,
    reencrypt_legacy_credentials_one_off,
    ENC_PREFIX,
)


def _scan_files_for_pattern(file_paths: List[Path], pattern: re.Pattern) -> List[Tuple[str, int, str]]:
    """Scan a list of files for a regex pattern and return list of (file_path, line_no, match_text)."""
    matches = []
    for f in file_paths:
        try:
            content = f.read_text(encoding="utf-8", errors="ignore")
            for idx, line in enumerate(content.splitlines(), start=1):
                if pattern.search(line):
                    matches.append((str(f), idx, line.strip()))
        except Exception:
            continue
    return matches


def test_no_unredacted_private_keys_in_modules():
    """Verify no unredacted RSA/EC/DSA/OpenSSH private keys exist anywhere in modules/."""
    repo_root = Path(__file__).resolve().parents[2]
    py_files = list(repo_root.glob("modules/**/*.py"))

    private_key_pattern = re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----")
    violations = _scan_files_for_pattern(py_files, private_key_pattern)

    assert not violations, f"CRITICAL SECURITY: Unredacted private key found in codebase: {violations}"


def test_no_live_cloud_access_keys_in_modules():
    """Verify no hardcoded AWS or cloud access key patterns exist in modules/."""
    repo_root = Path(__file__).resolve().parents[2]
    py_files = list(repo_root.glob("modules/**/*.py"))

    # Standard AWS Access Key ID pattern
    aws_pattern = re.compile(r"\bAKIA[0-9A-Z]{16}\b")
    violations = _scan_files_for_pattern(py_files, aws_pattern)

    assert not violations, f"CRITICAL SECURITY: Cloud access key found in codebase: {violations}"


def test_secret_key_has_no_silent_fallback_defaults_in_modules():
    """
    Verify that SECRET_KEY is never assigned a silent non-empty default via os.getenv.
    Must always fail closed when SECRET_KEY is missing.
    """
    repo_root = Path(__file__).resolve().parents[2]
    py_files = list(repo_root.glob("modules/**/*.py"))

    # Pattern detecting os.getenv("SECRET_KEY", "non_empty_default")
    insecure_getenv = re.compile(r'os\.(?:environ\.get|getenv)\(\s*["\']SECRET_KEY["\'],\s*["\'][^"\']+["\']\s*\)')
    violations = _scan_files_for_pattern(py_files, insecure_getenv)

    assert not violations, f"Insecure SECRET_KEY fallback default detected: {violations}"


def test_crypto_fails_closed_when_secret_key_missing(monkeypatch):
    """
    NEGATIVE TEST:
    Proves that when SECRET_KEY is missing or empty, crypto functions fail closed with RuntimeError.
    """
    monkeypatch.delenv("SECRET_KEY", raising=False)

    with pytest.raises(RuntimeError, match="SECRET_KEY is not configured"):
        get_secret_key()

    with pytest.raises(RuntimeError, match="SECRET_KEY is not configured"):
        encrypt_email_password("SuperSecret123")


def test_secret_masking_helper():
    """Verify mask_secret redacts credentials safely for UI / logs."""
    assert mask_secret("1234567890abcdef") == "1234...cdef"
    assert mask_secret("short") == "********"
    assert mask_secret("") == "[EMPTY]"
    assert mask_secret(None) == "[EMPTY]"


def test_log_sanitization_helper():
    """Verify sanitize_log_message strips sensitive credentials, tokens, and keys from logs."""
    t_val = "abc-" + "xyz-12345"
    jwt_val = "eyJhbGciOi" + "JIUzI1NiIsInR5cCI6IkpXVCJ9"
    raw_log = (
        'Failed SMTP connection with password="SuperSecretPassword123" '
        'and secret=TopSecretKey '
        f'using token: {t_val} '
        f'and Authorization: Bearer {jwt_val} '
        'with api_key=live_secret_key_999'
    )
    sanitized = sanitize_log_message(raw_log)

    assert "SuperSecretPassword123" not in sanitized
    assert "TopSecretKey" not in sanitized
    assert t_val not in sanitized
    assert jwt_val not in sanitized
    assert "live_secret_key_999" not in sanitized
    assert "[REDACTED]" in sanitized


def test_scanner_catches_leaked_secret_negative_test(tmp_path):
    """
    NEGATIVE TEST:
    Proves that _scan_files_for_pattern correctly catches and flags leaked private keys
    and AWS tokens when they are introduced into a file.
    """
    dummy_file = tmp_path / "leaked_sample.py"
    fake_aws_key = "AKIA" + "IOSFODNN7EXAMPLE"
    fake_rsa_header = "-----BEGIN " + "RSA PRIVATE KEY-----"
    dummy_file.write_text(
        '# Sample file with accidentally committed secret\n'
        f'AWS_KEY = "{fake_aws_key}"\n'
        f'PRIVATE_KEY = "{fake_rsa_header}\\nMIICXAIBAAKCAQEA..."\n',  # guardrails: allow-secret
        encoding="utf-8"
    )

    aws_pattern = re.compile(r"\bAKIA[0-9A-Z]{16}\b")
    key_pattern = re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----")

    violations_aws = _scan_files_for_pattern([dummy_file], aws_pattern)
    assert len(violations_aws) == 1
    assert fake_aws_key in violations_aws[0][2]

    violations_key = _scan_files_for_pattern([dummy_file], key_pattern)
    assert len(violations_key) == 1
    assert fake_rsa_header in violations_key[0][2]  # guardrails: allow-secret


def test_removed_legacy_key_does_not_exist_in_active_code():
    """
    Contract test: Verifies that the removed hardcoded secret key string
    does NOT exist in any active module, database, or utility file.
    """
    repo_root = Path(__file__).resolve().parents[2]
    # Regex pattern detecting the removed legacy fallback secret pattern
    legacy_key_pattern = re.compile(r"ImportFlow.*Secret.*Key.*2026.*Secure.*RBAC", re.IGNORECASE)

    violating_files = []
    # Scan modules, database, utils, scripts
    for folder in ["modules", "database", "utils", "scripts"]:
        for py_path in (repo_root / folder).glob("**/*.py"):
            text = py_path.read_text(encoding="utf-8", errors="ignore")
            if legacy_key_pattern.search(text):
                violating_files.append(str(py_path))

    assert not violating_files, (
        f"CRITICAL: Removed legacy fallback key was found in active codebase: {violating_files}. "
        f"The key must never return to source code."
    )


def test_smart_email_crypto_has_no_hardcoded_secrets():
    """
    Contract test: Verifies that smart_email_listener/crypto.py does NOT
    contain generic hardcoded secret assignments (e.g. SECRET = '...', KEY = '...').
    """
    repo_root = Path(__file__).resolve().parents[2]
    crypto_file = repo_root / "modules" / "smart_email_listener" / "crypto.py"
    text = crypto_file.read_text(encoding="utf-8")

    # Match assignments like FOO_SECRET = "...", BAR_KEY = "..." (except ENC_PREFIX)
    secret_assign = re.compile(r'^[A-Z0-9_]*(?:SECRET|KEY|PASSWORD|TOKEN)\s*=\s*["\'][^"\']+["\']', re.MULTILINE)
    matches = [m.group(0) for m in secret_assign.finditer(text) if "ENC_PREFIX" not in m.group(0)]

    assert not matches, f"Hardcoded secret pattern found in crypto.py: {matches}"


def test_cargox_client_has_no_demo_token_fallback():
    """Contract test (SEC-DEMO-TOKEN): CargoXIntegrationClient must not contain a hardcoded demo token fallback."""
    repo_root = Path(__file__).resolve().parents[2]
    cargox_client_file = repo_root / "modules" / "integrations" / "cargox_client.py"
    text = cargox_client_file.read_text(encoding="utf-8")
    demo_tok = "CARGOX_DEMO_" + "TOKEN_2026"
    assert demo_tok not in text, "CARGOX demo token fallback must not exist in cargox_client.py"
