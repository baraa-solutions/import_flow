# Technical Debt Review — Domain D-DATA: Database, Models, and Migrations

**Review Date:** 2026-11-20  
**Target Repository:** ImportFlow ERP (Sorour Logistics)  
**Reviewer:** Subagent D-DATA (Database, Models, and Migrations Specialist)  
**Active Canonical Database:** `sorour_logistics.db` (SQLite 3, 4.22 MB, 172 tables)  
**Alembic Head:** `31d07e809725` (Single Head Verified)  
**Scope:** 70 Alembic revisions, 170 SQLAlchemy models, 276 Foreign Keys, Schema Drift ignores, SQLite concurrency & engine configurations, and backup/archive hygiene.

---

## 1. Executive Summary & Inventory

The database and persistence layer of ImportFlow ERP was subjected to an exhaustive, evidence-based audit. The schema contains 172 tables in SQLite (170 mapped in SQLAlchemy `Base.metadata`, plus `alembic_version` and `concurrency_conflict_logs`). While the codebase maintains a verified single Alembic head (`31d07e809725`) and passes `check_schema_drift.py --strict`, this pass is enabled by **7 intentional exceptions in `scripts/schema_drift_ignore.txt`** that conceal genuine schema drift and incomplete migrations.

Furthermore, out of 276 defined foreign keys, **71 foreign key columns (25.7%) lack database indexes**, causing full table scans during joins and foreign key cascade checks. Additionally, **40 virtual foreign keys** exist where columns refer to entity IDs without relational constraints, **38 state-machine status columns** are nullable despite having Python-side defaults, and **20 critical entity collections** (including containers, expense invoices, and GRN line items) are stored as raw JSON blobs rather than normalized tables.

---

## 2. Findings Matrix

