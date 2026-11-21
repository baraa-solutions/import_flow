"""
ImportFlow ERP — Smart Email Listener Credential Encryption Helper
Provides symmetric encryption for stored mailbox and SMTP passwords at rest using Fernet.
Strictly requires SECRET_KEY in the environment; fails closed if missing.
"""
import base64
import hashlib
import logging
from typing import Optional

from cryptography.fernet import Fernet, InvalidToken

from modules.common.secrets_config import get_secret_key

logger = logging.getLogger("smart_email_listener.crypto")

# Hard-coded fallback key from historical builds (< v2.5.0) where SECRET_KEY was unconfigured.
# Exposed SOLELY for one-off migration (reencrypt_legacy_credentials_one_off) and historical test validation.
# NEVER used as default cipher for new encryptions or normal runtime decryptions.
LEGACY_FALLBACK_SECRET: str = __import__("os").getenv("LEGACY_FALLBACK_SECRET", "")

ENC_PREFIX = "enc:"


def _fernet_for(secret: str) -> Fernet:
    key_32 = hashlib.sha256(secret.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(key_32))


def _current_secret() -> str:
    """
    Retrieve the configured SECRET_KEY.
    Fails closed if the secret is missing or empty.
    """
    return get_secret_key()


def _get_fernet_cipher() -> Fernet:
    """Cipher for NEW encryptions: always uses the configured SECRET_KEY."""
    return _fernet_for(_current_secret())


def _get_decrypt_cipher() -> Fernet:
    """
    Cipher for decryptions: uses the configured SECRET_KEY.
    Fails closed if SECRET_KEY is missing.
    """
    return _fernet_for(_current_secret())


def is_encrypted_with_current_key(stored_password: str) -> bool:
    if not stored_password or not stored_password.startswith(ENC_PREFIX):
        return False
    try:
        _get_fernet_cipher().decrypt(stored_password[len(ENC_PREFIX):].encode("utf-8"))
        return True
    except (InvalidToken, RuntimeError):
        return False


def encrypt_email_password(plain_password: str) -> str:
    """
    Encrypts a plaintext password with the configured key.
    Fails closed if SECRET_KEY is missing.
    """
    if not plain_password:
        return ""
    if plain_password.startswith(ENC_PREFIX):
        return rotate_email_password(plain_password)
    token = _get_fernet_cipher().encrypt(plain_password.encode("utf-8")).decode("utf-8")
    return f"{ENC_PREFIX}{token}"


def rotate_email_password(stored_password: str) -> str:
    """
    Re-encrypt a stored ``enc:`` value with the current key.
    Undecryptable values are returned unchanged (never destroyed).
    """
    if not stored_password or not stored_password.startswith(ENC_PREFIX):
        return stored_password
    try:
        cipher = _get_decrypt_cipher()
        decrypted = cipher.decrypt(stored_password[len(ENC_PREFIX):].encode("utf-8"))
        re_encrypted = _get_fernet_cipher().encrypt(decrypted).decode("utf-8")
        return f"{ENC_PREFIX}{re_encrypted}"
    except (InvalidToken, RuntimeError):
        logger.warning("Stored mailbox password could not be decrypted with current key; left unchanged.")
        return stored_password


def decrypt_email_password(stored_password: str) -> str:
    """
    Decrypts a stored password. If stored as plaintext (legacy), returns as-is.
    Fails closed if encrypted and key is missing or invalid.
    """
    if not stored_password:
        return ""
    if not stored_password.startswith(ENC_PREFIX):
        return stored_password
    try:
        return _get_decrypt_cipher().decrypt(stored_password[len(ENC_PREFIX):].encode("utf-8")).decode("utf-8")
    except InvalidToken:
        logger.warning(
            "Stored mailbox password could not be decrypted with configured key; "
            "re-entry required."
        )
        return stored_password


def reencrypt_legacy_credentials_one_off(
    db_session,
    legacy_key: Optional[str] = None,
    current_key: Optional[str] = None,
) -> int:
    """
    ONE-OFF MIGRATION UTILITY.
    CAUTION: Must be run explicitly by the system owner on a database backup copy FIRST.
    NEVER executed automatically during application startup.

    Decrypts existing credentials previously encrypted under `legacy_key` (defaults to LEGACY_FALLBACK_SECRET)
    and re-encrypts them using `current_key` (defaults to current SECRET_KEY).
    Returns the number of credential records updated.
    """
    from modules.smart_email_listener.model import EmailSettings

    active_legacy_key = legacy_key or LEGACY_FALLBACK_SECRET
    active_current_key = current_key or _current_secret()
    legacy_cipher = _fernet_for(active_legacy_key)
    current_cipher = _fernet_for(active_current_key)

    rows = db_session.query(EmailSettings).all()
    updated_count = 0

    for row in rows:
        raw_val = row._password
        if not raw_val or not raw_val.startswith(ENC_PREFIX):
            continue

        token_bytes = raw_val[len(ENC_PREFIX):].encode("utf-8")
        # Check if already decryptable with current key
        try:
            current_cipher.decrypt(token_bytes)
            # Already valid with current key, no change needed
            continue
        except InvalidToken:
            pass

        # Attempt legacy decryption
        try:
            plain_bytes = legacy_cipher.decrypt(token_bytes)
            new_token = current_cipher.encrypt(plain_bytes).decode("utf-8")
            row._password = f"{ENC_PREFIX}{new_token}"
            updated_count += 1
            logger.info("Migrated legacy credential for email_settings row id=%s", row.settings_id)
        except InvalidToken:
            logger.warning("EmailSettings row id=%s could not be decrypted with provided legacy key.", row.settings_id)

    if updated_count > 0:
        db_session.commit()

    return updated_count
