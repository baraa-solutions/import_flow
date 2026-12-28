"""FastAPI router for Batch 1 optional EGS tool (PR-1E).

Mounted at `/api/v1/egs-codes`. Reuses existing `master_data.*` / `reports.view` /
`import_documentation.*` permissions (zero new permissions, zero RBAC-176 drift).
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from database.database import get_db
from modules.auth.permissions import require_any_permission, require_permission
from modules.users.model import User

from .schemas import (
    EgsCodeMappingCreate,
    EgsCodeMappingListResponse,
    EgsCodeMappingResponse,
    EgsCodeMappingUpdate,
    EgsImportApplyResponse,
    EgsImportPreviewResponse,
    EgsLookupResponse,
    EgsPreExportSummaryResponse,
    EgsTrackingStatus,
)
from .service import EgsCodesService
from .validators import EGS_MAX_UPLOAD_BYTES, egs_error

router = APIRouter(
    prefix="/api/v1/egs-codes",
    tags=["EGS Codes"],
)


async def _read_bounded_upload(upload: UploadFile) -> bytes:
    """Read upload with hard cap so oversized files are rejected before allocating full memory."""
    chunk_limit = EGS_MAX_UPLOAD_BYTES + 1
    data = await upload.read(chunk_limit)
    if len(data) > EGS_MAX_UPLOAD_BYTES:
        raise egs_error(413, "EGS_UPLOAD_TOO_LARGE")
    return data


# ── Static sub-paths MUST be registered before /{egs_mapping_id} ─────────────


@router.get("/lookup", response_model=EgsLookupResponse)
def lookup_egs_code(
    import_company_id: int = Query(..., gt=0),
    supplier_id: int = Query(..., gt=0),
    supplier_item_code: str = Query(..., min_length=1, max_length=100),
    current_user: User = Depends(
        require_any_permission("reports.view", "import_documentation.view")
    ),
    db: Session = Depends(get_db),
):
    return EgsCodesService(db).lookup(
        import_company_id=import_company_id,
        supplier_id=supplier_id,
        supplier_item_code=supplier_item_code,
    )


@router.get("/pre-export-summary", response_model=EgsPreExportSummaryResponse)
def get_pre_export_summary(
    import_company_id: Optional[int] = Query(None, gt=0),
    supplier_id: Optional[int] = Query(None, gt=0),
    tracking_status: Optional[EgsTrackingStatus] = Query(None),
    current_user: User = Depends(
        require_any_permission("reports.view", "import_documentation.view")
    ),
    db: Session = Depends(get_db),
):
    return EgsCodesService(db).pre_export_summary(
        import_company_id=import_company_id,
        supplier_id=supplier_id,
        tracking_status=tracking_status,
    )


@router.get("/export-xlsx")
def export_egs_xlsx(
    import_company_id: Optional[int] = Query(None, gt=0),
    supplier_id: Optional[int] = Query(None, gt=0),
    tracking_status: Optional[EgsTrackingStatus] = Query(None),
    current_user: User = Depends(
        require_any_permission("reports.view", "import_documentation.view")
    ),
    db: Session = Depends(get_db),
):
    content = EgsCodesService(db).export_xlsx_bytes(
        import_company_id=import_company_id,
        supplier_id=supplier_id,
        tracking_status=tracking_status,
    )
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="EGS_Codes.xlsx"'},
    )


@router.post("/import-preview", response_model=EgsImportPreviewResponse)
async def preview_egs_import(
    file: UploadFile = File(...),
    import_company_id: Optional[int] = Form(None, gt=0),
    supplier_id: Optional[int] = Form(None, gt=0),
    current_user: User = Depends(
        require_any_permission("master_data.edit", "import_documentation.upload")
    ),
    db: Session = Depends(get_db),
):
    data = await _read_bounded_upload(file)
    return await run_in_threadpool(
        EgsCodesService(db).preview_import,
        file_bytes=data,
        filename=file.filename,
        import_company_id=import_company_id,
        supplier_id=supplier_id,
    )


@router.post("/import-apply", response_model=EgsImportApplyResponse)
async def apply_egs_import(
    file: UploadFile = File(...),
    import_company_id: Optional[int] = Form(None, gt=0),
    supplier_id: Optional[int] = Form(None, gt=0),
    tracking_status: Optional[EgsTrackingStatus] = Form(None),
    current_user: User = Depends(
        require_any_permission("import_documentation.approve", "master_data.edit")
    ),
    db: Session = Depends(get_db),
):
    data = await _read_bounded_upload(file)
    return await run_in_threadpool(
        EgsCodesService(db).apply_import,
        file_bytes=data,
        filename=file.filename,
        import_company_id=import_company_id,
        supplier_id=supplier_id,
        tracking_status=tracking_status,
        actor=current_user.username,
    )


# ── CRUD ─────────────────────────────────────────────────────────────────────


@router.get("", response_model=EgsCodeMappingListResponse)
def list_egs_mappings(
    import_company_id: Optional[int] = Query(None, gt=0),
    supplier_id: Optional[int] = Query(None, gt=0),
    tracking_status: Optional[EgsTrackingStatus] = Query(None),
    include_inactive: bool = Query(False),
    current_user: User = Depends(
        require_any_permission("reports.view", "import_documentation.view")
    ),
    db: Session = Depends(get_db),
):
    return EgsCodesService(db).list_mappings(
        import_company_id=import_company_id,
        supplier_id=supplier_id,
        tracking_status=tracking_status,
        include_inactive=include_inactive,
    )


@router.post("", response_model=EgsCodeMappingResponse, status_code=201)
def create_egs_mapping(
    payload: EgsCodeMappingCreate,
    current_user: User = Depends(
        require_any_permission("master_data.edit", "import_documentation.upload")
    ),
    db: Session = Depends(get_db),
):
    return EgsCodesService(db).create_mapping(payload, actor=current_user.username)


@router.get("/{egs_mapping_id}", response_model=EgsCodeMappingResponse)
def get_egs_mapping(
    egs_mapping_id: int,
    current_user: User = Depends(
        require_any_permission("reports.view", "import_documentation.view")
    ),
    db: Session = Depends(get_db),
):
    return EgsCodesService(db).get_mapping(egs_mapping_id)


@router.put("/{egs_mapping_id}", response_model=EgsCodeMappingResponse)
def update_egs_mapping(
    egs_mapping_id: int,
    payload: EgsCodeMappingUpdate,
    current_user: User = Depends(
        require_any_permission("master_data.edit", "import_documentation.upload")
    ),
    db: Session = Depends(get_db),
):
    return EgsCodesService(db).update_mapping(
        egs_mapping_id, payload, actor=current_user.username
    )


@router.delete("/{egs_mapping_id}", response_model=EgsCodeMappingResponse)
def delete_egs_mapping(
    egs_mapping_id: int,
    expected_version: Optional[int] = Query(None, ge=1),
    current_user: User = Depends(require_permission("master_data.delete")),
    db: Session = Depends(get_db),
):
    return EgsCodesService(db).soft_delete_mapping(
        egs_mapping_id,
        actor=current_user.username,
        expected_version=expected_version,
    )
