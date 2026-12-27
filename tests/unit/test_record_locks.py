"""Comprehensive unit & API tests for Phase 2 pessimistic edit lock engine."""

import json
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from alembic import command
from fastapi import Depends, FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import settings
from database import migration_runner
from database.database import Base, get_db
from modules.audit_logs.model import AuditLog
from modules.auth.router import get_current_user
from modules.auth.security import create_access_token
from utils.cache_manager import memory_cache
from modules.auth.seed_rbac import (
    DERIVED_GRANTS,
    ONE_TIME_ROLE_GRANTS,
    PERMISSIONS_CATALOG,
    ROLES_CONFIG,
    seed_rbac,
)
from modules.record_locks.model import RecordLock
from modules.record_locks.router import router as record_locks_router
from modules.record_locks.service import (
    EDIT_LOCK_HEADER,
    RecordLockService,
    assert_edit_lock_valid,
    require_record_edit_lock,
)
from modules.users.model import Role, User


def _build_test_env(tmp_path: Path):
    db_file = tmp_path / "record_locks_test.db"
    engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False},
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    db = TestingSessionLocal()
    seed_rbac(db)
    roles = {r.role_code: r for r in db.query(Role).all()}

    admin = User(
        username="lock_admin",
        email="lock_admin@example.com",
        hashed_password="x",
        full_name="Lock Admin",
        role="ADMIN",
        role_id=roles["ADMIN"].role_id,
        is_active=True,
    )
    alice = User(
        username="alice",
        email="alice@example.com",
        hashed_password="x",
        full_name="Alice Ops",
        role="OPERATOR",
        role_id=roles["LOGISTICS_OPERATOR"].role_id,
        is_active=True,
    )
    bob = User(
        username="bob",
        email="bob@example.com",
        hashed_password="x",
        full_name="Bob Manager",
        role="MANAGER",
        role_id=roles["GENERAL_MANAGER"].role_id,
        is_active=True,
    )
    db.add_all([admin, alice, bob])
    db.commit()
    for u in (admin, alice, bob):
        db.refresh(u)
    db.close()

    return db_file, engine, TestingSessionLocal, {
        "admin": admin.username,
        "alice": alice.username,
        "bob": bob.username,
    }, {
        "admin": create_access_token({"sub": str(admin.user_id), "tv": admin.token_version or 0}),
        "alice": create_access_token({"sub": str(alice.user_id), "tv": alice.token_version or 0}),
        "bob": create_access_token({"sub": str(bob.user_id), "tv": bob.token_version or 0}),
    }


def _make_client(SessionLocal, active_user_ref: dict):
    app = FastAPI()
    app.include_router(record_locks_router)

    @app.put("/api/v1/test-entities/{po_id}")
    def update_optional(
        po_id: int,
        _lock=Depends(require_record_edit_lock("purchase_order", id_param="po_id", require_lock=False)),
    ):
        return {"ok": True, "po_id": po_id}

    @app.put("/api/v1/test-entities-strict/{po_id}")
    def update_strict(
        po_id: int,
        _lock=Depends(require_record_edit_lock("purchase_order", id_param="po_id", require_lock=True)),
    ):
        return {"ok": True, "po_id": po_id}

    def override_get_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    def override_get_current_user(db=Depends(override_get_db)):
        return db.query(User).filter(User.username == active_user_ref["username"]).first()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_get_current_user
    return TestClient(app)


@pytest.fixture
def lock_env(tmp_path: Path):
    memory_cache.clear_all()
    db_file, engine, SessionLocal, users, tokens = _build_test_env(tmp_path)
    active = {"username": users["alice"]}
    client = _make_client(SessionLocal, active)
    try:
        yield {
            "db_file": db_file,
            "engine": engine,
            "SessionLocal": SessionLocal,
            "users": users,
            "tokens": tokens,
            "active": active,
            "client": client,
        }
    finally:
        memory_cache.clear_all()
        engine.dispose()


