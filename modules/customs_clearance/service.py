"""
Phases 6-7 customs preparation and clearance services (CS-01..CS-03, CL-01..CL-05, under-bond / lab).

Every mutating service follows one order (06-07 plan CL-12 / CL-13):
1. validate, 2. write the business rows (record + import file sync), 3. ONE ``db.commit()``,
4. run each side effect (tasks, notification, lifecycle board, audit log, settlement snapshot) through
   ``best_effort``: a failing side effect is logged and rolled back alone, it never undoes the saved business write.
"""
import hashlib
import json
import logging
import os
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple, TypeVar

from fastapi import HTTPException, status
from sqlalchemy import func, or_, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from decimal import Decimal
from modules.common import enum_codes
from modules.common.decimal_money import q_money, to_decimal
from modules.common.errors import CodedHTTPException, best_effort
from modules.common.file_tracking import set_file_tracking
from modules.common.system_messages import SysMsg, msg, render_en
from modules.common.validators import ensure_file_open, not_null_columns
from modules.import_files.model import ImportFile

from . import repository as repo
from .model import ClearanceExpenseInvoice, ClearanceFollowupLog, CustomsClearanceRecord
from .declaration_46_service import (
    apply_revised_estimate_fields,
    save_revised_estimate_service,
    get_approved_booking_freight_service,
)
from .schemas import (
    ClearanceExpenseInvoiceCreate,
    ClearanceExpenseInvoiceResponse,
    ClearanceFollowupLogCreate,
    ClearanceFollowupLogResponse,
    ClearanceInvoicesSummaryResponse,
    CompleteReleaseSubmit,
    CustomsBrokerAuthorizationSubmit,
    CustomsClearanceCreate,
    CustomsClearanceUpdate,
    CustomsDeclaration46Submit,
    CustomsDutyPaymentSubmit,
    CustomsFinalReleaseSubmit,
    CustomsInspectionSamplingSubmit,
    DeliveryOrderPaymentSubmit,
    DutyComponentsReconcileResponse,
    DutyComponentsReconcileSubmit,
    DutyPaymentRequestSubmit,
    DutyPaymentSubmit,
    ExemptionResolutionSubmit,
    FinalDutyAssessmentSubmit,
    LabTestResultSubmit,
    NafezaBankLinkSubmit,
    NafezaBankLinkWebhookPayload,
    TariffCodingSubmit,
    UnderBondReleaseSubmit,
)
from .validators import (
    DUTY_COMPONENT_FIELDS,
    DUTY_SOURCE_LOCAL_ESTIMATE,
    DUTY_SOURCE_NAFEZA_ACTUAL,
    EXEMPTION_FOLLOWUP_REQUIRED_STATUSES,
    FINAL_RELEASE_STATUS,
    LAB_CONFORMING,
    MONEY_TOLERANCE,
    acid_expiry_date,
    build_actual_duty_zero_conflict_error,
    coded_error,
    has_conflicting_zero_actual_duty,
    is_assessed,
    is_declaration_locked,
    is_duty_fully_paid,
    reconcile_duty_target_total,
    validate_acid_not_expired_for_release,
    validate_bank_receipt_no,
    validate_delete_allowed,
    validate_duty_payment_amount,
    validate_exemption_resolution_for_payment,
    validate_exemption_resolution_inputs,
    validate_lab_result_open,
    validate_not_locked,
    validate_not_paid,
    validate_not_released,
    validate_reconcile_components_sum,
    validate_reconcile_source_policy,
    validate_release_not_quarantined,
    validate_release_payment,
    validate_release_permit_no,
    validate_release_regulatory_requirements,
    validate_settlement_open,
    validate_under_bond_allowed,
    SETTLEMENT_LOCKED_STATUSES,
)

logger = logging.getLogger(__name__)

T = TypeVar("T")

SYSTEM_USER = "System"
CODE_ATTEMPTS = 3
_CODE_COLUMNS = ("customs_clearance_records.clearance_code", "clearance_expense_invoices.invoice_code")
_FILE_NOT_FOUND = "ملف الشحنة الاستيرادية غير موجود أو محذوف."
_RECORD_NOT_FOUND = "سجل التخليص الجمركي والمعاينة غير موجود."

# CL-05 aggregates: explicit CLEARANCE_EXPENSE_CATEGORY code sets (legacy labels are normalized on read).
CLEARANCE_FEE_CATEGORIES = frozenset({"BROKER_FEES", "OTHER_CLEARANCE"})
PORT_DUES_CATEGORIES = frozenset({"PORT_DUES_WHARFAGE", "STORAGE_DEMURRAGE"})
HANDLING_CATEGORIES = frozenset({"STEVEDORING_HANDLING"})
# Free-text rows that match no category code keep the historical keyword split (same numbers as before).
_LEGACY_KEYWORDS = {
    "clearance": ("broker", "أتعاب", "تخليص", "clearance"),
    "port": ("port", "نولون", "wharfage", "storage", "أرضيات", "موانئ"),
    "handling": ("handling", "stevedoring", "عتالة", "تفريغ", "حمالة"),
}
_CODE_BUCKETS = (
    ("clearance", CLEARANCE_FEE_CATEGORIES),
    ("port", PORT_DUES_CATEGORIES),
    ("handling", HANDLING_CATEGORIES),
)

# CL-04: an explicit null may not clear these (NOT NULL columns and money amounts).
_MONEY_UPDATE_FIELDS = frozenset({
    "cif_base_amount", "commercial_cif_base_amount", "customs_assessed_cif_egp", "customs_assessed_cif_usd", "valuation_uplift_amount_egp", "customs_exchange_rate", "estimated_duty_total", "delivery_order_fees", *DUTY_COMPONENT_FIELDS,
})


# ── Single-language storage: system texts are message codes + English render ──
def _render(m: SysMsg, part: str, **english_overrides) -> str:
    """English render of ``m``; ``english_overrides`` replace params for the English text only (e.g. an
    enum label instead of its code), ``m.params`` keeps the language-independent values."""
    params = dict(m.params)
    params.update(english_overrides)
    return render_en(m.code, params, part)


def _task_fields(m: SysMsg, **english_overrides) -> dict:
    """SmartTask title/description (English) + message code."""
    return {
        "title": _render(m, "title", **english_overrides)[:255],
        "description": _render(m, "body", **english_overrides),
        "msg_code": m.code,
        "msg_params": m.params,
    }


def _notification_fields(m: SysMsg, **english_overrides) -> dict:
    """SystemNotification title/message (English) + message code."""
    return {
        "title": _render(m, "title", **english_overrides)[:200],
        "message": _render(m, "body", **english_overrides),
        "msg_code": m.code,
        "msg_params": m.params,
    }


def _money(value) -> float:
    return round(float(value or 0.0), 2)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def duty_components_total(source: Any) -> float:
    """CL-03: the ONE duty-total formula (create, PUT and CL-02): rounded sum of the seven components."""
    return round(sum(float(getattr(source, name, 0.0) or 0.0) for name in DUTY_COMPONENT_FIELDS), 2)


def _apply_unrounded_variance(record: CustomsClearanceRecord) -> None:
    """Variance of actual vs estimated duty: amount unrounded, percentage rounded to 2 (only when est > 0)."""
    est = float(record.estimated_duty_total or 0.0)
    if est > 0:
        record.duty_variance_amount = float(record.actual_duty_total or 0.0) - est
        record.duty_variance_percentage = round((record.duty_variance_amount / est) * 100, 2)


# ── Transaction helpers ──────────────────────────────────────────────────────

def _commit_write(db: Session, write: Callable[[], T]) -> T:
    """Run the business ``write`` and commit once. A concurrent clash on a generated reference code
    (clearance / invoice code) rolls back and rebuilds the write with a fresh code."""
    for attempt in range(1, CODE_ATTEMPTS + 1):
        result = write()
        try:
            db.commit()
            return result
        except IntegrityError as exc:
            db.rollback()
            if not any(column in str(exc.orig) for column in _CODE_COLUMNS):
                raise
            if attempt == CODE_ATTEMPTS:
                raise coded_error(
                    status.HTTP_409_CONFLICT,
                    "CC_REFERENCE_CODE_CONFLICT",
                    "تعذر توليد كود مرجعي فريد بسبب عمليات متزامنة، يرجى إعادة المحاولة.",
                )
            logger.info("Customs clearance reference code taken concurrently; retrying (%s/%s)", attempt, CODE_ATTEMPTS)
    raise AssertionError("unreachable")  # pragma: no cover


def _follow_up(db: Session, label: str, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
    """A side effect after the main commit: committed on success, rolled back and logged on failure."""
    def run() -> None:
        fn(*args, **kwargs)
        db.commit()

    best_effort(db, run, label)


def _require_import_file(db: Session, import_file_id: int, detail: str = _FILE_NOT_FOUND) -> ImportFile:
    imp_file = (
        db.query(ImportFile)
        .filter(ImportFile.import_file_id == import_file_id, ImportFile.is_active == True)  # noqa: E712
        .first()
    )
    if not imp_file:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=detail)
    ensure_file_open(imp_file)
    return imp_file


def _file_label(imp_file: ImportFile) -> str:
    return imp_file.import_file_code or f"IMP-{imp_file.import_file_id}"


def _find_or_new_record(db: Session, imp_file: ImportFile, user: str, **new_fields: Any) -> CustomsClearanceRecord:
    """The file's active clearance record, or a new pending one built from ``new_fields``."""
    record = repo.get_active_clearance_for_file(db, imp_file.import_file_id)
    if record:
        return record
    record = CustomsClearanceRecord(
        clearance_code=repo.generate_customs_clearance_code(db),
        import_file_id=imp_file.import_file_id,
        owner=imp_file.owner or user,
        created_by=user,
        updated_by=user,
        **new_fields,
    )
    db.add(record)
    return record


def _touch(row: Any, user: str) -> None:
    row.updated_at = _now()
    row.updated_by = user


def _cas_if_existing(db: Session, record: CustomsClearanceRecord, expected_version: Optional[int]) -> None:
    """Enforce CAS optimistic locking on an existing persisted CustomsClearanceRecord."""
    if record.customs_clearance_id is not None:
        from modules.common.record_version import verify_and_bump_version_or_409
        verify_and_bump_version_or_409(
            record, expected_version, table_name="customs_clearance_records", db=db
        )


def _raise_progress(imp_file: ImportFile, floor: float) -> None:
    if (imp_file.progress_percent or 0.0) < floor:
        imp_file.progress_percent = floor


# ── Side effects (run through _follow_up) ────────────────────────────────────

def _complete_tasks(
    db: Session,
    import_file_id: int,
    task_types: Sequence[str],
    note_msg: SysMsg,
    user: str,
    *,
    reminder_types: Sequence[str] = (),
    note_part: str = "note",
    task_codes: Sequence[str] = (),
    open_statuses: Optional[Sequence[str]] = None,
) -> None:
    """Close the file's open SmartTasks of ``task_types`` (plus legacy ``task_codes`` and ``reminder_types``); the English note goes to
    ``SmartTask.notes``."""
    from modules.smart_tasks.model import SmartTask

    match = SmartTask.task_type.in_(list(task_types))
    if reminder_types:
        match = or_(match, SmartTask.reminder_type.in_(list(reminder_types)))
    if task_codes:
        match = or_(match, SmartTask.task_code.in_(list(task_codes)))
    query = db.query(SmartTask).filter(SmartTask.import_file_id == import_file_id, match)
    if open_statuses:
        query = query.filter(SmartTask.status.in_(list(open_statuses)))
    else:
        query = query.filter(SmartTask.status != "Completed")
    note = _render(note_msg, note_part)
    for task in query.all():
        task.status = "Completed"
        task.notes = note
        task.updated_at = _now()
        task.updated_by = user


def _dispatch_task(
    db: Session,
    imp_file_id: int,
    existing_types: Sequence[str],
    task_msg: SysMsg,
    task_type: str,
    priority: str,
    assigned_user: str,
    due_in_days: int,
    user: str,
) -> None:
    """Create the downstream SmartTask unless the file already has one of ``existing_types``."""
    from modules.smart_tasks.model import SmartTask

    exists = (
        db.query(SmartTask)
        .filter(SmartTask.import_file_id == imp_file_id, SmartTask.task_type.in_(list(existing_types)))
        .first()
    )
    if exists:
        return
    imp_file = db.query(ImportFile).filter(ImportFile.import_file_id == imp_file_id).first()
    db.add(SmartTask(
        task_code=f"TASK-{uuid.uuid4().hex[:8].upper()}",
        import_file_id=imp_file_id,
        import_file_code=_file_label(imp_file) if imp_file else None,
        **_task_fields(task_msg),
        task_type=task_type,
        priority=priority,
        status="Pending",
        assigned_user=assigned_user,
        due_date=(_now() + timedelta(days=due_in_days)).strftime("%Y-%m-%d"),
        created_by=user,
    ))


def _notify(db: Session, import_file_id: int, m: SysMsg) -> None:
    from modules.notifications.model import SystemNotification

    db.add(SystemNotification(
        **_notification_fields(m),
        category="STAGE_PROGRESSION",
        severity="INFO",
        entity_type="ImportFile",
        entity_id=import_file_id,
        target_role="ALL",
        is_read=False,
    ))


def _advance(db: Session, import_file_id: int, **kwargs: Any) -> None:
    from modules.lifecycle_board.service import advance_lifecycle_step_service

    advance_lifecycle_step_service(db=db, import_file_id=import_file_id, **kwargs)


def _audit(db: Session, record_id: int, record_code: str, action: str, user: str,
           old_data: Optional[Dict[str, Any]] = None, new_data: Optional[Dict[str, Any]] = None) -> None:
    from modules.audit_logs.service import AuditLogService

    AuditLogService(db).log_activity(
        entity_type="CustomsClearanceRecord",
        entity_id=record_id,
        entity_code=record_code,
        action=action,
        old_data=old_data,
        new_data=new_data,
        performed_by=user,
    )


def _step_follow_ups(
    db: Session,
    step: str,
    import_file_id: int,
    *,
    user: str,
    complete_types: Sequence[str],
    note_msg: SysMsg,
    reminder_types: Sequence[str] = (),
    task_codes: Sequence[str] = (),
    dispatch: Optional[Dict[str, Any]] = None,
    lifecycle: Optional[Dict[str, Any]] = None,
) -> None:
    """The standard side effects of a CS/CL step: close its tasks, open the next task, notify, advance the board."""
    _follow_up(
        db,
        f"{step} task completion",
        _complete_tasks,
        db,
        import_file_id,
        complete_types,
        note_msg,
        user,
        reminder_types=reminder_types,
        task_codes=task_codes,
    )
    if dispatch:
        _follow_up(db, f"{step} downstream task", _dispatch_task, db, import_file_id, user=user, **dispatch)
    _follow_up(db, f"{step} notification", _notify, db, import_file_id, note_msg)
    if lifecycle:
        _follow_up(db, f"{step} lifecycle advance", _advance, db, import_file_id, **lifecycle)


# ── Generic record CRUD ──────────────────────────────────────────────────────

def create_customs_clearance_service(
    db: Session, schema: CustomsClearanceCreate, user: str = SYSTEM_USER
) -> CustomsClearanceRecord:
    imp_file = _require_import_file(db, schema.import_file_id, "ملف الشحنة الاستيرادية المرتكز عليه غير موجود أو محذوف.")

    # ACID Expiry Guard: no clearance with an expired ACID (an unparseable date is a 400, never skipped).
    expiry = acid_expiry_date(imp_file)
    if expiry and expiry < date.today():
        raise HTTPException(
            status_code=400,
            detail=f"لا يمكن فتح بيان تخليص جمركي — رقم ACID الخاص بهذا الملف منتهي الصلاحية في {expiry}. يجب تجديد ACID أولاً.",
        )

    existing = repo.get_active_clearance_for_file(db, schema.import_file_id)
    if existing:
        raise HTTPException(
            status_code=400,
            detail=f"يوجد بالفعل بيان تخليص جمركي مسجل لهذا الملف الاستيرادي (كود البيان: {existing.clearance_code}). يرجى مراجعة وتحديث البيان الحالي بدلاً من إنشاء بيان مكرر.",
        )

    def write() -> CustomsClearanceRecord:
        now = _now()
        record = CustomsClearanceRecord(
            clearance_code=repo.generate_customs_clearance_code(db),
            import_file_id=schema.import_file_id,
            declaration_46_no=schema.declaration_46_no,
            declaration_46_date=schema.declaration_46_date,
            tariff_coding_date=schema.tariff_coding_date,
            bank_link_accepted_date=schema.bank_link_accepted_date,
            duty_payment_requested_date=schema.duty_payment_requested_date,
            customs_office_name=schema.customs_office_name,
            channel_type=schema.channel_type,
            cif_base_amount=schema.customs_assessed_cif_egp if (schema.customs_assessed_cif_egp and schema.customs_assessed_cif_egp > 0) else schema.cif_base_amount,
            commercial_cif_base_amount=schema.commercial_cif_base_amount,
            customs_assessed_cif_egp=schema.customs_assessed_cif_egp,
            customs_assessed_cif_usd=schema.customs_assessed_cif_usd,
            is_valuation_uplifted=schema.is_valuation_uplifted,
            valuation_uplift_amount_egp=schema.valuation_uplift_amount_egp,
            valuation_uplift_reason=schema.valuation_uplift_reason,
            customs_exchange_rate=schema.customs_exchange_rate,
            inspection_date=schema.inspection_date or now,
            regulatory_bodies=schema.regulatory_bodies,
            inspection_notes=schema.inspection_notes,
            import_duty_amount=schema.import_duty_amount,
            vat_amount=schema.vat_amount,
            schedule_tax_amount=schema.schedule_tax_amount,
            development_fee_amount=schema.development_fee_amount,
            customs_service_fees=schema.customs_service_fees,
            wht_amount=schema.wht_amount,
            lab_service_fees=schema.lab_service_fees,
            estimated_duty_total=schema.estimated_duty_total,
            duty_variance_amount=schema.duty_variance_amount,
            duty_variance_percentage=schema.duty_variance_percentage,
            duty_variance_reason=schema.duty_variance_reason,
            nafeza_assessment_json=schema.nafeza_assessment_json or {},
            port_arrival_date=schema.port_arrival_date,
            delivery_order_number=schema.delivery_order_number,
            delivery_order_expiry=schema.delivery_order_expiry,
            free_days_allowed=schema.free_days_allowed,
            port_gate_out_date=schema.port_gate_out_date,
            owner=schema.owner or user,
            notes=schema.notes,
            created_at=now,
            updated_at=now,
            created_by=user,
            updated_by=user,
        )
        record.total_duty_payable = duty_components_total(record)
        record.actual_duty_total = schema.actual_duty_total if schema.actual_duty_total > 0 else record.total_duty_payable
        _apply_unrounded_variance(record)
        if schema.declaration_46_no:
            _require_import_file(db, schema.import_file_id).form46_no = schema.declaration_46_no
        db.add(record)
        return record

    record = _commit_write(db, write)
    record_id, code = record.customs_clearance_id, record.clearance_code

    _follow_up(db, "CustomsClearanceRecord create audit", _audit, db, record_id, code, "CREATE", user,
               new_data=schema.model_dump(mode="json", exclude_unset=True))
    _follow_up(db, "Lifecycle advance STEP_12->STEP_13", _advance, db, schema.import_file_id,
               completed_step_code="STEP_12", target_step_codes=["STEP_13"],
               notes_msg=msg("CC_RECORD_OPENED", clearance_code=code), assigned_user="Customs Broker")
    db.refresh(record)
    return record


