"""
Hermetic MD-09 unit tests for master data seeding (currencies, exchange rates, tariffs)
and reference port catalog integrity (MAJOR_PORTS_AIRPORTS_BORDERS).

Runs strictly against an isolated in-memory SQLite database — never touches sorour_logistics.db
and contains zero skip conditions.
"""
from __future__ import annotations

from collections import Counter

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import database.models  # noqa: F401
from database.database import Base
from database.master_data_sync_service import MasterDataSyncService
from modules.currencies.model import Currency, ExchangeRate
from modules.customs_tariff.model import CustomsTariff, FeeCode, PreferentialAgreement
from populate_all_world_transport_locations import MAJOR_PORTS_AIRPORTS_BORDERS


@pytest.fixture
def isolated_db():
    engine = create_engine(
        "sqlite:///:memory:",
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


def test_sync_currencies_seeds_expected_baseline_and_is_idempotent(isolated_db):
    """MasterDataSyncService.sync_currencies seeds 10 currencies and 7 rates and is idempotent."""
    svc = MasterDataSyncService(isolated_db)

    first = svc.sync_currencies()
    assert first == {"currencies_added": 10, "rates_added": 7}

    currencies = isolated_db.query(Currency).filter(Currency.is_active == True).all()  # noqa: E712
    assert len(currencies) == 10
    curr_map = {c.currency_code: c for c in currencies}

    expected_currencies = {"EGP", "USD", "EUR", "CNY", "GBP", "AED", "SAR", "JPY", "TRY", "INR"}
    assert set(curr_map.keys()) == expected_currencies
    assert curr_map["EGP"].is_base_currency is True

    expected_rated_codes = ("EGP", "USD", "EUR", "CNY", "GBP", "AED", "SAR")
    for code in expected_rated_codes:
        latest_rate = (
            isolated_db.query(ExchangeRate)
            .filter(
                ExchangeRate.currency_id == curr_map[code].currency_id,
                ExchangeRate.is_active == True,  # noqa: E712
            )
            .order_by(ExchangeRate.effective_date.desc())
            .first()
        )
        assert latest_rate is not None, f"Missing active rate for {code}"
        assert float(latest_rate.commercial_rate) > 0.0
        assert float(latest_rate.customs_rate) > 0.0
        if code == "EGP":
            assert float(latest_rate.commercial_rate) == 1.0
            assert float(latest_rate.customs_rate) == 1.0

    # Second invocation must be strictly idempotent
    second = svc.sync_currencies()
    assert second == {"currencies_added": 0, "rates_added": 0}
    assert isolated_db.query(Currency).count() == 10
    assert isolated_db.query(ExchangeRate).count() == 7


def test_sync_customs_tariff_and_fees_seeds_baseline_and_is_idempotent(isolated_db):
    """MasterDataSyncService.sync_customs_tariff_and_fees seeds 10 tariffs, 4 fees, 4 agreements idempotently."""
    svc = MasterDataSyncService(isolated_db)

    first = svc.sync_customs_tariff_and_fees()
    assert first == {"tariffs_added": 10, "fees_added": 4, "agreements_added": 4}

    tariffs = isolated_db.query(CustomsTariff).filter(CustomsTariff.is_active == True).all()  # noqa: E712
    assert len(tariffs) == 10
    tariff_map = {t.hs_code: t for t in tariffs}
    assert "8471.30.00" in tariff_map
    assert "8517.13.00" in tariff_map

    for t in tariffs:
        assert 0.0 <= float(t.customs_duty_rate) <= 3000.0
        assert 0.0 <= float(t.vat_rate) <= 100.0

    # Second invocation must be strictly idempotent
    second = svc.sync_customs_tariff_and_fees()
    assert second == {"tariffs_added": 0, "fees_added": 0, "agreements_added": 0}
    assert isolated_db.query(CustomsTariff).count() == 10
    assert isolated_db.query(FeeCode).count() == 4
    assert isolated_db.query(PreferentialAgreement).count() == 4


def test_major_ports_airports_borders_has_unique_locodes_and_expected_hubs():
    """MAJOR_PORTS_AIRPORTS_BORDERS has zero duplicate un_locode and covers agreed Egyptian & global hubs."""
    assert len(MAJOR_PORTS_AIRPORTS_BORDERS) >= 100

    locodes = [row[0] for row in MAJOR_PORTS_AIRPORTS_BORDERS]
    duplicates = {code: count for code, count in Counter(locodes).items() if count > 1}
    assert duplicates == {}, f"Duplicate UN/LOCODE entries detected: {duplicates}"

    by_code = {row[0]: {"name": row[1], "type": row[2], "country": row[3], "city": row[4]} for row in MAJOR_PORTS_AIRPORTS_BORDERS}

    # Egyptian sea ports (actual codes in MAJOR_PORTS_AIRPORTS_BORDERS)
    for code in ("EGALY", "EGSOK", "EGDAM", "EGPSD", "EGEDK"):
        assert code in by_code, f"Missing Egyptian Sea Port {code}"
        assert by_code[code]["country"] == "Egypt"
        assert by_code[code]["type"] == "Sea Port"

    # Egyptian airport & dry port (actual codes in MAJOR_PORTS_AIRPORTS_BORDERS)
    assert "EGCAI" in by_code
    assert by_code["EGCAI"]["country"] == "Egypt"
    assert by_code["EGCAI"]["type"] == "Airport"

    assert "EGOCT" in by_code
    assert by_code["EGOCT"]["country"] == "Egypt"
    assert by_code["EGOCT"]["type"] == "Dry Port"

    # Key international departure ports (actual codes in MAJOR_PORTS_AIRPORTS_BORDERS)
    for code in ("CNSHA", "CNNGB", "CNQDG", "DEHAM", "ITGOA", "AEJEA"):
        assert code in by_code, f"Missing International Departure Port {code}"
        assert by_code[code]["type"] == "Sea Port"
