"""
Unit Tests for TASK-BE-09: LifecycleAutoSyncEngine (Centralized 25-Stage Master Timeline)
"""

from datetime import datetime, date, timedelta, timezone
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database.database import Base
from modules.import_files.model import ImportFile
from modules.lifecycle_board.model import ShipmentTimelineSnapshot, ShipmentStageActivity
from modules.customs_clearance.model import CustomsClearanceRecord
from modules.freight_booking.model import ShipmentBooking
from modules.lifecycle_board.sync_engine import LifecycleAutoSyncEngine, ORDERED_STAGES
import modules.lifecycle_board.service as service


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    session = Session()

    file1 = ImportFile(
        import_file_id=1,
        import_file_code="IMP-2026-0001",
        company_name="Sorour Logistics Co.",
        supplier_name="Global Vendor Corp",
        po_number="PO-2026-991",
        status="Under Customs Clearance",
        selected_scenario="Direct",
        file_opening_date=date(2026, 10, 1),
        acid_number="9988776655443322110",
        acid_issue_date=date(2026, 10, 5),
        acid_expiry_date=date(2026, 12, 31),
        progress_percent=30.0,
        is_active=True,
    )
    session.add(file1)

    act1 = ShipmentStageActivity(
        import_file_code="IMP-2026-0001",
        step_code="STEP_01",
        status="Completed",
        started_at="2026-10-01 10:00:00",
        completed_at="2026-10-02 14:00:00",
    )
    session.add(act1)

    session.commit()
    yield session
    session.close()


def test_sync_file_timeline_initializes_25_stages(db_session):
    res = LifecycleAutoSyncEngine.sync_file_timeline(db_session, import_file_id=1, commit=True)
    assert res["import_file_id"] == 1
    assert res["total_stages"] == 25
    assert len(res["snapshots"]) == 25

    # Check that all 25 codes exist in snapshot table
    saved = db_session.query(ShipmentTimelineSnapshot).filter_by(import_file_id=1).all()
    assert len(saved) == 25
    saved_codes = {s.stage_code for s in saved}
    assert saved_codes == set(ORDERED_STAGES)


def test_stage_status_and_event_enrichment(db_session):
    # Seed CustomsClearanceRecord with Dec 46 and tax coding/bank link dates
    clearance = CustomsClearanceRecord(
        clearance_code="CLR-2026-0001",
        import_file_id=1,
        declaration_46_no="DEC-46-9921",
        declaration_46_date=datetime(2026, 10, 15, 12, 0, 0),
        tariff_coding_date=datetime(2026, 10, 12, 10, 0, 0),
        bank_link_accepted_date=datetime(2026, 10, 13, 11, 0, 0),
        duty_payment_requested_date=datetime(2026, 10, 16, 9, 0, 0),
        customs_office_name="Alexandria Port",
        channel_type="Yellow Channel",
    )
    db_session.add(clearance)
    db_session.commit()

    res = LifecycleAutoSyncEngine.sync_file_timeline(db_session, import_file_id=1, commit=True)
    snapshots = {s.stage_code: s for s in res["snapshots"]}

    # STEP_01 was completed
    assert snapshots["STEP_01"].status == "COMPLETED"

    # STEP_05 had acid_number
    assert snapshots["STEP_05"].status == "COMPLETED"
    assert snapshots["STEP_05"].event_details_json["acid_number"] == "9988776655443322110"

    # STEP_12 has tariff coding and bank link details
    assert snapshots["STEP_12"].event_details_json["tariff_coding_date"] is not None
    assert snapshots["STEP_12"].event_details_json["bank_link_accepted_date"] is not None

    # STEP_13 has declaration 46 details
    assert snapshots["STEP_13"].status == "COMPLETED"
    assert snapshots["STEP_13"].event_details_json["declaration_46_no"] == "DEC-46-9921"
    assert snapshots["STEP_13"].event_details_json["channel_type"] == "Yellow Channel"


