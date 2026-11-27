# WP-A6: Wave-1 Residuals Verification & Resolution Report

- **Date / Time:** 2026-11-22T02:15:00+02:00
- **Work Package:** WP-A6 (Wave-1 Residuals)
- **Branch:** `subagent-WP-A6-Wave-1-Residuals-Engineer-self-46a568fa`
- **Owned Files:**
  - `modules/customs_clearance/declaration_46_service.py`
  - `modules/customs_clearance/schemas.py`
  - `tests/unit/test_wp_a6_freight_category.py`
  - `review_release/WP-A6.md`

---

## 1. Freight Category Filtering & Port Charges Estimation

### A. Current State with File:Line Evidence
- In `modules/financial_settlement/exw_freight_accrual.py:114-148`, the settlement accrual engine inspects `booking.cost_charges_data` and extracts pure freight charges (`cat == "FREIGHT"` or `ctype in ("OCEAN_FREIGHT", "AIR_FREIGHT", "FREIGHT")` or `is_base_freight`), marking `includes_port_charges=False`. If only unsegregated `total_freight_cost_usd` exists, it marks `includes_port_charges=True` and annotates notes with `[ESTIMATED - INCLUDES PORT CHARGES]`.
- However, in `modules/customs_clearance/declaration_46_service.py:298-334` (`get_approved_booking_freight_service`), the booking freight lookup previously read `freight_usd = float(booking.total_freight_cost_usd or 0.0)` blindly without category filtering. Non-freight line items (such as port handling charges, terminal handling charges THC, inland haulage, storage) present in `cost_charges_data` were unsegregated and directly inflated the preliminary customs valuation and revised freight estimate.
- Furthermore, `modules/customs_clearance/schemas.py:177-192` (`ApprovedBookingFreightResponse`) lacked the `includes_port_charges` boolean indicator, and unsegregated totals were not tagged with warning labels.

### B. Decision
- **Confirmed (Resolved):** Booking-based freight estimate in customs clearance must strictly filter for `FREIGHT`-category charges only. When only unsegregated `total_freight_cost_usd` exists, the response must set `includes_port_charges=True` and label the estimate note with `[ESTIMATED - INCLUDES PORT CHARGES]`.

### C. Minimal Implementation
- **`modules/customs_clearance/schemas.py:192`:**
  Added `includes_port_charges: bool = False` to `ApprovedBookingFreightResponse`.
- **`modules/customs_clearance/declaration_46_service.py:298-330`:**
  - Iterates through `booking.cost_charges_data` if available.
  - Matches charges where `charge_category == "FREIGHT"`, `charge_type in ("OCEAN_FREIGHT", "AIR_FREIGHT", "FREIGHT")`, or `is_base_freight == True`.
  - When matching freight charges exist, calculates `freight_usd = round(freight_charges_sum, 2)`, sets `includes_port_charges = False`, and sources notes as pure freight.
  - When no freight breakdown exists or non-freight charges only exist, falls back to `total_freight_cost_usd or original_freight_cost_usd`, sets `includes_port_charges = True`, and prefixes notes with `[ESTIMATED - INCLUDES PORT CHARGES]`.
  - Propagates `includes_port_charges = False` for `ShippingScenarioItem` fallback and empty booking responses.

### D. Tests Including Negative Test
- Suite: `tests/unit/test_wp_a6_freight_category.py` (6 tests, all passed in 3.53s):
  1. `test_freight_estimate_uses_freight_category_only`: Verifies mixed charges ($2200 Ocean Freight + $600 THC + $300 Storage) extract strictly $2200 pure freight with `includes_port_charges=False`.
  2. `test_freight_estimate_negative_non_freight_charges_excluded`: **Negative test** — when charges contain only non-freight categories (`PORT_FEES`, `ORIGIN_LOCAL`), pure freight breakdown is rejected (0 sum), falls back to unsegregated `total_freight_cost_usd`, sets `includes_port_charges=True`, and prepends `[ESTIMATED - INCLUDES PORT CHARGES]`.
  3. `test_freight_estimate_unsegregated_total_labeled_includes_port_charges`: Verifies booking with empty `cost_charges_data` returns `total_freight_cost_usd` labeled with `[ESTIMATED - INCLUDES PORT CHARGES]` and `includes_port_charges=True`.
  4. `test_freight_estimate_is_base_freight_flag`: Verifies `is_base_freight=True` is admitted even when category text is blank.
  5. `test_freight_estimate_fallback_to_shipping_scenario`: Verifies fallback to selected `ShippingScenarioItem` returns `includes_port_charges=False`.
  6. `test_freight_estimate_no_booking_or_scenario_returns_empty`: Verifies empty return when no booking exists.
- Regression suite: `tests/unit/test_wp17_exw_freight.py` (13 passed in 2.46s).
- Customs clearance regression: `tests/unit/test_customs_revised_estimate.py` (7 passed in 13.86s).

