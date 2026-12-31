from typing import Any, Dict, List, Optional
from fastapi import Response
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from modules.common.pagination import PageParams
from modules.common.sequence_generator import next_global_code
from modules.goeic.model import (
    parse_distribution_centers,
    parse_registered_industries,
    serialize_json_entries,
)
from modules.goeic.validators import validate_whitelist_dynamic_entries

from modules.common.audit_stamp import SYSTEM_ACTOR, resolve_actor, set_updated_info

from .model import Supplier
from .schemas import CREDIT_GOVERNED_FIELDS, SupplierCreate, SupplierUpdate
from .repository import (
    create_supplier,
    get_active_suppliers,
    get_all_suppliers_admin,
    get_paginated_suppliers,
    get_supplier_by_id,
    get_supplier_by_exporter_id,
    count_suppliers,
    update_supplier,
    soft_delete_supplier,
    restore_supplier,
)


# ==================================================
# Generate Supplier Code (e.g. SUP-000001)
# ==================================================

def generate_supplier_code(db: Session) -> str:
    return next_global_code(db, Supplier.supplier_code, "SUP", pad=6)


from datetime import date

def calculate_days_to_renew(expiry_date: date) -> int:
    return (expiry_date - date.today()).days

def add_days_to_renew(supplier: Supplier) -> Supplier:
    """Calculates remaining days for certificates."""
    if getattr(supplier, "nafeza_token_expiry", None):
        supplier.nafeza_token_days_to_renew = calculate_days_to_renew(supplier.nafeza_token_expiry)
    if getattr(supplier, "wipo_expiry", None):
        supplier.wipo_days_to_renew = calculate_days_to_renew(supplier.wipo_expiry)
    if getattr(supplier, "euipo_expiry", None):
        supplier.euipo_days_to_renew = calculate_days_to_renew(supplier.euipo_expiry)
    if getattr(supplier, "global_brand_expiry", None):
        supplier.global_brand_days_to_renew = calculate_days_to_renew(supplier.global_brand_expiry)
    if getattr(supplier, "iso_9001_expiry", None):
        supplier.iso_9001_days_to_renew = calculate_days_to_renew(supplier.iso_9001_expiry)
    if getattr(supplier, "iso_expiry", None):
        supplier.iso_days_to_renew = calculate_days_to_renew(supplier.iso_expiry)
    if getattr(supplier, "decree_43_expiry", None):
        supplier.decree_43_days_to_renew = calculate_days_to_renew(supplier.decree_43_expiry)
    if getattr(supplier, "white_list_expiry", None):
        supplier.white_list_days_to_renew = calculate_days_to_renew(supplier.white_list_expiry)
    return supplier


# ==================================================
# Create Supplier Service
# ==================================================

