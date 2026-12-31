"""
Tests for Batch B — Single Active Session per User (item #5 part أ).

Covers:
1. Login from Device A succeeds (`sid` in JWT, DB session columns populated, User-Agent fallback).
2. Login from Device B while A is active -> HTTP 409 AUTH_SESSION_ALREADY_ACTIVE with device_name & login_at.
3. Logout from Device A clears session -> Login from Device B succeeds; old A token cannot clear B's session.
4. Idle timeout expiry (via settings and system_parameters) auto-releases session & revokes old tokens.
5. Admin force-release endpoint clears session, bumps token_version, revokes tokens, writes AuditLog.
6. Non-admin calling force-release -> HTTP 403.
7. Refresh token rotation preserves sid & updates last_seen_at; request heartbeat throttled at 60s.
8. Backward compatibility: raw JWT without sid continues to resolve (for legacy tests).
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import threading

from fastapi import FastAPI
from fastapi.testclient import TestClient
import jwt
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

import database.models  # noqa: F401
from database.database import Base, get_db
from modules.audit_logs.model import AuditLog
import modules.auth.permissions as auth_permissions
from modules.auth.grace_cache import refresh_grace_cache
from modules.auth.permissions import invalidate_permission_cache
from modules.auth.rate_limiter import login_limiter
from modules.auth.refresh_token_model import RefreshToken
from modules.auth.router import router as auth_router
from modules.auth.security import (
    create_access_token,
    hash_password,
    hash_refresh_token,
    token_revocation_manager,
)
from modules.auth.service import AuthService
from modules.common.system_parameters import (
    SESSION_IDLE_TIMEOUT_SECONDS,
    SystemParameter,
)
from modules.users.model import User
import settings


def _make_engine(db_path: Path):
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
def isolated_app(monkeypatch):
    monkeypatch.setattr(auth_permissions, "ALLOW_DEV_AUTH_BYPASS", False)
    login_limiter.reset_all()
    refresh_grace_cache.clear()
    prev_hashes = set(token_revocation_manager._revoked_hashes)
    prev_init = token_revocation_manager._initialized
    token_revocation_manager._revoked_hashes.clear()
    token_revocation_manager._initialized = True

    with tempfile.TemporaryDirectory(prefix="single_session_") as tmp_dir:
        db_path = Path(tmp_dir) / "session_test.db"
        eng = _make_engine(db_path)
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
            user = User(
                username="operator_s1",
                email="operator_s1@test.local",
                hashed_password=hash_password("OpPass123!"),
                full_name="Operator S1",
                role="LOGISTICS_OPERATOR",
                is_active=True,
                token_version=0,
            )
            admin = User(
                username="admin_s1",
                email="admin_s1@test.local",
                hashed_password=hash_password("AdminPass123!"),
                full_name="Admin S1",
                role="ADMIN",
                is_active=True,
                token_version=0,
            )
            db.add_all([user, admin])
            db.commit()
            db.refresh(user)
            db.refresh(admin)
            user_id = user.user_id
            admin_id = admin.user_id
        finally:
            db.close()

        try:
            with TestClient(app, raise_server_exceptions=False) as client:
                yield client, SessionFactory, user_id, admin_id
        finally:
            app.dependency_overrides.clear()
            invalidate_permission_cache()
            login_limiter.reset_all()
            refresh_grace_cache.clear()
            token_revocation_manager._revoked_hashes = prev_hashes
            token_revocation_manager._initialized = prev_init
            eng.dispose()


def _decode_jwt(token: str) -> dict:
    return jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def test_1_login_device_a_populates_session_and_sid_in_jwt(isolated_app):
    client, SessionFactory, user_id, _ = isolated_app

    resp = client.post(
        "/api/v1/auth/login",
        json={
            "username_or_email": "operator_s1",
            "password": "OpPass123!",
            "device_name": "Device A",
        },
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    payload = _decode_jwt(data["access_token"])
    assert payload.get("sid")

    db = SessionFactory()
    try:
        u = db.get(User, user_id)
        assert u.active_session_id == payload["sid"]
        assert u.active_device_name == "Device A"
        assert u.active_login_at is not None
        assert u.active_last_seen_at is not None
    finally:
        db.close()

    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {data['access_token']}"})
    assert me.status_code == 200

    # Logout and test sanitized User-Agent fallback
    assert (
        client.post(
            "/api/v1/auth/logout",
            headers={"Authorization": f"Bearer {data['access_token']}"},
            json={"refresh_token": data["refresh_token"]},
        ).status_code
        == 200
    )

    resp_ua = client.post(
        "/api/v1/auth/login",
        headers={"User-Agent": "  ImportFlowDesktop/2.0\r\n(Windows)  "},
        json={"username_or_email": "operator_s1", "password": "OpPass123!"},
    )
    assert resp_ua.status_code == 200
    db = SessionFactory()
    try:
        u = db.get(User, user_id)
        assert u.active_device_name == "ImportFlowDesktop/2.0 (Windows)"
    finally:
        db.close()


def test_2_login_device_b_rejected_409_while_device_a_active(isolated_app):
    client, SessionFactory, user_id, _ = isolated_app

    resp_a = client.post(
        "/api/v1/auth/login",
        json={
            "username_or_email": "operator_s1",
            "password": "OpPass123!",
            "device_name": "Device A",
        },
    )
    assert resp_a.status_code == 200
    token_a = resp_a.json()["access_token"]

    resp_b = client.post(
        "/api/v1/auth/login",
        json={
            "username_or_email": "operator_s1",
            "password": "OpPass123!",
            "device_name": "Device B",
        },
    )
    assert resp_b.status_code == 409, resp_b.text
    detail = resp_b.json()["detail"]
    assert detail["code"] == "AUTH_SESSION_ALREADY_ACTIVE"
    assert detail["device_name"] == "Device A"
    assert "Device A" in detail["message"]
    assert detail["login_at"]
    # ISO-8601 parseable timestamp
    parsed = datetime.fromisoformat(detail["login_at"].replace("Z", "+00:00"))
    assert parsed.tzinfo is not None

    # Device A remains active and usable
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token_a}"}).status_code == 200


def test_3_logout_device_a_allows_device_b_and_old_token_rejected(isolated_app):
    client, SessionFactory, user_id, _ = isolated_app

    sess_a = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": "operator_s1", "password": "OpPass123!", "device_name": "Device A"},
    ).json()

    logout_resp = client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {sess_a['access_token']}"},
        json={"refresh_token": sess_a["refresh_token"]},
    )
    assert logout_resp.status_code == 200

    db = SessionFactory()
    try:
        u = db.get(User, user_id)
        assert u.active_session_id is None
        assert u.active_device_name is None
        assert u.active_login_at is None
        assert u.active_last_seen_at is None
    finally:
        db.close()

    # Old token rejected immediately
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {sess_a['access_token']}"}).status_code == 401

    # Device B can now log in
    resp_b = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": "operator_s1", "password": "OpPass123!", "device_name": "Device B"},
    )
    assert resp_b.status_code == 200, resp_b.text
    sess_b = resp_b.json()

    # Device A's old token cannot log out Device B
    stale_logout = client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {sess_a['access_token']}"},
    )
    assert stale_logout.status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {sess_b['access_token']}"}).status_code == 200


def test_4_idle_timeout_expiry_auto_releases_session_and_supports_system_parameters(isolated_app, monkeypatch):
    client, SessionFactory, user_id, _ = isolated_app
    monkeypatch.setattr(settings, "SESSION_IDLE_TIMEOUT_SECONDS", 1800)

    sess_a = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": "operator_s1", "password": "OpPass123!", "device_name": "Device A"},
    ).json()

    # Configure tighter timeout via system_parameters (300 seconds)
    db = SessionFactory()
    try:
        db.add(
            SystemParameter(
                param_key=SESSION_IDLE_TIMEOUT_SECONDS,
                param_value="300",
                description="Test idle timeout",
            )
        )
        u = db.get(User, user_id)
        u.active_last_seen_at = datetime.now(timezone.utc) - timedelta(seconds=305)
        db.commit()
    finally:
        db.close()

    # Device B can log in because Device A's session exceeded idle timeout
    resp_b = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": "operator_s1", "password": "OpPass123!", "device_name": "Device B"},
    )
    assert resp_b.status_code == 200, resp_b.text
    sess_b = resp_b.json()

    # Crashed Device A's old access token and refresh token are both rejected 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {sess_a['access_token']}"}).status_code == 401
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": sess_a["refresh_token"]}).status_code == 401

    # Also test idle timeout directly on an authenticated request (auto-clears DB columns)
    db = SessionFactory()
    try:
        u = db.get(User, user_id)
        u.active_last_seen_at = datetime.now(timezone.utc) - timedelta(seconds=400)
        db.commit()
    finally:
        db.close()

    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {sess_b['access_token']}"}).status_code == 401
    db = SessionFactory()
    try:
        u = db.get(User, user_id)
        assert u.active_session_id is None
        assert u.active_device_name is None
    finally:
        db.close()


def test_5_admin_force_release_clears_session_revokes_tokens_and_writes_audit(isolated_app):
    client, SessionFactory, user_id, admin_id = isolated_app

    sess_a = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": "operator_s1", "password": "OpPass123!", "device_name": "Device A"},
    ).json()
    sess_admin = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": "admin_s1", "password": "AdminPass123!", "device_name": "Admin PC"},
    ).json()

    db = SessionFactory()
    try:
        tv_before = db.get(User, user_id).token_version or 0
    finally:
        db.close()

    rel = client.post(
        f"/api/v1/auth/users/{user_id}/release-session",
        headers={"Authorization": f"Bearer {sess_admin['access_token']}"},
    )
    assert rel.status_code == 200, rel.text
    body = rel.json()
    assert body["status"] == "success"
    assert body["released"] is True
    assert body["previous_device_name"] == "Device A"

    # Verify force-release cleared session & bumped token_version by 1 immediately
    db = SessionFactory()
    try:
        u = db.get(User, user_id)
        assert u.active_session_id is None
        assert u.active_device_name is None
        assert u.active_login_at is None
        assert u.active_last_seen_at is None
        assert (u.token_version or 0) == tv_before + 1

        logs = (
            db.query(AuditLog)
            .filter(AuditLog.entity_type == "User", AuditLog.entity_id == user_id)
            .all()
        )
        assert len(logs) >= 1
        assert any("release" in (log.changes_summary or "").lower() for log in logs)
    finally:
        db.close()

    # Device A's access token AND refresh token are immediately rejected 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {sess_a['access_token']}"}).status_code == 401
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": sess_a["refresh_token"]}).status_code == 401

    # Device B can now log in
    resp_b = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": "operator_s1", "password": "OpPass123!", "device_name": "Device B"},
    )
    assert resp_b.status_code == 200, resp_b.text

    # Releasing non-existent user -> 404
    missing = client.post(
        "/api/v1/auth/users/999999/release-session",
        headers={"Authorization": f"Bearer {sess_admin['access_token']}"},
    )
    assert missing.status_code == 404


def test_6_non_admin_calling_force_release_returns_403(isolated_app):
    client, _, user_id, _ = isolated_app

    sess_op = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": "operator_s1", "password": "OpPass123!", "device_name": "Device A"},
    ).json()

    resp = client.post(
        f"/api/v1/auth/users/{user_id}/release-session",
        headers={"Authorization": f"Bearer {sess_op['access_token']}"},
    )
    assert resp.status_code == 403


def test_7_refresh_preserves_sid_and_last_seen_at_is_throttled(isolated_app):
    client, SessionFactory, user_id, _ = isolated_app

    sess_a = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": "operator_s1", "password": "OpPass123!", "device_name": "Device A"},
    ).json()
    sid_a = _decode_jwt(sess_a["access_token"])["sid"]

    # Rotate refresh token -> new access token preserves sid and remains valid
    rot = client.post("/api/v1/auth/refresh", json={"refresh_token": sess_a["refresh_token"]})
    assert rot.status_code == 200, rot.text
    rot_data = rot.json()
    assert _decode_jwt(rot_data["access_token"])["sid"] == sid_a
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {rot_data['access_token']}"}).status_code == 200

    # Throttle check: set active_last_seen_at to 20s ago (< 60s) -> request must NOT rewrite it
    t_recent = datetime.now(timezone.utc) - timedelta(seconds=20)
    db = SessionFactory()
    try:
        u = db.get(User, user_id)
        u.active_last_seen_at = t_recent
        db.commit()
    finally:
        db.close()

    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {rot_data['access_token']}"}).status_code == 200
    db = SessionFactory()
    try:
        u = db.get(User, user_id)
        seen_after_recent = _as_utc(u.active_last_seen_at)
        assert abs((seen_after_recent - t_recent).total_seconds()) < 1.0
    finally:
        db.close()

    # Set active_last_seen_at to 90s ago (>= 60s) -> request MUST refresh it
    t_stale = datetime.now(timezone.utc) - timedelta(seconds=90)
    db = SessionFactory()
    try:
        u = db.get(User, user_id)
        u.active_last_seen_at = t_stale
        db.commit()
    finally:
        db.close()

    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {rot_data['access_token']}"}).status_code == 200
    db = SessionFactory()
    try:
        u = db.get(User, user_id)
        seen_after_stale = _as_utc(u.active_last_seen_at)
        assert (seen_after_stale - t_stale).total_seconds() >= 60.0
    finally:
        db.close()


def test_8_legacy_jwt_without_sid_still_resolves(isolated_app):
    client, _, user_id, _ = isolated_app
    raw_token = create_access_token({"sub": str(user_id), "role": "LOGISTICS_OPERATOR", "tv": 0})
    assert "sid" not in _decode_jwt(raw_token)
    resp = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {raw_token}"})
    assert resp.status_code == 200


# ─── Round 2 Security & Concurrency Regression Tests ──────────────────────────


def test_9_idle_expiry_via_me_revokes_refresh_and_blocks_sidless_mint(isolated_app, monkeypatch):
    """HIGH #1 regression: /me after idle expiry must clear session, revoke refresh tokens,
    invalidate grace cache, and block /refresh from ever minting a sid-less JWT."""
    client, SessionFactory, user_id, _ = isolated_app
    monkeypatch.setattr(settings, "SESSION_IDLE_TIMEOUT_SECONDS", 300)

    sess_a = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": "operator_s1", "password": "OpPass123!", "device_name": "Device A"},
    ).json()
    acc_a = sess_a["access_token"]
    ref_a = sess_a["refresh_token"]

    # Rotate once to also populate refresh_grace_cache
    rot = client.post("/api/v1/auth/refresh", json={"refresh_token": ref_a})
    assert rot.status_code == 200
    acc_a2 = rot.json()["access_token"]
    ref_a2 = rot.json()["refresh_token"]
    assert refresh_grace_cache.count_entries(user_id=user_id) >= 1

    # Age active_last_seen_at past idle timeout
    db = SessionFactory()
    try:
        u = db.get(User, user_id)
        u.active_last_seen_at = datetime.now(timezone.utc) - timedelta(seconds=310)
        db.commit()
    finally:
        db.close()

    # /me detects idle expiry -> 401 and calls expire_user_session atomically
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {acc_a2}"}).status_code == 401
    assert refresh_grace_cache.count_entries(user_id=user_id) == 0

    db = SessionFactory()
    try:
        u = db.get(User, user_id)
        assert u.active_session_id is None
        active_rts = (
            db.query(RefreshToken)
            .filter(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
            .count()
        )
        assert active_rts == 0
    finally:
        db.close()

    # /refresh with ref_a2 MUST fail 401 (never mint a sid-less JWT)
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": ref_a2}).status_code == 401

    # Also test defensive case: even if a bound refresh token somehow stayed unrevoked while
    # active_session_id was cleared, /refresh MUST revoke it and return 401.
    db = SessionFactory()
    try:
        u = db.get(User, user_id)
        _, orphan_ref, _ = AuthService(db).issue_tokens(u, session_id="cleared-sid-999")
    finally:
        db.close()
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": orphan_ref}).status_code == 401
    db = SessionFactory()
    try:
        row = db.query(RefreshToken).filter(RefreshToken.token_hash == hash_refresh_token(orphan_ref)).one()
        assert row.revoked_at is not None
    finally:
        db.close()

    # Device B can now log in cleanly
    resp_b = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": "operator_s1", "password": "OpPass123!", "device_name": "Device B"},
    )
    assert resp_b.status_code == 200, resp_b.text
    assert _decode_jwt(resp_b.json()["access_token"]).get("sid")


def test_10_direct_refresh_after_idle_expiry_returns_401_and_clears_session(isolated_app, monkeypatch):
    """HIGH #2 regression: direct /refresh after idle expiry must NOT resurrect the session."""
    client, SessionFactory, user_id, _ = isolated_app
    monkeypatch.setattr(settings, "SESSION_IDLE_TIMEOUT_SECONDS", 300)

    sess_a = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": "operator_s1", "password": "OpPass123!", "device_name": "Device A"},
    ).json()
    ref_a = sess_a["refresh_token"]
    acc_a = sess_a["access_token"]

    # Rotate once to populate grace cache
    rot = client.post("/api/v1/auth/refresh", json={"refresh_token": ref_a})
    assert rot.status_code == 200
    ref_a2 = rot.json()["refresh_token"]

    db = SessionFactory()
    try:
        u = db.get(User, user_id)
        u.active_last_seen_at = datetime.now(timezone.utc) - timedelta(seconds=310)
        db.commit()
    finally:
        db.close()

    # Even replaying ref_a (within grace window) or presenting ref_a2 MUST return 401
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": ref_a}).status_code == 401
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": ref_a2}).status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {acc_a}"}).status_code == 401

    db = SessionFactory()
    try:
        u = db.get(User, user_id)
        assert u.active_session_id is None
        assert u.active_device_name is None
    finally:
        db.close()


