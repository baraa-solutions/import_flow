import pytest
from datetime import datetime, date
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient

import main
from database.database import Base, get_db
from modules.import_files.model import ImportFile
from modules.freight_booking.model import ShipmentBooking
from modules.customs_clearance.model import CustomsClearanceRecord
from modules.warehouse_receiving.model import WarehouseReceivingRecord
from modules.file_closure.schemas import ShipmentAuditTimelineResponse, UpdateMeetingDirectivesPayload
from modules.file_closure.service import (
    get_shipment_audit_timeline_service,
    update_audit_meeting_directives_service,
)

SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"
engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(scope="function")
def db_session():
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)


def test_get_shipment_audit_timeline_service_full(db_session):
    # 1. Seed sample ImportFile
    imp = ImportFile(
        import_file_code="IMP-2026-TEST-36",
        custom_file_number="PET-STOCK-TEST",
        company_name="Test Importer Co.",
        supplier_name="Test Supplier Ltd.",
        status="Open",
        progress_percent=65.0,
        is_active=True,
    )
    db_session.add(imp)
    db_session.flush()

    # 2. Seed Booking
    bkg = ShipmentBooking(
        booking_code="BKG-2026-TEST",
        booking_confirmation_no="THXJ-TEST-001",
        import_file_id=imp.import_file_id,
        shipping_line_name="Maersk Line",
        etd=datetime(2026, 9, 25, 10, 0, 0),
        atd=datetime(2026, 9, 25, 12, 0, 0),
        eta=datetime(2026, 10, 23, 18, 0, 0),
        free_demurrage_days=14,
        is_active=True,
    )
    db_session.add(bkg)

    # 3. Seed Customs Clearance
    clr = CustomsClearanceRecord(
        clearance_code="CLR-2026-TEST",
        import_file_id=imp.import_file_id,
        declaration_46_no="DEC-46-TEST",
        port_arrival_date=datetime(2026, 10, 19, 8, 0, 0),
        free_days_allowed=5,
        is_active=True,
    )
    db_session.add(clr)
    db_session.commit()

    # 4. Invoke service
    res = get_shipment_audit_timeline_service(db_session, imp.import_file_id)

    assert isinstance(res, ShipmentAuditTimelineResponse)
    assert res.import_file_id == imp.import_file_id
    assert res.import_file_code == "IMP-2026-TEST-36"
    assert res.company_name == "Test Importer Co."
    assert res.supplier_name == "Test Supplier Ltd."
    assert res.shipping_line_name == "Maersk Line"
    assert res.bill_of_lading_no == "THXJ-TEST-001"

    # Financial Radar asserts
    radar = res.financial_radar
    assert radar.port_storage_start_date == "2026-10-24"
    assert radar.port_storage_free_days == 5
    assert radar.demurrage_start_date == "2026-11-02"
    assert radar.demurrage_free_days == 14
    assert radar.expected_warehouse_delivery_date == "2026-10-28"

    # Milestones count assert
    assert len(res.milestones) == 39  # 36 core + 3 delivery/container targets
    
    # Verify critical watchpoints exist
    storage_mile = next((m for m in res.milestones if m.code == "MILE_20"), None)
    assert storage_mile is not None
    assert storage_mile.is_critical_watchpoint is True
    assert storage_mile.planned_date == "2026-10-24"

    demurrage_mile = next((m for m in res.milestones if m.code == "MILE_21"), None)
    assert demurrage_mile is not None
    assert demurrage_mile.is_critical_watchpoint is True
    assert demurrage_mile.planned_date == "2026-11-02"


def test_update_audit_meeting_directives_service(db_session):
    imp = ImportFile(
        import_file_code="IMP-2026-TEST-NOTE",
        company_name="Co",
        supplier_name="Sup",
        status="Open",
        is_active=True,
    )
    db_session.add(imp)
    db_session.commit()

    new_note = "توجيهات الاجتماع: سرعة إنهاء سداد المطالبة قبل موعد الأرضيات."
    resp = update_audit_meeting_directives_service(db_session, imp.import_file_id, new_note, user="Eng. Sorour")

    assert resp["success"] is True
    assert resp["meeting_directives"] == new_note

    # Verify reload
    reloaded = get_shipment_audit_timeline_service(db_session, imp.import_file_id)
    assert reloaded.meeting_directives == new_note


