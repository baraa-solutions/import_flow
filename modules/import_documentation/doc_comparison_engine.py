"""
Unified Document Field-by-Field Comparison Engine (W2.3 — G-13 / G-14).

Provides:
- Configurable comparison rules & material-field registry via `config/doc_comparison_config.json`
  (with optional DB overrides from `system_parameters` and `DOC_COMPARISON_CONFIG_PATH`).
- Value normalization: Arabic/Indic/Persian numerals, separators, whitespace, case folding,
  multi-format dates, HS codes, tax IDs, ACID numbers, and configurable currency/weight/qty tolerances.
- Field-by-field results returning explicit status (`MATCH` / `DIFFERENT` / `MISSING`),
  `expected_value`, `actual_value`, `is_material`, and `severity` (`NONE` / `WARNING` / `BLOCKING`).
- W2.7 current-version document resolution (`ShipmentDocumentVersion.is_current == True` & `CertificateRecord`).
- W1.1 SWIFT/final invoice compliance hook via `banking_document_service.get_file_invoice_swift_comparison`
  without duplicating SWIFT rules.
"""

from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from sqlalchemy.orm import Session

from modules.common.doc_sequence import parse_flexible_date
from modules.common.system_parameters import get_float_parameter, get_parameter
from modules.import_documentation.discrepancy_order import annotate_discrepancy_tier, sort_discrepancies

logger = logging.getLogger(__name__)

_REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = _REPO_ROOT / "config" / "doc_comparison_config.json"

_ARABIC_INDIC_MAP = str.maketrans(
    "٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫٬",
    "01234567890123456789.,",
)

_DEFAULT_CONFIG: Dict[str, Any] = {
    "currency_tolerance_abs": 0.0,
    "weight_tolerance_pct": 0.0,
    "qty_tolerance_abs": 0.0,
    "block_approval_on_material": True,
    "material_fields": [
        "acid_number",
        "importer_tax_id",
        "seller_tax_id",
        "buyer_tax_id",
        "shipper_reg_id",
        "exporter_reg_id",
        "shipper",
        "consignee",
        "notify_party",
        "seller_name",
        "buyer_name",
        "exporter_name",
        "importer_name",
        "country_of_origin",
        "destination_country",
        "currency_code",
        "subtotal",
        "total_amount",
        "freight_cost",
        "insurance_cost",
        "other_costs",
        "fob_total",
        "cif_total",
        "unit_price",
        "invoice_number",
        "invoice_date",
        "booking_no",
        "bl_number",
        "hs_code",
        "quantity",
        "qty_pkg",
        "total_gross_weight_kg",
        "total_net_weight_kg",
        "gross_weight",
        "net_weight",
        "cbm",
        "shipped_on_board_date",
        "container_summary",
        "pol",
        "pod",
        "origin_port",
        "destination_port",
        "vessel_name",
        "voyage_number",
        "incoterm",
        "freight_terms",
        "place_of_delivery",
        "shipping_mode",
        "marks_and_numbers",
        "goods_description",
        "seller_city_code",
        "inspection_agency",
        "regulatory_authority",
        "certificate_number",
        "certificate_type",
        "standard_specification",
    ],
    "doc_type_material_overrides": {
        "DRAFT_BL": [
            "acid_number",
            "shipper",
            "consignee",
            "notify_party",
            "booking_no",
            "importer_tax_id",
            "shipper_reg_id",
            "vessel_name",
            "voyage_number",
            "pol",
            "pod",
            "freight_terms",
            "incoterm",
            "place_of_delivery",
            "shipping_mode",
            "container_summary",
            "goods_description",
            "total_gross_weight_kg",
            "total_net_weight_kg",
            "cbm",
            "qty_pkg",
            "shipped_on_board_date",
            "hs_code",
        ],
        "BL_VS_FINAL_INVOICE": [
            "acid_number",
            "shipper",
            "consignee",
            "importer_tax_id",
            "invoice_number",
            "currency_code",
            "incoterm",
            "pol",
            "pod",
            "vessel_name",
            "voyage_number",
            "freight_terms",
            "total_amount",
            "qty_pkg",
            "total_gross_weight_kg",
            "total_net_weight_kg",
            "hs_code",
            "container_summary",
        ],
        "COO": [
            "exporter_reg_id",
            "exporter_name",
            "importer_name",
            "country_of_origin",
            "destination_country",
            "invoice_number",
            "certificate_type",
            "acid_number",
            "total_gross_weight_kg",
            "qty_pkg",
            "hs_code",
            "pol",
            "pod",
            "marks_and_numbers",
        ],
        "EUR1": [
            "exporter_reg_id",
            "exporter_name",
            "importer_name",
            "country_of_origin",
            "destination_country",
            "invoice_number",
            "certificate_type",
            "acid_number",
            "total_gross_weight_kg",
            "qty_pkg",
            "hs_code",
            "pol",
            "pod",
            "marks_and_numbers",
        ],
        "ILAC_INSPECTION": [
            "inspection_agency",
            "regulatory_authority",
            "importer_name",
            "exporter_name",
            "invoice_number",
            "certificate_number",
            "country_of_origin",
            "acid_number",
            "standard_specification",
        ],
        "CARGOX_INVOICE": [
            "acid_number",
            "seller_name",
            "buyer_name",
            "seller_tax_id",
            "buyer_tax_id",
            "seller_city_code",
            "currency_code",
            "incoterm",
            "origin_port",
            "destination_port",
            "pol",
            "pod",
            "subtotal",
            "freight_cost",
            "insurance_cost",
            "other_costs",
            "total_amount",
            "hs_code",
            "quantity",
            "unit_price",
            "gross_weight",
            "net_weight",
            "invoice_number",
            "invoice_date",
        ],
    },
}

_STATUS_AR_MAP = {
    "MATCH": "مطابق",
    "DIFFERENT": "مختلف",
    "MISSING": "ناقص",
}


@dataclass(frozen=True)
class FieldComparisonSpec:
    field_key: str
    field_label_ar: str
    field_label_en: str
    compare_type: str = "text"  # text, fuzzy, currency, weight, quantity, integer, date, acid, hs_code, tax_id
    is_material: Optional[bool] = None  # None -> derive from configurable config
    missing_actual_is_material: Optional[bool] = None
    missing_expected_passthrough: bool = True


def _deep_copy_default_config() -> Dict[str, Any]:
    return json.loads(json.dumps(_DEFAULT_CONFIG))


