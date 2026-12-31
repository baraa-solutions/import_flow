"""
Supplier Refund Service (W1.1 / G-09 & Batch 2 Stage 2 D02).
"""

import logging
import os
import re
import uuid
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from modules.audit_logs.service import AuditLogService
from modules.common import system_messages as sm
from modules.common.concurrency import begin_write_tx, cas_update
from modules.common.safe_paths import resolve_inside, resolve_safe_path, sanitize_filename
from modules.common.sequence_generator import next_yearly_code
from modules.common.validators import not_found
from modules.import_files.model import ImportFile
from modules.import_files.repository import codes_by_ids
from modules.notifications.model import SystemNotification
from modules.smart_tasks.model import SmartTask
from modules.supplier_refunds.model import SupplierRefund
from modules.supplier_refunds.schemas import (
    SupplierRefundApproveSettlementRequest,
    SupplierRefundCreate,
    SupplierRefundProposeSettlementRequest,
    SupplierRefundReceiveUpdate,
    SupplierRefundResponse,
)
from modules.supplier_refunds.validators import (
    REFUND_ATTACHMENT_EXTENSIONS,
    REFUND_CLOSED,
    REFUND_DUE,
    REFUND_RECEIVED,
    REFUND_REQUESTED,
    SETTLEMENT_CARRY_FORWARD,
    SETTLEMENT_CREDIT_NOTE,
    SETTLEMENT_REFUND,
    require_refund_status,
    sr_error,
    validate_received_amount,
    validate_settlement_type,
)
from utils.db_safety import app_base_dir

logger = logging.getLogger(__name__)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _refund_upload_dir() -> Path:
    return app_base_dir() / "uploads" / "supplier_refunds"


def _get_refund(db: Session, refund_id: int) -> SupplierRefund:
    item = (
        db.query(SupplierRefund)
        .filter(
            SupplierRefund.refund_id == refund_id,
            SupplierRefund.is_active == True,
        )
        .first()
    )
    if item is None:
        raise not_found("مرتجع المورد", refund_id)
    return item


def _snapshot(item: SupplierRefund) -> Dict[str, Any]:
    return {
        "refund_id": item.refund_id,
        "refund_code": item.refund_code,
        "import_file_id": item.import_file_id,
        "status": item.status,
        "amount": item.amount,
        "currency": item.currency,
        "received_amount": item.received_amount,
        "received_date": item.received_date.isoformat() if item.received_date else None,
        "closed_date": item.closed_date.isoformat() if item.closed_date else None,
        "settlement_type": item.settlement_type,
        "settlement_attachment_path": item.settlement_attachment_path,
        "settlement_attachment_uploaded_by": item.settlement_attachment_uploaded_by,
        "credit_note_invoice_id": item.credit_note_invoice_id,
        "carried_to_import_file_id": item.carried_to_import_file_id,
        "settlement_proposed_by": item.settlement_proposed_by,
        "settlement_proposed_at": item.settlement_proposed_at.isoformat() if item.settlement_proposed_at else None,
        "finance_approved_by": item.finance_approved_by,
        "finance_approved_at": item.finance_approved_at.isoformat() if item.finance_approved_at else None,
        "alert_notification_id": item.alert_notification_id,
        "smart_task_id": item.smart_task_id,
        "version": item.version,
        "is_active": bool(item.is_active),
        "updated_by": item.updated_by,
    }


def _audit_refund(
    db: Session,
    *,
    entity_id: int,
    entity_code: str,
    action: str,
    actor: str,
    old_data: Optional[Dict[str, Any]] = None,
    new_data: Optional[Dict[str, Any]] = None,
    summary: Optional[str] = None,
) -> None:
    AuditLogService(db).log_activity(
        entity_type="SupplierRefund",
        entity_id=entity_id,
        entity_code=entity_code,
        action=action,
        performed_by=actor,
        old_data=old_data,
        new_data=new_data,
        changes_summary=summary,
    )


def _append_note(existing: Optional[str], tag: str, note: Optional[str]) -> Optional[str]:
    if not note:
        return existing
    entry = f"[{tag}] {note}".strip()
    return f"{existing}\n{entry}".strip() if existing else entry


def _enrich(db: Session, items: List[SupplierRefund]) -> List[SupplierRefundResponse]:
    codes = codes_by_ids(db, [i.import_file_id for i in items])
    out: List[SupplierRefundResponse] = []
    for item in items:
        res = SupplierRefundResponse.model_validate(item)
        res.import_file_code = codes.get(item.import_file_id)
        res.is_finance_approved = item.finance_approved_at is not None
        if (item.settlement_proposed_by or "").strip():
            res.settlement_proposed_by = item.settlement_proposed_by
        elif item.settlement_type and item.finance_approved_at is None:
            res.settlement_proposed_by = item.updated_by
        res.settlement_proposed_at = item.settlement_proposed_at
        out.append(res)
    return out


