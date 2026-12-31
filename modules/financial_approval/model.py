"""
Financial & Management Approval Models (Phase 2 - BP-012 & BP-013)
"""

from datetime import datetime, date, timezone
from decimal import Decimal
from typing import Optional
import sqlalchemy as sa
from sqlalchemy import String, Float, Integer, DateTime, Date, ForeignKey, Boolean, Numeric, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from database.database import Base


class PaymentRequestSession(Base):
    """
    Payment Request for Supplier or Financial Settlement (BP-012).
    Tracks requested amounts, beneficiary bank details, exchange rates, remaining PO balance, and payment status.
    """

    __tablename__ = "payment_request_sessions"
    __table_args__ = (
        sa.CheckConstraint(
            "charge_bearer IS NULL OR charge_bearer IN ('OUR','SHA','BEN')",
            name="ck_prs_charge_bearer",
        ),
        sa.CheckConstraint(
            "swift_charge_bearer IS NULL OR swift_charge_bearer IN ('OUR','SHA','BEN')",
            name="ck_prs_swift_charge_bearer",
        ),
    )

    payment_id: Mapped[int] = mapped_column(
        Integer, primary_key=True, index=True, autoincrement=True
    )
    payment_code: Mapped[str] = mapped_column(
        String(50), unique=True, index=True, nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)

    # Optional Link to Import File, Purchase Order or Project
    import_file_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("import_files.import_file_id"), nullable=True, index=True
    )
    po_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("purchase_orders.po_id"), nullable=True, index=True
    )
    supplier_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("suppliers.supplier_id"), nullable=True, index=True
    )
    supplier_name: Mapped[str] = mapped_column(String(200), nullable=False)
    project_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("projects.project_id"), nullable=True, index=True
    )

    # Payment Type: 'Advance Payment', 'Against B/L', 'Letter of Credit (L/C)', 'Documentary Collection (CAD)', 'Final Settlement'
    payment_type: Mapped[str] = mapped_column(
        String(50), default="Advance Payment", nullable=False
    )

    # Financial Breakdown & Conversion
    requested_amount: Mapped[Decimal] = mapped_column(Numeric(20, 6), nullable=False, default=Decimal("0"))
    advance_percentage: Mapped[Optional[Decimal]] = mapped_column(Numeric(20, 8), nullable=True)
    currency_code: Mapped[str] = mapped_column(String(10), default="USD", nullable=False)
    exchange_rate: Mapped[Decimal] = mapped_column(Numeric(20, 8), nullable=False)
    requested_amount_egp: Mapped[Decimal] = mapped_column(Numeric(20, 6), default=Decimal("0"), nullable=False)

    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    request_date: Mapped[date] = mapped_column(Date, default=date.today, nullable=False)

    # Status: 'Draft', 'Pending Approval', 'Approved', 'Paid', 'Rejected'
    status: Mapped[str] = mapped_column(
        String(50), default="Draft", nullable=False, index=True
    )

    # Beneficiary Bank Details Snapshot
    beneficiary_name: Mapped[str] = mapped_column(String(200), nullable=True)
    bank_name: Mapped[str] = mapped_column(String(200), nullable=True)
    swift_code: Mapped[str] = mapped_column(String(50), nullable=True)
    iban_account_no: Mapped[str] = mapped_column(String(100), nullable=True)
    bank_country: Mapped[str] = mapped_column(String(100), nullable=True)

    # Verification & Confirmation & SWIFT Reconciliation
    swift_reference_no: Mapped[str] = mapped_column(String(100), nullable=True)
    swift_receipt_date: Mapped[date] = mapped_column(Date, nullable=True)
    swift_transferred_amount: Mapped[Optional[Decimal]] = mapped_column(Numeric(20, 6), nullable=True)
    swift_transferred_currency: Mapped[str] = mapped_column(String(10), nullable=True)
    swift_variance_amount: Mapped[Optional[Decimal]] = mapped_column(Numeric(20, 6), nullable=True, default=Decimal("0"))
    swift_variance_status: Mapped[str] = mapped_column(String(50), nullable=True, default="Pending") # 'Matched', 'Deficit', 'Surplus', 'Pending'
    swift_processing_days: Mapped[int] = mapped_column(Integer, nullable=True)
    swift_reconciliation_notes: Mapped[str] = mapped_column(Text, nullable=True)
    # D03: SWIFT charge bearer (:71A:), gross / bank fees / net received split, and variance reason
    charge_bearer: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    swift_charge_bearer: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    charge_bearer_mismatch: Mapped[Optional[bool]] = mapped_column(
        Boolean, nullable=True, default=False, server_default=sa.text("0")
    )
    charge_bearer_ocr_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    charge_bearer_needs_review: Mapped[Optional[bool]] = mapped_column(
        Boolean, nullable=True, default=False, server_default=sa.text("0")
    )
    gross_transferred_amount: Mapped[Optional[Decimal]] = mapped_column(Numeric(20, 6), nullable=True)
    our_bank_commission_amount: Mapped[Optional[Decimal]] = mapped_column(Numeric(20, 6), nullable=True)
    our_bank_commission_currency: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    our_bank_commission_egp: Mapped[Optional[Decimal]] = mapped_column(Numeric(20, 6), nullable=True)
    supplier_deducted_fee_amount: Mapped[Optional[Decimal]] = mapped_column(Numeric(20, 6), nullable=True)
    net_received_amount: Mapped[Optional[Decimal]] = mapped_column(Numeric(20, 6), nullable=True)
    variance_reason_code: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    variance_reason_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # Realised Payment in EGP (ACC2-T07)
    paid_amount_egp: Mapped[Optional[Decimal]] = mapped_column(Numeric(20, 6), nullable=True)
    paid_exchange_rate: Mapped[Optional[Decimal]] = mapped_column(Numeric(20, 8), nullable=True)
    # D21: Third-party payment & intermediary bank/party details
    is_third_party_payment: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=sa.text("0")
    )
    third_party_beneficiary_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    intermediary_bank_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    intermediary_bank_swift: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    intermediary_party_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    third_party_auth_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey(
            "payment_third_party_authorizations.auth_id",
            ondelete="SET NULL",
            name="fk_payment_request_sessions_third_party_auth_id",
            use_alter=True,
        ),
        nullable=True,
    )
    notes: Mapped[str] = mapped_column(Text, nullable=True)

    # Audit & Soft Delete
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc), nullable=False
    )
    created_by: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    updated_by: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)


