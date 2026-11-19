# Review Report: WP-4F (Invoice Amount in Words Verification)

**Reviewer:** R-4F  
**Target:** WP-4F (Invoice Amount in Words Verification)  
**Branch:** `feat/batch-4-variants-words-marks`  
**Commit:** `45756bc0e9950cc1c876376332a578f1ad77334e`  
**Date:** 2026-11-19  

---

## 1. Verdict

### **APPROVE WITH FIXES**

The work package successfully implements the end-to-end architecture for extracting, persisting, and validating commercial invoice written amounts in words against numeric totals:
1. **Extraction:** Regex heuristics in `ai_commercial_doc_parser.py` extract "SAY TOTAL ... ONLY" and "AMOUNT IN WORDS" sentences from invoice OCR text.
2. **Numeric-Value Comparison:** `check_amount_words` uses pure-Python `parse_amount_words` to compare numerical values (quantized to 0.01) rather than fragile string matches.
3. **Escalation Rules:** Discrepancies default to `WARNING` and correctly escalate to `CRITICAL` (blocking certification and incrementing `critical_discrepancies_count`) under documentary credit terms (`LC`, `CAD`).
4. **Database Persistence:** The `amount_in_words` column is defined in SQLAlchemy models, Pydantic schemas, and Alembic migration `b4e8a1d7c2f0`. The canonical SQLite database (`sorour_logistics.db`) has 0 schema drift.
5. **System Messages Parity:** Code `INV_AMOUNT_WORDS_MISMATCH` is fully synchronized across Python, JSON, and Flutter Arabic/English message catalogs.
6. **Backend Tests:** All 7 dedicated unit tests pass in 1.62s.

However, **approval is conditioned on resolving 5 findings** (1 High-severity Flutter compilation error and 4 Medium/Low backend edge cases).

---

## 2. Findings Table

| ID | Severity | Component | Finding Description | Impact | Recommended Fix |
|---|---|---|---|---|---|
| **F-01** | **High** | `reconciliation_amount_words_field.dart:95-104` | `CustomTextField` invocation uses invalid parameter names (`readOnly`, `hintText`, `onChanged`) and omits required `label`. | `flutter analyze` reports 4 compile errors and 1 info warning. If imported into any screen, the frontend build fails. | Provide `label`, use `enabled: !widget.readOnly`, `hint: ...`, attach `_controller.addListener` for changes (or use standard `TextFormField`), and add `const` to the icon. |
| **F-02** | **Medium** | `amount_words_check.py:48-52` | `Decimal(str(numeric_total))` throws `InvalidOperation` when `numeric_total` is passed as a string with commas (e.g. `"39,820.00"`). Caught by generic `except Exception: return None`. | Validation silently skips (returns `None`), bypassing invoice mismatch checks completely even for blatant fraud or discrepancy. | Sanitize commas before casting: `str(numeric_total).replace(",", "").strip()`. |
| **F-03** | **Medium** | `amount_words.py:318,325` | Currency subunit `"fils"` (e.g. KWD, BHD, AED, IQD, JOD) is omitted from subunit regex patterns. | Phrases like `"Fifty Dinars and 500 fils"` parse as `550` or `5500` instead of a decimal subunit (e.g., `50.500`). | Add `fils` (and Arabic `فلس`) to `digit_cents` and `word_cents` regex patterns in `modules/common/amount_words.py`. |
| **F-04** | **Low** | `ai_commercial_doc_parser.py:209` | OCR regex `[^\n\r.]+?` halts when currency or entity names contain dots (e.g. `"SAY TOTAL U.S. DOLLARS ..."` or `"U.S.D."`), or multiline wrapped text with fractions (`"50/100"`). | Fails to extract the amount in words from commercial invoices featuring dotted acronyms or multiline fractional cents. | Allow dots within abbreviations in regex, e.g. `(?:U\.S\.\s*DOLLARS|USD|EUR|EGP|[A-Z]{3})` and allow `\d{1,2}/\d{2,3}` in multiline text. |
| **F-05** | **Low** | `ai_commercial_doc_parser.py:209` | Arabic OCR extraction only matches `فقط وقدره...`, ignoring common invoice prefixes like `المبلغ بالحروف:` or `القيمة بالحروف:`. | Arabic invoices without `وقدره` will not auto-populate `amount_in_words`. | Expand Arabic regex branch to include `(?:فقط\s+وقدره|(?:المبلغ|القيمة)\s+بالحروف[:\s]+)[^\n\r]+(?:لا\s+غير)?`. |

