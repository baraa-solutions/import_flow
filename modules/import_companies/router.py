from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Response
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

from .schemas import ImportCompanyCreate
from .schemas import ImportCompanyUpdate
from .schemas import ImportCompanyResponse

from .service import create_import_company
from .service import get_all_companies
from .service import get_all_companies_admin_service
from .service import get_paginated_companies_service
from .service import get_company_by_id
from .service import update_import_company
from .service import delete_import_company
from .service import restore_import_company


# ==================================================
# Router
# ==================================================

import_router = APIRouter(
    prefix="/api/v1/import-companies",
    tags=["Import Companies"],
    dependencies=[Depends(get_current_user)],
)


# ==================================================
# Create Company
# ==================================================

@import_router.post(
    "",
    response_model=ImportCompanyResponse,
    dependencies=[Depends(require_permission("master_data.create"))],
)
def create_company(
    company: ImportCompanyCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):

    return create_import_company(
        db,
        company,
        actor=current_user.username,
    )


# ==================================================
# Get Paginated Companies
# ==================================================

@import_router.get(
    "/paginated",
    response_model=Page[ImportCompanyResponse],
    dependencies=[Depends(require_permission("master_data.view"))],
)
def get_paginated_companies_endpoint(
    response: Response,
    params: PageParams = Depends(),
    country: Optional[str] = Query(None, description="Filter by country"),
    entity_type: Optional[str] = Query(None, description="Filter by entity type (LOCAL_IMPORTER, FOREIGN_EXPORTER)"),
    db: Session = Depends(get_db)
):
    return get_paginated_companies_service(
        db,
        params=params,
        response=response,
        country=country,
        entity_type=entity_type,
    )


# ==================================================
# Get Companies (Active or All)
# ==================================================

@import_router.get(
    "",
    response_model=list[ImportCompanyResponse],
    dependencies=[Depends(require_permission("master_data.view"))],
)
def get_companies(
    include_inactive: bool = False,
    entity_type: Optional[str] = Query(None, description="Filter by entity type (LOCAL_IMPORTER, FOREIGN_EXPORTER)"),
    db: Session = Depends(get_db)
):

    if include_inactive:
        return get_all_companies_admin_service(db, entity_type=entity_type)

    return get_all_companies(
        db,
        entity_type=entity_type
    )



# ==================================================
# Excel Template & Bulk Import
# ==================================================

from fastapi import Response, UploadFile, File
from datetime import datetime, date
from utils.export_import_helper import MasterDataExportImportHelper

@import_router.get("/excel-template", dependencies=[Depends(require_permission("master_data.view"))])
def download_excel_template():
    cols = ['importer_name', 'address', 'country', 'importer_id', 'importer_id_expiry', 'vat_id', 'vat_id_expiry', 'registration_number', 'registration_expiry', 'phone', 'email']
    sample = {
        'importer_name': 'Pharaohs Import & Export LLC',
        'address': '12 Ramses St, Cairo',
        'country': 'Egypt',
        'importer_id': 'IMP-100200',
        'importer_id_expiry': '2027-12-31',
        'vat_id': 'VAT-998877665',
        'vat_id_expiry': '2027-12-31',
        'registration_number': 'REG-554433221',
        'registration_expiry': '2027-12-31',
        'phone': '+20 2 2577 8899',
        'email': 'info@pharaohs.com',
    }
    content = MasterDataExportImportHelper.create_excel_template(cols, sample)
    return MasterDataExportImportHelper.as_excel_response("Import_Companies_Template.xlsx", content)


