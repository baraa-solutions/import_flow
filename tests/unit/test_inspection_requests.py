"""
Unit Tests for Pre-Shipment Inspection Requests (TASK 2 / BP-016 / Step 7 & Step 22).
Tests cover:
1. Creation with requirement assessment mandate
2. Voluntary creation with manual override and reason
3. Lifecycle state machine and transition validation
4. Auto-linking to document review sessions and bidirectional date/status synchronization
5. Formal request letter generation via formal_letters engine
6. Inspection readiness analysis for study and release gates
"""
from datetime import date, datetime, timedelta, timezone
import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from database.database import Base
from modules.external_service_providers.model import ExternalServiceProvider
from modules.import_companies.model import ImportCompany
from modules.incoterms.model import Incoterm
from modules.currencies.model import Currency
from modules.projects.model import Project
from modules.customs_tariff.model import CustomsTariff
from modules.import_files.model import ImportFile
from modules.import_requirements.model import ImportRequirementAssessment
from modules.purchase_orders.model import PurchaseOrder, POLineItem
from modules.suppliers.model import Supplier
from modules.import_documentation.model import InspectionCertificateReviewSession
from modules.import_documentation.schemas import InspectionCertificateReviewCreate

from modules.inspection_requests import repository, service, validators
from modules.inspection_requests.model import InspectionRequest
from modules.inspection_requests.schemas import (
    InspectionRequestCreate,
    InspectionRequestSendPayload,
    InspectionRequestStatusUpdate,
    InspectionRequestUpdate,
)


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    session = Session()

    # Seed test partner (accredited agency)
    agency = ExternalServiceProvider(
        partner_name="SGS Egypt Testing & Inspection",
        partner_code="SGS-01",
        partner_type="Inspection Agency",
        inspection_accreditation_number="GOEIC-ACCR-2024-88",
        inspection_scope="Industrial & Building Materials",
        contact_person="Eng. Tarek",
        email="tarek@sgs.com",
        is_active=True,
    )
    session.add(agency)

    # Seed non-inspection partner
    bank = ExternalServiceProvider(
        partner_name="Commercial International Bank (CIB)",
        partner_code="CIB-01",
        partner_type="Bank",
        is_active=True,
    )
    session.add(bank)

    # Seed Supplier
    supplier = Supplier(
        supplier_code="SUP-0099",
        company_name="Shanghai Acoustic Materials Co.",
        supplier_type="Manufacturer",
        registration_type="Direct",
        foreign_exporter_id="EXP-CN-8899",
        foreign_exporter_country="China",
        foreign_exporter_country_code="CN",
        address="120 Industry Road, Shanghai",
        is_active=True,
    )
    session.add(supplier)
    session.commit()

    # Seed Company, Incoterm, Currency, Project, Tariff for PO requirements
    comp = ImportCompany(
        company_id=1,
        importer_name="Test Importer Corp",
        address="Cairo, Egypt",
        country="Egypt",
        importer_id="IMP-100200",
        importer_id_expiry=date.today() + timedelta(days=365),
        vat_id="VAT-998877",
        vat_id_expiry=date.today() + timedelta(days=365),
        registration_number="REG-554433",
        registration_expiry=date.today() + timedelta(days=365),
        is_active=True,
    )
    inco = Incoterm(incoterm_id=1, incoterm_code="FOB", incoterm_name="Free on Board", is_active=True)
    curr = Currency(currency_id=1, currency_code="USD", currency_name="US Dollar", currency_symbol="$", is_active=True)
    proj = Project(
        project_id=1,
        project_name="Acoustic Insulation Project",
        project_code="PRJ-001",
        project_owner="Eng. Test",
        company_id=1,
        supplier_id=supplier.supplier_id,
        incoterm_id=1,
        is_active=True,
    )
    tariff = CustomsTariff(
        tariff_id=1,
        hs_code="6806.10.00",
        hs_description="صوف صخري وصوف خبث وأصواف معدنية مماثلة",
        customs_duty_rate=5.0,
        vat_rate=14.0,
        is_active=True,
    )
    session.add_all([comp, inco, curr, proj, tariff])
    session.commit()

    # Seed ImportFile
    imp_file = ImportFile(
        import_file_code="IMP-2026-0099",
        company_id=comp.company_id,
        company_name=comp.importer_name,
        supplier_id=supplier.supplier_id,
        supplier_name=supplier.company_name,
        port_of_discharge="Alexandria Port",
        product_category="Acoustic Rockwool Panels",
        is_active=True,
    )
    session.add(imp_file)
    session.commit()

    # Seed PO and items
    po = PurchaseOrder(
        po_number="PO-2026-0099",
        company_id=comp.company_id,
        supplier_id=supplier.supplier_id,
        project_id=proj.project_id,
        incoterm_id=inco.incoterm_id,
        currency_id=curr.currency_id,
        import_file_id=imp_file.import_file_id,
        status="CONFIRMED",
        is_active=True,
    )
    session.add(po)
    session.commit()

    item = POLineItem(
        po_id=po.po_id,
        tariff_id=tariff.tariff_id,
        description_ar="ألواح صوف صخري عازلة للصوت",
        description_en="Acoustic Rockwool Insulation Panels",
        quantity=500.0,
        unit_price=120.0,
        total_price=60000.0,
    )
    session.add(item)
    session.commit()

    yield session
    session.close()


