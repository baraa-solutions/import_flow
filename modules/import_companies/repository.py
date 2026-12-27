from typing import Any, Dict, List, Optional
from fastapi import Response
from sqlalchemy import or_
from sqlalchemy.orm import Session

from modules.common.pagination import PageParams, like_term, paginate
from .model import ImportCompany
from .schemas import ImportCompanyCreate

IMPORT_COMPANY_SORT_MAP = {
    "company_id": ImportCompany.company_id,
    "importer_name": ImportCompany.importer_name,
    "entity_type": ImportCompany.entity_type,
    "importer_id": ImportCompany.importer_id,
    "country": ImportCompany.country,
    "vat_id": ImportCompany.vat_id,
    "registration_number": ImportCompany.registration_number,
    "created_at": ImportCompany.created_at,
    "updated_at": ImportCompany.updated_at,
}


def get_paginated_companies(
    db: Session,
    params: PageParams,
    response: Optional[Response] = None,
    country: Optional[str] = None,
    entity_type: Optional[str] = None,
) -> Dict[str, Any]:
    query = db.query(ImportCompany)
    if not params.include_inactive:
        query = query.filter(ImportCompany.is_active.is_(True))
    if country:
        query = query.filter(ImportCompany.country.ilike(f"%{country}%"))
    if entity_type:
        query = query.filter(ImportCompany.entity_type == entity_type)

    term = like_term(params.q)
    if term:
        query = query.filter(
            or_(
                ImportCompany.importer_name.ilike(term, escape="\\"),
                ImportCompany.entity_type.ilike(term, escape="\\"),
                ImportCompany.importer_id.ilike(term, escape="\\"),
                ImportCompany.vat_id.ilike(term, escape="\\"),
                ImportCompany.registration_number.ilike(term, escape="\\"),
                ImportCompany.country.ilike(term, escape="\\"),
            )
        )
    return paginate(
        query,
        params,
        sort_map=IMPORT_COMPANY_SORT_MAP,
        default_sort=[ImportCompany.importer_name.asc()],
        pk=ImportCompany.company_id,
        response=response,
    )



# ==================================================
# Create Company
# ==================================================

def create_company(
    db: Session,
    company_data: ImportCompanyCreate,
    commit: bool = True,
) -> ImportCompany:
    from utils.crypto_utils import encrypt_secret_text

    token_enc = encrypt_secret_text(company_data.nafeza_token) if company_data.nafeza_token else None

    company = ImportCompany(
        importer_name=company_data.importer_name,
        entity_type=company_data.entity_type,
        address=company_data.address,
        country=company_data.country,
        importer_id=company_data.importer_id,
        importer_id_expiry=company_data.importer_id_expiry,
        vat_id=company_data.vat_id,
        vat_id_expiry=company_data.vat_id_expiry,
        registration_number=company_data.registration_number,
        registration_expiry=company_data.registration_expiry,
        phone=company_data.phone,
        mobile=company_data.mobile,
        fax=company_data.fax,
        email=str(company_data.email) if company_data.email else None,
        secondary_email=str(company_data.secondary_email) if company_data.secondary_email else None,
        website=company_data.website,
        nafeza_token=token_enc,
        nafeza_token_expiry=company_data.nafeza_token_expiry,
        has_wipo=company_data.has_wipo,
        wipo_number=company_data.wipo_number,
        wipo_expiry=company_data.wipo_expiry,
        has_euipo=company_data.has_euipo,
        euipo_number=company_data.euipo_number,
        euipo_expiry=company_data.euipo_expiry,
        has_global_brand=company_data.has_global_brand,
        global_brand_number=company_data.global_brand_number,
        global_brand_expiry=company_data.global_brand_expiry,
        has_iso_9001=company_data.has_iso_9001,
        iso_9001_number=company_data.iso_9001_number,
        iso_9001_expiry=company_data.iso_9001_expiry,
        has_iso=company_data.has_iso,
        iso_expiry=company_data.iso_expiry,
        registered_decree_43=company_data.registered_decree_43,
        decree_43_expiry=company_data.decree_43_expiry,
        white_list_registered=company_data.white_list_registered,
        white_list_expiry=company_data.white_list_expiry,
        white_list_distribution_centers=company_data.white_list_distribution_centers,
        white_list_registered_industries=company_data.white_list_registered_industries,
        notes=company_data.notes,
        created_by=company_data.created_by
    )

    db.add(company)
    if commit:
        db.commit()
        db.refresh(company)
    else:
        db.flush()

    return company


