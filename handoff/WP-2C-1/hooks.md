# Integration Hooks & Call Sites — WP-2C-1 (Certificate of Origin)

## 1. Sequence Rules Module
Pure validation logic for retrospective detection and C4 date sequence rules lives in `modules/import_documentation/coo_sequence_rules.py`.

## 2. Certificate Review Service Integration
In `modules/import_documentation/certificate_review_service.py`:
- `compare_coo_service()` imports `detect_retrospective_issuance`, `validate_coo_date_sequence`, and `match_hs_heading`.
- Evaluates retrospective issuance against `modules.common.doc_sequence.resolve_on_board_date`.
- Links proactively to smart tasks for COO requests via `getattr(coo_task, 'task_id', None)`.
- Returns `is_issued_retrospectively` and `sequence_findings` in the comparison response payload.

## 3. Frontend Updates (`draft_coo_review_screen.dart`)
- Retrospective badge displayed on COO review card:
  - If `is_issued_retrospectively` is true, displays informational banner:
    "تم إصدار الشهادة بأثر رجعي (بعد الإبحار). تقبلها الجمارك، ويفضل استخراجها قبل الإبحار بناءً على مسودة البوليصة."
  - Displays link/button to view the associated COO request task if present.
