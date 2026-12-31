from .landed_cost_simulation_service import simulate_estimated_landed_cost_service
from modules.purchase_orders.display import display_description
import logging
import math
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_DOWN, ROUND_HALF_UP
from typing import List, Optional, Dict, Any, Tuple
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from sqlalchemy.orm import Session
from fastapi import HTTPException, status
WHT_RATE_NOT_CONFIGURED = "WHT_RATE_NOT_CONFIGURED"

from modules.common.decimal_money import (
    MONEY_QUANTUM,
    ZERO as _DEC_ZERO,
    allocate_remainder_to_last,
    to_decimal,
)
from .model import LandedCostSettlementRecord
from .schemas import (
    FinancialSettlementCreate,
    FinancialSettlementUpdate,
    ExpenseInvoiceSchema,
    ItemLandedCostSchema,
    AggregatedInvoiceItemSchema,
    InvoicesPartySummary,
    InvoicesAggregationResponse,
    ConfirmInvoicesSettlementRequest,
    ConfirmInvoicesSettlementResponse,
    ActualLandedCostCategoryBreakdown,
    ActualLandedCostItemLine,
    ActualLandedCostCalculationRequest,
    ActualLandedCostCalculationResponse,
    ApproveActualLandedCostRequest,
    ApproveActualLandedCostResponse,
    EstimatedLandedCostSimulationRequest,
    EstimatedLandedCostSimulationResponse,
    EstimatedLandedCostItemBreakdown,
    EstimatedLandedCostExpenseItem,
    SettlementMessage,
    RECALC_ADJUSTMENT_PREFIX,
    CustomsDutyComponentSchema,
)
from .repository import (
    add_with_new_code,
    apply_settlement_update,
    build_settlement,
    get_settlement_by_id,
    get_settlement_by_import_file_id,
    list_settlements,
    soft_delete_settlement,
    restore_settlement,
    get_effective_tax_rate,
)
from .model import (
    WHT_CLEARANCE_SERVICES,
    WHT_TRANSPORT_SERVICES,
    CLEARANCE_CATEGORY_BUCKET,
    SPECIALIZED_AIRPORT_CFS_CATEGORIES,
)
from .validators import (
    SETTLEMENT_ACTUAL_FOB_MISSING,
    SETTLEMENT_CUSTOMS_COMPONENTS_INCOMPLETE,
    SETTLEMENT_DUPLICATE_ACTIVE,
    SETTLEMENT_FX_RATE_CHANGED,
    SETTLEMENT_FX_RATE_MISSING,
    coded_error,
    customs_components_mismatch_info,
    ensure_cost_not_approved,
    ensure_customs_components_reconciled,
    ensure_customs_not_local_estimate,
    ensure_file_open,
    ensure_invoices_not_settled,
    ensure_invoices_settlement_ready,
    ensure_invoices_settled,
    ensure_no_manual_rows,
    ensure_no_other_active_settlement,
    ensure_no_client_adjustment_rows,
    ensure_settlement_editable,
    fx_rate_changed_error,
    fx_rate_missing_error,
    currency_missing_error,
    validate_expense_invoice,
    validate_items_allocation_readiness,
)
from modules.import_files.model import ImportFile
from modules.common import enum_codes
from modules.common.errors import best_effort
from modules.common.system_messages import msg, render_en
from modules.common.system_parameters import get_float_parameter
from modules.common.incoterm_freight_rules import IMPORTER_PAYS_FREIGHT
from modules.common.validators import require_active
from modules.common.file_tracking import set_file_tracking
from .fob_valuation_service import (
    BASIS_ESTIMATE,
    FINANCING_MARKUP_CATEGORY,
    GOODS_CATEGORY,
    GOODS_SOURCE_MODULE,
    ensure_no_fob_double_count,
    resolve_fob_valuation,
    snapshot_fob_valuation,
)

logger = logging.getLogger(__name__)

IMPORT_FILE_LABEL_AR = "ملف الشحنة"

# Message codes emitted in ``messages[]`` (plain {code, params} until registered in the shared catalog).
SETTLEMENT_LINE_NO_HS = "SETTLEMENT_LINE_NO_HS"
SETTLEMENT_LINE_ZERO_VALUE = "SETTLEMENT_LINE_ZERO_VALUE"
PAYMENT_STATUS_UNKNOWN = "PAYMENT_STATUS_UNKNOWN"
ESTIMATE_UNAVAILABLE = "ESTIMATE_UNAVAILABLE"
SETTLEMENT_UNPAID_INVOICE = "SETTLEMENT_UNPAID_INVOICE"
WHT_RATE_MISSING_WARNING = "WHT_RATE_MISSING_WARNING"
ALLOCATION_BASIS_INCOMPLETE = "ALLOCATION_BASIS_INCOMPLETE"
ACTUAL_SOURCE_MISSING = "ACTUAL_SOURCE_MISSING"

# PL-08 estimate constants, configurable through system_parameters (FS-07). The defaults are the former literals,
# so the estimate is unchanged while no parameter row exists.
PARAM_DEEMED_FREIGHT_PCT = "settlement.deemed_freight_pct"
PARAM_DEEMED_INSURANCE_PCT = "settlement.deemed_insurance_pct"
PARAM_DEFAULT_CLEARANCE_EGP = "settlement.default_clearance_egp"
PARAM_DEFAULT_PORT_HANDLING_EGP = "settlement.default_port_handling_egp"
PARAM_DEFAULT_INLAND_TRANSPORT_EGP = "settlement.default_inland_transport_egp"
PARAM_DEFAULT_BANK_FEES_EGP = "settlement.default_bank_fees_egp"
PARAM_DEFAULT_OTHER_EXPENSES_EGP = "settlement.default_other_expenses_egp"
PARAM_VARIANCE_UNIT_TOLERANCE_EGP = "settlement.variance_unit_tolerance_egp"
PARAM_VARIANCE_FILE_TOLERANCE_EGP = "settlement.variance_file_tolerance_egp"
DEFAULT_VARIANCE_UNIT_TOLERANCE_EGP: float = 0.05
DEFAULT_VARIANCE_FILE_TOLERANCE_EGP: float = 100.0

ESTIMATE_PARAMETER_DEFAULTS: Dict[str, float] = {
    PARAM_DEEMED_FREIGHT_PCT: 2.0,
    PARAM_DEEMED_INSURANCE_PCT: 1.0,
    PARAM_DEFAULT_CLEARANCE_EGP: 4500.0,
    PARAM_DEFAULT_PORT_HANDLING_EGP: 5000.0,
    PARAM_DEFAULT_INLAND_TRANSPORT_EGP: 7500.0,
    PARAM_DEFAULT_BANK_FEES_EGP: 2500.0,
    PARAM_DEFAULT_OTHER_EXPENSES_EGP: 2000.0,
}



from .landed_cost_engine_service import *
from .landed_cost_engine_service import (
    _cents_from_float,
    _redistribute_cents_largest_remainder,
)
from .settlement_crud_service import *

def _cairo_tz():
    try:
        return ZoneInfo("Africa/Cairo")
    except ZoneInfoNotFoundError:  # tzdata missing (frozen build): standard time, no DST
        logger.warning("Africa/Cairo time zone data unavailable; using a fixed UTC+2 offset")
        return _CAIRO_FALLBACK_TZ


def cairo_date(value: Optional[datetime]) -> Optional[date]:
    """Business date in Cairo of a stored timestamp. Naive values are stored UTC."""
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(_cairo_tz()).date()


def cairo_today() -> date:
    return datetime.now(timezone.utc).astimezone(_cairo_tz()).date()


def get_wht_rate_percent(db: Session, tax_code: str, on_date: Optional[date] = None) -> Optional[float]:
    """Withholding tax rate (percent) of ``tax_code`` valid on ``on_date`` (default: today in Cairo), read from
    the effective-dated ``tax_rates`` table. ``None`` when no rate is configured for that date."""
    record = get_effective_tax_rate(db, tax_code, on_date or cairo_today())
    return float(record.rate_percent) if record is not None else None


def resolve_wht_rate_percent(db: Session, tax_code: str, on_date: Optional[date] = None) -> float:
    """``get_wht_rate_percent`` with 0 for "not configured"."""
    rate = get_wht_rate_percent(db, tax_code, on_date)
    return rate if rate is not None else 0.0


def wht_amount_for(amount_egp: float, rate_percent: float) -> float:
    # rate_percent / 100 first: for 1% this is exactly the old ``round(amount * 0.01, 2)`` (1.0 / 100.0 == 0.01),
    # while ``amount * rate / 100`` rounds differently on some cent amounts (17.50 -> 0.17 instead of 0.18).
    return round(amount_egp * (rate_percent / 100.0), 2)


def _wht_rate_missing_warning(tax_code: str, on_date: date, invoice_no: Optional[str]) -> str:
    return (
        f"لا توجد نسبة خصم من المنبع ({tax_code}) سارية بتاريخ {on_date.isoformat()}: "
        f"لم يتم احتساب خصم على الفاتورة {invoice_no or '-'}"
    )


def _supplier_row(
    imp: ImportFile,
    line: Any,
    row_id: str,
    category: str,
    category_ar: str,
    amount_fc: float,
    amount_egp: Optional[float],
    paid_egp: float,
    row_date: Optional[str],
    pay_ref: str,
    notes: str,
) -> AggregatedInvoiceItemSchema:
    """A supplier ledger row of one valued invoice (goods or financing markup)."""
    if amount_egp is None:
        rem_egp: Optional[float] = None
        status = "UNPAID"
    else:
        rem_egp = max(0.0, round(amount_egp - paid_egp, 2))
        status = "PAID" if rem_egp == 0 and amount_egp > 0 else ("PARTIAL" if paid_egp > 0 else "UNPAID")
    return AggregatedInvoiceItemSchema(
        invoice_id=row_id,
        invoice_no=line.invoice_no,
        invoice_date=row_date,
        party_type="SUPPLIER",
        party_type_ar="المورد الأجنبي",
        party_name=imp.supplier_name or "المورد الأجنبي",
        category=category,
        category_ar=category_ar,
        currency=line.currency,
        exchange_rate=line.applied_rate,
        amount_fc=amount_fc,
        amount_egp=amount_egp,
        paid_amount_egp=round(paid_egp, 2),
        remaining_amount_egp=rem_egp,
        payment_status=status,
        payment_reference=pay_ref,
        withholding_tax_rate=0.0,
        withholding_tax_amount_egp=0.0,
        net_payable_egp=amount_egp,
        source_module=GOODS_SOURCE_MODULE,
        notes=notes,
    )


