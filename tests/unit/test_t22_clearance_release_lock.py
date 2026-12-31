"""
T22 tests: Customs Clearance post-release / post-payment locks, delete guard, and duplicate invoice guard.
"""
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import main  # noqa: F401 - register all SQLAlchemy models
from database.database import Base
from modules.customs_clearance.model import ClearanceExpenseInvoice, CustomsClearanceRecord
from modules.customs_clearance.schemas import (
    ClearanceExpenseInvoiceCreate,
    CompleteReleaseSubmit,
    CustomsDeclaration46Submit,
    CustomsDutyPaymentSubmit,
    CustomsFinalReleaseSubmit,
    CustomsInspectionSamplingSubmit,
    DutyPaymentSubmit,
    FinalDutyAssessmentSubmit,
    UnderBondReleaseSubmit,
)
from modules.customs_clearance.service import (
    assess_final_customs_duties_service,
    complete_customs_release_service,
    delete_customs_clearance_service,
    issue_final_customs_release_service,
    issue_under_bond_release_service,
    record_clearance_invoice_service,
    record_customs_duty_payment_service,
    record_customs_inspection_sampling_service,
    register_customs_declaration_46_service,
    submit_duty_payment_service,
)
from modules.customs_clearance.validators import FINAL_RELEASE_STATUS
from modules.import_files.model import ImportFile


@pytest.fixture
def db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


def _make_import_file(db, code="IMP-T22-001") -> ImportFile:
    imp_file = ImportFile(
        import_file_code=code,
        company_name="Delta Industrial LLC",
        supplier_name="Bavaria Tech GmbH",
        acid_number="1234567890123456789",
        acid_expiry_date=date.today() + timedelta(days=90),
        current_module="Phase 7 - Customs Clearance",
        owner="tester",
        is_active=True,
    )
    db.add(imp_file)
    db.commit()
    db.refresh(imp_file)
    return imp_file


def _run_happy_path_through_assessment(db, imp_file: ImportFile) -> CustomsClearanceRecord:
    rec = register_customs_declaration_46_service(
        db,
        CustomsDeclaration46Submit(
            import_file_id=imp_file.import_file_id,
            declaration_46_no="DEC-46-T22-01",
            customs_office_name="Alexandria Port Customs",
            channel_type="Yellow Channel",
        ),
        user="broker1",
    )
    return assess_final_customs_duties_service(
        db,
        FinalDutyAssessmentSubmit(
            version=rec.version,
            import_file_id=imp_file.import_file_id,
            nafeza_claim_number="NFZ-T22-001",
            cif_base_amount=10000.0,
            import_duty_amount=1000.0,
            vat_amount=140.0,
        ),
        user="broker1",
    )


def _pay_in_full(db, imp_file: ImportFile, amount: float = 1140.0) -> CustomsClearanceRecord:
    rec = db.query(CustomsClearanceRecord).filter_by(import_file_id=imp_file.import_file_id, is_active=True).one()
    return record_customs_duty_payment_service(
        db,
        CustomsDutyPaymentSubmit(
            version=rec.version,
            import_file_id=imp_file.import_file_id,
            bank_receipt_no="RCPT-T22-001",
            sadad_number="SADAD-T22-001",
            paying_bank_name="CIB",
            duty_paid_amount=amount,
        ),
        user="broker1",
    )


def _release(db, imp_file: ImportFile, record_id: int) -> CustomsClearanceRecord:
    rec = db.query(CustomsClearanceRecord).filter_by(customs_clearance_id=record_id).one()
    return issue_final_customs_release_service(
        db,
        CustomsFinalReleaseSubmit(
            version=rec.version,
            import_file_id=imp_file.import_file_id,
            clearance_id=record_id,
            release_permit_no="REL-T22-001",
            release_date=datetime.now(timezone.utc),
        ),
        user="broker1",
    )


