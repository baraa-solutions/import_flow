"""
Service Layer for Pre-Shipment Inspection Requests (Step 7 / BP-016).
Implements business rules, prefilling, formal letter generation, status transitions,
and two-way synchronization with document-review sessions.
"""
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from modules.external_service_providers.model import ExternalServiceProvider
from modules.import_files.model import ImportFile
from modules.import_requirements.model import ImportRequirementAssessment
from modules.purchase_orders.model import PurchaseOrder
from modules.suppliers.model import Supplier
from modules.common.record_version import bump_version_only, verify_and_bump_version_or_409
from modules.common.validators import not_found

from .model import InspectionRequest
from . import repository
from . import validators
from .schemas import (
    InspectionProviderOption,
    InspectionReadinessResponse,
    InspectionRequestCreate,
    InspectionRequestPrefillResponse,
    InspectionRequestResponse,
    InspectionRequestSendPayload,
    InspectionRequestStatusUpdate,
    InspectionRequestSummary,
    InspectionRequestUpdate,
)


def get_prefill_for_file_service(db: Session, import_file_id: int) -> InspectionRequestPrefillResponse:
    """
    Gathers pre-fill context from the Import File, Purchase Orders, Supplier, and
    Import Requirement Assessment so the user does not re-type data in Step 7.
    """
    imp_file = db.query(ImportFile).filter(
        ImportFile.import_file_id == import_file_id,
        ImportFile.is_active == True,
    ).first()
    if not imp_file:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"ملف الاستيراد رقم [{import_file_id}] غير موجود أو معطل.",
        )

    # 1. Assessment
    assessment = db.query(ImportRequirementAssessment).filter(
        ImportRequirementAssessment.import_file_id == import_file_id,
        ImportRequirementAssessment.is_active == True,
    ).order_by(ImportRequirementAssessment.assessment_id.desc()).first()

    insp_required = bool(assessment and assessment.inspection_required)
    insp_reason = assessment.inspection_notes if assessment else None

    # 2. Supplier
    supplier = None
    if imp_file.supplier_id:
        supplier = db.query(Supplier).filter(Supplier.supplier_id == imp_file.supplier_id).first()

    # 3. Purchase Orders
    pos = db.query(PurchaseOrder).filter(
        PurchaseOrder.import_file_id == import_file_id,
        PurchaseOrder.is_active == True,
    ).all()

    po_ids = [po.po_id for po in pos]
    product_names: List[str] = []
    hs_codes: List[str] = []

    for po in pos:
        for itm in po.line_items:
            desc = itm.description_ar or itm.description_en or ""
            if desc and desc not in product_names:
                product_names.append(desc)
            if itm.tariff and itm.tariff.hs_code and itm.tariff.hs_code not in hs_codes:
                hs_codes.append(itm.tariff.hs_code)

    product_summary = " + ".join(product_names[:5]) if product_names else (getattr(imp_file, "product_category", None) or "بضائع عامة")
    hs_code_str = ", ".join(hs_codes) if hs_codes else (assessment.hs_code if assessment else None)

    # 4. Standard Specification
    std_spec = "Egyptian Standard ES / Egyptian Conformity Standards (GOEIC)"
    if assessment and getattr(assessment, "standard_specification", None):
        std_spec = assessment.standard_specification
    elif assessment and getattr(assessment, "inspection_notes", None):
        std_spec = assessment.inspection_notes

    # 5. Accredited Inspection Agencies
    agencies_query = db.query(ExternalServiceProvider).filter(
        ExternalServiceProvider.is_active == True,
    ).all()

    inspection_agencies: List[InspectionProviderOption] = []
    for p in agencies_query:
        p_type = (p.partner_type or "").strip().lower()
        if "inspection" in p_type or p.inspection_accreditation_number:
            inspection_agencies.append(
                InspectionProviderOption(
                    provider_id=p.provider_id,
                    partner_name=p.partner_name,
                    partner_code=p.partner_code,
                    inspection_accreditation_number=p.inspection_accreditation_number,
                    inspection_scope=p.inspection_scope,
                    contact_person=p.contact_person,
                    email=p.email,
                    phone=p.phone or p.mobile,
                )
            )

    return InspectionRequestPrefillResponse(
        import_file_id=imp_file.import_file_id,
        import_file_code=imp_file.import_file_code,
        assessment_id=assessment.assessment_id if assessment else None,
        inspection_required=insp_required,
        inspection_mandate_reason=insp_reason,
        supplier_id=supplier.supplier_id if supplier else imp_file.supplier_id,
        supplier_name=supplier.company_name if supplier else imp_file.supplier_name,
        factory_country=supplier.foreign_exporter_country if supplier else imp_file.origin_country,
        hs_code=hs_code_str,
        product_summary=product_summary,
        standard_specification=std_spec,
        inspection_location=supplier.address if supplier else None,
        po_ids=po_ids,
        available_inspection_agencies=inspection_agencies,
    )


