from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import List, Dict, Any, Optional

from fastapi import HTTPException, status

# Language-neutral error codes of this module (detail = {"code", "message" (Arabic), **params}). Registered in
# docs/plans/review-shared-needs.md "## 09 shared needs"; plain dicts until the shared catalog has them.
SETTLEMENT_NOT_EDITABLE = "SETTLEMENT_NOT_EDITABLE"
SETTLEMENT_FX_RATE_MISSING = "SETTLEMENT_FX_RATE_MISSING"
SETTLEMENT_FX_RATE_CHANGED = "SETTLEMENT_FX_RATE_CHANGED"
INVOICES_ALREADY_SETTLED = "INVOICES_ALREADY_SETTLED"
JOURNAL_UNBALANCED = "JOURNAL_UNBALANCED"
SETTLEMENT_DUPLICATE_ACTIVE = "SETTLEMENT_DUPLICATE_ACTIVE"
IMPORT_FILE_CLOSED = "IMPORT_FILE_CLOSED"
SETTLEMENT_CURRENCY_MISSING = "SETTLEMENT_CURRENCY_MISSING"
SETTLEMENT_MANUAL_ROWS_NOT_AGGREGATED = "SETTLEMENT_MANUAL_ROWS_NOT_AGGREGATED"
INVOICES_NOT_SETTLED = "INVOICES_NOT_SETTLED"
INVOICES_NOT_READY = "INVOICES_NOT_READY"
SETTLEMENT_NO_ITEMS = "SETTLEMENT_NO_ITEMS"
SETTLEMENT_RESERVED_INVOICE_NO = "SETTLEMENT_RESERVED_INVOICE_NO"
SETTLEMENT_NOT_APPROVED = "SETTLEMENT_NOT_APPROVED"
SETTLEMENT_ACTUAL_FOB_MISSING = "SETTLEMENT_ACTUAL_FOB_MISSING"
SETTLEMENT_CUSTOMS_COMPONENTS_INCOMPLETE = "SETTLEMENT_CUSTOMS_COMPONENTS_INCOMPLETE"
SETTLEMENT_CUSTOMS_LOCAL_ESTIMATE_ONLY = "SETTLEMENT_CUSTOMS_LOCAL_ESTIMATE_ONLY"
RECALC_ADJUSTMENT_PREFIX = "RECALC-ADJ-"

DUTY_COMPONENT_TOLERANCE_EGP = 0.01
DUTY_COMPONENT_LABELS_AR: Dict[str, str] = {
    "import_duty_amount": "ضريبة الوارد (import_duty_amount)",
    "vat_amount": "ضريبة القيمة المضافة (vat_amount)",
    "schedule_tax_amount": "ضريبة الجدول (schedule_tax_amount)",
    "development_fee_amount": "رسم التنمية (development_fee_amount)",
    "customs_service_fees": "رسوم الخدمات الجمركية / نافذة (customs_service_fees)",
    "wht_amount": "ضريبة أ.ت.ص (wht_amount)",
    "lab_service_fees": "رسوم الفحص والمعامل / م82 (lab_service_fees)",
}
DUTY_COMPONENT_LABELS_EN: Dict[str, str] = {
    "import_duty_amount": "Import Duty (import_duty_amount)",
    "vat_amount": "VAT (vat_amount)",
    "schedule_tax_amount": "Schedule Tax (schedule_tax_amount)",
    "development_fee_amount": "Development Fee (development_fee_amount)",
    "customs_service_fees": "Customs Service / Nafeza Fees (customs_service_fees)",
    "wht_amount": "Commercial & Industrial Profit Tax / WHT (wht_amount)",
    "lab_service_fees": "Inspection & Lab Fees / Art. 82 (lab_service_fees)",
}

from modules.common.validators import ensure_file_open

LOCKED_SETTLEMENT_STATUSES = ("Approved", "Closed")
# ImportFile.financial_settlement_status values at or after the CLO-01 invoices settlement.
SETTLED_FILE_STATUSES = ("INVOICES_SETTLED", "COST_ALLOCATED", "CLOSED")

# Odoo journal balance tolerance (Q10).
JOURNAL_BALANCE_TOLERANCE_EGP = 0.01


def coded_error(status_code: int, code: str, message_ar: str, **params: Any) -> HTTPException:
    return HTTPException(status_code=status_code, detail={"code": code, "message": message_ar, **params})


