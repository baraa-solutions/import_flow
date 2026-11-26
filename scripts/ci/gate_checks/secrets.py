"""
Secret Keys & Credentials Leak Scan (Item 2: 2_SECRETS).
Zero-tolerance certified scanner (gitleaks) execution with regex fallback addition.
Missing gitleaks binary = FAIL with install instruction.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Callable, List, Optional, Sequence, Tuple

from scripts.ci.gate_checks.base import CheckResult, Status
from scripts.ci.guardrails import secret_hits


GITLEAKS_PINNED_VERSION = "8.18.4"
GITLEAKS_ARCHIVE_SHA256 = {
    "windows_x64": "9ba442ca7dda19885a2e569f43a127289feeb2b5fb0dfa251dafd277f4a0ba91",
    "linux_x64": "ba6dbb656933921c775ee5a2d1c13a91046e7952e9d919f9bac4cec61d628e7d",
}
GITLEAKS_BINARY_SHA256 = {
    "windows_x64": "b3ef977b1b8b3f6921e16759e7cfbd91cf738c4f6aa13e676d8e0ed264103912",
}


def resolve_gitleaks_binary(project_dir: Path) -> Tuple[Optional[str], Optional[str]]:
    """
    Locate gitleaks binary from tools/ or PATH and verify its SHA-256 checksum.
    Returns (binary_path_str, error_message).
    """
    pinned_tool = project_dir / "tools" / "gitleaks" / "gitleaks.exe"
    env_tool = os.environ.get("GITLEAKS_PATH")
    path_tool = shutil.which("gitleaks") or shutil.which("gitleaks.exe")

    # Candidate order: env override -> pinned tools/gitleaks/gitleaks.exe -> system PATH
    candidate: Optional[Path] = None
    if env_tool and Path(env_tool).is_file():
        candidate = Path(env_tool)
    elif pinned_tool.is_file():
        candidate = pinned_tool
    elif path_tool and Path(path_tool).is_file():
        candidate = Path(path_tool)
    elif path_tool:
        # Mocked or virtual runner path
        return path_tool, None

    if not candidate:
        expected_sha = GITLEAKS_BINARY_SHA256.get("windows_x64", "")
        msg = (
            "gitleaks binary not found on PATH or in tools/gitleaks/gitleaks.exe. "
            f"Pinned version required: v{GITLEAKS_PINNED_VERSION} (binary SHA-256: {expected_sha}). "
            f"Install gitleaks v{GITLEAKS_PINNED_VERSION} from "
            f"https://github.com/gitleaks/gitleaks/releases/tag/v{GITLEAKS_PINNED_VERSION} "
            "to enable certified zero-tolerance secret scanning. R-06 requires real scanner execution evidence."
        )
        return None, msg

    # Verify SHA-256 for real executable files on Windows
    expected_sha = GITLEAKS_BINARY_SHA256.get("windows_x64")
    if os.name == "nt" and expected_sha:
        try:
            actual_sha = hashlib.sha256(candidate.read_bytes()).hexdigest().lower()
            if actual_sha != expected_sha:
                msg = (
                    f"Gitleaks binary SHA-256 mismatch for {candidate}! "
                    f"Expected {expected_sha} but got {actual_sha}."
                )
                return None, msg
        except Exception as exc:
            return None, f"Failed to compute SHA-256 for {candidate}: {exc}"

    return str(candidate), None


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

    gitleaks_bin, resolve_err = resolve_gitleaks_binary(project_dir)

    # If gitleaks binary is missing or invalid SHA, zero-tolerance rule: FAIL immediately
    if not gitleaks_bin:
        duration = time.monotonic() - start_time
        fail_msg = resolve_err or "gitleaks binary not found on PATH."
        if regex_findings:
            fail_msg += f" Additional exposed secret pattern(s) detected: {'; '.join(regex_findings[:2])}"

        return CheckResult(
            item_id=item_id,
            target=target,
            name=name,
            status=Status.FAIL,
            details=fail_msg,
            evidence="gitleaks missing or invalid; fallback scan cannot grant PASS",
            command="gitleaks detect --redact -v",
            exit_code=127,
            output_excerpt=fail_msg[:400],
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