def test_settings_defaults_and_rbac_admin_only():
    assert settings.REQUIRE_RECORD_VERSION is True
    assert settings.RECORD_LOCK_HEARTBEAT_TIMEOUT_SECONDS == 300
    assert settings.RECORD_LOCK_IDLE_TIMEOUT_SECONDS == 900
    assert settings.RECORD_LOCK_IDLE_WARNING_SECONDS == 780
    assert settings.RECORD_LOCK_HEARTBEAT_INTERVAL_SECONDS == 60

    codes = {item["code"] for item in PERMISSIONS_CATALOG}
    assert "records.force_unlock" in codes
    assert "records.force_unlock" not in DERIVED_GRANTS

    for role_cfg in ROLES_CONFIG:
        if role_cfg["code"] != "ADMIN":
            assert "records.force_unlock" not in role_cfg["permissions"]
            assert "*" not in role_cfg["permissions"]

    for grants in ONE_TIME_ROLE_GRANTS.values():
        for perm_tuple in grants.values():
            assert "records.force_unlock" not in perm_tuple


def test_acquire_reacquire_and_conflict(lock_env):
    client = lock_env["client"]
    active = lock_env["active"]

    # Alice acquires lock
    res = client.post(
        "/api/v1/record-locks/acquire",
        json={"entity_type": "purchase_order", "entity_id": "42"},
    )
    assert res.status_code == 200
    data = res.json()
    expected_keys = {
        "lock_token",
        "entity_type",
        "entity_id",
        "locked_by",
        "locked_by_name",
        "locked_at",
        "last_heartbeat_at",
        "expires_at",
        "idle_warning_at",
        "idle_timeout_at",
        "is_owner",
    }
    assert expected_keys.issubset(data.keys())
    assert data["entity_type"] == "purchase_order"
    assert data["entity_id"] == "42"
    assert data["locked_by"] == "alice"
    assert data["locked_by_name"] == "Alice Ops"
    assert data["is_owner"] is True
    token = data["lock_token"]

    # Alice re-acquires -> refreshes & returns same token
    res2 = client.post(
        "/api/v1/record-locks/acquire",
        json={"entity_type": "purchase_order", "entity_id": "42"},
    )
    assert res2.status_code == 200
    assert res2.json()["lock_token"] == token
    assert res2.json()["is_owner"] is True

    # Bob tries to acquire -> 423 Locked with full metadata and no token leak
    active["username"] = "bob"
    res3 = client.post(
        "/api/v1/record-locks/acquire",
        json={"entity_type": "purchase_order", "entity_id": "42"},
    )
    assert res3.status_code == 423
    detail = res3.json()["detail"]
    assert detail["code"] == "RECORD_LOCKED_BY_ANOTHER_USER"
    assert detail["locked_by"] == "alice"
    assert detail["locked_by_name"] == "Alice Ops"
    assert detail["locked_at"]
    assert detail["expires_at"]
    assert "lock_token" not in detail


def test_concurrent_acquire_race_free(lock_env):
    SessionLocal = lock_env["SessionLocal"]
    barrier = threading.Barrier(2)
    results = []
    results_lock = threading.Lock()

    def worker(username: str):
        db = SessionLocal()
        try:
            user = db.query(User).filter(User.username == username).first()
            svc = RecordLockService(db)
            barrier.wait(timeout=5)
            try:
                payload = svc.acquire("import_file", "900", user)
                outcome = ("acquired", username, payload["lock_token"])
            except HTTPException as exc:
                outcome = ("rejected", exc.status_code, exc.detail["code"])
            with results_lock:
                results.append(outcome)
        finally:
            db.close()

    t1 = threading.Thread(target=worker, args=("alice",))
    t2 = threading.Thread(target=worker, args=("bob",))
    t1.start()
    t2.start()
    t1.join(timeout=10)
    t2.join(timeout=10)

    acquired = [r for r in results if r[0] == "acquired"]
    rejected = [r for r in results if r[0] == "rejected"]
    assert len(acquired) == 1, results
    assert len(rejected) == 1, results
    assert rejected[0][1] == 423
    assert rejected[0][2] == "RECORD_LOCKED_BY_ANOTHER_USER"


