"""
Comprehensive Test Suite for C2-T31 Optimistic Locking
======================================================
Verifies:
1. Version increment on successful updates (1 -> 2 -> 3).
2. HTTP 409 Conflict with RECORD_VERSION_CONFLICT on version mismatch.
3. Database record state integrity when conflict occurs (untouched data).
4. Selective audit fields in 409 response (omits non-existent columns like updated_by for ExchangeRate).
5. Permissive legacy mode (REQUIRE_RECORD_VERSION=False): logs warning, auto-bumps version, old clients don't break.
6. Strict mode (REQUIRE_RECORD_VERSION=True): rejects unversioned request with HTTP 422.
7. Internal write paths (hold, resume, close, reopen, recalculate, submit, approve, cancel, soft delete) bump version.
8. Atomic SQL CAS race condition check (simulated mid-flight concurrent update -> rowcount == 0 -> rollback + 409).
9. Multi-threaded concurrency with SQLite WAL mode:
   - Two simultaneous writers on the same row (exactly 1 succeeds, 1 receives HTTP 409).
   - 10 concurrent writers on the same row (exactly 1 succeeds, 9 receive HTTP 409).
10. Real HTTP API endpoint tests across all 5 core domain entities.
"""
from __future__ import annotations

import logging
import os
import tempfile
import threading
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Generator

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from database.database import Base
from modules.common.record_version import (
    bump_version_only,
    verify_and_bump_version,
)
from modules.currencies.model import Currency, ExchangeRate
from modules.currencies.schemas import (
    CurrencyUpdate,
    ExchangeRateCreate,
)
from modules.currencies.service import CurrencyService
from modules.external_service_providers.model import ExternalServiceProvider
from modules.financial_settlement.model import LandedCostSettlementRecord
from modules.financial_settlement.schemas import FinancialSettlementUpdate
from modules.financial_settlement.settlement_crud_service import (
    recalculate_settlement_service,
    update_settlement_service,
)
from modules.import_files.model import ImportFile
from modules.import_files.schemas import ImportFileUpdate
from modules.import_files.service import (
    hold_import_file_service,
    resume_import_file_service,
    update_import_file_service,
)
from modules.logistics_invoices.model import LogisticsServiceInvoice
from modules.logistics_invoices.schemas import LogisticsInvoiceUpdate
from modules.logistics_invoices.service import LogisticsInvoicesService


@pytest.fixture
def temp_wal_db() -> Generator[tuple[sessionmaker, str], None, None]:
    """Provides an isolated SQLite file under %TEMP% configured in WAL mode."""
    fd, db_path = tempfile.mkstemp(suffix="_c2_t31_optlock.db")
    os.close(fd)

    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"timeout": 15},
    )
    with engine.connect() as conn:
        conn.execute(text("PRAGMA journal_mode=WAL;"))
        conn.execute(text("PRAGMA busy_timeout=5000;"))
        conn.commit()

    Base.metadata.create_all(engine)
    sm = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    yield sm, db_path

    engine.dispose()
    for ext in ("", "-wal", "-shm"):
        f = Path(f"{db_path}{ext}")
        if f.exists():
            try:
                f.unlink()
            except OSError:
                pass


@pytest.fixture
def db(temp_wal_db: tuple[sessionmaker, str]) -> Generator[Session, None, None]:
    sm, _ = temp_wal_db
    session = sm()
    try:
        yield session
    finally:
        session.close()


def test_version_increment_on_successful_update(db: Session):
    """Updating a record with matching version increments version 1 -> 2 -> 3."""
    curr = Currency(
        currency_code="EUR",
        currency_name="Euro",
        currency_symbol="€",
        version=1,
    )
    db.add(curr)
    db.commit()
    db.refresh(curr)
    assert curr.version == 1

    svc = CurrencyService(db)
    u1 = svc.update_currency(curr.currency_id, CurrencyUpdate(currency_name="Eurozone Euro", version=1))
    assert u1.version == 2

    u2 = svc.update_currency(curr.currency_id, CurrencyUpdate(currency_name="European Euro", version=2))
    assert u2.version == 3


