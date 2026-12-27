"""FastAPI router for DEC-EXT-06/07 Stage 2 (PR-1B) supplier invoices."""

from __future__ import annotations

from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from database.database import get_db
from modules.auth.permissions import require_permission
from modules.users.model import User

from .schemas import (
    LegacyBackfillDryRunResponse,
    OpenBalanceAgingResponse,
    PoLineInvoiceAllocationCreate,
    PoLineInvoiceAllocationResponse,
    PoLineInvoiceAllocationUpdate,
    SpawnShortfallShipmentRequest,
    SupplierInvoiceChargeCreate,
    SupplierInvoiceChargeResponse,
    SupplierInvoiceChargeUpdate,
    SupplierInvoiceCreate,
    SupplierInvoiceLineCreate,
    SupplierInvoiceLineResponse,
    SupplierInvoiceLineUpdate,
    SupplierInvoiceListResponse,
    SupplierInvoiceResponse,
    SupplierInvoiceReviseRequest,
    SupplierInvoiceSwiftExceptionResponse,
    SupplierInvoiceUpdate,
    SwiftOverrideRequest,
)
from .service import SupplierInvoicesService

router = APIRouter(
    prefix="/api/v1/supplier-invoices",
    tags=["Supplier Invoices"],
)


# ── Static sub-paths MUST be registered before /{invoice_id} ─────────────────


@router.get("/open-balances-aging", response_model=OpenBalanceAgingResponse)
def get_open_balances_aging(
    supplier_id: Optional[int] = Query(None, gt=0),
    import_file_id: Optional[int] = Query(None, gt=0),
    currency_code: Optional[str] = Query(None, min_length=3, max_length=3),
    as_of_date: Optional[date] = Query(None),
    current_user: User = Depends(require_permission("supplier_invoices.view")),
    db: Session = Depends(get_db),
):
    return SupplierInvoicesService(db).get_open_balances_aging(
        supplier_id=supplier_id,
        import_file_id=import_file_id,
        currency_code=currency_code,
        as_of_date=as_of_date,
    )


@router.get("/legacy-backfill/dry-run", response_model=LegacyBackfillDryRunResponse)
def get_legacy_backfill_dry_run(
    current_user: User = Depends(require_permission("supplier_invoices.view")),
    db: Session = Depends(get_db),
):
    return SupplierInvoicesService(db).analyze_legacy_backfill_dry_run()


# ── Line & Charge & Allocation single-ID mutation routes (EditLock friendly) ─


@router.put("/lines/{invoice_line_id}", response_model=SupplierInvoiceLineResponse)
def update_invoice_line(
    invoice_line_id: int,
    payload: SupplierInvoiceLineUpdate,
    current_user: User = Depends(require_permission("supplier_invoices.manage")),
    db: Session = Depends(get_db),
):
    return SupplierInvoicesService(db).update_line(
        invoice_line_id, payload, actor=current_user.username
    )


@router.delete("/lines/{invoice_line_id}")
def delete_invoice_line(
    invoice_line_id: int,
    current_user: User = Depends(require_permission("supplier_invoices.manage")),
    db: Session = Depends(get_db),
):
    return SupplierInvoicesService(db).delete_line(
        invoice_line_id, actor=current_user.username
    )


@router.put("/charges/{charge_id}", response_model=SupplierInvoiceChargeResponse)
def update_invoice_charge(
    charge_id: int,
    payload: SupplierInvoiceChargeUpdate,
    current_user: User = Depends(require_permission("supplier_invoices.manage")),
    db: Session = Depends(get_db),
):
    return SupplierInvoicesService(db).update_charge(
        charge_id, payload, actor=current_user.username
    )


@router.delete("/charges/{charge_id}")
def delete_invoice_charge(
    charge_id: int,
    current_user: User = Depends(require_permission("supplier_invoices.manage")),
    db: Session = Depends(get_db),
):
    return SupplierInvoicesService(db).delete_charge(
        charge_id, actor=current_user.username
    )


@router.get("/allocations", response_model=List[PoLineInvoiceAllocationResponse])
def list_po_line_invoice_allocations(
    po_id: Optional[int] = Query(None, gt=0),
    po_line_item_id: Optional[int] = Query(None, gt=0),
    invoice_line_id: Optional[int] = Query(None, gt=0),
    current_user: User = Depends(require_permission("supplier_invoices.view")),
    db: Session = Depends(get_db),
):
    return SupplierInvoicesService(db).list_allocations(
        po_id=po_id,
        po_line_item_id=po_line_item_id,
        invoice_line_id=invoice_line_id,
    )


@router.post("/allocations", response_model=PoLineInvoiceAllocationResponse, status_code=201)
def create_po_line_invoice_allocation(
    payload: PoLineInvoiceAllocationCreate,
    current_user: User = Depends(require_permission("supplier_invoices.manage")),
    db: Session = Depends(get_db),
):
    return SupplierInvoicesService(db).create_allocation(
        payload, actor=current_user.username
    )


@router.put("/allocations/{allocation_id}", response_model=PoLineInvoiceAllocationResponse)
def update_po_line_invoice_allocation(
    allocation_id: int,
    payload: PoLineInvoiceAllocationUpdate,
    current_user: User = Depends(require_permission("supplier_invoices.manage")),
    db: Session = Depends(get_db),
):
    return SupplierInvoicesService(db).update_allocation(
        allocation_id, payload, actor=current_user.username
    )


