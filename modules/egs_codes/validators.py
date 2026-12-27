"""Validation, segment assembly, and non-blocking warning helpers for EGS tool (PR-1E)."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException

from modules.common import system_messages as sm

EGS_XLSX_HEADERS: List[str] = [
    "CodeType",
    "ItemCode",
    "CodeName",
    "CodeName2Ar",
    "Description",
    "DescriptionAr",
    "ActiveFrom",
    "ActiveTo",
    "GPCItemLinked",
    "EGSRelatedCode",
]

EGS_MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB
EGS_MAX_UNCOMPRESSED_BYTES = 50 * 1024 * 1024  # 50 MB zip-bomb guard
EGS_XLSX_MAGIC = b"PK\x03\x04"

_ARABIC_RE = re.compile(r"[\u0600-\u06FF]")
_ISO2_RE = re.compile(r"^[A-Z]{2}$")
_SHORT_REG_TYPE_RE = re.compile(r"^[A-Za-z0-9]{2,4}$")
_NORMALIZE_RE = re.compile(r"[\s\-_./]+")


def egs_error(
    status_code: int,
    code: str,
    *,
    params: Optional[Dict[str, Any]] = None,
    extra: Optional[Dict[str, Any]] = None,
) -> HTTPException:
    """Build a coded HTTPException whose code is registered in system_messages.CATALOG."""
    safe_params = params or {}
    detail: Dict[str, Any] = {
        "code": code,
        "message": sm.render_en(code, safe_params, "note"),
    }
    if safe_params:
        detail["params"] = safe_params
    if extra:
        detail.update(extra)
    return HTTPException(status_code=status_code, detail=detail)


def normalize_item_code(raw_code: str) -> str:
    """Normalize an item code ONLY for non-blocking duplicate-format detection.

    Never overwrites the verbatim `supplier_item_code`.
    """
    return _NORMALIZE_RE.sub("", raw_code).lower()


def has_whitespace_issue(raw_code: str) -> bool:
    """Return True if raw_code has leading, trailing, or consecutive double spaces."""
    return raw_code != raw_code.strip() or "  " in raw_code


def has_arabic_chars(text: Optional[str]) -> bool:
    """Return True if text contains at least one Arabic Unicode character."""
    if not text:
        return False
    return bool(_ARABIC_RE.search(text))


def assemble_egs_code(
    *,
    tax_no: Optional[str],
    country: Optional[str],
    reg_type: Optional[str],
    exporter_reg: Optional[str],
    item_code: Optional[str],
) -> Tuple[Optional[str], List[str], List[Dict[str, Any]]]:
    """Assemble `EG-{tax_no}-{country}*{reg_type}*{exporter_reg}_{item_code}` strictly without guessing.

    Returns `(generated_egs_code, missing_segments, warnings)`.
    If ANY required segment is missing/blank, `generated_egs_code` is strictly `None`.
    Internal whitespace in `item_code` is NEVER stripped.
    """
    missing: List[str] = []
    warnings: List[Dict[str, Any]] = []

    tax_clean = str(tax_no).strip() if tax_no is not None else ""
    if not tax_clean:
        missing.append("tax_no")

    country_clean = str(country).strip().upper() if country is not None else ""
    if not country_clean:
        missing.append("country")
    elif not _ISO2_RE.match(country_clean):
        warnings.append(
            {
                "code": "COUNTRY_CODE_MALFORMED",
                "field": "country",
                "value": country_clean,
            }
        )

    reg_type_clean = str(reg_type).strip() if reg_type is not None else ""
    if not reg_type_clean:
        missing.append("reg_type")
    elif not _SHORT_REG_TYPE_RE.match(reg_type_clean):
        warnings.append(
            {
                "code": "REG_TYPE_UNVERIFIED_FORMAT",
                "field": "reg_type",
                "value": reg_type_clean,
            }
        )

    exporter_reg_clean = str(exporter_reg).strip() if exporter_reg is not None else ""
    if not exporter_reg_clean:
        missing.append("exporter_reg")

    raw_item = "" if item_code is None else str(item_code)
    if not raw_item or not raw_item.strip():
        missing.append("item_code")
    elif has_whitespace_issue(raw_item):
        warnings.append(
            {
                "code": "ITEM_CODE_WHITESPACE",
                "field": "supplier_item_code",
            }
        )

    if missing:
        warnings.append(
            {
                "code": "MISSING_SEGMENTS",
                "segments": list(missing),
            }
        )
        return None, missing, warnings

    generated = f"EG-{tax_clean}-{country_clean}*{reg_type_clean}*{exporter_reg_clean}_{raw_item}"
    return generated, [], warnings


def build_validation_warnings(
    *,
    assembly_warnings: List[Dict[str, Any]],
    code_name_2_ar: Optional[str],
    description_ar: Optional[str],
    duplicate_raw_codes: Optional[List[str]] = None,
) -> List[Dict[str, Any]]:
    """Combine assembly warnings with non-blocking content and duplicate-format warnings.

    Every warning entry contains English-only machine codes.
    """
    warnings: List[Dict[str, Any]] = list(assembly_warnings)

    if duplicate_raw_codes and len(duplicate_raw_codes) >= 2:
        warnings.append(
            {
                "code": "ITEM_CODE_DUPLICATE_FORMAT",
                "field": "supplier_item_code",
                "formats": sorted(duplicate_raw_codes),
            }
        )

    for field_name, val in (
        ("code_name_2_ar", code_name_2_ar),
        ("description_ar", description_ar),
    ):
        if val is not None and str(val).strip() and not has_arabic_chars(str(val)):
            warnings.append(
                {
                    "code": "ARABIC_FIELD_MISSING_ARABIC_CHARS",
                    "field": field_name,
                }
            )

    return warnings