def ensure_surplus_alert_and_task(db: Session, refund: SupplierRefund, *, actor: str = "System") -> None:
    """Idempotently ensure a persistent WARNING notification and High SmartTask for an open surplus refund."""
    if not refund.is_active or refund.status == REFUND_CLOSED:
        return

    imp_code = codes_by_ids(db, [refund.import_file_id]).get(refund.import_file_id) or f"IMP-{refund.import_file_id}"
    params = {
        "refund_code": refund.refund_code,
        "amount": f"{round(float(refund.amount or 0.0), 2):.2f}",
        "currency": refund.currency,
        "import_file_code": imp_code,
        "swift_reference_no": refund.swift_reference_no,
    }
    notif_msg = sm.msg("NOTIF_SUPPLIER_REFUND_OPEN", **params)
    task_msg = sm.msg("TASK_SUPPLIER_REFUND_SETTLE", **params)
    notif_title = sm.render_en(notif_msg.code, notif_msg.params, "title")
    notif_body = sm.render_en(notif_msg.code, notif_msg.params, "body")
    task_title = sm.render_en(task_msg.code, task_msg.params, "title")
    task_body = sm.render_en(task_msg.code, task_msg.params, "body")

    if refund.alert_notification_id is None:
        existing_notif = (
            db.query(SystemNotification)
            .filter(
                SystemNotification.entity_type == "SupplierRefund",
                SystemNotification.entity_id == refund.refund_id,
                SystemNotification.category == "SUPPLIER_REFUND_OPEN",
                SystemNotification.is_read == False,
            )
            .first()
        )
        if existing_notif is None:
            existing_notif = SystemNotification(
                title=notif_title,
                message=notif_body,
                severity="WARNING",
                category="SUPPLIER_REFUND_OPEN",
                entity_type="SupplierRefund",
                entity_id=refund.refund_id,
                target_role="FINANCE_OFFICER",
                is_read=False,
                msg_code=notif_msg.code,
                msg_params=notif_msg.params,
            )
            db.add(existing_notif)
            db.flush()
        refund.alert_notification_id = existing_notif.notification_id
    else:
        notif_row = (
            db.query(SystemNotification)
            .filter(SystemNotification.notification_id == refund.alert_notification_id)
            .first()
        )
        if notif_row is not None and not notif_row.is_read:
            notif_row.title = notif_title
            notif_row.message = notif_body
            notif_row.msg_code = notif_msg.code
            notif_row.msg_params = notif_msg.params
            notif_row.updated_at = _now()

    if refund.smart_task_id is None:
        task_code = f"REF-TSK-{refund.refund_id}"
        existing_task = db.query(SmartTask).filter(SmartTask.task_code == task_code).first()
        if existing_task is None:
            existing_task = SmartTask(
                task_code=task_code,
                title=task_title,
                description=task_body,
                task_type="System Generated",
                import_file_id=refund.import_file_id,
                import_file_code=imp_code,
                priority="High",
                reminder_type="Supplier Refund Settlement",
                status="Pending",
                msg_code=task_msg.code,
                msg_params=task_msg.params,
                created_by=actor,
                updated_by=actor,
            )
            db.add(existing_task)
            db.flush()
        refund.smart_task_id = existing_task.task_id
    else:
        task_row = db.query(SmartTask).filter(SmartTask.task_id == refund.smart_task_id).first()
        if task_row is not None and task_row.status in ("Pending", "In Progress"):
            task_row.title = task_title
            task_row.description = task_body
            task_row.msg_code = task_msg.code
            task_row.msg_params = task_msg.params
            task_row.updated_by = actor
            task_row.updated_at = _now()


def close_surplus_alert_and_task(
    db: Session,
    refund: SupplierRefund,
    *,
    actor: str = "System",
    cancelled: bool = False,
) -> None:
    """Mark the refund's persistent notification read and close/cancel its SmartTask."""
    now = _now()
    if refund.alert_notification_id is not None:
        (
            db.query(SystemNotification)
            .filter(SystemNotification.notification_id == refund.alert_notification_id)
            .update({"is_read": True, "updated_at": now}, synchronize_session=False)
        )
    if refund.smart_task_id is not None:
        target_status = "Cancelled" if cancelled else "Completed"
        (
            db.query(SmartTask)
            .filter(SmartTask.task_id == refund.smart_task_id)
            .update(
                {
                    "status": target_status,
                    "is_auto_closed": True,
                    "updated_by": actor,
                    "updated_at": now,
                    "version": SmartTask.version + 1,
                },
                synchronize_session=False,
            )
        )


