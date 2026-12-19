"""
D2 regression tests: fail closed on single-.env key mismatch against restored/existing
encrypted databases or backups, preserve valid key-rotation fallback chains, and block
sending undecryptable 'enc:' ciphertext to IMAP/SMTP login.

All tests use isolated synthetic temp files under tmp_path; never touch live DBs or keys.
"""
import hashlib
import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from cryptography.fernet import Fernet
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from database.database import Base
from modules.smart_email_listener import crypto as email_crypto
from modules.smart_email_listener import service as email_service
from modules.smart_email_listener.model import EmailSettings
from modules.smart_email_listener.schemas import OutboundEmailSendRequest
import utils.crypto_utils as crypto_utils

REPO_ROOT = Path(__file__).resolve().parents[2]


def _isolated_appdata(base: Path) -> Path:
    appdata = base / "appdata"
    appdata.mkdir(parents=True, exist_ok=True)
    return appdata


def _fernet_encrypt(secret: str, plaintext: str) -> str:
    import base64

    key_32 = hashlib.sha256(secret.encode("utf-8")).digest()
    token = Fernet(base64.urlsafe_b64encode(key_32)).encrypt(plaintext.encode("utf-8")).decode("utf-8")
    return f"enc:{token}"


def _run_frozen_import_settings(app_dir: Path, meipass: Path, appdata: Path) -> subprocess.CompletedProcess:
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


def _setup_single_env_layout(tmp_path: Path, env_text: str):
    app_dir = tmp_path / "app"
    meipass = tmp_path / "_MEI_D2"
    app_dir.mkdir(parents=True, exist_ok=True)
    meipass.mkdir(parents=True, exist_ok=True)
    appdata = _isolated_appdata(tmp_path)
    user_dir = appdata / "SorourLogistics"
    user_dir.mkdir(parents=True, exist_ok=True)
    env_file = user_dir / ".env"
    env_file.write_bytes(env_text.encode("utf-8"))
    return app_dir, meipass, appdata, env_file


def _sha256_bytes(path: Path) -> bytes:
    return hashlib.sha256(path.read_bytes()).digest()


def _assert_no_secrets_leaked(output: str, secrets_list: list[str]) -> None:
    for secret in secrets_list:
        if secret:
            assert secret not in output


def _assert_bilingual_recovery_message(stderr: str) -> None:
    assert "تعذر التحقق من مفاتيح التشفير" in stderr
    assert "لا تحذف ملفات الإعدادات ولا تنشئ مفاتيح بديلة" in stderr
    assert "Do not delete configuration files or generate replacement keys" in stderr
    assert "ALLOW_UNSAFE_" not in stderr


def test_single_env_mismatched_secret_key_refuses_startup(tmp_path):
    old_sk, new_sk, bk = "1" * 64, "2" * 64, "3" * 64
    app_dir, meipass, appdata, env_file = _setup_single_env_layout(
        tmp_path,
        f"SECRET_KEY={new_sk}\nBACKUP_ENCRYPTION_KEY={bk}\n",
    )
    db_path = app_dir / "sorour_logistics.db"
    with closing(sqlite3.connect(db_path)) as conn, conn:
        conn.execute("CREATE TABLE email_settings (settings_id INTEGER PRIMARY KEY, password TEXT)")
        conn.execute(
            "INSERT INTO email_settings VALUES (1, ?)",
            (_fernet_encrypt(old_sk, "mailbox-secret-pw"),),
        )

    env_hash = _sha256_bytes(env_file)
    db_hash = _sha256_bytes(db_path)

    proc = _run_frozen_import_settings(app_dir, meipass, appdata)
    assert proc.returncode != 0
    assert "SECRET_KEY" in proc.stderr
    assert "email_settings.password" in proc.stderr
    _assert_bilingual_recovery_message(proc.stderr)
    _assert_no_secrets_leaked(proc.stdout + proc.stderr, [old_sk, new_sk, bk, "mailbox-secret-pw"])
    assert _sha256_bytes(env_file) == env_hash
    assert _sha256_bytes(db_path) == db_hash


