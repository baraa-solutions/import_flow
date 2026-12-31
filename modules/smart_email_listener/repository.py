"""
Repository for Inbound Email Logs & Smart Task Generation (INT-EMAIL-010)
"""

import random
import re
import time
from typing import Callable, List, Optional, Tuple
from datetime import datetime, timezone, date
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy import desc

from .model import InboundEmailLog, EmailSettings
from .crypto import encrypt_email_password, is_encrypted_with_current_key
from modules.import_files.model import ImportFile
from modules.smart_tasks.model import SmartTask
from modules.common.sequence_generator import next_global_code
from modules.common.system_messages import SysMsg, msg, render_en


def generate_arrival_task_code(db: Session) -> str:
    """Generate the next atomic ``TSK-ARV-NNNNN`` task code without count()+1 collisions."""
    return next_global_code(db, SmartTask.task_code, "TSK-ARV", pad=5)


def _insert_arrival_task_with_code(
    db: Session,
    build_task: Callable[[str], SmartTask],
    max_attempts: int = 3,
) -> SmartTask:
    """Persist a ``TSK-ARV-NNNNN`` task atomically with bounded IntegrityError retry."""
    for attempt in range(max_attempts):
        task_code = generate_arrival_task_code(db)
        task = build_task(task_code)
        db.add(task)
        try:
            db.commit()
            db.refresh(task)
            return task
        except IntegrityError:
            db.rollback()
            if attempt == max_attempts - 1:
                raise
            time.sleep(random.uniform(0.002, 0.012))
    raise RuntimeError("Failed to persist SmartTask after retries")


def _create_approved_arrival_task(
    db: Session,
    *,
    file_id: Optional[int],
    file_code: Optional[str],
    title: Optional[str],
    description: Optional[str],
    assigned_user: str,
    priority: str,
    due_date: Optional[str],
    reminder_type: str,
    user_name: str,
) -> SmartTask:
    """Create and commit a routed SmartTask from an approved inbound email action."""
    approved_msg = msg("EMAIL_TASK_APPROVED", import_file_code=file_code or "", user_name=user_name)
    # The code describes the task only when the server wrote the title (no user text).
    coded = not title and not description
    resolved_title = title or render_en(approved_msg.code, approved_msg.params, "title")
    resolved_desc = description or render_en(approved_msg.code, approved_msg.params, "body")
    resolved_notes = render_en(approved_msg.code, approved_msg.params, "note")
    resolved_due = due_date or date.today().isoformat()
    return _insert_arrival_task_with_code(
        db,
        lambda task_code: SmartTask(
            task_code=task_code,
            title=resolved_title,
            description=resolved_desc,
            msg_code=approved_msg.code if coded else None,
            msg_params=approved_msg.params if coded else None,
            task_type="System Generated",
            import_file_id=file_id,
            import_file_code=file_code,
            phase_name="Shipping & Transit",
            assigned_user=assigned_user,
            priority=priority,
            reminder_type=reminder_type,
            due_date=resolved_due,
            reminder_date=resolved_due,
            status="Pending",
            notes=resolved_notes,
            created_by=user_name,
        ),
    )


def create_email_log(db: Session, data: dict, user: str = "SmartEmailListener") -> InboundEmailLog:
    log = InboundEmailLog(
        sender_email=data.get("sender_email", ""),
        subject=data.get("subject", ""),
        body_text=data.get("body_text", ""),
        email_type=data.get("email_type", "Arrival Notice"),
        extracted_bl_number=data.get("extracted_bl_number"),
        extracted_eta=data.get("extracted_eta"),
        extracted_vessel=data.get("extracted_vessel"),
        extracted_voyage=data.get("extracted_voyage"),
        extracted_containers=data.get("extracted_containers"),
        import_file_id=data.get("import_file_id"),
        processing_status=data.get("processing_status", "Processed"),
        task_id=data.get("task_id"),
        notes=data.get("notes"),
        msg_code=data.get("msg_code"),
        msg_params=data.get("msg_params"),
        created_by=user,
    )
    db.add(log)
    db.commit()
    db.refresh(log)
    return log


def get_email_logs(db: Session, limit: int = 50, offset: int = 0) -> List[InboundEmailLog]:
    return (
        db.query(InboundEmailLog)
        .filter(InboundEmailLog.is_active == True)
        .order_by(desc(InboundEmailLog.received_at))
        .offset(offset)
        .limit(limit)
        .all()
    )


