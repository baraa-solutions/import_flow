from datetime import date
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from modules.common.upload_guard import (
    MASTER_DATA_MAX_UPLOAD_BYTES,
    read_master_data_excel_upload,
)
from modules.auth.router import get_current_user
from modules.auth.permissions import require_permission
from modules.users.model import User
from sqlalchemy.orm import Session

from database.database import get_db
from modules.common.pagination import Page, PageParams
from .ledger_service import (
    supplier_aging_report_service,
    supplier_aging_service,
    supplier_credit_check_service,
    supplier_credit_status_service,
    supplier_statement_service,
    update_supplier_credit_limit,
)
from .schemas import (
    SupplierAgingReportResponse,
    SupplierAgingResponse,
    SupplierCreate,
    SupplierCreditCheckRequest,
    SupplierCreditCheckResponse,
    SupplierCreditLimitUpdate,
    SupplierCreditStatusResponse,
    SupplierResponse,
    SupplierScorecardResponse,
    SupplierStatementResponse,
    SupplierUpdate,
)
from .service import (
    create_supplier_service,
    get_all_suppliers_service,
    get_all_suppliers_admin_service,
    get_paginated_suppliers_service,
    get_supplier_by_id_service,
    update_supplier_service,
    delete_supplier_service,
    restore_supplier_service,
    get_supplier_scorecard_service,
)

# ==================================================
# Router Setup
# ==================================================

supplier_router = APIRouter(
    prefix="/api/v1/suppliers",
    tags=["Suppliers & Foreign Exporters"],
    dependencies=[Depends(get_current_user)],
)


# ==================================================
# Create Supplier Endpoint
# ==================================================

@supplier_router.post(
    "",
    response_model=SupplierResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("master_data.create"))],
)
def create_supplier(
    supplier: SupplierCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    created = create_supplier_service(db, supplier, actor=current_user.username)
    if not created:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Foreign Exporter ID '{supplier.foreign_exporter_id}' already exists."
        )
    return created


# ==================================================
# Get Paginated Suppliers Endpoint
# ==================================================

@supplier_router.get(
    "/paginated",
    response_model=Page[SupplierResponse],
    dependencies=[Depends(require_permission("master_data.view"))],
)
def get_paginated_suppliers_endpoint(
    response: Response,
    params: PageParams = Depends(),
    supplier_type: Optional[str] = Query(None, description="Filter by supplier type"),
    country: Optional[str] = Query(None, description="Filter by foreign exporter country"),
    db: Session = Depends(get_db),
):
    return get_paginated_suppliers_service(
        db,
        params=params,
        response=response,
        supplier_type=supplier_type,
        country=country,
    )


# ==================================================
# Get All Suppliers (Active or All) Endpoint
# ==================================================

@supplier_router.get(
    "",
    response_model=list[SupplierResponse],
    dependencies=[Depends(require_permission("master_data.view"))],
)
def get_suppliers(include_inactive: bool = False, db: Session = Depends(get_db)):
    if include_inactive:
        return get_all_suppliers_admin_service(db)
    return get_all_suppliers_service(db)



# ==================================================
# Excel Template & Bulk Import
# ==================================================

from fastapi import Response, UploadFile, File
from utils.export_import_helper import MasterDataExportImportHelper

@supplier_router.get("/excel-template", dependencies=[Depends(require_permission("master_data.view"))])
def download_suppliers_excel_template():
    cols = [
        'company_name', 'supplier_type', 'registration_type', 'foreign_exporter_id',
        'foreign_exporter_country', 'foreign_exporter_country_code', 'address',
        'phone', 'mobile', 'fax', 'email', 'secondary_email', 'website',
        'has_iso', 'registered_decree_43', 'white_list_registered', 'brands', 'notes'
    ]
    sample = {
        'company_name': 'G.I. Industrial Holding S.p.A.',
        'supplier_type': 'Manufacturer',
        'registration_type': 'Factory Registration',
        'foreign_exporter_id': 'EXP-IT-992211',
        'foreign_exporter_country': 'Italy',
        'foreign_exporter_country_code': 'IT',
        'address': 'Via G. Agnelli, 7 - 33053 Latisana (UD) - Italy',
        'phone': '+39 0432 823011',
        'mobile': '+39 335 1234567',
        'fax': '+39 0432 773855',
        'email': 'info@gind.it',
        'secondary_email': 'sales@gind.it',
        'website': 'www.gind.it',
        'has_iso': 'true',
        'registered_decree_43': 'true',
        'white_list_registered': 'true',
        'brands': 'Clint, Novair',
        'notes': 'Registered under Decree 43',
    }
    content = MasterDataExportImportHelper.create_excel_template(cols, sample)
    return MasterDataExportImportHelper.as_excel_response("Foreign_Suppliers_Template.xlsx", content)


