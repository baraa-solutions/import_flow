"""
Smart Inspection Decision Gate & Customs Precedents Engine
Evaluates Egyptian customs pre-shipment inspection requirement based on:
1. HS Code regulatory matrix (GOEIC, Decree 43, etc.)
2. Exporter Decree 43 registration & White List status
3. Historical customs clearance and conformity precedents (Declaration 46 & PSI)
"""

from datetime import date, datetime, timezone
from typing import List, Optional, Set
from fastapi import HTTPException, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from modules.common.registration_validity import evaluate_registration_validity

from modules.customs_clearance.model import CustomsClearanceRecord
from modules.import_files.import_file_lifecycle_service import (
    calculate_progress_percent,
    get_next_unskipped_step,
)
from modules.import_files.model import ImportFile
from modules.purchase_orders.model import POLineItem, PurchaseOrder
from modules.regulatory_matrix.repository import RegulatoryMatrixRepository
from modules.suppliers.model import Supplier
from modules.vendor_quality.model import VendorQualityAndPSI
from modules.vendor_quality.schemas import (
    ApplyInspectionDecisionRequest,
    ApplyInspectionDecisionResponse,
    CustomsPrecedentItem,
    InspectionGateEvaluateRequest,
    InspectionGateResult,
)

# Standard HS Code prefixes subject to GOEIC pre-shipment inspection under Egyptian trade decrees
GOEIC_REGULATED_PREFIXES = (
    "3907", "3923", "3924",  # Plastics and table items
    "4011",                  # Tires
    "61", "62", "63",        # Garments, textiles, carpets
    "64",                    # Footwear
    "69",                    # Ceramics and porcelain
    "7013",                  # Glassware
    "72", "73",              # Iron, steel, household articles
    "8414", "8415", "8418", "8421", "8422", "8450",  # Home appliances
    "8508", "8509", "8516",  # Small electrical appliances
    "9401", "9403", "9405",  # Furniture and lighting
    "9503",                  # Toys
)


