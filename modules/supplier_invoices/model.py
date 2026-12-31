"""SQLAlchemy models for DEC-EXT-06/07 Stage 2 (PR-1B):
- supplier_invoices
- supplier_invoice_lines
- supplier_invoice_charges
- po_line_invoice_allocations
- supplier_invoice_swift_exceptions
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import relationship

from database.database import Base

INVOICE_ROLES = (
    "PROFORMA",
    "COMMERCIAL",
    "FINAL",
    "CREDIT_NOTE",
    "DEBIT_NOTE",
)

BALANCE_ELIGIBLE_ROLES = (
    "COMMERCIAL",
    "FINAL",
    "CREDIT_NOTE",
    "DEBIT_NOTE",
)

DATA_COMPLETENESS_VALUES = (
    "FULL_LINES",
    "LEGACY_HEADER_ONLY",
    "HEADER_DRAFT",
)

APPROVAL_STATUSES = (
    "DRAFT",
    "NEEDS_REVIEW",
    "APPROVED",
    "SUPERSEDED",
    "CANCELLED",
)

SHORTFALL_RESOLUTION_TYPES = (
    "REFUND",
    "SECOND_SHIPMENT",
)

LINE_KINDS = (
    "GOODS",
    "SAMPLE",
    "FREE_OF_CHARGE",
    "CHARGE",
    "DISCOUNT",
    "OTHER",
)

CHARGE_TYPES = (
    "FREIGHT",
    "INSURANCE",
    "PACKING",
    "HANDLING",
    "SURCHARGE",
    "FINANCING_FEE",
    "DISCOUNT",
    "ADVANCE_DEDUCTION",
    "OTHER",
)

ALLOCATION_STATUSES = (
    "PROPOSED",
    "CONFIRMED",
    "REVERSED",
)

PREFERENTIAL_STATUSES = (
    "PREFERENTIAL",
    "NON_PREFERENTIAL",
    "UNDETERMINED",
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class SupplierInvoice(Base):
    """Canonical relational supplier invoice header (replaces mutable JSON over time)."""

    __tablename__ = "supplier_invoices"
    __table_args__ = (
        CheckConstraint(
            "invoice_role IN ('PROFORMA','COMMERCIAL','FINAL','CREDIT_NOTE','DEBIT_NOTE')",
            name="ck_si_invoice_role",
        ),
        CheckConstraint(
            "data_completeness IN ('FULL_LINES','LEGACY_HEADER_ONLY','HEADER_DRAFT')",
            name="ck_si_data_completeness",
        ),
        CheckConstraint(
            "approval_status IN ('DRAFT','NEEDS_REVIEW','APPROVED','SUPERSEDED','CANCELLED')",
            name="ck_si_approval_status",
        ),
        CheckConstraint(
            "shortfall_resolution_type IS NULL OR shortfall_resolution_type IN ('REFUND','SECOND_SHIPMENT')",
            name="ck_si_shortfall_resolution_type",
        ),
        Index(
            "uq_supplier_invoice_active_number",
            "supplier_id",
            "invoice_role",
            "normalized_invoice_number",
            unique=True,
            sqlite_where=text("is_active = 1 AND approval_status NOT IN ('SUPERSEDED','CANCELLED')"),
            postgresql_where=text("is_active = true AND approval_status NOT IN ('SUPERSEDED','CANCELLED')"),
        ),
        Index("idx_sup_inv_ledger", "supplier_id", "invoice_role", "approval_status", "invoice_date"),
        Index("idx_sup_inv_import_file", "import_file_id", "invoice_role", "approval_status"),
    )

    invoice_id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    document_id = Column(
        Integer,
        ForeignKey("import_supplier_documents.document_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    source_version_id = Column(
        Integer,
        ForeignKey("import_supplier_document_versions.version_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    supplier_id = Column(
        Integer,
        ForeignKey("suppliers.supplier_id"),
        nullable=False,
        index=True,
    )
    beneficiary_supplier_id = Column(
        Integer,
        ForeignKey("suppliers.supplier_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    import_file_id = Column(
        Integer,
        ForeignKey("import_files.import_file_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    invoice_role = Column(String(20), nullable=False)
    invoice_number = Column(String(100), nullable=False)
    normalized_invoice_number = Column(String(100), nullable=False, index=True)
    revision_no = Column(Integer, nullable=False, default=1, server_default=text("1"))
    supersedes_invoice_id = Column(
        Integer,
        ForeignKey("supplier_invoices.invoice_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    parent_proforma_invoice_id = Column(
        Integer,
        ForeignKey("supplier_invoices.invoice_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    invoice_date = Column(Date, nullable=True)
    agreement_date = Column(Date, nullable=True)
    currency_code = Column(String(3), nullable=False)
    incoterm_code = Column(String(10), nullable=True)

    subtotal_goods_fx = Column(Numeric(14, 2), nullable=False, default=0, server_default=text("0"))
    total_charges_fx = Column(Numeric(14, 2), nullable=False, default=0, server_default=text("0"))
    total_discounts_fx = Column(Numeric(14, 2), nullable=False, default=0, server_default=text("0"))
    financing_markup_fx = Column(Numeric(14, 2), nullable=False, default=0, server_default=text("0"))
    advance_deducted_fx = Column(Numeric(20, 6), nullable=False, default=0, server_default=text("0"))
    printed_total_fx = Column(Numeric(14, 2), nullable=True)
    computed_total_fx = Column(Numeric(14, 2), nullable=False, default=0, server_default=text("0"))
    customs_total_fx = Column(Numeric(14, 2), nullable=True)

    data_completeness = Column(
        String(30),
        nullable=False,
        default="FULL_LINES",
        server_default=text("'FULL_LINES'"),
    )
    approval_status = Column(
        String(20),
        nullable=False,
        default="DRAFT",
        server_default=text("'DRAFT'"),
        index=True,
    )
    approved_at = Column(DateTime, nullable=True)
    approved_by = Column(String(100), nullable=True)
    acid_number_printed = Column(String(50), nullable=True)
    variance_reason_code = Column(String(50), nullable=True)
    variance_reason_notes = Column(Text, nullable=True)
    procurement_request_ref = Column(String(150), nullable=True)
    correspondence_attachment_path = Column(String(500), nullable=True)
    shortfall_resolution_type = Column(String(30), nullable=True)
    missing_doc_flag = Column(Boolean, nullable=False, default=False, server_default=text("0"))
    is_legacy_backfill = Column(Boolean, nullable=False, default=False, server_default=text("0"))

    version = Column(Integer, nullable=False, default=1, server_default=text("1"))
    is_active = Column(Boolean, nullable=False, default=True, server_default=text("1"), index=True)
    created_at = Column(DateTime, default=_utc_now, nullable=False)
    created_by = Column(String(100), nullable=True)
    updated_at = Column(DateTime, default=_utc_now, onupdate=_utc_now, nullable=False)
    updated_by = Column(String(100), nullable=True)

    lines = relationship(
        "SupplierInvoiceLine",
        back_populates="invoice",
        cascade="save-update, merge",
        order_by="SupplierInvoiceLine.line_no.asc()",
    )
    charges = relationship(
        "SupplierInvoiceCharge",
        back_populates="invoice",
        cascade="save-update, merge",
        order_by="SupplierInvoiceCharge.charge_id.asc()",
    )
    swift_exceptions = relationship(
        "SupplierInvoiceSwiftException",
        back_populates="invoice",
        cascade="save-update, merge",
        order_by="SupplierInvoiceSwiftException.exception_id.asc()",
    )


class SupplierInvoiceLine(Base):
    """Line item belonging to a supplier_invoices row (unique by (invoice_id, line_no), never item code)."""

    __tablename__ = "supplier_invoice_lines"
    __table_args__ = (
        CheckConstraint(
            "line_kind IN ('GOODS','SAMPLE','FREE_OF_CHARGE','CHARGE','DISCOUNT','OTHER')",
            name="ck_sil_line_kind",
        ),
        CheckConstraint(
            "preferential_status IS NULL OR preferential_status IN ('PREFERENTIAL','NON_PREFERENTIAL','UNDETERMINED')",
            name="ck_sil_preferential_status",
        ),
        CheckConstraint(
            "inspection_requirement IS NULL OR inspection_requirement IN ('REQUIRED','NOT_REQUIRED','UNDETERMINED')",
            name="ck_sil_inspection_requirement",
        ),
        UniqueConstraint("invoice_id", "line_no", name="uq_sil_invoice_line_no"),
    )

    invoice_line_id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    invoice_id = Column(
        Integer,
        ForeignKey("supplier_invoices.invoice_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    line_no = Column(Integer, nullable=False)
    line_kind = Column(String(30), nullable=False, default="GOODS", server_default=text("'GOODS'"))
    master_item_id = Column(
        Integer,
        ForeignKey("master_items.item_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    catalog_id = Column(
        Integer,
        ForeignKey("item_supplier_catalog.catalog_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    supplier_item_code_raw = Column(String(100), nullable=True)
    description_en = Column(Text, nullable=True)
    description_ar = Column(Text, nullable=True)
    hs_code = Column(String(30), nullable=True)
    origin_country_code = Column(String(10), nullable=True)
    is_preferential_origin = Column(Boolean, nullable=True)
    preferential_status = Column(String(20), nullable=True)
    preferential_agreement_code = Column(String(50), nullable=True)
    brand_name = Column(String(150), nullable=True)
    factory_name = Column(String(200), nullable=True)
    inspection_requirement = Column(String(30), nullable=True)  # REQUIRED / NOT_REQUIRED / UNDETERMINED
    inspection_reason = Column(Text, nullable=True)
    quantity = Column(Numeric(14, 4), nullable=False)
    uom_code = Column(String(30), nullable=False)
    unit_price_fx = Column(Numeric(14, 4), nullable=True)
    price_basis_uom_code = Column(String(30), nullable=True)
    line_total_fx = Column(Numeric(14, 2), nullable=True)
    customs_unit_price_fx = Column(Numeric(14, 4), nullable=True)
    is_free_of_charge = Column(Boolean, nullable=False, default=False, server_default=text("0"))
    color_label = Column(String(100), nullable=True)
    lot_number = Column(String(100), nullable=True)
    dye_lot_number = Column(String(100), nullable=True)
    source_page = Column(Integer, nullable=True)
    source_cell_ref = Column(String(50), nullable=True)

    created_at = Column(DateTime, default=_utc_now, nullable=False)
    created_by = Column(String(100), nullable=True)
    updated_at = Column(DateTime, default=_utc_now, onupdate=_utc_now, nullable=False)
    updated_by = Column(String(100), nullable=True)

    invoice = relationship("SupplierInvoice", back_populates="lines")


class SupplierInvoiceCharge(Base):
    """Explicit invoice charge / discount / freight / insurance line (supports CIF & DDP split checks)."""

    __tablename__ = "supplier_invoice_charges"
    __table_args__ = (
        CheckConstraint(
            "charge_type IN ('FREIGHT','INSURANCE','PACKING','HANDLING','SURCHARGE','FINANCING_FEE','DISCOUNT','ADVANCE_DEDUCTION','OTHER')",
            name="ck_sic_charge_type",
        ),
    )

    charge_id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    invoice_id = Column(
        Integer,
        ForeignKey("supplier_invoices.invoice_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    charge_type = Column(String(30), nullable=False)
    description = Column(String(300), nullable=True)
    amount_fx = Column(Numeric(14, 2), nullable=False)
    is_included_in_goods_value = Column(Boolean, nullable=False, default=False, server_default=text("0"))
    affects_customs_base = Column(Boolean, nullable=False, default=True, server_default=text("1"))
    allocation_method = Column(String(30), nullable=True)
    notes = Column(Text, nullable=True)

    created_at = Column(DateTime, default=_utc_now, nullable=False)
    created_by = Column(String(100), nullable=True)
    updated_at = Column(DateTime, default=_utc_now, onupdate=_utc_now, nullable=False)
    updated_by = Column(String(100), nullable=True)

    invoice = relationship("SupplierInvoice", back_populates="charges")


class PoLineInvoiceAllocation(Base):
    """Many-to-many quantity/value allocation between po_line_items.item_id and supplier_invoice_lines."""

    __tablename__ = "po_line_invoice_allocations"
    __table_args__ = (
        CheckConstraint("allocated_qty > 0", name="ck_plia_allocated_qty_positive"),
        CheckConstraint("conversion_factor_to_po_uom > 0", name="ck_plia_conv_factor_positive"),
        CheckConstraint(
            "allocation_status IN ('PROPOSED','CONFIRMED','REVERSED')",
            name="ck_plia_allocation_status",
        ),
        UniqueConstraint("po_line_item_id", "invoice_line_id", name="uq_plia_po_line_invoice_line"),
    )

    allocation_id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    po_id = Column(
        Integer,
        ForeignKey("purchase_orders.po_id"),
        nullable=False,
        index=True,
    )
    po_line_item_id = Column(
        Integer,
        ForeignKey("po_line_items.item_id"),
        nullable=False,
        index=True,
    )
    invoice_line_id = Column(
        Integer,
        ForeignKey("supplier_invoice_lines.invoice_line_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    allocated_qty = Column(Numeric(14, 4), nullable=False)
    allocated_uom_code = Column(String(30), nullable=False)
    conversion_factor_to_po_uom = Column(Numeric(14, 6), nullable=False, default=1, server_default=text("1"))
    allocated_amount_fx = Column(Numeric(14, 2), nullable=True)
    allocation_status = Column(
        String(20),
        nullable=False,
        default="PROPOSED",
        server_default=text("'PROPOSED'"),
    )

    created_at = Column(DateTime, default=_utc_now, nullable=False)
    created_by = Column(String(100), nullable=True)
    updated_at = Column(DateTime, default=_utc_now, onupdate=_utc_now, nullable=False)
    updated_by = Column(String(100), nullable=True)


class SupplierInvoiceSwiftException(Base):
    """Executive override authorizing approval of an invoice exceeding linked SWIFT transfers.

    Segregation of Duties is enforced at DB level (`approved_by <> invoice_created_by`).
    Recording an exception NEVER clears or silences the persistent mismatch alert.
    """

    __tablename__ = "supplier_invoice_swift_exceptions"
    __table_args__ = (
        CheckConstraint("approved_by <> invoice_created_by", name="ck_sise_sod_approver_not_creator"),
    )

    exception_id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    invoice_id = Column(
        Integer,
        ForeignKey("supplier_invoices.invoice_id"),
        nullable=False,
        index=True,
    )
    import_file_id = Column(
        Integer,
        ForeignKey("import_files.import_file_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    invoice_amount_fx = Column(Numeric(14, 2), nullable=False)
    swift_amount_fx = Column(Numeric(14, 2), nullable=False)
    difference_fx = Column(Numeric(14, 2), nullable=False)
    currency_code = Column(String(3), nullable=False)
    reason = Column(Text, nullable=False)
    attachment_path = Column(String(500), nullable=False)
    invoice_created_by = Column(String(100), nullable=False)
    approved_by = Column(String(100), nullable=False)
    approved_at = Column(DateTime, default=_utc_now, nullable=False)
    alert_notification_id = Column(
        Integer,
        ForeignKey("system_notifications.notification_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    is_active = Column(Boolean, nullable=False, default=True, server_default=text("1"), index=True)

    created_at = Column(DateTime, default=_utc_now, nullable=False)
    created_by = Column(String(100), nullable=True)
    updated_at = Column(DateTime, default=_utc_now, onupdate=_utc_now, nullable=False)
    updated_by = Column(String(100), nullable=True)

    invoice = relationship("SupplierInvoice", back_populates="swift_exceptions")
