import json
from typing import Any, List, Optional
from sqlalchemy.orm import Session

from .model import CompanyGoeicRegistration, CompanyRegistrationStep
from .schemas import (
    CompanyGoeicRegistrationCreate,
    CompanyGoeicRegistrationUpdate,
    CompanyRegistrationStepUpdate,
)


def get_registrations_by_company(
    db: Session, company_id: int
) -> List[CompanyGoeicRegistration]:
    """Fetches all GOEIC registrations for a given company."""
    return (
        db.query(CompanyGoeicRegistration)
        .filter(CompanyGoeicRegistration.company_id == company_id)
        .order_by(CompanyGoeicRegistration.id.asc())
        .all()
    )


def get_registration_by_type(
    db: Session, company_id: int, reg_type: str
) -> Optional[CompanyGoeicRegistration]:
    """Fetches a specific registration by company ID and registration type."""
    return (
        db.query(CompanyGoeicRegistration)
        .filter(
            CompanyGoeicRegistration.company_id == company_id,
            CompanyGoeicRegistration.registration_type == reg_type.upper(),
        )
        .first()
    )


def get_registration_by_id(
    db: Session, registration_id: int
) -> Optional[CompanyGoeicRegistration]:
    """Fetches a single registration record by its primary key ID."""
    return (
        db.query(CompanyGoeicRegistration)
        .filter(CompanyGoeicRegistration.id == registration_id)
        .first()
    )


def create_registration(
    db: Session,
    company_id: int,
    reg_data: CompanyGoeicRegistrationCreate,
    created_by: Optional[str] = None,
) -> CompanyGoeicRegistration:
    """Inserts a new GOEIC registration row into the database."""
    # Serialize JSON fields if passed as Python objects
    factories_json = None
    if reg_data.approved_factories_and_origins is not None:
        if isinstance(reg_data.approved_factories_and_origins, str):
            factories_json = reg_data.approved_factories_and_origins
        else:
            factories_json = json.dumps(reg_data.approved_factories_and_origins, ensure_ascii=False)

    hs_json = None
    if reg_data.approved_hs_codes is not None:
        if isinstance(reg_data.approved_hs_codes, str):
            hs_json = reg_data.approved_hs_codes
        else:
            hs_json = json.dumps(reg_data.approved_hs_codes, ensure_ascii=False)

    centers_json = None
    if reg_data.approved_distribution_centers is not None:
        if isinstance(reg_data.approved_distribution_centers, str):
            centers_json = reg_data.approved_distribution_centers
        else:
            centers_json = json.dumps(reg_data.approved_distribution_centers, ensure_ascii=False)

    registration = CompanyGoeicRegistration(
        company_id=company_id,
        registration_type=reg_data.registration_type.upper(),
        status=reg_data.status.upper() if reg_data.status else "NOT_REQUIRED",
        decree_number=reg_data.decree_number,
        list_number=reg_data.list_number,
        issue_date=reg_data.issue_date,
        decree_pdf_url=reg_data.decree_pdf_url,
        approved_brands=reg_data.approved_brands,
        approved_factories_and_origins=factories_json,
        approved_hs_codes=hs_json,
        approved_distribution_centers=centers_json,
        notes=reg_data.notes,
        created_by=created_by,
        updated_by=created_by,
    )
    db.add(registration)
    db.commit()
    db.refresh(registration)
    return registration


