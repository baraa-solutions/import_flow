"""
Business and Data Validators for Air Freight Operations
"""

from typing import Optional
from sqlalchemy.orm import Session
from fastapi import HTTPException, status

from modules.import_files.model import ImportFile
from modules.air_operations.schemas import (
    AirOperationRecordCreate,
    AirOperationReviewSessionCreate,
    DraftAwbApprovalAction,
)


def validate_import_file_exists(db: Session, import_file_id: int) -> ImportFile:
    """Ensure the target import file exists and is active."""
    import_file = (
        db.query(ImportFile)
        .filter(ImportFile.import_file_id == import_file_id, ImportFile.is_active == True)
        .first()
    )
    if not import_file:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Import file with ID {import_file_id} not found or inactive",
        )
    return import_file


def validate_air_record_data(db: Session, payload: AirOperationRecordCreate) -> None:
    """Validate air shipment record fields."""
    validate_import_file_exists(db, payload.import_file_id)

    if payload.actual_weight_kg is not None and payload.actual_weight_kg < 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Actual weight (kg) cannot be negative",
        )
    if payload.chargeable_weight_kg is not None and payload.chargeable_weight_kg < 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Chargeable weight (kg) cannot be negative",
        )
    if payload.rate_per_kg is not None and payload.rate_per_kg < 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Rate per kg cannot be negative",
        )


def validate_draft_awb_session_data(
    db: Session, payload: AirOperationReviewSessionCreate
) -> None:
    """Validate draft AWB review session fields."""
    validate_import_file_exists(db, payload.import_file_id)

    valid_awb_types = {"MASTER", "HOUSE"}
    if payload.awb_type and payload.awb_type.upper() not in valid_awb_types:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid awb_type '{payload.awb_type}'. Allowed values: {valid_awb_types}",
        )


def validate_approval_action(action: DraftAwbApprovalAction) -> None:
    """Validate approver role and approval decision."""
    valid_roles = {"BROKER", "IMPORTER"}
    if action.approver_role.upper() not in valid_roles:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid approver role '{action.approver_role}'. Allowed: {valid_roles}",
        )

    valid_decisions = {"APPROVED", "REJECTED"}
    if action.decision.upper() not in valid_decisions:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid decision '{action.decision}'. Allowed: {valid_decisions}",
        )
