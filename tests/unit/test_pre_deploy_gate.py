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
            'JWT_ACCESS_TOKEN_EXPIRE_SECONDS = int(os.getenv("JWT_ACCESS_TOKEN_EXPIRE_SECONDS", "1800"))\n'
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

def test_secrets_fails_without_gitleaks(temp_project):
    """Under Zero-Tolerance, missing gitleaks binary must FAIL with install instruction."""
    gate = PreDeployGate(temp_project, target="backend")
    with patch("shutil.which", return_value=None):
        res = gate.check_secrets()
        assert res.status == Status.FAIL
        assert "gitleaks binary not found on PATH" in res.details


def test_secrets_passes_when_gitleaks_clean(temp_project):
    gate = PreDeployGate(temp_project, target="backend")
    mock_res = MagicMock(returncode=0, stdout="No leaks found", stderr="")
    with patch("shutil.which", return_value="/usr/bin/gitleaks"), \
         patch.object(gate, "runner", return_value=mock_res):
        res = gate.check_secrets()
        assert res.status == Status.PASS
        assert "0 leaks" in res.details


def test_secrets_fails_on_exposed_secret(temp_project):
    secret_file = temp_project / "modules" / "leaked.py"
    fake_key = "abcdef" + "123456789012345678901234"
    secret_file.write_text(f'api_key = "{fake_key}"\n', encoding="utf-8")  # guardrails: allow-secret
    gate = PreDeployGate(temp_project, target="backend")
    with patch("shutil.which", return_value="/usr/bin/gitleaks"):
        res = gate.check_secrets()
        assert res.status == Status.FAIL
        assert "Exposed secret patterns detected" in res.details or "gitleaks" in res.details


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


def test_migrations_fails_on_multiple_heads(temp_project):
    gate = PreDeployGate(temp_project, target="backend")
    with patch("scripts.ci.gate_checks.backend_checks.alembic_heads", return_value=["rev1", "rev2"]):
        res = gate.check_migrations()
        assert res.status == Status.FAIL
        assert "exactly one head revision" in res.details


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
        'JWT_ACCESS_TOKEN_EXPIRE_SECONDS = int(os.getenv("JWT_ACCESS_TOKEN_EXPIRE_SECONDS", "7200"))\n',
        encoding="utf-8",
    )
    gate = PreDeployGate(temp_project, target="backend")
    res = gate.check_security()
    assert res.status == Status.FAIL
    assert "outside allowed [900, 3600] range" in res.details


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
    mock_audit = MagicMock(returncode=1, stdout="Found CVE-2026-99999", stderr="")
    with patch.object(gate, "runner", return_value=mock_audit):
        res = gate.check_security()
        assert res.status == Status.FAIL
        assert "pip-audit found unexempted dependency vulnerabilities" in res.details


# ──────────────────────────────────────────────────────────────────────────────
# 7. HTTPS Check (Desktop loopback & Live probe)
# ──────────────────────────────────────────────────────────────────────────────

def test_https_passes_on_loopback_backend(temp_project):
    gate = PreDeployGate(temp_project, target="backend")
    res = gate.check_https()
    assert res.status == Status.PASS
    assert "loopback 127.0.0.1" in res.details


def test_https_fails_on_non_loopback_bind(temp_project):
    (temp_project / "main.py").write_text(
        'import uvicorn\n'
        'if __name__ == "__main__": uvicorn.run("main:app", host="0.0.0.0", port=8000)\n',
        encoding="utf-8",
    )
    gate = PreDeployGate(temp_project, target="backend")
    res = gate.check_https()
    assert res.status == Status.FAIL
    assert "Insecure network bind" in res.details


def test_client_https_fails_requiring_owner_decision_without_probe(temp_project):
    gate = PreDeployGate(temp_project, target="client")
    with patch.dict(os.environ, {"GATE_LIVE_HTTPS_URL": ""}):
        res = gate.check_https()
        assert res.status == Status.FAIL
        assert "owner decision required" in res.details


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
# 9. MONITORING Check (Health probe & Owner Decision on Sentry)
# ──────────────────────────────────────────────────────────────────────────────

def test_monitoring_fails_requiring_owner_decision_without_sentry(temp_project):
    gate = PreDeployGate(temp_project, target="backend")
    with patch.dict(os.environ, {"SENTRY_DSN": ""}), \
         patch("fastapi.testclient.TestClient.get") as mock_get:
        mock_get.return_value = MagicMock(status_code=200, json=lambda: {"status": "ok"})
        res = gate.check_monitoring()
        assert res.status == Status.FAIL
        assert "owner decision required: configure SENTRY_DSN" in res.details


def test_backend_monitoring_passes_with_sentry_dsn(temp_project):
    gate = PreDeployGate(temp_project, target="backend")
    with patch.dict(os.environ, {"SENTRY_DSN": "https://pubkey@sentry.example.com/123"}), \
         patch("fastapi.testclient.TestClient.get") as mock_get:
        mock_get.return_value = MagicMock(status_code=200, json=lambda: {"status": "ok"})
        res = gate.check_monitoring()
        assert res.status == Status.PASS
        assert "external error tracking" in res.details


# ──────────────────────────────────────────────────────────────────────────────
# 10. ROLLBACK Check (Automated evidence citation)
# ──────────────────────────────────────────────────────────────────────────────

def test_rollback_fails_when_pre_update_backup_missing(temp_project):
    (temp_project / "modules" / "app_update" / "service.py").write_text("# no backup\n", encoding="utf-8")
    gate = PreDeployGate(temp_project, target="backend")
    res = gate.check_rollback()
    assert res.status == Status.FAIL
    assert "lacks automated pre-update backup gate" in res.details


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
