"""
Unit Tests for Supplier Request Letter & CargoX Upload (TASK 3 / Step 25)
"""

import pytest
from datetime import date, timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from fastapi import HTTPException

from database.database import Base
from modules.import_companies.model import ImportCompany
from modules.suppliers.model import Supplier
from modules.external_service_providers.model import ExternalServiceProvider
from modules.import_files.model import ImportFile
from modules.freight_booking.model import ShipmentBooking
from modules.import_documentation.model import (
    CustomsDeclarationDraft,
    AcidRegistrationSession,
)
from modules.docs_customs_approval.model import (
    DocsCustomsApprovalSession,
    CustomsDocumentApproval,
)
from modules.purchase_orders.model import PurchaseOrder
from modules.smart_tasks.model import SmartTask
from modules.original_documents_collection.model import OriginalDocumentsCollectionSession
from modules.original_documents_collection.service import OriginalDocumentsCollectionService
from modules.formal_letters.model import FormalLetterRecord
from modules.formal_letters.schemas import (
    FormalLetterGenerateRequest,
    MarkSupplierRequestSentRequest,
)
from modules.formal_letters.service import (
    generate_formal_letter_service,
    get_supplier_request_status_service,
    mark_supplier_request_sent_service,
)


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    session = Session()

    company = ImportCompany(
        importer_name="El-Sorour Engineering & Trade Ltd.",
        country="Egypt",
        address="10th of Ramadan Industrial Zone B4, Cairo, Egypt",
        importer_id="IMP-EG-1029",
        importer_id_expiry=date(2030, 1, 1),
        vat_id="400-500-600",
        vat_id_expiry=date(2030, 1, 1),
        registration_number="CR-992211",
        registration_expiry=date(2030, 1, 1),
        phone="+20 2 38201234",
    )
    supplier = Supplier(
        company_name="Shenzhen Global Tech Exporters Ltd.",
        supplier_code="SUP-SZ-7788",
        supplier_type="Manufacturer / Exporter",
        registration_type="Commercial Registration",
        foreign_exporter_id="EXP-CN-8899",
        foreign_exporter_country="China",
        foreign_exporter_country_code="CN",
        contact_person="Zhang Wei (Export Director)",
        email="zhang.wei@globaltech-cn.com",
        phone="+86 755 88990011",
        cargox_platform_id="CX-CN-TECH-99",
        address="Nanshan District, Shenzhen, China",
    )
    broker = ExternalServiceProvider(
        partner_code="BRK-ALX-02",
        partner_name="Al-Safwa Customs Clearing",
        partner_type="Customs Broker",
        clearance_license_number="LIC-8877",
    )
    session.add_all([company, supplier, broker])
    session.commit()

    import_file = ImportFile(
        import_file_code="IMP-2026-0880",
        company_id=company.company_id,
        company_name=company.importer_name,
        supplier_id=supplier.supplier_id,
        supplier_name=supplier.company_name,
        broker_id=broker.provider_id,
        broker_name=broker.partner_name,
        po_number="PO-2026-8800",
        pi_number="PI-GT-2026-901",
        acid_number="8833441122334455667",
        port_of_discharge="Alexandria Sea Port, Egypt",
        estimated_cost=125000.0,
        estimated_cost_currency="USD",
        status="Open",
        current_stage="Phase 3 - Documentation Approval",
        required_eta=date(2026, 11, 30),
    )
    session.add(import_file)
    session.commit()

    acid_sess = AcidRegistrationSession(
        acid_code="ACID-2026-880",
        acid_number=import_file.acid_number,
        import_file_id=import_file.import_file_id,
        importer_name=company.importer_name,
        importer_tax_id=company.vat_id,
        exporter_name=supplier.company_name,
        exporter_reg_id="REG-CN-8899",
        exporter_country="China",
        cargox_id="CX-EG-SOROUR-400",
        proforma_invoice_no="PI-GT-2026-901",
        proforma_invoice_date=date(2026, 8, 1),
        invoice_date=date(2026, 8, 1),
        pol_name="Shenzhen Port, China",
        pod_name="Alexandria Port, Egypt",
        expiry_date=date(2027, 1, 1),
    )
    session.add(acid_sess)
    session.commit()

    yield session
    session.close()


