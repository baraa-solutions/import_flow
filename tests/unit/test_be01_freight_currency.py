"""
Unit Tests for BE01-T05: Freight comparison in one currency (EGP).
Findings: BE01-F05, BE01-F26.

Verifies:
1. Helper _egp_totals converts quote total costs to EGP via SettlementFx commercial rate on CRD date.
2. Acceptance criteria:
   - USD commercial rate = 50.0, EUR commercial rate = 55.0 on CRD date.
   - Quote A: USD 1000 -> total_cost_egp = 50,000.00.
   - Quote B: EUR 950 -> total_cost_egp = 52,250.00.
   - lowest_freight_cost == 50,000.00 EGP (not 950).
   - average_freight_cost == 51,125.00 EGP.
   - Benchmark rank 1 = Quote A with cost_score == 50.0, Quote B with cost_score == 0.0.
3. Missing exchange rate on CRD date raises HTTP 409 SETTLEMENT_FX_RATE_MISSING.
4. Reliability score uses constant RELIABILITY_WEIGHT (10.0) for all quotes, never dependent on is_awarded.
5. Recommendation text & key advantages display currency codes without hard-coded '$'.
6. average_cost_usd is computed as average_cost_egp / USD rate (or None when no USD rate).
"""

from datetime import date, timedelta
from decimal import Decimal
from typing import Optional
import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database.database import Base
from modules.financial_settlement.validators import SETTLEMENT_FX_RATE_MISSING
from modules.currencies.model import Currency, ExchangeRate
from modules.currencies.service import clear_currency_cache
from modules.external_service_providers.model import ExternalServiceProvider
from modules.freight_quotations.model import FreightRFQRequest, FreightQuotationItem
from modules.freight_quotations.schemas import (
    FreightRFQRequestCreate,
    FreightQuotationItemCreate,
)
from modules.freight_quotations.service import (
    FreightQuotationService,
    COST_WEIGHT,
    FREE_DAYS_WEIGHT,
    FREE_DAYS_CAP,
    TRANSIT_WEIGHT,
    RELIABILITY_WEIGHT,
)


@pytest.fixture
def session_factory():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    clear_currency_cache()
    yield sessionmaker(bind=engine, autoflush=False)
    clear_currency_cache()
    engine.dispose()


@pytest.fixture
def db(session_factory):
    session = session_factory()

    # Seed base currencies
    egp = Currency(currency_id=1, currency_code="EGP", currency_name="Egyptian Pound", currency_symbol="EGP", is_active=True)
    usd = Currency(currency_id=2, currency_code="USD", currency_name="US Dollar", currency_symbol="$", is_active=True)
    eur = Currency(currency_id=3, currency_code="EUR", currency_name="Euro", currency_symbol="€", is_active=True)
    session.add_all([egp, usd, eur])

    # Seed providers
    fwd1 = ExternalServiceProvider(
        provider_id=1,
        partner_code="FWD-001",
        partner_name="Ocean Express Logistics",
        partner_type="Freight Forwarder",
        is_active=True,
    )
    fwd2 = ExternalServiceProvider(
        provider_id=2,
        partner_code="FWD-002",
        partner_name="EuroLine Cargo",
        partner_type="Freight Forwarder",
        is_active=True,
    )
    session.add_all([fwd1, fwd2])
    session.commit()

    yield session
    session.close()


def _seed_rates(db, on_date: date, usd_rate: float = 50.0, eur_rate: Optional[float] = 55.0):
    if usd_rate is not None:
        db.add(
            ExchangeRate(
                currency_id=2,
                commercial_rate=Decimal(str(usd_rate)),
                customs_rate=Decimal(str(usd_rate)),
                effective_date=on_date,
                is_active=True,
            )
        )
    if eur_rate is not None:
        db.add(
            ExchangeRate(
                currency_id=3,
                commercial_rate=Decimal(str(eur_rate)),
                customs_rate=Decimal(str(eur_rate)),
                effective_date=on_date,
                is_active=True,
            )
        )
    db.commit()
    clear_currency_cache()


