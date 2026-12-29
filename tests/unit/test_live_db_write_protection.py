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
# 3. Write scripts covered by refusal checks
# ---------------------------------------------------------------------------

GUARDED_WRITE_SCRIPTS = [
    ("scripts.operations.zero_all_pending_tasks_and_sync_portfolio", "sync_portfolio"),
    ("scripts.backfill_p0_data_foundations", "run_backfill"),
    ("scripts.execute_restore", "restore_requested_tables"),
    ("scripts.prepare_clean_production_database", "prepare_clean_production_db"),
    ("scripts.prepare_uat_environment", "reset_uat_database"),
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
        REPO_ROOT / "scripts" / "prepare_uat_environment.py",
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


# ---------------------------------------------------------------------------
# 5. FIX-02: chdir, relative DATABASE_PATH, and ImportError fail-closed guards
# ---------------------------------------------------------------------------


def test_guard_live_db_paths_catches_relative_database_path_across_chdir(tmp_path, monkeypatch):
    sim_root = tmp_path / "sim_root"
    sim_root.mkdir()
    custom_live = _create_sqlite_db(sim_root / "custom_rel_guard.db")
    other_default = _create_sqlite_db(tmp_path / "other_default.db")
    other_cwd = tmp_path / "elsewhere"
    other_cwd.mkdir()

    # Keep default_db_path pointing elsewhere so this test fails if _append_path_with_bases is removed.
    monkeypatch.setattr(guard, "default_db_path", lambda: other_default)
    monkeypatch.setattr(guard, "ROOT_DIR", sim_root)
    monkeypatch.setattr(guard, "_registry_app_dirs", lambda: [])
    monkeypatch.setenv("DATABASE_PATH", "custom_rel_guard.db")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.chdir(other_cwd)

    assert guard.is_live_db(custom_live) is True
    with pytest.raises(guard.UnsafeTargetError):
        guard.guard_programmatic_target(custom_live)


def test_guard_live_db_paths_catches_chdir_into_simulated_live_dir(tmp_path, monkeypatch):
    sim_root = tmp_path / "sim_live"
    other_root = tmp_path / "other_root"
    unrelated_dir = tmp_path / "unrelated"
    other_root.mkdir()
    unrelated_dir.mkdir()
    custom_live = _create_sqlite_db(sim_root / "custom_cwd_guard.db")
    unrelated_file = _create_sqlite_db(unrelated_dir / "custom_cwd_guard.db")
    other_default = _create_sqlite_db(tmp_path / "other_default.db")

    # Keep default_db_path and ROOT_DIR pointing elsewhere so resolution must come from cwd.
    monkeypatch.setattr(guard, "default_db_path", lambda: other_default)
    monkeypatch.setattr(guard, "ROOT_DIR", other_root)
    monkeypatch.setattr(guard, "_registry_app_dirs", lambda: [])
    monkeypatch.setenv("DATABASE_PATH", "./custom_cwd_guard.db")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.chdir(sim_root)

    assert guard.is_live_db(custom_live) is True
    assert guard.is_live_db(unrelated_file) is False
    with pytest.raises(guard.UnsafeTargetError):
        guard.guard_programmatic_target(custom_live)

    # Also verify assert_not_live_db_during_tests catches a relative path via cwd when BASE_DIR != cwd.
    installed_live = _create_sqlite_db(sim_root / "installed_copy.db")
    monkeypatch.setattr(db_module, "BASE_DIR", other_root)
    monkeypatch.setattr(guard, "installed_app_db_paths", lambda: [installed_live])
    monkeypatch.setenv("IMPORTFLOW_TEST_MODE", "1")
    with pytest.raises(RuntimeError, match="Refusing to access live database"):
        db_module.assert_not_live_db_during_tests("installed_copy.db")


def test_append_path_with_bases_skips_memory_and_drive_relative(tmp_path):
    base = tmp_path / "base"
    base.mkdir()
    paths = []
    guard._append_path_with_bases(paths, ":memory:", (base,))
    guard._append_path_with_bases(paths, "   ", (base,))
    guard._append_path_with_bases(paths, "C:relative_drive.db", (base,))
    assert paths == []


def test_pin_relative_sqlite_url_preserves_query_and_fragment_and_skips_memory(tmp_path):
    pinned = db_module._pin_relative_sqlite_url(
        "sqlite:///./sub/app.db?mode=rw&cache=shared#frag",
        base_dir=tmp_path,
    )
    expected_posix = (tmp_path / "sub" / "app.db").resolve().as_posix()
    assert pinned == f"sqlite:///{expected_posix}?mode=rw&cache=shared#frag"
    assert db_module._pin_relative_sqlite_url("sqlite:///:memory:", base_dir=tmp_path) == "sqlite:///:memory:"
    assert (
        db_module._pin_relative_sqlite_url("sqlite:///file:memdb1?mode=memory&cache=shared", base_dir=tmp_path)
        == "sqlite:///file:memdb1?mode=memory&cache=shared"
    )


def test_pin_relative_sqlite_url_preserves_file_prefix_and_connects_readonly(tmp_path):
    from sqlalchemy import create_engine, text

    real_db = _create_sqlite_db(tmp_path / "readonly_target.db", table="items", value="ro-ok")
    pinned = db_module._pin_relative_sqlite_url(
        "sqlite:///file:./readonly_target.db?mode=ro&uri=true",
        base_dir=tmp_path,
    )
    assert pinned == f"sqlite:///file:{real_db.resolve().as_posix()}?mode=ro&uri=true"

    ro_engine = create_engine(pinned)
    try:
        with ro_engine.connect() as conn:
            assert conn.execute(text("SELECT val FROM items")).fetchall() == [("ro-ok",)]
    finally:
        ro_engine.dispose()


def test_database_module_supports_file_mode_memory_sqlite_url(tmp_path):
    env = dict(os.environ)
    env["IMPORTFLOW_TEST_MODE"] = "1"
    env["DATABASE_URL"] = "sqlite:///file:memdb1?mode=memory&cache=shared&uri=true"
    env["PYTHONPATH"] = str(REPO_ROOT)
    env.pop("DATABASE_PATH", None)
    proc = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import database.database as d; "
                "print(d.DB_PATH); "
                "print(type(d.engine.pool).__name__)"
            ),
        ],
        cwd=str(tmp_path),
        env=env,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
    lines = proc.stdout.strip().splitlines()
    assert lines == [":memory:", "SingletonThreadPool"]