def test_create_inspection_request_mandated_success(db_session):
    imp_file = db_session.query(ImportFile).first()
    agency = db_session.query(ExternalServiceProvider).filter_by(partner_code="SGS-01").first()

    # Seed assessment with inspection_required = True
    assessment = ImportRequirementAssessment(
        assessment_code="BP011-2026-0001",
        import_file_id=imp_file.import_file_id,
        import_file_code=imp_file.import_file_code,
        inspection_required=True,
        inspection_body="SGS",
        inspection_status="Pending",
        hs_code="6806.10",
        inspection_notes="ES 13501-1:2018",
        is_active=True,
    )
    db_session.add(assessment)
    db_session.commit()

    payload = InspectionRequestCreate(
        import_file_id=imp_file.import_file_id,
        inspection_body_id=agency.provider_id,
        assessment_id=assessment.assessment_id,
        product_summary="Acoustic rockwool panels",
        hs_code="6806.10",
        factory_name="Shanghai Main Plant",
        factory_country="China",
        inspection_location="Shanghai Factory Warehouse No. 4",
        requested_inspection_date=date.today() + timedelta(days=3),
        cargo_ready_date=date.today() + timedelta(days=2),
        expected_loading_date=date.today() + timedelta(days=7),
        standard_specification="ES 13501-1:2018",
        requested_certificate_type="COC",
        contact_person_name="Mr. Chen",
        contact_person_phone="+8613900001111",
        contact_person_email="chen@shanghaiacoustic.com",
    )

    req = service.create_inspection_request_service(db_session, payload, user="Auditor")
    assert req.request_id is not None
    assert req.request_code.startswith("INSP-REQ-")
    assert req.status == validators.STATUS_DRAFT
    assert req.inspection_body_name == agency.partner_name
    assert req.accreditation_number == agency.inspection_accreditation_number
    assert req.is_active is True


def test_create_inspection_request_blocked_when_not_required_without_override(db_session):
    imp_file = db_session.query(ImportFile).first()
    agency = db_session.query(ExternalServiceProvider).filter_by(partner_code="SGS-01").first()

    # Seed assessment with inspection_required = False
    assessment = ImportRequirementAssessment(
        assessment_code="BP011-2026-0002",
        import_file_id=imp_file.import_file_id,
        import_file_code=imp_file.import_file_code,
        inspection_required=False,
        is_active=True,
    )
    db_session.add(assessment)
    db_session.commit()

    payload = InspectionRequestCreate(
        import_file_id=imp_file.import_file_id,
        inspection_body_id=agency.provider_id,
        assessment_id=assessment.assessment_id,
        is_overridden=False,
    )

    with pytest.raises(HTTPException) as exc:
        service.create_inspection_request_service(db_session, payload, user="Auditor")
    assert exc.value.status_code == 400
    assert "لا يستلزم فحص ما قبل الشحن" in str(exc.value.detail)


