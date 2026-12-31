"""
D04 Pre-Shipment Inspection Line Evaluation, Auto-Draft Request & Date Governance Service.

Responsibilities:
- Per-line D04 evaluation for PO lines (`POLineItem`) and Supplier Invoice lines (`SupplierInvoiceLine`).
- Independent D08 origin requirement snapshot (`origin_requirement_snapshot`, `origin_reason`) on PO lines.
- Idempotent auto-creation of a `Draft` `InspectionRequest` (`auto_created=True`, nullable agency)
  whenever any line on a linked ImportFile resolves to `REQUIRED`.
- Savepoint-safe non-blocking hooks for PO, Supplier Invoice, and Supplier compliance updates.
- Agreed inspection date rescheduling (mandatory `reschedule_reason`, increments `reschedule_count`, writes `AuditLog`).
- Actual inspection date recording (rejects future dates `> cairo_today()`, auto-closes `PSI_DAILY_FOLLOWUP` alerts).
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

from sqlalchemy.orm import Session

from modules.audit_logs.service import AuditLogService
from modules.common.clock import cairo_today
from modules.common.errors import CodedHTTPException
from modules.common.record_version import verify_and_bump_version_or_409
from modules.import_documentation.expected_exemption_service import (
    find_matching_exemption_agreement,
    resolve_preferential_status,
)
from modules.import_files.model import ImportFile
from modules.inspection_requests import repository, validators
from modules.inspection_requests.model import InspectionRequest
from modules.notifications.model import SystemNotification
from modules.purchase_orders.model import POLineItem, PurchaseOrder
from modules.supplier_invoices.model import SupplierInvoice, SupplierInvoiceLine
from modules.suppliers.model import Supplier
from modules.vendor_quality.inspection_gate import evaluate_d04_line_inspection

logger = logging.getLogger(__name__)

SUPPLIER_COMPLIANCE_FIELDS = frozenset({
    "registered_decree_43",
    "decree_43_expiry",
    "white_list_registered",
    "white_list_expiry",
    "white_list_registered_industries",
    "brands",
    "has_iso",
    "has_iso_9001",
    "iso_expiry",
    "iso_9001_expiry",
})

PSI_DAILY_CATEGORY = "PSI_DAILY_FOLLOWUP"
PSI_ETD_45D_CATEGORY = "PSI_ETD_OVER_45D"


def evaluate_origin_snapshot(
    db: Session,
    *,
    hs_code: Optional[str],
    origin_country: Optional[str],
    preferential_status: Optional[str] = None,
    on_date: Optional[date] = None,
) -> Tuple[str, str]:
    """Return independent D08 origin requirement snapshot `(code, reason)`."""
    clean_hs = (hs_code or "").strip()
    clean_origin = (origin_country or "").strip()
    if not clean_hs or not clean_origin:
        missing = []
        if not clean_hs:
            missing.append("HS Code")
        if not clean_origin:
            missing.append("Origin Country")
        return (
            "UNDETERMINED",
            f"غير محدد: بيانات المنشأ ناقصة ({', '.join(missing)}).",
        )

    pref = (preferential_status or "").strip().upper()
    if pref == "NON_PREFERENTIAL":
        return (
            "NON_PREFERENTIAL",
            f"منشأ غير تفضيلي (NON_PREFERENTIAL) للبند {clean_hs} من {clean_origin}؛ يلزم شهادة منشأ عادية.",
        )

    match = find_matching_exemption_agreement(db, clean_hs, clean_origin, on_date=on_date)
    if match:
        req_doc = str(match.get("required_document") or "PREFERENTIAL_COO").strip()
        snapshot = req_doc[:40]
        agreement_name = match.get("agreement_name") or match.get("source") or "Preferential Agreement"
        return (
            snapshot,
            f"اتفاقية تفضيلية محتملة ({agreement_name}): المستند المطلوب {req_doc} (مستقل عن قرار الفحص).",
        )

    return (
        "COO",
        f"لا توجد اتفاقية تفضيلية سارية للبند {clean_hs} من {clean_origin}؛ يُكتفى بشهادة منشأ عادية (CoO).",
    )


def ensure_auto_draft_inspection_request(
    db: Session,
    import_file_id: int,
    *,
    required_hs_codes: Sequence[str] = (),
    supplier: Optional[Supplier] = None,
    po_id: Optional[int] = None,
    actor: str = "System",
) -> Optional[InspectionRequest]:
    """Create a Draft InspectionRequest (nullable agency, auto_created=True) if none active exists."""
    existing = (
        db.query(InspectionRequest)
        .filter(
            InspectionRequest.import_file_id == import_file_id,
            InspectionRequest.is_active.is_(True),
            InspectionRequest.status != validators.STATUS_CANCELLED,
        )
        .first()
    )
    if existing is not None:
        return None

    imp_file = (
        db.query(ImportFile)
        .filter(
            ImportFile.import_file_id == import_file_id,
            ImportFile.is_active.is_(True),
        )
        .first()
    )
    if imp_file is None:
        return None

    unique_hs = sorted({code.strip() for code in required_hs_codes if code and code.strip()})
    hs_summary = ", ".join(unique_hs)[:100] if unique_hs else imp_file.hs_code

    draft = InspectionRequest(
        request_code=repository.generate_request_code(db),
        import_file_id=imp_file.import_file_id,
        import_file_code=imp_file.import_file_code,
        po_id=po_id,
        po_ids=[po_id] if po_id else None,
        inspection_body_id=None,
        inspection_body_name=None,
        hs_code=hs_summary,
        supplier_id=supplier.supplier_id if supplier else imp_file.supplier_id,
        supplier_name=supplier.company_name if supplier else imp_file.supplier_name,
        status=validators.STATUS_DRAFT,
        request_date=cairo_today(),
        requested_certificate_type="COC",
        auto_created=True,
        notes="Auto-created Draft pre-shipment inspection request (D04: required item detected).",
        is_overridden=False,
        is_active=True,
        created_by=actor,
        updated_by=actor,
    )
    db.add(draft)
    db.flush()
    return draft


def evaluate_po_lines_d04(
    db: Session,
    po: PurchaseOrder,
    *,
    reference_date: Optional[date] = None,
    actor: str = "System",
) -> Dict[str, Any]:
    """Evaluate all line items of a PO under D04 + independent D08 origin snapshot."""
    supplier: Optional[Supplier] = None
    if po.supplier_id:
        supplier = db.query(Supplier).filter(Supplier.supplier_id == po.supplier_id).first()

    required_hs: List[str] = []
    counts = {"REQUIRED": 0, "NOT_REQUIRED": 0, "UNDETERMINED": 0}
    on_date = po.order_date.date() if getattr(po, "order_date", None) else reference_date

    lines = list(po.line_items or [])
    for line in lines:
        hs_code = line.tariff.hs_code if getattr(line, "tariff", None) else None
        origin = (line.country_of_origin or po.country_of_origin or "").strip() or None
        pref_status = resolve_preferential_status(getattr(line, "preferential_status", None))

        insp_res = evaluate_d04_line_inspection(
            db,
            hs_code=hs_code,
            supplier=supplier,
            factory_name=getattr(line, "manufacturer_name", None),
            brand_name=getattr(line, "brand_name", None),
            country_of_origin=origin,
            preferential_status=pref_status,
            reference_date=reference_date,
        )
        line.inspection_requirement = insp_res.requirement
        line.inspection_reason = insp_res.reason_ar
        counts[insp_res.requirement] = counts.get(insp_res.requirement, 0) + 1
        if insp_res.requirement == "REQUIRED" and hs_code:
            required_hs.append(hs_code)

        # Strictly independent D08 origin requirement snapshot
        origin_snap, origin_reason = evaluate_origin_snapshot(
            db,
            hs_code=hs_code,
            origin_country=origin,
            preferential_status=pref_status,
            on_date=on_date,
        )
        line.origin_requirement_snapshot = origin_snap
        line.origin_reason = origin_reason

    db.flush()

    created_draft_id: Optional[int] = None
    if required_hs and po.import_file_id:
        draft = ensure_auto_draft_inspection_request(
            db,
            po.import_file_id,
            required_hs_codes=required_hs,
            supplier=supplier,
            po_id=po.po_id,
            actor=actor,
        )
        if draft is not None:
            created_draft_id = draft.request_id

    return {
        "po_id": po.po_id,
        "lines_evaluated": len(lines),
        "counts": counts,
        "auto_draft_request_id": created_draft_id,
    }


def evaluate_invoice_lines_d04(
    db: Session,
    invoice: SupplierInvoice,
    *,
    reference_date: Optional[date] = None,
    actor: str = "System",
) -> Dict[str, Any]:
    """Evaluate all lines of a SupplierInvoice under D04."""
    supplier: Optional[Supplier] = None
    if invoice.supplier_id:
        supplier = db.query(Supplier).filter(Supplier.supplier_id == invoice.supplier_id).first()

    required_hs: List[str] = []
    counts = {"REQUIRED": 0, "NOT_REQUIRED": 0, "UNDETERMINED": 0}
    lines = list(invoice.lines or [])
    for line in lines:
        hs_code = (line.hs_code or "").strip() or None
        origin = (line.origin_country_code or "").strip() or None
        pref_status = resolve_preferential_status(
            getattr(line, "preferential_status", None),
            getattr(line, "is_preferential_origin", None),
        )
        insp_res = evaluate_d04_line_inspection(
            db,
            hs_code=hs_code,
            supplier=supplier,
            factory_name=getattr(line, "factory_name", None),
            brand_name=getattr(line, "brand_name", None),
            country_of_origin=origin,
            preferential_status=pref_status,
            reference_date=reference_date,
        )
        line.inspection_requirement = insp_res.requirement
        line.inspection_reason = insp_res.reason_ar
        counts[insp_res.requirement] = counts.get(insp_res.requirement, 0) + 1
        if insp_res.requirement == "REQUIRED" and hs_code:
            required_hs.append(hs_code)

    db.flush()

    created_draft_id: Optional[int] = None
    if required_hs and invoice.import_file_id:
        draft = ensure_auto_draft_inspection_request(
            db,
            invoice.import_file_id,
            required_hs_codes=required_hs,
            supplier=supplier,
            actor=actor,
        )
        if draft is not None:
            created_draft_id = draft.request_id

    return {
        "invoice_id": invoice.invoice_id,
        "lines_evaluated": len(lines),
        "counts": counts,
        "auto_draft_request_id": created_draft_id,
    }


def evaluate_import_file_d04(
    db: Session,
    import_file_id: int,
    *,
    reference_date: Optional[date] = None,
    actor: str = "System",
) -> Dict[str, Any]:
    """Re-evaluate all active POs and SupplierInvoices linked to an ImportFile."""
    imp_file = (
        db.query(ImportFile)
        .filter(ImportFile.import_file_id == import_file_id, ImportFile.is_active.is_(True))
        .first()
    )
    if imp_file is None:
        from modules.common.validators import not_found
        raise not_found("ملف الاستيراد", import_file_id)

    pos = (
        db.query(PurchaseOrder)
        .filter(
            PurchaseOrder.import_file_id == import_file_id,
            PurchaseOrder.is_active.is_(True),
            PurchaseOrder.status.notin_(["CANCELLED", "CLOSED", "Cancelled", "Closed"]),
        )
        .all()
    )
    invoices = (
        db.query(SupplierInvoice)
        .filter(
            SupplierInvoice.import_file_id == import_file_id,
            SupplierInvoice.is_active.is_(True),
            SupplierInvoice.approval_status.notin_(["SUPERSEDED", "CANCELLED"]),
        )
        .all()
    )

    total_lines = 0
    totals = {"REQUIRED": 0, "NOT_REQUIRED": 0, "UNDETERMINED": 0}
    auto_draft_ids: List[int] = []

    for po in pos:
        res = evaluate_po_lines_d04(db, po, reference_date=reference_date, actor=actor)
        total_lines += res["lines_evaluated"]
        for k, v in res["counts"].items():
            totals[k] = totals.get(k, 0) + v
        if res["auto_draft_request_id"]:
            auto_draft_ids.append(res["auto_draft_request_id"])

    for inv in invoices:
        res = evaluate_invoice_lines_d04(db, inv, reference_date=reference_date, actor=actor)
        total_lines += res["lines_evaluated"]
        for k, v in res["counts"].items():
            totals[k] = totals.get(k, 0) + v
        if res["auto_draft_request_id"]:
            auto_draft_ids.append(res["auto_draft_request_id"])

    db.commit()
    return {
        "import_file_id": import_file_id,
        "pos_evaluated": len(pos),
        "invoices_evaluated": len(invoices),
        "lines_evaluated": total_lines,
        "counts": totals,
        "auto_draft_request_ids": auto_draft_ids,
    }


def reevaluate_supplier_d04(
    db: Session,
    supplier_id: int,
    *,
    reference_date: Optional[date] = None,
    actor: str = "System",
) -> Dict[str, Any]:
    """Re-evaluate active PO and SupplierInvoice lines for a supplier after compliance changes."""
    pos = (
        db.query(PurchaseOrder)
        .filter(
            PurchaseOrder.supplier_id == supplier_id,
            PurchaseOrder.is_active.is_(True),
            PurchaseOrder.status.notin_(["CANCELLED", "CLOSED", "Cancelled", "Closed"]),
        )
        .all()
    )
    invoices = (
        db.query(SupplierInvoice)
        .filter(
            SupplierInvoice.supplier_id == supplier_id,
            SupplierInvoice.is_active.is_(True),
            SupplierInvoice.approval_status.notin_(["SUPERSEDED", "CANCELLED"]),
        )
        .all()
    )
    drafts: List[int] = []
    for po in pos:
        res = evaluate_po_lines_d04(db, po, reference_date=reference_date, actor=actor)
        if res["auto_draft_request_id"]:
            drafts.append(res["auto_draft_request_id"])
    for inv in invoices:
        res = evaluate_invoice_lines_d04(db, inv, reference_date=reference_date, actor=actor)
        if res["auto_draft_request_id"]:
            drafts.append(res["auto_draft_request_id"])
    return {
        "supplier_id": supplier_id,
        "pos_evaluated": len(pos),
        "invoices_evaluated": len(invoices),
        "auto_draft_request_ids": drafts,
    }


def safe_evaluate_po_d04(db: Session, po: PurchaseOrder, actor: Optional[str] = None) -> None:
    """Savepoint-safe non-blocking PO D04 evaluation hook."""
    try:
        with db.begin_nested():
            evaluate_po_lines_d04(db, po, actor=actor or "System")
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("D04 PO evaluation failed for po_id=%s", getattr(po, "po_id", None))


def safe_evaluate_invoice_d04(db: Session, invoice: SupplierInvoice, actor: Optional[str] = None) -> None:
    """Savepoint-safe non-blocking SupplierInvoice D04 evaluation hook."""
    try:
        with db.begin_nested():
            evaluate_invoice_lines_d04(db, invoice, actor=actor or "System")
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("D04 invoice evaluation failed for invoice_id=%s", getattr(invoice, "invoice_id", None))


def safe_reevaluate_supplier_d04(db: Session, supplier_id: int, actor: Optional[str] = None) -> None:
    """Savepoint-safe non-blocking supplier compliance D04 re-evaluation hook."""
    try:
        with db.begin_nested():
            reevaluate_supplier_d04(db, supplier_id, actor=actor or "System")
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("D04 supplier re-evaluation failed for supplier_id=%s", supplier_id)


def close_psi_alerts(
    db: Session,
    request_id: int,
    categories: Sequence[str] = (PSI_DAILY_CATEGORY,),
) -> int:
    """Mark unread PSI alerts for the request as read."""
    now = datetime.now(timezone.utc)
    updated = (
        db.query(SystemNotification)
        .filter(
            SystemNotification.entity_type == "InspectionRequest",
            SystemNotification.entity_id == request_id,
            SystemNotification.category.in_(list(categories)),
            SystemNotification.is_read.is_(False),
        )
        .update(
            {SystemNotification.is_read: True, SystemNotification.updated_at: now},
            synchronize_session=False,
        )
    )
    return int(updated or 0)


def validate_actual_inspection_date_not_future(actual_date: date, today: Optional[date] = None) -> None:
    ref_today = today or cairo_today()
    if actual_date > ref_today:
        raise CodedHTTPException(
            422,
            "PSI_ACTUAL_DATE_IN_FUTURE",
            f"تاريخ الفحص الفعلي ({actual_date.isoformat()}) لا يمكن أن يكون في المستقبل (تاريخ اليوم: {ref_today.isoformat()}).",
            actual_date=actual_date.isoformat(),
            today_date=ref_today.isoformat(),
        )


def reschedule_agreed_inspection_date(
    db: Session,
    request_id: int,
    new_date: date,
    reason: Optional[str],
    *,
    actor: str = "System",
    expected_version: Optional[int] = None,
) -> InspectionRequest:
    """Set or reschedule agreed_inspection_date with mandatory reason, count bump, and AuditLog."""
    req = repository.get_inspection_request_by_id(db, request_id, active_only=True)
    if req is None:
        from modules.common.validators import not_found
        raise not_found("طلب الفحص والمعاينة", request_id)

    clean_reason = (reason or "").strip()
    if not clean_reason:
        raise CodedHTTPException(
            422,
            "PSI_RESCHEDULE_REASON_REQUIRED",
            "يجب إدخال سبب إعادة الجدولة عند تحديد أو تعديل موعد الفحص المتفق عليه.",
        )

    verify_and_bump_version_or_409(req, expected_version=expected_version, db=db)
    old_date = req.agreed_inspection_date
    old_count = int(req.reschedule_count or 0)
    new_count = old_count + 1

    req.agreed_inspection_date = new_date
    req.reschedule_reason = clean_reason
    req.reschedule_count = new_count
    req.updated_by = actor
    req.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(req)

    AuditLogService(db).log_activity(
        entity_type="InspectionRequest",
        entity_id=req.request_id,
        entity_code=req.request_code,
        action="RESCHEDULE_AGREED_DATE",
        performed_by=actor,
        old_data={
            "agreed_inspection_date": old_date.isoformat() if old_date else None,
            "reschedule_count": old_count,
        },
        new_data={
            "agreed_inspection_date": new_date.isoformat(),
            "reschedule_reason": clean_reason,
            "reschedule_count": new_count,
        },
    )
    return req


def record_actual_inspection_date(
    db: Session,
    request_id: int,
    actual_date: date,
    *,
    notes: Optional[str] = None,
    actor: str = "System",
    today: Optional[date] = None,
    expected_version: Optional[int] = None,
) -> InspectionRequest:
    """Record actual_inspection_date (<= cairo_today()), close daily follow-up alerts, and write AuditLog."""
    validate_actual_inspection_date_not_future(actual_date, today=today)

    req = repository.get_inspection_request_by_id(db, request_id, active_only=True)
    if req is None:
        from modules.common.validators import not_found
        raise not_found("طلب الفحص والمعاينة", request_id)

    verify_and_bump_version_or_409(req, expected_version=expected_version, db=db)
    old_date = req.actual_inspection_date
    req.actual_inspection_date = actual_date
    if notes and notes.strip():
        existing_notes = req.notes or ""
        req.notes = f"{existing_notes}\n[Actual Inspection {actual_date.isoformat()}]: {notes.strip()}".strip()
    req.updated_by = actor
    req.updated_at = datetime.now(timezone.utc)

    close_psi_alerts(db, req.request_id, (PSI_DAILY_CATEGORY,))
    db.commit()
    db.refresh(req)

    AuditLogService(db).log_activity(
        entity_type="InspectionRequest",
        entity_id=req.request_id,
        entity_code=req.request_code,
        action="RECORD_ACTUAL_DATE",
        performed_by=actor,
        old_data={"actual_inspection_date": old_date.isoformat() if old_date else None},
        new_data={"actual_inspection_date": actual_date.isoformat(), "notes": notes},
    )
    return req
