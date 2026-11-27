#!/usr/bin/env python3
"""
ImportFlow ERP — Pre-Deploy & Pre-Release Unified Verification Gate (R-04, R-05, R-06).

Zero-Tolerance Programmatic Gate verifying the 10 critical operational, architectural,
and security items across separate deployment tracks (--target backend | client),
blocking CI/CD pipelines before packaging and release publishing.

NO WAIVERS. NO EXCEPTIONS. Statuses are strictly PASS or FAIL.
Missing tools or missing build artifacts FAIL immediately with actionable details.

Usage:
    python scripts/ci/pre_deploy_gate.py --target backend [--json dist/gate-backend-report.json]
    python scripts/ci/pre_deploy_gate.py --target client  [--json dist/gate-client-report.json]

Exit codes:
    0 = All 10 checks verified PASS with real execution evidence.
    1 = Any check FAIL (blocking release/PR).
    2 = Usage, argument, or environmental invocation error.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

PROJECT_DIR = Path(__file__).resolve().parents[2]
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

from scripts.ci.gate_checks.base import CheckResult, GateUsageError, Status
from scripts.ci.gate_checks.backend_checks import BackendGateChecker
from scripts.ci.gate_checks.client_checks import ClientGateChecker
from scripts.ci.gate_checks.secrets import check_secrets


class PreDeployGate:
    def __init__(
        self,
        project_dir: Path,
        target: str,
        runner: Callable[..., subprocess.CompletedProcess] = subprocess.run,
        **kwargs: Any,
    ):
        self.project_dir = project_dir
        self.target = target.lower().strip() if target else ""
        self._runner = runner

        # Zero-tolerance: reject any attempt to pass skip / reason / waiver mechanisms
        if kwargs.get("skipped_items") or kwargs.get("skip"):
            raise GateUsageError(
                "Zero-Tolerance Gate: check waivers and skips are strictly prohibited. "
                "Every check must execute and evaluate to PASS or FAIL."
            )

        if self.target not in ("backend", "client"):
            raise GateUsageError(f"Invalid target '{self.target}'. Must be 'backend' or 'client'.")

        self.backend_checker = BackendGateChecker(project_dir=self.project_dir, runner=self._runner)
        self.client_checker = ClientGateChecker(project_dir=self.project_dir, runner=self._runner)

    @property
    def runner(self) -> Callable[..., subprocess.CompletedProcess]:
        return self._runner

    @runner.setter
    def runner(self, value: Callable[..., subprocess.CompletedProcess]) -> None:
        self._runner = value
        if hasattr(self, "backend_checker"):
            self.backend_checker.runner = value
        if hasattr(self, "client_checker"):
            self.client_checker.runner = value

    @runner.deleter
    def runner(self) -> None:
        self._runner = subprocess.run
        if hasattr(self, "backend_checker"):
            self.backend_checker.runner = subprocess.run
        if hasattr(self, "client_checker"):
            self.client_checker.runner = subprocess.run

    # ──────────────────────────────────────────────────────────────────────────
    # Check Dispatchers (Preserving direct method callable interface)
    # ──────────────────────────────────────────────────────────────────────────

    def check_env_vars(self) -> CheckResult:
        if self.target == "backend":
            return self.backend_checker.check_env_vars()
        return self.client_checker.check_env_vars()

    def check_secrets(self) -> CheckResult:
        return check_secrets(self.project_dir, self.target, self.runner)

    def check_debug_mode(self) -> CheckResult:
        if self.target == "backend":
            return self.backend_checker.check_debug_mode()
        return self.client_checker.check_debug_mode()

    def check_migrations(self) -> CheckResult:
        if self.target == "backend":
            return self.backend_checker.check_migrations()
        return self.client_checker.check_migrations()

    def check_security(self) -> CheckResult:
        if self.target == "backend":
            return self.backend_checker.check_security()
        return self.client_checker.check_security()

    def check_validation(self) -> CheckResult:
        if self.target == "backend":
            return self.backend_checker.check_validation()
        return self.client_checker.check_validation()

    def check_https(self) -> CheckResult:
        if self.target == "backend":
            return self.backend_checker.check_https()
        return self.client_checker.check_https()

    def check_logging(self) -> CheckResult:
        if self.target == "backend":
            return self.backend_checker.check_logging()
        return self.client_checker.check_logging()

    def check_monitoring(self) -> CheckResult:
        if self.target == "backend":
            return self.backend_checker.check_monitoring()
        return self.client_checker.check_monitoring()

    def check_rollback(self) -> CheckResult:
        if self.target == "backend":
            return self.backend_checker.check_rollback()
        return self.client_checker.check_rollback()

    def run_all(self) -> List[CheckResult]:
        return [
            self.check_env_vars(),
            self.check_secrets(),
            self.check_debug_mode(),
            self.check_migrations(),
            self.check_security(),
            self.check_validation(),
            self.check_https(),
            self.check_logging(),
            self.check_monitoring(),
            self.check_rollback(),
        ]


def format_table(results: List[CheckResult], target: str) -> str:
    lines = [
        "",
        "==========================================================================================",
        f"        IMPORTFLOW ZERO-TOLERANCE PRE-DEPLOY GATE REPORT [TARGET: {target.upper()}]",
        "==========================================================================================",
        f"{'#':<3} | {'Check':<32} | {'Status':<14} | {'Details / Reason'}",
        "----+----------------------------------+----------------+-----------------------------------------"
    ]

    status_symbols = {
        Status.PASS: "[ PASS ]",
        Status.FAIL: "[ FAIL ]",
    }

    for idx, r in enumerate(results, 1):
        sym = status_symbols.get(r.status, f"[ {r.status} ]")
        # Full untruncated details string
        clean_details = r.details.replace("\r\n", " ").replace("\n", " ")
        lines.append(f"{idx:<3} | {r.name:<32} | {sym:<14} | {clean_details}")

    lines.append("------------------------------------------------------------------------------------------")

    counts = {s: sum(1 for r in results if r.status == s) for s in Status}
    all_passed = (counts[Status.FAIL] == 0 and counts[Status.PASS] == len(results))
    verdict = "PASSED" if all_passed else "FAILED (BLOCKING)"

    lines.append(
        f"Summary: PASS={counts[Status.PASS]}, FAIL={counts[Status.FAIL]} (Strict: True [Zero-Tolerance])"
    )
    lines.append(f"FINAL VERDICT: {verdict}")
    lines.append("==========================================================================================")
    lines.append("")
    return "\n".join(lines)


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--target", required=True, choices=["backend", "client"], help="Deployment track to verify")
    parser.add_argument("--json", dest="json_path", type=Path, help="Path to write JSON execution report")
    parser.add_argument("--strict", action="store_true", help="Strict zero-tolerance mode (always enabled)")
    parser.add_argument("--skip", action="append", default=[], help=argparse.SUPPRESS)
    parser.add_argument("--reason", default="", help=argparse.SUPPRESS)

    args = parser.parse_args(argv)

    if args.skip or args.reason:
        print(
            "GateUsageError: Check waivers and skips (--skip / --reason) are strictly prohibited. "
            "Under Zero-Tolerance rules, every check must execute and evaluate to PASS or FAIL.",
            file=sys.stderr,
        )
        return 2

    start_gate_time = time.monotonic()
    try:
        gate = PreDeployGate(
            project_dir=PROJECT_DIR,
            target=args.target,
        )
        results = gate.run_all()
    except GateUsageError as exc:
        print(f"pre_deploy_gate error: {exc}", file=sys.stderr)
        return 2

    total_duration = time.monotonic() - start_gate_time

    # Print summary table
    print(format_table(results, args.target))

    # Export JSON report with full per-check evidence
    counts = {s.value: sum(1 for r in results if r.status == s) for s in Status}
    all_passed = (counts.get("FAIL", 0) == 0 and counts.get("PASS", 0) == len(results))

    report_data = {
        "target": args.target,
        "strict": True,
        "zero_tolerance": True,
        "verdict": "PASSED" if all_passed else "FAILED (BLOCKING)",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "total_duration_seconds": round(total_duration, 3),
        "counts": counts,
        "results": [
            {
                "item_id": r.item_id,
                "name": r.name,
                "status": r.status.value,
                "details": r.details,
                "evidence": r.evidence,
                "command": r.command,
                "exit_code": r.exit_code,
                "output_excerpt": r.output_excerpt,
                "duration_seconds": round(r.duration_seconds, 3),
                "reused_from": r.reused_from,
            }
            for r in results
        ],
    }

    if args.json_path:
        args.json_path.parent.mkdir(parents=True, exist_ok=True)
        args.json_path.write_text(json.dumps(report_data, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"Report exported to: {args.json_path}")

    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