def test_create_inspection_request_voluntary_with_override_success(db_session):
    imp_file = db_session.query(ImportFile).first()
    agency = db_session.query(ExternalServiceProvider).filter_by(partner_code="SGS-01").first()

    payload = InspectionRequestCreate(
        import_file_id=imp_file.import_file_id,
        inspection_body_id=agency.provider_id,
        is_overridden=True,
        override_reason="فحص طوعي للتأكد من مواصفات الجودة قبل الشحن بناء على طلب العميل",
        product_summary="Panels",
    )

    req = service.create_inspection_request_service(db_session, payload, user="Auditor")
    assert req.request_id is not None
    assert req.is_overridden is True
    assert "فحص طوعي" in req.override_reason


def test_create_inspection_request_rejects_non_inspection_provider(db_session):
    imp_file = db_session.query(ImportFile).first()
    bank = db_session.query(ExternalServiceProvider).filter_by(partner_code="CIB-01").first()

    payload = InspectionRequestCreate(
        import_file_id=imp_file.import_file_id,
        inspection_body_id=bank.provider_id,
        is_overridden=True,
        override_reason="Test override",
    )

    with pytest.raises(HTTPException) as exc:
        service.create_inspection_request_service(db_session, payload, user="Auditor")
    assert exc.value.status_code == 400
    assert "ليست شركة فحص معتمدة" in str(exc.value.detail)


def test_status_transitions_and_mark_sent(db_session):
    imp_file = db_session.query(ImportFile).first()
    agency = db_session.query(ExternalServiceProvider).filter_by(partner_code="SGS-01").first()

    payload = InspectionRequestCreate(
        import_file_id=imp_file.import_file_id,
        inspection_body_id=agency.provider_id,
        is_overridden=True,
        override_reason="Client requirement",
    )
    req = service.create_inspection_request_service(db_session, payload, user="Auditor")
    assert req.status == validators.STATUS_DRAFT

    # 1. Mark as sent -> Submitted
    send_payload = InspectionRequestSendPayload(
        sending_method="Email",
        sent_notes="Sent directly to SGS Cairo desk",
        version=req.version,
    )
    sent_req = service.mark_as_sent_service(db_session, req.request_id, send_payload, user="Auditor")
    assert sent_req.status == validators.STATUS_SUBMITTED
    assert sent_req.sent_date is not None
    assert sent_req.sending_method == "Email"

    # 2. Submitted -> Accepted
    acc_req = service.update_status_service(
        db_session,
        req.request_id,
        InspectionRequestStatusUpdate(status=validators.STATUS_ACCEPTED, notes="SGS accepted the inspection job", version=sent_req.version),
        user="Auditor",
    )
    assert acc_req.status == validators.STATUS_ACCEPTED
    assert acc_req.acceptance_date is not None

    # 3. Accepted -> Inspection Scheduled
    sched_date = date.today() + timedelta(days=2)
    sched_req = service.update_status_service(
        db_session,
        req.request_id,
        InspectionRequestStatusUpdate(
            status=validators.STATUS_SCHEDULED,
            scheduled_inspection_date=sched_date,
            notes="Engineer assigned for site visit",
            version=acc_req.version,
        ),
        user="Auditor",
    )
    assert sched_req.status == validators.STATUS_SCHEDULED
    assert sched_req.scheduled_inspection_date == sched_date

    # 4. Inspection Scheduled -> Inspection Completed (D04: actual inspection date must not be in future)
    act_date = date.today()
    comp_req = service.update_status_service(
        db_session,
        req.request_id,
        InspectionRequestStatusUpdate(
            status=validators.STATUS_COMPLETED,
            actual_inspection_date=act_date,
            notes="Physical inspection passed with zero defects",
            version=sched_req.version,
        ),
        user="Auditor",
    )
    assert comp_req.status == validators.STATUS_COMPLETED
    assert comp_req.actual_inspection_date == act_date

    # 5. Inspection Completed -> Certificate Issued
    cert_issue = date.today() + timedelta(days=3)
    cert_exp = cert_issue + timedelta(days=180)
    issued_req = service.update_status_service(
        db_session,
        req.request_id,
        InspectionRequestStatusUpdate(
            status=validators.STATUS_CERTIFICATE_ISSUED,
            certificate_number="GOEIC-COC-2026-99120",
            certificate_issue_date=cert_issue,
            certificate_expiry_date=cert_exp,
            version=comp_req.version,
        ),
        user="Auditor",
    )
    assert issued_req.status == validators.STATUS_CERTIFICATE_ISSUED
    assert issued_req.certificate_number == "GOEIC-COC-2026-99120"
    assert issued_req.certificate_expiry_date == cert_exp


