"""Synthetic unit tests for P01 runtime safety fixes: V03, V06, V12."""

from datetime import date, datetime
from types import SimpleNamespace

import pytest

from modules.common.incoterm_freight_rules import IMPORTER_PAYS_FREIGHT
from modules.financial_settlement import actual_settlement_service as settlement_svc
from modules.freight_booking.model import ShipmentBooking
from modules.freight_booking.service import (
    ETA_SOURCE_ESTIMATED,
    ETA_SOURCE_MANUAL,
    calculate_transit_time_and_costs,
)


# ---------------------------------------------------------------------------
# V03: IMPORTER_PAYS_FREIGHT import in actual_settlement_service (CLO-02)
# ---------------------------------------------------------------------------

def _make_stub_sim(*, freight_status: str, total_freight_egp: float, incoterm: str):
    return SimpleNamespace(
        freight_status=freight_status,
        total_freight_egp=total_freight_egp,
        incoterm=incoterm,
        total_fob_egp=100000.0,
        total_insurance_egp=0.0,
        total_customs_and_taxes_egp=0.0,
        total_customs_duty_egp=0.0,
        total_vat_and_fees_egp=0.0,
        total_clearance_and_port_egp=0.0,
        total_inland_transport_egp=0.0,
        total_other_expenses_egp=0.0,
        total_expenses_egp=total_freight_egp,
        total_landed_cost_egp=100000.0 + total_freight_egp,
        average_markup_factor=1.0,
        items_breakdown=[],
    )


def _run_clo02_with_sim(monkeypatch, sim, *, agg_freight_status: str, incoterm_code: str):
    imp = SimpleNamespace(
        import_file_id=99,
        import_file_code="IMP-V03-001",
        supplier_name="Test Supplier",
        incoterm_code=incoterm_code,
        estimated_cost=0.0,
        file_opening_date=None,
        hs_code="",
        shipment_mode="SEA",
    )
    agg = SimpleNamespace(
        messages=[],
        invoices=[],
        currency="USD",
        exchange_rate=50.0,
        freight_status=agg_freight_status,
    )

    monkeypatch.setattr(settlement_svc, "require_active", lambda *args, **kwargs: imp)
    monkeypatch.setattr(settlement_svc, "get_float_parameter", lambda *args, **kwargs: 0.0)
    monkeypatch.setattr(settlement_svc, "SettlementFx", lambda *args, **kwargs: object())
    monkeypatch.setattr(settlement_svc, "simulate_estimated_landed_cost_service", lambda *args, **kwargs: sim)
    monkeypatch.setattr(settlement_svc, "aggregate_shipment_invoices_service", lambda *args, **kwargs: agg)
    monkeypatch.setattr(settlement_svc, "file_po_line_shares", lambda *args, **kwargs: [])

    response, _ = settlement_svc._calculate_actual_landed_cost(db=None, import_file_id=99)
    return response


@pytest.mark.parametrize(
    "freight_status,total_freight_egp,incoterm,expected_est_freight",
    [
        # NOT_APPLICABLE on exporter-pays incoterm -> numeric 0.0, no NameError
        ("NOT_APPLICABLE", 0.0, "CIF", 0.0),
        # Non-MISSING status with zero freight on importer-pays incoterm -> None (no estimate)
        ("CONFIRMED", 0.0, "FOB", None),
        # Explicit MISSING status always yields None even for CIF
        ("MISSING", 0.0, "CIF", None),
        # Non-zero estimated freight on importer-pays incoterm -> preserved
        ("CONFIRMED", 2500.0, "FOB", 2500.0),
    ],
)
def test_v03_clo02_importer_pays_freight_no_name_error(
    monkeypatch,
    freight_status,
    total_freight_egp,
    incoterm,
    expected_est_freight,
):
    assert settlement_svc.IMPORTER_PAYS_FREIGHT is IMPORTER_PAYS_FREIGHT
    sim = _make_stub_sim(
        freight_status=freight_status,
        total_freight_egp=total_freight_egp,
        incoterm=incoterm,
    )
    res = _run_clo02_with_sim(
        monkeypatch,
        sim,
        agg_freight_status=freight_status,
        incoterm_code=incoterm,
    )
    freight_cat = next(c for c in res.categories_breakdown if c.category == "Freight")
    assert freight_cat.estimated_egp == expected_est_freight


# ---------------------------------------------------------------------------
# V06: Avoid double-counting departure delay in warehouse ETA
# ---------------------------------------------------------------------------

