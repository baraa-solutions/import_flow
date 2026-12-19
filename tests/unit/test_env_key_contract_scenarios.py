"""
Explicitly named contract tests covering all env-key safety scenarios:
- Split data between two keys is refused (dual-.env and single-.env).
- Missing key with encrypted backups / encrypted credentials never generates a replacement.
- Two differing keys without decisive evidence are refused.
- Valid old key is preserved intact (dual-.env selection and single-.env rotation fallback).
- Identical keys in both .env files pass untouched.
- No key or file is ever deleted, overwritten, or replaced in any scenario.

All tests run on isolated synthetic temp files under tmp_path; never touch live DBs/keys.
"""
import base64
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest
from cryptography.fernet import Fernet

import utils.crypto_utils as crypto_utils

REPO_ROOT = Path(__file__).resolve().parents[2]


def _sha256(path: Path) -> bytes:
    return hashlib.sha256(path.read_bytes()).digest()


def _fernet_enc(secret: str, plaintext: str) -> str:
    key_32 = hashlib.sha256(secret.encode("utf-8")).digest()
    token = Fernet(base64.urlsafe_b64encode(key_32)).encrypt(plaintext.encode("utf-8")).decode("utf-8")
    return f"enc:{token}"


def _setup_layout(tmp_path: Path, local_env_text: str | None, user_env_text: str | None):
    app_dir = tmp_path / "app"
    meipass = tmp_path / "_MEI_CONTRACT"
    appdata = tmp_path / "appdata"
    user_dir = appdata / "SorourLogistics"
    app_dir.mkdir(parents=True, exist_ok=True)
    meipass.mkdir(parents=True, exist_ok=True)
    user_dir.mkdir(parents=True, exist_ok=True)
    local_env = app_dir / ".env"
    user_env = user_dir / ".env"
    if local_env_text is not None:
        local_env.write_bytes(local_env_text.encode("utf-8"))
    if user_env_text is not None:
        user_env.write_bytes(user_env_text.encode("utf-8"))
    return app_dir, meipass, appdata, local_env, user_env


def _run_frozen(app_dir: Path, meipass: Path, appdata: Path, body: str) -> subprocess.CompletedProcess:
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
        "import json, sys\n"
        "sys.frozen = True\n"
        f"sys.executable = {str(app_dir / 'backend.exe')!r}\n"
        f"sys._MEIPASS = {str(meipass)!r}\n"
        + body
    )
    return subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )


SETTINGS_PRINT = (
    "import settings\n"
    "print(json.dumps({'secret': settings.SECRET_KEY, 'backup': settings.BACKUP_ENCRYPTION_KEY, 'env': str(settings.ENV_PATH)}))\n"
)


@pytest.mark.parametrize("key_name", ["SECRET_KEY", "BACKUP_ENCRYPTION_KEY"])
def test_split_data_between_two_keys_dual_env_refused_without_modifying_files(tmp_path, key_name):
    k1, k2, shared = "1" * 64, "2" * 64, "3" * 64
    local_vals = {"SECRET_KEY": shared, "BACKUP_ENCRYPTION_KEY": shared}
    user_vals = {"SECRET_KEY": shared, "BACKUP_ENCRYPTION_KEY": shared}
    local_vals[key_name] = k1
    user_vals[key_name] = k2
    local_text = "".join(f"{k}={v}\n" for k, v in local_vals.items())
    user_text = "".join(f"{k}={v}\n" for k, v in user_vals.items())

    app_dir, meipass, appdata, local_env, user_env = _setup_layout(tmp_path, local_text, user_text)
    db_path = app_dir / "sorour_logistics.db"
    with closing(sqlite3.connect(db_path)) as conn, conn:
        conn.execute("CREATE TABLE email_settings (settings_id INTEGER PRIMARY KEY, password TEXT)")
        conn.execute("CREATE TABLE import_companies (company_id INTEGER PRIMARY KEY, nafeza_token TEXT)")
        if key_name == "SECRET_KEY":
            conn.execute("INSERT INTO email_settings VALUES (1, ?)", (_fernet_enc(k1, "pw1"),))
            conn.execute("INSERT INTO email_settings VALUES (2, ?)", (_fernet_enc(k2, "pw2"),))
        else:
            conn.execute(
                "INSERT INTO import_companies VALUES (1, ?)",
                (crypto_utils.encrypt_secret_text("tok1", key=bytes.fromhex(k1)),),
            )
            conn.execute(
                "INSERT INTO import_companies VALUES (2, ?)",
                (crypto_utils.encrypt_secret_text("tok2", key=bytes.fromhex(k2)),),
            )

    local_h, user_h, db_h = _sha256(local_env), _sha256(user_env), _sha256(db_path)

    proc = _run_frozen(app_dir, meipass, appdata, "import settings\n")
    assert proc.returncode != 0
    assert key_name in proc.stderr
    assert "لا تنشئ مفتاحًا بديلًا" in proc.stderr
    assert _sha256(local_env) == local_h
    assert _sha256(user_env) == user_h
    assert _sha256(db_path) == db_h
    for secret in (k1, k2, shared):
        assert secret not in proc.stdout + proc.stderr


