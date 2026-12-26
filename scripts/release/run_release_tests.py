"""
Local pre-release test gate (CTO decision 2026-09-26: tests run locally only; GitHub only builds and publishes).

Runs the full backend pytest suite, THEN the Flutter suite (never both at once: this machine runs out of memory
otherwise), against the committed HEAD, and writes the result to .release/tests_<HEAD sha>.json. The /release-check
skill (check "Local tests") requires that file with 0 failed / 0 errors for the HEAD being released.

  python scripts/release/run_release_tests.py

Rules:
  - Refuses (exit 2) when tracked files outside .claude/ have uncommitted changes: the result must describe HEAD.
    Untracked files are ignored. HEAD must not change while the tests run.
  - Backend: `python -m pytest` with a scratch DATABASE_PATH and --junitxml; counts come from the XML.
  - Flutter: `flutter test --no-pub -j 2 --timeout 120s --reporter json` in frontend/; counts come from the testDone events.
  - Skipped tests are fine (environment-dependent). Any failed test, error or non-zero exit code fails the gate.

Result file: {sha, version, backend {total, passed, failed, errors, skipped, exit_code}, flutter {passed, failed,
skipped, exit_code}, finished_at}.  Exit code: 0 = all green, 1 = a suite failed, 2 = refused / cannot run.
"""
from __future__ import annotations

import argparse
import contextlib
import ctypes
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, Iterator, List, Optional, Sequence

PROJECT_DIR = Path(__file__).resolve().parents[2]
RESULT_DIR = ".release"
ALLOWED_DIRTY_PREFIXES = (".claude/",)
DEFAULT_HEAVY_LOCK_DIR = Path(r"F:\sorour_program\COORD\LOCKS")
HEAVY_LOCK_ENV = "IMPORTFLOW_HEAVY_LOCK"
MAX_FAILURE_SAMPLES = 50
_STILL_ACTIVE = 259
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_ERROR_ACCESS_DENIED = 5
_ERROR_INVALID_PARAMETER = 87
_LOCK_PID_RE = re.compile(r"(?m)^PID:\s*(\d+)\s*$")
_GUARD_LOCK_TIMEOUT_S = 5.0
_GUARD_LOCK_POLL_S = 0.05
# 4 workers on 31.8 GB RAM machines (override via FLUTTER_CONCURRENCY=2 on lower-memory hosts).
FLUTTER_CONCURRENCY = os.environ.get("FLUTTER_CONCURRENCY", "4")
# Parallel pytest workers via pytest-xdist when installed (set PYTEST_WORKERS=1 for serial).
PYTEST_WORKERS = os.environ.get("PYTEST_WORKERS", "6")
# A hung test fails fast with its name instead of stalling the gate.
FLUTTER_TEST_TIMEOUT = os.environ.get("FLUTTER_TEST_TIMEOUT", "120s")

Runner = Callable[..., "subprocess.CompletedProcess"]


class GateError(Exception):
    """The gate cannot run (dirty tree, git missing, ...): exit 2."""


# ─── heavy lock ───────────────────────────────────────────────────────────────

def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _utc_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def resolve_heavy_lock_path(project_dir: Path, lock_path: Optional[Path] = None) -> Path:
    if lock_path is not None:
        return Path(lock_path)
    env_override = os.environ.get(HEAVY_LOCK_ENV, "").strip()
    if env_override:
        return Path(env_override)
    if DEFAULT_HEAVY_LOCK_DIR.is_dir():
        return DEFAULT_HEAVY_LOCK_DIR / "heavy.lock"
    return project_dir / RESULT_DIR / "heavy.lock"


def _parse_lock_pid(text: str) -> Optional[int]:
    match = _LOCK_PID_RE.search(text)
    if not match:
        return None
    pid = int(match.group(1))
    return pid if pid > 0 else None


def _read_lock_text(lock_path: Path) -> Optional[str]:
    try:
        return lock_path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return None


