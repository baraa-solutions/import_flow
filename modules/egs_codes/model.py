"""SQLAlchemy model for Batch 1 optional EGS tool (PR-1E):
- egs_code_mappings

Strictly non-blocking: does not participate in any approval gatekeeper, file closure,
or critical notification workflow.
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
    JSON,
    String,
    Text,
    text,
)

from database.database import Base

EGS_TRACKING_STATUSES = (
    "SENT",
    "APPROVED",
    "REJECTED",
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class EgsCodeMapping(Base):
    """Optional, reusable EGS code mapping keyed by (import_company_id, supplier_id, supplier_item_code).

    Preserves `supplier_item_code` verbatim as it appears on the supplier invoice.
    `normalized_item_code` is used exclusively for non-blocking duplicate-format detection.
    """

    __tablename__ = "egs_code_mappings"
    __table_args__ = (
        CheckConstraint(
            "tracking_status IS NULL OR tracking_status IN ('SENT','APPROVED','REJECTED')",
            name="ck_egs_tracking_status",
        ),
        Index(
            "uq_egs_company_supplier_item",
            "import_company_id",
            "supplier_id",
            "supplier_item_code",
            unique=True,
            sqlite_where=text("is_active = 1"),
            postgresql_where=text("is_active = true"),
        ),
    )

    egs_mapping_id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    import_company_id = Column(
        Integer,
        ForeignKey("import_companies.company_id"),
        nullable=False,
        index=True,
    )
    supplier_id = Column(
        Integer,
        ForeignKey("suppliers.supplier_id"),
        nullable=False,
        index=True,
    )

    # Raw verbatim code from supplier invoice (never stripped or overwritten)
    supplier_item_code = Column(String(100), nullable=False)
    # Normalized form used ONLY for non-blocking duplicate-format detection
    normalized_item_code = Column(String(100), nullable=False, index=True)

    # Auto-assembled code: EG-{tax_no}-{country}*{reg_type}*{exporter_reg}_{item_code}
    # Left NULL if any required segment is missing (never guessed).
    generated_egs_code = Column(String(150), nullable=True)
    # Broker-edited / approved code reused for future shipments
    final_egs_code = Column(String(150), nullable=True)

    # The 10 exact EGS XLSX columns
    code_type = Column(String(20), nullable=True)
    item_code = Column(String(150), nullable=True)
    code_name = Column(String(300), nullable=True)
    code_name_2_ar = Column(String(300), nullable=True)
    description = Column(Text, nullable=True)
    description_ar = Column(Text, nullable=True)
    active_from = Column(Date, nullable=True)
    active_to = Column(Date, nullable=True)
    gpc_item_linked = Column(String(100), nullable=True)
    egs_related_code = Column(String(150), nullable=True)

    # Tracking-only metadata (never blocks shipment steps or closures)
    tracking_status = Column(String(20), nullable=True, index=True)
    last_import_file_id = Column(
        Integer,
        ForeignKey("import_files.import_file_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    validation_warnings_json = Column(JSON, nullable=True)

    version = Column(Integer, nullable=False, default=1, server_default=text("1"))
    is_active = Column(Boolean, nullable=False, default=True, server_default=text("1"), index=True)
    created_at = Column(DateTime, default=_utc_now, nullable=False)
    created_by = Column(String(100), nullable=True)
    updated_at = Column(DateTime, default=_utc_now, onupdate=_utc_now, nullable=False)
    updated_by = Column(String(100), nullable=True)
