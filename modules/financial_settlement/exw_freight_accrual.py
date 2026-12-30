"""
EXW Freight Accrual Sync Service
Modules / Financial Settlement / exw_freight_accrual.py

Provides awarded freight estimate resolution and synchronization of estimated
freight accrual lines for shipments where the buyer pays freight (EXW, FCA, FAS, FOB).
Guarantees:
1. Never invents figures; resolves strictly from awarded RFQ quotations or confirmed bookings.
2. If no quote exists, does not fabricate an estimated line.
3. Automatically replaces/removes the estimated accrual line when an actual freight invoice arrives.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Union
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from modules.common.incoterm_freight_rules import IMPORTER_PAYS_FREIGHT, normalize_incoterm

logger = logging.getLogger(__name__)

# ACC2-T08 / WP-1.7: Safely register is_estimated on AggregatedInvoiceItemSchema if imported
try:
    from pydantic.fields import FieldInfo
    from modules.financial_settlement.schemas import AggregatedInvoiceItemSchema

    if "is_estimated" not in AggregatedInvoiceItemSchema.model_fields:
        AggregatedInvoiceItemSchema.model_fields["is_estimated"] = FieldInfo(
            annotation=bool, default=False, description="True if this is an estimated accrual line"
        )
        AggregatedInvoiceItemSchema.model_rebuild(force=True)
except Exception:
    pass


def resolve_awarded_freight_estimate(
    db: Session,
    import_file_id: int,
    *,
    fx: Optional[Any] = None,
) -> Optional[Dict[str, Any]]:
    """
    Resolves the estimated freight cost from awarded RFQs or confirmed bookings.
    Strictly queries real records; NEVER invents figures or default percentages.

    Returns:
        Dict with keys: amount (float), currency (str), source (str), provider_name (Optional[str])
        or None if no awarded quote / confirmed booking freight is found.
    """
    # 1. Check awarded FreightRFQRequest -> FreightQuotationItem
    try:
        from modules.freight_quotations.model import FreightRFQRequest, FreightQuotationItem

        awarded_rfq = (
            db.query(FreightRFQRequest)
            .filter(
                FreightRFQRequest.import_file_id == import_file_id,
                FreightRFQRequest.is_active == True,
            )
            .order_by(FreightRFQRequest.rfq_id.desc())
            .first()
        )
        if awarded_rfq:
            winning_q = None
            if awarded_rfq.selected_quotation_id:
                winning_q = (
                    db.query(FreightQuotationItem)
                    .filter(
                        FreightQuotationItem.quotation_id == awarded_rfq.selected_quotation_id,
                    )
                    .first()
                )
            if not winning_q:
                winning_q = (
                    db.query(FreightQuotationItem)
                    .filter(
                        FreightQuotationItem.rfq_id == awarded_rfq.rfq_id,
                        FreightQuotationItem.is_awarded == True,
                    )
                    .first()
                )
            if winning_q:
                q_cost = float(winning_q.ocean_freight_cost or winning_q.total_cost or 0.0)
                if q_cost > 0:
                    raw_ccy = (winning_q.currency_code or "").strip().upper()
                    return {
                        "amount": q_cost,
                        "currency": raw_ccy or None,
                        "source": "FreightRFQ",
                        "provider_name": winning_q.provider_name or "RFQ Winner",
                    }
    except SQLAlchemyError as exc:
        logger.exception("Failed querying awarded freight RFQ estimate for import_file_id=%s: %s", import_file_id, exc)
        raise

    # 2. Check confirmed ShipmentBooking
    try:
        from modules.freight_booking.model import ShipmentBooking

        booking = (
            db.query(ShipmentBooking)
            .filter(
                ShipmentBooking.import_file_id == import_file_id,
                ShipmentBooking.is_active == True,
            )
            .order_by(ShipmentBooking.booking_id.desc())
            .first()
        )
        if booking:
            # 2a. Check inside cost_charges_data first using explicit freight category/type charges.
            # Convert heterogeneous charge currencies via amount_usd (or SettlementFx) instead of
            # tagging a USD/mixed total with the last item's currency.
            freight_entries = []
            if isinstance(booking.cost_charges_data, list) and booking.cost_charges_data:
                for ch in booking.cost_charges_data:
                    if not isinstance(ch, dict):
                        continue
                    cat = str(ch.get("charge_category") or "").strip().upper()
                    ctype = str(ch.get("charge_type") or "").strip().upper()
                    is_base = bool(ch.get("is_base_freight"))
                    if cat == "FREIGHT" or ctype in ("OCEAN_FREIGHT", "AIR_FREIGHT", "FREIGHT") or is_base:
                        ch_curr = str(ch.get("currency") or "USD").strip().upper() or "USD"
                        native_amt = float(ch.get("amount") or ch.get("freight_amount") or ch.get("total") or 0.0)
                        usd_amt = float(ch.get("amount_usd") or 0.0)
                        if native_amt > 0 or usd_amt > 0:
                            freight_entries.append((ch_curr, native_amt, usd_amt))

            freight_charges_sum = 0.0
            freight_charges_curr = "USD"
            found_freight_breakdown = False
            if freight_entries:
                distinct_currs = {curr for curr, _, _ in freight_entries}
                if len(distinct_currs) == 1:
                    only_curr = next(iter(distinct_currs))
                    if all(native > 0 for _, native, _ in freight_entries):
                        freight_charges_sum = sum(native for _, native, _ in freight_entries)
                        freight_charges_curr = only_curr
                        found_freight_breakdown = True
                    elif only_curr == "USD" and all(usd > 0 for _, _, usd in freight_entries):
                        freight_charges_sum = sum(usd for _, _, usd in freight_entries)
                        freight_charges_curr = "USD"
                        found_freight_breakdown = True

                if not found_freight_breakdown:
                    fx_inst = fx
                    usd_rate = None
                    ref_date = getattr(booking, "booking_confirmation_date", None) or getattr(
                        booking, "booking_request_date", None
                    )
                    if hasattr(ref_date, "date"):
                        ref_date = ref_date.date()
                    for ch_curr, native_amt, usd_amt in freight_entries:
                        if usd_amt > 0:
                            freight_charges_sum += usd_amt
                            found_freight_breakdown = True
                        elif ch_curr == "USD" and native_amt > 0:
                            freight_charges_sum += native_amt
                            found_freight_breakdown = True
                        elif native_amt > 0:
                            if fx_inst is None:
                                from modules.financial_settlement.landed_cost_engine_service import SettlementFx
                                fx_inst = SettlementFx(db)
                            if usd_rate is None:
                                usd_rate = fx_inst.rate_or_none("USD", ref_date)
                            ccy_rate = fx_inst.rate_or_none(ch_curr, ref_date)
                            if ccy_rate and usd_rate and usd_rate > 0:
                                freight_charges_sum += native_amt * (ccy_rate / usd_rate)
                                found_freight_breakdown = True
                    freight_charges_curr = "USD"

            if found_freight_breakdown and freight_charges_sum > 0:
                return {
                    "amount": round(freight_charges_sum, 2),
                    "currency": freight_charges_curr,
                    "source": "ShipmentBooking (cost_charges_data)",
                    "provider_name": booking.freight_forwarder_name or booking.shipping_line_name or "Carrier",
                    "includes_port_charges": False,
                    "notes": "Sourced from booking cost_charges_data (pure freight)",
                }

            # 2b. If no breakdown exists, fallback to total_freight_cost_usd or original_freight_cost_usd
            # but mark the estimate as 'includes port charges' rather than silent!
            b_cost = float(booking.total_freight_cost_usd or booking.original_freight_cost_usd or 0.0)
            if b_cost > 0:
                return {
                    "amount": b_cost,
                    "currency": "USD",
                    "source": "ShipmentBooking",
                    "provider_name": booking.freight_forwarder_name or booking.shipping_line_name or "Carrier",
                    "includes_port_charges": True,
                    "notes": "[ESTIMATED - INCLUDES PORT CHARGES] Unsegregated booking freight total",
                }
    except SQLAlchemyError as exc:
        logger.exception("Failed querying shipment booking freight estimate for import_file_id=%s: %s", import_file_id, exc)
        raise

    # No real awarded quote or booking figure found -> return None (never invent)
    return None


def _is_estimated_freight(item: Any) -> bool:
    """Helper to detect whether an expense item is an estimated freight accrual line."""
    if isinstance(item, dict):
        inv = str(item.get("invoice_number") or item.get("invoice_no") or "").upper()
        inv_id = str(item.get("invoice_id") or "").upper()
        is_est = bool(item.get("is_estimated"))
        notes = str(item.get("notes") or "").upper()
        pay_ref = str(item.get("payment_reference") or "").upper()
        return bool(
            is_est
            or inv == "EST-FRT-ACCRUAL"
            or inv_id == "EST-FRT-ACCRUAL"
            or "[ESTIMATED]" in notes
            or "ESTIMATED" in notes
            or pay_ref == "ESTIMATED-ACCRUAL"
        )
    else:
        inv = str(getattr(item, "invoice_no", "") or getattr(item, "invoice_number", "") or "").upper()
        inv_id = str(getattr(item, "invoice_id", "") or "").upper()
        is_est = bool(getattr(item, "is_estimated", False))
        notes = str(getattr(item, "notes", "") or "").upper()
        pay_ref = str(getattr(item, "payment_reference", "") or "").upper()
        return bool(
            is_est
            or inv == "EST-FRT-ACCRUAL"
            or inv_id == "EST-FRT-ACCRUAL"
            or "[ESTIMATED]" in notes
            or "ESTIMATED" in notes
            or pay_ref == "ESTIMATED-ACCRUAL"
        )


def has_actual_freight_invoice(
    db: Optional[Session],
    import_file_id: Optional[int],
    existing_expenses: Optional[List[Union[Dict[str, Any], Any]]] = None,
) -> bool:
    """
    Checks if an actual (non-estimated) freight invoice exists in the passed expenses list
    or in the database (LogisticsServiceInvoice).
    """
    if existing_expenses:
        for exp in existing_expenses:
            if _is_estimated_freight(exp):
                continue

            cat = str(exp.get("category") if isinstance(exp, dict) else getattr(exp, "category", "")).lower()
            bucket = str(exp.get("bucket") if isinstance(exp, dict) else getattr(exp, "bucket", "")).lower()
            cat_code = str(exp.get("category_code") if isinstance(exp, dict) else getattr(exp, "category_code", "")).lower()
            source_mod = str(exp.get("source_module") if isinstance(exp, dict) else getattr(exp, "source_module", "")).lower()

            if "storage" in cat or "demurrage" in cat or "detention" in cat:
                continue

            if (
                "freight" in cat
                or "freight" in bucket
                or cat_code in ("freight", "ocean_freight", "air_freight", "ocean/air freight")
                or "freight booking" in source_mod
                or ("logistics service invoice" in source_mod and "freight" in cat)
            ):
                return True

    if db is not None and import_file_id is not None:
        try:
            from modules.logistics_invoices.model import LogisticsServiceInvoice

            count = (
                db.query(LogisticsServiceInvoice)
                .filter(
                    LogisticsServiceInvoice.shipment_id == import_file_id,
                    LogisticsServiceInvoice.is_active == True,
                    LogisticsServiceInvoice.partner_type == "freight",
                )
                .count()
            )
            if isinstance(count, (int, float)) and count > 0:
                return True
            elif not isinstance(count, (int, float)):
                try:
                    if int(count) > 0:
                        return True
                except (TypeError, ValueError):
                    pass
        except SQLAlchemyError as exc:
            logger.exception("Failed querying actual freight invoices for import_file_id=%s: %s", import_file_id, exc)
            raise

    return False


def get_actual_freight_invoiced_egp(
    existing_expenses: Optional[List[Union[Dict[str, Any], Any]]] = None,
    default_fx: Optional[float] = None,
    default_fx_currency: Optional[str] = None,
) -> float:
    """Returns the sum of actual (non-estimated) freight amounts in EGP from existing expenses.
    Never borrows an unrelated quote's FX rate for a foreign invoice without its own rate."""
    from fastapi import HTTPException
    from modules.financial_settlement.landed_cost_engine_service import _as_date, cairo_today
    from modules.financial_settlement.validators import fx_rate_missing_error

    total = 0.0
    if not existing_expenses:
        return total
    for exp in existing_expenses:
        if _is_estimated_freight(exp):
            continue
        cat = str(exp.get("category") if isinstance(exp, dict) else getattr(exp, "category", "")).lower()
        bucket = str(exp.get("bucket") if isinstance(exp, dict) else getattr(exp, "bucket", "")).lower()
        cat_code = str(exp.get("category_code") if isinstance(exp, dict) else getattr(exp, "category_code", "")).lower()
        source_mod = str(exp.get("source_module") if isinstance(exp, dict) else getattr(exp, "source_module", "")).lower()

        if "storage" in cat or "demurrage" in cat or "detention" in cat:
            continue

        if (
            "freight" in cat
            or "freight" in bucket
            or cat_code in ("freight", "ocean_freight", "air_freight", "ocean/air freight")
            or "freight booking" in source_mod
            or ("logistics service invoice" in source_mod and "freight" in cat)
        ):
            raw_egp = exp.get("amount_egp") if isinstance(exp, dict) else getattr(exp, "amount_egp", None)
            if raw_egp is not None:
                amt_egp = float(raw_egp or 0.0)
            else:
                raw_amt = exp.get("amount") if isinstance(exp, dict) else getattr(exp, "amount", None)
                if raw_amt is None:
                    raw_amt = exp.get("amount_fc") if isinstance(exp, dict) else getattr(exp, "amount_fc", 0.0)
                curr = str((exp.get("currency") if isinstance(exp, dict) else getattr(exp, "currency", "")) or "").strip().upper()
                if curr and curr != "EGP":
                    own_rate = float(
                        (exp.get("exchange_rate") if isinstance(exp, dict) else getattr(exp, "exchange_rate", None)) or 0.0
                    )
                    if own_rate > 0 and own_rate != 1.0:
                        amt_egp = float(raw_amt or 0.0) * own_rate
                    elif (
                        default_fx is not None
                        and default_fx > 0
                        and default_fx_currency
                        and default_fx_currency.strip().upper() == curr
                    ):
                        amt_egp = float(raw_amt or 0.0) * default_fx
                    else:
                        inv_no = (
                            (exp.get("invoice_no") or exp.get("invoice_number"))
                            if isinstance(exp, dict)
                            else (getattr(exp, "invoice_no", None) or getattr(exp, "invoice_number", None))
                        )
                        inv_dt = exp.get("invoice_date") if isinstance(exp, dict) else getattr(exp, "invoice_date", None)
                        raise fx_rate_missing_error(curr, _as_date(inv_dt) or cairo_today(), item_ref=inv_no)
                else:
                    amt_egp = float(raw_amt or 0.0)
            total += amt_egp
    return round(total, 2)


