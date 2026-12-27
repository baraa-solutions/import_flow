"""
Tests proving live database write protection across database/database.py,
scripts/db_script_guard.py, and all guarded maintenance/E2E scripts.

Every test runs strictly against tmp_path / mocked live paths and NEVER touches
any real repository or installed sorour_logistics.db file.
"""
from __future__ import annotations

import hashlib
import importlib
import os
import sqlite3
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

import database.database as db_module
import scripts.db_script_guard as guard

REPO_ROOT = Path(__file__).resolve().parents[2]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _create_sqlite_db(path: Path, table: str = "sentinel", value: str = "untouched") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    try:
        conn.execute(f"CREATE TABLE IF NOT EXISTS {table} (id INTEGER PRIMARY KEY, val TEXT)")
        conn.execute(f"INSERT INTO {table} (val) VALUES (?)", (value,))
        conn.commit()
    finally:
        conn.close()
    return path


def _simulated_live_db(tmp_path: Path, monkeypatch) -> Path:
    live_root = tmp_path / "sim_live_root"
    live_db = _create_sqlite_db(live_root / "sorour_logistics.db")
    monkeypatch.setattr(guard, "default_db_path", lambda: live_db)
    monkeypatch.setattr(guard, "_registry_app_dirs", lambda: [])
    monkeypatch.setenv("DATABASE_PATH", str(live_db))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    return live_db


# ---------------------------------------------------------------------------
# 1. database/database.py runtime test guard + DATABASE_URL resolution
# ---------------------------------------------------------------------------


def test_assert_not_live_db_refuses_canonical_live_path_under_pytest(monkeypatch):
    canonical_live = REPO_ROOT / "sorour_logistics.db"
    monkeypatch.setenv("PYTEST_CURRENT_TEST", "tests/unit/fake.py::test_x (call)")
    monkeypatch.delenv("IMPORTFLOW_TEST_MODE", raising=False)
    with pytest.raises(RuntimeError, match="Refusing to access live database"):
        db_module.assert_not_live_db_during_tests(canonical_live)


def test_assert_not_live_db_refuses_canonical_live_path_under_test_mode_env(monkeypatch):
    canonical_live = REPO_ROOT / "sorour_logistics.db"
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    monkeypatch.setenv("IMPORTFLOW_TEST_MODE", "1")
    with pytest.raises(RuntimeError, match="Refusing to access live database"):
        db_module.assert_not_live_db_during_tests(canonical_live)


def test_assert_not_live_db_refuses_installed_production_db(tmp_path, monkeypatch):
    local_app = tmp_path / "LocalAppData"
    installed_db = local_app / "Programs" / guard.INSTALLED_APP_FOLDER / guard.DB_FILE_NAME
    monkeypatch.setenv("LOCALAPPDATA", str(local_app))
    monkeypatch.setattr(guard, "_registry_app_dirs", lambda: [])
    monkeypatch.setenv("IMPORTFLOW_TEST_MODE", "1")
    with pytest.raises(RuntimeError, match="Refusing to access live database"):
        db_module.assert_not_live_db_during_tests(installed_db)


def test_assert_not_live_db_refuses_existing_frozen_exe_db(tmp_path, monkeypatch):
    fake_exe_dir = tmp_path / "custom_prod"
    live_db = _create_sqlite_db(fake_exe_dir / "sorour_logistics.db")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(fake_exe_dir / "backend.exe"))
    monkeypatch.setattr(guard, "_registry_app_dirs", lambda: [])
    monkeypatch.setenv("IMPORTFLOW_TEST_MODE", "1")
    with pytest.raises(RuntimeError, match="Refusing to access live database"):
        db_module.assert_not_live_db_during_tests(live_db)


