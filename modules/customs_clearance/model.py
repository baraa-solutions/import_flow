from datetime import datetime, timezone
from decimal import Decimal
from sqlalchemy import (
    CheckConstraint,
    Column,
    Index,
    Integer,
    String,
    Boolean,
    DateTime,
    ForeignKey,
    Float,
    JSON,
    Numeric,
    Text,
    text,
)
from sqlalchemy.orm import relationship
from database.database import Base

# Referenced models for SQLAlchemy registry
from modules.import_files.model import ImportFile
from modules.external_service_providers.model import ExternalServiceProvider

class CustomsClearanceRecord(Base):
    """
    Phase 7 Customs Clearance & Inspection Model (BP-029 to BP-032)
    Tracks field customs inspection, channel routing (Green/Red),
    duty payment request breakdown, payment receipt details, and final release permit.
    """
    __tablename__ = "customs_clearance_records"
    __table_args__ = (
        CheckConstraint(
            "exemption_resolution_status IS NULL OR exemption_resolution_status IN ('APPLIED','NOT_APPLIED','PARTIAL')",
            name="ck_ccr_exemption_resolution_status",
        ),
    )

    customs_clearance_id = Column(Integer, primary_key=True, index=True)
    clearance_code = Column(String(50), unique=True, index=True, nullable=False)

    import_file_id = Column(Integer, ForeignKey("import_files.import_file_id"), nullable=False)
    declaration_46_no = Column(String(100), nullable=True, index=True)
    declaration_46_date = Column(DateTime, nullable=True)
    tariff_coding_date = Column(DateTime, nullable=True)  # تاريخ ربط الضرائب والتكويد
    bank_link_accepted_date = Column(DateTime, nullable=True)  # تاريخ قبول التكويد على نافذة وربط البنك
    bank_link_message_source = Column(String(100), nullable=True)  # مصدر رسالة التأكيد (NAFEZA_MTS / NAFEZA_MOCK)
    bank_link_external_ref = Column(String(150), nullable=True, index=True)  # المرجع الخارجي للرسالة (Idempotency)
    customs_procedures_unlocked = Column(Boolean, default=False, server_default="0", nullable=False)
    customs_procedures_unlocked_at = Column(DateTime, nullable=True)
    mts_certificate_number = Column(String(100), nullable=True)
    customs_tariff_items_count = Column(Integer, default=1)
    customs_office_name = Column(String(200), nullable=True)

    # BP-027 / CS-01: Customs Broker Assignment & Electronic Authorization
    broker_id = Column(Integer, ForeignKey("external_service_providers.provider_id"), nullable=True)
    broker_name = Column(String(255), nullable=True)
    delegation_number = Column(String(100), nullable=True, index=True)
    delegation_date = Column(DateTime, nullable=True)
    delegation_status = Column(String(50), default="Authorized", nullable=False) # Authorized, Pending, Revoked
    authorization_notes = Column(Text, nullable=True)
    mandate_letter_code = Column(String(100), nullable=True)

    # BP-029 Field Inspection & Channel (CL-01)
    channel_type = Column(String(30), nullable=True) # Red Channel, Green Channel, Yellow Channel
    inspection_date = Column(DateTime, nullable=True)
    inspection_type = Column(String(50), nullable=True)
    inspection_yard = Column(String(150), nullable=True)
    inspector_name = Column(String(150), nullable=True)
    inspection_result = Column(String(50), nullable=True)
    is_sample_drawn = Column(Boolean, default=True, nullable=False)
    sampling_date = Column(DateTime, nullable=True)
    sampling_record_no = Column(String(100), nullable=True)
    sampled_regulatory_bodies = Column(JSON, default=list, nullable=False)
    goeic_certificate_no = Column(String(100), nullable=True)
    regulatory_bodies = Column(JSON, default=list, nullable=False) # ["GOEIC", "Food Safety Authority", "NTRA"]
    sample_test_status = Column(String(50), default="Samples Under Testing") # Pending, Samples Under Testing, Approved, Rejected
    inspection_notes = Column(Text, nullable=True)

    # BP-030 & CL-02 Duty Payment Breakdown & Nafeza Assessment
    cif_base_amount = Column(Numeric(20, 6), default=Decimal("0"))
    # EPIC-CUST-VAL: Customs Valuation Uplift & Commercial vs Assessed Customs CIF
    commercial_cif_base_amount = Column(Numeric(20, 6), default=Decimal("0"), nullable=True)
    customs_assessed_cif_egp = Column(Numeric(20, 6), default=Decimal("0"), nullable=True)
    customs_assessed_cif_usd = Column(Numeric(20, 6), default=Decimal("0"), nullable=True)
    is_valuation_uplifted = Column(Boolean, default=False, nullable=False)
    valuation_uplift_amount_egp = Column(Numeric(20, 6), default=Decimal("0"), nullable=True)
    valuation_uplift_reason = Column(Text, nullable=True)
    customs_exchange_rate = Column(Numeric(20, 8), nullable=True)
    import_duty_amount = Column(Numeric(20, 6), default=Decimal("0"))
    vat_amount = Column(Numeric(20, 6), default=Decimal("0"))
    schedule_tax_amount = Column(Numeric(20, 6), default=Decimal("0"))
    development_fee_amount = Column(Numeric(20, 6), default=Decimal("0"))
    customs_service_fees = Column(Numeric(20, 6), default=Decimal("0"))
    wht_amount = Column(Numeric(20, 6), default=Decimal("0"))
    lab_service_fees = Column(Numeric(20, 6), default=Decimal("0"))
    total_duty_payable = Column(Numeric(20, 6), default=Decimal("0"))

    # Variance & Final Customs Duty Ledger for Landed Cost
    estimated_duty_total = Column(Numeric(20, 6), default=Decimal("0"))
    actual_duty_total = Column(Numeric(20, 6), default=Decimal("0"))
    # Backend-controlled duty value source: NAFEZA_ACTUAL | ENGINE_ESTIMATE | LOCAL_ESTIMATE
    actual_duty_source = Column(String(32), nullable=True)
    duty_variance_amount = Column(Numeric(20, 6), default=Decimal("0"))
    duty_variance_percentage = Column(Numeric(20, 8), default=Decimal("0"))
    duty_variance_reason = Column(Text, nullable=True)
    nafeza_claim_number = Column(String(100), nullable=True, index=True)
    nafeza_claim_date = Column(DateTime, nullable=True)
    assessment_status = Column(String(50), default="Assessed") # Assessed, Verified, Discrepancy
    nafeza_assessment_json = Column(JSON, default=dict, nullable=True)

    # Revised Estimate (التقدير المحدّث للرسوم الجمركية قبل/عند قيد الإقرار 46)
    revised_exchange_rate = Column(Numeric(20, 8), nullable=True)
    revised_freight_egp = Column(Numeric(20, 6), nullable=True)
    revised_insurance_egp = Column(Numeric(20, 6), nullable=True)
    revised_unloading_egp = Column(Numeric(20, 6), nullable=True)
    revised_duty_rate = Column(Numeric(20, 8), nullable=True)
    revised_extra_fees_egp = Column(Numeric(20, 6), nullable=True)
    revised_cif_egp = Column(Numeric(20, 6), nullable=True)
    revised_import_duty_egp = Column(Numeric(20, 6), nullable=True)
    revised_vat_egp = Column(Numeric(20, 6), nullable=True)
    revised_total_duties_egp = Column(Numeric(20, 6), nullable=True)
    revised_has_exemption = Column(Boolean, nullable=True)
    revised_estimate_date = Column(DateTime, nullable=True)
    revised_estimate_by = Column(String(100), nullable=True)
    revised_estimate_notes = Column(Text, nullable=True)

    # Port & Delivery Order Tracking (CS-02)
    port_arrival_date = Column(DateTime, nullable=True)
    delivery_order_number = Column(String(100), nullable=True, index=True)
    delivery_order_date = Column(DateTime, nullable=True)
    delivery_order_expiry = Column(DateTime, nullable=True)
    free_days_allowed = Column(Integer, default=14)
    shipping_agent_id = Column(Integer, ForeignKey("external_service_providers.provider_id"), nullable=True)
    shipping_agent_name = Column(String(255), nullable=True)
    delivery_order_fees = Column(Numeric(20, 6), default=Decimal("0"))
    delivery_order_currency = Column(String(10), default="EGP")
    delivery_order_payment_ref = Column(String(100), nullable=True)
    delivery_order_paid_at = Column(DateTime, nullable=True)
    delivery_order_status = Column(String(50), default="Pending") # Pending, Paid & Received, Expired
    delivery_order_file_url = Column(String(500), nullable=True)
    delivery_order_notes = Column(Text, nullable=True)
    port_gate_out_date = Column(DateTime, nullable=True)

    # BP-031 & CL-03 Duty Payment Recording (سداد الرسوم الجمركية)
    payment_status = Column(String(30), default="Unpaid") # Unpaid, Payment Requested, Paid & Verified
    duty_payment_requested_date = Column(DateTime, nullable=True)  # تاريخ طلب سداد المطالبة
    bank_receipt_no = Column(String(100), nullable=True)
    paying_bank_name = Column(String(200), nullable=True)
    payment_date = Column(DateTime, nullable=True)
    payment_notes = Column(Text, nullable=True)
    sadad_number = Column(String(100), nullable=True, index=True)
    payment_method = Column(String(50), default="SADAD_EFINANCE", nullable=True)  # PAYMENT_METHOD code
    duty_paid_amount = Column(Numeric(20, 6), default=Decimal("0"))
    receipt_file_url = Column(String(500), nullable=True)

    # BP-032 & CL-04 Complete Customs Release (إذن الإفراج النهائي)
    release_permit_no = Column(String(100), nullable=True, index=True)
    release_date = Column(DateTime, nullable=True)
    release_officer_name = Column(String(255), nullable=True)
    release_type = Column(String(100), default="FINAL_GREEN", nullable=True)  # RELEASE_TYPE code
    release_document_url = Column(String(500), nullable=True)
    gate_pass_number = Column(String(100), nullable=True)
    demurrage_storage_fees = Column(Numeric(20, 6), default=Decimal("0"))
    dispatch_authorized = Column(Boolean, default=False)
    dispatch_date = Column(DateTime, nullable=True)
    transport_instructions = Column(Text, nullable=True)

    # LOG-BOND-003: Under-Bond Clearance & Laboratory Quarantine Lock
    is_under_bond_release = Column(Boolean, default=False, nullable=False)
    bond_guarantee_ref = Column(String(100), nullable=True)  # رقم التعهد / الضمان البنكي أو الجمركي
    quarantine_lock = Column(Boolean, default=False, nullable=False)  # حظر الصرف والتشغيل بالمخزن
    lab_test_result = Column(String(50), default="None", nullable=False)  # None, Pending, Conforming, Non-Conforming
    lab_certificate_number = Column(String(100), nullable=True)
    quarantine_lifted_date = Column(DateTime, nullable=True)
    quarantine_lifted_by = Column(String(100), nullable=True)

    # CL-05: Clearance Fees & Port Invoices Aggregates
    total_clearance_expenses_egp = Column(Numeric(20, 6), default=Decimal("0"))
    total_port_expenses_egp = Column(Numeric(20, 6), default=Decimal("0"))
    total_handling_expenses_egp = Column(Numeric(20, 6), default=Decimal("0"))
    clearance_invoices_count = Column(Integer, default=0)

    # Batch 4B: Declaration immutability lock & final Nafeza claim exemption resolution
    is_declaration_locked = Column(Boolean, default=False, server_default=text("0"), nullable=False)
    declaration_locked_at = Column(DateTime, nullable=True)
    declaration_locked_by = Column(String(100), nullable=True)
    exemption_resolution_status = Column(String(25), nullable=True)
    exemption_not_applied_reason = Column(Text, nullable=True)
    exemption_difference_egp = Column(Numeric(14, 2), nullable=True)
    exemption_resolution_task_id = Column(
        Integer,
        ForeignKey("smart_tasks.task_id", ondelete="SET NULL", name="fk_ccr_exemption_resolution_task_id"),
        nullable=True,
    )

    # Status & Audit
    status = Column(String(50), default="Inspection In Progress", index=True) # Inspection In Progress, Duty Requested, Duty Paid, Final Release Granted, Under Bond Released

    owner = Column(String(100), default="Kamal", nullable=False)
    notes = Column(Text, nullable=True)

    is_active = Column(Boolean, default=True, index=True)
    version = Column(Integer, nullable=False, default=1, server_default=text("1"))
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    created_by = Column(String(100), default="System")
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))
    updated_by = Column(String(100), default="System")

    # Relationships
    import_file = relationship("ImportFile", backref="customs_clearance_records")
    broker = relationship("ExternalServiceProvider", foreign_keys=[broker_id])
    shipping_agent = relationship("ExternalServiceProvider", foreign_keys=[shipping_agent_id])
    clearance_invoices = relationship("ClearanceExpenseInvoice", back_populates="customs_clearance_record", cascade="all, delete-orphan")


