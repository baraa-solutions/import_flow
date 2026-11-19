# WP-2D Schema Specification: Bank Form 4 Sequence & Milestones

## Database Schema Status: ZERO SCHEMA MIGRATIONS REQUIRED
WP-2D leverages existing columns across the canonical tables and evaluates sequence rules dynamically. No mandatory Alembic migration is required for the merge.

### Existing Utilized Tables & Columns
1. `bank_form4_records`:
   - `form4_id` (Integer, Primary Key)
   - `import_file_id` (Integer, FK `import_files.import_file_id`, Indexed)
   - `form4_number` (String(100), Unique, Indexed)
   - `form4_issue_date` (Date, Nullable)
   - `nafeza_transmission_status` (String(50))
   - `created_at`, `updated_at`, `is_active`

2. `banking_document_sessions`:
   - `bank_doc_id` (Integer, Primary Key)
   - `import_file_id` (Integer, FK `import_files.import_file_id`, Indexed)
   - `request_date` (Date, Nullable)
   - `received_date` (Date, Nullable)
   - `issue_date` (Date, Nullable)
   - `tax_coding_sheet_status` (String(50))
   - `items_pulled_verified` (Boolean)
   - `nafeza_bank_link_status` (String(50))
   - `is_bank_matching_swift` (Boolean)

3. `docs_customs_approval_sessions`:
   - `session_id` (Integer, Primary Key)
   - `import_file_id` (Integer, FK `import_files.import_file_id`, Indexed)
   - `overall_status` (String(50))
   - `customs_signoff_date` (Date, Nullable)
   - `commercial_signoff_date` (Date, Nullable)
   - `updated_at` (DateTime, Nullable)

4. `import_files`:
   - `import_file_id` (Integer, Primary Key)
   - `form4_request_date` (Date, Nullable)
   - `form4_received_date` (Date, Nullable)
   - `form4_no` (String(100), Nullable)

---

## Optional Future Persistence Extension (If persistent audit snapshot is desired)
If the Integrator chooses to persist the validated timeline snapshot to SQLite/PostgreSQL:

| Table | Column | Type | Nullable | Default | Index | Description |
|---|---|---|---|---|---|---|
| `bank_form4_records` | `sequence_timeline_snapshot` | `JSON` | `True` | `None` | `False` | JSON snapshot of milestones and findings |
| `banking_document_sessions` | `sequence_timeline_snapshot` | `JSON` | `True` | `None` | `False` | JSON snapshot of milestones and findings |
