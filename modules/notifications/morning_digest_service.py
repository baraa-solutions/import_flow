"""48-hour task reminders and idempotent manager morning digest (D22/D23)."""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from modules.common.clock import cairo_today
from modules.common.system_messages import msg, render_en
from modules.import_files.model import ImportFile
from modules.smart_tasks.model import SmartTask

from .model import MorningDigestRun, SystemNotification
from .repository import NotificationRepository
from .schemas import NotificationCreate

logger = logging.getLogger(__name__)

TASK_DUE_48H_CATEGORY = "TASK_DUE_48H_REMINDER"
MANAGER_MORNING_DIGEST_CATEGORY = "MANAGER_MORNING_DIGEST"
MORNING_DIGEST_INTERVAL_SECONDS = 3600.0  # Check hourly; idempotent per (cairo_today, target_role).


def _parse_due_datetime_utc(raw_due: Optional[str]) -> Optional[datetime]:
    """Parse a task due_date string (YYYY-MM-DD or ISO datetime) into naive UTC datetime."""
    if not raw_due:
        return None
    text_val = str(raw_due).strip()
    if not text_val:
        return None
    try:
        if len(text_val) == 10 and text_val[4] == "-" and text_val[7] == "-":
            d = date.fromisoformat(text_val)
            return datetime.combine(d, time(23, 59, 59))
        dt = datetime.fromisoformat(text_val.replace("Z", "+00:00"))
        if dt.tzinfo is not None:
            return dt.astimezone(timezone.utc).replace(tzinfo=None)
        return dt
    except ValueError:
        return None


def _active_import_file_ids(db: Session) -> set[int]:
    rows = db.query(ImportFile.import_file_id).filter(ImportFile.is_active.is_(True)).all()
    return {row[0] for row in rows}


def check_48h_task_reminders(
    db: Session,
    *,
    now: Optional[datetime] = None,
) -> List[SystemNotification]:
    """Emit one targeted 48h reminder per active task due in (now, now + 48h]."""
    now_dt = (
        now.astimezone(timezone.utc).replace(tzinfo=None)
        if isinstance(now, datetime) and now.tzinfo is not None
        else (now or datetime.now(timezone.utc).replace(tzinfo=None))
    )
    horizon_dt = now_dt + timedelta(hours=48)
    repo = NotificationRepository(db)
    emitted: List[SystemNotification] = []

    candidates = (
        db.query(SmartTask)
        .filter(
            SmartTask.is_active.is_(True),
            SmartTask.status.in_(["Pending", "In Progress"]),
            SmartTask.due_date.isnot(None),
            SmartTask.reminder_48h_sent_at.is_(None),
        )
        .all()
    )
    active_files = _active_import_file_ids(db)

    for task in candidates:
        if task.import_file_id is not None and task.import_file_id not in active_files:
            continue
        due_dt = _parse_due_datetime_utc(task.due_date)
        if due_dt is None:
            continue
        if not (now_dt < due_dt <= horizon_dt):
            continue

        try:
            sys_msg = msg(
                "NOTIF_TASK_DUE_48H_REMINDER",
                task_code=task.task_code,
                title=task.title,
                due_date=str(task.due_date)[:10],
                import_file_code=task.import_file_code or "N/A",
            )
            notif_schema = NotificationCreate(
                msg_code=sys_msg.code,
                msg_params=sys_msg.params,
                severity="WARNING",
                category=TASK_DUE_48H_CATEGORY,
                entity_type="SmartTask",
                entity_id=task.task_id,
                target_role="LOGISTICS_OPERATOR",
            )
            created = SystemNotification(
                title=notif_schema.title,
                message=notif_schema.message,
                severity=notif_schema.severity,
                category=notif_schema.category,
                entity_type=notif_schema.entity_type,
                entity_id=notif_schema.entity_id,
                target_role=notif_schema.target_role,
                msg_code=notif_schema.msg_code,
                msg_params=notif_schema.msg_params,
                is_read=False,
                created_at=now_dt,
                updated_at=now_dt,
            )
            db.add(created)
            task.reminder_48h_sent_at = now_dt
            task.updated_at = now_dt
            db.commit()
            db.refresh(created)
            emitted.append(created)
        except Exception:  # noqa: BLE001
            db.rollback()
            logger.exception("Failed emitting 48h reminder for task %s", task.task_code)

    return emitted


