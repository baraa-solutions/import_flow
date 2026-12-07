"""
Incoterms & Freight Rules Utilities
Modules / Common / incoterm_freight_rules.py
"""

from __future__ import annotations

from typing import Dict, FrozenSet, Optional, Set

# Incoterms where the buyer/importer is responsible for ocean/main freight
IMPORTER_PAYS_FREIGHT: Set[str] = {"EXW", "FCA", "FAS", "FOB"}

# Incoterms where the seller/exporter includes freight in the commercial price
EXPORTER_PAYS_FREIGHT: Set[str] = {"CIF", "CFR", "CPT", "CIP", "DDP", "DAP", "DPU"}

# D1: Only CIF and CIP include cargo insurance in the commercial invoice price
INSURANCE_INCLUDED_INCOTERMS: FrozenSet[str] = frozenset({"CIF", "CIP"})

# D2: Single canonical normalization mapping (no stored code renaming, no new message codes)
INCOTERM_ALIASES: Dict[str, str] = {
    "EXFACTORY": "EXW",
    "EX FACTORY": "EXW",
    "EX-FACTORY": "EXW",
    "C&F": "CFR",
    "C & F": "CFR",
    "DAT": "DPU",
}


def normalize_incoterm(incoterm: Optional[str], default: str = "") -> str:
    """Normalize an incoterm code to its canonical uppercase form."""
    if incoterm is None:
        return default
    cleaned = " ".join(str(incoterm).strip().upper().split())
    if not cleaned:
        return default
    compact = cleaned.replace("-", "").replace(" ", "")
    if compact in INCOTERM_ALIASES:
        return INCOTERM_ALIASES[compact]
    return INCOTERM_ALIASES.get(cleaned, cleaned)


def is_insurance_included(incoterm: Optional[str]) -> bool:
    """Return True when cargo insurance is included in the contract price (CIF, CIP only)."""
    return normalize_incoterm(incoterm) in INSURANCE_INCLUDED_INCOTERMS

# Common representations of a blank or unstated freight section on a Bill of Lading
_BLANK_FREIGHT_TERMS: Set[str] = {
    "",
    "—",
    "-",
    "--",
    "---",
    "BLANK",
    "NONE",
    "NULL",
    "N/A",
    "NOT SPECIFIED",
    "NOT DECLARED",
    "UNDEFINED",
    "EMPTY",
    "AS ARRANGED",  # Sometimes used as non-declaration, but strictly blank check focuses on unstated
}


def blank_freight_with_importer_pays(
    incoterm: Optional[str],
    freight_term: Optional[str],
) -> bool:
    """
    Determines if a shipment has an incoterm requiring the importer to pay freight
    (e.g., EXW, FOB, FCA, FAS) while the Bill of Lading freight term is left blank.

    Returns:
        True: If incoterm is in IMPORTER_PAYS_FREIGHT and freight_term is blank/None/empty.
        False: If incoterm is not in IMPORTER_PAYS_FREIGHT, or if freight_term is explicitly
               provided (such as COLLECT or PREPAID).
    """
    if not incoterm:
        return False

    inco = normalize_incoterm(incoterm)
    if inco not in IMPORTER_PAYS_FREIGHT:
        return False

    if freight_term is None:
        return True

    ft = str(freight_term).strip().upper()
    if not ft:
        return True

    if ft in _BLANK_FREIGHT_TERMS:
        return True

    return False