def test_invalid_status_transition_rejected(db_session):
    imp_file = db_session.query(ImportFile).first()
    agency = db_session.query(ExternalServiceProvider).filter_by(partner_code="SGS-01").first()

    payload = InspectionRequestCreate(
        import_file_id=imp_file.import_file_id,
        inspection_body_id=agency.provider_id,
        is_overridden=True,
        override_reason="Client requirement",
    )
    req = service.create_inspection_request_service(db_session, payload, user="Auditor")

    # Draft -> Completed directly should fail
    with pytest.raises(HTTPException) as exc:
        service.update_status_service(
            db_session,
            req.request_id,
            InspectionRequestStatusUpdate(
                status=validators.STATUS_COMPLETED,
                actual_inspection_date=date.today(),
            ),
            user="Auditor",
        )
    assert exc.value.status_code == 400
    assert "لا يمكن تغيير حالة طلب الفحص" in str(exc.value.detail)


def test_auto_linking_and_two_way_date_sync_with_review_session(db_session):
    imp_file = db_session.query(ImportFile).first()
    agency = db_session.query(ExternalServiceProvider).filter_by(partner_code="SGS-01").first()

    # 1. Create inspection request
    payload = InspectionRequestCreate(
        import_file_id=imp_file.import_file_id,
        inspection_body_id=agency.provider_id,
        is_overridden=True,
        override_reason="Mandatory pre-shipment compliance",
        standard_specification="ES 13501-1:2018",
        requested_certificate_type="COC",
    )
    req = service.create_inspection_request_service(db_session, payload, user="Auditor")

    # 2. Create review session for the same import file without passing inspection_request_id
    from modules.import_documentation.certificate_review_service import create_inspection_review_service

    review_create = InspectionCertificateReviewCreate(
        import_file_id=imp_file.import_file_id,
        inspection_type="COC (Certificate of Conformity)",
        inspection_agency="SGS Egypt Testing & Inspection",
        certificate_number="COC-FINAL-88899",
        issue_date=date.today(),
        expiry_date=date.today() + timedelta(days=90),
        status="Verified",
        draft_input_data={
            "inspection_agency": "SGS Egypt Testing & Inspection",
            "importer_name": "Test Importer Corp",
            "exporter_name": "Shanghai Acoustic Materials Co.",
            "country_of_origin": "China",
            "regulatory_authority": "General Organization for Export and Import Control (GOEIC)",
            "invoice_number": "INV-0099",
            "standard_specification": "ES 13501-1:2018",
        },
    )

    review_session = create_inspection_review_service(db_session, review_create, user="ComplianceOfficer")

    # Auto-linking check
    assert review_session.inspection_request_id == req.request_id
    assert review_session.originating_request_code == req.request_code

    # Bidirectional sync check: the request should now have certificate info and 'Certificate Issued' status
    db_session.refresh(req)
    assert req.certificate_number == "COC-FINAL-88899"
    assert req.certificate_issue_date == date.today()
    assert req.status == validators.STATUS_CERTIFICATE_ISSUED


