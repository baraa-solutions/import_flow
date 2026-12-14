from typing import List, Optional
from fastapi import APIRouter, Depends, Header, Query, Request, status
from modules.auth.router import get_current_user, require_admin
from modules.auth.permissions import require_permission
from database.models import User
from sqlalchemy.orm import Session

from database.database import get_db
from .schemas import (
    ACIDLiveRequest,
    CargoXEnvelopeLiveRequest,
    CargoXTransferLiveRequest,
    PKISignPayloadRequest,
    NafezaTariffParseRequest,
    NafezaTariffSyncResponse,
    CustomsExchangeRateItem,
    CustomsExchangeRateSyncResponse,
    GOEICComplianceCheckRequest,
    GOEICComplianceCheckResponse,
    AccreditedInspectionBody,
)
from .nafeza_client import NafezaIntegrationClient, get_tracking_integration_status
from .cargox_client import CargoXIntegrationClient
from .pki_signer import PKISignerService
from .goeic_client import GOEICIntegrationClient

router = APIRouter(prefix="/api/v1/integrations", tags=["Nafeza, CargoX, GOEIC & Customs Integrations"], dependencies=[Depends(get_current_user)])


def _annotate_simulated_result(result: dict, mode: str, channel_name: str) -> dict:
    """Explicitly mark MOCK integration responses so callers never treat simulated payloads as live submissions."""
    if str(mode or "MOCK").upper() == "MOCK":
        annotated = dict(result)
        annotated["is_simulated"] = True
        annotated["integration_status"] = "SIMULATED_LOCAL_ONLY"
        annotated["warning"] = (
            f"{channel_name} is running in MOCK mode; no real external transmission occurred."
        )
        return annotated
    return result


@router.post("/nafeza/request-acid")
def request_acid_from_nafeza(
    request: ACIDLiveRequest,
    current_user: User = Depends(require_permission("cargox_nafeza.manage")),
):
    client = NafezaIntegrationClient(mode=request.mode)
    res = client.request_acid_number(
        importer_id=request.importer_id,
        exporter_id=request.exporter_id,
        exporter_country_code=request.exporter_country_code,
        tariff_hs_codes=request.tariff_hs_codes,
        invoice_value_usd=request.invoice_value_usd,
    )
    return _annotate_simulated_result(res, request.mode, "Nafeza ACID")


@router.post("/cargox/create-envelope")
def create_cargox_envelope(
    request: CargoXEnvelopeLiveRequest,
    current_user: User = Depends(require_permission("cargox_nafeza.manage")),
):
    client = CargoXIntegrationClient(mode=request.mode)
    res = client.create_envelope(
        acid_number=request.acid_number,
        importer_company_code=request.importer_company_code,
        foreign_exporter_cargox_id=request.foreign_exporter_cargox_id,
        document_types=request.document_types,
    )
    return _annotate_simulated_result(res, request.mode, "CargoX Blockchain")


@router.post("/cargox/transfer-envelope")
def transfer_cargox_envelope(
    request: CargoXTransferLiveRequest,
    current_user: User = Depends(require_permission("cargox_nafeza.manage")),
):
    client = CargoXIntegrationClient(mode=request.mode)
    res = client.transfer_envelope_to_customs(
        envelope_id=request.envelope_id,
        bl_number=request.bl_number,
    )
    return _annotate_simulated_result(res, request.mode, "CargoX Transfer")


@router.post("/pki/sign-payload", dependencies=[Depends(require_admin)])
def sign_payload_with_pki(request: PKISignPayloadRequest):
    signer = PKISignerService(mode=request.mode)
    res = signer.sign_payload(request.payload_data)
    return _annotate_simulated_result(res, request.mode, "PKI Signer")


# =========================================================================
# INT-NAFEZA-008: Nafeza Tariff & Exchange Rate Endpoints
# =========================================================================

@router.post("/nafeza/tariffs/parse-and-sync", response_model=NafezaTariffSyncResponse)
def parse_and_sync_nafeza_tariff(
    request: NafezaTariffParseRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("customs_tariff.edit")),
):
    """
    محلل ومزامن بنود التعريفة الجمركية من موقع نافذة (Smart Nafeza Tariff Sync).
    يستقبل النص المنسوخ من موقع نافذة ويستخرج البند، الوصف، الضرائب والرسوم،
    والاتفاقيات التفضيلية والتخفيضات ويقوم بحفظها وتحديثها في قاعدة البيانات.
    """
    client = NafezaIntegrationClient(mode=request.mode)
    return client.parse_and_sync_tariff(db, request.raw_text)


@router.get("/nafeza/tariffs/{hs_code}", response_model=NafezaTariffSyncResponse)
def get_nafeza_tariff_details(
    hs_code: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("customs_tariff.view")),
):
    """
    استرجاع بيانات بند التعريفة الجمركية والاتفاقيات التفضيلية من منظومة نافذة/النظام.
    """
    client = NafezaIntegrationClient()
    return client.lookup_tariff_by_hs_code(db, hs_code)


