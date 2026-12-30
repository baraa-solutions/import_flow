"""Safety tests for SQLite table rebuild helpers in revision f8a0b2c4d6e9."""
from __future__ import annotations

import importlib.util
from pathlib import Path
from unittest.mock import patch

import pytest
import sqlalchemy as sa
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext
from sqlalchemy import create_engine


def _load_f8a0():
    mig_path = Path(__file__).resolve().parents[2] / "alembic" / "versions" / "f8a0b2c4d6e9_m4_core_financial_float_to_numeric.py"
    spec = importlib.util.spec_from_file_location("f8a0b2c4d6e9_mod", mig_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_comment_and_string_literal_containing_credit_limit_float_are_untouched():
    mod = _load_f8a0()
    ddl = """CREATE TABLE suppliers (
    supplier_id INTEGER PRIMARY KEY AUTOINCREMENT,
    -- legacy note: credit_limit FLOAT
    /* block note: credit_limit FLOAT */
    notes TEXT DEFAULT 'credit_limit FLOAT',
    credit_limit FLOAT NOT NULL,
    credit_limit_policy VARCHAR(10) NOT NULL DEFAULT 'BLOCK' CONSTRAINT ck_suppliers_credit_limit_policy CHECK (credit_limit_policy IN ('WARN', 'BLOCK'))
)"""
    rewritten = mod._rewrite_table_ddl_column_types(
        ddl, "suppliers", "_alembic_tmp_suppliers", [("credit_limit", 20, 6)], to_numeric=True
    )
    assert "-- legacy note: credit_limit FLOAT" in rewritten
    assert "/* block note: credit_limit FLOAT */" in rewritten
    assert "notes TEXT DEFAULT 'credit_limit FLOAT'" in rewritten
    assert "credit_limit NUMERIC(20, 6) NOT NULL," in rewritten
    assert "CONSTRAINT ck_suppliers_credit_limit_policy CHECK (credit_limit_policy IN ('WARN', 'BLOCK'))" in rewritten


@pytest.mark.parametrize("orig_type", ["NUMERIC", "DECIMAL", "NUMERIC(20)", "DECIMAL(20, 4)", "REAL", "DOUBLE PRECISION"])
def test_bare_and_single_arg_numeric_and_float_aliases_rewrite_to_numeric_20_6(orig_type: str):
    mod = _load_f8a0()
    ddl = f"CREATE TABLE suppliers (\n    supplier_id INTEGER PRIMARY KEY,\n    credit_limit {orig_type} NOT NULL\n)"
    rewritten = mod._rewrite_table_ddl_column_types(
        ddl, "suppliers", "_alembic_tmp_suppliers", [("credit_limit", 20, 6)], to_numeric=True
    )
    assert "credit_limit NUMERIC(20, 6) NOT NULL" in rewritten


def test_mismatched_quote_delimiters_in_header_are_rejected():
    mod = _load_f8a0()
    bad_ddl = 'CREATE TABLE "suppliers] (\n    supplier_id INTEGER PRIMARY KEY,\n    credit_limit FLOAT NOT NULL\n)'
    with pytest.raises(RuntimeError):
        mod._rewrite_table_ddl_column_types(
            bad_ddl, "suppliers", "_alembic_tmp_suppliers", [("credit_limit", 20, 6)], to_numeric=True
        )


def test_autoincrement_sqlite_sequence_high_water_mark_preserved(tmp_path: Path):
    mod = _load_f8a0()
    db_file = tmp_path / "seq_test.db"
    engine = create_engine(f"sqlite:///{db_file.as_posix()}")
    try:
        with engine.begin() as conn:
            conn.execute(sa.text("""
                CREATE TABLE suppliers (
                    supplier_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    "note""col" TEXT,
                    credit_limit FLOAT NOT NULL,
                    credit_limit_policy VARCHAR(10) NOT NULL DEFAULT 'BLOCK'
                        CONSTRAINT ck_suppliers_credit_limit_policy CHECK (credit_limit_policy IN ('WARN', 'BLOCK'))
                )
            """))
            conn.execute(sa.text('INSERT INTO suppliers ("note""col", credit_limit) VALUES (\'a\', 1.0), (\'b\', 2.0), (\'c\', 3.0)'))
            conn.execute(sa.text("DELETE FROM suppliers WHERE supplier_id IN (2, 3)"))
            seq_before = conn.execute(sa.text("SELECT seq FROM sqlite_sequence WHERE name = 'suppliers'")).scalar()
            assert seq_before == 3

        with engine.connect() as conn:
            orig_sql = conn.execute(sa.text("SELECT sql FROM sqlite_master WHERE type='table' AND name='suppliers'")).scalar()
            col_names = [c["name"] for c in sa.inspect(conn).get_columns("suppliers")]
            conn.execute(sa.text("PRAGMA foreign_keys = OFF"))
            mod._sqlite_rebuild_preserving_inline_checks(
                conn, "suppliers", orig_sql, col_names, [("credit_limit", 20, 6)], to_numeric=True
            )
            conn.commit()
            seq_after = conn.execute(sa.text("SELECT seq FROM sqlite_sequence WHERE name = 'suppliers'")).scalar()
            assert seq_after == 3
            conn.execute(sa.text('INSERT INTO suppliers ("note""col", credit_limit) VALUES (\'d\', 4.0)'))
            conn.commit()
            ids = [r[0] for r in conn.execute(sa.text("SELECT supplier_id FROM suppliers ORDER BY supplier_id")).fetchall()]
            assert ids == [1, 4]
            # Inline CHECK still allows DROP COLUMN on SQLite.
            conn.execute(sa.text("ALTER TABLE suppliers DROP COLUMN credit_limit_policy"))
            conn.commit()
    finally:
        engine.dispose()


def test_active_write_tx_ignoring_pragma_foreign_keys_off_raises_without_cascading(tmp_path: Path):
    mod = _load_f8a0()
    db_file = tmp_path / "fk_tx_test.db"
    engine = create_engine(f"sqlite:///{db_file.as_posix()}")
    try:
        with engine.begin() as conn:
            conn.execute(sa.text("CREATE TABLE suppliers (supplier_id INTEGER PRIMARY KEY, credit_limit FLOAT NOT NULL)"))
            conn.execute(sa.text(
                "CREATE TABLE child_rows ("
                "id INTEGER PRIMARY KEY, "
                "supplier_id INTEGER NOT NULL REFERENCES suppliers(supplier_id) ON DELETE CASCADE)"
            ))
            conn.execute(sa.text("INSERT INTO suppliers (supplier_id, credit_limit) VALUES (1, 100.0)"))
            conn.execute(sa.text("INSERT INTO child_rows (id, supplier_id) VALUES (10, 1)"))

        with engine.connect() as conn:
            conn.execute(sa.text("PRAGMA foreign_keys = ON"))
            assert conn.execute(sa.text("PRAGMA foreign_keys")).scalar() == 1
            # Start an active write transaction; SQLite silently ignores PRAGMA foreign_keys = OFF here.
            conn.execute(sa.text("UPDATE suppliers SET credit_limit = 101.0 WHERE supplier_id = 1"))
            assert conn.in_transaction()

            ctx = MigrationContext.configure(conn)
            fake_op = Operations(ctx)
            with patch.object(mod, "op", fake_op):
                with pytest.raises(RuntimeError, match="PRAGMA foreign_keys is still 1"):
                    mod._alter_columns(to_numeric=True)

            # Verify child row was NOT cascaded away and suppliers still exists intact.
            assert conn.execute(sa.text("SELECT COUNT(*) FROM child_rows")).scalar() == 1
            assert conn.execute(sa.text("SELECT COUNT(*) FROM suppliers")).scalar() == 1
    finally:
        engine.dispose()
