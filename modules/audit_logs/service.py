import json
import math
import re
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional
from fastapi import Response, status
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from modules.common.errors import CodedHTTPException
from modules.common.pagination import PageParams, like_term, paginate

from . import repository as reason_repo
from .model import AuditChangeReason, AuditLog
from .schemas import AuditChangeReasonCreate, AuditChangeReasonUpdate, AuditLogResponse


AUDIT_LOG_SORT_MAP = {
    "log_id": AuditLog.log_id,
    "entity_type": AuditLog.entity_type,
    "entity_id": AuditLog.entity_id,
    "entity_code": AuditLog.entity_code,
    "action": AuditLog.action,
    "performed_at": AuditLog.performed_at,
    "performed_by": AuditLog.performed_by,
    "import_file_id": AuditLog.import_file_id,
    "reason_code": AuditLog.reason_code,
}


_STRICT_DECIMAL_LITERAL_RE = re.compile(r"\A[+-]?(?:\d+(?:\.\d+)?|\.\d+)\Z")


def _as_strict_decimal(val: Any) -> Optional[Decimal]:
    """Parse finite numeric values (excluding bool) or strict decimal literals to Decimal."""
    if isinstance(val, bool) or val is None:
        return None
    if isinstance(val, Decimal):
        return val if val.is_finite() else None
    if isinstance(val, int):
        return Decimal(val)
    if isinstance(val, float):
        return Decimal(str(val)) if math.isfinite(val) else None
    if isinstance(val, str) and _STRICT_DECIMAL_LITERAL_RE.fullmatch(val):
        try:
            dec = Decimal(val)
        except InvalidOperation:
            return None
        return dec if dec.is_finite() else None
    return None


def _values_equal_for_audit(old_val: Any, new_val: Any) -> bool:
    """Compare audit values without false-positive Decimal vs float/decimal-string diffs.

    Preserves distinctions for booleans vs ints/Decimals, None vs 0, non-finite Decimals
    (including signaling NaN), real numeric deltas, and arbitrary strings (e.g. '001' vs
    '1', '10\\n' vs Decimal('10'), 'abc' vs 'def', 10 vs '10').
    """
    if isinstance(old_val, bool) != isinstance(new_val, bool):
        return False
    if (isinstance(old_val, Decimal) and not old_val.is_finite()) or (
        isinstance(new_val, Decimal) and not new_val.is_finite()
    ):
        return False
    try:
        if old_val == new_val:
            return True
    except InvalidOperation:
        return False
    if isinstance(old_val, Decimal) or isinstance(new_val, Decimal):
        old_dec = _as_strict_decimal(old_val)
        new_dec = _as_strict_decimal(new_val)
        if old_dec is not None and new_dec is not None:
            return old_dec == new_dec
    return False


