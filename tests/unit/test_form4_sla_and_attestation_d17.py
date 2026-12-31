"""Tests for Batch 3 Stage 2 (PR-3B / D17): Cairo Bank SLA, Holidays, Pauses & 3-Way Pre-Send Attestation."""

from __future__ import annotations

import sqlite3
from datetime import date, datetime, timezone
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import database.models  # noqa: F401
from database.database import Base, get_db
from modules.audit_logs.model import AuditLog
from modules.auth.security import create_access_token, hash_password
from modules.auth.seed_rbac import seed_rbac
from modules.bank_form4 import attestation_service, router as f4_router, sla_service
from modules.bank_form4.model import (
    BankForm4Record,
    CairoBankHoliday,
    Form4PreSendAttestation,
    Form4SlaPause,
)
from modules.bank_form4.schemas import (
    CairoBankHolidayCreate,
    CairoBankHolidayUpdate,
    Form4AdvanceRequest,
    Form4PreSendAttestationRequest,
    Form4SlaPauseCreate,
    Form4SlaPauseResume,
    NafezaTransmissionUpdate,
)
from modules.bank_form4.service import BankForm4Service
from modules.common.cairo_business_calendar import (
    business_days_between,
    merge_date_intervals,
    union_paused_business_days,
)
from modules.common.system_parameters import (
    FORM4_BANK_SLA_BUSINESS_DAYS,
    SystemParameter,
    form4_bank_sla_business_days,
    seed_default_parameters,
)
from modules.currencies.model import Currency
from modules.financial_approval.model import PaymentRequestSession
from modules.import_companies.model import ImportCompany
from modules.import_documentation.banking_document_service import update_banking_document_service
from modules.import_documentation.model import (
    BankingDocumentSession,
    CertificateOfOriginReviewSession,
    DraftBLReviewSession,
    InvoiceBLMatchSession,
    POPackingReconciliationSession,
    ShipmentDocumentItem,
    ShipmentDocumentVersion,
)
from modules.import_documentation.schemas import BankingDocumentUpdate
from modules.import_files.model import ImportFile
from modules.notifications.model import SystemNotification
from modules.supplier_invoices.model import SupplierInvoice, SupplierInvoiceSwiftException
from modules.suppliers.model import Supplier
from modules.users.model import Role, User

REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def db_ctx():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _set_fk(dbapi_conn, _conn_record):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False)
    db = factory()
    seed_rbac(db)
    seed_default_parameters(db)
    db.add(Currency(currency_code="USD", currency_name="US Dollar", currency_symbol="$", is_active=True))

    company = ImportCompany(
        company_id=1,
        importer_id="IMP-D17-CO",
        importer_name="D17 Imports LLC",
        vat_id="123-456-789",
        registration_number="REG-D17",
        address="Cairo",
        country="Egypt",
        importer_id_expiry=date(2030, 1, 1),
        vat_id_expiry=date(2030, 1, 1),
        registration_expiry=date(2030, 1, 1),
    )
    supplier = Supplier(
        supplier_id=1,
        supplier_code="SUP-D17",
        company_name="D17 Supplier GmbH",
        supplier_type="Manufacturer",
        registration_type="VAT",
        foreign_exporter_id="DE99887766",
        foreign_exporter_country="Germany",
        foreign_exporter_country_code="DE",
        address="Hamburg",
        email="d17@supplier.de",
    )
    db.add_all([company, supplier])
    db.flush()

    roles = {r.role_code: r for r in db.query(Role).all()}
    operator = User(
        username="d17_operator",
        email="op@d17.test",
        full_name="D17 Operator",
        hashed_password=hash_password("Pass12345"),
        role="LOGISTICS_OPERATOR",
        role_id=roles["LOGISTICS_OPERATOR"].role_id,
        is_active=True,
    )
    manager = User(
        username="d17_manager",
        email="mgr@d17.test",
        full_name="D17 Manager",
        hashed_password=hash_password("Pass12345"),
        role="GENERAL_MANAGER",
        role_id=roles["GENERAL_MANAGER"].role_id,
        is_active=True,
    )
    db.add_all([operator, manager])
    db.commit()

    yield {"db": db, "factory": factory, "operator": operator, "manager": manager, "engine": engine}
    db.close()
    engine.dispose()


def _make_import_file(
    db,
    code: str,
    *,
    enforced: bool = False,
    acid_number: str = "1234567890123456789",
    form4_request_date: date | None = None,
    form4_received_date: date | None = None,
    estimated_cost: float = 10000.0,
) -> ImportFile:
    imp = ImportFile(
        import_file_code=code,
        company_id=1,
        company_name="D17 Imports LLC",
        supplier_id=1,
        supplier_name="D17 Supplier GmbH",
        incoterm_code="FOB",
        hs_code="84713000",
        acid_number=acid_number,
        estimated_cost=estimated_cost,
        estimated_cost_currency="USD",
        form4_request_date=form4_request_date,
        form4_received_date=form4_received_date,
        form4_classification="SUBJECT" if enforced else None,
        form4_classification_enforced=enforced,
        status="Open",
    )
    db.add(imp)
    db.commit()
    db.refresh(imp)
    return imp


