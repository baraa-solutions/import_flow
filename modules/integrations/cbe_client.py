from __future__ import annotations

import csv
import io
import math
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from html import unescape
from typing import Any, Dict, List, Optional, Tuple

import httpx
import openpyxl

CBE_DAILY_RATES_URL_EN = "https://www.cbe.org.eg/en/economic-research/statistics/cbe-exchange-rates"
CBE_DAILY_RATES_URL_AR = "https://www.cbe.org.eg/ar/economic-research/statistics/cbe-exchange-rates"

_BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9,ar;q=0.8",
}

_ARABIC_INDIC_TRANS = str.maketrans("٠١٢٣٤٥٦٧٨٩٫٬", "0123456789.,")
_ARABIC_DIACRITICS_RE = re.compile(r"[\u064B-\u065F\u0670\u0640]")
_ARABIC_PRESENTATION_FORM_RE = re.compile(r"[\uFB50-\uFDFB\uFDFD-\uFDFF\uFE70-\uFEFF]")
_PDF_DATE_TOKEN_RE = re.compile(r"(?<!\d)(?:\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{4})(?!\d)")
_PDF_DECIMAL_RATE_RE = re.compile(r"(?<!\d)\d+(?:,\d{3})*\.\d+(?!\d)")
_NUMERIC_TOKEN_RE = re.compile(r"^[+\-\u2212]?\d[\d.,:/\-]*%?$")
_TAG_RE = re.compile(r"<[^>]+>")


class CbeFetchError(Exception):
    """Raised when CBE rates cannot be fetched or parsed."""

    code: str = "CBE_FETCH_ERROR"


class CbeMissingDateError(CbeFetchError):
    """Raised when a CBE file/page has no valid explicit effective date."""

    code: str = "CBE_EFFECTIVE_DATE_MISSING"


@dataclass(frozen=True)
class CbeRateEntry:
    currency_code: str
    currency_name: str
    sell_rate: Decimal
    buy_rate: Optional[Decimal]
    effective_date: date
    unit_divisor: int = 1


@dataclass(frozen=True)
class CbeFetchResult:
    source: str  # "CBE_LIVE" | "CBE_EXCEL"
    effective_date: date
    entries: List[CbeRateEntry]


# (iso_code, default_name, symbol, decimal_places, default_divisor)
_CURRENCY_SPECS: Dict[str, Tuple[str, str, str, int, int]] = {
    "USD": ("USD", "US Dollar", "$", 2, 1),
    "EUR": ("EUR", "Euro", "€", 2, 1),
    "GBP": ("GBP", "British Pound", "£", 2, 1),
    "CAD": ("CAD", "Canadian Dollar", "C$", 2, 1),
    "DKK": ("DKK", "Danish Krone", "kr", 2, 1),
    "NOK": ("NOK", "Norwegian Krone", "kr", 2, 1),
    "SEK": ("SEK", "Swedish Krona", "kr", 2, 1),
    "CHF": ("CHF", "Swiss Franc", "CHF", 2, 1),
    "JPY": ("JPY", "Japanese Yen", "¥", 0, 1),
    "SAR": ("SAR", "Saudi Riyal", "SAR", 2, 1),
    "KWD": ("KWD", "Kuwaiti Dinar", "KWD", 3, 1),
    "AED": ("AED", "UAE Dirham", "AED", 2, 1),
    "AUD": ("AUD", "Australian Dollar", "A$", 2, 1),
    "BHD": ("BHD", "Bahraini Dinar", "BHD", 3, 1),
    "OMR": ("OMR", "Omani Riyal", "OMR", 3, 1),
    "QAR": ("QAR", "Qatari Riyal", "QAR", 2, 1),
    "JOD": ("JOD", "Jordanian Dinar", "JOD", 3, 1),
    "CNY": ("CNY", "Chinese Yuan", "¥", 2, 1),
    "RMB": ("CNY", "Chinese Yuan", "¥", 2, 1),
}

