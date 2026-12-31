from datetime import date, datetime, timezone
from decimal import Decimal
from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    text,
)
from sqlalchemy.orm import relationship

from database.database import Base


class BankForm4Record(Base):
    __tablename__ = "bank_form4_records"

    # Primary Key
    form4_id = Column(Integer, primary_key=True, autoincrement=True, index=True)

    # Import File Linkage
    import_file_id = Column(Integer, ForeignKey("import_files.import_file_id"), nullable=False, index=True)
    import_file_code = Column(String(50), nullable=False, index=True)

    # Bank Details
    bank_id = Column(Integer, ForeignKey("external_service_providers.provider_id"), nullable=True, index=True)
    bank_name = Column(String(200), nullable=False)
    bank_branch = Column(String(150), nullable=True)
    bank_officer_name = Column(String(150), nullable=True)

    # Financing & FX
    financing_mode = Column(String(50), nullable=False, default="CAD")  # CAD, LC, ADVANCE, OPEN_ACCOUNT
    currency = Column(String(10), nullable=False, default="USD")  # USD, EUR, EGP
    fx_amount = Column(Numeric(20, 6), nullable=False, default=Decimal("0"))
    fx_allotment_status = Column(String(50), nullable=False, default="PENDING")  # PENDING, ALLOTTED, TRANSFERRED
    swift_reference = Column(String(100), nullable=True, index=True)

    # Form 4 Registration & Nafeza
    form4_number = Column(String(100), nullable=True, unique=True, index=True)
    form4_issue_date = Column(Date, nullable=True)
    nafeza_transmission_status = Column(String(50), nullable=False, default="AWAITING_BANK")  # AWAITING_BANK, TRANSMITTED, VALUE_MISMATCH, ACCEPTED

    # Financing Delay Tracking
    bank_delay_days = Column(Integer, default=0, nullable=False)
    daily_financing_cost = Column(Numeric(20, 6), default=Decimal("0"), nullable=False)
    total_financing_delay_cost = Column(Numeric(20, 6), default=Decimal("0"), nullable=False)

    notes = Column(Text, nullable=True)

    # Audit & Status
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc), nullable=False)
    created_by = Column(String(50), default="system", nullable=False)
    updated_by = Column(String(50), default="system", nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    version = Column(Integer, default=1, server_default=text("1"), nullable=False)

    # Relationships
    import_file = relationship("ImportFile", foreign_keys=[import_file_id], backref="bank_form4_records")
    bank = relationship("ExternalServiceProvider", foreign_keys=[bank_id])


class Form4ExemptionRule(Base):
    """Configurable catalog of Form 4 exemptions (SEED_ONCE; Batch 3 / PR-3A / D16)."""

    __tablename__ = "form4_exemption_rules"
    __table_args__ = (
        CheckConstraint(
            "verification_status IN ('TEMPORARY', 'CONFIRMED')",
            name="ck_f4er_verification_status",
        ),
    )

    rule_id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    rule_code = Column(String(80), unique=True, nullable=False, index=True)
    name_ar = Column(String(255), nullable=False)
    name_en = Column(String(255), nullable=False)
    description_ar = Column(Text, nullable=True)
    description_en = Column(Text, nullable=True)
    max_amount_usd = Column(Numeric(20, 6), nullable=True)
    window_months = Column(Integer, nullable=True)
    requires_original_shipment_link = Column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("0"),
    )
    requires_doc_attachment = Column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("1"),
    )
    requires_manager_approval = Column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("1"),
    )
    non_split_check = Column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("0"),
    )
    source_reference = Column(String(500), nullable=True)
    effective_date = Column(Date, nullable=True)
    verification_status = Column(
        String(20),
        nullable=False,
        default="TEMPORARY",
        server_default=text("'TEMPORARY'"),
    )
    document_required_label = Column(String(255), nullable=True)

    is_active = Column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("1"),
        index=True,
    )
    version = Column(Integer, nullable=False, default=1, server_default=text("1"))
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    created_by = Column(String(100), nullable=False, default="system")
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_by = Column(String(100), nullable=False, default="system")


