from datetime import datetime, timezone, timedelta
from typing import Iterable, List, Optional, Dict, Any, Set, Tuple
import re
import uuid
from fastapi import HTTPException, status
from sqlalchemy.orm import Session
import settings
from utils.db_safety import is_frozen_build
from modules.users.model import User, Role, Permission, RolePermission, UserPermission
from modules.audit_logs.service import AuditLogService
from modules.common.errors import CodedHTTPException
from modules.common.system_parameters import session_idle_timeout_seconds
from .schemas import UserCreate, UserUpdate, UserPermissionsUpdatePayload
from .security import (
    hash_password,
    verify_password,
    create_access_token,
    verify_access_token_signature,
    validate_password_strength,
    generate_refresh_token,
    hash_refresh_token,
    token_revocation_manager,
)
from .refresh_token_model import RefreshToken
from .grace_cache import assert_single_worker_mode, refresh_grace_cache
from .rate_limiter import login_limiter
from modules.common.sequence_generator import _acquire_sqlite_write_lock
from modules.notifications.websocket_manager import websocket_manager
from .permissions import (
    expire_user_session,
    get_user_permissions_breakdown,
    get_user_effective_permissions,
    invalidate_permission_cache,
    is_admin_user,
    is_session_currently_active,
    merge_role_and_overrides,
)

ADMIN_ROLE_CODE = "ADMIN"
USERS_MANAGE_PERMISSION = "users.manage"
MSG_ADMIN_ROLE_GRANT_FORBIDDEN = "لا يمكن منح دور مدير النظام إلا بواسطة مدير النظام."
MSG_ADMIN_ACCOUNT_EDIT_FORBIDDEN = "لا يمكن تعديل حساب مدير النظام إلا بواسطة مدير النظام."
MSG_PERMISSION_GRANT_FORBIDDEN = "لا يمكنك منح صلاحية لا تملكها."
MSG_WIDER_TARGET_FORBIDDEN = "لا يمكنك تعديل مستخدم يملك صلاحيات أوسع من صلاحياتك."
MANAGER_ROLE_CODES = {"MANAGER", "GENERAL_MANAGER"}
INITIAL_ADMIN_USERNAME = "admin"
MSG_CURRENT_PASSWORD_WRONG = "كلمة المرور الحالية غير صحيحة."
MSG_NEW_PASSWORD_SAME = "كلمة المرور الجديدة يجب أن تختلف عن كلمة المرور الحالية."
MSG_PASSWORD_CHANGE_NO_ACCOUNT = "لا يمكن تغيير كلمة المرور لهذا الحساب."
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]+")
_WHITESPACE_RE = re.compile(r"\s+")
MAX_DEVICE_NAME_LENGTH = 200
DEFAULT_DEVICE_NAME = "Unknown device"


def _as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def sanitize_device_name(device_name: Optional[str], user_agent: Optional[str] = None) -> str:
    """Returns a sanitized, length-bounded device label with User-Agent fallback."""
    for candidate in (device_name, user_agent):
        if not candidate or not isinstance(candidate, str):
            continue
        cleaned = _CONTROL_CHARS_RE.sub(" ", candidate)
        cleaned = _WHITESPACE_RE.sub(" ", cleaned).strip()
        if cleaned:
            return cleaned[:MAX_DEVICE_NAME_LENGTH]
    return DEFAULT_DEVICE_NAME


def clear_active_session_fields(user: User) -> None:
    user.active_session_id = None
    user.active_device_name = None
    user.active_login_at = None
    user.active_last_seen_at = None


def change_password_limiter_key(user_id: int) -> str:
    """login_limiter key for POST /auth/me/change-password (never collides with the IP keys of /login)."""
    return f"change-password:user:{user_id}"


