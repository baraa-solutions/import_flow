"""TDD tests (Red -> Green) for registration_validity helper & all 4 compliance engines."""
from datetime import date, timedelta
import json
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import settings
from database.database import Base
from modules.compliance.schemas import PreAcidCheckRequest
from modules.compliance.service import pre_acid_compliance_check
from modules.customs_tariff.model import CustomsTariff
from modules.goeic.model import CompanyGoeicRegistration
from modules.goeic.schemas import GoeicRegistrationStatus, GoeicRegistrationType
from modules.goeic.service import compute_registration_status
from modules.import_companies.model import ImportCompany
from modules.integrations.goeic_client import GOEICIntegrationClient
from modules.integrations.schemas import GOEICComplianceCheckRequest
from modules.suppliers.model import Supplier
from modules.vendor_quality.schemas import InspectionGateEvaluateRequest
from modules.vendor_quality.service import VendorQualityService


REF_DATE = date(2026, 11, 24)


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = SessionLocal()
    try:
        t_d43_wl = CustomsTariff(
            hs_code="9403.10.00",
            hs_description="Metal office furniture",
            customs_category="Furniture",
            customs_duty_rate=40.0,
            vat_rate=14.0,
            requires_decree_43=True,
            subject_to_goeic_inspection=True,
            requires_inspection=True,
            regulatory_authority="GOEIC",
            is_active=True,
        )
        t_ac = CustomsTariff(
            hs_code="8415820010",
            hs_description="Air conditioning units",
            customs_category="Appliances",
            customs_duty_rate=60.0,
            vat_rate=14.0,
            requires_inspection=True,
            requires_decree_43=True,
            subject_to_goeic_inspection=True,
            regulatory_authority="GOEIC",
            prior_approval_note="يخضع لقرار 43 لسنة 2016",
            is_active=True,
        )
        session.add_all([t_d43_wl, t_ac])
        session.commit()
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


# =============================================================================
# 1.1 & 1.2 Shared Registration Validity Helper Tests
# =============================================================================


def test_settings_has_expiry_and_grace_constants():
    assert settings.EXPIRY_WARNING_DAYS == 30
    assert settings.DECREE43_GRACE_DAYS == 30


@pytest.mark.parametrize(
    "registered,expiry_delta,reg_type,expected_status,expected_valid,expected_code,expected_level",
    [
        (False, None, "DECREE_43", "NOT_REGISTERED", False, None, None),
        (False, 90, "DECREE_43", "NOT_REGISTERED", False, None, None),
        (True, None, "DECREE_43", "NO_EXPIRY_DATE", True, "REGISTRATION_EXPIRY_MISSING", "WARNING"),
        (True, None, "WHITE_LIST_770", "NO_EXPIRY_DATE", True, "REGISTRATION_EXPIRY_MISSING", "WARNING"),
        (True, 31, "DECREE_43", "VALID", True, None, None),
        (True, 30, "DECREE_43", "EXPIRING_SOON", True, "REGISTRATION_EXPIRING_SOON", "INFO"),
        (True, 0, "DECREE_43", "EXPIRING_SOON", True, "REGISTRATION_EXPIRING_SOON", "INFO"),
        (True, -1, "DECREE_43", "GRACE", True, "REGISTRATION_IN_GRACE", "WARNING"),
        (True, -30, "DECREE_43", "GRACE", True, "REGISTRATION_IN_GRACE", "WARNING"),
        (True, -31, "DECREE_43", "EXPIRED", False, "REGISTRATION_EXPIRED", "ERROR"),
        (True, 45, "WHITE_LIST_770", "VALID", True, None, None),
        (True, 30, "WHITE_LIST_770", "EXPIRING_SOON", True, "REGISTRATION_EXPIRING_SOON", "INFO"),
        (True, -1, "WHITE_LIST_770", "EXPIRED", False, "REGISTRATION_EXPIRED", "ERROR"),
    ],
)
def test_registration_validity_matrix(
    registered, expiry_delta, reg_type, expected_status, expected_valid, expected_code, expected_level
):
    from modules.common.registration_validity import evaluate_registration_validity

    exp = (REF_DATE + timedelta(days=expiry_delta)) if expiry_delta is not None else None
    res = evaluate_registration_validity(
        registered=registered,
        expiry_date=exp,
        reference_date=REF_DATE,
        registration_type=reg_type,
    )
    assert res.status == expected_status
    assert res.is_valid is expected_valid
    assert res.alert_code == expected_code
    assert res.alert_level == expected_level


