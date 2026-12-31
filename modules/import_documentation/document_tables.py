"""Read invoice and packing tables by column meaning, independently of the issuer."""
from __future__ import annotations

import csv
from decimal import Decimal
import math
import re
import unicodedata
from dataclasses import dataclass, field

from .ai_parser_core import _parse_flexible_number, detect_document_number_format


def _key(value: str) -> str:
    value = unicodedata.normalize("NFKD", value.casefold())
    return "".join(c for c in value if c.isalnum())


_LABELS = {
    "line_number": "pos|pos.|sr|sr no|sr. no|no|no.",
    "item_code": "sku|code|item code|item no|item number|item|product code|article no|article|art no|art. no|art. no.|part no|part number|material code|style no|style number|style|ref|reference|codice|référence|artikelnummer|كود الصنف|رقم الصنف|رمز الصنف|الكود",
    "description": "description|product description|item description|goods description|description of goods|product|item name|goods|designation|descrizione|bezeichnung|الوصف|الصنف|البيان|وصف الصنف|اسم الصنف",
    "quantity": "qty|quantity|q.ty|q'ty|total qty|total pcs|total quantity|order qty|shipped qty|inv qty|delivered|pieces|pcs|qty pcs|quantity pcs|qta|quantità|quantité|menge|cantidad|الكمية|كمية|عدد القطع",
    "qty_per_carton": "qty/ctn|pcs/ctn|pcs per ctn|pcs per carton|qty per ctn|qty per carton|units/ctn",
    "unit": "unit|uom|unit of measure|u.m.|unité|einheit|الوحدة|وحدة القياس",
    "unit_price": "unit price|u/price|u.price|unit cost|fob price|price/unit|price/pc|price|price per unit|sales price|rate|prezzo|prix unitaire|einzelpreis|precio unitario|سعر الوحدة|سعر الوحده|السعر",
    "total_price": "total amount|amount|total|line total|net amount|line amount|net price|total price|ext price|ext. price|extended price|total value|fob value|cif value|total usd|total eur|total gbp|total egp|total cny|amt|ext|value|importo|montant|gesamtpreis|importe|القيمة|المبلغ|الإجمالي|إجمالي البند",
    "customs_value": "customs value|customs amount|القيمة الجمركية",
    "hs_code": "hs|hs code|hts|commodity code|tariff code|voce doganale|البند الجمركي",
    "country_of_origin": "origin|coo|country of origin|origine|بلد المنشأ|المنشأ",
    "packages_count": "packages|pkgs|qty pkg|qty pkgs|no of packages|package count|cartons|ctns|ctn|ctn qty|carton qty|no of ctns|no. of ctns|total ctns|total cartons|no of boxes|boxes|pallets|crates|cases|colli|colis|عدد الطرود|الطرود|عدد الكراتين|كراتين",
    "package_type": "package type|packing type|نوع الطرد|نوع العبوة",
    "gross_weight_kg": "gw|g.w|g.w.|gross|gross wt|gross weight|weight brutto|peso lordo|poids brut|bruttogewicht|الوزن الإجمالي|الوزن القائم|وزن إجمالي",
    "net_weight_kg": "nw|n.w|n.w.|net wt|net weight|weight netto|peso netto|poids net|nettogewicht|الوزن الصافي|وزن صافي",
    "total_gross_weight_kg_col": "t.g.w|t.g.w.|tgw|total g.w|total g.w.|total gw|total gross|total gross weight|total gross wt",
    "total_net_weight_kg_col": "t.n.w|t.n.w.|tnw|total n.w|total n.w.|total nw|total net|total net weight|total net wt",
    "gross_weight_per_carton_kg": "g.w./ctn|gw/ctn|g.w/ctn|gross wt/ctn|gross weight/ctn",
    "net_weight_per_carton_kg": "n.w./ctn|nw/ctn|n.w/ctn|net wt/ctn|net weight/ctn",
    "total_cbm": "cbm|volume|m3|volume mc|measurement|meas|meas.|vol|vol.|cu.m|الحجم|الحجم بالمتر المكعب",
    "configuration": "configuration|specification|model|model no|model number|الموديل",
    "color": "colour|color|اللون",
    "lot_number": "lot|lot no|batch|batch no|رقم الدفعة",
    "parcel_number": "parcel no|package no|box no|c/no|c/no.|ctn no|carton no|carton number|case no|pkg no|رقم الطرد",
    "pallet_number": "pallet no|pallet number|رقم البالتة",
    "po_number": "po|po no|purchase order|order no|رقم أمر الشراء",
}
_COLUMNS = {_key(v): k for k, values in _LABELS.items() for v in values.split("|")}
_DIMENSIONS = {
    _key(f"{label} {unit}"): f"{axis}_{unit}"
    for axis, labels in (("length", ("length", "الطول")), ("width", ("width", "العرض")),
                         ("height", ("height", "الارتفاع")))
    for label in labels for unit in ("mm", "cm", "m")
}
_COLUMNS.update(_DIMENSIONS)
_PRICE = {"unit_price", "total_price", "customs_value"}
_PACK = {
    "gross_weight_kg", "net_weight_kg", "total_gross_weight_kg_col", "total_net_weight_kg_col",
    "gross_weight_per_carton_kg", "net_weight_per_carton_kg", "qty_per_carton",
    "total_cbm", "packages_count", "package_type", "parcel_number", "pallet_number",
}
_PACK.update(_DIMENSIONS.values())
_NUMERIC = _PRICE | set(_DIMENSIONS.values()) | {
    "quantity", "qty_per_carton", "gross_weight_kg", "net_weight_kg",
    "gross_weight_per_carton_kg", "net_weight_per_carton_kg", "total_cbm", "packages_count",
}
_SUMMABLE_PACKING = ("packages_count", "quantity", "net_weight_kg", "gross_weight_kg", "total_cbm")
_MODEL_PROMOTABLE_KEYS = {"model", "modelno", "modelnumber", "الموديل"}
_TOTAL = re.compile(r"^(?:grand total|total[s]?|sub[ -]?total|totale|somme|الإجمالي|الإجمالى|المجموع)\b", re.I)
_INVOICE_NON_ITEM_LINE = re.compile(
    r"^(?:sub[ -]?total|ocean\s+freight|air\s+freight|freight(?:\s+charge)?|insurance(?:\s+premium)?|"
    r"(?:country of )?origin (?:tax|vat)|net (?:to pay|payable)|amount (?:payable|due)|balance due|"
    r"less[: ]+(?:advance|deposit|prepayment)|(?:advance(?: payment)?|deposit|prepayment) deducted|deducted advance|"
    r"ضريبة بلد المنشأ|صافي الدفع|صافي المبلغ المطلوب دفعه|خصم الدفعة المقدمة|الدفعة المقدمة المخصومة|"
    r"vat\b|tax\b|discount\b|bank\s+(?:routing|account|details|name)|routing\b|swift\b|iban\b|"
    r"account\s+no|beneficiary\b|shipment\s+ref|address\s+code|delivery\s+address|phone\b|tel\b|fax\b)\b",
    re.I,
)
_UNIT = re.compile(r"\s*[\[(]?(kg[s]?|كجم|cbm|m[³3]|usd|eur|gbp|egp|cny|sar|aed|pcs|sqm|m[²2])[\])]?\s*$", re.I)
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫٬", "01234567890123456789.,")
_WIDE = re.compile(r"\s{2,}")
_RULE = re.compile(r"[-+|: =_─]+")
_UNITS_BY_COL: dict[str, str] = {
    "weight": r"kg[s]?|كجم",
    "volume": r"cbm|m[³3]",
    "qty": r"pcs|sqm|m[²2]",
    "price": r"usd|eur|gbp|egp|cny|sar|aed",
}


