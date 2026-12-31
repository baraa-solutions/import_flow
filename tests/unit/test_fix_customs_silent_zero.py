"""
Regression tests for FIX-CUSTOMS-SILENT-ZERO:
- Prevent Nafeza claim number alone from stamping actual_duty_source='NAFEZA_ACTUAL'
  while actual_duty_total remains at default 0.0.
- Reject conflicting zero actual_duty_total (0.0 or None) under NAFEZA_ACTUAL when
  total_duty_payable, duty_paid_amount, or any of the 7 components is positive (409
  CC_ACTUAL_DUTY_ZERO_CONFLICT) in:
  * register_customs_declaration_46_service
  * record_duty_payment_request_service
  * reconcile_duty_components_service (NULL -> NAFEZA_ACTUAL upgrade with actual_duty_total=0)
  * aggregate_customs_invoices / approve_actual_landed_cost_service (settlement)
- Preserve true customs exemptions (explicit actual_duty_total=0.0 with all totals/components 0.0).
- Prove CAS optimistic concurrency with two independent SQLite sessions where session_a
  commits an updated_at bump without changing any component column.
"""

from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import main  # noqa: F401 - register all ORM models
from database.database import Base
from modules.audit_logs.model import AuditLog
from modules.currencies.model import Currency
from modules.customs_clearance.model import CustomsClearanceRecord
from modules.customs_clearance.schemas import (
    CustomsDeclaration46Submit,
    DutyComponentsReconcileSubmit,
    DutyPaymentRequestSubmit,
)
from modules.customs_clearance.service import (
    reconcile_duty_components_service,
    record_duty_payment_request_service,
    register_customs_declaration_46_service,
)
from modules.financial_settlement.schemas import ApproveActualLandedCostRequest
from modules.financial_settlement.service import approve_actual_landed_cost_service
from modules.financial_settlement.validators import SETTLEMENT_CUSTOMS_COMPONENTS_INCOMPLETE
from modules.import_companies.model import ImportCompany
from modules.import_files.model import ImportFile
from modules.incoterms.model import Incoterm
from modules.projects.model import Project
from modules.purchase_orders.model import POLineItem, PurchaseOrder
from modules.suppliers.model import Supplier


ZERO_CONFLICT_CODE = "CC_ACTUAL_DUTY_ZERO_CONFLICT"


@pytest.fixture()
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


def _seed_settled_file(db, *, code: str = "IMP-SZ-001") -> ImportFile:
    if db.query(ImportCompany).filter_by(company_id=1).first() is None:
        db.add(
            ImportCompany(
                company_id=1,
                importer_name="Sorour Zero Guard Co",
                vat_id="100-200-300",
                registration_number="REG-SZ",
                address="Cairo",
                country="Egypt",
                importer_id="IMP-CO-SZ",
                importer_id_expiry=date(2029, 1, 1),
                vat_id_expiry=date(2029, 1, 1),
                registration_expiry=date(2029, 1, 1),
                is_active=True,
            )
        )
    if db.query(Supplier).filter_by(supplier_id=1).first() is None:
        db.add(
            Supplier(
                supplier_id=1,
                supplier_code="SUP-SZ-1",
                company_name="Supplier SZ",
                supplier_type="Manufacturer",
                registration_type="CargoX",
                foreign_exporter_id="IT-SZ-1",
                foreign_exporter_country="Italy",
                foreign_exporter_country_code="IT",
                address="Bologna",
                is_active=True,
            )
        )
    if db.query(Incoterm).filter_by(incoterm_id=1).first() is None:
        db.add(Incoterm(incoterm_id=1, incoterm_code="CIF", incoterm_name="Cost Insurance Freight", is_active=True))
    if db.query(Currency).filter_by(currency_id=1).first() is None:
        db.add(Currency(currency_id=1, currency_code="EGP", currency_name="Egyptian Pound", currency_symbol="EGP", is_base_currency=True, is_active=True))
    if db.query(Project).filter_by(project_id=1).first() is None:
        db.add(
            Project(
                project_id=1,
                project_code="PRJ-SZ-1",
                project_name="SZ Project",
                project_owner="Ops",
                company_id=1,
                supplier_id=1,
                incoterm_id=1,
                is_active=True,
            )
        )
    db.flush()

    imp = ImportFile(
        import_file_code=code,
        company_id=1,
        company_name="Sorour Zero Guard Co",
        supplier_id=1,
        supplier_name="Supplier SZ",
        status="Under Customs Clearance",
        financial_settlement_status="INVOICES_SETTLED",
        is_active=True,
    )
    db.add(imp)
    db.flush()

    po = PurchaseOrder(
        po_number=f"PO-{code}",
        import_file_id=imp.import_file_id,
        company_id=1,
        supplier_id=1,
        project_id=1,
        incoterm_id=1,
        currency_id=1,
        total_amount_fob=10000.0,
        fulfillment_status="OPEN",
        is_active=True,
    )
    db.add(po)
    db.flush()
    db.add(
        POLineItem(
            po_id=po.po_id,
            item_code="ITEM-SZ-1",
            main_description="SZ Item",
            quantity=10.0,
            unit_price=1000.0,
            total_price=10000.0,
        )
    )
    db.commit()
    db.refresh(imp)
    return imp


