# Review Report: WP-4C (COO Shipping Marks N/M vs B/L)

**Reviewer:** R-4C  
**Target:** WP-4C (COO Shipping Marks Box 6 N/M vs Bill of Lading Marks)  
**Branch:** `feat/batch-4-variants-words-marks`  
**Commit:** `45756bc0e9950cc1c876376332a578f1ad77334e`  
**Date:** 2026-11-19  

---

## 1. Verdict

### **APPROVE WITH FIXES**

The work package successfully implements the foundational data model, parsing extraction, comparison engine logic, and bilingual system messages for Certificate of Origin Box 6 shipping marks (`marks_and_numbers`):
1. **Model & Database Persistence:** Dedicated column `marks_and_numbers VARCHAR(200)` is added to `certificate_of_origin_review_sessions` in `modules/import_documentation/model.py` and applied via Alembic migration `b4e8a1d7c2f0_batch4_variants_words_marks.py`. Confirmed active in `sorour_logistics.db` with zero schema drift.
2. **Comparison Logic:** `check_coo_bl_marks` properly suppresses discrepancies when either side is N/M or blank, and raises `COO_BL_MARKS_MISMATCH` (advisory `WARNING`) only when both documents carry conflicting real marks.
3. **System Message Registration:** `COO_BL_MARKS_MISMATCH` is registered in `modules/common/system_messages.py`, `docs/system_message_codes.json`, and both Arabic and English frontend localization catalogs.
4. **Unit Tests:** Dedicated unit test suite `tests/unit/test_coo_shipping_marks.py` passes 6/6 tests (100% green).
5. **CCPIT Text Extraction:** `extract_coo_china_ccpit_text` extracts Box 6 marks & numbers with N/M fallback.

However, **5 actionable defects and 2 minor gaps** were identified across the normalizer, comparison integration, session update service, and frontend widget that must be fixed before production release.

---

## 2. Findings Table

| ID | Severity | Component | Finding Description | Impact | Recommended Fix |
|---|---|---|---|---|---|
| **F-01** | **High** | `frontend/.../coo_marks_field.dart:82-89` | `CustomTextField` invocation fails Dart compilation with 4 fatal errors: missing required `label`, undefined parameter `readOnly`, undefined parameter `hintText`, and undefined parameter `onChanged`. | Fails `flutter analyze` with compilation errors. Would break frontend build if referenced. | Replace `CustomTextField` with standard `TextFormField` or `TextField`, or adjust parameters: supply `label: isAr ? 'علامات الشحن' : 'Shipping Marks'`, `hint: ...`, `enabled: !widget.readOnly`, and manage changes via `_controller.addListener`. |
| **F-02** | **Medium** | `certificate_review_service.py:110-128` | `normalize_shipping_marks` does NOT recognize "AS PER INVOICE" or common maritime trade variants ("AS PER INVOICE", "SEE INVOICE", "AS PER ATTACHED", "AS PER B/L") as non-mark / reference indicators. | If COO Box 6 states "AS PER INVOICE" (standard practice when goods bear no stenciled marks), it is treated as a real physical mark, producing false positive `COO_BL_MARKS_MISMATCH` warnings against B/L marks. | Add `"ASPERINVOICE"`, `"AS PER INVOICE"`, `"SEE INVOICE"`, `"AS PER B/L"`, `"AS PER ATTACHED"` to `_NO_MARK_INDICATORS` or check regex `r'^(?:AS\s+PER|SEE)\s+(?:INVOICE|ATTACHED|B/?L)'`. |
| **F-03** | **Medium** | `certificate_review_service.py:285-303` | In `compare_coo_service`, `sys_snapshot` never populates `marks_and_numbers` (or `shipping_marks`) from `DraftBLReviewSession` (`bl_session`). | `sys_val` is always `None` in the matrix comparison loop (`coo_checks`), preventing the server comparison from ever validating COO marks against actual B/L marks in real workflows. | In `compare_coo_service`, populate `sys_marks = (bl_session.draft_input_data.get("marks_and_numbers") or bl_session.draft_input_data.get("shipping_marks")) if bl_session and isinstance(bl_session.draft_input_data, dict) else None`, and include `"marks_and_numbers": sys_marks` in `sys_snapshot`. |
| **F-04** | **Medium** | `certificate_review_service.py:830-841` | `update_coo_review_service` omits synchronizing `clean.marks_and_numbers` from `draft_dict.get("marks_and_numbers")`. | Calling session update with updated draft input data does not persist Box 6 marks to the database column unless explicitly supplied in root schema. | Add `clean.marks_and_numbers = clean.marks_and_numbers or draft_dict.get("marks_and_numbers")` in `update_coo_review_service`. |
| **F-05** | **Low** | `certificate_review_service.py:371-405` | Asymmetric missing value handling in `compare_coo_service`: If `drf_val` is `None` or `""` (blank COO Box 6) while `sys_val` is present, line 371 emits `DOC_COO_VALUE_NOT_FOUND` (WARNING) instead of evaluating marks comparison rule. | Flags a false discrepancy when COO has no marks and B/L has marks, violating the specification that no mismatch is raised if either side is blank. | Add `"marks_and_numbers"` to the optional/exempt check at line 372 or delegate to `check_coo_bl_marks(drf_val, sys_val)` before raising missing value errors. |
| **F-06** | **Low** | `frontend/.../coo_marks_field.dart` | Orphaned UI component: `CooMarksField` is not imported or embedded into any screen or tab (e.g. `coo_review_registry_card.dart` or `draft_coo_review_screen.dart`). | End users cannot view or edit Box 6 marks in the COO review UI. | Integrate `CooMarksField` into `coo_review_registry_card.dart` inside the goods description / packing section. |
| **F-07** | **Low** | `tests/unit/test_coo_shipping_marks.py:83-94` | Test suite gap: `test_normalizer_variations` does not assert that "AS PER INVOICE" normalizes to `None`. | Allowed defect F-02 to remain undetected in CI. | Add assertions for `normalize_shipping_marks("AS PER INVOICE") is None` and `normalize_shipping_marks("as per invoice") is None`. |