def create_inspection_request_service(
    db: Session, schema: InspectionRequestCreate, user: str = "System"
) -> InspectionRequest:
    # 1. Fetch file
    imp_file = db.query(ImportFile).filter(
        ImportFile.import_file_id == schema.import_file_id,
        ImportFile.is_active == True,
    ).first()
    if not imp_file:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"ملف الاستيراد رقم [{schema.import_file_id}] غير موجود أو معطل.",
        )

    # 2. Validate mandate & provider
    assessment = validators.validate_requirement_assessment_mandate(
        db, schema.import_file_id, schema.assessment_id, schema.is_overridden, schema.override_reason
    )
    provider = validators.validate_inspection_body(db, schema.inspection_body_id)

    # 3. Build data dict
    data = schema.model_dump()
    data["import_file_code"] = imp_file.import_file_code
    data["assessment_id"] = assessment.assessment_id if assessment else schema.assessment_id
    data["inspection_body_name"] = provider.partner_name
    data["inspection_body_code"] = provider.partner_code
    data["inspection_scope"] = provider.inspection_scope
    data["accreditation_number"] = provider.inspection_accreditation_number
    data["status"] = validators.STATUS_DRAFT
    data["request_date"] = date.today()

    if not data.get("supplier_id") and imp_file.supplier_id:
        data["supplier_id"] = imp_file.supplier_id
    if not data.get("supplier_name") and imp_file.supplier_name:
        data["supplier_name"] = imp_file.supplier_name

    new_req = repository.create_inspection_request(db, data, user=user)

    # Sync status to assessment: 'Pending'
    if assessment and assessment.inspection_status in ("Not Required", "Draft"):
        bump_version_only(assessment, db=db)
        assessment.inspection_status = "Pending"
        assessment.inspection_body = provider.partner_name
        assessment.updated_by = user
        assessment.updated_at = datetime.now(timezone.utc)
        db.commit()

    return new_req


def update_inspection_request_service(
    db: Session, request_id: int, schema: InspectionRequestUpdate, user: str = "System"
) -> InspectionRequest:
    req = repository.get_inspection_request_by_id(db, request_id, active_only=True)
    if not req:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"طلب الفحص رقم [{request_id}] غير موجود.",
        )

    if req.status in (validators.STATUS_CERTIFICATE_ISSUED, validators.STATUS_CANCELLED):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"لا يمكن تعديل بيانات طلب الفحص وهو في حالة [{req.status}].",
        )

    update_dict = schema.model_dump(exclude_unset=True)
    expected_version = update_dict.pop("version", None)

    # D04: validate all fields BEFORE closing alerts or mutating DB state
    should_close_daily_alerts = False
    agreed_date_changed = False
    old_agreed_date = req.agreed_inspection_date
    old_reschedule_count = int(req.reschedule_count or 0)

    if "actual_inspection_date" in update_dict and update_dict["actual_inspection_date"] is not None:
        from .d04_service import validate_actual_inspection_date_not_future
        validate_actual_inspection_date_not_future(update_dict["actual_inspection_date"])
        should_close_daily_alerts = True

    if "agreed_inspection_date" in update_dict and update_dict["agreed_inspection_date"] != req.agreed_inspection_date:
        reason = (update_dict.get("reschedule_reason") or "").strip()
        if not reason:
            from modules.common.errors import CodedHTTPException
            raise CodedHTTPException(
                422,
                "PSI_RESCHEDULE_REASON_REQUIRED",
                "يجب إدخال سبب إعادة الجدولة عند تحديد أو تعديل موعد الفحص المتفق عليه.",
            )
        update_dict["reschedule_reason"] = reason
        update_dict["reschedule_count"] = old_reschedule_count + 1
        agreed_date_changed = True

    if "inspection_body_id" in update_dict and update_dict["inspection_body_id"] != req.inspection_body_id:
        if update_dict["inspection_body_id"] is None:
            update_dict["inspection_body_name"] = None
            update_dict["inspection_body_code"] = None
            update_dict["inspection_scope"] = None
            update_dict["accreditation_number"] = None
        else:
            provider = validators.validate_inspection_body(db, update_dict["inspection_body_id"])
            update_dict["inspection_body_name"] = provider.partner_name
            update_dict["inspection_body_code"] = provider.partner_code
            update_dict["inspection_scope"] = provider.inspection_scope
            update_dict["accreditation_number"] = provider.inspection_accreditation_number

    verify_and_bump_version_or_409(req, expected_version=expected_version, db=db)
    if should_close_daily_alerts:
        from .d04_service import close_psi_alerts, PSI_DAILY_CATEGORY
        close_psi_alerts(db, request_id, (PSI_DAILY_CATEGORY,))

    updated = repository.update_inspection_request(db, request_id, update_dict, user=user)

    if agreed_date_changed and updated is not None:
        from modules.audit_logs.service import AuditLogService
        AuditLogService(db).log_activity(
            entity_type="InspectionRequest",
            entity_id=updated.request_id,
            entity_code=updated.request_code,
            action="RESCHEDULE_AGREED_DATE",
            performed_by=user,
            old_data={
                "agreed_inspection_date": old_agreed_date.isoformat() if old_agreed_date else None,
                "reschedule_count": old_reschedule_count,
            },
            new_data={
                "agreed_inspection_date": updated.agreed_inspection_date.isoformat() if updated.agreed_inspection_date else None,
                "reschedule_reason": updated.reschedule_reason,
                "reschedule_count": int(updated.reschedule_count or 0),
            },
        )
    return updated


