"""Tests for Item 2: record_duty_payment_request_service rejects LOCAL_ESTIMATE (409)
and accepts requests once actual customs duties (CL-02) promote source to NAFEZA_ACTUAL.
"""

import pytest
from fastapi import HTTPException

from modules.customs_clearance.model import CustomsClearanceRecord
from modules.customs_clearance.schemas import (
    CustomsClearanceResponse,
    DutyPaymentRequestSubmit,
    FinalDutyAssessmentSubmit,
)
from modules.customs_clearance.service import (
    assess_final_customs_duties_service,
    record_duty_payment_request_service,
)
from modules.customs_clearance.validators import (
    DUTY_SOURCE_LOCAL_ESTIMATE,
    DUTY_SOURCE_NAFEZA_ACTUAL,
)
from modules.financial_settlement.validators import SETTLEMENT_CUSTOMS_LOCAL_ESTIMATE_ONLY
from tests.unit.test_duty_paths_settlement_trace import _seed_settled_file


def _seed_local_estimate_record(db_session, code: str, clearance_code: str, decl_no: str):
    imp = _seed_settled_file(db_session, code=code)
    rec = CustomsClearanceRecord(
        clearance_code=clearance_code,
        import_file_id=imp.import_file_id,
        declaration_46_no=decl_no,
        customs_office_name="Alexandria Port Customs",
        channel_type="Yellow Channel",
        assessment_status="Pending",
        payment_status="Unpaid",
        actual_duty_source=DUTY_SOURCE_LOCAL_ESTIMATE,
        actual_duty_total=None,
        total_duty_payable=0.0,
        estimated_duty_total=50000.0,
        status="Under Customs Clearance",
        created_by="tester",
        updated_by="tester",
    )
    db_session.add(rec)
    db_session.commit()
    return imp, rec


def test_record_duty_payment_request_rejects_local_estimate_409(db_session):
    """LOCAL_ESTIMATE records must be rejected with 409 SETTLEMENT_CUSTOMS_LOCAL_ESTIMATE_ONLY
    without mutating total_duty_payable, nafeza_claim_number, or payment_status.
    """
    imp, rec = _seed_local_estimate_record(
        db_session,
        code="IMP-LEAK2-REJECT",
        clearance_code="CLR-LEAK2-REJ",
        decl_no="DEC-46-LEAK2-REJ",
    )

    with pytest.raises(HTTPException) as exc:
        record_duty_payment_request_service(
            db_session,
            DutyPaymentRequestSubmit(
                import_file_id=imp.import_file_id,
                nafeza_claim_number="CLM-LEAK2-TEST",
                total_duty_payable=48500.0,
                notes="blocked attempt on LOCAL_ESTIMATE",
            ),
            user="tester",
        )

    assert exc.value.status_code == 409
    assert exc.value.detail["code"] == SETTLEMENT_CUSTOMS_LOCAL_ESTIMATE_ONLY
    assert exc.value.detail["declaration_46_no"] == "DEC-46-LEAK2-REJ"

    db_session.refresh(rec)
    assert rec.actual_duty_source == DUTY_SOURCE_LOCAL_ESTIMATE
    assert rec.total_duty_payable == 0.0
    assert rec.nafeza_claim_number is None
    assert rec.payment_status == "Unpaid"
    assert rec.duty_payment_requested_date is None


def test_record_duty_payment_request_allowed_after_cl02_promotes_to_nafeza_actual(db_session):
    """Exit test: once CL-02 (assess_final_customs_duties_service) enters actual customs duties,
    actual_duty_source becomes NAFEZA_ACTUAL and record_duty_payment_request_service accepts it.
    """
    imp, rec = _seed_local_estimate_record(
        db_session,
        code="IMP-LEAK2-EXIT",
        clearance_code="CLR-LEAK2-EXIT",
        decl_no="DEC-46-LEAK2-EXIT",
    )

    assessed = assess_final_customs_duties_service(
        db_session,
        FinalDutyAssessmentSubmit(
            import_file_id=imp.import_file_id,
            nafeza_claim_number="CLM-NFZ-EXIT-01",
            import_duty_amount=30000.0,
            vat_amount=15000.0,
            customs_service_fees=3000.0,
            lab_service_fees=500.0,
            version=rec.version,
        ),
        user="broker",
    )
    assert assessed.actual_duty_source == DUTY_SOURCE_NAFEZA_ACTUAL
    assert assessed.actual_duty_total == 48500.0

    updated = record_duty_payment_request_service(
        db_session,
        DutyPaymentRequestSubmit(
            import_file_id=imp.import_file_id,
            nafeza_claim_number="CLM-NFZ-EXIT-01",
            total_duty_payable=48500.0,
            notes="verified NAFEZA actual payment request",
            version=assessed.version,
        ),
        user="broker",
    )
    assert updated.actual_duty_source == DUTY_SOURCE_NAFEZA_ACTUAL
    assert updated.total_duty_payable == 48500.0
    assert updated.nafeza_claim_number == "CLM-NFZ-EXIT-01"
    assert updated.payment_status == "Payment Requested"
    assert updated.duty_payment_requested_date is not None


def test_customs_clearance_response_serializes_null_actual_duty_for_local_estimate(db_session):
    """Even when SQLite stores the column default 0.0 on a LOCAL_ESTIMATE row,
    CustomsClearanceResponse must serialize actual_duty_total as None (JSON null).
    NAFEZA_ACTUAL rows keep their numeric actual_duty_total.
    """
    from sqlalchemy.orm import Session

    # The seed helpers commit. Keep the outer transaction owned by the fixture
    # so its rollback also restores the PO identifiers used by later tests.
    with Session(bind=db_session.connection(), join_transaction_mode="rollback_only", autoflush=False) as isolated:
        _, local_rec = _seed_local_estimate_record(
            isolated,
            code="IMP-LOCAL-NULL-SER",
            clearance_code="CLR-LOCAL-NULL-SER",
            decl_no="DEC-46-LOCAL-NULL",
        )
        # Simulate legacy/default DB row storing 0.0 instead of NULL
        local_rec.actual_duty_total = 0.0
        isolated.commit()
        isolated.refresh(local_rec)

        local_resp = CustomsClearanceResponse.model_validate(local_rec)
        assert local_resp.actual_duty_source == DUTY_SOURCE_LOCAL_ESTIMATE
        assert local_resp.actual_duty_total is None
        assert local_resp.model_dump()["actual_duty_total"] is None
        assert '"actual_duty_total":null' in local_resp.model_dump_json()

        imp_actual, actual_rec = _seed_local_estimate_record(
            isolated,
            code="IMP-ACTUAL-SER",
            clearance_code="CLR-ACTUAL-SER",
            decl_no="DEC-46-ACTUAL-SER",
        )
        assess_final_customs_duties_service(
            isolated,
            FinalDutyAssessmentSubmit(
                import_file_id=imp_actual.import_file_id,
                nafeza_claim_number="CLM-NFZ-SER-01",
                import_duty_amount=30000.0,
                vat_amount=15000.0,
                customs_service_fees=3000.0,
                lab_service_fees=500.0,
                version=actual_rec.version,
            ),
            user="broker",
        )
        isolated.refresh(actual_rec)
        actual_resp = CustomsClearanceResponse.model_validate(actual_rec)
        assert actual_resp.actual_duty_source == DUTY_SOURCE_NAFEZA_ACTUAL
        assert actual_resp.actual_duty_total == 48500.0