def get_customs_clearance_service(db: Session, record_id: int) -> CustomsClearanceRecord:
    record = repo.get_customs_clearance_by_id(db, record_id)
    if not record:
        raise HTTPException(status_code=404, detail=_RECORD_NOT_FOUND)
    return record


def list_customs_clearances_service(
    db: Session,
    include_inactive: bool = False,
    import_file_id: Optional[int] = None,
    status: Optional[str] = None,
    search: Optional[str] = None,
    skip: Optional[int] = None,
    limit: Optional[int] = None,
) -> Tuple[List[CustomsClearanceRecord], int]:
    return repo.get_customs_clearance_list(
        db,
        include_inactive=include_inactive,
        import_file_id=import_file_id,
        status=status,
        search=search,
        skip=skip,
        limit=limit,
    )


def _normalize_clearance_update(data: Dict[str, Any]) -> Dict[str, Any]:
    """Tier-3 fields of a generic update: legacy labels -> enum codes (unknown values unchanged)."""
    if data.get("release_type") is not None:
        data["release_type"] = enum_codes.normalize(enum_codes.RELEASE_TYPE, data["release_type"])
    for field_name in ("regulatory_bodies", "sampled_regulatory_bodies"):
        if data.get(field_name) is not None:
            data[field_name] = enum_codes.normalize_list(enum_codes.REGULATORY_BODY, data[field_name])
    return data


def update_customs_clearance_service(
    db: Session, record_id: int, schema: CustomsClearanceUpdate, user: str = SYSTEM_USER
) -> CustomsClearanceRecord:
    """Generic PUT (CL-04): workflow / payment / derived fields are not in the schema (ignored when sent);
    an explicit null on a NOT NULL or money field is a 400. On an assessed record (``validators.is_assessed``) a PUT
    never writes total_duty_payable / actual_duty_total and a duty-component change is a 409 (re-assess via CL-02);
    before assessment the total is the CL-03 component sum."""
    record = get_customs_clearance_service(db, record_id)
    ensure_file_open(db, record.import_file_id)
    imp_file = db.query(ImportFile).filter(ImportFile.import_file_id == record.import_file_id).first()
    validate_not_locked(record, imp_file)
    data = _normalize_clearance_update(schema.model_dump(exclude_unset=True))
    data.pop("version", None)
    duty_costing_fields = set(DUTY_COMPONENT_FIELDS) | {
        "cif_base_amount", "commercial_cif_base_amount", "customs_assessed_cif_egp", "customs_assessed_cif_usd",
        "valuation_uplift_amount_egp", "customs_exchange_rate", "estimated_duty_total",
        "total_duty_payable", "actual_duty_total", "duty_paid_amount", "delivery_order_fees",
    }
    if any(k in data for k in duty_costing_fields):
        validate_settlement_open(db, record.import_file_id, "الرسوم الجمركية")
    from modules.common.record_version import check_version_conflict, verify_and_bump_version_or_409
    check_version_conflict(record, schema.version, table_name="customs_clearance_records")
    protected = not_null_columns(CustomsClearanceRecord) | _MONEY_UPDATE_FIELDS
    nulls = sorted(name for name, value in data.items() if value is None and name in protected)
    if nulls:
        raise coded_error(
            status.HTTP_400_BAD_REQUEST,
            "CC_UPDATE_NULL_NOT_ALLOWED",
            "لا يمكن مسح قيمة حقل إلزامي أو مبلغ مالي: " + ", ".join(nulls),
            fields=",".join(nulls),
        )
    changed_components = sorted(name for name in data if name in DUTY_COMPONENT_FIELDS)
    if changed_components and is_assessed(record):
        raise coded_error(
            status.HTTP_409_CONFLICT,
            "CC_ASSESSED_COMPONENTS_LOCKED",
            "لا يمكن تعديل بنود الرسوم الجمركية بعد احتسابها. استخدم إعادة احتساب الرسوم النهائية (CL-02).",
            fields=",".join(changed_components),
        )
    old_data = {name: getattr(record, name, None) for name in data}

    def write() -> CustomsClearanceRecord:
        target = get_customs_clearance_service(db, record_id)
        verify_and_bump_version_or_409(target, schema.version, table_name="customs_clearance_records", db=db)
        for name, value in data.items():
            setattr(target, name, value)
        if "customs_assessed_cif_egp" in data and data["customs_assessed_cif_egp"] is not None:
            target.cif_base_amount = q_money(data["customs_assessed_cif_egp"])
        if to_decimal(target.customs_assessed_cif_egp) > to_decimal(target.commercial_cif_base_amount) > 0:
            target.is_valuation_uplifted = True
            if not target.valuation_uplift_amount_egp:
                target.valuation_uplift_amount_egp = q_money(
                    to_decimal(target.customs_assessed_cif_egp) - to_decimal(target.commercial_cif_base_amount)
                )
        if not is_assessed(target) and getattr(target, "actual_duty_source", None) != DUTY_SOURCE_LOCAL_ESTIMATE:
            # Not assessed yet: the CL-03 component sum; the assessed totals are never written by a PUT.
            target.total_duty_payable = duty_components_total(target)
            if not target.actual_duty_total:
                target.actual_duty_total = target.total_duty_payable
        _apply_unrounded_variance(target)
        _touch(target, user)
        if data.get("declaration_46_no"):
            imp_file = db.query(ImportFile).filter(ImportFile.import_file_id == target.import_file_id).first()
            if imp_file:
                imp_file.form46_no = data["declaration_46_no"]
        return target

    record = _commit_write(db, write)
    db.refresh(record)
    audit_new_data = schema.model_dump(mode="json", exclude_unset=True)
    audit_new_data["version"] = record.version
    _follow_up(db, "CustomsClearanceRecord update audit", _audit, db, record.customs_clearance_id,
               record.clearance_code, "UPDATE", user,
               old_data={k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in old_data.items()},
               new_data=audit_new_data)
    db.refresh(record)
    return record


def delete_customs_clearance_service(
    db: Session, record_id: int, user: str = SYSTEM_USER, expected_version: Optional[int] = None
) -> bool:
    from modules.common.record_version import verify_and_bump_version_or_409
    record = get_customs_clearance_service(db, record_id)
    ensure_file_open(db, record.import_file_id)
    validate_settlement_open(db, record.import_file_id, "سجل التخليص الجمركي")
    imp_file = db.query(ImportFile).filter(ImportFile.import_file_id == record.import_file_id).first()
    validate_delete_allowed(record, imp_file)
    verify_and_bump_version_or_409(record, expected_version, table_name="customs_clearance_records", db=db)
    record.is_active = False
    _touch(record, user)
    db.commit()
    _follow_up(db, "CustomsClearanceRecord delete audit", _audit, db, record.customs_clearance_id,
               record.clearance_code, "DELETE", user)
    return True


soft_delete_customs_clearance_service = delete_customs_clearance_service


def restore_customs_clearance_service(
    db: Session, record_id: int, user: str = SYSTEM_USER, expected_version: Optional[int] = None
) -> CustomsClearanceRecord:
    from modules.common.record_version import verify_and_bump_version_or_409
    record = repo.get_customs_clearance_by_id(db, record_id, include_inactive=True)
    if not record:
        raise HTTPException(status_code=404, detail="السجل المطلوب استعادته غير موجود.")
    ensure_file_open(db, record.import_file_id)
    validate_settlement_open(db, record.import_file_id, "سجل التخليص الجمركي")
    other = repo.get_active_clearance_for_file(db, record.import_file_id, exclude_record_id=record.customs_clearance_id)
    if other:
        raise coded_error(
            status.HTTP_409_CONFLICT,
            "CC_RESTORE_DUPLICATE_ACTIVE",
            f"يوجد بيان تخليص نشط آخر لنفس الملف ({other.clearance_code}).",
            clearance_code=other.clearance_code,
        )
    verify_and_bump_version_or_409(record, expected_version, table_name="customs_clearance_records", db=db)
    record.is_active = True
    _touch(record, user)
    db.commit()
    db.refresh(record)
    return record


# ── CS-01: customs broker authorization ──────────────────────────────────────

def _generate_mandate_letter(
    db: Session, record_id: int, payload: CustomsBrokerAuthorizationSubmit, broker_name: str,
    broker_license: Optional[str], user: str,
) -> None:
    from modules.formal_letters.schemas import FormalLetterGenerateRequest
    from modules.formal_letters.service import generate_formal_letter_service

    if not broker_license or not broker_license.strip():
        logger.info("Skipping mandate letter generation for clearance record %s: broker_license is empty", record_id)
        return

    letter_req = FormalLetterGenerateRequest(
        import_file_id=payload.import_file_id,
        template_type="customs_broker_mandate",
        recipient_name=f"السيد مدير عام {payload.customs_office_name or 'جمارك الإسكندرية'}",
        broker_name=broker_name,
        broker_license=broker_license.strip(),
        custom_notes=payload.authorization_notes,
    )
    created_letter = generate_formal_letter_service(db, letter_req, user=user)
    if created_letter and created_letter.letter_code:
        record = repo.get_customs_clearance_by_id(db, record_id, include_inactive=True)
        record.mandate_letter_code = created_letter.letter_code


def authorize_customs_broker_service(
    db: Session,
    payload: CustomsBrokerAuthorizationSubmit,
    user: str = SYSTEM_USER,
    actor: Optional[Any] = None,
) -> CustomsClearanceRecord:
    """BP-027 / CS-01: broker delegation on the record + ImportFile sync (progress >= 80%), then the CS-01 tasks,
    the CS-02 task, a notification, the optional mandate letter and the STEP_12 -> STEP_13 board advance."""
    _require_import_file(db, payload.import_file_id, "ملف الشحنة الاستيرادية المطلوب غير موجود أو محذوف.")

    from modules.common.action_blocking_policy import (
        enforce_or_override_action_block,
        get_clearance_block_reasons_for_file,
    )
    d25_reasons = get_clearance_block_reasons_for_file(db, payload.import_file_id)
    if d25_reasons:
        enforce_or_override_action_block(
            db,
            import_file_id=payload.import_file_id,
            action_type="START_CLEARANCE",
            entity_type="CustomsClearanceRecord",
            entity_id=None,
            blocking_reasons=d25_reasons,
            actor_user=actor,
            manager_override=bool(getattr(payload, "manager_override", False)),
            override_reason=getattr(payload, "override_reason", None),
            follow_up_owner=getattr(payload, "follow_up_owner", None),
            follow_up_due_date=getattr(payload, "follow_up_due_date", None),
            commit=False,
        )

    from modules.external_service_providers.model import ExternalServiceProvider
    broker = (
        db.query(ExternalServiceProvider)
        .filter(ExternalServiceProvider.provider_id == payload.broker_id, ExternalServiceProvider.is_active == True)  # noqa: E712
        .first()
    )
    if not broker:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="المخلص الجمركي المختار غير مسجل أو محذوف.")
    broker_id, broker_name, broker_license = broker.provider_id, broker.partner_name, broker.clearance_license_number

    delegation_no = payload.delegation_number.strip()
    if len(delegation_no) < 3:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="رقم التفويض الإلكتروني يجب ألا يقل عن 3 أحرف/أرقام.")
    delegation_dt = payload.delegation_date or _now()

    def write():
        imp_file = _require_import_file(db, payload.import_file_id)
        record = _find_or_new_record(
            db, imp_file, user,
            customs_office_name=payload.customs_office_name,
            status="Broker Authorized - Ready for 46",
        )
        _cas_if_existing(db, record, payload.version)
        record.broker_id = broker_id
        record.broker_name = broker_name
        record.delegation_number = delegation_no
        record.delegation_date = delegation_dt
        record.delegation_status = "Authorized"
        if payload.customs_office_name:
            record.customs_office_name = payload.customs_office_name
        if payload.authorization_notes:
            record.authorization_notes = payload.authorization_notes
        if record.status in ("Inspection In Progress", "Open", "Draft"):
            record.status = "Broker Authorized - Ready for 46"
        _touch(record, user)

        imp_file.broker_id = broker_id
        imp_file.broker_name = broker_name
        imp_file.customs_broker_delegation_no = delegation_no
        imp_file.customs_broker_delegated_at = delegation_dt
        imp_file.customs_broker_authorization_status = "Authorized"
        imp_file.current_module = "Phase 6 - Customs Preparation"
        set_file_tracking(imp_file, stage_code="CUSTOMS_BROKER_AUTHORIZED", next_action=msg("NA_CS_PAY_DELIVERY_ORDER"))
        _raise_progress(imp_file, 80.0)
        _touch(imp_file, user)
        return record, _file_label(imp_file)

    record, file_label = _commit_write(db, write)
    record_id = record.customs_clearance_id
    broker_msg = msg("CC_BROKER_AUTHORIZED", broker_name=broker_name, import_file_code=file_label, delegation_no=delegation_no)

    if payload.generate_mandate_letter:
        _follow_up(db, "CS-01 mandate letter", _generate_mandate_letter, db, record_id, payload, broker_name, broker_license, user)
    _step_follow_ups(
        db, "CS-01", payload.import_file_id, user=user,
        complete_types=("CUSTOMS_BROKER_ASSIGNMENT", "CS-01"), note_msg=broker_msg,
        dispatch=dict(
            existing_types=("DELIVERY_ORDER_PAYMENT", "CS-02"),
            task_msg=msg("CC_TASK_DELIVERY_ORDER_PAYMENT", import_file_code=file_label, broker_name=broker_name,
                         delegation_no=delegation_no),
            task_type="DELIVERY_ORDER_PAYMENT", priority="High", assigned_user="Logistics Operations", due_in_days=3,
        ),
        lifecycle=dict(
            completed_step_code="STEP_12", target_step_codes=["STEP_13"], notes_msg=broker_msg,
            assigned_user="Customs Broker", next_action_msg=msg("NA_CS_PAY_DELIVERY_ORDER"), min_progress_percent=80.0,
        ),
    )
    db.refresh(record)
    return record


# ── CS-02: delivery order payment ────────────────────────────────────────────

def record_delivery_order_payment_service(
    db: Session,
    payload: DeliveryOrderPaymentSubmit,
    user: str = SYSTEM_USER,
) -> CustomsClearanceRecord:
    """CS-02: shipping-line D/O payment + receipt on the record, ImportFile sync (progress >= 83%), then tasks,
    notification and the STEP_13 board step."""
    _require_import_file(db, payload.import_file_id)

    do_number = payload.delivery_order_number.strip()
    if len(do_number) < 3:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="رقم إذن التسليم الملاحي يجب ألا يقل عن 3 أحرف/أرقام.")
    payment_ref = payload.delivery_order_payment_ref.strip()
    if len(payment_ref) < 2:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="رقم إيصال أو مرجع سداد مصاريف التوكيل الملاحي مطلوب.")

    shipping_agent_name = payload.shipping_agent_name
    if payload.shipping_agent_id:
        from modules.external_service_providers.model import ExternalServiceProvider
        agent = (
            db.query(ExternalServiceProvider)
            .filter(ExternalServiceProvider.provider_id == payload.shipping_agent_id, ExternalServiceProvider.is_active == True)  # noqa: E712
            .first()
        )
        if not agent:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="التوكيل / الخط الملاحي المختار غير مسجل أو محذوف.")
        shipping_agent_name = agent.partner_name

    do_dt = payload.delivery_order_date or _now()
    paid_dt = payload.delivery_order_paid_at or _now()
    expiry_dt = payload.delivery_order_expiry

    # Check original B/L completeness advisory warning (non-blocking)
    try:
        from modules.original_documents_collection.service import (
            OriginalDocumentsCollectionRepository,
            check_bl_originals_completeness,
        )
        orig_session = OriginalDocumentsCollectionRepository.get_by_import_file(db, payload.import_file_id)
        if orig_session and orig_session.documents_list:
            bl_finding = check_bl_originals_completeness(orig_session.documents_list, payload.import_file_id, db)
            if bl_finding:
                logger.warning("Delivery order recorded with incomplete B/L set: %s", bl_finding["message_en"])
    except Exception as exc:
        logger.warning("Failed checking original B/L completeness for import_file_id=%s: %s", payload.import_file_id, exc)

    def write():
        imp_file = _require_import_file(db, payload.import_file_id)
        record = _find_or_new_record(db, imp_file, user, status="D/O Received - Ready for 46")
        _cas_if_existing(db, record, payload.version)
        record.delivery_order_number = do_number
        record.delivery_order_date = do_dt
        record.delivery_order_expiry = expiry_dt
        record.free_days_allowed = payload.free_days_allowed
        if payload.shipping_agent_id:
            record.shipping_agent_id = payload.shipping_agent_id
        if shipping_agent_name:
            record.shipping_agent_name = shipping_agent_name
        record.delivery_order_fees = payload.delivery_order_fees
        record.delivery_order_currency = payload.delivery_order_currency
        record.delivery_order_payment_ref = payment_ref
        record.delivery_order_paid_at = paid_dt
        record.delivery_order_status = "Paid & Received"
        if payload.delivery_order_file_url:
            record.delivery_order_file_url = payload.delivery_order_file_url
        if payload.notes:
            record.delivery_order_notes = payload.notes
        if payload.delivery_order_requested_at:
            assess_json = dict(record.nafeza_assessment_json or {})
            assess_json["delivery_order_requested_at"] = payload.delivery_order_requested_at.isoformat()
            record.nafeza_assessment_json = assess_json
        if record.status in ("Inspection In Progress", "Open", "Draft", "Broker Authorized - Ready for 46"):
            record.status = "D/O Received - Ready for 46"
        _touch(record, user)

        imp_file.delivery_order_no = do_number
        imp_file.delivery_order_date = do_dt
        imp_file.delivery_order_expiry_date = expiry_dt
        imp_file.delivery_order_status = "PAID_AND_RECEIVED"
        imp_file.current_module = "Phase 6 - Customs Preparation"
        set_file_tracking(imp_file, stage_code="DELIVERY_ORDER_PAID", next_action=msg("NA_CS_REGISTER_DECLARATION_46"))
        _raise_progress(imp_file, 83.0)
        _touch(imp_file, user)
        return record, _file_label(imp_file)

    record, file_label = _commit_write(db, write)
    expiry_str = expiry_dt.strftime("%Y-%m-%d") if hasattr(expiry_dt, "strftime") else str(expiry_dt)
    do_msg = msg(
        "CC_DELIVERY_ORDER_PAID",
        import_file_code=file_label,
        shipping_agent_name=shipping_agent_name or "-",
        do_number=do_number,
        expiry_date=expiry_str,
    )
    _step_follow_ups(
        db, "CS-02", payload.import_file_id, user=user,
        complete_types=("DELIVERY_ORDER_PAYMENT", "CS-02"),
        reminder_types=("Arrival Notice Payment", "Delivery Order Payment"),
        task_codes=("TSK-ARV-00009",),
        note_msg=do_msg,
        dispatch=dict(
            existing_types=("CUSTOMS_DECLARATION_46", "CS-03"),
            task_msg=msg("CC_TASK_DECLARATION_46", import_file_code=file_label, do_number=do_number, expiry_date=expiry_str),
            task_type="CUSTOMS_DECLARATION_46", priority="High", assigned_user="Customs Broker", due_in_days=2,
        ),
        lifecycle=dict(
            completed_step_code="STEP_12", target_step_codes=["STEP_13"], notes_msg=do_msg, assigned_user="Customs Broker",
            next_action_msg=msg("NA_CS_REGISTER_DECLARATION_46"), min_progress_percent=83.0,
        ),
    )
    db.refresh(record)
    return record


# ── TASK-BE-10: Tax Coding & Bank Linkage on Nafeza before Form 4 ─────────────