_LABEL_TO_CODE_AND_DIVISOR: Dict[str, Tuple[str, int]] = {
    # English labels
    "us dollar": ("USD", 1),
    "u.s. dollar": ("USD", 1),
    "euro": ("EUR", 1),
    "pound sterling": ("GBP", 1),
    "british pound": ("GBP", 1),
    "canadian dollar": ("CAD", 1),
    "danish krone": ("DKK", 1),
    "norwegian krone": ("NOK", 1),
    "swedish krona": ("SEK", 1),
    "swiss franc": ("CHF", 1),
    "japanese yen 100": ("JPY", 100),
    "100 japanese yen": ("JPY", 100),
    "japanese yen": ("JPY", 1),
    "saudi riyal": ("SAR", 1),
    "kuwaiti dinar": ("KWD", 1),
    "uae dirham": ("AED", 1),
    "australian dollar": ("AUD", 1),
    "bahraini dinar": ("BHD", 1),
    "omani riyal": ("OMR", 1),
    "qatari riyal": ("QAR", 1),
    "jordanian dinar": ("JOD", 1),
    "chinese yuan": ("CNY", 1),
    "chinese yuan renminbi": ("CNY", 1),
    # Normalized Arabic labels (with and without definite article "ال")
    "دولار امريكي": ("USD", 1),
    "الدولار الامريكي": ("USD", 1),
    "يورو": ("EUR", 1),
    "اليورو": ("EUR", 1),
    "جنيه استرليني": ("GBP", 1),
    "الجنيه الاسترليني": ("GBP", 1),
    "دولار كندي": ("CAD", 1),
    "الدولار الكندي": ("CAD", 1),
    "كرون دانمركي": ("DKK", 1),
    "الكرون الدانمركي": ("DKK", 1),
    "كرون نرويجي": ("NOK", 1),
    "الكرون النرويجي": ("NOK", 1),
    "كرون سويدي": ("SEK", 1),
    "الكرون السويدي": ("SEK", 1),
    "فرنك سويسري": ("CHF", 1),
    "الفرنك السويسري": ("CHF", 1),
    "100 ين ياباني": ("JPY", 100),
    "100 الين الياباني": ("JPY", 100),
    "ين ياباني 100": ("JPY", 100),
    "الين الياباني 100": ("JPY", 100),
    "ين ياباني": ("JPY", 1),
    "الين الياباني": ("JPY", 1),
    "ريال سعودي": ("SAR", 1),
    "الريال السعودي": ("SAR", 1),
    "دينار كويتي": ("KWD", 1),
    "الدينار الكويتي": ("KWD", 1),
    "درهم اماراتي": ("AED", 1),
    "الدرهم الاماراتي": ("AED", 1),
    "درهم الامارات": ("AED", 1),
    "دولار استرالي": ("AUD", 1),
    "الدولار الاسترالي": ("AUD", 1),
    "دينار البحرين": ("BHD", 1),
    "دينار بحريني": ("BHD", 1),
    "الدينار البحريني": ("BHD", 1),
    "ريال عماني": ("OMR", 1),
    "الريال العماني": ("OMR", 1),
    "ريال قطري": ("QAR", 1),
    "الريال القطري": ("QAR", 1),
    "دينار اردني": ("JOD", 1),
    "الدينار الاردني": ("JOD", 1),
    "يوان صيني": ("CNY", 1),
    "اليوان الصيني": ("CNY", 1),
}


def get_currency_spec(code: str) -> Tuple[str, str, str, int, int]:
    """Returns (iso_code, name, symbol, decimal_places, default_divisor)."""
    upper = code.upper().strip()
    return _CURRENCY_SPECS.get(upper, (upper, f"{upper} Currency", upper, 2, 1))


def _normalize_label(text: Any) -> str:
    if text is None:
        return ""
    s = str(text).strip()
    s = s.replace("\uFDFC", "ريال")
    s = unicodedata.normalize("NFKC", s)
    s = _ARABIC_DIACRITICS_RE.sub("", s)
    s = (
        s.replace("أ", "ا")
        .replace("إ", "ا")
        .replace("آ", "ا")
        .replace("ى", "ي")
        .replace("ی", "ي")  # U+06CC Farsi Yeh (emitted by NFKC from U+FBFE/U+FDFC)
        .replace("ئ", "ي")
        .replace("ة", "ه")
        .replace("ھ", "ه")  # U+06BE Heh Doachashmee (emitted by NFKC from U+FBAB)
        .replace("ک", "ك")  # U+06A9 Keheh -> Arabic Kaf
        .replace("ؤ", "و")
    )
    s = re.sub(r"\s+", " ", s).strip().lower()
    return s


