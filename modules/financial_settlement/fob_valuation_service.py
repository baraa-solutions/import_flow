"""
Single Net FOB Valuation Engine, Applied FX Anchor & Zero Double-Counting Guarantee (Trello qJZNzixC).

One source of truth for the commercial goods value of an import file. Every consumer (CLO-01 invoice ledger,
CLO-02 actual landed cost, PL-08 estimate, reports, customs base) reads the goods value from here instead of
re-deriving it from ``invoices_data``.

Net FOB (per commercial invoice, in the invoice currency)::

    gross_amount               invoice total as billed (before the commercial discount)
  - discount_amount            commercial discount granted by the supplier
  - financing_markup_amount    supplier financing interest / deferred-payment markup included in the price
  = net_fob_foreign            the goods value: the only figure that enters the customs base and the FOB row

    payable_foreign = net_fob_foreign + financing_markup_amount   (what the supplier is actually paid)

The financing markup is a cost of the importer (landed cost, own "Supplier Financing Markup" row) but never part
of the goods value or of the customs / VAT base, so duties are not inflated.

FX Anchor Policy (which rate applies to which figure):

* Accounting / landed cost: the rate of the payment event of the file's exclusive payment pathway
  (``import_files.payment_term``, PR #205):

      LC               trade-finance FX booking of the LC (margin cover)          -> LC_MARGIN_COVER
      CAD              trade-finance FX booking of the collection (document pay)  -> CAD_DOCUMENT_PAYMENT
      ADVANCE_PAYMENT  bank debit of the paid SWIFT requests (outward remittance) -> SWIFT_REMITTANCE
      OPEN_ACCOUNT     bank debit of the maturity settlement                       -> OPEN_ACCOUNT_SETTLEMENT

  Source precedence per currency: active FX records of the file's finance instrument (their *booking* rate),
  else the paid payment requests (``paid_amount_egp / transferred amount``). The part of an invoice not covered
  by an anchor event uses the invoice stored rate, else the commercial rate on the invoice date (provisional).
  Using the FX *booking* rate is what makes ``goods + Realized FX Variance (settlement - booking)`` equal the
  goods at the settlement rate (the #212 review finding): the variance row is never applied on top of a goods
  row valued at another rate.
* Customs value: net FOB x the customs rate in force on the declaration (Form 46) date (PR #211). Financing
  markup excluded.
* Open Account: until the maturity payment, the uncovered amount is revalued mark-to-market at the current
  commercial rate. The difference is *unrealized*: reported (and snapshotted) only, never added to the landed
  cost. On settlement it becomes realized through the anchor rate.

Zero double counting:

* An invoice recorded twice in ``invoices_data`` (same number and currency) counts once (message
  ``FOB_DUPLICATE_INVOICE_IGNORED``).
* The goods value appears in exactly one ledger row per invoice (category ``Commercial Goods``); supplier
  payments only settle that row and are never added as a cost; ``ensure_no_fob_double_count`` checks the
  ledger against the valuation.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from modules.common.validators import ensure_file_open, require_active
from modules.import_files.model import ImportFile

from .commercial_value import (
    FOB_NET_VALUE_INVALID,
    commercial_invoices,
    commercial_value,
    invoice_value,
)
from .landed_cost_engine_service import SettlementFx, _as_date, _message, cairo_today
from .schemas import (
    FobInvoiceValuationSchema,
    FobValuationResponse,
    MarkToMarketExposureSchema,
    SettlementMessage,
)
from .validators import (
    SETTLEMENT_CURRENCY_MISSING,
    SETTLEMENT_FX_RATE_MISSING,
    coded_error,
    currency_missing_error,
)

IMPORT_FILE_LABEL_AR = "ملف الشحنة"

# Ledger categories (the goods row and the separated financing markup row).
GOODS_CATEGORY = "Commercial Goods"
GOODS_SOURCE_MODULE = "Commercial Invoice"
FINANCING_MARKUP_CATEGORY = "Supplier Financing Markup"

# FX anchor sources (import_files.fob_rate_source).
FX_SOURCE_SWIFT_REMITTANCE = "SWIFT_REMITTANCE"
FX_SOURCE_LC_MARGIN_COVER = "LC_MARGIN_COVER"
FX_SOURCE_CAD_DOCUMENT_PAYMENT = "CAD_DOCUMENT_PAYMENT"
FX_SOURCE_OPEN_ACCOUNT_SETTLEMENT = "OPEN_ACCOUNT_SETTLEMENT"
FX_SOURCE_INVOICE_RATE = "INVOICE_RATE"
FX_SOURCE_COMMERCIAL_RATE = "COMMERCIAL_RATE"
FX_SOURCE_LOCAL_CURRENCY = "LOCAL_CURRENCY"
FX_SOURCE_MIXED = "MIXED"
FX_SOURCES: Tuple[str, ...] = (
    FX_SOURCE_SWIFT_REMITTANCE,
    FX_SOURCE_LC_MARGIN_COVER,
    FX_SOURCE_CAD_DOCUMENT_PAYMENT,
    FX_SOURCE_OPEN_ACCOUNT_SETTLEMENT,
    FX_SOURCE_INVOICE_RATE,
    FX_SOURCE_COMMERCIAL_RATE,
    FX_SOURCE_LOCAL_CURRENCY,
    FX_SOURCE_MIXED,
)

# Payment pathway (import_files.payment_term / instrument_type) -> anchor source of its payment event.
PATHWAY_ANCHOR_SOURCE: Dict[str, str] = {
    "ADVANCE_PAYMENT": FX_SOURCE_SWIFT_REMITTANCE,
    "LC": FX_SOURCE_LC_MARGIN_COVER,
    "CAD": FX_SOURCE_CAD_DOCUMENT_PAYMENT,
    "OPEN_ACCOUNT": FX_SOURCE_OPEN_ACCOUNT_SETTLEMENT,
}

BASIS_INVOICE = "INVOICE"
BASIS_ESTIMATE = "ESTIMATE"
BASIS_NONE = "NONE"

# Coded errors / messages.
FOB_DOUBLE_COUNT_DETECTED = "FOB_DOUBLE_COUNT_DETECTED"
FOB_DUPLICATE_INVOICE_IGNORED = "FOB_DUPLICATE_INVOICE_IGNORED"
FOB_CUSTOMS_DATE_PENDING = "FOB_CUSTOMS_DATE_PENDING"
FOB_CUSTOMS_RATE_MISSING = "FOB_CUSTOMS_RATE_MISSING"
FOB_MTM_RATE_MISSING = "FOB_MTM_RATE_MISSING"

MONEY_TOLERANCE_EGP = 0.01


# ── Value objects ───────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class FxAnchorEvent:
    """One financial event that fixed an EGP amount for a foreign-currency amount (bank debit / FX booking)."""

    currency: str
    foreign_amount: float
    egp_amount: float
    event_date: Optional[date]
    source: str
    reference: Optional[str] = None

    @property
    def rate(self) -> float:
        return self.egp_amount / self.foreign_amount if self.foreign_amount > 0 else 0.0


_TWO_DP = Decimal("0.01")
_SIX_DP = Decimal("0.000001")


def _dec(value: Any) -> Decimal:
    """Convert numeric input to ``Decimal`` without float round-tripping loss."""
    if value is None:
        return Decimal("0")
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def _q2(value: Decimal) -> Decimal:
    return value.quantize(_TWO_DP, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class FobInvoiceInput:
    """Invoice amount, with an explicit marker for net after advance.

    Origin tax stays included. The default preserves legacy gross amounts.
    """

    invoice_no: str
    currency: Optional[str]
    gross_amount: float | Decimal
    fallback_rate: Optional[float]
    fallback_source: str = FX_SOURCE_INVOICE_RATE
    invoice_date: Optional[date] = None
    discount_amount: float | Decimal = 0.0
    financing_markup_amount: float | Decimal = 0.0
    advance_deducted_amount: float | Decimal = 0.0
    customs_total_fx: Optional[float | Decimal] = None
    amount_is_net_after_advance: bool = False


@dataclass
class FobInvoiceValuation:
    invoice_no: str
    invoice_date: Optional[date]
    currency: Optional[str]
    gross_amount: float | Decimal
    discount_amount: float | Decimal
    financing_markup_amount: float | Decimal
    net_fob_foreign: float | Decimal
    payable_foreign: float | Decimal
    anchored_foreign: float
    anchor_rate: Optional[float]
    fallback_rate: Optional[float]
    applied_rate: Optional[float]
    payable_egp: Optional[float]
    net_fob_egp: Optional[float]
    financing_markup_egp: Optional[float]
    rate_source: str
    rate_date: Optional[date]
    customs_rate: Optional[float] = None
    customs_value_egp: Optional[float | Decimal] = None
    advance_deducted_amount: float | Decimal = 0.0

    def egp_for_foreign(self, foreign_amount: float | Decimal) -> Optional[float]:
        """EGP value of ``foreign_amount`` of this invoice's payable: anchored first, then the fallback rate."""
        if self.payable_egp is None or (self.currency != "EGP" and self.fallback_rate is None and self.anchor_rate is None):
            return None
        amount = max(0.0, min(float(foreign_amount or 0.0), float(self.payable_foreign)))
        if self.currency == "EGP":
            return round(amount, 2)
        anchored = min(amount, float(self.anchored_foreign))
        egp = anchored * (float(self.anchor_rate) if self.anchor_rate else 0.0) + (amount - anchored) * (float(self.fallback_rate) if self.fallback_rate else 0.0)
        return min(round(egp, 2), float(self.payable_egp))


