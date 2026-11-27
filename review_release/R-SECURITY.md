# Release Audit Report: R-SECURITY (Security, RBAC, and Crypto Audit)

- **Audit Category:** R-SECURITY — Security, Access Control (RBAC), Secrets Management & Cryptographic Hardening Audit
- **Auditor:** R-SECURITY Auditor
- **Date / Timestamp:** 2026-11-22T04:10:00+02:00
- **Mode:** READ-ONLY Verification
- **Status:** PASS (100% Compliant across all 7 Security Audit Items)

---

## Executive Summary

| Item # | Audit Domain / Requirement | Inspected Scope & Files | Findings & Verification Results | Compliance Status |
|---|---|---|---|---|
| **1** | **Secrets Scan** | `modules/`, `database/`, `utils/`, `scripts/`, `frontend/`, `tests/` | Zero hardcoded passwords, cloud credentials (`AKIA...`), or unredacted private keys (`-----BEGIN ... PRIVATE KEY-----`). Log sanitization strips credentials. | **PASS** |
| **2** | **SECRET_KEY Startup Behavior** | `modules/common/secrets_config.py`, `settings.py`, `tests/unit/test_db_safety_secrets.py` | Fail-closed behavior on missing SECRET_KEY with active DB containing encrypted data. Bilingual error logged; zero key leakage. Clean auto-generation on initial empty setup only. | **PASS** |
| **3** | **Frozen-exe .env Location & DB Safety** | `utils/db_safety.py`, `settings.py`, `tests/unit/test_db_safety_frozen_paths.py`, `test_db_safety_startup.py` | Rule R11 verified: all runtime state (`.env`, `version.json`, `sorour_logistics.db`, `backups/`) anchored to `Path(sys.executable).parent`, never inside volatile `sys._MEIPASS`. Child process env cleaned. 71/71 tests passed. | **PASS** |
| **4** | **RBAC on CargoX Routes** | `modules/cargox/router.py`, `modules/auth/seed_rbac.py`, `tests/unit/test_cargox_rbac_and_mock.py` | All CargoX routes guarded by `cargox_nafeza.view` and `cargox_nafeza.manage`. `LOGISTICS_OPERATOR` has neither permission and receives HTTP 403 Forbidden. Full audit username tracking on mutations. | **PASS** |
| **5** | **MOCK_MODE Default & SIMULATED Labels** | `modules/cargox/mock_mode.py`, `modules/cargox/pki_signer.py`, `modules/cargox/schemas.py`, `modules/cargox/nafeza_client.py` | `CARGOX_MOCK_MODE` defaults to `True`. `VerificationResult` evaluates falsy in boolean contexts. All mock responses, signatures, and manifests explicitly stamped with `mock=True` and `is_simulated=True`. | **PASS** |
| **6** | **Path Traversal Defenses** | `modules/common/safe_paths.py`, `modules/stage_notes/service.py`, `modules/smart_document_upload/validators.py`, `tests/unit/test_safe_paths.py` | Strict containment via `resolve_inside()`. Rejects `../`, `..\`, null bytes, UNC paths, URL-encoded variants, and symlink escapes. Upload validation blocks disallowed extensions and disguised binaries (`MZ`, `ELF`). | **PASS** |
| **7** | **Secret Key Rotation Script (WP-A7)** | `scripts/rotate_secret_key.py`, `tests/unit/test_rotate_secret_key.py` | Dry-run enabled by default. Refuses active DB (`sorour_logistics.db`) without `--allow-active`. Verified pre-rotation online backup with SHA256 & integrity check. MultiFernet re-encryption with zero key logging. | **PASS** |

---

## 1. Test Execution Evidence

All test suites relevant to Security, DB Safety, Cryptography, RBAC, and Safe Paths were executed in the environment. All tests passed with zero failures.

| Test Suite File | Focus Area | Tests Executed | Passed | Failed |
|---|---|---|---|---|
| `tests/unit/test_db_safety_frozen_paths.py` | Frozen executable runtime path anchoring (Rule R11) | 15 | 15 | 0 |
| `tests/unit/test_db_safety_hardening.py` | DB safety hardening, maintenance mode, pruner isolation | 21 | 21 | 0 |
| `tests/unit/test_db_safety_startup.py` | Startup fail-closed mechanisms and upgrade verifications | 35 | 35 | 0 |
| `tests/unit/test_secrets_scan.py` | Repository secret scanning, log sanitization, mask helper | 9 | 9 | 0 |
| `tests/unit/test_secrets_and_crypto.py` | Encryption, PBKDF2 hashing, token security | 7 | 7 | 0 |
| `tests/unit/test_db_safety_secrets.py` | SECRET_KEY generation, active DB detection, MultiFernet | 32 | 32 | 0 |
| `tests/unit/test_rotate_secret_key.py` | WP-A7 key rotation CLI, active refusal, atomic batch | 12 | 12 | 0 |
| `tests/unit/test_cargox_rbac_and_mock.py` | CargoX permission guards, mock simulation markers, PKI | 20 | 20 | 0 |
| `tests/unit/test_safe_paths.py` | Path traversal, null byte, UNC, symlink escape containment | 15 | 15 | 0 |
| `tests/unit/test_rbac_permissions.py` | Core RBAC permission evaluation and cache invalidation | 13 | 13 | 0 |
| `tests/unit/test_security_hardening.py` | Security hardening, brute-force protection, password rules | 13 | 13 | 0 |
| **Total Test Coverage** | **Security & Crypto Subsystems** | **192** | **192** | **0** |

---

## 2. Detailed Findings by Audit Item

### Item 1: Secrets Scan & Leakage Prevention

- **Repository-Wide Code Scan:**
  - An automated AST and regex scan across all active codebase folders (`modules/`, `database/`, `utils/`, `scripts/`, `frontend/`) revealed **0 leaked secrets**, **0 unredacted private keys**, and **0 live cloud credentials**.
  - Negative tests in `tests/unit/test_secrets_scan.py` prove the scanner reliably flags AWS keys (`AKIA[0-9A-Z]{16}`) and PEM private keys (`-----BEGIN ... PRIVATE KEY-----`).
  - Contract test `test_removed_legacy_key_does_not_exist_in_active_code` verifies that the legacy hardcoded fallback key pattern (`ImportFlow.*Secret.*Key.*2026.*Secure.*RBAC`) is completely expunged from the active codebase.
  - Contract test `test_smart_email_crypto_has_no_hardcoded_secrets` confirms that `modules/smart_email_listener/crypto.py` contains no hardcoded cryptographic secrets or keys.

- **Log Sanitization & Redaction:**
  - `modules/common/secrets_config.py` provides `sanitize_log_message()` and `mask_secret()`:
    - Automatically redacts HTTP Bearer tokens (`Bearer [REDACTED]`).
    - Strips key-value credentials (`password=...`, `secret=...`, `token=...`, `api_key=...` -> `[REDACTED]`).
    - Strips PEM private key blocks (`[REDACTED PRIVATE KEY]`).
    - Masks secret identifiers for UI/logging displaying only first/last 4 characters (`1234...cdef`) or `********` for short strings.

---

### Item 2: SECRET_KEY Startup Behavior

- **Centralized Secrets Retrieval (`modules/common/secrets_config.py`):**
  - `get_secret_key()` retrieves `SECRET_KEY` from the environment.
  - If unset or blank, it immediately raises:
    ```
    RuntimeError: CRITICAL SECURITY CONFIGURATION ERROR: SECRET_KEY is not configured in the environment. System fails closed to prevent unencrypted or insecure data storage.
    ```
- **Startup Guard (`settings.py:load_or_create_secret_key`):**
  - If `SECRET_KEY` is defined in the environment (length >= 32), it is adopted immediately.
  - If missing from `.env` and environment:
    1. Checks if an active database exists at `active_db` (resolving `DATABASE_PATH` or `default_db_path()`).
    2. Opens the active database in read-only mode (`?mode=ro`) to inspect sensitive tables (e.g., `email_settings.password`).
    3. If encrypted records exist (`LIKE 'enc:%'` or `LIKE 'gAAAAA%'`), silent key regeneration is strictly **BLOCKED**.
    4. Raises a bilingual `RuntimeError` (`CRITICAL SECURITY SAFETY VIOLATION / تحذير أمني حرج`):
       - Explains that regenerating `SECRET_KEY` would render previously encrypted credentials permanently undecryptable.
       - Instructs operators to restore the original `.env` or explicitly set `ALLOW_UNSAFE_SECRET_KEY_REGENERATION=true`.
    5. If database inspection fails due to corruption, it also fails closed.
  - **Zero Key Leakage:** The secret key is never printed to logs or standard error.
  - On a clean initial setup (empty 0-byte DB or absent DB), it securely generates `secrets.token_hex(32)`, appends it to `.env`, and sets `os.environ["SECRET_KEY"]`.

---

### Item 3: Frozen Executable (.env Location & DB Safety)

- **Path Anchoring Protocol (Rule R11 / `utils/db_safety.py`):**
  - `is_frozen_build()` queries `getattr(sys, "frozen", False)`.
  - `app_base_dir()` resolves `Path(sys.executable).resolve().parent` inside PyInstaller builds, and `REPO_ROOT` in developer environments.
  - `env_file_path()` returns `app_base_dir() / ".env"`.
  - `default_db_path()` returns `app_base_dir() / "sorour_logistics.db"`.
  - `backups_dir_for()` returns `app_base_dir() / "backups"`.
  - **PyInstaller Temp Dir (`sys._MEIPASS`) Isolation:** Runtime data and configuration files are never written inside `sys._MEIPASS` (which is ephemeral and wiped upon process exit).
  - **Child Process Environment Sanitization:**
    - `reset_pyinstaller_environment()` strips all `_PYI_*` and `_MEIPASS*` environment variables and sets `PYINSTALLER_RESET_ENVIRONMENT=1`.
    - This ensures spawned processes (frontend launcher, background worker, or update tools) execute as clean top-level processes rather than inheriting poisoned bundle extraction paths.
- **Test Evidence:**
  - `tests/unit/test_db_safety_frozen_paths.py`: 15 passed tests.
  - `tests/unit/test_db_safety_startup.py`: 35 passed tests.
  - `tests/unit/test_db_safety_hardening.py`: 21 passed tests.

---

### Item 4: RBAC on CargoX Routes

- **Permission Architecture (`modules/cargox/router.py`):**
  - The router enforces `dependencies=[Depends(get_current_user)]`.
  - **Read Endpoints:**
    - `GET /api/v1/cargox/envelopes`
    - `GET /api/v1/cargox/envelopes/{envelope_id}`
    - `POST /api/v1/cargox/envelopes/{envelope_id}/verify-acid`
    - `GET /api/v1/cargox/envelopes/{envelope_id}/digital-manifest`
    - `GET /api/v1/cargox/standard-invoice/generate/{import_file_id}`
    - `POST /api/v1/cargox/standard-invoice/parse`
    - `POST /api/v1/cargox/standard-invoice/compare/{import_file_id}`
    - `GET /api/v1/cargox/standard-invoice/session/by-file/{import_file_id}`
    - `GET /api/v1/cargox/standard-invoice/sessions`
    - Guard: `require_permission("cargox_nafeza.view")`.
  - **Mutation & Dispatch Endpoints:**
    - `POST /api/v1/cargox/envelopes`
    - `PUT /api/v1/cargox/envelopes/{envelope_id}`
    - `DELETE /api/v1/cargox/envelopes/{envelope_id}`
    - `POST /api/v1/cargox/envelopes/{envelope_id}/restore`
    - `POST /api/v1/cargox/envelopes/{envelope_id}/seal-and-transfer`
    - `POST /api/v1/cargox/standard-invoice/session`
    - Guard: `require_permission("cargox_nafeza.manage")`.
- **Role Assignment Verification (`modules/auth/seed_rbac.py`):**
  - `ADMIN`: Wildcard `["*"]` (unrestricted).
  - `CUSTOMS_OFFICER`: Granted `cargox_nafeza.view` and `cargox_nafeza.manage`.
  - `GENERAL_MANAGER`: Granted `cargox_nafeza.view` only.
  - `LOGISTICS_OPERATOR`: Configured with operational roles (`cargo_shipping.*`, `freight_booking.*`, `warehouse_receiving.*`). **Contains neither `cargox_nafeza.view` nor `cargox_nafeza.manage`**.
  - Calls by `LOGISTICS_OPERATOR` to CargoX endpoints strictly return `403 Forbidden`.
- **Audit Actor Tracking:**
  - Mutations capture the authenticated user's `current_user.username` (`created_by`, `updated_by`), preventing generic `"ADMIN"` hardcoding.

---

### Item 5: MOCK_MODE Default & Honest Simulation Labels

- **Fail-Safe Default (`modules/cargox/mock_mode.py`):**
  - `is_cargox_mock_mode()` inspects `CARGOX_MOCK_MODE`. If unset, it defaults to `True`.
  - `is_pki_signer_configured()` treats unset keys and demo placeholders (`"EGY_TRUST_PKI_KEY"`) as unconfigured.
- **Truthful Boolean Evaluation:**
  - `VerificationResult` dictionary defines `__bool__(self) -> bool: return bool(self.verified)`.
  - When in mock mode, `verified` is explicitly set to `False` while `status="SIMULATED"`, `mock=True`, and `is_simulated=True`.
  - This prevents upstream code checking `if result:` from erroneously treating simulated signatures as valid official attestations.
- **PKI Signer & Hardware Gate (`modules/cargox/pki_signer.py`):**
  - In MOCK mode: generates test cryptographic structures labeled with `pki_mode="MOCK"` and issuer `[SIMULATED]`.
  - In PRODUCTION mode (`CARGOX_MOCK_MODE=false`): if no hardware token / key is detected, signing operations are **refused** with HTTP 503 Service Unavailable (`Operation refused: PKI Signer hardware token not configured`).
- **Response Schemas (`modules/cargox/schemas.py`):**
  - Both `CargoXEnvelopeResponse` and `DigitalManifestResponse` carry default schema attributes:
    ```python
    mock: bool = True
    is_simulated: bool = True
    ```
- **Nafeza Webhook Verification (`modules/cargox/nafeza_client.py`):**
  - When mock mode is active, incoming webhook payloads are accepted only if explicitly tagged with mock headers (`SIMULATED_...`) or `is_mock_request=True`. Unflagged requests are rejected (`REJECTED_UNFLAGGED_MOCK`) to prevent dirty mock data from entering production audit tables.
  - When mock mode is disabled, incoming webhooks require HMAC-SHA256 verification against `NAFEZA_WEBHOOK_SECRET`. 12-character junk headers and unconfigured secrets fail closed.

---

### Item 6: Path Traversal Defenses & File Upload Guards

- **Strict Containment Engine (`modules/common/safe_paths.py:resolve_inside`):**
  - **Null Byte Injection:** Checks for `\x00` and immediately raises `ValueError("Path contains forbidden null byte")`.
  - **UNC Network Paths:** Rejects paths starting with `\\` or `//` (`ValueError("UNC network paths are forbidden")`).
  - **URL-Encoded Traversal:** Decodes sequences (`%2e%2e`, `%00`) via `urllib.parse.unquote` and re-verifies.
  - **Parent Directory Traversal:** Rejects components containing `..` in relative path segments.
  - **Commonpath Containment:** Evaluates `os.path.commonpath([resolved_base, target_candidate]) == str(resolved_base)`. Any cross-drive or parent directory escape is blocked.
  - **Symlink Escapes:** Resolves canonical realpaths (`os.path.realpath`) for both base and target to ensure symlinks cannot point outside the boundary.
