"""
Certificate of Origin (COO) and Inspection Certificate review service (Phase 3 - BP-018).
"""

import logging
import re
from datetime import date, datetime, timezone, timedelta
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple
from sqlalchemy.orm import Session
from fastapi import HTTPException, status

logger = logging.getLogger(__name__)

from modules.freight_booking.model import ShipmentBooking
from modules.import_companies.model import ImportCompany
from modules.cargo_shipping.model import CargoShippingRecord
from modules.suppliers.model import Supplier
from modules.import_documentation.model import POPackingReconciliationSession, DraftBLReviewSession, ShipmentDocumentItem, BankingDocumentSession, AcidRegistrationSession, CertificateOfOriginReviewSession, InspectionCertificateReviewSession, InvoiceBLMatchSession


from modules.import_documentation.model import (
    CertificateOfOriginReviewSession,
    InspectionCertificateReviewSession,
    AcidRegistrationSession,
    DraftBLReviewSession,
)
from modules.common.doc_sequence import resolve_on_board_date, parse_flexible_date
from modules.common.acid_rules import validate_acid_importer_tax_match
from modules.import_documentation.coo_sequence_rules import (
    detect_retrospective_issuance,
    validate_coo_date_sequence,
    validate_eur1_box2_trade_partners,
    validate_coo_validity_window,
    match_hs_heading,
    normalize_hs_digits,
)
from modules.import_files.model import ImportFile
from modules.freight_booking.model import ShipmentBooking
from modules.import_companies.model import ImportCompany
from modules.import_documentation.schemas import *
from modules.import_documentation.validators import validate_status
import modules.import_documentation.repository as repo
from modules.common.system_messages import coded_text, msg, render_en
from modules.common.enum_codes import Placeholder, finalize_structured_values
from modules.common.file_tracking import set_file_tracking
from modules.common.errors import CodedHTTPException, best_effort
from modules.common.validators import not_found, require_active
from modules.import_files.repository import codes_by_ids

from modules.import_documentation.ai_document_parser import (
    extract_coo_china_ccpit_text,
    extract_eur1_certificate_text,
    extract_standard_coo_text,
    extract_agadir_gafta_form_a_coo_text,
    extract_inspection_voc_certificate_text,
    extract_psi_certificate_text,
    extract_coa_certificate_text,
)
from modules.import_documentation.doc_comparison_engine import (
    compare_document_package_service,
    load_doc_comparison_config,
    normalize_unicode_digits,
    parse_normalized_number,
    resolve_latest_version_document,
)
from modules.import_documentation.material_exception_authority import (
    ensure_exception_for_material_discrepancies,
    extract_affected_fields_from_matrix,
    log_material_exception_audit,
)
from modules.import_documentation.document_upload_ocr_service import extract_text_from_uploaded_file
from modules.import_documentation.certificate_template_service import (
    COUNTRY_ISO_MAP,
    EU_27_COUNTRIES,
    CHINA_NAMES,
    AGADIR_COUNTRIES,
    GAFTA_COUNTRIES,
    ARAB_LEAGUE_COUNTRIES,
    classify_coo_certificate_type,
    sanitize_english_only,
    int_to_english_words,
    extract_clean_main_description,
    format_coo_hs_code,
    get_package_type_plural,
    format_total_packages_line,
    format_coo_quantity_box,
    generate_coo_draft_template_service,
    generate_inspection_draft_template_service,
)
from modules.import_documentation.doc_common import (
    SYSTEM_ACTOR,
    LABEL_IMPORT_FILE,
    LABEL_COO_REVIEW,
    LABEL_INSPECTION_REVIEW,
    COMPANY_DOC_EXPIRING_SOON_DAYS,
    ETA_SAFETY_MARGIN_DAYS,
    _require_active_po,
    _actor,
    _bad_request,
    _conflict,
    _active_import_file,
    _get_active_import_file,
    _commit_follow_up,
    _lifecycle_follow_up,
    _fuzzy_match,
    _numeric_match,
    _has_text,
)

def resolve_country_iso(val: Any) -> Optional[str]:
    """Resolves country name or alias (English, Italian, Arabic, ISO alpha-2) to ISO alpha-2 code."""
    if not val:
        return None
    s = str(val).strip().lower()
    if s in COUNTRY_ISO_MAP:
        return COUNTRY_ISO_MAP[s]
    upper_s = str(val).strip().upper()
    if len(upper_s) == 2 and upper_s in set(COUNTRY_ISO_MAP.values()):
        return upper_s
    return None


def _compare_origins(sys_origin: str, drf_origin: str) -> Tuple[bool, float]:
    s_norm = sys_origin.lower().strip()
    d_norm = drf_origin.lower().strip()
    if not s_norm and not d_norm:
        return True, 1.0
    if not s_norm or not d_norm:
        return False, 0.0
    if s_norm == d_norm or s_norm in d_norm or d_norm in s_norm:
        return True, 1.0
    iso_s = resolve_country_iso(s_norm)
    iso_d = resolve_country_iso(d_norm)
    if iso_s and iso_d and iso_s == iso_d:
        return True, 1.0
    if ("eu" in d_norm or "european union" in d_norm or "الاتحاد الأوروبي" in d_norm) and any(eu == s_norm or eu in s_norm for eu in EU_27_COUNTRIES):
        return True, 1.0
    return _fuzzy_match(sys_origin, drf_origin, threshold=0.75)


# --- WP-4C: Shipping Marks Normalization & Validation ---
_NO_MARK_INDICATORS = {
    "", "NM", "N/M", "N / M", "NOMARKS", "NOMARK", "NO MARKS", "NO MARK",
    "N.M.", "N. M.", "NONE", "NA", "N/A", "NIL", "NOT APPLICABLE",
    "AS PER INVOICE", "SEE INVOICE", "AS PER BL", "AS PER B/L", "AS PER ATTACHED",
    "ASPERINVOICE", "SEEINVOICE", "ASPERBL", "ASPERATTACHED",
    "حسب الفاتورة", "انظر الفاتورة", "حسب البوليصة", "انظر البوليصة", "مرفق",
}

def normalize_shipping_marks(marks: Optional[str]) -> Optional[str]:
    """
    Normalizes shipping marks and numbers.
    Treats N/M, NM, NO MARKS, NO MARK, N / M, NONE, NA, N/A, and standard neutral
    trade phrases (AS PER INVOICE, SEE INVOICE, AS PER B/L, AS PER ATTACHED) as None
    (indicating neutral / no marks).
    Collapses spaces and uppercase for real marks.
    """
    if not marks:
        return None
    s = str(marks).strip().upper()
    compact = re.sub(r'[\s/._-]', '', s)
    if compact in _NO_MARK_INDICATORS or s in _NO_MARK_INDICATORS:
        return None
    for neutral_phrase in ("AS PER INVOICE", "SEE INVOICE", "AS PER B/L", "AS PER BL", "AS PER ATTACHED"):
        if neutral_phrase in s:
            return None
    cleaned = re.sub(r'\s+', ' ', s)
    return cleaned


def check_coo_bl_marks(
    coo_marks: Optional[str],
    bl_marks: Optional[str],
) -> Optional[Dict[str, Any]]:
    """
    Compares Certificate of Origin shipping marks against Bill of Lading marks.
    Rules:
    - Compare ONLY when BOTH are real marks (not N/M or equivalent).
    - If either or both are N/M (or empty) -> no discrepancy (returns None, pass).
    - If both are real marks and differ -> COO_BL_MARKS_MISMATCH (WARNING).
    - If both are real marks and equal -> pass (returns None).
    """
    norm_coo = normalize_shipping_marks(coo_marks)
    norm_bl = normalize_shipping_marks(bl_marks)

    if not norm_coo or not norm_bl:
        return None

    if norm_coo != norm_bl:
        return {
            "code": "COO_BL_MARKS_MISMATCH",
            "severity": "WARNING",
            "coo_marks": str(coo_marks).strip(),
            "bl_marks": str(bl_marks).strip(),
            "message_en": (
                f"Certificate of Origin shipping marks ('{coo_marks}') do not match "
                f"Bill of Lading marks ('{bl_marks}')"
            ),
            "message_ar": (
                f"علامات الشحن في شهادة المنشأ ('{coo_marks}') لا تتطابق "
                f"مع علامات بوليصة الشحن ('{bl_marks}')"
            ),
            "suggestion_en": "Verify shipping marks with freight forwarder or request certificate amendment.",
            "suggestion_ar": "تحقق من علامات الشحن مع وكيل الشحن أو اطلب تعديل شهادة المنشأ.",
        }

    return None


# --- 3. CERTIFICATE OF ORIGIN (COO / EUR.1) VERIFICATION ENGINE ---
def _extraction_failed_row(key: str, label_ar: str, sys_val: Any, severity: str, details_code: str) -> Dict[str, Any]:
    """Comparison-matrix row for a certificate field that could not be read from the uploaded draft."""
    return finalize_structured_values({
        "field_key": key,
        "field_label_ar": label_ar,
        "system_value": sys_val,
        "draft_value": Placeholder("NOT_EXTRACTED"),
        "match_status": "EXTRACTION_FAILED",
        "severity": severity,
        **coded_text("details", details_code),
    })


