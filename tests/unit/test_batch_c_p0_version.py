"""Batch C — P0 `version` column & optimistic CAS HTTP 409 regression suite.

Covers all 9 Batch C P0 tables:
1. customs_clearance_records
2. clearance_expense_invoices
3. customs_declaration_adjustments
4. acid_registration_sessions
5. banking_document_sessions
6. customs_declaration_drafts
7. bank_form4_records
8. clearance_advance_payments
9. file_closure_records
"""
from __future__ import annotations

import os
import sqlite3
import tempfile
import threading
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Generator

import pytest
from alembic import command
from alembic.config import Config
from fastapi import HTTPException
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import Session, sessionmaker

import database.models  # noqa: F401
from database.database import Base
from modules.bank_form4.model import BankForm4Record
from modules.bank_form4.schemas import BankForm4Update, DelayCostCalculation
from modules.bank_form4.service import BankForm4Service
from modules.customs_clearance import adjustment_service
from modules.customs_clearance.model import (
    ClearanceExpenseInvoice,
    CustomsClearanceRecord,
    CustomsDeclarationAdjustment,
)
from modules.customs_clearance.schemas import (
    CustomsClearanceUpdate,
    CustomsDeclarationAdjustmentCreate,
)
from modules.customs_clearance.service import (
    delete_clearance_invoice_service,
    delete_customs_clearance_service,
    lock_declaration_service,
    update_customs_clearance_service,
)
from modules.external_service_providers.model import ExternalServiceProvider
from modules.file_closure.file_closure_reopen_service import reopen_closure_record_service
from modules.file_closure.file_closure_workflow_service import (
    soft_delete_closure_service,
    update_closure_service,
)
from modules.file_closure.model import ImportFileClosureRecord
from modules.file_closure.schemas import FileClosureUpdate
from modules.import_documentation.acid_session_service import (
    soft_delete_acid_session_service,
    update_acid_session_service,
)
from modules.import_documentation.banking_document_service import (
    delete_banking_document_service,
    update_banking_document_service,
)
from modules.import_documentation.model import (
    AcidRegistrationSession,
    BankingDocumentSession,
    CustomsDeclarationDraft,
)
from modules.import_documentation.schemas import (
    AcidRegistrationUpdate,
    BankingDocumentUpdate,
)
from modules.import_files.model import ImportFile
from modules.logistics_invoices.model import (
    ClearanceAdvancePayment,
    LogisticsServiceInvoice,
)
from modules.logistics_invoices.schemas import ClearanceAdvanceSettlementCreate
from modules.logistics_invoices.service import LogisticsInvoicesService
from modules.users.model import Role, User

BATCH_C_TABLES = (
    "customs_clearance_records",
    "clearance_expense_invoices",
    "customs_declaration_adjustments",
    "acid_registration_sessions",
    "banking_document_sessions",
    "customs_declaration_drafts",
    "bank_form4_records",
    "clearance_advance_payments",
    "file_closure_records",
)


@pytest.fixture
def wal_sm() -> Generator[tuple[sessionmaker, str], None, None]:
    fd, db_path = tempfile.mkstemp(suffix="_batch_c_p0_version.db")
    os.close(fd)
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"timeout": 15})
    with engine.connect() as conn:
        conn.execute(text("PRAGMA journal_mode=WAL;"))
        conn.execute(text("PRAGMA busy_timeout=5000;"))
        conn.commit()
    Base.metadata.create_all(engine)
    sm = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    try:
        yield sm, db_path
    finally:
        engine.dispose()
        for ext in ("", "-wal", "-shm"):
            p = Path(f"{db_path}{ext}")
            if p.exists():
                try:
                    p.unlink()
                except OSError:
                    pass


@pytest.fixture
def db(wal_sm: tuple[sessionmaker, str]) -> Generator[Session, None, None]:
    sm, _ = wal_sm
    session = sm()
    try:
        yield session
    finally:
        session.close()


def _seed_import_file(db: Session, code: str = "IMP-BC-001") -> ImportFile:
    imp = ImportFile(
        import_file_code=code,
        company_name="Sorour Import Co",
        supplier_name="Global Exporter",
        shipment_mode="Sea FCL",
        incoterm_code="FOB",
        status="In Progress",
        is_active=True,
        version=1,
    )
    db.add(imp)
    db.flush()
    return imp