@dataclass
class MarkToMarketExposure:
    """Open Account revaluation of the not-yet-settled foreign amount of one currency (unrealized)."""

    currency: str
    open_foreign: float
    booked_rate: float
    current_rate: float
    as_of: date
    unrealized_fx_egp: float  # positive = loss (same sign convention as trade-finance variance)


@dataclass
class FobValuation:
    import_file_id: Optional[int]
    basis: str
    payment_term: Optional[str]
    lines: List[FobInvoiceValuation] = field(default_factory=list)
    duplicates_ignored: List[str] = field(default_factory=list)
    declaration_date: Optional[date] = None
    mark_to_market: List[MarkToMarketExposure] = field(default_factory=list)
    messages: List[SettlementMessage] = field(default_factory=list)

    @property
    def currencies(self) -> List[str]:
        return sorted({ln.currency for ln in self.lines if ln.payable_foreign > 0 or ln.gross_amount > 0})

    @property
    def fob_currency(self) -> Optional[str]:
        ccys = self.currencies
        return ccys[0] if len(ccys) == 1 else None

    @property
    def fob_foreign_amount(self) -> Optional[Decimal]:
        return sum((_dec(ln.net_fob_foreign) for ln in self.lines), Decimal("0")) if self.fob_currency else None

    @property
    def financing_markup_foreign(self) -> Optional[float]:
        return float(_q2(sum((_dec(ln.financing_markup_amount) for ln in self.lines), Decimal("0")))) if self.fob_currency else None

    @property
    def discount_foreign(self) -> Optional[float]:
        return float(_q2(sum((_dec(ln.discount_amount) for ln in self.lines), Decimal("0")))) if self.fob_currency else None

    @property
    def fob_total_egp(self) -> float:
        return round(sum(ln.net_fob_egp for ln in self.lines if ln.net_fob_egp is not None), 2)

    @property
    def financing_markup_egp(self) -> float:
        return round(sum(ln.financing_markup_egp for ln in self.lines if ln.financing_markup_egp is not None), 2)

    @property
    def payable_total_egp(self) -> float:
        return round(self.fob_total_egp + self.financing_markup_egp, 2)

    @property
    def fob_exchange_rate(self) -> Optional[float]:
        foreign = self.fob_foreign_amount
        if not foreign:
            return None
        return float((_dec(self.fob_total_egp) / _dec(foreign)).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP))

    @property
    def rate_source(self) -> Optional[str]:
        sources = {ln.rate_source for ln in self.lines if ln.payable_foreign > 0}
        if not sources:
            return None
        return sources.pop() if len(sources) == 1 else FX_SOURCE_MIXED

    @property
    def rate_date(self) -> Optional[date]:
        dates = [ln.rate_date for ln in self.lines if ln.rate_date is not None and ln.payable_foreign > 0]
        return max(dates) if dates else None

    @property
    def customs_value_egp(self) -> Optional[Decimal]:
        """Customs FOB base (net goods value at the customs rate of the declaration date); None while unknown.

        Retains exact ``Decimal`` precision without IEEE-754 float truncation (matches ``Numeric(20, 6)`` DB storage).
        """
        values = [ln.customs_value_egp for ln in self.lines if _dec(ln.net_fob_foreign) > 0]
        if not values or any(v is None for v in values):
            return None
        return sum((_dec(amount) for amount in values), Decimal("0"))

    @property
    def customs_exchange_rate(self) -> Optional[float]:
        if not self.fob_currency:
            return None
        rates = {ln.customs_rate for ln in self.lines if ln.net_fob_foreign > 0}
        return rates.pop() if len(rates) == 1 else None

    @property
    def unrealized_fx_egp(self) -> Optional[float]:
        if not self.mark_to_market:
            return None
        return round(sum(m.unrealized_fx_egp for m in self.mark_to_market), 2)


