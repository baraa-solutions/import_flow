"""
ImportFlow ERP — Central Configuration & Settings
Loads environment variables from .env if present.

The .env file lives in ``utils.db_safety.app_base_dir()``: next to backend.exe in the frozen
build (never the PyInstaller temp dir), the repo root otherwise. Secrets generated here are
appended to that file once, so they survive restarts.
"""
import logging
import os
import secrets
from pathlib import Path
from typing import Optional

from dotenv import dotenv_values, load_dotenv

from utils.db_safety import (
    app_base_dir,
    default_db_path,
    env_file_path,
    is_frozen_build,
    user_config_dir,
    user_env_file_path,
)

_logger = logging.getLogger("settings")

ENV_PATH = env_file_path()
USER_ENV_PATH = user_env_file_path()
LOCAL_ENV_PATH = app_base_dir() / ".env"

# True only inside the PyInstaller executable. Deliberately not overridable by env (R7).
IS_PRODUCTION_BUILD: bool = is_frozen_build()


def env_file_defines(env_path: Path, key: str) -> bool:
    """True when .env has a ``KEY=`` line (False when the file is missing or unreadable)."""
    if not env_path.exists():
        return False
    try:
        with open(env_path, "r", encoding="utf-8") as fh:
            return any(line.strip().startswith(f"{key}=") for line in fh)
    except OSError:
        return False


def _append_env_lines(env_path: Path, lines: dict) -> bool:
    """Append KEY=value lines to .env. Returns False (and logs loudly) when the file is not writable."""
    try:
        env_path.parent.mkdir(parents=True, exist_ok=True)
        with open(env_path, "a", encoding="utf-8") as fh:
            fh.write("\n" + "".join(f"{k}={v}\n" for k, v in lines.items()))
        return True
    except OSError as exc:
        _logger.error(
            "Could not persist %s to %s (%s); the value is valid for this process only.",
            ", ".join(lines), env_path, exc,
        )
        return False