def get_email_log_by_id(db: Session, email_id: int) -> Optional[InboundEmailLog]:
    return (
        db.query(InboundEmailLog)
        .filter(InboundEmailLog.email_id == email_id, InboundEmailLog.is_active == True)
        .first()
    )


def find_import_file_by_bl(db: Session, bl_number: str) -> Optional[ImportFile]:
    if not bl_number:
        return None
    clean_bl = bl_number.strip().upper()

    # 1. Search in CustomsDeclarationDraft
    from modules.import_documentation.model import CustomsDeclarationDraft, DraftBLReviewSession
    decl = (
        db.query(CustomsDeclarationDraft)
        .filter(
            CustomsDeclarationDraft.is_active == True,
            CustomsDeclarationDraft.bl_number.ilike(f"%{clean_bl}%"),
            CustomsDeclarationDraft.import_file_id.isnot(None),
        )
        .first()
    )
    if decl and decl.import_file_id:
        file = db.query(ImportFile).filter(ImportFile.import_file_id == decl.import_file_id).first()
        if file:
            return file

    # 2. Search in DraftBLReviewSession
    bl_rev = (
        db.query(DraftBLReviewSession)
        .filter(
            DraftBLReviewSession.is_active == True,
            DraftBLReviewSession.draft_bl_number.ilike(f"%{clean_bl}%"),
            DraftBLReviewSession.import_file_id.isnot(None),
        )
        .first()
    )
    if bl_rev and bl_rev.import_file_id:
        file = db.query(ImportFile).filter(ImportFile.import_file_id == bl_rev.import_file_id).first()
        if file:
            return file

    # 3. Search in CargoXEnvelope
    from modules.cargox.model import CargoXEnvelope
    envelope = (
        db.query(CargoXEnvelope)
        .filter(
            CargoXEnvelope.is_active == True,
            CargoXEnvelope.bl_number.ilike(f"%{clean_bl}%"),
            CargoXEnvelope.import_file_id.isnot(None),
        )
        .first()
    )
    if envelope and envelope.import_file_id:
        file = db.query(ImportFile).filter(ImportFile.import_file_id == envelope.import_file_id).first()
        if file:
            return file

    # 4. Fallback search on ImportFile notes or custom_file_number
    return (
        db.query(ImportFile)
        .filter(
            ImportFile.is_active == True,
            (ImportFile.custom_file_number.ilike(f"%{clean_bl}%"))
            | (ImportFile.notes.ilike(f"%{clean_bl}%")),
        )
        .first()
    )


AMBIGUOUS_ACID_REASON_PREFIX = "DOC_ACID_AMBIGUOUS:"


