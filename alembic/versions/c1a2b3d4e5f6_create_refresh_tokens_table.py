"""create refresh_tokens table

Revision ID: c1a2b3d4e5f6
Revises: 31d07e809725
Create Date: 2026-11-22 13:30:00.000000

R-01: Persistent Refresh Token & Rotation Registry
Tracks token hashes, expiration, revocation, family lineage, and rotation chains.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c1a2b3d4e5f6'
down_revision: Union[str, Sequence[str], None] = '31d07e809725'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = set(inspector.get_table_names())

    if "refresh_tokens" not in tables:
        op.create_table(
            "refresh_tokens",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True, nullable=False),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False),
            sa.Column("token_hash", sa.String(length=64), nullable=False),
            sa.Column("family_id", sa.String(length=36), nullable=False),
            sa.Column("expires_at", sa.DateTime(), nullable=False),
            sa.Column("revoked_at", sa.DateTime(), nullable=True),
            sa.Column("replaced_by", sa.String(length=64), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("created_by_ip", sa.String(length=50), nullable=True),
        )
        op.create_index("ix_refresh_tokens_user_id", "refresh_tokens", ["user_id"])
        op.create_index("ix_refresh_tokens_token_hash", "refresh_tokens", ["token_hash"], unique=True)
        op.create_index("ix_refresh_tokens_family_id", "refresh_tokens", ["family_id"])
        op.create_index("ix_refresh_tokens_expires_at", "refresh_tokens", ["expires_at"])
        op.create_index("ix_refresh_tokens_revoked_at", "refresh_tokens", ["revoked_at"])
        op.create_index("ix_refresh_tokens_family_revoked", "refresh_tokens", ["family_id", "revoked_at"])
        op.create_index("ix_refresh_tokens_hash_expires", "refresh_tokens", ["token_hash", "expires_at"])


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = set(inspector.get_table_names())

    if "refresh_tokens" in tables:
        op.drop_table("refresh_tokens")
