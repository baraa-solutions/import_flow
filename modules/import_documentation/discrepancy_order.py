"""Canonical 4-tier discrepancy severity ordering (D20 — Single Source of Truth).

Owner rule:
1) Identity, ACID, Ports, and HS Code (``IDENTITY_ACID_PORTS_HS``)
2) Quantities, Weights, and Units (``QUANTITIES_WEIGHTS_UNITS``)
3) Values, Currency, Incoterm, Insurance, and EUR.1 (``VALUES_CURRENCY_INCOTERM_INSURANCE_EUR1``)
4) Formalities & everything else (``FORMALITIES``)
"""

from __future__ import annotations

import re
from typing import Any, Callable, Iterable, List, Optional, Tuple, TypeVar

T = TypeVar("T")

TIER_1_CODE = "IDENTITY_ACID_PORTS_HS"
TIER_2_CODE = "QUANTITIES_WEIGHTS_UNITS"
TIER_3_CODE = "VALUES_CURRENCY_INCOTERM_INSURANCE_EUR1"
TIER_4_CODE = "FORMALITIES"

TIER_CODES = {
    1: TIER_1_CODE,
    2: TIER_2_CODE,
    3: TIER_3_CODE,
    4: TIER_4_CODE,
}

_CAMEL_RE = re.compile(r"([a-z0-9])([A-Z])")
_SPLIT_RE = re.compile(r"[^a-z0-9.]+")

# Exact whole-token sets per tier (boundary-aware; zero substring collisions).
_TIER_1_TOKENS = frozenset(
    {
        "acid",
        "hscode",
        "tariff",
        "pol",
        "pod",
        "ports",
        "port",
        "shipper",
        "consignee",
        "exporter",
        "importer",
        "supplier",
        "identity",
    }
)
_TIER_1_PHRASES: Tuple[Tuple[str, ...], ...] = (
    ("hs", "code"),
    ("tax", "id"),
    ("vat", "id"),
    ("egypt", "tax"),
    ("exp", "reg"),
    ("exporter", "reg"),
    ("exporter", "registration"),
    ("shipper", "reg"),
    ("registration", "id"),
    ("notify", "party"),
    ("seller", "name"),
    ("buyer", "name"),
    ("seller", "tax"),
    ("buyer", "tax"),
    ("origin", "port"),
    ("destination", "port"),
    ("loading", "port"),
    ("discharge", "port"),
    ("port", "of", "loading"),
    ("port", "of", "discharge"),
    ("country", "of", "origin"),
    ("origin", "country"),
    ("coo", "origin"),
    ("destination", "country"),
    ("bl", "number"),
    ("booking", "no"),
    ("missing", "acid"),
    ("acid", "mismatch"),
    ("hs", "code", "mismatch"),
)

_TIER_2_TOKENS = frozenset(
    {
        "quantity",
        "quantities",
        "qty",
        "weight",
        "weights",
        "cbm",
        "volume",
        "package",
        "packages",
        "pkg",
        "pkgs",
        "pallet",
        "pallets",
        "carton",
        "cartons",
        "uom",
        "unit",
        "units",
        "container",
        "containers",
    }
)
_TIER_2_PHRASES: Tuple[Tuple[str, ...], ...] = (
    ("gross", "weight"),
    ("net", "weight"),
    ("total", "gross", "weight"),
    ("total", "net", "weight"),
    ("line", "weight"),
    ("unit", "of", "measure"),
    ("item", "count"),
    ("package", "count"),
    ("pkg", "count"),
    ("carton", "count"),
    ("pallet", "count"),
    ("container", "count"),
    ("pcs", "count"),
    ("unit", "count"),
    ("container", "summary"),
    ("weight", "discrepancy"),
    ("cbm", "discrepancy"),
)

_TIER_3_TOKENS = frozenset(
    {
        "amount",
        "amounts",
        "value",
        "values",
        "price",
        "prices",
        "subtotal",
        "discount",
        "fob",
        "cif",
        "freight",
        "insurance",
        "currency",
        "currencies",
        "incoterm",
        "incoterms",
        "eur1",
        "eur.1",
    }
)
_TIER_3_PHRASES: Tuple[Tuple[str, ...], ...] = (
    ("total", "amount"),
    ("unit", "price"),
    ("discount", "amount"),
    ("freight", "cost"),
    ("freight", "terms"),
    ("insurance", "cost"),
    ("insurance", "policy"),
    ("other", "costs"),
    ("eur", "1"),
    ("revised", "rules"),
    ("preferential", "origin"),
    ("value", "mismatch"),
    ("incoterm", "conflict"),
)

