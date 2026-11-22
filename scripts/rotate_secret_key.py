#!/usr/bin/env python3
"""
ImportFlow ERP — Secret Key Rotation Script (WP-A7)
===================================================
Re-encrypts stored credentials in `email_settings.password` from old key(s) to a new primary key
using Fernet / MultiFernet cryptographic support.

Safety Features:
- Dry-run by default: does not modify the database or create backups unless --commit or --no-dry-run is passed.
- Explicit target only: operates strictly on the file passed to --db-path.
- Active DB Refusal: refuses to operate on the canonical active database (`sorour_logistics.db` resolved
  via `utils.db_safety.default_db_path()`) unless --allow-active is explicitly provided.
- Verified Online Backup: creates a verified backup (SQLite backup API + integrity_check + sha256)
  before committing any writes to disk.
- Zero Secret Leakage: secret keys and plaintext credentials are never printed to console, logs, or error messages.
- Atomic commit: commits changes only if no decryption failures occur across records.
- Standard Exit Codes: 0 on success, non-zero (1 or 2) on failure.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
from datetime import datetime
import json
import logging
import os
from pathlib import Path
import sqlite3
import sys
from typing import Any, Dict, List, Optional, Sequence, Union

# Ensure repository root is on sys.path
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from cryptography.fernet import Fernet, MultiFernet, InvalidToken

from utils.db_safety import (
    PRE_MIGRATION_PREFIX,
    BackupResult,
    backups_dir_for,
    default_db_path,
    same_file,
    sqlite_online_backup,
    unique_backup_name,
)
from modules.smart_email_listener import crypto as email_crypto
from modules.common.secrets_config import get_previous_secret_keys

logger = logging.getLogger("rotate_secret_key")

ENC_PREFIX = email_crypto.ENC_PREFIX  # "enc:"

EXIT_SUCCESS = 0
EXIT_ERROR = 1
EXIT_REFUSED = 2


@dataclass
class RotationResult:
    db_path: str
    examined: int = 0
    re_encrypted: int = 0
    unchanged: int = 0
    failed: int = 0
    dry_run: bool = True
    backup_path: Optional[str] = None
    success: bool = True


def is_active_database(target_path: Union[str, Path]) -> bool:
    """
    Check if the target path resolves to the canonical active database.
    Safe against symlinks, case-sensitivity differences, and relative paths.
    """
    if not target_path:
        return False
    try:
        active = default_db_path().resolve()
        target = Path(target_path).resolve()
        return same_file(target, active) or (target == active)
    except Exception:
        # Fallback to file name match if resolution fails
        return Path(target_path).name.lower() == "sorour_logistics.db"


def resolve_keys(
    new_key: Optional[str] = None,
    old_keys: Optional[Union[str, Sequence[str]]] = None,
) -> tuple[str, list[str]]:
    """
    Resolve new and old secret keys from arguments or environment.
    Never prints or logs the raw keys.
    """
    # 1. Resolve new key
    resolved_new = (new_key or os.getenv("NEW_SECRET_KEY") or os.getenv("SECRET_KEY") or "").strip()
    if not resolved_new:
        raise ValueError(
            "Missing new secret key. Provide --new-key or set SECRET_KEY / NEW_SECRET_KEY in environment."
        )

    # 2. Resolve old keys
    collected_old: list[str] = []
    if old_keys is not None:
        if isinstance(old_keys, str):
            items = old_keys.split(",")
        else:
            items = []
            for entry in old_keys:
                items.extend(entry.split(","))
        for item in items:
            k = item.strip()
            if k and k != resolved_new and k not in collected_old:
                collected_old.append(k)

    # Also check environment variables for fallback old keys
    env_old_raw = (
        os.getenv("OLD_SECRET_KEY")
        or os.getenv("PREVIOUS_SECRET_KEYS")
        or os.getenv("SECRET_KEY_FALLBACKS")
        or ""
    )
    for item in env_old_raw.split(","):
        k = item.strip()
        if k and k != resolved_new and k not in collected_old:
            collected_old.append(k)

    # Also include any keys returned by central config helper
    for k in get_previous_secret_keys():
        if k and k != resolved_new and k not in collected_old:
            collected_old.append(k)

    return resolved_new, collected_old


def rotate_secret_key(
    db_path: Union[str, Path],
    new_key: Optional[str] = None,
    old_keys: Optional[Union[str, Sequence[str]]] = None,
    *,
    dry_run: bool = True,
    allow_active: bool = False,
    backups_dir: Optional[Union[str, Path]] = None,
) -> RotationResult:
    """
    Re-encrypt credentials in email_settings.password from old key(s) to new_key.

    Parameters:
    - db_path: Path to the SQLite database.
    - new_key: New primary key.
    - old_keys: List or comma-separated string of old keys.
    - dry_run: If True (default), does not modify DB or create backup.
    - allow_active: If False (default), refuses canonical active database.
    - backups_dir: Optional directory for backup storage.
    """
    if not db_path:
        raise ValueError("Target database path must be specified.")

    resolved_path = Path(db_path).resolve()

    # Active DB Refusal Guard
    if is_active_database(resolved_path) and not allow_active:
        raise PermissionError(
            f"REFUSAL: Target database '{resolved_path.name}' resolves to the canonical ACTIVE database ({resolved_path}). "
            f"Secret key rotation refuses to modify the active database without explicit --allow-active flag."
        )

    if not resolved_path.is_file():
        raise FileNotFoundError(f"Database file not found: {resolved_path}")

    # Resolve keys safely (never exposed in exceptions or logs)
    resolved_new_key, resolved_old_keys = resolve_keys(new_key, old_keys)

    # Build ciphers
    new_cipher = email_crypto._fernet_for(resolved_new_key)
    old_ciphers = [email_crypto._fernet_for(k) for k in resolved_old_keys]
    multi_fernet = MultiFernet([new_cipher] + old_ciphers)

    conn = sqlite3.connect(str(resolved_path), timeout=30)
    try:
        cursor = conn.cursor()

        # Check if email_settings table exists
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='email_settings'")
        if not cursor.fetchone():
            logger.info("Table 'email_settings' does not exist in target database.")
            return RotationResult(
                db_path=str(resolved_path),
                examined=0,
                re_encrypted=0,
                unchanged=0,
                failed=0,
                dry_run=dry_run,
                backup_path=None,
                success=True,
            )

        # Detect columns
        cursor.execute("PRAGMA table_info(email_settings)")
        cols = [col[1] for col in cursor.fetchall()]
        pwd_col = "password" if "password" in cols else ("_password" if "_password" in cols else None)
        if not pwd_col:
            logger.info("No password column found in 'email_settings' table.")
            return RotationResult(
                db_path=str(resolved_path),
                examined=0,
                re_encrypted=0,
                unchanged=0,
                failed=0,
                dry_run=dry_run,
                backup_path=None,
                success=True,
            )

        pk_col = "settings_id" if "settings_id" in cols else ("id" if "id" in cols else cols[0])

        cursor.execute(f"SELECT {pk_col}, {pwd_col} FROM email_settings")
        rows = cursor.fetchall()

        examined = len(rows)
        re_encrypted = 0
        unchanged = 0
        failed = 0
        updates: list[tuple[str, Any]] = []

        for row_id, raw_pwd in rows:
            if not raw_pwd or not isinstance(raw_pwd, str):
                unchanged += 1
                continue

            if not raw_pwd.startswith(ENC_PREFIX):
                # Plaintext password (not encrypted under an old Fernet key)
                unchanged += 1
                continue

            token_str = raw_pwd[len(ENC_PREFIX):]
            token_bytes = token_str.encode("utf-8")

            # 1. Check if already encrypted with the new key
            try:
                new_cipher.decrypt(token_bytes)
                unchanged += 1
                continue
            except (InvalidToken, Exception):
                pass

            # 2. Attempt re-encryption via MultiFernet
            try:
                rotated_token = multi_fernet.rotate(token_bytes)
                new_val = f"{ENC_PREFIX}{rotated_token.decode('utf-8')}"
                updates.append((new_val, row_id))
                re_encrypted += 1
            except (InvalidToken, Exception):
                failed += 1
                logger.warning(
                    "Record id=%s in email_settings could not be decrypted with configured keys; left unchanged.",
                    row_id,
                )

        backup_path: Optional[str] = None
        success = (failed == 0)

        if not dry_run:
            if failed > 0:
                logger.error(
                    "Rotation encountered %d failed record(s). Aborting write to prevent database corruption.",
                    failed,
                )
            elif updates:
                # Create verified backup before writing
                target_backups_dir = Path(backups_dir) if backups_dir else backups_dir_for(resolved_path)
                target_backups_dir.mkdir(parents=True, exist_ok=True)
                stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                backup_file_name = unique_backup_name(
                    f"{PRE_MIGRATION_PREFIX}key_rotation_{resolved_path.stem}_{stamp}",
                    target_backups_dir,
                )
                backup_dest = target_backups_dir / backup_file_name
                backup_result: BackupResult = sqlite_online_backup(resolved_path, backup_dest)
                backup_path = str(backup_result.path)
                logger.info("Verified pre-rotation backup created: %s", backup_path)

                # Commit updates in atomic batch
                cursor.executemany(
                    f"UPDATE email_settings SET {pwd_col} = ? WHERE {pk_col} = ?",
                    updates,
                )
                conn.commit()
                logger.info("Successfully committed %d re-encrypted record(s).", len(updates))

        return RotationResult(
            db_path=str(resolved_path),
            examined=examined,
            re_encrypted=re_encrypted,
            unchanged=unchanged,
            failed=failed,
            dry_run=dry_run,
            backup_path=backup_path,
            success=success,
        )
    finally:
        conn.close()


def print_summary(result: RotationResult) -> None:
    mode_str = (
        "DRY-RUN (no changes written to DB; pass --commit or --no-dry-run to commit)"
        if result.dry_run
        else "COMMIT (changes committed to DB)"
    )
    print("=" * 70)
    print(" ImportFlow ERP — Secret Key Rotation (WP-A7)")
    print("=" * 70)
    print(f" Database Path  : {result.db_path}")
    print(f" Execution Mode : {mode_str}")
    if result.backup_path:
        print(f" Backup Created : {result.backup_path}")
    print("-" * 70)
    print(f" Records Examined     : {result.examined}")
    print(f" Records Re-encrypted : {result.re_encrypted}")
    print(f" Records Unchanged    : {result.unchanged}")
    print(f" Records Failed       : {result.failed}")
    print("=" * 70)
    if not result.success:
        print(f"[FAILED] Key rotation finished with {result.failed} error(s).", file=sys.stderr)
    elif result.dry_run:
        print("[OK] Dry run completed successfully. No changes made.")
    else:
        print("[OK] Key rotation completed successfully.")


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Re-encrypt stored secrets in email_settings from old key(s) to new key."
    )
    parser.add_argument(
        "--db-path", "--db",
        dest="db_path",
        required=True,
        help="Path to the SQLite database file to rotate (required)",
    )
    parser.add_argument(
        "--new-key",
        default=None,
        help="New secret key (defaults to SECRET_KEY or NEW_SECRET_KEY env var)",
    )
    parser.add_argument(
        "--old-key",
        action="append",
        dest="old_keys",
        default=None,
        help="Old secret key(s) for decryption (can be specified multiple times, comma-separated, or via PREVIOUS_SECRET_KEYS env var)",
    )
    parser.add_argument(
        "--dry-run",
        dest="commit",
        action="store_false",
        default=False,
        help="Perform dry-run without writing to database (default: True)",
    )
    parser.add_argument(
        "--commit", "--no-dry-run",
        dest="commit",
        action="store_true",
        help="Commit re-encrypted records to database (creates a backup before writing)",
    )
    parser.add_argument(
        "--allow-active",
        action="store_true",
        help="Allow operation on the canonical active database (refused by default)",
    )
    parser.add_argument(
        "--backups-dir",
        default=None,
        help="Optional custom backup directory (default: <db_folder>/backups)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output results as JSON",
    )

    args = parser.parse_args(argv)

    try:
        result = rotate_secret_key(
            db_path=args.db_path,
            new_key=args.new_key,
            old_keys=args.old_keys,
            dry_run=not args.commit,
            allow_active=args.allow_active,
            backups_dir=args.backups_dir,
        )
    except PermissionError as exc:
        sys.stderr.write(f"\n[REFUSED] {exc}\n\n")
        return EXIT_REFUSED
    except (FileNotFoundError, ValueError) as exc:
        sys.stderr.write(f"\n[ERROR] {exc}\n\n")
        return EXIT_ERROR
    except Exception as exc:
        sys.stderr.write(f"\n[FATAL] Unexpected error: {exc}\n\n")
        return EXIT_ERROR

    if args.json:
        print(json.dumps(asdict(result), indent=2))
    else:
        print_summary(result)

    return EXIT_SUCCESS if result.success else EXIT_ERROR


if __name__ == "__main__":
    sys.exit(main())
