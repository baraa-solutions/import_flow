"""
Production database safety helpers (docs/plans/update-system-plan.md section 0).

Kept dependency-free (stdlib only) so settings.py, database.py, scripts and the
installer tooling can all import it without pulling in FastAPI or SQLAlchemy.

- Runtime path anchoring (R11): in the frozen PyInstaller build every runtime file
  (.env, version.json, backups, the DB) lives next to the executable, never under
  ``sys._MEIPASS`` (a temp dir deleted on exit).
- Backup protection (R9): one shared ``is_protected_backup`` for every pruner.
- Verified online backups (A6, A9, A10): SQLite online backup API + integrity_check + sha256.
- Maintenance mode (R8, A11): a process-wide write block when startup upgrade fails.
"""
from __future__ import annotations

import hashlib
import logging
import os
import shutil
import sqlite3
import sys
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Mapping, MutableMapping, Optional, Union
from urllib.parse import unquote

logger = logging.getLogger("db_safety")

PathLike = Union[str, Path]

REPO_ROOT = Path(__file__).resolve().parent.parent

# Backups that rollback depends on. No pruner may ever delete them (R9).
PRE_INSTALL_PREFIX = "pre_install_"
PRE_UPDATE_PREFIX = "pre_update_"
PRE_MIGRATION_PREFIX = "pre_migration_"
PRE_RESTORE_PREFIX = "pre_restore_"
PROTECTED_BACKUP_PREFIXES = (PRE_INSTALL_PREFIX, PRE_UPDATE_PREFIX, PRE_MIGRATION_PREFIX, PRE_RESTORE_PREFIX)
# Backup families owned by other tools; a pruner may only touch its own family.
DAILY_BACKUP_PREFIX = "daily_backup_"
AUTO_PRE_UPGRADE_PREFIX = "auto_pre_upgrade_"
PRODUCTION_SYNC_PREFIX = "psync_"
# Minimum number of newest files every pruner keeps in its own family (R9).
MIN_BACKUPS_KEPT = 7

KEY_CONFLICT_RECOVERY = (
    "\nKeep both .env files. Ask the administrator to verify the pre-upgrade key against "
    "an isolated backup before reconciling the two files. Do not generate a replacement key.\n"
    "احتفظ بملفَي .env واطلب من المسؤول التحقق من مفتاح ما قبل الترقية على نسخة احتياطية معزولة "
    "قبل توحيد المفتاح في الملفين. لا تنشئ مفتاحًا بديلًا."
)

KEY_MISMATCH_RECOVERY = (
    "\nDo not delete configuration files or generate replacement keys. "
    "Ask the administrator to verify the matching pre-upgrade key against an isolated backup.\n"
    "تعذر التحقق من مفاتيح التشفير. لا تحذف ملفات الإعدادات ولا تنشئ مفاتيح بديلة. "
    "اطلب من المسؤول التحقق من مفتاح ما قبل الترقية المطابق على نسخة احتياطية معزولة."
)


# ----------------------------------------------------------------------------
# Runtime paths
# ----------------------------------------------------------------------------

def is_frozen_build() -> bool:
    """True inside the PyInstaller executable (the production laptop build). Not overridable by env."""
    return bool(getattr(sys, "frozen", False))


def app_base_dir() -> Path:
    """Directory holding runtime files: the executable's folder when frozen, the repo root otherwise."""
    if is_frozen_build():
        return Path(sys.executable).resolve().parent
    return REPO_ROOT