_HIGH_SEVERITIES = frozenset({"BLOCKING", "CRITICAL", "MAJOR", "MISMATCH_CRITICAL"})


def _tokenize(text: Optional[str]) -> List[str]:
    if not text:
        return []
    decamel = _CAMEL_RE.sub(r"\1 \2", str(text)).lower()
    raw_tokens = [tok for tok in _SPLIT_RE.split(decamel) if tok]
    tokens: List[str] = []
    for tok in raw_tokens:
        tokens.append(tok)
        if "." in tok:
            tokens.extend(part for part in tok.split(".") if part)
    return tokens


def _matches_phrase(tokens: List[str], phrase: Tuple[str, ...]) -> bool:
    n = len(phrase)
    if n > len(tokens):
        return False
    for idx in range(len(tokens) - n + 1):
        if tuple(tokens[idx : idx + n]) == phrase:
            return True
    return False


def classify_discrepancy_tier(
    field_key: Optional[str],
    category: Optional[str] = None,
) -> Tuple[int, str]:
    """Return ``(tier_rank, tier_code)`` using boundary-aware token/phrase matching."""
    combined = f"{field_key or ''} {category or ''}".strip()
    if not combined:
        return 4, TIER_4_CODE

    tokens = _tokenize(combined)
    token_set = set(tokens)

    if token_set & _TIER_1_TOKENS or any(_matches_phrase(tokens, p) for p in _TIER_1_PHRASES):
        return 1, TIER_1_CODE
    if any(_matches_phrase(tokens, p) for p in (("unit", "price"), ("unit", "prices"), ("unit", "value"))):
        return 3, TIER_3_CODE
    if token_set & _TIER_2_TOKENS or any(_matches_phrase(tokens, p) for p in _TIER_2_PHRASES):
        return 2, TIER_2_CODE
    if token_set & _TIER_3_TOKENS or any(_matches_phrase(tokens, p) for p in _TIER_3_PHRASES):
        return 3, TIER_3_CODE
    return 4, TIER_4_CODE


def _severity_rank(severity: Optional[str]) -> int:
    norm = str(severity or "").strip().upper()
    return 0 if norm in _HIGH_SEVERITIES else 1


def sort_discrepancies(
    items: Iterable[T],
    *,
    field_key_getter: Callable[[T], Optional[str]] = lambda item: item.get("field_key") if isinstance(item, dict) else getattr(item, "field_key", None),
    severity_getter: Callable[[T], Optional[str]] = lambda item: item.get("severity") if isinstance(item, dict) else getattr(item, "severity", None),
    category_getter: Optional[Callable[[T], Optional[str]]] = None,
) -> List[T]:
    """Sort discrepancies deterministically by ``(tier_rank, severity_rank, field_key)``."""

    def _key(item: T) -> Tuple[int, int, str]:
        fk = field_key_getter(item)
        cat = category_getter(item) if category_getter is not None else None
        tier_rank, _ = classify_discrepancy_tier(fk, cat)
        sev_rank = _severity_rank(severity_getter(item))
        return (tier_rank, sev_rank, str(fk or "").strip().lower())

    return sorted(items, key=_key)


def annotate_discrepancy_tier(
    row: dict[str, Any],
    *,
    field_key: Optional[str] = None,
    category: Optional[str] = None,
) -> dict[str, Any]:
    """Add ``discrepancy_tier`` (1..4) and ``discrepancy_tier_code`` in-place on a discrepancy dict."""
    fk = field_key if field_key is not None else (row.get("field_key") or row.get("check_code") or row.get("field"))
    cat = category if category is not None else row.get("issue_category") or row.get("category")
    tier_rank, tier_code = classify_discrepancy_tier(str(fk or ""), str(cat or ""))
    row["discrepancy_tier"] = tier_rank
    row["discrepancy_tier_code"] = tier_code
    return row
