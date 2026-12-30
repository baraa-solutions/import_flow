from datetime import date, datetime, timezone
import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database.database import Base
from modules.cargo_insurance.model import CargoInsuranceCertificate
from modules.cargo_insurance.schemas import (
    InsuranceCalculationInput,
    CargoInsuranceCertificateCreate,
)
from modules.cargo_insurance.service import (
    CargoInsuranceService,
    calculate_cargo_insurance_engine,
)
from modules.import_files.model import ImportFile
from modules.warehouse_receiving.model import WarehouseReceivingRecord
from modules.warehouse_receiving.schemas import DiscrepancyReportSubmit, WarehouseInspectionSubmit
from modules.warehouse_receiving.service import (
    report_receiving_discrepancy_service,
    submit_warehouse_inspection_protocol_service,
)


@pytest.fixture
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


def test_delta_insurance_specimen_calculation():
    """
    Validates Egyptian Delta Insurance specimen calculations:
    - Goods: Carpet tiles from Grangemouth, UK.
    - Commercial Invoice: 76,070.20 USD @ 56.20 EGP = 4,275,145.24 EGP
    - Ocean Freight: 2,725.00 GBP @ 74.86 EGP = 203,993.50 EGP
    - Total C&F in EGP: 4,479,138.74 EGP
    - Insured Value (110% CIF): 4,927,052.61 EGP
    - Agreed Net Premium in EGP: 5,025.37 EGP
    - Relative Stamp Duty (~5.5%): 276.40 EGP
    - Specific Tax: 3.00 EGP
    - Unified Regulatory & Supervisory Fees (0.9%): 45.23 EGP
    - Policy Issuance Fee: 50.00 EGP
    - Total Payable Premium in EGP: 5,400.00 EGP
    """
    payload = InsuranceCalculationInput(
        invoice_value=76070.20,
        freight_cost=2725.00,
        other_costs=0.0,
        markup_percentage=0.10,
        coverage_clause="ICC_A",
        transport_mode="OCEAN",
        include_war_and_strikes=True,
        currency="USD",
        exchange_rate=56.20,
        freight_currency="GBP",
        freight_exchange_rate=74.86,
        net_premium_egp=5025.37,
        stamp_duty_rate=0.055,
        supervisory_fee_rate=0.009,
        specific_tax_egp=3.0,
        issuance_fee_egp=50.0,
        is_egyptian_statutory=True,
    )
    res = calculate_cargo_insurance_engine(payload)

    assert res.invoice_egp == 4275145.24
    assert res.freight_egp == 203993.50
    assert res.cif_value_egp == 4479138.74
    assert res.insured_value_egp == 4927052.61
    assert res.net_premium_egp == 5025.37
    assert res.stamp_duty_egp == 276.40
    assert res.specific_tax_egp == 3.00
    assert res.supervisory_fees_egp == 45.23
    assert res.issuance_fee_egp == 50.00
    assert res.total_premium_egp == 5400.00


def test_uninsured_shipment_customs_deemed_insurance():
    """
    Shipment with is_uninsured=True:
    Egyptian Customs applies 1.0% default deemed insurance on C&F in EGP.
    No policy is issued and premium payable to insurance company is 0.0.
    """
    payload = InsuranceCalculationInput(
        invoice_value=50000.0,
        freight_cost=2000.0,
        other_costs=0.0,
        currency="USD",
        exchange_rate=50.0,
        is_uninsured=True,
    )
    res = calculate_cargo_insurance_engine(payload)

    assert res.is_uninsured is True
    assert res.cif_value_egp == 2600000.00  # (50,000 + 2,000) * 50.0
    assert res.deemed_insurance_rate == 0.01
    assert res.deemed_insurance_amount_egp == 26000.00  # 2,600,000 * 0.01
    assert res.total_premium_egp == 0.0


def test_damage_claim_eligibility_gate_rejection_for_uninsured(db_session):
    """
    Verifies that validate_damage_claim_eligibility rejects claims
    for uninsured shipments with HTTP 400 / eligible=False.
    """
    file_uninsured = ImportFile(
        import_file_code="IMP-UNINS-001",
        company_name="Al Sorour Co",
        supplier_name="Global Supplier",
        status="Open",
        owner="Test",
        is_uninsured=True,
        deemed_insurance_amount_egp=5000.0,
    )
    db_session.add(file_uninsured)
    db_session.commit()

    service = CargoInsuranceService(db_session)
    eligibility = service.validate_damage_claim_eligibility(file_uninsured.import_file_id)

    assert eligibility.eligible is False
    assert eligibility.is_uninsured is True
    assert "⚠️ لا يمكن تقديم مطالبة تعويض لشركة التأمين" in eligibility.rejection_reason


