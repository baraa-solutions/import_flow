"""Form 4 Classification, 13 Exemptions Governance, FOC Warning & Clearance Gate (Batch 3 / PR-3A / D16).

Rules:
- Reuses existing RBAC permissions (``bank_form4.view``, ``bank_form4.manage``) and
  ``validate_manager_override_authority`` (``MANAGER_OVERRIDE_ROLE_CODES`` + ``smart_checklists.override``).
  No new RBAC permission codes are added.
- Strict Segregation of Duties (NO admin bypass): the approver cannot match ``created_by`` or
  ``attachment_uploaded_by`` (casefolded). The DB CHECK also enforces
  ``approved_by IS NULL OR approved_by <> created_by``.
- Bounded attachment upload under ``uploads/form4_exemptions/{exemption_id}`` using
  sanitized filenames (120-char cap), strict path containment, and retention of prior files on disk.
- Clearance & Declaration-46 gate enforces classification ONLY when
  ``import_files.form4_classification_enforced`` is True so legacy rows stay unblocked.
"""

from __future__ import annotations

import calendar
import logging
import os
import re
import uuid
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, FrozenSet, List, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from modules.audit_logs.model import AuditLog
from modules.audit_logs.service import AuditLogService
from modules.bank_form4.model import (
    BankForm4Record,
    Form4ExemptionRule,
    ImportFileForm4Exemption,
)
from modules.bank_form4.schemas import (
    Form4ClassificationRequest,
    Form4ExemptionApproveRequest,
    Form4ExemptionRejectRequest,
    Form4ExemptionRevokeRequest,
    Form4ExemptionRuleCreate,
    Form4ExemptionRuleUpdate,
)
from modules.common import system_messages as sm
from modules.common.clock import cairo_date, cairo_today
from modules.common.concurrency import begin_write_tx, cas_update
from modules.common.safe_paths import resolve_inside, resolve_safe_path, sanitize_filename
from modules.common.sequence_generator import next_yearly_code
from modules.common.validators import not_found
from modules.import_documentation.material_exception_authority import (
    validate_manager_override_authority,
)
from modules.import_files.model import ImportFile
from modules.notifications.model import SystemNotification
from utils.db_safety import app_base_dir

logger = logging.getLogger(__name__)

CLASSIFICATION_SUBJECT = "SUBJECT"
CLASSIFICATION_EXEMPT = "EXEMPT"
CLASSIFICATION_EXCEPTED = "EXCEPTED"
VALID_CLASSIFICATIONS: FrozenSet[str] = frozenset(
    {CLASSIFICATION_SUBJECT, CLASSIFICATION_EXEMPT, CLASSIFICATION_EXCEPTED}
)

EXEMPTION_PENDING = "PENDING"
EXEMPTION_APPROVED = "APPROVED"
EXEMPTION_REJECTED = "REJECTED"
EXEMPTION_REVOKED = "REVOKED"

VERIFICATION_TEMPORARY = "TEMPORARY"
VERIFICATION_CONFIRMED = "CONFIRMED"
VALID_VERIFICATION_STATUSES: FrozenSet[str] = frozenset(
    {VERIFICATION_TEMPORARY, VERIFICATION_CONFIRMED}
)

RULE_UNDER_2000 = "UNDER_2000_USD_NON_SPLIT"
RULE_PRIVATE_USE = "PRIVATE_USE_25K_6M"
RULE_DAMAGED_REPLACEMENT = "DAMAGED_REPLACEMENT"

FORM4_EXEMPTION_EXTENSIONS: FrozenSet[str] = frozenset({".pdf", ".png", ".jpg", ".jpeg"})

FOC_CUSTOMS_VALUE_PHRASE = "free of charge value for customs purposes only"
FOC_NOTIFICATION_CODE = "FORM4_FOC_WARNING"
FOC_NOTIFICATION_CATEGORY = "FORM4_FOC"

_L_RULE = "قاعدة إعفاء نموذج 4"
_L_EXEMPTION = "طلب إعفاء نموذج 4"
_L_IMPORT_FILE = "ملف الشحنة"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _upload_root() -> Path:
    return app_base_dir() / "uploads" / "form4_exemptions"


_GATE_MESSAGES_AR: Dict[str, str] = {
    "FORM4_D16_CLASSIFICATION_REQUIRED": "يجب تصنيف ملف الاستيراد {import_file_code} في نموذج 4 (SUBJECT أو EXEMPT أو EXCEPTED) قبل التخليص الجمركي أو قيد 46.",
    "FORM4_D16_FORM4_REQUIRED": "ملف الاستيراد {import_file_code} مصنف خاضعاً (SUBJECT) ويتطلب رقم نموذج 4 صادراً قبل التخليص الجمركي أو قيد 46.",
    "FORM4_D16_EXEMPTION_APPROVAL_REQUIRED": "ملف الاستيراد {import_file_code} مصنف ({classification}) ويتطلب موافقة مدير معتمدة على الإعفاء قبل التخليص الجمركي أو قيد 46.",
    "FORM4_D16_CLASSIFICATION_INVALID": "تصنيف نموذج 4 غير صالح. القيم المسموحة: SUBJECT أو EXEMPT أو EXCEPTED.",
}


def _d16_error(status_code: int, code: str, *, custom_message: Optional[str] = None, **params: Any) -> HTTPException:
    rendered_en = custom_message or sm.render_en(code, params, "note")
    ar_template = _GATE_MESSAGES_AR.get(code)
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


def _subtract_months(ref: date, months: int) -> date:
    total_months = (ref.year * 12 + (ref.month - 1)) - max(0, int(months))
    target_year = total_months // 12
    target_month = (total_months % 12) + 1
    last_day = calendar.monthrange(target_year, target_month)[1]
    return date(target_year, target_month, min(ref.day, last_day))


def _normalize_text(value: Optional[str]) -> str:
    if not value:
        return ""
    cleaned = re.sub(r"[^a-z0-9\u0600-\u06ff]+", " ", str(value).casefold())
    return re.sub(r"\s+", " ", cleaned).strip()


def _resolve_actor_username(actor: Optional[Any], username: Optional[str] = None) -> str:
    if actor is not None:
        raw = getattr(actor, "username", None)
        if isinstance(raw, str) and raw.strip():
            return raw.strip()
    if isinstance(username, str) and username.strip():
        return username.strip()
    return "system"


def _file_code(imp_file: ImportFile) -> str:
    return imp_file.import_file_code or imp_file.custom_file_number or f"IMP-{imp_file.import_file_id}"


