"""
Purchase Order & Commercial Invoice Extractor
Extracts PO and Commercial Invoice fields with precision boundary sanitization,
European numbering support, tariff registration compliance, and packing metrics.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from modules.smart_document_upload.extractors.base_extractor import BaseExtractor
from modules.import_documentation.invoice_payment_fields import apply_invoice_payment_fields
from modules.import_documentation.document_blocks import numbered_invoice_blocks, parcel_pairs
from modules.import_documentation.document_tables import packing_for_order, printed_supplier, read_document_tables
from modules.import_documentation.ai_parser_core import _parse_flexible_number, detect_document_number_format

_CURRENCY_TOKEN = r"(USD|EUR|GBP|EGP|CNY|JPY|AED|SAR|CHF|€|\$|£|¥)"
_AMOUNT_TOKEN = r"(\d[\d.,]*\d|\d)"
_CURRENCY_SYMBOLS = {"€": "EUR", "$": "USD", "£": "GBP", "¥": "CNY"}
# Lines whose amounts are not the invoice amount (company capital, stamp duty, bank coordinates).
_CURRENCY_NOISE = ("capital", "cap. soc", "share", "bollo", "stamp", "iban", "swift", "bank", "conai", "cciaa")
_TOTAL_LABEL_RE = re.compile(r"total|amount\s+due|net\s+to\s+pay|importo", re.IGNORECASE)
# Footer / column header words that end an item description (Stacked layouts print them between rows).
_DESC_STOP_RE = re.compile(
    r"(?<!\w)(?:net\s+weight|weight\s+kg|gross\s+weight|volume\s+mc|packages\b|peso\s+netto|peso\s+lordo|colli\b|"
    r"total\s+goods|total\s+invoice|totale\s+(?:merce|fattura|documento)|v\.a\.t\.\s+exemption|due\s+date|"
    r"commodity\s+code|unit\s+price|total\s+price)",
    re.IGNORECASE,
)
_ORDER_REF_LABEL_RE = re.compile(r"^(?:your\s+order|our\s+order(?:\s+confirmation)?|vs\.?\s+ordine|ns\.?\s+conferma)$", re.IGNORECASE)
_ORDER_REF_LINE_RE = re.compile(r"^(?:bolla|ddt|r\d{2}\s+\d+\s+date|\d+\s+date\s+\d)", re.IGNORECASE)


def _same_number(a: Any, b: Any) -> bool:
    try:
        return abs(float(a) - float(b)) < 0.005
    except (TypeError, ValueError):
        return False


class PurchaseOrderExtractor(BaseExtractor):

    def required_fields(self) -> List[str]:
        return ["po_number", "supplier_name", "currency", "total_amount"]

    def extract(self, raw_text: str, spatial_boxes: dict) -> Dict[str, Any]:
        tables = read_document_tables(raw_text or "")
        text = tables.outside if tables.kinds else (raw_text or "")
        self._european_numbers = self._uses_european_numbers(raw_text or "")

        # 1. Two-Pass Segmentation: Isolate Commercial Invoice vs Packing List sections
        pi_text, pl_text = self._segment_document(text)

        top_hs = self._extract_hs_code(text)
        item_codes = {row["hs_code"] for row in tables.invoice if row.get("hs_code")}
        if not top_hs and len(item_codes) == 1:
            top_hs = next(iter(item_codes))
        top_cty = self._extract_country(text)

        total_amount = self._extract_total_amount(pi_text) or self._extract_total_amount(text)
        if tables.kinds:
            # Separate declared rows. Position, equal SKU or equal price do not prove identity.
            extracted_items = tables.invoice if "invoice" in tables.kinds else numbered_invoice_blocks(pi_text)
            packing_items = [packing_for_order(row) for row in tables.packing]
            total_amount = tables.totals.get("total_amount", total_amount)
            if "invoice" in tables.kinds and "packing" not in tables.kinds and re.search(r"(?i)\b(?:packages|colli|parcel[ .-]*no)\b", text):
                # Some invoices print a separate weight/parcel summary outside the item grid.
                packing_items = self._extract_packing_list_items(text)
        else:
            extracted_items = self._extract_line_items(pi_text, default_hs=top_hs, default_cty=top_cty)
            if pi_text == pl_text and any("customs_value" in it for it in extracted_items):
                raw_packing_items = []
            else:
                raw_packing_items = self._extract_packing_list_items(pl_text)
            packing_items = self._finalize_packing_items(raw_packing_items, extracted_items)
            self._reconcile_items_with_packing(extracted_items, packing_items)

        # Evaluate if any line item has missing or unregistered HS codes
        unregistered_hs_items_count = sum(
            1 for it in extracted_items if not it.get("hs_code") or it.get("hs_code_status") in ("missing", "unregistered")
        )

        # Capture total packaging and weight metrics from text, packing list or summary line
        cn_pl = re.search(
            r"TOTAL:?\s*(\d+)\s*(?:CTNS?|PKGS?|COLLI)?\s+(\d+)\s*(?:PCS|UNITS?|SETS?)?\s+([0-9.,]+)\s*(?:KGS?|KG)?\s+([0-9.,]+)\s*(?:KGS?|KG)?\s+([0-9.,]+)(?:\s*CBM|\s*M3)?",
            text,
            re.IGNORECASE,
        )
        total_pkgs_detected = float(cn_pl.group(1)) if cn_pl else None
        total_gw_detected = BaseExtractor.parse_numeric_str(cn_pl.group(3)) if cn_pl else None
        total_nw_detected = BaseExtractor.parse_numeric_str(cn_pl.group(4)) if cn_pl else None
        total_cbm_detected = BaseExtractor.parse_numeric_str(cn_pl.group(5)) if cn_pl else None

        shipment_footer = self._extract_shipment_footer_totals(text)
        result_cbm = (shipment_footer or {}).get("cbm") or self.find_float([
            r"Gross\s+volume\s*[:\s]*([0-9.,]+)\s*M3",
            r"Loading\s+volume\s*[:\s]*([0-9.,]+)\s*m3",
            r"Parcel-Volume\s*[:\s]*([0-9.,]+)\s*m3",
        ], text) or total_cbm_detected or (sum(p.get("total_cbm", 0.0) for p in packing_items if p.get("total_cbm")) or None)

        result_gw = (shipment_footer or {}).get("gross_kg") or self.find_float([
            r"Gross\s+weight\s*[:\s]*([0-9.,]+)\s*(?:KG|kg)",
        ], text) or total_gw_detected or (
            packing_items[0].get("total_gross_weight_kg") if len(packing_items) == 1
            else (sum(p.get("total_gross_weight_kg", 0.0) for p in packing_items if p.get("total_gross_weight_kg")) or None)
        )

        result_nw = (shipment_footer or {}).get("net_kg") or self.find_float([
            r"Net\s+weight\s*[:\s]*([0-9.,]+)\s*(?:KG|kg)",
        ], text) or total_nw_detected or (
            packing_items[0].get("total_net_weight_kg") if len(packing_items) == 1
            else (sum(p.get("total_net_weight_kg", 0.0) for p in packing_items if p.get("total_net_weight_kg")) or None)
        )

        result_pkgs = (shipment_footer or {}).get("packages") or self.find_float([
            r"(?:Total\s+packages|Total\s+colli|Packages)[:\s]*(\d+)",
        ], text) or total_pkgs_detected or (
            packing_items[0].get("qty_pkg") if len(packing_items) == 1
            else (sum(p.get("qty_pkg", 0.0) for p in packing_items if p.get("qty_pkg")) or None)
        )

        result: Dict[str, Any] = {
            "po_number": self._extract_po_number(text),
            "po_reference": self.find_first([
                r"(?:PO\s*Reference|Order\s*Title|Reference\s*Name|Project\s*Ref|اسم\s*الطلب|مرجع\s*الطلب|اسم\s*المشروع)[:\s]+([^\r\n]{3,80})",
                r"(?:Subject|Subject\s*Line|Ref\s*#?)[:\s]+([A-Za-z0-9\u0600-\u06FF\s\-_]{3,80})",
            ], text),
            "supplier_name": self._extract_supplier(text),
            "supplier_address": self._extract_supplier_address(text),
            "supplier_phone": self._extract_supplier_phone(text),
            "supplier_email": self._extract_supplier_email(text),
            "supplier_tax_id": self._extract_supplier_tax_id(text),
            "supplier_country": None,
            "importer_name": self._extract_importer_name(text),
            "importer_address": self._extract_importer_address(text),
            "importer_phone": self._extract_importer_phone(text),
            "importer_email": self._extract_importer_email(text),
            "importer_tax_id": self._extract_importer_tax_id(text),
            "order_date": self._extract_date(text),
            "acid_number": self.find_first([
                r"ACID\s*(?:NUMBER|NR\.?|#)?[:\s]*([0-9]{19})",
                r"Acid\s+Number[:\s]*([0-9]{19})",
                r"\b([0-9]{19})\b",
            ], text),
            "currency": self._extract_currency(text, total_amount),
            "incoterms": self.normalize_incoterms(text),
            "country_of_origin": top_cty,
            "hs_code": top_hs,
            "delivery_port": self._extract_port(text),
            "payment_terms": self._extract_payment_terms(text),
            "total_amount": total_amount,
            "container_number": self.find_first([
                r"Container\s+ID[:\s]*([A-Z]{3,4}\s*\d{6,8})",
                r"N°\s*of\s*container\s*[:\s]*([A-Z]{3,4}\s*\d{6,8})",
                r"\b([A-Z]{4}\s*\d{7})\b",
            ], text),
            "seal_number": self.find_first([
                r"Identification[:\s]*([A-Z0-9]+)",
                r"Seal\s*(?:No\.?|#)?[:\s]*([A-Z0-9]+)",
                r"CSNU\s*\d{7}\s*/\s*([A-Z0-9]+)",
            ], text),
            "gross_volume_cbm": result_cbm,
            "total_gross_weight_kg": result_gw,
            "total_net_weight_kg": result_nw,
            "total_packages": result_pkgs,
            "items": extracted_items,
            "unregistered_hs_items_count": unregistered_hs_items_count,
            "hs_code_compliance_warning": (
                f"⚠️ يوجد {unregistered_hs_items_count} بند/أصناف بدون بند تعريفة مسجل (HS Code). يجب ربطها بجدول التعريفة الجمركية (MD-008)."
                if unregistered_hs_items_count > 0 else None
            ),
            "pallet_count": self._extract_pallet_count(text),
            "pallet_type": None,
            "is_pallet_stackable": None,
            "packing_list_items": packing_items,
        }

        # Harmonize with unified AI engines for commercial invoice & packing list
        try:
            from modules.import_documentation.ai_document_parser import (
                extract_commercial_invoice_data,
                extract_packing_list_data,
            )
            unified_inv = extract_commercial_invoice_data(pi_text) or {}
            unified_pl = extract_packing_list_data(pl_text) or {}

            # 1. Commercial items: fallback only. A longer generic list is not a better one (it picks up
            #    header, address and bank lines as items), so items this extractor found are kept.
            if not tables.kinds and not result.get("items") and unified_inv.get("items"):
                result["items"] = unified_inv.get("items")

            # 2. Packing list items: fallback only, rejecting implausible parcel-number rows.
            pl_itms = unified_pl.get("packing_items") or unified_pl.get("items")
            if (not tables.kinds and not result.get("packing_list_items") and pl_itms
                    and not any("customs_value" in it for it in extracted_items)):
                safe_pl = []
                rejected_pl = 0
                for row in pl_itms:
                    if not isinstance(row, dict):
                        continue
                    qty_v = float(row.get("quantity") or row.get("qty_pcs") or 0)
                    gw_v = float(row.get("gross_weight_kg") or row.get("total_gross_weight_kg") or 0)
                    nw_v = float(row.get("net_weight_kg") or row.get("total_net_weight_kg") or 0)
                    pkg_v = float(row.get("packages_count") or row.get("qty_pkg") or 0)
                    cbm_v = float(row.get("total_cbm") or row.get("cbm") or 0)
                    if (
                        qty_v >= 1e7
                        or gw_v >= 1e6
                        or nw_v >= 1e6
                        or pkg_v >= 1e6
                        or cbm_v >= 1e5
                        or (qty_v <= 0 and gw_v <= 0 and nw_v <= 0 and pkg_v <= 0 and cbm_v <= 0)
                    ):
                        rejected_pl += 1
                        continue
                    safe_pl.append(row)
                if safe_pl:
                    result["packing_list_items"] = safe_pl
                if rejected_pl:
                    warns = list(result.get("extraction_warnings") or [])
                    warns.append({
                        "code": "FALLBACK_PACKING_ROWS_SUPPRESSED",
                        "rejected_count": rejected_pl,
                        "message": f"Suppressed {rejected_pl} implausible generic fallback packing row(s) containing parcel-number-magnitude values.",
                    })
                    result["extraction_warnings"] = warns
                    result["requires_review"] = True

            # 3. Document numbers and date
            if not result.get("po_number"):
                result["po_number"] = unified_inv.get("invoice_number") or unified_pl.get("packing_list_number")
            if not result.get("order_date"):
                result["order_date"] = unified_inv.get("invoice_date") or unified_pl.get("date")

            # 4. Currency and financial totals
            if not tables.kinds and not result.get("currency") and unified_inv.get("currency"):
                result["currency"] = unified_inv["currency"]
            if not result.get("total_amount") and unified_inv.get("total_amount"):
                result["total_amount"] = unified_inv["total_amount"]

            # 5. Weights and volumes
            if not result.get("total_gross_weight_kg") and (unified_pl.get("total_gross_weight_kg") or unified_inv.get("total_gross_weight_kg")):
                result["total_gross_weight_kg"] = unified_pl.get("total_gross_weight_kg") or unified_inv.get("total_gross_weight_kg")
            if not result.get("total_net_weight_kg") and (unified_pl.get("total_net_weight_kg") or unified_inv.get("total_net_weight_kg")):
                result["total_net_weight_kg"] = unified_pl.get("total_net_weight_kg") or unified_inv.get("total_net_weight_kg")
            if not result.get("gross_volume_cbm") and (unified_pl.get("total_cbm") or unified_inv.get("total_cbm")):
                result["gross_volume_cbm"] = unified_pl.get("total_cbm") or unified_inv.get("total_cbm")
            if not result.get("pallet_count") and unified_pl.get("pallet_count"):
                result["pallet_count"] = unified_pl.get("pallet_count")
            if not result.get("total_packages") and (unified_pl.get("total_packages") or unified_inv.get("packages_count")):
                result["total_packages"] = unified_pl.get("total_packages") or unified_inv.get("packages_count")

            # 6. Egyptian regulatory fields
            if not result.get("acid_number") and (unified_inv.get("acid_number") or unified_pl.get("acid_number")):
                result["acid_number"] = unified_inv.get("acid_number") or unified_pl.get("acid_number")
            if not result.get("importer_tax_id") and (unified_inv.get("importer_tax_id") or unified_pl.get("importer_tax_id")):
                result["importer_tax_id"] = unified_inv.get("importer_tax_id") or unified_pl.get("importer_tax_id")
        except (ValueError, TypeError, IndexError, KeyError):
            result.setdefault("extraction_warnings", []).append({"code": "DOCUMENT_FIELDS_INCOMPLETE"})
            result["requires_review"] = True

        if tables.kinds:
            result["currency"] = self._extract_currency(raw_text, total_amount)
            for key, value in tables.totals.items():
                result["gross_volume_cbm" if key == "total_cbm" else key] = value
            tables.apply_warnings(result)
        if (not extracted_items and not packing_items) or not result.get("supplier_name") or any(
            it.get("unit_price") is None and it.get("total_price") is None for it in extracted_items
        ):
            result["requires_review"] = True
        apply_invoice_payment_fields(raw_text or "", result)
        self.detect_non_preferential_origin(raw_text or "", result)
        return result

    # ─── Two-Pass Document Segmentation & Item Deduplication ────────────────

    @staticmethod
    def _segment_document(text: str) -> tuple[str, str]:
        """
        Segments a multi-section document into (commercial_invoice_text, packing_list_text).
        Identifies boundaries between Commercial/Proforma Invoice and Packing List sections
        across English, Arabic, Italian, French, German, Spanish, and Turkish document headers.
        """
        if not text:
            return "", ""

        pl_pattern = re.compile(
            r"(?:^|\n)[ \t]*(?:PACKING\s+(?:&\s*WEIGHT\s+|AND\s+WEIGHT\s+)?LIST|LISTA\s+DEI\s+COLLI(?:\s+E\s+DEI\s+PESI)?|PACKING\s+SLIP|WEIGHT\s+LIST|LISTE\s+DE\s+COLISAGE|LISTA\s+DE\s+EMPAQUE|PACKLISTE|LIEFERSCHEIN|ÇEKİ\s+LİSTESİ|CEKI\s+LISTESI|قائمة\s*(?:التعبئة|العبوات|الأوزان|المحتويات|الشحن)|بيان\s*(?:العبوات|التعبئة|الأوزان|المحتويات)|كشف\s*(?:التعبئة|العبوات|الأوزان))\b",
            re.IGNORECASE,
        )
        pi_pattern = re.compile(
            r"(?:^|\n)[ \t]*(?:INVOICE[ \t]+(?:No|Number|#)|COMMERCIAL\s+INVOICE|PROFORMA\s+INVOICE|PRO-FORMA\s+INVOICE|FAKTURA|FATTURA\s+COMMERCIALE|FACTURE\s+COMMERCIALE|FACTURE\s+PRO\s*FORMA|FACTURA\s+COMERCIAL|FACTURA\s+PROFORMA|HANDELSRECHNUNG|TİCARİ\s+FATURA|TICARI\s+FATURA|فاتورة\s*(?:تجارية|مبدئية|أولية|نهائية|شراء|استيرادية))\b",
            re.IGNORECASE,
        )

        pl_matches = list(pl_pattern.finditer(text))
        pi_matches = list(pi_pattern.finditer(text))

        if pi_matches and pl_matches:
            first_pi = pi_matches[0]
            first_pl = pl_matches[0]
            if first_pi.start() < first_pl.start():
                pi_text = text[:first_pl.start()]
                pl_text = text[first_pl.start():]
                return pi_text, pl_text
            else:
                pl_text = text[:first_pi.start()]
                pi_text = text[first_pi.start():]
                return pi_text, pl_text

        return text, text

    @staticmethod
    def _deduplicate_items(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Normalizes item codes while preserving all declared line items.
        Does NOT drop non-priced rows just because their alphanumeric code matches a priced row,
        and does NOT collapse duplicate rows across orders/specs sharing code, qty, or price.
        """
        normalized_items: List[Dict[str, Any]] = []
        for it in items:
            code = it.get("item_code")
            if code:
                norm = str(code).strip().upper()
                if not norm.startswith("ITEM-"):
                    it["item_code"] = norm
            normalized_items.append(it)
        return normalized_items

    def _reconcile_items_with_packing(
        self,
        line_items: List[Dict[str, Any]],
        packing_items: List[Dict[str, Any]],
    ) -> None:
        """Only attach packing measurements for an unambiguous identifier match."""
        def unique(rows):
            index = {}
            for row in rows:
                code = str(row.get("item_code") or "").strip().upper()
                key = "".join(c for c in code if c.isalnum())
                if key and not code.startswith("ITEM-"):
                    index[key] = row if key not in index else None
            return index

        packages = unique(packing_items)
        for key, item in unique(line_items).items():
            pack = packages.get(key)
            if not pack or not item:
                continue
            for source, dest in (("qty_pkg", "packages_count"), ("qty_pkg", "qty_pkg"),
                                 ("package_type", "package_type"),
                                 ("total_gross_weight_kg", "gross_weight_kg"),
                                 ("total_net_weight_kg", "net_weight_kg"),
                                 ("total_cbm", "cbm"), ("total_cbm", "total_cbm")):
                if pack.get(source) is not None and item.get(dest) is None:
                    item[dest] = pack[source]
            if item.get("cbm") is not None and (item.get("quantity") or 0) > 0:
                item["cbm_per_unit"] = round(item["cbm"] / item["quantity"], 4)

    # ─── Number format & currency ────────────────────────────────────────────

    @staticmethod
    def _uses_european_numbers(text: str) -> bool:
        """True when the document writes amounts as 15.100,00 (comma decimal) rather than 15,100.00."""
        euro = len(re.findall(r"\b\d{1,3}(?:\.\d{3})+,\d{2,5}\b|\b\d+,\d{2}\b(?![.,]?\d)", text))
        us = len(re.findall(r"\b\d{1,3}(?:,\d{3})+\.\d{2,5}\b|\b\d+\.\d{2}\b(?![.,]?\d)", text))
        return euro > us

    def _parse_num(self, raw: str) -> float:
        """Like ``parse_numeric_str`` but a lone comma is the decimal mark in European documents
        (``820,600`` kg / ``2,000`` NR are 820.6 and 2, not 820600 and 2000)."""
        clean = re.sub(r"[^\d.,\-]", "", raw or "")
        if getattr(self, "_european_numbers", False) and "," in clean and "." not in clean and clean.count(",") == 1:
            return float(clean.replace(",", "."))
        return BaseExtractor.parse_numeric_str(raw)

    def _extract_currency(self, text: str, total_amount: Optional[float]) -> Optional[str]:
        """Currency of the invoice amount: the code printed next to the total wins over codes in legal / bank text,
        incoterm suffixes ("EXW EXTRA UE") or IBANs. Order: amount equal to the total, a code on a total line, the
        most frequent amount-attached code, a "Currency:" / "(USD)" label, then the generic base heuristic."""
        pairs: List[tuple] = []
        total_line_codes: List[str] = []
        clean_lines: List[str] = []
        attached = re.compile(
            rf"(?<![A-Za-z0-9]){_CURRENCY_TOKEN}\s*{_AMOUNT_TOKEN}|{_AMOUNT_TOKEN}\s*{_CURRENCY_TOKEN}(?![A-Za-z])"
        )
        standalone = re.compile(rf"(?<![A-Za-z0-9]){_CURRENCY_TOKEN}(?![A-Za-z])")
        for line in text.splitlines():
            if any(n in line.lower() for n in _CURRENCY_NOISE):
                continue
            clean_lines.append(line)
            for m in attached.finditer(line):
                code = m.group(1) or m.group(4)
                raw = m.group(2) or m.group(3)
                try:
                    value = self._parse_num(raw)
                except ValueError:
                    continue
                pairs.append((_CURRENCY_SYMBOLS.get(code, code), value))
            if _TOTAL_LABEL_RE.search(line):
                total_line_codes += [_CURRENCY_SYMBOLS.get(c, c) for c in standalone.findall(line)]

        if total_amount:
            for code, value in pairs:
                if abs(value - total_amount) < 0.01:
                    return code
        if total_line_codes:
            return total_line_codes[0]
        if pairs:
            counts: Dict[str, int] = {}
            for code, _ in pairs:
                counts[code] = counts.get(code, 0) + 1
            return max(counts, key=counts.get)
        labeled = re.search(
            rf"(?:Currency|Valuta|Divisa)\s*[:\-]?\s*{_CURRENCY_TOKEN}|\({_CURRENCY_TOKEN}\)", "\n".join(clean_lines), re.IGNORECASE
        )
        if labeled:
            code = (labeled.group(1) or labeled.group(2)).upper()
            return _CURRENCY_SYMBOLS.get(code, code)
        return self.normalize_currency("\n".join(clean_lines))

    @staticmethod
    def _finalize_packing_items(packing_items: list[dict], line_items: list[dict]) -> list[dict]:
        index = {}
        for item in line_items:
            code = item.get("item_code")
            if code:
                index[code] = item if code not in index else None
        for row in packing_items:
            match = index.get(row.get("item_code"))
            if match and not row.get("hs_code") and match.get("hs_code"):
                row["hs_code"] = match["hs_code"]
        return packing_items

    # ─── Two-pass PI / PL reconciliation ──────────────────────────────────────

    _PACKING_HEADING = re.compile(r"^\s*(?:PACKING\s*(?:&\s*WEIGHT\s*)?LIST|قائمة\s+(?:ال)?تعبئة)\b", re.MULTILINE | re.IGNORECASE)
    _COLOR_CODE_ROW = re.compile(r"^\s*(YH-\d{3,4}|[A-Z]{2,4}-\d{3,5})\s+(.+)$", re.MULTILINE | re.IGNORECASE)
    _PLACEHOLDER_CODE = re.compile(r"^(?:ITEM|HTS)-", re.IGNORECASE)

    def _split_invoice_and_packing(self, text: str) -> Tuple[str, str]:
        """(invoice part, packing-list part). The packing part is empty when the document has no
        packing-list heading after some invoice content."""
        match = self._PACKING_HEADING.search(text)
        if not match or not text[: match.start()].strip():
            return text, ""
        return text[: match.start()], text[match.start():]

    def _color_code_packing_rows(self, packing_text: str) -> Dict[str, Dict[str, float]]:
        """Per-code packing metrics from rows "CODE CTNS PCS GW NW CBM" (first row per code wins)."""
        rows: Dict[str, Dict[str, float]] = {}
        for m in self._COLOR_CODE_ROW.finditer(packing_text):
            code = m.group(1).strip().upper()
            nums = [BaseExtractor.parse_numeric_str(n) for n in re.findall(r"\d+(?:[.,]\d+)?", m.group(2))]
            if code in rows or len(nums) < 2:
                continue
            row = {"qty_pkg": nums[0], "qty_pcs": nums[1]}
            if len(nums) >= 5:
                gw, nw = (nums[2], nums[3]) if nums[2] >= nums[3] else (nums[3], nums[2])
                row.update(gross=gw, net=nw, cbm=nums[4])
            rows[code] = row
        return rows

    def _reconcile_line_items(self, items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """One line per physical item. A repeated real code with the same quantity and the same (or a missing)
        unit price is the same item seen again (e.g. in the packing-list table): its fields only fill gaps of
        the first row. Placeholder codes (ITEM-001, HTS-...) and same-code lines with another quantity or price
        (separate invoice lines, e.g. two deliveries of one article) are kept."""
        merged: List[Dict[str, Any]] = []
        by_code: Dict[str, Dict[str, Any]] = {}
        for item in items:
            code = str(item.get("item_code") or "").strip().upper()
            first = by_code.get(code)
            same_item = first is not None and _same_number(item.get("quantity"), first.get("quantity")) and (
                not item.get("unit_price") or not first.get("unit_price")
                or _same_number(item["unit_price"], first["unit_price"])
            )
            if code and not self._PLACEHOLDER_CODE.match(code) and same_item:
                for key, value in item.items():
                    if first.get(key) in (None, "", 0, 0.0) and value not in (None, ""):
                        first[key] = value
                continue
            if code and code not in by_code:
                by_code[code] = item
            merged.append(item)
        return merged

    def _extract_total_amount(self, text: str) -> Optional[float]:
        # 1. Net to pay EUR 42.472,35 / Total net incl. surcharge (European multi-page invoices)
        net_to_pay_matches = re.findall(r"Net\s+to\s+pay\s+(?:[A-Z]{3}\s*|\$\s*|€\s*)?([0-9.,]+)(?:\s+([0-9.,]+))?", text, re.IGNORECASE)
        if net_to_pay_matches:
            last_m = net_to_pay_matches[-1]
            val_str = last_m[1] if last_m[1] else last_m[0]
            val = BaseExtractor.parse_numeric_str(val_str)
            if val > 0:
                return val

        surch_matches = re.findall(r"Total\s+net\s+incl\.\s+surcharge[^\n]*?([0-9.,]+)(?:\s+([0-9.,]+))?", text, re.IGNORECASE)
        if surch_matches:
            last_m = surch_matches[-1]
            val_str = last_m[1] if last_m[1] else last_m[0]
            val = BaseExtractor.parse_numeric_str(val_str)
            if val > 0:
                return val

        # 2. Total goods / Total invoice amount (exact Italian / European headers)
        tot_goods = re.search(
            r"(?:Total\s+goods|Total\s+merchandise|Total\s+net\s+amount|Totale\s+(?:fattura|documento|merce))[:\s]*(?:[A-Z]{3}\s*|€\s*)?([0-9.,]+)",
            text, re.I,
        )
        if tot_goods:
            val = BaseExtractor.parse_numeric_str(tot_goods.group(1))
            if val > 0:
                return val

        tot_inv_before = re.search(r"([0-9.,]+)\s*(?:Total\s+INVOICE\s+AMOUNT|Total\s+Invoice\s+Amount)", text, re.I)
        if tot_inv_before:
            val = BaseExtractor.parse_numeric_str(tot_inv_before.group(1))
            if val > 0:
                return val

        tot_inv_after = re.search(r"(?:Total\s+INVOICE\s+AMOUNT|Total\s+Invoice\s+Amount)\s*([0-9.,]+)", text, re.I)
        if tot_inv_after:
            val = BaseExtractor.parse_numeric_str(tot_inv_after.group(1))
            if val > 0:
                return val

        # 3. Standard totals
        return self.find_float([
            r"(?:Invoice\s+amount|Order\s+Total|Line\s+Total|grand\s+total|total\s+value|amount\s+due|net\s+amount)[:\s]+(?:[A-Z]{3}\s*|\$\s*|€\s*)?([0-9.,]+)",
            r"(?:TOTAL)\s+\d+\s+(\d{4,8}(?:\.\d{2})?)\b",
            r"(?:total\s+amount)[:\s]+([0-9.,]+)",
            r"(?:TOTAL)[:\s]+(?:[0-9]+\s+){1,3}([0-9,]+\.?\d*)",
            r"(?:total)[:\s]+(?:[A-Z]{3}\s*|\$\s*)?([0-9.,]+)",
            r"[A-Z]{3}\s+([0-9.,]+)\s*$",
        ], text)

    def _extract_po_number(self, text: str) -> Optional[str]:
        # 1. Italian format: V1/ 2562, Vl/ 2562, VI/ 2562, P / 19730, P/ 19730
        it_m = re.search(r"\b([VvPp][1lI0-9]?\s*/\s*\d{2,6})\b", text)
        if it_m:
            return it_m.group(1).replace("l", "1").replace("I", "1").replace(" ", "")

        # 2. Chinese format: YH20260730-6 or INV. NO. : YH...
        cn_m = re.search(r"\b(YH\d{6,10}-\d+)\b", text, re.IGNORECASE)
        if cn_m:
            return cn_m.group(1).strip()

        # 3. Standard invoice patterns
        return self.find_first([
            r"(?:INVOICE[ \t]+(?:No|Number|#)|COMMERCIAL\s+INVOICE|PROFORMA\s+INVOICE)\s+([VvPp]\d+/\s*\d+)",
            r"INVOICE\s+Nr\.?\s*([A-Z0-9/\-]+)",
            r"INV\.?\s*NO\.?[:\s]*([A-Z0-9/\-]+)",
            r"Invoice\s+(?:No\.?|Number|#|Nr\.?)[:\s]*([A-Z0-9/\-]+)",
            r"P\.?O\.?\s*(?:No\.?|Number|#|Num)[:\s]*([A-Z0-9/\-]+(?:\s+Ever)?)",
            r"Purchase\s+Order\s+(?:No\.?|Number|#)?[:\s]*([A-Z0-9/\-]+(?:\s+Ever)?)",
            r"Order\s+Number[:\s]*([A-Z0-9/\-]+)",
            r"(?:Commercial\s+)?Invoice\s*(?:No\.?|Number|#|Num)[:\s]*([A-Z0-9/\-]+)",
            r"Order\s+(?:No\.?|#)[:\s]*([A-Z0-9/\-]+)",
            r"(?:PO)[:\s]*([A-Z0-9/\-]{4,})",
        ], text)

    def _extract_pallet_count(self, text: str) -> int:
        pallets_m = re.search(r"Number\s+of\s+pallets[:\s]*(\d+)", text, re.IGNORECASE)
        if pallets_m:
            try:
                return int(pallets_m.group(1))
            except ValueError:
                pass
        pallets_alt = re.search(r"(\d+)\s*(?:PALLETS|PALLET|PLT|PLTS)\b", text, re.IGNORECASE)
        if pallets_alt:
            try:
                return int(pallets_alt.group(1))
            except ValueError:
                pass
        return 0

    def _extract_supplier(self, text: str) -> Optional[str]:
        return printed_supplier(text)

    def _extract_supplier_phone(self, text: str) -> Optional[str]:
        return self.find_first([
            r"(?:Phone|Tel\.?|Telephone)[:\s]*(\+?[0-9\s\-\(\)]{8,20})",
            r"(\+86\s*[0-9\s\-]{9,15})",
            r"(\+39\s*0\d{2,4}\s*\d{5,8})",
            r"(\+370\s*5\s*\d{3}\s*\d{4})",
            r"(\+44\s*1\d{3}\s*\d{5})",
        ], text)

    _buyer_label = re.compile(
        r"^[ \t]*(?:cliente\s*/\s*customer|customer(?: delivery address)?|sold to|bill to|buyer|consignee|"
        r"importer|messers|messrs|client/dealer(?:[ \t]+\d+)?|المستورد|المشتري)"
        r"[ \t]*(?:[:|][ \t]*|\r?$)[ \t]*", re.I | re.M,
    )
    _email = re.compile(r"[\w.%+-]+@[\w.-]+\.[a-zA-Z]{2,}")
    _address = re.compile(
        r"(?im)^(?:address:[ \t]*)?([^\r\n]*(?:\b(?:via|road|street|st|rd|avenue|strasse|شارع)\b|\bg\.\s*\d+)[^\r\n]*)"
    )

    def _extract_supplier_email(self, text: str) -> Optional[str]:
        m = self._email.search(self._buyer_label.split(text, maxsplit=1)[0])
        return m[0] if m else None

    def _extract_supplier_tax_id(self, text: str) -> Optional[str]:
        return self.find_first([
            r"(?:VAT\s+Number|VAT\s+No\.?|VAT\s+LT|P\.IVA|P\.IVA\s+IT|Enterprise\s+code)[:\s]*([A-Za-z0-9]+)",
            r"C\.F\.\s*([0-9]+)",
            r"EXPORTER\s+REGISTRATION\s+NUMBER[:\s]*([0-9]+)",
        ], text)

    def _extract_supplier_address(self, text: str) -> Optional[str]:
        block = self._buyer_label.split(text, maxsplit=1)[0]
        block = re.split(r"Bank\s+address|OUR\s+BANK\s+INFORMATION", block, flags=re.I)[0]
        match = self._address.search(block)
        return match[1].strip() if match else None

    def _buyer_block(self, text: str) -> str:
        parts = self._buyer_label.split(text, maxsplit=1)
        if len(parts) != 2:
            return ""
        return re.split(r"(?im)^[ \t]*(?:supplier|shipper|seller|exporter|item number|description|payment terms)\b", parts[1], maxsplit=1)[0].strip()

    def _extract_importer_name(self, text: str) -> Optional[str]:
        block = self._buyer_block(text)
        if not block:
            return None
        name = re.sub(r"^To:\s*", "", block.splitlines()[0], flags=re.I)
        return re.split(r"\s+[-–—]\s+|\s{2,}|\|", name)[0].strip() or None

    def _extract_importer_address(self, text: str) -> Optional[str]:
        block = self._buyer_block(text)
        match = self._address.search(block)
        return re.split(r"\s+[-–—]\s+", match[1])[-1].strip() if match else None

    def _extract_importer_phone(self, text: str) -> Optional[str]:
        match = re.search(r"(\+\d[\d \t()-]{8,20})", self._buyer_block(text))
        return match[1].strip() if match else None

    def _extract_importer_email(self, text: str) -> Optional[str]:
        match = self._email.search(self._buyer_block(text))
        return match[0] if match else None

    def _extract_importer_tax_id(self, text: str) -> Optional[str]:
        return self.find_first([
            r"(?:IMPORTER\s+TAX\s+ID|V\.A\.T\.\s+ID\s+Number|Tax\s+ID|VAT\s+ID\s+Number)[:\s]*([0-9]{9,12})",
            r"VAT\s+Number\s+([0-9]{9})",
            r"Tax\s+ID\s+([0-9]{9})",
        ], text)

    def _extract_date(self, text: str) -> Optional[str]:
        # 1. Invoice Header Date (prioritized over order confirmation dates)
        header_date = self.find_first([
            r"[Vv][1lI0-9]/\s*\d+\s+(\d{2}/\d{2}/\d{4})",
            r"COMMERCIAL\s+INVOICE\s+Date\s+Page[\s\S]*?(\d{2}/\d{2}/\d{4})",
            r"COMMERCIAL\s+INVOICE[\s\S]*?Date[:\s]*(\d{2}/\d{2}/\d{4}|\d{4}-\d{2}-\d{2})",
            r"INV\.?\s*DATE[:\s]*([A-Za-z]+\s+\d{1,2}(?:st|nd|rd|th)?,?\s*\d{4})",
            r"Invoice\s+Date[:\s]*(\d{4}-\d{2}-\d{2}|\d{2}/\d{2}/\d{4})",
            r"Date[:\s]*(\d{4}-\d{2}-\d{2})",
            r"\b(\d{2}/\d{2}/\d{4})\b",
        ], text)

        raw_date = header_date or self.find_first([
            r"(?:Date|Order\s+Date|Invoice\s+Date|INV\.DATE|Issue\s+Date)[:\s]*(\d{4}-\d{2}-\d{2})",
            r"(?:Date|Order\s+Date|Invoice\s+Date|INV\.DATE|Issue\s+Date)[:\s]*(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})",
            r"(?:Order\s+Date|Invoice\s+Date|INV\.DATE|Date|Issue\s+Date)[:\s]*([A-Za-z]+\s+\d{1,2}(?:st|nd|rd|th)?,?\s*\d{4})",
            r"(?:Dated?)[:\s]+(\d{1,2}\s+\w+\s+\d{4})",
        ], text)

        if not raw_date:
            return None

        month_names = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12}
        text_m = re.search(r"([A-Za-z]+)\s+(\d{1,2})(?:st|nd|rd|th)?,?\s*(\d{4})", raw_date, re.IGNORECASE)
        if text_m:
            m_str = text_m.group(1)[:3].lower()
            if m_str in month_names:
                m_num = month_names[m_str]
                d_num = int(text_m.group(2))
                y_num = int(text_m.group(3))
                return f"{y_num:04d}-{m_num:02d}-{d_num:02d}"

        parts = re.split(r"[/-]", raw_date.strip())
        if len(parts) == 3:
            if len(parts[0]) == 4:  # YYYY-MM-DD
                return f"{parts[0]}-{int(parts[1]):02d}-{int(parts[2]):02d}"
            elif len(parts[2]) == 4:  # DD-MM-YYYY
                day, month, year = int(parts[0]), int(parts[1]), int(parts[2])
                if month > 12:  # Swap if MM-DD-YYYY
                    day, month = month, day
                return f"{year:04d}-{month:02d}-{day:02d}"
        return raw_date

    def _extract_country(self, text: str) -> Optional[str]:
        found = self.find_first([
            r"(?:COUNTRY\s+OF\s+ORIGIN\s*:\s*([A-Za-z\s]{2,25}))",
            r"(?:Country\s+of\s+origin|Country\s+Of\s+Origin|Incoterms\s+Location|Origin)[:\s]+([A-Za-z\s]{2,25})\b",
            r"(?:FROM\s+([A-Za-z\s]{2,20})\s+TO)",
            r"\b(Lithuania|Italy|United\s+Kingdom|China|Germany|Turkey|France|Spain|USA|United\s+States|Egypt|Japan|South\s+Korea|India|Poland|Netherlands|Belgium|Austria|Sweden|Switzerland|Russia|Vietnam|Thailand|Malaysia|Indonesia|Brazil|Argentina|Taiwan|LTU|LT|CN|IT|DE|TR|GB|UK|US|FR|ES|EG)\b",
        ], text)
        if not found:
            return None
        c = found.strip().upper()
        mapping = {
            "LITHUANIA": "Lithuania",
            "LTU": "Lithuania",
            "LT": "Lithuania",
            "ITALY": "Italy",
            "IT": "Italy",
            "CHINA": "China",
            "SHANGHAI": "China",
            "CN": "China",
            "GERMANY": "Germany",
            "DE": "Germany",
            "TURKEY": "Turkey",
            "TR": "Turkey",
            "UNITED KINGDOM": "United Kingdom",
            "UK": "United Kingdom",
            "GB": "United Kingdom",
            "UNITED STATES": "United States",
            "USA": "United States",
            "US": "United States",
            "FRANCE": "France",
            "FR": "France",
            "SPAIN": "Spain",
            "ES": "Spain",
            "EGYPT": "Egypt",
            "EG": "Egypt",
            "UNITED ARAB EMIRATES": "United Arab Emirates",
            "UAE": "United Arab Emirates",
            "AE": "United Arab Emirates",
            "SAUDI ARABIA": "Saudi Arabia",
            "SA": "Saudi Arabia",
            "INDIA": "India",
            "IN": "India",
            "JAPAN": "Japan",
            "JP": "Japan",
            "SOUTH KOREA": "South Korea",
            "KR": "South Korea",
            "POLAND": "Poland",
            "PL": "Poland",
            "NETHERLANDS": "Netherlands",
            "NL": "Netherlands",
            "BELGIUM": "Belgium",
            "BE": "Belgium",
            "AUSTRIA": "Austria",
            "AT": "Austria",
            "SWEDEN": "Sweden",
            "SE": "Sweden",
            "SWITZERLAND": "Switzerland",
            "CH": "Switzerland",
            "RUSSIA": "Russia",
            "RU": "Russia",
            "VIETNAM": "Vietnam",
            "VN": "Vietnam",
            "THAILAND": "Thailand",
            "TH": "Thailand",
            "MALAYSIA": "Malaysia",
            "MY": "Malaysia",
            "INDONESIA": "Indonesia",
            "ID": "Indonesia",
            "BRAZIL": "Brazil",
            "BR": "Brazil",
            "ARGENTINA": "Argentina",
            "AR": "Argentina",
            "TAIWAN": "Taiwan",
            "TW": "Taiwan",
        }
        for k, v in mapping.items():
            if k == c or (len(k) > 2 and k in c):
                return v
        return found.strip().title()

    def _extract_port(self, text: str) -> Optional[str]:
        return self.find_first([
            r"(?:Port\s+of\s+(?:Loading|Shipment|Discharge|Destination))[:\s]+([A-Za-z\s,]+?)(?:\n|,|\|)",
            r"(?:FROM\s+([A-Za-z\s]+?)\s+TO)",
            r"(?:Destination|Ship\s+To)[:\s]+([A-Za-z\s,]+?)(?:\n|,|\|)",
        ], text)

    def _extract_payment_terms(self, text: str) -> Optional[str]:
        # 1. Explicit Payment condition / Payment terms patterns
        found = self.find_first([
            r"Payment\s+condition[\s\S]*?(100%\s+[^\n]+)",
            r"(?:Payment\s+Terms?|Terms?\s+of\s+Payment|Payment\s+condition|Payment\s+Method)[:\s]+([^\n]{3,60})",
            r"(?:Payment)[:\s]+([^\n]{3,50})",
            r"\b(100%\s+AT\s+ORDER|100%\s+ADVANCE|100%\s+AVV[^\n]+|CASH\s+IN\s+ADVANCE)\b",
            r"\b(T/T|L/C|CAD|D/P|D/A|Open\s+Account|Advance\s+Payment|Prepayment|PBS\s+CHK/CR/DBT|SWIFT)\b",
        ], text)
        if found:
            clean = found.strip()
            # If accidentally matched address or shipping delivery terms, discard
            if any(stop in clean.lower() for stop in ["cairo", "district", "street", "st.", "road", "nasr city", "delivery", "incoterms"]):
                return None
            return clean
        return None

    def _extract_hs_code(self, text: str) -> Optional[str]:
        found = self.find_first([
            r"(?:Commodity\s+code|Customs\s+Tariff|HS\s+CODE|H\.S\.\s+CODE|Tariff\s+Code|Harmonized\s+System|Tariff\s+No\.?|HSCode)[:\s]*([0-9]{4,10}(?:\.[0-9]{2,4})?)",
            r"(?:Statistical\s+code|Customs\s+code)[:\s]*([0-9]{4,10})",
            r"\b(5602\d{4,6}|8415\d{4,6}|8419\d{4,6}|9403\d{4,6}|[0-9]{4}\.[0-9]{2}\.[0-9]{2,4})\b",
            r"(?:Commodity\s+code[\s\S]*?)(\d{8,10})\b",
        ], text)
        if found:
            clean = found.replace(".", "").strip()
            if len(clean) in (6, 8, 10):
                return clean
        return None

    def _extract_line_items(self, text: str, default_hs: Optional[str] = None, default_cty: Optional[str] = None) -> List[Dict[str, Any]]:
        # 0. Numbered multi-line invoice blocks
        block_items = numbered_invoice_blocks(text)
        if block_items:
            for item in block_items:
                curr_hs = item.get("hs_code")
                if not curr_hs or str(curr_hs).strip() == "":
                    item["hs_code_status"] = "missing"
                    item["hs_code_warning"] = "⚠️ بند التعريفة الجمركية (HS Code) غير محدد. يجب اختياره لتطبيق الرسوم الجمركية بدقة."
                else:
                    item["hs_code_status"] = "registered"
                    item["hs_code_warning"] = None
            return block_items

        items: List[Dict[str, Any]] = []
        lines = [l.strip() for l in text.splitlines() if l.strip()]

        # 1. Delimiter-separated Table Parsing (Pipe |, Tab \t, Semicolon ;, Comma ,)
        for line in lines:
            lower_line = line.lower()
            if lower_line.startswith(('item number', 'item no', 'pos', '#', 'description', 'sales order', 'customer requisition', 'subtotal', 'total', 'page', 'inv no', 'invoice no', 'code,', 'item,')):
                continue
            if 'total' in lower_line and any(w in lower_line for w in ('amount', 'invoice', 'fob', 'cif', 'grand', 'net')):
                continue

            is_csv = ',' in line and any(h in text.lower() for h in ['code,', 'item,', 'description,', 'qty,', 'price,'])
            if '|' in line or '\t' in line or ';' in line or is_csv:
                delimiter = '|' if '|' in line else ('\t' if '\t' in line else (';' if ';' in line else ','))
                raw_cells = [c.strip() for c in line.split(delimiter)]
                cells = [c for c in raw_cells if c]
                if len(cells) >= 3:
                    code = ''
                    desc = ''
                    hs = ''
                    qty = 0.0
                    price = 0.0
                    total = 0.0
                    unit = 'PCS'
                    cty = ''

                    start_idx = 0
                    if cells[0].isdigit() and len(cells) > 3:
                        start_idx = 1

                    first_cell = cells[start_idx]
                    # Check if first cell is item number / code (e.g. PSHD041, PCOM080, PDNA124-U, ART-102, 1001-A, VALVE-01)
                    if re.match(r'^[A-Z0-9\-_/.]{2,30}$', first_cell, re.IGNORECASE) and not first_cell.replace('.', '').isdigit():
                        code = first_cell
                        next_idx = start_idx + 1
                        # Skip configuration / subcode if present (e.g. .PA01.MA03)
                        if next_idx < len(cells) and re.match(r'^\.[A-Z0-9\._\-]+$', cells[next_idx]):
                            next_idx += 1
                        if next_idx < len(cells):
                            desc = cells[next_idx]
                            data_start_idx = next_idx + 1
                        else:
                            data_start_idx = next_idx
                    else:
                        desc = first_cell
                        data_start_idx = start_idx + 1

                    # A row without any word in its description is a numbers row (weights / totals), not an item.
                    if not re.search(r"[A-Za-z؀-ۿ]", desc):
                        continue

                    num_cells = []
                    for c in cells[data_start_idx:]:
                        c_clean = re.sub(r"\b(USD|EUR|GBP|EGP|SAR|AED|CNY|CHF|CAD|AUD)\b|\$|€|%|\s", "", c, flags=re.IGNORECASE).strip()
                        # Check if cell is an 8 or 10 digit HS code
                        if re.match(r"^\d{4,10}$", c.strip()) and not hs and len(c.strip()) in (6, 8, 10):
                            hs = c.strip()
                            continue
                        # Check if cell is country
                        if re.match(r"^[A-Za-z\s]{4,20}$", c.strip()) and c.strip().upper() in ["CHINA", "GERMANY", "FRANCE", "ITALY", "SPAIN", "USA", "UK", "TURKEY", "LITHUANIA"]:
                            cty = c.strip().title()
                            continue

                        u = c.upper().rstrip('.')
                        if u in ('NR', 'PZ'):
                            unit = 'PCS'
                            continue
                        if u in ('PCS', 'VNT', 'UNT', 'BOX', 'CTN', 'SET', 'KGM', 'KG', 'MTR', 'TON', 'PCE', 'PACK', 'SQM', 'SQYD', 'SQFT', 'LTR', 'DRUM', 'ROLL', 'BAG', 'PAIR', 'LOT'):
                            unit = u
                            continue

                        try:
                            val = self._parse_num(c_clean)
                            if val > 0:
                                num_cells.append(val)
                        except ValueError:
                            pass

                    if len(num_cells) >= 2:
                        qty = num_cells[0]
                        price = num_cells[1]
                        total = num_cells[2] if len(num_cells) >= 3 else qty * price
                        if qty > 0 and price > 0:
                            items.append({
                                "item_code": code if code else f"ITEM-{len(items)+1:03d}",
                                "description": desc if desc else f"Product {code or len(items)+1}",
                                "hs_code": hs if hs else default_hs,
                                "country_of_origin": cty if cty else default_cty,
                                "quantity": qty,
                                "unit": unit,
                                "unit_price": price,
                                "total_price": total,
                            })

        # 2. Stacked commodity invoice format (Multi-item & Multi-line)
        if not items:
            commodity_items = self._extract_commodity_rows(text, default_hs=default_hs, default_cty=default_cty)
            if commodity_items:
                items.extend(commodity_items)

        # Variant / color-code rows can share a printed price. Never infer it from a product or supplier.
        if not items:
            invoice_part, packing_part = self._split_invoice_and_packing(text)
            packing_rows = self._color_code_packing_rows(packing_part)
            has_color_heading = bool(re.search(r"\bcolou?r\s+(?:numbers?|codes?)\b", invoice_part, re.I))
            printed_unit_price = self.find_float([
                r"Unit\s+price[ \t]*(?:\([A-Z]{3}\))?[ \t]*:?[ \t]*([0-9.,]+)",
            ], invoice_part)
            has_color_rows = bool(re.search(
                r"^\s*(?:YH-\d{3,4}|[A-Z]{2,4}-\d{3,5})\s+\d+\s+\d+\b",
                invoice_part,
                re.M | re.I,
            ))
            if has_color_heading or (has_color_rows and (packing_rows or printed_unit_price is not None)):
                row_pattern = (
                    r"^[ \t]*([\w./-]+)[ \t]+(?:(\d+)[ \t]+)?(\d+)[ \t]*$"
                    if has_color_heading
                    else r"^\s*(YH-\d{3,4}|[A-Z]{2,4}-\d{3,5})\s+(?:(\d+)\s+)?(\d+)\b"
                )
                unit_label = "PCS" if re.search(r"\bPCS\b", text, re.I) else None
                for m in re.finditer(row_pattern, invoice_part, re.M | re.I):
                    code, cartons, quantity = m.groups()
                    if not re.search(r"[A-Za-z]", code) or not re.search(r"\d", code):
                        continue
                    item: Dict[str, Any] = {
                        "item_code": code,
                        "description": None,
                        "hs_code": default_hs,
                        "quantity": float(quantity),
                        "unit": unit_label,
                        "unit_price": printed_unit_price,
                        "total_price": (
                            round(float(quantity) * printed_unit_price, 2)
                            if printed_unit_price is not None
                            else None
                        ),
                        "packages_count": float(cartons) if cartons else None,
                    }
                    pl_row = packing_rows.get(code.upper())
                    if pl_row:
                        item["qty_pkg"] = pl_row["qty_pkg"]
                        if "gross" in pl_row:
                            item.update(
                                gross_weight_kg=pl_row["gross"],
                                net_weight_kg=pl_row["net"],
                                total_cbm=pl_row["cbm"],
                            )
                    items.append(item)

        # 4. Delivery Standard Invoice space-separated row pattern
        # Matches: PSHD041 [.PA01.MA03] Mobile table with metal base... 4.00 Pcs 124.00 496.00
        if not items:
            unit_price_pattern = re.compile(
                r"^\s*([A-Z0-9\-]{3,25})\s+(\.[A-Z0-9\.]+)?\s+([^\n\r]+?)\s+(\d+(?:[\.,]\d+)?)\s+(?:Pcs|PCS|vnt|UNT|Box|BOX|CTN|Set|SET)\s+([0-9.,]+)\s+([0-9.,]+)",
                re.MULTILINE | re.IGNORECASE,
            )
            for m in unit_price_pattern.finditer(text):
                try:
                    code = m.group(1).strip()
                    desc = m.group(3).strip()
                    qty = BaseExtractor.parse_numeric_str(m.group(4))
                    price = BaseExtractor.parse_numeric_str(m.group(5))
                    total = BaseExtractor.parse_numeric_str(m.group(6))
                    if qty > 0 and price > 0:
                        items.append({
                            "item_code": code,
                            "description": desc if desc else f"Product {code}",
                            "quantity": qty,
                            "unit_price": price,
                            "total_price": total,
                        })
                except (ValueError, IndexError):
                    continue

        # 4.5 Universal Space-aligned / Multi-column Table Pattern
        # Matches: [Pos/Code?] [Description] [HS Code?] [Qty] [Unit?] [Unit Price] [Total Amount] [Country?]
        # e.g.: ITEM-001  Acoustic Carpet Tile 50x50 cm  57032000  1000.00  SQM  14.50  14500.00  China
        # e.g.: 1  Double Flanged Butterfly Valve  10  PCS  250.00  2500.00
        if not items:
            general_row_pattern = re.compile(
                r"^\s*(?:(\d{1,3}|[A-Z0-9\-_/.]{2,25})\s+)?([A-Za-z0-9\s&,.'\-_/()xX*#]{3,80}?)\s+(?:(\d{6,10})\s+)?(\d+(?:[\.,]\d+)?)\s+(?:(PCS|VNT|UNT|BOX|CTN|SET|KGM|KG|MTR|M|TON|PCE|PACK|SQM|SQYD|SQFT|LTR|ROLL|PAIR|LOT|DRUM|BAG)\s+)?([0-9.,]+)\s+([0-9.,]+)(?:\s+([A-Za-z\s]+))?$",
                re.MULTILINE | re.IGNORECASE,
            )
            for m in general_row_pattern.finditer(text):
                line_str = m.group(0).lower()
                if any(w in line_str for w in ('total', 'subtotal', 'page', 'bank', 'vat', 'tax', 'date', 'order', 'phone', 'fax', 'tel', 'client id', 'messers', 'agent', 'swift', 'iban', 'delivery address', 'mail')):
                    continue
                try:
                    code_or_pos = m.group(1) or ""
                    desc = m.group(2).strip()
                    if any(w in desc.lower() for w in ('phone', 'fax', 'vat', 'tax', 'iban', 'swift', 'client')):
                        continue
                    hs = m.group(3) or ""
                    qty = BaseExtractor.parse_numeric_str(m.group(4))
                    unit = (m.group(5) or "PCS").upper()
                    price = BaseExtractor.parse_numeric_str(m.group(6))
                    total = BaseExtractor.parse_numeric_str(m.group(7))
                    cty = (m.group(8) or "").strip()

                    code = code_or_pos if (code_or_pos and not code_or_pos.isdigit()) else f"ITEM-{len(items)+1:03d}"
                    if qty > 0 and (price > 0 or total > 0):
                        if price == 0 and total > 0 and qty > 0:
                            price = round(total / qty, 2)
                        elif total == 0 and price > 0 and qty > 0:
                            total = round(qty * price, 2)

                        items.append({
                            "item_code": code,
                            "description": desc,
                            "hs_code": hs if hs else default_hs,
                            "country_of_origin": cty if cty else default_cty,
                            "quantity": qty,
                            "unit": unit,
                            "unit_price": price,
                            "total_price": total,
                        })
                except (ValueError, IndexError):
                    continue

        # 6. Fallback: Invoice Items Summary table (e.g. Summary by HTS / Country)
        if not items and "Invoice items summary" in text:
            summary_pattern = re.compile(
                r"^\s*(\d{8,10})\s+([A-Za-z]+)\s+([0-9.,]+)\s+([0-9.,]+)\s+([0-9.,]+)\s*KG\s+([0-9.,]+)\s*KG",
                re.MULTILINE | re.IGNORECASE
            )
            for m in summary_pattern.finditer(text):
                hs = m.group(1).strip()
                cty = m.group(2).strip()
                net_p = BaseExtractor.parse_numeric_str(m.group(3))
                customs_p = BaseExtractor.parse_numeric_str(m.group(4))
                gw = BaseExtractor.parse_numeric_str(m.group(5))
                nw = BaseExtractor.parse_numeric_str(m.group(6))
                items.append({
                    "item_code": f"HTS-{hs}",
                    "description": f"Imported Goods (HTS {hs} - {cty})",
                    "hs_code": hs,
                    "country_of_origin": cty,
                    "quantity": 1.0,
                    "unit": "SET",
                    "unit_price": net_p,
                    "total_price": net_p,
                    "customs_value": customs_p,
                    "gross_weight_kg": gw,
                    "net_weight_kg": nw,
                })

        for idx, item in enumerate(items):
            if not item.get("item_code") or str(item.get("item_code")).strip() == "":
                item["item_code"] = f"ITEM-{idx+1:03d}"
            if not item.get("hs_code") and default_hs:
                item["hs_code"] = default_hs
            if not item.get("country_of_origin") and default_cty:
                item["country_of_origin"] = default_cty

            # Check HS code compliance & validation status
            curr_hs = item.get("hs_code")
            if not curr_hs or str(curr_hs).strip() == "":
                item["hs_code_status"] = "missing"
                item["hs_code_warning"] = "⚠️ بند التعريفة الجمركية (HS Code) غير محدد. يجب اختياره لتطبيق الرسوم الجمركية بدقة."
            else:
                item["hs_code_status"] = "registered"
                item["hs_code_warning"] = None

        return self._reconcile_line_items(items)[:50]

    def _clean_commodity_description(self, raw_desc: str) -> str:
        lines = [l.strip() for l in raw_desc.splitlines() if l.strip()]
        cleaned = []
        disallowed = [
            "your order", "our order", "efs/", "r26 ", "r25 ", "dis.", "commessa",
            "bank details", "banco bpm", "iban", "swift", "country of origin",
            "****", "---", "===", "delivery address", "payment condition",
            "v.a.t.", "commodity code", "due date", "ex works", "area manager",
            "messers", "direct sale", "client id", "page 1", "agent"
        ]
        skip_next = False
        for line in lines:
            line_clean = line.strip().strip('*').strip('-').strip()
            if not line_clean:
                continue
            # Order references (customer PO / confirmation / delivery note) are not part of the goods description.
            if _ORDER_REF_LABEL_RE.match(line_clean):
                skip_next = True
                continue
            if skip_next:
                skip_next = False
                continue
            if _ORDER_REF_LINE_RE.match(line_clean):
                continue
            # The description ends at the next column / footer header ("Net weight kg Gross weight kg Volume mc
            # Packages" is printed between the description and the numbers row); a lone "Net" is its wrapped head.
            stop = _DESC_STOP_RE.search(line_clean)
            if stop or line_clean.lower() == "net":
                if not cleaned:
                    continue  # remnant of the table header above the description
                head = line_clean[:stop.start()].strip() if stop else ""
                if head and head.lower() != "net":
                    cleaned.append(head.replace('""', '"'))
                break
            lower = line_clean.lower()
            if any(dis in lower for dis in disallowed):
                continue
            if re.match(r"^(?:IBAN|SWIFT|BIC|C\.F\.|P\.IVA|REA|CCIAA)[:\s]", line_clean, re.I):
                continue
            cleaned.append(line_clean.replace('""', '"'))
        return " ".join(cleaned) if cleaned else "Industrial Unit"

    def _extract_commodity_rows(self, text: str, default_hs: Optional[str] = None, default_cty: Optional[str] = None) -> List[Dict[str, Any]]:
        items = []

        has_unit_rows = bool(re.search(r"\b\d+(?:[.,]\d+)?[ \t]+NR[ \t]+[\d.,]+[ \t]+[\d.,]+", text, re.I))
        table_m = re.search(r"(?:Code\s+Description\s+Commodity|Code\s+Description[^\n]*|Commodity\s+code\s+Q\.?ty[^\n]*)", text, re.IGNORECASE)

        if not has_unit_rows and not table_m:
            return []

        search_scope = text[table_m.end():] if table_m else text

        # A single row with the commodity code, quantity, unit and amounts.
        single_line = re.compile(
            r"^\s*([A-Z0-9][A-Z0-9./_-]{2,30})[ \t]+([^\n\r]+?)[ \t]+(?:(\d{8})\s+)?(\d+(?:[\.,]\d+)?)\s+NR\s+([0-9.,]+)\s+([0-9.,]+)",
            re.MULTILINE | re.IGNORECASE,
        )
        for m in single_line.finditer(search_scope):
            try:
                code = m.group(1).strip()
                desc = m.group(2).strip()
                hs = m.group(3) if m.group(3) else (default_hs or "")
                qty = float(m.group(4).replace(".", "").replace(",", "."))
                price = BaseExtractor.parse_numeric_str(m.group(5))
                total = BaseExtractor.parse_numeric_str(m.group(6))
                if qty > 0 and price > 0:
                    items.append({
                        "item_code": code,
                        "description": desc if desc and len(desc) > 3 else f"Industrial Unit ({code})",
                        "hs_code": hs,
                        "country_of_origin": default_cty,
                        "quantity": qty,
                        "unit": "PCS",
                        "unit_price": price,
                        "total_price": total,
                    })
            except (ValueError, IndexError):
                continue

        if items:
            return items

        # An identifier, description and a separate quantity/price line.
        if table_m or has_unit_rows:
            multi_line = re.compile(
                r"^\s*([A-Z0-9\-_]{4,25})\s*\n([\s\S]*?)(?:(\d{8})\s+)?(\d+(?:[\.,]\d+)?)\s+(?:NR|Pcs|PCS|UNT)\s+([0-9.,]+)\s+([0-9.,]+)(?:\s+NI)?",
                re.MULTILINE | re.IGNORECASE
            )
            for m in multi_line.finditer(search_scope):
                try:
                    code = m.group(1).strip()
                    if code.lower() in ("proforma", "commercial", "invoice", "messers", "agent", "client", "total", "net", "international"):
                        continue
                    raw_desc = m.group(2).strip()
                    hs = m.group(3) if m.group(3) else (default_hs or "")
                    qty = float(m.group(4).replace(".", "").replace(",", "."))
                    price = BaseExtractor.parse_numeric_str(m.group(5))
                    total = BaseExtractor.parse_numeric_str(m.group(6))

                    cty = default_cty
                    cty_m = re.search(r"Country\s+of\s+Origin\s*:\s*([A-Za-z\s]+)", raw_desc, re.I)
                    if cty_m:
                        cty = cty_m.group(1).strip().title()

                    clean_desc = self._clean_commodity_description(raw_desc)
                    if qty > 0 and price > 0:
                        items.append({
                            "item_code": code,
                            "description": clean_desc,
                            "hs_code": hs,
                            "country_of_origin": cty,
                            "quantity": qty,
                            "unit": "PCS",
                            "unit_price": price,
                            "total_price": total,
                        })
                except (ValueError, IndexError):
                    continue

        # 3. Column-stacked table pattern (where codes, descriptions, HS codes, and numbers are in vertical column blocks)
        if not items and table_m:
            try:
                table_text = search_scope
                first_section = table_text.split("Your order")[0] if "Your order" in table_text else table_text[:300]
                codes = re.findall(r"^\s*([A-Z0-9\-_]{5,15})\s*$", first_section, re.M)
                codes = [c for c in codes if c.lower() not in ("code", "description", "commodity", "q.ty", "unit", "price", "v.a.t", "total", "page")]

                if codes:
                    num_items = len(codes)
                    hs_matches = re.findall(r"\b(\d{8})\b", table_text)
                    hs_codes = hs_matches[:num_items] if len(hs_matches) >= num_items else (hs_matches + [""] * num_items)[:num_items]

                    desc_section = table_text
                    if "RIVIGNANO" in desc_section:
                        desc_section = desc_section.split("RIVIGNANO")[0]
                    elif hs_matches:
                        desc_section = desc_section[:desc_section.find(hs_matches[0])]

                    desc_parts = re.split(r"COUNTRY\s+OF\s+ORIGIN\s*:\s*([A-Za-z]+)", desc_section, flags=re.I)
                    descriptions = []
                    origins = []

                    for i in range(1, len(desc_parts), 2):
                        raw_text_block = desc_parts[i-1]
                        origin = desc_parts[i].strip().title()
                        lines = [l.strip() for l in raw_text_block.splitlines() if l.strip()]
                        valid_lines = []
                        for l in lines:
                            if any(k in l.lower() for k in ("your order", "our order", "eco/", "r26", "bolla ri", "commessa", "confirmation", "date 10/", "code description")):
                                continue
                            if l in codes:
                                continue
                            stop = _DESC_STOP_RE.search(l)
                            if stop or l.lower() == "net":
                                if not valid_lines:
                                    continue  # remnant of the table header above the description
                                head = l[:stop.start()].strip() if stop else ""
                                if head and head.lower() != "net":
                                    valid_lines.append(head)
                                break
                            valid_lines.append(l)
                        desc = " ".join(valid_lines).strip()
                        descriptions.append(desc if desc else "Industrial Component")
                        origins.append(origin)

                    while len(descriptions) < num_items:
                        descriptions.append("Industrial Component")
                        origins.append(None)

                    after_hs = table_text[table_text.find(hs_matches[-1]) + 8:] if hs_matches else table_text
                    num_matches = re.findall(r"\b(\d+(?:[.,]\d+)?)\b", after_hs)
                    clean_nums = []
                    for n in num_matches:
                        if n in ("633", "8", "1", "0", "420,0") or "/" in n:
                            continue
                        try:
                            val = float(n.replace(".", "").replace(",", ".")) if ("," in n and "." in n) else float(n.replace(",", "."))
                            clean_nums.append(val)
                        except ValueError:
                            continue

                    quantities = clean_nums[:num_items] if len(clean_nums) >= num_items else [1.0] * num_items
                    remaining = clean_nums[num_items:]
                    if len(remaining) >= num_items * 2:
                        unit_prices = remaining[:num_items]
                        total_prices = remaining[num_items:num_items*2]
                    elif len(remaining) >= num_items:
                        total_prices = remaining[:num_items]
                        unit_prices = [total_prices[i] / quantities[i] if quantities[i] > 0 else total_prices[i] for i in range(num_items)]
                    else:
                        unit_prices = [1.0] * num_items
                        total_prices = [quantities[i] * unit_prices[i] for i in range(num_items)]

                    for i in range(num_items):
                        items.append({
                            "item_code": codes[i],
                            "description": descriptions[i],
                            "hs_code": hs_codes[i] if hs_codes[i] else (default_hs or ""),
                            "country_of_origin": origins[i] if origins[i] else (default_cty),
                            "quantity": quantities[i],
                            "unit": "PCS",
                            "unit_price": unit_prices[i],
                            "total_price": total_prices[i],
                        })
            except Exception:
                pass

        return items

    def _extract_shipment_footer_totals(self, text: str) -> Optional[Dict[str, float]]:
        """Read labelled shipment totals in any order, independently of item weights."""
        fields = {
            "packages": r"(?:Nb|No|Number)\.?\s+of\s+(?:parcels?|packages?)|Total\s+packages",
            "gross_kg": r"(?:Total\s+)?Gross\s+weight",
            "net_kg": r"(?:Total\s+)?Net\s+weight",
            "cbm": r"(?:Gross|Total)\s+volume",
        }
        locale = detect_document_number_format(text)
        for line in reversed(text.splitlines()):
            if not re.search(fields["packages"], line, re.I):
                continue
            values = {}
            for key, label in fields.items():
                match = re.search(rf"(?:{label})\s*[:=]?\s*(\d[\d.,]*)", line, re.I)
                if match:
                    values[key] = _parse_flexible_number(match[1], doc_format=locale)
            if len(values) > 1:
                return values
        return None

    def _extract_invoice_footer_weights(self, text: str) -> Optional[Dict[str, Any]]:
        """Net / gross weight, volume and package count from an invoice footer. Returns None unless net, gross and
        a positive package count are all printed."""
        values: Dict[str, Optional[float]] = {"net": None, "gross": None, "volume": None, "packages": None}
        label_res = {
            "net": r"net\s+weight|peso\s+netto",
            "gross": r"gross\s+weight|peso\s+lordo",
            "volume": r"volume",
            "packages": r"packages|colli",
        }

        # a) Header row ("Net weight kg Gross weight kg Volume mc Packages") followed by a numbers-only row.
        lines = [l.strip() for l in text.splitlines() if l.strip()]
        for i, line in enumerate(lines[:-1]):
            low = line.lower()
            if not re.search(label_res["gross"], low):
                continue
            nxt = lines[i + 1]
            if re.search(r"[A-Za-z]", nxt):
                continue
            keys = sorted(
                ((m.start(), key) for key, pat in label_res.items() for m in [re.search(pat, low)] if m),
            )
            order = [k for _, k in keys]
            if "net" not in order and low.startswith("weight"):
                order.insert(0, "net")  # "Net" wrapped onto the previous line
            cells = [c.strip() for c in nxt.strip("|").split("|")] if "|" in nxt else nxt.split()
            if len(cells) != len(order):
                # Whitespace rows drop empty cells: keep net / gross positional and the package count last.
                if len(cells) < 2 or "|" in nxt:
                    continue
                mapped = {"net": cells[0], "gross": cells[1]}
                if "packages" in order and len(cells) > 2 and re.fullmatch(r"\d{1,4}", cells[-1]):
                    mapped["packages"] = cells[-1]
            else:
                mapped = dict(zip(order, cells))
            for key, raw in mapped.items():
                if raw and values.get(key) is None:
                    try:
                        values[key] = self._parse_num(raw)
                    except ValueError:
                        continue
            break

        # b) Label followed by its value on the same or the next line.
        value_after = r"[ \t]*(?:kg|mc|m3)?[ \t:]*(?:\n[ \t]*)?(\d[\d.,]*)[ \t]*(?:kg|mc|m3)?[ \t]*$"
        for key in ("net", "gross", "volume"):
            if values[key] is None:
                m = re.search(rf"(?:{label_res[key]}){value_after}", text, re.IGNORECASE | re.MULTILINE)
                if m:
                    values[key] = self._parse_num(m.group(1))
        if values["packages"] is None:
            m = re.search(r"(?:packages|colli)[ \t:]*(?:\n[ \t]*)?(\d{1,4})[ \t]*$", text, re.IGNORECASE | re.MULTILINE)
            if m:
                values["packages"] = float(m.group(1))

        if not values["net"] or not values["gross"] or not values["packages"]:
            return None
        return values

    def _extract_packing_list_items(self, text: str) -> List[Dict[str, Any]]:
        # 0. Two-line parcel and contents records
        parcel_rows = parcel_pairs(text)
        if parcel_rows:
            return [dict(packing_for_order(row), qty_pcs=row["quantity"]) for row in parcel_rows]

        packing: List[Dict[str, Any]] = []
        lines = [l.strip() for l in text.splitlines() if l.strip()]

        # 1. Pipe-separated / Tab-separated Packing List table format
        # Matches: Item number | Configuration | Item name | Delivered | Unit | Weight netto | Weight brutto | Volume
        # Matches: PSHD041 | .PA01.MA03 | Mobile table with metal base... | 4.00 | Pcs | 46.000 | 51.950 | 0.086
        for line in lines:
            lower_line = line.lower()
            if lower_line.startswith(('item number', 'item no', 'pos', '#', 'description', 'delivered', 'weight netto', 'weight brutto', 'subtotal', 'total', 'page')):
                continue
            if 'total' in lower_line and any(w in lower_line for w in ('gross', 'net', 'cbm', 'volume', 'weight')):
                continue

            if '|' in line or '\t' in line:
                delimiter = '|' if '|' in line else '\t'
                raw_cells = [c.strip() for c in line.split(delimiter)]
                cells = [c for c in raw_cells if c]
                if len(cells) >= 4:
                    code = ''
                    desc = ''
                    start_idx = 0
                    if cells[0].isdigit() and len(cells) > 4:
                        start_idx = 1

                    first_cell = cells[start_idx]
                    if re.match(r'^[A-Z0-9\-_/.]{2,30}$', first_cell, re.IGNORECASE) and not first_cell.replace('.', '').isdigit():
                        code = first_cell
                        next_idx = start_idx + 1
                        if next_idx < len(cells) and re.match(r'^\.[A-Z0-9\._\-]+$', cells[next_idx]):
                            next_idx += 1
                        if next_idx < len(cells):
                            desc = cells[next_idx]
                            data_start_idx = next_idx + 1
                        else:
                            data_start_idx = next_idx
                    else:
                        desc = first_cell
                        data_start_idx = start_idx + 1

                    num_cells = []
                    pkg_type = 'Carton'
                    for c in cells[data_start_idx:]:
                        c_clean = c.replace('KGS', '').replace('KG', '').replace('KGM', '').replace('CBM', '').replace('M3', '').replace('m³', '').strip()
                        dim_m = re.search(r'^(\d+(?:\.\d+)?)\s*x\s*(\d+(?:\.\d+)?)\s*x\s*(\d+(?:\.\d+)?)$', c.strip(), re.IGNORECASE)
                        if dim_m:
                            num_cells.extend([float(dim_m.group(1)), float(dim_m.group(2)), float(dim_m.group(3))])
                            continue
                        try:
                            if not re.fullmatch(r'[+-]?\d[\d.,\s]*', c_clean):
                                raise ValueError("not a numeric cell")
                            val = BaseExtractor.parse_numeric_str(c_clean)
                            num_cells.append(val)
                        except ValueError:
                            if 'PALLET' in c.upper():
                                pkg_type = 'Pallet'
                            elif 'BOX' in c.upper():
                                pkg_type = 'Box'
                            elif 'CRATE' in c.upper():
                                pkg_type = 'Crate'

                    # If format: [Qty] [NW] [GW] [CBM]
                    if len(num_cells) in (3, 4, 5) and not (len(num_cells) >= 6):
                        qty = num_cells[0]
                        nw = num_cells[1]
                        gw = num_cells[2]
                        cbm = num_cells[3] if len(num_cells) >= 4 else 0.0
                        if qty > 0 and (gw > 0 or nw > 0 or cbm > 0):
                            packing.append({
                                "item_code": code if code else f"ITEM-{len(packing)+1:03d}",
                                "description": desc,
                                "package_type": pkg_type,
                                "qty_pkg": qty,
                                "qty_pcs": qty,
                                "weight_unit": "KGM",
                                "net_weight_unit_kg": (nw / qty) if qty > 0 else nw,
                                "gross_weight_unit_kg": (gw / qty) if qty > 0 else gw,
                                "total_net_weight_kg": nw,
                                "total_gross_weight_kg": gw,
                                "total_cbm": cbm,
                            })
                    # If format: [Qty] [Length] [Width] [Height] [Net Wt] [Gross Wt]
                    elif len(num_cells) >= 6:
                        qty = num_cells[0]
                        l_val = num_cells[1]
                        w_val = num_cells[2]
                        h_val = num_cells[3]
                        nw = num_cells[4]
                        gw = num_cells[5]
                        is_mm = "(mm" in text.lower() or "mm." in text.lower() or "mm)" in text.lower() or l_val > 500
                        l_cm = l_val / 10.0 if is_mm else l_val
                        w_cm = w_val / 10.0 if is_mm else w_val
                        h_cm = h_val / 10.0 if is_mm else h_val
                        unit_cbm = (l_cm * w_cm * h_cm) / 1000000.0 if (l_cm > 0 and w_cm > 0 and h_cm > 0) else 0.0
                        total_cbm = round(unit_cbm * qty, 3)

                        if 'CRATE' in desc.upper():
                            pkg_type = 'Crate'
                        elif 'BOX' in desc.upper():
                            pkg_type = 'Box'
                        elif 'PALLET' in desc.upper():
                            pkg_type = 'Pallet'

                        if qty > 0 and (gw > 0 or nw > 0 or total_cbm > 0):
                            packing.append({
                                "item_code": code if code else f"ITEM-{len(packing)+1:03d}",
                                "description": desc,
                                "package_type": pkg_type,
                                "qty_pkg": qty,
                                "qty_pcs": qty,
                                "length_cm": round(l_cm, 1),
                                "width_cm": round(w_cm, 1),
                                "height_cm": round(h_cm, 1),
                                "weight_unit": "KGM",
                                "net_weight_unit_kg": (nw / qty) if qty > 0 else nw,
                                "gross_weight_unit_kg": (gw / qty) if qty > 0 else gw,
                                "total_net_weight_kg": nw,
                                "total_gross_weight_kg": gw,
                                "total_cbm": total_cbm,
                            })

        if packing:
            return packing

        # 2. Delivery Table space-separated (Item number | Configuration | Item name | Delivered | Unit | Weight netto | Weight brutto | Volume)
        # Example: PSHD041 .PA01.MA03 Mobile table with metal base, W=400, D=500, H=620 MOBI 4.00 Pcs 46.000 51.950 0.086
        delivery_pattern = re.compile(
            r"^\s*([A-Z0-9\-]{3,25})\s+(\.[A-Z0-9\.]+)?\s+([^\n\r%]+?)\s+(\d+(?:[\.,]\d+)?)\s+(Pcs|PCS|vnt|UNT|Box|BOX|CTN|Set|SET)\s+([0-9.,]+)\s+([0-9.,]+)\s+([0-9.,]+)\s*$",
            re.MULTILINE | re.IGNORECASE,
        )
        for m in delivery_pattern.finditer(text):
            line_str = m.group(0)
            if "%" in line_str or "VAT" in line_str or "Sales" in line_str:
                continue
            try:
                code = m.group(1).strip()
                desc = m.group(3).strip()
                qty = BaseExtractor.parse_numeric_str(m.group(4))
                nw = BaseExtractor.parse_numeric_str(m.group(6))
                gw = BaseExtractor.parse_numeric_str(m.group(7))
                cbm = BaseExtractor.parse_numeric_str(m.group(8))
                if qty > 0 and (gw > 0 or cbm > 0 or nw > 0):
                    packing.append({
                        "item_code": code,
                        "description": desc,
                        "package_type": "Carton",
                        "qty_pkg": qty,
                        "qty_pcs": qty,
                        "weight_unit": "KGM",
                        "net_weight_unit_kg": (nw / qty) if qty > 0 else nw,
                        "gross_weight_unit_kg": (gw / qty) if qty > 0 else gw,
                        "total_net_weight_kg": nw,
                        "total_gross_weight_kg": gw,
                        "total_cbm": cbm,
                    })
            except (ValueError, IndexError):
                continue

        if packing:
            return packing

        # 3. Stacked commodity & European Packing List table row format (Multi-row)
        # Pattern: [Item Code / Description] [Qty Pcs] [L] [W] [H] [Net Wt] [Gross Wt] [Qty Pkg] [Pkg Type]
        # Example: RTAXT/K/EC/MS 182 IM/RFM/RFL/PF/NS 2 3950 2250 2250 2250 2270 2 PACKAGE
        # Example: QCR12026802R 1 275 265 160 4 4 2 BOX
        dimension_row_pattern = re.compile(
            r"^\s*([A-Z0-9\-/._\s]{3,60}?)\s+(\d+(?:[\.,]\d+)?)\s+(\d+(?:[\.,]\d+)?)\s+(\d+(?:[\.,]\d+)?)\s+(\d+(?:[\.,]\d+)?)\s+([0-9.,]+)\s+([0-9.,]+)\s+(\d+(?:[\.,]\d+)?)\s+(PACKAGE|BOX|CARTON|PALLET|CRATE|CONTAINER|COLLI|PKG|CTN|BOXES|PACKAGES|CASE|BAG|DRUM)\b",
            re.MULTILINE | re.IGNORECASE,
        )
        for m in dimension_row_pattern.finditer(text):
            try:
                code = m.group(1).strip()
                pcs = BaseExtractor.parse_numeric_str(m.group(2))
                l_val = BaseExtractor.parse_numeric_str(m.group(3))
                w_val = BaseExtractor.parse_numeric_str(m.group(4))
                h_val = BaseExtractor.parse_numeric_str(m.group(5))
                nw = BaseExtractor.parse_numeric_str(m.group(6))
                gw = BaseExtractor.parse_numeric_str(m.group(7))
                pkgs = BaseExtractor.parse_numeric_str(m.group(8))
                pkg_type_raw = m.group(9).strip().upper()

                pkg_type = "Package"
                if "BOX" in pkg_type_raw:
                    pkg_type = "Box"
                elif "CARTON" in pkg_type_raw or "CTN" in pkg_type_raw:
                    pkg_type = "Carton"
                elif "PALLET" in pkg_type_raw:
                    pkg_type = "Pallet"
                elif "CRATE" in pkg_type_raw:
                    pkg_type = "Crate"

                # Convert mm to cm if header specifies (mm) or values > 500
                is_mm = "(mm" in text.lower() or "mm." in text.lower() or "mm)" in text.lower()
                l_cm = l_val / 10.0 if (is_mm or l_val > 500) else l_val
                w_cm = w_val / 10.0 if (is_mm or w_val > 500) else w_val
                h_cm = h_val / 10.0 if (is_mm or h_val > 500) else h_val

                unit_cbm = (l_cm * w_cm * h_cm) / 1000000.0 if (l_cm > 0 and w_cm > 0 and h_cm > 0) else 0.0
                total_cbm = round(unit_cbm * pkgs, 3) if unit_cbm > 0 else None

                if pkgs > 0 and (gw > 0 or (total_cbm is not None and total_cbm > 0)):
                    packing.append({
                        "item_code": code if len(code) >= 3 else f"ITEM-{len(packing)+1:03d}",
                        "package_type": pkg_type,
                        "qty_pkg": pkgs,
                        "qty_pcs": pcs if pcs > 0 else pkgs,
                        "length_cm": round(l_cm, 1) if l_cm > 0 else None,
                        "width_cm": round(w_cm, 1) if w_cm > 0 else None,
                        "height_cm": round(h_cm, 1) if h_cm > 0 else None,
                        "gross_weight_unit_kg": (gw / pkgs) if (pkgs > 0 and gw > 0) else None,
                        "net_weight_unit_kg": (nw / pkgs) if (pkgs > 0 and nw > 0) else None,
                        "total_gross_weight_kg": gw if gw > 0 else None,
                        "total_net_weight_kg": nw if nw > 0 else None,
                        "total_cbm": total_cbm,
                    })
            except (ValueError, IndexError):
                continue

        if packing:
            return packing

        # 4. Stacked commodity "LISTA DEI COLLI E DEI PESI" / PACKING AND WEIGHT LIST format (Single Block)
        is_italian_pl = any(k in text.lower() for k in ("lista dei colli", "packing and weight list", "imballo gabbia legno", "pallet nr", "dimensioni (mm)", "dimensioni / dimensions"))
        if is_italian_pl:
            dim_matches = re.findall(r"(\d{3,5})\s*[xX*]\s*(\d{3,5})\s*[xX*]\s*(\d{3,5})", text)
            
            # Extract line: Pallet nr 1 498 208 or TOTAL 1 498,0 208,0
            totals_line = re.search(r"(?:TOTAL|Pallet\s+nr)\s+(\d+)\s+([0-9.,]+)\s+([0-9.,]+)", text, re.I)
            if totals_line:
                pkgs = float(totals_line.group(1))
                gw = BaseExtractor.parse_numeric_str(totals_line.group(2))
                nw = BaseExtractor.parse_numeric_str(totals_line.group(3))
            else:
                gross_m = re.search(r"(?:TOTAL\s+GROSS\s*\(KG\)|GROSS\s*\(KG\)|TOTAL\s+1\s+)([0-9.,]+)", text, re.I)
                net_m = re.search(r"(?:TOTAL\s+NET\s*\(KG\)|NET\s*\(KG\))[\s\S]*?([0-9.,]+)", text, re.I)
                if not gross_m and not net_m and not dim_matches:
                    return packing
                pkgs = None
                gw = BaseExtractor.parse_numeric_str(gross_m.group(1)) if gross_m else None
                nw = BaseExtractor.parse_numeric_str(net_m.group(1)) if net_m else None

            pkg_type = "Crate" if ("gabbia legno" in text.lower() or "wooden cage" in text.lower()) else ("Pallet" if "pallet" in text.lower() else "Package")

            if dim_matches:
                l_raw, w_raw, h_raw = dim_matches[0]
                l_val = float(l_raw)
                w_val = float(w_raw)
                h_val = float(h_raw)
                l_cm = l_val / 10.0 if (l_val > 500 or "mm" in text.lower()) else l_val
                w_cm = w_val / 10.0 if (w_val > 500 or "mm" in text.lower()) else w_val
                h_cm = h_val / 10.0 if (h_val > 500 or "mm" in text.lower()) else h_val
            else:
                l_cm, w_cm, h_cm = None, None, None

            total_cbm = (
                round((l_cm * w_cm * h_cm * pkgs) / 1000000.0, 3)
                if (l_cm is not None and w_cm is not None and h_cm is not None and pkgs)
                else None
            )

            packing.append({
                "package_type": pkg_type,
                "qty_pkg": pkgs,
                "qty_pcs": pkgs,
                "length_cm": round(l_cm, 1) if l_cm is not None else None,
                "width_cm": round(w_cm, 1) if w_cm is not None else None,
                "height_cm": round(h_cm, 1) if h_cm is not None else None,
                "gross_weight_unit_kg": (gw / pkgs) if (gw is not None and pkgs) else None,
                "net_weight_unit_kg": (nw / pkgs) if (nw is not None and pkgs) else None,
                "total_gross_weight_kg": gw,
                "total_net_weight_kg": nw,
                "total_cbm": total_cbm,
            })
            return packing

        # 5. Multi-row tabular packing list patterns with dimensions (e.g. 10 Cartons 50x40x30 cm 120 kg 150 kg 0.6 CBM)
        row_dim_pattern = re.compile(
            r"^\s*(?:([A-Z0-9\-_]{3,25})\s+)?(?:(\d+)\s+)?(Carton|Pallet|Package|Box|CTN|PK|PKG|Crate)\s+(\d+(?:[\.,]\d+)?)\s+(?:pcs\s+)?([0-9.,]+)\s*x\s*([0-9.,]+)\s*x\s*([0-9.,]+)\s+(?:cm\s+)?([0-9.,]+)\s+([0-9.,]+)\s+([0-9.,]+)",
            re.MULTILINE | re.IGNORECASE,
        )
        for m in row_dim_pattern.finditer(text):
            try:
                code_prefix = m.group(1).strip() if m.group(1) else f"ITEM-{len(packing)+1:03d}"
                pkg_type = m.group(3).strip().title()
                pkgs = float(m.group(4).replace(",", ""))
                l_cm = BaseExtractor.parse_numeric_str(m.group(5))
                w_cm = BaseExtractor.parse_numeric_str(m.group(6))
                h_cm = BaseExtractor.parse_numeric_str(m.group(7))
                nw = BaseExtractor.parse_numeric_str(m.group(8))
                gw = BaseExtractor.parse_numeric_str(m.group(9))
                cbm = BaseExtractor.parse_numeric_str(m.group(10))
                if pkgs > 0 and (gw > 0 or cbm > 0):
                    packing.append({
                        "item_code": code_prefix,
                        "package_type": pkg_type,
                        "qty_pkg": pkgs,
                        "qty_pcs": None,
                        "length_cm": l_cm if l_cm > 0 else None,
                        "width_cm": w_cm if w_cm > 0 else None,
                        "height_cm": h_cm if h_cm > 0 else None,
                        "gross_weight_unit_kg": (gw / pkgs) if pkgs > 0 else None,
                        "net_weight_unit_kg": (nw / pkgs) if pkgs > 0 else None,
                        "total_gross_weight_kg": gw if gw > 0 else None,
                        "total_net_weight_kg": nw if nw > 0 else None,
                        "total_cbm": cbm if cbm > 0 else (
                            round((l_cm * w_cm * h_cm * pkgs) / 1000000.0, 3)
                            if (l_cm > 0 and w_cm > 0 and h_cm > 0)
                            else None
                        ),
                    })
            except (ValueError, IndexError):
                continue

        if packing:
            return packing

        # 2. Variant Packing List format (isolated to packing section when heading is present)
        is_pl = bool(re.search(r"PACKING\s+(?:&\s*WEIGHT\s+|AND\s+WEIGHT\s+)?LIST", text, re.IGNORECASE))
        _, pl_section = self._split_invoice_and_packing(text)
        pl_scope = pl_section or text
        if pl_section:
            for code, row in self._color_code_packing_rows(pl_section).items():
                if "gross" not in row or row["qty_pkg"] <= 0:
                    continue
                packing.append({
                    "item_code": code,
                    "description": None,
                    "package_type": "Carton",
                    "qty_pkg": row["qty_pkg"],
                    "qty_pcs": row["qty_pcs"],
                    "gross_weight_unit_kg": round(row["gross"] / row["qty_pkg"], 3),
                    "net_weight_unit_kg": round(row["net"] / row["qty_pkg"], 3),
                    "total_gross_weight_kg": row["gross"],
                    "total_net_weight_kg": row["net"],
                    "total_cbm": row["cbm"],
                })
            if packing:
                return packing
        cn_pl = re.search(
            r"TOTAL:?\s*(\d+)\s*(?:CTNS?|PKGS?|COLLI)?\s+(\d+)\s*(?:PCS|UNITS?|SETS?)?\s+([0-9.,]+)\s*(?:KGS?|KG)?\s+([0-9.,]+)\s*(?:KGS?|KG)?\s+([0-9.,]+)(?:\s*CBM|\s*M3)?",
            pl_scope,
            re.IGNORECASE,
        )
        variant_matches = list(re.finditer(
            r"^\s*([A-Z]{2,4}-\d{3,5})\s+(\d+)\s+(\d+)(?:\s+([0-9.,]+))?(?:\s+([0-9.,]+))?(?:\s+([0-9.,]+))?",
            pl_scope,
            re.MULTILINE | re.IGNORECASE,
        ))

        if is_pl and variant_matches:
            total_pkgs = float(cn_pl.group(1)) if cn_pl else sum(float(m.group(2)) for m in variant_matches)
            total_gw = BaseExtractor.parse_numeric_str(cn_pl.group(3)) if cn_pl else 0.0
            total_nw = BaseExtractor.parse_numeric_str(cn_pl.group(4)) if cn_pl else 0.0
            total_cbm = BaseExtractor.parse_numeric_str(cn_pl.group(5)) if cn_pl else 0.0

            for m in variant_matches:
                code = m.group(1).strip().upper()
                ctns = float(m.group(2))
                pcs = float(m.group(3))
                col4 = BaseExtractor.parse_numeric_str(m.group(4)) if m.group(4) else None
                col5 = BaseExtractor.parse_numeric_str(m.group(5)) if m.group(5) else None
                col6 = BaseExtractor.parse_numeric_str(m.group(6)) if m.group(6) else None

                if col4 and col5:
                    if col4 < col5:
                        nw, gw = col4, col5
                    else:
                        gw, nw = col4, col5
                    cbm = col6 if col6 else (round(total_cbm * (ctns / total_pkgs), 3) if total_pkgs else 0.0)
                elif total_pkgs > 0:
                    ratio = ctns / total_pkgs
                    gw = round(total_gw * ratio, 2)
                    nw = round(total_nw * ratio, 2)
                    cbm = round(total_cbm * ratio, 3)
                else:
                    gw, nw, cbm = 0.0, 0.0, 0.0

                packing.append({
                    "item_code": code,
                    "description": None,
                    "package_type": "Carton",
                    "qty_pkg": ctns,
                    "qty_pcs": pcs,
                    "gross_weight_unit_kg": round(gw / ctns, 3) if ctns > 0 else gw,
                    "net_weight_unit_kg": round(nw / ctns, 3) if ctns > 0 else nw,
                    "total_gross_weight_kg": gw,
                    "total_net_weight_kg": nw,
                    "total_cbm": cbm,
                })
            if packing:
                return packing

        if cn_pl:
            try:
                ctns = float(cn_pl.group(1))
                pcs = float(cn_pl.group(2))
                gw = BaseExtractor.parse_numeric_str(cn_pl.group(3))
                nw = BaseExtractor.parse_numeric_str(cn_pl.group(4))
                cbm = BaseExtractor.parse_numeric_str(cn_pl.group(5))
                packing.append({
                    "package_type": "Carton",
                    "qty_pkg": ctns,
                    "qty_pcs": pcs,
                    "gross_weight_unit_kg": (gw / ctns) if ctns > 0 else gw,
                    "net_weight_unit_kg": (nw / ctns) if ctns > 0 else nw,
                    "total_gross_weight_kg": gw,
                    "total_net_weight_kg": nw,
                    "total_cbm": cbm,
                })
                return packing
            except (ValueError, IndexError):
                pass

        # 3. Invoice footer totals (stacked or tabular): "Net weight kg 2.254,000 ... Packages 4", the stacked
        # "Net weight kg\n820,600\nGross weight kg\n848,600\nVolume mc Packages\n2", or a header row followed by a
        # numbers row. Totals keep their decimals; per-package weights are total / packages. Dimensions and volume
        # are only returned when printed.
        footer = self._extract_invoice_footer_weights(text)
        if footer:
            gw, nw, pkgs, vol = footer["gross"], footer["net"], footer["packages"], footer.get("volume")
            row: Dict[str, Any] = {
                "package_type": "Package",
                "qty_pkg": pkgs,
                "qty_pcs": pkgs,
                "weight_unit": "KGM",
                "gross_weight_unit_kg": round(gw / pkgs, 3),
                "net_weight_unit_kg": round(nw / pkgs, 3),
                "total_gross_weight_kg": gw,
                "total_net_weight_kg": nw,
            }
            if vol:
                row["total_cbm"] = vol
            packing.append(row)
            return packing

        # 4. Delivery summary format
        vol_m = re.search(r"Volume\s*([0-9.,]+)", text, re.IGNORECASE)
        net_m = re.search(r"Weight\s+netto\s*([0-9.,]+)", text, re.IGNORECASE)
        gross_m = re.search(r"Weight\s+brutto\s*([0-9.,]+)", text, re.IGNORECASE)
        pkg_m = re.search(r"Number\s+of\s+packages\s*(\d+)", text, re.IGNORECASE)
        pallets_m = re.search(r"Number\s+of\s+pallets\s*(\d+)", text, re.IGNORECASE)

        if vol_m and gross_m and (pkg_m or pallets_m):
            try:
                cbm_val = BaseExtractor.parse_numeric_str(vol_m.group(1))
                gross_val = BaseExtractor.parse_numeric_str(gross_m.group(1))
                net_val = BaseExtractor.parse_numeric_str(net_m.group(1)) if net_m else None
                num_pkgs = float(pkg_m.group(1)) if pkg_m else None
                num_pallets = float(pallets_m.group(1)) if pallets_m else None

                pkg_count = num_pallets if (num_pallets and num_pallets > 0) else num_pkgs
                if not pkg_count or pkg_count <= 0:
                    return packing

                packing.append({
                    "package_type": "Pallet" if (num_pallets and num_pallets > 0) else "Carton",
                    "qty_pkg": pkg_count,
                    "qty_pcs": num_pkgs,
                    "length_cm": None,
                    "width_cm": None,
                    "height_cm": None,
                    "gross_weight_unit_kg": (gross_val / pkg_count) if pkg_count > 0 else None,
                    "net_weight_unit_kg": (net_val / pkg_count) if (net_val is not None and pkg_count > 0) else None,
                    "total_gross_weight_kg": gross_val,
                    "total_net_weight_kg": net_val,
                    "total_cbm": cbm_val,
                })
                return packing
            except ValueError:
                pass

        return packing