def load_or_create_secret_key(env_path: Path) -> str:
    """Return SECRET_KEY from the environment/.env, generating and persisting one on first run."""
    secret = os.getenv("SECRET_KEY", "")
    if secret and len(secret) >= 32:
        return secret

    # Fail-closed guard: if an active database already exists with encrypted credentials,
    # NEVER silently regenerate SECRET_KEY!
    # Silent regeneration renders all previously encrypted database fields (SMTP passwords) permanently undecryptable.
    custom_db_env = os.getenv("DATABASE_PATH", "").strip()
    active_db = Path(custom_db_env) if custom_db_env else default_db_path()
    allow_unsafe_reset = os.getenv("ALLOW_UNSAFE_SECRET_KEY_REGENERATION", "").lower() in ("true", "1", "yes")
    if active_db.exists() and active_db.stat().st_size > 0:
        if allow_unsafe_reset:
            import logging
            logging.getLogger("settings").warning(
                "CRITICAL SECURITY OVERRIDE: ALLOW_UNSAFE_SECRET_KEY_REGENERATION is enabled. "
                "A new SECRET_KEY is being generated over an existing database. "
                "Any previously encrypted data in the database will no longer be decryptable! / "
                "تحذير أمني حرج: تم تفعيل تجاوز الأمان. جاري توليد مفتاح تشفير جديد لقاعدة بيانات موجودة مسبقاً، "
                "مما يجعل أي بيانات مشفرة سابقة غير قابلة للفك!"
            )
        else:
            has_encrypted_data = False
            detected_targets = []
            inspection_error = None
            conn = None
            try:
                import sqlite3
                conn = sqlite3.connect(active_db.resolve().as_uri() + "?mode=ro", uri=True)
                cursor = conn.cursor()
                # Check tables/columns encrypted with the SECRET_KEY-derived mechanism:
                # Model: modules.smart_email_listener.model.EmailSettings (table: email_settings, column: password)
                targets = [("email_settings", "password")]
                for table_name, column_name in targets:
                    cursor.execute("SELECT count(*) FROM sqlite_master WHERE type='table' AND name=?", (table_name,))
                    if cursor.fetchone()[0] > 0:
                        # Encrypted passwords start with 'enc:' (Fernet prefixed) or 'gAAAAA' (legacy raw Fernet token)
                        cursor.execute(
                            f"SELECT count(*) FROM {table_name} "
                            f"WHERE {column_name} LIKE 'enc:%' OR {column_name} LIKE 'gAAAAA%'"
                        )
                        if cursor.fetchone()[0] > 0:
                            has_encrypted_data = True
                            detected_targets.append(f"{table_name}.{column_name}")
            except Exception as exc:
                inspection_error = str(exc)
            finally:
                if conn is not None:
                    try:
                        conn.close()
                    except Exception:
                        pass

            if inspection_error:
                raise RuntimeError(
                    f"CRITICAL SECURITY SAFETY VIOLATION / تحذير أمني حرج:\n"
                    f"Existing database found at '{active_db}', but SECRET_KEY is missing from environment and '{env_path}'.\n"
                    f"Database inspection failed ({inspection_error}); unable to verify whether encrypted credentials exist.\n"
                    f"فشل فحص قاعدة البيانات للتأكد من وجود بيانات اعتماد مشفرة ({inspection_error}). تم رفض التشغيل لمنع أي فقدان للبيانات.\n"
                    f"Startup is blocked for safety. To recover / للاستعادة:\n"
                    f"  1. Restore the original .env containing SECRET_KEY to: {env_path}\n"
                    f"  2. Or set ALLOW_UNSAFE_SECRET_KEY_REGENERATION=true if intentional."
                )

            if has_encrypted_data:
                targets_str = ", ".join(detected_targets)
                raise RuntimeError(
                    f"CRITICAL SECURITY SAFETY VIOLATION / تحذير أمني حرج:\n"
                    f"Existing database at '{active_db}' contains encrypted credentials ({targets_str}), "
                    f"but SECRET_KEY is missing from environment and '{env_path}'.\n"
                    f"قاعدة البيانات الموجودة في '{active_db}' تحتوي على بيانات اعتماد مشفرة ({targets_str})، "
                    f"ولكن مفتاح SECRET_KEY مفقود من ملف الإعدادات '{env_path}'.\n"
                    f"Silent key regeneration is blocked to prevent irreversible loss of encrypted credentials.\n"
                    f"تم إيقاف توليد مفتاح جديد تلقائياً لمنع فقدان بيانات الاعتماد المشفرة بشكل نهائي.\n"
                    f"To recover / خطوات الاستعادة:\n"
                    f"  1. Restore the original .env containing SECRET_KEY to: {env_path}\n"
                    f"  2. Or set ALLOW_UNSAFE_SECRET_KEY_REGENERATION=true to force generating a new key (requires re-entering mailbox passwords)."
                )

    secret = secrets.token_hex(32)
    new_lines = {"SECRET_KEY": secret}
    if not env_file_defines(env_path, "ALLOW_DEV_AUTH_BYPASS"):
        new_lines["ALLOW_DEV_AUTH_BYPASS"] = "false"
    _append_env_lines(env_path, new_lines)
    os.environ["SECRET_KEY"] = secret
    return secret


def load_or_create_backup_encryption_key(env_path: Path) -> str:
    """Return BACKUP_ENCRYPTION_KEY from env/.env, enforcing the fail-closed DB guard before generation."""
    from utils.crypto_utils import _read_backup_key_string, ensure_backup_key_regeneration_allowed

    key_str = _read_backup_key_string(env_path)
    if key_str:
        return key_str

    custom_db_env = os.getenv("DATABASE_PATH", "").strip()
    active_db = Path(custom_db_env) if custom_db_env else default_db_path()
    ensure_backup_key_regeneration_allowed(env_path, active_db=active_db, warn_logger=_logger)

    key_str = secrets.token_hex(32)
    _append_env_lines(env_path, {"BACKUP_ENCRYPTION_KEY": key_str})
    os.environ["BACKUP_ENCRYPTION_KEY"] = key_str
    return key_str


# Known first-login password of the admin seeded on an empty users table (CTO decision 2026-09-29).
# The seeded account has must_change_password=True, so it cannot use anything but the auth/me routes
# until the password is changed. Never written to .env.
DEFAULT_ADMIN_PASSWORD = (os.getenv("ADMIN_INITIAL_PASSWORD") or __import__("secrets").token_urlsafe(32))


