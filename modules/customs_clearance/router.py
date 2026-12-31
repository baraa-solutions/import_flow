from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Body, Depends, Header, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session

from database.database import get_db
from modules.auth.permissions import (
    effective_role_code,
    has_user_permission,
    is_admin_user,
    require_permission,
)
from modules.auth.router import get_current_user
from modules.record_locks.service import (
    EDIT_LOCK_HEADER,
    assert_edit_lock_valid,
    require_record_edit_lock,
)
from modules.import_documentation.material_exception_authority import (
    MANAGER_OVERRIDE_ROLE_CODES as _BANK_LINK_MANAGER_ROLES,
)
from modules.users.model import User
from . import repository as cc_repo
from .schemas import (
    CustomsBrokerAuthorizationSubmit,
    CustomsClearanceCreate,
    CustomsClearanceUpdate,
    CustomsClearanceResponse,
    CustomsDeclarationAdjustmentAction,
    CustomsDeclarationAdjustmentCreate,
    CustomsDeclarationAdjustmentReject,
    CustomsDeclarationAdjustmentResponse,
    DeliveryOrderPaymentSubmit,
    CustomsDeclaration46Submit,
    CustomsInspectionSamplingSubmit,
    ExemptionResolutionSubmit,
    FinalDutyAssessmentSubmit,
    CustomsDutyPaymentSubmit,
    DutyPaymentRequestSubmit,
    DutyComponentsReconcileResponse,
    DutyComponentsReconcileSubmit,
    DutyPaymentSubmit,
    CompleteReleaseSubmit,
    CustomsFinalReleaseSubmit,
    UnderBondReleaseSubmit,
    LabTestResultSubmit,
    NafezaBankLinkSubmit,
    NafezaBankLinkWebhookPayload,
    TariffCodingSubmit,
    ClearanceExpenseInvoiceCreate,
    ClearanceExpenseInvoiceResponse,
    ClearanceInvoicesSummaryResponse,
    ClearanceFollowupLogCreate,
    ClearanceFollowupLogResponse,
    RevisedEstimateSubmit,
    ApprovedBookingFreightResponse,
)
from .service import (
    create_customs_clearance_service,
    authorize_customs_broker_service,
    record_delivery_order_payment_service,
    register_customs_declaration_46_service,
    record_customs_inspection_sampling_service,
    assess_final_customs_duties_service,
    reconcile_duty_components_service,
    record_customs_duty_payment_service,
    record_duty_payment_request_service,
    record_bank_link_accepted_service,
    process_nafeza_bank_link_message_service,
    sync_nafeza_bank_link_from_external_service,
    record_tariff_coding_service,
    issue_final_customs_release_service,
    get_customs_clearance_service,
    list_customs_clearances_service,
    submit_duty_payment_service,
    complete_customs_release_service,
    issue_under_bond_release_service,
    record_lab_result_and_lift_quarantine_service,
    update_customs_clearance_service,
    soft_delete_customs_clearance_service,
    restore_customs_clearance_service,
    record_clearance_invoice_service,
    get_clearance_invoices_by_file_service,
    delete_clearance_invoice_service,
    create_clearance_followup_log_service,
    get_clearance_followup_logs_service,
    complete_clearance_followup_service,
    save_revised_estimate_service,
    get_approved_booking_freight_service,
    record_exemption_resolution_service,
    lock_declaration_service,
)
from . import adjustment_service

router = APIRouter(prefix="/api/v1/customs-clearance", tags=["Phase 7 - Customs Clearance"])

# Permission codes (modules/auth/seed_rbac.py): reads, workflow writes, and the final release.
can_view = require_permission("customs_clearance.view")
can_update = require_permission("customs_clearance.update")
can_release = require_permission("customs_clearance.release")
can_reconcile = require_permission("customs_clearance.reconcile_components")


def require_bank_link_actor(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> User:
    """Allow customs_clearance.update operators OR manager roles holding smart_checklists.override."""
    if has_user_permission(db, current_user, "customs_clearance.update"):
        return current_user
    role_code = (effective_role_code(current_user) or "").strip().upper()
    if (
        is_admin_user(current_user)
        or (
            role_code in _BANK_LINK_MANAGER_ROLES
            and has_user_permission(db, current_user, "smart_checklists.override")
        )
    ):
        return current_user
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Access denied. Permission 'customs_clearance.update' or manager override required.",
    )


