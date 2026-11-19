# Hooks for WP-4C: COO Shipping Marks Integration

## Hook 1: Hook into modules/import_documentation/certificate_review_service.py
Target file: `modules/import_documentation/certificate_review_service.py`
Insertion point: Comparison matrix checks.

Exact snippet:
```python
# --- WP-4C: COO Marks vs B/L Marks Comparison ---
from modules.import_documentation.certificate_review_service import check_coo_bl_marks, normalize_shipping_marks

marks_finding = check_coo_bl_marks(
    coo_marks=draft_fields.get("marks_and_numbers"),
    bl_marks=sys_snapshot.get("marks_and_numbers") or sys_snapshot.get("shipping_marks"),
)
if marks_finding:
    sequence_findings.append(marks_finding)
```
