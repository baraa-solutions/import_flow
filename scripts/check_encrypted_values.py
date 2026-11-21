#!/usr/bin/env python3
"""
scripts/check_encrypted_values.py
=================================
Read-only database auditing script for encrypted values (WP-1.8).

Counts encrypted values (starting with 'enc:') across database tables,
primarily `email_settings`. Tests decryption against configured SECRET_KEY,
optional PREVIOUS_SECRET_KEYS, and an optional legacy key.

Safety guarantees:
- Default: Targets a database COPY (e.g. `sorour_logistics_copy.db`).
- Refuses to run on the canonical ACTIVE database (`sorour_logistics.db`)
  unless the `--allow-active` flag is explicitly passed.
- Opens SQLite connection strictly in URI read-only mode (`mode=ro`).
- Computes SHA-256 before and after inspection to prove the database was never mutated.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import sys
from pathlib import Path
from typing import Any, Dict, Optional


def compute_file_sha256(filepath: str | Path) -> str:
    """Compute SHA-256 checksum of a file."""
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def check_encrypted_values(
    db_path: str | Path,
    allow_active: bool = False,
    legacy_key: Optional[str] = None,
) -> Dict[str, Any]:
    resolved_path = Path(db_path).resolve()
    repo_root = Path(__file__).resolve().parents[1]
    canonical_active_db = (repo_root / "sorour_logistics.db").resolve()

    # Safety Guard: refuse active database unless --allow-active is set
    if resolved_path == canonical_active_db and not allow_active:
        raise PermissionError(
            f"REFUSAL: Target database '{resolved_path.name}' is the canonical ACTIVE database. "
            f"To prevent accidental locks or state interference, please run on a database copy, "
            f"or pass '--allow-active' if you intentionally intend to audit the active database read-only."
        )

    if not resolved_path.exists():
        raise FileNotFoundError(f"Target database file not found: {resolved_path}")

    # Compute hash before reading
    hash_before = compute_file_sha256(resolved_path)

    # Import cryptography helpers if available
    try:
        from cryptography.fernet import Fernet, InvalidToken
        import base64

        def make_cipher(secret: str):
            k = hashlib.sha256(secret.encode("utf-8")).digest()
            return Fernet(base64.urlsafe_b64encode(k))
    except ImportError:
        Fernet = None
        InvalidToken = Exception
        make_cipher = None

    current_secret = os.getenv("SECRET_KEY", "").strip()
    current_cipher = make_cipher(current_secret) if (make_cipher and current_secret) else None

    prev_keys_raw = os.getenv("PREVIOUS_SECRET_KEYS") or os.getenv("SECRET_KEY_FALLBACKS") or ""
    prev_ciphers = [
        make_cipher(k.strip())
        for k in prev_keys_raw.split(",")
        if k.strip() and make_cipher
    ]

    legacy_cipher = make_cipher(legacy_key.strip()) if (make_cipher and legacy_key) else None

    # Connect strictly in read-only URI mode
    uri_path = f"file:{resolved_path.as_posix()}?mode=ro"
    conn = sqlite3.connect(uri_path, uri=True)
    cursor = conn.cursor()

    report: Dict[str, Any] = {
        "db_path": str(resolved_path),
        "hash_before": hash_before,
        "email_settings": {
            "table_exists": False,
            "total_rows": 0,
            "plaintext_passwords": 0,
            "encrypted_passwords": 0,
            "decryptable_with_current_key": 0,
            "decryptable_with_previous_keys": 0,
            "decryptable_with_legacy_key": 0,
            "undecryptable": 0,
        },
        "hash_after": None,
        "hash_unchanged": False,
    }

    try:
        # Check if email_settings table exists
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='email_settings'")
        if cursor.fetchone():
            table_rep = report["email_settings"]
            table_rep["table_exists"] = True

            # In SQLite schema, the column name is 'password' (mapped to _password in model)
            cursor.execute("PRAGMA table_info(email_settings)")
            cols = [col[1] for col in cursor.fetchall()]
            pwd_col = "password" if "password" in cols else "_password"

            cursor.execute(f"SELECT settings_id, {pwd_col} FROM email_settings")
            rows = cursor.fetchall()
            table_rep["total_rows"] = len(rows)

            for settings_id, pwd in rows:
                if not pwd:
                    continue
                if not pwd.startswith("enc:"):
                    table_rep["plaintext_passwords"] += 1
                    continue

                table_rep["encrypted_passwords"] += 1
                token_bytes = pwd[4:].encode("utf-8")

                decrypted = False
                # Try current key
                if current_cipher:
                    try:
                        current_cipher.decrypt(token_bytes)
                        table_rep["decryptable_with_current_key"] += 1
                        decrypted = True
                    except InvalidToken:
                        pass

                # Try previous keys
                if not decrypted and prev_ciphers:
                    for pc in prev_ciphers:
                        try:
                            pc.decrypt(token_bytes)
                            table_rep["decryptable_with_previous_keys"] += 1
                            decrypted = True
                            break
                        except InvalidToken:
                            pass

                # Try legacy key
                if not decrypted and legacy_cipher:
                    try:
                        legacy_cipher.decrypt(token_bytes)
                        table_rep["decryptable_with_legacy_key"] += 1
                        decrypted = True
                    except InvalidToken:
                        pass

                if not decrypted:
                    table_rep["undecryptable"] += 1
    finally:
        conn.close()

    # Compute hash after reading to prove read-only guarantee
    hash_after = compute_file_sha256(resolved_path)
    report["hash_after"] = hash_after
    report["hash_unchanged"] = (hash_before == hash_after)

    if not report["hash_unchanged"]:
        raise RuntimeError("CRITICAL ERROR: Database hash changed during read-only inspection!")

    return report


def main():
    parser = argparse.ArgumentParser(
        description="Audit encrypted values in an ImportFlow SQLite database copy."
    )
    parser.add_argument(
        "--db-path",
        default="sorour_logistics_copy.db",
        help="Path to database copy to inspect (default: sorour_logistics_copy.db)",
    )
    parser.add_argument(
        "--allow-active",
        action="store_true",
        help="Allow running read-only inspection directly on the canonical active database",
    )
    parser.add_argument(
        "--legacy-key",
        default=None,
        help="Optional legacy key to test against stored encrypted values",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output raw JSON results",
    )

    args = parser.parse_args()

    try:
        report = check_encrypted_values(
            db_path=args.db_path,
            allow_active=args.allow_active,
            legacy_key=args.legacy_key,
        )
    except PermissionError as err:
        sys.stderr.write(f"\n{err}\n\n")
        sys.exit(1)
    except FileNotFoundError as err:
        sys.stderr.write(f"\nError: {err}\n\n")
        sys.exit(1)

    if args.json:
        print(json.dumps(report, indent=2))
        return

    print("=" * 70)
    print(" ImportFlow ERP — Encrypted Values Audit Report (WP-1.8)")
    print("=" * 70)
    print(f" Database Path  : {report['db_path']}")
    print(f" Hash (SHA-256) : {report['hash_before']}")
    print(f" Hash Unchanged : {report['hash_unchanged']} (Zero writes verified)")
    print("-" * 70)
    es = report["email_settings"]
    if not es["table_exists"]:
        print(" Table 'email_settings' does not exist in this database.")
    else:
        print(f" Total Rows in email_settings       : {es['total_rows']}")
        print(f" Plaintext Passwords                : {es['plaintext_passwords']}")
        print(f" Encrypted ('enc:') Passwords       : {es['encrypted_passwords']}")
        print(f" Decryptable with Current Key       : {es['decryptable_with_current_key']}")
        print(f" Decryptable with Previous Keys     : {es['decryptable_with_previous_keys']}")
        if args.legacy_key:
            print(f" Decryptable with Legacy Key        : {es['decryptable_with_legacy_key']}")
        print(f" Undecryptable / Key Mismatch       : {es['undecryptable']}")
    print("=" * 70)


if __name__ == "__main__":
    main()
