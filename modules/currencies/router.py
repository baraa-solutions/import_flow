from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from modules.auth.router import get_current_user
from modules.auth.permissions import require_permission
from modules.users.model import User
from sqlalchemy.orm import Session

from database.database import get_db
from utils.export_import_helper import MasterDataExportImportHelper
from modules.currencies.schemas import (
    CbeSyncResponse,
    CurrencyCreate,
    CurrencyResponse,
    CurrencyUpdate,
    ExchangeRateCreate,
    ExchangeRateResponse,
    CurrencyConversionRequest,
    CurrencyConversionResponse,
    ExchangeGainLossRequest,
    ExchangeGainLossResponse,
    HistoricalRateResponse,
)
from modules.currencies.service import CurrencyService

router = APIRouter(prefix="/api/v1/currencies", tags=["Currencies & Exchange Rates (MD-004)"], dependencies=[Depends(get_current_user)])


@router.post("/convert", response_model=CurrencyConversionResponse, summary="Convert amount between currencies using commercial or customs rates", dependencies=[Depends(require_permission("master_data.view"))])
def convert_currency(
    payload: CurrencyConversionRequest,
    db: Session = Depends(get_db),
):
    service = CurrencyService(db)
    return service.convert_currency(
        amount=payload.amount,
        from_currency_code=payload.from_currency_code,
        to_currency_code=payload.to_currency_code,
        rate_type=payload.rate_type,
        as_of_date=payload.as_of_date,
    )


@router.post("/gain-loss", response_model=ExchangeGainLossResponse, summary="Calculate FX Gain/Loss variance between initial and settlement rates", dependencies=[Depends(require_permission("master_data.view"))])
def calculate_exchange_gain_loss(
    payload: ExchangeGainLossRequest,
    db: Session = Depends(get_db),
):
    service = CurrencyService(db)
    return service.calculate_gain_loss(
        foreign_amount=payload.foreign_amount,
        currency_code=payload.currency_code,
        initial_rate=payload.initial_rate,
        settlement_rate=payload.settlement_rate,
        initial_date=payload.initial_date,
        settlement_date=payload.settlement_date,
    )



@router.get("/rate", response_model=HistoricalRateResponse, summary="Get historical customs or commercial FX rate as of a specific date", dependencies=[Depends(require_permission("master_data.view"))])
def get_historical_exchange_rate(
    code: str = Query(..., description="Currency ISO code e.g. USD, EUR, GBP"),
    as_of_date: Optional[date] = Query(None, description="Date for historical rate lookup; defaults to today"),
    rate_type: str = Query("customs", pattern="^(customs|commercial)$", description="'customs' or 'commercial'"),
    db: Session = Depends(get_db),
):
    from datetime import date as dt_date
    service = CurrencyService(db)
    return service.get_rate_as_of(code=code, as_of_date=as_of_date, rate_type=rate_type)

@router.get("", response_model=List[CurrencyResponse], dependencies=[Depends(require_permission("master_data.view"))])
def get_all_currencies(
    include_inactive: bool = Query(False, description="Include inactive currencies"),
    search: Optional[str] = Query(None, description="Search by currency code or name"),
    db: Session = Depends(get_db),
):
    service = CurrencyService(db)
    return service.get_all_currencies(include_inactive=include_inactive, search=search)


@router.get("/export-csv", summary="Export all currencies and exchange rates to CSV", dependencies=[Depends(require_permission("master_data.view"))])
def export_currencies_csv(
    lang: str = Query("ar", pattern="^(ar|en)$"),
    db: Session = Depends(get_db),
):
    service = CurrencyService(db)
    currencies = service.get_all_currencies(include_inactive=True)
    headers = MasterDataExportImportHelper.get_localized_headers("currencies", lang=lang)
    rows = []
    for c in currencies:
        rows.append([
            c.currency_code,
            c.currency_name,
            c.currency_symbol or '',
            MasterDataExportImportHelper.format_bool(c.is_base_currency, lang=lang),
            c.decimal_places,
            c.latest_commercial_rate if c.latest_commercial_rate is not None else '-',
            c.latest_customs_rate if c.latest_customs_rate is not None else '-',
            MasterDataExportImportHelper.format_status(c.is_active, lang=lang),
        ])
    title = MasterDataExportImportHelper.get_localized_title("currencies", lang=lang)
    content = MasterDataExportImportHelper.export_to_csv(title, headers, rows, lang=lang)
    filename = MasterDataExportImportHelper.standard_export_filename("Currencies_Exchange_Rates", "csv")
    return MasterDataExportImportHelper.as_csv_response(filename, content)


@router.get("/export-excel", summary="Export all currencies and exchange rates to Excel (XLSX)", dependencies=[Depends(require_permission("master_data.view"))])
def export_currencies_excel(
    lang: str = Query("ar", pattern="^(ar|en)$"),
    db: Session = Depends(get_db),
):
    service = CurrencyService(db)
    currencies = service.get_all_currencies(include_inactive=True)
    headers = MasterDataExportImportHelper.get_localized_headers("currencies", lang=lang)
    rows = []
    for c in currencies:
        rows.append([
            c.currency_code,
            c.currency_name,
            c.currency_symbol or '',
            MasterDataExportImportHelper.format_bool(c.is_base_currency, lang=lang),
            c.decimal_places,
            c.latest_commercial_rate if c.latest_commercial_rate is not None else '-',
            c.latest_customs_rate if c.latest_customs_rate is not None else '-',
            MasterDataExportImportHelper.format_status(c.is_active, lang=lang),
        ])
    title = MasterDataExportImportHelper.get_localized_title("currencies", lang=lang)
    content = MasterDataExportImportHelper.export_to_excel(title, headers, rows, lang=lang)
    filename = MasterDataExportImportHelper.standard_export_filename("Currencies_Exchange_Rates", "xlsx")
    return MasterDataExportImportHelper.as_excel_response(filename, content)


