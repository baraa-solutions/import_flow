"""M4-BATCH2C (Wave 3) verification tests for `import_files` central hub:
- Exact 18 RELEASE_BLOCKER columns are Numeric(20, 6) / Numeric(20, 8) in SQLAlchemy model
- Excluded columns (`estimated_cost`, `progress_percent`) remain Float
- ORM roundtrip preserves exact Decimal precision (no IEEE-754 float drift)
- Service/repository read paths work cleanly with Decimal values (no TypeError)
- Alembic d3f5b7c9e1a3 roundtrip: c2e4a6b8d0f2 -> upgrade -> upgrade (idempotent) -> downgrade -> upgrade
  with PRAGMA foreign_keys=ON, self-FKs + child FKs, all 7 inline column CHECKs actively rejecting bad
  values, sqlite_sequence (> max rowid), indexes, triggers, integrity_check=ok, foreign_key_check=[]
"""
from __future__ import annotations

import importlib.util
import os
import sqlite3
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext
from sqlalchemy import Float, Numeric, create_engine, event, inspect, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import database.models  # noqa: F401 - register all models
from database.database import Base
from modules.external_service_providers.model import ExternalServiceProvider
from modules.import_files.import_file_cost_service import get_landed_cost_summary_service
from modules.import_files.model import ImportFile
from modules.import_files.repository import get_search_insights
from modules.logistics_invoices.model import LogisticsServiceInvoice
from modules.broker_custody.model import CustomsBrokerAdvance

REPO_ROOT = Path(__file__).resolve().parents[2]
OLD_REV = "c2e4a6b8d0f2"
NEW_REV = "d3f5b7c9e1a3"

EXPECTED_TARGET_COLUMNS: list[tuple[str, int, int]] = [
    ("fob_foreign_amount", 20, 6),
    ("fob_exchange_rate", 20, 8),
    ("fob_total_egp", 20, 6),
    ("financing_markup_amount", 20, 6),
    ("financing_markup_egp", 20, 6),
    ("fob_customs_exchange_rate", 20, 8),
    ("fob_customs_value_egp", 20, 6),
    ("fob_unrealized_fx_egp", 20, 6),
    ("customs_duty_paid_amount", 20, 6),
    ("total_clearance_expenses_egp", 20, 6),
    ("inland_transport_cost_egp", 20, 6),
    ("financial_settlement_total_egp", 20, 6),
    ("actual_landed_cost_total_egp", 20, 6),
    ("actual_landed_cost_markup_factor", 20, 8),
    ("actual_landed_cost_variance_egp", 20, 6),
    ("actual_landed_cost_variance_pct", 20, 8),
    ("deemed_insurance_rate", 20, 8),
    ("deemed_insurance_amount_egp", 20, 6),
]

EXPECTED_COL_NAMES = [name for name, _p, _s in EXPECTED_TARGET_COLUMNS]


def _make_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    return engine, Session()


