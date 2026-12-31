import hashlib
import json

from datetime import date, datetime, timedelta, timezone
from typing import List, Optional, Tuple, Dict, Any, Union
from sqlalchemy.orm import Session
from fastapi import HTTPException, status

from modules.audit_logs.model import AuditLog
from modules.common.record_version import bump_version_only, verify_and_bump_version_or_409
from modules.common.safe_paths import resolve_inside
from utils.db_safety import app_base_dir
from .model import CustomsAbandonmentRadar
from .schemas import (
    CustomsAbandonmentRadarCreate,
    CustomsAbandonmentRadarUpdate,
    ExtensionRequestCreate,
    ExtensionGrantCreate,
    ExtensionLetterDraftResponse,
    CustomsAbandonmentSummaryResponse,
    RecalculateResponse,
)
from .repository import CustomsAbandonmentRepository
from .validators import (
    NEEDS_REVIEW,
    OPEN_STATUSES,
    TRANSFERRED,
    review_status,
    normalize_port_type,
    validate_risk_level,
    validate_abandonment_status,
    parse_date,
)
from modules.import_files.model import ImportFile


def evaluate_abandonment_risk(
    port_type: str,
    arrival_date: Union[date, datetime, str],
    current_date: Optional[Union[date, datetime, str]] = None,
    extension_granted_until: Optional[Union[date, datetime, str]] = None,
) -> Tuple[int, int, int, str]:
    """
    Estimates internal review dates using the existing port-based defaults:
      - Seaports: 60 days
      - Dry ports & Airports: 30 days
    Returns:
      (max_legal_days, days_in_port, days_remaining, risk_level)
    """
    norm_type = normalize_port_type(port_type)
    arr_date = parse_date(arrival_date)
    curr_date = parse_date(current_date) or date.today()
    ext_date = parse_date(extension_granted_until)

    if not arr_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Valid arrival_date is required.",
        )

    # Operational estimates only, pending review of the applicable storage regime.
    base_max = 60 if norm_type == "SEAPORT" else 30
    
    # If official extension granted past the base limit
    if ext_date and ext_date > arr_date:
        extended_days = (ext_date - arr_date).days
        max_legal_days = max(base_max, extended_days)
    else:
        max_legal_days = base_max

    # Elapsed days in yard (cannot be negative)
    days_in_port = max(0, (curr_date - arr_date).days)
    days_remaining = max_legal_days - days_in_port

    # Risk Level mapping:
    # NORMAL (>15 days), WARNING_15_DAYS (8-15 days), CRITICAL_7_DAYS (1-7 days), UNDER_ABANDONMENT_INVENTORY (<=0 days)
    if days_remaining <= 0:
        risk_level = "UNDER_ABANDONMENT_INVENTORY"
    elif days_remaining <= 7:
        risk_level = "CRITICAL_7_DAYS"
    elif days_remaining <= 15:
        risk_level = "WARNING_15_DAYS"
    else:
        risk_level = "NORMAL"

    return max_legal_days, days_in_port, days_remaining, risk_level


def create_radar_service(
    db: Session,
    payload: CustomsAbandonmentRadarCreate,
    user: str = "System",
) -> CustomsAbandonmentRadar:
    norm_type = normalize_port_type(payload.port_type)
    max_days, days_in, days_rem, risk = evaluate_abandonment_risk(
        port_type=norm_type,
        arrival_date=payload.arrival_date,
    )

    radar_obj = CustomsAbandonmentRadar(
        import_file_id=payload.import_file_id,
        import_file_code=payload.import_file_code.strip().upper(),
        port_type=norm_type,
        port_name=payload.port_name or ("Alexandria Port" if norm_type == "SEAPORT" else "Cairo Cargo Terminal"),
        arrival_date=payload.arrival_date,
        max_legal_days=max_days,
        days_in_port=days_in,
        days_remaining=days_rem,
        risk_level=risk,
        abandonment_status=review_status(days_rem),
        importer_name=payload.importer_name,
        cargo_description=payload.cargo_description,
        customs_declaration_no=payload.customs_declaration_no,
        bl_number=payload.bl_number,
        acid_number=payload.acid_number,
        container_numbers=payload.container_numbers,
        notes=payload.notes,
        created_by=user,
        updated_by=user,
    )
    return CustomsAbandonmentRepository.create_radar(db, radar_obj)


