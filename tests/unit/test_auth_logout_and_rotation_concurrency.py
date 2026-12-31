"""
Regression, concurrency, revocation, and /logout tests for R-01/R-02 auth lifecycle:
- Default lifetimes (5400s access token / 90 min, 14-day refresh token).
- Real SQLite WAL concurrency race on POST /api/v1/auth/refresh without revoking
  winner's sibling token or weakening post-grace reuse detection.
- All 7 mandatory POST /api/v1/auth/logout security & edge-case tests.
- Persistence of access-token revocation (logout, password change, deactivation) across restarts.
"""
from __future__ import annotations

import ast
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
import logging
from pathlib import Path
import tempfile
import threading
import time

from fastapi import FastAPI
from fastapi.testclient import TestClient
import jwt
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from starlette.websockets import WebSocketDisconnect

import modules.auth.permissions as auth_permissions
from database.database import Base, get_db
from modules.audit_logs.model import AuditLog
from modules.auth.grace_cache import (
    MAX_GRACE_HITS,
    assert_single_worker_mode,
    refresh_grace_cache,
)
from modules.auth.permissions import invalidate_permission_cache
from modules.auth.rate_limiter import login_limiter
from modules.auth.refresh_token_model import RefreshToken
from modules.auth.revoked_token_model import RevokedToken
from modules.auth.router import router as auth_router
from modules.auth.security import (
    TokenRevocationManager,
    create_access_token,
    decode_access_token,
    hash_password,
    hash_refresh_token,
    hash_token,
    token_revocation_manager,
)
from modules.auth.service import AuthService
from modules.notifications.router import ws_router
from modules.notifications.websocket_manager import websocket_manager
from modules.users.model import Permission, Role, User
import settings


def _make_sqlite_file_engine(db_path: Path):
    eng = create_engine(
        f"sqlite:///{db_path.as_posix()}",
        connect_args={"check_same_thread": False, "timeout": 30},
    )

    @event.listens_for(eng, "connect")
    def _pragmas(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        try:
            cur.execute("PRAGMA journal_mode = WAL;")
            cur.execute("PRAGMA foreign_keys = ON;")
            cur.execute("PRAGMA busy_timeout = 30000;")
        finally:
            cur.close()

    return eng


@pytest.fixture
def isolated_auth_app(monkeypatch):
    monkeypatch.setattr(auth_permissions, "ALLOW_DEV_AUTH_BYPASS", False)
    login_limiter.reset_all()
    refresh_grace_cache.clear()
    prev_hashes = set(token_revocation_manager._revoked_hashes)
    prev_init = token_revocation_manager._initialized
    token_revocation_manager._revoked_hashes.clear()
    token_revocation_manager._initialized = True

    with tempfile.TemporaryDirectory(prefix="auth_lifecycle_") as tmp_dir:
        db_path = Path(tmp_dir) / "auth_test.db"
        eng = _make_sqlite_file_engine(db_path)
        Base.metadata.create_all(bind=eng)
        SessionFactory = sessionmaker(autocommit=False, autoflush=False, bind=eng)

        app = FastAPI()
        app.include_router(auth_router)

        def override_get_db():
            db = SessionFactory()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        invalidate_permission_cache()

        db = SessionFactory()
        try:
            user_a = User(
                username="auth_user_a",
                email="usera@test.local",
                hashed_password=hash_password("UserAPass123!"),
                full_name="User A",
                role="LOGISTICS_OPERATOR",
                is_active=True,
                token_version=0,
            )
            user_b = User(
                username="auth_user_b",
                email="userb@test.local",
                hashed_password=hash_password("UserBPass123!"),
                full_name="User B",
                role="LOGISTICS_OPERATOR",
                is_active=True,
                token_version=0,
            )
            admin = User(
                username="auth_admin",
                email="admin@test.local",
                hashed_password=hash_password("AdminPass123!"),
                full_name="Admin User",
                role="ADMIN",
                is_active=True,
                token_version=0,
            )
            db.add_all([user_a, user_b, admin])
            db.commit()
            db.refresh(user_a)
            db.refresh(user_b)
            db.refresh(admin)
        finally:
            db.close()

        try:
            with TestClient(app, raise_server_exceptions=False) as client:
                yield client, SessionFactory, user_a, user_b, admin
        finally:
            app.dependency_overrides.clear()
            invalidate_permission_cache()
            login_limiter.reset_all()
            refresh_grace_cache.clear()
            token_revocation_manager._revoked_hashes = prev_hashes
            token_revocation_manager._initialized = prev_init
            eng.dispose()


def _login(client: TestClient, username: str, password: str) -> dict:
    resp = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": username, "password": password},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_configured_token_lifetimes_within_r01_bounds():
    assert 900 <= settings.JWT_ACCESS_TOKEN_EXPIRE_SECONDS <= 5400
    assert settings.JWT_REFRESH_TOKEN_EXPIRE_SECONDS == 86400 * 14


def test_short_ttl_expiry_and_refresh_in_test_env(isolated_auth_app, monkeypatch):
    import jwt.api_jwt as jwt_api
    import modules.auth.security as auth_security

    client, _, _, _, _ = isolated_auth_app
    # Generous short TTL so login + pre-expiry /me and post-refresh /me never race
    # wall-clock scheduling under load; advance clock past TTL deterministically.
    monkeypatch.setattr(settings, "JWT_ACCESS_TOKEN_EXPIRE_SECONDS", 15)

    clock_shift = {"seconds": 0}
    real_datetime = datetime
    real_time = time

    class _ShiftableDatetime(real_datetime):
        @classmethod
        def now(cls, tz=None):
            return real_datetime.now(tz=tz) + timedelta(seconds=clock_shift["seconds"])

    class _ShiftableTime:
        def time(self):
            return real_time.time() + clock_shift["seconds"]

        def __getattr__(self, name):
            return getattr(real_time, name)

    monkeypatch.setattr(jwt_api, "datetime", _ShiftableDatetime)
    monkeypatch.setattr(auth_security, "time", _ShiftableTime())

    login_data = _login(client, "auth_user_a", "UserAPass123!")
    assert login_data["expires_in"] == 15
    access_1 = login_data["access_token"]
    refresh_1 = login_data["refresh_token"]

    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access_1}"}).status_code == 200

    clock_shift["seconds"] = 30
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access_1}"}).status_code == 401

    ref_resp = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_1})
    assert ref_resp.status_code == 200, ref_resp.text
    ref_data = ref_resp.json()
    assert ref_data["expires_in"] == 15
    assert ref_data["access_token"] != access_1
    assert ref_data["refresh_token"] != refresh_1
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {ref_data['access_token']}"}).status_code == 200


