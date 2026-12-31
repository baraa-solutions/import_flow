"""
Phase 2 startup migrations (docs/plans/update-system-phase2-5-spec.md A.2-A.7).

Every database here is a tmp_path file; the repo DB is never opened (test 12 checks its mtime).
"""
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import database.models  # noqa: F401 - registers every model in Base.metadata
import database.schema_upgrade_service as sus
from database import migration_runner
from database.database import Base
from database.migration_runner import BASELINE_REVISION, DbState
from database.schema_upgrade_service import SchemaUpgradeService
from modules.currencies.model import Currency
from utils import db_safety
from utils.migration_linter import MigrationLinter

REPO_ROOT = Path(__file__).resolve().parents[2]
PREVIOUS_HEAD = "7a8b9c0d1e2f"
HEAD_REVISION = migration_runner.get_head_revision()


class _SpyMasterData:
    calls = 0

    def __init__(self, session):
        pass

    def sync_all(self):
        type(self).calls += 1
        return {"status": "stub"}


@pytest.fixture(autouse=True)
def _isolate(monkeypatch):
    db_safety.clear_maintenance_mode()
    _SpyMasterData.calls = 0
    monkeypatch.setattr(sus, "MasterDataSyncService", _SpyMasterData)
    monkeypatch.setattr(SchemaUpgradeService, "_get_version_tag", staticmethod(lambda: "9.9.9"))
    yield
    db_safety.clear_maintenance_mode()


# ---------------------------------------------------------------- helpers

def _engine(db_file: Path):
    return create_engine(f"sqlite:///{db_file.as_posix()}")


def _startup(db_file: Path):
    engine = _engine(db_file)
    try:
        return SchemaUpgradeService.execute_safe_startup_upgrade(
            db_path=str(db_file), target_engine=engine, metadata=Base.metadata
        )
    finally:
        engine.dispose()


def _state(db_file: Path) -> DbState:
    engine = _engine(db_file)
    try:
        return migration_runner.inspect_db_state(engine).state
    finally:
        engine.dispose()


def _legacy_db(db_file: Path) -> Path:
    """A pre-Phase-2 DB: the full model schema with rows, no alembic_version table."""
    engine = _engine(db_file)
    try:
        Base.metadata.create_all(bind=engine)
        session = sessionmaker(bind=engine)()
        for code, name in (("EGP", "Egyptian Pound"), ("USD", "US Dollar"), ("EUR", "Euro")):
            session.add(Currency(currency_code=code, currency_name=name, currency_symbol=code))
        session.commit()
        session.close()
    finally:
        engine.dispose()
    conn = sqlite3.connect(db_file)
    conn.execute("CREATE TABLE legacy_notes (id INTEGER PRIMARY KEY, note TEXT)")
    conn.executemany("INSERT INTO legacy_notes (note) VALUES (?)", [("a",), ("b",)])
    conn.commit()
    conn.close()
    return db_file


def _set_revisions(db_file: Path, *revisions: str) -> None:
    conn = sqlite3.connect(db_file)
    conn.execute("CREATE TABLE IF NOT EXISTS alembic_version (version_num VARCHAR(32) NOT NULL)")
    conn.execute("DELETE FROM alembic_version")
    conn.executemany("INSERT INTO alembic_version (version_num) VALUES (?)", [(r,) for r in revisions])
    conn.commit()
    conn.close()


def _revisions(db_file: Path):
    conn = sqlite3.connect(db_file)
    try:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "alembic_version" not in tables:
            return None
        return [r[0] for r in conn.execute("SELECT version_num FROM alembic_version")]
    finally:
        conn.close()


def _row_counts(db_file: Path):
    conn = sqlite3.connect(db_file)
    try:
        tables = [
            r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")
            if r[0] != "alembic_version"
        ]
        return {t: conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in tables}
    finally:
        conn.close()


def _schema_sql(db_file: Path):
    conn = sqlite3.connect(db_file)
    try:
        return sorted(
            (r[0], r[1] or "")
            for r in conn.execute("SELECT name, sql FROM sqlite_master WHERE tbl_name != 'alembic_version'")
        )
    finally:
        conn.close()


def _pre_migration_files(db_file: Path):
    return sorted((db_file.parent / "backups").glob("pre_migration_*.db"))


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ---------------------------------------------------------------- inspect_db_state

def test_inspect_db_state_classifies_every_state(tmp_path):
    fresh = tmp_path / "fresh.db"
    assert _state(fresh) == DbState.FRESH

    legacy = _legacy_db(tmp_path / "legacy.db")
    assert _state(legacy) == DbState.UNSTAMPED
    _set_revisions(legacy)  # table present but empty
    assert _state(legacy) == DbState.UNSTAMPED

    _set_revisions(legacy, HEAD_REVISION)
    assert _state(legacy) == DbState.AT_HEAD
    _set_revisions(legacy, BASELINE_REVISION)
    assert _state(legacy) == DbState.BEHIND
    _set_revisions(legacy, PREVIOUS_HEAD)
    assert _state(legacy) == DbState.BEHIND
    _set_revisions(legacy, "ffffffffffff")
    assert _state(legacy) == DbState.UNKNOWN
    _set_revisions(legacy, PREVIOUS_HEAD[:4])  # a prefix is not a known revision
    assert _state(legacy) == DbState.UNKNOWN
    _set_revisions(legacy, PREVIOUS_HEAD, BASELINE_REVISION)
    assert _state(legacy) == DbState.UNKNOWN


def test_inspect_db_state_raises_on_corrupt_db(tmp_path):
    db_file = tmp_path / "corrupt.db"
    db_file.write_bytes(b"SQLite format 3\x00" + b"\xff" * 8192)
    with pytest.raises(Exception):
        _state(db_file)


# ---------------------------------------------------------------- A.7 1-9

def test_1_fresh_db_is_stamped_without_backup(tmp_path):
    db_file = tmp_path / "sorour_logistics.db"
    res = _startup(db_file)
    assert res["status"] == "upgraded_successfully"
    assert res["migration"]["state"] == "fresh"
    assert res["migration"]["action"] == "stamped"
    assert res["migration"]["to_revision"] == HEAD_REVISION
    assert _revisions(db_file) == [migration_runner.get_head_revision()]
    assert _pre_migration_files(db_file) == []


def test_2_legacy_unstamped_db_gets_verified_backup_then_stamp(tmp_path):
    db_file = _legacy_db(tmp_path / "sorour_logistics.db")
    counts_before = _row_counts(db_file)
    assert counts_before["currencies"] == 3 and counts_before["legacy_notes"] == 2

    res = _startup(db_file)

    assert res["status"] == "upgraded_successfully"
    assert res["migration"] == {
        "state": "unstamped",
        "action": "stamped",
        "from_revision": None,
        "to_revision": HEAD_REVISION,
        "backup_file": res["migration"]["backup_file"],
    }
    backups = _pre_migration_files(db_file)
    assert len(backups) == 1
    assert backups[0].name == res["migration"]["backup_file"]
    assert backups[0].name.startswith(f"pre_migration_unstamped_to_{HEAD_REVISION}_")
    assert db_safety.check_integrity(backups[0]) == "ok"
    assert _row_counts(backups[0]) == counts_before
    assert _revisions(db_file) == [HEAD_REVISION]
    assert _row_counts(db_file) == counts_before
    assert _SpyMasterData.calls == 1


