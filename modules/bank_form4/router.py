from typing import List, Optional
from datetime import date
from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from modules.auth.permissions import require_permission
from modules.record_locks.service import require_record_edit_lock
from modules.common.upload_guard import DEFAULT_MAX_UPLOAD_BYTES, read_upload_bytes_sync
from modules.users.model import User
from sqlalchemy.orm import Session

from database.database import get_db
from modules.bank_form4 import attestation_service, exemption_service, sla_service
from modules.bank_form4.schemas import (
    BankForm4Create,
    BankForm4Update,
    BankForm4Response,
    BankForm4ListResponse,
    BankPackageChecklistResponse,
    BankPackageOverrideRequest,
    CairoBankHolidayCreate,
    CairoBankHolidayListResponse,
    CairoBankHolidayResponse,
    CairoBankHolidayUpdate,
    DelayCostCalculation,
    Form4AdvanceRequest,
    Form4ClassificationRequest,
    Form4ClassificationStatusResponse,
    Form4ExemptionApproveRequest,
    Form4ExemptionRejectRequest,
    Form4ExemptionResponse,
    Form4ExemptionRevokeRequest,
    Form4ExemptionRuleCreate,
    Form4ExemptionRuleListResponse,
    Form4ExemptionRuleResponse,
    Form4ExemptionRuleUpdate,
    Form4FocCheckResponse,
    Form4PreSendAttestationRequest,
    Form4PreSendAttestationResponse,
    Form4PreSendAttestationStatusResponse,
    Form4PreSendMatchResponse,
    Form4SlaAlertSweepResponse,
    Form4SlaPauseCreate,
    Form4SlaPauseListResponse,
    Form4SlaPauseResponse,
    Form4SlaPauseResume,
    Form4SlaStatusResponse,
    Form4ValueMatchSummary,
    NafezaTransmissionUpdate,
)
from modules.bank_form4.service import BankForm4Service

router = APIRouter(
    prefix="/api/v1/bank-form4",
    tags=["Bank Form 4 Tracking"],
)

can_view = require_permission("bank_form4.view")
can_manage = require_permission("bank_form4.manage")


@router.post(
    "",
    response_model=BankForm4Response,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new Bank Form 4 record",
)
def create_bank_form4(
    payload: BankForm4Create,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_manage),
):
    service = BankForm4Service(db)
    record = service.create_record(payload, current_user=current_user.username, actor=current_user)
    return service.to_response(record)


@router.get(
    "",
    response_model=BankForm4ListResponse,
    summary="List Bank Form 4 records with filtering and pagination",
)
def list_bank_form4_records(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    import_file_id: Optional[int] = Query(None),
    nafeza_status: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(can_view),
):
    service = BankForm4Service(db)
    items, total = service.list_records(
        skip=skip,
        limit=limit,
        import_file_id=import_file_id,
        nafeza_status=nafeza_status,
        search=search,
    )
    return BankForm4ListResponse(
        total=total,
        items=[service.to_response(item) for item in items],
    )


@router.get(
    "/bank-package/{import_file_id}",
    response_model=BankPackageChecklistResponse,
    summary="Evaluate Bank Package Checklist on current document versions (W2.3 + W1.1)",
)
def get_bank_package_checklist(
    import_file_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_view),
):
    return BankForm4Service(db).get_bank_package_checklist(import_file_id)


@router.post(
    "/bank-package/{import_file_id}/override",
    response_model=BankPackageChecklistResponse,
    summary="Approve manager exception in AuditLog for incomplete bank package",
    dependencies=[Depends(require_record_edit_lock("import_files", id_param="import_file_id"))],
)
def override_bank_package(
    import_file_id: int,
    payload: BankPackageOverrideRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_manage),
):
    return BankForm4Service(db).override_bank_package_checklist(
        import_file_id,
        reason=payload.reason,
        current_user=current_user.username,
        actor=current_user,
        notes=payload.notes,
    )


@router.get(
    "/value-match/{import_file_id}",
    response_model=Form4ValueMatchSummary,
    summary="Verify invoice_value == transfer_value and get carried final-invoice variance for Form 4",
)
def get_bank_form4_value_match(
    import_file_id: int,
    fx_amount: Optional[float] = Query(None, gt=0.0),
    currency: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(can_view),
):
    service = BankForm4Service(db)
    return service.get_file_value_match(import_file_id, form4_amount=fx_amount, form4_currency=currency)


@router.get(
    "/by-file/{import_file_id}",
    response_model=List[BankForm4Response],
    summary="Get Bank Form 4 records by Import File ID",
)
def get_bank_form4_by_file(
    import_file_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_view),
):
    service = BankForm4Service(db)
    items = service.get_records_by_file(import_file_id)
    return [service.to_response(item) for item in items]


