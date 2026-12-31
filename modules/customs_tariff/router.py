from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from modules.common.upload_guard import TEXT_EXTENSIONS, read_upload_bytes_sync, safe_filename
from fastapi.responses import Response
from sqlalchemy.orm import Session

from database.database import get_db
from modules.auth.permissions import require_permission
from modules.auth.router import get_current_user
from utils.cache_manager import memory_cache
from utils.export_import_helper import MasterDataExportImportHelper

from . import trade_remedy_service
from .nafeza_comparison import NafezaComparison, NafezaComparisonRequest, compare_nafeza_service
from .schemas import (
    TradeRemedyMeasureCreate,
    TradeRemedyMeasureResponse,
    TradeRemedyMeasureUpdate,
    CustomsDutyBreakdown,
    CustomsDutyEstimateRequest,
    CustomsTariffCreate,
    CustomsTariffResponse,
    CustomsTariffUpdate,
    FeeCodeCreate,
    FeeCodeResponse,
    ImportFileCustomsSimulationRequest,
    ImportFileCustomsSimulationResponse,
    MultiItemCustomsBreakdown,
    MultiItemCustomsEstimateRequest,
    OriginDutyCheckRequest,
    OriginDutyCheckResponse,
    PreferentialAgreementCreate,
    PreferentialAgreementResponse,
    SmartTariffParseRequest,
    SmartTariffParseResponse,
    TariffAgreementBulkSaveRequest,
    TariffVerificationRequest,
)
from .service import (
    bulk_import_tariffs_service,
    create_fee_code_service,
    create_preferential_agreement_service,
    create_tariff_service,
    delete_tariff_service,
    estimate_customs_duty_service,
    estimate_multi_item_customs_duty_service,
    evaluate_duty_by_origin_and_document_service,
    get_agreements_by_hs_code_service,
    get_all_fee_codes_service,
    get_all_tariffs_service,
    get_tariff_by_hs_code_service,
    get_tariff_by_id_service,
    get_tariff_version_history_service,
    parse_smart_nafeza_tariff_text_service,
    restore_tariff_service,
    save_tariff_with_agreements_service,
    simulate_import_file_customs_duty_service,
    update_tariff_service,
    verify_and_update_tariff_service,
)

customs_tariff_router = APIRouter(
    prefix="/api/v1/customs-tariff",
    tags=["Customs Tariff"],
    dependencies=[Depends(get_current_user)],
)

can_view = Depends(require_permission("customs_tariff.view"))
can_edit = Depends(require_permission("customs_tariff.edit"))
can_simulate = Depends(require_permission("customs_clearance.update"))


@customs_tariff_router.get("", response_model=List[CustomsTariffResponse], dependencies=[can_view])
def get_all_tariffs(
    response: Response,
    include_inactive: bool = Query(False),
    search: Optional[str] = Query(None),
    skip: int = Query(0, ge=0, description="Offset for pagination"),
    limit: int = Query(200, ge=1, le=5000, description="Page limit"),
    db: Session = Depends(get_db),
):
    cache_key = f"customs_tariff:list:{include_inactive}:{search}:{skip}:{limit}"
    cached = memory_cache.get(cache_key)
    if cached is not None:
        rows, total = cached
        response.headers["X-Total-Count"] = str(total)
        return rows
    rows, total = get_all_tariffs_service(
        db,
        include_inactive=include_inactive,
        search=search,
        skip=skip,
        limit=limit,
    )
    response.headers["X-Total-Count"] = str(total)
    memory_cache.set(cache_key, (rows, total), ttl_seconds=300)
    return rows


@customs_tariff_router.post("", response_model=CustomsTariffResponse, dependencies=[can_edit])
def create_tariff(data: CustomsTariffCreate, db: Session = Depends(get_db)):
    try:
        res = create_tariff_service(db, data)
        memory_cache.clear_prefix("customs_tariff:")
        return res
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@customs_tariff_router.get("/", response_model=List[CustomsTariffResponse], dependencies=[can_view])
def list_tariffs(
    response: Response,
    include_inactive: bool = Query(False),
    search: Optional[str] = Query(None),
    skip: int = Query(0, ge=0, description="Offset for pagination"),
    limit: int = Query(200, ge=1, le=5000, description="Page limit"),
    db: Session = Depends(get_db),
):
    cache_key = f"customs_tariff:list:{include_inactive}:{search}:{skip}:{limit}"
    cached = memory_cache.get(cache_key)
    if cached is not None:
        rows, total = cached
        response.headers["X-Total-Count"] = str(total)
        return rows
    rows, total = get_all_tariffs_service(
        db,
        include_inactive=include_inactive,
        search=search,
        skip=skip,
        limit=limit,
    )
    response.headers["X-Total-Count"] = str(total)
    memory_cache.set(cache_key, (rows, total), ttl_seconds=300)
    return rows


