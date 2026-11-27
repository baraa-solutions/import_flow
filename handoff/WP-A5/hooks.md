# WP-A5: Expiry Notification Text (COO Request Overdue) — Integration Hooks & Coordination

## A. Current State with File:Line Evidence
In `modules/notifications/expiry_checker.py` (lines 808–816):
```python
                    if not self.repo.exists_active_for_entity("ImportFile", f.import_file_id, category):
                        schema = NotificationCreate(
                            title=f"تنبيه تأخر استلام شهادة المنشأ — {f.import_file_code}",
                            message=finding.get("message_ar") or finding.get("message_en") or "تأخر استلام شهادة المنشأ قبل الإبحار",
                            severity="WARNING",
                            entity_type="ImportFile",
                            entity_id=f.import_file_id,
                            category=category,
                        )
                        created = self.repo.create(schema)
                        new_notifications.append(created)
```
- **Evidence:** Running `python -m pytest tests/unit/test_no_arabic_in_stored_writes.py` failed with:
  `AssertionError: modules/notifications/expiry_checker.py: NEW file with stored Arabic (2)`:
  - Line 809: `[S2 NotificationCreate(title=)] 'تنبيه تأخر استلام شهادة المنشأ — {}'`
  - Line 810: `[S2 NotificationCreate(message=)] 'تأخر استلام شهادة المنشأ قبل الإبحار'`

## B. Decision (Confirmed/Partial/Not an issue)
**Confirmed.** Hardcoded Arabic text in `NotificationCreate` violates the Tier-1 single-language storage architectural rule. Stored database records must contain English fallback text and a message code (`COO_REQUEST_OVERDUE`) alongside structured JSON parameters (`{"file_code": f.import_file_code}`). Arabic localization is rendered client-side by Flutter.

## C. Minimal Implementation
In `modules/notifications/expiry_checker.py`:
Replaced lines 808–815 with:
```python
                    if not self.repo.exists_active_for_entity("ImportFile", f.import_file_id, category):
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

### Coordination Hook with WP-A4 (System Message Catalog & Flutter Contract)
- **Catalog File:** `modules/common/system_messages.py`
- **Code:** `COO_REQUEST_OVERDUE`
- **Current Entry:**
  ```python
  "COO_REQUEST_OVERDUE": {
      "title": "Certificate of origin request is pending supplier response near vessel departure. Follow up urgently to avoid retrospective issuance.",
  },
  ```
- **Recommended WP-A4 Enhancement (Parameter Binding):**
  If WP-A4 updates the template to incorporate `{file_code}`:
  ```python
  "COO_REQUEST_OVERDUE": {
      "title": "Certificate of origin request is pending supplier response for {file_code} near vessel departure. Follow up urgently to avoid retrospective issuance.",
  },
  ```
- **Contract Regeneration:**
  WP-A4 should regenerate `docs/system_message_codes.json` via `python -m modules.common.system_messages` so `"params": ["file_code"]` is exported to Flutter.
- **Flutter Translation Hook:**
  - Arabic translation template:
    `"طلب شهادة المنشأ من المورد للشحنة {file_code} ما زال معلقاً مع اقتراب موعد الإبحار المتوقع. يرجى المتابعة العاجلة لتفادي الإصدار بأثر رجعي."`
  - English translation template:
    `"Certificate of origin request for shipment {file_code} is pending supplier response near vessel departure. Follow up urgently to avoid retrospective issuance."`

## D. Tests Including a Negative Test
1. **AST Scan / Zero Arabic Stored Writes:**
   - Command: `python -m pytest tests/unit/test_no_arabic_in_stored_writes.py`
   - Verified that `current_findings()` finds 0 stored Arabic sites in `modules/notifications/expiry_checker.py`.
2. **Explicit Unit Test in `tests/unit/test_no_arabic_in_stored_writes.py`:**
   - Function: `test_coo_request_alert_is_coded_and_has_no_arabic_stored_write()`
   - **Positive Assertions:**
     - `schema.msg_code == "COO_REQUEST_OVERDUE"`
     - `schema.msg_params == {"file_code": "IMP-2026-001"}`
     - `stored.title` and `stored.message` contain zero Arabic characters.
   - **Negative Assertions:**
     - Unknown code rejected by `msg()` catalog validator with `KeyError`.
     - Unknown `msg_code` rejected by `NotificationCreate` with `ValidationError` ("رمز الرسالة غير معروف").
     - Missing code without explicit title/message rejected with `ValidationError`.
3. **Existing Notification Test Suite:**
   - Command: `python -m pytest tests/unit/test_notifications.py` (10 passed in 4.21s).

## E. Risks
- **Risk:** Stored notification records created prior to this fix might still have legacy Arabic text in `system_notifications` table.
- **Mitigation:** Safe display fallback exists in Flutter (`render_en` or raw stored string if no code match), but for active DB safety, no existing rows are modified, and all new writes are 100% coded and English-fallback only.
- **Risk:** Database schema drift or active DB mutation.
- **Mitigation:** Zero active DB access; all tests use in-memory SQLite (`sqlite:///:memory:`) or `_session_with`. Zero alembic migration needed as `SystemNotification` table schema already supports `msg_code` and `msg_params`.