class ImportFileForm4Exemption(Base):
    """Per-shipment Form 4 exemption or manager exception request with strict SoD."""

    __tablename__ = "import_file_form4_exemptions"
    __table_args__ = (
        CheckConstraint(
            "classification IN ('EXEMPT', 'EXCEPTED')",
            name="ck_iffe_classification",
        ),
        CheckConstraint(
            "status IN ('PENDING', 'APPROVED', 'REJECTED', 'REVOKED')",
            name="ck_iffe_status",
        ),
        CheckConstraint(
            "approved_by IS NULL OR approved_by <> created_by",
            name="ck_iffe_sod",
        ),
    )

    exemption_id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    exemption_code = Column(String(50), unique=True, nullable=False, index=True)
    import_file_id = Column(
        Integer,
        ForeignKey("import_files.import_file_id"),
        nullable=False,
        index=True,
    )
    classification = Column(String(20), nullable=False)
    rule_code = Column(String(80), nullable=True, index=True)
    original_import_file_id = Column(
        Integer,
        ForeignKey("import_files.import_file_id", ondelete="SET NULL"),
        nullable=True,
    )
    amount_usd_snapshot = Column(Numeric(20, 6), nullable=True)
    rolling_window_usd_snapshot = Column(Numeric(20, 6), nullable=True)
    reason = Column(Text, nullable=False)
    attachment_path = Column(String(500), nullable=True)
    attachment_uploaded_by = Column(String(100), nullable=True)
    status = Column(
        String(20),
        nullable=False,
        default="PENDING",
        server_default=text("'PENDING'"),
        index=True,
    )
    approved_by = Column(String(100), nullable=True)
    approved_role = Column(String(50), nullable=True)
    approved_at = Column(DateTime, nullable=True)
    rejection_reason = Column(Text, nullable=True)

    is_active = Column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("1"),
        index=True,
    )
    version = Column(Integer, nullable=False, default=1, server_default=text("1"))
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    created_by = Column(String(100), nullable=False)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_by = Column(String(100), nullable=False)

    import_file = relationship("ImportFile", foreign_keys=[import_file_id])
    original_import_file = relationship("ImportFile", foreign_keys=[original_import_file_id])


# ── Batch 3 Stage 2 (PR-3B / D17): Bank SLA, Holidays, Pauses & Pre-Send Attestation ──

class CairoBankHoliday(Base):
    """Editable Egyptian bank holiday calendar (SEED_ONCE, starts empty)."""

    __tablename__ = "cairo_bank_holidays"
    __table_args__ = (
        CheckConstraint(
            "verification_status IN ('TEMPORARY', 'CONFIRMED')",
            name="ck_cbh_verification_status",
        ),
    )

    holiday_id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    holiday_date = Column(Date, unique=True, nullable=False, index=True)
    name_ar = Column(String(150), nullable=False)
    name_en = Column(String(150), nullable=False)
    source_reference = Column(String(255), nullable=True)
    verification_status = Column(
        String(20),
        nullable=False,
        default="TEMPORARY",
        server_default=text("'TEMPORARY'"),
    )
    is_active = Column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("1"),
        index=True,
    )
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    created_by = Column(String(100), nullable=False, default="system")
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_by = Column(String(100), nullable=False, default="system")
    version = Column(Integer, nullable=False, default=1, server_default="1")


class Form4SlaPause(Base):
    """Deficiency-completion pause intervals excluded from the bank Form 4 SLA."""

    __tablename__ = "form4_sla_pauses"
    __table_args__ = (
        CheckConstraint(
            "pause_end_date IS NULL OR pause_end_date >= pause_start_date",
            name="ck_f4sp_date_range",
        ),
    )

    pause_id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    import_file_id = Column(
        Integer,
        ForeignKey("import_files.import_file_id"),
        nullable=False,
        index=True,
    )
    bank_doc_id = Column(
        Integer,
        ForeignKey("banking_document_sessions.bank_doc_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    form4_id = Column(
        Integer,
        ForeignKey("bank_form4_records.form4_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    pause_start_date = Column(Date, nullable=False)
    pause_end_date = Column(Date, nullable=True)
    reason = Column(Text, nullable=False)
    created_by = Column(String(100), nullable=False)
    resumed_by = Column(String(100), nullable=True)
    resumed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_by = Column(String(100), nullable=False)
    is_active = Column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("1"),
        index=True,
    )
    version = Column(Integer, nullable=False, default=1, server_default="1")

    import_file = relationship("ImportFile", foreign_keys=[import_file_id])


class Form4PreSendAttestation(Base):
    """Operator attestation confirming 3-way match & paper-vs-Nafeza check before bank send."""

    __tablename__ = "form4_pre_send_attestations"
    __table_args__ = (
        CheckConstraint(
            "status IN ('ACTIVE', 'INVALIDATED')",
            name="ck_f4psa_status",
        ),
    )

    attestation_id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    import_file_id = Column(
        Integer,
        ForeignKey("import_files.import_file_id"),
        nullable=False,
        index=True,
    )
    bank_doc_id = Column(
        Integer,
        ForeignKey("banking_document_sessions.bank_doc_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    form4_id = Column(
        Integer,
        ForeignKey("bank_form4_records.form4_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    operator_username = Column(String(100), nullable=False)
    attested_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    paper_vs_nafeza_confirmed = Column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("1"),
    )
    package_fingerprint = Column(String(64), nullable=False)
    file_fingerprints_json = Column(JSON, nullable=False)
    status = Column(
        String(20),
        nullable=False,
        default="ACTIVE",
        server_default=text("'ACTIVE'"),
        index=True,
    )
    invalidated_at = Column(DateTime, nullable=True)
    invalidated_reason = Column(String(255), nullable=True)
    notes = Column(Text, nullable=True)
    is_active = Column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("1"),
        index=True,
    )
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    created_by = Column(String(100), nullable=False)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_by = Column(String(100), nullable=False)

    import_file = relationship("ImportFile", foreign_keys=[import_file_id])