def _opt_unit_suffix_for(col_name: str) -> str:
    if col_name in {"gross_weight_kg", "net_weight_kg", "total_gross_weight_kg_col", "total_net_weight_kg_col",
                    "gross_weight_per_carton_kg", "net_weight_per_carton_kg"}:
        units = _UNITS_BY_COL["weight"]
    elif col_name == "total_cbm":
        units = _UNITS_BY_COL["volume"]
    elif col_name == "quantity":
        units = _UNITS_BY_COL["qty"]
    elif col_name in _PRICE:
        units = _UNITS_BY_COL["price"]
    else:
        return ""
    return rf"(?:[ \t]*[\[(](?:{units})[\])]|[ \t]+(?:{units})(?=\s|$))?"


def _build_simple_header_regex() -> re.Pattern[str]:
    """Build single-space header tokenizer dynamically from _LABELS (longest aliases first)."""
    aliases: dict[str, str] = {}
    for col_name, values in _LABELS.items():
        for raw in values.split("|"):
            raw = raw.strip()
            if raw and raw not in aliases:
                aliases[raw] = col_name
    parts: list[str] = []
    for alias in sorted(aliases, key=lambda s: (-len(s), s.casefold())):
        escaped = r"\s+".join(re.escape(piece) for piece in alias.split())
        prefix = r"(?<!\w)" if alias[0].isalnum() else ""
        suffix = r"(?!\w)" if alias[-1].isalnum() else ""
        parts.append(f"{prefix}{escaped}{suffix}{_opt_unit_suffix_for(aliases[alias])}")
    parts.append(r"\S+")
    return re.compile("|".join(parts), re.I)


