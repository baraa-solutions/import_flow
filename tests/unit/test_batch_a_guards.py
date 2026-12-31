"""Unit tests for Batch A (#4, #6/OD-07, #7, #8, dead drift column)."""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import sqlite3
import subprocess
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import database.models  # noqa: F401
from database.database import Base
from modules.audit_logs.model import AuditLog
from modules.currencies.model import Currency, ExchangeRate
from modules.file_closure.file_closure_reopen_service import reopen_closed_file_service
from modules.financial_approval.budget_variance_service import get_budget_prefill_service
from modules.import_companies.model import ImportCompany
from modules.import_files.import_file_cost_service import get_landed_cost_summary_service
from modules.import_files.import_file_lifecycle_service import _extract_weight_and_value
from modules.import_files.model import ImportFile
from modules.users.model import User
from utils import db_safety

REPO_ROOT = Path(__file__).resolve().parents[2]
DRILL_BASE_DB = Path(r"F:\wt\tmp\gate-f1e1e40\uat_base_d9f1b3c5e7a9.db")


def _make_alembic_cfg(db_path: Path) -> Config:
    cfg = Config(str(REPO_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(REPO_ROOT / "alembic"))
    url = f"sqlite:///{db_path.as_posix()}"
    cfg.set_main_option("sqlalchemy.url", url)
    # alembic/env.py reads config.attributes["url"], NOT sqlalchemy.url from alembic.ini
    cfg.attributes["url"] = url
    return cfg


def _memory_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    return engine, SessionLocal()


def _insert_min_import_file(
    conn: sqlite3.Connection,
    *,
    code: str,
    acid: str | None,
    parent_id: int | None = None,
    is_active: int = 1,
) -> int:
    now = datetime.now(timezone.utc).isoformat()
    cur = conn.execute(
        """
        INSERT INTO import_files (
            import_file_code, company_name, supplier_name, shipment_mode,
            incoterm_code, priority, shipment_category, estimated_cost,
            estimated_cost_currency, current_module, current_stage, next_action,
            status, owner, is_active, created_at, created_by, updated_at, updated_by,
            is_customs_released, is_mock, is_simulated, version, po_linkage_enforced,
            is_partial_shipment, is_uninsured, deemed_insurance_rate,
            deemed_insurance_amount_egp, form4_classification_enforced,
            reopened_after_export, acid_number, parent_import_file_id
        ) VALUES (
            ?, 'Test Co', 'Test Sup', 'SEA_FCL',
            'FOB', 'High', 'New Purchase', 0,
            'USD', 'BP-001', 'Phase 1', 'Review',
            'Open', 'tester', ?, ?, 'tester', ?, 'tester',
            0, 0, 0, 1, 0,
            ?, 0, 0.005,
            0, 0,
            0, ?, ?
        )
        """,
        (code, is_active, now, now, 1 if parent_id else 0, acid, parent_id),
    )
    return int(cur.lastrowid)


# ----------------------------------------------------------------------------
# #4 Family-aware ACID DB guard & migration roundtrip
# ----------------------------------------------------------------------------

@pytest.mark.skipif(not DRILL_BASE_DB.exists(), reason="uat_base_d9f1b3c5e7a9.db snapshot unavailable")
def test_acid_db_guard_upgrade_constraints_downgrade_reupgrade(tmp_path: Path, monkeypatch):
    db_copy = tmp_path / "acid_guard.db"
    shutil.copy2(DRILL_BASE_DB, db_copy)
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_copy.as_posix()}")
    monkeypatch.setenv("DATABASE_PATH", str(db_copy))

    cfg = _make_alembic_cfg(db_copy)
    command.upgrade(cfg, "a8c4e2f1b9d3")

    conn = sqlite3.connect(str(db_copy))
    try:
        # 1. Duplicate waiting/placeholder values succeed
        for idx, placeholder in enumerate(("", "PENDING", "REQUESTED", "DRAFT", None, "PENDING", "draft")):
            _insert_min_import_file(conn, code=f"IMP-WAIT-{idx}", acid=placeholder)
        conn.commit()

        # 2. Active root with 19-digit ACID succeeds
        acid_a = "1234567890123456789"
        root_a = _insert_min_import_file(conn, code="IMP-ROOT-A", acid=acid_a)
        conn.commit()

        # 3. Duplicate active root with same ASCII ACID fails
        with pytest.raises(sqlite3.IntegrityError):
            _insert_min_import_file(conn, code="IMP-ROOT-A-DUP", acid=acid_a)

        # 4. Duplicate active root using Arabic-Indic digits, Persian digits, dashes, NBSP, or \v/\f fails
        for variant_idx, variant in enumerate((
            "١٢٣٤٥٦٧٨٩٠١٢٣٤٥٦٧٨٩",
            "۱۲۳۴۵۶۷۸۹۰۱۲۳۴۵۶۷۸۹",
            "12345-67890-12345-6789",
            "12345 67890—12345–6789",
            "12345\u00a067890\x0b12345\x0c6789",
        )):
            with pytest.raises(sqlite3.IntegrityError, match="ACID_NUMBER_CONFLICT"):
                _insert_min_import_file(conn, code=f"IMP-ROOT-VAR-{variant_idx}", acid=variant)

        # 5. Split-shipment child & grandchild sharing root_a's ACID succeed
        child_a = _insert_min_import_file(conn, code="IMP-CHILD-A", acid=acid_a, parent_id=root_a)
        _insert_min_import_file(conn, code="IMP-GRAND-A", acid=acid_a, parent_id=child_a)
        conn.commit()

        # 6. Soft-deleted row with same ACID does NOT block an unrelated active row
        _insert_min_import_file(conn, code="IMP-DEL-A", acid=acid_a, is_active=0)
        conn.commit()

        # 7. Unrelated root_b and its child CANNOT hijack root_a's ACID
        root_b = _insert_min_import_file(conn, code="IMP-ROOT-B", acid="9876543210987654321")
        conn.commit()
        with pytest.raises(sqlite3.IntegrityError, match="ACID_NUMBER_CONFLICT"):
            _insert_min_import_file(conn, code="IMP-CHILD-B-HIJACK", acid=acid_a, parent_id=root_b)

        # 8. UPDATE colliding across families fails (including Arabic-Indic variant)
        with pytest.raises(sqlite3.IntegrityError, match="ACID_NUMBER_CONFLICT"):
            conn.execute(
                "UPDATE import_files SET acid_number = ? WHERE import_file_id = ?",
                ("١٢٣٤٥-٦٧٨٩٠-١٢٣٤٥-٦٧٨٩", root_b),
            )

        # 9. Reactivating a soft-deleted conflicting row fails
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("UPDATE import_files SET is_active = 1 WHERE import_file_code = 'IMP-DEL-A'")

        # 10. Detaching child_a to become a root with root_a's ACID fails
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "UPDATE import_files SET parent_import_file_id = NULL WHERE import_file_id = ?",
                (child_a,),
            )

        # Verify column exists with default 0
        row = conn.execute(
            "SELECT reopened_after_export FROM import_files WHERE import_file_id = ?",
            (root_a,),
        ).fetchone()
        assert row[0] == 0
    finally:
        conn.close()

    # 11. Downgrade -> verify cleanup -> re-upgrade cleanly
    command.downgrade(cfg, "d9f1b3c5e7a9")
    conn = sqlite3.connect(str(db_copy))
    try:
        cols = [r[1] for r in conn.execute("PRAGMA table_info('import_files')").fetchall()]
        assert "reopened_after_export" not in cols
        trgs = [
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='trigger' AND tbl_name='import_files'"
            ).fetchall()
        ]
        assert "trg_import_files_acid_unique_ins" not in trgs
        assert "trg_import_files_acid_unique_upd" not in trgs
        idxs = [
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='index' AND tbl_name='import_files'"
            ).fetchall()
        ]
        assert "uq_import_files_root_acid" not in idxs
    finally:
        conn.close()

    command.upgrade(cfg, "a8c4e2f1b9d3")
    conn = sqlite3.connect(str(db_copy))
    try:
        cols = [r[1] for r in conn.execute("PRAGMA table_info('import_files')").fetchall()]
        assert "reopened_after_export" in cols
        trgs = [
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='trigger' AND tbl_name='import_files'"
            ).fetchall()
        ]
        assert "trg_import_files_acid_unique_ins" in trgs
        assert "trg_import_files_acid_unique_upd" in trgs
    finally:
        conn.close()