@import_router.post("/import-excel", dependencies=[Depends(require_permission("master_data.edit"))])
def import_excel_companies(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    file_bytes = read_master_data_excel_upload(file)
    cols = [
        'importer_name', 'address', 'country', 'importer_id', 'importer_id_expiry',
        'vat_id', 'vat_id_expiry', 'registration_number', 'registration_expiry', 'phone', 'email'
    ]
    rows = MasterDataExportImportHelper.parse_excel_file(
        file_bytes,
        cols,
        max_size_bytes=MASTER_DATA_MAX_UPLOAD_BYTES,
        xlsx_only=True,
    )

    def _require_date(row: dict, field_name: str, label_ar: str) -> date:
        raw = (row.get(field_name) or "").strip()
        if not raw:
            raise ValueError(f"الحقل المطلوب '{label_ar}' ({field_name}) مفقود.")
        parsed = MasterDataExportImportHelper.parse_date_safe(raw)
        if parsed is None:
            raise ValueError(f"قيمة تاريخ غير صالحة في الحقل '{label_ar}' ({field_name}). الصيغة المطلوبة: YYYY-MM-DD.")
        return parsed

    def _process_row(idx: int, r: dict) -> None:
        name = (r.get('importer_name') or "").strip()
        address = (r.get('address') or "").strip()
        country = (r.get('country') or "").strip()
        imp_id = (r.get('importer_id') or "").strip()
        vat_id = (r.get('vat_id') or "").strip()
        reg_num = (r.get('registration_number') or "").strip()

        missing = [
            f for f, v in (
                ("importer_name", name),
                ("address", address),
                ("country", country),
                ("importer_id", imp_id),
                ("vat_id", vat_id),
                ("registration_number", reg_num),
            )
            if not v
        ]
        if missing:
            raise ValueError(f"حقول مطلوبة مفقودة: {', '.join(missing)}.")

        imp_expiry = _require_date(r, 'importer_id_expiry', 'انتهاء البطاقة الاستيرادية')
        vat_expiry = _require_date(r, 'vat_id_expiry', 'انتهاء البطاقة الضريبية')
        reg_expiry = _require_date(r, 'registration_expiry', 'انتهاء السجل التجاري')

        schema = ImportCompanyCreate(
            importer_name=name,
            address=address,
            country=country,
            importer_id=imp_id,
            importer_id_expiry=imp_expiry,
            vat_id=vat_id,
            vat_id_expiry=vat_expiry,
            registration_number=reg_num,
            registration_expiry=reg_expiry,
            phone=(r.get('phone') or "").strip() or None,
            email=(r.get('email') or "").strip() or None,
        )
        create_import_company(db, schema, actor=current_user.username, commit=False)

    return MasterDataExportImportHelper.execute_atomic_import(
        db,
        rows,
        _process_row,
        entity_label="شركات الاستيراد",
    )


@import_router.get("/export-csv", dependencies=[Depends(require_permission("master_data.view"))])
def export_companies_csv(
    lang: str = Query("ar", pattern="^(ar|en)$"),
    db: Session = Depends(get_db),
):
    companies = get_all_companies_admin_service(db)
    headers = MasterDataExportImportHelper.get_localized_headers("import_companies", lang=lang)
    rows = []
    for c in companies:
        rows.append([
            c.company_id,
            c.importer_name,
            c.importer_id or '',
            MasterDataExportImportHelper.format_date_safe(c.importer_id_expiry),
            c.vat_id or '',
            MasterDataExportImportHelper.format_date_safe(c.vat_id_expiry),
            c.registration_number or '',
            MasterDataExportImportHelper.format_date_safe(c.registration_expiry),
            c.address,
            c.country,
            c.phone or '',
            c.email or '',
            c.notes or '',
            MasterDataExportImportHelper.format_status(c.is_active, lang=lang),
        ])
    title = MasterDataExportImportHelper.get_localized_title("import_companies", lang=lang)
    content = MasterDataExportImportHelper.export_to_csv(title, headers, rows, lang=lang)
    filename = MasterDataExportImportHelper.standard_export_filename("Egyptian_Import_Companies", "csv")
    return MasterDataExportImportHelper.as_csv_response(filename, content)


@import_router.get("/export-excel", dependencies=[Depends(require_permission("master_data.view"))])
def export_companies_excel(
    lang: str = Query("ar", pattern="^(ar|en)$"),
    db: Session = Depends(get_db),
):
    companies = get_all_companies_admin_service(db)
    headers = MasterDataExportImportHelper.get_localized_headers("import_companies", lang=lang)
    rows = []
    for c in companies:
        rows.append([
            c.company_id,
            c.importer_name,
            c.importer_id or '',
            MasterDataExportImportHelper.format_date_safe(c.importer_id_expiry),
            c.vat_id or '',
            MasterDataExportImportHelper.format_date_safe(c.vat_id_expiry),
            c.registration_number or '',
            MasterDataExportImportHelper.format_date_safe(c.registration_expiry),
            c.address,
            c.country,
            c.phone or '',
            c.email or '',
            c.notes or '',
            MasterDataExportImportHelper.format_status(c.is_active, lang=lang),
        ])
    title = MasterDataExportImportHelper.get_localized_title("import_companies", lang=lang)
    content = MasterDataExportImportHelper.export_to_excel(title, headers, rows, lang=lang)
    filename = MasterDataExportImportHelper.standard_export_filename("Egyptian_Import_Companies", "xlsx")
    return MasterDataExportImportHelper.as_excel_response(filename, content)


@import_router.get("/export-pdf", dependencies=[Depends(require_permission("master_data.view"))])
def export_companies_pdf(
    lang: str = Query("ar", pattern="^(ar|en)$"),
    db: Session = Depends(get_db),
):
    companies = get_all_companies_admin_service(db)
    headers = MasterDataExportImportHelper.get_localized_headers("import_companies", lang=lang, is_pdf=True)
    rows = []
    for c in companies:
        rows.append([
            c.company_id,
            c.importer_name,
            c.importer_id or '',
            MasterDataExportImportHelper.format_date_safe(c.importer_id_expiry),
            c.vat_id or '',
            MasterDataExportImportHelper.format_date_safe(c.vat_id_expiry),
            c.registration_number or '',
            MasterDataExportImportHelper.format_date_safe(c.registration_expiry),
            c.phone or '',
            c.email or '',
            MasterDataExportImportHelper.format_status(c.is_active, lang=lang),
        ])
    title = MasterDataExportImportHelper.get_localized_title("import_companies", lang=lang)
    content = MasterDataExportImportHelper.export_to_pdf(title, headers, rows, lang=lang)
    filename = MasterDataExportImportHelper.standard_export_filename("Egyptian_Import_Companies", "pdf")
    return MasterDataExportImportHelper.as_pdf_response(filename, content)


# ==================================================
# Get Company By ID
# ==================================================

@import_router.get(
    "/{company_id}",
    response_model=ImportCompanyResponse,
    dependencies=[Depends(require_permission("master_data.view"))],
)
def get_company(
    company_id: int,
    db: Session = Depends(get_db)
):

    company = get_company_by_id(
        db,
        company_id
    )

    if company is None:
        raise HTTPException(
            status_code=404,
            detail="Import Company not found"
        )

    return company


# ==================================================
# Update Company
# ==================================================

@import_router.put(
    "/{company_id}",
    response_model=ImportCompanyResponse,
    dependencies=[Depends(require_permission("master_data.edit"))],
)
def update_company(
    company_id: int,
    company: ImportCompanyUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):

    updated_company = update_import_company(
        db,
        company_id,
        company,
        actor=current_user.username,
    )

    if updated_company is None:
        raise HTTPException(
            status_code=404,
            detail="Import Company not found"
        )

    return updated_company


# ==================================================
# Soft Delete Company
# ==================================================

@import_router.delete(
    "/{company_id}",
    response_model=ImportCompanyResponse,
    dependencies=[Depends(require_permission("master_data.delete"))],
)
def delete_company(
    company_id: int,
    version: Optional[int] = Query(None, description="Expected record version for optimistic locking"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):

    deleted_company = delete_import_company(
        db,
        company_id,
        expected_version=version,
        actor=current_user.username,
    )

    if deleted_company is None:
        raise HTTPException(
            status_code=404,
            detail="Import Company not found"
        )

    return deleted_company


# ==================================================
# Restore Company
# ==================================================

@import_router.patch(
    "/{company_id}/restore",
    response_model=ImportCompanyResponse,
    dependencies=[Depends(require_permission("master_data.delete"))],
)
def restore_company(
    company_id: int,
    version: Optional[int] = Query(None, description="Expected record version for optimistic locking"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):

    restored_company = restore_import_company(
        db,
        company_id,
        expected_version=version,
        actor=current_user.username,
    )

    if restored_company is None:
        raise HTTPException(
            status_code=404,
            detail="Import Company not found"
        )

    return restored_company
