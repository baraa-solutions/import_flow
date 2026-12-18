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