def compare_coo_service(db: Session, request: COOComparisonRequest) -> dict:
    imp_file = _active_import_file(db, request.import_file_id, status_code=status.HTTP_404_NOT_FOUND)
    company = db.query(ImportCompany).filter(ImportCompany.company_id == imp_file.company_id).first() if imp_file.company_id else None
    supplier = db.query(Supplier).filter(Supplier.supplier_id == imp_file.supplier_id).first() if imp_file.supplier_id else None

    bl_session = db.query(DraftBLReviewSession).filter(
        DraftBLReviewSession.import_file_id == request.import_file_id,
        DraftBLReviewSession.is_active == True,
    ).order_by(DraftBLReviewSession.bl_review_id.desc()).first()

    # DOC-03: an unknown origin / invoice stays None (never a sample country or invoice number).
    raw_country = (
        (getattr(supplier, 'foreign_exporter_country', None))
        or (getattr(imp_file, 'origin_country', None))
        or (bl_session.system_snapshot_data.get("country_of_origin") if bl_session and isinstance(getattr(bl_session, 'system_snapshot_data', None), dict) else None)
        or None
    )
    country_iso = getattr(supplier, 'foreign_exporter_country_code', None) or COUNTRY_ISO_MAP.get(str(raw_country or "").strip().lower(), "")
    raw_reg = (getattr(supplier, 'tax_id', None)) or (getattr(supplier, 'foreign_exporter_id', None)) or (getattr(supplier, 'exporter_code', None)) or ""
    if raw_reg and country_iso and not str(raw_reg).strip().upper().startswith(country_iso.upper()):
        exp_reg_id = f"{country_iso.upper()}{str(raw_reg).strip()}"
    else:
        exp_reg_id = str(raw_reg).strip()

    # Extended snapshot data: ACID, Draft B/L, Booking, Purchase Order, and on-board date
    acid_session = db.query(AcidRegistrationSession).filter(
        AcidRegistrationSession.import_file_id == request.import_file_id,
        AcidRegistrationSession.is_active == True,
    ).order_by(AcidRegistrationSession.acid_id.desc()).first()
    sys_acid = (acid_session.acid_number if acid_session else None) or getattr(imp_file, 'acid_number', None)

    sys_gw = None
    sys_pkg = None
    sys_pol = None
    sys_pod = None
    sys_hs = getattr(imp_file, 'hs_code', None)

    if bl_session and isinstance(bl_session.system_snapshot_data, dict):
        bl_snap = bl_session.system_snapshot_data
        sys_gw = bl_snap.get("total_gross_weight_kg")
        sys_pkg = bl_snap.get("qty_pkg")
        sys_pol = bl_snap.get("pol")
        sys_pod = bl_snap.get("pod")
        if not sys_hs:
            h_list = bl_snap.get("hs_codes")
            if h_list and isinstance(h_list, list):
                sys_hs = h_list[0]

    try:
        from modules.freight_booking.model import ShipmentBooking
        booking = db.query(ShipmentBooking).filter(
            ShipmentBooking.import_file_id == request.import_file_id
        ).order_by(ShipmentBooking.booking_id.desc()).first()
        if booking:
            if not sys_pol:
                sys_pol = getattr(booking, 'pol_name', None) or getattr(booking, 'pol_code', None)
            if not sys_pod:
                sys_pod = getattr(booking, 'pod_name', None) or getattr(booking, 'pod_code', None)
            if sys_gw is None and getattr(booking, 'gross_weight_kg', None):
                sys_gw = float(booking.gross_weight_kg)
    except Exception:
        pass

    if not sys_pol:
        sys_pol = getattr(imp_file, 'port_of_loading', None)
    if not sys_pod:
        sys_pod = getattr(imp_file, 'port_of_discharge', None)

    po_id_val = getattr(imp_file, 'po_id', None)
    if not po_id_val and getattr(imp_file, 'po_ids', None):
        po_ids_raw = imp_file.po_ids
        if isinstance(po_ids_raw, list) and po_ids_raw:
            po_id_val = po_ids_raw[0]
        elif isinstance(po_ids_raw, str):
            try:
                import json
                parsed_ids = json.loads(po_ids_raw)
                if isinstance(parsed_ids, list) and parsed_ids:
                    po_id_val = parsed_ids[0]
            except Exception:
                pass

    try:
        from modules.purchase_orders.model import PurchaseOrder
        po = None
        if po_id_val:
            po = db.query(PurchaseOrder).filter(PurchaseOrder.po_id == po_id_val).first()
        if not po:
            po = db.query(PurchaseOrder).filter(PurchaseOrder.import_file_id == request.import_file_id).first()
        if po:
            if sys_gw is None and getattr(po, 'total_gross_weight_kg', None):
                sys_gw = float(po.total_gross_weight_kg)
            if sys_pkg is None:
                sys_pkg = getattr(po, 'total_packages_count', None) or getattr(po, 'total_packages', None)
                if sys_pkg is not None:
                    sys_pkg = int(sys_pkg)
    except Exception:
        pass

    on_board_date = resolve_on_board_date(db, request.import_file_id)

    sys_marks = getattr(bl_session, 'marks_and_numbers', None) if bl_session else None
    if not sys_marks and bl_session and isinstance(getattr(bl_session, 'system_snapshot_data', None), dict):
        sys_marks = bl_session.system_snapshot_data.get("marks_and_numbers")

    sys_snapshot = {
        "exporter_name": supplier.company_name if supplier else imp_file.supplier_name,
        "exporter_reg_id": exp_reg_id,
        "exporter_address": supplier.address if supplier else "",
        "country_of_origin": raw_country,
        "importer_name": company.importer_name if company else imp_file.company_name,
        "importer_address": company.address if company else "",
        "destination_country": "Egypt",
        "invoice_number": imp_file.pi_number or None,
        "invoice_date": str(imp_file.pi_date) if getattr(imp_file, "pi_date", None) else None,
        "certificate_type": request.certificate_type,
        "acid_number": sys_acid,
        "total_gross_weight_kg": sys_gw,
        "qty_pkg": sys_pkg,
        "hs_code": sys_hs,
        "pol": sys_pol,
        "pod": sys_pod,
        "marks_and_numbers": sys_marks,
        "shipped_on_board_date": str(on_board_date) if on_board_date else None,
    }

    draft_fields = dict(request.draft_fields or {})
    raw_input = getattr(request, "raw_draft_text", None) or getattr(request, "raw_text", None)
    if not raw_input and getattr(request, "document_id", None) is not None:
        ver_doc = resolve_latest_version_document(
            db, request.import_file_id, document_id=request.document_id
        )
        if ver_doc and ver_doc.get("raw_text"):
            raw_input = ver_doc["raw_text"]
    if raw_input:
        doc_type_upper = (request.certificate_type or "").upper()
        if "CHINA" in doc_type_upper or "CCPIT" in doc_type_upper:
            extracted = extract_coo_china_ccpit_text(raw_input)
        elif "EUR" in doc_type_upper:
            extracted = extract_eur1_certificate_text(raw_input)
        elif "AGADIR" in doc_type_upper or "GAFTA" in doc_type_upper or "FORM_A" in doc_type_upper:
            extracted = extract_agadir_gafta_form_a_coo_text(raw_input, doc_type_upper)
        else:
            extracted = extract_standard_coo_text(raw_input)
        for k, v in extracted.items():
            if k not in draft_fields or not draft_fields[k]:
                draft_fields[k] = v

    comp_config = load_doc_comparison_config(db)
    weight_tol_pct = float(comp_config.get("weight_tolerance_pct", 0.0))

    matrix = []
    has_critical = False
    has_discrepancies = False

    coo_checks = [
        ("exporter_reg_id", "كود المصدر الأجنبي / رقم التسجيل (Foreign Exporter Reg Code)", False, "fuzzy"),
        ("exporter_name", "اسم المصدر (Exporter Name)", True, "fuzzy"),
        ("country_of_origin", "بلد المنشأ (Country of Origin)", True, "origin"),
        ("importer_name", "اسم المستورد (Importer / Consignee)", True, "fuzzy"),
        ("destination_country", "بلد المقصد (Destination Country)", True, "destination_country"),
        ("invoice_number", "رقم الفاتورة (Commercial Invoice No)", True, "text"),
        ("certificate_type", "نوع شهادة المنشأ (Certificate Type)", False, "text"),
        ("acid_number", "رقم القيد الجمركي المبدئي (ACID)", False, "acid"),
        ("total_gross_weight_kg", "الوزن القائم (Gross Weight KG)", False, "numeric_05"),
        ("qty_pkg", "عدد الطرود (Number of Packages)", False, "numeric_strict"),
        ("hs_code", "البند الجمركي الرئيسي (HS Code / Heading)", False, "hs_heading"),
        ("pol", "ميناء الشحن (Port of Loading)", False, "fuzzy"),
        ("pod", "ميناء التفريغ (Port of Discharge)", False, "fuzzy"),
        ("marks_and_numbers", "علامات الشحن وأرقامها (Marks & Numbers)", False, "shipping_marks"),
    ]

    from modules.import_documentation.ai_document_parser import clean_exporter_name, clean_consignee_name

    for item in coo_checks:
        key, label_ar, is_critical, match_type = item
        sys_val = sys_snapshot.get(key)
        drf_val = draft_fields.get(key)

        # Fallback mappings for draft fields
        if drf_val is None:
            if key == "total_gross_weight_kg":
                drf_val = draft_fields.get("gross_weight_kg") or draft_fields.get("gross_weight")
            elif key == "qty_pkg":
                drf_val = draft_fields.get("packages_count") or draft_fields.get("quantity")
            elif key == "hs_code":
                drf_val = draft_fields.get("hs_heading") or draft_fields.get("hs_codes")
                if isinstance(drf_val, list) and drf_val:
                    drf_val = drf_val[0]

        clean_sys_val = sys_val
        clean_drf_val = drf_val

        if key == "exporter_name":
            clean_sys_val = clean_exporter_name(str(sys_val or ""))
            clean_drf_val = clean_exporter_name(str(drf_val or ""), str(draft_fields.get("exporter_reg_id") or ""))
        elif key == "importer_name":
            clean_sys_val = clean_consignee_name(str(sys_val or ""))
            clean_drf_val = clean_consignee_name(str(drf_val or ""))

        # Check missing values
        if drf_val is None or str(drf_val).strip() == "":
            doc_type_upper = (request.certificate_type or "").upper()
            is_eur1 = "EUR" in doc_type_upper
            if key in ("exporter_reg_id", "pol", "pod", "marks_and_numbers") or (key == "acid_number" and is_eur1):
                matrix.append(finalize_structured_values({
                    "field_key": key,
                    "field_label_ar": label_ar,
                    "system_value": sys_val,
                    "draft_value": Placeholder("NOT_EXTRACTED"),
                    "match_status": "MATCH",
                    "severity": "NONE",
                    **coded_text("details", "DOC_COO_VALUE_NOT_FOUND"),
                }))
                continue
            elif sys_val is None or str(sys_val).strip() == "":
                matrix.append(finalize_structured_values({
                    "field_key": key,
                    "field_label_ar": label_ar,
                    "system_value": sys_val,
                    "draft_value": Placeholder("NOT_EXTRACTED"),
                    "match_status": "MATCH",
                    "severity": "NONE",
                    **coded_text("details", "DOC_COO_VALUE_NOT_FOUND"),
                }))
                continue
            else:
                has_discrepancies = True
                if is_critical:
                    has_critical = True
                matrix.append(_extraction_failed_row(
                    key, label_ar, sys_val,
                    severity="BLOCKING" if is_critical else "WARNING",
                    details_code="DOC_COO_VALUE_NOT_FOUND",
                ))
                continue

        # Comparison based on match_type
        if match_type == "acid":
            s_digits = re.sub(r'\D', '', normalize_unicode_digits(sys_val or ""))
            d_digits = re.sub(r'\D', '', normalize_unicode_digits(drf_val or ""))
            if s_digits and d_digits and s_digits == d_digits:
                matched = True
                ratio = 1.0
                details_text = "رقم القيد الجمركي المبدئي مطابق تماماً (19 رقماً)"
            else:
                matched = False
                ratio = 0.0
                details_text = f"اختلاف في رقم القيد الجمركي المبدئي ACID (النظام: {sys_val}، الشهادة: {drf_val})"

        elif match_type == "numeric_05":
            try:
                s_num = parse_normalized_number(sys_val)
                d_num = parse_normalized_number(drf_val)
                if s_num is None or d_num is None:
                    raise ValueError("Non-numeric weight")
                diff = abs(s_num - d_num)
                pct = (diff / s_num * 100.0) if s_num > 0 else 0.0
                tolerance_pct = round(pct, 2)
                if pct <= weight_tol_pct:
                    matched = True
                    ratio = 1.0
                    details_text = f"الوزن القائم مطابق ضمن نسبة التفاوت ({tolerance_pct}% <= {weight_tol_pct}%)"
                else:
                    matched = False
                    ratio = max(0.0, 1.0 - (pct / 100.0))
                    details_text = f"فرق في الوزن القائم بنسبة ({tolerance_pct}%) - النظام: {s_num} كجم، الشهادة: {d_num} كجم"
            except Exception:
                matched = False
                ratio = 0.0
                details_text = f"تعذر التحقق العددي من الوزن: {drf_val}"

        elif match_type == "numeric_strict":
            try:
                s_num_f = parse_normalized_number(sys_val)
                d_num_f = parse_normalized_number(drf_val)
                if s_num_f is None or d_num_f is None:
                    raise ValueError("Non-numeric package count")
                s_num = int(round(s_num_f))
                d_num = int(round(d_num_f))
                if s_num == d_num:
                    matched = True
                    ratio = 1.0
                    details_text = f"عدد الطرود مطابق تماماً ({s_num})"
                else:
                    matched = False
                    ratio = min(s_num, d_num) / max(s_num, d_num) if max(s_num, d_num) > 0 else 0.0
                    details_text = f"اختلاف في عدد الطرود - النظام: {s_num}، الشهادة: {d_num}"
            except Exception:
                matched = False
                ratio = 0.0
                details_text = f"تعذر التحقق من عدد الطرود: {drf_val}"

        elif match_type == "hs_heading":
            matched, ratio, _code = match_hs_heading(drf_val, sys_val)
            if matched:
                details_text = f"البند الجمركي الرئيسي مطابق (Heading: {normalize_hs_digits(drf_val)[:4]})"
            else:
                details_text = f"اختلاف في البند الجمركي الرئيسي (النظام: {sys_val}، الشهادة: {drf_val})"

        elif match_type == "origin":
            matched, ratio = _compare_origins(str(clean_sys_val or ""), str(clean_drf_val or ""))
            if not matched:
                sys_norm = str(sys_val or "").lower().strip()
                drf_norm = str(drf_val or "").lower().strip()
                if ("eu" in drf_norm or "european union" in drf_norm or "الاتحاد الأوروبي" in drf_norm) and any(eu == sys_norm or eu in sys_norm for eu in EU_27_COUNTRIES):
                    matched = True
                    ratio = 1.0
            details_text = f"درجة التطابق: {round(ratio * 100, 1)}%"

        elif match_type == "shipping_marks":
            marks_finding = check_coo_bl_marks(drf_val, sys_val)
            if marks_finding is None:
                matched = True
                ratio = 1.0
                norm_c = normalize_shipping_marks(drf_val)
                norm_s = normalize_shipping_marks(sys_val)
                if not norm_c or not norm_s:
                    details_text = "علامات شحن غير محددة أو معفاة (N/M) - مقبولة جمركياً"
                else:
                    details_text = f"علامات الشحن متطابقة تماماً ({norm_c})"
            else:
                matched = False
                ratio = 0.0
                details_text = marks_finding["message_ar"]

        elif match_type == "text":
            matched = str(clean_sys_val or "").strip().upper() == str(clean_drf_val or "").strip().upper()
            ratio = 1.0 if matched else 0.0
            details_text = "تطابق نصي" if matched else f"اختلاف (النظام: {sys_val}، الشهادة: {drf_val})"

        elif match_type == "destination_country":
            iso_s = resolve_country_iso(clean_sys_val)
            iso_d = resolve_country_iso(clean_drf_val)
            if iso_s and iso_d and iso_s == iso_d:
                matched = True
                ratio = 1.0
                details_text = f"بلد المقصد مطابق (كود ISO: {iso_s})"
            else:
                matched, ratio = _fuzzy_match(clean_sys_val, clean_drf_val, threshold=0.85)
                details_text = f"درجة التطابق: {round(ratio * 100, 1)}%"

        else:  # fuzzy
            matched, ratio = _fuzzy_match(clean_sys_val, clean_drf_val, threshold=0.85)
            details_text = f"درجة التطابق: {round(ratio * 100, 1)}%"

        if matched:
            match_status = "MATCH"
            severity = "NONE"
        else:
            has_discrepancies = True
            if is_critical:
                has_critical = True
                match_status = "MISMATCH_CRITICAL"
                severity = "BLOCKING"
            else:
                match_status = "MISMATCH_MINOR"
                severity = "WARNING"

        displayed_draft_val = drf_val
        if key == "exporter_name":
            displayed_draft_val = clean_drf_val
        elif key == "importer_name":
            displayed_draft_val = clean_drf_val

        matrix.append({
            "field_key": key,
            "field_label_ar": label_ar,
            "system_value": sys_val,
            "draft_value": displayed_draft_val,
            "match_status": match_status,
            "severity": severity,
            "details": details_text,
            **coded_text("details", "DOC_COO_SIMILARITY", match_pct=round(ratio * 100, 1)),
        })

    # Proactive Task Lookup (WP-2C-2 linkage)
    coo_task = None
    try:
        from modules.smart_tasks.model import SmartTask
        coo_task = (
            db.query(SmartTask)
            .filter(
                SmartTask.import_file_id == request.import_file_id,
                SmartTask.is_active == True,
            )
            .filter(
                (SmartTask.title.ilike("%Certificate of Origin%"))
                | (SmartTask.title.ilike("%COO%"))
                | (SmartTask.title.ilike("%شهادة المنشأ%"))
                | (SmartTask.msg_code.ilike("%COO%"))
            )
            .order_by(SmartTask.task_id.desc())
            .first()
        )
    except Exception:
        pass

    # Sequence Rules: Retrospective check and C4 Date Sequence Rules
    retro_eval = detect_retrospective_issuance(
        raw_text=raw_input or draft_fields.get("raw_text"),
        issue_date=draft_fields.get("issue_date") or draft_fields.get("certification_date"),
        on_board_date=sys_snapshot.get("shipped_on_board_date"),
        certificate_type=request.certificate_type,
        raise_to_warning_for_preferential=False,
        coo_request_task=coo_task,
    )
    is_retro = retro_eval["is_issued_retrospectively"]

    inv_date_val = sys_snapshot.get("invoice_date") or draft_fields.get("invoice_date")
    decl_date_val = draft_fields.get("exporter_declaration_date")
    cert_date_val = draft_fields.get("certification_date") or draft_fields.get("issue_date")
    date_findings = validate_coo_date_sequence(
        invoice_date=inv_date_val,
        exporter_declaration_date=decl_date_val,
        certification_date=cert_date_val,
    )

    sequence_findings = []
    if retro_eval.get("finding"):
        sequence_findings.append(retro_eval["finding"])

    for df in date_findings:
        sequence_findings.append(df)
        if df.get("severity") == "WARNING":
            has_discrepancies = True

    doc_type_upper = (request.certificate_type or "").upper()
    is_eur1 = "EUR.1" in doc_type_upper or "EUR1" in doc_type_upper or doc_type_upper.strip() == "EUR"

    # EUR.1 Box 2 (Preferential trade partners)
    if is_eur1 and "preferential_trade_between" in draft_fields:
        box2_val = draft_fields.get("preferential_trade_between")
        box2_finding = validate_eur1_box2_trade_partners(box2_val, request.certificate_type)
        if box2_finding is None:
            matrix.append({
                "field_key": "preferential_trade_between",
                "field_label_ar": "الشركاء التجاريون التفضيليون (الخانة 2 - Box 2)",
                "system_value": "EU and EGYPT",
                "draft_value": box2_val,
                "match_status": "MATCH",
                "severity": "NONE",
                "details": "اتفاقية التجارة التفضيلية مطابقة (الاتحاد الأوروبي ومصر)",
            })
        else:
            has_discrepancies = True
            sequence_findings.append(box2_finding)
            matrix.append({
                "field_key": "preferential_trade_between",
                "field_label_ar": "الشركاء التجاريون التفضيليون (الخانة 2 - Box 2)",
                "system_value": "EU and EGYPT",
                "draft_value": box2_val,
                "match_status": "MISMATCH_MINOR",
                "severity": box2_finding.get("severity", "WARNING"),
                "details": box2_finding.get("message_ar", ""),
            })

    # EUR.1 Box 7 ("REVISED RULES" transitional PEM compliance)
    if is_eur1 and ("box_7_remarks" in draft_fields or "remarks" in draft_fields):
        box7_val = draft_fields.get("box_7_remarks")
        if box7_val is None or str(box7_val).strip() == "":
            box7_val = draft_fields.get("remarks")
        if "REVISED RULES" in str(box7_val or "").upper():
            matrix.append({
                "field_key": "box_7_remarks",
                "field_label_ar": "ملاحظات القواعد الانتقالية (الخانة 7 - Box 7)",
                "system_value": "REVISED RULES",
                "draft_value": box7_val,
                "match_status": "MATCH",
                "severity": "NONE",
                "details": "عبارة القواعد المعدلة (REVISED RULES) متوفرة في الخانة 7",
            })
        else:
            has_discrepancies = True
            matrix.append({
                "field_key": "box_7_remarks",
                "field_label_ar": "ملاحظات القواعد الانتقالية (الخانة 7 - Box 7)",
                "system_value": "REVISED RULES",
                "draft_value": box7_val,
                "match_status": "MISMATCH_MINOR",
                "severity": "WARNING",
                "details": "عبارة القواعد المعدلة (REVISED RULES) مفقودة من الخانة 7",
            })

    # EU-27 EUR.1 'revised rules' structured warning (non-blocking)
    if is_eur1:
        from modules.import_documentation.coo_items_service import is_eu27_origin
        eff_origin = draft_fields.get("country_of_origin") or sys_snapshot.get("country_of_origin")
        box7_has_revised = any(
            row.get("field_key") == "box_7_remarks" and row.get("match_status") == "MATCH"
            for row in matrix
        )
        revised_flag = draft_fields.get("eur1_revised_rules")
        if is_eu27_origin(eff_origin, db) and revised_flag is not True and not box7_has_revised:
            sequence_findings.append({
                "code": "EUR1_REVISED_RULES_MISSING",
                "severity": "WARNING",
                "origin_country": eff_origin,
                "eur1_revised_rules": revised_flag,
                "message_en": (
                    f"EU-27 EUR.1 certificate for origin '{eff_origin}' is missing 'REVISED RULES' confirmation."
                ),
                "message_ar": (
                    f"شهادة EUR.1 الأوروبية لبلد المنشأ '{eff_origin}' تفتقد تأكيد القواعد المعدلة (REVISED RULES)."
                ),
            })

    # Box 8: ACID statutory cross-validation against importer Tax ID (first 9 digits) when ACID is present on certificate
    acid_to_validate = draft_fields.get("acid_number")
    company_tax_id = (getattr(company, "tax_id", None) if company else None) or (getattr(company, "vat_id", None) if company else None)
    acid_tax_finding = validate_acid_importer_tax_match(acid_to_validate, company_tax_id)
    if acid_tax_finding:
        sequence_findings.append(dict(acid_tax_finding))
        has_discrepancies = True
        if str(acid_tax_finding.get("severity", "")).upper() == "BLOCKING":
            has_critical = True

    # Protocol 4 Article 22: 4-month (122-day) validity window check
    validity_finding = validate_coo_validity_window(
        issue_date=draft_fields.get("issue_date") or draft_fields.get("certification_date"),
        presentation_date=draft_fields.get("presentation_date"),
        certificate_type=request.certificate_type,
    )
    if validity_finding:
        sequence_findings.append(validity_finding)
        has_discrepancies = True

    status_calc = "Verified" if not has_discrepancies else ("Discrepancy_Accepted" if not has_critical else "Correction Requested")

    return {
        "import_file_id": request.import_file_id,
        "certificate_type": request.certificate_type,
        "system_snapshot_data": sys_snapshot,
        "draft_input_data": draft_fields,
        "comparison_matrix": matrix,
        "has_discrepancies": has_discrepancies,
        "has_critical_mismatch": has_critical,
        "is_issued_retrospectively": is_retro,
        "sequence_findings": sequence_findings,
        "status": status_calc,
    }


