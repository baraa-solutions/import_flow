from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, ForeignKey, Index, Integer, String
from database.database import Base


class RefreshToken(Base):
    """
    R-01 Persistent Refresh Token & Rotation Registry.
    Tracks token hashes, expiration, revocation, and family lineage for reuse detection.
    """
    __tablename__ = "refresh_tokens"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash = Column(String(64), unique=True, nullable=False, index=True)  # SHA-256 of raw token
    family_id = Column(String(36), nullable=False, index=True)               # UUID4 grouping token lineage
    expires_at = Column(DateTime, nullable=False, index=True)                 # UTC expiration
    revoked_at = Column(DateTime, nullable=True, index=True)                  # Revocation timestamp
    replaced_by = Column(String(64), nullable=True)                           # Hash of next token in rotation
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    created_by_ip = Column(String(50), nullable=True)                         # Optional client IP for audit
    # Binds refresh lineage to users.active_session_id (Batch B / #5.a).
    # Nullable for pre-upgrade legacy rows and unit tests calling issue_tokens without a login session.
    session_id = Column(String(64), nullable=True, index=True)

    __table_args__ = (
        Index("ix_refresh_tokens_family_revoked", "family_id", "revoked_at"),
        Index("ix_refresh_tokens_hash_expires", "token_hash", "expires_at"),
    )
