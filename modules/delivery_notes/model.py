"""SQLAlchemy models for DEC-EXT-06/07 Stage 4 (PR-1D):
- delivery_notes
- delivery_note_lines

Additive only: legacy JSON columns `import_files.invoices_data` and
`import_files.packing_lists_data` remain untouched.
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

DELIVERY_NOTE_STATUSES = (
    "DRAFT",
    "CONFIRMED",
    "SUPERSEDED",
    "CANCELLED",
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class DeliveryNote(Base):
    """Canonical relational delivery note header (DEC-EXT-06/07 Stage 4).

    Links optionally to source document identity/version, supplier, and import file.
    Does not duplicate financial invoice totals.
    """

    __tablename__ = "delivery_notes"
    __table_args__ = (
        CheckConstraint(
            "status IN ('DRAFT','CONFIRMED','SUPERSEDED','CANCELLED')",
            name="ck_dn_status",
        ),
        Index("idx_dn_import_file_status", "import_file_id", "status"),
        Index("idx_dn_supplier_number", "supplier_id", "dn_number"),
    )

    delivery_note_id = Column(Integer, primary_key=True, autoincrement=True, index=True)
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

    dn_number = Column(String(100), nullable=True, index=True)
    dn_date = Column(Date, nullable=True)
    received_at_location = Column(String(200), nullable=True)
    status = Column(
        String(20),
        nullable=False,
        default="DRAFT",
        server_default=text("'DRAFT'"),
        index=True,
    )
    notes = Column(Text, nullable=True)

    version = Column(Integer, nullable=False, default=1, server_default=text("1"))
    is_active = Column(Boolean, nullable=False, default=True, server_default=text("1"), index=True)
    created_at = Column(DateTime, default=_utc_now, nullable=False)
    created_by = Column(String(100), nullable=True)
    updated_at = Column(DateTime, default=_utc_now, onupdate=_utc_now, nullable=False)
    updated_by = Column(String(100), nullable=True)

    lines = relationship(
        "DeliveryNoteLine",
        back_populates="delivery_note",
        cascade="save-update, merge",
        order_by="DeliveryNoteLine.line_no.asc()",
    )


class DeliveryNoteLine(Base):
    """Line item belonging to a delivery note (DEC-EXT-06/07 Stage 4).

    References optional invoice line, PO line item, and handling unit without
    duplicating financial amounts. Keeps `lot_number` and `dye_lot_number`
    strictly separate.
    """

    __tablename__ = "delivery_note_lines"
    __table_args__ = (
        CheckConstraint("line_no > 0", name="ck_dnl_line_no_pos"),
        CheckConstraint("delivered_qty > 0", name="ck_dnl_delivered_qty_pos"),
        UniqueConstraint("delivery_note_id", "line_no", name="uq_dnl_delivery_note_line_no"),
    )

    dn_line_id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    delivery_note_id = Column(
        Integer,
        ForeignKey("delivery_notes.delivery_note_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    line_no = Column(Integer, nullable=False)
    invoice_line_id = Column(
        Integer,
        ForeignKey("supplier_invoice_lines.invoice_line_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    po_line_item_id = Column(
        Integer,
        ForeignKey("po_line_items.item_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    handling_unit_id = Column(
        Integer,
        ForeignKey("handling_units.handling_unit_id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )

    delivered_qty = Column(Numeric(14, 4), nullable=False)
    uom_code = Column(String(30), nullable=False)
    lot_number = Column(String(100), nullable=True)
    dye_lot_number = Column(String(100), nullable=True)
    notes = Column(Text, nullable=True)

    created_at = Column(DateTime, default=_utc_now, nullable=False)
    created_by = Column(String(100), nullable=True)
    updated_at = Column(DateTime, default=_utc_now, onupdate=_utc_now, nullable=False)
    updated_by = Column(String(100), nullable=True)

    delivery_note = relationship("DeliveryNote", back_populates="lines")
