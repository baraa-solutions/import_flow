from typing import Any, Dict, List, Optional
from fastapi import Response
from sqlalchemy.orm import Session

from modules.common.pagination import PageParams
from modules.goeic.model import (
    CompanyGoeicRegistration,
    parse_distribution_centers,
    parse_registered_industries,
    serialize_json_entries,
)
from modules.goeic.repository import get_registration_by_type
from modules.goeic.schemas import GoeicRegistrationType
from modules.goeic.validators import validate_whitelist_dynamic_entries

from modules.common.audit_stamp import SYSTEM_ACTOR, resolve_actor, set_updated_info
from .model import ImportCompany
from .repository import (
    create_company,
    get_companies,
    get_all_companies_admin,
    get_paginated_companies,
    get_company_by_id as repo_get_company_by_id,
    update_company_data,
    delete_company as repo_delete_company,
    restore_company as repo_restore_company,
)
from .schemas import ImportCompanyCreate, ImportCompanyUpdate
from .utils import calculate_days_to_renew
from .validators import validate_company


# ==================================================
# Add Days To Renew Calculations
# ==================================================

def add_days_to_renew(company: ImportCompany) -> ImportCompany:
    """Calculates remaining days for importer ID, VAT, and Commercial registration."""
    # Reset / default all renewal metrics to None
    company.importer_id_days_to_renew = None
    company.vat_id_days_to_renew = None
    company.registration_days_to_renew = None
    company.nafeza_token_days_to_renew = None
    company.wipo_days_to_renew = None
    company.euipo_days_to_renew = None
    company.global_brand_days_to_renew = None
    company.iso_9001_days_to_renew = None
    company.iso_days_to_renew = None
    company.decree_43_days_to_renew = None
    company.white_list_days_to_renew = None

    # Renewal calculations are only performed for LOCAL_IMPORTER
    if getattr(company, "entity_type", "LOCAL_IMPORTER") == "LOCAL_IMPORTER":
        if company.importer_id_expiry:
            company.importer_id_days_to_renew = calculate_days_to_renew(company.importer_id_expiry)

        if company.vat_id_expiry:
            company.vat_id_days_to_renew = calculate_days_to_renew(company.vat_id_expiry)

        if company.registration_expiry:
            company.registration_days_to_renew = calculate_days_to_renew(company.registration_expiry)

        if getattr(company, "nafeza_token_expiry", None):
            company.nafeza_token_days_to_renew = calculate_days_to_renew(company.nafeza_token_expiry)

        if getattr(company, "wipo_expiry", None):
            company.wipo_days_to_renew = calculate_days_to_renew(company.wipo_expiry)

        if getattr(company, "euipo_expiry", None):
            company.euipo_days_to_renew = calculate_days_to_renew(company.euipo_expiry)

        if getattr(company, "global_brand_expiry", None):
            company.global_brand_days_to_renew = calculate_days_to_renew(company.global_brand_expiry)

        if getattr(company, "iso_9001_expiry", None):
            company.iso_9001_days_to_renew = calculate_days_to_renew(company.iso_9001_expiry)

        if getattr(company, "iso_expiry", None):
            company.iso_days_to_renew = calculate_days_to_renew(company.iso_expiry)

        if getattr(company, "decree_43_expiry", None):
            company.decree_43_days_to_renew = calculate_days_to_renew(company.decree_43_expiry)

        if getattr(company, "white_list_expiry", None):
            company.white_list_days_to_renew = calculate_days_to_renew(company.white_list_expiry)

    return company


# ==================================================
# Create Company Service
# ==================================================

def _prepare_whitelist_payload(
    white_list_registered: bool,
    distribution_centers: Optional[List[Dict[str, Any]]],
    registered_industries: Optional[List[Dict[str, Any]]],
) -> tuple[Optional[str], Optional[str]]:
    if not white_list_registered:
        return None, None
    validate_whitelist_dynamic_entries(distribution_centers, registered_industries)
    return (
        serialize_json_entries(parse_distribution_centers(distribution_centers)),
        serialize_json_entries(parse_registered_industries(registered_industries)),
    )


