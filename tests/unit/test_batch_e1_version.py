"""Batch E1 — Optimistic-locking `version` / `row_version` column & CAS HTTP 409 regression suite.

Covers all 27 Batch E1 tables across 17 model files:
1.  customs_tariff: customs_tariffs, fee_codes, preferential_agreements, trade_remedy_measures
2.  incoterms: incoterms (row_version; keeps String `version`), cost_items, incoterm_responsibilities
3.  document_validity: document_validity_rules (inline CHECK), gafta_member_countries (inline CHECK)
4.  goeic: company_goeic_registrations, company_registration_steps
5.  certifications: certificate_records, company_certifications
6.  customs_consultation: clearance_expense_types, customs_consultation_sessions
7.  customs_clearance_quotations: customs_clearance_quotations, customs_clearance_rfqs
8.  customs_regimes: customs_special_regimes
9.  customs_abandonment: customs_abandonment_radars
10. custody_release: custody_release_dossiers
11. docs_customs_approval: discrepancy_rectification_tickets
12. import_requirements: import_requirement_assessments
13. inspection_appeals: inspection_appeals
14. inspection_requests: inspection_requests
15. regulatory_matrix: hs_code_regulatory_requirements
16. reexport_protocol: reexport_dossiers
17. trade_agreements: preferential_origin_verifications
"""
from __future__ import annotations

import os
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Generator

import pytest
import sqlalchemy as sa
from fastapi import HTTPException
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

import database.models  # noqa: F401
from database.database import Base
from modules.certifications.model import CertificateRecord, CompanyCertifications
from modules.certifications.schemas import (
    CertificateRecordCreate,
    CertificateRecordUpdate,
    CompanyCertificationsCreate,
    CompanyCertificationsUpdate,
)
from modules.certifications.service import (
    create_certificate_record_service,
    delete_certificate_record_service,
    update_certificate_record_service,
    upsert_certifications_service,
)
from modules.custody_release.model import CustodyReleaseDossier
from modules.custody_release.schemas import (
    CustodyReleaseDossierCreate,
    CustodyReleaseDossierUpdate,
    CustodyWarehouseFreezeSubmit,
)
from modules.custody_release.service import CustodyReleaseService
from modules.customs_abandonment.model import CustomsAbandonmentRadar
from modules.customs_abandonment.schemas import (
    CustomsAbandonmentRadarCreate,
    CustomsAbandonmentRadarUpdate,
)
from modules.customs_abandonment.service import (
    create_radar_service,
    delete_radar_service,
    resolve_radar_service,
    update_radar_service,
)
from modules.customs_clearance_quotations.model import (
    CustomsClearanceQuotationItem,
    CustomsClearanceRFQ,
)
from modules.customs_clearance_quotations.schemas import (
    CustomsClearanceQuotationCreate,
    CustomsClearanceQuotationUpdate,
    CustomsClearanceRFQCreate,
    CustomsClearanceRFQUpdate,
)
from modules.customs_clearance_quotations.service import (
    add_quotation_service,
    award_quotation_service,
    create_rfq_service,
    delete_quotation_service,
    delete_rfq_service,
    update_quotation_service,
    update_rfq_service,
)
from modules.customs_consultation.model import (
    ClearanceExpenseType,
    CustomsConsultationSession,
)
from modules.customs_consultation.schemas import (
    ClearanceExpenseTypeCreate,
    ClearanceExpenseTypeUpdate,
    CustomsConsultationCreate,
    CustomsConsultationUpdate,
)
from modules.customs_consultation.service import (
    ClearanceExpenseTypeService,
    CustomsConsultationService,
)
from modules.customs_regimes.model import CustomsSpecialRegime
from modules.customs_regimes.schemas import (
    CustomsRegimeCreate,
    CustomsRegimeUpdate,
    RegimeType,
)
from modules.customs_regimes.service import CustomsRegimesService
from modules.customs_tariff import repository as tariff_repo
from modules.customs_tariff import trade_remedy_service
from modules.customs_tariff.model import (
    CustomsTariff,
    FeeCode,
    PreferentialAgreement,
    TradeRemedyMeasure,
)
from modules.customs_tariff.schemas import (
    CustomsTariffCreate,
    CustomsTariffUpdate,
    FeeCodeResponse,
    PreferentialAgreementResponse,
    TariffVerificationRequest,
    TradeRemedyMeasureCreate,
    TradeRemedyMeasureUpdate,
)
from modules.customs_tariff.tariff_search_service import (
    create_tariff_service,
    delete_tariff_service,
    restore_tariff_service,
    update_tariff_service,
    verify_and_update_tariff_service,
)
from modules.docs_customs_approval.model import DiscrepancyRectificationTicket
from modules.docs_customs_approval.schemas import (
    DiscrepancyTicketCreate,
    DiscrepancyTicketResolve,
    DiscrepancyTicketUpdate,
)
from modules.docs_customs_approval.service import (
    create_rectification_ticket_service,
    resolve_rectification_ticket_service,
    update_rectification_ticket_service,
)
from modules.document_validity.model import DocumentValidityRule, GaftaMemberCountry
from modules.document_validity.schemas import (
    DocumentValidityRuleCreate,
    DocumentValidityRuleUpdate,
    GaftaMemberUpdate,
)
from modules.document_validity.service import DocumentValidityService
from modules.external_service_providers.model import ExternalServiceProvider
from modules.goeic.model import CompanyGoeicRegistration, CompanyRegistrationStep
from modules.goeic.schemas import (
    CompanyGoeicRegistrationCreate,
    CompanyGoeicRegistrationUpdate,
    CompanyRegistrationStepUpdate,
    UploadDecreePdfRequest,
)
from modules.goeic.service import (
    create_registration_service,
    update_registration_service,
    update_registration_step_service,
    upload_decree_pdf_service,
)
from modules.import_companies.model import ImportCompany
from modules.import_files.model import ImportFile
from modules.import_requirements.model import ImportRequirementAssessment
from modules.import_requirements.schemas import (
    ImportRequirementCreate,
    ImportRequirementUpdate,
)
from modules.import_requirements.service import (
    create_assessment_service,
    soft_delete_assessment_service,
    update_assessment_service,
)
from modules.incoterms.model import CostItem, Incoterm, IncotermResponsibility
from modules.incoterms.schemas import (
    CostItemCreate,
    CostItemResponse,
    CostItemUpdate,
    IncotermCreate,
    IncotermResponse,
    IncotermResponsibilityCreate,
    IncotermResponsibilityResponse,
    IncotermResponsibilityUpdate,
    IncotermUpdate,
)
from modules.incoterms.service import (
    create_cost_item_service,
    create_incoterm_service,
    create_responsibility_service,
    delete_cost_item_service,
    delete_incoterm_service,
    delete_responsibility_service,
    restore_cost_item_service,
    restore_incoterm_service,
    update_cost_item_service,
    update_incoterm_service,
    update_responsibility_service,
)
from modules.inspection_appeals.model import InspectionAppeal
from modules.inspection_appeals.schemas import (
    InspectionAppealCreate,
    InspectionAppealUpdate,
)
from modules.inspection_appeals.service import InspectionAppealService
from modules.inspection_requests.model import InspectionRequest
from modules.inspection_requests.schemas import (
    InspectionRequestCreate,
    InspectionRequestUpdate,
)
from modules.inspection_requests.service import (
    create_inspection_request_service,
    update_inspection_request_service,
)
from modules.reexport_protocol.model import ReexportDossier
from modules.reexport_protocol.schemas import (
    ReexportDossierCreate,
    ReexportDossierUpdate,
)
from modules.reexport_protocol.service import ReexportProtocolService
from modules.regulatory_matrix.model import HsCodeRegulatoryRequirement
from modules.regulatory_matrix.schemas import (
    HsCodeRegulatoryCreate,
    HsCodeRegulatoryUpdate,
)
from modules.regulatory_matrix.service import RegulatoryMatrixService
from modules.trade_agreements.model import PreferentialOriginVerification
from modules.trade_agreements.schemas import (
    AgreementName,
    CertificateType,
    TradeAgreementCreate,
    TradeAgreementUpdate,
)
from modules.trade_agreements.service import TradeAgreementsService

