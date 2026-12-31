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
    """Prefer the supplier ISO code. Unknown domicile cannot authorize a deduction."""
    value = (code or "").strip() or (country or "").strip()
    return value.casefold() not in _EGYPT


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


def validate_supplier_invoice(supplier, data: Any) -> bool:
    """Validate unstructured import-file invoice rows before writing their JSON."""
    row = data if isinstance(data, dict) else data.model_dump()
    try:
        claim = bool(row.get("wht_deducted")) or any(to_decimal(row.get(k)) for k in (
            "wht_amount", "wht_rate", "tax_withholding_rate", "tax_withheld_amount",
            "withholding_tax_amount_egp", "wht_amount_egp", "withholding_tax_rate",
        ))
    except ValueError as exc:
        raise CodedHTTPException(422, "WHT_VAT_INVALID", "تحقق من بيانات الضريبة.") from exc
    flag = row.get("wht_subject")
    if flag is not None and not isinstance(flag, bool):
        raise CodedHTTPException(422, "WHT_PROVIDER_REQUIRED", "حدد خضوع المورد للخصم من المنبع بنعم أو لا.")
    subject = resolve_subject(supplier, flag, claimed=claim)
    if subject and row.get("vat_included"):
        taxable_base(row.get("amount"), True, row.get("vat_amount"))
    return subject
