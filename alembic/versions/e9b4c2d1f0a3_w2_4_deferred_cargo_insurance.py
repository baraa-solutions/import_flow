"""W2.4 deferred cargo insurance tracking fields

Revision ID: e9b4c2d1f0a3
Revises: d8f3a1b2c4e5
Create Date: 2026-12-14 11:30:00.000000

- G-15: Support post-arrival deferred cargo insurance scheduling, expected issuance date,
  shipment CIF premium percentage, activation audit timestamps, and arrival alert tracking.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "e9b4c2d1f0a3"
down_revision: Union[str, Sequence[str], None] = "d8f3a1b2c4e5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = set(inspector.get_table_names())

    if "cargo_insurance_certificates" in tables:
        cols = {c["name"] for c in inspector.get_columns("cargo_insurance_certificates")}
        with op.batch_alter_table("cargo_insurance_certificates") as batch_op:
            if "is_deferred" not in cols:
                batch_op.add_column(
                    sa.Column(
                        "is_deferred",
                        sa.Boolean(),
                        nullable=False,
                        server_default=sa.text("0"),
                    )
                )
            if "expected_issuance_date" not in cols:
                batch_op.add_column(sa.Column("expected_issuance_date", sa.Date(), nullable=True))
            if "deferral_reason" not in cols:
                batch_op.add_column(sa.Column("deferral_reason", sa.String(length=500), nullable=True))
            if "deferred_at" not in cols:
                batch_op.add_column(sa.Column("deferred_at", sa.DateTime(), nullable=True))
            if "deferred_by" not in cols:
                batch_op.add_column(sa.Column("deferred_by", sa.String(length=100), nullable=True))
            if "activated_at" not in cols:
                batch_op.add_column(sa.Column("activated_at", sa.DateTime(), nullable=True))
            if "activated_by" not in cols:
                batch_op.add_column(sa.Column("activated_by", sa.String(length=100), nullable=True))
            if "cif_premium_rate_pct" not in cols:
                batch_op.add_column(sa.Column("cif_premium_rate_pct", sa.Float(), nullable=True))
            if "arrival_alert_sent_at" not in cols:
                batch_op.add_column(sa.Column("arrival_alert_sent_at", sa.DateTime(), nullable=True))
            if "invoice_currency" not in cols:
                batch_op.add_column(sa.Column("invoice_currency", sa.String(length=10), nullable=True))


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = set(inspector.get_table_names())

    if "cargo_insurance_certificates" in tables:
        cols = {c["name"] for c in inspector.get_columns("cargo_insurance_certificates")}
        with op.batch_alter_table("cargo_insurance_certificates") as batch_op:
            for col_name in (
                "invoice_currency",
                "arrival_alert_sent_at",
                "cif_premium_rate_pct",
                "activated_by",
                "activated_at",
                "deferred_by",
                "deferred_at",
                "deferral_reason",
                "expected_issuance_date",
                "is_deferred",
            ):
                if col_name in cols:
                    batch_op.drop_column(col_name)