# ----------------------------------------------------------------------------
# #6 OD-07: reopened_after_export preserves dossier_exported_at/by
# ----------------------------------------------------------------------------

def test_reopen_after_export_preserves_export_metadata_and_sets_flag():
    engine, db = _memory_session()
    try:
        exported_at = datetime(2026, 12, 15, 10, 30, 0)
        actor = User(
            user_id=1,
            username="gm_reopen",
            full_name="GM",
            email="gm@test.local",
            hashed_password="hash",
            role="ADMIN",
            is_active=True,
        )
        imp_exported = ImportFile(
            import_file_id=1,
            import_file_code="IMP-OD07-EXP",
            company_name="Co",
            supplier_name="Sup",
            status="Closed",
            current_module="Phase 9",
            dossier_exported_at=exported_at,
            dossier_exported_by="exporter_user",
            reopened_after_export=False,
            is_active=True,
        )
        imp_unexported = ImportFile(
            import_file_id=2,
            import_file_code="IMP-OD07-NOEXP",
            company_name="Co",
            supplier_name="Sup",
            status="Closed",
            current_module="Phase 9",
            dossier_exported_at=None,
            dossier_exported_by=None,
            reopened_after_export=False,
            is_active=True,
        )
        db.add_all([actor, imp_exported, imp_unexported])
        db.commit()

        res_exp = reopen_closed_file_service(
            db, 1, justification="Missing final invoice adjustment", supervisor_actor=actor, trusted=True
        )
        db.refresh(imp_exported)
        assert imp_exported.dossier_exported_at == exported_at
        assert imp_exported.dossier_exported_by == "exporter_user"
        assert imp_exported.reopened_after_export is True
        assert res_exp["reopened_after_export"] is True

        audit = (
            db.query(AuditLog)
            .filter(AuditLog.entity_type == "ImportFile", AuditLog.entity_id == 1, AuditLog.action == "REOPEN")
            .one()
        )
        assert json.loads(audit.new_values)["reopened_after_export"] is True

        res_noexp = reopen_closed_file_service(
            db, 2, justification="Reopen before any export", supervisor_actor=actor, trusted=True
        )
        db.refresh(imp_unexported)
        assert imp_unexported.dossier_exported_at is None
        assert imp_unexported.dossier_exported_by is None
        assert imp_unexported.reopened_after_export is False
        assert res_noexp["reopened_after_export"] is False
    finally:
        db.close()
        engine.dispose()