def _approve(db, imp: ImportFile):
    return approve_actual_landed_cost_service(
        db,
        ApproveActualLandedCostRequest(import_file_id=imp.import_file_id),
        actor="sz_fin",
    )


def test_decl46_claim_only_with_total_payable_never_drops_duty_to_zero(db_session):
    imp = _seed_settled_file(db_session, code="IMP-SZ-D46-CLM")
    rec = register_customs_declaration_46_service(
        db_session,
        CustomsDeclaration46Submit(
            import_file_id=imp.import_file_id,
            declaration_46_no="D46-SZ-CLM",
            channel_type="Green Channel",
            customs_office_name="Alexandria",
            nafeza_claim_number="CLM-REF-ONLY",
            total_duty_payable=1000.0,
        ),
        user="broker",
    )
    # Claim number alone is a reference, NOT a verified Nafeza actual total
    assert rec.actual_duty_source != "NAFEZA_ACTUAL"
    # Settlement must NOT approve at 10000.0 (silently dropping 1000.0 EGP)
    with pytest.raises(HTTPException) as exc:
        _approve(db_session, imp)
    assert exc.value.status_code == 409
    assert exc.value.detail["code"] == SETTLEMENT_CUSTOMS_COMPONENTS_INCOMPLETE


def test_request_duty_payment_after_decl46_claim_only_keeps_duty_amount(db_session):
    imp = _seed_settled_file(db_session, code="IMP-SZ-REQ-CLM")
    d46 = register_customs_declaration_46_service(
        db_session,
        CustomsDeclaration46Submit(
            import_file_id=imp.import_file_id,
            declaration_46_no="D46-SZ-REQ",
            channel_type="Green Channel",
            customs_office_name="Alexandria",
            nafeza_claim_number="CLM-D46-REF",
        ),
        user="broker",
    )
    assert d46.actual_duty_source is None
    rec = record_duty_payment_request_service(
        db_session,
        DutyPaymentRequestSubmit(
            version=d46.version,
            import_file_id=imp.import_file_id,
            total_duty_payable=1000.0,
        ),
        user="broker",
    )
    assert rec.total_duty_payable == 1000.0
    assert rec.actual_duty_source is None
    res = _approve(db_session, imp)
    assert res.success is True
    assert res.actual_landed_cost_total_egp == 11000.0


