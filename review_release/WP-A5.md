# WP-A5: Expiry Notification Text — Release & Verification Report

## A. Current State with File:Line Evidence
- **File:** `modules/notifications/expiry_checker.py` (lines 808–816)
- **Problem:** Hardcoded Arabic string literals were written directly into database stored fields (`title` and `message`) via `NotificationCreate`:
  ```python
  808: schema = NotificationCreate(
  809:     title=f"تنبيه تأخر استلام شهادة المنشأ — {f.import_file_code}",
  810:     message=finding.get("message_ar") or finding.get("message_en") or "تأخر استلام شهادة المنشأ قبل الإبحار",
  811:     severity="WARNING",
  812:     entity_type="ImportFile",
  813:     entity_id=f.import_file_id,
  814:     category=category,
  815: )
  ```
- **Evidence of Failure:**
  Running `python -m pytest tests/unit/test_no_arabic_in_stored_writes.py` produced:
  ```
  AssertionError: modules/notifications/expiry_checker.py: NEW file with stored Arabic (2). Store English / a message code:
        modules/notifications/expiry_checker.py:809 [S2 NotificationCreate(title=)] 'تنبيه تأخر استلام شهادة المنشأ — {}'
        modules/notifications/expiry_checker.py:810 [S2 NotificationCreate(message=)] 'تأخر استلام شهادة المنشأ قبل الإبحار'
  FAILED tests/unit/test_no_arabic_in_stored_writes.py::test_stored_arabic_writes_only_go_down
  ```

## B. Decision (Confirmed/Partial/Not an issue)
- **Status:** **Confirmed.**
- **Rationale:** Storing Arabic text directly violates the single-language storage architectural standard (English in DB, Arabic rendered client-side by Flutter from message codes and structured parameters). The remaining 15 alert checks in `ExpiryCheckerService` already utilize `_coded_notification(...)` with catalog codes and English fallbacks. Line 808 was an unmigrated regression.

## C. Minimal Implementation
1. **`modules/notifications/expiry_checker.py`:**
   Replaced lines 808–815 with:
   ```python
   schema = _coded_notification(
       msg("COO_REQUEST_OVERDUE", file_code=f.import_file_code or ""),
       severity="WARNING",
       category=category,
       entity_type="ImportFile",
       entity_id=f.import_file_id,
       target_role="ALL",
   )
   created = self.repo.create(schema)
   new_notifications.append(created)
   ```
   - **Message Code:** `COO_REQUEST_OVERDUE` (already registered in `modules/common/system_messages.py`).
   - **Structured Params:** `{"file_code": f.import_file_code or ""}`.
   - **Database Fields:** `msg_code` and `msg_params` store clean metadata; `title` and `message` are filled with English fallback by `NotificationCreate` validator. No Arabic characters are stored.

2. **Coordination Hook:**
   - Emitted `handoff/WP-A5/hooks.md` for WP-A4 to bind `file_code` parameter to the template and re-export `docs/system_message_codes.json`.

## D. Tests Including a Negative Test
1. **Regression Test Suite:**
   - `python -m pytest tests/unit/test_no_arabic_in_stored_writes.py`
   - **Result:** 8 passed in 12.04s (0 failed).
2. **Explicit Verification Test in `tests/unit/test_no_arabic_in_stored_writes.py` (`test_coo_request_alert_is_coded_and_has_no_arabic_stored_write`):**
   - **Positive Tests:**
     - AST scan on `modules/notifications/expiry_checker.py` returns 0 findings.
     - `schema.msg_code == "COO_REQUEST_OVERDUE"`.
     - `schema.msg_params == {"file_code": "IMP-2026-001"}`.
     - In-memory database persistence via `NotificationRepository.create(schema)` confirms `stored.title` and `stored.message` contain 0 Arabic characters (`ARABIC.search(...) is None`).
   - **Negative Tests:**
     - Calling `msg("NON_EXISTENT_COO_CODE_XYZ")` raises `KeyError` (unregistered code rejected by system message catalog).
     - Instantiating `NotificationCreate(msg_code="NON_EXISTENT_COO_CODE_XYZ")` raises `ValidationError` with Arabic user message ("رمز الرسالة غير معروف").
     - Instantiating `NotificationCreate` without title/message and without `msg_code` raises `ValidationError` ("العنوان ونص الإشعار مطلوبان عند عدم إرسال رمز رسالة").
3. **Notification Service Tests:**
   - `python -m pytest tests/unit/test_notifications.py`
   - **Result:** 10 passed in 4.21s (0 failed).

## E. Risks
- **Active Database Risk:** None. No active database touched; `sorour_logistics.db` and `.env` were completely untouched.
- **Backward Compatibility:** All existing clients reading `title` or `message` receive English text. Flutter clients reading `msg_code` render the appropriate locale.
- **Migration Need:** None. The `SystemNotification` table already has `msg_code` (VARCHAR) and `msg_params` (JSON) columns.