def get_customs_precedents(
    db: Session,
    supplier_id: Optional[int] = None,
    hs_code: Optional[str] = None,
    import_file_id: Optional[int] = None,
) -> List[CustomsPrecedentItem]:
    """
    Retrieves previous customs releases, Declaration 46 records, and passed PSI inspections
    for this supplier / HS Code combination to establish conformity precedents.
    """
    precedents: List[CustomsPrecedentItem] = []
    seen_files: Set[int] = set()

    # 1. Query CustomsClearanceRecord joined with ImportFile
    cc_query = (
        db.query(CustomsClearanceRecord, ImportFile)
        .join(ImportFile, CustomsClearanceRecord.import_file_id == ImportFile.import_file_id)
        .filter(CustomsClearanceRecord.declaration_46_no.isnot(None))
    )

    if import_file_id:
        cc_query = cc_query.filter(CustomsClearanceRecord.import_file_id != import_file_id)

    if supplier_id:
        cc_query = cc_query.filter(ImportFile.supplier_id == supplier_id)

    if hs_code:
        clean_code = hs_code.replace(".", "").strip()
        cc_query = cc_query.filter(
            or_(
                ImportFile.hs_code == hs_code,
                ImportFile.hs_code.like(f"{clean_code[:4]}%"),
            )
        )

    cc_records = (
        cc_query.order_by(
            CustomsClearanceRecord.declaration_46_date.desc(),
            CustomsClearanceRecord.customs_clearance_id.desc(),
        )
        .limit(15)
        .all()
    )

    for cc, imp in cc_records:
        seen_files.add(imp.import_file_id)
        precedents.append(
            CustomsPrecedentItem(
                import_file_id=imp.import_file_id,
                import_file_code=imp.import_file_code,
                supplier_name=imp.supplier_name,
                hs_code=imp.hs_code,
                declaration_46_no=cc.declaration_46_no,
                declaration_46_date=cc.declaration_46_date.strftime("%Y-%m-%d")
                if cc.declaration_46_date
                else None,
                psi_agency=cc.inspection_type or "GOEIC",
                psi_certificate_number=cc.goeic_certificate_no,
                psi_result=cc.sample_test_status or cc.inspection_result,
                is_sample_drawn=bool(cc.is_sample_drawn),
                sampling_record_no=cc.sampling_record_no,
                sample_test_status=cc.sample_test_status,
                release_date=cc.declaration_46_date.strftime("%Y-%m-%d")
                if cc.declaration_46_date
                else None,
            )
        )

    # 2. Query VendorQualityAndPSI passed/waived records
    psi_query = (
        db.query(VendorQualityAndPSI, ImportFile)
        .outerjoin(ImportFile, VendorQualityAndPSI.import_file_id == ImportFile.import_file_id)
        .filter(
            VendorQualityAndPSI.is_active.is_(True),
            VendorQualityAndPSI.is_deleted.is_(False),
            VendorQualityAndPSI.psi_result.in_(["PASSED", "PASSED_WITH_CONDITIONS", "WAIVED"]),
        )
    )

    if import_file_id:
        psi_query = psi_query.filter(VendorQualityAndPSI.import_file_id != import_file_id)

    if supplier_id:
        psi_query = psi_query.filter(VendorQualityAndPSI.vendor_id == supplier_id)

    psi_records = (
        psi_query.order_by(
            VendorQualityAndPSI.inspection_date.desc(),
            VendorQualityAndPSI.id.desc(),
        )
        .limit(10)
        .all()
    )

    for psi, imp in psi_records:
        f_id = imp.import_file_id if imp else (psi.import_file_id or 0)
        if f_id in seen_files:
            continue
        seen_files.add(f_id)

        precedents.append(
            CustomsPrecedentItem(
                import_file_id=f_id,
                import_file_code=imp.import_file_code if imp else f"FILE-{f_id}",
                supplier_name=psi.vendor_name,
                hs_code=imp.hs_code if imp else None,
                declaration_46_no=None,
                declaration_46_date=None,
                psi_agency=psi.inspection_agency,
                psi_certificate_number=psi.psi_certificate_number,
                psi_result=psi.psi_result,
                is_sample_drawn=False,
                sampling_record_no=None,
                sample_test_status="Pre-Shipment Passed",
                release_date=psi.inspection_date.strftime("%Y-%m-%d")
                if psi.inspection_date
                else None,
            )
        )

    return precedents