def test_assert_not_live_db_normalizes_file_uri_query_and_preserves_hash_filename(tmp_path, monkeypatch):
    canonical_live = REPO_ROOT / "sorour_logistics.db"
    monkeypatch.setenv("IMPORTFLOW_TEST_MODE", "1")
    monkeypatch.setattr(guard, "_registry_app_dirs", lambda: [])
    monkeypatch.chdir(REPO_ROOT)

    for variant in (
        f"file:{canonical_live.as_posix()}?mode=ro",
        f"{canonical_live.as_posix()}?mode=ro",
        "file:sorour_logistics.db?mode=ro",
        "sorour_logistics.db?mode=ro",
    ):
        with pytest.raises(RuntimeError, match="Refusing to access live database"):
            db_module.assert_not_live_db_during_tests(variant)

    # Literal '#' in a plain filename must remain intact (not stripped as a URI fragment).
    hash_db = tmp_path / "foo#bar.db"
    assert db_module._normalize_sqlite_target_path(str(hash_db)) == hash_db

    # _check_engine_sqlite_targets must inspect file: URI cargs even when DATABASE_URL is :memory:.
    sim_live = _create_sqlite_db(tmp_path / "sim_live" / "sorour_logistics.db")
    monkeypatch.setattr(db_module, "BASE_DIR", sim_live.parent)
    monkeypatch.setattr(db_module, "DATABASE_URL", "sqlite:///:memory:")
    monkeypatch.setattr(db_module, "_engine_sqlite_path", None)
    with pytest.raises(RuntimeError, match="Refusing to access live database"):
        db_module._check_engine_sqlite_targets((f"file:{sim_live.as_posix()}?mode=ro",))

    # Percent-encoded Windows drive colon (%3A) with leading slash must still be caught.
    sim_posix = sim_live.as_posix()
    encoded_drive = f"{sim_posix[0]}%3A{sim_posix[2:]}"
    for encoded_variant in (
        f"file:///{encoded_drive}?mode=ro",
        f"file://localhost/{encoded_drive}?mode=ro",
        f"file:/{encoded_drive}?mode=ro",
    ):
        with pytest.raises(RuntimeError, match="Refusing to access live database"):
            db_module.assert_not_live_db_during_tests(encoded_variant)
        with pytest.raises(RuntimeError, match="Refusing to access live database"):
            db_module._check_engine_sqlite_targets((encoded_variant,))