def test_registration_validity_respects_dynamic_settings(monkeypatch):
    from modules.common.registration_validity import evaluate_registration_validity

    monkeypatch.setattr(settings, "EXPIRY_WARNING_DAYS", 15)
    monkeypatch.setattr(settings, "DECREE43_GRACE_DAYS", 10)

    assert evaluate_registration_validity(True, REF_DATE + timedelta(days=20), REF_DATE, "DECREE_43").status == "VALID"
    assert evaluate_registration_validity(True, REF_DATE + timedelta(days=15), REF_DATE, "DECREE_43").status == "EXPIRING_SOON"
    assert evaluate_registration_validity(True, REF_DATE - timedelta(days=10), REF_DATE, "DECREE_43").status == "GRACE"
    assert evaluate_registration_validity(True, REF_DATE - timedelta(days=11), REF_DATE, "DECREE_43").status == "EXPIRED"


# =============================================================================
# 1.3 & 1.4 Engine 1: pre_acid_compliance_check
# =============================================================================


def _make_company(
    db,
    *,
    d43_reg=False,
    d43_exp=None,
    wl_reg=False,
    wl_exp=None,
):
    c = ImportCompany(
        importer_name="Sorour Test Co",
        address="Cairo",
        country="Egypt",
        importer_id="IMP-TEST-01",
        importer_id_expiry=REF_DATE + timedelta(days=365),
        vat_id="VAT-TEST-01",
        vat_id_expiry=REF_DATE + timedelta(days=365),
        registration_number="CR-TEST-01",
        registration_expiry=REF_DATE + timedelta(days=365),
        registered_decree_43=d43_reg,
        decree_43_expiry=d43_exp,
        white_list_registered=wl_reg,
        white_list_expiry=wl_exp,
    )
    db.add(c)
    db.commit()
    db.refresh(c)
    return c


@pytest.mark.parametrize(
    "state,d43_exp,exp_covered,exp_can_acid,exp_status,exp_code",
    [
        ("valid", REF_DATE + timedelta(days=60), True, True, "COMPLIANT", None),
        ("expiring_soon", REF_DATE + timedelta(days=10), True, True, "COMPLIANT", "REGISTRATION_EXPIRING_SOON"),
        ("grace", REF_DATE - timedelta(days=10), True, True, "WARNING", "REGISTRATION_IN_GRACE"),
        ("no_expiry", None, True, True, "WARNING", "REGISTRATION_EXPIRY_MISSING"),
        ("expired", REF_DATE - timedelta(days=40), False, False, "BLOCKED", "REGISTRATION_EXPIRED"),
    ],
)
def test_pre_acid_decree_43_states(db_session, state, d43_exp, exp_covered, exp_can_acid, exp_status, exp_code):
    comp = _make_company(db_session, d43_reg=True, d43_exp=d43_exp, wl_reg=False)
    req = PreAcidCheckRequest(
        company_id=comp.company_id,
        hs_codes=["9403.10.00"],
        country_of_origin="Germany",
        manufacturer_name="Steelcase KG",
        import_purpose="COMMERCIAL",
    )
    res = pre_acid_compliance_check(db_session, req, reference_date=REF_DATE)
    assert res.decree_43_covered is exp_covered
    assert res.can_issue_acid is exp_can_acid
    assert res.overall_status == exp_status
    if exp_code:
        assert any(a.code == exp_code for a in res.alerts)


