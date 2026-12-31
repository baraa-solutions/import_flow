"""
Company Certifications API Router.
"""
from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from database.database import get_db
from modules.auth.permissions import require_permission
from modules.auth.router import get_current_user
from modules.users.model import User

from .schemas import (
    CertificateRecordCreate,
    CertificateRecordResponse,
    CertificateRecordUpdate,
    CompanyCertificationsResponse,
    CompanyCertificationsUpdate,
    UnifiedCertificatesCenterResponse,
)
from .service import (
    create_certificate_record_service,
    delete_certificate_record_service,
    get_certifications_service,
    get_unified_certificates_center_service,
    update_certificate_record_service,
    upsert_certifications_service,
)

can_view = require_permission("master_data.view")
can_create = require_permission("master_data.create")
can_edit = require_permission("master_data.edit")
can_delete = require_permission("master_data.delete")

router = APIRouter(
    prefix="/api/v1/import-companies/{company_id}/certifications",
    tags=["Company Certifications"],
    dependencies=[Depends(get_current_user)],
)


@router.get(
    "",
    response_model=CompanyCertificationsResponse,
    summary="Get Company Certifications",
    description="Retrieve quality certificates and trademark registrations for an import company.",
)
def get_company_certifications_endpoint(
    company_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_view),
):
    """Retrieve certifications and dynamic Decree 43 expiration metrics."""
    return get_certifications_service(db, company_id)


@router.put(
    "",
    response_model=CompanyCertificationsResponse,
    summary="Create or Update Company Certifications",
    description="Upsert quality certificates (ISO 9001) and trademarks (WIPO, EUIPO, Global Brand).",
)
def update_company_certifications_endpoint(
    company_id: int,
    payload: CompanyCertificationsUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_edit),
):
    """Create or update certifications for the company."""
    user_name = getattr(current_user, "username", str(current_user))
    return upsert_certifications_service(db, company_id, payload, user_name=user_name)


# ==============================================================================
# Unified Certificates Center Router (G-39)
# ==============================================================================

center_router = APIRouter(
    prefix="/api/v1/certifications",
    tags=["Certificates Center"],
    dependencies=[Depends(get_current_user)],
)


@center_router.get(
    "/center",
    response_model=UnifiedCertificatesCenterResponse,
    summary="Unified Certificates Center",
    description="Aggregate ILAC, COO, EUR.1, ISO, GOEIC/Decree 43, White List, and trademark certificates with expiry status.",
)
def get_certificates_center_endpoint(
    certificate_type: Optional[str] = Query(default=None),
    expiry_status: Optional[str] = Query(default=None),
    holder_type: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(can_view),
):
    return get_unified_certificates_center_service(
        db,
        certificate_type=certificate_type,
        expiry_status=expiry_status,
        holder_type=holder_type,
        search=search,
    )


@center_router.post(
    "/records",
    response_model=CertificateRecordResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register Certificate Record",
)
def create_certificate_record_endpoint(
    payload: CertificateRecordCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_create),
):
    user_name = getattr(current_user, "username", str(current_user))
    return create_certificate_record_service(db, payload, user_name=user_name)


@center_router.put(
    "/records/{record_id}",
    response_model=CertificateRecordResponse,
    summary="Update or Renew Certificate Record",
)
def update_certificate_record_endpoint(
    record_id: int,
    payload: CertificateRecordUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_edit),
):
    user_name = getattr(current_user, "username", str(current_user))
    return update_certificate_record_service(db, record_id, payload, user_name=user_name)


@center_router.delete(
    "/records/{record_id}",
    status_code=status.HTTP_200_OK,
    summary="Soft-delete Certificate Record",
)
def delete_certificate_record_endpoint(
    record_id: int,
    version: Optional[int] = Query(None, ge=1, description="Expected record version for optimistic locking"),
    db: Session = Depends(get_db),
    current_user: User = Depends(can_delete),
):
    user_name = getattr(current_user, "username", str(current_user))
    return delete_certificate_record_service(db, record_id, user_name=user_name, expected_version=version)


@center_router.post(
    "/check-expiries",
    summary="Trigger Certificate Expiry Alerts Check",
)
def trigger_certificate_expiry_check_endpoint(
    db: Session = Depends(get_db),
    current_user: User = Depends(can_edit),
) -> Dict[str, Any]:
    from modules.notifications.expiry_checker import ExpiryCheckerService

    checker = ExpiryCheckerService(db)
    created = checker._check_certificate_expiries()
    return {"alerts_created": len(created), "count": len(created)}
