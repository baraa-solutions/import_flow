"""Targeted unit tests for F32:2 / OWN-08 arrival date ownership separation.

OWN-08:
"5. وصول المخزن مصدره warehouse_receiving، ووصول الميناء لا يطمسه."

Proves:
- Vessel port arrival writes tracking.actual_arrival, clearance.port_arrival_date,
  and demurrage.discharge_date — never import_files.inland_actual_arrival_date.
- GRN creation (warehouse_receiving) is the authoritative writer for
  import_files.inland_actual_arrival_date, even if previously populated.
- Inland transport arrival does not overwrite import_files.inland_actual_arrival_date
  when an active GRN with arrival_datetime already exists.
- Comprehensive dossier vessel drift (eta_revisions_log) reads port arrival sources
  (clearance.port_arrival_date / tracking.actual_arrival / booking.ata),
  never import_files.inland_actual_arrival_date.
"""

from datetime import date, datetime, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import main  # noqa: F401 - register all ORM models
from database.database import Base
from modules.customs_clearance.model import CustomsClearanceRecord
from modules.demurrage_detention.model import DemurrageTracking
from modules.file_closure.service import get_comprehensive_shipment_dossier_service
from modules.freight_booking.model import ShipmentBooking
from modules.import_files.model import ImportFile
from modules.inland_transport.schemas import (
    InlandTransportArrivalSubmit,
    InlandTransportBookingCreate,
    InlandTransportGateOutSubmit,
)
from modules.inland_transport.service import (
    create_transport_booking_service,
    record_port_gate_out_service,
    record_warehouse_arrival_service,
)
from modules.vessel_tracking.service import VesselTrackingService
from modules.warehouse_receiving.model import WarehouseReceivingRecord
from modules.warehouse_receiving.schemas import GrnItemSchema, WarehouseReceivingCreate
from modules.warehouse_receiving.service import create_warehouse_receiving_service


@pytest.fixture(scope="function")
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)


def _seed_file(db_session, code: str, **kwargs) -> ImportFile:
    defaults = {
        "import_file_code": code,
        "company_name": "Sorour Imports",
        "supplier_name": "Global Supplier",
        "owner": "Ops",
        "is_active": True,
    }
    defaults.update(kwargs)
    imp = ImportFile(**defaults)
    db_session.add(imp)
    db_session.commit()
    db_session.refresh(imp)
    return imp


def test_vessel_port_arrival_does_not_write_inland_actual_arrival_date(db_session):
    imp = _seed_file(db_session, "IMP-F32-2-PORT-NONE")
    service = VesselTrackingService(db_session)
    service.get_or_initialize_tracking_for_file(imp.import_file_id)

    dem = DemurrageTracking(
        tracking_code="DND-F32-2-NONE",
        import_file_id=imp.import_file_id,
        carrier_name="Maersk",
        bill_of_lading_no="BL-F32-2-NONE",
        port_name="Dekheila Port",
        discharge_date=date(2026, 5, 5),
        exchange_rate=50.0,
        status="Pending",
    )
    clr = CustomsClearanceRecord(
        clearance_code="CLR-F32-2-NONE",
        import_file_id=imp.import_file_id,
        owner="Ops",
    )
    db_session.add_all([dem, clr])
    db_session.commit()

    port_arrival = datetime(2026, 5, 1, 10, 0, tzinfo=timezone.utc)
    res = service.confirm_vessel_port_arrival(
        import_file_id=imp.import_file_id,
        actual_arrival_date=port_arrival,
        user="PortOfficer",
    )

    db_session.refresh(imp)
    db_session.refresh(clr)
    db_session.refresh(dem)

    assert res.actual_arrival.replace(tzinfo=None) == datetime(2026, 5, 1, 10, 0)
    assert clr.port_arrival_date.replace(tzinfo=None) == datetime(2026, 5, 1, 10, 0)
    assert dem.discharge_date == date(2026, 5, 1)
    assert imp.inland_actual_arrival_date is None


def test_vessel_port_arrival_does_not_overwrite_existing_grn_date(db_session):
    grn_arrival = datetime(2026, 5, 10, 12, 0)
    imp = _seed_file(
        db_session,
        "IMP-F32-2-PORT-KEEP",
        inland_actual_arrival_date=grn_arrival,
    )
    service = VesselTrackingService(db_session)
    service.get_or_initialize_tracking_for_file(imp.import_file_id)

    port_arrival = datetime(2026, 5, 1, 8, 30, tzinfo=timezone.utc)
    service.confirm_vessel_port_arrival(
        import_file_id=imp.import_file_id,
        actual_arrival_date=port_arrival,
        user="PortOfficer",
    )

    db_session.refresh(imp)
    assert imp.inland_actual_arrival_date == grn_arrival


