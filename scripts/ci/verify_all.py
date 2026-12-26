#!/usr/bin/env python3
"""
Unified verification wrapper for ImportFlow ERP.

Wraps (without introducing any second lock):
  1. F:/sorour_program/COORD/run_safe.ps1 (owns heavy.lock and scratch DATABASE_PATH)
  2. scripts/ci/guardrails.py pr-gate
  3. Sharded backend pytest via tests/sharding.py (IMPORTFLOW_PYTEST_SHARD_*)
  4. flutter analyze --no-pub and flutter test --no-pub -j 2 --timeout 120s --reporter json
  5. Baseline comparison against scripts/ci/known_failures.json

Prints:
  - "مطابق" (exit 0) when pr-gate + analyze pass and failures are a subset of known temporary failures.
  - "زيادة: ..." (exit 1) when pr-gate/analyze fail or any new/unknown test failure appears.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Set, Tuple

PROJECT_DIR = Path(__file__).resolve().parents[2]
DEFAULT_RUN_SAFE = Path(r"F:\sorour_program\COORD\run_safe.ps1")
DEFAULT_KNOWN_FAILURES = Path("scripts/ci/known_failures.json")
DEFAULT_ARTIFACTS_DIR = Path(".release") / "verify_all_logs"
REDACTED = "***REDACTED***"

Runner = Callable[..., subprocess.CompletedProcess]

_SENSITIVE_ENV_PATTERN = re.compile(
    r"(SECRET|PASSWORD|PASSWD|TOKEN|API_?KEY|PRIVATE_?KEY|CREDENTIAL|WEBHOOK|ACCESS_?KEY|CLIENT_?SECRET|DATABASE_URL|DSN)",
    re.IGNORECASE,
)
_SECRET_PATTERNS: Sequence[Tuple[re.Pattern[str], str]] = (
    (
        re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?-----END [A-Z0-9 ]*PRIVATE KEY-----", re.DOTALL),
        REDACTED,
    ),
    (
        re.compile(r"(Authorization\s*:\s*Bearer\s+)[^\s,;]+", re.IGNORECASE),
        rf"\1{REDACTED}",
    ),
    (
        re.compile(
            r"\b(password|passwd|secret(?:_key)?|token|api_?key|private_?key|access_token|refresh_token|client_secret|webhook_secret)"
            r"\b(\s*[:=]\s*)([\"']?)[^\s,;\"'}\]]+\3",
            re.IGNORECASE,
        ),
        rf"\1\2\3{REDACTED}\3",
    ),
    (
        re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"),
        REDACTED,
    ),
    (
        re.compile(r"\b([a-zA-Z][a-zA-Z0-9+.-]*://[^:/\s@]+:)[^@/\s]+(@)"),
        rf"\1{REDACTED}\2",
    ),
    (
        re.compile(r"\b(sk-[A-Za-z0-9_-]{16,}|ghp_[A-Za-z0-9]{20,}|gho_[A-Za-z0-9]{20,}|ghs_[A-Za-z0-9]{20,}|AIza[0-9A-Za-z_-]{30,})\b"),
        REDACTED,
    ),
)


def _configure_stdio_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _redact_secrets(text: Optional[str], env: Optional[Mapping[str, str]] = None) -> str:
    """Redact environment secrets and inline credentials before printing or saving."""
    if not text:
        return ""
    redacted = text
    sensitive_values: Set[str] = set()
    for source in (os.environ, env or {}):
        for key, value in source.items():
            if not value or len(value.strip()) < 6 or not _SENSITIVE_ENV_PATTERN.search(key):
                continue
            sensitive_values.add(value)
            stripped = value.strip()
            if stripped != value:
                sensitive_values.add(stripped)
    for value in sorted(sensitive_values, key=len, reverse=True):
        redacted = redacted.replace(value, REDACTED)
    for pattern, replacement in _SECRET_PATTERNS:
        redacted = pattern.sub(replacement, redacted)
    return redacted


def _write_failure_log(
    artifacts_dir: Path,
    filename: str,
    sections: Sequence[Tuple[str, Optional[str]]],
    *,
    env: Optional[Mapping[str, str]] = None,
) -> Optional[Path]:
    """Save the complete redacted error output of a failed check or pytest shard."""
    log_path = artifacts_dir / filename
    chunks = [f"Saved at: {datetime.now(timezone.utc).isoformat()}"]
    for title, body in sections:
        chunks.append(f"\n===== {title} =====\n{_redact_secrets(body, env).rstrip()}\n")
    payload = "\n".join(chunks)
    try:
        artifacts_dir.mkdir(parents=True, exist_ok=True)
        log_path.write_text(payload, encoding="utf-8")
    except (OSError, ValueError) as exc:
        # Diagnostics must never replace the verification result.
        print(f"[warning] Cannot save {filename} ({type(exc).__name__})", file=sys.stderr)
        print(payload, file=sys.stderr)
        return None
    return log_path


def load_known_failures(path: Path) -> Dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    pytest_items = [
        item for item in data.get("pytest", [])
        if item.get("status") == "temporary" and item.get("id")
    ]
    flutter_items = [
        item for item in data.get("flutter", [])
        if item.get("status") == "temporary" and item.get("test_name")
    ]
    return {"raw": data, "pytest": pytest_items, "flutter": flutter_items}


def _classname_to_path(classname: str) -> str:
    """Convert pytest JUnit classname (e.g. tests.unit.test_foo or tests.unit.test_foo.Cls) to path."""
    parts = [p for p in classname.split(".") if p]
    if not parts:
        return ""
    # Walk from longest prefix down to find a file path or test_ module segment
    for i in range(len(parts), 0, -1):
        if parts[i - 1].startswith("test_"):
            return "/".join(parts[:i]) + ".py"
    return "/".join(parts) + ".py"


def extract_pytest_failures(junit_path: Path) -> List[str]:
    """Return sorted list of failed/errored pytest nodeids from a JUnit XML file."""
    if not junit_path.exists():
        return []
    root = ET.parse(junit_path).getroot()
    failures: List[str] = []
    for tc in root.iter("testcase"):
        if tc.find("failure") is None and tc.find("error") is None:
            continue
        classname = tc.get("classname", "")
        name = tc.get("name", "")
        file_attr = tc.get("file")
        if file_attr:
            file_part = file_attr.replace("\\", "/")
        else:
            file_part = _classname_to_path(classname)
        nodeid = f"{file_part}::{name}" if file_part else name
        failures.append(nodeid)
    return sorted(set(failures))


def extract_flutter_failures(lines: Iterable[str]) -> List[Dict[str, str]]:
    """Return failing Flutter tests [{file, test_name}] from `flutter test --reporter json` output."""
    suites: Dict[int, str] = {}
    tests: Dict[int, Dict[str, Any]] = {}
    failures: List[Dict[str, str]] = []
    seen: Set[Tuple[str, str]] = set()

    for raw in lines:
        line = raw.strip()
        if not line.startswith("{"):
            continue
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if not isinstance(ev, dict):
            continue
        ev_type = ev.get("type")
        if ev_type == "suite":
            suite = ev.get("suite") or {}
            sid = suite.get("id")
            spath = (suite.get("path") or "").replace("\\", "/")
            if "/test/" in spath:
                spath = "test/" + spath.split("/test/", 1)[1]
            if sid is not None:
                suites[sid] = spath
        elif ev_type == "testStart":
            test = ev.get("test") or {}
            tid = test.get("id")
            if tid is not None:
                tests[tid] = test
        elif ev_type == "testDone":
            if ev.get("hidden") or ev.get("skipped") or ev.get("result") == "success":
                continue
            tid = ev.get("testID")
            tmeta = tests.get(tid, {})
            tname = tmeta.get("name") or f"unknown_test_{tid}"
            sid = tmeta.get("suiteID")
            fpath = suites.get(sid, "")
            key = (fpath, tname)
            if key not in seen:
                seen.add(key)
                failures.append({"file": fpath, "test_name": tname})
    return failures


def _normalize_nodeid(nodeid: str) -> str:
    return nodeid.replace("\\", "/").strip()


def compare_failures(
    *,
    observed_pytest: Sequence[str],
    observed_flutter: Sequence[Dict[str, str]],
    known: Dict[str, Any],
    pr_gate_exit: int = 0,
    flutter_analyze_exit: int = 0,
    pytest_exit_codes: Sequence[int] = (),
    flutter_test_exit: int = 0,
) -> Dict[str, Any]:
    """Compare observed failures against known temporary failures; return verdict & details."""
    known_pytest_ids = {_normalize_nodeid(item["id"]) for item in known.get("pytest", [])}
    known_flutter_pairs = {
        (item.get("file", "").replace("\\", "/"), item["test_name"])
        for item in known.get("flutter", [])
    }
    known_flutter_names = {item["test_name"] for item in known.get("flutter", [])}

    norm_obs_pytest = [_normalize_nodeid(p) for p in observed_pytest]
    extra_pytest = [p for p in norm_obs_pytest if p not in known_pytest_ids]
    matched_pytest = [p for p in norm_obs_pytest if p in known_pytest_ids]

    extra_flutter: List[Dict[str, str]] = []
    matched_flutter: List[Dict[str, str]] = []
    for f in observed_flutter:
        fpath = f.get("file", "").replace("\\", "/")
        fname = f.get("test_name", "")
        if (fpath, fname) in known_flutter_pairs or (not fpath and fname in known_flutter_names):
            matched_flutter.append({"file": fpath, "test_name": fname})
        else:
            extra_flutter.append({"file": fpath, "test_name": fname})

    infra_errors: List[str] = []
    if pr_gate_exit != 0:
        infra_errors.append(f"guardrails pr-gate exit={pr_gate_exit}")
    if flutter_analyze_exit != 0:
        infra_errors.append(f"flutter analyze exit={flutter_analyze_exit}")
    # Pytest exit 1 is expected if temporary failures occurred, but exit >= 2 or exit 1 with 0 parsed failures is an error
    for idx, code in enumerate(pytest_exit_codes):
        if code not in (0, 1, 5):
            infra_errors.append(f"pytest shard {idx} exit={code}")
    if any(code == 1 for code in pytest_exit_codes) and not norm_obs_pytest:
        infra_errors.append("pytest exited 1 with no failing testcases parsed")
    if flutter_test_exit not in (0, 1):
        infra_errors.append(f"flutter test exit={flutter_test_exit}")
    if flutter_test_exit == 1 and not observed_flutter:
        infra_errors.append("flutter test exited 1 with no failing tests parsed")

    extra_count = len(extra_pytest) + len(extra_flutter) + len(infra_errors)
    is_match = extra_count == 0

    if is_match:
        status_line = (
            f"مطابق (known_temporary: pytest={len(matched_pytest)}/{len(known_pytest_ids)}, "
            f"flutter={len(matched_flutter)}/{len(known_flutter_pairs)})"
        )
        exit_code = 0
    else:
        parts: List[str] = []
        if extra_pytest:
            parts.append(f"pytest={len(extra_pytest)}")
        if extra_flutter:
            parts.append(f"flutter={len(extra_flutter)}")
        if infra_errors:
            parts.append(f"checks={len(infra_errors)}")
        status_line = f"زيادة: {extra_count} ({', '.join(parts)})"
        exit_code = 1

    return {
        "verdict": "مطابق" if is_match else "زيادة",
        "status_line": status_line,
        "exit_code": exit_code,
        "extra_pytest": extra_pytest,
        "extra_flutter": extra_flutter,
        "infra_errors": infra_errors,
        "matched_pytest": matched_pytest,
        "matched_flutter": matched_flutter,
    }


def build_run_safe_command(
    run_safe_path: Path,
    session: str,
    inner_cmd: Sequence[str],
    *,
    heavy: bool = False,
) -> List[str]:
    """Construct command delegating locking & temp DATABASE_PATH strictly to run_safe.ps1."""
    cmd = [
        "powershell",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(run_safe_path),
        "-Session",
        session,
    ]
    if heavy:
        cmd.append("-Heavy")
    cmd.append("--")
    cmd.extend(inner_cmd)
    return cmd


def _resolve_python_exe(project_dir: Path) -> str:
    venv_py = project_dir / ".venv" / "Scripts" / "python.exe"
    if venv_py.exists():
        return str(venv_py)
    main_repo_py = Path(r"F:\Sorour_Logistics\.venv\Scripts\python.exe")
    if main_repo_py.exists():
        return str(main_repo_py)
    return sys.executable


def _run_step(
    cmd: Sequence[str],
    *,
    cwd: Path,
    env: Optional[Dict[str, str]] = None,
    runner: Runner = subprocess.run,
    dry_run: bool = False,
) -> subprocess.CompletedProcess:
    display = _redact_secrets(" ".join(cmd), env)
    if dry_run:
        print(f"[dry-run] cwd={cwd} cmd={display}")
        return subprocess.CompletedProcess(cmd, 0, "", "")
    print(f"[run] {display}", flush=True)
    return runner(
        list(cmd),
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def run_verify_all(
    *,
    project_dir: Path,
    run_safe_path: Path,
    session: str,
    base_ref: str,
    shards: int,
    known_failures_path: Path,
    artifacts_dir: Optional[Path] = None,
    dry_run: bool = False,
    runner: Runner = subprocess.run,
) -> Dict[str, Any]:
    if not run_safe_path.exists() and not dry_run:
        raise FileNotFoundError(f"run_safe.ps1 not found: {run_safe_path}")

    known = load_known_failures(known_failures_path)
    py_exe = _resolve_python_exe(project_dir)
    logs_dir = artifacts_dir or (project_dir / DEFAULT_ARTIFACTS_DIR)
    failure_artifacts: List[str] = []

    # 1. guardrails.py pr-gate (non-heavy, wrapped in run_safe.ps1)
    pr_gate_cmd = build_run_safe_command(
        run_safe_path,
        session,
        [py_exe, "scripts/ci/guardrails.py", "pr-gate", "--base", base_ref],
        heavy=False,
    )
    pr_res = _run_step(pr_gate_cmd, cwd=project_dir, runner=runner, dry_run=dry_run)
    if pr_res.stdout:
        print(_redact_secrets(pr_res.stdout).rstrip())
    if pr_res.stderr:
        print(_redact_secrets(pr_res.stderr).rstrip(), file=sys.stderr)
    if not dry_run and pr_res.returncode != 0:
        log_path = _write_failure_log(
            logs_dir,
            "guardrails_pr_gate.log",
            [
                ("COMMAND", " ".join(pr_gate_cmd)),
                ("EXIT CODE", str(pr_res.returncode)),
                ("STDOUT", pr_res.stdout),
                ("STDERR", pr_res.stderr),
            ],
        )
        if log_path is not None:
            failure_artifacts.append(str(log_path))

    # 2. Sharded pytest via tests/sharding.py + run_safe.ps1 -Heavy
    observed_pytest: List[str] = []
    pytest_exit_codes: List[int] = []
    with tempfile.TemporaryDirectory(prefix="importflow_verify_") as tmp:
        tmp_dir = Path(tmp)
        for idx in range(shards):
            junit_xml = tmp_dir / f"pytest_shard_{idx}.xml"
            shard_env = dict(os.environ)
            shard_env["IMPORTFLOW_PYTEST_SHARD_INDEX"] = str(idx)
            shard_env["IMPORTFLOW_PYTEST_SHARD_TOTAL"] = str(shards)
            pytest_cmd = build_run_safe_command(
                run_safe_path,
                session,
                [
                    py_exe,
                    "-m",
                    "pytest",
                    "-q",
                    "-p",
                    "no:cacheprovider",
                    f"--junitxml={junit_xml}",
                ],
                heavy=True,
            )
            p_res = _run_step(pytest_cmd, cwd=project_dir, env=shard_env, runner=runner, dry_run=dry_run)
            pytest_exit_codes.append(p_res.returncode)
            if not dry_run:
                shard_failures = extract_pytest_failures(junit_xml)
                observed_pytest.extend(shard_failures)
                if p_res.returncode != 0 or shard_failures:
                    junit_text = junit_xml.read_text(encoding="utf-8", errors="replace") if junit_xml.exists() else ""
                    log_path = _write_failure_log(
                        logs_dir,
                        f"pytest_shard_{idx}.log",
                        [
                            ("COMMAND", " ".join(pytest_cmd)),
                            ("EXIT CODE", str(p_res.returncode)),
                            ("FAILED TESTS", "\n".join(shard_failures)),
                            ("STDOUT", p_res.stdout),
                            ("STDERR", p_res.stderr),
                            ("JUNIT XML", junit_text),
                        ],
                        env=shard_env,
                    )
                    if log_path is not None:
                        failure_artifacts.append(str(log_path))

    # 3. flutter analyze --no-pub (non-heavy, wrapped in run_safe.ps1)
    frontend_dir = project_dir / "frontend"
    analyze_cmd = build_run_safe_command(
        run_safe_path,
        session,
        ["flutter", "analyze", "--no-pub"],
        heavy=False,
    )
    a_res = _run_step(analyze_cmd, cwd=frontend_dir, runner=runner, dry_run=dry_run)
    if a_res.stdout:
        print(_redact_secrets(a_res.stdout).rstrip())
    if a_res.stderr:
        print(_redact_secrets(a_res.stderr).rstrip(), file=sys.stderr)
    if not dry_run and a_res.returncode != 0:
        log_path = _write_failure_log(
            logs_dir,
            "flutter_analyze.log",
            [
                ("COMMAND", " ".join(analyze_cmd)),
                ("EXIT CODE", str(a_res.returncode)),
                ("STDOUT", a_res.stdout),
                ("STDERR", a_res.stderr),
            ],
        )
        if log_path is not None:
            failure_artifacts.append(str(log_path))

    # 4. flutter test --no-pub -j 2 --timeout 120s --reporter json (-Heavy, wrapped in run_safe.ps1)
    ftest_cmd = build_run_safe_command(
        run_safe_path,
        session,
        ["flutter", "test", "--no-pub", "-j", "2", "--timeout", "120s", "--reporter", "json"],
        heavy=True,
    )
    ft_res = _run_step(ftest_cmd, cwd=frontend_dir, runner=runner, dry_run=dry_run)
    observed_flutter = [] if dry_run else extract_flutter_failures((ft_res.stdout or "").splitlines())
    if not dry_run and ft_res.returncode != 0:
        if ft_res.stderr:
            print(_redact_secrets(ft_res.stderr).rstrip(), file=sys.stderr)
        log_path = _write_failure_log(
            logs_dir,
            "flutter_test.log",
            [
                ("COMMAND", " ".join(ftest_cmd)),
                ("EXIT CODE", str(ft_res.returncode)),
                ("FAILED TESTS", "\n".join(f"{f['file']} :: {f['test_name']}" for f in observed_flutter)),
                ("STDOUT", ft_res.stdout),
                ("STDERR", ft_res.stderr),
            ],
        )
        if log_path is not None:
            failure_artifacts.append(str(log_path))

    report = compare_failures(
        observed_pytest=observed_pytest,
        observed_flutter=observed_flutter,
        known=known,
        pr_gate_exit=pr_res.returncode,
        flutter_analyze_exit=a_res.returncode,
        pytest_exit_codes=pytest_exit_codes,
        flutter_test_exit=ft_res.returncode,
    )
    report["dry_run"] = dry_run
    report["shards"] = shards
    report["failure_artifacts"] = failure_artifacts
    return report


def main(argv: Optional[Sequence[str]] = None) -> int:
    _configure_stdio_utf8()
    parser = argparse.ArgumentParser(description="Run ImportFlow verification suite and compare against known_failures.json.")
    parser.add_argument("--session", default="A", choices=["A", "B", "C"], help="Session ID for run_safe.ps1")
    parser.add_argument("--base", default="main", help="Base ref for guardrails.py pr-gate")
    parser.add_argument("--shards", type=int, default=4, help="Number of pytest shards (tests/sharding.py)")
    parser.add_argument("--known-failures", type=Path, default=PROJECT_DIR / DEFAULT_KNOWN_FAILURES)
    parser.add_argument("--run-safe", type=Path, default=DEFAULT_RUN_SAFE)
    parser.add_argument(
        "--artifacts-dir",
        type=Path,
        default=PROJECT_DIR / DEFAULT_ARTIFACTS_DIR,
        help="Directory for full redacted failure logs (default: .release/verify_all_logs)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Print wrapped commands without executing heavy suites")
    parser.add_argument("--json", dest="json_out", type=Path, help="Optional path to write JSON summary")
    args = parser.parse_args(argv)

    if args.shards < 1:
        print("verify_all: --shards must be >= 1", file=sys.stderr)
        return 2

    try:
        report = run_verify_all(
            project_dir=PROJECT_DIR,
            run_safe_path=args.run_safe,
            session=args.session,
            base_ref=args.base,
            shards=args.shards,
            known_failures_path=args.known_failures,
            artifacts_dir=args.artifacts_dir,
            dry_run=args.dry_run,
        )
    except FileNotFoundError as exc:
        print(f"verify_all error: {exc}", file=sys.stderr)
        return 2

    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(report["status_line"])
    for item in report["extra_pytest"]:
        print(_redact_secrets(f"  + pytest: {item}"))
    for item in report["extra_flutter"]:
        print(_redact_secrets(f"  + flutter: {item['file']} :: {item['test_name']}"))
    for err in report["infra_errors"]:
        print(f"  + check: {err}")
    for log_path in report.get("failure_artifacts", []):
        print(f"  + full error log: {log_path}")

    return int(report["exit_code"])


if __name__ == "__main__":
    sys.exit(main())
