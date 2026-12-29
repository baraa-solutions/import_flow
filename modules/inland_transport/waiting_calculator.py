"""
Pure D05 Loading Waiting / Detention calculator for inland transport bookings.

Rules:
- Strictly independent from inland freight (transport_fare_egp).
- Required terms: loading_arrival_at, loading_end_at, waiting_free_allowance_minutes,
  waiting_rate_amount, waiting_rate_unit ('HOUR'|'DAY'), waiting_rounding_rule
  ('EXACT'|'CEIL_30MIN'|'CEIL_HOUR'|'CEIL_DAY'), waiting_currency.
- If ANY required term is missing -> waiting_term_status='UNDETERMINED', cost=None
  (NEVER silently defaults to 0 or invents free allowance/rate).
- Rejects loading_end_at < loading_arrival_at, negative allowance/rate, non-finite floats,
  or unknown rate_unit / rounding_rule.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import List, Optional

WAITING_RATE_UNITS = frozenset({"HOUR", "DAY"})
WAITING_ROUNDING_RULES = frozenset({"EXACT", "CEIL_30MIN", "CEIL_HOUR", "CEIL_DAY"})
WAITING_STATUS_CALCULATED = "CALCULATED"
WAITING_STATUS_UNDETERMINED = "UNDETERMINED"


@dataclass(frozen=True)
class LoadingWaitingResult:
    waiting_term_status: str
    waiting_cost_amount: Optional[float]
    waiting_cost_egp: Optional[float]
    total_minutes: Optional[float] = None
    chargeable_minutes: Optional[float] = None
    billable_minutes: Optional[float] = None
    missing_terms: List[str] = field(default_factory=list)


def _aware_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def calculate_loading_waiting(
    *,
    loading_arrival_at: Optional[datetime],
    loading_end_at: Optional[datetime],
    waiting_free_allowance_minutes: Optional[int],
    waiting_rate_amount: Optional[float],
    waiting_rate_unit: Optional[str],
    waiting_rounding_rule: Optional[str],
    waiting_currency: Optional[str],
) -> LoadingWaitingResult:
    """Compute loading waiting / detention cost strictly from explicit terms.

    Raises ``ValueError`` for invalid provided values (e.g. end < arrival, negative rate/allowance,
    non-finite numbers, invalid enum strings). Returns ``UNDETERMINED`` with ``cost=None``
    whenever any required term is absent.
    """
    norm_unit = waiting_rate_unit.strip().upper() if isinstance(waiting_rate_unit, str) and waiting_rate_unit.strip() else None
    norm_round = waiting_rounding_rule.strip().upper() if isinstance(waiting_rounding_rule, str) and waiting_rounding_rule.strip() else None
    norm_curr = waiting_currency.strip().upper() if isinstance(waiting_currency, str) and waiting_currency.strip() else None

    if waiting_free_allowance_minutes is not None:
        if isinstance(waiting_free_allowance_minutes, bool) or not isinstance(waiting_free_allowance_minutes, int):
            raise ValueError("waiting_free_allowance_minutes")
        if waiting_free_allowance_minutes < 0:
            raise ValueError("waiting_free_allowance_minutes")

    if waiting_rate_amount is not None:
        if isinstance(waiting_rate_amount, bool):
            raise ValueError("waiting_rate_amount")
        rate_val = float(waiting_rate_amount)
        if not math.isfinite(rate_val) or rate_val < 0:
            raise ValueError("waiting_rate_amount")
    else:
        rate_val = None

    if norm_unit is not None and norm_unit not in WAITING_RATE_UNITS:
        raise ValueError("waiting_rate_unit")

    if norm_round is not None and norm_round not in WAITING_ROUNDING_RULES:
        raise ValueError("waiting_rounding_rule")

    if loading_arrival_at is not None and loading_end_at is not None:
        arr_utc = _aware_utc(loading_arrival_at)
        end_utc = _aware_utc(loading_end_at)
        if end_utc < arr_utc:
            raise ValueError("loading_range")
    else:
        arr_utc = _aware_utc(loading_arrival_at) if loading_arrival_at is not None else None
        end_utc = _aware_utc(loading_end_at) if loading_end_at is not None else None

    missing: List[str] = []
    if arr_utc is None:
        missing.append("loading_arrival_at")
    if end_utc is None:
        missing.append("loading_end_at")
    if waiting_free_allowance_minutes is None:
        missing.append("waiting_free_allowance_minutes")
    if rate_val is None:
        missing.append("waiting_rate_amount")
    if norm_unit is None:
        missing.append("waiting_rate_unit")
    if norm_round is None:
        missing.append("waiting_rounding_rule")
    if norm_curr is None:
        missing.append("waiting_currency")

    if missing:
        return LoadingWaitingResult(
            waiting_term_status=WAITING_STATUS_UNDETERMINED,
            waiting_cost_amount=None,
            waiting_cost_egp=None,
            missing_terms=missing,
        )

    total_minutes = (end_utc - arr_utc).total_seconds() / 60.0
    chargeable_minutes = max(0.0, total_minutes - float(waiting_free_allowance_minutes))

    if chargeable_minutes <= 0.0:
        billable_minutes = 0.0
    elif norm_round == "EXACT":
        billable_minutes = chargeable_minutes
    elif norm_round == "CEIL_30MIN":
        billable_minutes = math.ceil(chargeable_minutes / 30.0) * 30.0
    elif norm_round == "CEIL_HOUR":
        billable_minutes = math.ceil(chargeable_minutes / 60.0) * 60.0
    elif norm_round == "CEIL_DAY":
        billable_minutes = math.ceil(chargeable_minutes / 1440.0) * 1440.0
    else:  # pragma: no cover - guarded above
        raise ValueError("waiting_rounding_rule")

    units = billable_minutes / 60.0 if norm_unit == "HOUR" else billable_minutes / 1440.0
    cost_amount = round(units * rate_val, 2)
    cost_egp = cost_amount if norm_curr == "EGP" else None

    return LoadingWaitingResult(
        waiting_term_status=WAITING_STATUS_CALCULATED,
        waiting_cost_amount=cost_amount,
        waiting_cost_egp=cost_egp,
        total_minutes=round(total_minutes, 2),
        chargeable_minutes=round(chargeable_minutes, 2),
        billable_minutes=round(billable_minutes, 2),
        missing_terms=[],
    )
