"""
Database Repository for Import Documentation & ACI (Phase 3 - BP-014 to BP-019)

Rules (Phase 3a, DOC-07 / DOC-08 / DOC-10 / DOC-22):
- Lookups and updates by id see ACTIVE rows only and return ``None`` / ``False`` when the row is missing or
  soft-deleted; the service turns that into a 404 (``validators.not_found``). Nothing here raises ``ValueError``.
- ``update_*`` never touches ``is_active``: restoring is explicit (``restore_acid_session``,
  ``reactivate_po_reconciliation_session``).
- Business codes come from ``sequence_generator.next_yearly_code`` (max numeric suffix of the year + 1; non-digit
  suffixes such as ``-v2`` are ignored). The unique constraint on each code column stays the final guard.
- ``commit=False`` flushes only, so a service can save several rows in one transaction.
"""

from datetime import datetime, date, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Union

from sqlalchemy import or_
from sqlalchemy.orm import Session

from modules.common.sequence_generator import next_yearly_code
from modules.common.validators import not_null_columns
from modules.import_documentation.validators import acid_flags
from modules.import_documentation.model import (
    AcidRegistrationSession,
    BankingDocumentSession,
    ShipmentDocumentItem,
    ShipmentDocumentVersion,
    CustomsDeclarationDraft,
    DraftBLReviewSession,
    CertificateOfOriginReviewSession,
    InspectionCertificateReviewSession,
    POPackingReconciliationSession,
    InvoiceBLMatchSession,
)
from modules.import_documentation.schemas import (
    AcidRegistrationCreate,
    AcidRegistrationUpdate,
    BankingDocumentCreate,
    BankingDocumentUpdate,
    ShipmentDocumentCreate,
    ShipmentDocumentUpdate,
    CustomsDeclarationCreate,
    POReconciliationSessionCreate,
    POReconciliationSessionUpdate,
    InvoiceBLMatchSessionCreate,
    InvoiceBLMatchSessionUpdate,
    DraftBLReviewCreate,
    DraftBLReviewUpdate,
    CertificateOfOriginReviewCreate,
    CertificateOfOriginReviewUpdate,
    InspectionCertificateReviewCreate,
    InspectionCertificateReviewUpdate,
)
from modules.purchase_orders.model import PurchaseOrder

# ACID validity used when the request carries no expiry date (same default as the ACID tracker, DOC-15/DOC-21).
ACID_DEFAULT_VALIDITY_DAYS = 90
ACID_PLACEHOLDER_NUMBERS = frozenset({"PENDING", "REQUESTED", "DRAFT", ""})


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _save(db: Session, item, commit: bool):
    """Commit + refresh, or flush only (``commit=False``) so the caller owns the transaction."""
    if commit:
        db.commit()
        db.refresh(item)
    else:
        db.flush()
    return item


def _apply(item, data: dict) -> None:
    for field, value in data.items():
        setattr(item, field, value)


def _active_by_id(db: Session, model, id_column, entity_id: int):
    return db.query(model).filter(id_column == entity_id, model.is_active == True).first()


def _soft_delete(db: Session, item) -> bool:
    if item is None:
        return False
    item.is_active = False
    item.updated_at = _now()
    db.flush()
    return True


# --- ACID REPOSITORY (BP-014) ---
def generate_acid_code(db: Session) -> str:
    return next_yearly_code(db, AcidRegistrationSession.acid_code, "ACID", pad=3)


def create_acid_session(
    db: Session, schema: AcidRegistrationCreate, commit: bool = True, user: Optional[str] = None
) -> AcidRegistrationSession:
    code = generate_acid_code(db)
    # NOT NULL in schema (acid_registration_sessions.requested_date); keep safe fallback until migration allows NULL.
    req_date = schema.requested_date or date.today()
    gen_date = schema.generated_date
    from modules.common.acid_rules import is_valid_issued_acid, normalize_acid_value
    acid_number = normalize_acid_value(schema.acid_number) or "PENDING"
    # expiry_date is NOT NULL: without an explicit expiry use issue (or request) date + the default validity,
    # never "today" (which made every new session show EXPIRED at once).
    exp_date = schema.expiry_date or ((gen_date or req_date) + timedelta(days=ACID_DEFAULT_VALIDITY_DAYS))
    is_placeholder = acid_number.upper() in ACID_PLACEHOLDER_NUMBERS
    imp_m, exp_m, inv_m, port_m, has_disc = acid_flags(schema.discrepancies_data)
    is_issued_acid = (not is_placeholder) and is_valid_issued_acid(acid_number)
    # 1B-09: Never auto-set Verified / Discrepancy_Accepted without explicit human review.
    initial_status = "Generated" if (is_issued_acid and gen_date) else "Requested"

    db_item = AcidRegistrationSession(
        acid_code=code,
        acid_number=acid_number,
        import_file_id=schema.import_file_id,
        po_id=schema.po_id,
        po_number=schema.po_number,
        po_date=schema.po_date,
        importer_id=schema.importer_id,
        importer_name=schema.importer_name,
        importer_tax_id=schema.importer_tax_id,
        importer_address=schema.importer_address,
        supplier_id=schema.supplier_id,
        exporter_name=schema.exporter_name,
        exporter_reg_type=schema.exporter_reg_type or "VAT Number",
        exporter_reg_id=schema.exporter_reg_id,
        exporter_country=schema.exporter_country,
        exporter_country_code=schema.exporter_country_code,
        exporter_address=schema.exporter_address,
        exporter_phone=schema.exporter_phone,
        cargox_id=schema.cargox_id,
        proforma_invoice_no=schema.proforma_invoice_no,
        proforma_invoice_date=schema.proforma_invoice_date,
        invoice_date=schema.invoice_date,
        invoice_type=schema.invoice_type or "Proforma Invoice",
        invoice_attachment_name=schema.invoice_attachment_name,
        pol_name=schema.pol_name,
        pod_name=schema.pod_name,
        customs_broker_id=schema.customs_broker_id,
        customs_broker_name=schema.customs_broker_name,
        customs_broker_phone=schema.customs_broker_phone,
        requested_date=req_date,
        generated_date=gen_date,
        expiry_date=exp_date,
        raw_nafeza_text=schema.raw_nafeza_text,
        requested_data=schema.requested_data,
        generated_data=schema.generated_data,
        discrepancies_data=schema.discrepancies_data,
        discrepancy_override_reason=schema.discrepancy_override_reason,
        is_importer_matched=imp_m,
        is_exporter_matched=exp_m,
        is_invoice_matched=inv_m,
        is_ports_matched=port_m,
        has_discrepancies=has_disc,
        verification_notes=schema.verification_notes,
        status=initial_status,
        created_by=user,
        updated_by=user,
        is_active=True,
    )
    db.add(db_item)
    return _save(db, db_item, commit)