def _collect_overdue_tasks(db: Session, ref_date: date) -> List[Dict[str, Any]]:
    today_str = ref_date.isoformat()
    active_files = _active_import_file_ids(db)
    tasks = (
        db.query(SmartTask)
        .filter(
            SmartTask.is_active.is_(True),
            SmartTask.status.in_(["Pending", "In Progress"]),
            SmartTask.due_date.isnot(None),
        )
        .all()
    )
    overdue: List[Dict[str, Any]] = []
    for task in tasks:
        if task.import_file_id is not None and task.import_file_id not in active_files:
            continue
        due_part = str(task.due_date).strip()[:10]
        try:
            due_d = date.fromisoformat(due_part)
        except ValueError:
            continue
        if due_d < ref_date:
            overdue.append(
                {
                    "task_id": task.task_id,
                    "task_code": task.task_code,
                    "title": task.title,
                    "assigned_user": task.assigned_user or "UNASSIGNED",
                    "import_file_id": task.import_file_id,
                    "import_file_code": task.import_file_code,
                    "execution_kind": task.execution_kind or "INTERNAL",
                    "due_date": due_d.isoformat(),
                    "days_overdue": (ref_date - due_d).days,
                    "priority": task.priority,
                    "snapshot_date": today_str,
                }
            )
    overdue.sort(key=lambda t: (-t["days_overdue"], t["assigned_user"], t["task_code"]))
    return overdue


def _collect_daily_inspection_alerts(db: Session, ref_date: date) -> List[Dict[str, Any]]:
    """Collect active PR-5A D04 daily inspection alerts + open InspectionRequests needing action."""
    from modules.inspection_requests.d04_service import PSI_DAILY_CATEGORY, PSI_ETD_45D_CATEGORY
    from modules.inspection_requests.model import InspectionRequest

    active_files = _active_import_file_ids(db)
    items: List[Dict[str, Any]] = []
    seen_request_ids: set[int] = set()

    # 1. Live unread PSI notifications from PR-5A
    psi_notifs = (
        db.query(SystemNotification)
        .filter(
            SystemNotification.category.in_([PSI_DAILY_CATEGORY, PSI_ETD_45D_CATEGORY]),
            SystemNotification.is_read.is_(False),
        )
        .order_by(SystemNotification.notification_id.desc())
        .all()
    )
    req_ids_from_notifs = {
        n.entity_id for n in psi_notifs if n.entity_type == "InspectionRequest" and n.entity_id is not None
    }
    req_map: Dict[int, InspectionRequest] = {}
    if req_ids_from_notifs:
        for req in db.query(InspectionRequest).filter(InspectionRequest.request_id.in_(req_ids_from_notifs)).all():
            req_map[req.request_id] = req

    done_psi_statuses = frozenset({"cancelled", "inspection completed", "certificate issued"})
    for n in psi_notifs:
        req = req_map.get(n.entity_id) if n.entity_type == "InspectionRequest" else None
        if req is not None and (
            not req.is_active
            or req.import_file_id not in active_files
            or (req.status or "").strip().lower() in done_psi_statuses
            or req.actual_inspection_date is not None
        ):
            continue
        if req is not None and req.request_id in seen_request_ids:
            continue
        if req is not None:
            seen_request_ids.add(req.request_id)
        items.append(
            {
                "source": "NOTIFICATION",
                "category": n.category,
                "notification_id": n.notification_id,
                "request_id": req.request_id if req else n.entity_id,
                "request_code": req.request_code if req else None,
                "import_file_id": req.import_file_id if req else None,
                "import_file_code": req.import_file_code if req else None,
                "title": n.title,
                "message": n.message,
            }
        )

    # 2. Active InspectionRequests needing agreed date or actual confirmation (skipping soft-deleted files)
    open_requests = (
        db.query(InspectionRequest)
        .join(ImportFile, InspectionRequest.import_file_id == ImportFile.import_file_id)
        .filter(
            InspectionRequest.is_active.is_(True),
            InspectionRequest.status.notin_(["Cancelled", "Inspection Completed", "Certificate Issued"]),
            InspectionRequest.actual_inspection_date.is_(None),
            ImportFile.is_active.is_(True),
        )
        .all()
    )
    for req in open_requests:
        if req.request_id in seen_request_ids:
            continue
        needs_date = req.agreed_inspection_date is None
        needs_confirm = req.agreed_inspection_date is not None and ref_date >= req.agreed_inspection_date
        if not (needs_date or needs_confirm):
            continue
        seen_request_ids.add(req.request_id)
        items.append(
            {
                "source": "INSPECTION_REQUEST",
                "category": PSI_DAILY_CATEGORY,
                "notification_id": None,
                "request_id": req.request_id,
                "request_code": req.request_code,
                "import_file_id": req.import_file_id,
                "import_file_code": req.import_file_code,
                "action_needed": "SET_AGREED_DATE" if needs_date else "CONFIRM_ACTUAL_INSPECTION",
                "agreed_inspection_date": req.agreed_inspection_date.isoformat() if req.agreed_inspection_date else None,
            }
        )

    return items


