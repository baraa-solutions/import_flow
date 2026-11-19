"""batch4_variants_words_marks

Revision ID: b4e8a1d7c2f0
Revises: f5a6b7c8d9e0
Create Date: 2026-11-18 23:55:00.000000

Adds:
- packing_list_item_variants table (WP-4G Packing List Color/Variant Breakdown)
- po_packing_reconciliation_sessions.amount_in_words (WP-4F Invoice Amount in Words)
- certificate_of_origin_review_sessions.marks_and_numbers (WP-4C COO Shipping Marks Box 6)
- Consolidates pending document sequence columns on certificate_of_origin_review_sessions and draft_bl_review_sessions
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b4e8a1d7c2f0'
down_revision: Union[str, Sequence[str], None] = 'f5a6b7c8d9e0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = set(inspector.get_table_names())

    # 1. WP-4G: Create packing_list_item_variants table
    if "packing_list_item_variants" not in tables:
        op.create_table(
            "packing_list_item_variants",
            sa.Column("variant_id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("item_id", sa.Integer(), nullable=False),
            sa.Column("variant_code", sa.String(length=100), nullable=False),
            sa.Column("cartons", sa.Numeric(precision=10, scale=2), server_default="0.0", nullable=False),
            sa.Column("pcs", sa.Numeric(precision=10, scale=2), server_default="0.0", nullable=False),
            sa.Column("gross_weight_kg", sa.Numeric(precision=12, scale=4), nullable=True),
            sa.Column("net_weight_kg", sa.Numeric(precision=12, scale=4), nullable=True),
            sa.Column("cbm", sa.Numeric(precision=10, scale=4), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
            sa.ForeignKeyConstraint(
                ["item_id"],
                ["packing_list_items.packing_item_id"],
                name="fk_packing_list_item_variants_item_id",
                ondelete="CASCADE",
            ),
            sa.PrimaryKeyConstraint("variant_id"),
        )
        op.create_index(
            "ix_packing_list_item_variants_item_id",
            "packing_list_item_variants",
            ["item_id"],
            unique=False,
        )
        op.create_index(
            "ix_packing_list_item_variants_variant_code",
            "packing_list_item_variants",
            ["variant_code"],
            unique=False,
        )

    # 2. WP-4F: Add amount_in_words to po_packing_reconciliation_sessions
    if "po_packing_reconciliation_sessions" in tables:
        recon_cols = {c["name"].lower() for c in inspector.get_columns("po_packing_reconciliation_sessions")}
        if "amount_in_words" not in recon_cols:
            with op.batch_alter_table("po_packing_reconciliation_sessions") as batch_op:
                batch_op.add_column(
                    sa.Column("amount_in_words", sa.String(length=500), nullable=True)
                )

    # 3. WP-4C: Add marks_and_numbers & sequence fields to certificate_of_origin_review_sessions
    if "certificate_of_origin_review_sessions" in tables:
        coo_cols = {c["name"].lower() for c in inspector.get_columns("certificate_of_origin_review_sessions")}
        with op.batch_alter_table("certificate_of_origin_review_sessions") as batch_op:
            if "marks_and_numbers" not in coo_cols:
                batch_op.add_column(sa.Column("marks_and_numbers", sa.String(length=200), nullable=True))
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

    # 4. Consolidate draft_bl_review_sessions sequence fields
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


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = set(inspector.get_table_names())

    if "draft_bl_review_sessions" in tables:
        bl_cols = {c["name"].lower() for c in inspector.get_columns("draft_bl_review_sessions")}
        with op.batch_alter_table("draft_bl_review_sessions") as batch_op:
            for col in ("shipped_on_board_date", "bl_issue_date", "bl_issue_place", "pre_carriage_by", "final_destination"):
                if col in bl_cols:
                    batch_op.drop_column(col)

    if "certificate_of_origin_review_sessions" in tables:
        coo_cols = {c["name"].lower() for c in inspector.get_columns("certificate_of_origin_review_sessions")}
        with op.batch_alter_table("certificate_of_origin_review_sessions") as batch_op:
            for col in ("marks_and_numbers", "serial_number", "is_issued_retrospectively", "exporter_declaration_place", "exporter_declaration_date", "certifying_authority_place", "certification_date", "hs_code", "gross_weight_kg", "packages_count", "acid_number"):
                if col in coo_cols:
                    batch_op.drop_column(col)

    if "po_packing_reconciliation_sessions" in tables:
        recon_cols = {c["name"].lower() for c in inspector.get_columns("po_packing_reconciliation_sessions")}
        if "amount_in_words" in recon_cols:
            with op.batch_alter_table("po_packing_reconciliation_sessions") as batch_op:
                batch_op.drop_column("amount_in_words")

    if "packing_list_item_variants" in tables:
        op.drop_table("packing_list_item_variants")
