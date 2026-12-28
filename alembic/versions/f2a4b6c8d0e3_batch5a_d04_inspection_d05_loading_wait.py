"""batch5 stage 1 D04 pre-shipment inspection & D05 loading waiting / detention (PR-5A)

Revision ID: f2a4b6c8d0e3
Revises: e1f3a5b7c9d2
Create Date: 2026-12-28 22:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "f2a4b6c8d0e3"
down_revision: Union[str, Sequence[str], None] = "e1f3a5b7c9d2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_INSP_TABLE = "inspection_requests"
_PO_LINES_TABLE = "po_line_items"
_INV_LINES_TABLE = "supplier_invoice_lines"
_INLAND_TABLE = "inland_transport_bookings"

_INSP_REQ_VALUES = "('REQUIRED','NOT_REQUIRED','UNDETERMINED')"
_WAIT_UNIT_VALUES = "('HOUR','DAY')"
_WAIT_ROUND_VALUES = "('EXACT','CEIL_30MIN','CEIL_HOUR','CEIL_DAY')"
_WAIT_STATUS_VALUES = "('CALCULATED','UNDETERMINED')"

_POLI_INSP_CK = "ck_poli_inspection_requirement"
_SIL_INSP_CK = "ck_sil_inspection_requirement"
_ITB_UNIT_CK = "ck_itb_waiting_rate_unit"
_ITB_ROUND_CK = "ck_itb_waiting_rounding_rule"
_ITB_STATUS_CK = "ck_itb_waiting_term_status"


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
    """Add D04 inspection columns (reusing po_line_items.brand_name/manufacturer_name) and D05 waiting columns."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    # 1. inspection_requests: nullable agency for auto-drafts + agreed/reschedule/auto_created
    if _INSP_TABLE in existing_tables:
        cols_info = {c["name"]: c for c in inspector.get_columns(_INSP_TABLE)}
        existing_cols = set(cols_info.keys())
        body_id_not_null = "inspection_body_id" in cols_info and not cols_info["inspection_body_id"].get("nullable", True)
        body_name_not_null = "inspection_body_name" in cols_info and not cols_info["inspection_body_name"].get("nullable", True)
        new_cols = ("agreed_inspection_date", "reschedule_reason", "reschedule_count", "auto_created")
        needs_col = any(col not in existing_cols for col in new_cols)
        if (needs_col or body_id_not_null or body_name_not_null) and not _missing_fk_targets(
            inspector, existing_tables, _INSP_TABLE
        ):
            with op.batch_alter_table(_INSP_TABLE, schema=None) as batch_op:
                if body_id_not_null:
                    batch_op.alter_column(
                        "inspection_body_id",
                        existing_type=sa.Integer(),
                        nullable=True,
                    )
                if body_name_not_null:
                    batch_op.alter_column(
                        "inspection_body_name",
                        existing_type=sa.String(length=200),
                        nullable=True,
                    )
                if "agreed_inspection_date" not in existing_cols:
                    batch_op.add_column(sa.Column("agreed_inspection_date", sa.Date(), nullable=True))
                if "reschedule_reason" not in existing_cols:
                    batch_op.add_column(sa.Column("reschedule_reason", sa.Text(), nullable=True))
                if "reschedule_count" not in existing_cols:
                    batch_op.add_column(
                        sa.Column(
                            "reschedule_count",
                            sa.Integer(),
                            nullable=False,
                            server_default=sa.text("0"),
                        )
                    )
                if "auto_created" not in existing_cols:
                    batch_op.add_column(
                        sa.Column(
                            "auto_created",
                            sa.Boolean(),
                            nullable=False,
                            server_default=sa.text("0"),
                        )
                    )

    # 2. po_line_items: reuse existing brand_name & manufacturer_name from PR-4A
    if _PO_LINES_TABLE in existing_tables:
        existing_cols = {c["name"] for c in inspector.get_columns(_PO_LINES_TABLE)}
        existing_cks = {c["name"] for c in inspector.get_check_constraints(_PO_LINES_TABLE) if c.get("name")}
        new_cols = (
            "inspection_requirement",
            "inspection_reason",
            "origin_requirement_snapshot",
            "origin_reason",
        )
        needs_col = any(col not in existing_cols for col in new_cols)
        needs_ck = not _matching_ck_names(existing_cks, _POLI_INSP_CK)
        if (needs_col or needs_ck) and not _missing_fk_targets(inspector, existing_tables, _PO_LINES_TABLE):
            with op.batch_alter_table(_PO_LINES_TABLE, schema=None) as batch_op:
                if "inspection_requirement" not in existing_cols:
                    batch_op.add_column(sa.Column("inspection_requirement", sa.String(length=30), nullable=True))
                if "inspection_reason" not in existing_cols:
                    batch_op.add_column(sa.Column("inspection_reason", sa.Text(), nullable=True))
                if "origin_requirement_snapshot" not in existing_cols:
                    batch_op.add_column(sa.Column("origin_requirement_snapshot", sa.String(length=40), nullable=True))
                if "origin_reason" not in existing_cols:
                    batch_op.add_column(sa.Column("origin_reason", sa.Text(), nullable=True))
                if needs_ck:
                    batch_op.create_check_constraint(
                        _POLI_INSP_CK,
                        f"inspection_requirement IS NULL OR inspection_requirement IN {_INSP_REQ_VALUES}",
                    )

    # 3. supplier_invoice_lines: brand_name, factory_name, inspection_requirement, inspection_reason
    if _INV_LINES_TABLE in existing_tables:
        existing_cols = {c["name"] for c in inspector.get_columns(_INV_LINES_TABLE)}
        existing_cks = {c["name"] for c in inspector.get_check_constraints(_INV_LINES_TABLE) if c.get("name")}
        new_cols = (
            "brand_name",
            "factory_name",
            "inspection_requirement",
            "inspection_reason",
        )
        needs_col = any(col not in existing_cols for col in new_cols)
        needs_ck = not _matching_ck_names(existing_cks, _SIL_INSP_CK)
        if (needs_col or needs_ck) and not _missing_fk_targets(inspector, existing_tables, _INV_LINES_TABLE):
            with op.batch_alter_table(_INV_LINES_TABLE, schema=None) as batch_op:
                if "brand_name" not in existing_cols:
                    batch_op.add_column(sa.Column("brand_name", sa.String(length=150), nullable=True))
                if "factory_name" not in existing_cols:
                    batch_op.add_column(sa.Column("factory_name", sa.String(length=200), nullable=True))
                if "inspection_requirement" not in existing_cols:
                    batch_op.add_column(sa.Column("inspection_requirement", sa.String(length=30), nullable=True))
                if "inspection_reason" not in existing_cols:
                    batch_op.add_column(sa.Column("inspection_reason", sa.Text(), nullable=True))
                if needs_ck:
                    batch_op.create_check_constraint(
                        _SIL_INSP_CK,
                        f"inspection_requirement IS NULL OR inspection_requirement IN {_INSP_REQ_VALUES}",
                    )

    # 4. inland_transport_bookings: D05 loading waiting / detention terms
    if _INLAND_TABLE in existing_tables:
        existing_cols = {c["name"] for c in inspector.get_columns(_INLAND_TABLE)}
        existing_cks = {c["name"] for c in inspector.get_check_constraints(_INLAND_TABLE) if c.get("name")}
        new_cols = (
            "loading_arrival_at",
            "loading_end_at",
            "waiting_free_allowance_minutes",
            "waiting_rate_amount",
            "waiting_rate_unit",
            "waiting_currency",
            "waiting_rounding_rule",
            "waiting_cost_amount",
            "waiting_cost_egp",
            "waiting_term_status",
            "waiting_document_ref",
            "waiting_document_url",
        )
        needs_col = any(col not in existing_cols for col in new_cols)
        needs_unit_ck = not _matching_ck_names(existing_cks, _ITB_UNIT_CK)
        needs_round_ck = not _matching_ck_names(existing_cks, _ITB_ROUND_CK)
        needs_status_ck = not _matching_ck_names(existing_cks, _ITB_STATUS_CK)
        if (needs_col or needs_unit_ck or needs_round_ck or needs_status_ck) and not _missing_fk_targets(
            inspector, existing_tables, _INLAND_TABLE
        ):
            with op.batch_alter_table(_INLAND_TABLE, schema=None) as batch_op:
                if "loading_arrival_at" not in existing_cols:
                    batch_op.add_column(sa.Column("loading_arrival_at", sa.DateTime(), nullable=True))
                if "loading_end_at" not in existing_cols:
                    batch_op.add_column(sa.Column("loading_end_at", sa.DateTime(), nullable=True))
                if "waiting_free_allowance_minutes" not in existing_cols:
                    batch_op.add_column(sa.Column("waiting_free_allowance_minutes", sa.Integer(), nullable=True))
                if "waiting_rate_amount" not in existing_cols:
                    batch_op.add_column(sa.Column("waiting_rate_amount", sa.Float(), nullable=True))
                if "waiting_rate_unit" not in existing_cols:
                    batch_op.add_column(sa.Column("waiting_rate_unit", sa.String(length=20), nullable=True))
                if "waiting_currency" not in existing_cols:
                    batch_op.add_column(sa.Column("waiting_currency", sa.String(length=10), nullable=True))
                if "waiting_rounding_rule" not in existing_cols:
                    batch_op.add_column(sa.Column("waiting_rounding_rule", sa.String(length=30), nullable=True))
                if "waiting_cost_amount" not in existing_cols:
                    batch_op.add_column(sa.Column("waiting_cost_amount", sa.Float(), nullable=True))
                if "waiting_cost_egp" not in existing_cols:
                    batch_op.add_column(sa.Column("waiting_cost_egp", sa.Float(), nullable=True))
                if "waiting_term_status" not in existing_cols:
                    batch_op.add_column(sa.Column("waiting_term_status", sa.String(length=30), nullable=True))
                if "waiting_document_ref" not in existing_cols:
                    batch_op.add_column(sa.Column("waiting_document_ref", sa.String(length=255), nullable=True))
                if "waiting_document_url" not in existing_cols:
                    batch_op.add_column(sa.Column("waiting_document_url", sa.String(length=500), nullable=True))
                if needs_unit_ck:
                    batch_op.create_check_constraint(
                        _ITB_UNIT_CK,
                        f"waiting_rate_unit IS NULL OR waiting_rate_unit IN {_WAIT_UNIT_VALUES}",
                    )
                if needs_round_ck:
                    batch_op.create_check_constraint(
                        _ITB_ROUND_CK,
                        f"waiting_rounding_rule IS NULL OR waiting_rounding_rule IN {_WAIT_ROUND_VALUES}",
                    )
                if needs_status_ck:
                    batch_op.create_check_constraint(
                        _ITB_STATUS_CK,
                        f"waiting_term_status IS NULL OR waiting_term_status IN {_WAIT_STATUS_VALUES}",
                    )