def get_acid_session_by_id(db: Session, acid_id: int, include_inactive: bool = False) -> AcidRegistrationSession | None:
    query = db.query(AcidRegistrationSession).filter(AcidRegistrationSession.acid_id == acid_id)
    if not include_inactive:
        query = query.filter(AcidRegistrationSession.is_active == True)
    return query.first()


def get_acid_session_active(db: Session, acid_id: int) -> AcidRegistrationSession | None:
    return get_acid_session_by_id(db, acid_id)


def get_acid_session_by_file_id(db: Session, import_file_id: int, include_inactive: bool = False) -> AcidRegistrationSession | None:
    query = db.query(AcidRegistrationSession).filter(AcidRegistrationSession.import_file_id == import_file_id)
    if not include_inactive:
        query = query.filter(AcidRegistrationSession.is_active == True)
    return query.first()


def restore_acid_session(db: Session, acid_id: int) -> AcidRegistrationSession | None:
    item = get_acid_session_by_id(db, acid_id, include_inactive=True)
    if not item:
        return None
    item.is_active = True
    item.updated_at = _now()
    db.flush()
    return item


def get_all_acid_sessions(
    db: Session,
    include_inactive: bool = False,
    search: str | None = None,
    import_file_id: int | None = None,
    status: str | None = None,
    skip: int = 0,
    limit: int | None = None,
    return_total: bool = False,
) -> list[AcidRegistrationSession] | tuple[list[AcidRegistrationSession], int]:
    query = db.query(AcidRegistrationSession)
    if not include_inactive:
        query = query.filter(AcidRegistrationSession.is_active == True)

    if import_file_id:
        query = query.filter(AcidRegistrationSession.import_file_id == import_file_id)

    if status and status != "All":
        query = query.filter(AcidRegistrationSession.status == status)

    if search:
        p = f"%{search}%"
        query = query.filter(
            AcidRegistrationSession.acid_code.ilike(p)
            | AcidRegistrationSession.acid_number.ilike(p)
            | AcidRegistrationSession.importer_name.ilike(p)
            | AcidRegistrationSession.exporter_name.ilike(p)
        )

    total = query.order_by(None).count() if return_total else 0
    query = query.order_by(AcidRegistrationSession.acid_id.desc())
    if skip:
        query = query.offset(skip)
    if limit is not None:
        query = query.limit(limit)
    items = query.all()
    if return_total:
        return items, total
    return items


_SERVER_OWNED_ACID_FIELDS = frozenset({
    "status",
    "is_importer_matched",
    "is_exporter_matched",
    "is_invoice_matched",
    "is_ports_matched",
    "has_discrepancies",
    "version",
})


def update_acid_session(
    db: Session,
    db_item: AcidRegistrationSession,
    schema: Union[AcidRegistrationUpdate, Dict[str, Any]],
    commit: bool = True,
    user: Optional[str] = None,
) -> AcidRegistrationSession:
    """``db_item`` must be an active row loaded by the service (``get_acid_session_active``)."""
    data = schema.copy() if isinstance(schema, dict) else schema.model_dump(exclude_unset=True)
    for field in _SERVER_OWNED_ACID_FIELDS:
        data.pop(field, None)
    if "acid_number" in data and data["acid_number"] is not None:
        from modules.common.acid_rules import normalize_acid_value
        norm_acid = normalize_acid_value(data["acid_number"])
        if norm_acid:
            data["acid_number"] = norm_acid
        elif db_item.acid_number:
            data.pop("acid_number", None)
        else:
            data["acid_number"] = "PENDING"
    # Defense-in-depth: do not overwrite NOT NULL fields with None
    if "expiry_date" in data and data["expiry_date"] is None:
        if db_item.expiry_date is not None:
            data.pop("expiry_date", None)
        else:
            base = data.get("generated_date") or db_item.generated_date or data.get("requested_date") or db_item.requested_date or date.today()
            if isinstance(base, datetime):
                base = base.date()
            data["expiry_date"] = base + timedelta(days=ACID_DEFAULT_VALIDITY_DAYS)
    if "requested_date" in data and data["requested_date"] is None:
        if db_item.requested_date is not None:
            data.pop("requested_date", None)
        else:
            data["requested_date"] = date.today()
    _apply(db_item, data)
    if db_item.expiry_date is None:
        base = db_item.generated_date or db_item.requested_date or date.today()
        if isinstance(base, datetime):
            base = base.date()
        db_item.expiry_date = base + timedelta(days=ACID_DEFAULT_VALIDITY_DAYS)
    if db_item.requested_date is None:
        db_item.requested_date = date.today()
    db_item.updated_at = _now()
    if user is not None:
        db_item.updated_by = user
    return _save(db, db_item, commit)


def soft_delete_acid_session(db: Session, acid_id: int) -> bool:
    return _soft_delete(db, get_acid_session_by_id(db, acid_id))


# --- BANKING DOCUMENTS REPOSITORY (BP-015) ---
def generate_bank_doc_code(db: Session) -> str:
    return next_yearly_code(db, BankingDocumentSession.bank_doc_code, "FORM4", pad=3)


