# Phase 1 Cross-Cutting Audit: Duplication & Shared Utilities (R-DUP)

**Document:** `review/DUP.md`  
**Reviewer ID:** R-DUP (Duplication & Shared Utilities Auditor)  
**Date:** 2026-11-19  
**System:** ImportFlow ERP (Sorour Logistics)  
**Scope:** Wave 0 Foundation, Batch 1 (WP-1A, WP-1B, WP-1C, WP-1D), Batch 2 (WP-2A, WP-2C-1, WP-2C-2, WP-2D), and Batch 4 (WP-4G, WP-4F, WP-4C)  
**Code Access Mode:** STRICTLY READ-ONLY ON CODE  

---

## 1. Executive Verdict

### **VERDICT: PASS (CLEAN ARCHITECTURAL ADOPTION WITH TARGETED CONSOLIDATION ITEMS)**

The audit confirms that the work packages across Batches 1, 2, and 4 successfully adopted the shared Wave 0 common foundations (`doc_sequence.py`, `arabic_text.py`, `amount_words.py`, `incoterm_freight_rules.py`):
1. **Zero New `datetime.strptime` Invocations:** No work package in Batches 1, 2, or 4 introduced ad-hoc `strptime` calls. All date parsing across the new WPs delegates to `parse_flexible_date` or its alias.
2. **Canonical Amount in Words:** WP-4F created `amount_words_check.py` which strictly delegates to `modules.common.amount_words.parse_amount_words`, comparing numeric values with full subunit tolerance and LC/CAD payment method escalation.
3. **Single Source of Truth for On-Board Date:** `modules.common.doc_sequence.resolve_on_board_date` is consistently imported and invoked across Draft B/L, COO Review, Proactive COO Tasks, and Bank Form 4.
4. **Smart Task Centralization:** Proactive task generation for COO issuance is fully encapsulated within `modules/import_documentation/coo_request_task.py` and routes through `modules.smart_tasks.service.create_task_service`.

However, the audit identified **8 specific duplication and divergence points**, including internal function shadowing in `modules/common/doc_sequence.py`, private alias usage (`_to_date`), ad-hoc regex normalization lingering in older modules, and an inline hardcoded incoterm check in `cross_checker.py`. None are blocking for runtime execution, but consolidating them will prevent maintenance drift.

---

## 2. Mandated Audit Category Findings

### a. Date Parsing (`parse_flexible_date` vs. custom `strptime`)
* **Requirement:** Verify all WPs use `modules.common.doc_sequence.parse_flexible_date` instead of rolling custom `datetime.strptime`.
* **Findings:**
  - **Compliance:** **PASSED (100% compliant in new WPs)**. Across `git diff c99d112a..HEAD`, zero new `strptime` calls were introduced. All work packages (WP-2A in `draft_bl_service.py` & `ai_bl_parser.py`, WP-2C-1 in `coo_sequence_rules.py`, WP-2D in `bank_form4/sequence_rules.py`) delegate date string resolution to `modules.common.doc_sequence`.
  - **Discrepancy 1 (Internal Shadowing in `doc_sequence.py`):** Inside `modules/common/doc_sequence.py`, `is_before` is defined twice (lines 86-93 and lines 318-336), and `resolve_etd` is defined twice (lines 219-239 and lines 282-316). The second definition silently shadows the first.
  - **Discrepancy 2 (Private Alias Import):** `modules/bank_form4/sequence_rules.py:25` and `modules/import_documentation/coo_request_task.py:21` import `_to_date` instead of the public canonical `parse_flexible_date`.
  - **Discrepancy 3 (Ad-hoc `fromisoformat` in Inspection Validity Check):** In `modules/import_documentation/certificate_review_service.py:1024` and `1028`, `date.fromisoformat(str(...)[:10])` is used to parse certificate expiry and sailing dates, despite `parse_flexible_date` being imported at line 27. Non-ISO dates cause an uncaught `ValueError` that gets swallowed by `except Exception: pass`, potentially skipping the expiry check.

