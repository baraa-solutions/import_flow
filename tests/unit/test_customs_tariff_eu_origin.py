"""
Unit tests for:
1. EU origin expansion in get_agreements_by_hs_code (D4 §3 / Wave D3).
2. T43 temporal validity gaps:
   - Back-dated effective_from 422 guard in save_tariff_with_agreements_service.
   - Same-day agreement replacement closes effective_to = eff_date - 1 day instead of hard-deleting.
"""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import main  # noqa: F401 - register all SQLAlchemy models
from database.database import Base
from modules.customs_tariff.model import PreferentialAgreement
from modules.customs_tariff.repository import get_agreements_by_hs_code
from modules.customs_tariff.schemas import (
    CustomsTariffCreate,
    PreferentialAgreementCreate,
    TariffAgreementBulkSaveRequest,
)
from modules.customs_tariff.tariff_agreements_service import (
    save_tariff_with_agreements_service,
)


EU_27_CODES = (
    "AT, BE, BG, CY, CZ, DE, DK, EE, ES, FI, FR, GR, HR, HU, "
    "IE, IT, LT, LU, LV, MT, NL, PL, PT, RO, SE, SI, SK"
)


@pytest.fixture
def db_session():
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
        Base.metadata.drop_all(bind=engine)


def test_customs_tariff_lookup_supports_eu_origin(db_session):
    """Querying agreements with origin_country='EU' (any case) matches 27-member EU agreements and 'EU'."""
    eu_agreement = PreferentialAgreement(
        agreement_id=1,
        agreement_name="اتفاقية المشاركة المصرية الأوروبية (EU-Egypt Association Agreement)",
        hs_code="3925900000",
        preferential_duty_rate=Decimal("0.00"),
        origin_countries=EU_27_CODES,
        effective_from=date(2026, 1, 1),
    )
    eu_literal_agreement = PreferentialAgreement(
        agreement_id=2,
        agreement_name="EU-Egypt Literal Origin Agreement",
        hs_code="8471300000",
        preferential_duty_rate=Decimal("0.00"),
        origin_countries="EU",
        effective_from=date(2026, 1, 1),
    )
    db_session.add_all([eu_agreement, eu_literal_agreement])
    db_session.commit()

    # Query with origin_country="EU" and lowercase "eu"
    results_eu = get_agreements_by_hs_code(db_session, "3925900000", origin_country="EU")
    assert len(results_eu) == 1
    assert results_eu[0].agreement_id == 1

    results_eu_lower = get_agreements_by_hs_code(db_session, "3925900000", origin_country="eu")
    assert len(results_eu_lower) == 1
    assert results_eu_lower[0].agreement_id == 1

    # Query with member state "IT"
    results_it = get_agreements_by_hs_code(db_session, "3925900000", origin_country="IT")
    assert len(results_it) == 1
    assert results_it[0].agreement_id == 1

    # Query with non-EU country "CN" -> No match
    results_cn = get_agreements_by_hs_code(db_session, "3925900000", origin_country="CN")
    assert len(results_cn) == 0

    # Literal "EU" origin_countries matches both "EU" and member ISO-2 ("DE")
    literal_eu = get_agreements_by_hs_code(db_session, "8471300000", origin_country="EU")
    assert len(literal_eu) == 1
    assert literal_eu[0].agreement_id == 2

    literal_de = get_agreements_by_hs_code(db_session, "8471300000", origin_country="DE")
    assert len(literal_de) == 1
    assert literal_de[0].agreement_id == 2


def test_save_tariff_with_agreements_rejects_backdated_effective_from_422(db_session):
    """T43: save_tariff_with_agreements_service raises 422 if update_date < existing.effective_from."""
    hs = "3925.90.00.90"
    initial_date = date(2026, 6, 15)
    tariff_payload = CustomsTariffCreate(
        hs_code=hs,
        hs_description="Plastic builders ware",
        customs_duty_rate=Decimal("40.00"),
        vat_rate=Decimal("14.00"),
    )
    save_tariff_with_agreements_service(
        db_session,
        TariffAgreementBulkSaveRequest(
            tariff=tariff_payload,
            agreements=[],
            update_date=initial_date,
        ),
    )

    backdate = initial_date - timedelta(days=5)
    with pytest.raises(HTTPException) as exc_info:
        save_tariff_with_agreements_service(
            db_session,
            TariffAgreementBulkSaveRequest(
                tariff=tariff_payload,
                agreements=[],
                update_date=backdate,
            ),
        )
    assert exc_info.value.status_code == 422


def test_same_day_bulk_save_closes_agreements_instead_of_hard_deleting(db_session):
    """T43: Same-day bulk save closes earlier agreements (effective_to = eff_date - 1d) instead of deleting."""
    hs = "3925900090"
    eff_date = date(2026, 6, 15)
    tariff_payload = CustomsTariffCreate(
        hs_code=hs,
        hs_description="Plastic builders ware",
        customs_duty_rate=Decimal("40.00"),
        vat_rate=Decimal("14.00"),
    )
    ag1 = PreferentialAgreementCreate(
        hs_code=hs,
        agreement_name="اتفاقية تركيا",
        reduction_type="full_duty_exemption",
        reduction_percentage=Decimal("1.00"),
        preferential_duty_rate=Decimal("0.00"),
        publication_notice="ر6607",
        origin_countries="TR",
    )
    save_tariff_with_agreements_service(
        db_session,
        TariffAgreementBulkSaveRequest(
            tariff=tariff_payload,
            agreements=[ag1],
            update_date=eff_date,
        ),
    )

    ag2 = PreferentialAgreementCreate(
        hs_code=hs,
        agreement_name="اتفاقية تركيا المعدلة",
        reduction_type="percentage_of_duty",
        reduction_percentage=Decimal("0.50"),
        preferential_duty_rate=Decimal("20.00"),
        publication_notice="ر6617",
        origin_countries="TR",
    )
    save_tariff_with_agreements_service(
        db_session,
        TariffAgreementBulkSaveRequest(
            tariff=tariff_payload,
            agreements=[ag2],
            update_date=eff_date,
            version=1,
        ),
    )

    all_rows = (
        db_session.query(PreferentialAgreement)
        .filter(PreferentialAgreement.hs_code == hs)
        .order_by(PreferentialAgreement.agreement_id.asc())
        .all()
    )
    assert len(all_rows) == 2

    closed_row = next(r for r in all_rows if r.publication_notice == "ر6607")
    active_row = next(r for r in all_rows if r.publication_notice == "ر6617")
    assert closed_row.effective_to == eff_date - timedelta(days=1)
    assert active_row.effective_to is None

    active_on_date = get_agreements_by_hs_code(db_session, hs, origin_country="TR", on_date=eff_date)
    assert len(active_on_date) == 1
    assert active_on_date[0].publication_notice == "ر6617"
