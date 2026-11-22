"""
Secret Keys & Credentials Leak Scan (Item 2: 2_SECRETS).
Zero-tolerance certified scanner (gitleaks) execution with regex fallback addition.
Missing gitleaks binary = FAIL with install instruction.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Callable, List, Optional, Sequence

from scripts.ci.gate_checks.base import CheckResult, Status
from scripts.ci.guardrails import secret_hits


def check_secrets(
    project_dir: Path,
    target: str,
    runner: Callable[..., subprocess.CompletedProcess] = subprocess.run,
) -> CheckResult:
    item_id = "2_SECRETS"
    name = "Secret Keys & Credentials Leak Scan"
    start_time = time.monotonic()

    # Determine paths to scan for regex fallback
    if target == "backend":
        scan_dirs = [project_dir / d for d in ("modules", "database", "utils", "scripts")]
        scan_files = [project_dir / f for f in ("settings.py", "main.py")]
    else:
        scan_dirs = [project_dir / "frontend" / "lib", project_dir / "installer"]
        scan_files = []

    all_paths: List[Path] = [
        f for d in scan_dirs if d.exists()
        for f in d.rglob("*.py" if target == "backend" else "*")
        if f.is_file()
    ]
    all_paths.extend([f for f in scan_files if f.exists()])

    regex_findings: List[str] = []
    for file_path in all_paths:
        try:
            lines = file_path.read_text(encoding="utf-8", errors="replace").splitlines()
            hits = secret_hits(lines)
            if hits:
                regex_findings.append(f"{file_path.relative_to(project_dir)}: {hits[0]}")
        except Exception:
            continue

    pinned_tool = project_dir / "tools" / "gitleaks" / "gitleaks.exe"
    gitleaks_bin = (
        shutil.which("gitleaks")
        or shutil.which("gitleaks.exe")
        or (str(pinned_tool) if pinned_tool.exists() else None)
    )

    # If gitleaks binary is missing, zero-tolerance rule: FAIL immediately with clear install instructions
    if not gitleaks_bin:
        duration = time.monotonic() - start_time
        install_msg = (
            "gitleaks binary not found on PATH. Install gitleaks "
            "(https://github.com/gitleaks/gitleaks/releases or 'choco install gitleaks' / 'brew install gitleaks') "
            "to enable certified zero-tolerance secret scanning. R-06 requires real scanner execution evidence."
        )
        if regex_findings:
            install_msg += f" Additional exposed secret pattern(s) detected: {'; '.join(regex_findings[:2])}"

        return CheckResult(
            item_id=item_id,
            target=target,
            name=name,
            status=Status.FAIL,
            details=install_msg,
            evidence="gitleaks missing on PATH; fallback scan cannot grant PASS",
            command="gitleaks detect --redact -v",
            exit_code=127,
            output_excerpt="Executable 'gitleaks' not found on PATH.",
            duration_seconds=duration,
            reused_from="gitleaks",
        )

    # Execute gitleaks
    is_git_repo = (project_dir / ".git").exists()
    cmd = [gitleaks_bin, "detect", "--redact", "-v"]
    if not is_git_repo:
        cmd.append("--no-git")

    cmd_str = " ".join(cmd)
    try:
        res = runner(cmd, cwd=project_dir, capture_output=True, text=True, timeout=120)
        duration = time.monotonic() - start_time
        output = (res.stdout or "") + ("\n" + res.stderr if res.stderr else "")

        if res.returncode != 0:
            return CheckResult(
                item_id=item_id,
                target=target,
                name=name,
                status=Status.FAIL,
                details=f"gitleaks detected potential secret leaks:\n{output[:500]}",
                evidence=f"gitleaks exit {res.returncode}",
                command=cmd_str,
                exit_code=res.returncode,
                output_excerpt=output[:400],
                duration_seconds=duration,
                reused_from="gitleaks",
            )

        if regex_findings:
            return CheckResult(
                item_id=item_id,
                target=target,
                name=name,
                status=Status.FAIL,
                details=f"Regex pattern scan detected exposed secret(s): {len(regex_findings)} finding(s)",
                evidence="; ".join(regex_findings[:3]),
                command=cmd_str,
                exit_code=1,
                output_excerpt="; ".join(regex_findings[:3]),
                duration_seconds=duration,
                reused_from="guardrails.secret_hits",
            )

        return CheckResult(
            item_id=item_id,
            target=target,
            name=name,
            status=Status.PASS,
            details="Certified secret scanner (gitleaks) executed cleanly with 0 leaks.",
            evidence="gitleaks detect -> 0 leaks; regex fallback -> 0 hits",
            command=cmd_str,
            exit_code=0,
            output_excerpt=output[:200] if output else "gitleaks passed cleanly",
            duration_seconds=duration,
            reused_from="gitleaks",
        )

    except Exception as exc:
        duration = time.monotonic() - start_time
        return CheckResult(
            item_id=item_id,
            target=target,
            name=name,
            status=Status.FAIL,
            details=f"gitleaks execution encountered an unhandled exception: {exc}",
            evidence=str(exc),
            command=cmd_str,
            exit_code=1,
            output_excerpt=str(exc),
            duration_seconds=duration,
            reused_from="gitleaks",
        )