def _rule_snapshot(rule: Form4ExemptionRule) -> Dict[str, Any]:
    return {
        "rule_id": rule.rule_id,
        "rule_code": rule.rule_code,
        "name_ar": rule.name_ar,
        "name_en": rule.name_en,
        "max_amount_usd": rule.max_amount_usd,
        "window_months": rule.window_months,
        "requires_original_shipment_link": bool(rule.requires_original_shipment_link),
        "requires_doc_attachment": bool(rule.requires_doc_attachment),
        "requires_manager_approval": bool(rule.requires_manager_approval),
        "non_split_check": bool(rule.non_split_check),
        "source_reference": rule.source_reference,
        "effective_date": rule.effective_date.isoformat() if rule.effective_date else None,
        "verification_status": rule.verification_status,
        "document_required_label": rule.document_required_label,
        "is_active": bool(rule.is_active),
        "version": rule.version,
        "updated_by": rule.updated_by,
    }


def _exemption_snapshot(row: ImportFileForm4Exemption) -> Dict[str, Any]:
    return {
        "exemption_id": row.exemption_id,
        "exemption_code": row.exemption_code,
        "import_file_id": row.import_file_id,
        "classification": row.classification,
        "rule_code": row.rule_code,
        "original_import_file_id": row.original_import_file_id,
        "amount_usd_snapshot": row.amount_usd_snapshot,
        "rolling_window_usd_snapshot": row.rolling_window_usd_snapshot,
        "reason": row.reason,
        "attachment_path": row.attachment_path,
        "attachment_uploaded_by": row.attachment_uploaded_by,
        "status": row.status,
        "approved_by": row.approved_by,
        "approved_role": row.approved_role,
        "approved_at": row.approved_at.isoformat() if row.approved_at else None,
        "rejection_reason": row.rejection_reason,
        "is_active": bool(row.is_active),
        "version": row.version,
        "created_by": row.created_by,
        "updated_by": row.updated_by,
    }


def _audit(
    db: Session,
    *,
    entity_type: str,
    entity_id: int,
    entity_code: str,
    action: str,
    performed_by: str,
    old_data: Optional[Dict[str, Any]] = None,
    new_data: Optional[Dict[str, Any]] = None,
    summary: Optional[str] = None,
) -> None:
    AuditLogService(db).log_activity(
        entity_type=entity_type,
        entity_id=entity_id,
        entity_code=entity_code,
        action=action,
        performed_by=performed_by,
        old_data=old_data,
        new_data=new_data,
        changes_summary=summary,
    )


def _get_import_file(db: Session, import_file_id: int) -> ImportFile:
    imp_file = (
        db.query(ImportFile)
        .filter(ImportFile.import_file_id == import_file_id, ImportFile.is_active.is_(True))
        .first()
    )
    if imp_file is None:
        raise not_found(_L_IMPORT_FILE, import_file_id)
    return imp_file


def _get_rule_by_code(db: Session, rule_code: str, *, active_only: bool = True) -> Optional[Form4ExemptionRule]:
    q = db.query(Form4ExemptionRule).filter(Form4ExemptionRule.rule_code == rule_code.strip().upper())
    if active_only:
        q = q.filter(Form4ExemptionRule.is_active.is_(True))
    return q.first()


def _get_rule_by_id(db: Session, rule_id: int) -> Form4ExemptionRule:
    row = db.query(Form4ExemptionRule).filter(Form4ExemptionRule.rule_id == rule_id).first()
    if row is None:
        raise _d16_error(status.HTTP_404_NOT_FOUND, "FORM4_D16_RULE_NOT_FOUND")
    return row


def _get_exemption(db: Session, exemption_id: int) -> ImportFileForm4Exemption:
    row = (
        db.query(ImportFileForm4Exemption)
        .filter(
            ImportFileForm4Exemption.exemption_id == exemption_id,
            ImportFileForm4Exemption.is_active.is_(True),
        )
        .first()
    )
    if row is None:
        raise not_found(_L_EXEMPTION, exemption_id)
    return row


def _raise_exemption_locked(row: ImportFileForm4Exemption) -> None:
    if not row.is_active:
        raise not_found(_L_EXEMPTION, row.exemption_id)
    raise _d16_error(
        status.HTTP_409_CONFLICT,
        "FORM4_D16_EXEMPTION_LOCKED",
        exemption_code=row.exemption_code,
        status=row.status,
    )


def _validate_doc_on_disk(row: ImportFileForm4Exemption) -> str:
    raw = (row.attachment_path or "").strip()
    if not raw:
        raise _d16_error(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "FORM4_D16_ATTACHMENT_REQUIRED",
            exemption_code=row.exemption_code,
        )
    root = _upload_root()
    ex_dir = (root / str(row.exemption_id)).resolve()
    try:
        resolved = resolve_inside(root, raw)
    except ValueError as exc:
        raise _d16_error(status.HTTP_422_UNPROCESSABLE_ENTITY, "FORM4_D16_ATTACHMENT_INVALID") from exc
    if not resolved.is_relative_to(ex_dir):
        raise _d16_error(status.HTTP_422_UNPROCESSABLE_ENTITY, "FORM4_D16_ATTACHMENT_INVALID")
    if resolved.suffix.lower() not in FORM4_EXEMPTION_EXTENSIONS:
        raise _d16_error(status.HTTP_422_UNPROCESSABLE_ENTITY, "FORM4_D16_ATTACHMENT_INVALID")
    if not resolved.is_file():
        raise _d16_error(status.HTTP_422_UNPROCESSABLE_ENTITY, "FORM4_D16_ATTACHMENT_INVALID")
    return resolved.relative_to(root.resolve()).as_posix()


def _convert_to_usd(db: Session, amount: float, currency_code: Optional[str]) -> float:
    """Convert ``amount`` from ``currency_code`` to USD using the latest commercial DB exchange rates.

    Fails closed with HTTP 422 when a non-USD currency has no usable exchange rate to USD.
    """
    value = float(amount)
    if value == 0.0:
        return 0.0
    ccy = (currency_code or "").strip().upper()
    if not ccy:
        raise _d16_error(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "FORM4_D16_AMOUNT_REQUIRED",
            custom_message="Currency code is required to convert shipment amount to USD.",
        )
    if ccy == "USD":
        return round(value, 2)

    from modules.financial_approval.payment_request_service import _commercial_rate_to_egp

    src_rate_egp = _commercial_rate_to_egp(db, ccy)
    usd_rate_egp = _commercial_rate_to_egp(db, "USD")
    if src_rate_egp is None or src_rate_egp <= 0 or usd_rate_egp is None or usd_rate_egp <= 0:
        raise _d16_error(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "FORM4_D16_AMOUNT_REQUIRED",
            custom_message=f"Missing commercial exchange rate to convert {ccy} amount to USD.",
        )
    return round(value * float(src_rate_egp) / float(usd_rate_egp), 2)


