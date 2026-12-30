"""
Egyptian Nafeza ACID Validation Rules
modules/common/acid_rules.py

Governs the cross-validation between the 19-digit Egyptian Nafeza ACID number
and the Egyptian Importer Tax Card Number (بطاقة ضريبية).

Rule Specification:
- An issued Nafeza ACID consists of exactly 19 digits.
- The first 9 digits correspond to the Egyptian Importer's statutory Tax ID.
- If the first 9 digits do not match, emit finding ACID_TAX_ID_MISMATCH.
- Severity is configurable via ACID_TAX_ID_MISMATCH_SEVERITY setting (default: WARNING).
- Non-19-digit ACIDs (e.g. "PENDING", draft strings, or incomplete inputs) are ignored.
- Missing Tax ID is ignored (no finding produced).

Integration Hook Points for Integrator:
1. Invoice vs B/L Cross-Checker (modules/smart_document_upload/cross_checker.py):
   Hook in evaluate_document_consistency:
   >>> acid_finding = validate_acid_importer_tax_match(extracted_acid, importer_tax_id)
   >>> if acid_finding:
   >>>     findings.append(acid_finding)

2. Packing List Validator:
   Hook in packing list ingestion/cross-check:
   >>> acid_finding = validate_acid_importer_tax_match(pl_acid, company_tax_id)

3. Certificate of Origin (COO) Validator:
   Hook in COO compliance audit:
   >>> acid_finding = validate_acid_importer_tax_match(coo_acid, company_tax_id)

4. ACID Session Management (modules/import_documentation/acid_session_service.py):
   Hook in create_acid_request / update_acid_session:
   >>> acid_finding = validate_acid_importer_tax_match(schema.acid_number, company.tax_id)

5. Import File Lifecycle / Save (modules/import_files/service.py):
   Hook in update_import_file when acid_number or company_id changes:
   >>> acid_finding = validate_acid_importer_tax_match(file_acid, company.tax_id)
"""

from __future__ import annotations

import os
import re
from enum import Enum
from typing import Any, Dict, Optional

_ARABIC_INDIC_MAP = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
ACID_PENDING_VALUES = frozenset({"", "PENDING", "REQUESTED", "DRAFT"})


class AcidSeverity(str, Enum):
    WARNING = "WARNING"
    BLOCKING = "BLOCKING"


class AcidMismatchFinding(dict):
    """Hybrid dict and object holding an ACID-to-Tax-ID mismatch finding."""

    @property
    def finding_code(self) -> str:
        return self.get("code", "ACID_TAX_ID_MISMATCH")

    @property
    def code(self) -> str:
        return self.get("code", "ACID_TAX_ID_MISMATCH")

    @property
    def severity(self) -> AcidSeverity:
        s = str(self.get("severity", "WARNING")).upper()
        return AcidSeverity.BLOCKING if s == "BLOCKING" else AcidSeverity.WARNING

    @property
    def message_ar(self) -> str:
        return self.get("message_ar", "")

    @property
    def message_en(self) -> str:
        return self.get("message_en", "")

    @property
    def acid(self) -> str:
        return self.get("acid", self.get("params", {}).get("acid", ""))

    @property
    def company_tax_id(self) -> str:
        return self.get("company_tax_id", "")


def normalize_acid_digits(value: Optional[str]) -> str:
    """
    Normalizes string by converting Arabic-Indic and Persian digits to ASCII digits,
    stripping whitespace, and removing non-digit characters.
    """
    if not value:
        return ""
    s = str(value).strip().translate(_ARABIC_INDIC_MAP)
    return re.sub(r"[^0-9]", "", s)