def require_lock_declaration_actor(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> User:
    """Allow customs_clearance.release permission or ADMIN/GENERAL_MANAGER roles to lock a declaration."""
    if not current_user or not getattr(current_user, "is_active", False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied. Active user account required.",
        )
    role_code = (effective_role_code(current_user) or "").strip().upper()
    if (
        is_admin_user(current_user)
        or role_code in ("GENERAL_MANAGER", "ADMIN")
        or has_user_permission(db, current_user, "customs_clearance.release")
    ):
        return current_user
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Access denied. Permission 'customs_clearance.release' or ADMIN/GENERAL_MANAGER role required.",
    )


def require_finance_adjustment_approver(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> User:
    """403-before-404 guard: requires explicit active FINANCE_MANAGER, ADMIN, or OPERATIONS_MANAGER role."""
    if adjustment_service.has_finance_approval_authority(db, current_user):
        return current_user
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail={
            "code": "CC_ADJUSTMENT_APPROVAL_REQUIRED",
            "message": "Access denied. FINANCE_MANAGER, ADMIN, or OPERATIONS_MANAGER role required.",
            "required_role": adjustment_service.FIRST_APPROVER_LABEL,
        },
    )


def require_gm_adjustment_approver(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> User:
    """403-before-404 guard: requires explicit active GENERAL_MANAGER role only (no ADMIN bypass)."""
    if adjustment_service.has_gm_approval_authority(db, current_user):
        return current_user
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail={
            "code": "CC_ADJUSTMENT_APPROVAL_REQUIRED",
            "message": "Access denied. GENERAL_MANAGER role required.",
            "required_role": adjustment_service.SECOND_APPROVER_LABEL,
        },
    )


def require_any_adjustment_approver(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> User:
    """403-before-404 guard: requires step-1 (FINANCE_MANAGER/ADMIN/OPERATIONS_MANAGER) or GENERAL_MANAGER role."""
    if adjustment_service.has_any_approval_authority(db, current_user):
        return current_user
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail={
            "code": "CC_ADJUSTMENT_APPROVAL_REQUIRED",
            "message": "Access denied. FINANCE_MANAGER, ADMIN, OPERATIONS_MANAGER, or GENERAL_MANAGER role required.",
            "required_role": adjustment_service.ANY_APPROVER_LABEL,
        },
    )


@router.get("", response_model=List[CustomsClearanceResponse])
def list_customs_clearances(
    response: Response,
    include_inactive: bool = Query(False, description="Include soft-deleted records"),
    import_file_id: Optional[int] = Query(None, description="Filter by import file ID"),
    status_filter: Optional[str] = Query(None, alias="status", description="Filter by operational status"),
    search: Optional[str] = Query(None, description="Search term"),
    skip: Optional[int] = Query(None, ge=0, description="Offset for pagination"),
    limit: Optional[int] = Query(None, ge=1, le=500, description="Limit for pagination"),
    db: Session = Depends(get_db),
    current_user: User = Depends(can_view),
):
    items, total = list_customs_clearances_service(
        db,
        include_inactive=include_inactive,
        import_file_id=import_file_id,
        status=status_filter,
        search=search,
        skip=skip,
        limit=limit,
    )
    response.headers["X-Total-Count"] = str(total)
    return items


@router.post("", response_model=CustomsClearanceResponse, status_code=status.HTTP_201_CREATED)
def create_customs_clearance(
    schema: CustomsClearanceCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_update),
):
    return create_customs_clearance_service(db, schema, user=current_user.username)


