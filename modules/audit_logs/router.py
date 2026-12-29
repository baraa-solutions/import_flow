from typing import List, Optional
from fastapi import APIRouter, Depends, Query, Response, status
from modules.auth.permissions import require_permission
from modules.auth.router import get_current_user, require_admin
from modules.users.model import User
from sqlalchemy.orm import Session
from database.database import get_db
from modules.common.pagination import Page, PageParams
from .schemas import (
    AuditChangeReasonCreate,
    AuditChangeReasonResponse,
    AuditChangeReasonUpdate,
    AuditLogResponse,
)
from .service import AuditLogService

router = APIRouter(
    prefix="/api/v1/audit-logs",
    tags=["Audit Logs Engine"],
    dependencies=[Depends(require_permission("audit_logs.view"))],
)


@router.get("/paginated", response_model=Page[AuditLogResponse])
def get_all_audit_logs_paginated(
    response: Response,
    params: PageParams = Depends(),
    entity_type: Optional[str] = Query(None, description="Filter by entity type"),
    action: Optional[str] = Query(None, description="Filter by action (CREATE, UPDATE, DELETE, RESTORE)"),
    performed_by: Optional[str] = Query(None, description="Filter by performed_by user"),
    db: Session = Depends(get_db),
):
    service = AuditLogService(db)
    return service.get_paginated_logs(
        params=params,
        response=response,
        entity_type=entity_type,
        action=action,
        performed_by=performed_by,
    )


# ─── Editable Audit Change Reasons (static prefix declared before /{entity_type}/{entity_id}) ───

@router.get("/change-reasons", response_model=List[AuditChangeReasonResponse])
def list_audit_change_reasons(
    include_inactive: bool = Query(False, description="Include disabled change reasons"),
    db: Session = Depends(get_db),
):
    return AuditLogService(db).list_change_reasons(include_inactive=include_inactive)


@router.post(
    "/change-reasons",
    response_model=AuditChangeReasonResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin)],
)
def create_audit_change_reason(
    payload: AuditChangeReasonCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return AuditLogService(db).create_change_reason(payload, actor=current_user.username)


@router.put(
    "/change-reasons/{reason_id}",
    response_model=AuditChangeReasonResponse,
    dependencies=[Depends(require_admin)],
)
def update_audit_change_reason(
    reason_id: int,
    payload: AuditChangeReasonUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return AuditLogService(db).update_change_reason(reason_id, payload, actor=current_user.username)


@router.delete(
    "/change-reasons/{reason_id}",
    response_model=AuditChangeReasonResponse,
    dependencies=[Depends(require_admin)],
)
def delete_audit_change_reason(
    reason_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return AuditLogService(db).soft_disable_change_reason(reason_id, actor=current_user.username)


@router.get("/{entity_type}/{entity_id}/paginated", response_model=Page[AuditLogResponse])
def get_entity_audit_timeline_paginated(
    entity_type: str,
    entity_id: int,
    response: Response,
    params: PageParams = Depends(),
    action: Optional[str] = Query(None, description="Filter by action"),
    db: Session = Depends(get_db),
):
    service = AuditLogService(db)
    return service.get_paginated_logs_for_entity(
        entity_type=entity_type,
        entity_id=entity_id,
        params=params,
        response=response,
        action=action,
    )


@router.get("", response_model=List[AuditLogResponse])
def get_all_audit_logs(limit: int = Query(100, ge=1, le=500), db: Session = Depends(get_db)):
    service = AuditLogService(db)
    return service.get_all_logs(limit=limit)


@router.get("/{entity_type}/{entity_id}", response_model=List[AuditLogResponse])
def get_entity_audit_timeline(
    entity_type: str,
    entity_id: int,
    limit: int = Query(200, ge=1, le=1000, description="Max logs to return"),
    db: Session = Depends(get_db),
):
    service = AuditLogService(db)
    return service.get_logs_for_entity(entity_type=entity_type, entity_id=entity_id, limit=limit)
