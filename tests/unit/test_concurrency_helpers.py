"""
Unit tests for C2-T31 Batch 1 concurrency helpers in ``modules/common/concurrency.py``.

Covers:
- ``ConcurrencyConflictException`` structured 409 payload (both ``code`` and ``error``).
- ``begin_write_tx(db)``: clean session, stale deferred transaction rollback, dirty/new/deleted guard,
  ``SQLITE_BUSY`` / ``SQLITE_BUSY_SNAPSHOT`` bounded retry and HTTP 503 fallback.
- ``cas_update(...)``: atomic CAS success, 409 conflict + audit log, optional ``expected_version=None``
  auto-bump + ``missing_version`` counter, missing record 404, ``extra_where``, and 503 on busy.
- Real multi-threaded SQLite WAL contention (10 threads with ``threading.Barrier``).
- FastAPI 503 response with ``Retry-After: 1`` header and ``DATABASE_BUSY`` / ``CONCURRENCY_CONFLICT``
  entries in ``system_messages.CATALOG``.
"""
from __future__ import annotations

import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import Boolean, Column, DateTime, Integer, String, create_engine, event
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.pool import StaticPool

from modules.common import system_messages as sm
from modules.common.concurrency import (
    ConcurrencyConflictException,
    ConcurrencyConflictLog,
    DatabaseBusyException,
    begin_write_tx,
    cas_update,
    get_missing_version_count,
    get_missing_version_counts,
    is_sqlite_busy_error,
    record_missing_version,
    reset_missing_version_counts,
    run_write_tx,
)

LocalBase = declarative_base()


class DummyItem(LocalBase):
    __tablename__ = "dummy_versioned_items"

    item_id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False)
    balance = Column(Integer, nullable=False, default=0)
    is_active = Column(Boolean, nullable=False, default=True)
    version = Column(Integer, nullable=False, default=1)
    updated_at = Column(DateTime, nullable=True)
    updated_by = Column(String(100), nullable=True)


def _sqlite_busy_operational_error(error_code: int = 5, msg: str = "database is locked") -> OperationalError:
    orig = sqlite3.OperationalError(msg)
    # In Python 3.11+, sqlite_errorcode is a writable/present attribute on sqlite3.Error subclasses
    # or can be simulated via a lightweight wrapper if read-only on built-in type.
    try:
        orig.sqlite_errorcode = error_code  # type: ignore[attr-defined]
        exc_orig = orig
    except AttributeError:
        class _FakeSqliteOrig(Exception):
            def __init__(self, message: str, code: int):
                super().__init__(message)
                self.sqlite_errorcode = code

        exc_orig = _FakeSqliteOrig(msg, error_code)
    return OperationalError("BEGIN IMMEDIATE", {}, exc_orig)


@pytest.fixture
def memory_session_factory():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    LocalBase.metadata.create_all(engine)
    ConcurrencyConflictLog.__table__.create(bind=engine, checkfirst=True)
    Factory = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    yield Factory
    engine.dispose()


@pytest.fixture
def wal_session_factory(tmp_path: Path):
    db_file = tmp_path / "wal_concurrency.db"
    engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False, "timeout": 30},
        pool_size=15,
        max_overflow=15,
    )

    @event.listens_for(engine, "connect")
    def _pragmas(dbapi_conn, _conn_record):
        cur = dbapi_conn.cursor()
        try:
            cur.execute("PRAGMA journal_mode = WAL;")
            cur.execute("PRAGMA synchronous = NORMAL;")
            cur.execute("PRAGMA foreign_keys = ON;")
            cur.execute("PRAGMA busy_timeout = 30000;")
        finally:
            cur.close()

    LocalBase.metadata.create_all(engine)
    ConcurrencyConflictLog.__table__.create(bind=engine, checkfirst=True)
    Factory = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    yield Factory
    engine.dispose()


@pytest.fixture(autouse=True)
def _reset_counters():
    reset_missing_version_counts()
    yield
    reset_missing_version_counts()


def test_concurrency_conflict_exception_includes_code_and_error():
    now = datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc)
    exc = ConcurrencyConflictException(
        entity="Currency",
        record_id=7,
        current_version=3,
        submitted_version=2,
        updated_at=now,
        updated_by="ahmed",
    )
    assert exc.status_code == 409
    assert exc.detail["code"] == "CONCURRENCY_CONFLICT"
    assert exc.detail["error"] == "CONCURRENCY_CONFLICT"
    assert exc.detail["entity"] == "Currency"
    assert exc.detail["record_id"] == 7
    assert exc.detail["current_version"] == 3
    assert exc.detail["submitted_version"] == 2
    assert exc.detail["updated_by"] == "ahmed"
    assert exc.detail["updated_at"] == now.isoformat()