---

## 3. Detailed Checklist Evaluation

### a. Correctness (Persistence of Box 6 in `coo_review_sessions`)
- **Model Definition (`modules/import_documentation/model.py:446`):**
  - Column: `marks_and_numbers: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)` on `CertificateOfOriginReviewSession`.
  - Type: `VARCHAR(200) NULL` (appropriate for international shipping marks and stencils).
- **Alembic Migration (`alembic/versions/b4e8a1d7c2f0_batch4_variants_words_marks.py:74-80`):**
  - Safely checks `if "marks_and_numbers" not in coo_cols` before applying `batch_op.add_column`.
  - Downgrade safely drops column.
- **Active Database Verification (`sorour_logistics.db`):**
  - Confirmed present via `PRAGMA table_info(certificate_of_origin_review_sessions)`.
  - Zero schema drift reported by `python scripts/check_schema_drift.py` (Mode: STANDARD, missing columns = 0).
- **Pydantic Schemas (`modules/import_documentation/schemas.py:739, 778`):**
  - `CertificateOfOriginReviewBase`: `marks_and_numbers: Optional[str] = None`.
  - `CertificateOfOriginReviewCreate`: Inherits field.
  - `CertificateOfOriginReviewUpdate`: `marks_and_numbers: Optional[str] = None`.
  - `CertificateOfOriginReviewResponse`: Inherits field.
- **CRUD & Session Persistence:**
  - `create_coo_review_service`: Correctly populates `schema.marks_and_numbers = schema.marks_and_numbers or draft_dict.get("marks_and_numbers")`.
  - `repository.py`: Persists dynamically via `model_dump(exclude_unset=True)`.
  - *Gap noted in F-04:* `update_coo_review_service` forgot to synchronize `clean.marks_and_numbers` from `draft_dict`.

### b. Normalizer (`normalize_shipping_marks`)
- **Evaluated Indicators:**
  - `""` -> `None` (PASS)
  - `"N/M"`, `"NM"`, `"N / M"`, `"N.M."`, `"N. M."` -> `None` (PASS)
  - `"NO MARKS"`, `"NO MARK"`, `"NOMARKS"` -> `None` (PASS)
  - `"NONE"`, `"NA"`, `"N/A"`, `"NIL"`, `"NOT APPLICABLE"` -> `None` (PASS)
  - Whitespace collapsing: `"  SCAS   1-180  "` -> `"SCAS 1-180"` (PASS)
  - Punctuation stripping: Compact regex `re.sub(r'[\s/._-]', '', s)` properly normalizes punctuation variations.