def test_real_sqlite_concurrent_refresh_rotation_and_reuse_detection(isolated_auth_app):
    """
    Concurrent SQLite WAL race on R1 (1 winner + 3 grace replays == 4 threads <= MAX_GRACE_HITS):
    - Zero 500 / database locked errors.
    - All 4 threads receive the EXACT SAME replacement R2 (strictly 1 active row in family_id).
    - Rotating R2 -> R3 succeeds and immediately invalidates R1's grace entry.
    - Immediate R1 replay after R2 is spent triggers full-family reuse revocation + token_version bump.
    """
    client, SessionFactory, user_a, _, _ = isolated_auth_app
    login_data = _login(client, "auth_user_a", "UserAPass123!")
    raw_r1 = login_data["refresh_token"]

    worker_count = 4  # 1 initial rotation + 3 allowed grace replays (MAX_GRACE_HITS = 3)
    barrier = threading.Barrier(worker_count)

    def _call_refresh():
        db = SessionFactory()
        try:
            svc = AuthService(db)
            barrier.wait(timeout=5)
            acc, ref, exp_in, u = svc.rotate_refresh_token(raw_r1, client_ip="127.0.0.1")
            return (200, acc, ref, exp_in, u.token_version)
        except Exception as exc:
            return (getattr(exc, "status_code", 500), str(exc), None, None, None)
        finally:
            db.close()

    with ThreadPoolExecutor(max_workers=worker_count) as pool:
        results = list(pool.map(lambda _: _call_refresh(), range(worker_count)))

    assert all(r[0] == 200 for r in results), f"Concurrent SQLite refresh had failure: {results}"
    issued_refresh_tokens = [r[2] for r in results]
    assert len(set(issued_refresh_tokens)) == 1
    shared_r2 = issued_refresh_tokens[0]
    assert shared_r2 != raw_r1

    db = SessionFactory()
    try:
        r1_row = db.query(RefreshToken).filter(RefreshToken.token_hash == hash_refresh_token(raw_r1)).one()
        assert r1_row.revoked_at is not None
        assert r1_row.replaced_by == hash_refresh_token(shared_r2)

        fam_rows = db.query(RefreshToken).filter(RefreshToken.family_id == r1_row.family_id).all()
        active_rows = [row for row in fam_rows if row.revoked_at is None]
        assert len(fam_rows) == 2
        assert len(active_rows) == 1
        assert (active_rows[0].token_hash == hash_refresh_token(shared_r2))

        # Spending shared_r2 -> R3 cleanly purges R1's grace entry and rotates single branch forward
        next_acc, next_ref, _, _ = AuthService(db).rotate_refresh_token(shared_r2, client_ip="127.0.0.1")
        assert next_acc and next_ref
        assert next_ref != shared_r2

        # Once R2 is spent, replaying raw_r1 even immediately inside 10s MUST trigger reuse detection
        resp_spent_replay = client.post("/api/v1/auth/refresh", json={"refresh_token": raw_r1})
        assert resp_spent_replay.status_code == 401

        db.expire_all()
        fam_rows_after = db.query(RefreshToken).filter(RefreshToken.family_id == r1_row.family_id).all()
        assert all(row.revoked_at is not None for row in fam_rows_after)
        db_user = db.get(User, user_a.user_id)
        assert (db_user.token_version or 0) >= 1
    finally:
        db.close()


def test_reuse_detection_after_grace_window_remains_strict(isolated_auth_app):
    client, SessionFactory, user_a, _, _ = isolated_auth_app
    login_data = _login(client, "auth_user_a", "UserAPass123!")
    r1 = login_data["refresh_token"]

    r_rot = client.post("/api/v1/auth/refresh", json={"refresh_token": r1})
    assert r_rot.status_code == 200
    r2 = r_rot.json()["refresh_token"]

    db = SessionFactory()
    try:
        row1 = db.query(RefreshToken).filter(RefreshToken.token_hash == hash_refresh_token(r1)).one()
        row1.revoked_at = datetime.now(timezone.utc) - timedelta(seconds=settings.REFRESH_REUSE_GRACE_SECONDS + 5)
        db.commit()
    finally:
        db.close()

    reuse_resp = client.post("/api/v1/auth/refresh", json={"refresh_token": r1})
    assert reuse_resp.status_code == 401
    assert "reuse" in reuse_resp.json()["detail"].lower()

    db = SessionFactory()
    try:
        u = db.get(User, user_a.user_id)
        row2 = db.query(RefreshToken).filter(RefreshToken.token_hash == hash_refresh_token(r2)).one()
        assert u.token_version == 1
        assert row2.revoked_at is not None
    finally:
        db.close()

    # Subsequent attempt using r2 (entire family) is also rejected
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": r2}).status_code == 401
    db = SessionFactory()
    try:
        u = db.get(User, user_a.user_id)
        assert u.token_version >= 1
    finally:
        db.close()


# ─── Mandatory 7 /logout Security & Contract Tests ───────────────────────────

def test_logout_1_no_tokens_returns_401_without_db_mutation(isolated_auth_app):
    client, SessionFactory, _, _, _ = isolated_auth_app
    login_data = _login(client, "auth_user_a", "UserAPass123!")
    assert login_data["refresh_token"]

    db = SessionFactory()
    before_refresh_active = db.query(RefreshToken).filter(RefreshToken.revoked_at.is_(None)).count()
    before_revoked_access = db.query(RevokedToken).count()
    db.close()

    assert client.post("/api/v1/auth/logout").status_code == 401
    assert client.post("/api/v1/auth/logout", json={}).status_code == 401

    db = SessionFactory()
    assert db.query(RefreshToken).filter(RefreshToken.revoked_at.is_(None)).count() == before_refresh_active
    assert db.query(RevokedToken).count() == before_revoked_access
    db.close()


def test_logout_2_invalid_expired_revoked_or_rotated_refresh_returns_401_and_leaves_db_untouched(isolated_auth_app):
    client, SessionFactory, user_a, _, _ = isolated_auth_app
    sess = _login(client, "auth_user_a", "UserAPass123!")
    r_original = sess["refresh_token"]

    # Rotate r_original -> r_rotated so r_original becomes "already rotated"
    rot_resp = client.post("/api/v1/auth/refresh", json={"refresh_token": r_original})
    assert rot_resp.status_code == 200
    r_rotated = rot_resp.json()["refresh_token"]

    # Also create an expired refresh token & a manually revoked refresh token in DB
    db = SessionFactory()
    expired_raw = "expired_raw_refresh_tok_abc"
    revoked_raw = "revoked_raw_refresh_tok_def"
    now = datetime.now(timezone.utc)
    db.add_all([
        RefreshToken(
            user_id=user_a.user_id,
            token_hash=hash_refresh_token(expired_raw),
            family_id="fam_expired",
            expires_at=now - timedelta(minutes=5),
            created_at=now - timedelta(days=1),
        ),
        RefreshToken(
            user_id=user_a.user_id,
            token_hash=hash_refresh_token(revoked_raw),
            family_id="fam_revoked",
            expires_at=now + timedelta(days=14),
            revoked_at=now - timedelta(minutes=1),
            created_at=now - timedelta(hours=1),
        ),
    ])
    db.commit()
    r_rotated_row_before = db.query(RefreshToken).filter(RefreshToken.token_hash == hash_refresh_token(r_rotated)).one()
    revoked_count_before = db.query(RevokedToken).count()
    tv_before = db.get(User, user_a.user_id).token_version
    assert r_rotated_row_before.revoked_at is None
    db.close()

    for bad_refresh in ("unknown_refresh_xyz", expired_raw, revoked_raw, r_original):
        resp = client.post("/api/v1/auth/logout", json={"refresh_token": bad_refresh})
        assert resp.status_code == 401, f"Expected 401 for bad refresh={bad_refresh}, got {resp.status_code}"

    # Verify DB untouched (active r_rotated still unrevoked, no RevokedToken inserted, token_version unchanged)
    db = SessionFactory()
    r_rotated_row_after = db.query(RefreshToken).filter(RefreshToken.token_hash == hash_refresh_token(r_rotated)).one()
    assert r_rotated_row_after.revoked_at is None
    assert db.query(RevokedToken).count() == revoked_count_before
    assert db.get(User, user_a.user_id).token_version == tv_before
    db.close()


