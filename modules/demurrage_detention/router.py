from typing import List, Optional
from fastapi import APIRouter, Depends, Query, Response, status
from modules.auth.router import get_current_user
from modules.auth.permissions import require_permission
from modules.users.model import User
from sqlalchemy.orm import Session
from database.database import get_db

from .schemas import (
    DemurragePolicyCreate,
    DemurragePolicyUpdate,
    DemurragePolicyResponse,
    DemurrageTrackingCreate,
    DemurrageTrackingUpdate,
    DemurrageTrackingResponse,
    DemurrageSimulationRequest,
    DemurrageSimulationResponse,
    PushToSettlementRequest,
    DualClockResponse,
    ContainerIndividualUpdate,
    FreeDaysAgreementRegister,
    FreeDaysAgreementResponse,
    ContainerRadarOverviewResponse,
    EmptyContainerReturnSubmit,
    EmptyContainerReturnResponse,
    TerminalCreate,
    TerminalUpdate,
    TerminalResponse,
    TerminalStorageRateCreate,
    TerminalStorageRateResponse,
    CarrierCreate,
    CarrierUpdate,
    CarrierResponse,
    CarrierDemurrageRateCreate,
    CarrierDemurrageRateResponse,
    RatesHistoryResponse,
)
from .service import (
    simulate_with_defaults,
    create_demurrage_policy_service,
    get_demurrage_policies_service,
    get_demurrage_policy_by_id_service,
    update_demurrage_policy_service,
    delete_demurrage_policy_service,
    create_demurrage_tracking_service,
    get_demurrage_trackings_service,
    get_demurrage_tracking_by_id_service,
    recalculate_and_update_tracking_service,
    push_demurrage_to_financial_settlement_service,
    get_dual_clock_status_service,
    get_dual_clock_by_file_service,
    update_single_container_service,
    register_free_days_agreement_service,
    get_free_days_agreement_service,
    get_containers_radar_overview_service,
    record_empty_container_return_service,
    delete_demurrage_tracking_service,
    restore_demurrage_tracking_service,
    create_terminal_service,
    get_terminals_service,
    get_terminal_by_id_service,
    update_terminal_service,
    create_terminal_storage_rate_service,
    get_terminal_storage_rates_service,
    create_carrier_service,
    get_carriers_service,
    get_carrier_by_id_service,
    update_carrier_service,
    create_carrier_demurrage_rate_service,
    get_carrier_demurrage_rates_service,
    get_rates_history_service,
)

router = APIRouter(prefix="/api/v1/demurrage-detention", tags=["Demurrage & Detention Engine"], dependencies=[Depends(get_current_user)])


# ----------------------------------------------------
# Interactive Simulator Endpoint
# ----------------------------------------------------

@router.post("/simulate", response_model=DemurrageSimulationResponse, summary="محاكي حساب غرامات وفترات سماح الحاويات والأرضيات")
def simulate_demurrage_endpoint(req: DemurrageSimulationRequest, db: Session = Depends(get_db), current_user: User = Depends(require_permission("demurrage_detention.view"))):
    return simulate_with_defaults(db, req)


# ----------------------------------------------------
# Carrier Tariff Policies Endpoints
# ----------------------------------------------------

@router.post("/policies", response_model=DemurragePolicyResponse, status_code=status.HTTP_201_CREATED, summary="إنشاء سياسة تعريفة غرامات لخط ملاحي")
def create_policy_endpoint(req: DemurragePolicyCreate, db: Session = Depends(get_db), current_user: User = Depends(require_permission("demurrage_detention.manage"))):
    return create_demurrage_policy_service(db, req, user=current_user.username)


@router.get("/policies", response_model=List[DemurragePolicyResponse], summary="استعراض سياسات غرامات الخطوط الملاحية")
def get_policies_endpoint(
    response: Response,
    carrier_name: Optional[str] = Query(None, description="تصفية باسم الخط الملاحي"),
    container_type: Optional[str] = Query(None, description="تصفية بنوع الحاوية"),
    skip: int = Query(0, ge=0),
    limit: int = Query(200, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("demurrage_detention.view")),
):
    policies, total = get_demurrage_policies_service(
        db, carrier_name=carrier_name, container_type=container_type, skip=skip, limit=limit
    )
    response.headers["X-Total-Count"] = str(total)
    return policies


@router.get("/policies/{policy_id}", response_model=DemurragePolicyResponse, summary="جلب تفاصيل سياسة غرامات محددة")
def get_policy_by_id_endpoint(policy_id: int, db: Session = Depends(get_db), current_user: User = Depends(require_permission("demurrage_detention.view"))):
    return get_demurrage_policy_by_id_service(db, policy_id)


