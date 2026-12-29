"""batch5 stage 2 D07 arrival date precedence & D18 free days contract/tariff (PR-5B)

Revision ID: a3b5c7d9e1f4
Revises: f2a4b6c8d0e3
Create Date: 2026-12-29 00:45:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "a3b5c7d9e1f4"
down_revision: Union[str, Sequence[str], None] = "f2a4b6c8d0e3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_DEM_TRACKINGS = "demurrage_trackings"
_BOOKINGS = "shipment_bookings"
_CARRIER_RATES = "carrier_demurrage_rates"
_TERMINAL_RATES = "terminal_storage_rates"
_DEM_POLICIES = "demurrage_policies"

_ARRIVAL_SOURCE_VALUES = "('ATA','TRACKING_ETA','MANUAL_ETA','MANUAL_OVERRIDE','UNDETERMINED')"
_SOURCE_MODE_VALUES = "('TRACKED','MANUAL')"
_START_TRIGGER_VALUES = "('DISCHARGE_DATE','DAY_AFTER_DISCHARGE','GATE_IN','ATA')"
_HOLIDAY_RULE_VALUES = "('CALENDAR_DAYS','EXCLUDE_WEEKENDS','EXCLUDE_HOLIDAYS','EXCLUDE_BOTH')"
_SOURCE_TYPE_VALUES = "('CONTRACT','TARIFF')"

_FREE_DAYS_TABLES = (
    (_CARRIER_RATES, "cdr"),
    (_TERMINAL_RATES, "tsr"),
    (_DEM_POLICIES, "dp"),
    (_DEM_TRACKINGS, "dt"),
)


def _missing_fk_targets(
    inspector: sa.Inspector,
    existing_tables: set[str],
    table_name: str,
    extra_targets: Sequence[str] = (),
) -> set[str]:
    targets = set(extra_targets)
    if table_name in existing_tables:
        for fk in inspector.get_foreign_keys(table_name):
            ref_table = fk.get("referred_table")
            if ref_table:
                targets.add(ref_table)
    return targets - existing_tables


def _matching_ck_names(existing_cks: set[str], target_name: str) -> list[str]:
    return sorted(ck for ck in existing_cks if ck and (ck == target_name or ck.endswith(target_name)))


def _sqlite_add_column(conn, table_name: str, col_ddl: str) -> None:
    conn.execute(sa.text(f"ALTER TABLE {table_name} ADD COLUMN {col_ddl}"))


def _add_free_days_columns(conn, inspector: sa.Inspector, existing_tables: set[str], is_sqlite: bool) -> None:
    for table_name, prefix in _FREE_DAYS_TABLES:
        if table_name not in existing_tables:
            continue
        existing_cols = {c["name"] for c in inspector.get_columns(table_name)}
        existing_cks = {c["name"] for c in inspector.get_check_constraints(table_name) if c.get("name")}
        ck_trigger = f"ck_{prefix}_free_days_start_trigger"
        ck_holiday = f"ck_{prefix}_holiday_rule"
        ck_source = f"ck_{prefix}_source_type"

        if is_sqlite:
            if "free_days_start_trigger" not in existing_cols:
                _sqlite_add_column(
                    conn,
                    table_name,
                    f"free_days_start_trigger VARCHAR(40) CONSTRAINT {ck_trigger} "
                    f"CHECK (free_days_start_trigger IS NULL OR free_days_start_trigger IN {_START_TRIGGER_VALUES})",
                )
            if "include_last_day" not in existing_cols:
                _sqlite_add_column(conn, table_name, "include_last_day BOOLEAN")
            if "holiday_rule" not in existing_cols:
                _sqlite_add_column(
                    conn,
                    table_name,
                    f"holiday_rule VARCHAR(40) CONSTRAINT {ck_holiday} "
                    f"CHECK (holiday_rule IS NULL OR holiday_rule IN {_HOLIDAY_RULE_VALUES})",
                )
            if "source_type" not in existing_cols:
                _sqlite_add_column(
                    conn,
                    table_name,
                    f"source_type VARCHAR(20) CONSTRAINT {ck_source} "
                    f"CHECK (source_type IS NULL OR source_type IN {_SOURCE_TYPE_VALUES})",
                )
            if "contract_reference" not in existing_cols:
                _sqlite_add_column(conn, table_name, "contract_reference VARCHAR(150)")
        else:
            needs_col = any(
                col not in existing_cols
                for col in (
                    "free_days_start_trigger",
                    "include_last_day",
                    "holiday_rule",
                    "source_type",
                    "contract_reference",
                )
            )
            needs_trigger_ck = not _matching_ck_names(existing_cks, ck_trigger)
            needs_holiday_ck = not _matching_ck_names(existing_cks, ck_holiday)
            needs_source_ck = not _matching_ck_names(existing_cks, ck_source)
            if not (needs_col or needs_trigger_ck or needs_holiday_ck or needs_source_ck):
                continue
            with op.batch_alter_table(table_name, schema=None) as batch_op:
                if "free_days_start_trigger" not in existing_cols:
                    batch_op.add_column(sa.Column("free_days_start_trigger", sa.String(length=40), nullable=True))
                if "include_last_day" not in existing_cols:
                    batch_op.add_column(sa.Column("include_last_day", sa.Boolean(), nullable=True))
                if "holiday_rule" not in existing_cols:
                    batch_op.add_column(sa.Column("holiday_rule", sa.String(length=40), nullable=True))
                if "source_type" not in existing_cols:
                    batch_op.add_column(sa.Column("source_type", sa.String(length=20), nullable=True))
                if "contract_reference" not in existing_cols:
                    batch_op.add_column(sa.Column("contract_reference", sa.String(length=150), nullable=True))
                if needs_trigger_ck:
                    batch_op.create_check_constraint(
                        ck_trigger,
                        f"free_days_start_trigger IS NULL OR free_days_start_trigger IN {_START_TRIGGER_VALUES}",
                    )
                if needs_holiday_ck:
                    batch_op.create_check_constraint(
                        ck_holiday,
                        f"holiday_rule IS NULL OR holiday_rule IN {_HOLIDAY_RULE_VALUES}",
                    )
                if needs_source_ck:
                    batch_op.create_check_constraint(
                        ck_source,
                        f"source_type IS NULL OR source_type IN {_SOURCE_TYPE_VALUES}",
                    )


def upgrade() -> None:
    """Add D07 arrival precedence columns and D18 free days contract/tariff columns (no new tables)."""
    conn = op.get_bind()
    is_sqlite = conn.dialect.name == "sqlite"
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    # 1. shipment_bookings: eta_override_reason
    if _BOOKINGS in existing_tables:
        existing_cols = {c["name"] for c in inspector.get_columns(_BOOKINGS)}
        if "eta_override_reason" not in existing_cols:
            if is_sqlite:
                _sqlite_add_column(conn, _BOOKINGS, "eta_override_reason TEXT")
            else:
                op.add_column(_BOOKINGS, sa.Column("eta_override_reason", sa.Text(), nullable=True))

    # 2. demurrage_trackings: D07 arrival metadata + D18 source_mode & anti-double-count links
    if _DEM_TRACKINGS in existing_tables:
        existing_cols = {c["name"] for c in inspector.get_columns(_DEM_TRACKINGS)}
        existing_cks = {c["name"] for c in inspector.get_check_constraints(_DEM_TRACKINGS) if c.get("name")}
        has_container_tbl = "container_demurrage_charges" in existing_tables
        has_storage_tbl = "port_storage_accruals" in existing_tables
        ck_arrival = "ck_dt_arrival_date_source"
        ck_mode = "ck_dt_source_mode"

        if is_sqlite:
            if "arrival_date_source" not in existing_cols:
                _sqlite_add_column(
                    conn,
                    _DEM_TRACKINGS,
                    f"arrival_date_source VARCHAR(30) CONSTRAINT {ck_arrival} "
                    f"CHECK (arrival_date_source IS NULL OR arrival_date_source IN {_ARRIVAL_SOURCE_VALUES})",
                )
            if "arrival_is_estimated" not in existing_cols:
                _sqlite_add_column(conn, _DEM_TRACKINGS, "arrival_is_estimated BOOLEAN")
            if "arrival_override_reason" not in existing_cols:
                _sqlite_add_column(conn, _DEM_TRACKINGS, "arrival_override_reason TEXT")
            if "arrival_overridden_by" not in existing_cols:
                _sqlite_add_column(conn, _DEM_TRACKINGS, "arrival_overridden_by VARCHAR(100)")
            if "arrival_overridden_at" not in existing_cols:
                _sqlite_add_column(conn, _DEM_TRACKINGS, "arrival_overridden_at DATETIME")
            if "source_mode" not in existing_cols:
                _sqlite_add_column(
                    conn,
                    _DEM_TRACKINGS,
                    f"source_mode VARCHAR(20) CONSTRAINT {ck_mode} "
                    f"CHECK (source_mode IS NULL OR source_mode IN {_SOURCE_MODE_VALUES})",
                )
            if "linked_container_charge_id" not in existing_cols:
                fk_clause = (
                    " REFERENCES container_demurrage_charges(id) ON DELETE SET NULL"
                    if has_container_tbl
                    else ""
                )
                _sqlite_add_column(conn, _DEM_TRACKINGS, f"linked_container_charge_id INTEGER{fk_clause}")
            if "port_storage_accrual_id" not in existing_cols:
                fk_clause = (
                    " REFERENCES port_storage_accruals(accrual_id) ON DELETE SET NULL"
                    if has_storage_tbl
                    else ""
                )
                _sqlite_add_column(conn, _DEM_TRACKINGS, f"port_storage_accrual_id INTEGER{fk_clause}")
        else:
            extra_fk_targets = []
            if has_container_tbl:
                extra_fk_targets.append("container_demurrage_charges")
            if has_storage_tbl:
                extra_fk_targets.append("port_storage_accruals")
            if not _missing_fk_targets(inspector, existing_tables, _DEM_TRACKINGS, extra_fk_targets):
                needs_arrival_ck = not _matching_ck_names(existing_cks, ck_arrival)
                needs_mode_ck = not _matching_ck_names(existing_cks, ck_mode)
                with op.batch_alter_table(_DEM_TRACKINGS, schema=None) as batch_op:
                    if "arrival_date_source" not in existing_cols:
                        batch_op.add_column(sa.Column("arrival_date_source", sa.String(length=30), nullable=True))
                    if "arrival_is_estimated" not in existing_cols:
                        batch_op.add_column(sa.Column("arrival_is_estimated", sa.Boolean(), nullable=True))
                    if "arrival_override_reason" not in existing_cols:
                        batch_op.add_column(sa.Column("arrival_override_reason", sa.Text(), nullable=True))
                    if "arrival_overridden_by" not in existing_cols:
                        batch_op.add_column(sa.Column("arrival_overridden_by", sa.String(length=100), nullable=True))
                    if "arrival_overridden_at" not in existing_cols:
                        batch_op.add_column(sa.Column("arrival_overridden_at", sa.DateTime(), nullable=True))
                    if "source_mode" not in existing_cols:
                        batch_op.add_column(sa.Column("source_mode", sa.String(length=20), nullable=True))
                    if "linked_container_charge_id" not in existing_cols:
                        batch_op.add_column(sa.Column("linked_container_charge_id", sa.Integer(), nullable=True))
                        if has_container_tbl:
                            batch_op.create_foreign_key(
                                "fk_dt_linked_container_charge_id",
                                "container_demurrage_charges",
                                ["linked_container_charge_id"],
                                ["id"],
                                ondelete="SET NULL",
                            )
                    if "port_storage_accrual_id" not in existing_cols:
                        batch_op.add_column(sa.Column("port_storage_accrual_id", sa.Integer(), nullable=True))
                        if has_storage_tbl:
                            batch_op.create_foreign_key(
                                "fk_dt_port_storage_accrual_id",
                                "port_storage_accruals",
                                ["port_storage_accrual_id"],
                                ["accrual_id"],
                                ondelete="SET NULL",
                            )
                    if needs_arrival_ck:
                        batch_op.create_check_constraint(
                            ck_arrival,
                            f"arrival_date_source IS NULL OR arrival_date_source IN {_ARRIVAL_SOURCE_VALUES}",
                        )
                    if needs_mode_ck:
                        batch_op.create_check_constraint(
                            ck_mode,
                            f"source_mode IS NULL OR source_mode IN {_SOURCE_MODE_VALUES}",
                        )

    # 3. carrier_demurrage_rates, terminal_storage_rates, demurrage_policies, demurrage_trackings (D18 snapshot)
    _add_free_days_columns(conn, inspector, existing_tables, is_sqlite)


def downgrade() -> None:
    """Remove PR-5B D07 and D18 columns and constraints."""
    conn = op.get_bind()
    is_sqlite = conn.dialect.name == "sqlite"
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    free_days_cols = (
        "contract_reference",
        "source_type",
        "holiday_rule",
        "include_last_day",
        "free_days_start_trigger",
    )

    # 1. Free days tables
    for table_name, prefix in _FREE_DAYS_TABLES:
        if table_name not in existing_tables:
            continue
        existing_cols = {c["name"] for c in inspector.get_columns(table_name)}
        cols_to_drop = [c for c in free_days_cols if c in existing_cols]
        if not cols_to_drop:
            continue
        if is_sqlite and not _missing_fk_targets(inspector, existing_tables, table_name):
            # Use batch_alter_table to drop columns along with their inline CHECK constraints cleanly.
            with op.batch_alter_table(table_name, schema=None) as batch_op:
                for col in cols_to_drop:
                    batch_op.drop_column(col)
        elif is_sqlite:
            for col in cols_to_drop:
                conn.execute(sa.text(f"ALTER TABLE {table_name} DROP COLUMN {col}"))
        else:
            existing_cks = {c["name"] for c in inspector.get_check_constraints(table_name) if c.get("name")}
            cks_to_drop = (
                _matching_ck_names(existing_cks, f"ck_{prefix}_source_type")
                + _matching_ck_names(existing_cks, f"ck_{prefix}_holiday_rule")
                + _matching_ck_names(existing_cks, f"ck_{prefix}_free_days_start_trigger")
            )
            with op.batch_alter_table(table_name, schema=None) as batch_op:
                for ck_name in dict.fromkeys(cks_to_drop):
                    batch_op.drop_constraint(op.f(ck_name), type_="check")
                for col in cols_to_drop:
                    batch_op.drop_column(col)

    # 2. demurrage_trackings
    if _DEM_TRACKINGS in existing_tables:
        existing_cols = {c["name"] for c in inspector.get_columns(_DEM_TRACKINGS)}
        cols_to_drop = [
            c
            for c in (
                "port_storage_accrual_id",
                "linked_container_charge_id",
                "source_mode",
                "arrival_overridden_at",
                "arrival_overridden_by",
                "arrival_override_reason",
                "arrival_is_estimated",
                "arrival_date_source",
            )
            if c in existing_cols
        ]
        if cols_to_drop:
            if not _missing_fk_targets(inspector, existing_tables, _DEM_TRACKINGS):
                existing_cks = {c["name"] for c in inspector.get_check_constraints(_DEM_TRACKINGS) if c.get("name")}
                existing_fks = {fk["name"] for fk in inspector.get_foreign_keys(_DEM_TRACKINGS) if fk.get("name")}
                with op.batch_alter_table(_DEM_TRACKINGS, schema=None) as batch_op:
                    if not is_sqlite:
                        for fk_name in ("fk_dt_port_storage_accrual_id", "fk_dt_linked_container_charge_id"):
                            if fk_name in existing_fks:
                                batch_op.drop_constraint(fk_name, type_="foreignkey")
                        for ck_name in (
                            _matching_ck_names(existing_cks, "ck_dt_source_mode")
                            + _matching_ck_names(existing_cks, "ck_dt_arrival_date_source")
                        ):
                            batch_op.drop_constraint(op.f(ck_name), type_="check")
                    for col in cols_to_drop:
                        batch_op.drop_column(col)
            elif is_sqlite:
                for col in cols_to_drop:
                    conn.execute(sa.text(f"ALTER TABLE {_DEM_TRACKINGS} DROP COLUMN {col}"))

    # 3. shipment_bookings
    if _BOOKINGS in existing_tables:
        existing_cols = {c["name"] for c in inspector.get_columns(_BOOKINGS)}
        if "eta_override_reason" in existing_cols:
            if is_sqlite:
                conn.execute(sa.text(f"ALTER TABLE {_BOOKINGS} DROP COLUMN eta_override_reason"))
            else:
                op.drop_column(_BOOKINGS, "eta_override_reason")
