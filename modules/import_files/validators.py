"""
Validators for Import Files Master & Tracking Module
"""

from typing import Any, Dict, List, Optional, Set, Tuple
from sqlalchemy.orm import Session
from fastapi import HTTPException, status

from modules.projects.model import Project
from modules.import_companies.model import ImportCompany


def validate_company_project_ownership(
    db: Session, company_id: Optional[int], project_ids: Optional[List[int]]
):
    """
    Validates that all specified project_ids belong strictly to the target company_id.
    Rule: الشحنة ممكن تكون لأكثر من مشروع بشرط أن تكون نفس الشركة المستوردة
    """
    if not project_ids or not company_id:
        return

    # Fetch projects
    projects = db.query(Project).filter(Project.project_id.in_(project_ids)).all()
    if len(projects) != len(project_ids):
        found_ids = {p.project_id for p in projects}
        missing_ids = set(project_ids) - found_ids
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"المشروعات ذات المعرفات التالية غير موجودة في النظام: {list(missing_ids)}",
        )

    # Verify company_id match if project has company_id
    for proj in projects:
        if proj.company_id and proj.company_id != company_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"المشروع '{proj.project_name}' (كود: {proj.project_code}) مرتبط بشركة مستوردة أخرى، لا يمكن ربطه بشحنة تابعة لشركة مختلفة.",
            )


def validate_custom_file_number_unique(
    db: Session, custom_file_number: Optional[str], current_file_id: Optional[int] = None
):
    """
    Ensures custom_file_number (e.g. 6701068100) is unique if provided.
    """
    if not custom_file_number or not custom_file_number.strip():
        return

    from modules.import_files.model import ImportFile

    query = db.query(ImportFile).filter(
        ImportFile.custom_file_number == custom_file_number.strip(),
        ImportFile.is_active == True,
    )
    if current_file_id:
        query = query.filter(ImportFile.import_file_id != current_file_id)

    if query.first():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"رقم ملف الاستيراد '{custom_file_number}' مستخدم بالفعل لشحنة أخرى في النظام.",
        )


def validate_invoices_currency_consistency(invoices_data: Optional[List[dict]]):
    """
    Validates that all invoices linked to an import file share the exact same currency code.
    Rule: القيمة ليست ثابته بالدولار فقط وتكون بأكثر من عملة لكن يجب أن تكون كل الفواتير المربوطة على ملف شحنة بنفس العملة
    """
    if not invoices_data or len(invoices_data) <= 1:
        return

    currencies = set()
    for inv in invoices_data:
        if isinstance(inv, dict):
            curr = (inv.get("currency") or "USD").strip().upper()
            currencies.add(curr)

    if len(currencies) > 1:
        curr_list = ", ".join(sorted(currencies))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"يجب أن تكون جميع الفواتير المربوطة بملف الشحنة بنفس العملة الموحدة. تم اكتشاف عملات متعددة: [{curr_list}]. يرجى توحيد العملة لجميع الفواتير المرتبطة بالملف.",
        )


ALLOWED_STATUS_TRANSITIONS = {
    "Open": {"In Progress", "On Hold", "Closed"},
    "Draft": {"In Progress", "On Hold", "Closed"},
    "In Progress": {"On Hold", "Closed"},
    "On Hold": {"In Progress", "Closed"},
    "Closed": {"In Progress"},
    "Archived": set(),
}

STATUS_CANONICAL = {
    "open": "Open",
    "draft": "Draft",
    "in progress": "In Progress",
    "on hold": "On Hold",
    "closed": "Closed",
    "archived": "Archived",
    "active": "In Progress",
}


def validate_status_transition(current_status: Optional[str], target_status: str) -> None:
    """
    Validates whether transitioning an import file from current_status to target_status is allowed.
    Allowed transitions:
      - Open / Draft -> In Progress, On Hold, Closed
      - In Progress -> On Hold, Closed
      - On Hold -> In Progress (resume), Closed
      - Closed -> In Progress (reopen)
      - Archived -> none
    Raises CodedHTTPException (409) with IF_STATUS_TRANSITION_INVALID if disallowed.
    """
    raw_current = (current_status or "").strip()
    raw_target = (target_status or "").strip()
    curr_norm = STATUS_CANONICAL.get(raw_current.lower(), raw_current)
    targ_norm = STATUS_CANONICAL.get(raw_target.lower(), raw_target)

    allowed = ALLOWED_STATUS_TRANSITIONS.get(curr_norm, set())
    if targ_norm not in allowed:
        from modules.common.errors import CodedHTTPException

        raise CodedHTTPException(
            status_code=status.HTTP_409_CONFLICT,
            code="IF_STATUS_TRANSITION_INVALID",
            message_ar=f"لا يمكن تغيير حالة ملف الشحنة من '{current_status}' إلى '{target_status}'.",
            **{"from": current_status or "", "to": target_status},
        )