def _assert_clearance_edit_lock(
    db: Session,
    *,
    import_file_id: Optional[int],
    user: User,
    lock_token: Optional[str],
    import_file_code: Optional[str] = None,
    acid_number: Optional[str] = None,
    customs_clearance_id: Optional[int] = None,
) -> None:
    """Validate edit lock against the target customs_clearance_records row (or import_files if none exists yet)."""
    resolved_file_id = import_file_id
    if resolved_file_id is None:
        if import_file_code:
            code_clean = import_file_code.strip()
            if code_clean:
                from modules.import_files.model import ImportFile

                imp_row = (
                    db.query(ImportFile)
                    .filter(
                        ImportFile.import_file_code == code_clean,
                        ImportFile.is_active == True,  # noqa: E712
                    )
                    .first()
                )
                if imp_row is not None:
                    resolved_file_id = imp_row.import_file_id
        elif acid_number:
            from modules.common.acid_rules import normalize_acid_value
            from modules.import_documentation.model import AcidRegistrationSession

            acid_clean = normalize_acid_value(acid_number)
            if acid_clean:
                acid_rows = (
                    db.query(AcidRegistrationSession)
                    .filter(
                        AcidRegistrationSession.acid_number == acid_clean,
                        AcidRegistrationSession.is_active == True,  # noqa: E712
                    )
                    .limit(2)
                    .all()
                )
                # When multiple active rows share the same ACID, defer to the service
                # so signature verification and DOC_ACID_AMBIGUOUS (409) run safely.
                if len(acid_rows) == 1 and acid_rows[0].import_file_id is not None:
                    resolved_file_id = acid_rows[0].import_file_id

    if customs_clearance_id:
        record = cc_repo.get_customs_clearance_by_id(db, customs_clearance_id)
        if record is not None:
            if resolved_file_id is not None and record.import_file_id != resolved_file_id:
                from .validators import coded_error

                raise coded_error(
                    status.HTTP_400_BAD_REQUEST,
                    "CC_RELEASE_RECORD_FILE_MISMATCH",
                    "سجل التخليص المحدد لا يخص ملف الشحنة.",
                    clearance_id=customs_clearance_id,
                    import_file_id=resolved_file_id,
                )
            assert_edit_lock_valid(
                db,
                entity_type="customs_clearance_records",
                entity_id=str(record.customs_clearance_id),
                user=user,
                lock_token=lock_token,
            )
            return

    if resolved_file_id is None:
        return

    existing = cc_repo.get_active_clearance_for_file(db, resolved_file_id)
    if existing is not None:
        assert_edit_lock_valid(
            db,
            entity_type="customs_clearance_records",
            entity_id=str(existing.customs_clearance_id),
            user=user,
            lock_token=lock_token,
        )
    else:
        assert_edit_lock_valid(
            db,
            entity_type="import_files",
            entity_id=str(resolved_file_id),
            user=user,
            lock_token=lock_token,
        )


@router.post("/authorize-broker", response_model=CustomsClearanceResponse, summary="تعيين المخلص الجمركي والتفويض الإلكتروني (CS-01)")
def authorize_customs_broker(
    payload: CustomsBrokerAuthorizationSubmit,
    x_edit_lock_token: Optional[str] = Header(None, alias=EDIT_LOCK_HEADER),
    db: Session = Depends(get_db),
    current_user: User = Depends(can_update),
):
    _assert_clearance_edit_lock(
        db, import_file_id=payload.import_file_id, user=current_user, lock_token=x_edit_lock_token
    )
    return authorize_customs_broker_service(db, payload, user=current_user.username, actor=current_user)


@router.post("/delivery-order-payment", response_model=CustomsClearanceResponse, summary="سداد إذن التسليم الملاحي واستلام D/O (CS-02)")
def record_delivery_order_payment(
    payload: DeliveryOrderPaymentSubmit,
    x_edit_lock_token: Optional[str] = Header(None, alias=EDIT_LOCK_HEADER),
    db: Session = Depends(get_db),
    current_user: User = Depends(can_update),
):
    _assert_clearance_edit_lock(
        db, import_file_id=payload.import_file_id, user=current_user, lock_token=x_edit_lock_token
    )
    return record_delivery_order_payment_service(db, payload, user=current_user.username)


