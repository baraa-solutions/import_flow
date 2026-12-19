"""
Unit tests for scripts/check_schema_drift.py (Schema Drift Detection & Read-Only Safety).

Verifies:
1. Missing file returns exit code 2.
2. Read-only guarantee: target database SHA-256 hash is identical before and after check.
3. Clean canonical database passes drift check (exit 0).
4. Missing table triggers drift detection (exit 1) and lists the table.
5. Missing column triggers drift detection (exit 1) and lists the column.
6. Nullability mismatch is detected and reported.
7. Ignore file with required comment exempts matching discrepancies.
8. Ignore file missing comment raises ValueError.
9. Fresh database created from models stamped at head passes strict check (exit 0).
10. Warning emitted when non-active or stale database pattern is provided.
"""
import hashlib
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest
from sqlalchemy import Column, Integer, MetaData, String, Table, create_engine

from database.migration_runner import stamp_head
from scripts.check_schema_drift import (
    DEFAULT_IGNORE_FILE,
    check_schema_drift,
    compute_file_sha256,
    load_ignore_rules,
    register_all_models,
    stale_path_pattern,
)
from utils.db_safety import default_db_path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent


def test_missing_file_returns_error(tmp_path):
    """Missing database file must raise FileNotFoundError / exit code 2."""
    missing = tmp_path / "non_existent.db"
    with pytest.raises(FileNotFoundError):
        check_schema_drift(missing)

    # Test via CLI
    res = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "check_schema_drift.py"), "--db", str(missing)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert res.returncode == 2
    assert "Database file does not exist" in res.stderr


def test_read_only_guarantee_preserves_file_hash(tmp_path):
    """
    Drift check must open SQLite in read-only mode and NEVER modify file contents.

    Hermetic test: builds a verified schema in tmp_path, computes SHA-256 before/after,
    and asserts that drift inspection leaves the file completely unaltered.
    Note: Live operational database verification is the sole responsibility of Check 4
    in the pre-deploy gate (scripts/ci/pre_deploy_gate.py), not this unit test.
    """
    target_db = tmp_path / "test_read_only.db"
    eng = create_engine(f"sqlite:///{target_db.as_posix()}")
    Base = register_all_models()
    Base.metadata.create_all(bind=eng)
    stamp_head(eng)
    eng.dispose()

    hash_before = compute_file_sha256(target_db)
    report = check_schema_drift(target_db, strict=False, ignore_file_path=DEFAULT_IGNORE_FILE)
    hash_after = compute_file_sha256(target_db)

    assert hash_before == hash_after, "Target database hash changed during drift check!"


def test_clean_active_database_has_no_drift(tmp_path):
    """
    Hermetic test verifying clean database stamped at head passes standard drift check.

    Note: Live operational database verification is the sole responsibility of Check 4
    in the pre-deploy gate (scripts/ci/pre_deploy_gate.py), not this unit test.
    """
    clean_db = tmp_path / "clean_test.db"
    eng = create_engine(f"sqlite:///{clean_db.as_posix()}")
    Base = register_all_models()
    Base.metadata.create_all(bind=eng)
    stamp_head(eng)
    eng.dispose()

    report = check_schema_drift(clean_db, strict=False, ignore_file_path=DEFAULT_IGNORE_FILE)
    assert report["has_drift"] is False
    assert len(report["diffs"]["missing_tables"]) == 0
    assert len(report["diffs"]["missing_columns"]) == 0


def test_missing_table_detection(tmp_path):
    """Dropping or omitting a model table must trigger drift detection (exit 1)."""
    Base = register_all_models()
    db_file = tmp_path / "missing_table.db"
    eng = create_engine(f"sqlite:///{db_file.as_posix()}")

    # Create all tables EXCEPT one
    sample_table = list(Base.metadata.tables.keys())[0]
    tables_to_create = [t for name, t in Base.metadata.tables.items() if name != sample_table]
    Base.metadata.create_all(bind=eng, tables=tables_to_create)
    stamp_head(eng)
    eng.dispose()

    report = check_schema_drift(db_file, strict=False)
    assert report["has_drift"] is True
    assert sample_table in report["diffs"]["missing_tables"]

    # Test CLI output and return code
    res = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "check_schema_drift.py"), "--db", str(db_file)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert res.returncode == 1
    assert "DRIFT:" in res.stdout
    assert sample_table in res.stdout