@router.post("/nafeza/exchange-rates/sync", response_model=CustomsExchangeRateSyncResponse)
def sync_customs_exchange_rates(
    rates_override: Optional[dict] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("customs_tariff.edit")),
):
    """
    مزامنة أسعار الصرف الجمركية الرسمية (سعر الصرف الجمركي) الصادرة عن مصلحة الجمارك المصرية.
    تحديث جدول العملات وأسعار الصرف الفعّالة للنظام.
    """
    client = NafezaIntegrationClient()
    return client.sync_official_customs_exchange_rates(db, rates_override=rates_override)


@router.get("/nafeza/exchange-rates/latest", response_model=List[CustomsExchangeRateItem])
def get_latest_customs_exchange_rates(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("customs_tariff.view")),
):
    """
    استعراض أحدث أسعار صرف العملات الجمركية الرسمية المعتمدة في النظام.
    """
    client = NafezaIntegrationClient()
    return client.get_latest_customs_exchange_rates(db)


# =========================================================================
# INT-GOEIC-009: GOEIC Quality Inspection & Factory Registration Endpoints
# =========================================================================

@router.post("/goeic/verify-compliance", response_model=GOEICComplianceCheckResponse)
def verify_goeic_compliance(
    request: GOEICComplianceCheckRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("master_data.view")),
):
    """
    بوابة التحقق الاستباقي لهيئة الرقابة على الصادرات والواردات (GOEIC Compliance Hub).
    يتحقق من:
    1. خضوع الصنف للقرار 43 لسنة 2016 وتسجيل المصنع في القائمة البيضاء.
    2. اشتراطات الفحص المسبق قبل الشحن واعتماد شهادة المطابقة (COI).
    """
    client = GOEICIntegrationClient()
    return client.check_compliance(db, request)


@router.get("/goeic/accredited-inspection-bodies", response_model=List[AccreditedInspectionBody])
def get_goeic_accredited_inspection_bodies(
    current_user: User = Depends(require_permission("master_data.view")),
):
    """
    قائمة شركات التفتيش والفحص الدولية المعتمدة رسمياً لدى الهيئة العامة للرقابة على الصادرات والواردات.
    """
    client = GOEICIntegrationClient()
    return client.get_accredited_inspection_bodies()


# =========================================================================
# W2.5: Unified External Tracking & Nafeza Bank-Link Endpoints
# =========================================================================

@router.get("/tracking/status")
def get_external_tracking_status(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("vessel_tracking.view")),
):
    """Returns active external tracking mode (MOCK/LIVE) and safe config status without secrets."""
    return get_tracking_integration_status(db=db)


@router.post("/tracking/sync/{import_file_id}")
def sync_shipment_external_tracking(
    import_file_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("vessel_tracking.manage")),
):
    """Pulls latest tracking telemetry for an import file via the unified ExternalTrackingInterface."""
    from modules.vessel_tracking.service import VesselTrackingService

    return VesselTrackingService(db).sync_external_tracking(
        import_file_id,
        user=current_user.username,
    )


from modules.customs_clearance.router import require_bank_link_actor


@router.post("/nafeza/bank-link-message")
async def ingest_nafeza_bank_link_webhook(
    request: Request,
    import_file_id: Optional[int] = Query(None),
    import_file_code: Optional[str] = Query(None),
    acid_number: Optional[str] = Query(None),
    external_message_ref: Optional[str] = Query(None),
    x_nafeza_signature: Optional[str] = Header(None, alias="X-Nafeza-Signature"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_bank_link_actor),
):
    """Unified Nafeza single-window bank linkage webhook/message endpoint."""
    from modules.customs_clearance.schemas import NafezaBankLinkWebhookPayload
    from modules.customs_clearance.service import process_nafeza_bank_link_message_service

    raw_bytes = await request.body()
    raw_text = raw_bytes.decode("utf-8", errors="replace") if raw_bytes else "{}"
    data = await request.json() if raw_bytes else {}
    if import_file_id is not None and "import_file_id" not in data:
        data["import_file_id"] = import_file_id
    if import_file_code is not None and "import_file_code" not in data:
        data["import_file_code"] = import_file_code
    if acid_number is not None and "acid_number" not in data:
        data["acid_number"] = acid_number
    if external_message_ref is not None and "external_message_ref" not in data:
        data["external_message_ref"] = external_message_ref

    payload = NafezaBankLinkWebhookPayload(**data)
    return process_nafeza_bank_link_message_service(
        db,
        payload,
        signature_header=x_nafeza_signature,
        raw_body=raw_text,
        user=current_user.username,
        actor=current_user,
    )

