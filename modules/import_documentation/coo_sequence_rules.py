"""
modules/import_documentation/coo_sequence_rules.py
Certificate of Origin (COO) Sequence, Retrospective Issuance, and Date Validation Rules.

Implements WP-2C-1 rules:
1. Retrospective detection:
   - Text markers ("ISSUED RETROSPECTIVELY", "ISSUED RETROACTIVELY", Arabic equivalents)
   - Date sequence: issue_date > on_board_date (resolved via doc_sequence)
   - Finding: COO_ISSUED_RETROSPECTIVELY (Severity INFO by default; never a blocker; optional WARNING for preferential)
   - Informational advice and getattr-guarded proactive task link (WP-2C-2)
2. Box 11 & Box 12 C4 Date Sequence Rules:
   - invoice_date <= exporter_declaration_date <= certification_date
   - Finding: COO_DECLARATION_BEFORE_INVOICE, COO_CERTIFICATION_BEFORE_DECLARATION, COO_CERTIFICATION_BEFORE_INVOICE
3. HS Heading (4 to 10 digits) matching helper
"""
from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple

from modules.common.doc_sequence import parse_flexible_date, resolve_on_board_date

# Preferential certificate types that may optionally be raised to WARNING if configured
PREFERENTIAL_COO_TYPES = {
    "EUR.1",
    "EUR-MED",
    "FORM A",
    "FORM_A",
    "AGADIR",
    "AGADIR AGREEMENT",
    "GAFTA",
    "ARAB LEAGUE",
    "COMESA",
    "MERCOSUR",
    "TURKEY FTA",
}

# Retrospective text triggers
RETROSPECTIVE_TEXT_PATTERNS = [
    re.compile(r'\bISSUED\s+RETROSPECTIVELY\b', re.IGNORECASE),
    re.compile(r'\bISSUED\s+RETROACTIVELY\b', re.IGNORECASE),
    re.compile(r'\bRETROSPECTIVE\s+ISSUANCE\b', re.IGNORECASE),
    re.compile(r'\bRETROACTIVELY\s+ISSUED\b', re.IGNORECASE),
    re.compile(r'\bRETROSPECTIVELY\b', re.IGNORECASE),
    re.compile(r'\bRETROACTIVE\b', re.IGNORECASE),
    re.compile(r'صدرت\s*بأثر\s*رجعي', re.IGNORECASE),
    re.compile(r'بأثر\s*رجعي', re.IGNORECASE),
    re.compile(r'مُ?صدَّ?رة\s*بأثر\s*رجعي', re.IGNORECASE),
    re.compile(r'إصدار\s*بأثر\s*رجعي', re.IGNORECASE),
    re.compile(r'اصدار\s*باثر\s*رجعي', re.IGNORECASE),
]

_MESSAGES_CATALOG = {
    "COO_ISSUED_RETROSPECTIVELY": {
        "en": "The certificate was issued after sailing. Customs generally accepts this, but it is better to request it from the supplier based on the draft B/L before shipment.",
        "ar": "تم إصدار شهادة المنشأ بعد تاريخ الإبحار/الشحن الفعلي (بأثر رجعي). تقبل الجمارك ذلك بشكل عام، لكن يفضل طلبها من المورد بناءً على مسودة البوليصة قبل الشحن.",
        "default_severity": "INFO",
    },
    "COO_DECLARATION_BEFORE_INVOICE": {
        "en": "Exporter declaration date (Box 11: {decl_date}) predates commercial invoice date ({inv_date}).",
        "ar": "تاريخ إقرار المصدر (الخانة 11: {decl_date}) يسبق تاريخ الفاتورة التجارية ({inv_date}).",
        "default_severity": "WARNING",
    },
    "COO_CERTIFICATION_BEFORE_DECLARATION": {
        "en": "Certifying authority certification date (Box 12: {cert_date}) predates exporter declaration date ({decl_date}).",
        "ar": "تاريخ اعتماد الجهة المصدرة (الخانة 12: {cert_date}) يسبق تاريخ إقرار المصدر ({decl_date}).",
        "default_severity": "WARNING",
    },
    "COO_CERTIFICATION_BEFORE_INVOICE": {
        "en": "Certificate certification date ({cert_date}) predates commercial invoice date ({inv_date}).",
        "ar": "تاريخ اعتماد شهادة المنشأ ({cert_date}) يسبق تاريخ الفاتورة التجارية ({inv_date}).",
        "default_severity": "WARNING",
    },
    "COO_BOX2_PREFERENTIAL_TRADE_MISMATCH": {
        "en": "EUR.1 Box 2 must indicate preferential trade between the European Union and Egypt (got: '{value}').",
        "ar": "الخانة 2 في شهادة EUR.1 يجب أن توضح التجارة التفضيلية بين الاتحاد الأوروبي ومصر (القيمة المدخلة: '{value}').",
        "default_severity": "WARNING",
    },
    "COO_VALIDITY_WINDOW_EXPIRED": {
        "en": "EUR.1 certificate validity window (4 months / 122 days from {issue_date}) expired before presentation date ({presentation_date}).",
        "ar": "انتهت صلاحية شهادة EUR.1 (4 أشهر / 122 يوماً من تاريخ الإصدار {issue_date}) قبل تاريخ التقديم ({presentation_date}).",
        "default_severity": "WARNING",
    },
}