def test_advance_lifecycle_step_triggers_auto_sync(db_session):
    # Advance to STEP_06 (Freight Booking)
    service.advance_lifecycle_step_service(
        db=db_session,
        completed_step_code="STEP_05",
        import_file_id=1,
        target_step_codes=["STEP_06"],
        auto_complete_prior=True,
    )

    # Verify that timeline snapshots were automatically synced
    snap_05 = db_session.query(ShipmentTimelineSnapshot).filter_by(import_file_id=1, stage_code="STEP_05").first()
    snap_06 = db_session.query(ShipmentTimelineSnapshot).filter_by(import_file_id=1, stage_code="STEP_06").first()

    assert snap_05 is not None
    assert snap_05.status == "COMPLETED"
    assert snap_06 is not None
    assert snap_06.status in ("IN_PROGRESS", "COMPLETED", "DELAYED")
    if snap_06.status == "DELAYED":
        assert snap_06.is_bottleneck is True


def test_get_timeline_snapshots_service_summary(db_session):
    summary = service.get_timeline_snapshots_service(db_session, import_file_id=1)
    assert summary["import_file_id"] == 1
    assert summary["total_stages"] == 25
    assert summary["completed_count"] >= 1
    assert "overall_progress_percent" in summary
    assert len(summary["snapshots"]) == 25


def test_sla_cascade_upstream_delay_rolls_forward_uncompleted_stages(db_session):
    """
    Test SLA Cascade: A delay in an upstream completed stage pushes the planned dates
    of all subsequent uncompleted stages forward and records cascade_delay_days.
    """
    # File 1 base date is 2026-10-01.
    res1 = LifecycleAutoSyncEngine.sync_file_timeline(db_session, import_file_id=1, commit=True)
    snap_po_before = db_session.query(ShipmentTimelineSnapshot).filter_by(import_file_id=1, stage_code="STEP_08_PO").first()
    planned_before = snap_po_before.planned_date

    # Now, complete STEP_06 (Freight Booking) with a delayed completion
    act_06 = ShipmentStageActivity(
        import_file_code="IMP-2026-0001",
        step_code="STEP_06",
        status="Completed",
        started_at="2026-10-05 09:00:00",
        completed_at="2026-10-20 18:00:00",
    )
    db_session.add(act_06)
    db_session.commit()

    # Re-sync
    res2 = LifecycleAutoSyncEngine.sync_file_timeline(db_session, import_file_id=1, commit=True)
    snaps = {s.stage_code: s for s in res2["snapshots"]}

    # STEP_06 was completed on Oct 20
    assert snaps["STEP_06"].status == "COMPLETED"
    assert snaps["STEP_06"].actual_date == datetime(2026, 10, 20, 18, 0, 0)
    assert snaps["STEP_06"].is_bottleneck is True

    # STEP_07 (Freight Allocations, SLA: 2 days) should cascade from Oct 20 -> Oct 22
    assert snaps["STEP_07"].planned_date.date() >= date(2026, 10, 22)
    assert snaps["STEP_07"].event_details_json["cascade_delay_days"] > 0
    assert snaps["STEP_07"].event_details_json["baseline_planned_date"] is not None

    # STEP_08_PO should cascade further forward
    assert snaps["STEP_08_PO"].planned_date > planned_before
    assert snaps["STEP_08_PO"].event_details_json["cascade_delay_days"] > 0