def create_supplier_service(
    db: Session,
    supplier_data: SupplierCreate,
    actor: str = SYSTEM_ACTOR,
    commit: bool = True,
) -> Supplier:
    from .validators import validate_supplier
    validate_supplier(db, supplier_data)
    if supplier_data.white_list_registered:
        validate_whitelist_dynamic_entries(
            supplier_data.white_list_distribution_centers,
            supplier_data.white_list_registered_industries,
        )

    explicit_code = bool(getattr(supplier_data, "supplier_code", None))
    exporter_id_supplied = bool((supplier_data.foreign_exporter_id or "").strip())
    resolved_actor = resolve_actor(actor)

    supplier = None
    for attempt in range(3):
        code = getattr(supplier_data, "supplier_code", None) if explicit_code else generate_supplier_code(db)
        if not exporter_id_supplied:
            exporter_id = f"EXP-{code}"
            supplier_data.foreign_exporter_id = exporter_id

        supplier_dict = supplier_data.model_dump()
        supplier_dict["supplier_code"] = code
        for governed in CREDIT_GOVERNED_FIELDS:  # credit limit only via the governed endpoint
            supplier_dict.pop(governed, None)
        if not supplier_dict.get("white_list_registered"):
            supplier_dict["white_list_distribution_centers"] = None
            supplier_dict["white_list_registered_industries"] = None
        else:
            supplier_dict["white_list_distribution_centers"] = serialize_json_entries(
                parse_distribution_centers(supplier_dict.get("white_list_distribution_centers"))
            )
            supplier_dict["white_list_registered_industries"] = serialize_json_entries(
                parse_registered_industries(supplier_dict.get("white_list_registered_industries"))
            )

        supplier_dict["created_by"] = resolved_actor
        supplier_dict["updated_by"] = resolved_actor

        try:
            supplier = create_supplier(db, supplier_dict, commit=commit)
            break
        except IntegrityError:
            if not commit:
                raise
            db.rollback()
            if attempt == 2 or explicit_code:
                raise

    audit_payload = {
        "company_name": supplier.company_name,
        "foreign_exporter_id": supplier.foreign_exporter_id,
        "foreign_exporter_country_code": supplier.foreign_exporter_country_code,
    }
    if commit:
        AuditLogService(db).log_activity(
            entity_type="Supplier",
            entity_id=supplier.supplier_id,
            entity_code=supplier.supplier_code,
            action="CREATE",
            performed_by=resolved_actor,
            new_data=audit_payload,
        )
    else:
        import json
        from modules.audit_logs.model import AuditLog
        db.add(
            AuditLog(
                entity_type="Supplier",
                entity_id=supplier.supplier_id,
                entity_code=supplier.supplier_code,
                action="CREATE",
                changes_summary="Created new Supplier record",
                new_values=json.dumps(audit_payload, default=str),
                performed_by=resolved_actor,
            )
        )
        db.flush()

    return supplier



# ==================================================
# Get All Active Suppliers Service
# ==================================================

def get_all_suppliers_service(db: Session) -> list[Supplier]:
    suppliers = get_active_suppliers(db)
    for s in suppliers:
        add_days_to_renew(s)
    return suppliers


# ==================================================
# Get All Suppliers Admin Service (Active & Inactive)
# ==================================================

def get_all_suppliers_admin_service(db: Session) -> list[Supplier]:
    suppliers = get_all_suppliers_admin(db)
    for s in suppliers:
        add_days_to_renew(s)
    return suppliers


# ==================================================
# Get Paginated Suppliers Service
# ==================================================

def get_paginated_suppliers_service(
    db: Session,
    params: PageParams,
    response: Optional[Response] = None,
    supplier_type: Optional[str] = None,
    country: Optional[str] = None,
) -> Dict[str, Any]:
    result = get_paginated_suppliers(
        db,
        params,
        response=response,
        supplier_type=supplier_type,
        country=country,
    )
    for s in result.get("items", []):
        add_days_to_renew(s)
    return result


# ==================================================
# Get Supplier By ID Service
# ==================================================

def get_supplier_by_id_service(db: Session, supplier_id: int) -> Supplier | None:
    s = get_supplier_by_id(db, supplier_id)
    return add_days_to_renew(s) if s else None


# ==================================================
# Update Supplier Service
# ==================================================

from modules.audit_logs.service import AuditLogService

