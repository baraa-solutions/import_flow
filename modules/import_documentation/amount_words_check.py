"""
Invoice Amount in Words Check
Modules / Import Documentation / amount_words_check.py

Validates the written amount in words against the numeric invoice total:
- Uses modules.common.amount_words.parse_amount_words to compare VALUE (not text)
- Missing amount in words: returns None (permissive)
- Mismatch: returns INV_AMOUNT_WORDS_MISMATCH (WARNING)
- Payment Mode Escalation: raises severity to CRITICAL for LC / CAD shipments
"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, Optional, Union

from modules.common.amount_words import parse_amount_words


def check_amount_words(
    numeric_total: Union[float, int, Decimal, str, None],
    currency: Optional[str],
    text: Optional[str],
    payment_mode: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """
    Checks that the text representation of the total invoice amount
    matches the declared numeric total.

    Args:
        numeric_total: The numeric invoice total (e.g. 39820.00).
        currency: The invoice currency code (e.g. "USD").
        text: The amount in words statement (e.g. "SAY TOTAL USD THIRTY-NINE THOUSAND EIGHT HUNDRED AND TWENTY ONLY").
        payment_mode: Payment terms code (e.g. "LC", "CAD", "OPEN_ACCOUNT", "ADVANCE").
                      If payment_mode is LC or CAD, discrepancies are raised to CRITICAL (banks reject discrepancies).

    Returns:
        None if text is absent or if numeric total matches parsed amount in words.
        Finding dictionary with INV_AMOUNT_WORDS_MISMATCH if values differ.
    """
    if not text or not str(text).strip():
        # Permissive: no finding if text is missing
        return None

    if numeric_total is None:
        return None

    try:
        clean_numeric_str = str(numeric_total).replace(",", "").strip()
        expected_val = Decimal(clean_numeric_str).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except Exception:
        return None

    parsed_val = parse_amount_words(text)
    try:
        parsed_val = parsed_val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except Exception:
        pass

    diff = abs(expected_val - parsed_val)

    if diff > Decimal("0.009"):
        # Payment mode check: LC and CAD strictly require zero document discrepancies
        is_strict_payment = False
        if payment_mode:
            pm = str(payment_mode).upper().strip()
            if any(k in pm for k in ("LC", "L/C", "CAD", "LETTER_OF_CREDIT", "CASH_AGAINST_DOCUMENTS", "DOCUMENTARY")):
                is_strict_payment = True

        severity = "CRITICAL" if is_strict_payment else "WARNING"
        curr_str = f" {currency}" if currency else ""

        return {
            "code": "INV_AMOUNT_WORDS_MISMATCH",
            "severity": severity,
            "expected_numeric": float(expected_val),
            "parsed_words_value": float(parsed_val),
            "amount_in_words_text": str(text).strip(),
            "currency": currency or "USD",
            "payment_mode": payment_mode,
            "message_en": (
                f"Invoice amount in words ({parsed_val:,.2f}{curr_str}) does not match "
                f"numeric total ({expected_val:,.2f}{curr_str})"
            ),
            "message_ar": (
                f"مبلغ الفاتورة بالحروف ({parsed_val:,.2f}{curr_str}) لا يتطابق "
                f"مع الإجمالي العددي ({expected_val:,.2f}{curr_str})"
            ),
            "suggestion_en": (
                "Request an amended invoice or credit note from the supplier. Under LC/CAD, banks will refuse payment."
                if is_strict_payment
                else "Confirm the intended commercial total with the supplier."
            ),
            "suggestion_ar": (
                "اطلب فاتورة مصححة من المورد الأجنبي. في اعتمادات LC/CAD يرفض البنك المستندات لوجود خلاف."
                if is_strict_payment
                else "تأكد من القيمة الإجمالية الصحيحة مع المورد."
            ),
        }

    return None