def build_manager_morning_digest(
    db: Session,
    *,
    target_role: str = "MANAGER",
    digest_date: Optional[date] = None,
) -> MorningDigestRun:
    """Create at most one morning digest run and notification per ``(digest_date, target_role)``."""
    ref_date = digest_date or cairo_today()
    role_key = (target_role or "MANAGER").strip().upper()

    existing = (
        db.query(MorningDigestRun)
        .filter(
            MorningDigestRun.digest_date == ref_date,
            MorningDigestRun.target_role == role_key,
        )
        .first()
    )
    if existing is not None:
        return existing

    overdue_tasks = _collect_overdue_tasks(db, ref_date)
    daily_inspections = _collect_daily_inspection_alerts(db, ref_date)

    by_assignee: Dict[str, List[Dict[str, Any]]] = {}
    for task in overdue_tasks:
        by_assignee.setdefault(task["assigned_user"], []).append(task)

    payload = {
        "digest_date": ref_date.isoformat(),
        "target_role": role_key,
        "overdue_tasks_count": len(overdue_tasks),
        "daily_inspections_count": len(daily_inspections),
        "overdue_tasks_by_assignee": by_assignee,
        "daily_inspections": daily_inspections,
    }

    now_dt = datetime.now(timezone.utc).replace(tzinfo=None)
    sys_msg = msg(
        "NOTIF_MANAGER_MORNING_DIGEST",
        digest_date=ref_date.isoformat(),
        overdue_tasks_count=len(overdue_tasks),
        daily_inspections_count=len(daily_inspections),
    )
    notif_schema = NotificationCreate(
        msg_code=sys_msg.code,
        msg_params=sys_msg.params,
        severity="WARNING" if (overdue_tasks or daily_inspections) else "INFO",
        category=MANAGER_MORNING_DIGEST_CATEGORY,
        entity_type="MorningDigestRun",
        entity_id=None,
        target_role=role_key,
    )

    try:
        notif = SystemNotification(
            title=notif_schema.title,
            message=notif_schema.message,
            severity=notif_schema.severity,
            category=notif_schema.category,
            entity_type=notif_schema.entity_type,
            entity_id=None,
            target_role=notif_schema.target_role,
            msg_code=notif_schema.msg_code,
            msg_params=notif_schema.msg_params,
            is_read=False,
            created_at=now_dt,
            updated_at=now_dt,
        )
        db.add(notif)
        db.flush()

        digest_run = MorningDigestRun(
            digest_date=ref_date,
            target_role=role_key,
            overdue_tasks_count=len(overdue_tasks),
            daily_inspections_count=len(daily_inspections),
            payload_json=json.dumps(payload, default=str),
            notification_id=notif.notification_id,
            created_at=now_dt,
        )
        db.add(digest_run)
        db.flush()

        notif.entity_id = digest_run.digest_id
        db.commit()
        db.refresh(digest_run)
        return digest_run
    except IntegrityError:
        db.rollback()
        existing_after = (
            db.query(MorningDigestRun)
            .filter(
                MorningDigestRun.digest_date == ref_date,
                MorningDigestRun.target_role == role_key,
            )
            .first()
        )
        if existing_after is not None:
            return existing_after
        raise


def serialize_digest_run(run: MorningDigestRun) -> Dict[str, Any]:
    parsed_payload: Dict[str, Any] = {}
    if run.payload_json:
        try:
            parsed_payload = json.loads(run.payload_json)
        except Exception:  # noqa: BLE001
            parsed_payload = {}
    return {
        "digest_id": run.digest_id,
        "digest_date": run.digest_date.isoformat() if run.digest_date else None,
        "target_role": run.target_role,
        "overdue_tasks_count": run.overdue_tasks_count,
        "daily_inspections_count": run.daily_inspections_count,
        "notification_id": run.notification_id,
        "created_at": run.created_at.isoformat() if run.created_at else None,
        "payload": parsed_payload,
    }


async def morning_digest_scheduler_loop(
    stop_event: asyncio.Event,
    interval_seconds: float = MORNING_DIGEST_INTERVAL_SECONDS,
) -> None:
    """Optional background loop for 48h task reminders and daily manager morning digest."""
    from database.database import SessionLocal

    while not stop_event.is_set():
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval_seconds)
            break
        except asyncio.TimeoutError:
            pass

        if stop_event.is_set():
            break

        def _run_once() -> None:
            db = SessionLocal()
            try:
                check_48h_task_reminders(db)
                build_manager_morning_digest(db, target_role="MANAGER")
            finally:
                db.close()

        try:
            await asyncio.to_thread(_run_once)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Morning digest scheduler run failed: %s", exc)
