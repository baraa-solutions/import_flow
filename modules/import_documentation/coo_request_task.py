"""
modules/import_documentation/coo_request_task.py
WP-2C-2: Proactive Certificate of Origin (COO) Request & Tracking Engine.

Owns:
1. on_draft_bl_approved: Opens a smart task for foreign supplier COO issuance upon draft B/L approval.
2. coo_request_reminder: Pure function watchdog returning warning COO_REQUEST_OVERDUE if unfulfilled near ETD.
3. close_coo_request_if_received: Closes the proactive task once a certificate number is recorded.
4. render_coo_supplier_request_letter: Renders formal letter / email with copy-ready body & mailto link.
5. mark_coo_request_sent: Stores sent date on the SmartTask and in formal_letters_history.
"""
from __future__ import annotations

import json
import logging
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import or_
from sqlalchemy.orm import Session

from modules.common.doc_sequence import resolve_etd, resolve_on_board_date, _to_date
from modules.common.system_parameters import get_float_parameter
from modules.common.sequence_generator import next_yearly_code
from modules.smart_tasks.model import SmartTask
from modules.smart_tasks.schemas import SmartTaskCreate
from modules.smart_tasks.service import create_task_service
from modules.import_files.model import ImportFile
from modules.import_requirements.model import ImportRequirementAssessment
from modules.import_documentation.model import (
    DraftBLReviewSession,
    CertificateOfOriginReviewSession,
)
from modules.freight_booking.model import ShipmentBooking
from modules.suppliers.model import Supplier
from modules.import_companies.model import ImportCompany
from modules.formal_letters.model import FormalLetterRecord
from modules.formal_letters.coo_request_template import (
    TEMPLATE_META,
    render_supplier_coo_request,
)

logger = logging.getLogger(__name__)

# System parameter keys & defaults
PARAM_COO_DUE_DAYS_AFTER_APPROVAL = "COO_REQUEST_DUE_DAYS_AFTER_APPROVAL"
DEFAULT_COO_DUE_DAYS_AFTER_APPROVAL = 2.0

PARAM_COO_DUE_DAYS_BEFORE_ETD = "COO_REQUEST_DUE_DAYS_BEFORE_ETD"
DEFAULT_COO_DUE_DAYS_BEFORE_ETD = 3.0

PARAM_COO_REMINDER_DAYS_BEFORE_ETD = "COO_REQUEST_REMINDER_DAYS_BEFORE_ETD"
DEFAULT_COO_REMINDER_DAYS_BEFORE_ETD = 3.0

COO_TASK_STEP_CODE = "STEP_08_COO"
COO_TASK_REMINDER_TYPE = "COO Request"


def _is_coo_task(task: SmartTask) -> bool:
    """Helper to detect if a SmartTask represents a COO supplier request."""
    if task.step_code == COO_TASK_STEP_CODE:
        return True
    if task.reminder_type == COO_TASK_REMINDER_TYPE:
        return True
    title = (task.title or "").lower()
    notes = (task.notes or "").lower()
    return "certificate of origin" in title or "coo_request" in notes or "شهادة المنشأ" in title


def _get_open_coo_task(db: Session, import_file_id: int) -> Optional[SmartTask]:
    """Finds an existing open (Pending / In Progress) COO request task for the import file."""
    tasks = (
        db.query(SmartTask)
        .filter(
            SmartTask.import_file_id == import_file_id,
            SmartTask.is_active == True,
            SmartTask.status.in_(["Pending", "In Progress"]),
        )
        .all()
    )
    for t in tasks:
        if _is_coo_task(t):
            return t
    return None


