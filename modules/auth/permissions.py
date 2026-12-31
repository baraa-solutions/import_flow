import os
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple
from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session
from database.database import get_db, SessionLocal
from modules.users.model import User, Role, Permission, UserPermission, RolePermission
from modules.auth.security import decode_access_token
from modules.common.system_parameters import session_idle_timeout_seconds
from settings import ALLOW_DEV_AUTH_BYPASS
from utils.cache_manager import memory_cache


import time
import threading
from sqlalchemy import event, func

_PERMISSION_CACHE: Dict[Tuple[int, int], tuple] = {}
_CACHE_LOCK = threading.Lock()
_CACHE_TTL_SECONDS = 60.0


def invalidate_permission_cache(user_id: Optional[int] = None) -> None:
    """
    Invalidates the permission cache for a specific user or all users.
    Called when roles, permissions, or user active statuses are updated.
    """
    with _CACHE_LOCK:
        if user_id is not None:
            keys_to_del = [k for k in _PERMISSION_CACHE if k[1] == user_id]
            for k in keys_to_del:
                _PERMISSION_CACHE.pop(k, None)
            memory_cache.delete(f"auth_user:{user_id}")
        else:
            _PERMISSION_CACHE.clear()
            memory_cache.clear_prefix("auth_user:")


@event.listens_for(UserPermission, "after_insert")
@event.listens_for(UserPermission, "after_update")
@event.listens_for(UserPermission, "after_delete")
def _on_user_permission_change(mapper, connection, target):
    invalidate_permission_cache()


@event.listens_for(RolePermission, "after_insert")
@event.listens_for(RolePermission, "after_update")
@event.listens_for(RolePermission, "after_delete")
def _on_role_permission_change(mapper, connection, target):
    invalidate_permission_cache()


@event.listens_for(User, "after_update")
@event.listens_for(User, "after_insert")
@event.listens_for(User, "after_delete")
def _on_user_change(mapper, connection, target):
    invalidate_permission_cache()


@event.listens_for(Role, "after_update")
@event.listens_for(Role, "after_insert")
@event.listens_for(Role, "after_delete")
def _on_role_change(mapper, connection, target):
    invalidate_permission_cache()



def merge_role_and_overrides(role: Optional[Role], overrides: Iterable[Tuple[str, bool]]) -> Set[str]:
    """Non-ADMIN effective codes: the active role's permissions, then each (code, is_granted) override in order
    (True adds the code, False removes it). Shared by get_user_effective_permissions and AuthService."""
    effective: Set[str] = set()
    if role is not None and role.is_active:
        effective = {rp.permission.permission_code for rp in role.role_permissions if rp.permission}
    for code, is_granted in overrides:
        if is_granted:
            effective.add(code)
        else:
            effective.discard(code)
    return effective


def get_user_effective_permissions(db: Session, user_id: int) -> Set[str]:
    """
    Computes effective permissions for a given user according to the Hybrid RBAC algorithm:
    1. If user is inactive -> Empty set (Deny all).
    2. If user is ADMIN -> All permissions in catalog + "*".
    3. Inherit base permissions from assigned Role (if role is active).
    4. Apply custom UserPermission overrides:
       - is_granted == True: Add to effective set (grant exception).
       - is_granted == False: Remove from effective set (explicit revocation).
    
    Optimized with a 60-second in-memory TTL cache to eliminate redundant DB query waterfalls
    during high concurrent user loads.
    """
    bind_id = id(db.get_bind())
    cache_key = (bind_id, user_id)
    now = time.time()
    with _CACHE_LOCK:
        cached = _PERMISSION_CACHE.get(cache_key)
        if cached is not None:
            cached_time, cached_perms = cached
            if now - cached_time < _CACHE_TTL_SECONDS:
                return set(cached_perms)

    user = db.query(User).filter(User.user_id == user_id).first()
    if not user or not user.is_active:
        return set()

    # Admin superuser check (legacy role string compared case-insensitively, same rule as require_admin)
    if is_admin_user(user):
        all_perms = {p.permission_code for p in db.query(Permission).all()}
        all_perms.add("*")
        with _CACHE_LOCK:
            _PERMISSION_CACHE[cache_key] = (now, set(all_perms))
        return all_perms

    user_perms = db.query(UserPermission).filter(UserPermission.user_id == user_id).all()
    effective = merge_role_and_overrides(
        user.assigned_role,
        ((up.permission.permission_code, bool(up.is_granted)) for up in user_perms if up.permission),
    )

    with _CACHE_LOCK:
        _PERMISSION_CACHE[cache_key] = (now, set(effective))

    return effective


