from typing import List, Optional
from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from database.database import get_db
from modules.auth.permissions import require_permission
from modules.auth.router import get_current_user
from modules.users.model import User

from .schemas import (
    CompanyGoeicRegistrationCreate,
    CompanyGoeicRegistrationResponse,
    CompanyGoeicRegistrationUpdate,
    CompanyRegistrationStepResponse,
    CompanyRegistrationStepUpdate,
    UploadDecreePdfRequest,
)
from .service import (
    create_registration_service,
    get_company_registrations_service,
    get_registration_by_type_service,
    get_registration_steps_service,
    update_registration_service,
    update_registration_step_service,
    upload_decree_pdf_service,
)

goeic_router = APIRouter(
    prefix="/api/v1/import-companies",
    tags=["GOEIC Registrations & Compliance"],
    dependencies=[Depends(get_current_user)],
)


# ==================================================
# 1. List Company GOEIC Registrations
# ==================================================
@goeic_router.get(
    "/{company_id}/goeic",
    response_model=List[CompanyGoeicRegistrationResponse],
    summary="List all GOEIC registrations for an import company",
)
def list_company_goeic_registrations(
    company_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("master_data.view")),
):
    return get_company_registrations_service(db, company_id)


# ==================================================
# 2. Create GOEIC Registration
# ==================================================
@goeic_router.post(
    "/{company_id}/goeic",
    response_model=CompanyGoeicRegistrationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new GOEIC registration with default steps tracker",
)
def create_company_goeic_registration(
    company_id: int,
    payload: CompanyGoeicRegistrationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("master_data.edit")),
):
    user_name = getattr(current_user, "username", "SYSTEM")
    return create_registration_service(
        db,
        company_id=company_id,
        data=payload,
        user_name=user_name,
    )


# ==================================================
# 3. Get GOEIC Registration by Type
# ==================================================
@goeic_router.get(
    "/{company_id}/goeic/{type}",
    response_model=CompanyGoeicRegistrationResponse,
    summary="Get details of a specific GOEIC registration (DECREE_43 or WHITE_LIST_770)",
)
def get_company_goeic_registration(
    company_id: int,
    type: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("master_data.view")),
):
    return get_registration_by_type_service(db, company_id, type)


# ==================================================
# 4. Update GOEIC Registration Metadata
# ==================================================
@goeic_router.put(
    "/{company_id}/goeic/{type}",
    response_model=CompanyGoeicRegistrationResponse,
    summary="Update GOEIC registration details",
)
def update_company_goeic_registration(
    company_id: int,
    type: str,
    payload: CompanyGoeicRegistrationUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("master_data.edit")),
):
    user_name = getattr(current_user, "username", "SYSTEM")
    return update_registration_service(
        db,
        company_id=company_id,
        reg_type=type,
        data=payload,
        user_name=user_name,
    )


# ==================================================
# 5. List Tracker Steps
# ==================================================
@goeic_router.get(
    "/{company_id}/goeic/{type}/steps",
    response_model=List[CompanyRegistrationStepResponse],
    summary="List all tracker steps for a GOEIC registration",
)
def list_registration_steps(
    company_id: int,
    type: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("master_data.view")),
):
    return get_registration_steps_service(db, company_id, type)


# ==================================================
# 6. Update Tracker Step
# ==================================================
@goeic_router.put(
    "/{company_id}/goeic/{type}/steps/{step_id}",
    response_model=CompanyRegistrationStepResponse,
    summary="Update an individual registration step in the tracker",
)
def update_registration_step(
    company_id: int,
    type: str,
    step_id: int,
    payload: CompanyRegistrationStepUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("master_data.edit")),
):
    user_name = getattr(current_user, "username", "SYSTEM")
    return update_registration_step_service(
        db,
        company_id=company_id,
        reg_type=type,
        step_id=step_id,
        data=payload,
        user_name=user_name,
    )


# ==================================================
# 7. Upload Ministerial Decree PDF
# ==================================================
@goeic_router.post(
    "/{company_id}/goeic/{type}/decree-pdf",
    response_model=CompanyGoeicRegistrationResponse,
    summary="Upload official decree PDF, set issue date, auto-activate status, and complete final step",
)
def upload_registration_decree_pdf(
    company_id: int,
    type: str,
    payload: UploadDecreePdfRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("master_data.edit")),
):
    user_name = getattr(current_user, "username", "SYSTEM")
    return upload_decree_pdf_service(
        db,
        company_id=company_id,
        reg_type=type,
        data=payload,
        user_name=user_name,
    )
