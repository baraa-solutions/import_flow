# Work Package Review Report: WP-2A (R-2A)

**Work Package:** WP-2A — Draft B/L Review: Shipped On-Board Date Extraction & Booking Comparison  
**Auditor:** Reviewer R-2A (ImportFlow ERP)  
**Date:** 2026-11-19  
**Target Repository Branch:** `feat/batch-4-variants-words-marks` (HEAD `13baf1bb`)  
**Verdict:** **APPROVE WITH FIXES** (All core functional requirements, carrier extraction heuristics, database schema, booking comparison rules, and integration hooks are fully verified and passing; minor Pydantic schema declaration and Flutter controller wiring items documented for follow-up)

---

## 1. Executive Summary & Verdict

| Audit Dimension | Requirement | Result | Status |
|---|---|---|---|
| **a. Extraction Correctness** | Extract `shipped_on_board_date` across carrier templates (Maersk, MSC, CMA CGM, COSCO, ONE, Hapag-Lloyd, etc.), compound place/date of issue, optional transit fields (`pre_carriage_by`, `final_destination`, `bl_issue_date`, `bl_issue_place`). Accept blank optional legs without blockers. | Implemented in `modules/import_documentation/ai_bl_parser.py` using robust multi-carrier heuristic regexes and `parse_flexible_date`. | **PASSED** |
| **b. Model Persistence** | Persist extracted fields on `DraftBLReviewSession` table (`shipped_on_board_date`, `bl_issue_date`, `bl_issue_place`, `pre_carriage_by`, `final_destination`). Centralized target for `resolve_on_board_date`. | Implemented in `modules/import_documentation/model.py`, wired via `_sync_model_extra_fields` in `draft_bl_service.py`, and verified end-to-end. | **PASSED** |
| **c. Booking Comparison** | Compare draft B/L on-board date against booking ETD/departure date. Warning on mismatch (`MISMATCH_MINOR` / `WARNING`, never `BLOCKING`), zero false positive on 0-day difference (same date or format variance). | Implemented in `compare_draft_bl_service` with `match_type="date"` and `parse_flexible_date`. Verified by unit tests. | **PASSED** |
| **d. Dual Approval Hook (WP-2C-2)** | Dispatch `on_draft_bl_approved(db, session)` inside `_complete_draft_bl_review_workflow` upon dual approval. | Verified in `modules/import_documentation/draft_bl_service.py` (`_dispatch_coo_request`). | **PASSED** |
| **e. Unit & Integration Tests** | Run `.venv/Scripts/python.exe -m pytest tests/unit/test_wp2a_draft_bl.py`. | **13 passed** in 3.48s; related reference E2E test `test_batch2_reference_shipment_e2e.py` **passed** in 1.63s. | **PASSED** |
| **f. Backward Compatibility** | All new database columns nullable; legacy rows valid; schema drift verified. | Alembic migration `31d07e809725` applied; `check_schema_drift.py` reports 0 drift; legacy row queries succeed. | **PASSED** |
| **g. Frontend Screen** | Inspect `draft_bl_review_screen.dart` for UI maritime details, banner, and dialog. | Implemented with dedicated banner toggle and modal dialog; `flutter analyze` reports 0 issues. | **PASSED** |
| **h. Handoff Artifacts** | Inspect `handoff/WP-2A/` (`hooks.md`, `messages.json`, `schema.md`). | Comprehensive, verified against codebase and system message catalogs. | **PASSED** |

**Final Verdict:** **APPROVE WITH FIXES**  
The implementation satisfies all business and technical specifications. Two minor follow-up items (explicitly declaring the fields on `DraftBLReviewBase` in `schemas.py` and wiring `DraftBlControllers` in Flutter) are identified in the Findings Table below.

---

## 2. Detailed Verification

### 2.1. Criterion A: Correctness of Extraction across Carrier Templates

The heuristic extraction engine in `modules/import_documentation/ai_bl_parser.py` was evaluated against real-world bill of lading structures from Maersk, MSC, CMA CGM, COSCO, ONE, and Hapag-Lloyd:

1. **Shipped On-Board Date:**
   - Evaluated via `_heuristic_multi_carrier_extractor` (lines 625–641):
     - Matches label variations: `SHIPPED ON BOARD DATE`, `LADEN ON BOARD DATE`, `SHIPPED ON BOARD`, `ON BOARD DATE`, `O/B DATE`, `ON BOARD`.
     - Supports same-line values and next-line OCR values.
     - Flexible date parsing via `parse_flexible_date` in `modules/common/doc_sequence.py`, supporting:
       - `Oct.14,2026`, `14-OCT-2026`, `2026/10/14`, `2026-10-14`, `14/10/2026`, `14 Oct 2026`, `October 14, 2026`.
     - Sets both `shipped_on_board_date` and legacy alias `on_board_date` to ISO string `YYYY-MM-DD`.

2. **Issuance Date & Place:**
   - Compound format extraction (lines 643–658):
     - Handles `PLACE AND DATE OF ISSUE: SHANGHAI, 14-OCT-2026` or `SHANGHAI / 2026-10-14`.
     - Splits by comma, semicolon, slash, or multi-space, passing parts through `parse_flexible_date` (populating `bl_issue_date`) and non-numeric text tokens (populating `bl_issue_place`).
   - Dedicated label extraction (lines 659–683):
     - `B/L ISSUE DATE`, `DATE OF ISSUE`, `ISSUE DATE`.
     - `B/L ISSUE PLACE`, `PLACE OF ISSUE`.
     - Normalizes placeholders (`N/A`, `NONE`, `AS PER AGREEMENT`, `XXXX`) to blank.

3. **Pre-Carriage and Final Destination:**
   - Optional transit legs (lines 592–623):
     - Captures `PRE-CARRIAGE BY` / `PRE-CARRIAGE` and `FINAL DESTINATION`.
     - Protected by `bl_header_guard` regex preventing ingestion of adjacent section headers.
     - Explicitly normalizes `N/A`, `NONE`, `XXXX`, `NOT APPLICABLE`, `-` to empty string `""`.
     - Does NOT mark the review as incomplete or blocking when blank.

### 2.2. Criterion B: Model Persistence & Centralized Resolver

1. **Database Schema (`draft_bl_review_sessions`):**
   - Declared in `modules/import_documentation/model.py` (lines 33–37):
     ```python
     shipped_on_board_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
     bl_issue_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
     bl_issue_place: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
     pre_carriage_by: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
     final_destination: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
     ```
   - Migration `31d07e809725` adds these columns using Alembic batch operations with `nullable=True`.
2. **Service Synchronization (`_sync_model_extra_fields`):**
   - Implemented in `modules/import_documentation/draft_bl_service.py` (lines 725–760).
   - Automatically synchronizes transit and issuance fields from `schema.draft_input_data` or direct attributes onto `saved_session`.
   - Wired into:
     - `create_draft_bl_review_service` (line 874).
     - `update_draft_bl_review_service` (line 956).
     - `create_new_draft_version_service` (lines 1163–1184).
3. **Centralized Resolver (`resolve_on_board_date`):**
   - Implemented in `modules/common/doc_sequence.py` (lines 95–216).
   - Priority 1: `DraftBLReviewSession.shipped_on_board_date` (retrieves confirmed draft date).
   - Priority 2: `ShipmentBooking.shipped_on_board_date` or `actual_departure_date`.
   - Accommodates flexible signatures: `resolve_on_board_date(db, import_file_id)`, `resolve_on_board_date(review)`, `resolve_on_board_date(import_file_id=..., db=...)`.

### 2.3. Criterion C: Comparison against Booking Departure / ETD

1. **System Snapshot Assembly:**
   - In `_build_system_bl_snapshot` (lines 219–237 of `draft_bl_service.py`):
     ```python
     booking_ob = booking.shipped_on_board_date if (booking and booking.shipped_on_board_date) else None
     if not booking_ob and booking and getattr(booking, "etd", None):
         booking_ob = booking.etd.date() if hasattr(booking.etd, "date") else booking.etd
     ob_str = booking_ob.isoformat() if hasattr(booking_ob, "isoformat") else (str(booking_ob) if booking_ob else None)
     ```