def test_single_env_mismatched_backup_key_for_nafeza_token_refuses_startup(tmp_path):
    sk, old_bk, new_bk = "a" * 64, "4" * 64, "5" * 64
    app_dir, meipass, appdata, env_file = _setup_single_env_layout(
        tmp_path,
        f"SECRET_KEY={sk}\nBACKUP_ENCRYPTION_KEY={new_bk}\n",
    )
    db_path = app_dir / "sorour_logistics.db"
    token_enc = crypto_utils.encrypt_secret_text("nafeza-live-token", key=bytes.fromhex(old_bk))
    with closing(sqlite3.connect(db_path)) as conn, conn:
        conn.execute("CREATE TABLE import_companies (company_id INTEGER PRIMARY KEY, nafeza_token TEXT)")
        conn.execute("INSERT INTO import_companies VALUES (1, ?)", (token_enc,))

    env_hash = _sha256_bytes(env_file)
    db_hash = _sha256_bytes(db_path)

    proc = _run_frozen_import_settings(app_dir, meipass, appdata)
    assert proc.returncode != 0
    assert "BACKUP_ENCRYPTION_KEY" in proc.stderr
    assert "import_companies.nafeza_token" in proc.stderr
    _assert_bilingual_recovery_message(proc.stderr)
    _assert_no_secrets_leaked(proc.stdout + proc.stderr, [sk, old_bk, new_bk, "nafeza-live-token"])
    assert _sha256_bytes(env_file) == env_hash
    assert _sha256_bytes(db_path) == db_hash


def test_single_env_mismatched_backup_key_for_encrypted_backup_refuses_startup(tmp_path):
    sk, old_bk, new_bk = "a" * 64, "6" * 64, "7" * 64
    app_dir, meipass, appdata, env_file = _setup_single_env_layout(
        tmp_path,
        f"SECRET_KEY={sk}\nBACKUP_ENCRYPTION_KEY={new_bk}\n",
    )
    plain = tmp_path / "plain.db"
    plain.write_bytes(b"SQLite format 3 synthetic backup payload")
    backups_dir = app_dir / "backups"
    backups_dir.mkdir()
    enc_bak = backups_dir / "daily_backup_20261219.db.enc"
    crypto_utils.encrypt_backup_file(plain, enc_bak, key=bytes.fromhex(old_bk))

    env_hash = _sha256_bytes(env_file)
    bak_hash = _sha256_bytes(enc_bak)

    proc = _run_frozen_import_settings(app_dir, meipass, appdata)
    assert proc.returncode != 0
    assert "BACKUP_ENCRYPTION_KEY" in proc.stderr
    assert enc_bak.name in proc.stderr
    _assert_bilingual_recovery_message(proc.stderr)
    _assert_no_secrets_leaked(proc.stdout + proc.stderr, [sk, old_bk, new_bk])
    assert _sha256_bytes(env_file) == env_hash
    assert _sha256_bytes(enc_bak) == bak_hash


def test_single_env_valid_previous_keys_allows_key_rotation_startup(tmp_path):
    old_sk, new_sk = "1" * 64, "2" * 64
    old_bk, new_bk = "3" * 64, "4" * 64
    app_dir, meipass, appdata, _ = _setup_single_env_layout(
        tmp_path,
        (
            f"SECRET_KEY={new_sk}\n"
            f"PREVIOUS_SECRET_KEYS={old_sk}\n"
            f"BACKUP_ENCRYPTION_KEY={new_bk}\n"
            f"PREVIOUS_BACKUP_ENCRYPTION_KEYS={old_bk}\n"
        ),
    )
    db_path = app_dir / "sorour_logistics.db"
    token_enc = crypto_utils.encrypt_secret_text("nafeza-rotated", key=bytes.fromhex(old_bk))
    with closing(sqlite3.connect(db_path)) as conn, conn:
        conn.execute("CREATE TABLE email_settings (settings_id INTEGER PRIMARY KEY, password TEXT)")
        conn.execute("INSERT INTO email_settings VALUES (1, ?)", (_fernet_encrypt(old_sk, "pw-old"),))
        conn.execute("INSERT INTO email_settings VALUES (2, ?)", (_fernet_encrypt(new_sk, "pw-new"),))
        conn.execute("CREATE TABLE import_companies (company_id INTEGER PRIMARY KEY, nafeza_token TEXT)")
        conn.execute("INSERT INTO import_companies VALUES (1, ?)", (token_enc,))

    plain = tmp_path / "plain.db"
    plain.write_bytes(b"backup-rotation-payload")
    (app_dir / "backups").mkdir()
    crypto_utils.encrypt_backup_file(plain, app_dir / "backups" / "old.db.enc", key=bytes.fromhex(old_bk))

    proc = _run_frozen_import_settings(app_dir, meipass, appdata)
    assert proc.returncode == 0, proc.stderr
    assert "STARTUP_OK" in proc.stdout


