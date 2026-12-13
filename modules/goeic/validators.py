import re
from typing import Any, List, Optional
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


def validate_whitelist_dynamic_entries(
    distribution_centers: Optional[List[dict[str, Any]]],
    registered_industries: Optional[List[dict[str, Any]]],
) -> None:
    """Validates user-entered White List distribution centers and factory/HS scope."""
    for idx, center in enumerate(distribution_centers or [], start=1):
        if not isinstance(center, dict) or not str(center.get("name") or "").strip():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"اسم مركز التوزيع رقم {idx} في القائمة البيضاء مطلوب.",
            )

    hs_pattern = re.compile(r"^\d{4}(\.?\d{0,2}){0,3}$")
    for idx, entry in enumerate(registered_industries or [], start=1):
        if not isinstance(entry, dict) or not str(entry.get("factory") or "").strip():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"اسم المصنع/الصناعة رقم {idx} في القائمة البيضاء مطلوب.",
            )
        hs_codes = entry.get("hs_codes") or []
        if isinstance(hs_codes, str):
            hs_codes = [c.strip() for c in re.split(r"[,\n;]+", hs_codes) if c.strip()]
        for code in hs_codes:
            if not hs_pattern.match(str(code).strip()):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"البند الجمركي '{code}' غير صالح في سجل المصنع '{entry.get('factory')}'.",
                )
