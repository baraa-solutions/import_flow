"""support local importer and foreign exporter in import_companies

Revision ID: f5a6b7c8d9e0
Revises: e8c2a4f6d1b3
Create Date: 2026-11-18 16:00:00.000000

Adds:
- import_companies.entity_type: discriminator for 'LOCAL_IMPORTER' or 'FOREIGN_EXPORTER'
Makes nullable for foreign exporters:
- importer_id
- importer_id_expiry
- vat_id
- vat_id_expiry
- registration_number
- registration_expiry
Drops obsolete column:
- foreign_exporter_registration_type
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f5a6b7c8d9e0'
down_revision: Union[str, Sequence[str], None] = 'e8c2a4f6d1b3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = set(inspector.get_table_names())

    if "import_companies" in tables:
        existing_cols = {c["name"].lower() for c in inspector.get_columns("import_companies")}
        with op.batch_alter_table("import_companies") as batch_op:
            if "entity_type" not in existing_cols:
                batch_op.add_column(
                    sa.Column(
                        "entity_type",
                        sa.String(length=20),
                        nullable=False,
                        server_default="LOCAL_IMPORTER",
                    )
                )
            if "foreign_exporter_registration_type" in existing_cols:
                batch_op.drop_column("foreign_exporter_registration_type")  # safe-drop-approved

            batch_op.alter_column("importer_id", existing_type=sa.String(length=100), nullable=True)
            batch_op.alter_column("importer_id_expiry", existing_type=sa.Date(), nullable=True)
            batch_op.alter_column("vat_id", existing_type=sa.String(length=100), nullable=True)
            batch_op.alter_column("vat_id_expiry", existing_type=sa.Date(), nullable=True)
            batch_op.alter_column("registration_number", existing_type=sa.String(length=100), nullable=True)
            batch_op.alter_column("registration_expiry", existing_type=sa.Date(), nullable=True)


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = set(inspector.get_table_names())

    if "import_companies" in tables:
        existing_cols = {c["name"].lower() for c in inspector.get_columns("import_companies")}
        with op.batch_alter_table("import_companies") as batch_op:
            if "entity_type" in existing_cols:
                batch_op.drop_column("entity_type")
            if "foreign_exporter_registration_type" not in existing_cols:
                batch_op.add_column(
                    sa.Column("foreign_exporter_registration_type", sa.String(length=100), nullable=True)
                )
