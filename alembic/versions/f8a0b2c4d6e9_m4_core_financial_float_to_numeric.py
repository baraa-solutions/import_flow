"""M4 Phase 1: Migrate 126 core financial Float columns to Numeric(20,6) / Numeric(20,8)

Revision ID: f8a0b2c4d6e9
Revises: e7f9a1b3c5d8
Create Date: 2026-12-30

Owner directive (M4-DECIMAL):
- 101 monetary columns  -> Numeric(20, 6)
-  25 FX/rate/pct/factor columns -> Numeric(20, 8)
-   4 non-money columns in the 9 modified core model files remain untouched (Float).
- Full reversible downgrade() restores sa.Float().
"""
from __future__ import annotations

from typing import Sequence, Union
import re

from alembic import op
import sqlalchemy as sa


revision: str = "f8a0b2c4d6e9"
down_revision: Union[str, Sequence[str], None] = "e7f9a1b3c5d8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

MONEY_TYPE = sa.Numeric(20, 6)
RATE_TYPE = sa.Numeric(20, 8)

# (table_name, [(column_name, precision, scale), ...])
_MIGRATED_TABLES: tuple[tuple[str, tuple[tuple[str, int, int], ...]], ...] = (
    ("budget_variance_logs", (
        ("old_value", 20, 6),
        ("new_value", 20, 6),
        ("variance_amount", 20, 6),
        ("variance_percentage", 20, 8),
        ("threshold_percentage", 20, 8),
    )),
    ("cargo_insurance_certificates", (
        ("exchange_rate", 20, 8),
        ("invoice_value", 20, 6),
        ("freight_cost", 20, 6),
        ("other_logistics_costs", 20, 6),
        ("cif_value", 20, 6),
        ("markup_percentage", 20, 8),
        ("insured_value", 20, 6),
        ("base_rate", 20, 8),
        ("war_rate", 20, 8),
        ("base_premium", 20, 6),
        ("war_strikes_premium", 20, 6),
        ("minimum_premium", 20, 6),
        ("net_premium", 20, 6),
        ("issuance_fee", 20, 6),
        ("tax_rate", 20, 8),
        ("tax_amount", 20, 6),
        ("total_payable_premium", 20, 6),
        ("freight_exchange_rate", 20, 8),
        ("cif_value_egp", 20, 6),
        ("insured_value_egp", 20, 6),
        ("net_premium_egp", 20, 6),
        ("stamp_duty_egp", 20, 6),
        ("specific_tax_egp", 20, 6),
        ("supervisory_fees_egp", 20, 6),
        ("issuance_fee_egp", 20, 6),
        ("total_premium_egp", 20, 6),
        ("deemed_insurance_rate", 20, 8),
        ("deemed_insurance_amount_egp", 20, 6),
        ("cif_premium_rate_pct", 20, 8),
    )),
    ("clearance_expense_invoices", (
        ("amount_fx", 20, 6),
        ("exchange_rate", 20, 8),
        ("amount_egp", 20, 6),
        ("vat_amount", 20, 6),
        ("wht_amount", 20, 6),
        ("net_payable_egp", 20, 6),
    )),
    ("customs_clearance_records", (
        ("cif_base_amount", 20, 6),
        ("commercial_cif_base_amount", 20, 6),
        ("customs_assessed_cif_egp", 20, 6),
        ("customs_assessed_cif_usd", 20, 6),
        ("valuation_uplift_amount_egp", 20, 6),
        ("customs_exchange_rate", 20, 8),
        ("import_duty_amount", 20, 6),
        ("vat_amount", 20, 6),
        ("schedule_tax_amount", 20, 6),
        ("development_fee_amount", 20, 6),
        ("customs_service_fees", 20, 6),
        ("wht_amount", 20, 6),
        ("lab_service_fees", 20, 6),
        ("total_duty_payable", 20, 6),
        ("estimated_duty_total", 20, 6),
        ("actual_duty_total", 20, 6),
        ("duty_variance_amount", 20, 6),
        ("duty_variance_percentage", 20, 8),
        ("revised_exchange_rate", 20, 8),
        ("revised_freight_egp", 20, 6),
        ("revised_insurance_egp", 20, 6),
        ("revised_unloading_egp", 20, 6),
        ("revised_duty_rate", 20, 8),
        ("revised_extra_fees_egp", 20, 6),
        ("revised_cif_egp", 20, 6),
        ("revised_import_duty_egp", 20, 6),
        ("revised_vat_egp", 20, 6),
        ("revised_total_duties_egp", 20, 6),
        ("delivery_order_fees", 20, 6),
        ("duty_paid_amount", 20, 6),
        ("demurrage_storage_fees", 20, 6),
        ("total_clearance_expenses_egp", 20, 6),
        ("total_port_expenses_egp", 20, 6),
        ("total_handling_expenses_egp", 20, 6),
    )),
    ("demurrage_policies", (
        ("port_storage_daily_rate_egp", 20, 8),
    )),
    ("demurrage_trackings", (
        ("total_demurrage_fx", 20, 6),
        ("total_detention_fx", 20, 6),
        ("total_storage_egp", 20, 6),
        ("exchange_rate", 20, 8),
        ("total_cost_egp", 20, 6),
    )),
    ("financial_settlement_records", (
        ("total_fob_egp", 20, 6),
        ("total_expenses_egp", 20, 6),
        ("total_landed_cost_egp", 20, 6),
        ("average_markup_factor", 20, 8),
    )),
    ("import_budget_approvals", (
        ("invoice_amount_egp", 20, 6),
        ("invoice_amount_foreign", 20, 6),
        ("freight_cost_egp", 20, 6),
        ("freight_cost_foreign", 20, 6),
        ("customs_duties_egp", 20, 6),
        ("clearance_inland_egp", 20, 6),
        ("exchange_rate", 20, 8),
        ("total_budget_egp", 20, 6),
    )),
    ("inland_transport_bookings", (
        ("transport_fare_egp", 20, 6),
        ("waiting_rate_amount", 20, 8),
        ("waiting_cost_amount", 20, 6),
        ("waiting_cost_egp", 20, 6),
    )),
    ("payment_request_sessions", (
        ("requested_amount", 20, 6),
        ("advance_percentage", 20, 8),
        ("exchange_rate", 20, 8),
        ("requested_amount_egp", 20, 6),
        ("swift_transferred_amount", 20, 6),
        ("swift_variance_amount", 20, 6),
        ("gross_transferred_amount", 20, 6),
        ("our_bank_commission_amount", 20, 6),
        ("our_bank_commission_egp", 20, 6),
        ("supplier_deducted_fee_amount", 20, 6),
        ("net_received_amount", 20, 6),
        ("paid_amount_egp", 20, 6),
        ("paid_exchange_rate", 20, 8),
    )),
    ("shipment_bookings", (
        ("stripping_fees_egp", 20, 6),
        ("total_freight_cost_usd", 20, 6),
        ("original_freight_cost_usd", 20, 6),
        ("cost_savings_usd", 20, 6),
        ("cost_variance_usd", 20, 6),
    )),
    ("supplier_credit_overrides", (
        ("limit_amount", 20, 6),
        ("utilization_amount", 20, 6),
        ("requested_amount", 20, 6),
        ("projected_amount", 20, 6),
    )),
    ("supplier_ledger_entries", (
        ("amount_fx", 20, 6),
        ("exchange_rate", 20, 8),
        ("amount_egp", 20, 6),
        ("open_amount_fx", 20, 6),
    )),
    ("supplier_refunds", (
        ("amount", 20, 6),
        ("received_amount", 20, 6),
    )),
    ("suppliers", (
        ("credit_limit", 20, 6),
    )),
    ("terminal_storage_rates", (
        ("imo_rate_multiplier", 20, 8),
    )),
)


