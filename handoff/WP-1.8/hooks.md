# WP-1.8 Integrator Hook Points

This document specifies the exact integration hook points where `validate_acid_importer_tax_match` should be invoked by the Integrator across the document workflow pipelines.

Shared Helper Location:
```python
from modules.common.acid_rules import validate_acid_importer_tax_match
```

---

## 1. Invoice vs B/L Cross-Checker
**File:** `modules/smart_document_upload/cross_checker.py`  
**Function:** `cross_check_invoice_vs_bl`  
**Target Location:** In the reconciliation matrix evaluation (around line 145, following Point 1 CHK_ACID and Point 2 CHK_IMPORTER_TAX_ID).

### Snippet:
```python
# ─── Cross-Check: ACID vs Egyptian Importer Tax ID (WP-1.8) ─────────────────
from modules.common.acid_rules import validate_acid_importer_tax_match

target_acid = inv_acid or bl_acid or sys_acid
target_tax = inv_tax or bl_tax or sys_tax

if target_acid and target_tax:
    acid_tax_finding = validate_acid_importer_tax_match(target_acid, target_tax)
    if acid_tax_finding:
        # Default severity is non-blocking WARNING per business policy
        warnings.append(acid_tax_finding["message_ar"])
        issue(
            acid_tax_finding["code"],
            severity="warning" if acid_tax_finding["severity"] == "WARNING" else "critical",
            **acid_tax_finding["params"],
        )
```

---

## 2. Packing List Cross-Check & Ingestion
**File:** `modules/cargox/excel_packing_list_service.py` (and document cross-reconciliation)  
**Target Location:** During packing list header validation or cross-document audit.

### Snippet:
```python
from modules.common.acid_rules import validate_acid_importer_tax_match

# Verify packing list ACID against importer tax ID
pl_acid = getattr(packing_list, "acid_number", None)
company_tax = getattr(company, "tax_id", None) or getattr(company, "vat_id", None)

if pl_acid and company_tax:
    finding = validate_acid_importer_tax_match(pl_acid, company_tax)
    if finding:
        # Record finding to validation report
        validation_findings.append(finding)
```

---

## 3. Certificate of Origin (COO) Audit
**File:** `modules/import_documentation/coo_sequence_rules.py` (or `ai_certificate_parser.py`)  
**Target Location:** In COO compliance and data consistency verification routines.

### Snippet:
```python
from modules.common.acid_rules import validate_acid_importer_tax_match

coo_acid = getattr(coo_data, "acid_number", None)
importer_tax_id = getattr(importer_profile, "tax_id", None)

if coo_acid and importer_tax_id:
    finding = validate_acid_importer_tax_match(coo_acid, importer_tax_id)
    if finding:
        discrepancies.append(finding)
```

---

## 4. ACID Session Management
**File:** `modules/import_documentation/acid_session_service.py`  
**Target Location:** In `create_acid_request` / `update_acid_session`.

### Snippet:
```python
from modules.common.acid_rules import validate_acid_importer_tax_match

if payload.acid_number and company.tax_id:
    finding = validate_acid_importer_tax_match(payload.acid_number, company.tax_id)
    if finding:
        if finding["severity"] == "BLOCKING":
            raise HTTPException(status_code=400, detail=finding["message_ar"])
        # Advisory warning attached to session response
        session_warnings.append(finding)
```

---

## 5. Import File Save / Lifecycle
**File:** `modules/import_files/service.py`  
**Target Location:** In `create_import_file` or `update_import_file` when updating `acid_number` or `company_id`.

### Snippet:
```python
from modules.common.acid_rules import validate_acid_importer_tax_match

if import_file.acid_number and company.tax_id:
    finding = validate_acid_importer_tax_match(import_file.acid_number, company.tax_id)
    if finding:
        logger.warning(
            "Import File #%s ACID Tax mismatch: %s",
            import_file.id,
            finding["message_en"],
        )
        # Store advisory warning in validation_flags / audit trail
```

---

## 6. Shared Catalog Registration (for Integrator)
**File:** `modules/common/system_messages.py`  
**Entry to append under system message catalogs:**
```python
    "ACID_TAX_ID_MISMATCH": {
        "en": "First 9 digits of ACID do not match the Egyptian importer's tax registration ID.",
        "ar": "أول 9 أرقام من رقم القيد الجمركي (ACID) لا تتطابق مع البطاقة الضريبية للشركة المستوردة.",
        "severity": "WARNING",
    },
```