def test_heartbeat_active_vs_idle_and_expiry(lock_env):
    client = lock_env["client"]
    SessionLocal = lock_env["SessionLocal"]

    acq = client.post(
        "/api/v1/record-locks/acquire",
        json={"entity_type": "import_file", "entity_id": "10"},
    ).json()
    token = acq["lock_token"]

    # Backdate idle timers so we can verify active=False does NOT extend them
    db = SessionLocal()
    row = db.query(RecordLock).filter_by(entity_type="import_file", entity_id="10").first()
    now = datetime.now(timezone.utc)
    fixed_idle_warn = now + timedelta(seconds=60)
    fixed_idle_timeout = now + timedelta(seconds=120)
    row.idle_warning_at = fixed_idle_warn
    row.idle_timeout_at = fixed_idle_timeout
    row.expires_at = now + timedelta(seconds=90)
    db.commit()
    db.close()

    # Inactive heartbeat: expires_at is capped at idle_timeout_at, idle timers unchanged
    hb_idle = client.post(
        "/api/v1/record-locks/heartbeat",
        json={
            "entity_type": "import_file",
            "entity_id": "10",
            "lock_token": token,
            "is_user_active": False,
        },
    )
    assert hb_idle.status_code == 200
    hb_idle_data = hb_idle.json()
    assert datetime.fromisoformat(hb_idle_data["idle_timeout_at"]) == fixed_idle_timeout
    assert datetime.fromisoformat(hb_idle_data["idle_warning_at"]) == fixed_idle_warn
    assert datetime.fromisoformat(hb_idle_data["expires_at"]) <= fixed_idle_timeout

    # Active heartbeat: advances idle_timeout_at to ~now+900s and expires_at to ~now+300s
    hb_active = client.post(
        "/api/v1/record-locks/heartbeat",
        json={
            "entity_type": "import_file",
            "entity_id": "10",
            "lock_token": token,
            "is_user_active": True,
        },
    )
    assert hb_active.status_code == 200
    hb_active_data = hb_active.json()
    new_idle_timeout = datetime.fromisoformat(hb_active_data["idle_timeout_at"])
    new_expires = datetime.fromisoformat(hb_active_data["expires_at"])
    assert new_idle_timeout > fixed_idle_timeout + timedelta(seconds=600)
    assert new_expires < new_idle_timeout

    # Wrong token -> 409 RECORD_LOCK_EXPIRED
    bad = client.post(
        "/api/v1/record-locks/heartbeat",
        json={
            "entity_type": "import_file",
            "entity_id": "10",
            "lock_token": "wrong-token",
            "is_user_active": True,
        },
    )
    assert bad.status_code == 409
    assert bad.json()["detail"]["code"] == "RECORD_LOCK_EXPIRED"

    # Expire via idle timeout -> heartbeat fails and clears row
    db = SessionLocal()
    row = db.query(RecordLock).filter_by(entity_type="import_file", entity_id="10").first()
    row.idle_timeout_at = datetime.now(timezone.utc) - timedelta(seconds=5)
    row.expires_at = datetime.now(timezone.utc) + timedelta(seconds=100)
    db.commit()
    db.close()

    expired = client.post(
        "/api/v1/record-locks/heartbeat",
        json={
            "entity_type": "import_file",
            "entity_id": "10",
            "lock_token": token,
            "is_user_active": True,
        },
    )
    assert expired.status_code == 409
    assert expired.json()["detail"]["code"] == "RECORD_LOCK_EXPIRED"

    db = SessionLocal()
    assert db.query(RecordLock).filter_by(entity_type="import_file", entity_id="10").first() is None
    db.close()


