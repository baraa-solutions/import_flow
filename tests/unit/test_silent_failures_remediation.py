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
        version=1,
    )

    with patch("modules.customs_clearance.service.get_customs_clearance_service", return_value=record), \
         patch("modules.customs_clearance.service.ensure_file_open"), \
         patch("modules.customs_clearance.service.validate_lab_result_open"), \
         patch("modules.customs_clearance.service.logger") as mock_logger:

        db.query.return_value.filter.return_value.first.return_value = None
        db.query.return_value.filter.return_value.update.return_value = 1

        payload = LabTestResultSubmit(
            lab_test_result="CONFORMING",
            lab_certificate_number="LAB-CERT-1234",
            test_completion_date=date(2026, 11, 20),
            lift_quarantine_lock=True,
            version=record.version,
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
        version=1,
    )

    with patch("modules.customs_clearance.service.get_customs_clearance_service", return_value=record), \
         patch("modules.customs_clearance.service.ensure_file_open"), \
         patch("modules.customs_clearance.service.validate_lab_result_open"):

        db.query.return_value.filter.return_value.first.return_value = None
        db.query.return_value.filter.return_value.update.return_value = 1

        payload = LabTestResultSubmit(
            lab_test_result="CONFORMING",
            lab_certificate_number="LAB-CERT-1234",
            test_completion_date=date(2026, 11, 20),
            lift_quarantine_lock=True,
            version=record.version,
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


# ── Site 13: SWIFT MT103 Amount Parsing ──────────────────────────────

def test_swift_mt103_unparseable_amount_logs_exception_and_never_returns_zero():
    """Negative: Malformed amount in advice text logs exception and returns amount=None, not 0.0."""
    from modules.financial_approval.swift_mt103_parser import parse_swift_mt103_text, match_swift_against_payment_request

    bad_swift = """OUTGOING PAYMENT ADVICE
Amount: USD 43.704.00
Transaction Ref: FT/26228/KZ70Q
Beneficiary: SUZHOU YUHENG
"""
    with patch("modules.financial_approval.swift_mt103_parser.logger") as mock_logger:
        parsed = parse_swift_mt103_text(bad_swift)
        assert parsed["amount"] is None
        mock_logger.exception.assert_called()

        dummy_req = MagicMock(
            requested_amount=1000.0,
            currency_code="USD",
            beneficiary_name="SUZHOU YUHENG",
            supplier_name="SUZHOU YUHENG",
        )
        match = match_swift_against_payment_request(parsed, dummy_req)
        assert match["amount_matching"]["swift_amount"] is None
        assert match["amount_matching"]["status"] == "UNPARSEABLE_AMOUNT"
        assert match["amount_matching"]["is_matched"] is False


def test_swift_mt103_valid_amount_happy_path():
    """Happy path: Valid amount in :32A: is parsed correctly."""
    from modules.financial_approval.swift_mt103_parser import parse_swift_mt103_text

    good_swift = """{1:F01ARAIECXXXXX}{2:I103CITIUS33XXXXN}{4:
:20:FT/26228/KZ70Q
:32A:260818USD43704,00
:59:/12345678
BENEFICIARY TEST
-}"""
    parsed = parse_swift_mt103_text(good_swift)
    assert parsed["amount"] == 43704.0
    assert parsed["currency"] == "USD"


# ── Sites 14 & 15: SWIFT Reconciliation Service ──────────────────────────────

def test_swift_batch_match_unparseable_amount_raises_422():
    """Negative: Non-numeric confirmed amount raises HTTPException(422) and logs exception."""
    from modules.financial_approval.swift_reconciliation_service import match_reviewed_batch_service
    from modules.financial_approval.model import SwiftExtractionBatch, SwiftExtractionField
    from modules.financial_approval.validators import BATCH_CONFIRMED

    db = MagicMock()
    batch = SwiftExtractionBatch(
        batch_id=1,
        batch_code="SWF-001",
        status=BATCH_CONFIRMED,
        fields=[
            SwiftExtractionField(field_key="amount", final_value="NOT_A_NUMBER"),
            SwiftExtractionField(field_key="currency", final_value="USD"),
        ],
    )
    with patch("modules.financial_approval.swift_reconciliation_service._get_batch", return_value=batch), \
         patch("modules.financial_approval.swift_reconciliation_service.logger") as mock_logger:

        with pytest.raises(HTTPException) as exc:
            match_reviewed_batch_service(db, 1)

        assert exc.value.status_code == 422
        mock_logger.exception.assert_called_once()


def test_swift_reconcile_unparseable_amount_raises_400():
    """Negative: Non-numeric amount during batch reconciliation raises 400 FA_SWIFT_AMOUNT_INVALID and logs."""
    from modules.financial_approval.swift_reconciliation_service import reconcile_reviewed_batch_service
    from modules.financial_approval.model import SwiftExtractionBatch, SwiftExtractionField
    from modules.financial_approval.schemas import SwiftBatchReconcileRequest
    from modules.financial_approval.validators import BATCH_CONFIRMED

    db = MagicMock()
    batch = SwiftExtractionBatch(
        batch_id=2,
        batch_code="SWF-002",
        status=BATCH_CONFIRMED,
        fields=[
            SwiftExtractionField(field_key="amount", final_value="INVALID"),
            SwiftExtractionField(field_key="transaction_reference", final_value="TRX-123"),
            SwiftExtractionField(field_key="value_date", final_value="2026-08-18"),
        ],
    )
    db_payment = MagicMock(requested_amount=5000.0, currency_code="USD")

    with patch("modules.financial_approval.swift_reconciliation_service._get_batch", return_value=batch), \
         patch("modules.financial_approval.swift_reconciliation_service._get_payment", return_value=db_payment), \
         patch("modules.financial_approval.swift_reconciliation_service.require_payment_status"), \
         patch("modules.financial_approval.swift_reconciliation_service.logger") as mock_logger:

        payload = SwiftBatchReconcileRequest(payment_id=10, notes="Reconciliation test")
        with pytest.raises(HTTPException) as exc:
            reconcile_reviewed_batch_service(db, 2, payload)

        assert exc.value.status_code == 400
        assert "FA_SWIFT_AMOUNT_INVALID" in str(exc.value.detail)
        mock_logger.exception.assert_called_once()


# ── Site 12: Freight Booking Currency Conversion ──────────────────────────────

def test_freight_booking_currency_conversion_failure_raises_and_logs():
    """Negative: Currency conversion failure in calculate_transit_time_and_costs raises and logs."""
    from modules.freight_booking.service import calculate_transit_time_and_costs
    from modules.freight_booking.model import ShipmentBooking

    db = MagicMock()
    mock_scenario_item = MagicMock(
        item_id=123,
        quotation_currency="EUR",
        container_40ft_applicable=False,
        container_20ft_applicable=False,
    )
    booking = ShipmentBooking(
        booking_id=10,
        booking_code="BKG-001",
        scenario_item_id=123,
        quotation_details_data={"original_quote_total_usd": 0.0},
    )
    db.query.return_value.filter.return_value.first.return_value = mock_scenario_item

    with patch("modules.shipping_scenarios.service.scenario_item_totals", return_value=(1, 5000.0)), \
         patch("modules.financial_settlement.service.SettlementFx.rate", side_effect=ValueError("FX rate not found for EUR")), \
         patch("modules.freight_booking.service.logger") as mock_logger:

        with pytest.raises(ValueError):
            calculate_transit_time_and_costs(booking, db=db)

        mock_logger.exception.assert_called_once()


def test_freight_booking_currency_conversion_usd_happy_path():
    """Happy path: USD freight amount is assigned without FX lookup."""
    from modules.freight_booking.service import calculate_transit_time_and_costs
    from modules.freight_booking.model import ShipmentBooking

    booking = ShipmentBooking(
        booking_id=11,
        booking_code="BKG-002",
        quotation_details_data={"original_quote_total_usd": 2500.0},
    )
    calculate_transit_time_and_costs(booking, db=None)
    assert booking.original_freight_cost_usd == 2500.0


# ── Sites 2 & 3: Customs Declaration 46 Booking Freight ──────────────────────

def test_declaration_46_booking_db_error_raises_500():
    """Negative: Database error querying ShipmentBooking in Form 46 raises 500 and logs."""
    from modules.customs_clearance.declaration_46_service import get_approved_booking_freight_service

    db = MagicMock()
    db.query.side_effect = SQLAlchemyError("Connection failed")

    with patch("modules.customs_clearance.declaration_46_service._svc") as mock_svc, \
         patch("modules.customs_clearance.declaration_46_service.logger") as mock_logger:
        mock_svc.return_value._require_import_file.return_value = None

        with pytest.raises(HTTPException) as exc:
            get_approved_booking_freight_service(db, 50)

        assert exc.value.status_code == 500
        mock_logger.exception.assert_called_once()


def test_declaration_46_exchange_rate_error_raises_422():
    """Negative: Currency service failure looking up customs exchange rate raises 422 and logs."""
    from modules.customs_clearance.declaration_46_service import get_approved_booking_freight_service
    from modules.freight_booking.model import ShipmentBooking

    db = MagicMock()
    booking = ShipmentBooking(
        booking_id=5,
        booking_code="BKG-005",
        import_file_id=51,
        is_active=True,
        total_freight_cost_usd=3000.0,
    )
    db.query.return_value.filter.return_value.order_by.return_value.first.return_value = booking

    with patch("modules.customs_clearance.declaration_46_service._svc") as mock_svc, \
         patch("modules.customs_clearance.declaration_46_service.repo.get_active_clearance_for_file", return_value=None), \
         patch("modules.currencies.service.CurrencyService._get_rate_to_egp", side_effect=ValueError("No CUSTOMS rate found")), \
         patch("modules.customs_clearance.declaration_46_service.logger") as mock_logger:
        mock_svc.return_value._require_import_file.return_value = None

        with pytest.raises(HTTPException) as exc:
            get_approved_booking_freight_service(db, 51)

        assert exc.value.status_code == 422
        mock_logger.exception.assert_called_once()


def test_declaration_46_booking_freight_happy_path():
    """Happy path: Form 46 resolves booking freight and converts to EGP."""
    from modules.customs_clearance.declaration_46_service import get_approved_booking_freight_service
    from modules.freight_booking.model import ShipmentBooking

    db = MagicMock()
    booking = ShipmentBooking(
        booking_id=6,
        booking_code="BKG-006",
        import_file_id=52,
        is_active=True,
        total_freight_cost_usd=2000.0,
    )
    db.query.return_value.filter.return_value.order_by.return_value.first.return_value = booking

    with patch("modules.customs_clearance.declaration_46_service._svc") as mock_svc, \
         patch("modules.customs_clearance.declaration_46_service.repo.get_active_clearance_for_file", return_value=None), \
         patch("modules.currencies.service.CurrencyService._get_rate_to_egp", return_value=(50.0, None, None)):
        mock_svc.return_value._require_import_file.return_value = None

        res = get_approved_booking_freight_service(db, 52)
        assert res["has_booking"] is True
        assert res["total_freight_cost_usd"] == 2000.0
        assert res["freight_cost_egp"] == 100000.0


# ── Sites 9, 10, 11: EXW Freight Accrual Resolution ─────────────────────────

def test_exw_freight_accrual_rfq_db_error_raises_and_logs():
    """Negative: Database error during FreightRFQRequest query re-raises and logs."""
    from modules.financial_settlement.exw_freight_accrual import resolve_awarded_freight_estimate

    db = MagicMock()
    db.query.side_effect = SQLAlchemyError("RFQ query timeout")

    with patch("modules.financial_settlement.exw_freight_accrual.logger") as mock_logger:
        with pytest.raises(SQLAlchemyError):
            resolve_awarded_freight_estimate(db, 60)
        mock_logger.exception.assert_called_once()


def test_exw_freight_accrual_booking_db_error_raises_and_logs():
    """Negative: Database error during ShipmentBooking fallback query re-raises and logs."""
    from modules.financial_settlement.exw_freight_accrual import resolve_awarded_freight_estimate

    db = MagicMock()
    # First query for RFQ returns None, second for booking raises
    db.query.return_value.filter.return_value.order_by.return_value.first.side_effect = [
        None,
        SQLAlchemyError("Booking query failed"),
    ]

    with patch("modules.financial_settlement.exw_freight_accrual.logger") as mock_logger:
        with pytest.raises(SQLAlchemyError):
            resolve_awarded_freight_estimate(db, 61)
        mock_logger.exception.assert_called_once()


def test_exw_freight_actual_invoice_db_error_raises_and_logs():
    """Negative: Database error in has_actual_freight_invoice re-raises and logs."""
    from modules.financial_settlement.exw_freight_accrual import has_actual_freight_invoice

    db = MagicMock()
    db.query.side_effect = SQLAlchemyError("Invoice count query dead-locked")

    with patch("modules.financial_settlement.exw_freight_accrual.logger") as mock_logger:
        with pytest.raises(SQLAlchemyError):
            has_actual_freight_invoice(db, 62)
        mock_logger.exception.assert_called_once()


# ── Site 4: CargoX Blockchain Envelope Creation ──────────────────────────────

def test_cargox_envelope_creation_failure_raises_502_and_logs():
    """Negative: CargoX client failure in non-draft mode raises 502 and logs."""
    from modules.cargox.cargox_envelope_service import CargoXEnvelopeService
    from modules.cargox.schemas import CargoXEnvelopeCreate

    db = MagicMock()
    payload = CargoXEnvelopeCreate(
        acid_number="1234567890123456789",
        importer_company_name="Test Importer",
        supplier_name="Exporter Corp",
        supplier_cargox_id="CX-12345",
        is_draft=False,
        status="PENDING",
    )

    with patch("modules.cargox.cargox_envelope_service.CargoXRepository.get_next_code", return_value="CGX-001"), \
         patch("modules.cargox.cargox_envelope_service.CargoXIntegrationClient.create_envelope", side_effect=RuntimeError("CargoX API unavailable")), \
         patch("modules.cargox.cargox_envelope_service.logger") as mock_logger:

        with pytest.raises(HTTPException) as exc:
            CargoXEnvelopeService.create_envelope(db, payload)

        assert exc.value.status_code == 502
        mock_logger.exception.assert_called_once()


def test_cargox_envelope_draft_mode_succeeds_without_client_call():
    """Happy path: Draft envelope creation skips external API call."""
    from modules.cargox.cargox_envelope_service import CargoXEnvelopeService
    from modules.cargox.schemas import CargoXEnvelopeCreate
    from modules.cargox.model import CargoXEnvelope

    db = MagicMock()
    payload = CargoXEnvelopeCreate(
        acid_number="1234567890123456789",
        importer_company_name="Test Importer",
        supplier_name="Exporter Corp",
        supplier_cargox_id="CX-12345",
        is_draft=True,
    )
    mock_env = CargoXEnvelope(envelope_id=1, envelope_code="CGX-001", acid_number="1234567890123456789", status="DRAFT")

    with patch("modules.cargox.cargox_envelope_service.CargoXRepository.get_next_code", return_value="CGX-001"), \
         patch("modules.cargox.cargox_envelope_service.CargoXRepository.create", return_value=mock_env), \
         patch("modules.cargox.cargox_envelope_service.CargoXIntegrationClient.create_envelope") as mock_client:

        result = CargoXEnvelopeService.create_envelope(db, payload)
        mock_client.assert_not_called()
        assert result.status == "DRAFT"


# ── Site 5: Pre-Shipment Inspection Certificate Expiry ───────────────────────

def test_certificate_review_unparseable_expiry_date_flags_warning_discrepancy():
    """Negative: Unparseable certificate expiry date logs exception and flags WARNING discrepancy without blocking approval."""
    from modules.import_documentation.certificate_review_service import compare_inspection_cert_service
    from modules.import_documentation.schemas import InspectionComparisonRequest

    db = MagicMock()
    db.query.return_value.filter.return_value.order_by.return_value.first.return_value = None
    req = InspectionComparisonRequest(
        import_file_id=80,
        inspection_type="VOC",
        inspection_agency="SGS",
        draft_fields={
            "inspection_agency": "SGS",
            "importer_name": "Test Importer",
            "exporter_name": "Test Exporter",
            "regulatory_authority": "GOEIC",
            "invoice_number": "INV-12345",
            "expiry_date": "MALFORMED_DATE_XYZ",
        },
    )
    mock_file = MagicMock(
        import_file_id=80,
        company_id=None,
        supplier_id=None,
        company_name="Test Importer",
        supplier_name="Test Exporter",
        pi_number="INV-12345",
    )

    with patch("modules.import_documentation.certificate_review_service._active_import_file", return_value=mock_file), \
         patch("modules.import_documentation.certificate_review_service.logger") as mock_logger:
        res = compare_inspection_cert_service(db, req)
        mock_logger.exception.assert_called_once()
        assert res["status"] == "Discrepancy_Accepted"
        assert res["has_critical_mismatch"] is False
        assert any(d["field_key"] == "expiry_date" and d["severity"] == "WARNING" for d in res["comparison_matrix"])
        assert any("تنبيه (WARNING)" in d["details"] for d in res["comparison_matrix"] if d["field_key"] == "expiry_date")


# ── Site 6: GOEIC Company Certificates ───────────────────────────────────────

def test_goeic_certificates_db_error_raises_and_logs():
    """Negative: Database error in _fetch_company_certificates re-raises and logs."""
    from modules.goeic.service import _fetch_company_certificates

    db = MagicMock()
    db.execute.side_effect = SQLAlchemyError("Certificates table locked")

    with patch("modules.goeic.service.Base.metadata.tables", {"company_certificates": MagicMock()}), \
         patch("modules.goeic.service.logger") as mock_logger:

        with pytest.raises(SQLAlchemyError):
            _fetch_company_certificates(db, 70)

        mock_logger.exception.assert_called_once()


# ── Sites 7 & 8: GOEIC Deserialization ───────────────────────────────────────

def test_goeic_corrupt_json_logs_exception():
    """Negative: Corrupt JSON strings in company GOEIC registration log exceptions."""
    from modules.goeic.model import CompanyGoeicRegistration

    reg = CompanyGoeicRegistration(
        id=1,
        approved_factories_and_origins="INVALID_JSON{{",
        approved_hs_codes="INVALID_JSON[[",
    )

    with patch("modules.goeic.model.logger") as mock_logger:
        factories = reg.parsed_factories_and_origins
        assert factories == []
        assert mock_logger.exception.call_count == 1

        hs = reg.parsed_hs_codes
        assert hs == []
        assert mock_logger.exception.call_count == 2


# ── Site 16: CBE Form 4 Timeline Sequence Rules ──────────────────────────────

def test_bank_form4_date_db_error_raises_and_logs():
    """Negative: Database error in build_form4_timeline re-raises and logs."""
    from modules.bank_form4.sequence_rules import build_form4_timeline

    db = MagicMock()
    db.query.side_effect = SQLAlchemyError("Bank timeline DB error")

    with patch("modules.bank_form4.sequence_rules.logger") as mock_logger:
        with pytest.raises(SQLAlchemyError):
            build_form4_timeline(db=db, import_file_id=90)
        mock_logger.exception.assert_called_once()


# ── Site 20: ACID Remaining Days ─────────────────────────────────────────────

def test_acid_session_invalid_expiry_logs_exception():
    """Negative: Invalid expiry object in enrich_acid_response logs exception."""
    from modules.import_documentation.acid_session_service import enrich_acid_response
    from modules.import_documentation.model import AcidRegistrationSession
    from datetime import datetime, timezone

    db = MagicMock()
    item = AcidRegistrationSession(
        acid_id=15,
        acid_code="ACID-001",
        acid_number="1234567890123456789",
        importer_name="Test Importer",
        importer_tax_id="123-456-789",
        exporter_name="Test Exporter",
        exporter_reg_id="EXP-123",
        exporter_country="CN",
        proforma_invoice_no="PI-001",
        pol_name="Shanghai",
        pod_name="Alexandria",
        expiry_date=object(),  # Will cause TypeError on date math
        status="Verified",
        is_importer_matched=True,
        is_exporter_matched=True,
        is_invoice_matched=True,
        is_ports_matched=True,
        has_discrepancies=False,
        is_active=True,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )

    with patch("modules.import_documentation.acid_session_service.logger") as mock_logger:
        res = enrich_acid_response(db, item)
        assert res.days_to_expiry == 0
        mock_logger.exception.assert_called_once()


# ── Sites 17, 18, 19: Smart Document Extractors ──────────────────────────────

def test_smart_document_extractors_ai_crash_logs_exception():
    """Negative: AI parser crashes in CommercialInvoice, PackingList, CargoShipping log and surface warnings."""
    from modules.smart_document_upload.extractors.commercial_invoice import CommercialInvoiceExtractor
    from modules.smart_document_upload.extractors.packing_list import PackingListExtractor
    from modules.smart_document_upload.extractors.cargo_shipping import CargoShippingExtractor

    with patch("modules.smart_document_upload.extractors.commercial_invoice.logger") as mock_inv_logger, \
         patch("modules.import_documentation.ai_document_parser.extract_commercial_invoice_data", side_effect=RuntimeError("AI invoice crash")):
        inv_res = CommercialInvoiceExtractor().extract("raw text", {})
        mock_inv_logger.exception.assert_called_once()
        assert "extraction_warning" in inv_res

    with patch("modules.smart_document_upload.extractors.packing_list.logger") as mock_pl_logger, \
         patch("modules.import_documentation.ai_document_parser.extract_packing_list_data", side_effect=RuntimeError("AI PL crash")):
        pl_res = PackingListExtractor().extract("raw text", {})
        mock_pl_logger.exception.assert_called_once()
        assert "extraction_warning" in pl_res

    with patch("modules.smart_document_upload.extractors.cargo_shipping.logger") as mock_bl_logger, \
         patch("modules.import_documentation.ai_document_parser._heuristic_multi_carrier_extractor", side_effect=RuntimeError("Heuristic BL crash")):
        bl_res = CargoShippingExtractor().extract("raw text", {})
        mock_bl_logger.exception.assert_called_once()
        assert "extraction_warning" in bl_res
