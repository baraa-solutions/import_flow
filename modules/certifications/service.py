"""
Company Certifications Service (Business Logic & Decree 43 Expiry Engine).
"""
from datetime import date, datetime
from typing import Any, Dict, Optional, Tuple
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from modules.import_companies.model import ImportCompany
from .model import CompanyCertifications
from .repository import create, get_by_company_id, update
from .schemas import (
    CompanyCertificationsCreate,
    CompanyCertificationsResponse,
    CompanyCertificationsUpdate,
)


def get_effective_decree_43_expiry(certs: Any) -> Tuple[Optional[date], Optional[str]]:
    """
    Computes the earliest expiry date (min) among active certificates (is_active=True) only
    and identifies the primary expiry source ('ISO 9001', 'WIPO', 'EUIPO', 'Global Brand').

    If no active certificates exist or none have an expiry date, returns (None, None).
    """
    if certs is None:
        return (None, None)

    def _val(attr: str):
        if isinstance(certs, dict):
            return certs.get(attr)
        return getattr(certs, attr, None)

    candidates: list[Tuple[date, str]] = []

    # ISO 9001
    if bool(_val("iso_is_active")) and _val("iso_expiry_date") is not None:
        candidates.append((_val("iso_expiry_date"), "ISO 9001"))

    # WIPO Madrid Monitor
    if bool(_val("wipo_is_active")) and _val("wipo_expiry_date") is not None:
        candidates.append((_val("wipo_expiry_date"), "WIPO"))

    # EUIPO
    if bool(_val("euipo_is_active")) and _val("euipo_expiry_date") is not None:
        candidates.append((_val("euipo_expiry_date"), "EUIPO"))

    # Global Brand Database
    if bool(_val("global_brand_is_active")) and _val("brand_expiry_date") is not None:
        candidates.append((_val("brand_expiry_date"), "Global Brand"))

    if not candidates:
        return (None, None)

    earliest = min(candidates, key=lambda item: item[0])
    return (earliest[0], earliest[1])


def calculate_effective_days_remaining(effective_date: Optional[date]) -> Optional[int]:
    """Calculate remaining calendar days until expiration date."""
    if effective_date is None:
        return None
    return (effective_date - date.today()).days


def build_certifications_response(certs: CompanyCertifications) -> CompanyCertificationsResponse:
    """Build response schema with dynamic Decree 43 calculated fields."""
    effective_expiry, source = get_effective_decree_43_expiry(certs)
    days_remaining = calculate_effective_days_remaining(effective_expiry)

    return CompanyCertificationsResponse(
        id=certs.id,
        company_id=certs.company_id,
        iso_is_active=certs.iso_is_active,
        iso_cert_number=certs.iso_cert_number,
        iso_issuing_body=certs.iso_issuing_body,
        iso_issue_date=certs.iso_issue_date,
        iso_expiry_date=certs.iso_expiry_date,
        iso_document_url=certs.iso_document_url,
        wipo_is_active=certs.wipo_is_active,
        wipo_reg_no=certs.wipo_reg_no,
        wipo_expiry_date=certs.wipo_expiry_date,
        wipo_document_url=certs.wipo_document_url,
        euipo_is_active=certs.euipo_is_active,
        euipo_reg_no=certs.euipo_reg_no,
        euipo_expiry_date=certs.euipo_expiry_date,
        euipo_document_url=certs.euipo_document_url,
        global_brand_is_active=certs.global_brand_is_active,
        global_brand_ref=certs.global_brand_ref,
        brand_expiry_date=certs.brand_expiry_date,
        brand_document_url=certs.brand_document_url,
        created_at=certs.created_at,
        updated_at=certs.updated_at,
        created_by=certs.created_by,
        updated_by=certs.updated_by,
        effective_decree_43_expiry=effective_expiry,
        effective_decree_43_days_remaining=days_remaining,
        primary_expiry_source=source,
    )


def verify_company_exists(db: Session, company_id: int) -> ImportCompany:
    """Validate that the parent import company exists."""
    company = db.query(ImportCompany).filter(ImportCompany.company_id == company_id).first()
    if not company:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Import company with ID {company_id} not found."
        )
    return company


def get_certifications_service(db: Session, company_id: int) -> CompanyCertificationsResponse:
    """Retrieve certifications for an import company with validation and computed fields."""
    verify_company_exists(db, company_id)
    certs = get_by_company_id(db, company_id)
    if not certs:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Certifications not found for company {company_id}."
        )
    return build_certifications_response(certs)


def upsert_certifications_service(
    db: Session,
    company_id: int,
    payload: CompanyCertificationsUpdate | CompanyCertificationsCreate,
    user_name: Optional[str] = None
) -> CompanyCertificationsResponse:
    """Create or update certifications for an import company."""
    verify_company_exists(db, company_id)
    existing_certs = get_by_company_id(db, company_id)

    if existing_certs:
        update_data = payload.model_dump(exclude_unset=True)
        certs = update(db, existing_certs, update_data, updated_by=user_name)
    else:
        create_data = payload.model_dump(exclude_unset=False)
        create_data["company_id"] = company_id
        certs = create(db, create_data, created_by=user_name)

    return build_certifications_response(certs)
