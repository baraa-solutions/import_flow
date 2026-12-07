"""
Unit, Negative, and Meta-Verification Tests for Pre-Deploy Gate (scripts/ci/pre_deploy_gate.py).
Enforces Zero-Tolerance (R-04, R-05, R-06): Statuses are PASS or FAIL only.
No waivers, no skips, no downgrade of findings.
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from scripts.ci.gate_checks.base import CheckResult, GateUsageError, Status
from scripts.ci.pre_deploy_gate import (
    PreDeployGate,
    format_table,
    main,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def temp_project():
    """Isolated temporary project environment under %TEMP% for negative and unit tests."""
    with tempfile.TemporaryDirectory(prefix="test_gate_proj_") as tmp_dir:
        root = Path(tmp_dir)
        # Create minimal required structure
        (root / "modules" / "auth").mkdir(parents=True)
        (root / "modules" / "app_update").mkdir(parents=True)
        (root / "database").mkdir(parents=True)
        (root / "utils").mkdir(parents=True)
        (root / "scripts" / "ci").mkdir(parents=True)
        (root / "installer").mkdir(parents=True)
        (root / "frontend" / "lib").mkdir(parents=True)
        (root / "frontend" / "test").mkdir(parents=True)
        (root / "frontend" / ".dart_tool").mkdir(parents=True)
        (root / "alembic" / "versions").mkdir(parents=True)
        (root / "dist" / "Sorour_Logistics_Standalone").mkdir(parents=True)

        # Baseline safe files
        (root / ".env.example").write_text("SECRET_KEY=dummy\nDATABASE_PATH=dummy.db\n", encoding="utf-8")
        (root / "settings.py").write_text(
            'import os\n'
            'DEBUG = os.getenv("DEBUG", "false").lower() in ("true", "1")\n'
            'ALLOW_DEV_AUTH_BYPASS = False\n'
            'ENABLE_API_DOCS = os.getenv("ENABLE_API_DOCS", "false").lower() in ("true", "1")\n'
            'JWT_ACCESS_TOKEN_EXPIRE_SECONDS = int(os.getenv("JWT_ACCESS_TOKEN_EXPIRE_SECONDS", "5400"))\n'
            'TRUSTED_PROXY_IPS = ["127.0.0.1"]\n',
            encoding="utf-8",
        )
        (root / "main.py").write_text(
            'import uvicorn\n'
            'from fastapi import FastAPI\n'
            'app = FastAPI()\n'
            '@app.get("/health")\n'
            'def health(): return {"status": "ok"}\n'
            'if __name__ == "__main__":\n'
            '    uvicorn.run("main:app", host="127.0.0.1", port=8000)\n',
            encoding="utf-8",
        )
        (root / "requirements.txt").write_text("fastapi==0.115.0\npyjwt==2.15.1\nsqlalchemy==2.0.36\n", encoding="utf-8")
        (root / ".pip-audit-exceptions.json").write_text('{"exceptions": []}\n', encoding="utf-8")
        (root / "modules" / "auth" / "security.py").write_text(
            'import jwt\ndef create_token(payload): return jwt.encode(payload, "secret", algorithm="HS256")\n'
            'def decode_access_token(token): return jwt.decode(token, "secret", algorithms=["HS256"])\n',
            encoding="utf-8",
        )
        (root / "modules" / "app_update" / "service.py").write_text(
            '# R5 gate: _take_pre_update_backup\n'
            'def _take_pre_update_backup():\n'
            '    sqlite_online_backup("src", "dst")\n'
            'def restore():\n'
            '    return RollbackResponse()\n',
            encoding="utf-8",
        )
        (root / "alembic.ini").write_text("[alembic]\nscript_location = alembic\n", encoding="utf-8")
        (root / "alembic" / "versions" / "31d07e809725_base.py").write_text(
            'revision = "31d07e809725"\ndown_revision = None\n'
            'def upgrade(): pass\ndef downgrade(): pass\n',
            encoding="utf-8",
        )
        (root / "alembic" / "versions" / "c1a2b3d4e5f6_create_refresh_tokens_table.py").write_text(
            'revision = "c1a2b3d4e5f6"\ndown_revision = "31d07e809725"\n'
            'def upgrade(): pass\ndef downgrade():\n    op.drop_table("refresh_tokens")\n',
            encoding="utf-8",
        )
        (root / "installer" / "importflow_setup.iss").write_text(
            '[Setup]\nAppName=ImportFlow\n; pre_install_ backup hook verified\n',
            encoding="utf-8",
        )
        (root / "frontend" / "test" / "enum_codes_parity_test.dart").write_text("// test\n", encoding="utf-8")
        (root / "frontend" / "test" / "system_message_catalog_parity_test.dart").write_text("// test\n", encoding="utf-8")
        (root / "frontend" / "lib" / "main.dart").write_text('void main() { runApp(const ProviderScope(child: MyApp())); }\n', encoding="utf-8")
        (root / "frontend" / ".dart_tool" / "package_config.json").write_text('{"configVersion": 2}\n', encoding="utf-8")

        # Fake release binary in dist
        (root / "dist" / "Sorour_Logistics_Standalone" / "frontend.exe").write_bytes(b"MZ" + b"\x00" * 150000)

        yield root


# ──────────────────────────────────────────────────────────────────────────────
# META-TESTS: Zero-Tolerance Model & Invariants
# ──────────────────────────────────────────────────────────────────────────────

def test_meta_status_model_has_only_pass_and_fail():
    """Invariant: The status model must contain ONLY PASS and FAIL. No WARN, SKIP, N/A, WAIVED."""
    allowed_statuses = {"PASS", "FAIL"}
    actual_statuses = {s.value for s in Status}
    assert actual_statuses == allowed_statuses, f"Status enum must strictly be {allowed_statuses}, found {actual_statuses}"


def test_meta_no_waiver_or_skip_path(temp_project):
    """Invariant: The CLI and PreDeployGate must reject any attempt to skip or waive checks."""
    # Instantiation with skipped_items must raise GateUsageError
    with pytest.raises(GateUsageError):
        PreDeployGate(temp_project, target="backend", skipped_items={"1_ENV_VARS": "reason"})

    # CLI with --skip or --reason must exit non-zero (exit code 2)
    exit_code = main(["--target", "backend", "--skip", "1_ENV_VARS"])
    assert exit_code == 2


def test_meta_exit_code_zero_iff_all_pass(temp_project):
    """Invariant: Gate returns exit code 0 iff all checks PASS, and 1 if any check FAILS."""
    with patch.object(PreDeployGate, "run_all") as mock_run_all:
        # All PASS
        mock_run_all.return_value = [
            CheckResult(f"ITEM_{i}", "backend", f"Check {i}", Status.PASS, "OK", "evidence")
            for i in range(10)
        ]
        assert main(["--target", "backend"]) == 0

        # One FAIL
        mock_run_all.return_value = [
            CheckResult(f"ITEM_{i}", "backend", f"Check {i}", Status.PASS if i != 5 else Status.FAIL, "Detail", "evidence")
            for i in range(10)
        ]
        assert main(["--target", "backend"]) == 1


# ──────────────────────────────────────────────────────────────────────────────
# 1. Target Validation & CLI
# ──────────────────────────────────────────────────────────────────────────────

def test_target_validation_mandatory(temp_project):
    with pytest.raises(GateUsageError):
        PreDeployGate(temp_project, target="invalid_target")


def test_cli_requires_target():
    with pytest.raises(SystemExit) as exc_info:
        main([])
    assert exc_info.value.code == 2


# ──────────────────────────────────────────────────────────────────────────────
# 2. ENV VARS Check (Positive & Negative)
# ──────────────────────────────────────────────────────────────────────────────

def test_env_vars_clean(temp_project):
    gate = PreDeployGate(temp_project, target="backend")
    res = gate.check_env_vars()
    assert res.status == Status.PASS
    assert ".env untracked" in res.evidence


def test_env_vars_fails_on_missing_example(temp_project):
    (temp_project / ".env.example").unlink()
    gate = PreDeployGate(temp_project, target="backend")
    res = gate.check_env_vars()
    assert res.status == Status.FAIL
    assert ".env.example is missing" in res.details


def test_env_vars_fails_on_hardcoded_dev_bypass(temp_project):
    (temp_project / "settings.py").write_text('ALLOW_DEV_AUTH_BYPASS = True\n', encoding="utf-8")
    gate = PreDeployGate(temp_project, target="backend")
    res = gate.check_env_vars()
    assert res.status == Status.FAIL
    assert "ALLOW_DEV_AUTH_BYPASS is hardcoded to True" in res.details


def test_client_env_vars_fails_if_dist_contains_env(temp_project):
    (temp_project / "dist" / "Sorour_Logistics_Standalone" / ".env").write_text("SECRET=123", encoding="utf-8")
    gate = PreDeployGate(temp_project, target="client")
    res = gate.check_env_vars()
    assert res.status == Status.FAIL
    assert "forbidden environment file" in res.details


# ──────────────────────────────────────────────────────────────────────────────
# 3. SECRETS Check (Zero-Tolerance gitleaks & Negative)
# ──────────────────────────────────────────────────────────────────────────────

def _make_fake_gitleaks(path: Path, content: bytes = b"valid gitleaks binary") -> str:
    import hashlib
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return hashlib.sha256(content).hexdigest().lower()


def _gitleaks_runner(version_out: str = "8.18.4", detect_rc: int = 0, detect_stdout: str = "No leaks found"):
    def _runner(cmd, **kwargs):
        if len(cmd) >= 2 and cmd[1] == "version":
            return MagicMock(returncode=0, stdout=version_out, stderr="")
        return MagicMock(returncode=detect_rc, stdout=detect_stdout, stderr="")
    return _runner


def test_secrets_fails_without_gitleaks(temp_project, tmp_path, monkeypatch):
    """Under Zero-Tolerance, missing gitleaks binary across all 4 sources must FAIL with install instruction."""
    monkeypatch.delenv("GITLEAKS_PATH", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "empty_localappdata"))
    gate = PreDeployGate(temp_project, target="backend")
    with patch("shutil.which", return_value=None):
        res = gate.check_secrets()
        assert res.status == Status.FAIL
        assert "Valid gitleaks v8.18.4 binary not found" in res.details
        assert "sorour_gate_tools" in res.details
        assert "One-time install" in res.details


def test_secrets_passes_when_gitleaks_clean(temp_project, tmp_path, monkeypatch):
    monkeypatch.delenv("GITLEAKS_PATH", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "empty_localappdata"))
    path_bin = tmp_path / "path_bin" / "gitleaks.exe"
    valid_sha = _make_fake_gitleaks(path_bin, b"path valid binary")
    gate = PreDeployGate(temp_project, target="backend")
    with patch("shutil.which", return_value=str(path_bin)), \
         patch.dict("scripts.ci.gate_checks.secrets.GITLEAKS_BINARY_SHA256", {"windows_x64": valid_sha}), \
         patch.object(gate, "runner", side_effect=_gitleaks_runner("v8.18.4", 0, "No leaks found")):
        res = gate.check_secrets()
        assert res.status == Status.PASS
        assert "0 leaks" in res.details
        assert "via PATH" in res.details


def test_secrets_fails_on_exposed_secret(temp_project, tmp_path, monkeypatch):
    monkeypatch.delenv("GITLEAKS_PATH", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "empty_localappdata"))
    secret_file = temp_project / "modules" / "leaked.py"
    fake_key = "abcdef" + "123456789012345678901234"
    secret_file.write_text(f'api_key = "{fake_key}"\n', encoding="utf-8")  # guardrails: allow-secret
    path_bin = tmp_path / "path_bin" / "gitleaks.exe"
    valid_sha = _make_fake_gitleaks(path_bin, b"path valid binary")
    gate = PreDeployGate(temp_project, target="backend")
    with patch("shutil.which", return_value=str(path_bin)), \
         patch.dict("scripts.ci.gate_checks.secrets.GITLEAKS_BINARY_SHA256", {"windows_x64": valid_sha}), \
         patch.object(gate, "runner", side_effect=_gitleaks_runner("8.18.4", 1, "leaks found")):
        res = gate.check_secrets()
        assert res.status == Status.FAIL
        assert "gitleaks detected potential secret leaks" in res.details


def test_gitleaks_toml_has_no_allowlist(temp_project):
    """Zero-tolerance: .gitleaks.toml must contain NO [allowlist] section hiding findings."""
    gitleaks_toml = REPO_ROOT / ".gitleaks.toml"
    assert gitleaks_toml.exists(), ".gitleaks.toml must exist in repo root"
    content = gitleaks_toml.read_text(encoding="utf-8")
    assert "[allowlist]" not in content, ".gitleaks.toml must contain NO [allowlist] section (zero-tolerance: no waivers/allowlists)"


def test_secrets_fails_on_corrupted_tools_gitleaks_sha(temp_project, tmp_path, monkeypatch):
    """If tools/gitleaks/gitleaks.exe exists but SHA does not match pinned, FAIL and record reason."""
    monkeypatch.delenv("GITLEAKS_PATH", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "empty_localappdata"))
    tools_bin = temp_project / "tools" / "gitleaks" / "gitleaks.exe"
    tools_bin.parent.mkdir(parents=True, exist_ok=True)
    tools_bin.write_bytes(b"corrupted binary content")
    gate = PreDeployGate(temp_project, target="backend")
    with patch("shutil.which", return_value=None):
        res = gate.check_secrets()
        assert res.status == Status.FAIL
        assert "SHA-256 mismatch" in res.details


def test_secrets_passes_with_pinned_tools_gitleaks(temp_project, tmp_path, monkeypatch):
    """If tools/gitleaks/gitleaks.exe has matching SHA and v8.18.4 version, it executes and passes."""
    monkeypatch.delenv("GITLEAKS_PATH", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "empty_localappdata"))
    tools_bin = temp_project / "tools" / "gitleaks" / "gitleaks.exe"
    valid_sha = _make_fake_gitleaks(tools_bin, b"valid gitleaks binary")

    gate = PreDeployGate(temp_project, target="backend")
    with patch("shutil.which", return_value=None), \
         patch.dict("scripts.ci.gate_checks.secrets.GITLEAKS_BINARY_SHA256", {"windows_x64": valid_sha}), \
         patch.object(gate, "runner", side_effect=_gitleaks_runner("8.18.4", 0, "No leaks found")):
        res = gate.check_secrets()
        assert res.status == Status.PASS
        assert "0 leaks" in res.details
        assert "via tools/gitleaks" in res.details


# ──────────────────────────────────────────────────────────────────────────────
# 4. DEBUG MODE Check (Positive & Negative)
# ──────────────────────────────────────────────────────────────────────────────

def test_debug_mode_clean(temp_project):
    gate = PreDeployGate(temp_project, target="backend")
    res = gate.check_debug_mode()
    assert res.status == Status.PASS


def test_debug_mode_fails_on_debug_true(temp_project):
    (temp_project / "settings.py").write_text(
        'DEBUG = os.getenv("DEBUG", "true").lower() in ("true", "1")\n',
        encoding="utf-8",
    )
    gate = PreDeployGate(temp_project, target="backend")
    res = gate.check_debug_mode()
    assert res.status == Status.FAIL
    assert "DEBUG mode defaults to enabled" in res.details


def test_client_debug_mode_fails_when_artifact_missing(temp_project):
    # Remove release exe
    (temp_project / "dist" / "Sorour_Logistics_Standalone" / "frontend.exe").unlink()
    gate = PreDeployGate(temp_project, target="client")
    res = gate.check_debug_mode()
    assert res.status == Status.FAIL
    assert "build not available" in res.details


# ──────────────────────────────────────────────────────────────────────────────
# 5. MIGRATIONS Check (Single head & Stale exception verification)
# ──────────────────────────────────────────────────────────────────────────────

def test_migrations_fails_when_applied_with_stale_exception(temp_project):
    ignore_file = temp_project / "scripts" / "schema_drift_ignore.txt"
    ignore_file.write_text("missing_table:refresh_tokens # stale\n", encoding="utf-8")

    fake_db = temp_project / "fake_applied.db"
    import sqlite3
    conn = sqlite3.connect(fake_db)
    conn.execute("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)")
    conn.execute("INSERT INTO alembic_version VALUES ('c1a2b3d4e5f6')")
    conn.execute("CREATE TABLE refresh_tokens (id INT)")
    conn.commit()
    conn.close()

    gate = PreDeployGate(temp_project, target="backend")
    with patch("scripts.ci.gate_checks.backend_checks.alembic_heads", return_value=["c1a2b3d4e5f6"]), \
         patch.dict(os.environ, {"DATABASE_PATH": str(fake_db)}):
        res = gate.check_migrations()
        assert res.status == Status.FAIL
        assert "already-migrated table" in res.details or "refresh_tokens" in res.details


def test_check_4_fails_if_refresh_tokens_ignore_remains_after_migration_applied(temp_project):
    """
    Check 4 must FAIL immediately if missing_table:refresh_tokens remains in
    schema_drift_ignore.txt after migration c1a2b3d4e5f6 has been applied to the database.
    """
    ignore_file = temp_project / "scripts" / "schema_drift_ignore.txt"
    ignore_file.write_text(
        "missing_table:refresh_tokens # Option (b) pending migration\n",
        encoding="utf-8",
    )

    migrated_db = temp_project / "sorour_logistics.db"
    import sqlite3
    conn = sqlite3.connect(migrated_db)
    conn.execute("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)")
    conn.execute("INSERT INTO alembic_version VALUES ('c1a2b3d4e5f6')")
    conn.execute("CREATE TABLE refresh_tokens (id INTEGER PRIMARY KEY, token_hash VARCHAR(64) NOT NULL)")
    conn.commit()
    conn.close()

    gate = PreDeployGate(temp_project, target="backend")
    with patch.dict(os.environ, {"DATABASE_PATH": str(migrated_db)}):
        res = gate.check_migrations()
        assert res.status == Status.FAIL
        assert "already-migrated table(s)" in res.details
        assert "missing_table:refresh_tokens" in res.details


def test_check_4_migration_unapplied_and_exception_present_recorded_result(temp_project):
    """
    Scenario 1: Migration c1a2b3d4e5f6 unapplied to active DB, Option (b) exception present.
    Check 4 records PASS on temp upgraded copy with documented pending exception.
    """
    ignore_file = temp_project / "scripts" / "schema_drift_ignore.txt"
    ignore_file.write_text(
        "missing_table:refresh_tokens # Option (b) pending migration\n",
        encoding="utf-8",
    )

    unmigrated_db = temp_project / "sorour_logistics.db"
    import sqlite3
    conn = sqlite3.connect(unmigrated_db)
    conn.execute("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)")
    conn.execute("INSERT INTO alembic_version VALUES ('31d07e809725')")
    conn.commit()
    conn.close()

    gate = PreDeployGate(temp_project, target="backend")
    def mock_downgrade(cfg, rev):
        db_file = cfg.attributes["url"].replace("sqlite:///", "")
        conn = sqlite3.connect(db_file)
        conn.execute("DROP TABLE IF EXISTS refresh_tokens")
        conn.commit()
        conn.close()

    def mock_upgrade(cfg, rev):
        db_file = cfg.attributes["url"].replace("sqlite:///", "")
        conn = sqlite3.connect(db_file)
        conn.execute("CREATE TABLE IF NOT EXISTS refresh_tokens (id INTEGER PRIMARY KEY, token_hash VARCHAR(64) NOT NULL)")
        conn.commit()
        conn.close()

    with patch("alembic.command.upgrade", side_effect=mock_upgrade), \
         patch("alembic.command.downgrade", side_effect=mock_downgrade), \
         patch("scripts.check_schema_drift.check_schema_drift", return_value={"has_drift": False, "diffs": {}}), \
         patch.dict(os.environ, {"DATABASE_PATH": str(unmigrated_db)}):
        res = gate.check_migrations()
        assert res.status == Status.PASS
        assert "Option (b)" in res.details


def test_check_4_passes_when_migration_applied_and_exception_removed(temp_project):
    """
    Scenario 2: Migration c1a2b3d4e5f6 is applied to DB and exception is removed.
    Check 4 returns PASS with 0 stale drift exceptions.
    """
    ignore_file = temp_project / "scripts" / "schema_drift_ignore.txt"
    ignore_file.write_text("# Clean ignore file with no refresh_tokens entry\n", encoding="utf-8")

    migrated_db = temp_project / "sorour_logistics.db"
    import sqlite3
    conn = sqlite3.connect(migrated_db)
    conn.execute("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)")
    conn.execute("INSERT INTO alembic_version VALUES ('c1a2b3d4e5f6')")
    conn.execute("CREATE TABLE refresh_tokens (id INTEGER PRIMARY KEY, token_hash VARCHAR(64) NOT NULL)")
    conn.commit()
    conn.close()

    gate = PreDeployGate(temp_project, target="backend")
    def mock_downgrade(cfg, rev):
        db_file = cfg.attributes["url"].replace("sqlite:///", "")
        conn = sqlite3.connect(db_file)
        conn.execute("DROP TABLE IF EXISTS refresh_tokens")
        conn.commit()
        conn.close()

    def mock_upgrade(cfg, rev):
        db_file = cfg.attributes["url"].replace("sqlite:///", "")
        conn = sqlite3.connect(db_file)
        conn.execute("CREATE TABLE IF NOT EXISTS refresh_tokens (id INTEGER PRIMARY KEY, token_hash VARCHAR(64) NOT NULL)")
        conn.commit()
        conn.close()

    with patch("alembic.command.upgrade", side_effect=mock_upgrade), \
         patch("alembic.command.downgrade", side_effect=mock_downgrade), \
         patch("scripts.check_schema_drift.check_schema_drift", return_value={"has_drift": False, "diffs": {}}), \
         patch.dict(os.environ, {"DATABASE_PATH": str(migrated_db)}):
        res = gate.check_migrations()
        assert res.status == Status.PASS
        assert "zero stale drift exceptions" in res.details


def test_active_database_read_only_mode_blocks_writes(tmp_path):
    """Prove that connecting with URI mode=ro strictly blocks any database writes."""
    import sqlite3
    db_path = tmp_path / "probe.db"
    init_conn = sqlite3.connect(db_path)
    init_conn.execute("CREATE TABLE existing_probe (id INT)")
    init_conn.commit()
    init_conn.close()

    ro_uri = f"file:{db_path.as_posix()}?mode=ro"
    conn = sqlite3.connect(ro_uri, uri=True)
    try:
        with pytest.raises(sqlite3.OperationalError, match="attempt to write a readonly database"):
            conn.execute("CREATE TABLE test_readonly_probe (id INT)")
    finally:
        conn.close()


def test_resolve_live_db_handles_whitespace_and_explicit_database_path(temp_project, tmp_path):
    """Whitespace DATABASE_PATH falls back to project/default DB; explicit DATABASE_PATH never falls back to sorour_logistics.db."""
    from scripts.ci.gate_checks.backend_checks import BackendGateChecker

    project_db = temp_project / "sorour_logistics.db"
    project_db.write_bytes(b"placeholder")
    checker = BackendGateChecker(project_dir=temp_project)

    # 1. Whitespace DATABASE_PATH should fall back to project_dir / sorour_logistics.db
    with patch.dict(os.environ, {"DATABASE_PATH": "   "}):
        resolved = checker._resolve_live_db()
        assert resolved == project_db

    # 2. Explicit non-existent DATABASE_PATH must return None (never fall back to sorour_logistics.db)
    absent_env_db = tmp_path / "explicit_missing.db"
    with patch.dict(os.environ, {"DATABASE_PATH": str(absent_env_db)}):
        assert checker._resolve_live_db() is None

    # 3. Explicit existing DATABASE_PATH must be chosen over project_dir / sorour_logistics.db
    env_db = tmp_path / "explicit_present.db"
    env_db.write_bytes(b"env-placeholder")
    with patch.dict(os.environ, {"DATABASE_PATH": str(env_db)}):
        assert checker._resolve_live_db() == env_db


def test_check_4_and_10_respect_database_path_over_corrupt_project_db(temp_project, tmp_path):
    """Even when project_dir/sorour_logistics.db is corrupt, setting DATABASE_PATH isolates Checks 4 & 10."""
    import sqlite3

    (temp_project / "sorour_logistics.db").write_bytes(b"corrupt live db should not be touched")
    (temp_project / "scripts" / "schema_drift_ignore.txt").write_text("# clean\n", encoding="utf-8")

    def mock_upgrade(cfg, rev):
        db_file = cfg.attributes["url"].replace("sqlite:///", "")
        conn = sqlite3.connect(db_file)
        conn.execute("CREATE TABLE IF NOT EXISTS refresh_tokens (id INTEGER PRIMARY KEY)")
        conn.commit()
        conn.close()

    def mock_downgrade(cfg, rev):
        db_file = cfg.attributes["url"].replace("sqlite:///", "")
        conn = sqlite3.connect(db_file)
        conn.execute("DROP TABLE IF EXISTS refresh_tokens")
        conn.commit()
        conn.close()

    absent_env_db = tmp_path / "isolated_absent.db"
    gate = PreDeployGate(temp_project, target="backend")
    with patch("alembic.command.upgrade", side_effect=mock_upgrade), \
         patch("alembic.command.downgrade", side_effect=mock_downgrade), \
         patch("scripts.check_schema_drift.check_schema_drift", return_value={"has_drift": False, "diffs": {}}), \
         patch.dict(os.environ, {"DATABASE_PATH": str(absent_env_db)}):
        res4 = gate.check_migrations()
        assert res4.status == Status.PASS, res4.details
        res10 = gate.check_rollback()
        assert res10.status == Status.PASS, res10.details


def test_check_validation_isolates_database_url_and_database_path(temp_project):
    """Check 6 must pass scratch DATABASE_PATH and matching DATABASE_URL so leaked env cannot touch live DB."""
    gate = PreDeployGate(temp_project, target="backend")
    captured_env = {}

    def spy_runner(cmd, **kwargs):
        captured_env.update(kwargs.get("env", {}))
        return MagicMock(returncode=0)

    mock_counts = {"total": 1, "passed": 1, "failed": 0, "errors": 0, "skipped": 0, "exit_code": 0}
    with patch("scripts.release.run_release_tests.parse_junit", return_value=mock_counts), \
         patch.object(gate, "runner", side_effect=spy_runner), \
         patch("pathlib.Path.is_file", return_value=True), \
         patch.dict(os.environ, {"DATABASE_URL": "sqlite:///F:/Sorour_Logistics/sorour_logistics.db"}):
        res = gate.check_validation()
        assert res.status == Status.PASS, res.details

    assert captured_env["DATABASE_PATH"].endswith("release_tests.db")
    assert captured_env["DATABASE_URL"].startswith("sqlite:///")
    assert "sorour_logistics.db" not in captured_env["DATABASE_URL"]


def test_migrations_fails_on_multiple_heads(temp_project):
    gate = PreDeployGate(temp_project, target="backend")
    with patch("scripts.ci.gate_checks.backend_checks.alembic_heads", return_value=["rev1", "rev2"]):
        res = gate.check_migrations()
        assert res.status == Status.FAIL
        assert "exactly one head revision" in res.details


def test_check_4_no_live_db_builds_from_migrations_and_fails_stale_ignore(temp_project):
    """When no live DB exists, Check 4 builds temp DB from migrations and fails stale ignore entries."""
    ignore_file = temp_project / "scripts" / "schema_drift_ignore.txt"
    ignore_file.write_text("missing_table:refresh_tokens # stale if no unmigrated live DB\n", encoding="utf-8")

    import sqlite3

    def mock_upgrade(cfg, rev):
        db_file = cfg.attributes["url"].replace("sqlite:///", "")
        conn = sqlite3.connect(db_file)
        conn.execute("CREATE TABLE IF NOT EXISTS refresh_tokens (id INTEGER PRIMARY KEY)")
        conn.commit()
        conn.close()

    gate = PreDeployGate(temp_project, target="backend")
    with patch("alembic.command.upgrade", side_effect=mock_upgrade), \
         patch.dict(os.environ, clear=False):
        os.environ.pop("DATABASE_PATH", None)
        res = gate.check_migrations()
        assert res.status == Status.FAIL
        assert "missing_table:refresh_tokens" in res.details


def test_check_4_no_live_db_passes_when_migrations_clean_and_no_stale_ignore(temp_project):
    """When no live DB exists and ignore file has no stale entries, migrated temp DB passes."""
    ignore_file = temp_project / "scripts" / "schema_drift_ignore.txt"
    ignore_file.write_text("# Clean ignore file\n", encoding="utf-8")

    import sqlite3

    def mock_upgrade(cfg, rev):
        db_file = cfg.attributes["url"].replace("sqlite:///", "")
        conn = sqlite3.connect(db_file)
        conn.execute("CREATE TABLE IF NOT EXISTS refresh_tokens (id INTEGER PRIMARY KEY)")
        conn.commit()
        conn.close()

    def mock_downgrade(cfg, rev):
        db_file = cfg.attributes["url"].replace("sqlite:///", "")
        conn = sqlite3.connect(db_file)
        conn.execute("DROP TABLE IF EXISTS refresh_tokens")
        conn.commit()
        conn.close()

    gate = PreDeployGate(temp_project, target="backend")
    with patch("alembic.command.upgrade", side_effect=mock_upgrade), \
         patch("alembic.command.downgrade", side_effect=mock_downgrade), \
         patch("scripts.check_schema_drift.check_schema_drift", return_value={"has_drift": False, "diffs": {}}), \
         patch.dict(os.environ, clear=False):
        os.environ.pop("DATABASE_PATH", None)
        res = gate.check_migrations()
        assert res.status == Status.PASS
        assert "zero stale drift exceptions" in res.details


def test_check_4_fails_closed_when_live_db_unreadable(temp_project):
    """Corrupt/unreadable live DB must FAIL Check 4 explicitly, never silently pass."""
    corrupt_db = temp_project / "sorour_logistics.db"
    corrupt_db.write_bytes(b"not a valid sqlite database file at all")

    gate = PreDeployGate(temp_project, target="backend")
    with patch.dict(os.environ, {"DATABASE_PATH": str(corrupt_db)}):
        res = gate.check_migrations()
        assert res.status == Status.FAIL
        assert "Cannot open live database" in res.details


def test_check_4_resolves_via_default_db_path_for_existing_absent_and_corrupt_dir(temp_project):
    """Check 4 uses default_db_path() when project_dir == app_base_dir() and handles existing, absent, and broken paths."""
    import sqlite3

    gate = PreDeployGate(temp_project, target="backend")
    ignore_file = temp_project / "scripts" / "schema_drift_ignore.txt"

    # 1. Existing DB via default_db_path() with stale ignore -> FAIL
    existing_db = temp_project / "canonical_default.db"
    conn = sqlite3.connect(existing_db)
    conn.execute("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)")
    conn.execute("INSERT INTO alembic_version VALUES ('c1a2b3d4e5f6')")
    conn.execute("CREATE TABLE refresh_tokens (id INTEGER PRIMARY KEY)")
    conn.commit()
    conn.close()
    ignore_file.write_text("missing_table:refresh_tokens # stale\n", encoding="utf-8")

    with patch("utils.db_safety.app_base_dir", return_value=temp_project), \
         patch("utils.db_safety.default_db_path", return_value=existing_db), \
         patch.dict(os.environ, clear=False):
        os.environ.pop("DATABASE_PATH", None)
        res_existing = gate.check_migrations()
        assert res_existing.status == Status.FAIL
        assert "missing_table:refresh_tokens" in res_existing.details

    # 2. Absent DB via default_db_path() -> builds from migrations and fails stale ignore
    absent_db = temp_project / "missing_default.db"
    def mock_upgrade(cfg, rev):
        db_file = cfg.attributes["url"].replace("sqlite:///", "")
        c = sqlite3.connect(db_file)
        c.execute("CREATE TABLE IF NOT EXISTS refresh_tokens (id INTEGER PRIMARY KEY)")
        c.commit()
        c.close()

    with patch("utils.db_safety.app_base_dir", return_value=temp_project), \
         patch("utils.db_safety.default_db_path", return_value=absent_db), \
         patch("alembic.command.upgrade", side_effect=mock_upgrade), \
         patch.dict(os.environ, clear=False):
        os.environ.pop("DATABASE_PATH", None)
        res_absent = gate.check_migrations()
        assert res_absent.status == Status.FAIL
        assert "missing_table:refresh_tokens" in res_absent.details

    # 3. Broken path (directory instead of sqlite file) -> FAIL closed, never silent
    broken_dir = temp_project / "broken_db_dir"
    broken_dir.mkdir(exist_ok=True)
    with patch("utils.db_safety.app_base_dir", return_value=temp_project), \
         patch("utils.db_safety.default_db_path", return_value=broken_dir), \
         patch.dict(os.environ, clear=False):
        os.environ.pop("DATABASE_PATH", None)
        res_broken = gate.check_migrations()
        assert res_broken.status == Status.FAIL
        assert "Cannot open live database" in res_broken.details


def test_check_10_rollback_has_no_hardcoded_path_and_fails_on_broken_db(temp_project):
    """Check 10 must not fall back to hardcoded machine paths and fails cleanly on unreadable DB."""
    broken_dir = temp_project / "broken_rb_dir"
    broken_dir.mkdir(exist_ok=True)
    gate = PreDeployGate(temp_project, target="backend")
    with patch.dict(os.environ, {"DATABASE_PATH": str(broken_dir)}):
        res = gate.check_rollback()
        assert res.status == Status.FAIL
        assert "round-trip failed" in res.details


def test_check_4_and_10_clean_db_app_bootstrap_create_all_stamp_head_drift_and_round_trip(tmp_path):
    """
    Clean DB (no live DB): Check 4 & Check 10 bootstrap via Base.metadata.create_all + stamp_head,
    then run strict drift check and downgrade/upgrade round-trip from the latest revision.
    """
    proj = tmp_path / "clean_app_proj"
    (proj / "database").mkdir(parents=True)
    (proj / "scripts").mkdir(parents=True)
    (proj / "modules" / "app_update").mkdir(parents=True)

    shutil.copy2(REPO_ROOT / "alembic.ini", proj / "alembic.ini")
    shutil.copytree(REPO_ROOT / "alembic", proj / "alembic")
    shutil.copy2(REPO_ROOT / "database" / "migration_runner.py", proj / "database" / "migration_runner.py")
    shutil.copy2(REPO_ROOT / "database" / "models.py", proj / "database" / "models.py")
    shutil.copy2(REPO_ROOT / "modules" / "app_update" / "service.py", proj / "modules" / "app_update" / "service.py")

    ignore_lines = [
        line for line in (REPO_ROOT / "scripts" / "schema_drift_ignore.txt").read_text(encoding="utf-8").splitlines()
        if not line.strip().startswith("missing_table:refresh_tokens")
    ]
    (proj / "scripts" / "schema_drift_ignore.txt").write_text("\n".join(ignore_lines) + "\n", encoding="utf-8")

    absent_db = tmp_path / "nonexistent_live.db"
    gate = PreDeployGate(proj, target="backend")
    with patch.dict(os.environ, {"DATABASE_PATH": str(absent_db)}):
        res4 = gate.check_migrations()
        assert res4.status == Status.PASS, f"Check 4 failed on clean bootstrap: {res4.details}"
        assert "round-trip verified" in res4.details

        res10 = gate.check_rollback()
        assert res10.status == Status.PASS, f"Check 10 failed on clean bootstrap: {res10.details}"
        assert "round-trip verified" in res10.details

    import logging
    assert logging.getLogger("modules.system_parameters.service").disabled is False


def test_check_4_and_10_fail_on_incomplete_db(tmp_path):
    """Incomplete DB (missing core tables or 0-byte empty file) must FAIL Check 4 and Check 10, never silently pass."""
    import sqlite3

    proj = tmp_path / "incomplete_proj"
    (proj / "database").mkdir(parents=True)
    (proj / "scripts").mkdir(parents=True)
    (proj / "modules" / "app_update").mkdir(parents=True)
    shutil.copy2(REPO_ROOT / "alembic.ini", proj / "alembic.ini")
    shutil.copytree(REPO_ROOT / "alembic", proj / "alembic")
    shutil.copy2(REPO_ROOT / "modules" / "app_update" / "service.py", proj / "modules" / "app_update" / "service.py")
    (proj / "scripts" / "schema_drift_ignore.txt").write_text("# clean\n", encoding="utf-8")

    # 1. Stamped at head with refresh_tokens only, missing core application tables -> drift FAIL
    partial_db = tmp_path / "partial_schema.db"
    conn = sqlite3.connect(partial_db)
    conn.execute("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)")
    conn.execute("INSERT INTO alembic_version VALUES ('c1a2b3d4e5f6')")
    conn.execute("CREATE TABLE refresh_tokens (id INTEGER PRIMARY KEY)")
    conn.commit()
    conn.close()

    gate = PreDeployGate(proj, target="backend")
    with patch.dict(os.environ, {"DATABASE_PATH": str(partial_db)}):
        res4_partial = gate.check_migrations()
        assert res4_partial.status == Status.FAIL
        assert "Schema drift detected" in res4_partial.details

    # 2. Empty 0-byte SQLite file (incomplete/uninitialized DB) -> FAIL in both Check 4 and Check 10
    empty_db = tmp_path / "empty_incomplete.db"
    empty_db.write_bytes(b"")
    with patch.dict(os.environ, {"DATABASE_PATH": str(empty_db)}):
        res4_empty = gate.check_migrations()
        assert res4_empty.status == Status.FAIL
        assert "Alembic upgrade to head failed" in res4_empty.details

        res10_empty = gate.check_rollback()
        assert res10_empty.status == Status.FAIL
        assert "round-trip failed" in res10_empty.details


def test_check_10_fails_closed_on_corrupt_db(temp_project):
    """Corrupt SQLite file must FAIL Check 10 explicitly, never silently pass."""
    corrupt_db = temp_project / "corrupt_rollback.db"
    corrupt_db.write_bytes(b"corrupt sqlite header bytes")

    gate = PreDeployGate(temp_project, target="backend")
    with patch.dict(os.environ, {"DATABASE_PATH": str(corrupt_db)}):
        res = gate.check_rollback()
        assert res.status == Status.FAIL
        assert "round-trip failed" in res.details


def _setup_multi_rev_alembic_project(temp_project: Path, *, drop_refresh_tokens_on_downgrade: bool) -> None:
    """Configure a 3-revision Alembic chain (31d07e809725 <- c1a2b3d4e5f6 <- f9c1d2e3a4b5) in temp_project."""
    (temp_project / "alembic.ini").write_text("[alembic]\nscript_location = %(here)s/alembic\n", encoding="utf-8")
    shutil.copy2(REPO_ROOT / "alembic" / "env.py", temp_project / "alembic" / "env.py")
    (temp_project / "scripts" / "schema_drift_ignore.txt").write_text("# clean\n", encoding="utf-8")

    (temp_project / "alembic" / "versions" / "31d07e809725_base.py").write_text(
        'from alembic import op\nimport sqlalchemy as sa\n'
        'revision = "31d07e809725"\ndown_revision = None\n'
        'def upgrade():\n    op.create_table("base_anchor", sa.Column("id", sa.Integer(), primary_key=True))\n'
        'def downgrade():\n    op.drop_table("base_anchor")\n',
        encoding="utf-8",
    )
    downgrade_rt = '    op.drop_table("refresh_tokens")' if drop_refresh_tokens_on_downgrade else "    pass"
    (temp_project / "alembic" / "versions" / "c1a2b3d4e5f6_create_refresh_tokens_table.py").write_text(
        'from alembic import op\nimport sqlalchemy as sa\n'
        'revision = "c1a2b3d4e5f6"\ndown_revision = "31d07e809725"\n'
        'def upgrade():\n    op.create_table("refresh_tokens", sa.Column("id", sa.Integer(), primary_key=True))\n'
        f'def downgrade():\n{downgrade_rt}\n',
        encoding="utf-8",
    )
    (temp_project / "alembic" / "versions" / "f9c1d2e3a4b5_later_head.py").write_text(
        'from alembic import op\nimport sqlalchemy as sa\n'
        'revision = "f9c1d2e3a4b5"\ndown_revision = "c1a2b3d4e5f6"\n'
        'def upgrade():\n    op.create_table("later_feature", sa.Column("id", sa.Integer(), primary_key=True))\n'
        'def downgrade():\n    op.drop_table("later_feature")\n',
        encoding="utf-8",
    )


def test_check_4_and_10_pass_with_head_newer_than_c1a2b3d4e5f6(temp_project):
    """Checks 4 & 10 must verify both head <-> head-1 and downgrade to c1a2b3d4e5f6.down_revision (31d07e809725)."""
    from alembic import command

    _setup_multi_rev_alembic_project(temp_project, drop_refresh_tokens_on_downgrade=True)

    downgrade_targets = []
    real_downgrade = command.downgrade

    def spy_downgrade(cfg, rev):
        downgrade_targets.append(rev)
        return real_downgrade(cfg, rev)

    gate = PreDeployGate(temp_project, target="backend")
    with patch("alembic.command.downgrade", side_effect=spy_downgrade), \
         patch("scripts.check_schema_drift.check_schema_drift", return_value={"has_drift": False, "diffs": {}}), \
         patch.dict(os.environ, clear=False):
        os.environ.pop("DATABASE_PATH", None)
        res4 = gate.check_migrations()
        assert res4.status == Status.PASS, res4.details
        assert "f9c1d2e3a4b5" in res4.details
        assert "round-trip verified" in res4.details

        res10 = gate.check_rollback()
        assert res10.status == Status.PASS, res10.details
        assert "31d07e809725 <-> f9c1d2e3a4b5" in res10.details

    assert downgrade_targets == ["c1a2b3d4e5f6", "31d07e809725", "c1a2b3d4e5f6", "31d07e809725"]


def test_check_4_and_10_fail_if_downgrade_does_not_drop_refresh_tokens(temp_project):
    """Checks 4 & 10 must FAIL when downgrading to 31d07e809725 leaves refresh_tokens behind."""
    _setup_multi_rev_alembic_project(temp_project, drop_refresh_tokens_on_downgrade=False)

    gate = PreDeployGate(temp_project, target="backend")
    with patch("scripts.check_schema_drift.check_schema_drift", return_value={"has_drift": False, "diffs": {}}), \
         patch.dict(os.environ, clear=False):
        os.environ.pop("DATABASE_PATH", None)
        res4 = gate.check_migrations()
        assert res4.status == Status.FAIL
        assert "refresh_tokens" in res4.details
        assert "31d07e809725" in res4.details

        res10 = gate.check_rollback()
        assert res10.status == Status.FAIL
        assert "refresh_tokens" in res10.details
        assert "31d07e809725" in res10.details


def test_check_4_and_10_fail_on_merge_migration_in_head(temp_project):
    """Checks 4 & 10 must FAIL closed when head (or c1a2b3d4e5f6) is a merge migration with tuple down_revision."""
    from types import SimpleNamespace
    from scripts.ci.gate_checks.backend_checks import BackendGateChecker

    (temp_project / "alembic.ini").write_text("[alembic]\nscript_location = %(here)s/alembic\n", encoding="utf-8")
    shutil.copy2(REPO_ROOT / "alembic" / "env.py", temp_project / "alembic" / "env.py")
    (temp_project / "scripts" / "schema_drift_ignore.txt").write_text("# clean\n", encoding="utf-8")

    (temp_project / "alembic" / "versions" / "31d07e809725_base.py").write_text(
        'from alembic import op\nimport sqlalchemy as sa\n'
        'revision = "31d07e809725"\ndown_revision = None\n'
        'def upgrade():\n    op.create_table("base_anchor", sa.Column("id", sa.Integer(), primary_key=True))\n'
        'def downgrade():\n    op.drop_table("base_anchor")\n',
        encoding="utf-8",
    )
    (temp_project / "alembic" / "versions" / "c1a2b3d4e5f6_create_refresh_tokens_table.py").write_text(
        'from alembic import op\nimport sqlalchemy as sa\n'
        'revision = "c1a2b3d4e5f6"\ndown_revision = "31d07e809725"\n'
        'def upgrade():\n    op.create_table("refresh_tokens", sa.Column("id", sa.Integer(), primary_key=True))\n'
        'def downgrade():\n    op.drop_table("refresh_tokens")\n',
        encoding="utf-8",
    )
    (temp_project / "alembic" / "versions" / "a1b2c3d4e5f6_side_branch.py").write_text(
        'from alembic import op\nimport sqlalchemy as sa\n'
        'revision = "a1b2c3d4e5f6"\ndown_revision = "31d07e809725"\n'
        'def upgrade():\n    op.create_table("side_table", sa.Column("id", sa.Integer(), primary_key=True))\n'
        'def downgrade():\n    op.drop_table("side_table")\n',
        encoding="utf-8",
    )
    (temp_project / "alembic" / "versions" / "f9c1d2e3a4b5_merge_head.py").write_text(
        'from alembic import op\nimport sqlalchemy as sa\n'
        'revision = "f9c1d2e3a4b5"\ndown_revision = ("c1a2b3d4e5f6", "a1b2c3d4e5f6")\n'
        'def upgrade():\n    pass\n'
        'def downgrade():\n    pass\n',
        encoding="utf-8",
    )

    expected_msg = "Merge migration detected; gate cannot verify all branches. Extend the gate before merging."
    gate = PreDeployGate(temp_project, target="backend")
    with patch("scripts.check_schema_drift.check_schema_drift", return_value={"has_drift": False, "diffs": {}}), \
         patch.dict(os.environ, clear=False):
        os.environ.pop("DATABASE_PATH", None)
        res4 = gate.check_migrations()
        assert res4.status == Status.FAIL
        assert res4.details == expected_msg

        res10 = gate.check_rollback()
        assert res10.status == Status.FAIL
        assert res10.details == expected_msg

    fake_sd = SimpleNamespace(get_revision=lambda rev: SimpleNamespace(down_revision=("31d07e809725", "other")))
    down_rev, err = BackendGateChecker._refresh_tokens_down_revision(fake_sd)
    assert down_rev is None
    assert err == expected_msg


def test_check_4_and_10_fail_when_refresh_tokens_revision_missing(temp_project):
    """Checks 4 & 10 must FAIL closed if revision c1a2b3d4e5f6 is absent from ScriptDirectory."""
    (temp_project / "alembic.ini").write_text("[alembic]\nscript_location = %(here)s/alembic\n", encoding="utf-8")
    shutil.copy2(REPO_ROOT / "alembic" / "env.py", temp_project / "alembic" / "env.py")
    (temp_project / "scripts" / "schema_drift_ignore.txt").write_text("# clean\n", encoding="utf-8")

    rt_file = temp_project / "alembic" / "versions" / "c1a2b3d4e5f6_create_refresh_tokens_table.py"
    if rt_file.exists():
        rt_file.unlink()

    (temp_project / "alembic" / "versions" / "31d07e809725_base.py").write_text(
        'from alembic import op\nimport sqlalchemy as sa\n'
        'revision = "31d07e809725"\ndown_revision = None\n'
        'def upgrade():\n    op.create_table("base_anchor", sa.Column("id", sa.Integer(), primary_key=True))\n'
        'def downgrade():\n    op.drop_table("base_anchor")\n',
        encoding="utf-8",
    )
    (temp_project / "alembic" / "versions" / "f9c1d2e3a4b5_later.py").write_text(
        'from alembic import op\nimport sqlalchemy as sa\n'
        'revision = "f9c1d2e3a4b5"\ndown_revision = "31d07e809725"\n'
        'def upgrade():\n    op.create_table("later_feature", sa.Column("id", sa.Integer(), primary_key=True))\n'
        'def downgrade():\n    op.drop_table("later_feature")\n',
        encoding="utf-8",
    )

    expected_msg = "Revision c1a2b3d4e5f6 (creates refresh_tokens) not found; gate cannot verify rollback."
    gate = PreDeployGate(temp_project, target="backend")
    with patch("scripts.check_schema_drift.check_schema_drift", return_value={"has_drift": False, "diffs": {}}), \
         patch.dict(os.environ, clear=False):
        os.environ.pop("DATABASE_PATH", None)
        res4 = gate.check_migrations()
        assert res4.status == Status.FAIL
        assert res4.details == expected_msg

        res10 = gate.check_rollback()
        assert res10.status == Status.FAIL
        assert res10.details == expected_msg


# ──────────────────────────────────────────────────────────────────────────────
# 6. SECURITY & Stage 2 Auth Rules (Positive & Negative)
# ──────────────────────────────────────────────────────────────────────────────

def test_security_fails_on_missing_pyjwt(temp_project):
    (temp_project / "requirements.txt").write_text("fastapi==0.115.0\nsqlalchemy==2.0.36\n", encoding="utf-8")
    gate = PreDeployGate(temp_project, target="backend")
    res = gate.check_security()
    assert res.status == Status.FAIL
    assert "pyjwt" in res.details


def test_security_fails_on_token_exp_out_of_range(temp_project):
    (temp_project / "settings.py").write_text(
        'import os\nJWT_ACCESS_TOKEN_EXPIRE_SECONDS = int(os.getenv("JWT_ACCESS_TOKEN_EXPIRE_SECONDS", "7200"))\n',
        encoding="utf-8",
    )
    gate = PreDeployGate(temp_project, target="backend")
    res = gate.check_security()
    assert res.status == Status.FAIL
    assert "outside allowed [900, 5400] range" in res.details


def test_security_fails_on_effective_token_exp_out_of_range_env_var(temp_project):
    """Check 5 must FAIL if JWT_ACCESS_TOKEN_EXPIRE_SECONDS via env var is outside [900, 5400]."""
    gate = PreDeployGate(temp_project, target="backend")
    with patch.dict(os.environ, {"JWT_ACCESS_TOKEN_EXPIRE_SECONDS": "100"}):
        res = gate.check_security()
        assert res.status == Status.FAIL
        assert "outside allowed [900, 5400] range" in res.details


def test_security_passes_on_effective_token_exp_default_without_env_var(temp_project):
    """Check 5 must PASS reading default 5400s when env var is absent."""
    gate = PreDeployGate(temp_project, target="backend")
    real_runner = gate.runner
    def mock_runner(cmd, **kwargs):
        cmd_str = " ".join(cmd) if isinstance(cmd, list) else str(cmd)
        if "pip_audit" in cmd_str or "pip-audit" in cmd_str:
            return MagicMock(returncode=0, stdout="No known vulnerabilities found", stderr="")
        return real_runner(cmd, **kwargs)

    with patch.object(gate, "runner", side_effect=mock_runner), \
         patch.dict(os.environ):
        os.environ.pop("JWT_ACCESS_TOKEN_EXPIRE_SECONDS", None)
        res = gate.check_security()
        assert res.status == Status.PASS
        assert "TTL (5400s) verified" in res.details


def test_security_passes_on_exact_max_token_exp_5400_and_fails_at_5401(temp_project):
    """Check 5 must PASS at exact ceiling 5400s and FAIL at 5401s."""
    gate = PreDeployGate(temp_project, target="backend")
    real_runner = gate.runner
    def mock_runner(cmd, **kwargs):
        cmd_str = " ".join(cmd) if isinstance(cmd, list) else str(cmd)
        if "pip_audit" in cmd_str or "pip-audit" in cmd_str:
            return MagicMock(returncode=0, stdout="No known vulnerabilities found", stderr="")
        return real_runner(cmd, **kwargs)

    with patch.object(gate, "runner", side_effect=mock_runner), \
         patch.dict(os.environ, {"JWT_ACCESS_TOKEN_EXPIRE_SECONDS": "5400"}):
        res_ok = gate.check_security()
        assert res_ok.status == Status.PASS
        assert "TTL (5400s) verified" in res_ok.details

    with patch.dict(os.environ, {"JWT_ACCESS_TOKEN_EXPIRE_SECONDS": "5401"}):
        res_fail = gate.check_security()
        assert res_fail.status == Status.FAIL
        assert "outside allowed [900, 5400] range" in res_fail.details


def test_security_fails_on_missing_algorithms_hs256(temp_project):
    (temp_project / "modules" / "auth" / "security.py").write_text(
        'import jwt\n'
        'def create_token(p): return jwt.encode(p, "k", algorithm="HS256")\n'
        'def decode_access_token(token): return jwt.decode(token, "secret")\n',
        encoding="utf-8",
    )
    gate = PreDeployGate(temp_project, target="backend")
    res = gate.check_security()
    assert res.status == Status.FAIL
    assert "does not explicitly enforce algorithms=['HS256']" in res.details


def test_security_fails_on_pip_audit_vulnerability(temp_project):
    gate = PreDeployGate(temp_project, target="backend")
    real_runner = gate.runner
    def mock_runner(cmd, **kwargs):
        cmd_str = " ".join(cmd) if isinstance(cmd, list) else str(cmd)
        if "pip_audit" in cmd_str or "pip-audit" in cmd_str:
            return MagicMock(returncode=1, stdout="Found CVE-2026-99999", stderr="")
        return real_runner(cmd, **kwargs)

    with patch.object(gate, "runner", side_effect=mock_runner):
        res = gate.check_security()
        assert res.status == Status.FAIL
        assert "pip-audit found unexempted dependency vulnerabilities" in res.details


def test_validation_fails_if_any_tests_skipped(temp_project):
    """Zero-tolerance: Check 6 must FAIL if skipped > 0 in backend test execution."""
    gate = PreDeployGate(temp_project, target="backend")
    mock_counts = {"total": 100, "passed": 98, "failed": 0, "errors": 0, "skipped": 2, "exit_code": 0}
    with patch("scripts.release.run_release_tests.parse_junit", return_value=mock_counts), \
         patch.object(gate, "runner", return_value=MagicMock(returncode=0)):
        # Ensure junit file exists for parse_junit to trigger
        with patch("pathlib.Path.is_file", return_value=True):
            res = gate.check_validation()
            assert res.status == Status.FAIL
            assert "skipped tests detected" in res.details
            assert res.exit_code == 1


# ──────────────────────────────────────────────────────────────────────────────
# 7. HTTPS / Desktop Transport Policy Check (Positive & Negative)
# ──────────────────────────────────────────────────────────────────────────────

def test_https_passes_on_loopback_backend(temp_project):
    gate = PreDeployGate(temp_project, target="backend")
    res = gate.check_https()
    assert res.status == Status.PASS
    assert "Desktop transport policy verified" in res.details or "loopback 127.0.0.1" in res.details


def test_https_fails_on_non_loopback_bind(temp_project):
    (temp_project / "main.py").write_text(
        'import uvicorn\n'
        'if __name__ == "__main__": uvicorn.run("main:app", host="0.0.0.0", port=8000)\n',
        encoding="utf-8",
    )
    gate = PreDeployGate(temp_project, target="backend")
    res = gate.check_https()
    assert res.status == Status.FAIL
    assert "Insecure network bind" in res.details or "0.0.0.0" in res.details


def test_https_fails_on_external_http_url(temp_project):
    bad_module = temp_project / "modules" / "insecure_client.py"
    bad_module.write_text('API_URL = "http://api.external-clearance-partner.com/v1"\n', encoding="utf-8")
    gate = PreDeployGate(temp_project, target="backend")
    res = gate.check_https()
    assert res.status == Status.FAIL
    assert "unencrypted external http://" in res.details


def test_client_https_fails_on_external_http_url(temp_project):
    bad_dart = temp_project / "frontend" / "lib" / "bad_transport.dart"
    bad_dart.write_text('const String kUrl = "http://insecure-third-party.com/feed";\n', encoding="utf-8")
    gate = PreDeployGate(temp_project, target="client")
    res = gate.check_https()
    assert res.status == Status.FAIL
    assert "unencrypted external http://" in res.details


def test_client_https_fails_when_artifact_missing(temp_project):
    shutil.rmtree(temp_project / "dist" / "Sorour_Logistics_Standalone")
    gate = PreDeployGate(temp_project, target="client")
    res = gate.check_https()
    assert res.status == Status.FAIL
    assert "build not available" in res.details


# ──────────────────────────────────────────────────────────────────────────────
# 8. LOGGING Check (Dynamic masking verification & AST scan)
# ──────────────────────────────────────────────────────────────────────────────

def test_backend_logging_passes_on_masking_verification(temp_project):
    gate = PreDeployGate(temp_project, target="backend")
    res = gate.check_logging()
    assert res.status == Status.PASS, f"check_logging failed: {res.details}"
    assert "masking verified" in res.details


def test_client_logging_fails_on_unmasked_token_logging(temp_project):
    bad_dart = temp_project / "frontend" / "lib" / "bad_log.dart"
    bad_dart.write_text('void logToken(String token) { print("Bearer " + token); }', encoding="utf-8")
    gate = PreDeployGate(temp_project, target="client")
    res = gate.check_logging()
    assert res.status == Status.FAIL
    assert "Client source contains unmasked sensitive token logging" in res.details


# ──────────────────────────────────────────────────────────────────────────────
# 9. MONITORING / Health & Local Observability Check (Positive & Negative & Meta)
# ──────────────────────────────────────────────────────────────────────────────

def test_monitoring_passes_on_health_and_local_observability(temp_project):
    gate = PreDeployGate(temp_project, target="backend")
    with patch("fastapi.testclient.TestClient.get") as mock_get:
        mock_get.return_value = MagicMock(status_code=200, json=lambda: {"status": "ok"})
        res = gate.check_monitoring()
        assert res.status == Status.PASS
        assert "Health probe /health verified" in res.details
        assert "Decision D1" in res.details


def test_monitoring_fails_when_health_returns_500(temp_project):
    gate = PreDeployGate(temp_project, target="backend")
    with patch("fastapi.testclient.TestClient.get") as mock_get:
        mock_get.return_value = MagicMock(status_code=500, text="Internal Server Error")
        res = gate.check_monitoring()
        assert res.status == Status.FAIL
        assert "returned HTTP 500" in res.details


def test_monitoring_fails_when_log_handler_or_masking_missing(temp_project):
    gate = PreDeployGate(temp_project, target="backend")
    with patch("fastapi.testclient.TestClient.get") as mock_get, \
         patch("utils.logging_security.execute_logging_masking_verification", return_value=(False, "Masking filter unattached", "")):
        mock_get.return_value = MagicMock(status_code=200, json=lambda: {"status": "ok"})
        res = gate.check_monitoring()
        assert res.status == Status.FAIL
        assert "masking verification failed" in res.details


def test_monitoring_meta_test_fails_if_check_reduced_to_constant_pass(temp_project):
    """Meta-test: verify check_monitoring dynamically validates health and observability."""
    import ast
    backend_checks_file = REPO_ROOT / "scripts" / "ci" / "gate_checks" / "backend_checks.py"
    tree = ast.parse(backend_checks_file.read_text(encoding="utf-8"))

    # Locate check_monitoring function AST
    found_monitoring = False
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "check_monitoring":
            found_monitoring = True
            # Assert it doesn't just return CheckResult(status=Status.PASS) immediately
            returns = [n for n in ast.walk(node) if isinstance(n, ast.Return)]
            assert len(returns) >= 2, "check_monitoring must contain multiple execution paths, not a single constant return"
            break
    assert found_monitoring, "check_monitoring function must be defined in BackendGateChecker"

    # Runtime verification: check must return FAIL when health is broken
    gate = PreDeployGate(temp_project, target="backend")
    with patch("fastapi.testclient.TestClient.get") as mock_get:
        mock_get.return_value = MagicMock(status_code=503, text="Service Unavailable")
        res = gate.check_monitoring()
        assert res.status == Status.FAIL, "check_monitoring must not be reduced to a constant PASS"


def test_client_monitoring_passes_on_local_error_boundary(temp_project):
    gate = PreDeployGate(temp_project, target="client")
    res = gate.check_monitoring()
    assert res.status == Status.PASS
    assert "local observability verified" in res.details


def test_client_monitoring_fails_when_main_dart_missing(temp_project):
    (temp_project / "frontend" / "lib" / "main.dart").unlink()
    gate = PreDeployGate(temp_project, target="client")
    res = gate.check_monitoring()
    assert res.status == Status.FAIL
    assert "main.dart not found" in res.details


# ──────────────────────────────────────────────────────────────────────────────
# 10. ROLLBACK Check (Automated evidence citation)
# ──────────────────────────────────────────────────────────────────────────────

def test_rollback_fails_when_pre_update_backup_missing(temp_project):
    (temp_project / "modules" / "app_update" / "service.py").write_text("# no backup\n", encoding="utf-8")
    gate = PreDeployGate(temp_project, target="backend")
    res = gate.check_rollback()
    assert res.status == Status.FAIL
    assert "lacks automated pre-update backup gate" in res.details


def test_rollback_fails_when_service_file_missing_on_disk(temp_project):
    """Check 10 must FAIL immediately if modules/app_update/service.py does not exist on disk."""
    service_file = temp_project / "modules" / "app_update" / "service.py"
    if service_file.exists():
        service_file.unlink()
    gate = PreDeployGate(temp_project, target="backend")
    res = gate.check_rollback()
    assert res.status == Status.FAIL
    assert "modules/app_update/service.py not found on disk" in res.details


def test_format_table_preserves_full_untruncated_details():
    """format_table must not truncate details strings in table output."""
    from scripts.ci.pre_deploy_gate import format_table
    from scripts.ci.gate_checks.base import CheckResult, Status
    long_details = "A" * 150 + " " + "B" * 50
    mock_result = CheckResult(
        item_id="1_TEST",
        target="backend",
        name="Test Check",
        status=Status.PASS,
        details=long_details,
        evidence="evidence",
    )
    formatted = format_table([mock_result], target="backend")
    assert long_details in formatted


def test_client_rollback_fails_when_installer_missing(temp_project):
    (temp_project / "installer" / "importflow_setup.iss").unlink()
    gate = PreDeployGate(temp_project, target="client")
    res = gate.check_rollback()
    assert res.status == Status.FAIL
    assert "Inno Setup script not found" in res.details


# ──────────────────────────────────────────────────────────────────────────────
# 11. CLIENT Track Build Artifact & Validation Tests
# ──────────────────────────────────────────────────────────────────────────────

def test_client_missing_artifacts_fails_instead_of_skip(temp_project):
    """Under Zero-Tolerance, missing build artifacts must FAIL, never SKIP."""
    shutil.rmtree(temp_project / "dist" / "Sorour_Logistics_Standalone")
    gate = PreDeployGate(temp_project, target="client")

    res_debug = gate.check_debug_mode()
    assert res_debug.status == Status.FAIL
    assert "build not available" in res_debug.details

    res_mig = gate.check_migrations()
    assert res_mig.status == Status.FAIL
    assert "build not available" in res_mig.details


def test_client_validation_fails_when_flutter_missing(temp_project):
    gate = PreDeployGate(temp_project, target="client")
    with patch("shutil.which", return_value=None):
        res = gate.check_validation()
        assert res.status == Status.FAIL
        assert "flutter SDK not found on PATH" in res.details


def test_client_validation_fails_on_analyzer_issues(temp_project):
    gate = PreDeployGate(temp_project, target="client")
    mock_proc = MagicMock(returncode=1, stdout="1 issue found (info: prefer_const_constructors)", stderr="")
    with patch("shutil.which", return_value="/bin/flutter"), \
         patch.object(gate, "runner", return_value=mock_proc):
        res = gate.check_validation()
        assert res.status == Status.FAIL
        assert "flutter analyze reported static analysis issues" in res.details