def create_banking_document(
    db: Session, schema: BankingDocumentCreate, commit: bool = True, user: Optional[str] = None
) -> BankingDocumentSession:
    code = generate_bank_doc_code(db)
    req_date = schema.request_date or schema.issue_date or date.today()
    iss_date = schema.issue_date or req_date
    rec_date = schema.received_date
    exec_days = schema.execution_days or 0
    if rec_date and req_date:
        exec_days = max(0, (rec_date - req_date).days)

    ref_num = (schema.doc_reference_number or "PENDING").strip()
    initial_status = "Received" if rec_date or (ref_num and ref_num.upper() != "PENDING") else "Requested"

    db_item = BankingDocumentSession(
        bank_doc_code=code,
        doc_type=schema.doc_type,
        import_file_id=schema.import_file_id,
        po_id=schema.po_id,
        bank_id=schema.bank_id,
        bank_name=schema.bank_name,
        doc_reference_number=ref_num,
        amount=schema.amount,
        currency_code=schema.currency_code,
        request_date=req_date,
        received_date=rec_date,
        execution_days=exec_days,
        issue_date=iss_date,
        expiry_date=schema.expiry_date,
        status=initial_status,
        notes=schema.notes,
        tax_coding_sheet_status=schema.tax_coding_sheet_status or "NOT_STARTED",
        tax_coding_sheet_file_url=schema.tax_coding_sheet_file_url,
        tax_coding_pulled_date=schema.tax_coding_pulled_date,
        tax_coding_broker_id=schema.tax_coding_broker_id,
        tax_coding_broker_name=schema.tax_coding_broker_name,
        tax_coding_uploaded_date=schema.tax_coding_uploaded_date,
        tax_coding_accountant_name=schema.tax_coding_accountant_name,
        items_pulled_verified=schema.items_pulled_verified or False,
        items_pulled_date=schema.items_pulled_date,
        items_count_total=schema.items_count_total or 0,
        items_count_coded=schema.items_count_coded or 0,
        regulatory_bodies_detected=schema.regulatory_bodies_detected or [],
        nafeza_bank_link_status=schema.nafeza_bank_link_status or "PENDING",
        nafeza_bank_link_date=schema.nafeza_bank_link_date,
        nafeza_linked_bank_id=schema.nafeza_linked_bank_id,
        nafeza_linked_bank_name=schema.nafeza_linked_bank_name,
        swift_executing_bank_id=schema.swift_executing_bank_id,
        swift_executing_bank_name=schema.swift_executing_bank_name,
        swift_reference_no=schema.swift_reference_no,
        is_bank_matching_swift=schema.is_bank_matching_swift if schema.is_bank_matching_swift is not None else True,
        created_by=user,
        updated_by=user,
        is_active=True,
    )
    db.add(db_item)
    return _save(db, db_item, commit)


def get_banking_document_by_id(db: Session, bank_doc_id: int) -> BankingDocumentSession | None:
    return _active_by_id(db, BankingDocumentSession, BankingDocumentSession.bank_doc_id, bank_doc_id)


get_banking_document_active = get_banking_document_by_id


def update_banking_document(
    db: Session,
    db_item: BankingDocumentSession,
    schema: BankingDocumentUpdate,
    commit: bool = True,
    user: Optional[str] = None,
) -> BankingDocumentSession:
    """Sent fields are applied as-is; an explicit ``null`` clears a nullable column and is ignored for a
    NOT NULL one (DOC-25)."""
    required = not_null_columns(BankingDocumentSession)
    for field, value in schema.model_dump(exclude_unset=True).items():
        if field == "version" or not hasattr(db_item, field) or (value is None and field in required):
            continue
        setattr(db_item, field, value)

    # Recalculate execution days if dates changed
    if db_item.received_date and db_item.request_date:
        db_item.execution_days = max(0, (db_item.received_date - db_item.request_date).days)
        if (
            db_item.doc_reference_number
            and str(db_item.doc_reference_number).strip()
            and str(db_item.doc_reference_number).strip().upper() != "PENDING"
        ):
            db_item.status = "Received"

    db_item.updated_at = _now()
    if user is not None:
        db_item.updated_by = user
    return _save(db, db_item, commit)


def delete_banking_document(db: Session, db_item: BankingDocumentSession) -> bool:
    return _soft_delete(db, db_item if db_item is not None and db_item.is_active else None)


def get_all_banking_documents(
    db: Session,
    import_file_id: int | None = None,
    skip: int = 0,
    limit: int | None = None,
    return_total: bool = False,
) -> list[BankingDocumentSession] | tuple[list[BankingDocumentSession], int]:
    query = db.query(BankingDocumentSession).filter(BankingDocumentSession.is_active == True)
    if import_file_id:
        query = query.filter(BankingDocumentSession.import_file_id == import_file_id)
    total = query.order_by(None).count() if return_total else 0
    query = query.order_by(BankingDocumentSession.bank_doc_id.desc())
    if skip:
        query = query.offset(skip)
    if limit is not None:
        query = query.limit(limit)
    items = query.all()
    if return_total:
        return items, total
    return items


# --- SHIPMENT DOCUMENT ITEMS REPOSITORY (BP-016 to BP-018) ---
def generate_shipment_doc_code(db: Session) -> str:
    return next_yearly_code(db, ShipmentDocumentItem.document_code, "DOC", pad=3)


def create_shipment_document(
    db: Session, schema: ShipmentDocumentCreate, commit: bool = True, user: Optional[str] = None
) -> ShipmentDocumentItem:
    code = generate_shipment_doc_code(db)
    # NOT NULL in schema (shipment_document_items.issue_date); keep safe fallback until migration allows NULL.
    iss_date = schema.issue_date or date.today()
    # Nullable in schema: do NOT fabricate today's date when received_date is absent.
    rec_date = schema.received_date

    db_item = ShipmentDocumentItem(
        document_code=code,
        import_file_id=schema.import_file_id,
        po_id=schema.po_id,
        doc_name=schema.doc_name,
        doc_number=schema.doc_number,
        issue_date=iss_date,
        received_date=rec_date,
        status="Draft",
        is_cargox_uploaded=False,
        is_bl_endorsed=False,
        notes=schema.notes,
        created_by=user,
        updated_by=user,
        is_active=True,
    )
    db.add(db_item)
    return _save(db, db_item, commit)


