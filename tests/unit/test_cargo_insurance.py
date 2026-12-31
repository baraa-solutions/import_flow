from datetime import datetime, date
from decimal import Decimal

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database.database import Base
from modules.cargo_insurance.schemas import (
    InsuranceCalculationInput,
    CargoInsuranceCertificateCreate,
    CargoInsuranceCertificateUpdate,
)
from modules.cargo_insurance.service import (
    CargoInsuranceService,
    calculate_cargo_insurance_engine,
)
from modules.import_files.model import ImportFile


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


def test_cargo_insurance_calculation_formula_standard():
    # 1. Test standard ICC_A ocean shipment with War & Strikes
    payload = InsuranceCalculationInput(
        invoice_value=100000.0,
        freight_cost=5000.0,
        other_costs=1000.0,
        markup_percentage=0.10,
        coverage_clause="ICC_A",
        transport_mode="OCEAN",
        include_war_and_strikes=True,
        currency="USD",
        exchange_rate=50.0,
        minimum_premium=30.0,
        issuance_fee=15.0,
        tax_rate=0.05,
    )
    result = calculate_cargo_insurance_engine(payload)

    assert result.cif_value == 105000.0
    assert result.insured_value == 115500.0 # 105,000 * 1.10
    assert result.base_rate == 0.0025      # ICC_A 0.25%
    assert result.base_premium == 288.75   # 115,500 * 0.0025
    assert result.war_rate == 0.0005       # 0.05%
    assert result.war_strikes_premium == 57.75 # 115,500 * 0.0005
    assert result.net_premium == 346.50    # 288.75 + 57.75
    assert result.issuance_fee == 15.00
    assert result.tax_amount == 18.07      # round((346.50 + 15.00) * 0.05, 2) = 18.07
    assert result.total_payable_premium == 379.57 # 346.50 + 15.00 + 18.07


def test_cargo_insurance_air_and_icc_clauses():
    # Test Air All Risks
    air_input = InsuranceCalculationInput(
        invoice_value=50000.0,
        freight_cost=2000.0,
        other_costs=0.0,
        exchange_rate=50.0,
        coverage_clause="AIR_ALL_RISKS",
        transport_mode="AIR",
        include_war_and_strikes=False,
    )
    air_res = calculate_cargo_insurance_engine(air_input)
    assert air_res.cif_value == 52000.0
    assert air_res.insured_value == 57200.0
    assert air_res.base_rate == 0.0020 # Air All Risks 0.20%
    assert air_res.war_strikes_premium == 0.0

    # Test ICC_C (Minimum Coverage 0.10%)
    c_input = InsuranceCalculationInput(
        invoice_value=50000.0,
        freight_cost=2000.0,
        other_costs=0.0,
        exchange_rate=50.0,
        coverage_clause="ICC_C",
        transport_mode="OCEAN",
        include_war_and_strikes=False,
    )
    c_res = calculate_cargo_insurance_engine(c_input)
    assert c_res.base_rate == 0.0010
    assert c_res.base_premium == 57.20


def test_cargo_insurance_minimum_premium_policy():
    # Low value sample shipment where calculated premium < minimum $30.00
    low_input = InsuranceCalculationInput(
        invoice_value=1000.0,
        freight_cost=100.0,
        other_costs=0.0,
        exchange_rate=50.0,
        coverage_clause="ICC_C",
        include_war_and_strikes=False,
        minimum_premium=30.0,
        issuance_fee=15.0,
        tax_rate=0.05,
    )
    low_res = calculate_cargo_insurance_engine(low_input)
    # Calculated base is 1,210 * 0.0010 = 1.21 < 30.00
    assert low_res.base_premium == 1.21
    assert low_res.net_premium == 30.00 # Minimum floor applied
    assert low_res.tax_amount == 2.25   # (30 + 15) * 0.05
    assert low_res.total_payable_premium == 47.25 # 30 + 15 + 2.25


