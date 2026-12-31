"""M4-BATCH2B (Wave 2 — trade_finance) verification tests:
- All 10 RELEASE_BLOCKER columns across 3 tables are exact Numeric(20, 6)/(20, 8) in SQLAlchemy models
- ORM roundtrip preserves exact Decimal precision (no IEEE-754 float drift)
- Service math uses pure Decimal + explicit ROUND_HALF_UP (no Decimal/float TypeError, no banker's rounding)
- External callers compatibility (actual_settlement_service, fob_valuation_service, suppliers/ledger_service)
- Alembic c2e4a6b8d0f2 roundtrip: b1d3f5a7c9e1 -> upgrade -> upgrade (idempotent) -> downgrade -> upgrade
  with PRAGMA foreign_keys=ON, inline CHECK enforcement, triggers, indexes (incl. partial unique index),
  sqlite_sequence preservation, multi-currency totals parity, integrity_check=ok, foreign_key_check=[]
- Snapshot copy upgrade to c2e4a6b8d0f2 with 0 Wave 2 drift
"""
from __future__ import annotations

import importlib.util
import os
import shutil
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
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import database.models  # noqa: F401 - register all models
from database.database import Base
from modules.financial_settlement.actual_settlement_service import _trade_finance_cost_invoices
from modules.financial_settlement.fob_valuation_service import collect_fx_anchor_events
from modules.import_files.model import ImportFile
from modules.suppliers.ledger_service import _instrument_settlement_rate
from modules.suppliers.model import Supplier, SupplierLedgerEntry
from modules.trade_finance.model import (
    FxHedgingAndVariance,
    ImportFinanceInstrument,
    LcBankCharge,
)
from modules.trade_finance.schemas import (
    FxHedgingAndVarianceCreate,
    FxHedgingAndVarianceUpdate,
    ImportFinanceInstrumentCreate,
    ImportFinanceInstrumentUpdate,
    LcBankChargeCreate,
)
from modules.trade_finance.service import TradeFinanceService

REPO_ROOT = Path(__file__).resolve().parents[2]
SNAPSHOT_PATH = Path(r"F:\sorour_program\snapshots\sorour_logistics_snapshot_20261229_211103.db")
OLD_REV = "b1d3f5a7c9e1"
NEW_REV = "c2e4a6b8d0f2"

EXPECTED_TARGET_COLUMNS: dict[str, list[tuple[str, int, int]]] = {
    "import_finance_instruments": [
        ("amount", 20, 6),
        ("tolerance_percentage", 20, 8),
    ],
    "lc_bank_charges": [
        ("amount", 20, 6),
        ("amount_egp", 20, 6),
    ],
    "fx_hedging_and_variance": [
        ("original_amount", 20, 6),
        ("booking_rate", 20, 8),
        ("booking_total_egp", 20, 6),
        ("settlement_rate", 20, 8),
        ("settlement_total_egp", 20, 6),
        ("variance_amount_egp", 20, 6),
    ],
}


def _make_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    return engine, Session()


def _seed_import_file(session, file_id: int = 1, code: str = "IMP-2026-M4B2B") -> ImportFile:
    imp = ImportFile(
        import_file_id=file_id,
        import_file_code=code,
        company_name="Sorour Logistics",
        supplier_name="Global Supplier Ltd",
        is_active=True,
    )
    session.add(imp)
    session.commit()
    return imp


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


def test_all_10_model_columns_are_exact_numeric():
    total = 0
    for table_name, cols in EXPECTED_TARGET_COLUMNS.items():
        table = Base.metadata.tables[table_name]
        for col_name, prec, scale in cols:
            col = table.c[col_name]
            assert isinstance(col.type, Numeric), f"{table_name}.{col_name} is {col.type!r}, expected Numeric"
            assert col.type.precision == prec, f"{table_name}.{col_name} precision {col.type.precision} != {prec}"
            assert col.type.scale == scale, f"{table_name}.{col_name} scale {col.type.scale} != {scale}"
            total += 1
    assert total == 10