def test_v06_derived_from_atd_does_not_double_count_departure_delay():
    booking = ShipmentBooking(
        etd=datetime(2026, 8, 1, 8, 0),
        atd=datetime(2026, 8, 5, 8, 0),  # 4 days late vs ETD
        transit_time_days=15,
        eta=None,
        expected_warehouse_days=7,
    )
    calculate_transit_time_and_costs(booking)

    assert booking.eta_source == ETA_SOURCE_ESTIMATED
    assert booking.eta == datetime(2026, 8, 20, 8, 0)  # ATD + 15
    assert booking.departure_delay_days == 4
    # Must NOT add departure_delay_days a second time (would wrongly be Aug 31)
    assert booking.expected_warehouse_arrival_date == datetime(2026, 8, 27, 8, 0)

    # Re-running on an unrelated update (e.g. changing expected_warehouse_days) stays idempotent
    booking.expected_warehouse_days = 10
    calculate_transit_time_and_costs(booking)
    assert booking.departure_delay_days == 4
    assert booking.expected_warehouse_arrival_date == datetime(2026, 8, 30, 8, 0)


def test_v06_manual_eta_adds_departure_delay_once():
    booking = ShipmentBooking(
        etd=datetime(2026, 8, 1, 8, 0),
        eta=datetime(2026, 8, 20, 8, 0),
        atd=datetime(2026, 8, 5, 8, 0),  # 4 days late vs ETD
        expected_warehouse_days=5,
    )
    calculate_transit_time_and_costs(booking)

    assert booking.eta_source == ETA_SOURCE_MANUAL
    assert booking.departure_delay_days == 4
    # Manual ETA Aug 20 + 4 delay + 5 warehouse = Aug 29
    assert booking.expected_warehouse_arrival_date == datetime(2026, 8, 29, 8, 0)


def test_v06_explicit_manual_source_adds_departure_delay_once():
    booking = ShipmentBooking(
        etd=datetime(2026, 9, 10, 0, 0),
        eta=datetime(2026, 10, 1, 0, 0),
        eta_source=ETA_SOURCE_MANUAL,
        atd=datetime(2026, 9, 13, 0, 0),  # 3 days late vs ETD
        expected_warehouse_days=7,
    )
    calculate_transit_time_and_costs(booking)

    assert booking.eta_source == ETA_SOURCE_MANUAL
    assert booking.departure_delay_days == 3
    # Planned ETA Oct 1 + 3 delay + 7 warehouse = Oct 11
    assert booking.expected_warehouse_arrival_date == datetime(2026, 10, 11, 0, 0)


def test_v06_estimated_eta_with_zero_transit_still_adds_departure_delay_once():
    booking = ShipmentBooking(
        etd=datetime(2026, 8, 1, 8, 0),
        eta=datetime(2026, 8, 1, 8, 0),  # ETD-derived same-day ETA (transit_time_days == 0)
        eta_source=ETA_SOURCE_ESTIMATED,
        atd=datetime(2026, 8, 5, 8, 0),  # 4 days late vs ETD
        transit_time_days=0,
        total_transit_days=0,
        expected_warehouse_days=7,
    )
    calculate_transit_time_and_costs(booking)

    assert booking.eta_source == ETA_SOURCE_ESTIMATED
    assert booking.transit_time_days == 0
    assert booking.departure_delay_days == 4
    # Must add departure_delay_days once instead of silently dropping it: Aug 1 + 4 delay + 7 warehouse = Aug 12
    assert booking.expected_warehouse_arrival_date == datetime(2026, 8, 12, 8, 0)

    # Re-running stays idempotent
    calculate_transit_time_and_costs(booking)
    assert booking.departure_delay_days == 4
    assert booking.expected_warehouse_arrival_date == datetime(2026, 8, 12, 8, 0)


def test_v06_confirm_departure_with_estimated_zero_transit_preserves_delay(monkeypatch):
    from modules.freight_booking import service as fb_service
    from modules.freight_booking.schemas import ShipmentDepartureConfirm

    booking = ShipmentBooking(
        booking_id=77,
        booking_code="BKG-V06-ZERO",
        status="Confirmed",
        etd=datetime(2026, 8, 1, 8, 0),
        eta=datetime(2026, 8, 1, 8, 0),
        eta_source=ETA_SOURCE_ESTIMATED,
        transit_time_days=0,
        total_transit_days=0,
        expected_warehouse_days=7,
    )

    class _NoOpDB:
        def commit(self):
            pass

        def refresh(self, _obj):
            pass

    monkeypatch.setattr(fb_service, "get_booking_service", lambda db, bid: booking)
    monkeypatch.setattr(fb_service.validators, "validate_can_depart", lambda b: None)
    monkeypatch.setattr(fb_service, "cairo_today", lambda: date(2026, 8, 10))
    monkeypatch.setattr(fb_service, "_sync_import_file_on_departure", lambda db, b: None)
    monkeypatch.setattr(fb_service, "best_effort", lambda *args, **kwargs: None)

    payload = ShipmentDepartureConfirm(
        actual_departure_date=datetime(2026, 8, 5, 8, 0),
        shipped_on_board_date=date(2026, 8, 5),
        bill_of_lading_no="BL-V06-ZERO",
    )
    updated = fb_service.confirm_departure_and_bol_service(_NoOpDB(), 77, payload, user="tester")

    assert updated.atd == datetime(2026, 8, 5, 8, 0)
    assert updated.departure_delay_days == 4
    # ETD-derived zero-transit ETA is preserved AND delay is applied to warehouse arrival
    assert updated.eta == datetime(2026, 8, 1, 8, 0)
    assert updated.expected_warehouse_arrival_date == datetime(2026, 8, 12, 8, 0)