class PaymentThirdPartyAuthorization(Base):
    """
    Written third-party payment authorization (Batch 2 Stage 4 / PR-2D / D21).
    Enforces DB-level status check and strict non-recorder SoD (approved_by <> recorded_by).
    """

    __tablename__ = "payment_third_party_authorizations"
    __table_args__ = (
        sa.CheckConstraint(
            "status IN ('PENDING','APPROVED','REJECTED','REVOKED')",
            name="ck_ptpa_status",
        ),
        sa.CheckConstraint(
            "approved_by IS NULL OR approved_by <> recorded_by",
            name="ck_ptpa_sod",
        ),
    )

    auth_id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True, autoincrement=True)
    auth_code: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    payment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("payment_request_sessions.payment_id"), nullable=False, index=True
    )
    import_file_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("import_files.import_file_id"), nullable=True, index=True
    )
    supplier_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("suppliers.supplier_id"), nullable=True, index=True
    )
    third_party_name: Mapped[str] = mapped_column(String(200), nullable=False)
    third_party_country: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    third_party_iban: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    third_party_swift_code: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    third_party_bank_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    relationship_to_supplier: Mapped[str] = mapped_column(String(150), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    authorization_doc_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    authorization_doc_uploaded_by: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    valid_from: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    valid_until: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(
        String(25), default="PENDING", server_default="PENDING", nullable=False, index=True
    )
    recorded_by: Mapped[str] = mapped_column(String(100), nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc), nullable=False
    )
    approved_by: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    rejection_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Audit & Optimistic Concurrency
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1", nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=sa.text("1"), nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    created_by: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    updated_by: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)