def find_matching_import_file(
    db: Session,
    bl_number: Optional[str] = None,
    acid_number: Optional[str] = None,
    po_number: Optional[str] = None,
    file_code: Optional[str] = None,
    containers: Optional[List[str]] = None,
    subject: Optional[str] = None,
    body: Optional[str] = None,
) -> tuple[Optional[ImportFile], str]:
    """
    Smart multi-criteria import file matcher.
    Returns (matched_file, match_reason_description).
    """
    # 1. Explicit File Code (e.g. IMP-2026-0002)
    if file_code:
        clean_code = file_code.strip().upper()
        f = db.query(ImportFile).filter(ImportFile.is_active == True, ImportFile.import_file_code.ilike(clean_code)).first()
        if f:
            return f, f"كود الشحنة [{clean_code}]"

    # 2. Bill of Lading (B/L)
    if bl_number:
        f = find_import_file_by_bl(db, bl_number)
        if f:
            return f, f"بوليصة الشحن [{bl_number}]"

    # 3. Egyptian ACID Number (Advance Cargo Information) — exact normalized 19-digit match (DEC-ACID-05)
    if acid_number:
        from modules.common.acid_rules import is_valid_issued_acid, normalize_acid_value
        clean_acid = normalize_acid_value(acid_number)
        if is_valid_issued_acid(clean_acid):
            file_matches = (
                db.query(ImportFile)
                .filter(
                    ImportFile.is_active == True,  # noqa: E712
                    ImportFile.acid_number == clean_acid,
                )
                .limit(2)
                .all()
            )
            if len(file_matches) == 1:
                return file_matches[0], f"رقم القيد الجمركي ACID [{clean_acid}]"
            if len(file_matches) > 1:
                return None, f"{AMBIGUOUS_ACID_REASON_PREFIX}{clean_acid}"

            # Also search in CustomsDeclarationDraft (exact normalized match, reject ambiguity)
            from modules.import_documentation.model import CustomsDeclarationDraft
            decl_file_ids = [
                row[0]
                for row in (
                    db.query(CustomsDeclarationDraft.import_file_id)
                    .filter(
                        CustomsDeclarationDraft.is_active == True,  # noqa: E712
                        CustomsDeclarationDraft.acid_number == clean_acid,
                        CustomsDeclarationDraft.import_file_id.isnot(None),
                    )
                    .distinct()
                    .limit(2)
                    .all()
                )
            ]
            if len(decl_file_ids) == 1:
                file = (
                    db.query(ImportFile)
                    .filter(
                        ImportFile.import_file_id == decl_file_ids[0],
                        ImportFile.is_active == True,  # noqa: E712
                    )
                    .first()
                )
                if file:
                    return file, f"رقم القيد الجمركي ACID [{clean_acid}]"
            elif len(decl_file_ids) > 1:
                return None, f"{AMBIGUOUS_ACID_REASON_PREFIX}{clean_acid}"

    # 4. Purchase Order Number (PO)
    if po_number:
        clean_po = po_number.strip().upper()
        if len(clean_po) >= 4:
            f = db.query(ImportFile).filter(
                ImportFile.is_active == True,
                (
                    (ImportFile.po_number.isnot(None) & ImportFile.po_number.ilike(f"%{clean_po}%"))
                    | (ImportFile.po_ids.isnot(None) & ImportFile.po_ids.ilike(f"%{clean_po}%"))
                ),
            ).first()
            if f:
                return f, f"أمر الشراء PO [{clean_po}]"

    # 5. ISO Containers
    if containers:
        for c in containers:
            clean_c = c.strip().upper()
            if len(clean_c) == 11:
                # Search notes or bookings
                f = db.query(ImportFile).filter(
                    ImportFile.is_active == True,
                    ImportFile.notes.isnot(None),
                    ImportFile.notes.ilike(f"%{clean_c}%"),
                ).first()
                if f:
                    return f, f"رقم الحاوية [{clean_c}]"

    # 6. Commercial Project / Shipment Name Keyword Match (Subject + Body)
    combined = f"{subject or ''} {body or ''}".lower()
    if combined.strip():
        active_files = (
            db.query(ImportFile)
            .filter(ImportFile.is_active == True)
            .order_by(desc(ImportFile.import_file_id))
            .all()
        )
        for f in active_files:
            # Check custom_file_number (e.g. "Monorail Orascom", "PET Stock")
            if f.custom_file_number and len(f.custom_file_number.strip()) >= 4:
                cfn = f.custom_file_number.strip().lower()
                # Check full phrase or significant words
                if cfn in combined:
                    return f, f"الاسم التجاري للملف [{f.custom_file_number}]"
                words = [w for w in cfn.split() if len(w) >= 4]
                if len(words) >= 2 and all(w in combined for w in words):
                    return f, f"الاسم التجاري للملف [{f.custom_file_number}]"
            # Check project_names
            if f.project_names and len(f.project_names.strip()) >= 4:
                pn = f.project_names.strip().lower()
                if pn in combined:
                    return f, f"اسم المشروع [{f.project_names}]"

    return None, ""


def update_import_file_eta(db: Session, import_file_id: int, new_eta: date) -> Optional[ImportFile]:
    file = db.query(ImportFile).filter(ImportFile.import_file_id == import_file_id).first()
    if file:
        file.required_eta = new_eta
        file.updated_at = datetime.now(timezone.utc)

        # Also update linked ShipmentBooking if exists
        from modules.freight_booking.model import ShipmentBooking
        booking = db.query(ShipmentBooking).filter(ShipmentBooking.import_file_id == import_file_id).first()
        if booking:
            booking.eta = datetime.combine(new_eta, datetime.min.time())
            booking.updated_at = datetime.now(timezone.utc)

        db.commit()
        db.refresh(file)
    return file