def aggregate_shipment_invoices_service(
    db: Session,
    import_file_id: int,
    *,
    preview: bool = False,
    fx: Optional[SettlementFx] = None,
    bypass_fx_cache: bool = False,
) -> InvoicesAggregationResponse:
    """
    CLO-01: Multi-Source Invoice Aggregation Engine.
    Scans all operational modules (Commercial Invoices, Freight Bookings, Cargo Insurance,
    Customs Declaration 46, Clearance Invoices CL-05, Inland Transport TR-01, Demurrage TR-02/TR-05,
    and Warehouse Discrepancies TR-03/TR-04) to assemble a unified multi-party settlement ledger.

    Foreign-currency amounts use the row's stored rate, else the commercial rate on the document date (else
    Cairo today); a missing rate is a 409 ``SETTLEMENT_FX_RATE_MISSING`` (FS-02). Payment status rules kept as
    they were (Q8): freight and insurance count as PAID, a file SWIFT number marks the goods invoices PAID.
    """
    from modules.freight_booking.model import ShipmentBooking
    from modules.cargo_insurance.model import CargoInsuranceCertificate
    from modules.customs_clearance.model import CustomsClearanceRecord, ClearanceExpenseInvoice
    from modules.inland_transport.model import InlandTransportBooking
    from modules.demurrage_detention.model import DemurrageTracking

    imp = require_active(db, ImportFile, import_file_id, IMPORT_FILE_LABEL_AR, status_code=404)
    if fx is None:
        fx = SettlementFx(db, "commercial", bypass_cache=bypass_fx_cache)

    currency: Optional[str] = None
    messages: List[SettlementMessage] = []
    goods_rate: Optional[float] = None

    invoices: List[AggregatedInvoiceItemSchema] = []

    # 1. Commercial Goods: the single net FOB valuation (Trello qJZNzixC). One "Commercial Goods" row per invoice
    # (net goods value at the FX anchor rate) plus a separate "Supplier Financing Markup" row when the invoice
    # carries a financing markup. Supplier payments only settle these rows; they are never added as a cost.
    import sqlalchemy as sa
    from modules.financial_approval.model import PaymentRequestSession

    paid_supplier_reqs = (
        db.query(PaymentRequestSession)
        .filter(
            PaymentRequestSession.import_file_id == import_file_id,
            PaymentRequestSession.is_active == True,
            sa.func.lower(PaymentRequestSession.status) == "paid",
        )
        .order_by(PaymentRequestSession.payment_id.asc())
        .all()
    )

    from modules.financial_approval.validators import payment_principal_egp, payment_principal_foreign_amount

    paid_fc_by_curr: Dict[str, float] = {}
    for req in paid_supplier_reqs:
        c_code = (req.swift_transferred_currency or req.currency_code or "").strip().upper()
        if c_code:
            net_amt = getattr(req, "net_received_amount", None)
            if net_amt is not None:
                amt = float(net_amt)
            else:
                amt = float(payment_principal_foreign_amount(req))
            paid_fc_by_curr[c_code] = paid_fc_by_curr.get(c_code, 0.0) + amt

    file_has_supplier_reqs = (
        db.query(PaymentRequestSession)
        .filter(
            PaymentRequestSession.import_file_id == import_file_id,
            PaymentRequestSession.is_active == True,
        )
        .count() > 0
    )

    unallocated_paid_fc = dict(paid_fc_by_curr)
    allocated_goods_egp_at_inv_rate = 0.0

    valuation = resolve_fob_valuation(db, import_file_id, fx=fx, preview=preview)
    messages.extend(valuation.messages)
    is_estimate = valuation.basis == BASIS_ESTIMATE
    swift_refs = [r.swift_reference_no for r in paid_supplier_reqs if r.swift_reference_no]
    raw_invoices = imp.invoices_data if isinstance(imp.invoices_data, list) else []
    raw_by_no: Dict[str, Dict[str, Any]] = {}
    for raw_idx, raw_inv in enumerate(raw_invoices):
        if isinstance(raw_inv, dict):
            raw_no = str(raw_inv.get("invoice_no") or raw_inv.get("invoice_number")
                         or f"COMM-{imp.import_file_code}-{raw_idx+1}")
            raw_by_no.setdefault(raw_no, raw_inv)

    for idx, line in enumerate(valuation.lines):
        c_curr = line.currency
        if line.payable_foreign > 0 and not currency and c_curr:
            currency = c_curr
        if goods_rate is None and line.payable_foreign > 0 and line.applied_rate is not None:
            goods_rate = line.applied_rate
        raw = raw_by_no.get(line.invoice_no, {})
        payable_fc = float(line.payable_foreign)

        if line.net_fob_egp is None or line.payable_egp is None:
            goods_paid = 0.0
            markup_paid = 0.0
        elif file_has_supplier_reqs:
            avail_fc = unallocated_paid_fc.get(c_curr, 0.0) if c_curr else 0.0
            inv_paid_fc = min(avail_fc, payable_fc) if payable_fc > 0 else 0.0
            if c_curr:
                unallocated_paid_fc[c_curr] = max(0.0, avail_fc - inv_paid_fc)
            paid_payable_egp = line.egp_for_foreign(inv_paid_fc) or 0.0
            # Reported FX difference basis (ACC2-T07): the paid FC at the invoice (fallback) rate.
            if line.fallback_rate is not None:
                allocated_goods_egp_at_inv_rate += round(
                    inv_paid_fc * line.fallback_rate if c_curr != "EGP" else inv_paid_fc, 2
                )
            goods_paid = min(paid_payable_egp, line.net_fob_egp)
            markup_paid = round(max(0.0, paid_payable_egp - goods_paid), 2)
        else:
            is_paid = bool(imp.swift_no or (not is_estimate and (raw.get("payment_status") == "PAID" or raw.get("paid"))))
            paid_payable_egp = line.payable_egp if is_paid else 0.0
            goods_paid = min(paid_payable_egp, line.net_fob_egp)
            markup_paid = round(max(0.0, paid_payable_egp - goods_paid), 2)
        if swift_refs:
            pay_ref = ", ".join(swift_refs)
        elif is_estimate:
            pay_ref = imp.swift_no or "سويفت بنكي"
        else:
            pay_ref = imp.swift_no or raw.get("payment_ref") or "سويفت بنكي"
        if is_estimate:
            row_date = str(imp.file_opening_date) if imp.file_opening_date else None
        else:
            row_date = str(raw.get("invoice_date") or (imp.file_opening_date or "")) or None

        invoices.append(_supplier_row(
            imp, line, f"COMM-{idx+1}", GOODS_CATEGORY,
            "قيمة البضاعة التجارية (FOB)" if is_estimate else "قيمة البضاعة التجارية (FOB/CIF)",
            float(line.net_fob_foreign), line.net_fob_egp, goods_paid, row_date, pay_ref,
            "قيمة البضاعة التقديرية المعتمدة في أمر الشراء" if is_estimate
            else f"فاتورة تجارية للشحنة {imp.import_file_code}",
        ))
        if line.financing_markup_amount > 0:
            invoices.append(_supplier_row(
                imp, line, f"FIN-{idx+1}", FINANCING_MARKUP_CATEGORY,
                "فوائد / هامش تمويل المورد (خارج الوعاء الجمركي)",
                float(line.financing_markup_amount), line.financing_markup_egp, markup_paid, row_date, pay_ref,
                f"هامش تمويل مضمن في الفاتورة {line.invoice_no}: مستبعد من قيمة الفوب والوعاء الجمركي",
            ))

    wht_warnings: List[str] = []

    # 2. Operational Expense Invoices (Freight, Insurance, Customs, Clearance, Logistics, Inland, Demurrage)
    from modules.financial_settlement.settlement_invoice_aggregators import (
        aggregate_freight_invoices,
        aggregate_insurance_invoices,
        aggregate_customs_invoices,
        aggregate_clearance_invoices,
        aggregate_logistics_service_invoices,
        aggregate_inland_transport_invoices,
        aggregate_demurrage_invoices,
    )

    imp_incoterm = getattr(imp, "incoterm_code", None) or getattr(imp, "incoterm", None)
    invoices.extend(aggregate_freight_invoices(db, import_file_id, fx, imp, preview=preview, messages=messages))
    invoices.extend(
        aggregate_insurance_invoices(
            db, import_file_id, fx, preview=preview, messages=messages, incoterm=imp_incoterm
        )
    )
    invoices.extend(aggregate_customs_invoices(db, import_file_id, fx, imp, messages=messages, preview=preview))
    invoices.extend(aggregate_clearance_invoices(db, import_file_id, fx, imp, messages, wht_warnings, preview=preview))
    invoices.extend(aggregate_logistics_service_invoices(db, import_file_id, fx=fx, preview=preview, messages=messages))
    invoices.extend(aggregate_inland_transport_invoices(db, import_file_id, imp, messages, wht_warnings))
    invoices.extend(aggregate_demurrage_invoices(db, import_file_id, fx, preview=preview, messages=messages))

    # Trade-finance costs (Pillar 3): bank charges of the file's financing instruments and realized FX
    # variance are part of the actual landed cost, allocated like other overheads (Value-Based).
    invoices.extend(_trade_finance_cost_invoices(db, import_file_id))
    # D03: Separate our bank commission (OUR) from supplier goods payment.
    invoices.extend(_swift_bank_commission_invoices(paid_supplier_reqs, fx=fx, preview=preview, messages=messages))

    # Zero double-counting guarantee: the goods value is in the ledger exactly once (qJZNzixC).
    ensure_no_fob_double_count(invoices, valuation)

    # EXW / Importer-Pays Freight Accrual Wiring (WP-1.7):
    # Sourced only from awarded quote/booking; labeled [ESTIMATED]; auto-replaced when actual invoice arrives.
    from modules.financial_settlement.exw_freight_accrual import (
        sync_exw_freight_accrual,
        determine_freight_status,
    )

    incoterm_code = str(getattr(imp, "incoterm_code", None) or getattr(imp, "incoterm", "") or "").strip().upper()
    invoices = sync_exw_freight_accrual(
        db=db,
        import_file_id=import_file_id,
        incoterm=incoterm_code,
        existing_expenses=invoices,
        fx=fx,
        as_schema=True,
        preview=preview,
        messages=messages,
    )

    freight_status = determine_freight_status(
        incoterm=incoterm_code,
        existing_expenses=invoices,
        db=db,
        import_file_id=import_file_id,
    )

    # Summarize by party
    parties_map: Dict[str, Dict[str, Any]] = {}
    for inv in invoices:
        pkey = f"{inv.party_type}::{inv.party_name}"
        if pkey not in parties_map:
            parties_map[pkey] = {
                "party_type": inv.party_type,
                "party_type_ar": inv.party_type_ar,
                "party_name": inv.party_name,
                "invoices_count": 0,
                "total_egp": _DEC_ZERO,
                "paid_egp": _DEC_ZERO,
                "remaining_egp": _DEC_ZERO,
                "net_payable_egp": _DEC_ZERO,
            }
        parties_map[pkey]["invoices_count"] += 1
        if inv.amount_egp is not None:
            parties_map[pkey]["total_egp"] += to_decimal(inv.amount_egp)
        parties_map[pkey]["paid_egp"] += to_decimal(inv.paid_amount_egp)
        if inv.remaining_amount_egp is not None:
            parties_map[pkey]["remaining_egp"] += to_decimal(inv.remaining_amount_egp)
        net_egp = inv.net_payable_egp if inv.net_payable_egp is not None else inv.amount_egp
        if net_egp is not None:
            parties_map[pkey]["net_payable_egp"] += to_decimal(net_egp)

    parties_summary = [
        InvoicesPartySummary(
            **{
                **pdata,
                "total_egp": float(pdata["total_egp"].quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)),
                "paid_egp": float(pdata["paid_egp"].quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)),
                "remaining_egp": float(pdata["remaining_egp"].quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)),
                "net_payable_egp": float(pdata["net_payable_egp"].quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)),
            }
        )
        for pdata in parties_map.values()
    ]

    has_unpriced = any(inv.amount_egp is None for inv in invoices)
    total_paid_dec = sum((to_decimal(inv.paid_amount_egp) for inv in invoices), _DEC_ZERO).quantize(
        MONEY_QUANTUM, rounding=ROUND_HALF_UP
    )
    total_wht_dec = sum((to_decimal(inv.withholding_tax_amount_egp) for inv in invoices), _DEC_ZERO).quantize(
        MONEY_QUANTUM, rounding=ROUND_HALF_UP
    )
    total_paid = float(total_paid_dec)
    total_wht = float(total_wht_dec)
    if has_unpriced:
        total_amt: Optional[float] = None
        total_rem: Optional[float] = None
        total_net: Optional[float] = None
        readiness: Optional[float] = None
    else:
        total_amt_dec = sum((to_decimal(inv.amount_egp) for inv in invoices), _DEC_ZERO).quantize(
            MONEY_QUANTUM, rounding=ROUND_HALF_UP
        )
        total_rem_dec = sum((to_decimal(inv.remaining_amount_egp) for inv in invoices), _DEC_ZERO).quantize(
            MONEY_QUANTUM, rounding=ROUND_HALF_UP
        )
        total_net_dec = sum(
            (to_decimal(inv.net_payable_egp if inv.net_payable_egp is not None else inv.amount_egp) for inv in invoices),
            _DEC_ZERO,
        ).quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)
        total_amt = float(total_amt_dec)
        total_rem = float(total_rem_dec)
        total_net = float(total_net_dec)
        if total_net_dec <= _DEC_ZERO or total_rem_dec <= Decimal("0.01"):
            readiness = 100.0
        else:
            raw_pct = (total_paid_dec / total_net_dec) * Decimal("100")
            trunc_pct = raw_pct.quantize(MONEY_QUANTUM, rounding=ROUND_DOWN)
            readiness = float(min(Decimal("99.99"), max(Decimal("0.00"), trunc_pct)))

    warnings: List[str] = list(wht_warnings)
    if freight_status == "MISSING":
        if not any(m.code == "XCHK_EXW_FREIGHT_BLANK" for m in messages):
            messages.append(_message("XCHK_EXW_FREIGHT_BLANK", severity="warning", incoterm=incoterm_code))
        warnings.append(
            f"شروط الشحن {incoterm_code} (المستورد يسدد النولون) ولكن خانة النولون في البوليصة فارغة ولم يتم تسجيل فاتورة شحن معتمدة."
        )

    for inv in invoices:
        if inv.remaining_amount_egp is not None and inv.remaining_amount_egp > 0:
            warnings.append(
                f"مستحق غير مسدد لصالح [{inv.party_name}]: {inv.remaining_amount_egp:,.2f} جنيه (فاتورة {inv.invoice_no})"
            )
            messages.append(_message(SETTLEMENT_UNPAID_INVOICE, party_name=inv.party_name,
                                     amount=round(inv.remaining_amount_egp, 2), invoice_no=inv.invoice_no))

    # The reported rate: the goods invoice rate, else the file currency rate today (display only, 0 when missing).
    if goods_rate is not None:
        reported_rate = goods_rate
    elif currency and currency.upper() == "EGP":
        reported_rate = 1.0
    elif currency:
        reported_rate = fx.rate_or_none(currency) or 0.0
    else:
        reported_rate = 0.0

    # Realised FX difference on supplier payments (ACC2-T07): sum(principal paid EGP) - sum(paid FC x invoice rate)
    fx_diff_egp: Optional[float] = None
    paid_principal_egps = [payment_principal_egp(r) for r in paid_supplier_reqs]
    paid_principal_egps = [v for v in paid_principal_egps if v is not None]
    if paid_principal_egps:
        total_paid_debit_egp = sum(float(v) for v in paid_principal_egps)
        fx_diff_egp = round(total_paid_debit_egp - allocated_goods_egp_at_inv_rate, 2)

    from modules.supplier_refunds.service import summary_for_file as supplier_refund_summary_for_file
    refund_summary = supplier_refund_summary_for_file(db, import_file_id)
    for ref_item in refund_summary.get("items", []):
        st = ref_item.get("status")
        if st in ("DUE", "REQUESTED") or (st == "RECEIVED" and not ref_item.get("finance_approved_at")):
            bank_label = ref_item.get("bank_name") or "بنك السويفت"
            warnings.append(
                f"مرتجع مورد مستحق الاسترداد ({ref_item['refund_code']}): {float(ref_item['amount'] or 0.0):,.2f} {ref_item['currency']} "
                f"على {bank_label} (سويفت {ref_item['swift_reference_no']}) — الحالة: {ref_item['status']}"
            )
            messages.append(_message(
                "SETTLEMENT_SUPPLIER_REFUND_OPEN",
                refund_code=ref_item["refund_code"],
                amount=round(float(ref_item["amount"] or 0.0), 2),
                currency=ref_item["currency"],
                swift_reference_no=ref_item["swift_reference_no"],
                bank_name=bank_label,
                status=ref_item["status"],
            ))

    return InvoicesAggregationResponse(
        import_file_id=imp.import_file_id,
        import_file_code=imp.import_file_code or f"IMP-{imp.import_file_id}",
        supplier_name=imp.supplier_name or "المورد الأجنبي",
        currency=currency,
        exchange_rate=round(reported_rate, 4),
        total_invoices_count=len(invoices),
        total_amount_egp=total_amt,
        total_paid_egp=total_paid,
        total_remaining_egp=total_rem,
        total_net_payable_egp=total_net,
        total_withholding_tax_egp=total_wht,
        settlement_readiness_percent=readiness,
        fx_difference_egp=fx_diff_egp,
        financial_settlement_status=imp.financial_settlement_status or "PENDING_SETTLEMENT",
        parties_summary=parties_summary,
        invoices=invoices,
        unsettled_warnings=warnings,
        freight_status=freight_status,
        messages=messages,
        supplier_refunds_open_count=int(refund_summary.get("open_count", 0) or 0),
        supplier_refunds_summary=refund_summary,
    )