@router.get(
    "/by-number/{form4_number}",
    response_model=BankForm4Response,
    summary="Get Bank Form 4 record by official Form 4 number",
)
def get_bank_form4_by_number(
    form4_number: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_view),
):
    service = BankForm4Service(db)
    record = service.get_record_by_form4_number(form4_number)
    return service.to_response(record)


# ── Batch 3 Stage 1 (PR-3A / D16): Form 4 Classification, Exemptions & FOC Warning ──

@router.get(
    "/exemption-rules",
    response_model=Form4ExemptionRuleListResponse,
    summary="List configurable Form 4 exemption rules",
)
def list_form4_exemption_rules(
    include_inactive: bool = Query(False),
    db: Session = Depends(get_db),
    current_user: User = Depends(can_view),
):
    return exemption_service.list_exemption_rules_service(db, include_inactive=include_inactive)


@router.post(
    "/exemption-rules",
    response_model=Form4ExemptionRuleResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a Form 4 exemption rule (manager override authority required)",
)
def create_form4_exemption_rule(
    payload: Form4ExemptionRuleCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_manage),
):
    return exemption_service.create_exemption_rule_service(
        db, payload, actor=current_user, current_user=current_user.username
    )


@router.put(
    "/exemption-rules/{rule_id}",
    response_model=Form4ExemptionRuleResponse,
    summary="Update a Form 4 exemption rule with CAS (manager override authority required)",
)
def update_form4_exemption_rule(
    rule_id: int,
    payload: Form4ExemptionRuleUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_manage),
):
    return exemption_service.update_exemption_rule_service(
        db, rule_id, payload, actor=current_user, current_user=current_user.username
    )


@router.get(
    "/classification/{import_file_id}",
    response_model=Form4ClassificationStatusResponse,
    summary="Get Form 4 classification status and exemption records for an import file",
)
def get_form4_classification(
    import_file_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_view),
):
    return exemption_service.get_classification_status_service(db, import_file_id)


@router.post(
    "/classification/{import_file_id}",
    response_model=Form4ClassificationStatusResponse,
    summary="Classify an import file as SUBJECT, or create a PENDING EXEMPT/EXCEPTED request",
)
def classify_form4_import_file(
    import_file_id: int,
    payload: Form4ClassificationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_manage),
):
    return exemption_service.classify_import_file_service(
        db, import_file_id, payload, actor=current_user, current_user=current_user.username
    )


@router.post(
    "/exemptions/{exemption_id}/attachment",
    response_model=Form4ExemptionResponse,
    summary="Upload supporting document for a PENDING Form 4 exemption request",
    dependencies=[Depends(require_record_edit_lock("import_file_form4_exemptions", id_param="exemption_id"))],
)
def upload_form4_exemption_attachment(
    exemption_id: int,
    file: UploadFile = File(...),
    expected_version: Optional[int] = Query(None, ge=1),
    db: Session = Depends(get_db),
    current_user: User = Depends(can_manage),
):
    content = read_upload_bytes_sync(
        file,
        exemption_service.FORM4_EXEMPTION_EXTENSIONS,
        max_bytes=DEFAULT_MAX_UPLOAD_BYTES,
        file_type_code="FORM4_D16_ATTACHMENT_INVALID_TYPE",
        too_large_code="FORM4_D16_ATTACHMENT_TOO_LARGE",
    )
    return exemption_service.upload_exemption_attachment_service(
        db,
        exemption_id,
        filename=file.filename,
        content=content,
        actor=current_user,
        current_user=current_user.username,
        expected_version=expected_version,
    )


@router.post(
    "/exemptions/{exemption_id}/approve",
    response_model=Form4ExemptionResponse,
    summary="Approve a PENDING Form 4 exemption (manager authority + strict SoD required)",
    dependencies=[Depends(require_record_edit_lock("import_file_form4_exemptions", id_param="exemption_id"))],
)
def approve_form4_exemption(
    exemption_id: int,
    payload: Optional[Form4ExemptionApproveRequest] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_manage),
):
    return exemption_service.approve_exemption_service(
        db, exemption_id, payload, actor=current_user, current_user=current_user.username
    )


@router.post(
    "/exemptions/{exemption_id}/reject",
    response_model=Form4ExemptionResponse,
    summary="Reject a PENDING Form 4 exemption (manager authority required)",
    dependencies=[Depends(require_record_edit_lock("import_file_form4_exemptions", id_param="exemption_id"))],
)
def reject_form4_exemption(
    exemption_id: int,
    payload: Form4ExemptionRejectRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_manage),
):
    return exemption_service.reject_exemption_service(
        db, exemption_id, payload, actor=current_user, current_user=current_user.username
    )


