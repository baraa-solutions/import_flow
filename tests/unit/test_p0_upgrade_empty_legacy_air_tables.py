"""P0-UPGRADE tests: backup-first startup cleanup of EMPTY legacy air-freight tables.

All databases are synthetic and created strictly inside pytest's ``tmp_path``.
``check_merge_source`` MUST remain strictly fail-closed for all direct callers.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect
from sqlalchemy.pool import NullPool

from database import merge_source_guard, migration_runner
from database.database import Base
from database.merge_source_guard import (
    check_merge_source,
    drop_empty_legacy_air_freight_tables,
    inspect_empty_legacy_air_freight_layout,
)
from database.schema_upgrade_service import SchemaUpgradeService
from scripts.restore_database import restore_database
from utils.db_safety import clear_maintenance_mode, is_maintenance_mode

LEGACY_REV = "f9a1b2c3d4e5"


def _create_legacy_db(db_path: Path, *, revision: str = LEGACY_REV, both: bool = True) -> None:
    """Create a synthetic SQLite DB with the legacy air-freight layout (record_id / session_id)."""
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL PRIMARY KEY)")
        conn.execute("INSERT INTO alembic_version VALUES (?)", (revision,))
        conn.execute("CREATE TABLE import_files (import_file_id INTEGER PRIMARY KEY AUTOINCREMENT)")
        conn.execute("CREATE TABLE shipment_bookings (booking_id INTEGER PRIMARY KEY AUTOINCREMENT)")
        conn.execute(
            """
            CREATE TABLE air_shipment_records (
                record_id INTEGER NOT NULL PRIMARY KEY,
                record_code VARCHAR(50) NOT NULL,
                import_file_id INTEGER NOT NULL,
                booking_id INTEGER,
                FOREIGN KEY(import_file_id) REFERENCES import_files (import_file_id) ON DELETE CASCADE,
                FOREIGN KEY(booking_id) REFERENCES shipment_bookings (booking_id) ON DELETE SET NULL
            )
            """
        )
        if both:
            conn.execute(
                """
                CREATE TABLE draft_awb_review_sessions (
                    session_id INTEGER NOT NULL PRIMARY KEY,
                    session_code VARCHAR(50) NOT NULL,
                    import_file_id INTEGER NOT NULL,
                    air_record_id INTEGER,
                    FOREIGN KEY(import_file_id) REFERENCES import_files (import_file_id) ON DELETE CASCADE,
                    FOREIGN KEY(air_record_id) REFERENCES air_shipment_records (record_id) ON DELETE SET NULL
                )
                """
            )
        conn.commit()
    finally:
        conn.close()


def _pk_columns(db_path: Path, table: str) -> list[str]:
    conn = sqlite3.connect(str(db_path))
    try:
        return [r[1] for r in conn.execute(f'PRAGMA table_info("{table}")').fetchall() if r[5] > 0]
    finally:
        conn.close()


def _table_names(db_path: Path) -> set[str]:
    conn = sqlite3.connect(str(db_path))
    try:
        return {
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
        }
    finally:
        conn.close()


def _make_engine(db_path: Path):
    return create_engine(f"sqlite:///{db_path.as_posix()}", poolclass=NullPool)


@pytest.fixture(autouse=True)
def _reset_maintenance_mode():
    clear_maintenance_mode()
    yield
    clear_maintenance_mode()


def test_check_merge_source_remains_strict_for_empty_legacy_pair(tmp_path: Path):
    """Direct guard callers (like alembic CLI) must keep refusing even when tables are empty."""
    db_path = tmp_path / "empty_legacy.db"
    _create_legacy_db(db_path)
    engine = _make_engine(db_path)
    try:
        with engine.connect() as conn:
            with pytest.raises(RuntimeError, match="Legacy air freight layout"):
                check_merge_source(conn)
            assert inspect_empty_legacy_air_freight_layout(conn) == {
                "from_revision": LEGACY_REV,
                "tables": ["draft_awb_review_sessions", "air_shipment_records"],
            }
    finally:
        engine.dispose()


@pytest.mark.parametrize("table,insert_sql", [
    (
        "air_shipment_records",
        "INSERT INTO air_shipment_records (record_id, record_code, import_file_id) VALUES (1, 'AR-1', 1)",
    ),
    (
        "draft_awb_review_sessions",
        "INSERT INTO draft_awb_review_sessions (session_id, session_code, import_file_id) VALUES (1, 'AWB-1', 1)",
    ),
])
def test_startup_refuses_when_either_legacy_table_has_data(tmp_path: Path, table: str, insert_sql: str):
    db_path = tmp_path / f"nonempty_{table}.db"
    backups_dir = tmp_path / "backups"
    _create_legacy_db(db_path)
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute("INSERT INTO import_files (import_file_id) VALUES (1)")
        conn.execute(insert_sql)
        conn.commit()
    finally:
        conn.close()

    engine = _make_engine(db_path)
    try:
        res = SchemaUpgradeService.execute_safe_startup_upgrade(
            db_path=str(db_path),
            target_engine=engine,
            metadata=Base.metadata,
            backups_dir=backups_dir,
        )
    finally:
        engine.dispose()

    assert res["status"] == "maintenance_mode"
    assert is_maintenance_mode() is True
    assert "air_shipment_records" in _table_names(db_path)
    assert "draft_awb_review_sessions" in _table_names(db_path)
    assert _pk_columns(db_path, "air_shipment_records") == ["record_id"]
    assert _pk_columns(db_path, "draft_awb_review_sessions") == ["session_id"]
    assert not backups_dir.exists() or list(backups_dir.glob("*.db")) == []


def test_startup_refuses_when_external_fk_references_legacy_table(tmp_path: Path):
    db_path = tmp_path / "external_fk.db"
    _create_legacy_db(db_path)
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute(
            """
            CREATE TABLE external_ref (
                ext_id INTEGER PRIMARY KEY,
                air_record_id INTEGER REFERENCES air_shipment_records (record_id)
            )
            """
        )
        conn.commit()
    finally:
        conn.close()

    engine = _make_engine(db_path)
    try:
        with engine.connect() as sa_conn:
            assert inspect_empty_legacy_air_freight_layout(sa_conn) is None
        res = SchemaUpgradeService.execute_safe_startup_upgrade(
            db_path=str(db_path),
            target_engine=engine,
            metadata=Base.metadata,
            backups_dir=tmp_path / "backups",
        )
    finally:
        engine.dispose()

    assert res["status"] == "maintenance_mode"
    assert is_maintenance_mode() is True
    assert {"air_shipment_records", "draft_awb_review_sessions"} <= _table_names(db_path)


def test_startup_refuses_when_view_references_legacy_table(tmp_path: Path):
    db_path = tmp_path / "view_ref.db"
    _create_legacy_db(db_path)
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute("CREATE VIEW v_air AS SELECT record_id FROM air_shipment_records")
        conn.commit()
    finally:
        conn.close()

    engine = _make_engine(db_path)
    try:
        with engine.connect() as sa_conn:
            assert inspect_empty_legacy_air_freight_layout(sa_conn) is None
    finally:
        engine.dispose()


def test_startup_refuses_ambiguous_revision_even_when_empty(tmp_path: Path):
    db_path = tmp_path / "ambiguous.db"
    _create_legacy_db(db_path, revision="d5f1a3c7e9b2")
    engine = _make_engine(db_path)
    try:
        with engine.connect() as sa_conn:
            assert inspect_empty_legacy_air_freight_layout(sa_conn) is None
        res = SchemaUpgradeService.execute_safe_startup_upgrade(
            db_path=str(db_path),
            target_engine=engine,
            metadata=Base.metadata,
            backups_dir=tmp_path / "backups",
        )
    finally:
        engine.dispose()

    assert res["status"] == "maintenance_mode"
    assert {"air_shipment_records", "draft_awb_review_sessions"} <= _table_names(db_path)


def test_startup_refuses_partial_single_legacy_table(tmp_path: Path):
    db_path = tmp_path / "partial.db"
    _create_legacy_db(db_path, both=False)
    engine = _make_engine(db_path)
    try:
        with engine.connect() as sa_conn:
            assert inspect_empty_legacy_air_freight_layout(sa_conn) is None
        res = SchemaUpgradeService.execute_safe_startup_upgrade(
            db_path=str(db_path),
            target_engine=engine,
            metadata=Base.metadata,
            backups_dir=tmp_path / "backups",
        )
    finally:
        engine.dispose()

    assert res["status"] == "maintenance_mode"
    assert "air_shipment_records" in _table_names(db_path)


def test_backup_failure_aborts_before_any_table_drop(tmp_path: Path, monkeypatch):
    db_path = tmp_path / "backup_fail.db"
    _create_legacy_db(db_path)

    def _boom(*args, **kwargs):
        raise OSError("disk full during pre-migration backup")

    monkeypatch.setattr(migration_runner, "take_pre_migration_backup", _boom)

    engine = _make_engine(db_path)
    try:
        res = SchemaUpgradeService.execute_safe_startup_upgrade(
            db_path=str(db_path),
            target_engine=engine,
            metadata=Base.metadata,
            backups_dir=tmp_path / "backups",
        )
    finally:
        engine.dispose()

    assert res["status"] == "maintenance_mode"
    assert is_maintenance_mode() is True
    # CRITICAL: both legacy tables must still be intact when backup fails.
    assert _pk_columns(db_path, "air_shipment_records") == ["record_id"]
    assert _pk_columns(db_path, "draft_awb_review_sessions") == ["session_id"]


def test_drop_helper_rolls_back_and_refuses_if_not_empty(tmp_path: Path):
    db_path = tmp_path / "helper_nonempty.db"
    _create_legacy_db(db_path)
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute("INSERT INTO import_files (import_file_id) VALUES (1)")
        conn.execute(
            "INSERT INTO air_shipment_records (record_id, record_code, import_file_id) VALUES (9, 'AR-9', 1)"
        )
        conn.commit()
    finally:
        conn.close()

    engine = _make_engine(db_path)
    try:
        with engine.begin() as sa_conn:
            with pytest.raises(RuntimeError, match="Refusing to drop legacy air freight tables"):
                drop_empty_legacy_air_freight_tables(sa_conn)
    finally:
        engine.dispose()

    assert _pk_columns(db_path, "air_shipment_records") == ["record_id"]
    assert _pk_columns(db_path, "draft_awb_review_sessions") == ["session_id"]


def test_backup_first_cleanup_and_restore_preserves_legacy_schema(tmp_path: Path, monkeypatch):
    """Backup taken BEFORE drop must preserve both legacy tables with original PKs & table count."""
    db_path = tmp_path / "backup_restore.db"
    backups_dir = tmp_path / "backups"
    _create_legacy_db(db_path)
    pre_tables = _table_names(db_path)

    # Verify ordering: the moment drop is called, a verified pre_migration backup + receipt must exist.
    order_events: list[str] = []
    real_backup = migration_runner.take_pre_migration_backup
    real_drop = merge_source_guard.drop_empty_legacy_air_freight_tables

    def _spy_backup(*args, **kwargs):
        b = real_backup(*args, **kwargs)
        order_events.append("backup_verified")
        assert b.path.exists()
        assert b.path.with_suffix(".db.json").exists()
        return b

    def _spy_drop(conn):
        order_events.append("drop_called")
        bkp_files = list(backups_dir.glob("pre_migration_*.db"))
        assert len(bkp_files) == 1
        assert bkp_files[0].with_suffix(".db.json").exists()
        # Backup MUST still contain BOTH legacy tables with original PKs.
        assert _pk_columns(bkp_files[0], "air_shipment_records") == ["record_id"]
        assert _pk_columns(bkp_files[0], "draft_awb_review_sessions") == ["session_id"]
        return real_drop(conn)

    def _fake_upgrade(eng, backup=None):
        order_events.append("alembic_upgrade")
        assert backup is not None
        # Confirm unmodified check_merge_source passes after drop.
        with eng.connect() as c:
            check_merge_source(c)
        return migration_runner.get_head_revision()

    monkeypatch.setattr(migration_runner, "take_pre_migration_backup", _spy_backup)
    monkeypatch.setattr(merge_source_guard, "drop_empty_legacy_air_freight_tables", _spy_drop)
    monkeypatch.setattr(migration_runner, "upgrade_to_head", _fake_upgrade)

    engine = _make_engine(db_path)
    try:
        res = SchemaUpgradeService.execute_safe_startup_upgrade(
            db_path=str(db_path),
            target_engine=engine,
            metadata=Base.metadata,
            backups_dir=backups_dir,
        )
    finally:
        engine.dispose()

    assert res["status"] == "upgraded_successfully"
    assert res["legacy_air_tables_dropped"] == ["draft_awb_review_sessions", "air_shipment_records"]
    assert order_events == ["backup_verified", "drop_called", "alembic_upgrade"]

    # After simulated upgrade, restore from the pre_migration backup created by startup.
    pre_mig_files = list(backups_dir.glob("pre_migration_*.db"))
    assert len(pre_mig_files) == 1
    receipt = json.loads(pre_mig_files[0].with_suffix(".db.json").read_text(encoding="utf-8"))
    assert receipt["integrity"] == "ok"
    assert receipt["from_revision"] == LEGACY_REV

    assert restore_database(pre_mig_files[0], db_path, confirm=True, backups_dir=backups_dir) is True

    # Mandatory assertions: exact same table count and original legacy PKs restored.
    assert _table_names(db_path) == pre_tables
    assert _pk_columns(db_path, "air_shipment_records") == ["record_id"]
    assert _pk_columns(db_path, "draft_awb_review_sessions") == ["session_id"]


def test_mid_drop_failure_rolls_back_both_tables_atomically(tmp_path: Path):
    """HIGH #1 regression guard: failure after first DROP TABLE MUST roll back BOTH tables."""
    db_path = tmp_path / "mid_drop_rollback.db"
    _create_legacy_db(db_path)

    dropped_seen: list[str] = []

    class _FailOnSecondDropConn(sqlite3.Connection):
        def execute(self, sql, *args, **kwargs):
            if isinstance(sql, str) and "DROP TABLE" in sql.upper():
                dropped_seen.append(sql)
                if "air_shipment_records" in sql.lower():
                    raise RuntimeError("simulated mid-drop failure on second table")
            return super().execute(sql, *args, **kwargs)

    engine = create_engine(
        f"sqlite:///{db_path.as_posix()}",
        poolclass=NullPool,
        creator=lambda: sqlite3.connect(str(db_path), factory=_FailOnSecondDropConn),
    )
    try:
        with engine.connect() as sa_conn:
            with pytest.raises(RuntimeError, match="simulated mid-drop failure"):
                drop_empty_legacy_air_freight_tables(sa_conn)
    finally:
        engine.dispose()

    # Confirm first DROP TABLE actually executed before the simulated failure on the second.
    assert any("draft_awb_review_sessions" in s for s in dropped_seen)
    assert any("air_shipment_records" in s for s in dropped_seen)
    # CRITICAL: BOTH tables must survive intact after rollback.
    assert {"air_shipment_records", "draft_awb_review_sessions"} <= _table_names(db_path)
    assert _pk_columns(db_path, "air_shipment_records") == ["record_id"]
    assert _pk_columns(db_path, "draft_awb_review_sessions") == ["session_id"]