def _normalize_pdf_cell(value: Any) -> str:
    """Normalizes a PDF cell string, safely reversing RTL Arabic presentation forms.

    Only reverses text containing Unicode Arabic Presentation Forms
    (U+FB50–U+FDFF / U+FE70–U+FEFF), which pdfplumber extracts in visual LTR
    order from RTL Arabic PDFs exported by the CBE portal.
    Reverses characters BEFORE NFKC so ligatures like U+FDFC (﷼ -> ريال) and
    U+FEFB (ﻻ -> لا) expand in the correct logical order, while keeping numeric
    and date tokens intact. Normal English and logical-order Arabic strings are
    never reversed.
    """
    if value is None:
        return ""
    s = str(value).strip()
    if not s:
        return ""
    if not _ARABIC_PRESENTATION_FORM_RE.search(s):
        return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", s)).strip()

    tokens = s.split()
    out: List[str] = []
    for tok in reversed(tokens):
        if _NUMERIC_TOKEN_RE.match(tok) or (tok.isascii() and not _ARABIC_PRESENTATION_FORM_RE.search(tok)):
            out.append(tok)
        else:
            out.append(unicodedata.normalize("NFKC", tok[::-1]))
    return re.sub(r"\s+", " ", " ".join(out)).strip()


def _resolve_currency(label: Any) -> Optional[Tuple[str, int]]:
    """Resolves a CBE currency label or ISO code to (iso_code, unit_divisor)."""
    if label is None:
        return None
    raw = str(label).strip()
    if not raw:
        return None

    upper = raw.upper()
    if len(upper) == 3 and upper.isalpha() and upper in _CURRENCY_SPECS:
        spec = _CURRENCY_SPECS[upper]
        return spec[0], spec[4]

    norm = _normalize_label(raw)
    if norm in _LABEL_TO_CODE_AND_DIVISOR:
        return _LABEL_TO_CODE_AND_DIVISOR[norm]

    # Check if label contains an ISO code like "USD - US Dollar"
    iso_match = re.search(r"\b([A-Z]{3})\b", upper)
    if iso_match and iso_match.group(1) in _CURRENCY_SPECS:
        spec = _CURRENCY_SPECS[iso_match.group(1)]
        divisor = 100 if ("100" in norm and spec[0] == "JPY") else spec[4]
        return spec[0], divisor

    # Substring fallback for slight CBE label variations
    for key, val in _LABEL_TO_CODE_AND_DIVISOR.items():
        if key in norm:
            return val

    return None


def _parse_rate_number(value: Any) -> Optional[Decimal]:
    """Parses a CBE rate directly into Decimal without rounding or float round-trips.

    Note: openpyxl may yield Python float objects for numeric Excel cells; in that
    case Decimal(str(value)) avoids binary float representation noise.
    """
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, Decimal):
        return value if value.is_finite() and value > 0 else None
    if isinstance(value, int):
        dec = Decimal(value)
        return dec if dec > 0 else None
    if isinstance(value, float):
        if not math.isfinite(value) or value <= 0:
            return None
        dec = Decimal(str(value))
        return dec if dec.is_finite() and dec > 0 else None

    s = str(value).translate(_ARABIC_INDIC_TRANS).strip()
    if not s or s in {"-", "—", "N/A", "null"}:
        return None
    s = re.sub(r"[^\d.,\-]", "", s).replace(",", "")
    if not s:
        return None
    try:
        dec = Decimal(s)
        return dec if dec.is_finite() and dec > 0 else None
    except InvalidOperation:
        return None


def _parse_cbe_date(value: Any) -> Optional[date]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value

    s = str(value).translate(_ARABIC_INDIC_TRANS).strip()
    if not s:
        return None

    # Match YYYY-MM-DD or YYYY/MM/DD (strictly anchored — no partial digit matches)
    iso_m = re.search(r"(?<!\d)(\d{4})[-/](\d{1,2})[-/](\d{1,2})(?!\d)", s)
    if iso_m:
        try:
            return date(int(iso_m.group(1)), int(iso_m.group(2)), int(iso_m.group(3)))
        except ValueError:
            return None

    # CBE strictly uses DD/MM/YYYY — never flip invalid DMY dates into MDY
    dmy_m = re.search(r"(?<!\d)(\d{1,2})[-/](\d{1,2})[-/](\d{4})(?!\d)", s)
    if dmy_m:
        day, month, year = int(dmy_m.group(1)), int(dmy_m.group(2)), int(dmy_m.group(3))
        try:
            return date(year, month, day)
        except ValueError:
            return None

    return None