_COO_JUSTIFICATION_DETAIL = (
    "يجب ذكر سبب ومبررات الموافقة على الاختلافات قبل اعتماد وحفظ دراسة شهادة المنشأ، أو العودة للتعديل ومخاطبة المورد."
)
_INSPECTION_JUSTIFICATION_DETAIL = (
    "يجب ذكر سبب ومبررات الموافقة على الاختلافات قبل اعتماد وحفظ دراسة شهادة الفحص، أو العودة للتعديل ومخاطبة المورد."
)
_INSPECTION_APPROVED_STATUSES = ("Verified", "Approved", "Discrepancy_Accepted")
_INSPECTION_NON_APPROVED_STATUSES = frozenset({"Required_Draft_Generated", "Draft Generated", "Correction Requested", "Rejected"})
_COO_APPROVED_STATUSES = frozenset({"Approved", "Verified", "Discrepancy_Accepted"})
_COO_NON_APPROVED_STATUSES = frozenset({"Correction Requested", "Correction_Requested", "Rejected"})


def _extract_coo_actual_fields(draft_dict: Optional[Dict[str, Any]], source_obj: Any) -> Dict[str, Any]:
    """Build canonical COO/EUR.1 field map from raw draft_input_data and explicit model inputs
    BEFORE system snapshot fallback populates columns."""
    raw = dict(draft_dict or {})
    if "total_gross_weight_kg" not in raw:
        gw = raw.get("gross_weight_kg") if raw.get("gross_weight_kg") is not None else raw.get("gross_weight")
        if gw is None:
            gw = getattr(source_obj, "gross_weight_kg", None)
        if gw is not None:
            raw["total_gross_weight_kg"] = gw
    if "qty_pkg" not in raw:
        qp = raw.get("packages_count") if raw.get("packages_count") is not None else raw.get("quantity")
        if qp is None:
            qp = getattr(source_obj, "packages_count", None)
        if qp is not None:
            raw["qty_pkg"] = qp
    for col_key in (
        "exporter_name",
        "importer_name",
        "country_of_origin",
        "destination_country",
        "invoice_number",
        "hs_code",
        "acid_number",
        "marks_and_numbers",
    ):
        if _known(raw.get(col_key)) is None:
            val = _known(getattr(source_obj, col_key, None))
            if val is not None:
                raw[col_key] = val
    return raw


def _extract_inspection_actual_fields(
    draft_dict: Optional[Dict[str, Any]],
    source_obj: Any,
    explicit_fields: Optional[Set[str]] = None,
) -> Dict[str, Any]:
    """Build canonical ILAC/Inspection field map without leaking schema placeholder defaults."""
    raw = dict(draft_dict or {})
    explicit = set(explicit_fields or set())
    for col_key in (
        "inspection_agency",
        "regulatory_authority",
        "certificate_number",
        "standard_specification",
    ):
        if _known(raw.get(col_key)) is None and (not explicit or col_key in explicit):
            val = _known(getattr(source_obj, col_key, None))
            if col_key == "certificate_number" and val == "DRAFT-INSP":
                val = None
            if val is not None:
                raw[col_key] = val
    return raw


def _merge_strict_certificate_gate(
    db: Session,
    *,
    import_file_id: int,
    doc_type: str,
    actual_fields: Dict[str, Any],
    base_matrix: Optional[List[Any]],
    base_has_disc: bool = False,
    base_has_crit: bool = False,
) -> Tuple[List[Dict[str, Any]], bool, bool, List[str], List[str]]:
    """
    Execute unified zero-tolerance comparison engine (`compare_document_package_service`)
    and merge any strict DIFFERENT/MISSING finding onto the review matrix so legacy
    fuzzy/substring preview matches never mask a material discrepancy at approval time.
    """
    strict_report = compare_document_package_service(
        db,
        import_file_id=import_file_id,
        doc_type=doc_type,
        actual_fields=actual_fields,
    )
    matrix: List[Dict[str, Any]] = [
        dict(r) for r in (base_matrix or []) if isinstance(r, dict)
    ]
    strict_by_key = {
        str(r.get("field_key")): r
        for r in (strict_report.get("field_results") or [])
        if isinstance(r, dict) and r.get("field_key")
    }
    updated_matrix: List[Dict[str, Any]] = []
    seen_keys: Set[str] = set()
    for row in matrix:
        fk = str(row.get("field_key") or "")
        seen_keys.add(fk)
        s_row = strict_by_key.get(fk)
        if s_row:
            if s_row.get("status") == "MATCH":
                row["match_status"] = "MATCH"
                row["severity"] = "NONE"
                row["details"] = s_row.get("reason") or row.get("details")
            else:
                st = str(s_row.get("status") or "DIFFERENT").upper()
                row["match_status"] = "MISSING_IN_DRAFT" if st == "MISSING" else "MISMATCH_CRITICAL"
                row["severity"] = "BLOCKING" if s_row.get("is_material", True) else "WARNING"
                row["details"] = s_row.get("reason") or row.get("details")
        updated_matrix.append(row)

    for fk, s_row in strict_by_key.items():
        if fk not in seen_keys and s_row.get("status") != "MATCH":
            st = str(s_row.get("status") or "DIFFERENT").upper()
            updated_matrix.append({
                "field_key": fk,
                "field_label_ar": s_row.get("field_label_ar") or fk,
                "system_value": s_row.get("expected_value"),
                "draft_value": s_row.get("actual_value"),
                "match_status": "MISSING_IN_DRAFT" if st == "MISSING" else "MISMATCH_CRITICAL",
                "severity": "BLOCKING" if s_row.get("is_material", True) else "WARNING",
                "details": s_row.get("reason"),
            })

    m_disc, m_crit = _matrix_flags(updated_matrix)
    has_disc = bool(
        m_disc
        or strict_report.get("has_discrepancies")
        or strict_report.get("has_material_discrepancies")
        or strict_report.get("approval_blocked")
    )
    has_crit = bool(
        m_crit
        or strict_report.get("has_material_discrepancies")
        or strict_report.get("approval_blocked")
    )

    affected_fields = list(
        dict.fromkeys(
            [str(r.get("field_key")) for r in strict_report.get("field_results") or [] if r.get("status") != "MATCH"]
            + extract_affected_fields_from_matrix(updated_matrix)
        )
    )
    blocking_reasons = list(strict_report.get("blocking_reasons") or [])
    return updated_matrix, has_disc, has_crit, affected_fields, blocking_reasons


def _matrix_flags(matrix: Optional[List[Any]]) -> Tuple[bool, bool]:
    """(has_discrepancies, has_critical_mismatch) derived from a stored comparison matrix, so a client cannot hide
    a mismatch by sending the flags as False (DOC-06)."""
    has_disc = False
    has_crit = False
    for row in matrix or []:
        if not isinstance(row, dict):
            continue
        match_status = str(row.get("match_status") or "").strip().upper()
        severity = str(row.get("severity") or "").strip().upper()
        if match_status and match_status != "MATCH":
            has_disc = True
        if severity == "BLOCKING" or match_status == "MISMATCH_CRITICAL":
            has_disc = True
            has_crit = True
    return has_disc, has_crit


def _has_text(value: Optional[str]) -> bool:
    return bool(value and value.strip())


def _known(value: Optional[str]) -> Optional[str]:
    """A master value or None: blank and the schema placeholder "N/A" count as unknown."""
    if value is None:
        return None
    text = str(value).strip()
    return text if text and text.upper() != "N/A" else None