CANONICAL_MODALITIES = {
    "SEA_FCL",
    "SEA_LCL",
    "SEA_LCL_COMMERCIAL",
    "SEA_LCL_EXEMPT",
    "AIR_EXEMPT",
    "AIR_COMMERCIAL",
    "COURIER_EXEMPT",
    "COURIER_COMMERCIAL",
    "SEA_BULK",
    "LAND_ROAD",
}


def validate_canonical_modality(modality: Optional[str]) -> None:
    """
    Validates canonical modality if provided.
    Accepts standard canonical strings and recognized transport descriptors.
    """
    if not modality or not str(modality).strip():
        return
    norm = str(modality).strip().upper().replace(" ", "_").replace("-", "_")
    valid_prefixes = ("SEA", "AIR", "COURIER", "LAND", "ROAD", "BULK", "MULTI", "FCL", "LCL", "EXPRESS")
    if norm not in CANONICAL_MODALITIES and not any(norm.startswith(p) for p in valid_prefixes):
        allowed = ", ".join(sorted(CANONICAL_MODALITIES))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"نمط الشحن '{modality}' غير صالح. الأنماط المعتمدة تشمل: {allowed}.",
        )


def validate_payment_pathway_gate(
    import_file_code: Optional[str],
    payment_term: Optional[str],
    blocked: List[tuple],
    gate_labels: Optional[dict] = None,
    import_file_id: Optional[int] = None,
) -> None:
    """GP-002 stage gate of the exclusive payment pathway (modules/import_files/payment_milestones.py).

    ``blocked`` = ``[(gate, [missing milestone codes]), ...]`` from ``payment_milestones.blocking_milestones``.
    Raises 409 ``PAYMENT_MILESTONE_GATE_BLOCKED`` naming the first unsatisfied gate and every missing
    milestone (Arabic ``message`` + English ``message_en``)."""
    if not blocked:
        return
    from modules.import_files.payment_milestones import MILESTONES
    from modules.trade_finance.payment_pathway import pathway_error

    gate, missing = blocked[0]
    label_en, label_ar = (gate_labels or {}).get(gate, (gate, gate))
    missing_ar = "، ".join(MILESTONES[c].label_ar for c in missing)
    missing_en = "; ".join(MILESTONES[c].label_en for c in missing)
    raise pathway_error(
        status.HTTP_409_CONFLICT,
        "PAYMENT_MILESTONE_GATE_BLOCKED",
        f"لا يمكن نقل ملف الشحنة {import_file_code} إلى ({label_ar}) على مسار الدفع ({payment_term}) "
        f"قبل استيفاء البوابات المصرفية التالية: {missing_ar}.",
        message_en=(
            f"Import file {import_file_code} cannot move to ({label_en}) on payment pathway ({payment_term}) "
            f"until these banking milestones are met: {missing_en}."
        ),
        import_file_id=import_file_id,
        import_file_code=import_file_code,
        payment_term=payment_term,
        gate=gate,
        missing_milestones=list(missing),
        blocked_gates=[{"gate": g, "missing_milestones": list(m)} for g, m in blocked],
    )