def resolve_admin_initial_password(is_production_build: bool) -> str:
    """Password used to seed the first admin on an empty users table.

    Production build: always DEFAULT_ADMIN_PASSWORD. An old 2.1.x install left a random
    ADMIN_INITIAL_PASSWORD in its .env; a fresh DB next to it must still start with the documented default.
    Development: ADMIN_INITIAL_PASSWORD from env/.env when set, DEFAULT_ADMIN_PASSWORD otherwise."""
    if is_production_build:
        return DEFAULT_ADMIN_PASSWORD
    return os.getenv("ADMIN_INITIAL_PASSWORD", "") or DEFAULT_ADMIN_PASSWORD


def env_admin_initial_password(env_path: Path) -> Optional[str]:
    """The plaintext ADMIN_INITIAL_PASSWORD an old 2.1.x install wrote to .env.

    Used only by the leftover-line cleanup, which must compare against this value (not the seed default):
    an admin still using that generated password must keep the line, it is the only place it is written.
    Reads the .env file itself, falling back to the process environment ("" when neither has it).
    None when the .env line exists but cannot be read: callers then keep the line (fail closed)."""
    if env_file_defines(env_path, "ADMIN_INITIAL_PASSWORD"):
        try:
            value = dotenv_values(env_path).get("ADMIN_INITIAL_PASSWORD")
        except (OSError, UnicodeDecodeError) as exc:
            _logger.error("Could not read ADMIN_INITIAL_PASSWORD from %s: %s", env_path, exc)
            return None
        if value is not None:
            return value
    return os.getenv("ADMIN_INITIAL_PASSWORD", "")


def remove_env_key(env_path: Path, key: str) -> bool:
    """Remove every ``KEY=`` line from .env, keeping all other lines. Returns True if a line was removed."""
    if not env_file_defines(env_path, key):
        return False
    try:
        with open(env_path, "r", encoding="utf-8") as fh:
            lines = fh.readlines()
        kept = [line for line in lines if not line.strip().startswith(f"{key}=")]
        tmp_path = env_path.with_name(env_path.name + ".tmp")
        with open(tmp_path, "w", encoding="utf-8") as fh:
            fh.writelines(kept)
        tmp_path.replace(env_path)
        return True
    except OSError as exc:
        _logger.error("Could not remove %s from %s: %s", key, env_path, exc)
        return False


def resolve_dev_auth_bypass(is_production_build: bool) -> bool:
    """ALLOW_DEV_AUTH_BYPASS from env/.env, but never in the production build (the laptop's .env is
    user-writable, so a stray ALLOW_DEV_AUTH_BYPASS=true there must not disable authentication)."""
    requested = os.getenv("ALLOW_DEV_AUTH_BYPASS", "false").lower() in ("true", "1")
    if requested and is_production_build:
        _logger.critical(
            "ALLOW_DEV_AUTH_BYPASS is set in the production build and has been IGNORED: "
            "authentication stays enforced. Remove it from %s.", ENV_PATH,
        )
        return False
    return requested


# Load .env configuration: local file first, then user config (%APPDATA%) if present.
if LOCAL_ENV_PATH.exists():
    load_dotenv(LOCAL_ENV_PATH)
if USER_ENV_PATH.exists() and USER_ENV_PATH != LOCAL_ENV_PATH:
    load_dotenv(USER_ENV_PATH, override=True)

SECRET_KEY: str = load_or_create_secret_key(ENV_PATH)
BACKUP_ENCRYPTION_KEY: str = load_or_create_backup_encryption_key(ENV_PATH)

# SECURITY: Strictly False in production to enforce JWT Bearer tokens on all endpoints.
# Forced False in the frozen build whatever .env says.
ALLOW_DEV_AUTH_BYPASS = resolve_dev_auth_bypass(IS_PRODUCTION_BUILD)
DEBUG = os.getenv("DEBUG", "false").lower() in ("true", "1")
# Swagger UI / ReDoc / openapi.json are disabled unless explicitly enabled (they expose the route map).
ENABLE_API_DOCS = os.getenv("ENABLE_API_DOCS", "false").lower() in ("true", "1")
DATABASE_PATH = os.getenv("DATABASE_PATH", str(default_db_path()))

