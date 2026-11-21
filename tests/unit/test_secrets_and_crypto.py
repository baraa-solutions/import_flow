"""
Unit Tests for WP-1.2: Secrets and Encryption Key Hardening
tests/unit/test_secrets_and_crypto.py
"""

import os
import re
from pathlib import Path
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from database.database import Base
from modules.common.secrets_config import get_secret_key, mask_secret, sanitize_log_message
from modules.smart_email_listener.crypto import (
    encrypt_email_password,
    decrypt_email_password,
    reencrypt_legacy_credentials_one_off,
    _fernet_for,
    ENC_PREFIX,
)
from modules.smart_email_listener.model import EmailSettings


def test_missing_secret_key_fails_closed(monkeypatch):
    """When SECRET_KEY is missing/empty, system fails closed with RuntimeError."""
    monkeypatch.delenv("SECRET_KEY", raising=False)
    with pytest.raises(RuntimeError, match="CRITICAL SECURITY CONFIGURATION ERROR"):
        get_secret_key()

    with pytest.raises(RuntimeError):
        encrypt_email_password("Secret1234")


def test_encrypt_decrypt_round_trip_with_configured_key(monkeypatch):
    """Encrypt and decrypt round trip works seamlessly with configured SECRET_KEY."""
    test_key = "Test_Secret_Key_32_Bytes_Long_String_For_Fernet!!"
    monkeypatch.setenv("SECRET_KEY", test_key)

    plaintext = "MySecureP@ssw0rd!"
    encrypted = encrypt_email_password(plaintext)
    assert encrypted.startswith(ENC_PREFIX)
    assert encrypted != plaintext

    decrypted = decrypt_email_password(encrypted)
    assert decrypted == plaintext


def test_mask_secret_and_log_sanitization():
    """Secrets are masked properly and sanitized in log messages."""
    assert mask_secret("1234567890abcdef") == "1234...cdef"
    assert mask_secret("short") == "********"
    assert mask_secret("") == "[EMPTY]"

    raw_msg = 'Connecting to SMTP with password="SuperSecretPassword123" and secret=Abc123Token'
    sanitized = sanitize_log_message(raw_msg)
    assert "SuperSecretPassword123" not in sanitized


def test_reencrypt_legacy_credentials_on_temp_db(monkeypatch):
    """One-off legacy re-encryption migrates legacy-encrypted passwords on a temp DB."""
    legacy_key = "OldLegacyKey2025"
    current_key = "NewCurrentSecretKey2026_Enterprise"
    monkeypatch.setenv("SECRET_KEY", current_key)

    # 1. Setup in-memory temp DB
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    db = Session()

    # 2. Insert row encrypted with legacy key
    legacy_cipher = _fernet_for(legacy_key)
    legacy_token = legacy_cipher.encrypt(b"LegacyMailboxPassword").decode("utf-8")
    legacy_stored = f"{ENC_PREFIX}{legacy_token}"

    setting = EmailSettings(
        provider_type="CUSTOM",
        email_address="ops@sorourlogistics.com",
        username="ops",
        _password=legacy_stored,
    )
    db.add(setting)
    db.commit()

    # Verify decrypt fails or returns stored string before re-encryption
    pre_decrypt = decrypt_email_password(setting._password)
    assert pre_decrypt != "LegacyMailboxPassword"

    # 3. Run re-encryption utility
    migrated_count = reencrypt_legacy_credentials_one_off(db, legacy_key=legacy_key, current_key=current_key)
    assert migrated_count == 1

    # 4. Now decrypt with current key must succeed!
    updated_setting = db.query(EmailSettings).first()
    post_decrypt = decrypt_email_password(updated_setting._password)
    assert post_decrypt == "LegacyMailboxPassword"


def test_repo_secret_scan_unit_test():
    """Scans Python codebase to ensure SECRET_KEY never has an insecure hardcoded fallback default."""
    repo_root = Path(__file__).resolve().parents[2]
    hardcoded_pattern = re.compile(r'os\.(?:environ\.get|getenv)\(\s*["\']SECRET_KEY["\'],\s*["\'][^"\']+["\']\s*\)')

    violations = []
    for py_file in repo_root.glob("modules/**/*.py"):
        text = py_file.read_text(encoding="utf-8", errors="ignore")
        if hardcoded_pattern.search(text):
            violations.append(str(py_file))

    assert not violations, f"Insecure SECRET_KEY fallback default found in: {violations}"