BATCH_E1_VERSION_TABLES: tuple[str, ...] = (
    "customs_tariffs",
    "fee_codes",
    "preferential_agreements",
    "trade_remedy_measures",
    "cost_items",
    "incoterm_responsibilities",
    "document_validity_rules",
    "gafta_member_countries",
    "company_goeic_registrations",
    "company_registration_steps",
    "certificate_records",
    "company_certifications",
    "clearance_expense_types",
    "customs_consultation_sessions",
    "customs_clearance_quotations",
    "customs_clearance_rfqs",
    "customs_special_regimes",
    "customs_abandonment_radars",
    "custody_release_dossiers",
    "discrepancy_rectification_tickets",
    "import_requirement_assessments",
    "inspection_appeals",
    "inspection_requests",
    "hs_code_regulatory_requirements",
    "reexport_dossiers",
    "preferential_origin_verifications",
)


@pytest.fixture(scope="module")
def _engine():
    from sqlalchemy.pool import StaticPool
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def db(_engine, monkeypatch: pytest.MonkeyPatch) -> Generator[Session, None, None]:
    monkeypatch.setenv("REQUIRE_RECORD_VERSION", "true")
    conn = _engine.connect()
    trans = conn.begin()
    session = sessionmaker(bind=conn, autoflush=False, autocommit=False, join_transaction_mode="create_savepoint")()
    try:
        yield session
    finally:
        session.close()
        trans.rollback()
        conn.close()


def _assert_conflict(exc_info: pytest.ExceptionInfo[HTTPException], table: str, client_version):
    exc = exc_info.value
    assert exc.status_code == 409
    assert isinstance(exc.detail, dict)
    assert exc.detail["code"] == "RECORD_VERSION_CONFLICT"
    assert exc.detail["table"] == table
    assert exc.detail["client_version"] == client_version
    assert isinstance(exc.detail["server_version"], int)


def _seed_company(db: Session) -> ImportCompany:
    comp = ImportCompany(
        importer_id="IMP-E1-01",
        importer_name="E1 Test Importer",
        address="Cairo",
        country="Egypt",
        is_active=True,
    )
    db.add(comp)
    db.commit()
    db.refresh(comp)
    return comp