| ID | Area | Title | Evidence (file:symbol:line) | Type | Severity | Impact | Effort | Risk of fixing | Naming-freeze impact | Suggested fix |
|---|---|---|---|---|:---:|---|:---:|:---:|---|---|
| **DATA-01** | Migration Chain | Destructive column drop bypassed via safety waiver comment | `alembic/versions/f5a6b7c8d9e0_support_local_importer_and_foreign_exporter.py:batch_op.drop_column:50`<br>`utils/migration_linter.py:MigrationLinter:60` | Migration Debt | High | Column `foreign_exporter_registration_type` dropped during upgrade; violates non-destructive upgrade policy; permitted only by `# safe-drop-approved` string bypass. | Low | Low | **NONE** — Dropped column was already removed; formalize waiver audit process. | Remove or deprecate waivers; enforce soft-deprecation or archival table pattern before column removal. |
| **DATA-02** | Migration Chain | Empty `downgrade()` (no-op) implementations in historical revisions | `alembic/versions/a5b6c7d8e9f0_phase01_nullable_currencies.py:downgrade:55`<br>`alembic/versions/a7b8c9d0e1f2_customs_clearance_nullable_office_result.py:downgrade:43`<br>`alembic/versions/e1f2a3b4c5d6_update_system_baseline.py:downgrade:26`<br>`alembic/versions/e2f3a4b5c6d7_fa_legacy_budget_backfill.py:downgrade:45`<br>`database/migration_runner.py:docstring:11` | Migration Debt | Medium | `downgrade()` cannot roll back schema changes. Running `alembic downgrade -1` leaves DB in indeterminate state. Architectural stance in `migration_runner.py` relies on backup restoration. | Medium | Low | **NONE** — Downgrade logic does not alter frozen schema names. | Formalize the architectural policy: officially deprecate Alembic downgrades in docs and fail-fast `alembic downgrade` with an explicit safety error directing users to backup restore. |
| **DATA-03** | Migration Chain | 10 historical migration files edited in post-merge commits | `alembic/versions/73cee71ca978_create_shipment_containers_table.py:1`<br>`alembic/versions/a9b8c7d6e5f4_add_po_allocations_and_logistics_epics_columns.py:1`<br>`alembic/versions/aa33cc55ee77_add_closure_pending_items_fields.py:1`<br>`alembic/versions/ad470b9c8474_add_completion_type_to_shipment_stage_activity.py:1`<br>`alembic/versions/b8c9d0e1f2a3_add_terminals_carriers_and_historical_rate_cards.py:1`<br>`alembic/versions/c3d4e5f6a7b8_add_trademark_and_contact_fields.py:1`<br>`alembic/versions/c7d8e9f0a1b2_create_port_storage_and_abandonment_tables.py:1`<br>`alembic/versions/d0e1f2a3b4c5_payment_paid_egp.py:1`<br>`alembic/versions/f3a4b5c6d7e8_partial_shipments_linkage.py:1`<br>`alembic/versions/f5a6b7c8d9e0_support_local_importer_and_foreign_exporter.py:1` | Migration Debt | High | Modifying historical migrations after release causes checksum/reproducibility divergence between environments and breaks deterministic CI replay from revision 0. | High | Medium | **NONE** — Append-only migration discipline preserves all frozen names. | Enforce CI rule: migration files under `alembic/versions/` must be strictly append-only (immutable once merged to `main`). All subsequent fixes must be new migrations. |
| **DATA-04** | Schema Drift | Unmigrated DDL and nullability mismatch on `customs_tariffs` | `scripts/schema_drift_ignore.txt:nullability:12-13`<br>`modules/customs_tariff/model.py:CustomsTariff:65,68`<br>`database/schema_upgrade_service.py:SchemaUpgradeService:387-414` | Drift Debt | High | `requires_decree_43` and `subject_to_goeic_inspection` were added to models without an Alembic migration. Auto-added by `SchemaUpgradeService` as nullable, creating permanent drift vs model `nullable=False`. | Low | Low | **NONE** — Column names are preserved. Nullability can be normalized via forward migration. | Create forward migration with `batch_alter_table` setting `nullable=False, server_default='0'`, update existing NULLs to 0, and remove lines 12-13 from `schema_drift_ignore.txt`. |
| **DATA-05** | Schema Drift | Missing indexes on `inspection_requests` exempted via ignore file | `scripts/schema_drift_ignore.txt:missing_index:20-23`<br>`alembic/versions/e8c2a4f6d1b3_add_inspection_requests_and_linkage.py:upgrade:83-87`<br>`modules/goeic/model.py:InspectionRequest:15` | Index Debt | Medium | Migration `e8c2a4f6d1b3` omitted 4 indexes defined on model (`assessment_id`, `supplier_id`, `po_id`, `inspection_body_id`). Bypassed via ignore file instead of consolidating in migrations. | Low | Low | **NONE** — Indexes are additive performance structures. | Add a forward Alembic migration (`op.create_index`) creating the 4 missing indexes and remove entries from `scripts/schema_drift_ignore.txt`. |
| **DATA-06** | Schema Drift | Incomplete foreign key on `inspection_certificate_review_sessions` | `scripts/schema_drift_ignore.txt:missing_fk:24`<br>`alembic/versions/e8c2a4f6d1b3_add_inspection_requests_and_linkage.py:upgrade:94`<br>`modules/import_documentation/model.py:InspectionCertificateReviewSession:506` | Drift Debt | High | Migration added `inspection_request_id` as plain integer without FK constraint. Model defines `ForeignKey('inspection_requests.request_id')`. Exempted as "virtual FK" in ignore file. | Medium | Low | **NONE** — Constraint enforces existing relationship without changing column name. | Generate migration using `batch_alter_table` to add proper `ForeignKeyConstraint(['inspection_request_id'], ['inspection_requests.request_id'])` and delete ignore rule. |
| **DATA-07** | Missing Indexes | 71 Foreign Key columns across 39 tables lack indexes | `modules/customs_clearance/model.py:CustomsClearanceRecord:20`<br>`modules/cargo_shipping/model.py:CargoShippingRecord:20`<br>`modules/file_closure/model.py:ImportFileClosureRecord:19`<br>`modules/warehouse_receiving/model.py:WarehouseReceivingRecord:19`<br>`modules/cbm_calculator/model.py:CBMCalculationItem:70` | Performance Debt | High | SQLite performs full-table scans on joins and foreign key cascade checks. Deleting an `import_file` scans entire tables for unindexed child FKs. Slows queries on growing datasets. | Medium | Low | **NONE** — Adding indexes has zero impact on frozen table/column names. | Add composite or single-column indexes on all 71 unindexed FK columns via a single consolidated Alembic migration. |
| **DATA-08** | Virtual FKs | 40 non-PK `*_id` columns lack foreign key constraints | `modules/import_files/model.py:ImportFile:cargox_envelope_id:54`<br>`modules/legal_claims/model.py:CargoClaimAndReservation:shipment_id:38`<br>`modules/customs_clearance_quotations/model.py:CustomsClearanceRFQ:awarded_quotation_id:20`<br>`modules/freight_quotations/model.py:FreightRFQRequest:selected_quotation_id:20` | Integrity Debt | High | Relational integrity enforced only in service layer. Direct DB operations or edge-case crashes leave orphan child IDs pointing to non-existent parent records. | High | Medium | **NONE** — Can add FK constraints via SQLite batch migrations or retain as validated references. | Audit all 40 virtual FKs. Add explicit FK constraints where 1:1 or 1:N relations are strict (`cargox_envelope_id`, `awarded_quotation_id`). |
| **DATA-09** | Nullability Inconsistency | 38 State machine status columns are nullable in DB with Python defaults | `modules/customs_clearance/model.py:CustomsClearanceRecord:status:25`<br>`modules/cargo_shipping/model.py:CargoShippingRecord:status:35`<br>`modules/file_closure/model.py:ImportFileClosureRecord:status:23`<br>`modules/financial_settlement/model.py:LandedCostSettlementRecord:status:28`<br>`modules/import_files/model.py:ImportFile:financial_settlement_status:128` | Data Quality Debt | High | Python `default='Draft'` only applies during ORM `.add()`. Raw SQL, bulk inserts, or partial updates can insert NULL, corrupting state machines and breaking UI status chips. | Medium | Low | **NONE** — Adding `NOT NULL` and `server_default` preserves column names. | Add `server_default` and `nullable=False` across all 38 status columns in a migration, backfilling any existing NULLs. |
| **DATA-010** | Nullability Inconsistency | Inconsistent nullability on Arabic description fields | `modules/master_items/model.py:MasterItem:description_ar:28`<br>`modules/expense_catalog/model.py:ExpenseCatalog:canonical_name_ar:19`<br>vs<br>`modules/transport_locations/model.py:Country:country_name_ar:40`<br>`modules/purchase_orders/model.py:PackageType:name_ar:190` | Data Quality Debt | Medium | `master_items.description_ar` and `expense_catalog.canonical_name_ar` are `nullable=False`, crashing third-party or foreign catalog syncs when Arabic names are missing. | Low | Low | **NONE** — Adjusting nullability does not alter column names. | Standardize: make optional international data nullable (`nullable=True`) or provide fallback translation backfill with server default. |
| **DATA-011** | JSON Blobs | Dual-truth container tracking: JSON blobs vs `shipment_containers` table | `modules/demurrage_detention/model.py:DemurrageTracking:containers:185`<br>`modules/freight_booking/model.py:ShipmentBooking:containers_data:38`<br>`modules/cargo_shipping/model.py:CargoShippingRecord:containers_loading_data:45`<br>vs<br>`modules/containers/model.py:ShipmentContainer:23` | Architecture Debt | High | Container records are independently serialized as JSON in 3 different operational tables while a relational `shipment_containers` table exists. Causes data drift and desync. | High | Medium | **PARTIAL** — Existing JSON columns CANNOT be removed due to Naming Freeze. Must sync relationally. | Implement bidirectional synchronization service or database triggers syncing JSON blobs to `shipment_containers`, with plan to deprecate JSON usage in service layer. |
| **DATA-012** | JSON Blobs | Critical operational sub-entities stored as raw JSON blobs | `modules/financial_settlement/model.py:LandedCostSettlementRecord:expense_invoices:36`<br>`modules/warehouse_receiving/model.py:WarehouseReceivingRecord:grn_items:32`<br>`modules/import_requirements/model.py:ImportRequirementAssessment:hs_code_items:22`<br>`modules/demurrage_detention/model.py:CarrierDemurrageRate:demurrage_tiers:110` | Architecture Debt | Medium | Storing lines, invoices, and rates as JSON prevents relational queries, aggregate SQL reporting, and foreign key integrity. Tier lookups require in-memory Python deserialization. | High | Medium | **PARTIAL** — Add new normalized tables without removing legacy JSON columns (dual-write). | Create dedicated child tables (e.g. `settlement_expense_items`, `grn_line_items`) and migrate service layer to query them while mirroring to JSON for backward compatibility. |
| **DATA-013** | SQLite Limits | Table rebuild locks and trigger loss in Alembic `batch_alter_table` | `alembic/env.py:render_as_batch:50`<br>`database/database.py:_set_sqlite_pragma:42-62`<br>`utils/db_safety.py:120` | Operational Risk | High | Alembic SQLite batch mode recreates tables (`_alembic_tmp_*`). Fails if active transactions hold locks or if `PRAGMA foreign_keys=ON` during table recreation. Triggers are silently dropped. | Medium | High | **NONE** — Operational runner configuration change. | Ensure `migration_runner.py` explicitly sets `PRAGMA foreign_keys = OFF` during migration transactions and verifies trigger retention post-batch. |
| **DATA-014** | SQLite Limits | Connection pool contention vs single-writer SQLite locking | `database/database.py:engine:28-40`<br>`modules/smart_document_upload/extractors/purchase_order.py:1` | Operational Risk | Medium | `pool_size=20, max_overflow=20` creates up to 40 connections to a single SQLite file. Long transactions (e.g. OCR, PDF generation) holding write locks cause 30s timeout hangs for other threads. | Medium | Low | **NONE** — Engine pooling configuration only. | Use `NullPool` for worker jobs or enforce strict short-lived transaction scopes (`with session.begin():`) around write operations, offloading OCR processing outside transactions. |
| **DATA-015** | Stale DB Hygiene | Stale database `sorour_logistics_OLD.db.db` in root referenced by scripts | `sorour_logistics_OLD.db.db:root`<br>`docs/README_DATABASES.md:inventory:41`<br>`scripts/compare_backup_tables.py:9`<br>`scripts/execute_restore.py:9`<br>`scripts/find_all_banks_data.py:3`<br>`scripts/inspect_candidate_backups.py:9`<br>`scripts/inspect_partners_and_banks.py:6` | Repository Hygiene | Medium | 10.32 MB obsolete database file sits in repo root despite README marking it for archive on 2026-11-18. 5 maintenance scripts still hardcode its root path, risking accidental query or restore. | Low | Low | **NONE** — Non-code DB file cleanup. | Update the 5 scripts to point to `db_archive/sorour_logistics_OLD.db.db` or take an explicit CLI path argument, then move the file to `db_archive/`. |
| **DATA-016** | Backup Hygiene | Unmanaged root database backup artifacts and backup directory bloat | `sorour_logistics.db.backup_p0:root`<br>`sorour_logistics.db.backup_session3:root`<br>`sorour_logistics.db.backup_session4:root`<br>`test_batch2_alembic.db-shm:root`<br>`test_sorour_logistics.db:root`<br>`backups/:60+_files:300MB+` | Repository Hygiene | Medium | Multiple unmanaged manual backups sit in repository root (totaling ~35 MB). `backups/` directory holds over 60 unprotected historical files without automated lifecycle pruning. | Low | Low | **NONE** — File system maintenance only. | Move root backup files to `backups/`, delete ephemeral test DB artifacts (`test_batch2_alembic.db-*`), and implement a 30-day retention pruning script for manual/daily backups. |
| **DATA-017** | Migration Discipline | Silent DDL divergence between raw `alembic upgrade head` and `SchemaUpgradeService` | `alembic/env.py:run_migrations_online:70`<br>`database/schema_upgrade_service.py:SchemaUpgradeService:264-420`<br>`database/migration_runner.py:MigrationRunner:151`<br>`main.py:startup:512` | Architecture Debt | High | Running raw `alembic upgrade head` bypasses pre-migration verified backups, password rotations, missing index generation, and master data sync. Furthermore, `SchemaUpgradeService` auto-adds columns outside Alembic. | Medium | Medium | **NONE** — Architectural runtime unification. | Unify entry points: disallow raw `alembic upgrade head` in production scripts, redirecting all migrations through `python -m database.schema_upgrade_service`. Block runtime auto-DDL in production mode. |

