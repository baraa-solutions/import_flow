"""M4-BATCH3A verification tests:
- All 27 shipping_scenario_items financial columns are exact Numeric(20,6)/(20,8) in SQLAlchemy model
- The 2 excluded non-money columns (air_chargeable_weight_kg, lcl_cbm_qty) remain Float
- ORM roundtrip preserves exact Decimal precision (no IEEE-754 drift)
- ShippingScenarioService (create/get/update/clone), scenario_item_totals, JSON serialization,
  and external callers (declaration_46_service, recalculation) work cleanly with Decimal ORM rows
- Alembic f5b7d9e1a3c5 roundtrip: e4a6c8d0f2b4 -> upgrade -> upgrade (idempotent) -> downgrade -> upgrade
  with PRAGMA foreign_keys=ON, exact row counts, exact Decimal SUMs for all 27 columns, quoted column DDL,
  inline CHECK constraint, index, trigger, sqlite_sequence restoration, integrity_check=ok, and foreign_key_check=[]
"""
from __future__ import annotations

import importlib.util
import json
import os
import sqlite3
from datetime import date, timedelta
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
from modules.currencies.model import Currency, ExchangeRate
from modules.customs_clearance.declaration_46_service import get_approved_booking_freight_service
from modules.import_files.model import ImportFile
from modules.recalculation.service import _fetch_from_shipping_scenarios
from modules.shipping_scenarios.model import ShippingEvaluationSession, ShippingScenarioItem
from modules.shipping_scenarios.schemas import (
    CloneShippingEvaluationRequest,
    ShippingEvaluationCreate,
    ShippingEvaluationUpdate,
    ShippingScenarioItemCreate,
)
from modules.shipping_scenarios.service import ShippingScenarioService, scenario_item_totals

REPO_ROOT = Path(__file__).resolve().parents[2]
OLD_REV = "e4a6c8d0f2b4"
NEW_REV = "f5b7d9e1a3c5"

EXPECTED_NUMERIC_COLUMNS: list[tuple[str, int, int]] = [
    ("air_rate_per_kg", 20, 8),
    ("lcl_cbm_rate", 20, 8),
    ("air_handling_fee", 20, 6),
    ("air_xray_fee", 20, 6),
    ("lcl_cfs_stripping_fee", 20, 6),
    ("total_quotation_amount", 20, 6),
    ("container_40ft_price", 20, 6),
    ("container_20ft_price", 20, 6),
    ("lcl_cbm_price", 20, 6),
    ("express_courier_price", 20, 6),
    ("eur_atr_price", 20, 6),
    ("solas_vgm_price", 20, 6),
    ("vgm_notification_price", 20, 6),
    ("telex_release_price", 20, 6),
    ("insurance_price", 20, 6),
    ("booking_cancellation_price", 20, 6),
    ("ics2_filing_fee_price", 20, 6),
    ("others_fee_price", 20, 6),
    ("document_fees_price", 20, 6),
    ("waiver_letter_fee_price", 20, 6),
    ("dthc_price", 20, 6),
    ("storage_per_week_price", 20, 6),
    ("extra_day_storage_price", 20, 6),
    ("clearance_fee_price", 20, 6),
    ("inspection_fee_price", 20, 6),
    ("inland_transport_fee_price", 20, 6),
    ("port_expenses_price", 20, 6),
]

EXCLUDED_FLOAT_COLUMNS: list[str] = [
    "air_chargeable_weight_kg",
    "lcl_cbm_qty",
]


@pytest.fixture()
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _rec):
        dbapi_conn.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    try:
        session.add_all([
            Currency(
                currency_id=1,
                currency_code="EGP",
                currency_name="Egyptian Pound",
                currency_symbol="EGP",
                is_base_currency=True,
                decimal_places=2,
                is_active=True,
            ),
            Currency(
                currency_id=2,
                currency_code="USD",
                currency_name="US Dollar",
                currency_symbol="$",
                is_base_currency=False,
                decimal_places=2,
                is_active=True,
            ),
            ExchangeRate(
                rate_id=1,
                currency_id=2,
                commercial_rate=Decimal("50.00000000"),
                customs_rate=Decimal("50.00000000"),
                effective_date=date(2020, 1, 1),
                is_active=True,
            ),
        ])
        session.commit()
        yield session
    finally:
        session.close()
        engine.dispose()


