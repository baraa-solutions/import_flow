"""
Unit and Negative Verification Tests for Pre-Deploy Gate (scripts/ci/pre_deploy_gate.py).
Enforces R-04, R-05, and R-06 requirements across backend and client deployment tracks.
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from scripts.ci.pre_deploy_gate import (
    GateUsageError,
    PreDeployGate,
    Status,
    format_table,
    main,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def temp_project():
    """Isolated temporary project environment under %TEMP% for negative tests."""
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
        (root / "alembic" / "versions").mkdir(parents=True)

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
            'from fastapi import FastAPI\napp = FastAPI()\n@app.get("/health")\ndef health(): return {"status": "ok"}\n',
            encoding="utf-8",
        )
        (root / "requirements.txt").write_text("fastapi==0.115.0\npyjwt==2.15.1\nsqlalchemy==2.0.36\n", encoding="utf-8")
        (root / "modules" / "auth" / "security.py").write_text(
            'import jwt\ndef create_token(payload): return jwt.encode(payload, "secret", algorithm="HS256")\n'
            'def decode_access_token(token): return jwt.decode(token, "secret", algorithms=["HS256"])\n',
            encoding="utf-8",
        )
        (root / "modules" / "app_update" / "service.py").write_text(
            '# R5 gate: _take_pre_update_backup\n'
            'def _take_pre_update_backup(): pass\n'
            'def restore():\n'
            '    sqlite_online_backup("src", "dst")\n'
            '    return RollbackResponse()\n',
            encoding="utf-8",
        )
        (root / "alembic.ini").write_text("[alembic]\nscript_location = alembic\n", encoding="utf-8")
        (root / "alembic" / "versions" / "c1a2b3d4e5f6_create_refresh_tokens_table.py").write_text(
            'revision = "c1a2b3d4e5f6"\ndef upgrade(): pass\ndef downgrade():\n    op.drop_table("refresh_tokens")\n',
            encoding="utf-8",
        )
        (root / "installer" / "importflow_setup.iss").write_text(
            '[Setup]\nAppName=ImportFlow\n; pre_install_ backup hook verified\n',
            encoding="utf-8",
        )
        (root / "frontend" / "test" / "enum_codes_parity_test.dart").write_text("// test\n", encoding="utf-8")
        (root / "frontend" / "test" / "system_message_catalog_parity_test.dart").write_text("// test\n", encoding="utf-8")

        yield root


# ──────────────────────────────────────────────────────────────────────────────
# 1. Target Validation & CLI
# ──────────────────────────────────────────────────────────────────────────────

def test_target_validation_mandatory(temp_project):
    with pytest.raises(GateUsageError):
        PreDeployGate(temp_project, target="invalid_target")


def test_cli_requires_target():
    with pytest.raises(SystemExit) as exc_info:
        main(["--strict"])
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
    (temp_project / "settings.py").write_text(
        'ALLOW_DEV_AUTH_BYPASS = True\n',
        encoding="utf-8",
    )
    gate = PreDeployGate(temp_project, target="backend")
    res = gate.check_env_vars()
    assert res.status == Status.FAIL
    assert "ALLOW_DEV_AUTH_BYPASS is hardcoded to True" in res.details


# ──────────────────────────────────────────────────────────────────────────────
# 3. SECRETS Check (R-06 & Negative)
# ──────────────────────────────────────────────────────────────────────────────

def test_secrets_warns_without_gitleaks(temp_project):
    gate = PreDeployGate(temp_project, target="backend")
    with patch("shutil.which", return_value=None), patch.dict(os.environ, {"GITLEAKS_ACTIVE": ""}):
        res = gate.check_secrets()
        assert res.status == Status.WARN
        assert "gitleaks binary not found" in res.details


def test_secrets_fails_on_exposed_secret(temp_project):
    secret_file = temp_project / "modules" / "leaked.py"
    secret_file.write_text('api_key = "abcdef123456789012345678901234"\n', encoding="utf-8")  # guardrails: allow-secret
    gate = PreDeployGate(temp_project, target="backend")
    res = gate.check_secrets()
    assert res.status == Status.FAIL
    assert "Exposed secret patterns detected" in res.details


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


# ──────────────────────────────────────────────────────────────────────────────
# 5. MIGRATIONS Check (Alembic single head & refresh_tokens exception)
# ──────────────────────────────────────────────────────────────────────────────

def test_migrations_fails_when_applied_with_stale_exception(temp_project):
    # Setup: migration is applied in DB, but exception is still in schema_drift_ignore.txt
    ignore_file = temp_project / "scripts" / "schema_drift_ignore.txt"
    ignore_file.write_text("missing_table:refresh_tokens # temporary\n", encoding="utf-8")

    fake_db = temp_project / "fake_applied.db"
    import sqlite3
    conn = sqlite3.connect(fake_db)
    conn.execute("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)")
    conn.execute("INSERT INTO alembic_version VALUES ('c1a2b3d4e5f6')")
    conn.commit()
    conn.close()

    gate = PreDeployGate(temp_project, target="backend")
    with patch("scripts.ci.pre_deploy_gate.alembic_heads", return_value=["c1a2b3d4e5f6"]), \
         patch.dict(os.environ, {"DATABASE_PATH": str(fake_db)}):
        res = gate.check_migrations()
        assert res.status == Status.FAIL
        assert "Migration c1a2b3d4e5f6 is already applied to DB, but temporary exception" in res.details


def test_migrations_warns_when_unapplied_with_temporary_exception(temp_project):
    ignore_file = temp_project / "scripts" / "schema_drift_ignore.txt"
    ignore_file.write_text("missing_table:refresh_tokens # temporary\n", encoding="utf-8")

    unapplied_db = temp_project / "unapplied.db"
    import sqlite3
    conn = sqlite3.connect(unapplied_db)
    conn.execute("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)")
    conn.execute("INSERT INTO alembic_version VALUES ('d8e9f0a1b2c3')")  # older revision
    conn.commit()
    conn.close()

    gate = PreDeployGate(temp_project, target="backend")
    with patch("scripts.ci.pre_deploy_gate.alembic_heads", return_value=["c1a2b3d4e5f6"]), \
         patch.dict(os.environ, {"DATABASE_PATH": str(unapplied_db)}):
        res = gate.check_migrations()
        assert res.status == Status.WARN
        assert "Temporary drift exception 'missing_table:refresh_tokens' present" in res.details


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


# ──────────────────────────────────────────────────────────────────────────────
# 7. HTTPS Check (R-06: Always WARN without live probe)
# ──────────────────────────────────────────────────────────────────────────────

def test_https_warns_in_offline_env(temp_project):
    gate = PreDeployGate(temp_project, target="backend")
    with patch.dict(os.environ, {}, clear=True):
        res = gate.check_https()
        assert res.status == Status.WARN
        assert "Live TLS endpoint cannot be probed in offline/local CI environment" in res.details


# ──────────────────────────────────────────────────────────────────────────────
# 8. MONITORING Check (R-06: WARN without SENTRY_DSN)
# ──────────────────────────────────────────────────────────────────────────────

def test_monitoring_warns_without_sentry_dsn(temp_project):
    gate = PreDeployGate(temp_project, target="backend")
    with patch.dict(os.environ, {"SENTRY_DSN": ""}):
        res = gate.check_monitoring()
        assert res.status == Status.WARN
        assert "SENTRY_DSN" in res.details


# ──────────────────────────────────────────────────────────────────────────────
# 9. ROLLBACK Check (Automated evidence citation)
# ──────────────────────────────────────────────────────────────────────────────

def test_rollback_verified_backend(temp_project):
    gate = PreDeployGate(temp_project, target="backend")
    res = gate.check_rollback()
    assert res.status == Status.PASS
    assert "modules/app_update/service.py:1225" in res.evidence


# ──────────────────────────────────────────────────────────────────────────────
# 10. CLIENT Track & Missing Artifacts
# ──────────────────────────────────────────────────────────────────────────────

def test_client_missing_artifacts_skipped(temp_project):
    gate = PreDeployGate(temp_project, target="client")
    res_debug = gate.check_debug_mode()
    assert res_debug.status == Status.SKIPPED
    assert "Client release binary not built yet" in res_debug.details

    res_mig = gate.check_migrations()
    assert res_mig.status == Status.SKIPPED
    assert "Client distribution artifacts not built yet" in res_mig.details


def test_cli_skip_item_with_reason(temp_project):
    gate = PreDeployGate(temp_project, target="backend", skipped_items={"7_HTTPS": "Local development"})
    res = gate.check_https()
    assert res.status == Status.SKIPPED
    assert res.details == "Local development"


# ──────────────────────────────────────────────────────────────────────────────
# 11. Additional R-06 Rigorous Labeling Tests
# ──────────────────────────────────────────────────────────────────────────────

def test_client_security_skips_when_bundle_artifacts_missing(temp_project):
    """Client security must return SKIPPED when build artifacts are missing (not false PASS)."""
    gate = PreDeployGate(temp_project, target="client")
    res = gate.check_security()
    assert res.status == Status.SKIPPED
    assert "Client build artifact directories" in res.details


def test_client_validation_warns_when_analyzer_not_executed(temp_project):
    """Client validation must return WARN when flutter analyze was not executed (not false PASS)."""
    gate = PreDeployGate(temp_project, target="client")
    res = gate.check_validation()
    assert res.status == Status.WARN
    assert "flutter analyze was not executed" in res.details


def test_client_https_warns_without_live_probe(temp_project):
    """Client HTTPS must return WARN when no live probe is performed (offline file reading != PASS)."""
    gate = PreDeployGate(temp_project, target="client")
    res = gate.check_https()
    assert res.status == Status.WARN
    assert "compiled build transport cannot be verified without live release probe" in res.details


def test_backend_monitoring_passes_with_sentry_dsn(temp_project):
    """Monitoring must reach PASS when a valid external SENTRY_DSN is configured."""
    gate = PreDeployGate(temp_project, target="backend")
    with patch.dict(os.environ, {"SENTRY_DSN": "https://pubkey@sentry.example.com/123"}):
        res = gate.check_monitoring()
        assert res.status == Status.PASS
        assert "external error tracking" in res.details


def test_backend_rollback_warns_when_downgrade_is_empty(temp_project):
    """Rollback must return WARN when the latest migration has an empty downgrade()."""
    mig_file = temp_project / "alembic" / "versions" / "c1a2b3d4e5f6_create_refresh_tokens_table.py"
    mig_file.write_text('revision = "c1a2b3d4e5f6"\ndef upgrade(): pass\ndef downgrade():\n    pass\n', encoding="utf-8")
    gate = PreDeployGate(temp_project, target="backend")
    res = gate.check_rollback()
    assert res.status == Status.WARN
    assert "lacks active downgrade() logic" in res.details