_BRACKET_REF_RE = re.compile(r"\[([^\]]+)\]")


def _reference_value(match_reason: Optional[str]) -> Optional[str]:
    """The bracketed reference value of a match reason ("... [MSKU1234567]" -> "MSKU1234567")."""
    if not match_reason:
        return None
    found = _BRACKET_REF_RE.search(match_reason)
    return found.group(1).strip() if found else None


def create_delivery_order_payment_task(
    db: Session,
    import_file: ImportFile,
    bl_number: Optional[str] = None,
    eta_date: Optional[date] = None,
    match_reason: Optional[str] = None,
) -> SmartTask:
    # Capture scalars up front so an IntegrityError rollback inside retry never hits expired attributes.
    import_file_id = import_file.import_file_id
    import_file_code = import_file.import_file_code
    # Verbatim reference (B/L, ACID, PO, ... value) for the stored task text; match_reason is an HTTP message.
    ref_display = bl_number or _reference_value(match_reason) or import_file_code

    # Check if a pending payment task already exists for this import file to avoid redundant duplication
    existing_task = (
        db.query(SmartTask)
        .filter(
            SmartTask.import_file_id == import_file_id,
            SmartTask.reminder_type == "Arrival Notice Payment",
            SmartTask.status.in_(["Pending", "In Progress"]),
            SmartTask.is_active == True,
        )
        .first()
    )
    if existing_task:
        return existing_task

    due_str = eta_date.isoformat() if eta_date else (date.today()).isoformat()

    task_msg = msg(
        "EMAIL_TASK_DELIVERY_ORDER_PAYMENT",
        import_file_code=import_file_code,
        reference=ref_display,
        eta_date=due_str,
    )
    title = render_en(task_msg.code, task_msg.params, "title")
    desc = render_en(task_msg.code, task_msg.params, "body")
    notes_str = render_en(task_msg.code, task_msg.params, "note")

    return _insert_arrival_task_with_code(
        db,
        lambda task_code: SmartTask(
            task_code=task_code,
            title=title,
            description=desc,
            task_type="System Generated",
            import_file_id=import_file_id,
            import_file_code=import_file_code,
            phase_name="Shipping & Transit",
            assigned_user="Finance Team",
            priority="High",
            reminder_type="Arrival Notice Payment",
            due_date=due_str,
            reminder_date=due_str,
            status="Pending",
            notes=notes_str,
            msg_code=task_msg.code,
            msg_params=task_msg.params,
            created_by="SmartEmailListener",
        ),
    )


# ---------------------------------------------------------
# Email Settings Repository
# ---------------------------------------------------------

def get_email_settings(db: Session) -> Optional[EmailSettings]:
    return db.query(EmailSettings).filter(EmailSettings.is_active == True).first()


def save_or_update_email_settings(db: Session, data: dict, user: str = "Admin") -> EmailSettings:
    from modules.common.record_version import verify_and_bump_version_or_409

    payload = dict(data)
    expected_version = payload.pop("version", None)
    settings = db.query(EmailSettings).first()
    if not settings:
        settings = EmailSettings(
            provider_type=payload.get("provider_type", "CUSTOM"),
            email_address=payload["email_address"],
            username=payload.get("username", payload["email_address"]),
            password=payload.get("password", ""),
            imap_host=payload.get("imap_host", "imap.gmail.com"),
            imap_port=payload.get("imap_port", 993),
            imap_use_ssl=payload.get("imap_use_ssl", True),
            smtp_host=payload.get("smtp_host", "smtp.gmail.com"),
            smtp_port=payload.get("smtp_port", 587),
            smtp_use_tls=payload.get("smtp_use_tls", True),
            smtp_use_ssl=payload.get("smtp_use_ssl", False),
            sender_display_name=payload.get("sender_display_name", "Sorour Logistics Operations"),
            auto_fetch_enabled=payload.get("auto_fetch_enabled", False),
            fetch_interval_minutes=payload.get("fetch_interval_minutes", 15),
            is_active=True,
            created_by=user,
            updated_by=user,
        )
        db.add(settings)
    else:
        verify_and_bump_version_or_409(
            settings, expected_version=expected_version, table_name="email_settings", db=db
        )
        for k, v in payload.items():
            if hasattr(settings, k) and v is not None:
                # If password is empty string in update, don't overwrite existing, but move a value
                # stored with an older key (or legacy plaintext) to the current SECRET_KEY.
                if k == "password" and v == "":
                    stored = settings._password
                    if stored and not is_encrypted_with_current_key(stored):
                        settings._password = encrypt_email_password(stored)
                    continue
                setattr(settings, k, v)
        settings.updated_at = datetime.now(timezone.utc)
        settings.updated_by = user

    db.commit()
    db.refresh(settings)
    return settings


