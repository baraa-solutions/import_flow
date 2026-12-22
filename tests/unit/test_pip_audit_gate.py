"""Exercise the shared CLI and the actual gate caller with a controlled pip-audit process."""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import date
from pathlib import Path
from unittest.mock import Mock

import pytest

from scripts.ci.gate_checks.backend_checks import BackendGateChecker
from scripts.ci.gate_checks.base import Status
from scripts.ci.run_pip_audit import EXCEPTIONS_FILE, PROJECT_ROOT, execute_pip_audit

CVE = "CVE-2026-137940"
PILLOW = {"name": "Pillow", "version": "13.0.0", "vulns": [{"id": CVE}]}
CLEAN = {"name": "pyjwt", "version": "2.15.1", "vulns": []}
SCRIPT = PROJECT_ROOT / "scripts/ci/run_pip_audit.py"


@pytest.fixture
def project(tmp_path, monkeypatch):
    (tmp_path / "requirements.txt").write_text("pyjwt==2.15.1\npillow==13.0.0\n", encoding="utf-8")
    (tmp_path / "settings.py").write_text("JWT_ACCESS_TOKEN_EXPIRE_SECONDS = 5400\n", encoding="utf-8")
    auth = tmp_path / "modules/auth"
    auth.mkdir(parents=True)
    (auth / "security.py").write_text(
        "jwt.encode(payload, key, algorithm='HS256')\njwt.decode(token, key, algorithms=['HS256'])\n",
        encoding="utf-8",
    )
    exception = {"package": "pillow", "id": CVE, "version": "13.0.0",
                 "expires_at": "2099-01-31", "reason": "test only"}
    (tmp_path / EXCEPTIONS_FILE.name).write_text(json.dumps({"exceptions": [exception]}), encoding="utf-8")
    # Only the external scanner is simulated. Both entry points must run the real policy.
    (tmp_path / "pip_audit.py").write_text(
        "import os, sys\n"
        "assert '--strict' in sys.argv and '--ignore-vuln' not in sys.argv\n"
        "assert sys.argv[sys.argv.index('--format') + 1] == 'json'\n"
        "print(os.environ['TEST_SCANNER_STDOUT'])\n"
        "sys.exit(int(os.environ['TEST_SCANNER_EXIT']))\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    return tmp_path


@pytest.mark.parametrize(("deps", "scanner_exit", "policy_exit", "expected"), [
    ([CLEAN], 0, 0, "discovered=0, exempted=0, remaining=0"),
    ([PILLOW], 1, 0, "discovered=1, exempted=1, remaining=0"),
    ([dict(PILLOW, vulns=[{"id": "GHSA-rr9w-vmjp-9cg9", "aliases": [CVE]}])],
     1, 0, "discovered=1, exempted=1, remaining=0"),
    ([dict(PILLOW, vulns=[{"id": "PYSEC-2026-123", "aliases": [CVE]}])],
     1, 0, "discovered=1, exempted=1, remaining=0"),
    ([dict(PILLOW, version="13.0.1")], 1, 1, "discovered=1, exempted=0, remaining=1"),
    ([dict(PILLOW, name="other")], 1, 1, "discovered=1, exempted=0, remaining=1"),
    ([dict(PILLOW, vulns=[{"id": CVE}, {"id": "CVE-2026-99999"}])],
     1, 1, "discovered=2, exempted=1, remaining=1"),
    ([PILLOW, dict(PILLOW, name="other")], 1, 1, "discovered=2, exempted=1, remaining=1"),
    ([CLEAN], 1, 2, "contradicts"),
    ([PILLOW], 0, 2, "contradicts"),
    ([PILLOW], 2, 2, "failed with exit code 2"),
    ([], 0, 2, "Corrupted pip-audit JSON report"),
    (None, 0, 2, "Corrupted pip-audit JSON report"),
])
def test_gate_and_cli_agree(project, monkeypatch, deps, scanner_exit, policy_exit, expected):
    payload = json.dumps({"dependencies": deps, "fixes": []}) if deps is not None else "{broken"
    monkeypatch.setenv("TEST_SCANNER_STDOUT", payload)
    monkeypatch.setenv("TEST_SCANNER_EXIT", str(scanner_exit))
    cli = subprocess.run([sys.executable, str(SCRIPT), "--project-dir", str(project)],
                         cwd=project, capture_output=True, text=True, timeout=20)
    gate = BackendGateChecker(project).check_security()
    assert gate.exit_code == cli.returncode == policy_exit
    assert gate.status == (Status.FAIL if policy_exit else Status.PASS)
    assert expected in cli.stdout + cli.stderr
    assert expected in gate.details
    reports = list(project.glob("pip-audit-*.json"))
    assert len(reports) == 2
    assert all(report.read_text(encoding="utf-8").strip() == payload for report in reports)


@pytest.mark.parametrize(("day", "success"), [(date(2027, 1, 31), True), (date(2027, 2, 1), False)])
def test_actual_pillow_expiry(project, day, success):
    runner = Mock(return_value=subprocess.CompletedProcess([], 1, json.dumps({"dependencies": [PILLOW]}), ""))
    result = execute_pip_audit(project / "requirements.txt", EXCEPTIONS_FILE, runner=runner, today=day)
    assert result.ok is success
    assert result.exempted_count == int(success)
    assert result.remaining_count == int(not success)


@pytest.mark.parametrize("registry", [None, "{", '{"exceptions": [{}]}',
                                       '{"exceptions": [], "exceptions": []}'])
def test_invalid_policy_cannot_pass_with_a_clean_scan(project, registry):
    path = project / "bad.json"
    if registry is not None:
        path.write_text(registry, encoding="utf-8")
    runner = Mock(return_value=subprocess.CompletedProcess([], 0, json.dumps({"dependencies": [CLEAN]}), ""))
    result = execute_pip_audit(project / "requirements.txt", path, runner=runner)
    assert result.exit_code == 2 and result.errors


@pytest.mark.parametrize("dep", [
    dict(PILLOW, skip_reason="dependency collection failed"), {"name": "empty", "vulns": []},
    dict(PILLOW, vulns=None), dict(PILLOW, vulns=[{"id": CVE, "aliases": "not a list"}]),
    dict(PILLOW, vulns=[{"id": CVE, "aliases": [None]}]), dict(PILLOW, vulns=[{"id": ""}]),
])
def test_partial_report_blocks_the_check(project, dep):
    report = json.dumps({"dependencies": [PILLOW, dep]})
    runner = Mock(return_value=subprocess.CompletedProcess([], 1, report, ""))
    result = execute_pip_audit(project / "requirements.txt", project / EXCEPTIONS_FILE.name, runner=runner)
    assert result.exit_code == 2 and result.errors
    assert result.raw_report.read_text(encoding="utf-8") == report
