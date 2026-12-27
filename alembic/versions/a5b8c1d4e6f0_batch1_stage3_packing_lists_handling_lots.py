"""batch1 stage3 packing lists, handling units, contents, and lot evidence records

Revision ID: a5b8c1d4e6f0
Revises: f4a7b0c3d5e9
Create Date: 2026-12-27 20:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "a5b8c1d4e6f0"
down_revision: Union[str, Sequence[str], None] = "f4a7b0c3d5e9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _create_index_if_missing(inspector, table_name: str, index_name: str, columns, **kwargs) -> None:
    existing_indexes = {idx["name"] for idx in inspector.get_indexes(table_name)}
    if index_name not in existing_indexes:
        op.create_index(index_name, table_name, columns, **kwargs)


def _drop_index_if_exists(inspector, table_name: str, index_name: str) -> None:
    existing_indexes = {idx["name"] for idx in inspector.get_indexes(table_name)}
    if index_name in existing_indexes:
        op.drop_index(index_name, table_name=table_name)


def upgrade() -> None:
    """Create DEC-EXT-06/07 Stage 3 packing & handling unit tables (additive, idempotent)."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    # 1. packing_lists
    if "packing_lists" not in existing_tables:
        op.create_table(
            "packing_lists",
            sa.Column("packing_list_id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("document_id", sa.Integer(), nullable=True),
            sa.Column("source_version_id", sa.Integer(), nullable=True),
            sa.Column("supplier_id", sa.Integer(), nullable=True),
            sa.Column("import_file_id", sa.Integer(), nullable=True),
            sa.Column("invoice_id", sa.Integer(), nullable=True),
            sa.Column("packing_list_number", sa.String(length=100), nullable=True),
            sa.Column("packing_date", sa.Date(), nullable=True),
            sa.Column("declared_package_count", sa.Integer(), nullable=True),
            sa.Column("computed_package_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
            sa.Column("declared_gross_weight_kg", sa.Numeric(precision=14, scale=4), nullable=True),
            sa.Column("computed_gross_weight_kg", sa.Numeric(precision=14, scale=4), server_default=sa.text("0"), nullable=False),
            sa.Column("declared_net_weight_kg", sa.Numeric(precision=14, scale=4), nullable=True),
            sa.Column("computed_net_weight_kg", sa.Numeric(precision=14, scale=4), server_default=sa.text("0"), nullable=False),
            sa.Column("declared_parcel_volume_cbm", sa.Numeric(precision=14, scale=4), nullable=True),
            sa.Column("declared_loading_volume_cbm", sa.Numeric(precision=14, scale=4), nullable=True),
            sa.Column("computed_parcel_volume_cbm", sa.Numeric(precision=14, scale=4), server_default=sa.text("0"), nullable=False),
            sa.Column("status", sa.String(length=20), server_default=sa.text("'DRAFT'"), nullable=False),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
            sa.Column("is_active", sa.Boolean(), server_default=sa.text("1"), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("created_by", sa.String(length=100), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("updated_by", sa.String(length=100), nullable=True),
            sa.CheckConstraint("declared_package_count IS NULL OR declared_package_count >= 0", name="ck_pl_declared_pkg_count_non_neg"),
            sa.CheckConstraint("computed_package_count >= 0", name="ck_pl_computed_pkg_count_non_neg"),
            sa.CheckConstraint("declared_gross_weight_kg IS NULL OR declared_gross_weight_kg >= 0", name="ck_pl_declared_gross_wt_non_neg"),
            sa.CheckConstraint("computed_gross_weight_kg >= 0", name="ck_pl_computed_gross_wt_non_neg"),
            sa.CheckConstraint("declared_net_weight_kg IS NULL OR declared_net_weight_kg >= 0", name="ck_pl_declared_net_wt_non_neg"),
            sa.CheckConstraint("computed_net_weight_kg >= 0", name="ck_pl_computed_net_wt_non_neg"),
            sa.CheckConstraint("declared_parcel_volume_cbm IS NULL OR declared_parcel_volume_cbm >= 0", name="ck_pl_declared_parcel_vol_non_neg"),
            sa.CheckConstraint("declared_loading_volume_cbm IS NULL OR declared_loading_volume_cbm >= 0", name="ck_pl_declared_loading_vol_non_neg"),
            sa.CheckConstraint("computed_parcel_volume_cbm >= 0", name="ck_pl_computed_parcel_vol_non_neg"),
            sa.CheckConstraint(
                "declared_net_weight_kg IS NULL OR declared_gross_weight_kg IS NULL "
                "OR declared_net_weight_kg <= declared_gross_weight_kg",
                name="ck_pl_declared_net_le_gross",
            ),
            sa.CheckConstraint("status IN ('DRAFT','CONFIRMED','SUPERSEDED','CANCELLED')", name="ck_pl_status"),
            sa.ForeignKeyConstraint(["document_id"], ["import_supplier_documents.document_id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["import_file_id"], ["import_files.import_file_id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["invoice_id"], ["supplier_invoices.invoice_id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["source_version_id"], ["import_supplier_document_versions.version_id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["supplier_id"], ["suppliers.supplier_id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("packing_list_id"),
        )
        inspector = sa.inspect(conn)
    for idx_name, cols in (
        ("ix_packing_lists_packing_list_id", ["packing_list_id"]),
        ("ix_packing_lists_document_id", ["document_id"]),
        ("ix_packing_lists_source_version_id", ["source_version_id"]),
        ("ix_packing_lists_supplier_id", ["supplier_id"]),
        ("ix_packing_lists_import_file_id", ["import_file_id"]),
        ("ix_packing_lists_invoice_id", ["invoice_id"]),
        ("ix_packing_lists_packing_list_number", ["packing_list_number"]),
        ("ix_packing_lists_status", ["status"]),
        ("ix_packing_lists_is_active", ["is_active"]),
        ("idx_pl_import_file_status", ["import_file_id", "status"]),
        ("idx_pl_supplier_number", ["supplier_id", "packing_list_number"]),
    ):
        _create_index_if_missing(inspector, "packing_lists", idx_name, cols, unique=False)

    # 2. handling_units (links to shipment_containers.container_id)
    if "handling_units" not in existing_tables:
        op.create_table(
            "handling_units",
            sa.Column("handling_unit_id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("packing_list_id", sa.Integer(), nullable=False),
            sa.Column("parent_unit_id", sa.Integer(), nullable=True),
            sa.Column("container_id", sa.Integer(), nullable=True),
            sa.Column("unit_code", sa.String(length=100), nullable=False),
            sa.Column("unit_type", sa.String(length=30), nullable=False),
            sa.Column("marks_and_numbers", sa.String(length=255), nullable=True),
            sa.Column("length_cm", sa.Numeric(precision=12, scale=3), nullable=True),
            sa.Column("width_cm", sa.Numeric(precision=12, scale=3), nullable=True),
            sa.Column("height_cm", sa.Numeric(precision=12, scale=3), nullable=True),
            sa.Column("volume_cbm", sa.Numeric(precision=14, scale=4), nullable=True),
            sa.Column("gross_weight_kg", sa.Numeric(precision=14, scale=4), nullable=True),
            sa.Column("net_weight_kg", sa.Numeric(precision=14, scale=4), nullable=True),
            sa.Column("is_active", sa.Boolean(), server_default=sa.text("1"), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("created_by", sa.String(length=100), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("updated_by", sa.String(length=100), nullable=True),
            sa.CheckConstraint(
                "unit_type IN ('PALLET','CARTON','CRATE','BAG','DRUM','BUNDLE','ROLL','OTHER')",
                name="ck_hu_unit_type",
            ),
            sa.CheckConstraint("length_cm IS NULL OR length_cm > 0", name="ck_hu_length_pos"),
            sa.CheckConstraint("width_cm IS NULL OR width_cm > 0", name="ck_hu_width_pos"),
            sa.CheckConstraint("height_cm IS NULL OR height_cm > 0", name="ck_hu_height_pos"),
            sa.CheckConstraint("volume_cbm IS NULL OR volume_cbm >= 0", name="ck_hu_volume_non_neg"),
            sa.CheckConstraint("gross_weight_kg IS NULL OR gross_weight_kg >= 0", name="ck_hu_gross_wt_non_neg"),
            sa.CheckConstraint("net_weight_kg IS NULL OR net_weight_kg >= 0", name="ck_hu_net_wt_non_neg"),
            sa.CheckConstraint(
                "net_weight_kg IS NULL OR gross_weight_kg IS NULL OR net_weight_kg <= gross_weight_kg",
                name="ck_hu_net_le_gross",
            ),
            sa.CheckConstraint(
                "parent_unit_id IS NULL OR parent_unit_id <> handling_unit_id",
                name="ck_hu_no_self_parent",
            ),
            sa.ForeignKeyConstraint(["container_id"], ["shipment_containers.container_id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["packing_list_id"], ["packing_lists.packing_list_id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["parent_unit_id"], ["handling_units.handling_unit_id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("handling_unit_id"),
            sa.UniqueConstraint("packing_list_id", "unit_code", name="uq_hu_packing_list_unit_code"),
        )
        inspector = sa.inspect(conn)
    for idx_name, cols in (
        ("ix_handling_units_handling_unit_id", ["handling_unit_id"]),
        ("ix_handling_units_packing_list_id", ["packing_list_id"]),
        ("ix_handling_units_parent_unit_id", ["parent_unit_id"]),
        ("ix_handling_units_container_id", ["container_id"]),
        ("ix_handling_units_is_active", ["is_active"]),
    ):
        _create_index_if_missing(inspector, "handling_units", idx_name, cols, unique=False)

    # 3. handling_unit_contents (po_line_items PK is item_id, master_items PK is item_id)
    if "handling_unit_contents" not in existing_tables:
        op.create_table(
            "handling_unit_contents",
            sa.Column("content_id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("handling_unit_id", sa.Integer(), nullable=False),
            sa.Column("invoice_line_id", sa.Integer(), nullable=True),
            sa.Column("po_line_item_id", sa.Integer(), nullable=True),
            sa.Column("master_item_id", sa.Integer(), nullable=True),
            sa.Column("supplier_item_code_raw", sa.String(length=100), nullable=True),
            sa.Column("description_en", sa.Text(), nullable=True),
            sa.Column("quantity", sa.Numeric(precision=14, scale=4), nullable=False),
            sa.Column("uom_code", sa.String(length=30), nullable=False),
            sa.Column("color_label", sa.String(length=100), nullable=True),
            sa.Column("net_weight_kg", sa.Numeric(precision=14, scale=4), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("created_by", sa.String(length=100), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("updated_by", sa.String(length=100), nullable=True),
            sa.CheckConstraint("quantity > 0", name="ck_huc_quantity_pos"),
            sa.CheckConstraint("net_weight_kg IS NULL OR net_weight_kg >= 0", name="ck_huc_net_wt_non_neg"),
            sa.ForeignKeyConstraint(["handling_unit_id"], ["handling_units.handling_unit_id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["invoice_line_id"], ["supplier_invoice_lines.invoice_line_id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["master_item_id"], ["master_items.item_id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["po_line_item_id"], ["po_line_items.item_id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("content_id"),
        )
        inspector = sa.inspect(conn)
    for idx_name, cols in (
        ("ix_handling_unit_contents_content_id", ["content_id"]),
        ("ix_handling_unit_contents_handling_unit_id", ["handling_unit_id"]),
        ("ix_handling_unit_contents_invoice_line_id", ["invoice_line_id"]),
        ("ix_handling_unit_contents_po_line_item_id", ["po_line_item_id"]),
        ("ix_handling_unit_contents_master_item_id", ["master_item_id"]),
    ):
        _create_index_if_missing(inspector, "handling_unit_contents", idx_name, cols, unique=False)

    # 4. packing_lot_records (critical evidence-based linkage CHECK)
    if "packing_lot_records" not in existing_tables:
        op.create_table(
            "packing_lot_records",
            sa.Column("lot_record_id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("packing_list_id", sa.Integer(), nullable=False),
            sa.Column("handling_unit_id", sa.Integer(), nullable=True),
            sa.Column("invoice_line_id", sa.Integer(), nullable=True),
            sa.Column("master_item_id", sa.Integer(), nullable=True),
            sa.Column("lot_number", sa.String(length=100), nullable=True),
            sa.Column("dye_lot_number", sa.String(length=100), nullable=True),
            sa.Column("quantity", sa.Numeric(precision=14, scale=4), nullable=True),
            sa.Column("uom_code", sa.String(length=30), nullable=True),
            sa.Column("linkage_evidence_type", sa.String(length=40), nullable=False),
            sa.Column("evidence_reference", sa.String(length=300), nullable=True),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("created_by", sa.String(length=100), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("updated_by", sa.String(length=100), nullable=True),
            sa.CheckConstraint("quantity IS NULL OR quantity > 0", name="ck_plr_quantity_pos"),
            sa.CheckConstraint(
                "linkage_evidence_type IN ("
                "'UNLINKED_NO_EVIDENCE','PRINTED_ON_LABEL','PACKING_LIST_ROW',"
                "'BARCODE_SCAN','SUPPLIER_CONFIRMATION')",
                name="ck_plr_linkage_evidence_type",
            ),
            sa.CheckConstraint(
                "(handling_unit_id IS NULL AND linkage_evidence_type = 'UNLINKED_NO_EVIDENCE') "
                "OR (handling_unit_id IS NOT NULL AND linkage_evidence_type <> 'UNLINKED_NO_EVIDENCE')",
                name="ck_plr_evidence_required_for_unit_link",
            ),
            sa.ForeignKeyConstraint(["handling_unit_id"], ["handling_units.handling_unit_id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["invoice_line_id"], ["supplier_invoice_lines.invoice_line_id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["master_item_id"], ["master_items.item_id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["packing_list_id"], ["packing_lists.packing_list_id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("lot_record_id"),
        )
        inspector = sa.inspect(conn)
    for idx_name, cols in (
        ("ix_packing_lot_records_lot_record_id", ["lot_record_id"]),
        ("ix_packing_lot_records_packing_list_id", ["packing_list_id"]),
        ("ix_packing_lot_records_handling_unit_id", ["handling_unit_id"]),
        ("ix_packing_lot_records_invoice_line_id", ["invoice_line_id"]),
        ("ix_packing_lot_records_master_item_id", ["master_item_id"]),
    ):
        _create_index_if_missing(inspector, "packing_lot_records", idx_name, cols, unique=False)


def downgrade() -> None:
    """Revert DEC-EXT-06/07 Stage 3 packing & handling unit tables cleanly."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    if "packing_lot_records" in existing_tables:
        for idx_name in (
            "ix_packing_lot_records_master_item_id",
            "ix_packing_lot_records_invoice_line_id",
            "ix_packing_lot_records_handling_unit_id",
            "ix_packing_lot_records_packing_list_id",
            "ix_packing_lot_records_lot_record_id",
        ):
            _drop_index_if_exists(inspector, "packing_lot_records", idx_name)
        op.drop_table("packing_lot_records")

    if "handling_unit_contents" in existing_tables:
        for idx_name in (
            "ix_handling_unit_contents_master_item_id",
            "ix_handling_unit_contents_po_line_item_id",
            "ix_handling_unit_contents_invoice_line_id",
            "ix_handling_unit_contents_handling_unit_id",
            "ix_handling_unit_contents_content_id",
        ):
            _drop_index_if_exists(inspector, "handling_unit_contents", idx_name)
        op.drop_table("handling_unit_contents")

    if "handling_units" in existing_tables:
        for idx_name in (
            "ix_handling_units_is_active",
            "ix_handling_units_container_id",
            "ix_handling_units_parent_unit_id",
            "ix_handling_units_packing_list_id",
            "ix_handling_units_handling_unit_id",
        ):
            _drop_index_if_exists(inspector, "handling_units", idx_name)
        op.drop_table("handling_units")

    if "packing_lists" in existing_tables:
        for idx_name in (
            "idx_pl_supplier_number",
            "idx_pl_import_file_status",
            "ix_packing_lists_is_active",
            "ix_packing_lists_status",
            "ix_packing_lists_packing_list_number",
            "ix_packing_lists_invoice_id",
            "ix_packing_lists_import_file_id",
            "ix_packing_lists_supplier_id",
            "ix_packing_lists_source_version_id",
            "ix_packing_lists_document_id",
            "ix_packing_lists_packing_list_id",
        ):
            _drop_index_if_exists(inspector, "packing_lists", idx_name)
        op.drop_table("packing_lists")
