"""
Unit Tests for Production Sync Module
Tests comparison, backup creation, and push/pull sync logic.

Every test runs on temp copies: the service's DEV_DB / PROD_DB / BACKUPS_DIR / ROOT_DIR / DIST_DIR /
STANDALONE_DIR are patched into a per-test temp folder, so nothing here can write to dist/ or the repo DB.
"""
import shutil
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from database.database import Base
from modules.production_sync import service as sync_service
from modules.production_sync.service import ProductionSyncService
from modules.production_sync.schemas import (
    SyncComparisonResponseSchema,
    SyncActionResponseSchema,
    BackupsListResponseSchema,
)

REAL_PATHS = {
    name: getattr(sync_service, name)
    for name in ("ROOT_DIR", "STANDALONE_DIR", "DEV_DB", "PROD_DB", "BACKUPS_DIR", "DIST_DIR")
}


class TestProductionSyncBackend(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
        TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)
        Base.metadata.create_all(bind=self.engine)
        self.db = TestingSessionLocal()
        self.service = ProductionSyncService(self.db)

        # Isolated workspace: <tmp>/sorour_logistics.db (dev) and <tmp>/dist/.../sorour_logistics.db (prod)
        self.tmp_root = Path(tempfile.mkdtemp(prefix="psync_test_"))
        self.addCleanup(shutil.rmtree, self.tmp_root, ignore_errors=True)
        dist_dir = self.tmp_root / "dist"
        standalone_dir = dist_dir / "Sorour_Logistics_Standalone"
        self.dev_db = self.tmp_root / "sorour_logistics.db"
        self.prod_db = standalone_dir / "sorour_logistics.db"
        self.backups_dir = self.tmp_root / "backups"
        patcher = patch.multiple(
            sync_service,
            ROOT_DIR=self.tmp_root,
            STANDALONE_DIR=standalone_dir,
            DEV_DB=self.dev_db,
            PROD_DB=self.prod_db,
            BACKUPS_DIR=self.backups_dir,
            DIST_DIR=dist_dir,
        )
        patcher.start()
        self.addCleanup(patcher.stop)

        dev_conn = sqlite3.connect(self.dev_db)
        dev_conn.execute(
            "CREATE TABLE IF NOT EXISTS currencies (currency_id INTEGER PRIMARY KEY, currency_name TEXT);"
        )
        dev_conn.execute("INSERT OR IGNORE INTO currencies VALUES (1, 'initial');")
        dev_conn.commit()
        dev_conn.close()

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(bind=self.engine)
        self.engine.dispose()

    def test_paths_are_isolated_from_the_repo(self):
        for name, real in REAL_PATHS.items():
            patched = getattr(sync_service, name)
            self.assertTrue(
                str(patched).startswith(str(self.tmp_root)),
                f"{name} must point into the temp workspace, got {patched} (real: {real})",
            )

    def test_get_comparison(self):
        comp = self.service.get_comparison()
        self.assertIsInstance(comp, SyncComparisonResponseSchema)
        self.assertTrue(comp.dev_stats.exists)
        self.assertGreaterEqual(comp.total_tables, 1)
        self.assertIsInstance(comp.tables, list)

    def test_create_safety_backup(self):
        backup = self.service.create_safety_backup(self.dev_db, tag="test_unit")
        self.assertTrue(backup.filename.endswith(".db"))
        self.assertGreaterEqual(backup.size_kb, 0.0)
        self.assertTrue(Path(backup.filepath).exists())

    def test_list_backups(self):
        self.service.create_safety_backup(self.dev_db, tag="test_list")
        backups_resp = self.service.list_backups()
        self.assertIsInstance(backups_resp, BackupsListResponseSchema)
        self.assertGreaterEqual(backups_resp.total_backups, 1)

    @patch("version_manager.bump_version")
    def test_sync_dev_to_prod(self, mock_bump):
        res = self.service.sync_dev_to_prod()
        self.assertIsInstance(res, SyncActionResponseSchema)
        self.assertTrue(res.success)
        self.assertEqual(res.action, "PUSH_TO_PROD")
        self.assertTrue(self.prod_db.exists())
        self.assertTrue(str(res.details["prod_path"]).startswith(str(self.tmp_root)))
        conn = sqlite3.connect(self.prod_db)
        rows = conn.execute("SELECT currency_id, currency_name FROM currencies;").fetchall()
        conn.close()
        self.assertEqual(rows, [(1, "initial")])

    def test_restore_backup_success(self):
        """Create a backup, then restore it — verify restore response is correct and safety backup is created."""
        # Create a backup first
        backup = self.service.create_safety_backup(self.dev_db, tag="test_restore_source")
        self.assertTrue(Path(backup.filepath).exists())

        # Restore it to dev
        from modules.production_sync.schemas import RestoreBackupResponseSchema
        result = self.service.restore_backup(filename=backup.filename, target="dev")
        self.assertIsInstance(result, RestoreBackupResponseSchema)
        self.assertTrue(result.success)
        self.assertEqual(result.restored_from, backup.filename)
        self.assertEqual(result.target, "dev")
        # Safety backup should have been created (not empty)
        self.assertNotEqual(result.safety_backup_created, "")

    def test_restore_backup_nonexistent_raises(self):
        """Attempting to restore a nonexistent backup should raise FileNotFoundError."""
        with self.assertRaises(FileNotFoundError):
            self.service.restore_backup(filename="nonexistent_backup_99999.db", target="dev")

    def test_smart_non_destructive_migrate_upsert_edits(self):
        """Verify that edits to existing rows in src_db are updated in target_db (UPSERT)."""
        import sqlite3
        import tempfile
        with tempfile.TemporaryDirectory() as tmpdir:
            src_path = Path(tmpdir) / "src.db"
            tgt_path = Path(tmpdir) / "tgt.db"

            # Create src
            conn_src = sqlite3.connect(src_path)
            conn_src.execute(
                "CREATE TABLE currencies (currency_id INTEGER PRIMARY KEY, currency_name TEXT, decimal_places INTEGER);"
            )
            conn_src.execute("INSERT INTO currencies VALUES (1, 'Updated Name', 4);")
            conn_src.execute("INSERT INTO currencies VALUES (2, 'New Item', 2);")
            conn_src.commit()
            conn_src.close()

            # Create tgt with old value for currency_id=1
            conn_tgt = sqlite3.connect(tgt_path)
            conn_tgt.execute(
                "CREATE TABLE currencies (currency_id INTEGER PRIMARY KEY, currency_name TEXT, decimal_places INTEGER);"
            )
            conn_tgt.execute("INSERT INTO currencies VALUES (1, 'Old Name', 2);")
            conn_tgt.commit()
            conn_tgt.close()

            # Run migration
            res = self.service._smart_non_destructive_migrate(src_path, tgt_path)
            self.assertEqual(res["status"], "migrated_safely")

            # Check target has updated row
            conn_tgt = sqlite3.connect(tgt_path)
            rows = conn_tgt.execute(
                "SELECT currency_id, currency_name, decimal_places FROM currencies ORDER BY currency_id;"
            ).fetchall()
            conn_tgt.close()

            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0], (1, 'Updated Name', 4))
            self.assertEqual(rows[1], (2, 'New Item', 2))

    def test_smart_non_destructive_migrate_protects_operational_user_data(self):
        """Verify that user-entered operational data in target is NOT overwritten by Dev test data."""
        import sqlite3
        import tempfile
        with tempfile.TemporaryDirectory() as tmpdir:
            src_path = Path(tmpdir) / "dev.db"
            tgt_path = Path(tmpdir) / "prod.db"

            # Create src (Dev) with dummy test import file
            conn_src = sqlite3.connect(src_path)
            conn_src.execute("CREATE TABLE import_files (id INTEGER PRIMARY KEY, file_number TEXT, notes TEXT);")
            conn_src.execute("INSERT INTO import_files VALUES (1, 'DEV-DUMMY-001', 'Test note from Dev');")
            conn_src.execute("INSERT INTO import_files VALUES (2, 'DEV-NEW-002', 'Newly added in Dev');")
            conn_src.commit()
            conn_src.close()

            # Create tgt (Prod) with REAL user data for id=1
            conn_tgt = sqlite3.connect(tgt_path)
            conn_tgt.execute("CREATE TABLE import_files (id INTEGER PRIMARY KEY, file_number TEXT, notes TEXT);")
            conn_tgt.execute("INSERT INTO import_files VALUES (1, 'REAL-PROD-USER-FILE-001', 'Important Client Data');")
            conn_tgt.commit()
            conn_tgt.close()

            # Run migration with preserve_target_user_data=True
            res = self.service._smart_non_destructive_migrate(src_path, tgt_path, preserve_target_user_data=True)
            self.assertEqual(res["status"], "migrated_safely")

            # Check target: id=1 MUST remain 'REAL-PROD-USER-FILE-001' (Protected!) and id=2 is inserted
            conn_tgt = sqlite3.connect(tgt_path)
            rows = conn_tgt.execute("SELECT id, file_number, notes FROM import_files ORDER BY id;").fetchall()
            conn_tgt.close()

            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0], (1, 'REAL-PROD-USER-FILE-001', 'Important Client Data'))
            self.assertEqual(rows[1], (2, 'DEV-NEW-002', 'Newly added in Dev'))

    def test_get_comparison_detects_new_column_in_dev(self):
        """
        When Dev DB has a new column in an existing table that Prod DB doesn't have,
        get_comparison() must flag it as has_schema_diff=True and is_fully_synchronized=False.
        """
        import sqlite3, tempfile
        from modules.production_sync import service as sync_service

        with tempfile.TemporaryDirectory() as tmpdir:
            dev_path = Path(tmpdir) / "dev.db"
            prod_path = Path(tmpdir) / "prod.db"

            # Dev DB: table with extra column 'notes'
            conn_dev = sqlite3.connect(dev_path)
            conn_dev.execute("CREATE TABLE products (id INTEGER PRIMARY KEY, name TEXT, notes TEXT);")
            conn_dev.execute("INSERT INTO products VALUES (1, 'Apple', 'fresh');")
            conn_dev.commit()
            conn_dev.close()

            # Prod DB: same table WITHOUT 'notes' column, same row count
            conn_prod = sqlite3.connect(prod_path)
            conn_prod.execute("CREATE TABLE products (id INTEGER PRIMARY KEY, name TEXT);")
            conn_prod.execute("INSERT INTO products VALUES (1, 'Apple');")
            conn_prod.commit()
            conn_prod.close()

            # Monkey-patch service paths
            original_dev = sync_service.DEV_DB
            original_prod = sync_service.PROD_DB
            sync_service.DEV_DB = dev_path
            sync_service.PROD_DB = prod_path
            try:
                comp = self.service.get_comparison()
                # Must NOT be fully synchronized — schema differs
                self.assertFalse(comp.is_fully_synchronized,
                    "Should NOT be fully synchronized when Dev has new column Prod lacks")
                self.assertGreater(comp.schema_diffs_count, 0,
                    "schema_diffs_count must be > 0 when Dev has new columns")

                # Find the 'products' table item
                tbl = next((t for t in comp.tables if t.table_name == "products"), None)
                self.assertIsNotNone(tbl)
                self.assertTrue(tbl.has_schema_diff, "products table must have has_schema_diff=True")
                self.assertIn("notes", tbl.new_columns, "'notes' must appear in new_columns")
                self.assertTrue(tbl.needs_sync, "products table must need sync")
            finally:
                sync_service.DEV_DB = original_dev
                sync_service.PROD_DB = original_prod

    def test_get_comparison_detects_new_table_in_dev(self):
        """
        When Dev DB has a table that doesn't exist in Prod DB,
        get_comparison() must flag it as is_new_table=True and is_fully_synchronized=False.
        """
        import sqlite3, tempfile
        from modules.production_sync import service as sync_service

        with tempfile.TemporaryDirectory() as tmpdir:
            dev_path = Path(tmpdir) / "dev.db"
            prod_path = Path(tmpdir) / "prod.db"

            # Dev DB: two tables
            conn_dev = sqlite3.connect(dev_path)
            conn_dev.execute("CREATE TABLE products (id INTEGER PRIMARY KEY, name TEXT);")
            conn_dev.execute("CREATE TABLE new_feature_table (id INTEGER PRIMARY KEY, data TEXT);")
            conn_dev.execute("INSERT INTO products VALUES (1, 'Apple');")
            conn_dev.commit()
            conn_dev.close()

            # Prod DB: only one table (missing new_feature_table)
            conn_prod = sqlite3.connect(prod_path)
            conn_prod.execute("CREATE TABLE products (id INTEGER PRIMARY KEY, name TEXT);")
            conn_prod.execute("INSERT INTO products VALUES (1, 'Apple');")
            conn_prod.commit()
            conn_prod.close()

            # Monkey-patch service paths
            original_dev = sync_service.DEV_DB
            original_prod = sync_service.PROD_DB
            sync_service.DEV_DB = dev_path
            sync_service.PROD_DB = prod_path
            try:
                comp = self.service.get_comparison()
                self.assertFalse(comp.is_fully_synchronized,
                    "Should NOT be fully synchronized when Dev has a new table")
                self.assertGreater(comp.schema_diffs_count, 0)

                new_tbl = next((t for t in comp.tables if t.table_name == "new_feature_table"), None)
                self.assertIsNotNone(new_tbl)
                self.assertTrue(new_tbl.is_new_table)
                self.assertTrue(new_tbl.has_schema_diff)
                self.assertTrue(new_tbl.needs_sync)
            finally:
                sync_service.DEV_DB = original_dev
                sync_service.PROD_DB = original_prod

    def test_get_comparison_fully_synced_when_schema_identical(self):
        """
        When Dev and Prod have identical tables, columns, and row counts,
        get_comparison() must report is_fully_synchronized=True.
        """
        import sqlite3, tempfile
        from modules.production_sync import service as sync_service

        with tempfile.TemporaryDirectory() as tmpdir:
            dev_path = Path(tmpdir) / "dev.db"
            prod_path = Path(tmpdir) / "prod.db"

            for db_path in [dev_path, prod_path]:
                conn = sqlite3.connect(db_path)
                conn.execute("CREATE TABLE products (id INTEGER PRIMARY KEY, name TEXT);")
                conn.execute("INSERT INTO products VALUES (1, 'Apple');")
                conn.commit()
                conn.close()

            original_dev = sync_service.DEV_DB
            original_prod = sync_service.PROD_DB
            sync_service.DEV_DB = dev_path
            sync_service.PROD_DB = prod_path
            try:
                comp = self.service.get_comparison()
                self.assertTrue(comp.is_fully_synchronized,
                    "Should be fully synchronized when schema and data are identical")
                self.assertEqual(comp.schema_diffs_count, 0)
                self.assertEqual(comp.differing_tables_count, 0)
            finally:
                sync_service.DEV_DB = original_dev
                sync_service.PROD_DB = original_prod

    def test_check_remote_update_returns_schema(self):
        """
        Verify check_remote_update() executes safely, handles offline/online states,
        and returns a valid RemoteUpdateCheckResponseSchema instance.
        """
        from modules.production_sync.schemas import RemoteUpdateCheckResponseSchema
        result = self.service.check_remote_update()
        self.assertIsInstance(result, RemoteUpdateCheckResponseSchema)
        self.assertIsNotNone(result.current_version)
        self.assertGreaterEqual(result.current_build, 1)
        self.assertIn(result.check_status, ["success", "no_update", "offline", "error"])

    def test_sync_dev_to_prod_blocks_identical_db_paths(self):
        """sync_dev_to_prod must raise 400 when DEV_DB and PROD_DB resolve to the same file."""
        from fastapi import HTTPException
        original_prod = sync_service.PROD_DB
        sync_service.PROD_DB = self.dev_db
        try:
            with self.assertRaises(HTTPException) as cm:
                self.service.sync_dev_to_prod()
            self.assertEqual(cm.exception.status_code, 400)
            self.assertIn("نفس المسار", cm.exception.detail)
        finally:
            sync_service.PROD_DB = original_prod

    def test_pull_prod_to_dev_blocks_identical_db_paths(self):
        """pull_prod_to_dev must raise 400 when DEV_DB and PROD_DB resolve to the same file."""
        from fastapi import HTTPException
        original_prod = sync_service.PROD_DB
        sync_service.PROD_DB = self.dev_db
        try:
            with self.assertRaises(HTTPException) as cm:
                self.service.pull_prod_to_dev()
            self.assertEqual(cm.exception.status_code, 400)
            self.assertIn("نفس المسار", cm.exception.detail)
        finally:
            sync_service.PROD_DB = original_prod

    def test_pull_prod_to_dev_blocks_overwriting_custom_database_path(self):
        """pull_prod_to_dev must raise 403 when DATABASE_PATH points to a custom live DB."""
        import os
        from fastapi import HTTPException
        custom_db = self.tmp_root / "custom_prod.db"
        sqlite3.connect(custom_db).close()
        original_dev = sync_service.DEV_DB
        sync_service.DEV_DB = custom_db
        old_env = os.environ.get("DATABASE_PATH")
        os.environ["DATABASE_PATH"] = str(custom_db)
        try:
            with self.assertRaises(HTTPException) as cm:
                self.service.pull_prod_to_dev()
            self.assertEqual(cm.exception.status_code, 403)
            self.assertIn("DATABASE_PATH", cm.exception.detail)
        finally:
            sync_service.DEV_DB = original_dev
            if old_env is None:
                os.environ.pop("DATABASE_PATH", None)
            else:
                os.environ["DATABASE_PATH"] = old_env

    def test_restore_backup_blocks_restoring_onto_backup_file_itself(self):
        """restore_backup must raise 400 when target database is identical to the backup file."""
        from fastapi import HTTPException
        backup = self.service.create_safety_backup(self.dev_db, tag="test_self_restore")
        original_dev = sync_service.DEV_DB
        sync_service.DEV_DB = Path(backup.filepath)
        try:
            with self.assertRaises(HTTPException) as cm:
                self.service.restore_backup(filename=backup.filename, target="dev")
            self.assertEqual(cm.exception.status_code, 400)
            self.assertIn("نفس ملف النسخة", cm.exception.detail)
        finally:
            sync_service.DEV_DB = original_dev

    def test_system_version_info_honors_custom_database_path(self):
        """get_system_version_info reports the active database matching DATABASE_PATH."""
        import os
        custom_db = self.tmp_root / "custom_live.db"
        sqlite3.connect(custom_db).close()
        old_env = os.environ.get("DATABASE_PATH")
        os.environ["DATABASE_PATH"] = str(custom_db)
        try:
            info = self.service.get_system_version_info()
            self.assertEqual(info.database_path, "custom_live.db")
        finally:
            if old_env is None:
                os.environ.pop("DATABASE_PATH", None)
            else:
                os.environ["DATABASE_PATH"] = old_env

    def test_copied_fresh_never_copies_exclude_tables(self):
        """When target_db does not exist yet, EXCLUDE tables must never be copied into it."""
        src_path = self.tmp_root / "fresh_src.db"
        tgt_path = self.tmp_root / "fresh_out" / "prod.db"

        conn_src = sqlite3.connect(src_path)
        conn_src.execute("CREATE TABLE currencies (currency_id INTEGER PRIMARY KEY, currency_name TEXT);")
        conn_src.execute("INSERT INTO currencies VALUES (1, 'USD');")
        conn_src.execute("CREATE TABLE email_settings (id INTEGER PRIMARY KEY, smtp_host TEXT);")
        conn_src.execute("INSERT INTO email_settings VALUES (1, 'smtp.secret');")
        conn_src.execute("CREATE TABLE refresh_tokens (id INTEGER PRIMARY KEY, token_hash TEXT);")
        conn_src.execute("INSERT INTO refresh_tokens VALUES (1, 'secret_hash');")
        conn_src.execute("CREATE TABLE revoked_tokens (id INTEGER PRIMARY KEY, jti TEXT);")
        conn_src.execute("INSERT INTO revoked_tokens VALUES (1, 'revoked_jti');")
        conn_src.execute("CREATE TABLE alembic_version (version_num TEXT PRIMARY KEY);")
        conn_src.execute("INSERT INTO alembic_version VALUES ('be26ad451c39');")
        conn_src.execute("CREATE TABLE production_sync_logs (log_id INTEGER PRIMARY KEY, notes TEXT);")
        conn_src.execute("INSERT INTO production_sync_logs VALUES (1, 'dev_log');")
        conn_src.commit()
        conn_src.close()

        res = self.service._smart_non_destructive_migrate(src_path, tgt_path)
        self.assertEqual(res["status"], "copied_fresh")
        self.assertEqual(
            res["excluded_tables_skipped"],
            ["alembic_version", "email_settings", "production_sync_logs", "refresh_tokens", "revoked_tokens"],
        )

        conn_tgt = sqlite3.connect(tgt_path)
        tables = {
            r[0]
            for r in conn_tgt.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%';")
        }
        rows = conn_tgt.execute("SELECT currency_id, currency_name FROM currencies;").fetchall()
        conn_tgt.close()

        self.assertEqual(tables, {"currencies"})
        self.assertEqual(rows, [(1, "USD")])

    def test_copied_fresh_fails_closed_before_creating_target_on_unknown_table(self):
        """An unclassified table in src_db must abort before creating target_db."""
        src_path = self.tmp_root / "unknown_src.db"
        tgt_path = self.tmp_root / "never_created" / "prod.db"
        conn_src = sqlite3.connect(src_path)
        conn_src.execute("CREATE TABLE mystery_unclassified_table (id INTEGER PRIMARY KEY);")
        conn_src.commit()
        conn_src.close()

        with self.assertRaises(RuntimeError):
            self.service._smart_non_destructive_migrate(src_path, tgt_path)
        self.assertFalse(tgt_path.exists())

    @patch("version_manager.bump_version")
    def test_sync_dev_to_prod_reports_failure_on_migrated_with_errors(self, mock_bump):
        """sync_dev_to_prod must report success=False and PARTIAL_FAILURE when migration has errors."""
        err_result = {
            "status": "migrated_with_errors",
            "tables_added": 0,
            "columns_added": 0,
            "rows_merged": 0,
            "excluded_tables_skipped": [],
            "errors": [{"stage": "row_sync", "table": "currencies", "error": "boom"}],
        }
        with patch.object(self.service, "_smart_non_destructive_migrate", return_value=err_result):
            res = self.service.sync_dev_to_prod()
        self.assertFalse(res.success)
        mock_bump.assert_not_called()
        logs = self.service.repo.get_recent_logs(limit=5)
        push_logs = [lg for lg in logs if lg.action_type == "PUSH_TO_PROD"]
        self.assertTrue(push_logs)
        self.assertEqual(push_logs[0].status, "PARTIAL_FAILURE")

    @patch("version_manager.bump_version")
    def test_sync_dev_to_prod_surfaces_alt_dist_db_errors(self, mock_bump):
        """Errors syncing secondary dist DBs must be reported in details['alt_db_sync_errors']."""
        alt_db = self.tmp_root / "dist" / "sorour_logistics.db"
        alt_db.parent.mkdir(parents=True, exist_ok=True)
        sqlite3.connect(alt_db).close()

        def _fake_migrate(src, tgt, preserve_target_user_data=True):
            if Path(tgt).resolve() == alt_db.resolve():
                raise RuntimeError("alt db locked")
            return {
                "status": "migrated_safely",
                "tables_added": 0,
                "columns_added": 0,
                "rows_merged": 0,
                "excluded_tables_skipped": [],
                "errors": [],
            }

        with patch.object(self.service, "_smart_non_destructive_migrate", side_effect=_fake_migrate):
            res = self.service.sync_dev_to_prod()

        self.assertFalse(res.success)
        self.assertIn("alt_db_sync_errors", res.details)
        self.assertEqual(len(res.details["alt_db_sync_errors"]), 1)
        self.assertIn("alt db locked", res.details["alt_db_sync_errors"][0]["error"])

    def test_pull_prod_to_dev_reports_failure_on_migrated_with_errors(self):
        """pull_prod_to_dev must report success=False and PARTIAL_FAILURE when migration has errors."""
        self.prod_db.parent.mkdir(parents=True, exist_ok=True)
        sqlite3.connect(self.prod_db).close()
        err_result = {
            "status": "migrated_with_errors",
            "tables_added": 0,
            "columns_added": 0,
            "rows_merged": 0,
            "excluded_tables_skipped": [],
            "errors": [{"stage": "alter_table", "table": "currencies", "error": "schema fail"}],
        }
        with patch.object(self.service, "_smart_non_destructive_migrate", return_value=err_result):
            res = self.service.pull_prod_to_dev()
        self.assertFalse(res.success)
        logs = self.service.repo.get_recent_logs(limit=5)
        pull_logs = [lg for lg in logs if lg.action_type == "PULL_TO_DEV"]
        self.assertTrue(pull_logs)
        self.assertEqual(pull_logs[0].status, "PARTIAL_FAILURE")




