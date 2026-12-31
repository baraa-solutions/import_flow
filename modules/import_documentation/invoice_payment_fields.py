"""Read explicit invoice payment labels without valuing customs or estimating taxes."""

from __future__ import annotations

import re
from decimal import Decimal

from .ai_parser_core import detect_document_number_format

_LABEL = re.compile(
    r"^(?:(?P<net>net to pay|amount payable|amount due|balance due|net payable|صافي الدفع|صافي المبلغ المطلوب دفعه)"
    r"|(?P<advance>less[: ]+(?:advance(?: payment)?|deposit|prepayment)|(?:advance(?: payment)?|deposit|prepayment) deducted"
    r"|deducted advance(?: payment)?|خصم الدفعة المقدمة|الدفعة المقدمة المخصومة)"
    r"|(?P<tax>(?:country of origin tax|origin tax|origin vat|ضريبة بلد المنشأ)(?: included| المشمولة)?))"
    r"(?=[:\s]|$)",
    re.I,
)
_MONEY = re.compile(
    r"(?P<sign>[-−])?\s*(?P<currency>[A-Z]{3}|[$€£])?\s*(?P<minus>[-−])?\s*"
    r"(?P<number>\d+(?:[.,]\d+)?|\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d{1,3}(?:\.\d{3})+(?:,\d+)?)"
    r"\s*(?P<suffix>[A-Z]{3}|[$€£])?", re.I,
)
_SYMBOLS = {"$": "USD", "€": "EUR", "£": "GBP"}
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫٬", "01234567890123456789.,")


def json_money(value: Decimal) -> float | str:
    """Keep the numeric API where lossless, otherwise send the original decimal digits."""
    number = float(value)
    return number if Decimal(str(number)) == value else format(value, "f")


def _money(token: str, locale: str) -> Decimal | None:
    if len(token) > 48:
        return None
    if "." in token and "," in token:
        locale = "US" if token.rindex(".") > token.rindex(",") else "EU"
    elif token.count(".") > 1:
        locale = "EU"
    elif token.count(",") > 1:
        locale = "US"
    elif m := re.fullmatch(r"(\d+)([.,])(\d+)", token):
        integer, separator, fraction = m.groups()
        if len(fraction) != 3 or integer == "0" or len(integer) > 3:
            locale = "EU" if separator == "," else "US"
        elif locale == "AMBIGUOUS":
            return None
    if locale == "EU":
        token = token.replace(".", "").replace(",", ".")
    else:
        token = token.replace(",", "")
    return Decimal(token)


def apply_invoice_payment_fields(text: str, fields: dict) -> None:
    """Only explicit deductions paired with a single printed payable can be added back."""
    values: dict[str, set[Decimal]] = {"net": set(), "advance": set(), "tax": set()}
    net_sequence: list[Decimal] = []
    currencies: set[str] = set()
    invalid = False
    locale = detect_document_number_format(text)
    for raw in text.splitlines():
        line = " ".join(raw.replace("|", " ").split())
        label = _LABEL.match(line)
        if not label:
            continue
        key = label.lastgroup
        raw_value = line[label.end():].lstrip(": ").translate(_DIGITS)
        match = _MONEY.fullmatch(raw_value)
        if not match and key == "net":
            # Handle 2 identical money columns on the same line (e.g. "Net to pay EUR 4.295,00 4.295,00")
            parts = raw_value.split()
            if len(parts) == 3 and parts[1] == parts[2]:
                match = _MONEY.fullmatch(f"{parts[0]} {parts[1]}")
            elif len(parts) == 2 and parts[0] == parts[1]:
                match = _MONEY.fullmatch(parts[0])
        if not match or (key != "advance" and (match["sign"] or match["minus"])):
            invalid = True
            continue
        value = _money(match["number"], locale)
        if value is None:
            invalid = True
            continue
        for symbol in (match["currency"], match["suffix"]):
            if symbol:
                currencies.add(_SYMBOLS.get(symbol, symbol.upper()))
        values[key].add(value)
        if key == "net":
            net_sequence.append(value)
    if not invalid and not any(values.values()):
        return
    if fields.get("currency"):
        currencies.add(str(fields["currency"]).upper())
    if any(w.get("code") == "MULTIPLE_CURRENCIES" for w in fields.get("extraction_warnings", [])):
        invalid = True
    # Multi-order invoices print one "Net to pay" subtotal per order followed by the grand total.
    resolved_net: Decimal | None = None
    if len(values["net"]) == 1:
        resolved_net = next(iter(values["net"]))
    elif len(values["net"]) > 1:
        if not values["advance"] and len(net_sequence) >= 3:
            last_net = net_sequence[-1]
            if sum(net_sequence[:-1]) == last_net:
                resolved_net = last_net
        if resolved_net is None:
            invalid = True
    if len(currencies) > 1 or len(values["advance"]) > 1 or len(values["tax"]) > 1:
        invalid = True
    if values["advance"] and resolved_net is None:
        invalid = True
    if invalid:
        fields["requires_review"] = True
        fields.setdefault("extraction_warnings", []).append({"code": "INVOICE_PAYMENT_REVIEW"})
        return
    if currencies:
        fields["currency"] = next(iter(currencies))
    if values["tax"]:
        fields["origin_tax_amount"] = json_money(next(iter(values["tax"])))
    if resolved_net is not None:
        fields["total_amount"] = json_money(resolved_net)
        if values["advance"] and (advance := next(iter(values["advance"]))) > 0:
            fields["amount_is_net_after_advance"] = True
            fields["advance_deducted_amount"] = json_money(advance)