def evaluate_inspection_gate(
    db: Session,
    req: InspectionGateEvaluateRequest,
    reference_date: Optional[date] = None,
) -> InspectionGateResult:
    """
    Evaluates mandatory inspection status against Egyptian GOEIC / Decree 43 rules,
    supplier registration status, and previous customs precedents.
    """
    import_file: Optional[ImportFile] = None
    purchase_order: Optional[PurchaseOrder] = None
    supplier: Optional[Supplier] = None

    # 1. Resolve Import File
    if req.import_file_id:
        import_file = (
            db.query(ImportFile)
            .filter(ImportFile.import_file_id == req.import_file_id)
            .first()
        )

    # 2. Resolve Purchase Order
    if req.purchase_order_id:
        purchase_order = (
            db.query(PurchaseOrder)
            .filter(PurchaseOrder.po_id == req.purchase_order_id)
            .first()
        )
    elif import_file and import_file.po_ids and len(import_file.po_ids) > 0:
        first_po_id = import_file.po_ids[0]
        purchase_order = (
            db.query(PurchaseOrder)
            .filter(PurchaseOrder.po_id == first_po_id)
            .first()
        )

    # 3. Resolve Supplier
    resolved_supplier_id = (
        req.vendor_id
        or (import_file.supplier_id if import_file else None)
        or (purchase_order.supplier_id if purchase_order else None)
    )

    if resolved_supplier_id:
        supplier = (
            db.query(Supplier)
            .filter(Supplier.supplier_id == resolved_supplier_id)
            .first()
        )
    elif import_file and import_file.supplier_name:
        supplier = (
            db.query(Supplier)
            .filter(Supplier.company_name.ilike(f"%{import_file.supplier_name.strip()}%"))
            .first()
        )

    # 4. Resolve HS Codes
    hs_codes_set: Set[str] = set()
    if req.hs_code:
        hs_codes_set.add(req.hs_code.strip())
    if import_file and import_file.hs_code:
        hs_codes_set.add(import_file.hs_code.strip())
    if purchase_order:
        items = (
            db.query(POLineItem)
            .filter(POLineItem.po_id == purchase_order.po_id)
            .all()
        )
        for item in items:
            if item.hs_code:
                hs_codes_set.add(item.hs_code.strip())

    hs_codes_list = sorted(list(hs_codes_set))

    # 5. Check Regulatory Requirements (GOEIC / Matrix)
    reg_repo = RegulatoryMatrixRepository(db)
    requires_psi_regulatory = False
    reg_agency = "GOEIC"
    reg_notes = "خاضع لرقابة الهيئة العامة للرقابة على الصادرات والواردات (GOEIC)"

    for code in hs_codes_list:
        clean = code.replace(".", "").strip()
        # Check DB Matrix
        reqs = reg_repo.get_by_hs_code(code)
        for r in reqs:
            if r.is_mandatory and (
                r.stage_timing in ("PRE_ARRIVAL", "PRE_SHIPMENT", "PORT_ARRIVAL")
                or r.inspection_type in ("PHYSICAL_INSPECTION", "LAB_SAMPLING", "DOCUMENTARY_CHECK")
                or r.agency_code in ("GOEIC", "NFSA", "NTRA")
            ):
                requires_psi_regulatory = True
                reg_agency = r.agency_code
                reg_notes = r.regulatory_notes or f"خاضع لرقابة جهة ({r.agency_name_ar})"
                break

        if requires_psi_regulatory:
            break

        # Fallback to standard Egyptian GOEIC prefixes
        if any(clean.startswith(prefix.replace(".", "")) for prefix in GOEIC_REGULATED_PREFIXES):
            requires_psi_regulatory = True
            break

    # If no HS codes provided or none matched, non-regulated
    if not hs_codes_list:
        requires_psi_regulatory = False

    # 6. Supplier Compliance Status via shared registration validity evaluator
    d43_val = evaluate_registration_validity(
        bool(supplier and supplier.registered_decree_43),
        getattr(supplier, "decree_43_expiry", None) if supplier else None,
        reference_date=reference_date,
        registration_type="DECREE_43",
    )
    wl_val = evaluate_registration_validity(
        bool(supplier and supplier.white_list_registered),
        getattr(supplier, "white_list_expiry", None) if supplier else None,
        reference_date=reference_date,
        registration_type="WHITE_LIST_770",
    )
    is_decree_43 = d43_val.is_valid
    is_white_list = wl_val.is_valid
    has_iso = bool(supplier and (supplier.has_iso or supplier.has_iso_9001))
    iso_number = supplier.iso_9001_number if supplier else None

    alerts: List[dict] = []
    if d43_val.alert_code:
        alerts.append({
            "level": d43_val.alert_level,
            "code": d43_val.alert_code,
            "registration_type": "DECREE_43",
            "status": d43_val.status,
            "message": d43_val.message,
            "message_ar": d43_val.message_ar,
        })
    if wl_val.alert_code:
        alerts.append({
            "level": wl_val.alert_level,
            "code": wl_val.alert_code,
            "registration_type": "WHITE_LIST_770",
            "status": wl_val.status,
            "message": wl_val.message,
            "message_ar": wl_val.message_ar,
        })

    # 7. Check Historical Customs Precedents
    precedents = get_customs_precedents(
        db=db,
        supplier_id=supplier.supplier_id if supplier else None,
        hs_code=hs_codes_list[0] if hs_codes_list else None,
        import_file_id=import_file.import_file_id if import_file else None,
    )
    precedents_count = len(precedents)
    precedent_found = precedents_count > 0
    precedent_details = precedents[0] if precedent_found else None

    # 8. Decision Gate Engine
    if not requires_psi_regulatory:
        decision = "EXEMPT_NON_REGULATED"
        decision_badge = "EXEMPT"
        action = "AUTO_SKIP"
        reason_ar = "الصنف غير خاضع للفحص المسبق أو الرقابة الإلزامية بهيئة الرقابة على الصادرات والواردات (GOEIC)."
        reason_en = "Goods are not subject to mandatory pre-shipment inspection by regulatory bodies."
    elif is_decree_43 and is_white_list:
        decision = "EXEMPT_WHITE_LIST"
        decision_badge = "WHITE_LIST"
        action = "ALLOW_MANUFACTURER_CERT"
        reason_ar = "المورد مسجل رسمياً بالقرار 43 / القائمة البيضاء بهيئة الرقابة - يُكتفى بشهادة جودة المصنع للاعتماد المسبق."
        reason_en = "Supplier is registered under Decree 43 / White List - Manufacturer Certificate of Conformity is sufficient."
    elif precedent_found:
        decision = "VALID_PRECEDENT_EXISTS"
        decision_badge = "PRECEDENT"
        action = "AUTO_PASS_WITH_REF"
        reason_ar = "توجد سابقة إفراج جمركي ومطابقة سابقة لنفس المورد والصنف - يجوز الاعتماد والاستناد لسابقة الإفراج."
        reason_en = "A valid customs clearance and conformity precedent exists for this supplier and commodity."
    else:
        decision = "MANDATORY_PSI"
        decision_badge = "MANDATORY"
        action = "REQUIRE_PSI_CERTIFICATE"
        reason_ar = "البند خاضع للرقابة الإلزامية والمورد غير مسجل بالقائمة البيضاء ولا توجد سوابق إفراج - يلزم شهادة فحص ما قبل الشحن (SGS / BV / Cotecna)."
        reason_en = "Mandatory pre-shipment inspection required by accredited agency (SGS/BV/Cotecna) prior to dispatch."

    return InspectionGateResult(
        decision=decision,
        decision_badge=decision_badge,
        action=action,
        reason_ar=reason_ar,
        reason_en=reason_en,
        import_file_id=import_file.import_file_id if import_file else None,
        import_file_code=import_file.import_file_code if import_file else None,
        purchase_order_id=purchase_order.po_id if purchase_order else None,
        po_number=purchase_order.po_number if purchase_order else (import_file.po_number if import_file else None),
        supplier_id=supplier.supplier_id if supplier else None,
        supplier_name=supplier.company_name if supplier else (import_file.supplier_name if import_file else "Unknown Supplier"),
        is_decree_43=is_decree_43,
        is_white_list=is_white_list,
        has_iso=has_iso,
        iso_number=iso_number,
        hs_codes=hs_codes_list,
        requires_psi_regulatory=requires_psi_regulatory,
        regulatory_agency=reg_agency if requires_psi_regulatory else None,
        regulatory_notes=reg_notes if requires_psi_regulatory else None,
        precedent_found=precedent_found,
        precedent_details=precedent_details,
        precedents_count=precedents_count,
        alerts=alerts,
    )


