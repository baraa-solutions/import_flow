from datetime import date, datetime, timezone
from typing import List, Optional, Tuple, Dict, Any, Union
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from fastapi import HTTPException, status

from modules.common.decimal_money import MONEY_QUANTUM, ZERO, q_money, to_decimal
from modules.common.record_version import (
    bump_version_only,
    check_version_conflict,
    verify_and_bump_version_or_409,
)
from .model import PortTerminalRate, PortStorageAccrual
from .schemas import (
    PortStorageBreakdown,
    TierDetail,
    PortTerminalRateCreate,
    PortTerminalRateUpdate,
    PortStorageAccrualCreate,
    PortStorageAccrualUpdate,
    PortStorageAccrualStatusUpdate,
    PortStorageSummaryResponse,
)
from .repository import PortStorageRepository
from .validators import (
    TERMINAL_NAMES,
    normalize_terminal_code,
    normalize_container_size,
    parse_date,
    validate_storage_dates,
    validate_accrual_status,
    validate_unique_terminal_rate,
    duplicate_terminal_rate_error,
)


DEFAULT_TERMINAL_RATES: Dict[str, Dict[str, Dict[str, Any]]] = {
    "ACCHCO": {
        "20ft": {
            "tier1_rate": 120.0,
            "tier2_rate": 240.0,
            "penal_rate": 480.0,
            "reefer_plugging": 500.0,
            "xray_fee": 350.0,
            "scale_fee": 150.0,
        },
        "40ft": {
            "tier1_rate": 240.0,
            "tier2_rate": 480.0,
            "penal_rate": 960.0,
            "reefer_plugging": 800.0,
            "xray_fee": 500.0,
            "scale_fee": 200.0,
        },
    },
    "DP_WORLD_SOKHNA": {
        "20ft": {
            "tier1_rate": 150.0,
            "tier2_rate": 300.0,
            "penal_rate": 600.0,
            "reefer_plugging": 600.0,
            "xray_fee": 400.0,
            "scale_fee": 200.0,
        },
        "40ft": {
            "tier1_rate": 300.0,
            "tier2_rate": 600.0,
            "penal_rate": 1200.0,
            "reefer_plugging": 900.0,
            "xray_fee": 600.0,
            "scale_fee": 250.0,
        },
    },
    "DCHC": {
        "20ft": {
            "tier1_rate": 110.0,
            "tier2_rate": 220.0,
            "penal_rate": 450.0,
            "reefer_plugging": 450.0,
            "xray_fee": 350.0,
            "scale_fee": 150.0,
        },
        "40ft": {
            "tier1_rate": 220.0,
            "tier2_rate": 440.0,
            "penal_rate": 900.0,
            "reefer_plugging": 750.0,
            "xray_fee": 500.0,
            "scale_fee": 200.0,
        },
    },
    "SCCT": {
        "20ft": {
            "tier1_rate": 140.0,
            "tier2_rate": 280.0,
            "penal_rate": 550.0,
            "reefer_plugging": 550.0,
            "xray_fee": 400.0,
            "scale_fee": 180.0,
        },
        "40ft": {
            "tier1_rate": 280.0,
            "tier2_rate": 560.0,
            "penal_rate": 1100.0,
            "reefer_plugging": 850.0,
            "xray_fee": 550.0,
            "scale_fee": 220.0,
        },
    },
}