def check_po_fully_allocated_to_other_file(
    db: Session, po: Any, current_file_id: Optional[int] = None
) -> Tuple[bool, Optional[str], Optional[str]]:
    """Checks whether a PO is already fully allocated to another import file."""
    from modules.purchase_orders.model import POShipmentAllocation
    from modules.import_files.model import ImportFile

    allocations = (
        db.query(POShipmentAllocation)
        .filter(POShipmentAllocation.po_id == po.po_id)
        .all()
    )
    if allocations:
        ordered_qty = sum(float(it.quantity or 0.0) for it in (po.line_items or []))
        other_allocs = [
            a for a in allocations
            if a.import_file_id is not None and a.import_file_id != current_file_id
        ]
        other_qty = sum(float(a.shipped_quantity or a.allocated_quantity or 0.0) for a in other_allocs)
        other_fob = sum(float(a.shipped_amount_fob or a.allocated_fob_amount or 0.0) for a in other_allocs)

        if ordered_qty > 0:
            if other_qty >= ordered_qty - 1e-9:
                return (
                    True,
                    f"أمر الشراء '{po.po_number}' مخصص بالكامل لشحنات أخرى (الكمية المخصصة: {other_qty:g} من أصل {ordered_qty:g}).",
                    f"Purchase order '{po.po_number}' is already fully allocated to other shipments ({other_qty:g} of {ordered_qty:g}).",
                )
        elif float(po.total_amount_fob or 0.0) > 0:
            total_fob = float(po.total_amount_fob)
            if other_fob >= total_fob - 1e-9:
                return (
                    True,
                    f"أمر الشراء '{po.po_number}' مخصص بالكامل لشحنات أخرى (القيمة المخصصة: {other_fob:g} من أصل {total_fob:g}).",
                    f"Purchase order '{po.po_number}' is already fully allocated to other shipments (value {other_fob:g} of {total_fob:g}).",
                )

        if po.fulfillment_status == "FULLY_SHIPPED":
            has_current = any(a.import_file_id == current_file_id for a in allocations) if current_file_id else False
            if not has_current:
                return (
                    True,
                    f"أمر الشراء '{po.po_number}' مكتمل الشحن لشحنات أخرى سابقة.",
                    f"Purchase order '{po.po_number}' is marked as FULLY_SHIPPED to other shipments.",
                )

        return False, None, None

    # No allocations recorded: check direct po.import_file_id
    if po.import_file_id and po.import_file_id != current_file_id:
        other_file = (
            db.query(ImportFile)
            .filter(ImportFile.import_file_id == po.import_file_id, ImportFile.is_active == True)
            .first()
        )
        if other_file:
            ref = other_file.custom_file_number or other_file.import_file_code
            return (
                True,
                f"أمر الشراء '{po.po_number}' مرتبط بالكامل بملف الشحنة '{ref}' (معرف: {other_file.import_file_id}).",
                f"Purchase order '{po.po_number}' is already linked to import file '{ref}' (ID: {other_file.import_file_id}).",
            )

    if po.fulfillment_status == "FULLY_SHIPPED":
        return (
            True,
            f"أمر الشراء '{po.po_number}' في حالة مكتمل الشحن (FULLY_SHIPPED).",
            f"Purchase order '{po.po_number}' is in FULLY_SHIPPED status.",
        )

    return False, None, None