def _seed_provider(db: Session, code: str = "BRK-BC-001", ptype: str = "Customs Broker") -> ExternalServiceProvider:
    p = ExternalServiceProvider(
        partner_code=code,
        partner_name=f"Partner {code}",
        partner_type=ptype,
        is_active=True,
    )
    db.add(p)
    db.flush()
    return p


def _seed_user(db: Session, username: str, role_code: str) -> User:
    role = db.query(Role).filter(Role.role_code == role_code).first()
    if role is None:
        role = Role(role_code=role_code, name_en=role_code, name_ar=role_code, is_active=True)
        db.add(role)
        db.flush()
    user = User(
        username=username,
        email=f"{username}@batchc.test",
        full_name=username,
        hashed_password="x",
        role=role_code,
        role_id=role.role_id,
        is_active=True,
    )
    db.add(user)
    db.flush()
    return user


def _assert_409_conflict(exc_info: pytest.ExceptionInfo, table: str, server_version: int, client_version):
    assert exc_info.value.status_code == 409
    detail = exc_info.value.detail
    assert detail["code"] == "RECORD_VERSION_CONFLICT"
    assert detail["table"] == table
    assert detail["server_version"] == server_version
    assert detail["client_version"] == client_version


def test_missing_and_stale_version_return_409_for_all_mutable_p0_tables(db: Session):
    imp = _seed_import_file(db, "IMP-BC-ALL-01")
    broker = _seed_provider(db, "BRK-BC-ALL", "Customs Broker")
    creator = _seed_user(db, "bc_creator", "IMPORT_OFFICER")
    finance = _seed_user(db, "bc_finance", "FINANCE_MANAGER")
    gm = _seed_user(db, "bc_gm", "GENERAL_MANAGER")

    # 1. customs_clearance_records
    cc = CustomsClearanceRecord(
        clearance_code="CC-BC-01",
        import_file_id=imp.import_file_id,
        notes="Original",
        status="Inspection In Progress",
        is_active=True,
        version=1,
    )
    db.add(cc)
    db.flush()

    # 2. clearance_expense_invoices
    cei = ClearanceExpenseInvoice(
        invoice_code="CLI-BC-01",
        import_file_id=imp.import_file_id,
        customs_clearance_id=cc.customs_clearance_id,
        invoice_number="INV-BC-1",
        provider_id=broker.provider_id,
        provider_name=broker.partner_name,
        expense_category="Brokerage",
        amount_egp=Decimal("1000"),
        net_payable_egp=Decimal("1000"),
        is_active=True,
        version=1,
    )
    db.add(cei)
    db.flush()

    # 3. customs_declaration_adjustments
    adj = CustomsDeclarationAdjustment(
        adjustment_code="ADJ-BC-01",
        customs_clearance_id=cc.customs_clearance_id,
        import_file_id=imp.import_file_id,
        adjustment_type="DUTY_DIFFERENCE",
        amount_delta_egp=Decimal("250.00"),
        reason="Test delta",
        created_by=creator.username,
        created_by_user_id=creator.user_id,
        created_by_role_code="IMPORT_OFFICER",
        status="PENDING_APPROVAL",
        is_active=True,
        version=1,
    )
    db.add(adj)

    # 4. acid_registration_sessions
    acid = AcidRegistrationSession(
        acid_code="ACID-BC-01",
        acid_number="PENDING",
        import_file_id=imp.import_file_id,
        importer_name="Sorour Import Co",
        importer_tax_id="123456789",
        exporter_name="Global Exporter",
        exporter_reg_id="VAT-DE-1",
        exporter_country="Germany",
        proforma_invoice_no="PI-BC-1",
        pol_name="Hamburg",
        pod_name="Alexandria",
        requested_date=date(2026, 12, 1),
        expiry_date=date(2027, 3, 1),
        status="Requested",
        is_active=True,
        version=1,
    )
    db.add(acid)

    # 5. banking_document_sessions
    bdoc = BankingDocumentSession(
        bank_doc_code="FORM4-BC-01",
        doc_type="Form 4",
        import_file_id=imp.import_file_id,
        bank_id=broker.provider_id,
        bank_name="CIB",
        amount=Decimal("10000"),
        currency_code="USD",
        notes="Original",
        status="Requested",
        is_active=True,
        version=1,
    )
    db.add(bdoc)

    # 6. customs_declaration_drafts (has version=1 default)
    draft = CustomsDeclarationDraft(
        declaration_code="DEC46-BC-01",
        import_file_id=imp.import_file_id,
        acid_number="1234567890123456789",
        is_active=True,
    )
    db.add(draft)

    # 7. bank_form4_records
    f4 = BankForm4Record(
        import_file_id=imp.import_file_id,
        import_file_code=imp.import_file_code,
        bank_name="CIB",
        fx_amount=Decimal("10000"),
        currency="USD",
        notes="Original",
        is_active=True,
        version=1,
    )
    db.add(f4)

    # 8. clearance_advance_payments
    lsi = LogisticsServiceInvoice(
        invoice_code="LSI-BC-01",
        shipment_id=imp.import_file_id,
        partner_id=broker.provider_id,
        partner_type="clearance",
        partner_name=broker.partner_name,
        invoice_number="LSI-INV-1",
        currency="EGP",
        total_amount_fx=Decimal("500"),
        exchange_rate=Decimal("1"),
        total_amount_egp=Decimal("500"),
        net_payable_egp=Decimal("500"),
        remaining_amount_egp=Decimal("500"),
        status="APPROVED",
        is_active=True,
        version=1,
    )
    adv = ClearanceAdvancePayment(
        advance_code="ADV-BC-01",
        shipment_id=imp.import_file_id,
        clearance_partner_id=broker.provider_id,
        clearance_partner_name=broker.partner_name,
        amount=Decimal("500"),
        currency="EGP",
        exchange_rate=Decimal("1"),
        amount_egp=Decimal("500"),
        settled_amount_egp=Decimal("0"),
        remaining_amount_egp=Decimal("500"),
        status="disbursed",
        is_active=True,
        version=1,
    )
    db.add_all([lsi, adv])

    # 9. file_closure_records
    clr = ImportFileClosureRecord(
        closure_code="CLR-BC-01",
        import_file_id=imp.import_file_id,
        closure_checklist={},
        archival_notes="Initial",
        status="Draft",
        is_active=True,
        version=1,
    )
    db.add(clr)
    db.commit()

    assert draft.version == 1

    # --- Missing version -> 409 RECORD_VERSION_CONFLICT ---
    with pytest.raises(HTTPException) as exc:
        update_customs_clearance_service(db, cc.customs_clearance_id, CustomsClearanceUpdate(notes="Nope"))
    _assert_409_conflict(exc, "customs_clearance_records", 1, None)

    with pytest.raises(HTTPException) as exc:
        delete_clearance_invoice_service(db, cei.invoice_id)
    _assert_409_conflict(exc, "clearance_expense_invoices", 1, None)

    with pytest.raises(HTTPException) as exc:
        adjustment_service.approve_finance(db, adj.adjustment_id, finance)
    _assert_409_conflict(exc, "customs_declaration_adjustments", 1, None)

    with pytest.raises(HTTPException) as exc:
        update_acid_session_service(db, acid.acid_id, AcidRegistrationUpdate(verification_notes="Nope"))
    _assert_409_conflict(exc, "acid_registration_sessions", 1, None)

    with pytest.raises(HTTPException) as exc:
        update_banking_document_service(db, bdoc.bank_doc_id, BankingDocumentUpdate(notes="Nope"))
    _assert_409_conflict(exc, "banking_document_sessions", 1, None)

    f4_svc = BankForm4Service(db)
    with pytest.raises(HTTPException) as exc:
        f4_svc.update_record(f4.form4_id, BankForm4Update(notes="Nope"))
    _assert_409_conflict(exc, "bank_form4_records", 1, None)

    lsi_svc = LogisticsInvoicesService(db)
    with pytest.raises(HTTPException) as exc:
        lsi_svc.settle_advance(adv.advance_id, ClearanceAdvanceSettlementCreate(invoice_id=lsi.invoice_id, settled_amount_egp=100.0))
    _assert_409_conflict(exc, "clearance_advance_payments", 1, None)

    with pytest.raises(HTTPException) as exc:
        update_closure_service(db, clr.closure_id, FileClosureUpdate(archival_notes="Nope"))
    _assert_409_conflict(exc, "file_closure_records", 1, None)

    # --- Valid version bumps v1 -> v2; stale v1 -> 409 preserving v2 data ---
    cc2 = update_customs_clearance_service(db, cc.customs_clearance_id, CustomsClearanceUpdate(version=1, notes="User A"))
    assert cc2.version == 2
    with pytest.raises(HTTPException) as exc:
        update_customs_clearance_service(db, cc.customs_clearance_id, CustomsClearanceUpdate(version=1, notes="User B"))
    _assert_409_conflict(exc, "customs_clearance_records", 2, 1)
    db.refresh(cc)
    assert cc.notes == "User A"

    # lock-declaration bumps v2 -> v3; stale lock -> 409
    cc3 = lock_declaration_service(db, cc.customs_clearance_id, user="admin", expected_version=2)
    assert cc3.version == 3 and cc3.is_declaration_locked is True
    with pytest.raises(HTTPException) as exc:
        lock_declaration_service(db, cc.customs_clearance_id, user="admin", expected_version=2)
    _assert_409_conflict(exc, "customs_clearance_records", 3, 2)

    # adjustment approve-finance v1 -> v2, approve-gm v2 -> v3 (stale v1 -> 409)
    adj2 = adjustment_service.approve_finance(db, adj.adjustment_id, finance, expected_version=1)
    assert adj2.version == 2
    with pytest.raises(HTTPException) as exc:
        adjustment_service.approve_gm(db, adj.adjustment_id, gm, expected_version=1)
    _assert_409_conflict(exc, "customs_declaration_adjustments", 2, 1)
    adj3 = adjustment_service.approve_gm(db, adj.adjustment_id, gm, expected_version=2)
    assert adj3.version == 3 and adj3.status == "APPROVED"

    # acid update v1 -> v2; delete with stale v1 -> 409
    acid2 = update_acid_session_service(db, acid.acid_id, AcidRegistrationUpdate(version=1, verification_notes="A"))
    assert acid2.version == 2
    with pytest.raises(HTTPException) as exc:
        soft_delete_acid_session_service(db, acid.acid_id, expected_version=1)
    _assert_409_conflict(exc, "acid_registration_sessions", 2, 1)
    db.refresh(acid)
    assert acid.is_active is True

    # banking doc update v1 -> v2; delete with stale v1 -> 409
    bdoc2 = update_banking_document_service(db, bdoc.bank_doc_id, BankingDocumentUpdate(version=1, notes="A"))
    assert bdoc2.version == 2
    with pytest.raises(HTTPException) as exc:
        delete_banking_document_service(db, bdoc.bank_doc_id, expected_version=1)
    _assert_409_conflict(exc, "banking_document_sessions", 2, 1)
    db.refresh(bdoc)
    assert bdoc.is_active is True

    # bank_form4 update v1 -> v2, calculate_delay_costs v2 -> v3; delete stale v1 -> 409
    f4_2 = f4_svc.update_record(f4.form4_id, BankForm4Update(version=1, notes="A"))
    assert f4_2.version == 2
    f4_3 = f4_svc.calculate_delay_costs(f4.form4_id, DelayCostCalculation(version=2, bank_delay_days=3, daily_financing_cost=10.0))
    assert f4_3.version == 3
    with pytest.raises(HTTPException) as exc:
        f4_svc.delete_record(f4.form4_id, expected_version=1)
    _assert_409_conflict(exc, "bank_form4_records", 3, 1)

    # advance settle v1 -> v2; stale v1 -> 409
    lsi_svc.settle_advance(adv.advance_id, ClearanceAdvanceSettlementCreate(version=1, invoice_id=lsi.invoice_id, settled_amount_egp=100.0))
    db.refresh(adv)
    assert adv.version == 2
    with pytest.raises(HTTPException) as exc:
        lsi_svc.settle_advance(adv.advance_id, ClearanceAdvanceSettlementCreate(version=1, invoice_id=lsi.invoice_id, settled_amount_egp=100.0))
    _assert_409_conflict(exc, "clearance_advance_payments", 2, 1)

    # file_closure update v1 -> v2; reopen missing -> 409; reopen v2 -> v3; stale delete v1 -> 409
    clr2 = update_closure_service(db, clr.closure_id, FileClosureUpdate(version=1, archival_notes="A"))
    assert clr2.version == 2
    with pytest.raises(HTTPException) as exc:
        reopen_closure_record_service(db, clr.closure_id, "Audit fix", trusted=True)
    _assert_409_conflict(exc, "file_closure_records", 2, None)
    clr3 = reopen_closure_record_service(db, clr.closure_id, "Audit fix", trusted=True, expected_version=2)
    assert clr3.version == 3 and clr3.status == "Reopened"
    with pytest.raises(HTTPException) as exc:
        soft_delete_closure_service(db, clr.closure_id, expected_version=1)
    _assert_409_conflict(exc, "file_closure_records", 3, 1)
    db.refresh(clr)
    assert clr.is_active is True

    # delete clearance expense invoice with valid v1 succeeds (note: parent cc is locked only for direct edits)
    assert delete_clearance_invoice_service(db, cei.invoice_id, expected_version=1) is True


