"""
Unit Tests for WP-1.6: Silent Failures Remediation & Explicit Error Surfacing
tests/unit/test_silent_failures_remediation.py
"""

from datetime import date
from unittest.mock import MagicMock, patch
import pytest
from fastapi import HTTPException
from sqlalchemy.exc import SQLAlchemyError

from modules.customs_clearance.service import (
    record_lab_result_and_lift_quarantine_service,
    record_delivery_order_payment_service,
)
from modules.customs_clearance.schemas import LabTestResultSubmit, DeliveryOrderPaymentSubmit
from modules.customs_clearance.model import CustomsClearanceRecord
from modules.warehouse_receiving.service import (
    release_quarantine_lock_for_file,
    refresh_quarantine_lock,
)
from modules.warehouse_receiving.model import WarehouseReceivingRecord
from modules.freight_quotations.smart_rfq_service import SmartRFQService
from modules.freight_quotations.schemas import SmartRFQGenerateRequest
from modules.import_files.model import ImportFile


# ── Customs Clearance Quarantine Lock & Silent Failure Tests ─────────────────

def test_quarantine_lifting_failure_surfaces_http_500_and_rolls_back():
    """When warehouse quarantine lock release fails, the error is surfaced explicitly as HTTP 500 and db rolls back."""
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
         patch("modules.customs_clearance.service.validate_lab_result_open"), \
         patch("modules.customs_clearance.service.logger") as mock_logger:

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
            # Negative verification: db.rollback() must be called
            db.rollback.assert_called_once()
            mock_logger.exception.assert_called_once()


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


def test_delivery_order_bl_check_failure_logs_warning_with_file_id():
    """Negative test: B/L completeness check failure logs at warning with import_file_id instead of being hidden."""
    db = MagicMock()
    payload = DeliveryOrderPaymentSubmit(
        import_file_id=42,
        delivery_order_number="DO-12345",
        delivery_order_payment_ref="REF-12345",
        delivery_order_fees=1500.0,
        delivery_order_date=date(2026, 11, 20),
        delivery_order_expiry=date(2026, 11, 30),
    )

    with patch("modules.original_documents_collection.service.OriginalDocumentsCollectionRepository.get_by_import_file", side_effect=ValueError("Corrupt doc data")), \
         patch("modules.customs_clearance.service._require_import_file") as mock_file, \
         patch("modules.customs_clearance.service._find_or_new_record") as mock_rec, \
         patch("modules.customs_clearance.service._commit_write", return_value=(MagicMock(), "FILE-001")), \
         patch("modules.customs_clearance.service._follow_up"), \
         patch("modules.customs_clearance.service.logger") as mock_logger:

        mock_file.return_value = MagicMock(import_file_id=42)
        mock_rec.return_value = MagicMock()

        record_delivery_order_payment_service(db=db, payload=payload, user="agent")

        mock_logger.warning.assert_called_with(
            "Failed checking original B/L completeness for import_file_id=%s: %s",
            42,
            mock_logger.warning.call_args[0][2],
        )


# ── Warehouse Receiving Quarantine Lock Failure & Remediation Tests ───────────

def test_warehouse_release_quarantine_lock_db_error_logs_and_raises():
    """Negative test: Injected database error in warehouse quarantine release logs structured exception and re-raises."""
    db = MagicMock()
    db.query.side_effect = SQLAlchemyError("OperationalError: disk I/O failure")

    with patch("modules.warehouse_receiving.service.logger") as mock_logger:
        with pytest.raises(SQLAlchemyError) as exc_info:
            release_quarantine_lock_for_file(db=db, import_file_id=99, user="test_user")

        assert "disk I/O failure" in str(exc_info.value)
        mock_logger.exception.assert_called_once()
        args = mock_logger.exception.call_args[0]
        assert "Database error releasing quarantine lock for import_file_id=%s" in args[0]
        assert args[1] == 99


def test_warehouse_release_quarantine_lock_happy_path():
    """Happy path: release_quarantine_lock_for_file unlocks active GRNs and records notes."""
    db = MagicMock()
    grn1 = WarehouseReceivingRecord(
        receiving_id=10,
        import_file_id=99,
        is_active=True,
        quarantine_lock_active=True,
        dispatch_blocked=True,
        status="Under Bond Quarantine",
        discrepancy_notes="",
    )
    db.query.return_value.filter.return_value.all.return_value = [grn1]

    released = release_quarantine_lock_for_file(db=db, import_file_id=99, user="supervisor")

    assert len(released) == 1
    assert released[0].quarantine_lock_active is False
    assert released[0].dispatch_blocked is False
    assert released[0].status == "Goods Received"
    assert "Quarantine lock lifted after lab approval" in released[0].discrepancy_notes
    assert released[0].updated_by == "supervisor"