def _trade_finance_cost_invoices(db: Session, import_file_id: int) -> List[AggregatedInvoiceItemSchema]:
    """Settlement rows for the bank charges (already debited, so PAID) and the realized FX gain / loss of the
    file's non-cancelled finance instruments. An FX gain is a negative amount: it lowers the landed cost.
    Unsettled FX records (no settlement rate yet) are not realized and are skipped."""
    from modules.trade_finance.model import ImportFinanceInstrument

    rows: List[AggregatedInvoiceItemSchema] = []
    instruments = (
        db.query(ImportFinanceInstrument)
        .filter(
            ImportFinanceInstrument.import_file_id == import_file_id,
            ImportFinanceInstrument.is_active == True,  # noqa: E712
            ImportFinanceInstrument.status != "CANCELLED",
        )
        .order_by(ImportFinanceInstrument.id.asc())
        .all()
    )
    for inst in instruments:
        bank = inst.issuing_bank or "البنك"
        for charge in inst.charges:
            amount = round(float(charge.amount_egp or 0.0), 2)
            if not charge.is_active or amount <= 0:
                continue
            rows.append(AggregatedInvoiceItemSchema(
                invoice_id=f"TMF-CHG-{charge.id}",
                invoice_no=charge.swift_reference or f"BANK-{inst.instrument_number}-{charge.id}",
                invoice_date=str(charge.debit_date),
                party_type="BANK",
                party_type_ar="البنك",
                party_name=bank,
                category="Bank & Financing Charges",
                category_ar="عمولات ومصاريف بنكية وتمويل",
                currency="EGP",
                exchange_rate=1.0,
                amount_fc=amount,
                amount_egp=amount,
                paid_amount_egp=amount,
                remaining_amount_egp=0.0,
                payment_status="PAID",
                payment_reference=inst.instrument_number,
                withholding_tax_rate=0.0,
                withholding_tax_amount_egp=0.0,
                net_payable_egp=amount,
                source_module="Trade Finance (LC / CAD)",
                notes=f"{charge.charge_type} — {inst.instrument_type} {inst.instrument_number}",
            ))
        for fx_rec in inst.fx_records:
            variance = round(float(fx_rec.variance_amount_egp or 0.0), 2)
            if not fx_rec.is_active or fx_rec.settlement_rate is None or variance == 0:
                continue
            rows.append(AggregatedInvoiceItemSchema(
                invoice_id=f"TMF-FX-{fx_rec.id}",
                invoice_no=fx_rec.hedging_contract_ref or f"FXV-{inst.instrument_number}-{fx_rec.id}",
                invoice_date=str(fx_rec.settlement_date or fx_rec.booking_date),
                party_type="BANK",
                party_type_ar="البنك",
                party_name=bank,
                category="Realized FX Variance",
                category_ar="فروق عملة محققة",
                currency="EGP",
                exchange_rate=1.0,
                amount_fc=variance,
                amount_egp=variance,
                paid_amount_egp=variance,
                remaining_amount_egp=0.0,
                payment_status="PAID",
                payment_reference=inst.instrument_number,
                withholding_tax_rate=0.0,
                withholding_tax_amount_egp=0.0,
                net_payable_egp=variance,
                source_module="Trade Finance FX Variance",
                notes=(
                    f"{fx_rec.foreign_currency} {fx_rec.original_amount:,.2f}: "
                    f"{fx_rec.booking_rate} → {fx_rec.settlement_rate} ({fx_rec.variance_nature})"
                ),
            ))
    return rows


def _swift_bank_commission_invoices(
    paid_supplier_reqs: List[Any],
    fx: Optional[SettlementFx] = None,
    *,
    preview: bool = False,
    messages: Optional[List[SettlementMessage]] = None,
) -> List[AggregatedInvoiceItemSchema]:
    """D03 / FIX-06: Emit our_bank_commission_egp (or converted amount) as a separate bank commission expense line.
    Never silently drops a positive foreign-currency commission whose FX rate is missing."""
    rows: List[AggregatedInvoiceItemSchema] = []
    for req in paid_supplier_reqs:
        comm_egp_raw = getattr(req, "our_bank_commission_egp", None)
        comm_amt_raw = getattr(req, "our_bank_commission_amount", None)
        comm_ccy_disp = (
            getattr(req, "our_bank_commission_currency", None)
            or req.swift_transferred_currency
            or req.currency_code
            or "EGP"
        ).strip().upper()
        bearer_label = (getattr(req, "swift_charge_bearer", None) or getattr(req, "charge_bearer", None) or "").strip().upper()
        cat_ar = f"عمولة بنكية لتحويل سويفت ({bearer_label})" if bearer_label else "عمولة بنكية لتحويل سويفت"
        inv_no = f"COMM-{req.swift_reference_no or req.payment_code}"
        comm_egp: Optional[float] = None
        if comm_egp_raw is not None and float(comm_egp_raw) > 0:
            comm_egp = round(float(comm_egp_raw), 2)
        elif comm_amt_raw is not None and float(comm_amt_raw) > 0:
            if comm_ccy_disp == "EGP":
                comm_egp = round(float(comm_amt_raw), 2)
            elif (
                getattr(req, "paid_exchange_rate", None) is not None
                and float(req.paid_exchange_rate) > 0
                and comm_ccy_disp == (req.swift_transferred_currency or req.currency_code or "").strip().upper()
            ):
                comm_egp = round(float(comm_amt_raw) * float(req.paid_exchange_rate), 2)
            elif fx is not None:
                try:
                    rate = fx.rate(comm_ccy_disp, req.swift_receipt_date, item_ref=inv_no)
                except HTTPException as exc:
                    if not preview or not isinstance(exc.detail, dict) or exc.detail.get("code") != SETTLEMENT_FX_RATE_MISSING:
                        raise
                    if messages is not None:
                        params = {k: v for k, v in exc.detail.items() if k not in ("code", "message", "message_en")}
                        messages.append(SettlementMessage(code=SETTLEMENT_FX_RATE_MISSING, params=params, severity="warning"))
                    comm_fc = round(float(comm_amt_raw), 2)
                    rows.append(AggregatedInvoiceItemSchema(
                        invoice_id=f"SWF-COMM-{req.payment_id}",
                        invoice_no=inv_no,
                        invoice_date=str(req.swift_receipt_date or req.request_date or cairo_today()),
                        party_type="BANK",
                        party_type_ar="البنك",
                        party_name=req.bank_name or "بنك السويفت",
                        category="Bank & Financing Charges",
                        category_ar=cat_ar,
                        currency=comm_ccy_disp,
                        exchange_rate=None,
                        amount_fc=comm_fc,
                        amount_egp=None,
                        paid_amount_egp=0.0,
                        remaining_amount_egp=None,
                        payment_status="UNPAID",
                        payment_reference=req.swift_reference_no or req.payment_code,
                        withholding_tax_rate=0.0,
                        withholding_tax_amount_egp=0.0,
                        net_payable_egp=None,
                        source_module="SWIFT Bank Commission",
                        notes=f"Separate bank commission for payment {req.payment_code} ({bearer_label or 'SWIFT'}) — missing FX rate",
                    ))
                    continue
                if rate and rate > 0:
                    comm_egp = round(float(comm_amt_raw) * float(rate), 2)
            else:
                raise fx_rate_missing_error(comm_ccy_disp, req.swift_receipt_date or cairo_today(), item_ref=inv_no)
        if not comm_egp or comm_egp <= 0:
            continue
        comm_fc = round(float(comm_amt_raw), 2) if (comm_amt_raw is not None and float(comm_amt_raw) > 0) else comm_egp
        rows.append(AggregatedInvoiceItemSchema(
            invoice_id=f"SWF-COMM-{req.payment_id}",
            invoice_no=inv_no,
            invoice_date=str(req.swift_receipt_date or req.request_date or cairo_today()),
            party_type="BANK",
            party_type_ar="البنك",
            party_name=req.bank_name or "بنك السويفت",
            category="Bank & Financing Charges",
            category_ar=cat_ar,
            currency=comm_ccy_disp if comm_amt_raw is not None and float(comm_amt_raw) > 0 else "EGP",
            exchange_rate=round(comm_egp / comm_fc, 6) if comm_fc > 0 else 1.0,
            amount_fc=comm_fc,
            amount_egp=comm_egp,
            paid_amount_egp=comm_egp,
            remaining_amount_egp=0.0,
            payment_status="PAID",
            payment_reference=req.swift_reference_no or req.payment_code,
            withholding_tax_rate=0.0,
            withholding_tax_amount_egp=0.0,
            net_payable_egp=comm_egp,
            source_module="SWIFT Bank Commission",
            notes=f"Separate bank commission for payment {req.payment_code} ({req.swift_charge_bearer or req.charge_bearer or 'SWIFT'})",
        ))
    return rows