def get_user_permissions_breakdown(db: Session, user_id: int) -> Dict[str, Any]:
    """Returns detailed role permissions, custom grants, custom revocations, and effective permissions."""
    user = db.query(User).filter(User.user_id == user_id).first()
    if not user:
        return {
            "role_code": None,
            "role_permissions": [],
            "custom_grants": [],
            "custom_revocations": [],
            "effective_permissions": [],
        }

    role_code = user.assigned_role.role_code if user.assigned_role else user.role
    role_perms: List[str] = []
    if user.assigned_role and user.assigned_role.is_active:
        role_perms = [rp.permission.permission_code for rp in user.assigned_role.role_permissions if rp.permission]

    user_perms = db.query(UserPermission).filter(UserPermission.user_id == user_id).all()
    custom_grants: List[str] = []
    custom_revocations: List[str] = []

    for up in user_perms:
        if up.permission:
            if up.is_granted:
                custom_grants.append(up.permission.permission_code)
            else:
                custom_revocations.append(up.permission.permission_code)

    effective = get_user_effective_permissions(db, user_id)

    return {
        "role_code": role_code,
        "role_permissions": sorted(role_perms),
        "custom_grants": sorted(custom_grants),
        "custom_revocations": sorted(custom_revocations),
        "effective_permissions": sorted(list(effective)),
    }


def has_user_permission(db: Session, user: User, permission_code: str) -> bool:
    """Check if the user possesses the specified permission."""
    if not user or not user.is_active:
        return False

    if is_admin_user(user):
        return True

    effective = get_user_effective_permissions(db, user.user_id)
    return ("*" in effective) or (permission_code in effective)


def is_admin_user(user: Optional[User]) -> bool:
    """True when the user is an ADMIN.

    When an RBAC Role is assigned (`assigned_role` is present), it is authoritative so a stale
    legacy `users.role = "ADMIN"` string cannot retain superuser privileges after a role change.
    When no RBAC role is linked yet (legacy rows / unsaved test fixtures), fall back to `users.role`.
    """
    if user is None:
        return False
    assigned_role = getattr(user, "assigned_role", None)
    assigned_code = getattr(assigned_role, "role_code", None)
    if assigned_role is not None and assigned_code is not None:
        if getattr(assigned_role, "is_active", True) is False:
            return False
        return assigned_code.strip().upper() == "ADMIN"
    return (user.role or "").strip().upper() == "ADMIN"


def effective_role_code(user: Optional[User]) -> Optional[str]:
    """
    Role code for role-based checks: "ADMIN" for any admin (legacy role string or assigned role, same rule as
    require_admin), otherwise the assigned RBAC role code, falling back to the legacy `role` column.
    Returns None if an assigned RBAC role is inactive.
    """
    if user is None:
        return None
    assigned_role = getattr(user, "assigned_role", None)
    if assigned_role is not None and not getattr(assigned_role, "is_active", False):
        return None
    if is_admin_user(user):
        return "ADMIN"
    role_code = getattr(assigned_role, "role_code", None)
    return role_code or user.role


SESSION_LAST_SEEN_THROTTLE_SECONDS = 60.0


def _as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def is_session_currently_active(db: Session, user: User, now_utc: Optional[datetime] = None) -> bool:
    """True if user holds an active_session_id whose last_seen/login timestamp is within idle timeout."""
    if not user.active_session_id:
        return False
    last_seen = _as_utc(user.active_last_seen_at) or _as_utc(user.active_login_at)
    if last_seen is None:
        return False
    now = now_utc or datetime.now(timezone.utc)
    timeout_seconds = session_idle_timeout_seconds(db)
    return (now - last_seen).total_seconds() < timeout_seconds


def expire_user_session(
    db: Session,
    user: User,
    *,
    expected_session_id: Optional[str] = None,
    now_utc: Optional[datetime] = None,
    commit: bool = True,
) -> bool:
    """Atomically expire a user's active session: clear session fields, revoke all unrevoked
    refresh tokens, invalidate grace cache, permission cache, and disconnect WebSockets.

    When ``expected_session_id`` is provided, acquires the SQLite write lock, refreshes ``user``,
    and aborts cleanly (rolling back and returning ``False``) if the active session has already
    been replaced or refreshed (preventing stale /me requests from wiping a new device login)."""
    from modules.auth.refresh_token_model import RefreshToken
    from modules.auth.grace_cache import refresh_grace_cache
    from modules.common.sequence_generator import _acquire_sqlite_write_lock
    from modules.notifications.websocket_manager import websocket_manager

    ts = now_utc or datetime.now(timezone.utc)
    if expected_session_id is not None:
        _acquire_sqlite_write_lock(db)
        db.refresh(user)
        if user.active_session_id != expected_session_id or is_session_currently_active(db, user, ts):
            db.rollback()
            return False

    user.active_session_id = None
    user.active_device_name = None
    user.active_login_at = None
    user.active_last_seen_at = None
    db.query(RefreshToken).filter(
        RefreshToken.user_id == user.user_id,
        RefreshToken.revoked_at.is_(None),
    ).update({"revoked_at": ts})
    if commit:
        try:
            db.commit()
        except Exception:
            db.rollback()
            raise
    refresh_grace_cache.invalidate_user(user.user_id)
    invalidate_permission_cache(user.user_id)
    try:
        websocket_manager.disconnect_user_sockets(user.user_id)
    except Exception:
        pass
    return True