@pytest.mark.parametrize(
    "state,wl_exp,exp_wl,exp_code",
    [
        ("valid", REF_DATE + timedelta(days=60), True, None),
        ("expiring_soon", REF_DATE + timedelta(days=15), True, "REGISTRATION_EXPIRING_SOON"),
        ("no_expiry", None, True, "REGISTRATION_EXPIRY_MISSING"),
        ("expired_1d_no_grace", REF_DATE - timedelta(days=1), False, "REGISTRATION_EXPIRED"),
    ],
)
def test_pre_acid_white_list_states(db_session, state, wl_exp, exp_wl, exp_code):
    comp = _make_company(
        db_session,
        d43_reg=True,
        d43_exp=REF_DATE + timedelta(days=90),
        wl_reg=True,
        wl_exp=wl_exp,
    )
    req = PreAcidCheckRequest(
        company_id=comp.company_id,
        hs_codes=["9403.10.00"],
        country_of_origin="Germany",
        manufacturer_name="Steelcase KG",
        import_purpose="COMMERCIAL",
    )
    res = pre_acid_compliance_check(db_session, req, reference_date=REF_DATE)
    assert res.white_list_benefited is exp_wl
    if exp_code:
        assert any(a.code == exp_code for a in res.alerts)


def test_phase0_case_a_expired_columns_override_legacy_active_table(db_session):
    """Phase 0 Case A replay: expired columns MUST block & deny White List even if table says ACTIVE."""
    comp = _make_company(
        db_session,
        d43_reg=True,
        d43_exp=date(2020, 1, 1),
        wl_reg=True,
        wl_exp=date(2020, 1, 1),
    )
    db_session.add_all([
        CompanyGoeicRegistration(
            company_id=comp.company_id,
            registration_type="DECREE_43",
            status="ACTIVE",
            approved_factories_and_origins=json.dumps([{"factory": "Steelcase KG", "country": "Germany"}]),
            approved_hs_codes=json.dumps(["9403"]),
            is_active=True,
        ),
        CompanyGoeicRegistration(
            company_id=comp.company_id,
            registration_type="WHITE_LIST_770",
            status="ACTIVE",
            is_active=True,
        ),
    ])
    db_session.commit()

    req = PreAcidCheckRequest(
        company_id=comp.company_id,
        hs_codes=["9403.10.00"],
        country_of_origin="Germany",
        manufacturer_name="Steelcase KG",
        import_purpose="COMMERCIAL",
    )
    res = pre_acid_compliance_check(db_session, req, reference_date=REF_DATE)
    assert res.overall_status == "BLOCKED"
    assert res.can_issue_acid is False
    assert res.decree_43_covered is False
    assert res.white_list_benefited is False
    codes = {a.code for a in res.alerts}
    assert "REGISTRATION_EXPIRED" in codes
    assert "REGISTRATION_SOURCE_CONFLICT" in codes


# =============================================================================
# 1.3 & 1.4 Engine 2: GOEICIntegrationClient.check_compliance
# =============================================================================


def _make_supplier(db, *, code="SUP-H-1", foreign_id="EXP-H-1", d43_reg=False, d43_exp=None, wl_reg=False, wl_exp=None):
    sup = Supplier(
        supplier_code=code,
        company_name="Hardening Exporter",
        supplier_type="Manufacturer",
        registration_type="Factory",
        foreign_exporter_id=foreign_id,
        foreign_exporter_country="Germany",
        foreign_exporter_country_code="DE",
        address="Munich",
        registered_decree_43=d43_reg,
        decree_43_expiry=d43_exp,
        white_list_registered=wl_reg,
        white_list_expiry=wl_exp,
        has_iso=True,
    )
    db.add(sup)
    db.commit()
    db.refresh(sup)
    return sup