def calculate_terminal_storage(
    terminal_code: str,
    container_size: str,
    is_reefer: bool,
    gate_in: Union[date, datetime, str],
    current_or_gate_out: Union[date, datetime, str],
    db: Optional[Session] = None,
    include_xray: bool = True,
    include_scale: bool = True,
    start_trigger: Optional[str] = None,
    include_last_day: Optional[bool] = None,
    holiday_rule: Optional[str] = None,
) -> PortStorageBreakdown:
    """
    Core Terminal Storage & Accrual Calculation Engine
    Computes storage charges across statutory tiers per Egyptian Port Tariffs:
      - Days 1-3: Free days (0 EGP)
      - Days 4-8: Tier 1 (5 days max)
      - Days 9-15: Tier 2 (7 days max)
      - Days 16+: Penal Tier
    Also adds reefer daily electricity/plugging fees, and fixed terminal inspection/scale fees.
    When D18 contract/tariff semantics are configured, delegates day-counting to
    ``modules.demurrage_detention.free_days_calendar.count_chargeable_days``.
    """
    norm_terminal = normalize_terminal_code(terminal_code)
    norm_size = normalize_container_size(container_size)
    
    start_date = parse_date(gate_in)
    end_date = parse_date(current_or_gate_out)
    if not start_date or not end_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Valid gate_in_date and current_or_gate_out_date are required.",
        )
    validate_storage_dates(start_date, end_date)

    # Lookup rate card from DB if session provided, else use defaults
    rate_card: Optional[PortTerminalRate] = None
    if db is not None:
        rate_card = PortStorageRepository.find_terminal_rate(
            db=db,
            terminal_code=norm_terminal,
            container_size=norm_size,
            is_reefer=is_reefer,
            effective_date=end_date,
        )

    # Extract rates
    free_days_allowed = rate_card.free_days if rate_card else 3

    # D18: Delegate day-counting to shared free_days_calendar helper when semantics are provided
    # or present on a matching TerminalStorageRate row; preserve legacy inclusive counting otherwise.
    eff_trigger = start_trigger
    eff_include_last = include_last_day
    eff_holiday_rule = holiday_rule
    if db is not None and (eff_trigger is None or eff_include_last is None or eff_holiday_rule is None):
        from modules.demurrage_detention import repository as dd_repo

        dd_terminal = dd_repo.get_terminal_by_code(db, norm_terminal) or dd_repo.find_terminal_for_port(db, norm_terminal)
        if dd_terminal is not None:
            dd_rate = dd_repo.get_effective_storage_rate(db, dd_terminal.terminal_id, norm_size, end_date)
            if dd_rate is not None:
                eff_trigger = eff_trigger if eff_trigger is not None else dd_rate.free_days_start_trigger
                eff_include_last = eff_include_last if eff_include_last is not None else dd_rate.include_last_day
                eff_holiday_rule = eff_holiday_rule if eff_holiday_rule is not None else dd_rate.holiday_rule

    any_semantic_configured = any(
        val is not None for val in (eff_trigger, eff_include_last, eff_holiday_rule)
    )
    if any_semantic_configured:
        from modules.demurrage_detention.free_days_calendar import (
            count_chargeable_days,
            load_holidays_for_range,
        )

        holidays, empty_years = load_holidays_for_range(db, start_date, end_date)
        counted = count_chargeable_days(
            start_date,
            end_date,
            free_days_allowed,
            start_trigger=eff_trigger,
            include_last_day=eff_include_last,
            holiday_rule=eff_holiday_rule,
            holidays=holidays,
            empty_holiday_years=empty_years,
        )
        if counted["status"] != "CALCULATED" or counted["total_elapsed_days"] is None:
            missing = ", ".join(counted.get("missing_terms") or ["unknown"])
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail={
                    "code": "FREE_DAYS_TERMS_UNDETERMINED",
                    "message": f"Free days terms are undetermined; missing: {missing}.",
                    "missing_terms": counted.get("missing_terms") or [],
                },
            )
        total_days = max(0, int(counted["total_elapsed_days"]))
    else:
        # In Egyptian port storage, legacy elapsed days are counted inclusively: arrival day is Day 1
        total_days = (end_date - start_date).days + 1
        if total_days < 1:
            total_days = 1

    if rate_card:
        tier1_rate = rate_card.tier1_rate_per_day
        tier2_rate = rate_card.tier2_rate_per_day
        penal_rate = rate_card.penal_rate_per_day
        reefer_plug_fee = rate_card.reefer_plugging_daily_fee
        xray_fee = rate_card.xray_scan_fee
        scale_fee = rate_card.scale_fee
    else:
        fallback = DEFAULT_TERMINAL_RATES.get(norm_terminal, DEFAULT_TERMINAL_RATES["ACCHCO"])
        size_rates = fallback.get(norm_size, fallback["20ft"])
        tier1_rate = size_rates["tier1_rate"]
        tier2_rate = size_rates["tier2_rate"]
        penal_rate = size_rates["penal_rate"]
        reefer_plug_fee = size_rates["reefer_plugging"] if is_reefer else 0.0
        xray_fee = size_rates["xray_fee"]
        scale_fee = size_rates["scale_fee"]

    # Calculate Tier Distribution:
    # Days 1 to 3: Free
    # Days 4 to 8: Tier 1 (up to 5 days)
    # Days 9 to 15: Tier 2 (up to 7 days)
    # Days 16+: Penal Tier
    chargeable_days = max(0, total_days - free_days_allowed)
    tier1_days = min(max(0, total_days - 3), 5)
    tier2_days = min(max(0, total_days - 8), 7)
    penal_days = max(0, total_days - 15)

    t1_rate_d = to_decimal(tier1_rate)
    t2_rate_d = to_decimal(tier2_rate)
    penal_rate_d = to_decimal(penal_rate)
    reefer_fee_d = to_decimal(reefer_plug_fee)
    xray_fee_d = to_decimal(xray_fee)
    scale_fee_d = to_decimal(scale_fee)

    tier1_amount_d = q_money(to_decimal(tier1_days) * t1_rate_d, MONEY_QUANTUM)
    tier2_amount_d = q_money(to_decimal(tier2_days) * t2_rate_d, MONEY_QUANTUM)
    penal_amount_d = q_money(to_decimal(penal_days) * penal_rate_d, MONEY_QUANTUM)
    storage_charges_d = q_money(tier1_amount_d + tier2_amount_d + penal_amount_d, MONEY_QUANTUM)

    reefer_plugging_charges_d = q_money(to_decimal(total_days) * reefer_fee_d, MONEY_QUANTUM) if is_reefer else ZERO
    xray_charge_d = q_money(xray_fee_d, MONEY_QUANTUM) if include_xray else ZERO
    scale_charge_d = q_money(scale_fee_d, MONEY_QUANTUM) if include_scale else ZERO
    total_port_storage_d = q_money(
        storage_charges_d + reefer_plugging_charges_d + xray_charge_d + scale_charge_d,
        MONEY_QUANTUM,
    )

    tier1_amount = float(tier1_amount_d)
    tier2_amount = float(tier2_amount_d)
    penal_amount = float(penal_amount_d)
    storage_charges = float(storage_charges_d)
    reefer_plugging_charges = float(reefer_plugging_charges_d)
    xray_charge = float(xray_charge_d)
    scale_charge = float(scale_charge_d)
    total_port_storage = float(total_port_storage_d)
    tier1_rate = float(t1_rate_d)
    tier2_rate = float(t2_rate_d)
    penal_rate = float(penal_rate_d)

    tier_details = [
        TierDetail(tier_name="Free Days (1-3)", days=min(total_days, free_days_allowed), rate_per_day=0.0, total_amount=0.0),
        TierDetail(tier_name="Tier 1 (Days 4-8)", days=tier1_days, rate_per_day=tier1_rate, total_amount=tier1_amount),
        TierDetail(tier_name="Tier 2 (Days 9-15)", days=tier2_days, rate_per_day=tier2_rate, total_amount=tier2_amount),
        TierDetail(tier_name="Penal Tier (Days 16+)", days=penal_days, rate_per_day=penal_rate, total_amount=penal_amount),
    ]

    return PortStorageBreakdown(
        terminal_code=norm_terminal,
        terminal_name=TERMINAL_NAMES.get(norm_terminal, norm_terminal),
        container_size=norm_size,
        is_reefer=is_reefer,
        gate_in_date=start_date,
        end_date=end_date,
        total_days=total_days,
        free_days_allowed=free_days_allowed,
        chargeable_days=chargeable_days,
        tier1_days=tier1_days,
        tier1_rate=tier1_rate,
        tier1_amount=tier1_amount,
        tier2_days=tier2_days,
        tier2_rate=tier2_rate,
        tier2_amount=tier2_amount,
        penal_days=penal_days,
        penal_rate=penal_rate,
        penal_amount=penal_amount,
        storage_charges_egp=storage_charges,
        reefer_plugging_charges_egp=reefer_plugging_charges,
        xray_scan_fee_egp=xray_charge,
        scale_fee_egp=scale_charge,
        total_port_storage_egp=total_port_storage,
        currency="EGP",
        tier_details=tier_details,
    )