def record_tariff_coding_service(
    db: Session,
    payload: TariffCodingSubmit,
    user: str = SYSTEM_USER,
) -> CustomsClearanceRecord:
    """TASK-BE-10: Records item tax coding sheet completion (tariff_coding_date) on customs clearance record,
    and synchronizes with BankingDocumentSession if present."""
    imp_file = _require_import_file(db, payload.import_file_id)
    coding_dt = payload.tariff_coding_date or _now()

    def write():
        record = _find_or_new_record(db, imp_file, user)
        _cas_if_existing(db, record, payload.version)
        record.tariff_coding_date = coding_dt
        if payload.notes:
            record.notes = (record.notes or "") + f" | Tax coding: {payload.notes}"
        _touch(record, user)

        # Cross-module sync with BankingDocumentSession if present
        try:
            from modules.import_documentation.model import BankingDocumentSession
            bdoc = db.query(BankingDocumentSession).filter(
                BankingDocumentSession.import_file_id == payload.import_file_id,
                BankingDocumentSession.is_active == True,
            ).first()
            if bdoc:
                bdoc.tax_coding_sheet_status = "Uploaded & Coded"
                bdoc.tax_coding_uploaded_date = coding_dt.date() if isinstance(coding_dt, datetime) else coding_dt
                if payload.accountant_name:
                    bdoc.tax_coding_accountant_name = payload.accountant_name
                if payload.items_count_total:
                    bdoc.items_count_total = payload.items_count_total
                if payload.items_count_coded:
                    bdoc.items_count_coded = payload.items_count_coded
                if payload.tax_coding_sheet_url:
                    bdoc.tax_coding_sheet_file_url = payload.tax_coding_sheet_url
                _touch(bdoc, user)
        except Exception as e:
            logger.warning(
                "Optional sync with BankingDocumentSession skipped for import_file_id=%s: %s",
                payload.import_file_id,
                e,
            )

        return record, _file_label(imp_file)

    record, file_label = _commit_write(db, write)
    _follow_up(
        db, "Tax coding audit log", _audit, db, record.customs_clearance_id,
        record.clearance_code, "UPDATE", user,
        new_data={"tariff_coding_date": coding_dt.isoformat(), "notes": payload.notes},
    )
    db.refresh(record)
    return record


def _bank_link_update_code(import_file_id: int, external_ref: str) -> str:
    digest = hashlib.sha256(f"{import_file_id}:{external_ref}".encode("utf-8")).hexdigest()[:12].upper()
    return f"LOG-BNK-{import_file_id}-{digest}"


def _bank_link_pending_update_code(import_file_id: int, external_ref: str) -> str:
    digest = hashlib.sha256(f"{import_file_id}:pending:{external_ref}".encode("utf-8")).hexdigest()[:12].upper()
    return f"LOG-BNKP-{import_file_id}-{digest}"


def _extract_executing_bank_name(notes: Optional[str]) -> str:
    if not notes:
        return ""
    import re
    m = re.search(r"Executing bank in Egypt:\s*([^\(\|]+)", notes, re.IGNORECASE)
    return m.group(1).strip() if m and m.group(1).strip() else ""


def _evaluate_bank_link_preconditions(
    db: Session,
    imp_file: ImportFile,
) -> List[Dict[str, Any]]:
    """
    Evaluate all FIX-W2.5 prerequisites before allowing bank-linkage unlock / STEP_12 -> STEP_13:
    (a) W2.1 PO rule (validate_po_required_for_transition)
    (b) Final invoice approved & W1.1 SWIFT comparison satisfied (or approved W1.1 SWIFT exception)
    (c) SWIFT payment details recorded (reference number, amount > 0, receipt date, bank)
    (d) All mandatory preceding lifecycle steps before STEP_12 completed/skipped + payment pathway gates
    Returns a list of missing precondition descriptors; empty list means all passed.
    """
    from modules.import_files.validators import validate_po_required_for_transition
    from modules.import_documentation.banking_document_service import get_file_invoice_swift_comparison
    from modules.import_documentation.model import BankingDocumentSession
    from modules.financial_approval.model import PaymentRequestSession
    from modules.lifecycle_board.lifecycle_kanban_service import ORDERED_STEP_CODES
    from modules.lifecycle_board.model import ShipmentStageActivity
    from modules.import_files.import_file_payment_pathway_service import find_payment_gate_block

    reasons: List[Dict[str, Any]] = []
    file_code = _file_label(imp_file)

    # (a) W2.1 PO rule (>= 1 matching PO when po_linkage_enforced=True)
    try:
        validate_po_required_for_transition(db, imp_file, target_step_code="STEP_13")
    except HTTPException as exc:
        detail = exc.detail
        msg_ar = detail.get("message_ar") or detail.get("message") if isinstance(detail, dict) else str(detail)
        reasons.append(
            {
                "condition": "PO_REQUIRED",
                "message_ar": msg_ar,
                "message_en": (
                    detail.get("message_en")
                    if isinstance(detail, dict) and detail.get("message_en")
                    else "At least one matching Purchase Order is required before STEP_13."
                ),
            }
        )

    # (a2) Batch 3 / D16 Form 4 classification gate (only when form4_classification_enforced=True)
    from modules.bank_form4.exemption_service import validate_form4_clearance_gate
    try:
        validate_form4_clearance_gate(db, imp_file)
    except HTTPException as exc:
        detail = exc.detail
        err_code = detail.get("code") if isinstance(detail, dict) else "FORM4_D16_CLASSIFICATION_REQUIRED"
        err_msg = detail.get("message_en") or detail.get("message") if isinstance(detail, dict) else str(detail)
        reasons.append(
            {
                "condition": err_code or "FORM4_D16_CLASSIFICATION_REQUIRED",
                "message_ar": (detail.get("message_ar") or detail.get("message")) if isinstance(detail, dict) else str(detail),
                "message_en": err_msg,
            }
        )

    # (b) Approved final invoice & W1.1 SWIFT comparison rule (or approved W1.1 exception)
    cmp_data = get_file_invoice_swift_comparison(db, imp_file.import_file_id)
    if cmp_data is None or not cmp_data.get("final_invoice_approved"):
        reasons.append(
            {
                "condition": "FINAL_INVOICE_NOT_APPROVED",
                "message_ar": "الفاتورة النهائية غير معتمدة بعد (يجب اعتماد مراجعة الفاتورة ومطابقة أمر الشراء).",
                "message_en": "Final invoice is not approved yet.",
            }
        )
    else:
        cmp_details = cmp_data.get("comparison") or {}
        has_variance = bool(
            cmp_data.get("currency_mismatch")
            or (cmp_data.get("has_swift_record") and cmp_details.get("has_difference"))
        )
        if has_variance and not cmp_data.get("exception_approved"):
            reasons.append(
                {
                    "condition": "FINAL_INVOICE_SWIFT_MISMATCH",
                    "message_ar": (
                        "يوجد فرق بين قيمة الفاتورة النهائية وإجمالي تحويلات السويفت أو اختلاف عملة بدون استثناء معتمد (W1.1)."
                    ),
                    "message_en": "Final invoice vs. SWIFT variance requires an approved W1.1 exception.",
                }
            )

    # (c) Recorded SWIFT transfer details: reference number, amount (> 0), receipt date, and bank
    payments = (
        db.query(PaymentRequestSession)
        .filter(
            PaymentRequestSession.import_file_id == imp_file.import_file_id,
            PaymentRequestSession.is_active == True,  # noqa: E712
            PaymentRequestSession.status.notin_(["Rejected", "Cancelled"]),
        )
        .all()
    )
    active_bdoc = (
        db.query(BankingDocumentSession)
        .filter(
            BankingDocumentSession.import_file_id == imp_file.import_file_id,
            BankingDocumentSession.is_active == True,  # noqa: E712
        )
        .first()
    )
    fallback_bank = ""
    if active_bdoc is not None:
        fallback_bank = (
            getattr(active_bdoc, "swift_executing_bank_name", None)
            or (
                active_bdoc.bank_name
                if getattr(active_bdoc, "bank_name", None)
                and str(active_bdoc.bank_name).strip().lower() not in ("pending", "")
                else ""
            )
            or ""
        ).strip()

    complete_swift_found = False
    best_missing: List[str] = ["رقم السويفت", "القيمة المحولة", "تاريخ السويفت", "البنك"]
    best_missing_en: List[str] = ["SWIFT reference", "transferred amount", "receipt date", "bank"]
    for p in payments:
        has_ref = bool((p.swift_reference_no or "").strip() or (getattr(imp_file, "swift_no", None) or "").strip())
        has_amt = p.swift_transferred_amount is not None and float(p.swift_transferred_amount) > 0.0
        has_date = p.swift_receipt_date is not None
        has_bank = bool(
            (p.bank_name or "").strip()
            or _extract_executing_bank_name(p.swift_reconciliation_notes)
            or (getattr(p, "swift_code", None) or "").strip()
            or fallback_bank
        )
        missing_fields: List[str] = []
        missing_fields_en: List[str] = []
        if not has_ref:
            missing_fields.append("رقم السويفت")
            missing_fields_en.append("SWIFT reference")
        if not has_amt:
            missing_fields.append("القيمة المحولة")
            missing_fields_en.append("transferred amount")
        if not has_date:
            missing_fields.append("تاريخ السويفت")
            missing_fields_en.append("receipt date")
        if not has_bank:
            missing_fields.append("البنك")
            missing_fields_en.append("bank")
        if not missing_fields:
            complete_swift_found = True
            break
        if len(missing_fields) < len(best_missing):
            best_missing = missing_fields
            best_missing_en = missing_fields_en

    if not complete_swift_found:
        reasons.append(
            {
                "condition": "SWIFT_DETAILS_INCOMPLETE",
                "message_ar": f"بيانات السويفت غير مكتملة على طلب الصرف ({'، '.join(best_missing)}).",
                "message_en": f"Complete SWIFT details (reference, amount, receipt date, bank) are missing: {', '.join(best_missing_en)}.",
                "missing_fields": best_missing,
            }
        )

    # (d) Mandatory preceding lifecycle steps before STEP_12 + payment pathway gates
    idx_12 = ORDERED_STEP_CODES.index("STEP_12")
    prior_steps = ORDERED_STEP_CODES[:idx_12]
    skipped = set(getattr(imp_file, "skipped_stages", None) or [])
    if getattr(imp_file, "acid_requirement", None) == "EXEMPT_POSTAL":
        skipped.update({"STEP_05", "STEP_10"})

    activities = {
        act.step_code: act.status
        for act in db.query(ShipmentStageActivity)
        .filter(ShipmentStageActivity.import_file_code == file_code)
        .all()
    }
    incomplete_steps = [
        sc
        for sc in prior_steps
        if sc not in skipped and activities.get(sc) not in ("Completed", "Skipped")
    ]
    blocked_gates = find_payment_gate_block(db, imp_file, to_step="STEP_13")

    if incomplete_steps or blocked_gates:
        parts_ar: List[str] = []
        if incomplete_steps:
            parts_ar.append(f"خطوات سابقة غير مكتملة: {', '.join(incomplete_steps)}")
        if blocked_gates:
            gate_desc = ", ".join(f"{g} ({', '.join(ms)})" for g, ms in blocked_gates)
            parts_ar.append(f"بوابات مسار الدفع غير مستوفاة: {gate_desc}")
        reasons.append(
            {
                "condition": "PRECEDING_STAGES_INCOMPLETE",
                "message_ar": "لم تكتمل جميع مراحل ما قبل STEP_12: " + " | ".join(parts_ar),
                "message_en": "Mandatory preceding lifecycle stages before STEP_12 are incomplete.",
                "incomplete_steps": incomplete_steps,
                "blocked_payment_gates": [{"gate": g, "milestones": list(ms)} for g, ms in blocked_gates],
            }
        )

    return reasons


def _record_pending_bank_link_event(
    db: Session,
    *,
    imp_file: ImportFile,
    link_dt: datetime,
    source: str,
    external_ref: Optional[str],
    linked_bank_id: Optional[int],
    linked_bank_name: Optional[str],
    mts_certificate_number: Optional[str],
    notes: Optional[str],
    user: str,
    reasons: List[Dict[str, Any]],
) -> str:
    """Persist an incoming bank-link confirmation as 'Received - Pending' without unlocking clearance or
    creating a CustomsClearanceRecord / tariff_coding_date, so it is never lost and can be reprocessed."""
    from modules.shipment_updates.model import ShipmentUpdateLog
    from modules.audit_logs.model import AuditLog

    clean_source = (source or "NAFEZA_MTS").strip() or "NAFEZA_MTS"
    file_code = _file_label(imp_file)
    effective_ref = (external_ref or "").strip() or f"BNK-{file_code}-{link_dt.strftime('%Y%m%d%H%M%S')}"
    pending_code = _bank_link_pending_update_code(imp_file.import_file_id, effective_ref)
    reason_summary = " | ".join(r.get("message_en") or r.get("condition", "PRECONDITION_FAILED") for r in reasons)
    note_text = (
        f"Received - Pending: Bank link message from {clean_source} "
        f"(ref: {effective_ref}) at {link_dt.isoformat()} blocked awaiting prerequisites: {reason_summary}"
    )

    existing_log = db.query(ShipmentUpdateLog).filter(ShipmentUpdateLog.update_code == pending_code).first()
    if existing_log is None:
        db.add(
            ShipmentUpdateLog(
                update_code=pending_code,
                import_file_id=imp_file.import_file_id,
                import_file_code=file_code,
                update_category="Nafeza Bank Link",
                target_phase="Phase 5: Port & Clearance",
                phase_status="Received - Pending",
                log_date=link_dt.strftime("%Y-%m-%d"),
                note=note_text,
                alert_priority="High",
                assigned_user=user,
                created_by=user,
                updated_by=user,
            )
        )
    else:
        existing_log.phase_status = "Received - Pending"
        existing_log.note = note_text
        existing_log.updated_by = user

    db.add(
        AuditLog(
            entity_type="ImportFile",
            entity_id=imp_file.import_file_id,
            entity_code=file_code,
            action="BANK_LINK_RECEIVED_PENDING",
            changes_summary=(
                f"Bank link confirmation from {clean_source} (ref={effective_ref}) received and held pending: "
                f"{', '.join(r['condition'] for r in reasons)}"
            ),
            new_values=json.dumps(
                {
                    "accepted_at": link_dt.isoformat(),
                    "source": clean_source,
                    "external_ref": effective_ref,
                    "linked_bank_id": linked_bank_id,
                    "linked_bank_name": linked_bank_name,
                    "mts_certificate_number": mts_certificate_number,
                    "notes": notes,
                    "pending_update_code": pending_code,
                    "missing_reasons": reasons,
                },
                ensure_ascii=False,
            ),
            performed_by=user,
        )
    )
    db.commit()
    return pending_code


def _unlock_customs_stage_follow_up(
    db: Session,
    import_file_id: int,
    *,
    file_code: str,
    link_dt: datetime,
    source: str,
    external_ref: str,
    user: str,
    preserve_progressed_tracking: bool = False,
    existing_stage_code: Optional[str] = None,
    existing_next_action: Optional[str] = None,
    allow_gate_override: bool = False,
) -> None:
    """Complete STEP_12 and transition to STEP_13 via centralized lifecycle_step_service + ensure Declaration 46 task."""
    from modules.lifecycle_board.lifecycle_step_service import advance_lifecycle_step_service

    advance_lifecycle_step_service(
        db=db,
        completed_step_code="STEP_12",
        import_file_id=import_file_id,
        import_file_code=file_code,
        target_step_codes=["STEP_13"],
        auto_complete_prior=False,
        assigned_user=user,
        action_data={
            "source": source,
            "external_ref": external_ref,
            "bank_link_accepted_date": link_dt.isoformat(),
        },
        notes=f"Nafeza bank linkage confirmed ({source}, ref={external_ref})",
        source_module="Nafeza Bank Link",
        custom_next_action=existing_next_action if preserve_progressed_tracking else None,
        next_action_msg=None if preserve_progressed_tracking else msg("NA_CS_REGISTER_DECLARATION_46"),
        stage_code=existing_stage_code if preserve_progressed_tracking else "BANK_LINKED_CUSTOMS_READY",
        allow_gate_override=allow_gate_override,
        commit=False,
    )

    _dispatch_task(
        db,
        import_file_id,
        existing_types=("CUSTOMS_DECLARATION_46", "CS-03"),
        task_msg=msg("CC_TASK_DECLARATION_46", import_file_code=file_code),
        task_type="CUSTOMS_DECLARATION_46",
        priority="High",
        assigned_user="Customs Broker",
        due_in_days=2,
        user=user,
    )


from modules.import_documentation.material_exception_authority import (
    MANAGER_OVERRIDE_ROLE_CODES as _MANAGER_OVERRIDE_ROLE_CODES,
)


def _authorize_bank_link_actor(
    db: Session,
    *,
    manager_override: bool,
    override_reason: Optional[str],
    actor: Optional[Any],
    user: str,
) -> Optional[Dict[str, Any]]:
    """
    FIX-W2.5-b service-layer RBAC guard for all bank-link confirmation paths:
    - Normal confirmation (manager_override=False): requires `customs_clearance.update` for any user actor,
      even if the actor is a manager holding `smart_checklists.override`.
    - Manager override (manager_override=True): requires role in MANAGER_OVERRIDE_ROLE_CODES +
      `smart_checklists.override` permission + non-empty `override_reason` (>= 5 chars).
    """
    from modules.users.model import User
    from modules.auth.permissions import effective_role_code, has_user_permission, is_admin_user

    resolved_actor = actor
    if resolved_actor is None and user and user != SYSTEM_USER:
        resolved_actor = db.query(User).filter(User.username == user).first()

    if not manager_override:
        if resolved_actor is not None and not has_user_permission(db, resolved_actor, "customs_clearance.update"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="غير مصرح بتأكيد الربط البنكي العادي: يتطلب صلاحية التحديث الجمركي (customs_clearance.update).",
            )
        return None

    role_code = (effective_role_code(resolved_actor) or "").strip().upper() if resolved_actor is not None else ""
    authorized = bool(
        resolved_actor is not None
        and getattr(resolved_actor, "is_active", True)
        and (
            is_admin_user(resolved_actor)
            or (
                role_code in _MANAGER_OVERRIDE_ROLE_CODES
                and has_user_permission(db, resolved_actor, "smart_checklists.override")
            )
        )
    )
    if not authorized:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="غير مصرح بتجاوز شروط الربط البنكي: يتطلب دوراً إدارياً مع صلاحية التجاوز (smart_checklists.override).",
        )

    cleaned_reason = (override_reason or "").strip()
    if len(cleaned_reason) < 5:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="يجب إدخال سبب واضح للتجاوز الإداري لا يقل عن 5 أحرف (override_reason).",
        )

    actor_username = getattr(resolved_actor, "username", None) or user
    return {
        "manager_override": True,
        "override_by": actor_username,
        "override_role": role_code or "ADMIN",
        "override_at": _now().isoformat(),
        "override_reason": cleaned_reason,
    }


def _finalize_bank_link_override_info(
    override_info: Optional[Dict[str, Any]],
    reasons: List[Dict[str, Any]],
) -> None:
    """Annotate override metadata with whether any precondition actually required overriding."""
    if override_info is None:
        return
    if reasons:
        override_info["override_applied"] = True
        override_info["override_not_needed"] = False
        override_info["overridden_conditions"] = [r["condition"] for r in reasons]
        override_info["overridden_reasons"] = reasons
    else:
        override_info["override_applied"] = False
        override_info["override_not_needed"] = True
        override_info["overridden_conditions"] = []


def _is_simulated_source(source: Optional[str]) -> bool:
    upper = (source or "").strip().upper()
    return "MOCK" in upper or "SIMULAT" in upper


