"""
Business Validators for Pre-Shipment Inspection Requests (Step 7 / BP-016).
"""
from datetime import date, datetime
from typing import Optional
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from modules.external_service_providers.model import ExternalServiceProvider
from modules.import_requirements.model import ImportRequirementAssessment
from .schemas import InspectionRequestCreate, InspectionRequestStatusUpdate

STATUS_DRAFT = "Draft"
STATUS_SUBMITTED = "Submitted"
STATUS_ACCEPTED = "Accepted"
STATUS_SCHEDULED = "Inspection Scheduled"
STATUS_COMPLETED = "Inspection Completed"
STATUS_CERTIFICATE_ISSUED = "Certificate Issued"
STATUS_CANCELLED = "Cancelled"
STATUS_REJECTED = "Rejected"

VALID_TRANSITIONS = {
    STATUS_DRAFT: {STATUS_SUBMITTED, STATUS_CANCELLED},
    STATUS_SUBMITTED: {STATUS_ACCEPTED, STATUS_REJECTED, STATUS_CANCELLED},
    STATUS_ACCEPTED: {STATUS_SCHEDULED, STATUS_CANCELLED},
    STATUS_SCHEDULED: {STATUS_COMPLETED, STATUS_CANCELLED},
    STATUS_COMPLETED: {STATUS_CERTIFICATE_ISSUED, STATUS_REJECTED, STATUS_CANCELLED},
    STATUS_CERTIFICATE_ISSUED: {STATUS_CANCELLED},
    STATUS_REJECTED: {STATUS_DRAFT, STATUS_CANCELLED},
    STATUS_CANCELLED: set(),
}


def validate_inspection_body(db: Session, provider_id: int) -> ExternalServiceProvider:
    """Ensures the selected provider exists, is active, and is an accredited inspection agency."""
    provider = db.query(ExternalServiceProvider).filter(
        ExternalServiceProvider.provider_id == provider_id,
        ExternalServiceProvider.is_active == True,
    ).first()
    if not provider:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"شركة الفحص والمعاينة رقم [{provider_id}] غير موجودة أو معطلة.",
        )

    # Check partner type or accreditation
    p_type = (provider.partner_type or "").strip().lower()
    if "inspection" not in p_type and not provider.inspection_accreditation_number:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"الجهة المحددة '{provider.partner_name}' ليست شركة فحص معتمدة (نوع الشريك: {provider.partner_type}).",
        )
    return provider


def validate_requirement_assessment_mandate(
    db: Session, import_file_id: int, assessment_id: Optional[int], is_overridden: bool, override_reason: Optional[str]
) -> Optional[ImportRequirementAssessment]:
    """
    Validates that inspection is required by the study-stage assessment or justified by override.
    """
    assessment = None
    if assessment_id:
        assessment = db.query(ImportRequirementAssessment).filter(
            ImportRequirementAssessment.assessment_id == assessment_id,
            ImportRequirementAssessment.is_active == True,
        ).first()
    if not assessment:
        # Fallback to latest active assessment for the file
        assessment = db.query(ImportRequirementAssessment).filter(
            ImportRequirementAssessment.import_file_id == import_file_id,
            ImportRequirementAssessment.is_active == True,
        ).order_by(ImportRequirementAssessment.assessment_id.desc()).first()

    if assessment and assessment.inspection_required:
        return assessment

    # Inspection not strictly required by assessment
    if not is_overridden:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "تقييم الاشتراطات الاستيرادية للشحنة لا يستلزم فحص ما قبل الشحن (COC / PSI). "
                "إذا كنت ترغب في إصدار طلب فحص طوعي، يجب تفعيل خيار التجاوز وتدوين مبرر واضح."
            ),
        )

    if not override_reason or not override_reason.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="يجب كتابة مبرر التجاوز بوضوح عند إنشاء طلب فحص غير إلزامي نظامياً.",
        )

    return assessment


def validate_status_transition(
    current_status: str,
    target_status: str,
    payload: Optional[InspectionRequestStatusUpdate] = None,
    *,
    current_actual_date: Optional[date] = None,
) -> None:
    """Enforces the inspection request lifecycle state machine and mandatory fields per transition."""
    allowed = VALID_TRANSITIONS.get(current_status, set())
    if target_status not in allowed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"لا يمكن تغيير حالة طلب الفحص من [{current_status}] إلى [{target_status}]. التحولات المسموحة: {list(allowed)}.",
        )

    if payload:
        if target_status == STATUS_SCHEDULED and not payload.scheduled_inspection_date:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="يجب تحديد تاريخ الفحص المجدول (scheduled_inspection_date) عند جدولة الفحص.",
            )
        if target_status == STATUS_COMPLETED and not payload.actual_inspection_date:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="يجب تحديد تاريخ إتمام الفحص الفعلي (actual_inspection_date) عند اكتمال المعاينة.",
            )
        if target_status == STATUS_COMPLETED and payload.actual_inspection_date:
            from modules.common.clock import cairo_today
            from modules.common.errors import CodedHTTPException
            today = cairo_today()
            if payload.actual_inspection_date > today:
                raise CodedHTTPException(
                    422,
                    "PSI_ACTUAL_DATE_IN_FUTURE",
                    f"تاريخ الفحص الفعلي ({payload.actual_inspection_date.isoformat()}) لا يمكن أن يكون في المستقبل (تاريخ اليوم: {today.isoformat()}).",
                    actual_date=payload.actual_inspection_date.isoformat(),
                    today_date=today.isoformat(),
                )
        if target_status == STATUS_CERTIFICATE_ISSUED:
            if not payload.certificate_number or not payload.certificate_number.strip():
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="يجب إدخال رقم الشهادة الصادرة (certificate_number) عند توثيق إصدار الشهادة.",
                )
            if not payload.certificate_issue_date:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="يجب تحديد تاريخ إصدار الشهادة (certificate_issue_date).",
                )
            if current_actual_date is None and payload.certificate_issue_date:
                from modules.common.clock import cairo_today
                from modules.common.errors import CodedHTTPException
                today = cairo_today()
                if payload.certificate_issue_date > today:
                    raise CodedHTTPException(
                        422,
                        "PSI_ACTUAL_DATE_IN_FUTURE",
                        f"تاريخ الفحص الفعلي المشتق من تاريخ إصدار الشهادة ({payload.certificate_issue_date.isoformat()}) لا يمكن أن يكون في المستقبل (تاريخ اليوم: {today.isoformat()}).",
                        actual_date=payload.certificate_issue_date.isoformat(),
                        today_date=today.isoformat(),
                    )
            if (
                payload.certificate_expiry_date
                and payload.certificate_issue_date
                and payload.certificate_expiry_date <= payload.certificate_issue_date
            ):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="تاريخ انتهاء صلاحية شهادة الفحص يجب أن يكون بعد تاريخ إصدارها.",
                )
