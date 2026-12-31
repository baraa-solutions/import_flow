import math
import re
from typing import List, Optional

from fastapi import APIRouter, Depends, Query, status, UploadFile, File
from modules.common.audit_stamp import SYSTEM_ACTOR
from modules.common.upload_guard import (
    MASTER_DATA_MAX_UPLOAD_BYTES,
    read_master_data_excel_upload,
)
from modules.auth.router import get_current_user
from modules.auth.permissions import require_permission
from modules.users.model import User
from sqlalchemy.orm import Session

from database.database import get_db
from modules.projects.schemas import ProjectCreate, ProjectResponse, ProjectUpdate
from modules.projects.service import ProjectService
from utils.export_import_helper import MasterDataExportImportHelper

router = APIRouter(prefix="/api/v1/projects", tags=["Projects Module"], dependencies=[Depends(get_current_user)])


@router.get("", response_model=List[ProjectResponse], dependencies=[Depends(require_permission("master_data.view"))])
def get_all_projects(
    include_inactive: bool = Query(False, description="Include inactive projects"),
    status_filter: Optional[str] = Query(None, alias="status", description="Filter by status (Open, Closed, On Hold)"),
    company_id: Optional[int] = Query(None, description="Filter by Import Company ID"),
    supplier_id: Optional[int] = Query(None, description="Filter by Supplier ID"),
    search: Optional[str] = Query(None, description="Search by code, name or owner"),
    db: Session = Depends(get_db),
):
    service = ProjectService(db)
    return service.get_all(
        include_inactive=include_inactive,
        status_filter=status_filter,
        company_id=company_id,
        supplier_id=supplier_id,
        search=search,
    )


# ==================================================
# Excel Template & Bulk Import & Export (Defined before /{project_id})
# ==================================================

@router.get("/export-csv", dependencies=[Depends(require_permission("reports.view"))])
def export_projects_csv(
    lang: str = Query("ar", pattern="^(ar|en)$"),
    db: Session = Depends(get_db),
):
    service = ProjectService(db)
    projects = service.get_all(include_inactive=True)
    headers = MasterDataExportImportHelper.get_localized_headers("projects", lang=lang)
    rows = []
    for p in projects:
        client_name = getattr(p, "client_name", None) or getattr(p, "company_name", None) or ''
        manager_name = getattr(p, "manager_name", None) or getattr(p, "project_owner", None) or ''
        budget = getattr(p, "budget", None) or getattr(p, "total_budget_usd", 0.0) or 0.0
        currency = getattr(p, "currency", None) or getattr(p, "budget_currency", "USD") or 'USD'
        rows.append([
            p.project_id,
            p.project_code,
            p.project_name,
            client_name,
            manager_name,
            budget,
            currency,
            MasterDataExportImportHelper.format_status(p.is_active, lang=lang),
        ])
    title = MasterDataExportImportHelper.get_localized_title("projects", lang=lang)
    content = MasterDataExportImportHelper.export_to_csv(title, headers, rows, lang=lang)
    filename = MasterDataExportImportHelper.standard_export_filename("Projects_CostCenters", "csv")
    return MasterDataExportImportHelper.as_csv_response(filename, content)


@router.get("/export-excel", dependencies=[Depends(require_permission("reports.view"))])
def export_projects_excel(
    lang: str = Query("ar", pattern="^(ar|en)$"),
    db: Session = Depends(get_db),
):
    service = ProjectService(db)
    projects = service.get_all(include_inactive=True)
    headers = MasterDataExportImportHelper.get_localized_headers("projects", lang=lang)
    rows = []
    for p in projects:
        client_name = getattr(p, "client_name", None) or getattr(p, "company_name", None) or ''
        manager_name = getattr(p, "manager_name", None) or getattr(p, "project_owner", None) or ''
        budget = getattr(p, "budget", None) or getattr(p, "total_budget_usd", 0.0) or 0.0
        currency = getattr(p, "currency", None) or getattr(p, "budget_currency", "USD") or 'USD'
        rows.append([
            p.project_id,
            p.project_code,
            p.project_name,
            client_name,
            manager_name,
            budget,
            currency,
            MasterDataExportImportHelper.format_status(p.is_active, lang=lang),
        ])
    title = MasterDataExportImportHelper.get_localized_title("projects", lang=lang)
    content = MasterDataExportImportHelper.export_to_excel(title, headers, rows, lang=lang)
    filename = MasterDataExportImportHelper.standard_export_filename("Projects_CostCenters", "xlsx")
    return MasterDataExportImportHelper.as_excel_response(filename, content)