- **Filename Sanitization (`sanitize_filename`):**
  - Strips path delimiters (`/` and `\`), control characters, and reserved filesystem characters (`<>:"/\|?*`).
- **Upload Validation & Binary Inspection:**
  - `validate_upload()` restricts extensions to business document types (`.pdf`, `.png`, `.jpg`, `.jpeg`, `.webp`, `.xlsx`, `.xls`, `.csv`, `.docx`, `.doc`, `.txt`) with a 25 MB ceiling.
  - `validate_magic_bytes()` in `modules/smart_document_upload/validators.py`:
    - Validates binary magic signatures (`%PDF-`, `PK\x03\x04`, `CFBF`, `\x89PNG\r\n\x1a\n`, `\xff\xd8\xff`).
    - Unconditionally blocks disguised executables: Windows PE (`MZ`), Linux ELF (`\x7fELF`), web scripts, and HTML (`<!DOCTYPE html`, `<html`, `<?php`).
- **Download Route Guards:**
  - `modules/stage_notes/service.py`: `get_attachment_file_for_download_service` resolves stored attachments strictly via `resolve_inside(STORAGE_DIR, stored_path)`. Attempted path escapes log a security warning and raise HTTP 400.
  - System export endpoints (`modules/import_files/router.py`: `/export-csv`, `/export-excel`, `/export-pdf`) render streams dynamically in memory with predefined filenames (`MasterDataExportImportHelper.standard_export_filename()`), accepting zero direct file path inputs.

---

### Item 7: Secret Key Rotation Script (WP-A7)

- **Targeted Utility (`scripts/rotate_secret_key.py`):**
  - Re-encrypts stored mailbox credentials (`email_settings.password`) from older keys to a new primary key.
- **Security & Safety Guardrails:**
  1. **Dry-Run by Default:**
     - The script executes in dry-run mode unless `--commit` or `--no-dry-run` is explicitly provided.
     - In dry run, records are examined and tested for re-encryption in memory; zero updates are executed on the database and no backup files are created.
  2. **Active Database Refusal:**
     - `is_active_database()` resolves the canonical database path (`sorour_logistics.db`).
     - Refuses execution with `PermissionError` and exit code `2` (`EXIT_REFUSED`) if pointed at the active DB without `--allow-active`.
  3. **MultiFernet Cryptographic Re-encryption:**
     - Instantiates `cryptography.fernet.MultiFernet([new_cipher] + old_ciphers)`.
     - Validates whether the token is already encrypted under the new key (marked `unchanged`).
     - Calls `multi_fernet.rotate(token_bytes)` which atomically decrypts using the appropriate old key and encrypts under the new primary key.
  4. **Verified Online Pre-Rotation Backup:**
     - Before committing any writes, invokes `sqlite_online_backup()` to generate an online SQLite backup with full SHA256 checksumming and `PRAGMA integrity_check`.
  5. **Atomic Commit & Abort on Failure:**
     - If any record cannot be decrypted (`failed > 0`), the write batch is completely aborted to prevent credential corruption.
  6. **Zero Secret Leakage:**
     - Secret keys and plaintext credentials are never printed to console, logs, or exception traces.
- **Test Evidence:**
  - `tests/unit/test_rotate_secret_key.py`: 12 passed tests.

---

## 3. Summary of Compliance

| Audit Item | Scope Checked | Result |
|---|---|---|
| **1. Secrets Scan** | Zero credentials or keys in codebase; log sanitization active | **COMPLIANT** |
| **2. SECRET_KEY Startup** | Fails closed on missing key with existing DB; no key leakage | **COMPLIANT** |
| **3. Frozen-exe .env Location** | Anchored to executable dir (R11); isolated from `sys._MEIPASS` | **COMPLIANT** |
| **4. CargoX RBAC** | RBAC enforced; `LOGISTICS_OPERATOR` has zero CargoX access | **COMPLIANT** |
| **5. MOCK_MODE Defaults** | Defaults to True; honest `SIMULATED` markers across all mock outputs | **COMPLIANT** |
| **6. Path Traversal Defenses** | `resolve_inside` containment; magic byte check; uploads sanitized | **COMPLIANT** |
| **7. Secret Key Rotation (WP-A7)** | Dry-run default; active DB refusal; MultiFernet; zero logging | **COMPLIANT** |

**Conclusion:** All 7 security audit items satisfy project rules, enterprise safety requirements, and pass all automated test suites without regressions.