class ClearanceExpenseInvoice(Base):
    """
    CL-05: Clearance Fees & Port Invoices Model (تسجيل فواتير المخلص ومصاريف العتالة ونولون الميناء)
    Tracks individual invoices and expense receipts issued by customs brokers, port terminals,
    stevedoring companies, and laboratories to feed the Egyptian Landed Cost Engine.
    """
    __tablename__ = "clearance_expense_invoices"

    invoice_id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    invoice_code = Column(String(50), unique=True, index=True, nullable=False)

    import_file_id = Column(Integer, ForeignKey("import_files.import_file_id"), nullable=False, index=True)
    customs_clearance_id = Column(Integer, ForeignKey("customs_clearance_records.customs_clearance_id"), nullable=True, index=True)

    invoice_number = Column(String(100), nullable=False)
    invoice_date = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))

    provider_id = Column(Integer, ForeignKey("external_service_providers.provider_id"), nullable=True)
    provider_name = Column(String(255), nullable=False)

    expense_category = Column(String(100), nullable=False)
    currency = Column(String(10), default="EGP", nullable=False)
    amount_fx = Column(Numeric(20, 6), default=Decimal("0"))
    exchange_rate = Column(Numeric(20, 8), default=Decimal("1"))
    amount_egp = Column(Numeric(20, 6), nullable=False, default=Decimal("0"))

    vat_included = Column(Boolean, default=False)
    vat_amount = Column(Numeric(20, 6), default=Decimal("0"))
    wht_subject = Column(Boolean, nullable=True)
    wht_deducted = Column(Boolean, default=False)
    wht_amount = Column(Numeric(20, 6), default=Decimal("0"))
    net_payable_egp = Column(Numeric(20, 6), nullable=False, default=Decimal("0"))

    payment_status = Column(String(50), default="Unpaid") # Unpaid, Partially Paid, Paid
    payment_ref = Column(String(100), nullable=True)
    document_url = Column(String(500), nullable=True)
    allocation_rule = Column(String(50), default="Equal") # Value-Based, Weight-Based, Volume-Based, Equal
    notes = Column(Text, nullable=True)

    is_verified = Column(Boolean, default=True)
    is_active = Column(Boolean, default=True, index=True)
    version = Column(Integer, nullable=False, default=1, server_default=text("1"))
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    created_by = Column(String(100), default="System")
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))
    updated_by = Column(String(100), default="System")

    # Relationships
    import_file = relationship("ImportFile", backref="clearance_expense_invoices")
    customs_clearance_record = relationship("CustomsClearanceRecord", back_populates="clearance_invoices")
    provider = relationship("ExternalServiceProvider", foreign_keys=[provider_id])


