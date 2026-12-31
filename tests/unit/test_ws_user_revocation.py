"""
T27 TDD tests: WebSocket user revocation & periodic re-verification.

Verifies:
1. Deactivating a user closes all open WebSockets for that user immediately with 1008.
2. Changing a user's password (self-service or admin update) closes open WebSockets immediately with 1008.
3. Out-of-band deactivation in DB is caught on ping and via periodic re-verification (1008).
4. Expired access tokens on open WebSockets are caught on periodic re-verification (1008).
5. Disconnecting one user's sockets leaves other active users' sockets unaffected.
"""

import json
import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from starlette.websockets import WebSocketDisconnect

import main
import modules.auth.permissions as auth_permissions
import modules.notifications.router as notifications_router
from database.database import Base
from modules.auth.permissions import invalidate_permission_cache
from modules.auth.schemas import UserUpdate
from modules.auth.security import create_access_token, hash_password
from modules.auth.service import AuthService
from modules.notifications.websocket_manager import websocket_manager
from modules.users.model import User

WS_PATH = "/api/v1/notifications/ws"


@pytest.fixture
def ws_db(monkeypatch):
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine)
    monkeypatch.setattr(auth_permissions, "SessionLocal", factory)
    monkeypatch.setattr(auth_permissions, "ALLOW_DEV_AUTH_BYPASS", False)
    invalidate_permission_cache()
    session = factory()
    yield session
    session.close()
    invalidate_permission_cache()
    engine.dispose()


@pytest.fixture
def client():
    return TestClient(main.app)