_SIMPLE_HEADER = _build_simple_header_regex()


def _column(label: str) -> str | None:
    name = _COLUMNS.get(_key(label))
    if name:
        return name
    unit = _UNIT.search(label)
    if not unit:
        return None
    name = _COLUMNS.get(_key(label[:unit.start()]))
    suffix = _key(unit.group(1))
    if name in {"gross_weight_kg", "net_weight_kg", "total_gross_weight_kg_col", "total_net_weight_kg_col",
                "gross_weight_per_carton_kg", "net_weight_per_carton_kg"} and suffix in {"kg", "kgs", "كجم"}:
        return name
    if name == "total_cbm" and suffix in {"cbm", "m3"}:
        return name
    if name == "quantity" and suffix in {"pcs", "sqm", "m2"}:
        return name
    return name if name in _PRICE and suffix in {"usd", "eur", "gbp", "egp", "cny", "sar", "aed"} else None


def _cells(line: str, separator: str) -> list[str]:
    if separator == "wide":
        return _WIDE.split(line.strip())
    if separator == "words":
        return line.split()
    try:
        return [c.strip() for c in next(csv.reader([line], delimiter=separator, skipinitialspace=True))]
    except csv.Error:
        return []


@dataclass
class DocumentTables:
    invoice: list[dict] = field(default_factory=list)
    packing: list[dict] = field(default_factory=list)
    warnings: list[dict] = field(default_factory=list)
    kinds: set[str] = field(default_factory=set)
    totals: dict = field(default_factory=dict)
    outside: str = ""

    def warn(self, code: str, line: int, column: str = "") -> None:
        self.warnings.append({"code": code, "line": line, "column": column})

    def apply_warnings(self, result: dict) -> None:
        if self.warnings:
            result.setdefault("extraction_warnings", []).extend(self.warnings)
            result["requires_review"] = True


@dataclass
class _Table:
    separator: str
    columns: list[str | None]
    kind: str
    unit: str | None
    start: int
    rows: list[tuple[int, list[str]]] = field(default_factory=list)