@customs_tariff_router.post("/estimate", response_model=CustomsDutyBreakdown, dependencies=[can_view])
def estimate_customs_duty(request: CustomsDutyEstimateRequest, db: Session = Depends(get_db)):
    """
    Egyptian Customs Calculation Engine API Endpoint.
    Estimates customs duties, VAT, schedule tax, and development fees based on the HS Code.
    """
    return estimate_customs_duty_service(db, request)


@customs_tariff_router.post("/estimate-multi", response_model=MultiItemCustomsBreakdown, dependencies=[can_view])
def estimate_multi_item_customs_duty(
    request: MultiItemCustomsEstimateRequest, db: Session = Depends(get_db)
):
    """
    Egyptian Multi-Item Customs Calculation Engine API Endpoint.
    Estimates customs duties, VAT, schedule taxes, and grand totals for multi-item invoices based on official Nafeza specifications.
    """
    return estimate_multi_item_customs_duty_service(db, request)


@customs_tariff_router.post("/compare-nafeza", response_model=NafezaComparison, dependencies=[can_view])
def compare_nafeza(request: NafezaComparisonRequest, db: Session = Depends(get_db)):
    """Read-only comparison of an estimate and extracted Nafeza assessment, without registration."""
    return compare_nafeza_service(db, request)


@customs_tariff_router.get("/export-csv", summary="Export all customs tariffs to CSV", dependencies=[can_view])
def export_tariffs_csv(
    lang: str = Query("ar", pattern="^(ar|en)$"),
    db: Session = Depends(get_db),
):
    tariffs, _ = get_all_tariffs_service(db, include_inactive=True, limit=None)
    headers = MasterDataExportImportHelper.get_localized_headers("customs_tariff", lang=lang)
    rows = []
    for t in tariffs:
        rows.append([
            t.hs_code,
            t.hs_description,
            t.customs_category or '',
            t.customs_duty_rate,
            t.vat_rate,
            t.schedule_tax_rate,
            t.development_fee_rate,
            t.customs_service_fee_rate,
            MasterDataExportImportHelper.format_bool(t.requires_acid, lang=lang),
            MasterDataExportImportHelper.format_bool(t.requires_coo, lang=lang),
            MasterDataExportImportHelper.format_bool(t.requires_inspection, lang=lang),
            t.regulatory_authority or '',
            t.effective_from,
            t.effective_to or '',
            MasterDataExportImportHelper.format_status(t.is_active, lang=lang),
        ])
    title = MasterDataExportImportHelper.get_localized_title("customs_tariff", lang=lang)
    content = MasterDataExportImportHelper.export_to_csv(title, headers, rows, lang=lang)
    filename = MasterDataExportImportHelper.standard_export_filename("Customs_Tariff_Schedule", "csv")
    return MasterDataExportImportHelper.as_csv_response(filename, content)


@customs_tariff_router.get("/export-excel", summary="Export all customs tariffs to Excel (XLSX)", dependencies=[can_view])
def export_tariffs_excel(
    lang: str = Query("ar", pattern="^(ar|en)$"),
    db: Session = Depends(get_db),
):
    tariffs, _ = get_all_tariffs_service(db, include_inactive=True, limit=None)
    headers = MasterDataExportImportHelper.get_localized_headers("customs_tariff", lang=lang)
    rows = []
    for t in tariffs:
        rows.append([
            t.hs_code,
            t.hs_description,
            t.customs_category or '',
            t.customs_duty_rate,
            t.vat_rate,
            t.schedule_tax_rate,
            t.development_fee_rate,
            t.customs_service_fee_rate,
            MasterDataExportImportHelper.format_bool(t.requires_acid, lang=lang),
            MasterDataExportImportHelper.format_bool(t.requires_coo, lang=lang),
            MasterDataExportImportHelper.format_bool(t.requires_inspection, lang=lang),
            t.regulatory_authority or '',
            t.effective_from,
            t.effective_to or '',
            MasterDataExportImportHelper.format_status(t.is_active, lang=lang),
        ])
    title = MasterDataExportImportHelper.get_localized_title("customs_tariff", lang=lang)
    content = MasterDataExportImportHelper.export_to_excel(title, headers, rows, lang=lang)
    filename = MasterDataExportImportHelper.standard_export_filename("Customs_Tariff_Schedule", "xlsx")
    return MasterDataExportImportHelper.as_excel_response(filename, content)