def test_logout_3_expired_or_absent_access_with_valid_refresh_revokes_only_that_family(isolated_auth_app):
    client, SessionFactory, user_a, user_b, _ = isolated_auth_app

    # User A has an active login session (A1) plus a second pre-upgrade legacy refresh-token family
    # (A2, session_id=None — /login itself strictly enforces single active session -> 409).
    sess_a1 = _login(client, "auth_user_a", "UserAPass123!")
    db = SessionFactory()
    try:
        db_user_a = db.get(User, user_a.user_id)
        _acc_a2, ref_a2, _exp_a2 = AuthService(db).issue_tokens(db_user_a)
        rec_a2 = db.query(RefreshToken).filter(RefreshToken.token_hash == hash_refresh_token(ref_a2)).one()
        rec_a2.session_id = None
        db.commit()
        sess_a2 = {"refresh_token": ref_a2}
    finally:
        db.close()
    sess_b1 = _login(client, "auth_user_b", "UserBPass123!")

    # Expired legitimately-signed access token for User A
    expired_jwt = create_access_token(
        {"sub": str(user_a.user_id), "username": user_a.username, "role": user_a.role, "tv": 0},
        expires_in_seconds=-60,
    )

    # Logout session A1 with expired access token + valid refresh token
    resp = client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {expired_jwt}"},
        json={"refresh_token": sess_a1["refresh_token"]},
    )
    assert resp.status_code == 200, resp.text

    # Session A1's refresh token is now rejected
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": sess_a1["refresh_token"]}).status_code == 401

    # User A's second session (A2) and User B's session remain completely valid
    r_a2 = client.post("/api/v1/auth/refresh", json={"refresh_token": sess_a2["refresh_token"]})
    assert r_a2.status_code == 200, r_a2.text
    r_b1 = client.post("/api/v1/auth/refresh", json={"refresh_token": sess_b1["refresh_token"]})
    assert r_b1.status_code == 200, r_b1.text

    # Absent Authorization header with User A2's rotated refresh token also revokes ONLY A2's family
    resp2 = client.post("/api/v1/auth/logout", json={"refresh_token": r_a2.json()["refresh_token"]})
    assert resp2.status_code == 200
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": r_a2.json()["refresh_token"]}).status_code == 401
    # User B's rotated refresh token STILL works
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": r_b1.json()["refresh_token"]}).status_code == 200


def test_logout_4_valid_access_token_blacklisted_and_persists_across_restart(isolated_auth_app):
    client, SessionFactory, user_a, _, _ = isolated_auth_app
    sess = _login(client, "auth_user_a", "UserAPass123!")
    acc = sess["access_token"]
    ref = sess["refresh_token"]

    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {acc}"}).status_code == 200

    resp = client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {acc}"},
        json={"refresh_token": ref},
    )
    assert resp.status_code == 200

    db = SessionFactory()
    assert db.query(RevokedToken).filter(RevokedToken.token_hash == hash_token(acc)).first() is not None
    # Simulate server restart: fresh TokenRevocationManager reloads from DB
    fresh_mgr = TokenRevocationManager()
    assert fresh_mgr.is_revoked(acc, db=db) is True
    db.close()

    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {acc}"}).status_code == 401


def test_logout_5_cross_user_access_and_refresh_rejected_without_revoking_either(isolated_auth_app):
    client, _, _, _, _ = isolated_auth_app
    sess_a = _login(client, "auth_user_a", "UserAPass123!")
    sess_b = _login(client, "auth_user_b", "UserBPass123!")

    resp = client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {sess_a['access_token']}"},
        json={"refresh_token": sess_b["refresh_token"]},
    )
    assert resp.status_code == 403

    # Neither User A's access token nor User B's refresh token was revoked
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {sess_a['access_token']}"}).status_code == 200
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": sess_b["refresh_token"]}).status_code == 200


def test_logout_6_forged_jwt_signature_never_trusted_for_any_revocation(isolated_auth_app):
    client, SessionFactory, user_a, _, _ = isolated_auth_app
    sess_a = _login(client, "auth_user_a", "UserAPass123!")

    forged_wrong_secret = jwt.encode(
        {
            "sub": str(user_a.user_id),
            "username": user_a.username,
            "role": user_a.role,
            "tv": 0,
            "iat": int(time.time()),
            "exp": int(time.time()) + 3600,
        },
        "attacker_forged_secret_key_that_does_not_match_server_32bytes",
        algorithm="HS256",
    )
    forged_alg_none = jwt.encode(
        {
            "sub": str(user_a.user_id),
            "iat": int(time.time()),
            "exp": int(time.time()) + 3600,
        },
        "",
        algorithm="none",
    )

    for bad_jwt in (forged_wrong_secret, forged_alg_none):
        # Even paired with a valid refresh_token, a forged JWT header must fail immediately with zero revocations
        resp = client.post(
            "/api/v1/auth/logout",
            headers={"Authorization": f"Bearer {bad_jwt}"},
            json={"refresh_token": sess_a["refresh_token"]},
        )
        assert resp.status_code == 401

    # Valid access & refresh tokens of User A remain completely intact
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {sess_a['access_token']}"}).status_code == 200
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": sess_a["refresh_token"]}).status_code == 200


def test_logout_7_rate_limited_and_zero_tokens_in_logs(isolated_auth_app, caplog):
    client, _, _, _, _ = isolated_auth_app
    caplog.set_level(logging.DEBUG)

    sess = _login(client, "auth_user_a", "UserAPass123!")
    raw_access = sess["access_token"]
    raw_refresh = sess["refresh_token"]

    # Exceed failed logout rate limit (5 attempts) -> 6th hits 429
    for _ in range(login_limiter.max_attempts):
        r = client.post("/api/v1/auth/logout", json={"refresh_token": "invalid"})
        assert r.status_code == 401

    r_limited = client.post("/api/v1/auth/logout", json={"refresh_token": raw_refresh})
    assert r_limited.status_code == 429
    assert "Retry-After" in r_limited.headers

    # Reset limiter, perform valid logout + refresh -> verify no token strings leaked into logs
    login_limiter.reset_all()
    assert client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {raw_access}"},
        json={"refresh_token": raw_refresh},
    ).status_code == 200

    all_log_text = "\n".join(rec.getMessage() for rec in caplog.records)
    assert raw_access not in all_log_text
    assert raw_refresh not in all_log_text