def _resolve_shipment_amount_usd(
    db: Session,
    imp_file: ImportFile,
    fallback_amount_usd: Optional[float] = None,
) -> Optional[float]:
    """Resolve authoritative shipment USD total (SupplierInvoice -> ImportFile.estimated_cost -> fallback).

    Authoritative records ALWAYS take precedence over client/snapshot fallback values.
    Mixed currencies are converted to USD via DB commercial ExchangeRate; missing rates fail closed.
    """
    from modules.supplier_invoices.model import SupplierInvoice

    invoices = (
        db.query(SupplierInvoice)
        .filter(
            SupplierInvoice.import_file_id == imp_file.import_file_id,
            SupplierInvoice.is_active.is_(True),
            SupplierInvoice.approval_status.notin_(("SUPERSEDED", "CANCELLED")),
        )
        .all()
    )
    final_invoices = [inv for inv in invoices if inv.invoice_role in ("FINAL", "COMMERCIAL")]
    if final_invoices:
        total = 0.0
        for inv in final_invoices:
            total += _convert_to_usd(db, float(inv.computed_total_fx or 0.0), inv.currency_code)
        return round(total, 2)

    proforma_invoices = [inv for inv in invoices if inv.invoice_role == "PROFORMA"]
    if proforma_invoices:
        total = 0.0
        for inv in proforma_invoices:
            total += _convert_to_usd(db, float(inv.computed_total_fx or 0.0), inv.currency_code)
        return round(total, 2)

    if imp_file.estimated_cost is not None and float(imp_file.estimated_cost) > 0.0:
        return _convert_to_usd(db, float(imp_file.estimated_cost), imp_file.estimated_cost_currency)

    if fallback_amount_usd is not None:
        return round(float(fallback_amount_usd), 2)

    return None


def _collect_split_group_files(db: Session, seed_file: ImportFile) -> List[ImportFile]:
    """Cycle-safe BFS returning the full connected component of active files linked via parent_import_file_id."""
    visited_ids: set[int] = set()
    queue: List[int] = [int(seed_file.import_file_id)]
    result: List[ImportFile] = []

    while queue:
        current_id = queue.pop(0)
        if current_id in visited_ids:
            continue
        visited_ids.add(current_id)

        node = (
            db.query(ImportFile)
            .filter(ImportFile.import_file_id == current_id, ImportFile.is_active.is_(True))
            .first()
        )
        if node is None:
            continue
        result.append(node)

        if node.parent_import_file_id and int(node.parent_import_file_id) not in visited_ids:
            queue.append(int(node.parent_import_file_id))

        children = (
            db.query(ImportFile.import_file_id)
            .filter(
                ImportFile.parent_import_file_id == current_id,
                ImportFile.is_active.is_(True),
            )
            .all()
        )
        for (child_id,) in children:
            if child_id is not None and int(child_id) not in visited_ids:
                queue.append(int(child_id))

    return result


def _evaluate_exemption_rule_constraints(
    db: Session,
    *,
    imp_file: ImportFile,
    rule: Form4ExemptionRule,
    amount_usd: Optional[float],
    original_import_file_id: Optional[int],
    exclude_exemption_id: Optional[int] = None,
) -> Dict[str, Optional[float]]:
    resolved_amount = _resolve_shipment_amount_usd(db, imp_file, amount_usd)
    rolling_snapshot: Optional[float] = None

    if rule.requires_original_shipment_link:
        if not original_import_file_id or original_import_file_id == imp_file.import_file_id:
            raise _d16_error(status.HTTP_422_UNPROCESSABLE_ENTITY, "FORM4_D16_ORIGINAL_SHIPMENT_REQUIRED")
        orig = (
            db.query(ImportFile)
            .filter(
                ImportFile.import_file_id == original_import_file_id,
                ImportFile.is_active.is_(True),
            )
            .first()
        )
        if orig is None:
            raise _d16_error(status.HTTP_422_UNPROCESSABLE_ENTITY, "FORM4_D16_ORIGINAL_SHIPMENT_REQUIRED")

    if rule.rule_code == RULE_UNDER_2000 or (rule.non_split_check and rule.max_amount_usd is not None):
        limit = float(rule.max_amount_usd if rule.max_amount_usd is not None else 2000.0)
        if resolved_amount is None:
            raise _d16_error(status.HTTP_422_UNPROCESSABLE_ENTITY, "FORM4_D16_AMOUNT_REQUIRED")
        if resolved_amount > limit:
            raise _d16_error(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                "FORM4_D16_UNDER_2000_EXCEEDED",
                amount=round(resolved_amount, 2),
                limit=round(limit, 2),
            )
        if rule.non_split_check:
            group_files = _collect_split_group_files(db, imp_file)
            if len(group_files) > 1:
                combined = 0.0
                for gf in group_files:
                    if gf.import_file_id == imp_file.import_file_id:
                        combined += resolved_amount
                    else:
                        sib_amt = _resolve_shipment_amount_usd(db, gf, None)
                        if sib_amt is None:
                            latest_ex = (
                                db.query(ImportFileForm4Exemption)
                                .filter(
                                    ImportFileForm4Exemption.import_file_id == gf.import_file_id,
                                    ImportFileForm4Exemption.is_active.is_(True),
                                    ImportFileForm4Exemption.status.in_((EXEMPTION_PENDING, EXEMPTION_APPROVED)),
                                    ImportFileForm4Exemption.amount_usd_snapshot.isnot(None),
                                )
                                .order_by(ImportFileForm4Exemption.exemption_id.desc())
                                .first()
                            )
                            sib_amt = float(latest_ex.amount_usd_snapshot) if latest_ex else 0.0
                        combined += sib_amt
                combined = round(combined, 2)
                if combined > limit:
                    raise _d16_error(
                        status.HTTP_422_UNPROCESSABLE_ENTITY,
                        "FORM4_D16_SPLIT_LIMIT_EXCEEDED",
                        combined_amount=combined,
                        limit=round(limit, 2),
                    )

    if rule.rule_code == RULE_PRIVATE_USE or (rule.window_months and rule.max_amount_usd is not None):
        limit = float(rule.max_amount_usd if rule.max_amount_usd is not None else 25000.0)
        window_months = int(rule.window_months or 6)
        if not imp_file.company_id:
            raise _d16_error(status.HTTP_422_UNPROCESSABLE_ENTITY, "FORM4_D16_COMPANY_REQUIRED")
        if resolved_amount is None:
            raise _d16_error(status.HTTP_422_UNPROCESSABLE_ENTITY, "FORM4_D16_AMOUNT_REQUIRED")

        window_start = _subtract_months(cairo_today(), window_months)
        q = (
            db.query(ImportFileForm4Exemption)
            .join(ImportFile, ImportFile.import_file_id == ImportFileForm4Exemption.import_file_id)
            .filter(
                ImportFile.company_id == imp_file.company_id,
                ImportFileForm4Exemption.rule_code == rule.rule_code,
                ImportFileForm4Exemption.status == EXEMPTION_APPROVED,
                ImportFileForm4Exemption.is_active.is_(True),
            )
        )
        if exclude_exemption_id is not None:
            q = q.filter(ImportFileForm4Exemption.exemption_id != exclude_exemption_id)
        q = q.filter(ImportFileForm4Exemption.import_file_id != imp_file.import_file_id)

        prior_total = 0.0
        for prev in q.all():
            eff_day = cairo_date(prev.approved_at) or cairo_date(prev.created_at)
            if eff_day is not None and eff_day >= window_start:
                prior_total += float(prev.amount_usd_snapshot or 0.0)

        rolling_snapshot = round(prior_total + resolved_amount, 2)
        if rolling_snapshot > limit:
            raise _d16_error(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                "FORM4_D16_PRIVATE_USE_CAP_EXCEEDED",
                rolling_total=rolling_snapshot,
                limit=round(limit, 2),
                window_months=window_months,
            )

    return {
        "amount_usd_snapshot": resolved_amount,
        "rolling_window_usd_snapshot": rolling_snapshot,
    }