# --- Rate Management Services ---

def create_terminal_rate_service(db: Session, payload: PortTerminalRateCreate, user: str = "System") -> PortTerminalRate:
    norm_terminal = normalize_terminal_code(payload.terminal_code)
    norm_size = normalize_container_size(payload.container_size)
    
    rate_obj = PortTerminalRate(
        terminal_code=norm_terminal,
        terminal_name=payload.terminal_name or TERMINAL_NAMES.get(norm_terminal, norm_terminal),
        container_size=norm_size,
        is_reefer=payload.is_reefer,
        free_days=payload.free_days,
        tier1_rate_per_day=payload.tier1_rate_per_day,
        tier2_rate_per_day=payload.tier2_rate_per_day,
        penal_rate_per_day=payload.penal_rate_per_day,
        reefer_plugging_daily_fee=payload.reefer_plugging_daily_fee,
        xray_scan_fee=payload.xray_scan_fee,
        scale_fee=payload.scale_fee,
        currency=payload.currency or "EGP",
        effective_date=payload.effective_date or date.today(),
        notes=payload.notes,
        is_active=payload.is_active,
        created_by=user,
        updated_by=user,
    )
    rate_key = (norm_terminal, norm_size, rate_obj.is_reefer, rate_obj.effective_date)
    validate_unique_terminal_rate(PortStorageRepository.find_rate_by_unique_key(db, *rate_key), *rate_key)
    try:
        return PortStorageRepository.create_terminal_rate(db, rate_obj)
    except IntegrityError:
        # a concurrent create took the same key between the check and the commit
        db.rollback()
        raise duplicate_terminal_rate_error(*rate_key)


