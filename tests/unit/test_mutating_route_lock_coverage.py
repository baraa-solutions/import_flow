"""Automated coverage gate and HTTP end-to-end tests for centralized edit lock guard."""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import main
from database.database import Base, get_db
from modules.auth.security import create_access_token
from modules.auth.seed_rbac import seed_rbac
from modules.notifications.model import SystemNotification
from modules.record_locks.model import RecordLock
from modules.record_locks.route_guard import (
    EXEMPT_NON_RECORD_ROUTES,
    RECORD_LOCK_PATH_OVERRIDES,
    derive_lock_target,
    iter_mutating_routes,
    normalize_route_path,
    resolve_lock_rule,
)
from modules.record_locks.service import EDIT_LOCK_HEADER
from modules.users.model import Role, User
from utils.cache_manager import memory_cache

_ENTITY_TYPE_RE = re.compile(r"^[a-z0-9][a-z0-9_.:-]{0,99}$")
_PARAM_RE = re.compile(r"\{([^}:]+)(?::[^}]+)?\}")


def _mounted_mutating_route_keys() -> set[tuple[str, str]]:
    return {
        (method, path)
        for method, path, _route in iter_mutating_routes(main.app.routes)
    }


def test_all_mutating_routes_covered_or_explicitly_exempt():
    mounted_keys = _mounted_mutating_route_keys()
    assert mounted_keys, "Expected mounted PUT/PATCH/DELETE routes on main.app"

    unprotected: list[tuple[str, str]] = []
    invalid_targets: list[tuple[str, str, object]] = []
    covered_count = 0
    exempt_count = 0

    for method, path in sorted(mounted_keys):
        if (method, path) in EXEMPT_NON_RECORD_ROUTES:
            reason = EXEMPT_NON_RECORD_ROUTES[(method, path)]
            assert isinstance(reason, str) and reason.strip(), (
                f"Exempt route {(method, path)} must document a non-empty English reason"
            )
            exempt_count += 1
            continue

        rule = resolve_lock_rule(method, path)
        if rule is None:
            unprotected.append((method, path))
            continue

        entity_type, id_param_name = rule
        param_names = _PARAM_RE.findall(path)
        if (
            not entity_type
            or len(entity_type) > 100
            or not _ENTITY_TYPE_RE.match(entity_type)
            or id_param_name not in param_names
        ):
            invalid_targets.append((method, path, rule))
            continue

        sample_params = {name: "sample_123" for name in param_names}
        concrete = derive_lock_target(method, path, sample_params)
        if concrete != (entity_type, "sample_123"):
            invalid_targets.append((method, path, concrete))
            continue

        covered_count += 1

    assert not unprotected, (
        f"Found {len(unprotected)} unprotected mutating routes:\n"
        + "\n".join(f"  {m} {p}" for m, p in unprotected)
    )
    assert not invalid_targets, f"Invalid lock target derivations: {invalid_targets}"
    assert covered_count + exempt_count == len(mounted_keys)


def test_no_stale_exemptions_or_overrides():
    mounted_keys = _mounted_mutating_route_keys()
    mounted_paths = {path for _method, path in mounted_keys}

    stale_exemptions = sorted(
        key for key in EXEMPT_NON_RECORD_ROUTES if key not in mounted_keys
    )
    assert not stale_exemptions, (
        f"Stale entries in EXEMPT_NON_RECORD_ROUTES (no matching mounted route): {stale_exemptions}"
    )

    for key, reason in EXEMPT_NON_RECORD_ROUTES.items():
        method, path = key
        assert method in {"PUT", "PATCH", "DELETE"}
        assert path == normalize_route_path(path)
        assert isinstance(reason, str) and len(reason.strip()) >= 10

    stale_overrides = sorted(
        path for path in RECORD_LOCK_PATH_OVERRIDES if path not in mounted_paths
    )
    assert not stale_overrides, (
        f"Stale entries in RECORD_LOCK_PATH_OVERRIDES: {stale_overrides}"
    )


