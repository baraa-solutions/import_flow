# Schema Changes: WP-4C COO Shipping Marks (Marks & Numbers)

## Table: certificate_of_origin_review_sessions
Adds nullable column `marks_and_numbers` (VARCHAR 200) to persist Box 6 shipping marks.

```sql
ALTER TABLE certificate_of_origin_review_sessions ADD COLUMN marks_and_numbers VARCHAR(200) NULL;
```

### Model Reference
- File: `modules/import_documentation/model.py`
- Model: `CertificateOfOriginReviewSession`
- Column: `marks_and_numbers: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)`
- Backward compatibility: Fully nullable, default NULL.
