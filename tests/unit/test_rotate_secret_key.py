"""
Unit Tests for WP-A7: Secret Key Rotation Script
tests/unit/test_rotate_secret_key.py
================================================
Covers:
1. Refusal of the canonical active database without --allow-active.
2. Dry-run mode by default (zero writes, database hash untouched, no backup created).
3. Actual re-encryption with temporary test DB, verified online backup, and MultiFernet decryption.
4. Multi-key rotation support (rotating records encrypted across different legacy keys).
5. Negative tests:
   - Invalid DB path (non-existent file, directory).
   - Corrupt / malformed encrypted payload.
   - Missing new key (neither argument nor environment variable provided).
6. Security guard: secret keys and plaintext credentials are never printed to console or logs.
7. CLI entrypoint options (--json, --commit, --dry-run, --allow-active, exit codes).
"""

from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path
import sqlite3
import pytest

from cryptography.fernet import InvalidToken, MultiFernet

from modules.smart_email_listener import crypto as email_crypto
from scripts.rotate_secret_key import (
    ENC_PREFIX,
    EXIT_ERROR,
    EXIT_REFUSED,
    EXIT_SUCCESS,
    RotationResult,
    is_active_database,
    main,
    rotate_secret_key,
)
from utils.db_safety import check_integrity, default_db_path