---

## 3. Deep Analysis by Subdomain

### 3.1 Migration Chain Health & History

ImportFlow ERP uses Alembic for database version control. A detailed inspection of `alembic/versions/` revealed:
- **Total Revisions:** 70 migration scripts.
- **Current Head:** `31d07e809725` (single head verified via `alembic heads` and `migration_runner.inspect_db_state`).
- **Chain Structure:** Fully linearized. However, git commit history reveals that this linearization was frequently performed retroactively by editing `down_revision` on historical branches (e.g., commit `abef93cf` "linearize migration chain to single head c7d8e9f0a1b2" and commit `f033d16b` "linearize alembic heads").
- **Historical Modifications:** **10 migration files** were modified in subsequent git commits after initial creation. In particular:
  - `f3a4b5c6d7e8_partial_shipments_linkage.py` was altered in commit `07237aa6` to repair SQLite double-quoted defaults.
  - `f5a6b7c8d9e0_support_local_importer_and_foreign_exporter.py` was altered in commit `f225ea8a` to fix test fixtures.
- **Column Dropping Waiver:** `f5a6b7c8d9e0` contains line 50:
  ```python
  batch_op.drop_column("foreign_exporter_registration_type")  # safe-drop-approved
  ```
  This is the only migration containing a drop operation in `upgrade()`. It relies on a special string bypass (`# safe-drop-approved`) in `utils/migration_linter.py:60` to pass CI pre-build checks.