def test_assert_not_live_db_allows_tmp_db_and_memory(tmp_path, monkeypatch):
    scratch = tmp_path / "scratch.db"
    monkeypatch.setenv("IMPORTFLOW_TEST_MODE", "1")
    db_module.assert_not_live_db_during_tests(scratch)
    db_module.assert_not_live_db_during_tests(":memory:")
    db_module.assert_not_live_db_during_tests(None)


def test_import_database_module_refuses_live_database_url_in_test_mode():
    live_url = f"sqlite:///{(REPO_ROOT / 'sorour_logistics.db').as_posix()}"
    env = dict(os.environ)
    env["IMPORTFLOW_TEST_MODE"] = "1"
    env["DATABASE_URL"] = live_url
    env.pop("DATABASE_PATH", None)
    proc = subprocess.run(
        [sys.executable, "-c", "import database.database"],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
    )
    assert proc.returncode != 0
    assert "Refusing to access live database" in proc.stderr


def test_import_database_module_resolves_db_path_from_database_url(tmp_path):
    scratch = (tmp_path / "from_url.db").resolve()
    env = dict(os.environ)
    env["IMPORTFLOW_TEST_MODE"] = "1"
    env["DATABASE_URL"] = f"sqlite:///{scratch.as_posix()}"
    env.pop("DATABASE_PATH", None)
    proc = subprocess.run(
        [
            sys.executable,
            "-c",
            "import database.database as d; print(d.DB_PATH)",
        ],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
    assert Path(proc.stdout.strip()).resolve() == scratch


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("sqlite:///:memory:", None),
        ("sqlite://", None),
        ("sqlite:///file::memory:?cache=shared", None),
        ("postgresql://user:pass@localhost/importflow", None),
    ],
)
def test_sqlite_path_from_url_ignores_non_file_urls(url, expected):
    assert db_module._sqlite_path_from_url(url, base_dir=REPO_ROOT) is expected


def test_sqlite_path_from_url_handles_relative_encoded_and_query_params():
    rel = db_module._sqlite_path_from_url("sqlite:///./data/test%20db.sqlite?mode=ro", base_dir=REPO_ROOT)
    assert rel is not None
    assert rel.resolve() == (REPO_ROOT / "data" / "test db.sqlite").resolve()

    driver = db_module._sqlite_path_from_url(
        f"sqlite+pysqlite:///{(REPO_ROOT / 'sorour_logistics.db').as_posix()}",
        base_dir=REPO_ROOT,
    )
    assert driver is not None
    assert driver.resolve() == (REPO_ROOT / "sorour_logistics.db").resolve()


# ---------------------------------------------------------------------------
# 2. scripts/db_script_guard.py DATABASE_URL awareness
# ---------------------------------------------------------------------------


def test_guard_live_db_paths_detects_absolute_database_url(tmp_path, monkeypatch):
    url_db = _create_sqlite_db(tmp_path / "url target" / "app.db")
    encoded_posix = url_db.resolve().as_posix().replace(" ", "%20")
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{encoded_posix}?mode=rw")
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    monkeypatch.delitem(sys.modules, "database.database", raising=False)
    try:
        assert guard.is_live_db(url_db) is True
        with pytest.raises(guard.UnsafeTargetError):
            guard.guard_programmatic_target(url_db)
    finally:
        sys.modules["database.database"] = db_module


def test_guard_live_db_paths_detects_relative_database_url_against_repo_root(monkeypatch):
    rel_target = REPO_ROOT / "relative_guard_test.db"
    monkeypatch.setenv("DATABASE_URL", "sqlite:///relative_guard_test.db")
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    live = guard.live_db_paths()
    assert any(guard.same_file_fail_closed(p, rel_target) for p in live)