def _coo_certified_follow_ups(db: Session, file_id: int, certificate_type: Optional[str],
                              certificate_number: Optional[str], actor: str) -> None:
    """Customs approval sync, lifecycle STEP_08_COO -> STEP_09 and file tracking of a certified COO review."""

    def _sync_customs_approval() -> None:
        from modules.docs_customs_approval.model import CustomsDocumentApproval
        coo_app = db.query(CustomsDocumentApproval).filter(
            CustomsDocumentApproval.import_file_id == file_id,
            CustomsDocumentApproval.document_type == "Certificate of Origin",
            CustomsDocumentApproval.is_active == True,
        ).first()
        if coo_app:
            coo_app.document_reference_no = certificate_number or coo_app.document_reference_no
            coo_app.commercial_status = "Approved"
            coo_app.commercial_reviewed_by = actor
            coo_app.commercial_reviewed_at = datetime.now(timezone.utc)
            coo_app.commercial_notes = f"Certificate of origin {certificate_type} - {certificate_number} approved (STEP_08_COO)."
            if coo_app.customs_status == "Approved":
                coo_app.overall_status = "Approved for Clearance"
            else:
                coo_app.overall_status = "Under Review"

    _commit_follow_up(db, _sync_customs_approval, "COO CustomsDocumentApproval sync")

    _lifecycle_follow_up(
        db, "Lifecycle advance STEP_08_COO->STEP_09",
        import_file_id=file_id,
        completed_step_code="STEP_08_COO",
        target_step_codes=["STEP_09"],
        notes_msg=msg(
            "DOC_COO_APPROVED",
            certificate_type=certificate_type,
            certificate_number=certificate_number,
        ),
        next_action_msg=msg("NA_STEP09_FINAL_DOCS_APPROVAL"),
        assigned_user=actor,
    )

    def _track_file() -> None:
        imp_file = _get_active_import_file(db, file_id)
        if imp_file:
            set_file_tracking(imp_file, step_code="STEP_09", next_action=msg("NA_STEP09_FINAL_DOCS_APPROVAL"))
            if (imp_file.progress_percent or 0.0) < 58.0:
                imp_file.progress_percent = 58.0

    _commit_follow_up(db, _track_file, "COO import file tracking")

    def _close_coo_request_task() -> None:
        from modules.import_documentation.coo_request_task import close_coo_request_if_received
        from modules.import_documentation.model import CertificateOfOriginReviewSession
        session = (
            db.query(CertificateOfOriginReviewSession)
            .filter(CertificateOfOriginReviewSession.import_file_id == file_id)
            .order_by(CertificateOfOriginReviewSession.coo_review_id.desc())
            .first()
        )
        if session:
            close_coo_request_if_received(db, session)

    _commit_follow_up(db, _close_coo_request_task, "Auto-close proactive COO request task upon receipt")


def _normalize_coo_cert_number(value: Optional[str]) -> str:
    if not value:
        return ""
    return re.sub(r"\s+", " ", str(value).strip()).upper()


def _check_cross_file_duplicate_coo_certificate(
    db: Session,
    certificate_number: Optional[str],
    exclude_import_file_id: int,
) -> None:
    """Prevent certifying the same COO/EUR.1 certificate number across different import files (409 Conflict)."""
    norm_target = _normalize_coo_cert_number(certificate_number)
    if not norm_target or norm_target in ("DRAFT-COO", "N/A", "NONE"):
        return

    certified_rows = (
        db.query(CertificateOfOriginReviewSession)
        .filter(
            CertificateOfOriginReviewSession.is_active == True,
            CertificateOfOriginReviewSession.is_draft == False,
            CertificateOfOriginReviewSession.import_file_id != exclude_import_file_id,
        )
        .all()
    )
    for row in certified_rows:
        if _normalize_coo_cert_number(row.certificate_number) == norm_target:
            cert_no = str(certificate_number).strip()
            raise CodedHTTPException(
                status.HTTP_409_CONFLICT,
                "COO_CERTIFICATE_NUMBER_ALREADY_USED",
                f"رقم الشهادة '{cert_no}' معتمد بالفعل في ملف الاستيراد رقم {row.import_file_id}.",
                certificate_number=cert_no,
                existing_import_file_id=row.import_file_id,
            )


def create_coo_review_service(
    db: Session,
    schema: CertificateOfOriginReviewCreate,
    user: Optional[str] = None,
    actor: Optional[Any] = None,
) -> CertificateOfOriginReviewSession:
    validate_status("coo", schema.status)
    _active_import_file(db, schema.import_file_id)
    _require_active_po(db, schema.po_id)
    actor_name = _actor(user, schema.reviewed_by)
    is_draft = bool(getattr(schema, "is_draft", False))
    explicit_fields = set(getattr(schema, "model_fields_set", set()))
    requested_status = schema.status if "status" in explicit_fields else None
    requested_non_approved = (
        not is_draft
        and requested_status in _COO_NON_APPROVED_STATUSES
        and not bool(getattr(schema, "manager_override", False))
    )

    # Capture explicit draft + column values BEFORE system snapshot auto-fills empty columns
    strict_actual_fields = _extract_coo_actual_fields(schema.draft_input_data, schema)

    # Review #13: a non-draft save always uses the server comparison (a client matrix is kept for drafts only).
    if not schema.comparison_matrix or not is_draft:
        schema.has_discrepancies = False
        schema.has_critical_mismatch = False
        comp = compare_coo_service(db, COOComparisonRequest(
            import_file_id=schema.import_file_id,
            certificate_type=schema.certificate_type,
            draft_fields=schema.draft_input_data,
        ))
        schema.system_snapshot_data = comp["system_snapshot_data"]
        schema.comparison_matrix = comp["comparison_matrix"]
        schema.has_discrepancies = comp["has_discrepancies"]
        schema.has_critical_mismatch = comp["has_critical_mismatch"]
    derived_disc, derived_crit = _matrix_flags(schema.comparison_matrix)
    schema.has_discrepancies = bool(schema.has_discrepancies or derived_disc)
    schema.has_critical_mismatch = bool(schema.has_critical_mismatch or derived_crit)

    strict_affected: List[str] = []
    strict_blocking: List[str] = []
    if not is_draft:
        doc_type = "EUR1" if "EUR" in (schema.certificate_type or "").upper() else "COO"
        (
            merged_matrix,
            strict_disc,
            strict_crit,
            strict_affected,
            strict_blocking,
        ) = _merge_strict_certificate_gate(
            db,
            import_file_id=schema.import_file_id,
            doc_type=doc_type,
            actual_fields=strict_actual_fields,
            base_matrix=schema.comparison_matrix,
            base_has_disc=schema.has_discrepancies,
            base_has_crit=schema.has_critical_mismatch,
        )
        schema.comparison_matrix = merged_matrix
        schema.has_discrepancies = strict_disc
        schema.has_critical_mismatch = strict_crit

    # Auto-populate exporter, importer, country of origin from the draft or the system snapshot. Unknown values
    # stay empty (DOC-03): the NOT NULL columns get "" instead of an invented name or country.
    draft_dict = schema.draft_input_data or {}
    sys_dict = schema.system_snapshot_data or {}
    schema.exporter_name = _known(schema.exporter_name) or _known(draft_dict.get("exporter_name")) or _known(sys_dict.get("exporter_name")) or ""
    schema.importer_name = _known(schema.importer_name) or _known(draft_dict.get("importer_name")) or _known(sys_dict.get("importer_name")) or ""
    schema.country_of_origin = _known(schema.country_of_origin) or _known(draft_dict.get("country_of_origin")) or _known(sys_dict.get("country_of_origin")) or ""

    schema.serial_number = schema.serial_number or draft_dict.get("serial_number")
    schema.is_issued_retrospectively = bool(schema.is_issued_retrospectively or draft_dict.get("is_issued_retrospectively"))
    schema.marks_and_numbers = schema.marks_and_numbers or draft_dict.get("marks_and_numbers")
    schema.exporter_declaration_place = schema.exporter_declaration_place or draft_dict.get("exporter_declaration_place")
    schema.exporter_declaration_date = schema.exporter_declaration_date or draft_dict.get("exporter_declaration_date")
    schema.certifying_authority_place = schema.certifying_authority_place or draft_dict.get("certifying_authority_place")
    schema.certification_date = schema.certification_date or draft_dict.get("certification_date")
    schema.hs_code = schema.hs_code or draft_dict.get("hs_code")
    schema.gross_weight_kg = schema.gross_weight_kg if schema.gross_weight_kg is not None else draft_dict.get("gross_weight_kg")
    schema.packages_count = schema.packages_count if schema.packages_count is not None else draft_dict.get("packages_count")
    schema.acid_number = schema.acid_number or draft_dict.get("acid_number")

    authority_info: Optional[Dict[str, Any]] = None
    if is_draft:
        schema.status = "Draft Generated"
    elif requested_non_approved:
        schema.status = requested_status
        schema.reviewed_by = actor_name
        schema.reviewed_at = datetime.now(timezone.utc)
    else:
        if schema.has_discrepancies or schema.has_critical_mismatch:
            authority_info = ensure_exception_for_material_discrepancies(
                db,
                manager_override=bool(getattr(schema, "manager_override", False)),
                override_reason=schema.override_reason,
                affected_fields=strict_affected,
                blocking_reasons=strict_blocking,
                actor=actor,
                user=actor_name,
            )
            schema.override_reason = authority_info["reason"]
        if not schema.country_of_origin:
            raise _bad_request("لا يمكن اعتماد دراسة شهادة المنشأ بدون بلد منشأ معروف. يرجى إدخال بلد المنشأ أولاً.")
        _check_cross_file_duplicate_coo_certificate(db, schema.certificate_number, schema.import_file_id)
        schema.status = "Approved"
        schema.reviewed_by = actor_name
        schema.reviewed_at = datetime.now(timezone.utc)

    existing_certified = repo.get_coo_review_by_file_id(db, schema.import_file_id, include_inactive=False, include_drafts=False)
    if existing_certified:
        if is_draft:
            raise _conflict(
                f"يوجد بالفعل دراسة معتمدة لشهادة المنشأ لهذا الملف ({existing_certified.coo_review_code}): "
                f"لا يمكن حفظ مسودة فوقها."
            )
        raise _conflict(
            f"يوجد بالفعل دراسة معتمدة لشهادة المنشأ لهذا الملف ({existing_certified.coo_review_code}): "
            f"الدراسة المعتمدة مقفلة ولا يمكن اعتماد دراسة جديدة فوقها."
        )
    existing = repo.get_coo_review_by_file_id(db, schema.import_file_id, include_inactive=False, include_drafts=True)
    if not is_draft and not requested_non_approved and existing is not None:
        from modules.import_documentation.coo_items_service import validate_eur1_approval_items
        validate_eur1_approval_items(db, existing.coo_review_id, schema.certificate_type)
    last_edited_by = (existing.updated_by or existing.created_by) if existing else None
    if existing:
        update_data = schema.model_dump(exclude_unset=True)
        update_data.pop("manager_override", None)
        update_data.update({
            "system_snapshot_data": schema.system_snapshot_data,
            "comparison_matrix": schema.comparison_matrix,
            "has_discrepancies": schema.has_discrepancies,
            "has_critical_mismatch": schema.has_critical_mismatch,
            "exporter_name": schema.exporter_name,
            "importer_name": schema.importer_name,
            "country_of_origin": schema.country_of_origin,
            "status": schema.status,
            "override_reason": schema.override_reason,
            "reviewed_by": schema.reviewed_by,
            "reviewed_at": schema.reviewed_at,
        })
        update_schema = CertificateOfOriginReviewUpdate(**update_data)
        saved_session = repo.update_coo_review(db, existing.coo_review_id, update_schema, commit=False, user=actor_name)
    else:
        saved_session = repo.create_coo_review(db, schema, commit=False, user=actor_name)
    if saved_session is not None:
        if authority_info is not None:
            log_material_exception_audit(
                db,
                entity_type="CertificateOfOriginReviewSession",
                entity_id=saved_session.coo_review_id,
                entity_code=saved_session.coo_review_code,
                authority_info=authority_info,
                affected_fields=strict_affected,
                blocking_reasons=strict_blocking,
                notes=saved_session.notes,
                old_status="Draft Generated" if existing else None,
                last_edited_by=last_edited_by,
                commit=False,
            )
        from modules.import_documentation.readiness_clearance_service import (
            invalidate_readiness_clearance_for_file,
        )
        invalidate_readiness_clearance_for_file(
            db,
            saved_session.import_file_id,
            reason=f"COO/EUR.1 review {saved_session.coo_review_code} created/updated",
            actor=actor_name,
            commit=False,
        )
        db.commit()
        db.refresh(saved_session)

    # If approved/certified (not draft or Correction Requested), sync to Customs Document Approvals and Central Lifecycle (DOC-11)
    if not is_draft and saved_session is not None and saved_session.status in _COO_APPROVED_STATUSES:
        import sys
        _facade = sys.modules.get("modules.import_documentation.service")
        _fn = getattr(_facade, "_coo_certified_follow_ups", _coo_certified_follow_ups) if _facade else _coo_certified_follow_ups
        _fn(db, schema.import_file_id, schema.certificate_type, schema.certificate_number, actor_name)
        db.refresh(saved_session)

    return saved_session