- **Empty Downgrades:** 4 migrations have completely empty `downgrade()` functions (`pass`):
  1. `a5b6c7d8e9f0_phase01_nullable_currencies.py` (reason: converting NOT NULL to nullable cannot be cleanly reversed on NULL data).
  2. `a7b8c9d0e1f2_customs_clearance_nullable_office_result.py` (same rationale).
  3. `e1f2a3b4c5d6_update_system_baseline.py` (stamp-target baseline).
  4. `e2f3a4b5c6d7_fa_legacy_budget_backfill.py` (data backfill).
  This aligns with the system's documented operational philosophy in `database/migration_runner.py`: *"Rollback is always 'restore a backup': downgrade() is never called by code."* However, Alembic CLI users are not warned about this limitation.

---

### 3.2 Models vs Migrations vs Database Schema Drift

Running `python scripts/check_schema_drift.py --strict` returns `PASS (0 drift, 7 intentional diffs ignored)`. A forensic inspection of the 7 ignored discrepancies in `scripts/schema_drift_ignore.txt` (introduced in commit `c99d112a2b1bd05c40ab33a181db016d3ed91530` on Wed Nov 18 2026) revealed:

```text
1. nullability:customs_tariffs.requires_decree_43
2. nullability:customs_tariffs.subject_to_goeic_inspection
3. missing_index:inspection_requests.ix_inspection_requests_assessment_id
4. missing_index:inspection_requests.ix_inspection_requests_supplier_id
5. missing_index:inspection_requests.ix_inspection_requests_po_id
6. missing_index:inspection_requests.ix_inspection_requests_inspection_body_id
7. missing_fk:inspection_certificate_review_sessions.inspection_request_id->inspection_requests
```

