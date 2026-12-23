"""
Packing Variants Service
Modules / Import Documentation / packing_variants_service.py

Handles validation and breakdown processing for packing list item variants:
- Sums validation against parent line (cartons, pcs)
- Bilingual finding generation (PL_VARIANT_SUM_MISMATCH)
- Text extraction helpers for color/variant tabular blocks
"""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any, Dict, List, Optional, Union


def _to_decimal(val: Any) -> Decimal:
    if val is None:
        return Decimal("0")
    if isinstance(val, Decimal):
        return val
    try:
        return Decimal(str(val).strip())
    except Exception:
        return Decimal("0")


def validate_variant_sums(
    item: Union[Dict[str, Any], Any],
    variants: Optional[List[Union[Dict[str, Any], Any]]] = None,
) -> Optional[Dict[str, Any]]:
    """
    Pure validation function.
    Validates that the sum of child variants' cartons and pieces matches
    the parent packing list item's declared pkg count and pieces quantity.

    Returns:
        None if item has no variants or if sums match.
        Dict with PL_VARIANT_SUM_MISMATCH finding (WARNING) if discrepancy detected.
    """
    if variants is None:
        # Check if variants attached to item object
        if hasattr(item, "variants") and getattr(item, "variants"):
            variants = getattr(item, "variants")
        elif isinstance(item, dict) and item.get("variants"):
            variants = item.get("variants")

    if not variants:
        return None

    # Resolve parent quantities
    parent_cartons = Decimal("0")
    parent_pcs = Decimal("0")
    item_code = "Unknown"

    if isinstance(item, dict):
        item_code = str(item.get("item_code") or item.get("description") or "Line")
        parent_cartons = _to_decimal(item.get("qty_pkg") or item.get("packages_count") or item.get("cartons"))
        parent_pcs = _to_decimal(item.get("qty_pcs") or item.get("quantity") or item.get("pcs"))
    else:
        item_code = str(getattr(item, "item_code", None) or getattr(item, "description", None) or "Line")
        parent_cartons = _to_decimal(getattr(item, "qty_pkg", None) or getattr(item, "packages_count", None))
        parent_pcs = _to_decimal(getattr(item, "qty_pcs", None) or getattr(item, "quantity", None))

    # Sum variants
    sum_cartons = Decimal("0")
    sum_pcs = Decimal("0")

    for v in variants:
        if isinstance(v, dict):
            sum_cartons += _to_decimal(v.get("cartons") or v.get("qty_pkg") or v.get("ctns"))
            sum_pcs += _to_decimal(v.get("pcs") or v.get("quantity") or v.get("qty_pcs"))
        else:
            sum_cartons += _to_decimal(getattr(v, "cartons", None) or getattr(v, "qty_pkg", None))
            sum_pcs += _to_decimal(getattr(v, "pcs", None) or getattr(v, "quantity", None))

    cartons_diff = abs(sum_cartons - parent_cartons)
    pcs_diff = abs(sum_pcs - parent_pcs)

    # Tolerance of 0.001 for floating-point/rounding
    if cartons_diff > Decimal("0.001") or pcs_diff > Decimal("0.001"):
        return {
            "code": "PL_VARIANT_SUM_MISMATCH",
            "severity": "WARNING",
            "item_code": item_code,
            "parent_cartons": float(parent_cartons),
            "variants_cartons": float(sum_cartons),
            "parent_pcs": float(parent_pcs),
            "variants_pcs": float(sum_pcs),
            "message_en": (
                f"Variant sums ({sum_cartons:g} ctns / {sum_pcs:g} pcs) do not match "
                f"parent line ({parent_cartons:g} ctns / {parent_pcs:g} pcs) for {item_code}"
            ),
            "message_ar": (
                f"مجموع المتغيرات والألوان ({sum_cartons:g} كرتونة / {sum_pcs:g} قطعة) لا يتطابق "
                f"مع البند الرئيسي ({parent_cartons:g} كرتونة / {parent_pcs:g} قطعة) للبند {item_code}"
            ),
            "suggestion_en": "Verify that all color or variant carton counts add up to the total line package count.",
            "suggestion_ar": "تحقق من أن إجمالي كراتين وقطع الألوان أو المتغيرات يساوي إجمالي طرود البند الرئيسي.",
        }

    return None


def extract_variant_rows_from_text(raw_text: str) -> List[Dict[str, Any]]:
    """
    Parses color-number / variant breakdown rows from text beneath a line.
    Matches lines such as:
      YH-808 10 100
      YH-658 10 100 1400 1459.7 9.17
      Color-101 20 Cartons 200 Pcs
    """
    variants: List[Dict[str, Any]] = []
    if not raw_text:
        return variants

    # Check for color numbers marker
    lines = raw_text.splitlines()
    in_color_block = False

    for line in lines:
        s = line.strip()
        if not s:
            continue
        if re.search(r'\b(?:color\s*numbers?|variants?|breakdown)\b', s, re.IGNORECASE):
            in_color_block = True
            continue

        if in_color_block:
            if re.search(r'\b(?:TOTAL|TOTALS|INV|DATE|PAGE|TERMS|FROM|TO)\b', s, re.IGNORECASE):
                # End of variant block
                in_color_block = False
                continue

            # Variant pattern: [Code] [Cartons] [Pieces] (optional GW, NW, CBM)
            # e.g.: YH-808 10 100
            # e.g.: YH-652 20 100 1400 1459.7 9.17
            m = re.match(
                r'([A-Za-z0-9_-]+(?:\s+[A-Za-z][A-Za-z0-9_-]*)?)\s+(\d+(?:\.\d+)?)\s+(\d+(?:\.\d+)?)(?:\s+([\d.]+))?(?:\s+([\d.]+))?(?:\s+([\d.]+))?',
                s,
            )
            if m:
                v_code = m.group(1).strip()
                if v_code.upper() in ("TOTAL", "TOTALS", "COLOR", "NUMBERS", "ITEM", "CODE"):
                    continue
                v_ctns = float(m.group(2))
                v_pcs = float(m.group(3))
                nw = float(m.group(4)) if m.group(4) else None
                gw = float(m.group(5)) if m.group(5) else None
                cbm = float(m.group(6)) if m.group(6) else None

                variants.append({
                    "variant_code": v_code,
                    "cartons": v_ctns,
                    "pcs": v_pcs,
                    "net_weight_kg": nw,
                    "gross_weight_kg": gw,
                    "cbm": cbm,
                })

    return variants
