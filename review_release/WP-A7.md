# Review Report: WP-A7 (Secret Key Rotation Script)

- **Work Package:** WP-A7
- **Target Component:** Secret Key Rotation Tooling & Verification
- **Owned Files:**
  - `scripts/rotate_secret_key.py` (NEW)
  - `tests/unit/test_rotate_secret_key.py` (NEW)
- **Status:** Completed & Verified (12/12 unit tests passing, zero regression in 47 security tests)

---

## A. Current State with File:Line Evidence

Prior to WP-A7, symmetric encryption for stored email credentials was established in the codebase, but lacked a dedicated, safe CLI rotation tool:

1. **Fernet Encryption & Multi-Key Support:**
   - In `modules/smart_email_listener/crypto.py:36-38`, `_fernet_for(secret: str)` derives 32-byte keys via SHA-256 and base64 for symmetric Fernet ciphers.
   - In `modules/smart_email_listener/crypto.py:54-65`, `_get_decrypt_cipher()` initializes `cryptography.fernet.MultiFernet` with `SECRET_KEY` first, followed by fallback keys from `PREVIOUS_SECRET_KEYS` or `SECRET_KEY_FALLBACKS`.
   - In `modules/smart_email_listener/crypto.py:90-105`, `rotate_email_password(stored_password)` re-encrypts individual records on-the-fly, leaving undecryptable values unchanged.
   - In `modules/smart_email_listener/crypto.py:126-179`, `reencrypt_legacy_credentials_one_off()` provides an in-session SQLAlchemy helper, but requires an active ORM session and only supported a single legacy key.

2. **Read-Only Auditing Tooling:**
   - In `scripts/check_encrypted_values.py:40-179`, a read-only audit script checks `email_settings.password` across database copies in URI `mode=ro`, refusing the canonical active database unless `--allow-active` is passed. However, it cannot perform rotations or writes.

3. **Database Safety & Backup Infrastructure:**
   - In `utils/db_safety.py:118`, `default_db_path()` returns the canonical database path (`sorour_logistics.db`).
   - In `utils/db_safety.py:127-138`, `same_file()` provides cross-platform, case-insensitive path comparison.
   - In `utils/db_safety.py:228-283`, `sqlite_online_backup()` performs consistent online backups with SQLite backup API, `PRAGMA integrity_check`, and SHA-256 calculation.

**Gap Identified:**
There was no standalone, safe CLI tool capable of performing batch key rotation on an SQLite database file with dry-run by default, active database refusal, pre-change verified online backup, atomic batch updates, multi-key rotation, and zero credential leakage.

---

## B. Decision (Confirmed)

**Decision: Confirmed.**
A dedicated, enterprise-grade key rotation script (`scripts/rotate_secret_key.py`) with comprehensive unit testing (`tests/unit/test_rotate_secret_key.py`) has been implemented to fulfill all requirements:

1. **Dry-Run by Default:** The script defaults to dry-run mode (`dry_run=True`). Committing changes to disk requires explicit `--commit` or `--no-dry-run`.
2. **Explicit Target Only:** Operates strictly on a specified database file passed via `--db-path`.
3. **Active Database Protection:** Refuses to run against the canonical active database (`sorour_logistics.db` resolved via `utils.db_safety.default_db_path()`) unless `--allow-active` is explicitly provided.
4. **MultiFernet Re-Encryption:** Re-encrypts `email_settings.password` from old key(s) to the new key using `cryptography.fernet.MultiFernet` and `modules.smart_email_listener.crypto._fernet_for`. Supports multiple historical keys in a single execution.
5. **Accurate Metrics:** Categorizes and prints counts for `Examined`, `Re-encrypted`, `Unchanged`, and `Failed`.
6. **Zero Credential Leakage:** Secret keys, tokens, and plaintext passwords are never printed to console, logs, or exception messages.
7. **Pre-Change Verified Online Backup:** When writing in commit mode, a verified backup (`sqlite_online_backup`) is created under `backups/` before any updates are executed.
8. **Fail-Closed Atomic Safety:** If any record fails decryption (corrupt payload or unknown key), database updates are aborted and changes are not committed.
9. **Standard Exit Codes:** Returns `0` on success, `1` on error/failure, and `2` on active database refusal.

---

## C. Minimal Implementation

