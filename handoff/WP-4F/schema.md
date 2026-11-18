# Schema Changes: WP-4F Invoice Amount in Words

## Table: po_packing_reconciliation_sessions
Adds nullable column `amount_in_words` to store the declared amount in words from the final commercial invoice.

```sql
ALTER TABLE po_packing_reconciliation_sessions ADD COLUMN amount_in_words VARCHAR(500) NULL;
```

### Model Reference
- File: `modules/import_documentation/model.py`
- Model: `POPackingReconciliationSession`
- Column: `amount_in_words = mapped_column(String(500), nullable=True)`
- Backward compatibility: Fully nullable, default NULL.