_EUR1_EU_PARTNER_PATTERNS = [
    re.compile(r"\bEU\b", re.IGNORECASE),
    re.compile(r"\bEUROPEAN\s+UNION\b", re.IGNORECASE),
    re.compile(r"\bEUROPEAN\s+COMMUNIT(?:Y|IES)\b", re.IGNORECASE),
    re.compile(r"\bCOMM?UNIT[AÀ]\s+EUROPEA\b", re.IGNORECASE),
    re.compile(r"\bUNIONE\s+EUROPEA\b", re.IGNORECASE),
    re.compile(r"\bCOMMUNAUT[EÉ]\s+EUROP[EÉ]ENNE\b", re.IGNORECASE),
    re.compile(r"\bUNION\s+EUROP[EÉ]ENNE\b", re.IGNORECASE),
    re.compile(r"الاتحاد\s*الأوروبي|الاتحاد\s*الاوروبي|المجموعة\s*الأوروبية|المجموعة\s*الاوروبية"),
]

_EUR1_EGYPT_PARTNER_PATTERNS = [
    re.compile(r"\bEGYPT\b", re.IGNORECASE),
    re.compile(r"\bEGITTO\b", re.IGNORECASE),
    re.compile(r"\b[EÉ]GYPTE\b", re.IGNORECASE),
    re.compile(r"\bA\.?R\.?E\.?\b", re.IGNORECASE),
    re.compile(r"مصر"),
]

_EUR1_VALIDITY_MAX_DAYS = 122


def _is_eur1_certificate_type(certificate_type: Optional[str]) -> bool:
    upper = (certificate_type or "").strip().upper()
    return "EUR.1" in upper or "EUR1" in upper or upper in ("EUR", "EUR-MED")


