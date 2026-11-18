"""
Incoterms & Freight Rules Utilities
Modules / Common / incoterm_freight_rules.py
"""

from __future__ import annotations

from typing import Optional, Set

# Incoterms where the buyer/importer is responsible for ocean/main freight
IMPORTER_PAYS_FREIGHT: Set[str] = {"EXW", "FCA", "FAS", "FOB"}

# Incoterms where the seller/exporter includes freight in the commercial price
EXPORTER_PAYS_FREIGHT: Set[str] = {"CIF", "CFR", "CPT", "CIP", "DDP", "DAP"}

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

    inco = str(incoterm).strip().upper()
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
