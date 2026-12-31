"""
Business Logic & Workflows for Smart Tasks & Reminder Engine
"""

import re
from typing import Any, Dict, List, Optional
from datetime import datetime, date, timezone
from sqlalchemy import and_, or_
from sqlalchemy.orm import Session
from fastapi import HTTPException, Response, status

from modules.common.errors import CodedHTTPException
from modules.common.pagination import PageParams

from modules.smart_tasks.model import SmartTask
from modules.smart_tasks.schemas import (
    SmartTaskCreate,
    SmartTaskUpdate,
    SmartTaskSummaryMetrics,
)
import modules.smart_tasks.repository as repo
import modules.smart_tasks.validators as val
from modules.import_files.model import ImportFile
from modules.common.system_messages import msg, render_en


def _require_manager_task_authority(
    db: Session,
    *,
    reason: str,
    actor: Optional[Any] = None,
    user_name: str = "System",
) -> Dict[str, Any]:
    from modules.import_documentation.material_exception_authority import (
        validate_manager_override_authority,
    )

    try:
        return validate_manager_override_authority(
            db,
            reason=reason,
            actor=actor,
            user=user_name,
        )
    except HTTPException as exc:
        if exc.status_code == status.HTTP_403_FORBIDDEN:
            raise CodedHTTPException(
                status.HTTP_403_FORBIDDEN,
                "SMART_TASK_NA_MANAGER_REQUIRED",
                "Manager override authority is required to mark a required or system-generated task as Not Applicable.",
            ) from exc
        raise


def _is_system_or_required_task(task_type: Optional[str], evidence_required: Optional[bool]) -> bool:
    return bool(evidence_required) or (task_type or "").strip().lower() == "system generated"


def _apply_task_closure_guards(
    db: Session,
    *,
    existing_task_type: Optional[str],
    existing_evidence_required: Optional[bool],
    existing_attachment_url: Optional[str],
    existing_evidence_note: Optional[str],
    existing_na_reason: Optional[str],
    update_data: Dict[str, Any],
    actor: Optional[Any] = None,
    user_name: str = "System",
) -> None:
    # Block non-manager two-step bypass: flipping evidence_required True -> False
    # or changing task_type away from "System Generated" (even when status is omitted).
    if (
        "evidence_required" in update_data
        and bool(existing_evidence_required)
        and not bool(update_data["evidence_required"])
    ):
        _require_manager_task_authority(
            db,
            reason="Relaxing evidence_required on a required task",
            actor=actor,
            user_name=user_name,
        )

    if "task_type" in update_data:
        norm_new_type = str(update_data["task_type"] or "").strip().lower()
        if (existing_task_type or "").strip().lower() == "system generated" and norm_new_type != "system generated":
            _require_manager_task_authority(
                db,
                reason="Changing task_type away from System Generated",
                actor=actor,
                user_name=user_name,
            )
        elif norm_new_type == "system generated":
            update_data["task_type"] = "System Generated"

    target_status = update_data.get("status")
    if not target_status:
        return

    norm_status = str(target_status).strip().lower()
    effective_evidence_required = bool(
        update_data["evidence_required"]
        if "evidence_required" in update_data
        else existing_evidence_required
    )
    effective_task_type = (
        update_data["task_type"] if "task_type" in update_data else existing_task_type
    )

    if norm_status == "completed" and effective_evidence_required:
        attachment_url = (
            update_data["attachment_url"]
            if "attachment_url" in update_data
            else existing_attachment_url
        )
        evidence_note = (
            update_data["evidence_note"]
            if "evidence_note" in update_data
            else existing_evidence_note
        )
        if not str(attachment_url or "").strip() and not str(evidence_note or "").strip():
            raise CodedHTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                "SMART_TASK_EVIDENCE_REQUIRED",
                "Evidence (attachment URL or evidence note) is required to complete this task.",
            )

    if norm_status in ("not applicable", "cancelled"):
        na_reason_val = (
            update_data["na_reason"]
            if "na_reason" in update_data
            else existing_na_reason
        )
        clean_reason = str(na_reason_val or "").strip()
        if len(clean_reason) < 5:
            raise CodedHTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                "SMART_TASK_NA_REASON_REQUIRED",
                "A reason of at least 5 characters is required to mark a task as Not Applicable.",
            )
        update_data["na_reason"] = clean_reason

        if _is_system_or_required_task(effective_task_type, effective_evidence_required):
            auth_info = _require_manager_task_authority(
                db,
                reason=clean_reason,
                actor=actor,
                user_name=user_name,
            )
            update_data["na_approved_by"] = auth_info["approved_by"]
            update_data["na_approved_at"] = datetime.now(timezone.utc)


