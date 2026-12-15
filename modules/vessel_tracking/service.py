import logging
logger = logging.getLogger(__name__)
import math
import uuid
import urllib.parse
from datetime import datetime, timezone, timedelta
from typing import List, Optional, Tuple, Dict, Any

from sqlalchemy.orm import Session

from modules.vessel_tracking.model import Vessel, VesselPositionLog, ShipmentVesselTracking
from modules.vessel_tracking.repository import VesselTrackingRepository
from modules.vessel_tracking.schemas import (
    VesselCreate,
    VesselPositionCreate,
    ShipmentTrackingCreate,
    ShipmentTrackingResponse,
    LiveRadarOverviewResponse,
    RecordFollowUpRequest,
    SiteDeliveryBreakdown,
)
from modules.vessel_tracking.validators import (
    clean_imo_number,
    validate_imo_checksum,
    validate_coordinates,
    validate_navigational_speed,
)
from modules.import_files.model import ImportFile
from modules.freight_booking.model import ShipmentBooking
from modules.customs_clearance.model import CustomsClearanceRecord
from modules.customs_clearance import repository as customs_repo
from modules.demurrage_detention.model import DemurrageTracking
from modules.smart_tasks.model import SmartTask
from modules.notifications.model import SystemNotification
from modules.shipment_updates.model import ShipmentUpdateLog
from modules.common.file_tracking import set_file_tracking
from modules.common.secrets_config import sanitize_log_message
from modules.common.system_messages import msg
from modules.common.errors import best_effort
from modules.integrations.nafeza_client import (
    ExternalTrackingInterface,
    get_external_tracking_client,
    get_external_tracking_mode,
    get_tracking_integration_status,
)


# Reference port coordinates (Lat, Lon)
MAJOR_PORT_COORDINATES = {
    "CNSHA": (31.2304, 121.4737),  # Shanghai
    "CNNGB": (29.8683, 121.5440),  # Ningbo
    "SGSIN": (1.3521, 103.8198),   # Singapore
    "ITGOA": (44.4056, 8.9463),    # Genoa
    "DEHAM": (53.5511, 9.9937),    # Hamburg
    "EGALY": (31.2001, 29.9187),   # Alexandria
    "EGEDK": (31.1350, 29.8050),   # Dekheila
    "EGPSD": (31.2653, 32.3019),   # Port Said
    "EGDAM": (31.4165, 31.8133),   # Damietta
    "EGSUZ": (29.9668, 32.5498),   # Sokhna / Suez
}

# Site Delivery Breakdown Constants
BANK_FORM4_DAYS: int = 5
CUSTOMS_CLEARANCE_DAYS: int = 7
INLAND_TRANSPORT_DAYS: int = 1
TOTAL_SITE_BUFFER_DAYS: int = 13  # 5 + 7 + 1