def test_auto_pre_upgrade_snapshot_failure_aborts_before_drop(tmp_path: Path, monkeypatch):
    db_path = tmp_path / "snap_fail.db"
    _create_legacy_db(db_path)

    def _boom(*args, **kwargs):
        raise OSError("cannot write auto_pre_upgrade snapshot")

    monkeypatch.setattr(SchemaUpgradeService, "_take_snapshot", classmethod(_boom))
    engine = _make_engine(db_path)
    try:
        res = SchemaUpgradeService.execute_safe_startup_upgrade(
            db_path=str(db_path),
            target_engine=engine,
            metadata=Base.metadata,
            backups_dir=tmp_path / "backups",
        )
    finally:
        engine.dispose()

    assert res["status"] == "maintenance_mode"
    assert {"air_shipment_records", "draft_awb_review_sessions"} <= _table_names(db_path)


def test_missing_receipt_aborts_before_drop(tmp_path: Path, monkeypatch):
    """MEDIUM #2 guard: missing/tampered receipt immediately before drop refuses without DDL."""
    db_path = tmp_path / "missing_receipt.db"
    backups_dir = tmp_path / "backups"
    _create_legacy_db(db_path)
    real_backup = migration_runner.take_pre_migration_backup

    def _backup_then_delete_receipt(*args, **kwargs):
        b = real_backup(*args, **kwargs)
        b.path.with_suffix(".db.json").unlink()
        return b

    monkeypatch.setattr(migration_runner, "take_pre_migration_backup", _backup_then_delete_receipt)
    engine = _make_engine(db_path)
    try:
        res = SchemaUpgradeService.execute_safe_startup_upgrade(
            db_path=str(db_path),
            target_engine=engine,
            metadata=Base.metadata,
            backups_dir=backups_dir,
        )
    finally:
        engine.dispose()

    assert res["status"] == "maintenance_mode"
    assert "backup verification failed" in res["error"]
    assert _pk_columns(db_path, "air_shipment_records") == ["record_id"]
    assert _pk_columns(db_path, "draft_awb_review_sessions") == ["session_id"]