def _seed_import_file(db: Session, code: str = "IMP-2026-E101") -> ImportFile:
    imp = ImportFile(
        import_file_code=code,
        company_name="E1 Co",
        supplier_name="E1 Supplier",
        status="Open",
        is_active=True,
    )
    db.add(imp)
    db.commit()
    db.refresh(imp)
    return imp


def _seed_provider(db: Session, code: str = "PRV-E1-01", partner_type: str = "Inspection Body") -> ExternalServiceProvider:
    prov = ExternalServiceProvider(
        partner_code=code,
        partner_name=f"Provider {code}",
        partner_type=partner_type,
        inspection_accreditation_number="ACC-E1-99" if "Inspection" in partner_type else None,
        is_active=True,
    )
    db.add(prov)
    db.commit()
    db.refresh(prov)
    return prov


# ------------------------------------------------------------------------------
# 1. Metadata & Schema Definition Checks (all 27 tables)
# ------------------------------------------------------------------------------

def test_all_27_tables_have_expected_version_columns_and_defaults(db: Session):
    assert len(BATCH_E1_VERSION_TABLES) == 26
    insp = inspect(db.get_bind())

    for table_name in BATCH_E1_VERSION_TABLES:
        tbl = Base.metadata.tables[table_name]
        assert "version" in tbl.columns, f"{table_name} missing version column"
        col = tbl.columns["version"]
        assert isinstance(col.type, sa.Integer), f"{table_name}.version must be Integer"
        assert col.nullable is False, f"{table_name}.version must be NOT NULL"
        assert col.default is not None and col.default.arg == 1
        assert col.server_default is not None and str(col.server_default.arg) == "1"
        db_cols = {c["name"]: c for c in insp.get_columns(table_name)}
        assert "version" in db_cols
        assert db_cols["version"]["nullable"] is False

    inc_tbl = Base.metadata.tables["incoterms"]
    assert "row_version" in inc_tbl.columns
    rv_col = inc_tbl.columns["row_version"]
    assert isinstance(rv_col.type, sa.Integer)
    assert rv_col.nullable is False
    assert rv_col.default is not None and rv_col.default.arg == 1
    assert rv_col.server_default is not None and str(rv_col.server_default.arg) == "1"

    ver_col = inc_tbl.columns["version"]
    assert isinstance(ver_col.type, sa.String)
    assert ver_col.nullable is False
    assert ver_col.default is not None and ver_col.default.arg == "Incoterms 2020"


# ------------------------------------------------------------------------------
# 2. Incoterms: row_version CAS while keeping String `version` intact
# ------------------------------------------------------------------------------

def test_incoterms_row_version_cas_and_domain_string_preserved(db: Session):
    inc = create_incoterm_service(
        db,
        IncotermCreate(incoterm_code="CIP", incoterm_name="Carriage Paid", version="Incoterms 2020"),
    )
    assert inc.version == "Incoterms 2020"
    assert inc.row_version == 1
    resp = IncotermResponse.model_validate(inc)
    assert resp.version == "Incoterms 2020"
    assert resp.row_version == 1

    # Missing row_version -> 409
    with pytest.raises(HTTPException) as exc:
        update_incoterm_service(db, inc.incoterm_id, IncotermUpdate(incoterm_name="New"))
    _assert_conflict(exc, "incoterms", None)

    # Stale row_version -> 409
    with pytest.raises(HTTPException) as exc:
        update_incoterm_service(db, inc.incoterm_id, IncotermUpdate(incoterm_name="New", row_version=9))
    _assert_conflict(exc, "incoterms", 9)

    # Valid row_version -> updates and bumps row_version while keeping version string intact
    upd = update_incoterm_service(
        db,
        inc.incoterm_id,
        IncotermUpdate(incoterm_name="Carriage & Insurance Paid", version="Incoterms 2020", row_version=1),
    )
    assert upd.version == "Incoterms 2020"
    assert upd.row_version == 2
    assert upd.incoterm_name == "Carriage & Insurance Paid"

    # Simulated concurrent external UPDATE bumps row_version behind ORM session
    db.execute(text("UPDATE incoterms SET row_version = 5 WHERE incoterm_id = :id"), {"id": inc.incoterm_id})
    db.commit()
    # Keep stale value in memory (simulate stale snapshot)
    from sqlalchemy.orm.attributes import set_committed_value
    set_committed_value(upd, "row_version", 2)
    with pytest.raises(HTTPException) as exc:
        update_incoterm_service(db, inc.incoterm_id, IncotermUpdate(incoterm_name="Race", row_version=2))
    _assert_conflict(exc, "incoterms", 2)
    assert exc.value.detail["server_version"] == 5

    # Delete + Restore with exact row_version
    deleted = delete_incoterm_service(db, inc.incoterm_id, expected_row_version=5)
    assert deleted.is_active is False
    assert deleted.row_version == 6
    assert deleted.version == "Incoterms 2020"
    restored = restore_incoterm_service(db, inc.incoterm_id, expected_row_version=6)
    assert restored.is_active is True
    assert restored.row_version == 7

    # CostItem CAS
    ci = create_cost_item_service(
        db,
        CostItemCreate(cost_item_code="FRT1", cost_item_name="Freight", cost_category="Freight"),
    )
    assert CostItemResponse.model_validate(ci).version == 1
    with pytest.raises(HTTPException) as exc:
        update_cost_item_service(db, ci.cost_item_id, CostItemUpdate(cost_item_name="Ocean Freight"))
    _assert_conflict(exc, "cost_items", None)
    ci2 = update_cost_item_service(db, ci.cost_item_id, CostItemUpdate(cost_item_name="Ocean Freight", version=1))
    assert ci2.version == 2
    ci_del = delete_cost_item_service(db, ci.cost_item_id, expected_version=2)
    assert ci_del.version == 3
    ci_res = restore_cost_item_service(db, ci.cost_item_id, expected_version=3)
    assert ci_res.version == 4

    # IncotermResponsibility CAS
    resp_row = create_responsibility_service(
        db,
        IncotermResponsibilityCreate(
            incoterm_id=inc.incoterm_id,
            cost_item_id=ci.cost_item_id,
            responsible_party="Importer",
        ),
    )
    assert IncotermResponsibilityResponse.model_validate(resp_row).version == 1
    with pytest.raises(HTTPException) as exc:
        update_responsibility_service(
            db, resp_row.responsibility_id, IncotermResponsibilityUpdate(responsible_party="Shared", version=9)
        )
    _assert_conflict(exc, "incoterm_responsibilities", 9)
    r2 = update_responsibility_service(
        db, resp_row.responsibility_id, IncotermResponsibilityUpdate(responsible_party="Shared", version=1)
    )
    assert r2.version == 2
    r_del = delete_responsibility_service(db, resp_row.responsibility_id, expected_version=2)
    assert r_del.version == 3


