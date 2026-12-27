"""SQLAlchemy models for DEC-EXT-06/07 Stage 3 (PR-1C):
- packing_lists
- handling_units
- handling_unit_contents
- packing_lot_records

Additive only: existing compatibility tables `packing_list_items` and
`packing_list_item_variants` remain untouched.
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

PACKING_LIST_STATUSES = (
    "DRAFT",
    "CONFIRMED",
    "SUPERSEDED",
    "CANCELLED",
)

HANDLING_UNIT_TYPES = (
    "PALLET",
    "CARTON",
    "CRATE",
    "BAG",
    "DRUM",
    "BUNDLE",
    "ROLL",
    "OTHER",
)

LINKAGE_EVIDENCE_TYPES = (
    "UNLINKED_NO_EVIDENCE",
    "PRINTED_ON_LABEL",
    "PACKING_LIST_ROW",
    "BARCODE_SCAN",
    "SUPPLIER_CONFIRMATION",
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class PackingList(Base):
    """Canonical relational packing list header (DEC-EXT-06/07 Stage 3).

    Separates document-declared totals from unit-computed aggregates.
    `computed_package_count` counts active top-level handling units
    (`is_active = True AND parent_unit_id IS NULL`).
    """

    __tablename__ = "packing_lists"
    __table_args__ = (
        CheckConstraint(
            "declared_package_count IS NULL OR declared_package_count >= 0",
            name="ck_pl_declared_pkg_count_non_neg",
        ),
        CheckConstraint(
            "computed_package_count >= 0",
            name="ck_pl_computed_pkg_count_non_neg",
        ),
        CheckConstraint(
            "declared_gross_weight_kg IS NULL OR declared_gross_weight_kg >= 0",
            name="ck_pl_declared_gross_wt_non_neg",
        ),
        CheckConstraint(
            "computed_gross_weight_kg >= 0",
            name="ck_pl_computed_gross_wt_non_neg",
        ),
        CheckConstraint(
            "declared_net_weight_kg IS NULL OR declared_net_weight_kg >= 0",
            name="ck_pl_declared_net_wt_non_neg",
        ),
        CheckConstraint(
            "computed_net_weight_kg >= 0",
            name="ck_pl_computed_net_wt_non_neg",
        ),
        CheckConstraint(
            "declared_parcel_volume_cbm IS NULL OR declared_parcel_volume_cbm >= 0",
            name="ck_pl_declared_parcel_vol_non_neg",
        ),
        CheckConstraint(
            "declared_loading_volume_cbm IS NULL OR declared_loading_volume_cbm >= 0",
            name="ck_pl_declared_loading_vol_non_neg",
        ),
        CheckConstraint(
            "computed_parcel_volume_cbm >= 0",
            name="ck_pl_computed_parcel_vol_non_neg",
        ),
        CheckConstraint(
            "declared_net_weight_kg IS NULL OR declared_gross_weight_kg IS NULL "
            "OR declared_net_weight_kg <= declared_gross_weight_kg",
            name="ck_pl_declared_net_le_gross",
        ),
        CheckConstraint(
            "status IN ('DRAFT','CONFIRMED','SUPERSEDED','CANCELLED')",
            name="ck_pl_status",
        ),
        Index("idx_pl_import_file_status", "import_file_id", "status"),
        Index("idx_pl_supplier_number", "supplier_id", "packing_list_number"),
    )

    packing_list_id = Column(Integer, primary_key=True, autoincrement=True, index=True)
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
    invoice_id = Column(
        Integer,
        ForeignKey("supplier_invoices.invoice_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    packing_list_number = Column(String(100), nullable=True, index=True)
    packing_date = Column(Date, nullable=True)

    declared_package_count = Column(Integer, nullable=True)
    computed_package_count = Column(Integer, nullable=False, default=0, server_default=text("0"))

    declared_gross_weight_kg = Column(Numeric(14, 4), nullable=True)
    computed_gross_weight_kg = Column(Numeric(14, 4), nullable=False, default=0, server_default=text("0"))
    declared_net_weight_kg = Column(Numeric(14, 4), nullable=True)
    computed_net_weight_kg = Column(Numeric(14, 4), nullable=False, default=0, server_default=text("0"))

    declared_parcel_volume_cbm = Column(Numeric(14, 4), nullable=True)
    declared_loading_volume_cbm = Column(Numeric(14, 4), nullable=True)
    computed_parcel_volume_cbm = Column(Numeric(14, 4), nullable=False, default=0, server_default=text("0"))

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

    handling_units = relationship(
        "HandlingUnit",
        back_populates="packing_list",
        cascade="save-update, merge",
        order_by="HandlingUnit.handling_unit_id.asc()",
    )
    lot_records = relationship(
        "PackingLotRecord",
        back_populates="packing_list",
        cascade="save-update, merge",
        order_by="PackingLotRecord.lot_record_id.asc()",
    )


class HandlingUnit(Base):
    """Physical handling unit (pallet, carton, crate, etc.) with optional hierarchy & container link.

    Dimensions, volume, and weights are strictly nullable: values are NEVER
    auto-prorated or fabricated when missing from source evidence.
    """

    __tablename__ = "handling_units"
    __table_args__ = (
        CheckConstraint(
            "unit_type IN ('PALLET','CARTON','CRATE','BAG','DRUM','BUNDLE','ROLL','OTHER')",
            name="ck_hu_unit_type",
        ),
        CheckConstraint(
            "length_cm IS NULL OR length_cm > 0",
            name="ck_hu_length_pos",
        ),
        CheckConstraint(
            "width_cm IS NULL OR width_cm > 0",
            name="ck_hu_width_pos",
        ),
        CheckConstraint(
            "height_cm IS NULL OR height_cm > 0",
            name="ck_hu_height_pos",
        ),
        CheckConstraint(
            "volume_cbm IS NULL OR volume_cbm >= 0",
            name="ck_hu_volume_non_neg",
        ),
        CheckConstraint(
            "gross_weight_kg IS NULL OR gross_weight_kg >= 0",
            name="ck_hu_gross_wt_non_neg",
        ),
        CheckConstraint(
            "net_weight_kg IS NULL OR net_weight_kg >= 0",
            name="ck_hu_net_wt_non_neg",
        ),
        CheckConstraint(
            "net_weight_kg IS NULL OR gross_weight_kg IS NULL OR net_weight_kg <= gross_weight_kg",
            name="ck_hu_net_le_gross",
        ),
        CheckConstraint(
            "parent_unit_id IS NULL OR parent_unit_id <> handling_unit_id",
            name="ck_hu_no_self_parent",
        ),
        UniqueConstraint("packing_list_id", "unit_code", name="uq_hu_packing_list_unit_code"),
    )

    handling_unit_id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    packing_list_id = Column(
        Integer,
        ForeignKey("packing_lists.packing_list_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    parent_unit_id = Column(
        Integer,
        ForeignKey("handling_units.handling_unit_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    container_id = Column(
        Integer,
        ForeignKey("shipment_containers.container_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    unit_code = Column(String(100), nullable=False)
    unit_type = Column(String(30), nullable=False)
    marks_and_numbers = Column(String(255), nullable=True)

    length_cm = Column(Numeric(12, 3), nullable=True)
    width_cm = Column(Numeric(12, 3), nullable=True)
    height_cm = Column(Numeric(12, 3), nullable=True)
    volume_cbm = Column(Numeric(14, 4), nullable=True)

    gross_weight_kg = Column(Numeric(14, 4), nullable=True)
    net_weight_kg = Column(Numeric(14, 4), nullable=True)

    is_active = Column(Boolean, nullable=False, default=True, server_default=text("1"), index=True)
    created_at = Column(DateTime, default=_utc_now, nullable=False)
    created_by = Column(String(100), nullable=True)
    updated_at = Column(DateTime, default=_utc_now, onupdate=_utc_now, nullable=False)
    updated_by = Column(String(100), nullable=True)

    packing_list = relationship("PackingList", back_populates="handling_units")
    contents = relationship(
        "HandlingUnitContent",
        back_populates="handling_unit",
        cascade="save-update, merge",
        order_by="HandlingUnitContent.content_id.asc()",
    )


class HandlingUnitContent(Base):
    """Line contents inside a handling unit, optionally linked to invoice/PO/master item."""

    __tablename__ = "handling_unit_contents"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_huc_quantity_pos"),
        CheckConstraint(
            "net_weight_kg IS NULL OR net_weight_kg >= 0",
            name="ck_huc_net_wt_non_neg",
        ),
    )

    content_id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    handling_unit_id = Column(
        Integer,
        ForeignKey("handling_units.handling_unit_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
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
    master_item_id = Column(
        Integer,
        ForeignKey("master_items.item_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    supplier_item_code_raw = Column(String(100), nullable=True)
    description_en = Column(Text, nullable=True)
    quantity = Column(Numeric(14, 4), nullable=False)
    uom_code = Column(String(30), nullable=False)
    color_label = Column(String(100), nullable=True)
    net_weight_kg = Column(Numeric(14, 4), nullable=True)

    created_at = Column(DateTime, default=_utc_now, nullable=False)
    created_by = Column(String(100), nullable=True)
    updated_at = Column(DateTime, default=_utc_now, onupdate=_utc_now, nullable=False)
    updated_by = Column(String(100), nullable=True)

    handling_unit = relationship("HandlingUnit", back_populates="contents")


class PackingLotRecord(Base):
    """Evidence-backed manufacturing lot / dye lot record on a packing list.

    Strictly separates `lot_number` (production batch) from `dye_lot_number`
    (color/dye batch). A lot record may ONLY reference a `handling_unit_id`
    when backed by explicit linkage evidence (`linkage_evidence_type <> 'UNLINKED_NO_EVIDENCE'`),
    enforced both at DB level via CHECK constraint and in API validation.
    """

    __tablename__ = "packing_lot_records"
    __table_args__ = (
        CheckConstraint(
            "quantity IS NULL OR quantity > 0",
            name="ck_plr_quantity_pos",
        ),
        CheckConstraint(
            "linkage_evidence_type IN ("
            "'UNLINKED_NO_EVIDENCE','PRINTED_ON_LABEL','PACKING_LIST_ROW',"
            "'BARCODE_SCAN','SUPPLIER_CONFIRMATION')",
            name="ck_plr_linkage_evidence_type",
        ),
        CheckConstraint(
            "(handling_unit_id IS NULL AND linkage_evidence_type = 'UNLINKED_NO_EVIDENCE') "
            "OR (handling_unit_id IS NOT NULL AND linkage_evidence_type <> 'UNLINKED_NO_EVIDENCE')",
            name="ck_plr_evidence_required_for_unit_link",
        ),
    )

    lot_record_id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    packing_list_id = Column(
        Integer,
        ForeignKey("packing_lists.packing_list_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    handling_unit_id = Column(
        Integer,
        ForeignKey("handling_units.handling_unit_id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    invoice_line_id = Column(
        Integer,
        ForeignKey("supplier_invoice_lines.invoice_line_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    master_item_id = Column(
        Integer,
        ForeignKey("master_items.item_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    lot_number = Column(String(100), nullable=True)
    dye_lot_number = Column(String(100), nullable=True)
    quantity = Column(Numeric(14, 4), nullable=True)
    uom_code = Column(String(30), nullable=True)
    linkage_evidence_type = Column(String(40), nullable=False)
    evidence_reference = Column(String(300), nullable=True)
    notes = Column(Text, nullable=True)

    created_at = Column(DateTime, default=_utc_now, nullable=False)
    created_by = Column(String(100), nullable=True)
    updated_at = Column(DateTime, default=_utc_now, onupdate=_utc_now, nullable=False)
    updated_by = Column(String(100), nullable=True)

    packing_list = relationship("PackingList", back_populates="lot_records")