def test_warehouse_refresh_quarantine_lock_commit_failure_rolls_back_and_raises():
    """Negative test: Injected failure during refresh commit triggers db.rollback(), logs, and re-raises."""
    db = MagicMock()
    record = WarehouseReceivingRecord(
        receiving_id=25,
        import_file_id=77,
        quarantine_lock_active=True,
    )
    mock_clearance = MagicMock(quarantine_lock=False)
    db.query.return_value.filter.return_value.order_by.return_value.first.return_value = mock_clearance
    db.commit.side_effect = SQLAlchemyError("Commit dead-lock detected")

    with patch("modules.warehouse_receiving.service.logger") as mock_logger:
        with pytest.raises(SQLAlchemyError) as exc_info:
            refresh_quarantine_lock(db=db, record=record, user="cron_worker")

        assert "Commit dead-lock detected" in str(exc_info.value)
        db.rollback.assert_called_once()
        mock_logger.exception.assert_called_once()
        args = mock_logger.exception.call_args[0]
        assert "Database error refreshing quarantine lock" in args[0]
        assert args[1] == 25
        assert args[2] == 77


# ── Smart RFQ Silent Failures Remediation & Telemetry Tests ───────────────────

def test_smart_rfq_invalid_packing_list_logs_warning_and_surfaces_telemetry():
    """Negative test: Malformed numerical values in packing_lists_data log warning with file_id and surface in response.warnings."""
    db = MagicMock()
    imp_file = ImportFile(
        import_file_id=301,
        import_file_code="IMP-301",
        is_active=True,
        packing_lists_data=[
            {"gross_weight_kg": "NOT_A_NUMBER", "net_weight_kg": 50.0, "cbm": "INVALID"}
        ],
    )
    db.query.return_value.filter.return_value.first.return_value = imp_file

    req = SmartRFQGenerateRequest(
        import_file_id=301,
        shipment_mode="Air",
    )

    with patch("modules.freight_quotations.smart_rfq_service.logger") as mock_logger:
        response = SmartRFQService.generate_smart_rfq(db=db, req=req)

        # Logger was called with structured details
        mock_logger.warning.assert_called_once()
        args = mock_logger.warning.call_args[0]
        assert "Invalid numerical data in packing_lists_data for import_file_id=%s" in args[0]
        assert args[1] == 301

        # Explicit failure propagation to UI/caller via warnings
        assert any("Failed to extract cargo measurements" in w for w in response.warnings)
        assert any("NOT_A_NUMBER" in w or "could not convert string to float" in w for w in response.warnings)


def test_smart_rfq_unexpected_error_in_packing_list_logs_exception_and_surfaces_warning():
    """Negative test: Unexpected exception in packing_lists_data extraction logs exception and surfaces warning."""
    db = MagicMock()
    imp_file = ImportFile(
        import_file_id=302,
        import_file_code="IMP-302",
        is_active=True,
    )
    class BrokenPackingLists(list):
        def __getitem__(self, item):
            raise RuntimeError("Unexpected memory corruption")

    imp_file.packing_lists_data = BrokenPackingLists([{"dummy": 1}])
    db.query.return_value.filter.return_value.first.return_value = imp_file

    req = SmartRFQGenerateRequest(
        import_file_id=302,
        shipment_mode="Air",
    )

    with patch("modules.freight_quotations.smart_rfq_service.logger") as mock_logger:
        response = SmartRFQService.generate_smart_rfq(db=db, req=req)

        mock_logger.exception.assert_called_once()
        args = mock_logger.exception.call_args[0]
        assert "Unexpected error parsing packing_lists_data for import_file_id=%s" in args[0]
        assert args[1] == 302

        assert any("Failed to parse packing list data" in w for w in response.warnings)


def test_smart_rfq_happy_path_with_valid_packing_list():
    """Happy path: Valid packing list data parses cleanly into cargo metrics without warnings."""
    db = MagicMock()
    imp_file = ImportFile(
        import_file_id=303,
        import_file_code="IMP-303",
        is_active=True,
        packing_lists_data=[
            {"gross_weight_kg": 500.0, "net_weight_kg": 450.0, "cbm": 2.5}
        ],
    )
    db.query.return_value.filter.return_value.first.return_value = imp_file

    req = SmartRFQGenerateRequest(
        import_file_id=303,
        shipment_mode="Air",
    )

    response = SmartRFQService.generate_smart_rfq(db=db, req=req)

    assert response.metrics.total_gross_weight_kg == 500.0
    assert response.metrics.total_net_weight_kg == 450.0
    assert response.metrics.total_volume_cbm == 2.5
    # No parse warnings
    assert not any("Failed to extract cargo measurements" in w for w in response.warnings)