def compute_file_sha256(path: Path) -> str:
    """Compute SHA-256 checksum of a file."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def _make_test_key(prefix: str, suffix: str = "12345678901234567890123456") -> str:
    return f"{prefix}{suffix}"


def create_test_db(
    db_file: Path,
    rows: list[tuple[int, str, str]],
    pwd_col: str = "password",
    pk_col: str = "settings_id",
) -> None:
    """Helper to initialize a test SQLite database with email_settings table."""
    conn = sqlite3.connect(db_file)
    c = conn.cursor()
    c.execute(f"""
        CREATE TABLE email_settings (
            {pk_col} INTEGER PRIMARY KEY,
            email_address TEXT NOT NULL,
            {pwd_col} TEXT
        )
    """)
    c.executemany(
        f"INSERT INTO email_settings ({pk_col}, email_address, {pwd_col}) VALUES (?, ?, ?)",
        rows,
    )
    conn.commit()
    conn.close()


# ==============================================================================
# 1. Refusal of Active Database
# ==============================================================================

def test_refusal_of_active_db_without_allow_active(monkeypatch, tmp_path):
    """
    Key rotation must strictly refuse to operate on the canonical active database
    unless --allow-active is explicitly passed.
    """
    mock_active = tmp_path / "sorour_logistics.db"
    create_test_db(mock_active, [(1, "ops@sorour.com", "Plain123")])

    # Monkeypatch default_db_path so the test operates on our mock active file
    monkeypatch.setattr("scripts.rotate_secret_key.default_db_path", lambda: mock_active)

    # 1. Function call without allow_active must raise PermissionError
    with pytest.raises(PermissionError, match="REFUSAL: Target database .* resolves to the canonical ACTIVE database"):
        rotate_secret_key(
            db_path=mock_active,
            new_key="NewKey_32_Bytes_For_Rotation_Test!",
            allow_active=False,
        )

    # 2. CLI call without --allow-active must return EXIT_REFUSED (2)
    exit_code = main([
        "--db-path", str(mock_active),
        "--new-key", "NewKey_32_Bytes_For_Rotation_Test!",
    ])
    assert exit_code == EXIT_REFUSED

    # 3. With allow_active=True, it does not raise PermissionError (runs in dry-run mode)
    res = rotate_secret_key(
        db_path=mock_active,
        new_key="NewKey_32_Bytes_For_Rotation_Test!",
        allow_active=True,
        dry_run=True,
    )
    assert res.examined == 1
    assert res.unchanged == 1  # Plaintext is unchanged
    assert res.dry_run is True


def test_is_active_database_detection():
    """Verify is_active_database helper detects default active database correctly."""
    active = default_db_path()
    assert is_active_database(active) is True
    assert is_active_database(str(active)) is True
    assert is_active_database("completely_unrelated_custom.db") is False


# ==============================================================================
# 2. Dry-Run Mode
# ==============================================================================

def test_dry_run_mode_does_not_commit_changes(tmp_path):
    """
    Dry-run mode is default: examines records, calculates re-encryption in memory,
    but never writes to the database file (file hash unchanged) and never creates a backup.
    """
    db_file = tmp_path / "test_dry_run.db"
    old_key = "OldSecretKey_2025_Legacy_Version!"
    new_key = "NewSecretKey_2026_Upgraded_Fernet!"

    old_cipher = email_crypto._fernet_for(old_key)
    tok = old_cipher.encrypt(b"MySecretImapPassword").decode("utf-8")
    stored_old = f"{ENC_PREFIX}{tok}"

    create_test_db(db_file, [(1, "user@example.com", stored_old)])

    hash_before = compute_file_sha256(db_file)

    # Run in dry-run mode (dry_run=True is default)
    res = rotate_secret_key(
        db_path=db_file,
        new_key=new_key,
        old_keys=[old_key],
        dry_run=True,
    )

    assert res.examined == 1
    assert res.re_encrypted == 1
    assert res.unchanged == 0
    assert res.failed == 0
    assert res.dry_run is True
    assert res.backup_path is None
    assert res.success is True

    # Database file must be 100% byte-for-byte identical (Zero writes!)
    hash_after = compute_file_sha256(db_file)
    assert hash_after == hash_before

    # Verify stored password in DB is STILL the old value
    conn = sqlite3.connect(db_file)
    row = conn.execute("SELECT password FROM email_settings WHERE settings_id = 1").fetchone()
    conn.close()
    assert row[0] == stored_old

    # Verify no backups folder was created
    backups_dir = db_file.parent / "backups"
    assert not backups_dir.exists()


def test_dry_run_via_cli_default_flag(tmp_path, capsys):
    """CLI default without --commit or --no-dry-run runs in dry-run mode."""
    db_file = tmp_path / "test_cli_dry_run.db"
    old_key = _make_test_key("OldKey")
    new_key = _make_test_key("NewKey")

    old_cipher = email_crypto._fernet_for(old_key)
    tok = old_cipher.encrypt(b"SecretCliPassword").decode("utf-8")
    create_test_db(db_file, [(1, "user@example.com", f"{ENC_PREFIX}{tok}")])

    hash_before = compute_file_sha256(db_file)

    exit_code = main([
        "--db-path", str(db_file),
        "--new-key", new_key,
        "--old-key", old_key,
    ])

    assert exit_code == EXIT_SUCCESS
    assert compute_file_sha256(db_file) == hash_before

    captured = capsys.readouterr().out
    assert "DRY-RUN" in captured
    assert "Records Examined     : 1" in captured
    assert "Records Re-encrypted : 1" in captured


# ==============================================================================
# 3. Actual Re-encryption & MultiFernet Verification
# ==============================================================================

def test_actual_re_encryption_and_multifernet_verification(tmp_path):
    """
    Test actual re-encryption with --commit / dry_run=False:
    - Multiple old keys rotated in a single run.
    - Verified backup created before modification.
    - Re-encrypted records verifiable via MultiFernet with new key.
    - Old key alone can no longer decrypt the re-encrypted records.
    - Records already using new key or plaintext are unchanged.
    """
    db_file = tmp_path / "test_live_rotate.db"

    old_key1 = _make_test_key("HistoricalOldKey1_", "2024_Alfa")
    old_key2 = _make_test_key("HistoricalOldKey2_", "2025_Beta")
    new_key = _make_test_key("PrimaryNewKey_", "2026_GammaProduction")

    cipher_old1 = email_crypto._fernet_for(old_key1)
    cipher_old2 = email_crypto._fernet_for(old_key2)
    cipher_new = email_crypto._fernet_for(new_key)

    tok1 = cipher_old1.encrypt(b"MailPassword1").decode("utf-8")
    tok2 = cipher_old2.encrypt(b"MailPassword2").decode("utf-8")
    tok3 = cipher_new.encrypt(b"AlreadyNewPassword3").decode("utf-8")

    rows = [
        (1, "acc1@sorour.com", f"{ENC_PREFIX}{tok1}"),  # Old key 1 -> Re-encrypt
        (2, "acc2@sorour.com", f"{ENC_PREFIX}{tok2}"),  # Old key 2 -> Re-encrypt
        (3, "acc3@sorour.com", f"{ENC_PREFIX}{tok3}"),  # Already new key -> Unchanged
        (4, "acc4@sorour.com", "PlaintextPassword4"),    # Plaintext -> Unchanged
        (5, "acc5@sorour.com", ""),                      # Empty -> Unchanged
        (6, "acc6@sorour.com", None),                    # NULL -> Unchanged
    ]
    create_test_db(db_file, rows)

    # Execute rotation with commit
    res = rotate_secret_key(
        db_path=db_file,
        new_key=new_key,
        old_keys=[old_key1, old_key2],
        dry_run=False,
    )

    assert res.dry_run is False
    assert res.examined == 6
    assert res.re_encrypted == 2
    assert res.unchanged == 4
    assert res.failed == 0
    assert res.success is True
    assert res.backup_path is not None

    # 1. Verify backup file exists and passed integrity check
    backup_path = Path(res.backup_path)
    assert backup_path.exists()
    assert check_integrity(backup_path) == "ok"

    # In backup, row 1 still has the old token
    conn_b = sqlite3.connect(backup_path)
    b_row1 = conn_b.execute("SELECT password FROM email_settings WHERE settings_id = 1").fetchone()
    conn_b.close()
    assert b_row1[0] == f"{ENC_PREFIX}{tok1}"

    # 2. Verify updated database
    conn = sqlite3.connect(db_file)
    db_rows = dict(conn.execute("SELECT settings_id, password FROM email_settings").fetchall())
    conn.close()

    # MultiFernet with new key
    mf_new = MultiFernet([cipher_new])

    # Row 1: re-encrypted to new key
    row1_pwd = db_rows[1]
    assert row1_pwd.startswith(ENC_PREFIX)
    assert row1_pwd != f"{ENC_PREFIX}{tok1}"
    token_bytes1 = row1_pwd[len(ENC_PREFIX):].encode("utf-8")
    assert mf_new.decrypt(token_bytes1).decode("utf-8") == "MailPassword1"
    # Old key alone CANNOT decrypt now!
    with pytest.raises(InvalidToken):
        cipher_old1.decrypt(token_bytes1)

    # Row 2: re-encrypted to new key
    row2_pwd = db_rows[2]
    assert row2_pwd.startswith(ENC_PREFIX)
    assert row2_pwd != f"{ENC_PREFIX}{tok2}"
    token_bytes2 = row2_pwd[len(ENC_PREFIX):].encode("utf-8")
    assert mf_new.decrypt(token_bytes2).decode("utf-8") == "MailPassword2"
    with pytest.raises(InvalidToken):
        cipher_old2.decrypt(token_bytes2)

    # Row 3: already encrypted with new key, unchanged
    assert db_rows[3] == f"{ENC_PREFIX}{tok3}"
    token_bytes3 = db_rows[3][len(ENC_PREFIX):].encode("utf-8")
    assert mf_new.decrypt(token_bytes3).decode("utf-8") == "AlreadyNewPassword3"

    # Row 4: plaintext unchanged
    assert db_rows[4] == "PlaintextPassword4"

    # Row 5 & 6: empty / NULL unchanged
    assert db_rows[5] == ""
    assert db_rows[6] is None


def test_cli_commit_flag(tmp_path):
    """Test CLI execution with --commit successfully writes changes."""
    db_file = tmp_path / "test_cli_commit.db"
    old_key = "OldKeyCliCommit2025"
    new_key = "NewKeyCliCommit2026"

    old_cipher = email_crypto._fernet_for(old_key)
    tok = old_cipher.encrypt(b"CommittedSecret").decode("utf-8")
    create_test_db(db_file, [(1, "ops@sorour.com", f"{ENC_PREFIX}{tok}")])

    exit_code = main([
        "--db-path", str(db_file),
        "--new-key", new_key,
        "--old-key", old_key,
        "--commit",
    ])

    assert exit_code == EXIT_SUCCESS

    # Verify row was updated
    conn = sqlite3.connect(db_file)
    updated_val = conn.execute("SELECT password FROM email_settings WHERE settings_id = 1").fetchone()[0]
    conn.close()

    assert updated_val != f"{ENC_PREFIX}{tok}"
    new_cipher = email_crypto._fernet_for(new_key)
    decrypted = new_cipher.decrypt(updated_val[len(ENC_PREFIX):].encode("utf-8")).decode("utf-8")
    assert decrypted == "CommittedSecret"


# ==============================================================================
# 4. Negative Tests
# ==============================================================================

def test_negative_invalid_db_path(tmp_path):
    """Negative test: non-existent file or directory raises FileNotFoundError and CLI exits non-zero."""
    ghost_db = tmp_path / "does_not_exist_file.db"

    test_valid_key = _make_test_key("ValidKey", "123456789012345678901234")

    # 1. Python API
    with pytest.raises(FileNotFoundError, match="Database file not found"):
        rotate_secret_key(
            db_path=ghost_db,
            new_key=test_valid_key,
        )

    # 2. CLI
    exit_code = main([
        "--db-path", str(ghost_db),
        "--new-key", test_valid_key,
    ])
    assert exit_code == EXIT_ERROR

    # 3. Directory path instead of file
    dir_path = tmp_path / "subfolder"
    dir_path.mkdir()
    exit_code = main([
        "--db-path", str(dir_path),
        "--new-key", test_valid_key,
    ])
    assert exit_code == EXIT_ERROR


def test_negative_corrupt_encrypted_payload(tmp_path, capsys):
    """
    Negative test: corrupt encrypted payload fails decryption, counts as failed,
    aborts database write on --commit, leaves payload untouched, and CLI exits non-zero.
    """
    db_file = tmp_path / "test_corrupt.db"
    corrupt_val = f"{ENC_PREFIX}THIS_IS_A_CORRUPT_PAYLOAD_NOT_A_VALID_FERNET_TOKEN"
    create_test_db(db_file, [(1, "ops@sorour.com", corrupt_val)])

    hash_before = compute_file_sha256(db_file)
    test_new_k = _make_test_key("NewKey")
    test_old_k = _make_test_key("OldKey")

    # 1. Dry run on corrupt payload
    res = rotate_secret_key(
        db_path=db_file,
        new_key=test_new_k,
        old_keys=[test_old_k],
        dry_run=True,
    )
    assert res.examined == 1
    assert res.re_encrypted == 0
    assert res.unchanged == 0
    assert res.failed == 1
    assert res.success is False

    # 2. Attempt commit with corrupt payload: must refuse to commit corrupt records
    res_commit = rotate_secret_key(
        db_path=db_file,
        new_key=test_new_k,
        old_keys=[test_old_k],
        dry_run=False,
    )
    assert res_commit.failed == 1
    assert res_commit.success is False

    # The database must remain untouched!
    assert compute_file_sha256(db_file) == hash_before

    conn = sqlite3.connect(db_file)
    row = conn.execute("SELECT password FROM email_settings WHERE settings_id = 1").fetchone()
    conn.close()
    assert row[0] == corrupt_val

    # 3. CLI exit code must be EXIT_ERROR (non-zero)
    exit_code = main([
        "--db-path", str(db_file),
        "--new-key", "NewKey12345678901234567890123456",
        "--old-key", "OldKey12345678901234567890123456",
    ])
    assert exit_code == EXIT_ERROR


def test_negative_missing_new_key(tmp_path, monkeypatch):
    """
    Negative test: when neither --new-key nor environment variable SECRET_KEY / NEW_SECRET_KEY
    is provided, fails closed with ValueError and non-zero exit code.
    """
    db_file = tmp_path / "test_missing_key.db"
    create_test_db(db_file, [(1, "ops@sorour.com", "Plaintext")])

    monkeypatch.delenv("SECRET_KEY", raising=False)
    monkeypatch.delenv("NEW_SECRET_KEY", raising=False)

    # 1. Python API
    with pytest.raises(ValueError, match="Missing new secret key"):
        rotate_secret_key(
            db_path=db_file,
            new_key=None,
        )

    # 2. CLI
    exit_code = main([
        "--db-path", str(db_file),
    ])
    assert exit_code == EXIT_ERROR


# ==============================================================================
# 5. Security & Zero Key Leakage
# ==============================================================================

def test_security_never_prints_secret_keys_or_passwords(tmp_path, capsys, caplog):
    """
    Security verification: Secret keys and plaintext passwords must NEVER appear
    in stdout, stderr, or log messages.
    """
    caplog.set_level(logging.DEBUG)

    db_file = tmp_path / "test_redaction.db"
    secret_new_key = "UltraConfidentialNewKey_XYZ_9999"
    secret_old_key = "UltraConfidentialOldKey_ABC_1111"
    secret_password = "SensitiveAppPassword_NeverExpose"

    cipher_old = email_crypto._fernet_for(secret_old_key)
    tok = cipher_old.encrypt(secret_password.encode("utf-8")).decode("utf-8")
    create_test_db(db_file, [(1, "ops@sorour.com", f"{ENC_PREFIX}{tok}")])

    exit_code = main([
        "--db-path", str(db_file),
        "--new-key", secret_new_key,
        "--old-key", secret_old_key,
        "--commit",
    ])
    assert exit_code == EXIT_SUCCESS

    captured = capsys.readouterr()
    stdout_text = captured.out
    stderr_text = captured.err
    log_text = caplog.text

    for target in (secret_new_key, secret_old_key, secret_password):
        assert target not in stdout_text, f"Secret leaked in stdout: {target}"
        assert target not in stderr_text, f"Secret leaked in stderr: {target}"
        assert target not in log_text, f"Secret leaked in logs: {target}"


# ==============================================================================
# 6. JSON Output & Missing Table Handling
# ==============================================================================

def test_json_output_mode(tmp_path, capsys):
    """CLI --json flag outputs machine-readable JSON summary."""
    db_file = tmp_path / "test_json.db"
    new_key = "KeyForJsonTest123456789012345678"
    create_test_db(db_file, [(1, "ops@sorour.com", "Plaintext")])

    exit_code = main([
        "--db-path", str(db_file),
        "--new-key", new_key,
        "--json",
    ])
    assert exit_code == EXIT_SUCCESS

    captured = capsys.readouterr().out
    data = json.loads(captured)
    assert data["examined"] == 1
    assert data["unchanged"] == 1
    assert data["re_encrypted"] == 0
    assert data["failed"] == 0
    assert data["dry_run"] is True
    assert data["success"] is True


def test_missing_email_settings_table(tmp_path):
    """Gracefully handles databases that do not contain the email_settings table."""
    db_file = tmp_path / "empty_schema.db"
    conn = sqlite3.connect(db_file)
    conn.execute("CREATE TABLE users (id INTEGER PRIMARY KEY, name TEXT)")
    conn.commit()
    conn.close()

    res = rotate_secret_key(
        db_path=db_file,
        new_key=_make_test_key("NewKey"),
        dry_run=True,
    )
    assert res.examined == 0
    assert res.re_encrypted == 0
    assert res.failed == 0
    assert res.success is True


# ==============================================================================
# 7. T26: AES-256-GCM Fallback & BACKUP_ENCRYPTION_KEY Rotation (nafeza_token)
# ==============================================================================

def _create_import_companies_db(
    db_file: Path,
    rows: list[tuple[int, str, str | None]],
) -> None:
    """Helper to create an isolated SQLite DB containing import_companies.nafeza_token."""
    conn = sqlite3.connect(db_file)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE import_companies (
            company_id INTEGER PRIMARY KEY,
            importer_name TEXT NOT NULL,
            nafeza_token TEXT
        )
    """)
    c.executemany(
        "INSERT INTO import_companies (company_id, importer_name, nafeza_token) VALUES (?, ?, ?)",
        rows,
    )
    conn.commit()
    conn.close()