def test_3_db_at_head_does_nothing(tmp_path, monkeypatch):
    db_file = tmp_path / "sorour_logistics.db"
    _startup(db_file)
    assert _state(db_file) == DbState.AT_HEAD

    def _no_upgrade(engine):
        raise AssertionError("upgrade_to_head must not run at head")

    def _no_backup(*args, **kwargs):
        raise AssertionError("no pre_migration backup at head")

    monkeypatch.setattr(migration_runner, "upgrade_to_head", _no_upgrade)
    monkeypatch.setattr(migration_runner, "take_pre_migration_backup", _no_backup)
    res = _startup(db_file)
    assert res["status"] == "upgraded_successfully"
    assert res["migration"]["action"] == "none"
    assert res["migration"]["state"] == "at_head"
    assert _pre_migration_files(db_file) == []


def test_4_behind_db_is_backed_up_and_upgraded_without_schema_change(tmp_path):
    db_file = _legacy_db(tmp_path / "sorour_logistics.db")
    _set_revisions(db_file, PREVIOUS_HEAD)
    schema_before = _schema_sql(db_file)
    counts_before = _row_counts(db_file)

    res = _startup(db_file)

    assert res["status"] == "upgraded_successfully"
    assert res["migration"]["state"] == "behind"
    assert res["migration"]["action"] == "upgraded"
    assert res["migration"]["from_revision"] == PREVIOUS_HEAD
    assert res["migration"]["to_revision"] == HEAD_REVISION
    backups = _pre_migration_files(db_file)
    assert [b.name for b in backups] == [res["migration"]["backup_file"]]
    assert backups[0].name.startswith(f"pre_migration_{PREVIOUS_HEAD}_to_{HEAD_REVISION}_")
    receipt = json.loads(backups[0].with_suffix(".db.json").read_text(encoding="utf-8"))
    assert receipt["sha256"] == _sha256(backups[0])
    assert receipt["size_bytes"] == backups[0].stat().st_size > 0
    assert receipt["integrity"] == "ok"
    assert (receipt["from_revision"], receipt["to_revision"]) == (PREVIOUS_HEAD, HEAD_REVISION)
    assert _revisions(backups[0]) == [PREVIOUS_HEAD]
    assert _revisions(db_file) == [HEAD_REVISION]
    schema_after = _schema_sql(db_file)
    pr6a_triggers = {"trg_audit_logs_no_update", "trg_audit_logs_no_delete"}
    batch_a_objects = {
        "uq_import_files_root_acid",
        "trg_import_files_acid_unique_ins",
        "trg_import_files_acid_unique_upd",
    }
    expected_migration_objects = pr6a_triggers | batch_a_objects
    installed_objects = {name for name, _sql in schema_after if name in expected_migration_objects}
    assert installed_objects == expected_migration_objects
    assert [row for row in schema_after if row[0] not in expected_migration_objects] == schema_before
    expected_counts = dict(counts_before)
    expected_counts["audit_change_reasons"] = 7  # PR-6A b4c6d8e0f2a5 seeds 7 default change reasons idempotently
    assert _row_counts(db_file) == expected_counts


