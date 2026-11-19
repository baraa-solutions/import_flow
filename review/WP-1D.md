# Review Report: WP-1D (EXW Blank Freight Warning & Accrual)

**Reviewer:** R-1D  
**Target:** WP-1D (EXW Blank Freight Warning & Accrual)  
**Branch:** `feat/batch-4-variants-words-marks`  
**Commit:** `6e3696342b33259db2a25dc94fd881bb7dad05f6` (and integrator updates in `e1e932cb`)  
**Date:** 2026-11-19  

---

## 1. Verdict

### **APPROVE WITH FIXES**

The implementation of **WP-1D** successfully fulfills the functional and architectural requirements for EXW blank freight validation and estimated accrual synchronization:
1. **Business Decision Compliance:** Ocean freight accrual for buyer-pays incoterms (EXW, FCA, FAS, FOB) resolves **strictly** from awarded RFQs (`FreightRFQRequest` -> winning `FreightQuotationItem`) or confirmed bookings (`ShipmentBooking`), is explicitly flagged as `is_estimated = True` (`invoice_number: "EST-FRT-ACCRUAL"`), and **never invents figures** or fallback percentages when unquoted.
2. **Rule Implementation:** `XCHK_EXW_FREIGHT_BLANK` warning is correctly triggered in `cross_checker.py` and `exw_freight_rules.py` when an importer-pays incoterm has a blank/unstated freight section on the Bill of Lading and no actual freight invoice is recorded in the system.
3. **Auto-Replacement / Clearing:** The arrival of an actual freight invoice (either in `existing_expenses` or `LogisticsServiceInvoice`) or a switch to a seller-pays incoterm (CIF, CFR) cleanly auto-replaces/clears the estimated accrual line.
4. **Test Suite:** All 10 dedicated unit tests in `tests/unit/test_exw_freight_accrual.py` pass (100% green). The Batch 1 E2E reference shipment integration test (`tests/integration/test_batch1_reference_shipment_e2e.py`) passes.
5. **Zero Schema Migrations:** Correctly reuses existing models without requiring DDL alterations.

However, **one blocking catalog test failure** and **three minor code polish issues** were identified during comprehensive code inspection.

---

## 2. Findings Table

| ID | Severity | Component | Finding Description | Impact | Recommended Fix |
|---|---|---|---|---|---|
| **F-01** | **Medium** | `modules/common/system_messages.py:1810` vs `modules/smart_document_upload/cross_checker.py:26` | Trailing period mismatch: `sm.CATALOG['XCHK_EXW_FREIGHT_BLANK']['note']` in `system_messages.py` ends with a period (`...registered.`), whereas `XCHK_TEMPLATES_EN` in `cross_checker.py`, `exw_freight_rules.py`, and `handoff/WP-1D/messages.json` end without a period (`...registered`). | Fails contract consistency test `tests/unit/test_review_wave_codes.py::test_cross_check_templates_match_the_catalog`. (Note: all other `XCHK_` issue templates in `system_messages.py` do not have a trailing period). | Remove trailing period in `system_messages.py` (and corresponding `frontend/.../system_message_catalog_en.dart:533`) to conform with the `XCHK_` convention. |
| **F-02** | **Low** | `modules/smart_document_upload/cross_checker.py:321` | When `freight_term` is blank but `has_freight_invoice` is `True`, `check_blank_freight` returns `None`, causing `incoterm_details` to format as: `f"شرط التعاقد {incoterm} متوافق مع سداد النولون في الوصول ()."`, displaying empty parentheses `()`. | Aesthetic flaw in the cross-check results matrix details string when an invoice exists for blank B/L freight. | If `freight_term` is blank/empty but `has_frt_inv` is `True`, set `incoterm_details = f"شرط التعاقد {incoterm} يستوجب سداد المشتري للنولون ومسجل فاتورة شحن بالنظام."` |
| **F-03** | **Low** | `modules/financial_settlement/exw_freight_accrual.py:121` | In `has_actual_freight_invoice`: for object-based expenses (non-dict), `getattr(exp, "invoice_no", "")` only inspects `invoice_no` but not `invoice_number`. | If expense objects expose `.invoice_number` instead of `.invoice_no`, the function could misidentify `EST-FRT-ACCRUAL`. | Use `str(getattr(exp, "invoice_number", None) or getattr(exp, "invoice_no", "")).upper()`. |
| **F-04** | **Low** | `modules/financial_settlement/exw_freight_accrual.py:64,102` | Bare `except Exception: pass` in `resolve_awarded_freight_estimate` silences all exceptions unconditionally without debug logging. | Could mask operational issues (such as DB session timeouts or model schema drift) during troubleshooting. | Add `logger.debug("Failed to resolve awarded quote for file %s: %s", import_file_id, exc)` before pass. |

---

## 3. Detailed Checklist Evaluation