def _sync_white_list_goeic_registration(
    db: Session,
    company: ImportCompany,
    updated_by: Optional[str] = None,
    commit: bool = True,
) -> None:
    """Links ImportCompany White List dynamic fields with the GOEIC WHITE_LIST_770 register."""
    reg = get_registration_by_type(db, company.company_id, GoeicRegistrationType.WHITE_LIST_770)
    if not company.white_list_registered:
        if reg is not None:
            reg.approved_distribution_centers = None
            reg.approved_factories_and_origins = None
            reg.approved_hs_codes = None
            if updated_by:
                reg.updated_by = updated_by
            if commit:
                db.commit()
            else:
                db.flush()
        return

    if reg is None:
        reg = CompanyGoeicRegistration(
            company_id=company.company_id,
            registration_type=GoeicRegistrationType.WHITE_LIST_770,
            status="ACTIVE" if company.white_list_expiry else "NOT_REQUIRED",
            created_by=updated_by,
            updated_by=updated_by,
        )
        db.add(reg)

    industries = company.parsed_white_list_registered_industries
    factories = [
        {"factory": ind["factory"], "country": ind.get("country")}
        for ind in industries
        if ind.get("factory")
    ]
    all_hs: List[str] = []
    for ind in industries:
        for code in ind.get("hs_codes") or []:
            if code not in all_hs:
                all_hs.append(code)

    reg.approved_distribution_centers = company.white_list_distribution_centers
    reg.approved_factories_and_origins = serialize_json_entries(factories)
    reg.approved_hs_codes = serialize_json_entries(all_hs)
    if updated_by:
        reg.updated_by = updated_by
    if commit:
        db.commit()
    else:
        db.flush()


def create_import_company(
    db: Session,
    company_data: ImportCompanyCreate,
    actor: str = SYSTEM_ACTOR,
    commit: bool = True,
) -> ImportCompany:
    """Validates domain business rules and creates a new ImportCompany record."""
    validate_company(db, company_data)
    centers_json, industries_json = _prepare_whitelist_payload(
        company_data.white_list_registered,
        company_data.white_list_distribution_centers,
        company_data.white_list_registered_industries,
    )
    company_data = company_data.model_copy(update={
        "white_list_distribution_centers": centers_json,
        "white_list_registered_industries": industries_json,
    })

    # The audit actor comes from the authenticated user, never from the request body.
    resolved_actor = resolve_actor(actor)
    company_data = company_data.model_copy(update={"created_by": resolved_actor})
    result = create_company(db, company_data, commit=commit)
    _sync_white_list_goeic_registration(db, result, updated_by=resolved_actor, commit=commit)
    audit_payload = {
        "importer_name": result.importer_name,
        "entity_type": result.entity_type,
        "importer_id": result.importer_id,
        "vat_id": result.vat_id,
        "has_nafeza_token": result.has_nafeza_token,
    }
    if commit:
        AuditLogService(db).log_activity(
            entity_type="ImportCompany",
            entity_id=result.company_id,
            entity_code=result.importer_id or f"IMP-{result.company_id}",
            action="CREATE",
            performed_by=resolved_actor,
            new_data=audit_payload,
        )
    else:
        import json
        from modules.audit_logs.model import AuditLog
        db.add(
            AuditLog(
                entity_type="ImportCompany",
                entity_id=result.company_id,
                entity_code=result.importer_id or f"IMP-{result.company_id}",
                action="CREATE",
                changes_summary="Created new ImportCompany record",
                new_values=json.dumps(audit_payload, default=str),
                performed_by=resolved_actor,
            )
        )
        db.flush()
    return add_days_to_renew(result)


# ==================================================
# Get All Active Companies Service
# ==================================================

def get_all_companies(
    db: Session,
    entity_type: Optional[str] = None
) -> list[ImportCompany]:
    """Retrieves all active import companies with renewal day metrics."""
    companies = get_companies(db, entity_type=entity_type)
    for company in companies:
        add_days_to_renew(company)
    return companies


# ==================================================
# Get All Companies (Admin - Including Inactive)
# ==================================================

def get_all_companies_admin_service(
    db: Session,
    entity_type: Optional[str] = None
) -> list[ImportCompany]:
    """Retrieves all import companies (active and deactivated) for admin view."""
    companies = get_all_companies_admin(db, entity_type=entity_type)
    for company in companies:
        add_days_to_renew(company)
    return companies


# ==================================================
# Get Paginated Companies Service
# ==================================================

def get_paginated_companies_service(
    db: Session,
    params: PageParams,
    response: Optional[Response] = None,
    country: Optional[str] = None,
    entity_type: Optional[str] = None,
) -> Dict[str, Any]:
    """Retrieves paginated import companies with renewal day metrics."""
    result = get_paginated_companies(
        db,
        params,
        response=response,
        country=country,
        entity_type=entity_type,
    )
    for company in result["items"]:
        add_days_to_renew(company)
    return result



# ==================================================
# Get Company By ID Service
# ==================================================

def get_company_by_id(db: Session, company_id: int) -> ImportCompany | None:
    """Retrieves a single company by primary key ID."""
    company = repo_get_company_by_id(db, company_id)
    if company:
        add_days_to_renew(company)
    return company


# ==================================================
# Update Company Service
# ==================================================

from modules.audit_logs.service import AuditLogService

