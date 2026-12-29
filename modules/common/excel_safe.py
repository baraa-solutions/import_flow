"""Shared Excel formula-injection sanitization helpers (single source of truth)."""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any

# Illegal XML/Excel control characters: 0x00-0x08, 0x0B-0x0C, 0x0E-0x1F.
_ILLEGAL_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def strip_illegal_excel_chars(value: str) -> str:
    """Remove ASCII control characters forbidden in OOXML spreadsheet cells."""
    return _ILLEGAL_CONTROL_CHARS_RE.sub("", value)


def escape_excel_cell(value: Any) -> Any:
    """Neutralize formula-injection payloads in string values while preserving numbers/dates.

    - Strings: illegal control characters are stripped; if the first non-leading-space
      character (or index 0 for ``\\t``/``\\r``) is one of ``= + - @ \\t \\r``, a leading
      apostrophe ``'`` is prepended.
    - Non-strings (int, float, Decimal, date, datetime, bool, None): returned untouched.
    """
    if not isinstance(value, str):
        return value
    cleaned = strip_illegal_excel_chars(value)
    if not cleaned:
        return cleaned
    stripped_leading = cleaned.lstrip(" \n\u00a0")
    if cleaned[0] in _FORMULA_PREFIXES or (
        stripped_leading and stripped_leading[0] in _FORMULA_PREFIXES
    ):
        return "'" + cleaned
    return cleaned


def write_excel_cell_safe(ws: Any, row: int, column: int, value: Any) -> Any:
    """Write a cell safely to an openpyxl worksheet, forcing string type for text values."""
    if value is None:
        return ws.cell(row=row, column=column, value=None)
    if isinstance(value, (bool, int, float, date, datetime)):
        return ws.cell(row=row, column=column, value=value)
    sanitized = escape_excel_cell(value)
    cell = ws.cell(row=row, column=column, value=sanitized)
    if isinstance(sanitized, str):
        cell.data_type = "s"
    return cell
