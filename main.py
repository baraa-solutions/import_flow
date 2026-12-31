import json
import re
import sys
import asyncio

if sys.platform == "win32" and sys.version_info < (3, 8):
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

from typing import Optional
from fastapi import FastAPI, Request, Response, Depends, Query, Header, HTTPException
from starlette.middleware.base import BaseHTTPMiddleware

# ==================================================
# Database
# ==================================================

from database.database import Base
from database.database import engine
from database.database import DB_PATH
from utils.db_safety import (
    MAINTENANCE_DETAIL,
    checkpoint_wal,
    enter_maintenance_mode,
    is_maintenance_mode,
    is_request_allowed_in_maintenance,
    read_installed_version,
    version_file_path,
)


# ==================================================
# Import Models
# ==================================================

from modules.import_companies.model import ImportCompany
from modules.certifications.model import CertificateRecord, CompanyCertifications
from modules.goeic.model import CompanyGoeicRegistration, CompanyRegistrationStep
from modules.suppliers.model import Supplier
from modules.supplier_refunds.model import SupplierRefund
from modules.external_service_providers.model import ExternalServiceProvider
from modules.users.model import User, Role, Permission, RolePermission, UserPermission
from modules.auth.revoked_token_model import RevokedToken
from modules.auth.refresh_token_model import RefreshToken
from modules.common.concurrency import ConcurrencyConflictLog
from modules.record_locks.model import RecordLock
from modules.audit_logs.model import AuditLog
from modules.incoterms.model import Incoterm, CostItem, IncotermResponsibility
from modules.customs_tariff.model import CustomsTariff
from modules.transport_locations.model import TransportLocation
from modules.currencies.model import Currency, ExchangeRate
from modules.projects.model import Project
from modules.purchase_orders.model import POLineItem, POPaymentInstallment, PurchaseOrder
from modules.cbm_calculator.model import CBMCalculation, CBMCalculationItem
from modules.shipping_scenarios.model import ShippingEvaluationSession, ShippingScenarioItem
from modules.customs_consultation.model import CustomsConsultationSession, CustomsChecklistItem
from modules.freight_quotations.model import FreightRFQRequest, FreightQuotationItem
from modules.customs_clearance_quotations.model import CustomsClearanceRFQ, CustomsClearanceQuotationItem, ClearanceServicePriceListItem
from modules.financial_approval.model import (
    PaymentRequestSession,
    ImportBudgetApproval,
    SwiftExtractionBatch,
    SwiftExtractionField,
    OcrCorrectionsLog,
)
from modules.import_documentation.model import (
    AcidRegistrationSession,
    BankingDocumentSession,
    ShipmentDocumentItem,
    ShipmentDocumentVersion,
    CustomsDeclarationDraft,
    POPackingReconciliationSession,
    InvoiceBLMatchSession,
)

