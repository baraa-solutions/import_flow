"""phase3 document validity rules, gafta member countries, and origin/insurance validity columns

Revision ID: d2e5f8a1b3c7
Revises: c1d4e7f2a8b5
Create Date: 2026-12-27 11:15:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "d2e5f8a1b3c7"
down_revision: Union[str, Sequence[str], None] = "c1d4e7f2a8b5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create document_validity_rules & gafta_member_countries and add approved Phase 3 columns."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    if "document_validity_rules" not in existing_tables:
        op.create_table(
            "document_validity_rules",
            sa.Column("rule_id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("rule_code", sa.String(length=80), nullable=False),
            sa.Column("document_type", sa.String(length=80), nullable=False),
            sa.Column("rule_name_ar", sa.String(length=200), nullable=False),
            sa.Column("rule_name_en", sa.String(length=200), nullable=False),
            sa.Column("validity_days", sa.Integer(), nullable=True),
            sa.Column("validity_months", sa.Integer(), nullable=True),
            sa.Column("basis_event", sa.String(length=100), nullable=True),
            sa.Column("warning_days_before", sa.Integer(), nullable=True),
            sa.Column("source_reference", sa.String(length=500), nullable=True),
            sa.Column("effective_date", sa.Date(), nullable=True),
            sa.Column(
                "verification_status",
                sa.String(length=20),
                server_default=sa.text("'TEMPORARY'"),
                nullable=False,
            ),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column(
                "is_active",
                sa.Boolean(),
                server_default=sa.text("1"),
                nullable=False,
            ),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("created_by", sa.String(length=100), nullable=True),
            sa.Column("updated_by", sa.String(length=100), nullable=True),
            sa.CheckConstraint(
                "verification_status IN ('TEMPORARY', 'CONFIRMED')",
                name="ck_dvr_verification_status",
            ),
            sa.PrimaryKeyConstraint("rule_id"),
            sa.UniqueConstraint("rule_code", name="uq_document_validity_rules_rule_code"),
        )
        op.create_index(
            "ix_document_validity_rules_rule_id",
            "document_validity_rules",
            ["rule_id"],
            unique=False,
        )
        op.create_index(
            "ix_document_validity_rules_rule_code",
            "document_validity_rules",
            ["rule_code"],
            unique=True,
        )
        op.create_index(
            "ix_document_validity_rules_document_type",
            "document_validity_rules",
            ["document_type"],
            unique=False,
        )
        op.create_index(
            "ix_document_validity_rules_is_active",
            "document_validity_rules",
            ["is_active"],
            unique=False,
        )

    if "gafta_member_countries" not in existing_tables:
        op.create_table(
            "gafta_member_countries",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("country_code", sa.String(length=2), nullable=False),
            sa.Column("country_name_ar", sa.String(length=120), nullable=False),
            sa.Column("country_name_en", sa.String(length=120), nullable=False),
            sa.Column("application_status", sa.String(length=30), nullable=False),
            sa.Column("effective_date", sa.Date(), nullable=True),
            sa.Column("source", sa.String(length=500), nullable=True),
            sa.Column("source_tag", sa.String(length=120), nullable=True),
            sa.Column("verified_at", sa.DateTime(), nullable=True),
            sa.Column(
                "rule_status",
                sa.String(length=20),
                server_default=sa.text("'TEMPORARY'"),
                nullable=False,
            ),
            sa.Column(
                "free_zone_warning",
                sa.Boolean(),
                server_default=sa.text("1"),
                nullable=False,
            ),
            sa.Column(
                "requires_arab_coo_and_roo",
                sa.Boolean(),
                server_default=sa.text("1"),
                nullable=False,
            ),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column(
                "is_active",
                sa.Boolean(),
                server_default=sa.text("1"),
                nullable=False,
            ),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("created_by", sa.String(length=100), nullable=True),
            sa.Column("updated_by", sa.String(length=100), nullable=True),
            sa.CheckConstraint(
                "application_status IN ('APPLIED', 'SPECIAL_TREATMENT', 'NOT_APPLIED')",
                name="ck_gafta_application_status",
            ),
            sa.CheckConstraint(
                "rule_status IN ('TEMPORARY', 'CONFIRMED')",
                name="ck_gafta_rule_status",
            ),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("country_code", name="uq_gafta_member_countries_country_code"),
        )
        op.create_index(
            "ix_gafta_member_countries_id",
            "gafta_member_countries",
            ["id"],
            unique=False,
        )
        op.create_index(
            "ix_gafta_member_countries_country_code",
            "gafta_member_countries",
            ["country_code"],
            unique=True,
        )
        op.create_index(
            "ix_gafta_member_countries_is_active",
            "gafta_member_countries",
            ["is_active"],
            unique=False,
        )

    if "certificate_of_origin_review_sessions" in existing_tables:
        coo_cols = {
            c["name"]
            for c in inspector.get_columns("certificate_of_origin_review_sessions")
        }
        to_add_coo = []
        if "eur1_revised_rules" not in coo_cols:
            to_add_coo.append(sa.Column("eur1_revised_rules", sa.Boolean(), nullable=True))
        if "origin_regime" not in coo_cols:
            to_add_coo.append(sa.Column("origin_regime", sa.String(length=60), nullable=True))
        if to_add_coo:
            with op.batch_alter_table("certificate_of_origin_review_sessions") as batch_op:
                for col in to_add_coo:
                    batch_op.add_column(col)

    if "cargo_insurance_certificates" in existing_tables:
        ins_cols = {
            c["name"] for c in inspector.get_columns("cargo_insurance_certificates")
        }
        to_add_ins = []
        if "open_policy_valid_from" not in ins_cols:
            to_add_ins.append(sa.Column("open_policy_valid_from", sa.Date(), nullable=True))
        if "open_policy_valid_to" not in ins_cols:
            to_add_ins.append(sa.Column("open_policy_valid_to", sa.Date(), nullable=True))
        if "policy_issue_date" not in ins_cols:
            to_add_ins.append(sa.Column("policy_issue_date", sa.Date(), nullable=True))
        if to_add_ins:
            with op.batch_alter_table("cargo_insurance_certificates") as batch_op:
                for col in to_add_ins:
                    batch_op.add_column(col)


def downgrade() -> None:
    """Revert Phase 3 document validity schema changes."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    if "cargo_insurance_certificates" in existing_tables:
        ins_cols = {
            c["name"] for c in inspector.get_columns("cargo_insurance_certificates")
        }
        drop_ins = [
            name
            for name in (
                "policy_issue_date",
                "open_policy_valid_to",
                "open_policy_valid_from",
            )
            if name in ins_cols
        ]
        if drop_ins:
            with op.batch_alter_table("cargo_insurance_certificates") as batch_op:
                for col_name in drop_ins:
                    batch_op.drop_column(col_name)

    if "certificate_of_origin_review_sessions" in existing_tables:
        coo_cols = {
            c["name"]
            for c in inspector.get_columns("certificate_of_origin_review_sessions")
        }
        drop_coo = [
            name
            for name in ("origin_regime", "eur1_revised_rules")
            if name in coo_cols
        ]
        if drop_coo:
            with op.batch_alter_table("certificate_of_origin_review_sessions") as batch_op:
                for col_name in drop_coo:
                    batch_op.drop_column(col_name)

    if "gafta_member_countries" in existing_tables:
        existing_indexes = {
            idx["name"] for idx in inspector.get_indexes("gafta_member_countries")
        }
        for idx_name in (
            "ix_gafta_member_countries_is_active",
            "ix_gafta_member_countries_country_code",
            "ix_gafta_member_countries_id",
        ):
            if idx_name in existing_indexes:
                op.drop_index(idx_name, table_name="gafta_member_countries")
        op.drop_table("gafta_member_countries")

    if "document_validity_rules" in existing_tables:
        existing_indexes = {
            idx["name"] for idx in inspector.get_indexes("document_validity_rules")
        }
        for idx_name in (
            "ix_document_validity_rules_is_active",
            "ix_document_validity_rules_document_type",
            "ix_document_validity_rules_rule_code",
            "ix_document_validity_rules_rule_id",
        ):
            if idx_name in existing_indexes:
                op.drop_index(idx_name, table_name="document_validity_rules")
        op.drop_table("document_validity_rules")
