from typing import List, Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from sqlalchemy.orm import Session
from database.database import get_db
from modules.users.model import User
from .grace_cache import assert_single_worker_mode
from .rate_limiter import login_limiter, resolve_client_ip
from .schemas import (
    ChangeOwnPasswordRequest,
    ChangeOwnPasswordResponse,
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    TokenResponse,
    UserCreate,
    UserResponse,
    UserUpdate,
    PermissionModuleGroup,
    RoleResponse,
    UserEffectivePermissionsResponse,
    UserPermissionsUpdatePayload,
)
from .service import AuthService

from .permissions import (
    require_permission,
    get_user_effective_permissions,
    get_user_permissions_breakdown,
    resolve_user,
    is_admin_user,
    enforce_password_change,
)

assert_single_worker_mode()

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication & User Access Control (RBAC)"])


# ─── Dependency: Current User ─────────────────────────────────────────────────

def get_current_user(
    request: Request,
    authorization: str = Header(None),
    x_user_role: str = Header(None),
    x_user_name: str = Header(None),
    db: Session = Depends(get_db)
) -> User:
    user = resolve_user(
        db,
        authorization=authorization,
        x_user_role=x_user_role,
        x_user_name=x_user_name
    )
    # Forced password change: 403 PASSWORD_CHANGE_REQUIRED outside the auth/me routes.
    enforce_password_change(request, user, authorization)
    return user


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    """ADMIN role required."""
    if not is_admin_user(current_user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied. Admin role required."
        )
    return current_user


def require_manager_or_admin(current_user: User = Depends(get_current_user)) -> User:
    """MANAGER or ADMIN role required."""
    if is_admin_user(current_user):
        return current_user
    allowed = ["MANAGER", "GENERAL_MANAGER"]
    user_role = (current_user.role or "").strip().upper()  # legacy role string: case-insensitive, like is_admin_user
    assigned_role_code = getattr(current_user.assigned_role, "role_code", None)
    if user_role not in allowed and assigned_role_code not in allowed:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied. Manager or Admin role required."
        )
    return current_user


# ─── Auth Endpoints ───────────────────────────────────────────────────────────

@router.post("/login", response_model=TokenResponse)
def login(request: Request, credentials: LoginRequest, db: Session = Depends(get_db)):
    user_key = f"login:user:{credentials.username_or_email.strip().lower()}"
    login_limiter.check_rate_limit(request)
    login_limiter.check_key(user_key)
    service = AuthService(db)
    user = service.authenticate_user(credentials.username_or_email, credentials.password)
    if not user:
        login_limiter.record_failure(request)
        login_limiter.record_failure_key(user_key)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="اسم المستخدم أو كلمة المرور غير صحيحة."
        )
    login_limiter.record_success(request)
    login_limiter.record_success_key(user_key)

    client_ip = resolve_client_ip(request)
    user_agent = request.headers.get("user-agent")
    access_token, refresh_token, expires_in = service.claim_active_session_and_issue_tokens(
        user,
        client_ip=client_ip,
        device_name=credentials.device_name,
        user_agent=user_agent,
    )

    # Clean up stale tokens opportunistically (R-01 30-day cleanup)
    try:
        service.cleanup_stale_refresh_tokens(max_age_days=30)
    except Exception:
        pass

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
        expires_in=expires_in,
        user=user,
    )


@router.post("/refresh", response_model=TokenResponse)
def refresh_token(
    request: Request,
    payload: Optional[RefreshRequest] = None,
    db: Session = Depends(get_db),
):
    """
    R-01: Refreshes an access token using a valid refresh token.
    Rotates the refresh token and returns a new (access_token, refresh_token) pair.
    """
    if not payload or not payload.refresh_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token required in request body. Re-authentication required.",
        )

    service = AuthService(db)
    client_ip = resolve_client_ip(request)
    new_access, new_refresh, expires_in, user = service.rotate_refresh_token(
        payload.refresh_token, client_ip=client_ip
    )

    return TokenResponse(
        access_token=new_access,
        refresh_token=new_refresh,
        token_type="bearer",
        expires_in=expires_in,
        user=user,
    )


@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)):
    return current_user