def test_password_change_and_deactivation_block_refresh_and_survive_restart(isolated_auth_app):
    client, SessionFactory, user_a, user_b, admin = isolated_auth_app
    sess_a = _login(client, "auth_user_a", "UserAPass123!")
    sess_b = _login(client, "auth_user_b", "UserBPass123!")
    sess_adm = _login(client, "auth_admin", "AdminPass123!")

    # User A changes password -> old access & old refresh revoked (new tokens returned only to active caller)
    chg = client.post(
        "/api/v1/auth/me/change-password",
        headers={"Authorization": f"Bearer {sess_a['access_token']}"},
        json={"current_password": "UserAPass123!", "new_password": "NewUserAPass456!"},
    )
    assert chg.status_code == 200
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": sess_a["refresh_token"]}).status_code == 401

    # Admin deactivates User B -> old access rejected immediately (401) and refresh rejected (401)
    with SessionFactory() as _db:
        user_b_version = _db.get(User, user_b.user_id).version
    deact = client.patch(
        f"/api/v1/auth/users/{user_b.user_id}/toggle-status",
        params={"version": user_b_version},
        headers={"Authorization": f"Bearer {sess_adm['access_token']}"},
    )
    assert deact.status_code == 200
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": sess_b["refresh_token"]}).status_code == 401

    # Simulated server restart (fresh TokenRevocationManager + cleared permission cache):
    # previously issued access tokens for User A & User B remain invalid
    invalidate_permission_cache()
    db = SessionFactory()
    try:
        fresh_mgr = TokenRevocationManager()
        assert fresh_mgr.is_revoked(sess_a["access_token"], db=db) is False  # rejected via tv mismatch below
    finally:
        db.close()

    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {sess_a['access_token']}"}).status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {sess_b['access_token']}"}).status_code == 401


def test_grace_window_single_active_token_remaining_expires_in_and_fourth_replay_rejection(isolated_auth_app, monkeypatch):
    """
    Permanent replacement for the branching repro test:
    - Rotating R1 -> R2 and replaying R1 3 times within 10s returns the exact same R2,
      creates ZERO new DB rows, keeps strictly 1 active token in family_id, and returns
      accurate remaining `expires_in` strictly reflecting elapsed time.
    - The 4th replay of R1 (> MAX_GRACE_HITS = 3) immediately revokes the family & bumps token_version.
    """
    monkeypatch.setattr(settings, "JWT_ACCESS_TOKEN_EXPIRE_SECONDS", 5400)
    client, SessionFactory, user_a, _, _ = isolated_auth_app
    login_data = _login(client, "auth_user_a", "UserAPass123!")
    r1 = login_data["refresh_token"]

    rot1 = client.post("/api/v1/auth/refresh", json={"refresh_token": r1})
    assert rot1.status_code == 200
    d1 = rot1.json()
    r2 = d1["refresh_token"]
    a2 = d1["access_token"]
    exp1 = d1["expires_in"]
    assert exp1 == 5400

    time.sleep(2.1)

    replayed = []
    for _ in range(MAX_GRACE_HITS):
        rep = client.post("/api/v1/auth/refresh", json={"refresh_token": r1})
        assert rep.status_code == 200
        replayed.append(rep.json())

    for idx, item in enumerate(replayed, 1):
        assert item["refresh_token"] == r2
        assert item["access_token"] == a2
        assert 0 < item["expires_in"] <= exp1 - 2, f"Replay {idx} did not reflect elapsed TTL: {item['expires_in']}"

    db = SessionFactory()
    try:
        r1_row = db.query(RefreshToken).filter(RefreshToken.token_hash == hash_refresh_token(r1)).one()
        fam_rows = db.query(RefreshToken).filter(RefreshToken.family_id == r1_row.family_id).all()
        assert len(fam_rows) == 2
        assert sum(1 for row in fam_rows if row.revoked_at is None) == 1
        assert db.get(User, user_a.user_id).token_version == 0
    finally:
        db.close()

    # 4th grace replay -> exceeds MAX_GRACE_HITS (3) -> full reuse revocation!
    fourth = client.post("/api/v1/auth/refresh", json={"refresh_token": r1})
    assert fourth.status_code == 401
    assert "reuse" in fourth.json()["detail"].lower()

    db = SessionFactory()
    try:
        r1_row = db.query(RefreshToken).filter(RefreshToken.token_hash == hash_refresh_token(r1)).one()
        fam_rows = db.query(RefreshToken).filter(RefreshToken.family_id == r1_row.family_id).all()
        assert all(row.revoked_at is not None for row in fam_rows)
        assert db.get(User, user_a.user_id).token_version == 1
        assert refresh_grace_cache.count_entries(family_id=r1_row.family_id) == 0
    finally:
        db.close()

    assert client.post("/api/v1/auth/refresh", json={"refresh_token": r2}).status_code == 401


def test_real_sqlite_concurrent_fourth_replay_triggers_reuse_revocation(isolated_auth_app):
    """5 concurrent callers on R1 (1 winner + 4 replays) guarantees excess replay (>3) revokes the family."""
    client, SessionFactory, user_a, _, _ = isolated_auth_app
    raw_r1 = _login(client, "auth_user_a", "UserAPass123!")["refresh_token"]

    total_threads = 5
    barrier = threading.Barrier(total_threads)

    def _call():
        db = SessionFactory()
        try:
            svc = AuthService(db)
            barrier.wait(timeout=5)
            _, ref, _, _ = svc.rotate_refresh_token(raw_r1, client_ip="127.0.0.1")
            return (200, ref)
        except Exception as exc:
            return (getattr(exc, "status_code", 500), str(exc))
        finally:
            db.close()

    with ThreadPoolExecutor(max_workers=total_threads) as pool:
        results = list(pool.map(lambda _: _call(), range(total_threads)))

    ok = [r for r in results if r[0] == 200]
    rejected = [r for r in results if r[0] == 401]
    assert len(ok) == 4
    assert len(rejected) == 1
    assert len({r[1] for r in ok}) == 1

    db = SessionFactory()
    try:
        r1_row = db.query(RefreshToken).filter(RefreshToken.token_hash == hash_refresh_token(raw_r1)).one()
        fam_rows = db.query(RefreshToken).filter(RefreshToken.family_id == r1_row.family_id).all()
        assert all(row.revoked_at is not None for row in fam_rows)
        assert db.get(User, user_a.user_id).token_version == 1
        assert refresh_grace_cache.count_entries(family_id=r1_row.family_id) == 0
    finally:
        db.close()


