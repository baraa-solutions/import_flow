"""
Company Certifications API Router.
"""
from typing import Optional
from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from database.database import get_db
from modules.auth.permissions import require_permission
from modules.auth.router import get_current_user
from modules.users.model import User

from .schemas import (
    CompanyCertificationsResponse,
    CompanyCertificationsUpdate,
)
from .service import (
    get_certifications_service,
    upsert_certifications_service,
)

can_view = require_permission("master_data.view")
can_edit = require_permission("master_data.edit")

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