def rotate_stored_email_passwords(db: Session) -> int:
    """Move every stored mailbox password that is not on the current SECRET_KEY (legacy-key token or
    legacy plaintext) to the current key. Idempotent; undecryptable values are left unchanged.
    Returns the number of rows rewritten."""
    from modules.common.record_version import bump_version_only

    rotated = 0
    for row in db.query(EmailSettings).all():
        stored = row._password
        if not stored or is_encrypted_with_current_key(stored):
            continue
        new_value = encrypt_email_password(stored)
        if new_value != stored:
            bump_version_only(row, table_name="email_settings", db=db)
            row._password = new_value
            rotated += 1
    if rotated:
        db.commit()
    return rotated


def update_email_settings_sync_status(
    db: Session, status_str: str, message: "str | SysMsg"
) -> Optional[EmailSettings]:
    """``message`` is plain text (no code) or a ``SysMsg`` (English render in ``last_sync_message``)."""
    from modules.common.record_version import bump_version_only

    settings = db.query(EmailSettings).first()
    if settings:
        bump_version_only(settings, table_name="email_settings", db=db)
        settings.last_sync_at = datetime.now(timezone.utc)
        settings.last_sync_status = status_str
        if isinstance(message, SysMsg):
            settings.last_sync_message = render_en(message.code, message.params, "body")
            settings.msg_code = message.code
            settings.msg_params = dict(message.params)
        else:
            settings.last_sync_message = message
            settings.msg_code = None
            settings.msg_params = None
        db.commit()
        db.refresh(settings)
    return settings


def batch_approve_and_route_tasks(
    db: Session,
    tasks_list: List[dict],
    user_name: str = "User",
) -> Tuple[int, List[int]]:
    """
    Approve, route, and commit user-selected tasks with customized assigned user, priority, and due date.
    """
    approved_count = 0
    task_ids = []

    for item in tasks_list:
        file_id = item.get("import_file_id")
        file_code = item.get("import_file_code")
        title = item.get("title")
        description = item.get("description")
        assigned_user = item.get("assigned_user") or "Finance Team"
        priority = item.get("priority") or "High"
        due_date = item.get("due_date")
        reminder_type = item.get("reminder_type") or "Arrival Notice Payment"
        email_id = item.get("email_id")
        task_id = item.get("task_id")

        task = None
        if task_id:
            task = db.query(SmartTask).filter(SmartTask.task_id == task_id).first()

        if not task and file_id:
            task = (
                db.query(SmartTask)
                .filter(
                    SmartTask.import_file_id == file_id,
                    SmartTask.reminder_type == reminder_type,
                    SmartTask.status.in_(["Pending", "In Progress"]),
                    SmartTask.is_active == True,
                )
                .first()
            )

        if task:
            from modules.common.record_version import bump_version_only
            bump_version_only(task, table_name="smart_tasks", db=db)
            task.assigned_user = assigned_user
            task.priority = priority
            if due_date:
                task.due_date = due_date
                task.reminder_date = due_date
            if title:
                task.title = title
            if description:
                task.description = description
            task.updated_by = user_name
            task.updated_at = datetime.now(timezone.utc)
            db.commit()
            db.refresh(task)
        else:
            task = _create_approved_arrival_task(
                db,
                file_id=file_id,
                file_code=file_code,
                title=title,
                description=description,
                assigned_user=assigned_user,
                priority=priority,
                due_date=due_date,
                reminder_type=reminder_type,
                user_name=user_name,
            )

        approved_count += 1
        task_ids.append(task.task_id)

        if email_id:
            email_log = db.query(InboundEmailLog).filter(InboundEmailLog.email_id == email_id).first()
            if email_log:
                email_log.task_id = task.task_id
                email_log.processing_status = "Task_Created"
                db.commit()

    return approved_count, task_ids
