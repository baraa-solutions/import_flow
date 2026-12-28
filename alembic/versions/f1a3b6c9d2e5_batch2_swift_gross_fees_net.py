"""batch2 stage 3 swift gross fees net and charge bearer (PR-2C / D03)

Revision ID: f1a3b6c9d2e5
Revises: e9f2a5b8c0d4
Create Date: 2026-12-28 06:15:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "f1a3b6c9d2e5"
down_revision: Union[str, Sequence[str], None] = "e9f2a5b8c0d4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_CHARGE_BEARER_CK_EXPR = "charge_bearer IS NULL OR charge_bearer IN ('OUR','SHA','BEN')"
_SWIFT_CHARGE_BEARER_CK_EXPR = "swift_charge_bearer IS NULL OR swift_charge_bearer IN ('OUR','SHA','BEN')"

_NEW_COLUMNS = (
    ("charge_bearer", sa.String(length=10), None),
    ("swift_charge_bearer", sa.String(length=10), None),
    ("charge_bearer_mismatch", sa.Boolean(), sa.text("0")),
    ("charge_bearer_ocr_confidence", sa.Float(), None),
    ("charge_bearer_needs_review", sa.Boolean(), sa.text("0")),
    ("gross_transferred_amount", sa.Float(), None),
    ("our_bank_commission_amount", sa.Float(), None),
    ("our_bank_commission_currency", sa.String(length=10), None),
    ("our_bank_commission_egp", sa.Float(), None),
    ("supplier_deducted_fee_amount", sa.Float(), None),
    ("net_received_amount", sa.Float(), None),
    ("variance_reason_code", sa.String(length=50), None),
    ("variance_reason_notes", sa.Text(), None),
)


def _missing_fk_targets(inspector: sa.Inspector, existing_tables: set[str]) -> set[str]:
    """Return any FK target table missing from the DB (batch_alter_table reflects all FK targets)."""
    targets: set[str] = set()
    for fk in inspector.get_foreign_keys("payment_request_sessions"):
        ref_table = fk.get("referred_table")
        if ref_table:
            targets.add(ref_table)
    return targets - existing_tables


def _has_check(raw_cks: list[dict], target_name: str, col_name: str) -> bool:
    for ck in raw_cks:
        name = ck.get("name") or ""
        sqltext = ck.get("sqltext") or ""
        if name in (target_name, f"ck_payment_request_sessions_{target_name}"):
            return True
        if col_name in sqltext and "OUR" in sqltext and "SHA" in sqltext and "BEN" in sqltext:
            return True
    return False


def upgrade() -> None:
    """Add D03 SWIFT charge bearer, gross/fee/net split, and variance reason columns to payment_request_sessions."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    if "payment_request_sessions" not in existing_tables:
        return
    if _missing_fk_targets(inspector, existing_tables):
        return

    cols = {c["name"] for c in inspector.get_columns("payment_request_sessions")}
    raw_cks = inspector.get_check_constraints("payment_request_sessions")
    has_bearer_ck = _has_check(raw_cks, "ck_prs_charge_bearer", "charge_bearer")
    has_swift_bearer_ck = _has_check(raw_cks, "ck_prs_swift_charge_bearer", "swift_charge_bearer")
    literal_naming = {"ck": "%(constraint_name)s"}

    with op.batch_alter_table("payment_request_sessions", naming_convention=literal_naming) as batch_op:
        for col_name, col_type, server_default in _NEW_COLUMNS:
            if col_name not in cols:
                kwargs = {"nullable": True}
                if server_default is not None:
                    kwargs["server_default"] = server_default
                batch_op.add_column(sa.Column(col_name, col_type, **kwargs))

        if not has_bearer_ck:
            batch_op.create_check_constraint("ck_prs_charge_bearer", _CHARGE_BEARER_CK_EXPR)
        if not has_swift_bearer_ck:
            batch_op.create_check_constraint("ck_prs_swift_charge_bearer", _SWIFT_CHARGE_BEARER_CK_EXPR)


def downgrade() -> None:
    """Revert D03 SWIFT charge bearer, gross/fee/net split, and variance reason columns on payment_request_sessions."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    if "payment_request_sessions" not in existing_tables:
        return
    if _missing_fk_targets(inspector, existing_tables):
        return

    cols = {c["name"] for c in inspector.get_columns("payment_request_sessions")}
    raw_cks = inspector.get_check_constraints("payment_request_sessions")
    literal_naming = {"ck": "%(constraint_name)s"}

    with op.batch_alter_table("payment_request_sessions", naming_convention=literal_naming) as batch_op:
        for ck in raw_cks:
            ck_name = ck.get("name") or ""
            sqltext = ck.get("sqltext") or ""
            if ck_name and (
                ck_name in (
                    "ck_prs_charge_bearer",
                    "ck_payment_request_sessions_ck_prs_charge_bearer",
                    "ck_prs_swift_charge_bearer",
                    "ck_payment_request_sessions_ck_prs_swift_charge_bearer",
                )
                or ("charge_bearer" in sqltext and "OUR" in sqltext and "SHA" in sqltext and "BEN" in sqltext)
            ):
                batch_op.drop_constraint(op.f(ck_name), type_="check")

        for col_name, _, _ in reversed(_NEW_COLUMNS):
            if col_name in cols:
                batch_op.drop_column(col_name)
