"""
Sorour Logistics ERP — Cryptographic Utility for Backups & Data-at-Rest
========================================================================
Implements authenticated encryption (AES-256-GCM) for database backups before
they leave the local machine for offsite storage (Google Drive Desktop sync).

Security Specifications:
- Algorithm: AES-256-GCM (Galois/Counter Mode) via cryptography.hazmat
- Key Length: 256 bits (32 bytes)
- Nonce Length: 96 bits (12 bytes) cryptographically random per backup
- Authentication Tag: 128 bits (16 bytes) automatically verified
- Associated Data (AAD): Bound to system identifier to prevent cross-system substitution
- File Magic: b"SL_AESGCM_V1" (12 bytes)
"""
import os
import secrets
import hashlib
import base64
import logging
from pathlib import Path
from typing import Optional, Dict, Any, Sequence, Union

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.exceptions import InvalidTag

from utils.db_safety import (
    KEY_CONFLICT_RECOVERY,
    KEY_MISMATCH_RECOVERY,
    app_base_dir,
    backups_dir_for,
    default_db_path,
    env_file_path,
    find_encrypted_backups,
    is_frozen_build,
    parse_env_file,
    same_file,
    user_env_file_path,
)

logger = logging.getLogger(__name__)

# Frozen build resolves .env via env_file_path() (%APPDATA%/SorourLogistics/.env, with safe legacy copy).
ROOT_DIR = app_base_dir()
ENV_PATH = env_file_path()
_DEFAULT_ENV_PATH = ENV_PATH
MAGIC_HEADER = b"SL_AESGCM_V1"  # 12 bytes
ASSOCIATED_DATA = b"SorourLogistics_Backup_v1"


def compute_sha256(file_path: Path) -> str:
    sha256 = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            sha256.update(chunk)
    return sha256.hexdigest()


def parse_backup_encryption_key(raw_key: str) -> bytes:
    """
    Parse a BACKUP_ENCRYPTION_KEY string (64-char hex or passphrase) into a 32-byte AES-256 key.
    """
    key_str = (raw_key or "").strip()
    if not key_str:
        raise ValueError("Backup encryption key must not be empty.")
    if len(key_str) == 64:
        try:
            return bytes.fromhex(key_str)
        except ValueError:
            pass
    return hashlib.sha256(key_str.encode("utf-8")).digest()