class ClearanceFollowupLog(Base):
    """
    Field tracking log of customs clearance operations (5 follow-ups)
    with customs inspection, valuation, and regulatory authorities.
    """
    __tablename__ = "clearance_followup_logs"

    log_id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    customs_clearance_id = Column(Integer, ForeignKey("customs_clearance_records.customs_clearance_id"), nullable=False, index=True)
    import_file_id = Column(Integer, ForeignKey("import_files.import_file_id"), nullable=False, index=True)

    followup_seq = Column(Integer, nullable=False, default=1)  # 1 to 5
    followup_date = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    authority_type = Column(String(100), nullable=False)  # e.g. "Customs Valuation", "Inspection Yard", "GOEIC"
    official_contact = Column(String(150), nullable=True)
    status_summary = Column(String(255), nullable=False)
    action_required = Column(Text, nullable=True)
    next_visit_date = Column(DateTime, nullable=True)

    is_completed = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    created_by = Column(String(100), nullable=True)

    # Relationships
    clearance_record = relationship("CustomsClearanceRecord", backref="followup_logs")
    import_file = relationship("ImportFile", backref="clearance_followup_logs")


class CustomsDeclarationAdjustment(Base):
    """
    Batch 4B + FIX-03 (OWN-03): Post-lock immutable adjustment entries for locked customs declarations.
    Requires dual approval (Step 1: FINANCE_MANAGER / ADMIN / OPERATIONS_MANAGER;
    Step 2: GENERAL_MANAGER only) with strict DB-level triple SoD on users.user_id and legacy usernames.
    """

    __tablename__ = "customs_declaration_adjustments"
    __table_args__ = (
        CheckConstraint(
            "adjustment_type IN ('DUTY_DIFFERENCE','VALUATION','EXEMPTION_REVERSAL','OTHER')",
            name="ck_cda_adjustment_type",
        ),
        CheckConstraint(
            "status IN ('PENDING_APPROVAL','FINANCE_APPROVED','APPROVED','REJECTED')",
            name="ck_cda_status",
        ),
        CheckConstraint(
            "finance_approved_by IS NULL OR LOWER(finance_approved_by) <> LOWER(created_by)",
            name="ck_cda_sod_finance_not_creator",
        ),
        CheckConstraint(
            "gm_approved_by IS NULL OR LOWER(gm_approved_by) <> LOWER(created_by)",
            name="ck_cda_sod_gm_not_creator",
        ),
        CheckConstraint(
            "finance_approved_by IS NULL OR gm_approved_by IS NULL OR LOWER(finance_approved_by) <> LOWER(gm_approved_by)",
            name="ck_cda_sod_gm_not_finance",
        ),
        CheckConstraint(
            "finance_approved_by_user_id IS NULL OR created_by_user_id IS NULL OR finance_approved_by_user_id <> created_by_user_id",
            name="ck_cda_sod_uid_finance_not_creator",
        ),
        CheckConstraint(
            "gm_approved_by_user_id IS NULL OR created_by_user_id IS NULL OR gm_approved_by_user_id <> created_by_user_id",
            name="ck_cda_sod_uid_gm_not_creator",
        ),
        CheckConstraint(
            "finance_approved_by_user_id IS NULL OR gm_approved_by_user_id IS NULL OR gm_approved_by_user_id <> finance_approved_by_user_id",
            name="ck_cda_sod_uid_gm_not_finance",
        ),
        CheckConstraint(
            "finance_approved_by_role_code IS NULL OR finance_approved_by_role_code IN ('FINANCE_MANAGER', 'ADMIN', 'OPERATIONS_MANAGER')",
            name="ck_cda_finance_role_allowed",
        ),
        CheckConstraint(
            "gm_approved_by_role_code IS NULL OR gm_approved_by_role_code = 'GENERAL_MANAGER'",
            name="ck_cda_gm_role_allowed",
        ),
        Index("ix_cda_created_by_user_id", "created_by_user_id"),
        Index("ix_cda_finance_approved_by_user_id", "finance_approved_by_user_id"),
        Index("ix_cda_gm_approved_by_user_id", "gm_approved_by_user_id"),
        Index("ix_cda_rejected_by_user_id", "rejected_by_user_id"),
    )

    adjustment_id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    adjustment_code = Column(String(50), unique=True, index=True, nullable=False)
    customs_clearance_id = Column(
        Integer,
        ForeignKey("customs_clearance_records.customs_clearance_id", name="fk_cda_customs_clearance_id"),
        nullable=False,
        index=True,
    )
    import_file_id = Column(
        Integer,
        ForeignKey("import_files.import_file_id", name="fk_cda_import_file_id"),
        nullable=False,
        index=True,
    )
    adjustment_type = Column(String(30), nullable=False)
    amount_delta_egp = Column(Numeric(14, 2), nullable=False)
    reason = Column(Text, nullable=False)
    supporting_document_ref = Column(String(255), nullable=True)

    created_by = Column(String(100), nullable=False)
    created_by_user_id = Column(
        Integer,
        ForeignKey("users.user_id", name="fk_cda_created_by_user_id", ondelete="SET NULL"),
        nullable=True,
    )
    created_by_role_code = Column(String(50), nullable=True)
    finance_approved_by = Column(String(100), nullable=True)
    finance_approved_by_user_id = Column(
        Integer,
        ForeignKey("users.user_id", name="fk_cda_finance_approved_by_user_id", ondelete="SET NULL"),
        nullable=True,
    )
    finance_approved_by_role_code = Column(String(50), nullable=True)
    finance_approved_at = Column(DateTime, nullable=True)
    gm_approved_by = Column(String(100), nullable=True)
    gm_approved_by_user_id = Column(
        Integer,
        ForeignKey("users.user_id", name="fk_cda_gm_approved_by_user_id", ondelete="SET NULL"),
        nullable=True,
    )
    gm_approved_by_role_code = Column(String(50), nullable=True)
    gm_approved_at = Column(DateTime, nullable=True)
    rejected_by = Column(String(100), nullable=True)
    rejected_by_user_id = Column(
        Integer,
        ForeignKey("users.user_id", name="fk_cda_rejected_by_user_id", ondelete="SET NULL"),
        nullable=True,
    )
    rejected_by_role_code = Column(String(50), nullable=True)
    rejected_at = Column(DateTime, nullable=True)
    rejection_reason = Column(Text, nullable=True)
    status = Column(
        String(25),
        default="PENDING_APPROVAL",
        server_default="PENDING_APPROVAL",
        nullable=False,
        index=True,
    )

    is_active = Column(Boolean, default=True, server_default=text("1"), nullable=False, index=True)
    version = Column(Integer, nullable=False, default=1, server_default=text("1"))
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_by = Column(String(100), nullable=True)
    updated_by_user_id = Column(
        Integer,
        ForeignKey("users.user_id", name="fk_cda_updated_by_user_id", ondelete="SET NULL"),
        nullable=True,
    )

    # Relationships
    clearance_record = relationship("CustomsClearanceRecord", backref="declaration_adjustments")
    import_file = relationship("ImportFile", backref="customs_declaration_adjustments")