### E. Risks
- **Zero Schema / Migration Risk:** No database schema alterations or migrations required.
- **Backwards Compatibility:** Default `includes_port_charges=False` preserves existing contract structure for API consumers.

---

## 2. ACID Importer Tax ID Match Warning Wiring

### A. Current State with File:Line Evidence
- Real save paths inspect importer tax ID match against the 19-digit ACID prefix (first 9 digits = Egyptian Importer Tax ID / `vat_id`):
  1. **ACID Registration Session Save:**
     - `modules/import_documentation/acid_session_service.py:390-426`: Helper `_validate_acid_session_importer_tax_match(db, acid_number, import_file_id, po_id)` executes `validate_acid_importer_tax_match(acid_number, vat_id)`.
     - Called directly at `modules/import_documentation/acid_session_service.py:433` inside `create_acid_session_service(db, schema, user)` on route `POST /api/v1/import-documentation/acid-sessions`.
     - Under default severity (`WARNING`), logs `logger.warning("ACID Importer Tax ID Match Warning: %s", ...)`.
     - Under configured severity (`BLOCKING`), raises `HTTPException(status_code=400, detail={"code": "ACID_TAX_ID_MISMATCH", ...})`.
  2. **Import File Create & Update:**
     - `modules/import_files/validators.py:426-455`: Validator `validate_acid_tax_id_for_import_file(db, acid_number, company_id)` calls `validate_acid_importer_tax_match`.
     - Called at `modules/import_files/import_file_lifecycle_service.py:763` inside `create_import_file_service` on `POST /api/v1/import-files`.
     - Called at `modules/import_files/import_file_lifecycle_service.py:960` inside `update_import_file_service` on `PUT/PATCH /api/v1/import-files/{import_file_id}`.
- Real Endpoint Test Suite:
  - `tests/unit/test_acid_save_endpoint_hooks.py:1-226`:
    - `test_acid_session_save_matching_prefix_passes` (line 158)
    - `test_acid_session_save_mismatch_warning_default_allows_save` (line 166)
    - `test_acid_session_save_mismatch_blocking_blocks_save` (line 177)
    - `test_import_file_save_mismatch_blocking_blocks_save` (line 190)
    - `test_import_file_save_matching_prefix_passes` (line 211)

### B. Decision
- **Confirmed (Wiring Verified):** ACID mismatch warning/blocking is fully wired on all production save endpoints for both ACID session creation and import file creation/updates. Endpoint tests exist, execute against the FastAPI application, and pass 100%.

### C. Minimal Implementation
- Verification only; existing wiring is complete and verified with live test run:
  - `pytest tests/unit/test_acid_save_endpoint_hooks.py` -> **5 passed in 15.91s**.

### D. Tests
- Covered by `tests/unit/test_acid_save_endpoint_hooks.py` (5 passed).

### E. Risks
- None. System behaves as documented: non-blocking warning by default, blocking only when `ACID_TAX_ID_MISMATCH_SEVERITY="BLOCKING"`.

---

## 3. Secret Grep & Git Tag Audit

### A. Current State with File:Line Evidence
- Scanned paths: `history/`, `handoff/`, `tests/`, `docs/`, `review_debt/`, `verify_debt/`, `review/`.
- Target strings:
  1. Old hardcoded key string: `[REDACTED]`
  2. Base string: `ImportFlow_ERP_Secret`
- Working tree scan result: **0 occurrences** across all files and directories.
  - Previous redaction commit `5f644fe8` (`docs: redact historical fallback secret key string from review and verify documents`) successfully replaced occurrences in `review_debt/` and `verify_debt/` with `[REDACTED_HISTORICAL_FALLBACK_KEY]`.
- Historical Git Tree / Tag Scan:
  - Command: `git tag | ForEach-Object { git grep -q "ImportFlow_ERP_Secret" $_ ... }`
  - All historical release and checkpoint tags created prior to the key redaction contain the old string in their frozen git commit trees:
    1. `pre-screens-align-2026-11-15`
    2. `v1.0.58`
    3. `v1.0.60`
    4. `v1.0.184`
    5. `v2.1.0`
    6. `v2.1.1`
    7. `v2.1.2`
    8. `v2.2.0`
    9. `v2.3.0`
    10. `v2.5.0`
    11. `v2.5.1`
    12. `v2.6.0`

### B. Decision
- **Confirmed (Working Tree Clean / History Frozen):**
  - Working tree files: **Empty** (0 occurrences).
  - Git history: Kept intact per guardrails ("do NOT rewrite git history").
  - 12 historical git tags listed for repository owner / release team awareness.

### C. Minimal Implementation
- No file edits needed as working tree files are already completely clean.