def test_grace_rejection_conditions_ip_mismatch_spent_r2_and_missing_cache(isolated_auth_app):
    """Covers Condition #2: different IP, spent R2, and missing temporary cache entry each revoke family."""
    client, SessionFactory, user_a, _, _ = isolated_auth_app

    # 1. Different client IP during grace window -> immediate reuse revocation
    s1 = _login(client, "auth_user_a", "UserAPass123!")["refresh_token"]
    db = SessionFactory()
    try:
        _, r2_ip, _, _ = AuthService(db).rotate_refresh_token(s1, client_ip="198.51.100.10")
        with pytest.raises(Exception) as exc_ip:
            AuthService(db).rotate_refresh_token(s1, client_ip="203.0.113.99")
        assert getattr(exc_ip.value, "status_code", None) == 401
        r1_row = db.query(RefreshToken).filter(RefreshToken.token_hash == hash_refresh_token(s1)).one()
        assert db.query(RefreshToken).filter(RefreshToken.token_hash == hash_refresh_token(r2_ip)).one().revoked_at is not None
        assert db.get(User, user_a.user_id).token_version == 1
        assert refresh_grace_cache.count_entries(family_id=r1_row.family_id) == 0
    finally:
        db.close()

    # 2. Missing temporary cache entry (simulated restart) within grace window -> fail closed
    s2 = _login(client, "auth_user_a", "UserAPass123!")["refresh_token"]
    r2_miss = client.post("/api/v1/auth/refresh", json={"refresh_token": s2}).json()["refresh_token"]
    refresh_grace_cache.clear()
    resp_miss = client.post("/api/v1/auth/refresh", json={"refresh_token": s2})
    assert resp_miss.status_code == 401
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": r2_miss}).status_code == 401
    db = SessionFactory()
    try:
        assert db.get(User, user_a.user_id).token_version >= 2
    finally:
        db.close()


def test_trusted_proxy_xff_resolution_only_honors_configured_proxies(isolated_auth_app, monkeypatch):
    """Covers Condition #3: X-Forwarded-For is ignored unless peer IP is in TRUSTED_PROXY_IPS."""
    client, _, _, _, _ = isolated_auth_app

    # Untrusted peer (TRUSTED_PROXY_IPS empty): changing XFF does not spoof IP or cause mismatch
    monkeypatch.setattr(settings, "TRUSTED_PROXY_IPS", [])
    r1 = _login(client, "auth_user_a", "UserAPass123!")["refresh_token"]
    rot = client.post(
        "/api/v1/auth/refresh",
        headers={"X-Forwarded-For": "198.51.100.1"},
        json={"refresh_token": r1},
    )
    assert rot.status_code == 200
    r2 = rot.json()["refresh_token"]

    rep_spoof = client.post(
        "/api/v1/auth/refresh",
        headers={"X-Forwarded-For": "203.0.113.200"},
        json={"refresh_token": r1},
    )
    assert rep_spoof.status_code == 200
    assert rep_spoof.json()["refresh_token"] == r2

    # Logout before starting the trusted-proxy test (single active session per user).
    assert client.post("/api/v1/auth/logout", json={"refresh_token": r2}).status_code == 200

    # Trusted proxy ("testclient" peer): right-most non-trusted XFF hop is enforced
    monkeypatch.setattr(settings, "TRUSTED_PROXY_IPS", ["testclient"])
    r1_px = _login(client, "auth_user_a", "UserAPass123!")["refresh_token"]
    rot_px = client.post(
        "/api/v1/auth/refresh",
        headers={"X-Forwarded-For": "9.9.9.9, 198.51.100.44"},
        json={"refresh_token": r1_px},
    )
    assert rot_px.status_code == 200
    r2_px = rot_px.json()["refresh_token"]

    # Same real rightmost hop (despite spoofed leftmost hop) succeeds
    same_real_ip = client.post(
        "/api/v1/auth/refresh",
        headers={"X-Forwarded-For": "1.1.1.1, 198.51.100.44"},
        json={"refresh_token": r1_px},
    )
    assert same_real_ip.status_code == 200
    assert same_real_ip.json()["refresh_token"] == r2_px

    # Different real rightmost hop behind trusted proxy triggers reuse revocation
    diff_real_ip = client.post(
        "/api/v1/auth/refresh",
        headers={"X-Forwarded-For": "198.51.100.44, 203.0.113.88"},
        json={"refresh_token": r1_px},
    )
    assert diff_real_ip.status_code == 401
    assert client.post(
        "/api/v1/auth/refresh",
        headers={"X-Forwarded-For": "198.51.100.44"},
        json={"refresh_token": r2_px},
    ).status_code == 401


def test_grace_cache_encrypted_and_deleted_on_all_invalidation_paths(isolated_auth_app):
    """Covers Condition #4 (AES-256-GCM+HKDF, no plaintext in RAM) and Condition #5 (all 5 delete triggers)."""
    client, SessionFactory, user_a, user_b, admin = isolated_auth_app

    # 1. Verify ciphertext only in RAM & deletion when R2 is rotated
    r1 = _login(client, "auth_user_a", "UserAPass123!")["refresh_token"]
    rot = client.post("/api/v1/auth/refresh", json={"refresh_token": r1}).json()
    r2 = rot["refresh_token"]
    a2 = rot["access_token"]

    db = SessionFactory()
    try:
        fam1 = db.query(RefreshToken).filter(RefreshToken.token_hash == hash_refresh_token(r1)).one().family_id
    finally:
        db.close()
    assert refresh_grace_cache.count_entries(family_id=fam1) == 1
    entry = refresh_grace_cache._entries[hash_refresh_token(r1)]
    serialized_ram = repr(vars(entry))
    assert r1 not in serialized_ram
    assert r2 not in serialized_ram
    assert a2 not in serialized_ram

    # Rotate R2 -> R3: R1's cache entry must be purged immediately
    r3 = client.post("/api/v1/auth/refresh", json={"refresh_token": r2}).json()["refresh_token"]
    assert hash_refresh_token(r1) not in refresh_grace_cache._entries
    assert hash_refresh_token(r2) in refresh_grace_cache._entries

    # 2. Logout deletes family's grace entry immediately
    assert client.post("/api/v1/auth/logout", json={"refresh_token": r3}).status_code == 200
    assert refresh_grace_cache.count_entries(family_id=fam1) == 0

    # 3. Password change deletes user's grace entries immediately
    sess_pwd = _login(client, "auth_user_a", "UserAPass123!")
    client.post("/api/v1/auth/refresh", json={"refresh_token": sess_pwd["refresh_token"]})
    assert refresh_grace_cache.count_entries(user_id=user_a.user_id) == 1
    assert client.post(
        "/api/v1/auth/me/change-password",
        headers={"Authorization": f"Bearer {sess_pwd['access_token']}"},
        json={"current_password": "UserAPass123!", "new_password": "BrandNewUserA789!"},
    ).status_code == 200
    assert refresh_grace_cache.count_entries(user_id=user_a.user_id) == 0

    # 4. Deactivation deletes user's grace entries immediately
    sess_b = _login(client, "auth_user_b", "UserBPass123!")
    sess_adm = _login(client, "auth_admin", "AdminPass123!")
    client.post("/api/v1/auth/refresh", json={"refresh_token": sess_b["refresh_token"]})
    assert refresh_grace_cache.count_entries(user_id=user_b.user_id) == 1
    with SessionFactory() as _db:
        user_b_version = _db.get(User, user_b.user_id).version
    assert client.patch(
        f"/api/v1/auth/users/{user_b.user_id}/toggle-status",
        params={"version": user_b_version},
        headers={"Authorization": f"Bearer {sess_adm['access_token']}"},
    ).status_code == 200
    assert refresh_grace_cache.count_entries(user_id=user_b.user_id) == 0

    # 5. Expiration prunes expired entries from cache immediately
    assert client.post("/api/v1/auth/logout", json={"refresh_token": sess_adm["refresh_token"]}).status_code == 200
    sess_exp = _login(client, "auth_admin", "AdminPass123!")
    r_exp_parent = sess_exp["refresh_token"]
    client.post("/api/v1/auth/refresh", json={"refresh_token": r_exp_parent})
    assert hash_refresh_token(r_exp_parent) in refresh_grace_cache._entries
    future_mono = time.monotonic() + settings.REFRESH_REUSE_GRACE_SECONDS + 5
    assert refresh_grace_cache.prune_expired(now_mono=future_mono) >= 1
    assert refresh_grace_cache.count_entries(user_id=admin.user_id) == 0


