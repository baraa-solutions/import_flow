# Work Package Review Report: WP-2C-2 (R-2C2)

**Work Package:** WP-2C-2 — Proactive Smart Task for Foreign Supplier COO Issuance  
**Auditor:** Reviewer R-2C2 (ImportFlow ERP)  
**Date:** 2026-11-19  
**Target Repository Branch:** `feat/batch-4-variants-words-marks` (HEAD `13baf1bb`)  
**Verdict:** **APPROVE WITH FIXES** (Backend implementation is 100% operational, fully verified, and zero-breaking; two non-blocking cleanups identified)

---

## 1. Executive Summary & Verdict

| Audit Dimension | Requirement | Result | Status |
|---|---|---|---|
| **Business Decision & Trigger** | Open smart task on Draft B/L approval urging pre-sailing COO issuance with no retrospective notation; skip if `coo_required=False` or on-board date passed | Implemented in `modules/import_documentation/coo_request_task.py` and hooked into `draft_bl_service.py` | **PASSED** |
| **Idempotency** | Prevent duplicate open tasks on re-approval; update notes and due date | Verified via `_get_open_coo_task` and `test_approving_twice_does_not_duplicate` | **PASSED** |
| **Due Date Formula** | `min(approval_date + 2 days, etd - 3 days)` with fallback if ETD missing | Parametrized via `system_parameters` defaults (`2.0`, `3.0`), correctly evaluated | **PASSED** |
| **Auto-Close Engine** | Automatically close proactive task when COO is received and certified | Implemented in `close_coo_request_if_received` and hooked into `certificate_review_service.py` | **PASSED** |
| **Formal Letter Template** | `supplier_coo_request` rendered in `coo_request_template.py`, registered in metadata and generator service | Full English request + bilingual Arabic copy + mailto link; handles missing ACID gracefully | **PASSED** |
| **Watchdog Reminder** | Overdue reminder alert when ETD is within 3-day window and task is unfulfilled | Pure function `coo_request_reminder` wired into `modules/notifications/expiry_checker.py` | **PASSED** |
| **Unit & E2E Testing** | Complete unit test suite covering all 9 edge cases and end-to-end dry run | 9/9 unit tests passing (`5.29s`); 1/1 Batch 2 reference shipment E2E test passing (`3.09s`) | **PASSED** |
| **Handoff Artifacts** | `handoff/WP-2C-2/` (`hooks.md`, `messages.json`, `schema.md`) | Fully inspected, accurate, and aligned with system contracts | **PASSED** |

**Final Verdict:** **APPROVE WITH FIXES**  
The core engine, workflow hooks, database interactions, sequence handling, and tests meet 100% of the specification requirements. Two minor non-blocking items (a duplicate helper method in `expiry_checker.py` and deferred frontend chip integration) are documented in the Findings Table below for post-merge cleanup.

---

## 2. Detailed Specification & Codebase Review

### 2.1. Criterion A: Business Decision & Smart Task Trigger
- **Hook Location:** `modules/import_documentation/draft_bl_service.py` inside `_complete_draft_bl_review_workflow` (`_dispatch_coo_request`).
- **Core Engine:** `on_draft_bl_approved(db, review, today=None)` in `modules/import_documentation/coo_request_task.py`.
- **Compliance Checks:**
  1. **Draft B/L Approval Hook:** Dispatches automatically as a transactional follow-up (`_commit_follow_up`) upon final draft B/L dual approval (Stage 5 Final).
  2. **Supplier COO Urgency & Retrospective Avoidance:** The task title explicitly specifies `(before sailing, no retrospective issuance)`. The description mandates foreign supplier issuance strictly before vessel sailing (`ETD`) and requires the 19-digit Egyptian ACID number to be printed in the goods description (Box 7 / Box 8).
  3. **Idempotence:** `_get_open_coo_task` searches for active `Pending` or `In Progress` tasks matching `STEP_08_COO` or `reminder_type="COO Request"`. When found, it appends a `[Draft B/L Re-Approved on ...]` audit tag, updates the due date, and updates the task without creating duplicate records. Verified by `test_approving_twice_does_not_duplicate`.
  4. **Skip when `coo_required is False`:** Queries `ImportRequirementAssessment`. When `coo_required is False`, the task is explicitly skipped with an informational log. Verified by `test_coo_required_false_opens_nothing`.
  5. **Unknown Requirement Flagging:** When `assessment` is missing or `coo_required is None`, the task is still created to ensure shipment protection, but is suffixed with `[confirm whether a COO is required]` and flagged in description and notes. Verified by `test_unknown_requirement_opens_flagged_task`.
  6. **Skip when On-Board Date has Passed:** If `resolve_on_board_date(...) < current_date`, the engine skips opening the proactive pre-sailing task, as sailing has already occurred and retrospective evaluation will govern the post-sailing review. Verified by `test_on_board_date_already_passed_opens_nothing`.

