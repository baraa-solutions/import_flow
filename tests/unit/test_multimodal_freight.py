"""Characterization unit tests for modules.multimodal_freight."""

from datetime import date

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import main  # noqa: F401 - register all SQLAlchemy models on Base.metadata
from database.database import Base
from modules.import_companies.model import ImportCompany
from modules.import_files.model import ImportFile
from modules.multimodal_freight.repository import MultimodalFreightRepository
from modules.multimodal_freight.schemas import (
    MultimodalFreightCreate,
    MultimodalFreightUpdate,
    TransportMode,
)
from modules.multimodal_freight.service import MultimodalFreightService


@pytest.fixture
def mm_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = SessionLocal()
    try:
        company = ImportCompany(
            importer_name="Multimodal Test Co",
            vat_id="123-456-789",
            registration_number="MM-001",
            address="Cairo, Egypt",
            country="Egypt",
            importer_id="IMP-MM-01",
            importer_id_expiry=date(2028, 1, 1),
            vat_id_expiry=date(2028, 1, 1),
            registration_expiry=date(2028, 1, 1),
        )
        db.add(company)
        db.flush()

        shipment = ImportFile(
            import_file_code="IMP-MM-2026-001",
            company_id=company.company_id,
            company_name=company.importer_name,
            supplier_name="Global Multimodal Supplier",
            shipment_mode="Multimodal",
            status="Active",
            is_active=True,
        )
        db.add(shipment)
        db.commit()
        db.refresh(shipment)
        yield db, shipment
    finally:
        db.close()
        engine.dispose()


def test_create_multimodal_air_and_normalize_fields(mm_session):
    db, shipment = mm_session
    svc = MultimodalFreightService(db)

    rec = svc.create_details(
        MultimodalFreightCreate(
            shipment_id=shipment.import_file_id,
            transport_mode=TransportMode.AIR,
            awb_number="  176-12345675 ",
            airline_code=" ek ",
            flight_number=" ek927 ",
            terminal_handling_charges=450.5,
        )
    )

    assert rec.id is not None
    assert rec.shipment_id == shipment.import_file_id
    assert rec.transport_mode == "AIR"
    assert rec.awb_number == "176-12345675"
    assert rec.airline_code == "EK"
    assert rec.flight_number == "EK927"
    assert rec.is_deleted is False
    assert svc.calculate_subtotal(rec) == 450.5


def test_link_multiple_stages_to_single_shipment_and_filter(mm_session):
    db, shipment = mm_session
    svc = MultimodalFreightService(db)
    repo = MultimodalFreightRepository(db)

    lcl_leg = svc.create_details(
        MultimodalFreightCreate(
            shipment_id=shipment.import_file_id,
            transport_mode=TransportMode.LCL,
            lcl_cbm=4.5,
            lcl_rate_per_cbm=110.0,
            lcl_cfs_fee=85.0,
        )
    )
    air_leg = svc.create_details(
        MultimodalFreightCreate(
            shipment_id=shipment.import_file_id,
            transport_mode=TransportMode.AIR,
            awb_number="077-88889999",
            terminal_handling_charges=300.0,
        )
    )
    roro_leg = svc.create_details(
        MultimodalFreightCreate(
            shipment_id=shipment.import_file_id,
            transport_mode=TransportMode.RORO,
            roro_vehicle_type="heavy_machinery",
            roro_dimensions_cbm=10.0,
        )
    )
    bulk_leg = svc.create_details(
        MultimodalFreightCreate(
            shipment_id=shipment.import_file_id,
            transport_mode=TransportMode.BULK,
            bulk_cargo_type="grain",
            bulk_tonnage=20.0,
        )
    )

    items, total = repo.list_by_shipment(shipment.import_file_id)
    counts = repo.count_modes(shipment.import_file_id)

    assert total == 4
    assert len(items) == 4
    assert counts == {"LCL": 1, "AIR": 1, "RORO": 1, "BULK": 1}

    only_air, air_total = repo.list_by_shipment(shipment.import_file_id, transport_mode="AIR")
    assert air_total == 1
    assert only_air[0].id == air_leg.id

    assert svc.calculate_mode_costs(lcl_leg.id).calculated_freight_subtotal == 580.0
    assert svc.calculate_mode_costs(roro_leg.id).calculated_freight_subtotal == 1200.0
    assert svc.calculate_mode_costs(bulk_leg.id).calculated_freight_subtotal == 900.0


@pytest.mark.parametrize(
    "payload_kwargs,expected_msg",
    [
        ({"transport_mode": TransportMode.AIR, "awb_number": "   "}, "AWB"),
        ({"transport_mode": TransportMode.LCL, "lcl_cbm": 0.0}, "CBM"),
        ({"transport_mode": TransportMode.RORO, "roro_vehicle_type": ""}, "Ro-Ro"),
        ({"transport_mode": TransportMode.RORO, "roro_vehicle_type": "CAR", "roro_dimensions_cbm": 0.0}, "CBM"),
        ({"transport_mode": TransportMode.BULK, "bulk_cargo_type": ""}, "Bulk commodity"),
        ({"transport_mode": TransportMode.BULK, "bulk_cargo_type": "STEEL", "bulk_tonnage": 0.0}, "tonnage"),
    ],
)
def test_multimodal_input_validation_errors(mm_session, payload_kwargs, expected_msg):
    db, shipment = mm_session
    svc = MultimodalFreightService(db)

    with pytest.raises(HTTPException) as exc:
        svc.create_details(MultimodalFreightCreate(shipment_id=shipment.import_file_id, **payload_kwargs))
    assert exc.value.status_code == 400
    assert expected_msg in str(exc.value.detail)


def test_multimodal_schema_rejects_negative_numeric_inputs():
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        MultimodalFreightCreate(
            shipment_id=1,
            transport_mode=TransportMode.RORO,
            roro_vehicle_type="CAR",
            roro_dimensions_cbm=-1.0,
        )


def test_update_and_soft_delete_multimodal_record(mm_session):
    db, shipment = mm_session
    svc = MultimodalFreightService(db)
    repo = MultimodalFreightRepository(db)

    rec = svc.create_details(
        MultimodalFreightCreate(
            shipment_id=shipment.import_file_id,
            transport_mode=TransportMode.AIR,
            awb_number="125-11223344",
            terminal_handling_charges=100.0,
        )
    )

    updated = svc.update_details(
        rec.id,
        MultimodalFreightUpdate(terminal_handling_charges=225.0, special_handling_notes="Fragile"),
    )
    assert updated.terminal_handling_charges == 225.0
    assert updated.special_handling_notes == "Fragile"

    assert svc.soft_delete_details(rec.id) is True
    assert repo.get_by_id(rec.id) is None

    with pytest.raises(HTTPException) as exc:
        svc.calculate_mode_costs(rec.id)
    assert exc.value.status_code == 404