def get_shipment_document_active(db: Session, doc_id: int) -> ShipmentDocumentItem | None:
    return _active_by_id(db, ShipmentDocumentItem, ShipmentDocumentItem.document_id, doc_id)


def get_all_shipment_documents(
    db: Session,
    import_file_id: int | None = None,
    skip: int = 0,
    limit: int | None = None,
    return_total: bool = False,
) -> list[ShipmentDocumentItem] | tuple[list[ShipmentDocumentItem], int]:
    query = db.query(ShipmentDocumentItem).filter(ShipmentDocumentItem.is_active == True)
    if import_file_id:
        query = query.filter(ShipmentDocumentItem.import_file_id == import_file_id)
    total = query.order_by(None).count() if return_total else 0
    query = query.order_by(ShipmentDocumentItem.document_id.desc())
    if skip:
        query = query.offset(skip)
    if limit is not None:
        query = query.limit(limit)
    items = query.all()
    if return_total:
        return items, total
    return items


def update_shipment_document(
    db: Session, doc_id: int, schema: ShipmentDocumentUpdate, commit: bool = True, user: Optional[str] = None
) -> ShipmentDocumentItem | None:
    item = get_shipment_document_active(db, doc_id)
    if not item:
        return None
    _apply(item, schema.model_dump(exclude_unset=True))
    item.updated_at = _now()
    if user is not None:
        item.updated_by = user
    return _save(db, item, commit)


# --- SHIPMENT DOCUMENT VERSIONING REPOSITORY (G-36) ---
def get_shipment_document_versions(
    db: Session, doc_id: int, include_inactive: bool = False
) -> List[ShipmentDocumentVersion]:
    query = db.query(ShipmentDocumentVersion).filter(ShipmentDocumentVersion.document_id == doc_id)
    if not include_inactive:
        query = query.filter(ShipmentDocumentVersion.is_active == True)
    return query.order_by(ShipmentDocumentVersion.version_number.desc(), ShipmentDocumentVersion.version_id.desc()).all()


def get_shipment_document_version_by_id(
    db: Session, doc_id: int, version_id: int, include_inactive: bool = False
) -> Optional[ShipmentDocumentVersion]:
    query = db.query(ShipmentDocumentVersion).filter(
        ShipmentDocumentVersion.document_id == doc_id,
        ShipmentDocumentVersion.version_id == version_id,
    )
    if not include_inactive:
        query = query.filter(ShipmentDocumentVersion.is_active == True)
    return query.first()


def get_next_shipment_document_version_number(db: Session, doc_id: int) -> int:
    latest = (
        db.query(ShipmentDocumentVersion.version_number)
        .filter(ShipmentDocumentVersion.document_id == doc_id)
        .order_by(ShipmentDocumentVersion.version_number.desc())
        .first()
    )
    return (int(latest[0]) + 1) if latest and latest[0] is not None else 1


def create_shipment_document_version(
    db: Session,
    *,
    document_id: int,
    version_number: int,
    file_name: str,
    file_path: str,
    file_size_bytes: int,
    content_type: Optional[str],
    sha256_hash: Optional[str],
    notes: Optional[str],
    uploaded_by: Optional[str],
    restored_from_version_id: Optional[int] = None,
    commit: bool = True,
) -> ShipmentDocumentVersion:
    db.query(ShipmentDocumentVersion).filter(
        ShipmentDocumentVersion.document_id == document_id,
        ShipmentDocumentVersion.is_current == True,
    ).update({ShipmentDocumentVersion.is_current: False}, synchronize_session=False)

    ver = ShipmentDocumentVersion(
        document_id=document_id,
        version_number=version_number,
        file_name=file_name,
        file_path=file_path,
        file_size_bytes=file_size_bytes,
        content_type=content_type,
        sha256_hash=sha256_hash,
        notes=notes,
        is_current=True,
        restored_from_version_id=restored_from_version_id,
        uploaded_by=uploaded_by,
        uploaded_at=_now(),
        is_active=True,
    )
    db.add(ver)
    return _save(db, ver, commit)


def set_current_shipment_document_version(
    db: Session, doc_id: int, target_version_id: int, commit: bool = True
) -> Optional[ShipmentDocumentVersion]:
    target = get_shipment_document_version_by_id(db, doc_id, target_version_id)
    if not target:
        return None
    db.query(ShipmentDocumentVersion).filter(
        ShipmentDocumentVersion.document_id == doc_id,
        ShipmentDocumentVersion.is_current == True,
    ).update({ShipmentDocumentVersion.is_current: False}, synchronize_session=False)
    target.is_current = True
    return _save(db, target, commit)


def get_document_versions_summary_map(
    db: Session, doc_ids: List[int]
) -> Dict[int, Dict[str, Any]]:
    """Batch-fetch {document_id: {count, current_version_number, current_file_name}} for active versions."""
    if not doc_ids:
        return {}
    rows = (
        db.query(ShipmentDocumentVersion)
        .filter(
            ShipmentDocumentVersion.document_id.in_(doc_ids),
            ShipmentDocumentVersion.is_active == True,
        )
        .order_by(ShipmentDocumentVersion.version_number.desc())
        .all()
    )
    summary: Dict[int, Dict[str, Any]] = {}
    for v in rows:
        entry = summary.setdefault(
            v.document_id,
            {"versions_count": 0, "current_version_number": None, "current_file_name": None},
        )
        entry["versions_count"] += 1
        if v.is_current and entry["current_version_number"] is None:
            entry["current_version_number"] = v.version_number
            entry["current_file_name"] = v.file_name
    return summary


# --- CUSTOMS DECLARATION 46 REPOSITORY (BP-019) ---
def generate_customs_declaration_code(db: Session) -> str:
    return next_yearly_code(db, CustomsDeclarationDraft.declaration_code, "DEC46", pad=3)