@pytest.mark.parametrize(
    "d43_exp,exp_reg,exp_verdict,exp_code",
    [
        (REF_DATE + timedelta(days=90), True, "CLEARED_FOR_IMPORT", None),
        (REF_DATE + timedelta(days=10), True, "CLEARED_FOR_IMPORT", "REGISTRATION_EXPIRING_SOON"),
        (REF_DATE - timedelta(days=10), True, "CLEARED_FOR_IMPORT", "REGISTRATION_IN_GRACE"),
        (None, True, "CLEARED_FOR_IMPORT", "REGISTRATION_EXPIRY_MISSING"),
        (REF_DATE - timedelta(days=45), False, "BLOCKED_DECREE_43_VIOLATION", "REGISTRATION_EXPIRED"),
    ],
)
def test_goeic_client_decree_43_states(db_session, d43_exp, exp_reg, exp_verdict, exp_code):
    sup = _make_supplier(db_session, code=f"SUP-D-{d43_exp}", foreign_id=f"GOEIC-{d43_exp}", d43_reg=True, d43_exp=d43_exp)
    client = GOEICIntegrationClient(mode="MOCK")
    res = client.check_compliance(
        db_session,
        GOEICComplianceCheckRequest(
            supplier_id=sup.supplier_id,
            hs_code="8415820010",
            has_coi_certificate=True,
            coi_agency="SGS",
            coi_number="SGS-1",
        ),
        reference_date=REF_DATE,
    )
    assert res.is_factory_registered is exp_reg
    assert res.overall_compliance_verdict == exp_verdict
    if exp_code:
        assert any(a["code"] == exp_code for a in res.alerts)


@pytest.mark.parametrize(
    "wl_exp,exp_psi,exp_code",
    [
        (REF_DATE + timedelta(days=60), False, None),
        (REF_DATE + timedelta(days=10), False, "REGISTRATION_EXPIRING_SOON"),
        (None, False, "REGISTRATION_EXPIRY_MISSING"),
        (REF_DATE - timedelta(days=1), True, "REGISTRATION_EXPIRED"),
    ],
)
def test_goeic_client_white_list_states(db_session, wl_exp, exp_psi, exp_code):
    sup = _make_supplier(
        db_session,
        code=f"SUP-W-{wl_exp}",
        foreign_id=f"EXP-W-{wl_exp}",
        d43_reg=True,
        d43_exp=REF_DATE + timedelta(days=90),
        wl_reg=True,
        wl_exp=wl_exp,
    )
    client = GOEICIntegrationClient(mode="MOCK")
    res = client.check_compliance(
        db_session,
        GOEICComplianceCheckRequest(supplier_id=sup.supplier_id, hs_code="8415820010"),
        reference_date=REF_DATE,
    )
    assert res.requires_preshipment_inspection is exp_psi
    if exp_code:
        assert any(a["code"] == exp_code for a in res.alerts)


# =============================================================================
# 1.3 & 1.4 Engine 3: evaluate_inspection_gate
# =============================================================================


@pytest.mark.parametrize(
    "d43_exp,wl_exp,exp_d43,exp_wl,exp_decision,exp_code",
    [
        (REF_DATE + timedelta(days=90), REF_DATE + timedelta(days=90), True, True, "EXEMPT_WHITE_LIST", None),
        (REF_DATE + timedelta(days=10), REF_DATE + timedelta(days=10), True, True, "EXEMPT_WHITE_LIST", "REGISTRATION_EXPIRING_SOON"),
        (REF_DATE - timedelta(days=15), None, True, False, "MANDATORY_PSI", "REGISTRATION_IN_GRACE"),
        (None, None, True, True, "EXEMPT_WHITE_LIST", "REGISTRATION_EXPIRY_MISSING"),
        (REF_DATE - timedelta(days=40), REF_DATE - timedelta(days=1), False, False, "MANDATORY_PSI", "REGISTRATION_EXPIRED"),
        (REF_DATE + timedelta(days=90), REF_DATE - timedelta(days=1), True, False, "MANDATORY_PSI", "REGISTRATION_EXPIRED"),
    ],
)
def test_inspection_gate_expiry_states(db_session, d43_exp, wl_exp, exp_d43, exp_wl, exp_decision, exp_code):
    wl_flag = wl_exp is not None or d43_exp is None
    sup = _make_supplier(
        db_session,
        code=f"SUP-IG-{d43_exp}-{wl_exp}",
        foreign_id=f"EXP-IG-{d43_exp}-{wl_exp}",
        d43_reg=True,
        d43_exp=d43_exp,
        wl_reg=wl_flag,
        wl_exp=wl_exp,
    )
    svc = VendorQualityService(db_session)
    res = svc.evaluate_inspection_gate(
        InspectionGateEvaluateRequest(vendor_id=sup.supplier_id, hs_code="9403.10.00"),
        reference_date=REF_DATE,
    )
    assert res.is_decree_43 is exp_d43
    assert res.is_white_list is exp_wl
    assert res.decision == exp_decision
    if exp_code:
        assert any(a["code"] == exp_code for a in res.alerts)


