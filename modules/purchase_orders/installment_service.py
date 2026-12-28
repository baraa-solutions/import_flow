"""PO Payment Installments Engine, Event-Linked Due-Date Resolver & PO Integration (D01)."""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Optional, Sequence, Tuple

from fastapi import status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from modules.audit_logs.model import AuditLog
from modules.common import enum_codes
from modules.common.concurrency import ConcurrencyConflictException, begin_write_tx, cas_update
from modules.common.errors import CodedHTTPException
from modules.common.validators import not_found
from modules.currencies.model import Currency
from modules.financial_approval.model import PaymentRequestSession
from modules.import_files.model import ImportFile
from modules.notifications.model import SystemNotification
from modules.purchase_orders.installment_schemas import (
    INSTALLMENT_TRIGGER_EVENTS,
    POInstallmentCreate,
    POInstallmentListResponse,
    POInstallmentOverdueListResponse,
    POInstallmentRecordPaymentRequest,
    POInstallmentResponse,
    POInstallmentScheduleReplace,
    POInstallmentSummary,
    POInstallmentUpdate,
    POInstallmentWaiveRequest,
)
from modules.purchase_orders.model import POPaymentInstallment, POShipmentAllocation, PurchaseOrder

_CENT = Decimal("0.01")
_HUNDRED = Decimal("100")
_TOLERANCE = Decimal("0.01")
_NON_EDITABLE_PO_STATUSES = frozenset({"CANCELLED", "CLOSED"})
_VALID_PAYMENT_REQUEST_STATUSES = frozenset({"APPROVED", "PAID"})


def _q2(value: Any) -> Decimal:
    """Quantize a numeric value to 2 decimal places using ROUND_HALF_UP."""
    if value is None:
        return Decimal("0.00")
    return Decimal(str(value)).quantize(_CENT, rounding=ROUND_HALF_UP)


def _to_date(value: Any) -> Optional[date]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        text_val = value.strip()[:10]
        if not text_val:
            return None
        try:
            return date.fromisoformat(text_val)
        except ValueError:
            return None
    return None


def _po_status_code(po: PurchaseOrder) -> str:
    return (enum_codes.normalize(enum_codes.PO_STATUS, po.status) or po.status or "").strip().upper()


def _po_currency_code(db: Session, po: PurchaseOrder) -> str:
    if (
        po.currency is not None
        and po.currency.currency_id == po.currency_id
        and po.currency.currency_code
    ):
        return po.currency.currency_code.strip().upper()
    if po.currency_id:
        curr = db.query(Currency).filter(Currency.currency_id == po.currency_id).first()
        if curr and curr.currency_code:
            return curr.currency_code.strip().upper()
    return "USD"


def _linked_import_file_ids(db: Session, po: PurchaseOrder) -> List[int]:
    """Collect active/linked import_file_id values for a PO across all 3 linkage paths."""
    ids = set()
    if po.import_file_id:
        ids.add(int(po.import_file_id))

    alloc_rows = (
        db.query(POShipmentAllocation.import_file_id)
        .filter(
            POShipmentAllocation.po_id == po.po_id,
            POShipmentAllocation.import_file_id.isnot(None),
            or_(
                POShipmentAllocation.status.is_(None),
                ~func.upper(POShipmentAllocation.status).in_(["CANCELLED"]),
            ),
        )
        .all()
    )
    for (fid,) in alloc_rows:
        if fid:
            ids.add(int(fid))

    file_rows = (
        db.query(ImportFile.import_file_id, ImportFile.po_ids)
        .filter(ImportFile.is_active.is_(True), ImportFile.po_ids.isnot(None))
        .all()
    )
    for fid, po_ids in file_rows:
        if isinstance(po_ids, list) and po.po_id in po_ids:
            ids.add(int(fid))

    if not ids:
        return []
    active_ids = (
        db.query(ImportFile.import_file_id)
        .filter(ImportFile.import_file_id.in_(sorted(ids)), ImportFile.is_active.is_(True))
        .all()
    )
    return sorted(int(r[0]) for r in active_ids)