def test_post_release_locks_all_stages_with_409_cc_already_released(db):
    imp_file = _make_import_file(db, "IMP-T22-REL")
    rec = _run_happy_path_through_assessment(db, imp_file)
    _pay_in_full(db, imp_file, 1140.0)
    released = _release(db, imp_file, rec.customs_clearance_id)

    assert released.status == FINAL_RELEASE_STATUS
    assert released.actual_duty_total == 1140.0
    db.refresh(imp_file)
    assert imp_file.is_customs_released is True
    from modules.customs_clearance.validators import is_released
    assert is_released(released, imp_file) is True

    # CS-03 blocked with 409 CC_ALREADY_RELEASED
    with pytest.raises(HTTPException) as exc_cs03:
        register_customs_declaration_46_service(
            db,
            CustomsDeclaration46Submit(
                import_file_id=imp_file.import_file_id,
                declaration_46_no="DEC-46-NEW",
                customs_office_name="Dekheila Port",
                channel_type="Red Channel",
            ),
            user="attacker",
        )
    assert exc_cs03.value.status_code == 409
    assert exc_cs03.value.detail["code"] == "CC_ALREADY_RELEASED"

    # CL-01 blocked with 409 CC_ALREADY_RELEASED
    with pytest.raises(HTTPException) as exc_cl01:
        record_customs_inspection_sampling_service(
            db,
            CustomsInspectionSamplingSubmit(
                import_file_id=imp_file.import_file_id,
                inspection_result="Conforming",
                is_sample_drawn=False,
            ),
            user="attacker",
        )
    assert exc_cl01.value.status_code == 409
    assert exc_cl01.value.detail["code"] == "CC_ALREADY_RELEASED"

    # CL-02 blocked with 409 CC_ALREADY_RELEASED
    with pytest.raises(HTTPException) as exc_cl02:
        assess_final_customs_duties_service(
            db,
            FinalDutyAssessmentSubmit(
                import_file_id=imp_file.import_file_id,
                nafeza_claim_number="NFZ-T22-MUTATE",
                cif_base_amount=20000.0,
                import_duty_amount=5000.0,
                vat_amount=700.0,
            ),
            user="attacker",
        )
    assert exc_cl02.value.status_code == 409
    assert exc_cl02.value.detail["code"] == "CC_ALREADY_RELEASED"

    # CL-03 main route blocked with 409 CC_ALREADY_RELEASED
    with pytest.raises(HTTPException) as exc_cl03_main:
        record_customs_duty_payment_service(
            db,
            CustomsDutyPaymentSubmit(
                import_file_id=imp_file.import_file_id,
                bank_receipt_no="RCPT-NEW",
                sadad_number="SADAD-NEW",
                paying_bank_name="NBE",
                duty_paid_amount=1140.0,
            ),
            user="attacker",
        )
    assert exc_cl03_main.value.status_code == 409
    assert exc_cl03_main.value.detail["code"] == "CC_ALREADY_RELEASED"

    # CL-03 legacy adapter blocked with 409 CC_ALREADY_RELEASED
    with pytest.raises(HTTPException) as exc_cl03_legacy:
        submit_duty_payment_service(
            db,
            released.customs_clearance_id,
            DutyPaymentSubmit(
                bank_receipt_no="RCPT-NEW",
                duty_paid_amount=1140.0,
            ),
            user="attacker",
        )
    assert exc_cl03_legacy.value.status_code == 409
    assert exc_cl03_legacy.value.detail["code"] == "CC_ALREADY_RELEASED"

    # CL-04 main & legacy blocked with 409 CC_ALREADY_RELEASED
    with pytest.raises(HTTPException) as exc_cl04_main:
        issue_final_customs_release_service(
            db,
            CustomsFinalReleaseSubmit(
                import_file_id=imp_file.import_file_id,
                clearance_id=released.customs_clearance_id,
                release_permit_no="REL-OVERWRITE",
            ),
            user="attacker",
        )
    assert exc_cl04_main.value.status_code == 409
    assert exc_cl04_main.value.detail["code"] == "CC_ALREADY_RELEASED"

    with pytest.raises(HTTPException) as exc_cl04_legacy:
        complete_customs_release_service(
            db,
            released.customs_clearance_id,
            CompleteReleaseSubmit(release_permit_no="REL-OVERWRITE-2"),
            user="attacker",
        )
    assert exc_cl04_legacy.value.status_code == 409
    assert exc_cl04_legacy.value.detail["code"] == "CC_ALREADY_RELEASED"

    # Under-bond keeps 409 CC_UNDER_BOND_NOT_ALLOWED (preserved per BE67-T07 / test_phase06_07_fixes.py)
    with pytest.raises(HTTPException) as exc_bond:
        issue_under_bond_release_service(
            db,
            released.customs_clearance_id,
            UnderBondReleaseSubmit(
                bond_guarantee_ref="BOND-999",
                temporary_release_date=datetime.now(timezone.utc),
            ),
            user="attacker",
        )
    assert exc_bond.value.status_code == 409
    assert exc_bond.value.detail["code"] == "CC_UNDER_BOND_NOT_ALLOWED"

    # Verify released record remained intact
    db.refresh(released)
    assert released.status == FINAL_RELEASE_STATUS
    assert released.declaration_46_no == "DEC-46-T22-01"
    assert released.actual_duty_total == 1140.0
    assert released.bank_receipt_no == "RCPT-T22-001"
    assert released.release_permit_no == "REL-T22-001"


