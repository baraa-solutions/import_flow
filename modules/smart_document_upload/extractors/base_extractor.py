"""
Smart Document Upload — Base Extractor
Abstract base class for all module-specific field extractors.
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext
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
            or extracted.get("verification_status") == "mismatch"
        ):
            score = min(score, 0.75)
        return score

    @staticmethod
    def _to_decimal(val: Any) -> Optional[Decimal]:
        if val is None or isinstance(val, bool):
            return None
        try:
            return Decimal(str(val).strip())
        except (InvalidOperation, ValueError, TypeError):
            return None

    @staticmethod
    def verify_items_sum_status(extracted: Dict[str, Any]) -> Dict[str, Any]:
        """
        Strictly verifies whether the sum of extracted line item totals matches the document header total
        using exact Decimal arithmetic and currency-precision rounding tolerance only (never percentage tolerance).

        Distinguishes three explicit states:
          - ``"matched"``: line totals sum matches header total within currency-rounding tolerance.
          - ``"mismatch"``: line totals sum differs from header total beyond tolerance (includes structured warning).
          - ``"unverifiable"``: missing items, missing header total, or missing line totals (NEVER treated as matched).
        """
        # Allow enough significant digits for sums of 48-digit amounts and advances.
        with localcontext() as ctx:
            ctx.prec = max(ctx.prec, 104)
            return BaseExtractor._verify_invoice_lines(extracted)

    @staticmethod
    def _verify_invoice_lines(extracted: Dict[str, Any]) -> Dict[str, Any]:
        if not isinstance(extracted, dict):
            return {"status": "unverifiable", "reason": "invalid_payload", "warning": None}
        items = extracted.get("items") or []
        if not isinstance(items, list) or not items:
            return {"status": "unverifiable", "reason": "missing_items", "warning": None}

        net_after_advance = extracted.get("amount_is_net_after_advance") is True
        header_total: Optional[Decimal] = None
        header_key = ""
        for key in ("total_amount", "invoice_value", "subtotal"):
            dec = BaseExtractor._to_decimal(extracted.get(key))
            if dec is not None and dec.is_finite() and (dec > 0 or (dec == 0 and net_after_advance)):
                header_total = dec
                header_key = key
                break
        if header_total is None:
            return {"status": "unverifiable", "reason": "missing_header_total", "warning": None}

        # Invoice items are valued before settlement of an explicitly deducted advance.
        # Origin tax is already included in the printed price and is never added again.
        if net_after_advance:
            advance = BaseExtractor._to_decimal(extracted.get("advance_deducted_amount"))
            if advance is None or not advance.is_finite() or advance <= 0:
                return {"status": "unverifiable", "reason": "invalid_advance", "warning": None}
            header_total += advance

        sum_net = Decimal("0")
        sum_customs = Decimal("0")
        net_line_count = 0
        customs_line_count = 0
        for it in items:
            if not isinstance(it, dict):
                continue
            tp = it.get("total_price")
            if tp is None:
                tp = it.get("net_price")
            if tp is None:
                tp = it.get("amount")
            dec_tp = BaseExtractor._to_decimal(tp)
            if dec_tp is not None:
                sum_net += dec_tp
                net_line_count += 1
            dec_cv = BaseExtractor._to_decimal(it.get("customs_value"))
            if dec_cv is not None:
                sum_customs += dec_cv
                customs_line_count += 1

        if net_line_count == 0 and customs_line_count == 0:
            return {"status": "unverifiable", "reason": "missing_line_totals", "warning": None}

        # Strict currency-precision rounding bound: max 0.01 per valid line (capped at 1.00).
        # Never uses a percentage of header_total (e.g., 283.53 on 60,000 is ALWAYS a mismatch).
        def _line_tol(count: int) -> Decimal:
            return min(Decimal("1.00"), max(Decimal("0.01"), Decimal("0.01") * count))

        net_tol = _line_tol(net_line_count)
        cv_tol = _line_tol(customs_line_count)
        net_ok = net_line_count > 0 and abs(sum_net - header_total) <= net_tol
        cv_ok = customs_line_count > 0 and abs(sum_customs - header_total) <= cv_tol
        if net_ok or cv_ok:
            return {"status": "matched", "reason": None, "warning": None}

        compare_sum = sum_customs if customs_line_count > 0 else sum_net
        tol = cv_tol if customs_line_count > 0 else net_tol
        q2 = Decimal("0.01")
        diff = (header_total - compare_sum).quantize(q2, rounding=ROUND_HALF_UP)
        header_r = header_total.quantize(q2, rounding=ROUND_HALF_UP)
        net_r = sum_net.quantize(q2, rounding=ROUND_HALF_UP)
        cv_r = sum_customs.quantize(q2, rounding=ROUND_HALF_UP) if customs_line_count > 0 else None
        warn = {
            "code": "ITEMS_TOTAL_MISMATCH",
            "header_field": header_key,
            "header_total": float(header_r),
            "items_total": float(net_r),
            "items_customs_total": float(cv_r) if cv_r is not None else None,
            "difference": float(diff),
            "tolerance": float(tol),
            "message": (
                f"Items sum ({net_r}) does not match {header_key} "
                f"({header_r}); diff={diff}. Manual review required — no auto-correction applied."
            ),
        }
        return {"status": "mismatch", "reason": "total_difference_exceeds_precision_tolerance", "warning": warn}

    @staticmethod
    def evaluate_items_sum_consistency(extracted: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Checks whether the sum of extracted line item totals matches the document header total
        without auto-correcting any value.

        Returns a structured warning dict when a mismatch is detected, or None when matched
        or unverifiable. Use ``verify_items_sum_status`` when you need to distinguish
        ``"unverifiable"`` from ``"matched"``.
        """
        return BaseExtractor.verify_items_sum_status(extracted)["warning"]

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