def create_task_service(
    db: Session,
    schema: SmartTaskCreate,
    user_name: str = "System",
    msg_code: Optional[str] = None,
    msg_params: Optional[dict] = None,
    step_code: Optional[str] = None,
    commit: bool = True,
    actor: Optional[Any] = None,
) -> SmartTask:
    """``msg_code`` / ``msg_params`` / ``step_code`` are for server-generated tasks only (routers never pass them).
    ``commit=False``: flush only, for callers that commit their own transaction afterwards."""
    val.validate_task_create(schema)
    na_approved_by: Optional[str] = None
    na_approved_at: Optional[datetime] = None
    norm_status = str(schema.status or "").strip().lower()
    if norm_status in ("completed", "not applicable", "cancelled"):
        guard_data: Dict[str, Any] = {
            "status": schema.status,
            "attachment_url": schema.attachment_url,
            "evidence_note": schema.evidence_note,
            "na_reason": schema.na_reason,
        }
        _apply_task_closure_guards(
            db,
            existing_task_type=schema.task_type,
            existing_evidence_required=schema.evidence_required,
            existing_attachment_url=schema.attachment_url,
            existing_evidence_note=schema.evidence_note,
            existing_na_reason=schema.na_reason,
            update_data=guard_data,
            actor=actor,
            user_name=user_name,
        )
        schema.na_reason = guard_data.get("na_reason", schema.na_reason)
        na_approved_by = guard_data.get("na_approved_by")
        na_approved_at = guard_data.get("na_approved_at")
    return repo.create_task(
        db, schema, created_by=user_name, msg_code=msg_code, msg_params=msg_params, step_code=step_code,
        commit=commit, na_approved_by=na_approved_by, na_approved_at=na_approved_at,
    )


# Text fields a system message code renders. A user edit that changes one of them makes the text user-owned.
_CODED_TEXT_FIELDS = ("title", "description", "notes")


def update_task_service(
    db: Session,
    task_id: int,
    schema: SmartTaskUpdate,
    user_name: str = "System",
    actor: Optional[Any] = None,
) -> SmartTask:
    from modules.common.record_version import check_version_conflict

    update_data = schema.model_dump(exclude_unset=True)
    expected_version = update_data.pop("version", None)
    existing = repo.get_task_by_id(db, task_id)
    if existing is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"المهمة رقم '{task_id}' غير موجودة.",
        )
    check_version_conflict(existing, expected_version=expected_version, table_name="smart_tasks")

    _apply_task_closure_guards(
        db,
        existing_task_type=existing.task_type,
        existing_evidence_required=existing.evidence_required,
        existing_attachment_url=existing.attachment_url,
        existing_evidence_note=existing.evidence_note,
        existing_na_reason=existing.na_reason,
        update_data=update_data,
        actor=actor,
        user_name=user_name,
    )

    if existing.msg_code and any(
        field in update_data and update_data[field] != getattr(existing, field) for field in _CODED_TEXT_FIELDS
    ):
        # The stored English render no longer matches the code: drop the code so every client shows the edit.
        update_data["msg_code"] = None
        update_data["msg_params"] = None
    task = repo.update_task(
        db, task_id, update_data, updated_by=user_name, expected_version=expected_version
    )
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"المهمة رقم '{task_id}' غير موجودة.",
        )
    return task


