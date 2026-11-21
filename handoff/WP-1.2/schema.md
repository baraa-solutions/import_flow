# Schema Handoff — WP-1.2 Secrets & Encryption Key Hardening

## Overview
No database schema changes or Alembic migrations are required for WP-1.2.

## Verification
- Table `email_settings` column `password` (`_password` VARCHAR(255)) accommodates current Fernet tokens (`enc:...`).
- Backward compatibility:
  - Existing legacy plaintext passwords continue to pass through until rotated.
  - Legacy encrypted tokens are migrated using `reencrypt_legacy_credentials_one_off(session, legacy_key=LEGACY_FALLBACK_SECRET, current_key=NEW_SECRET)` on an isolated database backup copy.
  - No new columns or table definitions were added.
