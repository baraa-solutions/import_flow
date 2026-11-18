# Hooks for WP-4F: Invoice Amount in Words Integration

## Hook 1: Hook into modules/import_documentation/po_reconciliation_service.py
Target file: `modules/import_documentation/po_reconciliation_service.py`
Insertion point: Inside `reconcile_po_and_packing_list(...)` or invoice header validation.

Exact snippet:
```python
# --- WP-4F: Invoice Amount in Words Validation ---
from modules.import_documentation.amount_words_check import check_amount_words

amount_words_text = extracted_invoice_data.get("amount_in_words") or getattr(session, "amount_in_words", None)
if amount_words_text:
    words_finding = check_amount_words(
        numeric_total=session.total_invoice_amount,
        currency=session.currency,
        text=amount_words_text,
        payment_mode=getattr(session, "payment_mode", None),
    )
    if words_finding:
        findings.append(words_finding)
```