def test_11_stale_secondary_refresh_logout_does_not_wipe_device_b_session(isolated_app):
    """MEDIUM #4 regression: revoking a stale/secondary refresh token family must NOT clear Device B's session."""
    client, SessionFactory, user_id, _ = isolated_app

    sess_b = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": "operator_s1", "password": "OpPass123!", "device_name": "Device B"},
    ).json()
    sid_b = _decode_jwt(sess_b["access_token"])["sid"]

    # Insert a secondary/stale refresh token bound to a different old session_id
    db = SessionFactory()
    try:
        u = db.get(User, user_id)
        _, stale_ref, _ = AuthService(db).issue_tokens(u, session_id="stale-device-a-sid")
    finally:
        db.close()

    # Logging out the stale refresh token revokes ONLY its own family
    resp = client.post("/api/v1/auth/logout", json={"refresh_token": stale_ref})
    assert resp.status_code == 200, resp.text

    # Device B's active session remains intact and usable
    db = SessionFactory()
    try:
        u = db.get(User, user_id)
        assert u.active_session_id == sid_b
        assert u.active_device_name == "Device B"
    finally:
        db.close()
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {sess_b['access_token']}"}).status_code == 200
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": sess_b["refresh_token"]}).status_code == 200


def test_12_logout_with_stale_access_and_valid_secondary_refresh_succeeds_safely(isolated_app):
    """MEDIUM #3 regression: unexpired access token with stale/cleared sid + valid refresh token
    falls back cleanly to revoking that refresh family without clearing another active device."""
    client, SessionFactory, user_id, _ = isolated_app

    sess_b = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": "operator_s1", "password": "OpPass123!", "device_name": "Device B"},
    ).json()
    sid_b = _decode_jwt(sess_b["access_token"])["sid"]

    # Stale unexpired access token from Device A + unrevoked secondary refresh token for Device A
    stale_acc_a = create_access_token(
        {"sub": str(user_id), "username": "operator_s1", "role": "LOGISTICS_OPERATOR", "tv": 0, "sid": "old-sid-a"}
    )
    db = SessionFactory()
    try:
        u = db.get(User, user_id)
        _, ref_a, _ = AuthService(db).issue_tokens(u, session_id="old-sid-a")
    finally:
        db.close()

    resp = client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {stale_acc_a}"},
        json={"refresh_token": ref_a},
    )
    assert resp.status_code == 200, resp.text

    # ref_a is revoked, while Device B stays logged in
    db = SessionFactory()
    try:
        row_a = db.query(RefreshToken).filter(RefreshToken.token_hash == hash_refresh_token(ref_a)).one()
        assert row_a.revoked_at is not None
        u = db.get(User, user_id)
        assert u.active_session_id == sid_b
    finally:
        db.close()
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {sess_b['access_token']}"}).status_code == 200


