import math
from typing import List, Optional
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from fastapi import HTTPException, Response

from modules.common.pagination import PageParams

from modules.common.errors import best_effort

from .model import InlandTransportBooking
from .schemas import (
    InlandLoadingWaitingSubmit,
    InlandTransportBookingCreate,
    InlandTransportBookingUpdate,
    InlandTransportGateOutSubmit,
    InlandTransportArrivalSubmit,
)
from .waiting_calculator import (
    WAITING_STATUS_CALCULATED,
    calculate_loading_waiting,
)
from .repository import (
    generate_transport_code,
    create_transport_booking,
    get_transport_booking_by_id,
    get_transport_booking_by_file,
    list_active_bookings_for_file,
    find_active_booking_by_waybill,
    list_transport_bookings,
    paginate_transport_bookings as repo_paginate_transport_bookings,
    apply_changes,
)
from .validators import (
    ACTION_GATE_OUT,
    ACTION_WAREHOUSE_ARRIVAL,
    STATUS_ARRIVED,
    STATUS_IN_TRANSIT,
    coded_error,
    normalize_waybill,
    validate_actual_times,
    validate_schedule,
    validate_status_label,
    validate_status_change,
    validate_text_fields,
    validate_transition,
    validate_transport_booking_input,
    validate_import_file_for_transport,
    validate_truck_type,
    validate_carrier,
    ensure_file_open,
    validate_not_future,
    validate_seal_evidence,
)
from modules.import_files.model import ImportFile
from modules.common import enum_codes
from modules.common.system_messages import msg, render_en
from modules.common.file_tracking import set_file_tracking


def _require_open_file_for_booking(db: Session, import_file_id: int) -> None:
    imp_file = db.query(ImportFile).filter(ImportFile.import_file_id == import_file_id).first()
    if imp_file:
        ensure_file_open(imp_file)


def sync_file_inland_fields(db: Session, imp_file: ImportFile) -> None:
    """Resync the import file's inland transport fields from all active bookings (BE810-T01).

    Total cost = sum of active fares.
    Header / driver / truck fields = newest active booking, or None when no active booking exists.
    Status and stage are NOT altered here.
    """
    bookings = list_active_bookings_for_file(db, imp_file.import_file_id)
    if not bookings:
        imp_file.inland_transport_cost_egp = 0.0
        imp_file.inland_transport_booking_no = None
        imp_file.inland_carrier_name = None
        imp_file.inland_truck_plate_no = None
        imp_file.inland_driver_name = None
        imp_file.inland_driver_phone = None
        imp_file.inland_departure_date = None
        imp_file.inland_expected_arrival_date = None
    else:
        imp_file.inland_transport_cost_egp = round(
            sum(float(b.transport_fare_egp or 0.0) for b in bookings), 2
        )
        newest = bookings[0]
        imp_file.inland_transport_booking_no = newest.waybill_number
        imp_file.inland_carrier_name = newest.carrier_name
        imp_file.inland_truck_plate_no = newest.truck_plate_number
        imp_file.inland_driver_name = newest.driver_name
        imp_file.inland_driver_phone = newest.driver_phone
        imp_file.inland_departure_date = newest.actual_departure_at or newest.planned_departure_at
        imp_file.inland_expected_arrival_date = newest.expected_arrival_at


_sync_file_inland_fields = sync_file_inland_fields


def _insert_booking(db: Session, schema: InlandTransportBookingCreate, user: str) -> InlandTransportBooking:
    """Insert with a fresh TR code; one retry when a concurrent insert took the same code (unique constraint).
    The booking is the first write of the request, so the rollback before the retry loses nothing."""
    try:
        return create_transport_booking(db, schema, generate_transport_code(db), user)
    except IntegrityError:
        db.rollback()
        return create_transport_booking(db, schema, generate_transport_code(db), user)


