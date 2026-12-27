"""
Phase 3 Stream 2 unit tests:
1. Approved COO review schemas & persistence (`eur1_revised_rules`, `origin_regime`).
2. Approved cargo insurance schemas, persistence & date-range validation
   (`open_policy_valid_from`, `open_policy_valid_to`, `policy_issue_date`).
3. Inspection review HTTP 422 gate (`INSPECTION_REQUEST_ID_REQUIRED`) and
   legacy `originating_request_code` display ("غير محدد").
"""
from datetime import date, timedelta

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import main  # noqa: F401
from database.database import Base
from modules.cargo_insurance.schemas import (
    CargoInsuranceCertificateCreate,
    CargoInsuranceCertificateResponse,
    CargoInsuranceCertificateUpdate,
)
from modules.cargo_insurance.service import CargoInsuranceService
from modules.currencies.model import Currency, ExchangeRate
from modules.import_documentation.certificate_review_service import (
    create_coo_review_service,
    create_inspection_review_service,
    update_coo_review_service,
)
from modules.import_documentation.model import InspectionCertificateReviewSession
from modules.import_documentation.schemas import (
    CertificateOfOriginReviewCreate,
    CertificateOfOriginReviewResponse,
    CertificateOfOriginReviewUpdate,
    InspectionCertificateReviewCreate,
    InspectionCertificateReviewResponse,
)
from modules.import_files.model import ImportFile
from modules.inspection_requests.model import InspectionRequest
from modules.external_service_providers.model import ExternalServiceProvider
from modules.suppliers.model import Supplier


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()

    usd = Currency(currency_code="USD", currency_name="US Dollar", currency_symbol="$", is_active=True)
    session.add(usd)
    session.flush()
    session.add(
        ExchangeRate(
            currency_id=usd.currency_id,
            effective_date=date.today(),
            commercial_rate=50.0,
            customs_rate=50.0,
            is_active=True,
        )
    )
    session.add(
        ExternalServiceProvider(
            provider_id=10,
            partner_code="PRV-P3-SGS",
            partner_name="SGS",
            partner_type="Inspection Agency",
            is_active=True,
        )
    )
    session.add(
        Supplier(
            supplier_id=1,
            supplier_code="SUP-P3-001",
            company_name="Euro Supplier GmbH",
            supplier_type="Manufacturer",
            registration_type="Factory",
            foreign_exporter_id="DE-12345",
            foreign_exporter_country="Germany",
            foreign_exporter_country_code="DE",
            address="Hamburg, Germany",
            is_active=True,
        )
    )
    session.add(
        ImportFile(
            import_file_id=1,
            import_file_code="IMP-P3-0001",
            supplier_id=1,
            supplier_name="Euro Supplier GmbH",
            company_name="Sorour Test Importer",
            pi_number="PI-P3-001",
            is_active=True,
        )
    )
    session.add(
        ImportFile(
            import_file_id=2,
            import_file_code="IMP-P3-0002",
            supplier_id=1,
            supplier_name="Euro Supplier GmbH",
            company_name="Sorour Test Importer",
            pi_number="PI-P3-002",
            is_active=True,
        )
    )
    session.commit()

    yield session
    session.close()
    engine.dispose()


# ---------------------------------------------------------------------------
# 1. COO Review Schemas & Persistence
# ---------------------------------------------------------------------------
def test_coo_review_persists_eur1_revised_rules_and_origin_regime(db_session):
    create_payload = CertificateOfOriginReviewCreate(
        import_file_id=1,
        certificate_type="EUR.1",
        certificate_number="EUR1-P3-001",
        is_draft=True,
        eur1_revised_rules=True,
        origin_regime="EU_PEM_REVISED",
    )
    created = create_coo_review_service(db_session, create_payload, user="p3_tester")
    assert created.eur1_revised_rules is True
    assert created.origin_regime == "EU_PEM_REVISED"

    resp = CertificateOfOriginReviewResponse.model_validate(created)
    assert resp.eur1_revised_rules is True
    assert resp.origin_regime == "EU_PEM_REVISED"

    # Update via update_coo_review_service (including explicit False)
    updated = update_coo_review_service(
        db_session,
        created.coo_review_id,
        CertificateOfOriginReviewUpdate(
            is_draft=True,
            eur1_revised_rules=False,
            origin_regime="GAFTA",
        ),
        user="p3_editor",
    )
    assert updated.eur1_revised_rules is False
    assert updated.origin_regime == "GAFTA"

    # Update existing draft via create_coo_review_service path (setting back to True / None)
    updated_via_create = create_coo_review_service(
        db_session,
        CertificateOfOriginReviewCreate(
            import_file_id=1,
            certificate_type="EUR.1",
            certificate_number="EUR1-P3-001",
            is_draft=True,
            eur1_revised_rules=True,
            origin_regime=None,
        ),
        user="p3_editor2",
    )
    assert updated_via_create.coo_review_id == created.coo_review_id
    assert updated_via_create.eur1_revised_rules is True
    assert updated_via_create.origin_regime is None