# ── Exemption Rules CRUD ─────────────────────────────────────────────────────

def list_exemption_rules_service(
    db: Session,
    *,
    include_inactive: bool = False,
) -> Dict[str, Any]:
    q = db.query(Form4ExemptionRule)
    if not include_inactive:
        q = q.filter(Form4ExemptionRule.is_active.is_(True))
    items = q.order_by(Form4ExemptionRule.rule_id.asc()).all()
    return {"total": len(items), "items": items}


def create_exemption_rule_service(
    db: Session,
    payload: Form4ExemptionRuleCreate,
    *,
    actor: Optional[Any] = None,
    current_user: Optional[str] = None,
) -> Form4ExemptionRule:
    authority = validate_manager_override_authority(
        db,
        reason=payload.reason or "Form 4 exemption rule governance creation",
        actor=actor,
        user=current_user,
    )
    resolved_actor = authority["approved_by"]
    code = payload.rule_code.strip().upper()
    v_status = (payload.verification_status or VERIFICATION_TEMPORARY).strip().upper()
    if v_status not in VALID_VERIFICATION_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="verification_status must be TEMPORARY or CONFIRMED.",
        )

    if _get_rule_by_code(db, code, active_only=False) is not None:
        raise _d16_error(status.HTTP_409_CONFLICT, "FORM4_D16_RULE_EXISTS")

    now = _now()
    rule = Form4ExemptionRule(
        rule_code=code,
        name_ar=payload.name_ar.strip(),
        name_en=payload.name_en.strip(),
        description_ar=payload.description_ar,
        description_en=payload.description_en,
        max_amount_usd=payload.max_amount_usd,
        window_months=payload.window_months,
        requires_original_shipment_link=bool(payload.requires_original_shipment_link),
        requires_doc_attachment=bool(payload.requires_doc_attachment),
        requires_manager_approval=bool(payload.requires_manager_approval),
        non_split_check=bool(payload.non_split_check),
        source_reference=payload.source_reference,
        effective_date=payload.effective_date,
        verification_status=v_status,
        document_required_label=payload.document_required_label,
        is_active=bool(payload.is_active),
        version=1,
        created_at=now,
        created_by=resolved_actor,
        updated_at=now,
        updated_by=resolved_actor,
    )
    db.add(rule)
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(rule)

    _audit(
        db,
        entity_type="Form4ExemptionRule",
        entity_id=rule.rule_id,
        entity_code=rule.rule_code,
        action="CREATE",
        performed_by=resolved_actor,
        new_data=_rule_snapshot(rule),
        summary=f"Created Form 4 exemption rule {rule.rule_code}",
    )
    return rule


def update_exemption_rule_service(
    db: Session,
    rule_id: int,
    payload: Form4ExemptionRuleUpdate,
    *,
    actor: Optional[Any] = None,
    current_user: Optional[str] = None,
) -> Form4ExemptionRule:
    authority = validate_manager_override_authority(
        db,
        reason=payload.reason or "Form 4 exemption rule governance update",
        actor=actor,
        user=current_user,
    )
    resolved_actor = authority["approved_by"]
    submitted = payload.model_dump(exclude_unset=True)
    expected_version = submitted.pop("expected_version", None) or submitted.pop("version", None)
    submitted.pop("reason", None)

    if "verification_status" in submitted and submitted["verification_status"] is not None:
        v_status = str(submitted["verification_status"]).strip().upper()
        if v_status not in VALID_VERIFICATION_STATUSES:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="verification_status must be TEMPORARY or CONFIRMED.",
            )
        submitted["verification_status"] = v_status

    begin_write_tx(db)
    try:
        rule = _get_rule_by_id(db, rule_id)
        old_snap = _rule_snapshot(rule)
        if submitted:
            values = dict(submitted)
            values["updated_by"] = resolved_actor
            values["updated_at"] = _now()
            cas_update(
                db,
                Form4ExemptionRule,
                rule_id,
                values,
                expected_version=expected_version,
                entity_name="Form4ExemptionRule",
                pk_column=Form4ExemptionRule.rule_id,
                current_user_name=resolved_actor,
            )
        db.commit()
        refreshed = _get_rule_by_id(db, rule_id)
    except Exception:
        db.rollback()
        raise

    _audit(
        db,
        entity_type="Form4ExemptionRule",
        entity_id=refreshed.rule_id,
        entity_code=refreshed.rule_code,
        action="UPDATE",
        performed_by=resolved_actor,
        old_data=old_snap,
        new_data=_rule_snapshot(refreshed),
        summary=f"Updated Form 4 exemption rule {refreshed.rule_code}",
    )
    return refreshed


# ── Import File Classification & Exemption Workflow ─────────────────────────

def _has_issued_form4(db: Session, import_file_id: int, imp_file: ImportFile) -> bool:
    if (imp_file.form4_no or "").strip():
        return True
    rows = (
        db.query(BankForm4Record.form4_number)
        .filter(
            BankForm4Record.import_file_id == import_file_id,
            BankForm4Record.is_active.is_(True),
            BankForm4Record.form4_number.isnot(None),
        )
        .all()
    )
    return any(bool((num or "").strip()) for (num,) in rows)


def _find_approved_exemption(
    db: Session,
    imp_file: ImportFile,
) -> Optional[ImportFileForm4Exemption]:
    classification = (imp_file.form4_classification or "").strip().upper()
    if classification not in (CLASSIFICATION_EXEMPT, CLASSIFICATION_EXCEPTED):
        return None
    q = db.query(ImportFileForm4Exemption).filter(
        ImportFileForm4Exemption.import_file_id == imp_file.import_file_id,
        ImportFileForm4Exemption.classification == classification,
        ImportFileForm4Exemption.status == EXEMPTION_APPROVED,
        ImportFileForm4Exemption.is_active.is_(True),
    )
    if classification == CLASSIFICATION_EXEMPT and (imp_file.form4_exemption_rule_code or "").strip():
        q = q.filter(ImportFileForm4Exemption.rule_code == imp_file.form4_exemption_rule_code.strip().upper())
    return q.order_by(ImportFileForm4Exemption.exemption_id.desc()).first()