def normalize_acid_value(value: Optional[str]) -> str:
    """
    Normalizes an ACID value for validation, comparison, and persistence (DEC-ACID-03):
    - None/blank -> ""
    - Placeholder words ('PENDING', 'REQUESTED', 'DRAFT') -> uppercase
    - Translates Arabic-Indic (٠-٩) and Persian (۰-۹) digits to ASCII
    - Strips whitespace and hyphens ('-', '–', '—') only so malformed characters are rejected
      by strict validators instead of being silently dropped.
    """
    if value is None:
        return ""
    s = str(value).strip()
    if not s:
        return ""
    upper = s.upper()
    if upper in ACID_PENDING_VALUES:
        return upper
    return re.sub(r"[\s\-–—]+", "", s.translate(_ARABIC_INDIC_MAP))


def is_valid_issued_acid(value: Optional[str]) -> bool:
    """Returns True strictly when value consists of exactly 19 ASCII decimal digits."""
    return bool(value) and len(value) == 19 and value.isascii() and value.isdigit()


def mask_acid(value: Optional[str]) -> str:
    """Mask an ACID value for safe error messages (matches F32:13 migration convention: '5281***0014')."""
    s = normalize_acid_value(value)
    if len(s) <= 8:
        return "***"
    return f"{s[:4]}***{s[-4:]}"


def get_acid_tax_mismatch_severity() -> str:
    """
    Returns the configured severity for ACID tax ID mismatch.
    Default: 'WARNING' (non-blocking).
    Product owner may set ACID_TAX_ID_MISMATCH_SEVERITY='BLOCKING'.
    """
    return os.environ.get("ACID_TAX_ID_MISMATCH_SEVERITY", "WARNING").strip().upper()


def validate_acid_importer_tax_match(
    acid: Optional[str],
    company_tax_id: Optional[str] = None,
    enforce_blocking: bool = False,
) -> Optional[Dict[str, Any]]:
    """
    Validates that the first 9 digits of a 19-digit Egyptian ACID match
    the importer's statutory Tax ID (البطاقة الضريبية).

    Args:
        acid: The 19-digit ACID number string (or None/empty).
        company_tax_id: The importer's Egyptian tax number (or None/empty).
        enforce_blocking: If True, raises finding severity to 'BLOCKING'.
                          Defaults to False ('WARNING' or env var).

    Returns:
        Dict describing finding 'ACID_TAX_ID_MISMATCH' if mismatch is detected.
        Returns None if:
        - Either acid or company_tax_id is missing/empty.
        - The acid does not contain exactly 19 digits (non-19-digit ignored).
        - The clean first 9 digits of the acid match clean_tax_id[:9].
    """
    if not acid or not company_tax_id:
        return None

    clean_acid = normalize_acid_digits(acid)
    clean_tax_id = normalize_acid_digits(company_tax_id)

    # Non-19-digit ACIDs are ignored (e.g. pending, drafts, or malformed)
    if len(clean_acid) != 19:
        return None

    # Missing or empty tax ID is ignored
    if not clean_tax_id:
        return None

    acid_prefix = clean_acid[:9]
    tax_prefix = clean_tax_id[:9]

    # Matching prefix passes with no finding
    if acid_prefix == tax_prefix:
        return None

    if enforce_blocking:
        severity = "BLOCKING"
    else:
        severity = get_acid_tax_mismatch_severity()

    return AcidMismatchFinding({
        "code": "ACID_TAX_ID_MISMATCH",
        "severity": severity,
        "acid": clean_acid,
        "params": {
            "acid": clean_acid,
            "acid_prefix": acid_prefix,
            "company_tax_id": clean_tax_id,
        },
        "message_en": (
            f"The first 9 digits of the ACID ({acid_prefix}) normally equal the importer's Tax ID ({clean_tax_id}). "
            f"Please verify the details."
        ),
        "message_ar": (
            f"أول 9 أرقام من الـ ACID ({acid_prefix}) تطابق عادة البطاقة الضريبية للمستورد ({clean_tax_id}). "
            f"يرجى التحقق والتأكد من البيانات."
        ),
        "acid_prefix": acid_prefix,
        "company_tax_id": clean_tax_id,
    })
