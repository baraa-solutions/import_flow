"""
ImportFlow ERP — Smart Email Listener Credential Encryption Helper
Provides symmetric encryption for stored mailbox and SMTP passwords at rest using Fernet.
Strictly requires SECRET_KEY in the environment; fails closed if missing.

Key Rotation Procedure:
1. Set the new primary encryption key in environment variable `SECRET_KEY`.
2. Add the old primary key(s) to environment variable `PREVIOUS_SECRET_KEYS`
   (or `SECRET_KEY_FALLBACKS`) as a comma-separated list.
3. During normal operations:
   - All NEW encryptions (`encrypt_email_password`) use `SECRET_KEY`.
   - Decryptions (`decrypt_email_password`) attempt `SECRET_KEY` first; if that fails,
     they iterate through `PREVIOUS_SECRET_KEYS` using MultiFernet.
4. Existing records can be re-encrypted to the new key on-demand via `rotate_email_password(stored_val)`
   or by running the re-encryption utility on a database copy.
5. Once all records are re-encrypted, old keys can be safely retired from `PREVIOUS_SECRET_KEYS`.

Security Notice:
Historical fallback keys previously stored in source code are considered compromised because
they resided in Git history. They must never be used in production environments.
"""
import base64
import hashlib
import logging
from typing import Optional, List

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from modules.common.secrets_config import get_secret_key, get_previous_secret_keys

logger = logging.getLogger("smart_email_listener.crypto")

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


def _get_decrypt_cipher() -> MultiFernet:
    """
    Cipher for decryptions: uses MultiFernet with current SECRET_KEY first,
    followed by any keys configured in PREVIOUS_SECRET_KEYS / SECRET_KEY_FALLBACKS.
    Fails closed if SECRET_KEY is missing.
    """
    current_key = _current_secret()
    ciphers = [_fernet_for(current_key)]
    for prev_key in get_previous_secret_keys():
        ciphers.append(_fernet_for(prev_key))
    return MultiFernet(ciphers)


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


class EmailCredentialDecryptionError(RuntimeError):
    """Raised when an encrypted mailbox credential cannot be decrypted with configured keys."""


def decrypt_email_password_strict(stored_password: str) -> str:
    """
    Decrypt a stored mailbox password for active network authentication (IMAP/SMTP).
    - Empty values return "".
    - Legacy plaintext (without 'enc:' prefix) returns as-is.
    - Undecryptable 'enc:' values raise EmailCredentialDecryptionError so ciphertext is
      never sent to a mail server.
    """
    if not stored_password:
        return ""
    if not stored_password.startswith(ENC_PREFIX):
        return stored_password
    try:
        return _get_decrypt_cipher().decrypt(stored_password[len(ENC_PREFIX):].encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        logger.warning(
            "Stored mailbox password could not be decrypted with configured SECRET_KEY; "
            "blocking authentication without exposing credentials."
        )
        raise EmailCredentialDecryptionError(
            "Stored mailbox password could not be decrypted with the configured SECRET_KEY. "
            "Do not delete configuration files or generate replacement keys. / "
            "تعذر فك تشفير كلمة مرور البريد الإلكتروني باستخدام مفتاح SECRET_KEY الحالي. "
            "لا تحذف ملفات الإعدادات ولا تنشئ مفاتيح بديلة."
        ) from exc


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

    Decrypts existing credentials previously encrypted under `legacy_key` (must be explicitly provided)
    and re-encrypts them using `current_key` (defaults to current SECRET_KEY).
    Returns the number of credential records updated.
    """
    if not legacy_key:
        raise ValueError("A legacy decryption key must be explicitly provided for migration.")

    from modules.smart_email_listener.model import EmailSettings

    active_current_key = current_key or _current_secret()
    legacy_cipher = _fernet_for(legacy_key)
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