def _tag_simulated_source(source: Optional[str], is_simulated: bool) -> str:
    clean_source = (source or ("NAFEZA_MTS_MOCK" if is_simulated else "NAFEZA_MTS")).strip() or (
        "NAFEZA_MTS_MOCK" if is_simulated else "NAFEZA_MTS"
    )
    if is_simulated and not _is_simulated_source(clean_source):
        return f"{clean_source}_MOCK"
    return clean_source


def _raise_mock_bank_link_disabled() -> None:
    raise coded_error(
        status.HTTP_503_SERVICE_UNAVAILABLE,
        "CC_BANK_LINK_MOCK_DISABLED",
        "تأكيد الربط البنكي المحاكى من نافذة معطّل في هذه البيئة. يُرفض دائماً في الإنتاج، ويتطلب تفعيل ALLOW_MOCK_BANK_LINK=true صراحةً في بيئات غير الإنتاج.",
    )


def _apply_bank_link_confirmation(
    db: Session,
    *,
    imp_file: ImportFile,
    record: CustomsClearanceRecord,
    link_dt: datetime,
    source: str,
    external_ref: Optional[str],
    linked_bank_id: Optional[int],
    linked_bank_name: Optional[str],
    mts_certificate_number: Optional[str],
    notes: Optional[str],
    user: str,
    override_info: Optional[Dict[str, Any]] = None,
    is_simulated: bool = False,
    integration_mode: Optional[str] = None,
    expected_version: Optional[int] = None,
    is_external_sync: bool = False,
) -> Tuple[CustomsClearanceRecord, bool]:
    """
    Core bank-linkage event handler:
    - Idempotent when the same external_ref (or identical already-confirmed link) arrives again.
    - Records (date, source, reference) on CustomsClearanceRecord and ShipmentUpdateLog.
    - Unlocks downstream customs clearance procedures (`customs_procedures_unlocked = True`).
    - When simulated (allowed only in non-production with ALLOW_MOCK_BANK_LINK=true), tags source
      with MOCK, records is_simulated/integration_mode in AuditLog.new_values, and leaves
      BankingDocumentSession untouched.
    """
    from modules.shipment_updates.model import ShipmentUpdateLog

    effective_mode = (integration_mode or ("MOCK" if is_simulated else "LIVE")).strip().upper()
    effective_simulated = bool(is_simulated or effective_mode == "MOCK")
    clean_source = _tag_simulated_source(source, effective_simulated)
    clean_ref = (external_ref or "").strip() or None
    file_code = _file_label(imp_file)

    # Idempotency check: same external_ref already processed OR record already unlocked with same ref
    if record.bank_link_accepted_date is not None and clean_ref:
        if (record.bank_link_external_ref or "").strip() == clean_ref:
            return record, True
        update_code_candidate = _bank_link_update_code(imp_file.import_file_id, clean_ref)
        if db.query(ShipmentUpdateLog).filter(ShipmentUpdateLog.update_code == update_code_candidate).first():
            return record, True

    effective_ref = clean_ref or f"BNK-{file_code}-{link_dt.strftime('%Y%m%d%H%M%S')}"
    update_code = _bank_link_update_code(imp_file.import_file_id, effective_ref)
    pending_code = _bank_link_pending_update_code(imp_file.import_file_id, effective_ref)

    def write():
        if record.customs_clearance_id is not None:
            if is_external_sync:
                from modules.common.record_version import bump_version_only
                bump_version_only(record, table_name="customs_clearance_records", db=db)
            else:
                _cas_if_existing(db, record, expected_version)
        record.bank_link_accepted_date = link_dt
        record.bank_link_message_source = clean_source
        record.bank_link_external_ref = effective_ref
        record.customs_procedures_unlocked = True
        if record.customs_procedures_unlocked_at is None:
            record.customs_procedures_unlocked_at = link_dt
        if mts_certificate_number:
            record.mts_certificate_number = mts_certificate_number
        if (record.status or "") in ("", "Pending", "Broker Authorized"):
            record.status = "Ready for Customs Clearance"
        note_tag = f"[{clean_source} | ref={effective_ref}]"
        if note_tag not in (record.notes or ""):
            extra = f" | Nafeza bank link: {note_tag}" + (f" {notes}" if notes else "")
            record.notes = (record.notes or "") + extra
        _touch(record, user)

        override_requested = bool(override_info and override_info.get("manager_override"))
        override_applied = bool(override_info and override_info.get("overridden_conditions"))
        override_not_needed = bool(override_requested and not override_applied)
        override_tag = ""
        if override_applied and override_info is not None:
            conds = ", ".join(override_info["overridden_conditions"])
            override_tag = (
                f" | MANAGER OVERRIDE by {override_info['override_by']} ({override_info['override_role']}) "
                f"at {override_info['override_at']} | reason: {override_info['override_reason']} | bypassed: [{conds}]"
            )
        elif override_not_needed and override_info is not None:
            override_tag = (
                f" | MANAGER OVERRIDE NOT NEEDED (all preconditions satisfied; normal confirmation) "
                f"requested by {override_info['override_by']} ({override_info['override_role']}) "
                f"at {override_info['override_at']} | reason: {override_info['override_reason']}"
            )

        # Record explicit shipment event (date, source, reference) in ShipmentUpdateLog (idempotent on update_code)
        existing_evt = db.query(ShipmentUpdateLog).filter(ShipmentUpdateLog.update_code == update_code).first()
        if existing_evt is None:
            db.add(
                ShipmentUpdateLog(
                    update_code=update_code,
                    import_file_id=imp_file.import_file_id,
                    import_file_code=file_code,
                    update_category="Nafeza Bank Link",
                    target_phase="Phase 5: Port & Clearance",
                    phase_status="Completed",
                    log_date=link_dt.strftime("%Y-%m-%d"),
                    note=(
                        f"{'[SIMULATED / MOCK] ' if effective_simulated else ''}"
                        f"Bank linkage confirmed from {clean_source} (ref: {effective_ref}) "
                        f"at {link_dt.isoformat()}; customs procedures unlocked.{override_tag}"
                    ),
                    alert_priority="High" if override_applied else "Normal",
                    assigned_user=user,
                    created_by=user,
                    updated_by=user,
                )
            )

        # Mark any matching pending bank-link event as processed now that preconditions succeeded
        pending_evt = db.query(ShipmentUpdateLog).filter(ShipmentUpdateLog.update_code == pending_code).first()
        if pending_evt is not None and pending_evt.phase_status != "Completed":
            pending_evt.phase_status = "Completed"
            pending_evt.note = (pending_evt.note or "") + f" | Processed via {update_code} at {_now().isoformat()}{override_tag}"
            pending_evt.updated_by = user

        # Transition STEP_12 -> STEP_13 through centralized lifecycle_step_service (inside the same transaction)
        progressed = bool(imp_file.form46_no or imp_file.is_customs_released)
        _unlock_customs_stage_follow_up(
            db,
            imp_file.import_file_id,
            file_code=file_code,
            link_dt=link_dt,
            source=clean_source,
            external_ref=effective_ref,
            user=user,
            preserve_progressed_tracking=progressed,
            existing_stage_code=imp_file.current_stage_code,
            existing_next_action=imp_file.next_action,
            allow_gate_override=override_applied,
        )

        # Cross-module sync with BankingDocumentSession only for non-simulated confirmations
        if not effective_simulated:
            try:
                from modules.import_documentation.model import BankingDocumentSession
                bdoc = db.query(BankingDocumentSession).filter(
                    BankingDocumentSession.import_file_id == imp_file.import_file_id,
                    BankingDocumentSession.is_active == True,
                ).first()
                if bdoc:
                    bdoc.nafeza_bank_link_status = "Linked & Verified"
                    bdoc.nafeza_bank_link_date = link_dt.date() if isinstance(link_dt, datetime) else link_dt
                    if linked_bank_id:
                        bdoc.nafeza_linked_bank_id = linked_bank_id
                    if linked_bank_name and hasattr(bdoc, "nafeza_linked_bank_name"):
                        bdoc.nafeza_linked_bank_name = linked_bank_name
                    _touch(bdoc, user)
            except Exception as e:
                logger.warning(
                    "Optional sync with BankingDocumentSession skipped for import_file_id=%s: %s",
                    imp_file.import_file_id,
                    e,
                )

        return record, file_code

    record, file_label = _commit_write(db, write)
    audit_payload: Dict[str, Any] = {
        "bank_link_accepted_date": link_dt.isoformat(),
        "source": clean_source,
        "external_ref": effective_ref,
        "customs_procedures_unlocked": True,
        "is_simulated": effective_simulated,
        "integration_mode": effective_mode,
        "notes": notes,
    }
    if override_info is not None:
        audit_payload.update(override_info)
    _follow_up(
        db, "Bank link accepted audit log", _audit, db, record.customs_clearance_id,
        record.clearance_code, "BANK_LINK_CONFIRMED", user,
        new_data=audit_payload,
    )
    from modules.smart_checklists.service import auto_sync_checklist
    _follow_up(db, "Auto-sync checklist after STEP_12", auto_sync_checklist, db, imp_file.import_file_id)
    db.refresh(record)
    return record, False


def _validate_bank_link_file_eligible(record: Optional[CustomsClearanceRecord], imp_file: ImportFile) -> None:
    """Fail-closed guard: block bank linkage and customs unlock if file is released, closed, or on hold."""
    from modules.import_files.import_file_hold_service import validate_regulatory_clearance_lock

    validate_not_released(record, imp_file)
    ensure_file_open(imp_file)
    validate_regulatory_clearance_lock(imp_file)


def record_bank_link_accepted_service(
    db: Session,
    payload: NafezaBankLinkSubmit,
    user: str = SYSTEM_USER,
    actor: Optional[Any] = None,
) -> CustomsClearanceRecord:
    """TASK-BE-10 / W2.5 / FIX-W2.5: Confirms acceptance of Nafeza bank linkage (bank_link_accepted_date),
    enforces release/open guards, tax coding (tariff_coding_date), and stage preconditions (a..e)
    unless authorized manager_override with mandatory reason, records shipment event, and unlocks customs."""
    override_info = _authorize_bank_link_actor(
        db,
        manager_override=bool(payload.manager_override),
        override_reason=payload.override_reason,
        actor=actor,
        user=user,
    )

    imp_file = _require_import_file(db, payload.import_file_id)
    record = repo.get_active_clearance_for_file(db, payload.import_file_id)
    _validate_bank_link_file_eligible(record, imp_file)
    if not record or not record.tariff_coding_date:
        raise coded_error(
            status.HTTP_400_BAD_REQUEST,
            "CC_BANK_LINK_REQUIRES_TARIFF_CODING",
            "لا يمكن قبول الربط البنكي على نافذة قبل إتمام التكويد الضريبي للأصناف (tariff_coding_date).",
            import_file_id=payload.import_file_id,
        )

    link_dt = payload.bank_link_accepted_date or _now()
    reasons = _evaluate_bank_link_preconditions(db, imp_file)
    if reasons and override_info is None:
        pending_code = _record_pending_bank_link_event(
            db,
            imp_file=imp_file,
            link_dt=link_dt,
            source=payload.message_source or "NAFEZA_MTS",
            external_ref=payload.nafeza_bank_link_ref,
            linked_bank_id=payload.linked_bank_id,
            linked_bank_name=payload.linked_bank_name,
            mts_certificate_number=payload.mts_certificate_number,
            notes=payload.notes,
            user=user,
            reasons=reasons,
        )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "CC_BANK_LINK_PRECONDITIONS_FAILED",
                "message": "تعذر تأكيد الربط البنكي وفتح إجراءات التخليص لعدم استيفاء شروط المرحلة السابقة.",
                "reasons": reasons,
                "pending_event_code": pending_code,
            },
        )

    _finalize_bank_link_override_info(override_info, reasons)

    updated_record, _ = _apply_bank_link_confirmation(
        db,
        imp_file=imp_file,
        record=record,
        link_dt=link_dt,
        source=payload.message_source or "NAFEZA_MTS",
        external_ref=payload.nafeza_bank_link_ref,
        linked_bank_id=payload.linked_bank_id,
        linked_bank_name=payload.linked_bank_name,
        mts_certificate_number=payload.mts_certificate_number,
        notes=payload.notes,
        user=user,
        override_info=override_info,
        expected_version=payload.version,
        is_external_sync=False,
    )
    return updated_record


def process_nafeza_bank_link_message_service(
    db: Session,
    payload: NafezaBankLinkWebhookPayload,
    *,
    signature_header: Optional[str] = None,
    raw_body: Optional[str] = None,
    verify_signature: bool = True,
    user: str = SYSTEM_USER,
    actor: Optional[Any] = None,
) -> Dict[str, Any]:
    """
    G-19 / FIX-W2.5: Receive an automated Nafeza single-window bank-linkage confirmation message,
    verify signature (fail-closed in PRODUCTION, explicit mock check in MOCK),
    enforce file open/not-released and stage preconditions (or hold pending with 409 without creating a clearance record),
    and unlock customs procedures only once preconditions pass.
    """
    from modules.integrations.nafeza_client import (
        NafezaIntegrationClient,
        is_mock_bank_link_explicitly_allowed,
        is_production_integration_mode,
    )
    from modules.shipment_updates.model import ShipmentUpdateLog

    override_info = _authorize_bank_link_actor(
        db,
        manager_override=bool(payload.manager_override),
        override_reason=payload.override_reason,
        actor=actor,
        user=user,
    )

    is_prod = is_production_integration_mode(db=db)
    mock_allowed = (not is_prod) and is_mock_bank_link_explicitly_allowed()

    body_flagged_mock = False
    if raw_body:
        try:
            parsed_body = json.loads(raw_body)
            if isinstance(parsed_body, dict) and (parsed_body.get("mock") is True or parsed_body.get("is_mock") is True):
                body_flagged_mock = True
        except (TypeError, ValueError) as exc:
            logger.warning("Malformed JSON in Nafeza bank-link webhook raw_body: %s", exc)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Malformed JSON body in Nafeza bank-link request.",
            ) from exc
    sig_clean_upper = (signature_header or "").strip().upper()
    sig_flagged_mock = sig_clean_upper.startswith("MOCK") or sig_clean_upper.startswith("SIMULATED")
    is_mock_request = bool(payload.is_mock or body_flagged_mock or sig_flagged_mock)

    if is_mock_request and not mock_allowed:
        _raise_mock_bank_link_disabled()

    verifier_client = NafezaIntegrationClient()
    effective_is_simulated = is_mock_request
    if verify_signature:
        should_verify = is_prod or (signature_header is not None) or (not mock_allowed)
        if should_verify:
            body_text = raw_body if raw_body is not None else json.dumps(payload.model_dump(mode="json"), sort_keys=True)
            verification = verifier_client.verify_webhook_signature(
                webhook_body=body_text,
                signature_header=signature_header or "",
                is_mock_request=is_mock_request,
            )
            if not verification.valid:
                if getattr(verification, "status", None) == "REJECTED_MOCK_IN_PRODUCTION":
                    _raise_mock_bank_link_disabled()
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail=verification.message,
                )
            if getattr(verification, "is_simulated", False):
                effective_is_simulated = True
        else:
            # Missing signature_header bypassed solely via ALLOW_MOCK_BANK_LINK=true in non-production
            effective_is_simulated = True

    if effective_is_simulated and not mock_allowed:
        _raise_mock_bank_link_disabled()

    effective_mode = "MOCK" if effective_is_simulated else "LIVE"
    tagged_source = _tag_simulated_source(payload.source, effective_is_simulated)

    imp_file = None
    if payload.import_file_id is not None:
        imp_file = _require_import_file(db, payload.import_file_id)
    elif payload.import_file_code:
        imp_file = (
            db.query(ImportFile)
            .filter(ImportFile.import_file_code == payload.import_file_code.strip(), ImportFile.is_active == True)  # noqa: E712
            .first()
        )
    elif payload.acid_number:
        from modules.common.acid_rules import normalize_acid_value
        from modules.import_documentation.model import AcidRegistrationSession
        acid_clean = normalize_acid_value(payload.acid_number)
        acid_rows = (
            db.query(AcidRegistrationSession)
            .filter(AcidRegistrationSession.acid_number == acid_clean, AcidRegistrationSession.is_active == True)  # noqa: E712
            .limit(2)
            .all()
        )
        if len(acid_rows) > 1:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "DOC_ACID_AMBIGUOUS",
                    "message": (
                        f"يوجد أكثر من جلسة ACID نشطة بنفس الرقم ({acid_clean}). "
                        "يرجى تحديد ملف الاستيراد صراحةً."
                    ),
                    "acid_number": acid_clean,
                },
            )
        acid_row = acid_rows[0] if acid_rows else None
        if acid_row and acid_row.import_file_id:
            imp_file = _require_import_file(db, acid_row.import_file_id)

    if not imp_file:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="لم يتم العثور على ملف الاستيراد المطابق لرسالة تأكيد الربط البنكي.",
        )

    existing_record = repo.get_active_clearance_for_file(db, imp_file.import_file_id)
    _validate_bank_link_file_eligible(existing_record, imp_file)

    link_dt = payload.accepted_at or _now()
    clean_ref = (payload.external_message_ref or "").strip() or None

    # Idempotent replay if already confirmed earlier with the same external_ref
    if existing_record is not None and existing_record.bank_link_accepted_date is not None and clean_ref:
        confirmed_code = _bank_link_update_code(imp_file.import_file_id, clean_ref)
        already_confirmed = (
            (existing_record.bank_link_external_ref or "").strip() == clean_ref
            or db.query(ShipmentUpdateLog).filter(ShipmentUpdateLog.update_code == confirmed_code).first() is not None
        )
        if already_confirmed:
            existing_simulated = _is_simulated_source(existing_record.bank_link_message_source)
            return {
                "customs_clearance_id": existing_record.customs_clearance_id,
                "import_file_id": imp_file.import_file_id,
                "import_file_code": _file_label(imp_file),
                "bank_link_accepted_date": existing_record.bank_link_accepted_date,
                "bank_link_message_source": existing_record.bank_link_message_source,
                "bank_link_external_ref": existing_record.bank_link_external_ref,
                "customs_procedures_unlocked": bool(existing_record.customs_procedures_unlocked),
                "customs_procedures_unlocked_at": existing_record.customs_procedures_unlocked_at,
                "idempotent_replay": True,
                "is_simulated": existing_simulated,
                "integration_mode": "MOCK" if existing_simulated else "LIVE",
                "status": existing_record.status,
            }

    reasons = _evaluate_bank_link_preconditions(db, imp_file)
    if reasons and override_info is None:
        # Must NOT create CustomsClearanceRecord or set tariff_coding_date on failing shipment
        pending_code = _record_pending_bank_link_event(
            db,
            imp_file=imp_file,
            link_dt=link_dt,
            source=tagged_source,
            external_ref=payload.external_message_ref,
            linked_bank_id=payload.linked_bank_id,
            linked_bank_name=payload.linked_bank_name,
            mts_certificate_number=payload.mts_certificate_number,
            notes=payload.notes,
            user=user,
            reasons=reasons,
        )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "CC_BANK_LINK_PRECONDITIONS_FAILED",
                "message": "تعذر تأكيد الربط البنكي وفتح إجراءات التخليص لعدم استيفاء شروط المرحلة السابقة.",
                "reasons": reasons,
                "pending_event_code": pending_code,
            },
        )

    _finalize_bank_link_override_info(override_info, reasons)

    record = _find_or_new_record(db, imp_file, user, tariff_coding_date=link_dt)
    if not record.tariff_coding_date:
        # Only set tariff_coding_date once all preconditions pass (or manager override approved)
        record.tariff_coding_date = link_dt

    updated_record, idempotent_replay = _apply_bank_link_confirmation(
        db,
        imp_file=imp_file,
        record=record,
        link_dt=link_dt,
        source=tagged_source,
        external_ref=payload.external_message_ref,
        linked_bank_id=payload.linked_bank_id,
        linked_bank_name=payload.linked_bank_name,
        mts_certificate_number=payload.mts_certificate_number,
        notes=payload.notes,
        user=user,
        override_info=override_info,
        is_simulated=effective_is_simulated,
        integration_mode=effective_mode,
        is_external_sync=True,
    )
    return {
        "customs_clearance_id": updated_record.customs_clearance_id,
        "import_file_id": imp_file.import_file_id,
        "import_file_code": _file_label(imp_file),
        "bank_link_accepted_date": updated_record.bank_link_accepted_date,
        "bank_link_message_source": updated_record.bank_link_message_source,
        "bank_link_external_ref": updated_record.bank_link_external_ref,
        "customs_procedures_unlocked": bool(updated_record.customs_procedures_unlocked),
        "customs_procedures_unlocked_at": updated_record.customs_procedures_unlocked_at,
        "idempotent_replay": idempotent_replay,
        "is_simulated": effective_is_simulated,
        "integration_mode": effective_mode,
        "status": updated_record.status,
        "manager_override_applied": bool(override_info and override_info.get("overridden_conditions")),
        "override_not_needed": bool(override_info and override_info.get("override_not_needed")),
        "overridden_conditions": (override_info or {}).get("overridden_conditions", []),
    }