@pytest.mark.parametrize("key_name", ["SECRET_KEY", "BACKUP_ENCRYPTION_KEY"])
def test_split_data_between_two_keys_single_env_refused_without_modifying_files(tmp_path, key_name):
    k1, k2, shared = "1" * 64, "2" * 64, "3" * 64
    vals = {"SECRET_KEY": shared, "BACKUP_ENCRYPTION_KEY": shared}
    vals[key_name] = k1
    user_text = "".join(f"{k}={v}\n" for k, v in vals.items())

    app_dir, meipass, appdata, _, user_env = _setup_layout(tmp_path, None, user_text)
    db_path = app_dir / "sorour_logistics.db"
    with closing(sqlite3.connect(db_path)) as conn, conn:
        conn.execute("CREATE TABLE email_settings (settings_id INTEGER PRIMARY KEY, password TEXT)")
        conn.execute("CREATE TABLE import_companies (company_id INTEGER PRIMARY KEY, nafeza_token TEXT)")
        if key_name == "SECRET_KEY":
            conn.execute("INSERT INTO email_settings VALUES (1, ?)", (_fernet_enc(k1, "pw1"),))
            conn.execute("INSERT INTO email_settings VALUES (2, ?)", (_fernet_enc(k2, "pw2"),))
        else:
            conn.execute(
                "INSERT INTO import_companies VALUES (1, ?)",
                (crypto_utils.encrypt_secret_text("tok1", key=bytes.fromhex(k1)),),
            )
            conn.execute(
                "INSERT INTO import_companies VALUES (2, ?)",
                (crypto_utils.encrypt_secret_text("tok2", key=bytes.fromhex(k2)),),
            )

    user_h, db_h = _sha256(user_env), _sha256(db_path)

    proc = _run_frozen(app_dir, meipass, appdata, "import settings\n")
    assert proc.returncode != 0
    assert key_name in proc.stderr
    assert "1/2" in proc.stderr
    assert "لا تحذف ملفات الإعدادات ولا تنشئ مفاتيح بديلة" in proc.stderr
    assert _sha256(user_env) == user_h
    assert _sha256(db_path) == db_h
    for secret in (k1, k2, shared):
        assert secret not in proc.stdout + proc.stderr


def test_missing_backup_key_with_encrypted_backups_never_generates_replacement(tmp_path):
    sk = "4" * 64
    backup_key_used = "5" * 64
    user_text = f"SECRET_KEY={sk}\n"
    app_dir, meipass, appdata, local_env, user_env = _setup_layout(tmp_path, None, user_text)

    plain = tmp_path / "seed.db"
    plain.write_bytes(b"SQLite format 3 synthetic backup")
    backups_dir = app_dir / "backups"
    backups_dir.mkdir()
    enc_bak = backups_dir / "daily_backup_20261219.db.enc"
    crypto_utils.encrypt_backup_file(plain, enc_bak, key=bytes.fromhex(backup_key_used))

    user_h, bak_h = _sha256(user_env), _sha256(enc_bak)

    proc = _run_frozen(app_dir, meipass, appdata, "import settings\n")
    assert proc.returncode != 0
    assert "BACKUP_ENCRYPTION_KEY" in proc.stderr
    assert not local_env.exists()
    assert _sha256(user_env) == user_h
    assert "BACKUP_ENCRYPTION_KEY=" not in user_env.read_text(encoding="utf-8")
    assert _sha256(enc_bak) == bak_h


