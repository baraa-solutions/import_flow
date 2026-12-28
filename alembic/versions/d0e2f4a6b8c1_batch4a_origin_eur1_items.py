"""batch4 stage 1 origin preferential status, EUR.1/CoO certificate items, and whitelist inputs (PR-4A)

Revision ID: d0e2f4a6b8c1
Revises: c9d1e3f5a7b0
Create Date: 2026-12-28 16:40:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "d0e2f4a6b8c1"
down_revision: Union[str, Sequence[str], None] = "c9d1e3f5a7b0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_PO_LINES_TABLE = "po_line_items"
_INV_LINES_TABLE = "supplier_invoice_lines"
_COO_SESSIONS_TABLE = "certificate_of_origin_review_sessions"
_COO_ITEMS_TABLE = "coo_certificate_items"

_PREF_STATUS_VALUES = "('PREFERENTIAL','NON_PREFERENTIAL','UNDETERMINED')"
_PO_PREF_CK = "ck_poli_preferential_status"
_INV_PREF_CK = "ck_sil_preferential_status"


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


def _matching_ck_names(existing_cks: set[str], target_name: str) -> list[str]:
    """Match a check constraint created either raw or with SQLAlchemy's ck_<table>_<name> convention."""
    return sorted(ck for ck in existing_cks if ck and (ck == target_name or ck.endswith(target_name)))


