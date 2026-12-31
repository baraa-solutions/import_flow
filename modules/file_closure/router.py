from typing import List, Optional
from fastapi import APIRouter, Depends, Header, Query, Response, status
from starlette.concurrency import run_in_threadpool
from modules.auth.router import get_current_user
from sqlalchemy.orm import Session

from database.database import get_db
from modules.auth.permissions import require_any_permission, require_permission
from modules.record_locks.service import (
    EDIT_LOCK_HEADER,
    assert_edit_lock_valid,
    require_record_edit_lock,
)
from modules.users.model import User
from .schemas import (
    FileClosureCreate,
    FileClosureUpdate,
    FileClosureResponse,
    ComprehensiveShipmentDossierResponse,
    DossierExportConfirmRequest,
    DossierExportConfirmResponse,
    ClosurePrecheckResponse,
    OfficialClosureCertificateResponse,
    ShipmentAuditTimelineResponse,
    UpdateMeetingDirectivesPayload,
)
from .service import (
    close_import_file_service,
    get_closure_service,
    list_closures_service,
    update_closure_service,
    soft_delete_closure_service,
    restore_closure_service,
    get_comprehensive_shipment_dossier_service,
    confirm_dossier_export_service,
    get_closure_precheck_service,
    official_close_import_file_service,
    get_shipment_audit_timeline_service,
    update_audit_meeting_directives_service,
)

VIEW = "import_files.view"
EDIT = "import_files.edit"
CLOSE = "import_files.close"

router = APIRouter(prefix="/api/v1/file-closure", tags=["Phase 10 - Import File Closure & Historical Archival"], dependencies=[Depends(get_current_user)])

@router.get("", response_model=List[FileClosureResponse])
def list_closures(
    include_inactive: bool = Query(False, description="Include soft-deleted records"),
    import_file_id: Optional[int] = Query(None, description="Filter by import file ID"),
    search: Optional[str] = Query(None, description="Search term"),
    db: Session = Depends(get_db),
    _user: User = Depends(require_permission(VIEW)),
):
    return list_closures_service(db, include_inactive, import_file_id, search)

@router.post("", response_model=FileClosureResponse, status_code=status.HTTP_201_CREATED)
def close_import_file(
    schema: FileClosureCreate,
    db: Session = Depends(get_db),
    # The write permission depends on the payload: the service requires import_files.edit (or .close) for a
    # draft and import_files.close for a final close (403 otherwise).
    current_user: User = Depends(require_permission(VIEW)),
):
    return close_import_file_service(db, schema, user=current_user.username, actor=current_user)

@router.get("/{closure_id}", response_model=FileClosureResponse)
def get_closure(
    closure_id: int,
    db: Session = Depends(get_db),
    _user: User = Depends(require_permission(VIEW)),
):
    return get_closure_service(db, closure_id)

@router.put(
    "/{closure_id}",
    response_model=FileClosureResponse,
    dependencies=[Depends(require_record_edit_lock("file_closure_records", id_param="closure_id"))],
)
def update_closure(
    closure_id: int,
    schema: FileClosureUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission(EDIT)),
):
    return update_closure_service(db, closure_id, schema, user=current_user.username)

@router.delete(
    "/{closure_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_record_edit_lock("file_closure_records", id_param="closure_id"))],
)
def soft_delete_closure(
    closure_id: int,
    version: Optional[int] = Query(None, ge=1, description="Expected record version for optimistic locking"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission(CLOSE)),
):
    soft_delete_closure_service(db, closure_id, user=current_user.username, expected_version=version)
    return None

@router.patch(
    "/{closure_id}/restore",
    response_model=FileClosureResponse,
    dependencies=[Depends(require_record_edit_lock("file_closure_records", id_param="closure_id"))],
)
def restore_closure(
    closure_id: int,
    version: Optional[int] = Query(None, ge=1, description="Expected record version for optimistic locking"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission(CLOSE)),
):
    return restore_closure_service(db, closure_id, user=current_user.username, expected_version=version)


# ==============================================================================
# CLO-03: Comprehensive Shipment Dossier Export Endpoints
# ==============================================================================

@router.get("/comprehensive-dossier/{import_file_id}", response_model=ComprehensiveShipmentDossierResponse)
def get_comprehensive_shipment_dossier(
    import_file_id: int,
    db: Session = Depends(get_db),
    _user: User = Depends(require_permission(VIEW)),
):
    """
    CLO-03: Retrieve aggregated comprehensive shipment dossier across all 10 phases.
    """
    return get_comprehensive_shipment_dossier_service(db, import_file_id)