def test_damage_claim_eligibility_gate_rejection_for_draft_policy(db_session):
    """
    Verifies that claims cannot be filed against DRAFT (not officially ISSUED) policies.
    """
    file_obj = ImportFile(
        import_file_code="IMP-DRAFT-001",
        company_name="Al Sorour Co",
        supplier_name="Global Supplier",
        status="Open",
        owner="Test",
        is_uninsured=False,
    )
    db_session.add(file_obj)
    db_session.commit()

    service = CargoInsuranceService(db_session)
    cert = service.create_certificate(CargoInsuranceCertificateCreate(
        import_file_id=file_obj.import_file_id,
        insured_entity_name="Al Sorour Import Co",
        port_of_loading="Shanghai Port",
        port_of_discharge="Alexandria Port",
        currency="USD",
        exchange_rate=50.0,
        invoice_value=100000.0,
        freight_cost=5000.0,
        policy_number="POL-DELTA-9988",
        insurance_company_name="Delta Insurance",
    ))
    assert cert.status == "DRAFT"

    eligibility = service.validate_damage_claim_eligibility(file_obj.import_file_id)
    assert eligibility.eligible is False
    assert eligibility.policy_status == "DRAFT"
    assert "في حالة DRAFT ولم تصدر رسمياً بعد" in eligibility.rejection_reason


def test_damage_claim_eligibility_success_for_issued_policy(db_session):
    """
    Verifies that an officially ISSUED policy grants claim eligibility
    and auto-pulls policy_number, insurance_company, and max_claim_limit_egp.
    """
    file_obj = ImportFile(
        import_file_code="IMP-ISSUED-001",
        company_name="Al Sorour Co",
        supplier_name="Global Supplier",
        status="Open",
        owner="Test",
        is_uninsured=False,
    )
    db_session.add(file_obj)
    db_session.commit()

    service = CargoInsuranceService(db_session)
    cert = service.create_certificate(CargoInsuranceCertificateCreate(
        import_file_id=file_obj.import_file_id,
        insured_entity_name="Al Sorour Import Co",
        port_of_loading="London Gateway",
        port_of_discharge="Dekheila Port",
        currency="USD",
        exchange_rate=50.0,
        invoice_value=80000.0,
        freight_cost=4000.0,
        policy_number="POL-DELTA-2026-0016",
        insurance_company_name="Delta Insurance Company",
    ))
    service.issue_certificate(cert.certificate_id)

    eligibility = service.validate_damage_claim_eligibility(file_obj.import_file_id)
    assert eligibility.eligible is True
    assert eligibility.policy_status == "ISSUED"
    assert eligibility.policy_number == "POL-DELTA-2026-0016"
    assert eligibility.insurance_company == "Delta Insurance Company"
    assert eligibility.max_claim_limit_egp > 0


def test_warehouse_receiving_discrepancy_and_inspection_gate(db_session):
    """
    End-to-end test verifying that warehouse receiving blocks damage claims
    if the shipment is uninsured or policy is not issued.
    """
    file_uninsured = ImportFile(
        import_file_code="IMP-WR-001",
        company_name="Al Sorour Co",
        supplier_name="Global Supplier",
        status="Open",
        owner="Test",
        is_uninsured=True,
    )
    db_session.add(file_uninsured)
    db_session.commit()

    grn = WarehouseReceivingRecord(
        grn_code="GRN-2026-9999",
        import_file_id=file_uninsured.import_file_id,
                warehouse_name="Main Bonded Warehouse",
        arrival_datetime=datetime.now(timezone.utc),
        total_invoiced_qty=100,
        total_accepted_qty=90,
        total_shortage_qty=0,
        total_damaged_qty=10,
        status="Goods Received",
    )
    db_session.add(grn)
    db_session.commit()

    # Attempting to report discrepancy with insurance_claim_filed=True on uninsured shipment MUST raise HTTP 400
    with pytest.raises(HTTPException) as exc_info:
        report_receiving_discrepancy_service(
            db_session,
            grn.receiving_id,
            DiscrepancyReportSubmit(
                discrepancy_type="Damage",
                discrepancy_notes="Damaged pallets upon opening container",
                insurance_claim_filed=True,
            )
        )
    assert exc_info.value.status_code == 400
    assert "Uninsured Shipment" in exc_info.value.detail

    # Attempting to submit formal inspection protocol with insurance_claim_filed=True MUST also raise HTTP 400
    with pytest.raises(HTTPException) as exc_info2:
        submit_warehouse_inspection_protocol_service(
            db_session,
            grn.receiving_id,
            WarehouseInspectionSubmit(
                inspection_date=datetime.now(timezone.utc),
                inspection_verdict="ACCEPTED_WITH_DISCREPANCY",
                insurance_claim_filed=True,
                claim_amount_estimated=15000.0,
            )
        )
    assert exc_info2.value.status_code == 400
    assert "Uninsured Shipment" in exc_info2.value.detail