def on_draft_bl_approved(
    db: Session, review: Any, today: Optional[date] = None
) -> Optional[SmartTask]:
    """
    Hook invoked when a Draft B/L is approved (WP-2A / Stage 5 Final).
    Behavior:
    1. If ImportRequirementAssessment says coo_required is False: do nothing.
    2. If coo_required is True or unknown: open ONE smart task requesting the COO
       from the supplier before sailing, without retrospective effect.
       Unknown requirement -> open same task with flag 'confirm whether a COO is required'.
    3. If the on-board date already passed: do not open the task (retrospective INFO notice applies).
    4. Idempotent: if an open task exists, update its note instead of creating a duplicate.
    5. Due date: setting-controlled (default: min(approval date + 2 days, ETD minus 3 days);
       if ETD is missing, approval date + 2 days).
    """
    current_date = today or date.today()
    file_id = getattr(review, "import_file_id", None)
    if not file_id:
        logger.warning("on_draft_bl_approved called without a valid import_file_id in review")
        return None

    # 1. Check ImportRequirementAssessment
    assessment = (
        db.query(ImportRequirementAssessment)
        .filter(
            ImportRequirementAssessment.import_file_id == file_id,
            ImportRequirementAssessment.is_active == True,
        )
        .order_by(ImportRequirementAssessment.assessment_id.desc())
        .first()
    )

    is_unknown_requirement = False
    if assessment is not None:
        if assessment.coo_required is False:
            logger.info("Import file %s: COO is explicitly marked not required; skipping task", file_id)
            return None
        elif assessment.coo_required is True:
            is_unknown_requirement = False
        else:
            is_unknown_requirement = True
    else:
        # No assessment record exists -> requirement is unknown
        is_unknown_requirement = True

    # 2. Check On-Board Date (must not have already passed)
    on_board_date = resolve_on_board_date(db=db, import_file_id=file_id, review=review)
    if on_board_date is not None and on_board_date < current_date:
        logger.info(
            "Import file %s: on-board date %s is earlier than %s; skipping proactive COO task",
            file_id,
            on_board_date,
            current_date,
        )
        return None

    # 3. Resolve linked entities
    imp_file = db.query(ImportFile).filter(ImportFile.import_file_id == file_id).first()
    file_code = imp_file.import_file_code if imp_file else f"FILE-{file_id}"
    supplier_name = (
        (imp_file.supplier_name if imp_file else None)
        or getattr(review, "shipper_reg_id", None)
        or "Foreign Supplier"
    )
    draft_bl_number = getattr(review, "draft_bl_number", None) or "DRAFT-BL"
    acid_number = (
        (imp_file.acid_number if imp_file else None)
        or getattr(review, "acid_number", None)
        or ""
    )
    po_number = (imp_file.po_number if imp_file else None) or ""
    pi_number = (imp_file.pi_number if imp_file else None) or ""

    # Resolve ETD
    etd_raw = resolve_etd(db=db, import_file_id=file_id)
    if not etd_raw and hasattr(review, "etd"):
        etd_raw = getattr(review, "etd")
    etd_date = _to_date(etd_raw)
    etd_str = etd_date.isoformat() if etd_date else "TBA"

    # 4. Resolve approval date & calculate setting-controlled due date
    approval_dt = getattr(review, "approved_at", None)
    approval_date = _to_date(approval_dt) or current_date

    days_after_approval = int(
        get_float_parameter(db, PARAM_COO_DUE_DAYS_AFTER_APPROVAL, DEFAULT_COO_DUE_DAYS_AFTER_APPROVAL)
    )
    days_before_etd = int(
        get_float_parameter(db, PARAM_COO_DUE_DAYS_BEFORE_ETD, DEFAULT_COO_DUE_DAYS_BEFORE_ETD)
    )

    if etd_date is not None:
        target_etd_due = etd_date - timedelta(days=days_before_etd)
        target_approval_due = approval_date + timedelta(days=days_after_approval)
        due_date = min(target_approval_due, target_etd_due)
    else:
        due_date = approval_date + timedelta(days=days_after_approval)

    due_date_str = due_date.isoformat()

    # 5. Check idempotency: if an open task exists, update note instead of creating a duplicate
    existing_task = _get_open_coo_task(db, file_id)
    update_tag = (
        f"[Draft B/L Re-Approved on {approval_date.isoformat()}: BL {draft_bl_number}, "
        f"ETD: {etd_str}, Due: {due_date_str}]"
    )
    if existing_task:
        existing_task.notes = f"{existing_task.notes}\n{update_tag}" if existing_task.notes else update_tag
        existing_task.due_date = due_date_str
        existing_task.updated_at = datetime.now(timezone.utc)
        existing_task.updated_by = "Draft B/L Review Engine"
        db.commit()
        db.refresh(existing_task)
        logger.info("Updated existing COO request task %s for file %s", existing_task.task_code, file_id)
        return existing_task

    # 6. Compose new task fields
    flag_notice = " [confirm whether a COO is required]" if is_unknown_requirement else ""
    title = (
        f"Request certificate of origin from supplier, based on the approved draft B/L "
        f"(before sailing, no retrospective issuance){flag_notice}"
    )

    desc_lines = [
        f"The Draft B/L [{draft_bl_number}] for import file {file_code} has been officially approved.",
        f"Request the foreign supplier ({supplier_name}) to issue the Certificate of Origin (COO) "
        f"strictly BEFORE the vessel sails (ETD: {etd_str}), based on the approved draft B/L details, "
        f"without retrospective effect, and to include the 19-digit ACID number [{acid_number or 'N/A'}] "
        f"in the goods description.",
    ]
    if is_unknown_requirement:
        desc_lines.append("FLAG: Please confirm whether a Certificate of Origin is required for this shipment.")

    description = " ".join(desc_lines)
    notes_content = (
        f"File: {file_code} | Supplier: {supplier_name} | BL: {draft_bl_number} | "
        f"ACID: {acid_number or 'N/A'} | PO: {po_number or 'N/A'} | PI: {pi_number or 'N/A'} | ETD: {etd_str}"
    )
    if is_unknown_requirement:
        notes_content += " | FLAG: confirm whether a COO is required"

    schema = SmartTaskCreate(
        title=title,
        description=description,
        task_type="System Generated",
        import_file_id=file_id,
        import_file_code=file_code,
        phase_name="Phase 3: Booking & Doc Prep",
        assigned_user=(imp_file.owner if imp_file and imp_file.owner else "Logistics Officer"),
        priority="High",
        reminder_type=COO_TASK_REMINDER_TYPE,
        due_date=due_date_str,
        reminder_date=approval_date.isoformat(),
        status="Pending",
        notes=notes_content,
    )

    created_task = create_task_service(
        db,
        schema,
        user_name="Draft B/L Review Engine",
        step_code=COO_TASK_STEP_CODE,
        commit=True,
    )
    logger.info("Created proactive COO request task %s for import file %s", created_task.task_code, file_id)
    return created_task


