"""
End-to-End Reference Shipment Dry-Run Test for Batch 2:
- Document sequence & B/L on-board date
- Proactive COO request smart task upon Draft B/L approval
- Supplier formal-letter rendering
- Retrospective COO notice (INFO only, non-blocking) & auto-closing of task
- Bank Form 4 sequence validation (Normal after on-board, Warning if before final docs)
"""

from datetime import date, datetime, timezone
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from database.database import Base
from modules.import_files.model import ImportFile
from modules.freight_booking.model import ShipmentBooking
from modules.import_documentation.model import (
    DraftBLReviewSession,
    CertificateOfOriginReviewSession,
)
from modules.docs_customs_approval.model import DocsCustomsApprovalSession
from modules.smart_tasks.model import SmartTask
from modules.import_requirements.model import ImportRequirementAssessment
from modules.suppliers.model import Supplier
from modules.import_companies.model import ImportCompany

from modules.import_documentation.coo_sequence_rules import (
    detect_retrospective_issuance,
    validate_coo_date_sequence,
    match_hs_heading,
)
from modules.import_documentation.coo_request_task import (
    on_draft_bl_approved,
    close_coo_request_if_received,
    render_coo_supplier_request_letter,
)
from modules.bank_form4.sequence_rules import (
    validate_form4_sequence,
    build_form4_timeline,
)


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    session = SessionLocal()

    # Seed Company & Supplier for Foreign Request Letter Rendering
    company = ImportCompany(
        company_id=1,
        importer_name="SCAS FOR CONSTRUCTION AND FINISHING / سكاس للتشييد والبناء والتشطيبات",
        vat_id="528153439",
        importer_id="IMP-EG-SCAS",
        address="6th of October City, Giza, Egypt",
        country="Egypt",
        is_active=True,
    )
    supplier = Supplier(
        supplier_id=1,
        supplier_code="SUP-YUHENG",
        company_name="Suzhou Yuheng Textile Co., Ltd.",
        supplier_type="Manufacturer",
        registration_type="Factory",
        foreign_exporter_id="EXP-CN-YUHENG-01",
        foreign_exporter_country="China",
        foreign_exporter_country_code="CN",
        address="Suzhou, Jiangsu, China",
        email="export@yuhengtextile.cn",
        contact_person="Michael Chen",
        is_active=True,
    )
    session.add_all([company, supplier])
    session.commit()

    try:
        yield session
    finally:
        session.close()