@router.post("/tariff-coding", response_model=CustomsClearanceResponse, summary="تسجيل التكويد الضريبي للأصناف على نافذة (TASK-BE-10)")
def record_tariff_coding(
    payload: TariffCodingSubmit,
    x_edit_lock_token: Optional[str] = Header(None, alias=EDIT_LOCK_HEADER),
    db: Session = Depends(get_db),
    current_user: User = Depends(can_update),
):
    _assert_clearance_edit_lock(
        db, import_file_id=payload.import_file_id, user=current_user, lock_token=x_edit_lock_token
    )
    return record_tariff_coding_service(db, payload, user=current_user.username)


@router.post("/bank-link-accepted", response_model=CustomsClearanceResponse, summary="تأكيد قبول الربط البنكي على نافذة (TASK-BE-10)")
def record_bank_link_accepted(
    payload: NafezaBankLinkSubmit,
    x_edit_lock_token: Optional[str] = Header(None, alias=EDIT_LOCK_HEADER),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_bank_link_actor),
):
    _assert_clearance_edit_lock(
        db, import_file_id=payload.import_file_id, user=current_user, lock_token=x_edit_lock_token
    )
    return record_bank_link_accepted_service(db, payload, user=current_user.username, actor=current_user)


@router.post("/bank-link-message", summary="استقبال رسالة تأكيد الربط البنكي من النافذة الواحدة (G-19)")
async def receive_nafeza_bank_link_message(
    payload: NafezaBankLinkWebhookPayload,
    request: Request,
    x_nafeza_signature: Optional[str] = Header(None, alias="X-Nafeza-Signature"),
    x_edit_lock_token: Optional[str] = Header(None, alias=EDIT_LOCK_HEADER),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_bank_link_actor),
):
    _assert_clearance_edit_lock(
        db,
        import_file_id=payload.import_file_id,
        import_file_code=payload.import_file_code,
        acid_number=payload.acid_number,
        user=current_user,
        lock_token=x_edit_lock_token,
    )
    raw_bytes = await request.body()
    raw_text = raw_bytes.decode("utf-8", errors="replace") if raw_bytes else None
    return process_nafeza_bank_link_message_service(
        db,
        payload,
        signature_header=x_nafeza_signature,
        raw_body=raw_text,
        user=current_user.username,
        actor=current_user,
    )


@router.post(
    "/bank-link-sync/{import_file_id}",
    summary="مزامنة حالة تأكيد الربط البنكي من عميل نافذة الموحد (G-19)",
    dependencies=[Depends(require_record_edit_lock("import_files", id_param="import_file_id"))],
)
def sync_nafeza_bank_link(
    import_file_id: int,
    acid_number: Optional[str] = Query(None),
    manager_override: bool = Query(False),
    override_reason: Optional[str] = Query(None, max_length=1000),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_bank_link_actor),
):
    existing = cc_repo.get_active_clearance_for_file(db, import_file_id)
    if existing is not None:
        assert_edit_lock_valid(
            db,
            entity_type="customs_clearance_records",
            entity_id=str(existing.customs_clearance_id),
            user=current_user,
            lock_token=None,
            require_lock=False,
        )
    return sync_nafeza_bank_link_from_external_service(
        db,
        import_file_id,
        acid_number=acid_number,
        user=current_user.username,
        manager_override=manager_override,
        override_reason=override_reason,
        actor=current_user,
    )


@router.post("/request-duty-payment", response_model=CustomsClearanceResponse, summary="طلب سداد المطالبة الجمركية (TASK-BE-10)")
def record_duty_payment_request(
    payload: DutyPaymentRequestSubmit,
    x_edit_lock_token: Optional[str] = Header(None, alias=EDIT_LOCK_HEADER),
    db: Session = Depends(get_db),
    current_user: User = Depends(can_update),
):
    _assert_clearance_edit_lock(
        db, import_file_id=payload.import_file_id, user=current_user, lock_token=x_edit_lock_token
    )
    return record_duty_payment_request_service(db, payload, user=current_user.username)


@router.post("/revised-estimate", response_model=CustomsClearanceResponse, summary="تسجيل وتحديث التقدير المحدّث للرسوم الجمركية")
def save_revised_estimate(
    payload: RevisedEstimateSubmit,
    x_edit_lock_token: Optional[str] = Header(None, alias=EDIT_LOCK_HEADER),
    db: Session = Depends(get_db),
    current_user: User = Depends(can_update),
):
    _assert_clearance_edit_lock(
        db, import_file_id=payload.import_file_id, user=current_user, lock_token=x_edit_lock_token
    )
    return save_revised_estimate_service(db, payload, user=current_user.username)


