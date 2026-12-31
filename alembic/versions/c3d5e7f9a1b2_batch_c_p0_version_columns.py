"""Add optimistic locking version column to remaining 9 P0 tables (Batch C).

Revision ID: c3d5e7f9a1b2
Revises: f2a4c6e8b0d1
Create Date: 2026-12-31
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c3d5e7f9a1b2"
down_revision: Union[str, Sequence[str], None] = "f2a4c6e8b0d1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

P0_BATCH_C_TABLES: tuple[str, ...] = (
    "customs_clearance_records",
    "clearance_expense_invoices",
    "customs_declaration_adjustments",
    "acid_registration_sessions",
    "banking_document_sessions",
    "customs_declaration_drafts",
    "bank_form4_records",
    "clearance_advance_payments",
    "file_closure_records",
)


def _existing_columns(conn: sa.Connection, table_name: str) -> set[str]:
    return {c["name"].lower() for c in sa.inspect(conn).get_columns(table_name)}


def upgrade() -> None:
    conn = op.get_bind()
    tables = set(sa.inspect(conn).get_table_names())
    for table_name in P0_BATCH_C_TABLES:
        if table_name not in tables:
            continue
        if "version" not in _existing_columns(conn, table_name):
            op.add_column(
                table_name,
                sa.Column(
                    "version",
                    sa.Integer(),
                    nullable=False,
                    server_default=sa.text("1"),
                ),
            )


def downgrade() -> None:
    conn = op.get_bind()
    tables = set(sa.inspect(conn).get_table_names())
    for table_name in reversed(P0_BATCH_C_TABLES):
        if table_name not in tables:
            continue
        if "version" in _existing_columns(conn, table_name):
            op.drop_column(table_name, "version")