def update_coo_review_service(
    db: Session,
    review_id: int,
    schema: CertificateOfOriginReviewUpdate,
    user: Optional[str] = None,
    actor: Optional[Any] = None,
) -> CertificateOfOriginReviewSession:
    validate_status("coo", schema.status)
    review = repo.get_coo_review_by_id(db, review_id)
    if not review:
        raise not_found(LABEL_COO_REVIEW, review_id)
    fields = schema.model_fields_set

    if not review.is_draft and review.status not in _COO_NON_APPROVED_STATUSES:
        disallowed = set(fields) - {"notes", "override_reason"}
        if disallowed:
            raise _conflict(
                f"دراسة شهادة المنشأ ({review.coo_review_code}) معتمدة ومقفلة: "
                f"لا يمكن تعديل الحقول ({', '.join(sorted(disallowed))})، يسمح فقط بتعديل الملاحظات."
            )
        if "notes" in fields:
            review.notes = schema.notes
            review.updated_by = _actor(user)
            db.commit()
            db.refresh(review)
        elif "override_reason" in fields:
            review.override_reason = schema.override_reason
            review.updated_by = _actor(user)
            db.commit()
            db.refresh(review)
        return review

    def _merged(name: str) -> Any:
        return getattr(schema, name) if name in fields else getattr(review, name)

    is_draft = bool(_merged("is_draft"))
    requested_status = schema.status if "status" in fields else None
    requested_non_approved = (
        not is_draft
        and requested_status in _COO_NON_APPROVED_STATUSES
        and not bool(getattr(schema, "manager_override", False))
    )
    if is_draft and not review.is_draft and review.status not in _COO_NON_APPROVED_STATUSES:
        raise _conflict(f"دراسة شهادة المنشأ ({review.coo_review_code}) معتمدة: لا يمكن إعادتها إلى مسودة.")

    data = schema.model_dump(exclude_unset=True)
    data.pop("status", None)
    data.pop("reviewed_by", None)
    data.pop("reviewed_at", None)
    for name in ("exporter_name", "importer_name", "country_of_origin"):
        if name in data and data[name] is None:
            data[name] = ""  # NOT NULL columns: unknown stays empty
    clean = CertificateOfOriginReviewUpdate(**data)

    draft_dict = _merged("draft_input_data") or {}
    clean.serial_number = clean.serial_number or draft_dict.get("serial_number")
    clean.is_issued_retrospectively = bool(clean.is_issued_retrospectively or draft_dict.get("is_issued_retrospectively"))
    clean.exporter_declaration_place = clean.exporter_declaration_place or draft_dict.get("exporter_declaration_place")
    clean.exporter_declaration_date = clean.exporter_declaration_date or draft_dict.get("exporter_declaration_date")
    clean.certifying_authority_place = clean.certifying_authority_place or draft_dict.get("certifying_authority_place")
    clean.certification_date = clean.certification_date or draft_dict.get("certification_date")
    clean.hs_code = clean.hs_code or draft_dict.get("hs_code")
    clean.gross_weight_kg = clean.gross_weight_kg if clean.gross_weight_kg is not None else draft_dict.get("gross_weight_kg")
    clean.packages_count = clean.packages_count if clean.packages_count is not None else draft_dict.get("packages_count")
    clean.acid_number = clean.acid_number or draft_dict.get("acid_number")

    authority_info: Optional[Dict[str, Any]] = None
    strict_affected: List[str] = []
    strict_blocking: List[str] = []
    if not is_draft:
        # Review #13 + FIX-W2.3-b: a certified save always uses the unified zero-tolerance comparison.
        strict_actual_fields = _extract_coo_actual_fields(
            draft_dict,
            type(
                "_MergedCOO",
                (),
                {col: _merged(col) for col in (
                    "exporter_name",
                    "importer_name",
                    "country_of_origin",
                    "destination_country",
                    "invoice_number",
                    "hs_code",
                    "acid_number",
                    "marks_and_numbers",
                    "gross_weight_kg",
                    "packages_count",
                )},
            )(),
        )
        comp = compare_coo_service(db, COOComparisonRequest(
            import_file_id=review.import_file_id,
            certificate_type=_merged("certificate_type"),
            draft_fields=draft_dict,
        ))
        doc_type = "EUR1" if "EUR" in (_merged("certificate_type") or "").upper() else "COO"
        (
            merged_matrix,
            has_disc,
            has_crit,
            strict_affected,
            strict_blocking,
        ) = _merge_strict_certificate_gate(
            db,
            import_file_id=review.import_file_id,
            doc_type=doc_type,
            actual_fields=strict_actual_fields,
            base_matrix=comp["comparison_matrix"],
            base_has_disc=bool(comp["has_discrepancies"]),
            base_has_crit=bool(comp["has_critical_mismatch"]),
        )
        clean.comparison_matrix = merged_matrix
        clean.has_discrepancies = has_disc
        clean.has_critical_mismatch = has_crit
    else:
        derived_disc, derived_crit = _matrix_flags(_merged("comparison_matrix"))
        has_disc = bool(_merged("has_discrepancies") or derived_disc)
        has_crit = bool(_merged("has_critical_mismatch") or derived_crit)
    if is_draft:
        clean.status = "Draft Generated"
    elif requested_non_approved:
        clean.status = requested_status
        clean.reviewed_by = _actor(user)
        clean.reviewed_at = datetime.now(timezone.utc)
    else:
        actor_name = _actor(user)
        from modules.import_documentation.coo_items_service import validate_eur1_approval_items
        validate_eur1_approval_items(db, review_id, _merged("certificate_type"))
        if has_disc or has_crit:
            authority_info = ensure_exception_for_material_discrepancies(
                db,
                manager_override=bool(getattr(schema, "manager_override", False)),
                override_reason=_merged("override_reason"),
                affected_fields=strict_affected,
                blocking_reasons=strict_blocking,
                actor=actor,
                user=actor_name,
            )
            clean.override_reason = authority_info["reason"]
        if not _known(_merged("country_of_origin")):
            raise _bad_request("لا يمكن اعتماد دراسة شهادة المنشأ بدون بلد منشأ معروف. يرجى إدخال بلد المنشأ أولاً.")
        _check_cross_file_duplicate_coo_certificate(db, _merged("certificate_number"), review.import_file_id)
        clean.status = "Approved"
        clean.reviewed_by = actor_name
        clean.reviewed_at = datetime.now(timezone.utc)
    becomes_certified = (
        (bool(review.is_draft) or review.status not in _COO_APPROVED_STATUSES)
        and not is_draft
        and clean.status in _COO_APPROVED_STATUSES
    )
    last_edited_by = review.updated_by or review.created_by
    old_status = review.status
    saved = repo.update_coo_review(db, review_id, clean, commit=False, user=_actor(user))
    if saved is not None:
        if authority_info is not None:
            log_material_exception_audit(
                db,
                entity_type="CertificateOfOriginReviewSession",
                entity_id=saved.coo_review_id,
                entity_code=saved.coo_review_code,
                authority_info=authority_info,
                affected_fields=strict_affected,
                blocking_reasons=strict_blocking,
                notes=saved.notes,
                old_status=old_status,
                last_edited_by=last_edited_by,
                commit=False,
            )
        from modules.import_documentation.readiness_clearance_service import (
            invalidate_readiness_clearance_for_file,
        )
        invalidate_readiness_clearance_for_file(
            db,
            saved.import_file_id,
            reason=f"COO/EUR.1 review {saved.coo_review_code} updated",
            actor=_actor(user),
            commit=False,
        )
        db.commit()
        db.refresh(saved)
    if becomes_certified:
        import sys
        _facade = sys.modules.get("modules.import_documentation.service")
        _fn = getattr(_facade, "_coo_certified_follow_ups", _coo_certified_follow_ups) if _facade else _coo_certified_follow_ups
        _fn(db, saved.import_file_id, saved.certificate_type, saved.certificate_number, clean.reviewed_by)
        db.refresh(saved)
    return saved


def approve_coo_material_exception_service(
    db: Session,
    review_id: int,
    *,
    reason: Optional[str],
    notes: Optional[str] = None,
    user: Optional[str] = None,
    actor: Optional[Any] = None,
) -> CertificateOfOriginReviewSession:
    """Dedicated manager endpoint helper (`can_approve` + `smart_checklists.override`) to approve COO/EUR.1 with material discrepancies."""
    from modules.import_documentation.material_exception_authority import validate_manager_override_authority

    validate_manager_override_authority(db, reason=reason, actor=actor, user=user)
    payload = CertificateOfOriginReviewUpdate(
        is_draft=False,
        status="Approved",
        manager_override=True,
        override_reason=reason,
        notes=notes,
    )
    return update_coo_review_service(db, review_id, payload, user=user, actor=actor)


# --- 4. INSPECTION CERTIFICATE (COC / COA / VOC) VERIFICATION ENGINE ---
def compare_inspection_cert_service(db: Session, request: InspectionComparisonRequest) -> dict:
    imp_file = _active_import_file(db, request.import_file_id, status_code=status.HTTP_404_NOT_FOUND)
    company = db.query(ImportCompany).filter(ImportCompany.company_id == imp_file.company_id).first() if imp_file.company_id else None
    supplier = db.query(Supplier).filter(Supplier.supplier_id == imp_file.supplier_id).first() if imp_file.supplier_id else None
    acid_session = db.query(AcidRegistrationSession).filter(
        AcidRegistrationSession.import_file_id == request.import_file_id,
        AcidRegistrationSession.is_active == True
    ).first()

    acid_val = (acid_session.acid_number if acid_session else None) or getattr(imp_file, 'acid_number', None) or None
    country_val = getattr(supplier, 'country_name', None) or getattr(imp_file, 'country_of_origin', None) or None

    draft_fields = dict(request.draft_fields or {})
    raw_insp_text = getattr(request, "raw_text", None)
    if not raw_insp_text and getattr(request, "document_id", None) is not None:
        ver_doc = resolve_latest_version_document(
            db, request.import_file_id, document_id=request.document_id
        )
        if ver_doc and ver_doc.get("raw_text"):
            raw_insp_text = ver_doc["raw_text"]
    if raw_insp_text and not draft_fields:
        extracted_insp = extract_inspection_voc_certificate_text(raw_insp_text)
        if isinstance(extracted_insp, dict):
            draft_fields.update({k: v for k, v in extracted_insp.items() if v})

    # Originating Inspection Request (Step 7 Linkage)
    from modules.inspection_requests.model import InspectionRequest
    insp_req = (
        db.query(InspectionRequest)
        .filter(
            InspectionRequest.import_file_id == request.import_file_id,
            InspectionRequest.is_active == True,
            InspectionRequest.status != "Cancelled",
        )
        .order_by(InspectionRequest.request_id.desc())
        .first()
    )

    expected_agency = (insp_req.inspection_body_name if insp_req else None) or request.inspection_agency
    expected_standard = (insp_req.standard_specification if insp_req and insp_req.standard_specification else None) or "Egyptian Standard ES / EN 13501-1:2018"

    sys_snapshot = {
        "importer_name": company.importer_name if company else imp_file.company_name,
        "exporter_name": supplier.company_name if supplier else imp_file.supplier_name,
        "acid_number": acid_val,
        "country_of_origin": country_val,
        "inspection_agency": expected_agency,
        "inspection_type": request.inspection_type,
        "regulatory_authority": "General Organization for Export and Import Control (GOEIC)",
        "invoice_number": getattr(imp_file, 'pi_number', None) or (draft_fields.get("invoice_number") if draft_fields else None) or (acid_session.proforma_invoice_no if acid_session else None) or None,
        "standard_specification": expected_standard,
    }

    matrix = []
    has_critical = False
    has_discrepancies = False

    insp_checks = [
        ("inspection_agency", "جهة الفحص والمعاينة (Inspection Agency)", True),
        ("importer_name", "اسم المستورد (Importer Name)", True),
        ("exporter_name", "اسم المصدر (Exporter Name)", True),
        ("acid_number", "رقم القيد الجمركي المسبق للشحنة (ACID Number)", False),
        ("country_of_origin", "بلد المنشأ (Country of Origin)", False),
        ("regulatory_authority", "الجهة الرقابية المصرية المختصة (Regulatory Authority)", True),
        ("invoice_number", "رقم الفاتورة الخاضعة للفحص (Invoice No)", True),
        ("standard_specification", "المواصفة القياسية المعتمدة (Specification)", False),
    ]

    for key, label_ar, is_critical in insp_checks:
        sys_val = sys_snapshot.get(key)
        drf_val = draft_fields.get(key)
        
        # Smart Field Matching
        if drf_val is None or not str(drf_val).strip():
            if not is_critical:
                matrix.append(finalize_structured_values({
                    "field_key": key,
                    "field_label_ar": label_ar,
                    "system_value": sys_val,
                    "draft_value": Placeholder("OPTIONAL_NOT_INCLUDED"),
                    "match_status": "MATCH",
                    "severity": "NONE",
                    **coded_text("details", "DOC_INSPECTION_OPTIONAL_NOT_INCLUDED"),
                }))
                continue
            has_discrepancies = True
            has_critical = True
            matrix.append(_extraction_failed_row(
                key, label_ar, sys_val,
                severity="BLOCKING",
                details_code="DOC_INSPECTION_VALUE_NOT_FOUND",
            ))
            continue
        elif key == "regulatory_authority":
            sys_is_goeic = bool(re.search(r'GOEIC|Export and Import Control|الصادرات والواردات', str(sys_val), re.I))
            drf_is_goeic = bool(re.search(r'GOEIC|Export and Import Control|الصادرات والواردات', str(drf_val), re.I))
            if sys_is_goeic and drf_is_goeic:
                matched, ratio = True, 1.0
            else:
                matched, ratio = _fuzzy_match(sys_val, drf_val, threshold=0.75)
        elif key == "importer_name" or key == "exporter_name":
            # Token set matching ignoring corporate suffixes
            s_clean = re.sub(r'(?:SPA|S\.P\.A\.|LTD|CO\.|COMPANY|LLC|CORPORATION|UAB|INTERNATIONAL|FOR|TRADING|AND|CORPET)', '', str(sys_val).upper()).strip()
            d_clean = re.sub(r'(?:SPA|S\.P\.A\.|LTD|CO\.|COMPANY|LLC|CORPORATION|UAB|INTERNATIONAL|FOR|TRADING|AND|CORPET)', '', str(drf_val).upper()).strip()
            if s_clean and d_clean and (s_clean in d_clean or d_clean in s_clean or _fuzzy_match(s_clean, d_clean, threshold=0.65)[0]):
                matched, ratio = True, 1.0
            else:
                matched, ratio = _fuzzy_match(sys_val, drf_val, threshold=0.75)
        elif key == "country_of_origin":
            matched, ratio = _compare_origins(str(sys_val or ""), str(drf_val or ""))
        elif key == "acid_number":
            s_acid = re.sub(r'\D', '', str(sys_val or ""))
            d_acid = re.sub(r'\D', '', str(drf_val or ""))
            if s_acid and d_acid and (s_acid == d_acid or s_acid in d_acid or d_acid in s_acid):
                matched, ratio = True, 1.0
            else:
                matched, ratio = (s_acid == d_acid), (1.0 if s_acid == d_acid else 0.0)
        elif key == "invoice_number":
            s_invs = re.findall(r'[A-Za-z0-9\-_]{4,}', str(sys_val or ""))
            d_invs = re.findall(r'[A-Za-z0-9\-_]{4,}', str(drf_val or ""))
            if any(si in d_invs for si in s_invs) or any(di in s_invs for di in d_invs) or (sys_val and drf_val and (str(sys_val) in str(drf_val) or str(drf_val) in str(sys_val))):
                matched, ratio = True, 1.0
            else:
                matched, ratio = _fuzzy_match(sys_val, drf_val, threshold=0.70)
        elif key == "standard_specification":
            matched, ratio = True, 1.0 if bool(drf_val) else (False, 0.0)
        else:
            matched, ratio = _fuzzy_match(sys_val, drf_val, threshold=0.80)

        if matched:
            match_status = "MATCH"
            severity = "NONE"
        else:
            has_discrepancies = True
            if is_critical:
                has_critical = True
                match_status = "MISMATCH_CRITICAL"
                severity = "BLOCKING"
            else:
                match_status = "MISMATCH_MINOR"
                severity = "WARNING"

        matrix.append({
            "field_key": key,
            "field_label_ar": label_ar,
            "system_value": sys_val,
            "draft_value": drf_val,
            "match_status": match_status,
            "severity": severity,
            **coded_text("details", "DOC_INSPECTION_MATCH_RATE", match_pct=round(ratio * 100, 1)),
        })

    # Certificate Expiry Check relative to planned loading/sailing date
    cert_expiry_str = draft_fields.get("expiry_date")
    if cert_expiry_str:
        try:
            exp_date = date.fromisoformat(str(cert_expiry_str)[:10])
            sailing_val = getattr(imp_file, 'expected_sailing_date', None) or getattr(imp_file, 'sailing_date', None)
            if isinstance(sailing_val, str):
                try:
                    sailing_val = date.fromisoformat(sailing_val[:10])
                except (ValueError, TypeError) as exc:
                    logger.warning("Failed parsing sailing date '%s' for import_file_id=%s: %s", sailing_val, request.import_file_id, exc)
                    sailing_val = None
            ref_date = sailing_val or date.today()
            if exp_date < ref_date:
                has_discrepancies = True
                has_critical = True
                matrix.append({
                    "field_key": "expiry_date",
                    "field_label_ar": "صلاحية شهادة الفحص وتاريخ الإبحار (Certificate Validity vs Sailing)",
                    "system_value": f"تاريخ الشحن المرجعي: {ref_date}",
                    "draft_value": f"تاريخ انتهاء الشهادة: {exp_date}",
                    "match_status": "MISMATCH_CRITICAL",
                    "severity": "BLOCKING",
                    "details": f"شهادة الفحص منتهية الصلاحية ({exp_date}) قبل أو أثناء موعد الإبحار/الشحن ({ref_date}).",
                })
        except (ValueError, TypeError, AttributeError) as exc:
            logger.exception("Failed parsing certificate expiry date '%s' for import_file_id=%s: %s", cert_expiry_str, request.import_file_id, exc)
            has_discrepancies = True
            matrix.append({
                "field_key": "expiry_date",
                "field_label_ar": "صلاحية شهادة الفحص وتاريخ الإبحار (Certificate Validity vs Sailing)",
                "system_value": "تاريخ صالح بصيغة YYYY-MM-DD",
                "draft_value": f"تنسيق تاريخ غير قياسي: {cert_expiry_str}",
                "match_status": "MISMATCH_WARNING",
                "severity": "WARNING",
                "details": f"تعذر قراءة تاريخ انتهاء شهادة الفحص آلياً بسبب تنسيق غير قياسي ({cert_expiry_str}) — تنبيه (WARNING) يتطلب مراجعة بشرية يدوية قبل الشحن ولا يمنع الاعتماد آلياً.",
            })

    status_calc = "Verified" if not has_discrepancies else ("Discrepancy_Accepted" if not has_critical else "Correction Requested")

    return {
        "import_file_id": request.import_file_id,
        "inspection_type": request.inspection_type,
        "inspection_agency": request.inspection_agency,
        "system_snapshot_data": sys_snapshot,
        "draft_input_data": draft_fields,
        "comparison_matrix": matrix,
        "has_discrepancies": has_discrepancies,
        "has_critical_mismatch": has_critical,
        "status": status_calc,
    }


