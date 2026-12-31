"""Supplier withholding policy. Import-side Form 46 taxes are unrelated."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, NamedTuple

from modules.common.decimal_money import q_money, to_decimal
from modules.common.errors import CodedHTTPException

_EGYPT = {"eg", "egy", "egypt", "مصر", "جمهورية مصر العربية", "arab republic of egypt"}
ZERO = Decimal("0")


def is_foreign_country(country: str | None, code: str | None = None) -> bool:
    """Fail closed: unknown domicile or conflicting country/ISO code is treated as foreign."""
    iso = (code or "").strip()
    name = (country or "").strip()
    if not iso and not name:
        return True
    if iso and iso.casefold() not in _EGYPT:
        return True
    if name and name.casefold() not in _EGYPT:
        return True
    return False


def check_master(changes: dict, current=None, *, supplier=False) -> None:
    """A country change to foreign clears a former domestic flag atomically."""
    field = "foreign_exporter_country" if supplier else "country"
    if current is not None and not {field, "foreign_exporter_country_code", "wht_subject"} & changes.keys():
        return
    country = changes.get(field, getattr(current, field, None))
    code = None
    if supplier:
        code = changes.get("foreign_exporter_country_code", getattr(current, "foreign_exporter_country_code", None))
    if is_foreign_country(country, code):
        if changes.get("wht_subject"):
            raise foreign_error()
        changes["wht_subject"] = False


def foreign_error() -> CodedHTTPException:
    return CodedHTTPException(422, "WHT_FOREIGN_FORBIDDEN", "لا يجوز تطبيق الخصم من المنبع على مورد أجنبي.")


def resolve_subject(master, requested: bool | None, *, claimed=False) -> bool:
    """An invoice override is allowed for domestic suppliers only."""
    if master is None:
        if requested or claimed:
            raise CodedHTTPException(422, "WHT_PROVIDER_REQUIRED", "اختر موردًا مسجلاً قبل تطبيق الخصم من المنبع.")
        return False
    if master.is_foreign:
        if requested or claimed:
            raise foreign_error()
        return False
    if requested is not None:
        return requested
    # A pre-policy domestic master may have no recorded preference.
    return bool(master.wht_subject if master.wht_subject is not None else claimed)


def taxable_base(amount, vat_included: bool, vat_amount, *, subject=True) -> Decimal:
    value, vat = to_decimal(amount), to_decimal(vat_amount)
    if vat < ZERO or (vat_included and vat > value):
        raise CodedHTTPException(422, "WHT_VAT_INVALID", "تحقق من قيمة الضريبة ومبلغ الفاتورة.")
    if vat_included and subject and vat == ZERO and value > ZERO:
        raise CodedHTTPException(422, "WHT_VAT_REQUIRED", "أدخل قيمة ضريبة القيمة المضافة للفاتورة الشاملة للضريبة.")
    return value - vat if vat_included else value


class Amounts(NamedTuple):
    base: Decimal
    withheld: Decimal
    net: Decimal


def amounts(amount, vat_included: bool, vat_amount, subject: bool, rate_percent) -> Amounts:
    """Rates are percentages. Round only final posted monetary amounts."""
    base = taxable_base(amount, vat_included, vat_amount, subject=subject)
    rate = to_decimal(rate_percent)
    if not ZERO <= rate <= 100:
        raise CodedHTTPException(422, "WHT_VAT_INVALID", "تحقق من نسبة الخصم من المنبع.")
    withheld = q_money(base * rate / 100) if subject else ZERO
    return Amounts(base, withheld, q_money(base + to_decimal(vat_amount) - withheld))


def clearance_rate(db, on_date: date, invoice_code: str) -> Decimal:
    from modules.financial_settlement.model import WHT_CLEARANCE_SERVICES
    from modules.financial_settlement.repository import get_effective_tax_rate

    record = get_effective_tax_rate(db, WHT_CLEARANCE_SERVICES, on_date)
    if record is None:
        raise CodedHTTPException(
            409, "WHT_RATE_NOT_CONFIGURED", "اضبط نسبة الخصم من المنبع السارية بتاريخ الفاتورة.",
            tax_code=WHT_CLEARANCE_SERVICES, on_date=on_date.isoformat(), invoice_code=invoice_code,
        )
    return to_decimal(record.rate_percent)


def _parse_bool(value: Any, *, field_name: str, allow_none: bool = False) -> bool | None:
    if value is None:
        return None if allow_none else False
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        norm = value.strip().casefold()
        if norm in {"true", "1", "yes"}:
            return True
        if norm in {"false", "0", "no", ""}:
            return False
    raise CodedHTTPException(422, "WHT_PROVIDER_REQUIRED", f"حدد قيمة منطقية صحيحة للحقل {field_name}.")


def _safe_decimal(value: Any) -> Decimal:
    if isinstance(value, bool):
        raise CodedHTTPException(422, "WHT_VAT_INVALID", "تحقق من بيانات الضريبة.")
    try:
        return to_decimal(value)
    except (ValueError, TypeError, ArithmeticError) as exc:
        raise CodedHTTPException(422, "WHT_VAT_INVALID", "تحقق من بيانات الضريبة.") from exc


def validate_supplier_invoice(supplier, data: Any) -> bool:
    """Validate unstructured import-file invoice rows before writing their JSON."""
    row = data if isinstance(data, dict) else data.model_dump()
    wht_deducted = _parse_bool(row.get("wht_deducted"), field_name="wht_deducted")
    claim = bool(wht_deducted) or any(
        _safe_decimal(row.get(k)) != ZERO
        for k in (
            "wht_amount", "wht_rate", "tax_withholding_rate", "tax_withheld_amount",
            "withholding_tax_amount_egp", "wht_amount_egp", "withholding_tax_rate",
        )
    )
    flag = _parse_bool(row.get("wht_subject"), field_name="wht_subject", allow_none=True)
    vat_included = bool(_parse_bool(row.get("vat_included"), field_name="vat_included"))
    vat_val = _safe_decimal(row.get("vat_amount"))
    if vat_val < ZERO:
        raise CodedHTTPException(422, "WHT_VAT_INVALID", "تحقق من قيمة الضريبة ومبلغ الفاتورة.")
    subject = resolve_subject(supplier, flag, claimed=claim)
    if subject and vat_included:
        raw_amount = row.get("amount")
        if raw_amount is None:
            raw_amount = row.get("amount_egp")
        if raw_amount is None:
            raw_amount = row.get("total_amount")
        taxable_base(_safe_decimal(raw_amount), True, vat_val)
    return subject