def apply_inspection_decision(
    db: Session,
    req: ApplyInspectionDecisionRequest,
    current_user_id: Optional[int] = None,
) -> ApplyInspectionDecisionResponse:
    """
    Applies the inspection gate decision:
    1. Creates/updates VendorQualityAndPSI record with WAIVED or PENDING.
    2. Synchronizes the ImportFile lifecycle board (skips STEP_08_COC if waived, recalculates progress).
    """
    import_file = (
        db.query(ImportFile)
        .filter(ImportFile.import_file_id == req.import_file_id)
        .first()
    )
    if not import_file:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Import file #{req.import_file_id} not found.",
        )

    is_waived = req.action in ("AUTO_SKIP", "ALLOW_MANUFACTURER_CERT", "AUTO_PASS_WITH_REF")
    psi_result = "WAIVED" if is_waived else "PENDING"
    agency = "GOEIC_EXEMPTION" if is_waived else "SGS"

    # 1. Locate or create VendorQualityAndPSI record
    existing_record = (
        db.query(VendorQualityAndPSI)
        .filter(
            VendorQualityAndPSI.import_file_id == req.import_file_id,
            VendorQualityAndPSI.is_active.is_(True),
            VendorQualityAndPSI.is_deleted.is_(False),
        )
        .first()
    )

    if existing_record:
        record = existing_record
        record.psi_result = psi_result
        record.inspection_agency = agency
        notes_prefix = record.inspector_notes or ""
        record.inspector_notes = f"{notes_prefix}\n[Gate Decision]: {req.decision} -> {req.action}. {req.notes or ''}".strip()
        record.updated_at = datetime.now(timezone.utc)
    else:
        # Generate new assessment code
        current_year = datetime.now(timezone.utc).year
        seq_count = (
            db.query(VendorQualityAndPSI)
            .filter(VendorQualityAndPSI.assessment_code.like(f"PSI-{current_year}-%"))
            .count()
            + 1
        )
        code = f"PSI-{current_year}-{seq_count:04d}"

        record = VendorQualityAndPSI(
            assessment_code=code,
            vendor_id=import_file.supplier_id,
            vendor_name=import_file.supplier_name,
            purchase_order_id=req.purchase_order_id
            or (import_file.po_ids[0] if import_file.po_ids else None),
            import_file_id=import_file.import_file_id,
            inspection_agency=agency,
            psi_certificate_number=f"EXEMPT-{code}" if is_waived else None,
            psi_result=psi_result,
            quality_score=100.0 if is_waived else 85.0,
            delivery_timeliness_score=100.0,
            documentation_accuracy_score=100.0,
            compliance_score=100.0,
            overall_vendor_rating=100.0 if is_waived else 85.0,
            rating_grade="A" if is_waived else "B",
            corrective_action_required=False,
            inspector_notes=f"[Gate Decision]: {req.decision} -> {req.action}. {req.notes or ''}".strip(),
            created_by_user_id=current_user_id,
        )
        db.add(record)

    # 2. Synchronize ImportFile Lifecycle Board
    stage_updated = False
    if is_waived:
        skipped = list(import_file.skipped_stages or [])
        if "STEP_08_COC" not in skipped:
            skipped.append("STEP_08_COC")
            import_file.skipped_stages = skipped
            stage_updated = True

        # If current step is STEP_08_COC, advance to the next unskipped step
        if import_file.current_step_code == "STEP_08_COC":
            next_step = get_next_unskipped_step("STEP_08_COC", skipped)
            if next_step:
                import_file.current_step_code = next_step
                stage_updated = True

        # Recalculate progress percent
        import_file.progress_percent = calculate_progress_percent(
            current_step=import_file.current_step_code or "STEP_01",
            skipped_stages=skipped,
            status_str=import_file.status,
        )

    file_note = import_file.notes or ""
    import_file.notes = f"{file_note}\n[PSI Gate]: {req.decision} ({req.action}) applied on {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M')}".strip()

    db.commit()
    db.refresh(record)

    msg_ar = (
        "تم اعتماد إعفاء الفحص المسبق وتخطي الخطوة في لوحة تتبع الشحنة بنجاح"
        if is_waived
        else "تم تسجيل متطلب الفحص المسبق الإلزامي وجارٍ انتظار استلام شهادة الفحص"
    )
    msg_en = (
        "Pre-shipment inspection exemption approved and lifecycle stage skipped successfully."
        if is_waived
        else "Mandatory pre-shipment inspection logged and awaiting certificate."
    )

    return ApplyInspectionDecisionResponse(
        success=True,
        message_ar=msg_ar,
        message_en=msg_en,
        assessment_id=record.id,
        assessment_code=record.assessment_code,
        psi_result=record.psi_result,
        stage_updated=stage_updated,
    )