def confirm_invoices_settlement_service(
    db: Session,
    payload: ConfirmInvoicesSettlementRequest,
    actor: str = "System",
) -> ConfirmInvoicesSettlementResponse:
    """
    CLO-01: Confirms and locks the aggregated invoices for the Import File (once: a second call is a 409).
    - The server re-aggregates the invoices: ``invoices_overrides`` and ``settled_by`` are ignored (Q9, FS-04).
    - Updates ImportFile status, progress to >= 98.5%, and financial settlement summary.
    - Closes SmartTask TSK-0901 (by task code only: never by title, never other STEP_19 tasks).
    - Creates and dispatches downstream SmartTask TSK-0902 for Landed Cost Engine allocation (CLO-02).
    - Emits a central high-priority SystemNotification.
    """
    from modules.smart_tasks.model import SmartTask
    from modules.notifications.model import SystemNotification

    imp = require_active(db, ImportFile, payload.import_file_id, IMPORT_FILE_LABEL_AR, status_code=404)
    ensure_file_open(imp)
    ensure_invoices_not_settled(imp)

    fx = SettlementFx(db, "commercial", bypass_cache=True)
    agg = aggregate_shipment_invoices_service(db, payload.import_file_id, fx=fx, bypass_fx_cache=True)
    invoices = agg.invoices

    unpaid_count = sum(1 for inv in invoices if inv.payment_status != "PAID")
    ensure_invoices_settlement_ready(
        agg.settlement_readiness_percent,
        unpaid_count,
        payload.acknowledge_unpaid,
        total_remaining_egp=agg.total_remaining_egp,
    )

    total_settled_egp = round(sum(inv.amount_egp for inv in invoices), 2)
    today_date = cairo_today()
    today_str = str(today_date)

    old_data = {
        "status": imp.financial_settlement_status,
        "total_expenses_egp": float(imp.financial_settlement_total_egp or 0.0),
        "total_landed_cost_egp": float(imp.actual_landed_cost_total_egp or 0.0),
        "rows": int(imp.financial_settlement_invoices_count or 0),
    }

    # 1. Update ImportFile (with the FOB valuation snapshot and confirmed FX rate snapshot)
    snapshot_fob_valuation(imp, resolve_fob_valuation(db, imp.import_file_id, fx=fx), actor)
    imp.financial_settlement_status = "INVOICES_SETTLED"
    imp.financial_settlement_date = today_date
    imp.financial_settlement_invoices_count = len(invoices)
    imp.financial_settlement_total_egp = total_settled_egp
    imp.financial_settlement_fx_snapshot = {
        "rates": fx.snapshot_rates(),
        "confirmed_at": datetime.now(timezone.utc).isoformat(),
        "confirmed_by": actor,
    }
    current_progress = float(imp.progress_percent or 0.0)
    imp.progress_percent = max(current_progress, 98.5)
    imp.current_stage = "Stage 9: Landed Cost & File Closure"
    imp.current_module = "CLO-01 Final Settlement Invoices Aggregation"
    set_file_tracking(imp, next_action=msg("NA_CLO_CALCULATE_LANDED_COST"))
    from modules.common.record_version import bump_version_only
    bump_version_only(imp, table_name="import_files")

    # 2. Resolve SmartTask TSK-0901
    tasks_901 = db.query(SmartTask).filter(
        SmartTask.import_file_id == imp.import_file_id,
        SmartTask.status != "Completed",
        SmartTask.task_code.ilike("TSK-0901%"),
    ).all()
    ack_suffix = " (unpaid acknowledged)" if payload.acknowledge_unpaid else ""
    for t in tasks_901:
        t.status = "Completed"
        t.is_auto_closed = True
        t.notes = f"Invoices settlement and reconciliation approved by {actor} on {today_str}{ack_suffix}"

    # 3. Create downstream SmartTask TSK-0902
    task_code_902 = f"TSK-0902-{imp.import_file_id}"
    existing_902 = db.query(SmartTask).filter(SmartTask.task_code == task_code_902).first()
    if not existing_902:
        task_msg = msg(
            "FS_TASK_CALCULATE_LANDED_COST",
            import_file_code=imp.import_file_code,
            invoice_count=len(invoices),
            total_amount=round(float(total_settled_egp or 0.0), 2),
        )
        new_task = SmartTask(
            task_code=task_code_902,
            title=render_en(task_msg.code, task_msg.params, "title"),
            description=render_en(task_msg.code, task_msg.params, "body"),
            msg_code=task_msg.code,
            msg_params=task_msg.params,
            step_code="STEP_20",
            task_type="System Generated",
            import_file_id=imp.import_file_id,
            import_file_code=imp.import_file_code,
            phase_name="Stage 9: Landed Cost & File Closure",
            assigned_user=actor,
            priority="High",
            reminder_type="Financial Settlement",
            due_date=today_str,
            status="Pending",
        )
        db.add(new_task)

    # 4. Dispatch central SystemNotification
    notif_msg = msg(
        "FS_INVOICES_SETTLED",
        import_file_code=imp.import_file_code,
        settled_by=actor,
        invoice_count=len(invoices),
        total_amount=round(float(total_settled_egp or 0.0), 2),
    )
    notif = SystemNotification(
        title=render_en(notif_msg.code, notif_msg.params, "title"),
        message=render_en(notif_msg.code, notif_msg.params, "body"),
        msg_code=notif_msg.code,
        msg_params=notif_msg.params,
        severity="INFO",
        category="FINANCIAL_SETTLEMENT",
        entity_type="ImportFile",
        entity_id=imp.import_file_id,
        target_role="ALL",
    )
    db.add(notif)

    db.commit()
    db.refresh(imp)

    new_data = {
        "status": imp.financial_settlement_status,
        "total_expenses_egp": float(imp.financial_settlement_total_egp or 0.0),
        "total_landed_cost_egp": float(imp.actual_landed_cost_total_egp or 0.0),
        "rows": int(imp.financial_settlement_invoices_count or 0),
    }
    best_effort(
        db,
        _audit_import_file,
        "AuditLog for ImportFile confirm invoices",
        db,
        imp,
        "CONFIRM_INVOICES",
        actor,
        new_data=new_data,
        old_data=old_data,
    )

    return ConfirmInvoicesSettlementResponse(
        success=True,
        import_file_id=imp.import_file_id,
        import_file_code=imp.import_file_code or f"IMP-{imp.import_file_id}",
        financial_settlement_status=imp.financial_settlement_status,
        financial_settlement_date=today_str,
        invoices_count=len(invoices),
        total_settled_egp=total_settled_egp,
        progress_percent=imp.progress_percent,
        current_stage=imp.current_stage,
        current_module=imp.current_module,
        next_task_code=task_code_902,
        next_task_title=render_en("FS_TASK_CALCULATE_LANDED_COST", {}, "title"),
        message=f"تم اعتماد تسوية فواتير الشحنة {imp.import_file_code} بنجاح بإجمالي {total_settled_egp:,.2f} جنيه مصري وإطلاق المهمة الذكية التالية.",
    )


# ==============================================================================
# CLO-02: Actual Landed Cost Calculation & Variance Services
# ==============================================================================

ACTUAL_BUCKETS = (
    "Freight", "Insurance", "Customs Duty", "VAT & Taxes", "Clearance & Port", "Inland Transport",
    "Demurrage & Storage", "Other & Admin",
)

# Engine category stored for an aggregated invoice of each actual bucket (FS-01), so a later engine run puts the
# amount in the matching item bucket (Insurance / Demurrage / Other go to allocated_other_egp).
BUCKET_ENGINE_CATEGORY = {
    "Freight": "Freight",
    "Insurance": "Insurance",
    "Customs Duty": "Customs Duty",
    "VAT & Taxes": "VAT",
    "Clearance & Port": "Clearance",
    "Inland Transport": "Inland Transport",
    "Demurrage & Storage": "Demurrage",
    "Other & Admin": "Other",
}


def _is_goods_invoice(inv: AggregatedInvoiceItemSchema) -> bool:
    """The goods (net FOB) rows of the ledger: exact category + source, so an expense whose free-text category
    merely mentions "goods" / "commercial" is never counted as FOB (zero double counting, qJZNzixC)."""
    return inv.category == GOODS_CATEGORY and inv.source_module == GOODS_SOURCE_MODULE


def scale_item_fobs_to_header(items: List[Dict[str, Any]], target_fob_egp: float) -> None:
    """Scale item fob_total_egp so they sum exactly to target_fob_egp using pure Decimal
    and remainder-to-last-eligible-positive policy (M4 owner directive, replaces float+math.floor).
    fob_unit = fob_total / qty (unrounded internally in Decimal).
    """
    if not items:
        return
    fobs = [to_decimal(i.get("fob_total_egp", 0)) for i in items]
    total_fob = sum(fobs, _DEC_ZERO)
    if total_fob <= _DEC_ZERO:
        return
    target_dec = to_decimal(target_fob_egp)
    raw_shares = [(fob / total_fob) * target_dec for fob in fobs]
    allocated = allocate_remainder_to_last(raw_shares, target_dec, quantum=MONEY_QUANTUM)

    for idx, item in enumerate(items):
        item_fob_dec = allocated[idx]
        qty_dec = to_decimal(item.get("qty", 1) or 1)
        item_fob = float(item_fob_dec)
        item["fob_total_egp"] = item_fob
        item["fob_unit_egp"] = float(item_fob_dec / qty_dec) if qty_dec > _DEC_ZERO else item_fob


def calculate_actual_landed_cost_service(
    db: Session,
    import_file_id: int,
    request: Optional[ActualLandedCostCalculationRequest] = None,
    *,
    preview: bool = False,
) -> ActualLandedCostCalculationResponse:
    """
    CLO-02: Actual Landed Cost Calculation & Variance Engine.
    Allocates actual settled expenses from all modules across item lines,
    compares actual landed cost per item and category against estimated simulation (PL-08),
    and computes absolute (EGP) and percentage variance and markup factor.
    """
    response, _ = _calculate_actual_landed_cost(db, import_file_id, request, preview=preview)
    return response