def _inspection_status(
    has_disc: bool,
    has_crit: bool,
    override_reason: Optional[str],
    *,
    db: Optional[Session] = None,
    manager_override: bool = False,
    affected_fields: Sequence[str] = (),
    blocking_reasons: Sequence[str] = (),
    actor: Optional[Any] = None,
    user: Optional[str] = None,
    requested_non_approved: bool = False,
    requested_status: Optional[str] = None,
) -> Tuple[str, Optional[Dict[str, Any]]]:
    """Server-computed inspection review status (FIX-W2.3-b):
    - Clean -> 'Verified'.
    - Explicit non-accepted review save ('Correction Requested' / 'Rejected') without
      manager_override -> saves non-approved status without advancing lifecycle.
    - Any discrepancy/missing material field -> requires manager_override + role in
      (ADMIN, MANAGER, GENERAL_MANAGER) + smart_checklists.override + reason >= 5
      before granting 'Discrepancy_Accepted'."""
    if not (has_disc or has_crit):
        return "Verified", None
    if requested_non_approved and requested_status in _INSPECTION_NON_APPROVED_STATUSES and not manager_override:
        return requested_status, None
    if db is None:
        raise HTTPException(status_code=400, detail=_INSPECTION_JUSTIFICATION_DETAIL)
    authority_info = ensure_exception_for_material_discrepancies(
        db,
        manager_override=manager_override,
        override_reason=override_reason,
        affected_fields=affected_fields,
        blocking_reasons=blocking_reasons,
        actor=actor,
        user=user,
    )
    return "Discrepancy_Accepted", authority_info


def create_inspection_review_service(
    db: Session,
    schema: InspectionCertificateReviewCreate,
    user: Optional[str] = None,
    actor: Optional[Any] = None,
) -> InspectionCertificateReviewSession:
    validate_status("inspection", schema.status)
    _active_import_file(db, schema.import_file_id)
    _require_active_po(db, schema.po_id)
    actor_name = _actor(user, schema.reviewed_by)
    explicit_fields = set(getattr(schema, "model_fields_set", set()))
    requested_status = schema.status if "status" in explicit_fields else None
    requested_non_approved = requested_status in _INSPECTION_NON_APPROVED_STATUSES

    # Auto-link to Pre-Shipment Inspection Request (Step 7 Linkage)
    if not schema.inspection_request_id:
        from modules.inspection_requests.model import InspectionRequest
        insp_req = (
            db.query(InspectionRequest)
            .filter(
                InspectionRequest.import_file_id == schema.import_file_id,
                InspectionRequest.is_active == True,
                InspectionRequest.status != "Cancelled",
            )
            .order_by(InspectionRequest.request_id.desc())
            .first()
        )
        if insp_req:
            schema.inspection_request_id = insp_req.request_id
            if schema.inspection_agency in ("SGS", "", "COTECNA") and insp_req.inspection_body_name:
                schema.inspection_agency = insp_req.inspection_body_name
            if (not schema.certificate_number or schema.certificate_number == "DRAFT-INSP") and insp_req.certificate_number:
                schema.certificate_number = insp_req.certificate_number
            if insp_req.certificate_issue_date:
                schema.issue_date = insp_req.certificate_issue_date
            if insp_req.certificate_expiry_date:
                schema.expiry_date = insp_req.certificate_expiry_date

    if not schema.inspection_request_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "code": "INSPECTION_REQUEST_ID_REQUIRED",
                "message": "يجب ربط جلسة مراجعة شهادة الفحص بطلب فحص صادر (inspection_request_id).",
            },
        )

    strict_actual_fields = _extract_inspection_actual_fields(
        schema.draft_input_data, schema, explicit_fields
    )

    # Review #13 + FIX-W2.3-b: unified strict gate + expiry evaluation on server.
    comp = compare_inspection_cert_service(db, InspectionComparisonRequest(
        import_file_id=schema.import_file_id,
        inspection_type=schema.inspection_type,
        inspection_agency=schema.inspection_agency,
        draft_fields=schema.draft_input_data,
    ))
    base_matrix = list(comp["comparison_matrix"])
    derived_disc, derived_crit = _matrix_flags(base_matrix)
    (
        merged_matrix,
        has_disc,
        has_crit,
        strict_affected,
        strict_blocking,
    ) = _merge_strict_certificate_gate(
        db,
        import_file_id=schema.import_file_id,
        doc_type="ILAC_INSPECTION",
        actual_fields=strict_actual_fields,
        base_matrix=base_matrix,
        base_has_disc=bool(comp["has_discrepancies"] or derived_disc),
        base_has_crit=bool(comp["has_critical_mismatch"] or derived_crit),
    )
    schema.system_snapshot_data = comp["system_snapshot_data"]
    schema.comparison_matrix = merged_matrix
    schema.has_discrepancies = has_disc
    schema.has_critical_mismatch = has_crit

    computed_status, authority_info = _inspection_status(
        has_disc,
        has_crit,
        schema.override_reason,
        db=db,
        manager_override=bool(getattr(schema, "manager_override", False)),
        affected_fields=strict_affected,
        blocking_reasons=strict_blocking,
        actor=actor,
        user=actor_name,
        requested_non_approved=requested_non_approved,
        requested_status=requested_status,
    )
    schema.status = computed_status
    if authority_info is not None:
        schema.override_reason = authority_info["reason"]
    schema.reviewed_by = actor_name
    schema.reviewed_at = datetime.now(timezone.utc)

    existing = repo.get_inspection_review_by_file_id(db, schema.import_file_id, include_inactive=False)
    last_edited_by = (existing.updated_by or existing.created_by) if existing else None
    old_status = existing.status if existing else None
    if existing:
        update_data = schema.model_dump(exclude_unset=True)
        update_data.pop("manager_override", None)
        update_data.update({
            "system_snapshot_data": schema.system_snapshot_data,
            "comparison_matrix": schema.comparison_matrix,
            "has_discrepancies": schema.has_discrepancies,
            "has_critical_mismatch": schema.has_critical_mismatch,
            "status": schema.status,
            "override_reason": schema.override_reason,
            "reviewed_by": schema.reviewed_by,
            "reviewed_at": schema.reviewed_at,
        })
        update_schema = InspectionCertificateReviewUpdate(**update_data)
        saved = repo.update_inspection_review(db, existing.inspection_review_id, update_schema, commit=False, user=actor_name)
    else:
        saved = repo.create_inspection_review(db, schema, commit=False, user=actor_name)
    if saved is not None:
        if authority_info is not None:
            log_material_exception_audit(
                db,
                entity_type="InspectionCertificateReviewSession",
                entity_id=saved.inspection_review_id,
                entity_code=saved.inspection_review_code,
                authority_info=authority_info,
                affected_fields=strict_affected,
                blocking_reasons=strict_blocking,
                notes=None,
                old_status=old_status,
                last_edited_by=last_edited_by,
                commit=False,
            )
        from modules.import_documentation.readiness_clearance_service import (
            invalidate_readiness_clearance_for_file,
        )
        invalidate_readiness_clearance_for_file(
            db,
            saved.import_file_id,
            reason=f"Inspection certificate review {saved.inspection_review_code} created/updated",
            actor=actor_name,
            commit=False,
        )
        db.commit()
        db.refresh(saved)

    # Two-way sync: update InspectionRequest with certificate details
    if saved.inspection_request_id:
        from modules.inspection_requests.service import sync_certificate_from_review_session_service
        sync_certificate_from_review_session_service(
            db,
            request_id=saved.inspection_request_id,
            certificate_number=saved.certificate_number,
            issue_date=saved.issue_date,
            expiry_date=saved.expiry_date,
            user=actor_name,
        )

    # Advance Central Lifecycle (STEP_08_COC -> STEP_09)
    if saved.status in _INSPECTION_APPROVED_STATUSES:
        file_id, review_code = saved.import_file_id, saved.inspection_review_code
        _lifecycle_follow_up(
            db, "Lifecycle advance STEP_08_COC->STEP_09",
            import_file_id=file_id,
            completed_step_code="STEP_08_COC",
            target_step_codes=["STEP_09"],
            notes_msg=msg("DOC_INSPECTION_REVIEW_APPROVED", review_code=review_code),
            assigned_user="Compliance Officer",
        )
        db.refresh(saved)

    return saved


