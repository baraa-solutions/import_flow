"""
Unit tests for Batch 5 Stage 2 — D07 Demurrage Arrival Date Precedence.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database.database import Base
from modules.audit_logs.model import AuditLog
from modules.demurrage_detention.arrival_precedence import (
    ARRIVAL_SOURCE_ATA,
    ARRIVAL_SOURCE_MANUAL_ETA,
    ARRIVAL_SOURCE_MANUAL_OVERRIDE,
    ARRIVAL_SOURCE_TRACKING_ETA,
    ARRIVAL_SOURCE_UNDETERMINED,
    ESTIMATED_TAG_AR,
    resolve_demurrage_arrival_date,
)
from modules.demurrage_detention.model import DemurrageTracking
from modules.demurrage_detention.schemas import DemurrageTrackingResponse
from modules.freight_booking.eta_scheduler import run_eta_tracking_sync
from modules.freight_booking.model import ShipmentBooking, ShipmentEtaTrackingLog
from modules.freight_booking.schemas import ShipmentBookingUpdate, ShipmentEtaTrackingLogCreate
from modules.freight_booking.service import (
    ETA_SOURCE_MANUAL,
    ETA_SOURCE_TRACKING,
    create_eta_tracking_log_service,
    update_booking_service,
)
from modules.import_companies.model import ImportCompany
from modules.import_files.model import ImportFile
from modules.suppliers.model import Supplier
from modules.vessel_tracking.model import ShipmentVesselTracking, Vessel


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = Session()
    try:
        yield db
    finally:
        db.close()
        engine.dispose()


def _seed_file_and_booking(
    db,
    code: str = "IMP-D07-001",
    *,
    required_eta: date | None = None,
    eta: datetime | None = None,
    eta_source: str | None = None,
    eta_override_reason: str | None = None,
    ata: datetime | None = None,
    is_ata_confirmed: bool = False,
):
    company = ImportCompany(
        importer_name="El-Sorour D07 Co",
        country="Egypt",
        address="Cairo",
        importer_id=f"ID-{code}",
        importer_id_expiry=date(2030, 1, 1),
        vat_id=f"VAT-{code}",
        vat_id_expiry=date(2030, 1, 1),
        registration_number=f"REG-{code}",
        registration_expiry=date(2030, 1, 1),
    )
    supplier = Supplier(
        company_name=f"Supplier {code}",
        supplier_code=f"SUP-{code}",
        supplier_type="Manufacturer",
        registration_type="Commercial Registration",
        foreign_exporter_id=f"CN-{code}",
        foreign_exporter_country="China",
        foreign_exporter_country_code="CN",
        address="Shanghai",
    )
    db.add_all([company, supplier])
    db.flush()

    imp = ImportFile(
        import_file_code=code,
        company_id=company.company_id,
        company_name=company.importer_name,
        supplier_id=supplier.supplier_id,
        supplier_name=supplier.company_name,
        shipment_mode="SEA_FCL",
        required_eta=required_eta,
        status="Open",
        is_active=True,
    )
    db.add(imp)
    db.flush()

    bkg = ShipmentBooking(
        booking_code=f"BKG-{code}",
        import_file_id=imp.import_file_id,
        shipment_type="Ocean FCL",
        transport_mode="SEA_FCL",
        etd=datetime(2026, 7, 1, 12, 0),
        eta=eta,
        eta_source=eta_source,
        eta_override_reason=eta_override_reason,
        ata=ata,
        is_ata_confirmed=is_ata_confirmed,
        status="Confirmed",
        is_active=True,
    )
    db.add(bkg)
    db.commit()
    db.refresh(imp)
    db.refresh(bkg)
    return imp, bkg


def _add_vessel_tracking(db, imp: ImportFile, bkg: ShipmentBooking, *, est_eta: datetime | None, actual_arrival: datetime | None = None):
    vessel = Vessel(
        vessel_name=f"MSC {imp.import_file_code}",
        imo_number=f"9{imp.import_file_id:06d}",
        is_active=True,
    )
    db.add(vessel)
    db.flush()
    vt = ShipmentVesselTracking(
        tracking_code=f"TRK-{imp.import_file_code}",
        import_file_id=imp.import_file_id,
        booking_id=bkg.booking_id,
        vessel_id=vessel.vessel_id,
        pol_port_code="CNSHA",
        pol_port_name="Shanghai",
        pod_port_code="EGALY",
        pod_port_name="Alexandria",
        estimated_arrival=est_eta,
        actual_arrival=actual_arrival,
        tracking_milestone="In Transit (Ocean)" if not actual_arrival else "In Port / Berthed",
        is_active=True,
    )
    db.add(vt)
    db.commit()
    db.refresh(vt)
    return vt


def test_precedence_chain_all_five_levels(db_session):
    # 5. UNDETERMINED
    imp_none, bkg_none = _seed_file_and_booking(db_session, "IMP-D07-NONE")
    r_none = resolve_demurrage_arrival_date(db_session, imp_none.import_file_id)
    assert r_none.source == ARRIVAL_SOURCE_UNDETERMINED
    assert r_none.arrival_date is None
    assert r_none.is_estimated is None

    # 4. MANUAL_ETA (from import_file.required_eta when booking.eta is None)
    imp_req, _ = _seed_file_and_booking(db_session, "IMP-D07-REQ", required_eta=date(2026, 8, 20))
    r_req = resolve_demurrage_arrival_date(db_session, imp_req.import_file_id)
    assert r_req.source == ARRIVAL_SOURCE_MANUAL_ETA
    assert r_req.arrival_date == date(2026, 8, 20)
    assert r_req.is_estimated is True
    assert r_req.estimated_tag_ar == ESTIMATED_TAG_AR

    # 3. TRACKING_ETA beats booking manual ETA without override reason
    imp_trk, bkg_trk = _seed_file_and_booking(
        db_session,
        "IMP-D07-TRK",
        eta=datetime(2026, 8, 10, 10, 0),
        eta_source=ETA_SOURCE_MANUAL,
        eta_override_reason=None,
    )
    _add_vessel_tracking(db_session, imp_trk, bkg_trk, est_eta=datetime(2026, 8, 15, 14, 0))
    r_trk = resolve_demurrage_arrival_date(db_session, imp_trk.import_file_id)
    assert r_trk.source == ARRIVAL_SOURCE_TRACKING_ETA
    assert r_trk.arrival_date == date(2026, 8, 15)
    assert r_trk.is_estimated is True
    assert r_trk.estimated_tag_ar == ESTIMATED_TAG_AR

    # 2. MANUAL_OVERRIDE beats TRACKING_ETA when reason is present
    imp_ovr, bkg_ovr = _seed_file_and_booking(
        db_session,
        "IMP-D07-OVR",
        eta=datetime(2026, 8, 18, 9, 0),
        eta_source=ETA_SOURCE_MANUAL,
        eta_override_reason="Carrier confirmed Suez delay via email",
    )
    _add_vessel_tracking(db_session, imp_ovr, bkg_ovr, est_eta=datetime(2026, 8, 14, 9, 0))
    r_ovr = resolve_demurrage_arrival_date(db_session, imp_ovr.import_file_id)
    assert r_ovr.source == ARRIVAL_SOURCE_MANUAL_OVERRIDE
    assert r_ovr.arrival_date == date(2026, 8, 18)
    assert r_ovr.is_estimated is True
    assert r_ovr.estimated_tag_ar == ESTIMATED_TAG_AR
    assert r_ovr.override_reason == "Carrier confirmed Suez delay via email"

    # 1. ATA beats MANUAL_OVERRIDE and TRACKING_ETA
    bkg_ovr.ata = datetime(2026, 8, 17, 6, 0)
    bkg_ovr.is_ata_confirmed = True
    db_session.commit()
    r_ata = resolve_demurrage_arrival_date(db_session, imp_ovr.import_file_id)
    assert r_ata.source == ARRIVAL_SOURCE_ATA
    assert r_ata.arrival_date == date(2026, 8, 17)
    assert r_ata.is_estimated is False
    assert r_ata.estimated_tag_ar is None


def test_eta_scheduler_preserves_manual_override_and_logs_tracking(db_session):
    manual_eta = datetime(2026, 8, 25, 10, 0)
    tracking_eta = datetime(2026, 8, 22, 10, 0)
    imp, bkg = _seed_file_and_booking(
        db_session,
        "IMP-D07-SCH",
        eta=manual_eta,
        eta_source=ETA_SOURCE_MANUAL,
        eta_override_reason="Port berth slot confirmed manually",
    )
    _add_vessel_tracking(db_session, imp, bkg, est_eta=tracking_eta)

    run = run_eta_tracking_sync(db_session, booking_id=bkg.booking_id, actor="scheduler_test")
    assert run.checked_count == 1
    assert run.updated_count == 0
    assert run.unchanged_count == 1

    db_session.refresh(bkg)
    assert bkg.eta.replace(tzinfo=None) == manual_eta
    assert bkg.eta_source == ETA_SOURCE_MANUAL
    assert bkg.eta_override_reason == "Port berth slot confirmed manually"

    # Incoming tracking ETA MUST still be logged
    logs = (
        db_session.query(ShipmentEtaTrackingLog)
        .filter(ShipmentEtaTrackingLog.booking_id == bkg.booking_id)
        .all()
    )
    assert len(logs) == 1
    assert logs[0].current_eta.replace(tzinfo=None) == tracking_eta


def test_manual_override_requires_reason_and_writes_audit_log(db_session):
    imp, bkg = _seed_file_and_booking(
        db_session,
        "IMP-D07-AUD",
        eta=datetime(2026, 8, 10, 8, 0),
        eta_source=ETA_SOURCE_TRACKING,
    )
    _add_vessel_tracking(db_session, imp, bkg, est_eta=datetime(2026, 8, 10, 8, 0))

    # Blank reason via update_booking_service -> 422
    with pytest.raises(HTTPException) as exc_info:
        update_booking_service(
            db_session,
            bkg.booking_id,
            ShipmentBookingUpdate(eta=datetime(2026, 8, 14, 8, 0), eta_source=ETA_SOURCE_MANUAL, eta_override_reason="   "),
            user="ops_user",
        )
    assert exc_info.value.status_code == 422
    assert exc_info.value.detail["code"] == "ETA_MANUAL_OVERRIDE_REASON_REQUIRED"

    # Blank reason via create_eta_tracking_log_service -> 422
    with pytest.raises(HTTPException) as exc_log:
        create_eta_tracking_log_service(
            db_session,
            ShipmentEtaTrackingLogCreate(
                booking_id=bkg.booking_id,
                import_file_id=imp.import_file_id,
                current_eta=datetime(2026, 8, 14, 8, 0),
                eta_source=ETA_SOURCE_MANUAL,
            ),
            user="ops_user",
        )
    assert exc_log.value.status_code == 422
    assert exc_log.value.detail["code"] == "ETA_MANUAL_OVERRIDE_REASON_REQUIRED"

    # Valid reason -> succeeds & writes AuditLog
    updated = update_booking_service(
        db_session,
        bkg.booking_id,
        ShipmentBookingUpdate(
            eta=datetime(2026, 8, 14, 8, 0),
            eta_source=ETA_SOURCE_MANUAL,
            eta_override_reason="Terminal advised 4-day congestion shift",
        ),
        user="ops_user",
    )
    assert updated.eta_source == ETA_SOURCE_MANUAL
    assert updated.eta_override_reason == "Terminal advised 4-day congestion shift"

    audits = (
        db_session.query(AuditLog)
        .filter(AuditLog.entity_type == "ShipmentBooking", AuditLog.entity_id == bkg.booking_id, AuditLog.action == "ETA_MANUAL_OVERRIDE")
        .all()
    )
    assert len(audits) == 1
    assert audits[0].performed_by == "ops_user"


def test_legacy_tracking_preserves_stored_discharge_date(db_session):
    legacy = DemurrageTracking(
        tracking_code="DND-2026-9901",
        carrier_name="MSC",
        bill_of_lading_no="BL-LEGACY-01",
        port_name="Alexandria",
        discharge_date=date(2026, 5, 1),
        arrival_date_source=None,
        arrival_is_estimated=None,
        containers=[],
        ancillary_fees=[],
        currency="USD",
        exchange_rate=50.0,
    )
    db_session.add(legacy)
    db_session.commit()
    db_session.refresh(legacy)

    resp = DemurrageTrackingResponse.model_validate(legacy)
    assert resp.discharge_date == date(2026, 5, 1)
    assert resp.arrival_date_source is None
    assert resp.arrival_is_estimated is None
    assert resp.estimated_label is None


def test_unconfirmed_ata_is_estimated(db_session):
    imp, bkg = _seed_file_and_booking(
        db_session,
        "IMP-D07-UNCONF",
        ata=datetime(2026, 8, 12, 9, 0),
        is_ata_confirmed=False,
    )
    resolved = resolve_demurrage_arrival_date(db_session, imp.import_file_id)
    assert resolved.source == ARRIVAL_SOURCE_MANUAL_ETA
    assert resolved.arrival_date == date(2026, 8, 12)
    assert resolved.is_estimated is True
    assert resolved.estimated_tag_ar == ESTIMATED_TAG_AR


def test_confirmed_ata_blocks_manual_override_and_tracking_clears_stale_reason(db_session):
    imp, bkg = _seed_file_and_booking(
        db_session,
        "IMP-D07-CLR",
        eta=datetime(2026, 8, 15, 8, 0),
        eta_source=ETA_SOURCE_MANUAL,
        eta_override_reason="Temporary port hold",
    )
    _add_vessel_tracking(db_session, imp, bkg, est_eta=datetime(2026, 8, 12, 8, 0))

    # Switching back to TRACKING clears stale eta_override_reason
    reverted = update_booking_service(
        db_session,
        bkg.booking_id,
        ShipmentBookingUpdate(eta_source=ETA_SOURCE_TRACKING),
        user="ops_user",
    )
    assert reverted.eta_source == ETA_SOURCE_TRACKING
    assert reverted.eta_override_reason is None

    # After ATA confirmation, manual ETA override is rejected with 409
    reverted.ata = datetime(2026, 8, 12, 10, 0)
    reverted.is_ata_confirmed = True
    db_session.commit()

    with pytest.raises(HTTPException) as exc:
        update_booking_service(
            db_session,
            reverted.booking_id,
            ShipmentBookingUpdate(
                eta=datetime(2026, 8, 20, 10, 0),
                eta_source=ETA_SOURCE_MANUAL,
                eta_override_reason="Should be rejected",
            ),
            user="ops_user",
        )
    assert exc.value.status_code == 409


def test_arrival_precedence_endpoint_returns_404_for_missing_file(db_session):
    from fastapi.testclient import TestClient
    import main
    from database.database import get_db

    prev = dict(main.app.dependency_overrides)
    main.app.dependency_overrides[get_db] = lambda: (yield db_session)
    client = TestClient(main.app)
    try:
        r = client.get("/api/v1/demurrage-detention/arrival-precedence/999999")
        assert r.status_code == 404
    finally:
        main.app.dependency_overrides.clear()
        main.app.dependency_overrides.update(prev)