def test_5_unknown_revision_r10_writes_nothing(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    import main  # import (and its own startup on the conftest DB) before this DB is inspected

    _SpyMasterData.calls = 0  # a first `import main` runs its own startup through the spy
    db_file = _legacy_db(tmp_path / "sorour_logistics.db")
    _set_revisions(db_file, "ffffffffffff")
    sha_before = _sha256(db_file)
    snapshot_calls = []
    monkeypatch.setattr(sus, "sqlite_online_backup", lambda *a, **k: snapshot_calls.append(a))

    res = _startup(db_file)

    assert res["status"] == "maintenance_mode"
    assert "R10" in res["error"] and "ffffffffffff" in res["error"]
    assert res["migration"]["action"] == "refused"
    assert db_safety.is_maintenance_mode() is True
    assert _sha256(db_file) == sha_before
    assert not (tmp_path / "backups").exists()
    assert snapshot_calls == []
    assert _SpyMasterData.calls == 0

    client = TestClient(main.app)
    blocked = client.post("/api/v1/production-sync/backup?target=dev")
    assert blocked.status_code == 503
    assert blocked.json()["detail"] == db_safety.MAINTENANCE_DETAIL


def test_6_two_alembic_rows_is_unknown(tmp_path):
    db_file = _legacy_db(tmp_path / "sorour_logistics.db")
    _set_revisions(db_file, PREVIOUS_HEAD, BASELINE_REVISION)
    sha_before = _sha256(db_file)
    res = _startup(db_file)
    assert res["status"] == "maintenance_mode"
    assert res["migration"]["state"] == "unknown"
    assert db_safety.is_maintenance_mode() is True
    assert _sha256(db_file) == sha_before


def test_7_pre_migration_backup_failure_blocks_the_stamp(tmp_path, monkeypatch):
    db_file = _legacy_db(tmp_path / "sorour_logistics.db")

    def _broken_backup(src, dest, **kwargs):
        raise db_safety.BackupVerificationError("simulated integrity failure")

    monkeypatch.setattr(migration_runner, "sqlite_online_backup", _broken_backup)
    res = _startup(db_file)
    assert res["status"] == "maintenance_mode"
    assert "pre-migration backup failed" in res["error"]
    assert db_safety.is_maintenance_mode() is True
    assert _revisions(db_file) is None  # alembic_version not created
    assert _pre_migration_files(db_file) == []
    assert _SpyMasterData.calls == 0


def test_8_failed_upgrade_keeps_backup_and_never_restores(tmp_path, monkeypatch):
    db_file = _legacy_db(tmp_path / "sorour_logistics.db")
    _set_revisions(db_file, PREVIOUS_HEAD)

    def _half_applied_upgrade(engine, *, backup):
        assert backup.path.is_file() and backup.sha256 == _sha256(backup.path)
        conn = sqlite3.connect(db_file)
        conn.execute("INSERT INTO legacy_notes (note) VALUES ('written-by-failed-migration')")
        conn.commit()
        conn.close()
        raise RuntimeError("simulated migration failure")

    monkeypatch.setattr(migration_runner, "upgrade_to_head", _half_applied_upgrade)
    res = _startup(db_file)

    assert res["status"] == "maintenance_mode"
    assert "simulated migration failure" in res["error"]
    assert db_safety.is_maintenance_mode() is True
    backups = _pre_migration_files(db_file)
    assert len(backups) == 1 and backups[0].name in res["error"]
    assert _row_counts(backups[0])["legacy_notes"] == 2
    # No automatic restore: the live DB still carries the failed migration's write.
    assert _row_counts(db_file)["legacy_notes"] == 3
    assert _revisions(db_file) == [PREVIOUS_HEAD]
    assert _SpyMasterData.calls == 0


def test_9_second_startup_after_stamp_takes_no_new_backup(tmp_path):
    db_file = _legacy_db(tmp_path / "sorour_logistics.db")
    first = _startup(db_file)
    assert first["migration"]["action"] == "stamped"
    backups_after_first = _pre_migration_files(db_file)
    assert len(backups_after_first) == 1

    second = _startup(db_file)
    assert second["status"] == "upgraded_successfully"
    assert second["migration"]["state"] == "at_head"
    assert second["migration"]["action"] == "none"
    assert second["migration"]["backup_file"] is None
    assert _pre_migration_files(db_file) == backups_after_first


# ---------------------------------------------------------------- A.7 10-13

def test_10_frozen_script_location_is_meipass(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    assert migration_runner.alembic_script_location() == tmp_path / "alembic"


def test_source_script_location_is_repo_alembic():
    assert migration_runner.alembic_script_location() == REPO_ROOT / "alembic"
    cfg = migration_runner.build_alembic_config()
    assert cfg.config_file_name is None
    assert cfg.attributes["configure_logger"] is False


def test_11_single_head_follows_the_baseline_and_linter_passes():
    from alembic.script import ScriptDirectory

    script = ScriptDirectory.from_config(migration_runner.build_alembic_config())
    assert script.get_heads() == [HEAD_REVISION]
    assert migration_runner.get_head_revision() == HEAD_REVISION
    # baseline -> f7a1c3e5b9d2 (users.must_change_password) -> b7c1d2e3f4a5 (system message codes)
    # -> c8d3e4f5a6b7 (email listener message codes) -> d9e4f5a6b7c8 (tax rates, B/L blocking codes)
    # -> f6a7b8c9d0e1 (CBM shipment_mode, planning sessions created_by/updated_by)
    # -> a0b1c2d3e4f5 (audit & soft-delete columns across models)
    # -> b2c3d4e5f6a7 (shipped_on_board_date on shipment_bookings)
    # -> c7e1f2a3b4d5 (customs_consultation_sessions broker_id / broker_name nullable)
    # -> d1a2b3c4e5f6 (MD02 and MD04 fields)
    # -> c3d4e5f6a7b8 (trademark and contact fields)
    # -> d4e5f6a7b8c9 (logistics service invoices and insurance policies)
    # -> e4f5a6b7c8d9 (pre-Form 4 readiness pipeline)
    # -> a1b2c3d4e5f6 (budget_currency in projects)
    assert script.get_revision("31d07e809725").down_revision == "7a8b9c0d1e2f"
    assert script.get_revision("7a8b9c0d1e2f").down_revision == "b4e8a1d7c2f0"
    assert script.get_revision("b4e8a1d7c2f0").down_revision == "f5a6b7c8d9e0"
    assert script.get_revision("f5a6b7c8d9e0").down_revision == "e8c2a4f6d1b3"
    assert script.get_revision("e8c2a4f6d1b3").down_revision == "f43be29cd186"
    assert script.get_revision("f43be29cd186").down_revision == "aa33cc55ee77"
    assert script.get_revision("aa33cc55ee77").down_revision == "ff22bb33dd44"
    assert script.get_revision("ff22bb33dd44").down_revision == "ee33aa44cc55"
    assert script.get_revision("ee33aa44cc55").down_revision == "dd22aa33cc44"
    assert script.get_revision("dd22aa33cc44").down_revision == "cc11aa22bb33"
    assert script.get_revision("cc11aa22bb33").down_revision == "bb11aa22cc44"
    assert script.get_revision("bb11aa22cc44").down_revision == "aa11bb22cc33"
    assert script.get_revision("aa11bb22cc33").down_revision == "ff11aa22bb33"

    # Linearized chain: ... -> a3c7e1b9d4f2 -> a7c1e9d3f5b2 (exclusive payment pathway)
    # -> b3d5f7a9c1e2 (certificate expiry dates) -> b8d2f4a6c1e3 (CargoX integration mode)
    # -> c4e8a2f6b1d9 (net FOB valuation snapshot)
    # -> c4a8e2f6b1d3 (air shipment records & draft AWB reviews)
    # -> d5f1a3c7e9b2 (supplier sub-ledger, credit limit governance) -> be26ad451c39
    # -> f7c2e1a9d4b6 (incoterm_responsibilities is_active soft delete)
    # -> c1d4e7f2a8b5 (record_locks pessimistic edit lock table)
    # -> d2e5f8a1b3c7 (phase 3 document_validity_rules, gafta_member_countries, origin & insurance validity cols)
    # -> e3f6a9b2c4d8 (batch 1 stage 1 supplier documents, versions, aliases, material codes, UOM conversions)
    # -> f4a7b0c3d5e9 (batch 1 stage 2 supplier invoices, lines, charges, po line allocations, swift exceptions)
    # -> a5b8c1d4e6f0 (batch 1 stage 3 packing lists, handling units, contents, lot evidence records)
    # -> b6c9d2e5f7a1 (batch 1 stage 4 delivery notes and delivery note lines)
    # -> c7d0e3f6a8b2 (batch 1 optional EGS code mappings)
    # -> d8e1f4a7b9c3 (batch 2 stage 1 PO payment installments)
    # -> e9f2a5b8c0d4 (batch 2 stage 2 supplier refund settlement)
    # -> f1a3b6c9d2e5 (batch 2 stage 3 SWIFT gross/fees/net and charge bearer)
    # -> a7b9c1d3e5f8 (batch 2 stage 4 third-party payment authorizations and intermediary fields)
    # -> b8c0d2e4f6a9 (batch 3 stage 1 form4 classification, 13 exemptions table, and clearance gate)
    # -> c9d1e3f5a7b0 (batch 3 stage 2 form4 bank sla, pauses, cairo bank holidays, and pre-send attestations)
    # -> d0e2f4a6b8c1 (batch 4 stage 1 origin preferential status, EUR.1/CoO items, and whitelist inputs)
    # -> e1f3a5b7c9d2 (batch 4 stage 2 consultation approval snapshot, claim exemption resolution, declaration lock & adjustments)
    # -> f2a4b6c8d0e3 (batch 5 stage 1 D04 pre-shipment inspection & D05 loading waiting / detention)
    # -> a3b5c7d9e1f4 (batch 5 stage 2 D07 arrival precedence & D18 free days contract/tariff)
    # -> b4c6d8e0f2a5 (batch 6 stage 1 D12 append-only audit & change reasons, D22/D23 tasks & morning digest)
    # -> c5d7e9f1a3b6 (batch 6 stage 2 D19 7-doc readiness clearance & D25 action block overrides)
    # -> d6e8f0a2b4c7 (F32:13 partial unique index uq_acid_sessions_active_number on acid_registration_sessions)
    # -> e7f9a1b3c5d8 (FIX-03 stable user_id FKs, role_code snapshots, and SoD/role CHECKs on customs_declaration_adjustments)
    # -> f8a0b2c4d6e9 (M4 Phase 1 migrate 126 core financial Float columns to Numeric(20,6) / Numeric(20,8))
    # -> a9c1e3f5b7d9 (upgrade exchange_rates.commercial_rate & customs_rate from Numeric(12,4) to Numeric(20,8))
    # -> b1d2e3f4a5c6 (FX-APPROVAL-GUARD add financial_settlement_fx_snapshot JSON column to import_files)
    # -> b1d3f5a7c9e1 (M4-BATCH2A migrate 52 RELEASE_BLOCKER Float columns across 11 tables to Numeric(20,6)/(20,8))
    # -> c2e4a6b8d0f2 (M4-BATCH2B migrate 10 trade_finance Float columns across 3 tables to Numeric(20,6)/(20,8))
    # -> d3f5b7c9e1a3 (M4-BATCH2C migrate 18 import_files Float columns to Numeric(20,6)/(20,8))
    # -> e4a6c8d0f2b4 (M4-BATCH2D migrate 36 storage/form4/deposits/regimes/containers/split/claims Float columns to Numeric(20,6)/(20,8))
    # -> f5b7d9e1a3c5 (M4-BATCH3A migrate 27 shipping_scenario_items Float columns to Numeric(20,6)/(20,8))
    # -> a6c8e0f2b4d6 (M4-BATCH3B migrate 27 ops/form4-exemptions/cargox/quotes/multimodal/requirements/updates Float columns to Numeric(20,6)/(20,8))
    # -> b7d9f1a3c5e7 (M4-BATCH3C migrate 23 clearance/broker/consultation/banking/declaration/reconciliation Float columns to Numeric(20,6)/(20,8))
    # -> c8e0a2b4d6f8 (M4-BATCH3D migrate 23 import_files/esp/claims/exceptions/master_items/simulation/warehouse Float columns to Numeric(20,6)/(20,8))
    # -> e0f2a4c6b8d1 (WHT-POLICY add nullable wht_subject + broker vat_included/vat_amount)
    # -> d9f1b3c5e7a9 (CUSTOMS-ADVANCE add advance_deducted_fx and ADVANCE_DEDUCTION charge type)
    # -> a8c4e2f1b9d3 (Batch A: family-aware ACID DB guard & reopened_after_export)
    # -> f2a4c6e8b0d1 (Batch B: single active session on users + refresh_tokens.session_id)
    # -> c3d5e7f9a1b2 (Batch C: version column on remaining 9 P0 tables)
    # -> e1e3e4c0a281 (version counters for merged batches E1, E3 and E4)
    assert HEAD_REVISION == "e1e3e4c0a281"
    assert script.get_revision(HEAD_REVISION).down_revision == "c3d5e7f9a1b2"
    assert script.get_revision("c3d5e7f9a1b2").down_revision == "f2a4c6e8b0d1"
    assert script.get_revision("f2a4c6e8b0d1").down_revision == "a8c4e2f1b9d3"
    assert script.get_revision("a8c4e2f1b9d3").down_revision == "d9f1b3c5e7a9"
    assert script.get_revision("d9f1b3c5e7a9").down_revision == "e0f2a4c6b8d1"
    assert script.get_revision("e0f2a4c6b8d1").down_revision == "c8e0a2b4d6f8"
    assert script.get_revision("c8e0a2b4d6f8").down_revision == "b7d9f1a3c5e7"
    assert script.get_revision("b7d9f1a3c5e7").down_revision == "a6c8e0f2b4d6"
    assert script.get_revision("a6c8e0f2b4d6").down_revision == "f5b7d9e1a3c5"
    assert script.get_revision("f5b7d9e1a3c5").down_revision == "e4a6c8d0f2b4"
    assert script.get_revision("e4a6c8d0f2b4").down_revision == "d3f5b7c9e1a3"
    assert script.get_revision("d3f5b7c9e1a3").down_revision == "c2e4a6b8d0f2"
    assert script.get_revision("c2e4a6b8d0f2").down_revision == "b1d3f5a7c9e1"
    assert script.get_revision("b1d3f5a7c9e1").down_revision == "b1d2e3f4a5c6"
    assert script.get_revision("b1d2e3f4a5c6").down_revision == "a9c1e3f5b7d9"
    assert script.get_revision("a9c1e3f5b7d9").down_revision == "f8a0b2c4d6e9"
    assert script.get_revision("f8a0b2c4d6e9").down_revision == "e7f9a1b3c5d8"
    assert script.get_revision("e7f9a1b3c5d8").down_revision == "d6e8f0a2b4c7"
    assert script.get_revision("d6e8f0a2b4c7").down_revision == "c5d7e9f1a3b6"
    assert script.get_revision("c5d7e9f1a3b6").down_revision == "b4c6d8e0f2a5"
    assert script.get_revision("b4c6d8e0f2a5").down_revision == "a3b5c7d9e1f4"
    assert script.get_revision("a3b5c7d9e1f4").down_revision == "f2a4b6c8d0e3"
    assert script.get_revision("f2a4b6c8d0e3").down_revision == "e1f3a5b7c9d2"
    assert script.get_revision("e1f3a5b7c9d2").down_revision == "d0e2f4a6b8c1"
    assert script.get_revision("d0e2f4a6b8c1").down_revision == "c9d1e3f5a7b0"
    assert script.get_revision("c9d1e3f5a7b0").down_revision == "b8c0d2e4f6a9"
    assert script.get_revision("b8c0d2e4f6a9").down_revision == "a7b9c1d3e5f8"
    assert script.get_revision("a7b9c1d3e5f8").down_revision == "f1a3b6c9d2e5"
    assert script.get_revision("f1a3b6c9d2e5").down_revision == "e9f2a5b8c0d4"
    assert script.get_revision("e9f2a5b8c0d4").down_revision == "d8e1f4a7b9c3"
    assert script.get_revision("d8e1f4a7b9c3").down_revision == "c7d0e3f6a8b2"
    assert script.get_revision("c7d0e3f6a8b2").down_revision == "b6c9d2e5f7a1"
    assert script.get_revision("b6c9d2e5f7a1").down_revision == "a5b8c1d4e6f0"
    assert script.get_revision("a5b8c1d4e6f0").down_revision == "f4a7b0c3d5e9"
    assert script.get_revision("f4a7b0c3d5e9").down_revision == "e3f6a9b2c4d8"
    assert script.get_revision("e3f6a9b2c4d8").down_revision == "d2e5f8a1b3c7"
    assert script.get_revision("d2e5f8a1b3c7").down_revision == "c1d4e7f2a8b5"
    assert script.get_revision("c1d4e7f2a8b5").down_revision == "f7c2e1a9d4b6"
    assert script.get_revision("f7c2e1a9d4b6").down_revision == "be26ad451c39"
    assert script.get_revision("be26ad451c39").down_revision == "d5f1a3c7e9b2"
    assert script.get_revision("d5f1a3c7e9b2").down_revision == "c4a8e2f6b1d3"
    assert script.get_revision("c4a8e2f6b1d3").down_revision == "c4e8a2f6b1d9"
    assert script.get_revision("c4e8a2f6b1d9").down_revision == "b8d2f4a6c1e3"
    assert script.get_revision("b8d2f4a6c1e3").down_revision == "b3d5f7a9c1e2"
    assert script.get_revision("b3d5f7a9c1e2").down_revision == "a7c1e9d3f5b2"
    assert script.get_revision("a7c1e9d3f5b2").down_revision == "a3c7e1b9d4f2"
    assert script.get_revision("ff11aa22bb33").down_revision == "ee66aa77bb88"
    assert script.get_revision("ee66aa77bb88").down_revision == "ee55aa66bb77"
    assert script.get_revision("ee55aa66bb77").down_revision == "ee44aa55bb66"
    assert script.get_revision("ee44aa55bb66").down_revision == "ee33aa44bb55"
    assert script.get_revision("ee33aa44bb55").down_revision == "ee22aa33bb44"
    assert script.get_revision("ee22aa33bb44").down_revision == "ee11aa22bb33"
    assert script.get_revision("ee11aa22bb33").down_revision == "d1e2f3a4b5c6"
    assert script.get_revision("d1e2f3a4b5c6").down_revision == "c35e0daacd1f"
    assert script.get_revision("c35e0daacd1f").down_revision == "a9b8c7d6e5f4"
    assert script.get_revision("a9b8c7d6e5f4").down_revision == "7801936538f8"
    assert script.get_revision("7801936538f8").down_revision == "e1a2b3c4d5e6"
    assert script.get_revision("e1a2b3c4d5e6").down_revision == "d8e9f0a1b2c3"
    assert script.get_revision("d8e9f0a1b2c3").down_revision == "c7d8e9f0a1b2"
    assert script.get_revision("c7d8e9f0a1b2").down_revision == "c5d6e7f8a9b0"
    assert script.get_revision("c5d6e7f8a9b0").down_revision == "b4c5d6e7f8a9"
    assert script.get_revision("b4c5d6e7f8a9").down_revision == "f3a1b2c4d5e6"
    assert script.get_revision("f3a1b2c4d5e6").down_revision == "ad470b9c8474"
    assert script.get_revision("ad470b9c8474").down_revision == "a6b7c8d9e0f1"
    assert script.get_revision("a6b7c8d9e0f1").down_revision == "a5b6c7d8e9f0"
    assert script.get_revision("a5b6c7d8e9f0").down_revision == "f4b5c6d7e8f9"
    assert script.get_revision("f4b5c6d7e8f9").down_revision == "d0e1f2a3b4c5"
    assert script.get_revision("d0e1f2a3b4c5").down_revision == "f2a3b4c5d6e7"
    assert script.get_revision("f2a3b4c5d6e7").down_revision == "f1a2b3c4d5e6"
    assert script.get_revision("f1a2b3c4d5e6").down_revision == "c9d0e1f2a3b4"
    assert script.get_revision("c9d0e1f2a3b4").down_revision == "b8c9d0e1f2a3"
    assert script.get_revision("b8c9d0e1f2a3").down_revision == "a7b8c9d0e1f2"
    assert script.get_revision("a7b8c9d0e1f2").down_revision == "73cee71ca978"
    assert script.get_revision("73cee71ca978").down_revision == "f3a4b5c6d7e8"
    assert script.get_revision("f3a4b5c6d7e8").down_revision == "e2f3a4b5c6d7"
    assert script.get_revision("e2f3a4b5c6d7").down_revision == "a1b2c3d4e5f6"
    assert script.get_revision("a1b2c3d4e5f6").down_revision == "e4f5a6b7c8d9"
    assert script.get_revision("e4f5a6b7c8d9").down_revision == "d4e5f6a7b8c9"
    assert script.get_revision("d4e5f6a7b8c9").down_revision == "c3d4e5f6a7b8"
    assert script.get_revision("c3d4e5f6a7b8").down_revision == "d1a2b3c4e5f6"
    assert script.get_revision("d1a2b3c4e5f6").down_revision == "c7e1f2a3b4d5"
    assert script.get_revision("c7e1f2a3b4d5").down_revision == "b2c3d4e5f6a7"
    assert script.get_revision("b2c3d4e5f6a7").down_revision == "a0b1c2d3e4f5"


    assert script.get_revision("a0b1c2d3e4f5").down_revision == "f6a7b8c9d0e1"
    assert script.get_revision("f6a7b8c9d0e1").down_revision == "e5f6a7b8c9d0"
    assert script.get_revision("e5f6a7b8c9d0").down_revision == "d9e4f5a6b7c8"
    assert script.get_revision("d9e4f5a6b7c8").down_revision == "c8d3e4f5a6b7"
    assert script.get_revision("c8d3e4f5a6b7").down_revision == "b7c1d2e3f4a5"
    assert script.get_revision("b7c1d2e3f4a5").down_revision == "f7a1c3e5b9d2"
    assert script.get_revision("f7a1c3e5b9d2").down_revision == BASELINE_REVISION
    assert script.get_revision(BASELINE_REVISION).down_revision == "d3e4f5a6b7c8"
    is_safe, issues = MigrationLinter.lint_directory(REPO_ROOT / "alembic" / "versions")
    assert is_safe, issues


def test_12_alembic_cli_honours_database_path(tmp_path):
    db_file = tmp_path / "cli.db"
    repo_db = REPO_ROOT / "sorour_logistics.db"
    repo_mtime = repo_db.stat().st_mtime_ns if repo_db.exists() else None
    env = {k: v for k, v in os.environ.items() if k != "DATABASE_URL"}
    env["DATABASE_PATH"] = str(db_file)
    env["SECRET_KEY"] = "subprocess-secret-key-0123456789abcdef-xyz"
    proc = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "alembic.ini", "stamp", "head"],
        cwd=str(REPO_ROOT), env=env, capture_output=True, text=True, timeout=600,
    )
    assert proc.returncode == 0, proc.stdout[-2000:] + proc.stderr[-2000:]
    assert _revisions(db_file) == [HEAD_REVISION]
    if repo_mtime is not None:
        assert repo_db.stat().st_mtime_ns == repo_mtime


