"""
Centralized Material Exception Authority Helper (FIX-W2.3-b).

Enforces the approved governance rule across CargoX, COO, EUR.1, Inspection (ILAC/COC),
Invoice-vs-B/L sessions, and Draft B/L approvals:
- Requires BOTH a manager/admin role in `{"ADMIN", "MANAGER", "GENERAL_MANAGER", "OPERATIONS_MANAGER"}`
  (or `is_admin_user`) AND permission `"smart_checklists.override"`.
- Holding `"import_documentation.approve"` alone (e.g., CUSTOMS_OFFICER) or holding a
  non-manager role (e.g., LOGISTICS_OPERATOR) returns HTTP 403.
- Requires non-empty justification `reason` with length >= 5 characters (HTTP 400 otherwise).
- Records `AuditLog` (`action="MATERIAL_EXCEPTION_APPROVED"`) capturing affected fields,
  approver identity & role, reason, and whether the approver is the last editor
  (`same_as_last_editor`, logged for audit trail without blocking).
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Sequence

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

MANAGER_OVERRIDE_ROLE_CODES = frozenset({"ADMIN", "MANAGER", "GENERAL_MANAGER", "OPERATIONS_MANAGER"})
_SYSTEM_USERNAMES = frozenset({"", "SYSTEM", "SYSTEM_ACTOR"})


def resolve_exception_actor(
    db: Session,
    *,
    actor: Optional[Any] = None,
    user: Optional[str] = None,
) -> Optional[Any]:
    """Resolve active User ORM object from explicit `actor` or DB lookup by `user`."""
    if actor is not None:
        return actor
    clean_user = (user or "").strip()
    if not clean_user or clean_user.upper() in _SYSTEM_USERNAMES:
        return None
    from modules.users.model import User

    return (
        db.query(User)
        .filter(User.username == clean_user, User.is_active == True)  # noqa: E712
        .first()
    )


def validate_manager_override_authority(
    db: Session,
    *,
    reason: Optional[str],
    actor: Optional[Any] = None,
    user: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Validate that the caller holds a manager/admin role AND `smart_checklists.override`
    (or is an active admin) and provided a justification >= 5 chars.
    Returns normalized authority descriptor without mutating DB.
    """
    from modules.auth.permissions import (
        effective_role_code,
        has_user_permission,
        is_admin_user,
    )

    resolved_actor = resolve_exception_actor(db, actor=actor, user=user)
    if resolved_actor is None or not getattr(resolved_actor, "is_active", True):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "غير مصرح باعتماد استثناء الفروق الجوهرية: يتطلب دوراً إدارياً "
                "(ADMIN / MANAGER / GENERAL_MANAGER / OPERATIONS_MANAGER) مع صلاحية التجاوز (smart_checklists.override)."
            ),
        )

    role_code = (effective_role_code(resolved_actor) or "").strip().upper()
    authorized = bool(
        is_admin_user(resolved_actor)
        or (
            role_code in MANAGER_OVERRIDE_ROLE_CODES
            and has_user_permission(db, resolved_actor, "smart_checklists.override")
        )
    )
    if not authorized:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "غير مصرح باعتماد استثناء الفروق الجوهرية: يتطلب دوراً إدارياً "
                "(ADMIN / MANAGER / GENERAL_MANAGER / OPERATIONS_MANAGER) مع صلاحية التجاوز (smart_checklists.override)."
            ),
        )

    clean_reason = (reason or "").strip()
    if len(clean_reason) < 5:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="يجب إدخال مبرر واضح للاستثناء الإداري (5 أحرف على الأقل).",
        )

    approver_username = (getattr(resolved_actor, "username", None) or user or "UNKNOWN").strip()
    return {
        "approved_by": approver_username,
        "approved_by_role": role_code or "ADMIN",
        "reason": clean_reason,
    }


def log_material_exception_audit(
    db: Session,
    *,
    entity_type: str,
    entity_id: int,
    entity_code: Optional[str],
    authority_info: Dict[str, Any],
    affected_fields: Sequence[str],
    blocking_reasons: Optional[Sequence[str]] = None,
    notes: Optional[str] = None,
    old_status: Optional[str] = None,
    last_edited_by: Optional[str] = None,
    extra_new_data: Optional[Dict[str, Any]] = None,
    commit: bool = True,
) -> Dict[str, Any]:
    """Write canonical `MATERIAL_EXCEPTION_APPROVED` row in `AuditLog`."""
    from modules.audit_logs.service import AuditLogService

    approved_by = authority_info["approved_by"]
    approved_at_iso = datetime.now(timezone.utc).isoformat()
    unique_fields = list(dict.fromkeys(str(f) for f in affected_fields if f))
    clean_editor = (last_edited_by or "").strip() or None
    same_as_last_editor = bool(
        clean_editor and clean_editor.lower() == approved_by.strip().lower()
    )

    meta: Dict[str, Any] = {
        "manager_override": True,
        "approved_by": approved_by,
        "approved_by_role": authority_info["approved_by_role"],
        "approved_at": approved_at_iso,
        "reason": authority_info["reason"],
        "notes": (notes or "").strip() or None,
        "affected_fields": unique_fields,
        "blocking_reasons": list(blocking_reasons or []),
        "last_edited_by": clean_editor,
        "same_as_last_editor": same_as_last_editor,
    }
    if extra_new_data:
        meta.update(extra_new_data)

    AuditLogService(db).log_activity(
        entity_type=entity_type,
        entity_id=entity_id,
        entity_code=entity_code,
        action="MATERIAL_EXCEPTION_APPROVED",
        performed_by=approved_by,
        old_data={"status": old_status, "affected_fields": unique_fields},
        new_data=meta,
        changes_summary=(
            f"Material discrepancy exception approved by {approved_by} "
            f"({authority_info['approved_by_role']}) on {approved_at_iso[:10]}: "
            f"{authority_info['reason']} | Fields: {', '.join(unique_fields) or 'N/A'} | "
            f"same_as_last_editor={same_as_last_editor}"
        ),
        commit=commit,
    )
    return meta