# ── Pure core ───────────────────────────────────────────────────────────────────

def resolve_commercial_gross_before_advance(
    raw_amount: float,
    advance_deducted_amount: float = 0.0,
    *,
    amount_is_net_after_advance: bool = False,
    customs_total_fx: Optional[float] = None,
    invoice_no: Optional[str] = None,
) -> float:
    """Restore only advances explicitly deducted from the invoice net."""
    return float(commercial_value(
        raw_amount, advance=advance_deducted_amount, invoice_no=invoice_no,
        is_net=amount_is_net_after_advance, customs_total=customs_total_fx,
    ).gross)


def net_fob_foreign(gross_amount: float, discount_amount: float = 0.0, financing_markup_amount: float = 0.0,
                    invoice_no: Optional[str] = None) -> float:
    """Goods value after genuine commercial discounts and separate financing."""
    return float(commercial_value(
        gross_amount, discount=discount_amount, financing=financing_markup_amount,
        invoice_no=invoice_no,
    ).goods)


def _invoice_key(inv: FobInvoiceInput) -> Tuple[str, str]:
    return ((inv.invoice_no or "").strip().upper(), (inv.currency or "").strip().upper())


def dedupe_invoice_inputs(inputs: Sequence[FobInvoiceInput]) -> Tuple[List[FobInvoiceInput], List[str]]:
    """Anti-duplication guard: an invoice number recorded twice in the same currency counts once (first kept)."""
    seen: set = set()
    kept: List[FobInvoiceInput] = []
    duplicates: List[str] = []
    for inv in inputs:
        key = _invoice_key(inv)
        if key[0] and key in seen:
            duplicates.append(inv.invoice_no)
            continue
        seen.add(key)
        kept.append(inv)
    return kept, duplicates


@dataclass
class _AnchorPool:
    foreign: float = 0.0
    egp: float = 0.0
    remaining: float = 0.0
    last_date: Optional[date] = None
    sources: set = field(default_factory=set)

    @property
    def rate(self) -> float:
        return self.egp / self.foreign if self.foreign > 0 else 0.0

    @property
    def source(self) -> str:
        return next(iter(self.sources)) if len(self.sources) == 1 else FX_SOURCE_MIXED


def build_anchor_pools(events: Iterable[FxAnchorEvent]) -> Dict[str, _AnchorPool]:
    """Weighted anchor rate per currency (sum EGP / sum foreign of the events)."""
    pools: Dict[str, _AnchorPool] = {}
    for ev in events:
        ccy = (ev.currency or "").strip().upper()
        if not ccy or ccy == "EGP" or ev.foreign_amount <= 0 or ev.egp_amount <= 0:
            continue
        pool = pools.setdefault(ccy, _AnchorPool())
        pool.foreign += float(ev.foreign_amount)
        pool.egp += float(ev.egp_amount)
        pool.remaining += float(ev.foreign_amount)
        pool.sources.add(ev.source)
        if ev.event_date and (pool.last_date is None or ev.event_date > pool.last_date):
            pool.last_date = ev.event_date
    return pools