def _is_pid_alive(pid: int) -> Optional[bool]:
    """Return True if alive, False if definitely dead, None if uncertain."""
    if pid <= 0:
        return False
    if os.name == "nt":
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        kernel32.GetExitCodeProcess.restype = wintypes.BOOL
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL

        handle = kernel32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            err = ctypes.get_last_error()
            if err == _ERROR_ACCESS_DENIED:
                return True
            if err == _ERROR_INVALID_PARAMETER:
                return False
            return None
        try:
            exit_code = wintypes.DWORD()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
                return None
            return exit_code.value == _STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)

    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return None
    return True


@contextlib.contextmanager
def _acquire_guard_lock(lock_path: Path, timeout_s: float = _GUARD_LOCK_TIMEOUT_S) -> Iterator[None]:
    """Serialize stale-lock inspection, archiving, and acquisition across processes."""
    guard_path = lock_path.with_name(f"{lock_path.name}.guard")
    try:
        guard_path.parent.mkdir(parents=True, exist_ok=True)
        fh = open(guard_path, "a+b")
    except OSError as exc:
        raise GateError(f"cannot open heavy lock guard {guard_path}: {exc}") from exc

    locked = False
    deadline = time.monotonic() + timeout_s
    try:
        if os.name == "nt":
            import msvcrt

            while True:
                try:
                    fh.seek(0)
                    msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
                    locked = True
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise GateError(f"heavy lock guard is busy (timed out): {guard_path}")
                    time.sleep(_GUARD_LOCK_POLL_S)
        else:
            import fcntl

            while True:
                try:
                    fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    locked = True
                    break
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        raise GateError(f"heavy lock guard is busy (timed out): {guard_path}")
                    time.sleep(_GUARD_LOCK_POLL_S)
                except OSError as exc:
                    raise GateError(f"cannot lock heavy lock guard {guard_path}: {exc}") from exc
        yield
    finally:
        if locked:
            try:
                if os.name == "nt":
                    import msvcrt

                    fh.seek(0)
                    msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
            except OSError:
                pass
        fh.close()


def _archive_stale_lock(lock_path: Path, pid: int) -> Path:
    archive_dir = lock_path.parent / "archive"
    try:
        archive_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise GateError(f"cannot create stale lock archive dir {archive_dir}: {exc}") from exc
    stamp = _utc_stamp()
    dest = archive_dir / f"{stamp}_PID{pid}_{lock_path.name}"
    suffix = 1
    while dest.exists():
        dest = archive_dir / f"{stamp}_{suffix}_PID{pid}_{lock_path.name}"
        suffix += 1
    try:
        os.replace(lock_path, dest)
    except FileNotFoundError:
        raise
    except (PermissionError, OSError) as exc:
        raise GateError(f"cannot archive stale heavy lock {lock_path} to {dest}: {exc}") from exc
    return dest


def acquire_heavy_lock(
    lock_path: Path,
    command: Optional[str] = None,
    session: str = "run_release_tests",
    pid: Optional[int] = None,
) -> int:
    """Atomically acquire `lock_path`. Refuses (GateError) on live/uncertain locks; archives dead-PID locks."""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    owner_pid = os.getpid() if pid is None else pid
    cmd_text = command or f"{sys.executable} scripts/release/run_release_tests.py"
    body = (
        f"Session: {session}\n"
        f"Command: {cmd_text}\n"
        f"AcquiredAtUtc: {_utc_now_iso()}\n"
        f"PID: {owner_pid}\n"
    ).encode("utf-8")

    with _acquire_guard_lock(lock_path):
        for _ in range(3):
            try:
                fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                owner_text = _read_lock_text(lock_path)
                if owner_text is None:
                    raise GateError(f"heavy lock already exists and is unreadable: {lock_path}")
                existing_pid = _parse_lock_pid(owner_text)
                if existing_pid is None:
                    raise GateError(
                        f"heavy lock exists without a valid PID (refusing to steal): {lock_path}\n{owner_text}"
                    )
                alive = _is_pid_alive(existing_pid)
                if alive is False:
                    try:
                        archived = _archive_stale_lock(lock_path, existing_pid)
                        print(
                            f"Recovered stale heavy lock (dead PID {existing_pid}); archived to {archived}",
                            flush=True,
                        )
                    except FileNotFoundError:
                        pass
                    continue
                if alive is True:
                    raise GateError(f"heavy lock is held by live PID {existing_pid}: {lock_path}\n{owner_text}")
                raise GateError(
                    f"heavy lock PID {existing_pid} state is uncertain (refusing to steal): {lock_path}\n{owner_text}"
                )
            try:
                written = 0
                while written < len(body):
                    written += os.write(fd, body[written:])
            except BaseException:
                os.close(fd)
                try:
                    lock_path.unlink()
                except OSError:
                    pass
                raise
            os.close(fd)
            return owner_pid

    raise GateError(f"could not acquire heavy lock after retries: {lock_path}")


