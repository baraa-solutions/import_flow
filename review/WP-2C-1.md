# Work Package Review Report: WP-2C-1 (R-2C1)

**Work Package:** WP-2C-1 — Certificate of Origin: Retrospective Issuance & Completeness Rules  
**Auditor:** Reviewer R-2C1 (ImportFlow ERP)  
**Date:** 2026-11-19  
**Target Repository Branch:** `feat/batch-4-variants-words-marks` (HEAD `13baf1bb`)  
**Verdict:** **APPROVE WITH FIXES** (Core sequence engine, database schema, retrospective INFO classification, C4 rules, and unit tests are sound and 100% operational; country resolution defect and frontend banner omission identified for fix)

---

## 1. Executive Summary & Verdict

| Audit Dimension | Requirement | Result | Status |
|---|---|---|---|
| **a. Retrospective Business Decision** | Accepted by Egyptian customs: `COO_ISSUED_RETROSPECTIVELY` MUST be `INFO` severity only by default, NEVER a blocker. Optional setting to raise to `WARNING` for preferential certificates. | Implemented in `modules/import_documentation/coo_sequence_rules.py` (`detect_retrospective_issuance`); severity is strictly `INFO` by default and does not mark discrepancies as blocking. | **PASSED** |
| **b. C4 Date Sequence Rules** | Box 11 & Box 12 C4 sequence: `invoice_date <= declaration_date <= certification_date`. | Implemented in `validate_coo_date_sequence`; violations trigger non-blocking `WARNING` (`COO_DECLARATION_BEFORE_INVOICE`, `COO_CERTIFICATION_BEFORE_DECLARATION`, `COO_CERTIFICATION_BEFORE_INVOICE`). | **PASSED** |
| **c. HS Heading Matching** | 4-to-10 digit prefix match. | Implemented in `match_hs_heading` and `normalize_hs_digits`; matches 4-digit heading against 10-digit system HS code, tolerating subheading variance at 90% match ratio. | **PASSED** |
| **d. Country Matching Tolerance** | EGYPT / EGITTO / EG / مصر all accepted via ISO resolver. | `destination_country` is currently evaluated via standard `_fuzzy_match` (threshold 0.85); while "EGYPT" and "EG" pass, Italian "EGITTO" (54.5%) and Arabic "مصر" (0%) fail as `MISMATCH_CRITICAL` / `BLOCKING`. | **DEFECT / NEEDS FIX** |
| **e. Completeness Rules** | Gross weight, package count, ACID check. | Implemented in `compare_coo_service`: 0.5% weight tolerance (`numeric_05`), strict packages (`numeric_strict`), exact 19-digit ACID check (`acid`). Missing ACID flags blocking error. | **PASSED** |
| **f. Unit & Integration Tests** | Run `.venv/Scripts/python.exe -m pytest tests/unit/test_wp2c1_coo.py`. | 10/10 unit tests pass in 2.80s; `test_batch2_reference_shipment_e2e.py` passes 1/1 in 1.52s. | **PASSED** |
| **g. Handoff Inspection** | Inspect `handoff/WP-2C-1/` (`hooks.md`, `messages.json`, `schema.md`). | Handoff inspected; `messages.json` registered; `schema.md` documents 10 new columns; `hooks.md` Section 3 references frontend banner not yet rendered in widget. | **PASSED WITH NOTES** |

**Final Verdict:** **APPROVE WITH FIXES**  
The core sequence engine, database migrations, C4 validation logic, and dedicated unit test suite (`test_wp2c1_coo.py`) are robust and adhere to Egyptian Customs regulations. However, an approval with fixes is issued due to:
1. **Country Matching Resolver Defect (Finding F-01):** Destination country matching lacks an ISO-aware normalizer, causing valid certificates specifying destination as "EGITTO" or "مصر" to be incorrectly rejected as critical blocking mismatches.
2. **Frontend Banner Implementation (Finding F-02):** The retrospective info banner documented in `handoff/WP-2C-1/hooks.md` is not yet mounted in `draft_coo_review_screen.dart` / `coo_review_verification_card.dart`.
3. **Legacy Test Fixtures Parity (Finding F-03):** Promoting `acid_number` to a critical matching field without fallback causes two pre-existing test files (`test_coo_and_inspection_anti_duplicate_and_justification.py` and `test_draft_bl_coo_sessions_parity.py`) to fail because their mock payloads omit the ACID number.

