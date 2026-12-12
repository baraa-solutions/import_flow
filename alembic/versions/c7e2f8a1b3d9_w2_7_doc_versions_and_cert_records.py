"""W2.7 add shipment_document_versions and certificate_records tables

Revision ID: c7e2f8a1b3d9
Revises: a1b2c3d4e5f7
Create Date: 2026-12-12 20:00:00.000000

- G-36: Add `shipment_document_versions` table for general binary document versioning & rollback.
- G-39: Add `certificate_records` table for the Unified Certificates Center.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "c7e2f8a1b3d9"
down_revision: Union[str, Sequence[str], None] = "a1b2c3d4e5f7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = set(inspector.get_table_names())

    if "shipment_document_versions" not in tables:
        op.create_table(
            "shipment_document_versions",
            sa.Column("version_id", sa.Integer(), primary_key=True, autoincrement=True, nullable=False),
            sa.Column(
                "document_id",
                sa.Integer(),
                sa.ForeignKey("shipment_document_items.document_id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("version_number", sa.Integer(), nullable=False),
            sa.Column("file_name", sa.String(length=255), nullable=False),
            sa.Column("file_path", sa.String(length=500), nullable=False),
            sa.Column("file_size_bytes", sa.Integer(), nullable=False, server_default=sa.text("0")),
            sa.Column("content_type", sa.String(length=120), nullable=True),
            sa.Column("sha256_hash", sa.String(length=64), nullable=True),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("is_current", sa.Boolean(), nullable=False, server_default=sa.text("1")),
            sa.Column("restored_from_version_id", sa.Integer(), nullable=True),
            sa.Column("uploaded_by", sa.String(length=100), nullable=True),
            sa.Column("uploaded_at", sa.DateTime(), nullable=False),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("1")),
            sa.UniqueConstraint("document_id", "version_number", name="uq_shipment_doc_version_num"),
        )
        op.create_index("ix_shipment_document_versions_version_id", "shipment_document_versions", ["version_id"])
        op.create_index("ix_shipment_document_versions_document_id", "shipment_document_versions", ["document_id"])
        op.create_index("ix_shipment_document_versions_is_current", "shipment_document_versions", ["is_current"])
        op.create_index("ix_shipment_document_versions_is_active", "shipment_document_versions", ["is_active"])
        op.create_index(
            "ix_shipment_doc_versions_doc_current",
            "shipment_document_versions",
            ["document_id", "is_current"],
        )

    if "certificate_records" not in tables:
        op.create_table(
            "certificate_records",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True, nullable=False),
            sa.Column("certificate_code", sa.String(length=50), nullable=False, unique=True),
            sa.Column("certificate_type", sa.String(length=50), nullable=False),
            sa.Column("certificate_number", sa.String(length=120), nullable=False),
            sa.Column("title", sa.String(length=255), nullable=True),
            sa.Column("issuing_body", sa.String(length=200), nullable=True),
            sa.Column("holder_type", sa.String(length=30), nullable=False, server_default="COMPANY"),
            sa.Column(
                "company_id",
                sa.Integer(),
                sa.ForeignKey("import_companies.company_id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column(
                "supplier_id",
                sa.Integer(),
                sa.ForeignKey("suppliers.supplier_id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column(
                "import_file_id",
                sa.Integer(),
                sa.ForeignKey("import_files.import_file_id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("issue_date", sa.Date(), nullable=True),
            sa.Column("expiry_date", sa.Date(), nullable=True),
            sa.Column("document_url", sa.String(length=500), nullable=True),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("1")),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("created_by", sa.String(length=100), nullable=True),
            sa.Column("updated_by", sa.String(length=100), nullable=True),
        )
        op.create_index("ix_certificate_records_id", "certificate_records", ["id"])
        op.create_index("ix_certificate_records_certificate_code", "certificate_records", ["certificate_code"], unique=True)
        op.create_index("ix_certificate_records_certificate_type", "certificate_records", ["certificate_type"])
        op.create_index("ix_certificate_records_certificate_number", "certificate_records", ["certificate_number"])
        op.create_index("ix_certificate_records_holder_type", "certificate_records", ["holder_type"])
        op.create_index("ix_certificate_records_company_id", "certificate_records", ["company_id"])
        op.create_index("ix_certificate_records_supplier_id", "certificate_records", ["supplier_id"])
        op.create_index("ix_certificate_records_import_file_id", "certificate_records", ["import_file_id"])
        op.create_index("ix_certificate_records_expiry_date", "certificate_records", ["expiry_date"])
        op.create_index("ix_certificate_records_is_active", "certificate_records", ["is_active"])
        op.create_index(
            "ix_certificate_records_type_expiry",
            "certificate_records",
            ["certificate_type", "expiry_date"],
        )


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = set(inspector.get_table_names())

    if "certificate_records" in tables:
        op.drop_table("certificate_records")
    if "shipment_document_versions" in tables:
        op.drop_table("shipment_document_versions")