def release_heavy_lock(lock_path: Path, expected_pid: Optional[int] = None) -> bool:
    """Remove `lock_path` only if its PID still matches `expected_pid`."""
    pid = os.getpid() if expected_pid is None else expected_pid
    if not lock_path.exists():
        return False
    with _acquire_guard_lock(lock_path):
        if not lock_path.exists():
            return False
        owner_text = _read_lock_text(lock_path)
        if owner_text is None:
            return False
        owner_pid = _parse_lock_pid(owner_text)
        if owner_pid != pid:
            print(
                f"WARNING: not releasing heavy lock {lock_path} (expected PID {pid}, found {owner_pid})",
                file=sys.stderr,
            )
            return False
        try:
            lock_path.unlink()
        except FileNotFoundError:
            return False
        return True


# ─── git ──────────────────────────────────────────────────────────────────────

def _git(project_dir: Path, *args: str) -> str:
    result = subprocess.run(["git", *args], cwd=project_dir, capture_output=True, text=True, timeout=60)
    if result.returncode != 0:
        raise GateError(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return result.stdout


def head_sha(project_dir: Path) -> str:
    return _git(project_dir, "rev-parse", "HEAD").strip()


def dirty_tracked_files(project_dir: Path) -> List[str]:
    """Tracked files with uncommitted changes (staged or not), except under .claude/."""
    out = _git(project_dir, "status", "--porcelain", "--untracked-files=no")
    dirty = []
    for line in out.splitlines():
        if len(line) < 4:
            continue
        path = line[3:].split(" -> ")[-1].strip().strip('"')
        if not path.startswith(ALLOWED_DIRTY_PREFIXES):
            dirty.append(path)
    return dirty


# ─── result parsing ───────────────────────────────────────────────────────────

def _first_line(text: Optional[str]) -> str:
    if not text:
        return ""
    for line in str(text).splitlines():
        stripped = line.strip()
        if stripped:
            return stripped
    return ""


def parse_junit(path: Path) -> Dict[str, int]:
    root = ET.parse(path).getroot()
    suites = [root] if root.tag == "testsuite" else list(root.iter("testsuite"))
    counts = {"total": 0, "failed": 0, "errors": 0, "skipped": 0}
    for suite in suites:
        counts["total"] += int(suite.get("tests", 0))
        counts["failed"] += int(suite.get("failures", 0))
        counts["errors"] += int(suite.get("errors", 0))
        counts["skipped"] += int(suite.get("skipped", 0))
    counts["passed"] = counts["total"] - counts["failed"] - counts["errors"] - counts["skipped"]
    return counts


def extract_junit_failures(path: Path, limit: int = MAX_FAILURE_SAMPLES) -> List[Dict[str, str]]:
    """Return up to `limit` failing/errored test cases from a pytest JUnit XML report."""
    root = ET.parse(path).getroot()
    failures: List[Dict[str, str]] = []
    for case in root.iter("testcase"):
        elem = case.find("failure")
        kind = "failure"
        if elem is None:
            elem = case.find("error")
            kind = "error"
        if elem is None:
            continue
        classname = (case.get("classname") or "").strip()
        name = (case.get("name") or "").strip()
        test_id = f"{classname}::{name}" if classname and name else (name or classname or "<unknown>")
        message = _first_line(elem.get("message")) or _first_line(elem.text) or kind
        failures.append({"test": test_id, "message": message})
        if len(failures) >= limit:
            break
    return failures


def parse_flutter_json(lines: Iterable[str]) -> Dict[str, int]:
    """Counts from `flutter test --reporter json` testDone events; hidden (loading/setup) entries are ignored."""
    counts = {"passed": 0, "failed": 0, "skipped": 0}
    for line in lines:
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict) or event.get("type") != "testDone" or event.get("hidden"):
            continue
        if event.get("skipped"):
            counts["skipped"] += 1
        elif event.get("result") == "success":
            counts["passed"] += 1
        else:
            counts["failed"] += 1
    return counts