def validate_pos_exporter_importer_consistency(
    db: Session,
    po_ids: Optional[List[int]],
    company_id: Optional[int] = None,
    supplier_id: Optional[int] = None,
    current_file_id: Optional[int] = None,
) -> Tuple[Optional[int], Optional[int], List[Any]]:
    """
    Validates that every PO in po_ids belongs to the same importing company (importer)
    and foreign supplier (exporter) as the import file header.

    Rules:
    1. po_ids can be empty or None -> Valid (no link).
    2. No duplicate PO IDs allowed in po_ids.
    3. Every PO ID must exist in purchase_orders table.
    4. If company_id is None, it is inherited from the first valid PO.
    5. If supplier_id is None, it is inherited from the first valid PO.
    6. All POs must match the effective company_id and supplier_id.
    7. No PO can be already fully allocated to another import file.

    Returns:
        (effective_company_id, effective_supplier_id, list_of_pos)
    Raises:
        HTTPException(400) with code PO_CONSISTENCY_ERROR and structured error items.
    """
    if not po_ids:
        return company_id, supplier_id, []

    from modules.purchase_orders.model import PurchaseOrder

    errors: List[Dict[str, Any]] = []

    # 1. Check for duplicates in po_ids
    seen: Set[int] = set()
    duplicates: List[int] = []
    for pid in po_ids:
        if pid in seen:
            if pid not in duplicates:
                duplicates.append(pid)
        seen.add(pid)

    for dup_id in duplicates:
        errors.append({
            "po_id": dup_id,
            "po_number": f"PO-{dup_id}",
            "reason": "DUPLICATE",
            "detail_ar": f"معرف أمر الشراء {dup_id} مكرر في قائمة أوامر الشراء المحددة.",
            "detail_en": f"Purchase order ID {dup_id} is duplicated in the selection.",
        })

    # 2. Query POs from database
    unique_ids = list(dict.fromkeys(po_ids))
    pos = db.query(PurchaseOrder).filter(PurchaseOrder.po_id.in_(unique_ids)).all()
    pos_by_id = {p.po_id: p for p in pos}

    for pid in unique_ids:
        if pid not in pos_by_id:
            errors.append({
                "po_id": pid,
                "po_number": None,
                "reason": "NOT_FOUND",
                "detail_ar": f"أمر الشراء برقم المعرف {pid} غير موجود في النظام.",
                "detail_en": f"Purchase order with ID {pid} was not found in the system.",
            })

    # 3. Determine effective company_id and supplier_id
    first_existing_po = next((pos_by_id[pid] for pid in po_ids if pid in pos_by_id), None)
    effective_company_id = company_id
    effective_supplier_id = supplier_id

    if effective_company_id is None and first_existing_po is not None:
        effective_company_id = first_existing_po.company_id
    if effective_supplier_id is None and first_existing_po is not None:
        effective_supplier_id = first_existing_po.supplier_id

    # 4. Validate each found PO
    ordered_pos: List[Any] = []
    for pid in unique_ids:
        po = pos_by_id.get(pid)
        if not po:
            continue
        ordered_pos.append(po)

        # Check company consistency
        if effective_company_id is not None and po.company_id != effective_company_id:
            errors.append({
                "po_id": po.po_id,
                "po_number": po.po_number,
                "reason": "WRONG_COMPANY",
                "detail_ar": (
                    f"أمر الشراء '{po.po_number}' (معرف: {po.po_id}) مرتبط بشركة مختلفة "
                    f"(معرف: {po.company_id}) عن شركة الشحنة (معرف: {effective_company_id})."
                ),
                "detail_en": (
                    f"Purchase order '{po.po_number}' (ID: {po.po_id}) belongs to company ID "
                    f"{po.company_id}, not shipment company ID {effective_company_id}."
                ),
            })

        # Check supplier consistency
        if effective_supplier_id is not None and po.supplier_id != effective_supplier_id:
            errors.append({
                "po_id": po.po_id,
                "po_number": po.po_number,
                "reason": "WRONG_SUPPLIER",
                "detail_ar": (
                    f"أمر الشراء '{po.po_number}' (معرف: {po.po_id}) يتبع للمورد "
                    f"(معرف: {po.supplier_id}) ولا يطابق مورد الشحنة (معرف: {effective_supplier_id})."
                ),
                "detail_en": (
                    f"Purchase order '{po.po_number}' (ID: {po.po_id}) belongs to supplier ID "
                    f"{po.supplier_id}, which does not match shipment supplier ID {effective_supplier_id}."
                ),
            })

        # Check allocation status to other import files
        is_alloc, alloc_msg_ar, alloc_msg_en = check_po_fully_allocated_to_other_file(
            db, po, current_file_id=current_file_id
        )
        if is_alloc:
            errors.append({
                "po_id": po.po_id,
                "po_number": po.po_number,
                "reason": "FULLY_ALLOCATED",
                "detail_ar": alloc_msg_ar,
                "detail_en": alloc_msg_en,
            })

    if errors:
        details_ar = "؛ ".join(e["detail_ar"] for e in errors if e.get("detail_ar"))
        details_en = "; ".join(e["detail_en"] for e in errors if e.get("detail_en"))
        primary_msg_ar = f"فشل التحقق من توافق أوامر الشراء المحددة مع ملف الشحنة: {details_ar}"
        primary_msg_en = f"Purchase order consistency validation failed for the import file: {details_en}"
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "PO_CONSISTENCY_ERROR",
                "message": primary_msg_ar,
                "message_ar": primary_msg_ar,
                "message_en": primary_msg_en,
                "offending_pos": [
                    {
                        "po_id": e.get("po_id"),
                        "po_number": e.get("po_number"),
                        "reason": e.get("reason"),
                    }
                    for e in errors
                ],
                "errors": errors,
            },
        )

    return effective_company_id, effective_supplier_id, ordered_pos