def _extract_page_date(text: str) -> Optional[date]:
    """Extracts an explicit labeled page date.

    If a labeled date pattern matches a date-shaped token that is invalid,
    raise CbeMissingDateError immediately instead of falling through to a
    different date elsewhere on the page (e.g. a footer).
    """
    normalized = text.translate(_ARABIC_INDIC_TRANS)
    patterns = [
        r"Rates\s+for\s+Date\s*:\s*([0-9]+[-/][0-9]+[-/][0-9]+)",
        r"الأسعار\s+لتاريخ\s*:\s*([0-9]+[-/][0-9]+[-/][0-9]+)",
        r"Date\s*:\s*([0-9]+[-/][0-9]+[-/][0-9]+)",
    ]
    for pat in patterns:
        m = re.search(pat, normalized, re.IGNORECASE)
        if m:
            raw = m.group(1)
            parsed = _parse_cbe_date(raw)
            if parsed is None:
                raise CbeMissingDateError(
                    f"تاريخ السريان المعلن في صفحة البنك المركزي غير صالح: '{raw}'."
                )
            return parsed
    return None


def _strip_html(fragment: str) -> str:
    txt = _TAG_RE.sub(" ", fragment)
    txt = unescape(txt)
    return re.sub(r"\s+", " ", txt).strip()


def _parse_table_rows(rows: List[List[Any]], fallback_date: Optional[date], source: str) -> CbeFetchResult:
    header_idx: Optional[int] = None
    col_map: Dict[str, int] = {}
    detected_date = fallback_date

    for idx, row in enumerate(rows[:25]):
        norm_cells = [_normalize_label(c) for c in row]
        if detected_date is None:
            for cell in row:
                d = _parse_cbe_date(cell)
                if d:
                    detected_date = d
                    break

        curr_col = next(
            (i for i, c in enumerate(norm_cells) if c in {"currency", "العمله", "عمله", "currency code", "كود العمله"}),
            None,
        )
        sell_col = next(
            (i for i, c in enumerate(norm_cells) if c in {"sell", "بيع", "سعر البيع", "cbe sell"}),
            None,
        )
        if curr_col is not None and sell_col is not None:
            header_idx = idx
            col_map["currency"] = curr_col
            col_map["sell"] = sell_col
            buy_col = next(
                (i for i, c in enumerate(norm_cells) if c in {"buy", "شراء", "سعر الشراء", "cbe buy"}),
                None,
            )
            if buy_col is not None:
                col_map["buy"] = buy_col
            date_col = next(
                (i for i, c in enumerate(norm_cells) if c in {"date", "التاريخ", "تاريخ"}),
                None,
            )
            if date_col is not None:
                col_map["date"] = date_col
            break

    if header_idx is None:
        raise CbeFetchError(
            "تعذر العثور على أعمدة جدول البنك المركزي (العملة / بيع). تأكد من أن الملف مصدر من البنك المركزي."
        )

    eff_fallback = detected_date
    deduped: Dict[Tuple[str, date], CbeRateEntry] = {}

    for row in rows[header_idx + 1:]:
        if not row or all(c is None or str(c).strip() == "" for c in row):
            continue

        curr_idx = col_map["currency"]
        sell_idx = col_map["sell"]
        if curr_idx >= len(row) or sell_idx >= len(row):
            continue

        resolved = _resolve_currency(row[curr_idx])
        if not resolved:
            continue
        iso_code, divisor = resolved

        raw_sell = _parse_rate_number(row[sell_idx])
        if raw_sell is None:
            continue

        # Defensive guard: if CBE reports 100 JPY (e.g. 33.70) under a label without "100",
        # or already unit-normalized (0.3370), apply divisor cleanly.
        if iso_code == "JPY" and divisor == 1 and raw_sell > Decimal("10"):
            divisor = 100

        divisor_dec = Decimal(divisor)
        sell_rate = raw_sell / divisor_dec

        buy_rate: Optional[Decimal] = None
        if "buy" in col_map and col_map["buy"] < len(row):
            raw_buy = _parse_rate_number(row[col_map["buy"]])
            if raw_buy is not None:
                buy_rate = raw_buy / divisor_dec

        row_date: Optional[date] = eff_fallback
        if "date" in col_map and col_map["date"] < len(row):
            raw_date_cell = row[col_map["date"]]
            if raw_date_cell is not None and str(raw_date_cell).strip() != "":
                parsed_row_date = _parse_cbe_date(raw_date_cell)
                if parsed_row_date is None:
                    raise CbeMissingDateError(
                        f"تاريخ السريان غير صالح في صف العملة {iso_code}: '{raw_date_cell}'."
                    )
                row_date = parsed_row_date
        if row_date is None:
            raise CbeMissingDateError(
                "ملف البنك المركزي لا يحتوي على تاريخ سريان صالح. لا يمكن الاستيراد بدون تاريخ صريح."
            )

        _, default_name, _, _, _ = get_currency_spec(iso_code)
        deduped[(iso_code, row_date)] = CbeRateEntry(
            currency_code=iso_code,
            currency_name=default_name,
            sell_rate=sell_rate,
            buy_rate=buy_rate,
            effective_date=row_date,
            unit_divisor=divisor,
        )

    entries = list(deduped.values())
    if not entries:
        raise CbeFetchError(
            "لم يتم استخراج أي أسعار بيع صالحة من بيانات البنك المركزي."
        )

    latest_date = max(e.effective_date for e in entries)
    return CbeFetchResult(source=source, effective_date=latest_date, entries=entries)