# ----------------------------------------------------------------------------
# #7 Prepaid invoice (50k + 2k - 15k = 37k net) reports 52k in all 3 readers
# ----------------------------------------------------------------------------

def test_three_invoices_data_readers_report_52k_for_prepaid_invoice():
    prepaid_inv = {
        "invoice_no": "INV-PREPAID-1",
        "currency": "USD",
        "amount": 37000.0,
        "advance_deducted_amount": 15000.0,
        "amount_is_net_after_advance": True,
    }

    # Reader 2: _extract_weight_and_value (direct)
    _w, val = _extract_weight_and_value([], [prepaid_inv], estimated_cost=0.0)
    assert val == 52000.0

    # Mixed currencies must NOT silently sum without FX -> returns None (fail closed)
    _w2, mixed_val = _extract_weight_and_value(
        [],
        [
            {"invoice_no": "A", "currency": "USD", "amount": 1000.0},
            {"invoice_no": "B", "currency": "EUR", "amount": 500.0},
        ],
        estimated_cost=0.0,
    )
    assert mixed_val is None

    # Missing currency must NOT silently fold into {"USD"} -> returns None (fail closed)
    _w3, missing_curr_val = _extract_weight_and_value(
        [],
        [
            {"invoice_no": "A", "currency": "USD", "amount": 500.0},
            {"invoice_no": "B", "amount": 500.0},
        ],
        estimated_cost=0.0,
    )
    assert missing_curr_val is None

    engine, db = _memory_session()
    try:
        db.add(Currency(currency_id=1, currency_code="USD", currency_name="US Dollar", currency_symbol="$", is_active=True))
        db.add(Currency(currency_id=2, currency_code="EGP", currency_name="Egyptian Pound", currency_symbol="EGP", is_active=True))
        db.add(ExchangeRate(currency_id=1, commercial_rate=Decimal("50.0000"), customs_rate=Decimal("50.0000"), effective_date=date.today(), is_active=True))
        db.flush()

        imp = ImportFile(
            import_file_id=1,
            import_file_code="IMP-PREPAID-52K",
            company_name="Co",
            supplier_name="Sup",
            incoterm_code="FOB",
            invoices_data=[prepaid_inv],
            estimated_cost=Decimal("0"),
            estimated_cost_currency="USD",
            is_active=True,
        )
        imp_nocurr = ImportFile(
            import_file_id=2,
            import_file_code="IMP-NOCURR",
            company_name="Co",
            supplier_name="Sup",
            incoterm_code="FOB",
            invoices_data=[{"invoice_no": "INV-X", "amount": 1000.0}],
            estimated_cost=Decimal("0"),
            estimated_cost_currency="USD",
            is_active=True,
        )
        db.add_all([imp, imp_nocurr])
        db.commit()

        # Reader 1: get_landed_cost_summary_service
        summary = get_landed_cost_summary_service(db, 1)
        assert summary["invoice_totals_by_currency"] == {"USD": 52000.0}

        # Missing currency must NOT silently fall back to "USD"
        summary_nc = get_landed_cost_summary_service(db, 2)
        assert "USD" not in summary_nc["invoice_totals_by_currency"]
        assert summary_nc["invoice_totals_by_currency"] == {"UNKNOWN": 1000.0}

        # Reader 3: budget_variance_service.get_budget_prefill_service
        prefill = get_budget_prefill_service(db, 1)
        assert prefill.invoice_currency == "USD"
        assert prefill.total_invoice_amount == 52000.0
    finally:
        db.close()
        engine.dispose()