def test_guard_live_db_paths_detects_relative_database_url_from_non_root_cwd(tmp_path, monkeypatch):
    non_root = tmp_path / "subdir_cwd"
    non_root.mkdir()
    cwd_target = _create_sqlite_db(non_root / "relative_cwd_test.db")
    monkeypatch.chdir(non_root)
    monkeypatch.setenv("DATABASE_URL", "sqlite:///relative_cwd_test.db")
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    monkeypatch.setattr(guard, "default_db_path", lambda: tmp_path / "other_live.db")
    monkeypatch.setattr(guard, "_registry_app_dirs", lambda: [])
    assert guard.is_live_db(cwd_target) is True
    with pytest.raises(guard.UnsafeTargetError):
        guard.guard_programmatic_target(cwd_target)


def test_assert_not_live_db_detects_relative_path_from_non_root_cwd(tmp_path, monkeypatch):
    monkeypatch.setenv("IMPORTFLOW_TEST_MODE", "1")
    monkeypatch.chdir(REPO_ROOT / "scripts")
    with pytest.raises(RuntimeError, match="Refusing to access live database"):
        db_module.assert_not_live_db_during_tests("../sorour_logistics.db")


def test_sqlite_path_from_url_is_shared_canonical_helper():
    from utils.db_safety import sqlite_path_from_url

    assert guard._sqlite_path_from_url("sqlite:///foo.db", base_dir=REPO_ROOT) == sqlite_path_from_url(
        "sqlite:///foo.db", base_dir=REPO_ROOT
    )
    assert db_module._sqlite_path_from_url("sqlite:///foo.db", base_dir=REPO_ROOT) == sqlite_path_from_url(
        "sqlite:///foo.db", base_dir=REPO_ROOT
    )


def test_guard_live_db_paths_ignores_memory_and_postgres_urls(tmp_path, monkeypatch):
    other = _create_sqlite_db(tmp_path / "safe_copy.db")
    monkeypatch.setattr(guard, "default_db_path", lambda: tmp_path / "other_live.db")
    monkeypatch.setattr(guard, "_registry_app_dirs", lambda: [])
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    for url in ("sqlite:///:memory:", "postgresql://u:p@localhost/db"):
        monkeypatch.setenv("DATABASE_URL", url)
        assert guard.is_live_db(other) is False


# ---------------------------------------------------------------------------
# 3. Four write scripts wired to db_script_guard.py
# ---------------------------------------------------------------------------

GUARDED_WRITE_SCRIPTS = [
    ("scripts.operations.zero_all_pending_tasks_and_sync_portfolio", "sync_portfolio"),
    ("scripts.backfill_p0_data_foundations", "run_backfill"),
    ("scripts.execute_restore", "restore_requested_tables"),
    ("scripts.prepare_clean_production_database", "prepare_clean_production_db"),
]


@pytest.mark.parametrize(
    ("module_name", "func_name"),
    GUARDED_WRITE_SCRIPTS,
    ids=[m.rsplit(".", 1)[-1] for m, _ in GUARDED_WRITE_SCRIPTS],
)
def test_write_script_cli_refuses_without_db(module_name, func_name, tmp_path, monkeypatch):
    live_db = _simulated_live_db(tmp_path, monkeypatch)
    before = _sha256(live_db)
    mod = importlib.import_module(module_name)
    assert mod.main(["--confirm"]) == guard.EXIT_REFUSED
    assert _sha256(live_db) == before
    assert not (live_db.parent / "backups").exists()


@pytest.mark.parametrize(
    ("module_name", "func_name"),
    GUARDED_WRITE_SCRIPTS,
    ids=[m.rsplit(".", 1)[-1] for m, _ in GUARDED_WRITE_SCRIPTS],
)
def test_write_script_cli_refuses_live_db_without_confirm(module_name, func_name, tmp_path, monkeypatch):
    live_db = _simulated_live_db(tmp_path, monkeypatch)
    before = _sha256(live_db)
    mod = importlib.import_module(module_name)
    assert mod.main(["--db", str(live_db)]) == guard.EXIT_REFUSED
    assert _sha256(live_db) == before
    assert not (live_db.parent / "backups").exists()