def update_status_service(
    db: Session, request_id: int, payload: InspectionRequestStatusUpdate, user: str = "System"
) -> InspectionRequest:
    req = repository.get_inspection_request_by_id(db, request_id, active_only=True)
    if not req:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"طلب الفحص رقم [{request_id}] غير موجود.",
        )

    validators.validate_status_transition(
        req.status,
        payload.status,
        payload,
        current_actual_date=req.actual_inspection_date,
    )
    verify_and_bump_version_or_409(req, expected_version=payload.version, db=db)

    update_data: Dict[str, Any] = {"status": payload.status}

    if payload.status == validators.STATUS_SUBMITTED and not req.sent_date:
        update_data["sent_date"] = datetime.now(timezone.utc)
    elif payload.status == validators.STATUS_ACCEPTED:
        update_data["acceptance_date"] = datetime.now(timezone.utc)
    elif payload.status == validators.STATUS_SCHEDULED:
        update_data["scheduled_inspection_date"] = payload.scheduled_inspection_date
    elif payload.status == validators.STATUS_COMPLETED:
        update_data["actual_inspection_date"] = payload.actual_inspection_date
    elif payload.status == validators.STATUS_CERTIFICATE_ISSUED:
        update_data["certificate_number"] = payload.certificate_number
        update_data["certificate_issue_date"] = payload.certificate_issue_date
        update_data["certificate_expiry_date"] = payload.certificate_expiry_date
        if not req.actual_inspection_date and payload.certificate_issue_date:
            update_data["actual_inspection_date"] = payload.certificate_issue_date

    if payload.notes and payload.notes.strip():
        existing_notes = req.notes or ""
        update_data["notes"] = f"{existing_notes}\n[{payload.status} - {datetime.now(timezone.utc).strftime('%Y-%m-%d')}]: {payload.notes.strip()}".strip()

    updated = repository.update_inspection_request(db, request_id, update_data, user=user)

    if "actual_inspection_date" in update_data and update_data["actual_inspection_date"] is not None:
        from .d04_service import close_psi_alerts, PSI_DAILY_CATEGORY
        close_psi_alerts(db, request_id, (PSI_DAILY_CATEGORY,))
        db.commit()

    # Reflect in requirement assessment
    if req.assessment_id:
        assessment = db.query(ImportRequirementAssessment).filter(
            ImportRequirementAssessment.assessment_id == req.assessment_id,
            ImportRequirementAssessment.is_active == True,
        ).first()
        if assessment:
            bump_version_only(assessment, db=db)
            if payload.status in (validators.STATUS_SUBMITTED, validators.STATUS_ACCEPTED):
                assessment.inspection_status = "Pending"
            elif payload.status == validators.STATUS_SCHEDULED:
                assessment.inspection_status = "Scheduled"
            elif payload.status == validators.STATUS_CERTIFICATE_ISSUED:
                assessment.inspection_status = "Completed"
                assessment.inspection_report_no = payload.certificate_number
            assessment.updated_by = user
            assessment.updated_at = datetime.now(timezone.utc)
            db.commit()

    return updated