def update_registration(
    db: Session,
    registration: CompanyGoeicRegistration,
    update_data: CompanyGoeicRegistrationUpdate,
    updated_by: Optional[str] = None,
) -> CompanyGoeicRegistration:
    """Applies changes from update schema to an existing registration record."""
    if update_data.status is not None:
        registration.status = update_data.status.upper()

    if update_data.decree_number is not None:
        registration.decree_number = update_data.decree_number

    if update_data.list_number is not None:
        registration.list_number = update_data.list_number

    if update_data.issue_date is not None:
        registration.issue_date = update_data.issue_date

    if update_data.decree_pdf_url is not None:
        registration.decree_pdf_url = update_data.decree_pdf_url

    if update_data.approved_brands is not None:
        registration.approved_brands = update_data.approved_brands

    if update_data.approved_factories_and_origins is not None:
        if isinstance(update_data.approved_factories_and_origins, str):
            registration.approved_factories_and_origins = update_data.approved_factories_and_origins
        else:
            registration.approved_factories_and_origins = json.dumps(
                update_data.approved_factories_and_origins, ensure_ascii=False
            )

    if update_data.approved_hs_codes is not None:
        if isinstance(update_data.approved_hs_codes, str):
            registration.approved_hs_codes = update_data.approved_hs_codes
        else:
            registration.approved_hs_codes = json.dumps(
                update_data.approved_hs_codes, ensure_ascii=False
            )

    if update_data.approved_distribution_centers is not None:
        if isinstance(update_data.approved_distribution_centers, str):
            registration.approved_distribution_centers = update_data.approved_distribution_centers
        else:
            registration.approved_distribution_centers = json.dumps(
                update_data.approved_distribution_centers, ensure_ascii=False
            )

    if update_data.notes is not None:
        registration.notes = update_data.notes

    if updated_by is not None:
        registration.updated_by = updated_by

    db.commit()
    db.refresh(registration)
    return registration


def delete_registration(db: Session, registration: CompanyGoeicRegistration) -> None:
    """Deletes a registration and cascades to all its steps."""
    db.delete(registration)
    db.commit()


# ==================================================
# Steps Repository
# ==================================================

def get_steps_by_registration_id(
    db: Session, registration_id: int
) -> List[CompanyRegistrationStep]:
    """Retrieves all tracking steps for a registration ordered by step_order."""
    return (
        db.query(CompanyRegistrationStep)
        .filter(CompanyRegistrationStep.registration_id == registration_id)
        .order_by(CompanyRegistrationStep.step_order.asc())
        .all()
    )


def get_step_by_id(
    db: Session, step_id: int
) -> Optional[CompanyRegistrationStep]:
    """Retrieves a single step by ID."""
    return (
        db.query(CompanyRegistrationStep)
        .filter(CompanyRegistrationStep.id == step_id)
        .first()
    )


def get_step_by_order(
    db: Session, registration_id: int, step_order: int
) -> Optional[CompanyRegistrationStep]:
    """Retrieves a step by its registration ID and sequence order."""
    return (
        db.query(CompanyRegistrationStep)
        .filter(
            CompanyRegistrationStep.registration_id == registration_id,
            CompanyRegistrationStep.step_order == step_order,
        )
        .first()
    )


def get_last_step(
    db: Session, registration_id: int
) -> Optional[CompanyRegistrationStep]:
    """Retrieves the highest ordered step for a registration."""
    return (
        db.query(CompanyRegistrationStep)
        .filter(CompanyRegistrationStep.registration_id == registration_id)
        .order_by(CompanyRegistrationStep.step_order.desc())
        .first()
    )


def create_step(
    db: Session, step: CompanyRegistrationStep
) -> CompanyRegistrationStep:
    """Inserts a single registration step into the database."""
    db.add(step)
    db.commit()
    db.refresh(step)
    return step


def create_steps_batch(
    db: Session, steps: List[CompanyRegistrationStep]
) -> List[CompanyRegistrationStep]:
    """Inserts a batch of registration steps."""
    db.add_all(steps)
    db.commit()
    for s in steps:
        db.refresh(s)
    return steps


def update_step(
    db: Session,
    step: CompanyRegistrationStep,
    update_data: CompanyRegistrationStepUpdate,
    updated_by: Optional[str] = None,
) -> CompanyRegistrationStep:
    """Updates fields on an individual registration step."""
    if update_data.step_title is not None:
        step.step_title = update_data.step_title

    if update_data.step_description is not None:
        step.step_description = update_data.step_description

    if update_data.is_completed is not None:
        step.is_completed = update_data.is_completed

    if update_data.completed_at is not None:
        step.completed_at = update_data.completed_at

    if update_data.completed_by is not None:
        step.completed_by = update_data.completed_by
    elif updated_by is not None and update_data.is_completed is True and not step.completed_by:
        step.completed_by = updated_by

    if update_data.notes is not None:
        step.notes = update_data.notes

    if update_data.document_url is not None:
        step.document_url = update_data.document_url

    db.commit()
    db.refresh(step)
    return step
