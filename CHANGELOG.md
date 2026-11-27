# Changelog — ImportFlow ERP (Sorour Logistics)

All notable changes to this project will be documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [2.7.0] - 2026-11-22

### Overview
This release v2.7.0 (Build 224) officially consolidates and supersedes all internal/unreleased milestone iterations (v2.6.0, v2.6.1, v2.6.2). It delivers production hardening across security, customs compliance, financial settlements, data governance, and internationalization.

### Added (Features)
- **CargoX Simulated Markers & RBAC Permission Guards:**
  - Enforced fine-grained permissions `cargox_nafeza.view` and `cargox_nafeza.manage` on all CargoX / Nafeza endpoints.
  - Added visual simulation badges/markers in the UI to clearly distinguish mock/simulated integration transactions from live production customs filings.
- **Fail-Closed SECRET_KEY Boot Enforcement:**
  - Mandatory `SECRET_KEY` presence on application startup when encrypted records exist in the database.
  - Startup aborts immediately with a clear, sanitized error message (`SECRET_KEY environment variable is required`) without ever leaking or printing key values.
- **Pure Freight Segregation & Adaptive Labeling:**
  - Strict segregation of pure `FREIGHT`-category charges during customs declaration (Form 46) valuation.
  - If only an unsegregated `total_freight_cost_usd` is available, the estimate is explicitly labeled `[ESTIMATED - INCLUDES PORT CHARGES]` to avoid misleading customs or audit inspectors.
- **Secret Key Rotation Script (`scripts/rotate_secret_key.py`):**
  - Standalone utility supporting safe key migration using Python cryptography's `MultiFernet`.
  - Runs in dry-run mode by default; explicitly refuses the canonical active production database unless `--allow-active` is passed; automatically creates a timestamped database backup prior to re-encrypting; never logs or displays plaintext encryption keys.
- **ACID Importer Tax ID Match Validation:**
  - Automated cross-check verifying the 9-digit Egyptian Tax Registration Number embedded in 19-digit ACID numbers (`ACID[4:13]`) matches the importer's verified tax record.
  - Fully wired into the real file saving and validation pipelines with neutral, bilingual warning alerts (`ACID_TAX_ID_MISMATCH`).

### Fixed
- **System Message Codes Registration:**
  - Formally registered 10 missing message codes in `modules/common/system_messages.py` and both Arabic and English Flutter catalogs:
    - `DECREE_43_COMPLIANT`, `DECREE_43_EXEMPT`, `DECREE_43_NOT_REGISTERED`
    - `FA_SWIFT_AMOUNT_INVALID`, `GRACE_PERIOD`, `HS_MISMATCH`, `ORIGIN_MISMATCH`
    - `PO_CONSISTENCY_ERROR`, `WHITE_LIST_ACTIVE`, `WHITE_LIST_INACTIVE`
  - Aligned the `ACID_TAX_ID_MISMATCH` template between `system_messages.py` and `cross_checker.py` (standardized trailing period).
- **Localized Expiry Checker Notifications:**
  - Replaced hardcoded Arabic text in stored notification title and message writes with the structured `COO_REQUEST_OVERDUE` message code.
  - Preserved the zero-Arabic-literals stored writes baseline in the database.
- **Purchase Order Schema Validation (`description_ar`):**
  - Updated `POLineItemCreate` and `POLineItemUpdate` schemas in `modules/purchase_orders/schemas.py`.
  - Field `description_ar` is `Optional[str]` with `min_length=2` and `max_length=250` (matching the `po_line_items.description_ar` database column capacity without truncating).
- **Test Fixture Standardization & Test Isolation:**
  - Added session-level autouse fixture `seed_standard_currencies` (seeding USD with `$`, symbols, and non-null required attributes) and Incoterms 2020 records.
  - Added `seed_standard_admin_user` and `reset_dependency_overrides` fixtures in `tests/conftest.py` ensuring complete isolation across asynchronous route executions.
- **Characterization & Golden Parity:**
  - Synchronized Phase 09 and Phase 03a characterization test goldens to reflect un-invented freight (0.0 EGP for EXW without booking, `MISSING` state, variance suppression) and the 21st draft B/L matrix field (`shipped_on_board_date`).

### Breaking & Operational Changes
- **CargoX RBAC Boundary:**
  - Users with the `LOGISTICS_OPERATOR` role no longer have direct access to CargoX management or envelope dispatch endpoints unless explicitly granted `cargox_nafeza.manage`.
- **Secret Key Startup Requirement:**
  - Starting the backend server without `SECRET_KEY` set will immediately fail if encrypted configuration values (such as email server credentials) exist in the database.
- **EXW Freight Valuation Behavior:**
  - EXW shipments without an awarded booking quote or formal quotation will display freight status as `MISSING` rather than synthesizing an assumed 2% CIF estimate.

---