def resolve_waiting_fx_to_egp(db: Session, currency: Optional[str], amount: Optional[float]) -> Optional[float]:
    """Convert non-EGP waiting cost using latest active ExchangeRate; returns None if no rate exists."""
    if amount is None:
        return None
    norm_curr = (currency or "").strip().upper()
    if not norm_curr:
        return None
    if norm_curr == "EGP":
        return round(float(amount), 2)
    from modules.currencies.model import Currency, ExchangeRate

    curr = db.query(Currency).filter(Currency.currency_code == norm_curr, Currency.is_active == True).first()
    if curr is None:
        return None
    rate_row = (
        db.query(ExchangeRate)
        .filter(ExchangeRate.currency_id == curr.currency_id, ExchangeRate.is_active == True)
        .order_by(ExchangeRate.effective_date.desc(), ExchangeRate.rate_id.desc())
        .first()
    )
    if rate_row is None:
        return None
    rate_val = float(getattr(rate_row, "commercial_rate", None) or getattr(rate_row, "customs_rate", None) or 0.0)
    if not math.isfinite(rate_val) or rate_val <= 0.0:
        return None
    return round(float(amount) * rate_val, 2)


_WAITING_TERM_FIELDS = (
    "loading_arrival_at",
    "loading_end_at",
    "waiting_free_allowance_minutes",
    "waiting_rate_amount",
    "waiting_rate_unit",
    "waiting_currency",
    "waiting_rounding_rule",
    "waiting_document_ref",
    "waiting_document_url",
)


def _compute_and_validate_waiting(db: Session, values: dict) -> dict:
    """Validate D05 waiting terms and compute status/amount/egp without touching transport_fare_egp."""
    has_any = any(values.get(k) is not None for k in _WAITING_TERM_FIELDS)
    if not has_any:
        return {
            "waiting_cost_amount": None,
            "waiting_cost_egp": None,
            "waiting_term_status": None,
        }
    try:
        res = calculate_loading_waiting(
            loading_arrival_at=values.get("loading_arrival_at"),
            loading_end_at=values.get("loading_end_at"),
            waiting_free_allowance_minutes=values.get("waiting_free_allowance_minutes"),
            waiting_rate_amount=values.get("waiting_rate_amount"),
            waiting_rate_unit=values.get("waiting_rate_unit"),
            waiting_rounding_rule=values.get("waiting_rounding_rule"),
            waiting_currency=values.get("waiting_currency"),
        )
    except ValueError as exc:
        field_name = str(exc)
        if field_name == "loading_range":
            raise coded_error(
                422,
                "D05_WAITING_INVALID_RANGE",
                "وقت انتهاء التحميل لا يمكن أن يسبق وقت وصول الشاحنة.",
            ) from exc
        raise coded_error(
            422,
            "D05_WAITING_INVALID_TERM",
            f"قيمة شرط انتظار التحميل غير صالحة للحقل {field_name}.",
            field=field_name,
        ) from exc

    cost_egp = res.waiting_cost_egp
    if res.waiting_term_status == WAITING_STATUS_CALCULATED and cost_egp is None:
        cost_egp = resolve_waiting_fx_to_egp(db, values.get("waiting_currency"), res.waiting_cost_amount)

    out = {
        "waiting_cost_amount": res.waiting_cost_amount,
        "waiting_cost_egp": cost_egp,
        "waiting_term_status": res.waiting_term_status,
    }
    if isinstance(values.get("waiting_rate_unit"), str) and values["waiting_rate_unit"].strip():
        out["waiting_rate_unit"] = values["waiting_rate_unit"].strip().upper()
    if isinstance(values.get("waiting_rounding_rule"), str) and values["waiting_rounding_rule"].strip():
        out["waiting_rounding_rule"] = values["waiting_rounding_rule"].strip().upper()
    if isinstance(values.get("waiting_currency"), str) and values["waiting_currency"].strip():
        out["waiting_currency"] = values["waiting_currency"].strip().upper()
    return out


