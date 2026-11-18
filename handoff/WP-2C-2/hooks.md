# Integration Hooks & Registrations — WP-2C-2

This file specifies the exact insertion points and code for the Integrator to wire the WP-2C-2 engine into shared hot files.

---

### 1. Hook into Draft B/L Approval Workflow (WP-2A Follow-up)
- **File**: `modules/import_documentation/draft_bl_service.py`
- **Function**: `_complete_draft_bl_review_workflow(db: Session, session: DraftBLReviewSession, approved_by: Optional[str] = None)`
- **Insertion Point**: Immediately after `_lifecycle_follow_up(..., completed_step_code="STEP_08_BL", target_step_codes=["STEP_08_COO"], ...)` (around line 573):

```python
    def _dispatch_coo_request() -> None:
        from modules.import_documentation.coo_request_task import on_draft_bl_approved
        on_draft_bl_approved(db, session)

    _commit_follow_up(db, _dispatch_coo_request, "Dispatch proactive COO supplier request smart task")
```

---

### 2. Hook into Certificate of Origin Receipt / Certification (Auto-Close)
- **File**: `modules/import_documentation/certificate_review_service.py`
- **Function**: `_coo_certified_follow_ups(db: Session, file_id: int, certificate_type: Optional[str], certificate_number: Optional[str], actor: str)`
- **Insertion Point**: Inside `_coo_certified_follow_ups` after `_track_file()` (around line 324):

```python
    def _close_coo_request_task() -> None:
        from modules.import_documentation.coo_request_task import close_coo_request_if_received
        from modules.import_documentation.model import CertificateOfOriginReviewSession
        session = (
            db.query(CertificateOfOriginReviewSession)
            .filter(CertificateOfOriginReviewSession.import_file_id == file_id)
            .order_by(CertificateOfOriginReviewSession.coo_review_id.desc())
            .first()
        )
        if session:
            close_coo_request_if_received(db, session)

    _commit_follow_up(db, _close_coo_request_task, "Auto-close proactive COO request task upon receipt")
```

---

### 3. Register Template in Formal Letters Metadata Registry
- **File**: `modules/formal_letters/templates.py`
- **Insertion Point**: Append to `TEMPLATE_METADATA` list (around line 43):

```python
    {
        "template_type": "supplier_coo_request",
        "title_ar": "طلب إصدار شهادة المنشأ من المورد بناءً على مسودة البوليصة المعتمدة",
        "title_en": "Supplier Certificate of Origin (COO) Issuance Request",
        "description_ar": "مخاطبة المورد الأجنبي لإصدار شهادة المنشأ طبقاً لمسودة البوليصة المعتمدة وقبل إبحار السفينة تفادياً لإصدارها بأثر رجعي مع تضمين رقم ACID في وصف البضاعة.",
    },
```

---

### 4. Register Generator in Formal Letters Service
- **File**: `modules/formal_letters/service.py`
- **Function**: `generate_formal_letter_service(db: Session, req: FormalLetterGenerateRequest, user: str = "System")`
- **Insertion Point**: In the `if/elif` block checking `req.template_type` (around line 396):

```python
    elif req.template_type == "supplier_coo_request":
        from modules.import_documentation.coo_request_task import render_coo_supplier_request_letter
        letter_title = "طلب إصدار شهادة المنشأ من المورد بناءً على مسودة البوليصة المعتمدة"
        rendered = render_coo_supplier_request_letter(
            db,
            req.import_file_id,
            custom_notes=req.custom_notes,
            include_arabic_copy=req.include_arabic_copy is not False,
        )
        body = rendered["letter_body"]
```

---

### 5. Register Periodic Overdue Watchdog in Expiry / Notifications Scheduler
- **File**: `modules/notifications/expiry_checker.py`
- **Class**: `ExpiryChecker`
- **Method**: Inside `check_all_expiries()` (around line 114):

```python
        # 16. Proactive COO Supplier Request Watchdog (WP-2C-2)
        new_notifications.extend(self._check_coo_request_alerts())
```

- **And add the helper method to `ExpiryChecker`**:

```python
    def _check_coo_request_alerts(self) -> List[NotificationCreate]:
        """Alerts when a proactive COO request task is pending near vessel sailing (ETD)."""
        new_notifications = []
        from modules.import_documentation.coo_request_task import coo_request_reminder
        from modules.import_files.model import ImportFile
        active_files = (
            self.db.query(ImportFile)
            .filter(ImportFile.is_active == True, ImportFile.status != "Closed")
            .all()
        )
        for f in active_files:
            rem = coo_request_reminder(self.db, f.import_file_id)
            if rem:
                category = "COO_REQUEST_OVERDUE"
                if not self.repo.exists_active_for_entity("ImportFile", f.import_file_id, category):
                    schema = NotificationCreate(
                        title=f"متابعة طلب شهادة المنشأ — {f.import_file_code}",
                        message=rem["message_ar"],
                        msg_code="COO_REQUEST_OVERDUE",
                        msg_params={
                            "import_file_code": f.import_file_code,
                            "days_until_etd": rem["days_until_etd"],
                            "etd": rem["etd"],
                        },
                        severity="WARNING",
                        category=category,
                        entity_type="ImportFile",
                        entity_id=f.import_file_id,
                        target_role="ALL",
                    )
                    created = self.repo.create(schema)
                    new_notifications.append(created)
        return new_notifications
```

---

### 6. Frontend: Status Chip on Draft B/L Review Screen
- **File**: `frontend/lib/features/import_documentation/widgets/draft_bl_review/draft_bl_header_bar.dart`
- **Insertion Point**: In the top-line status chips `Wrap` widget (around line 80):

```dart
// WP-2C-2: Proactive Certificate of Origin Request Status Chip
if (isCertified)
  Tooltip(
    message: isCooReceived
        ? 'تم استلام وتوثيق شهادة المنشأ الرسمية من المورد'
        : 'تم فتح مهمة ذكية لمطالبة المورد بشهادة المنشأ قبل الإبحار',
    child: Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
      decoration: BoxDecoration(
        color: isCooReceived
            ? AppTheme.primaryGreen.withOpacity(0.12)
            : AppTheme.accentAmber.withOpacity(0.12),
        borderRadius: BorderRadius.circular(16),
        border: Border.all(
          color: isCooReceived ? AppTheme.primaryGreen : AppTheme.accentAmber,
          width: 1,
        ),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(
            isCooReceived ? Icons.verified : Icons.mark_email_read_outlined,
            size: 14,
            color: isCooReceived ? AppTheme.primaryGreen : AppTheme.accentAmber,
          ),
          const SizedBox(width: 5),
          Text(
            isCooReceived ? 'شهادة المنشأ: مستلمة' : 'شهادة المنشأ: مطلوبة من المورد',
            style: TextStyle(
              fontSize: 11,
              fontWeight: FontWeight.w600,
              color: isCooReceived ? AppTheme.primaryGreen : AppTheme.accentAmber,
            ),
          ),
        ],
      ),
    ),
  ),
```