def _calculate_actual_landed_cost(
    db: Session,
    import_file_id: int,
    request: Optional[ActualLandedCostCalculationRequest] = None,
    *,
    preview: bool = False,
    fx: Optional[SettlementFx] = None,
    bypass_fx_cache: bool = False,
) -> Tuple[ActualLandedCostCalculationResponse, List[AggregatedInvoiceItemSchema]]:
    """The CLO-02 calculation plus the aggregated expense invoices it allocated (approve stores them)."""
    imp = require_active(db, ImportFile, import_file_id, IMPORT_FILE_LABEL_AR, status_code=404)

    req = request or ActualLandedCostCalculationRequest()
    pref = req.allocation_preference or "Value-Based"
    if fx is None:
        fx = SettlementFx(db, "commercial", bypass_cache=bypass_fx_cache)
    messages: List[SettlementMessage] = []
    unit_tol = get_float_parameter(db, PARAM_VARIANCE_UNIT_TOLERANCE_EGP, DEFAULT_VARIANCE_UNIT_TOLERANCE_EGP)
    file_tol = get_float_parameter(db, PARAM_VARIANCE_FILE_TOLERANCE_EGP, DEFAULT_VARIANCE_FILE_TOLERANCE_EGP)

    # 1. Fetch simulation estimates (PL-08) for baseline comparison. A domain failure (e.g. missing customs rate)
    # leaves the estimate out with a message; anything else propagates (FS-13).
    try:
        sim = simulate_estimated_landed_cost_service(db, import_file_id)
    except HTTPException as exc:
        logger.warning("Estimated landed cost unavailable for import file %s: %s", import_file_id, exc.detail)
        reason = exc.detail.get("code") if isinstance(exc.detail, dict) else None
        messages.append(_message(ESTIMATE_UNAVAILABLE, reason=reason or f"HTTP_{exc.status_code}"))
        sim = None

    # 2. Fetch all aggregated actual invoices
    agg = aggregate_shipment_invoices_service(
        db,
        import_file_id,
        preview=preview,
        fx=fx,
        bypass_fx_cache=bypass_fx_cache,
    )
    messages.extend(agg.messages)
    all_invoices = agg.invoices
    currency = agg.currency
    exchange_rate = agg.exchange_rate
    has_unpriced_invoice = any(inv.amount_egp is None for inv in all_invoices)
    has_unpriced_po = False

    # Separate FOB Goods from other Expenses
    goods_invoices = [inv for inv in all_invoices if _is_goods_invoice(inv)]
    expense_invoices = [inv for inv in all_invoices if inv not in goods_invoices]

    # Category buckets for actual expenses
    cat_expenses = {
        "Freight": {"ar": "النولون والشحن الدولي", "actual": 0.0, "count": 0},
        "Insurance": {"ar": "التأمين البحري", "actual": 0.0, "count": 0},
        "Customs Duty": {"ar": "ضريبة الوارد الجمركية", "actual": 0.0, "count": 0},
        "VAT & Taxes": {"ar": "ضريبة القيمة المضافة وضريبة الجدول", "actual": 0.0, "count": 0},
        "Clearance & Port": {"ar": "أتعاب التخليص ومصاريف الميناء والـ D/O", "actual": 0.0, "count": 0},
        "Inland Transport": {"ar": "النقل الداخلي والتعتيق", "actual": 0.0, "count": 0},
        "Demurrage & Storage": {"ar": "غرامات التأخير والأرضيات", "actual": 0.0, "count": 0},
        "Other & Admin": {"ar": "مصاريف إدارية وبنكية متنوعة", "actual": 0.0, "count": 0},
    }

    for inv in expense_invoices:
        if is_seller_paid_expense(
            {
                "category": inv.category,
                "party_type": inv.party_type,
                "payer": inv.payer,
                "is_seller_paid": inv.is_seller_paid,
            },
            incoterm=imp.incoterm_code,
        ):
            continue
        if inv.components:
            comp_allocated = 0.0
            for comp in inv.components:
                b = CUSTOMS_COMPONENT_BUCKET.get(comp.component, actual_expense_bucket(comp.category, inv.party_type))
                amt = float(comp.amount_egp or 0.0)
                cat_expenses[b]["actual"] += amt
                cat_expenses[b]["count"] += 1
                comp_allocated += amt
            unallocated = round(float(inv.amount_egp or 0.0) - comp_allocated, 2)
            if abs(unallocated) > 0.01:
                cat_expenses["VAT & Taxes"]["actual"] += unallocated
                if not any(
                    m.code == SETTLEMENT_CUSTOMS_COMPONENTS_INCOMPLETE
                    and m.params.get("invoice_no") == inv.invoice_no
                    for m in messages
                ):
                    mismatch = customs_components_mismatch_info(
                        float(inv.amount_egp or 0.0),
                        list(inv.components),
                        DUTY_COMPONENT_CATEGORIES,
                        actual_duty_source=getattr(inv, "actual_duty_source", None),
                    )
                    if mismatch is not None:
                        messages.append(
                            _message(
                                SETTLEMENT_CUSTOMS_COMPONENTS_INCOMPLETE,
                                invoice_no=inv.invoice_no,
                                **mismatch,
                            )
                        )
        else:
            cat_code = getattr(inv, "category_code", None)
            if cat_code and cat_code in CLEARANCE_CATEGORY_BUCKET:
                bucket = CLEARANCE_CATEGORY_BUCKET[cat_code]
            else:
                bucket = actual_expense_bucket(inv.category, inv.party_type)
            cat_expenses[bucket]["actual"] += float(inv.amount_egp or 0.0)
            cat_expenses[bucket]["count"] += 1

    actual_total_expenses_egp = sum(c["actual"] for c in cat_expenses.values())

    # Estimated numbers from simulation (duty / VAT split = the simulation's own totals, FS-07)
    if sim:
        est_total_fob = sim.total_fob_egp
        # Baseline shows "no estimate" (None) when freight is MISSING (WP-1.7)
        if getattr(sim, "freight_status", None) == "MISSING" or (
            sim.total_freight_egp == 0.0 and getattr(sim, "incoterm", "FOB") in IMPORTER_PAYS_FREIGHT
        ):
            est_freight = None
        else:
            est_freight = sim.total_freight_egp
        est_ins = sim.total_insurance_egp
        est_taxes = sim.total_customs_and_taxes_egp
        est_duty = sim.total_customs_duty_egp
        est_vat = sim.total_vat_and_fees_egp
        est_clearance = sim.total_clearance_and_port_egp
        est_transport = sim.total_inland_transport_egp
        est_demurrage = 0.0 # usually 0 planned
        est_other = sim.total_other_expenses_egp
        est_total_expenses = sim.total_expenses_egp
        est_total_landed = sim.total_landed_cost_egp
        est_markup = sim.average_markup_factor
        cat_est_map = {
            "Freight": est_freight,
            "Insurance": est_ins,
            "Customs Duty": est_duty,
            "VAT & Taxes": est_vat,
            "Clearance & Port": est_clearance,
            "Inland Transport": est_transport,
            "Demurrage & Storage": est_demurrage,
            "Other & Admin": est_other,
        }
        for b_key, est_val in cat_est_map.items():
            if est_val and est_val > 0 and cat_expenses.get(b_key, {}).get("count", 0) == 0:
                messages.append(
                    _message(
                        ACTUAL_SOURCE_MISSING,
                        bucket=b_key,
                        estimated_egp=round(est_val, 2),
                    )
                )
    else:
        est_total_fob = None
        est_freight = None
        est_ins = None
        est_taxes = None
        est_duty = None
        est_vat = None
        est_clearance = None
        est_transport = None
        est_demurrage = None
        est_other = None
        est_total_expenses = None
        est_total_landed = None
        est_markup = None
        cat_est_map = {}

    # 3. Extract items to allocate across: Prefer POLineItem directly if available (ACC2-T01)
    items_raw = []
    line_shares = file_po_line_shares(db, imp, messages=messages)

    sim_map = {}
    if sim and sim.items_breakdown:
        sim_map = {s.item_code: s for s in sim.items_breakdown}

    if line_shares:
        po_rates: Dict[int, Optional[float]] = {}
        for idx, (pl, share_qty, ratio) in enumerate(line_shares):
            if share_qty <= 0.0:
                continue
            if pl.po_id not in po_rates:
                try:
                    po_rates[pl.po_id] = purchase_order_rate_to_egp(pl.purchase_order, fx)
                except HTTPException as exc:
                    if not preview or not isinstance(exc.detail, dict) or exc.detail.get("code") not in (SETTLEMENT_FX_RATE_MISSING, "SETTLEMENT_CURRENCY_MISSING"):
                        raise
                    params = {k: v for k, v in exc.detail.items() if k not in ("code", "message", "message_en")}
                    messages.append(SettlementMessage(code=exc.detail["code"], params=params, severity="warning"))
                    po_rates[pl.po_id] = None
                    has_unpriced_po = True
            po_rate = po_rates[pl.po_id]
            if po_rate is None:
                continue
            qty = share_qty
            u_p = float(pl.unit_price or 0.0)
            fob_tot_egp = round(u_p * qty * po_rate, 2)  # unit_price x qty_share x rate (ACC2-T01)
            fob_u_egp = fob_tot_egp / qty if qty > 0 else 0.0

            s_match = sim_map.get(pl.item_code)
            est_u = float(s_match.unit_landed_cost_egp) if s_match else (float(fob_u_egp * est_markup) if (sim and est_markup) else None)

            items_raw.append({
                "line_no": idx + 1,
                "item_code": pl.item_code or f"ITM-{idx+1:03d}",
                "item_name": display_description(pl, lang="ar") or f"Item #{idx+1}",
                "hs_code": (pl.tariff.hs_code if pl.tariff else "") or imp.hs_code or "",
                "qty": qty,
                "fob_unit_egp": fob_u_egp,
                "fob_total_egp": fob_tot_egp,
                "gross_weight_kg": round(float(pl.gross_weight_kg or 0.0) * ratio, 4),
                "cbm": round(float(pl.total_cbm or 0.0) * ratio, 4),
                "estimated_unit_landed_cost_egp": est_u,
            })

    total_items_fob = sum(i["fob_total_egp"] for i in items_raw)

    # 4. Single FOB basis determination and scaling (ACC2-T06, F08, F09)
    if goods_invoices and not any(inv.amount_egp is None for inv in goods_invoices):
        fob_basis = "INVOICE"
        actual_total_fob_egp = sum(inv.amount_egp for inv in goods_invoices)
        if total_items_fob > 0:
            scale_item_fobs_to_header(items_raw, actual_total_fob_egp)
    elif items_raw and not has_unpriced_po:
        fob_basis = "PO"
        actual_total_fob_egp = total_items_fob
    elif sim and sim.total_fob_egp > 0:
        fob_basis = "ESTIMATE"
        actual_total_fob_egp = sim.total_fob_egp
    elif (imp.estimated_cost or 0) > 0:
        fob_basis = "ESTIMATE"
        est_inv_no = f"COMM-{imp.import_file_code}"
        if currency:
            actual_total_fob_egp = float(imp.estimated_cost) * fx.rate(currency, _as_date(imp.file_opening_date), item_ref=est_inv_no)
        else:
            actual_total_fob_egp = 0.0
    else:
        fob_basis = "ESTIMATE"
        actual_total_fob_egp = 0.0

    actual_total_landed_cost_egp = actual_total_fob_egp + actual_total_expenses_egp
    actual_markup_factor = (actual_total_landed_cost_egp / actual_total_fob_egp) if actual_total_fob_egp > 0 else 1.0
    total_items_wt = sum(i["gross_weight_kg"] for i in items_raw)
    total_items_cbm = sum(i["cbm"] for i in items_raw)
    n_items = len(items_raw)

    raw_ship_mode = (getattr(imp, "shipment_mode", None) or getattr(imp, "shipping_mode", None) or "").strip()
    is_air = raw_ship_mode.upper() == "AIR" or "AIR" in raw_ship_mode.upper() or "طيران" in raw_ship_mode or "جوي" in raw_ship_mode
    default_freight_rule = "Weight-Based" if is_air else "Volume-Based"

    intended_rules = {
        "Freight": default_freight_rule,
        "Insurance": "Value-Based",
        "Customs Duty": "Value-Based",
        "VAT & Taxes": "Value-Based",
        "Clearance & Port": pref,
        "Inland Transport": "Weight-Based",
        "Demurrage & Storage": "Volume-Based",
        "Other & Admin": "Value-Based",
    }

    rules_used: Dict[str, str] = {}
    bucket_ratios: Dict[str, List[float]] = {}
    for b_key in cat_expenses:
        intended = intended_rules.get(b_key, pref)
        ratios, actual_rule, missing = allocation_ratios(items_raw, intended)
        rules_used[b_key] = actual_rule
        bucket_ratios[b_key] = ratios
        if missing and cat_expenses[b_key]["actual"] > 0:
            messages.append(_message(
                ALLOCATION_BASIS_INCOMPLETE,
                bucket=b_key,
                rule=intended,
                item_codes=", ".join(missing),
            ))

    # Reconcile cross-bucket FX fractional-cent residuals at category level first (guarded to
    # rounding-level drift) so categories_breakdown, item buckets, and header expenses stay consistent.
    cat_keys = list(cat_expenses.keys())
    reconciled_cat_totals: Dict[str, float] = {k: round(cat_expenses[k]["actual"], 2) for k in cat_keys}
    if n_items > 0:
        header_exp_cents = _cents_from_float(actual_total_expenses_egp)
        cat_residual_cents = header_exp_cents - sum(_cents_from_float(reconciled_cat_totals[k]) for k in cat_keys)
        nonzero_cat_keys = [k for k in cat_keys if cat_expenses[k]["actual"] != 0.0]
        if (
            nonzero_cat_keys
            and cat_residual_cents != 0
            and abs(cat_residual_cents) <= max(len(nonzero_cat_keys), 2)
        ):
            redistributed = _redistribute_cents_largest_remainder(
                [cat_expenses[k]["actual"] for k in nonzero_cat_keys],
                actual_total_expenses_egp,
            )
            for k, val in zip(nonzero_cat_keys, redistributed):
                reconciled_cat_totals[k] = val

    # Build Categories Breakdown
    categories_breakdown: List[ActualLandedCostCategoryBreakdown] = []
    for c_key, c_data in cat_expenses.items():
        act_val = reconciled_cat_totals[c_key]
        if sim is not None:
            est_val = cat_est_map.get(c_key)
            if est_val is None:
                c_est_egp = None
                c_var_egp = None
                c_var_pct = None
            else:
                v_egp = round(act_val - est_val, 2)
                v_pct = round((v_egp / est_val * 100.0), 2) if est_val > 0 else (100.0 if act_val > 0 else 0.0)
                c_est_egp = round(est_val, 2)
                c_var_egp = v_egp
                c_var_pct = v_pct
        else:
            c_est_egp = None
            c_var_egp = None
            c_var_pct = None

        categories_breakdown.append(ActualLandedCostCategoryBreakdown(
            category=c_key,
            category_ar=c_data["ar"],
            estimated_egp=c_est_egp,
            actual_egp=round(act_val, 2),
            variance_egp=c_var_egp,
            variance_pct=c_var_pct,
            invoices_count=c_data["count"],
            allocation_rule=rules_used[c_key],
        ))

    items_breakdown: List[ActualLandedCostItemLine] = []

    # Allocate each reconciled bucket with exact integer-cent largest-remainder redistribution (M2-ALLOC-CENTS)
    bucket_allocs: Dict[str, List[float]] = {
        b_key: _redistribute_cents_largest_remainder(
            [reconciled_cat_totals[b_key] * bucket_ratios[b_key][idx] for idx in range(n_items)],
            reconciled_cat_totals[b_key],
        )
        for b_key in cat_keys
    }

    if n_items > 0:
        alloc_sums_by_item = [
            round(sum(bucket_allocs[b_key][idx] for b_key in cat_keys), 2)
            for idx in range(n_items)
        ]
        fob_tot_list = [round(itm["fob_total_egp"], 2) for itm in items_raw]
        item_landed_list = [
            round(fob_tot_list[idx] + alloc_sums_by_item[idx], 2)
            for idx in range(n_items)
        ]
        header_landed_cents = _cents_from_float(actual_total_landed_cost_egp)
        landed_residual_cents = header_landed_cents - sum(_cents_from_float(v) for v in item_landed_list)
        # Guard to rounding-level drift only so structural mismatches (e.g. 0-price PO lines vs
        # goods invoice) stay reported in reconciliation_difference_egp and are never fabricated.
        if landed_residual_cents != 0 and abs(landed_residual_cents) <= max(n_items, 2):
            raw_item_totals = [
                itm["fob_total_egp"]
                + sum(cat_expenses[b_key]["actual"] * bucket_ratios[b_key][idx] for b_key in cat_keys)
                for idx, itm in enumerate(items_raw)
            ]
            item_landed_list = _redistribute_cents_largest_remainder(raw_item_totals, actual_total_landed_cost_egp)
    else:
        alloc_sums_by_item = []
        fob_tot_list = []
        item_landed_list = []

    for idx, itm in enumerate(items_raw):
        qty = _unit_qty(itm["qty"])
        fob_tot = fob_tot_list[idx]
        fob_u = itm["fob_unit_egp"]

        # Exact-cent bucket allocations matching header/category totals
        all_freight = bucket_allocs["Freight"][idx]
        all_ins = bucket_allocs["Insurance"][idx]
        all_duty = bucket_allocs["Customs Duty"][idx]
        all_vat = bucket_allocs["VAT & Taxes"][idx]
        all_clearance = bucket_allocs["Clearance & Port"][idx]
        all_transport = bucket_allocs["Inland Transport"][idx]
        all_demurrage = bucket_allocs["Demurrage & Storage"][idx]
        all_other = bucket_allocs["Other & Admin"][idx]

        tot_alloc = alloc_sums_by_item[idx]
        item_landed_tot = item_landed_list[idx]
        item_landed_u = item_landed_tot / qty
        item_mkp = (item_landed_u / fob_u) if fob_u > 0 else 1.0
        item_mkp_pct = (item_mkp - 1.0) * 100.0

        if sim is not None and itm.get("estimated_unit_landed_cost_egp") is not None:
            est_u = float(itm["estimated_unit_landed_cost_egp"])
            u_var = item_landed_u - est_u
            u_var_pct = (u_var / est_u * 100.0) if est_u > 0 else 0.0
            if u_var < -unit_tol:
                v_status = "SAVING"
            elif u_var > unit_tol:
                v_status = "INCREASED"
            else:
                v_status = "MATCHED"
            i_est_u: Optional[float] = round(est_u, 2)
            i_u_var: Optional[float] = round(u_var, 2)
            i_u_var_pct: Optional[float] = round(u_var_pct, 2)
        else:
            i_est_u = None
            i_u_var = None
            i_u_var_pct = None
            v_status = "NO_ESTIMATE"

        items_breakdown.append(ActualLandedCostItemLine(
            line_no=itm["line_no"],
            item_code=itm["item_code"],
            item_name=itm["item_name"],
            hs_code=itm["hs_code"],
            qty=qty,
            gross_weight_kg=round(itm["gross_weight_kg"], 2),
            cbm=round(itm["cbm"], 2),
            fob_unit_egp=round(fob_u, 2),
            fob_total_egp=fob_tot,
            allocated_freight_egp=all_freight,
            allocated_insurance_egp=all_ins,
            allocated_customs_duty_egp=all_duty,
            allocated_vat_egp=all_vat,
            allocated_clearance_egp=all_clearance,
            allocated_inland_transport_egp=all_transport,
            allocated_demurrage_egp=all_demurrage,
            allocated_other_egp=all_other,
            total_allocated_expenses_egp=tot_alloc,
            actual_total_landed_cost_egp=item_landed_tot,
            actual_unit_landed_cost_egp=round(item_landed_u, 2),
            actual_markup_factor=round(item_mkp, 4),
            actual_markup_pct=round(item_mkp_pct, 2),
            estimated_unit_landed_cost_egp=i_est_u,
            unit_cost_variance_egp=i_u_var,
            unit_cost_variance_pct=i_u_var_pct,
            item_variance_status=v_status,
        ))

    # Overall file variances
    if sim is not None:
        fob_var_egp = round(actual_total_fob_egp - est_total_fob, 2)
        fob_var_pct = round((fob_var_egp / est_total_fob * 100.0), 2) if est_total_fob > 0 else 0.0

        exp_var_egp = round(actual_total_expenses_egp - est_total_expenses, 2)
        exp_var_pct = round((exp_var_egp / est_total_expenses * 100.0), 2) if est_total_expenses > 0 else 0.0

        landed_var_egp = round(actual_total_landed_cost_egp - est_total_landed, 2)
        landed_var_pct = round((landed_var_egp / est_total_landed * 100.0), 2) if est_total_landed > 0 else 0.0

        if landed_var_egp < -file_tol:
            overall_status = "UNDER_BUDGET"
            overall_status_ar = f"وفورات في التكلفة بنسبة {abs(landed_var_pct):.1f}% (تحت الميزانية التقديرية)"
        elif landed_var_egp > file_tol:
            overall_status = "OVER_BUDGET"
            overall_status_ar = f"تجاوز وحيود في التكلفة بنسبة {landed_var_pct:.1f}% (فوق الميزانية التقديرية)"
        else:
            overall_status = "ON_BUDGET"
            overall_status_ar = "مطابق للميزانية التقديرية بدقة عالية"

        res_est_fob: Optional[float] = round(est_total_fob, 2)
        res_est_exp: Optional[float] = round(est_total_expenses, 2)
        res_est_landed: Optional[float] = round(est_total_landed, 2)
        res_est_markup: Optional[float] = round(est_markup, 4) if est_markup is not None else None

        exec_summary = (
            f"بلغت التكلفة الإجمالية الفعلية الواصلة للشحنة {imp.import_file_code} ما قيمته "
            f"{actual_total_landed_cost_egp:,.2f} جنيه مصري، مقارنة بالتكلفة التقديرية البالغة "
            f"{est_total_landed:,.2f} جنيه مصري، بفارق انحراف قدره {landed_var_egp:+,.2f} جنيه "
            f"({landed_var_pct:+.1f}% — {overall_status_ar}). "
            f"بلغت قيمة البضاعة الفعلية {actual_total_fob_egp:,.2f} جنيه، ومجموع المصاريف الفعلية "
            f"{actual_total_expenses_egp:,.2f} جنيه موزعة عبر {len(expense_invoices)} فاتورة ومطالبة. "
            f"متوسط معامل الزيادة الفعلي (Landed Markup Factor) يبلغ {actual_markup_factor:.3f}x، "
            f"وتم توزيع المصاريف بنجاح على عدد {len(items_breakdown)} صنف طبقا لقاعدة '{pref}'."
        )
    else:
        fob_var_egp = None
        fob_var_pct = None
        exp_var_egp = None
        exp_var_pct = None
        landed_var_egp = None
        landed_var_pct = None
        overall_status = "NO_ESTIMATE"
        overall_status_ar = "لا يوجد تقدير مبدئي للمقارنة"
        res_est_fob = None
        res_est_exp = None
        res_est_landed = None
        res_est_markup = None

        exec_summary = (
            f"بلغت التكلفة الإجمالية الفعلية الواصلة للشحنة {imp.import_file_code} ما قيمته "
            f"{actual_total_landed_cost_egp:,.2f} جنيه مصري (لا يوجد تقدير مبدئي للمقارنة). "
            f"بلغت قيمة البضاعة الفعلية {actual_total_fob_egp:,.2f} جنيه، ومجموع المصاريف الفعلية "
            f"{actual_total_expenses_egp:,.2f} جنيه موزعة عبر {len(expense_invoices)} فاتورة ومطالبة. "
            f"متوسط معامل الزيادة الفعلي (Landed Markup Factor) يبلغ {actual_markup_factor:.3f}x، "
            f"وتم توزيع المصاريف بنجاح على عدد {len(items_breakdown)} صنف طبقا لقاعدة '{pref}'."
        )

    # Header vs items reconciliation (FS-08, M2-ALLOC-CENTS): exact after largest-remainder redistribution.
    reconciliation_difference = round(
        round(actual_total_landed_cost_egp, 2) - sum(i.actual_total_landed_cost_egp for i in items_breakdown), 2
    )

    if has_unpriced_invoice or has_unpriced_po:
        res_actual_fob: Optional[float] = None if has_unpriced_po or any(inv.amount_egp is None for inv in goods_invoices) else round(actual_total_fob_egp, 2)
        res_actual_exp: Optional[float] = None if any(inv.amount_egp is None for inv in expense_invoices) else round(actual_total_expenses_egp, 2)
        res_actual_landed: Optional[float] = None
        res_actual_markup: Optional[float] = None
        fob_var_egp = None
        fob_var_pct = None
        exp_var_egp = None
        exp_var_pct = None
        landed_var_egp = None
        landed_var_pct = None
        overall_status = "NO_ESTIMATE"
        overall_status_ar = "تعذّر احتساب الإجمالي لوجود بنود بلا سعر صرف"
        exec_summary = (
            f"تعذّر احتساب تكلفة الوصول الفعلية الإجمالية للشحنة {imp.import_file_code} "
            "لوجود بنود بعملة أجنبية بدون سعر صرف مسجل. يرجى إدخال أسعار الصرف في شاشة العملات."
        )
        reconciliation_difference = 0.0
    else:
        res_actual_fob = round(actual_total_fob_egp, 2)
        res_actual_exp = round(actual_total_expenses_egp, 2)
        res_actual_landed = round(actual_total_landed_cost_egp, 2)
        res_actual_markup = round(actual_markup_factor, 4)

    response = ActualLandedCostCalculationResponse(
        import_file_id=imp.import_file_id,
        import_file_code=imp.import_file_code or f"IMP-{imp.import_file_id}",
        supplier_name=imp.supplier_name or "المورد الأجنبي",
        currency=currency,
        exchange_rate=round(exchange_rate, 4),
        incoterm=imp.incoterm_code or "FOB",
        fob_basis=fob_basis,
        allocation_preference=pref,
        total_items_count=len(items_breakdown),
        total_invoices_count=len(all_invoices),
        estimated_total_fob_egp=res_est_fob,
        actual_total_fob_egp=res_actual_fob,
        fob_variance_egp=fob_var_egp,
        fob_variance_pct=fob_var_pct,
        estimated_total_expenses_egp=res_est_exp,
        actual_total_expenses_egp=res_actual_exp,
        expenses_variance_egp=exp_var_egp,
        expenses_variance_pct=exp_var_pct,
        estimated_total_landed_cost_egp=res_est_landed,
        actual_total_landed_cost_egp=res_actual_landed,
        landed_variance_egp=landed_var_egp,
        landed_variance_pct=landed_var_pct,
        estimated_markup_factor=res_est_markup,
        actual_markup_factor=res_actual_markup,
        variance_status=overall_status,
        variance_status_ar=overall_status_ar,
        categories_breakdown=categories_breakdown,
        items_breakdown=items_breakdown,
        executive_summary_ar=exec_summary,
        reconciliation_difference_egp=reconciliation_difference,
        freight_status=agg.freight_status,
        messages=messages,
    )
    return response, expense_invoices


