"""
Packing List Extractor
Extracts structured packing list numbers, supplier, consignee, ACID, Tax ID,
package counts, pallets, gross/net weights, dimensions, CBM, and line items.
"""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, List

from modules.smart_document_upload.extractors.base_extractor import BaseExtractor
from modules.import_documentation.document_tables import read_document_tables

logger = logging.getLogger(__name__)



class PackingListExtractor(BaseExtractor):
    """Read packing and weight lists independently of the issuing party."""

    def required_fields(self) -> List[str]:
        return ["packing_list_number", "total_gross_weight_kg", "total_packages"]

    def extract(self, raw_text: str, spatial_boxes: dict) -> Dict[str, Any]:
        text = (raw_text or "").replace("\r", "\n")

        tables = read_document_tables(text)
        try:
            from modules.import_documentation.ai_document_parser import extract_packing_list_data
            parsed = extract_packing_list_data(text, tables=tables)
        except Exception:
            logger.exception("Could not parse packing fields")
            parsed = {"requires_review": True, "extraction_warning": "Document extraction failed"}
        if tables.kinds:
            text = tables.outside

        # 2. Extract or supplement fields with robust regex fallbacks
        packing_list_number = parsed.get("packing_list_number") or self.find_first([
            r"(?:PACKING\s*N[º°o]\.?|PACKING\s*SLIP\s*Nr\.?|PACKING\s*LIST\s*N[º°o]?\.?|PACKING\s*LIST\s*NO\.?|PACKING\s*LIST\s*#|DOC(?:UMENT)?\s*NO\.?|DELIVERY\s*NOTE\s*NO\.?)[:\s]*([^\n\r]{3,35})",
            r"(?:Packing\s+List)[:\s#]*([A-Z0-9\-_]{4,30})",
            r"(?:Document\s+No\.?|Doc\s+No\.?|Document\s+Nr\.?)[:\s]*([A-Z0-9/\-]{3,30})",
            r"\bNr\.\s*([A-Z0-9\-_]{5,25})\b",
        ], text)
        if packing_list_number:
            packing_list_number = re.sub(r"\s+(?:Date|Milan|PO|August|Load\s*ID).*$", "", str(packing_list_number), flags=re.I).strip()

        # 19-digit Egyptian ACID
        acid_number = parsed.get("acid_number") or self.find_first([
            r"(?:ACID|ACI\s+NO|ADVANCE\s+CARGO\s+INFO|ACID:\s*|ACID\s+#)[:\s#,-]*([0-9a-zA-Z]{19})",
            r"\b(\d{19})\b",
        ], text)
        if acid_number:
            acid_number = re.sub(r"[^0-9]", "", str(acid_number))
            if len(acid_number) != 19:
                acid_number = parsed.get("acid_number")

        # Importer Tax ID (9 digits)
        importer_tax_id = parsed.get("importer_tax_id")
        if not importer_tax_id:
            m_tax = re.search(r"(?:TAX\s*ID|VAT\s*NO|TAX\s*NO|REGISTRATION\s*NO)[:\s]*(\d{3}[-\s]?\d{3}[-\s]?\d{3})\b", text, re.I)
            if m_tax:
                importer_tax_id = re.sub(r"[-\s]", "", m_tax.group(1).strip())
            elif acid_number and len(str(acid_number)) == 19:
                importer_tax_id = str(acid_number)[:9]

        supplier_name = parsed.get("supplier_name") or parsed.get("shipper") or self.find_first([
            r"(?:SHIPPER|EXPORTER|SUPPLIER)[:\s]*([^\n\r]+)",
        ], text)

        consignee_name = parsed.get("consignee_name") or parsed.get("importer_name") or self.find_first([
            r"(?:CONSIGNEE|IMPORTER|BUYER|CUSTOMER)[:\s]*([^\n\r]+)",
        ], text)

        date_val = parsed.get("date")

        total_packages = parsed.get("total_packages", parsed.get("packages_count"))
        pallets_count = parsed.get("pallets_count")
        total_gross_weight = parsed.get("total_gross_weight_kg")
        total_net_weight = parsed.get("total_net_weight_kg")
        total_cbm = parsed.get("total_cbm")

        items = parsed.get("items", [])
        pallets = parsed.get("pallets", [])

        # Extract color/variant breakdowns if present beneath line items
        try:
            from modules.import_documentation.packing_variants_service import (
                extract_variant_rows_from_text,
            )
            variants = extract_variant_rows_from_text(text)
            if variants:
                codes = [v["variant_code"] for v in variants]
                marker = re.search(r"(?im)^[ \t]*(?:colou?r\s+numbers?|variants?|breakdown)\s*:?\s*$", text)
                preceding = text[:marker.start()].strip().splitlines() if marker else []
                if (not tables.kinds and preceding and [row.get("item_code") for row in items] == codes
                        and re.search(r"\b(?:size|thickness|dimensions|model)\b", preceding[-1], re.I)):
                    # One printed product description followed by variants, not three parent items.
                    items = [{
                        "description": preceding[-1].strip(),
                        "quantity": sum(v["pcs"] for v in variants),
                        "packages_count": sum(v["cartons"] for v in variants),
                        "variants": variants,
                    }]
                elif len(items) == 1 and items[0].get("item_code") not in codes:
                    items[0]["variants"] = variants
                else:
                    # Preserve the evidence without attributing it to a guessed item.
                    parsed["requires_review"] = True
                    parsed.setdefault("extraction_warnings", []).append({
                        "code": "UNASSIGNED_PACKING_VARIANTS", "variants": variants,
                    })
        except (ValueError, TypeError, KeyError):
            parsed["requires_review"] = True
            parsed.setdefault("extraction_warnings", []).append({"code": "UNRESOLVED_VARIANTS"})
        if not items:
            parsed["requires_review"] = True
            parsed.setdefault("extraction_warnings", []).append({"code": "INCOMPLETE_PACKING_LINES"})

        return {
            "document_type": "Packing and Weight List",
            "packing_list_number": packing_list_number,
            "date": date_val,
            "acid_number": acid_number,
            "importer_tax_id": importer_tax_id,
            "supplier_name": supplier_name,
            "shipper_name": supplier_name,
            "consignee_name": consignee_name,
            "importer_name": consignee_name,
            "order_number": parsed.get("order_number"),
            "po_number": parsed.get("po_number"),
            "sales_order": parsed.get("sales_order"),
            "load_id": parsed.get("load_id"),
            "terms_of_delivery": parsed.get("terms_of_delivery"),
            "incoterm": parsed.get("incoterm"),
            "total_packages": total_packages,
            "packages_count": total_packages,
            "pallets_count": pallets_count,
            "total_gross_weight_kg": total_gross_weight,
            "total_net_weight_kg": total_net_weight,
            "pallet_gross_weight_kg": parsed.get("pallet_gross_weight_kg"),
            "total_cbm": total_cbm,
            "loading_volume_cbm": parsed.get("loading_volume_cbm"),
            "pallet_cbm": parsed.get("pallet_cbm"),
            "items": items,
            "items_count": len(items),
            "pallets": pallets,
            "pallets_manifest_count": len(pallets),
            **{key: parsed[key] for key in ("requires_review", "extraction_warnings", "number_format_ambiguous", "ambiguous_numbers") if key in parsed},
            **({"extraction_warning": parsed["extraction_warning"]} if "extraction_warning" in parsed else {}),
        }