@router.put("/policies/{policy_id}", response_model=DemurragePolicyResponse, summary="تعديل سياسة غرامات خط ملاحي")
def update_policy_endpoint(policy_id: int, req: DemurragePolicyUpdate, db: Session = Depends(get_db), current_user: User = Depends(require_permission("demurrage_detention.manage"))):
    return update_demurrage_policy_service(db, policy_id, req, user=current_user.username)


@router.delete("/policies/{policy_id}", response_model=DemurragePolicyResponse, summary="حذف سياسة غرامات (Soft Delete)")
def delete_policy_endpoint(
    policy_id: int,
    version: Optional[int] = Query(None, ge=1, description="Expected record version for optimistic locking"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("demurrage_detention.manage")),
):
    return delete_demurrage_policy_service(db, policy_id, user=current_user.username, expected_version=version)


# ----------------------------------------------------
# Container Tracking Sessions Endpoints
# ----------------------------------------------------

@router.post("/trackings", response_model=DemurrageTrackingResponse, status_code=status.HTTP_201_CREATED, summary="إنشاء جلسة تتبع حاويات وحساب غرامات")
def create_tracking_endpoint(req: DemurrageTrackingCreate, db: Session = Depends(get_db), current_user: User = Depends(require_permission("demurrage_detention.manage"))):
    return create_demurrage_tracking_service(db, req, user=current_user.username)


@router.get("/trackings", response_model=List[DemurrageTrackingResponse], summary="استعراض جلسات تتبع الحاويات")
def get_trackings_endpoint(
    response: Response,
    import_file_id: Optional[int] = Query(None, description="تصفية برقم ملف الاستيراد"),
    carrier_name: Optional[str] = Query(None, description="تصفية باسم الخط الملاحي"),
    status: Optional[str] = Query(None, description="تصفية بالحالة"),
    skip: int = Query(0, ge=0),
    limit: int = Query(200, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("demurrage_detention.view")),
):
    trackings, total = get_demurrage_trackings_service(
        db, import_file_id=import_file_id, carrier_name=carrier_name, status_filter=status, skip=skip, limit=limit
    )
    response.headers["X-Total-Count"] = str(total)
    return trackings


@router.get("/trackings/{tracking_id}", response_model=DemurrageTrackingResponse, summary="جلب تفاصيل جلسة تتبع حاويات")
def get_tracking_by_id_endpoint(tracking_id: int, db: Session = Depends(get_db), current_user: User = Depends(require_permission("demurrage_detention.view"))):
    return get_demurrage_tracking_by_id_service(db, tracking_id)


@router.put("/trackings/{tracking_id}", response_model=DemurrageTrackingResponse, summary="تحديث وإعادة حساب جلسة تتبع حاويات")
def update_tracking_endpoint(tracking_id: int, req: DemurrageTrackingUpdate, db: Session = Depends(get_db), current_user: User = Depends(require_permission("demurrage_detention.manage"))):
    return recalculate_and_update_tracking_service(db, tracking_id, req, user=current_user.username, actor=current_user)


@router.delete("/trackings/{tracking_id}", response_model=DemurrageTrackingResponse, summary="حذف جلسة تتبع حاويات (Soft Delete)")
def delete_tracking_endpoint(
    tracking_id: int,
    version: Optional[int] = Query(None, ge=1, description="Expected record version for optimistic locking"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("demurrage_detention.manage")),
):
    return delete_demurrage_tracking_service(db, tracking_id, user=current_user.username, expected_version=version)


@router.patch("/trackings/{tracking_id}/restore", response_model=DemurrageTrackingResponse, summary="استعادة جلسة تتبع حاويات محذوفة")
def restore_tracking_endpoint(
    tracking_id: int,
    version: Optional[int] = Query(None, ge=1, description="Expected record version for optimistic locking"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("demurrage_detention.manage")),
):
    return restore_demurrage_tracking_service(db, tracking_id, user=current_user.username, expected_version=version)



@router.post("/trackings/push-to-settlement", summary="ترحيل الغرامات تلقائياً إلى فواتير التسوية المالية Landed Cost")
def push_to_settlement_endpoint(req: PushToSettlementRequest, db: Session = Depends(get_db), current_user: User = Depends(require_permission("demurrage_detention.manage"))):
    return push_demurrage_to_financial_settlement_service(db, req, user=current_user.username, actor=current_user)


@router.get(
    "/trackings/{tracking_id}/dual-clock",
    response_model=DualClockResponse,
    summary="جلب رادار العداد المزدوج المتزامن (غرامات الخط الملاحي USD مقابل أرضيات ساحة الميناء EGP)",
)
def get_dual_clock_endpoint(tracking_id: int, db: Session = Depends(get_db), current_user: User = Depends(require_permission("demurrage_detention.view"))):
    return get_dual_clock_status_service(db, tracking_id)


