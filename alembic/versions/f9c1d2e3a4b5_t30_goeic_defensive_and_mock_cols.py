"""T30 defensive GOEIC/steps/certifications tables and CargoX mock isolation columns

Revision ID: f9c1d2e3a4b5
Revises: c1a2b3d4e5f6
Create Date: 2026-11-30 22:25:00.000000

- T30: Defensively create company_goeic_registrations, company_registration_steps,
  and company_certifications if missing on an upgraded legacy database.
- C1 / L5 Request 1: Add persistent is_mock and is_simulated columns to
  cargox_envelopes and import_files with safe server defaults and backfill.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "f9c1d2e3a4b5"
down_revision: Union[str, Sequence[str], None] = "c1a2b3d4e5f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _ensure_goeic_and_certification_tables(tables: set) -> None:
    if "company_goeic_registrations" not in tables:
        op.create_table(
            "company_goeic_registrations",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True, nullable=False),
            sa.Column("company_id", sa.Integer(), sa.ForeignKey("import_companies.company_id"), nullable=False),
            sa.Column("registration_type", sa.String(length=20), nullable=False),
            sa.Column("status", sa.String(length=25), nullable=False, server_default="NOT_REQUIRED"),
            sa.Column("decree_number", sa.String(length=50), nullable=True),
            sa.Column("list_number", sa.String(length=50), nullable=True),
            sa.Column("issue_date", sa.Date(), nullable=True),
            sa.Column("decree_pdf_url", sa.String(length=500), nullable=True),
            sa.Column("approved_brands", sa.Text(), nullable=True),
            sa.Column("approved_factories_and_origins", sa.Text(), nullable=True),
            sa.Column("approved_hs_codes", sa.Text(), nullable=True),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("1")),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("created_by", sa.String(length=100), nullable=True),
            sa.Column("updated_by", sa.String(length=100), nullable=True),
            sa.UniqueConstraint("company_id", "registration_type", name="uq_company_goeic_type"),
        )
        op.create_index("ix_company_goeic_registrations_id", "company_goeic_registrations", ["id"])
        op.create_index("ix_company_goeic_registrations_company_id", "company_goeic_registrations", ["company_id"])

    if "company_registration_steps" not in tables:
        op.create_table(
            "company_registration_steps",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True, nullable=False),
            sa.Column("registration_id", sa.Integer(), sa.ForeignKey("company_goeic_registrations.id"), nullable=False),
            sa.Column("step_order", sa.Integer(), nullable=False),
            sa.Column("step_title", sa.String(length=300), nullable=False),
            sa.Column("step_description", sa.Text(), nullable=True),
            sa.Column("is_completed", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            sa.Column("completed_at", sa.Date(), nullable=True),
            sa.Column("completed_by", sa.String(length=100), nullable=True),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("document_url", sa.String(length=500), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
        )
        op.create_index("ix_company_registration_steps_id", "company_registration_steps", ["id"])
        op.create_index("ix_company_registration_steps_registration_id", "company_registration_steps", ["registration_id"])

    if "company_certifications" not in tables:
        op.create_table(
            "company_certifications",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True, nullable=False),
            sa.Column("company_id", sa.Integer(), sa.ForeignKey("import_companies.company_id"), nullable=False, unique=True),
            sa.Column("iso_is_active", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            sa.Column("iso_cert_number", sa.String(length=100), nullable=True),
            sa.Column("iso_issuing_body", sa.String(length=200), nullable=True),
            sa.Column("iso_issue_date", sa.Date(), nullable=True),
            sa.Column("iso_expiry_date", sa.Date(), nullable=True),
            sa.Column("iso_document_url", sa.String(length=500), nullable=True),
            sa.Column("wipo_is_active", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            sa.Column("wipo_reg_no", sa.String(length=100), nullable=True),
            sa.Column("wipo_expiry_date", sa.Date(), nullable=True),
            sa.Column("wipo_document_url", sa.String(length=500), nullable=True),
            sa.Column("euipo_is_active", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            sa.Column("euipo_reg_no", sa.String(length=100), nullable=True),
            sa.Column("euipo_expiry_date", sa.Date(), nullable=True),
            sa.Column("euipo_document_url", sa.String(length=500), nullable=True),
            sa.Column("global_brand_is_active", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            sa.Column("global_brand_ref", sa.String(length=100), nullable=True),
            sa.Column("brand_expiry_date", sa.Date(), nullable=True),
            sa.Column("brand_document_url", sa.String(length=500), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("created_by", sa.String(length=100), nullable=True),
            sa.Column("updated_by", sa.String(length=100), nullable=True),
        )
        op.create_index("ix_company_certifications_id", "company_certifications", ["id"])
        op.create_index("ix_company_certifications_company_id", "company_certifications", ["company_id"], unique=True)


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = set(inspector.get_table_names())

    _ensure_goeic_and_certification_tables(tables)

    if "cargox_envelopes" in tables:
        cx_cols = {c["name"] for c in inspector.get_columns("cargox_envelopes")}
        if "is_mock" not in cx_cols:
            op.add_column("cargox_envelopes", sa.Column("is_mock", sa.Boolean(), nullable=False, server_default=sa.text("1")))
        if "is_simulated" not in cx_cols:
            op.add_column("cargox_envelopes", sa.Column("is_simulated", sa.Boolean(), nullable=False, server_default=sa.text("1")))

        # Backfill simulated envelopes -> 1 and explicitly non-simulated -> 0 where distinguishable
        norm_payload = "REPLACE(LOWER(COALESCE(CAST(manifest_payload AS TEXT), '')), ' ', '')"
        conn.execute(
            sa.text(
                f"""
                UPDATE cargox_envelopes
                SET is_mock = 1, is_simulated = 1
                WHERE {norm_payload} LIKE :mock_true
                   OR {norm_payload} LIKE :sim_true
                   OR UPPER(COALESCE(pki_signature, '')) LIKE '%SIMULATED%'
                   OR UPPER(COALESCE(pki_signature, '')) LIKE '%MOCK%'
                """
            ),
            {"mock_true": '%"mock":true%', "sim_true": '%"is_simulated":true%'},
        )
        conn.execute(
            sa.text(
                f"""
                UPDATE cargox_envelopes
                SET is_mock = 0, is_simulated = 0
                WHERE {norm_payload} LIKE :mock_false
                  AND {norm_payload} LIKE :sim_false
                  AND UPPER(COALESCE(pki_signature, '')) NOT LIKE '%SIMULATED%'
                  AND UPPER(COALESCE(pki_signature, '')) NOT LIKE '%MOCK%'
                """
            ),
            {"mock_false": '%"mock":false%', "sim_false": '%"is_simulated":false%'},
        )

    if "import_files" in tables:
        if_cols = {c["name"] for c in inspector.get_columns("import_files")}
        if "is_mock" not in if_cols:
            op.add_column("import_files", sa.Column("is_mock", sa.Boolean(), nullable=False, server_default=sa.text("0")))
        if "is_simulated" not in if_cols:
            op.add_column("import_files", sa.Column("is_simulated", sa.Boolean(), nullable=False, server_default=sa.text("0")))


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = set(inspector.get_table_names())

    if "import_files" in tables:
        if_cols = {c["name"] for c in inspector.get_columns("import_files")}
        if "is_simulated" in if_cols:
            op.execute("ALTER TABLE import_files DROP COLUMN is_simulated")
        if "is_mock" in if_cols:
            op.execute("ALTER TABLE import_files DROP COLUMN is_mock")

    if "cargox_envelopes" in tables:
        cx_cols = {c["name"] for c in inspector.get_columns("cargox_envelopes")}
        if "is_simulated" in cx_cols:
            op.execute("ALTER TABLE cargox_envelopes DROP COLUMN is_simulated")
        if "is_mock" in cx_cols:
            op.execute("ALTER TABLE cargox_envelopes DROP COLUMN is_mock")
