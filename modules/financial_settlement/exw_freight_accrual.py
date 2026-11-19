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

from typing import Any, Dict, List, Optional, Union
from sqlalchemy.orm import Session

from modules.common.incoterm_freight_rules import IMPORTER_PAYS_FREIGHT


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
        if awarded_rfq and awarded_rfq.selected_quotation_id:
            winning_q = (
                db.query(FreightQuotationItem)
                .filter(
                    FreightQuotationItem.quotation_id == awarded_rfq.selected_quotation_id,
                    FreightQuotationItem.rfq_id == awarded_rfq.rfq_id,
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
    except Exception:
        pass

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
    except Exception:
        pass

    # No real awarded quote or booking figure found -> return None (never invent)
    return None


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
            is_est = exp.get("is_estimated") if isinstance(exp, dict) else getattr(exp, "is_estimated", False)
            inv_no = str(exp.get("invoice_number") or exp.get("invoice_no") if isinstance(exp, dict) else getattr(exp, "invoice_no", "")).upper()
            if is_est or inv_no == "EST-FRT-ACCRUAL":
                continue

            cat = str(exp.get("category") if isinstance(exp, dict) else getattr(exp, "category", "")).lower()
            bucket = str(exp.get("bucket") if isinstance(exp, dict) else getattr(exp, "bucket", "")).lower()
            cat_code = str(exp.get("category_code") if isinstance(exp, dict) else getattr(exp, "category_code", "")).lower()

            if (
                "freight" in cat
                or "freight" in bucket
                or cat_code in ("freight", "ocean_freight", "air_freight", "ocean/air freight")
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
            if count > 0:
                return True
        except Exception:
            pass

    return False


def sync_exw_freight_accrual(
    db: Session,
    import_file_id: int,
    incoterm: Optional[str],
    existing_expenses: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """
    Synchronizes estimated ocean freight accrual in existing_expenses.

    Rules:
    - If an actual freight invoice exists: removes any existing estimated freight accrual line.
    - If incoterm is not in IMPORTER_PAYS_FREIGHT: removes any existing estimated freight accrual line.
    - If incoterm is in IMPORTER_PAYS_FREIGHT and no actual invoice exists:
        - Resolves awarded freight estimate.
        - If estimate found: adds or updates line with invoice_number='EST-FRT-ACCRUAL', is_estimated=True.
        - If no estimate found: does NOT create any estimated line (returns existing unmodified).
    """
    inco = str(incoterm or "").strip().upper()
    actual_exists = has_actual_freight_invoice(db, import_file_id, existing_expenses)

    def _is_estimated_freight(item: Dict[str, Any]) -> bool:
        inv = str(item.get("invoice_number") or item.get("invoice_no") or "").upper()
        return bool(item.get("is_estimated") and inv == "EST-FRT-ACCRUAL")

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
    quote_curr = awarded.get("currency") or "USD"

    updated = False
    result: List[Dict[str, Any]] = []
    for item in existing_expenses:
        if _is_estimated_freight(item):
            updated_item = dict(item)
            updated_item["amount"] = quote_amount
            updated_item["currency"] = quote_curr
            result.append(updated_item)
            updated = True
        else:
            result.append(item)

    if not updated:
        result.append({
            "invoice_number": "EST-FRT-ACCRUAL",
            "category": "Freight",
            "bucket": "Freight",
            "amount": quote_amount,
            "currency": quote_curr,
            "is_estimated": True,
            "notes": "ESTIMATED ocean freight accrual from awarded quote/booking",
        })

    return result