def test_aes_gcm_decrypt_supports_backup_key_fallback_chain(monkeypatch):
    """T26: decrypt_secret_text and mask_secret_token must fall back to previous
    BACKUP_ENCRYPTION_KEY values configured via BACKUP_ENCRYPTION_KEY_FALLBACKS."""
    from utils.crypto_utils import (
        decrypt_secret_text,
        encrypt_secret_text,
        mask_secret_token,
        parse_backup_encryption_key,
    )

    old_hex = "11" * 32
    new_hex = "22" * 32
    old_key = parse_backup_encryption_key(old_hex)
    new_key = parse_backup_encryption_key(new_hex)

    encrypted = encrypt_secret_text("NAF-SECRET-8899", key=old_key)
    assert encrypted is not None and encrypted.startswith("enc:")

    # Primary rotated to new_hex without fallback -> fails cleanly (returns None)
    monkeypatch.setenv("BACKUP_ENCRYPTION_KEY", new_hex)
    monkeypatch.delenv("BACKUP_ENCRYPTION_KEY_FALLBACKS", raising=False)
    monkeypatch.delenv("PREVIOUS_BACKUP_ENCRYPTION_KEYS", raising=False)
    assert decrypt_secret_text(encrypted) is None
    assert decrypt_secret_text(encrypted, key=new_key) is None

    # With fallback key configured -> transparent decryption & masking succeed
    monkeypatch.setenv("BACKUP_ENCRYPTION_KEY_FALLBACKS", old_hex)
    assert decrypt_secret_text(encrypted) == "NAF-SECRET-8899"
    assert mask_secret_token(encrypted) == "****8899"


