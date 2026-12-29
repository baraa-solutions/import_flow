"""
3-Day (72h) Periodic ETA Tracking Scheduler (G-16).

Checks every active, non-arrived shipment booking against the vessel tracking
source (isolated helper in ``modules/vessel_tracking/service.py``), auto-updates
ETA when changed, logs old/new/source/timestamp in tracking & audit logs, emits
threshold-gated notifications, and falls back to booking (ETD + transit_time_days)
calculation when tracking is unavailable.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from sqlalchemy.orm import Session

from modules.audit_logs.service import AuditLogService
from modules.common.errors import best_effort
from modules.common.system_messages import msg, render_en
from modules.common.system_parameters import eta_alert_threshold_days
from modules.freight_booking.model import ShipmentBooking, ShipmentEtaTrackingLog
from modules.freight_booking.schemas import EtaSchedulerBookingResult, EtaSchedulerRunResponse
from modules.freight_booking.service import (
    ETA_SOURCE_ESTIMATED,
    ETA_SOURCE_MANUAL,
    ETA_SOURCE_TRACKING,
    calculate_transit_time_and_costs,
)
from modules.import_files.model import ImportFile
from modules.notifications.model import SystemNotification
from modules.vessel_tracking.service import fetch_latest_tracking_eta_for_booking

logger = logging.getLogger(__name__)

ETA_SCHEDULER_INTERVAL_HOURS = 72
ETA_SCHEDULER_INTERVAL_SECONDS = float(ETA_SCHEDULER_INTERVAL_HOURS * 3600)

_TERMINAL_BOOKING_STATUSES = frozenset({"cancelled", "arrived", "closed", "completed", "released"})
_TERMINAL_FILE_STATUSES = frozenset({"closed", "archived", "completed", "released"})


def _naive_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def _minute_key(dt: Optional[datetime]) -> Optional[datetime]:
    norm = _naive_utc(dt)
    if norm is None:
        return None
    return norm.replace(second=0, microsecond=0)


def _is_booking_terminal(booking: ShipmentBooking, import_file: Optional[ImportFile]) -> Optional[str]:
    if not booking.is_active:
        return "Booking is inactive"
    if booking.is_ata_confirmed or booking.ata is not None:
        return "Shipment already arrived (ATA confirmed)"
    if (booking.status or "").strip().lower() in _TERMINAL_BOOKING_STATUSES:
        return f"Booking status is terminal ({booking.status})"
    if import_file is not None:
        if not import_file.is_active:
            return "Import file is inactive"
        if getattr(import_file, "is_customs_released", False):
            return "Import file already customs-released"
        if (import_file.status or "").strip().lower() in _TERMINAL_FILE_STATUSES:
            return f"Import file is terminal ({import_file.status})"
    return None


def _alert_already_exists(db: Session, booking_id: int, old_str: str, new_str: str) -> bool:
    existing = (
        db.query(SystemNotification)
        .filter(
            SystemNotification.entity_type == "ShipmentBooking",
            SystemNotification.entity_id == booking_id,
            SystemNotification.category == "ETA_CHANGE_ALERT",
        )
        .all()
    )
    for notif in existing:
        params = notif.msg_params or {}
        if params.get("old_eta") == old_str and params.get("new_eta") == new_str:
            return True
    return False


def _emit_eta_alert_notification(
    db: Session,
    *,
    booking: ShipmentBooking,
    import_file: Optional[ImportFile],
    old_eta: datetime,
    new_eta: datetime,
    delta_days: float,
    threshold_days: float,
    eta_source: str,
) -> bool:
    old_str = old_eta.strftime("%Y-%m-%d %H:%M")
    new_str = new_eta.strftime("%Y-%m-%d %H:%M")
    if _alert_already_exists(db, booking.booking_id, old_str, new_str):
        return False

    file_code = (
        (import_file.custom_file_number or import_file.import_file_code)
        if import_file
        else f"BKG-{booking.booking_id}"
    )
    notif_msg = msg(
        "FB_ETA_AUTO_CHANGED_ALERT",
        booking_code=booking.booking_code,
        import_file_code=file_code,
        old_eta=old_str,
        new_eta=new_str,
        delta_days=f"{delta_days:.1f}",
        threshold_days=f"{threshold_days:g}",
        eta_source=eta_source,
    )
    severity = "CRITICAL" if delta_days >= 3.0 else "WARNING"
    db.add(
        SystemNotification(
            title=render_en(notif_msg.code, notif_msg.params, "title"),
            message=render_en(notif_msg.code, notif_msg.params, "body"),
            msg_code=notif_msg.code,
            msg_params=notif_msg.params,
            severity=severity,
            category="ETA_CHANGE_ALERT",
            entity_type="ShipmentBooking",
            entity_id=booking.booking_id,
            target_role="ALL",
            is_read=False,
        )
    )
    return True


def _record_eta_change_logs(
    db: Session,
    *,
    booking: ShipmentBooking,
    old_eta: Optional[datetime],
    new_eta: datetime,
    old_source: Optional[str],
    booking_source: str,
    log_source: str,
    location: Optional[str],
    now_naive: datetime,
    actor: str,
    remarks: str,
) -> None:
    delay_days = 0
    if old_eta is not None:
        delay_days = max(0, (new_eta.date() - old_eta.date()).days)

    if booking.import_file_id is not None:
        db.add(
            ShipmentEtaTrackingLog(
                booking_id=booking.booking_id,
                import_file_id=booking.import_file_id,
                tracking_date=now_naive,
                vessel_location=location,
                previous_eta=old_eta,
                current_eta=new_eta,
                eta_source=log_source,
                delay_days=delay_days,
                remarks=remarks,
                is_ata_confirmed=False,
                confirmed_ata=None,
                created_at=now_naive,
                created_by=actor,
            )
        )

    best_effort(
        db,
        lambda: AuditLogService(db).log_activity(
            entity_type="ShipmentBooking",
            entity_id=booking.booking_id,
            entity_code=booking.booking_code,
            action="ETA_AUTO_SYNC",
            old_data={
                "eta": old_eta.isoformat() if old_eta else None,
                "eta_source": old_source,
            },
            new_data={
                "eta": new_eta.isoformat(),
                "eta_source": booking_source,
                "tracking_source": log_source,
                "timestamp": now_naive.isoformat(),
            },
            performed_by=actor,
            changes_summary=remarks,
        ),
        "AuditLog for ETA auto-sync",
    )


def _apply_new_eta_to_booking(
    booking: ShipmentBooking,
    import_file: Optional[ImportFile],
    *,
    new_eta: datetime,
    eta_source: str,
    now_naive: datetime,
    actor: str,
    db: Session,
) -> None:
    booking.eta = new_eta
    booking.eta_source = eta_source
    booking.updated_at = now_naive
    booking.updated_by = actor
    if booking.etd is None or _naive_utc(booking.etd) <= new_eta:
        calculate_transit_time_and_costs(booking, db=db)
    else:
        wh_days = booking.expected_warehouse_days if booking.expected_warehouse_days is not None else 7
        booking.expected_warehouse_arrival_date = new_eta + timedelta(days=wh_days)
    if import_file is not None:
        import_file.required_eta = new_eta.date()


def run_eta_tracking_sync(
    db: Session,
    *,
    booking_id: Optional[int] = None,
    actor: str = "system_scheduler",
    now: Optional[datetime] = None,
) -> EtaSchedulerRunResponse:
    """
    Execute one idempotent ETA sync pass across active, non-arrived shipment bookings.
    """
    now_naive = _naive_utc(now or datetime.now(timezone.utc))
    threshold_days = eta_alert_threshold_days(db)

    query = db.query(ShipmentBooking)
    if booking_id is not None:
        query = query.filter(ShipmentBooking.booking_id == booking_id)
    else:
        query = query.filter(ShipmentBooking.is_active == True)

    bookings = query.order_by(ShipmentBooking.booking_id.asc()).all()

    results: List[EtaSchedulerBookingResult] = []
    updated_count = 0
    fallback_count = 0
    unchanged_count = 0
    skipped_count = 0
    alerts_emitted = 0

    for booking in bookings:
        import_file = None
        if booking.import_file_id is not None:
            import_file = (
                db.query(ImportFile)
                .filter(ImportFile.import_file_id == booking.import_file_id)
                .first()
            )

        skip_reason = _is_booking_terminal(booking, import_file)
        if skip_reason:
            skipped_count += 1
            results.append(
                EtaSchedulerBookingResult(
                    booking_id=booking.booking_id,
                    booking_code=booking.booking_code,
                    action="skipped",
                    old_eta=_naive_utc(booking.eta),
                    new_eta=_naive_utc(booking.eta),
                    eta_source=booking.eta_source,
                    reason=skip_reason,
                )
            )
            continue

        tracking_info = None
        try:
            tracking_info = fetch_latest_tracking_eta_for_booking(
                db,
                booking_id=booking.booking_id,
                import_file_id=booking.import_file_id,
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "Tracking lookup failed for booking %s (%s); falling back to booking ETA calculation: %s",
                booking.booking_code,
                booking.booking_id,
                exc,
            )
            tracking_info = None

        if tracking_info and tracking_info.get("is_arrived"):
            skipped_count += 1
            results.append(
                EtaSchedulerBookingResult(
                    booking_id=booking.booking_id,
                    booking_code=booking.booking_code,
                    action="skipped",
                    old_eta=_naive_utc(booking.eta),
                    new_eta=_naive_utc(booking.eta),
                    eta_source=booking.eta_source,
                    reason="Vessel tracking indicates shipment already arrived",
                )
            )
            continue

        old_eta = _naive_utc(booking.eta)
        old_source = booking.eta_source

        # Case 1: Tracking source returned a live ETA
        if tracking_info and tracking_info.get("eta") is not None:
            new_eta = _naive_utc(tracking_info["eta"])
            raw_track_source = str(tracking_info.get("source") or ETA_SOURCE_TRACKING).strip().upper()

            # D07: Never silently clobber a manual ETA that carries an explicit override reason.
            # Still log the incoming tracking ETA in shipment_eta_tracking_logs for full auditability.
            has_manual_override = (
                (booking.eta_source or "").strip().upper() == ETA_SOURCE_MANUAL
                and bool((getattr(booking, "eta_override_reason", None) or "").strip())
            )
            if has_manual_override:
                if booking.import_file_id is not None:
                    db.add(
                        ShipmentEtaTrackingLog(
                            booking_id=booking.booking_id,
                            import_file_id=booking.import_file_id,
                            tracking_date=now_naive,
                            vessel_location=tracking_info.get("location"),
                            previous_eta=old_eta,
                            current_eta=new_eta,
                            eta_source=raw_track_source,
                            delay_days=(
                                max(0, (new_eta.date() - old_eta.date()).days)
                                if old_eta is not None
                                else 0
                            ),
                            remarks=f"Tracking ETA from {raw_track_source} logged; manual override preserved",
                            is_ata_confirmed=False,
                            confirmed_ata=None,
                            created_at=now_naive,
                            created_by=actor,
                        )
                    )
                    try:
                        db.commit()
                    except Exception:
                        db.rollback()
                        raise
                unchanged_count += 1
                results.append(
                    EtaSchedulerBookingResult(
                        booking_id=booking.booking_id,
                        booking_code=booking.booking_code,
                        action="unchanged",
                        old_eta=old_eta,
                        new_eta=old_eta,
                        eta_source=booking.eta_source,
                        delta_days=0.0,
                        reason="Manual ETA override preserved; tracking ETA logged",
                    )
                )
                continue

            if old_eta is not None and _minute_key(old_eta) == _minute_key(new_eta):
                if booking.eta_source != ETA_SOURCE_TRACKING:
                    booking.eta_source = ETA_SOURCE_TRACKING
                    booking.updated_at = now_naive
                    booking.updated_by = actor
                    try:
                        db.commit()
                    except Exception:
                        db.rollback()
                        raise
                unchanged_count += 1
                results.append(
                    EtaSchedulerBookingResult(
                        booking_id=booking.booking_id,
                        booking_code=booking.booking_code,
                        action="unchanged",
                        old_eta=old_eta,
                        new_eta=new_eta,
                        eta_source=booking.eta_source,
                        delta_days=0.0,
                    )
                )
                continue

            delta_days = (
                round(abs((new_eta - old_eta).total_seconds()) / 86400.0, 2)
                if old_eta is not None
                else 0.0
            )
            _apply_new_eta_to_booking(
                booking,
                import_file,
                new_eta=new_eta,
                eta_source=ETA_SOURCE_TRACKING,
                now_naive=now_naive,
                actor=actor,
                db=db,
            )
            _record_eta_change_logs(
                db,
                booking=booking,
                old_eta=old_eta,
                new_eta=new_eta,
                old_source=old_source,
                booking_source=ETA_SOURCE_TRACKING,
                log_source=raw_track_source,
                location=tracking_info.get("location"),
                now_naive=now_naive,
                actor=actor,
                remarks=f"ETA auto-updated from {raw_track_source}",
            )

            alert_sent = False
            if old_eta is not None and delta_days > threshold_days:
                alert_sent = _emit_eta_alert_notification(
                    db,
                    booking=booking,
                    import_file=import_file,
                    old_eta=old_eta,
                    new_eta=new_eta,
                    delta_days=delta_days,
                    threshold_days=threshold_days,
                    eta_source=raw_track_source,
                )
                if alert_sent:
                    alerts_emitted += 1

            db.commit()
            updated_count += 1
            results.append(
                EtaSchedulerBookingResult(
                    booking_id=booking.booking_id,
                    booking_code=booking.booking_code,
                    action="updated",
                    old_eta=old_eta,
                    new_eta=new_eta,
                    eta_source=ETA_SOURCE_TRACKING,
                    delta_days=delta_days,
                    alert_emitted=alert_sent,
                )
            )
            continue

        # Case 2: Tracking source unavailable -> fallback to booking (ETD/ATD + transit_time_days)
        sailing_dt = _naive_utc(booking.atd or booking.etd)
        transit_days = (
            booking.transit_time_days
            if (booking.transit_time_days is not None and booking.transit_time_days > 0)
            else (booking.total_transit_days or 0)
        )
        if sailing_dt is not None and transit_days > 0 and (
            old_eta is None or old_source == ETA_SOURCE_ESTIMATED
        ):
            derived_eta = sailing_dt + timedelta(days=int(transit_days))
            if old_eta is not None and _minute_key(old_eta) == _minute_key(derived_eta) and old_source == ETA_SOURCE_ESTIMATED:
                unchanged_count += 1
                results.append(
                    EtaSchedulerBookingResult(
                        booking_id=booking.booking_id,
                        booking_code=booking.booking_code,
                        action="unchanged",
                        old_eta=old_eta,
                        new_eta=derived_eta,
                        eta_source=ETA_SOURCE_ESTIMATED,
                        delta_days=0.0,
                    )
                )
                continue

            delta_days = (
                round(abs((derived_eta - old_eta).total_seconds()) / 86400.0, 2)
                if old_eta is not None
                else 0.0
            )
            _apply_new_eta_to_booking(
                booking,
                import_file,
                new_eta=derived_eta,
                eta_source=ETA_SOURCE_ESTIMATED,
                now_naive=now_naive,
                actor=actor,
                db=db,
            )
            _record_eta_change_logs(
                db,
                booking=booking,
                old_eta=old_eta,
                new_eta=derived_eta,
                old_source=old_source,
                booking_source=ETA_SOURCE_ESTIMATED,
                log_source=ETA_SOURCE_ESTIMATED,
                location=booking.pod_name,
                now_naive=now_naive,
                actor=actor,
                remarks="Tracking source unavailable; ETA derived from booking sailing date + transit_time_days",
            )
            alert_sent = False
            if old_eta is not None and delta_days > threshold_days:
                alert_sent = _emit_eta_alert_notification(
                    db,
                    booking=booking,
                    import_file=import_file,
                    old_eta=old_eta,
                    new_eta=derived_eta,
                    delta_days=delta_days,
                    threshold_days=threshold_days,
                    eta_source=ETA_SOURCE_ESTIMATED,
                )
                if alert_sent:
                    alerts_emitted += 1

            db.commit()
            fallback_count += 1
            results.append(
                EtaSchedulerBookingResult(
                    booking_id=booking.booking_id,
                    booking_code=booking.booking_code,
                    action="fallback_estimated",
                    old_eta=old_eta,
                    new_eta=derived_eta,
                    eta_source=ETA_SOURCE_ESTIMATED,
                    delta_days=delta_days,
                    alert_emitted=alert_sent,
                )
            )
            continue

        if old_eta is not None and old_source is None:
            booking.eta_source = ETA_SOURCE_MANUAL
            booking.updated_at = now_naive
            booking.updated_by = actor
            db.commit()

        unchanged_count += 1
        results.append(
            EtaSchedulerBookingResult(
                booking_id=booking.booking_id,
                booking_code=booking.booking_code,
                action="unchanged",
                old_eta=old_eta,
                new_eta=old_eta,
                eta_source=booking.eta_source,
                delta_days=0.0,
                reason="Tracking source unavailable; existing ETA preserved",
            )
        )

    return EtaSchedulerRunResponse(
        checked_count=len(bookings),
        updated_count=updated_count,
        fallback_count=fallback_count,
        unchanged_count=unchanged_count,
        skipped_count=skipped_count,
        alerts_emitted=alerts_emitted,
        threshold_days=threshold_days,
        executed_at=now_naive,
        results=results,
    )


async def eta_scheduler_loop(
    stop_event: asyncio.Event,
    interval_seconds: float = ETA_SCHEDULER_INTERVAL_SECONDS,
) -> None:
    """
    Periodic background loop that executes ``run_eta_tracking_sync`` every 72 hours (3 days).
    Waits first or exits cleanly if ``stop_event`` is set.
    """
    from database.database import SessionLocal

    while not stop_event.is_set():
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval_seconds)
            break
        except asyncio.TimeoutError:
            pass

        if stop_event.is_set():
            break

        def _run_once() -> None:
            db = SessionLocal()
            try:
                summary = run_eta_tracking_sync(db, actor="eta_scheduler_72h")
                logger.info(
                    "3-day ETA scheduler run finished: checked=%d updated=%d fallback=%d unchanged=%d skipped=%d alerts=%d",
                    summary.checked_count,
                    summary.updated_count,
                    summary.fallback_count,
                    summary.unchanged_count,
                    summary.skipped_count,
                    summary.alerts_emitted,
                )
            finally:
                db.close()

        try:
            await asyncio.to_thread(_run_once)
        except Exception as exc:  # noqa: BLE001
            logger.exception("3-day ETA scheduler run failed: %s", exc)