def test_13_pre_migration_backups_are_protected_from_pruning(tmp_path):
    assert db_safety.is_protected_backup("pre_migration_x.db") is True
    assert db_safety.PRE_MIGRATION_PREFIX in db_safety.PROTECTED_BACKUP_PREFIXES
    backups = tmp_path / "backups"
    backups.mkdir()
    protected = [
        backups / "pre_migration_unstamped_to_e1f2a3b4c5d6_20260101_000000.db",
        backups / "auto_pre_upgrade_v1.0.0_20200101_000000_pre_migration_hold.db",
    ]
    for p in protected:
        p.write_bytes(b"x")
    for i in range(12):
        (backups / f"auto_pre_upgrade_v1.0.{i}_2025010{i % 10}_00000{i % 10}_{i}.db").write_bytes(b"x")
    removed = SchemaUpgradeService._prune_snapshots(backups, max_auto_backups=1, keep_path=None)
    assert removed  # the pruner did run
    for p in protected:
        assert p.exists()
        assert p.name not in removed


# ---------------------------------------------------------------- review fixes

_REVISION_TEMPLATE = '''"""{rev}"""
from alembic import op
import sqlalchemy as sa

revision = "{rev}"
down_revision = {down!r}
branch_labels = None
depends_on = None


def upgrade() -> None:
{body}


def downgrade() -> None:
    pass
'''