def sqlite_path_from_url(database_url: Optional[str], *, base_dir: Optional[Path] = None) -> Optional[Path]:
    """Parse a SQLite DATABASE_URL into a filesystem Path; return None for non-SQLite or in-memory URLs."""
    if not database_url:
        return None
    raw = database_url.strip()
    if "://" not in raw:
        return None
    scheme, rest = raw.split("://", 1)
    if scheme.lower().split("+", 1)[0] != "sqlite":
        return None
    path_part = unquote(rest.split("#", 1)[0].split("?", 1)[0])
    if path_part.lstrip("/").lower().startswith("file:"):
        path_part = path_part.lstrip("/")[5:]
    if not path_part or path_part == "/" or path_part.lower() in (":memory:", "/:memory:"):
        return None
    if path_part.startswith("/") and not path_part.startswith("//"):
        candidate = path_part[1:]
    elif path_part.startswith("//"):
        stripped = path_part.lstrip("/")
        if len(stripped) >= 2 and stripped[1] == ":" and stripped[0].isalpha():
            candidate = stripped
        else:
            candidate = "/" + stripped
    else:
        candidate = path_part
    if len(candidate) >= 3 and candidate[0] == "/" and candidate[1].isalpha() and candidate[2] == ":":
        candidate = candidate[1:]
    if not candidate or candidate.lower() == ":memory:":
        return None
    p = Path(candidate)
    if not p.is_absolute():
        p = (base_dir if base_dir is not None else app_base_dir()) / p
    return p


def user_config_dir() -> Path:
    """Directory for user configuration outside Program Files (%APPDATA%/SorourLogistics or ~/.sorour_logistics)."""
    app_data = os.getenv("APPDATA") or os.getenv("LOCALAPPDATA")
    if app_data:
        return Path(app_data) / "SorourLogistics"
    return Path.home() / ".sorour_logistics"


def user_env_file_path() -> Path:
    """The .env file in the user's config directory (outside Program Files)."""
    return user_config_dir() / ".env"


_ENCRYPTED_BACKUP_MAGIC = b"SL_AESGCM_V1"


def parse_env_file(env_path: PathLike) -> dict[str, str]:
    """Read KEY=VALUE entries from an .env file without mutating os.environ."""
    p = Path(env_path)
    if not p.is_file():
        return {}
    entries: dict[str, str] = {}
    for raw_line in p.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if not key:
            continue
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        entries[key] = val
    return entries


def find_encrypted_backups(backups_dir: PathLike) -> list[Path]:
    """Return encrypted backup files (.enc or SL_AESGCM_V1 header) under backups_dir."""
    root = Path(backups_dir)
    if not root.exists():
        return []
    if not root.is_dir():
        return [root]
    try:
        candidates = sorted(root.rglob("*"))
    except OSError:
        return [root]
    matches: list[Path] = []
    for candidate in candidates:
        try:
            if not candidate.is_file():
                continue
        except OSError:
            matches.append(candidate)
            continue
        if candidate.name.lower().endswith(".enc"):
            matches.append(candidate)
            continue
        try:
            with open(candidate, "rb") as fh:
                if fh.read(len(_ENCRYPTED_BACKUP_MAGIC)) == _ENCRYPTED_BACKUP_MAGIC:
                    matches.append(candidate)
        except OSError:
            matches.append(candidate)
    return matches


def migrate_local_env_to_user_config(
    local_env: Optional[Path] = None,
    user_env: Optional[Path] = None,
) -> bool:
    """Copy legacy local .env to %APPDATA%/SorourLogistics/.env without deleting or overwriting."""
    src = Path(local_env) if local_env is not None else (app_base_dir() / ".env")
    dst = Path(user_env) if user_env is not None else user_env_file_path()
    if not src.is_file() or same_file(src, dst) or dst.exists():
        return False

    dst.parent.mkdir(parents=True, exist_ok=True)
    payload = src.read_bytes()
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
    if hasattr(os, "O_BINARY"):
        flags |= os.O_BINARY
    try:
        fd = os.open(dst, flags, 0o600)
    except FileExistsError:
        return False
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(payload)
    except Exception:
        raise
    try:
        shutil.copystat(src, dst)
    except OSError:
        pass
    logger.info("Copied legacy .env from %s to %s (legacy file preserved)", src, dst)
    return True


