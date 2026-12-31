"""CUSTOMS-ADVANCE: Add supplier_invoices.advance_deducted_fx and allow ADVANCE_DEDUCTION charge_type.

Revision ID: d9f1b3c5e7a9
Revises: e4a6c8d0f2b4
Create Date: 2026-12-31

Owner Policy (DECISIONS.md 2026-12-31 §2):
- Add ``advance_deducted_fx NUMERIC(14, 2) NOT NULL DEFAULT 0`` to ``supplier_invoices``.
- Extend ``supplier_invoice_charges.ck_sic_charge_type`` to allow ``'ADVANCE_DEDUCTION'``.
- Preserve all indexes (including partial unique indexes), triggers, foreign keys,
  inline CHECK constraints, and ``sqlite_sequence`` on SQLite rebuilds.
- Reversible ``downgrade()`` restores the previous schema cleanly (refusing to silently
  drop rows if any ``ADVANCE_DEDUCTION`` charge exists).
"""
from __future__ import annotations

import re
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d9f1b3c5e7a9"
down_revision: Union[str, Sequence[str], None] = "e4a6c8d0f2b4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_OLD_CHARGE_TYPES = (
    "'FREIGHT','INSURANCE','PACKING','HANDLING','SURCHARGE','FINANCING_FEE','DISCOUNT','OTHER'"
)
_NEW_CHARGE_TYPES = (
    "'FREIGHT','INSURANCE','PACKING','HANDLING','SURCHARGE','FINANCING_FEE','DISCOUNT','ADVANCE_DEDUCTION','OTHER'"
)

_OLD_CHECK_EXPR = f"charge_type IN ({_OLD_CHARGE_TYPES})"
_NEW_CHECK_EXPR = f"charge_type IN ({_NEW_CHARGE_TYPES})"


def _quote_ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _sqlite_rebuild_with_ddl(
    conn: sa.Connection,
    table_name: str,
    new_table_sql: str,
    copy_cols: list[str],
) -> None:
    tmp_name = f"_alembic_tmp_{table_name}"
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
    quoted_cols = ", ".join(_quote_ident(c) for c in copy_cols)

    # Rename CREATE TABLE target to tmp_name
    tmp_sql, count = re.subn(
        rf"(?is)^(\s*CREATE\s+TABLE\s+)(?:IF\s+NOT\s+EXISTS\s+)?(?:\"{re.escape(table_name)}\"|`{re.escape(table_name)}`|\[{re.escape(table_name)}\]|{re.escape(table_name)})(\s*\()",
        rf"\1{q_tmp}\2",
        new_table_sql,
        count=1,
    )
    if count != 1:
        raise RuntimeError(f"Failed to rewrite CREATE TABLE header for {table_name}")

    # CREATE must fail on a name collision. Never discard an unrelated table.
    conn.exec_driver_sql(tmp_sql)
    conn.execute(sa.text(f"INSERT INTO {q_tmp} ({quoted_cols}) SELECT {quoted_cols} FROM {q_table}"))
    conn.execute(sa.text(f"DROP TABLE {q_table}"))
    conn.execute(sa.text(f"ALTER TABLE {q_tmp} RENAME TO {q_table}"))
    for obj_sql in dependent_sqls:
        conn.exec_driver_sql(obj_sql)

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


def _replace_charge_check(conn: sa.Connection, *, allow_advance: bool) -> None:
    table = "supplier_invoice_charges"
    target, source = (
        (_NEW_CHECK_EXPR, _OLD_CHECK_EXPR) if allow_advance else (_OLD_CHECK_EXPR, _NEW_CHECK_EXPR)
    )
    if conn.dialect.name != "sqlite":
        check_constraints = sa.inspect(conn).get_check_constraints(table)
        existing = next(
            (c for c in check_constraints if c.get("name") == "ck_sic_charge_type"),
            None,
        )
        if existing is not None:
            existing_sql = existing.get("sqltext") or ""
            if re.sub(r"\s+", "", target).upper() in re.sub(r"\s+", "", existing_sql).upper():
                return
            op.drop_constraint("ck_sic_charge_type", table, type_="check")
        op.create_check_constraint("ck_sic_charge_type", table, target)
        return

    sql = conn.execute(sa.text(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name=:name"
    ), {"name": table}).scalar_one()
    if re.sub(r"\s+", "", target).upper() in re.sub(r"\s+", "", sql).upper():
        return
    # The charges table is a leaf. Guard against unexpected inbound FKs so a DROP
    # cannot cascade. Foreign keys stay enabled for the entire migration.
    referenced = conn.execute(sa.text(
        "SELECT m.name FROM sqlite_master m JOIN pragma_foreign_key_list(m.name) fk "
        "WHERE m.type='table' AND fk.[table]=:name LIMIT 1"
    ), {"name": table}).scalar()
    if referenced:
        raise RuntimeError(f"Cannot safely rebuild {table}: referenced by {referenced}")
    tokens = re.findall(r"[A-Z_]+|[a-z_]+|'[A-Z_]+'|[(),]", source)
    pattern = r"\s*".join(re.escape(token) for token in tokens)
    new_sql, count = re.subn(pattern, target, sql, flags=re.IGNORECASE)
    if count != 1:
        raise RuntimeError("Unexpected ck_sic_charge_type definition")
    columns = [c["name"] for c in sa.inspect(conn).get_columns(table)]
    _sqlite_rebuild_with_ddl(conn, table, new_sql, columns)


def _transaction(conn: sa.Connection) -> None:
    # sqlite3 legacy mode does not start transactions for DDL.
    if conn.dialect.name == "sqlite" and not conn.connection.driver_connection.in_transaction:
        conn.exec_driver_sql("BEGIN")


def upgrade() -> None:
    conn = op.get_bind()
    _transaction(conn)
    inspector = sa.inspect(conn)
    tables = set(inspector.get_table_names())
    if "supplier_invoice_charges" in tables:
        _replace_charge_check(conn, allow_advance=True)
    if "supplier_invoices" in tables and "advance_deducted_fx" not in {
        col["name"] for col in inspector.get_columns("supplier_invoices")
    }:
        op.add_column("supplier_invoices", sa.Column(
            "advance_deducted_fx", sa.Numeric(14, 2), nullable=False, server_default=sa.text("0")
        ))


def downgrade() -> None:
    conn = op.get_bind()
    _transaction(conn)
    inspector = sa.inspect(conn)
    tables = set(inspector.get_table_names())
    has_header = "supplier_invoices" in tables and "advance_deducted_fx" in {
        col["name"] for col in inspector.get_columns("supplier_invoices")
    }
    if "supplier_invoice_charges" in tables and conn.execute(sa.text(
        "SELECT 1 FROM supplier_invoice_charges WHERE charge_type='ADVANCE_DEDUCTION' LIMIT 1"
    )).scalar():
        raise RuntimeError("Cannot downgrade without losing ADVANCE_DEDUCTION charges")
    if has_header and conn.execute(sa.text(
        "SELECT 1 FROM supplier_invoices WHERE advance_deducted_fx <> 0 LIMIT 1"
    )).scalar():
        raise RuntimeError("Cannot downgrade without losing advance_deducted_fx values")
    if "supplier_invoice_charges" in tables:
        _replace_charge_check(conn, allow_advance=False)
    if has_header:
        op.drop_column("supplier_invoices", "advance_deducted_fx")
