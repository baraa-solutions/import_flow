"""
Commercial Invoice Extractor
Extracts structured header fields, financial totals, and itemized line items
from Commercial Invoices (PDF, Excel, Word, or plain text) for ImportFlow ERP.
"""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, List

from modules.smart_document_upload.extractors.base_extractor import BaseExtractor
from modules.import_documentation.ai_parser_core import _parse_flexible_number, detect_document_number_format
from modules.import_documentation.document_tables import read_document_tables

logger = logging.getLogger(__name__)



class CommercialInvoiceExtractor(BaseExtractor):
    """
    Enhanced Commercial Invoice Extractor.
    Extracts 19-digit ACID, Importer Tax ID, Exporter ID, Incoterms, Currency,
    Financial totals (FOB, Freight, Insurance, CIF), and line items.
    """

    def required_fields(self) -> List[str]:
        return ["invoice_number", "invoice_value", "currency"]

    def extract(self, raw_text: str, spatial_boxes: dict) -> Dict[str, Any]:
        text = (raw_text or "").replace("\r", "\n")

        tables = read_document_tables(text)
        try:
            from modules.import_documentation.ai_document_parser import extract_commercial_invoice_data
            parsed = extract_commercial_invoice_data(text, tables=tables)
        except Exception:
            logger.exception("Could not parse invoice fields")
            parsed = {"requires_review": True, "extraction_warning": "Document extraction failed"}
        if tables.kinds:
            text = tables.outside

        # 2. Extract or supplement fields with robust regex fallbacks
        invoice_number = parsed.get("invoice_number") or self.find_first([
            r"(?:رقم\s*الفاتورة|رقم\s*فاتورة)[: \t]*([A-Za-z0-9/\-]+(?:[ \t](?!(?:Date|Page|ACID|Currency|Terms|PO|Ref|Tax|VAT|Customer|Buyer|Seller|Shipper|Exporter|Importer|Tel|Fax|Order|Due|Status|Proforma|Draft|Final|Amount|Total)\b)[A-Za-z0-9/\-]+\b(?![ \t]*:))?)",
            r"(?:Invoice\s+No\.?|Invoice\s+#|INV\s*#|INV\s+NO)[: \t]*([A-Z0-9/\-]{3,30})",
            r"(?:Commercial\s+Invoice)[: \t#]+(?=[A-Z0-9/-]*\d)([A-Z0-9/\-]{3,30})",
            r"Invoice\s*:\s*([A-Z0-9/\-]{3,30})",
        ], text)
        if invoice_number:
            invoice_number = invoice_number.strip().rstrip('.')

        invoice_date = parsed.get("invoice_date") or self.find_first([
            r"(?:تاريخ\s*الفاتورة|تاريخ\s*الإصدار|تاريخ)[:\s]+(\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4})",
            r"(?:Invoice\s+Date|Date\s+of\s+Issue|Issue\s+Date|Date)[:\s]+(\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4})",
            r"(?:Date)[:\s]+(\d{4}[-/.]\d{2}[-/.]\d{2})",
        ], text)

        # 19-digit ACID Number
        acid_number = parsed.get("acid_number") or self.find_first([
            r"(?:ACID|ACI\s+NO|ADVANCE\s+CARGO\s+INFO|ACID:\s*|ACID\s+#|رقم\s*التسجيل\s*المسبق|رقم\s*الاسيد|رقم\s*الإسيد)[:\s#,-]*([0-9a-zA-Z]{19})",
            r"\b(\d{19})\b",
        ], text)
        if acid_number:
            acid_number = re.sub(r"[^0-9]", "", str(acid_number))
            if len(acid_number) != 19:
                acid_number = parsed.get("acid_number")

        importer_tax_id = parsed.get("importer_tax_id") or self.find_first([
            r"(?:الرقم\s*الضريبي(?:\s*للمستورد)?|البطاقة\s*الضريبية|السجل\s*الضريبي|IMPORTER\s+TAX\s+ID|TAX\s+ID|VAT\s+ID|TAX\s+REG|EGYPTIAN\s+TAX\s+REG)(?:\s*\([^\)]*\))?[:\s#]*(\d{3}[-\s]?\d{3}[-\s]?\d{3}|\d{9})",
        ], text)
        if importer_tax_id:
            importer_tax_id = re.sub(r"[\s-]", "", str(importer_tax_id))

        exporter_registration_no = parsed.get("exporter_registration_no") or self.find_first([
            r"(?:EXPORTER\s+REGISTRATION\s+NO|EXPORTER\s+ID|VAT\s+NO|P\.IVA|رقم\s*تسجيل\s*المصدر)[:\s#]+([A-Z0-9/_-]+)",
        ], text)

        supplier_name = parsed.get("supplier_name") or parsed.get("shipper") or self.find_first([
            r"(?:المُصدِّر\s*(?:\(البائع\))?|البائع|المصدر|المورد)[:\s]+(?:شركة\s+)?([^\n|,]{3,60}?)(?:\n|,|\||\()",
            r"(?:Seller|Supplier|Exporter|From|Beneficiary)[:\s]+([A-Za-z0-9\s&,.'-]{3,60}?)(?:\n|,|\|)",
            r"(?:Shipper)[:\s]+([A-Za-z0-9\s&,.'-]{3,60}?)(?:\n|,|\|)",
        ], text)

        importer_name = parsed.get("importer_name") or parsed.get("consignee") or self.find_first([
            r"(?:المستورد\s*(?:\(المشتري\))?|المشتري|المستورد)[:\s]+(?:شركة\s+)?([^\n|,]{3,60}?)(?:\n|,|\||\()",
            r"(?:Buyer|Importer|Consignee|Bill\s+To)[:\s]+([A-Za-z0-9\s&,.'-]{3,60}?)(?:\n|,|\|)",
            r"(?m)^[ \t]*To[ \t]*:[ \t]*([A-Za-z0-9\s&,.'-]{3,60}?)(?:\n|,|\|)",
        ], text)

        origin_country = parsed.get("origin_country") or self.find_first([
            r"(?:بلد\s*المنشأ|المنشأ)[:\s]+([^\n|,.(]{2,40}?)(?:\n|,|\||\.|\()",
            r"(?:Country\s+of\s+Origin|Origin)[:\s]+([A-Za-z\s]{3,40}?)(?:\n|,|\|)",
            r"(?:Made\s+in)[:\s]+([A-Za-z\s]{3,30})",
        ], text)

        loading_port = parsed.get("loading_port") or self.find_first([
            r"(?:Port\s+of\s+Loading|POL|Departure\s+Port|ميناء\s*الشحن)[:\s]+([A-Za-z\s,]{3,50}?)(?:\n|,|\|)",
        ], text)

        discharge_port = parsed.get("discharge_port") or self.find_first([
            r"(?:Port\s+of\s+Discharge|POD|Destination\s+Port|ميناء\s*الوصول|ميناء\s*التفريغ)[:\s]+([A-Za-z\s,]{3,50}?)(?:\n|,|\|)",
        ], text)

        incoterms = parsed.get("incoterms") or parsed.get("incoterm") or self.normalize_incoterms(text)
        has_multi_curr_warn = any(
            isinstance(w, dict) and w.get("code") == "MULTIPLE_CURRENCIES"
            for w in (parsed.get("extraction_warnings") or [])
        )
        currency = parsed.get("currency")
        if not currency and not has_multi_curr_warn:
            currency = self.normalize_currency(raw_text if tables.kinds else text)

        doc_format = detect_document_number_format(raw_text or "")

        def _find_flexible_float(patterns: List[str], src: str) -> float | None:
            for pat in patterns:
                m_val = re.search(pat, src, re.IGNORECASE)
                if m_val:
                    raw_num = m_val.group(1).strip()
                    val = _parse_flexible_number(raw_num, doc_format=doc_format)
                    if val is not None:
                        return val
            return None

        invoice_value = parsed.get("invoice_value")
        if invoice_value is None:
            invoice_value = parsed.get("total_amount")
        if invoice_value is None:
            invoice_value = _find_flexible_float([
                r"(?:القيمة\s*الإجمالية(?:\s*للفاتورة)?|إجمالي\s*الفاتورة|الإجمالي|المبلغ\s*الإجمالي)[:\s]+(?:[A-Z]{3}\s*)?([0-9.,]+)",
                r"(?:Total\s+Amount|Grand\s+Total|Invoice\s+Total|Total\s+Value|Total)[:\s]+(?:[A-Z]{3}\s*)?([0-9.,]+)",
                r"(?:Amount\s+Due)[:\s]+(?:[A-Z]{3}\s*)?([0-9.,]+)",
            ], text)

        freight_amount = parsed.get("freight_amount") or _find_flexible_float([
            r"(?:Freight\s+Amount|Ocean\s+Freight|Freight\s+Charge|نولون\s*الشحن)[:\s]+(?:[A-Z]{3}\s*)?([0-9.,]+)",
        ], text)

        insurance_amount = parsed.get("insurance_amount") or _find_flexible_float([
            r"(?:Insurance\s+Amount|Insurance\s+Fee|مبلغ\s*التأمين)[:\s]+(?:[A-Z]{3}\s*)?([0-9.,]+)",
        ], text)

        # 3. Line Items Extraction
        items = parsed.get("items") or []
        ambiguous_numbers: List[str] = list(parsed.get("ambiguous_numbers") or [])
        if not items and not tables.kinds:
            items = self._fallback_extract_line_items(text, doc_format=doc_format, ambiguities=ambiguous_numbers)

        # 4. Total Gross and Net Weight if specified on invoice
        total_gross_weight_kg = parsed.get("total_gross_weight_kg") or _find_flexible_float([
            r"(?:الوزن\s*(?:الإجمالي[/\s]*القائم|القائم|الإجمالي))(?:\s*\([^\)]*\))?(?:\s*kgs?|\s*kg)?[:\s]+([0-9.,]+)",
            r"(?:Total\s+Gross\s+Weight|Gross\s+Weight|G\.W\.)(?:\s*\([^\)]*\))?[:\s]+([0-9.,]+)\s*(?:KGS?|KG)?",
        ], text)

        total_net_weight_kg = parsed.get("total_net_weight_kg") or _find_flexible_float([
            r"(?:الوزن\s*الصافي)(?:\s*\([^\)]*\))?(?:\s*kgs?|\s*kg)?[:\s]+([0-9.,]+)",
            r"(?:Total\s+Net\s+Weight|Net\s+Weight|N\.W\.)(?:\s*\([^\)]*\))?[:\s]+([0-9.,]+)\s*(?:KGS?|KG)?",
        ], text)

        result: Dict[str, Any] = {
            "invoice_number": invoice_number,
            "invoice_date": invoice_date,
            "acid_number": acid_number,
            "importer_tax_id": importer_tax_id,
            "exporter_registration_no": exporter_registration_no,
            "supplier_name": supplier_name.strip() if supplier_name else None,
            "importer_name": importer_name.strip() if importer_name else None,
            "origin_country": origin_country.strip() if origin_country else None,
            "loading_port": loading_port.strip() if loading_port else None,
            "discharge_port": discharge_port.strip() if discharge_port else None,
            "incoterms": incoterms,
            "currency": currency,
            "invoice_value": parsed.get("total_amount", invoice_value),
            "subtotal": parsed.get("subtotal"),
            **{key: parsed[key] for key in (
                "advance_deducted_amount", "amount_is_net_after_advance", "origin_tax_amount"
            ) if key in parsed},
            "freight_amount": freight_amount,
            "insurance_amount": insurance_amount,
            "total_gross_weight_kg": total_gross_weight_kg,
            "total_net_weight_kg": total_net_weight_kg,
            "total_cbm": parsed.get("total_cbm") if parsed.get("total_cbm") is not None else parsed.get("gross_volume_cbm"),
            "total_packages": (
                parsed.get("total_packages")
                if parsed.get("total_packages") is not None
                else parsed.get("qty_pkg")
                if parsed.get("qty_pkg") is not None
                else parsed.get("packages_count")
            ),
            "payment_terms": parsed.get("payment_terms") or self.find_first([
                r"(?:شروط\s*الدفع|طريقة\s*الدفع)[:\s]+([^\n\r(]{3,60})",
                r"(?:Payment\s+Terms?|Terms\s+of\s+Payment)[:\s]+([^\n]{3,60})",
            ], text),
            "items": items,
            "items_count": len(items),
        }
        if "extraction_warning" in parsed:
            result["extraction_warning"] = parsed["extraction_warning"]

        for key in ("requires_review", "extraction_warnings", "number_format_ambiguous", "ambiguous_numbers"):
            if key in parsed:
                result[key] = parsed[key]
        if ambiguous_numbers:
            result["ambiguous_numbers"] = sorted(set(ambiguous_numbers))
            result["number_format_ambiguous"] = True
            result["requires_review"] = True
            warns = list(result.get("extraction_warnings") or [])
            if not any(isinstance(w, dict) and w.get("code") == "NUMBER_FORMAT_AMBIGUOUS" for w in warns):
                warns.append({
                    "code": "NUMBER_FORMAT_AMBIGUOUS",
                    "values": result["ambiguous_numbers"],
                    "message": f"Ambiguous number format detected ({', '.join(result['ambiguous_numbers'][:5])}). Manual review required.",
                })
            result["extraction_warnings"] = warns
        if not items or any(i.get("quantity") is None or (
            i.get("total_price") is None and i.get("unit_price") is None
        ) for i in items):
            result["requires_review"] = True
            result.setdefault("extraction_warnings", []).append({"code": "INCOMPLETE_INVOICE_LINES"})
        return result

    def _fallback_extract_line_items(
        self,
        text: str,
        doc_format: str = "AMBIGUOUS",
        ambiguities: List[str] | None = None,
    ) -> List[Dict[str, Any]]:
        """Extract item rows if main parser returns empty items list (no invented defaults)."""
        items: List[Dict[str, Any]] = []
        amb_list = ambiguities if ambiguities is not None else []

        def _parse_num(val_str: str | None):
            if not val_str:
                return None
            return _parse_flexible_number(val_str, doc_format=doc_format, ambiguities=amb_list)

        # Check labeled items first
        labeled_matches = list(re.finditer(r'(?:كود\s*الصنف|Item\s*(?:Code|No|Number))[:\s]*([^\n\r.]+)', text, re.IGNORECASE))
        if labeled_matches:
            for idx, m in enumerate(labeled_matches):
                start = m.start()
                end = labeled_matches[idx + 1].start() if idx + 1 < len(labeled_matches) else len(text)
                block = text[start:end]
                code = m.group(1).strip().rstrip('.')

                m_desc = re.search(r'(?:الوصف|Description)[:\s]+([^\n\r]+)', block, re.IGNORECASE)
                desc = m_desc.group(1).strip().rstrip('.') if m_desc else None

                m_hs = re.search(r'(?:البند\s*الجمركي|HS\s*Code)(?:\s*\([^\)]*\))?[:\s]*([0-9]{4,10})', block, re.IGNORECASE)
                hs = m_hs.group(1).strip() if m_hs else None

                m_qty = re.search(r'(?:الكمية|Quantity|Qty)[:\s]*([0-9.,]+)', block, re.IGNORECASE)
                qty = _parse_num(m_qty.group(1)) if m_qty else None

                m_uom = re.search(
                    r'(?:(?<!سعر\s)الوحدة|\b(?:UOM|Unit(?:\s+of\s+Measure)?)\b)(?![ \t]+(?:Price|Cost|Value|Weight|Total|Amount|Rate|Size|Type|Code|Number|No\b|Qty|Quantity|Desc|Description|Date|Measure|Tax|Discount))[: \t]+([A-Za-z]{1,10})\b',
                    block,
                    re.IGNORECASE,
                )
                uom = m_uom.group(1).upper() if m_uom else None
                if uom in {
                    "PRICE", "COST", "VALUE", "WEIGHT", "TOTAL", "AMOUNT",
                    "RATE", "QTY", "QUANTITY", "CODE", "NUMBER", "DESC",
                    "DESCRIPTION", "DATE", "MEASURE", "OF", "NET", "GROSS",
                    "HS", "TAX", "DISCOUNT", "CURRENCY",
                }:
                    uom = None

                m_price = re.search(r'(?:سعر\s*الوحدة|Unit\s*Price)[:\s]*[$€£]?\s*([0-9.,]+)', block, re.IGNORECASE)
                price = _parse_num(m_price.group(1)) if m_price else None

                m_tot = re.search(r'(?:الإجمالي\s*للبند|Total\s*Price|Line\s*Total|الإجمالي)[:\s]*[$€£]?\s*([0-9.,]+)', block, re.IGNORECASE)
                tot = _parse_num(m_tot.group(1)) if m_tot else None

                m_nw = re.search(r'(?:الوزن\s*الصافي|Net\s*Weight)(?:\s*\([^\)]*\))?[:\s]*([0-9.,]+)', block, re.IGNORECASE)
                nw = _parse_num(m_nw.group(1)) if m_nw else None

                m_gw = re.search(r'(?:الوزن\s*(?:الإجمالي[/\s]*القائم|القائم)|Gross\s*Weight)(?:\s*\([^\)]*\))?[:\s]*([0-9.,]+)', block, re.IGNORECASE)
                gw = _parse_num(m_gw.group(1)) if m_gw else None

                items.append({
                    "item_code": code,
                    "description": desc,
                    "hs_code": hs,
                    "quantity": qty,
                    "unit_of_measure": uom,
                    "unit_price": price,
                    "total_price": tot,
                    "gross_weight_kg": gw,
                    "net_weight_kg": nw,
                })
        # Generic lines have already passed through the shared parser. Re-parsing rejected
        # rows here used to turn invoice dates, bank references and charges into products.
        return items