_SQLITE_FLOAT_OR_NUMERIC_RE = (
    r"(?:FLOAT|REAL|DOUBLE(?:\s+PRECISION)?"
    r"|(?:NUMERIC|DECIMAL)(?:\s*\(\s*\d+\s*(?:,\s*\d+\s*)?\))?)"
)

_TABLE_CONSTRAINT_KEYWORDS = frozenset(
    {"CONSTRAINT", "PRIMARY", "UNIQUE", "CHECK", "FOREIGN"}
)


def _quote_ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _skip_ws_and_comments(sql: str, pos: int, end: int) -> int:
    while pos < end:
        ch = sql[pos]
        if ch.isspace():
            pos += 1
        elif ch == "-" and pos + 1 < end and sql[pos + 1] == "-":
            nl = sql.find("\n", pos + 2, end)
            pos = end if nl < 0 else nl + 1
        elif ch == "/" and pos + 1 < end and sql[pos + 1] == "*":
            close = sql.find("*/", pos + 2, end)
            if close < 0:
                raise RuntimeError("Unterminated block comment in SQLite CREATE TABLE DDL")
            pos = close + 2
        else:
            break
    return pos


def _scan_quoted(sql: str, pos: int, end: int, quote: str, close_quote: str | None = None) -> int:
    """Return index immediately after a paired quoted string/identifier literal."""
    closer = close_quote or quote
    i = pos + 1
    while i < end:
        if sql[i] == closer:
            if closer == quote and i + 1 < end and sql[i + 1] == closer:
                i += 2
                continue
            return i + 1
        i += 1
    raise RuntimeError(f"Unterminated quoted literal starting at offset {pos} in SQLite DDL")