---

## 3. Detailed Checklist Evaluation

### a. Correctness (Extraction of "SAY TOTAL ... ONLY")
- **Implementation:** `modules/import_documentation/ai_commercial_doc_parser.py:207-215`
  ```python
  m_words = re.search(
      r'(?:SAY\s+TOTAL\s+(?:[A-Z]{3}\s+)?[^\n\r.]+?\s+ONLY\.?|AMOUNT\s+IN\s+WORDS[:\s]+[^\n\r]+|TOTAL\s+IN\s+WORDS[:\s]+[^\n\r]+|فقط\s+وقدره[^\n\r]+(?:لا\s+غير)?|SAY\s+[A-Z\s\-]+?\s+ONLY\.?)',
      raw_text,
      re.IGNORECASE,
  )
  if m_words:
      parsed["amount_in_words"] = m_words.group(0).strip()
  ```
- **Evaluation:**
  - Standard reference string: `"SAY TOTAL USD THIRTY-NINE THOUSAND EIGHT HUNDRED AND TWENTY ONLY."` extracts cleanly.
  - Case insensitivity: Handles mixed and lowercase sentences (`re.IGNORECASE`).
  - Edge cases uncovered:
    - Dot truncation: `"SAY TOTAL U.S. DOLLARS ..."` aborts at `U.` because of `[^\n\r.]+?` (Finding **F-04**).
    - Multiline fractions: Sentences spanning newlines with `50/100` are dropped (Finding **F-04**).
    - Arabic headers: Only `فقط وقدره` is captured; headers like `المبلغ بالحروف:` are dropped (Finding **F-05**).

---

### b. Parsing & Comparison (`check_amount_words` & `parse_amount_words`)
- **Implementation:**
  - `modules/import_documentation/amount_words_check.py`
  - `modules/common/amount_words.py`
- **Evaluation:**
  - Value vs Text: Correctly converts words to numeric `Decimal` representation before comparison, tolerating case, punctuation, and linguistic filler words (`AND`, `ONLY`, `فقط`, `لا غير`).
  - Tolerance: `diff = abs(expected_val - parsed_val) > Decimal("0.009")` guarantees precise cents comparison.
  - Subunits:
    - `cents` / `cts` / `سنت`: Supported.
    - `pence`: Supported.
    - `piastres` / `قرش`: Supported.
    - `50/100` fractions: Supported.
    - `fils`: **Missing** (Finding **F-03**).
  - String format vulnerability: Formatted strings like `"39,820.00"` cause `InvalidOperation` and bypass the check (Finding **F-02**).

---

### c. Severity & Escalation (WARNING vs CRITICAL under LC/CAD)
- **Implementation:** `modules/import_documentation/amount_words_check.py:61-75`
  ```python
  if diff > Decimal("0.009"):
      is_strict_payment = False
      if payment_mode:
          pm = str(payment_mode).upper().strip()
          if any(k in pm for k in ("LC", "L/C", "CAD", "LETTER_OF_CREDIT", "CASH_AGAINST_DOCUMENTS", "DOCUMENTARY")):
              is_strict_payment = True

      severity = "CRITICAL" if is_strict_payment else "WARNING"
  ```
- **Evaluation:**
  - Default: Evaluates to `WARNING` with actionable suggestions to confirm with supplier.
  - Escalation: Documentary credits (`LC`, `L/C`, `CAD`, `LETTER_OF_CREDIT`, `CASH_AGAINST_DOCUMENTS`, `DOCUMENTARY`) escalate to `CRITICAL`.
  - Service Integration: `modules/import_documentation/po_reconciliation_service.py:488-495`
    - Under `CRITICAL`: Increments `critical_discrepancies_count` and sets `is_safe_for_certification = False` (blocks certification gate).
    - Under `WARNING`: Increments `warning_discrepancies_count` without blocking certification.

---

### d. Persistence (`amount_in_words` on `po_packing_reconciliation_sessions`)
- **Model:** `modules/import_documentation/model.py:629`
  `amount_in_words: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)`
- **Schemas:** `modules/import_documentation/schemas.py:1167, 1196`
  Included in `POReconciliationSessionBase` and `POReconciliationSessionUpdate`.
- **Migration:** `alembic/versions/b4e8a1d7c2f0_batch4_variants_words_marks.py`
  Adds `amount_in_words VARCHAR(500) NULL` with reversible downgrade.