# ----------------------------------------------------------------------------
# #8 NTFS ACL helper + startup revocation preload
# ----------------------------------------------------------------------------

def test_harden_database_file_permissions_guards_and_mocked_icacls(tmp_path: Path, monkeypatch):
    db_file = tmp_path / "sorour_logistics.db"
    wal_file = tmp_path / "sorour_logistics.db-wal"
    db_file.write_bytes(b"db")
    wal_file.write_bytes(b"wal")

    # Inside pytest without force=True -> safe no-op
    assert db_safety.harden_database_file_permissions(db_file) is False

    # Non-Windows -> safe no-op even with force=True
    monkeypatch.setattr(os, "name", "posix")
    assert db_safety.harden_database_file_permissions(db_file, force=True) is False
    monkeypatch.setattr(os, "name", "nt")

    # Force=True on mocked Windows calls whoami + icacls on db and wal (not missing shm)
    calls = []

    def _fake_run(cmd, **kwargs):
        calls.append(cmd)
        if cmd[0] == "whoami":
            return MagicMock(stdout='"HOST\\alice","S-1-5-21-1000-2000-3000-1001"\n', returncode=0)
        return MagicMock(stdout="", returncode=0)

    monkeypatch.setattr(subprocess, "run", _fake_run)
    assert db_safety.harden_database_file_permissions(db_file, force=True) is True
    assert calls[0][0] == "whoami"
    icacls_targets = [c[1] for c in calls if c[0] == "icacls"]
    assert icacls_targets == [str(db_file), str(wal_file)]
    for c in calls:
        if c[0] == "icacls":
            assert "*S-1-5-21-1000-2000-3000-1001:(F)" in c
            assert "*S-1-5-18:(F)" in c
            assert "*S-1-5-32-544:(F)" in c


def test_lifespan_invokes_token_revocation_init_from_db(monkeypatch):
    import main as app_main
    from modules.auth import security as auth_security

    init_calls = []

    monkeypatch.setattr(app_main, "run_startup_database_upgrade", lambda: None)
    monkeypatch.setattr(db_safety, "harden_database_file_permissions", lambda _p: False)
    monkeypatch.setattr(
        auth_security.token_revocation_manager,
        "init_from_db",
        lambda db: init_calls.append(db),
    )

    async def _run():
        async with app_main.lifespan(app_main.app):
            pass

    asyncio.run(_run())
    assert len(init_calls) == 1
    assert init_calls[0] is not None


# ----------------------------------------------------------------------------
# Round 2 regressions: fail-closed ACID gate, TBD preflight, IntegrityError map
# ----------------------------------------------------------------------------

def test_mixed_and_unknown_currency_fail_closed_to_mandatory_acid():
    from modules.import_files.import_file_lifecycle_service import (
        detect_modality_from_fields,
        evaluate_acid_requirement,
    )

    _w, val_mixed = _extract_weight_and_value(
        [{"gross_weight_kg": 5.0}],
        [{"currency": "USD", "amount": 100.0}, {"currency": "EUR", "amount": 50.0}],
        estimated_cost=150.0,
    )
    assert val_mixed is None

    req, reason = evaluate_acid_requirement("Courier", "Express", 5.0, val_mixed)
    assert req == "MANDATORY"
    assert "unavailable" in reason.lower() or "mandatory" in reason.lower()

    modality = detect_modality_from_fields("Courier", "Express", "DHL", 5.0, val_mixed, req)
    assert modality == "COURIER_COMMERCIAL"