def list_radars_service(
    db: Session,
    risk_level: Optional[str] = None,
    abandonment_status: Optional[str] = None,
    port_type: Optional[str] = None,
    search: Optional[str] = None,
    is_active: bool = True,
    skip: int = 0,
    limit: int = 100,
) -> Tuple[List[CustomsAbandonmentRadar], int]:
    if risk_level:
        risk_level = validate_risk_level(risk_level)
    if abandonment_status:
        abandonment_status = validate_abandonment_status(abandonment_status)
    if port_type:
        port_type = normalize_port_type(port_type)

    return CustomsAbandonmentRepository.list_radars(
        db,
        risk_level=risk_level,
        abandonment_status=abandonment_status,
        port_type=port_type,
        search=search,
        is_active=is_active,
        skip=skip,
        limit=limit,
    )


def get_radar_by_id_service(db: Session, radar_id: int) -> CustomsAbandonmentRadar:
    radar = CustomsAbandonmentRepository.get_radar(db, radar_id)
    if not radar:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customs abandonment radar record not found.")
    return radar


def update_radar_service(
    db: Session,
    radar_id: int,
    payload: CustomsAbandonmentRadarUpdate,
    user: str = "System",
) -> CustomsAbandonmentRadar:
    updates = payload.model_dump(exclude_unset=True)
    expected_version = updates.pop("version", None)
    if "port_type" in updates and updates["port_type"]:
        updates["port_type"] = normalize_port_type(updates["port_type"])
    if "risk_level" in updates and updates["risk_level"]:
        updates["risk_level"] = validate_risk_level(updates["risk_level"])
    current = get_radar_by_id_service(db, radar_id)
    if "abandonment_status" in updates:
        requested = validate_abandonment_status(updates.pop("abandonment_status") or "")
        if requested != current.abandonment_status:
            if requested == TRANSFERRED:
                raise HTTPException(409, "يتطلب النقل مستند نقل مؤرشفًا عبر إجراء تسجيل النقل.")
            if requested != "AUCTION_SCHEDULED" or current.abandonment_status != TRANSFERRED:
                raise HTTPException(409, "استخدم الإجراء المخصص لتغيير حالة الشحنة.")
            updates["abandonment_status"] = requested
    if "official_letter_issued" in updates:
        issued = updates.pop("official_letter_issued")
        if issued is not None and issued != current.official_letter_issued:
            raise HTTPException(409, "السند القانوني قيد المراجعة")

    verify_and_bump_version_or_409(current, expected_version=expected_version, db=db)
    updates["updated_by"] = user
    radar = CustomsAbandonmentRepository.update_radar(db, radar_id, updates)
    if not radar:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customs abandonment radar record not found.")
    return radar


def delete_radar_service(
    db: Session,
    radar_id: int,
    user: str = "System",
    expected_version: Optional[int] = None,
) -> bool:
    radar = CustomsAbandonmentRepository.get_radar(db, radar_id)
    if not radar:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customs abandonment radar record not found.")
    verify_and_bump_version_or_409(radar, expected_version=expected_version, db=db)
    success = CustomsAbandonmentRepository.delete_radar(db, radar_id, user)
    if not success:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customs abandonment radar record not found.")
    return True