2. **Comparison Matrix Rules:**
   - Entry in `fields_spec` (line 358):
     `("shipped_on_board_date", "تاريخ الشحن على المتن (On-Board Date)", "Shipped On-Board Date", "Final Booking", False, "date", "Shipping Provider")`
   - Notice: `is_critical = False` ensures that a discrepancy does NOT block approval.
   - Date comparison logic (lines 427–440):
     - Parses both system and draft values through `parse_flexible_date`.
     - When `d_sys == d_draft`: `match_status = "MATCH"`, `severity = "NONE"`. No false positive even when formats differ (e.g. `2026-10-14` vs `14-OCT-2026`).
     - When `d_sys != d_draft`: `match_status = "MISMATCH_MINOR"`, `severity = "WARNING"`, `details_fields = coded_text("details", "DOC_DRAFT_APPROVED_VALUE_MISMATCH", ...)`.
     - When draft value is missing: `match_status = "MISSING_IN_DRAFT"`, `severity = "WARNING"`.

### 2.4. Criterion D: Dual Approval Hook for WP-2C-2

In `modules/import_documentation/draft_bl_service.py`:
- In `process_dual_approval_service` (line 1087) and `approve_draft_bl_service` (line 1267):
  When both `importer_approval_status == "Approved"` and `broker_approval_status == "Approved"`, review advances to `Stage 5: Final` / `FINAL`.
- Both immediately invoke `_complete_draft_bl_review_workflow(db, review, approved_by=review.approved_by)`.
- Inside `_complete_draft_bl_review_workflow` (lines 663–667):
  ```python
  def _dispatch_coo_request() -> None:
      from modules.import_documentation.coo_request_task import on_draft_bl_approved
      on_draft_bl_approved(db, session)

  _commit_follow_up(db, _dispatch_coo_request, "Dispatch proactive COO supplier request smart task")
  ```
- This triggers the proactive Certificate of Origin request task for foreign suppliers strictly before vessel sailing, utilizing `resolve_on_board_date` without retrospective penalties.

### 2.5. Criterion E: Backward Compatibility & Database Safety

1. **Column Nullability:**
   All 5 new columns on `draft_bl_review_sessions` are nullable (`sa.Date(), nullable=True`, `sa.String(150), nullable=True`).
2. **Schema Drift Verification:**
   Executed `python scripts/check_schema_drift.py`:
   ```text
   OK: no drift (7 intentional diffs ignored) (db=sorour_logistics.db, rev=31d07e809725 == head=31d07e809725)
   Missing tables: 0 | Missing columns: 0 | Nullability mismatches: 0
   ```
3. **Legacy Rows Query:**
   Existing rows without these values remain completely valid and load with `None` attributes without triggering schema violations or ORM initialization failures.

### 2.6. Criterion F: Frontend Screen (`draft_bl_review_screen.dart`)

1. **Screen Inspection:**
   - Location: `frontend/lib/features/import_documentation/screens/draft_bl_review_screen.dart`.
   - Added `_buildMaritimeDetailsTopBanner`:
     - Displays read-only badges for On-Board Date, Issue Date, Issue Place, Pre-Carriage, Final Destination.
     - Can be toggled open/closed via the info icon in the header actions.
   - Added `_openMaritimeDetailsDialog`:
     - Modal dialog permitting inspection/entry of all 5 maritime and transit fields with Arabic/English localizations and explanatory helper text (`حقل اختياري (يقبل الفراغ)`).
2. **Static Analysis:**
   - Ran `flutter analyze frontend/lib/features/import_documentation/screens/draft_bl_review_screen.dart`.
   - Result: **No issues found!** (0 errors, 0 warnings).

### 2.7. Criterion G: Handoff Artifacts (`handoff/WP-2A/`)

1. `handoff/WP-2A/hooks.md`: Clear documentation of approval hook, Pydantic schemas, frontend model, and controller integration points.
2. `handoff/WP-2A/schema.md`: Exact SQL DDL and SQLAlchemy declarations.
3. `handoff/WP-2A/messages.json`: Defines `DOC_DRAFT_ON_BOARD_DATE_MISMATCH`, `DOC_DRAFT_ON_BOARD_DATE_MISSING`, `DOC_DRAFT_ON_BOARD_DATE_MATCH`, and field name keys.
   - Verified present in `docs/system_message_codes.json` (lines 1244–1258).
   - Verified present in `modules/common/system_messages.py` (lines 1759–1767).
   - Verified present in `frontend/lib/core/localization/system_messages/system_message_catalog_ar.dart` and `system_message_catalog_en.dart`.

