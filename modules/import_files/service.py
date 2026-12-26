"""
Import Files Master Service (Unified Facade & Coordinator).

Decomposed into focused domain sub-services:
- import_file_lifecycle_service.py: Creation, formulas, transitions, cloning, batches, freight RFQ.
- import_file_hold_service.py: Hold codes, reasons, regulatory locks, halts, and release validations.
- import_file_cost_service.py: Master reports, landed cost summaries, customs duty references, export rows.
- import_file_payment_pathway_service.py: Payment pathway milestone gates and their status.

This coordinator file provides 100% backward compatibility for router.py, submodules, and tests.
"""

from datetime import date
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from modules.common.pagination import PageParams
from modules.common.system_messages import SysMsg
from modules.import_files.model import ImportFile
import modules.import_files.repository as repo
from modules.import_files.schemas import (
    ImportFileCreate,
    ImportFileUpdate,
    ImportFileResponse,
    ImportMasterReportSummary,
    CloneImportFileRequest,
    CreatePartialBatchRequest,
    CloseShipmentSubmit,
    ReopenShipmentSubmit,
)

# Re-exports from import_file_lifecycle_service
from modules.import_files.import_file_lifecycle_service import (
    STEP_INITIAL_CONFIG,
    STEP_INITIAL_NEXT_ACTION_CODES,
    COURIER_KG_PER_CBM,
    _next_action_fields,
    _phase_action,
    compute_file_formulas,
    create_import_file_service,
    update_import_file_service,
    close_shipment_service,
    reopen_shipment_service,
    clone_import_file_service,
    create_partial_batch_service,
    get_partial_batches_service,
    generate_freight_rfq_service,
)

# Re-exports from import_file_hold_service
from modules.import_files.import_file_hold_service import (
    hold_import_file_service,
    resume_import_file_service,
    validate_regulatory_clearance_lock,
    validate_release_readiness,
    apply_inspection_halt_service,
)

# Re-exports from import_file_cost_service
from modules.import_files.import_file_cost_service import (
    STATUS_TRANSLATIONS,
    STAGE_TRANSLATIONS,
    generate_master_report_service,
    get_landed_cost_summary_service,
    build_export_rows,
    normalize_modality,
    calculate_modality_freight_cost,
    calculate_estimated_freight_by_modality_service,
    check_budget_variance_service,
    MODALITY_SEA_FCL,
    MODALITY_SEA_LCL_COMMERCIAL,
    MODALITY_SEA_LCL_EXEMPT,
    MODALITY_AIR_COMMERCIAL,
    MODALITY_AIR_EXEMPT,
    MODALITY_COURIER_COMMERCIAL,
    MODALITY_COURIER_EXEMPT,
    MODALITY_SEA_BULK,
    MODALITY_LAND_ROAD,
)

# Re-exports from import_file_payment_pathway_service
from modules.import_files.import_file_payment_pathway_service import (
    enforce_payment_pathway_gate,
    get_payment_pathway_status_service,
)



# =========================================================================
# Query & Dashboard Services (Delegated to Repository)
# =========================================================================

def get_all_import_files_service(
    db: Session,
    include_inactive: bool = False,
    search: Optional[str] = None,
    company_id: Optional[int] = None,
    supplier_id: Optional[int] = None,
    status: Optional[str] = None,
    owner: Optional[str] = None,
    hs_code: Optional[str] = None,
    incoterm_code: Optional[str] = None,
    port_of_loading: Optional[str] = None,
    port_of_discharge: Optional[str] = None,
    shipment_mode: Optional[str] = None,
    carrier: Optional[str] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    parent_import_file_id: Optional[int] = None,
    is_partial_shipment: Optional[bool] = None,
) -> List[ImportFile]:
    """Retrieve all import files matching optional filters."""
    return repo.get_all_import_files(
        db,
        include_inactive=include_inactive,
        search=search,
        company_id=company_id,
        supplier_id=supplier_id,
        status=status,
        owner=owner,
        hs_code=hs_code,
        incoterm_code=incoterm_code,
        port_of_loading=port_of_loading,
        port_of_discharge=port_of_discharge,
        shipment_mode=shipment_mode,
        carrier=carrier,
        date_from=date_from,
        date_to=date_to,
        parent_import_file_id=parent_import_file_id,
        is_partial_shipment=is_partial_shipment,
    )