def test_rotate_backup_encryption_key_nafeza_token_dry_run_and_commit(tmp_path):
    """T26: Rotate import_companies.nafeza_token encrypted with AES-256-GCM across old keys
    to a new BACKUP_ENCRYPTION_KEY, verifying online backup and re-encryption."""
    from scripts.rotate_secret_key import rotate_backup_encryption_key
    from utils.crypto_utils import (
        decrypt_secret_text,
        encrypt_secret_text,
        parse_backup_encryption_key,
    )

    db_file = tmp_path / "test_backup_rotate.db"
    old_hex_1 = "aa" * 32
    old_hex_2 = "bb" * 32
    new_hex = "cc" * 32

    k_old1 = parse_backup_encryption_key(old_hex_1)
    k_old2 = parse_backup_encryption_key(old_hex_2)
    k_new = parse_backup_encryption_key(new_hex)

    enc1 = encrypt_secret_text("TOKEN-ALPHA-1001", key=k_old1)
    enc2 = encrypt_secret_text("TOKEN-BETA-2002", key=k_old2)
    enc3 = encrypt_secret_text("TOKEN-GAMMA-3003", key=k_new)

    _create_import_companies_db(
        db_file,
        [
            (1, "Importer One", enc1),
            (2, "Importer Two", enc2),
            (3, "Importer Three", enc3),
            (4, "Importer Legacy Plain", "PLAIN-TOKEN-4004"),
            (5, "Importer Empty", ""),
            (6, "Importer Null", None),
        ],
    )

    hash_before = compute_file_sha256(db_file)
    dry_res = rotate_backup_encryption_key(
        db_path=db_file,
        new_key=new_hex,
        old_keys=[old_hex_1, old_hex_2],
        dry_run=True,
    )
    assert dry_res.examined == 6
    assert dry_res.re_encrypted == 2
    assert dry_res.unchanged == 4
    assert dry_res.failed == 0
    assert dry_res.success is True
    assert compute_file_sha256(db_file) == hash_before

    commit_res = rotate_backup_encryption_key(
        db_path=db_file,
        new_key=new_hex,
        old_keys=[old_hex_1, old_hex_2],
        dry_run=False,
    )
    assert commit_res.re_encrypted == 2
    assert commit_res.failed == 0
    assert commit_res.success is True
    assert commit_res.backup_path is not None
    assert Path(commit_res.backup_path).exists()
    assert check_integrity(Path(commit_res.backup_path)) == "ok"

    conn = sqlite3.connect(db_file)
    rows = dict(conn.execute("SELECT company_id, nafeza_token FROM import_companies").fetchall())
    conn.close()

    assert decrypt_secret_text(rows[1], key=k_new) == "TOKEN-ALPHA-1001"
    assert decrypt_secret_text(rows[1], key=k_old1) is None
    assert decrypt_secret_text(rows[2], key=k_new) == "TOKEN-BETA-2002"
    assert decrypt_secret_text(rows[2], key=k_old2) is None
    assert rows[3] == enc3
    assert rows[4] == "PLAIN-TOKEN-4004"
    assert rows[5] == ""
    assert rows[6] is None