def parse_cbe_html(html_text: str, source: str = "CBE_LIVE") -> CbeFetchResult:
    """Parses CBE daily or historical HTML table and extracts Sell rates."""
    if not html_text or "Request Rejected" in html_text:
        raise CbeFetchError(
            "تم رفض الطلب من حماية موقع البنك المركزي (WAF). يرجى استخدام رفع ملف Excel من البنك المركزي أو التعديل اليدوي."
        )

    tables = re.findall(r"<table[^>]*>.*?</table>", html_text, re.DOTALL | re.IGNORECASE)
    if not tables:
        raise CbeFetchError(
            "لم يتم العثور على جدول أسعار الصرف في صفحة البنك المركزي."
        )

    page_date = _extract_page_date(html_text)
    missing_date_error: Optional[CbeMissingDateError] = None
    last_error: Optional[Exception] = None

    for table_html in tables:
        raw_rows = re.findall(r"<tr[^>]*>(.*?)</tr>", table_html, re.DOTALL | re.IGNORECASE)
        parsed_rows: List[List[str]] = []
        for tr in raw_rows:
            cells = re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", tr, re.DOTALL | re.IGNORECASE)
            if cells:
                parsed_rows.append([_strip_html(c) for c in cells])
        if not parsed_rows:
            continue
        try:
            return _parse_table_rows(parsed_rows, fallback_date=page_date, source=source)
        except CbeMissingDateError as exc:
            if missing_date_error is None:
                missing_date_error = exc
            last_error = exc
        except CbeFetchError as exc:
            last_error = exc

    raise missing_date_error or last_error or CbeFetchError("تعذر قراءة جدول أسعار الصرف من صفحة البنك المركزي.")


def fetch_live_rates(timeout: float = 15.0) -> CbeFetchResult:
    """Fetches today's official exchange rates directly from the Central Bank of Egypt."""
    last_error: Optional[Exception] = None
    for url in (CBE_DAILY_RATES_URL_EN, CBE_DAILY_RATES_URL_AR):
        try:
            response = httpx.get(
                url,
                headers=_BROWSER_HEADERS,
                timeout=timeout,
                follow_redirects=True,
            )
            if response.status_code >= 400 or "Request Rejected" in response.text:
                last_error = CbeFetchError(
                    "موقع البنك المركزي رفض الاتصال التلقائي (حماية أمنية). يمكنك رفع ملف Excel من البنك المركزي أو التعديل اليدوي."
                )
                continue
            return parse_cbe_html(response.text, source="CBE_LIVE")
        except CbeFetchError as exc:
            last_error = exc
        except httpx.HTTPError:
            last_error = CbeFetchError(
                "تعذر الاتصال بموقع البنك المركزي المصري. تحقق من الإنترنت أو استخدم رفع ملف Excel / التعديل اليدوي."
            )

    raise last_error or CbeFetchError("تعذر جلب أسعار الصرف من البنك المركزي.")