def _resolve_executing_bank(db: Session, payments: List[Any]) -> tuple[Optional[int], Optional[str]]:
    from modules.external_service_providers.model import ExternalServiceProvider

    exec_bank_name: Optional[str] = None
    for p in payments:
        if p.swift_reconciliation_notes:
            m = re.search(r"Executing bank in Egypt:\s*([^\(]+)", p.swift_reconciliation_notes, re.IGNORECASE)
            if m and m.group(1).strip():
                exec_bank_name = m.group(1).strip()
                break
    if exec_bank_name:
        bank = (
            db.query(ExternalServiceProvider)
            .filter(
                ExternalServiceProvider.partner_type == "Bank",
                ExternalServiceProvider.partner_name.ilike(f"%{exec_bank_name}%"),
                ExternalServiceProvider.is_active == True,
            )
            .first()
        )
        if bank:
            return bank.provider_id, bank.partner_name
        return None, exec_bank_name
    return None, None


def sync_supplier_refund_for_file(db: Session, import_file_id: Optional[int], actor: str = "System") -> None:
    """Creates or updates a DUE SupplierRefund when recorded SWIFT transfers exceed the final invoice total."""
    if not import_file_id:
        return
    from modules.financial_approval.model import PaymentRequestSession
    from modules.import_documentation.banking_document_service import get_file_invoice_swift_comparison
    from modules.import_documentation.model import POPackingReconciliationSession

    comparison = get_file_invoice_swift_comparison(db, import_file_id)
    if comparison is None or not comparison["has_swift_record"]:
        return

    swift_refs: List[str] = comparison["swift_references"]
    if not swift_refs and comparison["total_swift_transferred_amount"] <= 0:
        return

    diff = comparison["comparison"]["difference_amount"]
    currency = comparison["currency"]
    imp = db.query(ImportFile).filter(ImportFile.import_file_id == import_file_id).first()
    session = (
        db.query(POPackingReconciliationSession)
        .filter(
            POPackingReconciliationSession.import_file_id == import_file_id,
            POPackingReconciliationSession.is_active == True,
        )
        .first()
    )
    payments = (
        db.query(PaymentRequestSession)
        .filter(
            PaymentRequestSession.import_file_id == import_file_id,
            PaymentRequestSession.is_active == True,
        )
        .all()
    )
    bank_id, bank_name = _resolve_executing_bank(db, payments)
    primary_ref = swift_refs[0] if swift_refs else f"SWIFT-IMP-{import_file_id}"

    existing = (
        db.query(SupplierRefund)
        .filter(
            SupplierRefund.import_file_id == import_file_id,
            SupplierRefund.swift_reference_no == primary_ref,
            SupplierRefund.is_active == True,
        )
        .first()
    )

    if diff > 0:
        if existing is None:
            row = SupplierRefund(
                refund_code=next_yearly_code(db, SupplierRefund.refund_code, "REF", pad=3, acquire_lock=False),
                import_file_id=import_file_id,
                po_id=session.po_id if session and hasattr(session, "po_id") else None,
                supplier_id=imp.supplier_id if imp else None,
                supplier_name=imp.supplier_name if imp else None,
                payment_id=next((p.payment_id for p in payments if p.swift_reference_no == primary_ref), None),
                swift_reference_no=primary_ref,
                bank_id=bank_id,
                bank_name=bank_name,
                amount=diff,
                currency=currency,
                due_date=date.today(),
                status=REFUND_DUE,
                notes="Auto-generated from SWIFT overpayment vs final invoice (W1.1 / G-09).",
                created_by=actor,
                updated_by=actor,
            )
            db.add(row)
            db.flush()
            ensure_surplus_alert_and_task(db, row, actor=actor)
            db.commit()
        elif existing.status in (REFUND_DUE, REFUND_REQUESTED):
            existing.amount = diff
            existing.currency = currency
            existing.bank_id = bank_id
            existing.bank_name = bank_name
            existing.updated_by = actor
            existing.updated_at = _now()
            existing.version = (existing.version or 1) + 1
            db.flush()
            ensure_surplus_alert_and_task(db, existing, actor=actor)
            db.commit()
    elif diff <= 0 and existing is not None and existing.status == REFUND_DUE:
        existing.is_active = False
        existing.updated_by = actor
        existing.updated_at = _now()
        existing.version = (existing.version or 1) + 1
        existing.notes = ((existing.notes or "") + "\nClosed: no SWIFT overpayment remains.").strip()
        close_surplus_alert_and_task(db, existing, actor=actor, cancelled=True)
        db.commit()