def test_rotate_backup_encryption_key_aborts_on_corrupt_token_no_silent_corruption(tmp_path):
    """T26: Corrupt or undecryptable AES-GCM nafeza_token must fail closed, abort DB commit,
    and NEVER silently overwrite the stored token with None or garbage."""
    from scripts.rotate_secret_key import rotate_backup_encryption_key
    from utils.crypto_utils import encrypt_secret_text, parse_backup_encryption_key

    db_file = tmp_path / "test_backup_corrupt.db"
    old_hex = "33" * 32
    new_hex = "44" * 32
    wrong_hex = "55" * 32

    valid_enc = encrypt_secret_text("VALID-TOKEN-1111", key=parse_backup_encryption_key(old_hex))
    wrong_key_enc = encrypt_secret_text("WRONG-KEY-TOKEN-2222", key=parse_backup_encryption_key(wrong_hex))
    corrupt_enc = "enc:NOT_VALID_BASE64_OR_TAG!!!"

    _create_import_companies_db(
        db_file,
        [
            (1, "Valid Co", valid_enc),
            (2, "Wrong Key Co", wrong_key_enc),
            (3, "Corrupt Co", corrupt_enc),
        ],
    )
    hash_before = compute_file_sha256(db_file)

    res = rotate_backup_encryption_key(
        db_path=db_file,
        new_key=new_hex,
        old_keys=[old_hex],
        dry_run=False,
    )
    assert res.examined == 3
    assert res.re_encrypted == 1
    assert res.failed == 2
    assert res.success is False
    assert res.backup_path is None
    assert compute_file_sha256(db_file) == hash_before

    # CLI --backup-only must return EXIT_ERROR (non-zero)
    exit_code = main([
        "--db-path", str(db_file),
        "--backup-only",
        "--new-backup-key", new_hex,
        "--old-backup-key", old_hex,
        "--commit",
    ])
    assert exit_code == EXIT_ERROR
    assert compute_file_sha256(db_file) == hash_before