def _temp_script_dir(tmp_path: Path, revisions) -> Path:
    """A throwaway Alembic script dir (the repo's env.py + the given revisions)."""
    root = tmp_path / "alembic"
    (root / "versions").mkdir(parents=True)
    (root / "env.py").write_bytes((REPO_ROOT / "alembic" / "env.py").read_bytes())
    down = None
    for rev, body in revisions:
        (root / "versions" / f"{rev}_test.py").write_text(
            _REVISION_TEMPLATE.format(rev=rev, down=down, body=body), encoding="utf-8"
        )
        down = rev
    return root


def test_failing_revision_leaves_db_at_last_successful_revision(tmp_path, monkeypatch):
    """transaction_per_migration: each revision commits with its alembic_version update."""
    script_dir = _temp_script_dir(tmp_path, [
        ("aaaa00000001", '    op.create_table("t1", sa.Column("id", sa.Integer, primary_key=True))'),
        ("aaaa00000002", '    op.create_table("t2", sa.Column("id", sa.Integer, primary_key=True))'),
        ("aaaa00000003", '    op.execute("INSERT INTO t2 (id) VALUES (99)")\n'
                         '    raise RuntimeError("simulated broken revision")'),
    ])
    monkeypatch.setattr(migration_runner, "alembic_script_location", lambda: script_dir)
    db_file = tmp_path / "chain.db"
    engine = _engine(db_file)
    try:
        with pytest.raises(RuntimeError, match="simulated broken revision"):
            migration_runner.upgrade_to_head(engine)
    finally:
        engine.dispose()
    assert _revisions(db_file) == ["aaaa00000002"]
    conn = sqlite3.connect(db_file)
    assert conn.execute("SELECT id FROM t2").fetchall() == []  # failed revision was rolled back
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    conn.close()
    assert {"t1", "t2"} <= tables