def test_orm_roundtrip_preserves_exact_decimal_precision():
    engine, session = _make_session()
    try:
        _seed_import_file(session)
        inst = ImportFinanceInstrument(
            instrument_type="LC",
            instrument_number="LC-PREC-2026-01",
            import_file_id=1,
            issuing_bank="NBE",
            currency="USD",
            amount=Decimal("250123.654321"),
            tolerance_percentage=Decimal("5.12345678"),
            status="ISSUED",
        )
        inst.charges.append(
            LcBankCharge(
                charge_type="ISSUANCE_COMMISSION",
                currency="USD",
                amount=Decimal("1250.987654"),
                amount_egp=Decimal("60675.123456"),
                debit_date=date(2026, 12, 1),
            )
        )
        inst.fx_records.append(
            FxHedgingAndVariance(
                foreign_currency="USD",
                original_amount=Decimal("100000.123456"),
                booking_date=date(2026, 12, 1),
                booking_rate=Decimal("48.50123456"),
                booking_total_egp=Decimal("4850129.443741"),
                settlement_date=date(2026, 12, 15),
                settlement_rate=Decimal("49.12345678"),
                settlement_total_egp=Decimal("4912351.743377"),
                variance_amount_egp=Decimal("62222.299636"),
                variance_nature="UNFAVORABLE_LOSS",
            )
        )
        session.add(inst)
        session.commit()
        session.expire_all()

        got = session.query(ImportFinanceInstrument).one()
        assert isinstance(got.amount, Decimal)
        assert got.amount == Decimal("250123.654321")
        assert isinstance(got.tolerance_percentage, Decimal)
        assert got.tolerance_percentage == Decimal("5.12345678")

        chg = got.charges[0]
        assert isinstance(chg.amount, Decimal)
        assert chg.amount == Decimal("1250.987654")
        assert isinstance(chg.amount_egp, Decimal)
        assert chg.amount_egp == Decimal("60675.123456")

        fx = got.fx_records[0]
        assert isinstance(fx.original_amount, Decimal)
        assert fx.original_amount == Decimal("100000.123456")
        assert isinstance(fx.booking_rate, Decimal)
        assert fx.booking_rate == Decimal("48.50123456")
        assert isinstance(fx.booking_total_egp, Decimal)
        assert fx.booking_total_egp == Decimal("4850129.443741")
        assert isinstance(fx.settlement_rate, Decimal)
        assert fx.settlement_rate == Decimal("49.12345678")
        assert isinstance(fx.settlement_total_egp, Decimal)
        assert fx.settlement_total_egp == Decimal("4912351.743377")
        assert isinstance(fx.variance_amount_egp, Decimal)
        assert fx.variance_amount_egp == Decimal("62222.299636")
    finally:
        session.close()
        engine.dispose()