def test_vessel_tracking_eta_delay_cascades_clearance_and_warehouse(db_session):
    """
    Test Vessel Tracking ETA Delay Cascade:
    When vessel tracking logs report an arrival delay, STEP_13 (Declaration 46)
    anchors to the updated ETA, cascading clearance steps and warehouse receiving.
    """
    from modules.freight_booking.model import ShipmentEtaTrackingLog

    # Create booking for File 1
    booking = ShipmentBooking(
        booking_code="BKG-TEST-001",
        import_file_id=1,
        etd=datetime(2026, 10, 5, 0, 0, 0),
        eta=datetime(2026, 10, 20, 0, 0, 0),
        vessel_name="WAN HAI 626",
        status="Sailed",
    )
    db_session.add(booking)
    db_session.flush()

    # Seed ETA tracking log with a 4-day delay (current_eta: 2026-10-24)
    log = ShipmentEtaTrackingLog(
        booking_id=booking.booking_id,
        import_file_id=1,
        tracking_date=datetime(2026, 10, 15, 12, 0, 0),
        vessel_location="Approaching Port Said",
        current_eta=datetime(2026, 10, 24, 8, 0, 0),
        delay_days=4,
    )
    db_session.add(log)
    db_session.commit()

    res = LifecycleAutoSyncEngine.sync_file_timeline(db_session, import_file_id=1, commit=True)
    snaps = {s.stage_code: s for s in res["snapshots"]}

    # Verify vessel arrival anchor was identified
    assert res["vessel_arrival_anchor"] is not None
    assert res["vessel_arrival_anchor"]["anchor_source"] == "tracking_log_current_eta"
    assert res["vessel_arrival_anchor"]["anchor_date"].date() == date(2026, 10, 24)

    # STEP_13 (Customs Declaration 46) must anchor to at least 2026-10-24
    assert snaps["STEP_13"].planned_date.date() >= date(2026, 10, 24)
    assert snaps["STEP_13"].event_details_json["vessel_anchor_source"] == "tracking_log_current_eta"

    # STEP_19 (Warehouse Receiving GRN) must cascade after port arrival
    assert snaps["STEP_19"].planned_date.date() > date(2026, 10, 24)
    assert snaps["STEP_19"].event_details_json["anchor_source"] == "tracking_log_current_eta"


def test_predicted_warehouse_eta_uses_similar_shipments_history(db_session):
    """
    Test Predicted Warehouse ETA Engine:
    Averages historical customs clearance duration from similar shipments sharing
    the same supplier or HS code, adding inland transport days.
    """
    # Seed historical completed similar shipment (File 2)
    file2 = ImportFile(
        import_file_id=2,
        import_file_code="IMP-2026-0002",
        company_name="Sorour Logistics Co.",
        supplier_name="Global Vendor Corp",
        file_opening_date=date(2026, 8, 1),
        status="Closed",
        is_active=True,
    )
    db_session.add(file2)
    db_session.flush()

    # Seed clearance record for File 2 with 4 days actual clearance duration (Arrival: Aug 10, Release: Aug 14)
    clr2 = CustomsClearanceRecord(
        clearance_code="CLR-2026-0002",
        import_file_id=2,
        port_arrival_date=datetime(2026, 8, 10, 8, 0, 0),
        release_date=datetime(2026, 8, 14, 16, 0, 0),
        status="Released",
    )
    db_session.add(clr2)

    # File 1 booking with ETA on 2026-11-01 and expected_warehouse_days = 6 (4d clearance + 2d inland)
    booking1 = db_session.query(ShipmentBooking).filter_by(import_file_id=1).first()
    if not booking1:
        booking1 = ShipmentBooking(
            booking_code="BKG-2026-0001",
            import_file_id=1,
            eta=datetime(2026, 11, 1, 10, 0, 0),
            expected_warehouse_days=6,
            status="Sailed",
        )
        db_session.add(booking1)
    else:
        booking1.eta = datetime(2026, 11, 1, 10, 0, 0)
        booking1.expected_warehouse_days = 6
    db_session.commit()

    # Calculate warehouse prediction
    pred = LifecycleAutoSyncEngine.calculate_predicted_warehouse_eta(
        db_session, import_file_id=1
    )

    assert pred is not None
    assert pred["anchor_source"] in ("booking_eta", "tracking_log_current_eta")
    assert pred["historical_clearance_avg_days"] == 4.0
    assert pred["inland_transport_days"] == 2
    assert pred["total_offset_days"] == 6

    # Predicted date = 2026-11-01 + 6 days = 2026-11-07
    expected_pred_date = date(2026, 11, 1) + timedelta(days=6)
    assert pred["predicted_date"].date() == expected_pred_date

    # Verify that booking.expected_warehouse_arrival_date was updated
    db_session.refresh(booking1)
    assert booking1.expected_warehouse_arrival_date is not None
    assert booking1.expected_warehouse_arrival_date.date() == expected_pred_date

    # Verify sync_file_timeline embeds this prediction in STEP_19 snapshot
    res = LifecycleAutoSyncEngine.sync_file_timeline(db_session, import_file_id=1, commit=True)
    snaps = {s.stage_code: s for s in res["snapshots"]}

    step_19_details = snaps["STEP_19"].event_details_json
    assert step_19_details["historical_clearance_avg_days"] == 4.0
    assert step_19_details["predicted_warehouse_arrival_date"] == str(expected_pred_date)
    assert "calculation_breakdown" in step_19_details


