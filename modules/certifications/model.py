"""
Company Certifications & Trademarks Model (GOEIC Decree 43 / ISO 9001 / WIPO Madrid).
"""
from datetime import datetime, timezone
from sqlalchemy import Boolean, Column, Date, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from database.database import Base


class CompanyCertifications(Base):
    __tablename__ = "company_certifications"

    id = Column(
        Integer,
        primary_key=True,
        autoincrement=True,
        index=True
    )

    company_id = Column(
        Integer,
        ForeignKey("import_companies.company_id"),
        unique=True,
        nullable=False,
        index=True
    )

    # ==================================================
    # ISO 9001 Unified Fields
    # ==================================================
    iso_is_active = Column(
        Boolean,
        default=False,
        nullable=False
    )
    iso_cert_number = Column(
        String(100),
        nullable=True
    )
    iso_issuing_body = Column(
        String(200),
        nullable=True
    )
    iso_issue_date = Column(
        Date,
        nullable=True
    )
    iso_expiry_date = Column(
        Date,
        nullable=True
    )
    iso_document_url = Column(
        String(500),
        nullable=True
    )

    # ==================================================
    # WIPO Madrid Monitor Fields
    # ==================================================
    wipo_is_active = Column(
        Boolean,
        default=False,
        nullable=False
    )
    wipo_reg_no = Column(
        String(100),
        nullable=True
    )
    wipo_expiry_date = Column(
        Date,
        nullable=True
    )
    wipo_document_url = Column(
        String(500),
        nullable=True
    )

    # ==================================================
    # EUIPO Fields
    # ==================================================
    euipo_is_active = Column(
        Boolean,
        default=False,
        nullable=False
    )
    euipo_reg_no = Column(
        String(100),
        nullable=True
    )
    euipo_expiry_date = Column(
        Date,
        nullable=True
    )
    euipo_document_url = Column(
        String(500),
        nullable=True
    )

    # ==================================================
    # Global Brand Database Fields
    # ==================================================
    global_brand_is_active = Column(
        Boolean,
        default=False,
        nullable=False
    )
    global_brand_ref = Column(
        String(100),
        nullable=True
    )
    brand_expiry_date = Column(
        Date,
        nullable=True
    )
    brand_document_url = Column(
        String(500),
        nullable=True
    )

    # ==================================================
    # System Audit Fields
    # ==================================================
    created_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False
    )
    created_by = Column(
        String(100),
        nullable=True
    )
    updated_by = Column(
        String(100),
        nullable=True
    )

    # Relationships
    company = relationship("ImportCompany", foreign_keys=[company_id])
