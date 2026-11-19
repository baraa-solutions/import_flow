"""
tests/unit/test_wp2c2_coo_request_task.py
Unit tests for WP-2C-2: Proactive Certificate of Origin Request & Tracking Engine.
"""
import json
from datetime import date, datetime, timedelta
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from database.database import Base
from modules.import_files.model import ImportFile
from modules.suppliers.model import Supplier
from modules.import_companies.model import ImportCompany
from modules.import_requirements.model import ImportRequirementAssessment
from modules.freight_booking.model import ShipmentBooking
from modules.import_documentation.model import (
    DraftBLReviewSession,
    CertificateOfOriginReviewSession,
)
from modules.smart_tasks.model import SmartTask
from modules.formal_letters.model import FormalLetterRecord
from modules.import_documentation.coo_request_task import (
    on_draft_bl_approved,
    coo_request_reminder,
    close_coo_request_if_received,
    render_coo_supplier_request_letter,
    mark_coo_request_sent,
)
from modules.formal_letters.coo_request_template import render_supplier_coo_request


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()

    # Seed Company & Supplier (Reference shipment: SCAS & Suzhou Yuheng Textile)
    company = ImportCompany(
        company_id=1,
        importer_name="SCAS FOR CONSTRUCTION AND FINISHING / سكاس للتشييد والبناء والتشطيبات",
        vat_id="100-200-300",
        importer_id="IMP-EG-100200",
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
        email="export@yuheng-textile.com",
        contact_person="Michael Chen",
        is_active=True,
    )
    session.add_all([company, supplier])
    session.commit()

    yield session
    session.close()


def test_approving_draft_bl_opens_exactly_one_task(db_session):
    """Test 1: Approving the draft B/L opens exactly one proactive COO smart task."""
    file = ImportFile(
        import_file_id=101,
        import_file_code="IMP-2026-0001",
        company_id=1,
        company_name="SCAS FOR CONSTRUCTION AND FINISHING",
        supplier_id=1,
        supplier_name="Suzhou Yuheng Textile Co., Ltd.",
        acid_number="5281534391025810014",
        po_number="PO-2026-01",
        pi_number="YH20260901-3",
        status="Under Review",
        is_active=True,
    )
    assessment = ImportRequirementAssessment(
        assessment_id=1,
        assessment_code="BP011-2026-0001",
        import_file_id=101,
        import_file_code="IMP-2026-0001",
        coo_required=True,
        is_active=True,
    )
    booking = ShipmentBooking(
        booking_id=1,
        booking_code="BKG-2026-0001",
        import_file_id=101,
        booking_confirmation_no="BKG-NBCY2609067",
        etd=datetime(2026, 10, 20, 10, 0),
        vessel_name="EVER GIVEN",
        voyage_number="045E",
    )
    db_session.add_all([file, assessment, booking])
    db_session.commit()

    # Draft B/L Review Session approved on 2026-10-01
    review = DraftBLReviewSession(
        bl_review_id=1,
        bl_review_code="BL-REV-001",
        import_file_id=101,
        draft_bl_number="NBCY2609067",
        approved_at=datetime(2026, 10, 1, 14, 0),
        approved_by="Compliance Officer",
        stage="Stage 5: Final",
        status="APPROVED",
    )
    db_session.add(review)
    db_session.commit()

    task = on_draft_bl_approved(db_session, review, today=date(2026, 10, 1))
    assert task is not None
    assert task.import_file_id == 101
    assert task.step_code == "STEP_08_COO"
    assert task.priority == "High"
    assert task.status == "Pending"
    assert "NBCY2609067" in task.description
    assert "5281534391025810014" in task.description

    # Due date: min(2026-10-01 + 2 days, 2026-10-20 - 3 days) = min(2026-10-03, 2026-10-17) = 2026-10-03
    assert task.due_date == "2026-10-03"

    # Assert exactly 1 task exists in database
    all_tasks = db_session.query(SmartTask).filter(SmartTask.import_file_id == 101).all()
    assert len(all_tasks) == 1