@router.delete("/allocations/{allocation_id}")
def delete_po_line_invoice_allocation(
    allocation_id: int,
    current_user: User = Depends(require_permission("supplier_invoices.manage")),
    db: Session = Depends(get_db),
):
    return SupplierInvoicesService(db).delete_allocation(
        allocation_id, actor=current_user.username
    )


# ── Supplier Invoice Header CRUD & Workflows ─────────────────────────────────


@router.get("", response_model=SupplierInvoiceListResponse)
def list_supplier_invoices(
    supplier_id: Optional[int] = Query(None, gt=0),
    import_file_id: Optional[int] = Query(None, gt=0),
    invoice_role: Optional[str] = Query(None),
    approval_status: Optional[str] = Query(None),
    currency_code: Optional[str] = Query(None, min_length=3, max_length=3),
    include_inactive: bool = Query(False),
    current_user: User = Depends(require_permission("supplier_invoices.view")),
    db: Session = Depends(get_db),
):
    return SupplierInvoicesService(db).list_invoices(
        supplier_id=supplier_id,
        import_file_id=import_file_id,
        invoice_role=invoice_role,
        approval_status=approval_status,
        currency_code=currency_code,
        include_inactive=include_inactive,
    )


@router.post("", response_model=SupplierInvoiceResponse, status_code=201)
def create_supplier_invoice(
    payload: SupplierInvoiceCreate,
    current_user: User = Depends(require_permission("supplier_invoices.manage")),
    db: Session = Depends(get_db),
):
    return SupplierInvoicesService(db).create_invoice(payload, actor=current_user.username)


@router.get("/{invoice_id}", response_model=SupplierInvoiceResponse)
def get_supplier_invoice(
    invoice_id: int,
    current_user: User = Depends(require_permission("supplier_invoices.view")),
    db: Session = Depends(get_db),
):
    return SupplierInvoicesService(db).get_invoice_response(invoice_id)


@router.put("/{invoice_id}", response_model=SupplierInvoiceResponse)
def update_supplier_invoice(
    invoice_id: int,
    payload: SupplierInvoiceUpdate,
    current_user: User = Depends(require_permission("supplier_invoices.manage")),
    db: Session = Depends(get_db),
):
    return SupplierInvoicesService(db).update_invoice(
        invoice_id, payload, actor=current_user.username
    )


@router.delete("/{invoice_id}", response_model=SupplierInvoiceResponse)
def delete_supplier_invoice(
    invoice_id: int,
    expected_version: Optional[int] = Query(None, ge=1),
    current_user: User = Depends(require_permission("supplier_invoices.manage")),
    db: Session = Depends(get_db),
):
    return SupplierInvoicesService(db).soft_delete_invoice(
        invoice_id, actor=current_user.username, expected_version=expected_version
    )


@router.post("/{invoice_id}/lines", response_model=SupplierInvoiceLineResponse, status_code=201)
def add_invoice_line(
    invoice_id: int,
    payload: SupplierInvoiceLineCreate,
    current_user: User = Depends(require_permission("supplier_invoices.manage")),
    db: Session = Depends(get_db),
):
    return SupplierInvoicesService(db).add_line(
        invoice_id, payload, actor=current_user.username
    )


@router.post("/{invoice_id}/charges", response_model=SupplierInvoiceChargeResponse, status_code=201)
def add_invoice_charge(
    invoice_id: int,
    payload: SupplierInvoiceChargeCreate,
    current_user: User = Depends(require_permission("supplier_invoices.manage")),
    db: Session = Depends(get_db),
):
    return SupplierInvoicesService(db).add_charge(
        invoice_id, payload, actor=current_user.username
    )


@router.post("/{invoice_id}/revise", response_model=SupplierInvoiceResponse, status_code=201)
def revise_supplier_invoice(
    invoice_id: int,
    payload: SupplierInvoiceReviseRequest,
    current_user: User = Depends(require_permission("supplier_invoices.manage")),
    db: Session = Depends(get_db),
):
    return SupplierInvoicesService(db).revise_invoice(
        invoice_id, payload, actor=current_user.username
    )


@router.post("/{invoice_id}/approve", response_model=SupplierInvoiceResponse)
def approve_supplier_invoice(
    invoice_id: int,
    current_user: User = Depends(require_permission("supplier_invoices.approve")),
    db: Session = Depends(get_db),
):
    return SupplierInvoicesService(db).approve_invoice(
        invoice_id, actor=current_user.username
    )


@router.post(
    "/{invoice_id}/swift-override",
    response_model=SupplierInvoiceSwiftExceptionResponse,
    status_code=201,
)
def override_supplier_invoice_swift_mismatch(
    invoice_id: int,
    payload: SwiftOverrideRequest,
    current_user: User = Depends(require_permission("supplier_invoices.swift_override")),
    db: Session = Depends(get_db),
):
    return SupplierInvoicesService(db).record_swift_override(
        invoice_id, payload, actor=current_user.username
    )


@router.post(
    "/{invoice_id}/spawn-shortfall-shipment",
    response_model=SupplierInvoiceResponse,
    status_code=201,
)
def spawn_shortfall_second_shipment(
    invoice_id: int,
    payload: SpawnShortfallShipmentRequest,
    current_user: User = Depends(require_permission("supplier_invoices.manage")),
    db: Session = Depends(get_db),
):
    return SupplierInvoicesService(db).spawn_shortfall_shipment(
        invoice_id, payload, actor=current_user.username
    )
