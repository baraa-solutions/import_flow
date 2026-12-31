"""
Foreign Vendor Multi-Currency Sub-Ledger, Credit Limit Governance & 30/60/90 Aging (Trello GzFff0Pc).

The supplier account is kept per currency (never netted across currencies) and is generated from the existing
sources of truth, so nothing is entered twice:

* CREDIT ``INVOICE_BILLED``  one entry per commercial invoice of the supplier's import files, taken from the single
  net FOB valuation engine (``financial_settlement.fob_valuation_service.resolve_fob_valuation``): amount = the
  invoice *payable* (net FOB + supplier financing markup), EGP = the engine's anchored ``payable_egp``. A file that
  only has an estimated cost (basis ESTIMATE) bills nothing: an estimate is not a liability. Duplicated invoices
  are already removed by the engine, so the sub-ledger can never count an invoice twice.
* DEBIT  ``ADVANCE_PAID``    a paid payment request on the ADVANCE_PAYMENT pathway (or typed "Advance Payment").
* DEBIT  ``PAYMENT_SETTLED`` any other paid payment request, and an LC / CAD instrument settled by the bank
  (status SETTLED) for the part of the file payable not already covered by paid requests (no double debit).
* CREDIT ``PAYMENT_SETTLED`` (``source_key = REF:{refund_id}``) an actually received, finance-approved cash/bank
  ``SupplierRefund`` (status ``RECEIVED`` or ``CLOSED`` with ``settlement_type = 'REFUND'`` and
  ``finance_approved_at IS NOT NULL``, or legacy pre-D02 ``CLOSED`` with ``settlement_type = NULL``, and finite
  ``received_amount > 0``). Reduces an overpaid/negative balance back toward 0 without inflating ``billed_fx`` or
  ``open_payable_fx``. Non-cash D02 settlements (``CREDIT_NOTE``, ``CARRY_FORWARD``), unclassified ``RECEIVED`` rows
  (``settlement_type = NULL``), and unapproved D02 ``REFUND`` rows (``finance_approved_at = NULL``) are excluded to
  avoid double-counting or premature posting.
* MEMO   ``LC_COMMITTED`` / ``CAD_ACCEPTED`` the bank commitment of an issued LC / accepted CAD. Memo entries are
  shown on the statement but never change the balance (the liability is the invoice; the commitment is how it
  will be paid).

Balance (per currency) = invoices billed - payments. A negative balance is an unapplied advance (the supplier
owes goods). Payments are allocated to invoices of the same currency: first to the invoices of their own import
file, then FIFO by due date. Allocation gives each invoice its open amount, used by the aging.

Due date of an invoice, by the file's exclusive payment pathway (``import_files.payment_term``):

* ADVANCE_PAYMENT  invoice date (the goods are paid before shipment; anything still open is overdue).
* LC               LC shipment deadline + presentation period when known, else LC expiry, else invoice date.
* CAD              CAD instrument expiry (maturity of the accepted draft), else invoice date (D/P at sight).
* OPEN_ACCOUNT     invoice date + credit days read from the supplier payment terms ("Net 60", "90 days").
* not set          invoice date.

Aging buckets on days past due at ``as_of``: CURRENT (<= 0), 1_30, 31_60, 61_90, OVER_90 (> 90).

Credit limit governance: ``suppliers.credit_limit`` <= 0 means no limit. Utilization = the positive per-currency
balances + the open purchase orders (not CLOSED / CANCELLED) net of what is already invoiced on their linked import
file, converted to the limit currency at today's commercial rates (an advance in one currency does not free credit
in another). A new commitment (purchase order) whose projected utilization exceeds the limit is refused with 409
``SUPPLIER_CREDIT_LIMIT_EXCEEDED`` under policy BLOCK, unless an ADMIN gives an override reason (recorded in
``supplier_credit_overrides``); under policy WARN it goes through with the warning. The limit, its currency and
policy change only through ``PUT /suppliers/{id}/credit-limit`` (the generic supplier create / update ignore them).
PO clone (``/purchase-orders/{id}/clone``) is governed too but carries no override reason: beyond a BLOCK limit an
ADMIN creates the PO through the normal create with ``credit_limit_override_reason``.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from modules.common.sequence_generator import generate_reference_code

from .model import Supplier, SupplierCreditOverride, SupplierLedgerEntry
from .validators import (
    SUPPLIER_CREDIT_LIMIT_EXCEEDED,
    SUPPLIER_CREDIT_OVERRIDE_FORBIDDEN,
    supplier_coded_error,
    validate_credit_limit_settings,
)

# Entry types / directions / statuses.
ADVANCE_PAID = "ADVANCE_PAID"
LC_COMMITTED = "LC_COMMITTED"
CAD_ACCEPTED = "CAD_ACCEPTED"
INVOICE_BILLED = "INVOICE_BILLED"
PAYMENT_SETTLED = "PAYMENT_SETTLED"
CREDIT = "CREDIT"
DEBIT = "DEBIT"
MEMO = "MEMO"
STATUS_OPEN = "OPEN"
STATUS_PARTIAL = "PARTIAL"
STATUS_SETTLED = "SETTLED"
STATUS_UNAPPLIED = "UNAPPLIED"

# Aging buckets.
BUCKET_CURRENT = "CURRENT"
BUCKET_1_30 = "1_30"
BUCKET_31_60 = "31_60"
BUCKET_61_90 = "61_90"
BUCKET_OVER_90 = "OVER_90"
AGING_BUCKETS: Tuple[str, ...] = (BUCKET_CURRENT, BUCKET_1_30, BUCKET_31_60, BUCKET_61_90, BUCKET_OVER_90)

# Credit decisions.
DECISION_NO_LIMIT = "NO_LIMIT"
DECISION_WITHIN_LIMIT = "WITHIN_LIMIT"
DECISION_WARN = "WARN"
DECISION_BLOCK = "BLOCK"
DECISION_OVERRIDDEN = "OVERRIDDEN"
POLICY_WARN = "WARN"
POLICY_BLOCK = "BLOCK"

MONEY_EPS = 0.005
LEDGER_CODE_PREFIX = "SLE"
WARNING_FILE_NOT_VALUED = "SUPPLIER_LEDGER_FILE_NOT_VALUED"
WARNING_INSTRUMENT_FX_MISSING = "SUPPLIER_LEDGER_INSTRUMENT_FX_MISSING"
WARNING_REFUND_FX_MISSING = "SUPPLIER_LEDGER_REFUND_FX_MISSING"
_REFUND_INCLUDED_STATUSES = ("RECEIVED", "CLOSED")
_REFUND_CASH_SETTLEMENT_TYPES = ("", "REFUND")

_DIRECTION_ORDER = {CREDIT: 0, DEBIT: 1, MEMO: 2}
# Explicit "N days" first (so "Plan 30 / 60 days" -> 60 and "T/T in 2 installments, 90 days" -> 90), then
# "Net N" / "OA N" / "Open Account N" as whole words.
_CREDIT_DAYS_RES = (
    re.compile(r"\b(\d{1,3})\s*(?:days?\b|d\b|يوم|يوما|يومًا|أيام|ايام)", re.IGNORECASE),
    re.compile(r"\b(?:net|o/?a|open\s*account)\s*[-:]?\s*(\d{1,3})\b", re.IGNORECASE),
)


# ── Value objects ───────────────────────────────────────────────────────────────

@dataclass
class LedgerDraft:
    """One supplier account movement derived from a source row (persisted as ``SupplierLedgerEntry``)."""

    source_key: str
    entry_type: str
    direction: str
    currency: str
    amount_fx: float
    amount_egp: float
    entry_date: date
    due_date: Optional[date] = None
    import_file_id: Optional[int] = None
    payment_id: Optional[int] = None
    finance_instrument_id: Optional[int] = None
    payment_pathway: Optional[str] = None
    reference: Optional[str] = None
    description: Optional[str] = None
    open_amount_fx: float = 0.0
    status: str = STATUS_OPEN
    entry_code: Optional[str] = None  # set once persisted
    rate_used: Optional[float] = None  # explicit EGP rate (e.g. an EGP payment converted to the invoice currency)
    refund_payment_id: Optional[int] = None  # non-persisted link from REF:{id} to the refunded payment_id

    @property
    def exchange_rate(self) -> Optional[float]:
        if self.rate_used:
            return round(self.rate_used, 6)
        if self.amount_fx <= 0:
            return None
        return round(self.amount_egp / self.amount_fx, 6)


@dataclass
class StatementLine:
    entry: LedgerDraft
    balance_fx: float
    balance_egp: float


@dataclass
class CurrencyBalance:
    currency: str
    billed_fx: float = 0.0
    paid_fx: float = 0.0
    balance_fx: float = 0.0
    open_payable_fx: float = 0.0
    unapplied_fx: float = 0.0
    open_commitments_fx: float = 0.0
    book_balance_egp: float = 0.0
    current_rate: Optional[float] = None
    current_balance_egp: Optional[float] = None


@dataclass
class AgingItem:
    entry: LedgerDraft
    days_past_due: int
    bucket: str


@dataclass
class CurrencyAging:
    currency: str
    buckets: Dict[str, float] = field(default_factory=lambda: {b: 0.0 for b in AGING_BUCKETS})
    total_open_fx: float = 0.0
    unapplied_fx: float = 0.0
    current_rate: Optional[float] = None
    total_open_egp: Optional[float] = None
    items: List[AgingItem] = field(default_factory=list)


@dataclass
class CreditCheck:
    has_limit: bool
    currency: str
    policy: str
    limit_amount: float
    utilization_amount: float
    requested_amount: float
    projected_amount: float
    available_amount: Optional[float]
    utilization_pct: Optional[float]
    exceeded: bool
    allowed: bool
    decision: str
    open_po_amount: float = 0.0  # part of utilization from open, not yet invoiced purchase orders


# ── Pure core ───────────────────────────────────────────────────────────────────

def _r(value: float) -> float:
    return round(float(value or 0.0), 2)


def parse_credit_days(payment_terms: Optional[str]) -> int:
    """Credit days of an Open Account term ("Net 60", "OA 90", "60 days", "60 يوم"); 0 when none is stated."""
    text = (payment_terms or "").strip()
    for pattern in _CREDIT_DAYS_RES:
        match = pattern.search(text)
        if match:
            return int(match.group(1))
    return 0


def invoice_due_date(
    pathway: Optional[str],
    invoice_date: date,
    credit_days: int = 0,
    lc_shipment_deadline: Optional[date] = None,
    lc_presentation_days: Optional[int] = None,
    instrument_expiry: Optional[date] = None,
) -> date:
    """Due date of an invoice by payment pathway (see the module docstring)."""
    term = (pathway or "").upper()
    if term == "LC":
        if lc_shipment_deadline is not None:
            return lc_shipment_deadline + timedelta(days=int(lc_presentation_days or 0))
        return instrument_expiry or invoice_date
    if term == "CAD":
        return instrument_expiry or invoice_date
    if term == "OPEN_ACCOUNT":
        return invoice_date + timedelta(days=max(0, int(credit_days or 0)))
    return invoice_date


def aging_bucket(days_past_due: int) -> str:
    """CURRENT (<= 0), 1_30, 31_60, 61_90, OVER_90 (> 90)."""
    if days_past_due <= 0:
        return BUCKET_CURRENT
    if days_past_due <= 30:
        return BUCKET_1_30
    if days_past_due <= 60:
        return BUCKET_31_60
    if days_past_due <= 90:
        return BUCKET_61_90
    return BUCKET_OVER_90


def _invoice_sort_key(d: LedgerDraft) -> tuple:
    # Prioritize billed invoices before non-invoice credit refunds so refunds absorb overpayment remainders.
    return (0 if d.entry_type == INVOICE_BILLED else 1, d.due_date or d.entry_date, d.entry_date, d.source_key)


def allocate_payments(drafts: Sequence[LedgerDraft]) -> None:
    """Sets ``open_amount_fx`` / ``status`` of every draft. Per currency, each payment (by date) settles the
    invoices of its own import file first, then the oldest-due invoices; what is left stays UNAPPLIED."""
    invoices_by_ccy: Dict[str, List[LedgerDraft]] = {}
    payments_by_ccy: Dict[str, List[LedgerDraft]] = {}
    for d in drafts:
        if d.direction == CREDIT:
            d.open_amount_fx = _r(d.amount_fx)
            invoices_by_ccy.setdefault(d.currency, []).append(d)
        elif d.direction == DEBIT:
            payments_by_ccy.setdefault(d.currency, []).append(d)
        else:  # MEMO: open while the commitment is open; caller sets SETTLED when the instrument is settled
            d.open_amount_fx = 0.0 if d.status == STATUS_SETTLED else _r(d.amount_fx)

    for ccy, payments in payments_by_ccy.items():
        credits = sorted(invoices_by_ccy.get(ccy, []), key=_invoice_sort_key)
        billed_invoices = [c for c in credits if c.entry_type == INVOICE_BILLED]
        refunds = [c for c in credits if c.entry_type != INVOICE_BILLED]
        for pay in sorted(payments, key=lambda p: (p.entry_date, p.source_key)):
            remaining = _r(pay.amount_fx)
            if pay.import_file_id is not None:
                own_invs = [i for i in billed_invoices if i.import_file_id == pay.import_file_id]
                # Overpayments settle cash refunds (linked by payment_id, same file, then cross-file) before
                # touching unrelated INVOICE_BILLED entries on other files so balance_fx == open_payable_fx.
                linked_refs = [
                    r for r in refunds
                    if r.refund_payment_id is not None and pay.payment_id is not None and r.refund_payment_id == pay.payment_id
                ]
                own_refs = [r for r in refunds if r not in linked_refs and r.import_file_id == pay.import_file_id]
                other_refs = [r for r in refunds if r not in linked_refs and r not in own_refs]
                other_invs = [i for i in billed_invoices if i.import_file_id != pay.import_file_id]
                order = own_invs + linked_refs + own_refs + other_refs + other_invs
            else:
                # Unlinked payment settles billed invoices before unlinked cash refunds (FIFO).
                order = billed_invoices + refunds
            for inv in order:
                if remaining <= MONEY_EPS:
                    break
                take = min(remaining, inv.open_amount_fx)
                if take <= MONEY_EPS:
                    continue
                inv.open_amount_fx = _r(inv.open_amount_fx - take)
                remaining = _r(remaining - take)
            pay.open_amount_fx = remaining if remaining > MONEY_EPS else 0.0
            pay.status = STATUS_UNAPPLIED if pay.open_amount_fx > 0 else STATUS_SETTLED

    for invoices in invoices_by_ccy.values():
        for inv in invoices:
            if inv.open_amount_fx <= MONEY_EPS:
                inv.open_amount_fx, inv.status = 0.0, STATUS_SETTLED
            elif inv.open_amount_fx < _r(inv.amount_fx) - MONEY_EPS:
                inv.status = STATUS_PARTIAL
            else:
                inv.status = STATUS_OPEN


def _signed(d: LedgerDraft) -> Tuple[float, float]:
    if d.direction == CREDIT:
        return d.amount_fx, d.amount_egp
    if d.direction == DEBIT:
        return -d.amount_fx, -d.amount_egp
    return 0.0, 0.0


def statement_sort_key(d: LedgerDraft) -> tuple:
    return (d.entry_date, _DIRECTION_ORDER.get(d.direction, 9), d.source_key)


def build_statement(drafts: Sequence[LedgerDraft]) -> Dict[str, List[StatementLine]]:
    """Statement of account per currency, chronological, with the running balance (memo lines carry it over)."""
    lines: Dict[str, List[StatementLine]] = {}
    running: Dict[str, Tuple[float, float]] = {}
    for d in sorted(drafts, key=statement_sort_key):
        fx, egp = running.get(d.currency, (0.0, 0.0))
        dfx, degp = _signed(d)
        fx, egp = _r(fx + dfx), _r(egp + degp)
        running[d.currency] = (fx, egp)
        lines.setdefault(d.currency, []).append(StatementLine(entry=d, balance_fx=fx, balance_egp=egp))
    return lines


def summarize_balances(
    drafts: Sequence[LedgerDraft], current_rates: Optional[Dict[str, Optional[float]]] = None,
) -> Dict[str, CurrencyBalance]:
    """Per-currency totals of allocated drafts; ``current_rates`` (ccy -> EGP rate) gives the EGP equivalent."""
    out: Dict[str, CurrencyBalance] = {}
    for d in drafts:
        b = out.setdefault(d.currency, CurrencyBalance(currency=d.currency))
        if d.direction == CREDIT:
            if d.entry_type == INVOICE_BILLED:
                b.billed_fx = _r(b.billed_fx + d.amount_fx)
                b.open_payable_fx = _r(b.open_payable_fx + d.open_amount_fx)
            else:  # received cash refund reduces net paid without inflating billed invoices or open payable
                b.paid_fx = _r(b.paid_fx - d.amount_fx)
            b.book_balance_egp = _r(b.book_balance_egp + d.amount_egp)
        elif d.direction == DEBIT:
            b.paid_fx = _r(b.paid_fx + d.amount_fx)
            b.unapplied_fx = _r(b.unapplied_fx + d.open_amount_fx)
            b.book_balance_egp = _r(b.book_balance_egp - d.amount_egp)
        else:
            b.open_commitments_fx = _r(b.open_commitments_fx + d.open_amount_fx)
    for b in out.values():
        b.balance_fx = _r(b.billed_fx - b.paid_fx)
        rate = 1.0 if b.currency == "EGP" else (current_rates or {}).get(b.currency)
        b.current_rate = rate
        b.current_balance_egp = _r(b.balance_fx * rate) if rate else None
    return out


def build_aging(
    drafts: Sequence[LedgerDraft], as_of: date, current_rates: Optional[Dict[str, Optional[float]]] = None,
) -> Dict[str, CurrencyAging]:
    """Open invoice amounts per currency in the 30/60/90 buckets, by days past due at ``as_of``."""
    out: Dict[str, CurrencyAging] = {}
    for d in drafts:
        if d.direction == DEBIT and d.open_amount_fx > 0:
            a = out.setdefault(d.currency, CurrencyAging(currency=d.currency))
            a.unapplied_fx = _r(a.unapplied_fx + d.open_amount_fx)
        if d.direction != CREDIT or d.entry_type != INVOICE_BILLED or d.open_amount_fx <= 0:
            continue
        a = out.setdefault(d.currency, CurrencyAging(currency=d.currency))
        days = (as_of - (d.due_date or d.entry_date)).days
        bucket = aging_bucket(days)
        a.buckets[bucket] = _r(a.buckets[bucket] + d.open_amount_fx)
        a.total_open_fx = _r(a.total_open_fx + d.open_amount_fx)
        a.items.append(AgingItem(entry=d, days_past_due=days, bucket=bucket))
    for a in out.values():
        a.items.sort(key=lambda it: -it.days_past_due)
        rate = 1.0 if a.currency == "EGP" else (current_rates or {}).get(a.currency)
        a.current_rate = rate
        a.total_open_egp = _r(a.total_open_fx * rate) if rate else None
    return out


def convert_amount(amount: float, from_ccy: str, to_ccy: str, rate_to_egp: Callable[[str], float]) -> float:
    """Cross conversion through EGP (``rate_to_egp`` returns the EGP rate of a currency; EGP is 1)."""
    if from_ccy == to_ccy:
        return float(amount)
    src = 1.0 if from_ccy == "EGP" else rate_to_egp(from_ccy)
    dst = 1.0 if to_ccy == "EGP" else rate_to_egp(to_ccy)
    return float(amount) * src / dst


def credit_utilization(
    balances: Dict[str, float], limit_currency: str, rate_to_egp: Callable[[str], float],
) -> float:
    """Sum of the positive per-currency balances in the limit currency (advances never offset other currencies)."""
    total = 0.0
    for ccy, bal in balances.items():
        if bal > MONEY_EPS:
            total += convert_amount(bal, ccy, limit_currency, rate_to_egp)
    return _r(total)


def evaluate_credit_limit(
    limit_amount: float, limit_currency: str, policy: str, utilization: float, requested: float,
    open_po_amount: float = 0.0,
) -> CreditCheck:
    """Credit decision for a new commitment of ``requested`` (in the limit currency). ``utilization`` already
    includes ``open_po_amount`` (reported separately)."""
    limit = _r(limit_amount)
    utilization, requested = _r(utilization), _r(max(0.0, requested))
    open_po_amount = _r(open_po_amount)
    projected = _r(utilization + requested)
    policy = (policy or POLICY_BLOCK).upper()
    if limit <= 0:
        return CreditCheck(False, limit_currency, policy, 0.0, utilization, requested, projected, None, None,
                           False, True, DECISION_NO_LIMIT, open_po_amount)
    exceeded = projected > limit + MONEY_EPS
    decision = DECISION_WITHIN_LIMIT if not exceeded else (DECISION_WARN if policy == POLICY_WARN else DECISION_BLOCK)
    return CreditCheck(
        has_limit=True,
        currency=limit_currency,
        policy=policy,
        limit_amount=limit,
        utilization_amount=utilization,
        requested_amount=requested,
        projected_amount=projected,
        available_amount=_r(limit - utilization),
        utilization_pct=round(utilization / limit * 100.0, 2),
        exceeded=exceeded,
        allowed=decision != DECISION_BLOCK,
        decision=decision,
        open_po_amount=open_po_amount,
    )


def open_po_exposure(
    pos: Sequence[Tuple[Optional[int], str, float]],
    invoiced_by_file_ccy: Dict[Tuple[int, str], float],
    rate_to_egp: Optional[Callable[[str], float]] = None,
) -> Dict[str, float]:
    """Open purchase order commitments per currency, net of what is already invoiced on their linked import file
    (those invoices are in the ledger balance: counting the PO too would double count). ``pos`` holds
    (linked import_file_id or None, currency, PO amount). Invoices in the PO currency are netted first; an invoice
    in another currency is converted at ``rate_to_egp`` (today's rate) and each invoice amount nets one PO only."""
    grouped: Dict[Tuple[Optional[int], str], float] = {}
    for file_id, ccy, amount in pos:
        grouped[(file_id, ccy)] = grouped.get((file_id, ccy), 0.0) + max(0.0, float(amount or 0.0))
    remaining_inv: Dict[int, Dict[str, float]] = {}
    for (file_id, ccy), amount in invoiced_by_file_ccy.items():
        remaining_inv.setdefault(file_id, {})[ccy] = remaining_inv.get(file_id, {}).get(ccy, 0.0) + float(amount)
    open_by_group: Dict[Tuple[Optional[int], str], float] = {}
    for (file_id, ccy), total in sorted(grouped.items(), key=lambda kv: (kv[0][0] or 0, kv[0][1])):
        open_amount = total
        pool = remaining_inv.get(file_id, {}) if file_id is not None else {}
        take = min(open_amount, pool.get(ccy, 0.0))  # same currency: exact
        if take > 0:
            open_amount -= take
            pool[ccy] -= take
        open_by_group[(file_id, ccy)] = open_amount
    if rate_to_egp is not None:  # other invoice currencies, converted at today's rate
        for (file_id, ccy), open_amount in sorted(open_by_group.items(), key=lambda kv: (kv[0][0] or 0, kv[0][1])):
            pool = remaining_inv.get(file_id, {}) if file_id is not None else {}
            for inv_ccy in sorted(pool):
                if open_amount <= MONEY_EPS or inv_ccy == ccy or pool[inv_ccy] <= MONEY_EPS:
                    continue
                available = convert_amount(pool[inv_ccy], inv_ccy, ccy, rate_to_egp)
                take = min(open_amount, available)
                open_amount -= take
                pool[inv_ccy] = max(0.0, pool[inv_ccy] - convert_amount(take, ccy, inv_ccy, rate_to_egp))
            open_by_group[(file_id, ccy)] = open_amount
    out: Dict[str, float] = {}
    for (_file_id, ccy), open_amount in open_by_group.items():
        if open_amount > MONEY_EPS:
            out[ccy] = _r(out.get(ccy, 0.0) + open_amount)
    return out


def credit_exposure(
    balances: Dict[str, float], open_pos: Dict[str, float], limit_currency: str,
    rate_to_egp: Callable[[str], float],
) -> Tuple[float, float]:
    """(utilization, of which open POs) in the limit currency. Per currency the ledger balance and the open POs are
    netted first: an unapplied advance covers a prepaid PO of the same currency (ADVANCE_PAYMENT flow) but never
    frees credit in another currency (negative currencies count 0)."""
    used = po_used = 0.0
    for ccy in set(balances) | set(open_pos):
        po_amount = max(0.0, open_pos.get(ccy, 0.0))
        exposure = max(0.0, balances.get(ccy, 0.0) + po_amount)
        if exposure <= MONEY_EPS:
            continue
        used += convert_amount(exposure, ccy, limit_currency, rate_to_egp)
        po_used += convert_amount(min(po_amount, exposure), ccy, limit_currency, rate_to_egp)
    return _r(used), _r(po_used)


# ── Sources (database) ──────────────────────────────────────────────────────────

def _as_date(value) -> Optional[date]:
    from modules.financial_settlement.landed_cost_engine_service import _as_date as settlement_as_date

    return settlement_as_date(value)


def _today() -> date:
    from modules.financial_settlement.landed_cost_engine_service import cairo_today

    return cairo_today()


def _file_rate(lines, currency: str) -> Optional[float]:
    foreign = sum(float(ln.payable_foreign) for ln in lines if ln.currency == currency)
    egp = sum(ln.payable_egp for ln in lines if ln.currency == currency)
    return egp / foreign if foreign > 0 else None


def _primary_instrument(instruments):
    live = [i for i in instruments if (i.status or "").upper() != "CANCELLED"]
    return live[0] if live else None


def _instrument_settlement_rate(inst, currency: str) -> Optional[float]:
    for rec in inst.fx_records or []:
        if not rec.is_active or (rec.foreign_currency or "").upper() != currency or not rec.original_amount:
            continue
        if rec.settlement_total_egp:
            return float(rec.settlement_total_egp) / float(rec.original_amount)
        if rec.booking_rate:
            return float(rec.booking_rate)
    return None


def payment_currency_and_amount(req) -> Tuple[str, float]:
    """Currency and amount of a paid request, always taken as a pair from the same source:
    D03: prefer ``net_received_amount`` (when present and > 0) so the supplier ledger reflects actual net receipt;
    else the SWIFT transfer when its amount is known (its currency, else the request currency), else the requested
    amount in the request currency. Never the SWIFT currency with the requested amount (wrong-currency booking)."""
    net = getattr(req, "net_received_amount", None)
    if net is not None:
        ccy = (req.swift_transferred_currency or req.currency_code or "").strip().upper()
        return ccy, float(net)
    if req.swift_transferred_amount is not None:
        from modules.financial_approval.validators import payment_principal_foreign_amount

        ccy = (req.swift_transferred_currency or req.currency_code or "").strip().upper()
        return ccy, float(payment_principal_foreign_amount(req))
    return (req.currency_code or "").strip().upper(), float(req.requested_amount or 0.0)


def covered_in_currency(paid: Sequence[Tuple[str, float, float]], currency: str, rate_to_egp: float) -> float:
    """Part of an instrument (in ``currency``) already covered by paid requests of the same file. A request paid in
    another currency (e.g. LC cover in EGP) is converted through its EGP amount at the instrument rate."""
    total = 0.0
    for ccy, amount_fx, amount_egp in paid:
        if ccy == currency:
            total += amount_fx
        elif rate_to_egp > 0:
            total += amount_egp / rate_to_egp
    return _r(total)


def settled_by_bank(amount: float, already_covered: float, payable: Optional[float]) -> float:
    """Debit of a bank-settled LC / CAD: never more than the instrument, never what paid requests already
    covered, and (when the file is invoiced in that currency) never beyond the invoice payable."""
    remaining = max(0.0, float(amount) - already_covered)
    if payable is not None:
        remaining = min(remaining, max(0.0, payable - already_covered))
    return _r(remaining)


def _payment_drafts(db: Session, supplier_id: int, files_by_id: Dict[int, object]) -> List[LedgerDraft]:
    from modules.financial_approval.model import PaymentRequestSession
    from sqlalchemy import and_, or_

    file_ids = list(files_by_id.keys())
    cond = PaymentRequestSession.supplier_id == supplier_id
    if file_ids:
        cond = or_(cond, and_(PaymentRequestSession.supplier_id.is_(None),
                              PaymentRequestSession.import_file_id.in_(file_ids)))
    rows = (
        db.query(PaymentRequestSession)
        .filter(cond, PaymentRequestSession.is_active == True)  # noqa: E712
        .order_by(PaymentRequestSession.payment_id.asc())
        .all()
    )
    drafts: List[LedgerDraft] = []
    for req in rows:
        if (req.status or "").strip().lower() != "paid":
            continue
        ccy, amount = payment_currency_and_amount(req)
        if not ccy or amount <= 0:
            continue
        imp = files_by_id.get(req.import_file_id) if req.import_file_id else None
        pathway = (getattr(imp, "payment_term", None) or "").upper() or None
        is_advance = pathway == "ADVANCE_PAYMENT" or (req.payment_type or "").strip().lower().startswith("advance")
        net_val = getattr(req, "net_received_amount", None)
        gross_val = getattr(req, "gross_transferred_amount", None) or req.swift_transferred_amount
        paid_rate = getattr(req, "paid_exchange_rate", None)
        from modules.financial_approval.validators import is_our_commission_bundled

        if net_val is not None and gross_val is not None and float(gross_val) > 0 and float(net_val) != float(gross_val):
            if paid_rate is not None and float(paid_rate) > 0:
                egp = float(net_val) * float(paid_rate)
            elif req.paid_amount_egp is not None:
                egp = float(req.paid_amount_egp) * (float(net_val) / float(gross_val))
            else:
                egp = req.requested_amount_egp
        elif is_our_commission_bundled(
            swift_charge_bearer=getattr(req, "swift_charge_bearer", None),
            swift_transferred_amount=getattr(req, "swift_transferred_amount", None),
            swift_currency=req.swift_transferred_currency or req.currency_code,
            gross_transferred_amount=getattr(req, "gross_transferred_amount", None),
            our_bank_commission_amount=getattr(req, "our_bank_commission_amount", None),
            our_bank_commission_currency=getattr(req, "our_bank_commission_currency", None),
        ):
            # FIX-06 (OWN-01): Always post net supplier principal in EGP, never bundled OUR bank fees.
            # When paid_exchange_rate is present, derive principal * paid_rate (handles both pre- and post-FIX-06 rows).
            # When paid_exchange_rate is absent, use paid_amount_egp directly (no double-subtraction / prorating).
            if paid_rate is not None and float(paid_rate) > 0:
                egp = float(amount) * float(paid_rate)
            else:
                egp = req.paid_amount_egp if req.paid_amount_egp is not None else req.requested_amount_egp
        else:
            egp = req.paid_amount_egp if req.paid_amount_egp is not None else req.requested_amount_egp
        drafts.append(LedgerDraft(
            source_key=f"PAY:{req.payment_id}",
            entry_type=ADVANCE_PAID if is_advance else PAYMENT_SETTLED,
            direction=DEBIT,
            currency=ccy,
            amount_fx=_r(amount),
            amount_egp=_r(egp),
            entry_date=_as_date(req.swift_receipt_date) or _as_date(req.request_date) or _today(),
            import_file_id=req.import_file_id,
            payment_id=req.payment_id,
            payment_pathway=pathway,
            reference=req.swift_reference_no or req.payment_code,
            description=req.title,
        ))
    return drafts


WARNING_EGP_PAYMENT_NOT_CONVERTED = "SUPPLIER_LEDGER_EGP_PAYMENT_NOT_CONVERTED"


def file_foreign_currency(imp, lines, inst) -> Optional[str]:
    """Foreign (invoice) currency of an import file: its single invoice currency, else the primary instrument
    currency, else the estimated cost currency; None for an EGP / undetermined file."""
    invoice_ccys = sorted({ln.currency for ln in lines if ln.currency != "EGP" and ln.payable_foreign > 0})
    inst_ccy = (getattr(inst, "currency", None) or "").upper() if inst is not None else ""
    if len(invoice_ccys) == 1:
        return invoice_ccys[0]
    if invoice_ccys:
        return inst_ccy if inst_ccy in invoice_ccys else None
    if inst_ccy and inst_ccy != "EGP":
        return inst_ccy
    est = (getattr(imp, "estimated_cost_currency", None) or "").strip().upper()
    return est if est and est != "EGP" else None


def _book_egp_payments_in_file_currency(payments, imp, lines, inst, fx, warnings: List[dict]) -> None:
    """A supplier payment made in EGP on a foreign-currency file is booked in the invoice currency (user decision,
    PR #224): amount = EGP / rate, keeping the original EGP amount and the rate used on the entry. Rate source:
    instrument FX record (settlement, else booking) -> file invoice rate -> commercial rate on the payment date.
    Without a rate the EGP booking stays and a warning is raised."""
    target = None
    for p in payments:
        if p.currency != "EGP" or p.amount_egp <= 0:
            continue
        target = target or file_foreign_currency(imp, lines, inst)
        if target is None:
            return
        rate = (_instrument_settlement_rate(inst, target) if inst is not None else None) \
            or _file_rate(lines, target) or fx.rate_or_none(target, p.entry_date)
        if not rate:
            warnings.append({"code": WARNING_EGP_PAYMENT_NOT_CONVERTED, "import_file_id": imp.import_file_id,
                             "import_file_code": imp.import_file_code, "reason": f"{target}_RATE_MISSING"})
            continue
        original_egp = p.amount_egp
        p.currency = target
        p.amount_fx = _r(original_egp / rate)
        p.rate_used = float(rate)
        note = f"EGP {original_egp:,.2f} @ {rate:g}"
        p.description = f"{p.description} ({note})" if p.description else note


def _refund_drafts(
    db: Session,
    supplier_id: int,
    files_by_id: Dict[int, object],
    payments: Sequence[LedgerDraft],
    fx,
    warnings: List[dict],
) -> List[LedgerDraft]:
    """Cash/bank supplier refunds actually received and finance-approved (status RECEIVED or CLOSED with
    settlement_type='REFUND' and finance_approved_at IS NOT NULL, or legacy pre-D02 CLOSED with
    settlement_type=NULL, and finite received_amount > 0).
    Under Policy #6 & D02/FIX-05, unapproved D02 REFUND rows (finance_approved_at=NULL) and RECEIVED with
    settlement_type=NULL are still open and must NOT post to the supplier ledger until approved/classified.
    Non-cash D02 settlements are excluded to prevent double-counting:
    - CREDIT_NOTE adjusts the invoice side (supplier_invoices.invoice_role == 'CREDIT_NOTE').
    - CARRY_FORWARD preserves the buyer's advance credit on the supplier account for the target import file.

    In this payable sub-ledger CREDIT is +amount (increases payable / reduces negative prepayment balance)
    and DEBIT is -amount, so a received cash refund posts as (entry_type=PAYMENT_SETTLED, direction=CREDIT,
    amount_fx=received_amount > 0), bringing an overpaid -500.00 balance back to 0.00 while satisfying all
    SupplierLedgerEntry check constraints without requiring a schema change.
    """
    from modules.supplier_refunds.model import SupplierRefund
    from sqlalchemy import and_, or_

    file_ids = list(files_by_id.keys())
    cond = SupplierRefund.supplier_id == supplier_id
    if file_ids:
        cond = or_(
            cond,
            and_(
                SupplierRefund.supplier_id.is_(None),
                SupplierRefund.import_file_id.in_(file_ids),
            ),
        )
    rows = (
        db.query(SupplierRefund)
        .filter(cond, SupplierRefund.is_active == True)  # noqa: E712
        .order_by(SupplierRefund.refund_id.asc())
        .all()
    )
    payments_by_id = {p.payment_id: p for p in payments if p.payment_id is not None}
    drafts: List[LedgerDraft] = []
    for ref in rows:
        status = (ref.status or "").strip().upper()
        stype = (ref.settlement_type or "").strip().upper()
        if status == "RECEIVED":
            if stype != "REFUND" or ref.finance_approved_at is None:
                continue
        elif status == "CLOSED":
            if stype not in _REFUND_CASH_SETTLEMENT_TYPES:
                continue
            if stype == "REFUND" and ref.finance_approved_at is None:
                continue
        else:
            continue
        raw_received = ref.received_amount
        if raw_received is None:
            continue
        received = float(raw_received)
        if not math.isfinite(received) or received <= 0.0:
            continue
        amount = _r(received)
        if amount <= MONEY_EPS:
            continue
        ccy = (ref.currency or "").strip().upper()
        if not ccy:
            continue
        entry_date = _as_date(ref.received_date) or _as_date(ref.closed_date) or _as_date(ref.due_date) or _today()
        imp = files_by_id.get(ref.import_file_id) if ref.import_file_id else None
        if ccy == "EGP":
            rate = 1.0
        else:
            rate = fx.rate_or_none(ccy, entry_date)
            if not rate or rate <= 0:
                linked_pay = payments_by_id.get(ref.payment_id) if ref.payment_id else None
                if (
                    linked_pay is not None
                    and linked_pay.currency == ccy
                    and linked_pay.amount_fx > 0
                    and linked_pay.amount_egp > 0
                ):
                    rate = linked_pay.rate_used or (linked_pay.amount_egp / linked_pay.amount_fx)
        if not rate or rate <= 0:
            warnings.append({
                "code": WARNING_REFUND_FX_MISSING,
                "import_file_id": ref.import_file_id,
                "import_file_code": getattr(imp, "import_file_code", None) if imp is not None else None,
                "refund_id": ref.refund_id,
                "currency": ccy,
                "reason": "FX_RATE_MISSING",
            })
            continue
        pathway = (getattr(imp, "payment_term", None) or "").upper() or None
        drafts.append(LedgerDraft(
            source_key=f"REF:{ref.refund_id}",
            entry_type=PAYMENT_SETTLED,
            direction=CREDIT,
            currency=ccy,
            amount_fx=amount,
            amount_egp=_r(amount * float(rate)),
            entry_date=entry_date,
            due_date=entry_date,
            import_file_id=ref.import_file_id,
            payment_id=None,  # keep payment_id unique to PAY:{payment_id} rows
            refund_payment_id=ref.payment_id,
            payment_pathway=pathway,
            reference=ref.refund_code or ref.swift_reference_no,
            description=f"Supplier refund {ref.refund_code}",
            rate_used=float(rate),
        ))
    return drafts


def collect_ledger_drafts(db: Session, supplier: Supplier) -> Tuple[List[LedgerDraft], List[dict]]:
    """All movements of the supplier from the sources of truth, allocated (open amounts / statuses set)."""
    from modules.financial_settlement.fob_valuation_service import BASIS_INVOICE, resolve_fob_valuation
    from modules.financial_settlement.landed_cost_engine_service import SettlementFx
    from modules.import_files.model import ImportFile
    from modules.trade_finance.model import ImportFinanceInstrument

    warnings: List[dict] = []
    fx = SettlementFx(db, "commercial")
    credit_days = parse_credit_days(supplier.payment_terms)
    files = (
        db.query(ImportFile)
        .filter(ImportFile.supplier_id == supplier.supplier_id, ImportFile.is_active == True)  # noqa: E712
        .order_by(ImportFile.import_file_id.asc())
        .all()
    )
    files_by_id = {f.import_file_id: f for f in files}
    drafts: List[LedgerDraft] = []
    payments = _payment_drafts(db, supplier.supplier_id, files_by_id)
    drafts.extend(payments)

    for imp in files:
        pathway = (imp.payment_term or "").upper() or None
        instruments = (
            db.query(ImportFinanceInstrument)
            .filter(ImportFinanceInstrument.import_file_id == imp.import_file_id,
                    ImportFinanceInstrument.is_active == True)  # noqa: E712
            .order_by(ImportFinanceInstrument.id.asc())
            .all()
        )
        inst = _primary_instrument(instruments)
        try:
            valuation = resolve_fob_valuation(db, imp.import_file_id, fx=fx)
        except HTTPException as exc:  # e.g. a missing FX rate: report it, keep the rest of the account
            detail = exc.detail if isinstance(exc.detail, dict) else {"message": str(exc.detail)}
            warnings.append({"code": WARNING_FILE_NOT_VALUED, "import_file_id": imp.import_file_id,
                             "import_file_code": imp.import_file_code, "reason": detail.get("code") or "ERROR"})
            valuation = None
        lines = valuation.lines if valuation is not None and valuation.basis == BASIS_INVOICE else []
        file_payments = [p for p in payments if p.import_file_id == imp.import_file_id]
        _book_egp_payments_in_file_currency(file_payments, imp, lines, inst, fx, warnings)

        payable_by_ccy: Dict[str, float] = {}
        for ln in lines:
            if ln.payable_foreign <= 0:
                continue
            inv_date = ln.invoice_date or _as_date(imp.file_opening_date) or _today()
            due = invoice_due_date(
                pathway, inv_date, credit_days,
                lc_shipment_deadline=getattr(inst, "shipment_deadline", None) if inst else None,
                lc_presentation_days=getattr(inst, "presentation_period_days", None) if inst else None,
                instrument_expiry=getattr(inst, "expiry_date", None) if inst else None,
            )
            payable_by_ccy[ln.currency] = payable_by_ccy.get(ln.currency, 0.0) + float(ln.payable_foreign)
            drafts.append(LedgerDraft(
                source_key=f"INV:{imp.import_file_id}:{ln.currency}:{ln.invoice_no.strip().upper()}",
                entry_type=INVOICE_BILLED,
                direction=CREDIT,
                currency=ln.currency,
                amount_fx=_r(float(ln.payable_foreign)),
                amount_egp=_r(ln.payable_egp),
                entry_date=inv_date,
                due_date=due,
                import_file_id=imp.import_file_id,
                payment_pathway=pathway,
                reference=ln.invoice_no,
                description=imp.import_file_code,
            ))

        for ins in instruments:
            itype = (ins.instrument_type or "").upper()
            istatus = (ins.status or "").upper()
            ccy = (ins.currency or "").upper()
            amount = float(ins.amount or 0.0)
            if itype not in ("LC", "CAD") or istatus in ("DRAFT", "CANCELLED") or not ccy or amount <= 0:
                continue
            if itype == "CAD" and istatus not in ("ACCEPTED", "SETTLED"):
                continue
            rate = _instrument_settlement_rate(ins, ccy) or _file_rate(lines, ccy) or fx.rate_or_none(ccy, ins.issue_date)
            if not rate or rate <= 0:
                warnings.append({
                    "code": WARNING_INSTRUMENT_FX_MISSING,
                    "import_file_id": imp.import_file_id,
                    "import_file_code": imp.import_file_code,
                    "finance_instrument_id": ins.id,
                    "currency": ccy,
                    "reason": "FX_RATE_MISSING",
                })
                continue
            drafts.append(LedgerDraft(
                source_key=f"FIN:{ins.id}:COMMIT",
                entry_type=LC_COMMITTED if itype == "LC" else CAD_ACCEPTED,
                direction=MEMO,
                currency=ccy,
                amount_fx=_r(amount),
                amount_egp=_r(amount * rate),
                entry_date=_as_date(ins.issue_date) or _as_date(ins.created_at) or _today(),
                due_date=ins.expiry_date,
                import_file_id=imp.import_file_id,
                finance_instrument_id=ins.id,
                payment_pathway=pathway or itype,
                reference=ins.instrument_number,
                description=ins.issuing_bank,
                status=STATUS_SETTLED if istatus == "SETTLED" else STATUS_OPEN,
            ))
            if istatus != "SETTLED":
                continue
            # Bank settlement pays the supplier: debit only what paid requests have not already covered (always,
            # also for a file without invoices / not valued), capped at the invoice payable when invoiced.
            already = covered_in_currency(
                [(p.currency, p.amount_fx, p.amount_egp) for p in file_payments], ccy, rate)
            settled = settled_by_bank(amount, already, payable_by_ccy.get(ccy))
            if settled <= MONEY_EPS:
                continue
            drafts.append(LedgerDraft(
                source_key=f"FIN:{ins.id}:SETTLED",
                entry_type=PAYMENT_SETTLED,
                direction=DEBIT,
                currency=ccy,
                amount_fx=_r(settled),
                amount_egp=_r(settled * rate),
                entry_date=max((r.settlement_date for r in ins.fx_records or [] if r.is_active and r.settlement_date),
                               default=None) or _as_date(ins.updated_at) or _today(),
                import_file_id=imp.import_file_id,
                finance_instrument_id=ins.id,
                payment_pathway=pathway or itype,
                reference=ins.instrument_number,
                description=ins.issuing_bank,
            ))

    drafts.extend(_refund_drafts(db, supplier.supplier_id, files_by_id, payments, fx, warnings))
    allocate_payments(drafts)
    return drafts, warnings


def current_rates_for(db: Session, currencies, on_date: Optional[date] = None) -> Dict[str, Optional[float]]:
    from modules.financial_settlement.landed_cost_engine_service import SettlementFx

    fx = SettlementFx(db, "commercial")
    return {c: (1.0 if c == "EGP" else fx.rate_or_none(c, on_date)) for c in sorted(set(currencies))}


def compute_approved_final_invoice_balance(
    db: Session,
    supplier_id: int,
    *,
    currency_code: Optional[str] = None,
):
    """Relational supplier balance helper (DEC-EXT-06/07 Stage 2).

    Filters strictly to approved non-PROFORMA supplier_invoices (active only);
    PROFORMA invoices are NEVER included in supplier balance.
    """
    from modules.supplier_invoices.service import (
        compute_approved_final_invoice_balance as _compute_rel_balance,
    )

    return _compute_rel_balance(db, supplier_id, currency_code=currency_code)


# ── Persistence (materialized sub-ledger) ───────────────────────────────────────

def _draft_from_entry(e: SupplierLedgerEntry) -> LedgerDraft:
    return LedgerDraft(
        source_key=e.source_key, entry_type=e.entry_type, direction=e.direction, currency=e.currency,
        amount_fx=float(e.amount_fx or 0.0), amount_egp=float(e.amount_egp or 0.0), entry_date=e.entry_date,
        due_date=e.due_date, import_file_id=e.import_file_id, payment_id=e.payment_id,
        finance_instrument_id=e.finance_instrument_id, payment_pathway=e.payment_pathway, reference=e.reference,
        description=e.description, open_amount_fx=float(e.open_amount_fx or 0.0), status=e.status,
        entry_code=e.entry_code, rate_used=e.exchange_rate,
    )


_SYNC_FIELDS = (
    "entry_type", "direction", "currency", "amount_fx", "amount_egp", "entry_date", "due_date", "import_file_id",
    "payment_id", "finance_instrument_id", "payment_pathway", "reference", "description", "open_amount_fx", "status",
)


def _apply_draft(entry: SupplierLedgerEntry, d: LedgerDraft, actor: str) -> bool:
    changed = False
    for name in _SYNC_FIELDS:
        value = getattr(d, name)
        if getattr(entry, name) != value:
            setattr(entry, name, value)
            changed = True
    if entry.exchange_rate != d.exchange_rate:
        entry.exchange_rate = d.exchange_rate
        changed = True
    if not entry.is_active:
        entry.is_active, entry.deleted_at, entry.deleted_by = True, None, None
        changed = True
    if changed:
        entry.updated_by = actor
    return changed


def _sync_once(db: Session, supplier: Supplier, actor: str) -> Tuple[List[SupplierLedgerEntry], List[dict]]:
    from .repository import list_supplier_ledger_entries

    drafts, warnings = collect_ledger_drafts(db, supplier)
    existing = {e.source_key: e for e in list_supplier_ledger_entries(db, supplier.supplier_id, include_inactive=True)}
    next_num = int(generate_reference_code(db, SupplierLedgerEntry, LEDGER_CODE_PREFIX, id_field="entry_id")
                   .rsplit("-", 1)[1])
    seen = set()
    for d in drafts:
        seen.add(d.source_key)
        entry = existing.get(d.source_key)
        if entry is None:
            entry = SupplierLedgerEntry(
                entry_code=f"{LEDGER_CODE_PREFIX}-{next_num:06d}", supplier_id=supplier.supplier_id,
                source_key=d.source_key, is_active=True, created_by=actor, updated_by=actor,
            )
            next_num += 1
            _apply_draft(entry, d, actor)
            db.add(entry)
        else:
            _apply_draft(entry, d, actor)
    now = datetime.now(timezone.utc)
    for key, entry in existing.items():
        if key not in seen and entry.is_active:  # source gone (invoice removed, payment cancelled): soft delete
            entry.is_active, entry.deleted_at, entry.deleted_by, entry.updated_by = False, now, actor, actor
    db.flush()
    return list_supplier_ledger_entries(db, supplier.supplier_id), warnings


def sync_supplier_ledger(db: Session, supplier_id: int, actor: str = "system") -> Tuple[List[SupplierLedgerEntry], List[dict]]:
    """Rebuilds the supplier sub-ledger from the sources (idempotent upsert by ``source_key``) and commits."""
    supplier = get_supplier_or_404(db, supplier_id)
    for attempt in (1, 2):
        try:
            entries, warnings = _sync_once(db, supplier, actor)
            db.commit()
            return entries, warnings
        except IntegrityError:  # a concurrent sync took the same code / source key: retry once on fresh data
            db.rollback()
            if attempt == 2:
                raise
    raise AssertionError("unreachable")  # pragma: no cover


def get_supplier_or_404(db: Session, supplier_id: int) -> Supplier:
    supplier = db.get(Supplier, supplier_id)
    if supplier is None:
        raise HTTPException(status_code=404, detail=f"المورد رقم {supplier_id} غير موجود.")
    return supplier


# ── Read services ───────────────────────────────────────────────────────────────

def ledger_drafts_after_sync(db: Session, supplier_id: int, actor: str) -> Tuple[List[LedgerDraft], List[dict]]:
    entries, warnings = sync_supplier_ledger(db, supplier_id, actor)
    return [_draft_from_entry(e) for e in entries], warnings


def get_supplier_realtime_balance(db: Session, supplier_id: int, as_of: Optional[date] = None) -> Dict[str, CurrencyBalance]:
    """Live per-currency balance from the sources (no write), with the EGP equivalent at today's commercial rate."""
    supplier = get_supplier_or_404(db, supplier_id)
    drafts, _ = collect_ledger_drafts(db, supplier)
    rates = current_rates_for(db, {d.currency for d in drafts}, as_of)
    return summarize_balances(drafts, rates)


def supplier_limit_currency(supplier: Supplier) -> str:
    return (supplier.credit_limit_currency or supplier.currency or "USD").strip().upper()


def _open_purchase_orders(db: Session, supplier_id: int) -> List[Tuple[Optional[int], str, float]]:
    """(linked import file, currency, amount) of the supplier's active purchase orders not CLOSED / CANCELLED.
    The linked file is ``purchase_orders.import_file_id``, else an import file listing the PO in ``po_ids``."""
    from modules.common import enum_codes
    from modules.currencies.model import Currency
    from modules.import_files.model import ImportFile
    from modules.purchase_orders.model import PurchaseOrder

    rows = (
        db.query(PurchaseOrder, Currency.currency_code)
        .outerjoin(Currency, Currency.currency_id == PurchaseOrder.currency_id)
        .filter(PurchaseOrder.supplier_id == supplier_id, PurchaseOrder.is_active == True)  # noqa: E712
        .all()
    )
    file_of_po: Dict[int, int] = {}
    for imp in db.query(ImportFile).filter(ImportFile.supplier_id == supplier_id,
                                           ImportFile.is_active == True).all():  # noqa: E712
        for pid in imp.po_ids or []:
            if isinstance(pid, int):
                file_of_po.setdefault(pid, imp.import_file_id)
    out: List[Tuple[Optional[int], str, float]] = []
    for po, ccy in rows:
        status = str(enum_codes.normalize(enum_codes.PO_STATUS, po.status) or "").upper()
        if status in ("CLOSED", "CANCELLED") or not ccy:
            continue
        out.append((po.import_file_id or file_of_po.get(po.po_id), ccy.upper(), float(po.total_amount_fob or 0.0)))
    return out


def check_supplier_credit_limit(
    db: Session, supplier_id: int, new_amount: float, currency: Optional[str] = None,
    drafts: Optional[List[LedgerDraft]] = None, import_file_id: Optional[int] = None,
) -> CreditCheck:
    """Credit decision for a new commitment of ``new_amount`` in ``currency`` (default: the limit currency).
    Utilization = per currency max(0, ledger balance + open POs not yet invoiced), in the limit currency. A new PO
    linked to ``import_file_id`` is netted like the open POs (only its part not already invoiced / prepaid counts)."""
    from modules.financial_settlement.landed_cost_engine_service import SettlementFx

    supplier = get_supplier_or_404(db, supplier_id)
    limit_ccy = supplier_limit_currency(supplier)
    policy = supplier.credit_limit_policy or POLICY_BLOCK
    new_ccy = (currency or limit_ccy).strip().upper()
    if float(supplier.credit_limit or 0.0) <= 0:
        return evaluate_credit_limit(0.0, limit_ccy, policy, 0.0, float(new_amount or 0.0))
    fx = SettlementFx(db, "commercial")
    if drafts is None:
        drafts, _ = collect_ledger_drafts(db, supplier)
    balances = {c: b.balance_fx for c, b in summarize_balances(drafts).items()}
    invoiced: Dict[Tuple[int, str], float] = {}
    for d in drafts:
        if d.direction == CREDIT and d.entry_type == INVOICE_BILLED and d.import_file_id is not None:
            key = (d.import_file_id, d.currency)
            invoiced[key] = invoiced.get(key, 0.0) + d.amount_fx
    pos = _open_purchase_orders(db, supplier_id)
    used, po_used = credit_exposure(balances, open_po_exposure(pos, invoiced, fx.rate), limit_ccy, fx.rate)
    new_amount = max(0.0, float(new_amount or 0.0))
    if new_amount > 0:
        with_new = pos + [(import_file_id, new_ccy, new_amount)]
        used_with, _ = credit_exposure(balances, open_po_exposure(with_new, invoiced, fx.rate), limit_ccy, fx.rate)
        requested = max(0.0, used_with - used)
    else:
        requested = 0.0
    return evaluate_credit_limit(float(supplier.credit_limit), limit_ccy, policy, used, requested,
                                 open_po_amount=po_used)


def enforce_supplier_credit_limit(
    db: Session,
    supplier_id: int,
    new_amount: float,
    currency: Optional[str],
    *,
    context: str,
    reference: Optional[str],
    actor: Optional[str],
    actor_is_admin: bool = False,
    override_reason: Optional[str] = None,
    import_file_id: Optional[int] = None,
) -> CreditCheck:
    """Governance guard for a new commitment. BLOCK beyond the limit -> 409 unless an ADMIN gives a reason; the
    override is added to the session (committed with the caller's transaction)."""
    check = check_supplier_credit_limit(db, supplier_id, new_amount, currency, import_file_id=import_file_id)
    if check.decision != DECISION_BLOCK:
        return check
    reason = (override_reason or "").strip()
    if not reason:
        raise supplier_coded_error(
            409, SUPPLIER_CREDIT_LIMIT_EXCEEDED,
            f"تجاوز الحد الائتماني للمورد: الحد {check.limit_amount:,.2f} {check.currency}، المستخدم "
            f"{check.utilization_amount:,.2f}، المطلوب {check.requested_amount:,.2f}. يلزم اعتماد استثنائي من "
            f"مدير النظام مع ذكر السبب.",
            supplier_id=supplier_id, currency=check.currency, limit_amount=check.limit_amount,
            utilization_amount=check.utilization_amount, requested_amount=check.requested_amount,
            projected_amount=check.projected_amount,
        )
    if not actor_is_admin:
        raise supplier_coded_error(
            403, SUPPLIER_CREDIT_OVERRIDE_FORBIDDEN,
            "تجاوز الحد الائتماني للمورد يتطلب اعتماد مدير النظام (ADMIN).",
            supplier_id=supplier_id,
        )
    db.add(SupplierCreditOverride(
        supplier_id=supplier_id, context=context, reference=reference, currency=check.currency,
        limit_amount=check.limit_amount, utilization_amount=check.utilization_amount,
        requested_amount=check.requested_amount, projected_amount=check.projected_amount, reason=reason,
        is_active=True, created_by=actor or "system", updated_by=actor or "system",
    ))
    check.allowed, check.decision = True, DECISION_OVERRIDDEN
    return check


def update_supplier_credit_limit(
    db: Session,
    supplier_id: int,
    credit_limit: float,
    currency: Optional[str],
    policy: str,
    actor: str,
    expected_version: Optional[int] = None,
) -> Supplier:
    from modules.common.record_version import check_version_conflict, verify_and_bump_version_or_409

    supplier = get_supplier_or_404(db, supplier_id)
    check_version_conflict(supplier, expected_version=expected_version, table_name="suppliers")
    currency_code, policy_code = validate_credit_limit_settings(db, credit_limit, currency, policy)
    verify_and_bump_version_or_409(supplier, expected_version=expected_version, table_name="suppliers", db=db)
    supplier.credit_limit = float(credit_limit)
    supplier.credit_limit_currency = currency_code
    supplier.credit_limit_policy = policy_code
    supplier.updated_by = actor
    db.commit()
    db.refresh(supplier)
    return supplier


# ── API response services ───────────────────────────────────────────────────────

def _balance_schema(b: CurrencyBalance):
    from .schemas import SupplierCurrencyBalanceResponse

    return SupplierCurrencyBalanceResponse(**b.__dict__)


def _check_schema(c: CreditCheck):
    from .schemas import SupplierCreditCheckResponse

    return SupplierCreditCheckResponse(**c.__dict__)


def _currency_aging_schema(a: CurrencyAging, with_items: bool = True):
    from .schemas import SupplierAgingItemResponse, SupplierCurrencyAgingResponse

    return SupplierCurrencyAgingResponse(
        currency=a.currency,
        current=a.buckets[BUCKET_CURRENT],
        days_1_30=a.buckets[BUCKET_1_30],
        days_31_60=a.buckets[BUCKET_31_60],
        days_61_90=a.buckets[BUCKET_61_90],
        over_90=a.buckets[BUCKET_OVER_90],
        total_open_fx=a.total_open_fx,
        unapplied_fx=a.unapplied_fx,
        current_rate=a.current_rate,
        total_open_egp=a.total_open_egp,
        items=[
            SupplierAgingItemResponse(
                entry_code=it.entry.entry_code, reference=it.entry.reference, import_file_id=it.entry.import_file_id,
                payment_pathway=it.entry.payment_pathway, entry_date=it.entry.entry_date, due_date=it.entry.due_date,
                amount_fx=it.entry.amount_fx, open_amount_fx=it.entry.open_amount_fx,
                days_past_due=it.days_past_due, bucket=it.bucket,
            )
            for it in a.items
        ] if with_items else [],
    )


def _total_egp(values: List[Optional[float]]) -> Optional[float]:
    if any(v is None for v in values):
        return None
    return _r(sum(values))


def supplier_statement_service(
    db: Session, supplier_id: int, actor: str, currency: Optional[str] = None,
    date_from: Optional[date] = None, date_to: Optional[date] = None,
):
    """Statement of account per currency (opening balance before ``date_from``, running balance per line)."""
    from .schemas import SupplierCurrencyStatementResponse, SupplierLedgerEntryResponse, SupplierStatementResponse

    supplier = get_supplier_or_404(db, supplier_id)
    entries, warnings = sync_supplier_ledger(db, supplier_id, actor)
    drafts = [_draft_from_entry(e) for e in entries]
    rates = current_rates_for(db, {d.currency for d in drafts})
    balances = summarize_balances(drafts, rates)
    ccy_filter = (currency or "").strip().upper() or None
    statements = []
    for ccy, lines in sorted(build_statement(drafts).items()):
        if ccy_filter and ccy != ccy_filter:
            continue
        opening_fx = opening_egp = 0.0
        shown = []
        for ln in lines:
            if date_from and ln.entry.entry_date < date_from:
                opening_fx, opening_egp = ln.balance_fx, ln.balance_egp
                continue
            if date_to and ln.entry.entry_date > date_to:
                continue
            shown.append(ln)
        closing_fx, closing_egp = (shown[-1].balance_fx, shown[-1].balance_egp) if shown else (opening_fx, opening_egp)
        statements.append(SupplierCurrencyStatementResponse(
            currency=ccy, opening_balance_fx=opening_fx, opening_balance_egp=opening_egp,
            closing_balance_fx=closing_fx, closing_balance_egp=closing_egp,
            lines=[
                SupplierLedgerEntryResponse(
                    entry_code=ln.entry.entry_code, source_key=ln.entry.source_key,
                    entry_type=ln.entry.entry_type, direction=ln.entry.direction,
                    payment_pathway=ln.entry.payment_pathway, reference=ln.entry.reference,
                    description=ln.entry.description, import_file_id=ln.entry.import_file_id,
                    payment_id=ln.entry.payment_id, finance_instrument_id=ln.entry.finance_instrument_id,
                    entry_date=ln.entry.entry_date, due_date=ln.entry.due_date, currency=ln.entry.currency,
                    amount_fx=ln.entry.amount_fx, exchange_rate=ln.entry.exchange_rate, amount_egp=ln.entry.amount_egp,
                    open_amount_fx=ln.entry.open_amount_fx, status=ln.entry.status,
                    balance_fx=ln.balance_fx, balance_egp=ln.balance_egp,
                )
                for ln in shown
            ],
        ))
    return SupplierStatementResponse(
        supplier_id=supplier.supplier_id, supplier_code=supplier.supplier_code, company_name=supplier.company_name,
        date_from=date_from, date_to=date_to,
        balances=[_balance_schema(b) for c, b in sorted(balances.items()) if not ccy_filter or c == ccy_filter],
        statements=statements, warnings=warnings,
    )


def supplier_aging_service(db: Session, supplier_id: int, actor: str, as_of: Optional[date] = None):
    from .schemas import SupplierAgingResponse

    supplier = get_supplier_or_404(db, supplier_id)
    day = as_of or _today()
    drafts, warnings = ledger_drafts_after_sync(db, supplier_id, actor)
    aging = build_aging(drafts, day, current_rates_for(db, {d.currency for d in drafts}))
    currencies = [_currency_aging_schema(a) for _, a in sorted(aging.items())]
    return SupplierAgingResponse(
        supplier_id=supplier.supplier_id, supplier_code=supplier.supplier_code, company_name=supplier.company_name,
        as_of=day, currencies=currencies, total_open_egp=_total_egp([c.total_open_egp for c in currencies]),
        warnings=warnings,
    )


def supplier_aging_report_service(db: Session, as_of: Optional[date] = None):
    """Vendor aging of all active suppliers with activity (live, no write); suppliers with nothing open omitted."""
    from .repository import list_suppliers_with_activity
    from .schemas import SupplierAgingReportResponse, SupplierAgingReportRow

    day = as_of or _today()
    rows = []
    for supplier in list_suppliers_with_activity(db):
        drafts, _ = collect_ledger_drafts(db, supplier)
        aging = build_aging(drafts, day, current_rates_for(db, {d.currency for d in drafts}))
        currencies = [_currency_aging_schema(a, with_items=False) for _, a in sorted(aging.items())
                      if a.total_open_fx > 0 or a.unapplied_fx > 0]
        if not currencies:
            continue
        rows.append(SupplierAgingReportRow(
            supplier_id=supplier.supplier_id, supplier_code=supplier.supplier_code,
            company_name=supplier.company_name, currencies=currencies,
            total_open_egp=_total_egp([c.total_open_egp for c in currencies]),
        ))
    return SupplierAgingReportResponse(as_of=day, rows=rows)


def supplier_credit_status_service(db: Session, supplier_id: int):
    from .repository import list_supplier_credit_overrides
    from .schemas import SupplierCreditOverrideResponse, SupplierCreditStatusResponse

    supplier = get_supplier_or_404(db, supplier_id)
    drafts, _ = collect_ledger_drafts(db, supplier)
    balances = summarize_balances(drafts, current_rates_for(db, {d.currency for d in drafts}))
    check = check_supplier_credit_limit(db, supplier_id, 0.0, drafts=drafts)
    return SupplierCreditStatusResponse(
        supplier_id=supplier_id, credit=_check_schema(check),
        balances=[_balance_schema(b) for _, b in sorted(balances.items())],
        overrides=[SupplierCreditOverrideResponse.model_validate(o) for o in list_supplier_credit_overrides(db, supplier_id)],
    )


def supplier_credit_check_service(db: Session, supplier_id: int, amount: float, currency: Optional[str]):
    return _check_schema(check_supplier_credit_limit(db, supplier_id, amount, currency))