def _alembic_cfg(db_path: Path) -> Config:
    cfg = Config(str(REPO_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(REPO_ROOT / "alembic"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_path.as_posix()}")
    return cfg


def _sqlite_connect_fk_on(db_path: Path):
    engine = create_engine(f"sqlite:///{db_path.as_posix()}")

    @event.listens_for(engine, "connect")
    def _set_fk(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    return engine


def test_18_model_columns_exact_numeric_and_excluded_stay_float():
    table = Base.metadata.tables["import_files"]
    assert len(EXPECTED_TARGET_COLUMNS) == 18
    for col_name, prec, scale in EXPECTED_TARGET_COLUMNS:
        col = table.c[col_name]
        assert isinstance(col.type, Numeric) and not isinstance(col.type, Float), (
            f"import_files.{col_name} is {col.type!r}, expected Numeric"
        )
        assert col.type.precision == prec, (
            f"import_files.{col_name} precision {col.type.precision} != {prec}"
        )
        assert col.type.scale == scale, (
            f"import_files.{col_name} scale {col.type.scale} != {scale}"
        )

    # Explicitly excluded non-money columns MUST remain Float
    # (estimated_cost was migrated to Numeric(20, 6) in M4-BATCH3D / c8e0a2b4d6f8)
    for kept_float in ("progress_percent",):
        col = table.c[kept_float]
        assert isinstance(col.type, Float), (
            f"import_files.{kept_float} must remain Float, got {col.type!r}"
        )
    est_col = table.c["estimated_cost"]
    assert isinstance(est_col.type, Numeric) and not isinstance(est_col.type, Float)
    assert est_col.type.precision == 20 and est_col.type.scale == 6


def test_orm_roundtrip_preserves_exact_decimal_precision():
    engine, session = _make_session()
    try:
        imp = ImportFile(
            import_file_id=1,
            import_file_code="IMP-M4B2C-DEC-01",
            company_name="Sorour Logistics",
            supplier_name="Supplier Co",
            payment_term="LC",
            form4_classification="SUBJECT",
            fob_currency="USD",
            fob_foreign_amount=Decimal("123456.123456"),
            fob_exchange_rate=Decimal("48.50123456"),
            fob_total_egp=Decimal("5987774.261234"),
            financing_markup_amount=Decimal("1234.567891"),
            financing_markup_egp=Decimal("59878.067891"),
            fob_customs_exchange_rate=Decimal("48.45678901"),
            fob_customs_value_egp=Decimal("5982285.123456"),
            fob_unrealized_fx_egp=Decimal("-1234.567891"),
            customs_duty_paid_amount=Decimal("750000.654321"),
            total_clearance_expenses_egp=Decimal("125000.111111"),
            inland_transport_cost_egp=Decimal("45000.222222"),
            financial_settlement_total_egp=Decimal("920000.987654"),
            actual_landed_cost_total_egp=Decimal("6907775.248888"),
            actual_landed_cost_markup_factor=Decimal("1.15364654"),
            actual_landed_cost_variance_egp=Decimal("12345.678901"),
            actual_landed_cost_variance_pct=Decimal("0.17901234"),
            deemed_insurance_rate=Decimal("0.00512345"),
            deemed_insurance_amount_egp=Decimal("30678.054321"),
            estimated_cost=6895429.57,
            progress_percent=75.5,
            is_active=True,
        )
        session.add(imp)
        session.commit()
        session.expire_all()

        got = session.query(ImportFile).filter_by(import_file_id=1).one()
        expected_vals = {
            "fob_foreign_amount": Decimal("123456.123456"),
            "fob_exchange_rate": Decimal("48.50123456"),
            "fob_total_egp": Decimal("5987774.261234"),
            "financing_markup_amount": Decimal("1234.567891"),
            "financing_markup_egp": Decimal("59878.067891"),
            "fob_customs_exchange_rate": Decimal("48.45678901"),
            "fob_customs_value_egp": Decimal("5982285.123456"),
            "fob_unrealized_fx_egp": Decimal("-1234.567891"),
            "customs_duty_paid_amount": Decimal("750000.654321"),
            "total_clearance_expenses_egp": Decimal("125000.111111"),
            "inland_transport_cost_egp": Decimal("45000.222222"),
            "financial_settlement_total_egp": Decimal("920000.987654"),
            "actual_landed_cost_total_egp": Decimal("6907775.248888"),
            "actual_landed_cost_markup_factor": Decimal("1.15364654"),
            "actual_landed_cost_variance_egp": Decimal("12345.678901"),
            "actual_landed_cost_variance_pct": Decimal("0.17901234"),
            "deemed_insurance_rate": Decimal("0.00512345"),
            "deemed_insurance_amount_egp": Decimal("30678.054321"),
        }
        for col_name, exp in expected_vals.items():
            val = getattr(got, col_name)
            assert isinstance(val, Decimal), f"{col_name} returned {type(val)}, expected Decimal"
            assert val == exp, f"{col_name} got {val!r} != {exp!r}"

        assert isinstance(got.estimated_cost, Decimal)
        assert isinstance(got.progress_percent, float)
    finally:
        session.close()
        engine.dispose()


def test_import_files_summary_and_repo_stats_handle_decimal():
    engine, session = _make_session()
    try:
        imp = ImportFile(
            import_file_id=1,
            import_file_code="IMP-M4B2C-SVC-01",
            company_name="Sorour Logistics",
            supplier_name="Supplier Co",
            customs_duty_paid_amount=Decimal("10000.50"),
            total_clearance_expenses_egp=Decimal("5000.25"),
            inland_transport_cost_egp=Decimal("2500.75"),
            financial_settlement_total_egp=Decimal("17501.50"),
            actual_landed_cost_total_egp=Decimal("117501.50"),
            actual_landed_cost_markup_factor=Decimal("1.17501500"),
            actual_landed_cost_variance_egp=Decimal("501.50"),
            actual_landed_cost_variance_pct=Decimal("0.42863248"),
            estimated_cost=117000.0,
            is_active=True,
        )
        session.add(imp)
        session.commit()

        summary = get_landed_cost_summary_service(session, 1)
        # M1: every numeric value in the JSON dict has one consistent type (float, or None for nullable markup factor)
        assert type(summary["customs_duty"]["paid_amount_egp"]) is float
        assert summary["customs_duty"]["paid_amount_egp"] == 10000.5
        assert type(summary["clearance_expenses_egp"]) is float
        assert summary["clearance_expenses_egp"] == 5000.25
        assert type(summary["inland_transport"]["cost_egp"]) is float
        assert summary["inland_transport"]["cost_egp"] == 2500.75
        assert type(summary["financial_settlement"]["total_settled_egp"]) is float
        assert summary["financial_settlement"]["total_settled_egp"] == 17501.5
        assert type(summary["financial_settlement"]["actual_landed_cost_total_egp"]) is float
        assert summary["financial_settlement"]["actual_landed_cost_total_egp"] == 117501.5
        assert type(summary["financial_settlement"]["actual_landed_cost_markup_factor"]) is float
        assert summary["financial_settlement"]["actual_landed_cost_markup_factor"] == 1.175015
        assert type(summary["financial_settlement"]["actual_landed_cost_variance_egp"]) is float
        assert summary["financial_settlement"]["actual_landed_cost_variance_egp"] == 501.5
        assert type(summary["financial_settlement"]["actual_landed_cost_variance_pct"]) is float
        assert summary["financial_settlement"]["actual_landed_cost_variance_pct"] == 0.42863248

        stats = get_search_insights(session)
        assert stats["total_count"] == 1
        assert stats["avg_landed_cost"] == 117501.5
    finally:
        session.close()
        engine.dispose()


def _seed_import_files_pre_migration(db_path: Path) -> None:
    """Create schema with parent + child ImportFile rows, child FK rows, all 7 inline CHECKs,
    custom trigger, sqlite_sequence (> max rowid), FLOAT types on the 18 target columns,
    and stamp OLD_REV."""
    engine = create_engine(f"sqlite:///{db_path.as_posix()}")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    s = Session()

    broker = ExternalServiceProvider(
        provider_id=1,
        partner_code="BRK-2C-1",
        partner_name="Broker 2C",
        partner_type="Customs Broker",
        is_active=True,
    )
    parent = ImportFile(
        import_file_id=1,
        import_file_code="IMP-2C-PARENT",
        company_name="Sorour Logistics",
        supplier_name="Supplier A",
        payment_term="LC",
        form4_classification="SUBJECT",
        fob_currency="USD",
        fob_foreign_amount=Decimal("10000.50"),
        fob_exchange_rate=Decimal("48.50123456"),
        fob_total_egp=Decimal("485036.60"),
        financing_markup_amount=Decimal("200.25"),
        financing_markup_egp=Decimal("9712.37"),
        fob_customs_exchange_rate=Decimal("48.40000000"),
        fob_customs_value_egp=Decimal("484024.20"),
        fob_unrealized_fx_egp=Decimal("0.00"),
        customs_duty_paid_amount=Decimal("50000.75"),
        total_clearance_expenses_egp=Decimal("12000.25"),
        inland_transport_cost_egp=Decimal("8000.50"),
        financial_settlement_total_egp=Decimal("70001.50"),
        actual_landed_cost_total_egp=Decimal("555038.10"),
        actual_landed_cost_markup_factor=Decimal("1.14432210"),
        actual_landed_cost_variance_egp=Decimal("5038.10"),
        actual_landed_cost_variance_pct=Decimal("0.91601818"),
        deemed_insurance_rate=Decimal("0.00500000"),
        deemed_insurance_amount_egp=Decimal("2425.18"),
        estimated_cost=550000.0,
        progress_percent=80.0,
        is_active=True,
    )
    child = ImportFile(
        import_file_id=2,
        import_file_code="IMP-2C-CHILD",
        company_name="Sorour Logistics",
        supplier_name="Supplier B",
        parent_import_file_id=1,
        cloned_from_id=1,
        is_partial_shipment=True,
        payment_term="ADVANCE_PAYMENT",
        form4_classification="EXEMPT",
        fob_currency="EUR",
        fob_foreign_amount=Decimal("5000.00"),
        fob_exchange_rate=Decimal("52.12345678"),
        fob_total_egp=Decimal("260617.28"),
        financing_markup_amount=Decimal("0.00"),
        financing_markup_egp=Decimal("0.00"),
        fob_customs_exchange_rate=Decimal("52.00000000"),
        fob_customs_value_egp=Decimal("260000.00"),
        fob_unrealized_fx_egp=Decimal("-100.25"),
        customs_duty_paid_amount=Decimal("25000.00"),
        total_clearance_expenses_egp=Decimal("6000.00"),
        inland_transport_cost_egp=Decimal("4000.00"),
        financial_settlement_total_egp=Decimal("35000.00"),
        actual_landed_cost_total_egp=Decimal("295617.28"),
        actual_landed_cost_markup_factor=Decimal("1.13429655"),
        actual_landed_cost_variance_egp=Decimal("-382.72"),
        actual_landed_cost_variance_pct=Decimal("-0.12929730"),
        deemed_insurance_rate=Decimal("0.01000000"),
        deemed_insurance_amount_egp=Decimal("2606.17"),
        estimated_cost=296000.0,
        progress_percent=40.0,
        is_active=True,
    )
    s.add_all([broker, parent, child])
    s.flush()

    now = datetime(2026, 12, 30, 12, 0, 0)
    s.add(
        LogisticsServiceInvoice(
            invoice_id=1,
            invoice_code="LSI-2C-1",
            shipment_id=1,
            partner_id=1,
            partner_type="clearance",
            partner_name="Broker 2C",
            invoice_number="INV-2C-1",
            invoice_date=now,
            currency="EGP",
            total_amount_fx=Decimal("12000.25"),
            exchange_rate=Decimal("1.0"),
            total_amount_egp=Decimal("12000.25"),
            vat_amount=Decimal("0"),
            wht_amount=Decimal("0"),
            net_payable_egp=Decimal("12000.25"),
            paid_amount_egp=Decimal("0"),
            remaining_amount_egp=Decimal("12000.25"),
        )
    )
    s.add(
        CustomsBrokerAdvance(
            id=1,
            advance_code="CADV-2C-1",
            import_file_id=2,
            broker_id=1,
            broker_name="Broker 2C",
            advance_amount=Decimal("5000.00"),
            disbursement_date=date(2026, 12, 30),
            settled_amount=Decimal("0"),
            remaining_balance=Decimal("5000.00"),
        )
    )
    s.commit()
    s.close()
    engine.dispose()

    # Rebuild import_files with FLOAT on the 18 columns + AUTOINCREMENT (for sqlite_sequence)
    # + ALL 7 inline CHECKs preserved verbatim + custom trigger + stamp OLD_REV.
    con = sqlite3.connect(db_path)
    con.execute("PRAGMA foreign_keys=OFF")
    orig_sql = con.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='import_files'"
    ).fetchone()[0]
    rows = con.execute('SELECT * FROM "import_files"').fetchall()
    col_names = [r[1] for r in con.execute('PRAGMA table_info("import_files")').fetchall()]
    idx_sqls = [
        r[0]
        for r in con.execute(
            "SELECT sql FROM sqlite_master WHERE tbl_name='import_files' AND type='index' AND sql IS NOT NULL"
        ).fetchall()
    ]

    # Convert the 18 target columns back to FLOAT in the CREATE TABLE DDL
    float_sql = orig_sql.replace("NUMERIC(20, 6)", "FLOAT").replace("NUMERIC(20, 8)", "FLOAT")
    # Ensure AUTOINCREMENT exists so SQLite maintains sqlite_sequence for import_files
    if "AUTOINCREMENT" not in float_sql.upper():
        float_sql = float_sql.replace(
            "import_file_id INTEGER NOT NULL",
            "import_file_id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT",
            1,
        )
        # Remove duplicate table-level pk_import_files constraint if we promoted PK inline
        import re
        float_sql = re.sub(
            r",\s*CONSTRAINT\s+pk_import_files\s+PRIMARY\s+KEY\s*\(\s*import_file_id\s*\)",
            "",
            float_sql,
            flags=re.IGNORECASE,
        )

    # Assert all 7 inline CHECKs are present in the pre-migration DDL
    for ck_name in (
        "payment_term",
        "fob_foreign_amount",
        "fob_exchange_rate",
        "fob_total_egp",
        "financing_markup_amount",
        "financing_markup_egp",
        "form4_classification",
    ):
        assert ck_name in float_sql and "CHECK" in float_sql.upper(), (
            f"Missing inline CHECK for {ck_name} in seeded DDL"
        )

    con.execute('DROP TABLE "import_files"')
    con.execute(float_sql)
    placeholders = ",".join("?" for _ in col_names)
    quoted = ",".join(f'"{c}"' for c in col_names)
    con.executemany(f'INSERT INTO "import_files" ({quoted}) VALUES ({placeholders})', rows)
    # Bump sqlite_sequence strictly above max(import_file_id) = 2
    con.execute("UPDATE sqlite_sequence SET seq = 100 WHERE name = 'import_files'")
    for idx_sql in idx_sqls:
        con.execute(idx_sql)

    con.execute(
        "CREATE TRIGGER trg_import_files_test_preserve AFTER INSERT ON import_files "
        "BEGIN SELECT 1; END"
    )
    con.execute("CREATE TABLE IF NOT EXISTS alembic_version (version_num VARCHAR(32) NOT NULL)")
    con.execute("DELETE FROM alembic_version")
    con.execute("INSERT INTO alembic_version (version_num) VALUES (?)", (OLD_REV,))
    con.commit()
    con.close()


def _snapshot_metrics(db_path: Path):
    con = sqlite3.connect(db_path)
    try:
        count = con.execute('SELECT COUNT(*) FROM "import_files"').fetchone()[0]
        sum_expr = ", ".join(f'SUM("{c}")' for c in EXPECTED_COL_NAMES)
        sums = con.execute(f'SELECT {sum_expr} FROM "import_files"').fetchone()
        child_counts = (
            con.execute('SELECT COUNT(*) FROM "logistics_service_invoices"').fetchone()[0],
            con.execute('SELECT COUNT(*) FROM "customs_broker_advances"').fetchone()[0],
        )
        triggers = {
            r[0]
            for r in con.execute("SELECT name FROM sqlite_master WHERE type='trigger'").fetchall()
        }
        indexes = sorted(
            r[0]
            for r in con.execute(
                "SELECT name FROM sqlite_master WHERE tbl_name='import_files' AND type='index' AND sql IS NOT NULL"
            ).fetchall()
        )
        seq_row = con.execute(
            "SELECT seq FROM sqlite_sequence WHERE name='import_files'"
        ).fetchone() if con.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='sqlite_sequence'"
        ).fetchone() else None
        seq = seq_row[0] if seq_row else None
        return count, sums, child_counts, triggers, indexes, seq
    finally:
        con.close()


def _assert_all_7_inline_checks_enforced(db_path: Path) -> None:
    con = sqlite3.connect(db_path)
    try:
        con.execute("PRAGMA foreign_keys=ON")
        bad_updates = [
            ("payment_term", "INVALID_TERM"),
            ("fob_foreign_amount", -1),
            ("fob_exchange_rate", 0),
            ("fob_exchange_rate", -5),
            ("fob_total_egp", -0.01),
            ("financing_markup_amount", -1),
            ("financing_markup_egp", -1),
            ("form4_classification", "INVALID_CLASS"),
        ]
        for col_name, bad_val in bad_updates:
            with pytest.raises(sqlite3.IntegrityError):
                con.execute(
                    f'UPDATE import_files SET "{col_name}" = ? WHERE import_file_id = 1',
                    (bad_val,),
                )
        # Child FK enforcement check: nonexistent parent import_file_id must fail
        with pytest.raises(sqlite3.IntegrityError):
            con.execute(
                "UPDATE customs_broker_advances SET import_file_id = 99999 WHERE id = 1"
            )
    finally:
        con.close()


def test_alembic_roundtrip_inline_checks_fk_seq_triggers_indexes(tmp_path):
    db_path = tmp_path / "m4_batch2c_roundtrip.db"
    _seed_import_files_pre_migration(db_path)
    count_0, sums_0, children_0, triggers_0, indexes_0, seq_0 = _snapshot_metrics(db_path)
    assert count_0 == 2
    assert children_0 == (1, 1)
    assert "trg_import_files_test_preserve" in triggers_0
    assert seq_0 == 100
    _assert_all_7_inline_checks_enforced(db_path)

    cfg = _alembic_cfg(db_path)
    prev_env = os.environ.get("DATABASE_PATH")
    os.environ["DATABASE_PATH"] = str(db_path)
    try:
        # 1. Upgrade with PRAGMA foreign_keys=ON enforced on the migration connection
        eng = _sqlite_connect_fk_on(db_path)
        with eng.connect() as conn:
            cfg.attributes["connection"] = conn
            command.upgrade(cfg, NEW_REV)
            assert conn.execute(text("PRAGMA foreign_keys")).scalar() == 1
        eng.dispose()

        eng = create_engine(f"sqlite:///{db_path.as_posix()}")
        insp = inspect(eng)
        cmap = {c["name"]: c["type"] for c in insp.get_columns("import_files")}
        for col_name, prec, scale in EXPECTED_TARGET_COLUMNS:
            t = cmap[col_name]
            assert isinstance(t, Numeric) and not isinstance(t, Float) and t.precision == prec and t.scale == scale, (
                f"import_files.{col_name} expected NUMERIC({prec}, {scale}), got {t!r}"
            )
        assert isinstance(cmap["estimated_cost"], Float)
        assert isinstance(cmap["progress_percent"], Float)
        with eng.connect() as conn:
            assert conn.execute(text("PRAGMA integrity_check")).scalar() == "ok"
            assert conn.execute(text("PRAGMA foreign_key_check")).fetchall() == []
            assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == NEW_REV
        eng.dispose()

        count_1, sums_1, children_1, triggers_1, indexes_1, seq_1 = _snapshot_metrics(db_path)
        assert count_1 == count_0
        assert sums_1 == sums_0
        assert children_1 == children_0
        assert triggers_1 == triggers_0
        assert indexes_1 == indexes_0
        assert seq_1 == seq_0
        _assert_all_7_inline_checks_enforced(db_path)

        # 2. Idempotent re-run of upgrade() on already-migrated schema
        mig_files = list((REPO_ROOT / "alembic" / "versions").glob(f"{NEW_REV}_*.py"))
        assert len(mig_files) == 1
        spec = importlib.util.spec_from_file_location("m4_b2c_mig", mig_files[0])
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        eng = _sqlite_connect_fk_on(db_path)
        with eng.connect() as conn:
            ctx = MigrationContext.configure(conn)
            with Operations.context(ctx):
                mod.upgrade()
            conn.commit()
            assert conn.execute(text("PRAGMA foreign_keys")).scalar() == 1
            assert conn.execute(text("PRAGMA integrity_check")).scalar() == "ok"
            assert conn.execute(text("PRAGMA foreign_key_check")).fetchall() == []
        eng.dispose()

        # 3. Downgrade back to OLD_REV (FLOAT)
        eng = _sqlite_connect_fk_on(db_path)
        with eng.connect() as conn:
            cfg.attributes["connection"] = conn
            command.downgrade(cfg, OLD_REV)
            assert conn.execute(text("PRAGMA foreign_keys")).scalar() == 1
        eng.dispose()

        eng = create_engine(f"sqlite:///{db_path.as_posix()}")
        insp = inspect(eng)
        cmap = {c["name"]: c["type"] for c in insp.get_columns("import_files")}
        for col_name, _p, _s in EXPECTED_TARGET_COLUMNS:
            assert isinstance(cmap[col_name], Float), (
                f"Expected Float after downgrade on import_files.{col_name}, got {cmap[col_name]!r}"
            )
        with eng.connect() as conn:
            assert conn.execute(text("PRAGMA integrity_check")).scalar() == "ok"
            assert conn.execute(text("PRAGMA foreign_key_check")).fetchall() == []
            assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == OLD_REV
        eng.dispose()
        _assert_all_7_inline_checks_enforced(db_path)

        # 4. Re-upgrade to NEW_REV
        eng = _sqlite_connect_fk_on(db_path)
        with eng.connect() as conn:
            cfg.attributes["connection"] = conn
            command.upgrade(cfg, NEW_REV)
            assert conn.execute(text("PRAGMA foreign_keys")).scalar() == 1
        eng.dispose()

        count_2, sums_2, children_2, triggers_2, indexes_2, seq_2 = _snapshot_metrics(db_path)
        assert count_2 == count_0
        assert sums_2 == sums_0
        assert children_2 == children_0
        assert triggers_2 == triggers_0
        assert indexes_2 == indexes_0
        assert seq_2 == seq_0
        _assert_all_7_inline_checks_enforced(db_path)
    finally:
        if prev_env is None:
            os.environ.pop("DATABASE_PATH", None)
        else:
            os.environ["DATABASE_PATH"] = prev_env


def test_h1_experience_guide_find_similar_shipments_decimal_minus_float():
    """H1: f.actual_landed_cost_total_egp (Decimal) - f.estimated_cost (float) must not raise TypeError."""
    from modules.experience_guide.repository import ExperienceGuideRepository

    engine, session = _make_session()
    try:
        target = ImportFile(
            import_file_id=1,
            import_file_code="IMP-H1-TARGET",
            company_name="Sorour",
            supplier_name="Shared Supplier Co",
            hs_code="8471.30",
            estimated_cost=100000.0,
            is_active=True,
        )
        candidate = ImportFile(
            import_file_id=2,
            import_file_code="IMP-H1-CAND",
            company_name="Sorour",
            supplier_name="Shared Supplier Co",
            hs_code="8471.30",
            estimated_cost=100000.0,
            actual_landed_cost_total_egp=Decimal("112500.50"),
            actual_landed_cost_variance_pct=None,  # forces the fallback branch at repo line 603-605
            is_active=True,
        )
        session.add_all([target, candidate])
        session.flush()
        # Explicitly NULL out actual_landed_cost_variance_pct (column default is Decimal("0"))
        session.execute(
            text("UPDATE import_files SET actual_landed_cost_variance_pct = NULL WHERE import_file_id = 2")
        )
        session.commit()

        repo = ExperienceGuideRepository(session)
        results = repo.find_similar_shipments(1, limit=5)
        assert len(results) == 1
        assert results[0]["import_file_code"] == "IMP-H1-CAND"
        assert type(results[0]["cost_variance_pct"]) is float
        assert results[0]["cost_variance_pct"] == 12.5
    finally:
        session.close()
        engine.dispose()


def test_h2_autonomous_engine_cost_variance_patterns_json_serializable():
    """H2: mine_cost_variance_patterns & run_pattern_scan must persist JSON with no Decimal TypeError."""
    import json
    from modules.experience_guide.autonomous_engine import AutonomousLearningEngine
    from modules.experience_guide.model import GuideEntry

    engine, session = _make_session()
    try:
        for i in range(3):
            session.add(
                ImportFile(
                    import_file_id=i + 1,
                    import_file_code=f"IMP-H2-{i + 1}",
                    company_name="Sorour",
                    supplier_name=f"Supp {i + 1}",
                    port_of_discharge="Alexandria Port",
                    estimated_cost=100000.0,
                    actual_landed_cost_total_egp=Decimal("115000.25"),
                    actual_landed_cost_variance_egp=Decimal("15000.25"),
                    actual_landed_cost_variance_pct=Decimal("15.25000000"),
                    is_active=True,
                )
            )
        session.commit()

        patterns = AutonomousLearningEngine.mine_cost_variance_patterns(session)
        assert len(patterns) == 1
        cand = patterns[0]
        # Must be strictly JSON-serializable without default=str
        dumped_files = json.dumps(cand.contributing_files, ensure_ascii=False)
        assert "15000.25" in dumped_files
        assert type(cand.contributing_files[0]["variance_egp"]) is float
        assert type(cand.msg.params["avg_variance_pct"]) is float
        json.dumps(cand.msg.params, ensure_ascii=False)

        # Full DB write path (JSON column msg_params + contributing_files_json)
        AutonomousLearningEngine.run_full_autonomous_cycle(session)
        entries = session.query(GuideEntry).filter_by(pattern_category="COST_VARIANCE").all()
        assert len(entries) == 1
        assert type(entries[0].msg_params["avg_variance_pct"]) is float
        assert entries[0].msg_params["avg_variance_pct"] == 15.2
        parsed = json.loads(entries[0].contributing_files_json)
        assert parsed[0]["variance_egp"] == 15000.25
    finally:
        session.close()
        engine.dispose()


def test_h3_lifecycle_kanban_board_reads_decimal_cost_variance_pct():
    """H3: Kanban Cost Variance KPI must accept Decimal (not silently drop to None)."""
    from modules.lifecycle_board.lifecycle_kanban_service import get_board_summary_service
    from modules.lifecycle_board.model import ShipmentStageActivity

    engine, session = _make_session()
    try:
        imp = ImportFile(
            import_file_id=1,
            import_file_code="IMP-H3-KANBAN",
            company_name="Sorour",
            supplier_name="Supplier H3",
            actual_landed_cost_variance_pct=Decimal("6.78901234"),
            is_active=True,
            status="In Progress",
        )
        session.add(imp)
        session.flush()
        session.add(
            ShipmentStageActivity(
                import_file_code="IMP-H3-KANBAN",
                step_code="STEP_05",
                status="In-Progress",
                started_at=datetime.now(timezone.utc),
            )
        )
        session.commit()

        board = get_board_summary_service(session)
        cards = [c for c in board.all_shipments if c.import_file_code == "IMP-H3-KANBAN"]
        assert len(cards) == 1
        assert cards[0].kpi_metrics is not None
        assert cards[0].kpi_metrics.cost_variance_pct is not None
        assert type(cards[0].kpi_metrics.cost_variance_pct) is float
        assert cards[0].kpi_metrics.cost_variance_pct == 6.79
        assert cards[0].kpi_metrics.risk_level == "CRITICAL"
    finally:
        session.close()
        engine.dispose()