def test_be01_t05_constants_defined():
    """Verify named constants required by BE01-F26."""
    assert COST_WEIGHT == 50.0
    assert FREE_DAYS_WEIGHT == 25.0
    assert FREE_DAYS_CAP == 28
    assert TRANSIT_WEIGHT == 15.0
    assert RELIABILITY_WEIGHT == 10.0


def test_be01_t05_acceptance_criteria_egp_conversion(db):
    """
    Acceptance criteria test:
    USD commercial 50.0, EUR commercial 55.0 on CRD date.
    Quote A: USD 1000 (ocean 1000) -> total_cost_egp = 50,000.00
    Quote B: EUR 950 (ocean 950) -> total_cost_egp = 52,250.00
    lowest_freight_cost == 50,000.00 (not 950)
    average_freight_cost == 51,125.00
    Benchmark rank 1 = Quote A with cost_score == 50.0, Quote B with cost_score == 0.0
    """
    crd = date(2026, 10, 1)
    _seed_rates(db, crd, usd_rate=50.0, eur_rate=55.0)

    sailing = crd + timedelta(days=3)
    arrival = sailing + timedelta(days=14)

    quotes = [
        FreightQuotationItemCreate(
            provider_id=1,
            provider_name="Ocean Express Logistics",
            currency_code="USD",
            ocean_freight_cost=1000.0,
            local_charges_cost=0.0,
            inland_cost=0.0,
            total_cost=1000.0,
            transit_days=14,
            free_days_at_pod=14,
            sailing_date=sailing,
            estimated_arrival_date=arrival,
        ),
        FreightQuotationItemCreate(
            provider_id=2,
            provider_name="EuroLine Cargo",
            currency_code="EUR",
            ocean_freight_cost=950.0,
            local_charges_cost=0.0,
            inland_cost=0.0,
            total_cost=950.0,
            transit_days=14,
            free_days_at_pod=14,
            sailing_date=sailing,
            estimated_arrival_date=arrival,
        ),
    ]

    rfq_create = FreightRFQRequestCreate(
        title="Comparison USD 1000 vs EUR 950",
        shipping_method="Ocean FCL",
        crd_date=crd,
        pol_name="Shanghai Port",
        pod_name="Alexandria Port",
        quotations=quotes,
    )

    rfq_resp = FreightQuotationService.create_rfq(db, rfq_create)

    # 1. Verify RFQ computed metrics in EGP
    assert rfq_resp.comparison_currency == "EGP"
    assert rfq_resp.lowest_freight_cost == 50000.00
    assert rfq_resp.average_freight_cost == 51125.00
    assert len(rfq_resp.quotations) == 2

    q_a = next(q for q in rfq_resp.quotations if q.currency_code == "USD")
    q_b = next(q for q in rfq_resp.quotations if q.currency_code == "EUR")
    assert q_a.total_cost_egp == 50000.00
    assert q_b.total_cost_egp == 52250.00

    # 2. Verify Benchmarking and Ranking in EGP
    benchmark = FreightQuotationService.evaluate_and_rank_rfq_quotes(db, rfq_resp.rfq_id)
    assert benchmark.total_quotes_analyzed == 2
    assert benchmark.average_cost_egp == 51125.00
    assert benchmark.average_cost_usd == 1022.50  # 51125.00 / 50.0

    ranked = benchmark.all_ranked_quotes
    assert len(ranked) == 2

    # Rank 1 must be Quote A (cheaper in EGP: 50,000 vs 52,250)
    winner = ranked[0]
    assert winner.rank == 1
    assert winner.currency_code == "USD"
    assert winner.total_cost == 1000.00
    assert winner.total_cost_egp == 50000.00
    assert winner.cost_score == 50.0
    assert winner.reliability_score == 10.0
    assert winner.cost_saving_vs_average == 1125.00  # 51125 - 50000

    runner_up = ranked[1]
    assert runner_up.rank == 2
    assert runner_up.currency_code == "EUR"
    assert runner_up.total_cost == 950.00
    assert runner_up.total_cost_egp == 52250.00
    assert runner_up.cost_score == 0.0
    assert runner_up.reliability_score == 10.0
    assert runner_up.cost_saving_vs_average == -1125.00

    # Winner composite score higher than runner up
    assert winner.composite_score > runner_up.composite_score

    # Check advantages and recommendation text: no '$', print currency code
    assert "$" not in benchmark.executive_recommendation_ar
    assert "1,000.00 USD" in benchmark.executive_recommendation_ar
    assert "1,125.00 EGP" in benchmark.executive_recommendation_ar
    assert any("EGP" in adv and "$" not in adv for adv in winner.key_advantages)