def load_doc_comparison_config(db: Optional[Session] = None) -> Dict[str, Any]:
    """Load strict comparison defaults from Python code with optional JSON file and DB overrides."""
    cfg = _deep_copy_default_config()
    env_path = os.getenv("DOC_COMPARISON_CONFIG_PATH", "").strip()
    config_path = Path(env_path) if env_path else DEFAULT_CONFIG_PATH
    if config_path.is_file():
        try:
            with open(config_path, "r", encoding="utf-8") as fh:
                loaded = json.load(fh)
            if isinstance(loaded, dict):
                loaded_overrides = loaded.get("doc_type_material_overrides")
                for key, val in loaded.items():
                    if key != "doc_type_material_overrides":
                        cfg[key] = val
                if isinstance(loaded_overrides, dict):
                    merged_overrides = dict(cfg.get("doc_type_material_overrides") or {})
                    merged_overrides.update(loaded_overrides)
                    cfg["doc_type_material_overrides"] = merged_overrides
        except Exception as exc:
            logger.warning("Could not parse doc comparison config %s: %s", config_path, exc)

    if db is not None:
        cfg["currency_tolerance_abs"] = get_float_parameter(
            db, "DOC_COMP_CURRENCY_TOLERANCE_ABS", float(cfg.get("currency_tolerance_abs", 0.0)), min_value=0.0
        )
        cfg["weight_tolerance_pct"] = get_float_parameter(
            db, "DOC_COMP_WEIGHT_TOLERANCE_PCT", float(cfg.get("weight_tolerance_pct", 0.0)), min_value=0.0
        )
        cfg["qty_tolerance_abs"] = get_float_parameter(
            db, "DOC_COMP_QTY_TOLERANCE_ABS", float(cfg.get("qty_tolerance_abs", 0.0)), min_value=0.0
        )
        raw_block = get_parameter(db, "DOC_COMP_BLOCK_MATERIAL_APPROVAL")
        if raw_block is not None:
            cfg["block_approval_on_material"] = str(raw_block).strip().lower() in ("true", "1", "yes", "on")

        raw_fields = get_parameter(db, "DOC_COMP_MATERIAL_FIELDS")
        if raw_fields:
            try:
                parsed = json.loads(raw_fields)
                if isinstance(parsed, list):
                    cfg["material_fields"] = [str(x).strip() for x in parsed if str(x).strip()]
            except Exception:
                # Also accept comma-separated text for compact SystemParameter rows (max 255 chars)
                parts = [p.strip() for p in raw_fields.split(",") if p.strip()]
                if parts:
                    cfg["material_fields"] = parts

    return cfg


def is_material_field(
    field_key: str,
    doc_type: Optional[str],
    config: Dict[str, Any],
    explicit_override: Optional[bool] = None,
) -> bool:
    if explicit_override is not None:
        return bool(explicit_override)
    overrides = config.get("doc_type_material_overrides") or {}
    if doc_type and doc_type in overrides:
        return field_key in set(overrides[doc_type])
    return field_key in set(config.get("material_fields") or [])


def normalize_unicode_digits(value: Any) -> str:
    if value is None:
        return ""
    return str(value).translate(_ARABIC_INDIC_MAP)


def normalize_text(value: Any) -> str:
    """Normalize numerals, punctuation spacing, and case for consistent text comparison."""
    s = normalize_unicode_digits(value)
    s = re.sub(r"\s+", " ", s).strip().upper()
    return s


def parse_normalized_number(value: Any) -> Optional[float]:
    """
    Parse numbers across Arabic/Hindi numerals, thousand commas, currency symbols,
    and unit suffixes (e.g., '١٬٢٥٠٫٥٠ USD', '1.250,50 EUR', '500 kg').
    """
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)

    raw = normalize_unicode_digits(value).strip()
    if not raw:
        return None

    # Strip common currency/unit tokens
    cleaned = re.sub(
        r"(?:USD|EUR|EGP|GBP|SAR|AED|KGM|KG|KGS|PCS|PCE|SET|CBM|MT|TONS?|كجم|كيلو|جنيه|دولار|[$€£])",
        "",
        raw,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"\s+", "", cleaned).strip()
    if not cleaned:
        return None

    # European thousands-dot / decimal-comma e.g. 1.250,50
    if re.match(r"^-?\d{1,3}(\.\d{3})+,\d+$", cleaned):
        cleaned = cleaned.replace(".", "").replace(",", ".")
    elif re.match(r"^-?\d{1,3}(,\d{3})+(\.\d+)?$", cleaned):
        # Standard English/Arabic thousand commas e.g. 5,000 or 1,250.50
        cleaned = cleaned.replace(",", "")
    elif re.match(r"^-?\d+,\d{1,2}$", cleaned) and "." not in cleaned:
        # Plain decimal comma e.g. 1250,50
        cleaned = cleaned.replace(",", ".")
    else:
        cleaned = cleaned.replace(",", "")

    try:
        return float(cleaned)
    except ValueError:
        m = re.search(r"-?\d+(?:\.\d+)?", cleaned)
        if m:
            try:
                return float(m.group(0))
            except ValueError:
                return None
        return None