@pytest.mark.parametrize(
    "extra",
    [
        {"total_duty_payable": 1000.0},
        {"import_duty_amount": 600.0, "vat_amount": 400.0},
    ],
)
def test_decl46_explicit_zero_actual_with_positive_amounts_rejected_409(db_session, extra):
    imp = _seed_settled_file(db_session, code=f"IMP-SZ-D46-Z-{len(extra)}")
    with pytest.raises(HTTPException) as exc:
        register_customs_declaration_46_service(
            db_session,
            CustomsDeclaration46Submit(
                import_file_id=imp.import_file_id,
                declaration_46_no="D46-SZ-ZCON",
                channel_type="Green Channel",
                customs_office_name="Alexandria",
                nafeza_claim_number="CLM-ZCON",
                actual_duty_total=0.0,
                **extra,
            ),
            user="broker",
        )
    assert exc.value.status_code == 409
    assert exc.value.detail["code"] == ZERO_CONFLICT_CODE


def test_request_duty_payment_after_nafeza_actual_zero_rejected_409(db_session):
    imp = _seed_settled_file(db_session, code="IMP-SZ-REQ-Z")
    rec = CustomsClearanceRecord(
        clearance_code="CLR-SZ-REQ-Z",
        import_file_id=imp.import_file_id,
        declaration_46_no="D46-SZ-REQ-Z",
        nafeza_claim_number="CLM-EXEMPT-Z",
        actual_duty_source="NAFEZA_ACTUAL",
        actual_duty_total=0.0,
        total_duty_payable=0.0,
        status="Under Customs Clearance",
        is_active=True,
    )
    db_session.add(rec)
    db_session.commit()

    with pytest.raises(HTTPException) as exc:
        record_duty_payment_request_service(
            db_session,
            DutyPaymentRequestSubmit(
                version=rec.version,
                import_file_id=imp.import_file_id,
                total_duty_payable=1000.0,
            ),
            user="broker",
        )
    assert exc.value.status_code == 409
    assert exc.value.detail["code"] == ZERO_CONFLICT_CODE
    db_session.refresh(rec)
    assert rec.total_duty_payable == 0.0


@pytest.mark.parametrize(
    "case_name,kwargs",
    [
        ("actual_zero_payable_pos", {"actual_duty_total": 0.0, "total_duty_payable": 1000.0}),
        ("actual_none_payable_pos", {"actual_duty_total": None, "total_duty_payable": 1000.0}),
        ("actual_zero_paid_pos", {"actual_duty_total": 0.0, "duty_paid_amount": 1000.0}),
        ("actual_zero_component_pos", {"actual_duty_total": 0.0, "import_duty_amount": 1000.0}),
    ],
)
def test_settlement_rejects_conflicting_nafeza_actual_zero_row(db_session, case_name, kwargs):
    imp = _seed_settled_file(db_session, code=f"IMP-SZ-{case_name[:12]}")
    db_session.add(
        CustomsClearanceRecord(
            clearance_code=f"CLR-SZ-{case_name[:12]}",
            import_file_id=imp.import_file_id,
            declaration_46_no="D46-SZ-CORR",
            nafeza_claim_number="CLM-SZ-CORR",
            actual_duty_source="NAFEZA_ACTUAL",
            status="Under Customs Clearance",
            is_active=True,
            **kwargs,
        )
    )
    db_session.commit()

    with pytest.raises(HTTPException) as exc:
        _approve(db_session, imp)
    assert exc.value.status_code == 409
    assert exc.value.detail["code"] == ZERO_CONFLICT_CODE