def test_system_messages_register_concurrency_and_busy_codes():
    assert "CONCURRENCY_CONFLICT" in sm.CATALOG
    assert "DATABASE_BUSY" in sm.CATALOG
    rendered_conflict = sm.render_en("CONCURRENCY_CONFLICT", {}, "note")
    rendered_busy = sm.render_en("DATABASE_BUSY", {}, "note")
    assert rendered_conflict and "{" not in rendered_conflict
    assert rendered_busy and "{" not in rendered_busy


def test_begin_write_tx_acquires_immediate_lock_after_clean_select(memory_session_factory):
    db = memory_session_factory()
    try:
        db.add(DummyItem(name="Initial", balance=10, version=1))
        db.commit()

        # Simulate pre-handler SELECT (e.g. get_current_user)
        row = db.query(DummyItem).first()
        assert row is not None
        assert db.in_transaction()
        raw_conn = db.connection().connection.dbapi_connection
        assert raw_conn.in_transaction is False

        begin_write_tx(db)
        assert raw_conn.in_transaction is True
    finally:
        db.close()


def test_begin_write_tx_rolls_back_stale_deferred_tx_when_clean(memory_session_factory):
    db = memory_session_factory()
    try:
        conn = db.connection()
        conn.exec_driver_sql("BEGIN DEFERRED")
        raw_conn = conn.connection.dbapi_connection
        assert raw_conn.in_transaction is True

        begin_write_tx(db)
        assert raw_conn.in_transaction is True
    finally:
        db.close()


def test_begin_write_tx_raises_on_dirty_new_or_deleted_session(memory_session_factory):
    # 1. dirty
    db = memory_session_factory()
    try:
        item = DummyItem(name="A", balance=1, version=1)
        db.add(item)
        db.commit()
        item.name = "Modified"
        assert item in db.dirty
        with pytest.raises(RuntimeError, match="dirty Session"):
            begin_write_tx(db)
        assert item in db.dirty
        db.rollback()
    finally:
        db.close()

    # 2. new
    db = memory_session_factory()
    try:
        new_item = DummyItem(name="New", balance=2, version=1)
        db.add(new_item)
        assert new_item in db.new
        with pytest.raises(RuntimeError, match="dirty Session"):
            begin_write_tx(db)
        assert new_item in db.new
        db.rollback()
    finally:
        db.close()

    # 3. deleted
    db = memory_session_factory()
    try:
        item = DummyItem(name="Del", balance=3, version=1)
        db.add(item)
        db.commit()
        db.delete(item)
        assert item in db.deleted
        with pytest.raises(RuntimeError, match="dirty Session"):
            begin_write_tx(db)
        assert item in db.deleted
        db.rollback()
    finally:
        db.close()


@pytest.mark.parametrize("sqlite_code", [5, 517])
def test_is_sqlite_busy_error_detects_busy_and_snapshot_codes(sqlite_code):
    err = _sqlite_busy_operational_error(sqlite_code, "lock contention")
    assert is_sqlite_busy_error(err) is True


def test_is_sqlite_busy_error_ignores_non_busy_operational_error():
    orig = sqlite3.OperationalError("no such table: missing_tbl")
    err = OperationalError("SELECT 1", {}, orig)
    assert is_sqlite_busy_error(err) is False


def test_begin_write_tx_retries_transient_busy_then_succeeds(memory_session_factory):
    db = memory_session_factory()
    try:
        calls = {"n": 0}
        real_acquire = __import__(
            "modules.common.sequence_generator", fromlist=["_acquire_sqlite_write_lock"]
        )._acquire_sqlite_write_lock

        def flaky_acquire(session):
            calls["n"] += 1
            if calls["n"] <= 2:
                raise _sqlite_busy_operational_error(517, "database is locked")
            return real_acquire(session)

        with patch("modules.common.concurrency._acquire_sqlite_write_lock", side_effect=flaky_acquire), patch(
            "modules.common.concurrency.time.sleep"
        ) as mock_sleep:
            begin_write_tx(db, max_retries=3, retry_min_delay=0.01, retry_max_delay=0.02)

        assert calls["n"] == 3
        assert mock_sleep.call_count == 2
        assert db.connection().connection.dbapi_connection.in_transaction is True
    finally:
        db.close()