def update_supplier_service(
    db: Session,
    supplier_id: int,
    supplier_data: SupplierUpdate,
    actor: str = SYSTEM_ACTOR,
) -> Supplier | None:
    from modules.common.record_version import check_version_conflict, verify_and_bump_version_or_409

    supplier = get_supplier_by_id(db, supplier_id)
    if not supplier:
        return None
    # The audit actor comes from the authenticated user, never from the request body.
    supplier_data = supplier_data.model_copy(update={"updated_by": None})
    update_data = supplier_data.to_update_dict()
    expected_version = update_data.pop("version", None)
    check_version_conflict(supplier, expected_version=expected_version, table_name="suppliers")
    effective_wl = update_data.get("white_list_registered", supplier.white_list_registered)
    if "white_list_distribution_centers" in update_data or "white_list_registered_industries" in update_data or "white_list_registered" in update_data:
        if not effective_wl:
            update_data["white_list_distribution_centers"] = None
            update_data["white_list_registered_industries"] = None
        else:
            validate_whitelist_dynamic_entries(
                update_data.get("white_list_distribution_centers"),
                update_data.get("white_list_registered_industries"),
            )
            if "white_list_distribution_centers" in update_data:
                update_data["white_list_distribution_centers"] = serialize_json_entries(
                    parse_distribution_centers(update_data["white_list_distribution_centers"])
                )
            if "white_list_registered_industries" in update_data:
                update_data["white_list_registered_industries"] = serialize_json_entries(
                    parse_registered_industries(update_data["white_list_registered_industries"])
                )

    old_data = {
        k: getattr(supplier, k, None)
        for k in update_data.keys()
    }
    verify_and_bump_version_or_409(supplier, expected_version=expected_version, table_name="suppliers", db=db)
    set_updated_info(supplier, actor)

    updated = update_supplier(db, supplier, update_data)
    
    AuditLogService(db).log_activity(
        entity_type="Supplier",
        entity_id=updated.supplier_id,
        entity_code=updated.supplier_code,
        action="UPDATE",
        performed_by=resolve_actor(actor),
        old_data=old_data,
        new_data=update_data,
    )

    from modules.inspection_requests.d04_service import (
        SUPPLIER_COMPLIANCE_FIELDS,
        safe_reevaluate_supplier_d04,
    )
    if SUPPLIER_COMPLIANCE_FIELDS.intersection(update_data.keys()):
        safe_reevaluate_supplier_d04(db, updated.supplier_id, actor=resolve_actor(actor))

    return add_days_to_renew(updated)


# ==================================================
# Delete Supplier Service
# ==================================================

def delete_supplier_service(
    db: Session,
    supplier_id: int,
    expected_version: Optional[int] = None,
    actor: str = SYSTEM_ACTOR,
) -> Supplier | None:
    from modules.common.record_version import verify_and_bump_version_or_409

    supplier = get_supplier_by_id(db, supplier_id)
    if not supplier:
        return None
    if not supplier.is_active:
        return supplier
    verify_and_bump_version_or_409(supplier, expected_version=expected_version, table_name="suppliers", db=db)
    set_updated_info(supplier, actor)
    deleted = soft_delete_supplier(db, supplier)
    AuditLogService(db).log_activity(
        entity_type="Supplier",
        entity_id=deleted.supplier_id,
        entity_code=deleted.supplier_code,
        action="DELETE",
        performed_by=resolve_actor(actor),
    )
    return deleted


# ==================================================
# Restore Supplier Service
# ==================================================

def restore_supplier_service(
    db: Session,
    supplier_id: int,
    expected_version: Optional[int] = None,
    actor: str = SYSTEM_ACTOR,
) -> Supplier | None:
    from modules.common.record_version import verify_and_bump_version_or_409

    supplier = get_supplier_by_id(db, supplier_id)
    if not supplier:
        return None
    verify_and_bump_version_or_409(supplier, expected_version=expected_version, table_name="suppliers", db=db)
    set_updated_info(supplier, actor)
    restored = restore_supplier(db, supplier)
    AuditLogService(db).log_activity(
        entity_type="Supplier",
        entity_id=restored.supplier_id,
        entity_code=restored.supplier_code,
        action="RESTORE",
        performed_by=resolve_actor(actor),
    )
    return restored


# ==================================================
# Supplier KPI Scorecard (LOG-KPIS-005)
# ==================================================

