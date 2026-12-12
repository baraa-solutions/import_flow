"""
Supplier Refund Service (W1.1 / G-09).
"""

import logging
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from modules.common.sequence_generator import next_yearly_code
from modules.common.validators import not_found
from modules.import_files.repository import codes_by_ids
from modules.supplier_refunds.model import SupplierRefund
from modules.supplier_refunds.schemas import (
    SupplierRefundCreate,
    SupplierRefundReceiveUpdate,
    SupplierRefundResponse,
)
from modules.supplier_refunds.validators import (
    REFUND_CLOSED,
    REFUND_DUE,
    REFUND_RECEIVED,
    REFUND_REQUESTED,
    require_refund_status,
    validate_received_amount,
)

logger = logging.getLogger(__name__)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _get_refund(db: Session, refund_id: int) -> SupplierRefund:
    item = db.query(SupplierRefund).filter(
        SupplierRefund.refund_id == refund_id,
        SupplierRefund.is_active == True,
    ).first()
    if item is None:
        raise not_found("مرتجع المورد", refund_id)
    return item


def _enrich(db: Session, items: List[SupplierRefund]) -> List[SupplierRefundResponse]:
    codes = codes_by_ids(db, [i.import_file_id for i in items])
    out: List[SupplierRefundResponse] = []
    for item in items:
        res = SupplierRefundResponse.model_validate(item)
        res.import_file_code = codes.get(item.import_file_id)
        out.append(res)
    return out


def _resolve_executing_bank(db: Session, payments: List[Any]) -> tuple[Optional[int], Optional[str]]:
    import re
    from modules.external_service_providers.model import ExternalServiceProvider

    exec_bank_name: Optional[str] = None
    for p in payments:
        if p.swift_reconciliation_notes:
            m = re.search(r"Executing bank in Egypt:\s*([^\(]+)", p.swift_reconciliation_notes, re.IGNORECASE)
            if m and m.group(1).strip():
                exec_bank_name = m.group(1).strip()
                break
    if exec_bank_name:
        bank = db.query(ExternalServiceProvider).filter(
            ExternalServiceProvider.partner_type == "Bank",
            ExternalServiceProvider.partner_name.ilike(f"%{exec_bank_name}%"),
            ExternalServiceProvider.is_active == True,
        ).first()
        if bank:
            return bank.provider_id, bank.partner_name
        return None, exec_bank_name
    return None, None


def sync_supplier_refund_for_file(db: Session, import_file_id: Optional[int], actor: str = "System") -> None:
    """Creates or updates a DUE SupplierRefund when recorded SWIFT transfers exceed the final invoice total."""
    if not import_file_id:
        return
    from modules.import_documentation.banking_document_service import get_file_invoice_swift_comparison
    from modules.import_documentation.model import POPackingReconciliationSession
    from modules.financial_approval.model import PaymentRequestSession
    from modules.import_files.model import ImportFile

    comparison = get_file_invoice_swift_comparison(db, import_file_id)
    if comparison is None or not comparison["has_swift_record"]:
        return

    swift_refs: List[str] = comparison["swift_references"]
    if not swift_refs and comparison["total_swift_transferred_amount"] <= 0:
        return

    diff = comparison["comparison"]["difference_amount"]
    currency = comparison["currency"]
    imp = db.query(ImportFile).filter(ImportFile.import_file_id == import_file_id).first()
    session = db.query(POPackingReconciliationSession).filter(
        POPackingReconciliationSession.import_file_id == import_file_id,
        POPackingReconciliationSession.is_active == True,
    ).first()
    payments = db.query(PaymentRequestSession).filter(
        PaymentRequestSession.import_file_id == import_file_id,
        PaymentRequestSession.is_active == True,
    ).all()
    bank_id, bank_name = _resolve_executing_bank(db, payments)
    primary_ref = swift_refs[0] if swift_refs else f"SWIFT-IMP-{import_file_id}"

    existing = db.query(SupplierRefund).filter(
        SupplierRefund.import_file_id == import_file_id,
        SupplierRefund.swift_reference_no == primary_ref,
        SupplierRefund.is_active == True,
    ).first()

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
            db.commit()
        elif existing.status in (REFUND_DUE, REFUND_REQUESTED):
            existing.amount = diff
            existing.currency = currency
            existing.bank_id = bank_id
            existing.bank_name = bank_name
            existing.updated_by = actor
            existing.updated_at = _now()
            existing.version = (existing.version or 1) + 1
            db.commit()
    elif diff <= 0 and existing is not None and existing.status == REFUND_DUE:
        existing.is_active = False
        existing.updated_by = actor
        existing.updated_at = _now()
        existing.notes = ((existing.notes or "") + "\nClosed: no SWIFT overpayment remains.").strip()
        db.commit()