def normalize_date_str(value: Any) -> Optional[str]:
    """Normalize multi-format dates (including Arabic numerals & DD/MM/YYYY, DD-MMM-YYYY) to YYYY-MM-DD."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()

    raw = normalize_unicode_digits(value).strip()
    if not raw:
        return None

    parsed = parse_flexible_date(raw)
    if parsed:
        return parsed.isoformat()

    # Additional formats: DD-MMM-YYYY, MMM DD YYYY, YYYY/MM/DD HH:MM:SS
    date_part = raw.split("T")[0].strip()
    for fmt in (
        "%Y-%m-%d",
        "%Y/%m/%d",
        "%d/%m/%Y",
        "%d-%m-%Y",
        "%d.%m.%Y",
        "%d-%b-%Y",
        "%d %b %Y",
        "%b %d, %Y",
        "%B %d, %Y",
    ):
        try:
            return datetime.strptime(date_part, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _is_empty_value(val: Any) -> bool:
    if val is None:
        return True
    if isinstance(val, str) and not val.strip():
        return True
    return False


def _extract_container_set(value: Any) -> Set[str]:
    """
    Parse container numbers into a canonical uppercase set for order-insensitive exact matching.
    Extracts standard ISO 6346 codes (e.g. MSCU1234567) when present, otherwise normalized tokens.
    """
    if value is None:
        return set()
    items: List[str] = []
    if isinstance(value, (list, tuple, set)):
        for elem in value:
            if isinstance(elem, dict):
                c_no = elem.get("container_no") or elem.get("container_number") or ""
                if str(c_no).strip():
                    items.append(str(c_no))
            elif elem is not None and str(elem).strip():
                items.append(str(elem))
        raw = ";".join(items)
    else:
        raw = str(value)

    raw_norm = normalize_unicode_digits(raw).upper()
    iso_matches = re.findall(r"\b[A-Z]{4}[-\s]?\d{7}\b", raw_norm)
    if iso_matches:
        return {re.sub(r"[-\s]+", "", m) for m in iso_matches}

    tokens: Set[str] = set()
    for part in re.split(r"[;,\n|]+", raw_norm):
        cleaned = part.strip()
        if not cleaned:
            continue
        # Strip trailing seal/size metadata if formatted as "CODE / Seal: XXX"
        if "/" in cleaned:
            left, right = cleaned.split("/", 1)
            if "SEAL" in right or re.search(r"\b(20|40|45)['\"]?\s*(FT|GP|HC|HQ|DC)?\b", right):
                cleaned = left.strip()
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        if cleaned:
            tokens.add(cleaned)
    return tokens


def compare_field_values(
    spec: FieldComparisonSpec,
    expected_value: Any,
    actual_value: Any,
    *,
    doc_type: Optional[str] = None,
    config: Dict[str, Any],
) -> Dict[str, Any]:
    """Compare a single field pair and produce canonical MATCH / DIFFERENT / MISSING result."""
    material = is_material_field(spec.field_key, doc_type, config, explicit_override=spec.is_material)

    exp_empty = _is_empty_value(expected_value)
    act_empty = _is_empty_value(actual_value)

    if act_empty and exp_empty:
        return annotate_discrepancy_tier({
            "field_key": spec.field_key,
            "field_label_ar": spec.field_label_ar,
            "field_label_en": spec.field_label_en,
            "expected_value": None,
            "actual_value": None,
            "status": "MATCH",
            "status_ar": _STATUS_AR_MAP["MATCH"],
            "is_material": material,
            "severity": "NONE",
            "reason": "غير مطلوب أو غير متوفر في المصدرين / Not set in both sources",
        })

    if act_empty:
        missing_material = (
            spec.missing_actual_is_material if spec.missing_actual_is_material is not None else material
        )
        return annotate_discrepancy_tier({
            "field_key": spec.field_key,
            "field_label_ar": spec.field_label_ar,
            "field_label_en": spec.field_label_en,
            "expected_value": expected_value,
            "actual_value": None,
            "status": "MISSING",
            "status_ar": _STATUS_AR_MAP["MISSING"],
            "is_material": missing_material,
            "severity": "BLOCKING" if missing_material else "WARNING",
            "reason": f"الحقل ناقص في المستند المرفوع (المتوقع: {expected_value})",
        })

    if exp_empty:
        if spec.missing_expected_passthrough:
            return annotate_discrepancy_tier({
                "field_key": spec.field_key,
                "field_label_ar": spec.field_label_ar,
                "field_label_en": spec.field_label_en,
                "expected_value": None,
                "actual_value": actual_value,
                "status": "MATCH",
                "status_ar": _STATUS_AR_MAP["MATCH"],
                "is_material": False,
                "severity": "NONE",
                "reason": "قيمة مرصودة من المستند المرفوع لعدم وجود قيمة مسجلة بالنظام",
            })
        return annotate_discrepancy_tier({
            "field_key": spec.field_key,
            "field_label_ar": spec.field_label_ar,
            "field_label_en": spec.field_label_en,
            "expected_value": None,
            "actual_value": actual_value,
            "status": "MISSING",
            "status_ar": _STATUS_AR_MAP["MISSING"],
            "is_material": material,
            "severity": "BLOCKING" if material else "WARNING",
            "reason": f"الحقل ناقص في بيانات النظام (الفعلي بالمستند: {actual_value})",
        })

    ctype = spec.compare_type
    matched = False
    reason = ""

    if ctype == "currency":
        tol = float(config.get("currency_tolerance_abs", 0.0))
        s_num = parse_normalized_number(expected_value)
        a_num = parse_normalized_number(actual_value)
        if s_num is None or a_num is None:
            matched = False
            reason = f"تعذر تحليل القيمة المالية (المتوقع: {expected_value}, الفعلي: {actual_value})"
        else:
            diff = round(abs(s_num - a_num), 4)
            if diff <= tol + 1e-9:
                matched = True
                reason = (
                    "مطابق تماماً"
                    if tol == 0.0
                    else f"مطابق ضمن تسامح العملة ({diff:.2f} <= {tol:.2f})"
                )
            else:
                matched = False
                reason = (
                    f"اختلاف مالي بمقدار {a_num - s_num:+.2f} يتجاوز التسامح ({tol:.2f}) "
                    f"(المتوقع: {expected_value}, الفعلي: {actual_value})"
                )

    elif ctype == "weight":
        tol_pct = float(config.get("weight_tolerance_pct", 0.0))
        s_num = parse_normalized_number(expected_value)
        a_num = parse_normalized_number(actual_value)
        if s_num is None or a_num is None:
            matched = False
            reason = f"تعذر تحليل الوزن (المتوقع: {expected_value}, الفعلي: {actual_value})"
        else:
            diff = abs(s_num - a_num)
            pct = (diff / s_num * 100.0) if s_num > 0 else (0.0 if diff == 0 else 100.0)
            if pct <= tol_pct + 1e-9:
                matched = True
                reason = (
                    "الوزن مطابق تماماً"
                    if tol_pct == 0.0
                    else f"مطابق ضمن نسبة التسامح ({pct:.2f}% <= {tol_pct:.2f}%)"
                )
            else:
                matched = False
                reason = f"فرق وزن بنسبة {pct:.2f}% (المتوقع: {expected_value}, الفعلي: {actual_value})"

    elif ctype in ("quantity", "integer"):
        tol_qty = float(config.get("qty_tolerance_abs", 0.0))
        s_num = parse_normalized_number(expected_value)
        a_num = parse_normalized_number(actual_value)
        if s_num is None or a_num is None:
            matched = False
            reason = f"تعذر تحليل الكمية (المتوقع: {expected_value}, الفعلي: {actual_value})"
        else:
            diff = abs(s_num - a_num)
            if diff <= tol_qty + 1e-9:
                matched = True
                reason = "الكمية مطابقة تماماً"
            else:
                matched = False
                reason = f"اختلاف الكمية (المتوقع: {expected_value}, الفعلي: {actual_value})"

    elif ctype == "date":
        d_exp = normalize_date_str(expected_value)
        d_act = normalize_date_str(actual_value)
        if d_exp and d_act:
            matched = d_exp == d_act
            reason = (
                f"التاريخ مطابق ({d_exp})"
                if matched
                else f"اختلاف التاريخ (المتوقع: {d_exp}, الفعلي: {d_act})"
            )
        else:
            s_norm = normalize_text(expected_value)
            a_norm = normalize_text(actual_value)
            matched = s_norm == a_norm
            reason = "التاريخ مطابق" if matched else f"اختلاف التاريخ (المتوقع: {expected_value}, الفعلي: {actual_value})"

    elif ctype in ("acid", "tax_id"):
        s_digits = re.sub(r"\D", "", normalize_unicode_digits(expected_value))
        a_digits = re.sub(r"\D", "", normalize_unicode_digits(actual_value))
        matched = bool(s_digits and a_digits and s_digits == a_digits)
        reason = "الرقم مطابق تماماً" if matched else f"اختلاف الرقم (المتوقع: {expected_value}, الفعلي: {actual_value})"

    elif ctype == "hs_code":
        s_digits = re.sub(r"\D", "", normalize_unicode_digits(expected_value))
        a_digits = re.sub(r"\D", "", normalize_unicode_digits(actual_value))
        # Compare 6-digit HS subheading or normalized digits
        s_cmp = s_digits[:6] if len(s_digits) >= 6 else s_digits
        a_cmp = a_digits[:6] if len(a_digits) >= 6 else a_digits
        matched = bool(s_cmp and a_cmp and s_cmp == a_cmp)
        reason = (
            f"البند الجمركي مطابق ({s_cmp})"
            if matched
            else f"اختلاف البند الجمركي (المتوقع: {expected_value}, الفعلي: {actual_value})"
        )

    elif ctype == "origin":
        from modules.import_documentation.certificate_review_service import EU_27_COUNTRIES, resolve_country_iso

        s_norm = normalize_text(expected_value)
        a_norm = normalize_text(actual_value)
        iso_s = resolve_country_iso(str(expected_value or ""))
        iso_a = resolve_country_iso(str(actual_value or ""))
        if s_norm == a_norm or (iso_s and iso_a and iso_s == iso_a):
            matched = True
        else:
            a_low = str(actual_value or "").strip().lower()
            s_low = str(expected_value or "").strip().lower()
            is_eu_declaration = a_low in ("eu", "e.u.", "european union", "الاتحاد الأوروبي", "الاتحاد الاوروبي")
            matched = bool(is_eu_declaration and s_low in EU_27_COUNTRIES)
        reason = (
            "بلد المنشأ مطابق"
            if matched
            else f"اختلاف بلد المنشأ (المتوقع: {expected_value}, الفعلي: {actual_value})"
        )

    elif ctype == "regulatory_authority":
        sys_is_goeic = bool(re.search(r"GOEIC|Export and Import Control|الصادرات والواردات", str(expected_value), re.I))
        act_is_goeic = bool(re.search(r"GOEIC|Export and Import Control|الصادرات والواردات", str(actual_value), re.I))
        if sys_is_goeic and act_is_goeic:
            matched = True
            reason = "الجهة الرقابية مطابقة (GOEIC)"
        else:
            s_norm = normalize_text(expected_value)
            a_norm = normalize_text(actual_value)
            matched = s_norm == a_norm
            reason = (
                "الجهة الرقابية مطابقة"
                if matched
                else f"اختلاف الجهة الرقابية (المتوقع: {expected_value}, الفعلي: {actual_value})"
            )

    elif ctype == "container_set":
        exp_set = _extract_container_set(expected_value)
        act_set = _extract_container_set(actual_value)
        matched = bool(exp_set and act_set and exp_set == act_set)
        if matched:
            reason = f"أرقام الحاويات مطابقة تماماً ({len(exp_set)})"
        else:
            reason = (
                f"اختلاف أرقام الحاويات (المتوقع: {sorted(exp_set) if exp_set else expected_value}, "
                f"الفعلي: {sorted(act_set) if act_set else actual_value})"
            )

    else:  # text (exact match after light normalization: digits, whitespace collapse, trim, casefold)
        s_norm = normalize_text(expected_value)
        a_norm = normalize_text(actual_value)
        matched = s_norm == a_norm
        reason = "مطابق" if matched else f"قيمة مختلفة (المتوقع: {expected_value}, الفعلي: {actual_value})"

    if matched:
        status = "MATCH"
        severity = "NONE"
    else:
        status = "DIFFERENT"
        severity = "BLOCKING" if material else "WARNING"

    return annotate_discrepancy_tier({
        "field_key": spec.field_key,
        "field_label_ar": spec.field_label_ar,
        "field_label_en": spec.field_label_en,
        "expected_value": expected_value,
        "actual_value": actual_value,
        "status": status,
        "status_ar": _STATUS_AR_MAP[status],
        "is_material": material,
        "severity": severity,
        "reason": reason,
    })


def compare_records(
    specs: Sequence[FieldComparisonSpec],
    expected_data: Dict[str, Any],
    actual_data: Dict[str, Any],
    *,
    doc_type: str,
    db: Optional[Session] = None,
    config: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Run unified field-by-field comparison between expected and actual records."""
    resolved_cfg = config or load_doc_comparison_config(db)
    results: List[Dict[str, Any]] = []
    blocking_reasons: List[str] = []

    matched_count = 0
    different_count = 0
    missing_count = 0
    material_count = 0
    non_material_count = 0

    for spec in specs:
        row = compare_field_values(
            spec,
            expected_data.get(spec.field_key),
            actual_data.get(spec.field_key),
            doc_type=doc_type,
            config=resolved_cfg,
        )
        results.append(row)

        st = row["status"]
        if st == "MATCH":
            matched_count += 1
        elif st == "DIFFERENT":
            different_count += 1
        elif st == "MISSING":
            missing_count += 1

        if st != "MATCH":
            if row["is_material"]:
                material_count += 1
                blocking_reasons.append(f"{row['field_label_ar']}: {row['reason']}")
            else:
                non_material_count += 1

    block_on_mat = bool(resolved_cfg.get("block_approval_on_material", True))
    approval_blocked = block_on_mat and material_count > 0

    if approval_blocked:
        overall_status = "MATERIAL_BLOCKED"
    elif (different_count + missing_count) > 0:
        overall_status = "NON_MATERIAL_DIFF"
    else:
        overall_status = "MATCH"

    results = sort_discrepancies(
        results,
        field_key_getter=lambda r: r.get("field_key"),
        severity_getter=lambda r: r.get("severity"),
    )

    return {
        "doc_type": doc_type,
        "overall_status": overall_status,
        "approval_blocked": approval_blocked,
        "blocking_reasons": blocking_reasons,
        "has_discrepancies": (different_count + missing_count) > 0,
        "has_material_discrepancies": material_count > 0,
        "matched_count": matched_count,
        "different_count": different_count,
        "missing_count": missing_count,
        "material_discrepancies_count": material_count,
        "non_material_discrepancies_count": non_material_count,
        "field_results": results,
        "applied_config": {
            "currency_tolerance_abs": float(resolved_cfg.get("currency_tolerance_abs", 0.0)),
            "weight_tolerance_pct": float(resolved_cfg.get("weight_tolerance_pct", 0.0)),
            "qty_tolerance_abs": float(resolved_cfg.get("qty_tolerance_abs", 0.0)),
            "block_approval_on_material": block_on_mat,
        },
    }