def haversine_distance_nm(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculates geodesic distance between two points on Earth in Nautical Miles."""
    R_NM = 3440.065  # Earth's mean radius in Nautical Miles
    d_lat = math.radians(lat2 - lat1)
    d_lon = math.radians(lon2 - lon1)
    a = (
        math.sin(d_lat / 2.0) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(d_lon / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return round(R_NM * c, 1)


def calculate_bearing_degrees(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculates initial navigational compass bearing from point 1 to point 2."""
    lat1_r, lat2_r = math.radians(lat1), math.radians(lat2)
    d_lon_r = math.radians(lon2 - lon1)
    y = math.sin(d_lon_r) * math.cos(lat2_r)
    x = math.cos(lat1_r) * math.sin(lat2_r) - math.sin(lat1_r) * math.cos(lat2_r) * math.cos(d_lon_r)
    initial_bearing = math.degrees(math.atan2(y, x))
    return round((initial_bearing + 360.0) % 360.0, 1)


def _to_naive_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def generate_carrier_deep_link(carrier_name: Optional[str], tracking_ref: Optional[str]) -> Optional[str]:
    """
    Generates direct tracking deep links for major ocean container shipping lines:
      - Maersk: https://www.maersk.com/tracking/{ref}
      - MSC: https://www.msc.com/en/track-a-shipment?trackingNumber={ref}
      - CMA CGM: https://www.cma-cgm.com/ebusiness/tracking/search?SearchBy=BL&Reference={ref}
      - Hapag-Lloyd: https://www.hapag-lloyd.com/en/online-business/track/track-by-booking-solution.html?blno={ref}
      - ONE: https://ecomm.one-line.com/one-ecom/manage-shipment/cargo-tracking?query={ref}
      - COSCO: https://elines.coscoshipping.com/ebusiness/cargoTracking?trackingType=BL&number={ref}
      - Evergreen: https://ct.shipmentlink.com/servlet/TTrnS_Seach?ct_no={ref}
      - Generic fallback: Search URL or None.
    """
    if not tracking_ref:
        return None
    ref = str(tracking_ref).strip()
    if not ref:
        return None
    ref_enc = urllib.parse.quote(ref)

    c = (carrier_name or "").strip().upper()

    if "MAERSK" in c or "SEALAND" in c or "SAFMARINE" in c:
        return f"https://www.maersk.com/tracking/{ref_enc}"

    if "MSC" in c or "MEDITERRANEAN" in c:
        return f"https://www.msc.com/en/track-a-shipment?trackingNumber={ref_enc}"

    if "CMA" in c or "CGM" in c or "ANL" in c or "APL" in c:
        return f"https://www.cma-cgm.com/ebusiness/tracking/search?SearchBy=BL&Reference={ref_enc}"

    if "HAPAG" in c or "LLOYD" in c:
        return f"https://www.hapag-lloyd.com/en/online-business/track/track-by-booking-solution.html?blno={ref_enc}"

    if c in ("ONE", "ONE LINE", "ONE-LINE", "OCEAN NETWORK EXPRESS") or "OCEAN NETWORK EXPRESS" in c or c.startswith("ONE "):
        return f"https://ecomm.one-line.com/one-ecom/manage-shipment/cargo-tracking?query={ref_enc}"

    if "COSCO" in c:
        return f"https://elines.coscoshipping.com/ebusiness/cargoTracking?trackingType=BL&number={ref_enc}"

    if "EVERGREEN" in c or c == "EMC":
        return f"https://ct.shipmentlink.com/servlet/TTrnS_Seach?ct_no={ref_enc}"

    if c:
        q = urllib.parse.quote(f"{carrier_name} tracking {ref}")
        return f"https://www.google.com/search?q={q}"

    return None


def compute_72h_sla_status(
    last_follow_up_at: Optional[datetime],
    now: Optional[datetime] = None,
) -> Tuple[str, str, float]:
    """
    Computes Pragmatic 72-Hour Periodic Review SLA Status.
    Returns (status, badge, hours_since_follow_up):
      - OVERDUE (🔴): last_follow_up_at is None or now - last_follow_up_at > 72 hours
      - DUE_TODAY (🟡): 48 <= (now - last_follow_up_at).total_seconds() / 3600 <= 72
      - UP_TO_DATE (🟢): now - last_follow_up_at < 48 hours
    """
    if now is None:
        now = datetime.now(timezone.utc)

    if last_follow_up_at is None:
        return "OVERDUE", "🔴", float("inf")

    now_naive = _to_naive_utc(now)
    follow_naive = _to_naive_utc(last_follow_up_at)

    diff_sec = (now_naive - follow_naive).total_seconds()
    hours = diff_sec / 3600.0

    if hours > 72.0:
        return "OVERDUE", "🔴", round(hours, 2)
    elif hours >= 48.0:
        return "DUE_TODAY", "🟡", round(hours, 2)
    else:
        return "UP_TO_DATE", "🟢", round(max(0.0, hours), 2)


def calculate_site_delivery_arrival(
    estimated_arrival: Optional[datetime],
) -> Tuple[Optional[datetime], Dict[str, Any]]:
    """
    Egyptian Site Delivery Formula:
    Estimated On-Site Arrival Date = POD ETA + 5 (Form 4) + 7 (Customs Clearance) + 1 (Inland Transport) = POD ETA + 13 days.
    """
    breakdown = {
        "bank_form4_days": BANK_FORM4_DAYS,
        "customs_clearance_days": CUSTOMS_CLEARANCE_DAYS,
        "inland_transport_days": INLAND_TRANSPORT_DAYS,
        "total_buffer_days": TOTAL_SITE_BUFFER_DAYS,
        "formula": "POD ETA + 5 (Form 4) + 7 (Customs Clearance) + 1 (Inland Transport) = POD ETA + 13 days",
    }
    if not estimated_arrival:
        return None, breakdown

    naive_eta = _to_naive_utc(estimated_arrival)
    site_arrival = naive_eta + timedelta(days=TOTAL_SITE_BUFFER_DAYS)
    return site_arrival, breakdown


class VesselTrackingService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = VesselTrackingRepository(db)

    # ── Master Vessel Management ────────────────────────────────────────────
    def register_or_get_vessel(self, payload: VesselCreate, user: str = "System") -> Vessel:
        if payload.imo_number:
            cleaned = clean_imo_number(payload.imo_number)
            if not cleaned or not validate_imo_checksum(cleaned):
                raise ValueError(f"Invalid IMO checksum for IMO number: {payload.imo_number}")
            payload.imo_number = cleaned
        return self.repo.get_or_create_vessel(payload, user=user)

    # ── Ingest AIS Position ──────────────────────────────────────────────────
    def record_vessel_telemetry(self, payload: VesselPositionCreate) -> VesselPositionLog:
        is_coord_valid, coord_err = validate_coordinates(payload.latitude, payload.longitude)
        if not is_coord_valid:
            raise ValueError(coord_err)

        is_speed_valid, speed_err = validate_navigational_speed(payload.speed_knots)
        if not is_speed_valid:
            raise ValueError(speed_err)

        # Compute remaining distance if destination port is known
        if payload.destination_port_code and payload.destination_port_code in MAJOR_PORT_COORDINATES:
            dest_lat, dest_lon = MAJOR_PORT_COORDINATES[payload.destination_port_code]
            payload.distance_remaining_nm = haversine_distance_nm(
                payload.latitude, payload.longitude, dest_lat, dest_lon
            )
            # Estimate dynamic ETA
            if payload.speed_knots > 1.0:
                hours_left = payload.distance_remaining_nm / payload.speed_knots
                payload.eta_predicted = datetime.now(timezone.utc) + timedelta(hours=hours_left)

        return self.repo.record_position(payload)

    # ── Initialize or Retrieve Shipment Tracking ────────────────────────────
    def get_or_initialize_tracking_for_file(
        self, import_file_id: int, user: str = "System"
    ) -> Optional[ShipmentTrackingResponse]:
        tracking = self.repo.get_tracking_by_file_id(import_file_id)
        if not tracking:
            # Check if import file and booking exist
            import_file = self.db.query(ImportFile).filter(ImportFile.import_file_id == import_file_id).first()
            if not import_file:
                return None

            booking = (
                self.db.query(ShipmentBooking)
                .filter(ShipmentBooking.import_file_id == import_file_id, ShipmentBooking.is_active == True)
                .first()
            )

            # Auto-seed standard vessel and route if available
            vessel_name = (booking.vessel_name if booking and booking.vessel_name else None) or "CMA CGM ANTOINE"
            shipping_line = (booking.shipping_line_name if booking else None) or "CMA CGM"
            pol_code = "CNSHA"
            pol_name = (booking.pol_name if booking and booking.pol_name else "Shanghai, China")
            pod_code = "EGALY"
            pod_name = (booking.pod_name if booking and booking.pod_name else "Alexandria Port, Egypt")

            vessel = self.repo.get_or_create_vessel(
                VesselCreate(
                    vessel_name=vessel_name,
                    imo_number="9776432",
                    mmsi_number="228068900",
                    flag_country="France",
                    shipping_line_name=shipping_line,
                    capacity_teu=14414,
                ),
                user=user,
            )

            # Seed initial position in Mediterranean approaching Alexandria
            now = datetime.now(timezone.utc)
            init_lat, init_lon = 33.5000, 26.8000
            dest_lat, dest_lon = MAJOR_PORT_COORDINATES.get(pod_code, (31.2001, 29.9187))
            dist_nm = haversine_distance_nm(init_lat, init_lon, dest_lat, dest_lon)
            speed = 15.2
            course = calculate_bearing_degrees(init_lat, init_lon, dest_lat, dest_lon)
            hours_rem = dist_nm / speed
            est_eta = now + timedelta(hours=hours_rem)

            self.repo.record_position(
                VesselPositionCreate(
                    vessel_id=vessel.vessel_id,
                    latitude=init_lat,
                    longitude=init_lon,
                    speed_knots=speed,
                    course_degrees=course,
                    heading_degrees=course,
                    nav_status="Underway Using Engine",
                    current_zone="Eastern Mediterranean Basin",
                    destination_port_code=pod_code,
                    distance_remaining_nm=dist_nm,
                    eta_predicted=est_eta,
                )
            )

            # Build default waypoints
            waypoints = [
                {"name": "Shanghai Port (POL)", "latitude": 31.23, "longitude": 121.47, "passed": True},
                {"name": "Malacca Strait", "latitude": 2.50, "longitude": 101.50, "passed": True},
                {"name": "Bab el Mandeb Strait", "latitude": 12.58, "longitude": 43.33, "passed": True},
                {"name": "Suez Canal Transit", "latitude": 29.96, "longitude": 32.55, "passed": True},
                {"name": "Alexandria Approaches", "latitude": 31.50, "longitude": 29.50, "passed": False},
                {"name": "Alexandria Container Terminal (POD)", "latitude": 31.20, "longitude": 29.91, "passed": False},
            ]

            sched_dept = (booking.etd if booking and booking.etd else (now - timedelta(days=18)))
            sched_arr = (booking.eta if booking and booking.eta else (now + timedelta(days=2)))

            tracking = self.repo.create_or_update_tracking(
                ShipmentTrackingCreate(
                    import_file_id=import_file_id,
                    booking_id=booking.booking_id if booking else None,
                    vessel_id=vessel.vessel_id,
                    voyage_number=(booking.voyage_number if booking else None) or "0MEH4W1MA",
                    pol_port_code=pol_code,
                    pol_port_name=pol_name,
                    pod_port_code=pod_code,
                    pod_port_name=pod_name,
                    scheduled_departure=sched_dept,
                    actual_departure=sched_dept,
                    scheduled_arrival=sched_arr,
                    estimated_arrival=est_eta,
                    tracking_milestone="In Transit (Ocean)",
                    route_waypoints=waypoints,
                ),
                voyage_progress_pct=88.5,
                delay_hours=max(0.0, round((_to_naive_utc(est_eta) - _to_naive_utc(sched_arr)).total_seconds() / 3600.0, 1)) if sched_arr and est_eta else 0.0,
                delay_severity="ON_TIME",
                user=user,
            )

            # Initialize 72h SLA, site delivery, and container timeline
            now_naive = _to_naive_utc(now)
            site_arrival, _ = calculate_site_delivery_arrival(tracking.estimated_arrival)
            bl_ref = (booking.bill_of_lading_no if booking else None) or tracking.tracking_code
            deep_link = generate_carrier_deep_link(shipping_line, bl_ref)

            iso = "40' HIGH CUBE"
            if booking and booking.containers_data and isinstance(booking.containers_data, list) and booking.containers_data:
                c0 = booking.containers_data[0]
                if isinstance(c0, dict) and c0.get("container_type"):
                    iso = c0["container_type"]

            tracking.estimated_site_arrival = site_arrival
            tracking.last_follow_up_at = now_naive
            tracking.next_follow_up_due = now_naive + timedelta(hours=72)
            tracking.current_location_status = "In Transit (Ocean)"
            tracking.equipment_handling_facility = pod_name
            tracking.latest_move = pol_name
            tracking.iso_type = iso
            tracking.carrier_deep_link = deep_link
            tracking.timeline_events = [
                {
                    "date": _to_naive_utc(sched_dept).strftime("%Y-%m-%d %H:%M:%S") if sched_dept else now_naive.strftime("%Y-%m-%d %H:%M:%S"),
                    "location": pol_name,
                    "description": "Departed Port of Loading (POL)",
                    "vessel_voyage": tracking.voyage_number,
                    "handling_facility": pol_name,
                }
            ]
            self.db.commit()
            self.db.refresh(tracking)
        else:
            # Backfill estimated_site_arrival or carrier_deep_link if not present
            dirty = False
            if tracking.estimated_arrival and not tracking.estimated_site_arrival:
                tracking.estimated_site_arrival, _ = calculate_site_delivery_arrival(tracking.estimated_arrival)
                dirty = True
            if not tracking.carrier_deep_link:
                vessel = self.repo.get_vessel_by_id(tracking.vessel_id)
                carrier = vessel.shipping_line_name if vessel else "Ocean Carrier"
                tracking.carrier_deep_link = generate_carrier_deep_link(carrier, tracking.tracking_code)
                dirty = True
            if dirty:
                self.db.commit()
                self.db.refresh(tracking)

        return self._build_tracking_response(tracking)

    # ── Simulation & Telemetry Step ─────────────────────────────────────────
    def simulate_vessel_step(self, import_file_id: int, hours_advance: float = 4.0) -> ShipmentTrackingResponse:
        """
        Advances the vessel position along its vector towards POD,
        updating distance remaining, ETA, progress %, and milestones.
        """
        tracking = self.repo.get_tracking_by_file_id(import_file_id)
        if not tracking:
            raise ValueError(f"Tracking session for import_file_id {import_file_id} not found.")

        vessel_id = tracking.vessel_id
        latest_pos = self.repo.get_latest_position(vessel_id)
        dest_lat, dest_lon = MAJOR_PORT_COORDINATES.get(tracking.pod_port_code, (31.2001, 29.9187))

        cur_lat = latest_pos.latitude if latest_pos else 33.5
        cur_lon = latest_pos.longitude if latest_pos else 26.8
        speed = latest_pos.speed_knots if latest_pos else 15.0

        current_dist = haversine_distance_nm(cur_lat, cur_lon, dest_lat, dest_lon)
        dist_traveled = speed * hours_advance

        if current_dist <= dist_traveled or current_dist <= 5.0:
            # Vessel arrived at POD
            new_lat, new_lon = dest_lat, dest_lon
            new_dist = 0.0
            new_milestone = "In Port / Berthed"
            nav_status = "Moored"
            progress_pct = 100.0
            if not tracking.actual_arrival:
                now_utc = datetime.now(timezone.utc)
                return self.confirm_vessel_port_arrival(import_file_id, actual_arrival_date=now_utc, user="Simulation")
        else:
            # Interpolate towards POD
            fraction = dist_traveled / max(current_dist, 1.0)
            new_lat = cur_lat + (dest_lat - cur_lat) * fraction
            new_lon = cur_lon + (dest_lon - cur_lon) * fraction
            new_dist = haversine_distance_nm(new_lat, new_lon, dest_lat, dest_lon)
            new_milestone = "Approaching Port" if new_dist < 40.0 else "In Transit"
            nav_status = "Underway Using Engine"
            # Calculate progress (approx based on assumed total 6000 NM voyage)
            progress_pct = min(99.0, round(tracking.voyage_progress_pct + (fraction * 10.0), 1))

        course = calculate_bearing_degrees(new_lat, new_lon, dest_lat, dest_lon)
        hours_remaining = new_dist / max(speed, 1.0)
        now = datetime.now(timezone.utc)
        predicted_eta = now + timedelta(hours=hours_remaining)

        # Log new position
        self.repo.record_position(
            VesselPositionCreate(
                vessel_id=vessel_id,
                latitude=round(new_lat, 4),
                longitude=round(new_lon, 4),
                speed_knots=speed,
                course_degrees=course,
                heading_degrees=course,
                nav_status=nav_status,
                current_zone="Egyptian Territorial Waters" if new_dist < 30.0 else "Eastern Mediterranean",
                destination_port_code=tracking.pod_port_code,
                distance_remaining_nm=new_dist,
                eta_predicted=predicted_eta,
                source="SIMULATED",
            )
        )

        # Update Tracking Session
        delay_hrs = 0.0
        if tracking.scheduled_arrival:
            sched_naive = _to_naive_utc(tracking.scheduled_arrival)
            pred_naive = _to_naive_utc(predicted_eta)
            if sched_naive and pred_naive:
                diff_sec = (pred_naive - sched_naive).total_seconds()
                delay_hrs = round(max(0.0, diff_sec / 3600.0), 1)

        severity = "ON_TIME"
        if delay_hrs > 48.0:
            severity = "CRITICAL_DELAY"
        elif delay_hrs > 4.0:
            severity = "MINOR_DELAY"

        tracking.estimated_arrival = predicted_eta
        tracking.voyage_progress_pct = progress_pct
        tracking.tracking_milestone = new_milestone
        tracking.current_location_status = new_milestone
        tracking.latest_move = f"{new_lat:.2f}, {new_lon:.2f}"
        tracking.delay_hours = delay_hrs
        tracking.delay_severity = severity
        tracking.last_polled_at = now

        # Update estimated site arrival as well
        site_arrival, _ = calculate_site_delivery_arrival(predicted_eta)
        tracking.estimated_site_arrival = site_arrival

        self.db.commit()
        self.db.refresh(tracking)

        return self._build_tracking_response(tracking)

    # ── Notification Helper for ETA Updates ─────────────────────────────────
    def _create_site_eta_change_notification(
        self,
        file_obj: ImportFile,
        tracking: ShipmentVesselTracking,
        old_eta: Optional[datetime],
        new_eta: datetime,
        new_site_arrival: datetime,
        user: str = "System",
    ) -> Optional[SystemNotification]:
        def _job():
            old_str = old_eta.strftime("%Y-%m-%d") if old_eta else "Not Set"
            new_str = new_eta.strftime("%Y-%m-%d")
            site_str = new_site_arrival.strftime("%Y-%m-%d")
            vessel_name = tracking.vessel.vessel_name if tracking.vessel else "Ocean Vessel"
            notif = SystemNotification(
                title=f"ETA Update: Site Delivery Scheduled for {site_str} - {file_obj.import_file_code}",
                message=(
                    f"Vessel {vessel_name} POD ETA updated from {old_str} to {new_str}. "
                    f"Estimated On-Site Arrival: {site_str} (+13 days buffer: 5d Form 4, 7d Customs Clearance, 1d Inland Transport)."
                ),
                severity="WARNING" if old_eta and new_eta > old_eta else "INFO",
                category="VESSEL_TRACKING",
                entity_type="ImportFile",
                entity_id=file_obj.import_file_id,
                target_role="ALL",
                is_read=False,
                msg_code="LOG_SITE_DELIVERY_ETA_CHANGED",
                msg_params={
                    "import_file_code": file_obj.import_file_code,
                    "old_eta": old_str,
                    "new_eta": new_str,
                    "site_arrival": site_str,
                    "total_buffer_days": TOTAL_SITE_BUFFER_DAYS,
                },
            )
            self.db.add(notif)
            self.db.commit()
            return notif

        return best_effort(self.db, _job, "create_site_eta_change_notification")

    # ── Record Follow-up Action ──────────────────────────────────────────────
    def record_follow_up(
        self,
        payload: RecordFollowUpRequest,
        user: str = "System",
    ) -> ShipmentTrackingResponse:
        """
        Records a periodic 72h review follow-up for a shipment tracking session,
        updating timestamps, location, facility, timeline events, and recalculating site delivery arrival.
        """
        tracking = self.repo.get_tracking_by_file_id(payload.import_file_id)
        if not tracking:
            self.get_or_initialize_tracking_for_file(payload.import_file_id, user=user)
            tracking = self.repo.get_tracking_by_file_id(payload.import_file_id)
            if not tracking:
                raise ValueError(f"No tracking session found for import file #{payload.import_file_id}")

        file_obj = self.db.query(ImportFile).filter(ImportFile.import_file_id == payload.import_file_id).first()
        now = datetime.now(timezone.utc)
        naive_now = _to_naive_utc(now)

        # 1. Update 72h SLA timestamps
        tracking.last_follow_up_at = naive_now
        tracking.next_follow_up_due = naive_now + timedelta(hours=72)

        # 2. Update status and facility fields
        if payload.current_location_status:
            tracking.current_location_status = payload.current_location_status
        if payload.equipment_handling_facility:
            tracking.equipment_handling_facility = payload.equipment_handling_facility
        if payload.latest_move:
            tracking.latest_move = payload.latest_move
        if payload.iso_type:
            tracking.iso_type = payload.iso_type
        if payload.carrier_deep_link:
            tracking.carrier_deep_link = payload.carrier_deep_link
        if payload.remarks:
            tracking.notes = ((tracking.notes + " | ") if tracking.notes else "") + payload.remarks

        # 3. Recalculate ETA and Site Delivery Arrival
        if payload.new_eta:
            old_eta = tracking.estimated_arrival
            new_eta_naive = _to_naive_utc(payload.new_eta)
            tracking.estimated_arrival = new_eta_naive
            new_site_arrival, _ = calculate_site_delivery_arrival(new_eta_naive)
            tracking.estimated_site_arrival = new_site_arrival

            # Early warning alert notification
            if file_obj and old_eta != new_eta_naive:
                self._create_site_eta_change_notification(
                    file_obj=file_obj,
                    tracking=tracking,
                    old_eta=old_eta,
                    new_eta=new_eta_naive,
                    new_site_arrival=new_site_arrival,
                    user=user,
                )
        elif tracking.estimated_arrival and not tracking.estimated_site_arrival:
            tracking.estimated_site_arrival, _ = calculate_site_delivery_arrival(tracking.estimated_arrival)

        # 4. Append to timeline_events
        events = list(tracking.timeline_events or [])
        if payload.timeline_event:
            ev = dict(payload.timeline_event)
            if not ev.get("date"):
                ev["date"] = naive_now.strftime("%Y-%m-%d %H:%M:%S")
            if not ev.get("location") and payload.latest_move:
                ev["location"] = payload.latest_move
            if not ev.get("handling_facility") and payload.equipment_handling_facility:
                ev["handling_facility"] = payload.equipment_handling_facility
            events.append(ev)
            tracking.timeline_events = events

        tracking.updated_at = naive_now
        tracking.updated_by = user

        # 5. Record automatic Phase 5 ShipmentUpdateLog (zero double-entry)
        file_code = (
            (file_obj.import_file_code or file_obj.custom_file_number)
            if file_obj
            else f"FILE-{payload.import_file_id}"
        )
        ts = int(now.timestamp())
        base_code = f"LOG-FOL-{payload.import_file_id}-{ts}"
        update_code = base_code
        count = 1
        while self.db.query(ShipmentUpdateLog).filter(ShipmentUpdateLog.update_code == update_code).first():
            update_code = f"{base_code}-{count}"
            count += 1

        remarks_suffix = f" | Remarks: {payload.remarks}" if payload.remarks else ""
        note_content = (
            f"Periodic 72h follow-up: Location: {payload.current_location_status or tracking.current_location_status} | "
            f"Facility: {payload.equipment_handling_facility or tracking.equipment_handling_facility or 'N/A'} | "
            f"Updated ETA: {payload.new_eta or tracking.estimated_arrival or 'N/A'}"
            f"{remarks_suffix}"
        )

        update_log = ShipmentUpdateLog(
            update_code=update_code,
            import_file_id=payload.import_file_id,
            import_file_code=file_code,
            update_category="Follow-up & Notes",
            target_phase="Phase 5",
            phase_status="Completed",
            log_date=naive_now.strftime("%Y-%m-%d"),
            note=note_content,
            alert_priority="Normal",
            assigned_user=user or (file_obj.owner if file_obj else "Kamal") or "Kamal",
            created_by=user,
            updated_by=user,
        )
        self.db.add(update_log)

        self.db.commit()
        self.db.refresh(tracking)
        return self._build_tracking_response(tracking)

    # ── 1-Click Confirm On-Schedule ──────────────────────────────────────────
    def confirm_on_schedule(
        self,
        import_file_id: int,
        user: str = "System",
    ) -> ShipmentTrackingResponse:
        """
        1-Click Confirm On-Schedule 72h SLA Pulse:
        Resets the 72h periodic review SLA timer, logs milestone in timeline_events,
        and automatically creates a Phase 5 ShipmentUpdateLog for audit trail.
        """
        file_obj = self.db.query(ImportFile).filter(ImportFile.import_file_id == import_file_id).first()
        if not file_obj:
            raise ValueError(f"Import file #{import_file_id} not found")

        tracking = self.repo.get_tracking_by_file_id(import_file_id)
        if not tracking:
            self.get_or_initialize_tracking_for_file(import_file_id, user=user)
            tracking = self.repo.get_tracking_by_file_id(import_file_id)
            if not tracking:
                raise ValueError(f"No tracking session found for import file #{import_file_id}")

        now = datetime.now(timezone.utc)
        naive_now = _to_naive_utc(now)

        # 1. Reset 72h SLA timer
        tracking.last_follow_up_at = naive_now
        tracking.next_follow_up_due = naive_now + timedelta(hours=72)
        tracking.updated_at = naive_now
        tracking.updated_by = user

        # 2. Append to tracking.timeline_events
        events = list(tracking.timeline_events or [])
        events.append({
            "date": naive_now.strftime("%Y-%m-%d %H:%M:%S"),
            "milestone": "72H_PULSE_ON_SCHEDULE",
            "location": tracking.current_location_status or "In Transit",
            "note": "Periodic 72h review confirmed on-schedule by user",
        })
        tracking.timeline_events = events

        # 3. Record in ShipmentUpdateLog (Phase 5)
        file_code = (
            (file_obj.import_file_code or file_obj.custom_file_number)
            if file_obj
            else f"FILE-{import_file_id}"
        )
        ts = int(now.timestamp())
        base_code = f"LOG-SLA-{import_file_id}-{ts}"
        update_code = base_code
        count = 1
        while self.db.query(ShipmentUpdateLog).filter(ShipmentUpdateLog.update_code == update_code).first():
            update_code = f"{base_code}-{count}"
            count += 1

        update_log = ShipmentUpdateLog(
            update_code=update_code,
            import_file_id=import_file_id,
            import_file_code=file_code,
            update_category="Follow-up & Notes",
            target_phase="Phase 5",
            phase_status="Completed",
            log_date=naive_now.strftime("%Y-%m-%d"),
            note=f"Periodic 72h carrier audit: Vessel on schedule and sailing without delay (POD ETA: {tracking.estimated_arrival or 'N/A'})",
            alert_priority="Normal",
            assigned_user=user or (file_obj.owner if file_obj else "Kamal") or "Kamal",
            created_by=user,
            updated_by=user,
        )
        self.db.add(update_log)

        self.db.commit()
        self.db.refresh(tracking)
        return self._build_tracking_response(tracking)

    # ── Confirm Port Arrival & Automation Bridge ────────────────────────────
    def confirm_vessel_port_arrival(
        self,
        import_file_id: int,
        actual_arrival_date: Optional[datetime] = None,
        user: str = "System",
    ) -> ShipmentTrackingResponse:
        tracking = self.repo.get_tracking_by_file_id(import_file_id)
        if not tracking:
            raise ValueError(f"No active vessel tracking session found for import file #{import_file_id}")

        file_obj = self.db.query(ImportFile).filter(ImportFile.import_file_id == import_file_id).first()
        if not file_obj:
            raise ValueError(f"Import file #{import_file_id} not found")

        arrival_dt = actual_arrival_date or datetime.now(timezone.utc)
        naive_arrival = _to_naive_utc(arrival_dt)
        now = datetime.now(timezone.utc)
        naive_now = _to_naive_utc(now)

        # 1. Update Shipment Vessel Tracking Session
        tracking.actual_arrival = naive_arrival
        tracking.tracking_milestone = "In Port / Berthed"
        tracking.current_location_status = "Berthed at Quay"
        tracking.last_follow_up_at = naive_now
        tracking.next_follow_up_due = naive_now + timedelta(hours=72)
        tracking.voyage_progress_pct = 100.0
        tracking.delay_severity = "ON_TIME"
        if tracking.scheduled_arrival:
            sched_naive = _to_naive_utc(tracking.scheduled_arrival)
            if naive_arrival and sched_naive and naive_arrival > sched_naive:
                diff_sec = (naive_arrival - sched_naive).total_seconds()
                delay_hrs = round(diff_sec / 3600.0, 1)
                tracking.delay_hours = delay_hrs
                if delay_hrs > 48.0:
                    tracking.delay_severity = "CRITICAL_DELAY"
                elif delay_hrs > 4.0:
                    tracking.delay_severity = "MINOR_DELAY"
            else:
                tracking.delay_hours = 0.0

        if tracking.route_waypoints:
            wp_list = list(tracking.route_waypoints)
            for wp in wp_list:
                wp["status"] = "reached"
            tracking.route_waypoints = wp_list

        # Append arrival event to timeline
        events = list(tracking.timeline_events or [])
        arrival_event = {
            "date": naive_arrival.strftime("%Y-%m-%d %H:%M:%S") if naive_arrival else naive_now.strftime("%Y-%m-%d %H:%M:%S"),
            "location": tracking.pod_port_name,
            "description": "Vessel arrived and berthed at destination port quay",
            "vessel_voyage": tracking.voyage_number,
            "handling_facility": tracking.equipment_handling_facility or tracking.pod_port_name,
        }
        events.append(arrival_event)
        tracking.timeline_events = events

        tracking.last_polled_at = now
        tracking.updated_at = now
        tracking.updated_by = user

        # 2. Update Latest Vessel Telemetry Position (Speed = 0, Moored)
        latest_pos = self.repo.get_latest_position(tracking.vessel_id)
        if latest_pos:
            latest_pos.nav_status = "Moored"
            latest_pos.speed_knots = 0.0
            latest_pos.distance_remaining_nm = 0.0
            latest_pos.eta_predicted = naive_arrival

        # 3. Advance ImportFile stage & tracking
        # Arrival is recorded either way; the payment pathway gate (e.g. CAD/LC documents released before
        # Bank Form 4) may hold the file where it is with a pending-milestone next action.
        from modules.import_files.import_file_payment_pathway_service import advance_tracking_or_hold

        advance_tracking_or_hold(
            self.db,
            file_obj,
            step_code="STEP_13",
            phase_id=5,
            next_action=msg("NA_CS_PAY_DELIVERY_ORDER"),
        )
        if hasattr(file_obj, "inland_actual_arrival_date"):
            file_obj.inland_actual_arrival_date = naive_arrival
        if hasattr(file_obj, "delivery_order_status") and not file_obj.delivery_order_status:
            file_obj.delivery_order_status = "PENDING"
        file_obj.updated_at = now
        file_obj.updated_by = user

        # 4. Sync CustomsClearanceRecord (satisfies CHK_PRT_01)
        clr = customs_repo.get_active_clearance_for_file(self.db, import_file_id)
        if not clr:
            clr = CustomsClearanceRecord(
                clearance_code=customs_repo.generate_customs_clearance_code(self.db),
                import_file_id=import_file_id,
                owner=file_obj.owner or user,
                port_arrival_date=naive_arrival,
                delivery_order_status="Pending",
                created_by=user,
                updated_by=user,
            )
            self.db.add(clr)
        else:
            clr.port_arrival_date = naive_arrival
            if not clr.delivery_order_status:
                clr.delivery_order_status = "Pending"
            clr.updated_at = now
            clr.updated_by = user

        # 5. Sync or Auto-Provision DemurrageTracking (discharge_date starts container free time countdown)
        dem = self.db.query(DemurrageTracking).filter(
            DemurrageTracking.import_file_id == import_file_id,
            DemurrageTracking.is_active == True,
        ).first()

        from modules.demurrage_detention import service as dd_service
        from modules.demurrage_detention.schemas import DemurrageTrackingCreate, ContainerItemInput

        arr_date = naive_arrival.date() if naive_arrival else datetime.now(timezone.utc).date()
        if dem:
            dem.discharge_date = arr_date
            if "Auto-synced with Vessel Port Arrival" not in (dem.notes or ""):
                dem.notes = ((dem.notes + " | ") if dem.notes else "") + f"Auto-synced with Vessel Port Arrival: {arr_date}"
            try:
                tariff = dd_service._tracking_tariff(self.db, dem)
                rate = dem.exchange_rate or dd_service._resolve_exchange_rate(self.db, dem.currency or "USD", arr_date)
                dem.exchange_rate = rate
                containers, dem_fx, det_fx, stor_egp = dd_service._recalculate_containers(
                    dem, tariff, rate, dem.gate_out_date, dem.empty_return_date
                )
                dd_service._apply_totals(dem, containers, dem_fx, det_fx, stor_egp, rate)
                dem.status = dd_service._incurred_status(dem_fx, det_fx)
            except Exception as exc:
                logger.exception("Failed to recalculate demurrage tracking on vessel port arrival: %s", exc)
                if dem.status in ("Pending", "Not Started", None, "Free Time Active"):
                    dem.status = "Free Time Active"
            dem.updated_at = now
            dem.updated_by = user
        else:
            # Auto-provision DemurrageTracking if missing
            try:
                booking = self.db.query(ShipmentBooking).filter(
                    ShipmentBooking.import_file_id == import_file_id,
                    ShipmentBooking.is_active == True,
                ).first()
                carrier_name = (
                    (booking.shipping_line_name if booking and booking.shipping_line_name else None)
                    or (tracking.vessel.shipping_line_name if tracking.vessel else None)
                    or "Ocean Carrier"
                )
                bl_no = (booking.bill_of_lading_no if booking and booking.bill_of_lading_no else None) or tracking.tracking_code
                port_name = tracking.pod_port_name or (booking.pod_name if booking else None) or "Alexandria"

                containers_payload = []
                if booking and booking.containers_data and isinstance(booking.containers_data, list):
                    for idx, c in enumerate(booking.containers_data):
                        c_no = c.get("container_no") if isinstance(c, dict) else None
                        c_type = c.get("container_type") if isinstance(c, dict) else "40ft High Cube"
                        containers_payload.append(ContainerItemInput(container_no=c_no or f"CONT-{import_file_id}-{idx+1}", container_type=c_type or "40ft High Cube"))
                if not containers_payload:
                    containers_payload = [ContainerItemInput(container_no=f"CONT-{import_file_id}-01", container_type="40ft High Cube")]

                rate = None
                try:
                    rate = dd_service._resolve_exchange_rate(self.db, "USD", arr_date)
                except Exception as exc:
                    logger.warning("Could not resolve USD exchange rate on %s: %s", arr_date, exc)

                req_create = DemurrageTrackingCreate(
                    import_file_id=import_file_id,
                    carrier_name=carrier_name,
                    bill_of_lading_no=bl_no,
                    port_name=port_name,
                    discharge_date=arr_date,
                    exchange_rate=rate,
                    containers=containers_payload,
                    notes=f"Auto-created on vessel port arrival: {arr_date}",
                )
                dem = dd_service.create_demurrage_tracking_service(self.db, req_create, user=user)
            except Exception as exc:
                logger.exception("Failed to auto-provision demurrage tracking on vessel arrival: %s", exc)

        # 6. Primary Commit for Core Business Data
        self.db.commit()
        self.db.refresh(tracking)

        # 7. Best-Effort Side Effects: Financial SmartTask & Notification
        def _create_task():
            existing = self.db.query(SmartTask).filter(
                SmartTask.import_file_id == import_file_id,
                SmartTask.status.in_(["Pending", "In Progress"]),
                SmartTask.msg_code.in_(["LOG_TASK_DELIVERY_ORDER", "CC_TASK_DELIVERY_ORDER_PAYMENT"]),
            ).first()
            if not existing:
                vessel_name = tracking.vessel.vessel_name if tracking.vessel else "Ocean Vessel"
                due_date_str = (naive_arrival + timedelta(days=2)).strftime("%Y-%m-%d") if naive_arrival else ""
                task = SmartTask(
                    task_code=f"TASK-{uuid.uuid4().hex[:8].upper()}",
                    title=f"Pay Delivery Order & Port Charges - {file_obj.import_file_code}",
                    description=f"Vessel {vessel_name} has berthed at {tracking.pod_port_name}. Settle container charges and collect Delivery Order (D/O).",
                    task_type="Financial / Settlement",
                    import_file_id=import_file_id,
                    import_file_code=file_obj.import_file_code,
                    phase_name="Customs Clearance",
                    assigned_user=file_obj.owner or "Kamal",
                    priority="Critical",
                    reminder_type="Port Arrival / Delivery Order",
                    due_date=due_date_str,
                    status="Pending",
                    msg_code="LOG_TASK_DELIVERY_ORDER",
                    msg_params={
                        "import_file_code": file_obj.import_file_code,
                        "vessel_name": vessel_name,
                        "port_name": tracking.pod_port_name,
                    },
                    step_code="STEP_13",
                    created_by=user,
                )
                self.db.add(task)
                self.db.commit()

        best_effort(self.db, _create_task, "confirm_vessel_port_arrival:create_task")

        def _create_notification():
            vessel_name = tracking.vessel.vessel_name if tracking.vessel else "Ocean Vessel"
            notif = SystemNotification(
                title=f"Vessel Berthed at {tracking.pod_port_name} - {file_obj.import_file_code}",
                message=f"Vessel {vessel_name} arrived at {tracking.pod_port_name}. Free days demurrage countdown is active.",
                severity="WARNING",
                category="VESSEL_ARRIVAL",
                entity_type="ImportFile",
                entity_id=import_file_id,
                target_role="ALL",
                is_read=False,
                msg_code="LOG_VESSEL_ARRIVED_PORT",
                msg_params={
                    "import_file_code": file_obj.import_file_code,
                    "vessel_name": vessel_name,
                    "port_name": tracking.pod_port_name,
                    "arrival_date": naive_arrival.strftime("%Y-%m-%d") if naive_arrival else "",
                },
            )
            self.db.add(notif)
            self.db.commit()

        best_effort(self.db, _create_notification, "confirm_vessel_port_arrival:create_notification")

        def _notify_deferred_insurance():
            from modules.cargo_insurance.service import CargoInsuranceService

            CargoInsuranceService(self.db).notify_deferred_insurance_on_arrival(
                import_file_id=import_file_id,
                arrival_dt=naive_arrival,
                current_user=user,
            )

        best_effort(self.db, _notify_deferred_insurance, "confirm_vessel_port_arrival:deferred_insurance_alert")

        return self._build_tracking_response(tracking)

    # ── Overview Radar for All Shipments ────────────────────────────────────

    def sync_vessel_demurrage_clock(self, import_file_id: int, user: str = "System") -> ShipmentTrackingResponse:
        tracking = self.repo.get_tracking_by_file_id(import_file_id)
        if not tracking:
            raise ValueError(f"No active vessel tracking session found for import file #{import_file_id}")
        arr_date = tracking.actual_arrival or datetime.now(timezone.utc)
        return self.confirm_vessel_port_arrival(
            import_file_id=import_file_id,
            actual_arrival_date=arr_date,
            user=user,
        )

    def sync_external_tracking(
        self,
        import_file_id: int,
        *,
        client: Optional[ExternalTrackingInterface] = None,
        user: str = "System",
        commit: bool = True,
    ) -> ShipmentTrackingResponse:
        """
        Pull latest tracking snapshot from ExternalTrackingInterface (MOCK by default, LIVE when configured).
        Never raises on source timeouts/malformed responses so dashboard & scheduler stay resilient;
        de-duplicates timeline events & AIS position rows so repeated syncs never duplicate alerts.
        """
        tracking = self.repo.get_tracking_by_file_id(import_file_id)
        if not tracking:
            self.get_or_initialize_tracking_for_file(import_file_id, user=user)
            tracking = self.repo.get_tracking_by_file_id(import_file_id)
            if not tracking:
                raise ValueError(f"No tracking session found for import file #{import_file_id}")

        resolved_client = client or get_external_tracking_client(db=self.db)
        vessel = self.repo.get_vessel_by_id(tracking.vessel_id)
        booking = (
            self.db.query(ShipmentBooking)
            .filter(
                ShipmentBooking.import_file_id == import_file_id,
                ShipmentBooking.is_active == True,
            )
            .first()
        )
        tracking_ref = (
            (booking.bill_of_lading_no if booking and booking.bill_of_lading_no else None)
            or (booking.booking_code if booking and booking.booking_code else None)
            or tracking.tracking_code
        )
        carrier_name = (
            (booking.shipping_line_name if booking and booking.shipping_line_name else None)
            or (vessel.shipping_line_name if vessel and vessel.shipping_line_name else None)
        )

        result = resolved_client.fetch_vessel_tracking(
            tracking_ref,
            carrier_name=carrier_name,
            imo_number=vessel.imo_number if vessel else None,
            pod_port_code=tracking.pod_port_code,
        )

        synced_at = _to_naive_utc(result.synced_at) or _to_naive_utc(datetime.now(timezone.utc))
        tracking.last_sync_source = result.source_mode
        tracking.last_sync_status = result.status
        tracking.last_sync_at = synced_at
        tracking.last_sync_error = (
            sanitize_log_message(result.error_message)[:300]
            if not result.ok and result.error_message
            else None
        )

        if result.ok and result.source_mode == "LIVE":
            tracking.last_polled_at = synced_at
            if result.eta is not None:
                tracking.estimated_arrival = _to_naive_utc(result.eta)
                tracking.estimated_site_arrival, _ = calculate_site_delivery_arrival(tracking.estimated_arrival)
            if result.current_location:
                tracking.current_location_status = result.current_location
            if result.latest_move:
                tracking.latest_move = result.latest_move
            if result.milestone:
                tracking.tracking_milestone = result.milestone
            if result.is_arrived and tracking.actual_arrival is None:
                tracking.actual_arrival = _to_naive_utc(result.eta) or synced_at

            # De-duplicate timeline event for live external sync
            eta_sig = _to_naive_utc(result.eta).strftime("%Y-%m-%d %H:%M") if result.eta else ""
            sync_sig = f"{result.source_name}|{eta_sig}|{result.milestone or ''}|{result.current_location or ''}"
            events = list(tracking.timeline_events or [])
            already_logged = any(
                isinstance(ev, dict) and ev.get("sync_signature") == sync_sig
                for ev in events
            )
            if not already_logged:
                events.append({
                    "date": synced_at.strftime("%Y-%m-%d %H:%M:%S"),
                    "milestone": result.milestone or "EXTERNAL_LIVE_SYNC",
                    "location": result.current_location or tracking.pod_port_name,
                    "source": result.source_name,
                    "note": f"Synced from {result.source_name} (ETA: {eta_sig or 'N/A'})",
                    "sync_signature": sync_sig,
                })
                tracking.timeline_events = events

            # De-duplicate AIS/Telemetry position row if coordinates returned
            if result.latitude is not None and result.longitude is not None:
                latest_pos = self.repo.get_latest_position(tracking.vessel_id)
                same_pos = (
                    latest_pos is not None
                    and latest_pos.source == result.source_name
                    and _to_naive_utc(latest_pos.eta_predicted) == _to_naive_utc(result.eta)
                    and round(float(latest_pos.latitude), 4) == round(float(result.latitude), 4)
                    and round(float(latest_pos.longitude), 4) == round(float(result.longitude), 4)
                )
                if not same_pos:
                    self.repo.record_position(
                        VesselPositionCreate(
                            vessel_id=tracking.vessel_id,
                            latitude=result.latitude,
                            longitude=result.longitude,
                            speed_knots=result.speed_knots if result.speed_knots is not None else 14.0,
                            nav_status=result.milestone or "Underway",
                            current_zone=result.current_location or "External Carrier API",
                            destination_port_code=tracking.pod_port_code,
                            eta_predicted=_to_naive_utc(result.eta),
                            source=result.source_name,
                        )
                    )

        tracking.updated_at = synced_at
        tracking.updated_by = user
        if commit:
            self.db.commit()
            self.db.refresh(tracking)
        else:
            self.db.flush()

        if result.ok and result.source_mode == "LIVE" and result.is_arrived and commit:
            def _notify_deferred_on_live_arrival():
                from modules.cargo_insurance.service import CargoInsuranceService

                CargoInsuranceService(self.db).notify_deferred_insurance_on_arrival(
                    import_file_id=import_file_id,
                    arrival_dt=tracking.actual_arrival,
                    current_user=user,
                )

            best_effort(self.db, _notify_deferred_on_live_arrival, "sync_external_tracking:deferred_insurance_alert")

        return self._build_tracking_response(tracking)

    def get_live_radar_overview(self) -> LiveRadarOverviewResponse:
        trackings = self.repo.get_all_active_trackings()
        responses = [self._build_tracking_response(t) for t in trackings]

        underway = sum(1 for r in responses if "In Transit" in r.tracking_milestone)
        approaching = sum(1 for r in responses if "Approaching" in r.tracking_milestone)
        in_port = sum(1 for r in responses if "In Port" in r.tracking_milestone or "Berthed" in r.tracking_milestone)
        delayed = sum(1 for r in responses if r.delay_severity in ("MINOR_DELAY", "CRITICAL_DELAY"))
        on_time = len(responses) - delayed

        status_info = get_tracking_integration_status(db=self.db)
        mode = status_info["mode"]
        synced_rows = [r for r in responses if r.last_sync_at is not None]
        latest_synced = max(synced_rows, key=lambda r: r.last_sync_at) if synced_rows else None
        if latest_synced is not None:
            overview_sync_at = latest_synced.last_sync_at
            overview_sync_status = latest_synced.last_sync_status
            overview_sync_error = latest_synced.sync_error
        elif mode == "LIVE" and not status_info["is_live_configured"]:
            overview_sync_at = None
            overview_sync_status = "UNCONFIGURED"
            overview_sync_error = "Live external tracking credentials are not configured; awaiting environment setup."
        else:
            overview_sync_at = None
            overview_sync_status = mode
            overview_sync_error = None

        return LiveRadarOverviewResponse(
            total_active_shipments=len(responses),
            underway_count=underway,
            approaching_port_count=approaching,
            in_port_count=in_port,
            delayed_count=delayed,
            on_time_count=on_time,
            tracking_source_mode=mode,
            is_live_tracking=(mode == "LIVE"),
            last_sync_at=overview_sync_at,
            last_sync_status=overview_sync_status,
            sync_error=overview_sync_error,
            shipments=responses,
        )

    # ── Internal Helper to Hydrate Response ─────────────────────────────────
    def _build_tracking_response(self, tracking: ShipmentVesselTracking) -> ShipmentTrackingResponse:
        vessel = self.repo.get_vessel_by_id(tracking.vessel_id)
        latest_pos = self.repo.get_latest_position(tracking.vessel_id)

        dem = self.db.query(DemurrageTracking).filter(
            DemurrageTracking.import_file_id == tracking.import_file_id,
            DemurrageTracking.is_active == True,
        ).first()

        dem_id = dem.tracking_id if dem else None
        dem_code = dem.tracking_code if dem else None
        dem_status = dem.status if dem else None
        dem_discharge = dem.discharge_date.strftime("%Y-%m-%d") if dem and dem.discharge_date else None
        dem_started = bool(dem and dem.discharge_date and dem.status in ("Free Time Active", "Demurrage Incurred", "Detention Incurred", "Demurrage & Detention Incurred"))

        # 72h SLA Status
        sla_status, sla_badge, sla_hours = compute_72h_sla_status(tracking.last_follow_up_at)

        # Site Delivery Calculation
        site_arrival, breakdown_dict = calculate_site_delivery_arrival(tracking.estimated_arrival)
        site_breakdown = SiteDeliveryBreakdown(**breakdown_dict)
        final_site_arrival = tracking.estimated_site_arrival or site_arrival

        # Carrier Deep Link & ISO Type
        booking = self.db.query(ShipmentBooking).filter(
            ShipmentBooking.import_file_id == tracking.import_file_id,
            ShipmentBooking.is_active == True,
        ).first()

        carrier_name = (
            (booking.shipping_line_name if booking and booking.shipping_line_name else None)
            or (vessel.shipping_line_name if vessel and vessel.shipping_line_name else None)
            or "Ocean Carrier"
        )
        tracking_ref = (
            (booking.bill_of_lading_no if booking and booking.bill_of_lading_no else None)
            or tracking.tracking_code
        )
        carrier_link = tracking.carrier_deep_link or generate_carrier_deep_link(carrier_name, tracking_ref)

        iso = tracking.iso_type
        if not iso:
            if booking and booking.containers_data and isinstance(booking.containers_data, list) and booking.containers_data:
                first_c = booking.containers_data[0]
                iso = first_c.get("container_type") if isinstance(first_c, dict) else "40' HIGH CUBE"
            else:
                iso = "40' HIGH CUBE"

        # Timeline events
        raw_events = tracking.timeline_events or []
        if isinstance(raw_events, str):
            import json
            try:
                timeline = json.loads(raw_events)
            except Exception:
                timeline = []
        elif isinstance(raw_events, list):
            timeline = raw_events
        else:
            timeline = []

        # Multi-Leg Transshipment Routing Bridge
        is_direct = True
        legs_data = []
        if booking:
            is_direct = booking.is_direct_route if booking.is_direct_route is not None else True
            legs_data = booking.routing_legs_data or []

        active_mode = get_external_tracking_mode(db=self.db)
        resolved_sync_source = tracking.last_sync_source or active_mode
        resolved_sync_status = tracking.last_sync_status or active_mode
        resolved_sync_at = tracking.last_sync_at or (tracking.last_polled_at if resolved_sync_status == "MOCK" else None)

        return ShipmentTrackingResponse(
            tracking_id=tracking.tracking_id,
            tracking_code=tracking.tracking_code,
            import_file_id=tracking.import_file_id,
            booking_id=tracking.booking_id,
            vessel_id=tracking.vessel_id,
            voyage_number=tracking.voyage_number,
            pol_port_code=tracking.pol_port_code,
            pol_port_name=tracking.pol_port_name,
            pod_port_code=tracking.pod_port_code,
            pod_port_name=tracking.pod_port_name,
            scheduled_departure=tracking.scheduled_departure,
            actual_departure=tracking.actual_departure,
            scheduled_arrival=tracking.scheduled_arrival,
            estimated_arrival=tracking.estimated_arrival,
            actual_arrival=tracking.actual_arrival,
            tracking_milestone=tracking.tracking_milestone,
            voyage_progress_pct=tracking.voyage_progress_pct,
            delay_hours=tracking.delay_hours,
            delay_severity=tracking.delay_severity,
            last_polled_at=tracking.last_polled_at,
            route_waypoints=tracking.route_waypoints or [],
            notes=tracking.notes,
            is_active=tracking.is_active,
            created_at=tracking.created_at,
            vessel_name=vessel.vessel_name if vessel else None,
            vessel_imo=vessel.imo_number if vessel else None,
            shipping_line_name=vessel.shipping_line_name if vessel else None,
            current_latitude=latest_pos.latitude if latest_pos else None,
            current_longitude=latest_pos.longitude if latest_pos else None,
            current_speed_knots=latest_pos.speed_knots if latest_pos else None,
            current_course_degrees=latest_pos.course_degrees if latest_pos else None,
            current_nav_status=latest_pos.nav_status if latest_pos else None,
            current_zone=latest_pos.current_zone if latest_pos else None,
            distance_remaining_nm=latest_pos.distance_remaining_nm if latest_pos else None,
            demurrage_tracking_id=dem_id,
            demurrage_tracking_code=dem_code,
            demurrage_status=dem_status,
            demurrage_discharge_date=dem_discharge,
            demurrage_clock_started=dem_started,
            # Pragmatic 72h SLA & Container Track & Trace
            last_follow_up_at=tracking.last_follow_up_at,
            next_follow_up_due=tracking.next_follow_up_due,
            follow_up_sla_status=sla_status,
            follow_up_sla_badge=sla_badge,
            hours_since_follow_up=None if (sla_hours is None or math.isinf(sla_hours) or math.isnan(sla_hours)) else sla_hours,
            current_location_status=tracking.current_location_status,
            equipment_handling_facility=tracking.equipment_handling_facility,
            latest_move=tracking.latest_move,
            iso_type=iso,
            carrier_deep_link=carrier_link,
            timeline_events=timeline,
            # External Tracking Source & Sync Telemetry
            tracking_source_mode=resolved_sync_source,
            is_live_tracking=(resolved_sync_source == "LIVE"),
            last_sync_at=resolved_sync_at,
            last_sync_status=resolved_sync_status,
            sync_error=tracking.last_sync_error,
            # Egyptian Site Delivery Formula
            estimated_site_arrival=final_site_arrival,
            site_delivery_breakdown=site_breakdown,
            is_direct_route=is_direct,
            routing_legs_data=legs_data,
        )


def fetch_latest_tracking_eta_for_booking(
    db: Session,
    *,
    booking_id: Optional[int] = None,
    import_file_id: Optional[int] = None,
    external_client: Optional[ExternalTrackingInterface] = None,
) -> Optional[Dict[str, Any]]:
    """
    Isolated helper used by the 3-day ETA scheduler to fetch the latest ETA
    from active vessel tracking / AIS position telemetry (and LIVE external source when active).

    Returns None when no active tracking source or predicted ETA is available.
    """
    tracking = None
    if booking_id is not None:
        tracking = (
            db.query(ShipmentVesselTracking)
            .filter(
                ShipmentVesselTracking.booking_id == booking_id,
                ShipmentVesselTracking.is_active == True,
            )
            .first()
        )
    if tracking is None and import_file_id is not None:
        tracking = (
            db.query(ShipmentVesselTracking)
            .filter(
                ShipmentVesselTracking.import_file_id == import_file_id,
                ShipmentVesselTracking.is_active == True,
            )
            .first()
        )
    if tracking is None:
        return None

    # Feed from LIVE external tracking client if configured (or explicitly injected for test/sync),
    # safely degrading back to stored telemetry if the external source fails.
    active_mode = external_client.source_mode if external_client is not None else get_external_tracking_mode(db=db)
    if active_mode == "LIVE" and tracking.actual_arrival is None:
        try:
            VesselTrackingService(db).sync_external_tracking(
                tracking.import_file_id,
                client=external_client,
                user="eta_scheduler",
                commit=False,
            )
            db.refresh(tracking)
        except Exception as exc:
            logger.warning(
                sanitize_log_message(
                    f"External LIVE sync failed safely for import_file_id={tracking.import_file_id}: {exc}"
                )
            )

    milestone = (tracking.tracking_milestone or "").lower()
    if tracking.actual_arrival is not None or "in port" in milestone or "berthed" in milestone:
        return {
            "eta": _to_naive_utc(tracking.actual_arrival),
            "source": "VESSEL_TRACKING",
            "location": tracking.pod_port_name or tracking.current_location_status,
            "tracking_id": tracking.tracking_id,
            "is_arrived": True,
        }

    latest_pos = (
        db.query(VesselPositionLog)
        .filter(VesselPositionLog.vessel_id == tracking.vessel_id)
        .order_by(VesselPositionLog.position_id.desc())
        .first()
    )

    resolved_eta: Optional[datetime] = None
    resolved_source: Optional[str] = None
    if latest_pos and latest_pos.eta_predicted is not None:
        pos_ts = _to_naive_utc(latest_pos.created_at or latest_pos.timestamp)
        trk_ts = _to_naive_utc(tracking.updated_at or tracking.created_at)
        pos_eta = _to_naive_utc(latest_pos.eta_predicted)
        trk_eta = _to_naive_utc(tracking.estimated_arrival)
        if trk_eta is None or trk_eta == pos_eta or (pos_ts and trk_ts and pos_ts >= trk_ts):
            resolved_eta = pos_eta
            resolved_source = latest_pos.source or "AIS_LIVE"
        else:
            resolved_eta = trk_eta
            resolved_source = "VESSEL_TRACKING"
    elif tracking.estimated_arrival is not None:
        resolved_eta = _to_naive_utc(tracking.estimated_arrival)
        resolved_source = "VESSEL_TRACKING"

    if resolved_eta is None:
        return None

    location = (
        tracking.current_location_status
        or (latest_pos.current_zone if latest_pos else None)
        or tracking.pod_port_name
    )
    return {
        "eta": resolved_eta,
        "source": resolved_source,
        "location": location,
        "tracking_id": tracking.tracking_id,
        "is_arrived": False,
    }