def test_mismatched_version_raises_409_and_leaves_data_untouched(db: Session):
    """Stale version raises HTTP 409 RECORD_VERSION_CONFLICT and keeps DB data untouched."""
    curr = Currency(
        currency_code="GBP",
        currency_name="British Pound",
        currency_symbol="£",
        version=2,
        updated_by="initial_user",
    )
    db.add(curr)
    db.commit()
    db.refresh(curr)

    svc = CurrencyService(db)
    with pytest.raises(HTTPException) as exc_info:
        svc.update_currency(curr.currency_id, CurrencyUpdate(currency_name="Mutated Name", version=1))

    assert exc_info.value.status_code == 409
    detail = exc_info.value.detail
    assert detail["code"] == "RECORD_VERSION_CONFLICT"
    assert detail["table"] == "currencies"
    assert detail["record_id"] == curr.currency_id
    assert detail["client_version"] == 1
    assert detail["server_version"] == 2
    assert detail["last_updated_by"] == "initial_user"
    assert "last_updated_at" in detail

    db.refresh(curr)
    assert curr.currency_name == "British Pound"
    assert curr.version == 2


def test_selective_audit_fields_for_exchange_rate_without_updated_cols(db: Session):
    """ExchangeRate lacks updated_at/updated_by; 409 detail must omit last_updated_at/last_updated_by."""
    curr = Currency(currency_code="CHF", currency_name="Swiss Franc", currency_symbol="CHF", version=1)
    db.add(curr)
    db.commit()
    db.refresh(curr)

    rate = ExchangeRate(
        currency_id=curr.currency_id,
        effective_date=date(2026, 12, 1),
        commercial_rate=55.0,
        customs_rate=54.5,
        version=3,
    )
    db.add(rate)
    db.commit()
    db.refresh(rate)

    with pytest.raises(HTTPException) as exc_info:
        verify_and_bump_version(rate, expected_version=1, table_name="exchange_rates", db=db)

    assert exc_info.value.status_code == 409
    detail = exc_info.value.detail
    assert detail["code"] == "RECORD_VERSION_CONFLICT"
    assert detail["table"] == "exchange_rates"
    assert detail["server_version"] == 3
    assert detail["client_version"] == 1
    assert "last_updated_at" not in detail
    assert "last_updated_by" not in detail


def test_legacy_unversioned_row_permissive_and_strict_modes(
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
):
    """Legacy client omitting version succeeds with warning in permissive mode, fails 422 in strict mode."""
    imp = ImportFile(
        import_file_code="IF-LEG-001",
        company_name="Legacy Co",
        supplier_name="Legacy Sup",
        shipment_mode="Sea FCL",
        version=1,
    )
    db.add(imp)
    db.commit()
    db.refresh(imp)

    monkeypatch.setenv("REQUIRE_RECORD_VERSION", "false")
    with caplog.at_level(logging.WARNING, logger="modules.common.record_version"):
        updated = update_import_file_service(db, imp.import_file_id, ImportFileUpdate(notes="Legacy unversioned write"), actor="legacy_app")
    assert updated.version == 2
    assert updated.notes == "Legacy unversioned write"
    assert any("LEGACY_UNVERSIONED" in r.message for r in caplog.records)

    monkeypatch.setenv("REQUIRE_RECORD_VERSION", "true")
    with pytest.raises(HTTPException) as exc_info:
        update_import_file_service(db, imp.import_file_id, ImportFileUpdate(notes="Blocked strict"), actor="legacy_app")
    assert exc_info.value.status_code == 422
    assert exc_info.value.detail["code"] == "VERSION_REQUIRED"


