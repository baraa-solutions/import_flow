"""batch2 stage 4 third-party payment authorization and intermediary fields (PR-2D / D21)

Revision ID: a7b9c1d3e5f8
Revises: f1a3b6c9d2e5
Create Date: 2026-12-28 09:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "a7b9c1d3e5f8"
down_revision: Union[str, Sequence[str], None] = "f1a3b6c9d2e5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_TABLE_NAME = "payment_third_party_authorizations"
_STATUS_CK_EXPR = "status IN ('PENDING','APPROVED','REJECTED','REVOKED')"
_SOD_CK_EXPR = "approved_by IS NULL OR approved_by <> recorded_by"
_FK_NAME = "fk_payment_request_sessions_third_party_auth_id"

_NEW_PRS_COLUMNS = (
    ("is_third_party_payment", sa.Boolean(), False, sa.text("0")),
    ("third_party_beneficiary_name", sa.String(length=200), True, None),
    ("intermediary_bank_name", sa.String(length=200), True, None),
    ("intermediary_bank_swift", sa.String(length=50), True, None),
    ("intermediary_party_name", sa.String(length=200), True, None),
    ("third_party_auth_id", sa.Integer(), True, None),
)


def _missing_fk_targets(
    inspector: sa.Inspector,
    existing_tables: set[str],
    table_name: str,
    extra_targets: Sequence[str] = (),
) -> set[str]:
    """Return any FK target table missing from the DB (batch_alter_table reflects all FK targets)."""
    targets = set(extra_targets)
    if table_name in existing_tables:
        for fk in inspector.get_foreign_keys(table_name):
            ref_table = fk.get("referred_table")
            if ref_table:
                targets.add(ref_table)
    return targets - existing_tables


def upgrade() -> None:
    """Create payment_third_party_authorizations and add D21 columns/FK on payment_request_sessions."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    if "payment_request_sessions" not in existing_tables:
        return

    # Create payment_third_party_authorizations first when all its FK targets exist.
    if _TABLE_NAME not in existing_tables:
        required_targets = {"payment_request_sessions", "import_files", "suppliers"}
        if not (required_targets - existing_tables):
            op.create_table(
                _TABLE_NAME,
                sa.Column("auth_id", sa.Integer(), autoincrement=True, nullable=False),
                sa.Column("auth_code", sa.String(length=50), nullable=False),
                sa.Column("payment_id", sa.Integer(), nullable=False),
                sa.Column("import_file_id", sa.Integer(), nullable=True),
                sa.Column("supplier_id", sa.Integer(), nullable=True),
                sa.Column("third_party_name", sa.String(length=200), nullable=False),
                sa.Column("third_party_country", sa.String(length=100), nullable=True),
                sa.Column("third_party_iban", sa.String(length=100), nullable=True),
                sa.Column("third_party_swift_code", sa.String(length=50), nullable=True),
                sa.Column("third_party_bank_name", sa.String(length=200), nullable=True),
                sa.Column("relationship_to_supplier", sa.String(length=150), nullable=False),
                sa.Column("reason", sa.Text(), nullable=False),
                sa.Column("authorization_doc_path", sa.String(length=500), nullable=True),
                sa.Column("authorization_doc_uploaded_by", sa.String(length=100), nullable=True),
                sa.Column("valid_from", sa.Date(), nullable=True),
                sa.Column("valid_until", sa.Date(), nullable=True),
                sa.Column("status", sa.String(length=25), server_default="PENDING", nullable=False),
                sa.Column("recorded_by", sa.String(length=100), nullable=False),
                sa.Column("recorded_at", sa.DateTime(), nullable=False),
                sa.Column("approved_by", sa.String(length=100), nullable=True),
                sa.Column("approved_at", sa.DateTime(), nullable=True),
                sa.Column("rejection_reason", sa.Text(), nullable=True),
                sa.Column("version", sa.Integer(), server_default="1", nullable=False),
                sa.Column("is_active", sa.Boolean(), server_default=sa.text("1"), nullable=False),
                sa.Column("created_at", sa.DateTime(), nullable=False),
                sa.Column("updated_at", sa.DateTime(), nullable=False),
                sa.Column("created_by", sa.String(length=100), nullable=True),
                sa.Column("updated_by", sa.String(length=100), nullable=True),
                sa.CheckConstraint(_STATUS_CK_EXPR, name="ck_ptpa_status"),
                sa.CheckConstraint(_SOD_CK_EXPR, name="ck_ptpa_sod"),
                sa.ForeignKeyConstraint(["payment_id"], ["payment_request_sessions.payment_id"]),
                sa.ForeignKeyConstraint(["import_file_id"], ["import_files.import_file_id"]),
                sa.ForeignKeyConstraint(["supplier_id"], ["suppliers.supplier_id"]),
                sa.PrimaryKeyConstraint("auth_id"),
            )
            op.create_index(op.f("ix_payment_third_party_authorizations_auth_id"), _TABLE_NAME, ["auth_id"], unique=False)
            op.create_index(op.f("ix_payment_third_party_authorizations_auth_code"), _TABLE_NAME, ["auth_code"], unique=True)
            op.create_index(op.f("ix_payment_third_party_authorizations_payment_id"), _TABLE_NAME, ["payment_id"], unique=False)
            op.create_index(op.f("ix_payment_third_party_authorizations_import_file_id"), _TABLE_NAME, ["import_file_id"], unique=False)
            op.create_index(op.f("ix_payment_third_party_authorizations_supplier_id"), _TABLE_NAME, ["supplier_id"], unique=False)
            op.create_index(op.f("ix_payment_third_party_authorizations_status"), _TABLE_NAME, ["status"], unique=False)
            op.create_index(op.f("ix_payment_third_party_authorizations_is_active"), _TABLE_NAME, ["is_active"], unique=False)
            existing_tables.add(_TABLE_NAME)

    if _missing_fk_targets(inspector, existing_tables, "payment_request_sessions", extra_targets=(_TABLE_NAME,)):
        return

    cols = {c["name"] for c in inspector.get_columns("payment_request_sessions")}
    existing_fk_cols = {
        tuple(fk.get("constrained_columns") or [])
        for fk in inspector.get_foreign_keys("payment_request_sessions")
    }
    literal_naming = {"fk": "%(constraint_name)s"}

    with op.batch_alter_table("payment_request_sessions", naming_convention=literal_naming) as batch_op:
        for col_name, col_type, nullable, server_default in _NEW_PRS_COLUMNS:
            if col_name not in cols:
                kwargs: dict = {"nullable": nullable}
                if server_default is not None:
                    kwargs["server_default"] = server_default
                batch_op.add_column(sa.Column(col_name, col_type, **kwargs))

        if ("third_party_auth_id",) not in existing_fk_cols:
            batch_op.create_foreign_key(
                _FK_NAME,
                _TABLE_NAME,
                ["third_party_auth_id"],
                ["auth_id"],
                ondelete="SET NULL",
            )