class AuditLogService:
    def __init__(self, db: Session):
        self.db = db

    def _validate_reason_code(self, reason_code: Optional[str], *, require_reason: bool) -> Optional[str]:
        cleaned = (reason_code or "").strip().upper() or None
        if cleaned is None:
            if require_reason:
                raise CodedHTTPException(
                    status.HTTP_422_UNPROCESSABLE_ENTITY,
                    "AUDIT_REASON_REQUIRED",
                    "A valid active change reason is required when modifying a saved value.",
                )
            return None
        row = reason_repo.get_change_reason_by_code(self.db, cleaned, active_only=True)
        if row is None:
            raise CodedHTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                "AUDIT_REASON_INVALID",
                f"Change reason '{cleaned}' does not exist or is inactive.",
                reason_code=cleaned,
            )
        return row.reason_code

    def log_activity(
        self,
        entity_type: str,
        entity_id: int,
        action: str,
        performed_by: str,
        entity_code: Optional[str] = None,
        old_data: Optional[Dict[str, Any]] = None,
        new_data: Optional[Dict[str, Any]] = None,
        changes_summary: Optional[str] = None,
        reason_code: Optional[str] = None,
        reason_note: Optional[str] = None,
        import_file_id: Optional[int] = None,
        field_name: Optional[str] = None,
        commit: bool = True,
    ) -> AuditLog:
        normalized_reason = (reason_code or "").strip().upper() or None
        cleaned_note = (reason_note or "").strip() or None
        changes = []
        old_json = json.dumps(old_data, default=str) if old_data else None
        new_json = json.dumps(new_data, default=str) if new_data else None

        if changes_summary is None:
            if action == "CREATE":
                changes_summary = f"Created new {entity_type} record"
            elif action == "DELETE":
                changes_summary = f"Deactivated {entity_type} record"
            elif action == "RESTORE":
                changes_summary = f"Reactivated {entity_type} record"
            elif action == "UPDATE" and old_data and new_data:
                for key, new_val in new_data.items():
                    if key in old_data and not _values_equal_for_audit(old_data[key], new_val):
                        changes.append(f"{key}: '{old_data[key]}' -> '{new_val}'")
                changes_summary = "Updated fields: " + (", ".join(changes) if changes else "No field values changed")
            else:
                changes_summary = f"Performed {action} on {entity_type}"

        log_obj = AuditLog(
            entity_type=entity_type,
            entity_id=entity_id,
            entity_code=entity_code,
            action=action,
            changes_summary=changes_summary,
            old_values=old_json,
            new_values=new_json,
            reason_code=normalized_reason,
            reason_note=cleaned_note,
            import_file_id=import_file_id,
            field_name=(field_name or "").strip() or None,
            performed_by=performed_by,
        )
        self.db.add(log_obj)
        if commit:
            self.db.commit()
            self.db.refresh(log_obj)
        else:
            self.db.flush()
        return log_obj

    def log_value_change(
        self,
        *,
        entity_type: str,
        entity_id: int,
        action: str = "UPDATE",
        performed_by: str,
        entity_code: Optional[str] = None,
        field_name: Optional[str] = None,
        old_data: Optional[Dict[str, Any]] = None,
        new_data: Optional[Dict[str, Any]] = None,
        changes_summary: Optional[str] = None,
        reason_code: Optional[str] = None,
        reason_note: Optional[str] = None,
        import_file_id: Optional[int] = None,
        require_reason: bool = True,
    ) -> AuditLog:
        """Append-only value-change logger enforcing active reason codes for updates.

        Initial CREATE/insert actions never require a reason code.
        """
        is_initial_create = (action or "").strip().upper() == "CREATE"
        validated_reason = self._validate_reason_code(
            reason_code,
            require_reason=(require_reason and not is_initial_create),
        )
        return self.log_activity(
            entity_type=entity_type,
            entity_id=entity_id,
            entity_code=entity_code,
            action=action,
            performed_by=performed_by,
            old_data=old_data,
            new_data=new_data,
            changes_summary=changes_summary,
            reason_code=None if is_initial_create else validated_reason,
            reason_note=reason_note,
            import_file_id=import_file_id,
            field_name=field_name,
        )

    def get_logs_for_entity(self, entity_type: str, entity_id: int, limit: int = 200) -> List[AuditLogResponse]:
        return self.db.query(AuditLog).filter(
            AuditLog.entity_type == entity_type,
            AuditLog.entity_id == entity_id
        ).order_by(AuditLog.log_id.desc()).limit(limit).all()

    def get_all_logs(self, limit: int = 100) -> List[AuditLogResponse]:
        return self.db.query(AuditLog).order_by(AuditLog.log_id.desc()).limit(limit).all()

    def get_paginated_logs(
        self,
        params: PageParams,
        response: Optional[Response] = None,
        entity_type: Optional[str] = None,
        action: Optional[str] = None,
        performed_by: Optional[str] = None,
    ) -> Dict[str, Any]:
        query = self.db.query(AuditLog)
        if entity_type:
            query = query.filter(AuditLog.entity_type == entity_type)
        if action:
            query = query.filter(AuditLog.action == action)
        if performed_by:
            query = query.filter(AuditLog.performed_by == performed_by)

        term = like_term(params.q)
        if term:
            query = query.filter(
                or_(
                    AuditLog.entity_type.ilike(term, escape="\\"),
                    AuditLog.entity_code.ilike(term, escape="\\"),
                    AuditLog.action.ilike(term, escape="\\"),
                    AuditLog.performed_by.ilike(term, escape="\\"),
                    AuditLog.changes_summary.ilike(term, escape="\\"),
                )
            )

        return paginate(
            query,
            params,
            sort_map=AUDIT_LOG_SORT_MAP,
            default_sort=[AuditLog.log_id.desc()],
            pk=AuditLog.log_id,
            response=response,
        )

    def get_paginated_logs_for_entity(
        self,
        entity_type: str,
        entity_id: int,
        params: PageParams,
        response: Optional[Response] = None,
        action: Optional[str] = None,
    ) -> Dict[str, Any]:
        query = self.db.query(AuditLog).filter(
            AuditLog.entity_type == entity_type,
            AuditLog.entity_id == entity_id,
        )
        if action:
            query = query.filter(AuditLog.action == action)

        term = like_term(params.q)
        if term:
            query = query.filter(
                or_(
                    AuditLog.entity_code.ilike(term, escape="\\"),
                    AuditLog.action.ilike(term, escape="\\"),
                    AuditLog.performed_by.ilike(term, escape="\\"),
                    AuditLog.changes_summary.ilike(term, escape="\\"),
                )
            )

        return paginate(
            query,
            params,
            sort_map=AUDIT_LOG_SORT_MAP,
            default_sort=[AuditLog.log_id.desc()],
            pk=AuditLog.log_id,
            response=response,
        )

    # ─── Editable Audit Change Reasons (D12) ──────────────────────────────────

    def list_change_reasons(self, *, include_inactive: bool = False) -> List[AuditChangeReason]:
        return reason_repo.list_change_reasons(self.db, include_inactive=include_inactive)

    def create_change_reason(
        self, payload: AuditChangeReasonCreate, *, actor: str
    ) -> AuditChangeReason:
        if reason_repo.get_change_reason_by_code(self.db, payload.reason_code) is not None:
            raise CodedHTTPException(
                status.HTTP_409_CONFLICT,
                "AUDIT_REASON_DUPLICATE",
                f"Change reason code '{payload.reason_code}' already exists.",
                reason_code=payload.reason_code,
            )
        try:
            return reason_repo.create_change_reason(
                self.db,
                reason_code=payload.reason_code,
                label_en=payload.label_en,
                label_ar=payload.label_ar,
                sort_order=payload.sort_order,
                is_active=payload.is_active,
                actor=actor,
            )
        except IntegrityError as exc:
            if reason_repo.is_unique_violation(exc):
                raise CodedHTTPException(
                    status.HTTP_409_CONFLICT,
                    "AUDIT_REASON_DUPLICATE",
                    f"Change reason code '{payload.reason_code}' already exists.",
                    reason_code=payload.reason_code,
                ) from exc
            raise

    def update_change_reason(
        self, reason_id: int, payload: AuditChangeReasonUpdate, *, actor: str
    ) -> AuditChangeReason:
        existing = reason_repo.get_change_reason_by_id(self.db, reason_id)
        if existing is None:
            raise CodedHTTPException(
                status.HTTP_404_NOT_FOUND,
                "AUDIT_REASON_NOT_FOUND",
                f"Change reason #{reason_id} was not found.",
                reason_id=reason_id,
            )
        values = payload.model_dump(exclude_unset=True)
        expected_version = values.pop("version", None)
        if not values:
            return existing
        return reason_repo.update_change_reason(
            self.db,
            reason_id,
            values,
            expected_version=expected_version,
            actor=actor,
        )

    def soft_disable_change_reason(self, reason_id: int, *, actor: str) -> AuditChangeReason:
        existing = reason_repo.get_change_reason_by_id(self.db, reason_id)
        if existing is None:
            raise CodedHTTPException(
                status.HTTP_404_NOT_FOUND,
                "AUDIT_REASON_NOT_FOUND",
                f"Change reason #{reason_id} was not found.",
                reason_id=reason_id,
            )
        return reason_repo.soft_disable_change_reason(
            self.db,
            reason_id,
            expected_version=None,
            actor=actor,
        )