@router.get("/export-pdf", dependencies=[Depends(require_permission("reports.view"))])
def export_projects_pdf(
    lang: str = Query("ar", pattern="^(ar|en)$"),
    db: Session = Depends(get_db),
):
    service = ProjectService(db)
    projects = service.get_all(include_inactive=True)
    headers = MasterDataExportImportHelper.get_localized_headers("projects", lang=lang, is_pdf=True)
    rows = []
    for p in projects:
        client_name = getattr(p, "client_name", None) or getattr(p, "company_name", None) or ''
        manager_name = getattr(p, "manager_name", None) or getattr(p, "project_owner", None) or ''
        budget = getattr(p, "budget", None) or getattr(p, "total_budget_usd", 0.0) or 0.0
        currency = getattr(p, "currency", None) or getattr(p, "budget_currency", "USD") or 'USD'
        rows.append([
            p.project_id,
            p.project_code,
            p.project_name,
            client_name,
            manager_name,
            f"{budget:,.2f} {currency}",
            MasterDataExportImportHelper.format_status(p.is_active, lang=lang),
        ])
    title = MasterDataExportImportHelper.get_localized_title("projects", lang=lang)
    content = MasterDataExportImportHelper.export_to_pdf(title, headers, rows, lang=lang)
    filename = MasterDataExportImportHelper.standard_export_filename("Projects_CostCenters", "pdf")
    return MasterDataExportImportHelper.as_pdf_response(filename, content)


@router.get("/excel-template", dependencies=[Depends(require_permission("master_data.view"))])
def download_projects_excel_template():
    cols = [
        'project_code',
        'project_name',
        'project_owner',
        'company_id',
        'supplier_id',
        'incoterm_id',
        'total_budget_usd',
        'budget_currency',
        'import_type',
        'priority',
        'shipment_category',
        'target_end_date',
        'notes',
    ]
    sample = {
        'project_code': 'PRJ-2026-001',
        'project_name': 'Solar Power Plant Expansion Phase 1',
        'project_owner': 'Eng. Mohamed Ali',
        'company_id': '1',
        'supplier_id': '1',
        'incoterm_id': '1',
        'total_budget_usd': '5000000',
        'budget_currency': 'USD',
        'import_type': 'Direct Commercial',
        'priority': 'Medium',
        'shipment_category': 'FCL Container',
        'target_end_date': '2026-12-31',
        'notes': 'Main solar component importing project',
    }
    content = MasterDataExportImportHelper.create_excel_template(cols, sample)
    return MasterDataExportImportHelper.as_excel_response("Projects_CostCenters_Template.xlsx", content)