@pytest.mark.skipif(not DRILL_BASE_DB.exists(), reason="uat_base_d9f1b3c5e7a9.db snapshot unavailable")
def test_migration_preflight_blocks_duplicate_tbd_without_altering_schema(tmp_path: Path):
    db_copy = tmp_path / "tbd_dup.db"
    shutil.copy2(DRILL_BASE_DB, db_copy)

    conn = sqlite3.connect(str(db_copy))
    try:
        now = datetime.now(timezone.utc).isoformat()
        for code, val in (("IMP-TBD-1", "TBD"), ("IMP-TBD-2", "tbd")):
            conn.execute(
                """
                INSERT INTO import_files (
                    import_file_code, company_name, supplier_name, shipment_mode,
                    incoterm_code, priority, shipment_category, estimated_cost,
                    estimated_cost_currency, current_module, current_stage, next_action,
                    status, owner, is_active, created_at, created_by, updated_at, updated_by,
                    is_customs_released, is_mock, is_simulated, version, po_linkage_enforced,
                    is_partial_shipment, is_uninsured, deemed_insurance_rate,
                    deemed_insurance_amount_egp, form4_classification_enforced, acid_number
                ) VALUES (
                    ?, 'Test Co', 'Test Sup', 'SEA_FCL',
                    'FOB', 'High', 'New Purchase', 0,
                    'USD', 'BP-001', 'Phase 1', 'Review',
                    'Open', 'tester', 1, ?, 'tester', ?, 'tester',
                    0, 0, 0, 1, 0,
                    0, 0, 0.005,
                    0, 0, ?
                )
                """,
                (code, now, now, val),
            )
        conn.commit()
    finally:
        conn.close()

    cfg = _make_alembic_cfg(db_copy)
    with pytest.raises(RuntimeError, match="Duplicate active root ACID numbers block migration"):
        command.upgrade(cfg, "a8c4e2f1b9d3")

    # Preflight ran BEFORE add_column -> schema must remain untouched
    conn = sqlite3.connect(str(db_copy))
    try:
        cols = [r[1] for r in conn.execute("PRAGMA table_info('import_files')").fetchall()]
        assert "reopened_after_export" not in cols
    finally:
        conn.close()


def test_sqlite_unique_constraint_maps_to_409_doc_acid_conflict_masked(monkeypatch):
    from sqlalchemy.exc import IntegrityError
    from modules.common.errors import CodedHTTPException
    from modules.import_files import import_file_lifecycle_service as lsvc
    from modules.import_files.schemas import ImportFileCreate

    assert lsvc._is_acid_integrity_error(
        IntegrityError("INSERT", {"acid_number": "123"}, Exception("UNIQUE constraint failed: import_files.acid_number"))
    )
    assert lsvc._is_acid_integrity_error(
        IntegrityError("INSERT", {}, Exception("ACID_NUMBER_CONFLICT"))
    )
    assert lsvc._is_acid_integrity_error(
        IntegrityError("INSERT", {}, Exception("uq_import_files_root_acid"))
    )
    assert not lsvc._is_acid_integrity_error(
        IntegrityError("INSERT", {}, Exception("UNIQUE constraint failed: import_files.custom_file_number"))
    )

    engine, db = _memory_session()
    try:
        raw_acid = "1234567890123456789"

        def _boom(_db, _data):
            raise IntegrityError(
                "INSERT INTO import_files ...",
                {"acid_number": raw_acid},
                Exception("UNIQUE constraint failed: import_files.acid_number"),
            )

        monkeypatch.setattr(lsvc.repo, "create_import_file", _boom)
        payload = ImportFileCreate(
            company_name="Co",
            supplier_name="Sup",
            acid_number=raw_acid,
        )
        with pytest.raises(CodedHTTPException) as exc:
            lsvc.create_import_file_service(db, payload, current_user="tester")
        assert exc.value.status_code == 409
        assert exc.value.code == "DOC_ACID_CONFLICT"
        assert "1234***6789" in str(exc.value.detail)
        assert raw_acid not in str(exc.value.detail)
    finally:
        db.close()
        engine.dispose()


# ----------------------------------------------------------------------------
# Dead drift column removed from ImportCompany model
# ----------------------------------------------------------------------------

def test_import_company_dead_drift_column_removed():
    assert "foreign_exporter_registration_type" not in ImportCompany.__table__.columns
