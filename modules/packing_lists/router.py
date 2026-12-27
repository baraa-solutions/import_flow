"""FastAPI router for DEC-EXT-06/07 Stage 3 (PR-1C) packing lists, handling units & lot evidence."""

from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from database.database import get_db
from modules.auth.permissions import require_permission
from modules.users.model import User

from .schemas import (
    HandlingUnitContentCreate,
    HandlingUnitContentResponse,
    HandlingUnitContentUpdate,
    HandlingUnitCreate,
    HandlingUnitResponse,
    HandlingUnitUpdate,
    PackingListCreate,
    PackingListListResponse,
    PackingListResponse,
    PackingListStatus,
    PackingListUpdate,
    PackingLotRecordCreate,
    PackingLotRecordResponse,
    PackingLotRecordUpdate,
)
from .service import PackingListsService

router = APIRouter(
    prefix="/api/v1/packing-lists",
    tags=["Packing Lists"],
)


# ── Static sub-paths MUST be registered before /{packing_list_id} ────────────


@router.put("/units/{handling_unit_id}", response_model=HandlingUnitResponse)
def update_handling_unit(
    handling_unit_id: int,
    payload: HandlingUnitUpdate,
    current_user: User = Depends(require_permission("import_documentation.upload")),
    db: Session = Depends(get_db),
):
    return PackingListsService(db).update_unit(
        handling_unit_id, payload, actor=current_user.username
    )


@router.delete("/units/{handling_unit_id}")
def delete_handling_unit(
    handling_unit_id: int,
    current_user: User = Depends(require_permission("import_documentation.upload")),
    db: Session = Depends(get_db),
):
    return PackingListsService(db).delete_unit(
        handling_unit_id, actor=current_user.username
    )


@router.post(
    "/units/{handling_unit_id}/contents",
    response_model=HandlingUnitContentResponse,
    status_code=201,
)
def add_handling_unit_content(
    handling_unit_id: int,
    payload: HandlingUnitContentCreate,
    current_user: User = Depends(require_permission("import_documentation.upload")),
    db: Session = Depends(get_db),
):
    return PackingListsService(db).add_content(
        handling_unit_id, payload, actor=current_user.username
    )


@router.put("/contents/{content_id}", response_model=HandlingUnitContentResponse)
def update_handling_unit_content(
    content_id: int,
    payload: HandlingUnitContentUpdate,
    current_user: User = Depends(require_permission("import_documentation.upload")),
    db: Session = Depends(get_db),
):
    return PackingListsService(db).update_content(
        content_id, payload, actor=current_user.username
    )


@router.delete("/contents/{content_id}")
def delete_handling_unit_content(
    content_id: int,
    current_user: User = Depends(require_permission("import_documentation.upload")),
    db: Session = Depends(get_db),
):
    return PackingListsService(db).delete_content(
        content_id, actor=current_user.username
    )


@router.put("/lots/{lot_record_id}", response_model=PackingLotRecordResponse)
def update_packing_lot_record(
    lot_record_id: int,
    payload: PackingLotRecordUpdate,
    current_user: User = Depends(require_permission("import_documentation.upload")),
    db: Session = Depends(get_db),
):
    return PackingListsService(db).update_lot_record(
        lot_record_id, payload, actor=current_user.username
    )


@router.delete("/lots/{lot_record_id}")
def delete_packing_lot_record(
    lot_record_id: int,
    current_user: User = Depends(require_permission("import_documentation.upload")),
    db: Session = Depends(get_db),
):
    return PackingListsService(db).delete_lot_record(
        lot_record_id, actor=current_user.username
    )


# ── Packing List Header CRUD & Confirm ───────────────────────────────────────


@router.get("", response_model=PackingListListResponse)
def list_packing_lists(
    supplier_id: Optional[int] = Query(None, gt=0),
    import_file_id: Optional[int] = Query(None, gt=0),
    invoice_id: Optional[int] = Query(None, gt=0),
    status: Optional[PackingListStatus] = Query(None),
    include_inactive: bool = Query(False),
    current_user: User = Depends(require_permission("import_documentation.view")),
    db: Session = Depends(get_db),
):
    return PackingListsService(db).list_packing_lists(
        supplier_id=supplier_id,
        import_file_id=import_file_id,
        invoice_id=invoice_id,
        status=status,
        include_inactive=include_inactive,
    )


@router.post("", response_model=PackingListResponse, status_code=201)
def create_packing_list(
    payload: PackingListCreate,
    current_user: User = Depends(require_permission("import_documentation.upload")),
    db: Session = Depends(get_db),
):
    return PackingListsService(db).create_packing_list(
        payload, actor=current_user.username
    )


@router.get("/{packing_list_id}", response_model=PackingListResponse)
def get_packing_list(
    packing_list_id: int,
    current_user: User = Depends(require_permission("import_documentation.view")),
    db: Session = Depends(get_db),
):
    return PackingListsService(db).get_packing_list_response(packing_list_id)


@router.put("/{packing_list_id}", response_model=PackingListResponse)
def update_packing_list(
    packing_list_id: int,
    payload: PackingListUpdate,
    current_user: User = Depends(require_permission("import_documentation.upload")),
    db: Session = Depends(get_db),
):
    return PackingListsService(db).update_packing_list(
        packing_list_id, payload, actor=current_user.username
    )


@router.delete("/{packing_list_id}", response_model=PackingListResponse)
def delete_packing_list(
    packing_list_id: int,
    expected_version: Optional[int] = Query(None, ge=1),
    current_user: User = Depends(require_permission("import_documentation.upload")),
    db: Session = Depends(get_db),
):
    return PackingListsService(db).soft_delete_packing_list(
        packing_list_id,
        actor=current_user.username,
        expected_version=expected_version,
    )


@router.post("/{packing_list_id}/confirm", response_model=PackingListResponse)
def confirm_packing_list(
    packing_list_id: int,
    expected_version: Optional[int] = Query(None, ge=1),
    current_user: User = Depends(require_permission("import_documentation.approve")),
    db: Session = Depends(get_db),
):
    return PackingListsService(db).confirm_packing_list(
        packing_list_id,
        actor=current_user.username,
        expected_version=expected_version,
    )


@router.post(
    "/{packing_list_id}/units",
    response_model=HandlingUnitResponse,
    status_code=201,
)
def add_handling_unit(
    packing_list_id: int,
    payload: HandlingUnitCreate,
    current_user: User = Depends(require_permission("import_documentation.upload")),
    db: Session = Depends(get_db),
):
    return PackingListsService(db).add_unit(
        packing_list_id, payload, actor=current_user.username
    )


@router.get(
    "/{packing_list_id}/lots",
    response_model=List[PackingLotRecordResponse],
)
def list_packing_lot_records(
    packing_list_id: int,
    handling_unit_id: Optional[int] = Query(None, gt=0),
    unlinked_only: bool = Query(False),
    current_user: User = Depends(require_permission("import_documentation.view")),
    db: Session = Depends(get_db),
):
    return PackingListsService(db).list_lot_records(
        packing_list_id,
        handling_unit_id=handling_unit_id,
        unlinked_only=unlinked_only,
    )


@router.post(
    "/{packing_list_id}/lots",
    response_model=PackingLotRecordResponse,
    status_code=201,
)
def add_packing_lot_record(
    packing_list_id: int,
    payload: PackingLotRecordCreate,
    current_user: User = Depends(require_permission("import_documentation.upload")),
    db: Session = Depends(get_db),
):
    return PackingListsService(db).add_lot_record(
        packing_list_id, payload, actor=current_user.username
    )