def _read_identifier(sql: str, pos: int, end: int) -> tuple[str | None, int]:
    """Read a SQLite identifier token with paired quote handling; returns (name, next_pos)."""
    pos = _skip_ws_and_comments(sql, pos, end)
    if pos >= end:
        return None, pos
    ch = sql[pos]
    if ch == '"':
        nxt = _scan_quoted(sql, pos, end, '"')
        return sql[pos + 1 : nxt - 1].replace('""', '"'), nxt
    if ch == "`":
        nxt = _scan_quoted(sql, pos, end, "`")
        return sql[pos + 1 : nxt - 1].replace("``", "`"), nxt
    if ch == "[":
        nxt = _scan_quoted(sql, pos, end, "[", "]")
        return sql[pos + 1 : nxt - 1], nxt
    if ch.isalpha() or ch == "_":
        i = pos + 1
        while i < end and (sql[i].isalnum() or sql[i] in ("_", "$")):
            i += 1
        return sql[pos:i], i
    return None, pos


def _find_create_table_parens(sql: str) -> tuple[int, int]:
    """Find the top-level '(' and matching ')' of a SQLite CREATE TABLE DDL."""
    n = len(sql)
    pos = 0
    open_idx = -1
    depth = 0
    while pos < n:
        pos = _skip_ws_and_comments(sql, pos, n)
        if pos >= n:
            break
        ch = sql[pos]
        if ch in ("'", '"', "`"):
            pos = _scan_quoted(sql, pos, n, ch)
            continue
        if ch == "[":
            pos = _scan_quoted(sql, pos, n, "[", "]")
            continue
        if ch == "(":
            if open_idx < 0:
                open_idx = pos
            depth += 1
        elif ch == ")":
            depth -= 1
            if open_idx >= 0 and depth == 0:
                return open_idx, pos
        pos += 1
    raise RuntimeError("Could not locate balanced CREATE TABLE (...) body in SQLite DDL")


def _split_top_level_defs(body: str) -> list[tuple[int, int]]:
    """Return (start, end) spans for top-level comma-separated definitions in CREATE TABLE body."""
    spans: list[tuple[int, int]] = []
    n = len(body)
    pos = 0
    item_start = 0
    depth = 0
    while pos < n:
        ch = body[pos]
        if ch == "-" and pos + 1 < n and body[pos + 1] == "-":
            nl = body.find("\n", pos + 2, n)
            pos = n if nl < 0 else nl + 1
            continue
        if ch == "/" and pos + 1 < n and body[pos + 1] == "*":
            close = body.find("*/", pos + 2, n)
            if close < 0:
                raise RuntimeError("Unterminated block comment in SQLite CREATE TABLE body")
            pos = close + 2
            continue
        if ch in ("'", '"', "`"):
            pos = _scan_quoted(body, pos, n, ch)
            continue
        if ch == "[":
            pos = _scan_quoted(body, pos, n, "[", "]")
            continue
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        elif ch == "," and depth == 0:
            spans.append((item_start, pos))
            item_start = pos + 1
        pos += 1
    spans.append((item_start, n))
    return spans


def _rewrite_create_table_header(orig_sql: str, table_name: str, tmp_name: str) -> str:
    """Rewrite CREATE TABLE <table_name> header to <tmp_name> enforcing paired quotes."""
    n = len(orig_sql)
    pos = _skip_ws_and_comments(orig_sql, 0, n)
    m = re.match(r"CREATE\s+(?:TEMP(?:ORARY)?\s+)?TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?", orig_sql[pos:], re.IGNORECASE)
    if not m:
        raise RuntimeError(f"Could not parse CREATE TABLE header for {table_name}")
    name_start = _skip_ws_and_comments(orig_sql, pos + m.end(), n)
    parsed_name, name_end = _read_identifier(orig_sql, name_start, n)
    if parsed_name is None or parsed_name.lower() != table_name.lower():
        raise RuntimeError(
            f"CREATE TABLE header name {parsed_name!r} does not match expected {table_name!r}"
        )
    after_name = _skip_ws_and_comments(orig_sql, name_end, n)
    if after_name >= n or orig_sql[after_name] != "(":
        raise RuntimeError(f"Expected '(' after table name in CREATE TABLE header for {table_name}")
    return f"{orig_sql[:name_start]}{_quote_ident(tmp_name)}{orig_sql[name_end:]}"