def downgrade() -> None:
    """Revert D21 columns/FK on payment_request_sessions and drop payment_third_party_authorizations."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    if "payment_request_sessions" in existing_tables:
        if _missing_fk_targets(inspector, existing_tables, "payment_request_sessions"):
            return

        cols = {c["name"] for c in inspector.get_columns("payment_request_sessions")}
        existing_fks = inspector.get_foreign_keys("payment_request_sessions")
        literal_naming = {"fk": "%(constraint_name)s"}

        with op.batch_alter_table("payment_request_sessions", naming_convention=literal_naming) as batch_op:
            for fk in existing_fks:
                fk_name = fk.get("name")
                if fk_name and "third_party_auth_id" in (fk.get("constrained_columns") or []):
                    batch_op.drop_constraint(op.f(fk_name), type_="foreignkey")

            for col_name, _, _, _ in reversed(_NEW_PRS_COLUMNS):
                if col_name in cols:
                    batch_op.drop_column(col_name)

    if _TABLE_NAME in existing_tables:
        for ix_name in (
            "ix_payment_third_party_authorizations_is_active",
            "ix_payment_third_party_authorizations_status",
            "ix_payment_third_party_authorizations_supplier_id",
            "ix_payment_third_party_authorizations_import_file_id",
            "ix_payment_third_party_authorizations_payment_id",
            "ix_payment_third_party_authorizations_auth_code",
            "ix_payment_third_party_authorizations_auth_id",
        ):
            op.drop_index(op.f(ix_name), table_name=_TABLE_NAME)
        op.drop_table(_TABLE_NAME)