### b. Arabic Text Normalization (`normalize_arabic` vs. ad-hoc regex)
* **Requirement:** Verify `modules.common.arabic_text.normalize_arabic` is used instead of ad-hoc regex.
* **Findings:**
  - **Compliance in Batches 1, 2, 4:** **PASSED**. No WP in Batches 1, 2, or 4 implemented ad-hoc Arabic normalization regex. WP-1C (`purchase_orders/display.py`) handles string priority cleanly without regex. WP-4C (`certificate_review_service.py`) implemented `normalize_shipping_marks` specifically for Box 6 indicators (`N/M`, `NO MARKS`).
  - **Divergence in `amount_words.py`:** Inside `modules/common/amount_words.py:343-345`, tashkeel and alef variants are cleaned using inline regex (`re.sub(r"[\u064B-\u065F\u0670\u0640]", "", t)` and `re.sub(r"[أإآٱ]", "ا", t)`) rather than calling `modules.common.arabic_text.normalize_arabic(t, drop_corporate_suffixes=False)`.
  - **Legacy Duplication Across Modules:** Pre-existing modules (`modules/common/name_normalizer.py`, `modules/expense_catalog/broker_mapping_service.py`, `modules/expense_guide/repository.py`, and `modules/smart_document_upload/extractors/nafeza_declaration_extractor.py`) duplicate eastern digit conversion (`str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")`), Alef normalization, and corporate suffix stripping.

### c. Amount in Words Consistency (`modules.common.amount_words`)
* **Requirement:** Verify `modules.common.amount_words` is used consistently across WP-4F and other modules.
* **Findings:**
  - **Compliance:** **PASSED (EXCELLENT SEPARATION OF CONCERNS)**.
  - WP-4F created `modules/import_documentation/amount_words_check.py` which exposes `check_amount_words(...)`.
  - `amount_words_check.py` imports `parse_amount_words` from `modules.common.amount_words` (line 17) and compares numeric `Decimal` values with 0.01 tolerance rather than doing fragile text comparison.
  - LC/CAD payment method escalation is cleanly encapsulated in `amount_words_check.py:61-70` without polluting the pure parsing engine in `modules.common.amount_words`.
  - Wired directly into `modules/import_documentation/po_reconciliation_service.py:479-485`.

### d. On-Board Date Resolution (`resolve_on_board_date`)
* **Requirement:** Verify `modules.common.doc_sequence.resolve_on_board_date` is the single source of truth.
* **Findings:**
  - **Compliance:** **PASSED**. `resolve_on_board_date` is the central source of truth across all modules requiring the shipped-on-board milestone:
    1. `modules/bank_form4/sequence_rules.py:138` (WP-2D)
    2. `modules/import_documentation/certificate_review_service.py:283` (WP-2C-1)
    3. `modules/import_documentation/coo_request_task.py:132` (WP-2C-2)
  - **Minor Inline Variance:** In `modules/import_documentation/draft_bl_service.py:219-222` (`_build_system_snapshot`), `booking.shipped_on_board_date` is read directly with fallback to `booking.etd`, rather than invoking `resolve_on_board_date(booking=booking)`.

### e. Task Creation Centralization (`coo_request_task.py` and `modules/smart_tasks/`)
* **Requirement:** Verify smart task logic is centralized in `coo_request_task.py` and `modules/tasks/` (`modules/smart_tasks/`).
* **Findings:**
  - **Compliance:** **PASSED**. Proactive task creation is fully centralized:
    - Smart task entity and service live in canonical `modules/smart_tasks/`.
    - Business logic for the proactive COO supplier request is located exclusively in `modules/import_documentation/coo_request_task.py:227-249` calling `create_task_service(db, schema, user_name="Draft B/L Review Engine", step_code=COO_TASK_STEP_CODE, commit=True)`.
    - Auto-closure of the task when a COO certificate is received is triggered from `certificate_review_service.py:685` calling `close_coo_request_if_received(db, session)` from `coo_request_task.py`.
  - **Discrepancy (Ad-hoc Task Query in Review Service):** In `modules/import_documentation/certificate_review_service.py:534-549`, the review service queries `SmartTask` using ad-hoc ILIKE patterns (`%COO%`, `%Certificate of Origin%`) instead of calling the existing helper `_get_open_coo_task` / `_is_coo_task` in `coo_request_task.py`.

