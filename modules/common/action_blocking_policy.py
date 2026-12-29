"""
D25 Action Blocking Policy & Audited Manager Override Engine (PR-6B).

Rules:
- Actual operational events (ATD, ATA, container/LCL loading, physical inspection & sampling)
  are NEVER blocked by this policy.
- Governance-gated actions/decisions (START_CLEARANCE, APPROVE_PAYMENT, CLOSE_FILE) are
  enforced server-side:
    * If no blocking reasons exist -> proceed (returns None).
    * If blocking reasons exist and manager_override=False -> HTTP 409 ACTION_BLOCKED_BY_POLICY.
    * If manager_override=True:
        - Caller must be an active manager in MANAGER_OVERRIDE_ROLE_CODES with
          `smart_checklists.override` (or active admin) -> else HTTP 403.
        - override_reason must be >= 5 non-whitespace chars -> else HTTP 422.
        - Atomically creates:
            1) Completion SmartTask (task_type='System Generated', execution_kind='INTERNAL',
               evidence_required=True)
            2) ActionBlockOverride row referencing follow_up_task_id
            3) AuditLog row (action='ACTION_BLOCK_OVERRIDDEN', import_file_id=import_file_id)
"""

from __future__ import annotations

import json
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from modules.audit_logs.model import AuditLog
from modules.common.clock import cairo_today
from modules.common.system_messages import msg, render_en
from modules.import_documentation.material_exception_authority import (
    validate_manager_override_authority,
)
from modules.import_documentation.model import (
    ActionBlockOverride,
    D25_ACTION_TYPES,
    DocumentReadinessClearance,
)
from modules.import_files.model import ImportFile
from modules.smart_tasks.model import SmartTask

VALID_ACTION_TYPES = frozenset(D25_ACTION_TYPES)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _normalize_due_date(follow_up_due_date: Optional[Any]) -> str:
    if follow_up_due_date is None:
        return (cairo_today() + timedelta(days=3)).isoformat()
    if isinstance(follow_up_due_date, datetime):
        return follow_up_due_date.date().isoformat()
    if isinstance(follow_up_due_date, date):
        return follow_up_due_date.isoformat()
    raw = str(follow_up_due_date).strip()
    return raw if raw else (cairo_today() + timedelta(days=3)).isoformat()


def get_clearance_block_reasons_for_file(db: Session, import_file_id: Optional[int]) -> List[str]:
    """Return blocking reasons if the file has a BLOCKED, REVOKED, or STALE readiness clearance."""
    if not import_file_id:
        return []
    latest = (
        db.query(DocumentReadinessClearance)
        .filter(
            DocumentReadinessClearance.import_file_id == import_file_id,
            DocumentReadinessClearance.is_active == True,  # noqa: E712
        )
        .order_by(DocumentReadinessClearance.clearance_id.desc())
        .first()
    )
    if latest is None:
        return []
    if latest.status == "BLOCKED":
        return [f"Document readiness clearance {latest.clearance_code} is BLOCKED."]
    if latest.status == "REVOKED":
        reason_suffix = f" ({latest.revoked_reason})" if latest.revoked_reason else ""
        return [f"Document readiness clearance {latest.clearance_code} was REVOKED{reason_suffix}."]
    if latest.status in ("ISSUED", "EXCEPTION_ISSUED") and latest.source_version_fingerprint:
        from modules.import_documentation.readiness_clearance_service import evaluate_document_readiness
        try:
            current_fp = evaluate_document_readiness(db, import_file_id)["source_version_fingerprint"]
        except HTTPException:
            return [f"Document readiness clearance {latest.clearance_code} could not be verified."]
        if current_fp != latest.source_version_fingerprint:
            return [
                f"Document readiness clearance {latest.clearance_code} is STALE "
                "(source documents changed after approval)."
            ]
    return []