def resolve_trigger_date(
    db: Session,
    po: PurchaseOrder,
    trigger_event: str,
    fixed_due_date: Optional[date] = None,
) -> Optional[date]:
    """Resolve the authoritative base event date for an installment trigger, or None if unavailable."""
    event = (trigger_event or "").strip().upper()
    if event == "PO_CONFIRMED":
        return _to_date(po.confirmed_at)

    if event == "CUSTOM_DATE":
        return _to_date(fixed_due_date)

    file_ids = _linked_import_file_ids(db, po)

    if event == "BILL_OF_LADING":
        from modules.freight_booking.model import ShipmentBooking
        from modules.import_documentation.model import DraftBLReviewSession

        bl_filter = DraftBLReviewSession.po_id == po.po_id
        if file_ids:
            bl_filter = or_(
                DraftBLReviewSession.po_id == po.po_id,
                DraftBLReviewSession.import_file_id.in_(file_ids),
            )
        bl_sessions = (
            db.query(DraftBLReviewSession)
            .filter(
                DraftBLReviewSession.is_active.is_(True),
                or_(
                    DraftBLReviewSession.status.is_(None),
                    ~func.upper(DraftBLReviewSession.status).in_(["REJECTED", "CANCELLED"]),
                ),
                bl_filter,
            )
            .order_by(DraftBLReviewSession.bl_review_id.desc())
            .all()
        )
        for sess in bl_sessions:
            dt = _to_date(sess.bl_issue_date) or _to_date(sess.shipped_on_board_date)
            if dt is not None:
                return dt

        if file_ids:
            bookings = (
                db.query(ShipmentBooking)
                .filter(
                    ShipmentBooking.is_active.is_(True),
                    ShipmentBooking.import_file_id.in_(file_ids),
                    or_(
                        ShipmentBooking.status.is_(None),
                        ~func.upper(ShipmentBooking.status).in_(["CANCELLED"]),
                    ),
                )
                .order_by(ShipmentBooking.booking_id.desc())
                .all()
            )
            for bkg in bookings:
                dt = _to_date(bkg.shipped_on_board_date) or _to_date(bkg.atd)
                if dt is not None:
                    return dt
        return None

    if event == "ARRIVAL":
        if not file_ids:
            return None
        from modules.air_freight.model import AirShipmentRecord
        from modules.customs_clearance.model import CustomsClearanceRecord
        from modules.freight_booking.model import ShipmentBooking, ShipmentEtaTrackingLog

        bookings = (
            db.query(ShipmentBooking)
            .filter(
                ShipmentBooking.is_active.is_(True),
                ShipmentBooking.import_file_id.in_(file_ids),
                or_(
                    ShipmentBooking.status.is_(None),
                    ~func.upper(ShipmentBooking.status).in_(["CANCELLED"]),
                ),
            )
            .order_by(ShipmentBooking.booking_id.desc())
            .all()
        )
        for bkg in bookings:
            dt = _to_date(bkg.ata)
            if dt is not None:
                return dt

        eta_logs = (
            db.query(ShipmentEtaTrackingLog)
            .outerjoin(ShipmentBooking, ShipmentEtaTrackingLog.booking_id == ShipmentBooking.booking_id)
            .filter(
                ShipmentEtaTrackingLog.import_file_id.in_(file_ids),
                ShipmentEtaTrackingLog.is_ata_confirmed.is_(True),
                ShipmentEtaTrackingLog.confirmed_ata.isnot(None),
                or_(
                    ShipmentBooking.booking_id.is_(None),
                    (
                        ShipmentBooking.is_active.is_(True)
                        & or_(
                            ShipmentBooking.status.is_(None),
                            ~func.upper(ShipmentBooking.status).in_(["CANCELLED"]),
                        )
                    ),
                ),
            )
            .order_by(ShipmentEtaTrackingLog.confirmed_ata.desc(), ShipmentEtaTrackingLog.log_id.desc())
            .all()
        )
        for log in eta_logs:
            dt = _to_date(log.confirmed_ata)
            if dt is not None:
                return dt

        clearance_rows = (
            db.query(CustomsClearanceRecord)
            .filter(
                CustomsClearanceRecord.is_active.is_(True),
                CustomsClearanceRecord.import_file_id.in_(file_ids),
                CustomsClearanceRecord.port_arrival_date.isnot(None),
                or_(
                    CustomsClearanceRecord.status.is_(None),
                    ~func.upper(CustomsClearanceRecord.status).in_(["CANCELLED"]),
                ),
            )
            .order_by(CustomsClearanceRecord.customs_clearance_id.desc())
            .all()
        )
        for rec in clearance_rows:
            dt = _to_date(rec.port_arrival_date)
            if dt is not None:
                return dt

        air_rows = (
            db.query(AirShipmentRecord)
            .filter(
                AirShipmentRecord.is_active.is_(True),
                AirShipmentRecord.import_file_id.in_(file_ids),
                AirShipmentRecord.arrival_date.isnot(None),
            )
            .order_by(AirShipmentRecord.air_record_id.desc())
            .all()
        )
        for air in air_rows:
            dt = _to_date(air.arrival_date)
            if dt is not None:
                return dt
        return None

    return None


def compute_due_date(
    db: Session,
    po: PurchaseOrder,
    trigger_event: str,
    due_days: int,
    fixed_due_date: Optional[date] = None,
) -> Optional[date]:
    base_date = resolve_trigger_date(db, po, trigger_event, fixed_due_date)
    if base_date is None:
        return None
    return base_date + timedelta(days=int(due_days or 0))


def _validate_trigger_and_dates(
    trigger_event: str,
    fixed_due_date: Optional[date],
) -> None:
    if trigger_event not in INSTALLMENT_TRIGGER_EVENTS:
        raise CodedHTTPException(
            422,
            "PO_INSTALLMENT_INVALID_TRIGGER_EVENT",
            f"حدث استحقاق القسط '{trigger_event}' غير مدعوم.",
            trigger_event=trigger_event,
        )
    if trigger_event == "CUSTOM_DATE" and fixed_due_date is None:
        raise CodedHTTPException(
            422,
            "PO_INSTALLMENT_CUSTOM_DATE_REQUIRED",
            "يجب إدخال تاريخ استحقاق محدد عند اختيار CUSTOM_DATE.",
        )
    if trigger_event != "CUSTOM_DATE" and fixed_due_date is not None:
        raise CodedHTTPException(
            422,
            "PO_INSTALLMENT_CUSTOM_DATE_FORBIDDEN",
            "لا يُسمح بإدخال تاريخ استحقاق ثابت إلا مع حدث CUSTOM_DATE.",
        )


def _snapshot(inst: POPaymentInstallment) -> Dict[str, Any]:
    return {
        "installment_id": inst.installment_id,
        "po_id": inst.po_id,
        "sequence_no": inst.sequence_no,
        "label": inst.label,
        "percentage": float(inst.percentage or 0),
        "amount_fx": float(inst.amount_fx or 0),
        "paid_amount_fx": float(inst.paid_amount_fx or 0),
        "currency_code": inst.currency_code,
        "trigger_event": inst.trigger_event,
        "due_days": inst.due_days,
        "fixed_due_date": inst.fixed_due_date.isoformat() if inst.fixed_due_date else None,
        "computed_due_date": inst.computed_due_date.isoformat() if inst.computed_due_date else None,
        "status": inst.status,
        "payment_request_id": inst.payment_request_id,
        "is_active": inst.is_active,
        "version": inst.version,
    }


def _add_audit(
    db: Session,
    *,
    entity_id: int,
    entity_code: str,
    action: str,
    actor: str,
    summary: str,
    old_data: Optional[Dict[str, Any]] = None,
    new_data: Optional[Dict[str, Any]] = None,
) -> None:
    db.add(
        AuditLog(
            entity_type="POPaymentInstallment",
            entity_id=entity_id,
            entity_code=entity_code,
            action=action,
            changes_summary=summary,
            old_values=json.dumps(old_data, default=str) if old_data is not None else None,
            new_values=json.dumps(new_data, default=str) if new_data is not None else None,
            performed_by=actor,
        )
    )