def test_grn_creation_overwrites_stale_inland_actual_arrival_date(db_session):
    stale_date = datetime(2026, 5, 8, 9, 0)
    grn_date = datetime(2026, 5, 10, 14, 30)
    imp = _seed_file(
        db_session,
        "IMP-F32-2-GRN-AUTH",
        current_stage="In Transit to Warehouse",
        inland_transport_status="IN_TRANSIT",
        inland_actual_arrival_date=stale_date,
        is_customs_released=True,
    )

    schema = WarehouseReceivingCreate(
        import_file_id=imp.import_file_id,
        warehouse_name="Main Warehouse - 6th October",
        arrival_datetime=grn_date,
        truck_plate_number="أ ب ج 1234",
        driver_name="Ahmed Ali",
        driver_phone="01012345678",
        seal_number="SEAL-F32-2",
        seal_intact=True,
        grn_items=[
            GrnItemSchema(
                item_code="ITM-1",
                item_name="Valves",
                invoiced_qty=10,
                accepted_qty=10,
                shortage_qty=0,
                damaged_qty=0,
            )
        ],
        inspector_name="Inspector",
    )
    create_warehouse_receiving_service(db_session, schema, user="Inspector")

    db_session.refresh(imp)
    assert imp.inland_actual_arrival_date.replace(tzinfo=None) == grn_date


def test_inland_transport_arrival_yields_to_existing_grn(db_session):
    grn_date = datetime(2026, 5, 10, 14, 30)
    truck_arrival = datetime(2026, 5, 9, 16, 0, tzinfo=timezone.utc)
    imp = _seed_file(
        db_session,
        "IMP-F32-2-TR-YIELD",
        inland_actual_arrival_date=grn_date,
        is_customs_released=True,
    )

    grn = WarehouseReceivingRecord(
        grn_code="GRN-F32-2-EXIST",
        import_file_id=imp.import_file_id,
        warehouse_name="Main Warehouse",
        arrival_datetime=grn_date,
        is_active=True,
    )
    db_session.add(grn)
    db_session.commit()

    booking = create_transport_booking_service(
        db_session,
        InlandTransportBookingCreate(
            import_file_id=imp.import_file_id,
            waybill_number="WB-F32-2-YIELD",
            carrier_name="Nile Fleet",
            truck_plate_number="س ص ط 9988",
            truck_type="FLATBED",
            driver_name="Driver One",
            driver_phone="01099887766",
            pickup_port_location="Alexandria Port",
            destination_warehouse="Main Warehouse",
            planned_departure_at=datetime(2026, 5, 9, 8, 0, tzinfo=timezone.utc),
            expected_arrival_at=datetime(2026, 5, 9, 15, 0, tzinfo=timezone.utc),
            transport_fare_egp=5000.0,
        ),
    )
    record_port_gate_out_service(
        db_session,
        booking.transport_id,
        InlandTransportGateOutSubmit(
            actual_departure_at=datetime(2026, 5, 9, 9, 0, tzinfo=timezone.utc),
            gate_pass_no="GP-F32-2",
        ),
    )
    updated = record_warehouse_arrival_service(
        db_session,
        booking.transport_id,
        InlandTransportArrivalSubmit(
            actual_arrival_at=truck_arrival,
            seal_intact=True,
            seal_number="SEAL-YIELD",
        ),
    )

    db_session.refresh(imp)
    assert updated.actual_arrival_at.replace(tzinfo=None) == truck_arrival.replace(tzinfo=None)
    assert imp.inland_actual_arrival_date.replace(tzinfo=None) == grn_date