from modules.import_files.model import ImportFile
from modules.freight_booking.model import ShipmentBooking
from modules.cargo_shipping.model import CargoShippingRecord
from modules.customs_clearance.model import CustomsClearanceRecord
from modules.warehouse_receiving.model import WarehouseReceivingRecord
from modules.inland_transport.model import InlandTransportBooking
from modules.financial_settlement.model import LandedCostSettlementRecord
from modules.file_closure.model import ImportFileClosureRecord
from modules.notifications.model import SystemNotification
from modules.smart_tasks.model import SmartTask
from modules.shipment_updates.model import ShipmentUpdateLog
from modules.demurrage_detention.model import DemurragePolicy, DemurrageTracking
from modules.smart_document_upload.model import UploadSession
from modules.docs_customs_approval.model import (
    CustomsDocumentApproval,
    DiscrepancyRectificationTicket,
    DocsCustomsApprovalSession,
)
from modules.cargox.model import CargoXEnvelope, CargoXEnvelopeDocument, CargoXStandardInvoiceReviewSession
from modules.original_documents_collection.model import OriginalDocumentsCollectionSession
from modules.cargo_insurance.model import CargoInsuranceCertificate
from modules.route_intelligence.model import RouteOperationalNote
from modules.simulation.model import SavedSimulationScenario
from modules.lifecycle_board.model import (
    ShipmentStageActivity,
    StepConfig,
    StepConfigAuditLog,
    PendingReferenceRecord,
)
from modules.smart_email_listener.model import InboundEmailLog, EmailSettings
from modules.formal_letters.model import FormalLetterRecord
from modules.freight_data_connector.model import (
    FreightIndexSnapshot,
    DemurrageRule,
    PortDemurrageTariff,
    ExternalApiQuotaLog,
)
from modules.expense_catalog.model import ExpenseCatalog
from modules.experience_guide.model import GuideEntry, GuideEntryScope
from modules.smart_checklists.model import ImportFileChecklistItem
from modules.recalculation.model import RecalculationDependencyMap, RecalculationLog
from modules.logistics_invoices.model import (
    LogisticsServiceInvoice,
    LogisticsInvoiceLine,
    LogisticsInvoiceContainer,
    InsurancePolicy,
    ClearanceAdvancePayment,
    ClearanceAdvanceSettlement,
    LogisticsPaymentVoucher,
    InvoiceKnockoff,
)
from modules.containers.model import ShipmentContainer
from modules.vessel_tracking.model import Vessel, VesselPositionLog, ShipmentVesselTracking
from modules.bank_form4.model import BankForm4Record
from modules.broker_custody.model import BrokerCustodyAdvance, BrokerExpenseItem
from modules.port_storage.model import PortTerminalRate, PortStorageAccrual
from modules.customs_abandonment.model import CustomsAbandonmentRadar
from modules.inspection_appeals.model import InspectionAppeal
from modules.custody_release.model import CustodyReleaseDossier
from modules.reexport_protocol.model import ReexportDossier
from modules.container_deposit.model import ContainerDepositLedger
from modules.air_freight.model import AirShipmentRecord, DraftAwbReviewSession



# ==================================================
# Import Routers
# ==================================================

