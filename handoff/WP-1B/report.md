# WP-1B Report: Originals Collection — Full-Set B/L Tracking

## A. Current State (Evidence)
- `modules/original_documents_collection/schemas.py`: `OriginalDocumentItem` (lines 74-87) tracked binary `is_received` and `is_verified` flags, but had no concept of multiple copies, `originals_issued`, per-copy tracking rows, or electronic/CargoX suppression.
- `modules/original_documents_collection/service.py`: Populated documents with static lists and had no validation checking whether the full set of original B/Ls was received prior to the delivery order step.
- Frontend: `original_docs_dossier_table.dart` had no subtitle or count badge showing "X of Y originals received".

## B. Decision
- **Missing**. Implemented full-set B/L tracking, per-copy breakdown, electronic/CargoX suppression, `ORIG_BL_SET_INCOMPLETE` warning rule, and UI presentation.

## C. Implementation
1. **Schemas (`modules/original_documents_collection/schemas.py`)**:
   - Added `BLOriginalCopyRow` (copy_number, courier_awb, sent_date, received_date, received_by, is_received).
   - Added to `OriginalDocumentItem`: `originals_issued`, `originals_received_count`, `original_copies`, `is_electronic`, `electronic_platform`.
   - Added `bl_originals_finding` and `bl_originals_summary` to `OriginalDocumentsCollectionResponse`.
2. **Service (`modules/original_documents_collection/service.py`)**:
   - Added `resolve_draft_bl_originals_issued(db, import_file_id)` prefilling from `DraftBLReviewSession.originals_issued` via `getattr` guard.
   - Added `check_bl_originals_completeness(documents_list, import_file_id, db)`:
     - If received < issued -> returns `ORIG_BL_SET_INCOMPLETE` WARNING (never blocking).
     - Suppressed when B/L is electronic/CargoX or remarks indicate telex/surrendered.
     - Suppressed when `originals_issued` is missing/None/0.
   - In `auto_populate_from_central_archive`: Prefills `originals_issued` and initializes copy rows.
   - In `_enrich_session_response`: Attaches completeness finding and summary.
3. **Frontend**:
   - Updated `OriginalDocumentItemModel` in `original_documents_collection_model.dart` with copy rows and `originalsDisplay` getter.
   - Updated `original_docs_dossier_table.dart` to render "2 of 3 originals received" badge.

## D. Tests Written & Run
- `tests/unit/test_original_docs_bl_tracking.py`: 5/5 tests passed (100% green).
- Tested: 3/3 ok, 2/3 warning (`ORIG_BL_SET_INCOMPLETE`), electronic suppression (is_electronic, platform, remarks), no issued value, and `getattr` guard fallback.

## E. Risks
- Zero database migration needed for this WP: documents are stored in the existing `documents_list` JSON column on `original_documents_collection_sessions`. Fully backward compatible with legacy JSON structures.