def settlement_expense_row(inv: AggregatedInvoiceItemSchema, allocation_rule: str) -> Dict[str, Any]:
    """An aggregated expense invoice stored on the settlement in the ``ExpenseInvoiceSchema`` shape (FS-01),
    plus the additive ``bucket`` (actual landed-cost bucket) and its source fields.
    Fails closed when currency or foreign exchange rate is missing (never substitutes 1.0)."""
    inv_ccy = (inv.currency or "").strip().upper()
    if not inv_ccy:
        raise currency_missing_error(inv.source_module or "Settlement", inv.invoice_no)
    if inv_ccy == "EGP":
        rate = 1.0
    else:
        if inv.exchange_rate is None or float(inv.exchange_rate) <= 0.0:
            raise fx_rate_missing_error(
                inv_ccy,
                _as_date(inv.invoice_date) or cairo_today(),
                item_ref=inv.invoice_no,
            )
        rate = float(inv.exchange_rate)
    cat_code = getattr(inv, "category_code", None)
    if cat_code and cat_code in CLEARANCE_CATEGORY_BUCKET:
        bucket = CLEARANCE_CATEGORY_BUCKET[cat_code]
    else:
        bucket = actual_expense_bucket(inv.category, inv.party_type)
    row = {
        "invoice_no": inv.invoice_no,
        "category": BUCKET_ENGINE_CATEGORY[bucket],
        "provider_name": inv.party_name,
        "currency": inv_ccy,
        "amount_fx": float(inv.amount_fc or 0.0),
        "exchange_rate": rate,
        "amount_egp": round(float(inv.amount_egp or 0.0), 2),
        "allocation_rule": allocation_rule,
        "bucket": bucket,
        "source_category": inv.category,
        "category_code": inv.category_code,
        "party_type": inv.party_type,
        "invoice_date": inv.invoice_date,
        "source_module": inv.source_module,
        "vat_amount_egp": round(float(getattr(inv, "vat_amount_egp", 0.0) or 0.0), 2),
        "wht_amount_egp": round(float(getattr(inv, "withholding_tax_amount_egp", 0.0) or 0.0), 2),
        "net_payable_egp": round(float(getattr(inv, "net_payable_egp", inv.amount_egp) or 0.0), 2),
        "duty_component": getattr(inv, "duty_component", None),
        "payer": getattr(inv, "payer", None),
        "is_seller_paid": getattr(inv, "is_seller_paid", None),
    }
    for key in ("provider_id", "is_foreign", "wht_subject"):
        val = getattr(inv, key, None)
        if val is not None:
            row[key] = val
    return row


def settlement_item_row(line: ActualLandedCostItemLine) -> Dict[str, Any]:
    """An actual item line stored in the canonical ``ItemLandedCostSchema`` keys (FS-01): customs = duty + VAT,
    other = insurance + demurrage + other. The actual line keys stay additively (canonical keys win)."""
    qty = _unit_qty(line.qty)
    fob_unit_unrounded = (line.fob_total_egp / qty) if qty > 0 else line.fob_unit_egp
    canonical = {
        "item_code": line.item_code,
        "item_name": line.item_name,
        "qty": line.qty,
        "gross_weight_kg": line.gross_weight_kg,
        "cbm": line.cbm,
        "fob_unit_egp": fob_unit_unrounded,
        "fob_total_egp": line.fob_total_egp,
        "allocated_freight_egp": line.allocated_freight_egp,
        "allocated_customs_egp": round(line.allocated_customs_duty_egp + line.allocated_vat_egp, 2),
        "allocated_clearance_egp": line.allocated_clearance_egp,
        "allocated_transport_egp": line.allocated_inland_transport_egp,
        "allocated_other_egp": round(
            line.allocated_insurance_egp + line.allocated_demurrage_egp + line.allocated_other_egp, 2
        ),
        "total_landed_cost_egp": line.actual_total_landed_cost_egp,
        "unit_landed_cost_egp": line.actual_unit_landed_cost_egp,
        "markup_factor": line.actual_markup_factor,
    }
    return {**line.model_dump(), **canonical}