class ImportBudgetApproval(Base):
    """
    Import File Budget Approval (BP-013).
    Consolidates Invoice Cost, Estimated Freight, Estimated Customs & VAT, and Local Handling to form total approved budget.
    """

    __tablename__ = "import_budget_approvals"

    budget_id: Mapped[int] = mapped_column(
        Integer, primary_key=True, index=True, autoincrement=True
    )
    budget_code: Mapped[str] = mapped_column(
        String(50), unique=True, index=True, nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)

    import_file_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("import_files.import_file_id"), nullable=True, index=True
    )
    po_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("purchase_orders.po_id"), nullable=True, index=True
    )
    project_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("projects.project_id"), nullable=True, index=True
    )

    # Financial Components (EGP & Multi-Currency)
    invoice_amount_egp: Mapped[Optional[Decimal]] = mapped_column(Numeric(20, 6), default=Decimal("0"), nullable=True)
    invoice_amount_foreign: Mapped[Optional[Decimal]] = mapped_column(Numeric(20, 6), default=Decimal("0"), nullable=True)
    invoice_currency: Mapped[Optional[str]] = mapped_column(String(10), default="USD", nullable=True)
    freight_cost_egp: Mapped[Optional[Decimal]] = mapped_column(Numeric(20, 6), default=Decimal("0"), nullable=True)
    freight_cost_foreign: Mapped[Optional[Decimal]] = mapped_column(Numeric(20, 6), default=Decimal("0"), nullable=True)
    freight_currency: Mapped[Optional[str]] = mapped_column(String(10), default="USD", nullable=True)
    customs_duties_egp: Mapped[Optional[Decimal]] = mapped_column(Numeric(20, 6), default=Decimal("0"), nullable=True)
    clearance_inland_egp: Mapped[Optional[Decimal]] = mapped_column(Numeric(20, 6), default=Decimal("0"), nullable=True)
    exchange_rate: Mapped[Optional[Decimal]] = mapped_column(Numeric(20, 8), nullable=True)
    total_budget_egp: Mapped[Optional[Decimal]] = mapped_column(Numeric(20, 6), default=Decimal("0"), nullable=True)

    # Budget Status: 'Draft', 'Pending Review', 'Needs Revalidation', 'Budget Approved', 'Superseded', 'Budget Exceeded', 'Rejected'
    budget_status: Mapped[str] = mapped_column(
        String(50), default="Pending Review", nullable=False, index=True
    )
    approved_by: Mapped[str] = mapped_column(String(100), nullable=True)
    approved_date: Mapped[date] = mapped_column(Date, nullable=True)
    notes: Mapped[str] = mapped_column(Text, nullable=True)

    # Batch 4B: Authoritative customs consultation snapshot frozen on approval
    consultation_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey(
            "customs_consultation_sessions.consultation_id",
            ondelete="SET NULL",
            name="fk_iba_consultation_id",
        ),
        nullable=True,
        index=True,
    )
    consultation_snapshot_json: Mapped[Optional[dict]] = mapped_column(sa.JSON, nullable=True)
    consultation_snapshot_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    # Versioning & Revision Tracking
    parent_budget_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("import_budget_approvals.budget_id"), nullable=True, index=True
    )
    revision_number: Mapped[int] = mapped_column(Integer, default=1, server_default="1", nullable=False)

    # Upstream Variance & Segregation of Duties Tracking
    last_variance_check: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    has_unresolved_variance: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa.false(), nullable=False)
    variance_override_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    variance_overridden_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    upstream_modified_by: Mapped[str | None] = mapped_column(String(100), nullable=True)

    # Audit & Soft Delete
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc), nullable=False
    )
    created_by: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    updated_by: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)