def test_sync_file_timeline_loads_settlement_and_closure_models(db_session):
    """F32:7: sync_file_timeline must query LandedCostSettlementRecord and ImportFileClosureRecord."""
    from modules.financial_settlement.model import LandedCostSettlementRecord
    from modules.file_closure.model import ImportFileClosureRecord

    settlement = LandedCostSettlementRecord(
        settlement_code="LCS-2026-0001",
        import_file_id=1,
        incoterm_code="FOB",
        total_landed_cost_egp=125000.0,
        status="Approved",
        is_active=True,
    )
    closure = ImportFileClosureRecord(
        closure_code="CLS-2026-0001",
        import_file_id=1,
        status="Closed",
        closed_at=datetime(2026, 11, 20, 10, 0, 0),
        is_active=True,
    )
    db_session.add(settlement)
    db_session.add(closure)
    db_session.commit()

    res = LifecycleAutoSyncEngine.sync_file_timeline(db_session, import_file_id=1, commit=True)
    snaps = {s.stage_code: s for s in res["snapshots"]}

    assert snaps["STEP_20"].event_details_json["settlement_code"] == "LCS-2026-0001"
    assert snaps["STEP_21"].event_details_json["closure_code"] == "CLS-2026-0001"


def test_f32_29_step_06_and_step_10_use_real_booking_columns(db_session):
    """F32:29: STEP_06 uses booking.status/booking_confirmation_date and STEP_10 uses booking.atd."""
    booking = ShipmentBooking(
        booking_code="BKG-F32-29",
        import_file_id=1,
        etd=datetime(2026, 10, 10, 8, 0, 0),
        atd=datetime(2026, 10, 11, 12, 0, 0),
        booking_confirmation_date=datetime(2026, 10, 6, 9, 0, 0),
        status="Confirmed",
        is_active=True,
    )
    db_session.add(booking)
    db_session.commit()

    res = LifecycleAutoSyncEngine.sync_file_timeline(db_session, import_file_id=1, commit=True)
    snaps = {s.stage_code: s for s in res["snapshots"]}

    assert snaps["STEP_06"].status == "COMPLETED"
    assert snaps["STEP_06"].actual_date == datetime(2026, 10, 6, 9, 0, 0)
    assert snaps["STEP_06"].event_details_json["baseline_planned_date"] == "2026-10-10"
    assert snaps["STEP_10"].event_details_json["baseline_planned_date"] == "2026-10-11"


def test_f32_29_step_19_uses_grn_code_and_arrival_datetime(db_session):
    """F32:29: STEP_19 uses WarehouseReceivingRecord.grn_code and arrival_datetime."""
    from modules.warehouse_receiving.model import WarehouseReceivingRecord

    wh = WarehouseReceivingRecord(
        grn_code="GRN-2026-0099",
        import_file_id=1,
        arrival_datetime=datetime(2026, 11, 5, 14, 30, 0),
        status="Goods Received",
        is_active=True,
    )
    db_session.add(wh)
    db_session.commit()

    res = LifecycleAutoSyncEngine.sync_file_timeline(db_session, import_file_id=1, commit=True)
    snaps = {s.stage_code: s for s in res["snapshots"]}

    assert snaps["STEP_19"].event_details_json["grn_number"] == "GRN-2026-0099"
    assert snaps["STEP_19"].status == "COMPLETED"
    assert snaps["STEP_19"].actual_date == datetime(2026, 11, 5, 14, 30, 0)