def extract_flutter_failures(lines: Iterable[str], limit: int = MAX_FAILURE_SAMPLES) -> List[Dict[str, str]]:
    """Return up to `limit` failing/errored tests from `flutter test --reporter json` output."""
    test_names: Dict[Any, str] = {}
    test_errors: Dict[Any, str] = {}
    failures: List[Dict[str, str]] = []
    for line in lines:
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue
        event_type = event.get("type")
        if event_type == "testStart":
            test_info = event.get("test")
            if isinstance(test_info, dict) and "id" in test_info and test_info.get("name"):
                test_names[test_info["id"]] = str(test_info["name"])
        elif event_type == "error":
            test_id = event.get("testID")
            if test_id is not None and test_id not in test_errors:
                msg = _first_line(event.get("error"))
                if msg:
                    test_errors[test_id] = msg
        elif event_type == "testDone":
            if event.get("hidden") or event.get("skipped") or event.get("result") == "success":
                continue
            test_id = event.get("testID")
            name = (
                test_names.get(test_id)
                or (str(event["name"]) if event.get("name") else "")
                or (f"test #{test_id}" if test_id is not None else "<unknown>")
            )
            message = test_errors.get(test_id) or _first_line(event.get("error")) or str(event.get("result") or "failure")
            failures.append({"test": name, "message": message})
            if len(failures) >= limit:
                break
    return failures


# ─── suites ───────────────────────────────────────────────────────────────────

def pytest_xdist_args(env: Optional[Dict[str, str]] = None) -> List[str]:
    environ = os.environ if env is None else env
    raw = str(environ.get("PYTEST_WORKERS", PYTEST_WORKERS)).strip()
    if raw.lower() in ("0", "1", "off", "false", "none", ""):
        return []
    if importlib.util.find_spec("xdist") is None:
        return []
    return ["-n", raw, "--dist", "loadfile"]


def run_backend(project_dir: Path, scratch: Path, run: Runner) -> Dict[str, Any]:
    junit = scratch / "backend-junit.xml"
    env = dict(os.environ)
    env["DATABASE_PATH"] = str(scratch / "release_tests.db")  # never the repo DB
    env.setdefault("UPDATE_DATA_DIR", str(scratch / "updates"))
    xdist = pytest_xdist_args(env)
    mode = f"({' '.join(xdist)})" if xdist else "(serial)"
    print(f"== Backend: python -m pytest {mode} ==", flush=True)
    result = run(
        [sys.executable, "-m", "pytest", *xdist, "-q", "-W", "ignore", "-p", "no:cacheprovider", f"--junitxml={junit}"],
        cwd=project_dir, env=env,
    )
    if not junit.is_file():
        raise GateError(f"pytest wrote no JUnit report (exit code {result.returncode})")
    counts: Dict[str, Any] = parse_junit(junit)
    counts["exit_code"] = result.returncode
    failures = extract_junit_failures(junit)
    if failures:
        counts["failures"] = failures
    return counts


def run_flutter(project_dir: Path, scratch: Path, run: Runner) -> Dict[str, Any]:
    flutter = shutil.which("flutter")
    if not flutter:
        raise GateError("flutter is not on PATH")
    report = scratch / "flutter.jsonl"
    print(f"== Flutter: flutter test --no-pub -j {FLUTTER_CONCURRENCY} ==", flush=True)
    with open(report, "w", encoding="utf-8") as out:
        result = run(
            [flutter, "test", "--no-pub", "-j", FLUTTER_CONCURRENCY, "--timeout", FLUTTER_TEST_TIMEOUT, "--reporter", "json"],
            cwd=project_dir / "frontend", stdout=out, stderr=subprocess.STDOUT, text=True,
        )
    raw_lines = report.read_text(encoding="utf-8", errors="replace").splitlines()
    counts: Dict[str, Any] = parse_flutter_json(raw_lines)
    counts["exit_code"] = result.returncode
    failures = extract_flutter_failures(raw_lines)
    if failures:
        counts["failures"] = failures
    return counts