def test_canonical_lock_target_derivation():
    assert derive_lock_target(
        "PUT", "/api/v1/import-files/{import_file_id}", {"import_file_id": 123}
    ) == ("import_files", "123")
    assert derive_lock_target(
        "PATCH",
        "/api/v1/import-files/{file_id}/checklist/{item_id}/toggle",
        {"file_id": 123, "item_id": 7},
    ) == ("import_files", "123")
    assert derive_lock_target(
        "PUT", "/api/v1/currencies/{currency_id}", {"currency_id": 4}
    ) == ("currencies", "4")
    assert derive_lock_target(
        "DELETE", "/api/v1/projects/{project_id}", {"project_id": 99}
    ) == ("projects", "99")
    assert derive_lock_target(
        "PATCH", "/api/v1/suppliers/{supplier_id}/restore", {"supplier_id": 5}
    ) == ("suppliers", "5")
    assert derive_lock_target(
        "PUT", "/api/v1/suppliers/{supplier_id}", {"supplier_id": 5}
    ) == ("suppliers", "5")
    assert derive_lock_target(
        "PATCH", "/api/v1/notifications/{notification_id}/read", {"notification_id": 1}
    ) is None


@pytest.fixture
def guard_http_env(tmp_path: Path):
    memory_cache.clear_all()
    db_file = tmp_path / "route_guard_e2e.db"
    engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False},
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    db = TestingSessionLocal()
    seed_rbac(db)
    roles = {r.role_code: r for r in db.query(Role).all()}

    alice = User(
        username="guard_alice",
        email="guard_alice@example.com",
        hashed_password="x",
        full_name="Alice Guard",
        role="ADMIN",
        role_id=roles["ADMIN"].role_id,
        is_active=True,
    )
    bob = User(
        username="guard_bob",
        email="guard_bob@example.com",
        hashed_password="x",
        full_name="Bob Guard",
        role="ADMIN",
        role_id=roles["ADMIN"].role_id,
        is_active=True,
    )
    db.add_all([alice, bob])
    db.commit()
    for u in (alice, bob):
        db.refresh(u)
    tokens = {
        "alice": create_access_token({"sub": str(alice.user_id), "tv": alice.token_version or 0}),
        "bob": create_access_token({"sub": str(bob.user_id), "tv": bob.token_version or 0}),
    }
    db.close()

    def override_get_db():
        session = TestingSessionLocal()
        try:
            yield session
        finally:
            session.close()

    previous_overrides = dict(main.app.dependency_overrides)
    main.app.dependency_overrides[get_db] = override_get_db
    client = TestClient(main.app)
    try:
        yield {
            "client": client,
            "SessionLocal": TestingSessionLocal,
            "tokens": tokens,
        }
    finally:
        main.app.dependency_overrides.clear()
        main.app.dependency_overrides.update(previous_overrides)
        memory_cache.clear_all()
        engine.dispose()


def _auth(token: str, lock_token: str | None = None) -> dict[str, str]:
    headers = {"Authorization": f"Bearer {token}"}
    if lock_token is not None:
        headers[EDIT_LOCK_HEADER] = lock_token
    return headers


