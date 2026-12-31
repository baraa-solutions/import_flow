"""Canonical invoice goods amount shared by settlement and customs estimates."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from .validators import coded_error

FOB_NET_VALUE_INVALID = "FOB_NET_VALUE_INVALID"
ZERO = Decimal(0)


def _invalid(invoice_no):
    return coded_error(
        422, FOB_NET_VALUE_INVALID,
        f"قيمة الفاتورة {invoice_no or '-'} غير صحيحة. تحقّق من الصافي والخصم والدفعة المقدّمة وهامش التمويل.",
        invoice_no=invoice_no,
    )


def _amount(value: Any, invoice_no: str | None) -> Decimal:
    if value is None or (isinstance(value, str) and not value.strip()):
        return ZERO
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise _invalid(invoice_no) from exc
    if not number.is_finite() or number < ZERO:
        raise _invalid(invoice_no)
    return number


@dataclass(frozen=True)
class CommercialValue:
    gross: Decimal
    discount: Decimal
    financing: Decimal
    advance: Decimal

    @property
    def goods(self) -> Decimal:
        return self.gross - self.discount - self.financing


def commercial_value(
    amount: Any, *, invoice_no: str | None = None, advance: Any = None,
    is_net: bool = False, customs_total: Any = None, discount: Any = None,
    financing: Any = None,
) -> CommercialValue:
    """The printed net is final, including origin tax and commercial discounts.

    Existing gross-amount rows may carry an explicit pre-advance total. A
    corrected net replaces any cached total. No tax estimate is made here.
    """
    gross = _amount(amount, invoice_no)
    advance = _amount(advance, invoice_no)
    explicit = _amount(customs_total, invoice_no)
    discount = _amount(discount, invoice_no)
    financing = _amount(financing, invoice_no)
    if is_net is True:
        gross += advance
        discount = ZERO
    elif explicit:
        # A legacy pre-advance total already includes discounts and excludes financing markup.
        gross = explicit
        discount = ZERO
        financing = ZERO
    result = CommercialValue(gross, discount, financing, advance)
    if result.goods < ZERO:
        raise _invalid(invoice_no)
    return result


def invoice_value(invoice: dict) -> CommercialValue:
    amount = next((invoice[field] for field in ("amount", "total_amount", "total_fob")
                   if invoice.get(field) not in (None, "")), None)
    advance = next((invoice[field] for field in ("advance_deducted_amount", "advance_deducted_fx")
                    if invoice.get(field) not in (None, "")), None)
    return commercial_value(
        amount, invoice_no=invoice.get("invoice_no") or invoice.get("invoice_number"),
        advance=advance,
        is_net=invoice.get("amount_is_net_after_advance") is True,
        customs_total=invoice.get("customs_total_fx"), discount=invoice.get("discount_amount"),
        financing=invoice.get("financing_markup_amount"),
    )


def commercial_invoices(db, imp) -> list[dict]:
    """Use a single source so an approved revision never doubles a legacy row."""
    import settings

    legacy = imp.invoices_data if isinstance(imp.invoices_data, list) else []
    if not settings.USE_RELATIONAL_SUPPLIER_INVOICES:
        return legacy
    from modules.supplier_invoices.model import SupplierInvoice

    rows = db.query(SupplierInvoice).filter(
        SupplierInvoice.import_file_id == imp.import_file_id,
        SupplierInvoice.invoice_role.in_(("COMMERCIAL", "FINAL")),
        SupplierInvoice.approval_status == "APPROVED",
        SupplierInvoice.is_active.is_(True),
    ).order_by(SupplierInvoice.invoice_id).all()
    if not rows:
        return legacy
    return [
        {
            "invoice_no": row.invoice_number,
            "invoice_date": row.invoice_date,
            "currency": row.currency_code,
            # The approved customs total already excludes the financing markup.
            "amount": (row.customs_total_fx + (row.financing_markup_fx or ZERO)
                       if row.customs_total_fx is not None else row.computed_total_fx),
            "financing_markup_amount": row.financing_markup_fx,
            "advance_deducted_amount": row.advance_deducted_fx,
        }
        for row in rows
    ]