def _dev_bypass_fallback_user(
    db: Session,
    x_user_role: Optional[str] = None,
    x_user_name: Optional[str] = None,
) -> Optional[User]:
    """
    Desktop/dev-only user resolution used when no Authorization header is sent.
    Only called by resolve_user when ALLOW_DEV_AUTH_BYPASS is true.
    Order: X-User-Name, X-User-Role, first active ADMIN, first active user.
    """
    if x_user_name:
        user = db.query(User).filter(User.username == x_user_name, User.is_active == True).first()
        if user:
            return user

    if x_user_role:
        user = db.query(User).filter(func.upper(User.role) == x_user_role.upper(), User.is_active == True).first()
        if user:
            return user

    admin = db.query(User).filter(User.is_active == True, func.upper(User.role) == "ADMIN").first()
    if admin:
        return admin

    return db.query(User).filter(User.is_active == True).first()


def resolve_user(
    db: Session,
    authorization: Optional[str] = None,
    x_user_role: Optional[str] = None,
    x_user_name: Optional[str] = None,
) -> User:
    """
    Resolves the authenticated user:
    1. If an Authorization header is sent it must be a valid Bearer token of an existing, active user
       at the current token_version (401 on invalid/expired/revoked or token_version mismatch,
       including deactivation bumps; 403 if a current-version token belongs to a deactivated account).
       It never falls through to the dev bypass.
    2. Without an Authorization header: 401, unless ALLOW_DEV_AUTH_BYPASS is true, in which case
       _dev_bypass_fallback_user resolves a user from X-User-Name / X-User-Role or the first ADMIN / user.
    """
    if authorization:
        parts = authorization.split()
        if len(parts) != 2 or parts[0].lower() != "bearer":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid Authorization header format. Expected 'Bearer <token>'."
            )
        payload = decode_access_token(parts[1], db=db)
        if not payload:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired access token."
            )
        try:
            user_id = int(payload.get("sub", 0))
        except (TypeError, ValueError):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired access token."
            )
        token_tv = payload.get("tv", 0)
        cache_key = f"auth_user:{user_id}"
        cached = memory_cache.get(cache_key)
        if cached is not None and not cached.get("is_active", True):
            cached_tv = cached.get("token_version")
            if cached_tv is not None and token_tv != cached_tv:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Token session expired or revoked."
                )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="حساب المستخدم معطّل. تواصل مع مدير النظام."
            )
        user = db.get(User, user_id)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="المستخدم غير موجود أو تم حذفه."
            )
        # Check token_version before is_active so sessions revoked by deactivation
        # reject stale access tokens immediately with 401 (triggering client logout).
        if token_tv != (user.token_version or 0):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token session expired or revoked."
            )
        if not user.is_active:
            memory_cache.set(
                cache_key,
                {"is_active": False, "token_version": user.token_version or 0},
                ttl_seconds=30,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="حساب المستخدم معطّل. تواصل مع مدير النظام."
            )
        # Single Active Session per User (Batch B / #5.a):
        # Enforce sid match when the token carries a sid claim (tokens from /login).
        # Legacy/unit-test tokens minted without sid remain backward compatible.
        token_sid = payload.get("sid")
        if token_sid is not None:
            if not user.active_session_id or token_sid != user.active_session_id:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Token session expired or revoked."
                )
            now_utc = datetime.now(timezone.utc)
            last_seen = _as_utc(user.active_last_seen_at) or _as_utc(user.active_login_at)
            timeout_seconds = session_idle_timeout_seconds(db)
            if last_seen is not None and (now_utc - last_seen).total_seconds() >= timeout_seconds:
                if not db.new and not db.dirty and not db.deleted:
                    try:
                        expire_user_session(
                            db,
                            user,
                            expected_session_id=token_sid,
                            now_utc=now_utc,
                            commit=True,
                        )
                    except Exception:
                        pass
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Token session expired due to inactivity."
                )
            # Throttle active_last_seen_at writes to at most once every 60s to avoid SQLite contention.
            if (
                (last_seen is None or (now_utc - last_seen).total_seconds() >= SESSION_LAST_SEEN_THROTTLE_SECONDS)
                and not db.new
                and not db.dirty
                and not db.deleted
            ):
                user.active_last_seen_at = now_utc
                try:
                    db.commit()
                except Exception:
                    db.rollback()
        memory_cache.set(cache_key, {"is_active": True, "role": user.role, "username": user.username}, ttl_seconds=30)
        return user


    if ALLOW_DEV_AUTH_BYPASS:
        user = _dev_bypass_fallback_user(db, x_user_role, x_user_name)
        if user is not None:
            return user

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Missing Authorization header.",
    )