### f. Re-Implemented Logic & Cross-Module Duplications
* **Findings:**
  - **Buyer-Pays-Freight Incoterm List:** `modules/common/incoterm_freight_rules.py:11` defines `IMPORTER_PAYS_FREIGHT = {"EXW", "FCA", "FAS", "FOB"}`. However, `modules/smart_document_upload/cross_checker.py:305` hardcodes `if incoterm in ["FOB", "EXW", "FCA", "FAS"]:` before delegating to `check_blank_freight`.
  - **Fuzzy String Matching:** At least 4 distinct implementations of fuzzy string matching exist (`modules/common/arabic_text.py:names_match_ar`, `modules/common/name_normalizer.py:check_duplicate_name`, `modules/import_documentation/doc_common.py:_fuzzy_match`, and `modules/smart_document_upload/cross_checker.py:_fuzzy_match`).
  - **HS Digits Normalization:** `normalize_hs_digits` in `modules/import_documentation/coo_sequence_rules.py:232` performs `re.sub(r'\D', '', str(hs).strip())`, while `normalize_trade_remedy_hs` in `modules/customs_tariff/validators.py:102` performs `.replace(".", "").replace(" ", "")`.

---

## 3. Duplication Inventory & Citation Table

| ID | Category | Primary Location (To Keep) | Duplicated / Shadowed Location(s) | Severity | Rationale & Impact |
|:---|:---|:---|:---|:---|:---|
| **DUP-01** | Doc Sequence | `modules/common/doc_sequence.py:318-336` (`is_before`) | `modules/common/doc_sequence.py:86-93` (`is_before`) | Medium | Line 318 silently redefines `is_before`. Line 86 returns `bool` (`False` on None), whereas Line 318 returns `Optional[bool]` (`None` on None). Dual definition causes maintenance confusion. |
| **DUP-02** | Doc Sequence | `modules/common/doc_sequence.py:219-239` (`resolve_etd`) | `modules/common/doc_sequence.py:282-316` (`resolve_etd`) | Medium | Line 282 silently redefines `resolve_etd`. Line 219 converts booking ETD to date via `_to_date`; Line 282 returns raw `datetime/date` union. Dual definition creates inconsistent return types. |
| **DUP-03** | Doc Sequence | `modules/common/doc_sequence.py:19-76` (`parse_flexible_date`) | `modules/bank_form4/sequence_rules.py:25`<br>`modules/import_documentation/coo_request_task.py:21` (importing `_to_date`) | Low | `_to_date` is a private alias in `doc_sequence.py`. Public consumers should import the canonical `parse_flexible_date`. |
| **DUP-04** | Date Parsing | `modules/common/doc_sequence.py:19` (`parse_flexible_date`) | `modules/import_documentation/certificate_review_service.py:1024, 1028` (`date.fromisoformat`) | Medium | Fragile date parsing: `date.fromisoformat` fails on non-ISO formats (e.g. `14-OCT-2026`) and gets swallowed in `try...except`, bypassing certificate expiry check. |
| **DUP-05** | On-Board Date | `modules/common/doc_sequence.py:95` (`resolve_on_board_date`) | `modules/import_documentation/draft_bl_service.py:219-222` | Low | Draft B/L snapshot manually inspects `booking.shipped_on_board_date` and `booking.etd` rather than delegating to `resolve_on_board_date(booking=booking)`. |
| **DUP-06** | Task Query | `modules/import_documentation/coo_request_task.py:58-83` (`_is_coo_task`, `_get_open_coo_task`) | `modules/import_documentation/certificate_review_service.py:534-549` | Medium | Review service queries `SmartTask` with ad-hoc ILIKE `%COO%` rather than calling centralized COO task resolution helper. |
| **DUP-07** | Incoterm Rules | `modules/common/incoterm_freight_rules.py:11` (`IMPORTER_PAYS_FREIGHT`) | `modules/smart_document_upload/cross_checker.py:305` | Low | `cross_checker.py` hardcodes `["FOB", "EXW", "FCA", "FAS"]` instead of referencing the canonical `IMPORTER_PAYS_FREIGHT` set. |
| **DUP-08** | Arabic Normalization | `modules/common/arabic_text.py:69` (`normalize_arabic`) | `modules/common/amount_words.py:343-345`<br>`modules/common/name_normalizer.py:13-35`<br>`modules/expense_catalog/broker_mapping_service.py:41-70`<br>`modules/experience_guide/repository.py:218-228` | Low | Ad-hoc regex for Arabic tashkeel, Alef normalization, and eastern numerals scattered across modules instead of delegating to `arabic_text.py`. |