def value_invoice(inv: FobInvoiceInput, pool: Optional[_AnchorPool]) -> FobInvoiceValuation:
    """Values one invoice; consumes the covered foreign amount from ``pool``."""
    raw_ccy = (inv.currency or "").strip().upper()
    ccy: Optional[str] = raw_ccy or None
    amounts = commercial_value(
        inv.gross_amount, advance=inv.advance_deducted_amount, invoice_no=inv.invoice_no,
        is_net=inv.amount_is_net_after_advance, customs_total=inv.customs_total_fx,
        discount=inv.discount_amount, financing=inv.financing_markup_amount,
    )
    net = amounts.goods
    markup = amounts.financing
    payable = net + markup
    payable_f = float(payable)

    if ccy == "EGP":
        anchored, anchor_rate, fallback, applied = 0.0, None, 1.0, 1.0
        payable_egp: Optional[float] = float(_q2(payable))
        net_fob_egp: Optional[float] = float(_q2(payable - markup))
        markup_egp: Optional[float] = float(_q2(markup))
        source, rate_date = FX_SOURCE_LOCAL_CURRENCY, inv.invoice_date
    elif ccy is None or inv.fallback_rate is None:
        anchored, anchor_rate, fallback, applied = 0.0, None, None, None
        payable_egp = None
        net_fob_egp = None
        markup_egp = None
        source, rate_date = inv.fallback_source, inv.invoice_date
    else:
        fallback = float(inv.fallback_rate)
        anchored = round(min(pool.remaining, payable_f), 2) if (pool and pool.remaining > 0) else 0.0
        anchor_rate = pool.rate if pool and pool.foreign > 0 else None
        if pool and anchored > 0:
            pool.remaining = max(0.0, pool.remaining - anchored)
        if anchored <= 0:
            applied = fallback
            payable_egp = float(_q2(payable * _dec(fallback)))
            source, rate_date = inv.fallback_source, inv.invoice_date
        elif anchored >= payable_f:
            applied = anchor_rate
            payable_egp = float(_q2(payable * _dec(anchor_rate)))
            source, rate_date = pool.source, pool.last_date
        else:
            payable_egp = float(
                _q2(_dec(anchored) * _dec(anchor_rate) + (payable - _dec(anchored)) * _dec(fallback))
            )
            applied = float(_dec(payable_egp) / payable)
            source, rate_date = FX_SOURCE_MIXED, pool.last_date
        markup_egp = (
            float(_q2(_dec(payable_egp) * markup / payable))
            if payable > 0 and markup > 0
            else 0.0
        )
        net_fob_egp = float(_q2(_dec(payable_egp) - _dec(markup_egp)))

    return FobInvoiceValuation(
        invoice_no=inv.invoice_no,
        invoice_date=inv.invoice_date,
        currency=ccy,
        gross_amount=amounts.gross,
        discount_amount=amounts.discount,
        financing_markup_amount=markup,
        net_fob_foreign=net,
        payable_foreign=payable,
        anchored_foreign=anchored,
        anchor_rate=round(anchor_rate, 6) if anchor_rate else None,
        fallback_rate=fallback,
        applied_rate=round(applied, 6) if applied is not None else None,
        payable_egp=payable_egp,
        net_fob_egp=net_fob_egp,
        financing_markup_egp=markup_egp,
        rate_source=source,
        rate_date=rate_date,
        advance_deducted_amount=amounts.advance,
    )


def value_fob_invoices(
    inputs: Sequence[FobInvoiceInput],
    events: Iterable[FxAnchorEvent] = (),
) -> Tuple[List[FobInvoiceValuation], List[str]]:
    """Net FOB per invoice with the FX anchor applied in invoice order. Returns (lines, duplicate numbers)."""
    kept, duplicates = dedupe_invoice_inputs(inputs)
    pools = build_anchor_pools(events)
    lines = [value_invoice(inv, pools.get((inv.currency or "").strip().upper())) for inv in kept]
    return lines, duplicates


def apply_customs_rates(lines: Sequence[FobInvoiceValuation], customs_rates: Dict[str, Optional[float]]) -> None:
    """Customs base per line: net FOB (financing markup excluded) x the customs rate of the declaration date.

    Preserves exact ``Decimal`` arithmetic and quantizes ``customs_value_egp`` to 6 decimal places
    (``ROUND_HALF_UP``, matching ``Numeric(20, 6)`` DB storage) without IEEE-754 ``float`` truncation.
    """
    for ln in lines:
        rate = 1.0 if ln.currency == "EGP" else customs_rates.get(ln.currency)
        ln.customs_rate = rate
        ln.customs_value_egp = (
            (_dec(ln.net_fob_foreign) * _dec(rate)).quantize(_SIX_DP, rounding=ROUND_HALF_UP)
            if rate
            else None
        )


