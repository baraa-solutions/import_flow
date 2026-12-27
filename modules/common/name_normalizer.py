"""
Master Data Corporate Name Normalizer & Duplicate Detection Engine
Normalizes Arabic and English corporate names to catch exact and fuzzy duplicates.
"""

from __future__ import annotations

import difflib
import re
from typing import List, Optional

from sqlalchemy import func

CORPORATE_NAME_STOPWORDS = frozenset({
    "co", "ltd", "limited", "inc", "corp", "corporation", "llc", "spa", "gmbh", "company", "group", "factory",
    "trade", "trading", "international", "holding", "holdings", "industries", "industrial",
    "شركة", "شركه", "مؤسسة", "مؤسسه", "مصنع", "مجموعة", "مجموعه", "محدودة", "محدوده",
    "ذمم", "ذ", "م", "تجارية", "تجاريه", "صناعية", "صناعيه", "استيراد", "تصدير",
})

_PUNCT_CHARS_TO_STRIP = (" ", ".", "-", "_", "/", ",", "(", ")", "&", "'", '"')
_ARABIC_ORTHO_MAP = str.maketrans({
    "أ": "ا",
    "إ": "ا",
    "آ": "ا",
    "ة": "ه",
    "ى": "ي",
})
_ARABIC_SQL_REPLACEMENTS = (
    ("أ", "ا"),
    ("إ", "ا"),
    ("آ", "ا"),
    ("ة", "ه"),
    ("ى", "ي"),
)


def _normalize_arabic_orthography(text: str) -> str:
    return text.translate(_ARABIC_ORTHO_MAP)


def _escape_like_literal(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _sql_normalized_column(name_col):
    """Portable SQL expression normalizing casing, punctuation, spaces, and Arabic orthography."""
    expr = func.lower(name_col)
    for ch in _PUNCT_CHARS_TO_STRIP:
        expr = func.replace(expr, ch, "")
    for src, dst in _ARABIC_SQL_REPLACEMENTS:
        expr = func.replace(expr, src, dst)
    return expr


def normalize_master_data_name(name: str) -> str:
    """
    Normalizes corporate & entity names for strict duplicate detection.
    Strips whitespace, punctuation, casing, Arabic orthography variants (أ/إ/آ->ا, ة->ه, ى->ي),
    and standard corporate suffixes (e.g., 'Co., Ltd.', 'Inc.', 'LLC', 'S.P.A.', 'GmbH', 'شركة', 'شركه').
    """
    if not name:
        return ""

    text = _normalize_arabic_orthography(name.lower().strip())

    # Normalize unicode & strip non-alphanumeric chars (including '_', keeping English, numbers, Arabic letters)
    text = re.sub(r"[^\w\s\u0600-\u06FF]|_", " ", text)

    words = [w for w in text.split() if w not in CORPORATE_NAME_STOPWORDS]
    return "".join(words) if words else "".join(text.split())


def build_candidate_name_filters(name_col, raw_name: str) -> list:
    """
    Builds portable, high-recall SQLAlchemy filter clauses against ``name_col`` so duplicate checks
    avoid full-ORM table loads while still catching:
      - punctuation-split acronyms ("A.B.C. Trading" vs "ABC")
      - hyphen/space-normalized names ("Al-Masry" vs "Almasry")
      - Arabic orthography variants ("الأمل" vs "الامل", "شركه النيل" vs "النيل")
      - single-edit typos anywhere in the name ("Alexandria" vs "Alxandria" / "Elxandria")
    Authoritative matching is still performed by ``check_duplicate_name``.
    """
    cleaned_raw = (raw_name or "").strip().lower()
    norm_col = _sql_normalized_column(name_col)
    norm = normalize_master_data_name(raw_name or "")

    patterns: list[str] = []
    if norm:
        esc_norm = _escape_like_literal(norm)
        patterns.append(f"%{esc_norm}%")
        if len(norm) >= 4:
            patterns.append(f"%{_escape_like_literal(norm[:2])}%")
            patterns.append(f"%{_escape_like_literal(norm[-3:])}%")
            if len(norm) >= 6:
                mid = len(norm) // 2
                patterns.append(f"%{_escape_like_literal(norm[mid - 1 : mid + 2])}%")

    seen: set[str] = set()
    filters = []
    for pat in patterns:
        if pat not in seen:
            seen.add(pat)
            filters.append(norm_col.like(pat, escape="\\"))
    if not filters:
        filters.append(func.lower(name_col) == cleaned_raw)
    return filters


def check_duplicate_name(new_name: str, existing_names: List[str], threshold: float = 0.85) -> Optional[str]:
    """
    Checks if new_name matches any existing_name by exact normalized match or high fuzzy similarity ratio.
    Returns the matching existing_name string if duplicate, or None.
    """
    if not new_name or not new_name.strip():
        return None

    norm_new = normalize_master_data_name(new_name)
    if not norm_new:
        return None

    for existing in existing_names:
        if not existing or not existing.strip():
            continue
        norm_exist = normalize_master_data_name(existing)

        # 1 — Direct exact match or raw lowercase match
        if norm_new == norm_exist or new_name.strip().lower() == existing.strip().lower():
            return existing

        # 2 — Substring match for long names
        if len(norm_new) >= 6 and len(norm_exist) >= 6:
            if norm_new in norm_exist or norm_exist in norm_new:
                return existing

        # 3 — Fuzzy similarity ratio check
        if len(norm_new) >= 5 and len(norm_exist) >= 5:
            ratio = difflib.SequenceMatcher(None, norm_new, norm_exist).ratio()
            if ratio >= threshold:
                return existing

    return None
