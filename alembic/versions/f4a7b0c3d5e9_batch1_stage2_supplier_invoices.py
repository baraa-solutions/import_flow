"""batch1 stage2 supplier invoices, lines, charges, po line allocations, and swift exceptions

Revision ID: f4a7b0c3d5e9
Revises: e3f6a9b2c4d8
Create Date: 2026-12-27 18:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "f4a7b0c3d5e9"
down_revision: Union[str, Sequence[str], None] = "e3f6a9b2c4d8"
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
    """Create DEC-EXT-06/07 Stage 2 supplier invoice tables (additive, idempotent)."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    # 1. supplier_invoices
    if "supplier_invoices" not in existing_tables:
        op.create_table(
            "supplier_invoices",
            sa.Column("invoice_id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("document_id", sa.Integer(), nullable=True),
            sa.Column("source_version_id", sa.Integer(), nullable=True),
            sa.Column("supplier_id", sa.Integer(), nullable=False),
            sa.Column("beneficiary_supplier_id", sa.Integer(), nullable=True),
            sa.Column("import_file_id", sa.Integer(), nullable=True),
            sa.Column("invoice_role", sa.String(length=20), nullable=False),
            sa.Column("invoice_number", sa.String(length=100), nullable=False),
            sa.Column("normalized_invoice_number", sa.String(length=100), nullable=False),
            sa.Column("revision_no", sa.Integer(), server_default=sa.text("1"), nullable=False),
            sa.Column("supersedes_invoice_id", sa.Integer(), nullable=True),
            sa.Column("parent_proforma_invoice_id", sa.Integer(), nullable=True),
            sa.Column("invoice_date", sa.Date(), nullable=True),
            sa.Column("agreement_date", sa.Date(), nullable=True),
            sa.Column("currency_code", sa.String(length=3), nullable=False),
            sa.Column("incoterm_code", sa.String(length=10), nullable=True),
            sa.Column("subtotal_goods_fx", sa.Numeric(precision=14, scale=2), server_default=sa.text("0"), nullable=False),
            sa.Column("total_charges_fx", sa.Numeric(precision=14, scale=2), server_default=sa.text("0"), nullable=False),
            sa.Column("total_discounts_fx", sa.Numeric(precision=14, scale=2), server_default=sa.text("0"), nullable=False),
            sa.Column("financing_markup_fx", sa.Numeric(precision=14, scale=2), server_default=sa.text("0"), nullable=False),
            sa.Column("printed_total_fx", sa.Numeric(precision=14, scale=2), nullable=True),
            sa.Column("computed_total_fx", sa.Numeric(precision=14, scale=2), server_default=sa.text("0"), nullable=False),
            sa.Column("customs_total_fx", sa.Numeric(precision=14, scale=2), nullable=True),
            sa.Column("data_completeness", sa.String(length=30), server_default=sa.text("'FULL_LINES'"), nullable=False),
            sa.Column("approval_status", sa.String(length=20), server_default=sa.text("'DRAFT'"), nullable=False),
            sa.Column("approved_at", sa.DateTime(), nullable=True),
            sa.Column("approved_by", sa.String(length=100), nullable=True),
            sa.Column("acid_number_printed", sa.String(length=50), nullable=True),
            sa.Column("variance_reason_code", sa.String(length=50), nullable=True),
            sa.Column("variance_reason_notes", sa.Text(), nullable=True),
            sa.Column("procurement_request_ref", sa.String(length=150), nullable=True),
            sa.Column("correspondence_attachment_path", sa.String(length=500), nullable=True),
            sa.Column("shortfall_resolution_type", sa.String(length=30), nullable=True),
            sa.Column("missing_doc_flag", sa.Boolean(), server_default=sa.text("0"), nullable=False),
            sa.Column("is_legacy_backfill", sa.Boolean(), server_default=sa.text("0"), nullable=False),
            sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
            sa.Column("is_active", sa.Boolean(), server_default=sa.text("1"), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("created_by", sa.String(length=100), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("updated_by", sa.String(length=100), nullable=True),
            sa.CheckConstraint(
                "invoice_role IN ('PROFORMA','COMMERCIAL','FINAL','CREDIT_NOTE','DEBIT_NOTE')",
                name="ck_si_invoice_role",
            ),
            sa.CheckConstraint(
                "data_completeness IN ('FULL_LINES','LEGACY_HEADER_ONLY','HEADER_DRAFT')",
                name="ck_si_data_completeness",
            ),
            sa.CheckConstraint(
                "approval_status IN ('DRAFT','NEEDS_REVIEW','APPROVED','SUPERSEDED','CANCELLED')",
                name="ck_si_approval_status",
            ),
            sa.CheckConstraint(
                "shortfall_resolution_type IS NULL OR shortfall_resolution_type IN ('REFUND','SECOND_SHIPMENT')",
                name="ck_si_shortfall_resolution_type",
            ),
            sa.ForeignKeyConstraint(["beneficiary_supplier_id"], ["suppliers.supplier_id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["document_id"], ["import_supplier_documents.document_id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["import_file_id"], ["import_files.import_file_id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["parent_proforma_invoice_id"], ["supplier_invoices.invoice_id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["source_version_id"], ["import_supplier_document_versions.version_id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["supersedes_invoice_id"], ["supplier_invoices.invoice_id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["supplier_id"], ["suppliers.supplier_id"]),
            sa.PrimaryKeyConstraint("invoice_id"),
        )
        inspector = sa.inspect(conn)
    _create_index_if_missing(inspector, "supplier_invoices", "ix_supplier_invoices_invoice_id", ["invoice_id"], unique=False)
    _create_index_if_missing(inspector, "supplier_invoices", "ix_supplier_invoices_document_id", ["document_id"], unique=False)
    _create_index_if_missing(inspector, "supplier_invoices", "ix_supplier_invoices_source_version_id", ["source_version_id"], unique=False)
    _create_index_if_missing(inspector, "supplier_invoices", "ix_supplier_invoices_supplier_id", ["supplier_id"], unique=False)
    _create_index_if_missing(inspector, "supplier_invoices", "ix_supplier_invoices_beneficiary_supplier_id", ["beneficiary_supplier_id"], unique=False)
    _create_index_if_missing(inspector, "supplier_invoices", "ix_supplier_invoices_import_file_id", ["import_file_id"], unique=False)
    _create_index_if_missing(inspector, "supplier_invoices", "ix_supplier_invoices_normalized_invoice_number", ["normalized_invoice_number"], unique=False)
    _create_index_if_missing(inspector, "supplier_invoices", "ix_supplier_invoices_supersedes_invoice_id", ["supersedes_invoice_id"], unique=False)
    _create_index_if_missing(inspector, "supplier_invoices", "ix_supplier_invoices_parent_proforma_invoice_id", ["parent_proforma_invoice_id"], unique=False)
    _create_index_if_missing(inspector, "supplier_invoices", "ix_supplier_invoices_approval_status", ["approval_status"], unique=False)
    _create_index_if_missing(inspector, "supplier_invoices", "ix_supplier_invoices_is_active", ["is_active"], unique=False)
    _create_index_if_missing(
        inspector,
        "supplier_invoices",
        "idx_sup_inv_ledger",
        ["supplier_id", "invoice_role", "approval_status", "invoice_date"],
        unique=False,
    )
    _create_index_if_missing(
        inspector,
        "supplier_invoices",
        "idx_sup_inv_import_file",
        ["import_file_id", "invoice_role", "approval_status"],
        unique=False,
    )
    _create_index_if_missing(
        inspector,
        "supplier_invoices",
        "uq_supplier_invoice_active_number",
        ["supplier_id", "invoice_role", "normalized_invoice_number"],
        unique=True,
        sqlite_where=sa.text("is_active = 1 AND approval_status NOT IN ('SUPERSEDED','CANCELLED')"),
        postgresql_where=sa.text("is_active = true AND approval_status NOT IN ('SUPERSEDED','CANCELLED')"),
    )

    # 2. supplier_invoice_lines
    if "supplier_invoice_lines" not in existing_tables:
        op.create_table(
            "supplier_invoice_lines",
            sa.Column("invoice_line_id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("invoice_id", sa.Integer(), nullable=False),
            sa.Column("line_no", sa.Integer(), nullable=False),
            sa.Column("line_kind", sa.String(length=30), server_default=sa.text("'GOODS'"), nullable=False),
            sa.Column("master_item_id", sa.Integer(), nullable=True),
            sa.Column("catalog_id", sa.Integer(), nullable=True),
            sa.Column("supplier_item_code_raw", sa.String(length=100), nullable=True),
            sa.Column("description_en", sa.Text(), nullable=True),
            sa.Column("description_ar", sa.Text(), nullable=True),
            sa.Column("hs_code", sa.String(length=30), nullable=True),
            sa.Column("origin_country_code", sa.String(length=10), nullable=True),
            sa.Column("is_preferential_origin", sa.Boolean(), nullable=True),
            sa.Column("preferential_agreement_code", sa.String(length=50), nullable=True),
            sa.Column("quantity", sa.Numeric(precision=14, scale=4), nullable=False),
            sa.Column("uom_code", sa.String(length=30), nullable=False),
            sa.Column("unit_price_fx", sa.Numeric(precision=14, scale=4), nullable=True),
            sa.Column("price_basis_uom_code", sa.String(length=30), nullable=True),
            sa.Column("line_total_fx", sa.Numeric(precision=14, scale=2), nullable=True),
            sa.Column("customs_unit_price_fx", sa.Numeric(precision=14, scale=4), nullable=True),
            sa.Column("is_free_of_charge", sa.Boolean(), server_default=sa.text("0"), nullable=False),
            sa.Column("color_label", sa.String(length=100), nullable=True),
            sa.Column("lot_number", sa.String(length=100), nullable=True),
            sa.Column("dye_lot_number", sa.String(length=100), nullable=True),
            sa.Column("source_page", sa.Integer(), nullable=True),
            sa.Column("source_cell_ref", sa.String(length=50), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("created_by", sa.String(length=100), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("updated_by", sa.String(length=100), nullable=True),
            sa.CheckConstraint(
                "line_kind IN ('GOODS','SAMPLE','FREE_OF_CHARGE','CHARGE','DISCOUNT','OTHER')",
                name="ck_sil_line_kind",
            ),
            sa.ForeignKeyConstraint(["catalog_id"], ["item_supplier_catalog.catalog_id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["invoice_id"], ["supplier_invoices.invoice_id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["master_item_id"], ["master_items.item_id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("invoice_line_id"),
            sa.UniqueConstraint("invoice_id", "line_no", name="uq_sil_invoice_line_no"),
        )
        inspector = sa.inspect(conn)
    _create_index_if_missing(inspector, "supplier_invoice_lines", "ix_supplier_invoice_lines_invoice_line_id", ["invoice_line_id"], unique=False)
    _create_index_if_missing(inspector, "supplier_invoice_lines", "ix_supplier_invoice_lines_invoice_id", ["invoice_id"], unique=False)
    _create_index_if_missing(inspector, "supplier_invoice_lines", "ix_supplier_invoice_lines_master_item_id", ["master_item_id"], unique=False)
    _create_index_if_missing(inspector, "supplier_invoice_lines", "ix_supplier_invoice_lines_catalog_id", ["catalog_id"], unique=False)

    # 3. supplier_invoice_charges
    if "supplier_invoice_charges" not in existing_tables:
        op.create_table(
            "supplier_invoice_charges",
            sa.Column("charge_id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("invoice_id", sa.Integer(), nullable=False),
            sa.Column("charge_type", sa.String(length=30), nullable=False),
            sa.Column("description", sa.String(length=300), nullable=True),
            sa.Column("amount_fx", sa.Numeric(precision=14, scale=2), nullable=False),
            sa.Column("is_included_in_goods_value", sa.Boolean(), server_default=sa.text("0"), nullable=False),
            sa.Column("affects_customs_base", sa.Boolean(), server_default=sa.text("1"), nullable=False),
            sa.Column("allocation_method", sa.String(length=30), nullable=True),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("created_by", sa.String(length=100), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("updated_by", sa.String(length=100), nullable=True),
            sa.CheckConstraint(
                "charge_type IN ('FREIGHT','INSURANCE','PACKING','HANDLING','SURCHARGE','FINANCING_FEE','DISCOUNT','OTHER')",
                name="ck_sic_charge_type",
            ),
            sa.ForeignKeyConstraint(["invoice_id"], ["supplier_invoices.invoice_id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("charge_id"),
        )
        inspector = sa.inspect(conn)
    _create_index_if_missing(inspector, "supplier_invoice_charges", "ix_supplier_invoice_charges_charge_id", ["charge_id"], unique=False)
    _create_index_if_missing(inspector, "supplier_invoice_charges", "ix_supplier_invoice_charges_invoice_id", ["invoice_id"], unique=False)

    # 4. po_line_invoice_allocations (note: po_line_items PK is item_id)
    if "po_line_invoice_allocations" not in existing_tables:
        op.create_table(
            "po_line_invoice_allocations",
            sa.Column("allocation_id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("po_id", sa.Integer(), nullable=False),
            sa.Column("po_line_item_id", sa.Integer(), nullable=False),
            sa.Column("invoice_line_id", sa.Integer(), nullable=False),
            sa.Column("allocated_qty", sa.Numeric(precision=14, scale=4), nullable=False),
            sa.Column("allocated_uom_code", sa.String(length=30), nullable=False),
            sa.Column("conversion_factor_to_po_uom", sa.Numeric(precision=14, scale=6), server_default=sa.text("1"), nullable=False),
            sa.Column("allocated_amount_fx", sa.Numeric(precision=14, scale=2), nullable=True),
            sa.Column("allocation_status", sa.String(length=20), server_default=sa.text("'PROPOSED'"), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("created_by", sa.String(length=100), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("updated_by", sa.String(length=100), nullable=True),
            sa.CheckConstraint("allocated_qty > 0", name="ck_plia_allocated_qty_positive"),
            sa.CheckConstraint("conversion_factor_to_po_uom > 0", name="ck_plia_conv_factor_positive"),
            sa.CheckConstraint(
                "allocation_status IN ('PROPOSED','CONFIRMED','REVERSED')",
                name="ck_plia_allocation_status",
            ),
            sa.ForeignKeyConstraint(["invoice_line_id"], ["supplier_invoice_lines.invoice_line_id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["po_id"], ["purchase_orders.po_id"]),
            sa.ForeignKeyConstraint(["po_line_item_id"], ["po_line_items.item_id"]),
            sa.PrimaryKeyConstraint("allocation_id"),
            sa.UniqueConstraint("po_line_item_id", "invoice_line_id", name="uq_plia_po_line_invoice_line"),
        )
        inspector = sa.inspect(conn)
    _create_index_if_missing(inspector, "po_line_invoice_allocations", "ix_po_line_invoice_allocations_allocation_id", ["allocation_id"], unique=False)
    _create_index_if_missing(inspector, "po_line_invoice_allocations", "ix_po_line_invoice_allocations_po_id", ["po_id"], unique=False)
    _create_index_if_missing(inspector, "po_line_invoice_allocations", "ix_po_line_invoice_allocations_po_line_item_id", ["po_line_item_id"], unique=False)
    _create_index_if_missing(inspector, "po_line_invoice_allocations", "ix_po_line_invoice_allocations_invoice_line_id", ["invoice_line_id"], unique=False)

    # 5. supplier_invoice_swift_exceptions
    if "supplier_invoice_swift_exceptions" not in existing_tables:
        op.create_table(
            "supplier_invoice_swift_exceptions",
            sa.Column("exception_id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("invoice_id", sa.Integer(), nullable=False),
            sa.Column("import_file_id", sa.Integer(), nullable=True),
            sa.Column("invoice_amount_fx", sa.Numeric(precision=14, scale=2), nullable=False),
            sa.Column("swift_amount_fx", sa.Numeric(precision=14, scale=2), nullable=False),
            sa.Column("difference_fx", sa.Numeric(precision=14, scale=2), nullable=False),
            sa.Column("currency_code", sa.String(length=3), nullable=False),
            sa.Column("reason", sa.Text(), nullable=False),
            sa.Column("attachment_path", sa.String(length=500), nullable=False),
            sa.Column("invoice_created_by", sa.String(length=100), nullable=False),
            sa.Column("approved_by", sa.String(length=100), nullable=False),
            sa.Column("approved_at", sa.DateTime(), nullable=False),
            sa.Column("alert_notification_id", sa.Integer(), nullable=True),
            sa.Column("is_active", sa.Boolean(), server_default=sa.text("1"), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("created_by", sa.String(length=100), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("updated_by", sa.String(length=100), nullable=True),
            sa.CheckConstraint("approved_by <> invoice_created_by", name="ck_sise_sod_approver_not_creator"),
            sa.ForeignKeyConstraint(["alert_notification_id"], ["system_notifications.notification_id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["import_file_id"], ["import_files.import_file_id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["invoice_id"], ["supplier_invoices.invoice_id"]),
            sa.PrimaryKeyConstraint("exception_id"),
        )
        inspector = sa.inspect(conn)
    _create_index_if_missing(inspector, "supplier_invoice_swift_exceptions", "ix_supplier_invoice_swift_exceptions_exception_id", ["exception_id"], unique=False)
    _create_index_if_missing(inspector, "supplier_invoice_swift_exceptions", "ix_supplier_invoice_swift_exceptions_invoice_id", ["invoice_id"], unique=False)
    _create_index_if_missing(inspector, "supplier_invoice_swift_exceptions", "ix_supplier_invoice_swift_exceptions_import_file_id", ["import_file_id"], unique=False)
    _create_index_if_missing(inspector, "supplier_invoice_swift_exceptions", "ix_supplier_invoice_swift_exceptions_alert_notification_id", ["alert_notification_id"], unique=False)
    _create_index_if_missing(inspector, "supplier_invoice_swift_exceptions", "ix_supplier_invoice_swift_exceptions_is_active", ["is_active"], unique=False)


def downgrade() -> None:
    """Revert DEC-EXT-06/07 Stage 2 supplier invoice tables cleanly."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    if "supplier_invoice_swift_exceptions" in existing_tables:
        for idx_name in (
            "ix_supplier_invoice_swift_exceptions_is_active",
            "ix_supplier_invoice_swift_exceptions_alert_notification_id",
            "ix_supplier_invoice_swift_exceptions_import_file_id",
            "ix_supplier_invoice_swift_exceptions_invoice_id",
            "ix_supplier_invoice_swift_exceptions_exception_id",
        ):
            _drop_index_if_exists(inspector, "supplier_invoice_swift_exceptions", idx_name)
        op.drop_table("supplier_invoice_swift_exceptions")

    if "po_line_invoice_allocations" in existing_tables:
        for idx_name in (
            "ix_po_line_invoice_allocations_invoice_line_id",
            "ix_po_line_invoice_allocations_po_line_item_id",
            "ix_po_line_invoice_allocations_po_id",
            "ix_po_line_invoice_allocations_allocation_id",
        ):
            _drop_index_if_exists(inspector, "po_line_invoice_allocations", idx_name)
        op.drop_table("po_line_invoice_allocations")

    if "supplier_invoice_charges" in existing_tables:
        for idx_name in (
            "ix_supplier_invoice_charges_invoice_id",
            "ix_supplier_invoice_charges_charge_id",
        ):
            _drop_index_if_exists(inspector, "supplier_invoice_charges", idx_name)
        op.drop_table("supplier_invoice_charges")

    if "supplier_invoice_lines" in existing_tables:
        for idx_name in (
            "ix_supplier_invoice_lines_catalog_id",
            "ix_supplier_invoice_lines_master_item_id",
            "ix_supplier_invoice_lines_invoice_id",
            "ix_supplier_invoice_lines_invoice_line_id",
        ):
            _drop_index_if_exists(inspector, "supplier_invoice_lines", idx_name)
        op.drop_table("supplier_invoice_lines")

    if "supplier_invoices" in existing_tables:
        for idx_name in (
            "uq_supplier_invoice_active_number",
            "idx_sup_inv_import_file",
            "idx_sup_inv_ledger",
            "ix_supplier_invoices_is_active",
            "ix_supplier_invoices_approval_status",
            "ix_supplier_invoices_parent_proforma_invoice_id",
            "ix_supplier_invoices_supersedes_invoice_id",
            "ix_supplier_invoices_normalized_invoice_number",
            "ix_supplier_invoices_import_file_id",
            "ix_supplier_invoices_beneficiary_supplier_id",
            "ix_supplier_invoices_supplier_id",
            "ix_supplier_invoices_source_version_id",
            "ix_supplier_invoices_document_id",
            "ix_supplier_invoices_invoice_id",
        ):
            _drop_index_if_exists(inspector, "supplier_invoices", idx_name)
        op.drop_table("supplier_invoices")
