"""Read invoice and packing tables by column meaning, independently of the issuer."""
from __future__ import annotations

import csv
import math
import re
import unicodedata
from dataclasses import dataclass, field

from .ai_parser_core import _parse_flexible_number, detect_document_number_format


def _key(value: str) -> str:
    value = unicodedata.normalize("NFKD", value.casefold())
    return "".join(c for c in value if c.isalnum())


_LABELS = {
    "item_code": "sku|code|item code|item no|item number|product code|article no|article|part no|part number|material code|ref|reference|codice|référence|artikelnummer|كود الصنف|رقم الصنف|رمز الصنف|الكود",
    "description": "description|product description|item description|goods description|description of goods|product|item name|goods|designation|descrizione|bezeichnung|الوصف|الصنف|البيان|وصف الصنف|اسم الصنف",
    "quantity": "qty|quantity|q.ty|delivered|pieces|pcs|qty pcs|quantity pcs|qta|quantità|quantité|menge|cantidad|الكمية|كمية|عدد القطع",
    "unit": "unit|uom|unit of measure|u.m.|unité|einheit|الوحدة|وحدة القياس",
    "unit_price": "unit price|price|price per unit|sales price|rate|prezzo|prix unitaire|einzelpreis|precio unitario|سعر الوحدة|سعر الوحده|السعر",
    "total_price": "amount|total|line total|net amount|line amount|net price|total price|value|importo|montant|gesamtpreis|importe|القيمة|المبلغ|الإجمالي|إجمالي البند",
    "customs_value": "customs value|customs amount|القيمة الجمركية",
    "hs_code": "hs|hs code|hts|commodity code|tariff code|voce doganale|البند الجمركي",
    "country_of_origin": "origin|coo|country of origin|origine|بلد المنشأ|المنشأ",
    "packages_count": "packages|pkgs|qty pkg|qty pkgs|no of packages|package count|cartons|ctns|ctn|boxes|colli|colis|عدد الطرود|الطرود|عدد الكراتين|كراتين",
    "package_type": "package type|packing type|نوع الطرد|نوع العبوة",
    "gross_weight_kg": "gw|gross|gross wt|gross weight|weight brutto|peso lordo|poids brut|bruttogewicht|الوزن الإجمالي|الوزن القائم|وزن إجمالي",
    "net_weight_kg": "nw|net wt|net weight|weight netto|peso netto|poids net|nettogewicht|الوزن الصافي|وزن صافي",
    "total_cbm": "cbm|volume|m3|volume mc|measurement|meas|الحجم|الحجم بالمتر المكعب",
    "configuration": "configuration|specification|model|الموديل",
    "color": "colour|color|اللون",
    "lot_number": "lot|lot no|batch|batch no|رقم الدفعة",
    "parcel_number": "parcel no|package no|box no|رقم الطرد",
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
_PACK = {"gross_weight_kg", "net_weight_kg", "total_cbm", "packages_count", "package_type", "parcel_number", "pallet_number"}
_PACK.update(_DIMENSIONS.values())
_NUMERIC = _PRICE | set(_DIMENSIONS.values()) | {"quantity", "gross_weight_kg", "net_weight_kg", "total_cbm", "packages_count"}
_TOTAL = re.compile(r"^(?:grand total|total[s]?|sub[ -]?total|totale|somme|الإجمالي|الإجمالى|المجموع)\b", re.I)
_UNIT = re.compile(r"\s*[\[(]?(kg[s]?|كجم|cbm|m[³3]|usd|eur|gbp|egp|cny|sar|aed|pcs|sqm|m[²2])[\])]?\s*$", re.I)
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫٬", "01234567890123456789.,")
_WIDE = re.compile(r"\s{2,}")
_RULE = re.compile(r"[-+|: =_─]+")
_SIMPLE_HEADER = re.compile(
    r"item (?:code|number|name|no)|unit price|sales price|total price|line total|"
    r"gross weight|net weight|hs code|part no|product code|country of origin|"
    r"سعر الوحدة|كود الصنف|وصف الصنف|الوزن الإجمالي|الوزن الصافي|عدد الطرود|\S+", re.I,
)


def _column(label: str) -> str | None:
    name = _COLUMNS.get(_key(label))
    if name:
        return name
    unit = _UNIT.search(label)
    if not unit:
        return None
    name = _COLUMNS.get(_key(label[:unit.start()]))
    suffix = _key(unit.group(1))
    if name in {"gross_weight_kg", "net_weight_kg"} and suffix in {"kg", "kgs", "كجم"}:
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
    if "itemcode" in {_key(label) for label in labels}:
        # A separate ordinal is not a second product identifier.
        columns = ["line_number" if _key(label) == "itemno" else col for label, col in zip(labels, columns)]
    names = set(columns)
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
    for line, cells in table.rows:
        if len(cells) != len(names):
            result.warn("TABLE_ROW_WIDTH", line)
            continue
        fields = {name: v for name, v in zip(names, cells) if name and v}
        if not fields:
            continue
        marker = next((v.rstrip(":") for v in cells if _TOTAL.fullmatch(v.rstrip(":"))), "")
        if marker.lower().replace(" ", "").replace("-", "") == "subtotal":
            continue
        is_total = bool(marker)
        for name in fields.keys() & _NUMERIC:
            value = _number(fields[name], name, locale)
            if value is None:
                result.warn("UNRESOLVED_TABLE_NUMBER", line, name)
            fields[name] = value
        if is_total:
            for col, target in (("total_price", "total_amount"), ("packages_count", "total_packages"),
                                ("net_weight_kg", "total_net_weight_kg"), ("gross_weight_kg", "total_gross_weight_kg"),
                                ("total_cbm", "total_cbm")):
                if fields.get(col) is not None:
                    if target in result.totals and result.totals[target] != fields[col]:
                        result.warn("CONFLICTING_TABLE_TOTALS", line, col)
                        result.totals[target] = None
                    else:
                        result.totals[target] = fields[col]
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
        getattr(result, table.kind).append(fields)


def read_document_tables(text: str) -> DocumentTables:
    result = DocumentTables()
    # Numbered items with a following tariff/origin block are multi-line records.
    blocks = bool(re.search(r"(?im)^\s*Item\s+N(?:°|o|r)\s*:", text))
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
        if header and blocks and header.separator in {"words", "wide"} and "customs_value" in header.columns:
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
