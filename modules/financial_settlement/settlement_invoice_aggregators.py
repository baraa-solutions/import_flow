"""
Settlement Invoice Aggregators
modules/financial_settlement/settlement_invoice_aggregators.py

Extracted sub-aggregators for aggregate_shipment_invoices_service,
scans specific operational modules (Freight, Insurance, Customs, Clearance,
Logistics Services, Inland Transport, Demurrage) to generate unified ledger items.
"""

from __future__ import annotations

import logging
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from modules.financial_settlement.landed_cost_engine_service import (
    DUTY_COMPONENT_CATEGORIES,
    PAYMENT_STATUS_UNKNOWN,
    SettlementFx,
    WHT_RATE_MISSING_WARNING,
    _as_date,
    cairo_date,
    cairo_today,
)
from modules.financial_settlement.model import (
    WHT_CLEARANCE_SERVICES,
    WHT_TRANSPORT_SERVICES,
)

WHT_RATE_NOT_CONFIGURED = "WHT_RATE_NOT_CONFIGURED"

from modules.common import enum_codes
from modules.common.withholding_tax import amounts, taxable_base
from modules.external_service_providers.model import ExternalServiceProvider
from modules.common.decimal_money import q_money, to_decimal
from modules.common.incoterm_freight_rules import (
    EXPORTER_PAYS_FREIGHT,
    is_insurance_included,
    normalize_incoterm,
)
from modules.cargo_insurance.model import CargoInsuranceCertificate
from modules.customs_clearance.model import ClearanceExpenseInvoice, CustomsClearanceRecord
from modules.customs_clearance.validators import (
    DUTY_SOURCE_LOCAL_ESTIMATE,
    DUTY_SOURCE_NAFEZA_ACTUAL,
    build_actual_duty_zero_conflict_error,
    has_conflicting_zero_actual_duty,
)
from modules.demurrage_detention.model import DemurrageTracking
from modules.financial_settlement.schemas import (
    AggregatedInvoiceItemSchema,
    CustomsDutyComponentSchema,
    SettlementMessage,
)
from modules.financial_settlement.validators import (
    SETTLEMENT_CURRENCY_MISSING,
    SETTLEMENT_CUSTOMS_COMPONENTS_INCOMPLETE,
    SETTLEMENT_FX_RATE_MISSING,
    build_customs_local_estimate_error,
    currency_missing_error,
    customs_components_mismatch_info,
)
from modules.freight_booking.model import ShipmentBooking
from modules.inland_transport.model import InlandTransportBooking
from modules.logistics_invoices.model import LogisticsServiceInvoice
from modules.financial_settlement.repository import get_effective_tax_rate

def get_wht_rate_percent(db: Session, tax_code: str, on_date: Optional[date] = None) -> Optional[float]:
    record = get_effective_tax_rate(db, tax_code, on_date or cairo_today())
    return float(record.rate_percent) if record is not None else None

logger = logging.getLogger(__name__)


def _wht_missing_warning(tax_code: str, on_date: date, invoice_no: Optional[str]) -> str:
    return (
        f"لا توجد نسبة خصم من المنبع ({tax_code}) سارية بتاريخ {on_date.isoformat()}: "
        f"لم يتم احتساب خصم على الفاتورة {invoice_no or '-'}"
    )


def _calc_wht_amount(amount_egp: float, rate_percent: float) -> float:
    return float(amounts(amount_egp, False, 0, True, rate_percent).withheld)


def _taxable_provider(provider) -> bool:
    return bool(provider and not provider.is_foreign and provider.wht_subject)


def _named_carrier(db: Session, name: str | None):
    """Legacy import-file summaries only record a name. Never guess among matches."""
    if not name or not name.strip():
        return None
    rows = db.query(ExternalServiceProvider).filter(
        ExternalServiceProvider.partner_name == name.strip(),
        ExternalServiceProvider.is_active.is_(True),
    ).limit(2).all()
    return rows[0] if len(rows) == 1 else None


def _invoice_subject(invoice, master) -> bool:
    if master is not None and master.is_foreign:
        return False
    if invoice.wht_subject is not None:
        return bool(invoice.wht_subject and invoice.wht_deducted)
    # Legacy rows have no subject snapshot. Retain an explicitly recorded deduction
    # unless the linked master rules it out. No database mutation on this read.
    return bool(invoice.wht_deducted and (master is None or master.wht_subject is not False))


def _fx_warning_from_exc(exc: HTTPException) -> Optional[SettlementMessage]:
    if not isinstance(exc.detail, dict):
        return None
    code = exc.detail.get("code")
    if code not in (SETTLEMENT_FX_RATE_MISSING, SETTLEMENT_CURRENCY_MISSING):
        return None
    params = {k: v for k, v in exc.detail.items() if k not in ("code", "message", "message_en")}
    return SettlementMessage(code=code, params=params, severity="warning")


def _resolve_rate(
    fx: SettlementFx,
    currency: str,
    on_date: Optional[date],
    item_ref: str,
    *,
    preview: bool = False,
    messages: Optional[List[SettlementMessage]] = None,
) -> Optional[float]:
    try:
        return fx.rate(currency, on_date, item_ref=item_ref)
    except HTTPException as exc:
        warning = _fx_warning_from_exc(exc) if preview else None
        if warning is None:
            raise
        if messages is not None:
            messages.append(warning)
        return None