def _header(line: str, number: int) -> _Table | None:
    separator = next((s for s in ("|", "\t", ";", ",") if line.count(s) >= 2), None)
    if separator is None:
        separator = "wide" if len(_WIDE.findall(line.strip())) >= 2 else "words"
    labels = _SIMPLE_HEADER.findall(line) if separator == "words" else _cells(line, separator)
    columns = [_column(label) for label in labels]
    label_keys = [_key(label) for label in labels]
    if columns.count("item_code") > 1 and "itemno" in label_keys and any(
        col == "item_code" and lk != "itemno" for col, lk in zip(columns, label_keys)
    ):
        # A separate ordinal is not a second product identifier.
        columns = ["line_number" if lk == "itemno" else col for lk, col in zip(label_keys, columns)]
    # Prefer explicit total weight columns (T.N.W. / T.G.W.) over per-carton N.W. / G.W.
    if "total_net_weight_kg_col" in columns:
        columns = [
            "net_weight_per_carton_kg" if col == "net_weight_kg"
            else ("net_weight_kg" if col == "total_net_weight_kg_col" else col)
            for col in columns
        ]
    if "total_gross_weight_kg_col" in columns:
        columns = [
            "gross_weight_per_carton_kg" if col == "gross_weight_kg"
            else ("gross_weight_kg" if col == "total_gross_weight_kg_col" else col)
            for col in columns
        ]
    # Promote MODEL column to item_code when no explicit item_code column exists.
    if "item_code" not in columns and "configuration" in columns:
        columns = [
            "item_code" if col == "configuration" and _key(label) in _MODEL_PROMOTABLE_KEYS else col
            for label, col in zip(labels, columns)
        ]
    names = set(columns)
    # HTS/origin summary tables (e.g. "Invoice items summary") are NOT line items.
    if {"hs_code", "country_of_origin"}.issubset(names) and not names.intersection(
        {"item_code", "description", "quantity", "parcel_number", "pallet_number"}
    ):
        return None
    if not names.intersection({"item_code", "description", "parcel_number", "pallet_number"}):
        return None
    if not (names & _PRICE or names & _PACK or "quantity" in names):
        return None
    # Free text has no cell boundaries. Only consume a fully understood heading.
    if separator == "words" and (None in names or "quantity" not in names or not names & (_PRICE | _PACK)):
        return None
    unit = None
    if "quantity" in names:
        match = _UNIT.search(labels[columns.index("quantity")])
        if match:
            unit = match.group(1).upper()
    kind = "invoice" if names & _PRICE else "packing" if names & _PACK else "unknown"
    return _Table(separator, columns, kind, unit, number)


def _number(value: str, name: str, locale: str) -> float | None:
    value = value.translate(_DIGITS).strip()
    if name in _PRICE:
        value = re.sub(r"^(?:[$€£]|USD|EUR|GBP|EGP|CNY|SAR|AED)\s*|\s*(?:[$€£]|USD|EUR|GBP|EGP|CNY|SAR|AED)$", "", value, flags=re.I)
    elif name in {"net_weight_kg", "gross_weight_kg"}:
        value = re.sub(r"\s*(?:kgs?|كجم)$", "", value, flags=re.I)
    elif name == "total_cbm":
        value = re.sub(r"\s*(?:cbm|m[³3])$", "", value, flags=re.I)
    if not re.fullmatch(r"[+-]?(?:\d+(?:[.,]\d+)?|\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d{1,3}(?:[ \u00a0]\d{3})+(?:[.,]\d+)?)", value):
        return None
    if value.count(".") > 1 and "," not in value:
        value = value.replace(".", "")
    ambiguous = []
    parsed = _parse_flexible_number(value.replace("\u00a0", ""), doc_format=locale, ambiguities=ambiguous)
    return parsed if not ambiguous and math.isfinite(parsed) else None


def _total_row_kind(cells: list[str]) -> str:
    """Return 'subtotal', 'total', or '' for a table row based on its leading label cell."""
    for cell in cells:
        text = cell.strip().rstrip(":")
        if not text:
            continue
        if _TOTAL.match(text):
            compact = text.lower().replace(" ", "").replace("-", "")
            return "subtotal" if compact.startswith("subtotal") else "total"
        # Only inspect the first non-empty cell for total/subtotal labels
        return ""
    return ""


def _record_total(result: DocumentTables, target: str, val: float, line: int, col: str) -> None:
    if target in result.totals and result.totals[target] != val:
        result.warn("CONFLICTING_TABLE_TOTALS", line, col)
        result.totals[target] = None
    else:
        result.totals[target] = val