def validate_and_log_material_exception(
    db: Session,
    *,
    entity_type: str,
    entity_id: int,
    entity_code: Optional[str],
    reason: Optional[str],
    affected_fields: Sequence[str],
    actor: Optional[Any] = None,
    user: Optional[str] = None,
    blocking_reasons: Optional[Sequence[str]] = None,
    notes: Optional[str] = None,
    old_status: Optional[str] = None,
    last_edited_by: Optional[str] = None,
    extra_new_data: Optional[Dict[str, Any]] = None,
    commit: bool = True,
) -> Dict[str, Any]:
    """Validate manager override authority + reason, then immediately log to `AuditLog`."""
    auth_info = validate_manager_override_authority(
        db,
        reason=reason,
        actor=actor,
        user=user,
    )
    return log_material_exception_audit(
        db,
        entity_type=entity_type,
        entity_id=entity_id,
        entity_code=entity_code,
        authority_info=auth_info,
        affected_fields=affected_fields,
        blocking_reasons=blocking_reasons,
        notes=notes,
        old_status=old_status,
        last_edited_by=last_edited_by,
        extra_new_data=extra_new_data,
        commit=commit,
    )


def ensure_exception_for_material_discrepancies(
    db: Session,
    *,
    manager_override: bool,
    override_reason: Optional[str],
    affected_fields: Sequence[str],
    blocking_reasons: Sequence[str],
    actor: Optional[Any] = None,
    user: Optional[str] = None,
    block_detail: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Fail-closed gate used before persisting an approval/certification when material
    discrepancies exist:
    - If `manager_override` is False (even when `override_reason` is filled!) -> HTTP 400.
    - If `manager_override` is True -> validates role + `smart_checklists.override` + reason >= 5
      (HTTP 403 for unauthorized users, HTTP 400 for short reason) and returns `authority_info`
      ready for `log_material_exception_audit(...)` once the session row is saved/committed.
    """
    if not manager_override:
        fields_txt = ", ".join(dict.fromkeys(str(f) for f in affected_fields if f))
        suffix = f" ({fields_txt})" if fields_txt else ""
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=block_detail
            or (
                f"تم حظر الاعتماد بسبب وجود فروق أو نقص في حقول جوهرية{suffix}. "
                "كتابة override_reason بصلاحية التحميل فقط لم تعد كافية؛ يلزم اعتماد استثناء إداري صريح "
                "(manager_override=True) من مدير مخول بصلاحية smart_checklists.override."
            ),
        )
    return validate_manager_override_authority(
        db,
        reason=override_reason,
        actor=actor,
        user=user,
    )


def extract_affected_fields_from_matrix(matrix: Optional[Sequence[Dict[str, Any]]]) -> list[str]:
    """Collect field keys from any comparison matrix row that is non-MATCH or WARNING/BLOCKING."""
    affected: list[str] = []
    for row in matrix or []:
        if not isinstance(row, dict):
            continue
        status_val = str(row.get("status") or row.get("match_status") or "").upper()
        sev = str(row.get("severity") or "").upper()
        if (
            status_val in ("DIFFERENT", "MISSING", "CRITICAL_MISMATCH", "MISMATCH_CRITICAL", "MISMATCH_MINOR", "MISMATCH_WARNING", "EXTRACTION_FAILED", "MISMATCH", "WARNING")
            or "MISSING" in status_val
            or "MISMATCH" in status_val
            or sev in ("BLOCKING", "WARNING")
        ):
            key = row.get("field_key") or row.get("item_code") or row.get("field")
            if key:
                affected.append(str(key))
    return list(dict.fromkeys(affected))


def is_audit_log_same_editor_recorded(meta_json: Optional[str]) -> Optional[bool]:
    """Utility to parse `same_as_last_editor` from `AuditLog.new_values` if JSON."""
    if not meta_json:
        return None
    try:
        parsed = json.loads(meta_json)
        return parsed.get("same_as_last_editor") if isinstance(parsed, dict) else None
    except Exception:
        return None