def upgrade() -> None:
    """Add nullable origin/whitelist columns and create coo_certificate_items table."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    # 1. po_line_items: preferential_status, brand_name, manufacturer_name
    if _PO_LINES_TABLE in existing_tables:
        existing_cols = {c["name"] for c in inspector.get_columns(_PO_LINES_TABLE)}
        existing_cks = {c["name"] for c in inspector.get_check_constraints(_PO_LINES_TABLE) if c.get("name")}
        needs_col = any(
            col not in existing_cols
            for col in ("preferential_status", "brand_name", "manufacturer_name")
        )
        needs_ck = not _matching_ck_names(existing_cks, _PO_PREF_CK)
        if (needs_col or needs_ck) and not _missing_fk_targets(inspector, existing_tables, _PO_LINES_TABLE):
            with op.batch_alter_table(_PO_LINES_TABLE, schema=None) as batch_op:
                if "preferential_status" not in existing_cols:
                    batch_op.add_column(sa.Column("preferential_status", sa.String(length=20), nullable=True))
                if "brand_name" not in existing_cols:
                    batch_op.add_column(sa.Column("brand_name", sa.String(length=150), nullable=True))
                if "manufacturer_name" not in existing_cols:
                    batch_op.add_column(sa.Column("manufacturer_name", sa.String(length=200), nullable=True))
                if needs_ck:
                    batch_op.create_check_constraint(
                        _PO_PREF_CK,
                        f"preferential_status IS NULL OR preferential_status IN {_PREF_STATUS_VALUES}",
                    )

    # 2. supplier_invoice_lines: preferential_status (keeps is_preferential_origin untouched)
    if _INV_LINES_TABLE in existing_tables:
        existing_cols = {c["name"] for c in inspector.get_columns(_INV_LINES_TABLE)}
        existing_cks = {c["name"] for c in inspector.get_check_constraints(_INV_LINES_TABLE) if c.get("name")}
        needs_col = "preferential_status" not in existing_cols
        needs_ck = not _matching_ck_names(existing_cks, _INV_PREF_CK)
        if (needs_col or needs_ck) and not _missing_fk_targets(inspector, existing_tables, _INV_LINES_TABLE):
            with op.batch_alter_table(_INV_LINES_TABLE, schema=None) as batch_op:
                if needs_col:
                    batch_op.add_column(sa.Column("preferential_status", sa.String(length=20), nullable=True))
                if needs_ck:
                    batch_op.create_check_constraint(
                        _INV_PREF_CK,
                        f"preferential_status IS NULL OR preferential_status IN {_PREF_STATUS_VALUES}",
                    )

    # 3. certificate_of_origin_review_sessions: declared totals (eur1_revised_rules already exists)
    if _COO_SESSIONS_TABLE in existing_tables:
        existing_cols = {c["name"] for c in inspector.get_columns(_COO_SESSIONS_TABLE)}
        needs_col = any(
            col not in existing_cols
            for col in ("declared_total_weight_kg", "declared_total_value_fx", "declared_currency_code")
        )
        if needs_col and not _missing_fk_targets(inspector, existing_tables, _COO_SESSIONS_TABLE):
            with op.batch_alter_table(_COO_SESSIONS_TABLE, schema=None) as batch_op:
                if "declared_total_weight_kg" not in existing_cols:
                    batch_op.add_column(sa.Column("declared_total_weight_kg", sa.Float(), nullable=True))
                if "declared_total_value_fx" not in existing_cols:
                    batch_op.add_column(
                        sa.Column("declared_total_value_fx", sa.Numeric(precision=14, scale=2), nullable=True)
                    )
                if "declared_currency_code" not in existing_cols:
                    batch_op.add_column(sa.Column("declared_currency_code", sa.String(length=3), nullable=True))

    # 4. New table: coo_certificate_items
    if (
        _COO_ITEMS_TABLE not in existing_tables
        and _COO_SESSIONS_TABLE in existing_tables
        and _PO_LINES_TABLE in existing_tables
        and _INV_LINES_TABLE in existing_tables
    ):
        op.create_table(
            _COO_ITEMS_TABLE,
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("coo_review_id", sa.Integer(), nullable=False),
            sa.Column("po_line_item_id", sa.Integer(), nullable=True),
            sa.Column("invoice_line_id", sa.Integer(), nullable=True),
            sa.Column("hs_code", sa.String(length=30), nullable=True),
            sa.Column("item_description", sa.String(length=255), nullable=True),
            sa.Column("origin_country_code", sa.String(length=10), nullable=True),
            sa.Column("inclusion_status", sa.String(length=25), nullable=False),
            sa.Column("line_preferential_status", sa.String(length=20), nullable=False),
            sa.Column("line_weight_kg", sa.Float(), nullable=True),
            sa.Column("line_value_fx", sa.Numeric(precision=14, scale=2), nullable=True),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("is_active", sa.Boolean(), server_default=sa.text("1"), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("created_by", sa.String(length=100), nullable=True),
            sa.Column("updated_by", sa.String(length=100), nullable=True),
            sa.CheckConstraint(
                "inclusion_status IN ('INCLUDED','EXPLICITLY_EXCLUDED','NOT_MENTIONED')",
                name="ck_cci_inclusion_status",
            ),
            sa.CheckConstraint(
                f"line_preferential_status IN {_PREF_STATUS_VALUES}",
                name="ck_cci_line_preferential_status",
            ),
            sa.ForeignKeyConstraint(
                ["coo_review_id"],
                [f"{_COO_SESSIONS_TABLE}.coo_review_id"],
                ondelete="CASCADE",
                name="fk_cci_coo_review_id",
            ),
            sa.ForeignKeyConstraint(
                ["po_line_item_id"],
                [f"{_PO_LINES_TABLE}.item_id"],
                ondelete="SET NULL",
                name="fk_cci_po_line_item_id",
            ),
            sa.ForeignKeyConstraint(
                ["invoice_line_id"],
                [f"{_INV_LINES_TABLE}.invoice_line_id"],
                ondelete="SET NULL",
                name="fk_cci_invoice_line_id",
            ),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_coo_certificate_items_id"), _COO_ITEMS_TABLE, ["id"], unique=False)
        op.create_index(
            op.f("ix_coo_certificate_items_coo_review_id"), _COO_ITEMS_TABLE, ["coo_review_id"], unique=False
        )
        op.create_index(
            op.f("ix_coo_certificate_items_po_line_item_id"), _COO_ITEMS_TABLE, ["po_line_item_id"], unique=False
        )
        op.create_index(
            op.f("ix_coo_certificate_items_invoice_line_id"), _COO_ITEMS_TABLE, ["invoice_line_id"], unique=False
        )
        op.create_index(
            op.f("ix_coo_certificate_items_is_active"), _COO_ITEMS_TABLE, ["is_active"], unique=False
        )


def downgrade() -> None:
    """Drop coo_certificate_items and remove added nullable columns."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    if _COO_ITEMS_TABLE in existing_tables:
        for ix_name in (
            "ix_coo_certificate_items_is_active",
            "ix_coo_certificate_items_invoice_line_id",
            "ix_coo_certificate_items_po_line_item_id",
            "ix_coo_certificate_items_coo_review_id",
            "ix_coo_certificate_items_id",
        ):
            op.drop_index(op.f(ix_name), table_name=_COO_ITEMS_TABLE)
        op.drop_table(_COO_ITEMS_TABLE)
        existing_tables.discard(_COO_ITEMS_TABLE)

    if _COO_SESSIONS_TABLE in existing_tables:
        existing_cols = {c["name"] for c in inspector.get_columns(_COO_SESSIONS_TABLE)}
        cols_to_drop = [
            col
            for col in ("declared_currency_code", "declared_total_value_fx", "declared_total_weight_kg")
            if col in existing_cols
        ]
        if cols_to_drop and not _missing_fk_targets(inspector, existing_tables, _COO_SESSIONS_TABLE):
            with op.batch_alter_table(_COO_SESSIONS_TABLE, schema=None) as batch_op:
                for col in cols_to_drop:
                    batch_op.drop_column(col)

    if _INV_LINES_TABLE in existing_tables:
        existing_cols = {c["name"] for c in inspector.get_columns(_INV_LINES_TABLE)}
        existing_cks = {c["name"] for c in inspector.get_check_constraints(_INV_LINES_TABLE) if c.get("name")}
        inv_cks_to_drop = _matching_ck_names(existing_cks, _INV_PREF_CK)
        if ("preferential_status" in existing_cols or inv_cks_to_drop) and not _missing_fk_targets(
            inspector, existing_tables, _INV_LINES_TABLE
        ):
            with op.batch_alter_table(_INV_LINES_TABLE, schema=None) as batch_op:
                for ck_name in inv_cks_to_drop:
                    batch_op.drop_constraint(op.f(ck_name), type_="check")
                if "preferential_status" in existing_cols:
                    batch_op.drop_column("preferential_status")

    if _PO_LINES_TABLE in existing_tables:
        existing_cols = {c["name"] for c in inspector.get_columns(_PO_LINES_TABLE)}
        existing_cks = {c["name"] for c in inspector.get_check_constraints(_PO_LINES_TABLE) if c.get("name")}
        po_cks_to_drop = _matching_ck_names(existing_cks, _PO_PREF_CK)
        cols_to_drop = [
            col
            for col in ("manufacturer_name", "brand_name", "preferential_status")
            if col in existing_cols
        ]
        if (cols_to_drop or po_cks_to_drop) and not _missing_fk_targets(
            inspector, existing_tables, _PO_LINES_TABLE
        ):
            with op.batch_alter_table(_PO_LINES_TABLE, schema=None) as batch_op:
                for ck_name in po_cks_to_drop:
                    batch_op.drop_constraint(op.f(ck_name), type_="check")
                for col in cols_to_drop:
                    batch_op.drop_column(col)