def _resolve_ambiguous_invoice_locale(table: _Table) -> tuple[str, bool]:
    """Infer US vs EU integer-thousands format using row arithmetic (qty * unit_price ≈ total_price).

    Only activates when all three columns (quantity, unit_price, total_price) are present.
    Returns (resolved_locale, was_inferred_both_valid).
    """
    names = table.columns
    if table.kind != "invoice" or not {"quantity", "unit_price", "total_price"}.issubset(names):
        return "AMBIGUOUS", False
    qi = names.index("quantity")
    ui = names.index("unit_price")
    ti = names.index("total_price")

    us_ok = 0
    eu_ok = 0
    checked = 0
    comma3_tokens = 0
    dot3_tokens = 0
    for _, cells in table.rows:
        if len(cells) != len(names):
            continue
        if _total_row_kind(cells):
            continue
        q_raw, u_raw, t_raw = cells[qi], cells[ui], cells[ti]
        if not (q_raw and u_raw and t_raw):
            continue
        for tok in (q_raw, u_raw, t_raw):
            t_norm = tok.translate(_DIGITS).strip()
            if re.fullmatch(r"\d{1,3},\d{3}", t_norm):
                comma3_tokens += 1
            elif re.fullmatch(r"\d{1,3}\.\d{3}", t_norm):
                dot3_tokens += 1
        q_us, u_us, t_us = _number(q_raw, "quantity", "US"), _number(u_raw, "unit_price", "US"), _number(t_raw, "total_price", "US")
        q_eu, u_eu, t_eu = _number(q_raw, "quantity", "EU"), _number(u_raw, "unit_price", "EU"), _number(t_raw, "total_price", "EU")
        if None in (q_us, u_us, t_us, q_eu, u_eu, t_eu):
            continue
        checked += 1
        if abs((q_us * u_us) - t_us) <= max(0.05, 0.01 * max(abs(t_us), 1.0)):
            us_ok += 1
        if abs((q_eu * u_eu) - t_eu) <= max(0.05, 0.01 * max(abs(t_eu), 1.0)):
            eu_ok += 1

    if checked == 0:
        return "AMBIGUOUS", False
    if us_ok == checked and eu_ok < checked:
        return "US", False
    if eu_ok == checked and us_ok < checked:
        return "EU", False
    # Both US and EU satisfy arithmetic (e.g. 2,000 * 12 = 24,000) with pure comma-thousands tokens
    if us_ok == checked and eu_ok == checked and comma3_tokens > 0 and dot3_tokens == 0:
        return "US", True
    return "AMBIGUOUS", False