def test_concurrent_two_user_save_race_preserves_winner(wal_sm: tuple[sessionmaker, str]):
    """Two simultaneous writers on BankForm4Record v1: exactly one wins (v2), loser gets 409."""
    sm, db_path = wal_sm
    s0 = sm()
    imp = _seed_import_file(s0, "IMP-BC-RACE")
    rec = BankForm4Record(
        import_file_id=imp.import_file_id,
        import_file_code=imp.import_file_code,
        bank_name="NBE",
        fx_amount=Decimal("25000"),
        currency="USD",
        notes="Initial",
        is_active=True,
        version=1,
    )
    s0.add(rec)
    s0.commit()
    form4_id = rec.form4_id
    s0.close()

    barrier = threading.Barrier(2)
    results: list[dict] = []
    lock = threading.Lock()

    def worker(label: str):
        eng = create_engine(f"sqlite:///{db_path}", connect_args={"timeout": 15})
        w_sm = sessionmaker(bind=eng, autoflush=False, autocommit=False)
        w_db = w_sm()
        try:
            barrier.wait()
            try:
                updated = BankForm4Service(w_db).update_record(
                    form4_id, BankForm4Update(version=1, notes=f"Saved by {label}"), current_user=label
                )
                with lock:
                    results.append({"ok": True, "label": label, "version": updated.version})
            except HTTPException as exc:
                with lock:
                    results.append({
                        "ok": False,
                        "status": exc.status_code,
                        "code": exc.detail.get("code") if isinstance(exc.detail, dict) else None,
                    })
        finally:
            w_db.close()
            eng.dispose()

    t1 = threading.Thread(target=worker, args=("User A",))
    t2 = threading.Thread(target=worker, args=("User B",))
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    winners = [r for r in results if r["ok"]]
    losers = [r for r in results if not r["ok"]]
    assert len(winners) == 1, results
    assert len(losers) == 1, results
    assert losers[0]["status"] == 409
    assert losers[0]["code"] == "RECORD_VERSION_CONFLICT"

    s_check = sm()
    final_rec = s_check.query(BankForm4Record).filter(BankForm4Record.form4_id == form4_id).first()
    assert final_rec.version == 2
    assert final_rec.notes == f"Saved by {winners[0]['label']}"
    s_check.close()


