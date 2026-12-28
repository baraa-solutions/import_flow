"""Reference tests for Case B customs engine calculations (anonymized inputs)."""

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database.database import Base
from modules.customs_tariff.model import CustomsTariff, PreferentialAgreement
from modules.customs_tariff.schemas import (
    MultiItemCustomsEstimateLine,
    MultiItemCustomsEstimateRequest,
)
from modules.customs_tariff.tariff_calculation_service import (
    estimate_multi_item_customs_duty_service,
)


@pytest.fixture
def case_b_db():
    """In-memory SQLite session with HS 5703290000, GB preferential agreement, and zero fee_codes."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()
    try:
        session.add(
            CustomsTariff(
                hs_code="5703290000",
                hs_description="Carpets and other textile floor coverings (anonymized sample)",
                customs_category="TEXTILES",
                customs_duty_rate=Decimal("60.00"),
                vat_rate=Decimal("14.00"),
                schedule_tax_rate=Decimal("0.00"),
                development_fee_rate=Decimal("0.00"),
                import_fee_rate=Decimal("0.00"),
                customs_service_fee_rate=Decimal("1.00"),
                effective_from=date(2026, 1, 1),
                is_active=True,
            )
        )
        session.add(
            PreferentialAgreement(
                hs_code="5703290000",
                agreement_name="Egypt-UK Trade Agreement",
                reduction_type="full_duty_exemption",
                reduction_percentage=Decimal("1.00"),
                origin_countries="GB",
                effective_from=date(2026, 1, 1),
            )
        )
        session.commit()
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


def _case_b_request(*, cif_declared_total_egp: Decimal | None = None) -> MultiItemCustomsEstimateRequest:
    return MultiItemCustomsEstimateRequest(
        currency="USD",
        exchange_rate=Decimal("54.9097"),
        freight_currency="GBP",
        freight_foreign_amount=Decimal("170"),
        freight_exchange_rate=Decimal("71.99702"),
        has_freight_document=True,
        insurance_egp=Decimal("450.00"),
        has_insurance_document=True,
        unloading_egp=Decimal("4500.00"),
        additional_fees_egp=Decimal("0.00"),
        cif_declared_total_egp=cif_declared_total_egp,
        estimate_date=date(2026, 11, 27),
        incoterm="EXFACTORY",
        lines=[
            MultiItemCustomsEstimateLine(
                line_no=1,
                hs_code="5703290000",
                value_fc=Decimal("5505.98"),
                origin_country="GB",
                preferential_status="PREFERENTIAL",
            )
        ],
    )


def test_case_b_computed_cif_and_exempted_duty(case_b_db):
    """Case B (computed CIF = 319,521.20): taxes = 47,928.18 and exempted duty = 191,712.72."""
    res = estimate_multi_item_customs_duty_service(case_b_db, _case_b_request())

    assert res.fob_value_egp == Decimal("302331.71")
    assert res.freight_egp == Decimal("12239.49")
    assert res.insurance_egp == Decimal("450.00")
    assert res.unloading_egp == Decimal("4500.00")
    assert res.cif_total_egp == Decimal("319521.20")
    assert res.total_duty_egp == Decimal("0.00")
    assert res.total_vat_egp == Decimal("44732.97")
    assert res.total_customs_service_fee_egp == Decimal("3195.21")
    assert res.items_taxes_total_egp == Decimal("47928.18")
    assert res.additional_fees_egp == Decimal("0.00")
    assert res.lines[0].standard_duty_egp == Decimal("191712.72")
    assert res.lines[0].exempted_duty_egp == Decimal("191712.72")
    assert res.standard_duty_egp == Decimal("191712.72")
    assert res.exempted_duty_egp == Decimal("191712.72")


def test_case_b_declared_cif_330195_and_exempted_duty(case_b_db):
    """Case B (declared CIF = 330,195.00): taxes = 49,529.25 and exempted duty = 198,117.00."""
    res = estimate_multi_item_customs_duty_service(
        case_b_db, _case_b_request(cif_declared_total_egp=Decimal("330195.00"))
    )

    assert res.cif_total_egp == Decimal("330195.00")
    assert res.total_duty_egp == Decimal("0.00")
    assert res.total_vat_egp == Decimal("46227.30")
    assert res.total_customs_service_fee_egp == Decimal("3301.95")
    assert res.items_taxes_total_egp == Decimal("49529.25")
    assert res.additional_fees_egp == Decimal("0.00")
    assert res.lines[0].standard_duty_egp == Decimal("198117.00")
    assert res.lines[0].exempted_duty_egp == Decimal("198117.00")
    assert res.standard_duty_egp == Decimal("198117.00")
    assert res.exempted_duty_egp == Decimal("198117.00")