### a. Business Decision: EXW Freight Accrual Resolution & Labeling
- **Strict Awarded Source Check:**
  - `resolve_awarded_freight_estimate(db, import_file_id)` inspects:
    1. Active `FreightRFQRequest` with non-null `selected_quotation_id` -> queries winning `FreightQuotationItem` (`ocean_freight_cost` or `total_cost`).
    2. Active `ShipmentBooking` -> checks `total_freight_cost_usd`, `original_freight_cost_usd`, or `cost_charges_data` freight items.
  - If neither source has a confirmed cost > 0, returns `None`.
- **Never Invents Figures:**
  - In `sync_exw_freight_accrual`:
    ```python
    awarded = resolve_awarded_freight_estimate(db, import_file_id)
    if not awarded:
        # Never fabricate numbers!
        return [item for item in existing_expenses if not _is_estimated_freight(item)]
    ```
    If no awarded quote exists, no synthetic accrual line is created; existing expenses remain untouched.
- **Estimated Flagging:**
  - Accrual items are created with:
    - `invoice_number: "EST-FRT-ACCRUAL"`
    - `category: "Freight"`, `bucket: "Freight"`
    - `is_estimated: True`
    - `notes: "ESTIMATED ocean freight accrual from awarded quote/booking"`
  - When updating an existing estimated line, `is_estimated: True` is preserved.

### b. Rule: `XCHK_EXW_FREIGHT_BLANK` Warning Trigger
- **Condition Validation:**
  - Evaluates `modules.common.incoterm_freight_rules.blank_freight_with_importer_pays(incoterm, freight_term)`:
    - Importer-pays incoterms: `EXW`, `FCA`, `FAS`, `FOB`.
    - Blank representations: `""`, `"—"`, `"-"`, `"--"`, `"---"`, `"BLANK"`, `"NONE"`, `"NULL"`, `"N/A"`, `"NOT SPECIFIED"`, `"NOT DECLARED"`, `"UNDEFINED"`, `"EMPTY"`, `"AS ARRANGED"`, and `None`.
- **Warning Suppression with Actual Invoice:**
  - When `has_freight_invoice=True`, `check_blank_freight` returns `None`.
- **Cross Checker Integration:**
  - In `modules/smart_document_upload/cross_checker.py`:
    - Reads `has_frt_inv = bool(sys_d.get("has_freight_invoice", False))`.
    - Dispatches `issue(blank_finding["code"], blank_finding["severity"], **blank_finding["params"])`.
    - Appends Arabic message to `warnings`.
    - Sets matrix status to `WARNING`, `match_status = "MISMATCH_MINOR"`, `severity = "WARNING"`.

### c. Auto-Replacement / Clearing of Accrual Line
- **Detection of Actual Invoices:**
  - `has_actual_freight_invoice(db, import_file_id, existing_expenses)`:
    - Scans `existing_expenses` for non-estimated items with category/bucket/category_code containing `freight`.
    - Queries `LogisticsServiceInvoice` in the database where `shipment_id == import_file_id`, `partner_type == "freight"`, and `is_active == True`.
- **Clearing Behavior:**
  - When `actual_exists` is `True` or incoterm is not in `IMPORTER_PAYS_FREIGHT` (e.g. CIF, CFR):
    - Purges any line where `is_estimated == True` and `invoice_number == "EST-FRT-ACCRUAL"`.
    - Retains the real actual invoice line intact.

### d. Tests Run and Results

1. **Dedicated Unit Tests (`tests/unit/test_exw_freight_accrual.py`):**
   - Command: `.venv/Scripts/python.exe -m pytest tests/unit/test_exw_freight_accrual.py -v`
   - Output:
     ```text
     tests/unit/test_exw_freight_accrual.py::test_check_blank_freight_exw_blank_emits_warning PASSED
     tests/unit/test_exw_freight_accrual.py::test_check_blank_freight_exw_with_actual_invoice_silent PASSED
     tests/unit/test_exw_freight_accrual.py::test_check_blank_freight_exw_collect_silent PASSED
     tests/unit/test_exw_freight_accrual.py::test_check_blank_freight_cif_blank_silent PASSED
     tests/unit/test_resolve_awarded_freight_estimate_from_rfq PASSED
     tests/unit/test_resolve_awarded_freight_estimate_from_booking PASSED
     tests/unit/test_sync_exw_freight_accrual_generates_line_when_awarded PASSED
     tests/unit/test_sync_exw_freight_accrual_auto_replaces_on_actual_invoice PASSED
     tests/unit/test_sync_exw_freight_accrual_no_quote_never_fabricates PASSED
     tests/unit/test_sync_exw_freight_accrual_cif_nothing_created PASSED
     ============================== 10 passed in 1.50s ==============================
     ```

2. **Batch 1 Reference Shipment Integration Test (`tests/integration/test_batch1_reference_shipment_e2e.py`):**
   - Command: `.venv/Scripts/python.exe -m pytest tests/integration/test_batch1_reference_shipment_e2e.py -v`
   - Output:
     ```text
     tests/integration/test_batch1_reference_shipment_e2e.py::test_batch1_e2e_reference_shipment_full_workflow PASSED
     ============================== 1 passed in 1.98s ==============================
     ```