def test_startup_refuses_when_trigger_references_legacy_table(tmp_path: Path):
    db_path = tmp_path / "trigger_ref.db"
    _create_legacy_db(db_path)
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute(
            """
            CREATE TRIGGER trg_after_air AFTER INSERT ON air_shipment_records
            BEGIN
                SELECT 1;
            END
            """
        )
        conn.commit()
    finally:
        conn.close()

    engine = _make_engine(db_path)
    try:
        res = SchemaUpgradeService.execute_safe_startup_upgrade(
            db_path=str(db_path),
            target_engine=engine,
            metadata=Base.metadata,
            backups_dir=tmp_path / "backups",
        )
    finally:
        engine.dispose()

    assert res["status"] == "maintenance_mode"
    assert {"air_shipment_records", "draft_awb_review_sessions"} <= _table_names(db_path)


def test_startup_refuses_unknown_and_at_head_revisions(tmp_path: Path):
    head_rev = migration_runner.get_head_revision()
    for rev in ("deadbeef1234", head_rev):
        db_path = tmp_path / f"rev_{rev}.db"
        _create_legacy_db(db_path, revision=rev)
        engine = _make_engine(db_path)
        try:
            res = SchemaUpgradeService.execute_safe_startup_upgrade(
                db_path=str(db_path),
                target_engine=engine,
                metadata=Base.metadata,
                backups_dir=tmp_path / f"bkp_{rev}",
            )
        finally:
            engine.dispose()
        assert res["status"] == "maintenance_mode"
        assert {"air_shipment_records", "draft_awb_review_sessions"} <= _table_names(db_path)