def create_customs_declaration(
    db: Session, schema: CustomsDeclarationCreate, commit: bool = True, user: Optional[str] = None
) -> CustomsDeclarationDraft:
    db_item = CustomsDeclarationDraft(
        declaration_code=generate_customs_declaration_code(db),
        import_file_id=schema.import_file_id,
        po_id=schema.po_id,
        acid_number=schema.acid_number,
        form4_number=schema.form4_number,
        bl_number=schema.bl_number,
        total_cif_val_egp=Decimal(str(schema.total_cif_val_egp)) if schema.total_cif_val_egp is not None else Decimal("0"),
        total_customs_duties_egp=Decimal(str(schema.total_customs_duties_egp)) if schema.total_customs_duties_egp is not None else Decimal("0"),
        total_vat_egp=Decimal(str(schema.total_vat_egp)) if schema.total_vat_egp is not None else Decimal("0"),
        declaration_status="Draft Prepared",
        created_by=user,
        updated_by=user,
        is_active=True,
    )
    db.add(db_item)
    return _save(db, db_item, commit)


def get_customs_declaration_active(db: Session, declaration_id: int) -> CustomsDeclarationDraft | None:
    return _active_by_id(db, CustomsDeclarationDraft, CustomsDeclarationDraft.declaration_id, declaration_id)


# --- PHASE 6: DRAFT BILL OF LADING (B/L) REPOSITORY ---
def generate_bl_review_code(db: Session) -> str:
    return next_yearly_code(db, DraftBLReviewSession.bl_review_code, "BL-REV", pad=4)


def get_draft_bl_reviews(
    db: Session,
    include_inactive: bool = False,
    import_file_id: int | None = None,
    status: str | None = None,
    search: str | None = None,
    is_draft: bool | None = None,
    skip: int = 0,
    limit: int | None = None,
    return_total: bool = False,
) -> list[DraftBLReviewSession] | tuple[list[DraftBLReviewSession], int]:
    query = db.query(DraftBLReviewSession)
    if not include_inactive:
        query = query.filter(DraftBLReviewSession.is_active == True)
    if import_file_id:
        query = query.filter(DraftBLReviewSession.import_file_id == import_file_id)
    if is_draft is not None:
        query = query.filter(DraftBLReviewSession.is_draft == is_draft)
    if status and status != "All":
        query = query.filter(DraftBLReviewSession.status == status)
    if search:
        s = f"%{search.strip()}%"
        query = query.filter(
            (DraftBLReviewSession.bl_review_code.ilike(s))
            | (DraftBLReviewSession.draft_bl_number.ilike(s))
            | (DraftBLReviewSession.shipping_line.ilike(s))
            | (DraftBLReviewSession.booking_no.ilike(s))
            | (DraftBLReviewSession.hbl_no.ilike(s))
            | (DraftBLReviewSession.mbl_no.ilike(s))
            | (DraftBLReviewSession.vessel_name.ilike(s))
        )
    total = query.order_by(None).count() if return_total else 0
    query = query.order_by(DraftBLReviewSession.bl_review_id.desc())
    if skip:
        query = query.offset(skip)
    if limit is not None:
        query = query.limit(limit)
    items = query.all()
    if return_total:
        return items, total
    return items


def get_draft_bl_review_by_id(db: Session, review_id: int, include_inactive: bool = False) -> DraftBLReviewSession | None:
    query = db.query(DraftBLReviewSession).filter(DraftBLReviewSession.bl_review_id == review_id)
    if not include_inactive:
        query = query.filter(DraftBLReviewSession.is_active == True)
    return query.first()


def get_draft_bl_review_active(db: Session, review_id: int) -> DraftBLReviewSession | None:
    return get_draft_bl_review_by_id(db, review_id)


def get_draft_bl_review_by_file_id(
    db: Session,
    import_file_id: int,
    include_inactive: bool = False,
    include_drafts: bool = True,
) -> DraftBLReviewSession | None:
    query = db.query(DraftBLReviewSession).filter(DraftBLReviewSession.import_file_id == import_file_id)
    if not include_inactive:
        query = query.filter(DraftBLReviewSession.is_active == True)
    if not include_drafts:
        query = query.filter(DraftBLReviewSession.is_draft == False)
    return query.order_by(DraftBLReviewSession.bl_review_id.desc()).first()


def get_draft_bl_root(db: Session, review: DraftBLReviewSession) -> DraftBLReviewSession:
    """First session of a version chain (follows ``parent_session_id``, active or not; cycle-safe)."""
    current, seen = review, {review.bl_review_id}
    while current.parent_session_id and current.parent_session_id not in seen:
        parent = get_draft_bl_review_by_id(db, current.parent_session_id, include_inactive=True)
        if parent is None:
            break
        seen.add(parent.bl_review_id)
        current = parent
    return current


def get_draft_bl_versions(db: Session, root_code: str, include_inactive: bool = True) -> List[DraftBLReviewSession]:
    """Every version of the chain whose root code is ``root_code`` (``root_code`` itself and ``root_code-vN``),
    ordered by ``version_number`` then id."""
    query = db.query(DraftBLReviewSession).filter(
        or_(
            DraftBLReviewSession.bl_review_code == root_code,
            DraftBLReviewSession.bl_review_code.like(f"{root_code}-v%"),
        )
    )
    if not include_inactive:
        query = query.filter(DraftBLReviewSession.is_active == True)
    return query.order_by(DraftBLReviewSession.version_number, DraftBLReviewSession.bl_review_id).all()


def create_draft_bl_review(
    db: Session, schema: DraftBLReviewCreate, commit: bool = True, user: Optional[str] = None
) -> DraftBLReviewSession:
    code = generate_bl_review_code(db)
    data = schema.model_dump(exclude_unset=True)
    data.pop("is_active", None)
    db_item = DraftBLReviewSession(
        bl_review_code=code,
        **data,
        created_by=user,
        updated_by=user,
        is_active=True,
    )
    db.add(db_item)
    return _save(db, db_item, commit)


def add_draft_bl_review(db: Session, item: DraftBLReviewSession, commit: bool = True) -> DraftBLReviewSession:
    """Persist a session built by the service (new draft versions)."""
    db.add(item)
    return _save(db, item, commit)


def update_draft_bl_review(
    db: Session, review_id: int, schema: DraftBLReviewUpdate, commit: bool = True, user: Optional[str] = None
) -> DraftBLReviewSession | None:
    item = get_draft_bl_review_active(db, review_id)
    if not item:
        return None
    _apply(item, schema.model_dump(exclude_unset=True))
    item.updated_at = _now()
    if user is not None:
        item.updated_by = user
    return _save(db, item, commit)