def record_loading_waiting_service(
    db: Session,
    transport_id: int,
    payload: InlandLoadingWaitingSubmit,
    user: str = "System",
) -> InlandTransportBooking:
    """Record or update D05 loading waiting / detention terms independently of inland freight."""
    booking = get_transport_booking_service(db, transport_id)
    _require_open_file_for_booking(db, booking.import_file_id)

    sent = payload.model_dump(exclude_unset=True)
    merged = {k: (sent[k] if k in sent else getattr(booking, k, None)) for k in _WAITING_TERM_FIELDS}
    computed = _compute_and_validate_waiting(db, merged)

    update_data = {**sent, **computed}
    if not any(merged.get(k) is not None for k in _WAITING_TERM_FIELDS):
        update_data["waiting_term_status"] = "UNDETERMINED"
        update_data["waiting_cost_amount"] = None
        update_data["waiting_cost_egp"] = None

    old_data = {k: getattr(booking, k, None) for k in update_data.keys()}
    apply_changes(booking, update_data, user)
    db.commit()
    db.refresh(booking)

    def _audit_waiting() -> None:
        from modules.audit_logs.service import AuditLogService
        AuditLogService(db).log_activity(
            entity_type="InlandTransportBooking",
            entity_id=booking.transport_id,
            entity_code=booking.transport_code,
            action="RECORD_LOADING_WAITING",
            old_data=old_data,
            new_data=update_data,
            performed_by=user,
        )

    best_effort(db, _audit_waiting, "IT loading waiting audit log")
    return booking


