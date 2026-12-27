"""Validation helpers, normalizers, and coded error builders for supplier documents Stage 1."""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Optional

from fastapi import HTTPException

from modules.common import system_messages as sm

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def sd_error(status_code: int, code: str) -> HTTPException:
    """Build a coded HTTPException whose code is registered in system_messages.CATALOG."""
    return HTTPException(
        status_code=status_code,
        detail={
            "code": code,
            "message": sm.render_en(code, {}, "note"),
        },
    )


def normalize_code(value: Optional[str]) -> Optional[str]:
    """Trim, collapse internal whitespace, and uppercase a supplier/material/alias code."""
    if value is None:
        return None
    cleaned = " ".join(value.strip().upper().split())
    return cleaned or None


def normalize_uom_code(value: Optional[str]) -> Optional[str]:
    """Trim and uppercase a unit-of-measure code."""
    if value is None:
        return None
    cleaned = value.strip().upper()
    return cleaned or None


def normalize_sha256(value: Optional[str]) -> Optional[str]:
    """Normalize and validate an optional SHA-256 hex digest (64 lowercase hex chars)."""
    if value is None:
        return None
    cleaned = value.strip().lower()
    if not cleaned:
        return None
    if not _SHA256_RE.match(cleaned):
        raise sd_error(422, "SUPPLIER_DOC_VERSION_SHA_INVALID")
    return cleaned


def validate_positive_factor(factor: Decimal) -> Decimal:
    """Ensure UOM conversion factor is strictly greater than zero."""
    if factor is None or factor <= 0:
        raise sd_error(422, "ITEM_UOM_CONVERSION_FACTOR_INVALID")
    return factor