def _mark_overdue_alerts_read(db: Session, installment_id: int) -> None:
    now = datetime.now(timezone.utc)
    alerts = (
        db.query(SystemNotification)
        .filter(
            SystemNotification.entity_type == "POPaymentInstallment",
            SystemNotification.entity_id == installment_id,
            SystemNotification.category == "PO_INSTALLMENT_OVERDUE",
            SystemNotification.is_read.is_(False),
        )
        .all()
    )
    for alert in alerts:
        alert.is_read = True
        alert.updated_at = now


def clear_overdue_alerts_for_po(db: Session, po_id: int) -> None:
    """Mark unread overdue alerts read for all installments of a closed/cancelled/deleted PO."""
    inst_ids = [
        row[0]
        for row in db.query(POPaymentInstallment.installment_id)
        .filter(POPaymentInstallment.po_id == po_id)
        .all()
    ]
    for inst_id in inst_ids:
        _mark_overdue_alerts_read(db, inst_id)


def _derive_payment_status(amount_fx: Decimal, paid_amount_fx: Decimal, current_status: str) -> str:
    if current_status == "WAIVED":
        return "WAIVED"
    if paid_amount_fx <= Decimal("0.00"):
        return "PENDING"
    if paid_amount_fx >= amount_fx - _TOLERANCE:
        return "PAID"
    return "PARTIALLY_PAID"


def recompute_installments_for_po(
    db: Session,
    po: PurchaseOrder,
    *,
    actor: Optional[str] = None,
    total_changed: bool = True,
    sync_due_dates: bool = True,
) -> None:
    """Sync installment amounts and/or event-linked due dates when the parent PO changes (no commit)."""
    installments = (
        db.query(POPaymentInstallment)
        .filter(POPaymentInstallment.po_id == po.po_id, POPaymentInstallment.is_active.is_(True))
        .order_by(POPaymentInstallment.sequence_no.asc(), POPaymentInstallment.installment_id.asc())
        .all()
    )
    if not installments:
        return

    new_total = _q2(po.total_amount_fob or 0)
    currency_code = _po_currency_code(db, po)

    if total_changed:
        total_paid = sum((_q2(inst.paid_amount_fx) for inst in installments), Decimal("0.00"))
        if new_total < total_paid - _TOLERANCE:
            raise CodedHTTPException(
                422,
                "PO_INSTALLMENT_TOTAL_BELOW_PAID",
                f"إجمالي أمر الشراء الجديد ({new_total} {currency_code}) أقل من إجمالي الأقساط المسددة ({total_paid} {currency_code}).",
                new_total_amount=float(new_total),
                paid_amount=float(total_paid),
                currency_code=currency_code,
            )

    now = datetime.now(timezone.utc)
    for inst in installments:
        if total_changed and inst.status != "WAIVED":
            pct = _q2(inst.percentage)
            new_amount = _q2(new_total * pct / _HUNDRED)
            paid = _q2(inst.paid_amount_fx)
            inst.amount_fx = new_amount
            inst.currency_code = currency_code
            inst.status = _derive_payment_status(new_amount, paid, inst.status)
            inst.updated_at = now
            if actor:
                inst.updated_by = actor
        if sync_due_dates:
            inst.computed_due_date = compute_due_date(
                db, po, inst.trigger_event, inst.due_days, inst.fixed_due_date
            )
            inst.updated_at = now
            if actor:
                inst.updated_by = actor
    db.flush()


def assert_po_deletable_installments(db: Session, po: PurchaseOrder) -> None:
    """Block PO soft-delete when any active installment has payments or a linked payment request."""
    has_protected = (
        db.query(POPaymentInstallment.installment_id)
        .filter(
            POPaymentInstallment.po_id == po.po_id,
            POPaymentInstallment.is_active.is_(True),
            or_(
                POPaymentInstallment.paid_amount_fx > 0,
                POPaymentInstallment.payment_request_id.isnot(None),
                POPaymentInstallment.status.in_(("PAID", "PARTIALLY_PAID")),
            ),
        )
        .first()
        is not None
    )
    if has_protected:
        raise CodedHTTPException(
            status.HTTP_409_CONFLICT,
            "PO_HAS_INSTALLMENT_PAYMENTS",
            f"لا يمكن حذف أمر الشراء '{po.po_number}' لوجود أقساط مسددة أو مرتبطة بطلبات صرف.",
            po_number=po.po_number,
        )


def _has_open_balance(inst: POPaymentInstallment) -> bool:
    if inst.status == "WAIVED":
        return False
    remaining = _q2(inst.amount_fx) - _q2(inst.paid_amount_fx)
    return remaining > _TOLERANCE


def open_installments_for_po_ids(db: Session, po_ids: Sequence[int]) -> List[POPaymentInstallment]:
    """Return active unwaived installments with open balance (> 0.01) for the given PO IDs."""
    if not po_ids:
        return []
    rows = (
        db.query(POPaymentInstallment)
        .filter(
            POPaymentInstallment.po_id.in_(list(po_ids)),
            POPaymentInstallment.is_active.is_(True),
            POPaymentInstallment.status != "WAIVED",
        )
        .order_by(POPaymentInstallment.po_id.asc(), POPaymentInstallment.sequence_no.asc())
        .all()
    )
    return [row for row in rows if _has_open_balance(row)]