def get_classification_status_service(db: Session, import_file_id: int) -> Dict[str, Any]:
    imp_file = _get_import_file(db, import_file_id)
    exemptions = (
        db.query(ImportFileForm4Exemption)
        .filter(
            ImportFileForm4Exemption.import_file_id == import_file_id,
            ImportFileForm4Exemption.is_active.is_(True),
        )
        .order_by(ImportFileForm4Exemption.exemption_id.desc())
        .all()
    )
    has_form4 = _has_issued_form4(db, import_file_id, imp_file)
    approved_ex = _find_approved_exemption(db, imp_file)
    gate_ok = True
    try:
        validate_form4_clearance_gate(db, imp_file)
    except HTTPException:
        gate_ok = False

    return {
        "import_file_id": imp_file.import_file_id,
        "import_file_code": _file_code(imp_file),
        "form4_classification": imp_file.form4_classification,
        "form4_classification_enforced": bool(imp_file.form4_classification_enforced),
        "form4_exemption_rule_code": imp_file.form4_exemption_rule_code,
        "form4_exception_reason": imp_file.form4_exception_reason,
        "form4_classified_by": imp_file.form4_classified_by,
        "form4_classified_at": imp_file.form4_classified_at,
        "has_issued_form4": has_form4,
        "has_approved_exemption": approved_ex is not None,
        "clearance_gate_satisfied": gate_ok,
        "active_exemption": exemptions[0] if exemptions else None,
        "exemptions": exemptions,
    }


def _supersede_existing_exemptions(
    db: Session,
    import_file_id: int,
    *,
    actor: Optional[Any],
    current_user: Optional[str],
    reason: Optional[str],
    now: datetime,
) -> List[Dict[str, Any]]:
    """Revoke/deactivate prior APPROVED & PENDING exemptions on reclassification.

    Requires manager override authority whenever an active APPROVED exemption exists.
    Returns post-commit audit entries to record.
    """
    prior_rows = (
        db.query(ImportFileForm4Exemption)
        .filter(
            ImportFileForm4Exemption.import_file_id == import_file_id,
            ImportFileForm4Exemption.is_active.is_(True),
            ImportFileForm4Exemption.status.in_((EXEMPTION_APPROVED, EXEMPTION_PENDING)),
        )
        .all()
    )
    if not prior_rows:
        return []

    has_approved = any(r.status == EXEMPTION_APPROVED for r in prior_rows)
    if has_approved:
        validate_manager_override_authority(
            db,
            reason=reason or "Reclassifying import file with approved Form 4 exemption",
            actor=actor,
            user=current_user,
        )

    resolved_actor = _resolve_actor_username(actor, current_user)
    audits: List[Dict[str, Any]] = []
    for row in prior_rows:
        old_snap = _exemption_snapshot(row)
        row.status = EXEMPTION_REVOKED
        row.rejection_reason = "Superseded by reclassification"
        row.is_active = False
        row.updated_by = resolved_actor
        row.updated_at = now
        row.version = int(row.version or 1) + 1
        audits.append(
            {
                "entity_id": row.exemption_id,
                "entity_code": row.exemption_code,
                "old_data": old_snap,
                "new_data": _exemption_snapshot(row),
            }
        )
    return audits