def _seed_complete_package(
    db,
    imp: ImportFile,
    *,
    invoice_amount: float = 10000.0,
    swift_amount: float = 10000.0,
    swift_ref: str = "SWFT-D17-001",
    sha_suffix: str = "a",
) -> dict:
    """Seed all 4 bank package documents + PO/Packing recon + PaymentRequestSession + BankForm4Record."""
    docs = [
        ("Commercial Invoice", "INV-D17-001", f"{sha_suffix}" * 64),
        ("Bill of Lading (B/L)", "BL-D17-001", "b" * 64),
        ("Certificate of Origin (COO)", "COO-D17-001", "c" * 64),
        ("Packing List", "PL-D17-001", "d" * 64),
    ]
    inv_version = None
    for idx, (doc_name, doc_no, sha) in enumerate(docs, start=1):
        item = ShipmentDocumentItem(
            document_code=f"DOC-{imp.import_file_id}-{idx}",
            import_file_id=imp.import_file_id,
            doc_name=doc_name,
            doc_number=doc_no,
            status="Approved",
            is_active=True,
        )
        db.add(item)
        db.flush()
        ver = ShipmentDocumentVersion(
            document_id=item.document_id,
            version_number=1,
            file_name=f"{doc_no}.pdf",
            file_path=f"uploads/test/{imp.import_file_id}/{doc_no}.pdf",
            file_size_bytes=128,
            content_type="application/pdf",
            sha256_hash=sha,
            is_current=True,
            is_active=True,
        )
        db.add(ver)
        if idx == 1:
            inv_version = ver

    recon = POPackingReconciliationSession(
        session_code=f"RECON-{imp.import_file_id}",
        import_file_id=imp.import_file_id,
        total_invoice_amount=invoice_amount,
        currency="USD",
        overall_status="MATCHED",
        is_safe_for_certification=True,
        critical_discrepancies_count=0,
        final_packing_list_number="PL-D17-001",
        is_active=True,
    )
    payment = PaymentRequestSession(
        payment_code=f"PAY-{imp.import_file_id}",
        title="D17 Supplier Transfer",
        import_file_id=imp.import_file_id,
        supplier_id=1,
        supplier_name="D17 Supplier GmbH",
        requested_amount=swift_amount,
        currency_code="USD",
        exchange_rate=50.0,
        requested_amount_egp=swift_amount * 50.0,
        due_date=date(2026, 12, 10),
        status="Paid",
        bank_name="CIB Egypt",
        swift_code="CIBEEGCX",
        swift_reference_no=swift_ref,
        swift_receipt_date=date(2026, 12, 8),
        swift_transferred_amount=swift_amount,
        gross_transferred_amount=swift_amount,
        net_received_amount=swift_amount,
        swift_transferred_currency="USD",
        is_active=True,
    )
    form4 = BankForm4Record(
        import_file_id=imp.import_file_id,
        import_file_code=imp.import_file_code,
        bank_name="CIB Egypt",
        financing_mode="CAD",
        currency="USD",
        fx_amount=invoice_amount,
        fx_allotment_status="ALLOTTED",
        swift_reference=swift_ref,
        nafeza_transmission_status="AWAITING_BANK",
        is_active=True,
    )
    inv_bl = InvoiceBLMatchSession(
        session_code=f"INVBL-{imp.import_file_id}",
        import_file_id=imp.import_file_id,
        overall_status="MATCHED",
        is_safe_for_certification=True,
        critical_discrepancies_count=0,
        is_active=True,
    )
    bl_rev = DraftBLReviewSession(
        bl_review_code=f"BLREV-{imp.import_file_id}",
        import_file_id=imp.import_file_id,
        version_number=1,
        status="APPROVED",
        has_blocking_mismatch=False,
        is_active=True,
    )
    coo_rev = CertificateOfOriginReviewSession(
        coo_review_code=f"COOREV-{imp.import_file_id}",
        import_file_id=imp.import_file_id,
        exporter_name="D17 Supplier GmbH",
        importer_name="D17 Imports LLC",
        country_of_origin="Germany",
        status="Verified",
        has_critical_mismatch=False,
        is_active=True,
    )
    db.add_all([inv_bl, bl_rev, coo_rev, recon, payment, form4])
    db.commit()
    db.refresh(form4)
    db.refresh(payment)
    db.refresh(inv_version)
    return {"form4": form4, "payment": payment, "invoice_version": inv_version, "recon": recon}


# ── 1. Cairo Business Calendar ──

def test_cairo_business_calendar_weekend_holidays_and_pause_union():
    # 2026-12-10 is Thursday, 11 Fri, 12 Sat, 13 Sun, 14 Mon, 15 Tue, 16 Wed, 17 Thu.
    thu = date(2026, 12, 10)
    sun = date(2026, 12, 13)
    next_thu = date(2026, 12, 17)

    assert business_days_between(thu, thu) == 0
    assert business_days_between(sun, thu) == 0
    assert business_days_between(thu, sun) == 1  # Fri/Sat excluded
    assert business_days_between(thu, next_thu) == 5  # Sun 13..Thu 17

    holidays = {date(2026, 12, 14)}  # Monday holiday
    assert business_days_between(thu, next_thu, holidays=holidays) == 4

    # Overlapping pauses [Mon 14..Tue 15] and [Tue 15..Wed 16] merge to [Mon 14..Wed 16]
    merged = merge_date_intervals([
        (date(2026, 12, 14), date(2026, 12, 15)),
        (date(2026, 12, 15), date(2026, 12, 16)),
    ])
    assert merged == [(date(2026, 12, 14), date(2026, 12, 16))]

    # Without holiday: Sun 13..Thu 17 = 5 days; overlap [14..15] U [15..16] = 3 unique paused days (no double subtraction)
    paused = union_paused_business_days(
        thu,
        next_thu,
        [
            (date(2026, 12, 14), date(2026, 12, 15)),
            (date(2026, 12, 15), date(2026, 12, 16)),
        ],
    )
    assert paused == 3

    # With Mon 14 as bank holiday: only Tue 15 and Wed 16 are paused business days
    assert union_paused_business_days(
        thu,
        next_thu,
        [
            (date(2026, 12, 14), date(2026, 12, 15)),
            (date(2026, 12, 15), date(2026, 12, 16)),
        ],
        holidays=holidays,
    ) == 2

    # Pause starting BEFORE submitted_date is clamped to window (start_date, end_date]
    # Open pause (end=None) is clamped to end_date.
    assert union_paused_business_days(
        thu,
        next_thu,
        [(date(2026, 12, 1), None)],
    ) == 5


def test_form4_sla_system_parameter_parsing(db_ctx):
    db = db_ctx["db"]
    assert form4_bank_sla_business_days(db) == 4

    param = db.query(SystemParameter).filter(SystemParameter.param_key == FORM4_BANK_SLA_BUSINESS_DAYS).one()
    param.param_value = "6"
    db.commit()
    assert form4_bank_sla_business_days(db) == 6

    for bad in ("0", "-2", "2.5", "abc"):
        param.param_value = bad
        db.commit()
        assert form4_bank_sla_business_days(db) == 4


# ── 2. Holiday CRUD RBAC (403 before 404), duplicate, soft delete ──