def test_thief_and_owner_sharing_r2_triggers_deterministic_reuse_detection(isolated_auth_app):
    """
    Thief steals R1 on same network & replays within 10s, sharing single active head R2 (no secret branch).
    Whichever party rotates R2 first cleanly progresses to R3; the other party's subsequent R2 call
    deterministically triggers full-family REUSE_DETECTED revocation.
    """
    client, SessionFactory, user_a, _, _ = isolated_auth_app

    # Scenario A: Owner rotates R2 -> R3 first, thief later presents shared R2
    r1_a = _login(client, "auth_user_a", "UserAPass123!")["refresh_token"]
    owner_r2 = client.post("/api/v1/auth/refresh", json={"refresh_token": r1_a}).json()["refresh_token"]
    thief_r2 = client.post("/api/v1/auth/refresh", json={"refresh_token": r1_a}).json()["refresh_token"]
    assert thief_r2 == owner_r2

    owner_r3_resp = client.post("/api/v1/auth/refresh", json={"refresh_token": owner_r2})
    assert owner_r3_resp.status_code == 200
    owner_r3 = owner_r3_resp.json()["refresh_token"]

    db = SessionFactory()
    try:
        r2_row = db.query(RefreshToken).filter(RefreshToken.token_hash == hash_refresh_token(owner_r2)).one()
        r2_row.revoked_at = datetime.now(timezone.utc) - timedelta(seconds=settings.REFRESH_REUSE_GRACE_SECONDS + 5)
        db.commit()
    finally:
        db.close()

    thief_late = client.post("/api/v1/auth/refresh", json={"refresh_token": thief_r2})
    assert thief_late.status_code == 401
    assert "reuse" in thief_late.json()["detail"].lower()
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": owner_r3}).status_code == 401

    # Scenario B: Thief rotates R2 -> thief_r3 first, owner later presents shared R2
    r1_b = _login(client, "auth_user_a", "UserAPass123!")["refresh_token"]
    owner_b_r2 = client.post("/api/v1/auth/refresh", json={"refresh_token": r1_b}).json()["refresh_token"]
    thief_b_r2 = client.post("/api/v1/auth/refresh", json={"refresh_token": r1_b}).json()["refresh_token"]
    assert thief_b_r2 == owner_b_r2

    thief_r3 = client.post("/api/v1/auth/refresh", json={"refresh_token": thief_b_r2}).json()["refresh_token"]
    db = SessionFactory()
    try:
        r2b_row = db.query(RefreshToken).filter(RefreshToken.token_hash == hash_refresh_token(thief_b_r2)).one()
        r2b_row.revoked_at = datetime.now(timezone.utc) - timedelta(seconds=settings.REFRESH_REUSE_GRACE_SECONDS + 5)
        db.commit()
    finally:
        db.close()

    owner_late = client.post("/api/v1/auth/refresh", json={"refresh_token": owner_b_r2})
    assert owner_late.status_code == 401
    assert "reuse" in owner_late.json()["detail"].lower()
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": thief_r3}).status_code == 401

    db = SessionFactory()
    try:
        assert db.query(AuditLog).filter(AuditLog.entity_id == user_a.user_id, AuditLog.action == "REUSE_DETECTED").count() >= 2
    finally:
        db.close()


def test_single_worker_assumption_enforced_against_multi_worker_config(isolated_auth_app, monkeypatch):
    """Covers Condition #6: detects and blocks >1 worker configuration via env, argv, runtime, and static entrypoints."""
    assert_single_worker_mode(environ={"WEB_CONCURRENCY": "1"}, argv=["uvicorn", "main:app"])

    with pytest.raises(RuntimeError, match="WEB_CONCURRENCY=2"):
        assert_single_worker_mode(environ={"WEB_CONCURRENCY": "2"}, argv=["python"])

    with pytest.raises(RuntimeError, match="UVICORN_WORKERS=4"):
        assert_single_worker_mode(environ={"UVICORN_WORKERS": "4"}, argv=["python"])

    with pytest.raises(RuntimeError, match="--workers"):
        assert_single_worker_mode(environ={}, argv=["uvicorn", "main:app", "--workers", "2"])

    with pytest.raises(RuntimeError, match="--workers=3"):
        assert_single_worker_mode(environ={}, argv=["uvicorn", "main:app", "--workers=3"])

    with pytest.raises(RuntimeError, match="-w 2"):
        assert_single_worker_mode(environ={}, argv=["gunicorn", "main:app", "-w", "2"])

    # Runtime rotation fails loudly if WEB_CONCURRENCY > 1
    client, SessionFactory, _, _, _ = isolated_auth_app
    r1 = _login(client, "auth_user_a", "UserAPass123!")["refresh_token"]
    monkeypatch.setenv("WEB_CONCURRENCY", "2")
    db = SessionFactory()
    try:
        with pytest.raises(RuntimeError, match="Single-worker mode is required"):
            AuthService(db).rotate_refresh_token(r1)
    finally:
        db.close()

    # Verify entrypoints main.py & backend_runner.py never configure workers > 1
    repo_root = Path(__file__).resolve().parents[2]
    for entry_rel in ("main.py", "backend_runner.py"):
        tree = ast.parse((repo_root / entry_rel).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                for kw in node.keywords:
                    if kw.arg == "workers" and isinstance(kw.value, ast.Constant):
                        assert isinstance(kw.value.value, int) and kw.value.value <= 1, (
                            f"{entry_rel} configures workers={kw.value.value} > 1"
                        )


def test_deactivation_immediate_401_refresh_401_login_403_and_reactivation_keeps_old_tokens_dead(isolated_auth_app):
    """
    Verifies immediate deactivation invalidation:
    - Deactivating an active user makes an immediate API request with the old access token return 401.
    - Refresh with the old refresh token returns 401.
    - Login for the deactivated user keeps returning 403 with 'حساب المستخدم معطّل. تواصل مع مدير النظام.'.
    - Reactivating the user does NOT revive previously issued access or refresh tokens (still 401).
    """
    client, _SessionFactory, _user_a, user_b, _admin = isolated_auth_app
    sess_b = _login(client, "auth_user_b", "UserBPass123!")
    sess_adm = _login(client, "auth_admin", "AdminPass123!")
    old_access = sess_b["access_token"]
    old_refresh = sess_b["refresh_token"]

    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {old_access}"}).status_code == 200

    # 1. Deactivate user_b -> immediate protected request & refresh both return 401
    with _SessionFactory() as _db:
        user_b_version = _db.get(User, user_b.user_id).version
    deact = client.patch(
        f"/api/v1/auth/users/{user_b.user_id}/toggle-status",
        params={"version": user_b_version},
        headers={"Authorization": f"Bearer {sess_adm['access_token']}"},
    )
    assert deact.status_code == 200 and deact.json()["is_active"] is False

    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {old_access}"}).status_code == 401
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": old_refresh}).status_code == 401

    # 2. Login while deactivated preserves existing 403 disabled message
    disabled_login = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": "auth_user_b", "password": "UserBPass123!"},
    )
    assert disabled_login.status_code == 403
    assert disabled_login.json()["detail"] == "حساب المستخدم معطّل. تواصل مع مدير النظام."

    # 3. Reactivate user_b -> old tokens remain dead (401); only fresh login succeeds
    react = client.patch(
        f"/api/v1/auth/users/{user_b.user_id}/toggle-status",
        params={"version": deact.json()["version"]},
        headers={"Authorization": f"Bearer {sess_adm['access_token']}"},
    )
    assert react.status_code == 200 and react.json()["is_active"] is True

    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {old_access}"}).status_code == 401
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": old_refresh}).status_code == 401

    fresh = _login(client, "auth_user_b", "UserBPass123!")
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {fresh['access_token']}"}).status_code == 200