def _consume(table: _Table, result: DocumentTables) -> None:
    names = table.columns
    result.kinds.add(table.kind)
    if table.kind == "unknown":
        result.warn("TABLE_DOCUMENT_TYPE_UNCLEAR", table.start)
        return
    known = [n for n in names if n]
    if len(known) != len(set(known)):
        result.warn("DUPLICATE_TABLE_COLUMN", table.start)
        return
    if not table.rows:
        result.warn("TABLE_WITHOUT_ROWS", table.start)
        return
    tokens = [v for _, row in table.rows for k, v in zip(names, row) if k in _NUMERIC]
    formats = {detect_document_number_format(v.translate(_DIGITS)) for v in tokens}
    formats.discard("AMBIGUOUS")
    locale = next(iter(formats)) if len(formats) == 1 else "AMBIGUOUS"
    if len(formats) > 1:
        result.warn("MIXED_TABLE_NUMBER_FORMAT", table.start)
    elif locale == "AMBIGUOUS":
        locale, inferred = _resolve_ambiguous_invoice_locale(table)
        if inferred:
            result.warn("NUMBER_FORMAT_INFERRED", table.start)

    _total_targets = {
        "total_price": "total_amount",
        "packages_count": "total_packages",
        "net_weight_kg": "total_net_weight_kg",
        "gross_weight_kg": "total_gross_weight_kg",
        "total_cbm": "total_cbm",
    }
    for line, cells in table.rows:
        # Handle TOTAL / SUBTOTAL rows with blank leading cells before strict width checks
        row_total_kind = _total_row_kind(cells)
        if row_total_kind == "subtotal":
            continue
        if len(cells) != len(names):
            if row_total_kind == "total":
                raw_nums = []
                for cell in cells[1:]:
                    val = _number(cell, "total_price" if table.kind == "invoice" else "total_cbm", locale)
                    if val is not None:
                        raw_nums.append(val)
                if table.kind == "invoice" and "total_price" in names and len(raw_nums) == 1:
                    _record_total(result, "total_amount", raw_nums[0], line, "total_price")
                    continue
                if table.kind == "packing":
                    summable_cols = [n for n in names if n in _SUMMABLE_PACKING]
                    if raw_nums and len(raw_nums) == len(summable_cols):
                        for col_name, num_val in zip(summable_cols, raw_nums):
                            target = _total_targets.get(col_name)
                            if target:
                                _record_total(result, target, num_val, line, col_name)
                        continue
            result.warn("TABLE_ROW_WIDTH", line)
            continue
        fields = {name: v for name, v in zip(names, cells) if name and v}
        if not fields:
            continue
        is_total = row_total_kind == "total" or any(
            _TOTAL.fullmatch(v.rstrip(":")) for v in cells if v.strip()
        )
        if any(v.rstrip(":").lower().replace(" ", "").replace("-", "") == "subtotal" for v in cells if v.strip()):
            continue
        for name in fields.keys() & _NUMERIC:
            value = _number(fields[name], name, locale)
            if value is None:
                result.warn("UNRESOLVED_TABLE_NUMBER", line, name)
            fields[name] = value
        if is_total:
            for col, target in _total_targets.items():
                if fields.get(col) is not None:
                    _record_total(result, target, fields[col], line, col)
            continue
        if not any(fields.get(k) for k in ("item_code", "description", "parcel_number", "pallet_number")):
            result.warn("TABLE_ROW_WITHOUT_IDENTITY", line)
            continue
        for axis in ("length", "width", "height"):
            dimensions = [(unit, fields[f"{axis}_{unit}"]) for unit in ("mm", "cm", "m")
                          if fields.get(f"{axis}_{unit}") is not None]
            if len(dimensions) == 1:
                unit, length = dimensions[0]
                fields[f"{axis}_cm"] = length * {"mm": 0.1, "cm": 1, "m": 100}[unit]
            elif dimensions:
                fields.pop(f"{axis}_cm", None)
                result.warn("DUPLICATE_DIMENSION", line, axis)
        if table.unit and not fields.get("unit"):
            fields["unit"] = table.unit
        if fields.get("unit", "").upper() in {"NR", "PCS", "PC", "PIECES", "VNT"}:
            fields["unit"] = "PCS"
        if "quantity" in names and fields.get("quantity") is None:
            result.warn("TABLE_MISSING_QUANTITY", line)
        if table.kind == "invoice" and not any(fields.get(k) is not None for k in ("unit_price", "total_price")):
            result.warn("TABLE_MISSING_PRICE", line)
        if table.kind == "invoice" and all(
            fields.get(key) is not None for key in ("quantity", "unit_price", "total_price")
        ):
            qty, unit, total = (Decimal(str(fields[key])) for key in ("quantity", "unit_price", "total_price"))
            if qty * unit != total:
                result.warn("LINE_ARITHMETIC_MISMATCH", line)
        getattr(result, table.kind).append(fields)


def read_document_tables(text: str) -> DocumentTables:
    result = DocumentTables()
    # Numbered items with a following tariff/origin block are multi-line records.
    blocks = bool(re.search(r"(?im)^\s*Item\s+N(?:°|o|r)\s*:", text))
    # Two-line parcel header + content rows (Parcel-No. / Qty: Material Code:) are multi-line records.
    parcel_blocks = bool(
        re.search(r"(?im)\bparcel[\s.-]*(?:no|number|id)\b.*\b(?:volume|gross\s+weight)\b", text)
        and re.search(r"(?im)^\s*qty\s*:.*\bmaterial\s+code\s*:", text)
    )
    outside = []
    section = None
    table = None
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip() or _RULE.fullmatch(line):
            continue
        if re.match(r"^\s*(?:packing (?:and weight )?list|قائمة التعبئة|بيان التعبئة)\b", line, re.I):
            section = "packing"
        elif re.match(r"^\s*(?:(?:commercial |proforma )?invoice|فاتورة)\b", line, re.I):
            section = "invoice"
        header = _header(line, number)
        if header and header.kind == "unknown" and section:
            header.kind = section
        if header and blocks and header.separator in {"words", "wide"} and (
            "customs_value" in header.columns or re.search(r"\bcustoms\s+value\b", line, re.I)
        ):
            header = None
        if header and parcel_blocks and header.kind == "packing" and header.separator in {"words", "wide"}:
            header = None
        if header:
            if table:
                _consume(table, result)
            table = header
            continue
        if table:
            sep = table.separator
            cells = _cells(line, sep)
            if not cells:
                result.warn("TABLE_ROW_UNREADABLE", number)
                continue
            if sep in line and len({_column(label) for label in cells} & _PACK) >= 2:
                # A footer with its own column order belongs to the document, not an item.
                _consume(table, result)
                table = None
                outside.append(line)
                continue
            width = len(table.columns)
            if sep == "words" and len(cells) > width and "description" in table.columns:
                i = table.columns.index("description")
                cells[i:i + len(cells) - width + 1] = [" ".join(cells[i:i + len(cells) - width + 1])]
            elif (
                sep == "wide"
                and len(cells) == width - 1
                and len(table.columns) >= 2
                and table.columns[0] in {"parcel_number", "line_number"}
                and table.columns[1] == "item_code"
                and len(cells[0].split()) == 2
            ):
                first, second = cells[0].split()
                cells = [first, second] + cells[1:]
            # Keep invoice non-item charge/footer rows (freight, insurance, VAT, bank) out of line items
            first = next((v for v in cells if v), "")
            if table.kind == "invoice" and (
                _INVOICE_NON_ITEM_LINE.match(first) or _INVOICE_NON_ITEM_LINE.match(line.strip())
            ):
                outside.append(line)
                continue
            end = re.match(r"^(?:page \d|invoice (?:no|number)|packing list|commercial invoice|supplier:|currency:|grand total:|total amount:|total packages:|إجمالي الفاتورة:)", line.strip(), re.I)
            if len(cells) > 1 and not end:
                table.rows.append((number, cells))
                continue
            _consume(table, result)
            table = None
        outside.append(line)
    if table:
        _consume(table, result)
    result.outside = "\n".join(outside)
    return result