def classify_import_file_service(
    db: Session,
    import_file_id: int,
    payload: Form4ClassificationRequest,
    *,
    actor: Optional[Any] = None,
    current_user: Optional[str] = None,
) -> Dict[str, Any]:
    resolved_actor = _resolve_actor_username(actor, current_user)
    classification = (payload.classification or "").strip().upper()
    if classification not in VALID_CLASSIFICATIONS:
        raise _d16_error(status.HTTP_422_UNPROCESSABLE_ENTITY, "FORM4_D16_CLASSIFICATION_INVALID")

    imp_file = _get_import_file(db, import_file_id)
    now = _now()
    created_exemption: Optional[ImportFileForm4Exemption] = None
    old_classification = imp_file.form4_classification

    if classification == CLASSIFICATION_SUBJECT:
        superseded_audits: List[Dict[str, Any]] = []
        begin_write_tx(db)
        try:
            superseded_audits = _supersede_existing_exemptions(
                db,
                import_file_id,
                actor=actor,
                current_user=current_user,
                reason=payload.reason,
                now=now,
            )
            imp_file.form4_classification = CLASSIFICATION_SUBJECT
            imp_file.form4_exemption_rule_code = None
            imp_file.form4_exception_reason = None
            imp_file.form4_classified_by = resolved_actor
            imp_file.form4_classified_at = now
            imp_file.updated_by = resolved_actor
            imp_file.updated_at = now
            db.commit()
        except Exception:
            db.rollback()
            raise
        db.refresh(imp_file)
        for entry in superseded_audits:
            _audit(
                db,
                entity_type="ImportFileForm4Exemption",
                entity_id=entry["entity_id"],
                entity_code=entry["entity_code"],
                action="REVOKE",
                performed_by=resolved_actor,
                old_data=entry["old_data"],
                new_data=entry["new_data"],
                summary=f"Superseded Form 4 exemption {entry['entity_code']} by reclassification to SUBJECT",
            )
        _audit(
            db,
            entity_type="ImportFile",
            entity_id=imp_file.import_file_id,
            entity_code=_file_code(imp_file),
            action="FORM4_CLASSIFIED",
            performed_by=resolved_actor,
            old_data={"form4_classification": old_classification},
            new_data={"form4_classification": CLASSIFICATION_SUBJECT},
            summary=f"Classified {_file_code(imp_file)} as SUBJECT to Form 4",
        )
        check_foc_warning(db, import_file_id, persist_notification=True)
        return get_classification_status_service(db, import_file_id)

    # Check manager authority before validating constraints when reclassifying away from an APPROVED exemption (403 before 422).
    has_approved_existing = (
        db.query(ImportFileForm4Exemption.exemption_id)
        .filter(
            ImportFileForm4Exemption.import_file_id == import_file_id,
            ImportFileForm4Exemption.is_active.is_(True),
            ImportFileForm4Exemption.status == EXEMPTION_APPROVED,
        )
        .first()
        is not None
    )
    if has_approved_existing:
        validate_manager_override_authority(
            db,
            reason=payload.reason or "Reclassifying import file with approved Form 4 exemption",
            actor=actor,
            user=current_user,
        )

    clean_reason = (payload.reason or "").strip()
    if len(clean_reason) < 5:
        raise _d16_error(status.HTTP_422_UNPROCESSABLE_ENTITY, "FORM4_D16_REASON_REQUIRED")

    rule: Optional[Form4ExemptionRule] = None
    rule_code: Optional[str] = None
    snapshots: Dict[str, Optional[float]] = {
        "amount_usd_snapshot": _resolve_shipment_amount_usd(db, imp_file, payload.amount_usd),
        "rolling_window_usd_snapshot": None,
    }

    if classification == CLASSIFICATION_EXEMPT:
        raw_code = (payload.rule_code or "").strip().upper()
        if not raw_code:
            raise _d16_error(status.HTTP_422_UNPROCESSABLE_ENTITY, "FORM4_D16_RULE_REQUIRED")
        rule = _get_rule_by_code(db, raw_code, active_only=True)
        if rule is None:
            raise _d16_error(status.HTTP_404_NOT_FOUND, "FORM4_D16_RULE_NOT_FOUND")
        rule_code = rule.rule_code
        snapshots = _evaluate_exemption_rule_constraints(
            db,
            imp_file=imp_file,
            rule=rule,
            amount_usd=payload.amount_usd,
            original_import_file_id=payload.original_import_file_id,
        )
    elif payload.rule_code:
        raw_code = payload.rule_code.strip().upper()
        rule = _get_rule_by_code(db, raw_code, active_only=True)
        if rule is None:
            raise _d16_error(status.HTTP_404_NOT_FOUND, "FORM4_D16_RULE_NOT_FOUND")
        rule_code = rule.rule_code

    superseded_audits = []
    begin_write_tx(db)
    try:
        superseded_audits = _supersede_existing_exemptions(
            db,
            import_file_id,
            actor=actor,
            current_user=current_user,
            reason=clean_reason,
            now=now,
        )
        ex_code = next_yearly_code(
            db,
            ImportFileForm4Exemption.exemption_code,
            "F4E",
            acquire_lock=False,
        )
        created_exemption = ImportFileForm4Exemption(
            exemption_code=ex_code,
            import_file_id=imp_file.import_file_id,
            classification=classification,
            rule_code=rule_code,
            original_import_file_id=payload.original_import_file_id,
            amount_usd_snapshot=snapshots["amount_usd_snapshot"],
            rolling_window_usd_snapshot=snapshots["rolling_window_usd_snapshot"],
            reason=clean_reason,
            status=EXEMPTION_PENDING,
            is_active=True,
            version=1,
            created_at=now,
            created_by=resolved_actor,
            updated_at=now,
            updated_by=resolved_actor,
        )
        db.add(created_exemption)
        imp_file.form4_classification = classification
        imp_file.form4_exemption_rule_code = rule_code
        imp_file.form4_exception_reason = clean_reason
        imp_file.form4_classified_by = resolved_actor
        imp_file.form4_classified_at = now
        imp_file.updated_by = resolved_actor
        imp_file.updated_at = now
        db.commit()
        db.refresh(created_exemption)
    except Exception:
        db.rollback()
        raise

    for entry in superseded_audits:
        _audit(
            db,
            entity_type="ImportFileForm4Exemption",
            entity_id=entry["entity_id"],
            entity_code=entry["entity_code"],
            action="REVOKE",
            performed_by=resolved_actor,
            old_data=entry["old_data"],
            new_data=entry["new_data"],
            summary=f"Superseded Form 4 exemption {entry['entity_code']} by reclassification to {classification}",
        )
    _audit(
        db,
        entity_type="ImportFileForm4Exemption",
        entity_id=created_exemption.exemption_id,
        entity_code=created_exemption.exemption_code,
        action="CREATE",
        performed_by=resolved_actor,
        old_data={"form4_classification": old_classification},
        new_data=_exemption_snapshot(created_exemption),
        summary=f"Created Form 4 {classification} claim {created_exemption.exemption_code} for {_file_code(imp_file)}",
    )
    check_foc_warning(db, import_file_id, persist_notification=True)
    return get_classification_status_service(db, import_file_id)


def upload_exemption_attachment_service(
    db: Session,
    exemption_id: int,
    *,
    filename: Optional[str],
    content: bytes,
    actor: Optional[Any] = None,
    current_user: Optional[str] = None,
    expected_version: Optional[int] = None,
) -> ImportFileForm4Exemption:
    resolved_actor = _resolve_actor_username(actor, current_user)
    try:
        safe_name = sanitize_filename(filename)
    except ValueError as exc:
        raise _d16_error(status.HTTP_422_UNPROCESSABLE_ENTITY, "FORM4_D16_ATTACHMENT_INVALID") from exc
    if len(safe_name) > 120:
        stem, ext = os.path.splitext(safe_name)
        safe_name = f"{stem[: max(1, 120 - len(ext))]}{ext}"

    rel_path = f"{exemption_id}/{uuid.uuid4().hex}_{safe_name}"
    root = _upload_root()
    try:
        target_path = resolve_safe_path(rel_path, root)
    except ValueError as exc:
        raise _d16_error(status.HTTP_422_UNPROCESSABLE_ENTITY, "FORM4_D16_ATTACHMENT_INVALID") from exc

    written_path: Optional[Path] = None
    begin_write_tx(db)
    try:
        row = _get_exemption(db, exemption_id)
        if row.status != EXEMPTION_PENDING:
            _raise_exemption_locked(row)
        old_snap = _exemption_snapshot(row)

        os.makedirs(target_path.parent, exist_ok=True)
        with open(target_path, "wb") as f:
            f.write(content)
        written_path = target_path

        cas_update(
            db,
            ImportFileForm4Exemption,
            exemption_id,
            {
                "attachment_path": rel_path,
                "attachment_uploaded_by": resolved_actor,
                "updated_by": resolved_actor,
                "updated_at": _now(),
            },
            expected_version=expected_version,
            extra_where=[
                ImportFileForm4Exemption.is_active.is_(True),
                ImportFileForm4Exemption.status == EXEMPTION_PENDING,
            ],
            entity_name="ImportFileForm4Exemption",
            pk_column=ImportFileForm4Exemption.exemption_id,
            current_user_name=resolved_actor,
            on_predicate_mismatch=_raise_exemption_locked,
        )
        db.commit()
        refreshed = _get_exemption(db, exemption_id)
    except Exception:
        db.rollback()
        if written_path is not None and written_path.exists():
            try:
                written_path.unlink()
            except OSError:
                logger.warning("Could not clean up orphaned Form 4 exemption attachment: %s", written_path)
        raise

    # Prior files are intentionally retained on disk for auditability.
    _audit(
        db,
        entity_type="ImportFileForm4Exemption",
        entity_id=exemption_id,
        entity_code=refreshed.exemption_code,
        action="UPLOAD_ATTACHMENT",
        performed_by=resolved_actor,
        old_data=old_snap,
        new_data=_exemption_snapshot(refreshed),
        summary=f"Uploaded attachment {safe_name} for Form 4 exemption {refreshed.exemption_code}",
    )
    return refreshed