@supplier_router.post("/import-excel", dependencies=[Depends(require_permission("master_data.edit"))])
def import_excel_suppliers(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    file_bytes = read_master_data_excel_upload(file)
    cols = [
        'company_name', 'supplier_type', 'registration_type', 'foreign_exporter_id',
        'foreign_exporter_country', 'foreign_exporter_country_code', 'address',
    ]
    rows = MasterDataExportImportHelper.parse_excel_file(
        file_bytes,
        cols,
        max_size_bytes=MASTER_DATA_MAX_UPLOAD_BYTES,
        xlsx_only=True,
    )

    def _process_row(idx: int, r: dict) -> None:
        c_name = (r.get('company_name') or "").strip()
        s_type = (r.get('supplier_type') or "").strip()
        reg_type = (r.get('registration_type') or "").strip()
        exp_id = (r.get('foreign_exporter_id') or "").strip()
        c_country = (r.get('foreign_exporter_country') or "").strip()
        c_code = (r.get('foreign_exporter_country_code') or "").strip()
        address = (r.get('address') or "").strip()

        missing = [
            f for f, v in (
                ("company_name", c_name),
                ("supplier_type", s_type),
                ("registration_type", reg_type),
                ("foreign_exporter_id", exp_id),
                ("foreign_exporter_country", c_country),
                ("foreign_exporter_country_code", c_code),
                ("address", address),
            )
            if not v
        ]
        if missing:
            raise ValueError(f"حقول مطلوبة مفقودة: {', '.join(missing)}.")

        schema = SupplierCreate(
            company_name=c_name,
            supplier_type=s_type,
            registration_type=reg_type,
            foreign_exporter_id=exp_id,
            foreign_exporter_country=c_country,
            foreign_exporter_country_code=c_code,
            address=address,
            phone=(r.get('phone') or "").strip() or None,
            mobile=(r.get('mobile') or "").strip() or None,
            fax=(r.get('fax') or "").strip() or None,
            email=(r.get('email') or "").strip() or None,
            secondary_email=(r.get('secondary_email') or "").strip() or None,
            website=(r.get('website') or "").strip() or None,
            has_iso=MasterDataExportImportHelper.parse_bool_safe(r.get('has_iso')),
            registered_decree_43=MasterDataExportImportHelper.parse_bool_safe(r.get('registered_decree_43')),
            white_list_registered=MasterDataExportImportHelper.parse_bool_safe(r.get('white_list_registered')),
            brands=(r.get('brands') or "").strip() or None,
            notes=(r.get('notes') or "").strip() or None,
        )
        create_supplier_service(db, schema, actor=current_user.username, commit=False)

    return MasterDataExportImportHelper.execute_atomic_import(
        db,
        rows,
        _process_row,
        entity_label="الموردين الأجانب",
    )


@supplier_router.get("/export-csv", dependencies=[Depends(require_permission("master_data.view"))])
def export_suppliers_csv(
    lang: str = Query("ar", pattern="^(ar|en)$"),
    db: Session = Depends(get_db),
):
    suppliers = get_all_suppliers_admin_service(db)
    headers = MasterDataExportImportHelper.get_localized_headers("suppliers", lang=lang)
    rows = []
    for s in suppliers:
        rows.append([
            s.supplier_code,
            s.company_name,
            s.supplier_type,
            s.registration_type,
            s.foreign_exporter_id,
            getattr(s, 'cargox_platform_id', '') or '',
            s.foreign_exporter_country,
            s.foreign_exporter_country_code,
            s.address,
            s.phone or '',
            getattr(s, 'mobile', '') or '',
            getattr(s, 'fax', '') or '',
            s.email or '',
            getattr(s, 'secondary_email', '') or '',
            s.website or '',
            getattr(s, 'bank_name', '') or '',
            getattr(s, 'swift_code', '') or '',
            getattr(s, 'account_number', '') or '',
            getattr(s, 'iban', '') or '',
            MasterDataExportImportHelper.format_bool(getattr(s, 'has_iso', False), lang=lang),
            MasterDataExportImportHelper.format_bool(getattr(s, 'registered_decree_43', False), lang=lang),
            MasterDataExportImportHelper.format_bool(getattr(s, 'white_list_registered', False), lang=lang),
            getattr(s, 'brands', '') or '',
            getattr(s, 'notes', '') or '',
            MasterDataExportImportHelper.format_status(s.is_active, lang=lang),
        ])
    title = MasterDataExportImportHelper.get_localized_title("suppliers", lang=lang)
    content = MasterDataExportImportHelper.export_to_csv(title, headers, rows, lang=lang)
    filename = MasterDataExportImportHelper.standard_export_filename("Foreign_Suppliers", "csv")
    return MasterDataExportImportHelper.as_csv_response(filename, content)


@supplier_router.get("/export-excel", dependencies=[Depends(require_permission("master_data.view"))])
def export_suppliers_excel(
    lang: str = Query("ar", pattern="^(ar|en)$"),
    db: Session = Depends(get_db),
):
    suppliers = get_all_suppliers_admin_service(db)
    headers = MasterDataExportImportHelper.get_localized_headers("suppliers", lang=lang)
    rows = []
    for s in suppliers:
        rows.append([
            s.supplier_code,
            s.company_name,
            s.supplier_type,
            s.registration_type,
            s.foreign_exporter_id,
            getattr(s, 'cargox_platform_id', '') or '',
            s.foreign_exporter_country,
            s.foreign_exporter_country_code,
            s.address,
            s.phone or '',
            getattr(s, 'mobile', '') or '',
            getattr(s, 'fax', '') or '',
            s.email or '',
            getattr(s, 'secondary_email', '') or '',
            s.website or '',
            getattr(s, 'bank_name', '') or '',
            getattr(s, 'swift_code', '') or '',
            getattr(s, 'account_number', '') or '',
            getattr(s, 'iban', '') or '',
            MasterDataExportImportHelper.format_bool(getattr(s, 'has_iso', False), lang=lang),
            MasterDataExportImportHelper.format_bool(getattr(s, 'registered_decree_43', False), lang=lang),
            MasterDataExportImportHelper.format_bool(getattr(s, 'white_list_registered', False), lang=lang),
            getattr(s, 'brands', '') or '',
            getattr(s, 'notes', '') or '',
            MasterDataExportImportHelper.format_status(s.is_active, lang=lang),
        ])
    title = MasterDataExportImportHelper.get_localized_title("suppliers", lang=lang)
    content = MasterDataExportImportHelper.export_to_excel(title, headers, rows, lang=lang)
    filename = MasterDataExportImportHelper.standard_export_filename("Foreign_Suppliers", "xlsx")
    return MasterDataExportImportHelper.as_excel_response(filename, content)


@supplier_router.get("/export-pdf", dependencies=[Depends(require_permission("master_data.view"))])
def export_suppliers_pdf(
    lang: str = Query("ar", pattern="^(ar|en)$"),
    db: Session = Depends(get_db),
):
    suppliers = get_all_suppliers_admin_service(db)
    headers = MasterDataExportImportHelper.get_localized_headers("suppliers", lang=lang, is_pdf=True)
    rows = []
    for s in suppliers:
        flags = []
        if getattr(s, 'has_iso', False):
            flags.append("آيزو" if lang == "ar" else "ISO")
        if getattr(s, 'registered_decree_43', False):
            flags.append("قرار 43" if lang == "ar" else "D43")
        if getattr(s, 'white_list_registered', False):
            flags.append("بيضاء" if lang == "ar" else "WL")
        flag_str = ", ".join(flags) if flags else "-"

        bank_swift = f"{getattr(s, 'bank_name', '') or '-'}/{getattr(s, 'swift_code', '') or '-'}"

        rows.append([
            s.supplier_code,
            s.company_name,
            s.supplier_type,
            s.foreign_exporter_id,
            getattr(s, 'cargox_platform_id', '') or '-',
            s.foreign_exporter_country,
            s.phone or '',
            s.email or '',
            bank_swift,
            flag_str,
            MasterDataExportImportHelper.format_status(s.is_active, lang=lang),
        ])
    title = MasterDataExportImportHelper.get_localized_title("suppliers", lang=lang)
    content = MasterDataExportImportHelper.export_to_pdf(title, headers, rows, lang=lang)
    filename = MasterDataExportImportHelper.standard_export_filename("Foreign_Suppliers", "pdf")
    return MasterDataExportImportHelper.as_pdf_response(filename, content)


# ==================================================
# Sub-Ledger, Aging & Credit Limit Governance (Trello GzFff0Pc)
# ==================================================

can_view_ledger = require_permission("trade_finance.view")
can_manage_ledger = require_permission("trade_finance.manage")


@supplier_router.get("/ledger/aging-report", response_model=SupplierAgingReportResponse)
def get_vendor_aging_report(
    as_of: Optional[date] = Query(None),
    db: Session = Depends(get_db),
    _user: User = Depends(can_view_ledger),
):
    """30/60/90 aging of every active supplier with an open foreign balance."""
    return supplier_aging_report_service(db, as_of)


@supplier_router.get("/{supplier_id}/ledger/statement", response_model=SupplierStatementResponse)
def get_supplier_statement(
    supplier_id: int,
    currency: Optional[str] = Query(None, max_length=10),
    date_from: Optional[date] = Query(None),
    date_to: Optional[date] = Query(None),
    db: Session = Depends(get_db),
    user: User = Depends(can_view_ledger),
):
    """Statement of account per currency (sub-ledger refreshed from the sources on read)."""
    return supplier_statement_service(db, supplier_id, user.username, currency, date_from, date_to)


@supplier_router.post("/{supplier_id}/ledger/sync", response_model=SupplierStatementResponse)
def sync_supplier_ledger_endpoint(
    supplier_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(can_manage_ledger),
):
    return supplier_statement_service(db, supplier_id, user.username)


@supplier_router.get("/{supplier_id}/ledger/aging", response_model=SupplierAgingResponse)
def get_supplier_aging(
    supplier_id: int,
    as_of: Optional[date] = Query(None),
    db: Session = Depends(get_db),
    user: User = Depends(can_view_ledger),
):
    return supplier_aging_service(db, supplier_id, user.username, as_of)


@supplier_router.get("/{supplier_id}/credit-limit", response_model=SupplierCreditStatusResponse)
def get_supplier_credit_status(
    supplier_id: int,
    db: Session = Depends(get_db),
    _user: User = Depends(can_view_ledger),
):
    """Credit limit, utilization, per-currency balances and the ADMIN override history."""
    return supplier_credit_status_service(db, supplier_id)


@supplier_router.post("/{supplier_id}/credit-limit/check", response_model=SupplierCreditCheckResponse)
def check_supplier_credit_endpoint(
    supplier_id: int,
    payload: SupplierCreditCheckRequest,
    db: Session = Depends(get_db),
    _user: User = Depends(can_view_ledger),
):
    """Read-only what-if: would a new commitment of ``amount`` stay within the credit limit?"""
    return supplier_credit_check_service(db, supplier_id, payload.amount, payload.currency)


@supplier_router.put("/{supplier_id}/credit-limit", response_model=SupplierResponse)
def update_supplier_credit_limit_endpoint(
    supplier_id: int,
    payload: SupplierCreditLimitUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(can_manage_ledger),
):
    return update_supplier_credit_limit(
        db, supplier_id, payload.credit_limit, payload.credit_limit_currency, payload.credit_limit_policy,
        user.username, expected_version=payload.version,
    )


# ==================================================
# Get Supplier By ID Endpoint
# ==================================================

@supplier_router.get(
    "/{supplier_id}",
    response_model=SupplierResponse,
    dependencies=[Depends(require_permission("master_data.view"))],
)
def get_supplier_by_id(supplier_id: int, db: Session = Depends(get_db)):
    supplier = get_supplier_by_id_service(db, supplier_id)
    if not supplier:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Supplier with ID {supplier_id} not found."
        )
    return supplier