def test_cargo_insurance_certificate_workflow(db_session):
    service = CargoInsuranceService(db_session)

    # 1. Create Certificate Draft
    create_dto = CargoInsuranceCertificateCreate(
        insured_entity_name="Al-Ahram Industrial Corp",
        insurance_company_name="Misr Insurance Co",
        transport_mode="OCEAN",
        carrier_name="Maersk Line",
        vessel_or_flight_no="Maersk Mc-Kinney Moller",
        voyage_number="V.2608",
        tracking_reference="MAEU-88912401",
        port_of_loading="Shanghai Port, China",
        port_of_discharge="Alexandria Port, Egypt",
        currency="USD",
        exchange_rate=48.50,
        invoice_value=85000.0,
        freight_cost=4200.0,
        other_logistics_costs=800.0,
        markup_percentage=0.10,
        coverage_clause="ICC_A",
        include_war_and_strikes=True,
        goods_description="Industrial Textile Machines & Spare Parts",
        package_count=45,
        package_type="Wooden Crates",
        gross_weight_kg=14200.0,
    )

    cert = service.create_certificate(create_dto, current_user="ahmed_ops")
    assert cert.certificate_id is not None
    assert cert.certificate_code == f"INS-{datetime.now().year}-00001"
    assert cert.status == "DRAFT"
    assert cert.other_logistics_costs == 800.0
    assert cert.cif_value == 89200.0
    assert cert.insured_value == 98120.0
    assert cert.total_payable_premium > 0

    # 2. Query Certificate
    fetched = service.get_certificate(cert.certificate_id)
    assert fetched.insured_entity_name == "Al-Ahram Industrial Corp"

    # 3. Update Certificate
    update_dto = CargoInsuranceCertificateUpdate(
        freight_cost=4500.0,
        remarks="Updated after final freight booking confirmation",
    )
    updated = service.update_certificate(cert.certificate_id, update_dto, current_user="ahmed_ops")
    assert updated.freight_cost == 4500.0
    assert updated.other_logistics_costs == 800.0
    assert updated.cif_value == 89500.0
    assert updated.insured_value == 98450.0

    # 4. Officially Issue Certificate
    issued = service.issue_certificate(cert.certificate_id, current_user="ahmed_ops")
    assert issued.status == "ISSUED"
    assert issued.issued_at is not None

    # 5. List Certificates
    items, total = service.list_certificates(search="Al-Ahram")
    assert total == 1
    assert items[0].certificate_id == cert.certificate_id

    # 6. Soft Delete: an ISSUED certificate cannot be deleted (409, security review); a draft can
    with pytest.raises(HTTPException) as exc:
        service.delete_certificate(cert.certificate_id)
    assert exc.value.status_code == 409
    cert.status = "DRAFT"
    db_session.commit()
    service.delete_certificate(cert.certificate_id)
    items_after, total_after = service.list_certificates()
    assert total_after == 0


def test_fixed_amounts_converted_to_certificate_currency(db_session):
    # Seed USD at 50.0 EGP
    from decimal import Decimal
    from modules.currencies.model import Currency, ExchangeRate
    usd = db_session.query(Currency).filter(Currency.currency_code == "USD").first()
    if not usd:
        usd = Currency(currency_code="USD", currency_name="US Dollar", currency_symbol="$", is_active=True)
        db_session.add(usd)
        db_session.flush()
    rate = ExchangeRate(
        currency_id=usd.currency_id,
        commercial_rate=Decimal("50.0"),
        customs_rate=Decimal("50.0"),
        effective_date=date(2020, 1, 1),
        is_active=True,
    )
    db_session.add(rate)
    db_session.commit()

    service = CargoInsuranceService(db_session)
    # EGP certificate with low value
    cert = service.create_certificate(
        CargoInsuranceCertificateCreate(
            insured_entity_name="EGP Importer",
            insurance_company_name="Misr Insurance",
            port_of_loading="Shanghai",
            port_of_discharge="Alexandria",
            currency="EGP",
            invoice_value=20000.0,
            freight_cost=0.0,
            coverage_clause="ICC_C",
            include_war_and_strikes=False,
        ),
        current_user="tester",
    )
    # Min premium converted from 30 USD * 50 = 1500 EGP
    # Issuance fee converted from 15 USD * 50 = 750 EGP
    # Tax = (1500 + 750) * 0.05 = 112.50
    # Total = 1500 + 750 + 112.50 = 2362.50 EGP
    assert cert.net_premium == 1500.00
    assert cert.issuance_fee == 750.00
    assert cert.tax_amount == 112.50
    assert cert.total_payable_premium == 2362.50