def test_import_database_module_pins_relative_database_url_against_later_chdir(tmp_path):
    work_dir = tmp_path / "url_work"
    work_dir.mkdir()
    expected = (work_dir / "pinned_url.db").resolve()
    env = dict(os.environ)
    env["IMPORTFLOW_TEST_MODE"] = "1"
    env["DATABASE_URL"] = "sqlite:///./pinned_url.db?timeout=15&cache=shared"
    env["PYTHONPATH"] = str(REPO_ROOT)
    env.pop("DATABASE_PATH", None)
    proc = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import os, database.database as d; "
                f"os.chdir({str(REPO_ROOT)!r}); "
                "print(d.DB_PATH); print(d.DATABASE_URL)"
            ),
        ],
        cwd=str(work_dir),
        env=env,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
    lines = proc.stdout.strip().splitlines()
    assert Path(lines[0]).resolve() == expected
    assert lines[1].startswith("sqlite:///")
    assert "?timeout=15&cache=shared" in lines[1]
    assert Path(lines[0]).is_absolute()


def test_database_module_handles_whitespace_and_memory_database_path(tmp_path):
    env = dict(os.environ)
    env["IMPORTFLOW_TEST_MODE"] = "1"
    env["DATABASE_PATH"] = ":memory:"
    env["PYTHONPATH"] = str(REPO_ROOT)
    env.pop("DATABASE_URL", None)
    proc = subprocess.run(
        [sys.executable, "-c", "import database.database as d; print(d.DB_PATH); print(d.DATABASE_URL)"],
        cwd=str(tmp_path),
        env=env,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
    lines = proc.stdout.strip().splitlines()
    assert lines == [":memory:", "sqlite:///:memory:"]

    ws_env = dict(env)
    ws_env["DATABASE_PATH"] = "   "
    ws_proc = subprocess.run(
        [sys.executable, "-c", "import database.database"],
        cwd=str(tmp_path),
        env=ws_env,
        capture_output=True,
        text=True,
    )
    assert ws_proc.returncode != 0
    assert "Refusing to access live database" in ws_proc.stderr


def test_do_connect_refuses_live_relative_url_before_sqlite_connect(tmp_path, monkeypatch):
    from sqlalchemy import create_engine, event

    safe_dir = tmp_path / "safe"
    safe_dir.mkdir()
    sim_live_dir = tmp_path / "sim_live"
    sim_live_dir.mkdir()
    target_file = sim_live_dir / "sorour_logistics.db"
    monkeypatch.setattr(db_module, "BASE_DIR", sim_live_dir)
    monkeypatch.setattr(guard, "_registry_app_dirs", lambda: [])
    monkeypatch.setattr(db_module, "DATABASE_URL", "sqlite:///./sorour_logistics.db")
    monkeypatch.setattr(db_module, "_engine_sqlite_path", safe_dir / "other.db")
    monkeypatch.setenv("IMPORTFLOW_TEST_MODE", "1")
    monkeypatch.chdir(sim_live_dir)

    test_engine = create_engine("sqlite:///./sorour_logistics.db")
    event.listen(test_engine, "do_connect", db_module._assert_not_live_before_connect)
    connect_calls = []
    real_connect = sqlite3.connect

    def spy_connect(*args, **kwargs):
        connect_calls.append(args)
        return real_connect(*args, **kwargs)

    monkeypatch.setattr(sqlite3, "connect", spy_connect)
    try:
        with pytest.raises(RuntimeError, match="Refusing to access live database"):
            with test_engine.connect():
                pass
    finally:
        test_engine.dispose()

    assert connect_calls == []
    assert not target_file.exists()


def test_sync_policy_import_does_not_load_database_or_fastapi(tmp_path):
    env = dict(os.environ)
    env["IMPORTFLOW_TEST_MODE"] = "1"
    env["PYTHONPATH"] = str(REPO_ROOT)
    env.pop("DATABASE_PATH", None)
    env.pop("DATABASE_URL", None)
    proc = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import sys, modules.production_sync.sync_policy as sp; "
                "assert 'database.database' not in sys.modules, 'database.database was imported'; "
                "assert 'fastapi' not in sys.modules, 'fastapi was imported'; "
                "assert len(sp.get_operational_tables()) > 0; "
                "print('LAZY_OK')"
            ),
        ],
        cwd=str(tmp_path),
        env=env,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "LAZY_OK" in proc.stdout


def test_import_database_module_refuses_relative_database_path_from_repo_root():
    env = dict(os.environ)
    env["IMPORTFLOW_TEST_MODE"] = "1"
    env["DATABASE_PATH"] = "sorour_logistics.db"
    env.pop("DATABASE_URL", None)
    proc = subprocess.run(
        [sys.executable, "-c", "import database.database"],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
    )
    assert proc.returncode != 0
    assert "Refusing to access live database" in proc.stderr