def test_cairo_bank_holidays_crud_and_rbac_403_before_404(db_ctx):
    db = db_ctx["db"]
    op_user = db_ctx["operator"]
    mgr_user = db_ctx["manager"]

    # Non-manager gets 403 even on missing holiday_id (403 before 404)
    with pytest.raises(HTTPException) as exc_upd:
        sla_service.update_bank_holiday_service(
            db,
            999999,
            CairoBankHolidayUpdate(name_en="Should 403"),
            actor=op_user,
            current_user=op_user.username,
        )
    assert exc_upd.value.status_code == 403

    with pytest.raises(HTTPException) as exc_del:
        sla_service.delete_bank_holiday_service(
            db,
            999999,
            actor=op_user,
            current_user=op_user.username,
        )
    assert exc_del.value.status_code == 403

    # Manager gets 404 on missing holiday_id
    with pytest.raises(HTTPException) as exc_404:
        sla_service.update_bank_holiday_service(
            db,
            999999,
            CairoBankHolidayUpdate(name_en="Missing"),
            actor=mgr_user,
            current_user=mgr_user.username,
        )
    assert exc_404.value.status_code == 404

    # Table starts empty
    assert sla_service.list_bank_holidays_service(db)["total"] == 0

    # Create + duplicate rejection + invalid status rejection
    created = sla_service.create_bank_holiday_service(
        db,
        CairoBankHolidayCreate(
            holiday_date=date(2026, 12, 15),
            name_ar="عطلة تجريبية",
            name_en="Test Holiday",
            source_reference="CBE Circular",
            verification_status="CONFIRMED",
        ),
        actor=mgr_user,
        current_user=mgr_user.username,
    )
    assert created.verification_status == "CONFIRMED"

    with pytest.raises(HTTPException) as exc_dup:
        sla_service.create_bank_holiday_service(
            db,
            CairoBankHolidayCreate(
                holiday_date=date(2026, 12, 15),
                name_ar="مكرر",
                name_en="Duplicate",
            ),
            actor=mgr_user,
            current_user=mgr_user.username,
        )
    assert exc_dup.value.status_code == 409

    with pytest.raises(HTTPException) as exc_st:
        sla_service.create_bank_holiday_service(
            db,
            CairoBankHolidayCreate(
                holiday_date=date(2026, 12, 16),
                name_ar="حالة خاطئة",
                name_en="Bad Status",
                verification_status="BOGUS",
            ),
            actor=mgr_user,
            current_user=mgr_user.username,
        )
    assert exc_st.value.status_code == 422

    # Soft delete hides from active list
    sla_service.delete_bank_holiday_service(
        db, created.holiday_id, actor=mgr_user, current_user=mgr_user.username, expected_version=created.version
    )
    assert sla_service.list_bank_holidays_service(db)["total"] == 0
    assert sla_service.list_bank_holidays_service(db, include_inactive=True)["total"] == 1


# ── 3. SLA status, pauses, resume validations & idempotent breach alerts ──

def test_sla_not_submitted_pauses_resume_and_idempotent_alert_sweep(db_ctx):
    db = db_ctx["db"]
    mgr_user = db_ctx["manager"]

    unsubmitted = _make_import_file(db, "IMP-D17-UNSUB")
    st_unsub = sla_service.get_form4_sla_status_service(db, unsubmitted.import_file_id)
    assert st_unsub["status"] == "NOT_SUBMITTED"
    assert st_unsub["net_elapsed_days"] == 0
    assert st_unsub["is_breached"] is False

    # Submitted Thu 2026-12-10; by Thu 2026-12-17 = 5 Cairo business days (> 4 SLA).
    imp = _make_import_file(db, "IMP-D17-SLA", form4_request_date=date(2026, 12, 10))
    other = _make_import_file(db, "IMP-D17-OTHER")
    other_f4 = BankForm4Record(
        import_file_id=other.import_file_id,
        import_file_code=other.import_file_code,
        bank_name="NBE",
        currency="USD",
        fx_amount=100.0,
        is_active=True,
    )
    other_bdoc = BankingDocumentSession(
        bank_doc_code="BDOC-OTHER-1",
        doc_type="Form 4",
        import_file_id=other.import_file_id,
        bank_name="NBE",
        amount=100.0,
        currency_code="USD",
        request_date=date(2026, 12, 10),
        status="Draft",
        is_active=True,
    )
    db.add_all([other_f4, other_bdoc])
    db.commit()

    # Cross-file form4_id / bank_doc_id rejected
    with pytest.raises(HTTPException) as exc_xf1:
        sla_service.pause_form4_sla_service(
            db,
            imp.import_file_id,
            Form4SlaPauseCreate(
                pause_start_date=date(2026, 12, 13),
                reason="Missing stamp",
                form4_id=other_f4.form4_id,
            ),
            current_user="d17_operator",
        )
    assert exc_xf1.value.status_code == 422

    with pytest.raises(HTTPException) as exc_xf2:
        sla_service.pause_form4_sla_service(
            db,
            imp.import_file_id,
            Form4SlaPauseCreate(
                pause_start_date=date(2026, 12, 13),
                reason="Missing stamp",
                bank_doc_id=other_bdoc.bank_doc_id,
            ),
            current_user="d17_operator",
        )
    assert exc_xf2.value.status_code == 422

    # Invalid date range rejected
    with pytest.raises(HTTPException) as exc_rng:
        sla_service.pause_form4_sla_service(
            db,
            imp.import_file_id,
            Form4SlaPauseCreate(
                pause_start_date=date(2026, 12, 15),
                pause_end_date=date(2026, 12, 14),
                reason="Reversed dates",
            ),
            current_user="d17_operator",
        )
    assert exc_rng.value.status_code == 422

    # Check breached before pause
    breached_st = sla_service.get_form4_sla_status_service(
        db, imp.import_file_id, as_of_date=date(2026, 12, 17)
    )
    assert breached_st["gross_business_days"] == 5
    assert breached_st["net_elapsed_days"] == 5
    assert breached_st["is_breached"] is True
    assert breached_st["status"] == "BREACHED"

    # Sweep emits exactly 1 WARNING alert and is idempotent on repeat
    sweep1 = sla_service.check_form4_sla_alerts_service(db, as_of_date=date(2026, 12, 17))
    assert sweep1["breached_count"] == 1
    assert sweep1["alerts_created"] == 1
    sweep2 = sla_service.check_form4_sla_alerts_service(db, as_of_date=date(2026, 12, 17))
    assert sweep2["alerts_created"] == 0
    assert sweep2["skipped_duplicate_count"] == 1
    assert db.query(SystemNotification).filter(
        SystemNotification.msg_code == "FORM4_BANK_SLA_BREACH"
    ).count() == 1

    # Add overlapping deficiency pauses -> net drops below 4 (no double subtraction)
    p1 = sla_service.pause_form4_sla_service(
        db,
        imp.import_file_id,
        Form4SlaPauseCreate(
            pause_start_date=date(2026, 12, 14),
            pause_end_date=date(2026, 12, 15),
            reason="Bank requested revised invoice",
        ),
        current_user="d17_operator",
    )
    p_open = sla_service.pause_form4_sla_service(
        db,
        imp.import_file_id,
        Form4SlaPauseCreate(
            pause_start_date=date(2026, 12, 15),
            reason="Awaiting bank signature",
        ),
        current_user="d17_operator",
    )
    # Resuming open pause with end < start fails
    with pytest.raises(HTTPException) as exc_bad_res:
        sla_service.resume_form4_sla_pause_service(
            db, p_open["pause_id"], Form4SlaPauseResume(pause_end_date=date(2026, 12, 13), version=p_open["version"])
        )
    assert exc_bad_res.value.status_code == 422

    # Resume properly + verify double-resume rejected
    resumed = sla_service.resume_form4_sla_pause_service(
        db, p_open["pause_id"], Form4SlaPauseResume(pause_end_date=date(2026, 12, 16), version=p_open["version"]), current_user="d17_operator"
    )
    assert resumed["pause_end_date"] == date(2026, 12, 16)
    with pytest.raises(HTTPException) as exc_dbl:
        sla_service.resume_form4_sla_pause_service(db, p_open["pause_id"], expected_version=resumed["version"])
    assert exc_dbl.value.status_code == 409

    # Add bank holiday on Tue 2026-12-15: gross = 4 (Sun 13, Mon 14, Wed 16, Thu 17); paused union [14,16] = 2 (Mon 14, Wed 16); net = 2
    sla_service.create_bank_holiday_service(
        db,
        CairoBankHolidayCreate(
            holiday_date=date(2026, 12, 15),
            name_ar="عطلة",
            name_en="Midweek Holiday",
        ),
        actor=mgr_user,
        current_user=mgr_user.username,
    )
    after_pause = sla_service.get_form4_sla_status_service(
        db, imp.import_file_id, as_of_date=date(2026, 12, 17)
    )
    assert after_pause["gross_business_days"] == 4
    assert after_pause["paused_business_days"] == 2
    assert after_pause["net_elapsed_days"] == 2
    assert after_pause["is_breached"] is False
    assert p1["is_open"] is False


