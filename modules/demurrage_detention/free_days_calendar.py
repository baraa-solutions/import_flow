"""
Shared D18 Free Days Calendar & Authoritative Contract/Tariff Resolution Helper.

Reuses ``cairo_bank_holidays`` (PR-3B) via ``modules.common.cairo_business_calendar`` —
zero fabricated holiday dates, zero fabricated defaults for missing contract/tariff terms.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Collection, Dict, List, Optional, Set, Tuple

from sqlalchemy.orm import Session

from modules.common.cairo_business_calendar import EGYPT_WEEKEND_DAYS, load_active_bank_holidays
from modules.common.system_messages import msg, render_en

FREE_DAYS_START_TRIGGERS = ("DISCHARGE_DATE", "DAY_AFTER_DISCHARGE", "GATE_IN", "ATA")
HOLIDAY_RULES = ("CALENDAR_DAYS", "EXCLUDE_WEEKENDS", "EXCLUDE_HOLIDAYS", "EXCLUDE_BOTH")
FREE_DAYS_SOURCE_TYPES = ("CONTRACT", "TARIFF")

STATUS_CALCULATED = "CALCULATED"
STATUS_UNDETERMINED = "UNDETERMINED"
UNDETERMINED_LABEL_AR = "غير محدد"
UNDETERMINED_LABEL_EN = "Undetermined"
HOLIDAYS_EMPTY_WARNING_CODE = "HOLIDAYS_CALENDAR_EMPTY_FOR_YEAR"


def load_holidays_for_range(
    db: Optional[Session],
    start_date: date,
    end_date: date,
) -> Tuple[Set[date], List[int]]:
    """
    Load active dates from ``cairo_bank_holidays`` and report spanned years with zero rows.
    """
    lo = min(start_date.year, end_date.year)
    hi = max(start_date.year, end_date.year)
    spanned_years = list(range(lo, hi + 1))
    if db is None:
        return set(), spanned_years

    all_holidays = set(load_active_bank_holidays(db))
    years_with_rows = {d.year for d in all_holidays}
    empty_years = [yr for yr in spanned_years if yr not in years_with_rows]
    return all_holidays, empty_years


def count_chargeable_days(
    start_date: date,
    end_date: date,
    free_days: Optional[int],
    *,
    start_trigger: Optional[str],
    include_last_day: Optional[bool],
    holiday_rule: Optional[str],
    holidays: Optional[Collection[date]] = None,
    empty_holiday_years: Optional[List[int]] = None,
    year_has_no_holidays_check: bool = True,
) -> Dict[str, Any]:
    """
    Count elapsed and chargeable days strictly according to contract/tariff semantics.

    Never fabricates missing terms: if any of ``free_days``, ``start_trigger``,
    ``include_last_day``, or ``holiday_rule`` is missing/invalid, returns
    ``status="UNDETERMINED"`` with ``missing_terms`` populated.
    """
    missing_terms: List[str] = []
    if free_days is None:
        missing_terms.append("free_days")
    norm_trigger = str(start_trigger).strip().upper() if start_trigger is not None else None
    if not norm_trigger or norm_trigger not in FREE_DAYS_START_TRIGGERS:
        missing_terms.append("free_days_start_trigger")
    if include_last_day is None:
        missing_terms.append("include_last_day")
    norm_rule = str(holiday_rule).strip().upper() if holiday_rule is not None else None
    if not norm_rule or norm_rule not in HOLIDAY_RULES:
        missing_terms.append("holiday_rule")

    if missing_terms:
        return {
            "status": STATUS_UNDETERMINED,
            "status_label_ar": UNDETERMINED_LABEL_AR,
            "status_label_en": UNDETERMINED_LABEL_EN,
            "missing_terms": missing_terms,
            "chargeable_days": None,
            "total_elapsed_days": None,
            "free_days_used": None,
            "effective_start_date": None,
            "end_date": end_date.isoformat(),
            "warnings": [],
        }

    effective_start = (
        start_date + timedelta(days=1)
        if norm_trigger == "DAY_AFTER_DISCHARGE"
        else start_date
    )
    effective_end = end_date if include_last_day else (end_date - timedelta(days=1))

    holiday_set: Set[date] = set(holidays) if holidays else set()
    warnings: List[Dict[str, Any]] = []

    if year_has_no_holidays_check and norm_rule in ("EXCLUDE_HOLIDAYS", "EXCLUDE_BOTH"):
        lo_yr = min(effective_start.year, end_date.year)
        hi_yr = max(effective_start.year, end_date.year)
        if empty_holiday_years is not None:
            missing_years = [yr for yr in empty_holiday_years if lo_yr <= yr <= hi_yr]
        else:
            years_present = {d.year for d in holiday_set}
            missing_years = [yr for yr in range(lo_yr, hi_yr + 1) if yr not in years_present]
        for yr in missing_years:
            wm = msg(HOLIDAYS_EMPTY_WARNING_CODE, year=str(yr))
            warnings.append(
                {
                    "code": HOLIDAYS_EMPTY_WARNING_CODE,
                    "year": yr,
                    "message": render_en(wm.code, wm.params, "note"),
                }
            )

    elapsed = 0
    if effective_end >= effective_start:
        cursor = effective_start
        while cursor <= effective_end:
            is_weekend = cursor.weekday() in EGYPT_WEEKEND_DAYS
            is_holiday = cursor in holiday_set
            if norm_rule == "CALENDAR_DAYS":
                elapsed += 1
            elif norm_rule == "EXCLUDE_WEEKENDS":
                if not is_weekend:
                    elapsed += 1
            elif norm_rule == "EXCLUDE_HOLIDAYS":
                if not is_holiday:
                    elapsed += 1
            elif norm_rule == "EXCLUDE_BOTH":
                if not is_weekend and not is_holiday:
                    elapsed += 1
            cursor += timedelta(days=1)

    allowed = max(0, int(free_days))
    chargeable = max(0, elapsed - allowed)
    free_used = min(elapsed, allowed)

    return {
        "status": STATUS_CALCULATED,
        "status_label_ar": None,
        "status_label_en": None,
        "missing_terms": [],
        "chargeable_days": chargeable,
        "total_elapsed_days": elapsed,
        "free_days_used": free_used,
        "effective_start_date": effective_start.isoformat(),
        "end_date": end_date.isoformat(),
        "start_trigger": norm_trigger,
        "include_last_day": bool(include_last_day),
        "holiday_rule": norm_rule,
        "warnings": warnings,
    }


def resolve_authoritative_free_days(
    db: Session,
    *,
    import_file_id: Optional[int] = None,
    carrier_id: Optional[int] = None,
    carrier_name: Optional[str] = None,
    terminal_id: Optional[int] = None,
    port_name: Optional[str] = None,
    container_type: Optional[str] = None,
    target_date: Optional[date] = None,
) -> Dict[str, Any]:
    """
    Resolve authoritative free-days terms using D18 lookup order:
      1. Active ShipmentBooking agreement (free_demurrage_days / booking_confirmation_no)
      2. Effective CarrierDemurrageRate / TerminalStorageRate
      3. Matching DemurragePolicy

    Missing counting semantics stay None and are reported in ``missing_terms`` ("غير محدد").
    """
    from . import repository
    from modules.freight_booking.model import ShipmentBooking

    ref_date = target_date or date.today()
    c_type = container_type.strip() if (container_type and container_type.strip()) else None

    booking = None
    if import_file_id is not None:
        booking = (
            db.query(ShipmentBooking)
            .filter(
                ShipmentBooking.import_file_id == import_file_id,
                ShipmentBooking.is_active == True,
            )
            .order_by(ShipmentBooking.booking_id.desc())
            .first()
        )

    carrier_rate = None
    if c_type is not None:
        if carrier_id:
            carrier_rate = repository.get_effective_demurrage_rate(db, carrier_id, c_type, ref_date)
        elif carrier_name:
            carrier = repository.find_carrier_by_name(db, carrier_name)
            if carrier:
                carrier_rate = repository.get_effective_demurrage_rate(db, carrier.carrier_id, c_type, ref_date)

    terminal_rate = None
    if c_type is not None:
        if terminal_id:
            terminal_rate = repository.get_effective_storage_rate(db, terminal_id, c_type, ref_date)
        elif port_name:
            terminal = repository.find_terminal_for_port(db, port_name)
            if terminal:
                terminal_rate = repository.get_effective_storage_rate(db, terminal.terminal_id, c_type, ref_date)

    policy = None
    if carrier_name and c_type is not None:
        policy = repository.get_policy_for_carrier_container(db, carrier_name, c_type)

    source_record = carrier_rate or terminal_rate or policy
    free_days: Optional[int] = None
    source_type: Optional[str] = None
    contract_reference: Optional[str] = None

    if booking is not None and booking.free_demurrage_days is not None:
        free_days = int(booking.free_demurrage_days)
        source_type = "CONTRACT"
        contract_reference = (
            booking.booking_confirmation_no
            or (source_record.contract_reference if source_record is not None else None)
        )
    elif carrier_rate is not None:
        free_days = int(carrier_rate.demurrage_free_days_standard)
        source_type = carrier_rate.source_type or "TARIFF"
        contract_reference = carrier_rate.contract_reference
    elif terminal_rate is not None:
        free_days = int(terminal_rate.free_days)
        source_type = terminal_rate.source_type or "TARIFF"
        contract_reference = terminal_rate.contract_reference
    elif policy is not None:
        free_days = int(policy.demurrage_free_days)
        source_type = policy.source_type or "TARIFF"
        contract_reference = policy.contract_reference

    start_trigger = source_record.free_days_start_trigger if source_record is not None else None
    include_last_day = source_record.include_last_day if source_record is not None else None
    holiday_rule = source_record.holiday_rule if source_record is not None else None

    missing_terms: List[str] = []
    if free_days is None:
        missing_terms.append("free_days")
    if start_trigger is None:
        missing_terms.append("free_days_start_trigger")
    if include_last_day is None:
        missing_terms.append("include_last_day")
    if holiday_rule is None:
        missing_terms.append("holiday_rule")

    status = STATUS_UNDETERMINED if missing_terms else STATUS_CALCULATED
    return {
        "status": status,
        "status_label_ar": UNDETERMINED_LABEL_AR if missing_terms else None,
        "status_label_en": UNDETERMINED_LABEL_EN if missing_terms else None,
        "free_days": free_days,
        "free_days_start_trigger": start_trigger,
        "include_last_day": include_last_day,
        "holiday_rule": holiday_rule,
        "source_type": source_type or STATUS_UNDETERMINED,
        "contract_reference": contract_reference,
        "missing_terms": missing_terms,
    }
