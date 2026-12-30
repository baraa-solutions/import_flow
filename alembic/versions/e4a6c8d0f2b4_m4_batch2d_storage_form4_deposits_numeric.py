"""M4-BATCH2D (Wave 4): Migrate 36 RELEASE_BLOCKER Float columns across 12 tables to Numeric(20,6)/(20,8)

Revision ID: e4a6c8d0f2b4
Revises: d3f5b7c9e1a3
Create Date: 2026-12-30

Scope (FLOAT_216_CLASSIFICATION.md Wave 4 / M4-BATCH2D):
- port_storage_accruals (6 cols): storage_charges_egp, reefer_plugging_charges_egp,
  xray_scan_fee_egp, scale_fee_egp, total_port_storage_egp, paid_amount_egp
- port_terminal_rates (6 cols): tier1_rate_per_day (20,8), tier2_rate_per_day (20,8),
  penal_rate_per_day (20,8), reefer_plugging_daily_fee, xray_scan_fee, scale_fee
- bank_form4_records (3 cols): fx_amount, daily_financing_cost, total_financing_delay_cost
- refundable_deposits_ledger (3 cols): deposit_amount, refunded_amount, deduction_amount
- container_deposit_ledgers (2 cols): deposit_amount_egp, deduction_amount_egp
- customs_special_regimes (2 cols): guarantee_amount, drawback_refund_amount
- reexport_dossiers (2 cols): duty_amount_refundable_egp, credit_note_amount_usd
- preferential_origin_verifications (1 col): provisional_escrow_amount
- shipment_containers (5 cols): demurrage_cost_fx, detention_cost_fx, storage_cost_egp,
  total_cost_egp, individual_demurrage_cost
- container_demurrage_charges (2 cols): daily_demurrage_rate (20,8), total_demurrage_amount
- split_shipment_allocations (3 cols): allocation_ratio (20,8), prorated_customs_cost,
  prorated_freight_cost
- cargo_claims_and_reservations (1 col): settled_amount (claimed_amount remains DEFERRED Float)

Explicitly untouched (DEFERRED / non-financial):
- form4_exemption_rules.max_amount_usd
- import_file_form4_exemptions.{amount_usd_snapshot, rolling_window_usd_snapshot}
- cargo_claims_and_reservations.claimed_amount
- shipment_containers weight columns
- split_shipment_allocations quantity columns

Precision mapping:
- Monetary columns -> NUMERIC(20, 6)
- Rate / ratio columns -> NUMERIC(20, 8)
- Full reversible downgrade() restores FLOAT.

Reuses the hardened comment-/literal-aware SQLite DDL rebuild helper pattern
from b1d3f5a7c9e1 (checks PRAGMA foreign_keys == 0 before DROP TABLE, preserves
inline CHECKs, FKs, indexes, triggers, and sqlite_sequence, skips no-op tables,
and verifies post-rebuild column types via fresh sa.inspect(conn)).
"""
from __future__ import annotations

import re
from typing import Optional, Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e4a6c8d0f2b4"
down_revision: Union[str, Sequence[str], None] = "d3f5b7c9e1a3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# (table_name, ((column_name, precision, scale), ...))
_MIGRATED_TABLES: tuple[tuple[str, tuple[tuple[str, int, int], ...]], ...] = (
    ("port_storage_accruals", (
        ("storage_charges_egp", 20, 6),
        ("reefer_plugging_charges_egp", 20, 6),
        ("xray_scan_fee_egp", 20, 6),
        ("scale_fee_egp", 20, 6),
        ("total_port_storage_egp", 20, 6),
        ("paid_amount_egp", 20, 6),
    )),
    ("port_terminal_rates", (
        ("tier1_rate_per_day", 20, 8),
        ("tier2_rate_per_day", 20, 8),
        ("penal_rate_per_day", 20, 8),
        ("reefer_plugging_daily_fee", 20, 6),
        ("xray_scan_fee", 20, 6),
        ("scale_fee", 20, 6),
    )),
    ("bank_form4_records", (
        ("fx_amount", 20, 6),
        ("daily_financing_cost", 20, 6),
        ("total_financing_delay_cost", 20, 6),
    )),
    ("refundable_deposits_ledger", (
        ("deposit_amount", 20, 6),
        ("refunded_amount", 20, 6),
        ("deduction_amount", 20, 6),
    )),
    ("container_deposit_ledgers", (
        ("deposit_amount_egp", 20, 6),
        ("deduction_amount_egp", 20, 6),
    )),
    ("customs_special_regimes", (
        ("guarantee_amount", 20, 6),
        ("drawback_refund_amount", 20, 6),
    )),
    ("reexport_dossiers", (
        ("duty_amount_refundable_egp", 20, 6),
        ("credit_note_amount_usd", 20, 6),
    )),
    ("preferential_origin_verifications", (
        ("provisional_escrow_amount", 20, 6),
    )),
    ("shipment_containers", (
        ("demurrage_cost_fx", 20, 6),
        ("detention_cost_fx", 20, 6),
        ("storage_cost_egp", 20, 6),
        ("total_cost_egp", 20, 6),
        ("individual_demurrage_cost", 20, 6),
    )),
    ("container_demurrage_charges", (
        ("daily_demurrage_rate", 20, 8),
        ("total_demurrage_amount", 20, 6),
    )),
    ("split_shipment_allocations", (
        ("allocation_ratio", 20, 8),
        ("prorated_customs_cost", 20, 6),
        ("prorated_freight_cost", 20, 6),
    )),
    ("cargo_claims_and_reservations", (
        ("settled_amount", 20, 6),
    )),
)