def test_reconcile_blocks_null_to_nafeza_actual_upgrade_when_actual_total_is_zero(db_session):
    imp = _seed_settled_file(db_session, code="IMP-SZ-REC-UPG")
    rec = CustomsClearanceRecord(
        clearance_code="CLR-SZ-REC-UPG",
        import_file_id=imp.import_file_id,
        declaration_46_no="D46-SZ-REC-UPG",
        sadad_number="SAD-SZ-99",
        actual_duty_source=None,
        actual_duty_total=0.0,
        total_duty_payable=1000.0,
        duty_paid_amount=1000.0,
        payment_status="Paid & Verified",
        status="Final Release Granted",
        is_active=True,
    )
    db_session.add(rec)
    db_session.commit()
    db_session.refresh(rec)

    payload = DutyComponentsReconcileSubmit(
        version=rec.version,
        import_duty_amount=600.0,
        vat_amount=400.0,
        reason="Upgrade source while actual_duty_total is still 0.0",
        confirm_nafeza_source=True,
        sadad_number="SAD-SZ-99",
    )
    with pytest.raises(HTTPException) as exc:
        reconcile_duty_components_service(db_session, rec.customs_clearance_id, payload, user="fin_sz")
    assert exc.value.status_code == 409
    assert exc.value.detail["code"] == ZERO_CONFLICT_CODE

    # Confirm source remained None and no AuditLog was emitted
    db_session.expire_all()
    after = db_session.get(CustomsClearanceRecord, rec.customs_clearance_id)
    assert after.actual_duty_source is None
    assert db_session.query(AuditLog).filter_by(action="DUTY_COMPONENTS_RECONCILED").count() == 0

    # Administrative legacy review keeps source=None and settles at 11000.0 cleanly
    admin_payload = DutyComponentsReconcileSubmit(
        version=after.version,
        import_duty_amount=600.0,
        vat_amount=400.0,
        reason="Verified legacy split without changing actual_duty_total",
        confirm_legacy_null_review=True,
    )
    reconciled = reconcile_duty_components_service(
        db_session, rec.customs_clearance_id, admin_payload, user="fin_sz"
    )
    assert reconciled.actual_duty_source is None
    res = _approve(db_session, imp)
    assert res.success is True
    assert res.actual_landed_cost_total_egp == 11000.0


def test_true_customs_exemption_explicit_zero_still_settles_cleanly(db_session):
    imp = _seed_settled_file(db_session, code="IMP-SZ-EXEMPT")
    rec = register_customs_declaration_46_service(
        db_session,
        CustomsDeclaration46Submit(
            import_file_id=imp.import_file_id,
            declaration_46_no="D46-SZ-EXEMPT",
            channel_type="Green Channel",
            customs_office_name="Alexandria",
            nafeza_claim_number="CLM-SZ-EXEMPT",
            import_duty_amount=0.0,
            vat_amount=0.0,
            total_duty_payable=0.0,
            actual_duty_total=0.0,
        ),
        user="broker",
    )
    assert rec.actual_duty_source == "NAFEZA_ACTUAL"
    assert rec.actual_duty_total == 0.0
    res = _approve(db_session, imp)
    assert res.success is True
    assert res.financial_settlement_status == "COST_ALLOCATED"
    assert res.actual_landed_cost_total_egp == 10000.0