def aggregate_freight_invoices(
    db: Session,
    import_file_id: int,
    fx: SettlementFx,
    imp: Any,
    *,
    preview: bool = False,
    messages: Optional[List[SettlementMessage]] = None,
) -> List[AggregatedInvoiceItemSchema]:
    """Scans ShipmentBooking records and extracts freight, CFS stripping, and specialized storage invoices."""
    invoices: List[AggregatedInvoiceItemSchema] = []
    inco = normalize_incoterm(
        getattr(imp, "incoterm_code", None) or getattr(imp, "incoterm", None)
    )
    freight_seller_paid = inco in EXPORTER_PAYS_FREIGHT if inco else None
    freight_payer = (
        "Seller" if freight_seller_paid is True else ("Importer" if freight_seller_paid is False else None)
    )
    bookings = (
        db.query(ShipmentBooking)
        .filter(
            ShipmentBooking.import_file_id == import_file_id,
            ShipmentBooking.is_active == True,
        )
        .all()
    )

    for b in bookings:
        amt_usd = float(b.total_freight_cost_usd or 0.0)
        if amt_usd > 0:
            inv_no = b.booking_confirmation_no or f"FRT-{b.booking_code}"
            frt_rate = _resolve_rate(
                fx, "USD", cairo_date(b.booking_confirmation_date), inv_no,
                preview=preview, messages=messages,
            )
            amt_egp = round(amt_usd * frt_rate, 2) if frt_rate is not None else None
            invoices.append(
                AggregatedInvoiceItemSchema(
                    invoice_id=f"FRT-{b.booking_id}",
                    invoice_no=inv_no,
                    invoice_date=(
                        str(b.booking_confirmation_date.date())
                        if b.booking_confirmation_date
                        else (str(b.created_at.date()) if b.created_at else str(cairo_today()))
                    ),
                    party_type="CARRIER",
                    party_type_ar="وكيل الشحن / الخط الملاحي",
                    party_name=b.freight_forwarder_name or b.shipping_line_name or "وكيل الشحن الدولي",
                    category="Ocean/Air Freight",
                    category_ar="نولون الشحن الدولي ومصاريف الشحن",
                    currency="USD",
                    exchange_rate=frt_rate,
                    amount_fc=amt_usd,
                    amount_egp=amt_egp,
                    paid_amount_egp=amt_egp if amt_egp is not None else 0.0,
                    remaining_amount_egp=0.0 if amt_egp is not None else None,
                    payment_status="PAID" if amt_egp is not None else "UNPAID",
                    payment_reference=b.bill_of_lading_no or b.booking_code,
                    withholding_tax_rate=0.0,
                    withholding_tax_amount_egp=0.0,
                    net_payable_egp=amt_egp,
                    source_module="Freight Booking",
                    notes=f"نولون بوليصة {b.bill_of_lading_no or b.booking_code}",
                    payer=freight_payer,
                    is_seller_paid=freight_seller_paid,
                )
            )

        # CFS Stripping Fees (SEA_LCL Modalities)
        strip_fee = float(getattr(b, "stripping_fees_egp", 0.0) or 0.0)
        if strip_fee > 0:
            invoices.append(
                AggregatedInvoiceItemSchema(
                    invoice_id=f"CFS-STRIP-{b.booking_id}",
                    invoice_no=f"CFS-STRIP-{b.booking_code}",
                    invoice_date=(
                        str(b.booking_confirmation_date.date())
                        if b.booking_confirmation_date
                        else (str(b.created_at.date()) if b.created_at else str(cairo_today()))
                    ),
                    party_type="CARRIER",
                    party_type_ar="محطة الحاويات / وكيل الشحن",
                    party_name=b.cfs_terminal_name or b.freight_forwarder_name or "محطة فرز وتفريغ الحاويات (CFS)",
                    category="CFS Stripping & Deconsolidation",
                    category_ar="رسوم الفرز بمحطة الحاويات",
                    category_code="CFS_STRIPPING_FEE",
                    currency="EGP",
                    exchange_rate=1.0,
                    amount_fc=strip_fee,
                    amount_egp=strip_fee,
                    paid_amount_egp=strip_fee,
                    remaining_amount_egp=0.0,
                    payment_status="PAID",
                    payment_reference=b.bill_of_lading_no or b.booking_code,
                    withholding_tax_rate=0.0,
                    withholding_tax_amount_egp=0.0,
                    net_payable_egp=strip_fee,
                    source_module="Freight Booking (CFS)",
                    notes=f"رسوم تفريغ وفرز الحاوية المشتركة (LCL CFS) - بوليصة {b.bill_of_lading_no or b.booking_code}",
                )
            )

        # Specialized storage charges excluded from freight total (AIRPORT_STORAGE, CFS_STORAGE_FEE)
        if getattr(b, "cost_charges_data", None):
            for ch_idx, charge in enumerate(b.cost_charges_data):
                c_dict = dict(charge if isinstance(charge, dict) else charge.model_dump())
                c_cat = str(c_dict.get("charge_category") or "").strip().upper()
                c_type = str(c_dict.get("charge_type") or "").strip()
                c_type_upper = c_type.upper()
                c_type_lower = c_type.lower()
                if c_cat == "STORAGE" or any(s in c_type_upper for s in ["STORAGE", "أرضيات", "تخزين", "قرية البضائع", "مستودع الفرز"]):
                    ch_amt_usd = float(c_dict.get("amount_usd") or 0.0)
                    ch_total = float(c_dict.get("total") or 0.0)
                    ch_ccy = str(c_dict.get("currency") or "USD").upper()
                    stor_inv_no = f"STOR-{b.booking_confirmation_no or b.booking_code}-{ch_idx+1}"
                    if ch_amt_usd > 0 or ch_total > 0:
                        if ch_ccy == "USD":
                            ch_rate = _resolve_rate(
                                fx, "USD", cairo_date(b.booking_confirmation_date), stor_inv_no,
                                preview=preview, messages=messages,
                            )
                            ch_fc = ch_amt_usd
                            ch_egp: Optional[float] = round(ch_amt_usd * ch_rate, 2) if ch_rate is not None else None
                        elif ch_ccy == "EGP":
                            ch_egp = round(ch_total, 2)
                            ch_fc = ch_total
                            ch_rate = 1.0
                        else:
                            ch_rate = _resolve_rate(
                                fx, ch_ccy, cairo_date(b.booking_confirmation_date), stor_inv_no,
                                preview=preview, messages=messages,
                            )
                            ch_fc = ch_total
                            ch_egp = round(ch_total * ch_rate, 2) if ch_rate is not None else None

                        ship_mode = (getattr(imp, "shipment_mode", None) or getattr(imp, "shipping_mode", None) or "").lower()
                        if any(w in c_type_lower for w in ["airport", "مطار", "قرية البضائع"]) or "air" in ship_mode:
                            spec_code = "AIRPORT_STORAGE"
                            spec_cat = "Airport Cargo Storage"
                            spec_ar = "أرضيات قرية البضائع بالمطار"
                        else:
                            spec_code = "CFS_STORAGE_FEE"
                            spec_cat = "CFS Warehouse Storage"
                            spec_ar = "أرضيات مستودع الفرز الجمركي"

                        invoices.append(
                            AggregatedInvoiceItemSchema(
                                invoice_id=f"FRT-STOR-{b.booking_id}-{ch_idx+1}",
                                invoice_no=stor_inv_no,
                                invoice_date=(
                                    str(b.booking_confirmation_date.date())
                                    if b.booking_confirmation_date
                                    else (str(b.created_at.date()) if b.created_at else str(cairo_today()))
                                ),
                                party_type="CARRIER",
                                party_type_ar="وكيل الشحن / مستودع التخزين",
                                party_name=b.freight_forwarder_name or b.shipping_line_name or "مستودع التخزين والأرضيات",
                                category=spec_cat,
                                category_ar=spec_ar,
                                category_code=spec_code,
                                currency=ch_ccy,
                                exchange_rate=ch_rate,
                                amount_fc=ch_fc,
                                amount_egp=ch_egp,
                                paid_amount_egp=ch_egp if ch_egp is not None else 0.0,
                                remaining_amount_egp=0.0 if ch_egp is not None else None,
                                payment_status="PAID" if ch_egp is not None else "UNPAID",
                                payment_reference=b.bill_of_lading_no or b.booking_code,
                                withholding_tax_rate=0.0,
                                withholding_tax_amount_egp=0.0,
                                net_payable_egp=ch_egp,
                                source_module="Freight Booking (Storage)",
                                notes=f"{c_type} - بوليصة {b.bill_of_lading_no or b.booking_code}",
                            )
                        )

    return invoices