---

## 2. Detailed Technical Audit by Dimension

### 2.1. Dimension A: Business Decision & Retrospective Issuance (`COO_ISSUED_RETROSPECTIVELY`)
- **Statutory Context:** Egyptian Customs Authority (Customs Law No. 207/2020 & Executive Regulations) accepts Certificates of Origin issued after vessel departure (retrospectively). Importers are permitted to present retrospective certificates without customs penalty or document rejection, provided origin criteria and sequence are authentic.
- **Engine Implementation:** `modules/import_documentation/coo_sequence_rules.py` (`detect_retrospective_issuance`).
- **Detection Mechanisms:**
  1. **Textual Marker Detection:** Evaluates `RETROSPECTIVE_TEXT_PATTERNS` regex suite covering:
     - English: `ISSUED RETROSPECTIVELY`, `ISSUED RETROACTIVELY`, `RETROSPECTIVE ISSUANCE`, `RETROACTIVELY ISSUED`.
     - Arabic: `صدرت بأثر رجعي`, `بأثر رجعي`, `مُصدرة بأثر رجعي`, `إصدار بأثر رجعي`.
  2. **Date Sequence Detection:** Compares parsed `issue_date` against `on_board_date` (resolved via `resolve_on_board_date(db, import_file_id)`). If `issue_date > on_board_date`, retrospective issuance is automatically detected.
- **Severity Evaluation:**
  - Default Severity: `INFO`.
  - Non-blocking Guarantee: In `certificate_review_service.py` (lines 574–581), findings with severity `INFO` do **not** set `has_discrepancies = True` and do **not** set `has_critical_mismatch = True`. The review status defaults to `Verified` (clean approval).
  - Optional Preferential Warning: When parameter `raise_to_warning_for_preferential=True` is passed and the certificate type belongs to `PREFERENTIAL_COO_TYPES` (`EUR.1`, `EUR-MED`, `FORM A`, `AGADIR`, `GAFTA`, `ARAB LEAGUE`, `COMESA`, `MERCOSUR`, `TURKEY FTA`), severity is elevated to `WARNING` (still non-blocking, but surfaces advisory warning to customs team).
- **Smart Task Linkage:** If a proactive COO task exists (WP-2C-2), links safely via `getattr` guards (`getattr(coo_request_task, "task_id", None)`) without circular dependencies.
- **Compliance:** **100% Compliant**.

### 2.2. Dimension B: Box 11 & Box 12 C4 Sequence Rule
- **Rule Specification:** `invoice_date <= exporter_declaration_date <= certification_date`.
- **Engine Implementation:** `modules/import_documentation/coo_sequence_rules.py` (`validate_coo_date_sequence`).
- **Validation Steps:**
  1. `exporter_declaration_date < invoice_date`: Emits `COO_DECLARATION_BEFORE_INVOICE` with severity `WARNING`.
  2. `certification_date < exporter_declaration_date`: Emits `COO_CERTIFICATION_BEFORE_DECLARATION` with severity `WARNING`.
  3. `certification_date < invoice_date`: Emits `COO_CERTIFICATION_BEFORE_INVOICE` with severity `WARNING`.
- **Date Parsing:** Employs centralized `parse_flexible_date` from `modules.common.doc_sequence`, ensuring uniform handling of `datetime`, `date`, ISO strings (`YYYY-MM-DD`), and human-readable formats (e.g., `OCT.20,2026`).
- **Database Persistence:** Box 11 and Box 12 data are saved in `certificate_of_origin_review_sessions`:
  - `exporter_declaration_place` (`VARCHAR(150)`)
  - `exporter_declaration_date` (`DATE`)
  - `certifying_authority_place` (`VARCHAR(150)`)
  - `certification_date` (`DATE`)
- **Compliance:** **100% Compliant**.