@router.get("/approved-booking-freight/{import_file_id}", response_model=ApprovedBookingFreightResponse, summary="قراءة نولون البوكينج المعتمد لملف الشحنة")
def get_approved_booking_freight(
    import_file_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_view),
):
    return get_approved_booking_freight_service(db, import_file_id)


@router.get("/booking-freight/{import_file_id}", response_model=ApprovedBookingFreightResponse, summary="قراءة نولون البوكينج المعتمد لملف الشحنة (اسم بديل)")
def get_booking_freight_alias(
    import_file_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_view),
):
    return get_approved_booking_freight_service(db, import_file_id)


@router.post("/register-declaration-46", response_model=CustomsClearanceResponse, summary="قيد الإقرار الجمركي ونموذج 46 ك.م (CS-03)")
def register_customs_declaration_46(
    payload: CustomsDeclaration46Submit,
    x_edit_lock_token: Optional[str] = Header(None, alias=EDIT_LOCK_HEADER),
    db: Session = Depends(get_db),
    current_user: User = Depends(can_update),
):
    _assert_clearance_edit_lock(
        db, import_file_id=payload.import_file_id, user=current_user, lock_token=x_edit_lock_token
    )
    return register_customs_declaration_46_service(db, payload, user=current_user.username, actor=current_user)


@router.post("/record-inspection-sampling", response_model=CustomsClearanceResponse, summary="تسجيل الكشف والمعاينة وسحب العينات ومطابقة الرقابة (CL-01)")
def record_customs_inspection_sampling(
    payload: CustomsInspectionSamplingSubmit,
    x_edit_lock_token: Optional[str] = Header(None, alias=EDIT_LOCK_HEADER),
    db: Session = Depends(get_db),
    current_user: User = Depends(can_update),
):
    _assert_clearance_edit_lock(
        db, import_file_id=payload.import_file_id, user=current_user, lock_token=x_edit_lock_token
    )
    return record_customs_inspection_sampling_service(db, payload, user=current_user.username)


@router.post("/assess-final-duties", response_model=CustomsClearanceResponse, summary="احتساب الرسوم والضرائب الجمركية النهائية (CL-02)")
def assess_final_customs_duties(
    payload: FinalDutyAssessmentSubmit,
    x_edit_lock_token: Optional[str] = Header(None, alias=EDIT_LOCK_HEADER),
    db: Session = Depends(get_db),
    current_user: User = Depends(can_update),
):
    _assert_clearance_edit_lock(
        db, import_file_id=payload.import_file_id, user=current_user, lock_token=x_edit_lock_token
    )
    return assess_final_customs_duties_service(db, payload, user=current_user.username)


@router.post("/record-duty-payment", response_model=CustomsClearanceResponse, summary="تسجيل سداد الرسوم الجمركية بسداد / E-Finance (CL-03)")
def record_customs_duty_payment(
    payload: CustomsDutyPaymentSubmit,
    x_edit_lock_token: Optional[str] = Header(None, alias=EDIT_LOCK_HEADER),
    db: Session = Depends(get_db),
    current_user: User = Depends(can_update),
):
    _assert_clearance_edit_lock(
        db, import_file_id=payload.import_file_id, user=current_user, lock_token=x_edit_lock_token
    )
    return record_customs_duty_payment_service(db, payload, user=current_user.username)


@router.post("/issue-final-release", response_model=CustomsClearanceResponse, summary="صدور أمر الإفراج الجمركي الأخضر وبدء إجراءات النقل (CL-04)")
def issue_final_customs_release(
    payload: CustomsFinalReleaseSubmit,
    x_edit_lock_token: Optional[str] = Header(None, alias=EDIT_LOCK_HEADER),
    db: Session = Depends(get_db),
    current_user: User = Depends(can_release),
):
    _assert_clearance_edit_lock(
        db,
        import_file_id=payload.import_file_id,
        customs_clearance_id=payload.clearance_id,
        user=current_user,
        lock_token=x_edit_lock_token,
    )
    return issue_final_customs_release_service(db, payload, user=current_user.username)