def aggregate_insurance_invoices(
    db: Session,
    import_file_id: int,
    fx: SettlementFx,
    *,
    preview: bool = False,
    messages: Optional[List[SettlementMessage]] = None,
    incoterm: Optional[str] = None,
) -> List[AggregatedInvoiceItemSchema]:
    """Scans CargoInsuranceCertificate records and builds insurance ledger rows."""
    invoices: List[AggregatedInvoiceItemSchema] = []
    inco = normalize_incoterm(incoterm)
    ins_seller_paid = is_insurance_included(inco) if inco else None
    ins_payer = (
        "Seller" if ins_seller_paid is True else ("Importer" if ins_seller_paid is False else None)
    )
    certs = (
        db.query(CargoInsuranceCertificate)
        .filter(
            CargoInsuranceCertificate.import_file_id == import_file_id,
            CargoInsuranceCertificate.is_active == True,
        )
        .all()
    )

    for c in certs:
        prem = float(c.total_payable_premium or 0.0)
        if prem > 0:
            inv_no = c.policy_number or c.certificate_code
            ins_ccy = (c.currency or "EGP").upper()
            if ins_ccy == "EGP":
                c_rate: Optional[float] = 1.0
            elif c.exchange_rate and float(c.exchange_rate) != 1.0:
                c_rate = float(c.exchange_rate)
            else:
                c_rate = _resolve_rate(
                    fx, ins_ccy, cairo_date(c.created_at), inv_no,
                    preview=preview, messages=messages,
                )
            amt_egp: Optional[float] = round(prem * c_rate, 2) if c_rate is not None else None
            invoices.append(
                AggregatedInvoiceItemSchema(
                    invoice_id=f"INS-{c.certificate_id}",
                    invoice_no=inv_no,
                    invoice_date=str(c.created_at.date()),
                    party_type="INSURANCE",
                    party_type_ar="شركة التأمين البحري",
                    party_name=c.insurance_company_name or "شركة التأمين البحري",
                    category="Marine Insurance",
                    category_ar="وثيقة التأمين البحري الشامل",
                    currency=c.currency or "EGP",
                    exchange_rate=c_rate,
                    amount_fc=prem,
                    amount_egp=amt_egp,
                    paid_amount_egp=amt_egp if amt_egp is not None else 0.0,
                    remaining_amount_egp=0.0 if amt_egp is not None else None,
                    payment_status="PAID" if amt_egp is not None else "UNPAID",
                    payment_reference=inv_no,
                    withholding_tax_rate=0.0,
                    withholding_tax_amount_egp=0.0,
                    net_payable_egp=amt_egp,
                    source_module="Cargo Insurance",
                    notes=f"وثيقة تأمين بحري تغطية {c.coverage_clause}",
                    payer=ins_payer,
                    is_seller_paid=ins_seller_paid,
                )
            )

    return invoices


def aggregate_customs_invoices(
    db: Session,
    import_file_id: int,
    fx: SettlementFx,
    imp: Any,
    messages: Optional[List[SettlementMessage]] = None,
    *,
    preview: bool = False,
) -> List[AggregatedInvoiceItemSchema]:
    """Scans CustomsClearanceRecord and fallback import file records for duties and delivery order fees."""
    invoices: List[AggregatedInvoiceItemSchema] = []
    clearances = (
        db.query(CustomsClearanceRecord)
        .filter(
            CustomsClearanceRecord.import_file_id == import_file_id,
            CustomsClearanceRecord.is_active == True,
        )
        .all()
    )

    has_customs_inv = False
    for cl in clearances:
        source = getattr(cl, "actual_duty_source", None)
        if source == DUTY_SOURCE_LOCAL_ESTIMATE:
            raise build_customs_local_estimate_error(cl.declaration_46_no, import_file_id)
        if has_conflicting_zero_actual_duty(cl):
            raise build_actual_duty_zero_conflict_error(cl, import_file_id=import_file_id)
        if source == DUTY_SOURCE_NAFEZA_ACTUAL and cl.actual_duty_total is not None:
            assessed_total = float(cl.actual_duty_total)
        else:
            assessed_total = float(cl.actual_duty_total or cl.total_duty_payable or 0.0)
        paid = float(cl.duty_paid_amount or 0.0)
        if source == DUTY_SOURCE_NAFEZA_ACTUAL and assessed_total == 0.0:
            has_customs_inv = True
            c_duty = 0.0
        else:
            c_duty = round(assessed_total or paid, 2)
        if c_duty > 0:
            has_customs_inv = True
            rem = max(0.0, c_duty - paid)
            p_stat = "PAID" if rem == 0 else ("PARTIAL" if paid > 0 else "UNPAID")
            customs_components: List[CustomsDutyComponentSchema] = []
            for field_name, cat in DUTY_COMPONENT_CATEGORIES:
                val = float(getattr(cl, field_name, 0.0) or 0.0)
                if val > 0:
                    customs_components.append(
                        CustomsDutyComponentSchema(
                            component=field_name,
                            category=cat,
                            amount_egp=val,
                        )
                    )
            inv_no = cl.sadad_number or cl.declaration_46_no or cl.bank_receipt_no or f"DECL46-{imp.import_file_code}"
            mismatch = customs_components_mismatch_info(
                c_duty,
                customs_components,
                DUTY_COMPONENT_CATEGORIES,
                actual_duty_source=source,
            )
            if mismatch is not None and messages is not None:
                messages.append(
                    SettlementMessage(
                        code=SETTLEMENT_CUSTOMS_COMPONENTS_INCOMPLETE,
                        severity="warning",
                        params={"invoice_no": inv_no, **mismatch},
                    )
                )
            invoices.append(
                AggregatedInvoiceItemSchema(
                    invoice_id=f"CUST-{cl.customs_clearance_id}",
                    invoice_no=inv_no,
                    invoice_date=(
                        str(cl.payment_date.date())
                        if cl.payment_date
                        else (str(cl.declaration_46_date.date()) if cl.declaration_46_date else None)
                    ),
                    party_type="CUSTOMS",
                    party_type_ar="مصلحة الجمارك المصرية",
                    party_name=cl.customs_office_name or "مصلحة الجمارك المصرية (منظومة نافذة)",
                    category="Customs Duties & Taxes",
                    category_ar="الرسوم والضرائب الجمركية (إقرار 46 / سداد)",
                    currency="EGP",
                    exchange_rate=1.0,
                    amount_fc=c_duty,
                    amount_egp=c_duty,
                    paid_amount_egp=paid,
                    remaining_amount_egp=rem,
                    payment_status=p_stat,
                    payment_reference=cl.sadad_number or cl.bank_receipt_no or "إيصال سداد إلكتروني",
                    withholding_tax_rate=0.0,
                    withholding_tax_amount_egp=0.0,
                    net_payable_egp=c_duty,
                    source_module="Customs Declaration 46",
                    notes=f"سداد جمركي إقرار 46 رقم {cl.declaration_46_no or 'سداد'}",
                    components=customs_components,
                    missing_components=mismatch["missing_components"] if mismatch else [],
                    components_difference_egp=mismatch["difference_egp"] if mismatch else 0.0,
                    actual_duty_source=source,
                )
            )

        # Delivery order fees (converted at delivery order date when not in EGP, FS-10)
        if cl.delivery_order_fees and cl.delivery_order_fees > 0:
            do_fees = float(cl.delivery_order_fees)
            do_ccy = (cl.delivery_order_currency or "EGP").upper()
            do_inv_no = cl.delivery_order_number or f"DO-{imp.import_file_code}"
            if do_ccy != "EGP":
                do_rate: Optional[float] = _resolve_rate(
                    fx, do_ccy, cairo_date(cl.delivery_order_date), do_inv_no,
                    preview=preview, messages=messages,
                )
                do_egp: Optional[float] = round(do_fees * do_rate, 2) if do_rate is not None else None
            else:
                do_rate = 1.0
                do_egp = do_fees
            is_do_paid = (cl.delivery_order_status or "").lower() in ("paid and received", "paid & received", "paid", "مسدد")
            do_paid = (do_egp if is_do_paid else 0.0) if do_egp is not None else 0.0
            do_rem: Optional[float] = max(0.0, do_egp - do_paid) if do_egp is not None else None
            do_stat = "PAID" if (do_rem is not None and do_rem == 0) else "UNPAID"
            invoices.append(
                AggregatedInvoiceItemSchema(
                    invoice_id=f"DO-{cl.customs_clearance_id}",
                    invoice_no=do_inv_no,
                    invoice_date=str(cl.delivery_order_date.date()) if cl.delivery_order_date else None,
                    party_type="CARRIER",
                    party_type_ar="التوكيل الملاحي",
                    party_name=cl.shipping_agent_name or "التوكيل الملاحي",
                    category="Delivery Order Fees",
                    category_ar="رسوم إذن التسليم ومصروفات التوكيل الملاحي",
                    currency=cl.delivery_order_currency or "EGP",
                    exchange_rate=do_rate,
                    amount_fc=do_fees,
                    amount_egp=do_egp,
                    paid_amount_egp=do_paid,
                    remaining_amount_egp=do_rem,
                    payment_status=do_stat,
                    payment_reference=cl.delivery_order_payment_ref or do_inv_no,
                    withholding_tax_rate=0.0,
                    withholding_tax_amount_egp=0.0,
                    net_payable_egp=do_egp,
                    source_module="Delivery Order (CS-02)",
                    notes="رسوم ومصاريف إذن تسليم الشحنة",
                )
            )

    if not has_customs_inv and imp.customs_duty_paid_amount and imp.customs_duty_paid_amount > 0:
        c_duty = round(float(imp.customs_duty_paid_amount), 2)
        invoices.append(
            AggregatedInvoiceItemSchema(
                invoice_id="CUST-IMP",
                invoice_no=imp.customs_duty_sadad_no or imp.customs_duty_receipt_no or f"CUST-{imp.import_file_code}",
                invoice_date=str(imp.customs_duty_payment_date.date()) if imp.customs_duty_payment_date else None,
                party_type="CUSTOMS",
                party_type_ar="مصلحة الجمارك المصرية",
                party_name="مصلحة الجمارك المصرية (سداد)",
                category="Customs Duties & Taxes",
                category_ar="الرسوم والضرائب الجمركية (سداد)",
                currency="EGP",
                exchange_rate=1.0,
                amount_fc=c_duty,
                amount_egp=c_duty,
                paid_amount_egp=c_duty,
                remaining_amount_egp=0.0,
                payment_status="PAID",
                payment_reference=imp.customs_duty_sadad_no or imp.customs_duty_receipt_no or "سداد إلكتروني",
                withholding_tax_rate=0.0,
                withholding_tax_amount_egp=0.0,
                net_payable_egp=c_duty,
                source_module="Customs Declaration 46",
                notes="رسوم جمركية مسددة بنظام سداد",
            )
        )

    return invoices