@router.get("/export-pdf", summary="Export all currencies and exchange rates to PDF", dependencies=[Depends(require_permission("master_data.view"))])
def export_currencies_pdf(
    lang: str = Query("ar", pattern="^(ar|en)$"),
    db: Session = Depends(get_db),
):
    service = CurrencyService(db)
    currencies = service.get_all_currencies(include_inactive=True)
    headers = MasterDataExportImportHelper.get_localized_headers("currencies", lang=lang, is_pdf=True)
    rows = []
    for c in currencies:
        comm = f"{c.latest_commercial_rate:.4f}" if c.latest_commercial_rate is not None else "-"
        cust = f"{c.latest_customs_rate:.4f}" if c.latest_customs_rate is not None else "-"
        rows.append([
            c.currency_code,
            c.currency_name,
            c.currency_symbol or '',
            MasterDataExportImportHelper.format_bool(c.is_base_currency, lang=lang),
            comm,
            cust,
            MasterDataExportImportHelper.format_status(c.is_active, lang=lang),
        ])
    title = MasterDataExportImportHelper.get_localized_title("currencies", lang=lang)
    content = MasterDataExportImportHelper.export_to_pdf(title, headers, rows, lang=lang)
    filename = MasterDataExportImportHelper.standard_export_filename("Currencies_Exchange_Rates", "pdf")
    return MasterDataExportImportHelper.as_pdf_response(filename, content)


@router.get("/{currency_id}", response_model=CurrencyResponse, dependencies=[Depends(require_permission("master_data.view"))])
def get_currency_by_id(
    currency_id: int,
    db: Session = Depends(get_db),
):
    service = CurrencyService(db)
    return service.get_currency_by_id(currency_id)


@router.post("", response_model=CurrencyResponse, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_permission("master_data.create"))])
def create_currency(
    data: CurrencyCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    service = CurrencyService(db)
    return service.create_currency(data, actor=current_user.username)


@router.put("/{currency_id}", response_model=CurrencyResponse, dependencies=[Depends(require_permission("master_data.edit"))])
def update_currency(
    currency_id: int,
    data: CurrencyUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    service = CurrencyService(db)
    return service.update_currency(currency_id, data, actor=current_user.username)


@router.delete("/{currency_id}", response_model=CurrencyResponse, dependencies=[Depends(require_permission("master_data.delete"))])
def soft_delete_currency(
    currency_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    service = CurrencyService(db)
    return service.soft_delete_currency(currency_id, actor=current_user.username)


@router.post("/{currency_id}/restore", response_model=CurrencyResponse, dependencies=[Depends(require_permission("master_data.delete"))])
def restore_currency(
    currency_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    service = CurrencyService(db)
    return service.restore_currency(currency_id, actor=current_user.username)


@router.post(
    "/rates",
    response_model=ExchangeRateResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("master_data.edit"))],
)
def add_exchange_rate(
    data: ExchangeRateCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    service = CurrencyService(db)
    return service.add_exchange_rate(data, actor=current_user.username)


@router.post(
    "/sync-cbe",
    response_model=CbeSyncResponse,
    summary="Auto-sync official Sell exchange rates from Central Bank of Egypt (CBE)",
    dependencies=[Depends(require_permission("master_data.edit"))],
)
def sync_rates_from_cbe(
    create_missing: bool = Query(False, description="Create active currency master rows if missing"),
    dry_run: bool = Query(False, description="Preview old vs new rates without writing to the database"),
    confirm_overwrite_manual: bool = Query(
        False,
        description="Explicitly allow overwriting manually entered rates for the same effective date",
    ),
    db: Session = Depends(get_db),
):
    service = CurrencyService(db)
    return service.sync_from_cbe(
        create_missing=create_missing,
        dry_run=dry_run,
        confirm_overwrite_manual=confirm_overwrite_manual,
    )


@router.post(
    "/import-cbe-excel",
    response_model=CbeSyncResponse,
    summary="Import official CBE Sell exchange rates from an exported CBE Excel/PDF/HTML/CSV file",
    dependencies=[Depends(require_permission("master_data.edit"))],
)
def import_rates_from_cbe_excel(
    file: UploadFile = File(...),
    create_missing: bool = Query(False, description="Create active currency master rows if missing"),
    dry_run: bool = Query(False, description="Preview old vs new rates without writing to the database"),
    confirm_overwrite_manual: bool = Query(
        False,
        description="Explicitly allow overwriting manually entered rates for the same effective date",
    ),
    db: Session = Depends(get_db),
):
    max_bytes = 10 * 1024 * 1024
    file_bytes = file.file.read(max_bytes + 1)
    if len(file_bytes) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="حجم الملف يتجاوز الحد الأقصى المسموح به (10 ميجابايت).",
        )
    service = CurrencyService(db)
    return service.import_cbe_excel(
        file_bytes=file_bytes,
        filename=file.filename or "",
        create_missing=create_missing,
        dry_run=dry_run,
        confirm_overwrite_manual=confirm_overwrite_manual,
    )