### 1. `scripts/rotate_secret_key.py` (NEW)
- **`RotationResult` Dataclass:** Captures `db_path`, `examined`, `re_encrypted`, `unchanged`, `failed`, `dry_run`, `backup_path`, and `success`.
- **`is_active_database(target_path)`:** Checks whether `target_path` resolves to the canonical active database via `utils.db_safety.default_db_path()` and `same_file()`.
- **`resolve_keys(new_key, old_keys)`:** Resolves the primary new key and historical old keys from CLI arguments or environment variables (`SECRET_KEY`, `NEW_SECRET_KEY`, `PREVIOUS_SECRET_KEYS`, `OLD_SECRET_KEY`, `SECRET_KEY_FALLBACKS`). Fails closed if the new key is missing.
- **`rotate_secret_key(...)`:**
  - Validates `db_path` exists and is a file.
  - Enforces active database guard (`PermissionError` if active and not `allow_active`).
  - Connects via `sqlite3` to target file and discovers table/column schema (`password` vs `_password`, `settings_id` vs `id`).
  - Constructs `MultiFernet([new_cipher] + old_ciphers)`.
  - Records already encrypted with `new_key`, plaintext passwords, and empty/NULL values are classified as `unchanged`.
  - Records decryptable with old keys are rotated to `new_key` via `multi_fernet.rotate()` and classified as `re_encrypted`.
  - Corrupt or undecryptable records are left untouched and classified as `failed`.
  - In commit mode (`dry_run=False`):
    - If `failed > 0`: aborts commit to prevent corrupting or partially rotating data.
    - If `updates` and `failed == 0`: creates verified backup (`sqlite_online_backup`) and commits updates atomically.
- **`main(argv)`:** Provides standard argument parsing, JSON output (`--json`), formatted summary printing, and standard exit codes (`0`, `1`, `2`).

---

## D. Tests Including Negative Tests

Unit tests are implemented in `tests/unit/test_rotate_secret_key.py` with 12 distinct test cases:

### Standard & Positive Cases
1. `test_refusal_of_active_db_without_allow_active`: Validates active database is refused with `PermissionError` and CLI returns exit code `2`. With `--allow-active`, proceeds safely.
2. `test_is_active_database_detection`: Validates `is_active_database` helper across path variants.
3. `test_dry_run_mode_does_not_commit_changes`: Verifies dry-run mode leaves database file hash byte-for-byte unchanged, does not commit updates, and creates no backup folder.
4. `test_dry_run_via_cli_default_flag`: Verifies CLI defaults to dry-run mode when `--commit` is omitted.
5. `test_actual_re_encryption_and_multifernet_verification`: Verifies actual commit on a temporary DB with 6 rows:
   - Rows encrypted under 2 different old keys are re-encrypted.
   - Verified backup is created before writing and passes SQLite integrity check.
   - Updated rows decrypt cleanly with `MultiFernet([new_cipher])`.
   - Old keys alone fail to decrypt the updated rows.
   - Rows already encrypted with new key, plaintext rows, and empty rows are unchanged.
6. `test_cli_commit_flag`: Tests CLI `--commit` flag writes changes to database.
7. `test_security_never_prints_secret_keys_or_passwords`: Verifies new key, old key, and plaintext password never appear in stdout, stderr, or logger logs.
8. `test_json_output_mode`: Verifies `--json` CLI flag produces valid structured output.
9. `test_missing_email_settings_table`: Verifies graceful handling of databases lacking `email_settings`.

### Negative Tests
10. `test_negative_invalid_db_path`:
    - Non-existent database path raises `FileNotFoundError` in Python API and exits with code `1` in CLI.
    - Directory path passed as database raises error and exits with code `1`.
11. `test_negative_corrupt_encrypted_payload`:
    - Corrupt token (`enc:CORRUPT...`) is counted under `failed == 1`.
    - In commit mode, write is aborted, DB hash remains untouched, and CLI exits with code `1`.
12. `test_negative_missing_new_key`:
    - When neither `--new-key` nor `SECRET_KEY` / `NEW_SECRET_KEY` env var is present, fails closed with `ValueError` and exits with code `1`.

### Test Execution Output
```
============================= test session starts =============================
platform win32 -- Python 3.14.6, pytest-9.1.1, pluggy-1.6.0
rootdir: C:\Users\Hp\.gemini\antigravity\worktrees\077209ba-4272-487f-b8fe-a76b7f7c9499\subagent-WP-A7-Key-Rotation-Script-Engineer-self-077debb5
collected 12 items

tests\unit\test_rotate_secret_key.py ............                        [100%]

============================= 12 passed in 2.23s ==============================
```
Related test suites (`test_secrets_and_crypto.py`, `test_db_safety_secrets.py`, `test_naming_freeze_guard.py`): **47 passed in 98.57s (0 failures)**.

---

## E. Risks & Mitigations

| Risk | Likelihood | Impact | Mitigation Implemented |
|---|---|---|---|
| Accidental rotation on active production database | Low | Critical | Active DB Refusal guard (`is_active_database`) blocks execution and exits with code 2 unless `--allow-active` is passed explicitly. |
| Unintended database write during inspection | Low | High | Dry-run mode by default (`dry_run=True`). Requires explicit `--commit` or `--no-dry-run` to execute writes. |
| Inconsistent database state if some rows are corrupt | Medium | High | Fail-closed atomic commit: if `failed > 0`, all database updates are aborted and changes are not committed. |
| Accidental data loss during write | Low | Critical | Verified pre-change online backup (`sqlite_online_backup`) created under protected prefix `pre_migration_key_rotation_` before writes. |
| Credential leakage in terminal output or logs | Medium | High | Script explicitly excludes secret keys, tokens, and plaintext passwords from console output, exception details, and log messages. |