### 2.2. Criterion B: Due Date Calculation Formula
- **Formula:** `min(approval_date + 2 days, etd - 3 days)`
- **Implementation:** `coo_request_task.py` (lines 170–185):
  ```python
  days_after_approval = int(get_float_parameter(db, PARAM_COO_DUE_DAYS_AFTER_APPROVAL, 2.0))
  days_before_etd = int(get_float_parameter(db, PARAM_COO_DUE_DAYS_BEFORE_ETD, 3.0))

  if etd_date is not None:
      target_etd_due = etd_date - timedelta(days=days_before_etd)
      target_approval_due = approval_date + timedelta(days=days_after_approval)
      due_date = min(target_approval_due, target_etd_due)
  else:
      due_date = approval_date + timedelta(days=days_after_approval)
  ```
- **Validation:**
  - Case 1 (ETD far away): Approval `2026-10-01` + 2 days = `2026-10-03`; ETD `2026-10-20` - 3 days = `2026-10-17`. `min` selects `2026-10-03`.
  - Case 2 (ETD imminent): Approval `2026-10-02` + 2 days = `2026-10-04`; ETD `2026-10-14` - 3 days = `2026-10-11`. `min` selects `2026-10-04`.
  - Case 3 (Missing ETD): Gracefully falls back to `approval_date + 2 days`.
  - Configurable in production via the `system_parameters` table with safe hardcoded defaults.

### 2.3. Criterion C: Auto-Close Engine
- **Hook Location:** `modules/import_documentation/certificate_review_service.py` inside `_coo_certified_follow_ups` (`_close_coo_request_task`).
- **Core Engine:** `close_coo_request_if_received(db, coo_review_session)` in `modules/import_documentation/coo_request_task.py`.
- **Compliance Checks:**
  - Searches for open `Pending` or `In Progress` tasks linked to `file_id`.
  - Validates that `certificate_number` is populated and not a placeholder (`DRAFT-COO`, `N/A`, or empty string).
  - Transitions matching task status to `Completed`, marks `is_auto_closed = True`, appends audit tag `[Auto-closed: Certificate of Origin received with number {cert_no}]`, and records `updated_by = "Certificate of Origin Review Engine"`.
  - Verified by `test_receiving_coo_closes_task` and the E2E reference shipment dry run in `test_batch2_reference_shipment_e2e.py`.

### 2.4. Criterion D: Formal Letter & Email Template (`supplier_coo_request`)
- **Template Location:** `modules/formal_letters/coo_request_template.py`.
- **Registry Integration:**
  - Registered in `modules/formal_letters/templates.py` (`TEMPLATE_METADATA`).
  - Registered in `modules/formal_letters/service.py` (`generate_formal_letter_service`).
- **Letter Engine Details:**
  - Function: `render_coo_supplier_request_letter(db, import_file_id, ...)`.
  - Generates comprehensive formal communication with four distinct sections:
    1. Critical timing requirement (issue strictly before vessel sailing / ETD without retrospective notation).
    2. Mandatory inclusion of the 19-digit ACID number inside the Goods Description box (Box 7 / Box 8).
    3. Complete shipment specifications populated from the approved Draft B/L, booking, company, and PO/PI data.
    4. Digital PDF advance copy and CargoX envelope submission instructions.
  - Bilingual Support: Appends a full Arabic copy (`ARABIC_BILINGUAL_SUBSECTION`) for local documentation, customs brokerage records, and internal compliance.
  - Generates URL-encoded `mailto:` link for immediate one-click dispatch from email clients.
  - Dispatched via `mark_coo_request_sent`, which transitions the SmartTask to `In Progress`, records the sent timestamp, and logs a permanent record in `formal_letters_history` (`FormalLetterRecord`).
  - Defensive Design: Safely formats missing/blank fields (such as missing ACID, unassigned shipping lines, missing contacts) with fallback text (`[ACID PENDING / NOT APPLICABLE]`, etc.) without throwing `KeyError` or formatting exceptions. Verified by `test_letter_renders_with_real_reference_data_and_missing_acid`.