def create_transport_booking_service(
    db: Session,
    schema: InlandTransportBookingCreate,
    user: str = "System",
) -> InlandTransportBooking:
    validate_transport_booking_input(schema)
    validate_import_file_for_transport(db, schema.import_file_id)
    norm_truck_type = validate_truck_type(schema.truck_type)
    updates = {"truck_type": norm_truck_type}

    if schema.carrier_id is not None:
        carrier = validate_carrier(db, schema.carrier_id)
        updates["carrier_name"] = carrier.partner_name
    elif not schema.carrier_name or len(schema.carrier_name.strip()) < 2:
        raise HTTPException(
            status_code=400,
            detail="اسم شركة النقل مطلوب عند عدم تحديد معرّف الشركة.",
        )

    schema = schema.model_copy(update=updates)

    # IT-02: a retried request (double click, timeout) must not create a second booking for the same waybill.
    duplicate = find_active_booking_by_waybill(db, schema.import_file_id, normalize_waybill(schema.waybill_number))
    if duplicate is not None:
        raise coded_error(
            409,
            "IT_BOOKING_EXISTS",
            (
                f"يوجد بالفعل حجز نقل نشط لنفس بوليصة النقل ({duplicate.waybill_number}) على هذا الملف "
                f"(رقم الحجز: {duplicate.transport_code})."
            ),
            transport_code=duplicate.transport_code,
            waybill_number=duplicate.waybill_number,
        )

    booking = _insert_booking(db, schema, user)
    waiting_input = {k: getattr(schema, k, None) for k in _WAITING_TERM_FIELDS}
    if any(v is not None for v in waiting_input.values()):
        computed_wait = _compute_and_validate_waiting(db, waiting_input)
        apply_changes(booking, computed_wait, user)
        db.flush()
    imp_file = db.query(ImportFile).filter(ImportFile.import_file_id == schema.import_file_id).first()

    # Synchronize ImportFile
    status_str = "IN_TRANSIT" if schema.actual_departure_at else "BOOKED"
    imp_file.inland_transport_status = status_str
    sync_file_inland_fields(db, imp_file)

    imp_file.current_module = "Phase 8 - Inland Transport & Warehouse Delivery"
    set_file_tracking(
        imp_file,
        stage_code="INLAND_TRANSPORT_BOOKED",
        next_action=msg("NA_TR_FOLLOW_DISPATCH_FREE_TIME_RECEIVING"),
    )
    if (imp_file.progress_percent or 0.0) < 97.0:
        imp_file.progress_percent = 97.0

    from modules.smart_tasks.model import SmartTask
    from modules.smart_tasks.repository import create_task as create_smart_task
    from modules.smart_tasks.schemas import SmartTaskCreate

    # Auto-complete pending TR-01 (inland transport booking) smart tasks
    pending_tasks = db.query(SmartTask).filter(
        SmartTask.import_file_id == imp_file.import_file_id,
        SmartTask.is_active == True,
        SmartTask.status.in_(["Pending", "In Progress"]),
        (SmartTask.msg_code == "CC_TASK_INLAND_TRANSPORT")
        | (SmartTask.task_type == "TR-01")
        # legacy rows without a code: exact legacy code match in title only (BE810-F27)
        | (SmartTask.msg_code.is_(None) & SmartTask.title.ilike("%TR-01%")),
    ).all()
    for t in pending_tasks:
        t.status = "Completed"
        t.is_auto_closed = True
        t.updated_by = user

    # Create the downstream TR-03 smart task (truck arrival & GRN), once per file
    task_msg = msg("TR_TASK_TRACK_ARRIVAL_GRN")
    already_open = db.query(SmartTask).filter(
        SmartTask.import_file_id == imp_file.import_file_id,
        SmartTask.is_active == True,
        SmartTask.msg_code == task_msg.code,
        SmartTask.status.in_(["Pending", "In Progress"]),
    ).first()
    if already_open is None:
        create_smart_task(
            db,
            SmartTaskCreate(
                title=render_en(task_msg.code, task_msg.params, "title"),
                task_type="System Generated",
                import_file_id=imp_file.import_file_id,
                import_file_code=imp_file.import_file_code,
                phase_name="Phase 8: Inland Transport & Warehouse Receiving",
                assigned_user=user,
                priority="High",
                reminder_type="Warehouse Receiving",
                due_date=schema.expected_arrival_at.date().isoformat() if schema.expected_arrival_at else None,
                status="Pending",
                notes=f"ACTION:WAREHOUSE_GRN | Waybill: {schema.waybill_number}",
            ),
            created_by=user,
            msg_code=task_msg.code,
            msg_params=task_msg.params,
            step_code="STEP_19",
            commit=False,  # the booking commit below writes the task too (no half-saved booking on failure)
        )

    # Central system notification (same transaction: one commit for booking, file sync, task and notification)
    from modules.notifications.model import SystemNotification
    notif_msg = msg(
        "TR_BOOKING_CONFIRMED",
        truck_plate_number=schema.truck_plate_number,
        import_file_code=imp_file.import_file_code,
        pickup_location=schema.pickup_port_location,
        destination_warehouse=schema.destination_warehouse,
        driver_name=schema.driver_name,
        driver_phone=schema.driver_phone,
    )
    db.add(SystemNotification(
        title=render_en(notif_msg.code, notif_msg.params, "title"),
        message=render_en(notif_msg.code, notif_msg.params, "body"),
        msg_code=notif_msg.code,
        msg_params=notif_msg.params,
        category="STAGE_PROGRESSION",
        severity="INFO",
        target_role="ALL",
        entity_type="ImportFile",
        entity_id=imp_file.import_file_id,
        is_read=False,
    ))

    db.commit()
    db.refresh(booking)

    booking_id = booking.transport_id
    code = booking.transport_code

    def _audit() -> None:
        from modules.audit_logs.service import AuditLogService
        AuditLogService(db).log_activity(
            entity_type="InlandTransportBooking",
            entity_id=booking_id,
            entity_code=code,
            action="CREATE",
            new_data=schema.model_dump(exclude_unset=True),
            performed_by=user,
        )

    best_effort(db, _audit, "IT create audit log")
    return booking