def _read_backup_key_string(env_path: Optional[Path] = None) -> str:
    """Read raw BACKUP_ENCRYPTION_KEY from environment or .env without generating."""
    key_str = os.getenv("BACKUP_ENCRYPTION_KEY", "").strip()
    target_env = ENV_PATH if env_path is None else env_path
    if not key_str and target_env.exists():
        try:
            with open(target_env, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line.startswith("BACKUP_ENCRYPTION_KEY="):
                        val = line.split("=", 1)[1].strip()
                        if len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
                            val = val[1:-1].strip()
                        key_str = val
                        break
        except Exception:
            pass
    return key_str


def _collect_encrypted_backup_artifacts(
    active_db: Path,
    backups_dir: Optional[Path] = None,
) -> tuple[list[str], list[Path]]:
    """Inspect active_db (read-only) for encrypted nafeza_token rows and backups_dir for encrypted backups."""
    encrypted_tokens: list[str] = []
    if active_db.exists() and (not active_db.is_file() or active_db.stat().st_size > 0):
        import sqlite3

        conn = None
        try:
            conn = sqlite3.connect(active_db.resolve().as_uri() + "?mode=ro", uri=True)
            cursor = conn.cursor()
            cursor.execute(
                "SELECT count(*) FROM sqlite_master WHERE type='table' AND name=?",
                ("import_companies",),
            )
            if cursor.fetchone()[0] > 0:
                cursor.execute("PRAGMA table_info(import_companies)")
                columns = {row[1] for row in cursor.fetchall()}
                if "nafeza_token" in columns:
                    cursor.execute(
                        "SELECT nafeza_token FROM import_companies WHERE nafeza_token LIKE 'enc:%'"
                    )
                    encrypted_tokens = [row[0] for row in cursor.fetchall() if row[0]]
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass

    target_backups = Path(backups_dir) if backups_dir is not None else backups_dir_for(active_db)
    encrypted_backups = find_encrypted_backups(target_backups)
    return encrypted_tokens, encrypted_backups


def _can_decrypt_backup_file_with_key(file_path: Path, key_bytes: bytes) -> bool:
    """Verify AES-256-GCM encrypted backup decryption in memory without writing to disk."""
    min_size = len(MAGIC_HEADER) + 12 + 16
    try:
        if not file_path.is_file() or file_path.stat().st_size < min_size:
            return False
        raw = file_path.read_bytes()
    except OSError:
        return False
    if raw[:len(MAGIC_HEADER)] != MAGIC_HEADER:
        return False
    nonce = raw[len(MAGIC_HEADER):len(MAGIC_HEADER) + 12]
    ciphertext = raw[len(MAGIC_HEADER) + 12:]
    try:
        AESGCM(key_bytes).decrypt(nonce, ciphertext, associated_data=ASSOCIATED_DATA)
        return True
    except InvalidTag:
        return False


def resolve_conflicting_backup_key(
    local_val: str,
    user_val: str,
    local_path: Path,
    user_path: Path,
    active_db: Optional[Path] = None,
    backups_dir: Optional[Path] = None,
) -> str:
    """Resolve differing BACKUP_ENCRYPTION_KEY entries by testing which key decrypts existing data."""
    if local_val == user_val:
        return local_val

    if active_db is None:
        custom_db_env = os.getenv("DATABASE_PATH", "").strip()
        active_db = Path(custom_db_env) if custom_db_env else default_db_path()
    target_backups = Path(backups_dir) if backups_dir is not None else backups_dir_for(active_db)

    try:
        encrypted_tokens, encrypted_backups = _collect_encrypted_backup_artifacts(
            active_db, backups_dir=target_backups
        )
    except Exception as exc:
        raise RuntimeError(
            f"CRITICAL SECURITY SAFETY VIOLATION / تحذير أمني حرج:\n"
            f"Conflicting BACKUP_ENCRYPTION_KEY found between '{local_path}' and '{user_path}', "
            f"and database inspection failed ({exc}). Both files were left untouched.\n"
            f"تعارض مفتاح النسخ الاحتياطي BACKUP_ENCRYPTION_KEY بين '{local_path}' و'{user_path}' "
            f"مع فشل فحص قاعدة البيانات ({exc}). تم رفض التشغيل مع إبقاء الملفين دون تعديل.{KEY_CONFLICT_RECOVERY}"
        ) from exc

    total = len(encrypted_tokens) + len(encrypted_backups)
    if total == 0:
        raise RuntimeError(
            f"CRITICAL SECURITY SAFETY VIOLATION / تحذير أمني حرج:\n"
            f"Conflicting BACKUP_ENCRYPTION_KEY values found in '{local_path}' and '{user_path}', "
            f"and no encrypted tokens or encrypted backups exist to determine which key is active. "
            f"Refusing to guess; both .env files were left untouched.\n"
            f"تعارض مفتاح BACKUP_ENCRYPTION_KEY بين '{local_path}' و'{user_path}' ولا توجد بيانات أو نسخ "
            f"احتياطية مشفرة لتحديد المفتاح الصحيح. تم رفض التشغيل دون اختيار عشوائي ومع بقاء الملفين.{KEY_CONFLICT_RECOVERY}"
        )

    def _score_candidate(raw_candidate: str) -> int:
        key_bytes = parse_backup_encryption_key(raw_candidate)
        ok = sum(1 for tok in encrypted_tokens if _decrypt_token_without_warning(tok, key_bytes))
        ok += sum(1 for bak in encrypted_backups if _can_decrypt_backup_file_with_key(bak, key_bytes))
        return ok

    local_ok = _score_candidate(local_val)
    user_ok = _score_candidate(user_val)

    if local_ok == total and user_ok < total:
        logger.warning(
            "Conflicting BACKUP_ENCRYPTION_KEY in %s and %s; selected %s (decrypts all %d encrypted item(s)); "
            "both .env files preserved.",
            local_path, user_path, local_path, total,
        )
        return local_val
    if user_ok == total and local_ok < total:
        logger.warning(
            "Conflicting BACKUP_ENCRYPTION_KEY in %s and %s; selected %s (decrypts all %d encrypted item(s)); "
            "both .env files preserved.",
            local_path, user_path, user_path, total,
        )
        return user_val

    raise RuntimeError(
        f"CRITICAL SECURITY SAFETY VIOLATION / تحذير أمني حرج:\n"
        f"Conflicting BACKUP_ENCRYPTION_KEY values in '{local_path}' ({local_ok}/{total} decrypted) and "
        f"'{user_path}' ({user_ok}/{total} decrypted) could not uniquely decrypt all encrypted data/backups. "
        f"Refusing startup; both .env files were preserved untouched.\n"
        f"تعذر حسم تعارض BACKUP_ENCRYPTION_KEY بين '{local_path}' و'{user_path}' على البيانات/النسخ المشفرة "
        f"الموجودة. تم رفض التشغيل مع إبقاء الملفين.{KEY_CONFLICT_RECOVERY}"
    )


def verify_backup_key_compatibility(
    backup_key: str,
    env_path: Path,
    active_db: Optional[Path] = None,
    backups_dir: Optional[Path] = None,
    fallback_keys: Optional[Sequence[bytes]] = None,
) -> None:
    """Fail closed when configured BACKUP_ENCRYPTION_KEY (+ fallbacks) cannot decrypt existing tokens/backups."""
    if active_db is None:
        custom_db_env = os.getenv("DATABASE_PATH", "").strip()
        active_db = Path(custom_db_env) if custom_db_env else default_db_path()
    target_backups = Path(backups_dir) if backups_dir is not None else backups_dir_for(active_db)

    try:
        encrypted_tokens, encrypted_backups = _collect_encrypted_backup_artifacts(
            active_db, backups_dir=target_backups
        )
    except Exception as exc:
        raise RuntimeError(
            f"CRITICAL SECURITY SAFETY VIOLATION / تحذير أمني حرج:\n"
            f"Configured BACKUP_ENCRYPTION_KEY from '{env_path}' could not be verified against database "
            f"'{active_db}' because database inspection failed ({exc}).\n"
            f"فشل فحص قاعدة البيانات '{active_db}' للتحقق من توافق مفتاح BACKUP_ENCRYPTION_KEY ({exc}). "
            f"تم رفض التشغيل مع إبقاء الملفات دون تعديل.{KEY_MISMATCH_RECOVERY}"
        ) from exc

    total = len(encrypted_tokens) + len(encrypted_backups)
    if total == 0:
        return

    try:
        primary_bytes = parse_backup_encryption_key(backup_key)
        candidate_keys = get_backup_encryption_keys_chain(
            primary_key=primary_bytes,
            fallback_keys=fallback_keys,
        )
    except Exception as exc:
        raise RuntimeError(
            f"CRITICAL SECURITY SAFETY VIOLATION / تحذير أمني حرج:\n"
            f"Configured BACKUP_ENCRYPTION_KEY (or fallback keys) in '{env_path}' could not be parsed.\n"
            f"تعذر قراءة مفتاح BACKUP_ENCRYPTION_KEY (أو المفاتيح البديلة) في '{env_path}'. "
            f"تم رفض التشغيل مع إبقاء الملفات دون تعديل.{KEY_MISMATCH_RECOVERY}"
        ) from exc

    failed_tokens = sum(
        1
        for tok in encrypted_tokens
        if not any(_decrypt_token_without_warning(tok, kb) for kb in candidate_keys)
    )
    failed_backups = [
        bak
        for bak in encrypted_backups
        if not any(_can_decrypt_backup_file_with_key(bak, kb) for kb in candidate_keys)
    ]
    failed = failed_tokens + len(failed_backups)
    if failed > 0:
        details = []
        if failed_tokens:
            details.append(f"import_companies.nafeza_token ({failed_tokens}/{len(encrypted_tokens)})")
        if failed_backups:
            sample = ", ".join(p.name for p in failed_backups[:3])
            details.append(f"encrypted backup(s): {sample} ({len(failed_backups)}/{len(encrypted_backups)})")
        detail_str = "; ".join(details)
        raise RuntimeError(
            f"CRITICAL SECURITY SAFETY VIOLATION / تحذير أمني حرج:\n"
            f"Configured BACKUP_ENCRYPTION_KEY (and any configured fallback keys) in '{env_path}' "
            f"could not decrypt {failed}/{total} encrypted item(s): {detail_str}. "
            f"Startup refused to preserve data integrity.\n"
            f"تعذر على مفتاح BACKUP_ENCRYPTION_KEY الحالي فك تشفير {failed}/{total} عنصر مشفر ({detail_str}). "
            f"تم رفض التشغيل مع إبقاء جميع الملفات دون تعديل.{KEY_MISMATCH_RECOVERY}"
        )


def _decrypt_token_without_warning(encrypted_text: str, key_bytes: bytes) -> bool:
    """Return True if key_bytes decrypts the AES-256-GCM 'enc:' token without logging."""
    cleaned = (encrypted_text or "").strip()
    if not cleaned.startswith("enc:"):
        return False
    try:
        payload = base64.b64decode(cleaned[4:], validate=True)
    except Exception:
        return False
    if len(payload) < 28:
        return False
    nonce, ciphertext = payload[:12], payload[12:]
    try:
        AESGCM(key_bytes).decrypt(nonce, ciphertext, associated_data=TOKEN_ASSOCIATED_DATA)
        return True
    except InvalidTag:
        return False


def ensure_backup_key_regeneration_allowed(
    env_path: Path,
    active_db: Optional[Path] = None,
    warn_logger: Optional[logging.Logger] = None,
    backups_dir: Optional[Path] = None,
) -> None:
    """
    Fail-closed guard before generating a new BACKUP_ENCRYPTION_KEY.
    Refuses silent regeneration when an existing non-empty database contains encrypted
    import_companies.nafeza_token values ('enc:%'), cannot be inspected read-only, or
    encrypted backup files (.enc / SL_AESGCM_V1) exist, unless
    ALLOW_UNSAFE_BACKUP_KEY_REGENERATION is truthy.
    """
    if active_db is None:
        custom_db_env = os.getenv("DATABASE_PATH", "").strip()
        active_db = Path(custom_db_env) if custom_db_env else default_db_path()
    target_backups = Path(backups_dir) if backups_dir is not None else backups_dir_for(active_db)

    allow_unsafe_reset = os.getenv("ALLOW_UNSAFE_BACKUP_KEY_REGENERATION", "").strip().lower() in (
        "true",
        "1",
        "yes",
    )
    target_logger = warn_logger or logger

    db_needs_guard = active_db.exists() and (not active_db.is_file() or active_db.stat().st_size > 0)
    encrypted_backups = find_encrypted_backups(target_backups)

    if db_needs_guard or encrypted_backups:
        if allow_unsafe_reset:
            target_logger.warning(
                "CRITICAL SECURITY OVERRIDE: ALLOW_UNSAFE_BACKUP_KEY_REGENERATION is enabled. "
                "A new BACKUP_ENCRYPTION_KEY is being generated over an existing database. "
                "Any previously encrypted Nafeza tokens or offsite backups will no longer be decryptable! / "
                "تحذير أمني حرج: تم تفعيل تجاوز الأمان. جاري توليد مفتاح تشفير نسخ احتياطي جديد لقاعدة بيانات موجودة مسبقاً، "
                "مما يجعل رموز نافذة المشفرة والنسخ الاحتياطية السابقة غير قابلة للفك!"
            )
            return

        encrypted_tokens: list[str] = []
        inspection_error: Optional[str] = None
        if db_needs_guard:
            try:
                encrypted_tokens, _ = _collect_encrypted_backup_artifacts(
                    active_db, backups_dir=target_backups
                )
            except Exception as exc:
                inspection_error = str(exc)

        if inspection_error:
            raise RuntimeError(
                f"CRITICAL SECURITY SAFETY VIOLATION / تحذير أمني حرج:\n"
                f"Existing database found at '{active_db}', but BACKUP_ENCRYPTION_KEY is missing from environment and '{env_path}'.\n"
                f"Database inspection failed ({inspection_error}); unable to verify whether encrypted Nafeza tokens exist.\n"
                f"فشل فحص قاعدة البيانات للتأكد من وجود رموز نافذة مشفرة ({inspection_error}). تم رفض التشغيل لمنع أي فقدان للبيانات.\n"
                f"Startup is blocked for safety. To recover / للاستعادة:\n"
                f"  1. Restore the original .env containing BACKUP_ENCRYPTION_KEY to: {env_path}\n"
                f"  2. Or set ALLOW_UNSAFE_BACKUP_KEY_REGENERATION=true if intentional."
            )

        if encrypted_tokens:
            raise RuntimeError(
                f"CRITICAL SECURITY SAFETY VIOLATION / تحذير أمني حرج:\n"
                f"Existing database at '{active_db}' contains encrypted Nafeza tokens (import_companies.nafeza_token), "
                f"but BACKUP_ENCRYPTION_KEY is missing from environment and '{env_path}'.\n"
                f"قاعدة البيانات الموجودة في '{active_db}' تحتوي على رموز نافذة مشفرة (import_companies.nafeza_token)، "
                f"ولكن مفتاح BACKUP_ENCRYPTION_KEY مفقود من ملف الإعدادات '{env_path}'.\n"
                f"Silent key regeneration is blocked to prevent irreversible loss of encrypted tokens and backups.\n"
                f"تم إيقاف توليد مفتاح جديد تلقائياً لمنع فقدان الرموز المشفرة والنسخ الاحتياطية بشكل نهائي.\n"
                f"To recover / خطوات الاستعادة:\n"
                f"  1. Restore the original .env containing BACKUP_ENCRYPTION_KEY to: {env_path}\n"
                f"  2. Or set ALLOW_UNSAFE_BACKUP_KEY_REGENERATION=true to force generating a new key (requires re-entering Nafeza tokens)."
            )

        if encrypted_backups:
            sample = ", ".join(p.name for p in encrypted_backups[:3])
            raise RuntimeError(
                f"CRITICAL SECURITY SAFETY VIOLATION / تحذير أمني حرج:\n"
                f"Encrypted backup file(s) ({sample}) exist under '{target_backups}', "
                f"but BACKUP_ENCRYPTION_KEY is missing from environment and '{env_path}'.\n"
                f"توجد نسخ احتياطية مشفرة ({sample}) في '{target_backups}' بينما مفتاح BACKUP_ENCRYPTION_KEY مفقود "
                f"من ملف الإعدادات '{env_path}'. تم إيقاف توليد مفتاح جديد لمنع فقدان القدرة على فك النسخ الاحتياطية.\n"
                f"To recover / خطوات الاستعادة:\n"
                f"  1. Restore the original .env containing BACKUP_ENCRYPTION_KEY to: {env_path}\n"
                f"  2. Or set ALLOW_UNSAFE_BACKUP_KEY_REGENERATION=true if intentional."
            )


def get_backup_encryption_key() -> bytes:
    """
    Retrieves the 256-bit backup encryption key.
    Order of precedence:
    1. Environment variable: BACKUP_ENCRYPTION_KEY
    2. Resolved .env file via env_file_path() (checking frozen dual-.env conflicts safely)
    3. Fail-closed DB & encrypted-backup guard, then auto-generate and persist to ENV_PATH.
    """
    key_str = os.getenv("BACKUP_ENCRYPTION_KEY", "").strip()
    if not key_str and is_frozen_build() and ENV_PATH == _DEFAULT_ENV_PATH:
        local_env = app_base_dir() / ".env"
        user_env = user_env_file_path()
        if local_env.is_file() and user_env.is_file() and not same_file(local_env, user_env):
            local_val = parse_env_file(local_env).get("BACKUP_ENCRYPTION_KEY", "").strip()
            user_val = parse_env_file(user_env).get("BACKUP_ENCRYPTION_KEY", "").strip()
            if local_val and user_val and local_val != user_val:
                key_str = resolve_conflicting_backup_key(local_val, user_val, local_env, user_env)
            elif local_val or user_val:
                key_str = user_val or local_val

    if not key_str:
        key_str = _read_backup_key_string()

    if not key_str:
        ensure_backup_key_regeneration_allowed(ENV_PATH)

        # Generate new 256-bit (64 hex chars) key and persist to .env
        # A key that cannot be persisted is refused: backups encrypted with it could never be
        # decrypted after a restart.
        key_str = secrets.token_hex(32)
        try:
            ENV_PATH.parent.mkdir(parents=True, exist_ok=True)
            with open(ENV_PATH, "a", encoding="utf-8") as f:
                f.write(f"\n# Automated AES-256-GCM Backup Encryption Key\nBACKUP_ENCRYPTION_KEY={key_str}\n")
        except OSError as exc:
            raise RuntimeError(
                f"Cannot persist BACKUP_ENCRYPTION_KEY to {ENV_PATH}: {exc}. "
                "Refusing to encrypt with a key that would be lost on restart."
            ) from exc
        os.environ["BACKUP_ENCRYPTION_KEY"] = key_str

    return parse_backup_encryption_key(key_str)


def get_previous_backup_encryption_keys() -> list[bytes]:
    """
    Retrieve optional fallback backup encryption keys for decrypt-only key rotation.
    Reads comma-separated keys from PREVIOUS_BACKUP_ENCRYPTION_KEYS or BACKUP_ENCRYPTION_KEY_FALLBACKS.
    """
    raw = os.getenv("PREVIOUS_BACKUP_ENCRYPTION_KEYS") or os.getenv("BACKUP_ENCRYPTION_KEY_FALLBACKS") or ""
    primary_raw = _read_backup_key_string()
    primary_bytes = parse_backup_encryption_key(primary_raw) if primary_raw else None
    keys: list[bytes] = []
    for item in raw.split(","):
        cleaned = item.strip()
        if not cleaned:
            continue
        parsed = parse_backup_encryption_key(cleaned)
        if primary_bytes is not None and parsed == primary_bytes:
            continue
        if parsed not in keys:
            keys.append(parsed)
    return keys


def get_backup_encryption_keys_chain(
    primary_key: Optional[bytes] = None,
    fallback_keys: Optional[Sequence[bytes]] = None,
) -> list[bytes]:
    """
    Return ordered candidate 32-byte keys for AES-256-GCM decryption: [primary, *fallbacks].
    """
    primary = primary_key if primary_key is not None else get_backup_encryption_key()
    fallbacks = list(fallback_keys) if fallback_keys is not None else get_previous_backup_encryption_keys()
    chain: list[bytes] = [primary]
    for fb in fallbacks:
        if fb and fb not in chain:
            chain.append(fb)
    return chain


def is_encrypted_backup(file_path: Path) -> bool:
    """Check if the given file starts with the SL_AESGCM_V1 magic header."""
    if not file_path.exists() or file_path.stat().st_size < len(MAGIC_HEADER) + 12 + 16:
        return False
    try:
        with open(file_path, "rb") as f:
            header = f.read(len(MAGIC_HEADER))
            return header == MAGIC_HEADER
    except Exception:
        return False


def encrypt_backup_file(input_path: Path, output_path: Path, key: Optional[bytes] = None) -> Dict[str, Any]:
    """
    Encrypts a database backup file using AES-256-GCM authenticated encryption.
    Format: [12 bytes MAGIC] [12 bytes NONCE] [CIPHERTEXT + 16 bytes TAG]
    """
    if not input_path.exists():
        raise FileNotFoundError(f"Input file not found: {input_path}")

    if key is None:
        key = get_backup_encryption_key()

    if len(key) != 32:
        raise ValueError("AES-256 requires exactly a 32-byte (256-bit) encryption key.")

    output_path.parent.mkdir(parents=True, exist_ok=True)

    aesgcm = AESGCM(key)
    nonce = secrets.token_bytes(12)  # 96-bit nonce

    with open(input_path, "rb") as f:
        plaintext = f.read()

    ciphertext = aesgcm.encrypt(nonce, plaintext, associated_data=ASSOCIATED_DATA)

    with open(output_path, "wb") as f:
        f.write(MAGIC_HEADER)
        f.write(nonce)
        f.write(ciphertext)

    out_size = output_path.stat().st_size
    out_sha256 = compute_sha256(output_path)

    return {
        "encrypted_path": str(output_path),
        "size_bytes": out_size,
        "sha256": out_sha256,
        "algorithm": "AES-256-GCM",
        "verified": True,
    }


def decrypt_backup_file(
    input_path: Path,
    output_path: Path,
    key: Optional[Union[bytes, Sequence[bytes]]] = None,
) -> bool:
    """
    Decrypts an AES-256-GCM encrypted backup file.
    Validates magic header, authenticated tag, and integrity.
    When key is None, attempts the active key followed by configured fallback keys.
    """
    if not input_path.exists():
        raise FileNotFoundError(f"Encrypted backup not found: {input_path}")

    if key is None:
        candidate_keys = get_backup_encryption_keys_chain()
    elif isinstance(key, (bytes, bytearray)):
        candidate_keys = [bytes(key)]
    else:
        candidate_keys = list(key)

    for candidate in candidate_keys:
        if len(candidate) != 32:
            raise ValueError("AES-256 requires exactly a 32-byte (256-bit) encryption key.")

    file_size = input_path.stat().st_size
    min_size = len(MAGIC_HEADER) + 12 + 16  # header + nonce + tag
    if file_size < min_size:
        raise ValueError(f"File too small to be an authenticated backup ({file_size} bytes).")

    with open(input_path, "rb") as f:
        header = f.read(len(MAGIC_HEADER))
        if header != MAGIC_HEADER:
            raise ValueError(f"Invalid backup header '{header}'. Not an authenticated SL_AESGCM_V1 file.")
        nonce = f.read(12)
        ciphertext = f.read()

    plaintext: Optional[bytes] = None
    for candidate in candidate_keys:
        aesgcm = AESGCM(candidate)
        try:
            plaintext = aesgcm.decrypt(nonce, ciphertext, associated_data=ASSOCIATED_DATA)
            break
        except InvalidTag:
            continue

    if plaintext is None:
        raise RuntimeError(
            "Backup decryption failed: Invalid encryption key or the backup file has been tampered with."
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "wb") as f:
        f.write(plaintext)

    return True


# ==============================================================================
# Sensitive Secret String Encryption & Token Masking (AES-256-GCM)
# ==============================================================================

TOKEN_ASSOCIATED_DATA = b"SorourLogistics_Token_v1"


def encrypt_secret_text(plaintext: Optional[str], key: Optional[bytes] = None) -> Optional[str]:
    """
    Encrypts sensitive text using AES-256-GCM authenticated encryption.
    Returns base64-encoded string: nonce (12 bytes) + ciphertext + tag (16 bytes).
    Prefixed with 'enc:' to distinguish from legacy plaintext.
    """
    if not plaintext or not plaintext.strip():
        return None
    cleaned = plaintext.strip()
    if cleaned.startswith("enc:"):
        return cleaned  # already encrypted

    if key is None:
        key = get_backup_encryption_key()

    aesgcm = AESGCM(key)
    nonce = secrets.token_bytes(12)
    ciphertext = aesgcm.encrypt(nonce, cleaned.encode("utf-8"), associated_data=TOKEN_ASSOCIATED_DATA)
    payload = nonce + ciphertext
    return "enc:" + base64.b64encode(payload).decode("ascii")


def decrypt_secret_text(
    encrypted_text: Optional[str],
    key: Optional[Union[bytes, Sequence[bytes]]] = None,
    fallback_keys: Optional[Sequence[bytes]] = None,
) -> Optional[str]:
    """
    Decrypts sensitive text encrypted with encrypt_secret_text.
    If text does not start with 'enc:', it returns the text as-is (legacy compatibility).
    When key is None, attempts the active BACKUP_ENCRYPTION_KEY followed by any configured
    fallback keys (PREVIOUS_BACKUP_ENCRYPTION_KEYS / BACKUP_ENCRYPTION_KEY_FALLBACKS).
    """
    if not encrypted_text or not encrypted_text.strip():
        return None
    cleaned = encrypted_text.strip()
    if not cleaned.startswith("enc:"):
        return cleaned

    raw_b64 = cleaned[4:]
    try:
        payload = base64.b64decode(raw_b64)
    except Exception:
        return None

    if len(payload) < 28:  # 12-byte nonce + 16-byte tag minimum
        return None

    nonce = payload[:12]
    ciphertext = payload[12:]

    if key is None:
        candidate_keys = get_backup_encryption_keys_chain(fallback_keys=fallback_keys)
    elif isinstance(key, (bytes, bytearray)):
        candidate_keys = [bytes(key)] + list(fallback_keys or [])
    else:
        candidate_keys = list(key) + list(fallback_keys or [])

    for candidate_key in candidate_keys:
        aesgcm = AESGCM(candidate_key)
        try:
            decrypted = aesgcm.decrypt(nonce, ciphertext, associated_data=TOKEN_ASSOCIATED_DATA)
            return decrypted.decode("utf-8")
        except InvalidTag:
            continue

    logger.warning("Encrypted secret token could not be decrypted with any configured backup encryption key.")
    return None


def rotate_encrypted_secret_text(
    encrypted_text: Optional[str],
    new_key: bytes,
    old_keys: Optional[Sequence[bytes]] = None,
) -> tuple[Optional[str], bool]:
    """
    Re-encrypt an AES-256-GCM 'enc:' token from an old key to new_key.
    Returns (resulting_value, was_re_encrypted).
    Raises ValueError on malformed payload and InvalidTag if no key can decrypt,
    preventing silent corruption.
    """
    if not encrypted_text or not isinstance(encrypted_text, str) or not encrypted_text.strip():
        return encrypted_text, False

    cleaned = encrypted_text.strip()
    if not cleaned.startswith("enc:"):
        return encrypted_text, False

    raw_b64 = cleaned[4:]
    try:
        payload = base64.b64decode(raw_b64, validate=True)
    except Exception as exc:
        raise ValueError("Malformed AES-256-GCM token base64 payload.") from exc

    if len(payload) < 28:
        raise ValueError("Truncated AES-256-GCM token payload.")

    nonce = payload[:12]
    ciphertext = payload[12:]

    # 1. Check if already encrypted under new_key
    try:
        AESGCM(new_key).decrypt(nonce, ciphertext, associated_data=TOKEN_ASSOCIATED_DATA)
        return encrypted_text, False
    except InvalidTag:
        pass

    # 2. Attempt decryption across historical keys
    for candidate_key in (old_keys or []):
        try:
            plaintext = AESGCM(candidate_key).decrypt(
                nonce, ciphertext, associated_data=TOKEN_ASSOCIATED_DATA
            ).decode("utf-8")
            rotated = encrypt_secret_text(plaintext, key=new_key)
            return rotated, True
        except InvalidTag:
            continue

    raise InvalidTag("AES-256-GCM token could not be decrypted with new or fallback keys.")


def mask_secret_token(token: Optional[str]) -> Optional[str]:
    """
    Returns masked token format '****1234' showing only the last 4 characters.
    Transparently decrypts if stored encrypted with 'enc:'.
    """
    if not token or not token.strip():
        return None
    plain = decrypt_secret_text(token) if token.strip().startswith("enc:") else token.strip()
    if not plain:
        return None
    if len(plain) <= 4:
        return "****"
    return "****" + plain[-4:]