def delete_draft_bl_review(db: Session, review_id: int) -> bool:
    return _soft_delete(db, get_draft_bl_review_active(db, review_id))


# --- PHASE 6: CERTIFICATE OF ORIGIN (COO / EUR.1) REPOSITORY ---
def generate_coo_review_code(db: Session) -> str:
    return next_yearly_code(db, CertificateOfOriginReviewSession.coo_review_code, "COO", pad=4)


def get_coo_reviews(
    db: Session,
    include_inactive: bool = False,
    import_file_id: int | None = None,
    status: str | None = None,
    search: str | None = None,
    is_draft: bool | None = None,
    skip: int = 0,
    limit: int | None = None,
    return_total: bool = False,
) -> list[CertificateOfOriginReviewSession] | tuple[list[CertificateOfOriginReviewSession], int]:
    query = db.query(CertificateOfOriginReviewSession)
    if not include_inactive:
        query = query.filter(CertificateOfOriginReviewSession.is_active == True)
    if import_file_id:
        query = query.filter(CertificateOfOriginReviewSession.import_file_id == import_file_id)
    if is_draft is not None:
        query = query.filter(CertificateOfOriginReviewSession.is_draft == is_draft)
    if status and status != "All":
        query = query.filter(CertificateOfOriginReviewSession.status == status)
    if search:
        s = f"%{search.strip()}%"
        query = query.filter(
            (CertificateOfOriginReviewSession.coo_review_code.ilike(s))
            | (CertificateOfOriginReviewSession.certificate_number.ilike(s))
            | (CertificateOfOriginReviewSession.exporter_name.ilike(s))
            | (CertificateOfOriginReviewSession.importer_name.ilike(s))
            | (CertificateOfOriginReviewSession.invoice_number.ilike(s))
            | (CertificateOfOriginReviewSession.certificate_type.ilike(s))
        )
    total = query.order_by(None).count() if return_total else 0
    query = query.order_by(CertificateOfOriginReviewSession.coo_review_id.desc())
    if skip:
        query = query.offset(skip)
    if limit is not None:
        query = query.limit(limit)
    items = query.all()
    if return_total:
        return items, total
    return items


def get_coo_review_by_id(db: Session, review_id: int, include_inactive: bool = False) -> CertificateOfOriginReviewSession | None:
    query = db.query(CertificateOfOriginReviewSession).filter(CertificateOfOriginReviewSession.coo_review_id == review_id)
    if not include_inactive:
        query = query.filter(CertificateOfOriginReviewSession.is_active == True)
    return query.first()


def get_coo_review_active(db: Session, review_id: int) -> CertificateOfOriginReviewSession | None:
    return get_coo_review_by_id(db, review_id)


def get_coo_review_by_file_id(
    db: Session,
    import_file_id: int,
    include_inactive: bool = False,
    include_drafts: bool = True,
) -> CertificateOfOriginReviewSession | None:
    query = db.query(CertificateOfOriginReviewSession).filter(CertificateOfOriginReviewSession.import_file_id == import_file_id)
    if not include_inactive:
        query = query.filter(CertificateOfOriginReviewSession.is_active == True)
    if not include_drafts:
        query = query.filter(CertificateOfOriginReviewSession.is_draft == False)
    return query.order_by(CertificateOfOriginReviewSession.coo_review_id.desc()).first()


def create_coo_review(
    db: Session, schema: CertificateOfOriginReviewCreate, commit: bool = True, user: Optional[str] = None
) -> CertificateOfOriginReviewSession:
    code = generate_coo_review_code(db)
    data = schema.model_dump(exclude_unset=True)
    data.pop("is_active", None)
    data.pop("manager_override", None)
    db_item = CertificateOfOriginReviewSession(
        coo_review_code=code,
        **data,
        created_by=user,
        updated_by=user,
        is_active=True,
    )
    db.add(db_item)
    return _save(db, db_item, commit)


def update_coo_review(
    db: Session, review_id: int, schema: CertificateOfOriginReviewUpdate, commit: bool = True, user: Optional[str] = None
) -> CertificateOfOriginReviewSession | None:
    item = get_coo_review_active(db, review_id)
    if not item:
        return None
    data = schema.model_dump(exclude_unset=True)
    data.pop("manager_override", None)
    _apply(item, data)
    item.updated_at = _now()
    if user is not None:
        item.updated_by = user
    return _save(db, item, commit)


def delete_coo_review(db: Session, review_id: int) -> bool:
    return _soft_delete(db, get_coo_review_active(db, review_id))


# --- PHASE 6: INSPECTION CERTIFICATE REPOSITORY ---
def generate_inspection_review_code(db: Session) -> str:
    return next_yearly_code(db, InspectionCertificateReviewSession.inspection_review_code, "INSP", pad=4)


def get_inspection_reviews(
    db: Session,
    include_inactive: bool = False,
    import_file_id: int | None = None,
    status: str | None = None,
    search: str | None = None,
    skip: int = 0,
    limit: int | None = None,
    return_total: bool = False,
) -> list[InspectionCertificateReviewSession] | tuple[list[InspectionCertificateReviewSession], int]:
    query = db.query(InspectionCertificateReviewSession)
    if not include_inactive:
        query = query.filter(InspectionCertificateReviewSession.is_active == True)
    if import_file_id:
        query = query.filter(InspectionCertificateReviewSession.import_file_id == import_file_id)
    if status and status != "All":
        query = query.filter(InspectionCertificateReviewSession.status == status)
    if search:
        s = f"%{search.strip()}%"
        query = query.filter(
            (InspectionCertificateReviewSession.inspection_review_code.ilike(s))
            | (InspectionCertificateReviewSession.certificate_number.ilike(s))
            | (InspectionCertificateReviewSession.inspection_agency.ilike(s))
            | (InspectionCertificateReviewSession.inspection_type.ilike(s))
            | (InspectionCertificateReviewSession.regulatory_authority.ilike(s))
        )
    total = query.order_by(None).count() if return_total else 0
    query = query.order_by(InspectionCertificateReviewSession.inspection_review_id.desc())
    if skip:
        query = query.offset(skip)
    if limit is not None:
        query = query.limit(limit)
    items = query.all()
    if return_total:
        return items, total
    return items