def test_service_uses_decimal_round_half_up_and_external_callers_compatible():
    engine, session = _make_session()
    try:
        imp = _seed_import_file(session)
        svc = TradeFinanceService(session)

        # Create and update instrument with float inputs (must store Decimal, no TypeError)
        inst = svc.create_instrument(
            ImportFinanceInstrumentCreate(
                instrument_type="LC",
                instrument_number="LC-SVC-2026-01",
                import_file_id=imp.import_file_id,
                issuing_bank="CIB",
                currency="USD",
                amount=10000.25,
                tolerance_percentage=2.5,
            )
        )
        assert isinstance(inst.amount, Decimal)
        assert inst.amount == Decimal("10000.250000")
        assert isinstance(inst.tolerance_percentage, Decimal)
        assert inst.tolerance_percentage == Decimal("2.50000000")

        inst = svc.update_instrument(
            inst.id,
            ImportFinanceInstrumentUpdate(amount=12345.6789, tolerance_percentage=3.12345678, status="ISSUED", version=inst.version),
        )
        assert isinstance(inst.amount, Decimal)
        assert inst.amount == Decimal("12345.678900")
        assert isinstance(inst.tolerance_percentage, Decimal)
        assert inst.tolerance_percentage == Decimal("3.12345678")

        # Bank charge with float inputs -> Decimal
        chg = svc.add_bank_charge(
            inst.id,
            LcBankChargeCreate(
                charge_type="ISSUANCE_COMMISSION",
                currency="USD",
                amount=100.123456,
                amount_egp=4855.987654,
                debit_date=date(2026, 12, 1),
            ),
        )
        assert isinstance(chg.amount, Decimal)
        assert chg.amount == Decimal("100.123456")
        assert isinstance(chg.amount_egp, Decimal)
        assert chg.amount_egp == Decimal("4855.987654")

        # FX create — half-up tie case:
        # 100.0 * 0.02675 = 2.675 -> ROUND_HALF_UP = 2.68 (Python float round(2.675, 2) gives 2.67!)
        # 100.0 * 0.02685 = 2.685 -> ROUND_HALF_UP = 2.69
        # variance = 2.69 - 2.68 = 0.01 (UNFAVORABLE_LOSS)
        fx = svc.add_fx_record(
            inst.id,
            FxHedgingAndVarianceCreate(
                foreign_currency="USD",
                original_amount=100.0,
                booking_date=date(2026, 12, 1),
                booking_rate=0.02675,
                settlement_date=date(2026, 12, 5),
                settlement_rate=0.02685,
            ),
        )
        assert isinstance(fx.booking_total_egp, Decimal)
        assert fx.booking_total_egp == Decimal("2.68")
        assert isinstance(fx.settlement_total_egp, Decimal)
        assert fx.settlement_total_egp == Decimal("2.69")
        assert isinstance(fx.variance_amount_egp, Decimal)
        assert fx.variance_amount_egp == Decimal("0.01")
        assert fx.variance_nature == "UNFAVORABLE_LOSS"

        # FX update with float settlement_rate against Decimal ORM columns (previously TypeError!)
        # 100.0 * 0.02665 = 2.665 -> ROUND_HALF_UP = 2.67; variance = 2.67 - 2.68 = -0.01 (FAVORABLE_GAIN)
        fx_upd = svc.update_fx_record(
            fx.id,
            FxHedgingAndVarianceUpdate(settlement_rate=0.02665, settlement_date=date(2026, 12, 10), version=fx.version),
        )
        assert isinstance(fx_upd.settlement_total_egp, Decimal)
        assert fx_upd.settlement_total_egp == Decimal("2.67")
        assert isinstance(fx_upd.variance_amount_egp, Decimal)
        assert fx_upd.variance_amount_egp == Decimal("-0.01")
        assert fx_upd.variance_nature == "FAVORABLE_GAIN"

        # NEUTRAL variance check
        fx_neutral = svc.update_fx_record(
            fx.id,
            FxHedgingAndVarianceUpdate(settlement_rate=0.02675, version=fx_upd.version),
        )
        assert fx_neutral.settlement_total_egp == Decimal("2.68")
        assert fx_neutral.variance_amount_egp == Decimal("0.00")
        assert fx_neutral.variance_nature == "NEUTRAL"

        # Settle to non-zero loss so external callers exercise both bank charge and FX variance
        svc.update_fx_record(fx.id, FxHedgingAndVarianceUpdate(settlement_rate=0.02775, version=fx_neutral.version))

        # External caller 1: actual_settlement_service._trade_finance_cost_invoices
        cost_rows = _trade_finance_cost_invoices(session, imp.import_file_id)
        assert len(cost_rows) == 2
        by_id = {r.invoice_id: r for r in cost_rows}
        assert by_id[f"TMF-CHG-{chg.id}"].amount_egp == 4855.99
        assert by_id[f"TMF-FX-{fx.id}"].amount_egp == 0.1

        # External caller 2: fob_valuation_service.collect_fx_anchor_events
        anchors = collect_fx_anchor_events(session, imp)
        assert len(anchors) == 1
        assert anchors[0].foreign_amount == 100.0
        assert anchors[0].egp_amount == 2.68

        # External caller 3: suppliers.ledger_service._instrument_settlement_rate
        session.refresh(inst)
        rate = _instrument_settlement_rate(inst, "USD")
        assert rate == pytest.approx(2.78 / 100.0)
    finally:
        session.close()
        engine.dispose()