# ── 4. 3-Way Match, Operator Attestation, Dynamic Invalidation & Legacy Safety ──

def test_pre_send_match_attestation_invalidation_and_send_gate(db_ctx):
    db = db_ctx["db"]
    mgr_user = db_ctx["manager"]
    imp = _make_import_file(db, "IMP-D17-ENF", enforced=True)
    ctx = _seed_complete_package(db, imp, invoice_amount=10000.0, swift_amount=10000.0)
    form4 = ctx["form4"]
    payment = ctx["payment"]
    inv_ver = ctx["invoice_version"]

    bdoc = BankingDocumentSession(
        bank_doc_code="BDOC-D17-ENF",
        doc_type="Form 4",
        import_file_id=imp.import_file_id,
        bank_name="CIB Egypt",
        amount=10000.0,
        currency_code="USD",
        request_date=date(2026, 12, 10),
        status="Draft",
        is_active=True,
    )
    db.add(bdoc)
    db.commit()

    match = attestation_service.evaluate_pre_send_match(db, imp.import_file_id)
    assert match["is_matched"] is True
    assert match["can_attest"] is True
    assert match["can_send_to_bank"] is False

    # Confirm checkbox required
    with pytest.raises(HTTPException) as exc_conf:
        attestation_service.record_pre_send_attestation_service(
            db,
            imp.import_file_id,
            Form4PreSendAttestationRequest(paper_vs_nafeza_confirmed=False),
            operator_username="d17_operator",
        )
    assert exc_conf.value.status_code == 422

    # Send blocked without attestation on enforced file
    svc = BankForm4Service(db)
    with pytest.raises(HTTPException) as exc_no_att:
        svc.update_nafeza_transmission(
            form4.form4_id,
            NafezaTransmissionUpdate(version=form4.version, nafeza_transmission_status="TRANSMITTED"),
            current_user="d17_operator",
        )
    assert exc_no_att.value.status_code == 409
    assert exc_no_att.value.detail["code"] == "FORM4_D17_ATTESTATION_REQUIRED"

    # BankingDocumentSession send transition also blocked
    with pytest.raises(HTTPException) as exc_bdoc_no_att:
        update_banking_document_service(
            db,
            bdoc.bank_doc_id,
            BankingDocumentUpdate(version=bdoc.version, status="Submitted to Bank"),
            user="d17_operator",
        )
    assert exc_bdoc_no_att.value.status_code == 409

    # Record valid attestation -> superseding check
    att1 = attestation_service.record_pre_send_attestation_service(
        db,
        imp.import_file_id,
        Form4PreSendAttestationRequest(paper_vs_nafeza_confirmed=True, form4_id=form4.form4_id, notes="First check"),
        operator_username="d17_operator",
    )
    att2 = attestation_service.record_pre_send_attestation_service(
        db,
        imp.import_file_id,
        Form4PreSendAttestationRequest(paper_vs_nafeza_confirmed=True, form4_id=form4.form4_id, notes="Re-verified"),
        operator_username="d17_operator",
    )
    db.expire_all()
    row1 = db.query(Form4PreSendAttestation).filter_by(attestation_id=att1["attestation_id"]).one()
    row2 = db.query(Form4PreSendAttestation).filter_by(attestation_id=att2["attestation_id"]).one()
    assert row1.status == "INVALIDATED"
    assert row1.invalidated_reason == "SUPERSEDED_BY_NEW_ATTESTATION"
    assert row2.status == "ACTIVE"

    # 1) Nafeza field drift -> GET never mutates DB; send persists INVALIDATED and blocks
    imp = db.query(ImportFile).filter_by(import_file_id=imp.import_file_id).one()
    imp.acid_number = "9999999999999999999"
    db.commit()

    read_att = attestation_service.get_pre_send_attestation_service(db, imp.import_file_id)
    assert read_att["has_valid_attestation"] is False
    assert read_att["attestation"]["invalidated_dynamically"] is True
    db.expire_all()
    assert db.query(Form4PreSendAttestation).filter_by(attestation_id=att2["attestation_id"]).one().status == "ACTIVE"

    # Also verify no orphaned AuditLog override committed on rejected send
    audit_before = db.query(AuditLog).count()
    with pytest.raises(HTTPException) as exc_drift_naf:
        svc.update_nafeza_transmission(
            form4.form4_id,
            NafezaTransmissionUpdate(
                version=form4.version,
                nafeza_transmission_status="TRANSMITTED",
                override_exception=True,
                exception_reason="Attempting override with stale attestation",
            ),
            current_user=mgr_user.username,
            actor=mgr_user,
        )
    assert exc_drift_naf.value.status_code == 409
    assert exc_drift_naf.value.detail["code"] == "FORM4_D17_ATTESTATION_INVALIDATED"
    assert db.query(AuditLog).count() == audit_before
    db.expire_all()
    row2 = db.query(Form4PreSendAttestation).filter_by(attestation_id=att2["attestation_id"]).one()
    assert row2.status == "INVALIDATED"
    assert row2.invalidated_reason == "FINGERPRINT_CHANGED"

    # 2) Re-attest, then attachment sha256_hash drift invalidates & blocks
    att3 = attestation_service.record_pre_send_attestation_service(
        db,
        imp.import_file_id,
        Form4PreSendAttestationRequest(paper_vs_nafeza_confirmed=True, form4_id=form4.form4_id),
        operator_username="d17_operator",
    )
    inv_ver = db.query(ShipmentDocumentVersion).filter_by(version_id=inv_ver.version_id).one()
    inv_ver.sha256_hash = "f" * 64
    db.commit()
    with pytest.raises(HTTPException) as exc_drift_att:
        svc.advance_form4(form4.form4_id, Form4AdvanceRequest(version=form4.version, target_status="TRANSMITTED"), current_user="d17_operator")
    assert exc_drift_att.value.status_code == 409
    db.expire_all()
    assert db.query(Form4PreSendAttestation).filter_by(attestation_id=att3["attestation_id"]).one().status == "INVALIDATED"

    # 3) Re-attest, then SWIFT drift invalidates & blocks
    att4 = attestation_service.record_pre_send_attestation_service(
        db,
        imp.import_file_id,
        Form4PreSendAttestationRequest(paper_vs_nafeza_confirmed=True, form4_id=form4.form4_id),
        operator_username="d17_operator",
    )
    payment = db.query(PaymentRequestSession).filter_by(payment_id=payment.payment_id).one()
    payment.swift_reference_no = "SWFT-D17-CHANGED"
    db.commit()
    with pytest.raises(HTTPException) as exc_drift_sw:
        update_banking_document_service(
            db,
            bdoc.bank_doc_id,
            BankingDocumentUpdate(version=bdoc.version, status="Submitted to Bank"),
            user="d17_operator",
        )
    assert exc_drift_sw.value.status_code == 409
    db.expire_all()
    assert db.query(Form4PreSendAttestation).filter_by(attestation_id=att4["attestation_id"]).one().status == "INVALIDATED"

    # 4) Clean re-attest -> send succeeds on both BankingDocumentSession and BankForm4Record
    attestation_service.record_pre_send_attestation_service(
        db,
        imp.import_file_id,
        Form4PreSendAttestationRequest(paper_vs_nafeza_confirmed=True, form4_id=form4.form4_id),
        operator_username="d17_operator",
    )
    sent_bdoc = update_banking_document_service(
        db, bdoc.bank_doc_id, BankingDocumentUpdate(version=bdoc.version, status="Submitted to Bank"), user="d17_operator"
    )
    assert sent_bdoc.status == "Submitted to Bank"
    sent_f4 = svc.advance_form4(
        form4.form4_id, Form4AdvanceRequest(version=form4.version, target_status="TRANSMITTED"), current_user="d17_operator"
    )
    assert sent_f4.nafeza_transmission_status == "TRANSMITTED"