def coo_request_reminder(
    db: Session, import_file_id: int, today: Optional[date] = None
) -> Optional[Dict[str, Any]]:
    """
    Pure function reminder / watchdog for proactive COO supplier request.
    Returns a light WARNING dictionary with code COO_REQUEST_OVERDUE when:
    - The task is open (Pending or In Progress).
    - No COO review session / certificate exists (or certificate_number is draft/empty).
    - ETD is within the setting window (default: 3 days).
    """
    current_date = today or date.today()

    # 1. Check open COO task
    open_task = _get_open_coo_task(db, import_file_id)
    if not open_task:
        return None

    # 2. Check if COO session / certificate already exists
    coo_session = (
        db.query(CertificateOfOriginReviewSession)
        .filter(
            CertificateOfOriginReviewSession.import_file_id == import_file_id,
            CertificateOfOriginReviewSession.is_active == True,
        )
        .order_by(CertificateOfOriginReviewSession.coo_review_id.desc())
        .first()
    )
    if coo_session:
        cert_no = getattr(coo_session, "certificate_number", None)
        if cert_no and cert_no not in ("DRAFT-COO", "N/A", ""):
            # COO certificate number already recorded
            return None

    # 3. Check ETD and reminder window
    etd_raw = resolve_etd(db=db, import_file_id=import_file_id)
    etd_date = _to_date(etd_raw)
    if not etd_date:
        return None

    window_days = int(
        get_float_parameter(
            db, PARAM_COO_REMINDER_DAYS_BEFORE_ETD, DEFAULT_COO_REMINDER_DAYS_BEFORE_ETD
        )
    )

    days_until_etd = (etd_date - current_date).days
    # Trigger reminder when within the window before ETD (0 <= days_until_etd <= window_days)
    if 0 <= days_until_etd <= window_days:
        return {
            "code": "COO_REQUEST_OVERDUE",
            "severity": "WARNING",
            "import_file_id": import_file_id,
            "days_until_etd": days_until_etd,
            "etd": etd_date.isoformat(),
            "task_id": open_task.task_id,
            "task_code": open_task.task_code,
            "message_en": (
                f"Certificate of origin request is pending supplier response. "
                f"ETD is in {days_until_etd} day(s) ({etd_date.isoformat()}). "
                f"Request COO before sailing to avoid retrospective issuance."
            ),
            "message_ar": (
                f"طلب شهادة المنشأ من المورد ما زال معلقاً. "
                f"تاريخ الإبحار المتوقع بعد {days_until_etd} يوم ({etd_date.isoformat()}). "
                f"يرجى استخراج شهادة المنشأ قبل إبحار السفينة تفادياً للإصدار بأثر رجعي."
            ),
        }

    return None