def test_inland_transport_arrival_sets_date_when_no_grn(db_session):
    truck_arrival = datetime(2026, 5, 9, 16, 0, tzinfo=timezone.utc)
    imp = _seed_file(db_session, "IMP-F32-2-TR-NOGRN")

    booking = create_transport_booking_service(
        db_session,
        InlandTransportBookingCreate(
            import_file_id=imp.import_file_id,
            waybill_number="WB-F32-2-NOGRN",
            carrier_name="Nile Fleet",
            truck_plate_number="س ص ط 7766",
            truck_type="FLATBED",
            driver_name="Driver Two",
            driver_phone="01077665544",
            pickup_port_location="Alexandria Port",
            destination_warehouse="Main Warehouse",
            planned_departure_at=datetime(2026, 5, 9, 8, 0, tzinfo=timezone.utc),
            expected_arrival_at=datetime(2026, 5, 9, 15, 0, tzinfo=timezone.utc),
            transport_fare_egp=4500.0,
        ),
    )
    record_port_gate_out_service(
        db_session,
        booking.transport_id,
        InlandTransportGateOutSubmit(
            actual_departure_at=datetime(2026, 5, 9, 9, 0, tzinfo=timezone.utc),
            gate_pass_no="GP-F32-2-B",
        ),
    )
    record_warehouse_arrival_service(
        db_session,
        booking.transport_id,
        InlandTransportArrivalSubmit(
            actual_arrival_at=truck_arrival,
            seal_intact=True,
            seal_number="SEAL-NOGRN",
        ),
    )

    db_session.refresh(imp)
    assert imp.inland_actual_arrival_date.replace(tzinfo=None) == truck_arrival.replace(tzinfo=None)


def test_dossier_eta_drift_uses_clearance_port_arrival_not_inland(db_session):
    imp = _seed_file(
        db_session,
        "IMP-F32-2-DRIFT-CLR",
        required_eta=date(2026, 4, 28),
        inland_actual_arrival_date=datetime(2026, 5, 10, 12, 0),
    )
    db_session.add(
        CustomsClearanceRecord(
            clearance_code="CLR-F32-2-DRIFT",
            import_file_id=imp.import_file_id,
            owner="Ops",
            port_arrival_date=datetime(2026, 5, 1, 9, 0),
            is_active=True,
        )
    )
    db_session.commit()

    dossier = get_comprehensive_shipment_dossier_service(db_session, imp.import_file_id)
    assert len(dossier.eta_revisions_log) == 2
    drift_entry = dossier.eta_revisions_log[1]
    assert drift_entry["revised_eta"] == "2026-05-01"
    assert drift_entry["drift_days"] == 3


def test_dossier_eta_drift_falls_back_to_tracking_actual_arrival(db_session):
    imp = _seed_file(
        db_session,
        "IMP-F32-2-DRIFT-TRK",
        required_eta=date(2026, 4, 28),
        inland_actual_arrival_date=datetime(2026, 5, 10, 12, 0),
    )
    svc = VesselTrackingService(db_session)
    svc.get_or_initialize_tracking_for_file(imp.import_file_id)
    tracking_row = svc.repo.get_tracking_by_file_id(imp.import_file_id)
    tracking_row.actual_arrival = datetime(2026, 5, 2, 11, 0)
    db_session.commit()

    dossier = get_comprehensive_shipment_dossier_service(db_session, imp.import_file_id)
    assert len(dossier.eta_revisions_log) == 2
    drift_entry = dossier.eta_revisions_log[1]
    assert drift_entry["revised_eta"] == "2026-05-02"
    assert drift_entry["drift_days"] == 4


def test_dossier_eta_drift_falls_back_to_booking_ata(db_session):
    imp = _seed_file(
        db_session,
        "IMP-F32-2-DRIFT-ATA",
        required_eta=date(2026, 4, 28),
        inland_actual_arrival_date=datetime(2026, 5, 10, 12, 0),
    )
    db_session.add(
        ShipmentBooking(
            booking_code="BKG-F32-2-ATA",
            import_file_id=imp.import_file_id,
            ata=datetime(2026, 5, 3, 15, 0),
            is_active=True,
        )
    )
    db_session.commit()

    dossier = get_comprehensive_shipment_dossier_service(db_session, imp.import_file_id)
    assert len(dossier.eta_revisions_log) == 2
    drift_entry = dossier.eta_revisions_log[1]
    assert drift_entry["revised_eta"] == "2026-05-03"
    assert drift_entry["drift_days"] == 5


def test_dossier_eta_drift_ignores_inland_dates_without_port_arrival(db_session):
    imp = _seed_file(
        db_session,
        "IMP-F32-2-DRIFT-NONE",
        required_eta=date(2026, 4, 28),
        inland_expected_arrival_date=datetime(2026, 5, 9, 12, 0),
        inland_actual_arrival_date=datetime(2026, 5, 10, 12, 0),
    )

    dossier = get_comprehensive_shipment_dossier_service(db_session, imp.import_file_id)
    assert len(dossier.eta_revisions_log) == 1
    assert dossier.eta_revisions_log[0]["drift_days"] == 0


