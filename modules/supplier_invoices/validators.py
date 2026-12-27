"""Validation helpers, normalizers, and coded HTTP error builders for supplier invoices Stage 2."""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, Optional

from fastapi import HTTPException

from modules.common import system_messages as sm

_CURRENCY_RE = re.compile(r"^[A-Z]{3}$")
_TWO_DP = Decimal("0.01")


def si_error(
    status_code: int,
    code: str,
    *,
    params: Optional[Dict[str, Any]] = None,
    extra: Optional[Dict[str, Any]] = None,
) -> HTTPException:
    """Build a coded HTTPException whose code is registered in system_messages.CATALOG."""
    safe_params = params or {}
    detail: Dict[str, Any] = {
        "code": code,
        "message": sm.render_en(code, safe_params, "note"),
    }
    if safe_params:
        detail["params"] = safe_params
    if extra:
        detail.update(extra)
    return HTTPException(status_code=status_code, detail=detail)


def normalize_invoice_number(value: str) -> str:
    """Trim, collapse internal whitespace, and uppercase an invoice number."""
    cleaned = " ".join((value or "").strip().upper().split())
    if not cleaned:
        raise si_error(422, "SUPPLIER_INVOICE_CURRENCY_INVALID")
    return cleaned


def normalize_currency_code(value: str) -> str:
    """Validate and uppercase a 3-letter ISO 4217 currency code."""
    cleaned = (value or "").strip().upper()
    if not _CURRENCY_RE.match(cleaned):
        raise si_error(422, "SUPPLIER_INVOICE_CURRENCY_INVALID")
    return cleaned


def normalize_incoterm(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    cleaned = value.strip().upper()
    return cleaned or None


def normalize_uom_code(value: str) -> str:
    cleaned = (value or "").strip().upper()
    return cleaned


def round_money(value: Decimal) -> Decimal:
    return Decimal(value).quantize(_TWO_DP, rounding=ROUND_HALF_UP)


def aging_bucket_for_days(days_open: int) -> str:
    if days_open <= 30:
        return "0_30"
    if days_open <= 60:
        return "31_60"
    if days_open <= 90:
        return "61_90"
    return "90_PLUS"


def parse_legacy_date(raw: Any) -> Optional[date]:
    if raw is None:
        return None
    if isinstance(raw, date):
        return raw
    text = str(raw).strip()
    if not text:
        return None
    # Handle YYYY-MM-DD or ISO timestamps gracefully without inventing dates.
    candidate = text[:10]
    try:
        return date.fromisoformat(candidate)
    except ValueError:
        return None
