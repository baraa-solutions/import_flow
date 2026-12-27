"""create record_locks table for pessimistic edit locking

Revision ID: c1d4e7f2a8b5
Revises: f7c2e1a9d4b6
Create Date: 2026-12-27 08:40:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "c1d4e7f2a8b5"
down_revision: Union[str, Sequence[str], None] = "f7c2e1a9d4b6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create record_locks table and indexes idempotently."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    if "record_locks" in inspector.get_table_names():
        return

    op.create_table(
        "record_locks",
        sa.Column("lock_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("entity_type", sa.String(length=100), nullable=False),
        sa.Column("entity_id", sa.String(length=100), nullable=False),
        sa.Column("lock_token", sa.String(length=64), nullable=False),
        sa.Column("locked_by", sa.String(length=100), nullable=False),
        sa.Column("locked_by_name", sa.String(length=200), nullable=False),
        sa.Column("locked_at", sa.DateTime(), nullable=False),
        sa.Column("last_heartbeat_at", sa.DateTime(), nullable=False),
        sa.Column("last_activity_at", sa.DateTime(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("idle_warning_at", sa.DateTime(), nullable=False),
        sa.Column("idle_timeout_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("lock_id"),
        sa.UniqueConstraint("entity_type", "entity_id", name="uq_record_locks_entity"),
    )
    op.create_index("ix_record_locks_entity_type", "record_locks", ["entity_type"], unique=False)
    op.create_index("ix_record_locks_entity_id", "record_locks", ["entity_id"], unique=False)
    op.create_index("ix_record_locks_lock_token", "record_locks", ["lock_token"], unique=True)
    op.create_index("ix_record_locks_locked_by", "record_locks", ["locked_by"], unique=False)
    op.create_index("ix_record_locks_expires_at", "record_locks", ["expires_at"], unique=False)


def downgrade() -> None:
    """Drop record_locks table if it exists."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    if "record_locks" not in inspector.get_table_names():
        return

    existing_indexes = {idx["name"] for idx in inspector.get_indexes("record_locks")}
    for idx_name in (
        "ix_record_locks_expires_at",
        "ix_record_locks_locked_by",
        "ix_record_locks_lock_token",
        "ix_record_locks_entity_id",
        "ix_record_locks_entity_type",
    ):
        if idx_name in existing_indexes:
            op.drop_index(idx_name, table_name="record_locks")
    op.drop_table("record_locks")