def _read_fx_snapshot_entries(imp: ImportFile) -> Optional[List[Dict[str, Any]]]:
    """Validate and return confirmed snapshot entries.

    Returns ``None`` only for legacy pre-migration rows where the column is SQL NULL.
    Fails closed with HTTP 409 on any corrupted non-null snapshot payload.
    """
    snapshot = getattr(imp, "financial_settlement_fx_snapshot", None)
    if snapshot is None:
        return None
    if not isinstance(snapshot, dict) or not isinstance(snapshot.get("rates"), list):
        raise coded_error(
            status.HTTP_409_CONFLICT,
            SETTLEMENT_FX_RATE_CHANGED,
            "بيانات لقطة أسعار الصرف المؤكدة تالفة أو غير صالحة. يرجى إعادة تأكيد تسوية الفواتير قبل الاعتماد.",
            message_en="Confirmed FX rate snapshot is corrupted or invalid. Please re-confirm invoices settlement before approving.",
            currency=None,
            on_date=cairo_today().isoformat(),
            confirmed_rate=None,
            live_rate=None,
        )
    return snapshot["rates"]


def _parse_confirmed_rate_entry(entry: Any) -> Tuple[str, str, date, Decimal, Optional[str]]:
    if not isinstance(entry, dict):
        raise coded_error(
            status.HTTP_409_CONFLICT,
            SETTLEMENT_FX_RATE_CHANGED,
            "أحد قيود لقطة أسعار الصرف المؤكدة غير صالح. يرجى إعادة تأكيد تسوية الفواتير قبل الاعتماد.",
            message_en="An entry in the confirmed FX rate snapshot is invalid. Please re-confirm invoices settlement before approving.",
            currency=None,
            on_date=cairo_today().isoformat(),
            confirmed_rate=None,
            live_rate=None,
        )
    currency = str(entry.get("currency") or "").upper().strip()
    rate_type = str(entry.get("rate_type") or "commercial").lower().strip()
    on_date = _as_date(entry.get("on_date")) or cairo_today()
    item_ref = entry.get("item_ref")
    if not currency:
        raise coded_error(
            status.HTTP_409_CONFLICT,
            SETTLEMENT_FX_RATE_CHANGED,
            "أحد قيود لقطة أسعار الصرف المؤكدة بدون عملة. يرجى إعادة تأكيد تسوية الفواتير قبل الاعتماد.",
            message_en="An entry in the confirmed FX rate snapshot is missing currency. Please re-confirm invoices settlement before approving.",
            currency=None,
            on_date=on_date.isoformat(),
            confirmed_rate=None,
            live_rate=None,
        )
    raw_confirmed = entry.get("rate")
    if raw_confirmed is None:
        raise fx_rate_missing_error(currency, on_date, item_ref=item_ref)
    try:
        confirmed_rate = Decimal(str(raw_confirmed))
    except InvalidOperation as exc:
        raise fx_rate_missing_error(currency, on_date, item_ref=item_ref) from exc
    if not confirmed_rate.is_finite() or confirmed_rate <= _DEC_ZERO:
        raise fx_rate_missing_error(currency, on_date, item_ref=item_ref)
    return currency, rate_type, on_date, confirmed_rate, item_ref


def ensure_confirmed_fx_rates_match(db: Session, imp: ImportFile) -> None:
    """Verify every FX rate locked at CLO-01 confirmation still matches the live database.

    Reads directly from the database (bypassing the in-memory currency cache) and
    compares exact ``Decimal`` values to avoid float drift. Missing/deactivated/non-finite
    rates fail with 409 ``SETTLEMENT_FX_RATE_MISSING``; changed or corrupted snapshots fail
    with 409 ``SETTLEMENT_FX_RATE_CHANGED``. Legacy confirmations where the snapshot column
    is SQL NULL are tolerated (approval still runs with ``bypass_fx_cache=True``).
    """
    entries = _read_fx_snapshot_entries(imp)
    if entries is None or not entries:
        return

    from modules.currencies.service import CurrencyService

    currency_svc = CurrencyService(db)
    for entry in entries:
        currency, rate_type, on_date, confirmed_rate, item_ref = _parse_confirmed_rate_entry(entry)
        if currency == "EGP":
            continue
        try:
            live_rate, _, live_rate_id = currency_svc.get_exact_rate_to_egp(
                currency,
                rate_type=rate_type,
                as_of_date=on_date,
                bypass_cache=True,
            )
        except HTTPException as exc:
            if exc.status_code in (404, 409):
                raise fx_rate_missing_error(currency, on_date, item_ref=item_ref) from exc
            raise
        if live_rate_id is None or not live_rate.is_finite() or live_rate <= _DEC_ZERO:
            raise fx_rate_missing_error(currency, on_date, item_ref=item_ref)
        if live_rate != confirmed_rate:
            raise fx_rate_changed_error(
                currency,
                on_date,
                confirmed_rate=confirmed_rate,
                live_rate=live_rate,
                item_ref=item_ref,
            )


def ensure_approval_fx_keys_match_snapshot(imp: ImportFile, approval_fx: SettlementFx) -> None:
    """Ensure every live (currency, rate_type, on_date) lookup used at approval was confirmed at CLO-01
    with the exact same Decimal rate (catches newly added currencies, new dates, or EGP->FX additions)."""
    entries = _read_fx_snapshot_entries(imp)
    if entries is None:
        return

    confirmed_map: Dict[Tuple[str, str, str], Decimal] = {}
    for entry in entries:
        currency, rate_type, on_date, confirmed_rate, _ = _parse_confirmed_rate_entry(entry)
        if currency != "EGP":
            confirmed_map[(currency, rate_type, on_date.isoformat())] = confirmed_rate

    for key in sorted(approval_fx._lookups):
        code, rtype, day = key
        if code == "EGP":
            continue
        entry = approval_fx._lookups[key]
        item_ref = entry.get("item_ref")
        try:
            live_rate = Decimal(str(entry["rate"]))
        except (InvalidOperation, KeyError) as exc:
            raise fx_rate_missing_error(code, day, item_ref=item_ref) from exc
        if not live_rate.is_finite() or live_rate <= _DEC_ZERO:
            raise fx_rate_missing_error(code, day, item_ref=item_ref)
        lookup_key = (code, rtype, day.isoformat())
        confirmed_rate = confirmed_map.get(lookup_key)
        if confirmed_rate is None or live_rate != confirmed_rate:
            raise fx_rate_changed_error(
                code,
                day,
                confirmed_rate=confirmed_rate,
                live_rate=live_rate,
                item_ref=item_ref,
            )