def mark_task_not_applicable_service(
    db: Session,
    task_id: int,
    na_reason: str,
    *,
    expected_version: Optional[int] = None,
    user_name: str = "System",
    actor: Optional[Any] = None,
) -> SmartTask:
    from modules.common.record_version import check_version_conflict

    existing = repo.get_task_by_id(db, task_id)
    if existing is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"المهمة رقم '{task_id}' غير موجودة.",
        )
    check_version_conflict(existing, expected_version=expected_version, table_name="smart_tasks")
    update_data: Dict[str, Any] = {
        "status": "Not Applicable",
        "na_reason": na_reason,
    }
    _apply_task_closure_guards(
        db,
        existing_task_type=existing.task_type,
        existing_evidence_required=existing.evidence_required,
        existing_attachment_url=existing.attachment_url,
        existing_evidence_note=existing.evidence_note,
        existing_na_reason=existing.na_reason,
        update_data=update_data,
        actor=actor,
        user_name=user_name,
    )
    task = repo.update_task(
        db, task_id, update_data, updated_by=user_name, expected_version=expected_version
    )
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"المهمة رقم '{task_id}' غير موجودة.",
        )
    return task


# (phase prefix, PHASE_FOLLOW_UP_TASK code, reminder type, priority, legacy Arabic title suffix).
# The legacy suffix only matches tasks created before the task codes existed; it is never written.
SYSTEM_PHASE_TASK_DEFS = [
    ("Phase 1", "FREIGHT_SCENARIO_FOLLOW_UP", "Carrier Quote Review", "High",
     "متابعة دراسة وسيناريوهات النولون وشغور الخطوط"),
    ("Phase 2", "PAYMENT_BUDGET_FOLLOW_UP", "Payment & Budget Follow-up", "High",
     "متابعة الاعتماد والموافقة المالية وصرف الدفعة"),
    ("Phase 3", "NAFEZA_ACID_FOLLOW_UP", "Bank Form 4 & ACID Registration", "Critical",
     "متابعة تسجيل نافذة وحصول على رقم ACID (19-Digit)"),
    ("Phase 4", "BOOKING_BL_FOLLOW_UP", "Draft B/L & Vessel Confirmation", "High",
     "متابعة حجز الشحن وتأكيد رص الحاويات وتأكيد B/L"),
    ("Phase 5", "CARGOX_DOCUMENT_TRANSFER", "CargoX Blockchain Exchange", "Critical",
     "استلام Commercial Invoice ونقل المستندات عبر CargoX"),
    ("Phase 6", "ARRIVAL_NOTICE_DECLARATION_46", "Arrival Notice & Customs Declaration 46", "Critical",
     "متابعة وصول التنويه Arrival Notice وتسجيل إقرار 46 جمارك"),
    ("Phase 7", "BROKER_RELEASE_FOLLOW_UP", "Customs Broker Inspection & Release", "Critical",
     "تنفيذ ملاحظات المخلص الجمركي واستخراج إذن الإفراج النهائي"),
    ("Phase 8", "WAREHOUSE_GRN_REVIEW", "Warehouse Receiving & GRN Verification", "High",
     "مراجعة سلامة السليم واستلام المخازن وتوليد إذن GRN"),
    ("Phase 9", "LANDED_COST_SETTLEMENT", "Landed Cost Settlement", "High",
     "تسوية محرك تكلفة الوصول الكلية Landed Cost وتوزيع المصاريف"),
    ("Phase 10", "ARCHIVE_REVIEW", "Archival Verification", "Medium",
     "مراجعة شروط الأرشفة وإغلاق الملف التاريخي"),
]


def _phase_matches(prefix: str, phase_text: str) -> bool:
    """'Phase 1' must not match 'Phase 10'."""
    return re.search(rf"{re.escape(prefix)}(?!\d)", phase_text) is not None