from modules.import_companies.router import import_router
from modules.suppliers.router import supplier_router
from modules.external_service_providers.router import router as provider_router
from modules.audit_logs.router import router as audit_router
from modules.auth.router import router as auth_router, require_admin
from modules.incoterms.router import incoterms_router
from modules.customs_tariff.router import customs_tariff_router
from modules.transport_locations.router import router as transport_locations_router
from modules.currencies.router import router as currencies_router
from modules.projects.router import router as projects_router
from modules.purchase_orders.router import router as purchase_orders_router
from modules.purchase_orders.installment_router import po_installments_router
from modules.cbm_calculator.router import router as cbm_calculator_router
from modules.ai_assistant.router import router as ai_assistant_router
from modules.shipping_scenarios.router import router as shipping_scenarios_router
from modules.customs_consultation.router import router as customs_consultation_router
from modules.freight_quotations.router import router as freight_quotations_router
from modules.customs_clearance_quotations.router import router as customs_clearance_quotations_router
from modules.financial_approval.router import router as financial_approval_router
from modules.import_documentation.router import router as import_documentation_router
from modules.import_files.router import router as import_files_router
from modules.freight_booking.router import router as freight_booking_router
from modules.cargo_shipping.router import router as cargo_shipping_router
from modules.cargo_insurance.router import router as cargo_insurance_router
from modules.customs_clearance.router import router as customs_clearance_router
from modules.warehouse_receiving.router import router as warehouse_receiving_router
from modules.inland_transport.router import router as inland_transport_router
from modules.financial_settlement.router import router as financial_settlement_router
from modules.file_closure.router import router as file_closure_router
from modules.notifications.router import router as notifications_router, ws_router as notifications_ws_router
from modules.integrations.router import router as integrations_router
from modules.container_loader.router import container_loader_router
from modules.smart_tasks.router import router as smart_tasks_router
from modules.shipment_updates.router import router as shipment_updates_router
from modules.import_requirements.router import router as import_requirements_router
from modules.demurrage_detention.router import router as demurrage_detention_router
from modules.lifecycle_board.router import router as lifecycle_board_router
from modules.smart_document_upload.router import router as smart_document_upload_router
from modules.docs_customs_approval.router import router as docs_customs_approval_router
from modules.cargox.router import router as cargox_router
from modules.original_documents_collection.router import router as original_documents_collection_router
from modules.production_sync.router import router as production_sync_router
from modules.route_intelligence.router import router as route_intelligence_router
from modules.simulation.router import router as simulation_router
from modules.smart_email_listener.router import router as smart_email_listener_router, compat_router as smart_email_compat_router
from modules.formal_letters.router import router as formal_letters_router
from modules.freight_data_connector.router import freight_data_router
from modules.expense_catalog.router import router as expense_catalog_router
from modules.experience_guide.router import router as experience_guide_router
from modules.smart_checklists.router import router as smart_checklists_router
from modules.recalculation.router import router as recalculation_router
from modules.system_observability.router import router as system_observability_router
from modules.app_update.router import router as app_update_router
from modules.logistics_invoices.router import router as logistics_invoices_router
from modules.containers.router import router as containers_router
from modules.vessel_tracking.router import router as vessel_tracking_router
from modules.bank_form4.router import router as bank_form4_router
from modules.broker_custody.router import router as broker_custody_router
from modules.port_storage.router import router as port_storage_router
from modules.customs_abandonment.router import router as customs_abandonment_router
from modules.inspection_appeals.router import router as inspection_appeals_router
from modules.inspection_requests.router import router as inspection_requests_router
from modules.custody_release.router import router as custody_release_router
from modules.reexport_protocol.router import router as reexport_protocol_router
from modules.container_deposit.router import router as container_deposit_router
from modules.system_parameters.router import router as system_parameters_router
from modules.stage_notes.router import router as stage_notes_router
from modules.master_items.router import router as master_items_router
from modules.logistics_rules.router import router as logistics_rules_router
from modules.customs_regimes.router import router as customs_regimes_router
from modules.trade_agreements.router import router as trade_agreements_router
from modules.legal_claims.router import router as legal_claims_router
from modules.container_tracking.router import router as container_tracking_router
from modules.split_shipments.router import router as split_shipments_router
from modules.multimodal_freight.router import router as multimodal_freight_router
from modules.air_freight.router import router as air_freight_router
from modules.regulatory_matrix.router import router as regulatory_matrix_router
from modules.trade_finance.router import router as trade_finance_router
from modules.logistics_exceptions.router import router as logistics_exceptions_router
from modules.deposits_recovery.router import router as deposits_recovery_router
from modules.vendor_quality.router import router as vendor_quality_router
from modules.air_operations.router import router as air_operations_router
from modules.pulse.router import router as pulse_router
from modules.certifications.router import center_router as certifications_center_router, router as certifications_router
from modules.goeic.router import goeic_router
from modules.compliance.router import compliance_router
from modules.supplier_refunds.router import router as supplier_refunds_router
from modules.record_locks.route_guard import EditLockEnforcementMiddleware
from modules.record_locks.router import router as record_locks_router
from modules.document_validity.model import DocumentValidityRule, GaftaMemberCountry
from modules.document_validity.router import router as document_validity_router
from modules.supplier_documents.model import (
    ImportSupplierDocument,
    ImportSupplierDocumentVersion,
    ItemUomConversion,
    SupplierCodeAlias,
    SupplierMaterialCode,
)
from modules.supplier_documents.router import router as supplier_documents_router
from modules.supplier_invoices.model import (
    PoLineInvoiceAllocation,
    SupplierInvoice,
    SupplierInvoiceCharge,
    SupplierInvoiceLine,
    SupplierInvoiceSwiftException,
)
from modules.supplier_invoices.router import router as supplier_invoices_router
from modules.packing_lists.model import (
    HandlingUnit,
    HandlingUnitContent,
    PackingList,
    PackingLotRecord,
)
from modules.packing_lists.router import router as packing_lists_router
from modules.delivery_notes.model import DeliveryNote, DeliveryNoteLine
from modules.delivery_notes.router import router as delivery_notes_router
from modules.egs_codes.model import EgsCodeMapping
from modules.egs_codes.router import router as egs_codes_router
from modules.system_observability.middleware import ObservabilityMiddleware
from modules.system_observability.service import setup_query_listener

# Setup query execution timing on SQLAlchemy engine
setup_query_listener(engine)

# ==================================================
# Create FastAPI Application
# ==================================================

import logging as _logging
import settings as _settings
from contextlib import asynccontextmanager

_startup_upgrade_done = False


