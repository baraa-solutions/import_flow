"""batch2_sequence_rules_coo_task

Revision ID: 31d07e809725
Revises: b4e8a1d7c2f0
Create Date: 2026-11-19 00:06:21.252590

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '31d07e809725'
down_revision: Union[str, Sequence[str], None] = '7a8b9c0d1e2f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema for Batch 2: Document sequence, COO completeness & proactive task."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = set(inspector.get_table_names())

    # 1. WP-2A: draft_bl_review_sessions on-board & issuance fields
    if "draft_bl_review_sessions" in tables:
        bl_cols = {c["name"].lower() for c in inspector.get_columns("draft_bl_review_sessions")}
        with op.batch_alter_table("draft_bl_review_sessions") as batch_op:
            if "shipped_on_board_date" not in bl_cols:
                batch_op.add_column(sa.Column("shipped_on_board_date", sa.Date(), nullable=True))
            if "bl_issue_date" not in bl_cols:
                batch_op.add_column(sa.Column("bl_issue_date", sa.Date(), nullable=True))
            if "bl_issue_place" not in bl_cols:
                batch_op.add_column(sa.Column("bl_issue_place", sa.String(length=150), nullable=True))
            if "pre_carriage_by" not in bl_cols:
                batch_op.add_column(sa.Column("pre_carriage_by", sa.String(length=150), nullable=True))
            if "final_destination" not in bl_cols:
                batch_op.add_column(sa.Column("final_destination", sa.String(length=150), nullable=True))
            if "originals_issued" not in bl_cols:
                batch_op.add_column(sa.Column("originals_issued", sa.Integer(), nullable=True))

    # 2. WP-2C-1: coo_review_sessions retrospective, Box 11/12 & completeness fields
    if "certificate_of_origin_review_sessions" in tables:
        coo_cols = {c["name"].lower() for c in inspector.get_columns("certificate_of_origin_review_sessions")}
        with op.batch_alter_table("certificate_of_origin_review_sessions") as batch_op:
            if "serial_number" not in coo_cols:
                batch_op.add_column(sa.Column("serial_number", sa.String(length=100), nullable=True))
            if "is_issued_retrospectively" not in coo_cols:
                batch_op.add_column(sa.Column("is_issued_retrospectively", sa.Boolean(), server_default="0", nullable=True))
            if "exporter_declaration_place" not in coo_cols:
                batch_op.add_column(sa.Column("exporter_declaration_place", sa.String(length=150), nullable=True))
            if "exporter_declaration_date" not in coo_cols:
                batch_op.add_column(sa.Column("exporter_declaration_date", sa.Date(), nullable=True))
            if "certifying_authority_place" not in coo_cols:
                batch_op.add_column(sa.Column("certifying_authority_place", sa.String(length=150), nullable=True))
            if "certification_date" not in coo_cols:
                batch_op.add_column(sa.Column("certification_date", sa.Date(), nullable=True))
            if "hs_code" not in coo_cols:
                batch_op.add_column(sa.Column("hs_code", sa.String(length=50), nullable=True))
            if "gross_weight_kg" not in coo_cols:
                batch_op.add_column(sa.Column("gross_weight_kg", sa.Float(), nullable=True))
            if "packages_count" not in coo_cols:
                batch_op.add_column(sa.Column("packages_count", sa.Integer(), nullable=True))
            if "acid_number" not in coo_cols:
                batch_op.add_column(sa.Column("acid_number", sa.String(length=50), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = set(inspector.get_table_names())

    if "certificate_of_origin_review_sessions" in tables:
        coo_cols = {c["name"].lower() for c in inspector.get_columns("certificate_of_origin_review_sessions")}
        with op.batch_alter_table("certificate_of_origin_review_sessions") as batch_op:
            for col in (
                "serial_number",
                "is_issued_retrospectively",
                "exporter_declaration_place",
                "exporter_declaration_date",
                "certifying_authority_place",
                "certification_date",
                "hs_code",
                "gross_weight_kg",
                "packages_count",
                "acid_number",
            ):
                if col in coo_cols:
                    batch_op.drop_column(col)

    if "draft_bl_review_sessions" in tables:
        bl_cols = {c["name"].lower() for c in inspector.get_columns("draft_bl_review_sessions")}
        with op.batch_alter_table("draft_bl_review_sessions") as batch_op:
            for col in (
                "shipped_on_board_date",
                "bl_issue_date",
                "bl_issue_place",
                "pre_carriage_by",
                "final_destination",
            ):
                if col in bl_cols:
                    batch_op.drop_column(col)