#### Detailed Breakdown of Ignored Items:
1. **`customs_tariffs` Columns (Items 1 & 2):**
   - **Origin:** Added to `modules/customs_tariff/model.py:65,68` without an Alembic migration script.
   - **Mechanism:** Created in SQLite via `SchemaUpgradeService.execute_safe_startup_upgrade()` step 4b (`ALTER TABLE ADD COLUMN`).
   - **Discrepancy:** In SQLite, added columns default to nullable (`notnull = 0`). In the SQLAlchemy model, they are declared `nullable=False`. The ignore file claims this was added via "SQLite batch migration for legacy import compatibility", but no such migration exists. This is unmigrated DDL technical debt.
2. **`inspection_requests` Indexes (Items 3, 4, 5, 6):**
   - **Origin:** Defined on the SQLAlchemy model with `index=True`.
   - **Mechanism:** Migration `e8c2a4f6d1b3` created the table but omitted `op.create_index` calls for these 4 FK lookup columns.
   - **Status:** The ignore file marks them as *"scheduled for migration consolidation"*. However, 3 subsequent migrations were created (`f5a6b7c8d9e0`, `7a8b9c0d1e2f`, `31d07e809725`) without consolidating them.
3. **`inspection_certificate_review_sessions.inspection_request_id` (Item 7):**
   - **Origin:** Model defines `inspection_request_id = Column(Integer, ForeignKey('inspection_requests.request_id'), nullable=True)`.
   - **Mechanism:** Migration `e8c2a4f6d1b3:94` executed `batch_op.add_column(sa.Column('inspection_request_id', sa.Integer(), nullable=True))` without the `ForeignKeyConstraint`.
   - **Status:** The ignore file labels this as *"Virtual FK enforced in service layer"*, directly contradicting the SQLAlchemy model definition.

---

### 3.3 Missing Indexes on Foreign Keys (71 Unindexed FK Columns)

Relational database best practices dictate that foreign key columns must be indexed to avoid table scans on `JOIN` operations and prevent locking delays during `ON DELETE` / `ON UPDATE` referential integrity checks (especially in SQLite where `PRAGMA foreign_keys = ON` is enabled).

Our automated audit identified that **71 out of 276 foreign keys (25.7%) across 39 tables have NO database index**.

#### High-Impact Unindexed Foreign Keys in Core Modules:

| Table | Unindexed FK Column | Target Table | Query / Join Impact |
|---|---|---|---|
| `customs_clearance_records` | `import_file_id` | `import_files.import_file_id` | Core lifecycle join between file and customs clearance |
| `cargo_shipping_records` | `import_file_id` | `import_files.import_file_id` | Core lifecycle join between file and freight/shipping |
| `file_closure_records` | `import_file_id` | `import_files.import_file_id` | File closure dashboard and dossier aggregation |
| `warehouse_receiving_records` | `import_file_id` | `import_files.import_file_id` | Warehouse inventory receipt lookups |
| `import_requirement_assessments` | `import_file_id` | `import_files.import_file_id` | Step 7 compliance and pre-import assessment queries |
| `cbm_calculation_items` | `calc_id` | `cbm_calculations.calc_id` | 1:N CBM packing list breakdown queries |
| `shipping_scenario_items` | `session_id` | `shipping_evaluation_sessions.session_id` | Scenario comparison line item fetches |
| `po_line_items` | `master_item_id` | `master_items.item_id` | PO line item lookups against catalog items |
| `packing_list_items` | `master_item_id` | `master_items.item_id` | Packing list lookups against catalog items |
| `clearance_expense_invoices` | `provider_id` | `external_service_providers.provider_id` | Broker and shipping line expense aggregation |
| `cargox_standard_invoice_sessions` | `purchase_order_id`<br>`supplier_id`<br>`importer_company_id` | `purchase_orders`<br>`suppliers`<br>`import_companies` | CargoX Step 9 commercial invoice reconciliation |
| 15+ Audit Trail Tables | `created_by_user_id`<br>`updated_by_user_id` | `users.user_id` | User activity filtering, audit logs, and security tracking |

---

### 3.4 Virtual Foreign Keys (40 Unconstrained References)

An audit of non-primary-key columns ending in `_id` revealed **40 columns** that logically reference other entities but lack SQLAlchemy `ForeignKey(...)` declarations and database constraints.