def _seed_3_tables_multi_currency(db_path: Path) -> None:
    engine = create_engine(f"sqlite:///{db_path.as_posix()}")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    s = Session()

    imp1 = ImportFile(
        import_file_id=1, import_file_code="IMP-USD-1", company_name="Sorour", supplier_name="Sup 1", is_active=True
    )
    imp2 = ImportFile(
        import_file_id=2, import_file_code="IMP-EUR-2", company_name="Sorour", supplier_name="Sup 2", is_active=True
    )
    sup = Supplier(
        supplier_id=1,
        supplier_code="SUP-1",
        company_name="Sup 1 Co",
        supplier_type="Manufacturer",
        registration_type="Exporter",
        foreign_exporter_id="EXP-SUP-1",
        foreign_exporter_country="China",
        foreign_exporter_country_code="CN",
        address="Shanghai, China",
    )
    s.add_all([imp1, imp2, sup])
    s.flush()

    lc_usd = ImportFinanceInstrument(
        id=1,
        instrument_type="LC",
        instrument_number="LC-USD-001",
        import_file_id=1,
        issuing_bank="NBE",
        currency="USD",
        amount=Decimal("50000.250000"),
        tolerance_percentage=Decimal("5.00000000"),
        status="ISSUED",
    )
    cad_eur = ImportFinanceInstrument(
        id=2,
        instrument_type="CAD",
        instrument_number="CAD-EUR-002",
        import_file_id=2,
        issuing_bank="CIB",
        currency="EUR",
        amount=Decimal("30000.750000"),
        tolerance_percentage=Decimal("2.50000000"),
        status="ACCEPTED",
    )
    s.add_all([lc_usd, cad_eur])
    s.flush()

    # All 3 incoming FK child tables populated
    s.add_all([
        LcBankCharge(
            id=1, finance_instrument_id=1, charge_type="ISSUANCE_COMMISSION", currency="USD",
            amount=Decimal("250.500000"), amount_egp=Decimal("12149.250000"), debit_date=date(2026, 12, 1),
        ),
        LcBankCharge(
            id=2, finance_instrument_id=2, charge_type="SWIFT_CHARGE", currency="EGP",
            amount=Decimal("500.000000"), amount_egp=Decimal("500.000000"), debit_date=date(2026, 12, 2),
        ),
        FxHedgingAndVariance(
            id=1, finance_instrument_id=1, foreign_currency="USD", original_amount=Decimal("50000.250000"),
            booking_date=date(2026, 12, 1), booking_rate=Decimal("48.50000000"),
            booking_total_egp=Decimal("2425012.130000"), settlement_date=date(2026, 12, 10),
            settlement_rate=Decimal("49.00000000"), settlement_total_egp=Decimal("2450012.250000"),
            variance_amount_egp=Decimal("25000.120000"), variance_nature="UNFAVORABLE_LOSS",
        ),
        FxHedgingAndVariance(
            id=2, finance_instrument_id=2, foreign_currency="EUR", original_amount=Decimal("30000.750000"),
            booking_date=date(2026, 12, 2), booking_rate=Decimal("52.25000000"),
            booking_total_egp=Decimal("1567539.190000"), settlement_date=date(2026, 12, 12),
            settlement_rate=Decimal("52.00000000"), settlement_total_egp=Decimal("1560039.000000"),
            variance_amount_egp=Decimal("-7500.190000"), variance_nature="FAVORABLE_GAIN",
        ),
        SupplierLedgerEntry(
            entry_code="SLE-TF-001", supplier_id=1, import_file_id=1, finance_instrument_id=1,
            source_key="FIN:1:COMMIT", entry_type="LC_COMMITTED", direction="MEMO",
            payment_pathway="LC", currency="USD", amount_fx=Decimal("50000.25"),
            exchange_rate=Decimal("48.5"), amount_egp=Decimal("2425012.13"),
            entry_date=date(2026, 12, 1), status="OPEN",
        ),
    ])
    s.commit()
    s.close()
    engine.dispose()

    # Rebuild the 3 tables to FLOAT with AUTOINCREMENT (sqlite_sequence), inline CHECKs,
    # partial unique index, and a trigger, then stamp OLD_REV.
    con = sqlite3.connect(db_path)
    con.execute("PRAGMA foreign_keys=OFF")
    for table_name in EXPECTED_TARGET_COLUMNS:
        orig_sql = con.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (table_name,)
        ).fetchone()[0]
        rows = con.execute(f'SELECT * FROM "{table_name}"').fetchall()
        col_names = [r[1] for r in con.execute(f'PRAGMA table_info("{table_name}")').fetchall()]
        objs = con.execute(
            "SELECT sql FROM sqlite_master WHERE tbl_name=? AND type='index' AND sql IS NOT NULL",
            (table_name,),
        ).fetchall()
        float_sql = orig_sql.replace("NUMERIC(20, 6)", "FLOAT").replace("NUMERIC(20, 8)", "FLOAT")
        # Force AUTOINCREMENT so sqlite_sequence exists and must be preserved across rebuild
        float_sql = float_sql.replace("id INTEGER NOT NULL,", "id INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL,", 1)
        # Drop duplicate table-level PK constraint if we moved PK inline
        float_sql = float_sql.replace(f"CONSTRAINT pk_{table_name} PRIMARY KEY (id),", "")
        float_sql = float_sql.replace(f", \n\tCONSTRAINT pk_{table_name} PRIMARY KEY (id)", "")
        float_sql = float_sql.replace(f", CONSTRAINT pk_{table_name} PRIMARY KEY (id)", "")
        if table_name == "import_finance_instruments":
            # Add inline column CHECKs to verify comment/literal-aware DDL rebuild preserves them
            float_sql = float_sql.replace(
                "amount FLOAT NOT NULL",
                "amount FLOAT NOT NULL CHECK (amount >= 0)",
                1,
            )
            float_sql = float_sql.replace(
                "tolerance_percentage FLOAT NOT NULL",
                "tolerance_percentage FLOAT NOT NULL CHECK (tolerance_percentage >= 0 AND tolerance_percentage <= 100)",
                1,
            )
        con.execute(f'DROP TABLE "{table_name}"')
        con.execute(float_sql)
        if rows:
            placeholders = ",".join("?" for _ in col_names)
            quoted = ",".join(f'"{c}"' for c in col_names)
            con.executemany(f'INSERT INTO "{table_name}" ({quoted}) VALUES ({placeholders})', rows)
        for (idx_sql,) in objs:
            con.execute(idx_sql)

    # Bump sqlite_sequence above max(id) to confirm saved_seq restoration (not just table max)
    con.execute("UPDATE sqlite_sequence SET seq = 17 WHERE name = 'import_finance_instruments'")
    con.execute("UPDATE sqlite_sequence SET seq = 23 WHERE name = 'lc_bank_charges'")
    con.execute("UPDATE sqlite_sequence SET seq = 31 WHERE name = 'fx_hedging_and_variance'")

    con.execute(
        "CREATE TRIGGER trg_ifi_test_preserve AFTER INSERT ON import_finance_instruments "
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
        counts = {
            t: con.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
            for t in EXPECTED_TARGET_COLUMNS
        }
        inst_totals = {
            row[0]: row[1]
            for row in con.execute(
                "SELECT currency, SUM(amount) FROM import_finance_instruments GROUP BY currency"
            ).fetchall()
        }
        chg_totals = {
            row[0]: (row[1], row[2])
            for row in con.execute(
                "SELECT currency, SUM(amount), SUM(amount_egp) FROM lc_bank_charges GROUP BY currency"
            ).fetchall()
        }
        fx_totals = {
            row[0]: (row[1], row[2], row[3], row[4])
            for row in con.execute(
                "SELECT foreign_currency, SUM(original_amount), SUM(booking_total_egp), "
                "SUM(settlement_total_egp), SUM(variance_amount_egp) "
                "FROM fx_hedging_and_variance GROUP BY foreign_currency"
            ).fetchall()
        }
        seqs = {
            r[0]: r[1]
            for r in con.execute("SELECT name, seq FROM sqlite_sequence").fetchall()
            if r[0] in EXPECTED_TARGET_COLUMNS
        }
        triggers = {
            r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='trigger'").fetchall()
        }
        indexes = {
            t: sorted(
                r[0]
                for r in con.execute(
                    "SELECT name FROM sqlite_master WHERE tbl_name=? AND type='index' AND sql IS NOT NULL",
                    (t,),
                ).fetchall()
            )
            for t in EXPECTED_TARGET_COLUMNS
        }
        return counts, inst_totals, chg_totals, fx_totals, seqs, triggers, indexes
    finally:
        con.close()


def test_column_matches_target_handles_float_and_numeric_hierarchies():
    """Version-proof check: works under both SA 2.x (sibling classes) and SA 1.4 (Float subclass of Numeric)."""
    mig_files = list((REPO_ROOT / "alembic" / "versions").glob(f"{NEW_REV}_*.py"))
    assert len(mig_files) == 1
    spec = importlib.util.spec_from_file_location("m4_b2b_mig_type_check", mig_files[0])
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    class _LegacySA14Float(Float, Numeric):
        pass

    assert mod._column_matches_target(Float(), None, None) is True
    assert mod._column_matches_target(_LegacySA14Float(), None, None) is True
    assert mod._column_matches_target(Numeric(20, 6), None, None) is False
    assert mod._column_matches_target(Numeric(20, 6), 20, 6) is True
    assert mod._column_matches_target(Numeric(20, 8), 20, 6) is False
    assert mod._column_matches_target(_LegacySA14Float(20, 6), 20, 6) is False
    assert mod._column_matches_target(Float(), 20, 6) is False


def test_alembic_roundtrip_upgrade_idempotent_downgrade_upgrade(tmp_path):
    db_path = tmp_path / "m4_batch2b_roundtrip.db"
    _seed_3_tables_multi_currency(db_path)
    m0 = _snapshot_metrics(db_path)
    assert all(c >= 2 for c in m0[0].values())
    assert m0[4] == {
        "import_finance_instruments": 17,
        "lc_bank_charges": 23,
        "fx_hedging_and_variance": 31,
    }
    assert "trg_ifi_test_preserve" in m0[5]
    assert "uq_finance_instrument_active_per_file" in m0[6]["import_finance_instruments"]

    cfg = _alembic_cfg(db_path)
    prev_env = os.environ.get("DATABASE_PATH")
    os.environ["DATABASE_PATH"] = str(db_path)
    try:
        # 1. Upgrade with PRAGMA foreign_keys=ON enforced
        eng = _sqlite_connect_fk_on(db_path)
        with eng.connect() as conn:
            cfg.attributes["connection"] = conn
            command.upgrade(cfg, NEW_REV)
        eng.dispose()

        eng = _sqlite_connect_fk_on(db_path)
        insp = inspect(eng)
        for table_name, cols in EXPECTED_TARGET_COLUMNS.items():
            cmap = {c["name"]: c["type"] for c in insp.get_columns(table_name)}
            for col_name, prec, scale in cols:
                t = cmap[col_name]
                assert isinstance(t, Numeric) and t.precision == prec and t.scale == scale, (
                    f"{table_name}.{col_name} expected NUMERIC({prec}, {scale}), got {t!r}"
                )
        with eng.connect() as conn:
            assert conn.execute(text("PRAGMA integrity_check")).scalar() == "ok"
            assert conn.execute(text("PRAGMA foreign_key_check")).fetchall() == []
            assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == NEW_REV
            # Inline CHECK constraint must still be actively enforced!
            with pytest.raises(IntegrityError):
                conn.execute(
                    text(
                        "INSERT INTO import_finance_instruments "
                        "(instrument_type, instrument_number, import_file_id, issuing_bank, currency, amount, "
                        "presentation_period_days, status, tolerance_percentage, is_active, created_by, "
                        "updated_by, created_at, updated_at) "
                        "VALUES ('LC', 'LC-NEG-CHK', 1, 'NBE', 'USD', -1.0, 21, 'DRAFT', 0.0, 0, "
                        "'sys', 'sys', '2026-12-30', '2026-12-30')"
                    )
                )
            conn.rollback()
            # Partial unique index uq_finance_instrument_active_per_file must still be enforced!
            with pytest.raises(IntegrityError):
                conn.execute(
                    text(
                        "INSERT INTO import_finance_instruments "
                        "(instrument_type, instrument_number, import_file_id, issuing_bank, currency, amount, "
                        "presentation_period_days, status, tolerance_percentage, is_active, created_by, "
                        "updated_by, created_at, updated_at) "
                        "VALUES ('LC', 'LC-DUP-FILE', 1, 'NBE', 'USD', 100.0, 21, 'DRAFT', 0.0, 1, "
                        "'sys', 'sys', '2026-12-30', '2026-12-30')"
                    )
                )
            conn.rollback()
        eng.dispose()

        m1 = _snapshot_metrics(db_path)
        assert m1 == m0

        # 2. Idempotent re-run of upgrade() directly on already-migrated schema
        mig_files = list((REPO_ROOT / "alembic" / "versions").glob(f"{NEW_REV}_*.py"))
        assert len(mig_files) == 1
        spec = importlib.util.spec_from_file_location("m4_b2b_mig", mig_files[0])
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        eng = _sqlite_connect_fk_on(db_path)
        with eng.connect() as conn:
            ctx = MigrationContext.configure(conn)
            with Operations.context(ctx):
                mod.upgrade()
            conn.commit()
            assert conn.execute(text("PRAGMA integrity_check")).scalar() == "ok"
            assert conn.execute(text("PRAGMA foreign_key_check")).fetchall() == []
        eng.dispose()

        # 3. Downgrade back to OLD_REV (FLOAT)
        eng = _sqlite_connect_fk_on(db_path)
        with eng.connect() as conn:
            cfg.attributes["connection"] = conn
            command.downgrade(cfg, OLD_REV)
        eng.dispose()

        eng = create_engine(f"sqlite:///{db_path.as_posix()}")
        insp = inspect(eng)
        for table_name, cols in EXPECTED_TARGET_COLUMNS.items():
            cmap = {c["name"]: c["type"] for c in insp.get_columns(table_name)}
            for col_name, _p, _s in cols:
                assert isinstance(cmap[col_name], Float), f"Expected Float after downgrade on {table_name}.{col_name}"
        with eng.connect() as conn:
            assert conn.execute(text("PRAGMA integrity_check")).scalar() == "ok"
            assert conn.execute(text("PRAGMA foreign_key_check")).fetchall() == []
            assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == OLD_REV
        eng.dispose()

        # 4. Re-upgrade to NEW_REV and confirm complete parity
        eng = _sqlite_connect_fk_on(db_path)
        with eng.connect() as conn:
            cfg.attributes["connection"] = conn
            command.upgrade(cfg, NEW_REV)
        eng.dispose()

        m2 = _snapshot_metrics(db_path)
        assert m2 == m0

        # Confirm next autoincrement ID honors restored sqlite_sequence (17 -> 18)
        con = sqlite3.connect(db_path)
        con.execute("PRAGMA foreign_keys=ON")
        cur = con.execute(
            "INSERT INTO import_finance_instruments "
            "(instrument_type, instrument_number, import_file_id, issuing_bank, currency, amount, "
            "presentation_period_days, status, tolerance_percentage, is_active, created_by, "
            "updated_by, created_at, updated_at) "
            "VALUES ('LC', 'LC-SEQ-CHECK', 1, 'NBE', 'USD', 100.0, 21, 'CANCELLED', 0.0, 0, "
            "'sys', 'sys', '2026-12-30', '2026-12-30')"
        )
        assert cur.lastrowid == 18
        con.rollback()
        con.close()
    finally:
        if prev_env is None:
            os.environ.pop("DATABASE_PATH", None)
        else:
            os.environ["DATABASE_PATH"] = prev_env


def test_snapshot_copy_upgrade_zero_wave2_drift(tmp_path):
    if not SNAPSHOT_PATH.exists():
        pytest.skip(f"Snapshot DB not present: {SNAPSHOT_PATH}")

    copy_path = tmp_path / "snapshot_m4_batch2b.db"
    shutil.copy2(SNAPSHOT_PATH, copy_path)

    cfg = _alembic_cfg(copy_path)
    prev_env = os.environ.get("DATABASE_PATH")
    os.environ["DATABASE_PATH"] = str(copy_path)
    try:
        # Handle the snapshot's empty legacy air-freight table pair using the official guard helper
        # strictly on the temporary copy (never modifying the original snapshot).
        from database.merge_source_guard import (
            drop_empty_legacy_air_freight_tables,
            inspect_empty_legacy_air_freight_layout,
        )
        eng_prep = _sqlite_connect_fk_on(copy_path)
        with eng_prep.connect() as conn_prep:
            if inspect_empty_legacy_air_freight_layout(conn_prep) is not None:
                drop_empty_legacy_air_freight_tables(conn_prep)
        eng_prep.dispose()

        eng = _sqlite_connect_fk_on(copy_path)
        with eng.connect() as conn:
            cfg.attributes["connection"] = conn
            command.upgrade(cfg, NEW_REV)
        eng.dispose()

        eng = create_engine(f"sqlite:///{copy_path.as_posix()}")
        insp = inspect(eng)
        drift: list[str] = []
        for table_name, cols in EXPECTED_TARGET_COLUMNS.items():
            cmap = {c["name"]: c["type"] for c in insp.get_columns(table_name)}
            for col_name, prec, scale in cols:
                t = cmap.get(col_name)
                if not (isinstance(t, Numeric) and t.precision == prec and t.scale == scale):
                    drift.append(f"{table_name}.{col_name}: got {t!r}, expected NUMERIC({prec}, {scale})")
        assert drift == [], f"Wave 2 schema drift after snapshot upgrade: {drift}"

        with eng.connect() as conn:
            assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == NEW_REV
            assert conn.execute(text("PRAGMA integrity_check")).scalar() == "ok"
            assert conn.execute(text("PRAGMA foreign_key_check")).fetchall() == []
            idx_names = {
                r[0]
                for r in conn.execute(
                    text("SELECT name FROM sqlite_master WHERE tbl_name='import_finance_instruments' AND type='index'")
                ).fetchall()
            }
            assert "uq_finance_instrument_active_per_file" in idx_names
            assert "ix_import_finance_instruments_instrument_number" in idx_names
        eng.dispose()
    finally:
        if prev_env is None:
            os.environ.pop("DATABASE_PATH", None)
        else:
            os.environ["DATABASE_PATH"] = prev_env