def test_fixed_amounts_missing_fx_rate_409(db_session):
    service = CargoInsuranceService(db_session)
    with pytest.raises(HTTPException) as exc_info:
        service.calculate_insurance(
            InsuranceCalculationInput(
                invoice_value=10000.0,
                freight_cost=0.0,
                currency="EGP",
            )
        )
    assert exc_info.value.status_code == 409
    assert isinstance(exc_info.value.detail, str)


def test_draft_edit_keeps_stored_rates(db_session):
    service = CargoInsuranceService(db_session)
    cert = service.create_certificate(
        CargoInsuranceCertificateCreate(
            insured_entity_name="Stable Importer",
            insurance_company_name="Misr Insurance",
            port_of_loading="Shanghai",
            port_of_discharge="Alexandria",
            currency="USD",
            exchange_rate=50.0,
            invoice_value=100000.0,
            freight_cost=5000.0,
            coverage_clause="ICC_A",
            include_war_and_strikes=True,
        ),
        current_user="tester",
    )
    from decimal import Decimal
    assert cert.base_rate == Decimal("0.0025")
    assert cert.war_rate == Decimal("0.0005")

    # Change ICC_A parameter in DB
    from modules.common.system_parameters import SystemParameter
    param = db_session.query(SystemParameter).filter(SystemParameter.param_key == "INSURANCE_RATE_ICC_A").first()
    if param:
        param.param_value = "0.0030"
    else:
        db_session.add(SystemParameter(param_key="INSURANCE_RATE_ICC_A", param_value="0.0030", description="ICC_A", created_by="tester", updated_by="tester"))
    db_session.commit()

    # Update only remarks
    updated = service.update_certificate(
        cert.certificate_id,
        CargoInsuranceCertificateUpdate(remarks="Only remarks changed"),
        current_user="tester",
    )
    # Stored base_rate must remain 0.0025, not 0.0030
    assert updated.base_rate == Decimal("0.0025")
    assert updated.war_rate == Decimal("0.0005")


def test_issue_certificate_rejects_missing_insurer_422(db_session):
    service = CargoInsuranceService(db_session)
    cert = service.create_certificate(
        CargoInsuranceCertificateCreate(
            insured_entity_name="No Insurer Importer",
            port_of_loading="Shanghai",
            port_of_discharge="Alexandria",
            exchange_rate=50.0,
            invoice_value=5000.0,
            insurance_company_id=None,
            insurance_company_name=None,
        ),
        current_user="tester",
    )
    with pytest.raises(HTTPException) as exc_info:
        service.issue_certificate(cert.certificate_id, current_user="tester")
    assert exc_info.value.status_code == 422

    service.update_certificate(
        cert.certificate_id,
        CargoInsuranceCertificateUpdate(insurance_company_name="   "),
        current_user="tester",
    )
    with pytest.raises(HTTPException) as exc_info:
        service.issue_certificate(cert.certificate_id, current_user="tester")
    assert exc_info.value.status_code == 422


def test_foreign_currency_missing_fx_rate_409(db_session):
    service = CargoInsuranceService(db_session)
    with pytest.raises(HTTPException) as exc_info:
        service.calculate_insurance(
            InsuranceCalculationInput(
                invoice_value=10000.0,
                freight_cost=0.0,
                currency="USD",
                exchange_rate=None,
            )
        )
    assert exc_info.value.status_code == 409

    with pytest.raises(HTTPException) as exc_info_engine:
        calculate_cargo_insurance_engine(
            InsuranceCalculationInput(
                invoice_value=10000.0,
                freight_cost=0.0,
                currency="USD",
                exchange_rate=None,
            )
        )
    assert exc_info_engine.value.status_code == 409


