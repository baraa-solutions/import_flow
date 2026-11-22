"""
Dependency Vulnerability Audit Runner (R-03 Enforcement).
Executes pip-audit on requirements.txt, enforcing blocking security standards for CI/CD and Releases.
Reads exceptions from .pip-audit-exceptions.json with strict expiration date validation.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
REQUIREMENTS_FILE = PROJECT_ROOT / "requirements.txt"
EXCEPTIONS_FILE = PROJECT_ROOT / ".pip-audit-exceptions.json"


def load_active_exceptions(exceptions_path: Path) -> list[str]:
    """Loads active unexpired vulnerability IDs to ignore. Rejects and reports expired exceptions."""
    if not exceptions_path.exists():
        return []

    try:
        with open(exceptions_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as exc:
        print(f"ERROR: Could not parse exceptions file {exceptions_path}: {exc}", file=sys.stderr)
        sys.exit(2)

    exceptions = data.get("exceptions", [])
    now_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    ignored_vulns: list[str] = []

    for entry in exceptions:
        vuln_id = entry.get("id", "").strip()
        package = entry.get("package", "").strip()
        reason = entry.get("reason", "").strip()
        expires_at = entry.get("expires_at", "").strip()

        if not vuln_id or not expires_at or not reason:
            print(f"WARNING: Malformed exception entry ignored (must have id, reason, expires_at): {entry}", file=sys.stderr)
            continue

        if expires_at < now_date:
            print(
                f"SECURITY ALERT (EXPIRED EXCEPTION): Vulnerability {vuln_id} ({package}) expired on {expires_at}. "
                f"Exception rejected; this vulnerability will NOT be ignored! Reason was: {reason}",
                file=sys.stderr,
            )
            continue

        print(f"AUDIT IGNORE: Ignoring {vuln_id} ({package}) until {expires_at}. Reason: {reason}")
        ignored_vulns.append(vuln_id)

    return ignored_vulns


def run_audit(requirements_path: Path, exceptions_path: Path) -> int:
    if not requirements_path.exists():
        print(f"ERROR: Requirements file not found at {requirements_path}", file=sys.stderr)
        return 2

    ignored_vulns = load_active_exceptions(exceptions_path)

    cmd = [
        sys.executable,
        "-m",
        "pip_audit",
        "-r",
        str(requirements_path),
    ]

    for vuln_id in ignored_vulns:
        cmd.extend(["--ignore-vuln", vuln_id])

    print(f"Running dependency security audit: {' '.join(cmd)}")
    result = subprocess.run(cmd, cwd=PROJECT_ROOT)
    return result.returncode


if __name__ == "__main__":
    sys.exit(run_audit(REQUIREMENTS_FILE, EXCEPTIONS_FILE))
