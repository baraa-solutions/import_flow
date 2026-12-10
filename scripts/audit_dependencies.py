"""
Local Dependency Audit Tool for ImportFlow ERP.
Verifies requirement manifests, version pins, local installations, and duplicate declarations.
Operates 100% offline using standard library `importlib.metadata` (zero network calls).
"""

from __future__ import annotations

import argparse
import re
import sys
from importlib import metadata
from pathlib import Path
from typing import Dict, List, Set, Tuple

REQUIREMENTS_FILE = Path(__file__).resolve().parent.parent / "requirements.txt"
REQUIREMENTS_DEV_FILE = Path(__file__).resolve().parent.parent / "requirements-dev.txt"

# Regex for matching requirements line: name, comparison, version, optional marker
REQ_PATTERN = re.compile(
    r"^(?P<name>[A-Za-z0-9_.\-]+)\s*(?P<op>==|>=|<=|>|<|!=|~=)\s*(?P<version>[A-Za-z0-9_.\-]+)(?:;\s*(?P<marker>.+))?$"
)


def parse_requirements_file(path: Path) -> List[Tuple[str, str, str, str | None]]:
    """Parse requirements file into list of (name, op, version, marker)."""
    if not path.is_file():
        return []

    results = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            clean = line.split("#")[0].strip()
            if not clean or clean.startswith("-r"):
                continue
            match = REQ_PATTERN.match(clean)
            if match:
                results.append((
                    match.group("name").lower().replace("_", "-"),
                    match.group("op"),
                    match.group("version"),
                    match.group("marker"),
                ))
            else:
                # Malformed or unpinned line
                results.append((clean.split(";")[0].strip().lower(), "UNPINNED", "", None))
    return results


def evaluate_marker(marker: str | None) -> bool:
    """Evaluate simple environment markers like python_version < '3.13'."""
    if not marker:
        return True
    try:
        py_ver = f"{sys.version_info.major}.{sys.version_info.minor}"
        env = {
            "python_version": py_ver,
            "sys_platform": sys.platform,
            "os_name": "nt" if sys.platform == "win32" else "posix",
        }
        return bool(eval(marker, {"__builtins__": {}}, env))
    except Exception:
        return True


def audit_dependencies(verbose: bool = False) -> int:
    """Run local dependency audit and print report."""
    print("=" * 60)
    print(" ImportFlow ERP — Local Dependency Audit")
    print(f" Python Interpreter: {sys.version.split()[0]} ({sys.platform})")
    print("=" * 60)

    errors = 0
    warnings = 0

    reqs = parse_requirements_file(REQUIREMENTS_FILE)
    dev_reqs = parse_requirements_file(REQUIREMENTS_DEV_FILE)

    print(f"\n[1] Parsing manifests:")
    print(f"  - {REQUIREMENTS_FILE.name}: {len(reqs)} entries")
    print(f"  - {REQUIREMENTS_DEV_FILE.name}: {len(dev_reqs)} entries")

    # Check 1: Pinning & Duplicates within requirements.txt
    seen_reqs: Dict[str, str] = {}
    for name, op, ver, marker in reqs:
        if op == "UNPINNED":
            print(f"  [ERROR] Unpinned requirement in {REQUIREMENTS_FILE.name}: {name}")
            errors += 1
            continue
        if op != "==":
            print(f"  [WARN] Non-exact pin in {REQUIREMENTS_FILE.name}: {name} {op} {ver}")
            warnings += 1
        if name in seen_reqs:
            print(f"  [ERROR] Duplicate package in {REQUIREMENTS_FILE.name}: {name}")
            errors += 1
        seen_reqs[name] = ver

    # Check 2: Duplicates between requirements.txt and requirements-dev.txt
    seen_dev: Set[str] = set()
    for name, op, ver, marker in dev_reqs:
        if name in seen_reqs:
            print(f"  [WARN] Package '{name}' listed in both requirements.txt and requirements-dev.txt")
            warnings += 1
        seen_dev.add(name)

    # Check 3: Local installation status
    print(f"\n[2] Checking local environment installation:")
    all_packages = {**seen_reqs}
    for name, op, ver, marker in dev_reqs:
        if op != "UNPINNED":
            all_packages[name] = ver

    installed_dist = {dist.metadata["Name"].lower().replace("_", "-"): dist.version for dist in metadata.distributions()}

    for name, op, ver, marker in reqs + dev_reqs:
        if op == "UNPINNED":
            continue
        if not evaluate_marker(marker):
            if verbose:
                print(f"  [SKIP] {name}=={ver} (marker '{marker}' evaluated to False on Python {sys.version_info.major}.{sys.version_info.minor})")
            continue

        if name not in installed_dist:
            print(f"  [ERROR] Missing package in current environment: {name} (expected {ver})")
            errors += 1
        else:
            installed_ver = installed_dist[name]
            if installed_ver != ver:
                print(f"  [WARN] Version mismatch for {name}: installed={installed_ver}, pinned={ver}")
                warnings += 1
            elif verbose:
                print(f"  [OK] {name}=={installed_ver}")

    # Summary
    print("\n" + "=" * 60)
    print(f" Audit Summary: {errors} Error(s), {warnings} Warning(s)")
    print("=" * 60)

    if errors > 0:
        print("Result: FAILED (resolve errors before deployment)")
        return 1

    print("Result: PASSED (all pinned dependencies verified locally)")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Audit local Python dependencies.")
    parser.add_argument("-v", "--verbose", action="store_true", help="Show all verified packages.")
    args = parser.parse_args()
    sys.exit(audit_dependencies(verbose=args.verbose))