def update_import_company(
    db: Session,
    company_id: int,
    company_data: ImportCompanyUpdate,
    actor: str = SYSTEM_ACTOR,
) -> ImportCompany | None:
    """Updates an existing company's attributes via repository pattern."""
    from modules.common.record_version import check_version_conflict, verify_and_bump_version_or_409

    company = repo_get_company_by_id(db, company_id)
    if company is None:
        return None

    update_dict = company_data.model_dump(
        exclude_unset=True
    )
    expected_version = update_dict.pop("version", None)
    check_version_conflict(company, expected_version=expected_version, table_name="import_companies")

    wl_fields = {
        "white_list_registered", "white_list_distribution_centers", "white_list_registered_industries"
    }
    if wl_fields & update_dict.keys():
        effective_wl = bool(update_dict.get("white_list_registered", company.white_list_registered))
        if not effective_wl:
            update_dict["white_list_distribution_centers"] = None
            update_dict["white_list_registered_industries"] = None
        else:
            centers_in_payload = (
                update_dict["white_list_distribution_centers"]
                if "white_list_distribution_centers" in update_dict
                else None
            )
            industries_in_payload = (
                update_dict["white_list_registered_industries"]
                if "white_list_registered_industries" in update_dict
                else None
            )
            validate_whitelist_dynamic_entries(centers_in_payload, industries_in_payload)
            if "white_list_distribution_centers" in update_dict:
                update_dict["white_list_distribution_centers"] = serialize_json_entries(
                    parse_distribution_centers(update_dict["white_list_distribution_centers"])
                )
            if "white_list_registered_industries" in update_dict:
                update_dict["white_list_registered_industries"] = serialize_json_entries(
                    parse_registered_industries(update_dict["white_list_registered_industries"])
                )

    old_data = {
        k: getattr(company, k, None)
        for k in update_dict.keys()
    }

    update_dict.pop("created_by", None)
    update_dict["updated_by"] = resolve_actor(actor)
    verify_and_bump_version_or_409(
        company, expected_version=expected_version, table_name="import_companies", db=db
    )
    updated_company = update_company_data(db, company, update_dict)
    if wl_fields & update_dict.keys():
        _sync_white_list_goeic_registration(db, updated_company, updated_by=company_data.updated_by)

    # Security: Never log raw secret token into audit logs
    audit_old = {k: v for k, v in old_data.items() if k != "nafeza_token"}
    if "nafeza_token" in old_data:
        audit_old["has_nafeza_token"] = bool(old_data["nafeza_token"])

    audit_new = {k: v for k, v in update_dict.items() if k != "nafeza_token"}
    if "nafeza_token" in update_dict:
        audit_new["has_nafeza_token"] = bool(update_dict["nafeza_token"])

    AuditLogService(db).log_activity(
        entity_type="ImportCompany",
        entity_id=updated_company.company_id,
        entity_code=updated_company.importer_id,
        action="UPDATE",
        performed_by=resolve_actor(actor),
        old_data=audit_old,
        new_data=audit_new,
    )
    
    return add_days_to_renew(updated_company)


# ==================================================
# Soft Delete Company Service
# ==================================================

def delete_import_company(
    db: Session,
    company_id: int,
    expected_version: Optional[int] = None,
    actor: str = SYSTEM_ACTOR,
) -> ImportCompany | None:
    """Soft deletes a company by setting is_active = False."""
    from modules.common.record_version import verify_and_bump_version_or_409

    company = repo_get_company_by_id(db, company_id)
    if not company:
        return None

    if not company.is_active:
        return add_days_to_renew(company)

    verify_and_bump_version_or_409(
        company, expected_version=expected_version, table_name="import_companies", db=db
    )
    set_updated_info(company, actor)
    deleted_company = repo_delete_company(db, company)
    AuditLogService(db).log_activity(
        entity_type="ImportCompany",
        entity_id=deleted_company.company_id,
        entity_code=deleted_company.importer_id,
        action="DELETE",
        performed_by=resolve_actor(actor),
    )
    return add_days_to_renew(deleted_company)


# ==================================================
# Restore Company Service
# ==================================================

def restore_import_company(
    db: Session,
    company_id: int,
    expected_version: Optional[int] = None,
    actor: str = SYSTEM_ACTOR,
) -> ImportCompany | None:
    """Restores a soft-deleted company back to active state."""
    from modules.common.record_version import verify_and_bump_version_or_409

    company = repo_get_company_by_id(db, company_id)
    if not company:
        return None

    verify_and_bump_version_or_409(
        company, expected_version=expected_version, table_name="import_companies", db=db
    )
    set_updated_info(company, actor)
    restored_company = repo_restore_company(db, company)
    AuditLogService(db).log_activity(
        entity_type="ImportCompany",
        entity_id=restored_company.company_id,
        entity_code=restored_company.importer_id,
        action="RESTORE",
        performed_by=resolve_actor(actor),
    )
    return add_days_to_renew(restored_company)