def _extract_pdf_text_rows(text: str) -> List[List[str]]:
    """Extracts structured table rows from pdfplumber extracted page text lines.

    Handles both LTR (e.g. `Date Currency Buy Sell`) and RTL visual-order lines
    (e.g. `sell buy currency date` with Arabic presentation forms).
    """
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    header_roles: Optional[List[str]] = None
    header_start_idx: Optional[int] = None

    single_role_map = {
        "date": "date",
        "التاريخ": "date",
        "تاريخ": "date",
        "currency": "currency",
        "العمله": "currency",
        "عمله": "currency",
        "buy": "buy",
        "شراء": "buy",
        "sell": "sell",
        "بيع": "sell",
    }
    bigram_role_map = {
        "currency code": "currency",
        "كود العمله": "currency",
        "سعر الشراء": "buy",
        "cbe buy": "buy",
        "سعر البيع": "sell",
        "cbe sell": "sell",
    }

    for idx, line in enumerate(lines[:30]):
        raw_tokens = line.split()
        norm_tokens = [_normalize_label(_normalize_pdf_cell(t)) for t in raw_tokens]
        roles: List[str] = []
        i = 0
        while i < len(norm_tokens):
            if i + 1 < len(norm_tokens):
                bg = f"{norm_tokens[i]} {norm_tokens[i + 1]}"
                if bg in bigram_role_map:
                    roles.append(bigram_role_map[bg])
                    i += 2
                    continue
            if norm_tokens[i] in single_role_map:
                roles.append(single_role_map[norm_tokens[i]])
            i += 1
        if "currency" in roles and "sell" in roles:
            header_roles = roles
            header_start_idx = idx
            break

    if header_roles is None or header_start_idx is None:
        return []

    role_to_header = {
        "date": "Date",
        "currency": "Currency",
        "buy": "Buy",
        "sell": "Sell",
    }
    has_buy = "buy" in header_roles
    has_date = "date" in header_roles
    rate_order = [r for r in header_roles if r in {"buy", "sell"}]
    rows: List[List[str]] = [[role_to_header[r] for r in header_roles]]

    for line in lines[header_start_idx + 1:]:
        line_ascii_digits = line.translate(_ARABIC_INDIC_TRANS)
        date_val = ""
        remainder = line
        if has_date:
            dm = _PDF_DATE_TOKEN_RE.search(line_ascii_digits)
            if dm:
                date_val = dm.group(0)
                start, end = dm.span()
                remainder = line[:start] + " " + line[end:]

        rem_ascii_digits = remainder.translate(_ARABIC_INDIC_TRANS)
        rate_matches = list(_PDF_DECIMAL_RATE_RE.finditer(rem_ascii_digits))
        expected_rates = len(rate_order)
        if len(rate_matches) < expected_rates:
            continue

        # Take the expected number of rate tokens matching left-to-right visual order
        selected_rates = rate_matches[:expected_rates]
        rate_values = [m.group(0) for m in selected_rates]
        # Blank out matched rate spans from right to left to preserve offsets
        curr_chars = list(remainder)
        for m in reversed(selected_rates):
            curr_chars[m.start():m.end()] = [" "] * (m.end() - m.start())
        curr_text = _normalize_pdf_cell("".join(curr_chars))
        if not curr_text:
            continue

        rate_map = dict(zip(rate_order, rate_values))
        row: List[str] = []
        for r in header_roles:
            if r == "date":
                row.append(date_val)
            elif r == "currency":
                row.append(curr_text)
            else:
                row.append(rate_map[r])
        rows.append(row)

    return rows