def get_inspection_review_by_id(db: Session, review_id: int, include_inactive: bool = False) -> InspectionCertificateReviewSession | None:
    query = db.query(InspectionCertificateReviewSession).filter(InspectionCertificateReviewSession.inspection_review_id == review_id)
    if not include_inactive:
        query = query.filter(InspectionCertificateReviewSession.is_active == True)
    return query.first()


def get_inspection_review_active(db: Session, review_id: int) -> InspectionCertificateReviewSession | None:
    return get_inspection_review_by_id(db, review_id)


def get_inspection_review_by_file_id(db: Session, import_file_id: int, include_inactive: bool = False) -> InspectionCertificateReviewSession | None:
    query = db.query(InspectionCertificateReviewSession).filter(InspectionCertificateReviewSession.import_file_id == import_file_id)
    if not include_inactive:
        query = query.filter(InspectionCertificateReviewSession.is_active == True)
    return query.order_by(InspectionCertificateReviewSession.inspection_review_id.desc()).first()


def create_inspection_review(
    db: Session, schema: InspectionCertificateReviewCreate, commit: bool = True, user: Optional[str] = None
) -> InspectionCertificateReviewSession:
    code = generate_inspection_review_code(db)
    data = schema.model_dump(exclude_unset=True)
    data.pop("is_active", None)
    data.pop("manager_override", None)
    db_item = InspectionCertificateReviewSession(
        inspection_review_code=code,
        **data,
        created_by=user,
        updated_by=user,
        is_active=True,
    )
    db.add(db_item)
    return _save(db, db_item, commit)


def update_inspection_review(
    db: Session, review_id: int, schema: InspectionCertificateReviewUpdate, commit: bool = True, user: Optional[str] = None
) -> InspectionCertificateReviewSession | None:
    item = get_inspection_review_active(db, review_id)
    if not item:
        return None
    data = schema.model_dump(exclude_unset=True)
    data.pop("manager_override", None)
    _apply(item, data)
    item.updated_at = _now()
    if user is not None:
        item.updated_by = user
    return _save(db, item, commit)


def delete_inspection_review(db: Session, review_id: int) -> bool:
    return _soft_delete(db, get_inspection_review_active(db, review_id))


# --- PO & PACKING FINAL RECONCILIATION SESSION REPOSITORY (BP-016) ---
def generate_po_reconciliation_session_code(db: Session) -> str:
    return next_yearly_code(db, POPackingReconciliationSession.session_code, "REC", pad=4)


def get_po_reconciliation_sessions(
    db: Session,
    include_inactive: bool = False,
    import_file_id: int | None = None,
    overall_status: str | None = None,
    search: str | None = None,
    skip: int = 0,
    limit: int | None = None,
    return_total: bool = False,
) -> list[POPackingReconciliationSession] | tuple[list[POPackingReconciliationSession], int]:
    query = db.query(POPackingReconciliationSession)
    if not include_inactive:
        query = query.filter(POPackingReconciliationSession.is_active == True)
    if import_file_id:
        query = query.filter(POPackingReconciliationSession.import_file_id == import_file_id)
    if overall_status and overall_status != "All":
        query = query.filter(POPackingReconciliationSession.overall_status == overall_status)
    if search:
        s = f"%{search.strip()}%"
        query = query.filter(
            (POPackingReconciliationSession.session_code.ilike(s))
            | (POPackingReconciliationSession.final_invoice_number.ilike(s))
            | (POPackingReconciliationSession.final_packing_list_number.ilike(s))
            | (POPackingReconciliationSession.acid_number.ilike(s))
            | (POPackingReconciliationSession.shipper_name.ilike(s))
        )
    total = query.order_by(None).count() if return_total else 0
    query = query.order_by(POPackingReconciliationSession.session_id.desc())
    if skip:
        query = query.offset(skip)
    if limit is not None:
        query = query.limit(limit)
    items = query.all()
    if return_total:
        return items, total
    return items


def get_po_reconciliation_session_by_id(
    db: Session, session_id: int, include_inactive: bool = False
) -> POPackingReconciliationSession | None:
    query = db.query(POPackingReconciliationSession).filter(
        POPackingReconciliationSession.session_id == session_id
    )
    if not include_inactive:
        query = query.filter(POPackingReconciliationSession.is_active == True)
    return query.first()


def get_po_reconciliation_session_active(db: Session, session_id: int) -> POPackingReconciliationSession | None:
    return get_po_reconciliation_session_by_id(db, session_id)


def get_po_reconciliation_session_by_file_id(
    db: Session, import_file_id: int, include_inactive: bool = False
) -> POPackingReconciliationSession | None:
    query = db.query(POPackingReconciliationSession).filter(
        POPackingReconciliationSession.import_file_id == import_file_id
    )
    if not include_inactive:
        query = query.filter(POPackingReconciliationSession.is_active == True)
    return query.order_by(POPackingReconciliationSession.session_id.desc()).first()


def get_inactive_po_reconciliation_by_file(
    db: Session, import_file_id: int
) -> POPackingReconciliationSession | None:
    """The soft-deleted session of a file (``import_file_id`` is unique on the table, so at most one row)."""
    return (
        db.query(POPackingReconciliationSession)
        .filter(
            POPackingReconciliationSession.import_file_id == import_file_id,
            POPackingReconciliationSession.is_active == False,
        )
        .order_by(POPackingReconciliationSession.session_id.desc())
        .first()
    )


def create_po_reconciliation_session(
    db: Session, schema: POReconciliationSessionCreate, commit: bool = True, user: Optional[str] = None
) -> POPackingReconciliationSession:
    code = generate_po_reconciliation_session_code(db)
    data = schema.model_dump(exclude_unset=True)
    data.pop("is_active", None)
    db_item = POPackingReconciliationSession(
        session_code=code,
        **data,
        created_by=user,
        updated_by=user,
        is_active=True,
    )
    db.add(db_item)
    return _save(db, db_item, commit)