def test_f32_29_step_20_uses_total_landed_cost_status_and_date(db_session):
    """F32:29: STEP_20 uses total_landed_cost_egp, status in ('Approved', 'Closed'), and settlement date."""
    from modules.financial_settlement.model import LandedCostSettlementRecord

    imp = db_session.query(ImportFile).filter_by(import_file_id=1).first()
    imp.actual_landed_cost_calculated_at = datetime(2026, 11, 12, 16, 0, 0)
    settlement = LandedCostSettlementRecord(
        settlement_code="LCS-2026-0099",
        import_file_id=1,
        incoterm_code="FOB",
        total_landed_cost_egp=250000.0,
        status="Approved",
        is_active=True,
    )
    db_session.add(settlement)
    db_session.commit()

    res = LifecycleAutoSyncEngine.sync_file_timeline(db_session, import_file_id=1, commit=True)
    snaps = {s.stage_code: s for s in res["snapshots"]}

    assert snaps["STEP_20"].event_details_json["final_landed_cost"] == 250000.0
    assert snaps["STEP_20"].status == "COMPLETED"
    assert snaps["STEP_20"].actual_date == datetime(2026, 11, 12, 16, 0, 0)


def test_f32_29_step_20_draft_settlement_stays_open(db_session):
    """F32:29: Non-locked settlement status (Draft) must not mark STEP_20 COMPLETED."""
    from modules.financial_settlement.model import LandedCostSettlementRecord

    settlement = LandedCostSettlementRecord(
        settlement_code="LCS-2026-0100",
        import_file_id=1,
        incoterm_code="FOB",
        total_landed_cost_egp=90000.0,
        status="Draft",
        is_active=True,
    )
    db_session.add(settlement)
    db_session.commit()

    res = LifecycleAutoSyncEngine.sync_file_timeline(db_session, import_file_id=1, commit=True)
    snaps = {s.stage_code: s for s in res["snapshots"]}

    assert snaps["STEP_20"].event_details_json["final_landed_cost"] == 90000.0
    assert snaps["STEP_20"].status != "COMPLETED"


def test_f32_29_step_21_uses_closure_status(db_session):
    """F32:29: STEP_21 uses ImportFileClosureRecord.status instead of nonexistent is_closed."""
    from modules.file_closure.model import ImportFileClosureRecord

    closure = ImportFileClosureRecord(
        closure_code="CLS-2026-0099",
        import_file_id=1,
        status="Closed",
        closed_at=datetime(2026, 11, 20, 10, 0, 0),
        is_active=True,
    )
    db_session.add(closure)
    db_session.commit()

    res = LifecycleAutoSyncEngine.sync_file_timeline(db_session, import_file_id=1, commit=True)
    snaps = {s.stage_code: s for s in res["snapshots"]}

    assert snaps["STEP_21"].status == "COMPLETED"
    assert snaps["STEP_21"].actual_date == datetime(2026, 11, 20, 10, 0, 0)


def test_f32_29_no_nonexistent_model_columns_in_sync_engine():
    """F32:29: sync_engine.py must not reference any of the 13 nonexistent columns."""
    import ast
    from pathlib import Path
    from modules.warehouse_receiving.model import WarehouseReceivingRecord
    from modules.financial_settlement.model import LandedCostSettlementRecord
    from modules.file_closure.model import ImportFileClosureRecord

    model_map = {
        "imp": ImportFile,
        "booking": ShipmentBooking,
        "warehouse": WarehouseReceivingRecord,
        "settlement": LandedCostSettlementRecord,
        "closure": ImportFileClosureRecord,
    }
    src_path = Path("modules/lifecycle_board/sync_engine.py")
    tree = ast.parse(src_path.read_text(encoding="utf-8"))

    missing = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "getattr":
            if len(node.args) >= 2 and isinstance(node.args[0], ast.Name) and isinstance(node.args[1], ast.Constant):
                var, attr = node.args[0].id, node.args[1].value
                if var in model_map and isinstance(attr, str) and not hasattr(model_map[var], attr):
                    missing.append(f"L{node.lineno}: getattr({var}, {attr!r})")
        elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            var, attr = node.value.id, node.attr
            if var in model_map and not hasattr(model_map[var], attr):
                missing.append(f"L{node.lineno}: {var}.{attr}")

    assert missing == [], f"Nonexistent columns referenced: {missing}"