def test_reference_shipment_end_to_end_flow(db_session: Session):
    # ── 1. Setup Reference Shipment Entities ────────────────────────────────────
    import_file = ImportFile(
        import_file_id=101,
        import_file_code="IF-2026-REF01",
        company_id=1,
        company_name="SCAS FOR CONSTRUCTION AND FINISHING",
        supplier_id=1,
        supplier_name="Suzhou Yuheng Textile Co., Ltd.",
        acid_number="5281534391025810014",
        po_number="YH20260901-3",
        pi_number="YH20260901-3",
        status="ACTIVE",
        is_active=True,
    )
    assessment = ImportRequirementAssessment(
        assessment_id=1,
        assessment_code="BP011-2026-0001",
        import_file_id=101,
        import_file_code="IF-2026-REF01",
        coo_required=True,
        is_active=True,
    )
    booking = ShipmentBooking(
        booking_id=1,
        booking_code="BK-2026-REF01",
        import_file_id=101,
        booking_confirmation_no="NBCY2609067",
        shipping_line_name="Ocean Network Express",
        vessel_name="EVER GIVEN",
        voyage_number="042E",
        pol_name="CNSHG",
        pod_name="EGPSD",
        shipped_on_board_date=date(2026, 10, 14),
        etd=datetime(2026, 10, 14, 10, 0),
        is_active=True,
    )
    db_session.add_all([import_file, assessment, booking])
    db_session.commit()

    # Draft B/L Session
    bl_session = DraftBLReviewSession(
        bl_review_id=1,
        bl_review_code="BLR-2026-REF01",
        import_file_id=101,
        booking_id=1,
        draft_bl_number="NBCY2609067",
        vessel_name="EVER GIVEN",
        voyage_number="042E",
        shipped_on_board_date=date(2026, 10, 14),
        bl_issue_date=date(2026, 10, 14),
        bl_issue_place="Shanghai",
        pre_carriage_by="",
        final_destination="Cairo Dry Port",
        stage="Stage 5: Final",
        status="APPROVED",
        importer_approval_status="Approved",
        broker_approval_status="Approved",
        approved_at=datetime(2026, 10, 2, 10, 0),
        approved_by="Eng. Sorour & Broker Aly",
        is_active=True,
    )
    db_session.add(bl_session)
    db_session.commit()

    # ── 2. Test Proactive COO Task Trigger ───────────────────────────────────────
    task = on_draft_bl_approved(db_session, bl_session, today=date(2026, 10, 2))
    assert task is not None
    assert task.import_file_id == 101
    assert task.step_code == "STEP_08_COO"
    assert task.status == "Pending"
    assert task.priority == "High"
    assert "NBCY2609067" in task.description
    assert "5281534391025810014" in task.description

    # Due date: min(2026-10-02 + 2 days, 2026-10-14 - 3 days) = min(2026-10-04, 2026-10-11) = 2026-10-04
    assert task.due_date == "2026-10-04"

    # Verify letter rendering with reference shipment data
    letter_result = render_coo_supplier_request_letter(
        db_session,
        import_file_id=101,
    )
    assert letter_result is not None
    letter_text = letter_result["letter_body"]
    assert "Suzhou Yuheng Textile Co., Ltd." in letter_text
    assert "YH20260901-3" in letter_text
    assert "NBCY2609067" in letter_text
    assert "Draft Bill of Lading" in letter_text

    # ── 3. Test Reference COO Analysis & Retrospective Notice ───────────────────
    # COO issued: 2026-10-22 (after sailing on-board date 2026-10-14)
    # Exporter declaration date: 2026-10-21 (after invoice 2026-09-01)
    # HS heading: 5602
    retro_res = detect_retrospective_issuance(
        raw_text="CCPIT CERTIFICATE OF ORIGIN ... ISSUED RETROSPECTIVELY ...",
        issue_date=date(2026, 10, 22),
        on_board_date=date(2026, 10, 14),
        certificate_type="Standard",
    )
    assert retro_res["is_issued_retrospectively"] is True
    retrospective_finding = retro_res["finding"]
    assert retrospective_finding is not None
    assert retrospective_finding["code"] == "COO_ISSUED_RETROSPECTIVELY"
    # STRICT BUSINESS DECISION: MUST BE INFO ONLY, NEVER BLOCKER OR WARNING
    assert retrospective_finding["severity"] == "INFO"
    assert "تقبل الجمارك ذلك بشكل عام" in retrospective_finding["message_ar"]
    assert "Customs generally accepts this" in retrospective_finding["message_en"]

    # Validate C4 Box 11 & Box 12 Sequence:
    # invoice_date (2026-09-01) <= declaration_date (2026-10-21) <= cert_date (2026-10-22)
    seq_findings = validate_coo_date_sequence(
        invoice_date=date(2026, 9, 1),
        exporter_declaration_date=date(2026, 10, 21),
        certification_date=date(2026, 10, 22),
    )
    # Sequence is valid -> Zero warnings
    assert len(seq_findings) == 0

    # Also test an invalid sequence (e.g. invoice after declaration) triggers WARNING
    inv_after_decl_findings = validate_coo_date_sequence(
        invoice_date=date(2026, 10, 25),
        exporter_declaration_date=date(2026, 10, 21),
        certification_date=date(2026, 10, 22),
    )
    assert len(inv_after_decl_findings) >= 1
    assert any(f["code"] == "COO_DECLARATION_BEFORE_INVOICE" and f["severity"] == "WARNING" for f in inv_after_decl_findings)

    # Validate 4-digit HS heading match:
    # Reference COO has heading 5602, Invoice/Item has 5602.10.00.00
    assert match_hs_heading("5602", "5602.10.00.00")[0] is True
    assert match_hs_heading("5602", "5602")[0] is True
    assert match_hs_heading("5602", "3926.90.99.00")[0] is False

    # Close task when COO is received
    coo_session = CertificateOfOriginReviewSession(
        coo_review_code="COO-2026-REF01",
        import_file_id=101,
        certificate_type="Standard",
        certificate_number="26C314120383/00002",
        serial_number="CCPIT3142600038374",
        exporter_name="Suzhou Yuheng Textile Co., Ltd.",
        importer_name="SCAS FOR CONSTRUCTION AND FINISHING",
        country_of_origin="China",
        destination_country="Egypt",
        invoice_number="YH20260901-3",
        invoice_date=date(2026, 9, 1),
        exporter_declaration_place="Suzhou",
        exporter_declaration_date=date(2026, 10, 21),
        certifying_authority_place="Suzhou",
        certification_date=date(2026, 10, 22),
        hs_code="5602",
        gross_weight_kg=12840.0,
        packages_count=180,
        acid_number="5281534391025810014",
        is_issued_retrospectively=True,
        raw_input_text="ISSUED RETROSPECTIVELY",
        status="Certified",
        is_active=True,
    )
    db_session.add(coo_session)
    db_session.commit()

    closed_count = close_coo_request_if_received(
        db_session,
        coo_session,
    )
    assert closed_count == 1
    db_session.refresh(task)
    assert task.status == "Completed"
    assert task.is_auto_closed is True
    assert "26C314120383/00002" in task.notes

    # ── 4. Test Bank Form 4 Sequence ───────────────────────────────────────────
    # Reference Form 4:
    # Form 4 540024412600076900 issued 2026-11-09 (after on-board 2026-10-14).
    # Setup final shipping documents approval session (approved on 2026-10-25)
    approval_session = DocsCustomsApprovalSession(
        session_code="DCA-2026-REF01",
        import_file_id=101,
        overall_status="Approved",
        commercial_signoff_date=date(2026, 10, 25),
        customs_signoff_date=date(2026, 10, 25),
        is_active=True,
    )
    db_session.add(approval_session)
    db_session.commit()

    # Normal case: Form 4 issued 2026-11-09 after final docs 2026-10-25 and on-board 2026-10-14
    normal_findings = validate_form4_sequence(
        form4_issue_date=date(2026, 11, 9),
        docs_approval_date=date(2026, 10, 25),
        on_board_date=date(2026, 10, 14),
    )
    # STRICT BUSINESS DECISION: Form 4 after on-board date is NORMAL. Zero warnings!
    assert len(normal_findings) == 0

    # Check timeline construction via DB resolution
    timeline = build_form4_timeline(
        db=db_session,
        import_file_id=101,
        form4_issue_date=date(2026, 11, 9),
    )
    assert timeline["is_valid_sequence"] is True
    assert timeline["on_board_date"] == "2026-10-14"
    assert timeline["docs_approval_date"] == "2026-10-25"
    assert timeline["form4_issue_date"] == "2026-11-09"

    # Abnormal case: Form 4 issue date BEFORE final documents approval date
    # (e.g., bank issued Form 4 on 2026-10-10 before docs approved on 2026-10-25)
    abnormal_findings = validate_form4_sequence(
        form4_issue_date=date(2026, 10, 10),
        docs_approval_date=date(2026, 10, 25),
        on_board_date=date(2026, 10, 14),
    )
    assert len(abnormal_findings) == 1
    abn_finding = abnormal_findings[0]
    assert abn_finding["issue_code"] == "FORM4_BEFORE_FINAL_DOCS"
    assert abn_finding["severity"] == "WARNING"
    assert "سابق لتاريخ اعتماد المستندات النهائية" in abn_finding["message_ar"]
