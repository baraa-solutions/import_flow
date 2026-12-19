# Known Issues — ImportFlow ERP

## 1. `alembic upgrade head` on a completely empty (0-table) SQLite database fails at `7b9f96a13954`

- **Revision:** `7b9f96a13954` (`alembic/versions/7b9f96a13954_add_supplier_code.py`, pre-existing from `2026-08-06` on `origin/main`).
- **Symptom:** Running `alembic upgrade head` directly against a blank 0-table SQLite database fails with:
  ```text
  KeyError: 'supplier_code'
  ```
  inside `op.batch_alter_table("suppliers")` -> `batch_op.alter_column("supplier_code", ...)`.
- **Root Cause:** `d70d67c34bda_initial_tables.py` creates `suppliers` without a `supplier_code` column, while `7b9f96a13954_add_supplier_code.py` assumes `suppliers.supplier_code` already exists and alters its nullability.
- **Practical Impact:** None on normal application installations or upgrades. On a fresh installation (`DbState.FRESH`), `SchemaUpgradeService.execute_safe_startup_upgrade` (`database/schema_upgrade_service.py`) and `database/migration_runner.py` do **not** run `alembic upgrade head` from revision `base`; instead they create the current schema via `Base.metadata.create_all` and stamp `alembic_version` directly to `head` (`stamp_head`). Existing databases at or above baseline already contain `suppliers.supplier_code` and upgrade cleanly to `head`.

## 2. Five pre-existing Alembic `autogenerate` diffs on an upgraded snapshot of `sorour_logistics.db`

Running `alembic.autogenerate.produce_migrations` / `compare_metadata` (`render_as_batch=True`) against an isolated snapshot of `sorour_logistics.db` upgraded to Alembic `head` (`e9b4c2d1f0a3`) reports **0** missing/extra tables and **0** missing/extra columns, and reports **5** table-level pre-existing differences (11 generated operations):

1. **`certificate_records`**: `op.drop_constraint(op.f('uq_certificate_records_certificate_code'), 'certificate_records', type_='unique')`
   - Observed: `alembic/versions/c7e2f8a1b3d9_w2_7_doc_versions_and_cert_records.py` creates `certificate_code` with `unique=True` AND calls `op.create_index("ix_certificate_records_certificate_code", ..., unique=True)`, whereas `modules/certifications/model.py` (`CertificateRecord.certificate_code`) declares `unique=True, index=True`.
2. **`customs_tariffs`**: `op.alter_column(..., 'requires_decree_43', nullable=False)` and `op.alter_column(..., 'subject_to_goeic_inspection', nullable=False)`
   - Observed: In the upgraded snapshot of `sorour_logistics.db`, both columns are nullable at the SQLite DDL level, whereas `modules/customs_tariff/model.py` defines `nullable=False` for both. Both are listed in `scripts/schema_drift_ignore.txt`.
3. **`inspection_certificate_review_sessions`**: `op.create_foreign_key(op.f('fk_inspection_certificate_review_sessions_inspection_request_id_inspection_requests'), ..., 'inspection_requests', ['inspection_request_id'], ['request_id'])`
   - Observed: `alembic/versions/e8c2a4f6d1b3_add_inspection_requests_and_linkage.py` adds `inspection_request_id` via `batch_op.add_column` without a foreign key constraint, whereas `modules/import_documentation/model.py` declares `ForeignKey("inspection_requests.request_id")`. Listed in `scripts/schema_drift_ignore.txt`.
4. **`inspection_requests`**: four `op.create_index` calls (`ix_inspection_requests_assessment_id`, `ix_inspection_requests_inspection_body_id`, `ix_inspection_requests_po_id`, `ix_inspection_requests_supplier_id`)
   - Observed: `alembic/versions/e8c2a4f6d1b3_add_inspection_requests_and_linkage.py` did not create these four secondary indexes that `modules/inspection_requests/model.py` declares with `index=True`. All four are listed in `scripts/schema_drift_ignore.txt`.
5. **`trade_remedy_measures`**: `op.drop_constraint(op.f('uq_trade_remedy_measure_code'), ...)`, `op.drop_index(op.f('ix_trade_remedy_measures_measure_code'), ...)`, `op.create_index(op.f('ix_trade_remedy_measures_measure_code'), ..., ['measure_code'], unique=True)`
   - Observed: `alembic/versions/ff11aa22bb33_create_trade_remedy_measures.py` creates `sa.UniqueConstraint('measure_code', name='uq_trade_remedy_measure_code')` plus a non-unique index `ix_trade_remedy_measures_measure_code` (`unique=False`), whereas `modules/customs_tariff/model.py` (`TradeRemedyMeasure.measure_code`) declares `unique=True, index=True`.

- **Fresh DB & Drift Guard Status:**
  - `check_schema_drift.py` (with `scripts/schema_drift_ignore.txt`) reports **0** diffs on the upgraded snapshot of `sorour_logistics.db`.
  - On a fresh temporary SQLite DB outside the repository created directly via `Base.metadata.create_all`, `alembic.autogenerate.compare_metadata` reports **0** diffs (`CREATE_ALL_DIFFS_COUNT: 0`, `CREATE_ALL_DIFFS: []`).