def test_missing_secret_key_with_encrypted_email_settings_never_generates_replacement(tmp_path):
    old_sk = "6" * 64
    bk = "7" * 64
    user_text = f"BACKUP_ENCRYPTION_KEY={bk}\n"
    app_dir, meipass, appdata, local_env, user_env = _setup_layout(tmp_path, None, user_text)

    db_path = app_dir / "sorour_logistics.db"
    with closing(sqlite3.connect(db_path)) as conn, conn:
        conn.execute("CREATE TABLE email_settings (settings_id INTEGER PRIMARY KEY, password TEXT)")
        conn.execute("INSERT INTO email_settings VALUES (1, ?)", (_fernet_enc(old_sk, "mailbox-pw"),))

    user_h, db_h = _sha256(user_env), _sha256(db_path)

    proc = _run_frozen(app_dir, meipass, appdata, "import settings\n")
    assert proc.returncode != 0
    assert "SECRET_KEY" in proc.stderr
    assert not local_env.exists()
    assert _sha256(user_env) == user_h
    assert "SECRET_KEY=" not in user_env.read_text(encoding="utf-8")
    assert _sha256(db_path) == db_h


@pytest.mark.parametrize("key_name", ["SECRET_KEY", "BACKUP_ENCRYPTION_KEY"])
def test_two_differing_keys_without_decisive_evidence_refused_without_modifying_files(tmp_path, key_name):
    k1, k2, shared = "a" * 64, "b" * 64, "c" * 64
    local_vals = {"SECRET_KEY": shared, "BACKUP_ENCRYPTION_KEY": shared}
    user_vals = {"SECRET_KEY": shared, "BACKUP_ENCRYPTION_KEY": shared}
    local_vals[key_name] = k1
    user_vals[key_name] = k2
    local_text = "".join(f"{k}={v}\n" for k, v in local_vals.items())
    user_text = "".join(f"{k}={v}\n" for k, v in user_vals.items())

    app_dir, meipass, appdata, local_env, user_env = _setup_layout(tmp_path, local_text, user_text)
    local_h, user_h = _sha256(local_env), _sha256(user_env)

    proc = _run_frozen(app_dir, meipass, appdata, "import settings\n")
    assert proc.returncode != 0
    assert key_name in proc.stderr
    assert "لا تنشئ مفتاحًا بديلًا" in proc.stderr
    assert _sha256(local_env) == local_h
    assert _sha256(user_env) == user_h
    for secret in (k1, k2, shared):
        assert secret not in proc.stdout + proc.stderr