def create_supplier_refund_service(
    db: Session, schema: SupplierRefundCreate, actor: str = "System"
) -> SupplierRefundResponse:
    begin_write_tx(db)
    try:
        payload = schema.model_dump()
        payload["due_date"] = payload.get("due_date") or date.today()
        row = SupplierRefund(
            refund_code=next_yearly_code(db, SupplierRefund.refund_code, "REF", pad=3, acquire_lock=False),
            **payload,
            status=REFUND_DUE,
            created_by=actor,
            updated_by=actor,
        )
        db.add(row)
        db.flush()
        ensure_surplus_alert_and_task(db, row, actor=actor)
        db.commit()
        db.refresh(row)
    except Exception:
        db.rollback()
        raise

    _audit_refund(
        db,
        entity_id=row.refund_id,
        entity_code=row.refund_code,
        action="CREATE",
        actor=actor,
        new_data=_snapshot(row),
        summary=f"Created supplier refund {row.refund_code} ({row.amount} {row.currency})",
    )
    return _enrich(db, [row])[0]


def get_supplier_refund_service(db: Session, refund_id: int) -> SupplierRefundResponse:
    return _enrich(db, [_get_refund(db, refund_id)])[0]


def list_supplier_refunds_service(
    db: Session,
    import_file_id: Optional[int] = None,
    status_filter: Optional[str] = None,
) -> List[SupplierRefundResponse]:
    query = db.query(SupplierRefund).filter(SupplierRefund.is_active == True)
    if import_file_id is not None:
        query = query.filter(SupplierRefund.import_file_id == import_file_id)
    if status_filter:
        query = query.filter(SupplierRefund.status == status_filter.upper())
    items = query.order_by(SupplierRefund.refund_id.desc()).all()
    return _enrich(db, items)


def _raise_closed_conflict(current_row: SupplierRefund) -> None:
    if not current_row.is_active:
        raise not_found("مرتجع المورد", current_row.refund_id)
    if current_row.status == REFUND_CLOSED:
        raise sr_error(409, "SUPPLIER_REFUND_ALREADY_CLOSED", refund_code=current_row.refund_code)
    raise not_found("مرتجع المورد", current_row.refund_id)


_CLOSED_IMPORT_FILE_STATUSES = frozenset({
    "closed",
    "closed with pending items",
    "archived",
    "cancelled",
})


def _validate_attachment_path(candidate: Optional[str], *, refund_id: int) -> str:
    raw = (candidate or "").strip()
    if not raw:
        raise sr_error(422, "SUPPLIER_REFUND_ATTACHMENT_REQUIRED")
    upload_dir = _refund_upload_dir()
    refund_dir = (upload_dir / str(refund_id)).resolve()
    try:
        resolved = resolve_inside(upload_dir, raw)
    except ValueError as exc:
        raise sr_error(422, "SUPPLIER_REFUND_ATTACHMENT_INVALID") from exc
    if not resolved.is_relative_to(refund_dir):
        raise sr_error(422, "SUPPLIER_REFUND_ATTACHMENT_INVALID")
    if resolved.suffix.lower() not in REFUND_ATTACHMENT_EXTENSIONS:
        raise sr_error(422, "SUPPLIER_REFUND_ATTACHMENT_INVALID")
    if not resolved.is_file():
        raise sr_error(422, "SUPPLIER_REFUND_ATTACHMENT_INVALID")
    return resolved.relative_to(upload_dir.resolve()).as_posix()


def _validate_credit_note_link(db: Session, refund: SupplierRefund, invoice_id: Optional[int]) -> int:
    from modules.supplier_invoices.model import SupplierInvoice

    if invoice_id is None:
        raise sr_error(422, "SUPPLIER_REFUND_CREDIT_NOTE_REQUIRED")
    inv = (
        db.query(SupplierInvoice)
        .filter(
            SupplierInvoice.invoice_id == invoice_id,
            SupplierInvoice.is_active == True,
        )
        .first()
    )
    if inv is None:
        raise sr_error(422, "SUPPLIER_REFUND_CREDIT_NOTE_INVALID")
    if (inv.invoice_role or "").strip().upper() != "CREDIT_NOTE":
        raise sr_error(422, "SUPPLIER_REFUND_CREDIT_NOTE_INVALID")
    if (inv.approval_status or "").strip().upper() != "APPROVED":
        raise sr_error(422, "SUPPLIER_REFUND_CREDIT_NOTE_INVALID")
    if refund.supplier_id is None or inv.supplier_id is None or inv.supplier_id != refund.supplier_id:
        raise sr_error(422, "SUPPLIER_REFUND_CREDIT_NOTE_INVALID")
    if (inv.currency_code or "").strip().upper() != (refund.currency or "").strip().upper():
        raise sr_error(422, "SUPPLIER_REFUND_CREDIT_NOTE_INVALID")
    cn_total = round(float(inv.computed_total_fx or 0.0), 2)
    if cn_total <= 0.0:
        raise sr_error(422, "SUPPLIER_REFUND_CREDIT_NOTE_INVALID")
    already_allocated = (
        db.query(func.coalesce(func.sum(SupplierRefund.amount), 0.0))
        .filter(
            SupplierRefund.is_active == True,
            SupplierRefund.refund_id != refund.refund_id,
            SupplierRefund.credit_note_invoice_id == inv.invoice_id,
        )
        .scalar()
    )
    if round(float(already_allocated or 0.0) + float(refund.amount or 0.0), 2) > cn_total + 0.01:
        raise sr_error(422, "SUPPLIER_REFUND_CREDIT_NOTE_INVALID")
    return inv.invoice_id


