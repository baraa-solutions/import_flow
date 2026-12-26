"""
FastAPI Router for Live Vessel & Carrier Tracking Radar (ImportFlow ERP)
Provides real-time AIS radar overview, dynamic ETA recalculation,
geodesic telemetry logging, 72h SLA review follow-up, and voyage route simulation.
"""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from modules.auth.permissions import require_permission
from modules.users.model import User
from sqlalchemy.orm import Session

from database.database import get_db
from modules.auth.permissions import require_permission
from modules.users.model import User

from modules.auth.router import get_current_user
from modules.vessel_tracking.schemas import (
    VesselCreate,
    VesselResponse,
    VesselPositionCreate,
    VesselPositionResponse,
    ShipmentTrackingResponse,
    LiveRadarOverviewResponse,
    VesselArrivalConfirmRequest,
    RecordFollowUpRequest,
    ConfirmOnScheduleRequest,
)
from modules.vessel_tracking.service import VesselTrackingService


router = APIRouter(
    prefix="/api/v1/vessel-tracking",
    tags=["Live Vessel & Carrier Tracking Radar"],
)

can_view = require_permission("vessel_tracking.view")
can_manage = require_permission("vessel_tracking.manage")


@router.get(
    "/radar/overview",
    response_model=LiveRadarOverviewResponse,
    summary="Get live radar overview of all active ocean shipments and fleet status",
)
def get_radar_overview(
    db: Session = Depends(get_db),
    current_user: User = Depends(can_view),
):
    service = VesselTrackingService(db)
    return service.get_live_radar_overview()


@router.get(
    "/shipment/{import_file_id}",
    response_model=ShipmentTrackingResponse,
    summary="Get or auto-initialize live tracking session for an import file",
)
def get_shipment_tracking(
    import_file_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_view),
):
    service = VesselTrackingService(db)
    tracking = service.get_or_initialize_tracking_for_file(
        import_file_id=import_file_id, user=current_user.username
    )
    if not tracking:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Import file #{import_file_id} not found or no tracking available.",
        )
    return tracking


@router.post(
    "/record-followup",
    response_model=ShipmentTrackingResponse,
    summary="Record periodic follow-up for vessel tracking, updating 72h SLA and timeline",
)
def record_follow_up(
    payload: RecordFollowUpRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_manage),
):
    service = VesselTrackingService(db)
    try:
        return service.record_follow_up(payload=payload, user=current_user.username)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        )


@router.post(
    "/confirm-on-schedule",
    response_model=ShipmentTrackingResponse,
    summary="1-Click Confirm On-Schedule 72h SLA Pulse",
)
def confirm_on_schedule(
    payload: ConfirmOnScheduleRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_manage),
):
    service = VesselTrackingService(db)
    try:
        return service.confirm_on_schedule(import_file_id=payload.import_file_id, user=current_user.username)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.post(
    "/confirm-arrival",
    response_model=ShipmentTrackingResponse,
    summary="Confirm vessel port arrival, trigger demurrage countdown and financial delivery order task",
)
def confirm_arrival(
    payload: VesselArrivalConfirmRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_manage),
):
    if not payload.import_file_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="import_file_id is required in request payload",
        )
    service = VesselTrackingService(db)
    try:
        return service.confirm_vessel_port_arrival(
            import_file_id=payload.import_file_id,
            actual_arrival_date=payload.actual_arrival_date,
            user=current_user.username,
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        )


@router.post(
    "/confirm-arrival/{import_file_id}",
    response_model=ShipmentTrackingResponse,
    summary="Confirm vessel port arrival, berth ship, and trigger delivery order workflow",
)
def confirm_port_arrival(
    import_file_id: int,
    payload: Optional[VesselArrivalConfirmRequest] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_manage),
):
    service = VesselTrackingService(db)
    actual_date = payload.actual_arrival_date if payload else None
    try:
        return service.confirm_vessel_port_arrival(
            import_file_id=import_file_id,
            actual_arrival_date=actual_date,
            user=current_user.username,
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        )


@router.post(
    "/telemetry",
    response_model=VesselPositionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Ingest AIS or satellite live telemetry position for a vessel",
    dependencies=[Depends(require_permission("cargo_shipping.update"))],
)
def record_telemetry_position(
    payload: VesselPositionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_manage),
):
    service = VesselTrackingService(db)
    try:
        return service.record_vessel_telemetry(payload)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(e),
        )


@router.post(
    "/simulate-step/{import_file_id}",
    response_model=ShipmentTrackingResponse,
    summary="Advance vessel location along voyage vector towards POD (Simulation)",
    dependencies=[Depends(require_permission("cargo_shipping.update"))],
)
def simulate_vessel_step(
    import_file_id: int,
    hours_advance: float = Query(4.0, ge=0.5, le=72.0, description="Hours to advance simulation"),
    db: Session = Depends(get_db),
    current_user: User = Depends(can_manage),
):
    service = VesselTrackingService(db)
    try:
        return service.simulate_vessel_step(import_file_id=import_file_id, hours_advance=hours_advance)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        )


@router.post(
    "/sync-demurrage/{import_file_id}",
    response_model=ShipmentTrackingResponse,
    summary="Synchronize vessel arrival with Demurrage & Detention Radar to trigger free days clock",
)
def sync_demurrage_clock(
    import_file_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_manage),
):
    service = VesselTrackingService(db)
    try:
        return service.sync_vessel_demurrage_clock(
            import_file_id=import_file_id,
            user=current_user.username,
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        )


@router.post(
    "/vessels",
    response_model=VesselResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new vessel or return existing vessel by IMO",
    dependencies=[Depends(require_permission("cargo_shipping.update"))],
)
def register_vessel(
    payload: VesselCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_manage),
):
    service = VesselTrackingService(db)
    try:
        return service.register_or_get_vessel(payload=payload, user=current_user.username)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(e),
        )


@router.get(
    "/vessels/{vessel_id}/history",
    response_model=List[VesselPositionResponse],
    summary="Get recent navigational position history for a vessel",
)
def get_vessel_history(
    vessel_id: int,
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(can_view),
):
    service = VesselTrackingService(db)
    vessel = service.repo.get_vessel_by_id(vessel_id)
    if not vessel:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Vessel with id {vessel_id} not found.",
        )
    return service.repo.get_position_history(vessel_id=vessel_id, limit=limit)