def test_phase0_case_e_inspection_gate_expired_denies_exemption(db_session):
    """Phase 0 Case E replay: expired supplier certificates MUST NOT grant EXEMPT_WHITE_LIST."""
    sup = _make_supplier(
        db_session,
        code="SUP-CASE-E",
        foreign_id="EXP-CASE-E",
        d43_reg=True,
        d43_exp=date(2020, 1, 1),
        wl_reg=True,
        wl_exp=date(2020, 1, 1),
    )
    svc = VendorQualityService(db_session)
    res = svc.evaluate_inspection_gate(
        InspectionGateEvaluateRequest(vendor_id=sup.supplier_id, hs_code="9403.10.00"),
        reference_date=REF_DATE,
    )
    assert res.decision == "MANDATORY_PSI"
    assert res.is_decree_43 is False
    assert res.is_white_list is False
    assert any(a["code"] == "REGISTRATION_EXPIRED" for a in res.alerts)


# =============================================================================
# 1.3 & 1.4 Engine 4: compute_registration_status
# =============================================================================


@pytest.mark.parametrize(
    "reg_type,reg_flag,exp_delta,expected_status,expected_validity,expected_alert",
    [
        (GoeicRegistrationType.DECREE_43, True, 60, GoeicRegistrationStatus.ACTIVE, "VALID", None),
        (GoeicRegistrationType.DECREE_43, True, 15, GoeicRegistrationStatus.ACTIVE, "EXPIRING_SOON", "REGISTRATION_EXPIRING_SOON"),
        (GoeicRegistrationType.DECREE_43, True, -15, GoeicRegistrationStatus.GRACE_PERIOD, "GRACE", "REGISTRATION_IN_GRACE"),
        (GoeicRegistrationType.DECREE_43, True, -31, GoeicRegistrationStatus.SUSPENDED_EXPIRED, "EXPIRED", "REGISTRATION_EXPIRED"),
        (GoeicRegistrationType.DECREE_43, True, None, GoeicRegistrationStatus.ACTIVE, "NO_EXPIRY_DATE", "REGISTRATION_EXPIRY_MISSING"),
        (GoeicRegistrationType.DECREE_43, False, None, GoeicRegistrationStatus.NOT_REQUIRED, "NOT_REGISTERED", None),
        (GoeicRegistrationType.WHITE_LIST_770, True, 45, GoeicRegistrationStatus.ACTIVE, "VALID", None),
        (GoeicRegistrationType.WHITE_LIST_770, True, 20, GoeicRegistrationStatus.ACTIVE, "EXPIRING_SOON", "REGISTRATION_EXPIRING_SOON"),
        (GoeicRegistrationType.WHITE_LIST_770, True, -1, GoeicRegistrationStatus.SUSPENDED_EXPIRED, "EXPIRED", "REGISTRATION_EXPIRED"),
        (GoeicRegistrationType.WHITE_LIST_770, True, None, GoeicRegistrationStatus.ACTIVE, "NO_EXPIRY_DATE", "REGISTRATION_EXPIRY_MISSING"),
    ],
)
def test_compute_registration_status_states(
    db_session, reg_type, reg_flag, exp_delta, expected_status, expected_validity, expected_alert
):
    exp_date = (REF_DATE + timedelta(days=exp_delta)) if exp_delta is not None else None
    comp = _make_company(
        db_session,
        d43_reg=reg_flag if reg_type == GoeicRegistrationType.DECREE_43 else False,
        d43_exp=exp_date if reg_type == GoeicRegistrationType.DECREE_43 else None,
        wl_reg=reg_flag if reg_type == GoeicRegistrationType.WHITE_LIST_770 else False,
        wl_exp=exp_date if reg_type == GoeicRegistrationType.WHITE_LIST_770 else None,
    )
    res = compute_registration_status(db_session, comp.company_id, reg_type, reference_date=REF_DATE)
    assert res["computed_status"] == expected_status
    assert res["validity_status"] == expected_validity
    assert res["alert_code"] == expected_alert