def _validate_carry_forward_link(db: Session, refund: SupplierRefund, target_file_id: Optional[int]) -> int:
    if target_file_id is None:
        raise sr_error(422, "SUPPLIER_REFUND_CARRY_FORWARD_REQUIRED")
    if target_file_id == refund.import_file_id:
        raise sr_error(422, "SUPPLIER_REFUND_CARRY_FORWARD_INVALID")
    target_file = (
        db.query(ImportFile)
        .filter(
            ImportFile.import_file_id == target_file_id,
            ImportFile.is_active == True,
        )
        .first()
    )
    if target_file is None:
        raise sr_error(422, "SUPPLIER_REFUND_CARRY_FORWARD_INVALID")
    if (target_file.status or "").strip().lower() in _CLOSED_IMPORT_FILE_STATUSES:
        raise sr_error(422, "SUPPLIER_REFUND_CARRY_FORWARD_INVALID")
    if (
        refund.supplier_id is None
        or target_file.supplier_id is None
        or target_file.supplier_id != refund.supplier_id
    ):
        raise sr_error(422, "SUPPLIER_REFUND_CARRY_FORWARD_INVALID")
    return target_file.import_file_id


def request_supplier_refund_service(
    db: Session,
    refund_id: int,
    notes: Optional[str] = None,
    actor: str = "System",
    expected_version: Optional[int] = None,
) -> SupplierRefundResponse:
    begin_write_tx(db)
    try:
        item = _get_refund(db, refund_id)
        require_refund_status(item, frozenset({REFUND_DUE}), "request")
        old_snap = _snapshot(item)
        now = _now()
        today = date.today()
        values = {
            "status": REFUND_REQUESTED,
            "requested_date": today,
            "requested_by": actor,
            "notes": _append_note(item.notes, "REQUESTED", notes),
            "updated_by": actor,
            "updated_at": now,
        }
        cas_update(
            db,
            SupplierRefund,
            refund_id,
            values,
            expected_version=expected_version,
            extra_where=[SupplierRefund.is_active.is_(True), SupplierRefund.status == REFUND_DUE],
            entity_name="SupplierRefund",
            pk_column=SupplierRefund.refund_id,
            current_user_name=actor,
            on_predicate_mismatch=lambda row: require_refund_status(row, frozenset({REFUND_DUE}), "request"),
        )
        db.commit()
        refreshed = _get_refund(db, refund_id)
    except Exception:
        db.rollback()
        raise

    _audit_refund(
        db,
        entity_id=refund_id,
        entity_code=refreshed.refund_code,
        action="REQUEST",
        actor=actor,
        old_data=old_snap,
        new_data=_snapshot(refreshed),
        summary=f"Requested supplier refund {refreshed.refund_code}",
    )
    return _enrich(db, [refreshed])[0]


def receive_supplier_refund_service(
    db: Session,
    refund_id: int,
    payload: SupplierRefundReceiveUpdate,
    actor: str = "System",
) -> SupplierRefundResponse:
    begin_write_tx(db)
    try:
        item = _get_refund(db, refund_id)
        require_refund_status(item, frozenset({REFUND_DUE, REFUND_REQUESTED, REFUND_RECEIVED}), "receive")
        validate_received_amount(item, payload.received_amount)
        old_snap = _snapshot(item)
        now = _now()
        rec_date = payload.received_date or date.today()

        req_date = item.requested_date
        req_by = item.requested_by
        if item.status in (REFUND_DUE, REFUND_REQUESTED):
            if req_date is None:
                req_date = rec_date
            if req_by is None:
                req_by = actor

        # Recording receipt never auto-closes a refund (even if settlement_type is NULL or
        # payload.close_refund is True); closure requires D02 settlement proposal, evidence,
        # and finance approval with SoD via /approve-settlement.
        new_status = REFUND_RECEIVED
        closed_date = item.closed_date

        values = {
            "received_amount": payload.received_amount,
            "received_date": rec_date,
            "requested_date": req_date,
            "requested_by": req_by,
            "status": new_status,
            "closed_date": closed_date,
            "notes": _append_note(item.notes, new_status, payload.notes),
            "updated_by": actor,
            "updated_at": now,
        }
        cas_update(
            db,
            SupplierRefund,
            refund_id,
            values,
            expected_version=payload.expected_version,
            extra_where=[
                SupplierRefund.is_active.is_(True),
                SupplierRefund.status.in_((REFUND_DUE, REFUND_REQUESTED, REFUND_RECEIVED)),
            ],
            entity_name="SupplierRefund",
            pk_column=SupplierRefund.refund_id,
            current_user_name=actor,
            on_predicate_mismatch=lambda row: require_refund_status(
                row, frozenset({REFUND_DUE, REFUND_REQUESTED, REFUND_RECEIVED}), "receive"
            ),
        )
        db.commit()
        refreshed = _get_refund(db, refund_id)
    except Exception:
        db.rollback()
        raise

    _audit_refund(
        db,
        entity_id=refund_id,
        entity_code=refreshed.refund_code,
        action="RECEIVE",
        actor=actor,
        old_data=old_snap,
        new_data=_snapshot(refreshed),
        summary=f"Recorded received amount {payload.received_amount} {refreshed.currency} on {refreshed.refund_code}",
    )
    return _enrich(db, [refreshed])[0]


