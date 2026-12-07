import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from fastapi import HTTPException

from database.database import Base
from modules.common.system_parameters import SystemParameter
from modules.cargo_insurance.schemas import (
    InsuranceCalculationInput,
    CargoInsuranceCertificateCreate,
    CargoInsuranceCertificateUpdate,
)
from modules.cargo_insurance.service import (
    CargoInsuranceService,
    calculate_cargo_insurance_engine,
    load_insurance_rates,
)


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()


def test_insurance_tax_rate_parameter_bounds_fallback(db_session):
    # Set INSURANCE_TAX_RATE to "5" (500%), which is outside [0, 1]
    db_session.add(
        SystemParameter(
            param_key="INSURANCE_TAX_RATE",
            param_value="5",
            description="Invalid high tax rate",
            created_by="tester",
            updated_by="tester",
        )
    )
    db_session.commit()

    rates = load_insurance_rates(db_session)
    # Must fall back to default 0.05
    assert rates.tax_rate == 0.05


def test_golden_case_insurance_calculation():
    inp = InsuranceCalculationInput(
        invoice_value=10000.0,
        freight_cost=1000.0,
        exchange_rate=50.0,
        coverage_clause="ICC_A",
        include_war_and_strikes=True,
    )
    res = calculate_cargo_insurance_engine(inp)
    assert res.cif_value == 11000.00
    assert res.insured_value == 12100.00
    assert res.base_rate == 0.0025
    assert res.base_premium == 30.25
    assert res.war_rate == 0.0005
    assert res.war_strikes_premium == 6.05
    assert res.net_premium == 36.30
    assert res.issuance_fee == 15.00
    # taxable = 36.30 + 15.00 = 51.30. tax = 51.30 * 0.05 = 2.565
    assert res.tax_amount in (2.56, 2.57)
    assert res.total_payable_premium in (53.86, 53.87)


def test_exchange_rate_bounds_422():
    with pytest.raises(ValueError):
        CargoInsuranceCertificateCreate(
            insured_entity_name="Test Importer",
            port_of_loading="Shanghai",
            port_of_discharge="Alexandria",
            invoice_value=1000.0,
            exchange_rate=-50.0,
        )

    with pytest.raises(ValueError):
        CargoInsuranceCertificateCreate(
            insured_entity_name="Test Importer",
            port_of_loading="Shanghai",
            port_of_discharge="Alexandria",
            invoice_value=1000.0,
            tax_rate=1.5,
        )

    with pytest.raises(ValueError):
        InsuranceCalculationInput(
            invoice_value=1000.0,
            tax_rate=1.5,
        )

    with pytest.raises(ValueError):
        CargoInsuranceCertificateUpdate(exchange_rate=-1.0)

    with pytest.raises(ValueError):
        CargoInsuranceCertificateUpdate(exchange_rate=0.0)

    with pytest.raises(ValueError):
        CargoInsuranceCertificateUpdate(tax_rate=1.5)

    with pytest.raises(ValueError):
        CargoInsuranceCertificateUpdate(markup_percentage=1.2)


def test_issue_guard_requires_insurer(db_session):
    service = CargoInsuranceService(db_session)
    cert = service.create_certificate(
        CargoInsuranceCertificateCreate(
            insured_entity_name="Test Importer",
            port_of_loading="Shanghai",
            port_of_discharge="Alexandria",
            exchange_rate=50.0,
            invoice_value=5000.0,
            insurance_company_id=None,
            insurance_company_name=None,
        ),
        current_user="tester",
    )
    assert cert.certificate_id is not None
    assert cert.status == "DRAFT"

    # Issue without insurer gives 422
    with pytest.raises(HTTPException) as exc_info:
        service.issue_certificate(cert.certificate_id, current_user="tester")
    assert exc_info.value.status_code == 422
    assert "لا يمكن إصدار الوثيقة بدون شركة التأمين" in str(exc_info.value.detail)


def test_issue_guard_requires_positive_insured_value(db_session):
    service = CargoInsuranceService(db_session)
    cert = service.create_certificate(
        CargoInsuranceCertificateCreate(
            insured_entity_name="Test Importer",
            insurance_company_name="Misr Insurance",
            port_of_loading="Shanghai",
            port_of_discharge="Alexandria",
            exchange_rate=50.0,
            invoice_value=0.0,
            freight_cost=0.0,
            other_logistics_costs=0.0,
        ),
        current_user="tester",
    )
    # insured_value is 0.0
    assert cert.insured_value == 0.0

    with pytest.raises(HTTPException) as exc_info:
        service.issue_certificate(cert.certificate_id, current_user="tester")
    assert exc_info.value.status_code == 422
    assert "لا يمكن إصدار الوثيقة بقيمة تأمينية غير صالحة" in str(exc_info.value.detail)
