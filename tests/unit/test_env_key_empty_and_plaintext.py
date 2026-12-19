"""
Contract tests documenting that empty, whitespace, NULL, or legacy plaintext values
in email_settings.password and import_companies.nafeza_token are NOT treated as key
mismatch and do NOT block startup, while legacy raw Fernet ('gAAAAA...') IS checked.

All tests run on isolated synthetic temp files under tmp_path; never touch live DBs/keys.
"""
import base64
import hashlib
import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest
from cryptography.fernet import Fernet

import settings
import utils.crypto_utils as crypto_utils

REPO_ROOT = Path(__file__).resolve().parents[2]


def _sha256(path: Path) -> bytes:
    return hashlib.sha256(path.read_bytes()).digest()


def _raw_fernet(secret: str, plaintext: str) -> str:
    key_32 = hashlib.sha256(secret.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(key_32)).encrypt(plaintext.encode("utf-8")).decode("utf-8")


def _setup_frozen_single_env(tmp_path: Path, env_text: str):
    app_dir = tmp_path / "app"
    meipass = tmp_path / "_MEI_PLAIN"
    appdata = tmp_path / "appdata"
    user_dir = appdata / "SorourLogistics"
    app_dir.mkdir(parents=True, exist_ok=True)
    meipass.mkdir(parents=True, exist_ok=True)
    user_dir.mkdir(parents=True, exist_ok=True)
    env_file = user_dir / ".env"
    env_file.write_bytes(env_text.encode("utf-8"))
    return app_dir, meipass, appdata, env_file


def _run_frozen_startup(app_dir: Path, meipass: Path, appdata: Path) -> subprocess.CompletedProcess:
    env = {
        k: v
        for k, v in os.environ.items()
        if k not in (
            "SECRET_KEY",
            "BACKUP_ENCRYPTION_KEY",
            "PREVIOUS_SECRET_KEYS",
            "SECRET_KEY_FALLBACKS",
            "PREVIOUS_BACKUP_ENCRYPTION_KEYS",
            "BACKUP_ENCRYPTION_KEY_FALLBACKS",
            "ALLOW_UNSAFE_SECRET_KEY_REGENERATION",
            "ALLOW_UNSAFE_BACKUP_KEY_REGENERATION",
            "DATABASE_PATH",
            "DATABASE_URL",
        )
    }
    env["APPDATA"] = str(appdata)
    env["LOCALAPPDATA"] = str(appdata)
    env["USERPROFILE"] = str(appdata)
    env["HOME"] = str(appdata)
    code = (
        "import sys\n"
        "sys.frozen = True\n"
        f"sys.executable = {str(app_dir / 'backend.exe')!r}\n"
        f"sys._MEIPASS = {str(meipass)!r}\n"
        "import settings\n"
        "print('STARTUP_OK')\n"
    )
    return subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )


@pytest.mark.parametrize("password_val", [None, "", "   ", "legacy-plaintext-password"])
def test_empty_or_plaintext_email_password_does_not_block_startup(tmp_path, password_val):
    sk, bk = "1" * 64, "2" * 64
    app_dir, meipass, appdata, env_file = _setup_frozen_single_env(
        tmp_path,
        f"SECRET_KEY={sk}\nBACKUP_ENCRYPTION_KEY={bk}\n",
    )
    db_path = app_dir / "sorour_logistics.db"
    with closing(sqlite3.connect(db_path)) as conn, conn:
        conn.execute("CREATE TABLE email_settings (settings_id INTEGER PRIMARY KEY, password TEXT)")
        conn.execute("INSERT INTO email_settings VALUES (1, ?)", (password_val,))

    env_hash = _sha256(env_file)
    db_hash = _sha256(db_path)

    # Direct helper check
    settings.verify_secret_key_compatibility(sk, env_file, active_db=db_path, fallback_keys=[])
    # Frozen startup check
    proc = _run_frozen_startup(app_dir, meipass, appdata)
    assert proc.returncode == 0, proc.stderr
    assert "STARTUP_OK" in proc.stdout
    assert _sha256(env_file) == env_hash
    assert _sha256(db_path) == db_hash