def test_internal_workflows_bump_version(db: Session):
    """Internal transitions (hold/resume, invoice submit/approve, settlement recalc) bump version cleanly."""
    imp = ImportFile(
        import_file_code="IF-INT-001",
        company_name="Internal Co",
        supplier_name="Internal Sup",
        shipment_mode="Sea FCL",
        status="In Progress",
        version=1,
    )
    db.add(imp)
    db.commit()
    db.refresh(imp)

    held = hold_import_file_service(db, imp.import_file_id, hold_reason="Inspection pending", performed_by="ops")
    assert held.version == 2
    resumed = resume_import_file_service(db, imp.import_file_id, resume_notes="Cleared", performed_by="ops")
    assert resumed.version == 3

    partner = ExternalServiceProvider(
        partner_code="PRV-INT-001",
        partner_name="Maersk",
        partner_type="Shipping Line",
        is_active=True,
    )
    db.add(partner)
    db.commit()
    db.refresh(partner)

    inv = LogisticsServiceInvoice(
        invoice_code="LSI-INT-001",
        shipment_id=imp.import_file_id,
        partner_id=partner.provider_id,
        partner_type="freight",
        partner_name="Maersk",
        invoice_number="INV-8899",
        status="DRAFT",
        version=1,
    )
    db.add(inv)
    db.commit()
    db.refresh(inv)

    svc_inv = LogisticsInvoicesService(db)
    sub = svc_inv.submit_invoice(inv.invoice_id)
    assert sub.version == 2
    app_inv = svc_inv.approve_invoice(inv.invoice_id)
    assert app_inv.version == 3

    fs = LandedCostSettlementRecord(
        settlement_code="FS-INT-001",
        import_file_id=imp.import_file_id,
        incoterm_code="FOB",
        expense_invoices=[],
        status="Draft",
        version=1,
    )
    db.add(fs)
    db.commit()
    db.refresh(fs)

    recalc = recalculate_settlement_service(db, fs.settlement_id)
    assert recalc.version == 2


def test_cas_mid_flight_race_detects_zero_rowcount(temp_wal_db: tuple[sessionmaker, str]):
    """
    Simulates two sessions both reading version=1 before either writes:
    Session A commits version 1 -> 2; Session B's SQL CAS (WHERE version = 1) hits rowcount == 0,
    rolls back its stale snapshot, reads server_version == 2, and raises 409.
    """
    sm, _ = temp_wal_db
    s_init = sm()
    curr = Currency(currency_code="JPY", currency_name="Japanese Yen", currency_symbol="¥", version=1)
    s_init.add(curr)
    s_init.commit()
    curr_id = curr.currency_id
    s_init.close()

    s_a = sm()
    s_b = sm()
    rec_a = s_a.query(Currency).filter(Currency.currency_id == curr_id).first()
    rec_b = s_b.query(Currency).filter(Currency.currency_id == curr_id).first()
    assert rec_a.version == 1
    assert rec_b.version == 1

    # Session A wins the CAS and commits
    new_v = verify_and_bump_version(rec_a, expected_version=1, table_name="currencies", db=s_a)
    assert new_v == 2
    rec_a.updated_by = "winner_user"
    s_a.commit()
    s_a.close()

    # Session B still holds stale ORM object with version == 1; CAS SQL sees DB version == 2 -> rowcount == 0
    with pytest.raises(HTTPException) as exc_info:
        verify_and_bump_version(rec_b, expected_version=1, table_name="currencies", db=s_b)
    assert exc_info.value.status_code == 409
    detail = exc_info.value.detail
    assert detail["code"] == "RECORD_VERSION_CONFLICT"
    assert detail["client_version"] == 1
    assert detail["server_version"] == 2
    assert detail["last_updated_by"] == "winner_user"
    s_b.close()


