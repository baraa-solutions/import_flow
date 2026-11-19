"""
EXW / Buyer-Pays-Freight Validation Rules
Modules / Smart Document Upload / exw_freight_rules.py

Validates that shipments with Incoterms requiring the importer to pay freight
(EXW, FCA, FAS, FOB) do not have a blank freight section on the Bill of Lading
without a corresponding registered freight invoice.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from modules.common.incoterm_freight_rules import (
    IMPORTER_PAYS_FREIGHT,
    blank_freight_with_importer_pays,
)


def check_blank_freight(
    incoterm: Optional[str],
    freight_term: Optional[str],
    has_freight_invoice: bool = False,
) -> Optional[Dict[str, Any]]:
    """
    Checks if a shipment with an incoterm placing freight responsibility on the importer
    has a blank freight section on the Bill of Lading while no freight invoice is recorded.

    Args:
        incoterm: The commercial incoterm (e.g. 'EXW', 'FOB', 'CIF').
        freight_term: Freight payment term on the B/L (e.g. 'FREIGHT COLLECT', 'PREPAID', None, '').
        has_freight_invoice: True if an actual freight invoice is already registered in the system.

    Returns:
        Dict describing finding 'XCHK_EXW_FREIGHT_BLANK' if violation detected; None if compliant.
    """
    if has_freight_invoice:
        return None

    if not blank_freight_with_importer_pays(incoterm, freight_term):
        return None

    inco = str(incoterm).strip().upper() if incoterm else ""

    return {
        "code": "XCHK_EXW_FREIGHT_BLANK",
        "severity": "warning",
        "params": {"incoterm": inco},
        "message_en": (
            f"Incoterm is {inco} (buyer pays freight) but B/L freight section is blank "
            "and no freight invoice is registered"
        ),
        "message_ar": (
            f"شرط التعاقد {inco} يستوجب سداد المشتري للنولون ولكن خانة النولون بالبوليصة "
            "فارغة ولم تسجل فاتورة شحن"
        ),
    }