def mark_as_sent_service(
    db: Session, request_id: int, payload: InspectionRequestSendPayload, user: str = "System"
) -> InspectionRequest:
    req = repository.get_inspection_request_by_id(db, request_id, active_only=True)
    if not req:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"طلب الفحص رقم [{request_id}] غير موجود.",
        )

    if req.status != validators.STATUS_DRAFT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"طلب الفحص حالته الحالية [{req.status}]، ولا يمكن تعليمه كمرسل إلا إذا كان في حالة مسودة (Draft).",
        )

    verify_and_bump_version_or_409(req, expected_version=payload.version, db=db)
    update_data = {
        "status": validators.STATUS_SUBMITTED,
        "sent_date": payload.sent_date or datetime.now(timezone.utc),
        "sending_method": payload.sending_method,
        "sent_by": user,
        "sent_notes": payload.sent_notes,
    }
    updated = repository.update_inspection_request(db, request_id, update_data, user=user)

    # Sync to assessment
    if req.assessment_id:
        assessment = db.query(ImportRequirementAssessment).filter(
            ImportRequirementAssessment.assessment_id == req.assessment_id,
            ImportRequirementAssessment.is_active == True,
        ).first()
        if assessment:
            bump_version_only(assessment, db=db)
            assessment.inspection_status = "Pending"
            assessment.updated_by = user
            assessment.updated_at = datetime.now(timezone.utc)
            db.commit()

    return updated


def generate_request_letter_service(db: Session, request_id: int, user: str = "System") -> Dict[str, Any]:
    """
    Generates the official formal letter addressed to the inspection company
    utilizing the formal_letters engine with template_type='inspection_request'.
    """
    req = repository.get_inspection_request_by_id(db, request_id, active_only=True)
    if not req:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"طلب الفحص رقم [{request_id}] غير موجود.",
        )

    from modules.formal_letters.service import generate_formal_letter_service
    from modules.formal_letters.schemas import FormalLetterGenerateRequest

    letter_req = FormalLetterGenerateRequest(
        import_file_id=req.import_file_id,
        template_type="inspection_request",
        recipient_name=req.inspection_body_name,
        custom_notes=(
            f"طلب رقم: {req.request_code}\n"
            f"نوع الشهادة: {req.requested_certificate_type}\n"
            f"المواصفة: {req.standard_specification or 'Egyptian Standard ES'}\n"
            f"موقع الفحص: {req.inspection_location or 'Factory warehouse'}\n"
            f"تاريخ الفحص المطلوب: {req.requested_inspection_date or 'Immediate'}\n"
            f"مسؤول الاتصال: {req.contact_person_name or ''} {req.contact_person_phone or ''}\n"
            f"{req.notes or ''}"
        ),
    )

    letter_resp = generate_formal_letter_service(db, letter_req, user=user)
    return {
        "letter_id": letter_resp.letter_id,
        "letter_code": letter_resp.letter_code,
        "letter_title_ar": letter_resp.letter_title_ar,
        "letter_body": letter_resp.letter_body,
        "request_code": req.request_code,
        "generated_at": letter_resp.generated_at,
    }


