"""add po_linkage_enforced to import_files

Revision ID: g1a2b3c4d5e6
Revises: f9a1b2c3d4e5
Create Date: 2026-12-12 19:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "g1a2b3c4d5e6"
down_revision: Union[str, Sequence[str], None] = "8dc741adca85"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add po_linkage_enforced flag (default 0 for legacy pre-rule files) to import_files."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    if "import_files" in existing_tables:
        columns = {col["name"].lower() for col in inspector.get_columns("import_files")}
        if "po_linkage_enforced" not in columns:
            op.add_column(
                "import_files",
                sa.Column("po_linkage_enforced", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            )


def downgrade() -> None:
    """Drop po_linkage_enforced column from import_files."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    if "import_files" in existing_tables:
        columns = {col["name"].lower() for col in inspector.get_columns("import_files")}
        if "po_linkage_enforced" in columns:
            op.execute("ALTER TABLE import_files DROP COLUMN po_linkage_enforced")