def get_paginated_import_files_service(
    db: Session,
    params: PageParams,
    *,
    search: Optional[str] = None,
    company_id: Optional[int] = None,
    supplier_id: Optional[int] = None,
    status: Optional[str] = None,
    owner: Optional[str] = None,
    hs_code: Optional[str] = None,
    incoterm_code: Optional[str] = None,
    port_of_loading: Optional[str] = None,
    port_of_discharge: Optional[str] = None,
    shipment_mode: Optional[str] = None,
    carrier: Optional[str] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    parent_import_file_id: Optional[int] = None,
    is_partial_shipment: Optional[bool] = None,
) -> dict:
    """Retrieve paginated import files with metadata and total count."""
    return repo.get_paginated_import_files(
        db,
        params,
        search=search,
        company_id=company_id,
        supplier_id=supplier_id,
        status=status,
        owner=owner,
        hs_code=hs_code,
        incoterm_code=incoterm_code,
        port_of_loading=port_of_loading,
        port_of_discharge=port_of_discharge,
        shipment_mode=shipment_mode,
        carrier=carrier,
        date_from=date_from,
        date_to=date_to,
        parent_import_file_id=parent_import_file_id,
        is_partial_shipment=is_partial_shipment,
    )


def get_search_insights_service(
    db: Session,
    *,
    include_inactive: bool = False,
    search: Optional[str] = None,
    company_id: Optional[int] = None,
    supplier_id: Optional[int] = None,
    status: Optional[str] = None,
    owner: Optional[str] = None,
    hs_code: Optional[str] = None,
    incoterm_code: Optional[str] = None,
    port_of_loading: Optional[str] = None,
    port_of_discharge: Optional[str] = None,
    shipment_mode: Optional[str] = None,
    carrier: Optional[str] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    parent_import_file_id: Optional[int] = None,
    is_partial_shipment: Optional[bool] = None,
) -> dict:
    """Retrieve aggregated counts and facets for the active search criteria."""
    return repo.get_search_insights(
        db,
        include_inactive=include_inactive,
        search=search,
        company_id=company_id,
        supplier_id=supplier_id,
        status=status,
        owner=owner,
        hs_code=hs_code,
        incoterm_code=incoterm_code,
        port_of_loading=port_of_loading,
        port_of_discharge=port_of_discharge,
        shipment_mode=shipment_mode,
        carrier=carrier,
        date_from=date_from,
        date_to=date_to,
        parent_import_file_id=parent_import_file_id,
        is_partial_shipment=is_partial_shipment,
    )


def get_operational_dashboard_data_service(
    db: Session,
    phase: Optional[str] = None,
    priority: Optional[str] = None,
    broker_id: Optional[int] = None,
    broker_name: Optional[str] = None,
    search: Optional[str] = None,
) -> dict:
    """Retrieve operational dashboard summary metrics and distributions."""
    return repo.get_operational_dashboard_data(
        db,
        phase=phase,
        priority=priority,
        broker_id=broker_id,
        broker_name=broker_name,
        search=search,
    )


def get_import_file_by_id_service(db: Session, import_file_id: int) -> Optional[ImportFile]:
    """Get import file by its integer ID."""
    return repo.get_import_file_by_id(db, import_file_id)


def get_import_file_by_code_service(
    db: Session, import_file_code: str, include_inactive: bool = False
) -> Optional[ImportFile]:
    """Get import file by its business code (e.g. IMP-2026-0001)."""
    return repo.get_import_file_by_code(db, import_file_code, include_inactive=include_inactive)