def test_startup_refuses_composite_pk_and_composite_fk(tmp_path: Path):
    # Composite PK on legacy table
    db_pk = tmp_path / "comp_pk.db"
    conn = sqlite3.connect(str(db_pk))
    try:
        conn.execute("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL PRIMARY KEY)")
        conn.execute("INSERT INTO alembic_version VALUES (?)", (LEGACY_REV,))
        conn.execute("CREATE TABLE air_shipment_records (record_id INT, sub_id INT, PRIMARY KEY (record_id, sub_id))")
        conn.execute("CREATE TABLE draft_awb_review_sessions (session_id INT PRIMARY KEY)")
        conn.commit()
    finally:
        conn.close()

    engine_pk = _make_engine(db_pk)
    try:
        with engine_pk.connect() as c:
            assert inspect_empty_legacy_air_freight_layout(c) is None
    finally:
        engine_pk.dispose()

    # Composite FK from third table
    db_fk = tmp_path / "comp_fk.db"
    _create_legacy_db(db_fk)
    conn = sqlite3.connect(str(db_fk))
    try:
        conn.execute(
            """
            CREATE TABLE ext_comp (
                a INT,
                b INT,
                FOREIGN KEY (a, b) REFERENCES air_shipment_records (record_id, record_code)
            )
            """
        )
        conn.commit()
    finally:
        conn.close()

    engine_fk = _make_engine(db_fk)
    try:
        with engine_fk.connect() as c:
            assert inspect_empty_legacy_air_freight_layout(c) is None
    finally:
        engine_fk.dispose()