def test_authorized_supplier_invoice_swift_exception_permits_attestation(db_ctx):
    db = db_ctx["db"]
    imp = _make_import_file(db, "IMP-D17-SWEXC", enforced=True, estimated_cost=10000.0)
    _seed_complete_package(db, imp, invoice_amount=10000.0, swift_amount=8500.0)

    # Without authorized exception -> blocked
    blocked_match = attestation_service.evaluate_pre_send_match(db, imp.import_file_id)
    assert blocked_match["is_matched"] is False
    with pytest.raises(HTTPException) as exc_blk:
        attestation_service.record_pre_send_attestation_service(
            db,
            imp.import_file_id,
            Form4PreSendAttestationRequest(paper_vs_nafeza_confirmed=True),
            operator_username="d17_operator",
        )
    assert exc_blk.value.status_code == 422

    # Add Batch 1 authorized SupplierInvoiceSwiftException
    inv = SupplierInvoice(
        import_file_id=imp.import_file_id,
        supplier_id=1,
        invoice_role="FINAL",
        invoice_number="INV-D17-EXC",
        normalized_invoice_number="INVD17EXC",
        invoice_date=date(2026, 12, 5),
        currency_code="USD",
        computed_total_fx=10000.0,
        approval_status="DRAFT",
        created_by="d17_operator",
        is_active=True,
    )
    db.add(inv)
    db.flush()
    db.add(
        SupplierInvoiceSwiftException(
            invoice_id=inv.invoice_id,
            import_file_id=imp.import_file_id,
            invoice_amount_fx=10000.0,
            swift_amount_fx=8500.0,
            difference_fx=1500.0,
            currency_code="USD",
            reason="Supplier agreed to carry remaining balance",
            attachment_path="uploads/swift_exc/test.pdf",
            invoice_created_by="d17_operator",
            approved_by="d17_manager",
            approved_at=datetime.now(timezone.utc),
            is_active=True,
        )
    )
    db.commit()

    allowed_match = attestation_service.evaluate_pre_send_match(db, imp.import_file_id)
    assert allowed_match["is_matched"] is True
    assert allowed_match["swift_exception_authorized"] is True
    att = attestation_service.record_pre_send_attestation_service(
        db,
        imp.import_file_id,
        Form4PreSendAttestationRequest(paper_vs_nafeza_confirmed=True),
        operator_username="d17_operator",
    )
    assert att["is_valid"] is True


def test_legacy_unenforced_file_remains_unblocked_without_attestation(db_ctx):
    db = db_ctx["db"]
    imp = _make_import_file(db, "IMP-D17-LEGACY", enforced=False)
    ctx = _seed_complete_package(db, imp, invoice_amount=5000.0, swift_amount=5000.0)
    form4 = ctx["form4"]
    bdoc = BankingDocumentSession(
        bank_doc_code="BDOC-D17-LEG",
        doc_type="Form 4",
        import_file_id=imp.import_file_id,
        bank_name="CIB Egypt",
        amount=5000.0,
        currency_code="USD",
        request_date=date(2026, 12, 10),
        status="Draft",
        is_active=True,
    )
    db.add(bdoc)
    db.commit()

    sent_bdoc = update_banking_document_service(
        db, bdoc.bank_doc_id, BankingDocumentUpdate(version=bdoc.version, status="Submitted to Bank"), user="d17_operator"
    )
    assert sent_bdoc.status == "Submitted to Bank"
    sent_f4 = BankForm4Service(db).advance_form4(
        form4.form4_id, Form4AdvanceRequest(version=form4.version, target_status="TRANSMITTED"), current_user="d17_operator"
    )
    assert sent_f4.nafeza_transmission_status == "TRANSMITTED"


# ── 5. ON DELETE SET NULL FKs & DB CHECK Constraints ──