# ------------------------------------------------------------------------------
# 3. customs_tariff (4 tables)
# ------------------------------------------------------------------------------

def test_customs_tariff_tables_version_and_cas(db: Session):
    t = create_tariff_service(
        db,
        CustomsTariffCreate(
            hs_code="8536.41.00",
            hs_description="Relays for voltage not exceeding 60 V",
            customs_duty_rate=Decimal("5.00"),
            vat_rate=Decimal("14.00"),
            effective_from=date(2026, 1, 1),
        ),
    )
    assert t.version == 1

    with pytest.raises(HTTPException) as exc:
        update_tariff_service(db, t.tariff_id, CustomsTariffUpdate(notes="no ver"))
    _assert_conflict(exc, "customs_tariffs", None)
    with pytest.raises(HTTPException) as exc:
        update_tariff_service(db, t.tariff_id, CustomsTariffUpdate(notes="bad ver", version=3))
    _assert_conflict(exc, "customs_tariffs", 3)

    t2 = update_tariff_service(db, t.tariff_id, CustomsTariffUpdate(notes="ok", version=1))
    assert t2.version == 2

    t3 = verify_and_update_tariff_service(
        db, t.hs_code, TariffVerificationRequest(verified_by="Auditor", version=2)
    )
    assert t3.version == 3

    t4 = delete_tariff_service(db, t.tariff_id, expected_version=3)
    assert t4.version == 4 and t4.is_active is False
    t5 = restore_tariff_service(db, t.tariff_id, expected_version=4)
    assert t5.version == 5 and t5.is_active is True

    # PreferentialAgreement default & bump when old tariff is archived
    ag = tariff_repo.create_preferential_agreement(
        db,
        {
            "hs_code": t.hs_code,
            "agreement_name": "EUR.1",
            "reduction_type": "full_duty_exemption",
            "origin_countries": "DE",
            "effective_from": date(2026, 1, 1),
        },
    )
    db.commit()
    assert ag.version == 1
    assert PreferentialAgreementResponse.model_validate(ag).version == 1

    # Trigger version archival closes old_ag and bumps its version
    tariff_repo.archive_and_create_new_tariff_version(
        db, t5, {"customs_duty_rate": Decimal("10.00")}, effective_date=date(2026, 6, 1)
    )
    db.commit()
    db.refresh(ag)
    assert ag.version == 2

    # FeeCode default
    fc = tariff_repo.create_fee_code(
        db,
        {
            "code": "999",
            "name_ar": "رسم اختبار",
            "collection_group": "رسوم النافذة الموحدة",
            "calculation_type": "flat",
            "flat_amount": Decimal("10.00"),
            "effective_from": date(2026, 1, 1),
        },
    )
    db.commit()
    assert fc.version == 1
    assert FeeCodeResponse.model_validate(fc).version == 1

    # TradeRemedyMeasure CAS
    m = trade_remedy_service.create_trade_remedy_measure(
        db,
        TradeRemedyMeasureCreate(
            measure_type="ANTI_DUMPING",
            hs_code="72104900",
            origin_country="CN",
            duty_basis="PERCENT_OF_CIF",
            rate_percent=Decimal("12.5"),
            decree_ref="Decree 10/2026",
            effective_from=date(2026, 1, 1),
        ),
        user="admin",
    )
    assert m.version == 1
    with pytest.raises(HTTPException) as exc:
        trade_remedy_service.update_trade_remedy_measure(
            db, m.measure_id, TradeRemedyMeasureUpdate(notes="no ver"), user="admin"
        )
    _assert_conflict(exc, "trade_remedy_measures", None)
    m2 = trade_remedy_service.update_trade_remedy_measure(
        db, m.measure_id, TradeRemedyMeasureUpdate(notes="updated", version=1), user="admin"
    )
    assert m2.version == 2
    m3 = trade_remedy_service.soft_delete_trade_remedy_measure(db, m.measure_id, user="admin", expected_version=2)
    assert m3.version == 3
    m4 = trade_remedy_service.restore_trade_remedy_measure(db, m.measure_id, user="admin", expected_version=3)
    assert m4.version == 4