def resolve_latest_version_document(
    db: Session,
    import_file_id: Optional[int] = None,
    *,
    document_id: Optional[int] = None,
    doc_type_keywords: Sequence[str] = (),
) -> Optional[Dict[str, Any]]:
    """
    Resolve the CURRENT active document attachment version (`ShipmentDocumentVersion.is_current == True`)
    introduced by W2.7 so comparisons never evaluate stale/superseded versions.
    """
    from modules.common.safe_paths import resolve_inside
    from modules.import_documentation.model import ShipmentDocumentItem, ShipmentDocumentVersion
    from modules.import_documentation.shipment_document_service import STORAGE_DIR

    doc_item: Optional[ShipmentDocumentItem] = None
    if document_id is not None:
        doc_item = (
            db.query(ShipmentDocumentItem)
            .filter(
                ShipmentDocumentItem.document_id == document_id,
                ShipmentDocumentItem.is_active == True,  # noqa: E712
            )
            .first()
        )
    elif import_file_id is not None:
        candidates = (
            db.query(ShipmentDocumentItem)
            .filter(
                ShipmentDocumentItem.import_file_id == import_file_id,
                ShipmentDocumentItem.is_active == True,  # noqa: E712
            )
            .order_by(ShipmentDocumentItem.updated_at.desc(), ShipmentDocumentItem.document_id.desc())
            .all()
        )
        kw_lower = [k.lower() for k in doc_type_keywords if k]
        for cand in candidates:
            haystack = f"{getattr(cand, 'doc_name', '') or ''} {getattr(cand, 'doc_number', '') or ''}".lower()
            if not kw_lower or any(kw in haystack for kw in kw_lower):
                doc_item = cand
                break

    if not doc_item:
        return None

    current_ver = (
        db.query(ShipmentDocumentVersion)
        .filter(
            ShipmentDocumentVersion.document_id == doc_item.document_id,
            ShipmentDocumentVersion.is_active == True,  # noqa: E712
            ShipmentDocumentVersion.is_current == True,  # noqa: E712
        )
        .order_by(ShipmentDocumentVersion.version_number.desc())
        .first()
    )
    if not current_ver:
        return None

    file_bytes: Optional[bytes] = None
    raw_text: Optional[str] = None
    try:
        resolved_path = str(resolve_inside(STORAGE_DIR, current_ver.file_path))
        if os.path.isfile(resolved_path):
            with open(resolved_path, "rb") as fh:
                file_bytes = fh.read()
            fname_lower = (current_ver.file_name or "").lower()
            if fname_lower.endswith((".txt", ".csv", ".json", ".md")):
                raw_text = file_bytes.decode("utf-8", errors="replace")
            elif not fname_lower.endswith((".xlsx", ".xls")):
                from modules.import_documentation.document_upload_ocr_service import extract_text_from_uploaded_file

                raw_text = extract_text_from_uploaded_file(current_ver.file_name, file_bytes)
    except Exception as exc:
        logger.warning(
            "Unable to load current document version v%s (%s): %s",
            current_ver.version_number,
            current_ver.file_name,
            exc,
        )

    return {
        "document_id": doc_item.document_id,
        "document_type": getattr(doc_item, "doc_name", None),
        "document_name": getattr(doc_item, "doc_name", None),
        "version_id": current_ver.version_id,
        "version_number": current_ver.version_number,
        "file_name": current_ver.file_name,
        "sha256_hash": current_ver.sha256_hash,
        "is_current": bool(current_ver.is_current),
        "raw_text": raw_text,
        "file_bytes": file_bytes,
    }