def env_file_path() -> Path:
    """Effective .env path:
    - In development (non-frozen): always app_base_dir() / ".env" (repo root).
    - In frozen build: %APPDATA%/SorourLogistics/.env (`user_env_file_path()`).
      When only a legacy app_base_dir() / ".env" exists, copy it without deleting or
      overwriting to user_env_file_path(); fall back to local_env only if user_env cannot
      be created while local_env exists.
    """
    local_env = app_base_dir() / ".env"
    if not is_frozen_build():
        return local_env

    user_env = user_env_file_path()
    if user_env.exists():
        return user_env

    if local_env.is_file():
        try:
            migrate_local_env_to_user_config(local_env=local_env, user_env=user_env)
            if user_env.exists():
                return user_env
        except OSError as exc:
            logger.warning("Could not copy legacy .env from %s to %s: %s", local_env, user_env, exc)
            return local_env

    return user_env


def version_file_path() -> Path:
    return app_base_dir() / "version.json"


# PyInstaller onefile bootloader state. A child that inherits these believes it is the second stage
# of OUR process and reuses our _MEI extraction folder, so a freshly installed backend.exe would run
# new Python code against the OLD bundled data files (alembic/versions) and skip its migrations.
_PYINSTALLER_ENV_PREFIXES = ("_PYI_", "_MEIPASS")
PYINSTALLER_RESET_ENV = "PYINSTALLER_RESET_ENVIRONMENT"


def reset_pyinstaller_environment(environ: Optional[MutableMapping[str, str]] = None) -> None:
    """
    In place (default ``os.environ``): drop every ``_PYI_*`` / ``_MEIPASS*`` key (case-insensitive, as
    Windows env names are) and set ``PYINSTALLER_RESET_ENVIRONMENT=1``, so any PyInstaller bootloader
    started from here (Setup -> frontend.exe -> backend.exe) runs as a fresh top-level process.
    The frozen backend calls this once at startup, before anything can spawn a child.
    """
    target = os.environ if environ is None else environ
    stale = [
        key for key in target
        if key.upper().startswith(_PYINSTALLER_ENV_PREFIXES) or key.upper() == PYINSTALLER_RESET_ENV
    ]
    for key in stale:
        del target[key]
    target[PYINSTALLER_RESET_ENV] = "1"


def clean_child_environment(base: Optional[Mapping[str, str]] = None) -> dict:
    """A cleaned copy of ``base`` (default ``os.environ``) for an explicit ``env=`` on a critical launch."""
    env = dict(os.environ if base is None else base)
    reset_pyinstaller_environment(env)
    return env


UNKNOWN_VERSION = "unknown"
_warned_missing_version_paths: set[str] = set()


def read_installed_version() -> str:
    """Installed version from version.json next to the executable (repo root in dev). Never raises:
    returns UNKNOWN_VERSION when the file is missing or malformed."""
    import json

    target = version_file_path()
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        warn_key = str(target)
        if warn_key not in _warned_missing_version_paths:
            _warned_missing_version_paths.add(warn_key)
            logger.warning("Cannot read installed version from %s: %s", target, exc)
        return UNKNOWN_VERSION
    version = data.get("version") if isinstance(data, dict) else None
    return version.strip() if isinstance(version, str) and version.strip() else UNKNOWN_VERSION


def default_db_path() -> Path:
    return app_base_dir() / "sorour_logistics.db"


def backups_dir_for(db_path: PathLike) -> Path:
    """Backups always live next to the database they protect."""
    return Path(db_path).resolve().parent / "backups"


def same_file(a: object, b: object) -> bool:
    """True when both paths resolve to the same file (case-insensitive on Windows). False when either is
    empty/None or a path cannot be resolved: callers that must fail closed treat False as "different"."""
    if not a or not b:
        return False
    if "\x00" in str(a) or "\x00" in str(b):
        return False
    try:
        return os.path.normcase(str(Path(str(a)).resolve())) == os.path.normcase(str(Path(str(b)).resolve()))
    except (OSError, ValueError):
        return False