# ==============================================================================
# CL-05: Clearance Fees & Port Invoices Endpoints (declared before /{record_id})
# ==============================================================================

@router.get("/wht-rate")
def clearance_wht_rate(
    on_date: date,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_view),
) -> dict[str, float | None]:
    from modules.financial_settlement.model import WHT_CLEARANCE_SERVICES
    from modules.financial_settlement.repository import get_effective_tax_rate

    rate = get_effective_tax_rate(db, WHT_CLEARANCE_SERVICES, on_date)
    return {"rate_percent": float(rate.rate_percent) if rate else None}


@router.post("/invoices", response_model=ClearanceExpenseInvoiceResponse, status_code=status.HTTP_201_CREATED, summary="تسجيل فاتورة أتعاب تخليص أو رسوم موانئ أو عتالة (CL-05)")
def record_clearance_invoice(
    payload: ClearanceExpenseInvoiceCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_update),
):
    return record_clearance_invoice_service(db, payload, current_user=current_user.username)


@router.get("/invoices/by-file/{import_file_id}", response_model=ClearanceInvoicesSummaryResponse, summary="استرجاع وتلخيص فواتير ومصاريف التخليص لملف الشحنة (CL-05)")
def get_clearance_invoices_by_file(
    import_file_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_view),
):
    return get_clearance_invoices_by_file_service(db, import_file_id)


@router.delete(
    "/invoices/{invoice_id}",
    status_code=status.HTTP_200_OK,
    summary="حذف فاتورة تخليص وإعادة احتساب الإجماليات وتكلفة الوصول",
    dependencies=[Depends(require_record_edit_lock("clearance_expense_invoices", id_param="invoice_id"))],
)
def delete_clearance_invoice(
    invoice_id: int,
    version: Optional[int] = Query(None, ge=1, description="Expected record version for optimistic locking"),
    db: Session = Depends(get_db),
    current_user: User = Depends(can_update),
):
    delete_clearance_invoice_service(db, invoice_id, current_user=current_user.username, expected_version=version)
    return {"status": "success", "message": "تم حذف فاتورة التخليص وإعادة احتساب الإجماليات بنجاح"}


# ==============================================================================
# TASK-BE-12: Clearance Followup Logs Endpoints
# ==============================================================================

@router.post("/followup-logs", response_model=ClearanceFollowupLogResponse, status_code=status.HTTP_201_CREATED, summary="تسجيل متابعة ميدانية جمركية (تثمين، معاينة، فحص)")
def create_clearance_followup_log(
    payload: ClearanceFollowupLogCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_update),
):
    return create_clearance_followup_log_service(db, payload, user=current_user.username)


@router.patch("/followup-logs/{log_id}/complete", response_model=ClearanceFollowupLogResponse, summary="تأكيد إنجاز متابعة التخليص الميداني")
def complete_clearance_followup_log(
    log_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_update),
):
    return complete_clearance_followup_service(db, log_id, user=current_user.username)


@router.get("/files/{import_file_id}/followup-logs", response_model=List[ClearanceFollowupLogResponse], summary="استرجاع متابعات التخليص الميداني لملف الشحنة")
def get_clearance_followup_logs_by_file(
    import_file_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_view),
):
    return get_clearance_followup_logs_service(db, import_file_id=import_file_id)


@router.get("/{customs_clearance_id}/followup-logs", response_model=List[ClearanceFollowupLogResponse], summary="استرجاع متابعات التخليص الميداني لسجل التخليص")
def get_clearance_followup_logs_by_record(
    customs_clearance_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_view),
):
    return get_clearance_followup_logs_service(db, customs_clearance_id=customs_clearance_id)


# ==============================================================================
# Batch 4B: Declaration Lock, Exemption Resolution & Post-Lock Adjustments
# (flat EditLock-safe routes declared strictly BEFORE /{record_id})
# ==============================================================================