def test_upgrade_through_a_chain_reaches_head(tmp_path, monkeypatch):
    script_dir = _temp_script_dir(tmp_path, [
        ("bbbb00000001", '    op.create_table("t1", sa.Column("id", sa.Integer, primary_key=True))'),
        ("bbbb00000002", '    op.create_table("t2", sa.Column("id", sa.Integer, primary_key=True))'),
    ])
    monkeypatch.setattr(migration_runner, "alembic_script_location", lambda: script_dir)
    db_file = tmp_path / "chain_ok.db"
    engine = _engine(db_file)
    try:
        assert migration_runner.upgrade_to_head(engine) == "bbbb00000002"
        assert migration_runner.stamp_head(engine) == "bbbb00000002"
    finally:
        engine.dispose()
    assert _revisions(db_file) == ["bbbb00000002"]


def test_engine_database_different_from_db_path_fails_before_any_write(tmp_path):
    db_path_file = _legacy_db(tmp_path / "declared.db")
    engine_file = _legacy_db(tmp_path / "actual.db")
    shas = (_sha256(db_path_file), _sha256(engine_file))
    engine = _engine(engine_file)
    try:
        res = SchemaUpgradeService.execute_safe_startup_upgrade(
            db_path=str(db_path_file), target_engine=engine, metadata=Base.metadata
        )
    finally:
        engine.dispose()
    assert res["status"] == "maintenance_mode"
    assert "differs from DATABASE_PATH" in res["error"]
    assert db_safety.is_maintenance_mode() is True
    assert (_sha256(db_path_file), _sha256(engine_file)) == shas
    assert not (tmp_path / "backups").exists()
    assert _SpyMasterData.calls == 0


def test_uri_engine_on_the_same_file_is_accepted(tmp_path):
    db_file = _legacy_db(tmp_path / "same.db")
    engine = create_engine(f"sqlite:///file:{db_file.as_posix()}?mode=rwc&uri=true")
    try:
        assert migration_runner.sqlite_engine_file(engine) == Path(db_file.as_posix())
        res = SchemaUpgradeService.execute_safe_startup_upgrade(
            db_path=str(db_file), target_engine=engine, metadata=Base.metadata
        )
    finally:
        engine.dispose()
    assert res["status"] == "upgraded_successfully"
    assert res["migration"]["action"] == "stamped"
    assert len(_pre_migration_files(db_file)) == 1


def test_in_memory_engine_never_backs_up_the_db_path_file(tmp_path):
    decoy = _legacy_db(tmp_path / "decoy.db")
    sha = _sha256(decoy)
    engine = create_engine("sqlite://")
    try:
        assert migration_runner.sqlite_engine_file(engine) is None
        res = SchemaUpgradeService.execute_safe_startup_upgrade(
            db_path=str(decoy), target_engine=engine, metadata=Base.metadata
        )
    finally:
        engine.dispose()
    assert res["status"] == "upgraded_successfully"
    assert res["backup_created"] is None
    assert res["migration"]["backup_file"] is None
    assert list((tmp_path / "backups").glob("*.db")) == []
    assert _sha256(decoy) == sha


def test_session_db_has_its_own_folder_so_backups_do_not_leak_into_temp():
    session_db = Path(os.environ["DATABASE_PATH"])
    assert session_db.parent.name.startswith("importflow_test_db_")
    assert db_safety.backups_dir_for(session_db) == (session_db.parent / "backups").resolve()
    # conftest stamps the session DB right after create_all, so `import main` takes no pre_migration backup.
    assert _revisions(session_db) == [HEAD_REVISION]
    assert _pre_migration_files(session_db) == []


def test_session_engine_url_points_into_the_test_temp_dir():
    from database.database import DATABASE_URL, engine

    assert "DATABASE_URL" not in os.environ
    assert engine.dialect.name == "sqlite"
    engine_file = migration_runner.sqlite_engine_file(engine)
    assert engine_file is not None
    assert engine_file.resolve().parent.name.startswith("importflow_test_db_")
    assert engine_file.resolve() == Path(os.environ["DATABASE_PATH"]).resolve()
    assert "importflow_test_db_" in DATABASE_URL


def test_fresh_db_with_a_file_gets_no_auto_snapshot(tmp_path):
    db_file = tmp_path / "sorour_logistics.db"
    sqlite3.connect(db_file).execute("PRAGMA user_version = 1").connection.close()  # non-empty file, no tables
    assert db_file.stat().st_size > 0
    res = _startup(db_file)
    assert res["status"] == "upgraded_successfully"
    assert res["migration"]["state"] == "fresh"
    assert res["backup_created"] is None
    assert list((tmp_path / "backups").glob("*.db")) == []


def _fake_app_update_repository(monkeypatch, **attrs):
    import types

    fake = types.ModuleType("modules.app_update.repository")
    for name, value in attrs.items():
        setattr(fake, name, value)
    monkeypatch.setitem(sys.modules, "modules.app_update.repository", fake)


def test_rollback_hook_missing_fails_closed(monkeypatch, tmp_path):
    _fake_app_update_repository(monkeypatch)  # the hook cannot be imported: the startup must not write
    db_file = _legacy_db(tmp_path / "sorour_logistics.db")
    res = _startup(db_file)
    assert res["status"] == "maintenance_mode"
    assert "rollback state unreadable" in res["error"]
    assert not (tmp_path / "backups").exists()