def get_supplier_scorecard_service(db: Session, supplier_id: int):
    supplier = get_supplier_by_id(db, supplier_id)
    if not supplier:
        from fastapi import HTTPException, status
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"المورد رقم [{supplier_id}] غير موجود."
        )

    from modules.purchase_orders.model import PurchaseOrder
    from modules.import_files.model import ImportFile
    from modules.cargo_shipping.model import CargoShippingRecord
    from modules.docs_customs_approval.model import CustomsDocumentApproval, DiscrepancyRectificationTicket
    from .schemas import SupplierScorecardResponse

    # 1. Purchase Orders
    orders = db.query(PurchaseOrder).filter(
        PurchaseOrder.supplier_id == supplier_id,
        PurchaseOrder.is_active == True,
    ).all()
    total_orders = len(orders)
    completed_orders = sum(1 for o in orders if o.status in ["Delivered", "Completed", "Closed"])
    order_fulfillment_rate = round((completed_orders / total_orders * 100.0) if total_orders > 0 else 100.0, 1)

    # 2. CRD Adherence (Cargo Readiness Date)
    import_files = db.query(ImportFile).filter(
        ImportFile.supplier_id == supplier_id,
        ImportFile.is_active == True,
    ).all()
    file_ids = [f.import_file_id for f in import_files]

    crd_records = db.query(CargoShippingRecord).filter(
        CargoShippingRecord.import_file_id.in_(file_ids)
    ).all() if file_ids else []

    total_crd = len(crd_records)
    if total_crd > 0:
        crd_on_time = sum(1 for r in crd_records if r.is_crd_validated is not False)
        crd_adherence_rate = round((crd_on_time / total_crd) * 100.0, 1)
    else:
        crd_adherence_rate = 95.0

    # 3. Documentation Accuracy Rate
    tickets = db.query(DiscrepancyRectificationTicket).join(
        CustomsDocumentApproval,
        DiscrepancyRectificationTicket.approval_id == CustomsDocumentApproval.approval_id
    ).filter(
        CustomsDocumentApproval.import_file_id.in_(file_ids)
    ).all() if file_ids else []

    doc_approvals = db.query(CustomsDocumentApproval).filter(
        CustomsDocumentApproval.import_file_id.in_(file_ids)
    ).all() if file_ids else []

    total_docs = len(doc_approvals)
    total_tickets = len(tickets)
    if total_docs > 0:
        doc_accuracy_rate = round(max(50.0, 100.0 - (total_tickets / total_docs * 100.0)), 1)
    else:
        doc_accuracy_rate = 98.0

    # 4. Overall Weighted Score
    quality_score = round((crd_adherence_rate * 0.4) + (doc_accuracy_rate * 0.4) + (order_fulfillment_rate * 0.2), 1)
    quality_score = min(100.0, max(40.0, quality_score))
    star_rating = round(quality_score / 20.0, 1)

    if quality_score >= 90:
        tier_badge = "Platinum A+"
    elif quality_score >= 80:
        tier_badge = "Gold A"
    elif quality_score >= 70:
        tier_badge = "Silver B"
    else:
        tier_badge = "Probation C"

    summary_ar = (
        f"بطاقة أداء المورد [{supplier.company_name}]: "
        f"الالتزام بجاهزية البضاعة بنسبة {crd_adherence_rate}%، "
        f"ودقة مستندات الشحن {doc_accuracy_rate}% عبر {total_orders} أمر توريد، "
        f"بتقييم إجمالي {quality_score:.1f}/100 ({star_rating} من 5) وتصنيف [{tier_badge}]."
    )

    return SupplierScorecardResponse(
        supplier_id=supplier.supplier_id,
        supplier_code=supplier.supplier_code,
        company_name=supplier.company_name,
        supplier_type=supplier.supplier_type or "Manufacturer",
        country=supplier.foreign_exporter_country or "Unknown",
        total_orders_completed=total_orders,
        crd_adherence_rate=crd_adherence_rate,
        documentation_accuracy_rate=doc_accuracy_rate,
        order_fulfillment_rate=order_fulfillment_rate,
        quality_score_out_of_100=quality_score,
        star_rating=star_rating,
        tier_badge=tier_badge,
        executive_summary_ar=summary_ar,
    )