# ------------------------------------------------------------------------------
# 4. document_validity (2 tables + CHECK constraints intact)
# ------------------------------------------------------------------------------

def test_document_validity_cas_and_check_constraints(db: Session):
    svc = DocumentValidityService(db)
    rule = svc.create_rule(
        DocumentValidityRuleCreate(
            rule_code="TEST_RULE",
            document_type="COO",
            rule_name_ar="قاعدة",
            rule_name_en="Rule",
            verification_status="TEMPORARY",
        ),
        performed_by="owner",
        is_owner=True,
    )
    assert rule.version == 1

    with pytest.raises(HTTPException) as exc:
        svc.update_rule(rule.rule_id, DocumentValidityRuleUpdate(notes="x"), performed_by="owner", is_owner=True)
    _assert_conflict(exc, "document_validity_rules", None)
    rule2 = svc.update_rule(
        rule.rule_id, DocumentValidityRuleUpdate(notes="ok", version=1), performed_by="owner", is_owner=True
    )
    assert rule2.version == 2
    rule3 = svc.soft_delete_rule(rule.rule_id, performed_by="owner", is_owner=True, expected_version=2)
    assert rule3.version == 3

    # CHECK constraint on document_validity_rules still enforced
    with pytest.raises(IntegrityError):
        db.add(
            DocumentValidityRule(
                rule_code="BAD_RULE",
                document_type="COO",
                rule_name_ar="x",
                rule_name_en="x",
                verification_status="INVALID_STATUS",
            )
        )
        db.commit()
    db.rollback()

    # GaftaMemberCountry CAS + CHECK constraint
    member = GaftaMemberCountry(
        country_code="JO",
        country_name_ar="الأردن",
        country_name_en="Jordan",
        application_status="APPLIED",
        rule_status="TEMPORARY",
    )
    db.add(member)
    db.commit()
    assert member.version == 1
    with pytest.raises(HTTPException) as exc:
        svc.update_gafta_member("JO", GaftaMemberUpdate(notes="bad", version=4), performed_by="owner", is_owner=True)
    _assert_conflict(exc, "gafta_member_countries", 4)
    member2 = svc.update_gafta_member("JO", GaftaMemberUpdate(notes="ok", version=1), performed_by="owner", is_owner=True)
    assert member2.version == 2

    with pytest.raises(IntegrityError):
        db.add(
            GaftaMemberCountry(
                country_code="XX",
                country_name_ar="x",
                country_name_en="x",
                application_status="BOGUS",
                rule_status="TEMPORARY",
            )
        )
        db.commit()
    db.rollback()


# ------------------------------------------------------------------------------
# 5. goeic & certifications (4 tables)
# ------------------------------------------------------------------------------

def test_goeic_and_certifications_cas(db: Session):
    comp = _seed_company(db)
    reg = create_registration_service(
        db,
        comp.company_id,
        CompanyGoeicRegistrationCreate(registration_type="DECREE_43", status="IN_PROGRESS"),
        user_name="admin",
    )
    assert reg.version == 1
    assert len(reg.steps) > 0
    step = reg.steps[0]
    assert step.version == 1

    with pytest.raises(HTTPException) as exc:
        update_registration_service(
            db, comp.company_id, "DECREE_43", CompanyGoeicRegistrationUpdate(notes="x"), user_name="admin"
        )
    _assert_conflict(exc, "company_goeic_registrations", None)
    reg2 = update_registration_service(
        db, comp.company_id, "DECREE_43", CompanyGoeicRegistrationUpdate(notes="ok", version=1), user_name="admin"
    )
    assert reg2.version == 2

    with pytest.raises(HTTPException) as exc:
        update_registration_step_service(
            db, comp.company_id, "DECREE_43", step.id, CompanyRegistrationStepUpdate(notes="bad", version=9)
        )
    _assert_conflict(exc, "company_registration_steps", 9)
    step2 = update_registration_step_service(
        db, comp.company_id, "DECREE_43", step.id, CompanyRegistrationStepUpdate(notes="ok", version=1)
    )
    assert step2.version == 2

    reg3 = upload_decree_pdf_service(
        db,
        comp.company_id,
        "DECREE_43",
        UploadDecreePdfRequest(decree_pdf_url="https://example.com/d43.pdf", decree_number="D43-1", version=2),
        user_name="admin",
    )
    assert reg3.version == 3
    assert reg3.steps[-1].version == 2

    # CompanyCertifications
    cc = upsert_certifications_service(
        db, comp.company_id, CompanyCertificationsCreate(iso_is_active=True), user_name="admin"
    )
    assert cc.version == 1
    with pytest.raises(HTTPException) as exc:
        upsert_certifications_service(
            db, comp.company_id, CompanyCertificationsUpdate(iso_cert_number="ISO-1"), user_name="admin"
        )
    _assert_conflict(exc, "company_certifications", None)
    cc2 = upsert_certifications_service(
        db, comp.company_id, CompanyCertificationsUpdate(iso_cert_number="ISO-1", version=1), user_name="admin"
    )
    assert cc2.version == 2

    # CertificateRecord
    rec = create_certificate_record_service(
        db,
        CertificateRecordCreate(
            certificate_type="ISO",
            certificate_number="CERT-E1-1",
            company_id=comp.company_id,
        ),
        user_name="admin",
    )
    assert rec.version == 1
    with pytest.raises(HTTPException) as exc:
        update_certificate_record_service(db, rec.id, CertificateRecordUpdate(notes="bad", version=7), user_name="admin")
    _assert_conflict(exc, "certificate_records", 7)
    rec2 = update_certificate_record_service(
        db, rec.id, CertificateRecordUpdate(notes="ok", version=1), user_name="admin"
    )
    assert rec2.version == 2
    delete_certificate_record_service(db, rec.id, user_name="admin", expected_version=2)
    db_rec = db.query(CertificateRecord).filter(CertificateRecord.id == rec.id).first()
    assert db_rec.version == 3 and db_rec.is_active is False