def recalculate_open_files_service(db: Session, current_date: Optional[date] = None) -> RecalculateResponse:
    """
    Recalculates countdown metrics for all active radars and syncs from open import files.
    """
    calc_date = current_date or date.today()
    active_radars = CustomsAbandonmentRepository.get_all_active_radars(db)
    updated_count = 0

    critical_count = 0
    warning_count = 0
    inventory_count = 0
    normal_count = 0

    for radar in active_radars:
        max_days, days_in, days_rem, risk = evaluate_abandonment_risk(
            port_type=radar.port_type,
            arrival_date=radar.arrival_date,
            current_date=calc_date,
            extension_granted_until=radar.extension_granted_until,
        )
        bump_version_only(radar, db=db)
        radar.max_legal_days = max_days
        radar.days_in_port = days_in
        radar.days_remaining = days_rem
        radar.risk_level = risk
        
        radar.abandonment_status = review_status(days_rem, radar.abandonment_status)

        radar.updated_at = datetime.now(timezone.utc)
        updated_count += 1

        if risk == "CRITICAL_7_DAYS":
            critical_count += 1
        elif risk == "WARNING_15_DAYS":
            warning_count += 1
        elif risk == "UNDER_ABANDONMENT_INVENTORY":
            inventory_count += 1
        else:
            normal_count += 1

    # Optional: discover active import files that don't have a radar entry yet
    open_files = db.query(ImportFile).filter(
        ImportFile.is_active == True,
        ImportFile.status.in_(["Open", "In Progress"]),
        ImportFile.is_customs_released == False,
    ).all()

    # Resolved rows are not recalculated and must not be rediscovered as new reviews.
    existing_file_ids = CustomsAbandonmentRepository.tracked_file_ids(db)

    for f in open_files:
        if f.import_file_id not in existing_file_ids:
            # Determine arrival date: required_eta or file_opening_date or today - 5 days
            arr_date = f.required_eta or f.file_opening_date or (calc_date - timedelta(days=5))
            port_type = "AIRPORT" if "AIR" in (f.shipment_mode or "").upper() else "SEAPORT"
            max_days, days_in, days_rem, risk = evaluate_abandonment_risk(
                port_type=port_type,
                arrival_date=arr_date,
                current_date=calc_date,
            )
            new_radar = CustomsAbandonmentRadar(
                import_file_id=f.import_file_id,
                import_file_code=f.import_file_code,
                port_type=port_type,
                port_name=f.port_of_discharge or "Egyptian Port",
                arrival_date=arr_date,
                max_legal_days=max_days,
                days_in_port=days_in,
                days_remaining=days_rem,
                risk_level=risk,
                importer_name=f.company_name,
                cargo_description=f.product_category,
                bl_number=f.bl_number,
                acid_number=f.acid_number,
                abandonment_status=review_status(days_rem),
                created_by="RecalculateEngine",
                updated_by="RecalculateEngine",
            )
            db.add(new_radar)
            updated_count += 1
            if risk == "CRITICAL_7_DAYS":
                critical_count += 1
            elif risk == "WARNING_15_DAYS":
                warning_count += 1
            elif risk == "UNDER_ABANDONMENT_INVENTORY":
                inventory_count += 1
            else:
                normal_count += 1

    db.commit()

    return RecalculateResponse(
        total_evaluated=len(active_radars) + len(open_files),
        updated_records=updated_count,
        critical_count=critical_count,
        warning_count=warning_count,
        inventory_count=inventory_count,
        normal_count=normal_count,
        evaluated_at=datetime.now(timezone.utc),
    )


def _require_open(radar: CustomsAbandonmentRadar) -> None:
    if radar.abandonment_status not in OPEN_STATUSES:
        raise HTTPException(409, "لا يمكن تنفيذ الإجراء في حالة الشحنة الحالية.")


def record_warehouse_transfer(
    db: Session,
    radar_id: int,
    document_number: str,
    user: str,
    expected_version: Optional[int] = None,
) -> CustomsAbandonmentRadar:
    radar = get_radar_by_id_service(db, radar_id)
    _require_open(radar)
    evidence = CustomsAbandonmentRepository.transfer_evidence(db, radar, document_number.strip())
    if not evidence:
        raise HTTPException(409, "يلزم أرشيف إصدارات متاح ومستند نقل واحد برقم مطابق ومرفق سارٍ لنفس الشحنة.")
    document, version_id, file_path, file_size, expected_digest = evidence
    try:
        path = resolve_inside(app_base_dir() / "uploads" / "import_documents", file_path)
        if not path.is_file() or not file_size or file_size != path.stat().st_size:
            raise HTTPException(409, "تعذر التحقق من حجم مرفق مستند النقل.")
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
    except (OSError, ValueError) as exc:
        raise HTTPException(409, "تعذر قراءة مرفق مستند النقل.") from exc
    if digest != expected_digest:
        raise HTTPException(409, "تعذر التحقق من سلامة مرفق مستند النقل.")

    verify_and_bump_version_or_409(radar, expected_version=expected_version, db=db)
    old_status = radar.abandonment_status
    changed = CustomsAbandonmentRepository.mark_transferred(db, radar, user)
    if not changed:
        raise HTTPException(409, "تغيرت حالة الشحنة. حدّث القائمة قبل المحاولة.")
    # One transaction keeps the specific version and actor with the transition.
    db.add(AuditLog(
        entity_type="CustomsAbandonmentRadar", entity_id=radar_id,
        entity_code=radar.import_file_code, action="WAREHOUSE_TRANSFER", performed_by=user,
        old_values=json.dumps({"abandonment_status": old_status}),
        new_values=json.dumps({
            "abandonment_status": TRANSFERRED, "import_file_id": radar.import_file_id,
            "document_id": document.document_id, "document_number": document.doc_number,
            "version_id": version_id, "sha256": digest,
        }),
    ))
    db.commit()
    db.refresh(radar)
    return radar