### 2.5. Criterion E: Watchdog Reminder Integration
- **Reminder Engine:** Pure function `coo_request_reminder(db, import_file_id, today=None)` in `coo_request_task.py`.
- **Scheduler Integration:** Hooked into `modules/notifications/expiry_checker.py` within `check_all_expiries()` (step 16).
- **Compliance Checks:**
  - Checks if an open task exists.
  - Verifies whether an official certificate number has already been recorded.
  - Evaluates `0 <= (etd_date - current_date).days <= window_days` (default window: 3 days, configurable via `COO_REQUEST_REMINDER_DAYS_BEFORE_ETD`).
  - Emits notification with `category="COO_REQUEST_OVERDUE"`, `severity="WARNING"`, bilingual alert messages (`message_ar`, `message_en`), and deduplicates against active notifications using `repo.exists_active_for_entity("ImportFile", file_id, "COO_REQUEST_OVERDUE")`.
  - Verified by `test_reminder_fires_within_3_days_of_etd_and_not_before`.

### 2.6. Criterion F: Test Execution & Verification
- Unit test suite: `tests/unit/test_wp2c2_coo_request_task.py`
  - 9 out of 9 tests pass cleanly in 5.29 seconds.
- Reference shipment integration test: `tests/integration/test_batch2_reference_shipment_e2e.py`
  - Passes in 3.09 seconds, testing the full progression from Draft B/L approval -> Proactive task opening -> Letter rendering -> Retrospective COO evaluation -> Task auto-closure.
- System Message Catalog parity: `tests/unit/test_system_messages_catalog.py`
  - 1,210 tests pass, confirming all 5 message codes (`COO_REQUEST_TASK_TITLE`, `COO_REQUEST_TASK_UNKNOWN_FLAG`, `COO_REQUEST_OVERDUE`, `COO_REQUEST_SENT`, `COO_REQUEST_AUTO_CLOSED`) are present and parity-checked across Python and Dart catalogs.
- Naming Freeze Guard: `tests/unit/test_naming_freeze_guard.py`
  - 8 out of 8 tests pass, confirming phase and step integrity (`STEP_08_COO`).

### 2.7. Criterion G: Handoff Artifacts Inspection (`handoff/WP-2C-2/`)
- `handoff/WP-2C-2/hooks.md`: Clear, step-by-step instructions for integration points across the 5 backend hot files and the optional Flutter frontend status chip.
- `handoff/WP-2C-2/messages.json`: Clean bilingual definitions for all 5 message codes with appropriate severities (`INFO` and `WARNING`).
- `handoff/WP-2C-2/schema.md`: Confirms that WP-2C-2 requires zero new database migrations (0 schema changes) and 100% backward compatibility by leveraging existing tables (`smart_tasks`, `formal_letters_history`, `system_parameters`).

---

## 3. Findings & Observations Table