def mark_to_market(
    lines: Sequence[FobInvoiceValuation], current_rates: Dict[str, Optional[float]], as_of: date
) -> List[MarkToMarketExposure]:
    """Unrealized revaluation of the open (not anchored) payable per currency: open x (current - booked)."""
    open_by_ccy: Dict[str, Tuple[float, float]] = {}
    for ln in lines:
        if not ln.currency or ln.currency == "EGP" or ln.fallback_rate is None:
            continue
        open_fc = round(float(ln.payable_foreign) - float(ln.anchored_foreign), 2)
        if open_fc <= 0:
            continue
        fc, egp = open_by_ccy.get(ln.currency, (0.0, 0.0))
        open_by_ccy[ln.currency] = (fc + open_fc, egp + open_fc * ln.fallback_rate)
    exposures: List[MarkToMarketExposure] = []
    for ccy, (fc, booked_egp) in sorted(open_by_ccy.items()):
        current = current_rates.get(ccy)
        if not current:
            continue
        booked_rate = booked_egp / fc
        exposures.append(MarkToMarketExposure(
            currency=ccy,
            open_foreign=round(fc, 2),
            booked_rate=round(booked_rate, 6),
            current_rate=float(current),
            as_of=as_of,
            unrealized_fx_egp=round(fc * float(current) - booked_egp, 2),
        ))
    return exposures


def ensure_no_fob_double_count(ledger_rows: Sequence[Any], valuation: FobValuation) -> None:
    """Zero double-counting guard: the ledger holds the goods value once per invoice and its goods / markup totals
    equal the single valuation. ``ledger_rows`` are aggregated invoice rows (category, invoice_no, amount_egp)."""
    goods = [r for r in ledger_rows if getattr(r, "category", None) == GOODS_CATEGORY]
    markup = [r for r in ledger_rows if getattr(r, "category", None) == FINANCING_MARKUP_CATEGORY]
    goods_keys = [(r.invoice_no, r.currency) for r in goods]
    if any(getattr(r, "amount_egp", None) is None for r in goods + markup):
        if len(goods_keys) != len(set(goods_keys)):
            raise coded_error(
                status.HTTP_409_CONFLICT,
                FOB_DOUBLE_COUNT_DETECTED,
                "تم رصد تكرار في احتساب قيمة البضاعة (FOB) في تسوية الملف: قيمة الفوب يجب أن تُحتسب مرة واحدة فقط.",
                import_file_id=valuation.import_file_id,
                ledger_goods_egp=0.0,
                valuation_fob_egp=valuation.fob_total_egp,
                ledger_markup_egp=0.0,
                valuation_markup_egp=valuation.financing_markup_egp,
            )
        return
    goods_total = round(sum(float(r.amount_egp or 0.0) for r in goods), 2)
    markup_total = round(sum(float(r.amount_egp or 0.0) for r in markup), 2)
    if (
        len(goods_keys) != len(set(goods_keys))
        or abs(goods_total - valuation.fob_total_egp) > MONEY_TOLERANCE_EGP
        or abs(markup_total - valuation.financing_markup_egp) > MONEY_TOLERANCE_EGP
    ):
        raise coded_error(
            status.HTTP_409_CONFLICT,
            FOB_DOUBLE_COUNT_DETECTED,
            "تم رصد تكرار في احتساب قيمة البضاعة (FOB) في تسوية الملف: قيمة الفوب يجب أن تُحتسب مرة واحدة فقط.",
            import_file_id=valuation.import_file_id,
            ledger_goods_egp=goods_total,
            valuation_fob_egp=valuation.fob_total_egp,
            ledger_markup_egp=markup_total,
            valuation_markup_egp=valuation.financing_markup_egp,
        )


# ── Database resolution ─────────────────────────────────────────────────────────

def _float(value: Any) -> float:
    if value is None or (isinstance(value, str) and value.strip() == ""):
        return 0.0
    if isinstance(value, bool):
        raise ValueError(f"Invalid boolean value for FOB valuation: {value!r}")
    try:
        import math
        parsed = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid numeric value for FOB valuation: {value!r}") from exc
    if not math.isfinite(parsed):
        raise ValueError(f"Non-finite numeric value for FOB valuation: {value!r}")
    return parsed


def _fx_error_message(exc: HTTPException) -> Optional[SettlementMessage]:
    if not isinstance(exc.detail, dict):
        return None
    code = exc.detail.get("code")
    if code not in (SETTLEMENT_FX_RATE_MISSING, SETTLEMENT_CURRENCY_MISSING):
        return None
    params = {k: v for k, v in exc.detail.items() if k not in ("code", "message", "message_en")}
    return SettlementMessage(code=code, params=params, severity="warning")


def _resolve_invoice_date(inv: Dict[str, Any], invoice_no: Optional[str] = None) -> Optional[date]:
    """Reads ``invoice_date``, falls back to legacy ``date``, and raises 409 when both exist and conflict."""
    inv_date = _as_date(inv.get("invoice_date"))
    legacy_date = _as_date(inv.get("date"))
    if inv_date is not None and legacy_date is not None and inv_date != legacy_date:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "FOB_INVOICE_DATE_CONFLICT",
                "message": (
                    f"تعارض في تاريخ الفاتورة {invoice_no or '-'}: "
                    f"invoice_date={inv_date.isoformat()} != date={legacy_date.isoformat()}."
                ),
                "invoice_no": invoice_no,
                "invoice_date": inv_date.isoformat(),
                "date": legacy_date.isoformat(),
            },
        )
    return inv_date if inv_date is not None else legacy_date