@pytest.mark.parametrize("sqlite_code", [5, 517])
def test_begin_write_tx_raises_503_after_exhausting_busy_retries(memory_session_factory, sqlite_code):
    db = memory_session_factory()
    try:
        err = _sqlite_busy_operational_error(sqlite_code, "database is locked")
        with patch("modules.common.concurrency._acquire_sqlite_write_lock", side_effect=err), patch(
            "modules.common.concurrency.time.sleep"
        ) as mock_sleep:
            with pytest.raises(DatabaseBusyException) as exc_info:
                begin_write_tx(db, max_retries=2, retry_min_delay=0.01, retry_max_delay=0.02)

        exc = exc_info.value
        assert isinstance(exc, HTTPException)
        assert exc.status_code == 503
        assert exc.detail["code"] == "DATABASE_BUSY"
        assert exc.headers["Retry-After"] == "1"
        assert mock_sleep.call_count == 2
    finally:
        db.close()


def test_begin_write_tx_re_raises_non_busy_operational_error(memory_session_factory):
    db = memory_session_factory()
    try:
        orig = sqlite3.OperationalError("disk I/O error")
        err = OperationalError("BEGIN IMMEDIATE", {}, orig)
        with patch("modules.common.concurrency._acquire_sqlite_write_lock", side_effect=err):
            with pytest.raises(OperationalError):
                begin_write_tx(db)
    finally:
        db.close()


def test_begin_write_tx_non_sqlite_dialect_skips_sqlite_lock():
    db = MagicMock()
    db.dirty = set()
    db.new = set()
    db.deleted = set()
    db.in_transaction.return_value = True
    conn = MagicMock()
    conn.dialect.name = "postgresql"
    db.connection.return_value = conn

    begin_write_tx(db)
    db.rollback.assert_called_once()
    conn.exec_driver_sql.assert_not_called()


def test_cas_update_success_conflict_optional_none_and_missing(memory_session_factory):
    db = memory_session_factory()
    try:
        item = DummyItem(name="USD", balance=100, version=1, is_active=True, updated_by="init")
        db.add(item)
        db.commit()
        item_id = item.item_id

        # 1. Explicit expected_version=1 -> bumps to 2 and refreshes cached ORM row
        begin_write_tx(db)
        new_ver = cas_update(
            db,
            DummyItem,
            item_id,
            {"name": "USD-1", "balance": DummyItem.balance + 25, "updated_by": "user_a"},
            expected_version=1,
            current_user_name="user_a",
        )
        db.commit()
        assert new_ver == 2
        assert item.version == 2
        assert item.name == "USD-1"
        assert item.balance == 125

        # 2. Stale expected_version=1 -> 409 CONCURRENCY_CONFLICT + audit log
        begin_write_tx(db)
        with pytest.raises(ConcurrencyConflictException) as exc_info:
            cas_update(
                db,
                DummyItem,
                item_id,
                {"name": "USD-stale"},
                expected_version=1,
                current_user_name="user_b",
            )
        exc = exc_info.value
        assert exc.status_code == 409
        assert exc.detail["code"] == "CONCURRENCY_CONFLICT"
        assert exc.detail["error"] == "CONCURRENCY_CONFLICT"
        assert exc.detail["current_version"] == 2
        assert exc.detail["submitted_version"] == 1
        assert exc.detail["updated_by"] == "user_a"

        logs = db.query(ConcurrencyConflictLog).filter_by(record_id=item_id).all()
        assert len(logs) == 1
        assert logs[0].entity_name == "DummyItem"
        assert logs[0].attempted_by == "user_b"
        assert logs[0].conflicting_user == "user_a"

        # 3. Optional expected_version=None -> succeeds, bumps version 2->3, increments counter
        begin_write_tx(db)
        new_ver = cas_update(
            db,
            DummyItem,
            item_id,
            {"name": "USD-legacy"},
            expected_version=None,
            action="legacy_patch",
            current_user_name="legacy_client",
        )
        db.commit()
        assert new_ver == 3
        assert item.version == 3
        assert item.name == "USD-legacy"
        assert get_missing_version_count("DummyItem", "legacy_patch") == 1
        assert get_missing_version_counts()[("DummyItem", "legacy_patch")] == 1

        # 4. Missing record -> 404
        begin_write_tx(db)
        with pytest.raises(HTTPException) as not_found_exc:
            cas_update(db, DummyItem, 999999, {"name": "Nope"}, expected_version=1)
        assert not_found_exc.value.status_code == 404
    finally:
        db.close()


