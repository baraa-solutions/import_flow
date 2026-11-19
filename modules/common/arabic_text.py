"""
Shared Arabic Text Normalization & Fuzzy Matching Utilities
Modules / Common / arabic_text.py
"""

from __future__ import annotations

import difflib
import re
from typing import Optional

# Arabic-Indic eastern numerals translation table to western digits
_EASTERN_TO_WESTERN = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")

# Corporate suffixes, legal structures, and stopwords to strip in company matching
_ARABIC_CORPORATE_STOPWORDS = {
    "شركة",
    "شركه",
    "مؤسسة",
    "مؤسسه",
    "مصنع",
    "مجموعة",
    "مجموعه",
    "محدودة",
    "محدوده",
    "ش.م.م",
    "ش م م",
    "ش.ذ.م.م",
    "ش ذ م م",
    "ذ.م.م",
    "ذ م م",
    "ذمم",
    "مساهمة",
    "مساهمه",
    "توصية",
    "توصيه",
    "تضامن",
    "شريك",
    "شركاه",
    "وشركاه",
    "وشركاؤه",
    "وشركائه",
    "تجارية",
    "تجاريه",
    "صناعية",
    "صناعيه",
    "استيراد",
    "تصدير",
    "للاستيراد",
    "للتصدير",
    "للتجارة",
    "للتجاره",
    "للتوريدات",
    "للمقاولات",
    "العامة",
    "العامه",
    "الدولية",
    "الدوليه",
    "co",
    "ltd",
    "limited",
    "inc",
    "corp",
    "llc",
    "gmbh",
}


def normalize_arabic(text: Optional[str], drop_corporate_suffixes: bool = True) -> str:
    """
    Normalizes Arabic text:
    - Normalizes eastern Arabic-Indic digits to standard western digits (٠-٩ -> 0-9)
    - Strips tashkeel / harakat (fathatan, dammatan, kasratan, fatha, damma, kasra, shadda, sukun)
    - Strips tatweel / kashida (ـ)
    - Normalizes all Alif forms (أ, إ, آ, ٱ) -> ا
    - Normalizes Taa Marbuta (ة) -> ه
    - Normalizes Yaa / Alif Maqsura (ى, ي, ئ) -> ي
    - Normalizes Waw with Hamza (ؤ) -> و
    - Normalizes Hamza on line (ء) -> removed or unified
    - Replaces punctuation, parentheses, brackets, symbols with spaces
    - Collapses multiple whitespace to single space
    - Drops corporate suffix / legal structure words if requested
    """
    if not text:
        return ""

    t = str(text).strip()

    # 1. Eastern digits to western digits
    t = t.translate(_EASTERN_TO_WESTERN)

    # 2. Remove harakat / tashkeel & tatweel
    t = re.sub(r"[\u064B-\u065F\u0670\u0640]", "", t)

    # 3. Normalize Alef variants
    t = re.sub(r"[أإآٱ]", "ا", t)

    # 4. Normalize Taa Marbuta
    t = t.replace("ة", "ه")

    # 5. Normalize Yaa / Alif Maqsura / Hamza on nabira
    t = re.sub(r"[ىيئ]", "ي", t)

    # 6. Normalize Waw with Hamza
    t = t.replace("ؤ", "و")

    # 7. Normalize standalone Hamza
    t = t.replace("ء", "")

    # 8. Punctuation and symbols to spaces (preserve alphanumeric and Arabic letters)
    t = re.sub(r"[^\w\s\u0600-\u06FF]", " ", t)

    # 9. Tokenize & collapse whitespace
    words = t.split()

    # 10. Drop corporate suffix words if enabled
    if drop_corporate_suffixes:
        filtered = []
        for w in words:
            w_lower = w.lower()
            # Normalize candidate word for stopword check
            norm_w = (
                w_lower.replace("ة", "ه")
                .replace("أ", "ا")
                .replace("إ", "ا")
                .replace("آ", "ا")
            )
            if norm_w not in _ARABIC_CORPORATE_STOPWORDS and w_lower not in _ARABIC_CORPORATE_STOPWORDS:
                filtered.append(w)
        words = filtered if filtered else words

    return " ".join(words)


def names_match_ar(a: Optional[str], b: Optional[str], threshold: float = 0.85) -> bool:
    """
    Compares two Arabic names or company names.
    Returns True if exact normalized match, substring match, or fuzzy similarity >= threshold.
    """
    if not a or not b:
        return False

    norm_a = normalize_arabic(a, drop_corporate_suffixes=True)
    norm_b = normalize_arabic(b, drop_corporate_suffixes=True)

    if not norm_a or not norm_b:
        return False

    # 1. Direct normalized match
    if norm_a == norm_b:
        return True

    # 2. Compact character sequence match (without spaces)
    compact_a = norm_a.replace(" ", "")
    compact_b = norm_b.replace(" ", "")
    if compact_a == compact_b:
        return True

    # 3. Substring match for substantial names
    if len(compact_a) >= 6 and len(compact_b) >= 6:
        if compact_a in compact_b or compact_b in compact_a:
            return True

    # 4. Word-set token overlap (Jaccard similarity on tokens)
    tokens_a = set(norm_a.split())
    tokens_b = set(norm_b.split())
    if tokens_a and tokens_b:
        intersection = tokens_a.intersection(tokens_b)
        union = tokens_a.union(tokens_b)
        if len(intersection) / len(union) >= 0.8:
            return True
        # If one set is subset of another and length >= 2
        if len(tokens_a) >= 2 and (tokens_a.issubset(tokens_b) or tokens_b.issubset(tokens_a)):
            return True

    # 5. Fuzzy ratio check via SequenceMatcher
    ratio = difflib.SequenceMatcher(None, compact_a, compact_b).ratio()
    return ratio >= threshold