_SELLER = re.compile(
    r"^(?:(?:supplier|seller)(?:\s*/\s*exporter)?|vendor|exporter|shipper|sold by|shipped by|fournisseur|fornitore|"
    r"المورد|البائع|المصدر|المُصدِّر\s*(?:\(البائع\))?)\s*(?:name\s*)?(?:[:：|]|$)\s*(?:شركة\s+(?=[A-Za-z]))?(.*)$", re.I,
)
_LEGAL = re.compile(r"\b(?:Co\.?,?\s*Ltd|Ltd|Limited|Inc|Corp|LLC|GmbH|S\.?p\.?A|S\.?A\.?S|UAB)\.?(?=\s|,|$)", re.I)
_OTHER = re.compile(r"^(?:bill to|ship to|buyer|importer|consignee|customer|sold to|messers|messrs|client|المستورد|المشتري)\b", re.I)


def printed_supplier(text: str) -> str | None:
    """Only a labelled party or a legal name in the issuer block, never an address lookup."""
    lines = [s.strip() for s in text.splitlines() if s.strip()]
    for i, line in enumerate(lines):
        match = _SELLER.match(line)
        if match:
            name = match[1] or (lines[i+1] if i+1 < len(lines) else "")
            if name and not _OTHER.match(name) and not re.search(r"invoice|packing list|^tax id", name, re.I):
                return re.split(r"\s+\(|\||\s{2,}", name)[0].strip()
    for line in lines[:12]:
        if _OTHER.match(line):
            break
        if re.search(r"invoice|packing list|invoice no|payment|address|@|https?://|[|:]", line, re.I):
            continue
        for part in re.split(r"\s+[-–—]\s+", line):
            legal = _LEGAL.search(part)
            if legal and not part[0].isdigit():
                return part[:legal.end()] if legal.start() else part.strip()
    return None


def packing_for_order(row: dict) -> dict:
    """Keep quantities and package counts independent, including non-piece units."""
    result = dict(row)
    for source, target in (("packages_count", "qty_pkg"), ("gross_weight_kg", "total_gross_weight_kg"),
                           ("net_weight_kg", "total_net_weight_kg")):
        if source in row:
            result[target] = row[source]
    if "total_cbm" not in row and all((row.get(k) or 0) > 0 for k in ("length_cm", "width_cm", "height_cm", "packages_count")):
        volume = row["length_cm"] * row["width_cm"] * row["height_cm"] * row["packages_count"] / 1_000_000
        if math.isfinite(volume):
            result["calculated_cbm"] = result["total_cbm"] = round(volume, 3)
    if row.get("unit") == "PCS" and "quantity" in row:
        result["qty_pcs"] = row["quantity"]
    return result