def test_set_uninsured_uses_approved_fx_rate_for_non_usd(db_session):
    from decimal import Decimal
    from modules.currencies.model import Currency, ExchangeRate

    eur = Currency(currency_code="EUR", currency_name="Euro", currency_symbol="€", is_active=True)
    db_session.add(eur)
    db_session.flush()
    db_session.add(
        ExchangeRate(
            currency_id=eur.currency_id,
            commercial_rate=Decimal("55.0"),
            customs_rate=Decimal("55.0"),
            effective_date=date(2020, 1, 1),
            is_active=True,
        )
    )
    imp_file = ImportFile(
        import_file_code="IMP-FX-EUR-001",
        company_name="Al Sorour Co",
        supplier_name="Euro Supplier",
        estimated_cost=10000.0,
        estimated_cost_currency="EUR",
    )
    db_session.add(imp_file)
    db_session.commit()

    service = CargoInsuranceService(db_session)
    res = service.set_uninsured(imp_file.import_file_id, True, current_user="tester")

    assert res["is_uninsured"] is True
    assert res["deemed_insurance_rate"] == Decimal("0.01")
    assert res["deemed_insurance_amount_egp"] == 5500.0
    db_session.refresh(imp_file)
    assert imp_file.deemed_insurance_amount_egp == 5500.0


def test_set_uninsured_missing_fx_rate_409(db_session):
    imp_file = ImportFile(
        import_file_code="IMP-FX-MISSING-001",
        company_name="Al Sorour Co",
        supplier_name="Euro Supplier",
        estimated_cost=10000.0,
        estimated_cost_currency="EUR",
    )
    db_session.add(imp_file)
    db_session.commit()

    service = CargoInsuranceService(db_session)
    with pytest.raises(HTTPException) as exc_info:
        service.set_uninsured(imp_file.import_file_id, True, current_user="tester")
    assert exc_info.value.status_code == 409
    assert "EUR" in str(exc_info.value.detail)
    db_session.refresh(imp_file)
    assert imp_file.is_uninsured is False


def test_set_uninsured_egp_currency_no_fx_row_needed(db_session):
    imp_file = ImportFile(
        import_file_code="IMP-FX-EGP-001",
        company_name="Al Sorour Co",
        supplier_name="Local Supplier",
        estimated_cost=10000.0,
        estimated_cost_currency="EGP",
    )
    db_session.add(imp_file)
    db_session.commit()

    service = CargoInsuranceService(db_session)
    res = service.set_uninsured(imp_file.import_file_id, True, current_user="tester")

    assert res["is_uninsured"] is True
    assert res["deemed_insurance_rate"] == Decimal("0.01")
    assert res["deemed_insurance_amount_egp"] == 100.0


def test_set_uninsured_false_clears_without_fx_rate(db_session):
    imp_file = ImportFile(
        import_file_code="IMP-FX-CLEAR-001",
        company_name="Al Sorour Co",
        supplier_name="Euro Supplier",
        estimated_cost=10000.0,
        estimated_cost_currency="EUR",
        is_uninsured=True,
        deemed_insurance_rate=0.01,
        deemed_insurance_amount_egp=5500.0,
    )
    db_session.add(imp_file)
    db_session.commit()

    service = CargoInsuranceService(db_session)
    res = service.set_uninsured(imp_file.import_file_id, False, current_user="tester")

    assert res["is_uninsured"] is False
    assert res["deemed_insurance_amount_egp"] == 0.0


@pytest.mark.parametrize("incoterm_code", ["CIF", "CIP"])
def test_set_uninsured_on_cif_cip_zeroes_deemed_insurance(db_session, incoterm_code):
    imp_file = ImportFile(
        import_file_code=f"IMP-UNINS-{incoterm_code}",
        company_name="Al Sorour Co",
        supplier_name="Global Exporter",
        incoterm_code=incoterm_code,
        estimated_cost=100000.0,
        estimated_cost_currency="EGP",
    )
    db_session.add(imp_file)
    db_session.commit()

    service = CargoInsuranceService(db_session)
    res = service.set_uninsured(imp_file.import_file_id, True, current_user="tester")

    assert res["is_uninsured"] is True
    assert res["deemed_insurance_amount_egp"] == 0.0
    assert res["deemed_insurance_rate"] == Decimal("0.01")
    db_session.refresh(imp_file)
    assert imp_file.is_uninsured is True
    assert imp_file.deemed_insurance_amount_egp == 0.0
    assert imp_file.deemed_insurance_rate == Decimal("0.01")