def test_expired_lock_reclaimed_by_another_user(lock_env):
    client = lock_env["client"]
    active = lock_env["active"]
    SessionLocal = lock_env["SessionLocal"]

    acq1 = client.post(
        "/api/v1/record-locks/acquire",
        json={"entity_type": "purchase_order", "entity_id": "77"},
    ).json()

    # Expire via missed heartbeat
    db = SessionLocal()
    row = db.query(RecordLock).filter_by(entity_type="purchase_order", entity_id="77").first()
    row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db.commit()
    db.close()

    active["username"] = "bob"
    acq2 = client.post(
        "/api/v1/record-locks/acquire",
        json={"entity_type": "purchase_order", "entity_id": "77"},
    )
    assert acq2.status_code == 200
    assert acq2.json()["locked_by"] == "bob"
    assert acq2.json()["lock_token"] != acq1["lock_token"]


def test_status_never_leaks_token_to_non_owner(lock_env):
    client = lock_env["client"]
    active = lock_env["active"]

    empty = client.get("/api/v1/record-locks/status", params={"entity_type": "supplier", "entity_id": "5"})
    assert empty.status_code == 200
    assert empty.json() == {"is_locked": False, "lock": None}

    acq = client.post(
        "/api/v1/record-locks/acquire",
        json={"entity_type": "supplier", "entity_id": "5"},
    ).json()

    owner_status = client.get("/api/v1/record-locks/status", params={"entity_type": "supplier", "entity_id": "5"})
    assert owner_status.status_code == 200
    assert owner_status.json()["is_locked"] is True
    assert owner_status.json()["lock"]["is_owner"] is True
    assert owner_status.json()["lock"]["lock_token"] == acq["lock_token"]

    active["username"] = "bob"
    other_status = client.get("/api/v1/record-locks/status", params={"entity_type": "supplier", "entity_id": "5"})
    assert other_status.status_code == 200
    other_data = other_status.json()
    assert other_data["is_locked"] is True
    assert other_data["lock"]["is_owner"] is False
    assert "lock_token" not in other_data["lock"]


def test_release_validation_and_idempotency(lock_env):
    client = lock_env["client"]
    active = lock_env["active"]

    acq = client.post(
        "/api/v1/record-locks/acquire",
        json={"entity_type": "purchase_order", "entity_id": "88"},
    ).json()
    token = acq["lock_token"]

    # Non-owner cannot release even with token
    active["username"] = "bob"
    denied = client.post(
        "/api/v1/record-locks/release",
        json={"entity_type": "purchase_order", "entity_id": "88", "lock_token": token},
    )
    assert denied.status_code == 200
    assert denied.json() == {"released": False}

    # Owner with wrong token cannot release
    active["username"] = "alice"
    wrong = client.post(
        "/api/v1/record-locks/release",
        json={"entity_type": "purchase_order", "entity_id": "88", "lock_token": "bad"},
    )
    assert wrong.status_code == 200
    assert wrong.json() == {"released": False}

    # Owner with valid token releases
    ok = client.post(
        "/api/v1/record-locks/release",
        json={"entity_type": "purchase_order", "entity_id": "88", "lock_token": token},
    )
    assert ok.status_code == 200
    assert ok.json() == {"released": True}

    # Second release is idempotent
    ok2 = client.post(
        "/api/v1/record-locks/release",
        json={"entity_type": "purchase_order", "entity_id": "88", "lock_token": token},
    )
    assert ok2.status_code == 200
    assert ok2.json() == {"released": True}