def soft_delete_import_file_service(db: Session, import_file_id: int) -> bool:
    """Soft delete an import file."""
    return repo.soft_delete_import_file(db, import_file_id)


def audit_import_files_po_consistency(db: Session) -> Dict[str, Any]:
    """
    Read-only audit query that scans existing ImportFile records and checks for
    any multi-PO exporter/importer or allocation consistency violations without
    modifying or deleting any data.
    """
    from modules.import_files.validators import check_po_fully_allocated_to_other_file
    from modules.purchase_orders.model import PurchaseOrder

    files = db.query(ImportFile).filter(ImportFile.is_active == True).all()
    total_scanned = len(files)
    files_with_pos = 0
    violations = []

    for f in files:
        po_ids = f.po_ids
        if not po_ids or not isinstance(po_ids, list):
            continue
        files_with_pos += 1

        file_issues = []

        # 1. Check duplicates
        seen = set()
        duplicates = []
        for pid in po_ids:
            if pid in seen:
                if pid not in duplicates:
                    duplicates.append(pid)
            seen.add(pid)
        for dup in duplicates:
            file_issues.append({
                "po_id": dup,
                "po_number": f"PO-{dup}",
                "reason": "DUPLICATE",
                "detail_ar": f"معرف أمر الشراء {dup} مكرر في قائمة الشحنة.",
                "detail_en": f"Purchase order ID {dup} is duplicated in the file's po_ids.",
            })

        # 2. Check existence
        unique_pids = list(dict.fromkeys(po_ids))
        pos = db.query(PurchaseOrder).filter(PurchaseOrder.po_id.in_(unique_pids)).all()
        pos_by_id = {p.po_id: p for p in pos}

        for pid in unique_pids:
            if pid not in pos_by_id:
                file_issues.append({
                    "po_id": pid,
                    "po_number": None,
                    "reason": "NOT_FOUND",
                    "detail_ar": f"أمر الشراء برقم المعرف {pid} غير موجود في النظام.",
                    "detail_en": f"Purchase order with ID {pid} was not found in database.",
                })

        # 3. Check company and supplier consistency
        for p in pos:
            if f.company_id and p.company_id != f.company_id:
                file_issues.append({
                    "po_id": p.po_id,
                    "po_number": p.po_number,
                    "reason": "WRONG_COMPANY",
                    "detail_ar": f"أمر الشراء '{p.po_number}' يتبع للشركة {p.company_id} بينما الشحنة تتبع للشركة {f.company_id}.",
                    "detail_en": f"Purchase order '{p.po_number}' belongs to company {p.company_id}, file belongs to {f.company_id}.",
                })
            if f.supplier_id and p.supplier_id != f.supplier_id:
                file_issues.append({
                    "po_id": p.po_id,
                    "po_number": p.po_number,
                    "reason": "WRONG_SUPPLIER",
                    "detail_ar": f"أمر الشراء '{p.po_number}' يتبع للمورد {p.supplier_id} بينما الشحنة تتبع للمورد {f.supplier_id}.",
                    "detail_en": f"Purchase order '{p.po_number}' belongs to supplier {p.supplier_id}, file belongs to {f.supplier_id}.",
                })

            # Check allocation to other files
            is_alloc, alloc_ar, alloc_en = check_po_fully_allocated_to_other_file(
                db, p, current_file_id=f.import_file_id
            )
            if is_alloc:
                file_issues.append({
                    "po_id": p.po_id,
                    "po_number": p.po_number,
                    "reason": "FULLY_ALLOCATED",
                    "detail_ar": alloc_ar,
                    "detail_en": alloc_en,
                })

        if file_issues:
            violations.append({
                "import_file_id": f.import_file_id,
                "import_file_code": f.import_file_code,
                "custom_file_number": f.custom_file_number,
                "company_id": f.company_id,
                "company_name": f.company_name,
                "supplier_id": f.supplier_id,
                "supplier_name": f.supplier_name,
                "po_ids": f.po_ids,
                "issues": file_issues,
            })

    return {
        "total_files_scanned": total_scanned,
        "files_with_pos": files_with_pos,
        "violating_files_count": len(violations),
        "compliant_files_count": files_with_pos - len(violations),
        "violations": violations,
    }