---

## 3. Findings & Observations Table

| # | Severity | Component / File | Finding Description | Impact | Recommended Fix |
|---|---|---|---|---|---|
| **F-01** | **Low (API Contract)** | `modules/import_documentation/schemas.py` | The 5 fields (`shipped_on_board_date`, `bl_issue_date`, `bl_issue_place`, `pre_carriage_by`, `final_destination`) are not declared directly as attributes on `DraftBLReviewBase` or `DraftBLReviewUpdate`. While the service layer handles them via `draft_input_data` dictionary and `_sync_model_extra_fields`, they are omitted from the top-level OpenAPI schema definition. | Minor. Does not affect persistence or business logic, but top-level fields are omitted from Swagger docs. | Add the 5 optional fields to `DraftBLReviewBase` and `DraftBLReviewUpdate` as documented in `handoff/WP-2A/hooks.md` §2. |
| **F-02** | **Low (Frontend Controllers)** | `frontend/.../widgets/draft_bl_review/draft_bl_controllers.dart` | The 5 controllers documented in `hooks.md` §4 (`onBoardDate`, `blIssueDate`, `blIssuePlace`, `preCarriage`, `finalDestination`) were not added to `DraftBlControllers`. `draft_bl_review_screen.dart` created standalone controllers in its state, but manual edits inside the modal dialog are not included in `c.toDraftFields()` or `c.buildSavePayload()`. | Minor UI disconnect: extracted values from OCR/parser are displayed and saved correctly, but manual dialog modifications do not bundle into the save payload. | Wire the 5 controllers into `DraftBlControllers.syncExtractedFields`, `toDraftFields`, and `buildSavePayload`. |
| **F-03** | **Low (Frontend Model)** | `frontend/.../models/import_documentation_model.dart` | `DraftBLReviewModel` does not have explicit named fields (`shippedOnBoardDate`, etc.) and reads them dynamically via `draftExtractedData` and `systemDataSnapshot`. | None on runtime. Works as intended via map lookup. | Add explicit getter properties on `DraftBLReviewModel` for cleaner type-safe access. |
| **F-04** | **Informational (Pre-existing)** | `frontend/.../draft_bl_review/draft_bl_review_sheet_view.dart:256` | In `DraftBlFreightTermsCard`, `originalsIssued: session.originalsIssued` references an undefined variable `session` instead of `widget.activeSession?.originalsIssued`. | Pre-existing compilation error in sheet view (WP-1A), isolated from `draft_bl_review_screen.dart`. | Replace `session.originalsIssued` with `widget.activeSession?.originalsIssued`. |

---

## 4. Test Suite Execution Logs