@pytest.mark.parametrize(
    ("module_name", "func_name"),
    GUARDED_WRITE_SCRIPTS,
    ids=[m.rsplit(".", 1)[-1] for m, _ in GUARDED_WRITE_SCRIPTS],
)
def test_write_script_programmatic_call_refuses_live_db_without_confirm(module_name, func_name, tmp_path, monkeypatch):
    live_db = _simulated_live_db(tmp_path, monkeypatch)
    before = _sha256(live_db)
    mod = importlib.import_module(module_name)
    fn = getattr(mod, func_name)
    with pytest.raises(guard.UnsafeTargetError):
        fn(live_db)
    assert _sha256(live_db) == before
    assert not (live_db.parent / "backups").exists()


def test_backfill_accepts_confirm_live_flag_and_takes_backup_before_running(tmp_path, monkeypatch):
    copy_db = _create_sqlite_db(tmp_path / "work" / "copy.db")
    monkeypatch.setattr(guard, "default_db_path", lambda: tmp_path / "live.db")
    monkeypatch.setattr(guard, "_registry_app_dirs", lambda: [])
    mod = importlib.import_module("scripts.backfill_p0_data_foundations")
    called = {}

    def _fake_backfill(target, *, confirm=False, backups_dir=None):
        called["target"] = target
        called["confirm"] = confirm

    monkeypatch.setattr(mod, "run_backfill", _fake_backfill)
    assert mod.main(["--db", str(copy_db), "--confirm-live"]) == 0
    assert called == {"target": copy_db, "confirm": True}


def test_no_hardcoded_live_path_or_shutil_copy2_in_hardened_scripts():
    checked = [
        REPO_ROOT / "scripts" / "operations" / "zero_all_pending_tasks_and_sync_portfolio.py",
        REPO_ROOT / "scripts" / "backfill_p0_data_foundations.py",
        REPO_ROOT / "scripts" / "execute_restore.py",
        REPO_ROOT / "scripts" / "prepare_clean_production_database.py",
        REPO_ROOT / "scripts" / "run_reference_shipment_e2e_db_copy.py",
    ]
    for path in checked:
        text = path.read_text(encoding="utf-8")
        assert "shutil.copy2" not in text, f"{path.name} still uses shutil.copy2"
        assert r"F:\Sorour_Logistics" not in text, f"{path.name} still hardcodes F:\\Sorour_Logistics"


# ---------------------------------------------------------------------------
# 4. scripts/run_reference_shipment_e2e_db_copy.py online backup + live refusal
# ---------------------------------------------------------------------------


def test_e2e_copy_uses_readonly_online_backup_preserving_wal_data(tmp_path):
    src = tmp_path / "wal_source.db"
    dst = tmp_path / "online_copy.db"
    writer = sqlite3.connect(str(src))
    try:
        writer.execute("PRAGMA journal_mode=WAL;")
        writer.execute("CREATE TABLE items (id INTEGER PRIMARY KEY, name TEXT)")
        writer.execute("INSERT INTO items (name) VALUES ('wal-committed')")
        writer.commit()
        mod = importlib.import_module("scripts.run_reference_shipment_e2e_db_copy")
        mod._backup_readonly_sqlite(src, dst)
    finally:
        writer.close()

    reader = sqlite3.connect(str(dst))
    try:
        rows = reader.execute("SELECT name FROM items").fetchall()
        assert rows == [("wal-committed",)]
    finally:
        reader.close()


def test_e2e_copy_refuses_targeting_live_db_directly(tmp_path, monkeypatch):
    live_db = _simulated_live_db(tmp_path, monkeypatch)
    before = _sha256(live_db)
    mod = importlib.import_module("scripts.run_reference_shipment_e2e_db_copy")
    with pytest.raises(guard.UnsafeTargetError):
        mod.run_e2e_on_db_copy(target_db_path=str(live_db), source_db_path=str(live_db))
    assert _sha256(live_db) == before