# ------------------------------------------------------------------------------
# 6. customs_consultation & customs_clearance_quotations (4 tables)
# ------------------------------------------------------------------------------

def test_consultation_and_clearance_quotations_cas(db: Session):
    exp = ClearanceExpenseTypeService.create_expense_type(
        db,
        ClearanceExpenseTypeCreate(name_ar="مصروف اختبار", category="CLEARANCE_FEES"),
        user="admin",
    )
    assert exp.version == 1
    with pytest.raises(HTTPException) as exc:
        ClearanceExpenseTypeService.update_expense_type(
            db, exp.expense_id, ClearanceExpenseTypeUpdate(name_ar="x"), user="admin"
        )
    _assert_conflict(exc, "clearance_expense_types", None)
    exp2 = ClearanceExpenseTypeService.update_expense_type(
        db, exp.expense_id, ClearanceExpenseTypeUpdate(name_ar="محدث", version=1), user="admin"
    )
    assert exp2.version == 2
    exp3 = ClearanceExpenseTypeService.delete_expense_type(db, exp.expense_id, user="admin", expected_version=2)
    assert exp3.version == 3

    cons = CustomsConsultationService.create_consultation(
        db, CustomsConsultationCreate(title="E1 Study"), modified_by="admin"
    )
    assert cons.version == 1
    with pytest.raises(HTTPException) as exc:
        CustomsConsultationService.update_consultation(
            db, cons.consultation_id, CustomsConsultationUpdate(title="Bad", version=5), modified_by="admin"
        )
    _assert_conflict(exc, "customs_consultation_sessions", 5)
    cons2 = CustomsConsultationService.update_consultation(
        db, cons.consultation_id, CustomsConsultationUpdate(title="Good", version=1), modified_by="admin"
    )
    assert cons2.version == 2
    cons3 = CustomsConsultationService.approve_consultation(
        db, cons.consultation_id, approved_by="admin", expected_version=2
    )
    assert cons3.version == 3
    cons4 = CustomsConsultationService.soft_delete_consultation(
        db, cons.consultation_id, modified_by="admin", expected_version=3
    )
    assert cons4.version == 4
    cons5 = CustomsConsultationService.restore_consultation(
        db, cons.consultation_id, modified_by="admin", expected_version=4
    )
    assert cons5.version == 5

    # Clearance RFQ & Quotation CAS
    prov = _seed_provider(db, code="BRK-E1", partner_type="Customs Broker")
    rfq = create_rfq_service(
        db, CustomsClearanceRFQCreate(title="E1 Clearance RFQ", port_name="Alexandria"), user="admin"
    )
    assert rfq.version == 1
    with pytest.raises(HTTPException) as exc:
        update_rfq_service(db, rfq.rfq_id, CustomsClearanceRFQUpdate(title="No Ver"), user="admin")
    _assert_conflict(exc, "customs_clearance_rfqs", None)
    rfq2 = update_rfq_service(db, rfq.rfq_id, CustomsClearanceRFQUpdate(title="Updated", version=1), user="admin")
    assert rfq2.version == 2

    q = add_quotation_service(
        db,
        rfq.rfq_id,
        CustomsClearanceQuotationCreate(provider_id=prov.provider_id, clearance_fee=1000.0, currency="EGP"),
        user="admin",
    )
    assert q.version == 1
    db.refresh(rfq)
    assert rfq.version == 3  # bumped by recalculate_rfq_metrics

    with pytest.raises(HTTPException) as exc:
        update_quotation_service(db, q.quotation_id, CustomsClearanceQuotationUpdate(clearance_fee=1500.0), user="admin")
    _assert_conflict(exc, "customs_clearance_quotations", None)
    q2 = update_quotation_service(
        db, q.quotation_id, CustomsClearanceQuotationUpdate(clearance_fee=1500.0, version=1), user="admin"
    )
    assert q2.version == 2

    db.refresh(rfq)
    awarded = award_quotation_service(db, rfq.rfq_id, q.quotation_id, user="admin", expected_version=rfq.version)
    assert awarded.status == "Awarded"
    assert awarded.version == 5
    db.refresh(q)
    assert q.version == 3

    # Test delete CAS on a fresh non-awarded RFQ & quote
    rfq_d = create_rfq_service(
        db, CustomsClearanceRFQCreate(title="Delete RFQ", port_name="Alexandria"), user="admin"
    )
    q_d = add_quotation_service(
        db,
        rfq_d.rfq_id,
        CustomsClearanceQuotationCreate(provider_id=prov.provider_id, clearance_fee=500.0, currency="EGP"),
        user="admin",
    )
    assert delete_quotation_service(db, q_d.quotation_id, user="admin", expected_version=1) is True
    db.refresh(q_d)
    assert q_d.version == 2
    db.refresh(rfq_d)
    assert delete_rfq_service(db, rfq_d.rfq_id, user="admin", expected_version=rfq_d.version) is True
    db.refresh(rfq_d)
    assert rfq_d.is_active is False


