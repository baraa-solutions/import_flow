"""
Unit Tests for WP-1.6: Silent Failures Remediation & Explicit Error Surfacing
tests/unit/test_silent_failures_remediation.py
"""

from datetime import date
from unittest.mock import MagicMock, patch
import pytest
from fastapi import HTTPException

from modules.customs_clearance.service import record_lab_result_and_lift_quarantine_service
from modules.customs_clearance.schemas import LabTestResultSubmit
from modules.customs_clearance.model import CustomsClearanceRecord


def test_quarantine_lifting_failure_surfaces_http_500():
    """When warehouse quarantine lock release fails, the error is surfaced explicitly as HTTP 500."""
    db = MagicMock()

    record = CustomsClearanceRecord(
        customs_clearance_id=1,
        clearance_code="CLR-001",
        import_file_id=100,
        quarantine_lock=True,
        quarantine_lifted_date=None,
        quarantine_lifted_by=None,
        is_under_bond_release=True,
        total_duty_payable=5000.0,
        duty_paid_amount=5000.0,
    )

    with patch("modules.customs_clearance.service.get_customs_clearance_service", return_value=record), \
         patch("modules.customs_clearance.service.ensure_file_open"), \
         patch("modules.customs_clearance.service.validate_lab_result_open"):

        db.query.return_value.filter.return_value.first.return_value = None

        payload = LabTestResultSubmit(
            lab_test_result="CONFORMING",
            lab_certificate_number="LAB-CERT-1234",
            test_completion_date=date(2026, 11, 20),
            lift_quarantine_lock=True,
        )

        with patch(
            "modules.warehouse_receiving.service.release_quarantine_lock_for_file",
            side_effect=RuntimeError("Database lock timeout in warehouse service"),
        ):
            with pytest.raises(HTTPException) as exc_info:
                record_lab_result_and_lift_quarantine_service(
                    db=db,
                    record_id=1,
                    payload=payload,
                    user="lab_officer",
                )

            assert exc_info.value.status_code == 500
            assert "Database lock timeout in warehouse service" in exc_info.value.detail


def test_quarantine_lifting_happy_path_succeeds():
    """Happy path: Quarantine lock release succeeds without errors."""
    db = MagicMock()

    record = CustomsClearanceRecord(
        customs_clearance_id=2,
        clearance_code="CLR-002",
        import_file_id=101,
        quarantine_lock=True,
        quarantine_lifted_date=None,
        quarantine_lifted_by=None,
        is_under_bond_release=True,
        total_duty_payable=5000.0,
        duty_paid_amount=5000.0,
    )

    with patch("modules.customs_clearance.service.get_customs_clearance_service", return_value=record), \
         patch("modules.customs_clearance.service.ensure_file_open"), \
         patch("modules.customs_clearance.service.validate_lab_result_open"):

        db.query.return_value.filter.return_value.first.return_value = None

        payload = LabTestResultSubmit(
            lab_test_result="CONFORMING",
            lab_certificate_number="LAB-CERT-1234",
            test_completion_date=date(2026, 11, 20),
            lift_quarantine_lock=True,
        )

        with patch(
            "modules.warehouse_receiving.service.release_quarantine_lock_for_file",
            return_value=True,
        ):
            result = record_lab_result_and_lift_quarantine_service(
                db=db,
                record_id=2,
                payload=payload,
                user="lab_officer",
            )

            assert result.quarantine_lock is False
            assert result.quarantine_lifted_by == "Customs Laboratory Authority"
