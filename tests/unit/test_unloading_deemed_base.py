"""DECISIONS.md:77 test: unloading_egp stays outside deemed freight and deemed insurance bases."""

from datetime import date
from decimal import Decimal

from modules.common.system_parameters import SystemParameter
from modules.customs_tariff.model import CustomsTariff
from modules.customs_tariff.schemas import (
    MultiItemCustomsEstimateLine,
    MultiItemCustomsEstimateRequest,
)
from modules.customs_tariff.tariff_calculation_service import (
    estimate_multi_item_customs_duty_service,
)


def _ensure_param(db_session, key: str, value: str) -> None:
    row = db_session.query(SystemParameter).filter(SystemParameter.param_key == key).first()
    if row is None:
        db_session.add(
            SystemParameter(
                param_key=key,
                param_value=value,
                description=f"Test parameter {key}",
                is_active=True,
            )
        )
    else:
        row.param_value = value
        row.is_active = True


def test_unloading_egp_excluded_from_deemed_freight_and_insurance_base(db_session):
    """DECISIONS.md:77: when has_freight_document=False and has_insurance_document=False,
    unloading_egp must NOT enter the deemed freight or deemed insurance calculation base.
    """
    _ensure_param(db_session, "settlement.deemed_freight_pct", "2.0")
    _ensure_param(db_session, "settlement.deemed_insurance_pct", "1.0")
    hs = "8471300099"
    existing = db_session.query(CustomsTariff).filter(CustomsTariff.hs_code == hs).first()
    if existing is None:
        db_session.add(
            CustomsTariff(
                hs_code=hs,
                hs_description="Test item for unloading deemed-base exclusion",
                customs_category="MACHINERY",
                customs_duty_rate=Decimal("5.00"),
                vat_rate=Decimal("14.00"),
                schedule_tax_rate=Decimal("0.00"),
                development_fee_rate=Decimal("0.00"),
                import_fee_rate=Decimal("0.00"),
                customs_service_fee_rate=Decimal("1.00"),
                effective_from=date(2026, 1, 1),
                is_active=True,
            )
        )
    db_session.commit()

    base_kwargs = dict(
        currency="USD",
        exchange_rate=Decimal("50.0000"),
        has_freight_document=False,
        has_insurance_document=False,
        freight_egp=Decimal("0.00"),
        insurance_egp=Decimal("0.00"),
        additional_fees_egp=Decimal("0.00"),
        estimate_date=date(2026, 12, 1),
        incoterm="EXW",
        lines=[
            MultiItemCustomsEstimateLine(
                line_no=1,
                hs_code=hs,
                value_fc=Decimal("10000.00"),
            )
        ],
    )

    without_unloading = estimate_multi_item_customs_duty_service(
        db_session,
        MultiItemCustomsEstimateRequest(**base_kwargs, unloading_egp=Decimal("0.00")),
    )
    with_unloading = estimate_multi_item_customs_duty_service(
        db_session,
        MultiItemCustomsEstimateRequest(**base_kwargs, unloading_egp=Decimal("8800.00")),
    )

    assert with_unloading.unloading_egp == Decimal("8800.00")
    assert without_unloading.freight_source.startswith("deemed")
    assert without_unloading.insurance_source == "deemed"
    # Deemed freight and deemed insurance must be identical regardless of unloading_egp.
    assert with_unloading.freight_egp == without_unloading.freight_egp
    assert with_unloading.insurance_egp == without_unloading.insurance_egp
    # Unloading still appears once in CIF total (does not alter deemed base).
    assert with_unloading.cif_total_egp == without_unloading.cif_total_egp + Decimal("8800.00")