- **Gap Identified (F-02):**
  - `"AS PER INVOICE"` is NOT in `_NO_MARK_INDICATORS`.
  - In maritime customs clearance, "AS PER INVOICE", "SEE INVOICE", "AS PER ATTACHED", and "AS PER B/L" are standard trade phrases indicating no distinct physical marks are stenciled on packaging.
  - Currently, `normalize_shipping_marks("AS PER INVOICE")` returns `"AS PER INVOICE"`, treating it as a literal shipping mark and triggering false mismatch warnings.

### c. Comparison Logic (`check_coo_bl_marks`)
- **Rule Enforcement:**
  - Both sides N/M or blank (`check_coo_bl_marks("N/M", "N/M")`) -> `None` (No discrepancy).
  - One side N/M, other side real marks (`check_coo_bl_marks("N/M", "SCAS 123")`) -> `None` (No discrepancy).
  - Both sides identical real marks (`check_coo_bl_marks("SCAS 123", "scas 123")`) -> `None` (No discrepancy).
  - Both sides distinct real marks (`check_coo_bl_marks("SCAS 123", "SUZHOU 456")`) -> Emits `COO_BL_MARKS_MISMATCH`.
- **Finding Properties:**
  - Code: `COO_BL_MARKS_MISMATCH`
  - Severity: `WARNING` (advisory, non-blocking per business requirements).
  - Messages: Formatted bilingual messages in Arabic and English, including suggestions for freight forwarder coordination.
- **Catalog Registration:**
  - Registered in `modules/common/system_messages.py:1133`.
  - Registered in `docs/system_message_codes.json:607`.
  - Registered in `frontend/lib/core/localization/system_messages/system_message_catalog_ar.dart:1025`.
  - Registered in `frontend/lib/core/localization/system_messages/system_message_catalog_en.dart:1025`.
  - Registered in `handoff/WP-4C/messages.json`.

### d. Tests Run and Results

1. **Dedicated Unit Tests (`tests/unit/test_coo_shipping_marks.py`):**
   - Command: `.venv\Scripts\python.exe -m pytest tests/unit/test_coo_shipping_marks.py -v`
   - Execution Output:
     ```
     tests\unit\test_coo_shipping_marks.py::test_nm_on_both_passes PASSED       [ 16%]
     tests\unit\test_coo_shipping_marks.py::test_one_side_nm_one_side_real_passes PASSED [ 33%]
     tests\unit\test_coo_shipping_marks.py::test_real_marks_equal_passes PASSED [ 50%]
     tests\unit\test_coo_shipping_marks.py::test_real_marks_differ_warning PASSED [ 66%]
     tests\unit\test_coo_shipping_marks.py::test_reference_shipment_coo_marks_nm PASSED [ 83%]
     tests\unit\test_coo_shipping_marks.py::test_normalizer_variations PASSED   [100%]
     ============================== 6 passed in 1.53s ==============================
     ```
   - **Status: 6 passed (100% green).**

2. **Batch 4 Reference Shipment Dry Run (`tests/unit/test_batch4_reference_shipment_dry_run.py`):**
   - Command: `.venv\Scripts\python.exe -m pytest tests/unit/test_batch4_reference_shipment_dry_run.py -v`
   - Verifies CCPIT reference shipment COO (`26C314120383/00002` marks N/M) against B/L marks N/M -> Passes cleanly with 0 findings.
   - Anomaly injection dry run: Marks conflict correctly triggers `COO_BL_MARKS_MISMATCH` with severity `WARNING`.
   - **Status: 2 passed in 1.82s (100% green).**

3. **Related COO Core Tests (`tests/unit/test_wp2c1_coo.py`):**
   - Command: `.venv\Scripts\python.exe -m pytest tests/unit/test_wp2c1_coo.py -v`
   - **Status: 10 passed in 1.95s (100% green).**

4. **Database Schema Drift Check (`scripts/check_schema_drift.py`):**
   - Command: `python scripts/check_schema_drift.py`
   - **Status: PASSED (0 missing tables, 0 missing columns).**

5. **Flutter Static Analysis (`coo_marks_field.dart`):**
   - Command: `flutter analyze frontend/lib/features/import_documentation/widgets/coo_marks_field.dart`
   - **Result: 5 issues found (4 compile errors, 1 info lint):**
     - `error - The named parameter 'label' is required, but there's no corresponding argument` (line 82)
     - `error - The named parameter 'readOnly' isn't defined` (line 84)
     - `error - The named parameter 'hintText' isn't defined` (line 85)
     - `error - The named parameter 'onChanged' isn't defined` (line 86)
     - `info - Use 'const' with the constructor to improve performance` (line 67)