def record_port_gate_out_service(
    db: Session,
    transport_id: int,
    payload: InlandTransportGateOutSubmit,
    user: str = "System",
) -> InlandTransportBooking:
    booking = get_transport_booking_service(db, transport_id)
    _require_open_file_for_booking(db, booking.import_file_id)
    validate_transition(booking.status, ACTION_GATE_OUT)
    validate_not_future(payload.actual_departure_at, "الخروج الفعلي")

    evidence_parts = []
    if payload.gate_pass_no and payload.gate_pass_no.strip():
        evidence_parts.append(f"Gate pass: {payload.gate_pass_no.strip()}")
    if payload.notes and payload.notes.strip():
        evidence_parts.append(f"Gate-out: {payload.notes.strip()}")

    notes = booking.tracking_notes
    if evidence_parts:
        evidence_str = " | ".join(evidence_parts)
        notes = f"{notes} | {evidence_str}" if notes else evidence_str

    apply_changes(booking, {
        "actual_departure_at": payload.actual_departure_at,
        "status": STATUS_IN_TRANSIT,
        "tracking_notes": notes,
    }, user)
    db.flush()

    # Sync ImportFile
    imp_file = db.query(ImportFile).filter(ImportFile.import_file_id == booking.import_file_id).first()
    if imp_file:
        imp_file.inland_transport_status = "IN_TRANSIT"
        sync_file_inland_fields(db, imp_file)
        set_file_tracking(
            imp_file,
            stage_code="IN_TRANSIT_TO_WAREHOUSE",
            next_action=msg("NA_TR_RECEIVE_TRUCK_ISSUE_GRN"),
        )

    db.commit()
    db.refresh(booking)

    def _audit_gate_out() -> None:
        from modules.audit_logs.service import AuditLogService
        AuditLogService(db).log_activity(
            entity_type="InlandTransportBooking",
            entity_id=booking.transport_id,
            entity_code=booking.transport_code,
            action="GATE_OUT",
            new_data=payload.model_dump(exclude_unset=True),
            performed_by=user,
        )

    best_effort(db, _audit_gate_out, "IT gate out audit log")
    return booking


def record_warehouse_arrival_service(
    db: Session,
    transport_id: int,
    payload: InlandTransportArrivalSubmit,
    user: str = "System",
) -> InlandTransportBooking:
    booking = get_transport_booking_service(db, transport_id)
    _require_open_file_for_booking(db, booking.import_file_id)
    validate_transition(booking.status, ACTION_WAREHOUSE_ARRIVAL)
    validate_not_future(payload.actual_arrival_at, "الوصول الفعلي")
    validate_actual_times(booking.actual_departure_at, payload.actual_arrival_at)
    validate_seal_evidence(payload.seal_intact, payload.seal_number)

    seal_tag = "intact" if payload.seal_intact else "BROKEN"
    if payload.seal_number and payload.seal_number.strip():
        seal_str = f"Seal: {seal_tag} {payload.seal_number.strip()}"
    else:
        seal_str = f"Seal: {seal_tag}"

    evidence_parts = [seal_str]
    if payload.notes and payload.notes.strip():
        evidence_parts.append(f"Warehouse arrival: {payload.notes.strip()}")

    notes = booking.tracking_notes
    if evidence_parts:
        evidence_str = " | ".join(evidence_parts)
        notes = f"{notes} | {evidence_str}" if notes else evidence_str

    apply_changes(booking, {
        "actual_arrival_at": payload.actual_arrival_at,
        "status": STATUS_ARRIVED,
        "tracking_notes": notes,
    }, user)
    db.flush()

    # Sync ImportFile
    imp_file = db.query(ImportFile).filter(ImportFile.import_file_id == booking.import_file_id).first()
    if imp_file:
        from modules.warehouse_receiving.model import WarehouseReceivingRecord
        existing_grn = (
            db.query(WarehouseReceivingRecord.receiving_id)
            .filter(
                WarehouseReceivingRecord.import_file_id == booking.import_file_id,
                WarehouseReceivingRecord.is_active == True,
                WarehouseReceivingRecord.arrival_datetime.isnot(None),
            )
            .first()
        )
        imp_file.inland_transport_status = "ARRIVED"
        # OWN-08: Once a GRN exists, warehouse_receiving owns inland_actual_arrival_date.
        if not existing_grn:
            imp_file.inland_actual_arrival_date = payload.actual_arrival_at
        sync_file_inland_fields(db, imp_file)
        set_file_tracking(
            imp_file,
            stage_code="ARRIVED_AT_WAREHOUSE",
            next_action=msg("NA_TR_CHECK_SEALS_ISSUE_GRN"),
        )

    # Broken seal notification
    if not payload.seal_intact:
        from modules.notifications.model import SystemNotification
        seal_no = payload.seal_number.strip() if payload.seal_number else ""
        notif_msg = msg(
            "TR_SEAL_BROKEN",
            truck_plate_number=booking.truck_plate_number,
            seal_number=seal_no,
        )
        db.add(SystemNotification(
            title=render_en(notif_msg.code, notif_msg.params, "title"),
            message=render_en(notif_msg.code, notif_msg.params, "body"),
            msg_code=notif_msg.code,
            msg_params=notif_msg.params,
            category="STAGE_PROGRESSION",
            severity="WARNING",
            target_role="ALL",
            entity_type="ImportFile",
            entity_id=imp_file.import_file_id if imp_file else booking.import_file_id,
            is_read=False,
        ))

    db.commit()
    db.refresh(booking)

    def _audit_arrival() -> None:
        from modules.audit_logs.service import AuditLogService
        AuditLogService(db).log_activity(
            entity_type="InlandTransportBooking",
            entity_id=booking.transport_id,
            entity_code=booking.transport_code,
            action="ARRIVAL",
            new_data=payload.model_dump(exclude_unset=True),
            performed_by=user,
        )

    best_effort(db, _audit_arrival, "IT arrival audit log")
    return booking