def test_delete_after_concurrent_edit_returns_409(db: Session):
    imp = _seed_import_file(db, "IMP-BC-DELRACE")
    cc = CustomsClearanceRecord(
        clearance_code="CC-BC-DEL",
        import_file_id=imp.import_file_id,
        notes="v1",
        status="Inspection In Progress",
        is_active=True,
        version=1,
    )
    db.add(cc)
    db.commit()

    # User A updates v1 -> v2
    updated = update_customs_clearance_service(db, cc.customs_clearance_id, CustomsClearanceUpdate(version=1, notes="v2"))
    assert updated.version == 2

    # User B tries to delete with stale v1 -> 409, record remains active
    with pytest.raises(HTTPException) as exc:
        delete_customs_clearance_service(db, cc.customs_clearance_id, expected_version=1)
    _assert_409_conflict(exc, "customs_clearance_records", 2, 1)
    db.refresh(cc)
    assert cc.is_active is True and cc.notes == "v2" and cc.version == 2


def test_batch_c_migration_roundtrip_preserves_rows(tmp_path: Path):
    db_file = tmp_path / "batch_c_roundtrip.db"
    engine = create_engine(f"sqlite:///{db_file.as_posix()}")
    try:
        Base.metadata.create_all(bind=engine)
    finally:
        engine.dispose()

    conn = sqlite3.connect(db_file)
    for tbl in BATCH_C_TABLES:
        conn.execute(f"ALTER TABLE {tbl} DROP COLUMN version")
    conn.execute(
        """
        INSERT INTO import_files (
            import_file_code, company_name, supplier_name, shipment_mode, incoterm_code, priority,
            shipment_category, is_customs_released, port_of_discharge, target_free_days, service_type_preference,
            estimated_cost, estimated_cost_currency, current_module, current_stage, progress_percent,
            next_action, status, owner, is_active, created_at, created_by, updated_at, updated_by,
            is_partial_shipment, is_uninsured, deemed_insurance_rate, deemed_insurance_amount_egp,
            is_mock, is_simulated, version
        ) VALUES (
            'IMP-BC-MIG', 'Co', 'Sup', 'Sea FCL', 'FOB', 'High',
            'New Purchase', 0, 'Alexandria', 14, 'Direct',
            1000, 'USD', 'P1', 'S1', 10,
            'Next', 'Open', 'Kamal', 1, '2026-12-01', 't', '2026-12-01', 't',
            0, 0, 0.005, 0, 0, 0, 1
        )
        """
    )
    imp_id = conn.execute("SELECT import_file_id FROM import_files WHERE import_file_code='IMP-BC-MIG'").fetchone()[0]
    conn.execute(
        """
        INSERT INTO bank_form4_records (
            import_file_id, import_file_code, bank_name, financing_mode, currency,
            fx_amount, fx_allotment_status, nafeza_transmission_status,
            bank_delay_days, daily_financing_cost, total_financing_delay_cost,
            created_at, updated_at, created_by, updated_by, is_active
        ) VALUES (?, 'IMP-BC-MIG', 'CIB', 'CAD', 'USD', 1000, 'PENDING', 'AWAITING_BANK',
                  0, 0, 0, '2026-12-01', '2026-12-01', 'sys', 'sys', 1)
        """,
        (imp_id,),
    )
    conn.commit()
    conn.close()

    cfg = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))
    cfg.attributes["url"] = f"sqlite:///{db_file.as_posix()}"
    cfg.attributes["configure_logger"] = False

    command.stamp(cfg, "f2a4c6e8b0d1")
    command.upgrade(cfg, "c3d5e7f9a1b2")

    conn = sqlite3.connect(db_file)
    assert conn.execute("SELECT version FROM bank_form4_records WHERE import_file_id=?", (imp_id,)).fetchone()[0] == 1
    conn.close()

    command.downgrade(cfg, "f2a4c6e8b0d1")
    eng = create_engine(f"sqlite:///{db_file.as_posix()}")
    try:
        insp = inspect(eng)
        for tbl in BATCH_C_TABLES:
            cols = {c["name"].lower() for c in insp.get_columns(tbl)}
            assert "version" not in cols, f"{tbl}.version not dropped"
    finally:
        eng.dispose()

    command.upgrade(cfg, "c3d5e7f9a1b2")
    conn = sqlite3.connect(db_file)
    assert conn.execute("SELECT version FROM bank_form4_records WHERE import_file_id=?", (imp_id,)).fetchone()[0] == 1
    conn.close()