def run_startup_database_upgrade() -> None:
    """Execute safe incremental schema upgrade and startup drift check once during app lifecycle."""
    global _startup_upgrade_done
    if _startup_upgrade_done:
        return
    _startup_upgrade_done = True
    try:
        from database.schema_upgrade_service import SchemaUpgradeService

        SchemaUpgradeService.execute_safe_startup_upgrade(
            target_engine=engine,
            metadata=Base.metadata,
        )
    except Exception as _startup_exc:  # noqa: BLE001 - any failure must block writes, not crash silently
        _logging.getLogger("main").critical(
            "Startup database upgrade raised %s: %s", type(_startup_exc).__name__, _startup_exc, exc_info=True
        )
        enter_maintenance_mode(f"startup upgrade raised {type(_startup_exc).__name__}: {_startup_exc}")

    # Non-blocking Schema Drift Verification & Startup Guard
    if getattr(_settings, "ENABLE_STARTUP_DRIFT_CHECK", False):
        try:
            import time
            from pathlib import Path
            from scripts.check_schema_drift import check_schema_drift, DEFAULT_IGNORE_FILE

            _t0 = time.perf_counter()
            _report = check_schema_drift(
                Path(DB_PATH),
                strict=False,
                ignore_file_path=DEFAULT_IGNORE_FILE,
            )
            _elapsed = time.perf_counter() - _t0

            if _report["has_drift"]:
                _logging.getLogger("main").warning(
                    "SCHEMA DRIFT DETECTED at startup (in %.2fs): %d missing columns, %d missing tables (DB=%s, rev=%s vs head=%s)",
                    _elapsed,
                    len(_report["diffs"]["missing_columns"]),
                    len(_report["diffs"]["missing_tables"]),
                    Path(DB_PATH).name,
                    _report["alembic_version_db"],
                    _report["alembic_version_head"],
                )
            else:
                _logging.getLogger("main").info(
                    "Startup database check passed (%.2fs): 0 drift on %s (rev=%s)",
                    _elapsed,
                    Path(DB_PATH).name,
                    _report["alembic_version_db"],
                )

            if _report["warnings"]:
                for _w in _report["warnings"]:
                    _logging.getLogger("main").warning("Database Warning: %s", _w)
        except Exception as _drift_exc:
            _logging.getLogger("main").warning("Startup schema drift check skipped due to error: %s", _drift_exc)


@asynccontextmanager
async def lifespan(app: FastAPI):
    import os
    run_startup_database_upgrade()

    try:
        from utils.db_safety import harden_database_file_permissions
        harden_database_file_permissions(DB_PATH)
    except Exception as _acl_exc:  # noqa: BLE001
        _logging.getLogger("main").warning("Startup DB ACL hardening skipped: %s", _acl_exc)

    try:
        from database.database import SessionLocal
        from modules.auth.security import token_revocation_manager

        _rev_db = SessionLocal()
        try:
            token_revocation_manager.init_from_db(_rev_db)
        finally:
            _rev_db.close()
    except Exception as _rev_exc:  # noqa: BLE001
        _logging.getLogger("main").warning("Startup token revocation preload skipped: %s", _rev_exc)

    eta_stop_event = None
    eta_scheduler_task = None
    if getattr(_settings, "ENABLE_ETA_SCHEDULER", True) and not os.getenv("PYTEST_CURRENT_TEST"):
        from modules.freight_booking.eta_scheduler import eta_scheduler_loop

        eta_stop_event = asyncio.Event()
        eta_scheduler_task = asyncio.create_task(eta_scheduler_loop(eta_stop_event))

    digest_stop_event = None
    digest_scheduler_task = None
    if getattr(_settings, "ENABLE_MORNING_DIGEST_SCHEDULER", False) and not os.getenv("PYTEST_CURRENT_TEST"):
        from modules.notifications.morning_digest_service import morning_digest_scheduler_loop

        digest_stop_event = asyncio.Event()
        digest_scheduler_task = asyncio.create_task(morning_digest_scheduler_loop(digest_stop_event))

    try:
        yield
    finally:
        if eta_stop_event is not None and eta_scheduler_task is not None:
            eta_stop_event.set()
            eta_scheduler_task.cancel()
            try:
                await eta_scheduler_task
            except asyncio.CancelledError:
                pass
            except Exception as _sched_exc:  # noqa: BLE001
                _logging.getLogger("main").warning("ETA scheduler shutdown error: %s", _sched_exc)
        if digest_stop_event is not None and digest_scheduler_task is not None:
            digest_stop_event.set()
            digest_scheduler_task.cancel()
            try:
                await digest_scheduler_task
            except asyncio.CancelledError:
                pass
            except Exception as _digest_exc:  # noqa: BLE001
                _logging.getLogger("main").warning("Morning digest scheduler shutdown error: %s", _digest_exc)


