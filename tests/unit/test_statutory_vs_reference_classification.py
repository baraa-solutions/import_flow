"""TDD tests for statutory tax vs reference/manual fee classification on MultiItemCustomsBreakdown."""

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database.database import Base
from modules.customs_tariff.model import CustomsTariff, FeeCode, TradeRemedyMeasure
from modules.customs_tariff.schemas import (
    MultiItemCustomsEstimateLine,
    MultiItemCustomsEstimateRequest,
)
from modules.customs_tariff.tariff_calculation_service import (
    estimate_multi_item_customs_duty_service,
)


@pytest.fixture
def tax_classification_db():
    """In-memory SQLite session with HS tariff (duty/VAT/ATS/sched/dev/imp), trade remedy, and fee_codes."""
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
                hs_code="73089090",
                hs_description="Steel structural components",
                customs_category="METALS",
                customs_duty_rate=Decimal("10.00"),
                vat_rate=Decimal("14.00"),
                schedule_tax_rate=Decimal("5.00"),
                development_fee_rate=Decimal("2.00"),
                import_fee_rate=Decimal("1.00"),
                customs_service_fee_rate=Decimal("1.00"),
                effective_from=date(2026, 1, 1),
                is_active=True,
            )
        )
        session.add(
            TradeRemedyMeasure(
                measure_code="TRM-CASE-B-01",
                measure_type="ANTI_DUMPING",
                hs_code="73089090",
                origin_country="CN",
                duty_basis="PERCENT_OF_CIF",
                rate_percent=Decimal("10.00"),
                decree_ref="DEC-2026-01",
                effective_from=date(2026, 1, 1),
                is_active=True,
            )
        )
        session.add_all(
            [
                FeeCode(
                    code="1",
                    name_ar="ضريبة الوارد",
                    collection_group="ضريبة جمارك",
                    calculation_type="reference",
                    reference_source="duty_amount",
                    effective_from=date(2026, 1, 1),
                    is_active=True,
                ),
                FeeCode(
                    code="37",
                    name_ar="ضريبة أ.ت.ص",
                    collection_group="أ.ت.ص",
                    calculation_type="reference",
                    reference_source="service_fee_amount",
                    effective_from=date(2026, 1, 1),
                    is_active=True,
                ),
                FeeCode(
                    code="32",
                    name_ar="ضريبة قيمة مضافة",
                    collection_group="ض.مبيعات",
                    calculation_type="reference",
                    reference_source="vat_amount",
                    effective_from=date(2026, 1, 1),
                    is_active=True,
                ),
                FeeCode(
                    code="77",
                    name_ar="ضريبة مهن حرة",
                    collection_group="رسم مستخلص",
                    calculation_type="flat",
                    flat_amount=Decimal("50.00"),
                    effective_from=date(2026, 1, 1),
                    is_active=True,
                ),
                FeeCode(
                    code="390",
                    name_ar="خدمات جمركية",
                    collection_group="رسوم النافذة الموحدة",
                    calculation_type="flat",
                    flat_amount=Decimal("1000.00"),
                    effective_from=date(2026, 1, 1),
                    is_active=True,
                ),
                FeeCode(
                    code="392",
                    name_ar="خدمات معلوماتية",
                    collection_group="رسوم النافذة الموحدة",
                    calculation_type="flat",
                    flat_amount=Decimal("3000.00"),
                    effective_from=date(2026, 1, 1),
                    is_active=True,
                ),
                FeeCode(
                    code="394",
                    name_ar="ضريبة قيمة مضافة على خدمات نافذة",
                    collection_group="رسوم النافذة الموحدة",
                    calculation_type="derived",
                    derived_formula_base_codes="390,392",
                    derived_formula_rate=Decimal("14.00"),
                    effective_from=date(2026, 1, 1),
                    is_active=True,
                ),
            ]
        )
        session.commit()
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