def list_terminal_rates_service(
    db: Session,
    terminal_code: Optional[str] = None,
    container_size: Optional[str] = None,
    is_reefer: Optional[bool] = None,
    is_active: bool = True,
    skip: int = 0,
    limit: int = 100,
) -> Tuple[List[PortTerminalRate], int]:
    if terminal_code:
        terminal_code = normalize_terminal_code(terminal_code)
    if container_size:
        container_size = normalize_container_size(container_size)
    return PortStorageRepository.list_terminal_rates(
        db, terminal_code=terminal_code, container_size=container_size, is_reefer=is_reefer, is_active=is_active, skip=skip, limit=limit
    )


def get_terminal_rate_by_id_service(db: Session, rate_id: int) -> PortTerminalRate:
    rate = PortStorageRepository.get_terminal_rate(db, rate_id)
    if not rate:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Terminal rate not found.")
    return rate


def update_terminal_rate_service(db: Session, rate_id: int, payload: PortTerminalRateUpdate, user: str = "System") -> PortTerminalRate:
    current = PortStorageRepository.find_rate_by_id_any_status(db, rate_id)
    if not current:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Terminal rate not found.")
    check_version_conflict(current, expected_version=payload.version, table_name="port_terminal_rates")
    updates = payload.model_dump(exclude_unset=True)
    updates.pop("version", None)
    updates["updated_by"] = user
    new_effective_date = updates.get("effective_date")
    rate_key = None
    if new_effective_date is not None:
        rate_key = (current.terminal_code, current.container_size, current.is_reefer, new_effective_date)
        validate_unique_terminal_rate(
            PortStorageRepository.find_rate_by_unique_key(db, *rate_key, exclude_rate_id=rate_id), *rate_key
        )
    verify_and_bump_version_or_409(
        current, expected_version=payload.version, table_name="port_terminal_rates", db=db
    )
    try:
        rate = PortStorageRepository.update_terminal_rate(db, rate_id, updates)
    except IntegrityError:
        db.rollback()
        if rate_key is None:
            raise
        raise duplicate_terminal_rate_error(*rate_key)
    if not rate:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Terminal rate not found.")
    return rate