def test_cas_update_extra_where_and_busy_503(memory_session_factory):
    db = memory_session_factory()
    try:
        item = DummyItem(name="Inactive", balance=10, is_active=False, version=1)
        db.add(item)
        db.commit()
        item_id = item.item_id

        # extra_where blocks update when is_active is False -> 404
        begin_write_tx(db)
        with pytest.raises(HTTPException) as exc_info:
            cas_update(
                db,
                DummyItem,
                item_id,
                {"name": "Reactivate?"},
                expected_version=1,
                extra_where=[DummyItem.is_active.is_(True)],
            )
        assert exc_info.value.status_code == 404

        # SQLITE_BUSY during execute -> 503 DATABASE_BUSY (never 500)
        begin_write_tx(db)
        busy_err = _sqlite_busy_operational_error(5, "database is locked")
        with patch.object(db, "execute", side_effect=busy_err):
            with pytest.raises(DatabaseBusyException) as busy_exc:
                cas_update(db, DummyItem, item_id, {"name": "Blocked"}, expected_version=1)
        assert busy_exc.value.status_code == 503
        assert busy_exc.value.detail["code"] == "DATABASE_BUSY"
        assert busy_exc.value.headers["Retry-After"] == "1"
    finally:
        db.close()


def test_10_threads_cas_update_with_barrier(wal_session_factory):
    db = wal_session_factory()
    item = DummyItem(name="Contended", balance=0, version=1, is_active=True)
    db.add(item)
    db.commit()
    item_id = item.item_id
    db.close()

    barrier = threading.Barrier(10)
    results = []
    lock = threading.Lock()

    def worker(idx: int):
        sess = wal_session_factory()
        try:
            barrier.wait(timeout=10)
            begin_write_tx(sess)
            new_ver = cas_update(
                sess,
                DummyItem,
                item_id,
                {"name": f"worker-{idx}", "updated_by": f"user-{idx}"},
                expected_version=1,
                current_user_name=f"user-{idx}",
            )
            sess.commit()
            with lock:
                results.append(("ok", new_ver))
        except ConcurrencyConflictException as exc:
            with lock:
                results.append(("conflict", exc.status_code))
        except Exception as exc:
            with lock:
                results.append(("error", repr(exc)))
        finally:
            sess.close()

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(10)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=20)

    oks = [r for r in results if r[0] == "ok"]
    conflicts = [r for r in results if r[0] == "conflict"]
    errors = [r for r in results if r[0] == "error"]
    assert errors == []
    assert oks == [("ok", 2)]
    assert len(conflicts) == 9
    assert all(c[1] == 409 for c in conflicts)


def test_10_threads_optional_version_none_all_succeed_and_increment_version(wal_session_factory):
    db = wal_session_factory()
    item = DummyItem(name="Legacy", balance=0, version=1, is_active=True)
    db.add(item)
    db.commit()
    item_id = item.item_id
    db.close()

    barrier = threading.Barrier(10)
    results = []
    lock = threading.Lock()

    def worker(idx: int):
        sess = wal_session_factory()
        try:
            barrier.wait(timeout=10)

            def _do_write(s):
                begin_write_tx(s)
                v = cas_update(
                    s,
                    DummyItem,
                    item_id,
                    {"balance": DummyItem.balance + 1},
                    expected_version=None,
                    action="legacy_increment",
                    current_user_name=f"legacy-{idx}",
                )
                s.commit()
                return v

            new_ver = run_write_tx(sess, _do_write)
            with lock:
                results.append(("ok", new_ver))
        except Exception as exc:
            with lock:
                results.append(("error", repr(exc)))
        finally:
            sess.close()

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(10)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=20)

    assert len([r for r in results if r[0] == "ok"]) == 10
    assert get_missing_version_count("DummyItem", "legacy_increment") == 10

    verify = wal_session_factory()
    try:
        final_row = verify.query(DummyItem).filter_by(item_id=item_id).one()
        assert final_row.version == 11
        assert final_row.balance == 10
    finally:
        verify.close()


def test_fastapi_returns_503_with_retry_after_header_on_database_busy():
    test_app = FastAPI()

    @test_app.get("/busy")
    def _busy():
        raise DatabaseBusyException()

    client = TestClient(test_app)
    resp = client.get("/busy")
    assert resp.status_code == 503
    assert resp.headers.get("Retry-After") == "1"
    assert resp.json()["detail"]["code"] == "DATABASE_BUSY"


def test_record_missing_version_is_thread_safe():
    barrier = threading.Barrier(8)

    def _inc():
        barrier.wait(timeout=5)
        for _ in range(25):
            record_missing_version("Currency", "update")

    threads = [threading.Thread(target=_inc) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=10)

    assert get_missing_version_count("Currency", "update") == 200
    assert get_missing_version_count() == 200
