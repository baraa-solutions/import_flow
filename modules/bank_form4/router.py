from typing import List, Optional
from fastapi import APIRouter, Depends, Query, status
from modules.auth.permissions import require_permission
from modules.users.model import User
from sqlalchemy.orm import Session

from database.database import get_db
from modules.auth.permissions import require_permission
from modules.bank_form4.schemas import (
    BankForm4Create,
    BankForm4Update,
    BankForm4Response,
    BankForm4ListResponse,
    BankPackageChecklistResponse,
    BankPackageOverrideRequest,
    DelayCostCalculation,
    Form4AdvanceRequest,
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
    dependencies=[Depends(require_permission("financial_approval.manage"))],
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
    dependencies=[Depends(require_permission("financial_approval.manage"))],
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
    dependencies=[Depends(require_permission("financial_approval.manage"))],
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
    dependencies=[Depends(require_permission("financial_approval.manage"))],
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
    dependencies=[Depends(require_permission("financial_approval.manage"))],
)
def delete_bank_form4(
    form4_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(can_manage),
):
    service = BankForm4Service(db)
    service.delete_record(form4_id, current_user=current_user.username)
    return None