@pytest.mark.parametrize("target", ["SECRET_KEY", "BACKUP_ENCRYPTION_KEY"])
def test_single_env_split_encrypted_rows_refuses_startup(tmp_path, target):
    old_sk, new_sk = "1" * 64, "2" * 64
    old_bk, new_bk = "3" * 64, "4" * 64
    app_dir, meipass, appdata, env_file = _setup_single_env_layout(
        tmp_path,
        f"SECRET_KEY={new_sk}\nBACKUP_ENCRYPTION_KEY={new_bk}\n",
    )
    db_path = app_dir / "sorour_logistics.db"
    with closing(sqlite3.connect(db_path)) as conn, conn:
        conn.execute("CREATE TABLE email_settings (settings_id INTEGER PRIMARY KEY, password TEXT)")
        conn.execute("CREATE TABLE import_companies (company_id INTEGER PRIMARY KEY, nafeza_token TEXT)")
        if target == "SECRET_KEY":
            conn.execute("INSERT INTO email_settings VALUES (1, ?)", (_fernet_encrypt(new_sk, "ok"),))
            conn.execute("INSERT INTO email_settings VALUES (2, ?)", (_fernet_encrypt(old_sk, "unreadable"),))
        else:
            conn.execute(
                "INSERT INTO import_companies VALUES (1, ?)",
                (crypto_utils.encrypt_secret_text("ok", key=bytes.fromhex(new_bk)),),
            )
            conn.execute(
                "INSERT INTO import_companies VALUES (2, ?)",
                (crypto_utils.encrypt_secret_text("unreadable", key=bytes.fromhex(old_bk)),),
            )

    env_hash = _sha256_bytes(env_file)
    db_hash = _sha256_bytes(db_path)

    proc = _run_frozen_import_settings(app_dir, meipass, appdata)
    assert proc.returncode != 0
    assert target in proc.stderr
    assert "1/2" in proc.stderr
    _assert_bilingual_recovery_message(proc.stderr)
    _assert_no_secrets_leaked(proc.stdout + proc.stderr, [old_sk, new_sk, old_bk, new_bk])
    assert _sha256_bytes(env_file) == env_hash
    assert _sha256_bytes(db_path) == db_hash


def test_single_env_fresh_empty_db_allows_startup(tmp_path):
    sk, bk = "8" * 64, "9" * 64
    app_dir, meipass, appdata, _ = _setup_single_env_layout(
        tmp_path,
        f"SECRET_KEY={sk}\nBACKUP_ENCRYPTION_KEY={bk}\n",
    )
    proc = _run_frozen_import_settings(app_dir, meipass, appdata)
    assert proc.returncode == 0, proc.stderr
    assert "STARTUP_OK" in proc.stdout


def test_single_env_unreadable_db_refuses_startup(tmp_path):
    sk, bk = "8" * 64, "9" * 64
    app_dir, meipass, appdata, env_file = _setup_single_env_layout(
        tmp_path,
        f"SECRET_KEY={sk}\nBACKUP_ENCRYPTION_KEY={bk}\n",
    )
    db_path = app_dir / "sorour_logistics.db"
    db_path.write_bytes(b"corrupt non-sqlite payload" * 10)
    env_hash = _sha256_bytes(env_file)
    db_hash = _sha256_bytes(db_path)

    proc = _run_frozen_import_settings(app_dir, meipass, appdata)
    assert proc.returncode != 0
    _assert_bilingual_recovery_message(proc.stderr)
    _assert_no_secrets_leaked(proc.stdout + proc.stderr, [sk, bk])
    assert _sha256_bytes(env_file) == env_hash
    assert _sha256_bytes(db_path) == db_hash


def test_verify_helpers_fail_closed_when_db_path_is_directory(tmp_path):
    import settings

    db_dir = tmp_path / "dir_as_db"
    db_dir.mkdir()
    env_file = tmp_path / ".env"
    env_file.write_text("", encoding="utf-8")

    with pytest.raises(RuntimeError) as secret_exc:
        settings.verify_secret_key_compatibility("a" * 64, env_file, active_db=db_dir, fallback_keys=[])
    _assert_bilingual_recovery_message(str(secret_exc.value))

    with pytest.raises(RuntimeError) as backup_exc:
        crypto_utils.verify_backup_key_compatibility("b" * 64, env_file, active_db=db_dir, fallback_keys=[])
    _assert_bilingual_recovery_message(str(backup_exc.value))