def _create_user(db, username: str, role: str = "LOGISTICS_OPERATOR", is_active: bool = True) -> User:
    user = User(
        username=username,
        email=f"{username}@test.com",
        full_name=username,
        hashed_password=hash_password("Password123"),
        role=role,
        is_active=is_active,
        token_version=0,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _token_for(user: User, expires_in_seconds: int = 300) -> str:
    return create_access_token(
        {
            "sub": str(user.user_id),
            "username": user.username,
            "role": user.role,
            "tv": user.token_version or 0,
        },
        expires_in_seconds=expires_in_seconds,
    )


def _wait_for_connection_count(expected: int, timeout_seconds: float = 2.0) -> bool:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        if len(websocket_manager.active_connections) == expected:
            return True
        time.sleep(0.02)
    return len(websocket_manager.active_connections) == expected


def _assert_closed_with_1008(ws, expected_active_count: int, timeout_seconds: float = 2.0) -> None:
    assert _wait_for_connection_count(expected_active_count, timeout_seconds=timeout_seconds), (
        f"WebSocket remained active in ConnectionManager after {timeout_seconds}s "
        f"(active={len(websocket_manager.active_connections)}, expected={expected_active_count})"
    )
    with pytest.raises(WebSocketDisconnect) as exc:
        ws.receive_text()
    assert exc.value.code == 1008


def test_deactivated_user_websocket_closes_immediately_with_1008(client, ws_db):
    admin = _create_user(ws_db, "ws_admin", role="ADMIN")
    user = _create_user(ws_db, "ws_target")
    before = len(websocket_manager.active_connections)

    with client.websocket_connect(WS_PATH) as ws:
        ws.send_text(json.dumps({"type": "auth", "token": _token_for(user)}))
        assert ws.receive_json() == {"event": "auth_ok"}
        assert len(websocket_manager.active_connections) == before + 1

        # Confirm socket is live before deactivation
        ws.send_text("ping")
        assert ws.receive_json() == {"event": "pong"}

        # Admin deactivates the user -> open socket must be closed immediately with 1008
        AuthService(ws_db).toggle_user_status(user.user_id, actor=admin, expected_version=user.version)

        _assert_closed_with_1008(ws, expected_active_count=before, timeout_seconds=1.0)

    assert len(websocket_manager.active_connections) == before


def test_deactivated_user_websocket_rejects_ping_with_1008(client, ws_db):
    user = _create_user(ws_db, "ws_oob_ping")

    with client.websocket_connect(WS_PATH) as ws:
        ws.send_text(json.dumps({"type": "auth", "token": _token_for(user)}))
        assert ws.receive_json() == {"event": "auth_ok"}

        # Out-of-band deactivation directly in DB (bypassing AuthService)
        user.is_active = False
        ws_db.commit()

        ws.send_text("ping")
        with pytest.raises(WebSocketDisconnect) as exc:
            ws.receive_json()
        assert exc.value.code == 1008


def test_periodic_reverify_closes_idle_socket_on_out_of_band_deactivation_with_1008(client, ws_db, monkeypatch):
    monkeypatch.setattr(notifications_router, "WS_REVERIFY_INTERVAL_SECONDS", 0.05)
    user = _create_user(ws_db, "ws_oob_periodic")
    before = len(websocket_manager.active_connections)

    with client.websocket_connect(WS_PATH) as ws:
        ws.send_text(json.dumps({"type": "auth", "token": _token_for(user)}))
        assert ws.receive_json() == {"event": "auth_ok"}

        user.is_active = False
        ws_db.commit()

        _assert_closed_with_1008(ws, expected_active_count=before, timeout_seconds=1.5)


def test_password_change_closes_open_websocket_immediately_with_1008(client, ws_db):
    user = _create_user(ws_db, "ws_pw_self")
    before = len(websocket_manager.active_connections)

    with client.websocket_connect(WS_PATH) as ws:
        ws.send_text(json.dumps({"type": "auth", "token": _token_for(user)}))
        assert ws.receive_json() == {"event": "auth_ok"}

        AuthService(ws_db).change_own_password(user, "Password123", "NewPassword456")

        _assert_closed_with_1008(ws, expected_active_count=before, timeout_seconds=1.0)


def test_admin_password_reset_closes_open_websocket_immediately_with_1008(client, ws_db):
    admin = _create_user(ws_db, "ws_pw_admin", role="ADMIN")
    user = _create_user(ws_db, "ws_pw_target")
    before = len(websocket_manager.active_connections)

    with client.websocket_connect(WS_PATH) as ws:
        ws.send_text(json.dumps({"type": "auth", "token": _token_for(user)}))
        assert ws.receive_json() == {"event": "auth_ok"}

        AuthService(ws_db).update_user(
            user.user_id,
            UserUpdate(password="ResetPass789", version=user.version),
            actor=admin,
        )

        _assert_closed_with_1008(ws, expected_active_count=before, timeout_seconds=1.0)


def test_expired_token_on_open_websocket_closes_on_periodic_reverify_with_1008(client, ws_db, monkeypatch):
    from datetime import datetime, timedelta

    import jwt.api_jwt as jwt_api

    monkeypatch.setattr(notifications_router, "WS_REVERIFY_INTERVAL_SECONDS", 0.05)
    user = _create_user(ws_db, "ws_short_ttl")
    before = len(websocket_manager.active_connections)

    # Generous TTL so initial connect + auth_ok always succeed under load;
    # advance PyJWT's clock only after auth_ok so periodic re-verify sees expiry.
    short_token = _token_for(user, expires_in_seconds=15)
    clock_shift = {"seconds": 0}
    real_datetime = datetime

    class _ShiftableDatetime(real_datetime):
        @classmethod
        def now(cls, tz=None):
            return real_datetime.now(tz=tz) + timedelta(seconds=clock_shift["seconds"])

    monkeypatch.setattr(jwt_api, "datetime", _ShiftableDatetime)

    with client.websocket_connect(WS_PATH) as ws:
        ws.send_text(json.dumps({"type": "auth", "token": short_token}))
        assert ws.receive_json() == {"event": "auth_ok"}
        assert len(websocket_manager.active_connections) == before + 1

        clock_shift["seconds"] = 30
        _assert_closed_with_1008(ws, expected_active_count=before, timeout_seconds=2.0)


def test_revoking_one_user_does_not_disconnect_other_active_users(client, ws_db):
    admin = _create_user(ws_db, "ws_iso_admin", role="ADMIN")
    user_a = _create_user(ws_db, "ws_iso_a")
    user_b = _create_user(ws_db, "ws_iso_b")
    before = len(websocket_manager.active_connections)

    with client.websocket_connect(WS_PATH) as ws_a, client.websocket_connect(WS_PATH) as ws_b:
        ws_a.send_text(json.dumps({"type": "auth", "token": _token_for(user_a)}))
        assert ws_a.receive_json() == {"event": "auth_ok"}

        ws_b.send_text(json.dumps({"type": "auth", "token": _token_for(user_b)}))
        assert ws_b.receive_json() == {"event": "auth_ok"}
        assert len(websocket_manager.active_connections) == before + 2

        AuthService(ws_db).toggle_user_status(user_a.user_id, actor=admin, expected_version=user_a.version)

        _assert_closed_with_1008(ws_a, expected_active_count=before + 1, timeout_seconds=1.0)

        # User B remains connected and responsive
        ws_b.send_text("ping")
        assert ws_b.receive_json() == {"event": "pong"}


def test_update_user_role_change_disconnects_websocket(client, ws_db):
    from modules.users.model import Role

    admin = _create_user(ws_db, "ws_role_admin", role="ADMIN")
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
    ws_db.add_all([role_op, role_mgr])
    ws_db.commit()
    ws_db.refresh(role_op)

    user = _create_user(ws_db, "ws_role_target", role="LOGISTICS_OPERATOR")
    user.role_id = role_op.role_id
    ws_db.commit()
    ws_db.refresh(user)

    before = len(websocket_manager.active_connections)
    with client.websocket_connect(WS_PATH) as ws:
        ws.send_text(json.dumps({"type": "auth", "token": _token_for(user)}))
        assert ws.receive_json() == {"event": "auth_ok"}
        assert len(websocket_manager.active_connections) == before + 1

        # Updating non-role profile field keeps socket open
        updated_user = AuthService(ws_db).update_user(
            user.user_id,
            UserUpdate(full_name="Same Role Updated", version=user.version),
            actor=admin,
        )
        ws.send_text("ping")
        assert ws.receive_json() == {"event": "pong"}

        # Changing role via update_user closes open WebSocket immediately with 1008
        AuthService(ws_db).update_user(
            user.user_id,
            UserUpdate(role="GENERAL_MANAGER", version=updated_user.version),
            actor=admin,
        )
        _assert_closed_with_1008(ws, expected_active_count=before, timeout_seconds=1.0)


def test_permission_revocation_without_role_change_disconnects_websocket_only(client, ws_db):
    from modules.auth.refresh_token_model import RefreshToken
    from modules.auth.schemas import UserPermissionItem, UserPermissionsUpdatePayload
    from modules.auth.security import hash_refresh_token
    from modules.users.model import Permission, Role

    admin = _create_user(ws_db, "ws_perm_admin", role="ADMIN")
    role_op = Role(
        role_code="LOGISTICS_OPERATOR",
        name_en="Logistics Operator",
        name_ar="مشغل لوجستي",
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
    ws_db.add_all([role_op, perm_view])
    ws_db.commit()
    ws_db.refresh(role_op)

    user = _create_user(ws_db, "ws_perm_target", role="LOGISTICS_OPERATOR")
    user.role_id = role_op.role_id
    ws_db.commit()
    ws_db.refresh(user)

    svc = AuthService(ws_db)
    _, refresh_1, _ = svc.issue_tokens(user)
    svc.update_user_permissions(
        user.user_id,
        UserPermissionsUpdatePayload(
            role_id=role_op.role_id,
            permissions=[UserPermissionItem(permission_code="shipments.view", is_granted=True)],
            version=user.version,
        ),
        actor=admin,
    )

    before = len(websocket_manager.active_connections)

    # Case 1: Removing an active grant override (removed_pids) disconnects WS without touching token_version or refresh
    with client.websocket_connect(WS_PATH) as ws:
        ws.send_text(json.dumps({"type": "auth", "token": _token_for(user)}))
        assert ws.receive_json() == {"event": "auth_ok"}
        assert len(websocket_manager.active_connections) == before + 1

        ws_db.refresh(user)
        svc.update_user_permissions(
            user.user_id,
            UserPermissionsUpdatePayload(role_id=role_op.role_id, permissions=[], version=user.version),
            actor=admin,
        )
        _assert_closed_with_1008(ws, expected_active_count=before, timeout_seconds=1.0)

    ws_db.refresh(user)
    assert (user.token_version or 0) == 0
    rt1 = ws_db.query(RefreshToken).filter(RefreshToken.token_hash == hash_refresh_token(refresh_1)).one()
    assert rt1.revoked_at is None
    _, refresh_2, _, _ = svc.rotate_refresh_token(refresh_1)

    # Case 2: Flipping an existing grant override to explicit deny (is_granted=False) disconnects WS only
    ws_db.refresh(user)
    svc.update_user_permissions(
        user.user_id,
        UserPermissionsUpdatePayload(
            role_id=role_op.role_id,
            permissions=[UserPermissionItem(permission_code="shipments.view", is_granted=True)],
            version=user.version,
        ),
        actor=admin,
    )
    with client.websocket_connect(WS_PATH) as ws2:
        ws2.send_text(json.dumps({"type": "auth", "token": _token_for(user)}))
        assert ws2.receive_json() == {"event": "auth_ok"}
        assert len(websocket_manager.active_connections) == before + 1

        ws_db.refresh(user)
        svc.update_user_permissions(
            user.user_id,
            UserPermissionsUpdatePayload(
                role_id=role_op.role_id,
                permissions=[UserPermissionItem(permission_code="shipments.view", is_granted=False)],
                version=user.version,
            ),
            actor=admin,
        )
        _assert_closed_with_1008(ws2, expected_active_count=before, timeout_seconds=1.0)

    ws_db.refresh(user)
    assert (user.token_version or 0) == 0
    rt2 = ws_db.query(RefreshToken).filter(RefreshToken.token_hash == hash_refresh_token(refresh_2)).one()
    assert rt2.revoked_at is None


def test_permission_grant_or_non_revoking_update_keeps_websocket_open(client, ws_db):
    from modules.auth.schemas import UserPermissionItem, UserPermissionsUpdatePayload
    from modules.users.model import Permission, Role

    admin = _create_user(ws_db, "ws_grant_admin", role="ADMIN")
    role_op = Role(
        role_code="LOGISTICS_OPERATOR",
        name_en="Logistics Operator",
        name_ar="مشغل لوجستي",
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
    perm_edit = Permission(
        permission_code="shipments.edit",
        module_name="shipments",
        action="edit",
        name_en="Edit Shipments",
        name_ar="تعديل الشحنات",
    )
    ws_db.add_all([role_op, perm_view, perm_edit])
    ws_db.commit()
    ws_db.refresh(role_op)

    user = _create_user(ws_db, "ws_grant_target", role="LOGISTICS_OPERATOR")
    user.role_id = role_op.role_id
    ws_db.commit()
    ws_db.refresh(user)

    svc = AuthService(ws_db)
    # Seed an existing deny override before opening the socket
    svc.update_user_permissions(
        user.user_id,
        UserPermissionsUpdatePayload(
            role_id=role_op.role_id,
            permissions=[UserPermissionItem(permission_code="shipments.edit", is_granted=False)],
            version=user.version,
        ),
        actor=admin,
    )

    before = len(websocket_manager.active_connections)
    with client.websocket_connect(WS_PATH) as ws:
        ws.send_text(json.dumps({"type": "auth", "token": _token_for(user)}))
        assert ws.receive_json() == {"event": "auth_ok"}
        assert len(websocket_manager.active_connections) == before + 1

        # Granting a new permission while keeping existing deny unchanged keeps socket open
        ws_db.refresh(user)
        svc.update_user_permissions(
            user.user_id,
            UserPermissionsUpdatePayload(
                role_id=role_op.role_id,
                permissions=[
                    UserPermissionItem(permission_code="shipments.edit", is_granted=False),
                    UserPermissionItem(permission_code="shipments.view", is_granted=True),
                ],
                version=user.version,
            ),
            actor=admin,
        )
        ws.send_text("ping")
        assert ws.receive_json() == {"event": "pong"}
        assert len(websocket_manager.active_connections) == before + 1

        # Removing a deny override (restoring access without revoking anything) keeps socket open
        ws_db.refresh(user)
        svc.update_user_permissions(
            user.user_id,
            UserPermissionsUpdatePayload(
                role_id=role_op.role_id,
                permissions=[UserPermissionItem(permission_code="shipments.view", is_granted=True)],
                version=user.version,
            ),
            actor=admin,
        )
        ws.send_text("ping")
        assert ws.receive_json() == {"event": "pong"}
        assert len(websocket_manager.active_connections) == before + 1


def test_revocation_between_ws_auth_and_register_closes_with_1008_and_unregisters(client, ws_db, monkeypatch):
    from modules.auth.schemas import UserPermissionItem, UserPermissionsUpdatePayload
    from modules.users.model import Permission, Role

    admin = _create_user(ws_db, "ws_gap_admin", role="ADMIN")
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
    ws_db.add_all([role_op, role_mgr, perm_view])
    ws_db.commit()
    ws_db.refresh(role_op)

    user_deact = _create_user(ws_db, "ws_gap_deact", role="LOGISTICS_OPERATOR")
    user_deact.role_id = role_op.role_id
    user_role = _create_user(ws_db, "ws_gap_role", role="LOGISTICS_OPERATOR")
    user_role.role_id = role_op.role_id
    user_perm = _create_user(ws_db, "ws_gap_perm", role="LOGISTICS_OPERATOR")
    user_perm.role_id = role_op.role_id
    ws_db.commit()
    ws_db.refresh(user_deact)
    ws_db.refresh(user_role)
    ws_db.refresh(user_perm)

    AuthService(ws_db).update_user_permissions(
        user_perm.user_id,
        UserPermissionsUpdatePayload(
            role_id=role_op.role_id,
            permissions=[UserPermissionItem(permission_code="shipments.view", is_granted=True)],
            version=user_perm.version,
        ),
        actor=admin,
    )

    orig_register = websocket_manager.register
    before = len(websocket_manager.active_connections)

    def _inject_before_register(target_user_id: int, action):
        state = {"fired": False}

        def wrapped_register(websocket, user_id=None, token_version=0):
            if not state["fired"] and user_id == target_user_id:
                state["fired"] = True
                session = auth_permissions.SessionLocal()
                try:
                    db_admin = session.get(User, admin.user_id)
                    disconnected_count = action(session, db_admin)
                    assert disconnected_count == 0
                finally:
                    session.close()
            return orig_register(websocket, user_id=user_id, token_version=token_version)

        return wrapped_register

    # Sub-case 1: Deactivation in the gap between authenticate_ws_token and register()
    monkeypatch.setattr(
        websocket_manager,
        "register",
        _inject_before_register(
            user_deact.user_id,
            lambda s, a: (
                AuthService(s).toggle_user_status(
                    user_deact.user_id, actor=a, expected_version=s.get(User, user_deact.user_id).version
                ),
                len(websocket_manager.get_user_connections(user_deact.user_id)),
            )[1],
        ),
    )
    with client.websocket_connect(WS_PATH) as ws:
        ws.send_text(json.dumps({"type": "auth", "token": _token_for(user_deact)}))
        _assert_closed_with_1008(ws, expected_active_count=before, timeout_seconds=1.0)
    assert websocket_manager.get_user_connections(user_deact.user_id) == []

    # Sub-case 2: Role change in the gap between authenticate_ws_token and register()
    monkeypatch.setattr(
        websocket_manager,
        "register",
        _inject_before_register(
            user_role.user_id,
            lambda s, a: (
                AuthService(s).update_user(
                    user_role.user_id,
                    UserUpdate(role="GENERAL_MANAGER", version=s.get(User, user_role.user_id).version),
                    actor=a,
                ),
                len(websocket_manager.get_user_connections(user_role.user_id)),
            )[1],
        ),
    )
    with client.websocket_connect(WS_PATH) as ws2:
        ws2.send_text(json.dumps({"type": "auth", "token": _token_for(user_role)}))
        _assert_closed_with_1008(ws2, expected_active_count=before, timeout_seconds=1.0)
    assert websocket_manager.get_user_connections(user_role.user_id) == []

    # Sub-case 3: Permission-only revocation (without role change) in the gap between auth and register()
    monkeypatch.setattr(
        websocket_manager,
        "register",
        _inject_before_register(
            user_perm.user_id,
            lambda s, a: (
                AuthService(s).update_user_permissions(
                    user_perm.user_id,
                    UserPermissionsUpdatePayload(
                        role_id=role_op.role_id,
                        permissions=[],
                        version=s.get(User, user_perm.user_id).version,
                    ),
                    actor=a,
                ),
                len(websocket_manager.get_user_connections(user_perm.user_id)),
            )[1],
        ),
    )
    with client.websocket_connect(WS_PATH) as ws3:
        ws3.send_text(json.dumps({"type": "auth", "token": _token_for(user_perm)}))
        _assert_closed_with_1008(ws3, expected_active_count=before, timeout_seconds=1.0)
    assert websocket_manager.get_user_connections(user_perm.user_id) == []

    # Sub-case 4: Permission-only revocation racing right as authenticate_ws_token returns (before auth_ok)
    monkeypatch.setattr(websocket_manager, "register", orig_register)
    ws_db.refresh(user_perm)
    AuthService(ws_db).update_user_permissions(
        user_perm.user_id,
        UserPermissionsUpdatePayload(
            role_id=role_op.role_id,
            permissions=[UserPermissionItem(permission_code="shipments.view", is_granted=True)],
            version=user_perm.version,
        ),
        actor=admin,
    )
    orig_ws_auth = notifications_router.authenticate_ws_token
    auth_race_state = {"fired": False}

    def racing_ws_auth(token):
        resolved = orig_ws_auth(token)
        if resolved is not None and resolved.user_id == user_perm.user_id and not auth_race_state["fired"]:
            auth_race_state["fired"] = True
            session = auth_permissions.SessionLocal()
            try:
                db_admin = session.get(User, admin.user_id)
                AuthService(session).update_user_permissions(
                    user_perm.user_id,
                    UserPermissionsUpdatePayload(
                        role_id=role_op.role_id,
                        permissions=[],
                        version=session.get(User, user_perm.user_id).version,
                    ),
                    actor=db_admin,
                )
            finally:
                session.close()
        return resolved

    monkeypatch.setattr(notifications_router, "authenticate_ws_token", racing_ws_auth)
    with client.websocket_connect(WS_PATH) as ws4:
        ws4.send_text(json.dumps({"type": "auth", "token": _token_for(user_perm)}))
        _assert_closed_with_1008(ws4, expected_active_count=before, timeout_seconds=1.0)
    assert websocket_manager.get_user_connections(user_perm.user_id) == []