def get_transport_booking_service(
    db: Session, transport_id: int, include_inactive: bool = False
) -> InlandTransportBooking:
    booking = get_transport_booking_by_id(db, transport_id, include_inactive=include_inactive)
    if not booking:
        raise HTTPException(status_code=404, detail="سجل النقل الداخلي غير موجود.")
    return booking


def get_transport_booking_by_file_service(db: Session, import_file_id: int) -> Optional[InlandTransportBooking]:
    return get_transport_booking_by_file(db, import_file_id)


def list_transport_bookings_service(
    db: Session,
    include_inactive: bool = False,
    import_file_id: Optional[int] = None,
    status: Optional[str] = None,
    search: Optional[str] = None,
    skip: int = 0,
    limit: int = 200,
    return_total: bool = False,
):
    items, total = list_transport_bookings(
        db,
        include_inactive=include_inactive,
        import_file_id=import_file_id,
        status=status,
        search=search,
        skip=skip,
        limit=limit,
    )
    if return_total:
        return items, total
    return items


def paginate_transport_bookings_service(
    db: Session,
    params: PageParams,
    include_inactive: bool = False,
    import_file_id: Optional[int] = None,
    status: Optional[str] = None,
    response: Optional[Response] = None,
):
    return repo_paginate_transport_bookings(
        db,
        params=params,
        include_inactive=include_inactive,
        import_file_id=import_file_id,
        status=status,
        response=response,
    )