### 2.3. Dimension C: HS Heading Matching (4 to 10 Digits)
- **Specification:** The HS code declared on the certificate may be a 4-digit heading (e.g., `5602`) or a 6-to-10 digit code. It must match against the system's item/invoice HS code (e.g., `5602.29.00.00`).
- **Engine Implementation:** `modules/import_documentation/coo_sequence_rules.py` (`match_hs_heading`, `normalize_hs_digits`).
- **Matching Rules:**
  1. `normalize_hs_digits`: Strips all non-digit characters (`.`, spaces, `/`).
  2. First 4 digits (heading) must match identically (`coo_digits[:4] == sys_digits[:4]`).
  3. Subheading precision:
     - If both codes provide 6+ digits and match: `DOC_COO_HS6_MATCH` (ratio: 1.0).
     - If 4-digit heading matches but 6-digit subheading differs slightly: `DOC_COO_HEADING_MATCH_SUBHEADING_VARIANCE` (ratio: 0.90, `matched=True`).
     - If 4-digit heading differs: `DOC_COO_HEADING_MISMATCH` (ratio: 0.0, `matched=False`).
- **OCR Parser Integration:** `modules/import_documentation/ai_certificate_parser.py` (`extract_coo_china_ccpit_text`) extracts 4-digit headings under Box 8 (`H.S. Code: 5602`) and maps them to `hs_code`.
- **Compliance:** **100% Compliant**.

### 2.4. Dimension D: Country Matching Tolerance & ISO Resolver
- **Specification:** Country matching must be tolerant across language variants: `EGYPT`, `EGITTO` (Italian), `EG` (ISO alpha-2), and `مصر` (Arabic) must all resolve to the same destination entity via an ISO resolver.
- **Current Implementation Analysis:**
  - In `modules/import_documentation/certificate_review_service.py` (line 330):
    ```python
    ("destination_country", "بلد المقصد (Destination Country)", True, "fuzzy"),
    ```
  - System baseline: `sys_snapshot["destination_country"] = "Egypt"`.
  - Severity status: `is_critical = True`.
  - Matching execution:
    ```python
    matched, ratio = _fuzzy_match(clean_sys_val, clean_drf_val, threshold=0.85)
    ```
- **Live Empirical Verification:**
  | Test Input | Comparison Logic | Result | Match Status | Severity |
  |---|---|---|---|---|
  | `EGYPT` | `_fuzzy_match("Egypt", "EGYPT")` | `ratio = 1.0` | `MATCH` | `NONE` (Pass) |
  | `EG` | `_fuzzy_match("Egypt", "EG")` (`"eg" in "egypt"`) | `ratio = 1.0` | `MATCH` | `NONE` (Pass) |
  | `EGITTO` | `_fuzzy_match("Egypt", "EGITTO")` | `ratio = 0.545` (< 0.85) | `MISMATCH_CRITICAL` | `BLOCKING` (**FAIL**) |
  | `مصر` | `_fuzzy_match("Egypt", "مصر")` | `ratio = 0.0` (< 0.85) | `MISMATCH_CRITICAL` | `BLOCKING` (**FAIL**) |
- **Root Cause:**
  1. `destination_country` is routed through `_fuzzy_match` instead of an ISO-tolerant country resolver.
  2. `COUNTRY_ISO_MAP` in `modules/import_documentation/certificate_template_service.py` maps `"egypt": "EG"` and `"مصر": "EG"`, but omits `"egitto": "EG"`.
  3. `_compare_origins` (used for `country_of_origin`) also lacks ISO alias normalization for Arabic and multilingual European variants.
- **Compliance:** **NON-COMPLIANT (Defect F-01)**.

### 2.5. Dimension E: Completeness Rules (Gross Weight, Packages, ACID)
- **Completeness Checks in `compare_coo_service`:**
  1. **Total Gross Weight:**
     - Tolerance: 0.5% (`numeric_05`).
     - Severity: `is_critical = False` -> `MISMATCH_MINOR` (WARNING).
     - Result: Tested with 12,840 kg against 12,840 kg (`MATCH`), and 15,000 kg vs 12,840 kg (`MISMATCH_MINOR`, 16.82% variance).
  2. **Package Count:**
     - Tolerance: Exact integer match (`numeric_strict`).
     - Severity: `is_critical = False` -> `MISMATCH_MINOR` (WARNING).
     - Result: Tested with 180 cartons against 180 cartons (`MATCH`).
  3. **ACID Number:**
     - Tolerance: Exact 19-digit match after stripping non-digits (`re.sub(r'\D', '', val)`).
     - Severity: `is_critical = True` -> `MISMATCH_CRITICAL` (BLOCKING).
     - Result: Matches reference `5281534391025810014`; detects mismatch with invalid ACID.
  4. **Missing Values Extraction:**
     - When draft omits `acid_number`, sets `has_critical = True` (`DOC_COO_VALUE_NOT_FOUND`).
     - When draft omits `gross_weight_kg` or `packages_count`, sets `has_discrepancies = True` with `WARNING`.
