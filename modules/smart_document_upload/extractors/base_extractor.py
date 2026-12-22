"""
Smart Document Upload — Base Extractor
Abstract base class for all module-specific field extractors.
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Tuple


class BaseExtractor(ABC):
    """
    Every module extractor inherits from this class.
    Provides common regex helpers and defines the extract() contract.
    """

    # ─── Contract ─────────────────────────────────────────────────────────────

    @abstractmethod
    def extract(self, raw_text: str, spatial_boxes: dict) -> Dict[str, Any]:
        """
        Extract structured fields from raw document text.
        Returns a dict of field_name → value.
        """
        ...

    @abstractmethod
    def required_fields(self) -> List[str]:
        """Returns the list of field names that MUST be present for full extraction."""
        ...

    # ─── Helpers ──────────────────────────────────────────────────────────────

    def compute_confidence(self, extracted: Dict[str, Any]) -> float:
        """
        Computes a 0.0–1.0 confidence score based on required fields found,
        capped below 0.80 (never 1.0 / SUCCESS) when sum mismatch, ambiguous
        number format, or non-preferential origin warnings require human review.
        """
        required = self.required_fields()
        if not required:
            score = 1.0
        else:
            found = sum(
                1 for f in required
                if extracted.get(f) is not None and str(extracted.get(f, "")).strip() != ""
            )
            score = round(found / len(required), 2)

        if (
            extracted.get("sum_mismatch_warning")
            or extracted.get("number_format_ambiguous")
            or extracted.get("has_non_preferential_origin")
            or extracted.get("requires_review")
        ):
            score = min(score, 0.75)
        return score

    @staticmethod
    def evaluate_items_sum_consistency(extracted: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Checks whether the sum of extracted line item totals matches the document header total
        without auto-correcting any value.

        Returns a structured warning dict when a mismatch is detected, or None when consistent
        or insufficient data exists to verify.
        """
        if not isinstance(extracted, dict):
            return None
        items = extracted.get("items") or []
        if not isinstance(items, list) or not items:
            return None

        header_total = None
        for key in ("total_amount", "invoice_value", "subtotal"):
            raw = extracted.get(key)
            if raw is not None:
                try:
                    val = float(raw)
                except (TypeError, ValueError):
                    continue
                if val > 0:
                    header_total = val
                    header_key = key
                    break
        if header_total is None:
            return None

        sum_net = 0.0
        sum_customs = 0.0
        has_any_line_total = False
        has_any_customs = False
        for it in items:
            if not isinstance(it, dict):
                continue
            tp = it.get("total_price")
            if tp is None:
                tp = it.get("net_price")
            if tp is None:
                tp = it.get("amount")
            if tp is not None:
                try:
                    sum_net += float(tp)
                    has_any_line_total = True
                except (TypeError, ValueError):
                    pass
            cv = it.get("customs_value")
            if cv is not None:
                try:
                    sum_customs += float(cv)
                    has_any_customs = True
                except (TypeError, ValueError):
                    pass

        if not has_any_line_total and not has_any_customs:
            return None

        tol = max(0.05, 0.005 * header_total)
        net_ok = has_any_line_total and abs(sum_net - header_total) <= tol
        cv_ok = has_any_customs and abs(sum_customs - header_total) <= tol
        if net_ok or cv_ok:
            return None

        diff = round(header_total - (sum_customs if has_any_customs else sum_net), 2)
        return {
            "code": "ITEMS_TOTAL_MISMATCH",
            "header_field": header_key,
            "header_total": round(header_total, 2),
            "items_total": round(sum_net, 2),
            "items_customs_total": round(sum_customs, 2) if has_any_customs else None,
            "difference": diff,
            "tolerance": round(tol, 2),
            "message": (
                f"Items sum ({round(sum_net, 2)}) does not match {header_key} "
                f"({round(header_total, 2)}); diff={diff}. Manual review required — no auto-correction applied."
            ),
        }

    @staticmethod
    def detect_non_preferential_origin(raw_text: str, extracted: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Detects 'Non preferential origin' declarations at document or line level and emits a
        blocking warning so no automatic preferential customs exemption is applied.
        """
        if not isinstance(extracted, dict):
            return None
        pat = re.compile(r"\bnon[\s\-]+preferential(?:\s+origin)?\b", re.IGNORECASE)
        text_hit = bool(raw_text and pat.search(raw_text))
        flagged_codes: List[str] = []
        for it in extracted.get("items") or []:
            if not isinstance(it, dict):
                continue
            if it.get("non_preferential_origin") is True or it.get("is_preferential_eligible") is False:
                flagged_codes.append(str(it.get("item_code") or "UNKNOWN"))
            elif pat.search(str(it.get("description") or "")) or pat.search(str(it.get("country_of_origin") or "")):
                it["non_preferential_origin"] = True
                it["is_preferential_eligible"] = False
                flagged_codes.append(str(it.get("item_code") or "UNKNOWN"))
        if not text_hit and not flagged_codes:
            return None
        warn = {
            "code": "NON_PREFERENTIAL_ORIGIN_DETECTED",
            "line_codes": flagged_codes,
            "preferential_exemption_blocked": True,
            "message": (
                "Non-preferential origin statement detected"
                + (f" on line(s): {', '.join(flagged_codes)}" if flagged_codes else "")
                + ". Automatic preferential customs exemption MUST NOT be applied without manual verification."
            ),
        }
        extracted["has_non_preferential_origin"] = True
        extracted["preferential_exemption_blocked"] = True
        extracted["non_preferential_origin_warning"] = warn
        extracted["requires_review"] = True
        warns = list(extracted.get("extraction_warnings") or [])
        if not any(w.get("code") == "NON_PREFERENTIAL_ORIGIN_DETECTED" for w in warns if isinstance(w, dict)):
            warns.append(warn)
            extracted["extraction_warnings"] = warns
        return warn

    def missing_required(self, extracted: Dict[str, Any]) -> List[str]:
        return [
            f for f in self.required_fields()
            if not extracted.get(f) or str(extracted.get(f, "")).strip() == ""
        ]

    @staticmethod
    def find_first(patterns: List[str], text: str, flags: int = re.IGNORECASE) -> Optional[str]:
        """Try multiple regex patterns and return the first match group(1)."""
        for pat in patterns:
            m = re.search(pat, text, flags)
            if m:
                try:
                    return m.group(1).strip()
                except IndexError:
                    return m.group(0).strip()
        return None

    @staticmethod
    def parse_numeric_str(raw: str) -> float:
        """
        Parses numeric string supporting US/UK (15,375.50 or 623,000) and European (37.741,00 or 18.602,37500 or 536,25 or 0,400) formats.
        """
        clean = raw.strip()
        if not clean:
            return 0.0

        # Remove currency symbols and extra characters
        clean = re.sub(r"[^\d.,\-]", "", clean)
        if not clean or clean == "-":
            return 0.0

        if "." in clean and "," in clean:
            if clean.rfind(",") > clean.rfind("."):
                # European format with dot thousand and comma decimal: 37.741,00 or 18.602,37500 or 1.262,569
                clean = clean.replace(".", "").replace(",", ".")
            else:
                # US/UK format with comma thousand and dot decimal: 15,375.50 or 25,000.00
                clean = clean.replace(",", "")
        elif "," in clean:
            parts = clean.split(",")
            if len(parts) == 2:
                # If parts[0] is "0" -> decimal (0,400 -> 0.400)
                # If 1 or 2 digits after comma -> decimal (536,25 -> 536.25 or 14,8 -> 14.8)
                # If more than 3 digits after comma -> decimal (18602,37500 -> 18602.375)
                if parts[0] == "0" or len(parts[1]) in (1, 2) or len(parts[1]) > 3:
                    clean = clean.replace(",", ".")
                else:
                    # Exactly 3 digits after comma with non-zero prefix -> thousands (2,500 or 6,700 or 95,942 or 623,000)
                    clean = clean.replace(",", "")
            else:
                # Multiple commas (1,234,567) -> thousands
                clean = clean.replace(",", "")
        return float(clean)

    @staticmethod
    def find_float(patterns: List[str], text: str) -> Optional[float]:
        """Try multiple patterns, return first numeric match as float with international format support."""
        for pat in patterns:
            m = re.search(pat, text, re.IGNORECASE)
            if m:
                try:
                    raw = m.group(1).strip()
                    return BaseExtractor.parse_numeric_str(raw)
                except (IndexError, ValueError):
                    pass
        return None

    @staticmethod
    def find_int(patterns: List[str], text: str) -> Optional[int]:
        val = BaseExtractor.find_float(patterns, text)
        return int(val) if val is not None else None

    @staticmethod
    def normalize_currency(text: str) -> Optional[str]:
        """Detect currency code from text, prioritizing total lines and frequency."""
        if not text:
            return None

        # 1. Check currency explicitly adjacent to total / invoice amount
        total_curr_match = re.search(
            r"(?:Total|Invoice\s+amount|Payment\s+amount|Amount\s+due|Grand\s+Total|Total\s+Value)[^\n]*?\b(EUR|USD|GBP|EGP|CNY|JPY|AED|SAR|€|\$|£|¥)\b",
            text,
            re.IGNORECASE,
        )
        if total_curr_match:
            code = total_curr_match.group(1).upper()
            symbol_map = {"€": "EUR", "$": "USD", "£": "GBP", "¥": "CNY"}
            return symbol_map.get(code, code)

        # 2. Check suffix after numeric amounts (e.g. "15,375.50 EUR" or "37.741,00 EUR" or "Amount(USD)")
        amount_suffix_match = re.search(
            r"(?:\b\d{1,3}(?:[.,]\d{3})*(?:[.,]\d{2,5})?\s*(EUR|USD|GBP|EGP|CNY|JPY|AED|SAR|€|\$|£|¥)\b|\((USD|EUR|GBP|EGP|CNY)\))",
            text,
            re.IGNORECASE,
        )
        if amount_suffix_match:
            code = (amount_suffix_match.group(1) or amount_suffix_match.group(2)).upper()
            symbol_map = {"€": "EUR", "$": "USD", "£": "GBP", "¥": "CNY"}
            return symbol_map.get(code, code)

        # 3. Frequency count across the document
        text_upper = text.upper()
        currencies = ["EUR", "USD", "GBP", "EGP", "CNY", "JPY", "AED", "SAR"]
        counts = {c: len(re.findall(rf"\b{c}\b", text_upper)) for c in currencies}
        sorted_by_freq = sorted(counts.items(), key=lambda x: x[1], reverse=True)
        if sorted_by_freq and sorted_by_freq[0][1] > 0:
            return sorted_by_freq[0][0]

        return None

    @staticmethod
    def normalize_incoterms(text: str) -> Optional[str]:
        """Extract Incoterm from text, recognizing full text expansions."""
        if not text:
            return None

        # 1. Full terms mapping
        if re.search(r"\bEX[\s\-]*(?:WORKS|WORK)(?:\s+EXTRA\s+UE)?\b", text, re.IGNORECASE):
            return "EXW"
        if re.search(r"\bFREE\s+ON\s+BOARD\b", text, re.IGNORECASE):
            return "FOB"
        if re.search(r"\bCOST\s+(?:AND|&)\s+FREIGHT\b", text, re.IGNORECASE):
            return "CFR"
        if re.search(r"\bCOST\s*,?\s*INSURANCE\s+(?:AND|&)\s+FREIGHT\b", text, re.IGNORECASE):
            return "CIF"
        if re.search(r"\bDELIVERED\s+DUTY\s+PAID\b", text, re.IGNORECASE):
            return "DDP"
        if re.search(r"\bDELIVERED\s+AT\s+PLACE\b", text, re.IGNORECASE):
            return "DAP"
        if re.search(r"\bFREE\s+CARRIER\b", text, re.IGNORECASE):
            return "FCA"

        # 2. Standard 3-letter codes
        pattern = r"\b(FOB|CIF|CFR|EXW|DAP|DDP|FCA|CPT|CIP|DAT|FAS)\b"
        m = re.search(pattern, text, re.IGNORECASE)
        return m.group(1).upper() if m else None

    @staticmethod
    def normalize_container_type(text: str) -> Optional[str]:
        """Normalize container size/type."""
        for code in ["40HC", "40'HC", "40 HC", "40HQ", "40 HQ"]:
            if code.replace("'", "").replace(" ", "").upper() in text.upper().replace("'", "").replace(" ", ""):
                return "40HC"
        if re.search(r"40['\s]?(?:ft|foot|feet)?", text, re.IGNORECASE):
            return "40GP"
        if re.search(r"20['\s]?(?:ft|foot|feet)?", text, re.IGNORECASE):
            return "20GP"
        return None