class BudgetVarianceLog(Base):
    """
    Detailed audit log of live upstream variances detected between
    upstream costing sessions (customs clearance, freight, invoice) and import budgets.
    """
    __tablename__ = "budget_variance_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, index=True)
    budget_id: Mapped[int] = mapped_column(Integer, ForeignKey("import_budget_approvals.budget_id"), nullable=False, index=True)
    import_file_id: Mapped[int] = mapped_column(Integer, ForeignKey("import_files.import_file_id"), nullable=False, index=True)

    field_name: Mapped[str] = mapped_column(String(100), nullable=False)
    old_value: Mapped[Decimal] = mapped_column(Numeric(20, 6), nullable=False, default=Decimal("0"))
    new_value: Mapped[Decimal] = mapped_column(Numeric(20, 6), nullable=False, default=Decimal("0"))
    variance_amount: Mapped[Decimal] = mapped_column(Numeric(20, 6), nullable=False, default=Decimal("0"))
    variance_percentage: Mapped[Decimal] = mapped_column(Numeric(20, 8), nullable=False, default=Decimal("0"))
    threshold_percentage: Mapped[Decimal] = mapped_column(Numeric(20, 8), nullable=False, default=Decimal("5"))
    is_hard_block: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    detected_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    modified_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    resolved_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    resolution_type: Mapped[str] = mapped_column(String(50), default="pending", nullable=False)  # 'pending', 'synced', 'overridden', 'dismissed', 'auto_updated'
    justification_note: Mapped[str | None] = mapped_column(Text, nullable=True)


class BudgetVarianceSetting(Base):
    """
    Configurable settings for budget variance thresholds and rules.
    """
    __tablename__ = "budget_variance_settings"

    setting_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, index=True)
    setting_key: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    setting_value: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    updated_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc), nullable=False)


# --- SWIFT EXTRACTION REVIEW LAYER MODELS ---
class SwiftExtractionBatch(Base):
    """
    SWIFT MT103 Extraction Batch.
    Tracks batch lifecycle from raw upload through extraction, human review, confirmation, and matching.
    Lifecycle States:
      - 'EXTRACTED_PENDING_REVIEW': Initial extraction completed, pending human review.
      - 'REVIEWED_CONFIRMED': Human confirmed all fields, unlocked for Matching Matrix.
      - 'RECONCILED': Reconciled with payment request.
      - 'REJECTED': Rejected by human reviewer.
    """
    __tablename__ = "swift_extraction_batches"

    batch_id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True, autoincrement=True)
    batch_code: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    source_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    source_file_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    raw_source_text: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(50), default="EXTRACTED_PENDING_REVIEW", nullable=False, index=True
    )
    reviewed_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    matched_payment_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("payment_request_sessions.payment_id"), nullable=True, index=True
    )
    reconciled_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc), nullable=False
    )

    fields: Mapped[list["SwiftExtractionField"]] = relationship(
        "SwiftExtractionField", back_populates="batch", cascade="all, delete-orphan", order_by="SwiftExtractionField.id"
    )


class SwiftExtractionField(Base):
    """
    Individual MT103 Extracted Field.
    Tracks raw snippet, parsed value, user edits, confidence score, and mandatory status.
    Downstream services must strictly read from `final_value`.
    """
    __tablename__ = "swift_extraction_fields"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, index=True)
    batch_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("swift_extraction_batches.batch_id"), nullable=False, index=True
    )
    field_key: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    swift_field_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    field_label: Mapped[str] = mapped_column(String(100), nullable=False)
    raw_ocr_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    parsed_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    is_edited_by_user: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    edited_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    final_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_mandatory: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_empty: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc), nullable=False
    )

    batch: Mapped["SwiftExtractionBatch"] = relationship("SwiftExtractionBatch", back_populates="fields")


class OcrCorrectionsLog(Base):
    """
    Audit log of manual field edits performed on extracted SWIFT fields.
    Can be used for continuous learning and improving OCR post-processing dictionaries.
    """
    __tablename__ = "ocr_corrections_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, index=True)
    batch_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("swift_extraction_batches.batch_id"), nullable=False, index=True
    )
    field_key: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    original_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    corrected_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    corrected_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    corrected_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc), nullable=False
    )

