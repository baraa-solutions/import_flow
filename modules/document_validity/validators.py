"""Validation helpers and coded error builders for document validity & GAFTA."""

from __future__ import annotations

import calendar
from datetime import date, timedelta
from typing import Optional, Tuple

from fastapi import HTTPException

from modules.common import system_messages as sm

DEFAULT_WARNING_DAYS = 14
LEGACY_UNSPECIFIED_AR = "غير محدد"
NEWS_SOURCE_TAG = "المصدر خبري"


def dv_error(
    status_code: int,
    code: str,
    *,
    message: Optional[str] = None,
) -> HTTPException:
    """Build a coded HTTPException whose code is registered in system_messages.CATALOG."""
    rendered = message if message is not None else sm.render_en(code, {}, "note")
    return HTTPException(
        status_code=status_code,
        detail={
            "code": code,
            "message": rendered,
        },
    )


def normalize_country_code(country_code: str) -> str:
    return (country_code or "").strip().upper()


def ensure_owner_approved_for_confirmation(
    current_status: Optional[str],
    target_status: Optional[str],
    owner_approved: bool,
    *,
    is_owner: bool = False,
    mutating_confirmed: bool = False,
) -> None:
    """Block CONFIRMED creation, promotion, or mutation of CONFIRMED records
    unless the authenticated user is a server-verified ADMIN owner AND sets owner_approved=True."""
    requires_approval = (
        target_status == "CONFIRMED"
        or (mutating_confirmed and current_status == "CONFIRMED")
    )
    if not requires_approval:
        return
    if not (is_owner and owner_approved):
        raise dv_error(403, "GAFTA_OWNER_APPROVAL_REQUIRED")


def add_months(base_date: date, months: int) -> date:
    """Add calendar months clamping the day to the target month's last day."""
    total_months = (base_date.month - 1) + months
    year = base_date.year + total_months // 12
    month = total_months % 12 + 1
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(base_date.day, last_day))


def compute_expiry_from_duration(
    reference_date: Optional[date],
    validity_days: Optional[int],
    validity_months: Optional[int],
) -> Optional[date]:
    """Compute an expiry date only when explicit duration and reference date are known."""
    if reference_date is None:
        return None
    if validity_days is not None:
        return reference_date + timedelta(days=validity_days)
    if validity_months is not None:
        return add_months(reference_date, validity_months)
    return None


def evaluate_validity_status(
    expiry_date: Optional[date],
    *,
    today: date,
    warning_days: int = DEFAULT_WARNING_DAYS,
) -> Tuple[str, Optional[int]]:
    """Classify document expiry relative to ``today``.

    Boundary rules:
    - ``expiry_date is None`` -> ``("MISSING_DATE", None)``
    - ``expiry_date < today`` (``days_remaining < 0``) -> ``("EXPIRED", days_remaining)``
    - ``0 <= days_remaining <= warning_days`` (including ``expiry_date == today``) -> ``("EXPIRING_SOON", days_remaining)``
    - ``days_remaining > warning_days`` -> ``("VALID", days_remaining)``
    """
    if expiry_date is None:
        return "MISSING_DATE", None
    days_remaining = (expiry_date - today).days
    if days_remaining < 0:
        return "EXPIRED", days_remaining
    if days_remaining <= max(0, warning_days):
        return "EXPIRING_SOON", days_remaining
    return "VALID", days_remaining