def test_approving_twice_does_not_duplicate(db_session):
    """Test 2: Re-approving after a revised draft B/L updates notes and does not duplicate."""
    file = ImportFile(
        import_file_id=102,
        import_file_code="IMP-2026-0002",
        company_id=1,
        company_name="SCAS FOR CONSTRUCTION AND FINISHING",
        supplier_id=1,
        supplier_name="Suzhou Yuheng Textile Co., Ltd.",
        acid_number="5281534391025810014",
        status="Under Review",
        is_active=True,
    )
    assessment = ImportRequirementAssessment(
        assessment_id=2,
        assessment_code="BP011-2026-0002",
        import_file_id=102,
        coo_required=True,
        is_active=True,
    )
    db_session.add_all([file, assessment])
    db_session.commit()

    review_v1 = DraftBLReviewSession(
        bl_review_id=2,
        bl_review_code="BL-REV-002",
        import_file_id=102,
        draft_bl_number="NBCY2609067",
        approved_at=datetime(2026, 10, 1, 10, 0),
    )
    task1 = on_draft_bl_approved(db_session, review_v1, today=date(2026, 10, 1))
    assert task1 is not None

    # Second approval (e.g. revised draft B/L version 2 on 2026-10-03)
    review_v2 = DraftBLReviewSession(
        bl_review_id=3,
        bl_review_code="BL-REV-003",
        import_file_id=102,
        draft_bl_number="NBCY2609067-REV",
        approved_at=datetime(2026, 10, 3, 11, 0),
    )
    task2 = on_draft_bl_approved(db_session, review_v2, today=date(2026, 10, 3))

    assert task2 is not None
    assert task2.task_id == task1.task_id

    # SmartTask count in database is strictly 1
    tasks = db_session.query(SmartTask).filter(SmartTask.import_file_id == 102).all()
    assert len(tasks) == 1
    assert "Draft B/L Re-Approved" in task2.notes


def test_coo_required_false_opens_nothing(db_session):
    """Test 3: If ImportRequirementAssessment says coo_required is False, do nothing."""
    file = ImportFile(
        import_file_id=103,
        import_file_code="IMP-2026-0003",
        company_id=1,
        company_name="SCAS FOR CONSTRUCTION AND FINISHING",
        supplier_id=1,
        supplier_name="Suzhou Yuheng Textile Co., Ltd.",
        status="Under Review",
        is_active=True,
    )
    assessment = ImportRequirementAssessment(
        assessment_id=3,
        assessment_code="BP011-2026-0003",
        import_file_id=103,
        coo_required=False,
        is_active=True,
    )
    db_session.add_all([file, assessment])
    db_session.commit()

    review = DraftBLReviewSession(
        bl_review_id=4,
        bl_review_code="BL-REV-004",
        import_file_id=103,
        draft_bl_number="NBCY2609067",
        approved_at=datetime(2026, 10, 1, 10, 0),
    )
    result = on_draft_bl_approved(db_session, review, today=date(2026, 10, 1))

    assert result is None
    tasks = db_session.query(SmartTask).filter(SmartTask.import_file_id == 103).all()
    assert len(tasks) == 0


def test_unknown_requirement_opens_flagged_task(db_session):
    """Test 4: When requirement is unknown (no assessment), opens a flagged task."""
    file = ImportFile(
        import_file_id=104,
        import_file_code="IMP-2026-0004",
        company_id=1,
        company_name="SCAS FOR CONSTRUCTION AND FINISHING",
        supplier_id=1,
        supplier_name="Suzhou Yuheng Textile Co., Ltd.",
        status="Under Review",
        is_active=True,
    )
    db_session.add(file)
    db_session.commit()

    # Note: NO ImportRequirementAssessment created for file 104
    review = DraftBLReviewSession(
        bl_review_id=5,
        bl_review_code="BL-REV-005",
        import_file_id=104,
        draft_bl_number="NBCY2609067",
        approved_at=datetime(2026, 10, 1, 10, 0),
    )
    task = on_draft_bl_approved(db_session, review, today=date(2026, 10, 1))

    assert task is not None
    assert task.import_file_id == 104
    assert "confirm whether a coo is required" in task.title.lower()
    assert "confirm whether a certificate of origin is required" in task.description.lower()
    assert "confirm whether a coo is required" in task.notes.lower()


