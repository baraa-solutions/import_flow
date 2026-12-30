"""Targeted tests for Priority Financial Precision Gaps — Lane 2:
1. exchange_rates.commercial_rate & customs_rate upgraded from Numeric(12, 4) to Numeric(20, 8)
2. CurrencyService.convert_currency & get_rate_as_of preserve >4 decimal FX precision (no round(..., 4))
3. Alembic migration roundtrip (a9c1e3f5b7d9 <-> f8a0b2c4d6e9) preserving rows, FK pragma, sqlite_sequence, integrity
4. financial_approval.validators (is_our_commission_bundled, payment_principal_foreign_amount, payment_principal_egp)
   use pure Decimal with explicit ROUND_HALF_UP (no float / banker's rounding drift).
"""
from __future__ import annotations

import sqlite3
from datetime import date
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import Numeric, create_engine, event, inspect, text
from sqlalchemy.orm import sessionmaker

import database.models  # noqa: F401
from database.database import Base
from modules.currencies.model import Currency, ExchangeRate
from modules.currencies.schemas import CurrencyCreate, ExchangeRateCreate
from modules.currencies.service import CurrencyService, clear_currency_cache
from modules.financial_approval.validators import (
    is_our_commission_bundled,
    payment_principal_egp,
    payment_principal_foreign_amount,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
PREV_REV = "f8a0b2c4d6e9"
NEW_REV = "a9c1e3f5b7d9"


def _make_sqlite_engine(db_path: Path):
    engine = create_engine(
        f"sqlite:///{db_path.as_posix()}",
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON;")
        cur.close()

    return engine


def test_exchange_rates_model_columns_are_numeric_20_8():
    comm_col = ExchangeRate.__table__.c.commercial_rate
    cust_col = ExchangeRate.__table__.c.customs_rate
    assert isinstance(comm_col.type, Numeric)
    assert comm_col.type.precision == 20
    assert comm_col.type.scale == 8
    assert isinstance(cust_col.type, Numeric)
    assert cust_col.type.precision == 20
    assert cust_col.type.scale == 8


def test_exchange_rates_store_and_orm_read_8_decimal_places(tmp_path: Path):
    db_path = tmp_path / "fx_prec.db"
    engine = _make_sqlite_engine(db_path)
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    db = SessionLocal()
    clear_currency_cache()
    try:
        usd = Currency(
            currency_code="USD",
            currency_name="US Dollar",
            currency_symbol="$",
            is_base_currency=False,
            is_active=True,
        )
        egp = Currency(
            currency_code="EGP",
            currency_name="Egyptian Pound",
            currency_symbol="EGP",
            is_base_currency=True,
            is_active=True,
        )
        db.add_all([usd, egp])
        db.commit()

        eff = date(2026, 12, 30)
        rate = ExchangeRate(
            currency_id=usd.currency_id,
            commercial_rate=Decimal("53.62467812"),
            customs_rate=Decimal("53.12345678"),
            effective_date=eff,
            created_by="TEST",
            is_active=True,
        )
        db.add(rate)
        db.commit()
        db.expire_all()

        loaded = db.query(ExchangeRate).filter(ExchangeRate.rate_id == rate.rate_id).one()
        assert isinstance(loaded.commercial_rate, Decimal)
        assert isinstance(loaded.customs_rate, Decimal)
        assert loaded.commercial_rate == Decimal("53.62467812")
        assert loaded.customs_rate == Decimal("53.12345678")

        svc = CurrencyService(db)
        hist_comm = svc.get_rate_as_of("USD", as_of_date=eff, rate_type="commercial")
        assert hist_comm.rate == pytest.approx(53.62467812, rel=0, abs=1e-12)
        hist_cust = svc.get_rate_as_of("USD", as_of_date=eff, rate_type="customs")
        assert hist_cust.rate == pytest.approx(53.12345678, rel=0, abs=1e-12)

        conv = svc.convert_currency(
            amount=100.0,
            from_currency_code="USD",
            to_currency_code="EGP",
            rate_type="commercial",
            as_of_date=eff,
        )
        assert conv.applied_rate == pytest.approx(53.62467812, rel=0, abs=1e-12)
        assert conv.converted_amount == 5362.47
    finally:
        clear_currency_cache()
        db.close()
        engine.dispose()


def test_convert_currency_cross_rate_preserves_8_decimals(tmp_path: Path):
    db_path = tmp_path / "fx_cross.db"
    engine = _make_sqlite_engine(db_path)
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    db = SessionLocal()
    clear_currency_cache()
    try:
        svc = CurrencyService(db)
        usd = svc.create_currency(CurrencyCreate(currency_code="USD", currency_name="US Dollar", currency_symbol="$"))
        eur = svc.create_currency(CurrencyCreate(currency_code="EUR", currency_name="Euro", currency_symbol="EUR"))
        eff = date(2026, 12, 30)
        svc.add_exchange_rate(ExchangeRateCreate(
            currency_id=usd.currency_id,
            commercial_rate=50.0,
            customs_rate=49.0,
            effective_date=eff,
        ))
        svc.add_exchange_rate(ExchangeRateCreate(
            currency_id=eur.currency_id,
            commercial_rate=52.8,
            customs_rate=51.5,
            effective_date=eff,
        ))
        resp = svc.convert_currency(
            amount=100.0,
            from_currency_code="USD",
            to_currency_code="EUR",
            rate_type="commercial",
            as_of_date=eff,
        )
        # 50 / 52.8 = 0.9469696969... -> 8 decimals = 0.9469697 (NOT truncated to 0.947)
        assert resp.applied_rate == 0.9469697
        assert resp.converted_amount == 94.70
    finally:
        clear_currency_cache()
        db.close()
        engine.dispose()


def test_alembic_exchange_rates_roundtrip_preserves_data_fk_and_sequence(tmp_path: Path):
    cfg = Config(str(REPO_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(REPO_ROOT / "alembic"))
    script = ScriptDirectory.from_config(cfg)
    heads = script.get_heads()
    assert len(heads) == 1
    assert NEW_REV in {rev.revision for rev in script.walk_revisions(head=heads[0])}
    assert script.get_revision(NEW_REV).down_revision == PREV_REV

    db_path = tmp_path / "fx_mig.db"
    db_url = f"sqlite:///{db_path.as_posix()}"
    cfg.attributes["url"] = db_url
    cfg.attributes["configure_logger"] = False

    # Create a PREV_REV-shaped SQLite table with inline CHECK, FK, AUTOINCREMENT, and high-precision row
    con = sqlite3.connect(str(db_path))
    try:
        con.execute("PRAGMA foreign_keys = ON;")
        con.execute(
            """
            CREATE TABLE currencies (
                currency_id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
                currency_code VARCHAR(3) NOT NULL UNIQUE
            )
            """
        )
        con.execute(
            """
            CREATE TABLE exchange_rates (
                rate_id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
                currency_id INTEGER NOT NULL REFERENCES currencies(currency_id),
                commercial_rate NUMERIC(12, 4) NOT NULL CHECK (commercial_rate > 0),
                customs_rate NUMERIC(12, 4) NOT NULL CHECK (customs_rate > 0),
                effective_date DATE NOT NULL,
                is_active BOOLEAN NOT NULL DEFAULT 1,
                created_by VARCHAR(100),
                created_at DATETIME NOT NULL,
                version INTEGER NOT NULL DEFAULT 1
            )
            """
        )
        con.execute("CREATE INDEX ix_exchange_rates_currency_id ON exchange_rates (currency_id)")
        con.execute("INSERT INTO currencies (currency_id, currency_code) VALUES (1, 'USD')")
        con.execute(
            "INSERT INTO exchange_rates "
            "(rate_id, currency_id, commercial_rate, customs_rate, effective_date, is_active, created_by, created_at, version) "
            "VALUES (7, 1, 53.62467812, 53.12345678, '2026-12-30', 1, 'TEST', '2026-12-30 00:00:00', 3)"
        )
        con.commit()
    finally:
        con.close()

    command.stamp(cfg, PREV_REV)

    # upgrade -> downgrade -> upgrade -> upgrade
    def _run_with_fk_connection(fn, target_rev: str):
        eng = _make_sqlite_engine(db_path)
        try:
            with eng.connect() as conn:
                cfg.attributes["connection"] = conn
                fn(cfg, target_rev)
                fk_after = conn.execute(text("PRAGMA foreign_keys")).scalar()
                assert fk_after == 1, f"PRAGMA foreign_keys was {fk_after} after {fn.__name__}({target_rev})"
                integrity = conn.execute(text("PRAGMA integrity_check")).scalar()
                assert integrity == "ok"
        finally:
            cfg.attributes.pop("connection", None)
            eng.dispose()

    _run_with_fk_connection(command.upgrade, NEW_REV)

    eng = _make_sqlite_engine(db_path)
    try:
        cols = {c["name"]: c for c in inspect(eng).get_columns("exchange_rates")}
        assert isinstance(cols["commercial_rate"]["type"], Numeric)
        assert (cols["commercial_rate"]["type"].precision, cols["commercial_rate"]["type"].scale) == (20, 8)
        assert (cols["customs_rate"]["type"].precision, cols["customs_rate"]["type"].scale) == (20, 8)
        with eng.connect() as conn:
            row = conn.execute(
                text("SELECT rate_id, commercial_rate, customs_rate, version FROM exchange_rates WHERE rate_id = 7")
            ).one()
            assert row[0] == 7
            assert Decimal(str(row[1])) == Decimal("53.62467812")
            assert Decimal(str(row[2])) == Decimal("53.12345678")
            assert row[3] == 3
            seq = conn.execute(text("SELECT seq FROM sqlite_sequence WHERE name = 'exchange_rates'")).scalar()
            assert seq == 7
            ddl = conn.execute(
                text("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'exchange_rates'")
            ).scalar()
            assert "CHECK" in ddl.upper()
            idxs = {i["name"] for i in inspect(eng).get_indexes("exchange_rates")}
            assert "ix_exchange_rates_currency_id" in idxs
    finally:
        eng.dispose()

    _run_with_fk_connection(command.downgrade, PREV_REV)

    eng = _make_sqlite_engine(db_path)
    try:
        cols = {c["name"]: c for c in inspect(eng).get_columns("exchange_rates")}
        assert (cols["commercial_rate"]["type"].precision, cols["commercial_rate"]["type"].scale) == (12, 4)
        assert (cols["customs_rate"]["type"].precision, cols["customs_rate"]["type"].scale) == (12, 4)
        with eng.connect() as conn:
            rev = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
            assert rev == PREV_REV
            count = conn.execute(text("SELECT COUNT(*) FROM exchange_rates")).scalar()
            assert count == 1
    finally:
        eng.dispose()

    _run_with_fk_connection(command.upgrade, NEW_REV)
    _run_with_fk_connection(command.upgrade, NEW_REV)

    eng = _make_sqlite_engine(db_path)
    try:
        cols = {c["name"]: c for c in inspect(eng).get_columns("exchange_rates")}
        assert (cols["commercial_rate"]["type"].precision, cols["commercial_rate"]["type"].scale) == (20, 8)
        assert (cols["customs_rate"]["type"].precision, cols["customs_rate"]["type"].scale) == (20, 8)
        with eng.connect() as conn:
            rev = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
            assert rev == NEW_REV
    finally:
        eng.dispose()


def test_is_our_commission_bundled_decimal_boundaries():
    # Exact 0.01 difference MUST be False (IEEE-754 float wrongly evaluates abs((1000.00+0.01)-1000.02) < 0.01 as True!)
    assert is_our_commission_bundled(
        swift_charge_bearer="OUR",
        swift_transferred_amount=Decimal("1000.02"),
        swift_currency="USD",
        gross_transferred_amount=Decimal("1000.00"),
        our_bank_commission_amount=Decimal("0.01"),
        our_bank_commission_currency="USD",
    ) is False

    # Same boundary passed as floats must also evaluate deterministically via Decimal
    assert is_our_commission_bundled(
        swift_charge_bearer="OUR",
        swift_transferred_amount=1000.02,
        swift_currency="USD",
        gross_transferred_amount=1000.00,
        our_bank_commission_amount=0.01,
        our_bank_commission_currency="USD",
    ) is False

    # Difference strictly less than 0.01 is True
    assert is_our_commission_bundled(
        swift_charge_bearer="OUR",
        swift_transferred_amount=Decimal("1000.01"),
        swift_currency="USD",
        gross_transferred_amount=Decimal("1000.00"),
        our_bank_commission_amount=Decimal("0.005"),
        our_bank_commission_currency="USD",
    ) is True

    # Exact match is True
    assert is_our_commission_bundled(
        swift_charge_bearer="our",
        swift_transferred_amount=Decimal("1025.00"),
        swift_currency="usd",
        gross_transferred_amount=Decimal("1000.00"),
        our_bank_commission_amount=Decimal("25.00"),
        our_bank_commission_currency="USD",
    ) is True

    # Negative / zero / None / non-OUR / currency mismatch -> False
    assert is_our_commission_bundled(
        swift_charge_bearer="SHA",
        swift_transferred_amount=Decimal("1025.00"),
        swift_currency="USD",
        gross_transferred_amount=Decimal("1000.00"),
        our_bank_commission_amount=Decimal("25.00"),
        our_bank_commission_currency="USD",
    ) is False
    assert is_our_commission_bundled(
        swift_charge_bearer="OUR",
        swift_transferred_amount=Decimal("1000.00"),
        swift_currency="USD",
        gross_transferred_amount=Decimal("1000.00"),
        our_bank_commission_amount=Decimal("0"),
        our_bank_commission_currency="USD",
    ) is False
    assert is_our_commission_bundled(
        swift_charge_bearer="OUR",
        swift_transferred_amount=None,
        swift_currency="USD",
        gross_transferred_amount=Decimal("1000.00"),
        our_bank_commission_amount=Decimal("25.00"),
        our_bank_commission_currency="USD",
    ) is False
    assert is_our_commission_bundled(
        swift_charge_bearer="OUR",
        swift_transferred_amount=Decimal("1025.00"),
        swift_currency="USD",
        gross_transferred_amount=Decimal("1000.00"),
        our_bank_commission_amount=Decimal("25.00"),
        our_bank_commission_currency="EGP",
    ) is False


def test_payment_principal_foreign_and_egp_pure_decimal():
    # Bundled OUR with 2.005 midpoint -> MUST round half UP to 2.01 (not float round(2.005, 2) == 2.0!)
    req_half_up = SimpleNamespace(
        swift_charge_bearer="OUR",
        swift_transferred_amount=Decimal("1.50"),
        swift_transferred_currency="USD",
        currency_code="USD",
        gross_transferred_amount=Decimal("1.00"),
        our_bank_commission_amount=Decimal("0.50"),
        our_bank_commission_currency="USD",
        paid_exchange_rate=Decimal("2.005"),
        paid_amount_egp=Decimal("99.99"),
        requested_amount=Decimal("1.00"),
    )
    foreign = payment_principal_foreign_amount(req_half_up)
    egp = payment_principal_egp(req_half_up)
    assert isinstance(foreign, Decimal)
    assert foreign == Decimal("1.00")
    assert isinstance(egp, Decimal)
    assert egp == Decimal("2.01")

    # High-precision FX rate on bundled OUR
    req_fx = SimpleNamespace(
        swift_charge_bearer="OUR",
        swift_transferred_amount=Decimal("1025.00"),
        swift_transferred_currency="USD",
        currency_code="USD",
        gross_transferred_amount=Decimal("1000.00"),
        our_bank_commission_amount=Decimal("25.00"),
        our_bank_commission_currency="USD",
        paid_exchange_rate=Decimal("53.62467812"),
        paid_amount_egp=Decimal("54965.30"),
        requested_amount=Decimal("1000.00"),
    )
    assert payment_principal_egp(req_fx) == Decimal("53624.68")

    # Bundled OUR with zero/None paid_exchange_rate falls back to paid_amount_egp as Decimal
    req_no_rate = SimpleNamespace(
        swift_charge_bearer="OUR",
        swift_transferred_amount=Decimal("1025.00"),
        swift_transferred_currency="USD",
        currency_code="USD",
        gross_transferred_amount=Decimal("1000.00"),
        our_bank_commission_amount=Decimal("25.00"),
        our_bank_commission_currency="USD",
        paid_exchange_rate=Decimal("0"),
        paid_amount_egp=Decimal("50000.12"),
        requested_amount=Decimal("1000.00"),
    )
    assert payment_principal_egp(req_no_rate) == Decimal("50000.12")
    assert isinstance(payment_principal_egp(req_no_rate), Decimal)

    # Non-bundled returns transferred amount or requested_amount, and paid_amount_egp or None
    req_unbundled = SimpleNamespace(
        swift_charge_bearer="SHA",
        swift_transferred_amount=Decimal("500.123456"),
        swift_transferred_currency="USD",
        currency_code="USD",
        gross_transferred_amount=Decimal("500.123456"),
        our_bank_commission_amount=None,
        our_bank_commission_currency=None,
        paid_exchange_rate=Decimal("50.00"),
        paid_amount_egp=None,
        requested_amount=Decimal("500.00"),
    )
    assert payment_principal_foreign_amount(req_unbundled) == Decimal("500.123456")
    assert payment_principal_egp(req_unbundled) is None

    req_requested_only = SimpleNamespace(
        swift_charge_bearer=None,
        swift_transferred_amount=None,
        swift_transferred_currency=None,
        currency_code="USD",
        gross_transferred_amount=None,
        our_bank_commission_amount=None,
        our_bank_commission_currency=None,
        paid_exchange_rate=None,
        paid_amount_egp=None,
        requested_amount=None,
    )
    assert payment_principal_foreign_amount(req_requested_only) == Decimal("0")
    assert payment_principal_egp(req_requested_only) is None


def test_convert_currency_summary_ar_matches_round_half_up_and_trimmed_fx_rate(tmp_path: Path):
    db_path = tmp_path / "fx_summary.db"
    engine = _make_sqlite_engine(db_path)
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    db = SessionLocal()
    clear_currency_cache()
    try:
        svc = CurrencyService(db)
        usd = svc.create_currency(
            CurrencyCreate(currency_code="USD", currency_name="US Dollar", currency_symbol="$")
        )
        svc.create_currency(
            CurrencyCreate(
                currency_code="EGP",
                currency_name="Egyptian Pound",
                currency_symbol="EGP",
                is_base_currency=True,
            )
        )

        # Case 1: 1.0 USD -> EGP at 2.005 must show "2.01" (ROUND_HALF_UP) in summary_ar, not "2.00"
        d1 = date(2026, 12, 20)
        db.add(
            ExchangeRate(
                currency_id=usd.currency_id,
                commercial_rate=Decimal("2.00500000"),
                customs_rate=Decimal("2.00500000"),
                effective_date=d1,
                created_by="TEST",
                is_active=True,
            )
        )
        # Case 2: 1.0 USD -> EGP at 53.62465 must show "53.62465" in summary_ar, not "53.6246"
        d2 = date(2026, 12, 21)
        db.add(
            ExchangeRate(
                currency_id=usd.currency_id,
                commercial_rate=Decimal("53.62465000"),
                customs_rate=Decimal("53.62465000"),
                effective_date=d2,
                created_by="TEST",
                is_active=True,
            )
        )
        db.commit()

        r1 = svc.convert_currency(
            amount=1.0,
            from_currency_code="USD",
            to_currency_code="EGP",
            rate_type="commercial",
            as_of_date=d1,
        )
        assert r1.converted_amount == 2.01
        assert r1.applied_rate == 2.005
        assert r1.summary_ar == "تم تحويل 1.00 USD إلى 2.01 EGP بسعر صرف 2.0050 (البنك التجاري)"

        r2 = svc.convert_currency(
            amount=1.0,
            from_currency_code="USD",
            to_currency_code="EGP",
            rate_type="commercial",
            as_of_date=d2,
        )
        assert r2.converted_amount == 53.62
        assert r2.applied_rate == 53.62465
        assert r2.summary_ar == "تم تحويل 1.00 USD إلى 53.62 EGP بسعر صرف 53.62465 (البنك التجاري)"
    finally:
        clear_currency_cache()
        db.close()
        engine.dispose()

