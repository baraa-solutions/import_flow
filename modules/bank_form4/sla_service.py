"""Form 4 Bank SLA, Deficiency Pauses, Cairo Bank Holidays & Breach Alerts (Batch 3 / PR-3B / D17)."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from modules.bank_form4.model import BankForm4Record, CairoBankHoliday, Form4SlaPause
from modules.bank_form4.schemas import (
    CairoBankHolidayCreate,
    CairoBankHolidayUpdate,
    Form4SlaPauseCreate,
    Form4SlaPauseResume,
)
from modules.common import system_messages as sm
from modules.common.cairo_business_calendar import (
    business_days_between,
    cairo_date,
    cairo_today,
    load_active_bank_holidays,
    union_paused_business_days,
)
from modules.common.record_version import (
    check_version_conflict,
    verify_and_bump_version_or_409,
)
from modules.common.system_parameters import form4_bank_sla_business_days
from modules.common.validators import not_found
from modules.import_documentation.material_exception_authority import (
    validate_manager_override_authority,
)
from modules.import_documentation.model import BankingDocumentSession
from modules.import_files.model import ImportFile
from modules.notifications.model import SystemNotification

VALID_HOLIDAY_STATUSES = frozenset({"TEMPORARY", "CONFIRMED"})

SLA_NOTIFICATION_CATEGORY = "FORM4_BANK_SLA"
SLA_NOTIFICATION_CODE = "FORM4_BANK_SLA_BREACH"

_SUBMITTED_BANKING_STATUSES = frozenset(
    {"Submitted to Bank", "Approved by Bank", "Form Issued", "Received", "Verified", "Endorsed"}
)
_SUBMITTED_NAFEZA_STATUSES = frozenset({"TRANSMITTED", "VALUE_MISMATCH", "ACCEPTED"})

_MESSAGES_AR: Dict[str, str] = {
    "FORM4_D17_HOLIDAY_EXISTS": "توجد عطلة بنكية مسجلة بالفعل بتاريخ {holiday_date}.",
    "FORM4_D17_HOLIDAY_STATUS_INVALID": "حالة التحقق من العطلة غير صالحة. القيم المسموحة: TEMPORARY أو CONFIRMED.",
    "FORM4_D17_SLA_PAUSE_INVALID_RANGE": "تاريخ انتهاء الإيقاف ({pause_end_date}) لا يمكن أن يسبق تاريخ البدء ({pause_start_date}).",
    "FORM4_D17_SLA_PAUSE_REASON_REQUIRED": "يجب إدخال سبب واضح لإيقاف مهلة البنك لنموذج 4.",
    "FORM4_D17_SLA_PAUSE_ALREADY_RESUMED": "تم استئناف فترة الإيقاف رقم #{pause_id} بالفعل.",
    "FORM4_D17_SLA_LINK_MISMATCH": "السجل المرتبط ({link_type} #{link_id}) لا يخص ملف الشحنة {import_file_code}.",
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _file_code(imp_file: ImportFile) -> str:
    return imp_file.import_file_code or imp_file.custom_file_number or f"IMP-{imp_file.import_file_id}"


def _d17_error(status_code: int, code: str, **params: Any) -> HTTPException:
    rendered_en = sm.render_en(code, params, "note")
    ar_template = _MESSAGES_AR.get(code)
    rendered_ar = ar_template.format(**params) if ar_template else rendered_en
    detail: Dict[str, Any] = {
        "code": code,
        "message": rendered_en,
        "message_en": rendered_en,
        "message_ar": rendered_ar,
    }
    if params:
        detail["params"] = params
    return HTTPException(status_code=status_code, detail=detail)


def _get_active_import_file(db: Session, import_file_id: int) -> ImportFile:
    imp_file = (
        db.query(ImportFile)
        .filter(ImportFile.import_file_id == import_file_id, ImportFile.is_active.is_(True))
        .first()
    )
    if not imp_file:
        raise not_found("ملف الشحنة", import_file_id)
    return imp_file


def _normalize_holiday_status(value: Optional[str]) -> str:
    cleaned = (value or "TEMPORARY").strip().upper()
    if cleaned not in VALID_HOLIDAY_STATUSES:
        raise _d17_error(status.HTTP_422_UNPROCESSABLE_ENTITY, "FORM4_D17_HOLIDAY_STATUS_INVALID")
    return cleaned


def _require_holiday_manager(
    db: Session,
    *,
    reason: Optional[str],
    default_reason: str,
    actor: Optional[Any],
    current_user: str,
) -> Dict[str, Any]:
    effective_reason = (reason or "").strip() or default_reason
    return validate_manager_override_authority(
        db,
        reason=effective_reason,
        actor=actor,
        user=current_user,
    )


# ── Cairo Bank Holidays CRUD ──

def list_bank_holidays_service(
    db: Session,
    *,
    include_inactive: bool = False,
) -> Dict[str, Any]:
    query = db.query(CairoBankHoliday)
    if not include_inactive:
        query = query.filter(CairoBankHoliday.is_active.is_(True))
    rows = query.order_by(CairoBankHoliday.holiday_date.asc(), CairoBankHoliday.holiday_id.asc()).all()
    return {"total": len(rows), "items": rows}


def create_bank_holiday_service(
    db: Session,
    payload: CairoBankHolidayCreate,
    *,
    actor: Optional[Any] = None,
    current_user: str = "system",
) -> CairoBankHoliday:
    # Authority check BEFORE validation/conflict checks (403 before 404/409).
    authority = _require_holiday_manager(
        db,
        reason=payload.reason,
        default_reason=f"Add Cairo bank holiday {payload.holiday_date.isoformat()}",
        actor=actor,
        current_user=current_user,
    )
    ver_status = _normalize_holiday_status(payload.verification_status)
    existing = (
        db.query(CairoBankHoliday)
        .filter(CairoBankHoliday.holiday_date == payload.holiday_date)
        .first()
    )
    if existing is not None:
        raise _d17_error(
            status.HTTP_409_CONFLICT,
            "FORM4_D17_HOLIDAY_EXISTS",
            holiday_date=payload.holiday_date.isoformat(),
        )

    now = _now()
    username = authority["approved_by"]
    row = CairoBankHoliday(
        holiday_date=payload.holiday_date,
        name_ar=payload.name_ar.strip(),
        name_en=payload.name_en.strip(),
        source_reference=(payload.source_reference or "").strip() or None,
        verification_status=ver_status,
        is_active=True,
        created_at=now,
        created_by=username,
        updated_at=now,
        updated_by=username,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def update_bank_holiday_service(
    db: Session,
    holiday_id: int,
    payload: CairoBankHolidayUpdate,
    *,
    actor: Optional[Any] = None,
    current_user: str = "system",
) -> CairoBankHoliday:
    # Authority check BEFORE 404 lookup (403 before 404).
    authority = _require_holiday_manager(
        db,
        reason=payload.reason,
        default_reason=f"Update Cairo bank holiday #{holiday_id}",
        actor=actor,
        current_user=current_user,
    )
    row = db.query(CairoBankHoliday).filter(CairoBankHoliday.holiday_id == holiday_id).first()
    if not row:
        raise not_found("عطلة بنكية", holiday_id)

    check_version_conflict(row, expected_version=payload.version, table_name="cairo_bank_holidays")

    updates = payload.model_dump(exclude_unset=True)
    updates.pop("reason", None)
    updates.pop("version", None)

    if "verification_status" in updates and updates["verification_status"] is not None:
        updates["verification_status"] = _normalize_holiday_status(updates["verification_status"])

    if "holiday_date" in updates and updates["holiday_date"] is not None:
        conflict = (
            db.query(CairoBankHoliday)
            .filter(
                CairoBankHoliday.holiday_date == updates["holiday_date"],
                CairoBankHoliday.holiday_id != holiday_id,
            )
            .first()
        )
        if conflict is not None:
            raise _d17_error(
                status.HTTP_409_CONFLICT,
                "FORM4_D17_HOLIDAY_EXISTS",
                holiday_date=updates["holiday_date"].isoformat(),
            )

    verify_and_bump_version_or_409(
        row, expected_version=payload.version, table_name="cairo_bank_holidays", db=db
    )

    for key, value in updates.items():
        if key in ("name_ar", "name_en") and isinstance(value, str):
            setattr(row, key, value.strip())
        elif key == "source_reference" and isinstance(value, str):
            setattr(row, key, value.strip() or None)
        elif value is not None or key == "source_reference":
            setattr(row, key, value)

    row.updated_by = authority["approved_by"]
    row.updated_at = _now()
    db.commit()
    db.refresh(row)
    return row


def delete_bank_holiday_service(
    db: Session,
    holiday_id: int,
    *,
    reason: Optional[str] = None,
    actor: Optional[Any] = None,
    current_user: str = "system",
    expected_version: Optional[int] = None,
) -> None:
    # Authority check BEFORE 404 lookup (403 before 404).
    authority = _require_holiday_manager(
        db,
        reason=reason,
        default_reason=f"Soft-delete Cairo bank holiday #{holiday_id}",
        actor=actor,
        current_user=current_user,
    )
    row = db.query(CairoBankHoliday).filter(CairoBankHoliday.holiday_id == holiday_id).first()
    if not row:
        raise not_found("عطلة بنكية", holiday_id)
    verify_and_bump_version_or_409(
        row, expected_version=expected_version, table_name="cairo_bank_holidays", db=db
    )
    row.is_active = False
    row.updated_by = authority["approved_by"]
    row.updated_at = _now()
    db.commit()


# ── SLA Date Resolution & Computation ──

def _resolve_sla_dates(
    db: Session,
    imp_file: ImportFile,
    *,
    as_of_date: Optional[date] = None,
) -> Tuple[Optional[date], Optional[str], Optional[date], Optional[str], bool]:
    """Return ``(submitted_date, submitted_source, completed_date, completed_source, is_completed)``."""
    banking_doc = (
        db.query(BankingDocumentSession)
        .filter(
            BankingDocumentSession.import_file_id == imp_file.import_file_id,
            BankingDocumentSession.doc_type == "Form 4",
            BankingDocumentSession.is_active.is_(True),
        )
        .order_by(BankingDocumentSession.bank_doc_id.desc())
        .first()
    )
    form4_rec = (
        db.query(BankForm4Record)
        .filter(
            BankForm4Record.import_file_id == imp_file.import_file_id,
            BankForm4Record.is_active.is_(True),
        )
        .order_by(BankForm4Record.form4_id.desc())
        .first()
    )

    submitted_date: Optional[date] = None
    submitted_source: Optional[str] = None

    if banking_doc is not None:
        if (
            (banking_doc.status or "").strip() in _SUBMITTED_BANKING_STATUSES
            or banking_doc.received_date is not None
        ):
            submitted_date = banking_doc.request_date
            submitted_source = "BANKING_DOCUMENT_SESSION.request_date"
        elif (
            form4_rec is not None
            and (form4_rec.nafeza_transmission_status or "").strip().upper() in _SUBMITTED_NAFEZA_STATUSES
            and imp_file.form4_request_date is not None
        ):
            submitted_date = imp_file.form4_request_date
            submitted_source = "IMPORT_FILE.form4_request_date"
    elif (
        form4_rec is not None
        and (form4_rec.nafeza_transmission_status or "").strip().upper() in _SUBMITTED_NAFEZA_STATUSES
    ):
        if imp_file.form4_request_date is not None:
            submitted_date = imp_file.form4_request_date
            submitted_source = "IMPORT_FILE.form4_request_date"
        else:
            submitted_date = cairo_date(form4_rec.created_at)
            submitted_source = "BANK_FORM4_RECORD.created_at"
    elif banking_doc is None and form4_rec is None and imp_file.form4_request_date is not None:
        submitted_date = imp_file.form4_request_date
        submitted_source = "IMPORT_FILE.form4_request_date"

    if submitted_date is None:
        return None, None, None, None, False

    completed_date: Optional[date] = None
    completed_source: Optional[str] = None
    is_completed = False

    if banking_doc is not None and banking_doc.received_date is not None:
        completed_date = banking_doc.received_date
        completed_source = "BANKING_DOCUMENT_SESSION.received_date"
        is_completed = True
    elif imp_file.form4_received_date is not None:
        completed_date = imp_file.form4_received_date
        completed_source = "IMPORT_FILE.form4_received_date"
        is_completed = True
    elif (
        form4_rec is not None
        and form4_rec.form4_issue_date is not None
        and (
            (form4_rec.nafeza_transmission_status or "").strip().upper() == "ACCEPTED"
            or bool((form4_rec.form4_number or "").strip())
        )
    ):
        completed_date = form4_rec.form4_issue_date
        completed_source = "BANK_FORM4_RECORD.form4_issue_date"
        is_completed = True
    else:
        completed_date = as_of_date or cairo_today()
        completed_source = "AS_OF_DATE" if as_of_date is not None else "CAIRO_TODAY"

    return submitted_date, submitted_source, completed_date, completed_source, is_completed


def _serialize_pause(row: Form4SlaPause) -> Dict[str, Any]:
    return {
        "pause_id": row.pause_id,
        "import_file_id": row.import_file_id,
        "bank_doc_id": row.bank_doc_id,
        "form4_id": row.form4_id,
        "pause_start_date": row.pause_start_date,
        "pause_end_date": row.pause_end_date,
        "reason": row.reason,
        "created_by": row.created_by,
        "resumed_by": row.resumed_by,
        "resumed_at": row.resumed_at,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
        "updated_by": row.updated_by,
        "is_active": row.is_active,
        "is_open": row.pause_end_date is None,
        "version": row.version or 1,
    }


def get_form4_sla_status_service(
    db: Session,
    import_file_id: int,
    *,
    as_of_date: Optional[date] = None,
) -> Dict[str, Any]:
    imp_file = _get_active_import_file(db, import_file_id)
    sla_days = form4_bank_sla_business_days(db)
    pauses = (
        db.query(Form4SlaPause)
        .filter(
            Form4SlaPause.import_file_id == import_file_id,
            Form4SlaPause.is_active.is_(True),
        )
        .order_by(Form4SlaPause.pause_start_date.asc(), Form4SlaPause.pause_id.asc())
        .all()
    )
    open_pause_count = sum(1 for p in pauses if p.pause_end_date is None)

    submitted_date, submitted_source, completed_date, completed_source, is_completed = (
        _resolve_sla_dates(db, imp_file, as_of_date=as_of_date)
    )

    if submitted_date is None or completed_date is None:
        return {
            "import_file_id": import_file_id,
            "import_file_code": _file_code(imp_file),
            "status": "NOT_SUBMITTED",
            "submitted_date": None,
            "submitted_source": None,
            "completed_date": None,
            "completed_source": None,
            "is_completed": False,
            "sla_business_days": sla_days,
            "gross_business_days": 0,
            "paused_business_days": 0,
            "net_elapsed_days": 0,
            "is_breached": False,
            "open_pause_count": open_pause_count,
            "pauses": [_serialize_pause(p) for p in pauses],
        }

    holidays = load_active_bank_holidays(db)
    gross_days = business_days_between(submitted_date, completed_date, holidays=holidays)
    paused_days = union_paused_business_days(
        submitted_date,
        completed_date,
        [(p.pause_start_date, p.pause_end_date) for p in pauses],
        holidays=holidays,
    )
    net_days = max(0, gross_days - paused_days)
    is_breached = net_days > sla_days

    if is_breached:
        sla_status = "BREACHED"
    elif is_completed:
        sla_status = "COMPLETED"
    elif open_pause_count > 0:
        sla_status = "PAUSED"
    else:
        sla_status = "IN_PROGRESS"

    return {
        "import_file_id": import_file_id,
        "import_file_code": _file_code(imp_file),
        "status": sla_status,
        "submitted_date": submitted_date,
        "submitted_source": submitted_source,
        "completed_date": completed_date,
        "completed_source": completed_source,
        "is_completed": is_completed,
        "sla_business_days": sla_days,
        "gross_business_days": gross_days,
        "paused_business_days": paused_days,
        "net_elapsed_days": net_days,
        "is_breached": is_breached,
        "open_pause_count": open_pause_count,
        "pauses": [_serialize_pause(p) for p in pauses],
    }


# ── Deficiency Pause / Resume ──

def list_form4_sla_pauses_service(
    db: Session,
    import_file_id: int,
    *,
    include_inactive: bool = False,
) -> Dict[str, Any]:
    _get_active_import_file(db, import_file_id)
    query = db.query(Form4SlaPause).filter(Form4SlaPause.import_file_id == import_file_id)
    if not include_inactive:
        query = query.filter(Form4SlaPause.is_active.is_(True))
    rows = query.order_by(Form4SlaPause.pause_start_date.asc(), Form4SlaPause.pause_id.asc()).all()
    return {"total": len(rows), "items": [_serialize_pause(r) for r in rows]}


def pause_form4_sla_service(
    db: Session,
    import_file_id: int,
    payload: Form4SlaPauseCreate,
    *,
    current_user: str = "system",
) -> Dict[str, Any]:
    imp_file = _get_active_import_file(db, import_file_id)
    file_code = _file_code(imp_file)

    reason = (payload.reason or "").strip()
    if not reason:
        raise _d17_error(status.HTTP_422_UNPROCESSABLE_ENTITY, "FORM4_D17_SLA_PAUSE_REASON_REQUIRED")

    if payload.pause_end_date is not None and payload.pause_end_date < payload.pause_start_date:
        raise _d17_error(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "FORM4_D17_SLA_PAUSE_INVALID_RANGE",
            pause_start_date=payload.pause_start_date.isoformat(),
            pause_end_date=payload.pause_end_date.isoformat(),
        )

    if payload.bank_doc_id is not None:
        bdoc = (
            db.query(BankingDocumentSession)
            .filter(
                BankingDocumentSession.bank_doc_id == payload.bank_doc_id,
                BankingDocumentSession.is_active.is_(True),
            )
            .first()
        )
        if not bdoc or bdoc.import_file_id != import_file_id:
            raise _d17_error(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                "FORM4_D17_SLA_LINK_MISMATCH",
                link_type="bank_doc_id",
                link_id=payload.bank_doc_id,
                import_file_code=file_code,
            )

    if payload.form4_id is not None:
        f4 = (
            db.query(BankForm4Record)
            .filter(
                BankForm4Record.form4_id == payload.form4_id,
                BankForm4Record.is_active.is_(True),
            )
            .first()
        )
        if not f4 or f4.import_file_id != import_file_id:
            raise _d17_error(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                "FORM4_D17_SLA_LINK_MISMATCH",
                link_type="form4_id",
                link_id=payload.form4_id,
                import_file_code=file_code,
            )

    now = _now()
    actor_name = (current_user or "system").strip() or "system"
    row = Form4SlaPause(
        import_file_id=import_file_id,
        bank_doc_id=payload.bank_doc_id,
        form4_id=payload.form4_id,
        pause_start_date=payload.pause_start_date,
        pause_end_date=payload.pause_end_date,
        reason=reason,
        created_by=actor_name,
        resumed_by=actor_name if payload.pause_end_date is not None else None,
        resumed_at=now if payload.pause_end_date is not None else None,
        created_at=now,
        updated_at=now,
        updated_by=actor_name,
        is_active=True,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _serialize_pause(row)


def resume_form4_sla_pause_service(
    db: Session,
    pause_id: int,
    payload: Optional[Form4SlaPauseResume] = None,
    *,
    current_user: str = "system",
    expected_version: Optional[int] = None,
) -> Dict[str, Any]:
    row = (
        db.query(Form4SlaPause)
        .filter(Form4SlaPause.pause_id == pause_id, Form4SlaPause.is_active.is_(True))
        .first()
    )
    if not row:
        raise not_found("فترة إيقاف مهلة نموذج 4", pause_id)

    effective_version = (
        payload.version if (payload is not None and payload.version is not None) else expected_version
    )
    check_version_conflict(row, expected_version=effective_version, table_name="form4_sla_pauses")

    if row.pause_end_date is not None:
        raise _d17_error(
            status.HTTP_409_CONFLICT,
            "FORM4_D17_SLA_PAUSE_ALREADY_RESUMED",
            pause_id=pause_id,
        )

    end_date = (payload.pause_end_date if payload and payload.pause_end_date else None) or cairo_today()
    if end_date < row.pause_start_date:
        raise _d17_error(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "FORM4_D17_SLA_PAUSE_INVALID_RANGE",
            pause_start_date=row.pause_start_date.isoformat(),
            pause_end_date=end_date.isoformat(),
        )

    verify_and_bump_version_or_409(
        row, expected_version=effective_version, table_name="form4_sla_pauses", db=db
    )

    now = _now()
    actor_name = (current_user or "system").strip() or "system"
    row.pause_end_date = end_date
    row.resumed_by = actor_name
    row.resumed_at = now
    row.updated_by = actor_name
    row.updated_at = now
    db.commit()
    db.refresh(row)
    return _serialize_pause(row)


# ── Idempotent SLA Breach Alert Sweep ──

def _existing_sla_alert(
    db: Session,
    import_file_id: int,
    submitted_date_iso: str,
) -> Optional[SystemNotification]:
    rows = (
        db.query(SystemNotification)
        .filter(
            SystemNotification.category == SLA_NOTIFICATION_CATEGORY,
            SystemNotification.msg_code == SLA_NOTIFICATION_CODE,
            SystemNotification.entity_type == "ImportFile",
            SystemNotification.entity_id == import_file_id,
        )
        .order_by(SystemNotification.notification_id.desc())
        .all()
    )
    for row in rows:
        params = row.msg_params if isinstance(row.msg_params, dict) else {}
        if params.get("submitted_date") == submitted_date_iso:
            return row
    return None


def check_form4_sla_alerts_service(
    db: Session,
    *,
    as_of_date: Optional[date] = None,
) -> Dict[str, Any]:
    candidate_ids: Set[int] = set()

    for (fid,) in (
        db.query(ImportFile.import_file_id)
        .filter(ImportFile.is_active.is_(True), ImportFile.form4_request_date.isnot(None))
        .all()
    ):
        candidate_ids.add(fid)

    for (fid,) in (
        db.query(BankingDocumentSession.import_file_id)
        .join(ImportFile, ImportFile.import_file_id == BankingDocumentSession.import_file_id)
        .filter(
            ImportFile.is_active.is_(True),
            BankingDocumentSession.doc_type == "Form 4",
            BankingDocumentSession.is_active.is_(True),
            BankingDocumentSession.import_file_id.isnot(None),
        )
        .all()
    ):
        candidate_ids.add(fid)

    for (fid,) in (
        db.query(BankForm4Record.import_file_id)
        .join(ImportFile, ImportFile.import_file_id == BankForm4Record.import_file_id)
        .filter(
            ImportFile.is_active.is_(True),
            BankForm4Record.is_active.is_(True),
        )
        .all()
    ):
        candidate_ids.add(fid)

    alerts_created = 0
    skipped_duplicates = 0
    breached_files: List[Dict[str, Any]] = []

    for fid in sorted(candidate_ids):
        sla = get_form4_sla_status_service(db, fid, as_of_date=as_of_date)
        if sla["status"] == "NOT_SUBMITTED" or sla["is_completed"] or not sla["is_breached"]:
            continue

        submitted_iso = sla["submitted_date"].isoformat()
        existing = _existing_sla_alert(db, fid, submitted_iso)
        if existing is not None:
            skipped_duplicates += 1
            breached_files.append(
                {
                    "import_file_id": fid,
                    "import_file_code": sla["import_file_code"],
                    "submitted_date": submitted_iso,
                    "net_elapsed_days": sla["net_elapsed_days"],
                    "sla_business_days": sla["sla_business_days"],
                    "notification_id": existing.notification_id,
                    "notification_created": False,
                }
            )
            continue

        params = {
            "import_file_code": sla["import_file_code"],
            "net_elapsed_days": sla["net_elapsed_days"],
            "sla_days": sla["sla_business_days"],
            "submitted_date": submitted_iso,
        }
        notif = SystemNotification(
            title=sm.render_en(SLA_NOTIFICATION_CODE, params, "title")[:200],
            message=sm.render_en(SLA_NOTIFICATION_CODE, params, "body"),
            severity="WARNING",
            category=SLA_NOTIFICATION_CATEGORY,
            entity_type="ImportFile",
            entity_id=fid,
            target_role="MANAGER",
            is_read=False,
            msg_code=SLA_NOTIFICATION_CODE,
            msg_params=params,
        )
        db.add(notif)
        db.flush()
        alerts_created += 1
        breached_files.append(
            {
                "import_file_id": fid,
                "import_file_code": sla["import_file_code"],
                "submitted_date": submitted_iso,
                "net_elapsed_days": sla["net_elapsed_days"],
                "sla_business_days": sla["sla_business_days"],
                "notification_id": notif.notification_id,
                "notification_created": True,
            }
        )

    if alerts_created:
        db.commit()

    return {
        "checked_count": len(candidate_ids),
        "breached_count": len(breached_files),
        "alerts_created": alerts_created,
        "skipped_duplicate_count": skipped_duplicates,
        "breached_files": breached_files,
    }
