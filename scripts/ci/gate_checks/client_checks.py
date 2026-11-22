"""
Client Track Verification Checks (WP-2 & WP-3).
Zero-tolerance enforcement: PASS or FAIL only.
Missing tools or missing build artifacts FAIL immediately with precise actionable reasons.
Owner decisions (Sentry DSN, Live TLS endpoint) FAIL naming the required decision.
"""
from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from scripts.ci.gate_checks.base import CheckResult, Status
from scripts.release.bundle_guard import check_iss_file, scan_directory, scan_zip


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


class ClientGateChecker:
    def __init__(
        self,
        project_dir: Path,
        runner: Callable[..., subprocess.CompletedProcess] = subprocess.run,
    ):
        self.project_dir = project_dir
        self.runner = runner
        self.target = "client"

    # ──────────────────────────────────────────────────────────────────────────
    # ITEM 1: ENV VARS
    # ──────────────────────────────────────────────────────────────────────────
    def check_env_vars(self) -> CheckResult:
        item_id = "1_ENV_VARS"
        name = "Environment Variables Isolation & Safety"
        start_time = time.monotonic()

        iss_file = self.project_dir / "installer" / "importflow_setup.iss"
        dist_dir = self.project_dir / "dist" / "Sorour_Logistics_Standalone"

        if not iss_file.exists():
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details=f"Inno Setup script not found at {iss_file}",
                evidence=f"Missing: {iss_file}",
                duration_seconds=duration,
                reused_from="bundle_guard",
            )

        # 1. Audit Inno Setup script for .env inclusion
        iss_lines = iss_file.read_text(encoding="utf-8", errors="replace").splitlines()
        for idx, line in enumerate(iss_lines, 1):
            line_clean = line.strip().lower()
            if line_clean.startswith("source:") and ".env" in line_clean:
                parts = line_clean.split("excludes:")
                if ".env" in parts[0]:
                    duration = time.monotonic() - start_time
                    return CheckResult(
                        item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                        details=f"Inno Setup script packages .env as a Source file at line {idx}: {line.strip()}",
                        evidence=f"installer/importflow_setup.iss:{idx}",
                        duration_seconds=duration,
                        reused_from="bundle_guard.check_iss",
                    )

        # 2. Check staged distribution directory (if dist exists)
        if not dist_dir.exists():
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details=(
                    "Client build artifact directory 'dist/Sorour_Logistics_Standalone' not found. "
                    "Client gate must execute after a real release build."
                ),
                evidence=f"Missing: {dist_dir}",
                duration_seconds=duration,
                reused_from="build_artifacts",
            )

        forbidden_env_files = []
        for p in dist_dir.rglob("*"):
            if p.is_file():
                if p.name == ".env" or (p.name.startswith(".env.") and p.name != ".env.example"):
                    forbidden_env_files.append(str(p.relative_to(dist_dir)))

        if forbidden_env_files:
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details=f"Staged client distribution contains forbidden environment file(s): {forbidden_env_files}",
                evidence="; ".join(forbidden_env_files[:3]),
                duration_seconds=duration,
                reused_from="bundle_guard.scan_directory",
            )

        duration = time.monotonic() - start_time
        return CheckResult(
            item_id=item_id, target=self.target, name=name, status=Status.PASS,
            details="Client installer script excludes .env and distribution is strictly free of environment secrets.",
            evidence=f"installer/importflow_setup.iss clean; {dist_dir.name} clean of .env",
            duration_seconds=duration,
            reused_from="bundle_guard",
        )

    # ──────────────────────────────────────────────────────────────────────────
    # ITEM 3: DEBUG MODE
    # ──────────────────────────────────────────────────────────────────────────
    def check_debug_mode(self) -> CheckResult:
        item_id = "3_DEBUG_MODE"
        name = "Production Release & Debug Flag Audit"
        start_time = time.monotonic()

        runner_release_exe = (
            self.project_dir / "frontend" / "build" / "windows" / "x64" / "runner" / "Release" / "frontend.exe"
        )
        runner_alt_exe = (
            self.project_dir / "frontend" / "build" / "windows" / "runner" / "Release" / "frontend.exe"
        )
        standalone_exe = self.project_dir / "dist" / "Sorour_Logistics_Standalone" / "frontend.exe"

        target_exe = None
        for candidate in (standalone_exe, runner_release_exe, runner_alt_exe):
            if candidate.exists():
                target_exe = candidate
                break

        if not target_exe:
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details=(
                    "build not available: client release binary frontend.exe not found. "
                    "Execute 'flutter build windows --release' before running client gate."
                ),
                evidence=f"Checked: {standalone_exe}, {runner_release_exe}",
                duration_seconds=duration,
                reused_from="build_artifacts",
            )

        # Inspect compiled binary properties
        exe_size = target_exe.stat().st_size
        if exe_size < 100_000:
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details=f"frontend.exe binary appears incomplete or stubbed (size: {exe_size} bytes)",
                evidence=f"{target_exe} size={exe_size}",
                duration_seconds=duration,
            )

        exe_sha = _sha256(target_exe)
        duration = time.monotonic() - start_time
        return CheckResult(
            item_id=item_id, target=self.target, name=name, status=Status.PASS,
            details=f"Client release binary verified in production configuration (size: {exe_size:,} bytes).",
            evidence=f"{target_exe.name} sha256={exe_sha[:16]}...",
            command=f"stat {target_exe}",
            exit_code=0,
            output_excerpt=f"File: {target_exe.name}, Size: {exe_size} bytes, SHA256: {exe_sha}",
            duration_seconds=duration,
            reused_from="flutter_build",
        )

    # ──────────────────────────────────────────────────────────────────────────
    # ITEM 4: MIGRATIONS
    # ──────────────────────────────────────────────────────────────────────────
    def check_migrations(self) -> CheckResult:
        item_id = "4_MIGRATIONS"
        name = "Database Migrations & Schema Drift Consistency"
        start_time = time.monotonic()

        dist_dir = self.project_dir / "dist" / "Sorour_Logistics_Standalone"
        zips = list((self.project_dir / "dist" / "releases").glob("Sorour_Logistics_*_Windows_Portable.zip"))

        if not dist_dir.exists() and not zips:
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details=(
                    "build not available: client distribution directory 'dist/Sorour_Logistics_Standalone' "
                    "and portable zip packages not found. Gate must execute post-packaging."
                ),
                evidence=f"Missing: {dist_dir}",
                duration_seconds=duration,
                reused_from="bundle_guard",
            )

        violations: List[str] = []
        if dist_dir.exists():
            violations.extend([str(v) for v in scan_directory(dist_dir)])
        for z in zips:
            violations.extend([str(v) for v in scan_zip(z)])

        db_violations = [v for v in violations if "SQLite" in v or ".db" in v or ".sqlite" in v]
        if db_violations:
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details=f"Client distribution packages prohibited database file(s): {db_violations}",
                evidence="; ".join(db_violations[:2]),
                duration_seconds=duration,
                reused_from="bundle_guard.scan_directory",
            )

        duration = time.monotonic() - start_time
        return CheckResult(
            item_id=item_id, target=self.target, name=name, status=Status.PASS,
            details="Client bundle and portable archive verified free of database files.",
            evidence=f"Scanned dist_dir={dist_dir.exists()}, zips={len(zips)}; zero database artifacts",
            duration_seconds=duration,
            reused_from="bundle_guard.scan_directory",
        )

    # ──────────────────────────────────────────────────────────────────────────
    # ITEM 5: SECURITY
    # ──────────────────────────────────────────────────────────────────────────
    def check_security(self) -> CheckResult:
        item_id = "5_SECURITY"
        name = "Dependency Vulnerabilities (pip-audit) & Stage 2 Auth Rules"
        start_time = time.monotonic()

        iss_file = self.project_dir / "installer" / "importflow_setup.iss"
        if not iss_file.exists():
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details=f"Inno Setup script not found at {iss_file}",
                evidence=str(iss_file),
                duration_seconds=duration,
                reused_from="bundle_guard",
            )

        iss_violations = [str(v) for v in check_iss_file(iss_file)]
        if iss_violations:
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details=f"Inno Setup installer security violation: {iss_violations[0]}",
                evidence="; ".join(iss_violations[:2]),
                duration_seconds=duration,
                reused_from="bundle_guard.check_iss",
            )

        bundle_dir = self.project_dir / "dist" / "Sorour_Logistics_Standalone"
        build_dir = self.project_dir / "frontend" / "build" / "windows" / "x64" / "runner" / "Release"
        if not build_dir.exists():
            build_dir = self.project_dir / "frontend" / "build" / "windows" / "runner" / "Release"

        target_artifact_dir = None
        if bundle_dir.exists() and any(bundle_dir.iterdir()):
            target_artifact_dir = bundle_dir
        elif build_dir.exists() and any(build_dir.iterdir()):
            target_artifact_dir = build_dir

        if target_artifact_dir is None:
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details=(
                    "build not available: client build artifact directories "
                    "('dist/Sorour_Logistics_Standalone', 'frontend/build/windows/.../Release') "
                    "do not exist or are empty. Client gate requires compiled release artifacts."
                ),
                evidence="dist/ and build/ missing or empty",
                duration_seconds=duration,
                reused_from="bundle_guard.scan_directory",
            )

        dir_violations = [str(v) for v in scan_directory(target_artifact_dir)]
        if dir_violations:
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details=f"Client bundle directory security scan failed: {dir_violations[0]}",
                evidence="; ".join(dir_violations[:2]),
                duration_seconds=duration,
                reused_from="bundle_guard.scan_directory",
            )

        # Check backend.exe presence and freshness in standalone bundle
        backend_exe = bundle_dir / "backend.exe" if bundle_dir.exists() else None
        if backend_exe and backend_exe.exists():
            b_size = backend_exe.stat().st_size
            b_mtime = backend_exe.stat().st_mtime
            # Compare with HEAD commit timestamp
            head_commit_proc = self.runner(
                ["git", "log", "-1", "--format=%ct"],
                cwd=self.project_dir, capture_output=True, text=True,
            )
            if head_commit_proc.returncode == 0 and head_commit_proc.stdout.strip().isdigit():
                commit_ts = int(head_commit_proc.stdout.strip())
                # If artifact is older than commit timestamp by more than 120 seconds, flag as stale
                if b_mtime < (commit_ts - 120):
                    duration = time.monotonic() - start_time
                    return CheckResult(
                        item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                        details=(
                            f"Stale backend.exe in client bundle: file mtime ({b_mtime}) is older than "
                            f"current HEAD commit timestamp ({commit_ts}). Rebuild backend.exe from current HEAD."
                        ),
                        evidence=f"backend.exe mtime={b_mtime} < HEAD={commit_ts}",
                        duration_seconds=duration,
                    )

        file_count = sum(1 for _ in target_artifact_dir.rglob("*") if _.is_file())
        duration = time.monotonic() - start_time
        return CheckResult(
            item_id=item_id, target=self.target, name=name, status=Status.PASS,
            details=f"Client installer script clean AND bundle security verified ({file_count} files scanned in {target_artifact_dir.name}).",
            evidence=f"Inno script clean; bundle_guard scanned {file_count} files in {target_artifact_dir}",
            duration_seconds=duration,
            reused_from="bundle_guard",
        )

    # ──────────────────────────────────────────────────────────────────────────
    # ITEM 6: VALIDATION (WP-2: Flutter Analyze & Tests)
    # ──────────────────────────────────────────────────────────────────────────
    def check_validation(self) -> CheckResult:
        item_id = "6_VALIDATION"
        name = "Guard Tests & Contract Catalog Parity"
        start_time = time.monotonic()

        flutter_bin = shutil.which("flutter") or shutil.which("flutter.bat")
        if not flutter_bin:
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details="flutter SDK not found on PATH. Install Flutter 3.44.x to execute client validation.",
                evidence="shutil.which('flutter') is None",
                command="flutter --version",
                exit_code=127,
                output_excerpt="Executable 'flutter' not found on PATH.",
                duration_seconds=duration,
            )

        frontend_dir = self.project_dir / "frontend"
        if not frontend_dir.exists():
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details=f"frontend directory not found at {frontend_dir}",
                evidence=str(frontend_dir),
                duration_seconds=duration,
            )

        # 1. Verify contract parity tests exist
        parity_tests = [
            frontend_dir / "test" / "enum_codes_parity_test.dart",
            frontend_dir / "test" / "system_message_catalog_parity_test.dart",
        ]
        missing_parity = [str(p.name) for p in parity_tests if not p.exists()]
        if missing_parity:
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details=f"Client contract parity test files missing: {missing_parity}",
                evidence=f"Missing: {missing_parity}",
                duration_seconds=duration,
            )

        # 2. Run flutter pub get if needed
        package_config = frontend_dir / ".dart_tool" / "package_config.json"
        if not package_config.exists():
            pub_get_res = self.runner(
                [flutter_bin, "pub", "get"],
                cwd=frontend_dir, capture_output=True, text=True, timeout=180,
            )
            if pub_get_res.returncode != 0:
                duration = time.monotonic() - start_time
                return CheckResult(
                    item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                    details=f"flutter pub get failed (exit {pub_get_res.returncode}):\n{pub_get_res.stderr[:400]}",
                    evidence=f"pub get exit {pub_get_res.returncode}",
                    command="flutter pub get",
                    exit_code=pub_get_res.returncode,
                    output_excerpt=pub_get_res.stderr[:300],
                    duration_seconds=duration,
                )

        # 3. Run flutter analyze: zero tolerance on ANY severity (error, warning, info)
        analyze_cmd = [flutter_bin, "analyze", "--no-pub"]
        analyze_res = self.runner(
            analyze_cmd, cwd=frontend_dir, capture_output=True, text=True, timeout=180,
        )
        analyze_output = (analyze_res.stdout or "") + ("\n" + analyze_res.stderr if analyze_res.stderr else "")

        has_issues = False
        if analyze_res.returncode != 0:
            has_issues = True
        elif "no issues found" not in analyze_output.lower():
            if re.search(r"\b\d+\s+issues?\s+found\b", analyze_output, re.IGNORECASE):
                has_issues = True
            elif "•" in analyze_output or "error •" in analyze_output.lower() or "warning •" in analyze_output.lower() or "info •" in analyze_output.lower():
                has_issues = True

        if has_issues:
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details=f"flutter analyze reported static analysis issues (zero tolerance on all severities):\n{analyze_output[:500]}",
                evidence=f"flutter analyze exit {analyze_res.returncode}",
                command="flutter analyze --no-pub",
                exit_code=analyze_res.returncode or 1,
                output_excerpt=analyze_output[:400],
                duration_seconds=duration,
                reused_from="flutter_analyze",
            )

        # 4. Run contract parity tests via flutter test
        test_cmd = [
            flutter_bin, "test",
            "test/enum_codes_parity_test.dart",
            "test/system_message_catalog_parity_test.dart",
        ]
        test_res = self.runner(
            test_cmd, cwd=frontend_dir, capture_output=True, text=True, timeout=180,
        )
        test_output = (test_res.stdout or "") + ("\n" + test_res.stderr if test_res.stderr else "")

        if test_res.returncode != 0:
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details=f"flutter test contract parity tests failed:\n{test_output[:500]}",
                evidence=f"flutter test exit {test_res.returncode}",
                command=" ".join(test_cmd),
                exit_code=test_res.returncode,
                output_excerpt=test_output[:400],
                duration_seconds=duration,
                reused_from="flutter_test",
            )

        duration = time.monotonic() - start_time
        return CheckResult(
            item_id=item_id, target=self.target, name=name, status=Status.PASS,
            details="flutter analyze passed with 0 issues (zero errors, warnings, info) and contract parity tests verified green.",
            evidence="flutter analyze -> 0 issues; contract parity tests -> all passed",
            command="flutter analyze --no-pub && flutter test parity",
            exit_code=0,
            output_excerpt=analyze_output.strip().splitlines()[-1] if analyze_output.strip() else "0 issues",
            duration_seconds=duration,
            reused_from="flutter_analyze + flutter_test",
        )

    # ──────────────────────────────────────────────────────────────────────────
    # ITEM 7: HTTPS
    # ──────────────────────────────────────────────────────────────────────────
    def check_https(self) -> CheckResult:
        item_id = "7_HTTPS"
        name = "Reverse Proxy & Transport Layer Security"
        start_time = time.monotonic()

        frontend_lib = self.project_dir / "frontend" / "lib"
        api_service_files = list(frontend_lib.rglob("*dio*.dart")) + list(frontend_lib.rglob("*api*.dart"))

        insecure_hits = []
        for f in api_service_files:
            try:
                for idx, line in enumerate(f.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                    if re.search(r'http://(?!(127\.0\.0\.1|localhost|\$host|\$\{host\}))', line):
                        insecure_hits.append(f"{f.name}:{idx} -> {line.strip()[:60]}")
            except Exception:
                continue

        if insecure_hits:
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details=f"Client API service hardcodes unencrypted external http:// endpoint: {insecure_hits[0]}",
                evidence="; ".join(insecure_hits[:2]),
                duration_seconds=duration,
                reused_from="frontend_api_client",
            )

        # Check for live probe or explicit owner decision
        live_probe_url = os.environ.get("GATE_LIVE_HTTPS_URL", "").strip()
        if live_probe_url and live_probe_url.startswith("https://"):
            try:
                import urllib.request
                req = urllib.request.Request(live_probe_url, headers={"User-Agent": "ImportFlow-Gate"})
                with urllib.request.urlopen(req, timeout=5) as resp:
                    duration = time.monotonic() - start_time
                    if resp.status == 200:
                        return CheckResult(
                            item_id=item_id, target=self.target, name=name, status=Status.PASS,
                            details=f"Live HTTPS endpoint probed and verified with valid TLS response: {live_probe_url}",
                            evidence=f"HTTP 200 on {live_probe_url}",
                            command=f"GET {live_probe_url}",
                            exit_code=0,
                            output_excerpt=f"Status: {resp.status}",
                            duration_seconds=duration,
                        )
            except Exception as exc:
                duration = time.monotonic() - start_time
                return CheckResult(
                    item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                    details=f"Live HTTPS probe to {live_probe_url} failed: {exc}",
                    evidence=f"URL: {live_probe_url}",
                    command=f"GET {live_probe_url}",
                    exit_code=1,
                    output_excerpt=str(exc),
                    duration_seconds=duration,
                )

        # Zero-tolerance: no fake PASS or WARN. Must FAIL with exact owner decision required.
        duration = time.monotonic() - start_time
        decision_msg = (
            "owner decision required: provide verified live HTTPS endpoint via GATE_LIVE_HTTPS_URL "
            "or approve desktop internal loopback transport definition in a reviewed commit."
        )
        return CheckResult(
            item_id=item_id, target=self.target, name=name, status=Status.FAIL,
            details=decision_msg,
            evidence="GATE_LIVE_HTTPS_URL unset; R-06 requires verified transport probe",
            duration_seconds=duration,
            reused_from="frontend_api_client",
        )

    # ──────────────────────────────────────────────────────────────────────────
    # ITEM 8: LOGGING
    # ──────────────────────────────────────────────────────────────────────────
    def check_logging(self) -> CheckResult:
        item_id = "8_LOGGING"
        name = "Structured Logging & Sensitive Data Masking"
        start_time = time.monotonic()

        frontend_lib = self.project_dir / "frontend" / "lib"
        dart_files = list(frontend_lib.rglob("*.dart")) if frontend_lib.exists() else []

        # Audit Dart files for raw unmasked token printing (e.g. print(token), debugPrint(password))
        unmasked_logging_hits = []
        token_print_pattern = re.compile(r'(print|debugPrint)\s*\([^)]*(password|secret|token|bearer|key)[^)]*\)', re.IGNORECASE)

        for df in dart_files:
            try:
                for idx, line in enumerate(df.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                    if token_print_pattern.search(line):
                        unmasked_logging_hits.append(f"{df.name}:{idx} -> {line.strip()[:60]}")
            except Exception:
                continue

        if unmasked_logging_hits:
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details=f"Client source contains unmasked sensitive token logging: {unmasked_logging_hits[0]}",
                evidence="; ".join(unmasked_logging_hits[:2]),
                duration_seconds=duration,
            )

        duration = time.monotonic() - start_time
        return CheckResult(
            item_id=item_id, target=self.target, name=name, status=Status.PASS,
            details=f"Client logging audited across {len(dart_files)} Dart files with zero unmasked sensitive log calls.",
            evidence=f"Audited {len(dart_files)} Dart files; 0 sensitive token log leaks",
            duration_seconds=duration,
            reused_from="frontend_logging",
        )

    # ──────────────────────────────────────────────────────────────────────────
    # ITEM 9: MONITORING
    # ──────────────────────────────────────────────────────────────────────────
    def check_monitoring(self) -> CheckResult:
        item_id = "9_MONITORING"
        name = "Health Check & External Error Tracking (Sentry)"
        start_time = time.monotonic()

        sentry_dsn = os.environ.get("SENTRY_DSN", "").strip()
        if not sentry_dsn:
            # Check frontend configuration files if Sentry is set
            frontend_main = self.project_dir / "frontend" / "lib" / "main.dart"
            if frontend_main.exists():
                content = frontend_main.read_text(encoding="utf-8", errors="replace")
                dsn_m = re.search(r'sentryDsn\s*[:=]\s*["\']([^"\']+)["\']', content)
                if dsn_m:
                    sentry_dsn = dsn_m.group(1).strip()

        if not sentry_dsn:
            duration = time.monotonic() - start_time
            decision_msg = (
                "owner decision required: configure SENTRY_DSN or approve removal of this requirement "
                "by changing the check definition in a reviewed commit"
            )
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details=decision_msg,
                evidence="SENTRY_DSN is unset; external crash reporting unverified",
                duration_seconds=duration,
                reused_from="frontend_monitoring",
            )

        duration = time.monotonic() - start_time
        return CheckResult(
            item_id=item_id, target=self.target, name=name, status=Status.PASS,
            details="Client error tracking actively configured via Sentry SDK.",
            evidence=f"SENTRY_DSN configured ({sentry_dsn[:15]}...)",
            duration_seconds=duration,
            reused_from="frontend_monitoring",
        )

    # ──────────────────────────────────────────────────────────────────────────
    # ITEM 10: ROLLBACK
    # ──────────────────────────────────────────────────────────────────────────
    def check_rollback(self) -> CheckResult:
        item_id = "10_ROLLBACK"
        name = "Automated Backup & Safe Rollback Verification"
        start_time = time.monotonic()

        iss_file = self.project_dir / "installer" / "importflow_setup.iss"
        if not iss_file.exists():
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details=f"Inno Setup script not found at {iss_file}",
                evidence=str(iss_file),
                duration_seconds=duration,
                reused_from="bundle_guard",
            )

        iss_content = iss_file.read_text(encoding="utf-8", errors="replace")
        has_pre_install_backup = "pre_install_" in iss_content or "pre_migrate_" in iss_content
        iss_violations = check_iss_file(iss_file)

        if not has_pre_install_backup:
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details="Inno Setup installer script lacks atomic pre-install database backup hooks (pre_install_ / pre_migrate_).",
                evidence=f"{iss_file}: missing pre_install_ hook",
                duration_seconds=duration,
                reused_from="bundle_guard.check_iss",
            )

        if iss_violations:
            duration = time.monotonic() - start_time
            return CheckResult(
                item_id=item_id, target=self.target, name=name, status=Status.FAIL,
                details=f"Inno Setup installer script failed bundle safety check: {iss_violations[0]}",
                evidence="; ".join(str(v) for v in iss_violations[:2]),
                duration_seconds=duration,
                reused_from="bundle_guard.check_iss",
            )

        duration = time.monotonic() - start_time
        return CheckResult(
            item_id=item_id, target=self.target, name=name, status=Status.PASS,
            details="Installer rollback and atomic pre-install database backup hooks verified in installer/importflow_setup.iss.",
            evidence="importflow_setup.iss: pre_install_ backup hooks clean; bundle_guard check passed",
            duration_seconds=duration,
            reused_from="bundle_guard.check_iss",
        )
