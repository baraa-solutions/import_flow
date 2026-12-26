"""
DB safety (docs/plans/update-system-plan.md section 0), R11: in the frozen build every runtime path
(.env, version.json, DB, backups, backup encryption key) resolves next to the executable, never under
sys._MEIPASS. Generated secrets persist across restarts.

Frozen is simulated by patching sys.frozen / sys.executable (in-process) or by setting them before the
first import in a subprocess (module-level constants: settings, database, crypto_utils).
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import database.schema_upgrade_service as sus
import modules.production_sync.service as sync_service
import utils.crypto_utils as crypto_utils
from utils import db_safety

REPO_ROOT = Path(__file__).resolve().parents[2]
SECRET_ENV_KEYS = (
    "SECRET_KEY", "ADMIN_INITIAL_PASSWORD", "BACKUP_ENCRYPTION_KEY", "DATABASE_PATH", "DATABASE_URL",
    "ALLOW_DEV_AUTH_BYPASS",
)
_ORIGINAL_BACKUP_KEY = os.environ.get("BACKUP_ENCRYPTION_KEY")


@pytest.fixture(autouse=True)
def _restore_secret_env():
    """get_backup_encryption_key() writes os.environ directly; put every secret env var back so nothing
    leaks into later tests (monkeypatch.delenv on an absent key records nothing to restore)."""
    saved = {k: os.environ.get(k) for k in SECRET_ENV_KEYS}
    yield
    for key, value in saved.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value


@pytest.fixture
def frozen_app(tmp_path, monkeypatch):
    app_dir = tmp_path / "Sorour Logistics"
    meipass = tmp_path / "_MEI12345"
    appdata = tmp_path / "appdata"
    localappdata = tmp_path / "localappdata"
    userprofile = tmp_path / "userprofile"
    app_dir.mkdir()
    meipass.mkdir()
    appdata.mkdir()
    localappdata.mkdir()
    userprofile.mkdir()
    monkeypatch.setenv("APPDATA", str(appdata))
    monkeypatch.setenv("LOCALAPPDATA", str(localappdata))
    monkeypatch.setenv("USERPROFILE", str(userprofile))
    monkeypatch.setenv("HOME", str(userprofile))
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(app_dir / "backend.exe"))
    monkeypatch.setattr(sys, "_MEIPASS", str(meipass), raising=False)
    return app_dir, meipass


def test_runtime_paths_resolve_under_exe_dir(frozen_app):
    app_dir, meipass = frozen_app
    assert db_safety.is_frozen_build() is True
    assert db_safety.app_base_dir() == app_dir.resolve()
    assert db_safety.env_file_path() == db_safety.user_env_file_path()
    assert db_safety.version_file_path() == app_dir.resolve() / "version.json"
    assert db_safety.default_db_path() == app_dir.resolve() / "sorour_logistics.db"
    for p in (db_safety.env_file_path(), db_safety.version_file_path(), db_safety.default_db_path()):
        assert meipass.resolve() not in p.parents


def test_dev_paths_resolve_to_repo_root(monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)
    assert db_safety.app_base_dir() == REPO_ROOT


def test_backups_dir_is_next_to_db(tmp_path):
    assert db_safety.backups_dir_for(tmp_path / "x" / "sorour_logistics.db") == (tmp_path / "x" / "backups").resolve()


def test_schema_upgrade_reads_version_json_next_to_exe(frozen_app):
    app_dir, meipass = frozen_app
    (app_dir / "version.json").write_text(json.dumps({"version": "9.8.7"}), encoding="utf-8")
    (meipass / "version.json").write_text(json.dumps({"version": "0.0.1"}), encoding="utf-8")
    assert sus.SchemaUpgradeService._get_version_tag() == "9.8.7"


def test_production_sync_frozen_paths_use_the_live_db(frozen_app, monkeypatch):
    app_dir, _ = frozen_app
    live = app_dir / "sorour_logistics.db"
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    monkeypatch.setattr("database.database.DB_PATH", str(live))
    monkeypatch.setattr(sync_service, "DB_PATH", str(live))
    root, standalone, dev_db, prod_db, backups = sync_service._resolve_paths()
    assert root == app_dir.resolve()
    assert dev_db == prod_db == live.resolve()
    assert backups == app_dir.resolve() / "backups"


def test_production_sync_dev_paths_honour_database_path(monkeypatch, tmp_path):
    monkeypatch.delattr(sys, "frozen", raising=False)
    live = tmp_path / "custom" / "my.db"
    monkeypatch.setenv("DATABASE_PATH", str(live))
    monkeypatch.setattr(sync_service, "DB_PATH", str(live))
    _, _, dev_db, _, backups = sync_service._resolve_paths()
    assert dev_db == live.resolve()
    assert backups == (tmp_path / "custom" / "backups").resolve()


# ---------------------------------------------------------------- crypto key persistence (in-process)

def test_backup_key_is_persisted_and_reused(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    monkeypatch.setattr(crypto_utils, "ENV_PATH", env_file)
    monkeypatch.delenv("BACKUP_ENCRYPTION_KEY", raising=False)
    first = crypto_utils.get_backup_encryption_key()
    assert "BACKUP_ENCRYPTION_KEY=" in env_file.read_text(encoding="utf-8")
    monkeypatch.delenv("BACKUP_ENCRYPTION_KEY", raising=False)  # simulate a new process
    second = crypto_utils.get_backup_encryption_key()
    assert first == second
    assert env_file.read_text(encoding="utf-8").count("BACKUP_ENCRYPTION_KEY=") == 1


def test_backup_key_refused_when_it_cannot_be_persisted(tmp_path, monkeypatch):
    not_a_file = tmp_path / "env_is_a_directory"
    not_a_file.mkdir()
    monkeypatch.setattr(crypto_utils, "ENV_PATH", not_a_file)
    monkeypatch.delenv("BACKUP_ENCRYPTION_KEY", raising=False)
    with pytest.raises(RuntimeError):
        crypto_utils.get_backup_encryption_key()
    assert "BACKUP_ENCRYPTION_KEY" not in os.environ


# ---------------------------------------------------------------- module constants in a fresh "frozen" process

def _isolated_appdata(base_dir: Path) -> Path:
    appdata = base_dir / "appdata"
    localappdata = base_dir / "localappdata"
    userprofile = base_dir / "userprofile"
    for d in (appdata, localappdata, userprofile):
        d.mkdir(parents=True, exist_ok=True)
    return appdata


def _run_frozen_subprocess_raw(app_dir: Path, meipass: Path, body: str, appdata_dir: Path | None = None):
    appdata = appdata_dir or _isolated_appdata(app_dir.parent)
    localappdata = app_dir.parent / "localappdata"
    userprofile = app_dir.parent / "userprofile"
    localappdata.mkdir(parents=True, exist_ok=True)
    userprofile.mkdir(parents=True, exist_ok=True)
    env = {k: v for k, v in os.environ.items() if k not in SECRET_ENV_KEYS}
    env["PYTHONIOENCODING"] = "utf-8"
    env["APPDATA"] = str(appdata)
    env["LOCALAPPDATA"] = str(localappdata)
    env["USERPROFILE"] = str(userprofile)
    env["HOME"] = str(userprofile)
    code = (
        "import sys, json\n"
        "sys.frozen = True\n"
        f"sys.executable = {str(app_dir / 'backend.exe')!r}\n"
        f"sys._MEIPASS = {str(meipass)!r}\n"
        + body
    )
    return subprocess.run(
        [sys.executable, "-c", code], cwd=str(REPO_ROOT), env=env,
        capture_output=True, encoding="utf-8", timeout=300,
    )


def _frozen_subprocess(app_dir: Path, meipass: Path, body: str, appdata_dir: Path | None = None) -> dict:
    proc = _run_frozen_subprocess_raw(app_dir, meipass, body, appdata_dir=appdata_dir)
    assert proc.returncode == 0, proc.stderr[-3000:]
    return json.loads(proc.stdout.strip().splitlines()[-1])


SETTINGS_BODY = (
    "import settings\n"
    "print(json.dumps({'env': str(settings.ENV_PATH), 'secret': settings.SECRET_KEY,"
    " 'backup': settings.BACKUP_ENCRYPTION_KEY,"
    " 'prod': settings.IS_PRODUCTION_BUILD, 'db': settings.DATABASE_PATH}))\n"
)


def test_frozen_settings_env_lives_next_to_exe_and_secret_persists(tmp_path):
    app_dir, meipass = tmp_path / "app", tmp_path / "_MEI999"
    app_dir.mkdir()
    meipass.mkdir()
    appdata = _isolated_appdata(tmp_path)
    expected_user_env = (appdata / "SorourLogistics" / ".env").resolve()

    first = _frozen_subprocess(app_dir, meipass, SETTINGS_BODY, appdata_dir=appdata)
    second = _frozen_subprocess(app_dir, meipass, SETTINGS_BODY, appdata_dir=appdata)

    assert Path(first["env"]) == expected_user_env
    assert first["prod"] is True
    assert Path(first["db"]) == (app_dir / "sorour_logistics.db").resolve()
    assert len(first["secret"]) >= 32
    assert first["secret"] == second["secret"]  # generated once, reused after "restart"
    env_text = expected_user_env.read_text(encoding="utf-8")
    assert env_text.count("SECRET_KEY=") == 1
    assert "ALLOW_DEV_AUTH_BYPASS=false" in env_text
    assert list(meipass.iterdir()) == []


def test_frozen_settings_keeps_existing_env_values(tmp_path):
    app_dir, meipass = tmp_path / "app", tmp_path / "_MEI998"
    app_dir.mkdir()
    meipass.mkdir()
    appdata = _isolated_appdata(tmp_path)
    existing = "k" * 40
    local_env = app_dir / ".env"
    local_text = f"SECRET_KEY={existing}\nADMIN_INITIAL_PASSWORD=Xx-123456!\n"
    local_env.write_text(local_text, encoding="utf-8")

    result = _frozen_subprocess(app_dir, meipass, SETTINGS_BODY, appdata_dir=appdata)
    user_env = (appdata / "SorourLogistics" / ".env").resolve()
    assert Path(result["env"]) == user_env
    assert result["secret"] == existing
    assert local_env.read_text(encoding="utf-8") == local_text
    assert user_env.read_text(encoding="utf-8").count("SECRET_KEY=") == 1
    assert f"SECRET_KEY={existing}" in user_env.read_text(encoding="utf-8")


def test_frozen_seed_password_is_the_default_despite_a_2_1_env_line(tmp_path):
    """An old 2.1.x .env keeps its random ADMIN_INITIAL_PASSWORD: the frozen build ignores it,
    while the cleanup keeps reading the .env value."""
    app_dir, meipass = tmp_path / "app", tmp_path / "_MEI996"
    app_dir.mkdir()
    meipass.mkdir()
    (app_dir / ".env").write_text("SECRET_KEY=" + "r" * 40 + "\nADMIN_INITIAL_PASSWORD=Rnd-2.1.x-7\n", encoding="utf-8")
    body = (
        "import settings\n"
        "print(json.dumps({'seed': settings.ADMIN_INITIAL_PASSWORD, 'default': settings.DEFAULT_ADMIN_PASSWORD,"
        " 'env': settings.env_admin_initial_password(settings.ENV_PATH)}))\n"
    )
    result = _frozen_subprocess(app_dir, meipass, body)
    assert result["env"] == "Rnd-2.1.x-7"
    assert result["seed"] == result["default"] != result["env"]
    assert len(result["seed"]) >= 40
    second = _frozen_subprocess(app_dir, meipass, body)
    assert second["seed"] != result["seed"]


def test_frozen_build_ignores_dev_auth_bypass_in_env(tmp_path):
    app_dir, meipass = tmp_path / "app", tmp_path / "_MEI995"
    app_dir.mkdir()
    meipass.mkdir()
    (app_dir / ".env").write_text("SECRET_KEY=" + "q" * 40 + "\nALLOW_DEV_AUTH_BYPASS=true\n", encoding="utf-8")
    body = (
        "import settings, modules.auth.permissions as p\n"
        "print(json.dumps({'s': settings.ALLOW_DEV_AUTH_BYPASS, 'p': p.ALLOW_DEV_AUTH_BYPASS}))\n"
    )
    result = _frozen_subprocess(app_dir, meipass, body)
    assert result == {"s": False, "p": False}


def test_backup_key_env_does_not_leak_between_tests():
    # Runs after the crypto tests above in file order; the autouse fixture must have restored it.
    assert os.environ.get("BACKUP_ENCRYPTION_KEY") == _ORIGINAL_BACKUP_KEY


def test_frozen_database_path_is_next_to_exe(tmp_path):
    app_dir, meipass = tmp_path / "app", tmp_path / "_MEI997"
    app_dir.mkdir()
    meipass.mkdir()
    body = (
        "from database import database as d\n"
        "print(json.dumps({'db': d.DB_PATH}))\n"
    )
    result = _frozen_subprocess(app_dir, meipass, body)
    assert Path(result["db"]) == (app_dir / "sorour_logistics.db").resolve()
    assert not (app_dir / "sorour_logistics.db").exists()  # importing never creates the DB


def test_frozen_crypto_key_lives_next_to_exe_and_persists(tmp_path):
    app_dir, meipass = tmp_path / "app", tmp_path / "_MEI996"
    app_dir.mkdir()
    meipass.mkdir()
    appdata = _isolated_appdata(tmp_path)
    body = (
        "import utils.crypto_utils as c\n"
        "print(json.dumps({'env': str(c.ENV_PATH), 'key': c.get_backup_encryption_key().hex()}))\n"
    )
    first = _frozen_subprocess(app_dir, meipass, body, appdata_dir=appdata)
    second = _frozen_subprocess(app_dir, meipass, body, appdata_dir=appdata)
    assert Path(first["env"]) == (appdata / "SorourLogistics" / ".env").resolve()
    assert first["key"] == second["key"]
    assert list(meipass.iterdir()) == []


# ---------------------------------------------------------------- ENV-KEY-FIX rules (all isolated under tmp_path)

def test_dev_mode_never_reads_host_appdata_env(tmp_path, monkeypatch):
    appdata = _isolated_appdata(tmp_path)
    user_dir = appdata / "SorourLogistics"
    user_dir.mkdir(parents=True, exist_ok=True)
    (user_dir / ".env").write_text("SECRET_KEY=" + "z" * 64 + "\n", encoding="utf-8")
    monkeypatch.setenv("APPDATA", str(appdata))
    monkeypatch.delattr(sys, "frozen", raising=False)
    assert db_safety.env_file_path() == (REPO_ROOT / ".env")


def test_legacy_env_copied_to_appdata_preserving_all_keys_and_source(tmp_path):
    app_dir, meipass = tmp_path / "app", tmp_path / "_MEI_MIG"
    app_dir.mkdir()
    meipass.mkdir()
    appdata = _isolated_appdata(tmp_path)
    local_env = app_dir / ".env"
    sk = "a" * 64
    bk = "b" * 64
    original_text = f"SECRET_KEY={sk}\nBACKUP_ENCRYPTION_KEY={bk}\nCUSTOM_FLAG=keep_value\n"
    local_env.write_text(original_text, encoding="utf-8")

    result = _frozen_subprocess(app_dir, meipass, SETTINGS_BODY, appdata_dir=appdata)
    user_env = (appdata / "SorourLogistics" / ".env").resolve()
    assert Path(result["env"]) == user_env
    assert result["secret"] == sk
    assert result["backup"] == bk
    assert local_env.read_text(encoding="utf-8") == original_text
    assert user_env.read_text(encoding="utf-8") == original_text


def test_conflicting_secret_keys_picks_key_that_decrypts_email_settings(tmp_path):
    import base64
    import hashlib
    import sqlite3
    from cryptography.fernet import Fernet

    for winner_side in ("local", "user"):
        sub = tmp_path / f"case_{winner_side}"
        app_dir, meipass = sub / "app", sub / "_MEI_CONFLICT"
        app_dir.mkdir(parents=True)
        meipass.mkdir()
        appdata = _isolated_appdata(sub)
        user_dir = appdata / "SorourLogistics"
        user_dir.mkdir(parents=True)

        local_sk = "1" * 64
        user_sk = "2" * 64
        shared_bk = "3" * 64
        active_sk = local_sk if winner_side == "local" else user_sk

        fernet = Fernet(base64.urlsafe_b64encode(hashlib.sha256(active_sk.encode("utf-8")).digest()))
        enc_pwd = "enc:" + fernet.encrypt(b"smtp-pass-123").decode("utf-8")

        db_path = app_dir / "sorour_logistics.db"
        conn = sqlite3.connect(db_path)
        conn.execute("CREATE TABLE email_settings (settings_id INTEGER PRIMARY KEY, password TEXT);")
        conn.execute("INSERT INTO email_settings VALUES (1, ?);", (enc_pwd,))
        conn.commit()
        conn.close()

        local_text = f"SECRET_KEY={local_sk}\nBACKUP_ENCRYPTION_KEY={shared_bk}\n"
        user_text = f"SECRET_KEY={user_sk}\nBACKUP_ENCRYPTION_KEY={shared_bk}\n"
        (app_dir / ".env").write_text(local_text, encoding="utf-8")
        (user_dir / ".env").write_text(user_text, encoding="utf-8")

        result = _frozen_subprocess(app_dir, meipass, SETTINGS_BODY, appdata_dir=appdata)
        assert result["secret"] == active_sk
        assert (app_dir / ".env").read_text(encoding="utf-8") == local_text
        assert (user_dir / ".env").read_text(encoding="utf-8") == user_text


@pytest.mark.parametrize("key_name", ["SECRET_KEY", "BACKUP_ENCRYPTION_KEY"])
@pytest.mark.parametrize("evidence", ["empty", "split", "unreadable"])
def test_unresolved_upgrade_conflict_explains_recovery_without_exposing_keys(tmp_path, key_name, evidence):
    import sqlite3
    from contextlib import closing

    app_dir, meipass = tmp_path / "app", tmp_path / "_MEI_CONFLICT"
    app_dir.mkdir()
    meipass.mkdir()
    appdata = _isolated_appdata(tmp_path)
    user_dir = appdata / "SorourLogistics"
    user_dir.mkdir()
    candidates = ("1" * 64, "2" * 64)
    shared = "3" * 64
    originals = {}
    for directory, value in zip((app_dir, user_dir), candidates, strict=True):
        values = {"SECRET_KEY": shared, "BACKUP_ENCRYPTION_KEY": shared}
        values[key_name] = value
        path = directory / ".env"
        originals[path] = "".join(f"{name}={secret}\n" for name, secret in values.items()).encode()
        path.write_bytes(originals[path])

    database = app_dir / "sorour_logistics.db"
    if evidence == "unreadable":
        database.write_bytes(b"invalid sqlite database" * 16)
    else:
        with closing(sqlite3.connect(database)) as connection, connection:
            connection.execute("CREATE TABLE email_settings (password TEXT)")
            connection.execute("CREATE TABLE import_companies (nafeza_token TEXT)")
            if evidence == "split":
                for value in candidates:
                    if key_name == "SECRET_KEY":
                        from settings import _fernet_for_secret

                        encrypted = "enc:" + _fernet_for_secret(value).encrypt(b"fixture").decode()
                        connection.execute("INSERT INTO email_settings VALUES (?)", (encrypted,))
                    else:
                        encrypted = crypto_utils.encrypt_secret_text("fixture", key=bytes.fromhex(value))
                        connection.execute("INSERT INTO import_companies VALUES (?)", (encrypted,))

    proc = _run_frozen_subprocess_raw(app_dir, meipass, "import settings\n", appdata_dir=appdata)
    assert proc.returncode != 0
    assert key_name in proc.stderr
    assert "verify the pre-upgrade key" in proc.stderr
    assert "لا تنشئ مفتاحًا بديلًا" in proc.stderr
    for path, original in originals.items():
        assert str(path) in proc.stderr
        assert path.read_bytes() == original
    for value in (*candidates, shared):
        assert value not in proc.stdout + proc.stderr


def test_identical_keys_in_both_env_files_succeeds_without_conflict(tmp_path):
    """Two .env files with identical SECRET_KEY and BACKUP_ENCRYPTION_KEY start cleanly untouched."""
    app_dir, meipass = tmp_path / "app", tmp_path / "_MEI_SAME"
    app_dir.mkdir()
    meipass.mkdir()
    appdata = _isolated_appdata(tmp_path)
    user_dir = appdata / "SorourLogistics"
    user_dir.mkdir()

    shared_secret = "a" * 64
    shared_backup = "b" * 64
    env_bytes = f"SECRET_KEY={shared_secret}\nBACKUP_ENCRYPTION_KEY={shared_backup}\n".encode("utf-8")
    local_env = app_dir / ".env"
    user_env = user_dir / ".env"
    local_env.write_bytes(env_bytes)
    user_env.write_bytes(env_bytes)

    body = (
        "import json, settings\n"
        "print(json.dumps({'secret': settings.SECRET_KEY, 'backup': settings.BACKUP_ENCRYPTION_KEY}))\n"
    )
    proc = _run_frozen_subprocess_raw(app_dir, meipass, body, appdata_dir=appdata)
    assert proc.returncode == 0, proc.stderr
    assert "CRITICAL SECURITY" not in proc.stderr
    import json
    payload = json.loads(proc.stdout.strip().splitlines()[-1])
    assert payload["secret"] == shared_secret
    assert payload["backup"] == shared_backup
    assert local_env.read_bytes() == env_bytes
    assert user_env.read_bytes() == env_bytes


def test_load_or_create_secret_key_fails_closed_when_db_path_is_directory(tmp_path, monkeypatch):
    """settings.load_or_create_secret_key must fail closed when active DATABASE_PATH is a directory."""
    import settings

    db_dir = tmp_path / "fake_db_dir"
    db_dir.mkdir()
    env_file = tmp_path / ".env"
    env_file.write_text("", encoding="utf-8")
    monkeypatch.delenv("SECRET_KEY", raising=False)
    monkeypatch.delenv("ALLOW_UNSAFE_SECRET_KEY_REGENERATION", raising=False)
    monkeypatch.setenv("DATABASE_PATH", str(db_dir))

    with pytest.raises(RuntimeError) as exc_info:
        settings.load_or_create_secret_key(env_file)

    assert "SECRET_KEY" in str(exc_info.value)
    assert env_file.read_text(encoding="utf-8") == ""


def test_conflicting_secret_keys_refuses_when_unresolvable_keeping_both_files(tmp_path):
    import sqlite3

    for mode in ("no_encrypted_rows", "neither_decrypts"):
        sub = tmp_path / mode
        app_dir, meipass = sub / "app", sub / "_MEI_UNRES"
        app_dir.mkdir(parents=True)
        meipass.mkdir()
        appdata = _isolated_appdata(sub)
        user_dir = appdata / "SorourLogistics"
        user_dir.mkdir(parents=True)

        if mode == "neither_decrypts":
            db_path = app_dir / "sorour_logistics.db"
            conn = sqlite3.connect(db_path)
            conn.execute("CREATE TABLE email_settings (settings_id INTEGER PRIMARY KEY, password TEXT);")
            conn.execute("INSERT INTO email_settings VALUES (1, 'enc:not-decryptable-by-either');")
            conn.commit()
            conn.close()

        local_text = f"SECRET_KEY={'a' * 64}\nBACKUP_ENCRYPTION_KEY={'c' * 64}\n"
        user_text = f"SECRET_KEY={'b' * 64}\nBACKUP_ENCRYPTION_KEY={'c' * 64}\n"
        (app_dir / ".env").write_text(local_text, encoding="utf-8")
        (user_dir / ".env").write_text(user_text, encoding="utf-8")

        proc = _run_frozen_subprocess_raw(app_dir, meipass, "import settings\n", appdata_dir=appdata)
        assert proc.returncode != 0
        assert "SECRET_KEY" in proc.stderr
        assert (app_dir / ".env").read_text(encoding="utf-8") == local_text
        assert (user_dir / ".env").read_text(encoding="utf-8") == user_text


def test_conflicting_backup_keys_resolved_by_nafeza_token_and_by_encrypted_backup(tmp_path):
    import sqlite3

    # Case 1: DB encrypted nafeza_token identifies user_bk as active key
    sub1 = tmp_path / "token_case"
    app1, mei1 = sub1 / "app", sub1 / "_MEI_BK1"
    app1.mkdir(parents=True)
    mei1.mkdir()
    appd1 = _isolated_appdata(sub1)
    user_dir1 = appd1 / "SorourLogistics"
    user_dir1.mkdir(parents=True)
    wrong_bk, valid_bk = "4" * 64, "5" * 64
    token_enc = crypto_utils.encrypt_secret_text("nafeza-secret", key=bytes.fromhex(valid_bk))

    conn = sqlite3.connect(app1 / "sorour_logistics.db")
    conn.execute("CREATE TABLE import_companies (company_id INTEGER PRIMARY KEY, nafeza_token TEXT);")
    conn.execute("INSERT INTO import_companies VALUES (1, ?);", (token_enc,))
    conn.commit()
    conn.close()

    local1 = f"SECRET_KEY={'s' * 64}\nBACKUP_ENCRYPTION_KEY={wrong_bk}\n"
    user1 = f"SECRET_KEY={'s' * 64}\nBACKUP_ENCRYPTION_KEY={valid_bk}\n"
    (app1 / ".env").write_text(local1, encoding="utf-8")
    (user_dir1 / ".env").write_text(user1, encoding="utf-8")

    res1 = _frozen_subprocess(app1, mei1, SETTINGS_BODY, appdata_dir=appd1)
    assert res1["backup"] == valid_bk
    crypto_res1 = _frozen_subprocess(
        app1, mei1, "import utils.crypto_utils as c; print(json.dumps({'k': c.get_backup_encryption_key().hex()}))\n",
        appdata_dir=appd1,
    )
    assert crypto_res1["k"] == valid_bk
    assert (app1 / ".env").read_text(encoding="utf-8") == local1
    assert (user_dir1 / ".env").read_text(encoding="utf-8") == user1

    # Case 2: Encrypted backup file (SL_AESGCM_V1) identifies local_bk when DB has no encrypted rows
    sub2 = tmp_path / "backup_file_case"
    app2, mei2 = sub2 / "app", sub2 / "_MEI_BK2"
    app2.mkdir(parents=True)
    mei2.mkdir()
    appd2 = _isolated_appdata(sub2)
    user_dir2 = appd2 / "SorourLogistics"
    user_dir2.mkdir(parents=True)
    plain_bak = sub2 / "plain.db"
    plain_bak.write_bytes(b"SQLite-sample-payload")
    (app2 / "backups").mkdir()
    enc_bak = app2 / "backups" / "daily_backup_20261214.db.enc"
    crypto_utils.encrypt_backup_file(plain_bak, enc_bak, key=bytes.fromhex(valid_bk))

    local2 = f"SECRET_KEY={'s' * 64}\nBACKUP_ENCRYPTION_KEY={valid_bk}\n"
    user2 = f"SECRET_KEY={'s' * 64}\nBACKUP_ENCRYPTION_KEY={wrong_bk}\n"
    (app2 / ".env").write_text(local2, encoding="utf-8")
    (user_dir2 / ".env").write_text(user2, encoding="utf-8")

    res2 = _frozen_subprocess(app2, mei2, SETTINGS_BODY, appdata_dir=appd2)
    assert res2["backup"] == valid_bk
    crypto_res2 = _frozen_subprocess(
        app2, mei2, "import utils.crypto_utils as c; print(json.dumps({'k': c.get_backup_encryption_key().hex()}))\n",
        appdata_dir=appd2,
    )
    assert crypto_res2["k"] == valid_bk
    assert (app2 / ".env").read_text(encoding="utf-8") == local2
    assert (user_dir2 / ".env").read_text(encoding="utf-8") == user2


def test_conflicting_backup_keys_refuses_when_unresolvable_keeping_both_files(tmp_path):
    app_dir, meipass = tmp_path / "app", tmp_path / "_MEI_BK_ERR"
    app_dir.mkdir()
    meipass.mkdir()
    appdata = _isolated_appdata(tmp_path)
    user_dir = appdata / "SorourLogistics"
    user_dir.mkdir()

    local_text = f"SECRET_KEY={'s' * 64}\nBACKUP_ENCRYPTION_KEY={'6' * 64}\n"
    user_text = f"SECRET_KEY={'s' * 64}\nBACKUP_ENCRYPTION_KEY={'7' * 64}\n"
    (app_dir / ".env").write_text(local_text, encoding="utf-8")
    (user_dir / ".env").write_text(user_text, encoding="utf-8")

    proc_settings = _run_frozen_subprocess_raw(app_dir, meipass, "import settings\n", appdata_dir=appdata)
    assert proc_settings.returncode != 0
    assert "BACKUP_ENCRYPTION_KEY" in proc_settings.stderr

    proc_crypto = _run_frozen_subprocess_raw(
        app_dir, meipass, "import utils.crypto_utils as c; c.get_backup_encryption_key()\n", appdata_dir=appdata
    )
    assert proc_crypto.returncode != 0
    assert "BACKUP_ENCRYPTION_KEY" in proc_crypto.stderr

    assert (app_dir / ".env").read_text(encoding="utf-8") == local_text
    assert (user_dir / ".env").read_text(encoding="utf-8") == user_text


def test_no_new_backup_key_generated_when_encrypted_backup_exists(tmp_path, monkeypatch):
    app_dir, meipass = tmp_path / "app", tmp_path / "_MEI_NO_GEN"
    app_dir.mkdir()
    meipass.mkdir()
    appdata = _isolated_appdata(tmp_path)
    user_dir = appdata / "SorourLogistics"
    user_dir.mkdir()

    plain_bak = tmp_path / "seed.db"
    plain_bak.write_bytes(b"backup-contents")
    (app_dir / "backups").mkdir()
    enc_bak = app_dir / "backups" / "daily_backup_20261214.db.enc"
    crypto_utils.encrypt_backup_file(plain_bak, enc_bak, key=bytes.fromhex("8" * 64))

    proc = _run_frozen_subprocess_raw(app_dir, meipass, "import settings\n", appdata_dir=appdata)
    assert proc.returncode != 0
    assert "BACKUP_ENCRYPTION_KEY" in proc.stderr
    assert not (user_dir / ".env").exists()

    env_file = tmp_path / "isolated.env"
    env_file.write_text("", encoding="utf-8")
    monkeypatch.setattr(crypto_utils, "ENV_PATH", env_file)
    monkeypatch.setenv("DATABASE_PATH", str(app_dir / "sorour_logistics.db"))
    monkeypatch.delenv("BACKUP_ENCRYPTION_KEY", raising=False)
    monkeypatch.delenv("ALLOW_UNSAFE_BACKUP_KEY_REGENERATION", raising=False)
    with pytest.raises(RuntimeError, match="Encrypted backup"):
        crypto_utils.get_backup_encryption_key()
    assert env_file.read_text(encoding="utf-8") == ""