def _column_matches_target(
    col_type: sa.types.TypeEngine, precision: int, scale: int, to_numeric: bool
) -> bool:
    if to_numeric:
        return (
            isinstance(col_type, sa.Numeric)
            and not isinstance(col_type, sa.Float)
            and col_type.precision == precision
            and col_type.scale == scale
        )
    return isinstance(col_type, sa.Float)


def _rewrite_table_ddl_column_types(
    orig_sql: str,
    table_name: str,
    tmp_name: str,
    target_cols: list[tuple[str, int, int]],
    to_numeric: bool,
) -> str:
    """Rewrite only top-level column type declarations, skipping comments and literals."""
    header_sql = _rewrite_create_table_header(orig_sql, table_name, tmp_name)
    open_idx, close_idx = _find_create_table_parens(header_sql)
    body = header_sql[open_idx + 1 : close_idx]
    spans = _split_top_level_defs(body)

    targets = {
        name.lower(): (name, f"NUMERIC({p}, {s})" if to_numeric else "FLOAT")
        for name, p, s in target_cols
    }
    matched_counts = {key: 0 for key in targets}
    replacements: list[tuple[int, int, str]] = []

    for start, end in spans:
        item = body[start:end]
        ident, after_ident = _read_identifier(item, 0, len(item))
        if ident is None:
            continue
        first_token_was_quoted = item[_skip_ws_and_comments(item, 0, len(item))] in ('"', "`", "[")
        if not first_token_was_quoted and ident.upper() in _TABLE_CONSTRAINT_KEYWORDS:
            continue
        key = ident.lower()
        if key not in targets:
            continue
        type_start = _skip_ws_and_comments(item, after_ident, len(item))
        type_match = re.match(
            rf"({_SQLITE_FLOAT_OR_NUMERIC_RE})(?=\s|,|\)|/\*|--|$)",
            item[type_start:],
            flags=re.IGNORECASE,
        )
        if not type_match:
            raise RuntimeError(
                f"Column {table_name}.{targets[key][0]} has non-matching type declaration: "
                f"{item[type_start:type_start + 32]!r}"
            )
        abs_start = start + type_start
        abs_end = abs_start + type_match.end(1)
        replacements.append((abs_start, abs_end, targets[key][1]))
        matched_counts[key] += 1

    for key, count in matched_counts.items():
        if count != 1:
            raise RuntimeError(
                f"Expected exactly 1 type declaration for {table_name}.{targets[key][0]}, matched {count}"
            )

    new_body = body
    for abs_start, abs_end, new_type_sql in sorted(replacements, reverse=True):
        new_body = new_body[:abs_start] + new_type_sql + new_body[abs_end:]

    return header_sql[: open_idx + 1] + new_body + header_sql[close_idx:]


def _sqlite_rebuild_preserving_inline_checks(
    conn: sa.Connection,
    table_name: str,
    orig_sql: str,
    all_col_names: list[str],
    target_cols: list[tuple[str, int, int]],
    to_numeric: bool,
) -> None:
    tmp_name = f"_alembic_tmp_{table_name}"
    new_sql = _rewrite_table_ddl_column_types(orig_sql, table_name, tmp_name, target_cols, to_numeric)

    dependent_sqls = [
        row[0]
        for row in conn.execute(
            sa.text(
                "SELECT sql FROM sqlite_master "
                "WHERE tbl_name = :t AND type IN ('index', 'trigger') AND sql IS NOT NULL"
            ),
            {"t": table_name},
        ).fetchall()
    ]
    has_sqlite_sequence = bool(
        conn.execute(
            sa.text("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'sqlite_sequence'")
        ).scalar()
    )
    saved_seq = None
    if has_sqlite_sequence:
        saved_seq = conn.execute(
            sa.text("SELECT seq FROM sqlite_sequence WHERE name = :t"),
            {"t": table_name},
        ).scalar()

    q_tmp = _quote_ident(tmp_name)
    q_table = _quote_ident(table_name)
    quoted_cols = ", ".join(_quote_ident(c) for c in all_col_names)
    conn.execute(sa.text(f"DROP TABLE IF EXISTS {q_tmp}"))
    conn.execute(sa.text(new_sql))
    conn.execute(sa.text(f"INSERT INTO {q_tmp} ({quoted_cols}) SELECT {quoted_cols} FROM {q_table}"))
    conn.execute(sa.text(f"DROP TABLE {q_table}"))
    conn.execute(sa.text(f"ALTER TABLE {q_tmp} RENAME TO {q_table}"))
    for obj_sql in dependent_sqls:
        conn.execute(sa.text(obj_sql))

    if saved_seq is not None:
        updated = conn.execute(
            sa.text(
                "UPDATE sqlite_sequence SET seq = CASE WHEN seq < :seq THEN :seq ELSE seq END "
                "WHERE name = :t"
            ),
            {"seq": saved_seq, "t": table_name},
        ).rowcount
        if updated == 0:
            conn.execute(
                sa.text("INSERT INTO sqlite_sequence (name, seq) VALUES (:t, :seq)"),
                {"t": table_name, "seq": saved_seq},
            )

    post_col_map = {c["name"]: c for c in sa.inspect(conn).get_columns(table_name)}
    for col_name, precision, scale in target_cols:
        if col_name not in post_col_map or not _column_matches_target(
            post_col_map[col_name]["type"], precision, scale, to_numeric
        ):
            actual = post_col_map.get(col_name, {}).get("type")
            expected = f"NUMERIC({precision}, {scale})" if to_numeric else "FLOAT"
            raise RuntimeError(
                f"Post-rebuild verification failed for {table_name}.{col_name}: "
                f"expected {expected}, got {actual!r}"
            )