def unique_backup_name(stem: str, backups_dir: Optional[PathLike]) -> str:
    """``<stem>.db``, or ``<stem>_N.db`` (N = 1, 2, ...) when that name is already taken in ``backups_dir``."""
    name = f"{stem}.db"
    if backups_dir is None:
        return name
    counter = 1
    while (Path(backups_dir) / name).exists():
        name = f"{stem}_{counter}.db"
        counter += 1
    return name


# ----------------------------------------------------------------------------
# Backup protection
# ----------------------------------------------------------------------------

def is_protected_backup(path: PathLike) -> bool:
    """True for backups rollback depends on: protected prefix in the file name (as a prefix or a
    ``_<prefix>`` token) or inside a protected folder such as ``backups/pre_install_<ver>_<ts>/``."""
    p = Path(path)
    name = p.name.lower()
    for prefix in PROTECTED_BACKUP_PREFIXES:
        if name.startswith(prefix) or f"_{prefix}" in name:
            return True
    parent_name = p.parent.name.lower()
    return any(parent_name.startswith(prefix) for prefix in PROTECTED_BACKUP_PREFIXES)


def select_prunable(files: Iterable[Path], keep: int, sort_key=None) -> list:
    """Return the files a pruner may delete: never protected files, never the newest ``keep``
    (floored at MIN_BACKUPS_KEPT). ``files`` must already be limited to the pruner's own family."""
    keep = max(int(keep), MIN_BACKUPS_KEPT)
    candidates = [Path(f) for f in files if not is_protected_backup(f)]
    key = sort_key or (lambda f: (f.stat().st_mtime, f.name))
    candidates.sort(key=key, reverse=True)
    return candidates[keep:]


# ----------------------------------------------------------------------------
# Verified online backup
# ----------------------------------------------------------------------------

class BackupVerificationError(RuntimeError):
    """The backup copy failed PRAGMA integrity_check (or could not be verified)."""


@dataclass(frozen=True)
class BackupResult:
    path: Path
    sha256: str
    size_bytes: int
    integrity: str


def sha256_file(path: PathLike) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def check_integrity(db_path: PathLike) -> str:
    """Return the first row of PRAGMA integrity_check ('ok' when healthy). Never creates the file."""
    p = Path(db_path)
    if not p.exists():
        raise FileNotFoundError(str(p))
    conn = sqlite3.connect(str(p))
    try:
        row = conn.execute("PRAGMA integrity_check;").fetchone()
        return str(row[0]) if row else "no result"
    finally:
        conn.close()


def quick_check(db_path: PathLike) -> str:
    """First row of PRAGMA quick_check ('ok' when healthy). Never creates the file; FileNotFoundError if missing."""
    p = Path(db_path)
    if not p.exists():
        raise FileNotFoundError(str(p))
    conn = sqlite3.connect(f"{p.resolve().as_uri()}?mode=ro", uri=True)
    try:
        row = conn.execute("PRAGMA quick_check;").fetchone()
        return str(row[0]) if row else "no result"
    finally:
        conn.close()