def test_shipment_audit_timeline_maps_real_records_without_hardcoded_values(db_session):
    from modules.lifecycle_board.model import ShipmentTimelineSnapshot

    imp = ImportFile(
        import_file_code="IMP-2026-REAL-01",
        company_name="Real Importer",
        supplier_name="Real Supplier",
        status="Open",
        current_step_code="STEP_12",
        booking_no="MSK-BOOK-99",
        bl_number="MSK-BL-99",
        acid_number="1234567890123456789",
        acid_request_date=date(2026, 11, 2),
        acid_issue_date=date(2026, 11, 5),
        acid_expiry_date=date(2027, 2, 5),
        form4_no="F4-REAL-01",
        form4_request_date=date(2026, 12, 1),
        form4_received_date=date(2026, 12, 4),
        customs_release_permit_no="REL-REAL-01",
        customs_released_at=datetime(2026, 12, 10, 14, 0, 0),
        empty_containers_returned_at=datetime(2026, 12, 15, 10, 0, 0),
        empty_containers_eir_numbers="EIR-REAL-01",
        is_active=True,
    )
    db_session.add(imp)
    db_session.flush()

    db_session.add(
        ShipmentBooking(
            booking_code="BKG-REAL-01",
            booking_confirmation_no="MSK-BOOK-99",
            bill_of_lading_no="MSK-BL-99",
            import_file_id=imp.import_file_id,
            shipping_line_name="Maersk",
            pol_name="Rotterdam",
            pod_name="Sokhna",
            booking_request_date=datetime(2026, 11, 8, 9, 0, 0),
            booking_confirmation_date=datetime(2026, 11, 9, 9, 0, 0),
            etd=datetime(2026, 11, 15, 12, 0, 0),
            atd=datetime(2026, 11, 16, 6, 0, 0),
            eta=datetime(2026, 12, 5, 18, 0, 0),
            ata=datetime(2026, 12, 6, 8, 0, 0),
            free_demurrage_days=21,
            is_active=True,
        )
    )
    db_session.add(
        ShipmentTimelineSnapshot(
            import_file_id=imp.import_file_id,
            stage_code="STEP_12",
            stage_name_ar="نموذج 4",
            stage_name_en="Form 4",
            phase_number=4,
            planned_date=datetime(2026, 11, 28),
            actual_date=datetime(2026, 12, 4),
            variance_days=6,
            status="COMPLETED",
            delay_reason="Real bank delay reason",
        )
    )
    db_session.commit()

    res = get_shipment_audit_timeline_service(db_session, imp.import_file_id)

    assert res.shipping_line_name == "Maersk"
    assert res.bill_of_lading_no == "MSK-BL-99"
    assert res.port_of_loading == "Rotterdam"
    assert res.port_of_discharge == "Sokhna"

    by_code = {m.code: m for m in res.milestones}
    assert by_code["MILE_06"].actual_date == "2026-11-02"
    assert by_code["MILE_07"].actual_date == "2026-11-05"
    assert "1234567890123456789" in by_code["MILE_07"].notes
    assert by_code["MILE_11"].actual_date == "2026-11-09"
    assert by_code["MILE_14"].planned_date == "2026-11-15"
    assert by_code["MILE_14"].actual_date == "2026-11-16"
    assert by_code["MILE_19"].actual_date == "2026-12-06"
    assert by_code["MILE_32"].actual_date == "2026-12-10"
    assert by_code["MILE_32"].notes == "REL-REAL-01"

    form4_snap = by_code["MILE_25"]
    assert form4_snap.planned_date == "2026-11-28"
    assert form4_snap.actual_date == "2026-12-04"
    assert form4_snap.variance_days == 6
    assert form4_snap.notes == "Real bank delay reason"

    empty_ret = by_code["EMPTY_CONTAINER_RETURN"]
    assert empty_ret.actual_date == "2026-12-15"
    assert empty_ret.notes == "EIR: EIR-REAL-01"
    assert res.meeting_directives is None

    serialized = res.model_dump_json()
    for fabricated in ("Wan Hai Lines", "THXJ2609015", "Ningbo Port", "5281534391025810014", "FT2626300192", "Cruising standard maritime route"):
        assert fabricated not in serialized


def test_shipment_audit_timeline_missing_records_do_not_fabricate_dates(db_session):
    imp = ImportFile(
        import_file_code="IMP-2026-EMPTY-01",
        company_name="Empty Importer",
        supplier_name="Empty Supplier",
        status="Open",
        is_active=True,
    )
    db_session.add(imp)
    db_session.commit()

    res = get_shipment_audit_timeline_service(db_session, imp.import_file_id)

    assert res.shipping_line_name is None
    assert res.bill_of_lading_no is None
    assert res.port_of_loading is None
    assert res.port_of_discharge == imp.port_of_discharge
    assert res.containers_summary is None

    radar = res.financial_radar
    assert radar.port_storage_start_date is None
    assert radar.port_storage_status == "PENDING"
    assert radar.port_storage_days_remaining is None
    assert radar.demurrage_start_date is None
    assert radar.demurrage_status == "PENDING"
    assert radar.demurrage_days_remaining is None
    assert radar.expected_warehouse_delivery_date is None
    assert radar.actual_warehouse_delivery_date is None

    assert len(res.milestones) == 39
    for mile in res.milestones:
        if mile.code == "MILE_01":
            # ImportFile.file_opening_date has a real ORM default of date.today.
            assert mile.status == "COMPLETED"
            assert mile.actual_date == date.today().isoformat()
            continue
        if mile.code == "ACTUAL_WH_ARRIVAL":
            assert mile.status == "IN_PROGRESS"
        elif mile.is_critical_watchpoint and mile.code in ("MILE_20", "MILE_21"):
            assert mile.status == "WATCHPOINT"
        elif mile.code == "DYNAMIC_WH_ESTIMATE":
            assert mile.status == "TARGET"
        else:
            assert mile.status == "PENDING"
        assert mile.actual_date is None
        assert mile.notes is None or not any(
            bad in mile.notes for bad in ("15,000", "Maersk", "CIB", "Wan Hai", "02/11")
        )

    assert res.meeting_directives is None
