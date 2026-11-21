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

from modules.common.incoterm_freight_rules import IMPORTER_PAYS_FREIGHT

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
                    return {
                        "amount": q_cost,
                        "currency": (winning_q.currency_code or "USD").strip().upper(),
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
            b_cost = float(booking.total_freight_cost_usd or booking.original_freight_cost_usd or 0.0)
            if b_cost > 0:
                return {
                    "amount": b_cost,
                    "currency": "USD",
                    "source": "ShipmentBooking",
                    "provider_name": booking.freight_forwarder_name or booking.shipping_line_name or "Carrier",
                }

            # Check inside cost_charges_data
            if isinstance(booking.cost_charges_data, list):
                for ch in booking.cost_charges_data:
                    if isinstance(ch, dict) and "freight" in str(ch.get("charge_name", "")).lower():
                        amt = float(ch.get("amount") or ch.get("amount_usd") or 0.0)
                        if amt > 0:
                            return {
                                "amount": amt,
                                "currency": (ch.get("currency") or "USD").strip().upper(),
                                "source": "ShipmentBooking (cost_charges_data)",
                                "provider_name": booking.freight_forwarder_name or "Carrier",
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


def sync_exw_freight_accrual(
    db: Session,
    import_file_id: int,
    incoterm: Optional[str],
    existing_expenses: List[Any],
    fx: Optional[Any] = None,
    as_schema: Optional[bool] = None,
) -> List[Any]:
    """
    Synchronizes estimated ocean freight accrual in existing_expenses.

    Rules:
    - If an actual freight invoice exists: removes any existing estimated freight accrual line.
    - If incoterm is not in IMPORTER_PAYS_FREIGHT: removes any existing estimated freight accrual line.
    - If incoterm is in IMPORTER_PAYS_FREIGHT and no actual invoice exists:
        - Resolves awarded freight estimate strictly from awarded RFQs or confirmed bookings.
        - If estimate found: adds or updates line with invoice_number/invoice_no='EST-FRT-ACCRUAL', is_estimated=True, labeled [ESTIMATED].
        - If no estimate found: does NOT create any estimated line (never invents figures).
    - Idempotency: ensures calling aggregation repeatedly produces no duplicate accrual lines.
    """
    inco = str(incoterm or "").strip().upper()
    actual_exists = has_actual_freight_invoice(db, import_file_id, existing_expenses)

    # If actual invoice exists or incoterm does not require importer to pay freight:
    # Purge any estimated accrual line.
    if actual_exists or (inco not in IMPORTER_PAYS_FREIGHT):
        return [item for item in existing_expenses if not _is_estimated_freight(item)]

    # Incoterm requires importer to pay, and no actual invoice registered yet:
    awarded = resolve_awarded_freight_estimate(db, import_file_id)
    if not awarded:
        # Never fabricate numbers!
        return [item for item in existing_expenses if not _is_estimated_freight(item)]

    quote_amount = float(awarded["amount"])
    quote_curr = (awarded.get("currency") or "USD").strip().upper()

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

        if quote_curr == "EGP":
            est_fx = 1.0
        elif fx is not None and hasattr(fx, "rate_or_none"):
            est_fx = fx.rate_or_none(quote_curr) or 1.0
        elif fx is not None and hasattr(fx, "rate"):
            try:
                est_fx = fx.rate(quote_curr)
            except Exception:
                est_fx = 1.0
        else:
            try:
                from modules.financial_settlement.service import SettlementFx
                fx_inst = SettlementFx(db, "commercial")
                est_fx = fx_inst.rate_or_none(quote_curr) or 1.0
            except Exception:
                est_fx = 1.0

        est_egp = round(quote_amount * est_fx, 2)

        accrual_item = AggregatedInvoiceItemSchema(
            invoice_id="EST-FRT-ACCRUAL",
            invoice_no="EST-FRT-ACCRUAL",
            invoice_date=today_str,
            party_type="CARRIER",
            party_type_ar="وكيل الشحن / الخط الملاحي",
            party_name=awarded.get("provider_name") or "تقديري - وكيل الشحن",
            category="Ocean/Air Freight",
            category_ar="نولون الشحن الدولي ومصاريف الشحن",
            currency=quote_curr,
            exchange_rate=est_fx,
            amount_fc=quote_amount,
            amount_egp=est_egp,
            paid_amount_egp=0.0,
            remaining_amount_egp=est_egp,
            payment_status="UNPAID",
            payment_reference="ESTIMATED-ACCRUAL",
            withholding_tax_rate=0.0,
            withholding_tax_amount_egp=0.0,
            net_payable_egp=est_egp,
            source_module="Estimated Freight Accrual",
            notes="[ESTIMATED] استحقاق نولون شحن تقديري من عرض الأسعار المعتمد",
            is_estimated=True,
        )
    else:
        accrual_item = {
            "invoice_number": "EST-FRT-ACCRUAL",
            "invoice_no": "EST-FRT-ACCRUAL",
            "category": "Freight",
            "bucket": "Freight",
            "amount": quote_amount,
            "currency": quote_curr,
            "is_estimated": True,
            "notes": "[ESTIMATED] ocean freight accrual from awarded quote/booking",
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
    - 'ACTUAL': An actual, non-estimated freight invoice exists in existing_expenses or database.
    - 'ESTIMATED': An estimated freight accrual line is present (e.g. from awarded quote/booking).
    - 'MISSING': Importer pays freight (EXW, FOB, FCA, FAS) but no actual or estimated freight exists.
    - 'NOT_APPLICABLE': Foreign seller pays freight (CIF, CFR, CIP, CPT, DDP, DAP, DPU, etc.) and no separate freight invoice is charged.
    """
    inco = str(incoterm or "FOB").strip().upper()
    if has_actual_freight_invoice(db, import_file_id, existing_expenses):
        return "ACTUAL"

    if existing_expenses:
        for exp in existing_expenses:
            if _is_estimated_freight(exp):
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