# Interactive API docs expose the full route map: served only when ENABLE_API_DOCS is set.
INSTALLED_VERSION = read_installed_version()  # "unknown" when version.json is missing/malformed

app = FastAPI(
    title="Sorour Logistics ERP API",
    version=INSTALLED_VERSION,
    docs_url="/docs" if _settings.ENABLE_API_DOCS else None,
    redoc_url="/redoc" if _settings.ENABLE_API_DOCS else None,
    openapi_url="/openapi.json" if _settings.ENABLE_API_DOCS else None,
    lifespan=lifespan,
)

if _settings.ALLOW_DEV_AUTH_BYPASS:
    _logging.getLogger("main").warning(
        "ALLOW_DEV_AUTH_BYPASS is enabled: requests without an Authorization header are resolved to "
        "a local user. Never enable this on a networked or production deployment."
    )

# ==================================================
# API Path Normalization Middleware
# ==================================================
# Defensively normalizes duplicate path prefixes (e.g. /api/v1/api/v1/ -> /api/v1/)
# so that any legacy or un-reloaded client requests resolve seamlessly.
class PathNormalizationMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            path = scope.get("path", "")
            if path.startswith("/api/v1/api/v1/"):
                new_path = path.replace("/api/v1/api/v1/", "/api/v1/", 1)
                scope["path"] = new_path
                if "raw_path" in scope:
                    scope["raw_path"] = new_path.encode("ascii")
        await self.app(scope, receive, send)

app.add_middleware(EditLockEnforcementMiddleware, fastapi_app=app)
app.add_middleware(PathNormalizationMiddleware)

# ==================================================
# Observability & Request Correlation Middleware
# ==================================================
app.add_middleware(ObservabilityMiddleware)

# ==================================================
# Response Compression Middleware (GZip)
# ==================================================
from fastapi.middleware.gzip import GZipMiddleware

app.add_middleware(GZipMiddleware, minimum_size=1000)

# ==================================================
# Maintenance Mode (writes blocked after a failed startup DB upgrade, R8/A11)
# ==================================================
# Registered before the CORS middleware so the CORS headers still wrap the 503 response.


@app.middleware("http")
async def maintenance_mode_middleware(request: Request, call_next):
    if is_maintenance_mode() and not is_request_allowed_in_maintenance(request.method, request.url.path):
        from fastapi.responses import JSONResponse

        return JSONResponse(
            status_code=503,
            content={"detail": MAINTENANCE_DETAIL, "maintenance_mode": True},
        )
    return await call_next(request)

# ==================================================
# CORS & Private Network Access (PNA) Middleware
# ==================================================
# NOTE: We use a single unified custom middleware instead of FastAPI's built-in
# CORSMiddleware to avoid conflicts. In Starlette, middlewares execute LIFO
# (Last In, First Out), so two separate CORS handlers conflict — the http
# middleware intercepts OPTIONS before CORSMiddleware can add its headers.
# This unified handler covers both preflight (OPTIONS) and actual requests.

import re as _re

CORS_ALLOWED_METHODS = "GET, POST, PUT, DELETE, PATCH, OPTIONS, HEAD"
CORS_ALLOWED_ORIGIN_REGEX = r"^https?://(localhost|127\.0\.0\.1|0\.0\.0\.0|\[::1\]|192\.168\.\d+\.\d+|10\.\d+\.\d+\.\d+|172\.(1[6-9]|2[0-9]|3[0-1])\.\d+\.\d+)(:[0-9]+)?$"

# Keep LOCAL_ORIGIN_REGEX as alias used in the global exception handler below
LOCAL_ORIGIN_REGEX = CORS_ALLOWED_ORIGIN_REGEX


