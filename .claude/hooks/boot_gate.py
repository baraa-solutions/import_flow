"""
Stop / SubagentStop hook: do not let a turn end while the backend fails to boot.

Runs `import main` against a throwaway database only when backend Python files changed since the last
successful check (fingerprint of `git diff HEAD` + untracked backend .py files), so turns without
backend changes cost nothing. On failure exits 2 so Claude keeps working and fixes the import error.
Claude Code stops honouring a Stop hook after 8 consecutive blocks, so this cannot loop forever.
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[2]
CACHE_FILE = PROJECT_DIR / ".claude" / ".cache" / "boot_ok"
BACKEND_PATHS = ["main.py", "settings.py", "modules", "database", "utils"]
BOOT_TIMEOUT_SECONDS = 180


def git(*args: str) -> str:
    result = subprocess.run(["git", *args], cwd=PROJECT_DIR, check=False, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode:
        raise RuntimeError(f"Git {args[0]} failed while inspecting backend changes")
    return result.stdout


def backend_fingerprint() -> str:
    tracked_diff = git("diff", "HEAD", "--", *BACKEND_PATHS)
    untracked = [
        path for path in git("ls-files", "-z", "--others", "--exclude-standard", "--", *BACKEND_PATHS).split("\0")
        if path.endswith(".py")
    ]
    if not tracked_diff and not untracked:
        return ""
    digest = hashlib.sha256(tracked_diff.encode("utf-8"))
    for path in sorted(untracked):
        digest.update(path.encode("utf-8"))
        digest.update((PROJECT_DIR / path).read_bytes())
    return digest.hexdigest()


def main() -> int:
    json.load(sys.stdin)  # consume the hook payload
    try:
        fingerprint = backend_fingerprint()
    except (RuntimeError, OSError) as error:
        print(f"boot_gate: {error}", file=sys.stderr)
        return 2
    if not fingerprint:
        return 0
    if CACHE_FILE.exists() and CACHE_FILE.read_text(encoding="utf-8").strip() == fingerprint:
        return 0

    with tempfile.TemporaryDirectory(prefix="importflow_boot_gate_") as temp_dir:
        database = Path(temp_dir) / "boot_gate.db"
        env = {
            **os.environ,
            "SECRET_KEY": "boot-gate-hook-secret-key-not-for-production-use",
            "ALLOW_DEV_AUTH_BYPASS": "false",
            "PYTHONIOENCODING": "utf-8",
            "DATABASE_PATH": str(database),
            "DATABASE_URL": f"sqlite:///{database.as_posix()}",
        }
        try:
            result = subprocess.run(
                [sys.executable, "-c", "import main"],
                cwd=PROJECT_DIR, env=env, check=False, capture_output=True, encoding="utf-8",
                errors="replace", timeout=BOOT_TIMEOUT_SECONDS,
            )
        except subprocess.TimeoutExpired:
            print(f"boot_gate: `import main` exceeded {BOOT_TIMEOUT_SECONDS}s. Boot could not be verified.", file=sys.stderr)
            return 2

    if result.returncode != 0:
        print(
            "The backend no longer boots (`import main` fails on Python 3.12) with the current changes. "
            f"Fix this before finishing:\n{result.stderr[-2500:]}",
            file=sys.stderr,
        )
        return 2

    CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
    CACHE_FILE.write_text(fingerprint, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