def close_coo_request_if_received(db: Session, coo_review_session: Any) -> int:
    """
    Hook called from the Certificate of Origin review save/certification path.
    Closes the proactive COO request task when a certificate number is recorded.
    If the certificate date is later than on-board, closes the task normally
    (leaving the INFO retrospective notice to WP-2C-1).
    """
    file_id = getattr(coo_review_session, "import_file_id", None)
    cert_no = getattr(coo_review_session, "certificate_number", None)

    if not file_id or not cert_no or cert_no in ("DRAFT-COO", "N/A", ""):
        return 0

    open_tasks = (
        db.query(SmartTask)
        .filter(
            SmartTask.import_file_id == file_id,
            SmartTask.is_active == True,
            SmartTask.status.in_(["Pending", "In Progress"]),
        )
        .all()
    )

    closed_count = 0
    tag = f"[Auto-closed: Certificate of Origin received with number {cert_no}]"
    now_utc = datetime.now(timezone.utc)

    for task in open_tasks:
        if _is_coo_task(task):
            task.status = "Completed"
            task.is_auto_closed = True
            task.notes = f"{task.notes}\n{tag}" if task.notes else tag
            task.updated_at = now_utc
            task.updated_by = "Certificate of Origin Review Engine"
            closed_count += 1

    if closed_count > 0:
        db.commit()
        logger.info(
            "Auto-closed %d COO request task(s) for import file %s upon receipt of cert %s",
            closed_count,
            file_id,
            cert_no,
        )

    return closed_count