def auto_generate_system_tasks_for_file(db: Session, import_file: ImportFile):
    """
    Business Rule 2.4 A: Generate System Tasks automatically based on Phase progression.
    Titles/descriptions/notes are TASK_AUTO_PHASE_FOLLOW_UP (code + params, English render stored).
    """
    file_id = import_file.import_file_id
    file_code = import_file.custom_file_number or import_file.import_file_code
    phase = import_file.current_module or "Phase 1"

    for ph_prefix, task_enum_code, r_type, priority, legacy_suffix in SYSTEM_PHASE_TASK_DEFS:
        if not _phase_matches(ph_prefix, phase):
            continue
        # Coded tasks are recognised by their reminder type; legacy ones by the Arabic title suffix.
        existing = db.query(SmartTask).filter(
            SmartTask.import_file_id == file_id,
            SmartTask.is_active == True,
            or_(
                and_(SmartTask.task_type == "System Generated", SmartTask.reminder_type == r_type),
                SmartTask.title.ilike(f"%{legacy_suffix}%"),
            ),
        ).first()
        if existing:
            continue

        message = msg(
            "TASK_AUTO_PHASE_FOLLOW_UP",
            import_file_code=file_code,
            task_enum_phase_follow_up_task=task_enum_code,
        )
        create_schema = SmartTaskCreate(
            title=render_en(message.code, message.params, "title"),
            description=render_en(message.code, message.params, "body"),
            task_type="System Generated",
            import_file_id=file_id,
            import_file_code=file_code,
            phase_name=phase,
            assigned_user=import_file.owner or "Kamal",
            priority=priority,
            reminder_type=r_type,
            status="Pending",
            due_date=date.today().isoformat(),
            notes=render_en(message.code, message.params, "note"),
        )
        repo.create_task(
            db, create_schema, created_by="System Generator", msg_code=message.code, msg_params=message.params
        )


def auto_close_completed_phase_tasks(db: Session, import_file_id: int, completed_phase: str):
    """
    Business Rule 2.4: Auto-close system tasks when associated phase completes
    """
    tasks = db.query(SmartTask).filter(
        SmartTask.import_file_id == import_file_id,
        SmartTask.task_type == "System Generated",
        SmartTask.status.in_(["Pending", "In Progress"]),
        SmartTask.is_active == True,
    ).all()

    from modules.common.record_version import bump_version_only
    for t in tasks:
        if t.phase_name and completed_phase in t.phase_name:
            bump_version_only(t, table_name="smart_tasks", db=db)
            t.status = "Completed"
            t.is_auto_closed = True
            t.updated_at = datetime.now(timezone.utc)
    db.commit()


def get_dashboard_summary_metrics_service(db: Session) -> SmartTaskSummaryMetrics:
    """
    Executes real-time database queries to calculate the 9 Operational Dashboard Metrics
    """
    today_str = date.today().isoformat()

    # 1. Tasks
    all_tasks = db.query(SmartTask).filter(SmartTask.is_active == True).all()
    todays_tasks_cnt = sum(1 for t in all_tasks if t.due_date == today_str and t.status != "Completed")
    pending_tasks_cnt = sum(1 for t in all_tasks if t.status in ["Pending", "In Progress"])

    # 2. Shipments Metrics
    active_shipments = db.query(ImportFile).filter(
        ImportFile.is_active == True,
        ImportFile.status != "Closed",
    ).all()

    upcoming_shipments_cnt = len(active_shipments)
    arriving_this_week_cnt = sum(1 for s in active_shipments if s.required_eta or s.estimated_cost > 0)
    eta_changes_cnt = sum(1 for s in active_shipments if s.required_eta is not None)
    waiting_for_payment_cnt = sum(1 for s in active_shipments if s.current_module and "Phase 2" in s.current_module)
    waiting_for_form4_cnt = sum(1 for s in active_shipments if s.form4_no is None or s.form4_no == "")
    pending_requirements_cnt = sum(1 for s in active_shipments if s.acid_number is None or s.form46_no is None)
    high_priority_alerts_cnt = sum(1 for s in active_shipments if s.priority in ["High", "Critical"])

    return SmartTaskSummaryMetrics(
        total_tasks=len(all_tasks),
        todays_tasks=todays_tasks_cnt,
        pending_tasks=pending_tasks_cnt,
        upcoming_shipments=upcoming_shipments_cnt,
        arriving_this_week=arriving_this_week_cnt,
        eta_changes=eta_changes_cnt,
        waiting_for_payment=waiting_for_payment_cnt,
        waiting_for_form4=waiting_for_form4_cnt,
        pending_requirements=pending_requirements_cnt,
        high_priority_alerts=high_priority_alerts_cnt,
    )


