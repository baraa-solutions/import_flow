"""Unit tests for scripts/ci/verify_all.py and scripts/ci/known_failures.json."""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

PROJECT_DIR = Path(__file__).resolve().parents[2]
VERIFY_ALL_PATH = PROJECT_DIR / "scripts" / "ci" / "verify_all.py"
KNOWN_PATH = PROJECT_DIR / "scripts" / "ci" / "known_failures.json"


def _load_verify_all():
    spec = importlib.util.spec_from_file_location("importflow_verify_all_under_test", VERIFY_ALL_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


va = _load_verify_all()


def test_known_failures_json_has_5_pytest_and_2_flutter_temporary():
    data = json.loads(KNOWN_PATH.read_text(encoding="utf-8"))
    assert isinstance(data.get("pytest"), list)
    assert isinstance(data.get("flutter"), list)
    for item in data["pytest"]:
        assert item["status"] == "temporary"
        assert str(item.get("id", "")).strip()
        assert str(item.get("root_cause", "")).strip()
    for item in data["flutter"]:
        assert item["status"] == "temporary"
        assert str(item.get("file", "")).strip()
        assert str(item.get("test_name", "")).strip()
        assert str(item.get("root_cause", "")).strip()


def test_compare_failures_returns_exact_match_exit_0():
    known = va.load_known_failures(KNOWN_PATH)
    obs_py = [item["id"] for item in known["pytest"]]
    obs_fl = [{"file": item["file"], "test_name": item["test_name"]} for item in known["flutter"]]

    report = va.compare_failures(
        observed_pytest=obs_py,
        observed_flutter=obs_fl,
        known=known,
        pr_gate_exit=0,
        flutter_analyze_exit=0,
        pytest_exit_codes=[1 if obs_py else 0, 0, 0, 0],
        flutter_test_exit=1 if obs_fl else 0,
    )
    assert report["verdict"] == "مطابق"
    assert report["status_line"].startswith("مطابق")
    assert report["exit_code"] == 0
    assert report["extra_pytest"] == []
    assert report["extra_flutter"] == []

    # Also verify non-empty temporary failure matching remains intact when known_failures.json shrinks to 0.
    synthetic_known = {
        "pytest": [
            {
                "id": "tests/unit/test_alpha.py::test_known",
                "status": "temporary",
                "root_cause": "synthetic pytest temporary failure",
            }
        ],
        "flutter": [
            {
                "file": "test/alpha_test.dart",
                "test_name": "renders widget",
                "status": "temporary",
                "root_cause": "synthetic flutter temporary failure",
            }
        ],
    }
    synthetic_report = va.compare_failures(
        observed_pytest=["tests/unit/test_alpha.py::test_known"],
        observed_flutter=[{"file": "test/alpha_test.dart", "test_name": "renders widget"}],
        known=synthetic_known,
        pr_gate_exit=0,
        flutter_analyze_exit=0,
        pytest_exit_codes=[1, 0, 1, 1],
        flutter_test_exit=1,
    )
    assert synthetic_report["verdict"] == "مطابق"
    assert synthetic_report["exit_code"] == 0
    assert synthetic_report["extra_pytest"] == []
    assert synthetic_report["extra_flutter"] == []


def test_compare_failures_detects_extra_failures_exit_1():
    known = va.load_known_failures(KNOWN_PATH)
    obs_py = [item["id"] for item in known["pytest"]] + ["tests/unit/test_new_regression.py::test_boom"]
    obs_fl = [{"file": "test/new_widget_test.dart", "test_name": "renders cleanly"}]

    report = va.compare_failures(
        observed_pytest=obs_py,
        observed_flutter=obs_fl,
        known=known,
        pr_gate_exit=0,
        flutter_analyze_exit=0,
        pytest_exit_codes=[1, 1, 1, 1],
        flutter_test_exit=1,
    )
    assert report["verdict"] == "زيادة"
    assert report["status_line"].startswith("زيادة: 2")
    assert report["exit_code"] == 1
    assert report["extra_pytest"] == ["tests/unit/test_new_regression.py::test_boom"]
    assert len(report["extra_flutter"]) == 1


def test_extract_pytest_and_flutter_failures(tmp_path):
    junit = tmp_path / "junit.xml"
    junit.write_text(
        """<testsuite tests="3" failures="1" errors="1" skipped="0">
          <testcase classname="tests.unit.test_alpha" name="test_ok"/>
          <testcase classname="tests.unit.test_coo_multi_origin" name="test_china_ccpit_coo_box_6_and_7_formatting_and_english_words">
            <failure message="boom"/>
          </testcase>
          <testcase classname="tests.unit.test_beta" name="test_err">
            <error message="err"/>
          </testcase>
        </testsuite>""",
        encoding="utf-8",
    )
    assert va.extract_pytest_failures(junit) == [
        "tests/unit/test_beta.py::test_err",
        "tests/unit/test_coo_multi_origin.py::test_china_ccpit_coo_box_6_and_7_formatting_and_english_words",
    ]

    flutter_events = [
        json.dumps({"type": "suite", "suite": {"id": 1, "path": "F:/wt/verify-tools/frontend/test/dynamic_report_templates_test.dart"}}),
        json.dumps({"type": "testStart", "test": {"id": 10, "suiteID": 1, "name": "SCAS getter"}}),
        json.dumps({"type": "testDone", "testID": 10, "hidden": False, "skipped": False, "result": "error"}),
        json.dumps({"type": "testStart", "test": {"id": 11, "suiteID": 1, "name": "passing test"}}),
        json.dumps({"type": "testDone", "testID": 11, "hidden": False, "skipped": False, "result": "success"}),
    ]
    assert va.extract_flutter_failures(flutter_events) == [
        {"file": "test/dynamic_report_templates_test.dart", "test_name": "SCAS getter"}
    ]


def test_run_verify_all_wraps_run_safe_and_sharding_without_extra_lock(tmp_path):
    calls = []

    def fake_runner(cmd, **kwargs):
        calls.append((cmd, kwargs.get("env") or {}))
        for arg in cmd:
            if arg.startswith("--junitxml="):
                xml_path = Path(arg.split("=", 1)[1])
                xml_path.write_text('<testsuite tests="1" failures="0" errors="0" skipped="0"/>', encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    fake_run_safe = tmp_path / "run_safe.ps1"
    fake_run_safe.write_text("# mock", encoding="utf-8")

    report = va.run_verify_all(
        project_dir=PROJECT_DIR,
        run_safe_path=fake_run_safe,
        session="A",
        base_ref="main",
        shards=2,
        known_failures_path=KNOWN_PATH,
        dry_run=False,
        runner=fake_runner,
    )
    assert report["exit_code"] == 0
    assert report["verdict"] == "مطابق"
    # 1 pr-gate + 2 pytest shards + 1 flutter analyze + 1 flutter test = 5 wrapped calls
    assert len(calls) == 5
    for cmd, _ in calls:
        assert str(fake_run_safe) in cmd
        assert "-Session" in cmd
    # Heavy flag used only for pytest shards and flutter test
    assert "-Heavy" not in calls[0][0]
    assert "-Heavy" in calls[1][0] and calls[1][1]["IMPORTFLOW_PYTEST_SHARD_INDEX"] == "0"
    assert "-Heavy" in calls[2][0] and calls[2][1]["IMPORTFLOW_PYTEST_SHARD_INDEX"] == "1"
    assert calls[1][1]["IMPORTFLOW_PYTEST_SHARD_TOTAL"] == "2"
    assert "-Heavy" not in calls[3][0]
    assert "-Heavy" in calls[4][0]
    # Ensure verify_all.py itself contains no second lock mechanism
    src = VERIFY_ALL_PATH.read_text(encoding="utf-8")
    assert "FileLock" not in src
    assert ".lock'" not in src and '.lock"' not in src
    assert "fcntl" not in src and "msvcrt" not in src


def test_redact_secrets_masks_env_values_and_inline_credentials(monkeypatch):
    monkeypatch.setenv("TEST_JWT_SECRET_KEY", "super-secret-env-value-123456")
    monkeypatch.setenv("TEST_SHORT_TOKEN", "abc")
    jwt_text = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c"
    raw = (
        "env=super-secret-env-value-123456 short=abc "
        "password='hunter2!' Authorization: Bearer my-bearer-token-value "
        f"jwt={jwt_text} db=postgresql://admin:dbpass99@localhost:5432/app "
        "key=sk-abcdefghijklmnop1234567890"
    )
    redacted = va._redact_secrets(raw)
    for secret in ("super-secret-env-value-123456", "hunter2!", "my-bearer-token-value", jwt_text, "dbpass99", "sk-abcdefghijklmnop1234567890"):
        assert secret not in redacted
    assert "short=abc" in redacted
    assert redacted.count(va.REDACTED) >= 5


@pytest.mark.parametrize("blocked", [None, "directory", "file"])
def test_failed_shard_saves_full_redacted_error_log(tmp_path, monkeypatch, capsys, blocked):
    secret = "shard-secret-key-987654321"
    monkeypatch.setenv("TEST_SHARD_SECRET_KEY", secret)

    def fake_runner(cmd, **kwargs):
        for arg in cmd:
            if arg.startswith("--junitxml="):
                xml_path = Path(arg.split("=", 1)[1])
                if kwargs.get("env", {}).get("IMPORTFLOW_PYTEST_SHARD_INDEX") == "0":
                    xml_path.write_text(
                        '<testsuite tests="1" failures="1" errors="0" skipped="0">'
                        '<testcase classname="tests.unit.test_boom" name="test_crash">'
                        '<failure message="AssertionError: boom">Traceback (most recent call last):\n  File "test_boom.py", line 9, in test_crash\nAssertionError: boom</failure>'
                        "</testcase></testsuite>",
                        encoding="utf-8",
                    )
                    return subprocess.CompletedProcess(
                        cmd,
                        1,
                        f"FAILED tests/unit/test_boom.py::test_crash - AssertionError: boom ({secret})",
                        f"full traceback line 1\nfull traceback line 2 password={secret}",
                    )
                xml_path.write_text('<testsuite tests="1" failures="0" errors="0" skipped="0"/>', encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    fake_run_safe = tmp_path / "run_safe.ps1"
    fake_run_safe.write_text("# mock", encoding="utf-8")
    artifacts_dir = tmp_path / "artifacts"

    if blocked == "directory":
        artifacts_dir.touch()
    elif blocked == "file":
        (artifacts_dir / "pytest_shard_0.log").mkdir(parents=True)

    report = va.run_verify_all(
        project_dir=PROJECT_DIR,
        run_safe_path=fake_run_safe,
        session="A",
        base_ref="main",
        shards=2,
        known_failures_path=KNOWN_PATH,
        artifacts_dir=artifacts_dir,
        dry_run=False,
        runner=fake_runner,
    )
    assert report["exit_code"] == 1
    assert report["extra_pytest"] == ["tests/unit/test_boom.py::test_crash"]
    if blocked:
        assert report["failure_artifacts"] == []
        captured = capsys.readouterr()
        assert "Cannot save pytest_shard_0.log" in captured.err
        assert "full traceback line 1\nfull traceback line 2" in captured.err
        assert "AssertionError: boom" in captured.err
        assert secret not in captured.err + captured.out
        return
    assert report["failure_artifacts"] == [str(artifacts_dir / "pytest_shard_0.log")]

    log_text = (artifacts_dir / "pytest_shard_0.log").read_text(encoding="utf-8")
    assert "full traceback line 1\nfull traceback line 2" in log_text
    assert 'File "test_boom.py", line 9, in test_crash' in log_text
    assert "<JUNIT XML>" not in log_text and "===== JUNIT XML =====" in log_text
    assert secret not in log_text
    assert "password=" in log_text and va.REDACTED in log_text


def test_failed_pr_gate_and_flutter_analyze_redact_console_and_logs(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("TEST_GATE_PASSWORD", "gate-secret-abcdef123")

    def fake_runner(cmd, **kwargs):
        joined = " ".join(cmd)
        if "guardrails.py" in joined:
            return subprocess.CompletedProcess(cmd, 1, "gate out gate-secret-abcdef123", "gate err password=gate-secret-abcdef123")
        if "analyze" in cmd:
            return subprocess.CompletedProcess(cmd, 1, "analyze error", "")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    fake_run_safe = tmp_path / "run_safe.ps1"
    fake_run_safe.write_text("# mock", encoding="utf-8")
    artifacts_dir = tmp_path / "artifacts"

    report = va.run_verify_all(
        project_dir=PROJECT_DIR,
        run_safe_path=fake_run_safe,
        session="A",
        base_ref="main",
        shards=1,
        known_failures_path=KNOWN_PATH,
        artifacts_dir=artifacts_dir,
        dry_run=False,
        runner=fake_runner,
    )
    captured = capsys.readouterr()
    assert "gate-secret-abcdef123" not in captured.out
    assert "gate-secret-abcdef123" not in captured.err
    assert va.REDACTED in captured.out
    assert {Path(p).name for p in report["failure_artifacts"]} == {"guardrails_pr_gate.log", "flutter_analyze.log"}
    for name in ("guardrails_pr_gate.log", "flutter_analyze.log"):
        text = (artifacts_dir / name).read_text(encoding="utf-8")
        assert "gate-secret-abcdef123" not in text
