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
    rotate_email_password,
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
    legacy_key = "Old" + "Legacy" + "Key2025"
    current_key = "NewCurrentSecretKey2026_" + "Enterprise"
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


def test_previous_key_decrypt_and_rotation(monkeypatch):
    """
    Key rotation test:
    - Values encrypted with key1 can be decrypted when key1 is in PREVIOUS_SECRET_KEYS.
    - Encrypting with new SECRET_KEY (key2) uses key2.
    - rotate_email_password re-encrypts old value to key2.
    """
    key1 = "HistoricalSecretKey_2025_Alpha!!"
    key2 = "RotatedNewSecretKey_2026_Beta!!!"

    # 1. Encrypt with key1
    monkeypatch.setenv("SECRET_KEY", key1)
    monkeypatch.delenv("PREVIOUS_SECRET_KEYS", raising=False)
    original_plaintext = "SecretEnterpriseCredential99"
    token_under_key1 = encrypt_email_password(original_plaintext)

    # 2. Rotate keys: key2 is primary, key1 is previous
    monkeypatch.setenv("SECRET_KEY", key2)
    monkeypatch.setenv("PREVIOUS_SECRET_KEYS", key1)

    # Decrypt works seamlessly via MultiFernet
    decrypted = decrypt_email_password(token_under_key1)
    assert decrypted == original_plaintext

    # New encryptions strictly use key2
    new_token = encrypt_email_password("NewCredential")
    assert decrypt_email_password(new_token) == "NewCredential"

    # Re-encrypt old value with key2 via rotate_email_password
    rotated_token = rotate_email_password(token_under_key1)
    assert rotated_token.startswith(ENC_PREFIX)
    assert rotated_token != token_under_key1

    # Remove key1 from previous keys: rotated token still decrypts!
    monkeypatch.delenv("PREVIOUS_SECRET_KEYS", raising=False)
    assert decrypt_email_password(rotated_token) == original_plaintext


def test_check_encrypted_values_script_read_only(tmp_path, monkeypatch):
    """
    Contract test: Verifies that scripts/check_encrypted_values.py
    accurately audits encrypted values and NEVER mutates the database file (hash unchanged).
    """
    import sqlite3
    from scripts.check_encrypted_values import check_encrypted_values, compute_file_sha256

    db_file = tmp_path / "test_copy.db"
    key1 = "Key1_Secret_32_Bytes_For_Test!!"
    key2 = "Key2_Secret_32_Bytes_For_Test!!"

    # Create test SQLite database
    conn = sqlite3.connect(db_file)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE email_settings (
            settings_id INTEGER PRIMARY KEY,
            email_address TEXT,
            password TEXT
        )
    """)

    # Row 1: plaintext
    c.execute("INSERT INTO email_settings VALUES (1, 'plain@example.com', 'PlainPassword123')")

    # Row 2: encrypted with key1
    cipher1 = _fernet_for(key1)
    tok1 = cipher1.encrypt(b"SecretUnderKey1").decode("utf-8")
    c.execute("INSERT INTO email_settings VALUES (2, 'enc1@example.com', ?)", (f"{ENC_PREFIX}{tok1}",))

    # Row 3: encrypted with key2
    cipher2 = _fernet_for(key2)
    tok2 = cipher2.encrypt(b"SecretUnderKey2").decode("utf-8")
    c.execute("INSERT INTO email_settings VALUES (3, 'enc2@example.com', ?)", (f"{ENC_PREFIX}{tok2}",))

    conn.commit()
    conn.close()

    initial_hash = compute_file_sha256(db_file)

    # Configure environment: SECRET_KEY = key1, PREVIOUS_SECRET_KEYS = key2
    monkeypatch.setenv("SECRET_KEY", key1)
    monkeypatch.setenv("PREVIOUS_SECRET_KEYS", key2)

    report = check_encrypted_values(db_file)

    assert report["hash_unchanged"] is True
    assert report["hash_before"] == initial_hash
    assert report["hash_after"] == initial_hash
    assert compute_file_sha256(db_file) == initial_hash  # ZERO writes!

    es = report["email_settings"]
    assert es["total_rows"] == 3
    assert es["plaintext_passwords"] == 1
    assert es["encrypted_passwords"] == 2
    assert es["decryptable_with_current_key"] == 1
    assert es["decryptable_with_previous_keys"] == 1
    assert es["undecryptable"] == 0