def _sqlite_connect_fk_on(db_path: Path):
    engine = create_engine(
        f"sqlite:///{db_path.as_posix()}",
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _rec):
        dbapi_conn.execute("PRAGMA foreign_keys=ON")

    return engine


def _alembic_cfg(db_path: Path) -> Config:
    cfg = Config(str(REPO_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(REPO_ROOT / "alembic"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_path.as_posix()}")
    return cfg


def _sample_decimal_values(offset: int = 0) -> dict[str, Decimal]:
    return {
        col: Decimal(f"{100 + idx + offset}.{('12345678' if scale == 8 else '123456')}")
        for idx, (col, _prec, scale) in enumerate(EXPECTED_NUMERIC_COLUMNS, start=1)
    }


def _make_import_file(session, code: str = "IMP-3A-001") -> ImportFile:
    imp = ImportFile(
        import_file_code=code,
        company_name="Sorour Logistics",
        supplier_name="Supplier Co",
        estimated_cost=10000.0,
        estimated_cost_currency="USD",
        is_active=True,
    )
    session.add(imp)
    session.flush()
    return imp


def test_all_27_model_columns_are_exact_numeric():
    assert len(EXPECTED_NUMERIC_COLUMNS) == 27
    table = Base.metadata.tables["shipping_scenario_items"]
    for col_name, prec, scale in EXPECTED_NUMERIC_COLUMNS:
        col = table.c[col_name]
        assert isinstance(col.type, Numeric) and not isinstance(col.type, Float), (
            f"shipping_scenario_items.{col_name} must be Numeric({prec},{scale}), got {col.type!r}"
        )
        assert col.type.precision == prec
        assert col.type.scale == scale


def test_excluded_non_money_columns_remain_float():
    table = Base.metadata.tables["shipping_scenario_items"]
    for col_name in EXCLUDED_FLOAT_COLUMNS:
        col = table.c[col_name]
        assert isinstance(col.type, Float), (
            f"shipping_scenario_items.{col_name} must remain Float, got {col.type!r}"
        )


def test_orm_decimal_roundtrip_all_27_columns(db_session):
    today = date(2026, 12, 31)
    sess = ShippingEvaluationSession(
        session_code="SCE-2026-901",
        title="Precision Roundtrip",
        cargo_ready_date=today,
        is_active=True,
    )
    db_session.add(sess)
    db_session.flush()

    vals = _sample_decimal_values()
    item = ShippingScenarioItem(
        session_id=sess.session_id,
        provider_name="Maersk",
        vessel_name="MSC Test",
        sailing_date=today + timedelta(days=2),
        estimated_arrival_date=today + timedelta(days=20),
        quotation_currency="USD",
        air_chargeable_weight_kg=450.75,
        lcl_cbm_qty=12.345,
        **vals,
    )
    db_session.add(item)
    db_session.commit()
    db_session.expire_all()

    loaded = db_session.get(ShippingScenarioItem, item.item_id)
    assert loaded is not None
    for col_name, expected in vals.items():
        got = getattr(loaded, col_name)
        assert isinstance(got, Decimal), f"{col_name} expected Decimal, got {type(got).__name__}"
        assert got == expected, f"{col_name}: expected {expected}, got {got}"

    assert isinstance(loaded.air_chargeable_weight_kg, float)
    assert loaded.air_chargeable_weight_kg == 450.75
    assert isinstance(loaded.lcl_cbm_qty, float)
    assert loaded.lcl_cbm_qty == 12.345


def test_service_json_and_external_callers_with_decimal_rows(db_session):
    imp = _make_import_file(db_session, "IMP-3A-CALLERS")
    db_session.commit()

    crd = date.today() + timedelta(days=1)
    created = ShippingScenarioService.create_session_service(
        db_session,
        ShippingEvaluationCreate(
            title="Decimal Callers Study",
            cargo_ready_date=crd,
            import_file_id=imp.import_file_id,
            items=[
                ShippingScenarioItemCreate(
                    provider_name="COSCO Shipping",
                    vessel_name="COSCO STAR",
                    sailing_date=crd + timedelta(days=2),
                    estimated_arrival_date=crd + timedelta(days=22),
                    is_recommended=True,
                    is_selected=True,
                    quotation_currency="USD",
                    air_rate_per_kg=3.12345678,
                    air_chargeable_weight_kg=250.5,
                    air_handling_fee=120.25,
                    air_xray_fee=45.5,
                    lcl_cbm_rate=85.87654321,
                    lcl_cfs_stripping_fee=150.75,
                    container_40ft_applicable=True,
                    container_40ft_price=2150.5,
                    container_40ft_currency="USD",
                    container_40ft_qty=2,
                    dthc_applicable=True,
                    dthc_price=320.25,
                    dthc_currency="USD",
                    clearance_fee_applicable=True,
                    clearance_fee_price=5000.0,
                    clearance_fee_currency="EGP",
                )
            ],
        ),
    )

    # JSON serialization must succeed with numeric output
    serialized = json.loads(created.model_dump_json())
    assert serialized["items"][0]["total_quotation_amount"] == 4721.25
    assert serialized["items"][0]["freight_total_amount"] == 4301.0

    # Update path
    updated = ShippingScenarioService.update_session_service(
        db_session,
        created.session_id,
        ShippingEvaluationUpdate(
            items=[
                ShippingScenarioItemCreate(
                    item_id=created.items[0].item_id,
                    provider_name="COSCO Shipping",
                    vessel_name="COSCO STAR",
                    sailing_date=crd + timedelta(days=2),
                    estimated_arrival_date=crd + timedelta(days=22),
                    is_recommended=True,
                    is_selected=True,
                    quotation_currency="USD",
                    container_40ft_applicable=True,
                    container_40ft_price=2200.25,
                    container_40ft_currency="USD",
                    container_40ft_qty=2,
                    dthc_applicable=True,
                    dthc_price=300.0,
                    dthc_currency="USD",
                )
            ]
        ),
    )
    assert updated.items[0].total_quotation_amount == 4700.5
    assert updated.items[0].freight_total_amount == 4400.5

    # Clone path copies Decimal columns intact
    cloned = ShippingScenarioService.clone_session_service(
        db_session,
        created.session_id,
        CloneShippingEvaluationRequest(unlink_import_file=True),
    )
    assert cloned.items[0].container_40ft_price == 2200.25
    assert cloned.items[0].total_quotation_amount == 4700.5

    # Direct ORM call to scenario_item_totals
    orm_item = db_session.get(ShippingScenarioItem, created.items[0].item_id)
    assert isinstance(orm_item.container_40ft_price, Decimal)
    tot, frt = scenario_item_totals(db_session, orm_item, date.today())
    assert tot == 4700.5
    assert frt == 4400.5

    # External caller 1: declaration_46_service fallback to ShippingScenarioItem
    d46_quote = get_approved_booking_freight_service(db_session, imp.import_file_id)
    assert d46_quote["source"] == "ShippingScenarioItem"
    assert d46_quote["total_freight_cost_usd"] == 4700.5

    # External caller 2: recalculation fetcher
    recalc_egp = _fetch_from_shipping_scenarios(
        db_session, imp.import_file_id, "total_quotation_amount", "max"
    )
    assert recalc_egp == 4700.5 * 50.0


def _seed_float_shipping_scenario_db(db_path: Path) -> None:
    engine = create_engine(f"sqlite:///{db_path.as_posix()}")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    s = Session()
    today = date(2026, 12, 31)
    sess = ShippingEvaluationSession(
        session_id=1,
        session_code="SCE-2026-001",
        title="Migration Drill Study",
        cargo_ready_date=today,
        is_active=True,
    )
    s.add(sess)
    s.flush()
    s.add(ShippingScenarioItem(
        item_id=1,
        session_id=1,
        provider_name="Maersk",
        vessel_name="MAERSK ONE",
        sailing_date=today + timedelta(days=1),
        estimated_arrival_date=today + timedelta(days=15),
        quotation_currency="USD",
        air_chargeable_weight_kg=300.5,
        lcl_cbm_qty=8.25,
        **_sample_decimal_values(offset=0),
    ))
    s.add(ShippingScenarioItem(
        item_id=2,
        session_id=1,
        provider_name="COSCO",
        vessel_name="COSCO TWO",
        sailing_date=today + timedelta(days=3),
        estimated_arrival_date=today + timedelta(days=18),
        quotation_currency="USD",
        air_chargeable_weight_kg=150.25,
        lcl_cbm_qty=4.5,
        **_sample_decimal_values(offset=10),
    ))
    s.commit()
    s.close()
    engine.dispose()

    # Rebuild table as FLOAT with quoted added columns, AUTOINCREMENT PK, inline CHECK, index, trigger, and sqlite_sequence
    con = sqlite3.connect(db_path)
    con.execute("PRAGMA foreign_keys=OFF")
    orig_sql = con.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='shipping_scenario_items'"
    ).fetchone()[0]
    rows = con.execute('SELECT * FROM "shipping_scenario_items"').fetchall()
    col_names = [r[1] for r in con.execute('PRAGMA table_info("shipping_scenario_items")').fetchall()]
    objs = con.execute(
        "SELECT sql FROM sqlite_master WHERE tbl_name='shipping_scenario_items' AND type='index' AND sql IS NOT NULL"
    ).fetchall()

    float_sql = orig_sql.replace("NUMERIC(20, 6)", "FLOAT").replace("NUMERIC(20, 8)", "FLOAT")
    # Quote two columns to mirror live snapshot DDL ("air_rate_per_kg" FLOAT, "lcl_cbm_rate" FLOAT)
    float_sql = float_sql.replace("air_rate_per_kg FLOAT", '"air_rate_per_kg" FLOAT')
    float_sql = float_sql.replace("lcl_cbm_rate FLOAT", '"lcl_cbm_rate" FLOAT')
    float_sql = float_sql.replace(
        "item_id INTEGER NOT NULL,",
        "item_id INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL,",
    ).replace(
        "CONSTRAINT pk_shipping_scenario_items PRIMARY KEY (item_id),",
        "",
    )
    last_paren = float_sql.rfind(")")
    float_sql = (
        float_sql[:last_paren]
        + ", CONSTRAINT ck_ssi_test_nonneg CHECK (total_quotation_amount >= 0))"
    )
    con.execute('DROP TABLE "shipping_scenario_items"')
    con.execute(float_sql)
    placeholders = ",".join("?" for _ in col_names)
    quoted = ",".join(f'"{c}"' for c in col_names)
    con.executemany(
        f'INSERT INTO "shipping_scenario_items" ({quoted}) VALUES ({placeholders})', rows
    )
    for (idx_sql,) in objs:
        con.execute(idx_sql)
    con.execute("UPDATE sqlite_sequence SET seq = 77 WHERE name = 'shipping_scenario_items'")
    con.execute(
        "CREATE TRIGGER trg_ssi_test_preserve AFTER INSERT ON shipping_scenario_items "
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
        count = con.execute('SELECT COUNT(*) FROM "shipping_scenario_items"').fetchone()[0]
        sums = {
            col_name: Decimal(
                str(con.execute(f'SELECT SUM("{col_name}") FROM "shipping_scenario_items"').fetchone()[0])
            )
            for col_name, _p, _s in EXPECTED_NUMERIC_COLUMNS
        }
        triggers = {
            r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='trigger'").fetchall()
        }
        indexes = sorted(
            r[0]
            for r in con.execute(
                "SELECT name FROM sqlite_master "
                "WHERE tbl_name='shipping_scenario_items' AND type='index' AND sql IS NOT NULL"
            ).fetchall()
        )
        seq = con.execute(
            "SELECT seq FROM sqlite_sequence WHERE name='shipping_scenario_items'"
        ).fetchone()[0]
        ddl = con.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='shipping_scenario_items'"
        ).fetchone()[0]
        return count, sums, triggers, indexes, seq, ddl
    finally:
        con.close()


def test_alembic_roundtrip_upgrade_idempotent_downgrade_upgrade(tmp_path):
    db_path = tmp_path / "m4_batch3a_roundtrip.db"
    _seed_float_shipping_scenario_db(db_path)

    count_0, sums_0, triggers_0, indexes_0, seq_0, ddl_0 = _snapshot_metrics(db_path)
    assert count_0 == 2
    assert seq_0 == 77
    assert "trg_ssi_test_preserve" in triggers_0
    assert "ck_ssi_test_nonneg" in ddl_0

    cfg = _alembic_cfg(db_path)
    prev_env = os.environ.get("DATABASE_PATH")
    os.environ["DATABASE_PATH"] = str(db_path)
    try:
        # 1. Upgrade e4a6c8d0f2b4 -> f5b7d9e1a3c5 with PRAGMA foreign_keys=ON
        eng = _sqlite_connect_fk_on(db_path)
        with eng.connect() as conn:
            cfg.attributes["connection"] = conn
            command.upgrade(cfg, NEW_REV)
        eng.dispose()

        eng = create_engine(f"sqlite:///{db_path.as_posix()}")
        insp = inspect(eng)
        cmap = {c["name"]: c["type"] for c in insp.get_columns("shipping_scenario_items")}
        for col_name, prec, scale in EXPECTED_NUMERIC_COLUMNS:
            t = cmap[col_name]
            assert isinstance(t, Numeric) and not isinstance(t, Float) and t.precision == prec and t.scale == scale, (
                f"shipping_scenario_items.{col_name}: expected NUMERIC({prec}, {scale}), got {t!r}"
            )
        for col_name in EXCLUDED_FLOAT_COLUMNS:
            assert isinstance(cmap[col_name], Float), f"Excluded {col_name} must remain Float"
        with eng.connect() as conn:
            assert conn.execute(text("PRAGMA integrity_check")).scalar() == "ok"
            assert conn.execute(text("PRAGMA foreign_key_check")).fetchall() == []
            assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == NEW_REV
        eng.dispose()

        count_1, sums_1, triggers_1, indexes_1, seq_1, ddl_1 = _snapshot_metrics(db_path)
        assert count_1 == count_0
        assert sums_1 == sums_0
        assert triggers_1 == triggers_0
        assert indexes_1 == indexes_0
        assert seq_1 == 77
        assert "ck_ssi_test_nonneg" in ddl_1

        # 2. Idempotent re-run of upgrade()
        mig_files = list((REPO_ROOT / "alembic" / "versions").glob(f"{NEW_REV}_*.py"))
        assert len(mig_files) == 1
        spec = importlib.util.spec_from_file_location("m4_b3a_mig", mig_files[0])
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

        # 3. Downgrade f5b7d9e1a3c5 -> e4a6c8d0f2b4 (FLOAT restored)
        eng = _sqlite_connect_fk_on(db_path)
        with eng.connect() as conn:
            cfg.attributes["connection"] = conn
            command.downgrade(cfg, OLD_REV)
        eng.dispose()

        eng = create_engine(f"sqlite:///{db_path.as_posix()}")
        insp = inspect(eng)
        cmap_down = {c["name"]: c["type"] for c in insp.get_columns("shipping_scenario_items")}
        for col_name, _p, _s in EXPECTED_NUMERIC_COLUMNS:
            assert isinstance(cmap_down[col_name], Float), f"Expected Float after downgrade on {col_name}"
        with eng.connect() as conn:
            assert conn.execute(text("PRAGMA integrity_check")).scalar() == "ok"
            assert conn.execute(text("PRAGMA foreign_key_check")).fetchall() == []
            assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == OLD_REV
        eng.dispose()

        # 4. Re-upgrade e4a6c8d0f2b4 -> f5b7d9e1a3c5
        eng = _sqlite_connect_fk_on(db_path)
        with eng.connect() as conn:
            cfg.attributes["connection"] = conn
            command.upgrade(cfg, NEW_REV)
        eng.dispose()

        eng = create_engine(f"sqlite:///{db_path.as_posix()}")
        insp = inspect(eng)
        cmap_up2 = {c["name"]: c["type"] for c in insp.get_columns("shipping_scenario_items")}
        for col_name, prec, scale in EXPECTED_NUMERIC_COLUMNS:
            t = cmap_up2[col_name]
            assert isinstance(t, Numeric) and not isinstance(t, Float) and t.precision == prec and t.scale == scale
        with eng.connect() as conn:
            assert conn.execute(text("PRAGMA integrity_check")).scalar() == "ok"
            assert conn.execute(text("PRAGMA foreign_key_check")).fetchall() == []
            assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == NEW_REV
        eng.dispose()

        count_2, sums_2, triggers_2, indexes_2, seq_2, ddl_2 = _snapshot_metrics(db_path)
        assert count_2 == count_0
        assert sums_2 == sums_0
        assert triggers_2 == triggers_0
        assert indexes_2 == indexes_0
        assert seq_2 == 77
        assert "ck_ssi_test_nonneg" in ddl_2
    finally:
        if prev_env is None:
            os.environ.pop("DATABASE_PATH", None)
        else:
            os.environ["DATABASE_PATH"] = prev_env