def invoice_fallback_rate(
    inv: Dict[str, Any],
    currency: str,
    fx: SettlementFx,
    item_ref: Optional[str] = None,
) -> Tuple[float, str]:
    """Stored invoice rate (1.0 on a foreign currency means "not set"), else the commercial rate on the invoice
    date (409 SETTLEMENT_FX_RATE_MISSING when none)."""
    if currency == "EGP":
        return 1.0, FX_SOURCE_LOCAL_CURRENCY
    stored = _float(inv.get("exchange_rate"))
    if stored > 0 and stored != 1.0:
        return stored, FX_SOURCE_INVOICE_RATE
    return fx.rate(currency, _resolve_invoice_date(inv, item_ref), item_ref=item_ref), FX_SOURCE_COMMERCIAL_RATE


def fob_invoice_inputs(
    imp: ImportFile,
    fx: SettlementFx,
    *,
    preview: bool = False,
    messages: Optional[List[SettlementMessage]] = None,
    invoices: Optional[List[Dict[str, Any]]] = None,
) -> Tuple[List[FobInvoiceInput], str]:
    """Commercial invoices of the file (``invoices_data``), else the estimated cost as one provisional line."""
    inputs: List[FobInvoiceInput] = []
    if invoices is None:
        invoices = imp.invoices_data if isinstance(imp.invoices_data, list) else []
    default_ccy: Optional[str] = None
    for idx, inv in enumerate(invoices):
        if not isinstance(inv, dict):
            continue
        inv_no = str(inv.get("invoice_no") or inv.get("invoice_number") or f"COMM-{imp.import_file_code}-{idx+1}")
        amounts = invoice_value(inv)
        gross = amounts.gross
        raw_ccy = inv.get("currency")
        ccy: Optional[str]
        if gross > 0:
            if not raw_ccy or not str(raw_ccy).strip():
                err = currency_missing_error("Commercial Invoice", inv_no)
                if not preview:
                    raise err
                m = _fx_error_message(err)
                if m is not None and messages is not None:
                    messages.append(m)
                inputs.append(FobInvoiceInput(
                    invoice_no=inv_no,
                    currency=None,
                    gross_amount=gross,
                    fallback_rate=None,
                    fallback_source=FX_SOURCE_COMMERCIAL_RATE,
                    invoice_date=_resolve_invoice_date(inv, inv_no),
                    discount_amount=amounts.discount,
                    financing_markup_amount=amounts.financing,
                    advance_deducted_amount=amounts.advance,
                ))
                continue
            ccy = str(raw_ccy).strip().upper()
            default_ccy = default_ccy or ccy
        else:
            ccy = str(raw_ccy).strip().upper() if raw_ccy else (default_ccy or "EGP")
        if ccy == "EGP":
            rate: Optional[float] = _float(inv.get("exchange_rate")) or 1.0
            source = FX_SOURCE_LOCAL_CURRENCY
        else:
            try:
                rate, source = invoice_fallback_rate(inv, ccy, fx, item_ref=inv_no)
            except HTTPException as exc:
                m = _fx_error_message(exc) if preview else None
                if m is None:
                    raise
                if messages is not None:
                    messages.append(m)
                rate, source = None, FX_SOURCE_COMMERCIAL_RATE
        inputs.append(FobInvoiceInput(
            invoice_no=inv_no,
            currency=ccy,
            gross_amount=gross,
            fallback_rate=rate,
            fallback_source=source,
            invoice_date=_resolve_invoice_date(inv, inv_no),
            discount_amount=amounts.discount,
            financing_markup_amount=amounts.financing,
            advance_deducted_amount=amounts.advance,
        ))
    if inputs:
        return inputs, BASIS_INVOICE

    if (imp.estimated_cost or 0) > 0:
        est_inv_no = f"COMM-{imp.import_file_code}"
        if not imp.estimated_cost_currency or not str(imp.estimated_cost_currency).strip():
            err = currency_missing_error("Import File Estimated Cost", imp.import_file_code)
            if not preview:
                raise err
            m = _fx_error_message(err)
            if m is not None and messages is not None:
                messages.append(m)
            inputs.append(FobInvoiceInput(
                invoice_no=est_inv_no,
                currency=None,
                gross_amount=float(imp.estimated_cost),
                fallback_rate=None,
                fallback_source=FX_SOURCE_COMMERCIAL_RATE,
                invoice_date=_as_date(imp.file_opening_date),
            ))
            return inputs, BASIS_ESTIMATE
        ccy = str(imp.estimated_cost_currency).strip().upper()
        opening = _as_date(imp.file_opening_date)
        if ccy == "EGP":
            rate = 1.0
        else:
            try:
                rate = fx.rate(ccy, opening, item_ref=est_inv_no)
            except HTTPException as exc:
                m = _fx_error_message(exc) if preview else None
                if m is None:
                    raise
                if messages is not None:
                    messages.append(m)
                rate = None
        inputs.append(FobInvoiceInput(
            invoice_no=est_inv_no,
            currency=ccy,
            gross_amount=float(imp.estimated_cost),
            fallback_rate=rate,
            fallback_source=FX_SOURCE_LOCAL_CURRENCY if ccy == "EGP" else FX_SOURCE_COMMERCIAL_RATE,
            invoice_date=opening,
        ))
        return inputs, BASIS_ESTIMATE
    return inputs, BASIS_NONE