PASSWORD_CHANGE_REQUIRED_CODE = "PASSWORD_CHANGE_REQUIRED"
MSG_PASSWORD_CHANGE_REQUIRED = "يجب تغيير كلمة المرور قبل المتابعة."
AUTH_PREFIX = "/api/v1/auth"
# The only authenticated routes a user with must_change_password=True may call.
PASSWORD_CHANGE_EXEMPT_ROUTES = frozenset({
    ("POST", f"{AUTH_PREFIX}/login"),
    ("POST", f"{AUTH_PREFIX}/refresh"),
    ("GET", f"{AUTH_PREFIX}/me"),
    ("GET", f"{AUTH_PREFIX}/me/permissions"),
    ("POST", f"{AUTH_PREFIX}/logout"),
    ("POST", f"{AUTH_PREFIX}/me/change-password"),
    # App exit (main.shutdown_system, require_admin): must still checkpoint the WAL for a flagged admin.
    ("POST", "/shutdown"),
    ("POST", "/api/v1/shutdown"),
})


def enforce_password_change(request: Optional[Request], user: Optional[User], authorization: Optional[str]) -> None:
    """403 PASSWORD_CHANGE_REQUIRED while a token-authenticated user still has to change the password,
    except on PASSWORD_CHANGE_EXEMPT_ROUTES. Called by every auth dependency (get_current_user and
    require_permission). A dev-bypass user (no Authorization header, never in the frozen build) is not
    authenticated at all, so the forced change does not apply to it."""
    if not authorization or user is None or not getattr(user, "must_change_password", False):
        return
    if request is not None:
        path = request.url.path.rstrip("/") or "/"
        if (request.method.upper(), path) in PASSWORD_CHANGE_EXEMPT_ROUTES:
            return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail={"code": PASSWORD_CHANGE_REQUIRED_CODE, "message": MSG_PASSWORD_CHANGE_REQUIRED},
    )


def authenticate_ws_token(token: Optional[str]) -> Optional[User]:
    """
    Validates a raw JWT for a WebSocket handshake. Returns the active user or None.
    Uses a short-lived session and never applies the dev auth bypass.
    """
    if not token or not isinstance(token, str) or not token.strip():
        return None
    db = SessionLocal()
    try:
        user = resolve_user(db, authorization=f"Bearer {token.strip()}")
        # A user who still has to change the password gets no live channel either.
        if getattr(user, "must_change_password", False):
            return None
        # Materialize assigned_role before closing the short-lived session so
        # detached callers (e.g. WebSocket broadcast role scoping) avoid DetachedInstanceError,
        # and reject connections whose assigned RBAC role has been deactivated (same rule as is_admin_user).
        assigned = getattr(user, "assigned_role", None)
        if assigned is not None:
            _ = assigned.role_code
            if getattr(assigned, "is_active", True) is False:
                return None
        return user
    except HTTPException:
        return None
    finally:
        db.close()


def require_permission(permission_code: str):
    """
    FastAPI dependency factory enforcing granular RBAC permissions.
    Supports JWT Bearer authorization and desktop client headers.
    """
    def dependency(
        request: Request,
        authorization: Optional[str] = Header(None),
        x_user_role: Optional[str] = Header(None),
        x_user_name: Optional[str] = Header(None),
        db: Session = Depends(get_db)
    ) -> User:
        user = resolve_user(
            db,
            authorization=authorization,
            x_user_role=x_user_role,
            x_user_name=x_user_name
        )
        enforce_password_change(request, user, authorization)

        if not has_user_permission(db, user, permission_code):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied. Permission '{permission_code}' required."
            )

        return user

    return dependency


def require_any_permission(*permission_codes: str):
    """
    FastAPI dependency factory enforcing that the authenticated user holds at least
    one of ``permission_codes`` (supports JWT Bearer auth, dev bypass, and forced password change).
    """
    if not permission_codes:
        raise ValueError("require_any_permission requires at least one permission code.")

    codes = tuple(permission_codes)

    def dependency(
        request: Request,
        authorization: Optional[str] = Header(None),
        x_user_role: Optional[str] = Header(None),
        x_user_name: Optional[str] = Header(None),
        db: Session = Depends(get_db),
    ) -> User:
        user = resolve_user(
            db,
            authorization=authorization,
            x_user_role=x_user_role,
            x_user_name=x_user_name,
        )
        enforce_password_change(request, user, authorization)

        if not any(has_user_permission(db, user, code) for code in codes):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied. One of permissions {', '.join(codes)} required.",
            )

        return user

    return dependency