def render_coo_supplier_request_letter(
    db: Session,
    import_file_id: int,
    custom_notes: Optional[str] = None,
    include_arabic_copy: bool = True,
) -> Dict[str, Any]:
    """
    Renders the formal letter & mailto link for requesting COO from the supplier,
    populated with real import file, booking, and draft B/L details.
    """
    imp_file = db.query(ImportFile).filter(ImportFile.import_file_id == import_file_id).first()
    company = (
        db.query(ImportCompany).filter(ImportCompany.company_id == imp_file.company_id).first()
        if imp_file and imp_file.company_id
        else None
    )
    supplier = (
        db.query(Supplier).filter(Supplier.supplier_id == imp_file.supplier_id).first()
        if imp_file and imp_file.supplier_id
        else None
    )
    booking = (
        db.query(ShipmentBooking)
        .filter(ShipmentBooking.import_file_id == import_file_id)
        .order_by(ShipmentBooking.booking_id.desc())
        .first()
    )
    bl_session = (
        db.query(DraftBLReviewSession)
        .filter(DraftBLReviewSession.import_file_id == import_file_id)
        .order_by(DraftBLReviewSession.bl_review_id.desc())
        .first()
    )

    # Extract clean parameters
    etd_raw = resolve_etd(db=db, import_file_id=import_file_id, booking=booking)
    etd_date = _to_date(etd_raw)
    etd_str = etd_date.isoformat() if etd_date else "Prior to Departure"

    draft_bl = (
        (bl_session.draft_bl_number if bl_session else None)
        or (imp_file.bl_number if imp_file else None)
        or "DRAFT-BL"
    )

    shipper = (
        (supplier.company_name if supplier else None)
        or (getattr(bl_session, "shipper_reg_id", None) if bl_session else None)
        or (imp_file.supplier_name if imp_file else "Foreign Exporter")
    )

    consignee = (
        (company.importer_name if company else None)
        or (imp_file.company_name if imp_file else "SCAS FOR CONSTRUCTION AND FINISHING")
    )

    tax_id = (company.vat_id or company.importer_id) if company else "Egyptian Tax Authority Registered"

    acid = (imp_file.acid_number if imp_file else None) or ""

    packages_cnt = getattr(bl_session, "packages_count", 0) if bl_session else 0
    packages_desc = f"{packages_cnt} cartons / packages" if packages_cnt else "As per Packing List"

    gw = getattr(bl_session, "gross_weight_kg", None) if bl_session else None
    gw_str = f"{gw:,.2f} kg" if gw else "As per Packing List"

    nw = getattr(bl_session, "net_weight_kg", None) if bl_session else None
    nw_str = f"{nw:,.2f} kg" if nw else "As per Packing List"

    cbm = getattr(bl_session, "measurement_cbm", None) if bl_session else None
    cbm_str = f"{cbm:,.2f} CBM" if cbm else "Standard CBM"

    vessel = (
        (bl_session.vessel_name if bl_session else None)
        or (booking.vessel_name if booking else None)
        or "Ocean Vessel"
    )
    voyage = (
        (bl_session.voyage_number if bl_session else None)
        or (booking.voyage_number if booking else None)
        or ""
    )

    pol = (
        getattr(booking, "pol_name", None)
        or getattr(booking, "port_of_loading", None)
        or getattr(imp_file, "port_of_loading", None)
        or getattr(imp_file, "pol_name", None)
        or "Port of Loading"
    )
    pod = (
        getattr(booking, "pod_name", None)
        or getattr(booking, "port_of_discharge", None)
        or getattr(imp_file, "port_of_discharge", None)
        or getattr(imp_file, "pod_name", None)
        or "El Dekheila Port / Alexandria, Egypt"
    )

    inv_amount_str = (
        f"{getattr(imp_file, 'estimated_cost_currency', None) or 'USD'} {imp_file.estimated_cost:,.2f}"
        if imp_file and getattr(imp_file, 'estimated_cost', None)
        else "As per Commercial Invoice"
    )

    data = {
        "current_date": date.today().strftime("%Y-%m-%d"),
        "import_file_id": import_file_id,
        "import_file_code": imp_file.import_file_code if imp_file else f"FILE-{import_file_id}",
        "draft_bl_number": draft_bl,
        "supplier_name": shipper,
        "supplier_email": (supplier.email if supplier and supplier.email else "export@supplier.com"),
        "supplier_contact": (supplier.contact_person if supplier and supplier.contact_person else "Export Documentation Dept."),
        "importer_company_name": consignee,
        "importer_tax_id": tax_id,
        "shipper_name": shipper,
        "consignee_name": consignee,
        "acid_number": acid,
        "invoice_number": (imp_file.pi_number or imp_file.po_number or "Draft Invoice") if imp_file else "Draft Invoice",
        "invoice_date": "",
        "invoice_amount": inv_amount_str,
        "po_and_pi_numbers": f"PO: {(imp_file.po_number if imp_file else 'N/A')} / PI: {(imp_file.pi_number if imp_file else 'N/A')}",
        "goods_description": (imp_file.product_category if imp_file and imp_file.product_category else "Standard Imported Commercial Cargo"),
        "hs_code": (imp_file.hs_code if imp_file and imp_file.hs_code else "As per Tariff"),
        "packages_count_and_type": packages_desc,
        "gross_weight_kg": gw_str,
        "net_weight_kg": nw_str,
        "measurement_cbm": cbm_str,
        "vessel_name": vessel,
        "voyage_number": voyage,
        "port_of_loading": pol,
        "port_of_discharge": pod,
        "etd_date": etd_str,
    }

    return render_supplier_coo_request(
        data,
        include_arabic_copy=include_arabic_copy,
        custom_notes=custom_notes,
    )