def _accrual_fx_warning(exc: Any) -> Optional[Any]:
    from fastapi import HTTPException
    from modules.financial_settlement.schemas import SettlementMessage
    from modules.financial_settlement.validators import SETTLEMENT_CURRENCY_MISSING, SETTLEMENT_FX_RATE_MISSING

    if isinstance(exc, HTTPException) and isinstance(exc.detail, dict):
        code = exc.detail.get("code")
        if code in (SETTLEMENT_FX_RATE_MISSING, SETTLEMENT_CURRENCY_MISSING):
            params = {k: v for k, v in exc.detail.items() if k not in ("code", "message", "message_en")}
            return SettlementMessage(code=code, params=params, severity="warning")
    return None


def sync_exw_freight_accrual(
    db: Session,
    import_file_id: int,
    incoterm: Optional[str],
    existing_expenses: List[Any],
    fx: Optional[Any] = None,
    as_schema: Optional[bool] = None,
    *,
    preview: bool = False,
    messages: Optional[List[Any]] = None,
) -> List[Any]:
    """
    Synchronizes estimated ocean freight accrual in existing_expenses.

    Rules:
    - If incoterm is not in IMPORTER_PAYS_FREIGHT: removes any existing estimated freight accrual line.
    - If incoterm is in IMPORTER_PAYS_FREIGHT:
        - Resolves awarded freight estimate strictly from awarded RFQs or confirmed bookings.
        - If no estimate found: does NOT create any estimated line (never invents figures).
        - If currency is missing or FX rate is missing:
            - preview=False: fails closed with HTTP 409 (no silent 1.0 fallback).
            - preview=True: appends a warning message and returns an unpriced accrual line (None EGP/rate).
        - If an actual freight invoice exists:
            - If actual invoice covers full estimate: removes all estimated accrual lines.
            - If actual invoice is partial (uncovered remainder): keeps the uncovered remainder ESTIMATED.
        - If no actual invoice exists: adds/updates full estimated line labeled [ESTIMATED].
    - Idempotency: ensures calling aggregation repeatedly produces no duplicate accrual lines.
    """
    from fastapi import HTTPException
    from modules.financial_settlement.landed_cost_engine_service import SettlementFx, cairo_today
    from modules.financial_settlement.validators import currency_missing_error, fx_rate_missing_error

    inco = normalize_incoterm(incoterm)
    actual_exists = has_actual_freight_invoice(db, import_file_id, existing_expenses)

    # If incoterm does not require importer to pay freight:
    # Purge any estimated accrual line.
    if inco not in IMPORTER_PAYS_FREIGHT:
        return [item for item in existing_expenses if not _is_estimated_freight(item)]

    # Incoterm requires importer to pay freight:
    awarded = resolve_awarded_freight_estimate(db, import_file_id, fx=fx)
    if not awarded:
        # Never fabricate numbers!
        return [item for item in existing_expenses if not _is_estimated_freight(item)]

    quote_amount = float(awarded["amount"])
    quote_curr = (awarded.get("currency") or "").strip().upper() or None
    accrual_id = "EST-FRT-ACCRUAL"

    # Determine fx rate to convert quote to EGP (fail closed — never invent 1.0 or borrow USD)
    est_fx: Optional[float] = None
    unpriced_warning: Optional[Any] = None

    if not quote_curr:
        err = currency_missing_error(awarded.get("source") or "Freight Quote", accrual_id)
        if not preview:
            raise err
        unpriced_warning = _accrual_fx_warning(err)
    elif quote_curr == "EGP":
        est_fx = 1.0
    else:
        try:
            fx_inst = fx if fx is not None else SettlementFx(db, "commercial")
            if isinstance(fx_inst, SettlementFx):
                est_fx = fx_inst.rate(quote_curr, item_ref=accrual_id)
            elif hasattr(fx_inst, "rate_or_none"):
                maybe_rate = fx_inst.rate_or_none(quote_curr)
                if maybe_rate is None or maybe_rate <= 0:
                    raise fx_rate_missing_error(quote_curr, cairo_today(), item_ref=accrual_id)
                est_fx = float(maybe_rate)
            elif hasattr(fx_inst, "rate"):
                est_fx = fx_inst.rate(quote_curr)
            else:
                raise fx_rate_missing_error(quote_curr, cairo_today(), item_ref=accrual_id)
        except HTTPException as exc:
            warning = _accrual_fx_warning(exc) if preview else None
            if warning is None:
                raise
            unpriced_warning = warning
            est_fx = None

    if unpriced_warning is not None and messages is not None:
        messages.append(unpriced_warning)

    if est_fx is None:
        effective_est_egp: Optional[float] = None
        effective_amount_fc = quote_amount
        if awarded.get("includes_port_charges"):
            accrual_notes = "[ESTIMATED - INCLUDES PORT CHARGES] استحقاق نولون شحن تقديري من حجز الشحن (سعر الصرف غير متاح)"
        else:
            accrual_notes = "[ESTIMATED] استحقاق نولون شحن تقديري من عرض الأسعار المعتمد (سعر الصرف غير متاح)"
    else:
        full_est_egp = round(quote_amount * est_fx, 2)
        actual_invoiced_egp = get_actual_freight_invoiced_egp(
            existing_expenses,
            default_fx=est_fx,
            default_fx_currency=quote_curr,
        )

        # If full actual freight invoice has arrived (covers or exceeds estimate), purge estimated lines
        if actual_invoiced_egp >= full_est_egp and actual_exists:
            return [item for item in existing_expenses if not _is_estimated_freight(item)]

        # If partial actual invoice exists, keep uncovered remainder ESTIMATED
        if actual_invoiced_egp > 0:
            effective_est_egp = round(full_est_egp - actual_invoiced_egp, 2)
            effective_amount_fc = round(effective_est_egp / est_fx, 2) if est_fx > 0 else effective_est_egp
            accrual_id = "EST-FRT-REMAINDER"
            if awarded.get("includes_port_charges"):
                accrual_notes = f"[ESTIMATED REMAINDER - INCLUDES PORT CHARGES] نولون شحن تقديري متبقي (يشمل مصاريف الميناء) بعد فاتورة فعلية جزئية ({actual_invoiced_egp:.2f} ج.م)"
            else:
                accrual_notes = f"[ESTIMATED REMAINDER] نولون شحن تقديري متبقي بعد فاتورة فعلية جزئية ({actual_invoiced_egp:.2f} ج.م)"
        else:
            effective_est_egp = full_est_egp
            effective_amount_fc = quote_amount
            accrual_id = "EST-FRT-ACCRUAL"
            if awarded.get("includes_port_charges"):
                accrual_notes = "[ESTIMATED - INCLUDES PORT CHARGES] استحقاق نولون شحن تقديري من حجز الشحن (يشمل مصاريف الميناء وغير مفصل)"
            else:
                accrual_notes = "[ESTIMATED] استحقاق نولون شحن تقديري من عرض الأسعار المعتمد"

    # Determine schema mode vs dict mode
    is_schema_mode = as_schema if as_schema is not None else any(not isinstance(x, dict) for x in existing_expenses)

    if is_schema_mode:
        from modules.financial_settlement.schemas import AggregatedInvoiceItemSchema
        try:
            from utils.date_utils import cairo_today
            today_str = str(cairo_today())
        except Exception:
            from datetime import date
            today_str = str(date.today())

        accrual_item = AggregatedInvoiceItemSchema(
            invoice_id=accrual_id,
            invoice_no=accrual_id,
            invoice_date=today_str,
            party_type="CARRIER",
            party_type_ar="وكيل الشحن / الخط الملاحي",
            party_name=awarded.get("provider_name") or "تقديري - وكيل الشحن",
            category="Ocean/Air Freight",
            category_ar="نولون الشحن الدولي ومصاريف الشحن",
            currency=quote_curr,
            exchange_rate=est_fx,
            amount_fc=effective_amount_fc,
            amount_egp=effective_est_egp,
            paid_amount_egp=0.0,
            remaining_amount_egp=effective_est_egp,
            payment_status="UNPAID",
            payment_reference="ESTIMATED-ACCRUAL",
            withholding_tax_rate=0.0,
            withholding_tax_amount_egp=0.0,
            net_payable_egp=effective_est_egp,
            source_module="Estimated Freight Accrual",
            notes=accrual_notes,
            is_estimated=True,
        )
    else:
        accrual_item = {
            "invoice_number": accrual_id,
            "invoice_no": accrual_id,
            "category": "Freight",
            "bucket": "Freight",
            "amount": effective_amount_fc,
            "amount_egp": effective_est_egp,
            "currency": quote_curr,
            "is_estimated": True,
            "notes": accrual_notes,
        }

    # Idempotent replacement: replace first estimated line in place or append; drop duplicates
    found = False
    result: List[Any] = []
    for item in existing_expenses:
        if _is_estimated_freight(item):
            if not found:
                result.append(accrual_item)
                found = True
        else:
            result.append(item)

    if not found:
        result.append(accrual_item)

    return result