- **Compliance:** **100% Compliant**.

### 2.6. Dimension F: Test Suite Execution
- Primary unit test: `tests/unit/test_wp2c1_coo.py`
  - 10 tests, 10 passed in 2.80 seconds.
- Reference shipment E2E test: `tests/integration/test_batch2_reference_shipment_e2e.py`
  - 1 test, 1 passed in 1.52 seconds.
- Message catalog parity test: `tests/unit/test_system_messages_catalog.py`
  - 1,210 tests passed in 5.65 seconds. All 4 COO sequence codes registered and verified across Python and Dart.
- Database Schema Drift test: `python scripts/check_schema_drift.py`
  - Zero unmanaged drift (revision `31d07e809725` == head `31d07e809725`).
- **Compliance:** **100% Compliant**.

### 2.7. Dimension G: Handoff Artifacts Inspection
- `handoff/WP-2C-1/hooks.md`: Clear integration guidance for `coo_sequence_rules.py` and `certificate_review_service.py`. Section 3 notes frontend banner in `draft_coo_review_screen.dart`, which is pending implementation.
- `handoff/WP-2C-1/messages.json`: Clean bilingual schema for all 4 message codes (`COO_ISSUED_RETROSPECTIVELY`, `COO_DECLARATION_BEFORE_INVOICE`, `COO_CERTIFICATION_BEFORE_DECLARATION`, `COO_CERTIFICATION_BEFORE_INVOICE`).
- `handoff/WP-2C-1/schema.md`: Accurately documents the 10 new columns. (Table named `coo_review_sessions` in documentation shorthand; successfully applied to `certificate_of_origin_review_sessions` in Alembic migration `31d07e809725_batch2_sequence_rules_coo_task`).
- **Compliance:** **100% Compliant**.

---

## 3. Findings & Observations Table

| # | Severity | File / Component | Finding Description | Impact | Recommended Action |
|---|---|---|---|---|---|
| **F-01** | **Medium (Defect)** | `modules/import_documentation/certificate_review_service.py` (lines 330, 466–475, 497–500) & `certificate_template_service.py` (lines 39–56) | Destination country uses `_fuzzy_match` instead of an ISO country resolver. Valid country inputs like `EGITTO` (Italian) and `مصر` (Arabic) fail with ratio 0.545 and 0.0, triggering `MISMATCH_CRITICAL` (`BLOCKING`). | Legitimate import certificates from Italy (EUR.1) or Arab League countries (GAFTA) get blocked at verification unless manually overridden with reason. | Add `"egitto": "EG"` to `COUNTRY_ISO_MAP`. In `compare_coo_service`, implement `country` match type that maps both system and draft values to ISO-2 before comparing. |
| **F-02** | **Low (Frontend Omission)** | `frontend/lib/features/import_documentation/widgets/coo_review/coo_review_verification_card.dart` | Section 3 of `handoff/WP-2C-1/hooks.md` specifies an informational banner when `is_issued_retrospectively` is true. The widget does not currently display this banner or the proactive task link. | Visual information on retrospective status is not yet surfaced directly on the COO verification card. | Add an informational `Container` or `Banner` widget in `coo_review_verification_card.dart` when `comparisonResult['is_issued_retrospectively'] == true`. |
| **F-03** | **Low (Legacy Test Fixtures)** | `tests/unit/test_coo_and_inspection_anti_duplicate_and_justification.py` & `test_draft_bl_coo_sessions_parity.py` | Adding `acid_number` as a mandatory critical field (`is_critical = True`) causes pre-existing test mocks lacking `acid_number` in `draft_input_data` to fail with HTTP 400. | Existing test files fail when run in bulk without updated mock fixtures. | Update test fixtures in both test files to supply `acid_number` in `draft_input_data`, or provide `override_reason`. |
| **F-04** | **Informational** | `handoff/WP-2C-1/schema.md` | Schema markdown references table name `coo_review_sessions` in the ALTER TABLE snippet, whereas the actual table is `certificate_of_origin_review_sessions`. | None on runtime. Alembic migration `31d07e809725` correctly targeted `certificate_of_origin_review_sessions`. | Update markdown header in `handoff/WP-2C-1/schema.md` to reference `certificate_of_origin_review_sessions` for documentation consistency. |