@router.post("/me/change-password", response_model=ChangeOwnPasswordResponse)
def change_my_password(
    request: Request,
    payload: ChangeOwnPasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Change the logged-in user's own password; clears must_change_password and returns a new token pair."""
    service = AuthService(db)
    updated_user = service.change_own_password(current_user, payload.current_password, payload.new_password)
    client_ip = resolve_client_ip(request)
    new_access, new_refresh, expires_in = service.issue_tokens(updated_user, client_ip=client_ip)
    res = ChangeOwnPasswordResponse.model_validate(updated_user)
    res.access_token = new_access
    res.refresh_token = new_refresh
    res.expires_in = expires_in
    return res


@router.post("/logout")
def logout(
    request: Request,
    body: Optional[LogoutRequest] = None,
    authorization: Optional[str] = Header(None),
    db: Session = Depends(get_db),
):
    """
    Terminates the user's active session:
    - Revokes the signed JWT access token (if valid & unexpired) in the persistent blacklist.
    - When access token is expired or omitted, authenticates strictly via a valid active refresh_token
      (without accepting any unverified JWT claims) and revokes only that refresh token's family.
    - Enforces rate limiting on failed logout attempts.
    """
    limiter_key = f"logout:{login_limiter._get_client_ip(request)}"
    login_limiter.check_key(limiter_key)

    service = AuthService(db)
    raw_refresh = body.refresh_token if body else None
    try:
        username = service.logout_session(
            authorization=authorization,
            raw_refresh_token=raw_refresh,
        )
    except HTTPException:
        login_limiter.record_failure_key(limiter_key)
        raise

    login_limiter.record_success_key(limiter_key)
    return {
        "status": "success",
        "message": "تم تسجيل الخروج بنجاح وإلغاء صلاحية الجلسة.",
        "username": username,
    }


@router.get("/me/permissions", response_model=UserEffectivePermissionsResponse)
def get_my_permissions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Retrieve current logged-in user's effective permissions and roles for client-side UI adjustments."""
    service = AuthService(db)
    return service.get_user_permissions(current_user.user_id)


# ─── User Management Endpoints ───────────────────────────────────────────────

@router.get("/users", response_model=List[UserResponse])
def get_all_users(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("users.view"))
):
    """Get all users — Requires 'users.view' permission or Admin."""
    service = AuthService(db)
    return service.get_all_users()


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register_user(
    user_data: UserCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("users.manage"))
):
    """Register a new user — Requires 'users.manage' permission or Admin."""
    service = AuthService(db)
    return service.register_user(user_data, actor=current_user)


@router.patch("/users/{user_id}", response_model=UserResponse)
def update_user(
    user_id: int,
    update_data: UserUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("users.manage"))
):
    """Update user data (full_name, email, role, password) — Requires 'users.manage' permission or Admin."""
    service = AuthService(db)
    return service.update_user(user_id, update_data, actor=current_user)


@router.patch("/users/{user_id}/toggle-status", response_model=UserResponse)
def toggle_user_status(
    user_id: int,
    version: Optional[int] = Query(None, description="Expected record version for optimistic locking"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("users.manage"))
):
    """Activate or deactivate a user — Requires 'users.manage' permission or Admin. Cannot deactivate yourself."""
    service = AuthService(db)
    return service.toggle_user_status(user_id, actor=current_user, expected_version=version)


@router.post("/users/{user_id}/release-session")
def release_user_session(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """Force-release a user's active session (ADMIN only). Revokes active tokens and writes an AuditLog."""
    service = AuthService(db)
    return service.release_user_session(user_id, actor=current_user)


# ─── RBAC Permissions & Roles Endpoints ───────────────────────────────────────

@router.get("/permissions", response_model=List[PermissionModuleGroup])
def get_all_permissions(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("users.view"))
):
    """List all available system permissions grouped by functional module."""
    service = AuthService(db)
    return service.get_permissions_grouped()


@router.get("/roles", response_model=List[RoleResponse])
def get_all_roles(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("users.view"))
):
    """List all predefined and custom roles with their assigned permission codes."""
    service = AuthService(db)
    return service.get_all_roles()


@router.get("/users/{user_id}/permissions", response_model=UserEffectivePermissionsResponse)
def get_user_permissions(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("users.view"))
):
    """Get assigned role, effective permissions, and custom overrides for a specific user."""
    service = AuthService(db)
    return service.get_user_permissions(user_id)


@router.put("/users/{user_id}/permissions", response_model=UserEffectivePermissionsResponse)
def update_user_permissions(
    user_id: int,
    payload: UserPermissionsUpdatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("users.manage"))
):
    """Update user's assigned role and granular permission overrides with audit trail."""
    service = AuthService(db)
    return service.update_user_permissions(user_id, payload, actor=current_user)
