"""add is_active to incoterm_responsibilities

Revision ID: f7c2e1a9d4b6
Revises: be26ad451c39
Create Date: 2026-12-27 03:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "f7c2e1a9d4b6"
down_revision: Union[str, Sequence[str], None] = "be26ad451c39"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add is_active soft-delete flag (default 1) to incoterm_responsibilities."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    if "incoterm_responsibilities" not in inspector.get_table_names():
        return
    columns = {col["name"].lower() for col in inspector.get_columns("incoterm_responsibilities")}
    if "is_active" not in columns:
        with op.batch_alter_table("incoterm_responsibilities") as batch_op:
            batch_op.add_column(
                sa.Column(
                    "is_active",
                    sa.Boolean(),
                    nullable=False,
                    server_default=sa.text("1"),
                )
            )


def downgrade() -> None:
    """Drop is_active column from incoterm_responsibilities."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    if "incoterm_responsibilities" not in inspector.get_table_names():
        return
    columns = {col["name"].lower() for col in inspector.get_columns("incoterm_responsibilities")}
    if "is_active" in columns:
        with op.batch_alter_table("incoterm_responsibilities") as batch_op:
            batch_op.drop_column("is_active")