def test_f32_19_step_08_coo_never_uses_pickup_address(db_session):
    """F32:19: STEP_08_COO must never expose imp.pickup_address as country_of_origin."""
    imp = db_session.query(ImportFile).filter_by(import_file_id=1).first()
    imp.pickup_address = "123 Factory St, Milan"
    db_session.commit()

    res = LifecycleAutoSyncEngine.sync_file_timeline(db_session, import_file_id=1, commit=True)
    snaps = {s.stage_code: s for s in res["snapshots"]}
    details = snaps["STEP_08_COO"].event_details_json

    assert details["country_of_origin"] is None
    assert details["country_of_origin_source"] == "UNKNOWN"
    assert "123 Factory St, Milan" not in details.values()


def test_f32_19_step_08_coo_uses_active_coo_session_country_of_origin(db_session):
    """F32:19: STEP_08_COO reads country_of_origin from the active COO review session."""
    from modules.import_documentation.model import CertificateOfOriginReviewSession

    imp = db_session.query(ImportFile).filter_by(import_file_id=1).first()
    imp.pickup_address = "123 Factory St, Milan"
    db_session.add(
        CertificateOfOriginReviewSession(
            coo_review_code="COO-F32-19-01",
            import_file_id=1,
            exporter_name="Milan Exports SRL",
            importer_name="Sorour Logistics Co.",
            country_of_origin="  Italy  ",
            is_active=True,
        )
    )
    db_session.commit()

    res = LifecycleAutoSyncEngine.sync_file_timeline(db_session, import_file_id=1, commit=True)
    snaps = {s.stage_code: s for s in res["snapshots"]}
    details = snaps["STEP_08_COO"].event_details_json

    assert details["country_of_origin"] == "Italy"
    assert details["country_of_origin_source"] == "COO_SESSION"


def test_f32_19_step_08_coo_falls_back_to_coo_items_when_session_origin_blank(db_session):
    """F32:19: When session country_of_origin is blank, join distinct active item codes deterministically."""
    from modules.import_documentation.model import (
        CertificateOfOriginReviewSession,
        CooCertificateItem,
    )

    imp = db_session.query(ImportFile).filter_by(import_file_id=1).first()
    imp.pickup_address = "123 Factory St, Milan"
    coo_session = CertificateOfOriginReviewSession(
        coo_review_code="COO-F32-19-02",
        import_file_id=1,
        exporter_name="EU Hub GmbH",
        importer_name="Sorour Logistics Co.",
        country_of_origin="   ",
        is_active=True,
    )
    db_session.add(coo_session)
    db_session.flush()

    db_session.add_all([
        CooCertificateItem(
            coo_review_id=coo_session.coo_review_id,
            origin_country_code="it",
            inclusion_status="INCLUDED",
            line_preferential_status="PREFERENTIAL",
            is_active=True,
        ),
        CooCertificateItem(
            coo_review_id=coo_session.coo_review_id,
            origin_country_code="DE",
            inclusion_status="INCLUDED",
            line_preferential_status="PREFERENTIAL",
            is_active=True,
        ),
        CooCertificateItem(
            coo_review_id=coo_session.coo_review_id,
            origin_country_code="IT",
            inclusion_status="INCLUDED",
            line_preferential_status="PREFERENTIAL",
            is_active=True,
        ),
        CooCertificateItem(
            coo_review_id=coo_session.coo_review_id,
            origin_country_code="  ",
            inclusion_status="INCLUDED",
            line_preferential_status="UNDETERMINED",
            is_active=True,
        ),
        CooCertificateItem(
            coo_review_id=coo_session.coo_review_id,
            origin_country_code=None,
            inclusion_status="NOT_MENTIONED",
            line_preferential_status="UNDETERMINED",
            is_active=True,
        ),
        CooCertificateItem(
            coo_review_id=coo_session.coo_review_id,
            origin_country_code="FR",
            inclusion_status="INCLUDED",
            line_preferential_status="PREFERENTIAL",
            is_active=False,
        ),
        CooCertificateItem(
            coo_review_id=coo_session.coo_review_id,
            origin_country_code="ES",
            inclusion_status="EXPLICITLY_EXCLUDED",
            line_preferential_status="NON_PREFERENTIAL",
            is_active=True,
        ),
        CooCertificateItem(
            coo_review_id=coo_session.coo_review_id,
            origin_country_code="PT",
            inclusion_status="NOT_MENTIONED",
            line_preferential_status="UNDETERMINED",
            is_active=True,
        ),
    ])
    db_session.commit()

    res = LifecycleAutoSyncEngine.sync_file_timeline(db_session, import_file_id=1, commit=True)
    snaps = {s.stage_code: s for s in res["snapshots"]}
    details = snaps["STEP_08_COO"].event_details_json

    assert details["country_of_origin"] == "DE, IT"
    assert details["country_of_origin_source"] == "COO_ITEMS"