def test_on_delete_set_null_and_check_constraints(db_ctx):
    db = db_ctx["db"]
    imp = _make_import_file(db, "IMP-D17-FK")
    f4 = BankForm4Record(
        import_file_id=imp.import_file_id,
        import_file_code=imp.import_file_code,
        bank_name="CIB Egypt",
        currency="USD",
        fx_amount=1000.0,
        is_active=True,
    )
    bdoc = BankingDocumentSession(
        bank_doc_code="BDOC-D17-FK",
        doc_type="Form 4",
        import_file_id=imp.import_file_id,
        bank_name="CIB Egypt",
        amount=1000.0,
        currency_code="USD",
        request_date=date(2026, 12, 10),
        status="Draft",
        is_active=True,
    )
    db.add_all([f4, bdoc])
    db.flush()

    pause = Form4SlaPause(
        import_file_id=imp.import_file_id,
        bank_doc_id=bdoc.bank_doc_id,
        form4_id=f4.form4_id,
        pause_start_date=date(2026, 12, 10),
        reason="Waiting docs",
        created_by="d17_operator",
        updated_by="d17_operator",
    )
    att = Form4PreSendAttestation(
        import_file_id=imp.import_file_id,
        bank_doc_id=bdoc.bank_doc_id,
        form4_id=f4.form4_id,
        operator_username="d17_operator",
        package_fingerprint="a" * 64,
        file_fingerprints_json={},
        status="ACTIVE",
        created_by="d17_operator",
        updated_by="d17_operator",
    )
    db.add_all([pause, att])
    db.commit()

    # Delete parent rows via SQL to trigger ON DELETE SET NULL
    db.execute(text("DELETE FROM banking_document_sessions WHERE bank_doc_id = :id"), {"id": bdoc.bank_doc_id})
    db.execute(text("DELETE FROM bank_form4_records WHERE form4_id = :id"), {"id": f4.form4_id})
    db.commit()
    db.expire_all()

    p_after = db.query(Form4SlaPause).filter_by(pause_id=pause.pause_id).one()
    a_after = db.query(Form4PreSendAttestation).filter_by(attestation_id=att.attestation_id).one()
    assert p_after.bank_doc_id is None and p_after.form4_id is None
    assert a_after.bank_doc_id is None and a_after.form4_id is None

    # DB CHECK constraint on pause date range
    db.add(
        Form4SlaPause(
            import_file_id=imp.import_file_id,
            pause_start_date=date(2026, 12, 15),
            pause_end_date=date(2026, 12, 10),
            reason="Invalid",
            created_by="op",
            updated_by="op",
        )
    )
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


# ── 6. Alembic Roundtrip (upgrade -> double-upgrade -> CHECKs -> downgrade -> re-upgrade) ──

def test_alembic_d17_roundtrip(tmp_path):
    db_file = tmp_path / "d17_roundtrip.db"
    db_url = f"sqlite:///{db_file.as_posix()}"

    # Bootstrap schema at b8c0d2e4f6a9 without the 3 new tables
    engine = create_engine(db_url)
    Base.metadata.create_all(engine)
    engine.dispose()

    conn = sqlite3.connect(db_file)
    for tbl in ("form4_pre_send_attestations", "form4_sla_pauses", "cairo_bank_holidays"):
        conn.execute(f"DROP TABLE IF EXISTS {tbl}")
    conn.execute("CREATE TABLE IF NOT EXISTS alembic_version (version_num VARCHAR(32) NOT NULL)")
    conn.execute("DELETE FROM alembic_version")
    conn.execute("INSERT INTO alembic_version (version_num) VALUES ('b8c0d2e4f6a9')")
    conn.commit()
    conn.close()

    cfg = Config(str(REPO_ROOT / "alembic.ini"))
    cfg.attributes["configure_logger"] = False
    cfg.attributes["url"] = db_url
    cfg.set_main_option("script_location", str(REPO_ROOT / "alembic"))

    # Upgrade + idempotent double-upgrade
    command.upgrade(cfg, "c9d1e3f5a7b0")
    command.upgrade(cfg, "c9d1e3f5a7b0")

    conn = sqlite3.connect(db_file)
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"cairo_bank_holidays", "form4_sla_pauses", "form4_pre_send_attestations"}.issubset(tables)
    assert conn.execute("SELECT COUNT(*) FROM cairo_bank_holidays").fetchone()[0] == 0
    assert conn.execute("SELECT version_num FROM alembic_version").fetchone()[0] == "c9d1e3f5a7b0"

    # Verify CHECK constraints enforced in migrated SQLite schema
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO cairo_bank_holidays (holiday_date, name_ar, name_en, verification_status, is_active, created_at, created_by, updated_at, updated_by) "
            "VALUES ('2026-12-20', 'x', 'x', 'INVALID', 1, '2026-12-20', 'sys', '2026-12-20', 'sys')"
        )
    conn.close()

    # Downgrade -> verify dropped -> re-upgrade
    command.downgrade(cfg, "b8c0d2e4f6a9")
    conn = sqlite3.connect(db_file)
    tables_down = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert "cairo_bank_holidays" not in tables_down
    assert "form4_sla_pauses" not in tables_down
    assert "form4_pre_send_attestations" not in tables_down
    assert conn.execute("SELECT version_num FROM alembic_version").fetchone()[0] == "b8c0d2e4f6a9"
    conn.close()

    command.upgrade(cfg, "c9d1e3f5a7b0")
    conn = sqlite3.connect(db_file)
    assert conn.execute("SELECT version_num FROM alembic_version").fetchone()[0] == "c9d1e3f5a7b0"
    conn.close()


# ── 7. Independent Review Regressions (HIGH #1..#3, MEDIUM #4, LOW #8 & #10) ──