def is_cors_origin_allowed(origin: str) -> bool:
    """True for an origin in the configured allow-list (settings.CORS_ALLOWED_ORIGINS) or, unless disabled by
    CORS_ALLOW_PRIVATE_NETWORK_ORIGINS=false, an http(s) origin on localhost / a private network address."""
    if not origin:
        return False
    if origin.rstrip("/") in _settings.CORS_ALLOWED_ORIGINS:
        return True
    return bool(_settings.CORS_ALLOW_PRIVATE_NETWORK_ORIGINS and _re.match(CORS_ALLOWED_ORIGIN_REGEX, origin))


@app.middleware("http")
async def cors_and_pna_middleware(request: Request, call_next):
    raw_origin = request.headers.get("origin", "")
    # Only real local / LAN origins. "null" (sandboxed iframes, file:// pages) and "*" are never echoed back
    # with credentials: any web page could otherwise drive this API (e.g. log in with the default admin).
    is_allowed = is_cors_origin_allowed(raw_origin)

    # Security headers applied system-wide
    sec_headers = {
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "strict-origin-when-cross-origin",
        "Content-Security-Policy": "default-src 'self' 'unsafe-inline' 'unsafe-eval' data: blob:; frame-ancestors 'none'; object-src 'none';",
        "Permissions-Policy": "geolocation=(), camera=(), microphone=()",
    }
    proto = request.headers.get("x-forwarded-proto", request.url.scheme)
    if proto == "https":
        sec_headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"

    # Handle CORS preflight (OPTIONS) immediately
    if request.method == "OPTIONS":
        req_headers = request.headers.get("access-control-request-headers", "*")
        response = Response(status_code=204)
        for k, v in sec_headers.items():
            response.headers[k] = v
        if is_allowed:
            response.headers["Access-Control-Allow-Origin"] = raw_origin
            response.headers["Access-Control-Allow-Methods"] = CORS_ALLOWED_METHODS
            response.headers["Access-Control-Allow-Headers"] = req_headers
            response.headers["Access-Control-Expose-Headers"] = "*"
            response.headers["Access-Control-Allow-Credentials"] = "true"
            response.headers["Access-Control-Allow-Private-Network"] = "true"
            response.headers["Access-Control-Max-Age"] = "86400"
            response.headers["Vary"] = "Origin"
        return response

    response = await call_next(request)

    # Inject security headers on every response
    for k, v in sec_headers.items():
        response.headers[k] = v

    # Inject CORS + PNA headers strictly if origin is authorized
    if is_allowed:
        response.headers["Access-Control-Allow-Origin"] = raw_origin
        response.headers["Access-Control-Allow-Credentials"] = "true"
        response.headers["Access-Control-Allow-Private-Network"] = "true"
        response.headers["Access-Control-Expose-Headers"] = "*"
        response.headers["Vary"] = "Origin"

    return response


from fastapi.exceptions import RequestValidationError