def validate_expense_invoice(invoice_no: str, amount_fx: float, exchange_rate: float) -> None:
    if not invoice_no or not invoice_no.strip():
        raise HTTPException(status_code=400, detail="يلزم إدخال رقم الفاتورة أو الإيصال المالي للمصروف.")
    if amount_fx <= 0:
        raise HTTPException(status_code=400, detail="مبلغ الفاتورة يجب أن يكون أكبر من الصفر.")
    if exchange_rate <= 0:
        raise HTTPException(status_code=400, detail="سعر الصرف يجب أن يكون أكبر من الصفر.")


def validate_items_allocation_readiness(items: List[Any]) -> None:
    """Approve requires at least one item line to allocate landed cost onto (BE09-T06)."""
    if not items or len(items) == 0:
        raise coded_error(
            status.HTTP_409_CONFLICT,
            SETTLEMENT_NO_ITEMS,
            "لا توجد أصناف بضاعة في ملف الشحنة لاحتساب وتوزيع تكلفة الوصول الفعلية.",
        )


def ensure_invoices_settled(imp: Any) -> None:
    """Approve requires the import file to have its invoices settled in CLO-01 first (BE09-T06)."""
    current = imp.financial_settlement_status or ""
    if current != "INVOICES_SETTLED":
        raise coded_error(
            status.HTTP_409_CONFLICT,
            INVOICES_NOT_SETTLED,
            f"لا يمكن اعتماد تكلفة الوصول الفعلية للملف {imp.import_file_code}: يلزم إتمام وتأكيد تسوية الفواتير (CLO-01) أولاً (الحالة الحالية: {current or 'لم تبدأ'}).",
            status=current,
            import_file_code=imp.import_file_code,
        )


def ensure_settlement_editable(record: Any) -> None:
    """Approved / Closed settlements are frozen: PUT and /recalculate are refused (FS-03). Approval goes only
    through approve-actual-landed-cost; the recalculation engine keeps its justified path (Q1)."""
    current = record.status or ""
    if current in LOCKED_SETTLEMENT_STATUSES:
        raise coded_error(
            status.HTTP_409_CONFLICT,
            SETTLEMENT_NOT_EDITABLE,
            f"لا يمكن تعديل أو إعادة احتساب التسوية {record.settlement_code} لأنها في حالة ({current}).",
            status=current,
            settlement_code=record.settlement_code,
        )


def ensure_settlement_approved(record: Any) -> None:
    """Odoo export requires an Approved settlement (BE09-T11)."""
    current = record.status or ""
    if current != "Approved":
        raise coded_error(
            status.HTTP_409_CONFLICT,
            SETTLEMENT_NOT_APPROVED,
            f"لا يمكن تصدير التسوية {record.settlement_code} لأنها في حالة ({current}). يلزم اعتماد تكلفة الوصول الفعلية أولاً.",
            status=current,
            settlement_code=record.settlement_code,
        )


def ensure_no_other_active_settlement(existing: Optional[Any], settlement_id: int) -> None:
    """Restore must not create a second active settlement on the same import file (FS-11)."""
    if existing is not None and existing.settlement_id != settlement_id:
        raise coded_error(
            status.HTTP_409_CONFLICT,
            SETTLEMENT_DUPLICATE_ACTIVE,
            f"لا يمكن استرجاع التسوية: توجد تسوية نشطة أخرى ({existing.settlement_code}) لنفس ملف الشحنة.",
            settlement_code=existing.settlement_code,
        )


def duplicate_active_error(import_file_id: Optional[int] = None, settlement_code: Optional[str] = None) -> HTTPException:
    return coded_error(
        status.HTTP_409_CONFLICT,
        SETTLEMENT_DUPLICATE_ACTIVE,
        "توجد بالفعل تسوية مالية نشطة لهذا الملف. لا يمكن إنشاء أكثر من تسوية نشطة لنفس ملف الشحنة.",
        import_file_id=import_file_id,
        settlement_code=settlement_code or "-",
    )


COST_APPROVED_FILE_STATUSES = ("COST_ALLOCATED", "CLOSED")


def ensure_cost_not_approved(imp: Any, settlement: Optional[Any]) -> None:
    """Approve once: an Approved / Closed settlement, or a file already at COST_ALLOCATED / CLOSED, is frozen
    (review 2 #2). Later corrections go through the justified recalculation path (Q1)."""
    if settlement is not None:
        ensure_settlement_editable(settlement)
    current = imp.financial_settlement_status or ""
    if current in COST_APPROVED_FILE_STATUSES:
        raise coded_error(
            status.HTTP_409_CONFLICT,
            SETTLEMENT_NOT_EDITABLE,
            f"تم اعتماد تكلفة الوصول الفعلية للملف {imp.import_file_code} من قبل (الحالة: {current}).",
            status=current,
            import_file_code=imp.import_file_code,
        )