def test_be01_t05_missing_fx_rate_raises_409(db):
    """
    Without EUR rate on CRD date -> raises HTTP 409 SETTLEMENT_FX_RATE_MISSING.
    """
    crd = date(2026, 10, 1)
    # Seed USD only, omit EUR
    _seed_rates(db, crd, usd_rate=50.0, eur_rate=None)

    sailing = crd + timedelta(days=3)
    arrival = sailing + timedelta(days=14)

    quotes = [
        FreightQuotationItemCreate(
            provider_id=1,
            provider_name="Ocean Express Logistics",
            currency_code="USD",
            ocean_freight_cost=1000.0,
            sailing_date=sailing,
            estimated_arrival_date=arrival,
        ),
        FreightQuotationItemCreate(
            provider_id=2,
            provider_name="EuroLine Cargo",
            currency_code="EUR",
            ocean_freight_cost=950.0,
            sailing_date=sailing,
            estimated_arrival_date=arrival,
        ),
    ]

    rfq_create = FreightRFQRequestCreate(
        title="Missing EUR rate RFQ",
        shipping_method="Ocean FCL",
        crd_date=crd,
        pol_name="Shanghai Port",
        pod_name="Alexandria Port",
        quotations=quotes,
    )

    with pytest.raises(HTTPException) as exc_info:
        FreightQuotationService.create_rfq(db, rfq_create)

    assert exc_info.value.status_code == 409
    detail = exc_info.value.detail
    assert isinstance(detail, dict)
    assert detail.get("code") == SETTLEMENT_FX_RATE_MISSING
    assert detail.get("currency") == "EUR"


def test_be01_t05_egp_currency_needs_no_fx_seed(db):
    """Quotes quoted directly in EGP work without seeding any exchange rate."""
    crd = date(2026, 10, 1)
    clear_currency_cache()

    sailing = crd + timedelta(days=3)
    arrival = sailing + timedelta(days=14)

    quotes = [
        FreightQuotationItemCreate(
            provider_id=1,
            provider_name="Local Transport 1",
            currency_code="EGP",
            ocean_freight_cost=30000.0,
            sailing_date=sailing,
            estimated_arrival_date=arrival,
        ),
        FreightQuotationItemCreate(
            provider_id=2,
            provider_name="Local Transport 2",
            currency_code="EGP",
            ocean_freight_cost=40000.0,
            sailing_date=sailing,
            estimated_arrival_date=arrival,
        ),
    ]

    rfq_create = FreightRFQRequestCreate(
        title="All EGP RFQ",
        shipping_method="Inland Trucking",
        crd_date=crd,
        pol_name="Ain Sokhna Port",
        pod_name="10th of Ramadan",
        quotations=quotes,
    )

    rfq_resp = FreightQuotationService.create_rfq(db, rfq_create)
    assert rfq_resp.lowest_freight_cost == 30000.00
    assert rfq_resp.average_freight_cost == 35000.00
    assert rfq_resp.quotations[0].total_cost_egp == 30000.00
    assert rfq_resp.quotations[1].total_cost_egp == 40000.00

    benchmark = FreightQuotationService.evaluate_and_rank_rfq_quotes(db, rfq_resp.rfq_id)
    assert benchmark.average_cost_egp == 35000.00
    # Without USD rate seeded, average_cost_usd is None
    assert benchmark.average_cost_usd is None
    assert benchmark.all_ranked_quotes[0].cost_score == 50.0
    assert benchmark.all_ranked_quotes[1].cost_score == 0.0