INITIAL_FORMATION_STEP = "STEP_01"


def is_post_formation_step(step_code: Optional[str]) -> bool:
    """Returns True when ``step_code`` is any operational stage after initial creation/formation (STEP_01)."""
    if not step_code:
        return False
    norm = str(step_code).strip().upper()
    return norm != INITIAL_FORMATION_STEP


def get_linked_purchase_orders(
    db: Session,
    import_file: Any,
    override_po_ids: Optional[List[int]] = None,
) -> List[Any]:
    """
    Returns active, non-cancelled PurchaseOrder records linked to ``import_file`` via:
    - ``import_file.po_ids`` (or ``override_po_ids`` when provided),
    - ``PurchaseOrder.import_file_id == import_file.import_file_id``, or
    - ``POShipmentAllocation.import_file_id == import_file.import_file_id``.
    """
    import json as _json
    from sqlalchemy import or_
    from modules.purchase_orders.model import PurchaseOrder, POShipmentAllocation

    raw_po_ids = override_po_ids if override_po_ids is not None else getattr(import_file, "po_ids", None)
    if isinstance(raw_po_ids, str):
        try:
            raw_po_ids = _json.loads(raw_po_ids) if raw_po_ids.strip() else []
        except ValueError:
            raw_po_ids = []
    po_id_list = [int(pid) for pid in (raw_po_ids or []) if pid is not None]

    file_id = getattr(import_file, "import_file_id", None)
    conditions = []
    if po_id_list:
        conditions.append(PurchaseOrder.po_id.in_(po_id_list))
    if file_id is not None and override_po_ids is None:
        conditions.append(PurchaseOrder.import_file_id == file_id)
        alloc_po_ids = [
            row[0]
            for row in db.query(POShipmentAllocation.po_id)
            .filter(POShipmentAllocation.import_file_id == file_id)
            .distinct()
            .all()
            if row[0] is not None
        ]
        if alloc_po_ids:
            conditions.append(PurchaseOrder.po_id.in_(alloc_po_ids))

    if not conditions:
        return []

    rows = (
        db.query(PurchaseOrder)
        .filter(
            or_(*conditions),
            PurchaseOrder.is_active == True,
            PurchaseOrder.status != "CANCELLED",
        )
        .all()
    )
    deduped: Dict[int, Any] = {p.po_id: p for p in rows}
    ordered: List[Any] = []
    for pid in po_id_list:
        if pid in deduped:
            ordered.append(deduped.pop(pid))
    ordered.extend(deduped.values())
    return ordered


def raise_po_required_error(import_file_code: str, step_code: Optional[str] = None) -> None:
    """Raises HTTP 400 ``IF_PO_REQUIRED`` with bilingual actionable guidance."""
    step_label = step_code or "NEXT_STAGE"
    msg_ar = (
        f"لا يمكن نقل ملف الاستيراد '{import_file_code}' إلى المرحلة '{step_label}' "
        f"قبل ربط أمر شراء واحد على الأقل (Purchase Order) يطابق الشركة المستوردة والمورد."
    )
    msg_en = (
        f"Import file '{import_file_code}' cannot transition to stage '{step_label}' "
        f"until at least one Purchase Order matching the importer and supplier is linked."
    )
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail={
            "code": "IF_PO_REQUIRED",
            "message": msg_ar,
            "message_ar": msg_ar,
            "message_en": msg_en,
            "import_file_code": import_file_code,
            "step_code": step_label,
        },
    )