def get_inspection_readiness_service(db: Session, import_file_id: int) -> InspectionReadinessResponse:
    """
    Evaluates inspection readiness for the Study Stage and Shipment release gates.
    Surfaces missing requests as blockers, expired certificates as warnings/blockers.
    """
    imp_file = db.query(ImportFile).filter(
        ImportFile.import_file_id == import_file_id,
        ImportFile.is_active == True,
    ).first()
    if not imp_file:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"ملف الاستيراد رقم [{import_file_id}] غير موجود.",
        )

    assessment = db.query(ImportRequirementAssessment).filter(
        ImportRequirementAssessment.import_file_id == import_file_id,
        ImportRequirementAssessment.is_active == True,
    ).order_by(ImportRequirementAssessment.assessment_id.desc()).first()

    insp_required = bool(assessment and assessment.inspection_required)
    requests = repository.get_inspection_requests_by_file_id(db, import_file_id, active_only=True)
    latest_req = requests[0] if requests else None

    blocking_reasons: List[str] = []
    warnings: List[str] = []
    readiness = "READY"

    if not insp_required and not latest_req:
        return InspectionReadinessResponse(
            import_file_id=import_file_id,
            import_file_code=imp_file.import_file_code,
            inspection_required=False,
            readiness_status="NOT_REQUIRED",
            request_exists=False,
            blocking_reasons=[],
            warnings=[],
        )

    if insp_required and not latest_req:
        blocking_reasons.append("مطلوب فحص مسبق للشحنة (COC / PSI) ولم يتم إنشاء طلب فحص رسمي حتى الآن.")
        readiness = "BLOCKED"
    elif latest_req:
        if latest_req.status == validators.STATUS_DRAFT:
            warnings.append(f"طلب الفحص [{latest_req.request_code}] لا يزال في حالة مسودة ولم يتم إرساله للجهة المعتمدة.")
            if insp_required:
                readiness = "WARNING"
        elif latest_req.status in (validators.STATUS_SUBMITTED, validators.STATUS_ACCEPTED, validators.STATUS_SCHEDULED):
            warnings.append(f"طلب الفحص [{latest_req.request_code}] قيد المتابعة مع شركة الفحص (الحالة: {latest_req.status}).")
            if insp_required:
                readiness = "WARNING"
        elif latest_req.status == validators.STATUS_REJECTED:
            blocking_reasons.append(f"تم رفض طلب الفحص [{latest_req.request_code}] من قبل جهة التفتيش.")
            readiness = "BLOCKED"
        elif latest_req.status == validators.STATUS_CERTIFICATE_ISSUED:
            # Check expiration
            today = date.today()
            if latest_req.certificate_expiry_date:
                days_left = (latest_req.certificate_expiry_date - today).days
                if days_left < 0:
                    blocking_reasons.append(
                        f"شهادة الفحص الصادرة رقم [{latest_req.certificate_number}] منتهية الصلاحية منذ {abs(days_left)} يوماً."
                    )
                    readiness = "BLOCKED"
                elif days_left < 14:
                    warnings.append(
                        f"شهادة الفحص رقم [{latest_req.certificate_number}] ستنتهي صلاحيتها خلال {days_left} يوماً."
                    )

    days_to_exp = None
    is_exp = False
    if latest_req and latest_req.certificate_expiry_date:
        days_to_exp = (latest_req.certificate_expiry_date - date.today()).days
        is_exp = days_to_exp < 0

    return InspectionReadinessResponse(
        import_file_id=import_file_id,
        import_file_code=imp_file.import_file_code,
        inspection_required=insp_required,
        readiness_status=readiness,
        request_exists=bool(latest_req),
        request_code=latest_req.request_code if latest_req else None,
        request_status=latest_req.status if latest_req else None,
        inspection_body_name=latest_req.inspection_body_name if latest_req else None,
        certificate_number=latest_req.certificate_number if latest_req else None,
        certificate_expiry_date=latest_req.certificate_expiry_date if latest_req else None,
        is_certificate_expired=is_exp,
        days_to_expiry=days_to_exp,
        blocking_reasons=blocking_reasons,
        warnings=warnings,
    )


def sync_certificate_from_review_session_service(
    db: Session,
    request_id: int,
    certificate_number: str,
    issue_date: date,
    expiry_date: Optional[date] = None,
    user: str = "System",
) -> Optional[InspectionRequest]:
    """
    Two-way synchronization called when a document-review session (Step 22) certifies/approves
    an inspection certificate. Updates certificate details and advances request to 'Certificate Issued'.
    """
    req = repository.get_inspection_request_by_id(db, request_id, active_only=True)
    if not req:
        return None

    update_dict: Dict[str, Any] = {
        "certificate_number": certificate_number,
        "certificate_issue_date": issue_date,
        "certificate_expiry_date": expiry_date,
    }
    if not req.actual_inspection_date:
        update_dict["actual_inspection_date"] = issue_date

    # Advance status if not already issued or cancelled
    if req.status not in (validators.STATUS_CERTIFICATE_ISSUED, validators.STATUS_CANCELLED):
        update_dict["status"] = validators.STATUS_CERTIFICATE_ISSUED

    bump_version_only(req, db=db)
    updated = repository.update_inspection_request(db, request_id, update_dict, user=user)

    # Sync to assessment
    if req.assessment_id:
        assessment = db.query(ImportRequirementAssessment).filter(
            ImportRequirementAssessment.assessment_id == req.assessment_id,
            ImportRequirementAssessment.is_active == True,
        ).first()
        if assessment:
            bump_version_only(assessment, db=db)
            assessment.inspection_status = "Completed"
            assessment.inspection_report_no = certificate_number
            assessment.updated_by = user
            assessment.updated_at = datetime.now(timezone.utc)
            db.commit()

    return updated
