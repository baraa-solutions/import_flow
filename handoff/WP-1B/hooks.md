# WP-1B Hooks

## Hook 1: Customs Clearance Delivery Order Payment Readiness
- **File**: `modules/customs_clearance/service.py`
- **Insertion Point**: Inside `record_delivery_order_payment_service(db, record_id, payload, user)` before recording payment.
- **Exact Code**:
```python
    # Check original B/L completeness advisory warning
    try:
        from modules.original_documents_collection.service import (
            OriginalDocumentsCollectionRepository,
            check_bl_originals_completeness,
        )
        orig_session = OriginalDocumentsCollectionRepository.get_by_import_file(db, record.import_file_id)
        if orig_session and orig_session.documents_list:
            bl_finding = check_bl_originals_completeness(orig_session.documents_list, record.import_file_id, db)
            if bl_finding:
                # Log or attach non-blocking advisory finding to response/notes
                logger.warning("Delivery order recorded with incomplete B/L set: %s", bl_finding["message_en"])
    except Exception as exc:
        logger.debug("Failed checking original B/L completeness: %s", exc)
```