def test_rotate_combined_cli_never_leaks_keys_or_tokens(tmp_path, capsys, caplog):
    """T26: Combined CLI rotation handles both email_settings.password (Fernet) and
    import_companies.nafeza_token (AES-256-GCM) with zero key/token leakage."""
    from utils.crypto_utils import (
        decrypt_secret_text,
        encrypt_secret_text,
        parse_backup_encryption_key,
    )

    caplog.set_level(logging.DEBUG)
    db_file = tmp_path / "test_combined_rotate.db"

    old_secret_key = "CombinedOldSecretKey_2025_Secret!!"
    new_secret_key = "CombinedNewSecretKey_2026_Secret!!"
    old_backup_hex = "66" * 32
    new_backup_hex = "77" * 32
    secret_pwd = "CombinedSmtpPassword_NeverLeak"
    secret_naf = "CombinedNafezaToken_NeverLeak"

    fernet_tok = email_crypto._fernet_for(old_secret_key).encrypt(secret_pwd.encode("utf-8")).decode("utf-8")
    aes_tok = encrypt_secret_text(secret_naf, key=parse_backup_encryption_key(old_backup_hex))

    create_test_db(db_file, [(1, "ops@sorour.com", f"{ENC_PREFIX}{fernet_tok}")])
    conn = sqlite3.connect(db_file)
    conn.execute("""
        CREATE TABLE import_companies (
            company_id INTEGER PRIMARY KEY,
            importer_name TEXT NOT NULL,
            nafeza_token TEXT
        )
    """)
    conn.execute(
        "INSERT INTO import_companies (company_id, importer_name, nafeza_token) VALUES (?, ?, ?)",
        (1, "Combined Co", aes_tok),
    )
    conn.commit()
    conn.close()

    exit_code = main([
        "--db-path", str(db_file),
        "--new-key", new_secret_key,
        "--old-key", old_secret_key,
        "--new-backup-key", new_backup_hex,
        "--old-backup-key", old_backup_hex,
        "--commit",
    ])
    assert exit_code == EXIT_SUCCESS

    conn = sqlite3.connect(db_file)
    pwd_row = conn.execute("SELECT password FROM email_settings WHERE settings_id = 1").fetchone()[0]
    naf_row = conn.execute("SELECT nafeza_token FROM import_companies WHERE company_id = 1").fetchone()[0]
    conn.close()

    assert email_crypto._fernet_for(new_secret_key).decrypt(pwd_row[len(ENC_PREFIX):].encode("utf-8")).decode("utf-8") == secret_pwd
    assert decrypt_secret_text(naf_row, key=parse_backup_encryption_key(new_backup_hex)) == secret_naf

    captured = capsys.readouterr()
    combined_output = captured.out + captured.err + caplog.text
    for sensitive in (old_secret_key, new_secret_key, old_backup_hex, new_backup_hex, secret_pwd, secret_naf):
        assert sensitive not in combined_output