def test_coo_review_origin_regime_max_length_validation():
    with pytest.raises(ValidationError):
        CertificateOfOriginReviewCreate(
            import_file_id=1,
            origin_regime="X" * 61,
        )


# ---------------------------------------------------------------------------
# 2. Cargo Insurance Schemas, Persistence & Date Validation
# ---------------------------------------------------------------------------
def _base_insurance_create(**overrides) -> CargoInsuranceCertificateCreate:
    payload = dict(
        import_file_id=1,
        policy_type="OPEN_DECLARATION",
        insurance_company_name="Delta Insurance",
        insured_entity_name="Sorour Test Importer",
        port_of_loading="Hamburg",
        port_of_discharge="Alexandria",
        currency="USD",
        exchange_rate=50.0,
        invoice_value=10000.0,
        freight_cost=1000.0,
    )
    payload.update(overrides)
    return CargoInsuranceCertificateCreate(**payload)


def test_cargo_insurance_schemas_exclude_forbidden_actual_dates():
    for schema_cls in (
        CargoInsuranceCertificateCreate,
        CargoInsuranceCertificateUpdate,
        CargoInsuranceCertificateResponse,
    ):
        assert "actual_arrival_date" not in schema_cls.model_fields
        assert "actual_inspection_date" not in schema_cls.model_fields
        assert "open_policy_valid_from" in schema_cls.model_fields
        assert "open_policy_valid_to" in schema_cls.model_fields
        assert "policy_issue_date" in schema_cls.model_fields


def test_cargo_insurance_persists_policy_dates_and_validates_range(db_session):
    svc = CargoInsuranceService(db_session)
    d_issue = date(2026, 12, 1)
    d_from = date(2026, 1, 1)
    d_to = date(2026, 12, 31)

    cert = svc.create_certificate(
        _base_insurance_create(
            open_policy_valid_from=d_from,
            open_policy_valid_to=d_to,
            policy_issue_date=d_issue,
        ),
        current_user="p3_ins",
    )
    assert cert.open_policy_valid_from == d_from
    assert cert.open_policy_valid_to == d_to
    assert cert.policy_issue_date == d_issue

    resp = CargoInsuranceCertificateResponse.model_validate(cert)
    assert resp.open_policy_valid_from == d_from
    assert resp.open_policy_valid_to == d_to
    assert resp.policy_issue_date == d_issue

    # Partial update: invalid open_policy_valid_to before stored open_policy_valid_from -> 422
    with pytest.raises(HTTPException) as exc_upd_to:
        svc.update_certificate(
            cert.certificate_id,
            CargoInsuranceCertificateUpdate(open_policy_valid_to=date(2025, 12, 31)),
            current_user="p3_ins",
        )
    assert exc_upd_to.value.status_code == 422
    assert exc_upd_to.value.detail["code"] == "INVALID_OPEN_POLICY_DATE_RANGE"

    # Partial update: invalid open_policy_valid_from after stored open_policy_valid_to -> 422
    with pytest.raises(HTTPException) as exc_upd_from:
        svc.update_certificate(
            cert.certificate_id,
            CargoInsuranceCertificateUpdate(open_policy_valid_from=date(2027, 1, 1)),
            current_user="p3_ins",
        )
    assert exc_upd_from.value.status_code == 422
    assert exc_upd_from.value.detail["code"] == "INVALID_OPEN_POLICY_DATE_RANGE"

    # Equal dates are valid and update persists new issue date
    updated = svc.update_certificate(
        cert.certificate_id,
        CargoInsuranceCertificateUpdate(
            open_policy_valid_from=date(2026, 6, 15),
            open_policy_valid_to=date(2026, 6, 15),
            policy_issue_date=date(2026, 6, 10),
        ),
        current_user="p3_ins",
    )
    assert updated.open_policy_valid_from == date(2026, 6, 15)
    assert updated.open_policy_valid_to == date(2026, 6, 15)
    assert updated.policy_issue_date == date(2026, 6, 10)

    # Clearing nullable date fields works cleanly
    cleared = svc.update_certificate(
        cert.certificate_id,
        CargoInsuranceCertificateUpdate(
            open_policy_valid_from=None,
            open_policy_valid_to=None,
            policy_issue_date=None,
        ),
        current_user="p3_ins",
    )
    assert cleared.open_policy_valid_from is None
    assert cleared.open_policy_valid_to is None
    assert cleared.policy_issue_date is None