def test_missing_column_detection(tmp_path):
    """Omitting an expected column from a table must trigger drift detection."""
    Base = register_all_models()
    db_file = tmp_path / "missing_col.db"
    eng = create_engine(f"sqlite:///{db_file.as_posix()}")
    Base.metadata.create_all(bind=eng)
    stamp_head(eng)
    eng.dispose()

    # Artificially drop a column in SQLite using table recreation
    conn = sqlite3.connect(db_file)
    cur = conn.cursor()
    # Find a multi-column table (e.g. import_companies)
    cur.execute("PRAGMA table_info(import_companies)")
    cols = [r[1] for r in cur.fetchall() if r[1] != "importer_id"]
    cols_without_one = [c for c in cols if c != "notes"]

    cur.execute("CREATE TABLE import_companies_backup AS SELECT * FROM import_companies")
    cur.execute("DROP TABLE import_companies")
    cur.execute(f"CREATE TABLE import_companies (importer_id INTEGER PRIMARY KEY, {', '.join(cols_without_one)})")
    conn.commit()
    conn.close()

    report = check_schema_drift(db_file, strict=False)
    assert report["has_drift"] is True
    assert "import_companies.notes" in report["diffs"]["missing_columns"]


def test_nullability_mismatch_detection(tmp_path):
    """Model NOT NULL column defined as nullable in SQLite is detected."""
    Base = register_all_models()
    db_file = tmp_path / "nullability_test.db"
    eng = create_engine(f"sqlite:///{db_file.as_posix()}")
    Base.metadata.create_all(bind=eng)
    stamp_head(eng)
    eng.dispose()

    # Alter nullability in SQLite by recreating table with nullable column
    conn = sqlite3.connect(db_file)
    cur = conn.cursor()
    cur.execute("DROP TABLE users")
    cur.execute("""
        CREATE TABLE users (
            user_id INTEGER PRIMARY KEY,
            username VARCHAR(50) NULL,
            email VARCHAR(100) NULL,
            hashed_password VARCHAR(255) NULL
        )
    """)
    conn.commit()
    conn.close()

    report = check_schema_drift(db_file, strict=False)
    assert report["has_drift"] is True
    null_cols = [item["column"] for item in report["diffs"]["nullability_mismatches"]]
    assert "users.username" in null_cols


def test_ignore_rules_handling(tmp_path):
    """Documented differences in ignore file are respected and categorized as ignored."""
    Base = register_all_models()
    db_file = tmp_path / "ignore_test.db"
    eng = create_engine(f"sqlite:///{db_file.as_posix()}")
    sample_table = list(Base.metadata.tables.keys())[0]
    tables_to_create = [t for name, t in Base.metadata.tables.items() if name != sample_table]
    Base.metadata.create_all(bind=eng, tables=tables_to_create)
    stamp_head(eng)
    eng.dispose()

    # Create temporary ignore file
    ignore_file = tmp_path / "test_ignore.txt"
    ignore_file.write_text(
        f"missing_table:{sample_table} # Intentionally deferred table for modular isolation\n",
        encoding="utf-8",
    )

    report = check_schema_drift(db_file, strict=False, ignore_file_path=ignore_file)
    assert report["has_drift"] is False
    assert sample_table in report["ignored"]["missing_tables"]
    assert sample_table not in report["diffs"]["missing_tables"]


def test_ignore_file_missing_comment_raises(tmp_path):
    """Ignore rule without mandatory comment (# explanation) must fail with ValueError."""
    bad_ignore = tmp_path / "bad_ignore.txt"
    bad_ignore.write_text("missing_table:some_table\n", encoding="utf-8")

    with pytest.raises(ValueError, match="missing a mandatory comment"):
        load_ignore_rules(bad_ignore)


def test_fresh_database_passes_strict_check(tmp_path):
    """A fresh database stamped at Alembic head passes strict drift evaluation."""
    Base = register_all_models()
    db_file = tmp_path / "fresh_strict.db"
    eng = create_engine(f"sqlite:///{db_file.as_posix()}")
    Base.metadata.create_all(bind=eng)
    stamp_head(eng)
    eng.dispose()

    report = check_schema_drift(db_file, strict=True, ignore_file_path=DEFAULT_IGNORE_FILE)
    assert report["has_drift"] is False
    assert report["alembic_version_db"] == report["alembic_version_head"]
    assert len(report["diffs"]["missing_tables"]) == 0
    assert len(report["diffs"]["missing_columns"]) == 0
    assert len(report["diffs"]["nullability_mismatches"]) == 0


@pytest.mark.parametrize("path, expected", [
    ("sorour_logistics_UAT.db", r"\buat\b"),
    ("db_archive/current.db", r"\barchive\b"),
    ("data-backup_2026.db", r"\bbackup\b"),
    ("production/hold_device.db", None),
    ("sorour_logistics.db", None),
    ("sorour_program/sorour_logistics.db", None),
    ("F:/sorour_program/prod_data/sorour_logistics.db", None),
    ("old_backup.db", r"\bold\b"),
])
def test_stale_path_tokens_independent_of_system_temp_directory(path, expected):
    assert stale_path_pattern(Path(path)) == expected