def sync_all_active_shipments_tasks(db: Session) -> int:
    """
    Synchronizes tasks across all active ImportFile records:
    Generates missing system tasks for the current phase, closes previous phases,
    and checks for critical conditions.
    """
    active_files = db.query(ImportFile).filter(
        ImportFile.is_active == True,
        ImportFile.status != "Closed",
    ).all()

    processed_count = 0
    for f in active_files:
        auto_generate_system_tasks_for_file(db, f)
        processed_count += 1

    return processed_count

def get_paginated_tasks_service(
    db: Session,
    params: PageParams,
    response: Optional[Response] = None,
    task_type: Optional[str] = None,
    status: Optional[str] = None,
    priority: Optional[str] = None,
    import_file_id: Optional[int] = None,
    assigned_to: Optional[str] = None,
) -> Dict[str, Any]:
    return repo.get_paginated_tasks(
        db,
        params,
        response=response,
        task_type=task_type,
        status=status,
        priority=priority,
        import_file_id=import_file_id,
        assigned_to=assigned_to,
    )


def get_all_tasks_service(db: Session, include_inactive: bool = False, task_type: str = None, status: str = None, priority: str = None, import_file_id: int = None, search: str = None, order_by_priority: bool = False):
    return repo.get_all_tasks(db, include_inactive=include_inactive, task_type=task_type, status=status, priority=priority, import_file_id=import_file_id, search=search, order_by_priority=order_by_priority)

def get_due_and_overdue_tasks_service(db: Session, target_date_str: str = None):
    return repo.get_due_and_overdue_tasks(db, target_date_str=target_date_str)

def get_task_by_id_service(db: Session, task_id: int):
    return repo.get_task_by_id(db, task_id)

def soft_delete_task_service(db: Session, task_id: int, expected_version: Optional[int] = None):
    return repo.soft_delete_task(db, task_id, expected_version=expected_version)

def restore_task_service(db: Session, task_id: int, expected_version: Optional[int] = None):
    return repo.restore_task(db, task_id, expected_version=expected_version)

def generate_phase_tasks_service(db: Session, import_file_id: int) -> dict:
    from modules.import_files.repository import get_import_file_by_id
    import_file = get_import_file_by_id(db, import_file_id)
    if not import_file:
        raise HTTPException(status_code=404, detail="ملف الاستيراد غير موجود.")

    before_count = db.query(SmartTask).filter(
        SmartTask.import_file_id == import_file_id,
        SmartTask.task_type == "System Generated",
        SmartTask.is_active == True,
    ).count()

    auto_generate_system_tasks_for_file(db, import_file)

    after_count = db.query(SmartTask).filter(
        SmartTask.import_file_id == import_file_id,
        SmartTask.task_type == "System Generated",
        SmartTask.is_active == True,
    ).count()

    new_tasks_created = after_count - before_count
    return {
        "import_file_id": import_file_id,
        "current_phase": import_file.current_module,
        "new_tasks_created": new_tasks_created,
        "total_system_tasks": after_count,
        "message": f"تم إنشاء {new_tasks_created} مهمة جديدة تلقائياً للمرحلة {import_file.current_module}",
    }

def complete_phase_tasks_service(db: Session, import_file_id: int, completed_phase: str) -> dict:
    from modules.import_files.repository import get_import_file_by_id
    import_file = get_import_file_by_id(db, import_file_id)
    if not import_file:
        raise HTTPException(status_code=404, detail="ملف الاستيراد غير موجود.")

    auto_close_completed_phase_tasks(db, import_file_id, completed_phase)

    return {
        "import_file_id": import_file_id,
        "completed_phase": completed_phase,
        "message": f"تم إغلاق جميع مهام المرحلة {completed_phase} تلقائياً.",
    }
