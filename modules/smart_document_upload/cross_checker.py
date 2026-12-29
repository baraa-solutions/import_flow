"""
Cross-Document Reconciliation & Discrepancy Engine
Performs 10-point cross-matching between Commercial Invoice and Bill of Lading / AWB
for Egyptian Customs (Nafeza) pre-clearance verification.
"""

from __future__ import annotations

from datetime import date
import difflib
import re
from typing import Any, Dict, List, Optional, Tuple

from modules.common.doc_sequence import parse_flexible_date
from modules.import_documentation.discrepancy_order import annotate_discrepancy_tier, sort_discrepancies

# English templates of the cross-check issues (SDU-06). The codes are a shared need (XCHK_*, see
# docs/plans/review-shared-needs.md); until they are registered the English letter is rendered from here.
XCHK_TEMPLATES_EN: Dict[str, str] = {
    "XCHK_ACID_MISMATCH": "ACID number mismatch between the commercial invoice and the bill of lading",
    "XCHK_TAX_ID_MISMATCH": "Egyptian importer tax ID mismatch between the invoice and the bill of lading",
    "XCHK_SHIPPER_MISMATCH": "Shipper / exporter name differs (similarity {similarity_pct}%)",
    "XCHK_CONSIGNEE_MISMATCH": "Consignee / importer name differs (similarity {similarity_pct}%)",
    "XCHK_WEIGHT_OVER": "Gross weight variance of {diff_kg} kg ({variance_pct}%) exceeds the allowed tolerance ({tolerance_pct}%)",
    "XCHK_WEIGHT_MINOR": "Minor gross weight difference of {diff_kg} kg ({variance_pct}%) within the accepted tolerance",
    "WEIGHT_DIFF": "Weight difference detected: invoice {inv_weight} kg vs B/L {bl_weight} kg (difference {diff_kg} kg)",
    "XCHK_LINE_WEIGHT_SUM_MISMATCH": "Line items weight sum ({items_sum} kg) differs from document header weight ({header_weight} kg) by {diff_kg} kg",
    "XCHK_PORTS_MISMATCH": "Port of loading or port of discharge does not fully match",
    "XCHK_INCOTERM_PREPAID_CONFLICT": "Shipping terms conflict: invoice term {incoterm} but the bill of lading is Freight Prepaid",
    "XCHK_INCOTERM_COLLECT_CONFLICT": "Shipping terms conflict: invoice term {incoterm} includes freight but the bill of lading is Freight Collect",
    "XCHK_PACKAGES_MISMATCH": "Package count differs between the invoice ({invoice_packages}) and the bill of lading ({bl_packages})",
    "XCHK_EXW_FREIGHT_BLANK": "Incoterm is {incoterm} (buyer pays freight) but B/L freight section is blank and no freight invoice is registered",
    "ACID_TAX_ID_MISMATCH": "First 9 digits of ACID do not match the Egyptian importer's tax registration ID",
    "DATE_AMBIGUOUS": "Document date '{value}' uses an ambiguous format where day and month can be confused",
    "DATE_IN_FUTURE": "Document date '{value}' is in the future relative to reference date {ref_date}",
    "DATE_UNPARSEABLE": "Unable to parse date '{value}' for {field}",
    "DATE_SEQUENCE_INVOICE_AFTER_BL": "Invoice date ({inv_date}) is after bill of lading date ({bl_date})",
    "DATE_SEQUENCE_PL_AFTER_BL": "Packing list date ({pl_date}) is after bill of lading date ({bl_date})",
}


def _is_ambiguous_date_str(val: Any) -> bool:
    """Flag date formats like DD-MM-YYYY or MM-DD-YYYY where day <= 12 and month <= 12 (ambiguous)."""
    if not isinstance(val, str):
        return False
    s = val.strip()
    m = re.match(r"^(\d{1,2})[-/.](\d{1,2})[-/.](\d{2,4})$", s)
    if m:
        p1 = int(m.group(1))
        p2 = int(m.group(2))
        if 1 <= p1 <= 12 and 1 <= p2 <= 12 and p1 != p2:
            return True
    return False


def render_issue_en(code: str, params: Dict[str, Any]) -> str:
    template = XCHK_TEMPLATES_EN.get(code, code)
    try:
        return template.format(**params) if params else template
    except Exception:
        return template


