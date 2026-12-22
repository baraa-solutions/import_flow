"""Shared blocking pip-audit command for GitHub Actions and the backend gate."""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timezone
from pathlib import Path

from packaging.utils import canonicalize_name
from packaging.version import Version

PROJECT_ROOT = Path(__file__).resolve().parents[2]
REQUIREMENTS_FILE = PROJECT_ROOT / "requirements.txt"
EXCEPTIONS_FILE = PROJECT_ROOT / ".pip-audit-exceptions.json"
_ID = re.compile(r"(?:CVE-[0-9]{4}-[0-9]{4,}|PYSEC-[0-9]{4}-[0-9]+|GHSA(?:-[A-Z0-9]{4}){3})", re.ASCII)


@dataclass(frozen=True)
class AuditException:
    id: str
    package: str
    version: str
    reason: str
    expires_at: str


@dataclass(frozen=True)
class AuditFinding:
    package: str
    version: str
    vuln_id: str
    aliases: tuple[str, ...] = ()
    fix_versions: tuple[str, ...] = ()
    matched_exception: AuditException | None = None


@dataclass
class AuditResult:
    exempted: list[AuditFinding] = field(default_factory=list)
    remaining: list[AuditFinding] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    raw_report: Path | None = None
    audit_exit: int | None = None

    @property
    def discovered_count(self):
        return len(self.exempted) + len(self.remaining)

    @property
    def exempted_count(self):
        return len(self.exempted)

    @property
    def remaining_count(self):
        return len(self.remaining)

    @property
    def exit_code(self):
        return 2 if self.errors else int(bool(self.remaining))

    @property
    def ok(self):
        return self.exit_code == 0


def _unique_keys(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"Duplicate JSON key: {key}")
        obj[key] = value
    return obj


def _text(row: dict, key: str) -> str:
    value = row.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"missing valid '{key}'")
    return value.strip()


def _distribution(row: dict, key: str) -> tuple[str, str]:
    name, version = _text(row, key), _text(row, "version")
    canonicalize_name(name, validate=True)
    Version(version)  # Validate syntax, but never broaden exact version matching.
    return name, version


def parse_exceptions(exceptions_path: Path, *, today: date | None = None):
    """Validate every entry, including unused exceptions. Expiry is inclusive in UTC."""
    if not exceptions_path.exists():
        return [], [], []
    try:
        data = json.loads(exceptions_path.read_text(encoding="utf-8"), object_pairs_hook=_unique_keys)
        if not isinstance(data, dict) or not isinstance(data.get("exceptions"), list):
            raise ValueError("expected an 'exceptions' list")
    except (OSError, ValueError) as exc:
        return [], [], [f"Invalid exceptions registry: {exc}"]

    active, expired, errors = [], [], []
    day = today or datetime.now(timezone.utc).date()
    for index, row in enumerate(data["exceptions"]):
        try:
            if not isinstance(row, dict):
                raise ValueError("expected an object")
            package, version = _distribution(row, "package")
            identifier = _text(row, "id").upper()
            if not _ID.fullmatch(identifier):
                raise ValueError("invalid vulnerability id")
            expiry = _text(row, "expires_at")
            if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", expiry):
                raise ValueError("invalid expires_at, expected YYYY-MM-DD")
            entry = AuditException(identifier, package, version, _text(row, "reason"), expiry)
            (expired if date.fromisoformat(expiry) < day else active).append(entry)
        except ValueError as exc:
            errors.append(f"Invalid exception #{index + 1}: {exc}")
    return active, expired, errors


def load_active_exceptions(exceptions_path: Path, *, today: date | None = None):
    active, _, errors = parse_exceptions(exceptions_path, today=today)
    if errors:
        raise ValueError(", ".join(errors))
    return active


def _strings(row: dict, key: str) -> tuple[str, ...]:
    values = row.get(key, [])
    if not isinstance(values, list) or any(not isinstance(v, str) or not v.strip() for v in values):
        raise ValueError(f"invalid {key}")
    return tuple(v.strip() for v in values)


