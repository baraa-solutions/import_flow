"""SQLAlchemy models for DEC-EXT-06/07 Stage 1:
- import_supplier_documents
- import_supplier_document_versions (append-only)
- supplier_code_aliases
- supplier_material_codes
- item_uom_conversions
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    CHAR,
    JSON,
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
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import relationship

from database.database import Base

DOC_CATEGORIES = (
    "PROFORMA",
    "COMMERCIAL",
    "FINAL",
    "CREDIT_NOTE",
    "DEBIT_NOTE",
    "PACKING_LIST",
    "DELIVERY_NOTE",
    "OTHER",
)

LIFECYCLE_STATUSES = (
    "DRAFT",
    "ACTIVE",
    "SUPERSEDED",
    "ARCHIVED",
)

SOURCE_CHANNELS = (
    "MANUAL_UPLOAD",
    "SMART_EXTRACT",
    "EMAIL",
    "CARGOX",
    "LEGACY_BACKFILL",
)

REVIEW_STATUSES = (
    "PENDING",
    "NEEDS_REVIEW",
    "APPROVED",
    "REJECTED",
)

CODE_ROLES = (
    "ERP",
    "SUPPLIER",
    "CUSTOMS",
    "BUYER",
    "BARCODE",
    "LEGACY",
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _new_uid() -> str:
    return str(uuid.uuid4())


class ImportSupplierDocument(Base):
    """Canonical identity record for a supplier-issued import document."""

    __tablename__ = "import_supplier_documents"
    __table_args__ = (
        CheckConstraint(
            "doc_category IN ('PROFORMA','COMMERCIAL','FINAL','CREDIT_NOTE','DEBIT_NOTE','PACKING_LIST','DELIVERY_NOTE','OTHER')",
            name="ck_isd_doc_category",
        ),
        CheckConstraint(
            "lifecycle_status IN ('DRAFT','ACTIVE','SUPERSEDED','ARCHIVED')",
            name="ck_isd_lifecycle_status",
        ),
        Index("idx_isd_file_cat", "import_file_id", "doc_category"),
        Index("idx_isd_sup_num", "supplier_id", "external_doc_number"),
    )

    document_id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    document_uid = Column(String(64), nullable=False, unique=True, index=True, default=_new_uid)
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
    doc_category = Column(String(30), nullable=False)
    external_doc_number = Column(String(100), nullable=True, index=True)
    # Indexed nullable integer (avoids SQLite circular FK issues with import_supplier_document_versions).
    current_version_id = Column(Integer, nullable=True, index=True)
    lifecycle_status = Column(
        String(30),
        nullable=False,
        default="DRAFT",
        server_default=text("'DRAFT'"),
    )
    version = Column(Integer, nullable=False, default=1, server_default=text("1"))
    is_active = Column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("1"),
        index=True,
    )
    created_at = Column(DateTime, default=_utc_now, nullable=False)
    created_by = Column(String(100), nullable=True)
    updated_at = Column(DateTime, default=_utc_now, onupdate=_utc_now, nullable=False)
    updated_by = Column(String(100), nullable=True)

    versions = relationship(
        "ImportSupplierDocumentVersion",
        back_populates="document",
        cascade="save-update, merge",
        order_by="ImportSupplierDocumentVersion.version_no.asc()",
    )


class ImportSupplierDocumentVersion(Base):
    """Append-only immutable version row for an import_supplier_documents record."""

    __tablename__ = "import_supplier_document_versions"
    __table_args__ = (
        CheckConstraint(
            "source_channel IN ('MANUAL_UPLOAD','SMART_EXTRACT','EMAIL','CARGOX','LEGACY_BACKFILL')",
            name="ck_isdv_source_channel",
        ),
        CheckConstraint(
            "review_status IN ('PENDING','NEEDS_REVIEW','APPROVED','REJECTED')",
            name="ck_isdv_review_status",
        ),
        UniqueConstraint("document_id", "version_no", name="uq_isdv_document_version_no"),
        Index("idx_isdv_doc_ver", "document_id", "version_no"),
    )

    version_id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    document_id = Column(
        Integer,
        ForeignKey("import_supplier_documents.document_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version_no = Column(Integer, nullable=False)
    file_storage_path = Column(String(500), nullable=True)
    file_sha256 = Column(CHAR(64), nullable=True, index=True)
    source_channel = Column(String(30), nullable=False)
    mime_type = Column(String(100), nullable=True)
    page_count = Column(Integer, nullable=True)
    parser_name = Column(String(80), nullable=True)
    parser_version = Column(String(40), nullable=True)
    extraction_warnings_json = Column(JSON, nullable=True)
    requires_review = Column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("0"),
    )
    extraction_provenance_json = Column(JSON, nullable=True)
    supersedes_version_id = Column(
        Integer,
        ForeignKey("import_supplier_document_versions.version_id", ondelete="SET NULL"),
        nullable=True,
    )
    review_status = Column(
        String(30),
        nullable=False,
        default="PENDING",
        server_default=text("'PENDING'"),
    )
    created_at = Column(DateTime, default=_utc_now, nullable=False)
    created_by = Column(String(100), nullable=True)

    document = relationship("ImportSupplierDocument", back_populates="versions")


class SupplierCodeAlias(Base):
    """Alternative item/part code aliases scoped to a supplier and catalog mapping."""

    __tablename__ = "supplier_code_aliases"
    __table_args__ = (
        CheckConstraint(
            "code_role IN ('ERP','SUPPLIER','CUSTOMS','BUYER','BARCODE','LEGACY')",
            name="ck_sca_code_role",
        ),
        Index(
            "uq_supplier_code_aliases_active",
            "supplier_id",
            "normalized_alias_code",
            unique=True,
            sqlite_where=text("is_active = 1"),
            postgresql_where=text("is_active = true"),
        ),
    )

    alias_id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    catalog_id = Column(
        Integer,
        ForeignKey("item_supplier_catalog.catalog_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    supplier_id = Column(
        Integer,
        ForeignKey("suppliers.supplier_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    alias_code = Column(String(100), nullable=False)
    normalized_alias_code = Column(String(100), nullable=False, index=True)
    code_role = Column(String(30), nullable=False)
    version = Column(Integer, nullable=False, default=1, server_default=text("1"))
    is_active = Column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("1"),
        index=True,
    )
    created_at = Column(DateTime, default=_utc_now, nullable=False)
    created_by = Column(String(100), nullable=True)
    updated_at = Column(DateTime, default=_utc_now, onupdate=_utc_now, nullable=False)
    updated_by = Column(String(100), nullable=True)


class SupplierMaterialCode(Base):
    """Supplier-specific raw material / finish code reference kept separate from item SKUs."""

    __tablename__ = "supplier_material_codes"
    __table_args__ = (
        Index(
            "uq_supplier_material_codes_active",
            "supplier_id",
            "normalized_material_code",
            unique=True,
            sqlite_where=text("is_active = 1"),
            postgresql_where=text("is_active = true"),
        ),
    )

    material_code_id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    supplier_id = Column(
        Integer,
        ForeignKey("suppliers.supplier_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    material_code = Column(String(100), nullable=False)
    normalized_material_code = Column(String(100), nullable=False, index=True)
    material_name_en = Column(String(200), nullable=True)
    material_name_ar = Column(String(200), nullable=True)
    color_code = Column(String(50), nullable=True)
    finish_notes = Column(String(300), nullable=True)
    version = Column(Integer, nullable=False, default=1, server_default=text("1"))
    is_active = Column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("1"),
        index=True,
    )
    created_at = Column(DateTime, default=_utc_now, nullable=False)
    created_by = Column(String(100), nullable=True)
    updated_at = Column(DateTime, default=_utc_now, onupdate=_utc_now, nullable=False)
    updated_by = Column(String(100), nullable=True)


class ItemUomConversion(Base):
    """Verified unit-of-measure conversion factor scoped to an item and/or supplier."""

    __tablename__ = "item_uom_conversions"
    __table_args__ = (
        CheckConstraint("factor > 0", name="ck_iuc_factor_positive"),
    )

    conversion_id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    master_item_id = Column(
        Integer,
        ForeignKey("master_items.item_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    supplier_id = Column(
        Integer,
        ForeignKey("suppliers.supplier_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    from_uom_code = Column(String(30), nullable=False)
    to_uom_code = Column(String(30), nullable=False)
    factor = Column(Numeric(14, 6), nullable=False)
    source_note = Column(String(300), nullable=True)
    is_verified = Column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("0"),
    )
    effective_from = Column(Date, nullable=True)
    version = Column(Integer, nullable=False, default=1, server_default=text("1"))
    is_active = Column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("1"),
        index=True,
    )
    created_at = Column(DateTime, default=_utc_now, nullable=False)
    created_by = Column(String(100), nullable=True)
    updated_at = Column(DateTime, default=_utc_now, onupdate=_utc_now, nullable=False)
    updated_by = Column(String(100), nullable=True)