def approve_exemption_service(
    db: Session,
    exemption_id: int,
    payload: Optional[Form4ExemptionApproveRequest] = None,
    *,
    actor: Optional[Any] = None,
    current_user: Optional[str] = None,
) -> ImportFileForm4Exemption:
    # Enforce manager authority (403) BEFORE fetching record (404).
    initial_reason = (payload.reason if payload and payload.reason else None) or "Form 4 exemption manager approval"
    authority = validate_manager_override_authority(
        db,
        reason=initial_reason,
        actor=actor,
        user=current_user,
    )
    resolved_actor = authority["approved_by"]
    approved_role = authority["approved_by_role"]
    expected_version = (payload.expected_version or payload.version) if payload else None

    begin_write_tx(db)
    try:
        row = _get_exemption(db, exemption_id)
        if row.status != EXEMPTION_PENDING:
            _raise_exemption_locked(row)

        # Strict SoD — NO admin bypass. Blocks creator, current uploader, and ANY prior uploader in AuditLog (casefolded).
        actor_norm = resolved_actor.strip().casefold()
        prior_uploaders = [
            performed_by
            for (performed_by,) in db.query(AuditLog.performed_by)
            .filter(
                AuditLog.entity_type == "ImportFileForm4Exemption",
                AuditLog.entity_id == exemption_id,
                AuditLog.action == "UPLOAD_ATTACHMENT",
            )
            .all()
        ]
        forbidden = {
            u.strip().casefold()
            for u in (row.created_by, row.attachment_uploaded_by, *prior_uploaders)
            if isinstance(u, str) and u.strip()
        }
        if not actor_norm or actor_norm in forbidden:
            raise _d16_error(status.HTTP_403_FORBIDDEN, "FORM4_D16_SOD_VIOLATION")

        imp_file = _get_import_file(db, row.import_file_id)
        rolling_snapshot = row.rolling_window_usd_snapshot
        amount_snapshot = row.amount_usd_snapshot

        requires_doc = row.classification == CLASSIFICATION_EXEMPT
        if row.rule_code:
            rule = _get_rule_by_code(db, row.rule_code, active_only=True)
            if rule is None:
                raise _d16_error(status.HTTP_404_NOT_FOUND, "FORM4_D16_RULE_NOT_FOUND")
            requires_doc = bool(rule.requires_doc_attachment) if row.classification == CLASSIFICATION_EXEMPT else False
            recomputed = _evaluate_exemption_rule_constraints(
                db,
                imp_file=imp_file,
                rule=rule,
                # Authoritative invoice/estimated_cost is re-read first; snapshot is fallback only.
                amount_usd=row.amount_usd_snapshot,
                original_import_file_id=row.original_import_file_id,
                exclude_exemption_id=row.exemption_id,
            )
            amount_snapshot = recomputed["amount_usd_snapshot"]
            rolling_snapshot = recomputed["rolling_window_usd_snapshot"]

        if requires_doc or (row.attachment_path or "").strip():
            _validate_doc_on_disk(row)

        old_snap = _exemption_snapshot(row)
        now = _now()
        cas_update(
            db,
            ImportFileForm4Exemption,
            exemption_id,
            {
                "status": EXEMPTION_APPROVED,
                "approved_by": resolved_actor,
                "approved_role": approved_role,
                "approved_at": now,
                "amount_usd_snapshot": amount_snapshot,
                "rolling_window_usd_snapshot": rolling_snapshot,
                "updated_by": resolved_actor,
                "updated_at": now,
            },
            expected_version=expected_version,
            extra_where=[
                ImportFileForm4Exemption.is_active.is_(True),
                ImportFileForm4Exemption.status == EXEMPTION_PENDING,
            ],
            entity_name="ImportFileForm4Exemption",
            pk_column=ImportFileForm4Exemption.exemption_id,
            current_user_name=resolved_actor,
            on_predicate_mismatch=_raise_exemption_locked,
        )
        db.commit()
        refreshed = _get_exemption(db, exemption_id)
    except Exception:
        db.rollback()
        raise

    _audit(
        db,
        entity_type="ImportFileForm4Exemption",
        entity_id=exemption_id,
        entity_code=refreshed.exemption_code,
        action="APPROVE",
        performed_by=resolved_actor,
        old_data=old_snap,
        new_data=_exemption_snapshot(refreshed),
        summary=f"Approved Form 4 exemption {refreshed.exemption_code} ({approved_role})",
    )
    return refreshed


def reject_exemption_service(
    db: Session,
    exemption_id: int,
    payload: Form4ExemptionRejectRequest,
    *,
    actor: Optional[Any] = None,
    current_user: Optional[str] = None,
) -> ImportFileForm4Exemption:
    authority = validate_manager_override_authority(
        db,
        reason=payload.reason,
        actor=actor,
        user=current_user,
    )
    resolved_actor = authority["approved_by"]
    expected_version = payload.expected_version or payload.version

    begin_write_tx(db)
    try:
        row = _get_exemption(db, exemption_id)
        if row.status != EXEMPTION_PENDING:
            _raise_exemption_locked(row)
        old_snap = _exemption_snapshot(row)
        now = _now()
        cas_update(
            db,
            ImportFileForm4Exemption,
            exemption_id,
            {
                "status": EXEMPTION_REJECTED,
                "rejection_reason": authority["reason"],
                "updated_by": resolved_actor,
                "updated_at": now,
            },
            expected_version=expected_version,
            extra_where=[
                ImportFileForm4Exemption.is_active.is_(True),
                ImportFileForm4Exemption.status == EXEMPTION_PENDING,
            ],
            entity_name="ImportFileForm4Exemption",
            pk_column=ImportFileForm4Exemption.exemption_id,
            current_user_name=resolved_actor,
            on_predicate_mismatch=_raise_exemption_locked,
        )
        db.commit()
        refreshed = _get_exemption(db, exemption_id)
    except Exception:
        db.rollback()
        raise

    _audit(
        db,
        entity_type="ImportFileForm4Exemption",
        entity_id=exemption_id,
        entity_code=refreshed.exemption_code,
        action="REJECT",
        performed_by=resolved_actor,
        old_data=old_snap,
        new_data=_exemption_snapshot(refreshed),
        summary=f"Rejected Form 4 exemption {refreshed.exemption_code}",
    )
    return refreshed


