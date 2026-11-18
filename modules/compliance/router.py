from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from database.database import get_db
from modules.auth.router import get_current_user
from modules.compliance.schemas import (
    PreAcidCheckRequest,
    PreAcidCheckResponse,
)
from modules.compliance.service import pre_acid_compliance_check
from modules.users.model import User

compliance_router = APIRouter(
    prefix="/api/v1/compliance",
    tags=["Compliance & Pre-ACID Gates"],
    dependencies=[Depends(get_current_user)],
)


@compliance_router.post(
    "/pre-acid-check",
    response_model=PreAcidCheckResponse,
    status_code=status.HTTP_200_OK,
    summary="Pre-ACID Compliance Verification Gate",
    description=(
        "Pre-import regulatory gate to evaluate goods compliance prior to issuing Egyptian ACID numbers. "
        "Verifies compliance with Ministerial Decree 43/2016 (Qualified Foreign Manufacturers) "
        "and GOEIC White List 770/2005 inspection privileges."
    ),
)
def check_pre_acid_compliance_endpoint(
    request: PreAcidCheckRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PreAcidCheckResponse:
    """Pre-ACID compliance check endpoint."""
    return pre_acid_compliance_check(db=db, request=request)


router = compliance_router