def test_on_board_date_already_passed_opens_nothing(db_session):
    """Test 5: If the on-board date already passed, do not open the proactive task."""
    file = ImportFile(
        import_file_id=105,
        import_file_code="IMP-2026-0005",
        company_id=1,
        company_name="SCAS FOR CONSTRUCTION AND FINISHING",
        supplier_id=1,
        supplier_name="Suzhou Yuheng Textile Co., Ltd.",
        is_active=True,
    )
    assessment = ImportRequirementAssessment(
        assessment_id=5,
        assessment_code="BP011-2026-0005",
        import_file_id=105,
        coo_required=True,
        is_active=True,
    )
    booking = ShipmentBooking(
        booking_id=5,
        booking_code="BKG-2026-0005",
        import_file_id=105,
        booking_confirmation_no="BKG-CONF-005",
        shipped_on_board_date=date(2026, 10, 14),
    )
    db_session.add_all([file, assessment, booking])
    db_session.commit()

    review = DraftBLReviewSession(
        bl_review_id=6,
        bl_review_code="BL-REV-006",
        import_file_id=105,
        draft_bl_number="NBCY2609067",
        approved_at=datetime(2026, 10, 20, 10, 0),
    )

    # Calling today=2026-10-20, on-board date was 2026-10-14 (already passed)
    res = on_draft_bl_approved(db_session, review, today=date(2026, 10, 20))
    assert res is None

    tasks = db_session.query(SmartTask).filter(SmartTask.import_file_id == 105).all()
    assert len(tasks) == 0


def test_reminder_fires_within_3_days_of_etd_and_not_before(db_session):
    """Test 6: Reminder fires within setting window (3 days before ETD) and not before."""
    file = ImportFile(
        import_file_id=106,
        import_file_code="IMP-2026-0006",
        company_id=1,
        company_name="SCAS FOR CONSTRUCTION AND FINISHING",
        supplier_id=1,
        supplier_name="Suzhou Yuheng Textile Co., Ltd.",
        is_active=True,
    )
    # Booking with ETD = 2026-10-15
    booking = ShipmentBooking(
        booking_id=6,
        booking_code="BKG-2026-0006",
        import_file_id=106,
        booking_confirmation_no="BKG-CONF-006",
        etd=datetime(2026, 10, 15, 8, 0),
    )
    task = SmartTask(
        task_code="TSK-COO-006",
        title="Request certificate of origin from supplier",
        task_type="System Generated",
        step_code="STEP_08_COO",
        reminder_type="COO Request",
        import_file_id=106,
        status="Pending",
        due_date="2026-10-05",
        is_active=True,
    )
    db_session.add_all([file, booking, task])
    db_session.commit()

    # Day 1: 2026-10-10 (5 days before ETD) -> Must NOT fire
    rem_10 = coo_request_reminder(db_session, 106, today=date(2026, 10, 10))
    assert rem_10 is None

    # Day 2: 2026-10-11 (4 days before ETD) -> Must NOT fire
    rem_11 = coo_request_reminder(db_session, 106, today=date(2026, 10, 11))
    assert rem_11 is None

    # Day 3: 2026-10-12 (3 days before ETD) -> MUST FIRE
    rem_12 = coo_request_reminder(db_session, 106, today=date(2026, 10, 12))
    assert rem_12 is not None
    assert rem_12["code"] == "COO_REQUEST_OVERDUE"
    assert rem_12["severity"] == "WARNING"
    assert rem_12["days_until_etd"] == 3
    assert rem_12["task_id"] == task.task_id

    # Day 4: 2026-10-14 (1 day before ETD) -> MUST FIRE
    rem_14 = coo_request_reminder(db_session, 106, today=date(2026, 10, 14))
    assert rem_14 is not None
    assert rem_14["code"] == "COO_REQUEST_OVERDUE"
    assert rem_14["days_until_etd"] == 1


