"""
FastAPI Router for Pre-Shipment Inspection Requests (Step 7 / BP-016).
Protected by RBAC permissions (vendor_quality.view, vendor_quality.manage).
"""
from typing import List, Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from database.database import get_db
from modules.auth.permissions import require_permission
from modules.users.model import User

from . import d04_service, repository, service
from .schemas import (
    InspectionActualDatePayload,
    InspectionAutoEvaluateResponse,
    InspectionReadinessResponse,
    InspectionRequestCreate,
    InspectionRequestPrefillResponse,
    InspectionRequestResponse,
    InspectionRequestSendPayload,
    InspectionRequestStatusUpdate,
    InspectionRequestSummary,
    InspectionRequestUpdate,
    InspectionReschedulePayload,
)

router = APIRouter(
    prefix="/api/v1/inspection-requests",
    tags=["Pre-Shipment Inspection Requests"],
)

PERM_VIEW = "vendor_quality.view"
PERM_MANAGE = "vendor_quality.manage"


@router.get(
    "/prefill/{import_file_id}",
    response_model=InspectionRequestPrefillResponse,
    status_code=status.HTTP_200_OK,
)
def get_inspection_request_prefill(
    import_file_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission(PERM_VIEW)),
):
    """Fetches pre-fill data from import file, POs, and assessment for Step 7."""
    return service.get_prefill_for_file_service(db, import_file_id)


@router.get(
    "/readiness/{import_file_id}",
    response_model=InspectionReadinessResponse,
    status_code=status.HTTP_200_OK,
)
def get_inspection_readiness(
    import_file_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission(PERM_VIEW)),
):
    """Evaluates inspection readiness for study stage and release gates."""
    return service.get_inspection_readiness_service(db, import_file_id)


@router.get(
    "/",
    response_model=List[InspectionRequestResponse],
    status_code=status.HTTP_200_OK,
)
def list_inspection_requests(
    import_file_id: Optional[int] = Query(None, description="فلترة حسب ملف الاستيراد"),
    status: Optional[str] = Query(None, description="فلترة حسب الحالة"),
    search: Optional[str] = Query(None, description="بحث برقم الطلب أو اسم الجهة أو المورد"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission(PERM_VIEW)),
):
    """Lists pre-shipment inspection requests with optional filters."""
    items, _ = repository.list_inspection_requests(
        db, import_file_id=import_file_id, status=status, search=search, skip=skip, limit=limit
    )
    return items


@router.post(
    "/auto-evaluate/{import_file_id}",
    response_model=InspectionAutoEvaluateResponse,
    status_code=status.HTTP_200_OK,
)
def auto_evaluate_file_inspection(
    import_file_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission(PERM_MANAGE)),
):
    """Evaluates D04 rules for all PO & Supplier Invoice lines linked to an import file and auto-drafts a request if required."""
    return d04_service.evaluate_import_file_d04(
        db,
        import_file_id,
        actor=current_user.username if hasattr(current_user, "username") else "System",
    )


@router.post(
    "/reschedule/{request_id}",
    response_model=InspectionRequestResponse,
    status_code=status.HTTP_200_OK,
)
def reschedule_inspection_agreed_date(
    request_id: int,
    payload: InspectionReschedulePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission(PERM_MANAGE)),
):
    """Reschedules agreed_inspection_date with mandatory reason, count increment, and AuditLog."""
    return d04_service.reschedule_agreed_inspection_date(
        db,
        request_id,
        payload.agreed_inspection_date,
        payload.reschedule_reason,
        actor=current_user.username if hasattr(current_user, "username") else "System",
        expected_version=payload.version,
    )


@router.post(
    "/actual-date/{request_id}",
    response_model=InspectionRequestResponse,
    status_code=status.HTTP_200_OK,
)
def record_inspection_actual_date(
    request_id: int,
    payload: InspectionActualDatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission(PERM_MANAGE)),
):
    """Records actual_inspection_date (<= Cairo today) and closes daily follow-up alerts."""
    return d04_service.record_actual_inspection_date(
        db,
        request_id,
        payload.actual_inspection_date,
        notes=payload.notes,
        actor=current_user.username if hasattr(current_user, "username") else "System",
        expected_version=payload.version,
    )


@router.get(
    "/{request_id}",
    response_model=InspectionRequestResponse,
    status_code=status.HTTP_200_OK,
)
def get_inspection_request(
    request_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission(PERM_VIEW)),
):
    """Retrieves a single inspection request by ID."""
    req = repository.get_inspection_request_by_id(db, request_id, active_only=True)
    if not req:
        from modules.common.validators import not_found
        raise not_found("طلب الفحص والمعاينة", request_id)
    return req


@router.post(
    "/",
    response_model=InspectionRequestResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_inspection_request(
    payload: InspectionRequestCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission(PERM_MANAGE)),
):
    """Creates a new pre-shipment inspection request in Draft status."""
    return service.create_inspection_request_service(
        db, payload, user=current_user.username if hasattr(current_user, "username") else "System"
    )


@router.put(
    "/{request_id}",
    response_model=InspectionRequestResponse,
    status_code=status.HTTP_200_OK,
)
def update_inspection_request(
    request_id: int,
    payload: InspectionRequestUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission(PERM_MANAGE)),
):
    """Updates editable details of an inspection request."""
    return service.update_inspection_request_service(
        db, request_id, payload, user=current_user.username if hasattr(current_user, "username") else "System"
    )


@router.post(
    "/{request_id}/status",
    response_model=InspectionRequestResponse,
    status_code=status.HTTP_200_OK,
)
def update_inspection_request_status(
    request_id: int,
    payload: InspectionRequestStatusUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission(PERM_MANAGE)),
):
    """Advances inspection request status through the valid lifecycle state machine."""
    return service.update_status_service(
        db, request_id, payload, user=current_user.username if hasattr(current_user, "username") else "System"
    )


@router.post(
    "/{request_id}/send",
    response_model=InspectionRequestResponse,
    status_code=status.HTTP_200_OK,
)
def mark_inspection_request_as_sent(
    request_id: int,
    payload: InspectionRequestSendPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission(PERM_MANAGE)),
):
    """Marks a draft inspection request as officially sent (Submitted) to the agency."""
    return service.mark_as_sent_service(
        db, request_id, payload, user=current_user.username if hasattr(current_user, "username") else "System"
    )


@router.post(
    "/{request_id}/generate-letter",
    status_code=status.HTTP_200_OK,
)
def generate_inspection_request_formal_letter(
    request_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission(PERM_MANAGE)),
):
    """Generates official Arabic formal request letter addressed to the inspection agency."""
    return service.generate_request_letter_service(
        db, request_id, user=current_user.username if hasattr(current_user, "username") else "System"
    )


@router.delete(
    "/{request_id}",
    status_code=status.HTTP_200_OK,
)
def delete_inspection_request(
    request_id: int,
    version: Optional[int] = Query(None, ge=1, description="Expected record version for optimistic locking"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission(PERM_MANAGE)),
):
    """Soft-deletes an inspection request."""
    req = repository.get_inspection_request_by_id(db, request_id, active_only=True)
    if not req:
        from modules.common.validators import not_found
        raise not_found("طلب الفحص والمعاينة", request_id)
    from modules.common.record_version import verify_and_bump_version_or_409
    verify_and_bump_version_or_409(req, expected_version=version, db=db)
    repository.soft_delete_inspection_request(
        db, request_id, user=current_user.username if hasattr(current_user, "username") else "System"
    )
    return {"message": "تم حذف طلب الفحص بنجاح.", "request_id": request_id}