def close_supplier_refund_service(
    db: Session,
    refund_id: int,
    notes: Optional[str] = None,
    actor: str = "System",
    expected_version: Optional[int] = None,
) -> SupplierRefundResponse:
    begin_write_tx(db)
    try:
        item = _get_refund(db, refund_id)
        require_refund_status(item, frozenset({REFUND_RECEIVED}), "close")
        if not item.settlement_type:
            raise sr_error(422, "SUPPLIER_REFUND_SETTLEMENT_REQUIRED")
        if item.finance_approved_at is None:
            raise sr_error(422, "SUPPLIER_REFUND_APPROVAL_REQUIRED", refund_code=item.refund_code)
        old_snap = _snapshot(item)
        now = _now()
        values = {
            "status": REFUND_CLOSED,
            "closed_date": date.today(),
            "notes": _append_note(item.notes, "CLOSED", notes),
            "updated_by": actor,
            "updated_at": now,
        }
        cas_update(
            db,
            SupplierRefund,
            refund_id,
            values,
            expected_version=expected_version,
            extra_where=[SupplierRefund.is_active.is_(True), SupplierRefund.status == REFUND_RECEIVED],
            entity_name="SupplierRefund",
            pk_column=SupplierRefund.refund_id,
            current_user_name=actor,
            on_predicate_mismatch=lambda row: require_refund_status(row, frozenset({REFUND_RECEIVED}), "close"),
        )
        close_surplus_alert_and_task(db, item, actor=actor, cancelled=False)
        db.commit()
        refreshed = _get_refund(db, refund_id)
    except Exception:
        db.rollback()
        raise

    _audit_refund(
        db,
        entity_id=refund_id,
        entity_code=refreshed.refund_code,
        action="CLOSE",
        actor=actor,
        old_data=old_snap,
        new_data=_snapshot(refreshed),
        summary=f"Closed supplier refund {refreshed.refund_code}",
    )
    return _enrich(db, [refreshed])[0]


def upload_settlement_attachment_service(
    db: Session,
    refund_id: int,
    *,
    filename: Optional[str],
    content: bytes,
    actor: str,
    expected_version: Optional[int] = None,
) -> SupplierRefundResponse:
    try:
        safe_name = sanitize_filename(filename)
    except ValueError as exc:
        raise sr_error(422, "SUPPLIER_REFUND_ATTACHMENT_INVALID") from exc

    rel_path = f"{refund_id}/{uuid.uuid4().hex}_{safe_name}"
    upload_dir = _refund_upload_dir()
    try:
        target_path = resolve_safe_path(rel_path, upload_dir)
    except ValueError as exc:
        raise sr_error(422, "SUPPLIER_REFUND_ATTACHMENT_INVALID") from exc

    written_path: Optional[Path] = None
    previous_rel_path: Optional[str] = None
    had_proposal = False
    begin_write_tx(db)
    try:
        item = _get_refund(db, refund_id)
        if item.status == REFUND_CLOSED:
            raise sr_error(409, "SUPPLIER_REFUND_ALREADY_CLOSED", refund_code=item.refund_code)
        old_snap = _snapshot(item)
        previous_rel_path = item.settlement_attachment_path
        had_proposal = item.settlement_type is not None
        os.makedirs(target_path.parent, exist_ok=True)
        with open(target_path, "wb") as f:
            f.write(content)
        written_path = target_path

        now = _now()
        cas_update(
            db,
            SupplierRefund,
            refund_id,
            {
                "settlement_attachment_path": rel_path,
                "settlement_attachment_uploaded_by": actor,
                "updated_by": actor,
                "updated_at": now,
            },
            expected_version=expected_version,
            extra_where=[SupplierRefund.is_active.is_(True), SupplierRefund.status != REFUND_CLOSED],
            entity_name="SupplierRefund",
            pk_column=SupplierRefund.refund_id,
            current_user_name=actor,
            on_predicate_mismatch=_raise_closed_conflict,
        )
        db.commit()
        refreshed = _get_refund(db, refund_id)
    except Exception:
        db.rollback()
        if written_path is not None and written_path.exists():
            try:
                written_path.unlink()
            except OSError:
                logger.warning("Could not clean up orphaned refund attachment: %s", written_path)
        raise

    # Preserve previously proposed evidence on disk for auditability; only clean up pre-proposal drafts.
    if not had_proposal and previous_rel_path and previous_rel_path != rel_path:
        try:
            old_resolved = resolve_inside(upload_dir, previous_rel_path)
            refund_dir = (upload_dir / str(refund_id)).resolve()
            if old_resolved.is_relative_to(refund_dir) and old_resolved.is_file():
                old_resolved.unlink()
        except (ValueError, OSError):
            logger.warning("Could not remove superseded refund attachment: %s", previous_rel_path)

    _audit_refund(
        db,
        entity_id=refund_id,
        entity_code=refreshed.refund_code,
        action="UPLOAD_ATTACHMENT",
        actor=actor,
        old_data=old_snap,
        new_data=_snapshot(refreshed),
        summary=f"Uploaded settlement attachment {safe_name} for {refreshed.refund_code}",
    )
    return _enrich(db, [refreshed])[0]


