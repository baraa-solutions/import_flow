from datetime import datetime, timezone
import json
import logging
from typing import Any, List, Optional

logger = logging.getLogger(__name__)
from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from database.database import Base


class CompanyGoeicRegistration(Base):
    """
    GOEIC Registration Model for Egyptian Import Compliance
    Governs Decree 43/2016 (Qualified Factory Registration) & White List 770/2005.
    Validity is dynamically computed based on active underlying certificates.
    """
    __tablename__ = "company_goeic_registrations"

    id = Column(
        Integer,
        primary_key=True,
        autoincrement=True,
        index=True,
    )

    company_id = Column(
        Integer,
        ForeignKey("import_companies.company_id"),
        nullable=False,
        index=True,
    )

    registration_type = Column(
        String(20),
        nullable=False,
        comment="'DECREE_43' or 'WHITE_LIST_770'",
    )

    status = Column(
        String(25),
        nullable=False,
        default="NOT_REQUIRED",
        comment="'NOT_REQUIRED', 'IN_PROGRESS', 'ACTIVE', 'GRACE_PERIOD', 'SUSPENDED_EXPIRED'",
    )

    decree_number = Column(
        String(50),
        nullable=True,
    )

    list_number = Column(
        String(50),
        nullable=True,
    )

    issue_date = Column(
        Date,
        nullable=True,
    )

    decree_pdf_url = Column(
        String(500),
        nullable=True,
    )

    approved_brands = Column(
        Text,
        nullable=True,
    )

    # JSON Array for factories and origins: [{"factory": "...", "country": "..."}]
    approved_factories_and_origins = Column(
        Text,
        nullable=True,
    )

    # JSON Array for approved HS codes: ["9403", "9401"]
    approved_hs_codes = Column(
        Text,
        nullable=True,
    )

    notes = Column(
        Text,
        nullable=True,
    )

    # ==================================================
    # System Fields
    # ==================================================
    is_active = Column(
        Boolean,
        default=True,
        nullable=False,
    )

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

    created_by = Column(
        String(100),
        nullable=True,
    )

    updated_by = Column(
        String(100),
        nullable=True,
    )

    __table_args__ = (
        UniqueConstraint("company_id", "registration_type", name="uq_company_goeic_type"),
    )

    # Relationship to tracking steps
    steps = relationship(
        "CompanyRegistrationStep",
        back_populates="registration",
        cascade="all, delete-orphan",
        order_by="CompanyRegistrationStep.step_order",
    )

    @property
    def parsed_factories_and_origins(self) -> List[dict]:
        """Parse stored JSON factories into python list."""
        if not self.approved_factories_and_origins:
            return []
        try:
            return json.loads(self.approved_factories_and_origins)
        except (json.JSONDecodeError, TypeError) as exc:
            logger.exception("Failed deserializing approved_factories_and_origins for registration_id=%s: %s", getattr(self, "registration_id", None), exc)
            return []

    @property
    def parsed_hs_codes(self) -> List[str]:
        """Parse stored JSON HS codes into python list."""
        if not self.approved_hs_codes:
            return []
        try:
            return json.loads(self.approved_hs_codes)
        except (json.JSONDecodeError, TypeError) as exc:
            logger.exception("Failed deserializing approved_hs_codes for registration_id=%s: %s", getattr(self, "registration_id", None), exc)
            return []


class CompanyRegistrationStep(Base):
    """
    GOEIC Registration Step Tracker
    Tracks sequential progress of company qualification and registration.
    """
    __tablename__ = "company_registration_steps"

    id = Column(
        Integer,
        primary_key=True,
        autoincrement=True,
        index=True,
    )

    registration_id = Column(
        Integer,
        ForeignKey("company_goeic_registrations.id"),
        nullable=False,
        index=True,
    )

    step_order = Column(
        Integer,
        nullable=False,
    )

    step_title = Column(
        String(300),
        nullable=False,
    )

    step_description = Column(
        Text,
        nullable=True,
    )

    is_completed = Column(
        Boolean,
        default=False,
        nullable=False,
    )

    completed_at = Column(
        Date,
        nullable=True,
    )

    completed_by = Column(
        String(100),
        nullable=True,
    )

    notes = Column(
        Text,
        nullable=True,
    )

    document_url = Column(
        String(500),
        nullable=True,
    )

    # ==================================================
    # System Fields
    # ==================================================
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

    registration = relationship(
        "CompanyGoeicRegistration",
        back_populates="steps",
    )