def test_13_concurrent_two_thread_login_race_exactly_one_200_one_409(isolated_app):
    """Concurrency regression: two simultaneous /login calls for the same user produce [200, 409]."""
    client, SessionFactory, user_id, _ = isolated_app
    barrier = threading.Barrier(2)

    def _do_login(device_label: str):
        barrier.wait(timeout=5.0)
        return client.post(
            "/api/v1/auth/login",
            json={
                "username_or_email": "operator_s1",
                "password": "OpPass123!",
                "device_name": device_label,
            },
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(_do_login, "Race Device 1")
        f2 = pool.submit(_do_login, "Race Device 2")
        r1 = f1.result(timeout=10.0)
        r2 = f2.result(timeout=10.0)

    statuses = sorted([r1.status_code, r2.status_code])
    assert statuses == [200, 409], f"Expected [200, 409], got {[ (r1.status_code, r1.text), (r2.status_code, r2.text) ]}"
    conflict = r1 if r1.status_code == 409 else r2
    winner = r1 if r1.status_code == 200 else r2
    assert conflict.json()["detail"]["code"] == "AUTH_SESSION_ALREADY_ACTIVE"

    winner_sid = _decode_jwt(winner.json()["access_token"])["sid"]
    db = SessionFactory()
    try:
        assert db.get(User, user_id).active_session_id == winner_sid
    finally:
        db.close()


def test_14_expire_user_session_expected_session_id_guards_against_toctou(isolated_app, monkeypatch):
    """MEDIUM TOCTOU guard regression: calling expire_user_session with a stale expected_session_id
    must abort without wiping Device B's active session or revoking Device B's refresh tokens."""
    from modules.auth.permissions import expire_user_session

    client, SessionFactory, user_id, _ = isolated_app
    monkeypatch.setattr(settings, "SESSION_IDLE_TIMEOUT_SECONDS", 300)

    # Device B logs in and holds the active session.
    sess_b = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": "operator_s1", "password": "OpPass123!", "device_name": "Device B"},
    ).json()
    sid_b = _decode_jwt(sess_b["access_token"])["sid"]

    # Stale /me request from Device A tries to expire stale sid_a while Device B is active.
    db = SessionFactory()
    try:
        u = db.get(User, user_id)
        expired = expire_user_session(db, u, expected_session_id="stale-sid-device-a")
        assert expired is False
    finally:
        db.close()

    # Device B's session and tokens remain completely intact!
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {sess_b['access_token']}"}).status_code == 200
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": sess_b["refresh_token"]}).status_code == 200

    # Calling with matching sid_b while Device B is still active also aborts cleanly.
    db = SessionFactory()
    try:
        u = db.get(User, user_id)
        assert expire_user_session(db, u, expected_session_id=sid_b) is False
    finally:
        db.close()

    # Once Device B actually exceeds idle timeout, matching expected_session_id=sid_b expires it.
    db = SessionFactory()
    try:
        u = db.get(User, user_id)
        u.active_last_seen_at = datetime.now(timezone.utc) - timedelta(seconds=310)
        db.commit()
        assert expire_user_session(db, u, expected_session_id=sid_b) is True
        assert db.get(User, user_id).active_session_id is None
    finally:
        db.close()