def sync_nafeza_bank_link_from_external_service(
    db: Session,
    import_file_id: int,
    *,
    acid_number: Optional[str] = None,
    client: Optional[Any] = None,
    user: str = SYSTEM_USER,
    manager_override: bool = False,
    override_reason: Optional[str] = None,
    actor: Optional[Any] = None,
) -> Dict[str, Any]:
    """Poll ExternalTrackingInterface (MOCK disallowed unless non-prod + ALLOW_MOCK_BANK_LINK=true)."""
    from modules.integrations.nafeza_client import (
        get_external_tracking_client,
        is_mock_bank_link_allowed,
    )

    _authorize_bank_link_actor(
        db,
        manager_override=bool(manager_override),
        override_reason=override_reason,
        actor=actor,
        user=user,
    )
    imp_file = _require_import_file(db, import_file_id)
    existing_record = repo.get_active_clearance_for_file(db, imp_file.import_file_id)
    _validate_bank_link_file_eligible(existing_record, imp_file)
    mock_allowed = is_mock_bank_link_allowed(db=db)
    if client is not None:
        resolved_client = client
    elif not mock_allowed and not os.getenv("NAFEZA_API_URL", "").strip():
        _raise_mock_bank_link_disabled()
    else:
        resolved_client = get_external_tracking_client(db=db)
    if str(getattr(resolved_client, "source_mode", "MOCK") or "MOCK").strip().upper() == "MOCK" and not mock_allowed:
        _raise_mock_bank_link_disabled()
    message = resolved_client.fetch_nafeza_bank_link_confirmation(
        import_file_code=_file_label(imp_file),
        acid_number=acid_number or getattr(imp_file, "acid_number", None),
    )
    if message is None:
        return {
            "import_file_id": imp_file.import_file_id,
            "confirmed": False,
            "source_mode": getattr(resolved_client, "source_mode", "MOCK"),
            "customs_procedures_unlocked": False,
        }

    msg_is_mock = bool(message.is_simulated or str(message.integration_mode or "").strip().upper() == "MOCK")
    if msg_is_mock and not mock_allowed:
        _raise_mock_bank_link_disabled()

    result = process_nafeza_bank_link_message_service(
        db,
        NafezaBankLinkWebhookPayload(
            import_file_id=imp_file.import_file_id,
            import_file_code=_file_label(imp_file),
            external_message_ref=message.external_message_ref,
            accepted_at=message.accepted_at,
            source=message.source,
            linked_bank_name=message.bank_name,
            mts_certificate_number=message.mts_certificate_number,
            is_mock=msg_is_mock,
            manager_override=bool(manager_override),
            override_reason=override_reason,
        ),
        verify_signature=False,
        user=user,
        actor=actor,
    )
    result["confirmed"] = True
    result["source_mode"] = message.integration_mode
    return result


def record_duty_payment_request_service(
    db: Session,
    payload: DutyPaymentRequestSubmit,
    user: str = SYSTEM_USER,
) -> CustomsClearanceRecord:
    """TASK-BE-10: Records duty payment request timestamp and updates payment status."""
    imp_file = _require_import_file(db, payload.import_file_id)
    record = _find_or_new_record(db, imp_file, user)
    validate_not_released(record, imp_file)
    validate_not_locked(record, imp_file)

    req_dt = payload.duty_payment_requested_date or _now()

    def write():
        if getattr(record, "actual_duty_source", None) == DUTY_SOURCE_LOCAL_ESTIMATE:
            from modules.financial_settlement.validators import SETTLEMENT_CUSTOMS_LOCAL_ESTIMATE_ONLY

            decl_label = (
                str(getattr(record, "declaration_46_no", None) or "").strip()
                or getattr(record, "clearance_code", None)
                or f"IMP-{payload.import_file_id}"
            )
            raise coded_error(
                status.HTTP_409_CONFLICT,
                SETTLEMENT_CUSTOMS_LOCAL_ESTIMATE_ONLY,
                f"لا يمكن تسجيل طلب سداد رسوم على الإقرار ({decl_label}) لأنه محفوظ بتقدير محلي مؤقت فقط دون قيم جمركية فعلية معتمدة.",
                message_en=f"Declaration 46 ({decl_label}) has a local fallback estimate only without verified customs actuals.",
                declaration_46_no=decl_label,
                import_file_id=payload.import_file_id,
            )
        _cas_if_existing(db, record, payload.version)
        record.duty_payment_requested_date = req_dt
        if payload.nafeza_claim_number:
            record.nafeza_claim_number = payload.nafeza_claim_number
        if payload.total_duty_payable is not None:
            record.total_duty_payable = payload.total_duty_payable
        if has_conflicting_zero_actual_duty(record):
            raise build_actual_duty_zero_conflict_error(record)
        if record.payment_status in ("Unpaid", None):
            record.payment_status = "Payment Requested"
        if payload.notes:
            record.notes = (record.notes or "") + f" | Payment requested: {payload.notes}"
        _touch(record, user)
        return record, _file_label(imp_file)

    record, file_label = _commit_write(db, write)
    _follow_up(
        db, "Duty payment request audit log", _audit, db, record.customs_clearance_id,
        record.clearance_code, "UPDATE", user,
        new_data={"duty_payment_requested_date": req_dt.isoformat(), "payment_status": record.payment_status},
    )
    db.refresh(record)
    return record


# ── CS-03: customs declaration 46 ────────────────────────────────────────────

def register_customs_declaration_46_service(
    db: Session,
    payload: CustomsDeclaration46Submit,
    user: str = SYSTEM_USER,
    actor: Optional[Any] = None,
) -> CustomsClearanceRecord:
    """CS-03: Form 46 on the record, ImportFile sync (form46_*, progress >= 86%), then tasks, notification and
    the STEP_13 -> STEP_14/15 board advance."""
    imp_file = _require_import_file(db, payload.import_file_id)
    from modules.common.action_blocking_policy import (
        enforce_or_override_action_block,
        get_clearance_block_reasons_for_file,
    )
    d25_reasons = get_clearance_block_reasons_for_file(db, payload.import_file_id)
    if d25_reasons:
        enforce_or_override_action_block(
            db,
            import_file_id=payload.import_file_id,
            action_type="START_CLEARANCE",
            entity_type="CustomsClearanceRecord",
            entity_id=None,
            blocking_reasons=d25_reasons,
            actor_user=actor,
            manager_override=bool(getattr(payload, "manager_override", False)),
            override_reason=getattr(payload, "override_reason", None),
            follow_up_owner=getattr(payload, "follow_up_owner", None),
            follow_up_due_date=getattr(payload, "follow_up_due_date", None),
            commit=False,
        )
    from modules.bank_form4.exemption_service import validate_form4_clearance_gate
    validate_form4_clearance_gate(db, imp_file)
    existing_rec = repo.get_active_clearance_for_file(db, payload.import_file_id)
    validate_not_released(existing_rec, imp_file)
    validate_not_locked(existing_rec, imp_file)

    dec_no = payload.declaration_46_no.strip()
    if len(dec_no) < 3:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="رقم الإقرار الجمركي ونموذج 46 ك.م يجب ألا يقل عن 3 أحرف/أرقام.")

    dec_dt = payload.declaration_46_date or _now()
    channel = payload.channel_type.strip()
    office = payload.customs_office_name.strip()
    reg_bodies = enum_codes.normalize_list(enum_codes.REGULATORY_BODY, payload.regulatory_bodies) or []
    tariff_count = payload.customs_tariff_items_count if payload.customs_tariff_items_count and payload.customs_tariff_items_count > 0 else 1
    mts_cert = payload.mts_certificate_number.strip() if payload.mts_certificate_number else None

    def write():
        imp_file = _require_import_file(db, payload.import_file_id)
        record = _find_or_new_record(db, imp_file, user, status="Under Customs Clearance")
        _cas_if_existing(db, record, payload.version)
        from .declaration_46_service import (
            apply_optional_declaration_46_fields,
            resolve_declaration_46_source_guard,
        )
        resolved_source = resolve_declaration_46_source_guard(
            record, payload, import_file_id=payload.import_file_id
        )
        record.declaration_46_no = dec_no
        record.declaration_46_date = dec_dt
        record.customs_office_name = office
        record.channel_type = channel
        record.regulatory_bodies = reg_bodies
        if mts_cert:
            record.mts_certificate_number = mts_cert
        record.customs_tariff_items_count = tariff_count
        # EPIC-CUST-VAL: Customs Valuation Uplift & Commercial vs Assessed CIF
        if payload.commercial_cif_base_amount is not None:
            record.commercial_cif_base_amount = q_money(payload.commercial_cif_base_amount)
        if payload.customs_assessed_cif_egp is not None:
            record.customs_assessed_cif_egp = q_money(payload.customs_assessed_cif_egp)
            record.cif_base_amount = q_money(payload.customs_assessed_cif_egp)
        if payload.customs_assessed_cif_usd is not None:
            record.customs_assessed_cif_usd = q_money(payload.customs_assessed_cif_usd)
        if payload.is_valuation_uplifted is not None:
            record.is_valuation_uplifted = bool(payload.is_valuation_uplifted)
        if payload.valuation_uplift_amount_egp is not None:
            record.valuation_uplift_amount_egp = q_money(payload.valuation_uplift_amount_egp)
        elif to_decimal(record.customs_assessed_cif_egp) > to_decimal(record.commercial_cif_base_amount) > 0:
            record.valuation_uplift_amount_egp = q_money(
                to_decimal(record.customs_assessed_cif_egp) - to_decimal(record.commercial_cif_base_amount)
            )
            record.is_valuation_uplifted = True
        if payload.valuation_uplift_reason is not None:
            record.valuation_uplift_reason = payload.valuation_uplift_reason
        if payload.estimated_duty_total is not None:
            record.estimated_duty_total = float(payload.estimated_duty_total)
        apply_revised_estimate_fields(record, payload, db=db)
        apply_optional_declaration_46_fields(record, payload, resolved_source=resolved_source)


        if payload.inspection_notes:
            record.inspection_notes = payload.inspection_notes
        record.status = "Under Customs Clearance"
        _touch(record, user)

        imp_file.form46_no = dec_no
        imp_file.form46_date = dec_dt
        imp_file.form46_status = "REGISTERED"
        imp_file.current_module = "Phase 7 - Customs Clearance"
        set_file_tracking(imp_file, stage_code="UNDER_CUSTOMS_CLEARANCE", next_action=msg("NA_CL_RECORD_INSPECTION"))
        _raise_progress(imp_file, 86.0)
        _touch(imp_file, user)
        return record, _file_label(imp_file)

    record, file_label = _commit_write(db, write)
    channel_code = enum_codes.normalize(enum_codes.CUSTOMS_CHANNEL, channel)
    d46_msg = msg(
        "CC_DECLARATION_46_REGISTERED",
        import_file_code=file_label,
        declaration_no=dec_no,
        channel_enum_customs_channel=channel_code,
        customs_office=office,
    )
    _step_follow_ups(
        db, "CS-03", payload.import_file_id, user=user,
        complete_types=("CUSTOMS_DECLARATION_46", "CS-03"), note_msg=d46_msg,
        dispatch=dict(
            existing_types=("CUSTOMS_INSPECTION_SAMPLING", "CL-01"),
            task_msg=msg("CC_TASK_INSPECTION", import_file_code=file_label, declaration_no=dec_no,
                         channel_enum_customs_channel=channel_code, customs_office=office),
            task_type="CUSTOMS_INSPECTION_SAMPLING", priority="High", assigned_user="Customs Broker", due_in_days=2,
        ),
        lifecycle=dict(
            completed_step_code="STEP_13", target_step_codes=["STEP_14", "STEP_15"], notes_msg=d46_msg,
            assigned_user="Customs Broker", next_action_msg=msg("NA_CL_RECORD_INSPECTION"), min_progress_percent=86.0,
        ),
    )
    db.refresh(record)
    return record


# ── CL-01: inspection & sampling ─────────────────────────────────────────────

def record_customs_inspection_sampling_service(
    db: Session,
    payload: CustomsInspectionSamplingSubmit,
    user: str = SYSTEM_USER,
) -> CustomsClearanceRecord:
    """CL-01: inspection / sampling report on the record, ImportFile sync (progress >= 88%), then tasks,
    notification and the STEP_14 -> STEP_15/17 board advance."""
    imp_file = _require_import_file(db, payload.import_file_id)
    # D25: physical inspection & sampling (CL-01) is an actual event and must remain recordable (unblocked by Form 4 gate).
    existing_rec = repo.get_active_clearance_for_file(db, payload.import_file_id)
    validate_not_released(existing_rec, imp_file)
    validate_not_locked(existing_rec, imp_file)

    sampling_rec = (payload.sampling_record_no or "").strip()
    if payload.is_sample_drawn:
        if not sampling_rec:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="رقم محضر سحب العينات مطلوب عند سحب عينات.")
        if len(sampling_rec) < 3:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="رقم محضر سحب العينات يجب ألا يقل عن 3 أحرف/أرقام.")

    insp_dt = payload.inspection_date or _now()
    sampling_dt = payload.sampling_date or (insp_dt if payload.is_sample_drawn else None)
    # INSPECTION_YARD code when picked from the list (legacy Arabic names mapped); free text stays as typed.
    insp_yard = enum_codes.normalize(enum_codes.INSPECTION_YARD, (payload.inspection_yard or "").strip()) or "Joint Inspection Yard"
    insp_type = (payload.inspection_type or "").strip() or None
    insp_result = payload.inspection_result.strip()
    sample_status = payload.sample_test_status or ("Samples Under Testing" if payload.is_sample_drawn else "None")
    sampled_bodies = enum_codes.normalize_list(enum_codes.REGULATORY_BODY, payload.sampled_regulatory_bodies) or []
    goeic_cert = (payload.goeic_certificate_no or "").strip() if payload.goeic_certificate_no else None
    lab_fees = float(payload.lab_service_fees or 0.0)

    def write():
        imp_file = _require_import_file(db, payload.import_file_id)
        record = _find_or_new_record(
            db, imp_file, user,
            status="Inspection & Sampling Recorded",
        )
        _cas_if_existing(db, record, payload.version)
        record.inspection_date = insp_dt
        record.inspection_type = insp_type
        record.inspection_yard = insp_yard
        if payload.inspector_name:
            record.inspector_name = payload.inspector_name
        record.inspection_result = insp_result
        record.is_sample_drawn = payload.is_sample_drawn
        record.sampling_date = sampling_dt
        record.sampling_record_no = sampling_rec if payload.is_sample_drawn else None
        record.sample_test_status = sample_status
        record.sampled_regulatory_bodies = sampled_bodies
        if goeic_cert:
            record.goeic_certificate_no = goeic_cert
        if lab_fees > 0:
            record.lab_service_fees = lab_fees
        if payload.inspection_notes:
            record.inspection_notes = payload.inspection_notes
        record.status = "Inspection & Sampling Recorded"
        _touch(record, user)

        imp_file.current_module = "Phase 7 - Customs Clearance & Inspection"
        set_file_tracking(imp_file, stage_code="CUSTOMS_INSPECTION_COMPLETED", next_action=msg("NA_CL_ASSESS_FINAL_DUTIES"))
        _raise_progress(imp_file, 88.0)
        _touch(imp_file, user)
        return record, _file_label(imp_file)

    record, file_label = _commit_write(db, write)
    result_code = enum_codes.normalize(enum_codes.INSPECTION_RESULT, insp_result)
    # inspection_yard is an INSPECTION_YARD code when picked from the list (render_en uses its English label).
    insp_msg = msg(
        "CC_INSPECTION_RECORDED",
        import_file_code=file_label,
        inspection_result_enum_inspection_result=result_code,
        inspection_yard_enum_inspection_yard=enum_codes.normalize(enum_codes.INSPECTION_YARD, insp_yard),
        sampling_record_no=sampling_rec if payload.is_sample_drawn else "-",
    )
    _step_follow_ups(
        db, "CL-01", payload.import_file_id, user=user,
        complete_types=("CUSTOMS_INSPECTION_SAMPLING", "CL-01"), note_msg=insp_msg,
        dispatch=dict(
            existing_types=("FINAL_DUTY_ASSESSMENT", "CL-02"),
            task_msg=msg("CC_TASK_DUTY_ASSESSMENT", import_file_code=file_label,
                         inspection_result_enum_inspection_result=result_code),
            task_type="FINAL_DUTY_ASSESSMENT", priority="High", assigned_user="Customs Broker", due_in_days=2,
        ),
        lifecycle=dict(
            completed_step_code="STEP_14", target_step_codes=["STEP_15", "STEP_17"], notes_msg=insp_msg,
            assigned_user="Customs Broker", next_action_msg=msg("NA_CL_ASSESS_FINAL_DUTIES"), min_progress_percent=88.0,
        ),
    )
    db.refresh(record)
    return record


# ── CL-02: final duty assessment ─────────────────────────────────────────────

