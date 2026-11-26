"""
Secret Keys & Credentials Leak Scan (Item 2: 2_SECRETS).
Zero-tolerance certified scanner (gitleaks) execution with regex fallback addition.
Missing gitleaks binary = FAIL with install instruction.
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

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

_VERSION_TOKEN_RE = re.compile(
    rf"(?<![\d.])v?{re.escape(GITLEAKS_PINNED_VERSION)}(?![\d.])",
    re.IGNORECASE,
)


def shared_cache_gitleaks_path() -> Path:
    """Return the per-user outside-repo shared cache path for pinned gitleaks."""
    local_app_data = os.environ.get("LOCALAPPDATA", "").strip()
    base_dir = Path(local_app_data) if local_app_data else (Path.home() / "AppData" / "Local")
    return base_dir / "sorour_gate_tools" / "gitleaks" / f"v{GITLEAKS_PINNED_VERSION}" / "gitleaks.exe"


def _expected_binary_sha256() -> Optional[str]:
    if os.name == "nt":
        return GITLEAKS_BINARY_SHA256.get("windows_x64")
    return GITLEAKS_BINARY_SHA256.get("linux_x64") or GITLEAKS_BINARY_SHA256.get("windows_x64")


def _one_time_install_instruction(shared_cache_path: Path) -> str:
    archive_sha = GITLEAKS_ARCHIVE_SHA256["windows_x64"]
    return (
        f"One-time install to shared cache ({shared_cache_path}): "
        f"$v='{GITLEAKS_PINNED_VERSION}'; "
        f"$zip=\"$env:TEMP\\gitleaks_$v.zip\"; "
        f"$dst='{shared_cache_path.parent}'; "
        f"Invoke-WebRequest -Uri \"https://github.com/gitleaks/gitleaks/releases/download/v$v/gitleaks_${{v}}_windows_x64.zip\" -OutFile $zip; "
        f"if ((Get-FileHash $zip -Algorithm SHA256).Hash.ToLower() -ne '{archive_sha}') {{ throw 'Archive SHA-256 mismatch' }}; "
        f"New-Item -ItemType Directory -Force -Path $dst | Out-Null; "
        f"Expand-Archive -Path $zip -DestinationPath $dst -Force; "
        f"& \"$dst\\gitleaks.exe\" version"
    )


def _verify_candidate(
    source_name: str,
    candidate: Path,
    project_dir: Path,
    runner: Callable[..., subprocess.CompletedProcess],
) -> Tuple[bool, Optional[str]]:
    """Enforce existence, SHA-256 checksum, and pinned version output on a candidate binary."""
    if not candidate.is_file():
        return False, "file does not exist"

    expected_sha = _expected_binary_sha256()
    if not expected_sha:
        return False, "no pinned SHA-256 configured for current platform"

    try:
        actual_sha = hashlib.sha256(candidate.read_bytes()).hexdigest().lower()
    except Exception as exc:
        return False, f"failed to read binary for SHA-256 check ({exc})"

    if actual_sha != expected_sha.lower():
        return False, f"SHA-256 mismatch (expected {expected_sha}, got {actual_sha})"

    try:
        ver_proc = runner(
            [str(candidate), "version"],
            cwd=project_dir,
            capture_output=True,
            text=True,
            timeout=30,
        )
    except Exception as exc:
        return False, f"version command failed to execute ({exc})"

    ver_out = ((ver_proc.stdout or "") + "\n" + (ver_proc.stderr or "")).strip()
    if ver_proc.returncode != 0:
        return False, f"version check exited {ver_proc.returncode} ({ver_out[:120]})"

    if not _VERSION_TOKEN_RE.search(ver_out):
        reported = ver_out.splitlines()[0] if ver_out else "<empty>"
        return False, f"version mismatch (expected v{GITLEAKS_PINNED_VERSION}, got {reported!r})"

    return True, None


def resolve_gitleaks_binary(
    project_dir: Path,
    runner: Callable[..., subprocess.CompletedProcess] = subprocess.run,
) -> Tuple[Optional[str], Optional[str], Dict[str, Any]]:
    """
    Locate and strictly verify the pinned gitleaks binary across all allowed sources.

    Search order (exact):
      1. System PATH (`gitleaks` / `gitleaks.exe`)
      2. Environment override (`GITLEAKS_PATH`)
      3. Project-local pinned path (`tools/gitleaks/gitleaks.exe`)
      4. Shared user cache (`%LOCALAPPDATA%\\sorour_gate_tools\\gitleaks\\v8.18.4\\gitleaks.exe`)

    Every candidate found is verified for BOTH SHA-256 and `version == v8.18.4`.
    Rejected candidates and their reasons are recorded cleanly (never skipped silently).
    Returns (binary_path_str, error_message, metadata).
    """
    path_tool = shutil.which("gitleaks") or shutil.which("gitleaks.exe")
    env_tool = (os.environ.get("GITLEAKS_PATH") or "").strip()
    pinned_tool = project_dir / "tools" / "gitleaks" / "gitleaks.exe"
    shared_tool = shared_cache_gitleaks_path()

    candidate_slots: List[Tuple[str, Optional[Path], str]] = [
        ("PATH", Path(path_tool) if path_tool else None, path_tool or "PATH (gitleaks / gitleaks.exe)"),
        ("GITLEAKS_PATH", Path(env_tool) if env_tool else None, env_tool or "GITLEAKS_PATH (unset)"),
        ("tools/gitleaks", pinned_tool, str(pinned_tool)),
        ("shared_cache", shared_tool, str(shared_tool)),
    ]

    searched_paths: List[str] = [desc for _, _, desc in candidate_slots]
    rejected: List[str] = []

    for source_name, candidate_path, desc in candidate_slots:
        if candidate_path is None:
            continue

        if not candidate_path.is_file():
            # Record explicit misconfigurations / broken PATH resolutions as rejected
            if source_name in ("PATH", "GITLEAKS_PATH"):
                rejected.append(f"{source_name} ({candidate_path}): file does not exist")
            continue

        ok, reason = _verify_candidate(source_name, candidate_path, project_dir, runner)
        if ok:
            meta: Dict[str, Any] = {
                "source": source_name,
                "binary_path": str(candidate_path),
                "searched_paths": searched_paths,
                "rejected": rejected,
            }
            return str(candidate_path), None, meta

        rejected.append(f"{source_name} ({candidate_path}): {reason}")

    expected_sha = _expected_binary_sha256() or ""
    install_cmd = _one_time_install_instruction(shared_tool)
    rejected_summary = (
        f" Rejected candidates: {'; '.join(rejected)}."
        if rejected
        else ""
    )
    msg = (
        f"Valid gitleaks v{GITLEAKS_PINNED_VERSION} binary not found (SHA-256: {expected_sha}). "
        f"Searched in order: {' -> '.join(searched_paths)}."
        f"{rejected_summary} "
        f"R-06 requires real scanner execution evidence with version v{GITLEAKS_PINNED_VERSION} and exact SHA-256. "
        f"{install_cmd} (or set GITLEAKS_PATH)."
    )
    meta = {
        "source": None,
        "binary_path": None,
        "searched_paths": searched_paths,
        "rejected": rejected,
    }
    return None, msg, meta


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

    gitleaks_bin, resolve_err, resolve_meta = resolve_gitleaks_binary(project_dir, runner=runner)
    rejected = resolve_meta.get("rejected", [])
    rejected_note = f" Rejected candidate(s): {'; '.join(rejected)}." if rejected else ""

    # If gitleaks binary is missing or fails SHA/version verification, zero-tolerance rule: FAIL immediately
    if not gitleaks_bin:
        duration = time.monotonic() - start_time
        fail_msg = resolve_err or "Valid gitleaks binary not found."
        if regex_findings:
            fail_msg += f" Additional exposed secret pattern(s) detected: {'; '.join(regex_findings[:2])}"

        return CheckResult(
            item_id=item_id,
            target=target,
            name=name,
            status=Status.FAIL,
            details=fail_msg,
            evidence="; ".join(rejected) if rejected else "gitleaks missing or invalid across all searched locations",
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
    source_name = resolve_meta.get("source") or "unknown"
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
                details=f"gitleaks detected potential secret leaks (source={source_name}, v{GITLEAKS_PINNED_VERSION}):\n{output[:500]}{rejected_note}",
                evidence=f"gitleaks exit {res.returncode} (source={source_name}){rejected_note}",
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
                details=f"Regex pattern scan detected exposed secret(s): {len(regex_findings)} finding(s).{rejected_note}",
                evidence=f"{'; '.join(regex_findings[:3])}{rejected_note}",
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
            details=(
                f"Certified secret scanner (gitleaks v{GITLEAKS_PINNED_VERSION} via {source_name}) "
                f"executed cleanly with 0 leaks.{rejected_note}"
            ),
            evidence=(
                f"gitleaks detect ({gitleaks_bin}, v{GITLEAKS_PINNED_VERSION}, SHA-256 verified) -> 0 leaks; "
                f"regex fallback -> 0 hits.{rejected_note}"
            ),
            command=cmd_str,
            exit_code=0,
            output_excerpt=(output[:200] if output else "gitleaks passed cleanly") + rejected_note,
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