def delete_terminal_rate_service(
    db: Session, rate_id: int, user: str = "System", expected_version: Optional[int] = None
) -> bool:
    current = PortStorageRepository.find_rate_by_id_any_status(db, rate_id)
    if not current:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Terminal rate not found.")
    verify_and_bump_version_or_409(
        current, expected_version=expected_version, table_name="port_terminal_rates", db=db
    )
    success = PortStorageRepository.delete_terminal_rate(db, rate_id, user)
    if not success:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Terminal rate not found.")
    return True


# --- Accrual Services ---

def create_storage_accrual_service(db: Session, payload: PortStorageAccrualCreate, user: str = "System") -> PortStorageAccrual:
    norm_terminal = normalize_terminal_code(payload.terminal_code)
    norm_size = normalize_container_size(payload.container_size_type)
    
    # Calculate end date: gate_out if present, else customs_release if present, else today
    end_date = payload.gate_out_date or payload.customs_release_date or date.today()
    
    # If auto-calculate requested, run the calculation engine
    if payload.auto_calculate:
        calc = calculate_terminal_storage(
            terminal_code=norm_terminal,
            container_size=norm_size,
            is_reefer=payload.is_reefer,
            gate_in=payload.gate_in_date,
            current_or_gate_out=end_date,
            db=db,
        )
        free_days = calc.free_days_allowed
        chargeable_days = calc.chargeable_days
        storage_charges = calc.storage_charges_egp
        reefer_charges = calc.reefer_plugging_charges_egp
        xray_fee = calc.xray_scan_fee_egp
        scale_fee = calc.scale_fee_egp
        total_egp = calc.total_port_storage_egp
    else:
        free_days = payload.free_days_allowed if payload.free_days_allowed is not None else 3
        chargeable_days = payload.chargeable_days or 0
        storage_charges = q_money(to_decimal(payload.storage_charges_egp), MONEY_QUANTUM)
        reefer_charges = q_money(to_decimal(payload.reefer_plugging_charges_egp), MONEY_QUANTUM)
        xray_fee = q_money(to_decimal(payload.xray_scan_fee_egp), MONEY_QUANTUM)
        scale_fee = q_money(to_decimal(payload.scale_fee_egp), MONEY_QUANTUM)
        total_egp = (
            q_money(to_decimal(payload.total_port_storage_egp), MONEY_QUANTUM)
            if payload.total_port_storage_egp is not None and to_decimal(payload.total_port_storage_egp) != ZERO
            else q_money(storage_charges + reefer_charges + xray_fee + scale_fee, MONEY_QUANTUM)
        )

    accrual_status = validate_accrual_status(payload.status or "ESTIMATED")

    accrual_obj = PortStorageAccrual(
        import_file_id=payload.import_file_id,
        terminal_code=norm_terminal,
        container_number=payload.container_number.strip().upper(),
        container_size_type=norm_size,
        is_reefer=payload.is_reefer,
        gate_in_date=payload.gate_in_date,
        customs_release_date=payload.customs_release_date,
        gate_out_date=payload.gate_out_date,
        free_days_allowed=free_days,
        chargeable_days=chargeable_days,
        storage_charges_egp=storage_charges,
        reefer_plugging_charges_egp=reefer_charges,
        xray_scan_fee_egp=xray_fee,
        scale_fee_egp=scale_fee,
        total_port_storage_egp=total_egp,
        status=accrual_status,
        notes=payload.notes,
        created_by=user,
        updated_by=user,
    )
    created = PortStorageRepository.create_storage_accrual(db, accrual_obj)
    # D18: Back-link any existing active DemurrageTracking matching (import_file_id, container_number)
    if created.import_file_id and created.container_number:
        from modules.demurrage_detention.model import DemurrageTracking

        target_cno = created.container_number.strip().upper()
        active_trackings = (
            db.query(DemurrageTracking)
            .filter(
                DemurrageTracking.import_file_id == created.import_file_id,
                DemurrageTracking.is_active == True,
                DemurrageTracking.port_storage_accrual_id.is_(None),
            )
            .all()
        )
        changed = False
        for trk in active_trackings:
            for item in (trk.containers or []):
                if isinstance(item, dict) and (item.get("container_no") or "").strip().upper() == target_cno:
                    bump_version_only(trk, table_name="demurrage_trackings", db=db)
                    trk.port_storage_accrual_id = created.accrual_id
                    changed = True
                    break
        if changed:
            db.commit()
            db.refresh(created)
    return created