def test_force_unlock_rbac_and_audit_log(lock_env):
    client = lock_env["client"]
    active = lock_env["active"]
    tokens = lock_env["tokens"]
    SessionLocal = lock_env["SessionLocal"]

    acq = client.post(
        "/api/v1/record-locks/acquire",
        json={"entity_type": "import_file", "entity_id": "IMP-2026-001"},
        headers={"Authorization": f"Bearer {tokens['alice']}"},
    ).json()

    # Non-admin (GENERAL_MANAGER) must get 403
    active["username"] = "bob"
    forbidden = client.post(
        "/api/v1/record-locks/force-unlock",
        json={"entity_type": "import_file", "entity_id": "IMP-2026-001", "reason": "Emergency"},
        headers={"Authorization": f"Bearer {tokens['bob']}"},
    )
    assert forbidden.status_code == 403

    # Admin succeeds and logs audit record without leaking token
    active["username"] = "lock_admin"
    unlocked = client.post(
        "/api/v1/record-locks/force-unlock",
        json={"entity_type": "import_file", "entity_id": "IMP-2026-001", "reason": "User offline"},
        headers={"Authorization": f"Bearer {tokens['admin']}"},
    )
    assert unlocked.status_code == 200
    assert unlocked.json() == {"unlocked": True, "previous_locked_by": "alice"}

    db = SessionLocal()
    assert db.query(RecordLock).filter_by(entity_type="import_file", entity_id="IMP-2026-001").first() is None
    log = db.query(AuditLog).filter_by(entity_type="import_file", action="FORCE_UNLOCK").first()
    assert log is not None
    assert log.entity_id == 0
    assert log.entity_code == "import_file:IMP-2026-001"
    assert log.performed_by == "lock_admin"
    old_vals = json.loads(log.old_values)
    new_vals = json.loads(log.new_values)
    assert old_vals["locked_by"] == "alice"
    assert "lock_token" not in old_vals
    assert acq["lock_token"] not in log.old_values
    assert new_vals["reason"] == "User offline"
    assert new_vals["previous_locked_by"] == "alice"
    db.close()

    # Numeric entity_id maps to integer in audit log
    active["username"] = "alice"
    client.post(
        "/api/v1/record-locks/acquire",
        json={"entity_type": "purchase_order", "entity_id": "123"},
        headers={"Authorization": f"Bearer {tokens['alice']}"},
    )
    active["username"] = "lock_admin"
    res = client.post(
        "/api/v1/record-locks/force-unlock",
        json={"entity_type": "purchase_order", "entity_id": "123", "reason": "Stuck lock"},
        headers={"Authorization": f"Bearer {tokens['admin']}"},
    )
    assert res.status_code == 200
    db = SessionLocal()
    num_log = db.query(AuditLog).filter_by(entity_type="purchase_order", entity_id=123, action="FORCE_UNLOCK").first()
    assert num_log is not None
    assert num_log.entity_code == "purchase_order:123"
    db.close()