def get_eligible_purchase_orders_service(
    db: Session,
    company_id: Optional[int] = None,
    supplier_id: Optional[int] = None,
    current_file_id: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """
    Returns active, uncancelled purchase orders eligible to be linked to an import file.
    Filters by company_id and supplier_id (if specified) and filters out POs already
    fully allocated to other import files.
    """
    from modules.import_files.validators import check_po_fully_allocated_to_other_file
    from modules.purchase_orders.model import PurchaseOrder

    query = db.query(PurchaseOrder).filter(
        PurchaseOrder.is_active == True,
        PurchaseOrder.status != "CANCELLED",
    )
    if company_id is not None:
        query = query.filter(PurchaseOrder.company_id == company_id)
    if supplier_id is not None:
        query = query.filter(PurchaseOrder.supplier_id == supplier_id)

    candidates = query.order_by(PurchaseOrder.po_number.asc()).all()
    eligible = []

    for po in candidates:
        is_alloc, _, _ = check_po_fully_allocated_to_other_file(
            db, po, current_file_id=current_file_id
        )
        if not is_alloc:
            eligible.append({
                "po_id": po.po_id,
                "po_number": po.po_number,
                "proforma_invoice_number": po.proforma_invoice_number,
                "company_id": po.company_id,
                "supplier_id": po.supplier_id,
                "total_amount_fob": float(po.total_amount_fob or 0.0),
                "currency_id": po.currency_id,
                "status": po.status,
                "fulfillment_status": po.fulfillment_status,
                "import_file_id": po.import_file_id,
            })

    return eligible


__all__ = [
    # Lifecycle constants & helpers
    "STEP_INITIAL_CONFIG",
    "STEP_INITIAL_NEXT_ACTION_CODES",
    "COURIER_KG_PER_CBM",
    "_next_action_fields",
    "_phase_action",
    "compute_file_formulas",
    # Lifecycle mutations
    "create_import_file_service",
    "update_import_file_service",
    "close_shipment_service",
    "reopen_shipment_service",
    "clone_import_file_service",
    "create_partial_batch_service",
    "get_partial_batches_service",
    "generate_freight_rfq_service",
    # Holds & regulatory locks
    "hold_import_file_service",
    "resume_import_file_service",
    "validate_regulatory_clearance_lock",
    "validate_release_readiness",
    "apply_inspection_halt_service",
    # Cost & Reporting
    "STATUS_TRANSLATIONS",
    "STAGE_TRANSLATIONS",
    "generate_master_report_service",
    "get_landed_cost_summary_service",
    "build_export_rows",
    "normalize_modality",
    "calculate_modality_freight_cost",
    "calculate_estimated_freight_by_modality_service",
    "check_budget_variance_service",
    "MODALITY_SEA_FCL",
    "MODALITY_SEA_LCL_COMMERCIAL",
    "MODALITY_SEA_LCL_EXEMPT",
    "MODALITY_AIR_COMMERCIAL",
    "MODALITY_AIR_EXEMPT",
    "MODALITY_COURIER_COMMERCIAL",
    "MODALITY_COURIER_EXEMPT",
    "MODALITY_SEA_BULK",
    "MODALITY_LAND_ROAD",
    # Query & Repo delegates
    "get_all_import_files_service",
    "get_paginated_import_files_service",
    "get_search_insights_service",
    "get_operational_dashboard_data_service",
    "get_import_file_by_id_service",
    "get_import_file_by_code_service",
    "soft_delete_import_file_service",
    "audit_import_files_po_consistency",
    "get_eligible_purchase_orders_service",
]