#### Key Examples:
1. `import_files.cargox_envelope_id`: Logical reference to `cargox_envelopes.envelope_id`.
2. `cargo_claims_and_reservations.shipment_id`: Logical reference to `import_files.import_file_id`.
3. `customs_clearance_rfqs.awarded_quotation_id`: Logical reference to `customs_broker_quotations.quotation_id`.
4. `freight_rfq_requests.selected_quotation_id`: Logical reference to `freight_quotations.quotation_id`.
5. `customs_document_approvals.po_id` & `docs_customs_approval_sessions.po_id`: References to `purchase_orders.po_id`.
6. `customs_special_regimes.shipment_id` & `logistics_exceptions.shipment_id`: References to `import_files.import_file_id`.
7. `saved_simulation_scenarios.import_file_id`: Reference to `import_files.import_file_id`.
8. `banking_document_sessions.swift_executing_bank_id`: Reference to `external_service_providers.provider_id`.

**Risk:** Without database-level FK constraints or cascade definitions, deleting or archiving parent records leaves orphan IDs in child tables, leading to `404 Not Found` or `500 Internal Server Error` when backend services attempt lookups by ID.

---

### 3.5 Nullability & Default Inconsistencies

#### 1. Nullable Status Columns (38 Columns):
Key state machine columns are defined with Python-side defaults but are marked `nullable=True` in both models and SQLite schema:
- `customs_clearance_records.status` (`default='Inspection In Progress'`)
- `cargo_shipping_records.status` (`default='Cargo Ready'`)
- `file_closure_records.status` (`default='Closed'`)
- `financial_settlement_records.status` (`default='Draft'`)
- `demurrage_trackings.status` (`default='Free Time Active'`)
- `warehouse_receiving_records.status` (`default='Goods Received'`)
- `upload_sessions.extraction_status` (`default='PENDING'`)
- `import_files.financial_settlement_status` (`default='PENDING_SETTLEMENT'`)
- `import_files.inland_transport_status` (`default='NOT_BOOKED'`)
- `import_files.clearance_invoices_status` (`default='Pending Invoices'`)

**Risk:** If records are created via raw SQL (e.g. data fixes, migration scripts, or third-party tools) or if an update statement sets `status = None`, the database accepts `NULL`, causing frontend UI widgets and backend state transition validators to crash or display blank status badges.

#### 2. Arabic Description Inconsistencies:
- `master_items.description_ar`: `nullable=False`
- `expense_catalog.canonical_name_ar`: `nullable=False`
- `clearance_expense_types.name_ar`: `nullable=False`
- *Contrast with:*
- `countries.country_name_ar`: `nullable=True`
- `package_types.name_ar`: `nullable=True`
- `units_of_measure.name_ar`: `nullable=True`
- `po_line_items.description_ar`: `nullable=True`

**Risk:** Importing international catalogs or automated invoices from foreign suppliers where Arabic translations are not immediately available causes immediate database constraint violations on `master_items`, while other catalog tables allow `NULL`.

---

### 3.6 JSON Blob Columns vs Relational Normalization (20 Critical Collections)

Several core business concepts are stored as serialized JSON strings or SQLAlchemy `JSON` types rather than structured relational child tables:

1. **Dual-Truth Container Records:**
   - `demurrage_trackings.containers` (JSON)
   - `shipment_bookings.containers_data` (JSON)
   - `cargo_shipping_records.containers_loading_data` (JSON)
   - *Problem:* A dedicated relational table `shipment_containers` exists (created in revision `73cee71ca978`). Storing container lists inside JSON blobs leads to two conflicting sources of truth regarding container numbers, seal numbers, and return statuses.
2. **Financial Settlement Expenses:**
   - `financial_settlement_records.expense_invoices` (JSON) stores full arrays of invoices instead of relational foreign keys to `clearance_expense_invoices` or `logistics_service_invoices`.
3. **Goods Received Notes (GRN):**
   - `warehouse_receiving_records.grn_items` (JSON) stores delivered quantities and condition statuses in a blob rather than a relational `grn_items` table.
4. **Tariff and Demurrage Tier Structures:**
   - `carrier_demurrage_rates.demurrage_tiers` / `detention_tiers` (JSON)
   - `demurrage_policies.demurrage_tiers` / `detention_tiers` (JSON)
   - `terminal_storage_rates.storage_tiers` (JSON)
   - *Problem:* Computing storage or demurrage charges requires loading the entire row and parsing nested JSON tiers in Python rather than utilizing database range queries or SQL window functions.

---

### 3.7 SQLite-Specific Limits, Concurrency & Table Rebuilding

1. **Table Rebuild Locking in Batch Mode:**
   SQLite lacks support for native `ALTER TABLE DROP/ALTER COLUMN` (prior to modern partial additions). Alembic uses `batch_alter_table(..., recreate='always')`, which copies the table into `_alembic_tmp_<table_name>`, drops the original, and renames the copy.
   - If `PRAGMA foreign_keys = ON` is active during this operation without `PRAGMA legacy_alter_table = ON`, SQLite throws foreign key violation errors on incoming relationships.
   - Any background process or unclosed read query holding an active cursor causes `sqlite3.OperationalError: database is locked`.
   - Triggers attached to the rebuilt table are dropped and not recreated by Alembic.