def test_validate_not_released_triggers_on_import_file_flag_even_if_record_status_differs(db):
    from modules.customs_clearance.validators import validate_not_released

    imp_file = _make_import_file(db, "IMP-T22-FLAG")
    imp_file.is_customs_released = True
    db.commit()

    rec = CustomsClearanceRecord(
        clearance_code="CLR-T22-FLAG",
        import_file_id=imp_file.import_file_id,
        status="Under Customs Clearance",
        owner="tester",
    )
    db.add(rec)
    db.commit()

    with pytest.raises(HTTPException) as exc:
        validate_not_released(rec, imp_file)
    assert exc.value.status_code == 409
    assert exc.value.detail["code"] == "CC_ALREADY_RELEASED"


def test_paid_before_release_locks_cl02_and_cl03_with_409_cc_already_paid(db):
    from modules.customs_clearance.validators import validate_not_paid

    imp_file = _make_import_file(db, "IMP-T22-PAID")
    rec = _run_happy_path_through_assessment(db, imp_file)
    paid_rec = _pay_in_full(db, imp_file, 1140.0)
    assert paid_rec.payment_status == "Paid & Verified"

    with pytest.raises(HTTPException) as exc_paid_helper:
        validate_not_paid(paid_rec)
    assert exc_paid_helper.value.status_code == 409
    assert exc_paid_helper.value.detail["code"] == "CC_ALREADY_PAID"

    # CL-02 blocked with 409 CC_ALREADY_PAID
    with pytest.raises(HTTPException) as exc_cl02:
        assess_final_customs_duties_service(
            db,
            FinalDutyAssessmentSubmit(
                import_file_id=imp_file.import_file_id,
                nafeza_claim_number="NFZ-T22-REASSESS",
                cif_base_amount=20000.0,
                import_duty_amount=5000.0,
                vat_amount=700.0,
            ),
            user="attacker",
        )
    assert exc_cl02.value.status_code == 409
    assert exc_cl02.value.detail["code"] == "CC_ALREADY_PAID"

    # CL-03 main blocked with 409 CC_ALREADY_PAID
    with pytest.raises(HTTPException) as exc_cl03_main:
        record_customs_duty_payment_service(
            db,
            CustomsDutyPaymentSubmit(
                import_file_id=imp_file.import_file_id,
                bank_receipt_no="RCPT-SECOND",
                sadad_number="SADAD-SECOND",
                paying_bank_name="CIB",
                duty_paid_amount=1140.0,
            ),
            user="attacker",
        )
    assert exc_cl03_main.value.status_code == 409
    assert exc_cl03_main.value.detail["code"] == "CC_ALREADY_PAID"

    # CL-03 legacy adapter blocked with 409 CC_ALREADY_PAID
    with pytest.raises(HTTPException) as exc_cl03_legacy:
        submit_duty_payment_service(
            db,
            paid_rec.customs_clearance_id,
            DutyPaymentSubmit(
                bank_receipt_no="RCPT-SECOND",
                duty_paid_amount=1140.0,
            ),
            user="attacker",
        )
    assert exc_cl03_legacy.value.status_code == 409
    assert exc_cl03_legacy.value.detail["code"] == "CC_ALREADY_PAID"

    db.refresh(paid_rec)
    assert paid_rec.actual_duty_total == 1140.0
    assert paid_rec.bank_receipt_no == "RCPT-T22-001"