def ensure_invoices_not_settled(imp: Any) -> None:
    """CLO-01 confirmation runs once per file (FS-12)."""
    current = imp.financial_settlement_status or ""
    if current in SETTLED_FILE_STATUSES:
        raise coded_error(
            status.HTTP_409_CONFLICT,
            INVOICES_ALREADY_SETTLED,
            f"تم اعتماد تسوية فواتير الملف {imp.import_file_code} من قبل (الحالة: {current}).",
            import_file_code=imp.import_file_code,
            status=current,
        )


def fx_rate_missing_error(
    currency: Optional[str],
    on_date: date,
    item_ref: Optional[str] = None,
) -> HTTPException:
    ccy_label = currency or "-"
    date_str = on_date.isoformat()
    if item_ref:
        msg_ar = (
            f"لا يوجد سعر صرف مسجل للبند ({item_ref}) بعملة {ccy_label} بتاريخ {date_str}. "
            "يرجى إدخال سعر الصرف في شاشة العملات قبل احتساب التسوية."
        )
        msg_en = (
            f"No exchange rate registered for item ({item_ref}) in {ccy_label} on {date_str}. "
            "Please enter the exchange rate in the Currencies screen before calculating the settlement."
        )
        return coded_error(
            status.HTTP_409_CONFLICT,
            SETTLEMENT_FX_RATE_MISSING,
            msg_ar,
            message_en=msg_en,
            currency=currency,
            on_date=date_str,
            item_ref=item_ref,
        )
    msg_ar = (
        f"لا يوجد سعر صرف مسجل للعملة {ccy_label} بتاريخ {date_str}. "
        "يرجى إدخال سعر الصرف في شاشة العملات قبل احتساب التسوية."
    )
    msg_en = (
        f"No exchange rate registered for {ccy_label} on {date_str}. "
        "Please enter the exchange rate in the Currencies screen before calculating the settlement."
    )
    return coded_error(
        status.HTTP_409_CONFLICT,
        SETTLEMENT_FX_RATE_MISSING,
        msg_ar,
        message_en=msg_en,
        currency=currency,
        on_date=date_str,
    )


def _format_rate_text(rate: Decimal) -> str:
    """Format Decimal FX rate cleanly without scientific notation or trailing zeros."""
    normalized = rate.normalize()
    text = format(normalized, "f")
    return "0" if text == "-0" else text


