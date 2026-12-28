"""
Smart Inspection Decision Gate & Customs Precedents Engine
Evaluates Egyptian customs pre-shipment inspection requirement based on:
1. HS Code regulatory matrix (GOEIC, Decree 43, etc.)
2. Exporter Decree 43 registration & White List status
3. Historical customs clearance and conformity precedents (Declaration 46 & PSI)
"""

from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import List, Optional, Set
from fastapi import HTTPException, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from modules.common.registration_validity import evaluate_registration_validity

from modules.customs_clearance.model import CustomsClearanceRecord
from modules.goeic.model import evaluate_whitelist_item_scope, parse_approved_brands
from modules.import_files.import_file_lifecycle_service import (
    calculate_progress_percent,
    get_next_unskipped_step,
)
from modules.import_files.model import ImportFile
from modules.purchase_orders.model import PackingListItem, POLineItem, PurchaseOrder
from modules.regulatory_matrix.repository import RegulatoryMatrixRepository
from modules.suppliers.model import Supplier
from modules.vendor_quality.model import VendorQualityAndPSI
from modules.vendor_quality.schemas import (
    ApplyInspectionDecisionRequest,
    ApplyInspectionDecisionResponse,
    CustomsPrecedentItem,
    InspectionGateEvaluateRequest,
    InspectionGateItemInput,
    InspectionGateResult,
    InspectionItemDecision,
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


def _check_hs_regulated(
    reg_repo: RegulatoryMatrixRepository,
    code: str,
) -> tuple[bool, str, str]:
    clean = code.replace(".", "").strip()
    default_notes = "خاضع لرقابة الهيئة العامة للرقابة على الصادرات والواردات (GOEIC)"
    reqs = reg_repo.get_by_hs_code(code)
    for r in reqs:
        if r.is_mandatory and (
            r.stage_timing in ("PRE_ARRIVAL", "PRE_SHIPMENT", "PORT_ARRIVAL")
            or r.inspection_type in ("PHYSICAL_INSPECTION", "LAB_SAMPLING", "DOCUMENTARY_CHECK")
            or r.agency_code in ("GOEIC", "NFSA", "NTRA")
        ):
            return (True, r.agency_code, r.regulatory_notes or f"خاضع لرقابة جهة ({r.agency_name_ar})")

    if any(clean.startswith(prefix.replace(".", "")) for prefix in GOEIC_REGULATED_PREFIXES):
        return (True, "GOEIC", default_notes)
    return (False, "GOEIC", default_notes)


def _collect_shipment_items(
    db: Session,
    req: InspectionGateEvaluateRequest,
    import_file: Optional[ImportFile],
    purchase_order: Optional[PurchaseOrder],
) -> List[InspectionGateItemInput]:
    if req.items is not None:
        return [i for i in req.items if i.hs_code and i.hs_code.strip()]

    collected: List[InspectionGateItemInput] = []
    if req.hs_code and req.hs_code.strip():
        collected.append(InspectionGateItemInput(
            hs_code=req.hs_code.strip(),
            factory_name=req.manufacturer_name,
            country_of_origin=req.country_of_origin,
        ))
    if import_file and import_file.hs_code and import_file.hs_code.strip():
        collected.append(InspectionGateItemInput(
            hs_code=import_file.hs_code.strip(),
            factory_name=req.manufacturer_name,
            country_of_origin=req.country_of_origin,
        ))

    if purchase_order:
        po_country = req.country_of_origin or purchase_order.country_of_origin
        po_lines = db.query(POLineItem).filter(POLineItem.po_id == purchase_order.po_id).all()
        for line in po_lines:
            code = line.tariff.hs_code if line.tariff else None
            if code and code.strip():
                collected.append(InspectionGateItemInput(
                    hs_code=code.strip(),
                    description=line.main_description,
                    factory_name=req.manufacturer_name,
                    country_of_origin=line.country_of_origin or po_country,
                ))
        packing_lines = db.query(PackingListItem).filter(PackingListItem.po_id == purchase_order.po_id).all()
        for p_line in packing_lines:
            if p_line.hs_code and p_line.hs_code.strip():
                collected.append(InspectionGateItemInput(
                    hs_code=p_line.hs_code.strip(),
                    description=p_line.main_description,
                    factory_name=req.manufacturer_name,
                    country_of_origin=po_country,
                ))

    unique: List[InspectionGateItemInput] = []
    seen: Set[tuple] = set()
    for item in collected:
        key = (item.hs_code, item.factory_name, item.country_of_origin)
        if key not in seen:
            seen.add(key)
            unique.append(item)
    return unique


def _evaluate_item_doctrine(
    item: InspectionGateItemInput,
    item_regulated: bool,
    supplier: Optional[Supplier],
    registered_industries: list,
    is_decree_43: bool,
    is_white_list: bool,
    d43_expired: bool,
    wl_expired: bool,
    iso_enabled: bool,
    is_iso_valid: bool,
) -> InspectionItemDecision:
    if not item_regulated:
        return InspectionItemDecision(
            hs_code=item.hs_code,
            description=item.description,
            factory_name=item.factory_name,
            brand_name=item.brand_name,
            country_of_origin=item.country_of_origin,
            requires_psi_regulatory=False,
            scope_status="NOT_REGULATED",
            requires_ilac=False,
            reason_ar=f"البند {item.hs_code} غير خاضع للفحص المسبق الإلزامي بهيئة الرقابة (GOEIC).",
            reason_en=f"Item {item.hs_code} is not subject to mandatory GOEIC pre-shipment inspection.",
        )

    if not is_decree_43:
        reason_en = (
            f"Item {item.hs_code}: supplier has no valid Decree 43 registration"
            f"{' (expired)' if d43_expired else ''}; an accredited ILAC certificate is required."
        )
        reason_ar = (
            f"البند {item.hs_code}: المورد غير مسجل أو قيد القرار 43 منتهٍ"
            f"{'' if d43_expired else ' (غير مفعل)'}؛ يلزم شهادة فحص ILAC معتمدة."
        )
        return InspectionItemDecision(
            hs_code=item.hs_code,
            description=item.description,
            factory_name=item.factory_name,
            country_of_origin=item.country_of_origin,
            requires_psi_regulatory=True,
            scope_status="MISSING_DECREE_43",
            requires_ilac=True,
            reason_ar=reason_ar,
            reason_en=reason_en,
        )

    if not is_white_list:
        status = "EXPIRED_WHITE_LIST" if wl_expired else "NOT_WHITELISTED"
        return InspectionItemDecision(
            hs_code=item.hs_code,
            description=item.description,
            factory_name=item.factory_name,
            country_of_origin=item.country_of_origin,
            requires_psi_regulatory=True,
            scope_status=status,
            requires_ilac=True,
            reason_ar=f"البند {item.hs_code}: المورد غير مدرج بقيد ساري في القائمة البيضاء؛ يلزم شهادة فحص ILAC معتمدة.",
            reason_en=f"Item {item.hs_code}: supplier does not hold a valid White List registration; an accredited ILAC certificate is required.",
        )

    if iso_enabled and not is_iso_valid:
        return InspectionItemDecision(
            hs_code=item.hs_code,
            description=item.description,
            factory_name=item.factory_name,
            country_of_origin=item.country_of_origin,
            requires_psi_regulatory=True,
            scope_status="EXPIRED_ISO",
            requires_ilac=True,
            reason_ar=f"البند {item.hs_code}: شهادة الآيزو الخاصة بالمورد منتهية الصلاحية؛ لا يُمنح الإعفاء ويلزم شهادة فحص ILAC معتمدة.",
            reason_en=f"Item {item.hs_code}: supplier ISO certificate has expired; whitelist exemption is denied and an accredited ILAC certificate is required.",
        )

    in_scope, scope_code = evaluate_whitelist_item_scope(
        registered_industries,
        item.hs_code,
        factory_name=item.factory_name,
        country_of_origin=item.country_of_origin,
        industry=item.industry,
    )
    if in_scope:
        status = "LEGACY_UNRESTRICTED" if scope_code == "LEGACY_UNRESTRICTED" else "IN_SCOPE"
        return InspectionItemDecision(
            hs_code=item.hs_code,
            description=item.description,
            factory_name=item.factory_name,
            country_of_origin=item.country_of_origin,
            requires_psi_regulatory=True,
            scope_status=status,
            requires_ilac=False,
            reason_ar=f"البند {item.hs_code} داخل نطاق الصناعات والمصانع المسجلة بقرار القائمة البيضاء - يُكتفى بشهادة مطابقة المصنع.",
            reason_en=f"Item {item.hs_code} is within the White List decree registered factory/industry scope - Manufacturer Certificate of Conformity is sufficient.",
        )

    if scope_code == "FACTORY_MISMATCH":
        reason_en = (
            f"Item {item.hs_code} matches the HS scope but factory '{item.factory_name or '-'}' "
            "is outside the White List decree registered factories; an accredited ILAC certificate is required even though the supplier is whitelisted."
        )
        reason_ar = (
            f"البند {item.hs_code} البند الجمركي مطابق لكن المصنع '{item.factory_name or '-'}' "
            "خارج المصانع المسجلة بقرار القائمة البيضاء؛ يلزم شهادة فحص ILAC معتمدة رغم تسجيل المورد بالقائمة البيضاء."
        )
        status = "OUT_OF_SCOPE_FACTORY"
    else:
        reason_en = (
            f"Item {item.hs_code} is outside the HS codes/industries registered under the supplier's White List decree; "
            "an accredited ILAC certificate is required even though the supplier is whitelisted."
        )
        reason_ar = (
            f"البند الجمركي {item.hs_code} خارج البنود والصناعات المسجلة بقرار القائمة البيضاء للمورد؛ "
            "يلزم شهادة فحص ILAC معتمدة رغم تسجيل المورد بالقائمة البيضاء."
        )
        status = "OUT_OF_SCOPE_HS"

    return InspectionItemDecision(
        hs_code=item.hs_code,
        description=item.description,
        factory_name=item.factory_name,
        brand_name=item.brand_name,
        country_of_origin=item.country_of_origin,
        requires_psi_regulatory=True,
        scope_status=status,
        requires_ilac=True,
        reason_ar=reason_ar,
        reason_en=reason_en,
    )


@dataclass(frozen=True)
class D04LineInspectionResult:
    """Result of the 5-rule D04 pre-shipment inspection evaluator (temporary/configurable rule)."""

    requirement: str  # 'REQUIRED' | 'NOT_REQUIRED' | 'UNDETERMINED'
    reason_code: str
    reason_ar: str
    reason_en: str
    is_temporary: bool = True
    rule_number: int = 0
    hs_code: Optional[str] = None


def evaluate_d04_line_inspection(
    db: Session,
    *,
    hs_code: Optional[str],
    supplier: Optional[Supplier],
    factory_name: Optional[str] = None,
    brand_name: Optional[str] = None,
    country_of_origin: Optional[str] = None,
    industry: Optional[str] = None,
    preferential_status: Optional[str] = None,
    reference_date: Optional[date] = None,
) -> D04LineInspectionResult:
    """Evaluate a single PO or Supplier Invoice line against the 5 D04 rules.

    Rules (temporary until owner finalizes):
      1. Non-regulated HS -> NOT_REQUIRED.
      2. Regulated + valid Decree 43 + NOT valid whitelist -> REQUIRED.
      3. Regulated + valid whitelist + valid ISO (when enabled) + matches all 4
         (factory_name, brand_name, hs_code, country_of_origin) -> NOT_REQUIRED.
      4. Regulated + outside whitelist scope OR preferential_status == 'NON_PREFERENTIAL' -> REQUIRED.
      5. Missing supplier / not Decree 43 / expired / missing required matching data -> UNDETERMINED.

    Historical customs precedents NEVER waive Rules 2 or 4.
    """
    clean_hs = (hs_code or "").strip()
    if not clean_hs:
        return D04LineInspectionResult(
            requirement="UNDETERMINED",
            reason_code="MISSING_HS_CODE",
            reason_ar="غير محدد (مؤقتاً): البند الجمركي (HS Code) غير مسجل على السطر.",
            reason_en="UNDETERMINED (temporary): HS code is missing on the line.",
            rule_number=5,
            hs_code=None,
        )

    reg_repo = RegulatoryMatrixRepository(db)
    is_regulated, _agency, _notes = _check_hs_regulated(reg_repo, clean_hs)

    # Rule 1: Non-regulated HS -> NOT_REQUIRED
    if not is_regulated:
        return D04LineInspectionResult(
            requirement="NOT_REQUIRED",
            reason_code="NOT_REGULATED",
            reason_ar=f"غير مطلوب (مؤقتاً): البند الجمركي {clean_hs} غير خاضع للفحص المسبق الإلزامي (GOEIC).",
            reason_en=f"NOT_REQUIRED (temporary): HS code {clean_hs} is not subject to mandatory GOEIC pre-shipment inspection.",
            rule_number=1,
            hs_code=clean_hs,
        )

    # Rule 5: Missing supplier
    if supplier is None:
        return D04LineInspectionResult(
            requirement="UNDETERMINED",
            reason_code="MISSING_SUPPLIER",
            reason_ar=f"غير محدد (مؤقتاً): البند {clean_hs} خاضع للرقابة ولكن بيانات المورد غير متوفرة.",
            reason_en=f"UNDETERMINED (temporary): HS code {clean_hs} is regulated, but supplier data is missing.",
            rule_number=5,
            hs_code=clean_hs,
        )

    # Rule 5: Decree 43 missing or expired (precedents NEVER waive this)
    d43_val = evaluate_registration_validity(
        bool(supplier.registered_decree_43),
        getattr(supplier, "decree_43_expiry", None),
        reference_date=reference_date,
        registration_type="DECREE_43",
    )
    if not d43_val.is_valid:
        if d43_val.status == "EXPIRED":
            return D04LineInspectionResult(
                requirement="UNDETERMINED",
                reason_code="EXPIRED_DECREE_43",
                reason_ar=f"غير محدد (مؤقتاً): تسجيل القرار 43 للمورد منتهي الصلاحية للبند {clean_hs}.",
                reason_en=f"UNDETERMINED (temporary): supplier Decree 43 registration is expired for HS code {clean_hs}.",
                rule_number=5,
                hs_code=clean_hs,
            )
        return D04LineInspectionResult(
            requirement="UNDETERMINED",
            reason_code="MISSING_DECREE_43",
            reason_ar=f"غير محدد (مؤقتاً): المورد غير مسجل بالقرار 43 للبند الخاضع {clean_hs}.",
            reason_en=f"UNDETERMINED (temporary): supplier is not registered under Decree 43 for regulated HS code {clean_hs}.",
            rule_number=5,
            hs_code=clean_hs,
        )

    # Rule 4 (origin branch): NON_PREFERENTIAL -> REQUIRED (precedents NEVER waive this)
    pref_norm = (preferential_status or "").strip().upper()
    if pref_norm == "NON_PREFERENTIAL":
        return D04LineInspectionResult(
            requirement="REQUIRED",
            reason_code="NON_PREFERENTIAL_ORIGIN",
            reason_ar=f"مطلوب (مؤقتاً): البند الخاضع {clean_hs} ذو منشأ غير تفضيلي (NON_PREFERENTIAL)؛ يلزم فحص قبل الشحن.",
            reason_en=f"REQUIRED (temporary): regulated HS code {clean_hs} has NON_PREFERENTIAL origin; pre-shipment inspection is required.",
            rule_number=4,
            hs_code=clean_hs,
        )

    # Rule 2: Valid Decree 43 + NOT valid whitelist -> REQUIRED (precedents NEVER waive this)
    wl_val = evaluate_registration_validity(
        bool(supplier.white_list_registered),
        getattr(supplier, "white_list_expiry", None),
        reference_date=reference_date,
        registration_type="WHITE_LIST_770",
    )
    if not wl_val.is_valid:
        if wl_val.status == "EXPIRED":
            return D04LineInspectionResult(
                requirement="REQUIRED",
                reason_code="EXPIRED_WHITE_LIST",
                reason_ar=f"مطلوب (مؤقتاً): البند {clean_hs} خاضع والمورد مسجل بالقرار 43 لكن قيد القائمة البيضاء منتهي الصلاحية.",
                reason_en=f"REQUIRED (temporary): HS code {clean_hs} is regulated and supplier has valid Decree 43, but White List registration is expired.",
                rule_number=2,
                hs_code=clean_hs,
            )
        return D04LineInspectionResult(
            requirement="REQUIRED",
            reason_code="NOT_WHITELISTED",
            reason_ar=f"مطلوب (مؤقتاً): البند {clean_hs} خاضع والمورد مسجل بالقرار 43 بدون قائمة بيضاء سارية.",
            reason_en=f"REQUIRED (temporary): HS code {clean_hs} is regulated and supplier holds valid Decree 43 without a valid White List registration.",
            rule_number=2,
            hs_code=clean_hs,
        )

    # Rule 5 (expired ISO when ISO is enabled on supplier)
    iso_enabled = bool(supplier.has_iso or supplier.has_iso_9001)
    if iso_enabled:
        iso_expiry = getattr(supplier, "iso_expiry", None) or getattr(supplier, "iso_9001_expiry", None)
        iso_val = evaluate_registration_validity(
            True,
            iso_expiry,
            reference_date=reference_date,
            registration_type="ISO",
        )
        if not iso_val.is_valid:
            return D04LineInspectionResult(
                requirement="UNDETERMINED",
                reason_code="EXPIRED_ISO",
                reason_ar=f"غير محدد (مؤقتاً): شهادة الآيزو الخاصة بالمورد منتهية الصلاحية للبند {clean_hs}؛ لا يُمنح إعفاء القائمة البيضاء.",
                reason_en=f"UNDETERMINED (temporary): supplier ISO certificate is expired for HS code {clean_hs}; White List exemption cannot be granted.",
                rule_number=5,
                hs_code=clean_hs,
            )

    # Rule 5: Check required 4-field matching inputs (factory, brand, HS, country of origin)
    clean_factory = (factory_name or "").strip()
    clean_brand = (brand_name or "").strip()
    clean_country = (country_of_origin or "").strip()
    missing_fields: List[str] = []
    if not clean_factory:
        missing_fields.append("factory_name")
    if not clean_brand:
        missing_fields.append("brand_name")
    if not clean_country:
        missing_fields.append("country_of_origin")
    if missing_fields:
        fields_str = ", ".join(missing_fields)
        return D04LineInspectionResult(
            requirement="UNDETERMINED",
            reason_code="MISSING_MATCH_DATA",
            reason_ar=f"غير محدد (مؤقتاً): بيانات المطابقة ناقصة للتحقق من شمول القائمة البيضاء ({fields_str}).",
            reason_en=f"UNDETERMINED (temporary): missing matching data required to verify White List scope ({fields_str}).",
            rule_number=5,
            hs_code=clean_hs,
        )

    registered_industries = supplier.parsed_white_list_registered_industries or []
    approved_brands = parse_approved_brands(getattr(supplier, "brands", None))
    missing_scope: List[str] = []
    if not registered_industries:
        missing_scope.append("white_list_registered_industries")
    if not approved_brands:
        missing_scope.append("brands")
    if missing_scope:
        scope_str = ", ".join(missing_scope)
        return D04LineInspectionResult(
            requirement="UNDETERMINED",
            reason_code="MISSING_WHITELIST_SCOPE_DATA",
            reason_ar=f"غير محدد (مؤقتاً): نطاق القائمة البيضاء المسجل على المورد ناقص ({scope_str}) للتحقق من الأربعة معايير.",
            reason_en=f"UNDETERMINED (temporary): supplier White List scope data is incomplete ({scope_str}) to verify all 4 matching fields.",
            rule_number=5,
            hs_code=clean_hs,
        )

    # Strict 4-field whitelist check (factory_name, brand_name, hs_code, country_of_origin)
    in_scope, scope_code = evaluate_whitelist_item_scope(
        registered_industries,
        clean_hs,
        factory_name=clean_factory,
        country_of_origin=clean_country,
        industry=industry,
        brand_name=clean_brand,
        approved_brands=approved_brands,
    )
    if in_scope:
        # D04 Rule 3 hardening: never treat a whitelist entry with blank factory, country, or hs_codes
        # as an explicit 4-field match; return UNDETERMINED when scope fields are incomplete.
        from modules.goeic.model import (
            canonical_country,
            match_hs_code,
            normalize_factory_name,
            normalize_industry_name,
        )

        req_factory = normalize_factory_name(clean_factory)
        req_country = canonical_country(clean_country)
        req_brand = normalize_industry_name(clean_brand)
        brand_matched = req_brand in {normalize_industry_name(b) for b in approved_brands if b}
        explicit_4field_match = False
        incomplete_entry_fields: List[str] = []

        for entry in registered_industries:
            entry_hs = entry.get("hs_codes") or []
            entry_factory = normalize_factory_name(entry.get("factory"))
            entry_country = canonical_country(entry.get("country"))
            if not entry_hs or not entry_factory or not entry_country:
                if not entry_hs:
                    incomplete_entry_fields.append("hs_codes")
                if not entry_factory:
                    incomplete_entry_fields.append("factory")
                if not entry_country:
                    incomplete_entry_fields.append("country")
                continue
            if (
                match_hs_code(entry_hs, clean_hs)
                and entry_factory == req_factory
                and entry_country == req_country
                and brand_matched
            ):
                explicit_4field_match = True
                break

        if not explicit_4field_match:
            missing_desc = ", ".join(sorted(set(incomplete_entry_fields))) or "factory/country/hs_codes"
            return D04LineInspectionResult(
                requirement="UNDETERMINED",
                reason_code="INCOMPLETE_WHITELIST_ENTRY",
                reason_ar=f"غير محدد (مؤقتاً): قيد القائمة البيضاء المطابق لا يحتوي على جميع الحقول الأربعة المطلوبة ({missing_desc}) للبند {clean_hs}.",
                reason_en=f"UNDETERMINED (temporary): matching White List entry is missing required fields ({missing_desc}) for HS code {clean_hs}.",
                rule_number=5,
                hs_code=clean_hs,
            )

        # Rule 3: Regulated + valid whitelist + valid ISO (when enabled) + all 4 explicitly match -> NOT_REQUIRED
        return D04LineInspectionResult(
            requirement="NOT_REQUIRED",
            reason_code="WHITELIST_MATCHED",
            reason_ar=f"غير مطلوب (مؤقتاً): البند {clean_hs} مطابق للقائمة البيضاء السارية في المعايير الأربعة (المصنع، العلامة، الصنف، بلد الصنع).",
            reason_en=f"NOT_REQUIRED (temporary): HS code {clean_hs} matches valid White List scope across all 4 criteria (factory, brand, HS, origin).",
            rule_number=3,
            hs_code=clean_hs,
        )

    # Rule 4: Outside whitelist scope -> REQUIRED (precedents NEVER waive this)
    if scope_code == "BRAND_MISMATCH":
        return D04LineInspectionResult(
            requirement="REQUIRED",
            reason_code="BRAND_MISMATCH",
            reason_ar=f"مطلوب (مؤقتاً): العلامة التجارية '{clean_brand}' خارج العلامات المعتمدة بالقائمة البيضاء للبند {clean_hs}.",
            reason_en=f"REQUIRED (temporary): brand '{clean_brand}' is outside the supplier's White List approved brands for HS code {clean_hs}.",
            rule_number=4,
            hs_code=clean_hs,
        )
    if scope_code == "FACTORY_MISMATCH":
        return D04LineInspectionResult(
            requirement="REQUIRED",
            reason_code="FACTORY_MISMATCH",
            reason_ar=f"مطلوب (مؤقتاً): المصنع أو بلد المنشأ ('{clean_factory}' / '{clean_country}') خارج نطاق القائمة البيضاء للبند {clean_hs}.",
            reason_en=f"REQUIRED (temporary): factory/origin ('{clean_factory}' / '{clean_country}') is outside the supplier's White List scope for HS code {clean_hs}.",
            rule_number=4,
            hs_code=clean_hs,
        )
    return D04LineInspectionResult(
        requirement="REQUIRED",
        reason_code="HS_MISMATCH",
        reason_ar=f"مطلوب (مؤقتاً): البند الجمركي {clean_hs} خارج البنود المسجلة بقرار القائمة البيضاء للمورد.",
        reason_en=f"REQUIRED (temporary): HS code {clean_hs} is outside the supplier's White List registered HS codes.",
        rule_number=4,
        hs_code=clean_hs,
    )


def evaluate_inspection_gate(
    db: Session,
    req: InspectionGateEvaluateRequest,
    reference_date: Optional[date] = None,
) -> InspectionGateResult:
    """
    Evaluates mandatory inspection status against Egyptian GOEIC / Decree 43 rules,
    supplier White List factory/industry scope, ISO expiry, and previous customs precedents.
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

    # 4. Collect Shipment Items & HS Codes
    shipment_items = _collect_shipment_items(db, req, import_file, purchase_order)
    hs_codes_list = sorted({item.hs_code.strip() for item in shipment_items})

    # 5. Check Regulatory Requirements (GOEIC / Matrix) per item
    reg_repo = RegulatoryMatrixRepository(db)
    requires_psi_regulatory = False
    reg_agency = "GOEIC"
    reg_notes = "خاضع لرقابة الهيئة العامة للرقابة على الصادرات والواردات (GOEIC)"
    item_regulated_map: dict[int, bool] = {}

    for idx, item in enumerate(shipment_items):
        is_reg, agency, notes = _check_hs_regulated(reg_repo, item.hs_code)
        item_regulated_map[idx] = is_reg
        if is_reg:
            requires_psi_regulatory = True
            reg_agency = agency
            reg_notes = notes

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

    iso_enabled = bool(supplier and (supplier.has_iso or supplier.has_iso_9001))
    iso_expiry = (
        (getattr(supplier, "iso_expiry", None) or getattr(supplier, "iso_9001_expiry", None))
        if supplier else None
    )
    iso_val = evaluate_registration_validity(
        iso_enabled,
        iso_expiry,
        reference_date=reference_date,
        registration_type="ISO",
    )
    is_iso_valid = bool(iso_enabled and iso_val.is_valid)
    has_iso = is_iso_valid
    iso_number = supplier.iso_9001_number if supplier else None

    alerts: List[dict] = []
    for reg_type, val in (("DECREE_43", d43_val), ("WHITE_LIST_770", wl_val), ("ISO", iso_val)):
        if val.alert_code:
            alerts.append({
                "level": val.alert_level,
                "code": val.alert_code,
                "registration_type": reg_type,
                "status": val.status,
                "message": val.message,
                "message_ar": val.message_ar,
            })

    registered_industries = (
        supplier.parsed_white_list_registered_industries if supplier else []
    )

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

    # 8. Per-item Shipment Doctrine & Decision Gate Engine
    item_decisions = [
        _evaluate_item_doctrine(
            item=item,
            item_regulated=item_regulated_map[idx],
            supplier=supplier,
            registered_industries=registered_industries,
            is_decree_43=is_decree_43,
            is_white_list=is_white_list,
            d43_expired=d43_val.status == "EXPIRED",
            wl_expired=wl_val.status == "EXPIRED",
            iso_enabled=iso_enabled,
            is_iso_valid=is_iso_valid,
        )
        for idx, item in enumerate(shipment_items)
    ]

    regulated_decisions = [d for d in item_decisions if d.requires_psi_regulatory]
    requires_ilac = any(d.requires_ilac for d in regulated_decisions)
    out_of_scope_items = [d for d in regulated_decisions if d.scope_status.startswith("OUT_OF_SCOPE")]

    if not requires_psi_regulatory:
        decision = "EXEMPT_NON_REGULATED"
        decision_badge = "EXEMPT"
        action = "AUTO_SKIP"
        reason_ar = "الصنف غير خاضع للفحص المسبق أو الرقابة الإلزامية بهيئة الرقابة على الصادرات والواردات (GOEIC)."
        reason_en = "Goods are not subject to mandatory pre-shipment inspection by regulatory bodies."
    elif not requires_ilac and regulated_decisions:
        decision = "EXEMPT_WHITE_LIST"
        decision_badge = "WHITE_LIST"
        action = "ALLOW_MANUFACTURER_CERT"
        reason_ar = "جميع الأصناف خاضعة لرقابة GOEIC ومشمولة بقيد المورد الساري في القرار 43 / القائمة البيضاء والصناعات المسجلة - يُكتفى بشهادة جودة المصنع."
        reason_en = "All regulated items fall within the supplier's valid Decree 43 / White List registered factory/industry scope - Manufacturer Certificate of Conformity is sufficient."
    elif precedent_found and not out_of_scope_items and not (is_decree_43 and is_white_list):
        decision = "VALID_PRECEDENT_EXISTS"
        decision_badge = "PRECEDENT"
        action = "AUTO_PASS_WITH_REF"
        reason_ar = "توجد سابقة إفراج جمركي ومطابقة سابقة لنفس المورد والصنف - يجوز الاعتماد والاستناد لسابقة الإفراج."
        reason_en = "A valid customs clearance and conformity precedent exists for this supplier and commodity."
    else:
        decision = "MANDATORY_PSI"
        decision_badge = "MANDATORY"
        action = "REQUIRE_PSI_CERTIFICATE"
        if out_of_scope_items:
            codes = ", ".join(d.hs_code for d in out_of_scope_items)
            reason_ar = f"الأصناف ({codes}) خارج نطاق الصناعات/المصانع المسجلة بقرار القائمة البيضاء للمورد - يلزم شهادة فحص ILAC معتمدة حتى قبل الشحن."
            reason_en = f"Item(s) ({codes}) fall outside the supplier's White List decree registered industries/factories - an accredited ILAC certificate is required prior to dispatch."
        elif is_decree_43 and is_white_list and iso_enabled and not is_iso_valid:
            reason_ar = "شهادة الآيزو الخاصة بالمورد منتهية الصلاحية - يلزم شهادة فحص ILAC معتمدة من جهة اعتماد (SGS / BV / Cotecna) قبل الشحن."
            reason_en = "Supplier ISO certificate has expired - an accredited ILAC pre-shipment inspection certificate (SGS / BV / Cotecna) is required prior to dispatch."
        else:
            reason_ar = "البند خاضع للرقابة الإلزامية والمورد غير مستوفٍ لشروط القائمة البيضاء ولا توجد سوابق إفراج - يلزم شهادة فحص ILAC معتمدة (SGS / BV / Cotecna)."
            reason_en = "Mandatory pre-shipment inspection required by an ILAC-accredited agency (SGS/BV/Cotecna) prior to dispatch."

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
        is_iso_valid=is_iso_valid,
        iso_expiry=iso_expiry,
        iso_status=iso_val.status,
        iso_number=iso_number,
        requires_ilac=requires_ilac,
        item_decisions=item_decisions,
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