def create_supplier_refund_service(
    db: Session, schema: SupplierRefundCreate, actor: str = "System"
) -> SupplierRefundResponse:
    row = SupplierRefund(
        refund_code=next_yearly_code(db, SupplierRefund.refund_code, "REF", pad=3, acquire_lock=False),
        **schema.model_dump(),
        due_date=schema.due_date or date.today(),
        status=REFUND_DUE,
        created_by=actor,
        updated_by=actor,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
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


def request_supplier_refund_service(
    db: Session, refund_id: int, notes: Optional[str] = None, actor: str = "System"
) -> SupplierRefundResponse:
    item = _get_refund(db, refund_id)
    require_refund_status(item, frozenset({REFUND_DUE}), "request")
    item.status = REFUND_REQUESTED
    item.requested_date = date.today()
    item.requested_by = actor
    if notes:
        item.notes = f"{item.notes}\n[REQUESTED] {notes}".strip() if item.notes else f"[REQUESTED] {notes}"
    item.updated_by = actor
    item.updated_at = _now()
    item.version = (item.version or 1) + 1
    db.commit()
    db.refresh(item)
    return _enrich(db, [item])[0]


def receive_supplier_refund_service(
    db: Session, refund_id: int, payload: SupplierRefundReceiveUpdate, actor: str = "System"
) -> SupplierRefundResponse:
    item = _get_refund(db, refund_id)
    require_refund_status(item, frozenset({REFUND_DUE, REFUND_REQUESTED, REFUND_RECEIVED}), "receive")
    validate_received_amount(item, payload.received_amount)
    item.received_amount = payload.received_amount
    item.received_date = payload.received_date or date.today()
    if item.status in (REFUND_DUE, REFUND_REQUESTED):
        if item.requested_date is None:
            item.requested_date = item.received_date
        if item.requested_by is None:
            item.requested_by = actor
    item.status = REFUND_RECEIVED
    if payload.close_refund or payload.received_amount >= float(item.amount or 0.0):
        item.status = REFUND_CLOSED
        item.closed_date = item.received_date
    if payload.notes:
        item.notes = f"{item.notes}\n[{item.status}] {payload.notes}".strip() if item.notes else f"[{item.status}] {payload.notes}"
    item.updated_by = actor
    item.updated_at = _now()
    item.version = (item.version or 1) + 1
    db.commit()
    db.refresh(item)
    return _enrich(db, [item])[0]


def close_supplier_refund_service(
    db: Session, refund_id: int, notes: Optional[str] = None, actor: str = "System"
) -> SupplierRefundResponse:
    item = _get_refund(db, refund_id)
    require_refund_status(item, frozenset({REFUND_RECEIVED}), "close")
    item.status = REFUND_CLOSED
    item.closed_date = date.today()
    if notes:
        item.notes = f"{item.notes}\n[CLOSED] {notes}".strip() if item.notes else f"[CLOSED] {notes}"
    item.updated_by = actor
    item.updated_at = _now()
    item.version = (item.version or 1) + 1
    db.commit()
    db.refresh(item)
    return _enrich(db, [item])[0]


def summary_for_file(db: Session, import_file_id: int) -> Dict[str, Any]:
    items = db.query(SupplierRefund).filter(
        SupplierRefund.import_file_id == import_file_id,
        SupplierRefund.is_active == True,
    ).all()
    open_items = [i for i in items if i.status in (REFUND_DUE, REFUND_REQUESTED)]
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
            }
            for i in items
        ],
    }