# ==================================================
# Get Active Companies
# ==================================================

def get_companies(
    db: Session,
    entity_type: Optional[str] = None
) -> list[ImportCompany]:
    query = db.query(ImportCompany).filter(ImportCompany.is_active == True)
    if entity_type:
        query = query.filter(ImportCompany.entity_type == entity_type)
    return query.order_by(ImportCompany.company_id).all()


# ==================================================
# Get All Companies
# ==================================================

def get_all_companies_admin(
    db: Session,
    entity_type: Optional[str] = None
) -> list[ImportCompany]:
    query = db.query(ImportCompany)
    if entity_type:
        query = query.filter(ImportCompany.entity_type == entity_type)
    return query.order_by(ImportCompany.company_id).all()


# ==================================================
# Get Company By ID
# ==================================================

def get_company_by_id(
    db: Session,
    company_id: int
) -> ImportCompany | None:

    return (
        db.query(ImportCompany)
        .filter(ImportCompany.company_id == company_id)
        .first()
    )


# ==================================================
# Get Company By Importer ID
# ==================================================

def get_company_by_importer_id(
    db: Session,
    importer_id: str
) -> ImportCompany | None:

    return (
        db.query(ImportCompany)
        .filter(ImportCompany.importer_id == importer_id)
        .first()
    )


from sqlalchemy import exists

# ==================================================
# Check Importer ID Exists (Optimized SQL)
# ==================================================

def importer_id_exists(
    db: Session,
    importer_id: str
) -> bool:

    return db.query(
        exists().where(ImportCompany.importer_id == importer_id)
    ).scalar()


# ==================================================
# Check VAT ID Exists (Optimized SQL)
# ==================================================

def vat_id_exists(
    db: Session,
    vat_id: str
) -> bool:

    return db.query(
        exists().where(ImportCompany.vat_id == vat_id)
    ).scalar()


# ==================================================
# Check Registration Number Exists (Optimized SQL)
# ==================================================

def registration_number_exists(
    db: Session,
    registration_number: str
) -> bool:

    return db.query(
        exists().where(ImportCompany.registration_number == registration_number)
    ).scalar()


# ==================================================
# Save Updates
# ==================================================

def update_company_data(
    db: Session,
    company: ImportCompany,
    update_data: dict
) -> ImportCompany:
    old_data = {
        k: getattr(company, k, None)
        for k in update_data.keys()
    }

    for field, value in update_data.items():
        if field == "email" and value is not None:
            value = str(value)
        elif field == "secondary_email" and value is not None:
            value = str(value)
        elif field == "nafeza_token":
            from utils.crypto_utils import encrypt_secret_text
            value = encrypt_secret_text(str(value)) if (value is not None and str(value).strip()) else None
        setattr(company, field, value)

    try:
        db.commit()
        db.refresh(company)
    except Exception:
        db.rollback()
        raise

    return company


# ==================================================
# Soft Delete Company
# ==================================================

def delete_company(
    db: Session,
    company: ImportCompany
) -> ImportCompany:

    company.is_active = False

    db.commit()
    db.refresh(company)

    return company


# ==================================================
# Restore Company
# ==================================================

def restore_company(
    db: Session,
    company: ImportCompany
) -> ImportCompany:

    company.is_active = True

    db.commit()
    db.refresh(company)

    return company