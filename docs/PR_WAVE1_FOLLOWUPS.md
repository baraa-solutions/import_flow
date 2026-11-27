# Pull Request: Wave 1 Security & Safety Follow-ups

> **PROTECTED PATH: owner review required**  
> Touched protected path: `settings.py` (Governed by `.github/CODEOWNERS` and `scripts/ci/guardrails.py`)

---

## 1. Summary of Changes

This Pull Request addresses the security follow-up items for Wave 1:

1. **Narrow Fail-Closed `SECRET_KEY` Guard (`settings.py`):**
   - Inspects the active database (respecting `DATABASE_PATH` when configured, otherwise defaulting to `default_db_path()`).
   - Specifically targets database columns with encrypted data-at-rest:
     - `email_settings.password` (encrypted with Fernet derived from `SECRET_KEY`).
     - `import_companies.nafeza_token` (encrypted token at rest).
   - If encrypted credentials exist (`enc:...` or Fernet `gAAAAA...`), silent key regeneration is blocked (`RuntimeError`) with clear bilingual diagnostic instructions (Arabic/English).
   - If the database file is unreadable, corrupted, or locked, the guard fails closed stating that the safety check failed.
   - If `ALLOW_UNSAFE_SECRET_KEY_REGENERATION=true` override is set, key generation proceeds but emits a loud bilingual warning in logs.

2. **Test Suite Expansion (`tests/unit/test_db_safety_secrets.py`):**
   - **Scenario A:** Pristine first run (no DB file exists) -> key generation succeeds.
   - **Scenario B:** Empty 0-byte DB file -> treated as clean first run, succeeds.
   - **Scenario C:** DB exists with tables, but no encrypted columns -> key generation succeeds.
   - **Scenario D:** DB exists with `email_settings`, but empty or plaintext password -> key generation succeeds.
   - **Scenario E:** DB exists with encrypted password -> fails closed with bilingual error.
   - **Scenario F:** Unreadable/corrupted DB exists -> fails closed stating check failed.
   - **Scenario G:** DB exists with encrypted password + `ALLOW_UNSAFE_SECRET_KEY_REGENERATION=true` -> succeeds with loud warning.
   - **Custom `DATABASE_PATH`:** Verifies the guard inspects custom DB locations when `DATABASE_PATH` is configured in the environment.
   - **Windows Unicode Paths:** Verifies URI-based SQLite inspection handles spaces and Arabic/non-ASCII characters cleanly.

---

## 2. Verification Evidence

- Python interpreter: Python 3.12.10 (`.venv`)
- Test commands:
  ```powershell
  .\.venv\Scripts\python.exe -m pytest tests/unit/test_db_safety_secrets.py -k "test_scenario_ or test_guard_" -v -rA
  ```
  **Result:** 10 passed, 22 deselected in 2.17s (Exit code 0).
- No modifications to active database `sorour_logistics.db`.
- No `git push` executed.