@router.post("/import-excel", dependencies=[Depends(require_permission("master_data.edit"))])
def import_excel_projects(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    file_bytes = read_master_data_excel_upload(file)
    return _import_projects_bytes(file_bytes, db, actor=current_user.username)


def _import_projects_bytes(file_bytes: bytes, db: Session, actor: str = SYSTEM_ACTOR):
    cols = [
        'project_code',
        'project_name',
        'project_owner',
        'company_id',
        'supplier_id',
        'incoterm_id',
        'total_budget_usd',
        'budget_currency',
        'import_type',
        'priority',
        'shipment_category',
        'target_end_date',
        'notes',
    ]
    rows = MasterDataExportImportHelper.parse_excel_file(
        file_bytes,
        cols,
        max_size_bytes=MASTER_DATA_MAX_UPLOAD_BYTES,
        xlsx_only=True,
    )
    service = ProjectService(db)

    def _parse_positive_int(raw: str, field_name: str) -> int:
        if not re.fullmatch(r"[0-9]+", raw):
            raise ValueError(f"قيمة غير صالحة في الحقل '{field_name}': يجب أن تكون رقماً صحيحاً موجباً.")
        val = int(raw)
        if val <= 0:
            raise ValueError(f"قيمة غير صالحة في الحقل '{field_name}': يجب أن تكون أكبر من صفر.")
        return val

    def process_row(idx: int, r: dict):
        p_code = (r.get('project_code') or '').strip() or None
        p_name = (r.get('project_name') or '').strip()
        p_owner = (r.get('project_owner') or '').strip()
        raw_company_id = (r.get('company_id') or '').strip()
        raw_supplier_id = (r.get('supplier_id') or '').strip()
        raw_incoterm_id = (r.get('incoterm_id') or '').strip()

        missing = [
            f for f, v in (
                ("project_name", p_name),
                ("project_owner", p_owner),
                ("company_id", raw_company_id),
                ("supplier_id", raw_supplier_id),
                ("incoterm_id", raw_incoterm_id),
            )
            if not v
        ]
        if missing:
            raise ValueError(f"حقول مطلوبة مفقودة: {', '.join(missing)}.")

        comp_id = _parse_positive_int(raw_company_id, 'company_id')
        supp_id = _parse_positive_int(raw_supplier_id, 'supplier_id')
        inco_id = _parse_positive_int(raw_incoterm_id, 'incoterm_id')

        raw_budget = (r.get('total_budget_usd') or '').strip()
        total_budget_usd: Optional[float] = None
        if raw_budget:
            try:
                parsed_budget = float(raw_budget.replace(",", ""))
            except ValueError:
                raise ValueError("قيمة غير صالحة في الحقل 'total_budget_usd': يجب أن تكون رقماً.")
            if not math.isfinite(parsed_budget) or parsed_budget < 0:
                raise ValueError("قيمة الميزانية 'total_budget_usd' يجب أن تكون رقماً موجباً أو صفراً.")
            total_budget_usd = parsed_budget

        raw_currency = (r.get('budget_currency') or '').strip().upper()
        if total_budget_usd is not None and not raw_currency:
            raise ValueError("الحقل المطلوب 'budget_currency' مفقود عند تحديد قيمة الميزانية.")
        if raw_currency and not re.fullmatch(r"[A-Z]{2,10}", raw_currency):
            raise ValueError("قيمة غير صالحة في الحقل 'budget_currency'.")

        schema_kwargs = {
            'project_code': p_code,
            'project_name': p_name,
            'project_owner': p_owner,
            'company_id': comp_id,
            'supplier_id': supp_id,
            'incoterm_id': inco_id,
            'total_budget_usd': total_budget_usd,
            'target_end_date': (r.get('target_end_date') or '').strip() or None,
            'notes': (r.get('notes') or '').strip() or None,
        }
        if raw_currency:
            schema_kwargs['budget_currency'] = raw_currency
        for opt_field in ('import_type', 'priority', 'shipment_category'):
            opt_val = (r.get(opt_field) or '').strip()
            if opt_val:
                schema_kwargs[opt_field] = opt_val

        schema = ProjectCreate(**schema_kwargs)
        service.create(schema, actor=actor, commit=False)

    return MasterDataExportImportHelper.execute_atomic_import(
        db,
        rows,
        process_row,
        entity_label="المشاريع ومراكز التكلفة",
    )


# ==================================================
# Parameterized Project Routes
# ==================================================

@router.get("/{project_id}", response_model=ProjectResponse, dependencies=[Depends(require_permission("master_data.view"))])
def get_project_by_id(
    project_id: int,
    db: Session = Depends(get_db),
):
    service = ProjectService(db)
    return service.get_by_id(project_id)


@router.get("/{project_id}/financial-commitments", dependencies=[Depends(require_permission("financial_approval.view"))])
def get_project_financial_commitments(
    project_id: int,
    db: Session = Depends(get_db),
):
    service = ProjectService(db)
    return service.get_financial_commitments(project_id)


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_permission("master_data.create"))])
def create_project(
    data: ProjectCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    service = ProjectService(db)
    return service.create(data, actor=current_user.username)


@router.put("/{project_id}", response_model=ProjectResponse, dependencies=[Depends(require_permission("master_data.edit"))])
def update_project(
    project_id: int,
    data: ProjectUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    service = ProjectService(db)
    return service.update(project_id, data, actor=current_user.username)


@router.delete("/{project_id}", response_model=ProjectResponse, dependencies=[Depends(require_permission("master_data.delete"))])
def soft_delete_project(
    project_id: int,
    version: Optional[int] = Query(None, description="Expected record version for optimistic locking"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    service = ProjectService(db)
    return service.soft_delete(project_id, expected_version=version, actor=current_user.username)


@router.post("/{project_id}/restore", response_model=ProjectResponse, dependencies=[Depends(require_permission("master_data.delete"))])
def restore_project(
    project_id: int,
    version: Optional[int] = Query(None, description="Expected record version for optimistic locking"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    service = ProjectService(db)
    return service.restore(project_id, expected_version=version, actor=current_user.username)