def propose_settlement_service(
    db: Session,
    refund_id: int,
    payload: SupplierRefundProposeSettlementRequest,
    *,
    actor: str,
) -> SupplierRefundResponse:
    stype = validate_settlement_type(payload.settlement_type)
    begin_write_tx(db)
    try:
        item = _get_refund(db, refund_id)
        if item.status == REFUND_CLOSED:
            raise sr_error(409, "SUPPLIER_REFUND_ALREADY_CLOSED", refund_code=item.refund_code)

        att_candidate = (payload.settlement_attachment_path or "").strip() or (item.settlement_attachment_path or "").strip()
        att_path = _validate_attachment_path(att_candidate, refund_id=refund_id)

        cn_id: Optional[int] = None
        cf_id: Optional[int] = None
        if stype == SETTLEMENT_CREDIT_NOTE:
            cn_id = _validate_credit_note_link(db, item, payload.credit_note_invoice_id)
        elif stype == SETTLEMENT_CARRY_FORWARD:
            cf_id = _validate_carry_forward_link(db, item, payload.carried_to_import_file_id)

        old_snap = _snapshot(item)
        now = _now()
        values = {
            "settlement_type": stype,
            "settlement_attachment_path": att_path,
            "credit_note_invoice_id": cn_id,
            "carried_to_import_file_id": cf_id,
            "settlement_proposed_by": actor,
            "settlement_proposed_at": now,
            "finance_approved_by": None,
            "finance_approved_at": None,
            "notes": _append_note(item.notes, f"PROPOSED:{stype}", payload.notes),
            "updated_by": actor,
            "updated_at": now,
        }
        cas_update(
            db,
            SupplierRefund,
            refund_id,
            values,
            expected_version=payload.expected_version,
            extra_where=[SupplierRefund.is_active.is_(True), SupplierRefund.status != REFUND_CLOSED],
            entity_name="SupplierRefund",
            pk_column=SupplierRefund.refund_id,
            current_user_name=actor,
            on_predicate_mismatch=_raise_closed_conflict,
        )
        db.commit()
        refreshed = _get_refund(db, refund_id)
    except Exception:
        db.rollback()
        raise

    _audit_refund(
        db,
        entity_id=refund_id,
        entity_code=refreshed.refund_code,
        action="PROPOSE_SETTLEMENT",
        actor=actor,
        old_data=old_snap,
        new_data=_snapshot(refreshed),
        summary=f"Proposed {stype} settlement for {refreshed.refund_code}",
    )
    return _enrich(db, [refreshed])[0]