def test_v06_confirm_leg_actual_schedule_syncs_atd_before_recalculating_estimated_eta(monkeypatch):
    from modules.freight_booking import service as fb_service

    booking = ShipmentBooking(
        booking_id=88,
        booking_code="BKG-V06-LEG",
        import_file_id=None,
        status="Confirmed",
        etd=datetime(2026, 8, 1, 8, 0),
        eta=datetime(2026, 8, 16, 8, 0),  # Previously derived from ETD + 15 days
        eta_source=ETA_SOURCE_ESTIMATED,
        transit_time_days=15,
        total_transit_days=15,
        atd=None,
        routing_legs_data=[
            {
                "leg_sequence": 1,
                "planned_etd": "2026-08-01T08:00:00",
                "planned_eta": None,
                "transit_days": 15,
                "dwell_days": 0,
                "status": "Planned",
            }
        ],
    )

    class _FakeTrackingQuery:
        def filter(self, *args, **kwargs):
            return self

        def first(self):
            return None

    class _FakeLegDB:
        def commit(self):
            pass

        def refresh(self, _obj):
            pass

        def query(self, _model):
            return _FakeTrackingQuery()

    monkeypatch.setattr(fb_service, "get_booking_service", lambda db, bid: booking)

    updated = fb_service.confirm_leg_actual_schedule(
        db=_FakeLegDB(),
        booking_id=88,
        leg_sequence=1,
        actual_atd=datetime(2026, 8, 5, 8, 0),  # 4 days late
    )

    # ATD must be synced BEFORE recalculation so ETD-derived ETA refreshes to ATD + 15 = Aug 20
    assert updated.atd == datetime(2026, 8, 5, 8, 0)
    assert updated.eta_source == ETA_SOURCE_ESTIMATED
    assert updated.eta == datetime(2026, 8, 20, 8, 0)
    assert updated.expected_warehouse_arrival_date == datetime(2026, 9, 2, 8, 0)  # Aug 20 + 13 site days

    # Subsequent single-leg recalculation must keep ATD-derived ETA and not drop/double-count delay
    updated.routing_legs_data = []
    updated.expected_warehouse_days = 7
    calculate_transit_time_and_costs(updated)
    assert updated.departure_delay_days == 4
    assert updated.expected_warehouse_arrival_date == datetime(2026, 8, 27, 8, 0)


# ---------------------------------------------------------------------------
# V12: Central archive safe booking attributes and match_status / draft_value
# ---------------------------------------------------------------------------

class _FakeQuery:
    def __init__(self, result):
        self._result = result

    def filter(self, *args, **kwargs):
        return self

    def order_by(self, *args, **kwargs):
        return self

    def first(self):
        return self._result


class _FakeArchiveDB:
    def __init__(self, mapping):
        self._mapping = mapping

    def query(self, model):
        return _FakeQuery(self._mapping.get(model))