def cross_check_invoice_vs_bl(
    invoice_data: Dict[str, Any],
    bl_data: Dict[str, Any],
    system_data: Optional[Dict[str, Any]] = None,
    packing_list_data: Optional[Dict[str, Any]] = None,
    reference_date: Optional[date] = None,
) -> Dict[str, Any]:
    """
    Performs 10-point cross-comparison between System, Commercial Invoice, Packing List, and Draft B/L.
    Returns audit matrix, critical discrepancies, warnings, and auto-generated correction notices.
    """
    matrix: List[Dict[str, Any]] = []
    critical_errors: List[str] = []
    warnings: List[str] = []
    issues: List[Dict[str, Any]] = []  # language-neutral twin of critical_errors + warnings: {code, params, severity}

    def issue(code: str, severity: str, **params: Any) -> None:
        issues.append({"code": code, "params": params, "severity": severity})

    sys_d = system_data or {}
    pl_d = packing_list_data or {}

    # ─── 1. ACID Number (19 Digits) — Strict 0% ───────────────────────────────
    sys_acid = _clean_acid(sys_d.get("acid_number"))
    inv_acid = _clean_acid(invoice_data.get("acid_number"))
    pl_acid = _clean_acid(pl_d.get("acid_number")) or inv_acid
    bl_acid = _clean_acid(bl_data.get("acid_number"))

    sources_acid = {}
    if sys_acid: sources_acid["System"] = sys_acid
    if inv_acid: sources_acid["Invoice"] = inv_acid
    if pl_acid: sources_acid["Packing List"] = pl_acid
    if bl_acid: sources_acid["B/L"] = bl_acid

    disagreeing_acid = _get_disagreeing_sources(sources_acid)

    if not inv_acid and not bl_acid:
        acid_status = "EXTRACTION_FAILED"
        acid_match = False
        acid_severity = "WARNING"
        acid_details = "⚠️ تعذر استخراج رقم ACID من الفاتورة والبوليصة المرفوعة."
    else:
        acid_match = bool(inv_acid and bl_acid and inv_acid == bl_acid)
        if sys_acid and inv_acid and sys_acid != inv_acid:
            acid_match = False
        if not acid_match:
            critical_errors.append("عدم تطابق رقم القيد الجمركي المسبق (ACID) بين الفاتورة والبوليصة")
            issue("XCHK_ACID_MISMATCH", "critical")
            acid_status = "CRITICAL"
            acid_severity = "BLOCKING"
            acid_details = "❌ عدم تطابق رقم ACID يؤدي لرفض الشحنة وإلزام إعادة التصدير من الجمارك المصرية."
        else:
            acid_status = "PASS"
            acid_severity = "NONE"
            acid_details = "رقم ACID مطابق تماماً بنسبة 100%"

    matrix.append({
        "check_code": "CHK_ACID",
        "title_ar": "رقم القيد الجمركي المسبق (ACID)",
        "title_en": "ACID Number (19 Digits)",
        "system_value": sys_acid or "غير مسجل بالسستم",
        "packing_list_value": pl_acid or "غير موجود بالباكينج",
        "invoice_value": inv_acid or "غير موجود بالفاتورة",
        "bl_value": bl_acid or "غير موجود بالبوليصة",
        "status": acid_status,
        "match_status": "MATCH" if acid_status == "PASS" else ("EXTRACTION_FAILED" if acid_status == "EXTRACTION_FAILED" else "MISMATCH_CRITICAL"),
        "severity": acid_severity,
        "disagreeing_sources": disagreeing_acid or None,
        "details_ar": acid_details,
    })

    # ─── 2. Importer Tax ID (9 Digits) ────────────────────────────────────────
    sys_tax = _clean_numeric(sys_d.get("importer_tax_id") or sys_d.get("vat_id"))
    inv_tax = _clean_numeric(invoice_data.get("importer_tax_id"))
    pl_tax = _clean_numeric(pl_d.get("importer_tax_id")) or inv_tax
    bl_tax = _clean_numeric(bl_data.get("importer_tax_id") or bl_data.get("consignee_tax_id"))

    sources_tax = {}
    if sys_tax: sources_tax["System"] = sys_tax
    if inv_tax: sources_tax["Invoice"] = inv_tax
    if pl_tax: sources_tax["Packing List"] = pl_tax
    if bl_tax: sources_tax["B/L"] = bl_tax

    disagreeing_tax = _get_disagreeing_sources(sources_tax)

    if not inv_tax and not bl_tax:
        tax_status = "EXTRACTION_FAILED"
        tax_severity = "WARNING"
        tax_details = "⚠️ لم يتم العثور على رقم التسجيل الضريبي في المستندات المستخرجة."
    else:
        tax_match = bool(inv_tax and bl_tax and inv_tax == bl_tax)
        if not tax_match and inv_tax and bl_tax:
            critical_errors.append("عدم تطابق البطاقة الضريبية للمستورد المصري")
            issue("XCHK_TAX_ID_MISMATCH", "critical")
        tax_status = "PASS" if tax_match else ("WARNING" if not bl_tax else "CRITICAL")
        tax_severity = "WARNING" if not bl_tax else ("NONE" if tax_match else "BLOCKING")
        tax_details = "رقم التسجيل الضريبي للمستورد مطابق" if tax_match else "ينصح بتضمين البطاقة الضريبية للمستورد في خانة Consignee بالبوليصة لتسريع الربط بنافذة."

    matrix.append({
        "check_code": "CHK_IMPORTER_TAX_ID",
        "title_ar": "البطاقة الضريبية للمستورد (Tax ID)",
        "title_en": "Importer Tax ID (9 Digits)",
        "system_value": sys_tax or "غير متوفر بالسستم",
        "packing_list_value": pl_tax or "غير متوفر بالباكينج",
        "invoice_value": inv_tax or "غير متوفر بالفاتورة",
        "bl_value": bl_tax or "غير مسجل بالبوليصة",
        "status": tax_status,
        "match_status": "MATCH" if tax_status == "PASS" else ("EXTRACTION_FAILED" if tax_status == "EXTRACTION_FAILED" else "MISMATCH_CRITICAL"),
        "severity": tax_severity,
        "disagreeing_sources": disagreeing_tax or None,
        "details_ar": tax_details,
    })

    # ─── Cross-Check: ACID vs Egyptian Importer Tax ID (WP-1.8) ─────────────────
    from modules.common.acid_rules import validate_acid_importer_tax_match

    target_acid = inv_acid or bl_acid or sys_acid
    target_tax = inv_tax or bl_tax or sys_tax

    if target_acid and target_tax:
        acid_tax_finding = validate_acid_importer_tax_match(target_acid, target_tax)
        if acid_tax_finding:
            warnings.append(acid_tax_finding["message_ar"])
            issue(
                acid_tax_finding["code"],
                severity="warning" if acid_tax_finding["severity"] == "WARNING" else "critical",
                **acid_tax_finding.get("params", {}),
            )

    # ─── 3. Exporter / Shipper Name ───────────────────────────────────────────
    sys_shp = sys_d.get("supplier_name") or sys_d.get("shipper") or ""
    inv_shp = invoice_data.get("supplier_name") or invoice_data.get("shipper") or ""
    pl_shp = pl_d.get("supplier_name") or pl_d.get("shipper") or inv_shp
    bl_shp = bl_data.get("shipper") or ""
    shp_match, shp_sim = _fuzzy_match(inv_shp, bl_shp)
    if not shp_match and inv_shp and bl_shp:
        warnings.append(f"اختلاف مسمى المصدر/الشاحن (نسبة التطابق {int(shp_sim * 100)}%)")
        issue("XCHK_SHIPPER_MISMATCH", "warning", similarity_pct=int(shp_sim * 100))

    sources_shp = {}
    if sys_shp: sources_shp["System"] = sys_shp
    if inv_shp: sources_shp["Invoice"] = inv_shp
    if pl_shp: sources_shp["Packing List"] = pl_shp
    if bl_shp: sources_shp["B/L"] = bl_shp
    disagreeing_shp = _get_disagreeing_sources(sources_shp, is_fuzzy=True)

    matrix.append({
        "check_code": "CHK_SHIPPER",
        "title_ar": "اسم وبيانات المصدر / الشاحن (Shipper)",
        "title_en": "Shipper / Exporter Name",
        "system_value": sys_shp or "غير محدد بالسستم",
        "packing_list_value": pl_shp or "غير محدد بالباكينج",
        "invoice_value": inv_shp or "غير محدد بالفاتورة",
        "bl_value": bl_shp or "غير محدد بالبوليصة",
        "status": "PASS" if shp_match else "WARNING",
        "match_status": "MATCH" if shp_match else "MISMATCH_MINOR",
        "severity": "NONE" if shp_match else "WARNING",
        "disagreeing_sources": disagreeing_shp or None,
        "details_ar": f"تطابق المسمى بنسبة {int(shp_sim * 100)}%" if shp_match else "يجب التأكد من أن الشاحن في البوليصة هو نفسه المورد بالفاتورة أو وكيل شحن معتمد باسمه.",
    })

    # ─── 4. Consignee / Importer Name ─────────────────────────────────────────
    sys_cns = sys_d.get("importer_name") or sys_d.get("consignee") or ""
    inv_cns = invoice_data.get("importer_name") or invoice_data.get("consignee") or ""
    pl_cns = pl_d.get("importer_name") or pl_d.get("consignee") or inv_cns
    bl_cns = bl_data.get("consignee") or ""
    cns_match, cns_sim = _fuzzy_match(inv_cns, bl_cns)
    if not cns_match and inv_cns and bl_cns:
        warnings.append(f"اختلاف مسمى المستورد / المرسل إليه (نسبة التطابق {int(cns_sim * 100)}%)")
        issue("XCHK_CONSIGNEE_MISMATCH", "warning", similarity_pct=int(cns_sim * 100))

    sources_cns = {}
    if sys_cns: sources_cns["System"] = sys_cns
    if inv_cns: sources_cns["Invoice"] = inv_cns
    if pl_cns: sources_cns["Packing List"] = pl_cns
    if bl_cns: sources_cns["B/L"] = bl_cns
    disagreeing_cns = _get_disagreeing_sources(sources_cns, is_fuzzy=True)

    matrix.append({
        "check_code": "CHK_CONSIGNEE",
        "title_ar": "اسم وبيانات المستورد / المرسل إليه (Consignee)",
        "title_en": "Consignee / Importer Name",
        "system_value": sys_cns or "غير محدد بالسستم",
        "packing_list_value": pl_cns or "غير محدد بالباكينج",
        "invoice_value": inv_cns or "غير محدد بالفاتورة",
        "bl_value": bl_cns or "غير محدد بالبوليصة",
        "status": "PASS" if cns_match else "WARNING",
        "match_status": "MATCH" if cns_match else "MISMATCH_MINOR",
        "severity": "NONE" if cns_match else "WARNING",
        "disagreeing_sources": disagreeing_cns or None,
        "details_ar": f"تطابق المرسل إليه بنسبة {int(cns_sim * 100)}%" if cns_match else "يجب تطابق اسم الشركة المستوردة أو كتابة 'TO ORDER' حسب شروط الاعتماد/التحصيل المستندي.",
    })

    # ─── 5. Gross Weight Discrepancy (Tolerance Check) ────────────────────────
    sys_gw = _parse_float(sys_d.get("total_gross_weight_kg") or sys_d.get("gross_weight_kg"))
    inv_gw = _parse_float(invoice_data.get("total_gross_weight_kg"))
    pl_gw = _parse_float(pl_d.get("total_gross_weight_kg")) or inv_gw
    bl_gw = _parse_float(bl_data.get("total_gross_weight_kg"))

    weight_status = "PASS"
    weight_diff_kg = 0.0
    weight_var_pct = 0.0
    weight_details = "الوزن القائم مطابق"
    disagreeing_gw: List[str] = []

    if inv_gw is not None and bl_gw is not None:
        raw_diff_kg = bl_gw - inv_gw
        abs_diff_kg = abs(raw_diff_kg)
        raw_var_pct = (abs_diff_kg / inv_gw) * 100.0 if inv_gw > 0 else (100.0 if abs_diff_kg > 1e-9 else 0.0)
        weight_diff_kg = round(raw_diff_kg, 4)
        weight_var_pct = round(raw_var_pct, 4)
        inv_fmt = f"{inv_gw:g}"
        bl_fmt = f"{bl_gw:g}"
        diff_fmt = f"{abs_diff_kg:.4f}".rstrip("0").rstrip(".") or "0"

        if abs_diff_kg > 1e-9:
            weight_status = "WARNING"
            disagreeing_gw = ["Invoice", "B/L"]
            warnings.append(
                f"فرق وزن بين الفاتورة ({inv_fmt} كجم) والبوليصة ({bl_fmt} كجم) بمقدار {diff_fmt} كجم"
            )
            issue("WEIGHT_DIFF", "warning", inv_weight=inv_fmt, bl_weight=bl_fmt, diff_kg=diff_fmt)
            weight_details = f"⚠️ فرق وزن بمقدار {diff_fmt} كجم (الفاتورة {inv_fmt} كجم مقابل البوليصة {bl_fmt} كجم)."
        else:
            weight_details = "الوزن القائم متطابق تماماً بين الفاتورة وبوليصة الشحن."
    elif not inv_gw and bl_gw:
        weight_status = "INFO"
        weight_details = f"الوزن محدد في البوليصة فقط ({bl_gw} كجم)، ولم يذكر إجمالي الوزن في الفاتورة."
    elif not inv_gw and not bl_gw:
        weight_status = "EXTRACTION_FAILED"
        weight_details = "لم يتم استخراج الوزن القائم من المستندات المرفوعة."

    matrix.append({
        "check_code": "CHK_GROSS_WEIGHT",
        "title_ar": "مطابقة الوزن الإجمالي القائم (Gross Weight KG)",
        "title_en": "Total Gross Weight Matching",
        "system_value": f"{sys_gw:,.2f} KG" if sys_gw else "غير مسجل",
        "packing_list_value": f"{pl_gw:,.2f} KG" if pl_gw else "غير مسجل",
        "invoice_value": f"{inv_gw:,.2f} KG" if inv_gw else "غير مسجل",
        "bl_value": f"{bl_gw:,.2f} KG" if bl_gw else "غير مسجل",
        "status": weight_status,
        "match_status": "MATCH" if weight_status == "PASS" else ("MISMATCH_CRITICAL" if weight_status == "CRITICAL" else ("EXTRACTION_FAILED" if weight_status == "EXTRACTION_FAILED" else "MISMATCH_MINOR")),
        "severity": "BLOCKING" if weight_status == "CRITICAL" else ("WARNING" if weight_status == "WARNING" else "NONE"),
        "variance_kg": weight_diff_kg,
        "variance_percentage": weight_var_pct,
        "disagreeing_sources": disagreeing_gw or None,
        "details_ar": weight_details,
    })

    # ─── 5b. Line-Item Weight Sum vs Document Header Total (A5, Zero Tolerance) ──
    def _doc_line_weight_check(doc_label: str, doc_dict: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        items = doc_dict.get("items") or []
        header_w = _parse_float(doc_dict.get("total_gross_weight_kg"))
        item_weights = []
        for it in items:
            if isinstance(it, dict):
                w = _parse_float(it.get("gross_weight_kg"))
                if w is not None:
                    item_weights.append(w)
        if not item_weights or header_w is None:
            return None
        sum_w = sum(item_weights)
        diff_w = abs(sum_w - header_w)
        return {
            "doc_label": doc_label,
            "items_sum": sum_w,
            "header_w": header_w,
            "diff_w": diff_w,
            "mismatch": diff_w > 1e-9,
        }

    inv_lw = _doc_line_weight_check("Invoice", invoice_data)
    pl_lw = _doc_line_weight_check("Packing List", pl_d) if pl_d else None
    lw_checks = [c for c in (inv_lw, pl_lw) if c is not None]
    if lw_checks:
        mismatched_lw = [c for c in lw_checks if c["mismatch"]]
        if mismatched_lw:
            first_m = mismatched_lw[0]
            sum_fmt = f"{first_m['items_sum']:.4f}".rstrip("0").rstrip(".")
            hdr_fmt = f"{first_m['header_w']:.4f}".rstrip("0").rstrip(".")
            diff_fmt = f"{first_m['diff_w']:.4f}".rstrip("0").rstrip(".")
            warnings.append(
                f"مجموع أوزان البنود ({sum_fmt} كجم) يختلف عن إجمالي {first_m['doc_label']} ({hdr_fmt} كجم) بمقدار {diff_fmt} كجم"
            )
            issue(
                "XCHK_LINE_WEIGHT_SUM_MISMATCH",
                "warning",
                items_sum=sum_fmt,
                header_weight=hdr_fmt,
                diff_kg=diff_fmt,
            )
            lw_status = "WARNING"
            lw_sev = "WARNING"
            lw_details = f"⚠️ مجموع أوزان البنود ({sum_fmt} كجم) يختلف عن الإجمالي المصرّح ({hdr_fmt} كجم) بفارق {diff_fmt} كجم."
        else:
            lw_status = "PASS"
            lw_sev = "NONE"
            lw_details = "مجموع أوزان البنود يطابق الإجمالي القائم للمستند تماماً."
        matrix.append({
            "check_code": "CHK_LINE_WEIGHT_SUM",
            "title_ar": "تطابق مجموع أوزان البنود مع الإجمالي",
            "title_en": "Line-Item Weight Sum vs Header Total",
            "system_value": "N/A",
            "packing_list_value": f"{pl_lw['items_sum']:.2f} KG" if pl_lw else "غير محدد",
            "invoice_value": f"{inv_lw['items_sum']:.2f} KG" if inv_lw else "غير محدد",
            "bl_value": "N/A",
            "status": lw_status,
            "match_status": "MATCH" if lw_status == "PASS" else "MISMATCH_MINOR",
            "severity": lw_sev,
            "disagreeing_sources": [c["doc_label"] for c in mismatched_lw] or None,
            "details_ar": lw_details,
        })

    # ─── 6. Port of Loading & Port of Discharge ───────────────────────────────
    sys_pol = sys_d.get("loading_port") or sys_d.get("port_of_loading") or ""
    sys_pod = sys_d.get("discharge_port") or sys_d.get("port_of_discharge") or ""
    inv_pol = invoice_data.get("loading_port") or ""
    bl_pol = bl_data.get("loading_port") or ""
    pol_match = _ports_match(inv_pol, bl_pol)

    inv_pod = invoice_data.get("discharge_port") or ""
    bl_pod = bl_data.get("discharge_port") or ""
    pod_match = _ports_match(inv_pod, bl_pod)

    ports_ok = pol_match and pod_match
    if not ports_ok and (inv_pol or inv_pod):
        warnings.append("عدم تطابق تام في مسمى ميناء الشحن أو التفريغ")
        issue("XCHK_PORTS_MISMATCH", "warning")

    matrix.append({
        "check_code": "CHK_PORTS",
        "title_ar": "موانئ الشحن والتفريغ (POL & POD)",
        "title_en": "Ports of Loading & Discharge",
        "system_value": f"POL: {sys_pol or '-'} | POD: {sys_pod or '-'}",
        "packing_list_value": f"POL: {inv_pol or '-'} | POD: {inv_pod or '-'}",
        "invoice_value": f"POL: {inv_pol or '-'} | POD: {inv_pod or '-'}",
        "bl_value": f"POL: {bl_pol or '-'} | POD: {bl_pod or '-'}",
        "status": "PASS" if ports_ok else "WARNING",
        "match_status": "MATCH" if ports_ok else "MISMATCH_MINOR",
        "severity": "NONE" if ports_ok else "WARNING",
        "disagreeing_sources": ["Invoice", "B/L"] if not ports_ok else None,
        "details_ar": "الموانئ متطابقة" if ports_ok else "يجب التأكد من أن ميناء الوصول بالبوليصة يطابق الميناء المذكور في نافذة ونموذج 4.",
    })

    # ─── 7. Incoterms vs Freight Terms (FOB vs Prepaid) ───────────────────────
    sys_inco = str(sys_d.get("incoterms") or sys_d.get("incoterm_code") or "").upper()
    inv_inco = str(invoice_data.get("incoterms") or "").upper()
    pl_inco = str(pl_d.get("incoterms") or inv_inco or "").upper()
    freight_term = str(bl_data.get("freight_payment_term") or "").upper()

    from modules.common.incoterm_freight_rules import IMPORTER_PAYS_FREIGHT

    incoterm = inv_inco or sys_inco
    incoterm_conflict = False
    blank_finding = None
    incoterm_details = "شرط التجارة متوافق مع طريقة سداد النولون"

    if incoterm in IMPORTER_PAYS_FREIGHT:
        if "PREPAID" in freight_term:
            incoterm_conflict = True
            critical_errors.append(f"تعارض شروط الشحن: الفاتورة شرطها {incoterm} بينما البوليصة مدفوعة مسبقاً (Freight Prepaid)!")
            issue("XCHK_INCOTERM_PREPAID_CONFLICT", "critical", incoterm=incoterm)
            incoterm_details = f"❌ تعارض حرج: شرط الفاتورة {incoterm} يلزم أن يكون النولون Freight Collect (سداد في ميناء الوصول) لتفادي احتساب نولون مزدوج."
        else:
            from modules.smart_document_upload.exw_freight_rules import check_blank_freight
            has_frt_inv = bool(sys_d.get("has_freight_invoice", False))
            blank_finding = check_blank_freight(incoterm, freight_term, has_freight_invoice=has_frt_inv)
            if blank_finding:
                warnings.append(blank_finding["message_ar"])
                issue(blank_finding["code"], blank_finding["severity"], **blank_finding["params"])
                incoterm_details = f"⚠️ تنبيه: شرط التعاقد {incoterm} يستوجب سداد المشتري للنولون ولكن خانة النولون بالبوليصة فارغة ولم تسجل فاتورة شحن."
            else:
                incoterm_details = f"شرط التعاقد {incoterm} متوافق مع سداد النولون في الوصول ({freight_term})."
    elif incoterm in ["CIF", "CFR", "CPT", "CIP", "DDP", "DAP"]:
        if "COLLECT" in freight_term:
            incoterm_conflict = True
            critical_errors.append(f"تعارض شروط الشحن: الفاتورة شرطها {incoterm} شاملة النولون بينما البوليصة مستحقة التحصيل (Freight Collect)!")
            issue("XCHK_INCOTERM_COLLECT_CONFLICT", "critical", incoterm=incoterm)
            incoterm_details = f"❌ تعارض حرج: شرط الفاتورة {incoterm} يتضمن النولون، ولا يجوز أن تكون البوليصة Freight Collect."
        else:
            incoterm_details = f"شرط التعاقد {incoterm} متوافق مع سداد النولون مسبقاً ({freight_term})."

    matrix.append({
        "check_code": "CHK_INCOTERMS_FREIGHT",
        "title_ar": "توافق شرط التجارة والنولون (Incoterms vs Freight Payment)",
        "title_en": "Incoterms & Freight Terms Consistency",
        "system_value": f"Incoterm: {sys_inco or 'غير محدد'}",
        "packing_list_value": f"Incoterm: {pl_inco or 'غير محدد'}",
        "invoice_value": f"Incoterm: {inv_inco or 'غير محدد'}",
        "bl_value": f"Freight: {freight_term or 'غير محدد'}",
        "status": "CRITICAL" if incoterm_conflict else ("WARNING" if blank_finding else "PASS"),
        "match_status": "MISMATCH_CRITICAL" if incoterm_conflict else ("MISMATCH_MINOR" if blank_finding else "MATCH"),
        "severity": "BLOCKING" if incoterm_conflict else ("WARNING" if blank_finding else "NONE"),
        "disagreeing_sources": ["Invoice", "B/L"] if (incoterm_conflict or blank_finding) else None,
        "details_ar": incoterm_details,
    })

    # ─── 8. Packaging & Package Count ─────────────────────────────────────────
    sys_pkgs = sys_d.get("total_packages_count") or sys_d.get("total_packages")
    inv_pkgs = invoice_data.get("total_packages_count") or invoice_data.get("total_packages")
    pl_pkgs = pl_d.get("total_packages_count") or pl_d.get("total_packages") or inv_pkgs
    bl_pkgs = bl_data.get("total_packages_count") or bl_data.get("total_packages")
    pkgs_match = True
    if inv_pkgs and bl_pkgs and inv_pkgs != bl_pkgs:
        pkgs_match = False
        warnings.append(f"اختلاف عدد الطرود بين الفاتورة ({inv_pkgs}) والبوليصة ({bl_pkgs})")
        issue("XCHK_PACKAGES_MISMATCH", "warning", invoice_packages=str(inv_pkgs), bl_packages=str(bl_pkgs))

    matrix.append({
        "check_code": "CHK_PACKAGES",
        "title_ar": "عدد ونوع الطرود (Package Count & Type)",
        "title_en": "Total Packages & Unit Type",
        "system_value": str(sys_pkgs or "غير محدد"),
        "packing_list_value": str(pl_pkgs or "غير محدد"),
        "invoice_value": str(inv_pkgs or "غير محدد"),
        "bl_value": f"{bl_pkgs or 'غير محدد'} ({bl_data.get('package_type') or 'Pkgs'})",
        "status": "PASS" if pkgs_match else "WARNING",
        "match_status": "MATCH" if pkgs_match else "MISMATCH_MINOR",
        "severity": "NONE" if pkgs_match else "WARNING",
        "disagreeing_sources": ["Invoice", "B/L"] if not pkgs_match else None,
        "details_ar": "عدد الطرود متطابق" if pkgs_match else "يجب مراجعة بيان العبوة (Packing List) لتوحيد عدد الطرود في الفاتورة والبوليصة.",
    })

    # ─── 9. Currency Consistency ──────────────────────────────────────────────
    sys_curr = str(sys_d.get("currency") or "USD").upper()
    inv_curr = str(invoice_data.get("currency") or "USD").upper()
    pl_curr = str(pl_d.get("currency") or inv_curr).upper()
    matrix.append({
        "check_code": "CHK_CURRENCY",
        "title_ar": "عملة المعاملة والتقييم (Currency)",
        "title_en": "Transaction Currency",
        "system_value": sys_curr,
        "packing_list_value": pl_curr,
        "invoice_value": inv_curr,
        "bl_value": "حسب البوليصة / النولون",
        "status": "PASS",
        "match_status": "MATCH",
        "severity": "NONE",
        "disagreeing_sources": None,
        "details_ar": f"عملة الفاتورة المعتمدة هي {inv_curr}.",
    })

    # ─── 10. Date Plausibility & Sequence (A7) ────────────────────────────────
    sys_date = sys_d.get("po_date") or sys_d.get("created_at") or "-"
    inv_date = invoice_data.get("invoice_date")
    pl_date = pl_d.get("packing_date") or inv_date
    bl_date = bl_data.get("issue_date") or bl_data.get("etd") or bl_data.get("bl_date")
    bl_status = str(bl_data.get("bl_status") or "FINAL").strip().upper()
    ref_date = reference_date or date.today()

    parsed_inv_date = parse_flexible_date(inv_date) if inv_date else None
    parsed_pl_date = parse_flexible_date(pl_date) if pl_date else None
    parsed_bl_date = parse_flexible_date(bl_date) if bl_date else None

    date_warnings: List[str] = []
    date_issues: List[Dict[str, Any]] = []

    # Check unparseable dates
    if inv_date and not parsed_inv_date:
        msg = f"تعذر قراءة تاريخ الفاتورة: {inv_date}"
        date_warnings.append(msg)
        issue("DATE_UNPARSEABLE", "warning", field="invoice_date", value=str(inv_date))
        date_issues.append({"code": "DATE_UNPARSEABLE", "severity": "warning"})

    if bl_date and not parsed_bl_date:
        msg = f"تعذر قراءة تاريخ بوليصة الشحن: {bl_date}"
        date_warnings.append(msg)
        issue("DATE_UNPARSEABLE", "warning", field="bl_date", value=str(bl_date))
        date_issues.append({"code": "DATE_UNPARSEABLE", "severity": "warning"})

    if pl_date and pl_date != inv_date and not parsed_pl_date:
        msg = f"تعذر قراءة تاريخ بيان العبوة: {pl_date}"
        date_warnings.append(msg)
        issue("DATE_UNPARSEABLE", "warning", field="packing_date", value=str(pl_date))
        date_issues.append({"code": "DATE_UNPARSEABLE", "severity": "warning"})

    # Check ambiguous formats (DD-MM-YYYY vs MM-DD-YYYY where day <= 12)
    for d_val, d_name, d_field in [
        (inv_date, "الفاتورة", "invoice_date"),
        (bl_date, "بوليصة الشحن", "bl_date"),
        (pl_date if pl_date != inv_date else None, "بيان العبوة", "packing_date"),
    ]:
        if d_val and _is_ambiguous_date_str(d_val):
            msg = f"تاريخ {d_name} ({d_val}) يحمل صيغة غامضة تقبل قراءتين لليوم والشهر (يجب استخدام YYYY-MM-DD)"
            date_warnings.append(msg)
            issue("DATE_AMBIGUOUS", "warning", field=d_field, value=str(d_val))
            date_issues.append({"code": "DATE_AMBIGUOUS", "severity": "warning"})

    # Check future dates relative to reference_date
    for p_date, d_val, d_name, d_field in [
        (parsed_inv_date, inv_date, "الفاتورة", "invoice_date"),
        (parsed_bl_date, bl_date, "بوليصة الشحن", "bl_date"),
        (parsed_pl_date if pl_date != inv_date else None, pl_date, "بيان العبوة", "packing_date"),
    ]:
        if p_date and p_date > ref_date:
            if d_field == "bl_date" and bl_status == "DRAFT":
                # Draft B/L future sailing/issue date is expected / informational
                issue("DATE_IN_FUTURE", "info", field=d_field, value=str(d_val), ref_date=str(ref_date))
                date_issues.append({"code": "DATE_IN_FUTURE", "severity": "info"})
            else:
                msg = f"تاريخ {d_name} ({d_val}) يقع في المستقبل بالنسبة لتاريخ المراجعة المعتمد ({ref_date})"
                date_warnings.append(msg)
                issue("DATE_IN_FUTURE", "warning", field=d_field, value=str(d_val), ref_date=str(ref_date))
                date_issues.append({"code": "DATE_IN_FUTURE", "severity": "warning"})

    # Check chronological sequence: invoice <= BL, packing <= BL
    disagreeing_dates: List[str] = []
    if parsed_inv_date and parsed_bl_date and parsed_inv_date > parsed_bl_date:
        msg = f"تاريخ الفاتورة ({inv_date}) لاحق لتاريخ بوليصة الشحن ({bl_date}) وهو تسلسل زمني غير منطقي"
        date_warnings.append(msg)
        issue("DATE_SEQUENCE_INVOICE_AFTER_BL", "warning", inv_date=str(inv_date), bl_date=str(bl_date))
        date_issues.append({"code": "DATE_SEQUENCE_INVOICE_AFTER_BL", "severity": "warning"})
        disagreeing_dates.extend(["Invoice", "B/L"])

    if parsed_pl_date and parsed_bl_date and parsed_pl_date > parsed_bl_date:
        msg = f"تاريخ بيان العبوة ({pl_date}) لاحق لتاريخ بوليصة الشحن ({bl_date})"
        date_warnings.append(msg)
        issue("DATE_SEQUENCE_PL_AFTER_BL", "warning", pl_date=str(pl_date), bl_date=str(bl_date))
        date_issues.append({"code": "DATE_SEQUENCE_PL_AFTER_BL", "severity": "warning"})
        disagreeing_dates.extend(["Packing List", "B/L"])

    warnings.extend(date_warnings)

    has_date_warning = any(i["severity"] == "warning" for i in date_issues)
    has_date_info = any(i["severity"] == "info" for i in date_issues)

    if has_date_warning:
        chk_dates_status = "WARNING"
        chk_dates_match = "MISMATCH_MINOR"
        chk_dates_severity = "WARNING"
        chk_dates_details = "توجد ملاحظات على تواريخ المستندات أو تسلسلها الزمني."
    elif has_date_info:
        chk_dates_status = "PASS"
        chk_dates_match = "MATCH"
        chk_dates_severity = "INFO"
        chk_dates_details = "تاريخ البوليصة مستقبلي لبوليصة مبدئية مسودة (مسار طبيعي لمراجعة المسودة)."
    else:
        chk_dates_status = "PASS"
        chk_dates_match = "MATCH"
        chk_dates_severity = "NONE"
        chk_dates_details = "التسلسل الزمني منطقي لإجراءات التصدير والشحن."

    matrix.append({
        "check_code": "CHK_DATES",
        "title_ar": "التسلسل الزمني للإصدار والإبحار (Dates Sequence)",
        "title_en": "Chronological Issue Dates Sequence",
        "system_value": f"تاريخ السستم: {sys_date}",
        "packing_list_value": f"تاريخ الباكينج: {pl_date or '-'}",
        "invoice_value": f"تاريخ الفاتورة: {inv_date or '-'}",
        "bl_value": f"تاريخ البوليصة: {bl_date or '-'}",
        "status": chk_dates_status,
        "match_status": chk_dates_match,
        "severity": chk_dates_severity,
        "disagreeing_sources": list(dict.fromkeys(disagreeing_dates)) if disagreeing_dates else None,
        "details_ar": chk_dates_details,
    })

    # ─── 11. Headers & Basic Compliance Reconciliation ───────────────────────
    # 11.a  Exporter Name (اسم المصدر)
    sys_exp_name = sys_d.get("supplier_name") or sys_d.get("shipper") or ""
    inv_exp_name = invoice_data.get("supplier_name") or invoice_data.get("shipper") or ""
    pl_exp_name  = pl_d.get("supplier_name") or pl_d.get("shipper") or inv_exp_name
    bl_exp_name  = bl_data.get("shipper") or ""
    exp_name_match, exp_name_sim = _fuzzy_match(inv_exp_name, bl_exp_name)
    matrix.append({
        "check_code": "CHK_HDR_EXPORTER_NAME",
        "title_ar": "اسم المصدر (Exporter / Shipper Name)",
        "title_en": "Exporter / Supplier Name",
        "system_value": sys_exp_name or "—",
        "packing_list_value": pl_exp_name or "—",
        "invoice_value": inv_exp_name or "—",
        "bl_value": bl_exp_name or "—",
        "status": "PASS" if (not inv_exp_name or not bl_exp_name or exp_name_match) else "WARNING",
        "match_status": "MATCH" if (not inv_exp_name or not bl_exp_name or exp_name_match) else "MISMATCH_MINOR",
        "severity": "NONE" if (not inv_exp_name or not bl_exp_name or exp_name_match) else "WARNING",
        "disagreeing_sources": None if (not inv_exp_name or not bl_exp_name or exp_name_match) else ["Invoice", "B/L"],
        "details_ar": f"اسم المصدر متطابق بنسبة {int(exp_name_sim * 100)}%" if exp_name_match else "يجب التحقق من توافق اسم المصدر في الفاتورة والبوليصة.",
    })

    # 11.b  Importer Name (اسم المستورد)
    sys_imp_name = sys_d.get("importer_name") or sys_d.get("consignee") or ""
    inv_imp_name = invoice_data.get("importer_name") or invoice_data.get("consignee") or ""
    pl_imp_name  = pl_d.get("importer_name") or pl_d.get("consignee") or inv_imp_name
    bl_imp_name  = bl_data.get("consignee") or ""
    imp_name_match, imp_name_sim = _fuzzy_match(inv_imp_name, bl_imp_name)
    matrix.append({
        "check_code": "CHK_HDR_IMPORTER_NAME",
        "title_ar": "اسم المستورد (Importer / Consignee Name)",
        "title_en": "Importer / Consignee Name",
        "system_value": sys_imp_name or "—",
        "packing_list_value": pl_imp_name or "—",
        "invoice_value": inv_imp_name or "—",
        "bl_value": bl_imp_name or "—",
        "status": "PASS" if (not inv_imp_name or not bl_imp_name or imp_name_match) else "WARNING",
        "match_status": "MATCH" if (not inv_imp_name or not bl_imp_name or imp_name_match) else "MISMATCH_MINOR",
        "severity": "NONE" if (not inv_imp_name or not bl_imp_name or imp_name_match) else "WARNING",
        "disagreeing_sources": None if (not inv_imp_name or not bl_imp_name or imp_name_match) else ["Invoice", "B/L"],
        "details_ar": f"اسم المستورد متطابق بنسبة {int(imp_name_sim * 100)}%" if imp_name_match else "يجب التحقق من توافق اسم المستورد/المرسل إليه في المستندات.",
    })

    # 11.c  Invoice Number (رقم الفاتورة)
    sys_inv_no = sys_d.get("invoice_number") or sys_d.get("final_invoice_number") or sys_d.get("po_number") or ""
    inv_inv_no = invoice_data.get("invoice_number") or ""
    pl_inv_no  = pl_d.get("invoice_number") or inv_inv_no
    bl_inv_no  = bl_data.get("invoice_number") or ""
    inv_no_match = bool(inv_inv_no and bl_inv_no and inv_inv_no == bl_inv_no) if (inv_inv_no and bl_inv_no) else True
    matrix.append({
        "check_code": "CHK_HDR_INVOICE_NO",
        "title_ar": "رقم الفاتورة التجارية (Commercial Invoice No.)",
        "title_en": "Commercial Invoice Number",
        "system_value": sys_inv_no or "—",
        "packing_list_value": pl_inv_no or "—",
        "invoice_value": inv_inv_no or "—",
        "bl_value": bl_inv_no or "—",
        "status": "PASS" if inv_no_match else "WARNING",
        "match_status": "MATCH" if inv_no_match else "MISMATCH_MINOR",
        "severity": "NONE" if inv_no_match else "WARNING",
        "disagreeing_sources": None if inv_no_match else ["Invoice", "B/L"],
        "details_ar": "رقم الفاتورة موجود ومتطابق." if inv_no_match else "يجب التحقق من رقم الفاتورة المذكور في البوليصة يطابق الفاتورة التجارية.",
    })

    # 11.d  Invoice Date (تاريخ الفاتورة)
    inv_inv_date = invoice_data.get("invoice_date") or ""
    pl_inv_date  = pl_d.get("packing_date") or inv_inv_date
    bl_inv_date  = bl_data.get("issue_date") or bl_data.get("etd") or ""
    sys_inv_date = sys_d.get("po_date") or sys_d.get("created_at") or ""
    matrix.append({
        "check_code": "CHK_HDR_INVOICE_DATE",
        "title_ar": "تاريخ الفاتورة (Invoice Date)",
        "title_en": "Invoice Date",
        "system_value": sys_inv_date or "—",
        "packing_list_value": pl_inv_date or "—",
        "invoice_value": inv_inv_date or "—",
        "bl_value": bl_inv_date or "—",
        "status": "PASS" if inv_inv_date else "EXTRACTION_FAILED",
        "match_status": "MATCH" if inv_inv_date else "EXTRACTION_FAILED",
        "severity": "NONE" if inv_inv_date else "WARNING",
        "disagreeing_sources": None,
        "details_ar": f"تاريخ الفاتورة: {inv_inv_date}." if inv_inv_date else "⚠️ لم يتم استخراج تاريخ الفاتورة من المستندات.",
    })

    # 11.e  Exporter Registration Number (Registration #)
    sys_exp_reg = sys_d.get("exporter_registration_no") or sys_d.get("shipper_reg_id") or ""
    inv_exp_reg = invoice_data.get("exporter_registration_no") or invoice_data.get("shipper_reg_id") or ""
    pl_exp_reg  = pl_d.get("exporter_registration_no") or inv_exp_reg
    bl_exp_reg  = bl_data.get("shipper_reg_id") or bl_data.get("exporter_registration_no") or ""
    exp_reg_match = bool((not inv_exp_reg or not bl_exp_reg) or (inv_exp_reg == bl_exp_reg))
    matrix.append({
        "check_code": "CHK_HDR_EXP_REG",
        "title_ar": "رقم تسجيل المصدر الأجنبي (Exporter Registration #)",
        "title_en": "Exporter Registration Number",
        "system_value": sys_exp_reg or "—",
        "packing_list_value": pl_exp_reg or "—",
        "invoice_value": inv_exp_reg or "—",
        "bl_value": bl_exp_reg or "—",
        "status": "PASS" if exp_reg_match else "WARNING",
        "match_status": "MATCH" if exp_reg_match else "MISMATCH_MINOR",
        "severity": "NONE" if exp_reg_match else "WARNING",
        "disagreeing_sources": None if exp_reg_match else ["Invoice", "B/L"],
        "details_ar": "رقم تسجيل المصدر متطابق أو غير مدرج للمقارنة." if exp_reg_match else "رقم تسجيل المصدر مختلف بين الفاتورة والبوليصة.",
    })

    # 11.f  Egypt Tax Code / Importer Tax ID (Egypt Tax Code)
    # Already covered in Check #2 (CHK_IMPORTER_TAX_ID) — add a header-section alias row for visibility
    sys_eg_tax = sys_d.get("importer_tax_id") or sys_d.get("vat_id") or ""
    inv_eg_tax = invoice_data.get("importer_tax_id") or ""
    pl_eg_tax  = pl_d.get("importer_tax_id") or inv_eg_tax
    bl_eg_tax  = bl_data.get("importer_tax_id") or bl_data.get("consignee_tax_id") or ""
    eg_tax_match = bool((not inv_eg_tax or not bl_eg_tax) or (inv_eg_tax == bl_eg_tax))
    matrix.append({
        "check_code": "CHK_HDR_EGYPT_TAX_CODE",
        "title_ar": "الرقم الضريبي المصري للمستورد (Egypt Tax Code)",
        "title_en": "Egypt Tax Code (Importer Tax ID)",
        "system_value": sys_eg_tax or "—",
        "packing_list_value": pl_eg_tax or "—",
        "invoice_value": inv_eg_tax or "—",
        "bl_value": bl_eg_tax or "—",
        "status": "PASS" if eg_tax_match else "CRITICAL",
        "match_status": "MATCH" if eg_tax_match else "MISMATCH_CRITICAL",
        "severity": "NONE" if eg_tax_match else "BLOCKING",
        "disagreeing_sources": None if eg_tax_match else ["Invoice", "B/L"],
        "details_ar": "الرقم الضريبي المصري للمستورد متطابق بين المستندات." if eg_tax_match else "❌ تعارض الرقم الضريبي المصري يتسبب في تأخير التخليص الجمركي.",
    })

    # 11.g  ACID Number (ACID #)
    sys_hdr_acid = _clean_acid(sys_d.get("acid_number"))
    inv_hdr_acid = _clean_acid(invoice_data.get("acid_number"))
    pl_hdr_acid  = _clean_acid(pl_d.get("acid_number")) or inv_hdr_acid
    bl_hdr_acid  = _clean_acid(bl_data.get("acid_number"))
    hdr_acid_match = bool((not inv_hdr_acid or not bl_hdr_acid) or (inv_hdr_acid == bl_hdr_acid))
    matrix.append({
        "check_code": "CHK_HDR_ACID",
        "title_ar": "رقم القيد الجمركي المسبق ACID (ACID #)",
        "title_en": "ACID Number (Pre-Customs Registration)",
        "system_value": sys_hdr_acid or "—",
        "packing_list_value": pl_hdr_acid or "—",
        "invoice_value": inv_hdr_acid or "—",
        "bl_value": bl_hdr_acid or "—",
        "status": "PASS" if hdr_acid_match else "CRITICAL",
        "match_status": "MATCH" if hdr_acid_match else "MISMATCH_CRITICAL",
        "severity": "NONE" if hdr_acid_match else "BLOCKING",
        "disagreeing_sources": None if hdr_acid_match else ["Invoice", "B/L"],
        "details_ar": "رقم ACID مطابق تماماً في جميع المستندات." if hdr_acid_match else "❌ رقم ACID غير متطابق — ضروري لربط شحنتك بنظام نافذة الجمارك.",
    })

    # 11.h  Purchase Order Number & Date (Purchase Order # / Date)
    sys_po_no   = sys_d.get("po_number") or ""
    inv_po_no   = invoice_data.get("purchase_order") or invoice_data.get("po_number") or ""
    pl_po_no    = pl_d.get("purchase_order") or pl_d.get("po_number") or inv_po_no
    bl_po_no    = bl_data.get("purchase_order") or ""
    sys_po_date = sys_d.get("po_date") or ""
    inv_po_date = invoice_data.get("purchase_order_date") or invoice_data.get("po_date") or ""
    po_no_match = bool((not inv_po_no or not sys_po_no) or (inv_po_no == sys_po_no))
    matrix.append({
        "check_code": "CHK_HDR_PO",
        "title_ar": "رقم وتاريخ أمر الشراء (Purchase Order # & Date)",
        "title_en": "Purchase Order Number & Date",
        "system_value": f"PO: {sys_po_no or '—'} | Date: {sys_po_date or '—'}",
        "packing_list_value": pl_po_no or "—",
        "invoice_value": f"PO: {inv_po_no or '—'} | Date: {inv_po_date or '—'}",
        "bl_value": bl_po_no or "—",
        "status": "PASS" if po_no_match else "WARNING",
        "match_status": "MATCH" if po_no_match else "MISMATCH_MINOR",
        "severity": "NONE" if po_no_match else "WARNING",
        "disagreeing_sources": None if po_no_match else ["System", "Invoice"],
        "details_ar": "رقم أمر الشراء متطابق مع بيانات السستم." if po_no_match else "رقم أمر الشراء في الفاتورة يختلف عن السستم — يجب المراجعة.",
    })

    # 11.i  Origin Port & Destination Port (Origin / Destination Port)
    sys_orig_port = sys_d.get("loading_port") or sys_d.get("port_of_loading") or ""
    sys_dest_port = sys_d.get("discharge_port") or sys_d.get("port_of_discharge") or ""
    inv_orig_port = invoice_data.get("loading_port") or invoice_data.get("origin_port") or ""
    inv_dest_port = invoice_data.get("discharge_port") or invoice_data.get("destination_port") or ""
    pl_orig_port  = pl_d.get("loading_port") or inv_orig_port
    pl_dest_port  = pl_d.get("discharge_port") or inv_dest_port
    bl_orig_port  = bl_data.get("loading_port") or bl_data.get("pol") or ""
    bl_dest_port  = bl_data.get("discharge_port") or bl_data.get("pod") or ""
    orig_match = _ports_match(inv_orig_port, bl_orig_port)
    dest_match = _ports_match(inv_dest_port, bl_dest_port)
    ports_hdr_ok = orig_match and dest_match
    matrix.append({
        "check_code": "CHK_HDR_PORTS",
        "title_ar": "ميناء الشحن والوجهة (Origin Port & Destination Port)",
        "title_en": "Origin Port & Destination Port",
        "system_value": f"POL: {sys_orig_port or '—'} | POD: {sys_dest_port or '—'}",
        "packing_list_value": f"POL: {pl_orig_port or '—'} | POD: {pl_dest_port or '—'}",
        "invoice_value": f"POL: {inv_orig_port or '—'} | POD: {inv_dest_port or '—'}",
        "bl_value": f"POL: {bl_orig_port or '—'} | POD: {bl_dest_port or '—'}",
        "status": "PASS" if ports_hdr_ok else "WARNING",
        "match_status": "MATCH" if ports_hdr_ok else "MISMATCH_MINOR",
        "severity": "NONE" if ports_hdr_ok else "WARNING",
        "disagreeing_sources": None if ports_hdr_ok else ["Invoice", "B/L"],
        "details_ar": "موانئ الشحن والوجهة متطابقة بين الفاتورة والبوليصة." if ports_hdr_ok else "يجب مراجعة موانئ الشحن والتفريغ للتطابق مع نموذج 4 ونافذة.",
    })

    # 11.j  Currency (Currency)
    sys_hdr_curr = str(sys_d.get("currency") or "").upper()
    inv_hdr_curr = str(invoice_data.get("currency") or "").upper()
    pl_hdr_curr  = str(pl_d.get("currency") or inv_hdr_curr).upper()
    bl_hdr_curr  = ""
    hdr_curr_match = bool((not inv_hdr_curr or not sys_hdr_curr) or (inv_hdr_curr == sys_hdr_curr))
    matrix.append({
        "check_code": "CHK_HDR_CURRENCY",
        "title_ar": "عملة الفاتورة والمعاملة (Currency)",
        "title_en": "Transaction Currency",
        "system_value": sys_hdr_curr or "—",
        "packing_list_value": pl_hdr_curr or "—",
        "invoice_value": inv_hdr_curr or "—",
        "bl_value": bl_hdr_curr or "حسب البوليصة",
        "status": "PASS" if hdr_curr_match else "WARNING",
        "match_status": "MATCH" if hdr_curr_match else "MISMATCH_MINOR",
        "severity": "NONE" if hdr_curr_match else "WARNING",
        "disagreeing_sources": None if hdr_curr_match else ["System", "Invoice"],
        "details_ar": f"عملة الفاتورة {inv_hdr_curr} متطابقة مع السستم." if hdr_curr_match else f"⚠️ اختلاف في عملة الفاتورة: الفاتورة ({inv_hdr_curr}) vs السستم ({sys_hdr_curr}).",
    })

    # 11.k  Inco Term (Inco Term)
    sys_hdr_inco = str(sys_d.get("incoterms") or sys_d.get("incoterm_code") or "").upper()
    inv_hdr_inco = str(invoice_data.get("incoterms") or invoice_data.get("incoterm") or "").upper()
    pl_hdr_inco  = str(pl_d.get("incoterms") or pl_d.get("incoterm") or inv_hdr_inco).upper()
    bl_hdr_freight = str(bl_data.get("freight_payment_term") or bl_data.get("freight_terms") or "").upper()
    hdr_inco_match = bool((not inv_hdr_inco or not sys_hdr_inco) or (inv_hdr_inco == sys_hdr_inco))
    matrix.append({
        "check_code": "CHK_HDR_INCOTERM",
        "title_ar": "شرط التسليم التجاري (Inco Term)",
        "title_en": "Inco Term (Trade Terms)",
        "system_value": sys_hdr_inco or "—",
        "packing_list_value": pl_hdr_inco or "—",
        "invoice_value": inv_hdr_inco or "—",
        "bl_value": bl_hdr_freight or "—",
        "status": "PASS" if hdr_inco_match else "WARNING",
        "match_status": "MATCH" if hdr_inco_match else "MISMATCH_MINOR",
        "severity": "NONE" if hdr_inco_match else "WARNING",
        "disagreeing_sources": None if hdr_inco_match else ["System", "Invoice"],
        "details_ar": f"شرط التسليم {inv_hdr_inco} متوافق." if hdr_inco_match else f"⚠️ اختلاف شرط التسليم: الفاتورة ({inv_hdr_inco}) vs السستم ({sys_hdr_inco}).",
    })

    # ─── Overall Verdict & Score ──────────────────────────────────────────────
    total_checks = len(matrix)
    passed_checks = sum(1 for m in matrix if m["status"] == "PASS")
    compliance_score = round((passed_checks / total_checks) * 100, 1)

    if critical_errors:
        verdict = "CRITICAL_MISMATCH"
        verdict_ar = "توجد تناقضات حرجة مانعة للإفراج الجمركي (يجب تعديل المستندات)"
    elif warnings:
        verdict = "WARNINGS_DETECTED"
        verdict_ar = "مستندات مقبولة مع وجود ملاحظات تحذيرية ينصح بمراجعتها"
    else:
        verdict = "COMPLIANT"
        verdict_ar = "المستندات متطابقة تماماً وجاهزة للتقديم الجمركي بنسبة 100%"

    # D20: Annotate and sort matrix rows & issues by canonical 4-tier order
    for row in matrix:
        annotate_discrepancy_tier(row, field_key=row.get("check_code") or row.get("title_en"))
    matrix = sort_discrepancies(
        matrix,
        field_key_getter=lambda r: r.get("check_code") or r.get("title_en"),
        severity_getter=lambda r: r.get("severity"),
    )
    for iss in issues:
        annotate_discrepancy_tier(iss, field_key=iss.get("code"))
    issues = sort_discrepancies(
        issues,
        field_key_getter=lambda i: i.get("code"),
        severity_getter=lambda i: i.get("severity"),
    )

    # Auto-generate formal English and Arabic correction notices
    correction_letters = _generate_correction_letters(
        invoice_data=invoice_data,
        bl_data=bl_data,
        critical_errors=critical_errors,
        warnings=warnings,
        issues=issues,
    )

    return {
        "verdict": verdict,
        "verdict_ar": verdict_ar,
        "compliance_score": compliance_score,
        "critical_errors_count": len(critical_errors),
        "warnings_count": len(warnings),
        "critical_errors": critical_errors,
        "warnings": warnings,
        "issues": issues,
        "audit_matrix": matrix,
        "containers_count": len(bl_data.get("containers") or []),
        "items_count": len(invoice_data.get("items") or []),
        "correction_notice_en": correction_letters["en"],
        "correction_notice_ar": correction_letters["ar"],
    }


def _get_disagreeing_sources(sources: Dict[str, str], is_fuzzy: bool = False) -> List[str]:
    """Helper to detect which sources have differing values."""
    if len(sources) <= 1:
        return []
    items = list(sources.items())
    disagreeing = []
    base_name, base_val = items[0]
    for name, val in items[1:]:
        if is_fuzzy:
            match, _ = _fuzzy_match(base_val, val)
            if not match:
                disagreeing.extend([base_name, name])
        else:
            if base_val != val:
                disagreeing.extend([base_name, name])
    return list(dict.fromkeys(disagreeing))


def _clean_acid(raw: Any) -> Optional[str]:
    if not raw:
        return None
    val = re.sub(r"[^0-9]", "", str(raw).strip())
    return val if len(val) == 19 else None


def _clean_numeric(raw: Any) -> Optional[str]:
    if not raw:
        return None
    val = re.sub(r"[^0-9]", "", str(raw).strip())
    return val if len(val) >= 7 else None


def _parse_float(val: Any) -> Optional[float]:
    if val is None:
        return None
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip()
    if not s:
        return None
    m = re.search(r"[-+]?\d[\d,]*(?:\.\d+)?", s)
    if not m:
        return None
    try:
        return float(m.group(0).replace(",", ""))
    except ValueError:
        return None


def _fuzzy_match(s1: str, s2: str, threshold: float = 0.70) -> Tuple[bool, float]:
    clean1 = re.sub(r"[^A-Za-z0-9]", " ", s1.lower()).strip()
    clean2 = re.sub(r"[^A-Za-z0-9]", " ", s2.lower()).strip()
    if not clean1 or not clean2:
        return False, 0.0
    if clean1 in clean2 or clean2 in clean1:
        return True, 1.0
    ratio = difflib.SequenceMatcher(None, clean1, clean2).ratio()
    return ratio >= threshold, ratio


def _ports_match(p1: str, p2: str) -> bool:
    if not p1 or not p2:
        return True
    c1 = re.sub(r"[^A-Za-z0-9]", " ", p1.lower()).strip()
    c2 = re.sub(r"[^A-Za-z0-9]", " ", p2.lower()).strip()
    tokens1 = set(c1.split())
    tokens2 = set(c2.split())
    return bool(tokens1 & tokens2) or c1 in c2 or c2 in c1


def _generate_correction_letters(
    invoice_data: dict,
    bl_data: dict,
    critical_errors: List[str],
    warnings: List[str],
    issues: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, str]:
    """Generates official discrepancy correction amendment notices: the English letter lists the English render
    of the coded issues, the Arabic letter the Arabic lines (SDU-06)."""
    bl_no = bl_data.get("bl_number") or "N/A"
    inv_no = invoice_data.get("invoice_number") or "N/A"
    carrier = bl_data.get("carrier_name") or "Shipping Line"

    ordered = sorted(issues or [], key=lambda i: 0 if i["severity"] == "critical" else 1)
    issues_en = "\n".join(f"- {render_issue_en(i['code'], i['params'])}" for i in ordered) or "- Discrepancies noted in draft review."
    issues_ar = "\n".join([f"- {err}" for err in critical_errors + warnings]) or "- ملاحظات تدقيق البوليصة والفاتورة."

    letter_en = f"""URGENT: B/L DRAFT AMENDMENT REQUEST FOR CUSTOMS CLEARANCE
To: {carrier} / Documentation Department
Re: Bill of Lading No: {bl_no} | Commercial Invoice No: {inv_no}
ACID Number: {invoice_data.get('acid_number') or bl_data.get('acid_number') or 'N/A'}

Dear Sir / Madam,

Following our smart import compliance audit between Commercial Invoice #{inv_no} and Draft B/L #{bl_no}, please be advised that the following discrepancies were detected and require immediate amendment prior to issuing the Original B/L:

{issues_en}

To comply with Egyptian Customs Authority (Nafeza Portal) and prevent customs fines or rejection at the Port of Discharge, please update the Bill of Lading accordingly and provide us with the revised draft.

Thank you for your prompt cooperation.
Best regards,
Import Operations & Customs Clearance Dept.
"""

    letter_ar = f"""عاجل: طلب تعديل مسودة بوليصة الشحن (Draft B/L Amendment)
السادة: {carrier} / قسم التوثيق وإصدار البوالص
بخصوص: بوليصة شحن رقم {bl_no} | فاتورة تجارية رقم {inv_no}
رقم الـ ACID الجمركي: {invoice_data.get('acid_number') or bl_data.get('acid_number') or 'N/A'}

تحية طيبة وبعد،،

بالإشارة إلى بوليصة الشحن المذكورة أعلاه، وبعد إجراء التدقيق الجمركي الآلي والمطابقة مع الفاتورة التجارية رقم {inv_no}، تبين وجود التناقضات التالية التي تتطلب تعديل مسودة البوليصة فوراً قبل اعتمادها:

{issues_ar}

نرجو التكرم بسرعة إجراء التعديلات المطلوبة وموافاتنا بالمسودة المعدلة، تفادياً لتوقيع أي غرامات جمركية أو تعطل الإفراج الجمركي بميناء الوصول عبر منظومة نافذة.

وتفضلوا بقبول فائق الاحترام والتقدير،،
إدارة الاستيراد والتخليص الجمركي
"""

    return {"en": letter_en, "ar": letter_ar}