def assess_final_customs_duties_service(
    db: Session,
    payload: FinalDutyAssessmentSubmit,
    user: str = SYSTEM_USER,
) -> CustomsClearanceRecord:
    """CL-02: itemised duties, total (7 components, or the claim override), variance vs the estimate. Needs the
    file's clearance record with a registered declaration 46 (409). Then tasks, notification, STEP_15 advance."""
    imp_file = _require_import_file(db, payload.import_file_id)
    validate_settlement_open(db, payload.import_file_id, "الرسوم الجمركية النهائية")

    claim_no = (payload.nafeza_claim_number or "").strip()
    if len(claim_no) < 3:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="رقم المطالبة الجمركية بنظام نافذة يجب ألا يقل عن 3 أحرف/أرقام.")

    existing = repo.get_active_clearance_for_file(db, payload.import_file_id)
    validate_not_released(existing, imp_file)
    validate_not_locked(existing, imp_file)
    if existing is not None:
        validate_not_paid(existing)
    if existing is None or not (existing.declaration_46_no or "").strip():
        raise coded_error(
            status.HTTP_409_CONFLICT,
            "CC_ASSESS_REQUIRES_DECLARATION_46",
            "لا يمكن احتساب الرسوم الجمركية النهائية قبل قيد الإقرار الجمركي نموذج 46 (CS-03).",
            import_file_id=payload.import_file_id,
        )

    norm_exemp_status = validate_exemption_resolution_inputs(
        payload.exemption_resolution_status,
        payload.exemption_not_applied_reason,
        payload.exemption_difference_egp,
    )

    # A component the payload does not send keeps its stored value (exclude_unset semantics).
    sent = payload.model_fields_set
    components = {
        name: float((getattr(payload, name) if name in sent else getattr(existing, name)) or 0.0)
        for name in DUTY_COMPONENT_FIELDS
    }
    computed_total = round(sum(components[name] for name in DUTY_COMPONENT_FIELDS), 2)
    if payload.actual_duty_total is not None and payload.actual_duty_total > 0:
        actual_total = round(float(payload.actual_duty_total), 2)
    else:
        actual_total = computed_total
    claim_dt = payload.nafeza_claim_date or _now()

    def write():
        imp_file = _require_import_file(db, payload.import_file_id)
        record = repo.get_active_clearance_for_file(db, payload.import_file_id)
        _cas_if_existing(db, record, payload.version)
        est_total = float(record.estimated_duty_total or 0.0)
        var_amount = 0.0
        var_pct = 0.0
        if est_total > 0:
            var_amount = round(actual_total - est_total, 2)
            var_pct = round((var_amount / est_total) * 100, 2)

        # EPIC-CUST-VAL: Commercial CIF vs Customs Assessed CIF calculation
        assessed_cif = float(
            payload.customs_assessed_cif_egp
            if payload.customs_assessed_cif_egp is not None
            else (payload.cif_base_amount or record.customs_assessed_cif_egp or record.cif_base_amount or 0.0)
        )
        commercial_cif = float(
            payload.commercial_cif_base_amount
            if payload.commercial_cif_base_amount is not None
            else (record.commercial_cif_base_amount or assessed_cif)
        )
        record.commercial_cif_base_amount = commercial_cif
        record.customs_assessed_cif_egp = assessed_cif
        if payload.customs_assessed_cif_usd is not None:
            record.customs_assessed_cif_usd = float(payload.customs_assessed_cif_usd)
        elif payload.customs_exchange_rate and float(payload.customs_exchange_rate) > 0:
            record.customs_assessed_cif_usd = round(assessed_cif / float(payload.customs_exchange_rate), 2)

        # Customs duties & taxes are calculated on the Assessed CIF
        record.cif_base_amount = assessed_cif

        is_uplifted = bool(
            payload.is_valuation_uplifted
            or (assessed_cif > commercial_cif and commercial_cif > 0.0)
        )
        record.is_valuation_uplifted = is_uplifted
        if is_uplifted:
            diff = assessed_cif - commercial_cif
            record.valuation_uplift_amount_egp = float(
                payload.valuation_uplift_amount_egp
                if payload.valuation_uplift_amount_egp is not None and payload.valuation_uplift_amount_egp > 0
                else max(0.0, round(diff, 2))
            )
        else:
            record.valuation_uplift_amount_egp = 0.0

        if payload.valuation_uplift_reason:
            record.valuation_uplift_reason = payload.valuation_uplift_reason
        if payload.customs_exchange_rate is not None:  # never default the customs rate to 1.0
            record.customs_exchange_rate = float(payload.customs_exchange_rate)
        for name, value in components.items():
            setattr(record, name, value)
        record.total_duty_payable = actual_total
        record.actual_duty_total = actual_total
        record.actual_duty_source = DUTY_SOURCE_NAFEZA_ACTUAL
        record.duty_variance_amount = var_amount
        record.duty_variance_percentage = var_pct
        if payload.duty_variance_reason:
            record.duty_variance_reason = payload.duty_variance_reason
        record.nafeza_claim_number = claim_no
        record.nafeza_claim_date = claim_dt
        record.assessment_status = "Assessed"
        if payload.nafeza_assessment_json:
            record.nafeza_assessment_json = payload.nafeza_assessment_json
        if payload.assessment_notes:
            record.notes = (record.notes or "") + f" | Nafeza assessment: {payload.assessment_notes}"
        if norm_exemp_status is not None:
            _apply_exemption_resolution(
                db,
                record,
                imp_file,
                resolution_status=norm_exemp_status,
                reason=payload.exemption_not_applied_reason,
                difference_egp=payload.exemption_difference_egp,
                user=user,
            )
        record.status = "Customs Duties Assessed - Ready for Payment"
        record.payment_status = "Payment Requested" if record.payment_status in ("Unpaid", None) else record.payment_status
        _touch(record, user)

        imp_file.current_module = "Phase 7 - Customs Clearance & Duty Assessment"
        set_file_tracking(imp_file, stage_code="CUSTOMS_DUTY_ASSESSED", next_action=msg("NA_CL_RECORD_DUTY_PAYMENT"))
        _raise_progress(imp_file, 90.0)
        _touch(imp_file, user)
        return record, _file_label(imp_file)

    record, file_label = _commit_write(db, write)
    assess_msg = msg("CC_DUTIES_ASSESSED", import_file_code=file_label, claim_no=claim_no, total_amount=_money(actual_total))
    _step_follow_ups(
        db, "CL-02", payload.import_file_id, user=user,
        complete_types=("FINAL_DUTY_ASSESSMENT", "CL-02"), note_msg=assess_msg,
        dispatch=dict(
            existing_types=("CUSTOMS_DUTY_PAYMENT", "CL-03"),
            task_msg=msg("CC_TASK_DUTY_PAYMENT", import_file_code=file_label, claim_no=claim_no,
                         total_amount=_money(actual_total)),
            task_type="CUSTOMS_DUTY_PAYMENT", priority="Urgent", assigned_user="Customs Broker", due_in_days=2,
        ),
        lifecycle=dict(
            completed_step_code="STEP_15", target_step_codes=["STEP_16", "STEP_17"], notes_msg=assess_msg,
            assigned_user="Customs Broker", next_action_msg=msg("NA_CL_RECORD_DUTY_PAYMENT"), min_progress_percent=90.0,
        ),
    )
    db.refresh(record)
    return record


def _normalize_utc_naive(dt: Optional[datetime]) -> Optional[datetime]:
    """Normalize tz-aware/naive datetimes to UTC-naive for reliable SQLite CAS comparison."""
    if dt is None:
        return None
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def _col_equals(column: Any, value: Any) -> Any:
    return column.is_(None) if value is None else column == value


def reconcile_duty_components_service(
    db: Session,
    record_id: int,
    payload: DutyComponentsReconcileSubmit,
    user: str = SYSTEM_USER,
) -> DutyComponentsReconcileResponse:
    """Narrow post-payment/post-release reconciliation of the seven CL-02 duty components.

    - Never alters ``actual_duty_total``, ``total_duty_payable``, ``duty_paid_amount``,
      ``payment_status``, ``release_date``, or ``status``.
    - Uses conditional SQL ``UPDATE ... WHERE`` (CAS on ``updated_at`` and all 7 prior
      component values plus ``actual_duty_source`` and ``actual_duty_total``); ``rowcount == 0``
      raises 409 ``RECORD_VERSION_CONFLICT``.
    - Inserts a full ``before``/``after`` ``AuditLog`` entry in the SAME transaction.
    - Never mutates locked settlements (``SKIPPED_LOCKED``).
    """
    from modules.audit_logs.model import AuditLog
    from modules.financial_settlement.model import LandedCostSettlementRecord

    record = repo.get_customs_clearance_by_id(db, record_id, include_inactive=False)
    if not record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=_RECORD_NOT_FOUND)

    imp_file = (
        db.query(ImportFile)
        .filter(ImportFile.import_file_id == record.import_file_id, ImportFile.is_active == True)  # noqa: E712
        .first()
    )
    if imp_file:
        ensure_file_open(imp_file)
    if bool(getattr(record, "is_declaration_locked", False)):
        validate_not_locked(record, imp_file)

    idem_key = (payload.idempotency_key or "").strip() or None
    if idem_key:
        existing_audit = (
            db.query(AuditLog.log_id, AuditLog.new_values)
            .filter(
                AuditLog.entity_type == "CustomsClearanceRecord",
                AuditLog.entity_id == record_id,
                AuditLog.action == "DUTY_COMPONENTS_RECONCILED",
            )
            .all()
        )
        for _log_id, raw_new in existing_audit:
            if not raw_new:
                continue
            try:
                parsed = json.loads(raw_new)
            except (TypeError, ValueError) as exc:
                logger.exception(
                    "Corrupt AuditLog.new_values JSON during idempotency check (log_id=%s, record_id=%s)",
                    _log_id,
                    record_id,
                )
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Corrupt audit log entry (log_id={_log_id}) prevented idempotency verification.",
                ) from exc
            if not isinstance(parsed, dict):
                logger.error(
                    "Non-object AuditLog.new_values JSON during idempotency check (log_id=%s, record_id=%s, type=%s)",
                    _log_id,
                    record_id,
                    type(parsed).__name__,
                )
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Corrupt audit log entry (log_id={_log_id}) prevented idempotency verification.",
                )
            if parsed.get("idempotency_key") == idem_key:
                raise coded_error(
                    status.HTTP_409_CONFLICT,
                    "CC_RECONCILE_DUPLICATE_REQUEST",
                    f"تم تنفيذ طلب تسوية مكونات الرسوم بهذا المفتاح ({idem_key}) مسبقًا.",
                    idempotency_key=idem_key,
                )

    new_source, review_mode, claim_to_set, sadad_to_set = validate_reconcile_source_policy(
        record,
        confirm_nafeza_source=payload.confirm_nafeza_source,
        confirm_legacy_null_review=payload.confirm_legacy_null_review,
        nafeza_claim_number=payload.nafeza_claim_number,
        sadad_number=payload.sadad_number,
    )

    target_total = reconcile_duty_target_total(record)
    old_actual_total_check = getattr(record, "actual_duty_total", None)
    if (
        new_source == DUTY_SOURCE_NAFEZA_ACTUAL
        and (old_actual_total_check is None or float(old_actual_total_check) <= MONEY_TOLERANCE)
        and target_total > MONEY_TOLERANCE
    ):
        raise build_actual_duty_zero_conflict_error(record)
    new_components: Dict[str, float] = {
        field: round(float(getattr(payload, field) or 0.0), 2)
        for field in DUTY_COMPONENT_FIELDS
    }
    comp_sum = validate_reconcile_components_sum(target_total, new_components)

    # Optimistic concurrency check against caller's version (strict) & optional expected_updated_at.
    from modules.common.record_version import _build_conflict_detail, check_version_conflict
    check_version_conflict(record, payload.version, table_name="customs_clearance_records")
    old_updated_at = record.updated_at
    if payload.expected_updated_at is not None:
        if _normalize_utc_naive(payload.expected_updated_at) != _normalize_utc_naive(old_updated_at):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=_build_conflict_detail(
                    record,
                    "customs_clearance_records",
                    record_id,
                    payload.version,
                    getattr(record, "version", 1) or 1,
                ),
            )

    old_components: Dict[str, Optional[float]] = {
        field: (None if getattr(record, field) is None else float(getattr(record, field)))
        for field in DUTY_COMPONENT_FIELDS
    }
    old_source = getattr(record, "actual_duty_source", None)
    old_actual_total = record.actual_duty_total
    old_claim = getattr(record, "nafeza_claim_number", None)
    old_sadad = getattr(record, "sadad_number", None)

    settlement = (
        db.query(LandedCostSettlementRecord)
        .filter(
            LandedCostSettlementRecord.import_file_id == record.import_file_id,
            LandedCostSettlementRecord.is_active == True,  # noqa: E712
        )
        .first()
    )
    if not settlement:
        settlement_sync_status = "NO_SETTLEMENT"
    elif settlement.status in SETTLEMENT_LOCKED_STATUSES:
        settlement_sync_status = "SKIPPED_LOCKED"
    else:
        settlement_sync_status = "DRAFT_READY_FOR_REPREVIEW"

    reconciled_at = _now()
    update_values: Dict[str, Any] = {
        **new_components,
        "actual_duty_source": new_source,
        "updated_at": reconciled_at,
        "updated_by": user,
        "version": CustomsClearanceRecord.version + 1,
    }
    if claim_to_set is not None:
        update_values["nafeza_claim_number"] = claim_to_set
    if sadad_to_set is not None:
        update_values["sadad_number"] = sadad_to_set

    where_clauses = [
        CustomsClearanceRecord.customs_clearance_id == record_id,
        CustomsClearanceRecord.is_active == True,  # noqa: E712
        _col_equals(CustomsClearanceRecord.updated_at, old_updated_at),
        _col_equals(CustomsClearanceRecord.actual_duty_source, old_source),
        _col_equals(CustomsClearanceRecord.actual_duty_total, old_actual_total),
        *[
            _col_equals(getattr(CustomsClearanceRecord, field), old_components[field])
            for field in DUTY_COMPONENT_FIELDS
        ],
    ]
    if payload.version is not None:
        where_clauses.append(CustomsClearanceRecord.version == payload.version)

    before_snapshot = {
        "components": old_components,
        "actual_duty_total": old_actual_total,
        "total_duty_payable": record.total_duty_payable,
        "duty_paid_amount": record.duty_paid_amount,
        "actual_duty_source": old_source,
        "nafeza_claim_number": old_claim,
        "sadad_number": old_sadad,
        "updated_at": old_updated_at.isoformat() if old_updated_at else None,
    }
    after_snapshot = {
        "components": new_components,
        "components_sum": comp_sum,
        "actual_duty_total": old_actual_total,
        "target_total": target_total,
        "total_duty_payable": record.total_duty_payable,
        "duty_paid_amount": record.duty_paid_amount,
        "actual_duty_source": new_source,
        "source_review_mode": review_mode,
        "nafeza_claim_number": claim_to_set or old_claim,
        "sadad_number": sadad_to_set or old_sadad,
        "reason": payload.reason.strip(),
        "supporting_ref": (payload.supporting_ref or "").strip() or None,
        "settlement_sync_status": settlement_sync_status,
        "idempotency_key": idem_key,
        "updated_at": reconciled_at.isoformat(),
    }

    try:
        res = db.execute(
            update(CustomsClearanceRecord)
            .where(*where_clauses)
            .values(**update_values)
        )
        if res.rowcount == 0:
            db.rollback()
            fresh_row = repo.get_customs_clearance_by_id(db, record_id, include_inactive=True)
            fresh_ver = getattr(fresh_row, "version", getattr(record, "version", 1) or 1) if fresh_row else (getattr(record, "version", 1) or 1)
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=_build_conflict_detail(
                    fresh_row or record,
                    "customs_clearance_records",
                    record_id,
                    payload.version,
                    fresh_ver,
                ),
            )

        summary = (
            f"Reconciled duty components for {record.clearance_code} "
            f"(mode={review_mode}, sum={comp_sum:.2f}, settlement={settlement_sync_status}): "
            f"{payload.reason.strip()}"
        )
        db.add(
            AuditLog(
                entity_type="CustomsClearanceRecord",
                entity_id=record_id,
                entity_code=record.clearance_code,
                action="DUTY_COMPONENTS_RECONCILED",
                changes_summary=summary,
                old_values=json.dumps(before_snapshot, ensure_ascii=False, default=str),
                new_values=json.dumps(after_snapshot, ensure_ascii=False, default=str),
                performed_by=user,
            )
        )
        db.commit()
    except HTTPException:
        raise
    except Exception:
        db.rollback()
        raise

    if settlement_sync_status == "SKIPPED_LOCKED" and settlement is not None:
        logger.warning(
            "Duty components reconciled on %s while settlement %s is locked (%s); settlement snapshot not modified.",
            record.clearance_code,
            settlement.settlement_code,
            settlement.status,
        )

    db.expire_all()
    refreshed = repo.get_customs_clearance_by_id(db, record_id, include_inactive=False)
    return DutyComponentsReconcileResponse(
        customs_clearance_id=record_id,
        clearance_code=refreshed.clearance_code,
        import_file_id=refreshed.import_file_id,
        actual_duty_total=target_total,
        components_sum=comp_sum,
        actual_duty_source=refreshed.actual_duty_source,
        source_review_mode=review_mode,
        components_before=old_components,
        components_after=new_components,
        settlement_sync_status=settlement_sync_status,
        reconciled_by=user,
        reconciled_at=reconciled_at,
        updated_at=refreshed.updated_at,
        idempotency_key=idem_key,
    )


# ── CL-03: duty payment (main route + legacy /{id}/pay-duty adapter) ─────────

def _record_duty_payment(
    db: Session,
    import_file_id: int,
    record_id: int,
    *,
    receipt_no: str,
    sadad_no: Optional[str],
    bank_name: Optional[str],
    payment_date: Optional[datetime],
    payment_method: Optional[str],
    paid_amount: float,
    receipt_file_url: Optional[str],
    payment_notes: Optional[str],
    record_status: str,
    user: str,
    variance_reason: Optional[str] = None,
    nafeza_assessment_json: Optional[Dict[str, Any]] = None,
    expected_version: Optional[int] = None,
) -> CustomsClearanceRecord:
    """The single CL-03 write (both routes): the assessed total is never overwritten by the paid amount."""
    pay_dt = payment_date or _now()

    def write():
        imp_file = _require_import_file(db, import_file_id)
        record = get_customs_clearance_service(db, record_id)
        _cas_if_existing(db, record, expected_version)
        record.bank_receipt_no = receipt_no
        record.sadad_number = sadad_no
        record.paying_bank_name = enum_codes.normalize(enum_codes.DUTY_BANK, bank_name.strip()) if bank_name else bank_name
        record.payment_date = pay_dt
        record.payment_method = enum_codes.normalize(enum_codes.PAYMENT_METHOD, payment_method) or "SADAD_EFINANCE"
        record.duty_paid_amount = paid_amount
        if receipt_file_url:
            record.receipt_file_url = receipt_file_url
        if payment_notes:
            record.payment_notes = payment_notes
            record.notes = (record.notes or "") + f" | Customs payment: {payment_notes}"
        if variance_reason:
            record.duty_variance_reason = variance_reason
        if nafeza_assessment_json:
            record.nafeza_assessment_json = nafeza_assessment_json
        _apply_unrounded_variance(record)
        record.payment_status = "Paid & Verified"
        record.status = record_status
        _touch(record, user)

        imp_file.customs_duty_paid_amount = paid_amount
        imp_file.customs_duty_receipt_no = receipt_no
        imp_file.customs_duty_sadad_no = sadad_no
        imp_file.customs_duty_payment_date = pay_dt
        imp_file.customs_duty_payment_status = "PAID"
        imp_file.current_module = "Phase 7 - Customs Clearance & Duty Payment"
        set_file_tracking(imp_file, stage_code="DUTY_PAID", next_action=msg("NA_CL_ISSUE_GREEN_RELEASE"))
        _raise_progress(imp_file, 92.0)
        _touch(imp_file, user)
        return record, _file_label(imp_file)

    record, file_label = _commit_write(db, write)
    paid_msg = msg(
        "CC_DUTIES_PAID",
        import_file_code=file_label,
        paid_amount=_money(paid_amount),
        sadad_no=sadad_no or "-",
        receipt_no=receipt_no,
    )
    _step_follow_ups(
        db, "CL-03", import_file_id, user=user,
        complete_types=("CUSTOMS_DUTY_PAYMENT", "CL-03"), note_msg=paid_msg,
        dispatch=dict(
            existing_types=("CUSTOMS_FINAL_RELEASE", "CL-04"),
            task_msg=msg("CC_TASK_RELEASE", import_file_code=file_label, paid_amount=_money(paid_amount),
                         sadad_no=sadad_no or "-"),
            task_type="CUSTOMS_FINAL_RELEASE", priority="Urgent", assigned_user="Customs Broker", due_in_days=2,
        ),
        lifecycle=dict(
            completed_step_code="STEP_16", target_step_codes=["STEP_17"], notes_msg=paid_msg,
            assigned_user="Customs Broker", next_action_msg=msg("NA_CL_ISSUE_GREEN_RELEASE"), min_progress_percent=92.0,
        ),
    )
    db.refresh(record)
    return record


