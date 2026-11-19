# Integration Hooks & Call Sites — WP-2A (Draft B/L Review)

## 1. Approval Hook for WP-2C-2 (`on_draft_bl_approved`)

### Exact Location & Trigger Condition
The Draft B/L becomes fully approved when both the importer and customs broker roles reach `Approved` status (`review.importer_approval_status == "Approved"` and `review.broker_approval_status == "Approved"`).
The engine updates stage and status to:
- `review.stage = "Stage 5: Final"`
- `review.status = "FINAL"`

This transition is processed in `modules/import_documentation/draft_bl_service.py` within:
1. `process_dual_approval_service()` (lines ~987-997)
2. `approve_draft_bl_service()` (lines ~1144-1150)

Both execution branches immediately invoke the central workflow coordinator:
`_complete_draft_bl_review_workflow(db: Session, session: DraftBLReviewSession, approved_by: Optional[str] = None)`

### Exact One-Line Call Site for WP-2C-2
In `modules/import_documentation/draft_bl_service.py`, inside `_complete_draft_bl_review_workflow(db, session, approved_by)`:

```python
# --- Insertion Point: inside _complete_draft_bl_review_workflow after lifecycle follow-up ---
# File: modules/import_documentation/draft_bl_service.py
# Function: _complete_draft_bl_review_workflow (around line 573)

from modules.import_documentation.coo_task_service import on_draft_bl_approved  # WP-2C-2
on_draft_bl_approved(db, session)
```

`modules/common/doc_sequence.resolve_on_board_date` automatically queries `session.shipped_on_board_date` directly from `DraftBLReviewSession` to drive the proactive Certificate of Origin request prior to vessel sailing without retrospective effect.

---

## 2. Pydantic Schemas Hook (`modules/import_documentation/schemas.py`)

To expose the WP-2A fields via API request/response models:

### Insertion Point 1: `DraftBLReviewBase` (around line 626)
```python
    # WP-2A Maritime Transit & Issuance
    shipped_on_board_date: Optional[date] = None
    bl_issue_date: Optional[date] = None
    bl_issue_place: Optional[str] = None
    pre_carriage_by: Optional[str] = None
    final_destination: Optional[str] = None
```

### Insertion Point 2: `DraftBLReviewUpdate` (around line 678)
```python
    # WP-2A Maritime Transit & Issuance
    shipped_on_board_date: Optional[date] = None
    bl_issue_date: Optional[date] = None
    bl_issue_place: Optional[str] = None
    pre_carriage_by: Optional[str] = None
    final_destination: Optional[str] = None
```

---

## 3. Frontend Model Hook (`frontend/lib/features/import_documentation/models/import_documentation_model.dart`)

Inside `DraftBLReviewModel`:
```dart
  // WP-2A Maritime Transit & Issuance Fields
  final String? shippedOnBoardDate;
  final String? blIssueDate;
  final String? blIssuePlace;
  final String? preCarriageBy;
  final String? finalDestination;
```

In `fromJson`:
```dart
  shippedOnBoardDate: json['shipped_on_board_date']?.toString(),
  blIssueDate: json['bl_issue_date']?.toString(),
  blIssuePlace: json['bl_issue_place']?.toString(),
  preCarriageBy: json['pre_carriage_by']?.toString(),
  finalDestination: json['final_destination']?.toString(),
```

In `toJson`:
```dart
  'shipped_on_board_date': shippedOnBoardDate,
  'bl_issue_date': blIssueDate,
  'bl_issue_place': blIssuePlace,
  'pre_carriage_by': preCarriageBy,
  'final_destination': finalDestination,
```

---

## 4. Frontend Controller Hook (`frontend/lib/features/import_documentation/widgets/draft_bl_review/draft_bl_controllers.dart`)

Inside `DraftBlControllers`:
```dart
  final onBoardDate = TextEditingController();
  final blIssueDate = TextEditingController();
  final blIssuePlace = TextEditingController();
  final preCarriage = TextEditingController();
  final finalDestination = TextEditingController();

  // In syncExtractedFields(Map<String, dynamic> d):
  if (d['shipped_on_board_date'] != null) onBoardDate.text = d['shipped_on_board_date'].toString();
  if (d['bl_issue_date'] != null) blIssueDate.text = d['bl_issue_date'].toString();
  if (d['bl_issue_place'] != null) blIssuePlace.text = d['bl_issue_place'].toString();
  if (d['pre_carriage_by'] != null) preCarriage.text = d['pre_carriage_by'].toString();
  if (d['final_destination'] != null) finalDestination.text = d['final_destination'].toString();

  // In toDraftFields():
  if (onBoardDate.text.isNotEmpty) fields['shipped_on_board_date'] = onBoardDate.text.trim();
  if (blIssueDate.text.isNotEmpty) fields['bl_issue_date'] = blIssueDate.text.trim();
  if (blIssuePlace.text.isNotEmpty) fields['bl_issue_place'] = blIssuePlace.text.trim();
  if (preCarriage.text.isNotEmpty) fields['pre_carriage_by'] = preCarriage.text.trim();
  if (finalDestination.text.isNotEmpty) fields['final_destination'] = finalDestination.text.trim();
```