def _alter_columns(to_numeric: bool) -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())
    is_sqlite = conn.dialect.name == "sqlite"

    if is_sqlite:
        # Disable FK checks during SQLite table rebuilds so self/cross-table FKs remain intact.
        prev_fk = conn.execute(sa.text("PRAGMA foreign_keys")).scalar()
        conn.execute(sa.text("PRAGMA foreign_keys = OFF"))
        fk_after = conn.execute(sa.text("PRAGMA foreign_keys")).scalar()
        if fk_after != 0:
            raise RuntimeError(
                f"Cannot safely rebuild SQLite tables: PRAGMA foreign_keys is still {fk_after} "
                f"(SQLite ignores PRAGMA foreign_keys = OFF inside an active transaction)"
            )
    else:
        prev_fk = None

    succeeded = False
    try:
        for table_name, cols in _MIGRATED_TABLES:
            if table_name not in existing_tables:
                continue
            col_list = inspector.get_columns(table_name)
            col_map = {c["name"]: c for c in col_list}
            target_cols = [
                (name, p, s)
                for name, p, s in cols
                if name in col_map and not _column_matches_target(col_map[name]["type"], p, s, to_numeric)
            ]
            if not target_cols:
                continue
            if is_sqlite:
                table_sql = conn.execute(
                    sa.text("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = :t"),
                    {"t": table_name},
                ).scalar()
                if table_sql:
                    # On SQLite, Alembic's batch_alter_table promotes column-level CHECKs to
                    # table-level CHECKs (breaking earlier revisions' DROP COLUMN downgrades)
                    # and tries to reflect FK target tables even on partial DBs.
                    _sqlite_rebuild_preserving_inline_checks(
                        conn,
                        table_name,
                        table_sql,
                        [c["name"] for c in col_list],
                        target_cols,
                        to_numeric,
                    )
                    continue
            with op.batch_alter_table(table_name, schema=None) as batch_op:
                for col_name, precision, scale in target_cols:
                    col_info = col_map[col_name]
                    new_type = sa.Numeric(precision, scale) if to_numeric else sa.Float()
                    old_type = sa.Float() if to_numeric else sa.Numeric(precision, scale)
                    batch_op.alter_column(
                        col_name,
                        existing_type=old_type,
                        type_=new_type,
                        existing_nullable=col_info.get("nullable", True),
                        existing_server_default=col_info.get("default"),
                    )
        succeeded = True
    finally:
        if is_sqlite and prev_fk:
            # SQLite silently ignores PRAGMA foreign_keys = ON inside an open transaction.
            # Commit (on success) or roll back (on error) before restoring so FK enforcement stays ON.
            if not succeeded:
                if conn.in_transaction():
                    conn.rollback()
                conn.execute(sa.text("PRAGMA foreign_keys = ON"))
            else:
                ctx = op.get_context()
                if ctx._transaction is not None:
                    with ctx.autocommit_block():
                        conn.execute(sa.text("PRAGMA foreign_keys = ON"))
                else:
                    if conn.in_transaction():
                        conn.commit()
                    conn.execute(sa.text("PRAGMA foreign_keys = ON"))


def upgrade() -> None:
    _alter_columns(to_numeric=True)


def downgrade() -> None:
    _alter_columns(to_numeric=False)