def test_swift_exception_requires_active_invoice_matching_currency_and_diff(db_ctx):
    db = db_ctx["db"]
    imp = _make_import_file(db, "IMP-D17-EXCTIGHT", enforced=True, estimated_cost=10000.0)
    ctx = _seed_complete_package(db, imp, invoice_amount=10000.0, swift_amount=8500.0)
    recon = ctx["recon"]

    # Create active Invoice A and inactive Invoice B
    inv_active = SupplierInvoice(
        import_file_id=imp.import_file_id,
        supplier_id=1,
        invoice_role="FINAL",
        invoice_number="INV-A-ACT",
        normalized_invoice_number="INVAACT",
        invoice_date=date(2026, 12, 5),
        currency_code="USD",
        computed_total_fx=10000.0,
        approval_status="DRAFT",
        created_by="d17_operator",
        is_active=True,
    )
    inv_inactive = SupplierInvoice(
        import_file_id=imp.import_file_id,
        supplier_id=1,
        invoice_role="FINAL",
        invoice_number="INV-B-INACT",
        normalized_invoice_number="INVBINACT",
        invoice_date=date(2026, 12, 5),
        currency_code="USD",
        computed_total_fx=10000.0,
        approval_status="DRAFT",
        created_by="d17_operator",
        is_active=False,
    )
    db.add_all([inv_active, inv_inactive])
    db.flush()

    # Wrong diff (500 vs 1500) does NOT authorize
    exc_wrong_diff = SupplierInvoiceSwiftException(
        invoice_id=inv_active.invoice_id,
        import_file_id=imp.import_file_id,
        invoice_amount_fx=10000.0,
        swift_amount_fx=9500.0,
        difference_fx=500.0,
        currency_code="USD",
        reason="Small old diff",
        attachment_path="uploads/swift_exc/old.pdf",
        invoice_created_by="d17_operator",
        approved_by="d17_manager",
        approved_at=datetime.now(timezone.utc),
        is_active=True,
    )
    # Matching diff (1500) but wrong currency (EUR vs USD) does NOT authorize
    exc_wrong_ccy = SupplierInvoiceSwiftException(
        invoice_id=inv_active.invoice_id,
        import_file_id=imp.import_file_id,
        invoice_amount_fx=10000.0,
        swift_amount_fx=8500.0,
        difference_fx=1500.0,
        currency_code="EUR",
        reason="Wrong currency",
        attachment_path="uploads/swift_exc/eur.pdf",
        invoice_created_by="d17_operator",
        approved_by="d17_manager",
        approved_at=datetime.now(timezone.utc),
        is_active=True,
    )
    # Matching diff & currency on an INACTIVE parent invoice does NOT authorize
    exc_inactive_inv = SupplierInvoiceSwiftException(
        invoice_id=inv_inactive.invoice_id,
        import_file_id=imp.import_file_id,
        invoice_amount_fx=10000.0,
        swift_amount_fx=8500.0,
        difference_fx=1500.0,
        currency_code="USD",
        reason="Inactive invoice parent",
        attachment_path="uploads/swift_exc/inact.pdf",
        invoice_created_by="d17_operator",
        approved_by="d17_manager",
        approved_at=datetime.now(timezone.utc),
        is_active=True,
    )
    # Wrong sign (overpayment/surplus exception -1500 vs shortfall live_diff -1500) MUST NOT authorize
    exc_wrong_sign = SupplierInvoiceSwiftException(
        invoice_id=inv_active.invoice_id,
        import_file_id=imp.import_file_id,
        invoice_amount_fx=10000.0,
        swift_amount_fx=11500.0,
        difference_fx=-1500.0,
        currency_code="USD",
        reason="Opposite sign surplus exception",
        attachment_path="uploads/swift_exc/neg.pdf",
        invoice_created_by="d17_operator",
        approved_by="d17_manager",
        approved_at=datetime.now(timezone.utc),
        is_active=True,
    )
    db.add_all([exc_wrong_diff, exc_wrong_ccy, exc_inactive_inv, exc_wrong_sign])
    db.commit()

    m_blocked = attestation_service.evaluate_pre_send_match(db, imp.import_file_id)
    assert m_blocked["swift_exception_authorized"] is False
    assert m_blocked["is_matched"] is False

    # Add matching active exception (active invoice, USD, diff=1500) -> NOW authorized
    exc_ok = SupplierInvoiceSwiftException(
        invoice_id=inv_active.invoice_id,
        import_file_id=imp.import_file_id,
        invoice_amount_fx=10000.0,
        swift_amount_fx=8500.0,
        difference_fx=1500.0,
        currency_code="USD",
        reason="Exact match exception",
        attachment_path="uploads/swift_exc/ok.pdf",
        invoice_created_by="d17_operator",
        approved_by="d17_manager",
        approved_at=datetime.now(timezone.utc),
        is_active=True,
    )
    db.add(exc_ok)
    db.commit()

    m_ok = attestation_service.evaluate_pre_send_match(db, imp.import_file_id)
    assert m_ok["swift_exception_authorized"] is True
    assert m_ok["is_matched"] is True

    att = attestation_service.record_pre_send_attestation_service(
        db,
        imp.import_file_id,
        Form4PreSendAttestationRequest(paper_vs_nafeza_confirmed=True),
        operator_username="d17_operator",
    )
    fp_before = att["package_fingerprint"]

    # Editing invoice amount drifts canonical fingerprint and invalidates attestation
    recon.total_invoice_amount = 10200.0
    db.commit()
    m_after = attestation_service.evaluate_pre_send_match(db, imp.import_file_id)
    assert m_after["package_fingerprint"] != fp_before
    assert m_after["active_attestation"]["invalidated_dynamically"] is True