def test_round2_stale_put_after_under_bond_release_returns_409(db: Session):
    """Under-bond release bumps version atomically; subsequent stale PUT returns 409 without overwriting."""
    from modules.customs_clearance.schemas import UnderBondReleaseSubmit
    from modules.customs_clearance.service import issue_under_bond_release_service

    imp = _seed_import_file(db, "IMP-BC-R2-BOND")
    cc = CustomsClearanceRecord(
        clearance_code="CC-BC-R2-BOND",
        import_file_id=imp.import_file_id,
        notes="Before bond",
        status="Customs Duties Assessed - Ready for Payment",
        is_active=True,
        version=1,
    )
    db.add(cc)
    db.commit()

    # Missing version on under-bond release -> 409
    with pytest.raises(HTTPException) as exc_miss:
        issue_under_bond_release_service(
            db,
            cc.customs_clearance_id,
            UnderBondReleaseSubmit(
                bond_guarantee_ref="BOND-R2-001",
                temporary_release_date=datetime.now(timezone.utc),
            ),
            user="officer",
        )
    _assert_409_conflict(exc_miss, "customs_clearance_records", 1, None)

    # Valid v1 -> v2
    bonded = issue_under_bond_release_service(
        db,
        cc.customs_clearance_id,
        UnderBondReleaseSubmit(
            version=1,
            bond_guarantee_ref="BOND-R2-001",
            temporary_release_date=datetime.now(timezone.utc),
        ),
        user="officer",
    )
    assert bonded.version == 2
    assert bonded.is_under_bond_release is True

    # Stale PUT with v1 -> 409, status & notes preserved
    with pytest.raises(HTTPException) as exc_stale:
        update_customs_clearance_service(
            db,
            cc.customs_clearance_id,
            CustomsClearanceUpdate(version=1, notes="Stale overwrite"),
            user="other",
        )
    _assert_409_conflict(exc_stale, "customs_clearance_records", 2, 1)
    db.refresh(cc)
    assert cc.version == 2
    assert cc.status == "Under Bond Released"
    assert "Stale overwrite" not in (cc.notes or "")