- **Active Database Verification:**
  - Direct PRAGMA check on `sorour_logistics.db`: `amount_in_words` column verified present (`True`).
  - Schema drift script: `python scripts/check_schema_drift.py` returned:
    `OK: no drift (7 intentional diffs ignored) (db=sorour_logistics.db, rev=31d07e809725 == head=31d07e809725)`
    `Missing columns in DB: 0, Missing tables: 0`.
- **Auto-population:** `po_reconciliation_service.py:650-651` automatically populates `schema.amount_in_words` from `schema.extracted_invoice_data` upon session creation.

---

### e. Tests Run and Results

1. **Unit Test Suite (`tests/unit/test_amount_words_check.py`):**
   - Command: `.venv/Scripts/python.exe -m pytest tests/unit/test_amount_words_check.py -v`
   - Output:
     ```text
     tests\unit\test_amount_words_check.py::test_reference_sentence_parses_to_39820 PASSED [ 14%]
     tests\unit\test_amount_words_check.py::test_different_casing_and_punctuation PASSED [ 28%]
     tests\unit\test_amount_words_check.py::test_wrong_words_warning PASSED [ 42%]
     tests\unit\test_amount_words_check.py::test_cents_handling PASSED [ 57%]
     tests\unit\test_amount_words_check.py::test_lc_cad_escalates_to_critical PASSED [ 71%]
     tests\unit\test_amount_words_check.py::test_missing_text_no_finding PASSED [ 85%]
     tests\unit\test_amount_words_check.py::test_invoice_extractor_extracts_amount_in_words PASSED [100%]

     ============================== 7 passed in 1.62s ==============================
     ```
   - Result: **7 passed, 0 failed (100% green)**.

2. **Batch 4 Reference Shipment Dry Run (`tests/unit/test_batch4_reference_shipment_dry_run.py`):**
   - Command: `.venv/Scripts/python.exe -m pytest tests/unit/test_batch4_reference_shipment_dry_run.py -v`
   - Result: **2 passed in 0.99s**.

3. **Active Database Schema Drift (`scripts/check_schema_drift.py`):**
   - Command: `.venv/Scripts/python.exe scripts/check_schema_drift.py`
   - Result: **Exit Code 0 (0 missing columns, 0 missing tables)**.

---

### f. Frontend Inspection (`reconciliation_amount_words_field.dart`)
- **File:** `frontend/lib/features/import_documentation/widgets/po_reconciliation/reconciliation_amount_words_field.dart`
- **Static Analysis Execution:**
  - Command: `flutter analyze frontend/lib/features/import_documentation/widgets/po_reconciliation/reconciliation_amount_words_field.dart`
  - Output:
    ```text
       info - Use 'const' with the constructor to improve performance. Try adding the 'const' keyword to the constructor invocation - reconciliation_amount_words_field.dart:73:17 - prefer_const_constructors
      error - The named parameter 'label' is required, but there's no corresponding argument. Try adding the required argument - reconciliation_amount_words_field.dart:95:13 - missing_required_argument
      error - The named parameter 'readOnly' isn't defined. Try correcting the name to an existing named parameter's name, or defining a named parameter with the name 'readOnly' - reconciliation_amount_words_field.dart:97:15 - undefined_named_parameter
      error - The named parameter 'hintText' isn't defined. Try correcting the name to an existing named parameter's name, or defining a named parameter with the name 'hintText' - reconciliation_amount_words_field.dart:98:15 - undefined_named_parameter
      error - The named parameter 'onChanged' isn't defined. Try correcting the name to an existing named parameter's name, or defining a named parameter with the name 'onChanged' - reconciliation_amount_words_field.dart:101:15 - undefined_named_parameter

    5 issues found.
    ```
- **Root Cause:**
  `CustomTextField` in `frontend/lib/core/widgets/custom_text_field.dart` requires `label`, accepts `hint` (not `hintText`), uses `enabled` (not `readOnly`), and has no `onChanged` property.
- **Resolution:**
  See Section 4 below for the exact drop-in fix.

---

