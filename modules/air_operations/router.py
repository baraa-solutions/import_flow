"""
FastAPI Router for Air Freight Operations & Draft AWB Dual-Approval Workflows
"""

from typing import Optional
from fastapi import APIRouter, Depends, Query, status, HTTPException
from sqlalchemy.orm import Session

from database.database import get_db
from modules.auth.permissions import require_permission
from modules.users.model import User
from modules.air_operations.schemas import (
    AirOperationRecordCreate,
    AirOperationRecordUpdate,
    AirOperationRecordOut,
    AirOperationRecordListOut,
    AirOperationReviewSessionCreate,
    AirOperationReviewSessionUpdate,
    AirOperationReviewSessionOut,
    AirOperationReviewSessionListOut,
    DraftAwbApprovalAction,
)
from modules.air_operations.service import AirFreightService

router = APIRouter(
    prefix="/api/v1/air-freight",
    tags=["Air Freight Operations & Draft AWB Review"],
)

can_view = require_permission("air_freight.view")
can_manage = require_permission("air_freight.manage")
can_approve = require_permission("air_freight.approve")


# =============================================================================
# Air Shipment Records Endpoints
# =============================================================================

@router.post(
    "/operations/records",
    response_model=AirOperationRecordOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new air freight shipment record",
)
def create_air_record(
    payload: AirOperationRecordCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_manage),
):
    service = AirFreightService(db)
    return service.create_air_record(payload, actor=current_user.username)


@router.get(
    "/operations/records",
    response_model=AirOperationRecordListOut,
    summary="List air freight shipment records",
)
def list_air_records(
    import_file_id: Optional[int] = Query(None, description="Filter by import file ID"),
    status: Optional[str] = Query(None, description="Filter by status"),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(can_view),
):
    service = AirFreightService(db)
    items, total = service.list_air_records(
        import_file_id=import_file_id,
        status_filter=status,
        skip=skip,
        limit=limit,
    )
    return AirOperationRecordListOut(
        items=[AirOperationRecordOut.model_validate(item) for item in items],
        total=total,
    )


@router.get(
    "/operations/records/{record_id}",
    response_model=AirOperationRecordOut,
    summary="Get an air shipment record by ID",
)
def get_air_record(
    record_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_view),
):
    service = AirFreightService(db)
    return service.get_air_record(record_id)


@router.put(
    "/operations/records/{record_id}",
    response_model=AirOperationRecordOut,
    summary="Update an air shipment record",
)
def update_air_record(
    record_id: int,
    payload: AirOperationRecordUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_manage),
):
    service = AirFreightService(db)
    return service.update_air_record(record_id, payload, actor=current_user.username)


@router.delete(
    "/operations/records/{record_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Soft-delete an air shipment record",
)
def delete_air_record(
    record_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_manage),
):
    service = AirFreightService(db)
    service.soft_delete_air_record(record_id, actor=current_user.username)
    return None


# =============================================================================
# Draft AWB Review Sessions Endpoints
# =============================================================================

@router.post(
    "/draft-awb-sessions",
    response_model=AirOperationReviewSessionOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new Draft AWB Review Session",
)
def create_draft_awb_session(
    payload: AirOperationReviewSessionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_manage),
):
    service = AirFreightService(db)
    return service.create_draft_awb_session(payload)


@router.get(
    "/draft-awb-sessions",
    response_model=AirOperationReviewSessionListOut,
    summary="List Draft AWB Review Sessions",
)
def list_draft_awb_sessions(
    import_file_id: Optional[int] = Query(None, description="Filter by import file ID"),
    air_record_id: Optional[int] = Query(None, description="Filter by air record ID"),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(can_view),
):
    service = AirFreightService(db)
    items, total = service.list_draft_awb_sessions(
        import_file_id=import_file_id,
        air_record_id=air_record_id,
        skip=skip,
        limit=limit,
    )
    return AirOperationReviewSessionListOut(
        items=[AirOperationReviewSessionOut.model_validate(item) for item in items],
        total=total,
    )


@router.get(
    "/draft-awb-sessions/{session_id}",
    response_model=AirOperationReviewSessionOut,
    summary="Get a Draft AWB Review Session by ID",
)
def get_draft_awb_session(
    session_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_view),
):
    service = AirFreightService(db)
    return service.get_draft_awb_session(session_id)


@router.put(
    "/draft-awb-sessions/{session_id}",
    response_model=AirOperationReviewSessionOut,
    summary="Update a Draft AWB Review Session",
)
def update_draft_awb_session(
    session_id: int,
    payload: AirOperationReviewSessionUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_manage),
):
    service = AirFreightService(db)
    return service.update_draft_awb_session(session_id, payload)


@router.post(
    "/draft-awb-sessions/{session_id}/approve",
    response_model=AirOperationReviewSessionOut,
    summary="Submit Broker or Importer Approval/Rejection for Draft AWB",
)
def submit_draft_awb_approval(
    session_id: int,
    action: DraftAwbApprovalAction,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_approve),
):
    service = AirFreightService(db)
    assigned = getattr(current_user, "assigned_role", None)
    role_code = (getattr(assigned, "role_code", None) or current_user.role or "").upper()
    expected = "BROKER" if role_code == "CUSTOMS_BROKER" else "IMPORTER"
    if action.approver_role.upper() != expected:
        raise HTTPException(status_code=403, detail="AWB reviewer role does not match the assigned role.")
    return service.process_approval(
        session_id=session_id,
        action=action,
        actor_name=current_user.username,
    )
