"""Validation helpers and coded HTTP error builders for packing lists Stage 3 (PR-1C)."""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, Optional

from fastapi import HTTPException

from modules.common import system_messages as sm

_FOUR_DP = Decimal("0.0001")
_CM3_PER_CBM = Decimal("1000000")


def pl_error(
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


def round_4dp(value: Decimal) -> Decimal:
    return Decimal(value).quantize(_FOUR_DP, rounding=ROUND_HALF_UP)


def compute_volume_cbm_from_dims(
    length_cm: Optional[Decimal],
    width_cm: Optional[Decimal],
    height_cm: Optional[Decimal],
) -> Optional[Decimal]:
    """Compute volume in CBM strictly when all 3 dimensions are present and > 0.

    Returns None when any dimension is missing so volume is never fabricated.
    """
    if length_cm is None or width_cm is None or height_cm is None:
        return None
    l_val = Decimal(str(length_cm))
    w_val = Decimal(str(width_cm))
    h_val = Decimal(str(height_cm))
    if l_val <= 0 or w_val <= 0 or h_val <= 0:
        return None
    return round_4dp((l_val * w_val * h_val) / _CM3_PER_CBM)


def ensure_net_le_gross(
    net_weight_kg: Optional[Decimal],
    gross_weight_kg: Optional[Decimal],
) -> None:
    if net_weight_kg is not None and gross_weight_kg is not None:
        if Decimal(str(net_weight_kg)) > Decimal(str(gross_weight_kg)):
            raise pl_error(422, "PACKING_LIST_WEIGHT_INVALID")


def ensure_lot_evidence_consistency(
    handling_unit_id: Optional[int],
    linkage_evidence_type: str,
) -> None:
    if handling_unit_id is None and linkage_evidence_type != "UNLINKED_NO_EVIDENCE":
        raise pl_error(422, "PACKING_LOT_EVIDENCE_REQUIRED")
    if handling_unit_id is not None and linkage_evidence_type == "UNLINKED_NO_EVIDENCE":
        raise pl_error(422, "PACKING_LOT_EVIDENCE_REQUIRED")