### D. Tests
- Shell command verification:
  - `git grep -i "ImportFlow_ERP_Secret" -- history/ handoff/ tests/ docs/ review_debt/ verify_debt/ review/` returned exit code 1 (no matches).
  - Recursive disk scan across directories confirmed 0 hits.

### E. Risks
- Historical tags must not be force-deleted or rewritten without coordinating with all repository forks and deployment environments.
- Active DB inspection (verified in V2 audit) confirmed 0 rows in `email_settings`, so active credentials were never encrypted with this legacy key.

---

## 4. Report-Only: Update-Signing Placeholder Public Key

### A. Current State with File:Line Evidence
- File: `modules/app_update/service.py:126-134`:
  ```python
  # ─── Trusted signing keys ─────────────────────────────────────────────────────
  # key_id -> base64 of the raw 32-byte Ed25519 public key. Two slots allow rotation (plan §4.2).
  # !!! PLACEHOLDER !!! The real public key is added when the CTO generates the signing key
  # (plan §9 step 5: `scripts/release/build_manifest.py --generate-key`). Until then no manifest can verify,
  # and /check reports check_status="disabled" without touching the network.
  UPDATE_SIGNING_PUBLIC_KEYS: Dict[str, str] = {
      "k2026a": "PyOCq8jGaONNNAdRRt8/h141hqb+qJ17aETLwCo8XFY=",
  }
  ```
- File: `modules/app_update/service.py:271-282`:
  ```python
  encoded_key = self._key_map().get(key_id)
  public_key = self._load_key(encoded_key) if encoded_key else None
  if public_key is None:
      raise ManifestError(f"unknown signing key_id {key_id!r}")
  sig_bytes = base64.b64decode(signature, validate=True)
  public_key.verify(sig_bytes, signed.encode("utf-8"))
  ```
- Runbook & Procedure: `docs/plans/cto_first_release_checklist.md:59-85` (Step 6 & 7) and `docs/UPDATE_DISTRIBUTION_RUNBOOK.md:335`.

### B. Decision
- **Report-only (Retained):** Left unchanged as instructed ("Do NOT change it").

### C. Release Impact
1. **Manifest Verification Failure on Production Build:**
   If the production desktop app installer is bundled with this placeholder public key, the client application will reject all update manifests signed with the real release private key (`ManifestError: signature does not match`), permanently preventing automated in-app updates for that client version until manually reinstalled.
2. **CI Pipeline Safety Gate:**
   In the GitHub Actions "Publish update" workflow, step "Verify Signed Manifest (Client Code Path)" executes client-side verification. If the code still holds the placeholder key while CI signs with the production private key, CI aborts immediately before uploading any installer or manifest to the distribution host.
3. **CTO Pre-Release Action Required:**
   Prior to cutting the production release, the CTO must execute offline key generation:
   `python scripts/release/sign_manifest.py --generate-key --key-id k2026a --key-out <USB-PEM-PATH> --public-out <PUB-PATH>`
   and replace `"k2026a": "PyOCq8jGaONNNAdRRt8/h141hqb+qJ17aETLwCo8XFY="` with the generated public key base64 string in a reviewed commit.

### D. Security Implications
1. **Asymmetric Cryptography Architecture (Ed25519):**
   Only the 32-byte public key is embedded in code; the private signing key is never in git, never in build artifacts, and strictly quarantined offline on encrypted storage (BitLocker USB) and injected via GitHub Secrets.
2. **Fail-Closed Design:**
   Because no matching private key exists for this placeholder, no attacker or unauthorized actor can produce a manifest that validates against it. The client fails closed and rejects unauthenticated or mismatched updates.
3. **Key Rotation Readiness:**
   `UPDATE_SIGNING_PUBLIC_KEYS` supports multiple concurrent key slots (e.g. `k2026a`, `k2026b`), enabling seamless zero-downtime key rotation when retirement of an active key is required.

---

## 5. Summary of Touched Files & Test Results

| File | Status | Description |
|---|---|---|
| `modules/customs_clearance/declaration_46_service.py` | Modified | Filters booking charges for pure FREIGHT category; sets `includes_port_charges=True` and warning note when unsegregated. |
| `modules/customs_clearance/schemas.py` | Modified | Added `includes_port_charges: bool = False` to `ApprovedBookingFreightResponse`. |
| `tests/unit/test_wp_a6_freight_category.py` | Created | 6 new unit tests (including negative tests) covering freight category filtering and port charge labeling. |
| `review_release/WP-A6.md` | Created | Comprehensive release review report for WP-A6. |

### Test Verification
- `test_wp_a6_freight_category.py`: **6 passed** in 3.53s.
- `test_acid_save_endpoint_hooks.py`: **5 passed** in 15.91s.
- `test_wp17_exw_freight.py`: **13 passed** in 2.46s.
- `test_customs_revised_estimate.py`: **7 passed** in 13.86s.
- `test_naming_freeze_guard.py`: **8 passed** in 2.13s.