def test_http_middleware_enforces_lock_end_to_end(guard_http_env):
    client = guard_http_env["client"]
    tokens = guard_http_env["tokens"]
    SessionLocal = guard_http_env["SessionLocal"]

    # 1. Alice acquires lock on import_files:123
    acq = client.post(
        "/api/v1/record-locks/acquire",
        json={"entity_type": "import_files", "entity_id": "123"},
        headers=_auth(tokens["alice"]),
    )
    assert acq.status_code == 200
    alice_token = acq.json()["lock_token"]

    # 2. Bob calling PUT /api/v1/import-files/123 -> 423 RECORD_LOCKED_BY_ANOTHER_USER
    blocked = client.put(
        "/api/v1/import-files/123",
        json={},
        headers=_auth(tokens["bob"]),
    )
    assert blocked.status_code == 423
    detail = blocked.json()["detail"]
    assert detail["code"] == "RECORD_LOCKED_BY_ANOTHER_USER"
    assert detail["message"]
    assert detail["locked_by"] == "guard_alice"
    assert detail["locked_by_name"] == "Alice Guard"
    assert detail["locked_at"]
    assert detail["expires_at"]
    assert "lock_token" not in detail

    # 3. Bob calling nested multi-param child route PATCH /import-files/123/checklist/7/toggle -> 423
    blocked_child = client.patch(
        "/api/v1/import-files/123/checklist/7/toggle",
        headers=_auth(tokens["bob"]),
    )
    assert blocked_child.status_code == 423
    assert blocked_child.json()["detail"]["code"] == "RECORD_LOCKED_BY_ANOTHER_USER"

    # 4. Alice with valid X-Edit-Lock-Token passes the middleware (reaches handler -> 404 not found)
    owner_ok = client.put(
        "/api/v1/import-files/123",
        json={},
        headers=_auth(tokens["alice"], lock_token=alice_token),
    )
    assert owner_ok.status_code != 423
    assert owner_ok.status_code == 404

    # 5. Alice with wrong X-Edit-Lock-Token -> 423 RECORD_LOCK_EXPIRED
    owner_bad = client.put(
        "/api/v1/import-files/123",
        json={},
        headers=_auth(tokens["alice"], lock_token="wrong-token-value"),
    )
    assert owner_bad.status_code == 423
    assert owner_bad.json()["detail"]["code"] == "RECORD_LOCK_EXPIRED"

    # 6. After Alice releases lock, Bob passes the middleware (reaches handler -> 404)
    rel = client.post(
        "/api/v1/record-locks/release",
        json={
            "entity_type": "import_files",
            "entity_id": "123",
            "lock_token": alice_token,
        },
        headers=_auth(tokens["alice"]),
    )
    assert rel.status_code == 200 and rel.json()["released"] is True

    bob_after_release = client.put(
        "/api/v1/import-files/123",
        json={},
        headers=_auth(tokens["bob"]),
    )
    assert bob_after_release.status_code != 423
    assert bob_after_release.status_code == 404

    # 7. After lock expires (backdated expires_at), Bob passes the middleware
    acq2 = client.post(
        "/api/v1/record-locks/acquire",
        json={"entity_type": "import_files", "entity_id": "123"},
        headers=_auth(tokens["alice"]),
    )
    assert acq2.status_code == 200
    db = SessionLocal()
    try:
        row = db.query(RecordLock).filter_by(entity_type="import_files", entity_id="123").first()
        assert row is not None
        row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=5)
        db.commit()
    finally:
        db.close()

    bob_after_expiry = client.put(
        "/api/v1/import-files/123",
        json={},
        headers=_auth(tokens["bob"]),
    )
    assert bob_after_expiry.status_code != 423
    assert bob_after_expiry.status_code == 404


def test_http_middleware_does_not_bypass_auth_or_block_exempt_routes(guard_http_env):
    client = guard_http_env["client"]
    tokens = guard_http_env["tokens"]
    SessionLocal = guard_http_env["SessionLocal"]

    # Lock held by Alice on import_files:555
    acq = client.post(
        "/api/v1/record-locks/acquire",
        json={"entity_type": "import_files", "entity_id": "555"},
        headers=_auth(tokens["alice"]),
    )
    assert acq.status_code == 200

    # Invalid JWT must still yield 401 from FastAPI (never 423 or bypass)
    bad_auth = client.put(
        "/api/v1/import-files/555",
        json={},
        headers=_auth("invalid.jwt.token"),
    )
    assert bad_auth.status_code == 401

    # Seed notification 99 so the exempt route completes with 200 OK
    db = SessionLocal()
    try:
        db.add(
            SystemNotification(
                notification_id=99,
                title="Test Alert",
                message="Test notification for exempt route check",
                target_role="ALL",
            )
        )
        db.commit()
    finally:
        db.close()

    # Exempt route is never blocked with 423 even if a matching lock row exists
    exempt_lock = client.post(
        "/api/v1/record-locks/acquire",
        json={"entity_type": "notifications", "entity_id": "99"},
        headers=_auth(tokens["alice"]),
    )
    assert exempt_lock.status_code == 200

    exempt_call = client.patch(
        "/api/v1/notifications/99/read",
        headers=_auth(tokens["bob"]),
    )
    assert exempt_call.status_code == 200
    assert exempt_call.json()["is_read"] is True