def aggregate_clearance_invoices(
    db: Session,
    import_file_id: int,
    fx: SettlementFx,
    imp: Any,
    messages: List[SettlementMessage],
    wht_warnings: List[str],
    *,
    preview: bool = False,
) -> List[AggregatedInvoiceItemSchema]:
    """Scans ClearanceExpenseInvoice (CL-05) and fallback broker expenses."""
    invoices: List[AggregatedInvoiceItemSchema] = []
    cl_invoices = (
        db.query(ClearanceExpenseInvoice)
        .filter(
            ClearanceExpenseInvoice.import_file_id == import_file_id,
            ClearanceExpenseInvoice.is_active == True,
        )
        .all()
    )

    has_broker_inv = False
    for cl_inv in cl_invoices:
        has_broker_inv = True
        inv_ref = cl_inv.invoice_number or cl_inv.invoice_code
        raw_ccy = (cl_inv.currency or "").strip().upper()
        stored_rate = float(cl_inv.exchange_rate or 0.0)
        unpriced = False
        fx_repriced = False
        reported_rate: Optional[float]
        amt: Optional[float]

        if float(cl_inv.amount_fx or 0.0) > 0 and not raw_ccy:
            err = currency_missing_error("Clearance Invoice", inv_ref)
            if not preview:
                raise err
            warning = _fx_warning_from_exc(err)
            if warning is not None:
                messages.append(warning)
            reported_rate, amt, unpriced = None, None, True
            inv_ccy: Optional[str] = None
        else:
            inv_ccy = raw_ccy or "EGP"
            if inv_ccy == "EGP":
                reported_rate = stored_rate or 1.0
                amt = (
                    float(q_money(cl_inv.amount_egp))
                    if cl_inv.amount_egp
                    else float(q_money(to_decimal(cl_inv.amount_fx) * to_decimal(reported_rate)))
                )
            elif stored_rate > 0 and stored_rate != 1.0:
                reported_rate = stored_rate
                amt = (
                    float(q_money(cl_inv.amount_egp))
                    if cl_inv.amount_egp
                    else float(q_money(to_decimal(cl_inv.amount_fx) * to_decimal(stored_rate)))
                )
            else:
                # Undocumented 1.0 or missing rate on a foreign clearance invoice: never trust stored amount_egp blindly.
                resolved = _resolve_rate(
                    fx, inv_ccy, cairo_date(cl_inv.invoice_date), inv_ref,
                    preview=preview, messages=messages,
                )
                if resolved is None:
                    reported_rate, amt, unpriced = None, None, True
                else:
                    reported_rate = resolved
                    fx_repriced = True
                    amt = float(q_money(to_decimal(cl_inv.amount_fx) * to_decimal(resolved)))

        is_p = (cl_inv.payment_status or "").lower() in ("paid", "مسدد")
        is_part = "part" in (cl_inv.payment_status or "").lower()

        wht_rate = 0.0
        wht_amt = 0.0
        net: Optional[float]
        paid: float
        rem: Optional[float]
        subject: Optional[bool] = None

        if unpriced or amt is None:
            net, paid, rem = None, 0.0, None
        else:
            subject = _invoice_subject(cl_inv, cl_inv.provider)
            if fx_repriced and (to_decimal(cl_inv.vat_amount) > 0 or to_decimal(cl_inv.wht_amount) > 0):
                fx_tax_msg = (
                    f"تمت إعادة تسعير فاتورة التخليص {inv_ref} بعملة {inv_ccy}؛ "
                    "يرجى مراجعة عملة قيمة الضريبة والخصم المسجلة يدوياً."
                )
                if not preview:
                    from modules.common.errors import CodedHTTPException
                    raise CodedHTTPException(422, "WHT_VAT_INVALID", fx_tax_msg)
                messages.append(
                    SettlementMessage(
                        code="WHT_VAT_INVALID",
                        severity="warning",
                        message=fx_tax_msg,
                    )
                )
            base = taxable_base(amt, cl_inv.vat_included, cl_inv.vat_amount, subject=subject)
            if subject:
                wht_date = cairo_date(cl_inv.invoice_date) or cairo_today()
                configured = get_wht_rate_percent(db, WHT_CLEARANCE_SERVICES, wht_date)
                if configured is None and not cl_inv.wht_amount:
                    raise HTTPException(
                        status_code=409,
                        detail={
                            "code": WHT_RATE_NOT_CONFIGURED,
                            "message": (
                                f"لا توجد نسبة خصم من المنبع سارية بتاريخ {wht_date.isoformat()} لفاتورة التخليص "
                                f"{cl_inv.invoice_number or cl_inv.invoice_code}. يرجى ضبط النسبة ({WHT_CLEARANCE_SERVICES}) "
                                "أو إدخال قيمة الخصم على الفاتورة."
                            ),
                            "tax_code": WHT_CLEARANCE_SERVICES,
                            "on_date": wht_date.isoformat(),
                            "invoice_code": cl_inv.invoice_code,
                        },
                    )
                wht_rate = configured or 0.0

            wht_amt = float(q_money(cl_inv.wht_amount)) if (subject and cl_inv.wht_amount) else (_calc_wht_amount(base, wht_rate) if subject else 0.0)
            if subject and base and cl_inv.wht_amount and (cl_inv.wht_subject is not None or configured is not None):
                wht_rate = float(q_money(to_decimal(wht_amt) * 100 / base))
            net = float(q_money(base + to_decimal(cl_inv.vat_amount) - to_decimal(wht_amt)))

            paid = net if is_p else 0.0
            if is_part:
                messages.append(
                    SettlementMessage(
                        code=PAYMENT_STATUS_UNKNOWN,
                        message=f"فاتورة {inv_ref} للجهة {cl_inv.provider_name or '-'} مسددة جزئياً بدون تحديد للمبلغ المسدد بدقة",
                    )
                )
            rem = max(0.0, float(q_money(to_decimal(net) - to_decimal(paid))))

        invoices.append(
            AggregatedInvoiceItemSchema(
                invoice_id=f"BROKER-{cl_inv.invoice_id}",
                invoice_no=inv_ref,
                invoice_date=str(cl_inv.invoice_date.date()) if cl_inv.invoice_date else None,
                party_type="BROKER",
                party_type_ar="المخلص الجمركي / هيئة الميناء",
                party_name=cl_inv.provider_name or "المخلص الجمركي",
                category=(
                    enum_codes.label_en(enum_codes.CLEARANCE_EXPENSE_CATEGORY, cl_inv.expense_category)
                    or "Clearance & Port Expenses"
                ),
                category_ar=(
                    enum_codes.label_ar(enum_codes.CLEARANCE_EXPENSE_CATEGORY, cl_inv.expense_category)
                    or "أتعاب التخليص ومصاريف الميناء والعتالة"
                ),
                category_code=(
                    cl_inv.expense_category
                    if enum_codes.is_code(enum_codes.CLEARANCE_EXPENSE_CATEGORY, cl_inv.expense_category)
                    else None
                ),
                currency=inv_ccy,
                exchange_rate=reported_rate,
                amount_fc=float(cl_inv.amount_fx or (amt or 0.0)),
                amount_egp=amt,
                paid_amount_egp=paid,
                remaining_amount_egp=rem,
                payment_status="UNPAID" if unpriced else ("PAID" if is_p else ("PARTIAL" if is_part else "UNPAID")),
                payment_reference=cl_inv.payment_ref or cl_inv.invoice_code,
                withholding_tax_rate=wht_rate,
                withholding_tax_amount_egp=wht_amt,
                net_payable_egp=net,
                provider_id=cl_inv.provider_id,
                is_foreign=cl_inv.provider.is_foreign if cl_inv.provider is not None else None,
                wht_subject=subject if subject is not None else cl_inv.wht_subject,
                source_module="Clearance Invoice CL-05",
                notes=cl_inv.notes or f"فاتورة تخليص ومصاريف ميناء رقم {cl_inv.invoice_number}",
            )
        )

    if not has_broker_inv and imp.total_clearance_expenses_egp and imp.total_clearance_expenses_egp > 0:
        amt = float(imp.total_clearance_expenses_egp)
        clearances = (
            db.query(CustomsClearanceRecord)
            .filter(
                CustomsClearanceRecord.import_file_id == import_file_id,
                CustomsClearanceRecord.is_active == True,
            )
            .all()
        )
        release_dates = [c.release_date for c in clearances if c.release_date]
        if imp.customs_released_at is not None:
            wht_date = cairo_date(imp.customs_released_at)
        elif release_dates:
            wht_date = cairo_date(max(release_dates))
        else:
            wht_date = cairo_today()
        broker = db.get(ExternalServiceProvider, imp.broker_id) if imp.broker_id else None
        configured = get_wht_rate_percent(db, WHT_CLEARANCE_SERVICES, wht_date) if _taxable_provider(broker) else 0.0
        if configured is None:
            wht_warnings.append(_wht_missing_warning(WHT_CLEARANCE_SERVICES, wht_date, f"BROK-{imp.import_file_code}"))
            messages.append(
                SettlementMessage(
                    code=WHT_RATE_MISSING_WARNING,
                    message=_wht_missing_warning(WHT_CLEARANCE_SERVICES, wht_date, f"BROK-{imp.import_file_code}"),
                )
            )
        wht_rate = configured or 0.0
        wht_amt = _calc_wht_amount(amt, wht_rate)
        net = float(q_money(to_decimal(amt) - to_decimal(wht_amt)))
        invoices.append(
            AggregatedInvoiceItemSchema(
                invoice_id="BROKER-IMP",
                invoice_no=f"BROK-{imp.import_file_code}",
                invoice_date=str(datetime.now(timezone.utc).date()),
                party_type="BROKER",
                party_type_ar="المخلص الجمركي / هيئة الميناء",
                party_name=imp.broker_name or "المخلص الجمركي المعتمد",
                category="Customs Clearance & Port Expenses",
                category_ar="إجمالي أتعاب التخليص ومصاريف الميناء",
                currency="EGP",
                exchange_rate=1.0,
                amount_fc=amt,
                amount_egp=amt,
                paid_amount_egp=net,
                remaining_amount_egp=0.0,
                payment_status="PAID",
                payment_reference="سند صرف مكتب التخليص",
                withholding_tax_rate=wht_rate,
                withholding_tax_amount_egp=wht_amt,
                net_payable_egp=net,
                provider_id=imp.broker_id,
                is_foreign=broker.is_foreign if broker is not None else None,
                wht_subject=_taxable_provider(broker),
                source_module="Clearance Invoice CL-05",
                notes="إجمالي مصاريف التخليص والخدمات بالميناء",
            )
        )

    return invoices