def update_transport_booking_service(
    db: Session,
    transport_id: int,
    schema: InlandTransportBookingUpdate,
    user: str = "System",
) -> InlandTransportBooking:
    booking = get_transport_booking_service(db, transport_id)
    _require_open_file_for_booking(db, booking.import_file_id)
    data = schema.model_dump(exclude_unset=True)
    if "truck_type" in data and data["truck_type"] is not None:
        data["truck_type"] = validate_truck_type(data["truck_type"])
    if "carrier_id" in data and data["carrier_id"] is not None:
        carrier = validate_carrier(db, data["carrier_id"])
        data["carrier_name"] = carrier.partner_name
    # NOT NULL columns: an explicit null would only fail at commit (500).
    for field in ("waybill_number", "carrier_name", "truck_plate_number", "truck_type", "driver_name", "driver_phone",
                  "pickup_port_location", "destination_warehouse", "planned_departure_at", "expected_arrival_at",
                  "transport_fare_egp", "status"):
        if field in data and data[field] is None:
            del data[field]

    # Re-run the create checks on the merged values (plan IT-05).
    def merged(field: str):
        return data[field] if field in data else getattr(booking, field)

    validate_status_label(data.get("status"))
    validate_status_change(booking.status, data.get("status"))
    validate_text_fields(merged("truck_plate_number"), merged("driver_name"), merged("driver_phone"), merged("waybill_number"))
    validate_schedule(merged("planned_departure_at"), merged("expected_arrival_at"))
    validate_actual_times(merged("actual_departure_at"), merged("actual_arrival_at"))
    if "transport_fare_egp" in data and data["transport_fare_egp"] < 0:
        raise HTTPException(status_code=400, detail="أجرة النقل لا يمكن أن تكون قيمة سالبة.")
    if "waybill_number" in data:
        other = find_active_booking_by_waybill(db, booking.import_file_id, normalize_waybill(data["waybill_number"]))
        if other is not None and other.transport_id != booking.transport_id:
            raise coded_error(
                409,
                "IT_BOOKING_EXISTS",
                f"يوجد بالفعل حجز نقل نشط لنفس بوليصة النقل على هذا الملف (رقم الحجز: {other.transport_code}).",
                transport_code=other.transport_code,
                waybill_number=other.waybill_number,
            )

    if any(k in data for k in _WAITING_TERM_FIELDS):
        merged_wait = {k: merged(k) for k in _WAITING_TERM_FIELDS}
        data.update(_compute_and_validate_waiting(db, merged_wait))

    old_data = {k: getattr(booking, k, None) for k in data.keys()}
    apply_changes(booking, data, user)
    db.flush()
    imp_file = db.query(ImportFile).filter(ImportFile.import_file_id == booking.import_file_id).first()
    if imp_file:
        sync_file_inland_fields(db, imp_file)
    db.commit()
    db.refresh(booking)

    def _audit_update() -> None:
        from modules.audit_logs.service import AuditLogService
        AuditLogService(db).log_activity(
            entity_type="InlandTransportBooking",
            entity_id=booking.transport_id,
            entity_code=booking.transport_code,
            action="UPDATE",
            old_data=old_data,
            new_data=data,
            performed_by=user,
        )

    best_effort(db, _audit_update, "IT update audit log")
    return booking


def soft_delete_transport_booking_service(
    db: Session,
    transport_id: int,
    user: str = "System",
) -> None:
    booking = get_transport_booking_service(db, transport_id)
    _require_open_file_for_booking(db, booking.import_file_id)
    apply_changes(booking, {"is_active": False}, user)
    db.flush()
    imp_file = db.query(ImportFile).filter(ImportFile.import_file_id == booking.import_file_id).first()
    if imp_file:
        sync_file_inland_fields(db, imp_file)
    db.commit()

    def _audit_delete() -> None:
        from modules.audit_logs.service import AuditLogService
        AuditLogService(db).log_activity(
            entity_type="InlandTransportBooking",
            entity_id=booking.transport_id,
            entity_code=booking.transport_code,
            action="DELETE",
            performed_by=user,
        )

    best_effort(db, _audit_delete, "IT delete audit log")




def restore_transport_booking_service(
    db: Session,
    transport_id: int,
    user: str = "System",
) -> InlandTransportBooking:
    """Restore a soft-deleted transport booking (BE810-T15)."""
    booking = get_transport_booking_service(db, transport_id, include_inactive=True)
    _require_open_file_for_booking(db, booking.import_file_id)

    if not booking.is_active:
        duplicate = find_active_booking_by_waybill(
            db, booking.import_file_id, normalize_waybill(booking.waybill_number)
        )
        if duplicate is not None:
            raise coded_error(
                409,
                "IT_BOOKING_EXISTS",
                f"يوجد بالفعل حجز نقل نشط لنفس بوليصة النقل على هذا الملف (رقم الحجز: {duplicate.transport_code}).",
                transport_code=duplicate.transport_code,
                waybill_number=duplicate.waybill_number,
            )
        apply_changes(booking, {"is_active": True}, user)
        db.flush()
        imp_file = db.query(ImportFile).filter(ImportFile.import_file_id == booking.import_file_id).first()
        if imp_file:
            sync_file_inland_fields(db, imp_file)
        db.commit()
        db.refresh(booking)

        def _audit_restore() -> None:
            from modules.audit_logs.service import AuditLogService
            AuditLogService(db).log_activity(
                entity_type="InlandTransportBooking",
                entity_id=booking.transport_id,
                entity_code=booking.transport_code,
                action="RESTORE",
                performed_by=user,
            )

        best_effort(db, _audit_restore, "IT restore audit log")

    return booking