2. **Connection Pooling vs Single-Writer SQLite Architecture:**
   In `database/database.py:28-40`, the engine is initialized with:
   ```python
   pool_size=20, max_overflow=20, pool_timeout=30, pool_recycle=1800
   ```
   While SQLite WAL mode allows concurrent readers alongside a writer, SQLite permits **only one writer at any given instant**. If background OCR tasks (such as `RapidOCR` processing a 50-page document in `smart_document_upload`) open a write transaction and perform heavy processing, all other connection pool threads attempting to write are blocked, leading to `30000ms` timeout freezes in the Windows desktop UI.

---

### 3.8 Database Archive & Backup Hygiene

1. **Root Directory Clutter & Stale Database Reference:**
   - The obsolete database `sorour_logistics_OLD.db.db` (10.32 MB, Revision `ee66aa77bb88`, 13 revisions behind) is present in the repository root.
   - In `docs/README_DATABASES.md:41`, it is classified as `STALE-COPY` with recommended action: `ARCHIVE to db_archive/`.
   - It remains in the root folder because **5 scripts hardcode its path**:
     - `scripts/compare_backup_tables.py:9`
     - `scripts/execute_restore.py:9`
     - `scripts/find_all_banks_data.py:3`
     - `scripts/inspect_candidate_backups.py:9`
     - `scripts/inspect_partners_and_banks.py:6`
   - Additional orphan backup files sit in the root:
     - `sorour_logistics.db.backup_p0` (9.04 MB)
     - `sorour_logistics.db.backup_session3` (9.08 MB)
     - `sorour_logistics.db.backup_session4` (9.27 MB)
     - `test_batch2_alembic.db-shm` / `test_batch2_alembic.db-wal`
     - `test_sorour_logistics.db` (4.20 MB)
2. **Backup Directory Disk Bloat:**
   - The `backups/` directory contains **over 60 database backup files totaling over 300 MB**.
   - While `SchemaUpgradeService._prune_snapshots` limits `auto_pre_upgrade_*` snapshots to 15, manual backups (`manual_prod_backup_*`, `daily_backup_*`, `pre_restore_*`) accumulate indefinitely with no global disk cleanup policy.

---

### 3.9 Pre-Migration Backup Discipline: Raw Alembic vs SchemaUpgradeService

There is an architectural duality in how database migrations and DDL upgrades are executed:

| Feature | Raw `alembic upgrade head` | `SchemaUpgradeService.execute_safe_startup_upgrade()` |
|---|---|---|
| **Invocation** | CLI / Manual (`alembic upgrade head`) | Application startup (`main.py` -> `SchemaUpgradeService`) |
| **Pre-migration Backup** | **NO** (Bypassed) | **YES** (Online backup with SHA256 & integrity check) |
| **Version State Tracking** | `alembic_version` table only | Backups directory version state file (`VERSION_STATE_FILENAME`) |
| **Rollback / Maintenance Mode** | **NO** (Throws CLI traceback) | **YES** (Fails closed, enters maintenance mode, blocks writes) |
| **Additive DDL Execution** | **NO** (Only runs bundled migration files) | **YES** (Runs `create_all`, `ALTER TABLE ADD COLUMN`, missing indexes) |
| **Master Data Synchronization** | **NO** | **YES** (`MasterDataSyncService().sync_all()`) |
| **Secret Re-encryption** | **NO** | **YES** (`_rotate_email_passwords()`) |

#### The Architectural Risk:
Because `SchemaUpgradeService` automatically executes additive DDL (`create_all` and `ALTER TABLE ADD COLUMN`) on startup, developers can add columns to SQLAlchemy models and run `main.py` without writing an Alembic migration. The application will function locally on that developer's SQLite database, but clean installations, CI test fixtures, or environments migrated purely via Alembic will not receive those schema changes unless `SchemaUpgradeService` runs. This is precisely how `requires_decree_43` and `subject_to_goeic_inspection` entered the database without migrations.

---

## 4. Weekly Interest (The Cost of Inaction)

If these technical debt items remain unresolved, the system incurs the following recurring costs every week:

1. **Query Degradation & Disk I/O Overhead (~5–10% latency creep per month):**
   As shipment, container, and customs records accumulate, the 71 unindexed foreign key columns cause SQLite to execute $O(N)$ full table scans on every joined query, foreign key validation, and record deletion.
2. **Silent Schema Drift & CI False Positives (~2–4 engineering hours/week):**
   The 7 ignored drift items mask real migration omissions. New developers or AI subagents modifying tariffs or inspection modules will inherit unmigrated columns, risking inconsistent test outcomes and brittle merge gates.