def test_decrypt_email_password_strict_behavior(monkeypatch):
    old_sk, new_sk = "1" * 64, "2" * 64
    monkeypatch.setenv("SECRET_KEY", old_sk)
    monkeypatch.delenv("PREVIOUS_SECRET_KEYS", raising=False)
    monkeypatch.delenv("SECRET_KEY_FALLBACKS", raising=False)
    enc = email_crypto.encrypt_email_password("mail-pw-123")

    # Legacy plaintext and empty pass through unchanged
    assert email_crypto.decrypt_email_password_strict("") == ""
    assert email_crypto.decrypt_email_password_strict("legacy-plain") == "legacy-plain"
    # Current key succeeds
    assert email_crypto.decrypt_email_password_strict(enc) == "mail-pw-123"

    # Mismatched key raises without leaking secret or ciphertext; non-strict keeps backward compat
    monkeypatch.setenv("SECRET_KEY", new_sk)
    assert email_crypto.decrypt_email_password(enc) == enc
    with pytest.raises(email_crypto.EmailCredentialDecryptionError) as exc_info:
        email_crypto.decrypt_email_password_strict(enc)
    msg = str(exc_info.value)
    assert "SECRET_KEY" in msg
    assert "لا تحذف ملفات الإعدادات ولا تنشئ مفاتيح بديلة" in msg
    _assert_no_secrets_leaked(msg, [old_sk, new_sk, enc, "mail-pw-123"])

    # Valid fallback key succeeds
    monkeypatch.setenv("PREVIOUS_SECRET_KEYS", old_sk)
    assert email_crypto.decrypt_email_password_strict(enc) == "mail-pw-123"


def _make_email_settings_session(stored_password: str):
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine, tables=[EmailSettings.__table__])
    session = sessionmaker(bind=engine)()
    row = EmailSettings(
        provider_type="CUSTOM",
        email_address="ops@example.com",
        username="ops@example.com",
        _password=stored_password,
        imap_host="imap.example.com",
        imap_port=993,
        imap_use_ssl=True,
        smtp_host="smtp.example.com",
        smtp_port=587,
        smtp_use_tls=True,
        smtp_use_ssl=False,
        is_active=True,
    )
    session.add(row)
    session.commit()
    return engine, session


def test_imap_fetch_blocks_login_when_password_undecryptable(monkeypatch):
    old_sk, new_sk = "1" * 64, "2" * 64
    enc = _fernet_encrypt(old_sk, "secret-imap-pw")
    monkeypatch.setenv("SECRET_KEY", new_sk)
    monkeypatch.delenv("PREVIOUS_SECRET_KEYS", raising=False)
    monkeypatch.delenv("SECRET_KEY_FALLBACKS", raising=False)

    engine, session = _make_email_settings_session(enc)
    try:
        imap_ssl_mock = MagicMock()
        imap_plain_mock = MagicMock()
        monkeypatch.setattr(email_service.imaplib, "IMAP4_SSL", imap_ssl_mock)
        monkeypatch.setattr(email_service.imaplib, "IMAP4", imap_plain_mock)

        result = email_service.fetch_and_process_inbox_service(session)

        imap_ssl_mock.assert_not_called()
        imap_plain_mock.assert_not_called()
        assert result.total_fetched == 0
        assert "SECRET_KEY" in result.message
        _assert_no_secrets_leaked(result.message, [old_sk, new_sk, enc, "secret-imap-pw"])

        row = session.query(EmailSettings).first()
        assert row._password == enc
        assert row.last_sync_status == "ERROR"
        _assert_no_secrets_leaked(row.last_sync_message or "", [old_sk, new_sk, enc, "secret-imap-pw"])
    finally:
        session.close()
        engine.dispose()


def test_smtp_send_blocks_login_when_password_undecryptable(monkeypatch):
    old_sk, new_sk = "1" * 64, "2" * 64
    enc = _fernet_encrypt(old_sk, "secret-smtp-pw")
    monkeypatch.setenv("SECRET_KEY", new_sk)
    monkeypatch.delenv("PREVIOUS_SECRET_KEYS", raising=False)
    monkeypatch.delenv("SECRET_KEY_FALLBACKS", raising=False)

    engine, session = _make_email_settings_session(enc)
    try:
        smtp_ssl_mock = MagicMock()
        smtp_plain_mock = MagicMock()
        monkeypatch.setattr(email_service.smtplib, "SMTP_SSL", smtp_ssl_mock)
        monkeypatch.setattr(email_service.smtplib, "SMTP", smtp_plain_mock)

        req = OutboundEmailSendRequest(
            recipient_emails=["user@example.com"],
            subject="Test",
            body_text="Hello",
        )
        with pytest.raises(HTTPException) as exc_info:
            email_service.send_outbound_email_service(req, session)

        smtp_ssl_mock.assert_not_called()
        smtp_plain_mock.assert_not_called()
        assert exc_info.value.status_code == 500
        detail = str(exc_info.value.detail)
        assert "SECRET_KEY" in detail
        _assert_no_secrets_leaked(detail, [old_sk, new_sk, enc, "secret-smtp-pw"])

        row = session.query(EmailSettings).first()
        assert row._password == enc
    finally:
        session.close()
        engine.dispose()