def reactivate_po_reconciliation_session(
    db: Session,
    item: POPackingReconciliationSession,
    schema: POReconciliationSessionCreate,
    commit: bool = True,
    user: Optional[str] = None,
) -> POPackingReconciliationSession:
    """DOC-09 / Q5: overwrite a soft-deleted session of the same file with the new data (every schema field,
    defaults included, as a fresh create would store) and reactivate it. The session code is kept."""
    data = schema.model_dump()
    data.pop("is_active", None)
    _apply(item, data)
    item.is_active = True
    item.updated_at = _now()
    if user is not None:
        item.updated_by = user
    return _save(db, item, commit)


def update_po_reconciliation_session(
    db: Session,
    session_id: int,
    schema: POReconciliationSessionUpdate,
    commit: bool = True,
    user: Optional[str] = None,
) -> POPackingReconciliationSession | None:
    item = get_po_reconciliation_session_active(db, session_id)
    if not item:
        return None
    _apply(item, schema.model_dump(exclude_unset=True))
    item.updated_at = _now()
    if user is not None:
        item.updated_by = user
    return _save(db, item, commit)


def delete_po_reconciliation_session(db: Session, session_id: int) -> bool:
    return _soft_delete(db, get_po_reconciliation_session_active(db, session_id))


# --- SMART INVOICE VS B/L MATCH SESSIONS REPOSITORY (STEP_08_MATCH) ---
def generate_invoice_bl_match_session_code(db: Session) -> str:
    return next_yearly_code(db, InvoiceBLMatchSession.session_code, "MATCH", pad=4)


def get_invoice_bl_match_session_by_id(
    db: Session, session_id: int
) -> InvoiceBLMatchSession | None:
    return _active_by_id(db, InvoiceBLMatchSession, InvoiceBLMatchSession.session_id, session_id)


get_invoice_bl_match_session_active = get_invoice_bl_match_session_by_id


def get_invoice_bl_match_session_by_file_id(
    db: Session, import_file_id: int, include_drafts: bool = True
) -> InvoiceBLMatchSession | None:
    query = db.query(InvoiceBLMatchSession).filter(
        InvoiceBLMatchSession.import_file_id == import_file_id,
        InvoiceBLMatchSession.is_active == True,
    )
    if not include_drafts:
        query = query.filter(InvoiceBLMatchSession.is_draft == False)
    return query.order_by(InvoiceBLMatchSession.session_id.desc()).first()


def list_invoice_bl_match_sessions(
    db: Session,
    import_file_id: int | None = None,
    is_draft: bool | None = None,
    search: str | None = None,
    skip: int = 0,
    limit: int | None = None,
    return_total: bool = False,
) -> list[InvoiceBLMatchSession] | tuple[list[InvoiceBLMatchSession], int]:
    query = db.query(InvoiceBLMatchSession).filter(InvoiceBLMatchSession.is_active == True)
    if import_file_id is not None:
        query = query.filter(InvoiceBLMatchSession.import_file_id == import_file_id)
    if is_draft is not None:
        query = query.filter(InvoiceBLMatchSession.is_draft == is_draft)
    if search:
        s = f"%{search}%"
        query = query.filter(
            or_(
                InvoiceBLMatchSession.session_code.ilike(s),
                InvoiceBLMatchSession.invoice_number.ilike(s),
                InvoiceBLMatchSession.bl_number.ilike(s),
                InvoiceBLMatchSession.packing_list_number.ilike(s),
                InvoiceBLMatchSession.import_file_code.ilike(s),
            )
        )
    total = query.order_by(None).count() if return_total else 0
    query = query.order_by(InvoiceBLMatchSession.session_id.desc())
    if skip:
        query = query.offset(skip)
    if limit is not None:
        query = query.limit(limit)
    items = query.all()
    if return_total:
        return items, total
    return items


def create_invoice_bl_match_session(
    db: Session, schema: InvoiceBLMatchSessionCreate, commit: bool = True, user: Optional[str] = None
) -> InvoiceBLMatchSession:
    code = generate_invoice_bl_match_session_code(db)
    data = schema.model_dump(exclude_unset=True)
    data.pop("is_active", None)
    data.pop("manager_override", None)
    data.pop("override_reason", None)
    db_item = InvoiceBLMatchSession(
        session_code=code,
        **data,
        created_by=user,
        updated_by=user,
        is_active=True,
    )
    db.add(db_item)
    return _save(db, db_item, commit)


def update_invoice_bl_match_session(
    db: Session,
    session_id: int,
    schema: InvoiceBLMatchSessionUpdate,
    commit: bool = True,
    user: Optional[str] = None,
) -> InvoiceBLMatchSession | None:
    item = get_invoice_bl_match_session_active(db, session_id)
    if not item:
        return None
    data = schema.model_dump(exclude_unset=True)
    data.pop("manager_override", None)
    data.pop("override_reason", None)
    _apply(item, data)
    item.updated_at = _now()
    if user is not None:
        item.updated_by = user
    return _save(db, item, commit)


def delete_invoice_bl_match_session(db: Session, session_id: int) -> bool:
    return _soft_delete(db, get_invoice_bl_match_session_active(db, session_id))


# --- PURCHASE ORDER LOOKUP FOR PO / PACKING RECONCILIATION (BP-016) ---
def get_active_purchase_orders_for_file(
    db: Session, import_file_id: int, po_number: Optional[str]
) -> List[PurchaseOrder]:
    """
    Active purchase orders backing an import file: every active PO linked through import_file_id,
    otherwise every active PO whose po_number equals the file's PO number. Returns [] when none is found.
    """
    pos = db.query(PurchaseOrder).filter(
        PurchaseOrder.import_file_id == import_file_id,
        PurchaseOrder.is_active == True,
    ).all()
    if not pos and po_number:
        pos = db.query(PurchaseOrder).filter(
            PurchaseOrder.po_number == po_number,
            PurchaseOrder.is_active == True,
        ).all()
    return pos