def test_formal_letter_generation(db_session):
    imp_file = db_session.query(ImportFile).first()
    agency = db_session.query(ExternalServiceProvider).filter_by(partner_code="SGS-01").first()

    payload = InspectionRequestCreate(
        import_file_id=imp_file.import_file_id,
        inspection_body_id=agency.provider_id,
        is_overridden=True,
        override_reason="Quality assurance",
        product_summary="Acoustic Panels",
        standard_specification="ES 13501-1:2018",
        inspection_location="Shanghai Factory Warehouse No. 4",
        contact_person_name="Mr. Chen",
        contact_person_phone="+8613900001111",
    )
    req = service.create_inspection_request_service(db_session, payload, user="Auditor")

    letter_data = service.generate_request_letter_service(db_session, req.request_id, user="Auditor")
    assert letter_data["letter_id"] is not None
    assert letter_data["letter_code"].startswith("LTR-")
    assert "طلب رسمي لإجراء فحص ما قبل الشحن" in letter_data["letter_body"]
    assert req.inspection_body_name in letter_data["letter_body"]
    assert req.request_code in letter_data["letter_body"]


def test_inspection_readiness_analysis(db_session):
    imp_file = db_session.query(ImportFile).first()
    agency = db_session.query(ExternalServiceProvider).filter_by(partner_code="SGS-01").first()

    # 1. Inspection required but no request created -> BLOCKED
    assessment = ImportRequirementAssessment(
        assessment_code="BP011-2026-0099",
        import_file_id=imp_file.import_file_id,
        import_file_code=imp_file.import_file_code,
        inspection_required=True,
        is_active=True,
    )
    db_session.add(assessment)
    db_session.commit()

    readiness = service.get_inspection_readiness_service(db_session, imp_file.import_file_id)
    assert readiness.readiness_status == "BLOCKED"
    assert readiness.request_exists is False
    assert len(readiness.blocking_reasons) > 0

    # 2. Draft request created -> WARNING
    payload = InspectionRequestCreate(
        import_file_id=imp_file.import_file_id,
        inspection_body_id=agency.provider_id,
        assessment_id=assessment.assessment_id,
        product_summary="Panels",
    )
    req = service.create_inspection_request_service(db_session, payload, user="Auditor")

    readiness = service.get_inspection_readiness_service(db_session, imp_file.import_file_id)
    assert readiness.readiness_status == "WARNING"
    assert readiness.request_exists is True
    assert readiness.request_status == validators.STATUS_DRAFT

    # 3. Certificate issued with expired date -> BLOCKED
    r1 = service.update_status_service(
        db_session,
        req.request_id,
        InspectionRequestStatusUpdate(
            status=validators.STATUS_SUBMITTED,
            version=req.version,
        ),
        user="Auditor",
    )
    r2 = service.update_status_service(
        db_session,
        req.request_id,
        InspectionRequestStatusUpdate(
            status=validators.STATUS_ACCEPTED,
            version=r1.version,
        ),
        user="Auditor",
    )
    r3 = service.update_status_service(
        db_session,
        req.request_id,
        InspectionRequestStatusUpdate(
            status=validators.STATUS_SCHEDULED,
            scheduled_inspection_date=date.today() - timedelta(days=20),
            version=r2.version,
        ),
        user="Auditor",
    )
    r4 = service.update_status_service(
        db_session,
        req.request_id,
        InspectionRequestStatusUpdate(
            status=validators.STATUS_COMPLETED,
            actual_inspection_date=date.today() - timedelta(days=15),
            version=r3.version,
        ),
        user="Auditor",
    )
    service.update_status_service(
        db_session,
        req.request_id,
        InspectionRequestStatusUpdate(
            status=validators.STATUS_CERTIFICATE_ISSUED,
            certificate_number="EXPIRED-COC-111",
            certificate_issue_date=date.today() - timedelta(days=15),
            certificate_expiry_date=date.today() - timedelta(days=2),  # expired!
            version=r4.version,
        ),
        user="Auditor",
    )

    readiness = service.get_inspection_readiness_service(db_session, imp_file.import_file_id)
    assert readiness.readiness_status == "BLOCKED"
    assert readiness.is_certificate_expired is True
    assert any("منتهية الصلاحية" in r for r in readiness.blocking_reasons)