def determine_freight_status(
    incoterm: Optional[str],
    existing_expenses: Optional[List[Any]] = None,
    db: Optional[Session] = None,
    import_file_id: Optional[int] = None,
) -> str:
    """
    Determines freight status:
    - 'INCOMPLETE': A partial freight invoice exists and uncovered remainder is kept as ESTIMATED.
    - 'ACTUAL': An actual, non-estimated freight invoice fully covers freight.
    - 'ESTIMATED': An estimated freight accrual line is present (no actual invoice yet).
    - 'MISSING': Importer pays freight (EXW, FOB, FCA, FAS) but no actual or estimated freight exists.
    - 'NOT_APPLICABLE': Foreign seller pays freight (CIF, CFR, CIP, CPT, DDP, DAP, DPU, etc.) and no separate freight invoice is charged.
    """
    inco = normalize_incoterm(incoterm, default="FOB")
    has_actual = has_actual_freight_invoice(db, import_file_id, existing_expenses)
    has_estimated = False
    if existing_expenses:
        for exp in existing_expenses:
            if _is_estimated_freight(exp):
                has_estimated = True
                break

    if has_actual and has_estimated:
        return "INCOMPLETE"

    if has_actual:
        return "ACTUAL"

    if has_estimated:
        return "ESTIMATED"

    if inco in IMPORTER_PAYS_FREIGHT:
        return "MISSING"

    return "NOT_APPLICABLE"


__all__ = [
    "resolve_awarded_freight_estimate",
    "has_actual_freight_invoice",
    "sync_exw_freight_accrual",
    "determine_freight_status",
]