@customs_tariff_router.get("/export-pdf", summary="Export all customs tariffs to PDF", dependencies=[can_view])
def export_tariffs_pdf(
    lang: str = Query("ar", pattern="^(ar|en)$"),
    db: Session = Depends(get_db),
):
    tariffs, _ = get_all_tariffs_service(db, include_inactive=True, limit=None)
    headers = MasterDataExportImportHelper.get_localized_headers("customs_tariff", lang=lang, is_pdf=True)
    rows = []
    for t in tariffs:
        rows.append([
            t.hs_code,
            t.hs_description,
            t.customs_category or '',
            f"{t.customs_duty_rate}%",
            f"{t.vat_rate}%",
            MasterDataExportImportHelper.format_bool(t.requires_acid, lang=lang),
            MasterDataExportImportHelper.format_status(t.is_active, lang=lang),
        ])
    title = MasterDataExportImportHelper.get_localized_title("customs_tariff", lang=lang)
    content = MasterDataExportImportHelper.export_to_pdf(title, headers, rows, lang=lang)
    filename = MasterDataExportImportHelper.standard_export_filename("Customs_Tariff_Schedule", "pdf")
    return MasterDataExportImportHelper.as_pdf_response(filename, content)


@customs_tariff_router.get("/hs/{hs_code}", response_model=CustomsTariffResponse, dependencies=[can_view])
def get_tariff_by_hs_code(
    hs_code: str,
    on_date: Optional[date] = Query(None, description="تاريخ الاستعلام لتحديد الإصدار الساري في ذلك التاريخ"),
    db: Session = Depends(get_db),
):
    cache_key = f"customs_tariff:hs:{hs_code}:{on_date}"
    cached = memory_cache.get(cache_key)
    if cached is not None:
        return cached
    res = get_tariff_by_hs_code_service(db, hs_code, on_date=on_date)
    memory_cache.set(cache_key, res, ttl_seconds=300)
    return res


# Note: Specific routes (/export-template, /fee-codes) defined before /{tariff_id}
# to prevent /{tariff_id} from capturing those string path segments as an integer id.
@customs_tariff_router.get("/export-template", dependencies=[can_view])
def export_customs_tariff_template():
    """
    Download sample CSV template for Egyptian Customs Tariff (MD-008).
    """
    csv_content = (
        "hs_code,hs_description,customs_category,customs_duty_rate,vat_rate,schedule_tax_rate,development_fee_rate,import_fee_rate,regulatory_authority,requires_coo,requires_inspection,requires_acid,notes\n"
        "0000.00.00,Sample Template Item (Replace with real data),General,,,,,GOEIC,true,true,true,Example Row Only\n"
    )
    return Response(
        content=csv_content,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=customs_tariff_template.csv"},
    )


@customs_tariff_router.get("/fee-codes", response_model=List[FeeCodeResponse], dependencies=[can_view])
def get_all_fee_codes(include_inactive: bool = Query(False), db: Session = Depends(get_db)):
    """
    استرجاع رسوم الإقرارات والنافذة الموحدة الرسمية.
    """
    return get_all_fee_codes_service(db, include_inactive)


@customs_tariff_router.post("/fee-codes", response_model=FeeCodeResponse, dependencies=[can_edit])
def create_fee_code(data: FeeCodeCreate, db: Session = Depends(get_db)):
    """
    إضافة كود رسم جديد لقائمة تحصيل نافذة والجمارك المصرية.
    """
    return create_fee_code_service(db, data)


# ==================================================
# Trade remedies (anti-dumping / safeguard / countervailing) — declared before /{tariff_id}
# ==================================================