def test_f32_19_step_08_coo_ignores_inactive_coo_session(db_session):
    """F32:19: Soft-deleted/inactive COO sessions must be ignored."""
    from modules.import_documentation.model import (
        CertificateOfOriginReviewSession,
        CooCertificateItem,
    )

    imp = db_session.query(ImportFile).filter_by(import_file_id=1).first()
    imp.pickup_address = "123 Factory St, Milan"
    coo_session = CertificateOfOriginReviewSession(
        coo_review_code="COO-F32-19-03",
        import_file_id=1,
        exporter_name="Old Exporter",
        importer_name="Sorour Logistics Co.",
        country_of_origin="Germany",
        is_active=False,
    )
    db_session.add(coo_session)
    db_session.flush()
    db_session.add(
        CooCertificateItem(
            coo_review_id=coo_session.coo_review_id,
            origin_country_code="DE",
            inclusion_status="INCLUDED",
            line_preferential_status="PREFERENTIAL",
            is_active=True,
        )
    )
    db_session.commit()

    res = LifecycleAutoSyncEngine.sync_file_timeline(db_session, import_file_id=1, commit=True)
    snaps = {s.stage_code: s for s in res["snapshots"]}
    details = snaps["STEP_08_COO"].event_details_json

    assert details["country_of_origin"] is None
    assert details["country_of_origin_source"] == "UNKNOWN"


def test_f32_19_step_08_coo_prefers_latest_active_session(db_session):
    """F32:19: Latest active COO review session wins deterministically by coo_review_id DESC."""
    from modules.import_documentation.model import CertificateOfOriginReviewSession

    db_session.add(
        CertificateOfOriginReviewSession(
            coo_review_code="COO-F32-19-04A",
            import_file_id=1,
            exporter_name="Spain Co",
            importer_name="Sorour Logistics Co.",
            country_of_origin="Spain",
            is_active=True,
        )
    )
    db_session.flush()
    db_session.add(
        CertificateOfOriginReviewSession(
            coo_review_code="COO-F32-19-04B",
            import_file_id=1,
            exporter_name="France Co",
            importer_name="Sorour Logistics Co.",
            country_of_origin="France",
            is_active=True,
        )
    )
    db_session.flush()
    db_session.add(
        CertificateOfOriginReviewSession(
            coo_review_code="COO-F32-19-04C",
            import_file_id=1,
            exporter_name="Japan Co",
            importer_name="Sorour Logistics Co.",
            country_of_origin="Japan",
            is_active=False,
        )
    )
    db_session.commit()

    res = LifecycleAutoSyncEngine.sync_file_timeline(db_session, import_file_id=1, commit=True)
    snaps = {s.stage_code: s for s in res["snapshots"]}
    details = snaps["STEP_08_COO"].event_details_json

    assert details["country_of_origin"] == "France"
    assert details["country_of_origin_source"] == "COO_SESSION"


