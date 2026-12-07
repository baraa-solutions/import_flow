"""
Common shared utilities for ImportFlow ERP.
Modules / Common / __init__.py
"""

from modules.common.amount_words import amount_to_words, parse_amount_words
from modules.common.arabic_text import names_match_ar, normalize_arabic
from modules.common.doc_sequence import is_before, parse_flexible_date, resolve_etd, resolve_on_board_date
from modules.common.incoterm_freight_rules import (
    EXPORTER_PAYS_FREIGHT,
    IMPORTER_PAYS_FREIGHT,
    INCOTERM_ALIASES,
    INSURANCE_INCLUDED_INCOTERMS,
    blank_freight_with_importer_pays,
    is_insurance_included,
    normalize_incoterm,
)

__all__ = [
    "amount_to_words",
    "parse_amount_words",
    "normalize_arabic",
    "names_match_ar",
    "parse_flexible_date",
    "resolve_on_board_date",
    "resolve_etd",
    "is_before",
    "IMPORTER_PAYS_FREIGHT",
    "EXPORTER_PAYS_FREIGHT",
    "INCOTERM_ALIASES",
    "INSURANCE_INCLUDED_INCOTERMS",
    "normalize_incoterm",
    "is_insurance_included",
    "blank_freight_with_importer_pays",
]
