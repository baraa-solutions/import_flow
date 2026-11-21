# WP-1.4 Hooks: ACID 9-Digit Tax ID Validation Call Sites

## Overview
This document specifies the integration call sites where `validate_acid_importer_tax_match` must be invoked across ImportFlow ERP workflows.

### Function Import
```python
from modules.common.acid_rules import validate_acid_importer_tax_match
```

### Governing Rules
1. **Severity**: Default is `WARNING`. May be elevated to `BLOCKING` via `ACID_TAX_ID_MISMATCH_SEVERITY="BLOCKING"` or `enforce_blocking=True`.
2. **Identification Field**: The ACID prefix (first 9 digits) must be compared **ONLY** against the Egyptian Importer's Tax Registration Number (`tax_id` or `vat_id`). The import card number (`importer_id`) must **NEVER** be compared with the ACID prefix.
3. **No Law Citations**: Code and user-facing messages must never cite law numbers (e.g. Law 207/2020) or legal deadlines.
4. **Extraction Fallback Preserved**: The existing packing-list extraction fallback in `packing_list.py` (~line 65) remains completely unchanged.

---

## Call Sites for Integrator

### 1. Import File Save / Update
- **Target File**: `modules/import_files/service.py`
- **Location**: In `create_import_file` and `update_import_file` when saving `acid_number` or changing `importer_id`/`company_id`.
- **Behavior**: Lookup the company's `tax_id` / `vat_id`. Call `validate_acid_importer_tax_match(acid_number, company.tax_id)`. If finding produced, attach advisory warning to the returned file warnings. If severity is `BLOCKING`, raise `HTTPException(400)`.

### 2. ACID Session Save
- **Target File**: `modules/import_documentation/acid_session_service.py`
- **Location**: In `create_acid_request` and `update_acid_session`.
- **Behavior**: Validate `payload.acid_number` against `company.tax_id`.

### 3. Invoice vs B/L Cross-Check
- **Target File**: `modules/smart_document_upload/cross_checker.py`
- **Location**: In `cross_check_invoice_vs_bl` under document consistency evaluation.
- **Behavior**: Evaluate `validate_acid_importer_tax_match(target_acid, target_tax)`. If mismatch, append `finding["message_ar"]` to `warnings` and issue finding `ACID_TAX_ID_MISMATCH`.

### 4. Packing List Reconciliation
- **Target File**: `modules/cargox/excel_packing_list_service.py` (and document cross-check)
- **Location**: In packing list validation routines.
- **Behavior**: Check extracted packing list ACID against company's `tax_id`. Keep existing extraction fallback in `packing_list.py` untouched.

### 5. Draft B/L Review
- **Target File**: `modules/import_documentation/draft_bl_review_service.py`
- **Location**: In `review_draft_bl_compliance`.
- **Behavior**: Check draft B/L ACID against the importer `tax_id`.

### 6. Certificate of Origin (COO) Review
- **Target File**: `modules/import_documentation/certificate_review_service.py`
- **Location**: In `review_certificate_of_origin`.
- **Behavior**: Verify COO ACID against the importer `tax_id`.