def test_f32_19_step_08_coo_blank_session_without_items_returns_unknown(db_session):
    """F32:19: Active COO session with blank origin and no item codes returns None / UNKNOWN."""
    from modules.import_documentation.model import CertificateOfOriginReviewSession

    db_session.add(
        CertificateOfOriginReviewSession(
            coo_review_code="COO-F32-19-05",
            import_file_id=1,
            exporter_name="Unknown Exporter",
            importer_name="Sorour Logistics Co.",
            country_of_origin="",
            is_active=True,
        )
    )
    db_session.commit()

    res = LifecycleAutoSyncEngine.sync_file_timeline(db_session, import_file_id=1, commit=True)
    snaps = {s.stage_code: s for s in res["snapshots"]}
    details = snaps["STEP_08_COO"].event_details_json

    assert details["country_of_origin"] is None
    assert details["country_of_origin_source"] == "UNKNOWN"


def test_f32_19_no_pickup_address_or_exporter_country_in_sync_engine():
    """F32:19: sync_engine.py must not use pickup_address or foreign_exporter_country."""
    from pathlib import Path

    sync_path = Path(__file__).resolve().parents[2] / "modules" / "lifecycle_board" / "sync_engine.py"
    src = sync_path.read_text(encoding="utf-8")
    assert "pickup_address" not in src
    assert "foreign_exporter_country" not in src


def test_f32_19_resolve_stage_details_default_coo_origin_returns_unknown(db_session):
    """F32:19: Direct call to _resolve_stage_details for STEP_08_COO defaults to None / UNKNOWN."""
    imp = db_session.query(ImportFile).filter_by(import_file_id=1).first()
    imp.pickup_address = "123 Factory St, Milan"
    _, _, _, details, _ = LifecycleAutoSyncEngine._resolve_stage_details(
        stage_code="STEP_08_COO",
        imp=imp,
        act=None,
        clearance=None,
        booking=None,
        bdoc=None,
        warehouse=None,
        settlement=None,
        closure=None,
        running_planned_date=datetime(2026, 10, 1),
    )
    assert details["country_of_origin"] is None
    assert details["country_of_origin_source"] == "UNKNOWN"


def test_f32_19_resolve_coo_origin_propagates_db_errors():
    """F32:19: _resolve_coo_origin must not swallow DB or programming errors."""
    from unittest.mock import MagicMock
    from sqlalchemy.exc import OperationalError

    broken_db = MagicMock()
    broken_db.query.side_effect = OperationalError("SELECT 1", {}, Exception("db down"))

    with pytest.raises(OperationalError):
        LifecycleAutoSyncEngine._resolve_coo_origin(broken_db, import_file_id=1)


def test_f32_19_step_08_coo_only_excluded_and_not_mentioned_items_return_unknown(db_session):
    """F32:19: When all active COO items are EXPLICITLY_EXCLUDED or NOT_MENTIONED, origin stays UNKNOWN."""
    from modules.import_documentation.model import (
        CertificateOfOriginReviewSession,
        CooCertificateItem,
    )

    coo_session = CertificateOfOriginReviewSession(
        coo_review_code="COO-F32-19-06",
        import_file_id=1,
        exporter_name="Mixed Origin Co",
        importer_name="Sorour Logistics Co.",
        country_of_origin="",
        is_active=True,
    )
    db_session.add(coo_session)
    db_session.flush()
    db_session.add_all([
        CooCertificateItem(
            coo_review_id=coo_session.coo_review_id,
            origin_country_code="CN",
            inclusion_status="EXPLICITLY_EXCLUDED",
            line_preferential_status="NON_PREFERENTIAL",
            is_active=True,
        ),
        CooCertificateItem(
            coo_review_id=coo_session.coo_review_id,
            origin_country_code="TR",
            inclusion_status="NOT_MENTIONED",
            line_preferential_status="UNDETERMINED",
            is_active=True,
        ),
    ])
    db_session.commit()

    res = LifecycleAutoSyncEngine.sync_file_timeline(db_session, import_file_id=1, commit=True)
    snaps = {s.stage_code: s for s in res["snapshots"]}
    details = snaps["STEP_08_COO"].event_details_json

    assert details["country_of_origin"] is None
    assert details["country_of_origin_source"] == "UNKNOWN"