def _assert_closure_or_file_edit_lock(
    db: Session,
    *,
    import_file_id: int,
    user: User,
    lock_token: Optional[str],
) -> None:
    """Validate edit lock against existing file_closure_records row, or import_files if none exists yet."""
    from .model import ImportFileClosureRecord

    existing = (
        db.query(ImportFileClosureRecord)
        .filter(
            ImportFileClosureRecord.import_file_id == import_file_id,
            ImportFileClosureRecord.is_active == True,  # noqa: E712
        )
        .order_by(ImportFileClosureRecord.closure_id.desc())
        .first()
    )
    if existing is not None:
        assert_edit_lock_valid(
            db,
            entity_type="file_closure_records",
            entity_id=str(existing.closure_id),
            user=user,
            lock_token=lock_token,
        )
        # Secondary holder-conflict check on sibling import_files (also mutated) without rejecting primary owner.
        assert_edit_lock_valid(
            db,
            entity_type="import_files",
            entity_id=str(import_file_id),
            user=user,
            lock_token=None,
            require_lock=False,
        )
    else:
        assert_edit_lock_valid(
            db,
            entity_type="import_files",
            entity_id=str(import_file_id),
            user=user,
            lock_token=lock_token,
        )


@router.post("/confirm-dossier-export", response_model=DossierExportConfirmResponse)
def confirm_dossier_export(
    payload: DossierExportConfirmRequest,
    x_edit_lock_token: Optional[str] = Header(None, alias=EDIT_LOCK_HEADER),
    db: Session = Depends(get_db),
    # The service requires import_files.edit OR import_files.close (GENERAL_MANAGER exports and closes).
    current_user: User = Depends(require_permission(VIEW)),
):
    """
    CLO-03: Confirm the export of the comprehensive shipment dossier, advance progress to >=99.5%,
    close TSK-0903, dispatch TSK-0904, and post system notification.
    """
    _assert_closure_or_file_edit_lock(
        db, import_file_id=payload.import_file_id, user=current_user, lock_token=x_edit_lock_token
    )
    return confirm_dossier_export_service(db, payload, user=current_user.username, actor=current_user)


# ==============================================================================
# CLO-04: Official File Closure & Digital Archive Endpoints
# ==============================================================================

@router.get("/closure-precheck/{import_file_id}", response_model=ClosurePrecheckResponse)
def get_closure_precheck(
    import_file_id: int,
    db: Session = Depends(get_db),
    _user: User = Depends(require_permission(VIEW)),
):
    """
    CLO-04: Perform pre-closure audit checks across all 6 core pillars.
    """
    return get_closure_precheck_service(db, import_file_id)


@router.post("/official-close", response_model=OfficialClosureCertificateResponse, status_code=status.HTTP_201_CREATED)
def official_close_import_file(
    schema: FileClosureCreate,
    x_edit_lock_token: Optional[str] = Header(None, alias=EDIT_LOCK_HEADER),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission(CLOSE)),
):
    """
    CLO-04: Issue official closure certificate, lock file to 100% closed, advance lifecycle board to STEP_21.
    """
    _assert_closure_or_file_edit_lock(
        db, import_file_id=schema.import_file_id, user=current_user, lock_token=x_edit_lock_token
    )
    return official_close_import_file_service(db, schema, user=current_user.username, actor=current_user)


# ==============================================================================
# CLO-05: 36-Date Lifecycle Audit Timeline Endpoints
# ==============================================================================

@router.get("/audit-timeline/{import_file_id}/export.xlsx")
async def export_shipment_audit_timeline_xlsx(
    import_file_id: int,
    db: Session = Depends(get_db),
    _user: User = Depends(require_any_permission("audit_logs.view", "reports.export", "import_files.view")),
):
    """D12: Export shipment lifecycle audit timeline and revision log as an RTL XLSX workbook."""
    from .timeline_export_service import export_shipment_timeline_xlsx_bytes, safe_export_filename

    timeline = await run_in_threadpool(get_shipment_audit_timeline_service, db, import_file_id)
    xlsx_bytes = await run_in_threadpool(export_shipment_timeline_xlsx_bytes, timeline)
    filename = safe_export_filename(timeline.import_file_code)
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/audit-timeline/{import_file_id}", response_model=ShipmentAuditTimelineResponse)
def get_shipment_audit_timeline(
    import_file_id: int,
    db: Session = Depends(get_db),
    _user: User = Depends(require_permission(VIEW)),
):
    """
    CLO-05: Retrieve 36-date operational & financial audit timeline with vessel pulse & meeting directives.
    """
    return get_shipment_audit_timeline_service(db, import_file_id)


@router.post(
    "/audit-timeline/{import_file_id}/directives",
    dependencies=[Depends(require_record_edit_lock("import_files", id_param="import_file_id"))],
)
def update_audit_meeting_directives(
    import_file_id: int,
    payload: UpdateMeetingDirectivesPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission(EDIT)),
):
    """
    CLO-05: Save or update the meeting action directives and notes for the shipment timeline audit.
    """
    return update_audit_meeting_directives_service(
        db, import_file_id, payload.meeting_directives, user=current_user.username
    )


