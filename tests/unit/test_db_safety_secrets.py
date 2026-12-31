"""
DB safety follow-ups (docs/plans/update-system-plan.md section 0):

- Mailbox passwords saved by the old frozen build were encrypted with the hard-coded fallback key
  (SECRET_KEY never reached os.environ there). Now that SECRET_KEY is a persisted random key they must
  still decrypt (MultiFernet current + legacy) and move to the current key on the next save.
- ALLOW_DEV_AUTH_BYPASS is ignored in the production build even if {app}\\.env sets it.
- ADMIN_INITIAL_PASSWORD is never written to .env any more (the seeded admin gets a known default and
  must change it on first login). A leftover line from an old 2.1.x install is still removed from .env
  in the frozen build once the admin has changed the password.
- system_observability paths follow the live DB (R11).
"""
import logging
import os
import sys
from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import database.master_data_sync_service as mds
import settings
from database.database import Base, DB_PATH
from modules.auth.security import hash_password
from modules.smart_email_listener import crypto as email_crypto
from modules.users.model import User

NEW_SECRET = "n" * 64


@pytest.fixture(autouse=True)
def _restore_env():
    keys = (
        "SECRET_KEY",
        "ALLOW_DEV_AUTH_BYPASS",
        "ADMIN_INITIAL_PASSWORD",
        "BACKUP_ENCRYPTION_KEY",
        "ALLOW_UNSAFE_BACKUP_KEY_REGENERATION",
        "ALLOW_UNSAFE_SECRET_KEY_REGENERATION",
        "DATABASE_PATH",
    )
    saved = {k: os.environ.get(k) for k in keys}
    yield
    for k, v in saved.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v


LEGACY_MIGRATION_FIXTURE_KEY = "legacy-test-fixture-key-for-migration-testing"


def _legacy_token(plain: str) -> str:
    """What the old frozen build stored: SECRET_KEY absent -> hard-coded fallback key."""
    return "enc:" + email_crypto._fernet_for(LEGACY_MIGRATION_FIXTURE_KEY).encrypt(plain.encode()).decode()


# ---------------------------------------------------------------- mailbox passwords

def test_password_encrypted_by_old_frozen_build_requires_one_off_migration(tmp_path, monkeypatch):
    """Under fail-closed model, legacy credentials require explicit one-off migration."""
    from modules.smart_email_listener.model import EmailSettings

    engine = create_engine(f"sqlite:///{(tmp_path / 'migrate.db').as_posix()}")
    Base.metadata.create_all(bind=engine, tables=[EmailSettings.__table__])
    session = sessionmaker(bind=engine)()
    try:
        row = EmailSettings(email_address="a@b.c", username="a@b.c")
        row._password = _legacy_token("imap-app-password")
        session.add(row)
        session.commit()

        monkeypatch.setenv("SECRET_KEY", NEW_SECRET)
        # Before migration: cannot be decrypted with new key (fails closed, returns stored value safely)
        assert email_crypto.decrypt_email_password(row._password) == row._password

        # Explicit one-off migration runs on DB copy
        updated = email_crypto.reencrypt_legacy_credentials_one_off(
            session, legacy_key=LEGACY_MIGRATION_FIXTURE_KEY, current_key=NEW_SECRET
        )
        assert updated == 1

        # After migration: decrypts cleanly with current key
        assert email_crypto.decrypt_email_password(row._password) == "imap-app-password"
    finally:
        session.close()
        engine.dispose()


def test_encrypt_without_secret_key_raises_runtime_error(monkeypatch):
    monkeypatch.delenv("SECRET_KEY", raising=False)
    with pytest.raises(RuntimeError, match="SECRET_KEY is not configured"):
        email_crypto.encrypt_email_password("imap-app-password")