def test_statutory_vs_reference_totals_and_fee_nature_labels(tax_classification_db):
    """Statutory taxes include tariff rates + trade remedy; inspection + fee_codes go to reference_fees_total_egp."""
    req = MultiItemCustomsEstimateRequest(
        currency="USD",
        exchange_rate=Decimal("50.00"),
        freight_egp=Decimal("0.00"),
        insurance_egp=Decimal("0.00"),
        has_freight_document=True,
        has_insurance_document=True,
        estimate_date=date(2026, 6, 1),
        incoterm="CIF",
        lines=[
            MultiItemCustomsEstimateLine(
                line_no=1,
                hs_code="73089090",
                value_fc=Decimal("200.00"),  # CIF = 10,000.00
                origin_country="CN",
                inspection_fee_egp=Decimal("120.00"),
            )
        ],
    )
    res = estimate_multi_item_customs_duty_service(tax_classification_db, req)

    # CIF = 10,000:
    # duty = 1,000; remedy = 1,000; vat_base = 12,000 -> vat = 1,680;
    # schedule = 500; dev = 200; import_fee = 100; service = 100
    expected_statutory = Decimal("4580.00")
    # fee_codes non_tax_total = 50 + 1000 + 3000 + 560 = 4610; inspection = 120 -> 4730
    expected_reference = Decimal("4730.00")

    assert res.total_trade_remedy_duty_egp == Decimal("1000.00")
    assert res.total_inspection_fees_egp == Decimal("120.00")
    assert res.additional_fees_nature == "REFERENCE"
    assert res.statutory_taxes_total_egp == expected_statutory
    assert res.reference_fees_total_egp == expected_reference
    assert res.statutory_taxes_total_egp + res.reference_fees_total_egp == res.grand_total_payable_egp
    assert res.grand_total_payable_egp == res.items_taxes_total_egp + res.additional_fees_egp

    by_code = {item["code"]: item for item in res.fee_codes_breakdown["itemized_fees"]}
    assert by_code["1"]["fee_nature"] == "STATUTORY_TAX"
    assert by_code["37"]["fee_nature"] == "STATUTORY_TAX"
    assert by_code["32"]["fee_nature"] == "STATUTORY_TAX"
    assert by_code["77"]["fee_nature"] == "REFERENCE"
    assert by_code["390"]["fee_nature"] == "REFERENCE"
    assert by_code["392"]["fee_nature"] == "REFERENCE"
    assert by_code["394"]["fee_nature"] == "REFERENCE"
    assert res.fee_codes_breakdown["non_tax_total"] == pytest.approx(4610.0)


def test_manual_additional_fees_sets_nature_without_mutating_fee_codes(tax_classification_db):
    """Manual additional_fees_egp > 0 sets additional_fees_nature='MANUAL' without altering fee_codes_breakdown."""
    req = MultiItemCustomsEstimateRequest(
        currency="USD",
        exchange_rate=Decimal("50.00"),
        freight_egp=Decimal("0.00"),
        insurance_egp=Decimal("0.00"),
        has_freight_document=True,
        has_insurance_document=True,
        additional_fees_egp=Decimal("750.00"),
        estimate_date=date(2026, 6, 1),
        incoterm="CIF",
        lines=[
            MultiItemCustomsEstimateLine(
                line_no=1,
                hs_code="73089090",
                value_fc=Decimal("200.00"),
                origin_country="CN",
                inspection_fee_egp=Decimal("80.00"),
            )
        ],
    )
    res = estimate_multi_item_customs_duty_service(tax_classification_db, req)

    assert res.additional_fees_nature == "MANUAL"
    assert res.additional_fees_egp == Decimal("750.00")
    assert res.reference_fees_total_egp == Decimal("830.00")
    assert res.statutory_taxes_total_egp == Decimal("4580.00")
    assert res.fee_codes_breakdown["non_tax_total"] == pytest.approx(4610.0)


def test_explicit_zero_keeps_catalog_fees_and_is_not_a_manual_override(tax_classification_db):
    request = MultiItemCustomsEstimateRequest(
        currency="USD",
        exchange_rate=Decimal("50"),
        estimate_date=date(2026, 6, 1),
        incoterm="CIF",
        additional_fees_egp=Decimal("0.00"),
        lines=[MultiItemCustomsEstimateLine(
            line_no=1, hs_code="73089090", origin_country="CN", value_fc=Decimal("200"),
        )],
    )
    result = estimate_multi_item_customs_duty_service(tax_classification_db, request)

    assert "additional_fees_egp" in request.model_fields_set
    assert result.additional_fees_nature == "REFERENCE"
    assert result.additional_fees_egp == result.reference_fees_total_egp == Decimal("4610.00")
    assert result.grand_total_payable_egp == result.statutory_taxes_total_egp + Decimal("4610.00")