def revoke_exemption_service(
    db: Session,
    exemption_id: int,
    payload: Form4ExemptionRevokeRequest,
    *,
    actor: Optional[Any] = None,
    current_user: Optional[str] = None,
) -> ImportFileForm4Exemption:
    authority = validate_manager_override_authority(
        db,
        reason=payload.reason,
        actor=actor,
        user=current_user,
    )
    resolved_actor = authority["approved_by"]
    expected_version = payload.expected_version or payload.version

    begin_write_tx(db)
    try:
        row = _get_exemption(db, exemption_id)
        if row.status != EXEMPTION_APPROVED:
            _raise_exemption_locked(row)
        old_snap = _exemption_snapshot(row)
        now = _now()
        cas_update(
            db,
            ImportFileForm4Exemption,
            exemption_id,
            {
                "status": EXEMPTION_REVOKED,
                "rejection_reason": authority["reason"],
                "updated_by": resolved_actor,
                "updated_at": now,
            },
            expected_version=expected_version,
            extra_where=[
                ImportFileForm4Exemption.is_active.is_(True),
                ImportFileForm4Exemption.status == EXEMPTION_APPROVED,
            ],
            entity_name="ImportFileForm4Exemption",
            pk_column=ImportFileForm4Exemption.exemption_id,
            current_user_name=resolved_actor,
            on_predicate_mismatch=_raise_exemption_locked,
        )
        db.commit()
        refreshed = _get_exemption(db, exemption_id)
    except Exception:
        db.rollback()
        raise

    _audit(
        db,
        entity_type="ImportFileForm4Exemption",
        entity_id=exemption_id,
        entity_code=refreshed.exemption_code,
        action="REVOKE",
        performed_by=resolved_actor,
        old_data=old_snap,
        new_data=_exemption_snapshot(refreshed),
        summary=f"Revoked Form 4 exemption {refreshed.exemption_code}",
    )
    return refreshed


# ── Non-blocking FOC Warning ────────────────────────────────────────────────

def check_foc_warning(
    db: Session,
    import_file_id: int,
    *,
    persist_notification: bool = False,
) -> Dict[str, Any]:
    """Detect free-of-charge / zero-value invoice indicators.

    Read-only when ``persist_notification=False`` (safe for GET routes).
    Emits an idempotent ``SystemNotification`` when ``persist_notification=True``.
    """
    imp_file = _get_import_file(db, import_file_id)
    from modules.supplier_invoices.model import SupplierInvoice, SupplierInvoiceLine

    invoices = (
        db.query(SupplierInvoice)
        .filter(
            SupplierInvoice.import_file_id == import_file_id,
            SupplierInvoice.is_active.is_(True),
            SupplierInvoice.approval_status.notin_(("SUPERSEDED", "CANCELLED")),
        )
        .all()
    )

    has_foc_lines = False
    has_zero_value_invoice = False
    text_blobs: List[str] = [imp_file.notes or ""]

    for inv in invoices:
        if inv.computed_total_fx is not None and float(inv.computed_total_fx) == 0.0:
            has_zero_value_invoice = True
        text_blobs.append(inv.variance_reason_notes or "")
        lines = (
            db.query(SupplierInvoiceLine)
            .filter(SupplierInvoiceLine.invoice_id == inv.invoice_id)
            .all()
        )
        for line in lines:
            if bool(line.is_free_of_charge) or (line.line_kind or "").strip().upper() == "FREE_OF_CHARGE":
                has_foc_lines = True
            text_blobs.append(line.description_en or "")
            text_blobs.append(line.description_ar or "")

    has_phrase = any(FOC_CUSTOMS_VALUE_PHRASE in _normalize_text(blob) for blob in text_blobs)
    triggers: List[str] = []
    if has_foc_lines:
        triggers.append("FOC_LINE")
    if has_zero_value_invoice:
        triggers.append("ZERO_VALUE_INVOICE")
    if has_phrase:
        triggers.append("CUSTOMS_VALUE_PHRASE")

    warning_triggered = bool(triggers)
    missing_phrase = bool(warning_triggered and not has_phrase)

    notification_id: Optional[int] = None
    notification_created = False

    if warning_triggered:
        existing = (
            db.query(SystemNotification)
            .filter(
                SystemNotification.msg_code == FOC_NOTIFICATION_CODE,
                SystemNotification.entity_type == "ImportFile",
                SystemNotification.entity_id == import_file_id,
            )
            .first()
        )
        if existing is not None:
            notification_id = existing.notification_id
        elif persist_notification:
            params = {
                "import_file_code": _file_code(imp_file),
                "details": ", ".join(triggers)
                + (" (missing 'Free of Charge - Value for Customs Purposes Only')" if missing_phrase else ""),
            }
            notif = SystemNotification(
                title=sm.render_en(FOC_NOTIFICATION_CODE, params, "title"),
                message=sm.render_en(FOC_NOTIFICATION_CODE, params, "body"),
                severity="WARNING",
                category=FOC_NOTIFICATION_CATEGORY,
                entity_type="ImportFile",
                entity_id=import_file_id,
                target_role="MANAGER",
                is_read=False,
                msg_code=FOC_NOTIFICATION_CODE,
                msg_params=params,
            )
            db.add(notif)
            try:
                db.commit()
            except Exception:
                db.rollback()
                raise
            db.refresh(notif)
            notification_id = notif.notification_id
            notification_created = True

    return {
        "import_file_id": imp_file.import_file_id,
        "import_file_code": _file_code(imp_file),
        "warning_triggered": warning_triggered,
        "has_foc_lines": has_foc_lines,
        "has_zero_value_invoice": has_zero_value_invoice,
        "has_customs_value_phrase": has_phrase,
        "missing_customs_value_phrase": missing_phrase,
        "triggers": triggers,
        "notification_id": notification_id,
        "notification_created": notification_created,
        "blocking": False,
    }


# ── Clearance & Declaration-46 Gate ─────────────────────────────────────────

def validate_form4_clearance_gate(db: Session, imp_file: ImportFile) -> None:
    """Block customs clearance / Declaration 46 ONLY when ``form4_classification_enforced`` is True."""
    if not bool(getattr(imp_file, "form4_classification_enforced", False)):
        return

    code_label = _file_code(imp_file)
    classification = (getattr(imp_file, "form4_classification", None) or "").strip().upper()
    if not classification:
        raise _d16_error(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "FORM4_D16_CLASSIFICATION_REQUIRED",
            import_file_code=code_label,
        )

    if classification == CLASSIFICATION_SUBJECT:
        if not _has_issued_form4(db, imp_file.import_file_id, imp_file):
            raise _d16_error(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                "FORM4_D16_FORM4_REQUIRED",
                import_file_code=code_label,
            )
        return

    if classification in (CLASSIFICATION_EXEMPT, CLASSIFICATION_EXCEPTED):
        if _find_approved_exemption(db, imp_file) is None:
            raise _d16_error(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                "FORM4_D16_EXEMPTION_APPROVAL_REQUIRED",
                import_file_code=code_label,
                classification=classification,
            )
        return

    raise _d16_error(
        status.HTTP_422_UNPROCESSABLE_ENTITY,
        "FORM4_D16_CLASSIFICATION_INVALID",
    )