def validate_eur1_box2_trade_partners(
    preferential_trade_between: Optional[str],
    certificate_type: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """
    Validates EUR.1 Box 2 ("Certificate used in preferential trade between ...").
    Accepts multilingual (English, Italian, French, Arabic) references to both EU and Egypt.
    Non-EUR.1 certificate types are skipped.
    """
    if not _is_eur1_certificate_type(certificate_type):
        return None

    text = str(preferential_trade_between or "").strip()
    has_eu = bool(text and any(pat.search(text) for pat in _EUR1_EU_PARTNER_PATTERNS))
    has_egypt = bool(text and any(pat.search(text) for pat in _EUR1_EGYPT_PARTNER_PATTERNS))

    if has_eu and has_egypt:
        return None

    return build_finding(
        "COO_BOX2_PREFERENTIAL_TRADE_MISMATCH",
        severity="WARNING",
        params={"value": text},
    )


def validate_coo_validity_window(
    issue_date: Optional[Any],
    presentation_date: Optional[Any] = None,
    certificate_type: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """
    Validates Protocol 4 Article 22 4-month (122-day) validity window for EUR.1 / EUR-MED certificates.
    Non-EUR certificates are ignored.
    """
    if not _is_eur1_certificate_type(certificate_type):
        return None

    iss_d = parse_flexible_date(issue_date)
    if not iss_d:
        return None

    pres_d = parse_flexible_date(presentation_date) if presentation_date is not None else date.today()
    if not pres_d:
        pres_d = date.today()

    days_elapsed = (pres_d - iss_d).days
    if days_elapsed > _EUR1_VALIDITY_MAX_DAYS:
        return build_finding(
            "COO_VALIDITY_WINDOW_EXPIRED",
            severity="WARNING",
            params={
                "issue_date": str(iss_d),
                "presentation_date": str(pres_d),
                "days_elapsed": days_elapsed,
            },
        )
    return None


def _safe_format(template: str, params: Dict[str, Any]) -> str:
    try:
        return template.format(**params)
    except Exception:
        return template


def build_finding(code: str, severity: Optional[str] = None, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Helper to build a uniform bilingual finding structure."""
    cfg = _MESSAGES_CATALOG.get(code, {})
    p = params or {}
    sev = severity or cfg.get("default_severity", "INFO")
    msg_en = _safe_format(cfg.get("en", code), p)
    msg_ar = _safe_format(cfg.get("ar", code), p)
    return {
        "code": code,
        "severity": sev,
        "message_en": msg_en,
        "message_ar": msg_ar,
        "params": p,
    }


def is_retrospective_text(text: Optional[str]) -> bool:
    """Returns True if the given text contains any explicit retrospective notation."""
    if not text:
        return False
    for pat in RETROSPECTIVE_TEXT_PATTERNS:
        if pat.search(text):
            return True
    return False


def detect_retrospective_issuance(
    raw_text: Optional[str] = None,
    issue_date: Optional[Any] = None,
    on_board_date: Optional[Any] = None,
    certificate_type: Optional[str] = None,
    raise_to_warning_for_preferential: bool = False,
    coo_request_task: Optional[Any] = None,
) -> Dict[str, Any]:
    """
    Detects whether a Certificate of Origin was issued retrospectively.

    Detection methods:
    1. Text detection: explicit wording ("ISSUED RETROSPECTIVELY", "بأثر رجعي", etc.)
    2. Date sequence: issue_date strictly later than shipped_on_board_date.

    Business Rules:
    - Egyptian Customs does NOT reject retrospective certificates in general.
    - Severity is INFO by default, never a blocker.
    - If raise_to_warning_for_preferential is True and the certificate type is preferential
      (EUR.1, Form A, GAFTA, Agadir), severity may be raised to WARNING (still not a blocker).
    - If a proactive COO request task exists (WP-2C-2), links to it via getattr guard.
    """
    text_detected = is_retrospective_text(raw_text)

    parsed_issue = parse_flexible_date(issue_date)
    parsed_on_board = parse_flexible_date(on_board_date)

    date_detected = False
    if parsed_issue and parsed_on_board:
        date_detected = parsed_issue > parsed_on_board

    is_retrospective = bool(text_detected or date_detected)

    finding: Optional[Dict[str, Any]] = None
    if is_retrospective:
        # Determine severity
        c_type_clean = (certificate_type or "").strip().upper()
        is_pref = any(p in c_type_clean for p in PREFERENTIAL_COO_TYPES)

        if raise_to_warning_for_preferential and is_pref:
            severity = "WARNING"
        else:
            severity = "INFO"

        finding = build_finding("COO_ISSUED_RETROSPECTIVELY", severity=severity)

        # Proactive task reference via getattr guard
        if coo_request_task is not None:
            task_id = getattr(coo_request_task, "task_id", None) or getattr(coo_request_task, "id", None)
            task_code = getattr(coo_request_task, "task_code", None) or getattr(coo_request_task, "code", None)
            task_status = getattr(coo_request_task, "status", None)
            task_title = getattr(coo_request_task, "title", None) or getattr(coo_request_task, "task_title", None)

            finding["coo_request_task"] = {
                "task_id": task_id,
                "task_code": task_code,
                "status": task_status,
                "title": task_title,
                "link": f"/tasks/{task_id}" if task_id else None,
            }

    return {
        "is_issued_retrospectively": is_retrospective,
        "text_detected": text_detected,
        "date_detected": date_detected,
        "issue_date": str(parsed_issue) if parsed_issue else None,
        "on_board_date": str(parsed_on_board) if parsed_on_board else None,
        "finding": finding,
    }


def validate_coo_date_sequence(
    invoice_date: Optional[Any],
    exporter_declaration_date: Optional[Any],
    certification_date: Optional[Any],
) -> List[Dict[str, Any]]:
    """
    C4 Date Sequence Rule:
    invoice_date <= exporter_declaration_date <= certification_date

    Returns a list of finding dicts (severity WARNING) for any violations.
    """
    findings: List[Dict[str, Any]] = []

    inv_d = parse_flexible_date(invoice_date)
    decl_d = parse_flexible_date(exporter_declaration_date)
    cert_d = parse_flexible_date(certification_date)

    # 1. Exporter Declaration vs Commercial Invoice
    if decl_d and inv_d and decl_d < inv_d:
        findings.append(
            build_finding(
                "COO_DECLARATION_BEFORE_INVOICE",
                severity="WARNING",
                params={"decl_date": str(decl_d), "inv_date": str(inv_d)},
            )
        )

    # 2. Certification Date vs Exporter Declaration Date
    if cert_d and decl_d and cert_d < decl_d:
        findings.append(
            build_finding(
                "COO_CERTIFICATION_BEFORE_DECLARATION",
                severity="WARNING",
                params={"cert_date": str(cert_d), "decl_date": str(decl_d)},
            )
        )

    # 3. Certification Date vs Commercial Invoice Date (if declaration missing or to flag global inversion)
    if cert_d and inv_d and cert_d < inv_d and not (decl_d and cert_d < decl_d):
        findings.append(
            build_finding(
                "COO_CERTIFICATION_BEFORE_INVOICE",
                severity="WARNING",
                params={"cert_date": str(cert_d), "inv_date": str(inv_d)},
            )
        )

    return findings


def normalize_hs_digits(hs: Any) -> str:
    """Extract only the digits from an HS code string (stripping dots, spaces, slashes)."""
    if hs is None:
        return ""
    return re.sub(r'\D', '', str(hs).strip())


def match_hs_heading(coo_hs: Any, system_hs: Any) -> Tuple[bool, float, str]:
    """
    Matches COO HS code/heading (accepts 4 to 10 digits) against system HS code (up to 10 digits).

    Rule: Matches the COO heading against the first 4 digits of the system invoice/packing/BL code.
    If COO has 6+ digits, also checks if system HS starts with the COO digits.

    Returns:
    (matched: bool, ratio: float, details_code: str)
    """
    coo_digits = normalize_hs_digits(coo_hs)
    sys_digits = normalize_hs_digits(system_hs)

    if not coo_digits or not sys_digits:
        return False, 0.0, "DOC_COO_VALUE_NOT_FOUND"

    # Heading check (first 4 digits)
    coo_heading = coo_digits[:4]
    sys_heading = sys_digits[:4]

    if len(coo_digits) < 4 or len(sys_digits) < 4:
        # Fewer than 4 digits
        matched = coo_digits == sys_digits
        return matched, 1.0 if matched else 0.5, "DOC_COO_HEADING_MATCH" if matched else "DOC_COO_HEADING_MISMATCH"

    if coo_heading == sys_heading:
        # If COO specifies 6 or more digits, check deeper precision
        if len(coo_digits) >= 6 and len(sys_digits) >= 6:
            coo_sub = coo_digits[:6]
            sys_sub = sys_digits[:6]
            if coo_sub == sys_sub:
                return True, 1.0, "DOC_COO_HS6_MATCH"
            else:
                # 4-digit heading matches, but 6-digit subheading differs slightly
                return True, 0.90, "DOC_COO_HEADING_MATCH_SUBHEADING_VARIANCE"
        return True, 1.0, "DOC_COO_HEADING_MATCH"

    return False, 0.0, "DOC_COO_HEADING_MISMATCH"
