import time
import unittest
from datetime import datetime, timezone, timedelta
from fastapi import HTTPException
from fastapi.testclient import TestClient
import jwt
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from database.database import Base, get_db
import settings
from modules.users.model import User
from modules.auth.refresh_token_model import RefreshToken
from modules.auth.revoked_token_model import RevokedToken
from modules.auth.router import router as auth_router
from modules.auth.security import (
    create_access_token,
    decode_access_token,
    generate_refresh_token,
    hash_refresh_token,
    token_revocation_manager,
)
from modules.auth.service import AuthService
from modules.auth.grace_cache import refresh_grace_cache
from modules.auth.permissions import resolve_user, authenticate_ws_token


class TestAuthStandardJwtAndRotation(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.SessionLocal = sessionmaker(bind=self.engine)
        self.db = self.SessionLocal()
        self.auth_service = AuthService(self.db)

        # Reset in-memory revocation manager and grace cache
        token_revocation_manager._revoked_hashes.clear()
        token_revocation_manager._initialized = True
        refresh_grace_cache.clear()

        # Create active test user
        self.test_user = User(
            username="security_tester",
            email="security_tester@importflow.com",
            full_name="Security Tester",
            hashed_password=AuthService(self.db).authenticate_user.__closure__ or "hash",  # will set below
            role="LOGISTICS_OPERATOR",
            is_active=True,
            token_version=1,
        )
        from modules.auth.security import hash_password
        self.test_user.hashed_password = hash_password("ValidPassword123")
        self.db.add(self.test_user)
        self.db.commit()
        self.db.refresh(self.test_user)

    def tearDown(self):
        refresh_grace_cache.clear()
        self.db.close()

    def test_01_access_token_uses_standard_pyjwt_hs256(self):
        """R-02: Access token must be standard RFC 7519 Base64URL HS256."""
        token = create_access_token(
            {"sub": str(self.test_user.user_id), "role": self.test_user.role, "tv": self.test_user.token_version},
            expires_in_seconds=1800,
        )
        parts = token.split(".")
        self.assertEqual(len(parts), 3, "Token must have 3 parts (header.payload.signature)")

        # Verify decoding with PyJWT directly
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])
        self.assertEqual(payload["sub"], str(self.test_user.user_id))
        self.assertEqual(payload["role"], self.test_user.role)
        self.assertEqual(payload["type"], "access")
        self.assertIn("iat", payload)
        self.assertIn("exp", payload)
        self.assertIn("jti", payload)

    def test_02_access_token_expiration(self):
        """R-02: Expired access token must be rejected."""
        expired_token = create_access_token(
            {"sub": str(self.test_user.user_id), "role": self.test_user.role},
            expires_in_seconds=-10,
        )
        self.assertIsNone(decode_access_token(expired_token))

    def test_03_algorithm_confusion_attacks_rejected(self):
        """R-02: Enforces strict HS256 algorithm validation and rejects 'none' or 'HS512'."""
        # Unsigned token (alg = none)
        unsigned_token = jwt.encode(
            {"sub": str(self.test_user.user_id), "exp": int(time.time()) + 1800, "iat": int(time.time())},
            key="",
            algorithm="none",
        )
        self.assertIsNone(decode_access_token(unsigned_token))

        # Signed with different algorithm (HS512)
        hs512_token = jwt.encode(
            {"sub": str(self.test_user.user_id), "exp": int(time.time()) + 1800, "iat": int(time.time())},
            key=settings.SECRET_KEY,
            algorithm="HS512",
        )
        self.assertIsNone(decode_access_token(hs512_token))

    def test_04_legacy_hex_signature_rejected(self):
        """R-02: Legacy tokens with hex signatures must fail decode (forced logout)."""
        legacy_token = "eyJhbGciOiAiSFMyNTYiLCAidHlwIjogIkpXVCJ9.eyJzdWIiOiAiMSJ9.deadbeef12345678"
        self.assertIsNone(decode_access_token(legacy_token))

    def test_05_issue_tokens_stores_hash_in_db(self):
        """R-01: Issuing tokens stores hashed refresh token in database."""
        access_token, raw_refresh, expires_in = self.auth_service.issue_tokens(
            self.test_user, client_ip="192.168.1.50"
        )
        self.assertIsNotNone(access_token)
        self.assertIsNotNone(raw_refresh)
        self.assertEqual(expires_in, settings.JWT_ACCESS_TOKEN_EXPIRE_SECONDS)

        # Refresh token must be hashed in DB
        t_hash = hash_refresh_token(raw_refresh)
        record = self.db.query(RefreshToken).filter(RefreshToken.token_hash == t_hash).first()
        self.assertIsNotNone(record)
        self.assertEqual(record.user_id, self.test_user.user_id)
        self.assertEqual(record.created_by_ip, "192.168.1.50")
        self.assertIsNone(record.revoked_at)
        self.assertIsNone(record.replaced_by)

    def test_06_rotate_refresh_token_lifecycle(self):
        """R-01: Refresh token rotation revokes old token and issues child in same family."""
        _, raw_refresh_1, _ = self.auth_service.issue_tokens(self.test_user)
        hash_1 = hash_refresh_token(raw_refresh_1)

        new_access, raw_refresh_2, expires_in, user = self.auth_service.rotate_refresh_token(
            raw_refresh_1, client_ip="192.168.1.51"
        )
        self.assertIsNotNone(new_access)
        self.assertNotEqual(raw_refresh_1, raw_refresh_2)

        # Old token must be marked revoked and replaced_by hash_2
        hash_2 = hash_refresh_token(raw_refresh_2)
        rec_1 = self.db.query(RefreshToken).filter(RefreshToken.token_hash == hash_1).first()
        self.assertIsNotNone(rec_1.revoked_at)
        self.assertEqual(rec_1.replaced_by, hash_2)

        # New token must be active in the same family
        rec_2 = self.db.query(RefreshToken).filter(RefreshToken.token_hash == hash_2).first()
        self.assertEqual(rec_2.family_id, rec_1.family_id)
        self.assertIsNone(rec_2.revoked_at)

    def test_07_refresh_grace_window_handles_race(self):
        """R-01 (Design A): Rotating within grace window (<=10s) returns the SAME replacement without branching."""
        _, raw_refresh_1, _ = self.auth_service.issue_tokens(self.test_user)
        fam_id = (
            self.db.query(RefreshToken)
            .filter(RefreshToken.token_hash == hash_refresh_token(raw_refresh_1))
            .one()
            .family_id
        )
        # Rotate once
        access_2, raw_refresh_2, expires_in_2, _ = self.auth_service.rotate_refresh_token(raw_refresh_1)

        # Immediately present raw_refresh_1 again within grace window (0s < 10s)
        new_access_3, raw_refresh_3, expires_in_3, _ = self.auth_service.rotate_refresh_token(raw_refresh_1)
        self.assertEqual(new_access_3, access_2)
        self.assertEqual(raw_refresh_3, raw_refresh_2)
        self.assertLessEqual(expires_in_3, expires_in_2)
        self.assertGreater(expires_in_3, 0)

        active_count = (
            self.db.query(RefreshToken)
            .filter(RefreshToken.family_id == fam_id, RefreshToken.revoked_at.is_(None))
            .count()
        )
        self.assertEqual(active_count, 1)

        # User token_version must NOT be incremented (no reuse panic)
        self.db.refresh(self.test_user)
        self.assertEqual(self.test_user.token_version, 1)

    def test_08_reuse_detection_after_grace_window(self):
        """R-01: Reusing a rotated refresh token after grace window revokes family and boots user."""
        _, raw_refresh_1, _ = self.auth_service.issue_tokens(self.test_user)
        hash_1 = hash_refresh_token(raw_refresh_1)

        # Rotate once
        _, raw_refresh_2, _, _ = self.auth_service.rotate_refresh_token(raw_refresh_1)
        rec_1 = self.db.query(RefreshToken).filter(RefreshToken.token_hash == hash_1).first()

        # Simulate that rotation happened 20 seconds ago (> REFRESH_REUSE_GRACE_SECONDS = 10s)
        rec_1.revoked_at = datetime.now(timezone.utc) - timedelta(seconds=20)
        self.db.commit()

        # Present raw_refresh_1 again after grace window -> REUSE ATTACK!
        with self.assertRaises(HTTPException) as ctx:
            self.auth_service.rotate_refresh_token(raw_refresh_1)

        self.assertEqual(ctx.exception.status_code, 401)
        self.assertIn("reuse detected", ctx.exception.detail.lower())

        # Family must be revoked completely
        family_tokens = self.db.query(RefreshToken).filter(RefreshToken.family_id == rec_1.family_id).all()
        for t in family_tokens:
            self.assertIsNotNone(t.revoked_at)

        # User token_version must be incremented to invalidate all access tokens
        self.db.refresh(self.test_user)
        self.assertEqual(self.test_user.token_version, 2)

    def test_09_stale_refresh_tokens_cleanup(self):
        """R-01: Cleans up revoked/expired refresh tokens older than 30 days."""
        # 1 old expired token (35 days ago)
        old_time = datetime.now(timezone.utc) - timedelta(days=35)
        old_token = RefreshToken(
            user_id=self.test_user.user_id,
            token_hash="old_expired_hash",
            family_id="fam1",
            expires_at=old_time,
            revoked_at=old_time,
            created_at=old_time,
            created_by_ip="1.2.3.4",
        )
        # 1 active fresh token
        fresh_time = datetime.now(timezone.utc) + timedelta(days=14)
        fresh_token = RefreshToken(
            user_id=self.test_user.user_id,
            token_hash="fresh_hash",
            family_id="fam2",
            expires_at=fresh_time,
            created_at=datetime.now(timezone.utc),
            created_by_ip="5.6.7.8",
        )
        self.db.add_all([old_token, fresh_token])
        self.db.commit()

        deleted = self.auth_service.cleanup_stale_refresh_tokens(max_age_days=30)
        self.assertEqual(deleted, 1)

        remaining = self.db.query(RefreshToken).all()
        self.assertEqual(len(remaining), 1)
        self.assertEqual(remaining[0].token_hash, "fresh_hash")

    def test_10_logout_and_password_change_revoke_sessions(self):
        """R-01/R-02: Logout and password change invalidate tokens and refresh families."""
        access_token, raw_refresh, _ = self.auth_service.issue_tokens(self.test_user)
        t_hash = hash_refresh_token(raw_refresh)

        # Verify active
        rec = self.db.query(RefreshToken).filter(RefreshToken.token_hash == t_hash).first()
        self.assertIsNone(rec.revoked_at)

        # Revoke family on logout
        self.auth_service.revoke_refresh_family(raw_refresh_token=raw_refresh)
        self.db.refresh(rec)
        self.assertIsNotNone(rec.revoked_at)

        # Change password revokes all refresh tokens and bumps token_version
        self.auth_service.change_own_password(self.test_user, "ValidPassword123", "NewSecurePassword456")
        self.db.refresh(self.test_user)
        self.assertEqual(self.test_user.token_version, 2)

    def test_11_websocket_authentication(self):
        """R-02: WebSocket handshake authenticates standard PyJWT tokens."""
        token = create_access_token(
            {"sub": str(self.test_user.user_id), "role": self.test_user.role, "tv": self.test_user.token_version}
        )
        # Mock SessionLocal used by authenticate_ws_token
        import modules.auth.permissions as perm_mod
        orig_session = perm_mod.SessionLocal
        perm_mod.SessionLocal = self.SessionLocal
        try:
            user = authenticate_ws_token(token)
            self.assertIsNotNone(user)
            self.assertEqual(user.user_id, self.test_user.user_id)

            # Invalid signature or expired token returns None
            self.assertIsNone(authenticate_ws_token("bad.token.signature"))
        finally:
            perm_mod.SessionLocal = orig_session

    def test_12_immediate_access_token_rejection_after_reuse_or_password_change(self):
        """R-01/R-02: Old access token must be rejected immediately (0ms delay) on reuse detection or password change."""
        # 1. User has active access token with current token_version
        access_token, raw_refresh, _ = self.auth_service.issue_tokens(self.test_user)
        # Verify access token works initially and populates auth_user cache
        authed_user = resolve_user(self.db, authorization=f"Bearer {access_token}")
        self.assertEqual(authed_user.user_id, self.test_user.user_id)

        # 2. Rotate token once
        _, raw_refresh_2, _, _ = self.auth_service.rotate_refresh_token(raw_refresh)

        # 3. Simulate reuse attack by presenting raw_refresh after grace window
        h = hash_refresh_token(raw_refresh)
        rec = self.db.query(RefreshToken).filter(RefreshToken.token_hash == h).first()
        rec.revoked_at = datetime.now(timezone.utc) - timedelta(seconds=30)
        self.db.commit()

        with self.assertRaises(HTTPException):
            self.auth_service.rotate_refresh_token(raw_refresh)

        # 4. Old access token must fail immediately on resolve_user without waiting for 30s cache TTL
        with self.assertRaises(HTTPException) as ctx:
            resolve_user(self.db, authorization=f"Bearer {access_token}")
        self.assertEqual(ctx.exception.status_code, 401)
        self.assertIn("expired or revoked", ctx.exception.detail.lower())

        # 5. Similarly, changing password immediately invalidates new active token
        new_access_token, _, _ = self.auth_service.issue_tokens(self.test_user)
        self.auth_service.change_own_password(self.test_user, "ValidPassword123", "BrandNewPass999")
        with self.assertRaises(HTTPException) as ctx2:
            resolve_user(self.db, authorization=f"Bearer {new_access_token}")
        self.assertEqual(ctx2.exception.status_code, 401)

    def test_13_user_deactivation_then_immediate_reactivation_clears_cache_without_waiting_30s(self):
        """Verify invalidate_permission_cache clears auth_user:{id} on deactivation/reactivation, allowing immediate access."""
        from utils.cache_manager import memory_cache
        from modules.auth.security import hash_password

        admin = User(
            username="admin_reactivator",
            email="admin_reactivator@importflow.com",
            full_name="Admin Reactivator",
            hashed_password=hash_password("AdminPass123!"),
            role="ADMIN",
            is_active=True,
            token_version=1,
        )
        self.db.add(admin)
        self.db.commit()
        self.db.refresh(admin)

        # 1. Active user with valid token resolves and populates auth_user cache
        access_token, _, _ = self.auth_service.issue_tokens(self.test_user)
        authed_user = resolve_user(self.db, authorization=f"Bearer {access_token}")
        self.assertEqual(authed_user.user_id, self.test_user.user_id)

        cache_key = f"auth_user:{self.test_user.user_id}"
        cached = memory_cache.get(cache_key)
        self.assertIsNotNone(cached)
        self.assertTrue(cached.get("is_active"))

        # 2. Deactivate user via toggle_user_status -> verify cache invalidated
        self.auth_service.toggle_user_status(
            actor=admin, user_id=self.test_user.user_id, expected_version=self.test_user.version
        )
        self.db.refresh(self.test_user)
        self.assertFalse(self.test_user.is_active)
        self.assertIsNone(memory_cache.get(cache_key))

        # 3a. Pre-deactivation access token fails immediately with 401 (token_version checked before is_active)
        with self.assertRaises(HTTPException) as ctx:
            resolve_user(self.db, authorization=f"Bearer {access_token}")
        self.assertEqual(ctx.exception.status_code, 401)
        from unittest.mock import patch
        with patch("modules.auth.permissions.SessionLocal", self.SessionLocal):
            self.assertIsNone(authenticate_ws_token(access_token))

        # 3b. A current-tv token belonging to an inactive user returns 403 and populates negative cache
        current_tv_token = self.auth_service.generate_user_token(self.test_user)
        with self.assertRaises(HTTPException) as ctx_inactive:
            resolve_user(self.db, authorization=f"Bearer {current_tv_token}")
        self.assertEqual(ctx_inactive.exception.status_code, 403)
        neg_cached = memory_cache.get(cache_key)
        self.assertIsNotNone(neg_cached)
        self.assertFalse(neg_cached.get("is_active"))
        # Stale-tv token against populated negative cache still returns 401, not 403
        with self.assertRaises(HTTPException) as ctx_stale_cached:
            resolve_user(self.db, authorization=f"Bearer {access_token}")
        self.assertEqual(ctx_stale_cached.exception.status_code, 401)

        # 4. Reactivate user immediately -> negative cache wiped, old tokens stay dead (401)
        self.auth_service.toggle_user_status(
            actor=admin, user_id=self.test_user.user_id, expected_version=self.test_user.version
        )
        self.db.refresh(self.test_user)
        self.assertTrue(self.test_user.is_active)
        self.assertIsNone(memory_cache.get(cache_key))

        with self.assertRaises(HTTPException) as ctx_revive:
            resolve_user(self.db, authorization=f"Bearer {access_token}")
        self.assertEqual(ctx_revive.exception.status_code, 401)

        # 5. User issues new tokens and accesses immediately without waiting for 30s TTL
        new_token, _, _ = self.auth_service.issue_tokens(self.test_user)
        authed_user2 = resolve_user(self.db, authorization=f"Bearer {new_token}")
        self.assertEqual(authed_user2.user_id, self.test_user.user_id)



if __name__ == "__main__":
    unittest.main()
