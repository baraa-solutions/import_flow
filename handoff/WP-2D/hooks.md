# WP-2D Integration Hooks Specification

This document details the exact snippets and insertion points for shared hot files and models, to be applied by the Integrator during merge.

---

## 1. Schema Hook: `modules/import_documentation/schemas.py`

### File
`modules/import_documentation/schemas.py`

### Insertion Point
Inside `class BankingDocumentResponse(BankingDocumentBase):` after `blockers: List[str] = []` (~ line 128).

### Exact Code
```python
    timeline: Optional[Dict[str, Any]] = None
    sequence_findings: List[Dict[str, Any]] = []
```

---

## 2. Schema Hook: `modules/bank_form4/schemas.py`

### File
`modules/bank_form4/schemas.py`

### Insertion Point
Inside `class BankForm4Response(LegacyRowTolerantModel):` before `model_config` (~ line 94).

### Exact Code
```python
    timeline: Optional[Dict[str, Any]] = None
    sequence_findings: List[Dict[str, Any]] = []
```

---

## 3. Frontend Model Hook: `frontend/lib/features/import_documentation/models/import_documentation_model.dart`

### File
`frontend/lib/features/import_documentation/models/import_documentation_model.dart`

### Insertion Point
Inside `class BankingDocumentModel`:
1. In field declarations:
```dart
  final Map<String, dynamic>? timeline;
```
2. In constructor:
```dart
  this.timeline,
```
3. In `fromJson` factory:
```dart
  timeline: json['timeline'] as Map<String, dynamic>?,
```

---

## 4. Shared Sequence Helpers Hook: `modules/common/doc_sequence.py`

### File
`modules/common/doc_sequence.py`

### Verified Exported Functions
The following helpers are actively used by Bank Form 4 sequence evaluation:
- `resolve_final_docs_approval_date(db: Session, import_file_id: int) -> Optional[date]`
- `resolve_on_board_date(db: Session, import_file_id: int) -> Optional[date]`
- `is_before(a, b) -> Optional[bool]`
- `parse_flexible_date(val) -> Optional[date]`

---

## 5. Router Optional Endpoint Hook (If standalone timeline API endpoint is desired): `modules/bank_form4/router.py`

### File
`modules/bank_form4/router.py`

### Exact Code
```python
@router.get(
    "/{form4_id}/timeline",
    response_model=dict,
    summary="Get read-only milestone timeline and sequence validation for Bank Form 4",
)
def get_bank_form4_timeline(
    form4_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    service = BankForm4Service(db)
    return service.get_record_timeline(form4_id)
```