def update_inspection_review_service(
    db: Session,
    review_id: int,
    schema: InspectionCertificateReviewUpdate,
    user: Optional[str] = None,
    actor: Optional[Any] = None,
) -> InspectionCertificateReviewSession:
    validate_status("inspection", schema.status)
    review = repo.get_inspection_review_by_id(db, review_id)
    if not review:
        raise not_found(LABEL_INSPECTION_REVIEW, review_id)
    fields = schema.model_fields_set
    actor_name = _actor(user)
    requested_status = schema.status if "status" in fields else None
    requested_non_approved = requested_status in _INSPECTION_NON_APPROVED_STATUSES

    def _merged(name: str) -> Any:
        return getattr(schema, name) if name in fields else getattr(review, name)

    data = schema.model_dump(exclude_unset=True)
    for name in ("status", "reviewed_by", "reviewed_at", "manager_override"):
        data.pop(name, None)
    clean = InspectionCertificateReviewUpdate(**data)

    merged_draft = _merged("draft_input_data")
    strict_actual_fields = _extract_inspection_actual_fields(
        merged_draft,
        type(
            "_MergedInsp",
            (),
            {col: _merged(col) for col in ("inspection_agency", "regulatory_authority", "certificate_number", "standard_specification")},
        )(),
        explicit_fields=fields | {"inspection_agency", "regulatory_authority", "certificate_number", "standard_specification"},
    )
    comp = compare_inspection_cert_service(db, InspectionComparisonRequest(
        import_file_id=review.import_file_id,
        inspection_type=_merged("inspection_type"),
        inspection_agency=_merged("inspection_agency"),
        draft_fields=merged_draft,
    ))
    (
        merged_matrix,
        has_disc,
        has_crit,
        strict_affected,
        strict_blocking,
    ) = _merge_strict_certificate_gate(
        db,
        import_file_id=review.import_file_id,
        doc_type="ILAC_INSPECTION",
        actual_fields=strict_actual_fields,
        base_matrix=comp["comparison_matrix"],
        base_has_disc=bool(comp["has_discrepancies"]),
        base_has_crit=bool(comp["has_critical_mismatch"]),
    )
    clean.comparison_matrix = merged_matrix
    clean.has_discrepancies = has_disc
    clean.has_critical_mismatch = has_crit
    computed_status, authority_info = _inspection_status(
        has_disc,
        has_crit,
        _merged("override_reason"),
        db=db,
        manager_override=bool(getattr(schema, "manager_override", False)),
        affected_fields=strict_affected,
        blocking_reasons=strict_blocking,
        actor=actor,
        user=actor_name,
        requested_non_approved=requested_non_approved,
        requested_status=requested_status,
    )
    clean.status = computed_status
    if authority_info is not None:
        clean.override_reason = authority_info["reason"]
    clean.reviewed_by = actor_name
    clean.reviewed_at = datetime.now(timezone.utc)

    last_edited_by = review.updated_by or review.created_by
    old_status = review.status
    saved = repo.update_inspection_review(db, review_id, clean, commit=False, user=actor_name)
    if saved is not None:
        if authority_info is not None:
            log_material_exception_audit(
                db,
                entity_type="InspectionCertificateReviewSession",
                entity_id=saved.inspection_review_id,
                entity_code=saved.inspection_review_code,
                authority_info=authority_info,
                affected_fields=strict_affected,
                blocking_reasons=strict_blocking,
                notes=None,
                old_status=old_status,
                last_edited_by=last_edited_by,
                commit=False,
            )
        from modules.import_documentation.readiness_clearance_service import (
            invalidate_readiness_clearance_for_file,
        )
        invalidate_readiness_clearance_for_file(
            db,
            saved.import_file_id,
            reason=f"Inspection certificate review {saved.inspection_review_code} updated",
            actor=actor_name,
            commit=False,
        )
        db.commit()
        db.refresh(saved)

    # Two-way sync: update InspectionRequest with certificate details
    if saved.inspection_request_id:
        from modules.inspection_requests.service import sync_certificate_from_review_session_service
        sync_certificate_from_review_session_service(
            db,
            request_id=saved.inspection_request_id,
            certificate_number=saved.certificate_number,
            issue_date=saved.issue_date,
            expiry_date=saved.expiry_date,
            user=actor_name,
        )

    # Advance Central Lifecycle (STEP_08_COC -> STEP_09)
    if saved.status in _INSPECTION_APPROVED_STATUSES:
        file_id, review_code = saved.import_file_id, saved.inspection_review_code
        _lifecycle_follow_up(
            db, "Lifecycle advance STEP_08_COC->STEP_09",
            import_file_id=file_id,
            completed_step_code="STEP_08_COC",
            target_step_codes=["STEP_09"],
            notes_msg=msg("DOC_INSPECTION_REVIEW_UPDATED", review_code=review_code),
            assigned_user="Compliance Officer",
        )
        db.refresh(saved)

    return saved


def approve_inspection_material_exception_service(
    db: Session,
    review_id: int,
    *,
    reason: Optional[str],
    notes: Optional[str] = None,
    user: Optional[str] = None,
    actor: Optional[Any] = None,
) -> InspectionCertificateReviewSession:
    """Dedicated manager endpoint helper (`can_approve` + `smart_checklists.override`) to approve Inspection ILAC/COC with material discrepancies."""
    from modules.import_documentation.material_exception_authority import validate_manager_override_authority

    validate_manager_override_authority(db, reason=reason, actor=actor, user=user)
    payload = InspectionCertificateReviewUpdate(
        status="Discrepancy_Accepted",
        manager_override=True,
        override_reason=reason,
    )
    return update_inspection_review_service(db, review_id, payload, user=user, actor=actor)


# --- SPECIALIZED CERTIFICATE DRAFT GENERATORS, EXTRACTION & CROSS-MATCHING ---



def extract_document_service(request: DocumentExtractRequest) -> DocumentExtractResponse:
    raw_text = request.raw_text or ""
    doc_type = request.document_type.upper()
    warnings = []
    is_draft = False

    if "CHINA" in doc_type or "CCPIT" in doc_type:
        data = extract_coo_china_ccpit_text(raw_text)
    elif "EUR" in doc_type or "EUR1" in doc_type:
        data = extract_eur1_certificate_text(raw_text)
        if not data.get("is_revised_rules"):
            warnings.append("تنبيه: عبارة 'REVISED RULES' غير واضحة في خانة الملاحظات 7 - قد لا يُقبل الإعفاء التفضيلى.")
    elif "AGADIR" in doc_type:
        data = extract_agadir_gafta_form_a_coo_text(raw_text, "AGADIR")
    elif "GAFTA" in doc_type:
        data = extract_agadir_gafta_form_a_coo_text(raw_text, "GAFTA")
    elif "FORM_A" in doc_type or "FORM A" in doc_type or "GSP" in doc_type:
        data = extract_agadir_gafta_form_a_coo_text(raw_text, "FORM_A")
    elif "STANDARD" in doc_type or "COO" in doc_type:
        data = extract_standard_coo_text(raw_text)
    elif "PSI" in doc_type or "PRE_SHIPMENT" in doc_type or "PRE-SHIPMENT" in doc_type:
        data = extract_psi_certificate_text(raw_text)
        is_draft = data.get("is_draft", False)
        if is_draft:
            warnings.append("تحذير: تقرير الفحص المسبق يحمل صفة مسودة (DRAFT) - يلزم اعتماد النسخة النهائية.")
    elif "COA" in doc_type or "ANALYSIS" in doc_type:
        data = extract_coa_certificate_text(raw_text)
    elif "INSP" in doc_type or "VOC" in doc_type or "COC" in doc_type:
        data = extract_inspection_voc_certificate_text(raw_text)
        is_draft = data.get("is_draft", False)
        if is_draft:
            warnings.append("تحذير: الشهادة الحالية تحمل صفة مسودة (DRAFT) - يجب تأكيدها خلال 48 ساعة وإصدار النسخة الرسمية.")
    elif "BL" in doc_type:
        data = extract_draft_bl_data(raw_text)
    elif "INV" in doc_type or "INVOICE" in doc_type:
        data = extract_commercial_invoice_data(raw_text)
    else:
        # Generic heuristic extraction
        acid_m = re.search(r'\b([0-9]{19})\b', raw_text)
        data = {
            "raw_text_length": len(raw_text),
            "acid_number": acid_m.group(1) if acid_m else "",
        }

    return DocumentExtractResponse(
        document_type=request.document_type,
        extracted_data=data,
        warnings=warnings,
        is_draft_detected=is_draft,
    )


def cross_match_certificates_service(db: Session, request: ThreeWayCrossMatchRequest) -> ThreeWayCrossMatchResponse:
    imp_file = db.query(ImportFile).filter(ImportFile.import_file_id == request.import_file_id).first()
    if not imp_file:
        raise HTTPException(status_code=404, detail="Import File not found")

    company = db.query(ImportCompany).filter(ImportCompany.company_id == imp_file.company_id).first() if imp_file.company_id else None
    supplier = db.query(Supplier).filter(Supplier.supplier_id == imp_file.supplier_id).first() if imp_file.supplier_id else None
    acid_session = db.query(AcidRegistrationSession).filter(
        AcidRegistrationSession.import_file_id == request.import_file_id,
        AcidRegistrationSession.is_active == True
    ).first()

    sys_acid = (acid_session.acid_number if acid_session else None) or imp_file.acid_number
    sys_importer = (company.importer_name if company else imp_file.company_name) or ""
    sys_supplier = (supplier.company_name if supplier else imp_file.supplier_name) or ""

    coo = request.coo_data or {}
    insp = request.inspection_data or {}
    bl = request.bl_data or {}
    inv = request.invoice_data or {}
    pkg = request.packing_list_data or {}

    matrix = []
    critical_discrepancies = []
    warning_discrepancies = []

    # 1. ACID Number Cross-Check
    coo_acid = coo.get("acid_number") or ""
    insp_acid = insp.get("acid_number") or ""
    bl_acid = bl.get("acid_number") or ""
    inv_acid = inv.get("acid_number") or ""

    acids_present = [a for a in [sys_acid, coo_acid, insp_acid, bl_acid, inv_acid] if a]
    acid_match = True
    if acids_present:
        first_acid = acids_present[0]
        for a in acids_present:
            if a != first_acid:
                acid_match = False
                break

    if acid_match and acids_present:
        matrix.append({
            "check_item": "رقم القيد الجمركي المسبق (ACID Number 19-digits)",
            "status": "MATCH",
            "severity": "NONE",
            "system_value": sys_acid,
            "compared_values": {"coo": coo_acid, "inspection": insp_acid, "bl": bl_acid, "invoice": inv_acid},
            "details": f"مطابقة تامة لرقم الـ ACID ({first_acid}) عبر كافة المستندات.",
        })
    else:
        critical_discrepancies.append("اختلاف أو غياب في رقم الـ ACID بين المستندات الجمركية!")
        matrix.append({
            "check_item": "رقم القيد الجمركي المسبق (ACID Number 19-digits)",
            "status": "MISMATCH_CRITICAL",
            "severity": "BLOCKING",
            "system_value": sys_acid,
            "compared_values": {"coo": coo_acid, "inspection": insp_acid, "bl": bl_acid, "invoice": inv_acid},
            "details": "عدم تطابق رقم الـ ACID يمنع الإفراج الجمركي على منظومة نافذة.",
        })

    # 2. Importer / Consignee Cross-Check
    from modules.import_documentation.doc_comparison_engine import load_doc_comparison_config, normalize_text
    coo_imp = coo.get("importer_name") or ""
    insp_imp = insp.get("importer_name") or ""
    bl_imp = bl.get("consignee") or bl.get("importer_name") or ""
    sys_imp_norm = normalize_text(sys_importer)
    m1 = normalize_text(coo_imp) == sys_imp_norm
    m2 = normalize_text(insp_imp) == sys_imp_norm
    m3 = normalize_text(bl_imp) == sys_imp_norm
    imp_matched = (m1 or not coo_imp) and (m2 or not insp_imp) and (m3 or not bl_imp)

    matrix.append({
        "check_item": "اسم الشركة المستوردة (Importer / Consignee)",
        "status": "MATCH" if imp_matched else "MISMATCH_CRITICAL",
        "severity": "NONE" if imp_matched else "BLOCKING",
        "system_value": sys_importer,
        "compared_values": {"coo": coo_imp, "inspection": insp_imp, "bl": bl_imp},
        "details": "مطابقة اسم المستورد المصري" if imp_matched else "تطابق اسم المستورد مع السجل التجاري والبطاقة الاستيرادية مطلوب.",
    })
    if not imp_matched:
        critical_discrepancies.append("اختلاف اسم المستورد بين مسودة البوليصة والشهادات.")

    # 3. Exporter / Supplier Cross-Check
    coo_exp = coo.get("exporter_name") or ""
    insp_exp = insp.get("exporter_name") or ""
    bl_exp = bl.get("shipper") or bl.get("exporter_name") or ""
    sys_exp_norm = normalize_text(sys_supplier)
    e1 = normalize_text(coo_exp) == sys_exp_norm
    e2 = normalize_text(insp_exp) == sys_exp_norm
    e3 = normalize_text(bl_exp) == sys_exp_norm
    exp_matched = (e1 or not coo_exp) and (e2 or not insp_exp) and (e3 or not bl_exp)

    matrix.append({
        "check_item": "المورد / المصدر الأجنبي (Exporter / Shipper)",
        "status": "MATCH" if exp_matched else "MISMATCH_CRITICAL",
        "severity": "NONE" if exp_matched else "BLOCKING",
        "system_value": sys_supplier,
        "compared_values": {"coo": coo_exp, "inspection": insp_exp, "bl": bl_exp},
        "details": "مطابقة تامة لبيانات المصنع والمورد الأجنبي" if exp_matched else "اختلاف في اسم أو عنوان المصدر الأجنبي.",
    })
    if not exp_matched:
        critical_discrepancies.append("اختلاف في بيانات المورد الأجنبي.")

    # 4. Gross Weight Cross-Check
    weight_tol_pct = float(load_doc_comparison_config(db).get("weight_tolerance_pct", 0.0))
    coo_wt = float(coo.get("gross_weight_kg") or 0.0)
    bl_wt = float(bl.get("total_gross_weight") or bl.get("gross_weight_kg") or 0.0)
    pkg_wt = float(pkg.get("total_gross_weight_kg") or 0.0)
    wts = [w for w in [coo_wt, bl_wt, pkg_wt] if w > 0]
    wt_matched = True
    if len(wts) >= 2:
        max_w = max(wts)
        min_w = min(wts)
        diff_pct = abs(max_w - min_w) / max_w * 100
        if diff_pct > weight_tol_pct:
            wt_matched = False
            warning_discrepancies.append(f"فرق في الوزن القائم بين المستندات بنسبة ({diff_pct:.2f}%).")

    sys_weight_val = getattr(imp_file, 'total_weight', None) or (pkg.get('total_gross_weight_kg') if pkg else None) or coo_wt or bl_wt or 0.0

    matrix.append({
        "check_item": "الوزن القائم الإجمالي (Total Gross Weight KG)",
        "status": "MATCH" if wt_matched else "MISMATCH_MINOR",
        "severity": "NONE" if wt_matched else "WARNING",
        "system_value": f"{sys_weight_val} KG",
        "compared_values": {"coo_weight": coo_wt, "bl_weight": bl_wt, "packing_weight": pkg_wt},
        "details": "الوزن متطابق تماماً" if wt_matched else "يرجى توحيد الوزن القائم في البوليصة وقائمة التعبئة لتفادي غرامات الجمارك.",
    })

    # 5. EUR.1 Revised Rules Exemption Check
    if "EUR" in str(coo.get("certificate_type", "")).upper():
        revised = coo.get("is_revised_rules", False) or "REVISED RULES" in str(coo.get("remarks", "")).upper()
        matrix.append({
            "check_item": "شرط القواعد المعدلة لليورو 1 (EUR.1 Box 7 REVISED RULES)",
            "status": "MATCH" if revised else "MISMATCH_CRITICAL",
            "severity": "NONE" if revised else "BLOCKING",
            "system_value": "REVISED RULES (إلزامي للإعفاء)",
            "compared_values": {"coo_remarks": coo.get("remarks", "")},
            "details": "مستوفٍ لقواعد المنشأ المعدلة وتطبيق ضريبة وارد 0%" if revised else "تحذير: غياب عبارة REVISED RULES قد يؤدي لرفض الإعفاء الجمركي.",
        })
        if not revised:
            critical_discrepancies.append("غياب عبارة REVISED RULES في الخانة 7 بشهادة EUR.1.")

    # 6. Inspection Draft Warning Check
    if insp.get("is_draft"):
        matrix.append({
            "check_item": "حالة شهادة الفحص (Inspection Cert Draft Status)",
            "status": "MISMATCH_MINOR",
            "severity": "WARNING",
            "system_value": "Original Final Certificate Required",
            "compared_values": {"status": "DRAFT", "warning": insp.get("draft_warning")},
            "details": "الشهادة مسودة DRAFT وتحتاج إلى تأكيد لإصدار النسخة النهائية المرقمة والموقعة.",
        })
        warning_discrepancies.append("شهادة الفحص والتفتيش الحالية مسودة وتحتاج إلى اعتماد نهائي.")

    is_safe = len(critical_discrepancies) == 0
    total_checks = len(matrix)
    passed_checks = len([m for m in matrix if m["status"] == "MATCH"])
    score = round((passed_checks / total_checks) * 100, 1) if total_checks > 0 else 100.0

    overall = "FULLY_MATCHED" if (is_safe and not warning_discrepancies) else ("ACCEPTED_WITH_WARNINGS" if is_safe else "DISCREPANCY_DETECTED")

    summary_ar = (
        f"اكتمل الفحص المتقاطع للمستندات بنسبة مطابقة {score}%. "
        + ("الشحنة مستوفية وجاهزة للربط والاعتماد الجمركي." if is_safe else f"يوجد {len(critical_discrepancies)} أخطاء حرجة تتطلب التصحيح الفوري قبل الشحن والإفراج.")
    )

    return ThreeWayCrossMatchResponse(
        import_file_id=request.import_file_id,
        import_file_code=imp_file.import_file_code or f"IMP-{request.import_file_id:04d}",
        overall_status=overall,
        match_score=score,
        is_safe_for_customs=is_safe,
        matrix=matrix,
        critical_discrepancies=critical_discrepancies,
        warning_discrepancies=warning_discrepancies,
        compliance_summary_ar=summary_ar,
    )