# ------------------------------------------------------------------------------
# 7. Remaining 10 single-table modules
# ------------------------------------------------------------------------------

def test_remaining_ten_modules_cas(db: Session):
    imp = _seed_import_file(db)
    prov = _seed_provider(db, code="INSP-E1", partner_type="Inspection Body")

    # customs_regimes
    reg_svc = CustomsRegimesService(db)
    reg = reg_svc.create_regime(
        CustomsRegimeCreate(import_file_id=imp.import_file_id, regime_type=RegimeType.TEMPORARY_ADMISSION)
    )
    assert reg.version == 1
    with pytest.raises(HTTPException) as exc:
        reg_svc.update_regime(reg.id, CustomsRegimeUpdate(notes="no ver"))
    _assert_conflict(exc, "customs_special_regimes", None)
    assert reg_svc.update_regime(reg.id, CustomsRegimeUpdate(notes="ok", version=1)).version == 2
    assert reg_svc.delete_regime(reg.id, expected_version=2) is True

    # customs_abandonment
    rad = create_radar_service(
        db,
        CustomsAbandonmentRadarCreate(
            import_file_id=imp.import_file_id,
            import_file_code=imp.import_file_code,
            arrival_date=date(2026, 1, 1),
        ),
    )
    assert rad.version == 1
    with pytest.raises(HTTPException) as exc:
        update_radar_service(db, rad.radar_id, CustomsAbandonmentRadarUpdate(notes="bad", version=3))
    _assert_conflict(exc, "customs_abandonment_radars", 3)
    rad2 = update_radar_service(db, rad.radar_id, CustomsAbandonmentRadarUpdate(notes="ok", version=1))
    assert rad2.version == 2
    rad3 = resolve_radar_service(db, rad.radar_id, expected_version=2)
    assert rad3.version == 3
    assert delete_radar_service(db, rad.radar_id, expected_version=3) is True

    # custody_release
    cust_svc = CustodyReleaseService(db)
    doss = cust_svc.create_dossier(
        CustodyReleaseDossierCreate(
            import_file_id=imp.import_file_id,
            custody_undertaking_number="UND-E1-001",
        )
    )
    assert doss.version == 1
    with pytest.raises(HTTPException) as exc:
        cust_svc.update_dossier(doss.custody_id, CustodyReleaseDossierUpdate(notes="x"))
    _assert_conflict(exc, "custody_release_dossiers", None)
    assert cust_svc.update_dossier(doss.custody_id, CustodyReleaseDossierUpdate(notes="ok", version=1)).version == 2
    assert cust_svc.freeze_in_warehouse(doss.custody_id, CustodyWarehouseFreezeSubmit(version=2)).version == 3
    cust_svc.soft_delete(custody_id=doss.custody_id, expected_version=3)
    assert cust_svc.restore(doss.custody_id, expected_version=4).version == 5

    # docs_customs_approval: discrepancy_rectification_tickets
    tkt = create_rectification_ticket_service(
        db,
        DiscrepancyTicketCreate(
            import_file_id=imp.import_file_id,
            issue_category="HS Code Mismatch",
            description="Mismatch on HS code",
        ),
    )
    assert tkt.version == 1
    with pytest.raises(HTTPException) as exc:
        update_rectification_ticket_service(db, tkt.ticket_id, DiscrepancyTicketUpdate(description="no ver"))
    _assert_conflict(exc, "discrepancy_rectification_tickets", None)
    tkt2 = update_rectification_ticket_service(
        db, tkt.ticket_id, DiscrepancyTicketUpdate(description="fixed", version=1)
    )
    assert tkt2.version == 2
    tkt3 = resolve_rectification_ticket_service(
        db, tkt.ticket_id, DiscrepancyTicketResolve(supplier_response="corrected", version=2), current_user_name="admin"
    )
    assert tkt3.version == 3

    # import_requirements
    ass = create_assessment_service(
        db, ImportRequirementCreate(import_file_id=imp.import_file_id, import_file_code=imp.import_file_code)
    )
    assert ass.version == 1
    with pytest.raises(HTTPException) as exc:
        update_assessment_service(db, ass.assessment_id, ImportRequirementUpdate(assessment_notes="bad", version=9))
    _assert_conflict(exc, "import_requirement_assessments", 9)
    ass2 = update_assessment_service(
        db, ass.assessment_id, ImportRequirementUpdate(assessment_notes="ok", version=1)
    )
    assert ass2.version == 2
    soft_delete_assessment_service(db, ass.assessment_id, expected_version=2)
    db_ass = db.query(ImportRequirementAssessment).filter(ImportRequirementAssessment.assessment_id == ass.assessment_id).first()
    assert db_ass.version == 3 and db_ass.is_active is False

    # inspection_appeals
    app_svc = InspectionAppealService(db)
    ap = app_svc.create_appeal(
        InspectionAppealCreate(
            import_file_id=imp.import_file_id,
            regulatory_authority="GOEIC",
            initial_test_result="NON_CONFORMING_VISUAL",
        )
    )
    assert ap.version == 1
    with pytest.raises(HTTPException) as exc:
        app_svc.update_appeal(ap.appeal_id, InspectionAppealUpdate(notes="no ver"))
    _assert_conflict(exc, "inspection_appeals", None)
    assert app_svc.update_appeal(ap.appeal_id, InspectionAppealUpdate(notes="ok", version=1)).version == 2
    app_svc.soft_delete(ap.appeal_id, expected_version=2)
    assert app_svc.restore(ap.appeal_id, expected_version=3).version == 4

    # inspection_requests
    req = create_inspection_request_service(
        db,
        InspectionRequestCreate(
            import_file_id=imp.import_file_id,
            inspection_body_id=prov.provider_id,
            is_overridden=True,
            override_reason="Voluntary inspection",
        ),
    )
    assert req.version == 1
    with pytest.raises(HTTPException) as exc:
        update_inspection_request_service(db, req.request_id, InspectionRequestUpdate(notes="no ver"))
    _assert_conflict(exc, "inspection_requests", None)
    req2 = update_inspection_request_service(db, req.request_id, InspectionRequestUpdate(notes="ok", version=1))
    assert req2.version == 2

    # regulatory_matrix
    rm_svc = RegulatoryMatrixService(db)
    rm = rm_svc.create_requirement(
        HsCodeRegulatoryCreate(
            hs_code="8471.30.00",
            agency_code="NTRA",
            agency_name_ar="تنظيم الاتصالات",
            agency_name_en="NTRA",
        )
    )
    assert rm.version == 1
    with pytest.raises(HTTPException) as exc:
        rm_svc.update_requirement(rm.id, HsCodeRegulatoryUpdate(regulatory_notes="bad", version=4))
    _assert_conflict(exc, "hs_code_regulatory_requirements", 4)
    assert rm_svc.update_requirement(rm.id, HsCodeRegulatoryUpdate(regulatory_notes="ok", version=1)).version == 2
    rm_svc.delete_requirement(rm.id, expected_version=2)
    db_rm = db.query(HsCodeRegulatoryRequirement).filter(HsCodeRegulatoryRequirement.id == rm.id).first()
    assert db_rm.version == 3 and db_rm.is_active is False

    # reexport_protocol
    rx = ReexportProtocolService.create_dossier(
        db,
        ReexportDossierCreate(
            import_file_id=imp.import_file_id,
            import_file_code=imp.import_file_code,
            rejection_authority="GOEIC",
            rejection_decree_number="REJ-E1-01",
            rejection_date=date(2026, 2, 1),
            reexport_reason="Failed lab test",
        ),
    )
    assert rx.version == 1
    with pytest.raises(HTTPException) as exc:
        ReexportProtocolService.update_dossier(db, rx.reexport_id, ReexportDossierUpdate(notes="no ver"))
    _assert_conflict(exc, "reexport_dossiers", None)
    assert ReexportProtocolService.update_dossier(db, rx.reexport_id, ReexportDossierUpdate(notes="ok", version=1)).version == 2
    rx_del = ReexportProtocolService.soft_delete_dossier(db, rx.reexport_id, expected_version=2)
    assert rx_del.version == 3 and rx_del.is_active is False

    # trade_agreements
    ta_svc = TradeAgreementsService(db)
    ta = ta_svc.create_verification(
        TradeAgreementCreate(
            import_file_id=imp.import_file_id,
            agreement_name=AgreementName.EUR1,
            certificate_type=CertificateType.EUR1,
            certificate_number="EUR-E1-01",
            issuing_country="DE",
            issuing_date=date(2026, 1, 15),
        )
    )
    assert ta.version == 1
    with pytest.raises(HTTPException) as exc:
        ta_svc.update_verification(ta.id, TradeAgreementUpdate(verification_notes="bad", version=2))
    _assert_conflict(exc, "preferential_origin_verifications", 2)
    assert ta_svc.update_verification(ta.id, TradeAgreementUpdate(verification_notes="ok", version=1)).version == 2
    assert ta_svc.delete_verification(ta.id, expected_version=2) is True