def mark_coo_request_sent(
    db: Session,
    import_file_id: int,
    sent_date: Optional[str] = None,
    sent_method: str = "Email",
    recipient_email: Optional[str] = None,
    notes: Optional[str] = None,
    user: str = "System",
) -> Dict[str, Any]:
    """
    Marks the supplier COO request as sent.
    Stores the sent date on the linked SmartTask and creates/updates a record in formal_letters_history.
    """
    current_sent_date = sent_date or date.today().isoformat()
    imp_file = db.query(ImportFile).filter(ImportFile.import_file_id == import_file_id).first()
    if not imp_file:
        raise ValueError(f"Import file with id {import_file_id} not found")

    # 1. Render letter body for the history record
    rendered = render_coo_supplier_request_letter(
        db, import_file_id, custom_notes=notes, include_arabic_copy=True
    )
    recip_email = recipient_email or rendered.get("recipient_email") or "export@supplier.com"

    tracking_data = {
        "request_sent": True,
        "sent_date": current_sent_date,
        "sent_method": sent_method,
        "recipient_email": recip_email,
        "notes": notes,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "updated_by": user,
    }

    # 2. Store in formal_letters_history
    letter_rec = (
        db.query(FormalLetterRecord)
        .filter(
            FormalLetterRecord.import_file_id == import_file_id,
            FormalLetterRecord.template_type == "supplier_coo_request",
            FormalLetterRecord.is_active == True,
        )
        .order_by(FormalLetterRecord.letter_id.desc())
        .first()
    )

    if letter_rec:
        letter_rec.letter_body = rendered["letter_body"]
        letter_rec.notes = json.dumps(tracking_data, ensure_ascii=False)
        letter_rec.updated_at = datetime.now(timezone.utc)
        letter_rec.updated_by = user
    else:
        letter_code = next_yearly_code(db, FormalLetterRecord.letter_code, "LTR-COO", pad=4)
        letter_rec = FormalLetterRecord(
            letter_code=letter_code,
            import_file_id=import_file_id,
            template_type="supplier_coo_request",
            letter_title_ar=TEMPLATE_META["title_ar"],
            recipient_name=rendered.get("supplier_name") or imp_file.supplier_name or "Foreign Supplier",
            letter_body=rendered["letter_body"],
            notes=json.dumps(tracking_data, ensure_ascii=False),
            created_by=user,
            updated_by=user,
        )
        db.add(letter_rec)

    # 3. Update the linked SmartTask
    task = _get_open_coo_task(db, import_file_id)
    sent_tag = f"[Supplier Request: Sent {current_sent_date} via {sent_method}]"
    task_id = None
    task_code = None

    if task:
        task.reminder_date = current_sent_date
        task.status = "In Progress"
        task.notes = f"{task.notes}\n{sent_tag}" if task.notes else sent_tag
        task.updated_at = datetime.now(timezone.utc)
        task.updated_by = user
        task_id = task.task_id
        task_code = task.task_code

    db.commit()
    if letter_rec:
        db.refresh(letter_rec)
    if task:
        db.refresh(task)

    return {
        "success": True,
        "import_file_id": import_file_id,
        "sent_date": current_sent_date,
        "sent_method": sent_method,
        "recipient_email": recip_email,
        "letter_id": letter_rec.letter_id if letter_rec else None,
        "letter_code": letter_rec.letter_code if letter_rec else None,
        "task_id": task_id,
        "task_code": task_code,
    }