def test_stale_warning_emitted_for_non_active_db(tmp_path):
    """Warning is attached when inspecting a non-active database or stale filename."""
    db_file = tmp_path / "sorour_logistics_uat.db"
    conn = sqlite3.connect(db_file)
    conn.execute("CREATE TABLE dummy (id INTEGER PRIMARY KEY)")
    conn.commit()
    conn.close()

    report = check_schema_drift(db_file, strict=False)
    assert any("NON-ACTIVE DATABASE" in w for w in report["warnings"])
    assert any("STALE/ARCHIVE PATTERN" in w for w in report["warnings"])


def test_cli_respects_database_path_env_when_db_flag_omitted(tmp_path):
    """CLI without --db must inspect DATABASE_PATH when set, instead of default_db_path()."""
    import json
    import os

    env_db = tmp_path / "env_active.db"
    eng = create_engine(f"sqlite:///{env_db.as_posix()}")
    Base = register_all_models()
    Base.metadata.create_all(bind=eng)
    stamp_head(eng)
    eng.dispose()

    env = dict(os.environ)
    env["DATABASE_PATH"] = str(env_db)

    res = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "check_schema_drift.py"), "--format", "json"],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert res.returncode == 0, f"stderr={res.stderr}\nstdout={res.stdout}"
    report = json.loads(res.stdout)
    assert Path(report["database_path"]).resolve() == env_db.resolve()
    assert report["is_active_database"] is True
    assert not any("NON-ACTIVE DATABASE" in w for w in report["warnings"])


def test_cli_explicit_db_overrides_database_path_env(tmp_path):
    """Explicit --db flag must take precedence over DATABASE_PATH."""
    import json
    import os

    env_db = tmp_path / "env_ignored.db"
    cli_db = tmp_path / "cli_explicit.db"
    Base = register_all_models()
    for target in (env_db, cli_db):
        eng = create_engine(f"sqlite:///{target.as_posix()}")
        Base.metadata.create_all(bind=eng)
        stamp_head(eng)
        eng.dispose()

    env = dict(os.environ)
    env["DATABASE_PATH"] = str(env_db)

    res = subprocess.run(
        [
            sys.executable,
            str(REPO_ROOT / "scripts" / "check_schema_drift.py"),
            "--db",
            str(cli_db),
            "--format",
            "json",
        ],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert res.returncode == 0, f"stderr={res.stderr}\nstdout={res.stdout}"
    report = json.loads(res.stdout)
    assert Path(report["database_path"]).resolve() == cli_db.resolve()
    assert report["is_active_database"] is False
    assert any("NON-ACTIVE DATABASE" in w for w in report["warnings"])


def test_resolve_db_path_falls_back_to_default_when_database_path_blank(tmp_path, monkeypatch):
    """Blank/whitespace DATABASE_PATH falls back to default_db_path(), preserving imports."""
    import scripts.check_schema_drift as drift_mod
    from scripts.check_schema_drift import ACTIVE_CANONICAL_DB, resolve_db_path

    fallback = tmp_path / "fallback_canonical.db"
    monkeypatch.setenv("DATABASE_PATH", "   ")
    monkeypatch.setattr(drift_mod, "default_db_path", lambda: fallback)

    assert ACTIVE_CANONICAL_DB == default_db_path().resolve()
    assert resolve_db_path() == fallback.resolve()


def test_fresh_db_from_database_models_has_no_missing_tables(tmp_path):
    """Fresh DB bootstrapped via database.models + SchemaUpgradeService must have 0 missing tables."""
    import os

    fresh_db = tmp_path / "fresh_startup.db"
    backups_dir = tmp_path / "backups"
    env = dict(os.environ)
    env["DATABASE_PATH"] = str(fresh_db)
    env["DATABASE_URL"] = f"sqlite:///{fresh_db.as_posix()}"
    env.setdefault("SECRET_KEY", "test-secret-key-for-unit-tests-only-32chars")
    env["PYTHONUTF8"] = "1"

    bootstrap_code = (
        "from pathlib import Path\n"
        "import os\n"
        "from database.database import Base, engine\n"
        "import database.models  # noqa: F401\n"
        "from database.schema_upgrade_service import SchemaUpgradeService\n"
        "res = SchemaUpgradeService.execute_safe_startup_upgrade(\n"
        "    db_path=os.environ['DATABASE_PATH'],\n"
        "    target_engine=engine,\n"
        "    metadata=Base.metadata,\n"
        f"    backups_dir=Path(r'{backups_dir}'),\n"
        ")\n"
        "assert res['status'] == 'upgraded_successfully', res\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", bootstrap_code],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert proc.returncode == 0, f"stderr={proc.stderr}\nstdout={proc.stdout}"

    report = check_schema_drift(fresh_db, strict=False, ignore_file_path=DEFAULT_IGNORE_FILE)
    assert report["diffs"]["missing_tables"] == []
    assert report["has_drift"] is False

    conn = sqlite3.connect(fresh_db)
    try:
        db_tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    finally:
        conn.close()
    assert "concurrency_conflict_logs" in db_tables