def test_receiving_coo_closes_task(db_session):
    """Test 7: Recording the certificate number auto-closes the proactive task."""
    file = ImportFile(
        import_file_id=107,
        import_file_code="IMP-2026-0007",
        company_id=1,
        company_name="SCAS FOR CONSTRUCTION AND FINISHING",
        supplier_id=1,
        supplier_name="Suzhou Yuheng Textile Co., Ltd.",
        is_active=True,
    )
    task = SmartTask(
        task_code="TSK-COO-007",
        title="Request certificate of origin from supplier",
        task_type="System Generated",
        step_code="STEP_08_COO",
        reminder_type="COO Request",
        import_file_id=107,
        status="Pending",
        is_active=True,
    )
    db_session.add_all([file, task])
    db_session.commit()

    # COO Review session with real reference certificate number
    coo_session = CertificateOfOriginReviewSession(
        coo_review_id=1,
        coo_review_code="COO-REV-001",
        import_file_id=107,
        certificate_type="Standard COO",
        certificate_number="26C314120383/00002",
        exporter_name="Suzhou Yuheng Textile Co., Ltd.",
        importer_name="SCAS FOR CONSTRUCTION AND FINISHING",
        country_of_origin="China",
        status="Approved",
    )
    db_session.add(coo_session)
    db_session.commit()

    closed = close_coo_request_if_received(db_session, coo_session)
    assert closed == 1

    db_session.refresh(task)
    assert task.status == "Completed"
    assert task.is_auto_closed is True
    assert "26C314120383/00002" in task.notes


def test_letter_renders_with_real_reference_data_and_missing_acid(db_session):
    """Test 8: Template renders with real reference data and handles missing ACID without crash."""
    # 1. Real reference data test
    ref_data = {
        "current_date": "2026-10-02",
        "import_file_id": 108,
        "import_file_code": "IMP-2026-0008",
        "draft_bl_number": "NBCY2609067",
        "supplier_name": "Suzhou Yuheng Textile Co., Ltd.",
        "supplier_contact": "Export Operations Manager",
        "supplier_email": "export@yuheng.com",
        "consignee_name": "SCAS FOR CONSTRUCTION AND FINISHING / سكاس للتشييد والبناء والتشطيبات",
        "importer_tax_id": "100-200-300",
        "acid_number": "5281534391025810014",
        "invoice_number": "YH20260901-3",
        "invoice_date": "2026-09-01",
        "invoice_amount": "USD 39,820",
        "po_and_pi_numbers": "PO-1001 / PI: YH20260901-3",
        "goods_description": "100% Polyester Printed Woven Fabric",
        "hs_code": "5602",
        "packages_count_and_type": "180 cartons (1,800 pcs)",
        "gross_weight_kg": "12,840 kg",
        "net_weight_kg": "12,480 kg",
        "measurement_cbm": "60 CBM",
        "vessel_name": "EVER GIVEN",
        "voyage_number": "045E",
        "port_of_loading": "Shanghai Port, China",
        "port_of_discharge": "El Dekheila Port, Alexandria, Egypt",
        "etd_date": "2026-10-14",
    }

    rendered = render_supplier_coo_request(ref_data, include_arabic_copy=True)
    body = rendered["letter_body"]

    # Verify key shipment elements appear
    assert "5281534391025810014" in body
    assert "NBCY2609067" in body
    assert "Suzhou Yuheng Textile Co., Ltd." in body
    assert "SCAS FOR CONSTRUCTION AND FINISHING" in body
    assert "12,840 kg" in body
    assert "180 cartons" in body
    assert "5602" in body

    # Verify critical business rules in English and Arabic
    assert "BEFORE VESSEL SAILS" in body
    assert "NO RETROSPECTIVE ISSUANCE" in body
    assert "MANDATORY INCLUSION OF 19-DIGIT ACID NUMBER" in body
    assert "النسخة العربية للسجلات والتوثيق الداخلي" in body
    assert "قبل تاريخ إبحار السفينة" in body
    assert "دون أي تأشير بأثر رجعي" in body

    # Verify mailto link
    assert rendered["mailto_link"].startswith("mailto:export@yuheng.com?")
    assert "NBCY2609067" in rendered["mailto_link"]

    # 2. Missing ACID test (must never crash with KeyError or None)
    missing_acid_data = dict(ref_data)
    missing_acid_data["acid_number"] = None
    rendered_no_acid = render_supplier_coo_request(missing_acid_data, include_arabic_copy=True)
    assert "[ACID PENDING / NOT APPLICABLE]" in rendered_no_acid["letter_body"]
    assert "[رقم ACID قيد الاستخراج / غير متوفر]" in rendered_no_acid["letter_body"]

    empty_acid_data = dict(ref_data)
    empty_acid_data["acid_number"] = ""
    rendered_empty_acid = render_supplier_coo_request(empty_acid_data, include_arabic_copy=True)
    assert "[ACID PENDING / NOT APPLICABLE]" in rendered_empty_acid["letter_body"]