# ==================================================
# Update Supplier Endpoint
# ==================================================

@supplier_router.put(
    "/{supplier_id}",
    response_model=SupplierResponse,
    dependencies=[Depends(require_permission("master_data.edit"))],
)
def update_supplier(
    supplier_id: int,
    supplier_data: SupplierUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    updated = update_supplier_service(db, supplier_id, supplier_data, actor=current_user.username)
    if not updated:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Supplier with ID {supplier_id} not found."
        )
    return updated


# ==================================================
# Soft Delete Supplier Endpoint
# ==================================================

@supplier_router.delete(
    "/{supplier_id}",
    response_model=SupplierResponse,
    dependencies=[Depends(require_permission("master_data.delete"))],
)
def delete_supplier(
    supplier_id: int,
    version: Optional[int] = Query(None, description="Expected record version for optimistic locking"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    deleted = delete_supplier_service(db, supplier_id, expected_version=version, actor=current_user.username)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Supplier with ID {supplier_id} not found."
        )
    return deleted


# ==================================================
# Restore Supplier Endpoint
# ==================================================

@supplier_router.patch(
    "/{supplier_id}/restore",
    response_model=SupplierResponse,
    dependencies=[Depends(require_permission("master_data.delete"))],
)
def restore_supplier(
    supplier_id: int,
    version: Optional[int] = Query(None, description="Expected record version for optimistic locking"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    restored = restore_supplier_service(db, supplier_id, expected_version=version, actor=current_user.username)
    if not restored:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Supplier with ID {supplier_id} not found."
        )
    return restored


# ==================================================
# Supplier Scorecard Endpoint (LOG-KPIS-005)
# ==================================================

@supplier_router.get(
    "/{supplier_id}/scorecard",
    response_model=SupplierScorecardResponse,
    dependencies=[Depends(require_permission("master_data.view"))],
)
def get_supplier_scorecard(supplier_id: int, db: Session = Depends(get_db)):
    scorecard = get_supplier_scorecard_service(db, supplier_id)
    if not scorecard:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Supplier with ID {supplier_id} not found."
        )
    return scorecard