"""
Purchase Order Item Description Display Utility
Modules / Purchase Orders / display.py (WP-1C)
"""

from __future__ import annotations

from typing import Any, Optional


def display_description(item: Any, lang: str = "ar") -> str:
    """
    Returns the localized display description for a PO line item with graceful fallback:
    - If lang is 'ar': prefers description_ar, then description_en, then main_description, then item_code.
    - If lang is 'en': prefers description_en, then main_description, then description_ar, then item_code.
    Tolerates ORM model instances, Pydantic schemas, plain dictionaries, or None.
    Never raises an exception on missing or None fields.
    """
    if item is None:
        return ""

    # Extract fields whether dict or object
    if isinstance(item, dict):
        desc_ar = item.get("description_ar")
        desc_en = item.get("description_en")
        main_desc = item.get("main_description") or item.get("description")
        code = item.get("item_code")
    else:
        desc_ar = getattr(item, "description_ar", None)
        desc_en = getattr(item, "description_en", None)
        main_desc = getattr(item, "main_description", None) or getattr(item, "description", None)
        code = getattr(item, "item_code", None)

    # Clean whitespace
    s_ar = str(desc_ar).strip() if desc_ar is not None and str(desc_ar).strip() else ""
    s_en = str(desc_en).strip() if desc_en is not None and str(desc_en).strip() else ""
    s_main = str(main_desc).strip() if main_desc is not None and str(main_desc).strip() else ""
    s_code = str(code).strip() if code is not None and str(code).strip() else ""

    lang_norm = str(lang or "ar").lower().strip()

    if lang_norm.startswith("en"):
        # English precedence: en -> main -> ar -> code
        return s_en or s_main or s_ar or s_code or ""
    else:
        # Arabic precedence: ar -> en -> main -> code
        return s_ar or s_en or s_main or s_code or ""