def enforce_or_override_action_block(
    db: Session,
    *,
    import_file_id: int,
    action_type: str,
    entity_type: str,
    entity_id: Optional[int],
    blocking_reasons: Sequence[str],
    actor_user: Any,
    manager_override: bool = False,
    override_reason: Optional[str] = None,
    follow_up_owner: Optional[str] = None,
    follow_up_due_date: Optional[Any] = None,
    commit: bool = False,
) -> Optional[ActionBlockOverride]:
    """Enforce a D25 policy block or atomically record an audited manager override + SmartTask."""
    norm_action = (action_type or "").strip().upper()
    if norm_action not in VALID_ACTION_TYPES:
        raise ValueError(f"Unsupported D25 action_type: {action_type!r}")

    reasons = [str(r).strip() for r in (blocking_reasons or []) if str(r).strip()]
    if not reasons:
        return None

    imp_file = (
        db.query(ImportFile)
        .filter(ImportFile.import_file_id == import_file_id, ImportFile.is_active == True)  # noqa: E712
        .first()
    )
    imp_file_code = (
        (imp_file.import_file_code or imp_file.custom_file_number)
        if imp_file is not None
        else f"IMP-{import_file_id}"
    )

    reasons_summary = "; ".join(reasons)
    if not manager_override:
        blocked_msg = msg(
            "D25_ACTION_BLOCKED_BY_POLICY",
            action_type=norm_action,
            import_file_code=imp_file_code,
            blocking_reasons=reasons_summary,
        )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": blocked_msg.code,
                "action_type": norm_action,
                "import_file_id": import_file_id,
                "blocking_reasons": reasons,
                "message": render_en(blocked_msg.code, blocked_msg.params, "note"),
            },
        )

    # Verify manager authority FIRST (non-manager always gets 403 even if reason is short).
    auth_info = validate_manager_override_authority(
        db,
        reason="AUTHORITY_PRECHECK",
        actor=actor_user,
    )
    clean_reason = (override_reason or "").strip()
    if len(clean_reason) < 5:
        reason_err = msg("D25_OVERRIDE_REASON_REQUIRED", action_type=norm_action)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": reason_err.code,
                "action_type": norm_action,
                "message": render_en(reason_err.code, reason_err.params, "note"),
            },
        )

    approver_username = auth_info["approved_by"]
    approver_role = auth_info["approved_by_role"]
    assigned_owner = (follow_up_owner or "").strip() or approver_username
    due_date_str = _normalize_due_date(follow_up_due_date)
    now = _utc_now()

    task_msg = msg(
        "D25_FOLLOW_UP_TASK",
        action_type=norm_action,
        import_file_code=imp_file_code,
        approved_by=approver_username,
        reason=clean_reason,
        blocking_reasons=reasons_summary,
    )
    task = SmartTask(
        task_code=f"TSK-D25-{uuid.uuid4().hex[:8].upper()}",
        title=render_en(task_msg.code, task_msg.params, "title"),
        description=render_en(task_msg.code, task_msg.params, "body"),
        notes=render_en(task_msg.code, task_msg.params, "note"),
        msg_code=task_msg.code,
        msg_params=task_msg.params,
        task_type="System Generated",
        execution_kind="INTERNAL",
        evidence_required=True,
        import_file_id=import_file_id,
        import_file_code=imp_file_code,
        assigned_user=assigned_owner,
        priority="High",
        reminder_type="Policy Override Follow-up",
        due_date=due_date_str,
        status="Pending",
        step_code=f"D25_{norm_action}",
        is_active=True,
        created_at=now,
        created_by=approver_username,
        updated_at=now,
        updated_by=approver_username,
    )
    db.add(task)
    db.flush()

    override = ActionBlockOverride(
        import_file_id=import_file_id,
        action_type=norm_action,
        entity_type=entity_type,
        entity_id=entity_id,
        blocking_reasons_json=json.dumps(reasons, ensure_ascii=False),
        override_reason=clean_reason,
        approved_by=approver_username,
        approved_by_role=approver_role,
        follow_up_task_id=task.task_id,
        created_at=now,
    )
    db.add(override)
    db.flush()

    audit_payload: Dict[str, Any] = {
        "override_id": override.override_id,
        "action_type": norm_action,
        "entity_type": entity_type,
        "entity_id": entity_id,
        "blocking_reasons": reasons,
        "override_reason": clean_reason,
        "approved_by": approver_username,
        "approved_by_role": approver_role,
        "follow_up_task_id": task.task_id,
        "follow_up_task_code": task.task_code,
        "follow_up_owner": assigned_owner,
        "follow_up_due_date": due_date_str,
    }
    audit_row = AuditLog(
        entity_type=entity_type,
        entity_id=entity_id if entity_id is not None else import_file_id,
        entity_code=imp_file_code,
        action="ACTION_BLOCK_OVERRIDDEN",
        changes_summary=(
            f"D25 action block overridden for {norm_action} by {approver_username} "
            f"({approver_role}). Follow-up task: {task.task_code}. Reason: {clean_reason}"
        ),
        old_values=json.dumps({"blocking_reasons": reasons}, ensure_ascii=False),
        new_values=json.dumps(audit_payload, ensure_ascii=False),
        import_file_id=import_file_id,
        performed_by=approver_username,
        performed_at=now,
    )
    db.add(audit_row)
    db.flush()

    if commit:
        db.commit()
        db.refresh(override)
    return override


def list_action_block_overrides_for_file(db: Session, import_file_id: int) -> List[Dict[str, Any]]:
    """Return recorded D25 overrides for an active import file (404 on missing file)."""
    imp_file = (
        db.query(ImportFile)
        .filter(ImportFile.import_file_id == import_file_id, ImportFile.is_active == True)  # noqa: E712
        .first()
    )
    if imp_file is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Import file not found.")

    rows = (
        db.query(ActionBlockOverride)
        .filter(ActionBlockOverride.import_file_id == import_file_id)
        .order_by(ActionBlockOverride.override_id.desc())
        .all()
    )
    task_ids = [r.follow_up_task_id for r in rows if r.follow_up_task_id]
    tasks_by_id = {}
    if task_ids:
        for t in db.query(SmartTask).filter(SmartTask.task_id.in_(task_ids)).all():
            tasks_by_id[t.task_id] = t

    results: List[Dict[str, Any]] = []
    for r in rows:
        try:
            reasons = json.loads(r.blocking_reasons_json) if r.blocking_reasons_json else []
        except ValueError:
            reasons = []
        task = tasks_by_id.get(r.follow_up_task_id)
        results.append(
            {
                "override_id": r.override_id,
                "import_file_id": r.import_file_id,
                "action_type": r.action_type,
                "entity_type": r.entity_type,
                "entity_id": r.entity_id,
                "blocking_reasons": reasons,
                "override_reason": r.override_reason,
                "approved_by": r.approved_by,
                "approved_by_role": r.approved_by_role,
                "follow_up_task_id": r.follow_up_task_id,
                "follow_up_task_code": task.task_code if task else None,
                "follow_up_task_status": task.status if task else None,
                "created_at": r.created_at,
            }
        )
    return results