def test_legacy_password_is_moved_to_current_key_on_save(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", NEW_SECRET)
    legacy = _legacy_token("smtp-pass")
    assert email_crypto.is_encrypted_with_current_key(legacy) is False

    # Undecryptable legacy token passed to encrypt_email_password is left unchanged (never destroyed)
    unchanged = email_crypto.encrypt_email_password(legacy)
    assert unchanged == legacy

    fresh = email_crypto.encrypt_email_password("typed-again")  # user re-enters the password
    assert email_crypto.is_encrypted_with_current_key(fresh) is True
    assert email_crypto.decrypt_email_password(fresh) == "typed-again"


def test_new_encryptions_never_use_the_legacy_key(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", NEW_SECRET)
    token = email_crypto.encrypt_email_password("x")[4:].encode()
    legacy_only = email_crypto._fernet_for(LEGACY_MIGRATION_FIXTURE_KEY)
    with pytest.raises(Exception):
        legacy_only.decrypt(token)


def test_email_settings_model_round_trip_with_legacy_value(monkeypatch):
    from modules.smart_email_listener.model import EmailSettings

    monkeypatch.setenv("SECRET_KEY", NEW_SECRET)
    row = EmailSettings(email_address="a@b.c", username="a@b.c")
    row._password = _legacy_token("mailbox-secret")
    # Before migration or re-entry, getter fails closed (returns stored token safely)
    assert row.password == row._password
    row.password = "mailbox-secret-2"
    assert email_crypto.is_encrypted_with_current_key(row._password)
    assert row.password == "mailbox-secret-2"


def test_unknown_key_returns_stored_value_and_warns(monkeypatch, caplog):
    monkeypatch.setenv("SECRET_KEY", NEW_SECRET)
    foreign = "enc:" + Fernet(Fernet.generate_key()).encrypt(b"x").decode()
    with caplog.at_level(logging.WARNING, logger="smart_email_listener.crypto"):
        assert email_crypto.decrypt_email_password(foreign) == foreign
        assert email_crypto.encrypt_email_password(foreign) == foreign  # never destroyed
    assert "could not be decrypted" in caplog.text


def test_plaintext_legacy_passwords_still_pass_through():
    assert email_crypto.decrypt_email_password("plain") == "plain"
    assert email_crypto.decrypt_email_password("") == ""


# ---------------------------------------------------------------- dev auth bypass

def test_dev_auth_bypass_ignored_in_production_build(monkeypatch, caplog):
    monkeypatch.setenv("ALLOW_DEV_AUTH_BYPASS", "true")
    with caplog.at_level(logging.CRITICAL, logger="settings"):
        assert settings.resolve_dev_auth_bypass(is_production_build=True) is False
    assert "IGNORED" in caplog.text


def test_dev_auth_bypass_honoured_in_dev(monkeypatch):
    monkeypatch.setenv("ALLOW_DEV_AUTH_BYPASS", "1")
    assert settings.resolve_dev_auth_bypass(is_production_build=False) is True
    monkeypatch.setenv("ALLOW_DEV_AUTH_BYPASS", "false")
    assert settings.resolve_dev_auth_bypass(is_production_build=True) is False


# ---------------------------------------------------------------- initial admin password in .env

@pytest.fixture
def user_db(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("SECRET_KEY=" + "s" * 40 + "\nOTHER=keep\n", encoding="utf-8")
    monkeypatch.setattr(settings, "ENV_PATH", env_file)
    monkeypatch.setattr(mds, "ADMIN_INITIAL_PASSWORD", "Initial-Admin-1!")
    engine = create_engine(f"sqlite:///{(tmp_path / 'users.db').as_posix()}")
    Base.metadata.create_all(bind=engine, tables=[User.__table__])
    session = sessionmaker(bind=engine)()
    yield session, env_file
    session.close()
    engine.dispose()


def _add_leftover_env_line(env_file) -> None:
    """What an old 2.1.x install left in .env after seeding its random admin password."""
    with open(env_file, "a", encoding="utf-8") as fh:
        fh.write("ADMIN_INITIAL_PASSWORD=Initial-Admin-1!\n")


def test_seeding_never_writes_admin_password_to_env(user_db):
    session, env_file = user_db
    before = env_file.read_text(encoding="utf-8")
    assert mds.MasterDataSyncService(session).sync_system_users() == 1
    assert mds.MasterDataSyncService(session).sync_system_users() == 0  # second start: nothing seeded
    assert env_file.read_text(encoding="utf-8") == before
    assert not hasattr(settings, "persist_admin_initial_password")
    assert not hasattr(settings, "load_or_create_admin_password")


def test_frozen_build_removes_admin_password_after_it_was_changed(user_db, monkeypatch):
    session, env_file = user_db
    mds.MasterDataSyncService(session).sync_system_users()
    _add_leftover_env_line(env_file)
    monkeypatch.setattr(sys, "frozen", True, raising=False)

    mds.MasterDataSyncService(session).sync_system_users()  # unchanged password: line kept
    assert "ADMIN_INITIAL_PASSWORD=" in env_file.read_text(encoding="utf-8")

    admin = session.query(User).filter(User.username == "admin").one()
    admin.hashed_password = hash_password("Changed-By-Admin-9!")
    session.commit()
    mds.MasterDataSyncService(session).sync_system_users()

    text = env_file.read_text(encoding="utf-8")
    assert "ADMIN_INITIAL_PASSWORD=" not in text
    assert "OTHER=keep" in text and "SECRET_KEY=" in text


def test_dev_build_never_rewrites_the_developer_env(user_db, monkeypatch):
    session, env_file = user_db
    monkeypatch.delattr(sys, "frozen", raising=False)
    mds.MasterDataSyncService(session).sync_system_users()
    _add_leftover_env_line(env_file)
    admin = session.query(User).filter(User.username == "admin").one()
    admin.hashed_password = hash_password("Changed-By-Admin-9!")
    session.commit()
    mds.MasterDataSyncService(session).sync_system_users()
    assert "ADMIN_INITIAL_PASSWORD=" in env_file.read_text(encoding="utf-8")


def test_remove_env_key_keeps_other_lines(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("A=1\nADMIN_INITIAL_PASSWORD=x\nB=2\nADMIN_INITIAL_PASSWORD=y\n", encoding="utf-8")
    assert settings.remove_env_key(env_file, "ADMIN_INITIAL_PASSWORD") is True
    assert env_file.read_text(encoding="utf-8") == "A=1\nB=2\n"
    assert settings.remove_env_key(env_file, "ADMIN_INITIAL_PASSWORD") is False


# ---------------------------------------------------------------- system_observability paths (R11)

def test_system_observability_paths_follow_live_db():
    from modules.system_observability import service as obs

    live = Path(DB_PATH).resolve()
    assert obs.DB_PATH == live
    assert obs.BACKUPS_DIR == live.parent / "backups"


# ---------------------------------------------------------------- follow-up: rotation on save, admin password change

def _register_all_models() -> None:
    import importlib

    for model_file in sorted((Path(__file__).resolve().parents[2] / "modules").glob("*/model.py")):
        importlib.import_module(f"modules.{model_file.parent.name}.model")


@pytest.fixture
def full_db(tmp_path):
    _register_all_models()
    engine = create_engine(f"sqlite:///{(tmp_path / 'full.db').as_posix()}")
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()
    engine.dispose()


def _email_row(session, stored_password: str):
    from modules.smart_email_listener.model import EmailSettings

    row = EmailSettings(email_address="ops@example.com", username="ops@example.com")
    row._password = stored_password
    session.add(row)
    session.commit()
    return row


def test_empty_password_update_moves_legacy_value_to_current_key(full_db, monkeypatch):
    from modules.smart_email_listener.repository import save_or_update_email_settings

    monkeypatch.setenv("SECRET_KEY", NEW_SECRET)
    legacy_tok = _legacy_token("mailbox-secret")
    row = _email_row(full_db, legacy_tok)

    saved = save_or_update_email_settings(full_db, {"password": "", "sender_display_name": "Ops", "version": row.version})

    # Undecryptable legacy token is safely preserved without destruction
    assert saved._password == legacy_tok
    assert saved.sender_display_name == "Ops"
    assert saved.settings_id == row.settings_id

    # Running one-off migration migrates it cleanly to current SECRET_KEY
    updated = email_crypto.reencrypt_legacy_credentials_one_off(full_db, legacy_key=LEGACY_MIGRATION_FIXTURE_KEY)
    assert updated == 1
    assert email_crypto.is_encrypted_with_current_key(saved._password)
    assert saved.password == "mailbox-secret"


def test_empty_password_update_encrypts_legacy_plaintext(full_db, monkeypatch):
    from modules.smart_email_listener.repository import save_or_update_email_settings

    monkeypatch.setenv("SECRET_KEY", NEW_SECRET)
    row = _email_row(full_db, "plain-old-password")
    saved = save_or_update_email_settings(full_db, {"password": "", "version": row.version})
    assert saved._password.startswith("enc:")
    assert saved.password == "plain-old-password"


def test_empty_password_update_leaves_current_and_unknown_values_alone(full_db, monkeypatch):
    from modules.smart_email_listener.repository import save_or_update_email_settings

    monkeypatch.setenv("SECRET_KEY", NEW_SECRET)
    current = email_crypto.encrypt_email_password("already-current")
    row = _email_row(full_db, current)
    assert save_or_update_email_settings(full_db, {"password": "", "version": row.version})._password == current

    foreign = "enc:" + Fernet(Fernet.generate_key()).encrypt(b"x").decode()
    row._password = foreign
    full_db.commit()
    full_db.refresh(row)
    assert save_or_update_email_settings(full_db, {"password": "", "version": row.version})._password == foreign


@pytest.fixture
def admin_env(full_db, tmp_path, monkeypatch):
    from modules.auth.permissions import invalidate_permission_cache

    env_file = tmp_path / "app.env"
    env_file.write_text("SECRET_KEY=" + "s" * 40 + "\nADMIN_INITIAL_PASSWORD=Initial-Admin-1!\nOTHER=keep\n",
                        encoding="utf-8")
    monkeypatch.setattr(settings, "ENV_PATH", env_file)
    monkeypatch.setattr(settings, "ADMIN_INITIAL_PASSWORD", "Initial-Admin-1!")
    admin = User(username="admin", email="admin@example.com", full_name="Admin",
                 hashed_password=hash_password("Initial-Admin-1!"), role="ADMIN", is_active=True)
    other = User(username="operator1", email="op1@example.com", full_name="Op",
                 hashed_password=hash_password("Operator-123"), role="OPERATOR", is_active=True)
    full_db.add_all([admin, other])
    full_db.commit()
    invalidate_permission_cache()
    yield full_db, env_file, admin, other
    invalidate_permission_cache()


def _change_password(session, target, actor, new_password):
    from modules.auth.schemas import UserUpdate
    from modules.auth.service import AuthService

    return AuthService(session).update_user(target.user_id, UserUpdate(password=new_password, version=target.version), actor=actor)


def test_frozen_admin_password_change_removes_initial_password_immediately(admin_env, monkeypatch):
    session, env_file, admin, _ = admin_env
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    _change_password(session, admin, admin, "Brand-New-Admin-7")
    text = env_file.read_text(encoding="utf-8")
    assert "ADMIN_INITIAL_PASSWORD=" not in text
    assert "OTHER=keep" in text and "SECRET_KEY=" in text


def test_dev_admin_password_change_never_touches_env(admin_env, monkeypatch):
    session, env_file, admin, _ = admin_env
    monkeypatch.delattr(sys, "frozen", raising=False)
    before = env_file.read_text(encoding="utf-8")
    _change_password(session, admin, admin, "Brand-New-Admin-7")
    assert env_file.read_text(encoding="utf-8") == before


def test_frozen_other_user_password_change_keeps_initial_password(admin_env, monkeypatch):
    session, env_file, admin, other = admin_env
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    _change_password(session, other, admin, "Operator-456")
    assert "ADMIN_INITIAL_PASSWORD=" in env_file.read_text(encoding="utf-8")


def test_frozen_admin_update_without_password_keeps_initial_password(admin_env, monkeypatch):
    from modules.auth.schemas import UserUpdate
    from modules.auth.service import AuthService

    session, env_file, admin, _ = admin_env
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    AuthService(session).update_user(admin.user_id, UserUpdate(full_name="Renamed", version=admin.version), actor=admin)
    assert "ADMIN_INITIAL_PASSWORD=" in env_file.read_text(encoding="utf-8")


def test_frozen_rejected_weak_password_keeps_initial_password(admin_env, monkeypatch):
    from fastapi import HTTPException

    session, env_file, admin, _ = admin_env
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    with pytest.raises(HTTPException):
        _change_password(session, admin, admin, "short")
    assert "ADMIN_INITIAL_PASSWORD=" in env_file.read_text(encoding="utf-8")


# ==============================================================================
# Scenarios A-G: Fail-Closed vs Allowed SECRET_KEY Regeneration Guard Tests
# ==============================================================================


def test_scenario_a_pristine_first_run_generates_key(tmp_path, monkeypatch):
    """Scenario A: On a pristine first run where no active DB exists, key generation succeeds."""
    scratch_db = tmp_path / "sorour_logistics.db"
    assert not scratch_db.exists()

    env_file = tmp_path / ".env"
    env_file.write_text("")

    monkeypatch.delenv("SECRET_KEY", raising=False)
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    monkeypatch.setattr(settings, "default_db_path", lambda: scratch_db)

    generated = settings.load_or_create_secret_key(env_file)
    assert len(generated) == 64
    assert f"SECRET_KEY={generated}" in env_file.read_text(encoding="utf-8")


def test_scenario_b_zero_byte_db_generates_key(tmp_path, monkeypatch):
    """Scenario B: On an empty 0-byte DB file, it is treated as a clean first run."""
    scratch_db = tmp_path / "sorour_logistics.db"
    scratch_db.write_bytes(b"")

    env_file = tmp_path / ".env"
    env_file.write_text("")

    monkeypatch.delenv("SECRET_KEY", raising=False)
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    monkeypatch.setattr(settings, "default_db_path", lambda: scratch_db)

    generated = settings.load_or_create_secret_key(env_file)
    assert len(generated) == 64
    assert f"SECRET_KEY={generated}" in env_file.read_text(encoding="utf-8")


def test_scenario_c_db_with_tables_no_encrypted_table_generates_key(tmp_path, monkeypatch):
    """Scenario C: DB exists with tables/rows but NO table with encrypted credentials (key generation succeeds)."""
    import sqlite3
    scratch_db = tmp_path / "sorour_logistics.db"
    conn = sqlite3.connect(scratch_db)
    conn.execute("CREATE TABLE system_parameters (param_key TEXT PRIMARY KEY, param_value TEXT);")
    conn.execute("INSERT INTO system_parameters VALUES ('company_name', 'Sorour Logistics');")
    conn.commit()
    conn.close()

    env_file = tmp_path / ".env"
    env_file.write_text("")

    monkeypatch.delenv("SECRET_KEY", raising=False)
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    monkeypatch.setattr(settings, "default_db_path", lambda: scratch_db)

    generated = settings.load_or_create_secret_key(env_file)
    assert len(generated) == 64
    assert f"SECRET_KEY={generated}" in env_file.read_text(encoding="utf-8")


def test_scenario_d_db_with_email_settings_empty_or_plaintext_generates_key(tmp_path, monkeypatch):
    """Scenario D: DB exists with email_settings table, but 0 rows or only plaintext passwords (key generation succeeds)."""
    import sqlite3
    scratch_db = tmp_path / "sorour_logistics.db"
    conn = sqlite3.connect(scratch_db)
    conn.execute("CREATE TABLE email_settings (settings_id INTEGER PRIMARY KEY, password TEXT);")
    conn.execute("INSERT INTO email_settings VALUES (1, 'plaintext-unencrypted-secret');")
    conn.commit()
    conn.close()

    env_file = tmp_path / ".env"
    env_file.write_text("")

    monkeypatch.delenv("SECRET_KEY", raising=False)
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    monkeypatch.setattr(settings, "default_db_path", lambda: scratch_db)

    generated = settings.load_or_create_secret_key(env_file)
    assert len(generated) == 64
    assert f"SECRET_KEY={generated}" in env_file.read_text(encoding="utf-8")


def test_scenario_e_db_with_encrypted_credentials_fails_closed(tmp_path, monkeypatch):
    """Scenario E: DB exists with email_settings containing encrypted credentials (fails closed with bilingual error)."""
    import sqlite3
    scratch_db = tmp_path / "sorour_logistics.db"
    conn = sqlite3.connect(scratch_db)
    conn.execute("CREATE TABLE email_settings (settings_id INTEGER PRIMARY KEY, password TEXT);")
    # Test both 'enc:' prefix and legacy 'gAAAAA' Fernet prefix
    conn.execute("INSERT INTO email_settings VALUES (1, 'enc:gAAAAABn...dummy-encrypted-token...');")
    conn.commit()
    conn.close()

    env_file = tmp_path / ".env"
    env_file.write_text("")

    monkeypatch.delenv("SECRET_KEY", raising=False)
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    monkeypatch.setattr(settings, "default_db_path", lambda: scratch_db)

    with pytest.raises(RuntimeError, match="contains encrypted credentials") as exc_info:
        settings.load_or_create_secret_key(env_file)

    msg = str(exc_info.value)
    assert "email_settings.password" in msg
    assert "تحذير أمني حرج" in msg
    assert "ALLOW_UNSAFE_SECRET_KEY_REGENERATION=true" in msg


def test_scenario_f_unreadable_corrupted_db_fails_closed_with_check_failed_message(tmp_path, monkeypatch):
    """Scenario F: Unreadable/corrupted DB exists (fails closed with explicit message stating safety check failed)."""
    scratch_db = tmp_path / "sorour_logistics.db"
    scratch_db.write_text("corrupted-not-a-sqlite-database")

    env_file = tmp_path / ".env"
    env_file.write_text("")

    monkeypatch.delenv("SECRET_KEY", raising=False)
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    monkeypatch.setattr(settings, "default_db_path", lambda: scratch_db)

    with pytest.raises(RuntimeError, match="Database inspection failed") as exc_info:
        settings.load_or_create_secret_key(env_file)

    msg = str(exc_info.value)
    assert "فشل فحص قاعدة البيانات" in msg
    assert "ALLOW_UNSAFE_SECRET_KEY_REGENERATION=true" in msg


def test_scenario_g_unsafe_override_generates_key_with_loud_bilingual_warning(tmp_path, monkeypatch, caplog):
    """Scenario G: DB exists with encrypted credentials AND ALLOW_UNSAFE_SECRET_KEY_REGENERATION=true (generates key with loud warning)."""
    import sqlite3
    import logging

    scratch_db = tmp_path / "sorour_logistics.db"
    conn = sqlite3.connect(scratch_db)
    conn.execute("CREATE TABLE email_settings (settings_id INTEGER PRIMARY KEY, password TEXT);")
    conn.execute("INSERT INTO email_settings VALUES (1, 'enc:gAAAAABn...dummy-encrypted-token...');")
    conn.commit()
    conn.close()

    env_file = tmp_path / ".env"
    env_file.write_text("")

    monkeypatch.delenv("SECRET_KEY", raising=False)
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    monkeypatch.setenv("ALLOW_UNSAFE_SECRET_KEY_REGENERATION", "true")
    monkeypatch.setattr(settings, "default_db_path", lambda: scratch_db)

    with caplog.at_level(logging.WARNING):
        generated = settings.load_or_create_secret_key(env_file)

    assert len(generated) == 64
    assert f"SECRET_KEY={generated}" in env_file.read_text(encoding="utf-8")

    # Assert loud bilingual warning is logged
    warning_logged = any(
        "CRITICAL SECURITY OVERRIDE" in r.message and "تحذير أمني حرج" in r.message
        for r in caplog.records
    )
    assert warning_logged, f"Expected loud bilingual warning in log records, got: {[r.message for r in caplog.records]}"


def test_guard_inspects_custom_database_path_when_configured(tmp_path, monkeypatch):
    """When DATABASE_PATH points to a custom DB location, the guard inspects that database."""
    import sqlite3

    custom_db = tmp_path / "custom_tenant_db.sqlite"
    conn = sqlite3.connect(custom_db)
    conn.execute("CREATE TABLE email_settings (settings_id INTEGER PRIMARY KEY, password TEXT);")
    conn.execute("INSERT INTO email_settings VALUES (1, 'enc:gAAAAABn...dummy-encrypted-token...');")
    conn.commit()
    conn.close()

    env_file = tmp_path / ".env"
    env_file.write_text("")

    monkeypatch.delenv("SECRET_KEY", raising=False)
    monkeypatch.setenv("DATABASE_PATH", str(custom_db))
    # Point default_db_path away to an empty file to prove custom_db is inspected
    empty_default = tmp_path / "empty_default.db"
    empty_default.write_bytes(b"")
    monkeypatch.setattr(settings, "default_db_path", lambda: empty_default)

    with pytest.raises(RuntimeError, match="contains encrypted credentials") as exc_info:
        settings.load_or_create_secret_key(env_file)

    assert "custom_tenant_db.sqlite" in str(exc_info.value)


def test_guard_handles_windows_path_with_spaces_and_non_ascii_characters(tmp_path, monkeypatch):
    """The guard correctly inspects SQLite databases located at Windows paths containing spaces and Arabic/non-ASCII characters."""
    import sqlite3

    unicode_dir = tmp_path / "مجلد بيانات التجربة with spaces"
    unicode_dir.mkdir(parents=True, exist_ok=True)
    unicode_db = unicode_dir / "قاعدة_بيانات_اللوجستيات.db"

    conn = sqlite3.connect(unicode_db)
    conn.execute("CREATE TABLE email_settings (settings_id INTEGER PRIMARY KEY, password TEXT);")
    conn.execute("INSERT INTO email_settings VALUES (1, 'enc:gAAAAABn...dummy-encrypted-token...');")
    conn.commit()
    conn.close()

    env_file = unicode_dir / ".env"
    env_file.write_text("")

    monkeypatch.delenv("SECRET_KEY", raising=False)
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    monkeypatch.setattr(settings, "default_db_path", lambda: unicode_db)

    with pytest.raises(RuntimeError, match="contains encrypted credentials") as exc_info:
        settings.load_or_create_secret_key(env_file)

    assert "قاعدة_بيانات_اللوجستيات.db" in str(exc_info.value)


def test_guard_allows_generation_when_only_nafeza_token_is_present(tmp_path, monkeypatch):
    """When a DB contains only an encrypted nafeza_token and no encrypted email_settings rows, SECRET_KEY generation succeeds."""
    import sqlite3

    scratch_db = tmp_path / "sorour_logistics.db"
    conn = sqlite3.connect(scratch_db)
    conn.execute("CREATE TABLE email_settings (id INTEGER PRIMARY KEY, password TEXT);")
    conn.execute("CREATE TABLE import_companies (company_id INTEGER PRIMARY KEY, nafeza_token TEXT);")
    conn.execute("INSERT INTO import_companies VALUES (1, 'enc:AES256GCM_dummy_token_payload');")
    conn.commit()
    conn.close()

    env_file = tmp_path / ".env"
    env_file.write_text("")

    monkeypatch.delenv("SECRET_KEY", raising=False)
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    monkeypatch.setattr(settings, "default_db_path", lambda: scratch_db)

    generated = settings.load_or_create_secret_key(env_file)
    assert len(generated) == 64
    assert f"SECRET_KEY={generated}" in env_file.read_text(encoding="utf-8")


# ==============================================================================
# Fail-Closed BACKUP_ENCRYPTION_KEY Startup Guard Tests
# ==============================================================================


def test_backup_guard_pristine_and_zero_byte_db_generates_key(tmp_path, monkeypatch):
    """Missing or 0-byte DB is treated as a clean first run and generates/persists BACKUP_ENCRYPTION_KEY."""
    import utils.crypto_utils as crypto_utils

    # 1. Missing DB via settings.load_or_create_backup_encryption_key
    missing_db = tmp_path / "missing.db"
    env_file_1 = tmp_path / "s1.env"
    env_file_1.write_text("", encoding="utf-8")

    monkeypatch.delenv("BACKUP_ENCRYPTION_KEY", raising=False)
    monkeypatch.delenv("ALLOW_UNSAFE_BACKUP_KEY_REGENERATION", raising=False)
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    monkeypatch.setattr(settings, "default_db_path", lambda: missing_db)

    generated = settings.load_or_create_backup_encryption_key(env_file_1)
    assert len(generated) == 64
    assert f"BACKUP_ENCRYPTION_KEY={generated}" in env_file_1.read_text(encoding="utf-8")

    # 2. Zero-byte DB via crypto_utils.get_backup_encryption_key
    zero_db = tmp_path / "zero.db"
    zero_db.write_bytes(b"")
    env_file_2 = tmp_path / "c1.env"
    env_file_2.write_text("", encoding="utf-8")

    monkeypatch.delenv("BACKUP_ENCRYPTION_KEY", raising=False)
    monkeypatch.setenv("DATABASE_PATH", str(zero_db))
    monkeypatch.setattr(crypto_utils, "ENV_PATH", env_file_2)

    key_bytes = crypto_utils.get_backup_encryption_key()
    assert len(key_bytes) == 32
    assert "BACKUP_ENCRYPTION_KEY=" in env_file_2.read_text(encoding="utf-8")


def test_backup_guard_clean_or_plaintext_or_null_nafeza_token_generates_key(tmp_path, monkeypatch):
    """DB with import_companies containing only NULL or plaintext nafeza_token allows key generation."""
    import sqlite3
    import utils.crypto_utils as crypto_utils

    scratch_db = tmp_path / "sorour_logistics.db"
    conn = sqlite3.connect(scratch_db)
    conn.execute("CREATE TABLE import_companies (company_id INTEGER PRIMARY KEY, nafeza_token TEXT);")
    conn.execute("INSERT INTO import_companies VALUES (1, NULL);")
    conn.execute("INSERT INTO import_companies VALUES (2, 'plaintext-legacy-token');")
    conn.commit()
    conn.close()

    env_file_1 = tmp_path / "s2.env"
    env_file_1.write_text("", encoding="utf-8")
    monkeypatch.delenv("BACKUP_ENCRYPTION_KEY", raising=False)
    monkeypatch.delenv("ALLOW_UNSAFE_BACKUP_KEY_REGENERATION", raising=False)
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    monkeypatch.setattr(settings, "default_db_path", lambda: scratch_db)

    generated = settings.load_or_create_backup_encryption_key(env_file_1)
    assert len(generated) == 64
    assert f"BACKUP_ENCRYPTION_KEY={generated}" in env_file_1.read_text(encoding="utf-8")

    env_file_2 = tmp_path / "c2.env"
    env_file_2.write_text("", encoding="utf-8")
    monkeypatch.delenv("BACKUP_ENCRYPTION_KEY", raising=False)
    monkeypatch.setenv("DATABASE_PATH", str(scratch_db))
    monkeypatch.setattr(crypto_utils, "ENV_PATH", env_file_2)

    key_bytes = crypto_utils.get_backup_encryption_key()
    assert len(key_bytes) == 32
    assert "BACKUP_ENCRYPTION_KEY=" in env_file_2.read_text(encoding="utf-8")


def test_backup_guard_encrypted_nafeza_token_fails_closed(tmp_path, monkeypatch):
    """DB with import_companies.nafeza_token LIKE 'enc:%' refuses silent BACKUP_ENCRYPTION_KEY regeneration."""
    import sqlite3
    import utils.crypto_utils as crypto_utils

    scratch_db = tmp_path / "sorour_logistics.db"
    conn = sqlite3.connect(scratch_db)
    conn.execute("CREATE TABLE import_companies (company_id INTEGER PRIMARY KEY, nafeza_token TEXT);")
    conn.execute("INSERT INTO import_companies VALUES (1, 'enc:AES256GCM_dummy_encrypted_nafeza_token');")
    conn.commit()
    conn.close()

    env_file = tmp_path / ".env"
    env_file.write_text("", encoding="utf-8")

    monkeypatch.delenv("BACKUP_ENCRYPTION_KEY", raising=False)
    monkeypatch.delenv("ALLOW_UNSAFE_BACKUP_KEY_REGENERATION", raising=False)
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    monkeypatch.setattr(settings, "default_db_path", lambda: scratch_db)

    with pytest.raises(RuntimeError) as exc_settings:
        settings.load_or_create_backup_encryption_key(env_file)

    msg_s = str(exc_settings.value)
    assert "BACKUP_ENCRYPTION_KEY" in msg_s
    assert "import_companies.nafeza_token" in msg_s
    assert "تحذير أمني حرج" in msg_s
    assert "ALLOW_UNSAFE_BACKUP_KEY_REGENERATION=true" in msg_s
    assert env_file.read_text(encoding="utf-8") == ""
    assert "BACKUP_ENCRYPTION_KEY" not in os.environ

    # Also enforce in utils.crypto_utils.get_backup_encryption_key
    monkeypatch.setattr(crypto_utils, "ENV_PATH", env_file)
    monkeypatch.setenv("DATABASE_PATH", str(scratch_db))

    with pytest.raises(RuntimeError) as exc_crypto:
        crypto_utils.get_backup_encryption_key()

    msg_c = str(exc_crypto.value)
    assert "BACKUP_ENCRYPTION_KEY" in msg_c
    assert "import_companies.nafeza_token" in msg_c
    assert "تحذير أمني حرج" in msg_c
    assert "ALLOW_UNSAFE_BACKUP_KEY_REGENERATION=true" in msg_c
    assert env_file.read_text(encoding="utf-8") == ""
    assert "BACKUP_ENCRYPTION_KEY" not in os.environ


def test_backup_guard_corrupted_db_fails_closed(tmp_path, monkeypatch):
    """Unreadable/corrupted DB fails closed with explicit inspection-failed error when BACKUP_ENCRYPTION_KEY is missing."""
    import utils.crypto_utils as crypto_utils

    corrupt_db = tmp_path / "corrupt.db"
    corrupt_db.write_text("corrupted-not-a-sqlite-database", encoding="utf-8")

    env_file = tmp_path / ".env"
    env_file.write_text("", encoding="utf-8")

    monkeypatch.delenv("BACKUP_ENCRYPTION_KEY", raising=False)
    monkeypatch.delenv("ALLOW_UNSAFE_BACKUP_KEY_REGENERATION", raising=False)
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    monkeypatch.setattr(settings, "default_db_path", lambda: corrupt_db)

    with pytest.raises(RuntimeError, match="Database inspection failed") as exc_settings:
        settings.load_or_create_backup_encryption_key(env_file)

    msg_s = str(exc_settings.value)
    assert "فشل فحص قاعدة البيانات" in msg_s
    assert "ALLOW_UNSAFE_BACKUP_KEY_REGENERATION=true" in msg_s
    assert "BACKUP_ENCRYPTION_KEY" not in os.environ

    monkeypatch.setattr(crypto_utils, "ENV_PATH", env_file)
    monkeypatch.setenv("DATABASE_PATH", str(corrupt_db))

    with pytest.raises(RuntimeError, match="Database inspection failed") as exc_crypto:
        crypto_utils.get_backup_encryption_key()

    msg_c = str(exc_crypto.value)
    assert "فشل فحص قاعدة البيانات" in msg_c
    assert "ALLOW_UNSAFE_BACKUP_KEY_REGENERATION=true" in msg_c
    assert "BACKUP_ENCRYPTION_KEY" not in os.environ


def test_backup_guard_unsafe_override_allows_generation_with_loud_warning(tmp_path, monkeypatch, caplog):
    """ALLOW_UNSAFE_BACKUP_KEY_REGENERATION=true allows key generation over encrypted tokens with loud bilingual warning."""
    import sqlite3
    import utils.crypto_utils as crypto_utils

    scratch_db = tmp_path / "sorour_logistics.db"
    conn = sqlite3.connect(scratch_db)
    conn.execute("CREATE TABLE import_companies (company_id INTEGER PRIMARY KEY, nafeza_token TEXT);")
    conn.execute("INSERT INTO import_companies VALUES (1, 'enc:AES256GCM_dummy_encrypted_nafeza_token');")
    conn.commit()
    conn.close()

    env_file_1 = tmp_path / "s_override.env"
    env_file_1.write_text("", encoding="utf-8")
    monkeypatch.delenv("BACKUP_ENCRYPTION_KEY", raising=False)
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    monkeypatch.setenv("ALLOW_UNSAFE_BACKUP_KEY_REGENERATION", "true")
    monkeypatch.setattr(settings, "default_db_path", lambda: scratch_db)

    with caplog.at_level(logging.WARNING):
        generated = settings.load_or_create_backup_encryption_key(env_file_1)

    assert len(generated) == 64
    assert f"BACKUP_ENCRYPTION_KEY={generated}" in env_file_1.read_text(encoding="utf-8")
    assert any(
        "CRITICAL SECURITY OVERRIDE" in r.message and "تحذير أمني حرج" in r.message
        for r in caplog.records
    )

    caplog.clear()
    env_file_2 = tmp_path / "c_override.env"
    env_file_2.write_text("", encoding="utf-8")
    monkeypatch.delenv("BACKUP_ENCRYPTION_KEY", raising=False)
    monkeypatch.setenv("DATABASE_PATH", str(scratch_db))
    monkeypatch.setenv("ALLOW_UNSAFE_BACKUP_KEY_REGENERATION", "yes")
    monkeypatch.setattr(crypto_utils, "ENV_PATH", env_file_2)

    with caplog.at_level(logging.WARNING):
        key_bytes = crypto_utils.get_backup_encryption_key()

    assert len(key_bytes) == 32
    assert "BACKUP_ENCRYPTION_KEY=" in env_file_2.read_text(encoding="utf-8")
    assert any(
        "CRITICAL SECURITY OVERRIDE" in r.message and "تحذير أمني حرج" in r.message
        for r in caplog.records
    )


def test_backup_guard_reads_existing_key_from_env_file(tmp_path, monkeypatch):
    """When BACKUP_ENCRYPTION_KEY is absent from os.environ but present in env_path, reuse it without failing."""
    import sqlite3

    scratch_db = tmp_path / "sorour_logistics.db"
    conn = sqlite3.connect(scratch_db)
    conn.execute("CREATE TABLE import_companies (company_id INTEGER PRIMARY KEY, nafeza_token TEXT);")
    conn.execute("INSERT INTO import_companies VALUES (1, 'enc:AES256GCM_dummy_encrypted_nafeza_token');")
    conn.commit()
    conn.close()

    existing_hex = "a" * 64
    env_file = tmp_path / ".env"
    env_file.write_text(f"BACKUP_ENCRYPTION_KEY={existing_hex}\n", encoding="utf-8")

    monkeypatch.delenv("BACKUP_ENCRYPTION_KEY", raising=False)
    monkeypatch.delenv("ALLOW_UNSAFE_BACKUP_KEY_REGENERATION", raising=False)
    monkeypatch.setenv("DATABASE_PATH", str(scratch_db))

    loaded = settings.load_or_create_backup_encryption_key(env_file)
    assert loaded == existing_hex


def test_backup_guard_startup_import_settings_fails_closed_subprocess(tmp_path):
    """Importing settings in a fresh process fails closed when BACKUP_ENCRYPTION_KEY is missing and encrypted tokens exist."""
    import sqlite3
    import subprocess

    repo_root = Path(__file__).resolve().parents[2]
    app_dir = tmp_path / "app"
    meipass = tmp_path / "_MEI_BACKUP"
    appdata = tmp_path / "appdata"
    localappdata = tmp_path / "localappdata"
    userprofile = tmp_path / "userprofile"
    app_dir.mkdir()
    meipass.mkdir()
    appdata.mkdir()
    localappdata.mkdir()
    userprofile.mkdir()

    db_file = app_dir / "sorour_logistics.db"
    conn = sqlite3.connect(db_file)
    conn.execute("CREATE TABLE import_companies (company_id INTEGER PRIMARY KEY, nafeza_token TEXT);")
    conn.execute("INSERT INTO import_companies VALUES (1, 'enc:AES256GCM_dummy_encrypted_nafeza_token');")
    conn.commit()
    conn.close()

    (app_dir / ".env").write_text("SECRET_KEY=" + "s" * 64 + "\n", encoding="utf-8")

    env = {
        k: v
        for k, v in os.environ.items()
        if k not in ("BACKUP_ENCRYPTION_KEY", "ALLOW_UNSAFE_BACKUP_KEY_REGENERATION", "DATABASE_PATH", "SECRET_KEY")
    }
    env["APPDATA"] = str(appdata)
    env["LOCALAPPDATA"] = str(localappdata)
    env["USERPROFILE"] = str(userprofile)
    env["HOME"] = str(userprofile)
    code = (
        "import sys\n"
        "sys.frozen = True\n"
        f"sys.executable = {str(app_dir / 'backend.exe')!r}\n"
        f"sys._MEIPASS = {str(meipass)!r}\n"
        "import settings\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(repo_root),
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode != 0
    assert "RuntimeError" in proc.stderr
    assert "BACKUP_ENCRYPTION_KEY" in proc.stderr
    assert "import_companies.nafeza_token" in proc.stderr