def test_v12_central_archive_handles_booking_attrs_and_match_status_keys():
    from modules.import_companies.model import ImportCompany
    from modules.import_documentation.model import (
        CertificateOfOriginReviewSession,
        DraftBLReviewSession,
        InspectionCertificateReviewSession,
    )
    from modules.import_documentation.shipment_document_service import get_central_archive_service
    from modules.import_files.model import ImportFile
    from modules.suppliers.model import Supplier

    imp_file = SimpleNamespace(
        import_file_id=10,
        import_file_code="IMP-V12-001",
        custom_file_number="CF-10",
        company_id=1,
        company_name="Sorour Co",
        supplier_id=2,
        supplier_name="Global Exporter",
        acid_number="1234567890123456789",
        pi_number="PI-10",
        estimated_cost=5000.0,
        estimated_cost_currency="USD",
        country_of_origin="Germany",
    )
    company = SimpleNamespace(importer_name="Sorour Co")
    supplier = SimpleNamespace(company_name="Global Exporter", foreign_exporter_country="Germany")

    # Real ShipmentBooking model lacks packages_count and gross_weight attributes
    booking = ShipmentBooking(
        booking_code="BKG-V12-001",
        import_file_id=10,
        booking_confirmation_no="MSC-V12",
        shipping_line_name="MSC",
        vessel_name="MSC TEST",
        voyage_number="V12",
    )
    assert not hasattr(booking, "packages_count")
    assert not hasattr(booking, "gross_weight")

    bl_review = SimpleNamespace(
        comparison_matrix=[
            {
                "field_key": "acid_number",
                "field_label_ar": "رقم القيد الجمركي ACID",
                "system_value": "1234567890123456789",
                "draft_value": "WRONG-ACID",
                "match_status": "MISMATCH_CRITICAL",
                "severity": "BLOCKING",
                "details": "ACID mismatch",
            },
            {
                "field": "port_of_discharge",
                "bl_val": "OLD-PORT",
                "sys_val": "ALEXANDRIA",
                "status": "MISMATCH_MINOR",
                "severity": "WARNING",
            },
        ],
        status="Modifications Requested",
        draft_bl_number="DRAFT-BL-12",
        shipping_line="MSC",
        vessel_name="MSC TEST",
        voyage_number="V12",
        container_summary="1x40HC",
        updated_at=None,
    )
    coo_review = SimpleNamespace(
        comparison_matrix=[
            {
                "field_key": "country_of_origin",
                "field_label_ar": "بلد المنشأ",
                "system_value": "Germany",
                "draft_value": "China",
                "match_status": "MISMATCH_CRITICAL",
                "severity": "BLOCKING",
                "details": "Origin mismatch",
            }
        ],
        certificate_type="EUR.1",
        status="Correction Requested",
        certificate_number="COO-12",
        country_of_origin="Germany",
        exporter_name="Global Exporter",
        importer_name="Sorour Co",
        raw_input_text=None,
        updated_at=None,
    )
    inspection_review = SimpleNamespace(
        comparison_matrix=[
            {
                "field_key": "standard_spec",
                "field_label_ar": "المواصفة القياسية",
                "system_value": "ISO-9001",
                "draft_value": "ISO-14001",
                "match_status": "MISMATCH_MINOR",
                "severity": "WARNING",
                "details": "Spec mismatch",
            }
        ],
        inspection_agency="COTECNA",
        status="Discrepancy_Accepted",
        certificate_number="INSP-12",
        inspection_type="COC",
        regulatory_authority="GOEIC",
        standard_specification="ISO-9001",
        raw_input_text=None,
        updated_at=None,
    )

    fake_db = _FakeArchiveDB(
        {
            ImportFile: imp_file,
            ImportCompany: company,
            Supplier: supplier,
            ShipmentBooking: booking,
            DraftBLReviewSession: bl_review,
            CertificateOfOriginReviewSession: coo_review,
            InspectionCertificateReviewSession: inspection_review,
        }
    )

    archive = get_central_archive_service(fake_db, import_file_id=10)

    # (a) Safe fallbacks when po_reconciliation is None and booking lacks attrs
    assert archive.total_packages == 0
    assert archive.total_gross_weight_kg == 0.0

    # (b) Discrepancies detected across BL (both new & legacy keys), COO, and Inspection
    assert len(archive.draft_bl.discrepancies) == 2
    assert "WRONG-ACID" in archive.draft_bl.discrepancies[0]["issue"]
    assert "1234567890123456789" in archive.draft_bl.discrepancies[0]["issue"]
    assert archive.draft_bl.discrepancies[0]["field"] == "رقم القيد الجمركي ACID"
    assert "OLD-PORT" in archive.draft_bl.discrepancies[1]["issue"]
    assert "ALEXANDRIA" in archive.draft_bl.discrepancies[1]["issue"]

    assert len(archive.certificate_of_origin.discrepancies) == 1
    assert archive.certificate_of_origin.discrepancies[0]["severity"] == "CRITICAL"
    assert archive.certificate_of_origin.discrepancies[0]["field"] == "بلد المنشأ"

    assert len(archive.inspection_certificate.discrepancies) == 1
    assert archive.inspection_certificate.discrepancies[0]["severity"] == "WARNING"
    assert archive.inspection_certificate.discrepancies[0]["field"] == "المواصفة القياسية"

    assert archive.total_critical_discrepancies == 2
    assert archive.total_warning_discrepancies == 2
    assert archive.readiness_status == "ACTION_REQUIRED"