def parse_cbe_pdf(file_bytes: bytes, source: str = "CBE_EXCEL") -> CbeFetchResult:
    """Parses a CBE exported PDF file using pdfplumber and extracts official Sell rates.

    Handles reversed RTL Arabic presentation-form text (including U+FDFC Rial ligature)
    and compares table-based extraction against text-line extraction so rows omitted
    by alternating shading in pdfplumber.extract_tables() are never lost.
    """
    if not file_bytes:
        raise CbeFetchError("الملف المرفوع فارغ.")

    try:
        import pdfplumber
    except ImportError as exc:
        raise CbeFetchError("مكتبة قراءة ملفات PDF (pdfplumber) غير متوفرة.") from exc

    all_table_rows: List[List[str]] = []
    all_text_parts: List[str] = []
    try:
        with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
            for page in pdf.pages:
                tables = page.extract_tables() or []
                for table in tables:
                    for raw_row in table:
                        if not raw_row:
                            continue
                        all_table_rows.append([_normalize_pdf_cell(c) for c in raw_row])
                page_text = page.extract_text() or ""
                if page_text.strip():
                    all_text_parts.append(page_text)
    except CbeFetchError:
        raise
    except Exception as exc:
        raise CbeFetchError(f"تعذر فتح ملف PDF: {exc}") from exc

    full_text = "\n".join(all_text_parts)
    normalized_full_text = "\n".join(_normalize_pdf_cell(ln) for ln in full_text.splitlines())
    page_date = _extract_page_date(normalized_full_text)

    candidates: List[CbeFetchResult] = []
    missing_date_error: Optional[CbeMissingDateError] = None
    last_error: Optional[Exception] = None

    if all_table_rows:
        try:
            candidates.append(_parse_table_rows(all_table_rows, fallback_date=page_date, source=source))
        except CbeMissingDateError as exc:
            if missing_date_error is None:
                missing_date_error = exc
            last_error = exc
        except CbeFetchError as exc:
            last_error = exc

    text_rows = _extract_pdf_text_rows(full_text)
    if text_rows:
        try:
            candidates.append(_parse_table_rows(text_rows, fallback_date=page_date, source=source))
        except CbeMissingDateError as exc:
            if missing_date_error is None:
                missing_date_error = exc
            last_error = exc
        except CbeFetchError as exc:
            last_error = exc

    if candidates:
        # Prefer the candidate yielding more parsed currency rows (tie-break: table extraction)
        return max(candidates, key=lambda res: len(res.entries))

    raise missing_date_error or last_error or CbeFetchError(
        "ملف PDF لا يحتوي على جدول أسعار بنك مركزي صالح (الأعمدة المطلوبة: العملة / بيع)."
    )


def parse_cbe_excel(file_bytes: bytes, filename: str = "") -> CbeFetchResult:
    """
    Parses an exported CBE Excel (.xlsx), HTML-disguised .xls, CSV, or PDF file
    and extracts official Sell rates.
    """
    if not file_bytes:
        raise CbeFetchError("الملف المرفوع فارغ.")

    stripped = file_bytes.lstrip()

    # 0. PDF exported from CBE portal (%PDF- magic bytes or .pdf extension)
    if stripped.startswith(b"%PDF-") or filename.lower().endswith(".pdf"):
        return parse_cbe_pdf(file_bytes, source="CBE_EXCEL")

    # 1. HTML-wrapped .xls or .html exported from CBE portal
    if stripped[:256].lower().startswith((b"<html", b"<!doctype", b"<table", b"\xef\xbb\xbf<")):
        text = file_bytes.decode("utf-8-sig", errors="replace")
        return parse_cbe_html(text, source="CBE_EXCEL")

    # 2. Standard .xlsx (OpenXML ZIP archive starts with PK\x03\x04)
    if stripped.startswith(b"PK\x03\x04") or filename.lower().endswith(".xlsx"):
        try:
            wb = openpyxl.load_workbook(io.BytesIO(file_bytes), data_only=True, read_only=True)
        except Exception as exc:
            raise CbeFetchError(f"تعذر فتح ملف الإكسل (.xlsx): {exc}") from exc

        missing_date_error: Optional[CbeMissingDateError] = None
        last_error: Optional[Exception] = None
        try:
            for ws in wb.worksheets:
                rows = [list(r) for r in ws.iter_rows(values_only=True)]
                if not rows:
                    continue
                try:
                    return _parse_table_rows(rows, fallback_date=None, source="CBE_EXCEL")
                except CbeMissingDateError as exc:
                    if missing_date_error is None:
                        missing_date_error = exc
                    last_error = exc
                except CbeFetchError as exc:
                    last_error = exc
        finally:
            wb.close()

        raise missing_date_error or last_error or CbeFetchError(
            "ملف الإكسل لا يحتوي على جدول أسعار بنك مركزي صالح (الأعمدة المطلوبة: العملة / بيع)."
        )

    # 3. CSV / TSV fallback
    if filename.lower().endswith((".csv", ".tsv")) or b"," in stripped[:1024] or b"\t" in stripped[:1024]:
        text = file_bytes.decode("utf-8-sig", errors="replace")
        try:
            dialect = csv.Sniffer().sniff(text[:2048], delimiters=",\t;")
        except csv.Error:
            dialect = csv.excel
        rows = list(csv.reader(io.StringIO(text), dialect=dialect))
        if rows:
            return _parse_table_rows(rows, fallback_date=None, source="CBE_EXCEL")

    raise CbeFetchError(
        "صيغة الملف غير مدعومة. يرجى رفع ملف Excel (.xlsx / .xls) أو PDF أو HTML/CSV مصدر من البنك المركزي."
    )