def list_storage_accruals_service(
    db: Session,
    import_file_id: Optional[int] = None,
    terminal_code: Optional[str] = None,
    container_number: Optional[str] = None,
    status: Optional[str] = None,
    is_active: bool = True,
    skip: int = 0,
    limit: int = 100,
) -> Tuple[List[PortStorageAccrual], int]:
    if terminal_code:
        terminal_code = normalize_terminal_code(terminal_code)
    if status:
        status = validate_accrual_status(status)
    return PortStorageRepository.list_storage_accruals(
        db,
        import_file_id=import_file_id,
        terminal_code=terminal_code,
        container_number=container_number,
        status=status,
        is_active=is_active,
        skip=skip,
        limit=limit,
    )


def get_storage_accrual_by_id_service(db: Session, accrual_id: int) -> PortStorageAccrual:
    accrual = PortStorageRepository.get_storage_accrual(db, accrual_id)
    if not accrual:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Storage accrual record not found.")
    return accrual


def update_storage_accrual_service(
    db: Session,
    accrual_id: int,
    payload: PortStorageAccrualUpdate,
    user: str = "System",
) -> PortStorageAccrual:
    current = db.query(PortStorageAccrual).filter(PortStorageAccrual.accrual_id == accrual_id).first()
    if not current:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Storage accrual record not found.")
    check_version_conflict(current, expected_version=payload.version, table_name="port_storage_accruals")
    updates = payload.model_dump(exclude_unset=True)
    updates.pop("version", None)
    if "status" in updates and updates["status"]:
        updates["status"] = validate_accrual_status(updates["status"])
    if "terminal_code" in updates and updates["terminal_code"]:
        updates["terminal_code"] = normalize_terminal_code(updates["terminal_code"])
    if "container_size_type" in updates and updates["container_size_type"]:
        updates["container_size_type"] = normalize_container_size(updates["container_size_type"])
        
    verify_and_bump_version_or_409(
        current, expected_version=payload.version, table_name="port_storage_accruals", db=db
    )
    updates["updated_by"] = user
    accrual = PortStorageRepository.update_storage_accrual(db, accrual_id, updates)
    if not accrual:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Storage accrual record not found.")
    return accrual


def update_storage_accrual_status_service(
    db: Session,
    accrual_id: int,
    payload: PortStorageAccrualStatusUpdate,
    user: str = "System",
) -> PortStorageAccrual:
    current = db.query(PortStorageAccrual).filter(PortStorageAccrual.accrual_id == accrual_id).first()
    if not current:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Storage accrual record not found.")
    check_version_conflict(current, expected_version=payload.version, table_name="port_storage_accruals")
    validated_status = validate_accrual_status(payload.status)
    verify_and_bump_version_or_409(
        current, expected_version=payload.version, table_name="port_storage_accruals", db=db
    )
    updates = {
        "status": validated_status,
        "invoice_number": payload.invoice_number,
        "invoice_date": payload.invoice_date,
        "paid_amount_egp": payload.paid_amount_egp,
        "payment_reference": payload.payment_reference,
        "notes": payload.notes,
        "updated_by": user,
    }
    accrual = PortStorageRepository.update_storage_accrual(db, accrual_id, updates)
    if not accrual:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Storage accrual record not found.")
    return accrual


def delete_storage_accrual_service(
    db: Session, accrual_id: int, user: str = "System", expected_version: Optional[int] = None
) -> bool:
    current = db.query(PortStorageAccrual).filter(PortStorageAccrual.accrual_id == accrual_id).first()
    if not current:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Storage accrual record not found.")
    verify_and_bump_version_or_409(
        current, expected_version=expected_version, table_name="port_storage_accruals", db=db
    )
    success = PortStorageRepository.delete_storage_accrual(db, accrual_id, user)
    if not success:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Storage accrual record not found.")
    return True


def get_port_storage_summary_service(db: Session, import_file_id: Optional[int] = None) -> PortStorageSummaryResponse:
    summary = PortStorageRepository.get_summary(db, import_file_id)
    return PortStorageSummaryResponse(**summary)