def test_cargo_insurance_other_costs_excluded_from_cif_egp_and_deemed_insurance():
    """CONF-04: other_costs must be excluded from cif_value, cif_value_egp, and deemed_insurance_amount_egp."""
    res_no_other = calculate_cargo_insurance_engine(
        InsuranceCalculationInput(
            invoice_value=50000.0,
            freight_cost=2000.0,
            other_costs=0.0,
            exchange_rate=50.0,
            is_uninsured=True,
        )
    )
    res_with_other = calculate_cargo_insurance_engine(
        InsuranceCalculationInput(
            invoice_value=50000.0,
            freight_cost=2000.0,
            other_costs=5000.0,
            exchange_rate=50.0,
            is_uninsured=True,
        )
    )
    assert res_with_other.cif_value == 52000.0
    assert res_with_other.cif_value == res_no_other.cif_value
    assert res_with_other.cif_value_egp == 2600000.0
    assert res_with_other.cif_value_egp == res_no_other.cif_value_egp
    assert res_with_other.deemed_insurance_amount_egp == 26000.0
    assert res_with_other.deemed_insurance_amount_egp == res_no_other.deemed_insurance_amount_egp


def test_issued_certificate_not_recalculated_and_retains_stored_values(db_session):
    """CONF-04: Historical ISSUED certificates must not be recalculated and retain their stored CIF/premiums."""
    from modules.cargo_insurance.schemas import CargoInsuranceCertificateUpdate

    cert = CargoInsuranceCertificate(
        certificate_code="INS-2026-90001",
        insured_entity_name="Legacy Issued Co",
        insurance_company_name="Misr Insurance Co",
        transport_mode="OCEAN",
        port_of_loading="Hamburg",
        port_of_discharge="Alexandria",
        currency="USD",
        exchange_rate=50.0,
        invoice_value=100000.0,
        freight_cost=5000.0,
        other_logistics_costs=1000.0,
        cif_value=106000.0,
        markup_percentage=0.10,
        insured_value=116600.0,
        coverage_clause="ICC_A",
        include_war_and_strikes=True,
        base_rate=0.0025,
        war_rate=0.0005,
        base_premium=291.50,
        war_strikes_premium=58.30,
        net_premium=349.80,
        minimum_premium=30.0,
        issuance_fee=15.0,
        tax_rate=0.05,
        tax_amount=18.24,
        total_payable_premium=383.04,
        status="ISSUED",
        issued_at=datetime.now(timezone.utc),
    )
    db_session.add(cert)
    db_session.commit()
    db_session.refresh(cert)

    svc = CargoInsuranceService(db_session)
    fetched = svc.get_certificate(cert.certificate_id)
    from decimal import Decimal
    assert fetched.cif_value == Decimal("106000.00")
    assert fetched.total_payable_premium == Decimal("383.04")

    with pytest.raises(HTTPException) as exc_info:
        svc.update_certificate(
            cert.certificate_id,
            CargoInsuranceCertificateUpdate(freight_cost=6000.0),
            current_user="tester",
        )
    assert exc_info.value.status_code == 409

    db_session.refresh(cert)
    assert cert.cif_value == Decimal("106000.00")
    assert cert.total_payable_premium == Decimal("383.04")

