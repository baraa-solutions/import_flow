from sqlalchemy import Column, DateTime, Integer, String, UniqueConstraint

from database.database import Base


class RecordLock(Base):
    """Pessimistic edit lock held by a single user on an editable record."""

    __tablename__ = "record_locks"
    __table_args__ = (
        UniqueConstraint("entity_type", "entity_id", name="uq_record_locks_entity"),
    )

    lock_id = Column(Integer, primary_key=True, autoincrement=True)
    entity_type = Column(String(100), nullable=False, index=True)
    entity_id = Column(String(100), nullable=False, index=True)
    lock_token = Column(String(64), nullable=False, unique=True, index=True)
    locked_by = Column(String(100), nullable=False, index=True)
    locked_by_name = Column(String(200), nullable=False)
    locked_at = Column(DateTime, nullable=False)
    last_heartbeat_at = Column(DateTime, nullable=False)
    last_activity_at = Column(DateTime, nullable=False)
    expires_at = Column(DateTime, nullable=False, index=True)
    idle_warning_at = Column(DateTime, nullable=False)
    idle_timeout_at = Column(DateTime, nullable=False)