def approve_actual_landed_cost_service(
    db: Session,
    payload: ApproveActualLandedCostRequest,
    actor: str = "System",
) -> ApproveActualLandedCostResponse:
    """
    CLO-02: Approves and finalizes the Actual Landed Cost calculation for the Import File.
    - Stores the allocated invoices and item lines on LandedCostSettlementRecord in the canonical settlement
      shapes (FS-01) and freezes it (status Approved).
    - Updates ImportFile status to 'COST_ALLOCATED', sets actual landed cost KPIs, and advances progress >= 99.0%.
    - Resolves SmartTask TSK-0902.
    - Dispatches downstream SmartTask TSK-0903 for Final Dossier Export (CLO-03).
    - Emits central SystemNotification. ``approved_by`` is ignored: the acting user is recorded.
    """
    from modules.smart_tasks.model import SmartTask
    from modules.notifications.model import SystemNotification

    imp = require_active(db, ImportFile, payload.import_file_id, IMPORT_FILE_LABEL_AR, status_code=404)
    ensure_file_open(imp)
    ensure_cost_not_approved(imp, get_settlement_by_import_file_id(db, imp.import_file_id))
    ensure_invoices_settled(imp)
    ensure_confirmed_fx_rates_match(db, imp)

    # Run calculation with a single shared live-DB FX tracker (never stale cache; zero TOCTOU)
    approval_fx = SettlementFx(db, "commercial", bypass_cache=True)
    calc_req = ActualLandedCostCalculationRequest(
        allocation_preference=payload.allocation_preference,
        custom_category_allocation=payload.custom_category_allocation,
    )
    calc, expense_invoices = _calculate_actual_landed_cost(
        db,
        payload.import_file_id,
        calc_req,
        fx=approval_fx,
        bypass_fx_cache=True,
    )
    ensure_approval_fx_keys_match_snapshot(imp, approval_fx)
    if calc.fob_basis == "ESTIMATE":
        raise coded_error(
            status.HTTP_409_CONFLICT,
            SETTLEMENT_ACTUAL_FOB_MISSING,
            "لا يمكن اعتماد تكلفة الوصول الفعلية لعدم وجود فواتير بضائع تجارية أو بنود أمر شراء لتحديد قيمة FOB الفعلية.",
            import_file_id=payload.import_file_id,
        )
    validate_items_allocation_readiness(calc.items_breakdown)
    ensure_customs_not_local_estimate(db, payload.import_file_id)
    ensure_customs_components_reconciled(expense_invoices, DUTY_COMPONENT_CATEGORIES)
    fob_valuation = resolve_fob_valuation(db, imp.import_file_id, fx=approval_fx)
    ensure_approval_fx_keys_match_snapshot(imp, approval_fx)

    now_utc = datetime.now(timezone.utc)
    today_str = str(now_utc.date())

    # 1. Update or create LandedCostSettlementRecord
    settlement = get_settlement_by_import_file_id(db, imp.import_file_id)
    if settlement and settlement.expense_invoices:
        aggregated_nos = {inv.invoice_no for inv in expense_invoices}
        for inv in expense_invoices:
            if getattr(inv, "components", None):
                for comp in inv.components:
                    aggregated_nos.add(f"{inv.invoice_no}/{comp.component}")
        manual_rows = [
            e for e in settlement.expense_invoices
            if e.get("invoice_no") not in aggregated_nos
            and (e.get("invoice_no") or "").split("/")[0] not in aggregated_nos
            and not str(e.get("note") or "").startswith("Auto-fetched")
            and not str(e.get("invoice_no") or "").startswith(RECALC_ADJUSTMENT_PREFIX)
        ]
        ensure_no_manual_rows(manual_rows)

    old_data = _settlement_snapshot_dict(settlement)

    rules_used = {c.category: c.allocation_rule for c in calc.categories_breakdown}
    items_json = [settlement_item_row(itm) for itm in calc.items_breakdown]
    expenses_json = []
    for inv in expense_invoices:
        if inv.components:
            for comp in inv.components:
                comp_bucket = CUSTOMS_COMPONENT_BUCKET.get(comp.component, actual_expense_bucket(comp.category, inv.party_type))
                rule = rules_used.get(comp_bucket, rules_used.get(comp.category, "Value-Based"))
                expenses_json.append({
                    "invoice_no": f"{inv.invoice_no}/{comp.component}",
                    "category": comp.category,
                    "duty_component": comp.component,
                    "provider_name": inv.party_name,
                    "currency": "EGP",
                    "amount_fx": 0.0,
                    "exchange_rate": 1.0,
                    "amount_egp": round(float(comp.amount_egp or 0.0), 2),
                    "allocation_rule": rule,
                    "bucket": comp_bucket,
                    "source_category": comp.category,
                    "category_code": inv.category_code,
                    "party_type": inv.party_type,
                    "invoice_date": inv.invoice_date,
                    "source_module": inv.source_module,
                    "is_seller_paid": False,
                    "payer": "Importer",
                    "note": f"Declaration 46 component {comp.component}",
                })
        else:
            cat_code = getattr(inv, "category_code", None)
            bucket = CLEARANCE_CATEGORY_BUCKET.get(cat_code) if (cat_code and cat_code in CLEARANCE_CATEGORY_BUCKET) else actual_expense_bucket(inv.category, inv.party_type)
            expenses_json.append(
                settlement_expense_row(inv, rules_used.get(bucket, "Value-Based"))
            )

    if not settlement:
        settlement = LandedCostSettlementRecord(
            import_file_id=imp.import_file_id,
            incoterm_code=calc.incoterm,
            expense_invoices=expenses_json,
            total_fob_egp=calc.actual_total_fob_egp,
            total_expenses_egp=calc.actual_total_expenses_egp,
            total_landed_cost_egp=calc.actual_total_landed_cost_egp,
            average_markup_factor=calc.actual_markup_factor,
            item_landed_costs=items_json,
            status="Approved",
            accountant_name=actor,
            notes=payload.notes,
            created_by=actor,
            updated_by=actor,
            created_at=now_utc,
            updated_at=now_utc,
        )
        add_with_new_code(db, settlement)
    else:
        from modules.common.record_version import verify_and_bump_version
        verify_and_bump_version(settlement, getattr(payload, "version", None), table_name="financial_settlement_records", db=db)
        settlement.incoterm_code = calc.incoterm
        settlement.expense_invoices = expenses_json
        settlement.total_fob_egp = calc.actual_total_fob_egp
        settlement.total_expenses_egp = calc.actual_total_expenses_egp
        settlement.total_landed_cost_egp = calc.actual_total_landed_cost_egp
        settlement.average_markup_factor = calc.actual_markup_factor
        settlement.item_landed_costs = items_json
        settlement.status = "Approved"
        settlement.accountant_name = actor
        if payload.notes:
            settlement.notes = f"{settlement.notes or ''}\n{payload.notes}".strip()
        settlement.updated_at = now_utc
        settlement.updated_by = actor

    # Auto-sync Landed Costs into Item Price History
    from modules.master_items.service import MasterItemService
    MasterItemService.update_landed_costs_from_settlement(db, imp.import_file_id, items_json)

    # 2. Update ImportFile (FOB valuation snapshot of the approved landed cost, qJZNzixC)
    snapshot_fob_valuation(imp, fob_valuation, actor)
    imp.financial_settlement_status = "COST_ALLOCATED"
    imp.actual_landed_cost_total_egp = calc.actual_total_landed_cost_egp
    imp.actual_landed_cost_markup_factor = calc.actual_markup_factor
    imp.actual_landed_cost_variance_egp = calc.landed_variance_egp
    imp.actual_landed_cost_variance_pct = calc.landed_variance_pct
    imp.actual_landed_cost_calculated_at = now_utc
    current_progress = float(imp.progress_percent or 0.0)
    imp.progress_percent = max(current_progress, 99.0)
    imp.current_stage = "Stage 9: Landed Cost & File Closure"
    imp.current_module = "CLO-02 Actual Landed Cost Calculation"
    set_file_tracking(imp, next_action=msg("NA_CLO_EXPORT_DOSSIER"))
    from modules.common.record_version import bump_version_only
    bump_version_only(imp, table_name="import_files")

    # 3. Resolve SmartTask TSK-0902
    tasks_902 = db.query(SmartTask).filter(
        SmartTask.import_file_id == imp.import_file_id,
        SmartTask.status != "Completed",
        SmartTask.task_code.ilike("TSK-0902%"),
    ).all()
    for t in tasks_902:
        t.status = "Completed"
        t.is_auto_closed = True
        t.notes = f"Actual landed cost calculated and approved by {actor} on {today_str}"

    # 4. Dispatch downstream SmartTask TSK-0903
    task_code_903 = f"TSK-0903-{imp.import_file_id}"
    existing_903 = db.query(SmartTask).filter(SmartTask.task_code == task_code_903).first()
    if not existing_903:
        task_msg = msg(
            "FS_TASK_EXPORT_DOSSIER",
            import_file_code=imp.import_file_code,
            total_amount=round(float(calc.actual_total_landed_cost_egp or 0.0), 2),
            variance_pct=round(float(calc.landed_variance_pct or 0.0), 1),
        )
        new_task = SmartTask(
            task_code=task_code_903,
            title=render_en(task_msg.code, task_msg.params, "title"),
            description=render_en(task_msg.code, task_msg.params, "body"),
            msg_code=task_msg.code,
            msg_params=task_msg.params,
            step_code="STEP_21",
            task_type="System Generated",
            import_file_id=imp.import_file_id,
            import_file_code=imp.import_file_code,
            phase_name="Stage 9: Landed Cost & File Closure",
            assigned_user=actor,
            priority="High",
            reminder_type="Comprehensive Report",
            due_date=today_str,
            status="Pending",
        )
        db.add(new_task)

    # 5. Dispatch central SystemNotification
    notif_msg = msg(
        "FS_LANDED_COST_APPROVED",
        import_file_code=imp.import_file_code,
        approved_by=actor,
        total_amount=round(float(calc.actual_total_landed_cost_egp or 0.0), 2),
        markup_factor=round(float(calc.actual_markup_factor or 0.0), 3),
        variance_pct=round(float(calc.landed_variance_pct or 0.0), 1),
        variance_status_enum_landed_cost_variance_status=calc.variance_status,
    )
    notif = SystemNotification(
        title=render_en(notif_msg.code, notif_msg.params, "title"),
        message=render_en(notif_msg.code, notif_msg.params, "body"),
        msg_code=notif_msg.code,
        msg_params=notif_msg.params,
        severity="INFO",
        category="FINANCIAL_SETTLEMENT",
        entity_type="ImportFile",
        entity_id=imp.import_file_id,
        target_role="ALL",
    )
    db.add(notif)

    db.commit()
    settlement_id = settlement.settlement_id
    settlement_code = settlement.settlement_code

    new_data = _settlement_snapshot_dict(settlement)
    best_effort(
        db,
        _audit,
        "AuditLog for LandedCostSettlementRecord approve",
        db,
        settlement,
        "APPROVE",
        actor,
        new_data=new_data,
        old_data=old_data,
    )

    # 6. Advance lifecycle board step: a follow-up that never undoes the approval (FS-13)
    from modules.lifecycle_board.service import advance_lifecycle_step_service
    import_file_id = imp.import_file_id
    best_effort(
        db,
        lambda: advance_lifecycle_step_service(
            db=db,
            import_file_id=import_file_id,
            completed_step_code="STEP_20",
            target_step_codes=["STEP_21"],
            notes_msg=msg("FS_LANDED_COST_APPROVED", settlement_code=settlement_code),
            next_action_msg=msg("NA_CLO_EXPORT_DOSSIER"),
            assigned_user=actor,
        ),
        "Lifecycle advance STEP_20->STEP_21",
    )
    db.refresh(imp)

    return ApproveActualLandedCostResponse(
        success=True,
        import_file_id=imp.import_file_id,
        import_file_code=imp.import_file_code or f"IMP-{imp.import_file_id}",
        settlement_id=settlement_id,
        settlement_code=settlement_code,
        financial_settlement_status=imp.financial_settlement_status,
        actual_landed_cost_total_egp=calc.actual_total_landed_cost_egp,
        actual_landed_cost_markup_factor=calc.actual_markup_factor,
        landed_variance_egp=calc.landed_variance_egp,
        landed_variance_pct=calc.landed_variance_pct,
        variance_status=calc.variance_status,
        progress_percent=imp.progress_percent,
        current_stage=imp.current_stage,
        current_module=imp.current_module,
        next_task_code=task_code_903,
        next_task_title=render_en("FS_TASK_EXPORT_DOSSIER", {}, "title"),
        message=f"تم اعتماد تكلفة الوصول الفعلية للشحنة {imp.import_file_code} بنجاح بإجمالي {calc.actual_total_landed_cost_egp:,.2f} جنيه وإطلاق مهمة الملف الشامل.",
    )


def get_shipment_fx_reconciliation(db: Session, import_file_id: int) -> Dict[str, Any]:
    """
    Reconciles customs exchange rate (applied by customs authority for duties/VAT)
    vs commercial bank settlement exchange rates (applied by commercial bank for wire transfers).
    Groups paid foreign-currency transfers strictly by currency so mixed currencies are never summed.
    """
    from modules.customs_clearance.model import CustomsClearanceRecord
    from modules.financial_approval.model import PaymentRequestSession
    from modules.financial_approval.validators import payment_principal_egp, payment_principal_foreign_amount

    customs_rec = db.query(CustomsClearanceRecord).filter(
        CustomsClearanceRecord.import_file_id == import_file_id,
        CustomsClearanceRecord.is_active == True,
    ).first()
    customs_rate = customs_rec.customs_exchange_rate if customs_rec and customs_rec.customs_exchange_rate else None
    decl_date = _as_date(customs_rec.declaration_46_date) if customs_rec is not None else None
    customs_fx = SettlementFx(db, "customs") if customs_rate is not None else None

    # Only actually Paid transfers belong in commercial bank FX reconciliation (exclude unpaid Approved requests).
    payments = db.query(PaymentRequestSession).filter(
        PaymentRequestSession.import_file_id == import_file_id,
        PaymentRequestSession.is_active == True,
        PaymentRequestSession.status == "Paid",
    ).all()

    totals_by_ccy: Dict[str, Dict[str, Decimal]] = {}
    for p in payments:
        ccy = (p.swift_transferred_currency or p.currency_code or "").strip().upper()
        if not ccy or ccy == "EGP":
            continue
        fx_amt = to_decimal(payment_principal_foreign_amount(p))
        realised_egp = payment_principal_egp(p)
        if realised_egp is not None:
            egp_amt = to_decimal(realised_egp)
        elif getattr(p, "paid_exchange_rate", None) and to_decimal(p.paid_exchange_rate) > _DEC_ZERO:
            egp_amt = (fx_amt * to_decimal(p.paid_exchange_rate)).quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)
        else:
            egp_amt = to_decimal(p.requested_amount_egp)
        bucket = totals_by_ccy.setdefault(ccy, {"fx": _DEC_ZERO, "egp": _DEC_ZERO})
        bucket["fx"] += fx_amt
        bucket["egp"] += egp_amt

    rate_quantum = Decimal("0.0001")
    by_currency: Dict[str, Dict[str, Any]] = {}
    for ccy in sorted(totals_by_ccy.keys()):
        total_fx_c = totals_by_ccy[ccy]["fx"]
        total_egp_c = totals_by_ccy[ccy]["egp"]
        bank_rate_c = (
            (total_egp_c / total_fx_c).quantize(rate_quantum, rounding=ROUND_HALF_UP)
            if total_fx_c > _DEC_ZERO
            else None
        )
        # CustomsClearanceRecord.customs_exchange_rate is a scalar USD rate; never subtract it from non-USD currencies.
        if ccy == "USD":
            raw_customs_rate_c = customs_rate
        elif customs_fx is not None:
            raw_customs_rate_c = customs_fx.rate_or_none(ccy, on_date=decl_date)
        else:
            raw_customs_rate_c = None
        customs_rate_c = to_decimal(raw_customs_rate_c) if raw_customs_rate_c is not None else None
        if total_fx_c > _DEC_ZERO and (bank_rate_c is None or customs_rate_c is None):
            var_rate_c: Optional[Decimal] = None
            var_egp_c: Optional[Decimal] = None
            has_var_c: Optional[bool] = None
        else:
            var_rate_c = (
                (bank_rate_c - customs_rate_c).quantize(rate_quantum, rounding=ROUND_HALF_UP)
                if (bank_rate_c is not None and customs_rate_c is not None)
                else _DEC_ZERO
            )
            var_egp_c = (
                (var_rate_c * total_fx_c).quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)
                if total_fx_c > _DEC_ZERO
                else _DEC_ZERO
            )
            has_var_c = abs(var_egp_c) > MONEY_QUANTUM
        by_currency[ccy] = {
            "currency_code": ccy,
            "customs_exchange_rate": float(customs_rate_c) if customs_rate_c is not None else None,
            "commercial_bank_exchange_rate": float(bank_rate_c) if bank_rate_c is not None else None,
            "fx_variance_rate": float(var_rate_c) if var_rate_c is not None else None,
            "fx_variance_total_egp": float(var_egp_c) if var_egp_c is not None else None,
            "has_variance": has_var_c,
            "total_foreign_currency_paid": float(total_fx_c.quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)),
            "total_egp_paid": float(total_egp_c.quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)),
        }

    mixed_currencies = len(by_currency) > 1
    if len(by_currency) == 1:
        only = next(iter(by_currency.values()))
        reported_customs_rate = only["customs_exchange_rate"]
        weighted_bank_rate = only["commercial_bank_exchange_rate"]
        fx_variance_rate = only["fx_variance_rate"]
        fx_variance_total_egp = only["fx_variance_total_egp"]
        has_variance = only["has_variance"]
        total_fx: Optional[float] = only["total_foreign_currency_paid"]
    elif mixed_currencies:
        reported_customs_rate = float(to_decimal(customs_rate)) if customs_rate is not None else None
        weighted_bank_rate = None
        fx_variance_rate = None
        fx_variance_total_egp = None
        has_variance = None
        total_fx = None
    else:
        reported_customs_rate = float(to_decimal(customs_rate)) if customs_rate is not None else None
        weighted_bank_rate = None
        fx_variance_rate = 0.0
        fx_variance_total_egp = 0.0
        has_variance = False
        total_fx = 0.0

    return {
        "import_file_id": import_file_id,
        "customs_exchange_rate": reported_customs_rate,
        "commercial_bank_exchange_rate": weighted_bank_rate,
        "fx_variance_rate": fx_variance_rate,
        "fx_variance_total_egp": fx_variance_total_egp,
        "has_variance": has_variance,
        "total_foreign_currency_paid": total_fx,
        "mixed_currencies": mixed_currencies,
        "by_currency": by_currency,
    }