def fx_rate_changed_error(
    currency: str,
    on_date: date,
    *,
    confirmed_rate: Optional[Decimal],
    live_rate: Decimal,
    item_ref: Optional[str] = None,
) -> HTTPException:
    date_str = on_date.isoformat()
    confirmed_str = _format_rate_text(confirmed_rate) if confirmed_rate is not None else None
    live_str = _format_rate_text(live_rate)
    if confirmed_str is None:
        if item_ref:
            msg_ar = (
                f"تم رصد سعر صرف جديد غير مؤكد للبند ({item_ref}) بعملة {currency} بتاريخ {date_str} "
                f"(السعر الحالي: {live_str}). يرجى إعادة تأكيد تسوية الفواتير قبل اعتماد تكلفة الوصول الفعلية."
            )
            msg_en = (
                f"New exchange rate required for item ({item_ref}) in {currency} on {date_str} "
                f"that was not present in the confirmed settlement snapshot (live: {live_str}). "
                "Please re-confirm invoices settlement before approving actual landed cost."
            )
            return coded_error(
                status.HTTP_409_CONFLICT,
                SETTLEMENT_FX_RATE_CHANGED,
                msg_ar,
                message_en=msg_en,
                currency=currency,
                on_date=date_str,
                confirmed_rate=None,
                live_rate=live_str,
                item_ref=item_ref,
            )
        msg_ar = (
            f"تم رصد سعر صرف جديد غير مؤكد للعملة {currency} بتاريخ {date_str} "
            f"(السعر الحالي: {live_str}). يرجى إعادة تأكيد تسوية الفواتير قبل اعتماد تكلفة الوصول الفعلية."
        )
        msg_en = (
            f"New exchange rate required for {currency} on {date_str} "
            f"that was not present in the confirmed settlement snapshot (live: {live_str}). "
            "Please re-confirm invoices settlement before approving actual landed cost."
        )
        return coded_error(
            status.HTTP_409_CONFLICT,
            SETTLEMENT_FX_RATE_CHANGED,
            msg_ar,
            message_en=msg_en,
            currency=currency,
            on_date=date_str,
            confirmed_rate=None,
            live_rate=live_str,
        )
    if item_ref:
        msg_ar = (
            f"تغيّر سعر الصرف للبند ({item_ref}) بعملة {currency} بتاريخ {date_str} "
            f"منذ تأكيد التسوية (المؤكد: {confirmed_str}، الحالي: {live_str}). "
            "يرجى إعادة تأكيد تسوية الفواتير قبل اعتماد تكلفة الوصول الفعلية."
        )
        msg_en = (
            f"Exchange rate for item ({item_ref}) in {currency} on {date_str} changed since confirmation "
            f"(confirmed: {confirmed_str}, live: {live_str}). "
            "Please re-confirm invoices settlement before approving actual landed cost."
        )
        return coded_error(
            status.HTTP_409_CONFLICT,
            SETTLEMENT_FX_RATE_CHANGED,
            msg_ar,
            message_en=msg_en,
            currency=currency,
            on_date=date_str,
            confirmed_rate=confirmed_str,
            live_rate=live_str,
            item_ref=item_ref,
        )
    msg_ar = (
        f"تغيّر سعر الصرف للعملة {currency} بتاريخ {date_str} "
        f"منذ تأكيد التسوية (المؤكد: {confirmed_str}، الحالي: {live_str}). "
        "يرجى إعادة تأكيد تسوية الفواتير قبل اعتماد تكلفة الوصول الفعلية."
    )
    msg_en = (
        f"Exchange rate for {currency} on {date_str} changed since confirmation "
        f"(confirmed: {confirmed_str}, live: {live_str}). "
        "Please re-confirm invoices settlement before approving actual landed cost."
    )
    return coded_error(
        status.HTTP_409_CONFLICT,
        SETTLEMENT_FX_RATE_CHANGED,
        msg_ar,
        message_en=msg_en,
        currency=currency,
        on_date=date_str,
        confirmed_rate=confirmed_str,
        live_rate=live_str,
    )


def ensure_journal_balanced(entry: Any) -> None:
    """An unbalanced journal is never exported (FS-14)."""
    if entry.difference > JOURNAL_BALANCE_TOLERANCE_EGP:
        raise coded_error(
            status.HTTP_409_CONFLICT,
            JOURNAL_UNBALANCED,
            f"قيد اليومية غير متوازن (فرق {entry.difference:,.2f} جنيه). لا يمكن تصديره.",
            difference=entry.difference,
            settlement_code=entry.settlement_code,
        )


def currency_missing_error(source: str, invoice_no: Optional[str] = None) -> HTTPException:
    msg_ar = f"العملة غير محددة لفاتورة {source}"
    msg_en = f"Currency is missing for {source}"
    if invoice_no:
        msg_ar += f" رقم {invoice_no}"
        msg_en += f" invoice {invoice_no}"
    msg_ar += "؛ يرجى تحديد عملة صالحة وإدخال سعر الصرف عند الحاجة."
    msg_en += "; please specify a valid currency and enter its exchange rate if applicable."
    params: Dict[str, Any] = {"source": source, "message_en": msg_en}
    if invoice_no is not None:
        params["invoice_no"] = invoice_no
    return coded_error(
        status.HTTP_409_CONFLICT,
        SETTLEMENT_CURRENCY_MISSING,
        msg_ar,
        **params,
    )


def ensure_no_manual_rows(manual: List[Dict[str, Any]]) -> None:
    """Approve never drops manually entered settlement rows without aggregation (BE09-T05)."""
    if manual:
        invoice_nos = [str(e.get("invoice_no") or "") for e in manual if e.get("invoice_no")]
        raise coded_error(
            status.HTTP_409_CONFLICT,
            SETTLEMENT_MANUAL_ROWS_NOT_AGGREGATED,
            f"توجد مصاريف مسجلة يدوياً في التسوية ({', '.join(invoice_nos)}) غير موجودة ضمن فواتير الشحنة المجمعة. يلزم تجميعها أو مراجعتها قبل الاعتماد لمنع فقدان البيانات.",
            invoice_nos=invoice_nos,
        )