def validate_po_required_for_transition(
    db: Session,
    file_rec: Any,
    target_step_code: Optional[str] = None,
    *,
    override_po_ids: Optional[List[int]] = None,
) -> List[Any]:
    """
    Gap G-05 Stage Gate:
    - Legacy files created prior to rule rollout (``po_linkage_enforced == False``) are exempted.
    - Initial creation/formation stage (``STEP_01``) is allowed without POs.
    - Any transition to a post-formation stage (``STEP_02`` .. ``STEP_21``) requires at least one
      active linked PO, and all linked POs must match the same importer (company_id) and supplier (supplier_id).
    """
    if file_rec is None or not getattr(file_rec, "po_linkage_enforced", False):
        return []

    if not is_post_formation_step(target_step_code):
        return []

    linked_pos = get_linked_purchase_orders(db, file_rec, override_po_ids=override_po_ids)
    if not linked_pos:
        code_label = getattr(file_rec, "import_file_code", None) or f"#{getattr(file_rec, 'import_file_id', '')}"
        raise_po_required_error(code_label, target_step_code)

    validate_pos_exporter_importer_consistency(
        db,
        [p.po_id for p in linked_pos],
        company_id=getattr(file_rec, "company_id", None),
        supplier_id=getattr(file_rec, "supplier_id", None),
        current_file_id=getattr(file_rec, "import_file_id", None),
    )
    return linked_pos


def validate_acid_tax_id_for_import_file(
    db: Session, acid_number: Optional[str], company_id: Optional[int]
) -> Optional[Any]:
    """
    WP-1.4: Validates that the first 9 digits of the 19-digit ACID match the importer's tax ID (vat_id).
    Default severity is WARNING (logs warning). If ACID_TAX_ID_MISMATCH_SEVERITY="BLOCKING", raises HTTP 400.
    """
    if not acid_number or not company_id:
        return None
    from modules.import_companies.model import ImportCompany

    comp = db.query(ImportCompany).filter(ImportCompany.company_id == company_id).first()
    if not comp or not comp.vat_id:
        return None

    from modules.common.acid_rules import validate_acid_importer_tax_match
    finding = validate_acid_importer_tax_match(acid_number, comp.vat_id)
    if finding:
        if str(finding.get("severity", "")).upper() == "BLOCKING":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": finding.get("code", "ACID_TAX_ID_MISMATCH"),
                    "message": finding.get("message_ar"),
                    "message_ar": finding.get("message_ar"),
                    "message_en": finding.get("message_en"),
                    "severity": "BLOCKING",
                    "acid": finding.get("params", {}).get("acid"),
                    "company_tax_id": finding.get("company_tax_id"),
                },
            )
        import logging
        logging.getLogger(__name__).warning("ACID Importer Tax ID Match Warning: %s", finding.get("message_en"))
    return finding


def collect_split_group_files(
    db: Session,
    seed_file_id: Optional[int],
    *,
    parent_overrides: Optional[Dict[int, Optional[int]]] = None,
    virtual_active_ids: Optional[Set[int]] = None,
    virtual_inactive_ids: Optional[Set[int]] = None,
) -> List[Any]:
    """
    Cycle-safe BFS returning the full connected component of active ImportFile rows
    linked via ``parent_import_file_id``.

    - ``parent_overrides`` maps ``import_file_id -> hypothetical parent_import_file_id`` so
      pre-commit checks evaluate the graph AFTER a proposed reparent without mutating rows.
    - ``virtual_active_ids`` allows treating a specific row (e.g. a file being restored) as
      active during traversal.
    - ``virtual_inactive_ids`` allows treating a specific row (e.g. a file being soft-deleted)
      as inactive during traversal.
    """
    if not seed_file_id:
        return []

    from modules.import_files.model import ImportFile

    overrides = parent_overrides or {}
    v_active = virtual_active_ids or set()
    v_inactive = virtual_inactive_ids or set()
    visited_ids: Set[int] = set()
    queue: List[int] = [int(seed_file_id)]
    result: List[Any] = []

    while queue:
        current_id = queue.pop(0)
        if current_id in visited_ids or current_id in v_inactive:
            continue
        visited_ids.add(current_id)

        query = db.query(ImportFile).filter(ImportFile.import_file_id == current_id)
        if current_id not in v_active:
            query = query.filter(ImportFile.is_active.is_(True))
        node = query.first()
        if node is None:
            continue
        result.append(node)

        eff_parent = overrides[current_id] if current_id in overrides else node.parent_import_file_id
        if eff_parent and int(eff_parent) not in visited_ids:
            queue.append(int(eff_parent))

        children = (
            db.query(ImportFile.import_file_id)
            .filter(
                ImportFile.parent_import_file_id == current_id,
                ImportFile.is_active.is_(True),
            )
            .all()
        )
        for (child_id,) in children:
            if child_id is None:
                continue
            cid = int(child_id)
            if cid in overrides and overrides[cid] != current_id:
                continue
            if cid not in visited_ids:
                queue.append(cid)

        for ov_id, ov_parent in overrides.items():
            if ov_parent is not None and int(ov_parent) == current_id and int(ov_id) not in visited_ids:
                queue.append(int(ov_id))

    return result


