"""Single active session columns on users (Batch B / item #5 part a).

Revision ID: f2a4c6e8b0d1
Revises: d9f1b3c5e7a9
Create Date: 2026-12-31
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f2a4c6e8b0d1"
down_revision: Union[str, Sequence[str], None] = "d9f1b3c5e7a9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TABLE = "users"
_INDEX = "ix_users_active_session_id"
_RT_TABLE = "refresh_tokens"
_RT_INDEX = "ix_refresh_tokens_session_id"


def _existing_columns(conn: sa.Connection, table_name: str) -> set[str]:
    return {c["name"] for c in sa.inspect(conn).get_columns(table_name)}


def _existing_indexes(conn: sa.Connection, table_name: str) -> set[str]:
    return {idx["name"] for idx in sa.inspect(conn).get_indexes(table_name)}


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = set(inspector.get_table_names())
    if _TABLE in tables:
        cols = _existing_columns(conn, _TABLE)
        if "active_session_id" not in cols:
            op.add_column(_TABLE, sa.Column("active_session_id", sa.String(length=64), nullable=True))
        if "active_device_name" not in cols:
            op.add_column(_TABLE, sa.Column("active_device_name", sa.String(length=200), nullable=True))
        if "active_login_at" not in cols:
            op.add_column(_TABLE, sa.Column("active_login_at", sa.DateTime(), nullable=True))
        if "active_last_seen_at" not in cols:
            op.add_column(_TABLE, sa.Column("active_last_seen_at", sa.DateTime(), nullable=True))

        indexes = _existing_indexes(conn, _TABLE)
        if _INDEX not in indexes:
            op.create_index(_INDEX, _TABLE, ["active_session_id"], unique=False)

    if _RT_TABLE in tables:
        rt_cols = _existing_columns(conn, _RT_TABLE)
        if "session_id" not in rt_cols:
            op.add_column(_RT_TABLE, sa.Column("session_id", sa.String(length=64), nullable=True))
        rt_indexes = _existing_indexes(conn, _RT_TABLE)
        if _RT_INDEX not in rt_indexes:
            op.create_index(_RT_INDEX, _RT_TABLE, ["session_id"], unique=False)


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = set(inspector.get_table_names())
    if _RT_TABLE in tables:
        rt_indexes = _existing_indexes(conn, _RT_TABLE)
        if _RT_INDEX in rt_indexes:
            op.drop_index(_RT_INDEX, table_name=_RT_TABLE)
        rt_cols = _existing_columns(conn, _RT_TABLE)
        if "session_id" in rt_cols:
            op.drop_column(_RT_TABLE, "session_id")

    if _TABLE in tables:
        indexes = _existing_indexes(conn, _TABLE)
        if _INDEX in indexes:
            op.drop_index(_INDEX, table_name=_TABLE)

        cols = _existing_columns(conn, _TABLE)
        for col_name in (
            "active_last_seen_at",
            "active_login_at",
            "active_device_name",
            "active_session_id",
        ):
            if col_name in cols:
                op.drop_column(_TABLE, col_name)