# Startup Schema Drift Verification (defaults to True in dev, False in frozen production build)
ENABLE_STARTUP_DRIFT_CHECK: bool = os.getenv(
    "ENABLE_STARTUP_DRIFT_CHECK", str(not IS_PRODUCTION_BUILD)
).lower() in ("true", "1")

ADMIN_INITIAL_PASSWORD = resolve_admin_initial_password(IS_PRODUCTION_BUILD)

def resolve_jwt_access_token_expire_seconds() -> int:
    """Resolve and validate JWT_ACCESS_TOKEN_EXPIRE_SECONDS within [900, 5400] seconds (R-01)."""
    raw = os.getenv("JWT_ACCESS_TOKEN_EXPIRE_SECONDS", "5400").strip()
    try:
        ttl = int(raw)
    except ValueError as exc:
        raise ValueError(
            f"Invalid JWT_ACCESS_TOKEN_EXPIRE_SECONDS={raw!r}: must be an integer within [900, 5400] seconds (R-01)."
        ) from exc
    if not (900 <= ttl <= 5400):
        raise ValueError(
            f"Invalid JWT_ACCESS_TOKEN_EXPIRE_SECONDS={ttl}: must be within [900, 5400] seconds (R-01)."
        )
    return ttl


# Authentication & Session Lifetime (R-01 & R-02: 90-min access token, 14-day refresh token, 10s reuse grace)
JWT_ACCESS_TOKEN_EXPIRE_SECONDS: int = resolve_jwt_access_token_expire_seconds()
JWT_REFRESH_TOKEN_EXPIRE_SECONDS = int(os.getenv("JWT_REFRESH_TOKEN_EXPIRE_SECONDS", str(86400 * 14)))
REFRESH_REUSE_GRACE_SECONDS = int(os.getenv("REFRESH_REUSE_GRACE_SECONDS", "10"))

# Trusted reverse proxy IPs (for X-Forwarded-For evaluation in login limiter)
raw_trusted = os.getenv("TRUSTED_PROXY_IPS", "")
TRUSTED_PROXY_IPS: list[str] = [ip.strip() for ip in raw_trusted.split(",") if ip.strip()]

# Registration Expiry & Compliance Grace Windows (days)
EXPIRY_WARNING_DAYS: int = int(os.getenv("EXPIRY_WARNING_DAYS", "30"))
DECREE43_GRACE_DAYS: int = int(os.getenv("DECREE43_GRACE_DAYS", "30"))

def _resolve_positive_int_env(name: str, default: int, minimum: int, maximum: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        _logger.warning("Invalid %s=%r; falling back to %d.", name, raw, default)
        return default
    if not (minimum <= value <= maximum):
        _logger.warning("%s=%d outside [%d, %d]; falling back to %d.", name, value, minimum, maximum, default)
        return default
    return value


# AI Assistant (Gemini) — server-side only. The API key is read from the environment and never sent to clients.
GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "").strip()
AI_ASSISTANT_MODEL: str = os.getenv("AI_ASSISTANT_MODEL", "gemini-flash-latest").strip() or "gemini-flash-latest"
AI_ASSISTANT_TIMEOUT_SECONDS: int = _resolve_positive_int_env("AI_ASSISTANT_TIMEOUT_SECONDS", 45, 5, 180)
AI_ASSISTANT_RATE_LIMIT_MAX_REQUESTS: int = _resolve_positive_int_env("AI_ASSISTANT_RATE_LIMIT_MAX_REQUESTS", 20, 1, 1000)
AI_ASSISTANT_RATE_LIMIT_WINDOW_SECONDS: int = _resolve_positive_int_env("AI_ASSISTANT_RATE_LIMIT_WINDOW_SECONDS", 60, 5, 3600)

# 3-day (72h) background ETA tracking scheduler (disabled automatically during pytest runs)
ENABLE_ETA_SCHEDULER: bool = os.getenv("ENABLE_ETA_SCHEDULER", "true").lower() in ("true", "1", "yes")