@router.get(
    "/adjustments/{customs_clearance_id}",
    response_model=List[CustomsDeclarationAdjustmentResponse],
    summary="List post-lock adjustments for a customs declaration",
)
def list_declaration_adjustments(
    customs_clearance_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_view),
):
    return adjustment_service.list_adjustments(db, customs_clearance_id)


@router.post(
    "/adjustments/{customs_clearance_id}",
    response_model=CustomsDeclarationAdjustmentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a post-lock adjustment entry (allowed on locked declarations)",
)
def create_declaration_adjustment(
    customs_clearance_id: int,
    payload: CustomsDeclarationAdjustmentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_update),
):
    return adjustment_service.create_adjustment(
        db, customs_clearance_id, payload, actor_user=current_user
    )


@router.post(
    "/adjustments/{adjustment_id}/approve-finance",
    response_model=CustomsDeclarationAdjustmentResponse,
    summary="Step-1 approval (FINANCE_MANAGER / ADMIN / OPERATIONS_MANAGER) of a post-lock declaration adjustment",
    dependencies=[Depends(require_record_edit_lock("customs_declaration_adjustments", id_param="adjustment_id"))],
)
def approve_declaration_adjustment_finance(
    adjustment_id: int,
    payload: Optional[CustomsDeclarationAdjustmentAction] = Body(None),
    version: Optional[int] = Query(None, ge=1, description="Expected record version for optimistic locking"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_finance_adjustment_approver),
):
    effective_version = payload.version if (payload is not None and payload.version is not None) else version
    return adjustment_service.approve_finance(db, adjustment_id, current_user, expected_version=effective_version)


@router.post(
    "/adjustments/{adjustment_id}/approve-gm",
    response_model=CustomsDeclarationAdjustmentResponse,
    summary="Step-2 final approval (GENERAL_MANAGER only) of a post-lock declaration adjustment",
    dependencies=[Depends(require_record_edit_lock("customs_declaration_adjustments", id_param="adjustment_id"))],
)
def approve_declaration_adjustment_gm(
    adjustment_id: int,
    payload: Optional[CustomsDeclarationAdjustmentAction] = Body(None),
    version: Optional[int] = Query(None, ge=1, description="Expected record version for optimistic locking"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_gm_adjustment_approver),
):
    effective_version = payload.version if (payload is not None and payload.version is not None) else version
    return adjustment_service.approve_gm(db, adjustment_id, current_user, expected_version=effective_version)


@router.post(
    "/adjustments/{adjustment_id}/reject",
    response_model=CustomsDeclarationAdjustmentResponse,
    summary="Reject a pending or finance-approved post-lock declaration adjustment",
    dependencies=[Depends(require_record_edit_lock("customs_declaration_adjustments", id_param="adjustment_id"))],
)
def reject_declaration_adjustment(
    adjustment_id: int,
    payload: CustomsDeclarationAdjustmentReject,
    version: Optional[int] = Query(None, ge=1, description="Expected record version for optimistic locking"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_any_adjustment_approver),
):
    effective_version = payload.version if payload.version is not None else version
    return adjustment_service.reject_adjustment(
        db, adjustment_id, current_user, payload.rejection_reason, expected_version=effective_version
    )


@router.post(
    "/lock-declaration/{customs_clearance_id}",
    response_model=CustomsClearanceResponse,
    summary="Explicitly lock a customs declaration against direct edits",
    dependencies=[Depends(require_record_edit_lock("customs_clearance_records", id_param="customs_clearance_id"))],
)
def lock_customs_declaration(
    customs_clearance_id: int,
    version: Optional[int] = Query(None, ge=1, description="Expected record version for optimistic locking"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_lock_declaration_actor),
):
    return lock_declaration_service(db, customs_clearance_id, user=current_user.username, expected_version=version)


@router.post(
    "/exemption-resolution/{customs_clearance_id}",
    response_model=CustomsClearanceResponse,
    summary="Record final Nafeza claim exemption resolution (APPLIED / NOT_APPLIED / PARTIAL)",
    dependencies=[Depends(require_record_edit_lock("customs_clearance_records", id_param="customs_clearance_id"))],
)
def record_exemption_resolution(
    customs_clearance_id: int,
    payload: ExemptionResolutionSubmit,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_update),
):
    return record_exemption_resolution_service(
        db, customs_clearance_id, payload, user=current_user.username
    )