def test_import_database_module_pins_relative_database_path_against_later_chdir(tmp_path):
    work_dir = tmp_path / "isolated_work"
    work_dir.mkdir()
    expected = (work_dir / "pinned.db").resolve()
    env = dict(os.environ)
    env["IMPORTFLOW_TEST_MODE"] = "1"
    env["DATABASE_PATH"] = "pinned.db"
    env["PYTHONPATH"] = str(REPO_ROOT)
    env.pop("DATABASE_URL", None)
    proc = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import os, database.database as d; "
                f"os.chdir({str(REPO_ROOT)!r}); "
                "print(d.DB_PATH); print(d.DATABASE_URL)"
            ),
        ],
        cwd=str(work_dir),
        env=env,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
    lines = proc.stdout.strip().splitlines()
    assert Path(lines[0]).resolve() == expected
    assert "pinned.db" in lines[1]
    assert Path(lines[0]).is_absolute()


def test_assert_not_live_db_fails_closed_when_guard_import_fails(tmp_path, monkeypatch):
    scratch = tmp_path / "scratch.db"
    monkeypatch.setenv("IMPORTFLOW_TEST_MODE", "1")
    monkeypatch.setitem(sys.modules, "scripts.db_script_guard", None)
    with pytest.raises(RuntimeError, match="could not be imported"):
        db_module.assert_not_live_db_during_tests(scratch)


def test_connect_event_rechecks_cwd_for_relative_database_url(tmp_path, monkeypatch):
    safe_dir = tmp_path / "safe"
    safe_dir.mkdir()
    monkeypatch.setenv("IMPORTFLOW_TEST_MODE", "1")
    monkeypatch.setattr(db_module, "DATABASE_URL", "sqlite:///./sorour_logistics.db")
    monkeypatch.setattr(db_module, "_engine_sqlite_path", safe_dir / "other.db")
    monkeypatch.chdir(REPO_ROOT)

    with pytest.raises(RuntimeError, match="Refusing to access live database"):
        db_module._set_sqlite_pragma(None, None)


def test_assert_not_live_db_refuses_relative_path_in_simulated_base_dir(tmp_path, monkeypatch):
    sim_base = tmp_path / "sim_base"
    sim_base.mkdir()
    sim_live = _create_sqlite_db(sim_base / "sorour_logistics.db")
    monkeypatch.setattr(db_module, "BASE_DIR", sim_base)
    monkeypatch.setattr(guard, "_registry_app_dirs", lambda: [])
    monkeypatch.setenv("IMPORTFLOW_TEST_MODE", "1")
    monkeypatch.chdir(tmp_path)

    with pytest.raises(RuntimeError, match="Refusing to access live database"):
        db_module.assert_not_live_db_during_tests("sorour_logistics.db")
    with pytest.raises(RuntimeError, match="Refusing to access live database"):
        db_module.assert_not_live_db_during_tests(sim_live)


def test_frozen_discovery_never_allows_creation_at_connect_time(tmp_path, monkeypatch):
    simulated = tmp_path / "app"
    simulated.mkdir()
    target = simulated / "sorour_logistics.db"
    monkeypatch.setattr(db_module, "BASE_DIR", simulated)
    monkeypatch.setattr(db_module, "app_base_dir", lambda: simulated)
    monkeypatch.setattr(db_module, "is_frozen_build", lambda: True)
    monkeypatch.setenv("IMPORTFLOW_TEST_MODE", "1")
    db_module.assert_not_live_db_during_tests(target)  # path discovery only
    with pytest.raises(RuntimeError, match="Refusing to access live database"):
        db_module._assert_not_live_before_connect(None, None, (str(target),), {})
    assert not list(simulated.iterdir())


def test_relative_unicode_sqlite_url_opens_the_intended_file(tmp_path):
    from sqlalchemy import create_engine

    filename = "copy-\u062a\u062c\u0631\u0628\u0629.db"
    target = _create_sqlite_db(tmp_path / filename, table="items", value="ok")
    url = db_module._pin_relative_sqlite_url(f"sqlite:///./{filename}", base_dir=tmp_path)
    engine = create_engine(url)
    try:
        with engine.connect() as connection:
            assert connection.exec_driver_sql("SELECT val FROM items").scalar_one() == "ok"
    finally:
        engine.dispose()
    assert list(tmp_path.iterdir()) == [target]


def test_drive_relative_database_path_is_not_silently_ignored(monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", "C:ambiguous.db")
    with pytest.raises(guard.UnsafeTargetError, match="drive-relative DATABASE_PATH"):
        guard.live_db_paths()