class TestSupplierRequestLetter:
    def test_template_rendering_with_approved_session(self, db_session):
        file = db_session.query(ImportFile).first()

        # Create an approved DocsCustomsApprovalSession with explicit document refs
        approval_sess = DocsCustomsApprovalSession(
            session_code="DOCAPPR-2026-001",
            import_file_id=file.import_file_id,
            import_file_code=file.import_file_code,
            overall_status="APPROVED",
            is_draft=False,
            final_invoice_ref="INV-2026-880-FINAL",
            final_invoice_status="Approved",
            final_pl_ref="PL-2026-880-FINAL",
            final_pl_status="Approved",
            draft_bl_ref="MSCU981245009",
            draft_bl_status="Approved",
            coo_ref="COO-CN-2026-880",
            coo_status="Approved",
            coc_ref="SGS-COC-2026-880",
            coc_status="Approved",
        )
        db_session.add(approval_sess)
        db_session.commit()

        req = FormalLetterGenerateRequest(
            import_file_id=file.import_file_id,
            template_type="supplier_final_originals_request",
            dispatch_deadline="2026-11-25",
            courier_address="Plot 15, Logistics City, Alexandria, Egypt",
            courier_contact="Eng. Ahmed Sorour",
            courier_phone="+20 100 123 4567",
            custom_notes="Please seal all documents with the red export chamber stamp.",
            include_arabic_copy=True,
        )
        res = generate_formal_letter_service(db_session, req, user="ComplianceOfficer")

        assert res.letter_id is not None
        assert res.letter_code.startswith("LTR-")
        assert res.template_type == "supplier_final_originals_request"
        assert res.import_file_code == "IMP-2026-0880"

        body = res.letter_body
        # Verify required English content
        assert "To: Shenzhen Global Tech Exporters Ltd." in body
        assert "Attention: Zhang Wei (Export Director)" in body
        assert "Email: zhang.wei@globaltech-cn.com" in body
        assert "Shipment / File Reference: IMP-2026-0880" in body
        assert "Purchase Order No.: PO-2026-8800" in body
        assert "Proforma Invoice No.: PI-GT-2026-901" in body
        assert "Nafeza ACID Number: 8833441122334455667" in body
        assert "Importer CargoX / Trade Entity Details:" in body
        assert "CX-EG-SOROUR-400" in body
        assert "Plot 15, Logistics City, Alexandria, Egypt" in body
        assert "Eng. Ahmed Sorour" in body
        assert "+20 100 123 4567" in body
        assert "Dispatch Deadline: 2026-11-25" in body

        # Verify approved document list reflects what was approved in DocsCustomsApprovalSession
        assert "Commercial Invoice [Ref: INV-2026-880-FINAL] (Status: Approved)" in body
        assert "Detailed Packing List [Ref: PL-2026-880-FINAL] (Status: Approved)" in body
        assert "Bill of Lading (B/L) [Ref: MSCU981245009] (Status: Approved)" in body
        assert "Certificate of Origin (COO / EUR.1) [Ref: COO-CN-2026-880] (Status: Approved)" in body
        assert "Inspection / Conformity Certificate [Ref: SGS-COC-2026-880] (Status: Approved)" in body

        # Verify compliance warning and custom notes
        assert "CRITICAL COMPLIANCE NOTICE (DO NOT ALTER APPROVED DRAFTS)" in body
        assert "Please seal all documents with the red export chamber stamp." in body

        # Verify bilingual Arabic section
        assert "--- النسخة العربية للسجلات والتوثيق الداخلي والمراجعة الجمركية ---" in body
        assert "8833441122334455667" in body
        assert "الفاتورة التجارية النهائية [رقم: INV-2026-880-FINAL]" in body

    def test_missing_data_handling_no_acid_and_no_session(self, db_session):
        # Create an import file with no ACID and no session
        company = db_session.query(ImportCompany).first()
        supplier = db_session.query(Supplier).first()

        file_no_acid = ImportFile(
            import_file_code="IMP-NO-ACID-99",
            company_id=company.company_id,
            company_name=company.importer_name,
            supplier_id=supplier.supplier_id,
            supplier_name=supplier.company_name,
            acid_number=None,
            po_number=None,
            pi_number=None,
            status="Draft",
            current_stage="Phase 1 - Inquiry",
            required_eta=date(2026, 12, 1),
        )
        db_session.add(file_no_acid)
        db_session.commit()

        req = FormalLetterGenerateRequest(
            import_file_id=file_no_acid.import_file_id,
            template_type="supplier_final_originals_request",
        )
        # Should NOT crash with missing ACID or missing session
        res = generate_formal_letter_service(db_session, req, user="User1")
        assert res.letter_id is not None
        assert "PENDING / AWAITING ISSUANCE" in res.letter_body
        assert "PO-PENDING" in res.letter_body
        assert "PI-PENDING" in res.letter_body
        assert "Commercial Invoice" in res.letter_body

    def test_enable_disable_condition(self, db_session):
        file = db_session.query(ImportFile).first()

        # Case 1: No approval session exists -> can_generate must be False
        status_info = get_supplier_request_status_service(db_session, file.import_file_id)
        assert status_info.can_generate is False
        assert status_info.approval_completed is False

        # Case 2: Session exists but is DRAFT or not approved -> can_generate must be False
        session_draft = DocsCustomsApprovalSession(
            session_code="DOCAPPR-DRAFT-1",
            import_file_id=file.import_file_id,
            import_file_code=file.import_file_code,
            overall_status="DRAFT",
            is_draft=True,
        )
        db_session.add(session_draft)
        db_session.commit()

        status_info_draft = get_supplier_request_status_service(db_session, file.import_file_id)
        assert status_info_draft.can_generate is False
        assert status_info_draft.approval_completed is False
        assert status_info_draft.approval_status == "DRAFT"

        # Case 3: Session approved -> can_generate must be True
        session_draft.overall_status = "APPROVED"
        session_draft.is_draft = False
        db_session.commit()

        status_info_approved = get_supplier_request_status_service(db_session, file.import_file_id)
        assert status_info_approved.can_generate is True
        assert status_info_approved.approval_completed is True
        assert status_info_approved.approval_status == "APPROVED"
        assert len(status_info_approved.approved_documents) >= 4
        assert status_info_approved.email_subject is not None
        assert "8833441122334455667" in status_info_approved.email_subject
        assert status_info_approved.mailto_link.startswith("mailto:")

    def test_mark_as_sent_and_smart_task_linkage(self, db_session):
        file = db_session.query(ImportFile).first()

        # Approve customs session first
        session_appr = DocsCustomsApprovalSession(
            session_code="DOCAPPR-2026-OK",
            import_file_id=file.import_file_id,
            import_file_code=file.import_file_code,
            overall_status="APPROVED",
            is_draft=False,
            final_invoice_ref="INV-FINAL-1",
            final_pl_ref="PL-FINAL-1",
            draft_bl_ref="BL-FINAL-1",
            coo_ref="COO-FINAL-1",
        )
        db_session.add(session_appr)
        db_session.commit()

        # Create OriginalDocumentsCollectionSession
        orig_session = OriginalDocumentsCollectionSession(
            collection_code="DOC-COL-2026-0001",
            import_file_id=file.import_file_id,
            import_file_code=file.import_file_code,
            status="DRAFT",
            notes="Initial collection notes",
        )
        db_session.add(orig_session)
        db_session.commit()

        # Create existing SmartTask for Step 10
        smart_task = SmartTask(
            task_code="TSK-2026-1001",
            title=f"Collect and verify original documents (SH-04) - {file.import_file_code}",
            task_type="ORIGINAL_DOCS_RECEIPT",
            import_file_id=file.import_file_id,
            import_file_code=file.import_file_code,
            status="Pending",
            step_code="STEP_10",
        )
        db_session.add(smart_task)
        db_session.commit()

        # Mark request as sent
        mark_req = MarkSupplierRequestSentRequest(
            import_file_id=file.import_file_id,
            sent_date="2026-11-18",
            sent_method="Email",
            due_date="2026-11-25",
            recipient_email="zhang.wei@globaltech-cn.com",
            notes="Sent via official export email box with high priority flag",
            supplier_responded=False,
        )
        status_res = mark_supplier_request_sent_service(db_session, mark_req, user="LogisticsOfficer")

        assert status_res.request_sent is True
        assert status_res.sent_date == "2026-11-18"
        assert status_res.sent_method == "Email"
        assert status_res.due_date == "2026-11-25"
        assert status_res.supplier_responded is False
        assert status_res.has_letter is True
        assert status_res.letter_id is not None

        # Verify linked SmartTask was updated with sent date and due date
        db_session.refresh(smart_task)
        assert smart_task.reminder_date == "2026-11-18"
        assert smart_task.due_date == "2026-11-25"
        assert smart_task.status == "In Progress"
        assert "Supplier Request: Sent 2026-11-18 via Email" in smart_task.notes

        # Verify OriginalDocumentsCollectionSession shows request sent details
        db_session.refresh(orig_session)
        assert "Supplier Request Letter: Sent on 2026-11-18 via Email" in orig_session.notes

        # Verify OriginalDocumentsCollectionService response enrichment
        col_res = OriginalDocumentsCollectionService.get_session_by_file(db_session, file.import_file_id)
        assert col_res.supplier_request_sent is True
        assert col_res.supplier_request_sent_date == "2026-11-18"
        assert col_res.supplier_request_sent_method == "Email"
        assert col_res.supplier_responded is False
        assert col_res.supplier_request_letter_code is not None

        # Now mark supplier as responded
        mark_responded = MarkSupplierRequestSentRequest(
            import_file_id=file.import_file_id,
            sent_date="2026-11-18",
            sent_method="Email",
            due_date="2026-11-25",
            recipient_email="zhang.wei@globaltech-cn.com",
            supplier_responded=True,
            response_date="2026-11-20",
            response_notes="Supplier confirmed CargoX envelope uploaded and DHL courier dispatched AWB: DHL-99881122",
        )
        status_resp = mark_supplier_request_sent_service(db_session, mark_responded, user="LogisticsOfficer")
        assert status_resp.supplier_responded is True
        assert status_resp.response_date == "2026-11-20"
        assert "DHL-99881122" in status_resp.response_notes

        col_res_resp = OriginalDocumentsCollectionService.get_session_by_file(db_session, file.import_file_id)
        assert col_res_resp.supplier_responded is True
        assert col_res_resp.supplier_response_date == "2026-11-20"