3. **Data Desynchronization & State Drift (~1–2 operational support tickets/week):**
   Having container information stored in JSON blobs across 3 tables while `shipment_containers` exists inevitably leads to status mismatches (e.g. container marked returned in freight booking but active in demurrage tracking).
4. **Desktop UI Freezes & Lock Contention (Intermittent 30s hangs):**
   SQLite single-writer locks combined with connection pool sizes of 20 and long-running OCR or PDF exports cause sporadic `database is locked` timeouts in the Flutter desktop UI.
5. **Repository Clutter & Storage Overhead (~350+ MB wasted disk space):**
   Stale root databases and unpruned backup directories increase repository backup sizes and slow down development workstation synchronization.

---

## 5. Top 5 Prioritized Items for Database & Models

| Rank | Item ID | Title | Why It Matters First |
|:---:|---|---|---|
| **1** | **DATA-07** | **Index 71 Unindexed Foreign Keys** | Direct, immediate, and zero-risk performance gain across all joined queries, file dashboard loads, and referential integrity deletes. Purely additive; 100% compliant with Naming Freeze. |
| **2** | **DATA-04 & DATA-05 & DATA-06** | **Eliminate the 7 Schema Drift Exceptions** | Closes unmigrated DDL debt, creates the missing inspection indexes, fixes the inspection review session FK, and cleans `scripts/schema_drift_ignore.txt` down to 0 exceptions. |
| **3** | **DATA-09** | **Enforce `NOT NULL` & Server Defaults on 38 Status Columns** | Hardens state machine integrity across customs, shipping, closure, and demurrage workflows, preventing silent `NULL` status corruptions. |
| **4** | **DATA-015 & DATA-016** | **Clean Up Stale Root DBs & Retarget 5 Legacy Scripts** | Moves `sorour_logistics_OLD.db.db` and orphan backups to `db_archive/` / `backups/`, updates scripts, and eliminates false-defect risks during codebase audits. |
| **5** | **DATA-017** | **Unify Migration Execution & Disable Production Auto-DDL** | Ensures all schema modifications are captured in immutable Alembic migrations, eliminating the loophole where `SchemaUpgradeService` creates unversioned schema drift. |

---

## 6. Items Needing Owner's Decision

1. **Alembic Downgrades Policy vs Backup Restoration Doctrine:**
   - *Current State:* 4 migrations have `pass` in `downgrade()`, and `database/migration_runner.py` states rollback is always backup restore.
   - *Decision Needed:* Does the project officially declare Alembic `downgrade()` unsupported and raise an immediate error if invoked, or must developers write reversible `downgrade()` logic for all future migrations?
2. **Container Relational Normalization vs Dual-Write JSON Retention:**
   - *Current State:* Containers exist in `shipment_containers` AND as JSON in 3 tables (`demurrage_trackings.containers`, `shipment_bookings.containers_data`, `cargo_shipping_records.containers_loading_data`).
   - *Decision Needed:* Can we deprecate reading from the JSON columns in the backend service layer and transition to `shipment_containers` as the single canonical source of truth, retaining the JSON columns only for backward-compatible serialization under the Naming Freeze?
3. **Disabling Runtime Auto-DDL in Production Builds:**
   - *Current State:* `SchemaUpgradeService` automatically executes `ALTER TABLE ADD COLUMN` for missing model columns at application boot.
   - *Decision Needed:* Should runtime additive auto-DDL be disabled or restricted to development environments, requiring all production DDL changes to be delivered strictly through verified Alembic migration scripts?
4. **Relational Extraction of GRN and Financial Settlement Line Items:**
   - *Current State:* GRN lines (`warehouse_receiving_records.grn_items`) and settlement expense lines (`financial_settlement_records.expense_invoices`) are JSON blobs.
   - *Decision Needed:* Approve the creation of new relational child tables (`warehouse_grn_items` and `settlement_allocated_expenses`) to enable structured SQL reporting and cross-reconciliation.

---

## 7. Cross-Area Handoffs

- **Handoff to Backend Services (B-LAYER):**
  - Update service layer models to eliminate `None` writes to the 38 status columns.
  - When writing container updates, ensure synchronization with `shipment_containers` rather than writing exclusively to JSON blobs.
  - Coordinate the relocation of the 5 legacy scripts referencing `sorour_logistics_OLD.db.db`.
- **Handoff to Frontend Desktop (F-LAYER):**
  - Verify that Flutter models handle normalized container entities and do not rely on raw nested JSON parsing from `ShipmentBooking` or `DemurrageTracking`.
  - Ensure status chips have fallback styling for legacy rows while `NOT NULL` migrations are rolled out.
- **Handoff to CI / DevOps & Automation (OPS-LAYER):**
  - Add a pre-commit / PR-gate check forbidding post-merge edits to existing files in `alembic/versions/`.
  - Add an automated retention pruner for manual backups in `backups/` and prevent `.db` files from being committed or left in the repo root.
