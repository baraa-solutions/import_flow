"""batch1 stage4 delivery notes and delivery note lines

Revision ID: b6c9d2e5f7a1
Revises: a5b8c1d4e6f0
Create Date: 2026-12-27 21:15:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "b6c9d2e5f7a1"
down_revision: Union[str, Sequence[str], None] = "a5b8c1d4e6f0"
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
    """Create DEC-EXT-06/07 Stage 4 delivery note tables (additive, idempotent)."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    # 1. delivery_notes
    if "delivery_notes" not in existing_tables:
        op.create_table(
            "delivery_notes",
            sa.Column("delivery_note_id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("document_id", sa.Integer(), nullable=True),
            sa.Column("source_version_id", sa.Integer(), nullable=True),
            sa.Column("supplier_id", sa.Integer(), nullable=True),
            sa.Column("import_file_id", sa.Integer(), nullable=True),
            sa.Column("dn_number", sa.String(length=100), nullable=True),
            sa.Column("dn_date", sa.Date(), nullable=True),
            sa.Column("received_at_location", sa.String(length=200), nullable=True),
            sa.Column("status", sa.String(length=20), server_default=sa.text("'DRAFT'"), nullable=False),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
            sa.Column("is_active", sa.Boolean(), server_default=sa.text("1"), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("created_by", sa.String(length=100), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("updated_by", sa.String(length=100), nullable=True),
            sa.CheckConstraint(
                "status IN ('DRAFT','CONFIRMED','SUPERSEDED','CANCELLED')",
                name="ck_dn_status",
            ),
            sa.ForeignKeyConstraint(["document_id"], ["import_supplier_documents.document_id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["import_file_id"], ["import_files.import_file_id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["source_version_id"], ["import_supplier_document_versions.version_id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["supplier_id"], ["suppliers.supplier_id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("delivery_note_id"),
        )
        inspector = sa.inspect(conn)
    for idx_name, cols in (
        ("ix_delivery_notes_delivery_note_id", ["delivery_note_id"]),
        ("ix_delivery_notes_document_id", ["document_id"]),
        ("ix_delivery_notes_source_version_id", ["source_version_id"]),
        ("ix_delivery_notes_supplier_id", ["supplier_id"]),
        ("ix_delivery_notes_import_file_id", ["import_file_id"]),
        ("ix_delivery_notes_dn_number", ["dn_number"]),
        ("ix_delivery_notes_status", ["status"]),
        ("ix_delivery_notes_is_active", ["is_active"]),
        ("idx_dn_import_file_status", ["import_file_id", "status"]),
        ("idx_dn_supplier_number", ["supplier_id", "dn_number"]),
    ):
        _create_index_if_missing(inspector, "delivery_notes", idx_name, cols, unique=False)

    # 2. delivery_note_lines (handling_unit_id FK uses ON DELETE RESTRICT, consistent with PR-1C)
    if "delivery_note_lines" not in existing_tables:
        op.create_table(
            "delivery_note_lines",
            sa.Column("dn_line_id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("delivery_note_id", sa.Integer(), nullable=False),
            sa.Column("line_no", sa.Integer(), nullable=False),
            sa.Column("invoice_line_id", sa.Integer(), nullable=True),
            sa.Column("po_line_item_id", sa.Integer(), nullable=True),
            sa.Column("handling_unit_id", sa.Integer(), nullable=True),
            sa.Column("delivered_qty", sa.Numeric(precision=14, scale=4), nullable=False),
            sa.Column("uom_code", sa.String(length=30), nullable=False),
            sa.Column("lot_number", sa.String(length=100), nullable=True),
            sa.Column("dye_lot_number", sa.String(length=100), nullable=True),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("created_by", sa.String(length=100), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("updated_by", sa.String(length=100), nullable=True),
            sa.CheckConstraint("line_no > 0", name="ck_dnl_line_no_pos"),
            sa.CheckConstraint("delivered_qty > 0", name="ck_dnl_delivered_qty_pos"),
            sa.ForeignKeyConstraint(["delivery_note_id"], ["delivery_notes.delivery_note_id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["handling_unit_id"], ["handling_units.handling_unit_id"], ondelete="RESTRICT"),
            sa.ForeignKeyConstraint(["invoice_line_id"], ["supplier_invoice_lines.invoice_line_id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["po_line_item_id"], ["po_line_items.item_id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("dn_line_id"),
            sa.UniqueConstraint("delivery_note_id", "line_no", name="uq_dnl_delivery_note_line_no"),
        )
        inspector = sa.inspect(conn)
    for idx_name, cols in (
        ("ix_delivery_note_lines_dn_line_id", ["dn_line_id"]),
        ("ix_delivery_note_lines_delivery_note_id", ["delivery_note_id"]),
        ("ix_delivery_note_lines_invoice_line_id", ["invoice_line_id"]),
        ("ix_delivery_note_lines_po_line_item_id", ["po_line_item_id"]),
        ("ix_delivery_note_lines_handling_unit_id", ["handling_unit_id"]),
    ):
        _create_index_if_missing(inspector, "delivery_note_lines", idx_name, cols, unique=False)


def downgrade() -> None:
    """Revert DEC-EXT-06/07 Stage 4 delivery note tables cleanly."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    if "delivery_note_lines" in existing_tables:
        for idx_name in (
            "ix_delivery_note_lines_handling_unit_id",
            "ix_delivery_note_lines_po_line_item_id",
            "ix_delivery_note_lines_invoice_line_id",
            "ix_delivery_note_lines_delivery_note_id",
            "ix_delivery_note_lines_dn_line_id",
        ):
            _drop_index_if_exists(inspector, "delivery_note_lines", idx_name)
        op.drop_table("delivery_note_lines")

    if "delivery_notes" in existing_tables:
        for idx_name in (
            "idx_dn_supplier_number",
            "idx_dn_import_file_status",
            "ix_delivery_notes_is_active",
            "ix_delivery_notes_status",
            "ix_delivery_notes_dn_number",
            "ix_delivery_notes_import_file_id",
            "ix_delivery_notes_supplier_id",
            "ix_delivery_notes_source_version_id",
            "ix_delivery_notes_document_id",
            "ix_delivery_notes_delivery_note_id",
        ):
            _drop_index_if_exists(inspector, "delivery_notes", idx_name)
        op.drop_table("delivery_notes")