@customs_tariff_router.get(
    "/trade-remedies", response_model=List[TradeRemedyMeasureResponse], dependencies=[can_view]
)
def list_trade_remedies(
    hs_code: Optional[str] = Query(None),
    origin_country: Optional[str] = Query(None),
    measure_type: Optional[str] = Query(None),
    include_inactive: bool = Query(False),
    db: Session = Depends(get_db),
):
    return trade_remedy_service.list_trade_remedy_measures(db, hs_code, origin_country, measure_type, include_inactive)


@customs_tariff_router.post(
    "/trade-remedies", response_model=TradeRemedyMeasureResponse, status_code=201, dependencies=[can_edit]
)
def create_trade_remedy(
    payload: TradeRemedyMeasureCreate, db: Session = Depends(get_db), current_user=Depends(get_current_user)
):
    return trade_remedy_service.create_trade_remedy_measure(db, payload, current_user.username)


@customs_tariff_router.put(
    "/trade-remedies/{measure_id}", response_model=TradeRemedyMeasureResponse, dependencies=[can_edit]
)
def update_trade_remedy(
    measure_id: int,
    payload: TradeRemedyMeasureUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    return trade_remedy_service.update_trade_remedy_measure(db, measure_id, payload, current_user.username)


@customs_tariff_router.delete(
    "/trade-remedies/{measure_id}", response_model=TradeRemedyMeasureResponse, dependencies=[can_edit]
)
def delete_trade_remedy(
    measure_id: int,
    version: Optional[int] = Query(None, ge=1, description="Expected record version for optimistic locking"),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    return trade_remedy_service.soft_delete_trade_remedy_measure(db, measure_id, current_user.username, expected_version=version)


@customs_tariff_router.post(
    "/trade-remedies/{measure_id}/restore", response_model=TradeRemedyMeasureResponse, dependencies=[can_edit]
)
def restore_trade_remedy(
    measure_id: int,
    version: Optional[int] = Query(None, ge=1, description="Expected record version for optimistic locking"),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    return trade_remedy_service.restore_trade_remedy_measure(db, measure_id, current_user.username, expected_version=version)


@customs_tariff_router.get("/{tariff_id}", response_model=CustomsTariffResponse, dependencies=[can_view])
def get_tariff(tariff_id: int, db: Session = Depends(get_db)):
    return get_tariff_by_id_service(db, tariff_id)


@customs_tariff_router.put("/{tariff_id}", response_model=CustomsTariffResponse, dependencies=[can_edit])
def update_tariff(tariff_id: int, data: CustomsTariffUpdate, db: Session = Depends(get_db)):
    try:
        res = update_tariff_service(db, tariff_id, data)
        memory_cache.clear_prefix("customs_tariff:")
        return res
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@customs_tariff_router.delete("/{tariff_id}", response_model=CustomsTariffResponse, dependencies=[can_edit])
def delete_tariff(
    tariff_id: int,
    version: Optional[int] = Query(None, ge=1, description="Expected record version for optimistic locking"),
    db: Session = Depends(get_db),
):
    res = delete_tariff_service(db, tariff_id, expected_version=version)
    memory_cache.clear_prefix("customs_tariff:")
    return res


@customs_tariff_router.patch("/{tariff_id}/restore", response_model=CustomsTariffResponse, dependencies=[can_edit])
def restore_tariff(
    tariff_id: int,
    version: Optional[int] = Query(None, ge=1, description="Expected record version for optimistic locking"),
    db: Session = Depends(get_db),
):
    res = restore_tariff_service(db, tariff_id, expected_version=version)
    memory_cache.clear_prefix("customs_tariff:")
    return res


@customs_tariff_router.post("/hs/{hs_code}/verify", response_model=CustomsTariffResponse, dependencies=[can_edit])
def verify_and_update_tariff(
    hs_code: str, request: TariffVerificationRequest, db: Session = Depends(get_db)
):
    """
    تسجيل مراجعة يدوية وتحديث لبيانات البند الجمركي (Addendum 3 Workflow).
    في حال تغيير نسب الضرائب، يتم إنشاء إيراد جديد أوتوماتيكياً والحفاظ على السجل التاريخي.
    """
    res = verify_and_update_tariff_service(db, hs_code, request)
    memory_cache.clear_prefix("customs_tariff:")
    return res


@customs_tariff_router.get("/hs/{hs_code}/agreements", response_model=List[PreferentialAgreementResponse], dependencies=[can_view])
def get_agreements_by_hs_code(
    hs_code: str, origin_country: Optional[str] = Query(None), db: Session = Depends(get_db)
):
    """
    استرجاع الاتفاقيات التجارية التفضيلية الخاصة ببند جمركي معين.
    """
    return get_agreements_by_hs_code_service(db, hs_code, origin_country)


@customs_tariff_router.post("/agreements", response_model=PreferentialAgreementResponse, dependencies=[can_edit])
def create_preferential_agreement(
    data: PreferentialAgreementCreate, db: Session = Depends(get_db)
):
    """
    إضافة اتفاقية تفضيلية جديدة مرتبط بدولة منشأ وبند جمركي.
    """
    res = create_preferential_agreement_service(db, data)
    memory_cache.clear_prefix("customs_tariff:")
    return res


@customs_tariff_router.post("/upload-excel", dependencies=[can_edit])
def upload_customs_tariffs(file: UploadFile = File(...), db: Session = Depends(get_db)):
    """
    Upload CSV file containing Nafeza/Egyptian Customs Tariffs (HS Codes) for bulk creation or update.
    """
    contents = read_upload_bytes_sync(file, {".csv"}, max_bytes=5 * 1024 * 1024)
    res = bulk_import_tariffs_service(db, contents, safe_filename(file.filename, "uploaded.csv"))
    memory_cache.clear_prefix("customs_tariff:")
    return res


@customs_tariff_router.post("/parse-text", response_model=SmartTariffParseResponse, dependencies=[can_view])
def parse_smart_nafeza_tariff_text(payload: SmartTariffParseRequest, db: Session = Depends(get_db)):
    """
    محلل وصائغ النصوص الجمركية الذكي (Smart Nafeza Tariff Text Parser).
    يقوم بتحليل نص البند المجمع المنسوخ من موقع/شيت نافذة واستخراج كود البند والوصف والضرائب والاتفاقيات،
    مع مقارنة التعديلات والإضافات والمحذوفات فورياً بالنسخة السابقة الفعالة في قاعدة البيانات.
    """
    try:
        return parse_smart_nafeza_tariff_text_service(payload.raw_text, db=db)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@customs_tariff_router.post("/with-agreements", dependencies=[can_edit])
def save_tariff_with_agreements(payload: TariffAgreementBulkSaveRequest, db: Session = Depends(get_db)):
    """
    حفظ/تحديث البند الجمركي مع كافة الاتفاقيات التفضيلية الخاصة به مع الحفاظ الكامل على السجلات واللقطات التاريخية.
    """
    return save_tariff_with_agreements_service(db, payload)


@customs_tariff_router.post("/check-duty-for-origin", response_model=OriginDutyCheckResponse, dependencies=[can_view])
def check_duty_for_origin_and_document(payload: OriginDutyCheckRequest, db: Session = Depends(get_db)):
    """
    استعلام وتقييم فئة الضريبة الجمركية والتنبيهات حسب بلد المنشأ وتأكيد المستند المطلوب (EUR.1).
    """
    return evaluate_duty_by_origin_and_document_service(db, payload)


@customs_tariff_router.get("/history/{hs_code}", dependencies=[can_view])
def get_tariff_version_history(hs_code: str, db: Session = Depends(get_db)):
    """
    استعلام سجل تاريخ السريان والإصدارات السابقة والحالية للبند الجمركي (HS Code Tariff History).
    """
    return get_tariff_version_history_service(db, hs_code)


@customs_tariff_router.post("/simulate-file/{import_file_id}", response_model=ImportFileCustomsSimulationResponse, dependencies=[can_simulate])
def simulate_import_file_customs_duties(
    import_file_id: int,
    payload: Optional[ImportFileCustomsSimulationRequest] = None,
    db: Session = Depends(get_db),
):
    """
    محاكاة واحتساب الرسوم والضرائب التقديرية لملف استيرادي (PL-07: Customs Duty Simulation)
    تستخرج بنود أمر الشراء أو الفواتير والنولون المعتمد وأسعار الصرف، وتحسب الرسوم وتحدث دراسة الاستشارة.
    """
    return simulate_import_file_customs_duty_service(db, import_file_id, payload)
