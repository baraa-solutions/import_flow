"""
Company Certifications Service (Business Logic & Decree 43 Expiry Engine).
"""
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from modules.common.record_version import verify_and_bump_version_or_409
from modules.import_companies.model import ImportCompany
from modules.import_files.model import ImportFile
from modules.suppliers.model import Supplier
from .model import CertificateRecord, CompanyCertifications
from .repository import (
    create,
    create_certificate_record,
    get_by_company_id,
    get_certificate_record,
    list_certificate_records,
    soft_delete_certificate_record,
    update,
    update_certificate_record,
)
from .schemas import (
    CertificateRecordCreate,
    CertificateRecordResponse,
    CertificateRecordUpdate,
    CompanyCertificationsCreate,
    CompanyCertificationsResponse,
    CompanyCertificationsUpdate,
    UnifiedCertificateItem,
    UnifiedCertificatesCenterResponse,
    UnifiedCertificatesSummary,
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
        version=getattr(certs, "version", 1) or 1,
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
        expected_version = update_data.pop("version", None)
        verify_and_bump_version_or_409(existing_certs, expected_version=expected_version, db=db)
        certs = update(db, existing_certs, update_data, updated_by=user_name)
    else:
        create_data = payload.model_dump(exclude_unset=False)
        create_data.pop("version", None)
        create_data["company_id"] = company_id
        certs = create(db, create_data, created_by=user_name)

    return build_certifications_response(certs)


# ==============================================================================
# Unified Certificates Center Engine (G-39)
# ==============================================================================

EXPIRING_SOON_WINDOW_DAYS = 30


def compute_expiry_status(expiry_date: Optional[date]) -> Tuple[Optional[int], str]:
    """Compute (days_remaining, expiry_status) matching CertificateExpiryBadge thresholds."""
    if expiry_date is None:
        return (None, "NO_EXPIRY")
    days_remaining = (expiry_date - date.today()).days
    if days_remaining < 0:
        return (days_remaining, "EXPIRED")
    if days_remaining <= EXPIRING_SOON_WINDOW_DAYS:
        return (days_remaining, "EXPIRING_SOON")
    return (days_remaining, "VALID")


def _build_record_response(record: CertificateRecord) -> CertificateRecordResponse:
    days_remaining, expiry_status = compute_expiry_status(record.expiry_date)
    return CertificateRecordResponse(
        id=record.id,
        certificate_code=record.certificate_code,
        certificate_type=record.certificate_type,
        certificate_number=record.certificate_number,
        title=record.title,
        issuing_body=record.issuing_body,
        holder_type=record.holder_type,
        company_id=record.company_id,
        supplier_id=record.supplier_id,
        import_file_id=record.import_file_id,
        issue_date=record.issue_date,
        expiry_date=record.expiry_date,
        document_url=record.document_url,
        notes=record.notes,
        is_active=record.is_active,
        version=getattr(record, "version", 1) or 1,
        days_remaining=days_remaining,
        expiry_status=expiry_status,
        created_at=record.created_at,
        updated_at=record.updated_at,
        created_by=record.created_by,
        updated_by=record.updated_by,
    )


def _validate_certificate_links(
    db: Session,
    *,
    company_id: Optional[int],
    supplier_id: Optional[int],
    import_file_id: Optional[int],
) -> None:
    if company_id is not None:
        verify_company_exists(db, company_id)
    if supplier_id is not None:
        sup = db.query(Supplier).filter(Supplier.supplier_id == supplier_id, Supplier.is_active == True).first()
        if not sup:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Supplier with ID {supplier_id} not found.")
    if import_file_id is not None:
        imp = db.query(ImportFile).filter(ImportFile.import_file_id == import_file_id, ImportFile.is_active == True).first()
        if not imp:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Import file with ID {import_file_id} not found.")


def create_certificate_record_service(
    db: Session, payload: CertificateRecordCreate, user_name: Optional[str] = None
) -> CertificateRecordResponse:
    _validate_certificate_links(
        db,
        company_id=payload.company_id,
        supplier_id=payload.supplier_id,
        import_file_id=payload.import_file_id,
    )
    record = create_certificate_record(db, payload.model_dump(), created_by=user_name)
    return _build_record_response(record)


def update_certificate_record_service(
    db: Session, record_id: int, payload: CertificateRecordUpdate, user_name: Optional[str] = None
) -> CertificateRecordResponse:
    record = get_certificate_record(db, record_id)
    if not record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Certificate record {record_id} not found.")
    data = payload.model_dump(exclude_unset=True)
    expected_version = data.pop("version", None)
    _validate_certificate_links(
        db,
        company_id=data.get("company_id"),
        supplier_id=data.get("supplier_id"),
        import_file_id=data.get("import_file_id"),
    )
    verify_and_bump_version_or_409(record, expected_version=expected_version, db=db)
    updated = update_certificate_record(db, record, data, updated_by=user_name)
    return _build_record_response(updated)


def delete_certificate_record_service(
    db: Session,
    record_id: int,
    user_name: Optional[str] = None,
    expected_version: Optional[int] = None,
) -> Dict[str, Any]:
    record = get_certificate_record(db, record_id)
    if not record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Certificate record {record_id} not found.")
    verify_and_bump_version_or_409(record, expected_version=expected_version, db=db)
    soft_delete_certificate_record(db, record, updated_by=user_name)
    return {"deleted": True, "id": record_id}


def _make_unified_item(
    *,
    uid: str,
    source_table: str,
    source_id: int,
    certificate_type: str,
    title: str,
    holder_type: str,
    holder_name: str,
    certificate_number: Optional[str] = None,
    issuing_body: Optional[str] = None,
    company_id: Optional[int] = None,
    supplier_id: Optional[int] = None,
    import_file_id: Optional[int] = None,
    import_file_code: Optional[str] = None,
    issue_date: Optional[date] = None,
    expiry_date: Optional[date] = None,
    source_status: Optional[str] = None,
    document_url: Optional[str] = None,
    notes: Optional[str] = None,
    record_id: Optional[int] = None,
    is_editable: bool = False,
) -> UnifiedCertificateItem:
    days_remaining, expiry_status = compute_expiry_status(expiry_date)
    return UnifiedCertificateItem(
        uid=uid,
        source_table=source_table,
        source_id=source_id,
        record_id=record_id,
        certificate_type=certificate_type,
        certificate_number=certificate_number,
        title=title,
        issuing_body=issuing_body,
        holder_type=holder_type,
        holder_name=holder_name,
        company_id=company_id,
        supplier_id=supplier_id,
        import_file_id=import_file_id,
        import_file_code=import_file_code,
        issue_date=issue_date,
        expiry_date=expiry_date,
        days_remaining=days_remaining,
        expiry_status=expiry_status,
        source_status=source_status,
        document_url=document_url,
        notes=notes,
        is_editable=is_editable,
    )


def get_unified_certificates_center_service(
    db: Session,
    *,
    certificate_type: Optional[str] = None,
    expiry_status: Optional[str] = None,
    holder_type: Optional[str] = None,
    search: Optional[str] = None,
) -> UnifiedCertificatesCenterResponse:
    """
    Aggregate all certificates across CertificateRecord, CompanyCertifications, ImportCompany,
    Supplier, CompanyGoeicRegistration, COO/EUR.1 sessions, and Inspection sessions.
    """
    from modules.goeic.model import CompanyGoeicRegistration
    from modules.import_documentation.model import (
        CertificateOfOriginReviewSession,
        InspectionCertificateReviewSession,
    )

    companies_by_id: Dict[int, ImportCompany] = {
        c.company_id: c
        for c in db.query(ImportCompany).filter(ImportCompany.is_active == True).all()
    }
    suppliers_by_id: Dict[int, Supplier] = {
        s.supplier_id: s
        for s in db.query(Supplier).filter(Supplier.is_active == True).all()
    }
    files_by_id: Dict[int, ImportFile] = {
        f.import_file_id: f
        for f in db.query(ImportFile).filter(ImportFile.is_active == True).all()
    }

    items: List[UnifiedCertificateItem] = []

    # 1. Dedicated CertificateRecord entries (ILAC, COO, EUR1, ISO, GOEIC_DECREE_43, WHITE_LIST, ...)
    for rec in list_certificate_records(db):
        company = companies_by_id.get(rec.company_id) if rec.company_id else None
        supplier = suppliers_by_id.get(rec.supplier_id) if rec.supplier_id else None
        imp_file = files_by_id.get(rec.import_file_id) if rec.import_file_id else None
        holder_name = (
            (company.importer_name if company else None)
            or (supplier.company_name if supplier else None)
            or (imp_file.import_file_code if imp_file else None)
            or rec.certificate_code
        )
        items.append(
            _make_unified_item(
                uid=f"rec:{rec.id}",
                source_table="certificate_records",
                source_id=rec.id,
                record_id=rec.id,
                certificate_type=rec.certificate_type,
                certificate_number=rec.certificate_number,
                title=rec.title or f"{rec.certificate_type} ({rec.certificate_number})",
                issuing_body=rec.issuing_body,
                holder_type=rec.holder_type,
                holder_name=holder_name,
                company_id=rec.company_id,
                supplier_id=rec.supplier_id,
                import_file_id=rec.import_file_id,
                import_file_code=imp_file.import_file_code if imp_file else None,
                issue_date=rec.issue_date,
                expiry_date=rec.expiry_date,
                source_status="ACTIVE",
                document_url=rec.document_url,
                notes=rec.notes,
                is_editable=True,
            )
        )

    # 2. CompanyCertifications (ISO 9001, WIPO, EUIPO, Global Brand)
    covered_company_types: set[Tuple[int, str]] = set()
    company_certs_by_company: Dict[int, CompanyCertifications] = {}
    for cc in db.query(CompanyCertifications).all():
        company = companies_by_id.get(cc.company_id)
        if not company:
            continue
        company_certs_by_company[cc.company_id] = cc
        cert_specs = [
            (cc.iso_is_active, "ISO", cc.iso_cert_number, "ISO 9001 Quality Management", cc.iso_issuing_body, cc.iso_issue_date, cc.iso_expiry_date, cc.iso_document_url),
            (cc.wipo_is_active, "WIPO", cc.wipo_reg_no, "WIPO Madrid Trademark", "WIPO", None, cc.wipo_expiry_date, cc.wipo_document_url),
            (cc.euipo_is_active, "EUIPO", cc.euipo_reg_no, "EUIPO Trademark", "EUIPO", None, cc.euipo_expiry_date, cc.euipo_document_url),
            (cc.global_brand_is_active, "GLOBAL_BRAND", cc.global_brand_ref, "Global Brand Database", "WIPO Global Brand", None, cc.brand_expiry_date, cc.brand_document_url),
        ]
        for active, c_type, c_num, title, body, iss_dt, exp_dt, doc_url in cert_specs:
            if not active:
                continue
            covered_company_types.add((cc.company_id, c_type))
            items.append(
                _make_unified_item(
                    uid=f"company_cert:{cc.id}:{c_type}",
                    source_table="company_certifications",
                    source_id=cc.id,
                    certificate_type=c_type,
                    certificate_number=c_num,
                    title=title,
                    issuing_body=body,
                    holder_type="COMPANY",
                    holder_name=company.importer_name,
                    company_id=company.company_id,
                    issue_date=iss_dt,
                    expiry_date=exp_dt,
                    source_status="ACTIVE",
                    document_url=doc_url,
                )
            )

    # 3. ImportCompany master compliance certificates (Decree 43, White List, ISO, trademarks fallback)
    for company in companies_by_id.values():
        cid = company.company_id
        if company.registered_decree_43 or company.decree_43_expiry is not None:
            items.append(
                _make_unified_item(
                    uid=f"company:{cid}:GOEIC_DECREE_43",
                    source_table="import_companies",
                    source_id=cid,
                    certificate_type="GOEIC_DECREE_43",
                    certificate_number=company.importer_id,
                    title="GOEIC Decree 43 Registration",
                    issuing_body="GOEIC",
                    holder_type="COMPANY",
                    holder_name=company.importer_name,
                    company_id=cid,
                    expiry_date=company.decree_43_expiry,
                    source_status="ACTIVE" if company.registered_decree_43 else "INACTIVE",
                )
            )
        if company.white_list_registered or company.white_list_expiry is not None:
            items.append(
                _make_unified_item(
                    uid=f"company:{cid}:WHITE_LIST",
                    source_table="import_companies",
                    source_id=cid,
                    certificate_type="WHITE_LIST",
                    certificate_number=company.importer_id,
                    title="GOEIC White List 770",
                    issuing_body="GOEIC",
                    holder_type="COMPANY",
                    holder_name=company.importer_name,
                    company_id=cid,
                    expiry_date=company.white_list_expiry,
                    source_status="ACTIVE" if company.white_list_registered else "INACTIVE",
                )
            )
        if (cid, "ISO") not in covered_company_types and (
            company.has_iso_9001 or company.has_iso or company.iso_9001_expiry is not None or company.iso_expiry is not None
        ):
            items.append(
                _make_unified_item(
                    uid=f"company:{cid}:ISO",
                    source_table="import_companies",
                    source_id=cid,
                    certificate_type="ISO",
                    certificate_number=company.iso_9001_number,
                    title="ISO 9001 Certificate",
                    issuing_body="ISO Accredited Body",
                    holder_type="COMPANY",
                    holder_name=company.importer_name,
                    company_id=cid,
                    expiry_date=company.iso_9001_expiry or company.iso_expiry,
                    source_status="ACTIVE" if (company.has_iso_9001 or company.has_iso) else "INACTIVE",
                )
            )

    # 4. Supplier certificates (Decree 43, White List, ISO, WIPO, EUIPO, Global Brand)
    for sup in suppliers_by_id.values():
        sid = sup.supplier_id
        sup_specs = [
            (sup.registered_decree_43 or sup.decree_43_expiry is not None, "GOEIC_DECREE_43", sup.foreign_exporter_id, "Supplier Decree 43 Registration", "GOEIC", sup.decree_43_expiry),
            (sup.white_list_registered or sup.white_list_expiry is not None, "WHITE_LIST", sup.foreign_exporter_id, "Supplier White List 770", "GOEIC", sup.white_list_expiry),
            (sup.has_iso_9001 or sup.has_iso or sup.iso_9001_expiry is not None or sup.iso_expiry is not None, "ISO", sup.iso_9001_number, "Supplier ISO 9001 Certificate", "ISO Accredited Body", sup.iso_9001_expiry or sup.iso_expiry),
            (sup.has_wipo or sup.wipo_expiry is not None, "WIPO", sup.wipo_number, "Supplier WIPO Trademark", "WIPO", sup.wipo_expiry),
            (sup.has_euipo or sup.euipo_expiry is not None, "EUIPO", sup.euipo_number, "Supplier EUIPO Trademark", "EUIPO", sup.euipo_expiry),
            (sup.has_global_brand or sup.global_brand_expiry is not None, "GLOBAL_BRAND", sup.global_brand_number, "Supplier Global Brand Registration", "WIPO Global Brand", sup.global_brand_expiry),
        ]
        for present, c_type, c_num, title, body, exp_dt in sup_specs:
            if not present:
                continue
            items.append(
                _make_unified_item(
                    uid=f"supplier:{sid}:{c_type}",
                    source_table="suppliers",
                    source_id=sid,
                    certificate_type=c_type,
                    certificate_number=c_num,
                    title=title,
                    issuing_body=body,
                    holder_type="SUPPLIER",
                    holder_name=sup.company_name,
                    supplier_id=sid,
                    expiry_date=exp_dt,
                    source_status="ACTIVE",
                )
            )

    # 5. CompanyGoeicRegistration (GOEIC Decree 43 / White List 770)
    goeic_rows = (
        db.query(CompanyGoeicRegistration)
        .filter(CompanyGoeicRegistration.is_active == True, CompanyGoeicRegistration.status != "NOT_REQUIRED")
        .all()
    )
    for reg in goeic_rows:
        company = companies_by_id.get(reg.company_id)
        if not company:
            continue
        c_type = "WHITE_LIST" if reg.registration_type == "WHITE_LIST_770" else "GOEIC_DECREE_43"
        eff_exp, _ = get_effective_decree_43_expiry(company_certs_by_company.get(reg.company_id))
        fallback_exp = company.white_list_expiry if c_type == "WHITE_LIST" else company.decree_43_expiry
        items.append(
            _make_unified_item(
                uid=f"goeic:{reg.id}",
                source_table="company_goeic_registrations",
                source_id=reg.id,
                certificate_type=c_type,
                certificate_number=reg.decree_number or reg.list_number,
                title=f"GOEIC {reg.registration_type}",
                issuing_body="GOEIC",
                holder_type="COMPANY",
                holder_name=company.importer_name,
                company_id=reg.company_id,
                issue_date=reg.issue_date,
                expiry_date=eff_exp or fallback_exp,
                source_status=reg.status,
                document_url=reg.decree_pdf_url,
                notes=reg.notes,
            )
        )

    # 6. CertificateOfOriginReviewSession (COO / EUR.1)
    coo_rows = (
        db.query(CertificateOfOriginReviewSession)
        .filter(CertificateOfOriginReviewSession.is_active == True)
        .all()
    )
    for coo in coo_rows:
        imp_file = files_by_id.get(coo.import_file_id) if coo.import_file_id else None
        cert_type = "EUR1" if "EUR.1" in (coo.certificate_type or "").upper() else "COO"
        items.append(
            _make_unified_item(
                uid=f"coo_review:{coo.coo_review_id}",
                source_table="certificate_of_origin_review_sessions",
                source_id=coo.coo_review_id,
                certificate_type=cert_type,
                certificate_number=coo.certificate_number,
                title=f"{coo.certificate_type} — {coo.country_of_origin}",
                issuing_body=coo.certifying_authority_place or coo.country_of_origin,
                holder_type="SHIPMENT",
                holder_name=coo.exporter_name or coo.importer_name,
                import_file_id=coo.import_file_id,
                import_file_code=imp_file.import_file_code if imp_file else None,
                issue_date=coo.certification_date or coo.invoice_date,
                expiry_date=None,
                source_status=coo.status,
            )
        )

    # 7. InspectionCertificateReviewSession (ILAC / GOEIC Pre-Shipment Inspection)
    insp_rows = (
        db.query(InspectionCertificateReviewSession)
        .filter(
            InspectionCertificateReviewSession.is_active == True,
            InspectionCertificateReviewSession.status != "Waived_Not_Required",
        )
        .all()
    )
    for insp in insp_rows:
        imp_file = files_by_id.get(insp.import_file_id) if insp.import_file_id else None
        combined = f"{insp.inspection_type or ''} {insp.inspection_agency or ''} {insp.standard_specification or ''}".lower()
        cert_type = "ILAC" if "ilac" in combined else "GOEIC_DECREE_43"
        items.append(
            _make_unified_item(
                uid=f"insp_review:{insp.inspection_review_id}",
                source_table="inspection_certificate_review_sessions",
                source_id=insp.inspection_review_id,
                certificate_type=cert_type,
                certificate_number=insp.certificate_number,
                title=f"{insp.inspection_type} ({insp.inspection_agency})",
                issuing_body=insp.inspection_agency,
                holder_type="SHIPMENT",
                holder_name=(imp_file.supplier_name if imp_file and imp_file.supplier_name else None)
                or (imp_file.import_file_code if imp_file else None)
                or insp.regulatory_authority,
                import_file_id=insp.import_file_id,
                import_file_code=imp_file.import_file_code if imp_file else None,
                issue_date=insp.issue_date,
                expiry_date=insp.expiry_date,
                source_status=insp.status,
            )
        )

    # Summary computed over full aggregated list before filtering
    by_type: Dict[str, int] = {}
    valid_count = 0
    expiring_soon_count = 0
    expired_count = 0
    no_expiry_count = 0
    for itm in items:
        by_type[itm.certificate_type] = by_type.get(itm.certificate_type, 0) + 1
        if itm.expiry_status == "VALID":
            valid_count += 1
        elif itm.expiry_status == "EXPIRING_SOON":
            expiring_soon_count += 1
        elif itm.expiry_status == "EXPIRED":
            expired_count += 1
        else:
            no_expiry_count += 1

    summary = UnifiedCertificatesSummary(
        total_count=len(items),
        valid_count=valid_count,
        expiring_soon_count=expiring_soon_count,
        expired_count=expired_count,
        no_expiry_count=no_expiry_count,
        by_type=by_type,
    )

    # Apply filters
    filtered = items
    if certificate_type and certificate_type.upper() != "ALL":
        norm_type = certificate_type.strip().upper()
        filtered = [i for i in filtered if i.certificate_type == norm_type]
    if expiry_status and expiry_status.upper() != "ALL":
        norm_status = expiry_status.strip().upper()
        filtered = [i for i in filtered if i.expiry_status == norm_status]
    if holder_type and holder_type.upper() != "ALL":
        norm_holder = holder_type.strip().upper()
        filtered = [i for i in filtered if i.holder_type == norm_holder]
    if search and search.strip():
        q = search.strip().lower()
        filtered = [
            i for i in filtered
            if q in (i.certificate_number or "").lower()
            or q in (i.title or "").lower()
            or q in (i.holder_name or "").lower()
            or q in (i.issuing_body or "").lower()
            or q in (i.import_file_code or "").lower()
            or q in (i.certificate_type or "").lower()
        ]

    status_rank = {"EXPIRED": 0, "EXPIRING_SOON": 1, "VALID": 2, "NO_EXPIRY": 3}
    filtered.sort(
        key=lambda i: (
            status_rank.get(i.expiry_status, 9),
            i.days_remaining if i.days_remaining is not None else 999999,
            i.title.lower(),
        )
    )

    return UnifiedCertificatesCenterResponse(summary=summary, items=filtered)