def sqlite_online_backup(src: PathLike, dest: PathLike, *, overwrite: bool = False) -> BackupResult:
    """Copy ``src`` to ``dest`` with the SQLite online backup API (consistent even while the app
    writes in WAL mode), then verify ``dest`` with integrity_check and record its sha256.

    - ``overwrite=False`` (backups): refuses an existing ``dest``, stores the copy in rollback-journal
      mode so it is a single self-contained file, and deletes it again if verification fails.
    - ``overwrite=True`` (restore into an existing DB): the copy is one transaction on ``dest``, so a
      failure leaves ``dest`` unchanged; the caller must verify ``src`` first.
    """
    src_p = Path(src)
    dest_p = Path(dest)
    if not src_p.exists():
        raise FileNotFoundError(f"Source database not found: {src_p}")
    if dest_p.exists():
        if not overwrite:
            raise FileExistsError(f"Backup destination already exists: {dest_p}")
        if dest_p.resolve() == src_p.resolve():
            raise ValueError("Source and destination are the same database file.")
    dest_p.parent.mkdir(parents=True, exist_ok=True)

    created_new = not dest_p.exists()
    src_conn = sqlite3.connect(str(src_p), timeout=30)
    try:
        dst_conn = sqlite3.connect(str(dest_p), timeout=30)
        try:
            src_conn.backup(dst_conn)
            if created_new:
                dst_conn.execute("PRAGMA journal_mode=DELETE;")
            dst_conn.commit()
        finally:
            dst_conn.close()
    except Exception:
        if created_new:
            _unlink_quietly(dest_p)
        raise
    finally:
        src_conn.close()

    try:
        integrity = check_integrity(dest_p)
    except Exception as exc:
        if created_new:
            _unlink_quietly(dest_p)
        raise BackupVerificationError(f"Could not verify backup {dest_p.name}: {exc}") from exc
    if integrity != "ok":
        if created_new:
            _unlink_quietly(dest_p)
        raise BackupVerificationError(f"integrity_check failed for {dest_p.name}: {integrity}")

    return BackupResult(
        path=dest_p,
        sha256=sha256_file(dest_p),
        size_bytes=dest_p.stat().st_size,
        integrity=integrity,
    )


def _unlink_quietly(path: Path) -> None:
    for candidate in (path, Path(f"{path}-wal"), Path(f"{path}-shm"), Path(f"{path}-journal")):
        try:
            candidate.unlink(missing_ok=True)
        except OSError as exc:
            logger.warning("Could not remove failed backup file %s: %s", candidate, exc)


def checkpoint_wal(db_path: PathLike) -> bool:
    """Best-effort PRAGMA wal_checkpoint(PASSIVE) before a clean shutdown (A17)."""
    p = Path(db_path)
    if not p.exists():
        return False
    try:
        conn = sqlite3.connect(str(p), timeout=5)
        try:
            conn.execute("PRAGMA wal_checkpoint(PASSIVE);")
        finally:
            conn.close()
        return True
    except sqlite3.Error as exc:
        logger.warning("WAL checkpoint on shutdown failed: %s", exc)
        return False


# ----------------------------------------------------------------------------
# Maintenance mode (writes blocked after a failed startup upgrade)
# ----------------------------------------------------------------------------

MAINTENANCE_DETAIL = (
    "النظام في وضع الصيانة (قراءة فقط) بسبب فشل ترقية قاعدة البيانات عند التشغيل. "
    "لم يتم حفظ أي تعديل. برجاء التواصل مع الدعم الفني."
)
_READ_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
# Non-read requests still allowed while writes are blocked: session handling (no user/role writes),
# health, shutdown and the app-update flow (the way out of a failed upgrade).
_WRITE_ALLOWED_EXACT = frozenset({
    "/health",
    "/api/v1/health",
    "/shutdown",
    "/api/v1/shutdown",
    "/api/v1/auth/login",
    "/api/v1/auth/refresh",
    "/api/v1/auth/logout",
})
_WRITE_ALLOWED_PREFIXES = ("/api/v1/app-update/",)

_maintenance_lock = threading.Lock()
_maintenance_state = {"active": False, "reason": ""}


def enter_maintenance_mode(reason: str) -> None:
    with _maintenance_lock:
        _maintenance_state["active"] = True
        _maintenance_state["reason"] = reason
    logger.critical("MAINTENANCE MODE: database writes are blocked. Reason: %s", reason)


def clear_maintenance_mode() -> None:
    with _maintenance_lock:
        _maintenance_state["active"] = False
        _maintenance_state["reason"] = ""