def aggregate_logistics_service_invoices(
    db: Session,
    import_file_id: int,
    fx: Optional[SettlementFx] = None,
    *,
    preview: bool = False,
    messages: Optional[List[SettlementMessage]] = None,
) -> List[AggregatedInvoiceItemSchema]:
    """Scans LogisticsServiceInvoice records."""
    invoices: List[AggregatedInvoiceItemSchema] = []
    lsi_invoices = (
        db.query(LogisticsServiceInvoice)
        .filter(
            LogisticsServiceInvoice.shipment_id == import_file_id,
            LogisticsServiceInvoice.is_active == True,
        )
        .all()
    )

    fx_inst = fx or SettlementFx(db, "commercial")
    for lsi in lsi_invoices:
        inv_ref = lsi.invoice_number or lsi.invoice_code
        raw_ccy = (lsi.currency or "").strip().upper()
        lsi_ccy: Optional[str] = raw_ccy or None
        stored_rate = float(lsi.exchange_rate or 0.0)
        unpriced = False
        amt_fx = float(lsi.total_amount_fx or 0.0)
        lsi_rate: Optional[float]
        amt_egp: Optional[float]
        rem_egp: Optional[float]
        net_egp: Optional[float]

        if not lsi_ccy:
            err = currency_missing_error("Logistics Service Invoice", inv_ref)
            if not preview:
                raise err
            warning = _fx_warning_from_exc(err)
            if warning is not None and messages is not None:
                messages.append(warning)
            lsi_rate, amt_egp, rem_egp, net_egp, unpriced = None, None, None, None, True
        elif lsi_ccy == "EGP":
            lsi_rate = 1.0
            amt_egp = float(lsi.total_amount_egp or 0.0)
            rem_egp = float(lsi.remaining_amount_egp or 0.0)
            net_egp = float(lsi.net_payable_egp or 0.0)
        elif stored_rate > 0 and stored_rate != 1.0:
            lsi_rate = stored_rate
            amt_egp = float(lsi.total_amount_egp or 0.0) or float(q_money(to_decimal(amt_fx) * to_decimal(stored_rate)))
            rem_egp = float(lsi.remaining_amount_egp or 0.0)
            net_egp = float(lsi.net_payable_egp or 0.0)
        else:
            resolved = _resolve_rate(
                fx_inst, lsi_ccy, _as_date(lsi.invoice_date), inv_ref,
                preview=preview, messages=messages,
            )
            if resolved is None:
                lsi_rate, amt_egp, rem_egp, net_egp, unpriced = None, None, None, None, True
            else:
                lsi_rate = resolved
                amt_egp = float(q_money(to_decimal(amt_fx) * to_decimal(resolved)))

        subject = _invoice_subject(lsi, lsi.partner)
        wht_amt = 0.0
        wht_rate = 0.0
        if not unpriced:
            wht_amt = float(q_money(lsi.wht_amount)) if (subject and lsi.wht_amount) else 0.0
            base = taxable_base(amt_egp, lsi.vat_included, lsi.vat_amount, subject=subject)
            if subject and base:
                wht_rate = float(q_money(to_decimal(wht_amt) * 100 / base))
            net_egp = float(q_money(base + to_decimal(lsi.vat_amount) - to_decimal(wht_amt)))
            rem_egp = max(0.0, float(q_money(to_decimal(net_egp) - to_decimal(lsi.paid_amount_egp))))

        pt_map = {
            "freight": ("SHIPPING_LINE", "خط الشحن / وكيل النولون", "Freight Forwarding"),
            "clearance": ("BROKER", "مخلص جمركي", "Customs Clearance"),
            "inspection": ("INSPECTION", "شركة فحص وتفتيش", "Inspection & Testing"),
            "insurance": ("INSURANCE", "شركة تأمين بحري", "Marine Insurance"),
        }
        pt_code, pt_ar, cat_desc = pt_map.get(lsi.partner_type, ("OTHER", "شريك لوجستي", "Logistics Service"))
        invoices.append(
            AggregatedInvoiceItemSchema(
                invoice_id=f"LSI-{lsi.invoice_id}",
                invoice_no=inv_ref,
                invoice_date=str(lsi.invoice_date.date() if hasattr(lsi.invoice_date, "date") else lsi.invoice_date),
                party_type=pt_code,
                party_type_ar=pt_ar,
                party_name=lsi.partner_name,
                category=cat_desc,
                category_ar=cat_desc,
                currency=lsi_ccy,
                exchange_rate=lsi_rate,
                amount_fc=amt_fx,
                amount_egp=amt_egp,
                paid_amount_egp=0.0 if unpriced else float(lsi.paid_amount_egp or 0.0),
                remaining_amount_egp=rem_egp,
                payment_status="UNPAID" if unpriced else lsi.payment_status.upper(),
                payment_reference=lsi.invoice_code,
                withholding_tax_rate=wht_rate,
                withholding_tax_amount_egp=wht_amt,
                net_payable_egp=net_egp,
                provider_id=lsi.partner_id,
                is_foreign=lsi.partner.is_foreign if lsi.partner is not None else None,
                wht_subject=subject,
                source_module="Logistics Service Invoice LSI",
                notes=lsi.notes or f"فاتورة خدمات لوجستية {lsi.partner_type} رقم {lsi.invoice_number}",
            )
        )

    return invoices


