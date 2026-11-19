# Hooks for WP-4G: Packing List Variants Integration

## Hook 1: Hook into modules/import_documentation/po_reconciliation_service.py
Target file: `modules/import_documentation/po_reconciliation_service.py`
Insertion point: Inside `reconcile_po_and_packing_list(...)` where packing items are verified against PO items.

Exact snippet:
```python
# --- WP-4G: Packing Variants Breakdown Sum Validation ---
from modules.import_documentation.packing_variants_service import validate_variant_sums

for pl_item in packing_items:
    variant_finding = validate_variant_sums(pl_item)
    if variant_finding:
        findings.append(variant_finding)
```

## Hook 2: Export model in database/models.py or modules/import_documentation/__init__.py
Target file: `modules/import_documentation/__init__.py`
Insertion point: Bottom of module exports.

Exact snippet:
```python
from modules.import_documentation.packing_list_item_variants_model import PackingListItemVariant
```