def test_active_user_missing_permission_returns_403_without_session_invalidation(isolated_auth_app):
    """Missing RBAC permission for an active user continues returning 403 and leaves session valid."""
    client, _SessionFactory, _user_a, _user_b, _admin = isolated_auth_app
    sess_a = _login(client, "auth_user_a", "UserAPass123!")

    forbidden_resp = client.get(
        "/api/v1/auth/users",
        headers={"Authorization": f"Bearer {sess_a['access_token']}"},
    )
    assert forbidden_resp.status_code == 403

    # Session stays active (neither access token nor refresh family invalidated by 403)
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {sess_a['access_token']}"}).status_code == 200
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": sess_a["refresh_token"]}).status_code == 200


def test_role_change_via_update_user_permissions_revokes_refresh_and_ws(isolated_auth_app, monkeypatch):
    """
    Updating permissions without changing role must leave refresh tokens & open WebSockets intact;
    actually changing the user's role via update_user_permissions must revoke refresh tokens,
    invalidate grace cache, bump token_version, and close open WebSockets (code 1008).
    """
    client, SessionFactory, user_a, _user_b, _admin = isolated_auth_app
    monkeypatch.setattr(auth_permissions, "SessionLocal", SessionFactory)
    client.app.include_router(ws_router)

    db = SessionFactory()
    try:
        role_op = Role(
            role_code="LOGISTICS_OPERATOR",
            name_en="Logistics Operator",
            name_ar="مشغل لوجستي",
            is_system_role=True,
            is_active=True,
        )
        role_mgr = Role(
            role_code="GENERAL_MANAGER",
            name_en="General Manager",
            name_ar="مدير عام",
            is_system_role=True,
            is_active=True,
        )
        perm_view = Permission(
            permission_code="shipments.view",
            module_name="shipments",
            action="view",
            name_en="View Shipments",
            name_ar="عرض الشحنات",
        )
        db.add_all([role_op, role_mgr, perm_view])
        db.commit()
        db.refresh(role_op)
        db.refresh(role_mgr)
        role_op_id = role_op.role_id
        role_mgr_id = role_mgr.role_id

        db_user_a = db.get(User, user_a.user_id)
        db_user_a.role_id = role_op_id
        db_user_a.role = "LOGISTICS_OPERATOR"
        db.commit()
    finally:
        db.close()

    sess_a = _login(client, "auth_user_a", "UserAPass123!")
    sess_adm = _login(client, "auth_admin", "AdminPass123!")
    before_ws = len(websocket_manager.active_connections)

    with client.websocket_connect("/api/v1/notifications/ws") as ws:
        ws.send_text(json.dumps({"type": "auth", "token": sess_a["access_token"]}))
        assert ws.receive_json() == {"event": "auth_ok"}
        assert len(websocket_manager.active_connections) == before_ws + 1

        # 1. Grant an override WITHOUT changing role -> refresh & WS stay alive
        with SessionFactory() as _db:
            user_a_v1 = _db.get(User, user_a.user_id).version
        same_role_resp = client.put(
            f"/api/v1/auth/users/{user_a.user_id}/permissions",
            headers={"Authorization": f"Bearer {sess_adm['access_token']}"},
            json={
                "role_id": role_op_id,
                "permissions": [{"permission_code": "shipments.view", "is_granted": True}],
                "version": user_a_v1,
            },
        )
        assert same_role_resp.status_code == 200, same_role_resp.text

        ws.send_text("ping")
        assert ws.receive_json() == {"event": "pong"}

        rot_resp = client.post("/api/v1/auth/refresh", json={"refresh_token": sess_a["refresh_token"]})
        assert rot_resp.status_code == 200, rot_resp.text
        sess_a2 = rot_resp.json()
        assert refresh_grace_cache.count_entries(user_id=user_a.user_id) >= 1

        # 2. Change role via update_user_permissions -> refresh, grace cache & WS are all revoked
        with SessionFactory() as _db:
            user_a_v2 = _db.get(User, user_a.user_id).version
        role_change_resp = client.put(
            f"/api/v1/auth/users/{user_a.user_id}/permissions",
            headers={"Authorization": f"Bearer {sess_adm['access_token']}"},
            json={
                "role_id": role_mgr_id,
                "permissions": [{"permission_code": "shipments.view", "is_granted": True}],
                "version": user_a_v2,
            },
        )
        assert role_change_resp.status_code == 200, role_change_resp.text

        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline and len(websocket_manager.active_connections) > before_ws:
            time.sleep(0.02)
        assert len(websocket_manager.active_connections) == before_ws

        with pytest.raises(WebSocketDisconnect) as exc:
            ws.receive_text()
        assert exc.value.code == 1008

        assert refresh_grace_cache.count_entries(user_id=user_a.user_id) == 0
        assert client.post("/api/v1/auth/refresh", json={"refresh_token": sess_a2["refresh_token"]}).status_code == 401
        assert client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {sess_a2['access_token']}"},
        ).status_code == 401


