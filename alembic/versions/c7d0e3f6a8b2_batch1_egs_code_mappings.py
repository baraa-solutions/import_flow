"""batch1 optional EGS code mappings table (PR-1E)

Revision ID: c7d0e3f6a8b2
Revises: b6c9d2e5f7a1
Create Date: 2026-12-27 22:35:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "c7d0e3f6a8b2"
down_revision: Union[str, Sequence[str], None] = "b6c9d2e5f7a1"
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
    """Create optional non-blocking egs_code_mappings table (additive, idempotent)."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    if "egs_code_mappings" not in existing_tables:
        op.create_table(
            "egs_code_mappings",
            sa.Column("egs_mapping_id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("import_company_id", sa.Integer(), nullable=False),
            sa.Column("supplier_id", sa.Integer(), nullable=False),
            sa.Column("supplier_item_code", sa.String(length=100), nullable=False),
            sa.Column("normalized_item_code", sa.String(length=100), nullable=False),
            sa.Column("generated_egs_code", sa.String(length=150), nullable=True),
            sa.Column("final_egs_code", sa.String(length=150), nullable=True),
            # 10 exact EGS XLSX columns
            sa.Column("code_type", sa.String(length=20), nullable=True),
            sa.Column("item_code", sa.String(length=150), nullable=True),
            sa.Column("code_name", sa.String(length=300), nullable=True),
            sa.Column("code_name_2_ar", sa.String(length=300), nullable=True),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("description_ar", sa.Text(), nullable=True),
            sa.Column("active_from", sa.Date(), nullable=True),
            sa.Column("active_to", sa.Date(), nullable=True),
            sa.Column("gpc_item_linked", sa.String(length=100), nullable=True),
            sa.Column("egs_related_code", sa.String(length=150), nullable=True),
            # Tracking-only metadata
            sa.Column("tracking_status", sa.String(length=20), nullable=True),
            sa.Column("last_import_file_id", sa.Integer(), nullable=True),
            sa.Column("validation_warnings_json", sa.JSON(), nullable=True),
            # Concurrency / soft-delete / audit
            sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
            sa.Column("is_active", sa.Boolean(), server_default=sa.text("1"), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("created_by", sa.String(length=100), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("updated_by", sa.String(length=100), nullable=True),
            sa.CheckConstraint(
                "tracking_status IS NULL OR tracking_status IN ('SENT','APPROVED','REJECTED')",
                name="ck_egs_tracking_status",
            ),
            sa.ForeignKeyConstraint(["import_company_id"], ["import_companies.company_id"]),
            sa.ForeignKeyConstraint(["supplier_id"], ["suppliers.supplier_id"]),
            sa.ForeignKeyConstraint(["last_import_file_id"], ["import_files.import_file_id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("egs_mapping_id"),
        )
        inspector = sa.inspect(conn)

    for idx_name, cols in (
        ("ix_egs_code_mappings_egs_mapping_id", ["egs_mapping_id"]),
        ("ix_egs_code_mappings_import_company_id", ["import_company_id"]),
        ("ix_egs_code_mappings_supplier_id", ["supplier_id"]),
        ("ix_egs_code_mappings_normalized_item_code", ["normalized_item_code"]),
        ("ix_egs_code_mappings_last_import_file_id", ["last_import_file_id"]),
        ("ix_egs_code_mappings_tracking_status", ["tracking_status"]),
        ("ix_egs_code_mappings_is_active", ["is_active"]),
    ):
        _create_index_if_missing(inspector, "egs_code_mappings", idx_name, cols, unique=False)

    _create_index_if_missing(
        inspector,
        "egs_code_mappings",
        "uq_egs_company_supplier_item",
        ["import_company_id", "supplier_id", "supplier_item_code"],
        unique=True,
        sqlite_where=sa.text("is_active = 1"),
        postgresql_where=sa.text("is_active = true"),
    )


def downgrade() -> None:
    """Revert optional EGS code mappings table cleanly."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    if "egs_code_mappings" in existing_tables:
        for idx_name in (
            "uq_egs_company_supplier_item",
            "ix_egs_code_mappings_is_active",
            "ix_egs_code_mappings_tracking_status",
            "ix_egs_code_mappings_last_import_file_id",
            "ix_egs_code_mappings_normalized_item_code",
            "ix_egs_code_mappings_supplier_id",
            "ix_egs_code_mappings_import_company_id",
            "ix_egs_code_mappings_egs_mapping_id",
        ):
            _drop_index_if_exists(inspector, "egs_code_mappings", idx_name)
        op.drop_table("egs_code_mappings")