| # | Severity | File / Component | Finding Description | Impact | Recommended Action |
|---|---|---|---|---|---|
| **F-01** | **Low (Cosmetic / Cleanup)** | `modules/notifications/expiry_checker.py` (lines 791–821 & 895–925) | The helper method `_check_coo_request_alerts(self)` is defined twice in the `ExpiryChecker` class. | None on runtime. Python silently overrides the first definition with the second identical definition. | Remove the duplicate method definition block (lines 893–925) during the next scheduled refactoring pass. |
| **F-02** | **Low (Frontend Enhancement)** | `frontend/lib/features/import_documentation/widgets/draft_bl_review/draft_bl_header_bar.dart` | Section 6 of `handoff/WP-2C-2/hooks.md` outlines an optional status chip for the Draft B/L header bar (`شهادة المنشأ: مستلمة` / `شهادة المنشأ: مطلوبة من المورد`). This chip has not yet been pasted into the Flutter widget. | Minor UI omission. The backend task engine, watchdog, and database records are 100% functional, but the visual chip on the Draft B/L screen is not yet displayed. | In a future frontend iteration, insert the status chip in `draft_bl_header_bar.dart` using the exact code snippet provided in `handoff/WP-2C-2/hooks.md`. |
| **F-03** | **Informational** | `tests/unit/test_wp2c2_coo_request_task.py` | Running pytest with `--cov` on Python 3.12 triggers an upstream Cython SQLAlchemy cache key traversal error (`TypeError: 'InternalTraversal' object is not callable`). | None on production code or standard test runs. Plain `pytest` passes 100% green without issue. | When running local tests, invoke pytest directly without `--cov` flags. |

---

## 4. Test Suite Execution Logs

### Unit Test Execution: `tests/unit/test_wp2c2_coo_request_task.py`
```text
============================= test session starts =============================
platform win32 -- Python 3.12.10, pytest-9.1.1, pluggy-1.7.0
rootdir: F:\Sorour_Logistics
configfile: pytest.ini
plugins: anyio-4.15.1, platformdirs-4.14.5, asyncio-1.4.0, cov-7.1.0
asyncio: mode=Mode.STRICT, debug=False, asyncio_default_fixture_loop_scope=function
collected 9 items

tests\unit\test_wp2c2_coo_request_task.py .........                      [100%]

============================== 9 passed in 5.29s ==============================
```

### Reference Shipment End-to-End Test: `tests/integration/test_batch2_reference_shipment_e2e.py`
```text
============================= test session starts =============================
platform win32 -- Python 3.12.10, pytest-9.1.1, pluggy-1.7.0
rootdir: F:\Sorour_Logistics
configfile: pytest.ini
plugins: anyio-4.15.1, platformdirs-4.14.5, asyncio-1.4.0, cov-7.1.0
asyncio: mode=Mode.STRICT, debug=False, asyncio_default_fixture_loop_scope=function
collected 1 item

tests\integration\test_batch2_reference_shipment_e2e.py .                [100%]

============================== 1 passed in 3.09s ==============================
```

### System Message Catalog Parity Test: `tests/unit/test_system_messages_catalog.py`
```text
..........................................................               [100%]
1210 passed in 5.65s
```

---

## 5. Architectural & Safety Verification

1. **Database Safety & Drift:**
   - Active database: `sorour_logistics.db`.
   - Migration status: Revision `31d07e809725` (Head).
   - Strict drift check (`python scripts/check_schema_drift.py`): Zero unmanaged schema drift.
   - Schema impact: WP-2C-2 adds 0 tables, 0 columns, and requires no schema alterations.
2. **Naming Freeze Compliance:**
   - Adheres strictly to `docs/NAMING_FREEZE_2_5_1.md`.
   - Step Code: `STEP_08_COO` (Canonical sub-step under Phase 3: Booking & Doc Prep).
   - Task Code: Formatted via `next_yearly_code` (`TSK-YYYY-XXXX`).
   - Letter Code: Formatted via `next_yearly_code` (`LTR-COO-YYYY-XXXX`).
3. **Egyptian Customs Law No. 207/2020 Compliance:**
   - Urges proactive issuance prior to vessel sailing (avoiding the retrospective notation `ISSUED RETROSPECTIVELY`).
   - Strictly enforces the inclusion of the 19-digit ACID number inside the Goods Description field.
   - Coordinates with Nafeza and CargoX digital document upload timelines.

---

## 6. Conclusion & Recommendation

The implementation of **WP-2C-2 (Proactive Smart Task for Foreign Supplier COO Issuance)** is technically sound, robustly implemented, and thoroughly tested. It provides strong proactive compliance safeguards against Egyptian customs delays and retro-issuance penalties.

**Recommendation:**
- **APPROVE WITH FIXES**.
- Merge/land the work package as part of Batch 2.
- Log F-01 and F-02 as minor follow-up items for the next maintenance/cleanup sprint.
