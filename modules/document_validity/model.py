"""SQLAlchemy models for document validity rules and GAFTA member countries (Phase 3)."""

from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    Integer,
    String,
    Text,
    text,
)

from database.database import Base


class DocumentValidityRule(Base):
    """Configurable document validity rule with explicit verification status."""

    __tablename__ = "document_validity_rules"
    __table_args__ = (
        CheckConstraint(
            "verification_status IN ('TEMPORARY', 'CONFIRMED')",
            name="ck_dvr_verification_status",
        ),
    )

    rule_id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    rule_code = Column(String(80), unique=True, nullable=False, index=True)
    document_type = Column(String(80), nullable=False, index=True)
    rule_name_ar = Column(String(200), nullable=False)
    rule_name_en = Column(String(200), nullable=False)
    validity_days = Column(Integer, nullable=True)
    validity_months = Column(Integer, nullable=True)
    basis_event = Column(String(100), nullable=True)
    warning_days_before = Column(Integer, nullable=True)
    source_reference = Column(String(500), nullable=True)
    effective_date = Column(Date, nullable=True)
    verification_status = Column(
        String(20),
        nullable=False,
        default="TEMPORARY",
        server_default=text("'TEMPORARY'"),
    )
    notes = Column(Text, nullable=True)
    is_active = Column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("1"),
        index=True,
    )
    version = Column(Integer, nullable=False, default=1, server_default="1")
    created_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    created_by = Column(String(100), nullable=True)
    updated_by = Column(String(100), nullable=True)


class GaftaMemberCountry(Base):
    """GAFTA member country application status and compliance metadata."""

    __tablename__ = "gafta_member_countries"
    __table_args__ = (
        CheckConstraint(
            "application_status IN ('APPLIED', 'SPECIAL_TREATMENT', 'NOT_APPLIED')",
            name="ck_gafta_application_status",
        ),
        CheckConstraint(
            "rule_status IN ('TEMPORARY', 'CONFIRMED')",
            name="ck_gafta_rule_status",
        ),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    country_code = Column(String(2), unique=True, nullable=False, index=True)
    country_name_ar = Column(String(120), nullable=False)
    country_name_en = Column(String(120), nullable=False)
    application_status = Column(String(30), nullable=False)
    effective_date = Column(Date, nullable=True)
    source = Column(String(500), nullable=True)
    source_tag = Column(String(120), nullable=True)
    verified_at = Column(DateTime, nullable=True)
    rule_status = Column(
        String(20),
        nullable=False,
        default="TEMPORARY",
        server_default=text("'TEMPORARY'"),
    )
    free_zone_warning = Column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("1"),
    )
    requires_arab_coo_and_roo = Column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("1"),
    )
    notes = Column(Text, nullable=True)
    is_active = Column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("1"),
        index=True,
    )
    version = Column(Integer, nullable=False, default=1, server_default="1")
    created_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    created_by = Column(String(100), nullable=True)
    updated_by = Column(String(100), nullable=True)
