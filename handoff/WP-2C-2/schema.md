# Database Schema Documentation — WP-2C-2

## Scope
Proactive Task & Watchdog Engine: Requesting the Certificate of Origin (COO) from the foreign supplier when the Draft B/L is approved.

## Model Compatibility & Migrations
WP-2C-2 operates entirely on existing database models with zero breaking changes and requires **NO new database migrations**. All fields and storage mechanisms reuse existing, indexed production tables:

1. **`smart_tasks` Table**:
   - `task_id`: Integer, Primary Key, Autoincrement
   - `task_code`: String(50), Unique, Indexed (`TSK-YYYY-XXXX`)
   - `title`: String(255), Not Null
   - `description`: Text, Nullable
   - `task_type`: String(50), Value: `"System Generated"`
   - `import_file_id`: Integer, ForeignKey(`import_files.import_file_id`), Indexed
   - `import_file_code`: String(100), Nullable
   - `phase_name`: String(100), Value: `"Phase 3: Booking & Doc Prep"`
   - `assigned_user`: String(100), Nullable (defaults to file owner or `"Logistics Officer"`)
   - `priority`: String(50), Value: `"High"`
   - `reminder_type`: String(100), Value: `"COO Request"`
   - `due_date`: String(50), Nullable (ISO date string, setting-controlled)
   - `reminder_date`: String(50), Nullable (Approval date / sent date)
   - `status`: String(50), Value: `"Pending"` -> `"In Progress"` -> `"Completed"`
   - `notes`: Text, Nullable (Contains structured shipment references, tracking tags, and confirmation flags)
   - `step_code`: String(50), Value: `"STEP_08_COO"`, Indexed (`idx_smart_tasks_step_code`)
   - `is_auto_closed`: Boolean, Default: `False` (Set to `True` when certificate number is recorded)
   - `is_active`: Boolean, Default: `True`

2. **`formal_letters_history` Table**:
   - `letter_id`: Integer, Primary Key, Autoincrement
   - `letter_code`: String(50), Unique, Indexed (`LTR-COO-YYYY-XXXX`)
   - `import_file_id`: Integer, ForeignKey(`import_files.import_file_id`), Indexed
   - `template_type`: String(100), Value: `"supplier_coo_request"`, Indexed
   - `letter_title_ar`: String(255), Value: `"طلب إصدار شهادة المنشأ من المورد بناءً على مسودة البوليصة المعتمدة"`
   - `recipient_name`: String(255), Nullable (Supplier Company Name)
   - `letter_body`: Text, Not Null (Full English request + bilingual Arabic copy)
   - `notes`: Text, Nullable (JSON-encoded dispatch metadata: `sent_date`, `sent_method`, `recipient_email`, `notes`)
   - `is_active`: Boolean, Default: `True`

3. **`system_parameters` Table (Seeded Configuration Parameters)**:
   The following system parameter keys are supported by the engine with built-in fallbacks. They can optionally be seeded into the `system_parameters` table:
   
   | Parameter Key | Type | Default Value | Description |
   |---|---|---|---|
   | `COO_REQUEST_DUE_DAYS_AFTER_APPROVAL` | Float / String | `"2"` | Days after draft B/L approval for task due date calculation |
   | `COO_REQUEST_DUE_DAYS_BEFORE_ETD` | Float / String | `"3"` | Days before vessel ETD when task is due (used in `min(approval+2, etd-3)`) |
   | `COO_REQUEST_REMINDER_DAYS_BEFORE_ETD` | Float / String | `"3"` | Setting window (in days before ETD) when `COO_REQUEST_OVERDUE` watchdog fires |

## Conclusion
- Migration required: **None (0 schema changes)**.
- Models modified: **None**.
- Backward compatibility: **100% backward compatible**.