def test_delete_guard_blocks_paid_or_released_record_with_409_cc_delete_not_allowed(db):
    # 1. Paid record cannot be deleted
    imp_paid = _make_import_file(db, "IMP-T22-DEL-PAID")
    rec_paid = _run_happy_path_through_assessment(db, imp_paid)
    _pay_in_full(db, imp_paid, 1140.0)

    with pytest.raises(HTTPException) as exc_del_paid:
        delete_customs_clearance_service(db, rec_paid.customs_clearance_id, user="admin")
    assert exc_del_paid.value.status_code == 409
    assert exc_del_paid.value.detail["code"] == "CC_DELETE_NOT_ALLOWED"
    db.refresh(rec_paid)
    assert rec_paid.is_active is True

    # 2. Released record cannot be deleted (even if only marked released)
    imp_rel = _make_import_file(db, "IMP-T22-DEL-REL")
    rec_rel = _run_happy_path_through_assessment(db, imp_rel)
    _pay_in_full(db, imp_rel, 1140.0)
    _release(db, imp_rel, rec_rel.customs_clearance_id)

    with pytest.raises(HTTPException) as exc_del_rel:
        delete_customs_clearance_service(db, rec_rel.customs_clearance_id, user="admin")
    assert exc_del_rel.value.status_code == 409
    assert exc_del_rel.value.detail["code"] == "CC_DELETE_NOT_ALLOWED"
    db.refresh(rec_rel)
    assert rec_rel.is_active is True


def test_duplicate_clearance_invoice_returns_409_cc_invoice_duplicate(db):
    imp_file = _make_import_file(db, "IMP-T22-INV")
    rec = _run_happy_path_through_assessment(db, imp_file)

    payload = ClearanceExpenseInvoiceCreate(
        import_file_id=imp_file.import_file_id,
        customs_clearance_id=rec.customs_clearance_id,
        invoice_number="INV-DUP-001",
        provider_name="Al Safa Customs Broker",
        expense_category="CUSTOMS_BROKER_FEES",
        currency="EGP",
        amount_egp=2500.0,
    )
    first = record_clearance_invoice_service(db, payload, current_user="tester")
    assert first.invoice_id is not None

    # Duplicate invoice for same import file + provider + invoice_number -> 409 CC_INVOICE_DUPLICATE
    with pytest.raises(HTTPException) as exc_dup:
        record_clearance_invoice_service(
            db,
            ClearanceExpenseInvoiceCreate(
                import_file_id=imp_file.import_file_id,
                customs_clearance_id=rec.customs_clearance_id,
                invoice_number="  INV-DUP-001  ",
                provider_name="al safa customs broker",
                expense_category="CUSTOMS_BROKER_FEES",
                currency="EGP",
                amount_egp=3000.0,
            ),
            current_user="tester",
        )
    assert exc_dup.value.status_code == 409
    assert exc_dup.value.detail["code"] == "CC_INVOICE_DUPLICATE"
    assert exc_dup.value.detail["invoice_number"] == "INV-DUP-001"

    # Different provider with same invoice number is allowed
    other = record_clearance_invoice_service(
        db,
        ClearanceExpenseInvoiceCreate(
            import_file_id=imp_file.import_file_id,
            customs_clearance_id=rec.customs_clearance_id,
            invoice_number="INV-DUP-001",
            provider_name="Port Authority",
            expense_category="PORT_DUES_WHARFAGE",
            currency="EGP",
            amount_egp=1200.0,
        ),
        current_user="tester",
    )
    assert other.invoice_id is not None
    active_count = (
        db.query(ClearanceExpenseInvoice)
        .filter(
            ClearanceExpenseInvoice.import_file_id == imp_file.import_file_id,
            ClearanceExpenseInvoice.is_active == True,  # noqa: E712
        )
        .count()
    )
    assert active_count == 2