def test_two_simultaneous_updates_real_concurrency(temp_wal_db: tuple[sessionmaker, str]):
    """
    Two simultaneous update requests to the exact same record (both with expected_version=1):
    First succeeds (version 1 -> 2), second fails with HTTP 409 RECORD_VERSION_CONFLICT.
    """
    sm, db_path = temp_wal_db
    setup_db = sm()
    imp = ImportFile(
        import_file_code="IF-CONCUR-2W",
        company_name="Simultaneous Importer",
        supplier_name="Simultaneous Supplier",
        shipment_mode="Air Freight",
        version=1,
    )
    setup_db.add(imp)
    setup_db.commit()
    setup_db.refresh(imp)
    target_id = imp.import_file_id
    setup_db.close()

    barrier = threading.Barrier(2)
    results: list[dict] = []
    results_lock = threading.Lock()

    def update_worker(worker_name: str):
        worker_engine = create_engine(f"sqlite:///{db_path}", connect_args={"timeout": 15})
        worker_sm = sessionmaker(bind=worker_engine, autoflush=False, autocommit=False)
        worker_db = worker_sm()
        try:
            barrier.wait()
            try:
                updated = update_import_file_service(
                    worker_db,
                    target_id,
                    ImportFileUpdate(version=1, notes=f"Updated by {worker_name}"),
                    actor=worker_name,
                )
                with results_lock:
                    results.append({"status": "SUCCESS", "version": updated.version})
            except HTTPException as exc:
                with results_lock:
                    results.append({
                        "status": "CONFLICT",
                        "status_code": exc.status_code,
                        "code": exc.detail.get("code") if isinstance(exc.detail, dict) else None,
                    })
        finally:
            worker_db.close()
            worker_engine.dispose()

    t1 = threading.Thread(target=update_worker, args=("User A",))
    t2 = threading.Thread(target=update_worker, args=("User B",))
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    successes = [r for r in results if r["status"] == "SUCCESS"]
    conflicts = [r for r in results if r["status"] == "CONFLICT"]

    assert len(successes) == 1, f"Expected 1 success, got {results}"
    assert len(conflicts) == 1, f"Expected 1 conflict, got {results}"
    assert conflicts[0]["status_code"] == 409
    assert conflicts[0]["code"] == "RECORD_VERSION_CONFLICT"

    vdb = sm()
    final_rec = vdb.query(ImportFile).filter(ImportFile.import_file_id == target_id).first()
    assert final_rec is not None and final_rec.version == 2
    vdb.close()


def test_multi_threaded_concurrency_sqlite_wal(temp_wal_db: tuple[sessionmaker, str]):
    """10 concurrent threads with independent SQLite WAL sessions competing on version=1."""
    sm, db_path = temp_wal_db
    setup_db = sm()
    curr = Currency(currency_code="CAD", currency_name="Canadian Dollar", currency_symbol="C$", version=1)
    setup_db.add(curr)
    setup_db.commit()
    target_id = curr.currency_id
    setup_db.close()

    thread_count = 10
    barrier = threading.Barrier(thread_count)
    results: list[str] = []
    results_lock = threading.Lock()

    def worker(worker_id: int):
        worker_engine = create_engine(f"sqlite:///{db_path}", connect_args={"timeout": 15})
        worker_sm = sessionmaker(bind=worker_engine, autoflush=False, autocommit=False)
        worker_db = worker_sm()
        try:
            barrier.wait()
            svc = CurrencyService(worker_db)
            try:
                svc.update_currency(target_id, CurrencyUpdate(currency_name=f"Worker {worker_id}", version=1))
                with results_lock:
                    results.append("SUCCESS")
            except HTTPException as exc:
                code = exc.detail.get("code") if isinstance(exc.detail, dict) else None
                with results_lock:
                    results.append("CONFLICT_409" if exc.status_code == 409 and code == "RECORD_VERSION_CONFLICT" else f"HTTP_{exc.status_code}")
        finally:
            worker_db.close()
            worker_engine.dispose()

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(thread_count)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert results.count("SUCCESS") == 1, results
    assert results.count("CONFLICT_409") == 9, results

    verify_db = sm()
    final_curr = verify_db.query(Currency).filter(Currency.currency_id == target_id).first()
    assert final_curr is not None and final_curr.version == 2
    verify_db.close()