def aggregate_inland_transport_invoices(
    db: Session,
    import_file_id: int,
    imp: Any,
    messages: List[SettlementMessage],
    wht_warnings: List[str],
) -> List[AggregatedInvoiceItemSchema]:
    """Scans InlandTransportBooking (TR-01) and fallback transport costs."""
    invoices: List[AggregatedInvoiceItemSchema] = []
    transports = (
        db.query(InlandTransportBooking)
        .filter(
            InlandTransportBooking.import_file_id == import_file_id,
            InlandTransportBooking.is_active == True,
        )
        .all()
    )

    has_trans_inv = False
    for tr in transports:
        amt = float(q_money(to_decimal(tr.transport_fare_egp)))
        if amt > 0:
            has_trans_inv = True
            wht_date = cairo_date(tr.booking_date) or cairo_today()
            configured = get_wht_rate_percent(db, WHT_TRANSPORT_SERVICES, wht_date) if _taxable_provider(tr.carrier) else 0.0
            if configured is None:
                wht_warnings.append(_wht_missing_warning(WHT_TRANSPORT_SERVICES, wht_date, tr.waybill_number or tr.transport_code))
                messages.append(
                    SettlementMessage(
                        code=WHT_RATE_MISSING_WARNING,
                        message=_wht_missing_warning(WHT_TRANSPORT_SERVICES, wht_date, tr.waybill_number or tr.transport_code),
                    )
                )
            wht_rate = configured or 0.0
            wht = _calc_wht_amount(amt, wht_rate)
            net = float(q_money(to_decimal(amt) - to_decimal(wht)))
            is_p = tr.status in ("Delivered", "Arrived at Warehouse", "COMPLETED")
            invoices.append(
                AggregatedInvoiceItemSchema(
                    invoice_id=f"TR-{tr.transport_id}",
                    invoice_no=tr.waybill_number or tr.transport_code,
                    invoice_date=str(tr.booking_date.date()) if tr.booking_date else None,
                    party_type="TRANSPORT",
                    party_type_ar="شركة النقل الداخلي",
                    party_name=tr.carrier_name or "الناقل الداخلي",
                    category="Inland Trucking",
                    category_ar="نولون النقل البري إلى المستودعات",
                    currency="EGP",
                    exchange_rate=1.0,
                    amount_fc=amt,
                    amount_egp=amt,
                    paid_amount_egp=net if is_p else 0.0,
                    remaining_amount_egp=0.0 if is_p else net,
                    payment_status="PAID" if is_p else "UNPAID",
                    payment_reference=tr.waybill_number or tr.transport_code,
                    withholding_tax_rate=wht_rate,
                    withholding_tax_amount_egp=wht,
                    net_payable_egp=net,
                    provider_id=tr.carrier_id,
                    is_foreign=tr.carrier.is_foreign if tr.carrier is not None else None,
                    wht_subject=_taxable_provider(tr.carrier),
                    source_module="Inland Transport TR-01",
                    notes=f"نولون شاحنة {tr.truck_plate_number} السائق {tr.driver_name}",
                )
            )

        # D05 / FIX-08: Loading Waiting as a separate Inland Transport line item (never merged into inland freight or demurrage)
        wait_status = getattr(tr, "waiting_term_status", None)
        wait_egp_raw = getattr(tr, "waiting_cost_egp", None)
        if wait_status == "CALCULATED" and wait_egp_raw is None:
            wait_curr = (getattr(tr, "waiting_currency", None) or "UNKNOWN").strip().upper()
            wait_ref = tr.waiting_document_ref or f"WAIT-{tr.waybill_number or tr.transport_code}"
            wait_date = cairo_date(tr.loading_end_at or tr.booking_date) or cairo_today()
            messages.append(
                SettlementMessage(
                    code=SETTLEMENT_FX_RATE_MISSING,
                    params={
                        "currency": wait_curr,
                        "on_date": wait_date.isoformat(),
                        "item_ref": wait_ref,
                    },
                    severity="warning",
                )
            )
        elif wait_status == "CALCULATED" and wait_egp_raw is not None:
            wait_egp = float(q_money(to_decimal(wait_egp_raw)))
            if wait_egp > 0:
                wht_date = cairo_date(tr.loading_end_at or tr.booking_date) or cairo_today()
                wait_ref = tr.waiting_document_ref or f"WAIT-{tr.waybill_number or tr.transport_code}"
                configured_w = get_wht_rate_percent(db, WHT_TRANSPORT_SERVICES, wht_date) if _taxable_provider(tr.carrier) else 0.0
                if configured_w is None:
                    wht_warnings.append(_wht_missing_warning(WHT_TRANSPORT_SERVICES, wht_date, wait_ref))
                    messages.append(
                        SettlementMessage(
                            code=WHT_RATE_MISSING_WARNING,
                            message=_wht_missing_warning(WHT_TRANSPORT_SERVICES, wht_date, wait_ref),
                        )
                    )
                wht_rate_w = configured_w or 0.0
                wht_w = _calc_wht_amount(wait_egp, wht_rate_w)
                net_w = float(q_money(to_decimal(wait_egp) - to_decimal(wht_w)))
                is_pw = tr.status in ("Delivered", "Arrived at Warehouse", "COMPLETED")
                wait_curr = (getattr(tr, "waiting_currency", None) or "EGP").strip().upper()
                wait_fc_raw = getattr(tr, "waiting_cost_amount", None)
                wait_fc = float(q_money(to_decimal(wait_fc_raw if wait_fc_raw is not None else wait_egp)))
                wait_fx = round(wait_egp / wait_fc, 4) if wait_fc > 0 else 1.0
                doc_note = f" | مستند: {tr.waiting_document_ref}" if getattr(tr, "waiting_document_ref", None) else ""
                if getattr(tr, "waiting_document_url", None):
                    doc_note += f" ({tr.waiting_document_url})"
                inv_dt = cairo_date(tr.loading_end_at) if tr.loading_end_at else (cairo_date(tr.booking_date) if tr.booking_date else None)
                invoices.append(
                    AggregatedInvoiceItemSchema(
                        invoice_id=f"TR-WAIT-{tr.transport_id}",
                        invoice_no=wait_ref,
                        invoice_date=str(inv_dt) if inv_dt else None,
                        party_type="TRANSPORT",
                        party_type_ar="شركة النقل الداخلي",
                        party_name=tr.carrier_name or "الناقل الداخلي",
                        category="Inland Transport - Loading Waiting",
                        category_ar="انتظار التحميل (النقل الداخلي)",
                        currency=wait_curr,
                        exchange_rate=wait_fx,
                        amount_fc=wait_fc,
                        amount_egp=wait_egp,
                        paid_amount_egp=net_w if is_pw else 0.0,
                        remaining_amount_egp=0.0 if is_pw else net_w,
                        payment_status="PAID" if is_pw else "UNPAID",
                        payment_reference=wait_ref,
                        withholding_tax_rate=wht_rate_w,
                        withholding_tax_amount_egp=wht_w,
                        net_payable_egp=net_w,
                        provider_id=tr.carrier_id,
                        is_foreign=tr.carrier.is_foreign if tr.carrier is not None else None,
                        wht_subject=_taxable_provider(tr.carrier),
                        source_module="Inland Transport D05 Loading Waiting",
                        notes=f"انتظار تحميل شاحنة {tr.truck_plate_number}{doc_note}",
                    )
                )

    if not has_trans_inv and imp.inland_transport_cost_egp and imp.inland_transport_cost_egp > 0:
        amt = float(imp.inland_transport_cost_egp)
        wht_date = cairo_date(imp.inland_departure_date) or cairo_today()
        carrier = _named_carrier(db, imp.inland_carrier_name)
        configured = get_wht_rate_percent(db, WHT_TRANSPORT_SERVICES, wht_date) if _taxable_provider(carrier) else 0.0
        if configured is None:
            wht_warnings.append(
                _wht_missing_warning(
                    WHT_TRANSPORT_SERVICES, wht_date, imp.inland_transport_booking_no or f"TR-{imp.import_file_code}"
                )
            )
            messages.append(
                SettlementMessage(
                    code=WHT_RATE_MISSING_WARNING,
                    message=_wht_missing_warning(
                        WHT_TRANSPORT_SERVICES, wht_date, imp.inland_transport_booking_no or f"TR-{imp.import_file_code}"
                    ),
                )
            )
        wht_rate = configured or 0.0
        wht = _calc_wht_amount(amt, wht_rate)
        net = float(q_money(to_decimal(amt) - to_decimal(wht)))
        invoices.append(
            AggregatedInvoiceItemSchema(
                invoice_id="TR-IMP",
                invoice_no=imp.inland_transport_booking_no or f"TR-{imp.import_file_code}",
                invoice_date=str(imp.inland_departure_date.date()) if imp.inland_departure_date else None,
                party_type="TRANSPORT",
                party_type_ar="شركة النقل الداخلي",
                party_name=imp.inland_carrier_name or "شركة النقل الداخلي",
                category="Inland Trucking",
                category_ar="نولون النقل البري للشحنة",
                currency="EGP",
                exchange_rate=1.0,
                amount_fc=amt,
                amount_egp=amt,
                paid_amount_egp=net,
                remaining_amount_egp=0.0,
                payment_status="PAID",
                payment_reference=imp.inland_transport_booking_no or "بوليصة نقل بري",
                withholding_tax_rate=wht_rate,
                withholding_tax_amount_egp=wht,
                net_payable_egp=net,
                provider_id=carrier.provider_id if carrier is not None else None,
                is_foreign=carrier.is_foreign if carrier is not None else None,
                wht_subject=_taxable_provider(carrier),
                source_module="Inland Transport TR-01",
                notes=f"نولون نقل الشحنة إلى المستودع {imp.inland_truck_plate_no or ''}",
            )
        )

    return invoices