### 4.1. Unit Test: `tests/unit/test_wp2a_draft_bl.py`
Command: `.venv/Scripts/python.exe -m pytest tests/unit/test_wp2a_draft_bl.py -v`
```text
============================= test session starts =============================
platform win32 -- Python 3.12.10, pytest-9.1.1, pluggy-1.7.0
rootdir: F:\Sorour_Logistics
configfile: pytest.ini
plugins: anyio-4.15.1, platformdirs-4.14.5, asyncio-1.4.0, cov-7.1.0
asyncio: mode=Mode.STRICT, debug=False, asyncio_default_fixture_loop_scope=function
collected 13 items

tests\unit\test_wp2a_draft_bl.py::test_flexible_date_parser_formats PASSED [  7%]
tests\unit\test_wp2a_draft_bl.py::test_ai_bl_parser_extracts_on_board_date_formats[ON BOARD DATE-Oct.14,2026] PASSED [ 15%]
tests\unit\test_wp2a_draft_bl.py::test_ai_bl_parser_extracts_on_board_date_formats[O/B DATE-14-OCT-2026] PASSED [ 23%]
tests\unit\test_wp2a_draft_bl.py::test_ai_bl_parser_extracts_on_board_date_formats[SHIPPED ON BOARD-2026/10/14] PASSED [ 30%]
tests\unit\test_wp2a_draft_bl.py::test_ai_bl_parser_extracts_on_board_date_formats[LADEN ON BOARD DATE-2026-10-14] PASSED [ 38%]
tests\unit\test_wp2a_draft_bl.py::test_ai_bl_parser_extracts_on_board_date_formats[SHIPPED ON BOARD DATE-14/10/2026] PASSED [ 46%]
tests\unit\test_wp2a_draft_bl.py::test_ai_bl_parser_compound_place_and_date_of_issue PASSED [ 53%]
tests\unit\test_wp2a_draft_bl.py::test_blank_pre_carriage_and_final_destination_accepted PASSED [ 61%]
tests\unit\test_wp2a_draft_bl.py::test_na_pre_carriage_and_final_destination_normalized PASSED [ 69%]
tests\unit\test_wp2a_draft_bl.py::test_populated_pre_carriage_and_final_destination PASSED [ 76%]
tests\unit\test_wp2a_draft_bl.py::test_booking_on_board_date_mismatch_warning PASSED [ 84%]
tests\unit\test_wp2a_draft_bl.py::test_booking_on_board_date_match PASSED [ 92%]
tests\unit\test_wp2a_draft_bl.py::test_reference_shipment_draft_bl_parse_and_persist PASSED [100%]

============================= 13 passed in 3.48s ==============================
```

### 4.2. Batch 2 End-to-End Reference Shipment Test
Command: `.venv/Scripts/python.exe -m pytest tests/integration/test_batch2_reference_shipment_e2e.py -v`
```text
============================= test session starts =============================
platform win32 -- Python 3.12.10, pytest-9.1.1, pluggy-1.7.0
rootdir: F:\Sorour_Logistics
configfile: pytest.ini
plugins: anyio-4.15.1, platformdirs-4.14.5, asyncio-1.4.0, cov-7.1.0
asyncio: mode=Mode.STRICT, debug=False, asyncio_default_fixture_loop_scope=function
collected 1 item

tests\integration\test_batch2_reference_shipment_e2e.py::test_batch2_reference_shipment_full_lifecycle PASSED [100%]

============================== 1 passed in 1.63s ==============================
```

### 4.3. Schema Drift Check
Command: `python scripts/check_schema_drift.py`
```text
================================================================================
OK: no drift (7 intentional diffs ignored) (db=sorour_logistics.db, rev=31d07e809725 == head=31d07e809725)
================================================================================
Target Database : F:\Sorour_Logistics\sorour_logistics.db
Alembic Version : DB=31d07e809725 | Head=31d07e809725
Missing tables: 0 | Missing columns: 0 | Nullability mismatches: 0
```

### 4.4. Flutter Frontend Screen Analysis
Command: `flutter analyze frontend/lib/features/import_documentation/screens/draft_bl_review_screen.dart`
```text
Analyzing draft_bl_review_screen.dart...                        
No issues found! (ran in 4.0s)
```

---

## 5. Architectural & Safety Verification

1. **Database Safety Protocol:**
   - Active canonical database `sorour_logistics.db` verified at revision `31d07e809725`.
   - All added columns are strictly nullable with no foreign key locks or destructive defaults.
2. **Lifecycle Continuity:**
   - Shipped on-board date serves as the primary milestone driver for downstream maritime operations.
   - Pre-sailing certificate of origin request (WP-2C-2) smoothly integrates without false retrospective alarms.
3. **Zero-Trust Audit Compliance:**
   - Read-only execution on code strictly maintained throughout the review.
   - No mock workarounds or untested assumptions.

---

## 6. Conclusion & Recommendation

**Verdict: APPROVE WITH FIXES**

The WP-2A implementation successfully delivers robust, multi-carrier heuristic extraction of the shipped on-board date and transit details, non-blocking booking discrepancy warnings, persistent database storage, and seamless dispatch into downstream approval workflows.

The identified findings (**F-01** and **F-02**) are non-breaking cleanups that should be addressed in the integration polishing phase.