@router.post(
    "/exemptions/{exemption_id}/revoke",
    response_model=Form4ExemptionResponse,
    summary="Revoke an APPROVED Form 4 exemption (manager authority required)",
    dependencies=[Depends(require_record_edit_lock("import_file_form4_exemptions", id_param="exemption_id"))],
)
def revoke_form4_exemption(
    exemption_id: int,
    payload: Form4ExemptionRevokeRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_manage),
):
    return exemption_service.revoke_exemption_service(
        db, exemption_id, payload, actor=current_user, current_user=current_user.username
    )


@router.get(
    "/foc-check/{import_file_id}",
    response_model=Form4FocCheckResponse,
    summary="Run read-only, non-blocking Free-of-Charge warning check for an import file",
)
def get_form4_foc_check(
    import_file_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_view),
):
    return exemption_service.check_foc_warning(db, import_file_id, persist_notification=False)


# ── Batch 3 Stage 2 (PR-3B / D17): Bank Holidays, SLA, Pauses & Pre-Send Attestation ──

@router.get(
    "/bank-holidays",
    response_model=CairoBankHolidayListResponse,
    summary="List Cairo bank holidays",
)
def list_cairo_bank_holidays(
    include_inactive: bool = Query(False),
    db: Session = Depends(get_db),
    current_user: User = Depends(can_view),
):
    return sla_service.list_bank_holidays_service(db, include_inactive=include_inactive)


@router.post(
    "/bank-holidays",
    response_model=CairoBankHolidayResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a Cairo bank holiday (manager override authority required)",
)
def create_cairo_bank_holiday(
    payload: CairoBankHolidayCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_manage),
):
    return sla_service.create_bank_holiday_service(
        db, payload, actor=current_user, current_user=current_user.username
    )


@router.put(
    "/bank-holidays/{holiday_id}",
    response_model=CairoBankHolidayResponse,
    summary="Update a Cairo bank holiday (manager override authority required)",
)
def update_cairo_bank_holiday(
    holiday_id: int,
    payload: CairoBankHolidayUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_manage),
):
    return sla_service.update_bank_holiday_service(
        db, holiday_id, payload, actor=current_user, current_user=current_user.username
    )


@router.delete(
    "/bank-holidays/{holiday_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Soft-delete a Cairo bank holiday (manager override authority required)",
)
def delete_cairo_bank_holiday(
    holiday_id: int,
    version: Optional[int] = Query(None, ge=1, description="Expected record version for optimistic locking"),
    db: Session = Depends(get_db),
    current_user: User = Depends(can_manage),
):
    sla_service.delete_bank_holiday_service(
        db, holiday_id, actor=current_user, current_user=current_user.username, expected_version=version
    )
    return None


@router.post(
    "/sla/check-alerts",
    response_model=Form4SlaAlertSweepResponse,
    summary="Run idempotent Form 4 bank SLA breach alert sweep",
)
def run_form4_sla_alert_sweep(
    as_of_date: Optional[date] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(can_manage),
):
    return sla_service.check_form4_sla_alerts_service(db, as_of_date=as_of_date)


@router.post(
    "/sla/pauses/{pause_id}/resume",
    response_model=Form4SlaPauseResponse,
    summary="Resume an open Form 4 bank SLA deficiency pause",
)
def resume_form4_sla_pause(
    pause_id: int,
    payload: Optional[Form4SlaPauseResume] = None,
    version: Optional[int] = Query(None, ge=1, description="Expected record version for optimistic locking"),
    db: Session = Depends(get_db),
    current_user: User = Depends(can_manage),
):
    return sla_service.resume_form4_sla_pause_service(
        db, pause_id, payload, current_user=current_user.username, expected_version=version
    )


@router.get(
    "/sla/{import_file_id}",
    response_model=Form4SlaStatusResponse,
    summary="Get read-only Form 4 bank SLA status in Cairo business days",
)
def get_form4_sla_status(
    import_file_id: int,
    as_of_date: Optional[date] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(can_view),
):
    return sla_service.get_form4_sla_status_service(db, import_file_id, as_of_date=as_of_date)


@router.get(
    "/sla/{import_file_id}/pauses",
    response_model=Form4SlaPauseListResponse,
    summary="List deficiency pauses for an import file's Form 4 bank SLA",
)
def list_form4_sla_pauses(
    import_file_id: int,
    include_inactive: bool = Query(False),
    db: Session = Depends(get_db),
    current_user: User = Depends(can_view),
):
    return sla_service.list_form4_sla_pauses_service(
        db, import_file_id, include_inactive=include_inactive
    )