def aggregate_demurrage_invoices(
    db: Session,
    import_file_id: int,
    fx: SettlementFx,
    *,
    preview: bool = False,
    messages: Optional[List[SettlementMessage]] = None,
) -> List[AggregatedInvoiceItemSchema]:
    """Scans DemurrageTracking (TR-02 & TR-05) records."""
    invoices: List[AggregatedInvoiceItemSchema] = []
    trackings = (
        db.query(DemurrageTracking)
        .filter(
            DemurrageTracking.import_file_id == import_file_id,
            DemurrageTracking.is_active == True,
        )
        .order_by(DemurrageTracking.tracking_id.desc())
        .all()
    )

    # D18: Preload active PortStorageAccrual container numbers for this import file
    # so storage is suppressed even for legacy/unlinked DemurrageTracking rows.
    from modules.port_storage.model import PortStorageAccrual

    active_accruals = (
        db.query(PortStorageAccrual)
        .filter(
            PortStorageAccrual.import_file_id == import_file_id,
            PortStorageAccrual.is_active == True,
        )
        .all()
    )
    accrued_storage_containers: set[str] = {
        (a.container_number or "").strip().upper()
        for a in active_accruals
        if (a.container_number or "").strip()
    }
    accrual_container_by_id: dict[int, str] = {
        int(a.accrual_id): (a.container_number or "").strip().upper()
        for a in active_accruals
        if a.accrual_id is not None and (a.container_number or "").strip()
    }

    seen_linked_charge_ids: set[int] = set()
    seen_container_demurrage_keys: set[tuple] = set()

    for d in trackings:
        # D18 anti-double-count: skip duplicate tracking linked to an already-counted manual charge
        linked_cid = getattr(d, "linked_container_charge_id", None)
        if linked_cid is not None and linked_cid in seen_linked_charge_ids:
            continue

        # D18 anti-double-count: count only ONE authoritative carrier demurrage source per (file, container)
        container_items = [
            item
            for item in (d.containers or [])
            if isinstance(item, dict) and (item.get("container_no") or "").strip()
        ]
        container_nos = [(item.get("container_no") or "").strip().upper() for item in container_items]
        c_keys = [(import_file_id, c_no, "DEMURRAGE") for c_no in container_nos]
        overlapping_keys = [k for k in c_keys if k in seen_container_demurrage_keys]
        if c_keys and len(overlapping_keys) == len(c_keys):
            continue

        raw_storage_egp = float(d.total_storage_egp or 0.0)
        tot_fx = float(d.total_demurrage_fx or 0.0) + float(d.total_detention_fx or 0.0)
        raw_cost = float(d.total_cost_egp or 0.0)
        stored_rate_for_deduct = float(d.exchange_rate or 0.0)
        d_ccy_norm = (d.currency or "EGP").strip().upper()

        remaining_items = container_items
        remaining_c_keys = c_keys
        if overlapping_keys:
            overlap_nos = {k[1] for k in overlapping_keys}
            overlap_items = [
                it for it in container_items if (it.get("container_no") or "").strip().upper() in overlap_nos
            ]
            remaining_items = [
                it for it in container_items if (it.get("container_no") or "").strip().upper() not in overlap_nos
            ]
            remaining_c_keys = [k for k in c_keys if k not in seen_container_demurrage_keys]

            # Subtract only overlapping containers' amounts when per-container breakdown is present.
            has_item_breakdown = all(
                any(k in it and it.get(k) is not None for k in ("demurrage_fx", "detention_fx", "storage_egp", "total_egp"))
                for it in overlap_items
            )
            if not has_item_breakdown:
                logger.warning(
                    "Partial container overlap detected on DemurrageTracking %s (file=%s) without per-container breakdown; skipping row to avoid double-count (keys=%s)",
                    d.tracking_code,
                    import_file_id,
                    overlapping_keys,
                )
                continue

            overlap_fx = sum(
                float(it.get("demurrage_fx") or 0.0) + float(it.get("detention_fx") or 0.0)
                for it in overlap_items
            )
            overlap_storage_egp = sum(float(it.get("storage_egp") or 0.0) for it in overlap_items)
            overlap_cost_egp = 0.0
            for it in overlap_items:
                if it.get("total_egp") is not None:
                    overlap_cost_egp += float(it.get("total_egp") or 0.0)
                else:
                    it_fx = float(it.get("demurrage_fx") or 0.0) + float(it.get("detention_fx") or 0.0)
                    if d_ccy_norm == "EGP":
                        it_rate = 1.0
                    elif stored_rate_for_deduct > 0 and stored_rate_for_deduct != 1.0:
                        it_rate = stored_rate_for_deduct
                    else:
                        resolved_deduct = _resolve_rate(
                            fx, d_ccy_norm, _as_date(d.discharge_date), f"DND-{d.tracking_code}",
                            preview=preview, messages=messages,
                        )
                        it_rate = resolved_deduct if resolved_deduct is not None else 0.0
                    overlap_cost_egp += it_fx * it_rate + float(it.get("storage_egp") or 0.0)

            tot_fx = max(0.0, round(tot_fx - overlap_fx, 2))
            raw_storage_egp = max(0.0, round(raw_storage_egp - overlap_storage_egp, 2))
            raw_cost = max(0.0, round(raw_cost - overlap_cost_egp, 2))

        # D18: When PortStorageAccrual owns port storage (linked OR matching active accrual on same file+container),
        # subtract ONLY the accrued containers' storage_egp when per-container breakdown exists (preserving
        # non-accrued containers' storage and non-storage ancillary fees!).
        # If port_storage_accrual_id points to a known active accrual, match ONLY that accrual's container
        # so a stale back-link from a superseded container (e.g. CONT_A) never wipes unaccrued CONT_B storage.
        linked_accrual_id = getattr(d, "port_storage_accrual_id", None)
        is_orphan_accrual_link = (
            linked_accrual_id is not None and int(linked_accrual_id) not in accrual_container_by_id
        )
        accrued_for_row = set(accrued_storage_containers)
        if linked_accrual_id is not None and int(linked_accrual_id) in accrual_container_by_id:
            accrued_for_row.add(accrual_container_by_id[int(linked_accrual_id)])

        accrued_remaining = [
            it for it in remaining_items if (it.get("container_no") or "").strip().upper() in accrued_for_row
        ]
        if remaining_items and 0 < len(accrued_remaining) < len(remaining_items) and all(
            it.get("storage_egp") is not None for it in accrued_remaining
        ):
            deducted_storage = round(sum(float(it.get("storage_egp") or 0.0) for it in accrued_remaining), 2)
            storage_egp = max(0.0, round(raw_storage_egp - deducted_storage, 2))
            cost = max(0.0, round(raw_cost - deducted_storage, 2))
        elif is_orphan_accrual_link or bool(accrued_remaining):
            storage_egp = 0.0
            cost = max(0.0, round(raw_cost - raw_storage_egp, 2))
        else:
            storage_egp = raw_storage_egp
            cost = raw_cost

        c_keys = remaining_c_keys

        if cost > 0 or tot_fx > 0:
            inv_no = f"DND-{d.tracking_code}"
            unpriced = False
            d_rate: Optional[float]
            amt_egp: Optional[float]
            d_ccy: Optional[str]

            if tot_fx > 0 and (not d.currency or not str(d.currency).strip()):
                err = currency_missing_error("Demurrage Tracking", d.tracking_code or str(d.tracking_id))
                if not preview:
                    raise err
                warning = _fx_warning_from_exc(err)
                if warning is not None and messages is not None:
                    messages.append(warning)
                d_ccy, d_rate, amt_egp, unpriced = None, None, None, True
            else:
                d_ccy = (d.currency or "EGP").strip().upper()
                stored_rate = float(d.exchange_rate or 0.0)
                if d_ccy == "EGP":
                    d_rate = 1.0
                    amt_egp = round(cost if cost > 0 else (tot_fx + storage_egp), 2)
                elif stored_rate > 0 and stored_rate != 1.0:
                    d_rate = stored_rate
                    amt_egp = round(cost if cost > 0 else (tot_fx * d_rate + storage_egp), 2)
                else:
                    resolved = _resolve_rate(
                        fx, d_ccy, _as_date(d.discharge_date), inv_no,
                        preview=preview, messages=messages,
                    )
                    if resolved is None:
                        d_rate, amt_egp, unpriced = None, None, True
                    else:
                        d_rate = resolved
                        amt_egp = round(
                            (tot_fx * d_rate + storage_egp) if tot_fx > 0 else cost,
                            2,
                        )
            is_p = (not unpriced) and bool(d.is_pushed_to_settlement or d.status in ("Closed", "Settled"))
            invoices.append(
                AggregatedInvoiceItemSchema(
                    invoice_id=f"DND-{d.tracking_id}",
                    invoice_no=inv_no,
                    invoice_date=str(d.empty_return_date or d.discharge_date or d.created_at.date()),
                    party_type="DEMURRAGE",
                    party_type_ar="غرامات وأرضيات الحاويات",
                    party_name=d.carrier_name or "الخط الملاحي",
                    category="Demurrage & Detention",
                    category_ar="غرامات تأخير الحاويات ورسوم الأرضيات",
                    currency=d_ccy,
                    exchange_rate=d_rate,
                    amount_fc=tot_fx,
                    amount_egp=amt_egp,
                    paid_amount_egp=(amt_egp if is_p else 0.0) if amt_egp is not None else 0.0,
                    remaining_amount_egp=(0.0 if is_p else amt_egp) if amt_egp is not None else None,
                    payment_status="UNPAID" if unpriced else ("PAID" if is_p else "UNPAID"),
                    payment_reference=d.bill_of_lading_no or d.tracking_code,
                    withholding_tax_rate=0.0,
                    withholding_tax_amount_egp=0.0,
                    net_payable_egp=amt_egp,
                    source_module="Demurrage TR-02/TR-05",
                    notes=f"غرامات تأخير الحاويات بوليصة {d.bill_of_lading_no}",
                )
            )
            # Record seen keys ONLY when an invoice row is actually emitted.
            if linked_cid is not None:
                seen_linked_charge_ids.add(linked_cid)
            if c_keys:
                seen_container_demurrage_keys.update(c_keys)

    return invoices