def test_rollback_pending_reason_blocks_startup_before_any_write(tmp_path, monkeypatch):
    seen = []

    def _reason(db_path):
        seen.append(Path(db_path))
        return "rollback pending: restore failed"

    _fake_app_update_repository(monkeypatch, rollback_pending_reason=_reason)
    db_file = _legacy_db(tmp_path / "sorour_logistics.db")
    sha = _sha256(db_file)
    res = _startup(db_file)
    assert seen == [db_file]
    assert res["status"] == "maintenance_mode"
    assert res["error"] == "rollback pending: restore failed"
    assert db_safety.maintenance_reason() == "rollback pending: restore failed"
    assert _sha256(db_file) == sha
    assert not (tmp_path / "backups").exists()
    assert _SpyMasterData.calls == 0


def test_rollback_hook_error_fails_closed(tmp_path, monkeypatch):
    def _boom(db_path):
        raise OSError("state file unreadable")

    _fake_app_update_repository(monkeypatch, rollback_pending_reason=_boom)
    db_file = _legacy_db(tmp_path / "sorour_logistics.db")
    res = _startup(db_file)
    assert res["status"] == "maintenance_mode"
    assert "rollback state unreadable" in res["error"]
    assert not (tmp_path / "backups").exists()


def test_rollback_hook_none_lets_startup_continue(tmp_path, monkeypatch):
    _fake_app_update_repository(monkeypatch, rollback_pending_reason=lambda db_path: None)
    res = _startup(tmp_path / "sorour_logistics.db")
    assert res["status"] == "upgraded_successfully"


def test_real_rollback_block_file_blocks_only_its_own_db(tmp_path, monkeypatch):
    """Integration with modules.app_update.repository: a rollback_blocked.json for this DB (and a version that
    is not installed) keeps the startup read-only; the same block for another DB does not."""
    from modules.app_update.repository import UpdateFileRepository

    data_dir = tmp_path / "updates"
    data_dir.mkdir()
    monkeypatch.setenv("UPDATE_DATA_DIR", str(data_dir))
    (tmp_path / "blocked").mkdir()
    db_file = _legacy_db(tmp_path / "blocked" / "sorour_logistics.db")
    block = {"db_path": str(db_file), "to_version": "0.0.1-never-installed", "reason": "test", "installer_path": "x.exe"}
    UpdateFileRepository(data_dir).save_rollback_block(block)
    sha = _sha256(db_file)

    res = _startup(db_file)
    assert res["status"] == "maintenance_mode"
    assert res["error"].startswith("rollback pending")
    assert _sha256(db_file) == sha
    db_safety.clear_maintenance_mode()

    other = tmp_path / "other.db"
    assert _startup(other)["status"] == "upgraded_successfully"


# ---------------------------------------------------------------- A.1 helpers

def test_quick_check_reports_ok_and_never_creates_files(tmp_path):
    db_file = _legacy_db(tmp_path / "q.db")
    assert db_safety.quick_check(db_file) == "ok"
    missing = tmp_path / "missing.db"
    with pytest.raises(FileNotFoundError):
        db_safety.quick_check(missing)
    assert not missing.exists()


def test_prefix_constants_rebuild_protected_prefixes():
    assert db_safety.PROTECTED_BACKUP_PREFIXES == (
        db_safety.PRE_INSTALL_PREFIX,
        db_safety.PRE_UPDATE_PREFIX,
        db_safety.PRE_MIGRATION_PREFIX,
        db_safety.PRE_RESTORE_PREFIX,
    )
    assert db_safety.PROTECTED_BACKUP_PREFIXES == ("pre_install_", "pre_update_", "pre_migration_", "pre_restore_")


def test_upgrade_from_legacy_import_files_with_quoted_default(tmp_path):
    """Regression test: import_files with inland_transport_status DEFAULT "NOT_BOOKED"
    must upgrade from f6a7b8c9d0e1 to head without batch_alter_table failing on non-constant default."""
    db_file = _legacy_db(tmp_path / "legacy_quoted.db")
    conn = sqlite3.connect(db_file)
    # Recreate import_files to have the exact legacy DDL with double quotes in DEFAULT
    sql = conn.execute("SELECT sql FROM sqlite_master WHERE name='import_files'").fetchone()[0]
    sql_quoted = sql.replace("DEFAULT 'NOT_BOOKED'", 'DEFAULT "NOT_BOOKED"')
    conn.execute("PRAGMA foreign_keys = OFF")
    conn.execute("DROP TABLE import_files")
    conn.execute(sql_quoted)
    conn.commit()
    conn.close()

    _set_revisions(db_file, "f6a7b8c9d0e1")

    engine = _engine(db_file)
    try:
        new_rev = migration_runner.upgrade_to_head(engine)
    finally:
        engine.dispose()

    assert new_rev == HEAD_REVISION
    assert _revisions(db_file) == [HEAD_REVISION]


def test_upgrade_from_31d07e809725_creates_refresh_tokens_and_retains_data(tmp_path, monkeypatch):
    """
    D3 Upgrade-Path Test:
    Verify upgrading an active database that was at revision 31d07e809725
    (which predates migration c1a2b3d4e5f6 and lacks the refresh_tokens table).

    Setup:
      - Build a database via Base.metadata.create_all (standard pattern in test_migration_runner.py)
      - Drop table refresh_tokens and its indexes
      - Seed basic application data (currencies and sample user/legacy data)
      - Stamp alembic_version to 31d07e809725
      - Set DATABASE_PATH to this temporary database

    Execution:
      - Execute SchemaUpgradeService.execute_safe_startup_upgrade

    Verifications:
      - Result status is 'upgraded_successfully'
      - Revision is updated to c1a2b3d4e5f6
      - Table refresh_tokens is created
      - All 7 indexes on refresh_tokens exist
      - A pre_migration_* backup is created with revision 31d07e809725 and intact integrity
      - Original seeded data is retained and uncorrupted
    """
    db_file = tmp_path / "sorour_logistics.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_file))

    # 1. Create schema and drop refresh_tokens to reflect 31d07e809725
    engine = _engine(db_file)
    try:
        Base.metadata.create_all(bind=engine)
        session = sessionmaker(bind=engine)()
        for code, name in (("EGP", "Egyptian Pound"), ("USD", "US Dollar"), ("EUR", "Euro")):
            session.add(Currency(currency_code=code, currency_name=name, currency_symbol=code))
        session.commit()
        session.close()
    finally:
        engine.dispose()

    conn = sqlite3.connect(db_file)
    conn.execute("DROP TABLE IF EXISTS refresh_tokens")
    conn.execute("CREATE TABLE legacy_user_data (id INTEGER PRIMARY KEY, username TEXT, payload TEXT)")
    conn.executemany("INSERT INTO legacy_user_data (username, payload) VALUES (?, ?)", [
        ("admin", "hash_admin_data_123"),
        ("operator", "hash_operator_data_456"),
    ])
    conn.commit()
    conn.close()

    _set_revisions(db_file, "31d07e809725")

    # Record counts before upgrade
    counts_before = _row_counts(db_file)
    assert counts_before["currencies"] == 3
    assert counts_before["legacy_user_data"] == 2
    assert "refresh_tokens" not in counts_before

    # 2. Execute safe startup upgrade
    res = _startup(db_file)

    # 3. Assertions
    assert res["status"] == "upgraded_successfully"
    assert res["migration"]["state"] == "behind"
    assert res["migration"]["action"] == "upgraded"
    assert res["migration"]["from_revision"] == "31d07e809725"
    head_rev = migration_runner.get_head_revision()
    assert res["migration"]["to_revision"] == head_rev

    # Verify revision in DB matches current Alembic head
    assert _revisions(db_file) == [head_rev]

    # Verify pre_migration backup exists and is valid
    backups = _pre_migration_files(db_file)
    assert len(backups) == 1
    assert backups[0].name == res["migration"]["backup_file"]
    assert backups[0].name.startswith(f"pre_migration_31d07e809725_to_{head_rev}_")
    assert db_safety.check_integrity(backups[0]) == "ok"
    assert _revisions(backups[0]) == ["31d07e809725"]
    assert _row_counts(backups[0]) == counts_before

    # Verify refresh_tokens table and indexes exist
    conn = sqlite3.connect(db_file)
    try:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert "refresh_tokens" in tables

        indices = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='index' AND tbl_name='refresh_tokens'")}
        expected_indices = {
            "ix_refresh_tokens_user_id",
            "ix_refresh_tokens_token_hash",
            "ix_refresh_tokens_family_id",
            "ix_refresh_tokens_expires_at",
            "ix_refresh_tokens_revoked_at",
            "ix_refresh_tokens_family_revoked",
            "ix_refresh_tokens_hash_expires",
        }
        assert expected_indices.issubset(indices)

        # Verify original seeded data is completely intact
        currencies = sorted(r[0] for r in conn.execute("SELECT currency_code FROM currencies"))
        assert currencies == ["EGP", "EUR", "USD"]
        users = conn.execute("SELECT username, payload FROM legacy_user_data ORDER BY id").fetchall()
        assert users == [("admin", "hash_admin_data_123"), ("operator", "hash_operator_data_456")]
    finally:
        conn.close()