class POInstallmentService:
    def __init__(self, db: Session):
        self.db = db

    def _get_po_or_404(self, po_id: int, *, require_editable: bool = False) -> PurchaseOrder:
        po = (
            self.db.query(PurchaseOrder)
            .filter(PurchaseOrder.po_id == po_id, PurchaseOrder.is_active.is_(True))
            .first()
        )
        if po is None:
            raise not_found("أمر الشراء", po_id)
        if require_editable:
            po_status = _po_status_code(po)
            if po_status in _NON_EDITABLE_PO_STATUSES:
                raise CodedHTTPException(
                    status.HTTP_409_CONFLICT,
                    "PO_INSTALLMENT_PO_NOT_EDITABLE",
                    f"لا يمكن تعديل الأقساط لأن أمر الشراء '{po.po_number}' في حالة '{po_status}'.",
                    po_number=po.po_number,
                    status=po_status,
                )
        return po

    def _get_installment_or_404(self, installment_id: int) -> POPaymentInstallment:
        inst = (
            self.db.query(POPaymentInstallment)
            .filter(
                POPaymentInstallment.installment_id == installment_id,
                POPaymentInstallment.is_active.is_(True),
            )
            .first()
        )
        if inst is None:
            raise CodedHTTPException(
                status.HTTP_404_NOT_FOUND,
                "PO_INSTALLMENT_NOT_FOUND",
                f"القسط رقم {installment_id} غير موجود أو محذوف.",
                installment_id=installment_id,
            )
        return inst

    def _to_response(
        self,
        inst: POPaymentInstallment,
        po: PurchaseOrder,
        *,
        today: Optional[date] = None,
    ) -> POInstallmentResponse:
        ref_today = today or date.today()
        amt = _q2(inst.amount_fx)
        paid = _q2(inst.paid_amount_fx)
        remaining = max(Decimal("0.00"), amt - paid)
        live_due = compute_due_date(
            self.db, po, inst.trigger_event, inst.due_days, inst.fixed_due_date
        )
        is_overdue = (
            inst.status in ("PENDING", "PARTIALLY_PAID")
            and remaining > _TOLERANCE
            and live_due is not None
            and live_due < ref_today
        )
        days_overdue = (ref_today - live_due).days if is_overdue and live_due is not None else 0

        return POInstallmentResponse(
            installment_id=inst.installment_id,
            po_id=inst.po_id,
            po_number=po.po_number,
            sequence_no=inst.sequence_no,
            label=inst.label,
            percentage=float(_q2(inst.percentage)),
            amount_fx=float(amt),
            paid_amount_fx=float(paid),
            remaining_amount_fx=float(remaining),
            currency_code=inst.currency_code,
            trigger_event=inst.trigger_event,
            due_days=int(inst.due_days or 0),
            fixed_due_date=inst.fixed_due_date,
            computed_due_date=live_due,
            is_overdue=is_overdue,
            days_overdue=days_overdue,
            status=inst.status,
            payment_request_id=inst.payment_request_id,
            paid_at=inst.paid_at,
            notes=inst.notes,
            version=int(inst.version or 1),
            is_active=bool(inst.is_active),
            created_at=inst.created_at,
            created_by=inst.created_by,
            updated_at=inst.updated_at,
            updated_by=inst.updated_by,
        )

    def _active_installments(self, po_id: int) -> List[POPaymentInstallment]:
        return (
            self.db.query(POPaymentInstallment)
            .filter(POPaymentInstallment.po_id == po_id, POPaymentInstallment.is_active.is_(True))
            .order_by(POPaymentInstallment.sequence_no.asc(), POPaymentInstallment.installment_id.asc())
            .all()
        )

    def list_for_po(self, po_id: int) -> POInstallmentListResponse:
        po = self._get_po_or_404(po_id)
        rows = self._active_installments(po_id)
        today = date.today()
        items = [self._to_response(row, po, today=today) for row in rows]

        total_pct = sum((_q2(r.percentage) for r in rows), Decimal("0.00"))
        total_sched = sum(
            (_q2(r.amount_fx) for r in rows if r.status != "WAIVED"),
            Decimal("0.00"),
        )
        total_paid = sum((_q2(r.paid_amount_fx) for r in rows), Decimal("0.00"))
        open_balance = max(Decimal("0.00"), total_sched - total_paid)
        overdue_count = sum(1 for item in items if item.is_overdue)

        summary = POInstallmentSummary(
            po_id=po.po_id,
            po_number=po.po_number,
            currency_code=_po_currency_code(self.db, po),
            po_total_amount_fx=float(_q2(po.total_amount_fob or 0)),
            total_percentage=float(total_pct),
            total_scheduled_fx=float(total_sched),
            total_paid_fx=float(total_paid),
            open_balance_fx=float(open_balance),
            overdue_count=overdue_count,
        )
        return POInstallmentListResponse(items=items, summary=summary)

    def add_installment(
        self, po_id: int, data: POInstallmentCreate, *, actor: str
    ) -> POInstallmentResponse:
        _validate_trigger_and_dates(data.trigger_event, data.fixed_due_date)
        begin_write_tx(self.db)
        try:
            po = self._get_po_or_404(po_id, require_editable=True)
            existing = self._active_installments(po_id)
            pct = _q2(data.percentage)
            total_pct = sum((_q2(r.percentage) for r in existing), Decimal("0.00")) + pct
            if total_pct > _HUNDRED:
                raise CodedHTTPException(
                    422,
                    "PO_INSTALLMENT_PERCENTAGE_EXCEEDED",
                    f"مجموع نسب الأقساط ({total_pct}%) لا يمكن أن يتجاوز 100%.",
                    total_pct=float(total_pct),
                )

            next_seq = data.sequence_no
            if next_seq is None:
                next_seq = max((int(r.sequence_no or 0) for r in existing), default=0) + 1

            po_total = _q2(po.total_amount_fob or 0)
            amount_fx = _q2(po_total * pct / _HUNDRED)
            currency_code = _po_currency_code(self.db, po)
            due_dt = compute_due_date(self.db, po, data.trigger_event, data.due_days, data.fixed_due_date)
            now = datetime.now(timezone.utc)

            inst = POPaymentInstallment(
                po_id=po.po_id,
                sequence_no=next_seq,
                label=data.label,
                percentage=pct,
                amount_fx=amount_fx,
                paid_amount_fx=Decimal("0.00"),
                currency_code=currency_code,
                trigger_event=data.trigger_event,
                due_days=int(data.due_days or 0),
                fixed_due_date=data.fixed_due_date if data.trigger_event == "CUSTOM_DATE" else None,
                computed_due_date=due_dt,
                status="PENDING",
                notes=data.notes,
                version=1,
                is_active=True,
                created_at=now,
                created_by=actor,
                updated_at=now,
                updated_by=actor,
            )
            self.db.add(inst)
            self.db.flush()
            _add_audit(
                self.db,
                entity_id=inst.installment_id,
                entity_code=f"{po.po_number}#{inst.sequence_no}",
                action="CREATE",
                actor=actor,
                summary=f"Created installment '{inst.label}' ({pct}%) on PO {po.po_number}",
                new_data=_snapshot(inst),
            )
            self.db.commit()
            self.db.refresh(inst)
        except Exception:
            self.db.rollback()
            raise

        return self._to_response(inst, po)

    def replace_schedule(
        self, po_id: int, data: POInstallmentScheduleReplace, *, actor: str
    ) -> POInstallmentListResponse:
        for item in data.installments:
            _validate_trigger_and_dates(item.trigger_event, item.fixed_due_date)

        begin_write_tx(self.db)
        try:
            po = self._get_po_or_404(po_id, require_editable=True)
            if (
                data.po_expected_version is not None
                and int(po.version or 1) != int(data.po_expected_version)
            ):
                raise ConcurrencyConflictException(
                    entity="PurchaseOrder",
                    record_id=po_id,
                    current_version=int(po.version or 1),
                    submitted_version=data.po_expected_version,
                    updated_at=po.updated_at,
                    updated_by=po.updated_by,
                )

            existing = self._active_installments(po_id)
            by_id = {row.installment_id: row for row in existing}

            seen_ids = set()
            for item in data.installments:
                if item.installment_id is None:
                    continue
                if item.installment_id in seen_ids:
                    raise CodedHTTPException(
                        422,
                        "PO_INSTALLMENT_NOT_FOUND",
                        f"معرّف القسط ({item.installment_id}) مكرر في الجدول.",
                        installment_id=item.installment_id,
                    )
                seen_ids.add(item.installment_id)
                if item.installment_id not in by_id:
                    raise CodedHTTPException(
                        404,
                        "PO_INSTALLMENT_NOT_FOUND",
                        f"القسط رقم {item.installment_id} غير موجود على أمر الشراء هذا.",
                        installment_id=item.installment_id,
                    )

            protected_rows = [
                row
                for row in existing
                if _q2(row.paid_amount_fx) > Decimal("0.00")
                or row.payment_request_id is not None
                or row.status in ("PAID", "PARTIALLY_PAID")
            ]
            missing_protected = [row for row in protected_rows if row.installment_id not in seen_ids]
            if missing_protected and not data.preserve_paid:
                locked_ids = ", ".join(str(r.installment_id) for r in missing_protected)
                raise CodedHTTPException(
                    status.HTTP_409_CONFLICT,
                    "PO_INSTALLMENT_SCHEDULE_LOCKED",
                    f"لا يمكن استبدال جدول الأقساط لأن ذلك سيحذف أقساطاً مسددة أو مرتبطة بطلب صرف ({locked_ids}).",
                    installment_ids=locked_ids,
                )

            preserved_rows = missing_protected if data.preserve_paid else []
            preserved_pct = sum((_q2(r.percentage) for r in preserved_rows), Decimal("0.00"))
            incoming_pct = sum((_q2(it.percentage) for it in data.installments), Decimal("0.00"))
            total_pct = preserved_pct + incoming_pct
            if total_pct > _HUNDRED:
                raise CodedHTTPException(
                    422,
                    "PO_INSTALLMENT_PERCENTAGE_EXCEEDED",
                    f"مجموع نسب الأقساط ({total_pct}%) لا يمكن أن يتجاوز 100%.",
                    total_pct=float(total_pct),
                )

            po_total = _q2(po.total_amount_fob or 0)
            currency_code = _po_currency_code(self.db, po)
            now = datetime.now(timezone.utc)
            today = date.today()

            kept_ids = {r.installment_id for r in preserved_rows} | seen_ids

            for row in existing:
                if row.installment_id not in kept_ids:
                    old_snap = _snapshot(row)
                    cas_update(
                        self.db,
                        POPaymentInstallment,
                        row.installment_id,
                        {"is_active": False, "updated_at": now, "updated_by": actor},
                        expected_version=int(row.version or 1),
                        extra_where=[POPaymentInstallment.is_active.is_(True)],
                        entity_name="POPaymentInstallment",
                        pk_column=POPaymentInstallment.installment_id,
                        current_user_name=actor,
                    )
                    _mark_overdue_alerts_read(self.db, row.installment_id)
                    deleted_row = self.db.get(POPaymentInstallment, row.installment_id)
                    _add_audit(
                        self.db,
                        entity_id=row.installment_id,
                        entity_code=f"{po.po_number}#{row.sequence_no}",
                        action="DELETE",
                        actor=actor,
                        summary=f"Deactivated installment #{row.installment_id} during schedule replace",
                        old_data=old_snap,
                        new_data=_snapshot(deleted_row) if deleted_row else old_snap,
                    )

            next_seq_fallback = max((int(r.sequence_no or 0) for r in preserved_rows), default=0) + 1
            for idx, item in enumerate(data.installments, start=1):
                pct = _q2(item.percentage)
                new_amount = _q2(po_total * pct / _HUNDRED)
                seq_no = item.sequence_no if item.sequence_no is not None else (
                    next_seq_fallback + idx - 1 if preserved_rows else idx
                )
                due_dt = compute_due_date(
                    self.db, po, item.trigger_event, item.due_days, item.fixed_due_date
                )

                if item.installment_id is not None:
                    row = by_id[item.installment_id]
                    paid = _q2(row.paid_amount_fx)
                    if row.status != "WAIVED" and new_amount < paid - _TOLERANCE:
                        raise CodedHTTPException(
                            422,
                            "PO_INSTALLMENT_BELOW_PAID",
                            f"قيمة القسط ({new_amount} {currency_code}) لا يمكن أن تقل عن المسدد ({paid} {currency_code}).",
                            new_amount=float(new_amount),
                            paid_amount=float(paid),
                            currency_code=currency_code,
                        )
                    old_snap = _snapshot(row)
                    new_status = _derive_payment_status(new_amount, paid, row.status)
                    new_fixed = item.fixed_due_date if item.trigger_event == "CUSTOM_DATE" else None
                    cas_update(
                        self.db,
                        POPaymentInstallment,
                        row.installment_id,
                        {
                            "sequence_no": seq_no,
                            "label": item.label,
                            "percentage": pct,
                            "amount_fx": new_amount,
                            "currency_code": currency_code,
                            "trigger_event": item.trigger_event,
                            "due_days": int(item.due_days or 0),
                            "fixed_due_date": new_fixed,
                            "computed_due_date": due_dt,
                            "status": new_status,
                            "notes": item.notes,
                            "updated_at": now,
                            "updated_by": actor,
                        },
                        expected_version=item.expected_version,
                        extra_where=[POPaymentInstallment.is_active.is_(True)],
                        entity_name="POPaymentInstallment",
                        pk_column=POPaymentInstallment.installment_id,
                        current_user_name=actor,
                    )
                    if new_status in ("PAID", "WAIVED") or due_dt is None or due_dt >= today:
                        _mark_overdue_alerts_read(self.db, row.installment_id)
                    refreshed_row = self.db.get(POPaymentInstallment, row.installment_id)
                    _add_audit(
                        self.db,
                        entity_id=row.installment_id,
                        entity_code=f"{po.po_number}#{seq_no}",
                        action="UPDATE",
                        actor=actor,
                        summary=f"Updated installment #{row.installment_id} during schedule replace",
                        old_data=old_snap,
                        new_data=_snapshot(refreshed_row) if refreshed_row else old_snap,
                    )
                else:
                    row = POPaymentInstallment(
                        po_id=po.po_id,
                        sequence_no=seq_no,
                        label=item.label,
                        percentage=pct,
                        amount_fx=new_amount,
                        paid_amount_fx=Decimal("0.00"),
                        currency_code=currency_code,
                        trigger_event=item.trigger_event,
                        due_days=int(item.due_days or 0),
                        fixed_due_date=item.fixed_due_date if item.trigger_event == "CUSTOM_DATE" else None,
                        computed_due_date=due_dt,
                        status="PENDING",
                        notes=item.notes,
                        version=1,
                        is_active=True,
                        created_at=now,
                        created_by=actor,
                        updated_at=now,
                        updated_by=actor,
                    )
                    self.db.add(row)
                    self.db.flush()
                    _add_audit(
                        self.db,
                        entity_id=row.installment_id,
                        entity_code=f"{po.po_number}#{row.sequence_no}",
                        action="CREATE",
                        actor=actor,
                        summary=f"Created installment '{row.label}' ({pct}%) in schedule replace",
                        new_data=_snapshot(row),
                    )

            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

        return self.list_for_po(po_id)

    def update_installment(
        self, installment_id: int, data: POInstallmentUpdate, *, actor: str
    ) -> POInstallmentResponse:
        begin_write_tx(self.db)
        try:
            inst = self._get_installment_or_404(installment_id)
            po = self._get_po_or_404(inst.po_id, require_editable=True)
            old_snap = _snapshot(inst)
            sent = data.model_fields_set

            new_trigger = data.trigger_event if data.trigger_event is not None else inst.trigger_event
            if "fixed_due_date" in sent:
                new_fixed = data.fixed_due_date
            elif new_trigger != "CUSTOM_DATE":
                new_fixed = None
            else:
                new_fixed = inst.fixed_due_date

            _validate_trigger_and_dates(new_trigger, new_fixed)

            new_pct = _q2(data.percentage) if data.percentage is not None else _q2(inst.percentage)
            other_pct = sum(
                (_q2(r.percentage) for r in self._active_installments(po.po_id) if r.installment_id != inst.installment_id),
                Decimal("0.00"),
            )
            if other_pct + new_pct > _HUNDRED:
                raise CodedHTTPException(
                    422,
                    "PO_INSTALLMENT_PERCENTAGE_EXCEEDED",
                    f"مجموع نسب الأقساط ({other_pct + new_pct}%) لا يمكن أن يتجاوز 100%.",
                    total_pct=float(other_pct + new_pct),
                )

            po_total = _q2(po.total_amount_fob or 0)
            new_amount = _q2(po_total * new_pct / _HUNDRED)
            paid = _q2(inst.paid_amount_fx)
            currency_code = _po_currency_code(self.db, po)
            if inst.status != "WAIVED" and new_amount < paid - _TOLERANCE:
                raise CodedHTTPException(
                    422,
                    "PO_INSTALLMENT_BELOW_PAID",
                    f"قيمة القسط ({new_amount} {currency_code}) لا يمكن أن تقل عن المسدد ({paid} {currency_code}).",
                    new_amount=float(new_amount),
                    paid_amount=float(paid),
                    currency_code=currency_code,
                )

            new_due_days = data.due_days if data.due_days is not None else int(inst.due_days or 0)
            new_due_date = compute_due_date(self.db, po, new_trigger, new_due_days, new_fixed)
            new_status = _derive_payment_status(new_amount, paid, inst.status)
            now = datetime.now(timezone.utc)

            update_values: Dict[str, Any] = {
                "sequence_no": data.sequence_no if data.sequence_no is not None else inst.sequence_no,
                "label": data.label if data.label is not None else inst.label,
                "percentage": new_pct,
                "amount_fx": new_amount,
                "currency_code": currency_code,
                "trigger_event": new_trigger,
                "due_days": new_due_days,
                "fixed_due_date": new_fixed,
                "computed_due_date": new_due_date,
                "status": new_status,
                "notes": data.notes if "notes" in sent else inst.notes,
                "updated_at": now,
                "updated_by": actor,
            }

            cas_update(
                self.db,
                POPaymentInstallment,
                installment_id,
                update_values,
                expected_version=data.expected_version,
                extra_where=[POPaymentInstallment.is_active.is_(True)],
                entity_name="POPaymentInstallment",
                pk_column=POPaymentInstallment.installment_id,
                current_user_name=actor,
            )
            if new_status in ("PAID", "WAIVED") or new_due_date is None or new_due_date >= date.today():
                _mark_overdue_alerts_read(self.db, installment_id)
            self.db.flush()
            refreshed = self._get_installment_or_404(installment_id)
            _add_audit(
                self.db,
                entity_id=installment_id,
                entity_code=f"{po.po_number}#{refreshed.sequence_no}",
                action="UPDATE",
                actor=actor,
                summary=f"Updated installment #{installment_id} on PO {po.po_number}",
                old_data=old_snap,
                new_data=_snapshot(refreshed),
            )
            self.db.commit()
            self.db.refresh(refreshed)
        except Exception:
            self.db.rollback()
            raise

        return self._to_response(refreshed, po)

    def delete_installment(
        self,
        installment_id: int,
        *,
        actor: str,
        expected_version: Optional[int] = None,
    ) -> POInstallmentResponse:
        begin_write_tx(self.db)
        try:
            inst = self._get_installment_or_404(installment_id)
            po = self._get_po_or_404(inst.po_id, require_editable=True)

            if (
                _q2(inst.paid_amount_fx) > Decimal("0.00")
                or inst.status in ("PAID", "PARTIALLY_PAID")
                or inst.payment_request_id is not None
            ):
                raise CodedHTTPException(
                    status.HTTP_409_CONFLICT,
                    "PO_INSTALLMENT_DELETE_LOCKED",
                    f"لا يمكن حذف القسط رقم {installment_id} لأنه مسدد أو مرتبط بطلب صرف.",
                    installment_id=installment_id,
                )

            old_snap = _snapshot(inst)
            now = datetime.now(timezone.utc)
            cas_update(
                self.db,
                POPaymentInstallment,
                installment_id,
                {"is_active": False, "updated_at": now, "updated_by": actor},
                expected_version=expected_version,
                extra_where=[POPaymentInstallment.is_active.is_(True)],
                entity_name="POPaymentInstallment",
                pk_column=POPaymentInstallment.installment_id,
                current_user_name=actor,
            )
            _mark_overdue_alerts_read(self.db, installment_id)
            deleted = (
                self.db.query(POPaymentInstallment)
                .filter(POPaymentInstallment.installment_id == installment_id)
                .first()
            )
            _add_audit(
                self.db,
                entity_id=installment_id,
                entity_code=f"{po.po_number}#{inst.sequence_no}",
                action="DELETE",
                actor=actor,
                summary=f"Deactivated installment #{installment_id} on PO {po.po_number}",
                old_data=old_snap,
                new_data=_snapshot(deleted) if deleted else None,
            )
            self.db.commit()
            if deleted is not None:
                self.db.refresh(deleted)
        except Exception:
            self.db.rollback()
            raise

        return self._to_response(deleted, po)

    def record_payment(
        self,
        installment_id: int,
        data: POInstallmentRecordPaymentRequest,
        *,
        actor: str,
    ) -> POInstallmentResponse:
        begin_write_tx(self.db)
        try:
            inst = self._get_installment_or_404(installment_id)
            po = self._get_po_or_404(inst.po_id, require_editable=True)

            if inst.status in ("PAID", "WAIVED"):
                raise CodedHTTPException(
                    status.HTTP_409_CONFLICT,
                    "PO_INSTALLMENT_ALREADY_PAID",
                    f"القسط رقم {installment_id} مسدد بالكامل أو معفى بالفعل.",
                    installment_id=installment_id,
                )

            pay_amt = _q2(data.amount_fx)
            inst_amt = _q2(inst.amount_fx)
            current_paid = _q2(inst.paid_amount_fx)
            remaining = max(Decimal("0.00"), inst_amt - current_paid)

            if current_paid + pay_amt > inst_amt + _TOLERANCE:
                raise CodedHTTPException(
                    422,
                    "PO_INSTALLMENT_OVERPAYMENT",
                    f"مبلغ الدفع ({pay_amt} {inst.currency_code}) يتجاوز المتبقي على القسط ({remaining} {inst.currency_code}).",
                    payment_amount=float(pay_amt),
                    remaining_amount=float(remaining),
                    currency_code=inst.currency_code,
                )

            effective_pr_id = data.payment_request_id or inst.payment_request_id
            new_payment_request_id = inst.payment_request_id
            if effective_pr_id is not None:
                if (
                    inst.payment_request_id is not None
                    and data.payment_request_id is not None
                    and inst.payment_request_id != data.payment_request_id
                ):
                    raise CodedHTTPException(
                        422,
                        "PO_INSTALLMENT_PAYMENT_REQUEST_MISMATCH",
                        f"القسط رقم {installment_id} مرتبط بالفعل بطلب الصرف رقم {inst.payment_request_id}.",
                        payment_request_id=data.payment_request_id,
                        currency_code=inst.currency_code,
                    )
                pr = (
                    self.db.query(PaymentRequestSession)
                    .filter(
                        PaymentRequestSession.payment_id == effective_pr_id,
                        PaymentRequestSession.is_active.is_(True),
                    )
                    .first()
                )
                pr_status_norm = (pr.status or "").strip().upper() if pr is not None else ""
                if (
                    pr is None
                    or pr_status_norm not in _VALID_PAYMENT_REQUEST_STATUSES
                    or pr.po_id != inst.po_id
                    or (pr.currency_code or "").strip().upper() != inst.currency_code.strip().upper()
                ):
                    raise CodedHTTPException(
                        422,
                        "PO_INSTALLMENT_PAYMENT_REQUEST_MISMATCH",
                        f"طلب الصرف رقم {effective_pr_id} غير صالح أو لا يطابق أمر الشراء أو العملة ({inst.currency_code}).",
                        payment_request_id=effective_pr_id,
                        currency_code=inst.currency_code,
                    )
                other_linked_paid = sum(
                    (
                        _q2(row.paid_amount_fx)
                        for row in self.db.query(POPaymentInstallment)
                        .filter(
                            POPaymentInstallment.payment_request_id == pr.payment_id,
                            POPaymentInstallment.installment_id != installment_id,
                            POPaymentInstallment.is_active.is_(True),
                        )
                        .all()
                    ),
                    Decimal("0.00"),
                )
                pr_cap = _q2(pr.requested_amount or 0)
                if other_linked_paid + current_paid + pay_amt > pr_cap + _TOLERANCE:
                    raise CodedHTTPException(
                        422,
                        "PO_INSTALLMENT_PAYMENT_REQUEST_MISMATCH",
                        f"إجمالي المبالغ المرتبطة بطلب الصرف رقم {pr.payment_id} يتجاوز قيمته المعتمدة ({pr_cap} {inst.currency_code}).",
                        payment_request_id=pr.payment_id,
                        currency_code=inst.currency_code,
                    )
                new_payment_request_id = pr.payment_id

            new_paid = min(inst_amt, current_paid + pay_amt)
            new_status = "PAID" if new_paid >= inst_amt - _TOLERANCE else "PARTIALLY_PAID"
            now = datetime.now(timezone.utc)
            paid_at = data.paid_at or (now if new_status == "PAID" else inst.paid_at or now)
            notes_val = data.notes if data.notes is not None else inst.notes

            old_snap = _snapshot(inst)
            cas_update(
                self.db,
                POPaymentInstallment,
                installment_id,
                {
                    "paid_amount_fx": new_paid,
                    "status": new_status,
                    "payment_request_id": new_payment_request_id,
                    "paid_at": paid_at,
                    "notes": notes_val,
                    "updated_at": now,
                    "updated_by": actor,
                },
                expected_version=data.expected_version,
                extra_where=[POPaymentInstallment.is_active.is_(True)],
                entity_name="POPaymentInstallment",
                pk_column=POPaymentInstallment.installment_id,
                current_user_name=actor,
            )
            if new_status == "PAID":
                _mark_overdue_alerts_read(self.db, installment_id)

            self.db.flush()
            refreshed = self._get_installment_or_404(installment_id)
            _add_audit(
                self.db,
                entity_id=installment_id,
                entity_code=f"{po.po_number}#{refreshed.sequence_no}",
                action="RECORD_PAYMENT",
                actor=actor,
                summary=(
                    f"Recorded payment of {pay_amt} {inst.currency_code} on installment "
                    f"#{installment_id} ({new_status})"
                ),
                old_data=old_snap,
                new_data=_snapshot(refreshed),
            )
            self.db.commit()
            self.db.refresh(refreshed)
        except Exception:
            self.db.rollback()
            raise

        return self._to_response(refreshed, po)

    def waive_installment(
        self,
        installment_id: int,
        data: POInstallmentWaiveRequest,
        *,
        actor: str,
    ) -> POInstallmentResponse:
        reason = (data.reason or "").strip()
        if not reason:
            raise CodedHTTPException(
                422,
                "PO_INSTALLMENT_WAIVE_REASON_REQUIRED",
                "يجب إدخال سبب واضح لإعفاء القسط.",
            )

        begin_write_tx(self.db)
        try:
            inst = self._get_installment_or_404(installment_id)
            po = self._get_po_or_404(inst.po_id, require_editable=True)

            if inst.status in ("PAID", "WAIVED"):
                raise CodedHTTPException(
                    status.HTTP_409_CONFLICT,
                    "PO_INSTALLMENT_ALREADY_PAID",
                    f"القسط رقم {installment_id} مسدد بالكامل أو معفى بالفعل.",
                    installment_id=installment_id,
                )

            old_snap = _snapshot(inst)
            now = datetime.now(timezone.utc)
            updated_notes = f"{inst.notes} | Waived: {reason}" if inst.notes else f"Waived: {reason}"

            cas_update(
                self.db,
                POPaymentInstallment,
                installment_id,
                {
                    "status": "WAIVED",
                    "notes": updated_notes,
                    "updated_at": now,
                    "updated_by": actor,
                },
                expected_version=data.expected_version,
                extra_where=[POPaymentInstallment.is_active.is_(True)],
                entity_name="POPaymentInstallment",
                pk_column=POPaymentInstallment.installment_id,
                current_user_name=actor,
            )
            _mark_overdue_alerts_read(self.db, installment_id)
            self.db.flush()
            refreshed = self._get_installment_or_404(installment_id)
            _add_audit(
                self.db,
                entity_id=installment_id,
                entity_code=f"{po.po_number}#{refreshed.sequence_no}",
                action="WAIVE",
                actor=actor,
                summary=f"Waived installment #{installment_id} on PO {po.po_number}: {reason}",
                old_data=old_snap,
                new_data=_snapshot(refreshed),
            )
            self.db.commit()
            self.db.refresh(refreshed)
        except Exception:
            self.db.rollback()
            raise

        return self._to_response(refreshed, po)

    def list_overdue(self, *, po_id: Optional[int] = None) -> POInstallmentOverdueListResponse:
        query = (
            self.db.query(POPaymentInstallment, PurchaseOrder)
            .join(PurchaseOrder, POPaymentInstallment.po_id == PurchaseOrder.po_id)
            .filter(
                POPaymentInstallment.is_active.is_(True),
                PurchaseOrder.is_active.is_(True),
                POPaymentInstallment.status.in_(["PENDING", "PARTIALLY_PAID"]),
            )
        )
        if po_id is not None:
            query = query.filter(POPaymentInstallment.po_id == po_id)

        today = date.today()
        overdue_items: List[POInstallmentResponse] = []
        for inst, po in query.all():
            if _po_status_code(po) in _NON_EDITABLE_PO_STATUSES:
                continue
            item = self._to_response(inst, po, today=today)
            if item.is_overdue:
                overdue_items.append(item)

        overdue_items.sort(key=lambda x: (-x.days_overdue, x.po_id, x.sequence_no))
        return POInstallmentOverdueListResponse(items=overdue_items, total=len(overdue_items))