def collect_fx_anchor_events(db: Session, imp: ImportFile) -> List[FxAnchorEvent]:
    """Anchor events of the file. Per currency: the FX bookings of the file's active finance instrument when any
    (their booking rate pairs with the Realized FX Variance rows), else the paid payment requests (bank debit)."""
    from modules.financial_approval.model import PaymentRequestSession
    from modules.trade_finance.model import ImportFinanceInstrument

    term = (imp.payment_term or "").upper() or None
    instrument_events: List[FxAnchorEvent] = []
    instruments = (
        db.query(ImportFinanceInstrument)
        .filter(
            ImportFinanceInstrument.import_file_id == imp.import_file_id,
            ImportFinanceInstrument.is_active == True,  # noqa: E712
            ImportFinanceInstrument.status != "CANCELLED",
        )
        .order_by(ImportFinanceInstrument.id.asc())
        .all()
    )
    for inst in instruments:
        source = PATHWAY_ANCHOR_SOURCE.get((inst.instrument_type or "").upper(), FX_SOURCE_LC_MARGIN_COVER)
        for rec in inst.fx_records:
            foreign = _float(rec.original_amount)
            booked = _float(rec.booking_total_egp) or round(foreign * _float(rec.booking_rate), 2)
            if not rec.is_active or foreign <= 0 or booked <= 0:
                continue
            instrument_events.append(FxAnchorEvent(
                currency=(rec.foreign_currency or "").upper(), foreign_amount=foreign, egp_amount=booked,
                event_date=rec.booking_date, source=source, reference=inst.instrument_number,
            ))

    covered = {ev.currency for ev in instrument_events}
    request_source = PATHWAY_ANCHOR_SOURCE.get(term or "", FX_SOURCE_SWIFT_REMITTANCE)
    request_events: List[FxAnchorEvent] = []
    paid_requests = (
        db.query(PaymentRequestSession)
        .filter(
            PaymentRequestSession.import_file_id == imp.import_file_id,
            PaymentRequestSession.is_active == True,  # noqa: E712
            PaymentRequestSession.paid_amount_egp.isnot(None),
        )
        .order_by(PaymentRequestSession.payment_id.asc())
        .all()
    )
    from modules.financial_approval.validators import payment_principal_egp, payment_principal_foreign_amount

    for req in paid_requests:
        if (req.status or "").lower() != "paid":
            continue
        ccy = (req.swift_transferred_currency or req.currency_code or "").strip().upper()
        foreign = _float(payment_principal_foreign_amount(req))
        egp_amt = payment_principal_egp(req)
        if not ccy or ccy in covered or foreign <= 0 or egp_amt is None or egp_amt <= 0:
            continue
        request_events.append(FxAnchorEvent(
            currency=ccy, foreign_amount=foreign, egp_amount=_float(egp_amt),
            event_date=req.swift_receipt_date, source=request_source,
            reference=req.swift_reference_no or req.payment_code,
        ))
    return instrument_events + request_events


def declaration_date_of(db: Session, imp: ImportFile) -> Optional[date]:
    """Form 46 date of the file (ImportFile sync, else the active clearance record)."""
    if imp.form46_date:
        return _as_date(imp.form46_date)
    from modules.customs_clearance.model import CustomsClearanceRecord

    rec = (
        db.query(CustomsClearanceRecord)
        .filter(
            CustomsClearanceRecord.import_file_id == imp.import_file_id,
            CustomsClearanceRecord.is_active == True,  # noqa: E712
            CustomsClearanceRecord.declaration_46_date.isnot(None),
        )
        .order_by(CustomsClearanceRecord.customs_clearance_id.desc())
        .first()
    )
    return _as_date(rec.declaration_46_date) if rec else None


def resolve_fob_valuation(
    db: Session,
    import_file_id: int,
    fx: Optional[SettlementFx] = None,
    as_of: Optional[date] = None,
    *,
    preview: bool = False,
) -> FobValuation:
    """The single net FOB valuation of an import file (goods value, FX anchor, customs base, Open Account MTM)."""
    imp = require_active(db, ImportFile, import_file_id, IMPORT_FILE_LABEL_AR, status_code=404)
    fx = fx or SettlementFx(db, "commercial")
    preview_msgs: List[SettlementMessage] = []
    inputs, basis = fob_invoice_inputs(
        imp, fx, preview=preview, messages=preview_msgs, invoices=commercial_invoices(db, imp),
    )
    events = collect_fx_anchor_events(db, imp) if inputs else []
    lines, duplicates = value_fob_invoices(inputs, events)
    valuation = FobValuation(
        import_file_id=imp.import_file_id,
        basis=basis,
        payment_term=imp.payment_term,
        lines=lines,
        duplicates_ignored=duplicates,
        messages=preview_msgs,
    )
    for inv_no in duplicates:
        valuation.messages.append(_message(FOB_DUPLICATE_INVOICE_IGNORED, invoice_no=inv_no))

    # Customs base: customs rate in force on the declaration date (never today's rate for a past declaration).
    decl_date = declaration_date_of(db, imp)
    valuation.declaration_date = decl_date
    foreign_ccys = sorted({ln.currency for ln in lines if ln.currency and ln.currency != "EGP" and ln.net_fob_foreign > 0})
    if decl_date is None:
        if foreign_ccys:
            valuation.messages.append(_message(FOB_CUSTOMS_DATE_PENDING, severity="info"))
        apply_customs_rates(lines, {})
    else:
        customs_fx = SettlementFx(db, "customs", bypass_cache=getattr(fx, "bypass_cache", False))
        rates: Dict[str, Optional[float]] = {}
        for ccy in foreign_ccys:
            rates[ccy] = customs_fx.rate_or_none(ccy, decl_date)
            if rates[ccy] is None:
                valuation.messages.append(_message(FOB_CUSTOMS_RATE_MISSING, currency=ccy,
                                                   on_date=decl_date.isoformat()))
        apply_customs_rates(lines, rates)
        if hasattr(fx, "merge"):
            fx.merge(customs_fx)

    # Open Account: unrealized revaluation of the open payable until the maturity settlement.
    if (imp.payment_term or "").upper() == "OPEN_ACCOUNT":
        day = as_of or cairo_today()
        current: Dict[str, Optional[float]] = {}
        for ccy in sorted({ln.currency for ln in lines if ln.currency and ln.currency != "EGP"}):
            current[ccy] = fx.rate_or_none(ccy, day)
            if current[ccy] is None:
                valuation.messages.append(_message(FOB_MTM_RATE_MISSING, currency=ccy, on_date=day.isoformat()))
        valuation.mark_to_market = mark_to_market(lines, current, day)
    return valuation