@router.get("/{record_id}", response_model=CustomsClearanceResponse)
def get_customs_clearance(
    record_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_view),
):
    return get_customs_clearance_service(db, record_id)


@router.put(
    "/{record_id}",
    response_model=CustomsClearanceResponse,
    dependencies=[Depends(require_record_edit_lock("customs_clearance_records", id_param="record_id"))],
)
def update_customs_clearance(
    record_id: int,
    schema: CustomsClearanceUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_update),
):
    return update_customs_clearance_service(db, record_id, schema, user=current_user.username)


@router.post(
    "/{record_id}/pay-duty",
    response_model=CustomsClearanceResponse,
    dependencies=[Depends(require_record_edit_lock("customs_clearance_records", id_param="record_id"))],
)
def submit_duty_payment(
    record_id: int,
    payload: DutyPaymentSubmit,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_update),
):
    return submit_duty_payment_service(db, record_id, payload, user=current_user.username)


@router.post(
    "/{record_id}/reconcile-duty-components",
    response_model=DutyComponentsReconcileResponse,
    summary="تسوية وتفصيل مكونات الرسوم الجمركية السبعة بعد السداد/الإفراج دون تغيير الإجمالي المعتمد",
    dependencies=[Depends(require_record_edit_lock("customs_clearance_records", id_param="record_id"))],
)
def reconcile_duty_components(
    record_id: int,
    payload: DutyComponentsReconcileSubmit,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_reconcile),
):
    return reconcile_duty_components_service(db, record_id, payload, user=current_user.username)


@router.post(
    "/{record_id}/complete-release",
    response_model=CustomsClearanceResponse,
    dependencies=[Depends(require_record_edit_lock("customs_clearance_records", id_param="record_id"))],
)
def complete_customs_release(
    record_id: int,
    payload: CompleteReleaseSubmit,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_release),
):
    return complete_customs_release_service(db, record_id, payload, user=current_user.username)


@router.post(
    "/{record_id}/under-bond-release",
    response_model=CustomsClearanceResponse,
    summary="إصدار إفراج مشروط تحت التحفظ الجمركي والسحب على عهدة",
    dependencies=[Depends(require_record_edit_lock("customs_clearance_records", id_param="record_id"))],
)
def issue_under_bond_release(
    record_id: int,
    payload: UnderBondReleaseSubmit,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_update),
):
    return issue_under_bond_release_service(db, record_id, payload, user=current_user.username)


@router.post(
    "/{record_id}/lab-test-result",
    response_model=CustomsClearanceResponse,
    summary="تسجيل نتيجة الفحص المعملي وفك التحفظ الجمركي",
    dependencies=[Depends(require_record_edit_lock("customs_clearance_records", id_param="record_id"))],
)
def record_lab_test_result(
    record_id: int,
    payload: LabTestResultSubmit,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_update),
):
    return record_lab_result_and_lift_quarantine_service(
        db, record_id, payload, user=current_user.username,
        can_release=has_user_permission(db, current_user, "customs_clearance.release"),
    )


@router.delete(
    "/{record_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_record_edit_lock("customs_clearance_records", id_param="record_id"))],
)
def soft_delete_customs_clearance(
    record_id: int,
    version: Optional[int] = Query(None, ge=1, description="Expected record version for optimistic locking"),
    db: Session = Depends(get_db),
    current_user: User = Depends(can_update),
):
    soft_delete_customs_clearance_service(db, record_id, user=current_user.username, expected_version=version)
    return None


@router.patch(
    "/{record_id}/restore",
    response_model=CustomsClearanceResponse,
    dependencies=[Depends(require_record_edit_lock("customs_clearance_records", id_param="record_id"))],
)
def restore_customs_clearance(
    record_id: int,
    version: Optional[int] = Query(None, ge=1, description="Expected record version for optimistic locking"),
    db: Session = Depends(get_db),
    current_user: User = Depends(can_update),
):
    return restore_customs_clearance_service(db, record_id, user=current_user.username, expected_version=version)
