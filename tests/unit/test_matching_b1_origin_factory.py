"""TDD tests for B1: strict normalized (factory, country) pair matching."""
from datetime import date, timedelta
import json
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database.database import Base
from modules.compliance.schemas import PreAcidCheckRequest
from modules.compliance.service import _match_origin_and_factory, pre_acid_compliance_check
from modules.customs_tariff.model import CustomsTariff
from modules.goeic.model import CompanyGoeicRegistration
from modules.import_companies.model import ImportCompany


REF_DATE = date(2026, 11, 24)


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = SessionLocal()
    try:
        db.add(
            CustomsTariff(
                hs_code="9403.10.00",
                hs_description="Metal furniture",
                customs_category="Furniture",
                customs_duty_rate=40.0,
                vat_rate=14.0,
                requires_decree_43=True,
                subject_to_goeic_inspection=True,
                requires_inspection=True,
                regulatory_authority="GOEIC",
                is_active=True,
            )
        )
        comp = ImportCompany(
            importer_name="B1 Test Company",
            address="Cairo",
            country="Egypt",
            importer_id="IMP-B1-01",
            importer_id_expiry=REF_DATE + timedelta(days=365),
            vat_id="VAT-B1-01",
            vat_id_expiry=REF_DATE + timedelta(days=365),
            registration_number="CR-B1-01",
            registration_expiry=REF_DATE + timedelta(days=365),
            registered_decree_43=True,
            decree_43_expiry=REF_DATE + timedelta(days=180),
        )
        db.add(comp)
        db.commit()
        db.refresh(comp)
        yield db, comp
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)


def test_b1_unit_pair_and_normalization():
    approved = [{"factory": "Steelcase KG", "country": "Germany"}]
    assert _match_origin_and_factory(approved, "Germany", "Steelcase KG") is True
    assert _match_origin_and_factory(approved, "Germany", "Other Factory Ltd") is False
    assert _match_origin_and_factory(approved, "Spain", "Steelcase KG") is False
    assert _match_origin_and_factory(approved, "Germany", "Steelcase GmbH") is True
    assert _match_origin_and_factory(approved, "Germany", "Steelcase Gmbh") is True
    assert _match_origin_and_factory(approved, "Italy", "Unknown Co") is False
    # Misleading substring must NEVER match
    assert _match_origin_and_factory(approved, "Germany", "Steel") is False
    assert _match_origin_and_factory([{"factory": "Oman Co", "country": "Oman"}], "Romania", "Oman Co") is False
    # Missing factory in request cannot verify pair against factory-listed entry
    assert _match_origin_and_factory(approved, "Germany", None) is False
    assert _match_origin_and_factory(approved, "Germany", "") is False


def test_b1_legal_suffix_variants():
    approved = [
        {"factory": "Steelcase S.A.", "country": "Spain"},
        {"factory": "Brembo S.p.A.", "country": "Italy"},
        {"factory": "Global Co., Ltd.", "country": "China"},
        {"factory": "French Holding SAS", "country": "France"},
    ]
    assert _match_origin_and_factory(approved, "Spain", "Steelcase SA") is True
    assert _match_origin_and_factory(approved, "Italy", "Brembo SPA") is True
    assert _match_origin_and_factory(approved, "CN", "Global Inc") is True
    assert _match_origin_and_factory(approved, "France", "French Holding") is True


def test_b1_pre_acid_blocking_and_warnings(db_session):
    db, comp = db_session
    db.add(
        CompanyGoeicRegistration(
            company_id=comp.company_id,
            registration_type="DECREE_43",
            status="ACTIVE",
            approved_factories_and_origins=json.dumps([
                {"factory": "Steelcase KG", "country": "Germany"},
            ]),
            approved_hs_codes=json.dumps(["9403"]),
            is_active=True,
        )
    )
    db.commit()

    # 1. Valid pair -> COMPLIANT
    ok = pre_acid_compliance_check(
        db,
        PreAcidCheckRequest(
            company_id=comp.company_id,
            hs_codes=["9403.10.00"],
            country_of_origin="Germany",
            manufacturer_name="Steelcase GmbH",
        ),
        reference_date=REF_DATE,
    )
    assert ok.overall_status == "COMPLIANT"
    assert ok.can_issue_acid is True

    # 2. Unlisted factory in listed country -> BLOCKED ORIGIN_MISMATCH
    bad_factory = pre_acid_compliance_check(
        db,
        PreAcidCheckRequest(
            company_id=comp.company_id,
            hs_codes=["9403.10.00"],
            country_of_origin="Germany",
            manufacturer_name="Random Unapproved Factory",
        ),
        reference_date=REF_DATE,
    )
    assert bad_factory.overall_status == "BLOCKED"
    assert bad_factory.can_issue_acid is False
    assert any(a.code == "ORIGIN_MISMATCH" for a in bad_factory.alerts)

    # 3. Missing manufacturer in request -> non-blocking WARNING FACTORY_NOT_SPECIFIED
    no_mfg = pre_acid_compliance_check(
        db,
        PreAcidCheckRequest(
            company_id=comp.company_id,
            hs_codes=["9403.10.00"],
            country_of_origin="Germany",
            manufacturer_name=None,
        ),
        reference_date=REF_DATE,
    )
    assert no_mfg.overall_status == "WARNING"
    assert no_mfg.can_issue_acid is True
    assert any(a.code == "FACTORY_NOT_SPECIFIED" and a.level == "WARNING" for a in no_mfg.alerts)


def test_b1_country_only_entry_legacy_behavior_with_warning(db_session):
    db, comp = db_session
    db.add(
        CompanyGoeicRegistration(
            company_id=comp.company_id,
            registration_type="DECREE_43",
            status="ACTIVE",
            approved_factories_and_origins=json.dumps([{"country": "China"}]),
            approved_hs_codes=json.dumps(["9403"]),
            is_active=True,
        )
    )
    db.commit()

    res = pre_acid_compliance_check(
        db,
        PreAcidCheckRequest(
            company_id=comp.company_id,
            hs_codes=["9403.10.00"],
            country_of_origin="China",
            manufacturer_name="Some China Factory",
        ),
        reference_date=REF_DATE,
    )
    assert res.can_issue_acid is True
    assert res.decree_43_covered is True
    assert any(a.level == "WARNING" for a in res.alerts)
