"""
P0-FXSEED regression tests: MasterDataSyncService.sync_currencies must never
insert a hardcoded exchange rate for a currency that already has any prior
ExchangeRate row, and must never delete or alter existing rows.
"""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import database.models  # noqa: F401
from database.database import Base
from database.master_data_sync_service import MasterDataSyncService
from modules.currencies.model import Currency, ExchangeRate


@pytest.fixture
def isolated_db(tmp_path):
    db_file = tmp_path / "p0_fxseed.db"
    engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def _create_currency(session, code: str, name: str, symbol: str, is_base: bool = False) -> Currency:
    curr = Currency(
        currency_code=code,
        currency_name=name,
        currency_symbol=symbol,
        is_base_currency=is_base,
        decimal_places=2,
        is_active=True,
    )
    session.add(curr)
    session.commit()
    session.refresh(curr)
    return curr


def test_sync_currencies_skips_hardcoded_rate_when_prior_active_rate_exists(isolated_db):
    """USD with an earlier active rate (50.00/50.50) must NOT receive hardcoded 48.50/48.70 today."""
    yesterday = date.today() - timedelta(days=1)
    usd = _create_currency(isolated_db, "USD", "US Dollar", "$")
    prior = ExchangeRate(
        currency_id=usd.currency_id,
        customs_rate=Decimal("50.0000"),
        commercial_rate=Decimal("50.5000"),
        effective_date=yesterday,
        is_active=True,
        created_by="MANUAL_ENTRY",
    )
    isolated_db.add(prior)
    isolated_db.commit()
    prior_id = prior.rate_id

    svc = MasterDataSyncService(isolated_db)
    result = svc.sync_currencies()

    # 9 currencies newly added (USD already existed); 6 rates added (EUR, CNY, GBP, AED, SAR, EGP) — NOT USD.
    assert result == {"currencies_added": 9, "rates_added": 6}

    usd_rates = (
        isolated_db.query(ExchangeRate)
        .filter(ExchangeRate.currency_id == usd.currency_id)
        .order_by(ExchangeRate.effective_date.asc())
        .all()
    )
    assert len(usd_rates) == 1
    assert usd_rates[0].rate_id == prior_id
    assert usd_rates[0].effective_date == yesterday
    assert Decimal(str(usd_rates[0].customs_rate)) == Decimal("50.0000")
    assert Decimal(str(usd_rates[0].commercial_rate)) == Decimal("50.5000")
    assert usd_rates[0].is_active is True
    assert usd_rates[0].created_by == "MANUAL_ENTRY"


def test_sync_currencies_skips_hardcoded_rate_when_prior_inactive_rate_exists(isolated_db):
    """GBP with only an inactive prior rate must NOT have a hardcoded active rate resurrected."""
    yesterday = date.today() - timedelta(days=1)
    gbp = _create_currency(isolated_db, "GBP", "British Pound", "£")
    prior = ExchangeRate(
        currency_id=gbp.currency_id,
        customs_rate=Decimal("63.0000"),
        commercial_rate=Decimal("63.5000"),
        effective_date=yesterday,
        is_active=False,
        created_by="ADMIN_DEACTIVATED",
    )
    isolated_db.add(prior)
    isolated_db.commit()
    prior_id = prior.rate_id

    result = MasterDataSyncService(isolated_db).sync_currencies()

    assert result == {"currencies_added": 9, "rates_added": 6}

    gbp_rates = (
        isolated_db.query(ExchangeRate)
        .filter(ExchangeRate.currency_id == gbp.currency_id)
        .all()
    )
    assert len(gbp_rates) == 1
    assert gbp_rates[0].rate_id == prior_id
    assert gbp_rates[0].effective_date == yesterday
    assert gbp_rates[0].is_active is False
    assert Decimal(str(gbp_rates[0].customs_rate)) == Decimal("63.0000")


def test_sync_currencies_seeds_brand_new_db_and_is_idempotent_across_days(isolated_db):
    """Fresh DB gets all 10 currencies + 7 initial rates (incl. EGP 1.0/1.0); running on a later day adds 0 and deletes 0."""
    day1 = date(2026, 12, 1)
    day2 = date(2026, 12, 2)

    svc = MasterDataSyncService(isolated_db)
    with patch("database.master_data_sync_service.date") as mock_date:
        mock_date.today.return_value = day1
        first = svc.sync_currencies()

    assert first == {"currencies_added": 10, "rates_added": 7}
    assert isolated_db.query(Currency).count() == 10
    assert isolated_db.query(ExchangeRate).count() == 7

    egp = isolated_db.query(Currency).filter(Currency.currency_code == "EGP").one()
    egp_rate = isolated_db.query(ExchangeRate).filter(ExchangeRate.currency_id == egp.currency_id).one()
    assert Decimal(str(egp_rate.customs_rate)) == Decimal("1.0000")
    assert Decimal(str(egp_rate.commercial_rate)) == Decimal("1.0000")
    assert egp_rate.effective_date == day1

    original_ids = {r.rate_id for r in isolated_db.query(ExchangeRate).all()}

    # Repeated same-day sync
    with patch("database.master_data_sync_service.date") as mock_date:
        mock_date.today.return_value = day1
        same_day = svc.sync_currencies()
    assert same_day == {"currencies_added": 0, "rates_added": 0}
    assert {r.rate_id for r in isolated_db.query(ExchangeRate).all()} == original_ids

    # Next-day sync MUST NOT insert stale hardcoded rates for already-rated currencies (incl. EGP)
    with patch("database.master_data_sync_service.date") as mock_date:
        mock_date.today.return_value = day2
        next_day = svc.sync_currencies()
    assert next_day == {"currencies_added": 0, "rates_added": 0}
    assert {r.rate_id for r in isolated_db.query(ExchangeRate).all()} == original_ids


def test_sync_currencies_inserts_only_for_unrated_currency_and_preserves_future_rate(isolated_db):
    """A currency with a future-dated rate is untouched; a brand-new currency with zero rates gets seeded."""
    tomorrow = date.today() + timedelta(days=1)
    eur = _create_currency(isolated_db, "EUR", "Euro", "€")
    future = ExchangeRate(
        currency_id=eur.currency_id,
        customs_rate=Decimal("55.0000"),
        commercial_rate=Decimal("55.5000"),
        effective_date=tomorrow,
        is_active=True,
        created_by="SCHEDULED_RATE",
    )
    isolated_db.add(future)
    isolated_db.commit()

    result = MasterDataSyncService(isolated_db).sync_currencies()
    assert result == {"currencies_added": 9, "rates_added": 6}

    eur_rates = isolated_db.query(ExchangeRate).filter(ExchangeRate.currency_id == eur.currency_id).all()
    assert len(eur_rates) == 1
    assert eur_rates[0].effective_date == tomorrow
    assert Decimal(str(eur_rates[0].customs_rate)) == Decimal("55.0000")

    usd = isolated_db.query(Currency).filter(Currency.currency_code == "USD").one()
    usd_rates = isolated_db.query(ExchangeRate).filter(ExchangeRate.currency_id == usd.currency_id).all()
    assert len(usd_rates) == 1
    assert usd_rates[0].effective_date == date.today()