---

## 4. Consolidation & Refactoring Plan

### Phase 1: High-Priority Cleanup (Wave 0 & Integration Level)
1. **Consolidate `modules/common/doc_sequence.py`:**
   - Remove redundant definition of `is_before` (lines 86-93) and retain unified implementation at lines 318-336.
   - Remove redundant definition of `resolve_etd` (lines 219-239) and combine signature flexibility with date conversion (`parse_flexible_date(booking_rec.etd)`).
   - Remove internal alias assignments `_to_date = parse_flexible_date` and `parse_flexible_date = _to_date`.
2. **Align Public Imports in WPs:**
   - In `modules/bank_form4/sequence_rules.py` and `modules/import_documentation/coo_request_task.py`, replace `_to_date` imports with `parse_flexible_date`.
3. **Fix Date Parsing in `certificate_review_service.py`:**
   - In `modules/import_documentation/certificate_review_service.py:1024` and `1028`, replace `date.fromisoformat` with `parse_flexible_date(cert_expiry_str)` and `parse_flexible_date(sailing_val)`.
4. **Centralize COO Task Lookup:**
   - In `modules/import_documentation/coo_request_task.py`, promote `_get_open_coo_task` to public function `get_coo_request_task(db: Session, import_file_id: int) -> Optional[SmartTask]`.
   - In `modules/import_documentation/certificate_review_service.py:534-549`, replace the ad-hoc ILIKE query with `get_coo_request_task(db, request.import_file_id)`.

### Phase 2: Medium-Priority Cleanup (Foundation & Cross-Checker Level)
1. **Unify Incoterms Check in `cross_checker.py`:**
   - In `modules/smart_document_upload/cross_checker.py:305`, import `IMPORTER_PAYS_FREIGHT` from `modules.common.incoterm_freight_rules` and replace `if incoterm in ["FOB", "EXW", "FCA", "FAS"]:` with `if incoterm in IMPORTER_PAYS_FREIGHT:`.
2. **Harmonize `draft_bl_service.py` On-Board Date:**
   - In `modules/import_documentation/draft_bl_service.py:219-222`, call `resolve_on_board_date(booking=booking)` to populate `shipped_on_board_date`.
3. **Consolidate Arabic Normalization in `amount_words.py`:**
   - In `modules/common/amount_words.py:343-345`, replace manual tashkeel and Alef regex with `normalize_arabic(t, drop_corporate_suffixes=False)`.

### Phase 3: Architectural Safeguards
- Add a pytest guard in `tests/unit/test_common_wave0.py` that verifies `inspect.getsource(modules.common.doc_sequence)` does not contain duplicate function definitions (`is_before`, `resolve_etd`).
- Add an AST check in `scripts/ci/guardrails.py` preventing any module from importing private aliases (`_to_date`).

---

**Report Authored By:** R-DUP (Duplication & Shared Utilities Auditor)  
**Date:** 2026-11-19
