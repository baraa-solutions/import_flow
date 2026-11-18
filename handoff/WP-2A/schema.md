# Database Schema Changes — WP-2A (Draft B/L On-Board & Issuance Data)

## Table: `draft_bl_review_sessions`

All new columns are strictly backward-compatible, nullable, and have no foreign key dependencies.

| Column Name | Type | Nullable | Default | Index | Description |
|---|---|---|---|---|---|
| `shipped_on_board_date` | `DATE` | `YES` | `NULL` | `NO` | Shipped on-board date extracted from draft B/L (or synchronized from booking). Centralized target for `modules/common/doc_sequence.resolve_on_board_date`. |
| `bl_issue_date` | `DATE` | `YES` | `NULL` | `NO` | Date of B/L issuance by carrier / agent. Optional field. |
| `bl_issue_place` | `VARCHAR(150)` | `YES` | `NULL` | `NO` | City or port where the B/L was issued (e.g., Shanghai, Ningbo). Optional field. |
| `pre_carriage_by` | `VARCHAR(150)` | `YES` | `NULL` | `NO` | Pre-carriage transit mode / provider (e.g., Truck, Inland feeder barge). Optional field, blank accepted. |
| `final_destination` | `VARCHAR(150)` | `YES` | `NULL` | `NO` | Final delivery destination beyond port of discharge (e.g., Cairo Dry Port, 6th of October). Optional field, blank accepted. |

## Raw SQL Migration Snippet (for SQLite / PostgreSQL)

```sql
-- SQLite / PostgreSQL DDL
ALTER TABLE draft_bl_review_sessions ADD COLUMN shipped_on_board_date DATE NULL;
ALTER TABLE draft_bl_review_sessions ADD COLUMN bl_issue_date DATE NULL;
ALTER TABLE draft_bl_review_sessions ADD COLUMN bl_issue_place VARCHAR(150) NULL;
ALTER TABLE draft_bl_review_sessions ADD COLUMN pre_carriage_by VARCHAR(150) NULL;
ALTER TABLE draft_bl_review_sessions ADD COLUMN final_destination VARCHAR(150) NULL;
```

## Python Model Declaration (`modules/import_documentation/model.py`)

```python
class DraftBLReviewSession(Base):
    __tablename__ = "draft_bl_review_sessions"

    # ... existing fields ...
    shipped_on_board_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    bl_issue_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    bl_issue_place: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    pre_carriage_by: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    final_destination: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
```