@pytest.mark.parametrize("state", [DbState.BEHIND, DbState.UNSTAMPED])
def test_unsupported_dialect_cannot_upgrade_or_stamp_a_decoy(tmp_path, monkeypatch, state):
    from unittest.mock import Mock

    engine = Mock()
    engine.dialect.name = "postgresql"
    decoy = tmp_path / "decoy.db"
    decoy.write_bytes(b"unrelated")
    report = migration_runner.DbStateReport(state, PREVIOUS_HEAD if state == DbState.BEHIND else None, HEAD_REVISION)
    monkeypatch.setattr(migration_runner, "inspect_db_state", lambda _: report)
    blocked = Mock(side_effect=AssertionError("No migration allowed"))
    monkeypatch.setattr(migration_runner, "upgrade_to_head", blocked)
    monkeypatch.setattr(migration_runner, "stamp_head", blocked)
    result = SchemaUpgradeService.execute_safe_startup_upgrade(db_path=str(decoy), target_engine=engine)
    assert result["status"] == "maintenance_mode" and db_safety.is_maintenance_mode()
    assert "no verified backup provider" in result["error"]
    assert result["migration"]["action"] == "refused"
    blocked.assert_not_called()
    engine.connect.assert_not_called()
    assert _SpyMasterData.calls == 0 and decoy.read_bytes() == b"unrelated"
    assert not (tmp_path / "backups").exists()


def test_populated_memory_db_cannot_upgrade_without_backup(tmp_path):
    engine = create_engine("sqlite://")
    try:
        with engine.begin() as conn:
            conn.exec_driver_sql("CREATE TABLE existing_data(value TEXT)")
        result = SchemaUpgradeService.execute_safe_startup_upgrade(
            db_path=str(tmp_path / "decoy.db"), target_engine=engine
        )
        assert result["status"] == "maintenance_mode"
        assert "in-memory SQLite" in result["error"]
        assert not list(tmp_path.iterdir())
    finally:
        engine.dispose()


def test_receipt_write_error_prevents_upgrade(tmp_path, monkeypatch):
    path = tmp_path / "behind.db"
    _set_revisions(path, PREVIOUS_HEAD)
    before = _sha256(path)

    def fail_sync(_):
        raise OSError("could not persist receipt")

    monkeypatch.setattr(migration_runner.os, "fsync", fail_sync)
    result = _startup(path)
    assert result["status"] == "maintenance_mode"
    assert "could not persist receipt" in result["error"]
    assert _sha256(path) == before and _revisions(path) == [PREVIOUS_HEAD]
    assert _SpyMasterData.calls == 0


def test_at_head_missing_table_and_column_need_backup_even_on_same_version(tmp_path, monkeypatch):
    from sqlalchemy import Column, Integer, MetaData, Table

    path = tmp_path / "drift.db"
    _set_revisions(path, HEAD_REVISION)
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE existing(id INTEGER PRIMARY KEY)")
    conn.close()
    metadata = MetaData()
    Table("existing", metadata, Column("id", Integer, primary_key=True), Column("extra", Integer))
    Table("missing", metadata, Column("id", Integer, primary_key=True))
    monkeypatch.setattr(SchemaUpgradeService, "_read_last_seen_version", staticmethod(lambda *_: "9.9.9"))
    before = _sha256(path)
    monkeypatch.setattr(migration_runner, "sqlite_online_backup", lambda *_: None)
    engine = _engine(path)
    try:
        result = SchemaUpgradeService.execute_safe_startup_upgrade(
            db_path=str(path), target_engine=engine, metadata=metadata
        )
    finally:
        engine.dispose()
    assert result["status"] == "maintenance_mode" and "pre-migration backup failed" in result["error"]
    assert result["backup_created"] is None
    assert _sha256(path) == before and _SpyMasterData.calls == 0


def test_direct_online_alembic_stops_before_first_revision_if_backup_fails(tmp_path, monkeypatch):
    from alembic import command

    path = tmp_path / "standalone.db"
    _set_revisions(path, PREVIOUS_HEAD)
    before = _sha256(path)
    cfg = migration_runner.build_alembic_config()
    cfg.attributes["url"] = f"sqlite:///{path.as_posix()}"

    def refuse(*args):
        raise OSError("simulated backup failure")

    monkeypatch.setattr(migration_runner, "sqlite_online_backup", refuse)
    with pytest.raises(OSError, match="simulated backup failure"):
        command.upgrade(cfg, "head")
    assert _sha256(path) == before


def test_cli_upgrade_creates_verified_backup_before_ddl(tmp_path):
    path = tmp_path / "cli-behind.db"
    previous = migration_runner._script_directory().get_revision(HEAD_REVISION).down_revision
    _set_revisions(path, previous)
    env = dict(os.environ, DATABASE_PATH=str(path), DATABASE_URL=f"sqlite:///{path.as_posix()}")
    proc = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"], cwd=REPO_ROOT,
        env=env, capture_output=True, text=True, timeout=180,
    )
    backups = _pre_migration_files(path)
    assert len(backups) == 1, proc.stderr[-1000:]
    assert _revisions(backups[0]) == [previous]
    assert json.loads(backups[0].with_suffix(".db.json").read_text())["sha256"] == _sha256(backups[0])
    assert proc.returncode == 0, proc.stderr[-1000:]
    assert _revisions(path) == [HEAD_REVISION]