def _raise_doc_acid_conflict(clean_acid: str, conflict_code: str, *, source: str = "import_file") -> None:
    from modules.common.acid_rules import mask_acid

    masked = mask_acid(clean_acid)
    if source == "acid_session":
        message = (
            f"رقم الـ ACID ({masked}) مسجل بالفعل في جلسة تسجيل نشطة أخرى غير مرتبطة "
            f"({conflict_code})."
        )
    else:
        message = (
            f"رقم الـ ACID ({masked}) مستخدم بالفعل في ملف استيراد نشط آخر غير مرتبط "
            f"({conflict_code})."
        )
    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail={
            "code": "DOC_ACID_CONFLICT",
            "message": message,
            "acid_number": masked,
            "current_acid_number": masked,
            "import_file_code": conflict_code,
        },
    )


def validate_no_duplicate_import_file_acid(
    db: Session,
    acid_number: Optional[str],
    *,
    current_file_id: Optional[int] = None,
    parent_import_file_id: Optional[int] = None,
    treat_current_as_active: bool = False,
) -> None:
    """
    F32:13 / ACID-CROSS-TABLE — Prevents two active ImportFiles in DIFFERENT / unrelated
    connected components (via ``parent_import_file_id``) — OR an active ImportFile and an
    unrelated / orphan active AcidRegistrationSession — from sharing the same normalized
    issued 19-digit ACID.

    Rules:
    - Placeholders ('', 'PENDING', 'REQUESTED', 'DRAFT', None) and non-19-digit values are skipped.
    - Soft-deleted (is_active=False) ImportFiles and AcidRegistrationSessions are ignored both
      as conflict targets and as graph bridges.
    - Two active records in the same split-shipment connected component (parent<->child,
      sibling<->sibling, grandchild<->root) or belonging to the same ImportFile ARE allowed
      to share the same normalized ACID.
    - Orphan active AcidRegistrationSessions (import_file_id=None) holding the ACID always
      block unrelated/non-split ImportFile writes.
    - Any collision across different components raises HTTP 409 DOC_ACID_CONFLICT with masked ACID.
    """
    from sqlalchemy import func

    from modules.common.acid_rules import is_valid_issued_acid, normalize_acid_value
    from modules.import_documentation.model import AcidRegistrationSession
    from modules.import_files.model import ImportFile

    clean_acid = normalize_acid_value(acid_number)
    if not is_valid_issued_acid(clean_acid):
        return

    query = db.query(
        ImportFile.import_file_id,
        ImportFile.import_file_code,
        ImportFile.custom_file_number,
        ImportFile.acid_number,
    ).filter(
        ImportFile.is_active.is_(True),
        ImportFile.acid_number.isnot(None),
        ImportFile.acid_number != "",
    )
    if current_file_id is not None:
        query = query.filter(ImportFile.import_file_id != current_file_id)

    matches = [
        row for row in query.all() if normalize_acid_value(row.acid_number) == clean_acid
    ]

    session_query = db.query(
        AcidRegistrationSession.acid_id,
        AcidRegistrationSession.acid_code,
        AcidRegistrationSession.acid_number,
        AcidRegistrationSession.import_file_id,
    ).filter(
        AcidRegistrationSession.is_active.is_(True),
        AcidRegistrationSession.acid_number.isnot(None),
        AcidRegistrationSession.acid_number != "",
        ~func.upper(func.trim(AcidRegistrationSession.acid_number)).in_(
            ("PENDING", "REQUESTED", "DRAFT")
        ),
    )
    session_matches = [
        row
        for row in session_query.all()
        if normalize_acid_value(row.acid_number) == clean_acid
    ]

    if not matches and not session_matches:
        return

    allowed_ids: Set[int] = set()
    if current_file_id is not None:
        overrides: Dict[int, Optional[int]] = {int(current_file_id): parent_import_file_id}
        v_active = {int(current_file_id)} if treat_current_as_active else set()
        group = collect_split_group_files(
            db,
            current_file_id,
            parent_overrides=overrides,
            virtual_active_ids=v_active,
        )
        allowed_ids = {int(f.import_file_id) for f in group}
    elif parent_import_file_id:
        group = collect_split_group_files(db, parent_import_file_id)
        allowed_ids = {int(f.import_file_id) for f in group}

    for row in matches:
        if int(row.import_file_id) not in allowed_ids:
            conflict_code = row.import_file_code or row.custom_file_number or f"IMP-{row.import_file_id}"
            _raise_doc_acid_conflict(clean_acid, conflict_code, source="import_file")

    for srow in session_matches:
        owner_file_id = int(srow.import_file_id) if srow.import_file_id is not None else None
        if owner_file_id is not None and (
            (current_file_id is not None and owner_file_id == int(current_file_id))
            or owner_file_id in allowed_ids
        ):
            continue
        conflict_code = srow.acid_code or f"ACID-{srow.acid_id}"
        _raise_doc_acid_conflict(clean_acid, conflict_code, source="acid_session")