def test_mark_as_sent_stores_date(db_session):
    """Test 9: mark_coo_request_sent stores sent date on the SmartTask and in formal_letters_history."""
    file = ImportFile(
        import_file_id=109,
        import_file_code="IMP-2026-0009",
        company_id=1,
        company_name="SCAS FOR CONSTRUCTION AND FINISHING",
        supplier_id=1,
        supplier_name="Suzhou Yuheng Textile Co., Ltd.",
        acid_number="5281534391025810014",
        is_active=True,
    )
    task = SmartTask(
        task_code="TSK-COO-009",
        title="Request certificate of origin from supplier",
        task_type="System Generated",
        step_code="STEP_08_COO",
        reminder_type="COO Request",
        import_file_id=109,
        status="Pending",
        due_date="2026-10-08",
        is_active=True,
    )
    db_session.add_all([file, task])
    db_session.commit()

    res = mark_coo_request_sent(
        db_session,
        import_file_id=109,
        sent_date="2026-10-05",
        sent_method="Email",
        recipient_email="export@yuheng.com",
        notes="Official request sent with approved draft B/L attached",
        user="Operations Officer",
    )

    assert res["success"] is True
    assert res["sent_date"] == "2026-10-05"
    assert res["sent_method"] == "Email"

    # Verify SmartTask was updated
    db_session.refresh(task)
    assert task.status == "In Progress"
    assert task.reminder_date == "2026-10-05"
    assert "[Supplier Request: Sent 2026-10-05 via Email]" in task.notes

    # Verify FormalLetterRecord was written to formal_letters_history
    letter = (
        db_session.query(FormalLetterRecord)
        .filter(
            FormalLetterRecord.import_file_id == 109,
            FormalLetterRecord.template_type == "supplier_coo_request",
        )
        .first()
    )
    assert letter is not None
    assert letter.template_type == "supplier_coo_request"
    assert "طلب إصدار شهادة المنشأ" in letter.letter_title_ar

    tracking = json.loads(letter.notes)
    assert tracking["sent_date"] == "2026-10-05"
    assert tracking["sent_method"] == "Email"
    assert tracking["recipient_email"] == "export@yuheng.com"
    assert tracking["updated_by"] == "Operations Officer"