def resolve_active_certificate_record(
    db: Session,
    import_file_id: int,
    cert_type_keywords: Sequence[str] = (),
) -> Optional[Dict[str, Any]]:
    """Fetch active W2.7 CertificateRecord for the file/type when present."""
    from modules.certifications.model import CertificateRecord

    rows = (
        db.query(CertificateRecord)
        .filter(
            CertificateRecord.import_file_id == import_file_id,
            CertificateRecord.is_active == True,  # noqa: E712
        )
        .order_by(CertificateRecord.id.desc())
        .all()
    )
    kw_lower = [k.lower() for k in cert_type_keywords if k]
    for rec in rows:
        haystack = f"{rec.certificate_type or ''} {rec.title or ''}".lower()
        if not kw_lower or any(kw in haystack for kw in kw_lower):
            return {
                "certificate_id": rec.id,
                "certificate_code": rec.certificate_code,
                "certificate_type": rec.certificate_type,
                "certificate_number": rec.certificate_number,
                "issuing_body": rec.issuing_body,
                "issue_date": rec.issue_date.isoformat() if rec.issue_date else None,
                "expiry_date": rec.expiry_date.isoformat() if rec.expiry_date else None,
            }
    return None


def evaluate_w11_swift_violation(
    db: Session,
    import_file_id: Optional[int],
    swift_check: Optional[Dict[str, Any]],
) -> Tuple[bool, str]:
    """
    Evaluate W1.1 invoice-vs-SWIFT compliance directly from `compare_invoice_to_swift`
    outputs in `swift_check` with zero tolerance (never duplicates +0.5 thresholds).
    """
    if not swift_check or not swift_check.get("has_swift_record"):
        return False, ""

    from modules.import_documentation.banking_document_service import exception_approved_on_session

    cmp_swift = swift_check.get("comparison") or {}
    currency_mismatch = bool(swift_check.get("currency_mismatch"))
    curr = swift_check.get("currency") or ""
    already_approved = bool(swift_check.get("exception_approved")) or (
        bool(import_file_id)
        and exception_approved_on_session(
            db,
            int(import_file_id),
            current_difference=None if currency_mismatch else cmp_swift.get("difference_amount"),
        )
    )
    if already_approved:
        return False, ""

    inv_amt = float(cmp_swift.get("invoice_amount") or 0.0)
    sw_amt = float(cmp_swift.get("swift_amount") or 0.0)
    diff_amt = float(cmp_swift.get("difference_amount") or (sw_amt - inv_amt))

    if currency_mismatch:
        sw_ccy = ", ".join(swift_check.get("swift_currencies") or []) or "N/A"
        return (
            True,
            f"مطابقة السويفت (W1.1): اختلاف عملة الفاتورة ({curr}) عن عملة السويفت المسجلة ({sw_ccy}) بدون استثناء معتمد.",
        )

    if cmp_swift.get("has_difference") or cmp_swift.get("exceeds_swift"):
        return (
            True,
            f"مطابقة السويفت (W1.1): قيمة الفاتورة ({inv_amt:.2f} {curr}) لا تطابق إجمالي السويفت المسجل "
            f"({sw_amt:.2f} {curr}) بفارق {diff_amt:+.2f} بدون استثناء W1.1 معتمد.",
        )

    return False, ""


