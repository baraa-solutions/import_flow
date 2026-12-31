"""M4-BATCH3D verification tests (23 formerly-deferred financial Float columns across 9 tables):
- All 23 columns are exact Numeric(20, 6) / Numeric(20, 8) in SQLAlchemy models
- Excluded non-money columns remain Float
- ORM roundtrip preserves exact Decimal precision (no IEEE-754 float drift)
- Caller regression tests for every Decimal/float mixing & JSON serialization fix
- Alembic c8e0a2b4d6f8 roundtrip: b7d9f1a3c5e7 -> upgrade -> upgrade (idempotent) -> downgrade -> upgrade
  with PRAGMA foreign_keys=ON, all 7 inline CHECKs on import_files enforced, FK enforcement on
  import_files & external_service_providers, sqlite_sequence (> max rowid), indexes, triggers,
  exact sums, integrity_check=ok, and foreign_key_check=[]
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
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
from modules.broker_custody.model import CustomsBrokerAdvance
from modules.external_service_providers.model import ExternalServiceProvider
from modules.import_files.import_file_cost_service import get_landed_cost_summary_service
from modules.import_files.model import ImportFile
from modules.import_files.repository import get_search_insights
from modules.legal_claims.model import CargoClaimAndReservation
from modules.logistics_exceptions.model import LogisticsException
from modules.master_items.model import ItemPriceHistory, ItemSupplierCatalog, MasterItem
from modules.master_items.service import MasterItemService
from modules.simulation.model import SavedSimulationScenario
from modules.simulation.schemas import SavedScenarioCreate, WhatIfSimulationRequest
from modules.simulation.service import list_saved_scenarios_service, save_scenario_service
from modules.suppliers.model import Supplier
from modules.warehouse_receiving.model import WarehouseReceivingRecord

REPO_ROOT = Path(__file__).resolve().parents[2]
OLD_REV = "b7d9f1a3c5e7"
NEW_REV = "c8e0a2b4d6f8"

EXPECTED_TARGET_COLUMNS: dict[str, list[tuple[str, int, int]]] = {
    "import_files": [
        ("estimated_cost", 20, 6),
    ],
    "external_service_providers": [
        ("credit_limit", 20, 6),
    ],
    "cargo_claims_and_reservations": [
        ("claimed_amount", 20, 6),
    ],
    "logistics_exceptions": [
        ("valuation_dispute_amount", 20, 6),
        ("valuation_original_customs_val", 20, 6),
        ("valuation_declared_val", 20, 6),
    ],
    "item_price_history": [
        ("unit_price_fx", 20, 6),
        ("exchange_rate", 20, 8),
        ("unit_price_egp", 20, 6),
        ("landed_cost_egp", 20, 6),
        ("landed_cost_markup", 20, 8),
    ],
    "item_supplier_catalog": [
        ("last_confirmed_price", 20, 6),
    ],
    "master_items": [
        ("last_customs_duty_pct", 20, 8),
        ("last_vat_pct", 20, 8),
        ("last_schedule_tax_pct", 20, 8),
    ],
    "saved_simulation_scenarios": [
        ("base_exchange_rate", 20, 8),
        ("simulated_exchange_rate", 20, 8),
        ("rate_change_pct", 20, 8),
        ("baseline_landed_cost", 20, 6),
        ("simulated_landed_cost", 20, 6),
        ("cost_variance_amount", 20, 6),
        ("cost_variance_pct", 20, 8),
    ],
    "warehouse_receiving_records": [
        ("claim_amount_estimated", 20, 6),
    ],
}

EXCLUDED_NON_MONEY_FLOAT_COLUMNS: dict[str, list[str]] = {
    "import_files": ["progress_percent"],
    "external_service_providers": ["rating"],
    "master_items": ["cbm_per_unit", "gross_weight_kg", "net_weight_kg"],
    "item_supplier_catalog": ["min_order_qty"],
    "item_price_history": ["quantity"],
    "warehouse_receiving_records": ["discrepancy_rate_percent"],
}


def _make_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _rec):
        dbapi_conn.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    return engine, Session()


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


def test_all_23_model_columns_are_exact_numeric():
    total = 0
    for table_name, cols in EXPECTED_TARGET_COLUMNS.items():
        table = Base.metadata.tables[table_name]
        for col_name, prec, scale in cols:
            col = table.c[col_name]
            assert isinstance(col.type, Numeric) and not isinstance(col.type, Float), (
                f"{table_name}.{col_name} must be Numeric({prec}, {scale}), got {col.type!r}"
            )
            assert col.type.precision == prec, f"{table_name}.{col_name} precision {col.type.precision} != {prec}"
            assert col.type.scale == scale, f"{table_name}.{col_name} scale {col.type.scale} != {scale}"
            total += 1
    assert total == 23


def test_excluded_non_money_columns_remain_float():
    for table_name, col_names in EXCLUDED_NON_MONEY_FLOAT_COLUMNS.items():
        table = Base.metadata.tables[table_name]
        for col_name in col_names:
            col = table.c[col_name]
            assert isinstance(col.type, Float), (
                f"{table_name}.{col_name} must remain Float, got {col.type!r}"
            )


def test_orm_roundtrip_preserves_exact_decimal_all_9_tables():
    engine, session = _make_session()
    try:
        today = date(2026, 12, 31)
        sup = Supplier(
            supplier_code="SUP-3D-1",
            company_name="Supplier 3D",
            supplier_type="Manufacturer",
            registration_type="Commercial",
            foreign_exporter_id="EXP-3D-1",
            foreign_exporter_country="China",
            foreign_exporter_country_code="CN",
            address="Shanghai",
            is_active=True,
        )
        esp = ExternalServiceProvider(
            partner_code="ESP-3D-1",
            partner_name="Broker 3D",
            partner_type="Customs Broker",
            credit_limit=Decimal("250000.123456"),
            rating=4.7,
            is_active=True,
        )
        session.add_all([sup, esp])
        session.flush()

        imp = ImportFile(
            import_file_code="IMP-3D-RT-1",
            company_name="Sorour Logistics",
            supplier_id=sup.supplier_id,
            supplier_name="Supplier 3D",
            broker_id=esp.provider_id,
            broker_name="Broker 3D",
            payment_term="LC",
            form4_classification="SUBJECT",
            estimated_cost=Decimal("123456.654321"),
            estimated_cost_currency="USD",
            progress_percent=55.5,
            is_active=True,
        )
        session.add(imp)
        session.flush()

        claim = CargoClaimAndReservation(
            claim_code="CLM-3D-1",
            import_file_id=imp.import_file_id,
            claim_type="CARRIER_DAMAGE",
            damage_nature="LATENT",
            time_bar_statute_of_limitations_date=date(2027, 12, 31),
            target_party="Maersk",
            claimed_amount=Decimal("9876.543211"),
            settled_amount=Decimal("5000.123456"),
        )
        exc = LogisticsException(
            exception_code="EXC-3D-1",
            import_file_id=imp.import_file_id,
            exception_type="VALUATION_DISPUTE",
            title_ar="نزاع تقييم",
            title_en="Valuation Dispute",
            valuation_dispute_amount=Decimal("15000.123456"),
            valuation_original_customs_val=Decimal("115000.654321"),
            valuation_declared_val=Decimal("100000.530865"),
        )
        item = MasterItem(
            item_code="ITM-3D-1",
            description_ar="صنف اختبار",
            cbm_per_unit=0.25,
            gross_weight_kg=12.5,
            net_weight_kg=11.0,
            last_customs_duty_pct=Decimal("10.12345678"),
            last_vat_pct=Decimal("14.00000000"),
            last_schedule_tax_pct=Decimal("5.87654321"),
        )
        session.add_all([claim, exc, item])
        session.flush()

        cat = ItemSupplierCatalog(
            item_id=item.item_id,
            supplier_id=sup.supplier_id,
            last_confirmed_price=Decimal("42.123456"),
            min_order_qty=100.0,
        )
        hist = ItemPriceHistory(
            item_id=item.item_id,
            supplier_id=sup.supplier_id,
            import_file_id=imp.import_file_id,
            unit_price_fx=Decimal("42.123456"),
            currency="USD",
            exchange_rate=Decimal("49.50123456"),
            unit_price_egp=Decimal("2085.163101"),
            landed_cost_egp=Decimal("2500.654321"),
            landed_cost_markup=Decimal("19.92607812"),
            quantity=25.5,
        )
        sim = SavedSimulationScenario(
            scenario_name="Sim 3D",
            import_file_id=imp.import_file_id,
            base_exchange_rate=Decimal("49.50123456"),
            simulated_exchange_rate=Decimal("54.45135802"),
            rate_change_pct=Decimal("10.00000000"),
            baseline_landed_cost=Decimal("1000000.123456"),
            simulated_landed_cost=Decimal("1100000.654321"),
            cost_variance_amount=Decimal("100000.530865"),
            cost_variance_pct=Decimal("10.00005185"),
        )
        grn = WarehouseReceivingRecord(
            grn_code="GRN-3D-1",
            import_file_id=imp.import_file_id,
            claim_amount_estimated=Decimal("3210.123456"),
            discrepancy_rate_percent=2.5,
        )
        session.add_all([cat, hist, sim, grn])
        session.commit()
        session.expire_all()

        got_imp = session.get(ImportFile, imp.import_file_id)
        assert isinstance(got_imp.estimated_cost, Decimal)
        assert got_imp.estimated_cost == Decimal("123456.654321")
        assert isinstance(got_imp.progress_percent, float)

        got_esp = session.get(ExternalServiceProvider, esp.provider_id)
        assert isinstance(got_esp.credit_limit, Decimal)
        assert got_esp.credit_limit == Decimal("250000.123456")
        assert isinstance(got_esp.rating, float)

        got_clm = session.get(CargoClaimAndReservation, claim.id)
        assert isinstance(got_clm.claimed_amount, Decimal)
        assert got_clm.claimed_amount == Decimal("9876.543211")

        got_exc = session.get(LogisticsException, exc.id)
        assert got_exc.valuation_dispute_amount == Decimal("15000.123456")
        assert got_exc.valuation_original_customs_val == Decimal("115000.654321")
        assert got_exc.valuation_declared_val == Decimal("100000.530865")

        got_item = session.get(MasterItem, item.item_id)
        assert got_item.last_customs_duty_pct == Decimal("10.12345678")
        assert got_item.last_vat_pct == Decimal("14.00000000")
        assert got_item.last_schedule_tax_pct == Decimal("5.87654321")
        assert isinstance(got_item.cbm_per_unit, float)

        got_cat = session.get(ItemSupplierCatalog, cat.catalog_id)
        assert got_cat.last_confirmed_price == Decimal("42.123456")
        assert isinstance(got_cat.min_order_qty, float)

        got_hist = session.get(ItemPriceHistory, hist.history_id)
        assert got_hist.unit_price_fx == Decimal("42.123456")
        assert got_hist.exchange_rate == Decimal("49.50123456")
        assert got_hist.unit_price_egp == Decimal("2085.163101")
        assert got_hist.landed_cost_egp == Decimal("2500.654321")
        assert got_hist.landed_cost_markup == Decimal("19.92607812")
        assert isinstance(got_hist.quantity, float)

        got_sim = session.get(SavedSimulationScenario, sim.scenario_id)
        assert got_sim.base_exchange_rate == Decimal("49.50123456")
        assert got_sim.simulated_exchange_rate == Decimal("54.45135802")
        assert got_sim.rate_change_pct == Decimal("10.00000000")
        assert got_sim.baseline_landed_cost == Decimal("1000000.123456")
        assert got_sim.simulated_landed_cost == Decimal("1100000.654321")
        assert got_sim.cost_variance_amount == Decimal("100000.530865")
        assert got_sim.cost_variance_pct == Decimal("10.00005185")

        got_grn = session.get(WarehouseReceivingRecord, grn.receiving_id)
        assert isinstance(got_grn.claim_amount_estimated, Decimal)
        assert got_grn.claim_amount_estimated == Decimal("3210.123456")
        assert isinstance(got_grn.discrepancy_rate_percent, float)
    finally:
        session.close()
        engine.dispose()


def test_callers_no_decimal_float_mixing_or_json_errors():
    from modules.experience_guide.service import ExperienceGuideService
    from modules.shipment_updates.model import ShipmentUpdateLog
    from modules.shipment_updates.service import restore_update_log_service, soft_delete_update_log_service

    engine, session = _make_session()
    try:
        imp = ImportFile(
            import_file_id=1,
            import_file_code="IMP-3D-CALLER",
            company_name="Sorour Logistics",
            supplier_name="Supplier C",
            estimated_cost=Decimal("50000.25"),
            estimated_cost_currency="USD",
            incoterm_code="FOB",
            is_active=True,
        )
        session.add(imp)
        session.flush()

        # 1. import_files cost summary & repository insights return JSON-safe float
        summary = get_landed_cost_summary_service(session, 1)
        assert type(summary["estimated_cost"]) is float
        assert summary["estimated_cost"] == 50000.25
        json.dumps(summary, default=str)

        insights = get_search_insights(session)
        assert type(insights["latest_freight_cost"]) is float
        assert insights["latest_freight_cost"] == 50000.25

        # 2. experience_guide generate_smart_reference_card (float - Decimal fix)
        card = ExperienceGuideService(session).generate_smart_reference_card(1)
        assert type(card.cost_summary["estimated_cost"]) is float
        assert card.cost_summary["estimated_cost"] == 50000.25
        json.dumps(card.cost_summary)

        # 3. shipment_updates soft_delete / restore (abs(Decimal - float) fix)
        log = ShipmentUpdateLog(
            update_code="UPD-3D-1",
            import_file_id=1,
            import_file_code="IMP-3D-CALLER",
            update_category="Phase Cost Adjustment",
            target_phase="Phase 2",
            log_date="2026-12-31",
            note="Cost bumped",
            previous_cost=40000.0,
            new_cost=50000.25,
            is_active=True,
        )
        session.add(log)
        session.commit()
        soft_delete_update_log_service(session, log.update_id, user_name="tester")
        session.expire_all()
        assert session.get(ImportFile, 1).estimated_cost == Decimal("40000.000000")
        restore_update_log_service(session, log.update_id, user_name="tester")
        session.expire_all()
        assert session.get(ImportFile, 1).estimated_cost == Decimal("50000.250000")

        # 4. simulation save & list return strictly JSON-serializable floats
        saved = save_scenario_service(
            session,
            SavedScenarioCreate(
                scenario_name="FX +10%",
                import_file_id=1,
                simulation_request=WhatIfSimulationRequest(
                    currency="USD",
                    base_exchange_rate=49.5,
                    exchange_rate_change_pct=10.0,
                ),
                simulation_result={
                    "baseline_summary": {"total_landed_cost_egp": 1000000.5},
                    "simulated_summary": {"exchange_rate": 54.45, "total_landed_cost_egp": 1100000.75},
                    "variances": {"landed_cost_variance_egp": 100000.25, "landed_cost_variance_pct": 10.0},
                    "acid_risk_analysis": {"status": "SAFE"},
                    "risk_level": "MEDIUM",
                    "hedging_recommendations": [],
                },
            ),
            current_user="tester",
        )
        json.dumps(saved)
        assert type(saved["base_exchange_rate"]) is float
        assert type(saved["simulated_landed_cost"]) is float
        listed = list_saved_scenarios_service(session)
        assert len(listed) == 1
        json.dumps(listed)
        assert type(listed[0]["cost_variance_pct"]) is float

        # 5. master_items export rows & price trends return clean floats
        item = MasterItem(
            item_code="ITM-EXP-1",
            description_ar="صنف تصدير",
            last_customs_duty_pct=Decimal("10.00000000"),
            last_vat_pct=Decimal("14.00000000"),
            last_schedule_tax_pct=Decimal("5.00000000"),
        )
        session.add(item)
        session.flush()
        session.add(
            ItemPriceHistory(
                item_id=item.item_id,
                unit_price_fx=Decimal("10.50"),
                currency="USD",
                exchange_rate=Decimal("50.0"),
                unit_price_egp=Decimal("525.00"),
                landed_cost_egp=Decimal("650.25"),
                landed_cost_markup=Decimal("23.86"),
            )
        )
        session.commit()
        _, _, rows = MasterItemService.build_export_rows(session, lang="en", is_pdf=True)
        assert "10.0%" in rows[0]
        assert "10.00000000%" not in rows[0]
        trend = MasterItemService.get_price_trends(session, item.item_id)
        assert trend.average_unit_price_fx == 10.5
        assert trend.average_landed_cost_egp == 650.25
        assert trend.average_markup_percent == 23.86
    finally:
        session.close()
        engine.dispose()


def _seed_pre_migration_db(db_path: Path) -> None:
    engine = create_engine(f"sqlite:///{db_path.as_posix()}")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    s = Session()

    sup = Supplier(
        supplier_id=1,
        supplier_code="SUP-M3D-1",
        company_name="Supplier M3D",
        supplier_type="Manufacturer",
        registration_type="Commercial",
        foreign_exporter_id="EXP-M3D-1",
        foreign_exporter_country="China",
        foreign_exporter_country_code="CN",
        address="Shanghai",
        is_active=True,
    )
    esp = ExternalServiceProvider(
        provider_id=1,
        partner_code="ESP-M3D-1",
        partner_name="Broker M3D",
        partner_type="Customs Broker",
        credit_limit=Decimal("500000.25"),
        rating=4.5,
        is_active=True,
    )
    s.add_all([sup, esp])
    s.flush()

    imp = ImportFile(
        import_file_id=1,
        import_file_code="IMP-M3D-1",
        company_name="Sorour Logistics",
        supplier_id=1,
        supplier_name="Supplier M3D",
        broker_id=1,
        broker_name="Broker M3D",
        payment_term="LC",
        form4_classification="SUBJECT",
        estimated_cost=Decimal("200000.50"),
        progress_percent=50.0,
        is_active=True,
    )
    s.add(imp)
    s.flush()

    s.add(
        CustomsBrokerAdvance(
            id=1,
            advance_code="CADV-M3D-1",
            import_file_id=1,
            broker_id=1,
            broker_name="Broker M3D",
            advance_amount=Decimal("5000.00"),
            disbursement_date=date(2026, 12, 31),
            settled_amount=Decimal("0"),
            remaining_balance=Decimal("5000.00"),
        )
    )
    s.add(
        CargoClaimAndReservation(
            id=1,
            claim_code="CLM-M3D-1",
            import_file_id=1,
            claim_type="CARRIER_DAMAGE",
            damage_nature="LATENT",
            time_bar_statute_of_limitations_date=date(2027, 12, 31),
            target_party="Maersk",
            claimed_amount=Decimal("12500.75"),
            settled_amount=Decimal("8000.00"),
        )
    )
    s.add(
        LogisticsException(
            id=1,
            exception_code="EXC-M3D-1",
            import_file_id=1,
            exception_type="VALUATION_DISPUTE",
            title_ar="نزاع",
            title_en="Dispute",
            valuation_dispute_amount=Decimal("25000.25"),
            valuation_original_customs_val=Decimal("225000.75"),
            valuation_declared_val=Decimal("200000.50"),
        )
    )
    item = MasterItem(
        item_id=1,
        item_code="ITM-M3D-1",
        description_ar="صنف",
        last_customs_duty_pct=Decimal("10.50"),
        last_vat_pct=Decimal("14.00"),
        last_schedule_tax_pct=Decimal("5.25"),
    )
    s.add(item)
    s.flush()
    s.add(
        ItemSupplierCatalog(
            catalog_id=1,
            item_id=1,
            supplier_id=1,
            last_confirmed_price=Decimal("77.25"),
        )
    )
    s.add(
        ItemPriceHistory(
            history_id=1,
            item_id=1,
            supplier_id=1,
            import_file_id=1,
            unit_price_fx=Decimal("77.25"),
            currency="USD",
            exchange_rate=Decimal("49.50123456"),
            unit_price_egp=Decimal("3823.970870"),
            landed_cost_egp=Decimal("4500.50"),
            landed_cost_markup=Decimal("17.69"),
        )
    )
    s.add(
        SavedSimulationScenario(
            scenario_id=1,
            scenario_name="Sim M3D",
            import_file_id=1,
            base_exchange_rate=Decimal("49.50"),
            simulated_exchange_rate=Decimal("54.45"),
            rate_change_pct=Decimal("10.00"),
            baseline_landed_cost=Decimal("200000.50"),
            simulated_landed_cost=Decimal("220000.55"),
            cost_variance_amount=Decimal("20000.05"),
            cost_variance_pct=Decimal("10.00"),
        )
    )
    s.add(
        WarehouseReceivingRecord(
            receiving_id=1,
            grn_code="GRN-M3D-1",
            import_file_id=1,
            claim_amount_estimated=Decimal("4500.25"),
            discrepancy_rate_percent=1.5,
        )
    )
    s.commit()
    s.close()
    engine.dispose()

    # Downgrade ONLY the 23 target columns to FLOAT in SQLite DDL, add AUTOINCREMENT & trigger on import_files,
    # and stamp OLD_REV.
    con = sqlite3.connect(db_path)
    con.execute("PRAGMA foreign_keys=OFF")
    for table_name, cols in EXPECTED_TARGET_COLUMNS.items():
        orig_sql = con.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (table_name,)
        ).fetchone()[0]
        col_names = [r[1] for r in con.execute(f'PRAGMA table_info("{table_name}")').fetchall()]
        rows = con.execute(f'SELECT * FROM "{table_name}"').fetchall()
        idx_sqls = [
            r[0]
            for r in con.execute(
                "SELECT sql FROM sqlite_master WHERE tbl_name=? AND type='index' AND sql IS NOT NULL",
                (table_name,),
            ).fetchall()
        ]
        float_sql = orig_sql
        for col_name, prec, scale in cols:
            float_sql = re.sub(
                rf'(\b"?{re.escape(col_name)}"?\s+)NUMERIC\s*\(\s*{prec}\s*,\s*{scale}\s*\)',
                r"\1FLOAT",
                float_sql,
                count=1,
                flags=re.IGNORECASE,
            )
        if table_name == "import_files" and "AUTOINCREMENT" not in float_sql.upper():
            float_sql = float_sql.replace(
                "import_file_id INTEGER NOT NULL",
                "import_file_id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT",
                1,
            )
            float_sql = re.sub(
                r",\s*CONSTRAINT\s+pk_import_files\s+PRIMARY\s+KEY\s*\(\s*import_file_id\s*\)",
                "",
                float_sql,
                flags=re.IGNORECASE,
            )
        con.execute(f'DROP TABLE "{table_name}"')
        con.execute(float_sql)
        placeholders = ",".join("?" for _ in col_names)
        quoted = ",".join(f'"{c}"' for c in col_names)
        con.executemany(f'INSERT INTO "{table_name}" ({quoted}) VALUES ({placeholders})', rows)
        for idx_sql in idx_sqls:
            con.execute(idx_sql)

    con.execute("UPDATE sqlite_sequence SET seq = 77 WHERE name = 'import_files'")
    con.execute(
        "CREATE TRIGGER trg_import_files_3d_preserve AFTER INSERT ON import_files "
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
        counts = {}
        sums = {}
        for table_name, cols in EXPECTED_TARGET_COLUMNS.items():
            counts[table_name] = con.execute(f'SELECT COUNT(*) FROM "{table_name}"').fetchone()[0]
            expr = ", ".join(f'SUM("{c}")' for c, _p, _s in cols)
            sums[table_name] = con.execute(f'SELECT {expr} FROM "{table_name}"').fetchone()
        triggers = {
            r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='trigger'").fetchall()
        }
        seq = con.execute(
            "SELECT seq FROM sqlite_sequence WHERE name='import_files'"
        ).fetchone()[0]
        return counts, sums, triggers, seq
    finally:
        con.close()


def _assert_inline_checks_and_fks_enforced(db_path: Path) -> None:
    con = sqlite3.connect(db_path)
    try:
        con.execute("PRAGMA foreign_keys=ON")
        for col_name, bad_val in (
            ("payment_term", "INVALID_TERM"),
            ("fob_foreign_amount", -1),
            ("fob_exchange_rate", 0),
            ("fob_total_egp", -0.01),
            ("financing_markup_amount", -1),
            ("financing_markup_egp", -1),
            ("form4_classification", "INVALID_CLASS"),
        ):
            with pytest.raises(sqlite3.IntegrityError):
                con.execute(
                    f'UPDATE import_files SET "{col_name}" = ? WHERE import_file_id = 1',
                    (bad_val,),
                )
        with pytest.raises(sqlite3.IntegrityError):
            con.execute("UPDATE customs_broker_advances SET import_file_id = 99999 WHERE id = 1")
        with pytest.raises(sqlite3.IntegrityError):
            con.execute("UPDATE customs_broker_advances SET broker_id = 99999 WHERE id = 1")
    finally:
        con.close()


def test_alembic_roundtrip_all_9_tables_checks_fks_seq(tmp_path):
    db_path = tmp_path / "m4_batch3d_roundtrip.db"
    _seed_pre_migration_db(db_path)
    counts_0, sums_0, triggers_0, seq_0 = _snapshot_metrics(db_path)
    assert seq_0 == 77
    assert "trg_import_files_3d_preserve" in triggers_0
    _assert_inline_checks_and_fks_enforced(db_path)

    cfg = _alembic_cfg(db_path)
    prev_env = os.environ.get("DATABASE_PATH")
    os.environ["DATABASE_PATH"] = str(db_path)
    try:
        # 1. Upgrade
        eng = _sqlite_connect_fk_on(db_path)
        with eng.connect() as conn:
            cfg.attributes["connection"] = conn
            command.upgrade(cfg, NEW_REV)
            assert conn.execute(text("PRAGMA foreign_keys")).scalar() == 1
        eng.dispose()

        eng = create_engine(f"sqlite:///{db_path.as_posix()}")
        insp = inspect(eng)
        for table_name, cols in EXPECTED_TARGET_COLUMNS.items():
            cmap = {c["name"]: c["type"] for c in insp.get_columns(table_name)}
            for col_name, prec, scale in cols:
                t = cmap[col_name]
                assert isinstance(t, Numeric) and not isinstance(t, Float) and t.precision == prec and t.scale == scale, (
                    f"{table_name}.{col_name} expected NUMERIC({prec},{scale}), got {t!r}"
                )
        for table_name, col_names in EXCLUDED_NON_MONEY_FLOAT_COLUMNS.items():
            cmap = {c["name"]: c["type"] for c in insp.get_columns(table_name)}
            for col_name in col_names:
                assert isinstance(cmap[col_name], Float), f"{table_name}.{col_name} must remain Float"
        with eng.connect() as conn:
            assert conn.execute(text("PRAGMA integrity_check")).scalar() == "ok"
            assert conn.execute(text("PRAGMA foreign_key_check")).fetchall() == []
            assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == NEW_REV
        eng.dispose()

        assert _snapshot_metrics(db_path) == (counts_0, sums_0, triggers_0, seq_0)
        _assert_inline_checks_and_fks_enforced(db_path)

        # 2. Idempotent re-run
        mig_files = list((REPO_ROOT / "alembic" / "versions").glob(f"{NEW_REV}_*.py"))
        assert len(mig_files) == 1
        spec = importlib.util.spec_from_file_location("m4_b3d_mig", mig_files[0])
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

        # 3. Downgrade to b7d9f1a3c5e7
        eng = _sqlite_connect_fk_on(db_path)
        with eng.connect() as conn:
            cfg.attributes["connection"] = conn
            command.downgrade(cfg, OLD_REV)
            assert conn.execute(text("PRAGMA foreign_keys")).scalar() == 1
        eng.dispose()

        eng = create_engine(f"sqlite:///{db_path.as_posix()}")
        insp = inspect(eng)
        for table_name, cols in EXPECTED_TARGET_COLUMNS.items():
            cmap = {c["name"]: c["type"] for c in insp.get_columns(table_name)}
            for col_name, _p, _s in cols:
                assert isinstance(cmap[col_name], Float), f"{table_name}.{col_name} expected Float after downgrade"
        with eng.connect() as conn:
            assert conn.execute(text("PRAGMA integrity_check")).scalar() == "ok"
            assert conn.execute(text("PRAGMA foreign_key_check")).fetchall() == []
            assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == OLD_REV
        eng.dispose()
        _assert_inline_checks_and_fks_enforced(db_path)

        # 4. Re-upgrade to c8e0a2b4d6f8
        eng = _sqlite_connect_fk_on(db_path)
        with eng.connect() as conn:
            cfg.attributes["connection"] = conn
            command.upgrade(cfg, NEW_REV)
            assert conn.execute(text("PRAGMA foreign_keys")).scalar() == 1
        eng.dispose()

        assert _snapshot_metrics(db_path) == (counts_0, sums_0, triggers_0, seq_0)
        _assert_inline_checks_and_fks_enforced(db_path)
    finally:
        if prev_env is None:
            os.environ.pop("DATABASE_PATH", None)
        else:
            os.environ["DATABASE_PATH"] = prev_env