def downgrade() -> None:
    """Remove PR-5A D04 and D05 columns and constraints."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    # 1. inland_transport_bookings
    if _INLAND_TABLE in existing_tables:
        existing_cols = {c["name"] for c in inspector.get_columns(_INLAND_TABLE)}
        existing_cks = {c["name"] for c in inspector.get_check_constraints(_INLAND_TABLE) if c.get("name")}
        cks_to_drop = (
            _matching_ck_names(existing_cks, _ITB_STATUS_CK)
            + _matching_ck_names(existing_cks, _ITB_ROUND_CK)
            + _matching_ck_names(existing_cks, _ITB_UNIT_CK)
        )
        cols_to_drop = [
            col
            for col in (
                "waiting_document_url",
                "waiting_document_ref",
                "waiting_term_status",
                "waiting_cost_egp",
                "waiting_cost_amount",
                "waiting_rounding_rule",
                "waiting_currency",
                "waiting_rate_unit",
                "waiting_rate_amount",
                "waiting_free_allowance_minutes",
                "loading_end_at",
                "loading_arrival_at",
            )
            if col in existing_cols
        ]
        if (cols_to_drop or cks_to_drop) and not _missing_fk_targets(inspector, existing_tables, _INLAND_TABLE):
            with op.batch_alter_table(_INLAND_TABLE, schema=None) as batch_op:
                for ck_name in dict.fromkeys(cks_to_drop):
                    batch_op.drop_constraint(op.f(ck_name), type_="check")
                for col in cols_to_drop:
                    batch_op.drop_column(col)

    # 2. supplier_invoice_lines
    if _INV_LINES_TABLE in existing_tables:
        existing_cols = {c["name"] for c in inspector.get_columns(_INV_LINES_TABLE)}
        existing_cks = {c["name"] for c in inspector.get_check_constraints(_INV_LINES_TABLE) if c.get("name")}
        cks_to_drop = _matching_ck_names(existing_cks, _SIL_INSP_CK)
        cols_to_drop = [
            col
            for col in (
                "inspection_reason",
                "inspection_requirement",
                "factory_name",
                "brand_name",
            )
            if col in existing_cols
        ]
        if (cols_to_drop or cks_to_drop) and not _missing_fk_targets(inspector, existing_tables, _INV_LINES_TABLE):
            with op.batch_alter_table(_INV_LINES_TABLE, schema=None) as batch_op:
                for ck_name in cks_to_drop:
                    batch_op.drop_constraint(op.f(ck_name), type_="check")
                for col in cols_to_drop:
                    batch_op.drop_column(col)

    # 3. po_line_items
    if _PO_LINES_TABLE in existing_tables:
        existing_cols = {c["name"] for c in inspector.get_columns(_PO_LINES_TABLE)}
        existing_cks = {c["name"] for c in inspector.get_check_constraints(_PO_LINES_TABLE) if c.get("name")}
        cks_to_drop = _matching_ck_names(existing_cks, _POLI_INSP_CK)
        cols_to_drop = [
            col
            for col in (
                "origin_reason",
                "origin_requirement_snapshot",
                "inspection_reason",
                "inspection_requirement",
            )
            if col in existing_cols
        ]
        if (cols_to_drop or cks_to_drop) and not _missing_fk_targets(inspector, existing_tables, _PO_LINES_TABLE):
            with op.batch_alter_table(_PO_LINES_TABLE, schema=None) as batch_op:
                for ck_name in cks_to_drop:
                    batch_op.drop_constraint(op.f(ck_name), type_="check")
                for col in cols_to_drop:
                    batch_op.drop_column(col)

    # 4. inspection_requests
    if _INSP_TABLE in existing_tables:
        cols_info = {c["name"]: c for c in inspector.get_columns(_INSP_TABLE)}
        existing_cols = set(cols_info.keys())
        cols_to_drop = [
            col
            for col in ("auto_created", "reschedule_count", "reschedule_reason", "agreed_inspection_date")
            if col in existing_cols
        ]
        null_body_id = 0
        null_body_name = 0
        if "inspection_body_id" in cols_info and cols_info["inspection_body_id"].get("nullable", True):
            null_body_id = conn.execute(
                sa.text(f"SELECT COUNT(*) FROM {_INSP_TABLE} WHERE inspection_body_id IS NULL")
            ).scalar() or 0
        if "inspection_body_name" in cols_info and cols_info["inspection_body_name"].get("nullable", True):
            null_body_name = conn.execute(
                sa.text(f"SELECT COUNT(*) FROM {_INSP_TABLE} WHERE inspection_body_name IS NULL")
            ).scalar() or 0
        restore_id = "inspection_body_id" in cols_info and cols_info["inspection_body_id"].get("nullable", True) and null_body_id == 0
        restore_name = "inspection_body_name" in cols_info and cols_info["inspection_body_name"].get("nullable", True) and null_body_name == 0
        if (cols_to_drop or restore_id or restore_name) and not _missing_fk_targets(
            inspector, existing_tables, _INSP_TABLE
        ):
            with op.batch_alter_table(_INSP_TABLE, schema=None) as batch_op:
                if restore_id:
                    batch_op.alter_column(
                        "inspection_body_id",
                        existing_type=sa.Integer(),
                        nullable=False,
                    )
                if restore_name:
                    batch_op.alter_column(
                        "inspection_body_name",
                        existing_type=sa.String(length=200),
                        nullable=False,
                    )
                for col in cols_to_drop:
                    batch_op.drop_column(col)