def suite_ok(counts: Dict[str, Any], total_key: str) -> bool:
    return (
        counts.get("exit_code") == 0
        and counts.get("failed", 0) == 0
        and counts.get("errors", 0) == 0
        and counts.get(total_key, 0) > 0
    )


def _print_failures(label: str, counts: Dict[str, Any]) -> None:
    failures = counts.get("failures") or []
    if not failures:
        return
    print(f"{label} failing tests (showing {len(failures)}):")
    for item in failures:
        msg = item.get("message", "")
        suffix = f" - {msg}" if msg else ""
        print(f"  - {item.get('test', '<unknown>')}{suffix}")


# ─── main ─────────────────────────────────────────────────────────────────────

def main(
    argv: Optional[Sequence[str]] = None,
    project_dir: Path = PROJECT_DIR,
    run: Runner = subprocess.run,
    lock_path: Optional[Path] = None,
) -> int:
    argparse.ArgumentParser(description="Local pre-release test gate (backend, then Flutter).").parse_args(argv)
    resolved_lock = resolve_heavy_lock_path(project_dir, lock_path)
    lock_acquired = False
    lock_owner_pid: Optional[int] = None
    try:
        dirty = dirty_tracked_files(project_dir)
        if dirty:
            shown = ", ".join(dirty[:10]) + (" ..." if len(dirty) > 10 else "")
            raise GateError(f"uncommitted changes to tracked files (commit or stash them first): {shown}")
        sha = head_sha(project_dir)
        version = json.loads((project_dir / "version.json").read_text(encoding="utf-8-sig")).get("version", "")
        print(f"Release tests for {sha[:12]} (version {version})", flush=True)

        lock_owner_pid = acquire_heavy_lock(resolved_lock)
        lock_acquired = True
        try:
            with tempfile.TemporaryDirectory(prefix="importflow_release_tests_") as tmp:
                scratch = Path(tmp)
                backend = run_backend(project_dir, scratch, run)
                flutter = run_flutter(project_dir, scratch, run)  # strictly after the backend suite
        finally:
            if lock_acquired:
                release_heavy_lock(resolved_lock, expected_pid=lock_owner_pid)

        if head_sha(project_dir) != sha or dirty_tracked_files(project_dir):
            raise GateError("HEAD or tracked files changed while the tests ran; run the gate again")
    except GateError as error:
        print(f"REFUSED: {error}", file=sys.stderr)
        return 2

    result = {
        "sha": sha,
        "version": version,
        "backend": backend,
        "flutter": flutter,
        "finished_at": _utc_now_iso(),
    }
    out_dir = project_dir / RESULT_DIR
    out_dir.mkdir(exist_ok=True)
    out_file = out_dir / f"tests_{sha}.json"
    out_file.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")

    ok_backend, ok_flutter = suite_ok(backend, "total"), suite_ok(flutter, "passed")
    print()
    print(f"Backend: {backend['passed']} passed, {backend['failed']} failed, {backend['errors']} errors, "
          f"{backend['skipped']} skipped (of {backend['total']}), exit {backend['exit_code']}  "
          f"-> {'OK' if ok_backend else 'FAIL'}")
    if not ok_backend:
        _print_failures("Backend", backend)
    print(f"Flutter: {flutter['passed']} passed, {flutter['failed']} failed, {flutter['skipped']} skipped, "
          f"exit {flutter['exit_code']}  -> {'OK' if ok_flutter else 'FAIL'}")
    if not ok_flutter:
        _print_failures("Flutter", flutter)
    print(f"Result written to {out_file.relative_to(project_dir).as_posix()}")
    return 0 if ok_backend and ok_flutter else 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