def record_customs_duty_payment_service(
    db: Session, payload: CustomsDutyPaymentSubmit, user: str = SYSTEM_USER
) -> CustomsClearanceRecord:
    """CL-03: needs the file's assessed record (409, never auto-created) and a payment covering the assessed
    total (400, partial payments are refused)."""
    imp_file = _require_import_file(db, payload.import_file_id, "ملف الشحنة الاستيرادية المحدد غير موجود أو غير نشط.")
    validate_settlement_open(db, payload.import_file_id, "سداد الرسوم الجمركية")
    receipt_no = payload.bank_receipt_no.strip()
    validate_bank_receipt_no(receipt_no)
    sadad_no = payload.sadad_number.strip()
    if len(sadad_no) < 3:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="رقم منظومة سداد / E-Finance يجب ألا يقل عن 3 أحرف.")
    if payload.duty_paid_amount <= 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="المبلغ المسدد للرسوم الجمركية يجب أن يكون أكبر من الصفر.")

    record = repo.get_active_clearance_for_file(db, payload.import_file_id)
    validate_not_released(record, imp_file)
    validate_not_locked(record, imp_file)
    validate_not_paid(record)
    validate_duty_payment_amount(record, payload.duty_paid_amount)
    validate_exemption_resolution_for_payment(record)

    return _record_duty_payment(
        db, payload.import_file_id, record.customs_clearance_id,
        receipt_no=receipt_no, sadad_no=sadad_no, bank_name=payload.paying_bank_name,
        payment_date=payload.payment_date, payment_method=payload.payment_method,
        paid_amount=payload.duty_paid_amount, receipt_file_url=payload.receipt_file_url,
        payment_notes=payload.payment_notes, record_status="Duty Paid - Ready for Final Release", user=user,
        expected_version=payload.version,
    )


def submit_duty_payment_service(
    db: Session, record_id: int, payload: DutyPaymentSubmit, user: str = SYSTEM_USER
) -> CustomsClearanceRecord:
    """Legacy BP-031 ``/{id}/pay-duty``: a thin adapter over the CL-03 rules. The paid amount is
    ``duty_paid_amount`` (or, for old clients, ``actual_duty_total``); the client cannot change the assessed or
    estimated totals any more."""
    validate_bank_receipt_no(payload.bank_receipt_no)
    record = get_customs_clearance_service(db, record_id)
    validate_settlement_open(db, record.import_file_id, "سداد الرسوم الجمركية")
    imp_file = _require_import_file(db, record.import_file_id)
    validate_not_released(record, imp_file)
    validate_not_locked(record, imp_file)
    validate_not_paid(record)
    paid_amount = payload.duty_paid_amount if payload.duty_paid_amount is not None else payload.actual_duty_total
    if paid_amount is None or paid_amount <= 0:
        raise coded_error(
            status.HTTP_400_BAD_REQUEST,
            "CC_DUTY_PAID_AMOUNT_REQUIRED",
            "المبلغ المسدد للرسوم الجمركية مطلوب ويجب أن يكون أكبر من الصفر.",
        )
    validate_duty_payment_amount(record, paid_amount)
    validate_exemption_resolution_for_payment(record)

    return _record_duty_payment(
        db, record.import_file_id, record.customs_clearance_id,
        receipt_no=payload.bank_receipt_no.strip(),
        sadad_no=(payload.sadad_number or "").strip() or None,
        bank_name=payload.paying_bank_name,
        payment_date=payload.payment_date, payment_method=payload.payment_method,
        paid_amount=float(paid_amount), receipt_file_url=payload.receipt_file_url,
        payment_notes=payload.payment_notes, record_status="Duty Paid", user=user,
        variance_reason=payload.duty_variance_reason, nafeza_assessment_json=payload.nafeza_assessment_json,
        expected_version=payload.version,
    )


# ── CL-04: final release (main route + legacy /{id}/complete-release adapter) ─

def _issue_release(
    db: Session, imp_file: ImportFile, record: Optional[CustomsClearanceRecord], payload: Any, user: str
) -> CustomsClearanceRecord:
    """Shared CL-04 guards + write. ``payload`` is a CustomsFinalReleaseSubmit or a CompleteReleaseSubmit."""
    validate_not_released(record, imp_file)
    validate_acid_not_expired_for_release(imp_file)
    from modules.air_operations.model import AirOperationReviewSession

    if db.query(AirOperationReviewSession.session_id).filter(
        AirOperationReviewSession.import_file_id == imp_file.import_file_id,
        AirOperationReviewSession.is_active.is_(True),
        AirOperationReviewSession.is_blocked_for_clearance.is_(True),
    ).first() is not None:
        raise HTTPException(status_code=409, detail="The active draft AWB requires independent approvals.")
    validate_release_not_quarantined(record)
    validate_release_payment(record)
    validate_release_regulatory_requirements(db, imp_file.import_file_id)
    permit_no = validate_release_permit_no(payload.release_permit_no)

    import_file_id, record_id = imp_file.import_file_id, record.customs_clearance_id
    rel_dt = payload.release_date or _now()
    release_type = enum_codes.normalize(enum_codes.RELEASE_TYPE, payload.release_type) or "FINAL_GREEN"

    def write():
        target_file = _require_import_file(db, import_file_id)
        target = get_customs_clearance_service(db, record_id)
        _cas_if_existing(db, target, payload.version)
        target.release_permit_no = permit_no
        target.release_date = rel_dt
        if payload.release_officer_name:
            target.release_officer_name = payload.release_officer_name
        target.release_type = release_type
        if payload.release_document_url:
            target.release_document_url = payload.release_document_url
        if payload.gate_pass_number:
            target.gate_pass_number = payload.gate_pass_number
        if payload.port_gate_out_date:
            target.port_gate_out_date = payload.port_gate_out_date
        target.demurrage_storage_fees = payload.demurrage_storage_fees or 0.0
        target.dispatch_authorized = payload.dispatch_authorized
        target.dispatch_date = _now() if payload.dispatch_authorized else None
        if payload.transport_instructions:
            target.transport_instructions = payload.transport_instructions
        target.status = FINAL_RELEASE_STATUS
        target.is_declaration_locked = True
        target.declaration_locked_at = rel_dt
        target.declaration_locked_by = user
        if payload.notes:
            target.notes = (target.notes or "") + f" | Customs release: {payload.notes}"
        _touch(target, user)

        target_file.is_customs_released = True
        target_file.customs_released_at = rel_dt
        target_file.customs_release_permit_no = permit_no
        target_file.customs_release_type = release_type
        if payload.release_officer_name:
            target_file.customs_release_officer = payload.release_officer_name
        if payload.gate_pass_number:
            target_file.customs_gate_pass_no = payload.gate_pass_number
        target_file.current_module = "Phase 7 - Customs Clearance & Release"
        set_file_tracking(
            target_file, stage_code="CUSTOMS_RELEASED", next_action=msg("NA_TR_BOOK_INLAND_TRANSPORT_MONITOR_FREE_TIME")
        )
        _raise_progress(target_file, 95.0)
        _touch(target_file, user)
        free_days = target.free_days_allowed or target_file.target_free_days or 14
        return target, _file_label(target_file), free_days

    released, file_label, free_days = _commit_write(db, write)
    release_msg = msg("CC_RELEASE_ISSUED", import_file_code=file_label, permit_no=permit_no)
    _follow_up(db, "CL-04 task completion", _complete_tasks, db, import_file_id,
               ("CUSTOMS_FINAL_RELEASE", "CL-04"), release_msg, user)
    _follow_up(db, "TR-01 task dispatch", _dispatch_task, db, import_file_id,
               existing_types=("INLAND_TRANSPORT", "TR-01"),
               task_msg=msg("CC_TASK_INLAND_TRANSPORT", import_file_code=file_label, permit_no=permit_no),
               task_type="INLAND_TRANSPORT", priority="High", assigned_user="Logistics Officer", due_in_days=2, user=user)
    _follow_up(db, "TR-02 task dispatch", _dispatch_task, db, import_file_id,
               existing_types=("DEMURRAGE_TRACKING", "TR-02"),
               task_msg=msg("CC_TASK_FREE_TIME_MONITOR", import_file_code=file_label, free_days=free_days),
               task_type="DEMURRAGE_TRACKING", priority="Medium", assigned_user="Operations Team", due_in_days=2, user=user)
    _follow_up(db, "CL-04 notification", _notify, db, import_file_id, release_msg)
    _follow_up(db, "Lifecycle advance STEP_17->STEP_18", _advance, db, import_file_id,
               completed_step_code="STEP_17", target_step_codes=["STEP_18"], notes_msg=release_msg,
               assigned_user="Customs Broker", stage_code="CUSTOMS_RELEASED",
               next_action_msg=msg("NA_TR_BOOK_INLAND_TRANSPORT"), min_progress_percent=95.0)
    db.refresh(released)
    return released


def issue_final_customs_release_service(
    db: Session,
    payload: CustomsFinalReleaseSubmit,
    user: str = SYSTEM_USER,
) -> CustomsClearanceRecord:
    """CL-04: ACID hard block (DC-02), the record must belong to ``import_file_id`` (400), duty fully paid (400,
    no auto-created record), then the green release, ImportFile sync (progress >= 95%) and the TR tasks."""
    imp_file = _require_import_file(db, payload.import_file_id, f"ملف الشحنة رقم ({payload.import_file_id}) غير مسجل أو محذوف.")

    record = None
    if payload.clearance_id:
        record = repo.get_customs_clearance_by_id(db, payload.clearance_id)
        if record is not None and record.import_file_id != payload.import_file_id:
            raise coded_error(
                status.HTTP_400_BAD_REQUEST,
                "CC_RELEASE_RECORD_FILE_MISMATCH",
                "سجل التخليص المحدد لا يخص ملف الشحنة.",
                clearance_id=payload.clearance_id,
                import_file_id=payload.import_file_id,
            )
    if record is None:
        record = repo.get_active_clearance_for_file(db, payload.import_file_id)
    return _issue_release(db, imp_file, record, payload, user)


def complete_customs_release_service(
    db: Session, record_id: int, payload: CompleteReleaseSubmit, user: str = SYSTEM_USER
) -> CustomsClearanceRecord:
    """Legacy BP-032 ``/{id}/complete-release``: a thin adapter over the CL-04 guards and write."""
    record = get_customs_clearance_service(db, record_id)
    imp_file = _require_import_file(db, record.import_file_id, f"ملف الشحنة رقم ({record.import_file_id}) غير مسجل أو محذوف.")
    return _issue_release(db, imp_file, record, payload, user)


# ── LOG-BOND-003: under-bond release and lab quarantine ──────────────────────

def issue_under_bond_release_service(
    db: Session, record_id: int, payload: UnderBondReleaseSubmit, user: str = SYSTEM_USER
) -> CustomsClearanceRecord:
    """Conditional under-bond release: goods move to the factory warehouse under a quarantine lock while the lab
    tests run. Refused (409) once the shipment is under bond or finally released."""
    record = get_customs_clearance_service(db, record_id)
    if not payload.bond_guarantee_ref or len(payload.bond_guarantee_ref.strip()) < 3:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="لا يمكن السحب على عهدة بدون إرفاق رقم التعهد أو خطاب الضمان البنكي/الجمركي المعتمد.",
        )
    imp_file = db.query(ImportFile).filter(ImportFile.import_file_id == record.import_file_id).first()
    validate_under_bond_allowed(record, imp_file)
    _cas_if_existing(db, record, payload.version)

    bond_ref = payload.bond_guarantee_ref.strip()
    record.is_under_bond_release = True
    record.bond_guarantee_ref = bond_ref
    record.quarantine_lock = True
    record.dispatch_authorized = False
    record.lab_test_result = "Pending"
    record.status = "Under Bond Released"
    record.release_date = payload.temporary_release_date
    record.port_gate_out_date = payload.temporary_release_date
    record.notes = (record.notes or "") + f" | Under-bond withdrawal, undertaking #{bond_ref} to: {payload.customs_warehouse_location}"
    _touch(record, user)
    if imp_file:
        imp_file.current_module = "Phase 7 - Customs Clearance & Inspection"
        set_file_tracking(imp_file, stage_code="UNDER_BOND_QUARANTINE", next_action=msg("NA_CL_AWAIT_LAB_RESULTS"))
        _touch(imp_file, user)
    db.commit()
    db.refresh(record)
    return record


def record_lab_result_and_lift_quarantine_service(
    db: Session, record_id: int, payload: LabTestResultSubmit, user: str = SYSTEM_USER, can_release: bool = False
) -> CustomsClearanceRecord:
    """Store the LAB_TEST_RESULT code. CONFORMING + lift: the quarantine lock is lifted; the final release
    (status, dispatch, ``is_customs_released``) only follows when the duty is fully paid (Q3) AND the acting user
    holds ``customs_clearance.release`` (``can_release``, resolved by the router). Refused (409) once the lock is
    lifted or the record is finally released."""
    record = get_customs_clearance_service(db, record_id)
    ensure_file_open(db, record.import_file_id)
    if not record.is_under_bond_release:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="هذه الشحنة ليست مقيدة في مسار السحب على عهدة أو التحفظ الجمركي.",
        )
    validate_lab_result_open(record)
    _cas_if_existing(db, record, payload.version)
    imp_file = db.query(ImportFile).filter(ImportFile.import_file_id == record.import_file_id).first()

    record.lab_test_result = payload.lab_test_result
    record.lab_certificate_number = payload.lab_certificate_number
    if payload.lab_test_result == LAB_CONFORMING:
        if payload.lift_quarantine_lock:
            record.quarantine_lock = False
            record.quarantine_lifted_date = payload.test_completion_date or _now()
            record.quarantine_lifted_by = "Customs Laboratory Authority"
            try:
                from modules.warehouse_receiving.service import release_quarantine_lock_for_file
                release_quarantine_lock_for_file(db, record.import_file_id, user=user)
            except Exception as exc:
                db.rollback()
                logger.exception("Failed to lift warehouse quarantine lock for import_file_id=%s: %s", record.import_file_id, exc)
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"فشل فك حظر الحجر الصحي بالمستودع لملف الشحنة {record.import_file_id}: {exc}",
                )
            if can_release and is_duty_fully_paid(record):
                record.dispatch_authorized = True
                record.status = FINAL_RELEASE_STATUS
                if imp_file:
                    set_file_tracking(
                        imp_file, stage_code="LAB_APPROVED_RELEASED", next_action=msg("NA_WAREHOUSE_READY_FOR_DISPATCH")
                    )
                    imp_file.is_customs_released = True
            elif imp_file and not is_duty_fully_paid(record):
                set_file_tracking(imp_file, next_action=msg("NA_CL_RECORD_DUTY_PAYMENT"))
            elif imp_file:
                set_file_tracking(imp_file, next_action=msg("NA_CL_ISSUE_GREEN_RELEASE"))
    else:
        record.quarantine_lock = True
        record.dispatch_authorized = False
        record.status = "Lab Non-Conforming - Rejected"
        if imp_file:
            set_file_tracking(imp_file, stage_code="LAB_REJECTED", next_action=msg("NA_CL_RE_EXPORT_OR_DISPOSAL"))
    _touch(record, user)
    if imp_file:
        _touch(imp_file, user)
    db.commit()
    db.refresh(record)
    return record


# ── CL-05: clearance fees & port invoices ────────────────────────────────────

def generate_clearance_invoice_code(db: Session) -> str:
    """Next ``CLI-YYYY-NNNN`` invoice code (per year, highest suffix + 1)."""
    return repo.generate_clearance_invoice_code(db)


def _invoice_bucket(expense_category: Optional[str]) -> str:
    """clearance / port / handling / other for one invoice category (codes; legacy free text by keyword)."""
    code = enum_codes.normalize(enum_codes.CLEARANCE_EXPENSE_CATEGORY, expense_category or "")
    if enum_codes.is_code(enum_codes.CLEARANCE_EXPENSE_CATEGORY, code):
        for bucket, codes in _CODE_BUCKETS:
            if code in codes:
                return bucket
        return "other"
    text = (expense_category or "").lower()
    for bucket in ("clearance", "port", "handling"):
        if any(keyword in text for keyword in _LEGACY_KEYWORDS[bucket]):
            return bucket
    return "other"


def _bucket_totals(invoices: Iterable[ClearanceExpenseInvoice]) -> Dict[str, Decimal]:
    totals = {"clearance": Decimal("0"), "port": Decimal("0"), "handling": Decimal("0"), "other": Decimal("0")}
    for inv in invoices:
        totals[_invoice_bucket(inv.expense_category)] += to_decimal(inv.net_payable_egp)
    return totals


def _recalculate_clearance_expenses_aggregates(db: Session, import_file_id: int, clearance_record_id: Optional[int] = None) -> None:
    """Business part of the CL-05 totals: clearance record + import file (same transaction as the invoice)."""
    db.flush()
    invoices = repo.get_active_invoices_for_file(db, import_file_id)
    total_net = sum((to_decimal(inv.net_payable_egp) for inv in invoices), Decimal("0"))
    buckets = _bucket_totals(invoices)

    clearance = None
    if clearance_record_id:
        clearance = repo.get_customs_clearance_by_id(db, clearance_record_id, include_inactive=True)
    if not clearance:
        clearance = repo.get_latest_clearance_for_file(db, import_file_id)
    if clearance:
        clearance.clearance_invoices_count = len(invoices)
        clearance.total_clearance_expenses_egp = q_money(total_net)
        clearance.total_port_expenses_egp = q_money(buckets["port"])
        clearance.total_handling_expenses_egp = q_money(buckets["handling"])
        clearance.updated_at = _now()
        from modules.common.record_version import bump_version_only
        bump_version_only(clearance, table_name="customs_clearance_records", db=db)

    imp_file = db.query(ImportFile).filter(ImportFile.import_file_id == import_file_id).first()
    if imp_file:
        imp_file.total_clearance_expenses_egp = float(q_money(total_net))
        imp_file.clearance_invoices_status = "Invoices Logged & Verified" if invoices else "Pending Invoices"
        _raise_progress(imp_file, 96.0)
        set_file_tracking(imp_file, next_action=msg("NA_TR_BOOK_INLAND_TRANSPORT_MONITOR_FREE_TIME"))
        imp_file.updated_at = _now()