def test_cargo_insurance_create_rejects_inverted_open_policy_dates(db_session):
    svc = CargoInsuranceService(db_session)
    with pytest.raises(HTTPException) as exc:
        svc.create_certificate(
            _base_insurance_create(
                import_file_id=2,
                open_policy_valid_from=date(2026, 12, 31),
                open_policy_valid_to=date(2026, 1, 1),
            ),
            current_user="p3_ins",
        )
    assert exc.value.status_code == 422
    assert exc.value.detail["code"] == "INVALID_OPEN_POLICY_DATE_RANGE"


# ---------------------------------------------------------------------------
# 3. Inspection Review HTTP 422 Gate & Legacy "غير محدد"
# ---------------------------------------------------------------------------
def test_inspection_review_create_rejects_missing_request_id_with_422(db_session):
    payload = InspectionCertificateReviewCreate(
        import_file_id=1,
        inspection_type="COC (Certificate of Conformity)",
        inspection_agency="SGS",
        certificate_number="COC-NO-REQ-001",
        status="Correction Requested",
    )
    with pytest.raises(HTTPException) as exc:
        create_inspection_review_service(db_session, payload, user="p3_officer")
    assert exc.value.status_code == 422
    assert exc.value.detail["code"] == "INSPECTION_REQUEST_ID_REQUIRED"
    assert "inspection_request_id" in exc.value.detail["message"]

    # Cancelled or inactive InspectionRequest must NOT satisfy the gate
    db_session.add(
        InspectionRequest(
            request_code="REQ-CANCELLED-01",
            import_file_id=1,
            inspection_body_id=10,
            inspection_body_name="SGS",
            inspection_scope="ILAC_COC",
            status="Cancelled",
            is_active=True,
        )
    )
    db_session.add(
        InspectionRequest(
            request_code="REQ-INACTIVE-01",
            import_file_id=1,
            inspection_body_id=10,
            inspection_body_name="SGS",
            inspection_scope="ILAC_COC",
            status="Issued",
            is_active=False,
        )
    )
    db_session.commit()

    with pytest.raises(HTTPException) as exc2:
        create_inspection_review_service(db_session, payload, user="p3_officer")
    assert exc2.value.status_code == 422
    assert exc2.value.detail["code"] == "INSPECTION_REQUEST_ID_REQUIRED"


def test_inspection_review_create_succeeds_with_explicit_request_id(db_session):
    req = InspectionRequest(
        request_code="REQ-P3-ACTIVE-01",
        import_file_id=2,
        inspection_body_id=10,
        inspection_body_name="SGS",
        inspection_scope="ILAC_COC",
        status="Issued",
        is_active=True,
    )
    db_session.add(req)
    db_session.commit()

    saved = create_inspection_review_service(
        db_session,
        InspectionCertificateReviewCreate(
            import_file_id=2,
            inspection_request_id=req.request_id,
            inspection_type="COC (Certificate of Conformity)",
            inspection_agency="SGS",
            certificate_number="COC-P3-001",
            issue_date=date.today(),
            expiry_date=date.today() + timedelta(days=90),
            status="Correction Requested",
        ),
        user="p3_officer",
    )
    assert saved.inspection_request_id == req.request_id
    resp = InspectionCertificateReviewResponse.model_validate(saved)
    assert resp.originating_request_code == "REQ-P3-ACTIVE-01"


def test_legacy_inspection_review_displays_unspecified_request_code(db_session):
    legacy = InspectionCertificateReviewSession(
        inspection_review_code="INSP-LEGACY-0001",
        import_file_id=1,
        inspection_request_id=None,
        inspection_type="COC (Certificate of Conformity)",
        inspection_agency="SGS",
        certificate_number="COC-LEG-001",
        issue_date=date.today(),
        regulatory_authority="GOEIC",
        status="Verified",
        is_active=True,
    )
    db_session.add(legacy)
    db_session.commit()
    db_session.refresh(legacy)

    assert legacy.inspection_request_id is None
    resp = InspectionCertificateReviewResponse.model_validate(legacy)
    assert resp.originating_request_code == "غير محدد"
