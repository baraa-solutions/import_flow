"""
Shared Amount to Words & Word Amount Parser (Pure Python)
Modules / Common / amount_words.py
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Dict, Optional, Tuple, Union

# Currencies metadata for English and Arabic rendering
_CURRENCY_CONFIG: Dict[str, Dict[str, Dict[str, str]]] = {
    "USD": {
        "en": {"major": "US Dollars", "major_singular": "US Dollar", "minor": "Cents", "minor_singular": "Cent"},
        "ar": {"major": "دولار أمريكي", "major_dual": "دولاران أمريكيان", "major_plural": "دولارات أمريكية", "minor": "سنت", "minor_plural": "سنتات"},
    },
    "EGP": {
        "en": {"major": "Egyptian Pounds", "major_singular": "Egyptian Pound", "minor": "Piastres", "minor_singular": "Piastre"},
        "ar": {"major": "جنيه مصري", "major_dual": "جنيهان مصريان", "major_plural": "جنيهات مصرية", "minor": "قرش", "minor_plural": "قروش"},
    },
    "EUR": {
        "en": {"major": "Euros", "major_singular": "Euro", "minor": "Cents", "minor_singular": "Cent"},
        "ar": {"major": "يورو", "major_dual": "يورو", "major_plural": "يورو", "minor": "سنت", "minor_plural": "سنتات"},
    },
    "GBP": {
        "en": {"major": "British Pounds", "major_singular": "British Pound", "minor": "Pence", "minor_singular": "Penny"},
        "ar": {"major": "جنيه إسترليني", "major_dual": "جنيهان إسترلينيان", "major_plural": "جنيهات إسترلينية", "minor": "بنس", "minor_plural": "بنسات"},
    },
    "CNY": {
        "en": {"major": "Chinese Yuan", "major_singular": "Chinese Yuan", "minor": "Fen", "minor_singular": "Fen"},
        "ar": {"major": "يوان صيني", "major_dual": "يوانان صينيان", "major_plural": "يوانات صينية", "minor": "فين", "minor_plural": "فين"},
    },
}

# --- English Number-to-Words Tables ---
_EN_ONES = [
    "", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine",
    "Ten", "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen",
    "Seventeen", "Eighteen", "Nineteen",
]
_EN_TENS = [
    "", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety",
]
_EN_SCALES = ["", "Thousand", "Million", "Billion", "Trillion"]


def _int_to_en_words(num: int) -> str:
    """Converts a non-negative integer into English words."""
    if num == 0:
        return "Zero"

    parts = []
    chunk_idx = 0

    while num > 0:
        chunk = num % 1000
        if chunk > 0:
            chunk_str = ""
            h = chunk // 100
            rem = chunk % 100
            if h > 0:
                chunk_str += f"{_EN_ONES[h]} Hundred"
                if rem > 0:
                    chunk_str += " "
            if rem > 0:
                if rem < 20:
                    chunk_str += _EN_ONES[rem]
                else:
                    t = rem // 10
                    o = rem % 10
                    chunk_str += _EN_TENS[t]
                    if o > 0:
                        chunk_str += f"-{_EN_ONES[o]}"
            if _EN_SCALES[chunk_idx]:
                chunk_str += f" {_EN_SCALES[chunk_idx]}"
            parts.insert(0, chunk_str.strip())
        num //= 1000
        chunk_idx += 1

    return " ".join(parts).strip()


# --- Arabic Number-to-Words Tables ---
_AR_ONES = ["", "واحد", "اثنان", "ثلاثة", "أربعة", "خمسة", "ستة", "سبعة", "ثمانية", "تسعة"]
_AR_TENS = ["", "عشرة", "عشرون", "ثلاثون", "أربعون", "خمسون", "ستون", "سبعون", "ثمانون", "تسعون"]
_AR_TEENS = [
    "عشرة", "أحد عشر", "اثنا عشر", "ثلاثة عشر", "أربعة عشر", "خمسة عشر",
    "ستة عشر", "سبعة عشر", "ثمانية عشر", "تسعة عشر",
]
_AR_HUNDREDS = [
    "", "مائة", "مائتان", "ثلاثمائة", "أربعمائة", "خمسمائة",
    "ستمائة", "سبعمائة", "ثمانمائة", "تسعمائة",
]


def _chunk_to_ar(n: int) -> str:
    """Converts 1-999 to Arabic words."""
    if n == 0:
        return ""
    parts = []
    h = n // 100
    rem = n % 100
    if h > 0:
        parts.append(_AR_HUNDREDS[h])
    if rem > 0:
        if rem < 10:
            parts.append(_AR_ONES[rem])
        elif rem < 20:
            parts.append(_AR_TEENS[rem - 10])
        else:
            t = rem // 10
            o = rem % 10
            if o > 0:
                parts.append(f"{_AR_ONES[o]} و{_AR_TENS[t]}")
            else:
                parts.append(_AR_TENS[t])
    return " و".join(parts)


def _int_to_ar_words(num: int) -> str:
    """Converts a non-negative integer into Arabic words."""
    if num == 0:
        return "صفر"

    parts = []
    # Billions
    b = (num // 1_000_000_000) % 1000
    if b > 0:
        if b == 1:
            parts.append("مليار")
        elif b == 2:
            parts.append("ملياران")
        elif 3 <= b <= 10:
            parts.append(f"{_chunk_to_ar(b)} مليارات")
        else:
            parts.append(f"{_chunk_to_ar(b)} مليار")

    # Millions
    m = (num // 1_000_000) % 1000
    if m > 0:
        if m == 1:
            parts.append("مليون")
        elif m == 2:
            parts.append("مليونان")
        elif 3 <= m <= 10:
            parts.append(f"{_chunk_to_ar(m)} ملايين")
        else:
            parts.append(f"{_chunk_to_ar(m)} مليون")

    # Thousands
    k = (num // 1000) % 1000
    if k > 0:
        if k == 1:
            parts.append("ألف")
        elif k == 2:
            parts.append("ألفان")
        elif 3 <= k <= 10:
            parts.append(f"{_chunk_to_ar(k)} آلاف")
        else:
            parts.append(f"{_chunk_to_ar(k)} ألفاً")

    # Units (0-999)
    u = num % 1000
    if u > 0:
        parts.append(_chunk_to_ar(u))

    return " و".join(parts)


def amount_to_words(
    value: Union[int, float, Decimal, str],
    currency: str = "USD",
    lang: str = "en",
) -> str:
    """
    Renders an amount in words for English or Arabic.
    Example: 39820, 'USD', 'en' -> 'Thirty-Nine Thousand Eight Hundred Twenty US Dollars and Zero Cents'
    Example: 39820, 'USD', 'ar' -> 'تسعة وثلاثون ألفاً وثمانمائة وعشرون دولار أمريكي فقط لا غير'
    """
    try:
        dec = Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except (InvalidOperation, TypeError):
        return ""

    is_negative = dec < 0
    dec = abs(dec)

    int_part = int(dec)
    fraction = int((dec - Decimal(int_part)) * 100)

    cur_code = (currency or "USD").upper().strip()
    c_meta = _CURRENCY_CONFIG.get(cur_code, {
        "en": {"major": cur_code, "major_singular": cur_code, "minor": "Cents", "minor_singular": "Cent"},
        "ar": {"major": cur_code, "major_dual": cur_code, "major_plural": cur_code, "minor": "سنت", "minor_plural": "سنتات"},
    })

    lang = (lang or "en").lower().strip()

    if lang == "ar":
        major_text = _int_to_ar_words(int_part)
        cur_name = c_meta["ar"]["major"]
        res = f"{major_text} {cur_name}"
        if fraction > 0:
            minor_text = _int_to_ar_words(fraction)
            minor_name = c_meta["ar"]["minor"]
            res += f" و{minor_text} {minor_name}"
        res += " فقط لا غير"
        if is_negative:
            res = f"سالب {res}"
        return res.strip()
    else:
        # Default English
        major_text = _int_to_en_words(int_part)
        cur_name = c_meta["en"]["major_singular"] if int_part == 1 else c_meta["en"]["major"]
        if fraction > 0:
            minor_text = _int_to_en_words(fraction)
            minor_name = c_meta["en"]["minor_singular"] if fraction == 1 else c_meta["en"]["minor"]
            res = f"{major_text} {cur_name} and {minor_text} {minor_name}"
        else:
            res = f"{major_text} {cur_name} and Zero Cents"
        if is_negative:
            res = f"Negative {res}"
        return res.strip()


# Parsing dictionaries for English words
_WORD_TO_NUM: Dict[str, int] = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
    "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
    "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
    "seventy": 70, "eighty": 80, "ninety": 90,
}
_SCALES_EN: Dict[str, int] = {
    "hundred": 100,
    "thousand": 1_000,
    "million": 1_000_000,
    "billion": 1_000_000_000,
}

# Parsing dictionaries for Arabic words
_AR_WORD_TO_NUM: Dict[str, int] = {
    "صفر": 0,
    "واحد": 1, "واحدا": 1, "احد": 1, "إحدى": 1,
    "اثنان": 2, "اثنين": 2, "اثنا": 2, "اثني": 2,
    "ثلاثة": 3, "ثلاث": 3, "ثلاثه": 3, "ثلاثا": 3,
    "اربعة": 4, "اربع": 4, "اربعة": 4, "اربعا": 4, "أربعة": 4, "أربع": 4,
    "خمسة": 5, "خمس": 5, "خمسه": 5, "خمسا": 5, "خمسة": 5,
    "ستة": 6, "ست": 6, "سته": 6, "ستا": 6,
    "سبعة": 7, "سبع": 7, "سبعه": 7, "سبعا": 7,
    "ثمانية": 8, "ثمان": 8, "ثماني": 8, "ثمانيه": 8, "ثمانيا": 8,
    "تسعة": 9, "تسع": 9, "تسعه": 9, "تسعا": 9,
    "عشرة": 10, "عشر": 10, "عشره": 10,
    "عشرون": 20, "عشرين": 20,
    "ثلاثون": 30, "ثلاثين": 30,
    "اربعون": 40, "اربعين": 40, "أربعون": 40, "أربعين": 40,
    "خمسون": 50, "خمسين": 50,
    "ستون": 60, "ستين": 60,
    "سبعون": 70, "سبعين": 70,
    "ثمانون": 80, "ثمانين": 80,
    "تسعون": 90, "تسعين": 90,
    "مائة": 100, "مائتان": 200, "مائتين": 200, "مئة": 100, "مئتان": 200, "مئتين": 200,
    "ثلاثمائة": 300, "ثلاثمئة": 300, "اربعمائة": 400, "أربعمائة": 400,
    "خمسمائة": 500, "ستمائة": 600, "سبعمائة": 700, "ثمانمائة": 800, "تسعمائة": 900,
    "الف": 1000, "الفا": 1000, "ألف": 1000, "ألفا": 1000, "ألفاً": 1000, "الفان": 2000, "الفين": 2000, "ألفان": 2000, "ألفين": 2000, "الاف": 1000, "آلاف": 1000,
    "مليون": 1_000_000, "مليونان": 2_000_000, "مليونين": 2_000_000, "ملايين": 1_000_000,
    "مليار": 1_000_000_000, "ملياران": 2_000_000_000, "مليارين": 2_000_000_000, "مليارات": 1_000_000_000,
}


def parse_amount_words(text: str) -> Decimal:
    """
    Parses a text containing numbers, words, or mixed representation into a Decimal.
    Tolerant of 'AND', 'ONLY', commas, hyphens, case, currency tags, 'فقط', 'لا غير', etc.
    Examples:
        '39,820' -> Decimal('39820')
        'USD 39,820.00' -> Decimal('39820.00')
        'Thirty-Nine Thousand Eight Hundred Twenty' -> Decimal('39820')
        'Thirty nine thousand eight hundred and twenty dollars and fifty cents' -> Decimal('39820.50')
        'تسعة وثلاثون ألفاً وثمانمائة وعشرون دولار' -> Decimal('39820')
    """
    if not text:
        return Decimal("0")

    raw = str(text).strip()

    # 1. Quick check: does the text contain formatted numeric digits without number-words?
    m_num = re.search(r'\b\d{1,3}(?:,\d{3})+(?:\.\d+)?\b|\b\d+\.\d{2}\b', raw)
    if m_num and not re.search(r'\b(thousand|hundred|million|billion|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen)\b', raw, re.I):
        try:
            return Decimal(m_num.group(0).replace(",", ""))
        except InvalidOperation:
            pass

    # Quick check for pure digits or digits with decimal
    digit_match = re.search(r"[-+]?\d{1,3}(?:,\d{3})*(?:\.\d+)?|\d+(?:\.\d+)?", raw.replace(" ", ""))
    cleaned_no_words = re.sub(r"[^\d.,\-+]", "", raw).strip(".,")
    if cleaned_no_words and not re.search(r"[a-zA-Z\u0600-\u06FF]{3,}", raw):
        try:
            val_str = cleaned_no_words.replace(",", "")
            return Decimal(val_str)
        except InvalidOperation:
            pass

    # 2. Extract cents / fractions before stripping units
    t = raw.lower().replace("-", " ")
    cents_val = Decimal("0")

    # Pattern: 50/100
    frac_match = re.search(r"\b(\d{1,2})/100\b", t)
    if frac_match:
        cents_val = Decimal(frac_match.group(1)) / Decimal("100")
        t = t[:frac_match.start()] + " " + t[frac_match.end():]

    # Pattern: fils / فلس (3-decimal subunit e.g. 250 fils -> 0.250)
    fils_match = re.search(r"\b(\d{1,3})\s*(?:fils|فلس)\b", t)
    if fils_match and cents_val == Decimal("0"):
        cents_val = Decimal(fils_match.group(1)) / Decimal("1000")
        t = t[:fils_match.start()] + " " + t[fils_match.end():]

    # Pattern: digit cents (e.g. 50 cents)
    if cents_val == Decimal("0"):
        digit_cents = re.search(r"\b(\d{1,2})\s*(?:cents?|cts?|piastres?|pence|سنت|قرش)\b", t)
        if digit_cents:
            cents_val = Decimal(digit_cents.group(1)) / Decimal("100")
            t = t[:digit_cents.start()] + " " + t[digit_cents.end():]

    # Pattern: word cents (e.g. fifty cents, twenty-five cents)
    if cents_val == Decimal("0"):
        word_cents = re.search(r"(?:and\s+)?([a-z\-]+(?:\s+[a-z\-]+)?)\s+(?:cents?|cts?|piastres?|pence)\b", t)
        if word_cents:
            w_tokens = word_cents.group(1).split()
            c_sum = 0
            has_c = False
            for wt in w_tokens:
                if wt in _WORD_TO_NUM:
                    c_sum += _WORD_TO_NUM[wt]
                    has_c = True
            if has_c and c_sum < 100:
                cents_val = Decimal(c_sum) / Decimal("100")
                t = t[:word_cents.start()] + " " + t[word_cents.end():]

    # Replace punctuation with spaces
    t = t.replace(",", " ")
    # Remove common filler words
    t = re.sub(r"\b(and|only|total|sum|say|usd|egp|eur|gbp|cny|dollars?|cents?|pounds?|piastres?|pence|fils)\b", " ", t)
    # Arabic filler
    t = re.sub(r"[\u064B-\u065F\u0670\u0640]", "", t)  # strip tashkeel
    t = re.sub(r"[أإآٱ]", "ا", t)
    t = re.sub(r"\b(فقط|لا|غير|دولار|دولارات|سنت|سنتات|جنيه|جنيهات|قرش|قروش|فلس|امريكي|مصري)\b", " ", t)

    words = t.split()
    if not words:
        if digit_match:
            try:
                return Decimal(digit_match.group(0).replace(",", ""))
            except InvalidOperation:
                pass
        return Decimal("0")

    # Try English words parser
    en_total = 0
    en_current = 0
    has_en_num = False

    for w in words:
        if w in _WORD_TO_NUM:
            en_current += _WORD_TO_NUM[w]
            has_en_num = True
        elif w == "hundred":
            en_current = max(1, en_current) * 100
            has_en_num = True
        elif w in _SCALES_EN:
            scale = _SCALES_EN[w]
            en_total += max(1, en_current) * scale
            en_current = 0
            has_en_num = True
        elif w.isdigit():
            en_current += int(w)
            has_en_num = True

    if has_en_num:
        final_en = Decimal(str(en_total + en_current)) + cents_val
        return final_en

    # Try Arabic words parser
    ar_total = 0
    ar_current = 0
    has_ar_num = False

    for w in words:
        clean_w = w
        if clean_w.startswith("و") and len(clean_w) > 2 and clean_w[1:] in _AR_WORD_TO_NUM:
            clean_w = clean_w[1:]

        if clean_w in _AR_WORD_TO_NUM:
            val = _AR_WORD_TO_NUM[clean_w]
            has_ar_num = True
            if val in (1_000, 2_000):
                ar_total += max(1, ar_current) * val
                ar_current = 0
            elif val in (1_000_000, 2_000_000):
                ar_total += max(1, ar_current) * val
                ar_current = 0
            elif val in (1_000_000_000, 2_000_000_000):
                ar_total += max(1, ar_current) * val
                ar_current = 0
            else:
                ar_current += val
        elif clean_w.isdigit():
            ar_current += int(clean_w)
            has_ar_num = True

    if has_ar_num:
        final_ar = Decimal(str(ar_total + ar_current)) + cents_val
        return final_ar

    # Fallback to digit search
    if digit_match:
        try:
            return Decimal(digit_match.group(0).replace(",", ""))
        except InvalidOperation:
            pass

    return Decimal("0")
