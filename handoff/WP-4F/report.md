# Zero-Trust Report: WP-4F Invoice Amount in Words

## A. Current State
- Commercial invoice extraction previously captured `total_amount` as a floating point number from lines like `TOTAL: 39820.00 USD` or `TOTAL INVOICE AMOUNT`.
- The amount in words sentence (e.g. `SAY TOTAL USD THIRTY-NINE THOUSAND EIGHT HUNDRED AND TWENTY ONLY.`) was not extracted into structured data, was not stored in the database, and was never verified against the numeric total.

## B. Decision
- **Missing**: Fully missing end-to-end. Implemented extraction, database persistence, value comparison check, and UI field.

## C. Implementation
1. **Model & Schema**:
   - `modules/import_documentation/model.py`: added `amount_in_words` (String 500, nullable) to `POPackingReconciliationSession`.
   - `modules/import_documentation/schemas.py`: updated `POReconciliationSessionBase` and `POReconciliationSessionUpdate`.
2. **Extractor**:
   - `modules/import_documentation/ai_commercial_doc_parser.py`: added regex extraction for "SAY TOTAL ... ONLY" and "AMOUNT IN WORDS" sentences.
3. **Validation Engine**:
   - `modules/import_documentation/amount_words_check.py`: pure function `check_amount_words` using `modules.common.amount_words.parse_amount_words` comparing numeric VALUE, not text.
   - Defaults to `WARNING` severity.
   - Automatically escalates to `CRITICAL` (blocker) when `payment_mode` is LC or CAD (documentary credits where banks reject discrepancies).
4. **UI**:
   - `frontend/lib/features/import_documentation/widgets/po_reconciliation/reconciliation_amount_words_field.dart`: bilingual editable text field with density and design tokens.

## D. Tests Written and Run
- `tests/unit/test_amount_words_check.py`:
  - `test_reference_sentence_parses_to_39820`: Reference invoice 39,820 matches English sentence -> pass (no finding).
  - `test_different_casing_and_punctuation`: Lowercase, commas, variations -> pass.
  - `test_wrong_words_warning`: 43,704 in words vs 39,820 numeric triggers `INV_AMOUNT_WORDS_MISMATCH` (WARNING).
  - `test_cents_handling`: 39,820.50 with fifty cents or 50/100 -> pass; wrong cents -> warning.
  - `test_lc_cad_escalates_to_critical`: LC/CAD elevates severity to CRITICAL.
  - `test_missing_text_no_finding`: Empty/missing text produces no finding.
  - `test_invoice_extractor_extracts_amount_in_words`: Extractor captures sentence from raw text.
- Result: **7 passed in 0.93s** (100% green).

## E. Risks
- None: Column is nullable. If an invoice lacks amount in words, no warning or blocker is generated.