def parse_pip_audit_json(raw_stdout: str) -> list[AuditFinding]:
    """An incomplete or skipped audit cannot establish a clean dependency tree."""
    try:
        payload = json.loads(raw_stdout, object_pairs_hook=_unique_keys)
        deps = payload.get("dependencies") if isinstance(payload, dict) else None
        if not isinstance(deps, list) or not deps:
            raise ValueError("expected a nonempty dependencies list")
        findings = []
        for dep in deps:
            if not isinstance(dep, dict) or "skip_reason" in dep:
                raise ValueError("skipped or invalid dependency")
            package, version = _distribution(dep, "name")
            if not isinstance(dep.get("vulns"), list):
                raise ValueError(f"missing vulns list for {package}")
            for vuln in dep["vulns"]:
                if not isinstance(vuln, dict):
                    raise ValueError(f"invalid vulnerability for {package}")
                findings.append(AuditFinding(
                    package, version, _text(vuln, "id"), _strings(vuln, "aliases"),
                    _strings(vuln, "fix_versions"),
                ))
        return findings
    except ValueError as exc:
        raise ValueError(f"Corrupted pip-audit JSON report: {exc}") from exc


def find_matching_exception(finding: AuditFinding, active_exceptions: list[AuditException]):
    identifiers = {value.upper() for value in (finding.vuln_id, *finding.aliases)}
    for entry in active_exceptions:
        if (canonicalize_name(entry.package) == canonicalize_name(finding.package)
                and entry.version == finding.version and entry.id.upper() in identifiers):
            return entry
    return None


def evaluate_audit_findings(findings, active_exceptions) -> AuditResult:
    result = AuditResult()
    for finding in findings:
        entry = find_matching_exception(finding, active_exceptions)
        if entry is None:
            result.remaining.append(finding)
        else:
            result.exempted.append(replace(finding, matched_exception=entry))
    return result


def execute_pip_audit(requirements_path: Path, exceptions_path: Path, *,
                      runner=subprocess.run, today: date | None = None) -> AuditResult:
    """Preserve stdout before parsing. Only exit 1 with actual findings is eligible for exemptions."""
    result = AuditResult()
    for path in (requirements_path, exceptions_path):
        if not path.is_file():
            return AuditResult(errors=[f"Missing audit input: {path}"])
    active, expired, errors = parse_exceptions(exceptions_path, today=today)
    if errors:
        return AuditResult(errors=errors)
    cmd = [sys.executable, "-m", "pip_audit", "-r", str(requirements_path.resolve()),
           "--format", "json", "--aliases", "on", "--strict"]
    try:
        proc = runner(cmd, cwd=requirements_path.resolve().parent, capture_output=True,
                      text=True, encoding="utf-8", timeout=180)
        result.audit_exit = proc.returncode
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", prefix="pip-audit-",
                                         suffix=".json", delete=False) as raw:
            raw.write(proc.stdout or "")
            result.raw_report = Path(raw.name)
        if proc.returncode not in (0, 1):
            raise ValueError(f"pip-audit failed with exit code {proc.returncode}: {proc.stderr[:300]}")
        findings = parse_pip_audit_json(proc.stdout or "")
        if proc.returncode != int(bool(findings)):
            raise ValueError(f"pip-audit exit {proc.returncode} contradicts {len(findings)} findings")
        evaluated = evaluate_audit_findings(findings, active)
        evaluated.raw_report, evaluated.audit_exit = result.raw_report, result.audit_exit
        for entry in expired:
            evaluated.errors.append(f"Expired exception: {entry.package}=={entry.version} {entry.id} ({entry.expires_at})")
        return evaluated
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        result.errors.append(f"pip-audit execution failed: {exc}")
        return result


def format_audit_summary(result: AuditResult) -> str:
    counts = (f"discovered={result.discovered_count}, exempted={result.exempted_count}, "
              f"remaining={result.remaining_count}")
    if result.errors and not result.discovered_count:
        counts = "counts unavailable"
    lines = [f"pip-audit summary: {counts} (scanner exit={result.audit_exit})"]
    if result.raw_report:
        lines.append(f"Raw report: {result.raw_report}")
    lines.extend(f"ERROR: {error}" for error in result.errors)
    for finding in result.exempted:
        exc = finding.matched_exception
        lines.append(f"EXEMPTED: {finding.package}=={finding.version} {finding.vuln_id} "
                     f"(matched {exc.id}, expires {exc.expires_at})")
    for finding in result.remaining:
        lines.append(f"UNEXEMPTED: {finding.package}=={finding.version} {finding.vuln_id} "
                     f"fix={','.join(finding.fix_versions) or 'none'}")
    return "\n".join(lines)


def run_audit(requirements_path: Path, exceptions_path: Path) -> int:
    result = execute_pip_audit(requirements_path, exceptions_path)
    print(format_audit_summary(result), file=sys.stdout if result.ok else sys.stderr)
    return result.exit_code


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-dir", type=Path, default=PROJECT_ROOT)
    root = parser.parse_args().project_dir
    sys.exit(run_audit(root / REQUIREMENTS_FILE.name, root / EXCEPTIONS_FILE.name))