def _sync_settlement_snapshot(db: Session, import_file_id: int, actor: str = SYSTEM_USER) -> None:
    """Landed-cost settlement snapshot: ``Clearance / <label_en>`` rows replace the earlier clearance rows."""
    from modules.financial_settlement.model import LandedCostSettlementRecord
    from modules.financial_settlement.service import recalculate_settlement_totals

    settlement = db.query(LandedCostSettlementRecord).filter(
        LandedCostSettlementRecord.import_file_id == import_file_id,
        LandedCostSettlementRecord.is_active == True,  # noqa: E712
    ).first()
    if not settlement:
        return
    if settlement.status in SETTLEMENT_LOCKED_STATUSES:
        logger.warning(
            "Skipping settlement snapshot sync for import_file_id=%s: settlement %s is locked (%s)",
            import_file_id,
            settlement.settlement_code,
            settlement.status,
        )
        return
    rows = [item for item in (settlement.expense_invoices or []) if not str(item.get("category", "")).startswith("Clearance / ")]
    for inv in repo.get_active_invoices_for_file(db, import_file_id):
        rows.append({
            "invoice_no": inv.invoice_number,
            "invoice_code": inv.invoice_code,
            "category": f"Clearance / {enum_codes.label_en(enum_codes.CLEARANCE_EXPENSE_CATEGORY, inv.expense_category)}",
            "provider_name": inv.provider_name,
            "currency": inv.currency,
            "amount_fx": float(inv.amount_fx) if inv.amount_fx is not None else None,
            "exchange_rate": float(inv.exchange_rate) if inv.exchange_rate is not None else None,
            "amount_egp": float(inv.amount_egp) if inv.amount_egp is not None else None,
            "vat_amount": float(inv.vat_amount) if inv.vat_amount is not None else None,
            "wht_amount": float(inv.wht_amount) if inv.wht_amount is not None else None,
            "net_payable_egp": float(inv.net_payable_egp) if inv.net_payable_egp is not None else None,
            "allocation_rule": inv.allocation_rule or "Equal",
        })
    settlement.expense_invoices = rows
    recalculate_settlement_totals(settlement, actor=actor)
    settlement.updated_at = _now()


def record_clearance_invoice_service(
    db: Session,
    payload: ClearanceExpenseInvoiceCreate,
    current_user: str = SYSTEM_USER,
) -> ClearanceExpenseInvoice:
    """CL-05: record a broker / port / handling invoice (EGP amount from FX when needed), update the record and
    file totals, then sync the settlement snapshot, close CL-05 tasks and notify."""
    validate_settlement_open(db, payload.import_file_id)
    imp_file = _require_import_file(db, payload.import_file_id)
    file_label = _file_label(imp_file)

    clearance_id = payload.customs_clearance_id
    if clearance_id:
        linked = repo.get_customs_clearance_by_id(db, clearance_id, include_inactive=True)
        if linked is None or linked.import_file_id != payload.import_file_id:
            raise coded_error(
                status.HTTP_400_BAD_REQUEST,
                "CC_INVOICE_RECORD_FILE_MISMATCH",
                "سجل التخليص المحدد للفاتورة لا يخص ملف الشحنة.",
                customs_clearance_id=clearance_id,
                import_file_id=payload.import_file_id,
            )
    else:
        latest_active = repo.get_active_clearance_for_file(db, payload.import_file_id)
        clearance_id = latest_active.customs_clearance_id if latest_active else None

    inv_no = payload.invoice_number.strip()
    prov_name = (payload.provider_name or "").strip()
    dup_q = db.query(ClearanceExpenseInvoice).filter(
        ClearanceExpenseInvoice.import_file_id == payload.import_file_id,
        ClearanceExpenseInvoice.is_active == True,  # noqa: E712
        func.trim(ClearanceExpenseInvoice.invoice_number) == inv_no,
    )
    if payload.provider_id is not None:
        dup_q = dup_q.filter(ClearanceExpenseInvoice.provider_id == payload.provider_id)
    else:
        dup_q = dup_q.filter(
            ClearanceExpenseInvoice.provider_id.is_(None),
            func.lower(func.trim(ClearanceExpenseInvoice.provider_name)) == prov_name.lower(),
        )
    if dup_q.first() is not None:
        raise CodedHTTPException(
            status.HTTP_409_CONFLICT,
            "CC_INVOICE_DUPLICATE",
            f"الفاتورة رقم '{inv_no}' مسجلة بالفعل لنفس المورد على هذا الملف الاستيرادي.",
            invoice_number=inv_no,
        )

    currency = (payload.currency or "EGP").strip() or "EGP"
    amount_egp_raw = payload.amount_egp
    amount_fx_dec = to_decimal(payload.amount_fx)
    if amount_egp_raw is None or to_decimal(amount_egp_raw) <= Decimal("0"):
        if currency.upper() != "EGP" and not payload.exchange_rate:
            raise coded_error(
                status.HTTP_400_BAD_REQUEST,
                "CC_INVOICE_FX_RATE_REQUIRED",
                "سعر الصرف مطلوب لفاتورة بعملة أجنبية.",
                currency=currency,
            )
        if amount_fx_dec > Decimal("0"):
            rate_dec = (
                to_decimal(payload.exchange_rate)
                if payload.exchange_rate is not None and to_decimal(payload.exchange_rate) != Decimal("0")
                else Decimal("1")
            )
            amount_egp_dec = q_money(amount_fx_dec * rate_dec)
        else:
            amount_egp_dec = to_decimal(amount_egp_raw)
    else:
        amount_egp_dec = to_decimal(amount_egp_raw)
    amount_egp = float(amount_egp_dec)
    # Stored rate: the given one; EGP = 1.0; a foreign invoice with only an EGP amount: implied rate or None.
    if payload.exchange_rate:
        stored_rate = payload.exchange_rate
    elif currency.upper() == "EGP":
        stored_rate = 1.0
    elif amount_fx_dec > Decimal("0") and amount_egp_dec:
        stored_rate = float(amount_egp_dec / amount_fx_dec)
    else:
        stored_rate = None
    from modules.common.withholding_tax import amounts, clearance_rate, resolve_subject, taxable_base
    from modules.external_service_providers.model import ExternalServiceProvider
    from modules.financial_settlement.landed_cost_engine_service import cairo_date, cairo_today

    provider = db.get(ExternalServiceProvider, payload.provider_id) if payload.provider_id else None
    subject = resolve_subject(
        provider, getattr(payload, "wht_subject", None),
        claimed=bool(payload.wht_deducted or to_decimal(payload.wht_amount)),
    )
    vat_dec = to_decimal(payload.vat_amount)
    taxable_base(amount_egp_dec, payload.vat_included, vat_dec, subject=subject)
    invoice_at = payload.invoice_date or _now()
    rate = clearance_rate(db, cairo_date(invoice_at) or cairo_today(), inv_no) if subject else Decimal("0")
    tax = amounts(amount_egp_dec, payload.vat_included, vat_dec, subject, rate)

    def write() -> ClearanceExpenseInvoice:
        invoice = ClearanceExpenseInvoice(
            invoice_code=repo.generate_clearance_invoice_code(db),
            import_file_id=payload.import_file_id,
            customs_clearance_id=clearance_id,
            invoice_number=payload.invoice_number.strip(),
            invoice_date=invoice_at,
            provider_id=payload.provider_id,
            provider_name=payload.provider_name.strip(),
            expense_category=enum_codes.normalize(enum_codes.CLEARANCE_EXPENSE_CATEGORY, payload.expense_category.strip()),
            currency=currency,
            amount_fx=payload.amount_fx or 0.0,
            exchange_rate=stored_rate,
            amount_egp=amount_egp_dec,
            vat_included=payload.vat_included,
            vat_amount=vat_dec,
            wht_subject=subject,
            wht_deducted=subject and tax.withheld > 0,
            wht_amount=tax.withheld,
            net_payable_egp=tax.net,
            payment_status=payload.payment_status or "Unpaid",
            payment_ref=payload.payment_ref,
            document_url=payload.document_url,
            allocation_rule=payload.allocation_rule or "Equal",
            notes=payload.notes,
            is_verified=True,
            is_active=True,
            created_by=current_user,
            updated_by=current_user,
        )
        repo.add(db, invoice)
        if stored_rate is None:
            invoice.exchange_rate = None  # the column's 1.0 insert default replaced a None: clear it explicitly
        _recalculate_clearance_expenses_aggregates(db, payload.import_file_id, clearance_id)
        return invoice

    invoice = _commit_write(db, write)
    invoice_msg = msg(
        "CC_CLEARANCE_INVOICE_RECORDED",
        invoice_number=invoice.invoice_number,
        expense_category_enum_clearance_expense_category=invoice.expense_category,
        net_amount=_money(invoice.net_payable_egp),
        provider_name=invoice.provider_name or "-",
        import_file_code=file_label,
    )
    _follow_up(db, "CL-05 settlement snapshot", _sync_settlement_snapshot, db, payload.import_file_id, actor=current_user)
    _follow_up(db, "CL-05 task completion", _complete_tasks, db, payload.import_file_id,
               ("CLEARANCE_INVOICES", "CL-05"), invoice_msg, current_user,
               note_part="body", task_codes=("CL-05", "TSK-0205"), open_statuses=("Pending", "In Progress"))
    _follow_up(db, "CL-05 notification", _notify, db, payload.import_file_id, invoice_msg)
    db.refresh(invoice)
    return invoice


def get_clearance_invoices_by_file_service(
    db: Session,
    import_file_id: int
) -> ClearanceInvoicesSummaryResponse:
    """All active clearance invoices of a file with the category split."""
    invoices = repo.get_active_invoices_for_file(db, import_file_id, newest_first=True)
    total_amount = sum(inv.amount_egp for inv in invoices)
    total_vat = sum(inv.vat_amount for inv in invoices)
    total_wht = sum(inv.wht_amount for inv in invoices)
    net_payable = sum(inv.net_payable_egp for inv in invoices)
    buckets = _bucket_totals(invoices)
    total_other = round(net_payable - (buckets["clearance"] + buckets["port"] + buckets["handling"]), 2)
    if total_other < 0:
        total_other = 0.0

    return ClearanceInvoicesSummaryResponse(
        import_file_id=import_file_id,
        invoices_count=len(invoices),
        total_amount_egp=round(total_amount, 2),
        total_vat_egp=round(total_vat, 2),
        total_wht_egp=round(total_wht, 2),
        net_payable_egp=round(net_payable, 2),
        total_clearance_fees_egp=round(buckets["clearance"], 2),
        total_port_dues_egp=round(buckets["port"], 2),
        total_handling_stevedoring_egp=round(buckets["handling"], 2),
        total_other_expenses_egp=round(total_other, 2),
        invoices=[ClearanceExpenseInvoiceResponse.model_validate(inv) for inv in invoices],
    )


def delete_clearance_invoice_service(
    db: Session,
    invoice_id: int,
    current_user: str = SYSTEM_USER,
    expected_version: Optional[int] = None,
) -> bool:
    """Soft-delete a clearance invoice, recompute the totals, then resync the settlement snapshot."""
    from modules.common.record_version import verify_and_bump_version_or_409
    inv = repo.get_invoice_by_id(db, invoice_id)
    if not inv:
        raise HTTPException(status_code=404, detail="فاتورة التخليص غير موجودة أو محذوفة.")
    import_file_id = inv.import_file_id
    clearance_id = inv.customs_clearance_id
    ensure_file_open(db, import_file_id)
    validate_settlement_open(db, import_file_id)

    verify_and_bump_version_or_409(inv, expected_version, table_name="clearance_expense_invoices", db=db)
    inv.is_active = False
    _touch(inv, current_user)
    _recalculate_clearance_expenses_aggregates(db, import_file_id, clearance_id)
    db.commit()
    _follow_up(db, "CL-05 settlement snapshot", _sync_settlement_snapshot, db, import_file_id, actor=current_user)
    return True


def create_clearance_followup_log_service(
    db: Session,
    payload: ClearanceFollowupLogCreate,
    user: Optional[str] = None,
) -> ClearanceFollowupLog:
    """Create a customs clearance followup log and auto-sync the timeline."""
    clearance = db.query(CustomsClearanceRecord).filter(
        CustomsClearanceRecord.customs_clearance_id == payload.customs_clearance_id,
        CustomsClearanceRecord.is_active == True,
    ).first()
    if not clearance:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"قيد التخليص الجمركي {payload.customs_clearance_id} غير موجود أو محذوف.",
        )

    log = ClearanceFollowupLog(
        customs_clearance_id=payload.customs_clearance_id,
        import_file_id=payload.import_file_id,
        followup_seq=payload.followup_seq,
        followup_date=payload.followup_date,
        authority_type=payload.authority_type,
        official_contact=payload.official_contact,
        status_summary=payload.status_summary,
        action_required=payload.action_required,
        next_visit_date=payload.next_visit_date,
        is_completed=payload.is_completed,
        created_at=datetime.now(timezone.utc),
        created_by=user,
    )
    db.add(log)
    db.commit()
    db.refresh(log)

    # Sync timeline
    from modules.lifecycle_board.sync_engine import LifecycleAutoSyncEngine
    LifecycleAutoSyncEngine.sync_file_timeline(db, payload.import_file_id)

    return log


def get_clearance_followup_logs_service(
    db: Session,
    customs_clearance_id: Optional[int] = None,
    import_file_id: Optional[int] = None,
) -> List[ClearanceFollowupLog]:
    """Retrieve clearance followup logs filtered by clearance record or import file."""
    query = db.query(ClearanceFollowupLog)
    if customs_clearance_id is not None:
        query = query.filter(ClearanceFollowupLog.customs_clearance_id == customs_clearance_id)
    if import_file_id is not None:
        query = query.filter(ClearanceFollowupLog.import_file_id == import_file_id)
    return query.order_by(ClearanceFollowupLog.followup_seq.asc(), ClearanceFollowupLog.followup_date.asc()).all()


def complete_clearance_followup_service(
    db: Session,
    log_id: int,
    user: Optional[str] = None,
) -> ClearanceFollowupLog:
    """Mark a clearance followup log as completed and auto-sync timeline."""
    log = db.query(ClearanceFollowupLog).filter(ClearanceFollowupLog.log_id == log_id).first()
    if not log:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"سجل متابعة التخليص {log_id} غير موجود.",
        )

    log.is_completed = True
    db.commit()
    db.refresh(log)

    from modules.lifecycle_board.sync_engine import LifecycleAutoSyncEngine
    LifecycleAutoSyncEngine.sync_file_timeline(db, log.import_file_id)

    return log


# ── Batch 4B: exemption resolution & declaration lock ────────────────────────

def _apply_exemption_resolution(
    db: Session,
    record: CustomsClearanceRecord,
    imp_file: ImportFile,
    *,
    resolution_status: str,
    reason: Optional[str],
    difference_egp: Optional[float],
    user: str,
) -> Optional[int]:
    """Persist final Nafeza claim exemption resolution on ``record``.
    For NOT_APPLIED / PARTIAL, idempotently creates (inside the SAME transaction, zero auto-send)
    a manual follow-up SmartTask and stores its ``task_id`` on ``exemption_resolution_task_id``."""
    from decimal import Decimal, ROUND_HALF_UP
    from modules.smart_tasks.model import SmartTask

    clean_reason = (reason or "").strip() or None
    record.exemption_resolution_status = resolution_status
    record.exemption_not_applied_reason = clean_reason
    record.exemption_difference_egp = (
        Decimal(str(difference_egp)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if difference_egp is not None
        else (Decimal("0.00") if resolution_status == "APPLIED" else None)
    )

    if resolution_status not in EXEMPTION_FOLLOWUP_REQUIRED_STATUSES:
        return record.exemption_resolution_task_id

    existing_task = None
    if record.exemption_resolution_task_id:
        existing_task = (
            db.query(SmartTask)
            .filter(
                SmartTask.task_id == record.exemption_resolution_task_id,
                SmartTask.is_active == True,  # noqa: E712
                SmartTask.status.notin_(["Completed", "Cancelled"]),
            )
            .first()
        )
    if existing_task is None:
        existing_task = (
            db.query(SmartTask)
            .filter(
                SmartTask.import_file_id == record.import_file_id,
                SmartTask.task_type == "EXEMPTION_RESOLUTION",
                SmartTask.is_active == True,  # noqa: E712
                SmartTask.status.notin_(["Completed", "Cancelled"]),
            )
            .order_by(SmartTask.task_id.desc())
            .first()
        )

    if existing_task is None:
        task_msg = msg(
            "CC_EXEMPTION_RESOLUTION_TASK",
            clearance_code=record.clearance_code,
            resolution_status=resolution_status,
            difference_amount=_money(difference_egp),
            reason=clean_reason or "-",
        )
        existing_task = SmartTask(
            task_code=f"TASK-{uuid.uuid4().hex[:8].upper()}",
            import_file_id=record.import_file_id,
            import_file_code=_file_label(imp_file),
            **_task_fields(task_msg),
            task_type="EXEMPTION_RESOLUTION",
            priority="High",
            status="Pending",
            assigned_user="Customs Broker",
            due_date=(_now() + timedelta(days=2)).strftime("%Y-%m-%d"),
            created_by=user,
        )
        db.add(existing_task)
        db.flush()

    record.exemption_resolution_task_id = existing_task.task_id
    return existing_task.task_id


def record_exemption_resolution_service(
    db: Session,
    customs_clearance_id: int,
    payload: ExemptionResolutionSubmit,
    user: str = SYSTEM_USER,
) -> CustomsClearanceRecord:
    """Flat endpoint handler for recording final Nafeza claim exemption resolution."""
    from modules.common.record_version import check_version_conflict, verify_and_bump_version_or_409
    record = get_customs_clearance_service(db, customs_clearance_id)
    ensure_file_open(db, record.import_file_id)
    validate_settlement_open(db, record.import_file_id, "حسم الإعفاء الجمركي")
    imp_file = _require_import_file(db, record.import_file_id)
    validate_not_locked(record, imp_file)
    check_version_conflict(record, payload.version, table_name="customs_clearance_records")
    norm_status = validate_exemption_resolution_inputs(
        payload.exemption_resolution_status,
        payload.exemption_not_applied_reason,
        payload.exemption_difference_egp,
    )
    verify_and_bump_version_or_409(record, payload.version, table_name="customs_clearance_records", db=db)
    _apply_exemption_resolution(
        db,
        record,
        imp_file,
        resolution_status=norm_status,
        reason=payload.exemption_not_applied_reason,
        difference_egp=payload.exemption_difference_egp,
        user=user,
    )
    _touch(record, user)
    db.commit()
    db.refresh(record)

    _follow_up(
        db,
        "Exemption resolution audit log",
        _audit,
        db,
        record.customs_clearance_id,
        record.clearance_code,
        "EXEMPTION_RESOLUTION_RECORDED",
        user,
        new_data={
            "exemption_resolution_status": record.exemption_resolution_status,
            "exemption_not_applied_reason": record.exemption_not_applied_reason,
            "exemption_difference_egp": str(record.exemption_difference_egp) if record.exemption_difference_egp is not None else None,
            "exemption_resolution_task_id": record.exemption_resolution_task_id,
        },
    )
    db.refresh(record)
    return record


def lock_declaration_service(
    db: Session,
    customs_clearance_id: int,
    user: str = SYSTEM_USER,
    expected_version: Optional[int] = None,
) -> CustomsClearanceRecord:
    """Explicitly lock a customs declaration so direct edits return 409 CC_DECLARATION_LOCKED. Idempotent."""
    from modules.common.record_version import check_version_conflict, verify_and_bump_version_or_409
    record = get_customs_clearance_service(db, customs_clearance_id)
    ensure_file_open(db, record.import_file_id)
    if bool(record.is_declaration_locked):
        if expected_version is not None:
            check_version_conflict(record, expected_version, table_name="customs_clearance_records")
        return record
    verify_and_bump_version_or_409(record, expected_version, table_name="customs_clearance_records", db=db)
    now = _now()
    record.is_declaration_locked = True
    record.declaration_locked_at = now
    record.declaration_locked_by = user
    _touch(record, user)
    db.commit()
    db.refresh(record)

    _follow_up(
        db,
        "Declaration locked audit log",
        _audit,
        db,
        record.customs_clearance_id,
        record.clearance_code,
        "DECLARATION_LOCKED",
        user,
        new_data={
            "is_declaration_locked": True,
            "declaration_locked_at": now.isoformat(),
            "declaration_locked_by": user,
        },
    )
    db.refresh(record)
    return record