def _sanitize_non_finite(value):
    import math
    from decimal import Decimal

    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if isinstance(value, Decimal) and not value.is_finite():
        return str(value)
    if isinstance(value, dict):
        return {k: _sanitize_non_finite(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_sanitize_non_finite(v) for v in value]
    if isinstance(value, tuple):
        return [_sanitize_non_finite(v) for v in value]
    return value


@app.exception_handler(RequestValidationError)
async def request_validation_exception_handler(request: Request, exc: RequestValidationError):
    from fastapi.encoders import jsonable_encoder
    from fastapi.responses import JSONResponse

    sanitized_errors = _sanitize_non_finite(jsonable_encoder(exc.errors()))
    return JSONResponse(status_code=422, content={"detail": sanitized_errors})


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    import logging
    import os
    import re
    from fastapi.responses import JSONResponse

    logging.getLogger("main").error(f"Unhandled server error: {exc}", exc_info=True)
    raw_origin = request.headers.get("origin", "")
    is_allowed = is_cors_origin_allowed(raw_origin)
    headers = {
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "strict-origin-when-cross-origin",
    }
    if is_allowed:
        headers["Access-Control-Allow-Origin"] = raw_origin
        headers["Access-Control-Allow-Credentials"] = "true"
        headers["Access-Control-Allow-Private-Network"] = "true"
        headers["Vary"] = "Origin"

    is_debug = os.getenv("DEBUG", "false").lower() in ("true", "1")
    detail = f"Internal Server Error: {str(exc)}" if is_debug else "Internal Server Error"
    return JSONResponse(
        status_code=500,
        content={"detail": detail},
        headers=headers,
    )



# ==================================================
# Include Routers
# ==================================================

app.include_router(auth_router)
app.include_router(import_router)
app.include_router(supplier_router)
app.include_router(provider_router)
app.include_router(audit_router)
app.include_router(incoterms_router)
app.include_router(customs_tariff_router)
app.include_router(transport_locations_router)
app.include_router(currencies_router)
app.include_router(projects_router)
app.include_router(purchase_orders_router)
app.include_router(po_installments_router)
app.include_router(cbm_calculator_router)
app.include_router(container_loader_router)
app.include_router(shipping_scenarios_router)
app.include_router(customs_consultation_router)
app.include_router(freight_quotations_router)
app.include_router(customs_clearance_quotations_router)
app.include_router(financial_approval_router)
app.include_router(import_documentation_router)
app.include_router(import_files_router)
app.include_router(freight_booking_router)
app.include_router(cargo_shipping_router)
app.include_router(cargo_insurance_router)
app.include_router(customs_clearance_router)
app.include_router(inland_transport_router)
app.include_router(warehouse_receiving_router)
app.include_router(financial_settlement_router)
app.include_router(file_closure_router)
app.include_router(notifications_router)
app.include_router(notifications_ws_router)
app.include_router(integrations_router)
app.include_router(smart_tasks_router)
app.include_router(shipment_updates_router)
app.include_router(import_requirements_router)
app.include_router(demurrage_detention_router)
app.include_router(lifecycle_board_router)
app.include_router(smart_document_upload_router)
app.include_router(docs_customs_approval_router)
app.include_router(cargox_router)
app.include_router(original_documents_collection_router)
app.include_router(production_sync_router)
app.include_router(route_intelligence_router)
app.include_router(simulation_router)
app.include_router(smart_email_listener_router)
app.include_router(smart_email_compat_router)
app.include_router(formal_letters_router)
app.include_router(freight_data_router)
app.include_router(expense_catalog_router)
app.include_router(experience_guide_router)
app.include_router(smart_checklists_router)
app.include_router(recalculation_router)
app.include_router(system_observability_router)
app.include_router(app_update_router)
app.include_router(logistics_invoices_router)
app.include_router(containers_router)
app.include_router(vessel_tracking_router)
app.include_router(bank_form4_router)
app.include_router(broker_custody_router)
app.include_router(port_storage_router)
app.include_router(customs_abandonment_router)
app.include_router(inspection_appeals_router)
app.include_router(inspection_requests_router)
app.include_router(custody_release_router)
app.include_router(reexport_protocol_router)
app.include_router(container_deposit_router)
app.include_router(system_parameters_router)
app.include_router(stage_notes_router)
app.include_router(master_items_router)
app.include_router(logistics_rules_router)
app.include_router(customs_regimes_router)
app.include_router(trade_agreements_router)
app.include_router(legal_claims_router)
app.include_router(container_tracking_router)
app.include_router(split_shipments_router)
app.include_router(multimodal_freight_router)
app.include_router(air_freight_router)
app.include_router(regulatory_matrix_router)
app.include_router(trade_finance_router)
app.include_router(logistics_exceptions_router)
app.include_router(deposits_recovery_router)
app.include_router(vendor_quality_router)
app.include_router(air_operations_router)
app.include_router(pulse_router)
app.include_router(certifications_router)
app.include_router(certifications_center_router)
app.include_router(goeic_router)
app.include_router(compliance_router)
app.include_router(ai_assistant_router)
app.include_router(supplier_refunds_router)
app.include_router(record_locks_router)
app.include_router(document_validity_router)
app.include_router(supplier_documents_router)
app.include_router(supplier_invoices_router)
app.include_router(packing_lists_router)
app.include_router(delivery_notes_router)
app.include_router(egs_codes_router)



# ==================================================
# Database Lifecycle & Startup Upgrade
# ==================================================
# Note: Schema upgrade and startup drift checks are managed cleanly
# inside the FastAPI `lifespan` context manager above (see `run_startup_database_upgrade`).
# Importing `main.py` is safe and side-effect free (no import-time DDL or migrations).




# ==================================================
# Dashboard
# ==================================================

@app.get("/")
def dashboard():
    return {
        "system": "Sorour Logistics ERP",
        "version": INSTALLED_VERSION,
        "status": "running",
    }


# ==================================================
# Health Check
# ==================================================

@app.get("/health")
@app.get("/api/v1/health")
def health_check():
    import os
    db_path = DB_PATH
    db_exists = os.path.exists(db_path)

    return {
        "status": "OK",
        "system": "Sorour Logistics ERP",
        "version": INSTALLED_VERSION,
        "database": {
            "connected": db_exists,
        },
        "maintenance_mode": is_maintenance_mode(),
    }


# ==================================================
# System Version & Client Update Check
# ==================================================

def _parse_semver(v_str: str):
    try:
        parts = [int(p) for p in re.sub(r"[^\d\.]", "", v_str.strip()).split(".")[:3]]
        while len(parts) < 3:
            parts.append(0)
        return tuple(parts)
    except Exception:
        return (0, 0, 0)


@app.get("/api/v1/system/version-check")
@app.get("/api/v1/system/version")
def system_version_check(
    client_version: Optional[str] = Query(None, description="Current client app semver"),
    x_client_version: Optional[str] = Header(None, alias="X-Client-Version"),
):
    version_file = version_file_path()
    ver_data = None
    if version_file.exists():
        try:
            with open(version_file, "r", encoding="utf-8") as f:
                ver_data = json.load(f)
        except Exception:
            ver_data = None

    req_client_ver = client_version or x_client_version

    if not ver_data:
        return {
            "status": "OK",
            "system_name": "Sorour Logistics ERP",
            "current_version": None,
            "latest_version": None,
            "client_version": req_client_ver,
            "min_compatible_version": None,
            "build_number": None,
            "has_update": False,
            "is_compatible": True,
            "force_update": False,
            "check_status": "unknown",
            "installer_url": None,
            "installer_filename": None,
            "installer_size_mb": None,
            "release_notes": [],
            "updated_at": None,
        }

    ver_str = ver_data.get("version")
    build_num = ver_data.get("build_number")
    min_compat_str = ver_data.get("min_compatible_version")

    parsed_server_ver = _parse_semver(ver_str) if ver_str else (0, 0, 0)
    parsed_min_compat = _parse_semver(min_compat_str) if min_compat_str else (0, 0, 0)

    has_update = False
    is_compatible = True
    force_update = False

    if req_client_ver and ver_str:
        parsed_client_ver = _parse_semver(req_client_ver)
        if parsed_client_ver < parsed_server_ver:
            has_update = True
        if min_compat_str and parsed_client_ver < parsed_min_compat:
            is_compatible = False
            force_update = True

    return {
        "status": "OK",
        "system_name": "Sorour Logistics ERP",
        "current_version": ver_str,
        "latest_version": ver_str,
        "client_version": req_client_ver,
        "min_compatible_version": min_compat_str,
        "build_number": build_num,
        "has_update": has_update,
        "is_compatible": is_compatible,
        "force_update": force_update,
        "check_status": "update_available" if has_update else "up_to_date",
        "installer_url": ver_data.get("installer_url"),
        "installer_filename": ver_data.get("installer_filename"),
        "installer_size_mb": ver_data.get("installer_size_mb"),
        "release_notes": ver_data.get("release_notes", []),
        "updated_at": ver_data.get("updated_at"),
    }


# ==================================================
# Graceful System Shutdown
# ==================================================

@app.post("/shutdown")
@app.post("/api/v1/shutdown")
def shutdown_system(current_user: User = Depends(require_admin)):
    import os
    import threading
    import time

    def _delayed_exit():
        time.sleep(0.3)
        checkpoint_wal(DB_PATH)
        os._exit(0)

    threading.Thread(target=_delayed_exit, daemon=True).start()
    return {
        "status": "shutting down",
        "message": "Sorour Logistics backend is shutting down gracefully...",
    }


if __name__ == "__main__":
    import uvicorn

    from utils.runtime_port import resolve_port

    uvicorn.run("main:app", host="127.0.0.1", port=resolve_port(), log_config=None, access_log=False)