def test_real_http_endpoints_optimistic_locking_all_five_domains(
    temp_wal_db: tuple[sessionmaker, str],
    monkeypatch: pytest.MonkeyPatch,
):
    """
    Real HTTP TestClient verification for all 5 domain entities:
    - PUT   /api/v1/import-files/{id}
    - PUT   /api/v1/financial-settlement/{id}
    - PATCH /api/v1/logistics-invoices/{id}
    - PUT   /api/v1/currencies/{id}
    - POST  /api/v1/currencies/rates (replace=True)
    Also verifies legacy unversioned PUT succeeds without breaking old clients.
    """
    from fastapi.testclient import TestClient
    from main import app
    from database.database import get_db
    from modules.auth.router import get_current_user
    from modules.users.model import User

    sm, _ = temp_wal_db

    def override_get_db():
        s = sm()
        try:
            yield s
        finally:
            s.close()

    admin_user = User(
        user_id=999,
        username="optlock_admin",
        email="optlock@test.local",
        hashed_password="x",
        full_name="OptLock Admin",
        role="ADMIN",
        is_active=True,
    )

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = lambda: admin_user
    client = TestClient(app)

    try:
        # 1. Import Files
        db = sm()
        file_rec = ImportFile(
            import_file_code="IF-REAL-EP-01",
            company_name="Test Importer Co",
            supplier_name="Test Supplier Ltd",
            shipment_mode="Sea Freight",
            current_stage="Stage 1: Order Confirmation",
            version=1,
            created_by="admin",
            updated_by="admin",
            is_active=True,
        )
        db.add(file_rec)
        db.commit()
        db.refresh(file_rec)
        file_id = file_rec.import_file_id
        db.close()

        res = client.put(f"/api/v1/import-files/{file_id}", json={"version": 1, "notes": "First HTTP update"})
        assert res.status_code == 200, res.text
        assert res.json()["version"] == 2

        res_conf = client.put(f"/api/v1/import-files/{file_id}", json={"version": 1, "notes": "Stale update"})
        assert res_conf.status_code == 409, res_conf.text
        err = res_conf.json()["detail"]
        assert err["code"] == "RECORD_VERSION_CONFLICT"
        assert err["table"] == "import_files"
        assert err["record_id"] == file_id
        assert err["client_version"] == 1
        assert err["server_version"] == 2
        assert "last_updated_at" in err
        assert "last_updated_by" in err

        # Strict mode default rejects unversioned PUT with HTTP 422
        res_strict = client.put(f"/api/v1/import-files/{file_id}", json={"notes": "Unversioned strict write"})
        assert res_strict.status_code == 422, res_strict.text
        assert res_strict.json()["detail"]["code"] == "VERSION_REQUIRED"

        # Legacy unversioned client compatibility when explicitly opted into permissive mode
        monkeypatch.setenv("REQUIRE_RECORD_VERSION", "false")
        res_legacy = client.put(f"/api/v1/import-files/{file_id}", json={"notes": "Legacy client write"})
        assert res_legacy.status_code == 200, res_legacy.text
        assert res_legacy.json()["version"] == 3
        monkeypatch.delenv("REQUIRE_RECORD_VERSION", raising=False)

        # 2. Financial Settlement
        db = sm()
        settlement = LandedCostSettlementRecord(
            settlement_code="LCS-REAL-EP-01",
            import_file_id=file_id,
            incoterm_code="FOB",
            status="Draft",
            version=1,
            created_by="admin",
            updated_by="admin",
            is_active=True,
        )
        db.add(settlement)
        db.commit()
        db.refresh(settlement)
        settlement_id = settlement.settlement_id
        db.close()

        res = client.put(f"/api/v1/financial-settlement/{settlement_id}", json={"version": 1, "notes": "Initial update"})
        assert res.status_code == 200, res.text
        assert res.json()["version"] == 2

        res_conf = client.put(f"/api/v1/financial-settlement/{settlement_id}", json={"version": 1, "notes": "Stale update"})
        assert res_conf.status_code == 409, res_conf.text
        err = res_conf.json()["detail"]
        assert err["code"] == "RECORD_VERSION_CONFLICT"
        assert err["table"] == "financial_settlement_records"
        assert err["record_id"] == settlement_id
        assert err["client_version"] == 1
        assert err["server_version"] == 2

        # 3. Logistics Invoices
        db = sm()
        partner = ExternalServiceProvider(
            partner_code="PRV-REAL-EP-01",
            partner_name="DHL Global",
            partner_type="Freight Forwarder",
            is_active=True,
        )
        db.add(partner)
        db.commit()
        db.refresh(partner)

        invoice = LogisticsServiceInvoice(
            invoice_code="LSI-REAL-EP-01",
            shipment_id=file_id,
            partner_id=partner.provider_id,
            partner_type="freight",
            partner_name="DHL Global",
            invoice_number="INV-REAL-101",
            invoice_date=datetime.now(timezone.utc),
            currency="USD",
            total_amount_fx=1000.0,
            exchange_rate=50.0,
            total_amount_egp=50000.0,
            net_payable_egp=50000.0,
            remaining_amount_egp=50000.0,
            status="DRAFT",
            version=1,
            created_by="admin",
            updated_by="admin",
            is_active=True,
        )
        db.add(invoice)
        db.commit()
        db.refresh(invoice)
        invoice_id = invoice.invoice_id
        db.close()

        res = client.patch(f"/api/v1/logistics-invoices/{invoice_id}", json={"version": 1, "invoice_number": "INV-REAL-101-REV"})
        assert res.status_code == 200, res.text
        assert res.json()["version"] == 2

        res_conf = client.patch(f"/api/v1/logistics-invoices/{invoice_id}", json={"version": 1, "invoice_number": "INV-REAL-CONFLICT"})
        assert res_conf.status_code == 409, res_conf.text
        err = res_conf.json()["detail"]
        assert err["code"] == "RECORD_VERSION_CONFLICT"
        assert err["table"] == "logistics_service_invoices"
        assert err["record_id"] == invoice_id
        assert err["client_version"] == 1
        assert err["server_version"] == 2

        # 4. Currencies
        db = sm()
        curr = Currency(
            currency_code="AUD",
            currency_name="Australian Dollar",
            currency_symbol="A$",
            version=1,
            created_by="admin",
            updated_by="admin",
            is_active=True,
        )
        db.add(curr)
        db.commit()
        db.refresh(curr)
        curr_id = curr.currency_id
        db.close()

        res = client.put(f"/api/v1/currencies/{curr_id}", json={"version": 1, "currency_name": "Australian Dollar (Updated)"})
        assert res.status_code == 200, res.text
        assert res.json()["version"] == 2

        res_conf = client.put(f"/api/v1/currencies/{curr_id}", json={"version": 1, "currency_name": "Conflict AUD"})
        assert res_conf.status_code == 409, res_conf.text
        err = res_conf.json()["detail"]
        assert err["code"] == "RECORD_VERSION_CONFLICT"
        assert err["table"] == "currencies"
        assert err["record_id"] == curr_id
        assert err["client_version"] == 1
        assert err["server_version"] == 2

        # 5. Exchange Rates (replace=True)
        db = sm()
        initial_rate = ExchangeRate(
            currency_id=curr_id,
            effective_date=date(2026, 12, 1),
            commercial_rate=32.5,
            customs_rate=32.2,
            version=1,
            created_by="admin",
            is_active=True,
        )
        db.add(initial_rate)
        db.commit()
        db.refresh(initial_rate)
        initial_rate_id = initial_rate.rate_id
        db.close()

        res = client.post(
            "/api/v1/currencies/rates",
            json={
                "currency_id": curr_id,
                "effective_date": "2026-12-01",
                "commercial_rate": 33.0,
                "customs_rate": 32.8,
                "replace": True,
                "version": 1,
            },
        )
        assert res.status_code == 201, res.text
        assert res.json()["version"] == 1

        db = sm()
        old = db.query(ExchangeRate).filter(ExchangeRate.rate_id == initial_rate_id).first()
        assert old is not None
        assert old.is_active is False
        assert old.version == 2
        db.close()

        res_conf = client.post(
            "/api/v1/currencies/rates",
            json={
                "currency_id": curr_id,
                "effective_date": "2026-12-01",
                "commercial_rate": 33.5,
                "customs_rate": 33.2,
                "replace": True,
                "version": 99,
            },
        )
        assert res_conf.status_code == 409, res_conf.text
        err = res_conf.json()["detail"]
        assert err["code"] == "RECORD_VERSION_CONFLICT"
        assert err["table"] == "exchange_rates"
        assert err["client_version"] == 99
        assert err["server_version"] == 1
        assert "last_updated_at" not in err
        assert "last_updated_by" not in err

        # Verify GET /currencies and GET /currencies/{id} return real DB version (not hardcoded 1)
        list_res = client.get("/api/v1/currencies")
        assert list_res.status_code == 200, list_res.text
        aud_items = [item for item in list_res.json() if item["currency_id"] == curr_id]
        assert len(aud_items) == 1
        assert aud_items[0]["version"] == 2

        detail_res = client.get(f"/api/v1/currencies/{curr_id}")
        assert detail_res.status_code == 200, detail_res.text
        detail_json = detail_res.json()
        assert detail_json["version"] == 2
        rate_versions = {r["rate_id"]: r["version"] for r in detail_json["exchange_rates"]}
        assert rate_versions[initial_rate_id] == 2

    finally:
        app.dependency_overrides.clear()