def snapshot_fob_valuation(imp: ImportFile, valuation: FobValuation, actor: str) -> None:
    """Persists the valuation on the import file (one snapshot per file, overwritten by each valuation event)."""
    imp.fob_currency = valuation.fob_currency
    imp.fob_foreign_amount = valuation.fob_foreign_amount
    imp.fob_exchange_rate = valuation.fob_exchange_rate
    imp.fob_total_egp = valuation.fob_total_egp
    imp.financing_markup_amount = valuation.financing_markup_foreign
    imp.financing_markup_egp = valuation.financing_markup_egp
    imp.fob_rate_source = valuation.rate_source
    imp.fob_rate_date = valuation.rate_date
    imp.fob_customs_exchange_rate = valuation.customs_exchange_rate
    imp.fob_customs_value_egp = valuation.customs_value_egp
    imp.fob_unrealized_fx_egp = valuation.unrealized_fx_egp
    imp.fob_valued_at = datetime.now(timezone.utc)
    imp.fob_valued_by = actor
    imp.updated_by = actor


def fob_valuation_response(valuation: FobValuation, snapshot_at: Optional[datetime] = None) -> FobValuationResponse:
    return FobValuationResponse(
        import_file_id=valuation.import_file_id,
        basis=valuation.basis,
        payment_term=valuation.payment_term,
        fob_currency=valuation.fob_currency,
        fob_foreign_amount=valuation.fob_foreign_amount,
        fob_exchange_rate=valuation.fob_exchange_rate,
        fob_total_egp=valuation.fob_total_egp,
        financing_markup_amount=valuation.financing_markup_foreign,
        financing_markup_egp=valuation.financing_markup_egp,
        discount_amount=valuation.discount_foreign,
        payable_total_egp=valuation.payable_total_egp,
        rate_source=valuation.rate_source,
        rate_date=valuation.rate_date,
        declaration_date=valuation.declaration_date,
        customs_exchange_rate=valuation.customs_exchange_rate,
        customs_value_egp=valuation.customs_value_egp,
        unrealized_fx_egp=valuation.unrealized_fx_egp,
        duplicates_ignored=list(valuation.duplicates_ignored),
        lines=[FobInvoiceValuationSchema(**asdict(ln)) for ln in valuation.lines],
        mark_to_market=[MarkToMarketExposureSchema(**asdict(m)) for m in valuation.mark_to_market],
        messages=list(valuation.messages),
        snapshot_at=snapshot_at,
    )


def get_fob_valuation_service(db: Session, import_file_id: int) -> FobValuationResponse:
    """Read-only valuation (nothing persisted)."""
    imp = require_active(db, ImportFile, import_file_id, IMPORT_FILE_LABEL_AR, status_code=404)
    return fob_valuation_response(resolve_fob_valuation(db, import_file_id), imp.fob_valued_at)


def revalue_fob_valuation_service(db: Session, import_file_id: int, actor: str) -> FobValuationResponse:
    """Values the file now and persists the snapshot (FX anchor refresh, Open Account mark-to-market)."""
    imp = require_active(db, ImportFile, import_file_id, IMPORT_FILE_LABEL_AR, status_code=404)
    ensure_file_open(imp)
    valuation = resolve_fob_valuation(db, import_file_id)
    snapshot_fob_valuation(imp, valuation, actor)
    from modules.common.record_version import bump_version_only
    bump_version_only(imp, table_name="import_files")
    db.commit()
    db.refresh(imp)
    return fob_valuation_response(valuation, imp.fob_valued_at)


__all__ = [
    "fob_valuation_response",
    "get_fob_valuation_service",
    "revalue_fob_valuation_service",
    "GOODS_CATEGORY",
    "GOODS_SOURCE_MODULE",
    "FINANCING_MARKUP_CATEGORY",
    "FX_SOURCES",
    "FxAnchorEvent",
    "FobInvoiceInput",
    "FobInvoiceValuation",
    "FobValuation",
    "MarkToMarketExposure",
    "resolve_commercial_gross_before_advance",
    "net_fob_foreign",
    "dedupe_invoice_inputs",
    "build_anchor_pools",
    "value_invoice",
    "value_fob_invoices",
    "apply_customs_rates",
    "mark_to_market",
    "ensure_no_fob_double_count",
    "fob_invoice_inputs",
    "collect_fx_anchor_events",
    "declaration_date_of",
    "resolve_fob_valuation",
    "snapshot_fob_valuation",
]