@router.post(
    "/sla/{import_file_id}/pause",
    response_model=Form4SlaPauseResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Pause Form 4 bank SLA clock during deficiency completion",
)
def pause_form4_sla(
    import_file_id: int,
    payload: Form4SlaPauseCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_manage),
):
    return sla_service.pause_form4_sla_service(
        db, import_file_id, payload, current_user=current_user.username
    )


@router.get(
    "/pre-send-match/{import_file_id}",
    response_model=Form4PreSendMatchResponse,
    summary="Evaluate read-only 3-way match (Nafeza + bank attachments + SWIFT) before send",
)
def get_form4_pre_send_match(
    import_file_id: int,
    form4_id: Optional[int] = Query(None, gt=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(can_view),
):
    return attestation_service.evaluate_pre_send_match(db, import_file_id, form4_id=form4_id)


@router.get(
    "/pre-send-attestation/{import_file_id}",
    response_model=Form4PreSendAttestationStatusResponse,
    summary="Get read-only latest pre-send operator attestation with live fingerprint check",
)
def get_form4_pre_send_attestation(
    import_file_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_view),
):
    return attestation_service.get_pre_send_attestation_service(db, import_file_id)


@router.post(
    "/pre-send-attestation/{import_file_id}",
    response_model=Form4PreSendAttestationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Record operator pre-send attestation over the current 3-way package fingerprint",
)
def record_form4_pre_send_attestation(
    import_file_id: int,
    payload: Form4PreSendAttestationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_manage),
):
    return attestation_service.record_pre_send_attestation_service(
        db, import_file_id, payload, operator_username=current_user.username
    )


@router.get(
    "/{form4_id}",
    response_model=BankForm4Response,
    summary="Get single Bank Form 4 record details",
)
def get_bank_form4(
    form4_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_view),
):
    service = BankForm4Service(db)
    record = service.get_record(form4_id)
    return service.to_response(record)


@router.put(
    "/{form4_id}",
    response_model=BankForm4Response,
    summary="Update Bank Form 4 record details",
    dependencies=[Depends(require_record_edit_lock("bank_form4_records", id_param="form4_id"))],
)
def update_bank_form4(
    form4_id: int,
    payload: BankForm4Update,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_manage),
):
    service = BankForm4Service(db)
    record = service.update_record(form4_id, payload, current_user=current_user.username, actor=current_user)
    return service.to_response(record)


@router.post(
    "/{form4_id}/calculate-delay-cost",
    response_model=BankForm4Response,
    summary="Calculate and update financing delay costs",
    dependencies=[Depends(require_record_edit_lock("bank_form4_records", id_param="form4_id"))],
)
def calculate_delay_cost(
    form4_id: int,
    payload: DelayCostCalculation,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_manage),
):
    service = BankForm4Service(db)
    record = service.calculate_delay_costs(form4_id, payload, current_user=current_user.username)
    return service.to_response(record)


@router.post(
    "/{form4_id}/nafeza-transmission",
    response_model=BankForm4Response,
    summary="Update Nafeza transmission state (AWAITING_BANK, TRANSMITTED, VALUE_MISMATCH, ACCEPTED)",
    dependencies=[Depends(require_record_edit_lock("bank_form4_records", id_param="form4_id"))],
)
def update_nafeza_transmission(
    form4_id: int,
    payload: NafezaTransmissionUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_manage),
):
    service = BankForm4Service(db)
    record = service.update_nafeza_transmission(
        form4_id,
        payload,
        current_user=current_user.username,
        actor=current_user,
    )
    return service.to_response(record)


@router.post(
    "/{form4_id}/advance",
    response_model=BankForm4Response,
    summary="Strictly advance Bank Form 4 after Bank Package Checklist gate (or manager AuditLog exception)",
    dependencies=[Depends(require_record_edit_lock("bank_form4_records", id_param="form4_id"))],
)
def advance_bank_form4(
    form4_id: int,
    payload: Form4AdvanceRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_manage),
):
    service = BankForm4Service(db)
    record = service.advance_form4(
        form4_id,
        payload,
        current_user=current_user.username,
        actor=current_user,
    )
    return service.to_response(record)


@router.delete(
    "/{form4_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Soft delete Bank Form 4 record",
    dependencies=[Depends(require_record_edit_lock("bank_form4_records", id_param="form4_id"))],
)
def delete_bank_form4(
    form4_id: int,
    version: Optional[int] = Query(None, ge=1, description="Expected record version for optimistic locking"),
    db: Session = Depends(get_db),
    current_user: User = Depends(can_manage),
):
    service = BankForm4Service(db)
    service.delete_record(form4_id, current_user=current_user.username, expected_version=version)
    return None
