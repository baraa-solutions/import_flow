# Schema Changes for WP-1.3

No database schema changes, table modifications, column additions, or Alembic revisions are required for WP-1.3.
All path traversal protections are enforced at the service, router, and path resolution layer (`modules/stage_notes` and `modules/common/safe_paths.py`).
Existing database rows in `stage_notes_attachments` remain fully compatible.