def test_role_change_revokes_refresh_before_commit_no_reissue_window(isolated_auth_app):
    """
    Simulates a concurrent /auth/refresh arriving after revoke_refresh_family() completes its
    internal db.commit() and before the outer db.commit() in AuthService.update_user_permissions():
    - Covers: the window after revoke_refresh_family()'s internal commit and before the outer
      db.commit() (proves R1/R2 return 401 and no new token pair is issued in this interval).
    - Does NOT cover: the earlier pre-revocation window where rotate_refresh_token() reads the
      pre-change User state before revoke_refresh_family() executes (open G2 item).
    """
    from modules.auth.schemas import UserPermissionsUpdatePayload

    client, SessionFactory, user_a, _user_b, admin = isolated_auth_app

    db = SessionFactory()
    try:
        role_op = Role(
            role_code="LOGISTICS_OPERATOR",
            name_en="Logistics Operator",
            name_ar="مشغل لوجستي",
            is_system_role=True,
            is_active=True,
        )
        role_mgr = Role(
            role_code="GENERAL_MANAGER",
            name_en="General Manager",
            name_ar="مدير عام",
            is_system_role=True,
            is_active=True,
        )
        db.add_all([role_op, role_mgr])
        db.commit()
        db.refresh(role_op)
        db.refresh(role_mgr)
        role_mgr_id = role_mgr.role_id

        db_user_a = db.get(User, user_a.user_id)
        db_user_a.role_id = role_op.role_id
        db_user_a.role = "LOGISTICS_OPERATOR"
        db.commit()
    finally:
        db.close()

    sess_a = _login(client, "auth_user_a", "UserAPass123!")
    r1 = sess_a["refresh_token"]
    rot = client.post("/api/v1/auth/refresh", json={"refresh_token": r1})
    assert rot.status_code == 200, rot.text
    r2 = rot.json()["refresh_token"]

    admin_db = SessionFactory()
    try:
        db_admin = admin_db.get(User, admin.user_id)
        svc = AuthService(admin_db)

        events: list[str] = []
        concurrent_statuses: dict[str, int] = {}
        state = {"in_revoke": False, "revoke_done": False, "outer_commit_done": False}

        orig_revoke = svc.revoke_refresh_family
        orig_commit = admin_db.commit

        def tracked_revoke(*args, **kwargs):
            state["in_revoke"] = True
            try:
                res = orig_revoke(*args, **kwargs)
                events.append("revoke")
                state["revoke_done"] = True
                return res
            finally:
                state["in_revoke"] = False

        def intercept_outer_commit():
            if state["revoke_done"] and not state["in_revoke"] and not state["outer_commit_done"]:
                with ThreadPoolExecutor(max_workers=2) as pool:
                    fut_r2 = pool.submit(client.post, "/api/v1/auth/refresh", json={"refresh_token": r2})
                    fut_r1 = pool.submit(client.post, "/api/v1/auth/refresh", json={"refresh_token": r1})
                    concurrent_statuses["r2"] = fut_r2.result().status_code
                    concurrent_statuses["r1"] = fut_r1.result().status_code
                events.append("concurrent_refresh_checked")
                state["outer_commit_done"] = True
                res = orig_commit()
                events.append("outer_commit")
                return res
            return orig_commit()

        svc.revoke_refresh_family = tracked_revoke
        admin_db.commit = intercept_outer_commit

        svc.update_user_permissions(
            user_a.user_id,
            UserPermissionsUpdatePayload(
                role_id=role_mgr_id,
                permissions=[],
                version=admin_db.get(User, user_a.user_id).version,
            ),
            actor=db_admin,
        )
    finally:
        admin_db.close()

    assert events == ["revoke", "concurrent_refresh_checked", "outer_commit"]
    assert concurrent_statuses == {"r2": 401, "r1": 401}

    check_db = SessionFactory()
    try:
        rows = check_db.query(RefreshToken).filter(RefreshToken.user_id == user_a.user_id).all()
        assert len(rows) == 2
        assert all(row.revoked_at is not None for row in rows)
        assert check_db.get(User, user_a.user_id).token_version >= 1
    finally:
        check_db.close()


def test_concurrent_revoke_between_rotate_commit_and_grace_store_keeps_cache_empty(isolated_auth_app):
    """
    Pauses Thread A inside rotate_refresh_token() right after db.commit() (before grace store)
    while Thread B completes revoke_refresh_family(user_id=...) and invalidate_user().
    Verifies no deadlock (revoke_refresh_family does not take rotate_lock) and that
    count_entries(user_id=user_a.user_id) == 0 after Thread A resumes.
    """
    client, SessionFactory, user_a, _user_b, _admin = isolated_auth_app
    r1 = _login(client, "auth_user_a", "UserAPass123!")["refresh_token"]

    committed_event = threading.Event()
    revoke_done_event = threading.Event()
    thread_b_result: dict[str, int] = {}

    db_a = SessionFactory()
    orig_commit = db_a.commit
    state = {"paused_once": False}

    def pause_after_rotate_commit():
        orig_commit()
        if not state["paused_once"]:
            state["paused_once"] = True
            committed_event.set()
            assert revoke_done_event.wait(timeout=5.0), "Thread B did not finish revoke_refresh_family in time"

    db_a.commit = pause_after_rotate_commit

    def _run_thread_a():
        try:
            return AuthService(db_a).rotate_refresh_token(r1, client_ip="127.0.0.1")
        finally:
            db_a.close()

    def _run_thread_b():
        assert committed_event.wait(timeout=5.0), "Thread A did not reach post-commit pause in time"
        db_b = SessionFactory()
        try:
            thread_b_result["revoked_count"] = AuthService(db_b).revoke_refresh_family(user_id=user_a.user_id)
        finally:
            db_b.close()
            revoke_done_event.set()

    gen_before = refresh_grace_cache.get_user_generation(user_a.user_id)
    with ThreadPoolExecutor(max_workers=2) as pool:
        fut_a = pool.submit(_run_thread_a)
        fut_b = pool.submit(_run_thread_b)
        _access_2, r2, _exp, _u = fut_a.result(timeout=10.0)
        fut_b.result(timeout=10.0)

    assert thread_b_result["revoked_count"] >= 1
    assert refresh_grace_cache.get_user_generation(user_a.user_id) == gen_before + 1
    assert refresh_grace_cache.count_entries(user_id=user_a.user_id) == 0

    # Both R1 and R2 are revoked in DB and cannot be refreshed
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": r1}).status_code == 401
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": r2}).status_code == 401


def test_normal_rotation_without_concurrent_revocation_stores_and_replays_grace(isolated_auth_app):
    """
    Verifies normal refresh rotation (including when an unrelated user is invalidated concurrently)
    still populates refresh_grace_cache and serves grace replays identically.
    """
    client, _SessionFactory, user_a, user_b, _admin = isolated_auth_app
    r1 = _login(client, "auth_user_a", "UserAPass123!")["refresh_token"]

    # Unrelated invalidation for user_b must not prevent user_a from storing its grace entry
    refresh_grace_cache.invalidate_user(user_b.user_id)

    rot = client.post("/api/v1/auth/refresh", json={"refresh_token": r1})
    assert rot.status_code == 200, rot.text
    rot_data = rot.json()
    assert refresh_grace_cache.count_entries(user_id=user_a.user_id) == 1

    replay = client.post("/api/v1/auth/refresh", json={"refresh_token": r1})
    assert replay.status_code == 200, replay.text
    replay_data = replay.json()
    assert replay_data["refresh_token"] == rot_data["refresh_token"]
    assert replay_data["access_token"] == rot_data["access_token"]