def customs_components_mismatch_info(
    c_duty: float,
    components: List[Any],
    duty_component_categories: Any,
    *,
    actual_duty_source: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Return discrepancy metadata when customs components do not match c_duty.

    Legacy records without a verified duty source (``actual_duty_source is None``)
    remain exempt when completely unsplit (``not components``), while partial
    non-empty components are always validated. Any record carrying a non-``None``
    source (e.g. ``NAFEZA_ACTUAL``) with ``c_duty > 0`` and empty components is
    flagged as incomplete until reconciled via ``reconcile-duty-components``.
    """
    if c_duty <= 0:
        return None
    if not components and actual_duty_source is None:
        return None
    comp_sum = round(sum(float(getattr(c, "amount_egp", 0.0) or 0.0) for c in components), 2)
    diff = round(float(c_duty) - comp_sum, 2)
    if abs(diff) <= DUTY_COMPONENT_TOLERANCE_EGP:
        return None
    present = {getattr(c, "component", None) for c in components}
    missing = [field_name for field_name, _ in duty_component_categories if field_name not in present]
    missing_ar = ", ".join(DUTY_COMPONENT_LABELS_AR.get(f, f) for f in missing) or "لا يوجد مكون صفري"
    missing_en = ", ".join(DUTY_COMPONENT_LABELS_EN.get(f, f) for f in missing) or "None (overridden/excess total)"
    return {
        "c_duty": round(float(c_duty), 2),
        "components_sum": comp_sum,
        "difference_egp": diff,
        "missing_components": missing,
        "missing_components_ar": missing_ar,
        "missing_components_en": missing_en,
    }


def ensure_customs_components_reconciled(
    expense_invoices: List[Any],
    duty_component_categories: Any,
) -> None:
    """Reject CLO-02 approval with 409 Conflict if entered customs components do not equal c_duty."""
    for inv in expense_invoices:
        if getattr(inv, "party_type", None) != "CUSTOMS":
            continue
        info = customs_components_mismatch_info(
            float(getattr(inv, "amount_egp", 0.0) or 0.0),
            list(getattr(inv, "components", None) or []),
            duty_component_categories,
            actual_duty_source=getattr(inv, "actual_duty_source", None),
        )
        if info is None:
            continue
        msg_ar = (
            f"لا يمكن اعتماد التسوية لعدم تطابق مكونات البيان الجمركي ({inv.invoice_no}): "
            f"إجمالي الجمارك المسجل {info['c_duty']:,.2f} ج.م ومجموع المكونات المدخلة "
            f"{info['components_sum']:,.2f} ج.م — الفرق {info['difference_egp']:+,.2f} ج.م. "
            f"المكونات الناقصة/غير المسجلة: {info['missing_components_ar']}. "
            "يرجى مراجعة الإدارة المالية أو مسؤول التخليص لاستكمال المكونات."
        )
        msg_en = (
            f"Cannot approve settlement: customs components mismatch on {inv.invoice_no}. "
            f"Recorded total {info['c_duty']:,.2f} EGP vs entered components {info['components_sum']:,.2f} EGP "
            f"(difference {info['difference_egp']:+,.2f} EGP). "
            f"Missing components: {info['missing_components_en']}. "
            "Please coordinate with Finance or Customs Clearance to complete the missing components."
        )
        raise coded_error(
            status.HTTP_409_CONFLICT,
            SETTLEMENT_CUSTOMS_COMPONENTS_INCOMPLETE,
            msg_ar,
            message_en=msg_en,
            invoice_no=inv.invoice_no,
            **info,
        )


def ensure_no_client_adjustment_rows(
    rows: List[Dict[str, Any]],
    stored_rows: Optional[List[Dict[str, Any]]] = None,
) -> None:
    """Only the recalculation engine creates or modifies adjustment rows (BE09-T09)."""
    stored_map: Dict[str, float] = {}
    if stored_rows:
        for s in stored_rows:
            inv = str(s.get("invoice_no") or "")
            if inv.startswith(RECALC_ADJUSTMENT_PREFIX):
                stored_map[inv] = round(float(s.get("amount_egp", 0.0) or s.get("amount_fx", 0.0) or 0.0), 2)

    for r in rows:
        inv_no = str(r.get("invoice_no") or "")
        if inv_no.startswith(RECALC_ADJUSTMENT_PREFIX):
            r_amt = round(float(r.get("amount_egp", 0.0) or r.get("amount_fx", 0.0) or 0.0), 2)
            if inv_no not in stored_map or stored_map[inv_no] != r_amt:
                raise coded_error(
                    status.HTTP_422_UNPROCESSABLE_CONTENT,
                    SETTLEMENT_RESERVED_INVOICE_NO,
                    f"رقم الفاتورة '{inv_no}' يبدأ بالبادئة المحجوزة '{RECALC_ADJUSTMENT_PREFIX}' ولا يمكن إنشاؤه أو تعديله إلا عبر محرك إعادة الاحتساب التلقائي.",
                    invoice_no=inv_no,
                )


def build_customs_local_estimate_error(
    declaration_46_no: Optional[str],
    import_file_id: int,
    invoice_no: Optional[str] = None,
) -> HTTPException:
    """Build 409 Conflict HTTPException matching SETTLEMENT_CUSTOMS_COMPONENTS_INCOMPLETE shape."""
    decl_label = (declaration_46_no or "").strip() or f"IMP-{import_file_id}"
    msg_ar = (
        f"لا يمكن اعتماد أو تجميع أو تصدير الرسوم الجمركية للإقرار ({decl_label}) لأنها مسجلة كـ «تقدير محلي» "
        f"(مسودة) فقط ولا تحتوي على قيم جمركية فعلية معتمدة. يرجى إدخال مطالبة نافذة الفعلية أولاً."
    )
    msg_en = (
        f"Cannot aggregate, approve, export, or close customs duties for Declaration 46 ({decl_label}): "
        "recorded figures are a local fallback estimate draft only without verified customs actuals."
    )
    extra: Dict[str, Any] = {
        "message_en": msg_en,
        "declaration_46_no": decl_label,
        "import_file_id": import_file_id,
    }
    if invoice_no:
        extra["invoice_no"] = invoice_no
    return coded_error(
        status.HTTP_409_CONFLICT,
        SETTLEMENT_CUSTOMS_LOCAL_ESTIMATE_ONLY,
        msg_ar,
        **extra,
    )


def ensure_customs_not_local_estimate(db: Any, import_file_id: int) -> None:
    """Reject any settlement/export/closure operation if an active clearance is LOCAL_ESTIMATE only."""
    from modules.customs_clearance.model import CustomsClearanceRecord
    from modules.customs_clearance.validators import DUTY_SOURCE_LOCAL_ESTIMATE

    local_recs = (
        db.query(CustomsClearanceRecord)
        .filter(
            CustomsClearanceRecord.import_file_id == import_file_id,
            CustomsClearanceRecord.is_active == True,
            CustomsClearanceRecord.actual_duty_source == DUTY_SOURCE_LOCAL_ESTIMATE,
        )
        .all()
    )
    if local_recs:
        first = local_recs[0]
        raise build_customs_local_estimate_error(first.declaration_46_no, import_file_id)


READINESS_BALANCE_TOLERANCE_EGP = Decimal("0.01")


def ensure_invoices_settlement_ready(
    readiness: Optional[float],
    unpaid_count: int,
    acknowledge_unpaid: bool,
    *,
    total_remaining_egp: Optional[float] = None,
) -> None:
    """CLO-01 confirm gates on the remaining EGP balance (> 0.01), never on a rounded percentage.
    If ``total_remaining_egp`` is unavailable (None), fail closed and require acknowledgement."""
    if total_remaining_egp is None:
        needs_ack = True
        rem_display = "غير متاح"
    else:
        rem_dec = Decimal(str(total_remaining_egp)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        needs_ack = rem_dec > READINESS_BALANCE_TOLERANCE_EGP
        rem_display = f"{rem_dec:,.2f} ج.م"
    if needs_ack and not acknowledge_unpaid:
        pct_label = f"{readiness:.2f}%" if readiness is not None else "غير متاحة"
        raise coded_error(
            status.HTTP_409_CONFLICT,
            INVOICES_NOT_READY,
            (
                f"المتبقي غير المسدد ({rem_display}) يتجاوز الحد المسموح (0.01 ج.م) "
                f"— نسبة الجاهزية ({pct_label})، عدد الفواتير غير المسددة ({unpaid_count}). "
                "يرجى سداد الفواتير أو تأكيد التسوية مع الإقرار بوجود مبالغ غير مسددة."
            ),
            readiness=readiness,
            total_remaining_egp=total_remaining_egp,
            unpaid_count=unpaid_count,
        )

