"""
Cairo business-day calendar helper for Egyptian banking SLAs.

Reuses ``cairo_today`` and ``cairo_date`` from ``modules.common.clock``.
Default Egyptian weekend: Friday (4) and Saturday (5).
Public bank holidays are read dynamically from the ``cairo_bank_holidays`` table
(starts empty; never hardcode speculative movable Hijri dates).

Boundary convention:
- ``business_days_between(start_date, end_date, ...)`` is **start-exclusive, end-inclusive**:
  it counts business days ``d`` such that ``start_date < d <= end_date``.
  Examples:
    - Same day (``start == end``) -> ``0``.
    - ``end_date < start_date`` -> ``0``.
    - Thursday -> Sunday (with Fri/Sat weekend) -> ``1`` (only Sunday is counted).
- ``union_paused_business_days(start_date, end_date, pause_intervals, ...)`` treats each
  pause interval ``(pause_start, pause_end)`` as inclusive calendar days, clamps open pauses
  (``pause_end is None``) to ``end_date``, clamps all intervals to the counted window
  ``[start_date + 1 day, end_date]``, merges overlapping/adjacent intervals **before** counting
  so overlapping pauses are never double-subtracted, and counts Cairo business days within
  the merged union.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Collection, FrozenSet, Iterable, List, Optional, Tuple

from sqlalchemy.orm import Session

from modules.common.clock import cairo_date, cairo_today

# Python weekday(): Monday=0 ... Friday=4, Saturday=5, Sunday=6.
EGYPT_WEEKEND_DAYS: FrozenSet[int] = frozenset({4, 5})

__all__ = [
    "EGYPT_WEEKEND_DAYS",
    "cairo_date",
    "cairo_today",
    "load_active_bank_holidays",
    "is_cairo_business_day",
    "business_days_between",
    "merge_date_intervals",
    "union_paused_business_days",
]


def load_active_bank_holidays(db: Optional[Session]) -> FrozenSet[date]:
    """Return active Cairo bank holiday dates from ``cairo_bank_holidays``."""
    if db is None:
        return frozenset()
    from modules.bank_form4.model import CairoBankHoliday

    rows = (
        db.query(CairoBankHoliday.holiday_date)
        .filter(CairoBankHoliday.is_active.is_(True))
        .all()
    )
    return frozenset(d for (d,) in rows if d is not None)


def is_cairo_business_day(
    day: date,
    *,
    holidays: Optional[Collection[date]] = None,
    weekend_days: FrozenSet[int] = EGYPT_WEEKEND_DAYS,
) -> bool:
    """Return True if ``day`` is a Cairo business day (not weekend and not an active bank holiday)."""
    if day.weekday() in weekend_days:
        return False
    if holidays and day in holidays:
        return False
    return True


def business_days_between(
    start_date: date,
    end_date: date,
    *,
    holidays: Optional[Collection[date]] = None,
    weekend_days: FrozenSet[int] = EGYPT_WEEKEND_DAYS,
) -> int:
    """Count Cairo business days in the half-open interval ``(start_date, end_date]``."""
    if end_date <= start_date:
        return 0
    holiday_set = set(holidays) if holidays else set()
    count = 0
    cursor = start_date + timedelta(days=1)
    while cursor <= end_date:
        if cursor.weekday() not in weekend_days and cursor not in holiday_set:
            count += 1
        cursor += timedelta(days=1)
    return count


def merge_date_intervals(intervals: Iterable[Tuple[date, date]]) -> List[Tuple[date, date]]:
    """Sort and merge overlapping or contiguous inclusive ``(start, end)`` date intervals."""
    normalized = sorted((s, e) for s, e in intervals if s <= e)
    if not normalized:
        return []
    merged: List[Tuple[date, date]] = [normalized[0]]
    for start, end in normalized[1:]:
        prev_start, prev_end = merged[-1]
        if start <= prev_end + timedelta(days=1):
            merged[-1] = (prev_start, max(prev_end, end))
        else:
            merged.append((start, end))
    return merged


def union_paused_business_days(
    start_date: date,
    end_date: date,
    pause_intervals: Iterable[Tuple[date, Optional[date]]],
    *,
    holidays: Optional[Collection[date]] = None,
    weekend_days: FrozenSet[int] = EGYPT_WEEKEND_DAYS,
) -> int:
    """
    Count unique Cairo business days paused within ``(start_date, end_date]``.

    Overlapping pauses are merged before counting so no day is subtracted more than once.
    Open pauses (``pause_end is None``) are clamped to ``end_date``.
    """
    if end_date <= start_date:
        return 0
    window_start = start_date + timedelta(days=1)
    clamped: List[Tuple[date, date]] = []
    for raw_start, raw_end in pause_intervals:
        if raw_start is None:
            continue
        effective_end = end_date if raw_end is None else raw_end
        if effective_end < raw_start:
            continue
        seg_start = max(raw_start, window_start)
        seg_end = min(effective_end, end_date)
        if seg_start <= seg_end:
            clamped.append((seg_start, seg_end))

    if not clamped:
        return 0

    holiday_set = set(holidays) if holidays else set()
    total = 0
    for seg_start, seg_end in merge_date_intervals(clamped):
        cursor = seg_start
        while cursor <= seg_end:
            if cursor.weekday() not in weekend_days and cursor not in holiday_set:
                total += 1
            cursor += timedelta(days=1)
    return total