def is_maintenance_mode() -> bool:
    return bool(_maintenance_state["active"])


def maintenance_reason() -> str:
    return str(_maintenance_state["reason"])


def is_request_allowed_in_maintenance(method: str, path: str) -> bool:
    if method.upper() in _READ_METHODS:
        return True
    if (path.rstrip("/") or "/") in _WRITE_ALLOWED_EXACT:
        return True
    return any(path.startswith(prefix) for prefix in _WRITE_ALLOWED_PREFIXES)


# ----------------------------------------------------------------------------
# Database file NTFS ACL hardening (Windows, opt-in / frozen production only)
# ----------------------------------------------------------------------------

_TRUTHY_ENV = frozenset({"1", "true", "yes", "on"})


def _is_temp_path(path: Path) -> bool:
    """Return True when path resides inside a system/pytest temporary directory."""
    import tempfile

    try:
        resolved = path.resolve()
        temp_root = Path(tempfile.gettempdir()).resolve()
        if resolved == temp_root or temp_root in resolved.parents:
            return True
    except OSError:
        pass
    lowered = str(path).replace("\\", "/").lower()
    return "/temp/" in lowered or "/tmp/" in lowered or "pytest-" in lowered


def _get_current_user_sid_windows() -> str:
    """Return the current Windows user SID via ``whoami /user /fo csv /nh``."""
    import csv
    import io
    import subprocess

    res = subprocess.run(
        ["whoami", "/user", "/fo", "csv", "/nh"],
        capture_output=True,
        text=True,
        timeout=10,
        check=True,
    )
    row = next(csv.reader(io.StringIO(res.stdout)))
    if len(row) >= 2 and row[1].strip().startswith("S-"):
        return row[1].strip()
    raise RuntimeError("Invalid whoami SID output")


def harden_database_file_permissions(db_path: PathLike, *, force: bool = False) -> bool:
    """Apply SID-based restrictive NTFS ACLs to the SQLite DB and its WAL/SHM sidecars.

    Safe no-op returning ``False`` when:
    - Not running on Windows (``os.name != 'nt'``)
    - Running inside pytest (unless ``force=True``)
    - Not a frozen production build and ``IMPORTFLOW_ENFORCE_DB_ACLS`` is not truthy (unless ``force=True``)
    - Target lies under a temporary directory (unless ``force=True``)
    - No target DB files exist on disk

    Grants Full Control only to the current user SID, SYSTEM (``*S-1-5-18``), and
    Administrators (``*S-1-5-32-544``). Never raises; logs warnings on failure.
    """
    if os.name != "nt":
        return False
    if not force:
        if os.getenv("PYTEST_CURRENT_TEST"):
            return False
        opt_in = (os.getenv("IMPORTFLOW_ENFORCE_DB_ACLS") or "").strip().lower() in _TRUTHY_ENV
        if not is_frozen_build() and not opt_in:
            return False

    base = Path(db_path)
    if not force and _is_temp_path(base):
        return False

    targets = [p for p in (base, Path(f"{base}-wal"), Path(f"{base}-shm")) if p.exists()]
    if not targets:
        return False

    import subprocess

    try:
        owner_sid = _get_current_user_sid_windows()
    except Exception as exc:  # noqa: BLE001
        logger.warning("Skipping DB ACL hardening; could not resolve current user SID: %s", exc)
        return False

    all_ok = True
    for target in targets:
        try:
            subprocess.run(
                [
                    "icacls",
                    str(target),
                    "/inheritance:r",
                    "/grant:r",
                    f"*{owner_sid}:(F)",
                    "*S-1-5-18:(F)",
                    "*S-1-5-32-544:(F)",
                ],
                capture_output=True,
                text=True,
                timeout=15,
                check=True,
            )
            logger.info("Applied restrictive NTFS ACL to %s", target.name)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Failed to apply NTFS ACL to %s: %s", target, exc)
            all_ok = False
    return all_ok