def _check_component_acid_connectivity(
    db: Session,
    by_acid: Dict[str, List[Any]],
    *,
    parent_overrides: Optional[Dict[int, Optional[int]]] = None,
    virtual_inactive_ids: Optional[Set[int]] = None,
) -> None:
    for clean_acid, members in by_acid.items():
        if len(members) <= 1:
            continue
        anchor = members[0]
        reachable_ids = {
            int(f.import_file_id)
            for f in collect_split_group_files(
                db,
                anchor.import_file_id,
                parent_overrides=parent_overrides,
                virtual_inactive_ids=virtual_inactive_ids,
            )
        }
        for other in members[1:]:
            if int(other.import_file_id) not in reachable_ids:
                conflict_code = other.import_file_code or other.custom_file_number or f"IMP-{other.import_file_id}"
                _raise_doc_acid_conflict(clean_acid, conflict_code)


def validate_reparent_acid_integrity(
    db: Session,
    existing_file: Any,
    new_parent_import_file_id: Optional[int],
    *,
    acid_override: Optional[str] = ...,
) -> None:
    """
    Prevents reparenting an ImportFile (e.g. detaching a child or moving a bridge node in
    A <- B <- C) when doing so would separate two active ImportFiles that share the same
    normalized issued 19-digit ACID into disconnected components.
    """
    from modules.common.acid_rules import is_valid_issued_acid, normalize_acid_value

    old_parent_id = getattr(existing_file, "parent_import_file_id", None)
    if new_parent_import_file_id == old_parent_id:
        return

    file_id = int(existing_file.import_file_id)
    old_component = collect_split_group_files(db, file_id)
    if len(old_component) <= 1:
        return

    by_acid: Dict[str, List[Any]] = {}
    for member in old_component:
        raw_acid = (
            acid_override
            if (int(member.import_file_id) == file_id and acid_override is not ...)
            else member.acid_number
        )
        clean_acid = normalize_acid_value(raw_acid)
        if not is_valid_issued_acid(clean_acid):
            continue
        by_acid.setdefault(clean_acid, []).append(member)

    _check_component_acid_connectivity(
        db,
        by_acid,
        parent_overrides={file_id: new_parent_import_file_id},
    )


def validate_soft_delete_acid_integrity(db: Session, existing_file: Any) -> None:
    """
    Prevents soft-deleting an intermediate bridge ImportFile (e.g. B in A <- B <- C)
    when doing so would leave two remaining active ImportFiles sharing the same
    normalized issued 19-digit ACID in disconnected components.
    """
    from modules.common.acid_rules import is_valid_issued_acid, normalize_acid_value

    file_id = int(existing_file.import_file_id)
    old_component = collect_split_group_files(db, file_id)
    if len(old_component) <= 2:
        return

    by_acid: Dict[str, List[Any]] = {}
    for member in old_component:
        if int(member.import_file_id) == file_id:
            continue
        clean_acid = normalize_acid_value(member.acid_number)
        if not is_valid_issued_acid(clean_acid):
            continue
        by_acid.setdefault(clean_acid, []).append(member)

    _check_component_acid_connectivity(
        db,
        by_acid,
        virtual_inactive_ids={file_id},
    )