@router.get(
    "/by-file/{import_file_id}/dual-clock",
    response_model=DualClockResponse,
    summary="جلب رادار العداد المزدوج المتزامن برقم ملف الاستيراد (LOG-DUAL-001)",
)
def get_dual_clock_by_file_endpoint(
    import_file_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("demurrage_detention.view")),
):
    return get_dual_clock_by_file_service(db, import_file_id)


@router.patch(
    "/trackings/{tracking_id}/containers/{container_no}",
    response_model=DemurrageTrackingResponse,
    summary="تحديث حاوية مفردة داخل الشحنة (خروج بوابة / إرجاع فارغ EIR / سيل ملاحي)",
)
def update_single_container_endpoint(
    tracking_id: int,
    container_no: str,
    req: ContainerIndividualUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("demurrage_detention.manage")),
):
    return update_single_container_service(db, tracking_id, container_no, req, user=current_user.username, actor=current_user)


# ----------------------------------------------------
# Free Days Agreement Endpoints (BK-02)
# ----------------------------------------------------

@router.post("/free-days-agreement", response_model=FreeDaysAgreementResponse, status_code=status.HTTP_201_CREATED, summary="تسجيل وتوثيق اتفاقية فترات السماح الممنوحة للحاويات (BK-02)")
def register_free_days_agreement_endpoint(req: FreeDaysAgreementRegister, db: Session = Depends(get_db), current_user: User = Depends(require_permission("demurrage_detention.manage"))):
    return register_free_days_agreement_service(db, req, user=current_user.username, actor=current_user)


@router.get("/free-days-agreement/{import_file_id}", response_model=FreeDaysAgreementResponse, summary="جلب بيانات اتفاقية فترات السماح المعتمدة لملف استيراد")
def get_free_days_agreement_endpoint(import_file_id: int, db: Session = Depends(get_db), current_user: User = Depends(require_permission("demurrage_detention.view"))):
    return get_free_days_agreement_service(db, import_file_id)


# ----------------------------------------------------
# TR-02: Demurrage & Detention Radar Overview Endpoint
# ----------------------------------------------------

@router.get(
    "/radar-overview",
    response_model=ContainerRadarOverviewResponse,
    summary="رادار مراقبة فترات السماح وتفادي غرامات الحاويات والأرضيات (TR-02)",
)
def get_radar_overview_endpoint(db: Session = Depends(get_db), current_user: User = Depends(require_permission("demurrage_detention.view"))):
    return get_containers_radar_overview_service(db)


# ----------------------------------------------------
# TR-05: Empty Container Return (EIR) Endpoint
# ----------------------------------------------------

@router.post(
    "/empty-container-return",
    response_model=EmptyContainerReturnResponse,
    status_code=status.HTTP_201_CREATED,
    summary="تسجيل إرجاع الحاويات الفارغة للخط الملاحي وإيصال EIR وإيقاف الغرامات (TR-05)",
)
def record_empty_container_return_endpoint(
    req: EmptyContainerReturnSubmit,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("demurrage_detention.manage")),
):
    return record_empty_container_return_service(db, req, user=current_user.username, actor=current_user)


# ----------------------------------------------------
# Terminal Management & Storage Rate Cards Endpoints
# ----------------------------------------------------

@router.get("/terminals", response_model=List[TerminalResponse], summary="استعراض قائمة مشغلي محطات الحاويات بالموانئ")
def get_terminals_endpoint(
    response: Response,
    port_name: Optional[str] = Query(None, description="تصفية بالميناء"),
    is_active: Optional[bool] = Query(True, description="الحالة"),
    skip: int = Query(0, ge=0),
    limit: int = Query(200, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("demurrage_detention.view")),
):
    items, total = get_terminals_service(db, port_name=port_name, is_active=is_active, skip=skip, limit=limit)
    response.headers["X-Total-Count"] = str(total)
    return items


@router.post("/terminals", response_model=TerminalResponse, status_code=status.HTTP_201_CREATED, summary="تسجيل مشغل محطة حاويات جديد")
def create_terminal_endpoint(
    req: TerminalCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("demurrage_detention.manage")),
):
    return create_terminal_service(db, req, user=current_user.username)


@router.get("/terminals/{terminal_id}", response_model=TerminalResponse, summary="جلب بيانات محطة حاويات محددة")
def get_terminal_by_id_endpoint(
    terminal_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("demurrage_detention.view")),
):
    return get_terminal_by_id_service(db, terminal_id)


@router.put("/terminals/{terminal_id}", response_model=TerminalResponse, summary="تعديل بيانات محطة حاويات")
def update_terminal_endpoint(
    terminal_id: int,
    req: TerminalUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("demurrage_detention.manage")),
):
    return update_terminal_service(db, terminal_id, req, user=current_user.username)