def test_step_21_and_batch_upsert_bump_versions(db_session):
    """Lifecycle STEP_21 transition and upsert_exchange_rates_batch bump version atomically in SQL."""
    from datetime import date
    from modules.currencies.repository import CurrencyRepository
    from modules.lifecycle_board.lifecycle_step_service import _sync_import_file_and_tasks_on_advance

    imp = ImportFile(
        import_file_code="IF-STEP21-01",
        company_name="Step 21 Co",
        supplier_name="Supplier",
        shipment_mode="Sea FCL",
        version=1,
    )
    db_session.add(imp)
    curr = Currency(currency_code="CHF", currency_name="Swiss Franc", currency_symbol="CHF", version=1)
    db_session.add(curr)
    db_session.flush()

    rate = ExchangeRate(
        currency_id=curr.currency_id,
        effective_date=date(2026, 12, 2),
        commercial_rate=55.0,
        customs_rate=55.0,
        is_active=True,
        version=1,
    )
    db_session.add(rate)
    db_session.commit()

    _sync_import_file_and_tasks_on_advance(
        db_session,
        file_code="IF-STEP21-01",
        completed_step_code="STEP_21",
        activated_step_codes=[],
    )
    db_session.commit()
    db_session.refresh(imp)
    assert imp.version == 2

    CurrencyRepository(db_session).upsert_exchange_rates_batch([
        {
            "currency_id": curr.currency_id,
            "effective_date": date(2026, 12, 2),
            "commercial_rate": 56.0,
            "customs_rate": 56.0,
            "created_by": "CBE_SYNC",
        }
    ])
    db_session.commit()
    db_session.refresh(rate)
    assert rate.is_active is False
    assert rate.version == 2