def test_idempotent_restart_after_cleanup_and_upgrade(tmp_path: Path, monkeypatch):
    db_path = tmp_path / "idempotent.db"
    backups_dir = tmp_path / "backups"
    _create_legacy_db(db_path)
    head_rev = migration_runner.get_head_revision()

    def _fake_upgrade(eng, backup=None):
        with eng.begin() as c:
            c.exec_driver_sql(f"UPDATE alembic_version SET version_num = '{head_rev}'")
        return head_rev

    monkeypatch.setattr(migration_runner, "upgrade_to_head", _fake_upgrade)
    engine = _make_engine(db_path)
    try:
        res1 = SchemaUpgradeService.execute_safe_startup_upgrade(
            db_path=str(db_path),
            target_engine=engine,
            metadata=Base.metadata,
            backups_dir=backups_dir,
        )
        res2 = SchemaUpgradeService.execute_safe_startup_upgrade(
            db_path=str(db_path),
            target_engine=engine,
            metadata=Base.metadata,
            backups_dir=backups_dir,
        )
    finally:
        engine.dispose()

    assert res1["status"] == "upgraded_successfully"
    assert res1["legacy_air_tables_dropped"] == ["draft_awb_review_sessions", "air_shipment_records"]
    assert res2["status"] == "upgraded_successfully"
    assert res2["legacy_air_tables_dropped"] == []
    assert is_maintenance_mode() is False