# --- 5. ACID & IMPORTER LEGAL DOCS EXPIRY & ETA + 30 DAYS SAFETY MARGIN ENGINE ---
_LEGAL_STATUS_CODES = {
    "EXPIRED": "DOC_LEGAL_DOC_EXPIRED",
    "CRITICAL_BREACH": "DOC_LEGAL_DOC_CRITICAL_BREACH",
    "EXPIRING_SOON": "DOC_LEGAL_DOC_EXPIRING_SOON",
    "VALID": "DOC_LEGAL_DOC_VALID",
}


def _legal_message(status_str: str, doc_kind: str, doc_number: Any, expiry: Any, eta: Any, days: int) -> Dict[str, Any]:
    """message_code + message_params of a legal-document alert (DOC-19 / C6; doc_kind = LEGAL_DOC_KIND code).
    Codes are registered centrally (see docs/plans/review-shared-needs.md)."""
    return {
        "message_code": _LEGAL_STATUS_CODES[status_str],
        "message_params": {"doc_kind": doc_kind, "doc_number": doc_number,
                           "expiry_date": str(expiry) if expiry else None, "eta_date": str(eta) if eta else None,
                           "days": days},
    }


def check_acid_and_company_docs_validity_service(db: Session, import_file_id: int) -> LegalDocsExpiryComplianceResponse:
    imp_file = _active_import_file(db, import_file_id, status_code=status.HTTP_404_NOT_FOUND)

    company = db.query(ImportCompany).filter(ImportCompany.company_id == imp_file.company_id).first() if imp_file.company_id else None
    booking = db.query(ShipmentBooking).filter(ShipmentBooking.import_file_id == import_file_id, ShipmentBooking.is_active == True).first()
    acid_session = db.query(AcidRegistrationSession).filter(AcidRegistrationSession.import_file_id == import_file_id, AcidRegistrationSession.is_active == True).first()

    today = date.today()

    # Determine Estimated Time of Arrival (ETA)
    eta_date: Optional[date] = None
    eta_source = "Estimated"

    if booking and booking.eta:
        eta_date = booking.eta.date() if hasattr(booking.eta, "date") else booking.eta
        eta_source = "Freight Booking (حجز الشحن الملاحي)"
    elif imp_file.required_eta:
        eta_date = imp_file.required_eta
        eta_source = "Import File (ملف الشحنة)"
    else:
        # Default safety assumption: DEFAULT_ETA_DAYS from today
        eta_date = today + timedelta(days=DEFAULT_ETA_DAYS)
        eta_source = "Estimated Default (+21 Days)"

    safety_window_date = eta_date + timedelta(days=ETA_SAFETY_MARGIN_DAYS)

    alerts: List[LegalDocAlertItem] = []
    has_critical_alerts = False

    # 1. ACID Expiry Check
    if acid_session and acid_session.expiry_date:
        acid_exp = acid_session.expiry_date
        days_rem = (acid_exp - today).days
        days_after_eta = (acid_exp - eta_date).days
        is_exp = days_rem <= 0
        is_breach = acid_exp <= safety_window_date
        
        if is_exp:
            status_str = "EXPIRED"
            msg = f"رقم الـ ACID ({acid_session.acid_number}) منتهي الصلاحية بتاريخ {acid_exp}. لا يمكن شحن البضائع أو الإفراج الجمركي!"
            has_critical_alerts = True
        elif is_breach:
            status_str = "CRITICAL_BREACH"
            msg = f"تحذير حرج: رقم الـ ACID ينتهي في {acid_exp} (أقل من 30 يوماً بعد تاريخ الوصول المتوقع {eta_date}). متبقي {days_after_eta} يوم فقط بعد الـ ETA."
            has_critical_alerts = True
        else:
            status_str = "VALID"
            msg = f"رقم الـ ACID ساري وصالح حتى {acid_exp} (صالح لمدة {days_after_eta} يوم بعد وصول الشحنة)."

        alerts.append(LegalDocAlertItem(
            doc_type="رقم الـ ACID للشحنة (Nafeza ACID)",
            doc_number=acid_session.acid_number,
            expiry_date=acid_exp,
            days_until_expiry=days_rem,
            days_after_eta=days_after_eta,
            is_expired=is_exp,
            is_critical_breach=is_breach,
            alert_message=msg,
            status=status_str,
            **_legal_message(status_str, "ACID", acid_session.acid_number, acid_exp, eta_date, days_rem),
        ))
    else:
        alerts.append(LegalDocAlertItem(
            doc_type="رقم الـ ACID للشحنة (Nafeza ACID)",
            doc_number=imp_file.acid_number or "لم يصدر بعد",
            expiry_date=None,
            days_until_expiry=0,
            days_after_eta=None,
            is_expired=False,
            is_critical_breach=True,
            alert_message="لم يتم استخراج أو تسجيل تاريخ صلاحية الـ ACID للشحنة بعد.",
            status="CRITICAL_BREACH",
            message_code="DOC_LEGAL_ACID_MISSING",
            message_params={"doc_kind": "ACID", "doc_number": imp_file.acid_number, "expiry_date": None,
                            "eta_date": str(eta_date), "days": None},
        ))
        has_critical_alerts = True

    # 2. Importer Legal Documents Checks (Import Card, Commercial Registry, Tax Card)
    if company:
        docs_to_check = [
            ("البطاقة الاستيرادية (Import Card)", company.importer_id or "—", company.importer_id_expiry, "IMPORT_CARD"),
            ("السجل التجاري (Commercial Registry)", company.registration_number or "—", company.registration_expiry, "COMMERCIAL_REGISTRY"),
            ("البطاقة الضريبية / ملف القيمة المضافة (Tax Card)", company.vat_id or "—", company.vat_id_expiry, "TAX_CARD"),
        ]

        for doc_name, doc_num, exp_dt, doc_kind in docs_to_check:
            if exp_dt:
                days_rem = (exp_dt - today).days
                days_after_eta = (exp_dt - eta_date).days
                is_exp = days_rem <= 0
                is_breach = exp_dt <= safety_window_date

                if is_exp:
                    status_str = "EXPIRED"
                    msg = f"وثيقة {doc_name} منتهية بتاريخ {exp_dt}! يجب تجديدها فوراً وإلا ستتوقف إجراءات الإفراج الجمركي."
                    has_critical_alerts = True
                elif is_breach:
                    status_str = "CRITICAL_BREACH"
                    msg = f"تحذير حرج: {doc_name} تنتهي في {exp_dt} (قبل نافذة الـ 30 يوماً من وصول الشحنة في {eta_date})."
                    has_critical_alerts = True
                elif days_rem <= COMPANY_DOC_EXPIRING_SOON_DAYS:
                    status_str = "EXPIRING_SOON"
                    msg = f"{doc_name} قاربت على الانتهاء في {exp_dt} (متبقي {days_rem} يوم)."
                else:
                    status_str = "VALID"
                    msg = f"{doc_name} سارية وصالحة حتى {exp_dt}."

                alerts.append(LegalDocAlertItem(
                    doc_type=doc_name,
                    doc_number=str(doc_num),
                    expiry_date=exp_dt,
                    days_until_expiry=days_rem,
                    days_after_eta=days_after_eta,
                    is_expired=is_exp,
                    is_critical_breach=is_breach,
                    alert_message=msg,
                    status=status_str,
                    **_legal_message(status_str, doc_kind, str(doc_num), exp_dt, eta_date, days_rem),
                ))

    # Overall Compliance Calculation
    overall_status = "CRITICAL_ACTION_REQUIRED" if has_critical_alerts else "COMPLIANT"
    banner_text = None
    if has_critical_alerts:
        critical_msgs = [a.alert_message for a in alerts if a.is_critical_breach or a.is_expired]
        banner_text = "🚨 تحذير حرج لسلامة الشحنة والإفراج الجمركي (ETA + 30 Days Safety Margin):\n" + "\n".join(critical_msgs)

    return LegalDocsExpiryComplianceResponse(
        import_file_id=import_file_id,
        import_file_code=imp_file.import_file_code or f"IMP-{import_file_id}",
        company_name=company.importer_name if company else (imp_file.company_name or ""),
        eta_date=eta_date,
        eta_source=eta_source,
        safety_window_date=safety_window_date,
        has_critical_alerts=has_critical_alerts,
        total_alerts_count=len(alerts),
        alerts=alerts,
        overall_compliance_status=overall_status,
        persistent_banner_text=banner_text,
        # DOC-19 / C6: coded twin of the Arabic banner (the client lists the coded alerts under it).
        banner_message_code="DOC_LEGAL_BANNER" if has_critical_alerts else None,
        banner_message_params={"critical_count": sum(1 for a in alerts if a.is_critical_breach or a.is_expired)} if has_critical_alerts else None,
    )



def get_coo_reviews_service(
    db: Session,
    include_inactive: bool = False,
    import_file_id: int = None,
    status: str = None,
    search: str = None,
    is_draft: bool = None,
    skip: int = 0,
    limit: int | None = None,
    return_total: bool = False,
):
    return repo.get_coo_reviews(
        db,
        include_inactive=include_inactive,
        import_file_id=import_file_id,
        status=status,
        search=search,
        is_draft=is_draft,
        skip=skip,
        limit=limit,
        return_total=return_total,
    )

def delete_coo_review_service(db: Session, review_id: int, user: Optional[str] = None) -> dict:
    review = repo.get_coo_review_by_id(db, review_id)
    if not review:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"جلسة مراجعة شهادة المنشأ رقم {review_id} غير موجودة للحذف.",
        )
    if not review.is_draft and review.status not in _COO_NON_APPROVED_STATUSES:
        raise _conflict(
            f"دراسة شهادة المنشأ ({review.coo_review_code}) معتمدة ومقفلة: لا يمكن حذف دراسة معتمدة."
        )
    ok = repo.delete_coo_review(db, review_id)
    if not ok:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"جلسة مراجعة شهادة المنشأ رقم {review_id} غير موجودة للحذف.",
        )
    from modules.import_documentation.readiness_clearance_service import (
        invalidate_readiness_clearance_for_file,
    )
    invalidate_readiness_clearance_for_file(
        db,
        review.import_file_id,
        reason=f"COO/EUR.1 review {review.coo_review_code} deleted",
        actor=_actor(user),
        commit=False,
    )
    db.commit()
    return {"message": f"تم حذف جلسة مراجعة المنشأ رقم {review_id} بنجاح", "deleted": True}

def get_inspection_reviews_service(
    db: Session,
    include_inactive: bool = False,
    import_file_id: int = None,
    status: str = None,
    search: str = None,
    skip: int = 0,
    limit: int | None = None,
    return_total: bool = False,
):
    return repo.get_inspection_reviews(
        db,
        include_inactive=include_inactive,
        import_file_id=import_file_id,
        status=status,
        search=search,
        skip=skip,
        limit=limit,
        return_total=return_total,
    )

def delete_inspection_review_service(db: Session, review_id: int, user: Optional[str] = None) -> dict:
    review = repo.get_inspection_review_by_id(db, review_id)
    ok = repo.delete_inspection_review(db, review_id)
    if not ok:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"جلسة مراجعة شهادة الفحص رقم {review_id} غير موجودة للحذف.",
        )
    if review is not None:
        from modules.import_documentation.readiness_clearance_service import (
            invalidate_readiness_clearance_for_file,
        )
        invalidate_readiness_clearance_for_file(
            db,
            review.import_file_id,
            reason=f"Inspection certificate review {review.inspection_review_code} deleted",
            actor=_actor(user),
            commit=False,
        )
    db.commit()
    return {"message": f"تم حذف جلسة مراجعة شهادة الفحص رقم {review_id} بنجاح", "deleted": True}



def extract_certificate_file_service(
    document_type: str, filename: str, content: bytes, import_file_id: Optional[int]
) -> DocumentExtractResponse:
    raw_text = extract_text_from_uploaded_file(filename, content)
    return extract_document_service(DocumentExtractRequest(
        document_type=document_type,
        raw_text=raw_text,
        import_file_id=import_file_id,
    ))

