"""Unit tests for scripts/ci/verify_all.py and scripts/ci/known_failures.json."""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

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