@pytest.mark.parametrize("token_val", [None, "", "   ", "legacy-plaintext-nafeza-token"])
def test_empty_or_plaintext_nafeza_token_does_not_block_startup(tmp_path, token_val):
    sk, bk = "3" * 64, "4" * 64
    app_dir, meipass, appdata, env_file = _setup_frozen_single_env(
        tmp_path,
        f"SECRET_KEY={sk}\nBACKUP_ENCRYPTION_KEY={bk}\n",
    )
    db_path = app_dir / "sorour_logistics.db"
    with closing(sqlite3.connect(db_path)) as conn, conn:
        conn.execute("CREATE TABLE import_companies (company_id INTEGER PRIMARY KEY, nafeza_token TEXT)")
        conn.execute("INSERT INTO import_companies VALUES (1, ?)", (token_val,))

    env_hash = _sha256(env_file)
    db_hash = _sha256(db_path)

    # Direct helper check
    crypto_utils.verify_backup_key_compatibility(bk, env_file, active_db=db_path, fallback_keys=[])
    # Frozen startup check
    proc = _run_frozen_startup(app_dir, meipass, appdata)
    assert proc.returncode == 0, proc.stderr
    assert "STARTUP_OK" in proc.stdout
    assert _sha256(env_file) == env_hash
    assert _sha256(db_path) == db_hash


def test_mixed_empty_plaintext_rows_in_both_tables_allow_startup(tmp_path):
    sk, bk = "5" * 64, "6" * 64
    app_dir, meipass, appdata, env_file = _setup_frozen_single_env(
        tmp_path,
        f"SECRET_KEY={sk}\nBACKUP_ENCRYPTION_KEY={bk}\n",
    )
    db_path = app_dir / "sorour_logistics.db"
    with closing(sqlite3.connect(db_path)) as conn, conn:
        conn.execute("CREATE TABLE email_settings (settings_id INTEGER PRIMARY KEY, password TEXT)")
        conn.executemany(
            "INSERT INTO email_settings VALUES (?, ?)",
            [(1, None), (2, ""), (3, "   "), (4, "legacy-smtp-pw")],
        )
        conn.execute("CREATE TABLE import_companies (company_id INTEGER PRIMARY KEY, nafeza_token TEXT)")
        conn.executemany(
            "INSERT INTO import_companies VALUES (?, ?)",
            [(1, None), (2, ""), (3, "   "), (4, "legacy-token-plain")],
        )

    proc = _run_frozen_startup(app_dir, meipass, appdata)
    assert proc.returncode == 0, proc.stderr
    assert "STARTUP_OK" in proc.stdout
    assert env_file.read_text(encoding="utf-8") == f"SECRET_KEY={sk}\nBACKUP_ENCRYPTION_KEY={bk}\n"


def test_legacy_raw_fernet_email_password_is_verified_as_encrypted(tmp_path):
    old_sk, new_sk = "7" * 64, "8" * 64
    db_path = tmp_path / "legacy_fernet.db"
    env_file = tmp_path / ".env"
    env_file.write_text("", encoding="utf-8")

    raw_token = _raw_fernet(old_sk, "legacy-raw-fernet-pw")
    assert raw_token.startswith("gAAAAA")

    with closing(sqlite3.connect(db_path)) as conn, conn:
        conn.execute("CREATE TABLE email_settings (settings_id INTEGER PRIMARY KEY, password TEXT)")
        conn.execute("INSERT INTO email_settings VALUES (1, ?)", (raw_token,))

    # Matching key succeeds
    settings.verify_secret_key_compatibility(old_sk, env_file, active_db=db_path, fallback_keys=[])
    # Mismatched key refuses
    with pytest.raises(RuntimeError, match="email_settings.password"):
        settings.verify_secret_key_compatibility(new_sk, env_file, active_db=db_path, fallback_keys=[])