def approve_settlement_service(
    db: Session,
    refund_id: int,
    payload: Optional[SupplierRefundApproveSettlementRequest] = None,
    *,
    actor: str,
) -> SupplierRefundResponse:
    begin_write_tx(db)
    try:
        item = _get_refund(db, refund_id)
        if item.status == REFUND_CLOSED:
            raise sr_error(409, "SUPPLIER_REFUND_ALREADY_CLOSED", refund_code=item.refund_code)
        if not item.settlement_type:
            raise sr_error(422, "SUPPLIER_REFUND_SETTLEMENT_REQUIRED")
        _validate_attachment_path(item.settlement_attachment_path, refund_id=refund_id)

        if item.settlement_type == SETTLEMENT_CREDIT_NOTE:
            _validate_credit_note_link(db, item, item.credit_note_invoice_id)
        elif item.settlement_type == SETTLEMENT_CARRY_FORWARD:
            _validate_carry_forward_link(db, item, item.carried_to_import_file_id)

        actor_norm = (actor or "").strip().casefold()
        has_proposer = bool((item.settlement_proposed_by or "").strip())
        proposer_actors = {
            (u or "").strip().casefold()
            for u in (
                item.settlement_proposed_by,
                item.settlement_attachment_uploaded_by,
                item.requested_by,
                item.created_by,
                None if has_proposer else item.updated_by,
            )
            if u and u.strip()
        }
        if not actor_norm or actor_norm in proposer_actors:
            raise sr_error(403, "SUPPLIER_REFUND_APPROVAL_SOD_VIOLATION")

        values: Dict[str, Any] = {}
        if item.settlement_type == SETTLEMENT_REFUND:
            supplied_amount = payload.received_amount if payload else None
            effective_received = supplied_amount if supplied_amount is not None else item.received_amount
            if effective_received is None or float(effective_received) <= 0.0:
                raise sr_error(422, "SUPPLIER_REFUND_RECEIVED_AMOUNT_REQUIRED")
            validate_received_amount(item, float(effective_received))
            if supplied_amount is not None:
                values["received_amount"] = float(supplied_amount)
                values["received_date"] = (payload.received_date if payload else None) or item.received_date or date.today()
            elif payload is not None and payload.received_date is not None:
                values["received_date"] = payload.received_date

        old_snap = _snapshot(item)
        now = _now()
        values.update(
            {
                "finance_approved_by": actor,
                "finance_approved_at": now,
                "status": REFUND_CLOSED,
                "closed_date": date.today(),
                "notes": _append_note(item.notes, "APPROVED", payload.notes if payload else None),
                "updated_by": actor,
                "updated_at": now,
            }
        )
        cas_update(
            db,
            SupplierRefund,
            refund_id,
            values,
            expected_version=payload.expected_version if payload else None,
            extra_where=[SupplierRefund.is_active.is_(True), SupplierRefund.status != REFUND_CLOSED],
            entity_name="SupplierRefund",
            pk_column=SupplierRefund.refund_id,
            current_user_name=actor,
            on_predicate_mismatch=_raise_closed_conflict,
        )
        close_surplus_alert_and_task(db, item, actor=actor, cancelled=False)
        db.commit()
        refreshed = _get_refund(db, refund_id)
    except Exception:
        db.rollback()
        raise

    _audit_refund(
        db,
        entity_id=refund_id,
        entity_code=refreshed.refund_code,
        action="APPROVE_SETTLEMENT",
        actor=actor,
        old_data=old_snap,
        new_data=_snapshot(refreshed),
        summary=f"Finance approved {refreshed.settlement_type} settlement and closed {refreshed.refund_code}",
    )
    return _enrich(db, [refreshed])[0]


def summary_for_file(db: Session, import_file_id: int) -> Dict[str, Any]:
    items = (
        db.query(SupplierRefund)
        .filter(
            SupplierRefund.import_file_id == import_file_id,
            SupplierRefund.is_active == True,
        )
        .all()
    )
    open_items = [
        i
        for i in items
        if (i.status or "").strip().upper() in (REFUND_DUE, REFUND_REQUESTED, "PENDING")
        or (
            (i.status or "").strip().upper() == REFUND_RECEIVED
            and (not str(i.settlement_type or "").strip() or i.finance_approved_at is None)
        )
        or (
            (i.status or "").strip().upper() == REFUND_CLOSED
            and str(i.settlement_type or "").strip().upper() == SETTLEMENT_REFUND
            and i.finance_approved_at is None
        )
    ]
    by_currency: Dict[str, float] = {}
    for i in open_items:
        by_currency[i.currency] = round(by_currency.get(i.currency, 0.0) + float(i.amount or 0.0), 2)
    return {
        "total_count": len(items),
        "open_count": len(open_items),
        "open_amount_by_currency": by_currency,
        "items": [
            {
                "refund_id": i.refund_id,
                "refund_code": i.refund_code,
                "amount": i.amount,
                "currency": i.currency,
                "swift_reference_no": i.swift_reference_no,
                "bank_name": i.bank_name,
                "status": i.status,
                "due_date": i.due_date.isoformat() if i.due_date else None,
                "received_amount": i.received_amount,
                "received_date": i.received_date.isoformat() if i.received_date else None,
                "settlement_type": i.settlement_type,
                "finance_approved_by": i.finance_approved_by,
                "finance_approved_at": i.finance_approved_at.isoformat() if i.finance_approved_at else None,
                "alert_notification_id": i.alert_notification_id,
                "smart_task_id": i.smart_task_id,
            }
            for i in items
        ],
    }
