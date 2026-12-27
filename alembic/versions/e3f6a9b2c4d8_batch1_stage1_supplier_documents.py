"""batch1 stage1 supplier documents, versions, aliases, material codes, uom conversions, and catalog hygiene columns

Revision ID: e3f6a9b2c4d8
Revises: d2e5f8a1b3c7
Create Date: 2026-12-27 16:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "e3f6a9b2c4d8"
down_revision: Union[str, Sequence[str], None] = "d2e5f8a1b3c7"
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
    """Create DEC-EXT-06/07 Stage 1 tables and add nullable hygiene columns to item_supplier_catalog."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    # 1. import_supplier_documents
    if "import_supplier_documents" not in existing_tables:
        op.create_table(
            "import_supplier_documents",
            sa.Column("document_id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("document_uid", sa.String(length=64), nullable=False),
            sa.Column("supplier_id", sa.Integer(), nullable=True),
            sa.Column("import_file_id", sa.Integer(), nullable=True),
            sa.Column("doc_category", sa.String(length=30), nullable=False),
            sa.Column("external_doc_number", sa.String(length=100), nullable=True),
            sa.Column("current_version_id", sa.Integer(), nullable=True),
            sa.Column(
                "lifecycle_status",
                sa.String(length=30),
                server_default=sa.text("'DRAFT'"),
                nullable=False,
            ),
            sa.Column(
                "version",
                sa.Integer(),
                server_default=sa.text("1"),
                nullable=False,
            ),
            sa.Column(
                "is_active",
                sa.Boolean(),
                server_default=sa.text("1"),
                nullable=False,
            ),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("created_by", sa.String(length=100), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("updated_by", sa.String(length=100), nullable=True),
            sa.CheckConstraint(
                "doc_category IN ('PROFORMA','COMMERCIAL','FINAL','CREDIT_NOTE','DEBIT_NOTE','PACKING_LIST','DELIVERY_NOTE','OTHER')",
                name="ck_isd_doc_category",
            ),
            sa.CheckConstraint(
                "lifecycle_status IN ('DRAFT','ACTIVE','SUPERSEDED','ARCHIVED')",
                name="ck_isd_lifecycle_status",
            ),
            sa.ForeignKeyConstraint(
                ["import_file_id"],
                ["import_files.import_file_id"],
                ondelete="SET NULL",
            ),
            sa.ForeignKeyConstraint(
                ["supplier_id"],
                ["suppliers.supplier_id"],
                ondelete="SET NULL",
            ),
            sa.PrimaryKeyConstraint("document_id"),
            sa.UniqueConstraint("document_uid", name="uq_import_supplier_documents_document_uid"),
        )
        inspector = sa.inspect(conn)
    _create_index_if_missing(inspector, "import_supplier_documents", "ix_import_supplier_documents_document_id", ["document_id"], unique=False)
    _create_index_if_missing(inspector, "import_supplier_documents", "ix_import_supplier_documents_document_uid", ["document_uid"], unique=True)
    _create_index_if_missing(inspector, "import_supplier_documents", "ix_import_supplier_documents_supplier_id", ["supplier_id"], unique=False)
    _create_index_if_missing(inspector, "import_supplier_documents", "ix_import_supplier_documents_import_file_id", ["import_file_id"], unique=False)
    _create_index_if_missing(inspector, "import_supplier_documents", "ix_import_supplier_documents_external_doc_number", ["external_doc_number"], unique=False)
    _create_index_if_missing(inspector, "import_supplier_documents", "ix_import_supplier_documents_current_version_id", ["current_version_id"], unique=False)
    _create_index_if_missing(inspector, "import_supplier_documents", "ix_import_supplier_documents_is_active", ["is_active"], unique=False)
    _create_index_if_missing(inspector, "import_supplier_documents", "idx_isd_file_cat", ["import_file_id", "doc_category"], unique=False)
    _create_index_if_missing(inspector, "import_supplier_documents", "idx_isd_sup_num", ["supplier_id", "external_doc_number"], unique=False)

    # 2. import_supplier_document_versions (append-only)
    if "import_supplier_document_versions" not in existing_tables:
        op.create_table(
            "import_supplier_document_versions",
            sa.Column("version_id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("document_id", sa.Integer(), nullable=False),
            sa.Column("version_no", sa.Integer(), nullable=False),
            sa.Column("file_storage_path", sa.String(length=500), nullable=True),
            sa.Column("file_sha256", sa.CHAR(length=64), nullable=True),
            sa.Column("source_channel", sa.String(length=30), nullable=False),
            sa.Column("mime_type", sa.String(length=100), nullable=True),
            sa.Column("page_count", sa.Integer(), nullable=True),
            sa.Column("parser_name", sa.String(length=80), nullable=True),
            sa.Column("parser_version", sa.String(length=40), nullable=True),
            sa.Column("extraction_warnings_json", sa.JSON(), nullable=True),
            sa.Column(
                "requires_review",
                sa.Boolean(),
                server_default=sa.text("0"),
                nullable=False,
            ),
            sa.Column("extraction_provenance_json", sa.JSON(), nullable=True),
            sa.Column("supersedes_version_id", sa.Integer(), nullable=True),
            sa.Column(
                "review_status",
                sa.String(length=30),
                server_default=sa.text("'PENDING'"),
                nullable=False,
            ),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("created_by", sa.String(length=100), nullable=True),
            sa.CheckConstraint(
                "source_channel IN ('MANUAL_UPLOAD','SMART_EXTRACT','EMAIL','CARGOX','LEGACY_BACKFILL')",
                name="ck_isdv_source_channel",
            ),
            sa.CheckConstraint(
                "review_status IN ('PENDING','NEEDS_REVIEW','APPROVED','REJECTED')",
                name="ck_isdv_review_status",
            ),
            sa.ForeignKeyConstraint(
                ["document_id"],
                ["import_supplier_documents.document_id"],
                ondelete="CASCADE",
            ),
            sa.ForeignKeyConstraint(
                ["supersedes_version_id"],
                ["import_supplier_document_versions.version_id"],
                ondelete="SET NULL",
            ),
            sa.PrimaryKeyConstraint("version_id"),
            sa.UniqueConstraint("document_id", "version_no", name="uq_isdv_document_version_no"),
        )
        inspector = sa.inspect(conn)
    _create_index_if_missing(inspector, "import_supplier_document_versions", "ix_import_supplier_document_versions_version_id", ["version_id"], unique=False)
    _create_index_if_missing(inspector, "import_supplier_document_versions", "ix_import_supplier_document_versions_document_id", ["document_id"], unique=False)
    _create_index_if_missing(inspector, "import_supplier_document_versions", "ix_import_supplier_document_versions_file_sha256", ["file_sha256"], unique=False)
    _create_index_if_missing(inspector, "import_supplier_document_versions", "idx_isdv_doc_ver", ["document_id", "version_no"], unique=False)

    # 3. supplier_code_aliases
    if "supplier_code_aliases" not in existing_tables:
        op.create_table(
            "supplier_code_aliases",
            sa.Column("alias_id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("catalog_id", sa.Integer(), nullable=False),
            sa.Column("supplier_id", sa.Integer(), nullable=False),
            sa.Column("alias_code", sa.String(length=100), nullable=False),
            sa.Column("normalized_alias_code", sa.String(length=100), nullable=False),
            sa.Column("code_role", sa.String(length=30), nullable=False),
            sa.Column(
                "version",
                sa.Integer(),
                server_default=sa.text("1"),
                nullable=False,
            ),
            sa.Column(
                "is_active",
                sa.Boolean(),
                server_default=sa.text("1"),
                nullable=False,
            ),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("created_by", sa.String(length=100), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("updated_by", sa.String(length=100), nullable=True),
            sa.CheckConstraint(
                "code_role IN ('ERP','SUPPLIER','CUSTOMS','BUYER','BARCODE','LEGACY')",
                name="ck_sca_code_role",
            ),
            sa.ForeignKeyConstraint(
                ["catalog_id"],
                ["item_supplier_catalog.catalog_id"],
                ondelete="CASCADE",
            ),
            sa.ForeignKeyConstraint(
                ["supplier_id"],
                ["suppliers.supplier_id"],
                ondelete="CASCADE",
            ),
            sa.PrimaryKeyConstraint("alias_id"),
        )
        inspector = sa.inspect(conn)
    _create_index_if_missing(inspector, "supplier_code_aliases", "ix_supplier_code_aliases_alias_id", ["alias_id"], unique=False)
    _create_index_if_missing(inspector, "supplier_code_aliases", "ix_supplier_code_aliases_catalog_id", ["catalog_id"], unique=False)
    _create_index_if_missing(inspector, "supplier_code_aliases", "ix_supplier_code_aliases_supplier_id", ["supplier_id"], unique=False)
    _create_index_if_missing(inspector, "supplier_code_aliases", "ix_supplier_code_aliases_normalized_alias_code", ["normalized_alias_code"], unique=False)
    _create_index_if_missing(inspector, "supplier_code_aliases", "ix_supplier_code_aliases_is_active", ["is_active"], unique=False)
    _create_index_if_missing(
        inspector,
        "supplier_code_aliases",
        "uq_supplier_code_aliases_active",
        ["supplier_id", "normalized_alias_code"],
        unique=True,
        sqlite_where=sa.text("is_active = 1"),
        postgresql_where=sa.text("is_active = true"),
    )

    # 4. supplier_material_codes
    if "supplier_material_codes" not in existing_tables:
        op.create_table(
            "supplier_material_codes",
            sa.Column("material_code_id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("supplier_id", sa.Integer(), nullable=False),
            sa.Column("material_code", sa.String(length=100), nullable=False),
            sa.Column("normalized_material_code", sa.String(length=100), nullable=False),
            sa.Column("material_name_en", sa.String(length=200), nullable=True),
            sa.Column("material_name_ar", sa.String(length=200), nullable=True),
            sa.Column("color_code", sa.String(length=50), nullable=True),
            sa.Column("finish_notes", sa.String(length=300), nullable=True),
            sa.Column(
                "version",
                sa.Integer(),
                server_default=sa.text("1"),
                nullable=False,
            ),
            sa.Column(
                "is_active",
                sa.Boolean(),
                server_default=sa.text("1"),
                nullable=False,
            ),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("created_by", sa.String(length=100), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("updated_by", sa.String(length=100), nullable=True),
            sa.ForeignKeyConstraint(
                ["supplier_id"],
                ["suppliers.supplier_id"],
                ondelete="CASCADE",
            ),
            sa.PrimaryKeyConstraint("material_code_id"),
        )
        inspector = sa.inspect(conn)
    _create_index_if_missing(inspector, "supplier_material_codes", "ix_supplier_material_codes_material_code_id", ["material_code_id"], unique=False)
    _create_index_if_missing(inspector, "supplier_material_codes", "ix_supplier_material_codes_supplier_id", ["supplier_id"], unique=False)
    _create_index_if_missing(inspector, "supplier_material_codes", "ix_supplier_material_codes_normalized_material_code", ["normalized_material_code"], unique=False)
    _create_index_if_missing(inspector, "supplier_material_codes", "ix_supplier_material_codes_is_active", ["is_active"], unique=False)
    _create_index_if_missing(
        inspector,
        "supplier_material_codes",
        "uq_supplier_material_codes_active",
        ["supplier_id", "normalized_material_code"],
        unique=True,
        sqlite_where=sa.text("is_active = 1"),
        postgresql_where=sa.text("is_active = true"),
    )

    # 5. item_uom_conversions
    if "item_uom_conversions" not in existing_tables:
        op.create_table(
            "item_uom_conversions",
            sa.Column("conversion_id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("master_item_id", sa.Integer(), nullable=True),
            sa.Column("supplier_id", sa.Integer(), nullable=True),
            sa.Column("from_uom_code", sa.String(length=30), nullable=False),
            sa.Column("to_uom_code", sa.String(length=30), nullable=False),
            sa.Column("factor", sa.Numeric(precision=14, scale=6), nullable=False),
            sa.Column("source_note", sa.String(length=300), nullable=True),
            sa.Column(
                "is_verified",
                sa.Boolean(),
                server_default=sa.text("0"),
                nullable=False,
            ),
            sa.Column("effective_from", sa.Date(), nullable=True),
            sa.Column(
                "version",
                sa.Integer(),
                server_default=sa.text("1"),
                nullable=False,
            ),
            sa.Column(
                "is_active",
                sa.Boolean(),
                server_default=sa.text("1"),
                nullable=False,
            ),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("created_by", sa.String(length=100), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("updated_by", sa.String(length=100), nullable=True),
            sa.CheckConstraint("factor > 0", name="ck_iuc_factor_positive"),
            sa.ForeignKeyConstraint(
                ["master_item_id"],
                ["master_items.item_id"],
                ondelete="SET NULL",
            ),
            sa.ForeignKeyConstraint(
                ["supplier_id"],
                ["suppliers.supplier_id"],
                ondelete="SET NULL",
            ),
            sa.PrimaryKeyConstraint("conversion_id"),
        )
        inspector = sa.inspect(conn)
    _create_index_if_missing(inspector, "item_uom_conversions", "ix_item_uom_conversions_conversion_id", ["conversion_id"], unique=False)
    _create_index_if_missing(inspector, "item_uom_conversions", "ix_item_uom_conversions_master_item_id", ["master_item_id"], unique=False)
    _create_index_if_missing(inspector, "item_uom_conversions", "ix_item_uom_conversions_supplier_id", ["supplier_id"], unique=False)
    _create_index_if_missing(inspector, "item_uom_conversions", "ix_item_uom_conversions_is_active", ["is_active"], unique=False)

    # 6. Additive nullable columns on item_supplier_catalog (NO unique index on legacy dirty rows!)
    if "item_supplier_catalog" in existing_tables:
        cat_cols = {c["name"] for c in inspector.get_columns("item_supplier_catalog")}
        to_add = []
        if "normalized_supplier_item_code" not in cat_cols:
            to_add.append(sa.Column("normalized_supplier_item_code", sa.String(length=100), nullable=True))
        if "default_uom_code" not in cat_cols:
            to_add.append(sa.Column("default_uom_code", sa.String(length=30), nullable=True))
        if "price_basis_uom_code" not in cat_cols:
            to_add.append(sa.Column("price_basis_uom_code", sa.String(length=30), nullable=True))
        if "spec_variant_key" not in cat_cols:
            to_add.append(sa.Column("spec_variant_key", sa.String(length=100), nullable=True))
        if to_add:
            with op.batch_alter_table("item_supplier_catalog") as batch_op:
                for col in to_add:
                    batch_op.add_column(col)
            inspector = sa.inspect(conn)
        _create_index_if_missing(
            inspector,
            "item_supplier_catalog",
            "ix_item_supplier_catalog_normalized_supplier_item_code",
            ["normalized_supplier_item_code"],
            unique=False,
        )


def downgrade() -> None:
    """Revert DEC-EXT-06/07 Stage 1 schema changes cleanly."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    if "item_supplier_catalog" in existing_tables:
        _drop_index_if_exists(
            inspector,
            "item_supplier_catalog",
            "ix_item_supplier_catalog_normalized_supplier_item_code",
        )
        cat_cols = {c["name"] for c in inspector.get_columns("item_supplier_catalog")}
        drop_cols = [
            name
            for name in (
                "spec_variant_key",
                "price_basis_uom_code",
                "default_uom_code",
                "normalized_supplier_item_code",
            )
            if name in cat_cols
        ]
        if drop_cols:
            with op.batch_alter_table("item_supplier_catalog") as batch_op:
                for col_name in drop_cols:
                    batch_op.drop_column(col_name)

    if "item_uom_conversions" in existing_tables:
        for idx_name in (
            "ix_item_uom_conversions_is_active",
            "ix_item_uom_conversions_supplier_id",
            "ix_item_uom_conversions_master_item_id",
            "ix_item_uom_conversions_conversion_id",
        ):
            _drop_index_if_exists(inspector, "item_uom_conversions", idx_name)
        op.drop_table("item_uom_conversions")

    if "supplier_material_codes" in existing_tables:
        for idx_name in (
            "uq_supplier_material_codes_active",
            "ix_supplier_material_codes_is_active",
            "ix_supplier_material_codes_normalized_material_code",
            "ix_supplier_material_codes_supplier_id",
            "ix_supplier_material_codes_material_code_id",
        ):
            _drop_index_if_exists(inspector, "supplier_material_codes", idx_name)
        op.drop_table("supplier_material_codes")

    if "supplier_code_aliases" in existing_tables:
        for idx_name in (
            "uq_supplier_code_aliases_active",
            "ix_supplier_code_aliases_is_active",
            "ix_supplier_code_aliases_normalized_alias_code",
            "ix_supplier_code_aliases_supplier_id",
            "ix_supplier_code_aliases_catalog_id",
            "ix_supplier_code_aliases_alias_id",
        ):
            _drop_index_if_exists(inspector, "supplier_code_aliases", idx_name)
        op.drop_table("supplier_code_aliases")

    if "import_supplier_document_versions" in existing_tables:
        for idx_name in (
            "idx_isdv_doc_ver",
            "ix_import_supplier_document_versions_file_sha256",
            "ix_import_supplier_document_versions_document_id",
            "ix_import_supplier_document_versions_version_id",
        ):
            _drop_index_if_exists(inspector, "import_supplier_document_versions", idx_name)
        op.drop_table("import_supplier_document_versions")

    if "import_supplier_documents" in existing_tables:
        for idx_name in (
            "idx_isd_sup_num",
            "idx_isd_file_cat",
            "ix_import_supplier_documents_is_active",
            "ix_import_supplier_documents_current_version_id",
            "ix_import_supplier_documents_external_doc_number",
            "ix_import_supplier_documents_import_file_id",
            "ix_import_supplier_documents_supplier_id",
            "ix_import_supplier_documents_document_uid",
            "ix_import_supplier_documents_document_id",
        ):
            _drop_index_if_exists(inspector, "import_supplier_documents", idx_name)
        op.drop_table("import_supplier_documents")