def test_valid_old_key_preserved_dual_env_and_rotation_fallback(tmp_path):
    # Case A: Dual-.env conflict where old key in local .env decrypts existing rows -> preserved untouched
    old_sk, wrong_sk = "1" * 64, "2" * 64
    old_bk, wrong_bk = "3" * 64, "4" * 64
    sub_a = tmp_path / "dual_env"
    local_text = f"SECRET_KEY={old_sk}\nBACKUP_ENCRYPTION_KEY={old_bk}\n"
    user_text = f"SECRET_KEY={wrong_sk}\nBACKUP_ENCRYPTION_KEY={wrong_bk}\n"
    app_a, mei_a, appd_a, local_a, user_a = _setup_layout(sub_a, local_text, user_text)
    db_a = app_a / "sorour_logistics.db"
    with closing(sqlite3.connect(db_a)) as conn, conn:
        conn.execute("CREATE TABLE email_settings (settings_id INTEGER PRIMARY KEY, password TEXT)")
        conn.execute("INSERT INTO email_settings VALUES (1, ?)", (_fernet_enc(old_sk, "old-mail-pw"),))
        conn.execute("CREATE TABLE import_companies (company_id INTEGER PRIMARY KEY, nafeza_token TEXT)")
        conn.execute(
            "INSERT INTO import_companies VALUES (1, ?)",
            (crypto_utils.encrypt_secret_text("old-nafeza-tok", key=bytes.fromhex(old_bk)),),
        )
    la_h, ua_h, dba_h = _sha256(local_a), _sha256(user_a), _sha256(db_a)

    proc_a = _run_frozen(app_a, mei_a, appd_a, SETTINGS_PRINT)
    assert proc_a.returncode == 0, proc_a.stderr
    res_a = json.loads(proc_a.stdout.strip().splitlines()[-1])
    assert res_a["secret"] == old_sk
    assert res_a["backup"] == old_bk
    assert _sha256(local_a) == la_h
    assert _sha256(user_a) == ua_h
    assert _sha256(db_a) == dba_h

    # Case B: Single-.env rotation where old keys sit in PREVIOUS_* -> preserved untouched and startup succeeds
    sub_b = tmp_path / "rotation_fallback"
    rot_text = (
        f"SECRET_KEY={wrong_sk}\n"
        f"PREVIOUS_SECRET_KEYS={old_sk}\n"
        f"BACKUP_ENCRYPTION_KEY={wrong_bk}\n"
        f"PREVIOUS_BACKUP_ENCRYPTION_KEYS={old_bk}\n"
    )
    app_b, mei_b, appd_b, _, user_b = _setup_layout(sub_b, None, rot_text)
    db_b = app_b / "sorour_logistics.db"
    with closing(sqlite3.connect(db_b)) as conn, conn:
        conn.execute("CREATE TABLE email_settings (settings_id INTEGER PRIMARY KEY, password TEXT)")
        conn.execute("INSERT INTO email_settings VALUES (1, ?)", (_fernet_enc(old_sk, "old-mail-pw"),))
        conn.execute("CREATE TABLE import_companies (company_id INTEGER PRIMARY KEY, nafeza_token TEXT)")
        conn.execute(
            "INSERT INTO import_companies VALUES (1, ?)",
            (crypto_utils.encrypt_secret_text("old-nafeza-tok", key=bytes.fromhex(old_bk)),),
        )
    ub_h, dbb_h = _sha256(user_b), _sha256(db_b)

    proc_b = _run_frozen(app_b, mei_b, appd_b, SETTINGS_PRINT)
    assert proc_b.returncode == 0, proc_b.stderr
    res_b = json.loads(proc_b.stdout.strip().splitlines()[-1])
    assert res_b["secret"] == wrong_sk
    assert res_b["backup"] == wrong_bk
    assert _sha256(user_b) == ub_h
    assert _sha256(db_b) == dbb_h
    assert f"PREVIOUS_SECRET_KEYS={old_sk}" in user_b.read_text(encoding="utf-8")
    assert f"PREVIOUS_BACKUP_ENCRYPTION_KEYS={old_bk}" in user_b.read_text(encoding="utf-8")


def test_identical_keys_in_both_env_files_pass_without_modifying_files(tmp_path):
    sk, bk = "d" * 64, "e" * 64
    env_text = f"SECRET_KEY={sk}\nBACKUP_ENCRYPTION_KEY={bk}\n"
    app_dir, meipass, appdata, local_env, user_env = _setup_layout(tmp_path, env_text, env_text)
    local_h, user_h = _sha256(local_env), _sha256(user_env)

    proc = _run_frozen(app_dir, meipass, appdata, SETTINGS_PRINT)
    assert proc.returncode == 0, proc.stderr
    res = json.loads(proc.stdout.strip().splitlines()[-1])
    assert res["secret"] == sk
    assert res["backup"] == bk
    assert _sha256(local_env) == local_h
    assert _sha256(user_env) == user_h