def test_round2_reconcile_duty_components_missing_version_returns_409_with_snapshot(db: Session):
    """reconcile_duty_components_service strictly rejects missing version with full 409 conflict detail."""
    from modules.customs_clearance.schemas import DutyComponentsReconcileSubmit
    from modules.customs_clearance.service import reconcile_duty_components_service

    imp = _seed_import_file(db, "IMP-BC-R2-REC")
    cc = CustomsClearanceRecord(
        clearance_code="CC-BC-R2-REC",
        import_file_id=imp.import_file_id,
        declaration_46_no="DEC46-R2-REC",
        nafeza_claim_number="CLM-R2-REC",
        sadad_number="SAD-R2-REC",
        payment_status="Paid & Verified",
        status="Duty Paid",
        actual_duty_total=Decimal("1000.00"),
        total_duty_payable=Decimal("1000.00"),
        duty_paid_amount=Decimal("1000.00"),
        actual_duty_source="NAFEZA_ACTUAL",
        is_active=True,
        version=3,
    )
    db.add(cc)
    db.commit()

    payload = DutyComponentsReconcileSubmit(
        import_duty_amount=800.0,
        vat_amount=200.0,
        reason="Break down paid customs claim",
        nafeza_claim_number="CLM-R2-REC",
        sadad_number="SAD-R2-REC",
        confirm_nafeza_source=True,
    )
    with pytest.raises(HTTPException) as exc:
        reconcile_duty_components_service(db, cc.customs_clearance_id, payload, user="accountant")
    _assert_409_conflict(exc, "customs_clearance_records", 3, None)
    assert exc.value.detail["record_id"] == cc.customs_clearance_id