class AuthService:
    def __init__(self, db: Session):
        self.db = db

    # ─── Privilege-escalation guards (non-ADMIN actors) ──────────────────────

    @staticmethod
    def _forbid(detail: str) -> None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)

    def _guard_admin_role_grant(self, actor: User, role_code: Optional[str]) -> None:
        """Only an ADMIN may give the ADMIN role (by role_id or legacy role string)."""
        if (role_code or "").strip().upper() == ADMIN_ROLE_CODE and not is_admin_user(actor):
            self._forbid(MSG_ADMIN_ROLE_GRANT_FORBIDDEN)

    def _guard_admin_target(self, actor: User, target: User) -> None:
        """Only an ADMIN may modify, re-password, toggle or re-permission an existing ADMIN account."""
        if is_admin_user(target) and not is_admin_user(actor):
            self._forbid(MSG_ADMIN_ACCOUNT_EDIT_FORBIDDEN)

    def _guard_permission_grant(self, actor: User, granted_codes: Iterable[str]) -> None:
        """A non-ADMIN may not grant users.manage nor any permission code they do not hold."""
        if is_admin_user(actor):
            return
        codes = {c for c in granted_codes if c}
        if not codes:
            return
        if USERS_MANAGE_PERMISSION in codes:
            self._forbid(MSG_PERMISSION_GRANT_FORBIDDEN)
        held = get_user_effective_permissions(self.db, actor.user_id) if actor.user_id is not None else set()
        if "*" in held:
            return
        if codes - held:
            self._forbid(MSG_PERMISSION_GRANT_FORBIDDEN)

    @staticmethod
    def _compute_effective_codes(role_obj: Optional[Role], overrides: Dict[str, bool]) -> Set[str]:
        """Same merge as get_user_effective_permissions for a non-ADMIN user, ignoring is_active."""
        return merge_role_and_overrides(role_obj, overrides.items())

    def _stored_overrides(self, user_id: int) -> Dict[str, bool]:
        rows = self.db.query(UserPermission).filter(UserPermission.user_id == user_id).all()
        return {up.permission.permission_code: bool(up.is_granted) for up in rows if up.permission}

    def _actor_effective_codes(self, actor: User) -> Set[str]:
        return get_user_effective_permissions(self.db, actor.user_id) if actor.user_id is not None else set()

    def _guard_wider_target(self, actor: User, target: User) -> None:
        """
        A non-ADMIN may only re-password, re-role, re-email or (de)activate users whose permissions are a
        subset of their own. Evaluated on the stored role + overrides, so an inactive target counts too.
        """
        if is_admin_user(actor):
            return
        self._guard_admin_target(actor, target)
        actor_codes = self._actor_effective_codes(actor)
        if "*" in actor_codes:
            return
        target_codes = self._compute_effective_codes(target.assigned_role, self._stored_overrides(target.user_id))
        # Legacy role strings grant manager-level access through require_manager_or_admin.
        target_is_manager = (target.role or "").strip().upper() in MANAGER_ROLE_CODES
        actor_is_manager = (actor.role or "").strip().upper() in MANAGER_ROLE_CODES or getattr(
            actor.assigned_role, "role_code", None
        ) in MANAGER_ROLE_CODES
        if (target_codes - actor_codes) or (target_is_manager and not actor_is_manager):
            self._forbid(MSG_WIDER_TARGET_FORBIDDEN)

    def _guard_role_assignment(self, actor: User, role_obj: Optional[Role], role_code: Optional[str]) -> None:
        """Assigning a role grants its permission set: apply the ADMIN-role and permission-subset rules."""
        self._guard_admin_role_grant(actor, role_obj.role_code if role_obj else role_code)
        if role_obj is not None:
            role_codes = [rp.permission.permission_code for rp in role_obj.role_permissions if rp.permission]
            self._guard_permission_grant(actor, role_codes)

    # ─── User management ─────────────────────────────────────────────────────

    def register_user(self, user_data: UserCreate, actor: User) -> User:
        # Check existing username or email
        existing_username = self.db.query(User).filter(User.username == user_data.username).first()
        if existing_username:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"اسم المستخدم '{user_data.username}' مستخدم بالفعل."
            )

        existing_email = self.db.query(User).filter(User.email == user_data.email).first()
        if existing_email:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"البريد الإلكتروني '{user_data.email}' مسجل بالفعل."
            )

        is_valid, err_msg = validate_password_strength(user_data.password)
        if not is_valid:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=err_msg
            )

        # Resolve role_id and role_code
        role_obj: Optional[Role] = None
        if user_data.role_id:
            role_obj = self.db.query(Role).filter(Role.role_id == user_data.role_id).first()
            if not role_obj:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"معرف الدور '{user_data.role_id}' غير موجود."
                )
        elif user_data.role:
            role_input = user_data.role.strip().upper()
            # Map legacy names if needed
            if role_input == "MANAGER":
                role_input = "GENERAL_MANAGER"
            elif role_input == "OPERATOR":
                role_input = "LOGISTICS_OPERATOR"

            role_obj = self.db.query(Role).filter(Role.role_code == role_input).first()

        role_code = role_obj.role_code if role_obj else (user_data.role.strip().upper() if user_data.role else "LOGISTICS_OPERATOR")
        role_id = role_obj.role_id if role_obj else None
        self._guard_role_assignment(actor, role_obj, role_code)

        user = User(
            username=user_data.username,
            email=user_data.email,
            full_name=user_data.full_name,
            hashed_password=hash_password(user_data.password),
            role=role_code,
            role_id=role_id,
        )
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)

        AuditLogService(self.db).log_activity(
            entity_type="User",
            entity_id=user.user_id,
            entity_code=user.username,
            action="CREATE",
            performed_by=actor.username if actor else "SYSTEM",
            new_data={"username": user.username, "role": user.role, "role_id": user.role_id}
        )

        return user

    def update_user(self, user_id: int, update_data: UserUpdate, actor: User) -> User:
        from modules.common.record_version import check_version_conflict, verify_and_bump_version_or_409

        user = self.db.query(User).filter(User.user_id == user_id).first()
        if not user:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="المستخدم غير موجود.")
        self._guard_admin_target(actor, user)
        touches_credentials_or_access = any(
            value is not None
            for value in (update_data.password, update_data.role, update_data.role_id, update_data.email)
        )
        if touches_credentials_or_access:
            self._guard_wider_target(actor, user)
        check_version_conflict(user, expected_version=update_data.version, table_name="users")

        old_data = {"role": user.role, "role_id": user.role_id, "full_name": user.full_name, "email": user.email}

        new_email = None
        if update_data.email is not None:
            existing = self.db.query(User).filter(
                User.email == update_data.email,
                User.user_id != user_id
            ).first()
            if existing:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"البريد الإلكتروني '{update_data.email}' مستخدم من مستخدم آخر."
                )
            new_email = update_data.email

        target_role = None
        if update_data.role_id is not None:
            target_role = self.db.query(Role).filter(Role.role_id == update_data.role_id).first()
            if not target_role:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"معرف الدور '{update_data.role_id}' غير موجود."
                )
            self._guard_role_assignment(actor, target_role, target_role.role_code)
        elif update_data.role is not None:
            role_input = update_data.role.strip().upper()
            if role_input == "MANAGER":
                role_input = "GENERAL_MANAGER"
            elif role_input == "OPERATOR":
                role_input = "LOGISTICS_OPERATOR"

            target_role = self.db.query(Role).filter(Role.role_code == role_input).first()
            if not target_role:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="AUTH_ROLE_UNKNOWN: Role does not exist."
                )
            self._guard_role_assignment(actor, target_role, role_input)

        if update_data.password is not None:
            is_valid, err_msg = validate_password_strength(update_data.password)
            if not is_valid:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=err_msg
                )

        verify_and_bump_version_or_409(
            user, expected_version=update_data.version, table_name="users", db=self.db
        )

        if update_data.full_name is not None:
            user.full_name = update_data.full_name

        if new_email is not None:
            user.email = new_email

        role_changed = False
        if target_role is not None:
            if user.role_id != target_role.role_id or user.role != target_role.role_code:
                role_changed = True
            user.role_id = target_role.role_id
            user.role = target_role.role_code

        password_changed = False
        if update_data.password is not None:
            user.hashed_password = hash_password(update_data.password)
            password_changed = True

        if role_changed or password_changed:
            user.token_version = (user.token_version or 0) + 1
            clear_active_session_fields(user)
            self.revoke_refresh_family(user_id=user.user_id)

        self.db.commit()
        self.db.refresh(user)
        if role_changed or password_changed:
            refresh_grace_cache.invalidate_user(user.user_id)
        if role_changed or password_changed:
            websocket_manager.disconnect_user_sockets(user.user_id)


        if update_data.password is not None:
            self._forget_admin_initial_password(user, update_data.password)

        AuditLogService(self.db).log_activity(
            entity_type="User",
            entity_id=user.user_id,
            entity_code=user.username,
            action="UPDATE",
            performed_by=actor.username if actor else "SYSTEM",
            old_data=old_data,
            new_data={"role": user.role, "role_id": user.role_id, "full_name": user.full_name, "email": user.email}
        )
        invalidate_permission_cache(user.user_id)

        return user

    def change_own_password(self, user: User, current_password: str, new_password: str) -> User:
        """Self-service password change (POST /auth/me/change-password). Verifies the current password,
        rejects an unchanged or weak new one, then stores the new hash and clears must_change_password."""
        db_user = self.db.get(User, user.user_id) if user is not None and user.user_id is not None else None
        if db_user is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=MSG_PASSWORD_CHANGE_NO_ACCOUNT)
        # Wrong current passwords are throttled per user with the login limiter (429 after 5 in 60 s).
        limiter_key = change_password_limiter_key(db_user.user_id)
        login_limiter.check_key(limiter_key)
        if not current_password or not verify_password(current_password, db_user.hashed_password, username=db_user.username):
            login_limiter.record_failure_key(limiter_key)
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=MSG_CURRENT_PASSWORD_WRONG)
        login_limiter.record_success_key(limiter_key)
        if new_password == current_password:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=MSG_NEW_PASSWORD_SAME)
        is_valid, err_msg = validate_password_strength(new_password)
        if not is_valid:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=err_msg)

        from modules.common.record_version import bump_version_only
        bump_version_only(db_user, table_name="users", db=self.db)

        was_forced = bool(db_user.must_change_password)
        db_user.hashed_password = hash_password(new_password)
        db_user.must_change_password = False
        db_user.token_version = (db_user.token_version or 0) + 1
        # If the user had an active single session, rotate sid in-place so the new
        # token pair returned to this caller stays valid on the same device.
        if db_user.active_session_id:
            now_utc = datetime.now(timezone.utc)
            db_user.active_session_id = str(uuid.uuid4())
            db_user.active_last_seen_at = now_utc
        self.revoke_refresh_family(user_id=db_user.user_id)
        self.db.commit()
        self.db.refresh(db_user)
        refresh_grace_cache.invalidate_user(db_user.user_id)
        websocket_manager.disconnect_user_sockets(db_user.user_id)

        self._forget_admin_initial_password(db_user, new_password)
        AuditLogService(self.db).log_activity(
            entity_type="User",
            entity_id=db_user.user_id,
            entity_code=db_user.username,
            action="UPDATE",
            old_data={"must_change_password": was_forced},
            new_data={"password_changed": True, "must_change_password": False},
            performed_by=db_user.username,
            changes_summary="Password changed by the user (self-service).",
        )
        invalidate_permission_cache(db_user.user_id)
        return db_user

    @staticmethod
    def _forget_admin_initial_password(user: User, new_password: str) -> bool:
        """Production build only: once the seeded admin has a new password, drop the plaintext
        ADMIN_INITIAL_PASSWORD line from the .env next to backend.exe right away. The developer's .env is never touched."""
        if not is_frozen_build() or user.username != INITIAL_ADMIN_USERNAME:
            return False
        env_password = settings.env_admin_initial_password(settings.ENV_PATH)
        if env_password is None or new_password == env_password:
            return False  # unreadable line (fail closed), or the admin re-set the .env password itself
        return settings.remove_env_key(settings.ENV_PATH, "ADMIN_INITIAL_PASSWORD")

    def toggle_user_status(
        self,
        user_id: int,
        actor: User,
        expected_version: Optional[int] = None,
    ) -> User:
        from modules.common.record_version import verify_and_bump_version_or_409

        user = self.db.query(User).filter(User.user_id == user_id).first()
        if not user:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="المستخدم غير موجود.")

        if actor.user_id is not None and user.user_id == actor.user_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="لا يمكن تعطيل حسابك الخاص."
            )

        self._guard_wider_target(actor, user)
        verify_and_bump_version_or_409(
            user, expected_version=expected_version, table_name="users", db=self.db
        )

        old_status = user.is_active
        user.is_active = not user.is_active
        user.token_version = (user.token_version or 0) + 1
        if not user.is_active:
            clear_active_session_fields(user)
            self.revoke_refresh_family(user_id=user.user_id)
        self.db.commit()
        self.db.refresh(user)
        if not user.is_active:
            refresh_grace_cache.invalidate_user(user.user_id)
            websocket_manager.disconnect_user_sockets(user.user_id)

        AuditLogService(self.db).log_activity(
            entity_type="User",
            entity_id=user.user_id,
            entity_code=user.username,
            action="UPDATE",
            performed_by=actor.username if actor else "SYSTEM",
            old_data={"is_active": old_status},
            new_data={"is_active": user.is_active}
        )
        invalidate_permission_cache(user.user_id)

        return user

    def authenticate_user(self, username_or_email: str, password: str) -> Optional[User]:
        user = self.db.query(User).filter(
            (User.username == username_or_email) | (User.email == username_or_email)
        ).first()

        # S-003: guard against unknown username — avoid AttributeError and timing leak
        if not user:
            return None

        # R-001: check active status before any password work or DB writes
        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="حساب المستخدم معطّل. تواصل مع مدير النظام.",
            )

        if not verify_password(password, user.hashed_password, username=user.username):
            return None


        # Automatically upgrade legacy SHA-256 hashes to PBKDF2
        if not user.hashed_password.startswith("pbkdf2_sha256$"):
            user.hashed_password = hash_password(password)
            self.db.commit()

        return user

    def generate_user_token(self, user: User) -> str:
        payload = {
            "sub": str(user.user_id),
            "username": user.username,
            "role": user.role,
            "tv": user.token_version or 0,
        }
        return create_access_token(payload)

    def _is_session_currently_active(self, user: User, now_utc: datetime) -> bool:
        """True if user holds an active_session_id whose last_seen/login timestamp is within idle timeout."""
        return is_session_currently_active(self.db, user, now_utc)

    def claim_active_session_and_issue_tokens(
        self,
        user: User,
        client_ip: Optional[str] = None,
        device_name: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> Tuple[str, str, int]:
        """
        Atomically enforces Single Active Session per User on login:
        - Acquires SQLite write lock so concurrent logins on two devices cannot both win.
        - Rejects with HTTP 409 AUTH_SESSION_ALREADY_ACTIVE if another unexpired session is active.
        - Otherwise revokes any lingering refresh tokens (e.g. from a crashed/expired session),
          claims a new active_session_id, and issues access (with `sid`) + refresh tokens.
        """
        _acquire_sqlite_write_lock(self.db)
        # Re-read fresh session state inside the write lock.
        fresh_user = self.db.get(User, user.user_id)
        if fresh_user is None:
            self.db.rollback()
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="المستخدم غير موجود أو تم حذفه.")
        self.db.refresh(fresh_user)

        now_utc = datetime.now(timezone.utc)
        if self._is_session_currently_active(fresh_user, now_utc):
            existing_device = fresh_user.active_device_name or DEFAULT_DEVICE_NAME
            login_at_utc = _as_utc(fresh_user.active_login_at) or _as_utc(fresh_user.active_last_seen_at) or now_utc
            login_at_iso = login_at_utc.isoformat()
            # Release SQLite BEGIN IMMEDIATE write lock before raising exception.
            self.db.rollback()
            raise CodedHTTPException(
                status_code=status.HTTP_409_CONFLICT,
                code="AUTH_SESSION_ALREADY_ACTIVE",
                message_ar=(
                    f'هذا الحساب نشط بالفعل على جهاز "{existing_device}" منذ {login_at_iso}. '
                    f"يرجى تسجيل الخروج من الجهاز الآخر أو التواصل مع مدير النظام لتحرير الجلسة."
                ),
                device_name=existing_device,
                login_at=login_at_iso,
            )

        # Revoke any lingering refresh tokens from an expired/crashed prior session.
        self.db.query(RefreshToken).filter(
            RefreshToken.user_id == fresh_user.user_id,
            RefreshToken.revoked_at.is_(None),
        ).update({"revoked_at": now_utc})
        refresh_grace_cache.invalidate_user(fresh_user.user_id)

        session_id = str(uuid.uuid4())
        fresh_user.active_session_id = session_id
        fresh_user.active_device_name = sanitize_device_name(device_name, user_agent)
        fresh_user.active_login_at = now_utc
        fresh_user.active_last_seen_at = now_utc

        access_token, raw_refresh, expires_in = self.issue_tokens(
            fresh_user,
            client_ip=client_ip,
            session_id=session_id,
            commit=True,
        )
        invalidate_permission_cache(fresh_user.user_id)
        return access_token, raw_refresh, expires_in

    def release_user_session(self, user_id: int, actor: User) -> Dict[str, Any]:
        """
        ADMIN-only force-release: clears active session columns, increments token_version,
        revokes all refresh tokens, disconnects open WebSockets, and writes an AuditLog record.
        """
        user = self.db.query(User).filter(User.user_id == user_id).first()
        if not user:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="المستخدم غير موجود.")

        previous_session_id = user.active_session_id
        previous_device_name = user.active_device_name
        previous_login_at = _as_utc(user.active_login_at).isoformat() if user.active_login_at else None
        was_active = bool(previous_session_id)

        from modules.common.record_version import bump_version_only
        bump_version_only(user, table_name="users", db=self.db)

        clear_active_session_fields(user)
        user.token_version = (user.token_version or 0) + 1
        now_utc = datetime.now(timezone.utc)
        self.db.query(RefreshToken).filter(
            RefreshToken.user_id == user.user_id,
            RefreshToken.revoked_at.is_(None),
        ).update({"revoked_at": now_utc})
        self.db.commit()
        self.db.refresh(user)

        refresh_grace_cache.invalidate_user(user.user_id)
        websocket_manager.disconnect_user_sockets(user.user_id)
        invalidate_permission_cache(user.user_id)

        AuditLogService(self.db).log_activity(
            entity_type="User",
            entity_id=user.user_id,
            entity_code=user.username,
            action="UPDATE",
            performed_by=actor.username if actor else "SYSTEM",
            changes_summary="Administrator force-released user active session.",
            old_data={
                "active_session_id": previous_session_id,
                "active_device_name": previous_device_name,
                "active_login_at": previous_login_at,
            },
            new_data={
                "active_session_id": None,
                "active_device_name": None,
                "active_login_at": None,
                "token_version": user.token_version,
            },
        )

        return {
            "status": "success",
            "user_id": user.user_id,
            "username": user.username,
            "released": was_active,
            "previous_device_name": previous_device_name,
            "previous_login_at": previous_login_at,
            "message": "تم تحرير جلسة المستخدم بنجاح.",
        }

    def issue_tokens(
        self,
        user: User,
        client_ip: Optional[str] = None,
        family_id: Optional[str] = None,
        commit: bool = True,
        session_id: Optional[str] = None,
    ) -> Tuple[str, str, int]:
        """
        R-01/R-02: Issues a short-lived access token and a cryptographically secure refresh token.
        Stores the SHA-256 hash in refresh_tokens table.
        Returns: (access_token, raw_refresh_token, expires_in_seconds)
        """
        expires_in = settings.JWT_ACCESS_TOKEN_EXPIRE_SECONDS
        claims = {
            "sub": str(user.user_id),
            "username": user.username,
            "role": user.role,
            "tv": user.token_version or 0,
        }
        effective_sid = session_id if session_id is not None else user.active_session_id
        if effective_sid:
            claims["sid"] = effective_sid
        access_token = create_access_token(
            claims,
            expires_in_seconds=expires_in,
        )

        raw_refresh = generate_refresh_token()
        t_hash = hash_refresh_token(raw_refresh)
        family = family_id or str(uuid.uuid4())
        refresh_expires = datetime.now(timezone.utc) + timedelta(seconds=settings.JWT_REFRESH_TOKEN_EXPIRE_SECONDS)

        record = RefreshToken(
            user_id=user.user_id,
            token_hash=t_hash,
            family_id=family,
            expires_at=refresh_expires,
            created_at=datetime.now(timezone.utc),
            created_by_ip=client_ip,
            session_id=effective_sid,
        )
        self.db.add(record)
        if commit:
            self.db.commit()
        else:
            self.db.flush()

        return access_token, raw_refresh, expires_in

    def rotate_refresh_token(
        self,
        raw_refresh_token: str,
        client_ip: Optional[str] = None,
    ) -> Tuple[str, str, int, User]:
        """
        R-01: Rotates refresh token atomically with single-branch grace handling (Design A).
        Assumes single-worker process mode (`assert_single_worker_mode`) and preserves
        strictly ONE active RefreshToken (`R2`) per `family_id` at all times:
        1. If token not found -> 401.
        2. If token already revoked:
           - If rotated (`replaced_by` active & unexpired) <= REFRESH_REUSE_GRACE_SECONDS ago,
             from matching `client_ip`, within `max_grace_hits` (<= 3), and encrypted grace
             entry exists in RAM: decrypt and return the SAME replacement `R2` with actual
             remaining `expires_in` — creating ZERO new DB rows/branches.
           - Otherwise (4th+ replay, expired window, IP mismatch, R2 already spent/revoked,
             missing grace entry, or direct revocation): REUSE DETECTED! Purge grace cache,
             revoke entire family_id, increment user.token_version += 1, log security audit,
             close open WebSockets, and raise 401.
        3. If unrevoked but expired -> revoke, purge grace entry, and raise 401.
        4. Normal rotation: revoke presented token, issue single child `R2`, commit atomically,
           delete prior family grace entry, and store encrypted `(A2, R2)` in RAM cache.
        """
        assert_single_worker_mode()
        if not raw_refresh_token or not isinstance(raw_refresh_token, str):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token.")

        with refresh_grace_cache.rotate_lock:
            captured_epoch = refresh_grace_cache.capture_invalidation_epoch()
            _acquire_sqlite_write_lock(self.db)

            t_hash = hash_refresh_token(raw_refresh_token)
            record = self.db.query(RefreshToken).filter(RefreshToken.token_hash == t_hash).first()
            if not record:
                self.db.rollback()
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token.")

            user = self.db.get(User, record.user_id)
            if not user or not user.is_active:
                self.db.rollback()
                refresh_grace_cache.invalidate_family(record.family_id)
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User account is inactive or not found.")

            now_utc = datetime.now(timezone.utc)

            # Enforce single-session idle expiry BEFORE grace replay or normal rotation so
            # /refresh can never resurrect an idle-expired session or mint a sid-less JWT.
            if user.active_session_id and not self._is_session_currently_active(user, now_utc):
                expire_user_session(self.db, user, now_utc=now_utc, commit=True)
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Token session expired due to inactivity.",
                )

            # Bound session refresh tokens can never replay via grace cache, mint a sid-less
            # token, or bypass session switch/clear.
            if record.session_id is not None and (
                not user.active_session_id or record.session_id != user.active_session_id
            ):
                if record.revoked_at is None:
                    record.revoked_at = now_utc
                    self.db.commit()
                else:
                    self.db.rollback()
                refresh_grace_cache.invalidate_family(record.family_id)
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Token session expired or revoked.",
                )

            # Check if already revoked
            if record.revoked_at is not None:
                rev_time = record.revoked_at if record.revoked_at.tzinfo else record.revoked_at.replace(tzinfo=timezone.utc)
                revocation_age = (now_utc - rev_time).total_seconds()
                replaced_child_active = False
                if record.replaced_by:
                    child = self.db.query(RefreshToken).filter(RefreshToken.token_hash == record.replaced_by).first()
                    if child is not None and child.revoked_at is None:
                        child_exp = (
                            child.expires_at
                            if child.expires_at.tzinfo
                            else child.expires_at.replace(tzinfo=timezone.utc)
                        )
                        replaced_child_active = child_exp >= now_utc

                if revocation_age <= settings.REFRESH_REUSE_GRACE_SECONDS and replaced_child_active:
                    cached, _ = refresh_grace_cache.consume(
                        raw_parent_refresh=raw_refresh_token,
                        parent_hash=t_hash,
                        expected_child_hash=record.replaced_by,
                        expected_family_id=record.family_id,
                        expected_user_id=user.user_id,
                        client_ip=client_ip,
                    )
                    if cached is not None:
                        return cached[0], cached[1], cached[2], user

                # Genuine REUSE DETECTED (4th+ replay, expired grace, IP mismatch, spent R2, or missing entry)!
                refresh_grace_cache.invalidate_family(record.family_id)

                # Revoke entire token family
                self.db.query(RefreshToken).filter(
                    RefreshToken.family_id == record.family_id,
                    RefreshToken.revoked_at.is_(None),
                ).update({"revoked_at": now_utc})

                # Invalidate all access tokens across all devices for this user
                user.token_version = (user.token_version or 0) + 1
                clear_active_session_fields(user)
                self.db.commit()

                AuditLogService(self.db).log_activity(
                    entity_type="Security",
                    entity_id=user.user_id,
                    entity_code=user.username,
                    action="REUSE_DETECTED",
                    performed_by="SYSTEM",
                    changes_summary=f"Refresh token reuse detected on family {record.family_id}. All user sessions terminated.",
                    new_data={"family_id": record.family_id, "token_version": user.token_version},
                )
                invalidate_permission_cache(user.user_id)
                websocket_manager.disconnect_user_sockets(user.user_id)
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Security alert: refresh token reuse detected. All sessions terminated.",
                )

            # Check expiration
            exp_time = record.expires_at if record.expires_at.tzinfo else record.expires_at.replace(tzinfo=timezone.utc)
            if exp_time < now_utc:
                record.revoked_at = now_utc
                self.db.commit()
                refresh_grace_cache.invalidate_family(record.family_id)
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token has expired. Please log in again.")

            # Normal rotation (single atomic transaction -> single active child in DB)
            if user.active_session_id:
                user.active_last_seen_at = now_utc
            access_token, new_refresh, expires_in = self.issue_tokens(
                user,
                client_ip=client_ip,
                family_id=record.family_id,
                commit=False,
                session_id=record.session_id if record.session_id is not None else user.active_session_id,
            )
            new_hash = hash_refresh_token(new_refresh)
            record.revoked_at = now_utc
            record.replaced_by = new_hash
            self.db.commit()

            payload, _ = verify_access_token_signature(access_token)
            access_exp_ts = int(payload["exp"]) if payload and "exp" in payload else (int(now_utc.timestamp()) + expires_in)
            grace_seconds = float(settings.REFRESH_REUSE_GRACE_SECONDS)
            if grace_seconds > 0:
                refresh_grace_cache.store_if_epoch_current(
                    captured_epoch=captured_epoch,
                    raw_parent_refresh=raw_refresh_token,
                    parent_hash=t_hash,
                    child_hash=new_hash,
                    family_id=record.family_id,
                    user_id=user.user_id,
                    client_ip=client_ip,
                    access_token=access_token,
                    new_refresh_token=new_refresh,
                    access_exp_ts=access_exp_ts,
                    original_expires_in=expires_in,
                    grace_seconds=grace_seconds,
                )
            else:
                refresh_grace_cache.invalidate_family(record.family_id)

            return access_token, new_refresh, expires_in, user

    def logout_session(
        self,
        *,
        authorization: Optional[str] = None,
        raw_refresh_token: Optional[str] = None,
    ) -> str:
        """
        Revokes active session tokens strictly on verified credentials:
        - Forged / invalid-signature JWTs are ALWAYS rejected with 401 before touching DB.
        - If access token is valid & unexpired: verifies user/token_version/blacklist and adds
          it to revoked_tokens (persisting across restarts).
        - If access token is expired or absent: ignores JWT claims completely and requires a valid,
          unrevoked, unexpired refresh_token, revoking ONLY that refresh token's family.
        - If both valid access token and refresh token are presented, both must belong to the same user.
        """
        now_utc = datetime.now(timezone.utc)
        bearer_token: Optional[str] = None
        jwt_user: Optional[User] = None
        jwt_payload: Optional[dict] = None
        jwt_sid: Optional[str] = None
        jwt_stale_sid = False
        jwt_expires_at: Optional[datetime] = None

        if authorization is not None and authorization.strip():
            parts = authorization.split()
            if len(parts) != 2 or parts[0].lower() != "bearer":
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid Authorization header format. Expected 'Bearer <token>'.",
                )
            bearer_token = parts[1].strip()
            jwt_payload, jwt_expired = verify_access_token_signature(bearer_token)
            if jwt_payload is None and not jwt_expired:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid access token signature.",
                )
            if jwt_payload is not None:
                if token_revocation_manager.is_revoked(bearer_token, db=self.db):
                    raise HTTPException(
                        status_code=status.HTTP_401_UNAUTHORIZED,
                        detail="Invalid or expired access token.",
                    )
                try:
                    jwt_uid = int(jwt_payload.get("sub", 0))
                except (TypeError, ValueError):
                    raise HTTPException(
                        status_code=status.HTTP_401_UNAUTHORIZED,
                        detail="Invalid or expired access token.",
                    )
                jwt_user = self.db.get(User, jwt_uid)
                if not jwt_user:
                    raise HTTPException(
                        status_code=status.HTTP_401_UNAUTHORIZED,
                        detail="المستخدم غير موجود أو تم حذفه.",
                    )
                if not jwt_user.is_active:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="حساب المستخدم معطّل. تواصل مع مدير النظام.",
                    )
                if jwt_payload.get("tv", 0) != (jwt_user.token_version or 0):
                    raise HTTPException(
                        status_code=status.HTTP_401_UNAUTHORIZED,
                        detail="Token session expired or revoked.",
                    )
                jwt_sid = jwt_payload.get("sid")
                if jwt_sid is not None and (
                    not jwt_user.active_session_id or jwt_sid != jwt_user.active_session_id
                ):
                    if raw_refresh_token is None:
                        raise HTTPException(
                            status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="Token session expired or revoked.",
                        )
                    # Access token belongs to a stale/cleared session; fall back strictly
                    # to refresh-token-authenticated revocation (without clearing another device).
                    jwt_stale_sid = True
                exp_ts = jwt_payload.get("exp")
                jwt_expires_at = (
                    datetime.fromtimestamp(exp_ts, tz=timezone.utc)
                    if exp_ts
                    else now_utc + timedelta(days=1)
                )

        refresh_record: Optional[RefreshToken] = None
        refresh_user: Optional[User] = None
        if raw_refresh_token is not None:
            if not isinstance(raw_refresh_token, str) or not raw_refresh_token.strip():
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid refresh token.",
                )
            _acquire_sqlite_write_lock(self.db)
            t_hash = hash_refresh_token(raw_refresh_token)
            refresh_record = self.db.query(RefreshToken).filter(RefreshToken.token_hash == t_hash).first()
            if not refresh_record or refresh_record.revoked_at is not None:
                self.db.rollback()
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid or revoked refresh token.",
                )
            exp_time = (
                refresh_record.expires_at
                if refresh_record.expires_at.tzinfo
                else refresh_record.expires_at.replace(tzinfo=timezone.utc)
            )
            if exp_time < now_utc:
                self.db.rollback()
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Refresh token has expired.",
                )
            refresh_user = self.db.get(User, refresh_record.user_id)
            if not refresh_user:
                self.db.rollback()
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid refresh token.",
                )
            if not refresh_user.is_active:
                self.db.rollback()
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="حساب المستخدم معطّل. تواصل مع مدير النظام.",
                )
            if jwt_user is not None and refresh_record.user_id != jwt_user.user_id:
                self.db.rollback()
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Refresh token does not belong to authenticated user.",
                )

        if jwt_user is None and refresh_record is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication or valid refresh token required.",
            )

        actor = jwt_user or refresh_user
        cleared_via_jwt_sid = (
            actor is not None
            and actor.active_session_id is not None
            and jwt_user is not None
            and not jwt_stale_sid
            and jwt_sid is not None
            and jwt_sid == actor.active_session_id
        )
        cleared_via_refresh_sid = (
            actor is not None
            and actor.active_session_id is not None
            and refresh_record is not None
            and refresh_record.session_id is not None
            and refresh_record.session_id == actor.active_session_id
        )
        should_clear_session = cleared_via_jwt_sid or cleared_via_refresh_sid
        revoke_all_for_user = cleared_via_jwt_sid and not cleared_via_refresh_sid

        if refresh_record is not None:
            _acquire_sqlite_write_lock(self.db)
            self.db.query(RefreshToken).filter(
                RefreshToken.family_id == refresh_record.family_id,
                RefreshToken.revoked_at.is_(None),
            ).update({"revoked_at": now_utc})
        if revoke_all_for_user and actor is not None:
            _acquire_sqlite_write_lock(self.db)
            self.db.query(RefreshToken).filter(
                RefreshToken.user_id == actor.user_id,
                RefreshToken.revoked_at.is_(None),
            ).update({"revoked_at": now_utc})
        elif refresh_record is None and jwt_user is not None and not jwt_stale_sid:
            _acquire_sqlite_write_lock(self.db)
            self.db.query(RefreshToken).filter(
                RefreshToken.user_id == jwt_user.user_id,
                RefreshToken.revoked_at.is_(None),
            ).update({"revoked_at": now_utc})

        if should_clear_session and actor is not None:
            clear_active_session_fields(actor)

        # Single atomic commit covering refresh revocation, access blacklist, and session clear.
        revoked_access_hash: Optional[str] = None
        if jwt_user is not None and bearer_token is not None and not jwt_stale_sid:
            revoked_access_hash = token_revocation_manager.revoke(
                bearer_token,
                jwt_user.user_id,
                jwt_expires_at or (now_utc + timedelta(days=1)),
                self.db,
                commit=False,
            )

        self.db.commit()

        if revoked_access_hash is not None:
            token_revocation_manager.mark_revoked_in_memory(revoked_access_hash)
        if should_clear_session and actor is not None:
            invalidate_permission_cache(actor.user_id)
        if revoke_all_for_user and actor is not None:
            refresh_grace_cache.invalidate_user(actor.user_id)
        elif refresh_record is not None:
            refresh_grace_cache.invalidate_family(refresh_record.family_id)
        elif jwt_user is not None and not jwt_stale_sid:
            refresh_grace_cache.invalidate_user(jwt_user.user_id)

        return actor.username

    def revoke_refresh_family(self, raw_refresh_token: Optional[str] = None, user_id: Optional[int] = None) -> int:
        """
        Revokes an entire refresh token family or all tokens for a user.
        """
        now_utc = datetime.now(timezone.utc)
        count = 0
        if raw_refresh_token:
            t_hash = hash_refresh_token(raw_refresh_token)
            record = self.db.query(RefreshToken).filter(RefreshToken.token_hash == t_hash).first()
            if record:
                count = self.db.query(RefreshToken).filter(
                    RefreshToken.family_id == record.family_id,
                    RefreshToken.revoked_at.is_(None),
                ).update({"revoked_at": now_utc})
                self.db.commit()
                refresh_grace_cache.invalidate_family(record.family_id)
                return count

        if user_id is not None:
            count = self.db.query(RefreshToken).filter(
                RefreshToken.user_id == user_id,
                RefreshToken.revoked_at.is_(None),
            ).update({"revoked_at": now_utc})
            self.db.commit()
            refresh_grace_cache.invalidate_user(user_id)

        return count

    def cleanup_stale_refresh_tokens(self, max_age_days: int = 30) -> int:
        """
        R-01: Deletes expired or revoked refresh tokens older than max_age_days.
        Purges historical IP information and keeps the table compact.
        """
        cutoff = datetime.now(timezone.utc) - timedelta(days=max_age_days)
        deleted = self.db.query(RefreshToken).filter(
            (RefreshToken.expires_at < cutoff) |
            ((RefreshToken.revoked_at.isnot(None)) & (RefreshToken.revoked_at < cutoff))
        ).delete(synchronize_session=False)
        self.db.commit()
        refresh_grace_cache.prune_expired()
        return deleted

    def get_all_users(self) -> List[User]:
        return self.db.query(User).order_by(User.user_id).all()

    def get_user_by_id(self, user_id: int) -> Optional[User]:
        return self.db.query(User).filter(User.user_id == user_id).first()

    # ─── RBAC Management Methods ──────────────────────────────────────────────

    def get_all_permissions(self) -> List[Permission]:
        return self.db.query(Permission).order_by(Permission.module_name, Permission.permission_code).all()

    def get_permissions_grouped(self) -> List[Dict[str, Any]]:
        perms = self.get_all_permissions()
        module_titles_ar = {
            "import_files": "ملفات الاستيراد",
            "lifecycle_board": "لوحة دورة حياة الشحنات",
            "purchase_orders": "أوامر الشراء",
            "freight_booking": "حجوزات الشحن",
            "cargo_shipping": "حركة وتتبع الشحن",
            "customs_clearance": "التخليص الجمركي",
            "customs_tariff": "التعريفة والبنود الجمركية",
            "cargox_nafeza": "كارجو إكس ومنظومة نافذة",
            "import_documentation": "مستندات الشحن والمطابقة",
            "financial_approval": "الاعتمادات وطلبات الصرف",
            "financial_settlement": "التسويات وتكلفة الوصول",
            "warehouse_receiving": "استلام المستودعات",
            "demurrage_detention": "الأرضيات وغرامات التأخير",
            "quotations": "عروض أسعار الشحن والتخليص",
            "master_data": "البيانات المرجعية الأساسية",
            "users_and_security": "المستخدمين وإدارة الصلاحيات",
            "audit_logs": "سجل العمليات والرقابة",
            "reports_and_analytics": "التقارير الإدارية والتحليلات",
        }
        groups_dict: Dict[str, List[Permission]] = {}
        for p in perms:
            groups_dict.setdefault(p.module_name, []).append(p)

        result = []
        for mod, items in groups_dict.items():
            result.append({
                "module_name": mod,
                "module_name_ar": module_titles_ar.get(mod, mod),
                "permissions": items,
            })
        return result

    def get_all_roles(self) -> List[Dict[str, Any]]:
        roles = self.db.query(Role).order_by(Role.role_id).all()
        result = []
        for r in roles:
            perm_codes = [rp.permission.permission_code for rp in r.role_permissions if rp.permission]
            result.append({
                "role_id": r.role_id,
                "role_code": r.role_code,
                "name_en": r.name_en,
                "name_ar": r.name_ar,
                "description": r.description,
                "is_system_role": r.is_system_role,
                "is_active": r.is_active,
                "version": r.version if getattr(r, "version", None) is not None else 1,
                "permissions": sorted(perm_codes),
            })
        return result

    def get_user_permissions(self, user_id: int) -> Dict[str, Any]:
        user = self.db.query(User).filter(User.user_id == user_id).first()
        if not user:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="المستخدم غير موجود.")

        breakdown = get_user_permissions_breakdown(self.db, user_id)
        return {
            "user_id": user.user_id,
            "username": user.username,
            "role": user.role,
            "role_id": user.role_id,
            "role_code": breakdown["role_code"],
            "effective_permissions": breakdown["effective_permissions"],
            "custom_grants": breakdown["custom_grants"],
            "custom_revocations": breakdown["custom_revocations"],
        }

    def update_user_permissions(
        self, user_id: int, payload: UserPermissionsUpdatePayload, actor: User
    ) -> Dict[str, Any]:
        from modules.common.record_version import check_version_conflict, verify_and_bump_version_or_409

        user = self.db.query(User).filter(User.user_id == user_id).first()
        if not user:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="المستخدم غير موجود.")
        self._guard_admin_target(actor, user)
        self._guard_wider_target(actor, user)
        check_version_conflict(user, expected_version=payload.version, table_name="users")

        old_role_id = user.role_id
        old_role_code = user.role

        target_role: Optional[Role] = None
        if payload.role_id is not None:
            target_role = self.db.query(Role).filter(Role.role_id == payload.role_id).first()
            if not target_role:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="الدور المحدد غير موجود.")
            self._guard_role_assignment(actor, target_role, target_role.role_code)

        all_perms_map = {p.permission_code: p.permission_id for p in self.db.query(Permission).all()}

        # The payload replaces the whole override set: omitted overrides (including denies) are deleted.
        # For a non-ADMIN, everything the user would gain (explicit grants and removed denies) must be
        # held by the actor.
        if not is_admin_user(actor):
            before = self._compute_effective_codes(user.assigned_role, self._stored_overrides(user.user_id))
            after_overrides = {
                item.permission_code: bool(item.is_granted)
                for item in payload.permissions
                if item.permission_code in all_perms_map
            }
            after = self._compute_effective_codes(target_role or user.assigned_role, after_overrides)
            self._guard_permission_grant(actor, after - before)

        verify_and_bump_version_or_409(
            user, expected_version=payload.version, table_name="users", db=self.db
        )

        # 1. Update role if specified
        role_changed = False
        if target_role is not None:
            if user.role_id != target_role.role_id or user.role != target_role.role_code:
                user.token_version = (user.token_version or 0) + 1
                role_changed = True
            user.role_id = target_role.role_id
            user.role = target_role.role_code

        # 2. Update / replace UserPermission overrides
        existing_ups = {up.permission_id: up for up in self.db.query(UserPermission).filter(UserPermission.user_id == user_id).all()}
        new_requested_pids = set()
        permissions_revoked = False

        for item in payload.permissions:
            pid = all_perms_map.get(item.permission_code)
            if not pid:
                continue
            new_requested_pids.add(pid)
            new_granted = bool(item.is_granted)
            if pid in existing_ups:
                up = existing_ups[pid]
                if bool(up.is_granted) and not new_granted:
                    permissions_revoked = True
                up.is_granted = item.is_granted
                up.granted_by = actor.user_id
            else:
                if not new_granted:
                    permissions_revoked = True
                up = UserPermission(
                    user_id=user.user_id,
                    permission_id=pid,
                    is_granted=item.is_granted,
                    granted_by=actor.user_id,
                )
                self.db.add(up)

        removed_pids: list[int] = []
        for pid, up in existing_ups.items():
            if pid not in new_requested_pids:
                # Safe cleanup: UserPermission is an override link table; revocation audited below
                if bool(up.is_granted):
                    permissions_revoked = True
                removed_pids.append(pid)
                self.db.delete(up)

        if role_changed:
            clear_active_session_fields(user)
            self.revoke_refresh_family(user_id=user.user_id)

        self.db.commit()
        self.db.refresh(user)
        if role_changed:
            refresh_grace_cache.invalidate_user(user.user_id)
        if role_changed or permissions_revoked:
            websocket_manager.disconnect_user_sockets(user.user_id)

        # Audit log
        AuditLogService(self.db).log_activity(
            entity_type="UserPermissions",
            entity_id=user.user_id,
            entity_code=user.username,
            action="UPDATE",
            performed_by=actor.username if actor else "SYSTEM",
            old_data={
                "role_id": old_role_id,
                "role": old_role_code,
                "revoked_override_pids": removed_pids,
            },
            new_data={
                "role_id": user.role_id,
                "role": user.role,
                "overrides_count": len(payload.permissions),
            },
        )
        invalidate_permission_cache(user.user_id)

        return self.get_user_permissions(user_id)
