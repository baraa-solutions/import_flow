from datetime import datetime, timezone
from sqlalchemy import Boolean, Column, DateTime, Integer, String, Text, UniqueConstraint, event
from database.database import Base


class AuditLog(Base):
    __tablename__ = "audit_logs"

    log_id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    entity_type = Column(String(100), nullable=False, index=True)  # ImportCompany, Supplier, ExternalServiceProvider
    entity_id = Column(Integer, nullable=False, index=True)
    entity_code = Column(String(100), index=True)
    action = Column(String(50), nullable=False)  # CREATE, UPDATE, DELETE, RESTORE
    changes_summary = Column(Text)
    old_values = Column(Text)  # JSON string
    new_values = Column(Text)  # JSON string
    reason_code = Column(String(50), nullable=True)  # NULL for initial CREATE/insert
    reason_note = Column(Text, nullable=True)
    import_file_id = Column(Integer, nullable=True, index=True)
    field_name = Column(String(100), nullable=True)
    performed_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False, index=True)
    performed_by = Column(String(100), default="System Admin")


@event.listens_for(AuditLog, "before_update")
def _audit_log_before_update(mapper, connection, target) -> None:  # noqa: ARG001
    raise ValueError("audit_logs is append-only")


@event.listens_for(AuditLog, "before_delete")
def _audit_log_before_delete(mapper, connection, target) -> None:  # noqa: ARG001
    raise ValueError("audit_logs is append-only")


class AuditChangeReason(Base):
    __tablename__ = "audit_change_reasons"
    __table_args__ = (
        UniqueConstraint("reason_code", name="uq_audit_change_reasons_reason_code"),
    )

    reason_id = Column(Integer, primary_key=True, autoincrement=True)
    reason_code = Column(String(50), nullable=False, unique=True, index=True)
    label_en = Column(String(150), nullable=False)
    label_ar = Column(String(150), nullable=False)
    is_active = Column(Boolean, nullable=False, default=True, server_default="1")
    sort_order = Column(Integer, nullable=False, default=0, server_default="0")
    version = Column(Integer, nullable=False, default=1, server_default="1")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    created_by = Column(String(100), nullable=True)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc), nullable=True)
    updated_by = Column(String(100), nullable=True)