@router.get("/terminals/{terminal_id}/rates", response_model=List[TerminalStorageRateResponse], summary="استعراض السجل التاريخي لشرائح أرضيات وتخزين المحطة")
def get_terminal_storage_rates_endpoint(
    terminal_id: int,
    container_type: Optional[str] = Query(None, description="تصفية بنوع الحاوية"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("demurrage_detention.view")),
):
    return get_terminal_storage_rates_service(db, terminal_id, container_type=container_type)


@router.post("/terminals/{terminal_id}/rates", response_model=TerminalStorageRateResponse, status_code=status.HTTP_201_CREATED, summary="تسجيل إصدار تعريفة أرضيات جديد لمحطة (تاريخ سريان)")
def create_terminal_storage_rate_endpoint(
    terminal_id: int,
    req: TerminalStorageRateCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("demurrage_detention.manage")),
):
    return create_terminal_storage_rate_service(db, terminal_id, req, user=current_user.username)


# ----------------------------------------------------
# Carrier Management & Demurrage Rate Cards Endpoints
# ----------------------------------------------------

@router.get("/carriers", response_model=List[CarrierResponse], summary="استعراض قائمة الخطوط والتوكيلات الملاحية")
def get_carriers_endpoint(
    response: Response,
    is_active: Optional[bool] = Query(True, description="الحالة"),
    skip: int = Query(0, ge=0),
    limit: int = Query(200, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("demurrage_detention.view")),
):
    items, total = get_carriers_service(db, is_active=is_active, skip=skip, limit=limit)
    response.headers["X-Total-Count"] = str(total)
    return items


@router.post("/carriers", response_model=CarrierResponse, status_code=status.HTTP_201_CREATED, summary="تسجيل خط ملاحي جديد")
def create_carrier_endpoint(
    req: CarrierCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("demurrage_detention.manage")),
):
    return create_carrier_service(db, req, user=current_user.username)


@router.get("/carriers/{carrier_id}", response_model=CarrierResponse, summary="جلب بيانات خط ملاحي محدد")
def get_carrier_by_id_endpoint(
    carrier_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("demurrage_detention.view")),
):
    return get_carrier_by_id_service(db, carrier_id)


@router.put("/carriers/{carrier_id}", response_model=CarrierResponse, summary="تعديل بيانات خط ملاحي")
def update_carrier_endpoint(
    carrier_id: int,
    req: CarrierUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("demurrage_detention.manage")),
):
    return update_carrier_service(db, carrier_id, req, user=current_user.username)


@router.get("/carriers/{carrier_id}/rates", response_model=List[CarrierDemurrageRateResponse], summary="استعراض السجل التاريخي لتعريفات غرامات الخط الملاحي")
def get_carrier_demurrage_rates_endpoint(
    carrier_id: int,
    container_type: Optional[str] = Query(None, description="تصفية بنوع الحاوية"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("demurrage_detention.view")),
):
    return get_carrier_demurrage_rates_service(db, carrier_id, container_type=container_type)


@router.post("/carriers/{carrier_id}/rates", response_model=CarrierDemurrageRateResponse, status_code=status.HTTP_201_CREATED, summary="تسجيل إصدار تعريفة غرامات وتأخير جديد لخط ملاحي (تاريخ سريان)")
def create_carrier_demurrage_rate_endpoint(
    carrier_id: int,
    req: CarrierDemurrageRateCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("demurrage_detention.manage")),
):
    return create_carrier_demurrage_rate_service(db, carrier_id, req, user=current_user.username)


# ----------------------------------------------------
# Historical Rate Cards Overview Endpoint
# ----------------------------------------------------

@router.get("/rates-history", response_model=RatesHistoryResponse, summary="استعراض السجل التاريخي لتعريفات المحطات والخطوط الملاحية")
def get_rates_history_endpoint(
    terminal_id: Optional[int] = Query(None, description="تصفية بالمحطة"),
    carrier_id: Optional[int] = Query(None, description="تصفية بالخط الملاحي"),
    container_type: Optional[str] = Query(None, description="تصفية بنوع الحاوية"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("demurrage_detention.view")),
):
    return get_rates_history_service(
        db, terminal_id=terminal_id, carrier_id=carrier_id, container_type=container_type
    )


@router.get(
    "/arrival-precedence/{import_file_id}",
    summary="Resolve demurrage arrival date precedence and source metadata (D07)",
)
def get_arrival_precedence_endpoint(
    import_file_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("demurrage_detention.view")),
):
    from fastapi import HTTPException
    from modules.import_files.model import ImportFile
    from .arrival_precedence import resolve_demurrage_arrival_date

    exists = (
        db.query(ImportFile.import_file_id)
        .filter(ImportFile.import_file_id == import_file_id, ImportFile.is_active == True)
        .first()
    )
    if not exists:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Import file #{import_file_id} not found.",
        )
    resolved = resolve_demurrage_arrival_date(db, import_file_id)
    return {"import_file_id": import_file_id, **resolved.to_dict()}