def compare_document_package_service(
    db: Session,
    *,
    import_file_id: int,
    doc_type: str,
    actual_fields: Optional[Dict[str, Any]] = None,
    raw_text: Optional[str] = None,
    document_id: Optional[int] = None,
    supplier_excel_bytes: Optional[bytes] = None,
) -> Dict[str, Any]:
    """
    Unified orchestrator that compares system data against the latest/current document version
    or explicitly supplied extracted/uploaded data across all W2.3 document types:
    - DRAFT_BL
    - BL_VS_FINAL_INVOICE
    - COO / EUR1
    - ILAC_INSPECTION
    - CARGOX_INVOICE
    """
    from modules.import_documentation.draft_bl_service import _build_system_bl_snapshot
    from modules.import_documentation.banking_document_service import get_file_invoice_swift_comparison
    from modules.import_documentation.model import DraftBLReviewSession, InspectionCertificateReviewSession
    from modules.import_files.model import ImportFile
    from modules.import_companies.model import ImportCompany
    from modules.suppliers.model import Supplier
    from modules.cargox.cargox_document_service import CargoXStandardInvoiceService
    from modules.cargox.excel_invoice_service import parse_standard_invoice_excel_bytes

    norm_doc_type = (doc_type or "").strip().upper()
    resolved_actual = dict(actual_fields or {})

    # Resolve current document version from W2.7 archive if document_id given or no fields/bytes supplied
    kw_map = {
        "DRAFT_BL": ("b/l", "bill of lading", "draft bl", "بوليصة"),
        "BL_VS_FINAL_INVOICE": ("invoice", "commercial invoice", "فاتورة"),
        "COO": ("origin", "coo", "منشأ"),
        "EUR1": ("eur.1", "eur1", "يور"),
        "ILAC_INSPECTION": ("ilac", "inspection", "coc", "psi", "فحص", "مطابقة"),
        "CARGOX_INVOICE": ("cargox", "invoice", "فاتورة"),
    }
    version_meta: Optional[Dict[str, Any]] = None
    if document_id is not None or (not resolved_actual and not raw_text and not supplier_excel_bytes):
        version_meta = resolve_latest_version_document(
            db,
            import_file_id,
            document_id=document_id,
            doc_type_keywords=kw_map.get(norm_doc_type, ()),
        )
        if version_meta:
            if not raw_text and version_meta.get("raw_text"):
                raw_text = version_meta["raw_text"]
            if not supplier_excel_bytes and version_meta.get("file_bytes") and (version_meta.get("file_name", "").lower().endswith((".xlsx", ".xls"))):
                supplier_excel_bytes = version_meta["file_bytes"]

    config = load_doc_comparison_config(db)

    if norm_doc_type == "CARGOX_INVOICE":
        from modules.cargox.city_port_resolver import resolve_port_code

        if supplier_excel_bytes is not None:
            parsed = parse_standard_invoice_excel_bytes(supplier_excel_bytes)
            resolved_actual = {
                "acid_number": parsed.acid_number,
                "seller_name": parsed.seller_name,
                "buyer_name": parsed.buyer_name,
                "seller_tax_id": parsed.seller_tax_id,
                "buyer_tax_id": parsed.buyer_tax_id,
                "seller_city_code": parsed.seller_city_code,
                "currency_code": parsed.currency_code,
                "incoterm": parsed.incoterm,
                "origin_port": parsed.origin_port,
                "destination_port": parsed.destination_port,
                "subtotal": parsed.subtotal,
                "total_amount": parsed.total_amount,
                "invoice_number": parsed.invoice_number,
                "invoice_date": parsed.invoice_date,
                "gross_weight": parsed.gross_weight,
                "net_weight": parsed.net_weight,
                "hs_code": parsed.items[0].hs_code if parsed.items else None,
                "quantity": sum(i.quantity for i in parsed.items) if parsed.items else None,
                "unit_price": parsed.items[0].unit_price if parsed.items else None,
            }
        else:
            if not resolved_actual.get("origin_port") and resolved_actual.get("pol"):
                resolved_actual["origin_port"] = resolved_actual.get("pol")
            if not resolved_actual.get("destination_port") and resolved_actual.get("pod"):
                resolved_actual["destination_port"] = resolved_actual.get("pod")

        if resolved_actual.get("origin_port"):
            resolved_actual["origin_port"] = resolve_port_code(str(resolved_actual["origin_port"]), default_code=str(resolved_actual["origin_port"]))
        if resolved_actual.get("destination_port"):
            resolved_actual["destination_port"] = resolve_port_code(str(resolved_actual["destination_port"]), default_code=str(resolved_actual["destination_port"]))

        sys_snap = CargoXStandardInvoiceService.build_system_snapshot(db, import_file_id)
        sys_gw = round(float(sys_snap.gross_weight or 0.0), 2) or (
            round(sum(i.gross_weight_kg for i in sys_snap.items), 2) if sys_snap.items else None
        )
        sys_nw = round(float(sys_snap.net_weight or 0.0), 2) or (
            round(sum(i.net_weight_kg for i in sys_snap.items), 2) if sys_snap.items else None
        )
        expected = {
            "acid_number": sys_snap.acid_number,
            "seller_name": sys_snap.seller_name,
            "buyer_name": sys_snap.buyer_name,
            "seller_tax_id": sys_snap.seller_tax_id,
            "buyer_tax_id": sys_snap.buyer_tax_id,
            "seller_city_code": sys_snap.seller_city_code,
            "currency_code": sys_snap.currency_code,
            "incoterm": sys_snap.incoterm,
            "origin_port": sys_snap.origin_port,
            "destination_port": sys_snap.destination_port,
            "subtotal": sys_snap.subtotal,
            "total_amount": sys_snap.total_amount,
            "invoice_number": sys_snap.invoice_number,
            "invoice_date": sys_snap.invoice_date,
            "gross_weight": sys_gw,
            "net_weight": sys_nw,
            "hs_code": sys_snap.items[0].hs_code if sys_snap.items else None,
            "quantity": sum(i.quantity for i in sys_snap.items) if sys_snap.items else None,
            "unit_price": sys_snap.items[0].unit_price if sys_snap.items else None,
        }
        # Free-text `notes` field is intentionally excluded from comparison specs (informational only).
        specs = [
            FieldComparisonSpec("acid_number", "رقم ACID", "ACID Number", "acid"),
            FieldComparisonSpec("seller_name", "اسم المصدر / البائع", "Seller Name", "text"),
            FieldComparisonSpec("buyer_name", "اسم المستورد / المشتري", "Buyer Name", "text"),
            FieldComparisonSpec("seller_tax_id", "الرقم الضريبي للمصدر", "Seller Tax ID", "tax_id"),
            FieldComparisonSpec("buyer_tax_id", "الرقم الضريبي للمستورد", "Buyer Tax ID", "tax_id"),
            FieldComparisonSpec("seller_city_code", "كود مدينة المصدر", "Seller City Code", "text"),
            FieldComparisonSpec("currency_code", "العملة", "Currency", "text"),
            FieldComparisonSpec("incoterm", "شرط التسليم (Incoterm)", "Incoterm", "text"),
            FieldComparisonSpec("origin_port", "ميناء الشحن (POL)", "Origin Port (POL)", "text"),
            FieldComparisonSpec("destination_port", "ميناء الوصول (POD)", "Destination Port (POD)", "text"),
            FieldComparisonSpec("subtotal", "مجموع البنود", "Subtotal", "currency"),
            FieldComparisonSpec("total_amount", "الإجمالي النهائي", "Total Amount", "currency"),
            FieldComparisonSpec("gross_weight", "الوزن القائم", "Gross Weight", "weight"),
            FieldComparisonSpec("net_weight", "الوزن الصافي", "Net Weight", "weight"),
            FieldComparisonSpec("hs_code", "البند الجمركي الرئيسي", "HS Code", "hs_code"),
            FieldComparisonSpec("quantity", "إجمالي الكمية", "Total Quantity", "quantity"),
            FieldComparisonSpec("unit_price", "سعر الوحدة المرجعي", "Unit Price", "currency"),
            FieldComparisonSpec("invoice_number", "رقم الفاتورة", "Invoice Number", "text"),
            FieldComparisonSpec("invoice_date", "تاريخ الفاتورة", "Invoice Date", "date"),
        ]
        report = compare_records(specs, expected, resolved_actual, doc_type="CARGOX_INVOICE", db=db, config=config)
        # Integrate W1.1 invoice vs SWIFT check without duplicating logic
        swift_check = get_file_invoice_swift_comparison(
            db,
            import_file_id,
            target_currency=resolved_actual.get("currency_code") or sys_snap.currency_code,
            target_invoice_amount=parse_normalized_number(resolved_actual.get("total_amount")),
        )
        swift_violated, swift_reason = evaluate_w11_swift_violation(db, import_file_id, swift_check)
        if swift_violated:
            report["approval_blocked"] = True
            report["has_material_discrepancies"] = True
            report["has_discrepancies"] = True
            report["overall_status"] = "MATERIAL_BLOCKED"
            report["blocking_reasons"].append(swift_reason)
        report["swift_check"] = swift_check
        report["version_used"] = {k: v for k, v in version_meta.items() if k != "file_bytes"} if version_meta else None
        return report

    if norm_doc_type == "DRAFT_BL":
        if raw_text and not resolved_actual:
            from modules.import_documentation.document_upload_ocr_service import parse_draft_bl_raw_text

            resolved_actual = parse_draft_bl_raw_text(raw_text)
        expected = _build_system_bl_snapshot(db, import_file_id)
        specs = [
            FieldComparisonSpec("acid_number", "رقم القيد الجمركي المبدئي (ACID)", "ACID Number", "acid"),
            FieldComparisonSpec("shipper", "المصدر / الشاحن", "Shipper", "text"),
            FieldComparisonSpec("consignee", "المستورد / المرسل إليه", "Consignee", "text"),
            FieldComparisonSpec("notify_party", "جهة الإخطار (Notify Party)", "Notify Party", "text"),
            FieldComparisonSpec("booking_no", "رقم الحجز", "Booking Number", "text"),
            FieldComparisonSpec("importer_tax_id", "الرقم الضريبي للمستورد", "Importer Tax ID", "tax_id"),
            FieldComparisonSpec("vessel_name", "اسم الباخرة", "Vessel Name", "text"),
            FieldComparisonSpec("voyage_number", "رقم الرحلة", "Voyage Number", "text"),
            FieldComparisonSpec("pol", "ميناء الشحن", "Port of Loading", "text"),
            FieldComparisonSpec("pod", "ميناء التفريغ", "Port of Discharge", "text"),
            FieldComparisonSpec("freight_terms", "شروط النولون", "Freight Terms", "text"),
            FieldComparisonSpec("incoterm", "شرط التسليم (Incoterm)", "Incoterm", "text"),
            FieldComparisonSpec("place_of_delivery", "مكان التسليم", "Place of Delivery", "text"),
            FieldComparisonSpec("container_summary", "بيان الحاويات والسيل", "Container Summary", "container_set"),
            FieldComparisonSpec("total_gross_weight_kg", "الوزن القائم (كجم)", "Gross Weight (KG)", "weight"),
            FieldComparisonSpec("total_net_weight_kg", "الوزن الصافي (كجم)", "Net Weight (KG)", "weight"),
            FieldComparisonSpec("qty_pkg", "عدد الطرود", "Packages Count", "quantity"),
            FieldComparisonSpec("shipped_on_board_date", "تاريخ الشحن على المتن", "On-Board Date", "date"),
        ]
        report = compare_records(specs, expected, resolved_actual, doc_type="DRAFT_BL", db=db, config=config)
        report["version_used"] = {k: v for k, v in version_meta.items() if k != "file_bytes"} if version_meta else None
        return report

    if norm_doc_type == "BL_VS_FINAL_INVOICE":
        if raw_text and not resolved_actual:
            from modules.import_documentation.ai_document_parser import extract_commercial_invoice_data

            resolved_actual = extract_commercial_invoice_data(raw_text)

        # Prefer current approved/active DraftBLReviewSession, fallback to system snapshot
        bl_session = (
            db.query(DraftBLReviewSession)
            .filter(
                DraftBLReviewSession.import_file_id == import_file_id,
                DraftBLReviewSession.is_active == True,  # noqa: E712
            )
            .order_by(DraftBLReviewSession.version_number.desc(), DraftBLReviewSession.bl_review_id.desc())
            .first()
        )
        expected = _build_system_bl_snapshot(db, import_file_id)
        if bl_session and isinstance(bl_session.draft_extracted_data, dict):
            for k, v in bl_session.draft_extracted_data.items():
                if v not in (None, ""):
                    expected[k] = v

        swift_check = get_file_invoice_swift_comparison(
            db,
            import_file_id,
            target_currency=resolved_actual.get("currency_code"),
            target_invoice_amount=parse_normalized_number(resolved_actual.get("total_amount")),
        )
        if expected.get("total_amount") is None and swift_check:
            expected["total_amount"] = swift_check.get("invoice_amount")
            expected["currency_code"] = swift_check.get("currency")

        specs = [
            FieldComparisonSpec("acid_number", "رقم ACID", "ACID Number", "acid"),
            FieldComparisonSpec("shipper", "المصدر / الشاحن", "Shipper", "text"),
            FieldComparisonSpec("consignee", "المستورد / المرسل إليه", "Consignee", "text"),
            FieldComparisonSpec("importer_tax_id", "الرقم الضريبي للمستورد", "Importer Tax ID", "tax_id"),
            FieldComparisonSpec("invoice_number", "رقم الفاتورة", "Invoice Number", "text"),
            FieldComparisonSpec("currency_code", "العملة", "Currency", "text"),
            FieldComparisonSpec("incoterm", "شرط التسليم (Incoterm)", "Incoterm", "text"),
            FieldComparisonSpec("pol", "ميناء الشحن (POL)", "Port of Loading", "text"),
            FieldComparisonSpec("pod", "ميناء التفريغ (POD)", "Port of Discharge", "text"),
            FieldComparisonSpec("vessel_name", "اسم الباخرة", "Vessel Name", "text"),
            FieldComparisonSpec("voyage_number", "رقم الرحلة", "Voyage Number", "text"),
            FieldComparisonSpec("freight_terms", "شروط النولون", "Freight Terms", "text"),
            FieldComparisonSpec("total_amount", "قيمة الفاتورة الإجمالية", "Invoice Total", "currency"),
            FieldComparisonSpec("qty_pkg", "عدد الطرود", "Packages Count", "quantity"),
            FieldComparisonSpec("total_gross_weight_kg", "الوزن القائم (كجم)", "Gross Weight (KG)", "weight"),
            FieldComparisonSpec("total_net_weight_kg", "الوزن الصافي (كجم)", "Net Weight (KG)", "weight"),
            FieldComparisonSpec("hs_code", "البند الجمركي", "HS Code", "hs_code"),
            FieldComparisonSpec("container_summary", "بيان الحاويات", "Containers", "container_set"),
        ]
        report = compare_records(specs, expected, resolved_actual, doc_type="BL_VS_FINAL_INVOICE", db=db, config=config)
        swift_violated, swift_reason = evaluate_w11_swift_violation(db, import_file_id, swift_check)
        if swift_violated:
            report["approval_blocked"] = True
            report["has_material_discrepancies"] = True
            report["has_discrepancies"] = True
            report["overall_status"] = "MATERIAL_BLOCKED"
            report["blocking_reasons"].append(swift_reason)
        report["swift_check"] = swift_check
        report["version_used"] = {k: v for k, v in version_meta.items() if k != "file_bytes"} if version_meta else None
        return report

    if norm_doc_type in ("COO", "EUR1", "ILAC_INSPECTION"):
        imp_file = db.query(ImportFile).filter(ImportFile.import_file_id == import_file_id).first()
        company = db.query(ImportCompany).filter(ImportCompany.company_id == imp_file.company_id).first() if imp_file and imp_file.company_id else None
        supplier = db.query(Supplier).filter(Supplier.supplier_id == imp_file.supplier_id).first() if imp_file and imp_file.supplier_id else None

        cert_kw = ("eur",) if norm_doc_type == "EUR1" else (("ilac", "psi", "coc", "inspection") if norm_doc_type == "ILAC_INSPECTION" else ("coo", "origin"))
        cert_rec = resolve_active_certificate_record(db, import_file_id, cert_type_keywords=cert_kw)

        if raw_text and not resolved_actual:
            from modules.import_documentation.ai_document_parser import (
                extract_eur1_certificate_text,
                extract_inspection_voc_certificate_text,
                extract_standard_coo_text,
            )

            if norm_doc_type == "EUR1":
                resolved_actual = extract_eur1_certificate_text(raw_text)
            elif norm_doc_type == "ILAC_INSPECTION":
                resolved_actual = extract_inspection_voc_certificate_text(raw_text)
            else:
                resolved_actual = extract_standard_coo_text(raw_text)

        bl_snap = _build_system_bl_snapshot(db, import_file_id) if imp_file else {}
        expected = {
            "exporter_reg_id": getattr(supplier, "foreign_exporter_id", None) if supplier else None,
            "exporter_name": (supplier.company_name if supplier else None) or (imp_file.supplier_name if imp_file else None),
            "importer_name": (company.importer_name if company else None) or (imp_file.company_name if imp_file else None),
            "country_of_origin": getattr(supplier, "foreign_exporter_country", None) or getattr(imp_file, "origin_country", None),
            "destination_country": "Egypt",
            "invoice_number": getattr(imp_file, "pi_number", None),
            "acid_number": getattr(imp_file, "acid_number", None) or bl_snap.get("acid_number"),
            "total_gross_weight_kg": bl_snap.get("total_gross_weight_kg"),
            "qty_pkg": bl_snap.get("qty_pkg"),
            "hs_code": getattr(imp_file, "hs_code", None) or (bl_snap.get("hs_codes")[0] if bl_snap.get("hs_codes") else None),
            "certificate_number": cert_rec["certificate_number"] if cert_rec else None,
            "pol": bl_snap.get("pol") or (getattr(imp_file, "port_of_loading", None) if imp_file else None),
            "pod": bl_snap.get("pod") or (getattr(imp_file, "port_of_discharge", None) if imp_file else None),
            "marks_and_numbers": bl_snap.get("marks_and_numbers"),
        }

        if norm_doc_type == "ILAC_INSPECTION":
            from modules.inspection_requests.model import InspectionRequest
            from modules.vendor_quality.model import VendorQualityAndPSI

            insp_req = (
                db.query(InspectionRequest)
                .filter(
                    InspectionRequest.import_file_id == import_file_id,
                    InspectionRequest.is_active == True,  # noqa: E712
                )
                .order_by(InspectionRequest.request_id.desc())
                .first()
            )
            psi_rec = (
                db.query(VendorQualityAndPSI)
                .filter(
                    VendorQualityAndPSI.import_file_id == import_file_id,
                    VendorQualityAndPSI.is_active == True,  # noqa: E712
                )
                .order_by(VendorQualityAndPSI.id.desc())
                .first()
            )
            expected["inspection_agency"] = (
                (insp_req.inspection_body_name if insp_req else None)
                or (psi_rec.inspection_agency if psi_rec else None)
                or (cert_rec.get("issuing_body") if cert_rec else None)
            )
            expected["regulatory_authority"] = "General Organization for Export and Import Control (GOEIC)"
            expected["standard_specification"] = (
                (insp_req.standard_specification if insp_req and insp_req.standard_specification else None)
            )
            if not expected["certificate_number"] and psi_rec:
                expected["certificate_number"] = psi_rec.psi_certificate_number

            specs = [
                FieldComparisonSpec("inspection_agency", "جهة الفحص المعتمدة (ILAC)", "Inspection Agency", "text"),
                FieldComparisonSpec("regulatory_authority", "الجهة الرقابية (GOEIC)", "Regulatory Authority", "regulatory_authority"),
                FieldComparisonSpec("importer_name", "اسم المستورد", "Importer Name", "text"),
                FieldComparisonSpec("exporter_name", "اسم المصدر", "Exporter Name", "text"),
                FieldComparisonSpec("invoice_number", "رقم الفاتورة", "Invoice Number", "text"),
                FieldComparisonSpec("certificate_number", "رقم شهادة الفحص / ILAC", "Certificate Number", "text"),
                FieldComparisonSpec("country_of_origin", "بلد المنشأ", "Country of Origin", "origin"),
                FieldComparisonSpec("acid_number", "رقم ACID", "ACID Number", "acid"),
                FieldComparisonSpec("standard_specification", "المواصفة القياسية المعتمدة", "Standard Specification", "text"),
            ]
        else:
            specs = [
                FieldComparisonSpec("exporter_reg_id", "رقم تسجيل المصدر", "Exporter Registration ID", "tax_id"),
                FieldComparisonSpec("exporter_name", "اسم المصدر", "Exporter Name", "text"),
                FieldComparisonSpec("importer_name", "اسم المستورد", "Importer Name", "text"),
                FieldComparisonSpec("country_of_origin", "بلد المنشأ", "Country of Origin", "origin"),
                FieldComparisonSpec("destination_country", "بلد المقصد", "Destination Country", "origin"),
                FieldComparisonSpec("invoice_number", "رقم الفاتورة", "Invoice Number", "text"),
                FieldComparisonSpec("total_gross_weight_kg", "الوزن القائم (كجم)", "Gross Weight (KG)", "weight"),
                FieldComparisonSpec("qty_pkg", "عدد الطرود", "Packages Count", "quantity"),
                FieldComparisonSpec("hs_code", "البند الجمركي", "HS Code", "hs_code"),
                FieldComparisonSpec("acid_number", "رقم ACID", "ACID Number", "acid"),
                FieldComparisonSpec("pol", "ميناء الشحن (POL)", "Port of Loading", "text"),
                FieldComparisonSpec("pod", "ميناء التفريغ (POD)", "Port of Discharge", "text"),
                FieldComparisonSpec("marks_and_numbers", "علامات الشحن والأرقام", "Marks & Numbers", "text"),
            ]

        report = compare_records(specs, expected, resolved_actual, doc_type=norm_doc_type, db=db, config=config)
        report["certificate_record"] = cert_rec
        report["version_used"] = {k: v for k, v in version_meta.items() if k != "file_bytes"} if version_meta else None
        return report

    raise ValueError(f"Unsupported document comparison type: {doc_type}")