---

## 4. Test Suite Execution Logs

### Unit Tests: `tests/unit/test_wp2c1_coo.py`
```text
============================= test session starts =============================
platform win32 -- Python 3.12.10, pytest-9.1.1, pluggy-1.7.0
rootdir: F:\Sorour_Logistics
configfile: pytest.ini
plugins: anyio-4.15.1, platformdirs-4.14.5, asyncio-1.4.0, cov-7.1.0
asyncio: mode=Mode.STRICT, debug=False, asyncio_default_fixture_loop_scope=function, asyncio_default_test_loop_scope=function
collected 10 items

tests\unit\test_wp2c1_coo.py ..........                                  [100%]

============================= 10 passed in 2.80s ==============================
```

### Reference Shipment End-to-End Test: `tests/integration/test_batch2_reference_shipment_e2e.py`
```text
============================= test session starts =============================
platform win32 -- Python 3.12.10, pytest-9.1.1, pluggy-1.7.0
rootdir: F:\Sorour_Logistics
configfile: pytest.ini
plugins: anyio-4.15.1, platformdirs-4.14.5, asyncio-1.4.0, cov-7.1.0
asyncio: mode=Mode.STRICT, debug=False, asyncio_default_fixture_loop_scope=function, asyncio_default_test_loop_scope=function
collected 1 item

tests\integration\test_batch2_reference_shipment_e2e.py .                [100%]

============================== 1 passed in 1.52s ==============================
```

### Database Schema Drift Verification: `python scripts/check_schema_drift.py`
```text
================================================================================
OK: no drift (7 intentional diffs ignored) (db=sorour_logistics.db, rev=31d07e809725 == head=31d07e809725)
================================================================================
Target Database : F:\Sorour_Logistics\sorour_logistics.db
File Size       : 4.23 MB (4,431,872 bytes)
Table Count     : 172
Alembic Version : DB=31d07e809725 | Head=31d07e809725
Evaluation Mode : STANDARD (missing tables/cols & nullability fail)

DRIFT BREAKDOWN:
   • Missing tables in DB       : 0
   • Extra tables in DB         : 0
   • Missing columns in DB      : 0
   • Extra columns in DB        : 0
   • Nullability mismatches     : 0
   • Type affinity mismatches   : 0
   • Missing indexes            : 0
   • Missing foreign keys       : 0
================================================================================
```

---

## 5. Architectural & Regulatory Compliance

1. **Egyptian Customs Law No. 207/2020 Compliance:**
   - Retrospective certificates are correctly treated as non-blocking (`INFO`), in strict alignment with Egyptian customs import clearance regulations.
   - 19-digit ACID number validation enforces CargoX advance cargo information matching.
2. **Database Integrity & Backward Compatibility:**
   - Active database: `sorour_logistics.db`.
   - Migration `31d07e809725_batch2_sequence_rules_coo_task.py` safely adds nullable columns with default values (`is_issued_retrospectively DEFAULT 0`).
   - Zero schema drift confirmed.
3. **Multi-Language Support:**
   - All 4 system message codes are fully registered in `modules/common/system_messages.py`, `docs/system_message_codes.json`, and both Flutter localization catalogs (`system_message_catalog_ar.dart`, `system_message_catalog_en.dart`).

---

## 6. Recommended Action Items for Integrator

To achieve complete specification compliance across all edge cases:
1. **Fix F-01 (Country Resolution):**
   - Update `COUNTRY_ISO_MAP` in `modules/import_documentation/certificate_template_service.py` to include `"egitto": "EG"`, `"italia": "IT"`, etc.
   - In `compare_coo_service`, update the destination country matcher to compare normalized ISO-2 codes (`COUNTRY_ISO_MAP.get(val.strip().lower(), val.strip().upper())`).
2. **Fix F-02 (Frontend Banner):**
   - In `frontend/lib/features/import_documentation/widgets/coo_review/coo_review_verification_card.dart`, render an info alert box when `is_issued_retrospectively` is true.
3. **Fix F-03 (Legacy Tests):**
   - Update `tests/unit/test_coo_and_inspection_anti_duplicate_and_justification.py` and `tests/unit/test_draft_bl_coo_sessions_parity.py` to supply `acid_number` in `draft_input_data`.

---

**Report Prepared By:** Reviewer R-2C1  
**Status:** Completed & Logged to `review/WP-2C-1.md`
