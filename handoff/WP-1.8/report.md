# Work Package Report: WP-1.8 ACID to Tax-ID Validation

## A. Current State (Evidence)
- **Files & Symbols**:
  - `modules/common/acid_rules.py:validate_acid_importer_tax_match`: Governs cross-validation between the 19-digit Egyptian Nafeza ACID number and the Egyptian Importer Tax Card Number (بطاقة ضريبية).
  - `modules/cargox/validators.py:CargoXValidators.validate_acid_importer_tax_match`: Static delegate method in CargoX validators module.
  - `modules/import_documentation/validators.py:validate_acid_importer_tax_match`: Module-level delegate function for import documentation validation.
  - `tests/unit/test_acid_rules.py`: Test suite validating matching prefixes, formatting sanitization, non-19-digit ignore behavior, missing tax ID handling, and blocking escalation.
  - `tests/unit/test_acid_tax_validation.py`: Existing regression test suite for ACID tax validation.
- **Rule Baseline**:
  Under Egyptian Customs ACI regulations, the first 9 digits of an issued 19-digit ACID number correspond to the Egyptian importer's tax registration ID (البطاقة الضريبية).
  Previously, the function did not support the explicit `enforce_blocking: bool = False` argument in the signature or delegate layers, nor did it slice `clean_tax_id[:9]` for tax IDs containing branches or suffix digits.

## B. Decision
**Confirmed.**
The cross-validator needed:
1. `validate_acid_importer_tax_match(acid: Optional[str], company_tax_id: Optional[str] = None, enforce_blocking: bool = False)` signature with full sanitization (stripping non-numerics, spaces, hyphens).
2. Slicing comparison `clean_acid[:9] == clean_tax_id[:9]` to tolerate Egyptian branch/extended tax registration inputs.
3. Default non-blocking `WARNING` severity in accordance with standing business guidelines, with configurable escalation to `BLOCKING` via either `enforce_blocking=True` or `ACID_TAX_ID_MISMATCH_SEVERITY="BLOCKING"`.
4. Forwarding `enforce_blocking` through `CargoXValidators` and `modules/import_documentation/validators.py`.
5. Integrator hook specifications for cross-checking across documents and session lifecycle without modifying shared hot files.

## C. Implementation
- **Smallest Clean Changes**:
  1. `modules/common/acid_rules.py`:
     - Added `enforce_blocking: bool = False` parameter to `validate_acid_importer_tax_match`.
     - Compared `acid_prefix = clean_acid[:9]` against `tax_prefix = clean_tax_id[:9]`.
     - If `enforce_blocking=True`, severity is explicitly elevated to `BLOCKING`.
     - Preserved default `WARNING` fallback via `get_acid_tax_mismatch_severity()` when `enforce_blocking=False`.
     - Formatted bilingual descriptive messages in Arabic and English containing the mismatching values.
  2. `modules/cargox/validators.py`:
     - Updated `CargoXValidators.validate_acid_importer_tax_match` to forward `enforce_blocking`.
  3. `modules/import_documentation/validators.py`:
     - Updated `validate_acid_importer_tax_match` to accept and forward `enforce_blocking`.
  4. `handoff/WP-1.8/`:
     - Provided `messages.json` with bilingual keys and severity.
     - Provided `hooks.md` with detailed code snippets for the 5 requested integrator hook points.
     - Provided `schema.md` documenting zero schema modifications.

## D. Tests
- **Test File**: `tests/unit/test_acid_rules.py` (and `tests/unit/test_acid_tax_validation.py`)
- **Coverage**:
  1. `test_matching_prefix_passes`: Verifies clean 19-digit ACID matching 9-digit tax ID returns `None`.
  2. `test_matching_prefix_with_formatting_and_hyphens`: Proves non-numeric characters, spaces, and hyphens are stripped.
  3. `test_matching_prefix_with_extended_tax_id`: Proves tax IDs with branch codes (e.g. 13 digits) pass if first 9 digits match.
  4. `test_mismatch_warns_with_default_warning_severity`: **Negative test** proving mismatch emits `ACID_TAX_ID_MISMATCH` with severity `WARNING`.
  5. `test_non_19_digit_acid_ignored`: Tests non-19-digit strings ("PENDING", "DRAFT", short/long) return `None`.
  6. `test_missing_tax_id_produces_no_finding`: Tests None, empty, whitespace, and non-numeric tax IDs produce no finding.
  7. `test_enforce_blocking_true_raises_severity`: **Negative test** proving `enforce_blocking=True` raises severity to `BLOCKING`.
  8. `test_env_var_raises_severity`: Proves environment configuration `ACID_TAX_ID_MISMATCH_SEVERITY="BLOCKING"` raises severity.
  9. `test_cargox_validator_delegate`: Verifies CargoX delegate behavior for match, warning, and blocking.
  10. `test_import_documentation_validator_delegate`: Verifies import documentation delegate behavior for match, warning, and blocking.
- **Test Execution**:
  `.venv/Scripts/pytest tests/unit/test_acid_rules.py tests/unit/test_acid_tax_validation.py`
  Result: 16 passed in 1.35s.

## E. Risks
- **Backward Compatibility**: Fully backward compatible. Default severity remains `WARNING`, preventing accidental blocking of active import operations.
- **Database Safety**: Zero database schema changes or migrations.
- **Shared File Integrity**: No shared hot files were modified; hook points are provided in `handoff/WP-1.8/hooks.md`.
