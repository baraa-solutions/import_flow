"""C2-T31 migration round-trip, legacy server_default, and schema drift tests."""
import sqlite3
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect

import main  # noqa: F401 - register all ORM models
from database import migration_runner
from database.database import Base
from scripts.check_schema_drift import check_schema_drift
from utils.migration_linter import MigrationLinter

TARGET_TABLES = (
    "import_files",
    "financial_settlement_records",
    "logistics_service_invoices",
    "currencies",
    "exchange_rates",
)


def _alembic_cfg(db_path: Path) -> Config:
    cfg = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))
    cfg.attributes["url"] = f"sqlite:///{db_path.as_posix()}"
    cfg.attributes["configure_logger"] = False
    return cfg


def test_c2_t31_single_head_above_c1_and_linter():
    head_rev = migration_runner.get_head_revision()
    script = ScriptDirectory.from_config(migration_runner.build_alembic_config())
    assert script.get_heads() == [head_rev]
    chain = [r.revision for r in script.walk_revisions("base", head_rev)]
    assert "f9a1b2c3d4e5" in chain
    assert script.get_revision("f9a1b2c3d4e5").down_revision == "f9c1d2e3a4b5"

    versions_dir = Path(__file__).resolve().parents[2] / "alembic" / "versions"
    is_safe, issues = MigrationLinter.lint_directory(versions_dir)
    assert is_safe, issues


def test_c2_t31_migration_round_trip_and_existing_rows_default(tmp_path):
    db_file = tmp_path / "c2_t31_roundtrip.db"
    engine = create_engine(f"sqlite:///{db_file.as_posix()}")
    try:
        Base.metadata.create_all(bind=engine)
    finally:
        engine.dispose()

    # Simulate a pre-C2 database at C1 head (f9c1d2e3a4b5) with legacy rows lacking `version`
    conn = sqlite3.connect(db_file)
    for tbl in TARGET_TABLES:
        conn.execute(f"ALTER TABLE {tbl} DROP COLUMN version")
    conn.execute(
        """
        INSERT INTO currencies (currency_code, currency_name, currency_symbol, is_base_currency, decimal_places, is_active, created_at, updated_at)
        VALUES ('USD', 'US Dollar', '$', 0, 2, 1, '2026-12-01', '2026-12-01')
        """
    )
    curr_id = conn.execute("SELECT currency_id FROM currencies WHERE currency_code = 'USD'").fetchone()[0]
    conn.execute(
        """
        INSERT INTO exchange_rates (currency_id, commercial_rate, customs_rate, effective_date, is_active, created_at)
        VALUES (?, 50.0, 50.0, '2026-12-01', 1, '2026-12-01')
        """,
        (curr_id,),
    )
    conn.execute(
        """
        INSERT INTO import_files (
            import_file_code, company_name, supplier_name, shipment_mode, incoterm_code, priority,
            shipment_category, is_customs_released, port_of_discharge, target_free_days, service_type_preference,
            estimated_cost, estimated_cost_currency, current_module, current_stage, progress_percent,
            next_action, status, owner, is_active, created_at, created_by, updated_at, updated_by,
            is_partial_shipment, is_uninsured, deemed_insurance_rate, deemed_insurance_amount_egp,
            is_mock, is_simulated
        ) VALUES (
            'IMP-LEGACY-001', 'Test Co', 'Test Sup', 'Sea FCL', 'FOB', 'High',
            'New Purchase', 0, 'El Dekheila', 21, 'Direct',
            1000.0, 'USD', 'Phase 1', 'Stage 1', 10.0,
            'Next', 'Open', 'Kamal', 1, '2026-12-01', 'tester', '2026-12-01', 'tester',
            0, 0, 0.005, 0.0, 0, 0
        )
        """
    )
    imp_id = conn.execute("SELECT import_file_id FROM import_files WHERE import_file_code = 'IMP-LEGACY-001'").fetchone()[0]
    conn.execute(
        """
        INSERT INTO financial_settlement_records (
            settlement_code, import_file_id, incoterm_code, expense_invoices,
            total_fob_egp, total_expenses_egp, total_landed_cost_egp, average_markup_factor,
            item_landed_costs, status, accountant_name, is_active
        ) VALUES (
            'LCS-LEGACY-001', ?, 'FOB', '[]',
            1000.0, 100.0, 1100.0, 1.1,
            '[]', 'Draft', 'Kamal', 1
        )
        """,
        (imp_id,),
    )
    conn.execute(
        """
        INSERT INTO logistics_service_invoices (
            invoice_code, shipment_id, partner_id, partner_type, partner_name,
            invoice_number, invoice_date, currency, total_amount_fx, exchange_rate,
            total_amount_egp, vat_included, vat_amount, wht_deducted, wht_amount,
            net_payable_egp, paid_amount_egp, remaining_amount_egp,
            payment_status, status, approval_status, is_active,
            created_at, created_by, updated_at, updated_by
        ) VALUES (
            'LSI-LEGACY-001', ?, 1, 'freight', 'Maersk',
            'INV-LEG-1', '2026-12-01', 'USD', 100.0, 50.0,
            5000.0, 0, 0.0, 0, 0.0,
            5000.0, 0.0, 5000.0,
            'UNPAID', 'DRAFT', 'PENDING', 1,
            '2026-12-01', 'tester', '2026-12-01', 'tester'
        )
        """,
        (imp_id,),
    )
    conn.commit()
    conn.close()

    cfg = _alembic_cfg(db_file)
    command.stamp(cfg, "f9c1d2e3a4b5")
    command.upgrade(cfg, "head")

    # Verify upgrade added version=1 on all target tables and preserved existing rows
    conn = sqlite3.connect(db_file)
    assert conn.execute("SELECT version FROM currencies WHERE currency_code = 'USD'").fetchone()[0] == 1
    assert conn.execute("SELECT version FROM exchange_rates WHERE currency_id = ?", (curr_id,)).fetchone()[0] == 1
    assert conn.execute("SELECT version FROM import_files WHERE import_file_code = 'IMP-LEGACY-001'").fetchone()[0] == 1
    assert conn.execute("SELECT version FROM financial_settlement_records WHERE settlement_code = 'LCS-LEGACY-001'").fetchone()[0] == 1
    assert conn.execute("SELECT version FROM logistics_service_invoices WHERE invoice_code = 'LSI-LEGACY-001'").fetchone()[0] == 1
    conn.close()

    drift_after_upgrade = check_schema_drift(db_file, strict=True)
    assert drift_after_upgrade["has_drift"] is False, drift_after_upgrade["diffs"]

    # Downgrade back to C1 head -> version column removed, data preserved
    command.downgrade(cfg, "f9c1d2e3a4b5")
    engine_down = create_engine(f"sqlite:///{db_file.as_posix()}")
    try:
        insp = inspect(engine_down)
        for tbl in TARGET_TABLES:
            cols = {c["name"].lower() for c in insp.get_columns(tbl)}
            assert "version" not in cols, f"{tbl}.version still exists after downgrade"
    finally:
        engine_down.dispose()

    # Re-upgrade to head -> version restored and zero schema drift
    command.upgrade(cfg, "head")
    conn = sqlite3.connect(db_file)
    assert conn.execute("SELECT version FROM currencies WHERE currency_code = 'USD'").fetchone()[0] == 1
    assert conn.execute("SELECT version FROM import_files WHERE import_file_code = 'IMP-LEGACY-001'").fetchone()[0] == 1
    conn.close()

    drift_after_roundtrip = check_schema_drift(db_file, strict=True)
    assert drift_after_roundtrip["has_drift"] is False, drift_after_roundtrip["diffs"]
