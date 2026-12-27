"""FastAPI router for DEC-EXT-06/07 Stage 4 (PR-1D) delivery notes & read-only cutover projection."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from database.database import get_db
from modules.auth.permissions import require_permission
from modules.users.model import User

from .schemas import (
    CutoverProjectionResponse,
    DeliveryNoteCreate,
    DeliveryNoteLineCreate,
    DeliveryNoteLineResponse,
    DeliveryNoteLineUpdate,
    DeliveryNoteListResponse,
    DeliveryNoteResponse,
    DeliveryNoteStatus,
    DeliveryNoteUpdate,
)
from .service import DeliveryNotesService

router = APIRouter(
    prefix="/api/v1/delivery-notes",
    tags=["Delivery Notes"],
)


# ── Static sub-paths MUST be registered before /{delivery_note_id} ───────────


@router.get(
    "/cutover-projection/{import_file_id}",
    response_model=CutoverProjectionResponse,
)
def get_cutover_projection(
    import_file_id: int,
    current_user: User = Depends(require_permission("import_documentation.view")),
    db: Session = Depends(get_db),
):
    return DeliveryNotesService(db).get_cutover_projection(import_file_id)


@router.put("/lines/{dn_line_id}", response_model=DeliveryNoteLineResponse)
def update_delivery_note_line(
    dn_line_id: int,
    payload: DeliveryNoteLineUpdate,
    current_user: User = Depends(require_permission("import_documentation.upload")),
    db: Session = Depends(get_db),
):
    return DeliveryNotesService(db).update_line(
        dn_line_id, payload, actor=current_user.username
    )


@router.delete("/lines/{dn_line_id}")
def delete_delivery_note_line(
    dn_line_id: int,
    expected_version: Optional[int] = Query(None, ge=1),
    current_user: User = Depends(require_permission("import_documentation.upload")),
    db: Session = Depends(get_db),
):
    return DeliveryNotesService(db).delete_line(
        dn_line_id,
        actor=current_user.username,
        expected_version=expected_version,
    )


# ── Delivery Note Header CRUD & Confirm ──────────────────────────────────────


@router.get("", response_model=DeliveryNoteListResponse)
def list_delivery_notes(
    supplier_id: Optional[int] = Query(None, gt=0),
    import_file_id: Optional[int] = Query(None, gt=0),
    status: Optional[DeliveryNoteStatus] = Query(None),
    include_inactive: bool = Query(False),
    current_user: User = Depends(require_permission("import_documentation.view")),
    db: Session = Depends(get_db),
):
    return DeliveryNotesService(db).list_delivery_notes(
        supplier_id=supplier_id,
        import_file_id=import_file_id,
        status=status,
        include_inactive=include_inactive,
    )


@router.post("", response_model=DeliveryNoteResponse, status_code=201)
def create_delivery_note(
    payload: DeliveryNoteCreate,
    current_user: User = Depends(require_permission("import_documentation.upload")),
    db: Session = Depends(get_db),
):
    return DeliveryNotesService(db).create_delivery_note(
        payload, actor=current_user.username
    )


@router.get("/{delivery_note_id}", response_model=DeliveryNoteResponse)
def get_delivery_note(
    delivery_note_id: int,
    current_user: User = Depends(require_permission("import_documentation.view")),
    db: Session = Depends(get_db),
):
    return DeliveryNotesService(db).get_delivery_note(delivery_note_id)


@router.put("/{delivery_note_id}", response_model=DeliveryNoteResponse)
def update_delivery_note(
    delivery_note_id: int,
    payload: DeliveryNoteUpdate,
    current_user: User = Depends(require_permission("import_documentation.upload")),
    db: Session = Depends(get_db),
):
    return DeliveryNotesService(db).update_delivery_note(
        delivery_note_id, payload, actor=current_user.username
    )


@router.delete("/{delivery_note_id}", response_model=DeliveryNoteResponse)
def delete_delivery_note(
    delivery_note_id: int,
    expected_version: Optional[int] = Query(None, ge=1),
    current_user: User = Depends(require_permission("import_documentation.upload")),
    db: Session = Depends(get_db),
):
    return DeliveryNotesService(db).soft_delete_delivery_note(
        delivery_note_id,
        actor=current_user.username,
        expected_version=expected_version,
    )


@router.post("/{delivery_note_id}/confirm", response_model=DeliveryNoteResponse)
def confirm_delivery_note(
    delivery_note_id: int,
    expected_version: Optional[int] = Query(None, ge=1),
    current_user: User = Depends(require_permission("import_documentation.approve")),
    db: Session = Depends(get_db),
):
    return DeliveryNotesService(db).confirm_delivery_note(
        delivery_note_id,
        actor=current_user.username,
        expected_version=expected_version,
    )


@router.post(
    "/{delivery_note_id}/lines",
    response_model=DeliveryNoteLineResponse,
    status_code=201,
)
def add_delivery_note_line(
    delivery_note_id: int,
    payload: DeliveryNoteLineCreate,
    current_user: User = Depends(require_permission("import_documentation.upload")),
    db: Session = Depends(get_db),
):
    return DeliveryNotesService(db).add_line(
        delivery_note_id, payload, actor=current_user.username
    )