def test_six_sibling_send_paths_enforced_and_legacy_compatible(db_ctx):
    from modules.bank_form4.schemas import BankForm4Create, BankForm4Update
    from modules.import_documentation.banking_document_service import (
        create_banking_document_service,
        receive_banking_document_service,
    )
    from modules.import_documentation.schemas import BankingDocumentCreate
    from modules.import_files.import_file_lifecycle_service import update_import_file_service
    from modules.import_files.schemas import ImportFileUpdate

    db = db_ctx["db"]
    svc = BankForm4Service(db)
    mgr = db_ctx["manager"]

    # Enforced file with complete package & NO attestation -> all 6 paths MUST block (409).
    imp_enf = _make_import_file(db, "IMP-D17-6PATHS-ENF", enforced=True)
    ctx_enf = _seed_complete_package(db, imp_enf, invoice_amount=10000.0, swift_amount=10000.0)
    f4_enf = ctx_enf["form4"]

    # 1) BankForm4Service.create_record in TRANSMITTED
    with pytest.raises(HTTPException) as e1:
        svc.create_record(
            BankForm4Create(
                import_file_id=imp_enf.import_file_id,
                bank_name="CIB Egypt",
                financing_mode="CAD",
                currency="USD",
                fx_amount=10000.0,
                nafeza_transmission_status="TRANSMITTED",
            ),
            current_user="d17_operator",
        )
    assert e1.value.status_code == 409

    # 2) BankForm4Service.update_record -> TRANSMITTED
    with pytest.raises(HTTPException) as e2:
        svc.update_record(
            f4_enf.form4_id,
            BankForm4Update(nafeza_transmission_status="TRANSMITTED"),
            current_user="d17_operator",
        )
    assert e2.value.status_code == 409

    # 3) create_banking_document_service directly in Received state
    with pytest.raises(HTTPException) as e3:
        create_banking_document_service(
            db,
            BankingDocumentCreate(
                doc_type="Form 4",
                import_file_id=imp_enf.import_file_id,
                bank_name="CIB Egypt",
                doc_reference_number="F4-DIRECT-999",
                amount=10000.0,
                currency_code="USD",
                request_date=date(2026, 12, 10),
                received_date=date(2026, 12, 12),
            ),
            user="d17_operator",
        )
    assert e3.value.status_code == 409

    # Create valid Requested Form 4 session for paths 4 & 5
    bdoc_enf = create_banking_document_service(
        db,
        BankingDocumentCreate(
            doc_type="Form 4",
            import_file_id=imp_enf.import_file_id,
            bank_name="CIB Egypt",
            amount=10000.0,
            currency_code="USD",
            request_date=date(2026, 12, 10),
        ),
        user="d17_operator",
    )

    # 4) update_banking_document_service auto-flip via received_date + non-PENDING ref (no status field)
    with pytest.raises(HTTPException) as e4:
        update_banking_document_service(
            db,
            bdoc_enf.bank_doc_id,
            BankingDocumentUpdate(
                received_date=date(2026, 12, 12),
                doc_reference_number="F4-AUTOFLIP-1",
            ),
            user="d17_operator",
        )
    assert e4.value.status_code == 409

    # 4b) explicit null on NOT NULL doc_reference_number/request_date MUST still run gates (no bypass)
    bdoc_enf_row = db.query(BankingDocumentSession).filter_by(bank_doc_id=bdoc_enf.bank_doc_id).first()
    bdoc_enf_row.doc_reference_number = "F4-EXISTING-REF"
    db.commit()
    with pytest.raises(HTTPException) as e4b:
        update_banking_document_service(
            db,
            bdoc_enf.bank_doc_id,
            BankingDocumentUpdate.model_validate({
                "received_date": "2026-12-12",
                "doc_reference_number": None,
                "request_date": None,
            }),
            user="d17_operator",
        )
    assert e4b.value.status_code == 409
    bdoc_enf_row.doc_reference_number = "PENDING"
    db.commit()

    # 4c) whitespace/lowercase " pending " stays Requested (does not auto-flip to Received in repo)
    imp_ws = _make_import_file(db, "IMP-D17-WS-PENDING", enforced=True)
    bdoc_pending_ws = create_banking_document_service(
        db,
        BankingDocumentCreate(
            doc_type="Form 4",
            import_file_id=imp_ws.import_file_id,
            bank_name="CIB Egypt",
            doc_reference_number=" pending ",
            amount=10000.0,
            currency_code="USD",
            request_date=date(2026, 12, 10),
        ),
        user="d17_operator",
    )
    assert bdoc_pending_ws.status == "Requested"
    bdoc_pending_ws = update_banking_document_service(
        db,
        bdoc_pending_ws.bank_doc_id,
        BankingDocumentUpdate(version=bdoc_pending_ws.version, received_date=date(2026, 12, 12)),
        user="d17_operator",
    )
    assert bdoc_pending_ws.status == "Requested"

    # 5) receive_banking_document_service -> Received
    with pytest.raises(HTTPException) as e5:
        receive_banking_document_service(
            db,
            bdoc_enf.bank_doc_id,
            form4_number="F4-RECV-1",
            received_date=date(2026, 12, 12),
            user="d17_operator",
            expected_version=bdoc_enf.version,
        )
    assert e5.value.status_code == 409

    # 6) update_import_file_service setting form4_no / form4_received_date
    with pytest.raises(HTTPException) as e6:
        update_import_file_service(
            db,
            imp_enf.import_file_id,
            ImportFileUpdate(form4_no="F4-IF-BYPASS-1", version=imp_enf.version),
            actor=mgr,
        )
    assert e6.value.status_code == 409

    # Legacy file (form4_classification_enforced=False) -> all sibling paths stay compatible!
    imp_leg = _make_import_file(db, "IMP-D17-6PATHS-LEG", enforced=False)
    _seed_complete_package(db, imp_leg, invoice_amount=5000.0, swift_amount=5000.0)
    bdoc_leg = create_banking_document_service(
        db,
        BankingDocumentCreate(
            doc_type="Form 4",
            import_file_id=imp_leg.import_file_id,
            bank_name="CIB Egypt",
            doc_reference_number="F4-LEG-DIRECT",
            amount=5000.0,
            currency_code="USD",
            request_date=date(2026, 12, 10),
            received_date=date(2026, 12, 12),
        ),
        user="d17_operator",
    )
    assert bdoc_leg.status == "Received"
    upd_leg = update_import_file_service(
        db,
        imp_leg.import_file_id,
        ImportFileUpdate(form4_no="F4-LEG-IF-1", version=imp_leg.version),
        actor=mgr,
    )
    assert upd_leg.form4_no == "F4-LEG-IF-1"


def test_alert_sweep_skips_soft_deleted_file_and_ignores_awaiting_bank_draft(db_ctx):
    db = db_ctx["db"]

    # Soft-deleted file with active BankForm4Record -> MUST NOT abort sweep
    deleted_imp = _make_import_file(db, "IMP-D17-DEL", form4_request_date=date(2026, 12, 1))
    db.add(
        BankForm4Record(
            import_file_id=deleted_imp.import_file_id,
            import_file_code=deleted_imp.import_file_code,
            bank_name="NBE",
            currency="USD",
            fx_amount=1000.0,
            nafeza_transmission_status="TRANSMITTED",
            is_active=True,
        )
    )
    deleted_imp.is_active = False

    # Draft AWAITING_BANK BankForm4Record created 10+ business days ago with NO submission date -> NOT_SUBMITTED
    draft_imp = _make_import_file(db, "IMP-D17-DRAFT-WAIT")
    db.add(
        BankForm4Record(
            import_file_id=draft_imp.import_file_id,
            import_file_code=draft_imp.import_file_code,
            bank_name="NBE",
            currency="USD",
            fx_amount=1000.0,
            nafeza_transmission_status="AWAITING_BANK",
            form4_issue_date=date(2026, 12, 1),
            created_at=datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc),
            is_active=True,
        )
    )

    # Active breached file -> MUST emit alert cleanly
    active_imp = _make_import_file(db, "IMP-D17-ACT-BR", form4_request_date=date(2026, 12, 1))
    db.commit()

    draft_st = sla_service.get_form4_sla_status_service(
        db, draft_imp.import_file_id, as_of_date=date(2026, 12, 17)
    )
    assert draft_st["status"] == "NOT_SUBMITTED"
    assert draft_st["net_elapsed_days"] == 0

    sweep = sla_service.check_form4_sla_alerts_service(db, as_of_date=date(2026, 12, 17))
    assert sweep["breached_count"] == 1
    assert sweep["alerts_created"] == 1
    assert sweep["breached_files"][0]["import_file_id"] == active_imp.import_file_id


def test_explicit_form4_id_does_not_silently_fallback(db_ctx):
    db = db_ctx["db"]
    imp1 = _make_import_file(db, "IMP-D17-F4-1")
    imp2 = _make_import_file(db, "IMP-D17-F4-2")
    ctx2 = _seed_complete_package(db, imp2, invoice_amount=5000.0, swift_amount=5000.0)
    other_f4 = ctx2["form4"]

    with pytest.raises(HTTPException) as exc_404:
        attestation_service.evaluate_pre_send_match(db, imp1.import_file_id, form4_id=999999)
    assert exc_404.value.status_code == 404

    with pytest.raises(HTTPException) as exc_422:
        attestation_service.evaluate_pre_send_match(db, imp1.import_file_id, form4_id=other_f4.form4_id)
    assert exc_422.value.status_code == 422
    assert exc_422.value.detail["code"] == "FORM4_D17_SLA_LINK_MISMATCH"
