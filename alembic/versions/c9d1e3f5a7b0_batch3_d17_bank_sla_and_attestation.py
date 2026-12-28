"""batch3 stage 2 form4 bank sla, pauses, cairo bank holidays, and pre-send attestations (PR-3B / D17)

Revision ID: c9d1e3f5a7b0
Revises: b8c0d2e4f6a9
Create Date: 2026-12-28 14:15:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "c9d1e3f5a7b0"
down_revision: Union[str, Sequence[str], None] = "b8c0d2e4f6a9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_HOLIDAYS_TABLE = "cairo_bank_holidays"
_PAUSES_TABLE = "form4_sla_pauses"
_ATTESTATIONS_TABLE = "form4_pre_send_attestations"
_IMPORT_FILES_TABLE = "import_files"


def upgrade() -> None:
    """Create cairo_bank_holidays (empty), form4_sla_pauses, and form4_pre_send_attestations."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    if _HOLIDAYS_TABLE not in existing_tables:
        op.create_table(
            _HOLIDAYS_TABLE,
            sa.Column("holiday_id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("holiday_date", sa.Date(), nullable=False),
            sa.Column("name_ar", sa.String(length=150), nullable=False),
            sa.Column("name_en", sa.String(length=150), nullable=False),
            sa.Column("source_reference", sa.String(length=255), nullable=True),
            sa.Column(
                "verification_status",
                sa.String(length=20),
                server_default=sa.text("'TEMPORARY'"),
                nullable=False,
            ),
            sa.Column("is_active", sa.Boolean(), server_default=sa.text("1"), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("created_by", sa.String(length=100), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("updated_by", sa.String(length=100), nullable=False),
            sa.CheckConstraint(
                "verification_status IN ('TEMPORARY', 'CONFIRMED')",
                name="ck_cbh_verification_status",
            ),
            sa.PrimaryKeyConstraint("holiday_id"),
            sa.UniqueConstraint("holiday_date", name="uq_cairo_bank_holidays_holiday_date"),
        )
        op.create_index(op.f("ix_cairo_bank_holidays_holiday_id"), _HOLIDAYS_TABLE, ["holiday_id"], unique=False)
        op.create_index(op.f("ix_cairo_bank_holidays_holiday_date"), _HOLIDAYS_TABLE, ["holiday_date"], unique=True)
        op.create_index(op.f("ix_cairo_bank_holidays_is_active"), _HOLIDAYS_TABLE, ["is_active"], unique=False)
        existing_tables.add(_HOLIDAYS_TABLE)

    if _IMPORT_FILES_TABLE not in existing_tables:
        return

    if _PAUSES_TABLE not in existing_tables:
        op.create_table(
            _PAUSES_TABLE,
            sa.Column("pause_id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("import_file_id", sa.Integer(), nullable=False),
            sa.Column("bank_doc_id", sa.Integer(), nullable=True),
            sa.Column("form4_id", sa.Integer(), nullable=True),
            sa.Column("pause_start_date", sa.Date(), nullable=False),
            sa.Column("pause_end_date", sa.Date(), nullable=True),
            sa.Column("reason", sa.Text(), nullable=False),
            sa.Column("created_by", sa.String(length=100), nullable=False),
            sa.Column("resumed_by", sa.String(length=100), nullable=True),
            sa.Column("resumed_at", sa.DateTime(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("updated_by", sa.String(length=100), nullable=False),
            sa.Column("is_active", sa.Boolean(), server_default=sa.text("1"), nullable=False),
            sa.CheckConstraint(
                "pause_end_date IS NULL OR pause_end_date >= pause_start_date",
                name="ck_f4sp_date_range",
            ),
            sa.ForeignKeyConstraint(["import_file_id"], ["import_files.import_file_id"]),
            sa.ForeignKeyConstraint(
                ["bank_doc_id"],
                ["banking_document_sessions.bank_doc_id"],
                ondelete="SET NULL",
            ),
            sa.ForeignKeyConstraint(
                ["form4_id"],
                ["bank_form4_records.form4_id"],
                ondelete="SET NULL",
            ),
            sa.PrimaryKeyConstraint("pause_id"),
        )
        op.create_index(op.f("ix_form4_sla_pauses_pause_id"), _PAUSES_TABLE, ["pause_id"], unique=False)
        op.create_index(op.f("ix_form4_sla_pauses_import_file_id"), _PAUSES_TABLE, ["import_file_id"], unique=False)
        op.create_index(op.f("ix_form4_sla_pauses_bank_doc_id"), _PAUSES_TABLE, ["bank_doc_id"], unique=False)
        op.create_index(op.f("ix_form4_sla_pauses_form4_id"), _PAUSES_TABLE, ["form4_id"], unique=False)
        op.create_index(op.f("ix_form4_sla_pauses_is_active"), _PAUSES_TABLE, ["is_active"], unique=False)
        existing_tables.add(_PAUSES_TABLE)

    if _ATTESTATIONS_TABLE not in existing_tables:
        op.create_table(
            _ATTESTATIONS_TABLE,
            sa.Column("attestation_id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("import_file_id", sa.Integer(), nullable=False),
            sa.Column("bank_doc_id", sa.Integer(), nullable=True),
            sa.Column("form4_id", sa.Integer(), nullable=True),
            sa.Column("operator_username", sa.String(length=100), nullable=False),
            sa.Column("attested_at", sa.DateTime(), nullable=False),
            sa.Column(
                "paper_vs_nafeza_confirmed",
                sa.Boolean(),
                server_default=sa.text("1"),
                nullable=False,
            ),
            sa.Column("package_fingerprint", sa.String(length=64), nullable=False),
            sa.Column("file_fingerprints_json", sa.JSON(), nullable=False),
            sa.Column(
                "status",
                sa.String(length=20),
                server_default=sa.text("'ACTIVE'"),
                nullable=False,
            ),
            sa.Column("invalidated_at", sa.DateTime(), nullable=True),
            sa.Column("invalidated_reason", sa.String(length=255), nullable=True),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("is_active", sa.Boolean(), server_default=sa.text("1"), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("created_by", sa.String(length=100), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("updated_by", sa.String(length=100), nullable=False),
            sa.CheckConstraint(
                "status IN ('ACTIVE', 'INVALIDATED')",
                name="ck_f4psa_status",
            ),
            sa.ForeignKeyConstraint(["import_file_id"], ["import_files.import_file_id"]),
            sa.ForeignKeyConstraint(
                ["bank_doc_id"],
                ["banking_document_sessions.bank_doc_id"],
                ondelete="SET NULL",
            ),
            sa.ForeignKeyConstraint(
                ["form4_id"],
                ["bank_form4_records.form4_id"],
                ondelete="SET NULL",
            ),
            sa.PrimaryKeyConstraint("attestation_id"),
        )
        op.create_index(
            op.f("ix_form4_pre_send_attestations_attestation_id"),
            _ATTESTATIONS_TABLE,
            ["attestation_id"],
            unique=False,
        )
        op.create_index(
            op.f("ix_form4_pre_send_attestations_import_file_id"),
            _ATTESTATIONS_TABLE,
            ["import_file_id"],
            unique=False,
        )
        op.create_index(
            op.f("ix_form4_pre_send_attestations_bank_doc_id"),
            _ATTESTATIONS_TABLE,
            ["bank_doc_id"],
            unique=False,
        )
        op.create_index(
            op.f("ix_form4_pre_send_attestations_form4_id"),
            _ATTESTATIONS_TABLE,
            ["form4_id"],
            unique=False,
        )
        op.create_index(
            op.f("ix_form4_pre_send_attestations_status"),
            _ATTESTATIONS_TABLE,
            ["status"],
            unique=False,
        )
        op.create_index(
            op.f("ix_form4_pre_send_attestations_is_active"),
            _ATTESTATIONS_TABLE,
            ["is_active"],
            unique=False,
        )


def downgrade() -> None:
    """Drop form4_pre_send_attestations, form4_sla_pauses, and cairo_bank_holidays."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    if _ATTESTATIONS_TABLE in existing_tables:
        for ix_name in (
            "ix_form4_pre_send_attestations_is_active",
            "ix_form4_pre_send_attestations_status",
            "ix_form4_pre_send_attestations_form4_id",
            "ix_form4_pre_send_attestations_bank_doc_id",
            "ix_form4_pre_send_attestations_import_file_id",
            "ix_form4_pre_send_attestations_attestation_id",
        ):
            op.drop_index(op.f(ix_name), table_name=_ATTESTATIONS_TABLE)
        op.drop_table(_ATTESTATIONS_TABLE)

    if _PAUSES_TABLE in existing_tables:
        for ix_name in (
            "ix_form4_sla_pauses_is_active",
            "ix_form4_sla_pauses_form4_id",
            "ix_form4_sla_pauses_bank_doc_id",
            "ix_form4_sla_pauses_import_file_id",
            "ix_form4_sla_pauses_pause_id",
        ):
            op.drop_index(op.f(ix_name), table_name=_PAUSES_TABLE)
        op.drop_table(_PAUSES_TABLE)

    if _HOLIDAYS_TABLE in existing_tables:
        for ix_name in (
            "ix_cairo_bank_holidays_is_active",
            "ix_cairo_bank_holidays_holiday_date",
            "ix_cairo_bank_holidays_holiday_id",
        ):
            op.drop_index(op.f(ix_name), table_name=_HOLIDAYS_TABLE)
        op.drop_table(_HOLIDAYS_TABLE)
