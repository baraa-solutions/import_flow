from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from database.database import get_db
from modules.auth.permissions import require_permission
from modules.auth.router import get_current_user
from modules.users.model import User

from .schemas import (
    AcquireLockRequest,
    ForceUnlockRequest,
    ForceUnlockResponse,
    HeartbeatLockRequest,
    LockStatusResponse,
    RecordLockResponse,
    ReleaseLockRequest,
    ReleaseLockResponse,
)
from .service import RecordLockService

router = APIRouter(prefix="/api/v1/record-locks", tags=["Record Edit Locks"])


@router.post("/acquire", response_model=RecordLockResponse)
def acquire_edit_lock(
    payload: AcquireLockRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return RecordLockService(db).acquire(
        entity_type=payload.entity_type,
        entity_id=payload.entity_id,
        current_user=current_user,
    )


@router.post("/heartbeat", response_model=RecordLockResponse)
def heartbeat_edit_lock(
    payload: HeartbeatLockRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return RecordLockService(db).heartbeat(
        entity_type=payload.entity_type,
        entity_id=payload.entity_id,
        lock_token=payload.lock_token,
        current_user=current_user,
        is_user_active=payload.is_user_active,
    )


@router.post("/release", response_model=ReleaseLockResponse)
def release_edit_lock(
    payload: ReleaseLockRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return RecordLockService(db).release(
        entity_type=payload.entity_type,
        entity_id=payload.entity_id,
        lock_token=payload.lock_token,
        current_user=current_user,
    )


@router.get("/status", response_model=LockStatusResponse)
def get_edit_lock_status(
    entity_type: str = Query(..., min_length=1, max_length=100),
    entity_id: str = Query(..., min_length=1, max_length=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return RecordLockService(db).status(
        entity_type=entity_type,
        entity_id=entity_id,
        current_user=current_user,
    )


@router.post("/force-unlock", response_model=ForceUnlockResponse)
def force_unlock_edit_lock(
    payload: ForceUnlockRequest,
    current_user: User = Depends(require_permission("records.force_unlock")),
    db: Session = Depends(get_db),
):
    return RecordLockService(db).force_unlock(
        entity_type=payload.entity_type,
        entity_id=payload.entity_id,
        reason=payload.reason,
        current_user=current_user,
    )