### g. Handoff Inspection (`handoff/WP-4F/`)
- **`handoff/WP-4F/report.md`:** Comprehensive, clearly explains current state, architectural decisions, implementation steps, and test results.
- **`handoff/WP-4F/hooks.md`:** Accurately documents integration into `po_reconciliation_service.py` (which was also directly committed into the codebase).
- **`handoff/WP-4F/messages.json`:** Defines message code `INV_AMOUNT_WORDS_MISMATCH` with English and Arabic translations.
- **`handoff/WP-4F/schema.md`:** Documents the `ALTER TABLE` DDL statement and model attributes.
- **Catalog Verification:** Synchronized across:
  - `modules/common/system_messages.py:1130`
  - `docs/system_message_codes.json:2696`
  - `frontend/lib/core/localization/system_messages/system_message_catalog_ar.dart:1022`
  - `frontend/lib/core/localization/system_messages/system_message_catalog_en.dart:1022`

---

## 4. Recommended Actionable Fixes

### Fix 1: Frontend Widget (`reconciliation_amount_words_field.dart`)
Replace lines 28-51 and 94-106 with:
```dart
class _ReconciliationAmountWordsFieldState
    extends State<ReconciliationAmountWordsField> {
  late TextEditingController _controller;

  @override
  void initState() {
    super.initState();
    _controller = TextEditingController(text: widget.initialAmountInWords ?? '');
    _controller.addListener(_handleTextChange);
  }

  void _handleTextChange() {
    final val = _controller.text.trim();
    widget.onChanged?.call(val.isEmpty ? null : val);
  }

  @override
  void didUpdateWidget(covariant ReconciliationAmountWordsField oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.initialAmountInWords != widget.initialAmountInWords &&
        _controller.text != (widget.initialAmountInWords ?? '')) {
      _controller.text = widget.initialAmountInWords ?? '';
    }
  }

  @override
  void dispose() {
    _controller.removeListener(_handleTextChange);
    _controller.dispose();
    super.dispose();
  }
```
And replace lines 71-77 and 94-105 with:
```dart
                const Icon(
                  Icons.format_quote_rounded,
                  size: 18,
                  color: AppTheme.cobalt,
                ),
...
            CustomTextField(
              controller: _controller,
              label: isAr ? 'المبلغ بالحروف' : 'Amount in Words',
              enabled: !widget.readOnly,
              hint: isAr
                  ? 'مثال: SAY TOTAL USD THIRTY-NINE THOUSAND EIGHT HUNDRED TWENTY ONLY'
                  : 'e.g. SAY TOTAL USD THIRTY-NINE THOUSAND EIGHT HUNDRED TWENTY ONLY',
            ),
```

---

### Fix 2: Decimal Comma Handling (`amount_words_check.py:48-52`)
```python
    try:
        raw_numeric = str(numeric_total).replace(",", "").strip()
        expected_val = Decimal(raw_numeric).quantize(Decimal("0.01"))
    except Exception:
        return None
```

---

### Fix 3: Add "fils" to Subunits (`modules/common/amount_words.py:318,325,341`)
```python
    # Pattern: digit cents (e.g. 50 cents, 500 fils)
    if cents_val == Decimal("0"):
        digit_cents = re.search(r"\b(\d{1,3})\s*(?:cents?|cts?|piastres?|pence|fils?|سنت|قرش|فلس)\b", t)
        if digit_cents:
            raw_c = Decimal(digit_cents.group(1))
            cents_val = (raw_c / Decimal("1000")) if "fil" in digit_cents.group(0) else (raw_c / Decimal("100"))
            t = t[:digit_cents.start()] + " " + t[digit_cents.end():]
```

---

### Fix 4: OCR Acronym and Arabic Regex Hardening (`ai_commercial_doc_parser.py:208-212`)
```python
    m_words = re.search(
        r'(?:SAY\s+TOTAL\s+(?:(?:U\.S\.D?\.?|USD|EUR|EGP|[A-Z]{3})\s+)?[^\n\r]+?\s+ONLY\.?|'
        r'AMOUNT\s+IN\s+WORDS[:\s]+[^\n\r]+|TOTAL\s+IN\s+WORDS[:\s]+[^\n\r]+|'
        r'(?:فقط\s+وقدره|(?:المبلغ|القيمة)\s+بالحروف[:\s]+)[^\n\r]+(?:لا\s+غير)?|'
        r'SAY\s+[A-Za-z0-9\s\-.,/]+?\s+ONLY\.?)',
        raw_text,
        re.IGNORECASE,
    )
```

---

## 5. Summary Conclusion

WP-4F establishes a rock-solid, zero-trust foundation for Commercial Invoice Amount in Words validation. The backend logic, database schema, migration, system message catalogs, and unit tests are complete and verified against the canonical database. Once the frontend `CustomTextField` invocation is aligned and the numeric comma parsing guard is applied, this feature will be fully ready for production release.