def test_reconcile_cas_real_two_sessions_on_updated_at_bump(tmp_path):
    db_file = tmp_path / "cas_two_sessions.db"
    engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    # Seed record in setup session
    setup_db = SessionLocal()
    try:
        imp = _seed_settled_file(setup_db, code="IMP-SZ-CAS2")
        base_dt = datetime(2026, 12, 19, 10, 0, 0)
        rec = CustomsClearanceRecord(
            clearance_code="CLR-SZ-CAS2",
            import_file_id=imp.import_file_id,
            declaration_46_no="D46-SZ-CAS2",
            nafeza_claim_number="CLM-SZ-CAS2",
            actual_duty_source="NAFEZA_ACTUAL",
            actual_duty_total=1000.0,
            total_duty_payable=1000.0,
            duty_paid_amount=1000.0,
            payment_status="Paid & Verified",
            status="Final Release Granted",
            updated_at=base_dt,
            is_active=True,
        )
        setup_db.add(rec)
        setup_db.commit()
        rec_id = rec.customs_clearance_id
    finally:
        setup_db.close()

    session_a = SessionLocal()
    session_b = SessionLocal()
    try:
        # Both sessions observe the same initial updated_at
        row_a = session_a.get(CustomsClearanceRecord, rec_id)
        row_b = session_b.get(CustomsClearanceRecord, rec_id)
        seen_by_b = row_b.updated_at
        assert row_a.updated_at == seen_by_b

        # session_a bumps updated_at + notes (WITHOUT touching any component!) and commits
        bumped_dt = base_dt + timedelta(seconds=30)
        row_a.updated_at = bumped_dt
        row_a.notes = "winner session_a update"
        session_a.commit()

        # session_b tries to reconcile with its stale expected_updated_at -> 409 RECORD_VERSION_CONFLICT
        with pytest.raises(HTTPException) as exc:
            reconcile_duty_components_service(
                session_b,
                rec_id,
                DutyComponentsReconcileSubmit(
                    version=row_b.version,
                    import_duty_amount=600.0,
                    vat_amount=400.0,
                    reason="stale writer session_b",
                    expected_updated_at=seen_by_b,
                ),
                user="fin_b",
            )
        assert exc.value.status_code == 409
        assert exc.value.detail["code"] == "RECORD_VERSION_CONFLICT"

        # Verify winning commit in session_a survived and zero AuditLog rows were written
        verify_db = SessionLocal()
        try:
            persisted = verify_db.get(CustomsClearanceRecord, rec_id)
            assert persisted.notes == "winner session_a update"
            assert persisted.updated_at == bumped_dt
            assert persisted.import_duty_amount == 0.0
            assert verify_db.query(AuditLog).filter_by(action="DUTY_COMPONENTS_RECONCILED").count() == 0
        finally:
            verify_db.close()
        # Also verify SQL WHERE CAS clause itself (WITHOUT expected_updated_at):
        # session_b reads row_b2, session_a commits an updated_at bump right before session_b's UPDATE.
        session_c = SessionLocal()
        try:
            row_c = session_c.get(CustomsClearanceRecord, rec_id)
            assert row_c.updated_at == bumped_dt
            orig_execute = session_b.execute
            state = {"bumped": False}
            second_bump = bumped_dt + timedelta(seconds=30)

            def cross_session_race(stmt, *args, **kwargs):
                if not state["bumped"] and getattr(stmt, "is_update", False):
                    state["bumped"] = True
                    winner = SessionLocal()
                    try:
                        w_row = winner.get(CustomsClearanceRecord, rec_id)
                        w_row.updated_at = second_bump
                        w_row.notes = "cross-session SQL CAS winner"
                        winner.commit()
                    finally:
                        winner.close()
                return orig_execute(stmt, *args, **kwargs)

            session_b.execute = cross_session_race
            try:
                with pytest.raises(HTTPException) as exc_sql_cas:
                    reconcile_duty_components_service(
                        session_b,
                        rec_id,
                        DutyComponentsReconcileSubmit(
                            version=row_c.version,
                            import_duty_amount=600.0,
                            vat_amount=400.0,
                            reason="cross-session SQL CAS race without expected_updated_at",
                        ),
                        user="fin_b",
                    )
            finally:
                session_b.execute = orig_execute

            assert exc_sql_cas.value.status_code == 409
            assert exc_sql_cas.value.detail["code"] == "RECORD_VERSION_CONFLICT"

            verify_db2 = SessionLocal()
            try:
                persisted2 = verify_db2.get(CustomsClearanceRecord, rec_id)
                assert persisted2.notes == "cross-session SQL CAS winner"
                assert persisted2.updated_at == second_bump
                assert persisted2.import_duty_amount == 0.0
                assert verify_db2.query(AuditLog).filter_by(action="DUTY_COMPONENTS_RECONCILED").count() == 0
            finally:
                verify_db2.close()
        finally:
            session_c.close()
    finally:
        session_a.close()
        session_b.close()
        engine.dispose()
