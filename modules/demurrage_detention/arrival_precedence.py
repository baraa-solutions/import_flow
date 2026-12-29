"""
Shared D07 Demurrage Arrival Date Precedence Helper.

Single source of truth for resolving arrival date and provenance:
1. ATA (confirmed actual arrival from booking or vessel tracking) -> is_estimated=False
2. MANUAL_OVERRIDE (booking manual ETA with non-empty eta_override_reason over tracking ETA) -> is_estimated=True ("متوقع")
3. TRACKING_ETA (latest tracking ETA from vessel tracking / AIS / tracking logs) -> is_estimated=True ("متوقع")
4. MANUAL_ETA (booking.eta or import_file.required_eta) -> is_estimated=True ("متوقع")
5. UNDETERMINED (none available) -> arrival_date=None, is_estimated=None
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session


ARRIVAL_SOURCE_ATA = "ATA"
ARRIVAL_SOURCE_MANUAL_OVERRIDE = "MANUAL_OVERRIDE"
ARRIVAL_SOURCE_TRACKING_ETA = "TRACKING_ETA"
ARRIVAL_SOURCE_MANUAL_ETA = "MANUAL_ETA"
ARRIVAL_SOURCE_UNDETERMINED = "UNDETERMINED"

VALID_ARRIVAL_SOURCES = (
    ARRIVAL_SOURCE_ATA,
    ARRIVAL_SOURCE_MANUAL_OVERRIDE,
    ARRIVAL_SOURCE_TRACKING_ETA,
    ARRIVAL_SOURCE_MANUAL_ETA,
    ARRIVAL_SOURCE_UNDETERMINED,
)

TRACKING_ETA_SOURCES = frozenset({"TRACKING", "AIS_LIVE", "VESSEL_TRACKING", "AIS"})
ESTIMATED_TAG_AR = "متوقع"
ESTIMATED_TAG_EN = "ESTIMATED"


def _naive_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if isinstance(dt, datetime) and dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def _as_date(val: Any) -> Optional[date]:
    if val is None:
        return None
    if isinstance(val, datetime):
        return _naive_utc(val).date()
    if isinstance(val, date):
        return val
    return None


@dataclass(frozen=True)
class ResolvedArrivalDate:
    arrival_date: Optional[date]
    source: str
    is_estimated: Optional[bool]
    estimated_tag_ar: Optional[str] = None
    estimated_tag_en: Optional[str] = None
    override_reason: Optional[str] = None
    overridden_by: Optional[str] = None
    overridden_at: Optional[datetime] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "arrival_date": self.arrival_date.isoformat() if self.arrival_date else None,
            "source": self.source,
            "is_estimated": self.is_estimated,
            "estimated_tag_ar": self.estimated_tag_ar,
            "estimated_tag_en": self.estimated_tag_en,
            "override_reason": self.override_reason,
            "overridden_by": self.overridden_by,
            "overridden_at": self.overridden_at.isoformat() if self.overridden_at else None,
        }


def get_latest_tracking_eta_from_db(
    db: Session,
    *,
    booking_id: Optional[int] = None,
    import_file_id: Optional[int] = None,
) -> Optional[Dict[str, Any]]:
    """
    Pure DB lookup (no external HTTP calls) for the latest vessel/tracking ETA and actual arrival.
    Checks ``ShipmentVesselTracking``, ``VesselPositionLog``, and ``ShipmentEtaTrackingLog``.
    """
    from modules.freight_booking.model import ShipmentEtaTrackingLog
    from modules.vessel_tracking.model import ShipmentVesselTracking, VesselPositionLog

    vt = None
    if booking_id is not None:
        vt = (
            db.query(ShipmentVesselTracking)
            .filter(
                ShipmentVesselTracking.booking_id == booking_id,
                ShipmentVesselTracking.is_active == True,
            )
            .order_by(ShipmentVesselTracking.tracking_id.desc())
            .first()
        )
    if vt is None and import_file_id is not None:
        vt = (
            db.query(ShipmentVesselTracking)
            .filter(
                ShipmentVesselTracking.import_file_id == import_file_id,
                ShipmentVesselTracking.is_active == True,
            )
            .order_by(ShipmentVesselTracking.tracking_id.desc())
            .first()
        )

    actual_arrival: Optional[datetime] = None
    vt_eta: Optional[datetime] = None
    vt_ts: Optional[datetime] = None
    if vt is not None:
        if vt.actual_arrival is not None:
            actual_arrival = _naive_utc(vt.actual_arrival)
        latest_pos = (
            db.query(VesselPositionLog)
            .filter(VesselPositionLog.vessel_id == vt.vessel_id)
            .order_by(VesselPositionLog.position_id.desc())
            .first()
        )
        if latest_pos and latest_pos.eta_predicted is not None:
            pos_ts = _naive_utc(latest_pos.created_at or latest_pos.timestamp)
            trk_ts = _naive_utc(vt.updated_at or vt.created_at)
            pos_eta = _naive_utc(latest_pos.eta_predicted)
            trk_eta = _naive_utc(vt.estimated_arrival)
            if trk_eta is None or trk_eta == pos_eta or (pos_ts and trk_ts and pos_ts >= trk_ts):
                vt_eta = pos_eta
                vt_ts = pos_ts
            else:
                vt_eta = trk_eta
                vt_ts = trk_ts
        elif vt.estimated_arrival is not None:
            vt_eta = _naive_utc(vt.estimated_arrival)
            vt_ts = _naive_utc(vt.updated_at or vt.created_at)

    log_q = db.query(ShipmentEtaTrackingLog)
    if booking_id is not None and import_file_id is not None:
        log_q = log_q.filter(
            (ShipmentEtaTrackingLog.booking_id == booking_id)
            | (ShipmentEtaTrackingLog.import_file_id == import_file_id)
        )
    elif booking_id is not None:
        log_q = log_q.filter(ShipmentEtaTrackingLog.booking_id == booking_id)
    elif import_file_id is not None:
        log_q = log_q.filter(ShipmentEtaTrackingLog.import_file_id == import_file_id)
    else:
        log_q = None

    log_eta: Optional[datetime] = None
    log_ts: Optional[datetime] = None
    if log_q is not None:
        logs = (
            log_q.order_by(
                ShipmentEtaTrackingLog.tracking_date.desc(),
                ShipmentEtaTrackingLog.log_id.desc(),
            )
            .all()
        )
        for row in logs:
            if row.is_ata_confirmed and row.confirmed_ata is not None and actual_arrival is None:
                actual_arrival = _naive_utc(row.confirmed_ata)
            src = (row.eta_source or "").strip().upper()
            if log_eta is None and src in TRACKING_ETA_SOURCES and row.current_eta is not None:
                log_eta = _naive_utc(row.current_eta)
                log_ts = _naive_utc(row.tracking_date or row.created_at)

    chosen_eta: Optional[datetime] = None
    if vt_eta is not None and log_eta is not None:
        if log_ts and vt_ts and log_ts > vt_ts:
            chosen_eta = log_eta
        else:
            chosen_eta = vt_eta
    else:
        chosen_eta = vt_eta or log_eta

    if actual_arrival is None and chosen_eta is None:
        return None
    return {
        "actual_arrival": actual_arrival,
        "eta": chosen_eta,
    }


def resolve_demurrage_arrival_date(
    db: Session,
    import_file_id: Optional[int],
    booking: Any = None,
    tracking: Any = None,
) -> ResolvedArrivalDate:
    """
    Resolve arrival date for demurrage tracking using strict D07 precedence:
      ATA > MANUAL_OVERRIDE (over tracking) > TRACKING_ETA > MANUAL_ETA > UNDETERMINED.
    """
    from modules.freight_booking.model import ShipmentBooking
    from modules.import_files.model import ImportFile

    if booking is None and import_file_id is not None:
        booking = (
            db.query(ShipmentBooking)
            .filter(
                ShipmentBooking.import_file_id == import_file_id,
                ShipmentBooking.is_active == True,
            )
            .order_by(ShipmentBooking.booking_id.desc())
            .first()
        )

    imp_file = None
    if import_file_id is not None:
        imp_file = (
            db.query(ImportFile)
            .filter(ImportFile.import_file_id == import_file_id, ImportFile.is_active == True)
            .first()
        )

    booking_id = booking.booking_id if booking is not None else None
    tracking_info = get_latest_tracking_eta_from_db(
        db,
        booking_id=booking_id,
        import_file_id=import_file_id,
    )
    vt_actual = tracking_info.get("actual_arrival") if tracking_info else None
    tracking_eta = tracking_info.get("eta") if tracking_info else None

    # 1. ATA (strictly confirmed actual arrival from booking or vessel tracking)
    if booking is not None and booking.ata is not None and bool(booking.is_ata_confirmed):
        return ResolvedArrivalDate(
            arrival_date=_as_date(booking.ata),
            source=ARRIVAL_SOURCE_ATA,
            is_estimated=False,
        )
    if vt_actual is not None:
        return ResolvedArrivalDate(
            arrival_date=_as_date(vt_actual),
            source=ARRIVAL_SOURCE_ATA,
            is_estimated=False,
        )

    # 2. MANUAL_OVERRIDE (manual ETA with non-empty reason takes priority over tracking ETA)
    override_reason = ((booking.eta_override_reason or "").strip() if booking is not None else "")
    booking_eta_source = ((booking.eta_source or "").strip().upper() if booking is not None else "")
    if (
        tracking_eta is not None
        and booking is not None
        and booking_eta_source == "MANUAL"
        and bool(override_reason)
        and booking.eta is not None
    ):
        return ResolvedArrivalDate(
            arrival_date=_as_date(booking.eta),
            source=ARRIVAL_SOURCE_MANUAL_OVERRIDE,
            is_estimated=True,
            estimated_tag_ar=ESTIMATED_TAG_AR,
            estimated_tag_en=ESTIMATED_TAG_EN,
            override_reason=override_reason,
            overridden_by=booking.updated_by,
            overridden_at=_naive_utc(booking.updated_at),
        )

    # 3. TRACKING_ETA (latest tracking ETA from vessel tracking / AIS / tracking logs)
    if tracking_eta is not None:
        return ResolvedArrivalDate(
            arrival_date=_as_date(tracking_eta),
            source=ARRIVAL_SOURCE_TRACKING_ETA,
            is_estimated=True,
            estimated_tag_ar=ESTIMATED_TAG_AR,
            estimated_tag_en=ESTIMATED_TAG_EN,
        )

    # 4. MANUAL_ETA (unconfirmed booking.ata, booking.eta, or import_file.required_eta)
    if booking is not None and booking.ata is not None and not bool(booking.is_ata_confirmed):
        return ResolvedArrivalDate(
            arrival_date=_as_date(booking.ata),
            source=ARRIVAL_SOURCE_MANUAL_ETA,
            is_estimated=True,
            estimated_tag_ar=ESTIMATED_TAG_AR,
            estimated_tag_en=ESTIMATED_TAG_EN,
        )
    if booking is not None and booking.eta is not None:
        return ResolvedArrivalDate(
            arrival_date=_as_date(booking.eta),
            source=ARRIVAL_SOURCE_MANUAL_ETA,
            is_estimated=True,
            estimated_tag_ar=ESTIMATED_TAG_AR,
            estimated_tag_en=ESTIMATED_TAG_EN,
            override_reason=override_reason or None,
            overridden_by=booking.updated_by if override_reason else None,
            overridden_at=_naive_utc(booking.updated_at) if override_reason else None,
        )
    if imp_file is not None and imp_file.required_eta is not None:
        return ResolvedArrivalDate(
            arrival_date=_as_date(imp_file.required_eta),
            source=ARRIVAL_SOURCE_MANUAL_ETA,
            is_estimated=True,
            estimated_tag_ar=ESTIMATED_TAG_AR,
            estimated_tag_en=ESTIMATED_TAG_EN,
        )

    # 5. UNDETERMINED
    return ResolvedArrivalDate(
        arrival_date=None,
        source=ARRIVAL_SOURCE_UNDETERMINED,
        is_estimated=None,
    )