def test_round2_create_acid_session_upsert_missing_and_stale_version_returns_409(db: Session):
    """Upsert via create_acid_session_service rejects missing/stale version with 409 and bumps on match."""
    from modules.import_documentation.acid_session_service import create_acid_session_service
    from modules.import_documentation.schemas import AcidRegistrationCreate

    imp = _seed_import_file(db, "IMP-BC-R2-ACID")
    base_kwargs = dict(
        import_file_id=imp.import_file_id,
        acid_number="PENDING",
        importer_name="Sorour Import Co",
        importer_tax_id="123456789",
        exporter_name="Global Exporter",
        exporter_reg_id="VAT-DE-99",
        exporter_country="Germany",
        proforma_invoice_no="PI-R2-1",
        pol_name="Hamburg",
        pod_name="Alexandria",
        requested_date=date(2026, 12, 1),
        expiry_date=date(2027, 3, 1),
    )
    created = create_acid_session_service(db, AcidRegistrationCreate(**base_kwargs), user="creator")
    assert created.version == 1

    # Missing version on upsert -> 409
    with pytest.raises(HTTPException) as exc_miss:
        create_acid_session_service(
            db,
            AcidRegistrationCreate(**{**base_kwargs, "verification_notes": "Overwrite no ver"}),
            user="other",
        )
    _assert_409_conflict(exc_miss, "acid_registration_sessions", 1, None)

    # Matching version v1 -> v2
    updated = create_acid_session_service(
        db,
        AcidRegistrationCreate(**{**base_kwargs, "version": 1, "verification_notes": "Winner"}),
        user="user_a",
    )
    assert updated.version == 2
    assert updated.verification_notes == "Winner"

    # Stale version v1 -> 409, Winner preserved
    with pytest.raises(HTTPException) as exc_stale:
        create_acid_session_service(
            db,
            AcidRegistrationCreate(**{**base_kwargs, "version": 1, "verification_notes": "Loser"}),
            user="user_b",
        )
    _assert_409_conflict(exc_stale, "acid_registration_sessions", 2, 1)
    row = db.query(AcidRegistrationSession).filter_by(acid_id=created.acid_id).one()
    assert row.version == 2
    assert row.verification_notes == "Winner"