def test_require_record_edit_lock_dependency_and_helper(lock_env):
    client = lock_env["client"]
    active = lock_env["active"]
    SessionLocal = lock_env["SessionLocal"]

    # Unlocked: optional passes, strict returns 423 RECORD_LOCK_REQUIRED
    assert client.put("/api/v1/test-entities/55").status_code == 200
    strict_no_lock = client.put("/api/v1/test-entities-strict/55")
    assert strict_no_lock.status_code == 423
    assert strict_no_lock.json()["detail"]["code"] == "RECORD_LOCK_REQUIRED"

    # Alice acquires lock on 55
    token = client.post(
        "/api/v1/record-locks/acquire",
        json={"entity_type": "purchase_order", "entity_id": "55"},
    ).json()["lock_token"]

    # Alice with valid header passes both optional and strict
    assert client.put("/api/v1/test-entities/55", headers={EDIT_LOCK_HEADER: token}).status_code == 200
    assert client.put("/api/v1/test-entities-strict/55", headers={EDIT_LOCK_HEADER: token}).status_code == 200

    # Alice with mismatched header gets 423
    mismatch = client.put("/api/v1/test-entities/55", headers={EDIT_LOCK_HEADER: "stale-token"})
    assert mismatch.status_code == 423
    assert mismatch.json()["detail"]["code"] == "RECORD_LOCK_EXPIRED"

    # Alice with no header: strict fails with RECORD_LOCK_REQUIRED, optional passes
    missing_strict = client.put("/api/v1/test-entities-strict/55")
    assert missing_strict.status_code == 423
    assert missing_strict.json()["detail"]["code"] == "RECORD_LOCK_REQUIRED"
    assert client.put("/api/v1/test-entities/55").status_code == 200

    # Bob ALWAYS blocked even with optional require_lock=False
    active["username"] = "bob"
    bob_opt = client.put("/api/v1/test-entities/55")
    assert bob_opt.status_code == 423
    assert bob_opt.json()["detail"]["code"] == "RECORD_LOCKED_BY_ANOTHER_USER"
    bob_strict = client.put("/api/v1/test-entities-strict/55", headers={EDIT_LOCK_HEADER: token})
    assert bob_strict.status_code == 423
    assert bob_strict.json()["detail"]["code"] == "RECORD_LOCKED_BY_ANOTHER_USER"

    # Direct helper call with expired lock auto-clears and allows mutation
    db = SessionLocal()
    row = db.query(RecordLock).filter_by(entity_type="purchase_order", entity_id="55").first()
    row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=10)
    db.commit()
    bob_user = db.query(User).filter_by(username="bob").first()
    assert assert_edit_lock_valid(
        db,
        entity_type="purchase_order",
        entity_id=55,
        user=bob_user,
        lock_token=None,
        require_lock=False,
    ) is None
    db.close()


def test_alembic_roundtrip_record_locks(tmp_path: Path):
    db_file = tmp_path / "mig_roundtrip.db"
    engine = create_engine(f"sqlite:///{db_file.as_posix()}")
    try:
        # Simulate a DB at f7c2e1a9d4b6 (full schema minus record_locks)
        Base.metadata.create_all(bind=engine)
        raw_conn = sqlite3.connect(db_file)
        raw_conn.execute("DROP TABLE IF EXISTS record_locks")
        raw_conn.commit()
        raw_conn.close()

        cfg = migration_runner.build_alembic_config(engine)
        with engine.begin() as conn:
            cfg.attributes["connection"] = conn
            command.stamp(cfg, "f7c2e1a9d4b6")
        with engine.begin() as conn:
            cfg.attributes["connection"] = conn
            command.upgrade(cfg, "head")
        head_rev = migration_runner.get_head_revision()
        assert head_rev == "c1d4e7f2a8b5"

        conn = sqlite3.connect(db_file)
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert "record_locks" in tables
        indexes = {r[1] for r in conn.execute("PRAGMA index_list('record_locks')")}
        assert "ix_record_locks_lock_token" in indexes
        assert "ix_record_locks_expires_at" in indexes
        rev_up = conn.execute("SELECT version_num FROM alembic_version").fetchone()[0]
        conn.close()
        assert rev_up == "c1d4e7f2a8b5"

        with engine.begin() as conn:
            cfg.attributes["connection"] = conn
            command.downgrade(cfg, "-1")
        conn = sqlite3.connect(db_file)
        tables_after_down = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        rev_down = conn.execute("SELECT version_num FROM alembic_version").fetchone()[0]
        assert "record_locks" not in tables_after_down
        assert rev_down == "f7c2e1a9d4b6"
        conn.close()

        with engine.begin() as conn:
            cfg.attributes["connection"] = conn
            command.upgrade(cfg, "head")
        conn = sqlite3.connect(db_file)
        tables_reup = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        rev_after = conn.execute("SELECT version_num FROM alembic_version").fetchone()[0]
        conn.close()
        assert "record_locks" in tables_reup
        assert rev_after == "c1d4e7f2a8b5"
    finally:
        engine.dispose()