_SQLITE_NUMERIC_RE = (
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


def _scan_quoted(sql: str, pos: int, end: int, quote: str, close_quote: Optional[str] = None) -> int:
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


def _read_identifier(sql: str, pos: int, end: int) -> tuple[Optional[str], int]:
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
    n = len(orig_sql)
    pos = _skip_ws_and_comments(orig_sql, 0, n)
    m = re.match(
        r"CREATE\s+(?:TEMP(?:ORARY)?\s+)?TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?",
        orig_sql[pos:],
        re.IGNORECASE,
    )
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
    col_type: sa.types.TypeEngine,
    precision: Optional[int],
    scale: Optional[int],
) -> bool:
    if precision is None:
        return isinstance(col_type, sa.Float)
    return (
        isinstance(col_type, sa.Numeric)
        and not isinstance(col_type, sa.Float)
        and col_type.precision == precision
        and col_type.scale == scale
    )


def _rewrite_table_ddl_column_types(
    orig_sql: str,
    table_name: str,
    tmp_name: str,
    target_cols: list[tuple[str, Optional[int], Optional[int]]],
) -> str:
    header_sql = _rewrite_create_table_header(orig_sql, table_name, tmp_name)
    open_idx, close_idx = _find_create_table_parens(header_sql)
    body = header_sql[open_idx + 1 : close_idx]
    spans = _split_top_level_defs(body)

    targets = {
        name.lower(): (name, "FLOAT" if p is None else f"NUMERIC({p}, {s})")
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
            rf"({_SQLITE_NUMERIC_RE})(?=\s|,|\)|/\*|--|$)",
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
    target_cols: list[tuple[str, Optional[int], Optional[int]]],
) -> None:
    tmp_name = f"_alembic_tmp_{table_name}"
    new_sql = _rewrite_table_ddl_column_types(orig_sql, table_name, tmp_name, target_cols)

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
            post_col_map[col_name]["type"], precision, scale
        ):
            expected = "FLOAT" if precision is None else f"NUMERIC({precision}, {scale})"
            actual = post_col_map.get(col_name, {}).get("type")
            raise RuntimeError(
                f"Post-rebuild verification failed for {table_name}.{col_name}: "
                f"expected {expected}, got {actual!r}"
            )


def _apply_batch_type_change(to_float: bool) -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = set(inspector.get_table_names())

    pending: list[tuple[str, list[str], dict[str, dict], list[tuple[str, Optional[int], Optional[int]]]]] = []
    for table_name, cols in _MIGRATED_TABLES:
        if table_name not in existing_tables:
            continue
        col_list = inspector.get_columns(table_name)
        col_map = {c["name"]: c for c in col_list}
        target_cols: list[tuple[str, Optional[int], Optional[int]]] = []
        for col_name, prec, scale in cols:
            if col_name not in col_map:
                continue
            want_p: Optional[int] = None if to_float else prec
            want_s: Optional[int] = None if to_float else scale
            if not _column_matches_target(col_map[col_name]["type"], want_p, want_s):
                target_cols.append((col_name, want_p, want_s))
        if target_cols:
            pending.append((table_name, [c["name"] for c in col_list], col_map, target_cols))

    if not pending:
        return

    is_sqlite = conn.dialect.name == "sqlite"
    if not is_sqlite:
        for table_name, _all_cols, col_map, target_cols in pending:
            with op.batch_alter_table(table_name, schema=None) as batch_op:
                for col_name, p, s in target_cols:
                    col_info = col_map[col_name]
                    new_type = sa.Float() if p is None else sa.Numeric(p, s)
                    batch_op.alter_column(
                        col_name,
                        existing_type=col_info["type"],
                        type_=new_type,
                        existing_nullable=col_info.get("nullable", False),
                        existing_server_default=col_info.get("default"),
                    )
        return

    prev_fk = conn.execute(sa.text("PRAGMA foreign_keys")).scalar()
    ctx = op.get_context()
    if prev_fk:
        if ctx._transaction is not None:
            with ctx.autocommit_block():
                conn.execute(sa.text("PRAGMA foreign_keys = OFF"))
        else:
            if conn.in_transaction():
                conn.commit()
            conn.execute(sa.text("PRAGMA foreign_keys = OFF"))
    else:
        conn.execute(sa.text("PRAGMA foreign_keys = OFF"))

    fk_after = conn.execute(sa.text("PRAGMA foreign_keys")).scalar()
    if fk_after != 0:
        raise RuntimeError(
            f"Cannot safely rebuild SQLite tables for {revision}: PRAGMA foreign_keys is still {fk_after} "
            f"(SQLite ignores PRAGMA foreign_keys = OFF inside an active transaction)"
        )

    succeeded = False
    try:
        for table_name, all_col_names, _col_map, target_cols in pending:
            table_sql = conn.execute(
                sa.text("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = :t"),
                {"t": table_name},
            ).scalar()
            if not table_sql:
                raise RuntimeError(f"Could not read sqlite_master DDL for {table_name}")
            _sqlite_rebuild_preserving_inline_checks(
                conn,
                table_name,
                table_sql,
                all_col_names,
                target_cols,
            )
        succeeded = True
    finally:
        if prev_fk:
            if not succeeded:
                if conn.in_transaction():
                    conn.rollback()
                conn.execute(sa.text("PRAGMA foreign_keys = ON"))
            else:
                if ctx._transaction is not None:
                    with ctx.autocommit_block():
                        conn.execute(sa.text("PRAGMA foreign_keys = ON"))
                else:
                    if conn.in_transaction():
                        conn.commit()
                    conn.execute(sa.text("PRAGMA foreign_keys = ON"))


def upgrade() -> None:
    _apply_batch_type_change(to_float=False)


def downgrade() -> None:
    _apply_batch_type_change(to_float=True)