def request_extension_service(
    db: Session,
    radar_id: int,
    payload: ExtensionRequestCreate,
    user: str = "System",
) -> CustomsAbandonmentRadar:
    radar = get_radar_by_id_service(db, radar_id)
    _require_open(radar)
    verify_and_bump_version_or_409(radar, expected_version=payload.version, db=db)
    radar.extension_requested = True
    radar.extension_request_date = date.today()
    radar.extension_reason = payload.reason
    radar.extension_request_ref = payload.extension_request_ref or f"EXT-REQ-{radar.import_file_code}-{int(datetime.now().timestamp())}"
    radar.action_plan = payload.action_plan
    if radar.abandonment_status != NEEDS_REVIEW:
        radar.abandonment_status = review_status(radar.days_remaining, "EXTENSION_PENDING")
    radar.updated_by = user
    radar.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(radar)
    return radar


def grant_extension_service(
    db: Session,
    radar_id: int,
    payload: ExtensionGrantCreate,
    user: str = "System",
) -> CustomsAbandonmentRadar:
    radar = get_radar_by_id_service(db, radar_id)
    _require_open(radar)
    if payload.extension_granted_until <= radar.arrival_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Granted extension date must be after arrival date.",
        )

    verify_and_bump_version_or_409(radar, expected_version=payload.version, db=db)
    radar.extension_granted_until = payload.extension_granted_until
    if payload.notes:
        radar.notes = f"{radar.notes}\n[Extension Approval]: {payload.notes}".strip() if radar.notes else payload.notes

    # Recalculate risk immediately
    max_days, days_in, days_rem, risk = evaluate_abandonment_risk(
        port_type=radar.port_type,
        arrival_date=radar.arrival_date,
        extension_granted_until=radar.extension_granted_until,
    )
    radar.max_legal_days = max_days
    radar.days_in_port = days_in
    radar.days_remaining = days_rem
    radar.risk_level = risk
    radar.abandonment_status = review_status(days_rem)
    radar.updated_by = user
    radar.updated_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(radar)
    return radar


def resolve_radar_service(
    db: Session,
    radar_id: int,
    user: str = "System",
    expected_version: Optional[int] = None,
) -> CustomsAbandonmentRadar:
    radar = get_radar_by_id_service(db, radar_id)
    verify_and_bump_version_or_409(radar, expected_version=expected_version, db=db)
    radar.abandonment_status = "RESOLVED_RELEASED"
    radar.risk_level = "NORMAL"
    radar.updated_by = user
    radar.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(radar)
    return radar


def generate_extension_letter_draft(
    db: Session,
    radar_id: int,
    requested_days: int = 30,
    reason: Optional[str] = None,
    current_date: Optional[date] = None,
) -> ExtensionLetterDraftResponse:
    """Suspend issuance without generating a document or marking it issued."""
    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail="السند القانوني قيد المراجعة",
        headers={"Cache-Control": "no-store"},
    )


def get_customs_abandonment_summary_service(db: Session) -> CustomsAbandonmentSummaryResponse:
    summary = CustomsAbandonmentRepository.get_summary(db)
    return CustomsAbandonmentSummaryResponse(**summary)