3. **Related Regression & Cross Check Suites:**
   - `tests/unit/test_incoterms_matrix.py`: **16 passed in 2.47s**
   - `tests/unit/test_invoice_bl_cross_checker.py`: **4 passed in 2.38s**
   - `tests/unit/test_system_messages_catalog.py`: **1210 passed in 8.31s**

4. **Review Wave Code Parity Check (`tests/unit/test_review_wave_codes.py`):**
   - Command: `.venv/Scripts/python.exe -m pytest tests/unit/test_review_wave_codes.py -k "test_cross_check_templates_match_the_catalog" -v`
   - Result: **FAILED** due to trailing period mismatch on `XCHK_EXW_FREIGHT_BLANK` (Documented in **F-01**).

### e. Codebase Files Inspected
- `modules/smart_document_upload/exw_freight_rules.py` (57 lines): Clean standalone rule module.
- `modules/financial_settlement/exw_freight_accrual.py` (218 lines): Pure sync service, zero side-effects.
- `modules/smart_document_upload/cross_checker.py`: Hook cleanly inserted in Section 7 (Incoterms vs Freight Terms).
- `modules/common/incoterm_freight_rules.py`: Shared sets `IMPORTER_PAYS_FREIGHT` and `_BLANK_FREIGHT_TERMS`.
- `modules/common/system_messages.py`: Line 1810 catalog entry.
- `frontend/lib/core/localization/system_messages/system_message_catalog_en.dart`: Line 533 catalog entry.
- `docs/system_message_codes.json`: Code definition and param mapping.

### f. Handoff Inspection (`handoff/WP-1D/`)
- `report.md`: Clear audit background, decisions, and risk mitigation strategies.
- `hooks.md`: Correct insertion points for `cross_checker.py`.
- `messages.json`: Bilingual message definitions with `warning` severity.
- `schema.md`: Correctly notes no database migrations required.

---

## 4. Recommended Fixes

### Fix for F-01: Remove Trailing Period to Restore Catalog Parity

In `modules/common/system_messages.py` line 1810:
```diff
     "XCHK_EXW_FREIGHT_BLANK": {
-        "note": "Incoterm is {incoterm} (buyer pays freight) but B/L freight section is blank and no freight invoice is registered.",
+        "note": "Incoterm is {incoterm} (buyer pays freight) but B/L freight section is blank and no freight invoice is registered",
     },
```

In `frontend/lib/core/localization/system_messages/system_message_catalog_en.dart` line 533:
```diff
     'XCHK_EXW_FREIGHT_BLANK': {
-      'note': 'Incoterm is {incoterm} (buyer pays freight) but B/L freight section is blank and no freight invoice is registered.',
+      'note': 'Incoterm is {incoterm} (buyer pays freight) but B/L freight section is blank and no freight invoice is registered',
     },
```

### Fix for F-02: Polish Matrix Details String for Blank B/L with Invoice

In `modules/smart_document_upload/cross_checker.py` lines 320-324:
```diff
             if blank_finding:
                 warnings.append(blank_finding["message_ar"])
                 issue(blank_finding["code"], blank_finding["severity"], **blank_finding["params"])
                 incoterm_details = f"⚠️ تنبيه: شرط التعاقد {incoterm} يستوجب سداد المشتري للنولون ولكن خانة النولون بالبوليصة فارغة ولم تسجل فاتورة شحن."
+            elif has_frt_inv and not freight_term:
+                incoterm_details = f"شرط التعاقد {incoterm} يستوجب سداد المشتري للنولون ومسجل فاتورة شحن بالنظام."
             else:
                 incoterm_details = f"شرط التعاقد {incoterm} متوافق مع سداد النولون في الوصول ({freight_term})."
```

### Fix for F-03: Dual Invoice Key Check for Expense Objects

In `modules/financial_settlement/exw_freight_accrual.py` line 121:
```diff
-            inv_no = str(exp.get("invoice_number") or exp.get("invoice_no") if isinstance(exp, dict) else getattr(exp, "invoice_no", "")).upper()
+            inv_no = str(exp.get("invoice_number") or exp.get("invoice_no") if isinstance(exp, dict) else (getattr(exp, "invoice_number", None) or getattr(exp, "invoice_no", ""))).upper()
```

---

## 5. Conclusion

WP-1D adheres strictly to domain and financial rules:
- **Never fabricates numbers.**
- **Labels estimates explicitly as `is_estimated = True`.**
- **Triggers `XCHK_EXW_FREIGHT_BLANK` warning as expected.**
- **Auto-replaces accruals seamlessly when actual invoices arrive.**

Once the minor punctuation mismatch (**F-01**) is corrected, all catalog integrity tests will pass cleanly across the entire system.