def test_dossier_inland_arrival_prefers_grn_over_inland_booking(db_session):
    grn_arrival = datetime(2026, 5, 10, 14, 30)
    stale_file_arrival = datetime(2026, 5, 9, 12, 0)
    truck_arrival = datetime(2026, 5, 8, 10, 0)
    imp = _seed_file(
        db_session,
        "IMP-F32-2-DOSSIER-GRN",
        inland_actual_arrival_date=stale_file_arrival,
    )
    db_session.add(
        WarehouseReceivingRecord(
            grn_code="GRN-F32-2-DOSSIER",
            import_file_id=imp.import_file_id,
            warehouse_name="Main Warehouse",
            arrival_datetime=grn_arrival,
            is_active=True,
        )
    )
    booking = create_transport_booking_service(
        db_session,
        InlandTransportBookingCreate(
            import_file_id=imp.import_file_id,
            waybill_number="WB-F32-2-DOSSIER",
            carrier_name="Nile Fleet",
            truck_plate_number="ع غ ف 4321",
            truck_type="FLATBED",
            driver_name="Driver Dossier",
            driver_phone="01044332211",
            pickup_port_location="Alexandria Port",
            destination_warehouse="Main Warehouse",
            planned_departure_at=datetime(2026, 5, 8, 6, 0, tzinfo=timezone.utc),
            expected_arrival_at=datetime(2026, 5, 8, 12, 0, tzinfo=timezone.utc),
            transport_fare_egp=4000.0,
        ),
    )
    booking.actual_arrival_at = truck_arrival
    booking.status = "Arrived at Warehouse"
    db_session.commit()

    dossier = get_comprehensive_shipment_dossier_service(db_session, imp.import_file_id)
    assert dossier.inland_actual_arrival_date == grn_arrival.isoformat()


def test_inland_transport_arrival_sets_date_when_grn_soft_deleted(db_session):
    deleted_grn_date = datetime(2026, 5, 10, 14, 30)
    truck_arrival = datetime(2026, 5, 9, 16, 0, tzinfo=timezone.utc)
    imp = _seed_file(
        db_session,
        "IMP-F32-2-TR-SOFTDEL",
        inland_actual_arrival_date=deleted_grn_date,
        is_customs_released=True,
    )
    db_session.add(
        WarehouseReceivingRecord(
            grn_code="GRN-F32-2-DEL",
            import_file_id=imp.import_file_id,
            warehouse_name="Main Warehouse",
            arrival_datetime=deleted_grn_date,
            is_active=False,
        )
    )
    db_session.commit()

    booking = create_transport_booking_service(
        db_session,
        InlandTransportBookingCreate(
            import_file_id=imp.import_file_id,
            waybill_number="WB-F32-2-SOFTDEL",
            carrier_name="Nile Fleet",
            truck_plate_number="ك ل م 1122",
            truck_type="FLATBED",
            driver_name="Driver Three",
            driver_phone="01011223344",
            pickup_port_location="Alexandria Port",
            destination_warehouse="Main Warehouse",
            planned_departure_at=datetime(2026, 5, 9, 8, 0, tzinfo=timezone.utc),
            expected_arrival_at=datetime(2026, 5, 9, 15, 0, tzinfo=timezone.utc),
            transport_fare_egp=4800.0,
        ),
    )
    record_port_gate_out_service(
        db_session,
        booking.transport_id,
        InlandTransportGateOutSubmit(
            actual_departure_at=datetime(2026, 5, 9, 9, 0, tzinfo=timezone.utc),
            gate_pass_no="GP-F32-2-SD",
        ),
    )
    record_warehouse_arrival_service(
        db_session,
        booking.transport_id,
        InlandTransportArrivalSubmit(
            actual_arrival_at=truck_arrival,
            seal_intact=True,
            seal_number="SEAL-SD",
        ),
    )

    db_session.refresh(imp)
    assert imp.inland_actual_arrival_date.replace(tzinfo=None) == truck_arrival.replace(tzinfo=None)


def test_dossier_eta_drift_skipped_when_required_eta_missing(db_session):
    imp = _seed_file(
        db_session,
        "IMP-F32-2-NO-ETA",
        required_eta=None,
    )
    db_session.add(
        CustomsClearanceRecord(
            clearance_code="CLR-F32-2-NOETA",
            import_file_id=imp.import_file_id,
            owner="Ops",
            port_arrival_date=datetime(2026, 5, 1, 9, 0),
            is_active=True,
        )
    )
    db_session.commit()

    dossier = get_comprehensive_shipment_dossier_service(db_session, imp.import_file_id)
    assert dossier.eta_revisions_log == []