### e. Frontend Inspection (`coo_marks_field.dart`)
- **Structure & Layout:**
  - Written as a `StatefulWidget` wrapping a card with `Icons.local_shipping_outlined` and bilingual header.
  - Proper RTL / directionality handling (`EdgeInsetsDirectional`).
  - Selection handling: Wrapped with `SelectionArea` for desktop ergonomics.
- **Defects Uncovered:**
  - Calls `CustomTextField` with `readOnly`, `hintText`, and `onChanged`, which are not valid parameters on `CustomTextField`, while omitting the mandatory `label` parameter.
  - Widget is completely disconnected from parent screens (`coo_review_registry_card.dart` / `draft_coo_review_screen.dart`).

### f. Handoff Inspection (`handoff/WP-4C/`)
- `report.md`: Complete summary of motivations, changes, and test results.
- `schema.md`: Accurately details DDL and SQLAlchemy mapped column.
- `messages.json`: Accurately details `COO_BL_MARKS_MISMATCH` with English and Arabic translations.
- `hooks.md`: Highlights integration intention (`bl_marks=sys_snapshot.get("marks_and_numbers") or sys_snapshot.get("shipping_marks")`). However, as revealed in **F-03**, `sys_snapshot` was not connected to extract `marks_and_numbers` from `bl_session`.

---

## 4. Remediation Plan

To transition WP-4C from **APPROVE WITH FIXES** to full **APPROVED** status, apply the following minimal fixes:

1. **Normalizer (`modules/import_documentation/certificate_review_service.py`):**
   Add "AS PER INVOICE" and related reference indicators to `_NO_MARK_INDICATORS`:
   ```python
   _NO_MARK_INDICATORS = {
       "", "NM", "N/M", "N / M", "NOMARKS", "NOMARK", "NO MARKS", "NO MARK",
       "N.M.", "N. M.", "NONE", "NA", "N/A", "NIL", "NOT APPLICABLE",
       "ASPERINVOICE", "AS PER INVOICE", "SEE INVOICE", "AS PER ATTACHED",
       "AS PER BL", "AS PER B/L", "ASPERBL",
   }
   ```
2. **Snapshot Population (`modules/import_documentation/certificate_review_service.py`):**
   In `compare_coo_service`, extract B/L marks into `sys_snapshot`:
   ```python
   sys_marks = None
   if bl_session and isinstance(bl_session.draft_input_data, dict):
       sys_marks = bl_session.draft_input_data.get("marks_and_numbers") or bl_session.draft_input_data.get("shipping_marks")
   elif bl_session and isinstance(bl_session.system_snapshot_data, dict):
       sys_marks = bl_session.system_snapshot_data.get("marks_and_numbers") or bl_session.system_snapshot_data.get("shipping_marks")
   
   # Add to sys_snapshot:
   sys_snapshot["marks_and_numbers"] = sys_marks
   ```
3. **Update Synchronization (`modules/import_documentation/certificate_review_service.py`):**
   In `update_coo_review_service:830-841`, add:
   ```python
   clean.marks_and_numbers = clean.marks_and_numbers or draft_dict.get("marks_and_numbers")
   ```
4. **Missing Value Exemption (`modules/import_documentation/certificate_review_service.py:372`):**
   Add `"marks_and_numbers"` to the optional fields tuple so that an empty Box 6 does not generate a false `DOC_COO_VALUE_NOT_FOUND` discrepancy:
   ```python
   if key in ("exporter_reg_id", "pol", "pod", "marks_and_numbers"):
   ```
5. **Frontend Fix (`frontend/lib/features/import_documentation/widgets/coo_marks_field.dart`):**
   Replace `CustomTextField` invocation with `TextFormField`:
   ```dart
   TextFormField(
     controller: _controller,
     readOnly: widget.readOnly,
     decoration: InputDecoration(
       hintText: isAr ? 'مثال: N/M أو علامات الشحن' : 'e.g. N/M or real marks',
       border: const OutlineInputBorder(),
     ),
     onChanged: (val) {
       widget.onChanged?.call(val.trim().isEmpty ? null : val.trim());
     },
   )
   ```
   And add `const` to `Icons.local_shipping_outlined`.
