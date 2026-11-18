from typing import Optional
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from modules.import_companies.model import ImportCompany
from .model import CompanyGoeicRegistration, CompanyRegistrationStep
from .schemas import GoeicRegistrationStatus, GoeicRegistrationType


def validate_registration_type(reg_type: str) -> str:
    """Validates registration type is one of the supported GOEIC regimes."""
    clean_type = reg_type.strip().upper()
    if clean_type not in GoeicRegistrationType.ALL:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"نوع القيد غير صالح: '{reg_type}'. الأنواع المقبولة هي: {', '.join(GoeicRegistrationType.ALL)}.",
        )
    return clean_type


def validate_registration_status(reg_status: Optional[str]) -> Optional[str]:
    """Validates registration status is one of the permitted system statuses."""
    if reg_status is None:
        return None
    clean_status = reg_status.strip().upper()
    if clean_status not in GoeicRegistrationStatus.ALL:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"حالة القيد غير صالحة: '{reg_status}'. الحالات المقبولة هي: {', '.join(GoeicRegistrationStatus.ALL)}.",
        )
    return clean_status


def validate_company_exists(db: Session, company_id: int) -> ImportCompany:
    """Validates that the target import company exists in master data."""
    company = db.query(ImportCompany).filter(ImportCompany.company_id == company_id).first()
    if not company:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"شركة الاستيراد رقم {company_id} غير موجودة في النظام.",
        )
    return company


def validate_unique_registration(db: Session, company_id: int, reg_type: str) -> None:
    """Ensures a company cannot have duplicate registrations of the same type."""
    clean_type = validate_registration_type(reg_type)
    existing = (
        db.query(CompanyGoeicRegistration)
        .filter(
            CompanyGoeicRegistration.company_id == company_id,
            CompanyGoeicRegistration.registration_type == clean_type,
        )
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"الشركة رقم {company_id} مسجلة بالفعل في نظام الهيئة ({clean_type}).",
        )


def validate_registration_exists(
    db: Session, company_id: int, reg_type: str
) -> CompanyGoeicRegistration:
    """Retrieves an existing registration or raises 404."""
    clean_type = validate_registration_type(reg_type)
    registration = (
        db.query(CompanyGoeicRegistration)
        .filter(
            CompanyGoeicRegistration.company_id == company_id,
            CompanyGoeicRegistration.registration_type == clean_type,
        )
        .first()
    )
    if not registration:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"سجل القيد لنوع ({clean_type}) غير مسجل للشركة رقم {company_id}.",
        )
    return registration


def validate_step_exists(
    db: Session, registration_id: int, step_id: int
) -> CompanyRegistrationStep:
    """Retrieves an existing registration step or raises 404."""
    step = (
        db.query(CompanyRegistrationStep)
        .filter(
            CompanyRegistrationStep.id == step_id,
            CompanyRegistrationStep.registration_id == registration_id,
        )
        .first()
    )
    if not step:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"خطوة القيد رقم {step_id} غير موجودة في سجل القيد رقم {registration_id}.",
        )
    return step
