"""
Business Validation Rules for Financial Approval (BP-012 & BP-013)

Status sets, server-owned transitions, payment type codes and the coded error helper.
Coded errors use structured ``{"code", "message", **params}`` dicts (``fa_error``), with codes
registered in ``modules/common/system_messages.py``.
"""

import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, Dict, FrozenSet, Iterable, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from modules.common import enum_codes
from modules.common.decimal_money import MONEY_QUANTUM, ZERO, q_money, to_decimal
from modules.common.validators import require_active
from modules.purchase_orders.model import PurchaseOrder
from modules.suppliers.model import Supplier

# --- Status sets (English labels; conversion to T3 codes is deferred: plan D3) ---
SYSTEM_ACTOR = "System"


def resolve_actor(actor: Optional[str], default: str = SYSTEM_ACTOR) -> str:
    """Return a stripped non-empty audit actor name, falling back to ``default`` when None/blank."""
    cleaned = actor.strip() if isinstance(actor, str) else ""
    if cleaned:
        return cleaned
    fallback = default.strip() if isinstance(default, str) else ""
    return fallback or SYSTEM_ACTOR


PAYMENT_DRAFT = "Draft"
PAYMENT_PENDING = "Pending Approval"
PAYMENT_APPROVED = "Approved"
PAYMENT_PAID = "Paid"
PAYMENT_REJECTED = "Rejected"
PAYMENT_STATUSES: FrozenSet[str] = frozenset(
    {PAYMENT_DRAFT, PAYMENT_PENDING, PAYMENT_APPROVED, PAYMENT_PAID, PAYMENT_REJECTED}
)
# Statuses an active request blocks a second request of the same type for the same file.
PAYMENT_OPEN_STATUSES: FrozenSet[str] = frozenset({PAYMENT_DRAFT, PAYMENT_PENDING, PAYMENT_APPROVED})
# Statuses a client may store on create (Draft -> Pending Approval is a user transition anyway).
PAYMENT_CREATE_STATUSES: FrozenSet[str] = frozenset({PAYMENT_DRAFT, PAYMENT_PENDING})

BUDGET_DRAFT = "Draft"
BUDGET_PENDING = "Pending Review"
BUDGET_REVALIDATION = "Needs Revalidation"
BUDGET_APPROVED = "Budget Approved"
BUDGET_SUPERSEDED = "Superseded"
BUDGET_STATUSES: FrozenSet[str] = frozenset(
    {BUDGET_DRAFT, BUDGET_PENDING, BUDGET_REVALIDATION, BUDGET_APPROVED, BUDGET_SUPERSEDED, "Budget Exceeded", "Rejected"}
)
BUDGET_APPROVABLE: FrozenSet[str] = frozenset({BUDGET_DRAFT, BUDGET_PENDING, BUDGET_REVALIDATION})
BUDGET_LOCKED: FrozenSet[str] = frozenset({BUDGET_APPROVED, BUDGET_SUPERSEDED})

BATCH_PENDING = "EXTRACTED_PENDING_REVIEW"
BATCH_CONFIRMED = "REVIEWED_CONFIRMED"
BATCH_RECONCILED = "RECONCILED"
BATCH_REJECTED = "REJECTED"

# Transitions a user may make through PUT. Approved and Paid are reached only through /approve, /pay and the
# reconcile endpoints.
PAYMENT_USER_TRANSITIONS: Dict[str, FrozenSet[str]] = {
    PAYMENT_DRAFT: frozenset({PAYMENT_PENDING, PAYMENT_REJECTED}),
    PAYMENT_PENDING: frozenset({PAYMENT_DRAFT, PAYMENT_REJECTED}),
    PAYMENT_APPROVED: frozenset({PAYMENT_REJECTED}),
    PAYMENT_PAID: frozenset(),
    PAYMENT_REJECTED: frozenset({PAYMENT_DRAFT}),
}
PAYMENT_APPROVE_FROM: FrozenSet[str] = frozenset({PAYMENT_DRAFT, PAYMENT_PENDING})
PAYMENT_PAY_FROM: FrozenSet[str] = frozenset({PAYMENT_APPROVED})
PAYMENT_DELETE_LOCKED: FrozenSet[str] = frozenset({PAYMENT_APPROVED, PAYMENT_PAID})

# --- PAYMENT_TYPE codes (T3). Mirrors the set the lead registers in modules/common/enum_codes.py. ---
PAYMENT_TYPE = "PAYMENT_TYPE"
PAYMENT_TYPE_ADVANCE = "ADVANCE_PAYMENT"
PAYMENT_TYPE_LABELS_EN: Dict[str, str] = {
    "ADVANCE_PAYMENT": "Advance Payment",
    "AGAINST_BL": "Against B/L",
    "LETTER_OF_CREDIT": "Letter of Credit (L/C)",
    "DOCUMENTARY_COLLECTION": "Documentary Collection (CAD)",
    "FINAL_SETTLEMENT": "Final Settlement",
}
_PAYMENT_TYPE_ALIASES: Dict[str, str] = {
    "advance payment": "ADVANCE_PAYMENT",
    "advance": "ADVANCE_PAYMENT",
    "against b/l": "AGAINST_BL",
    "against bl": "AGAINST_BL",
    "letter of credit (l/c)": "LETTER_OF_CREDIT",
    "letter of credit": "LETTER_OF_CREDIT",
    "l/c": "LETTER_OF_CREDIT",
    "lc": "LETTER_OF_CREDIT",
    "documentary collection (cad)": "DOCUMENTARY_COLLECTION",
    "documentary collection": "DOCUMENTARY_COLLECTION",
    "cad": "DOCUMENTARY_COLLECTION",
    "final settlement": "FINAL_SETTLEMENT",
}


def normalize_payment_type(value: Any) -> Any:
    """PAYMENT_TYPE code for a code or legacy label; anything else comes back unchanged.
    Delegates to ``enum_codes`` once the lead has registered the type there."""
    if PAYMENT_TYPE in enum_codes.LABELS_EN:
        return enum_codes.normalize(PAYMENT_TYPE, value)
    if not isinstance(value, str):
        return value
    text = value.strip()
    if text.upper() in PAYMENT_TYPE_LABELS_EN:
        return text.upper()
    return _PAYMENT_TYPE_ALIASES.get(re.sub(r"\s+", " ", text).casefold(), value)


def require_payment_type(value: Any) -> str:
    """Normalized PAYMENT_TYPE code, or ``ValueError`` (pydantic turns it into a 422)."""
    code = normalize_payment_type(value)
    if code not in PAYMENT_TYPE_LABELS_EN:
        raise ValueError(f"Unknown payment_type '{value}'. Allowed: {', '.join(PAYMENT_TYPE_LABELS_EN)}")
    return code


def same_payment_type(a: Any, b: Any) -> bool:
    return normalize_payment_type(a) == normalize_payment_type(b)


def is_advance_payment(payment_type: Any) -> bool:
    return normalize_payment_type(payment_type) == PAYMENT_TYPE_ADVANCE


# --- Coded errors ---
def fa_error(status_code: int, code: str, message_ar: str, **params: Any) -> HTTPException:
    """``HTTPException`` whose detail is ``{"code", "message" (Arabic), **params}``."""
    return HTTPException(status_code=status_code, detail={"code": code, "message": message_ar, **params})


def require_payment_status(item: Any, allowed: Iterable[str], action: str) -> None:
    """400 ``FA_PAYMENT_STATUS_INVALID`` unless the request is in one of ``allowed``."""
    if item.status not in set(allowed):
        raise fa_error(
            status.HTTP_400_BAD_REQUEST,
            "FA_PAYMENT_STATUS_INVALID",
            f"لا يمكن تنفيذ الإجراء ({action}) على طلب الصرف {item.payment_code} وهو بحالة '{item.status}'.",
            payment_code=item.payment_code,
            status=item.status,
            action=action,
        )


def payment_locked_error(item: Any) -> HTTPException:
    return fa_error(
        status.HTTP_409_CONFLICT,
        "FA_PAYMENT_LOCKED",
        "لا يمكن تعديل طلب صرف معتمد أو مدفوع.",
        payment_code=item.payment_code,
        status=item.status,
    )


def validate_payment_update(item: Any, changes: Dict[str, Any]) -> None:
    """Guards a payment PUT (``changes`` = submitted fields after the server-owned ones were dropped).

    Paid: always 409. Approved: only a move to Rejected (with optional notes) is accepted, anything else 409.
    Status changes must follow ``PAYMENT_USER_TRANSITIONS`` (400 otherwise)."""
    new_status = changes.get("status")
    status_change = new_status is not None and new_status != item.status
    if item.status == PAYMENT_PAID:
        raise payment_locked_error(item)
    if item.status == PAYMENT_APPROVED:
        if not (status_change and new_status == PAYMENT_REJECTED and set(changes) <= {"status", "notes"}):
            raise payment_locked_error(item)
    if status_change:
        allowed = PAYMENT_USER_TRANSITIONS.get(item.status, frozenset())
        if new_status not in allowed:
            raise fa_error(
                status.HTTP_400_BAD_REQUEST,
                "FA_PAYMENT_STATUS_INVALID",
                f"لا يمكن نقل طلب الصرف {item.payment_code} من الحالة '{item.status}' إلى '{new_status}'.",
                payment_code=item.payment_code,
                status=item.status,
                action=f"status:{new_status}",
            )
    if "currency_code" in changes and changes["currency_code"] is not None:
        norm_new = enum_codes.normalize_currency(changes["currency_code"])
        norm_old = enum_codes.normalize_currency(item.currency_code)
        if norm_new != norm_old and ("exchange_rate" not in changes or changes.get("exchange_rate") is None):
            raise fa_error(
                status.HTTP_400_BAD_REQUEST,
                "FA_PAYMENT_RATE_REQUIRED",
                "عند تغيير عملة طلب الصرف يجب إدخال سعر الصرف الجديد.",
                payment_code=item.payment_code,
                currency_code=norm_new,
            )


def budget_locked_error(item: Any) -> HTTPException:
    return fa_error(
        status.HTTP_409_CONFLICT,
        "FA_BUDGET_LOCKED",
        "لا يمكن تعديل ميزانية معتمدة أو مؤرشفة. استخدم المزامنة لإنشاء إصدار مراجعة جديد.",
        budget_code=item.budget_code,
        status=item.budget_status,
    )


def require_budget_approvable(item: Any) -> None:
    if item.budget_status not in BUDGET_APPROVABLE:
        raise fa_error(
            status.HTTP_409_CONFLICT,
            "FA_BUDGET_STATUS_INVALID",
            f"لا يمكن اعتماد الميزانية {item.budget_code} وهي بحالة '{item.budget_status}'.",
            budget_code=item.budget_code,
            status=item.budget_status,
        )


def batch_status_error(batch: Any, status_code: int = status.HTTP_409_CONFLICT) -> HTTPException:
    return fa_error(
        status_code,
        "FA_SWIFT_BATCH_STATUS_INVALID",
        f"لا يمكن تنفيذ هذا الإجراء على دفعة السويفت {batch.batch_code} وهي بحالة '{batch.status}'.",
        batch_code=batch.batch_code,
        status=batch.status,
    )


def require_same_currency(swift_currency: Optional[str], currency_code: Optional[str]) -> None:
    """400 ``FA_SWIFT_CURRENCY_MISMATCH`` when the SWIFT currency differs from the request currency (Q3)."""
    swift_norm = enum_codes.normalize_currency(swift_currency)
    req_norm = enum_codes.normalize_currency(currency_code)
    if swift_norm and req_norm and swift_norm != req_norm:
        raise fa_error(
            status.HTTP_400_BAD_REQUEST,
            "FA_SWIFT_CURRENCY_MISMATCH",
            f"عملة السويفت {swift_currency} لا تطابق عملة طلب الصرف {currency_code}.",
            swift_currency=swift_currency,
            currency_code=currency_code,
        )


def require_known_currency(db: Session, code: Optional[str]) -> str:
    """Validates that currency is present in the currencies master table and active.
    Raises 400 FA_CURRENCY_UNKNOWN otherwise. Returns normalized code."""
    if not code or not str(code).strip():
        raise fa_error(
            status.HTTP_400_BAD_REQUEST,
            "FA_CURRENCY_UNKNOWN",
            f"العملة {code} غير معرفة في شاشة العملات.",
            currency_code=code or "",
        )
    from modules.currencies.repository import CurrencyRepository

    norm = enum_codes.normalize_currency(code)
    if not norm or not isinstance(norm, str):
        norm = str(code).upper().strip()
    curr_row = CurrencyRepository(db).get_currency_by_code(norm)
    if curr_row is None or not curr_row.is_active:
        raise fa_error(
            status.HTTP_400_BAD_REQUEST,
            "FA_CURRENCY_UNKNOWN",
            f"العملة {code} غير معرفة في شاشة العملات.",
            currency_code=code,
        )
    return norm


def validate_payment_request_inputs(
    db: Session,
    requested_amount: float,
    po_id: Optional[int] = None,
    supplier_id: Optional[int] = None,
    import_file_id: Optional[int] = None,
    currency_code: Optional[str] = None,
    project_id: Optional[int] = None,
) -> None:
    """requested_amount > 0; supplier, purchase order, project, and import file must exist and be active."""
    if requested_amount is None or requested_amount <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="يجب أن يكون المبلغ المطلوب أكبر من صفر.",
        )
    require_active(db, Supplier, supplier_id, "المورد", status_code=status.HTTP_404_NOT_FOUND)
    require_active(db, PurchaseOrder, po_id, "أمر الشراء", status_code=status.HTTP_404_NOT_FOUND)
    if project_id is not None:
        from modules.projects.model import Project

        require_active(db, Project, project_id, "المشروع", status_code=status.HTTP_404_NOT_FOUND)
    if import_file_id is not None:
        from modules.import_files.model import ImportFile

        require_active(db, ImportFile, import_file_id, "ملف الاستيراد")
    if currency_code is not None:
        require_known_currency(db, currency_code)


def validate_payment_rate(currency: Optional[str], rate: Optional[float]) -> None:
    """When the payment currency is EGP, exchange_rate must be 1.0 (within 0.0001).
    Raises 422 FA_EGP_RATE_NOT_ONE if rate != 1.0."""
    if not currency or rate is None:
        return
    norm = enum_codes.normalize_currency(currency)
    if norm == "EGP":
        if abs(float(rate) - 1.0) >= 0.0001:
            raise fa_error(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                "FA_EGP_RATE_NOT_ONE",
                f"عند اختيار عملة الجنيه المصري (EGP) يجب أن يكون سعر الصرف 1.0 تماماً (تم استلام {rate}).",
                exchange_rate=float(rate),
            )


def validate_po_ceiling(
    db: Session,
    po_id: Optional[int],
    currency: Optional[str],
    amount: Optional[float],
    exclude_id: Optional[int] = None,
) -> Optional[float]:
    """Validates that payment request currency matches PO currency and cumulative requests do not exceed PO ceiling.

    1. If PO currency != request currency -> 422 FA_PAYMENT_CURRENCY_MISMATCH.
    2. Sum of requested_amount of active, non-Rejected requests of this PO + amount > total_amount_fob + 0.01 -> 409 FA_PAYMENT_EXCEEDS_PO.
    3. Recomputes and returns advance_percentage = round(amount / po_total * 100, 2).
    """
    if po_id is None:
        return None
    from modules.currencies.model import Currency
    from modules.financial_approval.model import PaymentRequestSession

    po = db.query(PurchaseOrder).filter(PurchaseOrder.po_id == po_id).first()
    if po is None:
        return None

    # 1. Currency check
    po_curr_code = None
    if po.currency_id:
        curr_row = db.query(Currency).filter(Currency.currency_id == po.currency_id).first()
        if curr_row:
            po_curr_code = enum_codes.normalize_currency(curr_row.currency_code)
    req_curr_code = enum_codes.normalize_currency(currency)
    if po_curr_code and req_curr_code and po_curr_code != req_curr_code:
        raise fa_error(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "FA_PAYMENT_CURRENCY_MISMATCH",
            f"عملة طلب الصرف ({req_curr_code}) لا تطابق عملة أمر الشراء ({po_curr_code}).",
            request_currency=req_curr_code,
            po_currency=po_curr_code,
        )

    # 2. Cumulative requests ceiling check
    q = db.query(PaymentRequestSession).filter(
        PaymentRequestSession.po_id == po_id,
        PaymentRequestSession.is_active == True,
        PaymentRequestSession.status != PAYMENT_REJECTED,
    )
    if exclude_id is not None:
        q = q.filter(PaymentRequestSession.payment_id != exclude_id)
    existing_requests = q.all()
    committed = sum(float(r.requested_amount or 0.0) for r in existing_requests)
    req_amount = float(amount or 0.0)
    po_total = float(po.total_amount_fob or 0.0)

    if committed + req_amount > po_total + 0.01:
        raise fa_error(
            status.HTTP_409_CONFLICT,
            "FA_PAYMENT_EXCEEDS_PO",
            f"مجموع طلبات الصرف لأمر الشراء {po.po_number} ({committed:.2f} ملتزم بها + {req_amount:.2f} مطلوبة) يتجاوز سقف أمر الشراء ({po_total:.2f}).",
            po_number=po.po_number,
            po_total=round(po_total, 2),
            committed=round(committed, 2),
            requested=round(req_amount, 2),
        )

    # 3. Advance percentage calculation
    advance_percentage = round((req_amount / po_total) * 100.0, 2) if po_total > 0 else 0.0
    return advance_percentage


MONEY_QUANTUM = Decimal("0.01")


def _to_money_decimal(value: Any) -> Decimal:
    if value is None or (isinstance(value, str) and value.strip() == ""):
        return Decimal("0.00")
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError(f"Invalid monetary amount: {value!r}") from exc
    if not parsed.is_finite():
        raise ValueError(f"Non-finite monetary amount: {value!r}")
    return parsed.quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)


def compare_invoice_to_swift(invoice_amount: Any, swift_amount: Any) -> Dict[str, Any]:
    """Single W1.1 rule (G-08 / G-10): ``final_invoice_total <= swift_total`` with zero percentage tolerance.
    ``difference_amount`` = swift - invoice (> 0 Surplus: supplier owes refund; < 0 Deficit: invoice exceeds transfer).
    Any non-zero difference requires an approved exception before final invoice approval.
    """
    invoice = _to_money_decimal(invoice_amount)
    swift = _to_money_decimal(swift_amount)
    difference = swift - invoice
    has_difference = difference != Decimal("0.00")
    if not has_difference:
        variance_status = "Matched"
    elif difference > 0:
        variance_status = "Surplus"
    else:
        variance_status = "Deficit"

    if invoice > 0:
        pct = float((abs(difference) / invoice) * Decimal("100"))
    elif swift > 0:
        pct = 100.0
    else:
        pct = 0.0

    return {
        "invoice_amount": float(invoice),
        "swift_amount": float(swift),
        "difference_amount": float(difference),
        "difference_percentage": round(pct, 4),
        "has_difference": has_difference,
        "is_covered": invoice <= swift and swift > 0,
        "exceeds_swift": invoice > swift,
        "variance_status": variance_status,
    }


# --- D03: SWIFT charge bearer (:71A:), gross / fees / net split, variance reason ---
VALID_CHARGE_BEARERS: FrozenSet[str] = frozenset({"OUR", "SHA", "BEN"})


def normalize_charge_bearer(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    cleaned = str(value).strip().upper()
    return cleaned or None


def require_valid_charge_bearer(value: Optional[str], field_name: str = "charge_bearer") -> Optional[str]:
    """Validate charge bearer code against ('OUR', 'SHA', 'BEN') when non-empty; 422 coded error otherwise."""
    norm = normalize_charge_bearer(value)
    if norm is None:
        return None
    if norm not in VALID_CHARGE_BEARERS:
        raise fa_error(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "FA_INVALID_CHARGE_BEARER",
            f"جهة تحمل المصاريف '{value}' غير صالحة للحقل {field_name}. القيم المسموحة: OUR أو SHA أو BEN.",
            value=str(value),
            field_name=field_name,
        )
    return norm


def compute_charge_bearer_mismatch(
    requested_bearer: Optional[str], swift_bearer: Optional[str]
) -> bool:
    """True iff both requested and MT103 :71A: charge bearers are present and differ."""
    req = normalize_charge_bearer(requested_bearer)
    act = normalize_charge_bearer(swift_bearer)
    return bool(req and act and req != act)


def compute_swift_gross_fees_net(
    swift_transferred_amount: float,
    *,
    gross_transferred_amount: Optional[float] = None,
    supplier_deducted_fee_amount: Optional[float] = None,
    net_received_amount: Optional[float] = None,
    our_bank_commission_amount: Optional[float] = None,
) -> Dict[str, Optional[float]]:
    """Validate and derive SWIFT gross, supplier-deducted fee, net received, and bank commission."""
    def _invalid(reason: str) -> HTTPException:
        return fa_error(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "FA_SWIFT_FEE_AMOUNT_INVALID",
            f"قيم مبالغ السويفت الإجمالي/العمولة/الصافي غير صالحة: {reason}.",
            reason=reason,
        )

    gross = float(gross_transferred_amount if gross_transferred_amount is not None else swift_transferred_amount)
    if gross <= 0:
        raise _invalid("gross_transferred_amount must be > 0")
    if our_bank_commission_amount is not None and float(our_bank_commission_amount) < 0:
        raise _invalid("our_bank_commission_amount cannot be negative")
    if supplier_deducted_fee_amount is not None and float(supplier_deducted_fee_amount) < 0:
        raise _invalid("supplier_deducted_fee_amount cannot be negative")
    if net_received_amount is not None and float(net_received_amount) < 0:
        raise _invalid("net_received_amount cannot be negative")

    fee: Optional[float] = float(supplier_deducted_fee_amount) if supplier_deducted_fee_amount is not None else None
    net: Optional[float] = float(net_received_amount) if net_received_amount is not None else None

    if fee is not None and net is None:
        net = round(gross - fee, 2)
        if net < 0:
            raise _invalid("supplier_deducted_fee_amount exceeds gross_transferred_amount")
    elif net is not None and fee is None:
        if round(net, 2) > round(gross, 2):
            raise _invalid("net_received_amount cannot exceed gross_transferred_amount")
        fee = round(max(0.0, gross - net), 2)
    elif net is not None and fee is not None:
        if round(net, 2) > round(gross, 2):
            raise _invalid("net_received_amount cannot exceed gross_transferred_amount")
        if abs((gross - fee) - net) >= 0.01:
            raise _invalid("gross_transferred_amount - supplier_deducted_fee_amount must equal net_received_amount")

    return {
        "gross_transferred_amount": round(gross, 2),
        "supplier_deducted_fee_amount": round(fee, 2) if fee is not None else None,
        "net_received_amount": round(net, 2) if net is not None else None,
        "our_bank_commission_amount": (
            round(float(our_bank_commission_amount), 2) if our_bank_commission_amount is not None else None
        ),
    }


def require_variance_reason(
    *,
    variance_amount: float,
    requested_amount: Optional[float] = None,
    gross_transferred_amount: Optional[float] = None,
    net_received_amount: Optional[float] = None,
    variance_reason_code: Optional[str] = None,
    variance_reason_notes: Optional[str] = None,
    swift_reconciliation_notes: Optional[str] = None,
) -> None:
    """Require a reason when SWIFT variance (expected vs actual, gross vs requested, or gross vs net) is non-zero."""
    gross_net_diff = 0.0
    if gross_transferred_amount is not None and net_received_amount is not None:
        gross_net_diff = round(float(gross_transferred_amount) - float(net_received_amount), 2)
    gross_req_diff = 0.0
    if gross_transferred_amount is not None and requested_amount is not None:
        gross_req_diff = round(float(gross_transferred_amount) - float(requested_amount), 2)
    has_variance = (
        abs(float(variance_amount or 0.0)) >= 0.01
        or abs(gross_net_diff) >= 0.01
        or abs(gross_req_diff) >= 0.01
    )
    if not has_variance:
        return
    has_reason = any(
        isinstance(val, str) and val.strip()
        for val in (variance_reason_code, variance_reason_notes, swift_reconciliation_notes)
    )
    if not has_reason:
        if abs(float(variance_amount or 0.0)) >= 0.01:
            reported_diff = variance_amount
        elif abs(gross_req_diff) >= 0.01:
            reported_diff = gross_req_diff
        else:
            reported_diff = gross_net_diff
        raise fa_error(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "FA_SWIFT_VARIANCE_REASON_REQUIRED",
            f"يجب ذكر سبب الفرق عند وجود فرق غير صفري في السويفت ({reported_diff}).",
            variance_amount=round(float(reported_diff), 2),
        )


_BUNDLED_TOLERANCE = Decimal("0.01")


def is_our_commission_bundled(
    *,
    swift_charge_bearer: Optional[str],
    swift_transferred_amount: Any,
    swift_currency: Optional[str],
    gross_transferred_amount: Any,
    our_bank_commission_amount: Any,
    our_bank_commission_currency: Optional[str],
) -> bool:
    """True when an ``OUR`` transfer bundles ``our_bank_commission_amount`` inside ``swift_transferred_amount``
    (e.g. MT103 ``:32A: == :33B: + :71G:`` in the same currency, so the supplier principal is ``gross_transferred_amount``)."""
    if normalize_charge_bearer(swift_charge_bearer) != "OUR":
        return False
    if swift_transferred_amount is None or gross_transferred_amount is None or our_bank_commission_amount is None:
        return False
    comm = to_decimal(our_bank_commission_amount)
    if comm <= ZERO:
        return False
    transfer_ccy = (swift_currency or "").strip().upper()
    comm_ccy = (our_bank_commission_currency or transfer_ccy).strip().upper()
    if not transfer_ccy or comm_ccy != transfer_ccy:
        return False
    gross = to_decimal(gross_transferred_amount)
    transferred = to_decimal(swift_transferred_amount)
    return gross > ZERO and abs((gross + comm) - transferred) < _BUNDLED_TOLERANCE


def payment_principal_foreign_amount(req: Any) -> Decimal:
    """Foreign-currency principal transferred for the supplier (excluding bundled ``OUR`` bank commission)."""
    transferred = getattr(req, "swift_transferred_amount", None)
    if transferred is not None:
        if is_our_commission_bundled(
            swift_charge_bearer=getattr(req, "swift_charge_bearer", None),
            swift_transferred_amount=transferred,
            swift_currency=getattr(req, "swift_transferred_currency", None) or getattr(req, "currency_code", None),
            gross_transferred_amount=getattr(req, "gross_transferred_amount", None),
            our_bank_commission_amount=getattr(req, "our_bank_commission_amount", None),
            our_bank_commission_currency=getattr(req, "our_bank_commission_currency", None),
        ):
            return to_decimal(getattr(req, "gross_transferred_amount"))
        return to_decimal(transferred)
    return to_decimal(getattr(req, "requested_amount", None))


def payment_principal_egp(req: Any) -> Optional[Decimal]:
    """Realised supplier principal in EGP (excluding bundled ``OUR`` bank commission).
    When ``is_our_commission_bundled`` is true and ``paid_exchange_rate > 0``, derives
    ``gross_transferred_amount * paid_exchange_rate`` quantized with ``ROUND_HALF_UP`` so both
    pre-FIX-06 (gross ``paid_amount_egp``) and post-FIX-06 (principal ``paid_amount_egp``) rows
    produce the exact same value."""
    if is_our_commission_bundled(
        swift_charge_bearer=getattr(req, "swift_charge_bearer", None),
        swift_transferred_amount=getattr(req, "swift_transferred_amount", None),
        swift_currency=getattr(req, "swift_transferred_currency", None) or getattr(req, "currency_code", None),
        gross_transferred_amount=getattr(req, "gross_transferred_amount", None),
        our_bank_commission_amount=getattr(req, "our_bank_commission_amount", None),
        our_bank_commission_currency=getattr(req, "our_bank_commission_currency", None),
    ):
        paid_rate = getattr(req, "paid_exchange_rate", None)
        if paid_rate is not None:
            paid_rate_dec = to_decimal(paid_rate)
            if paid_rate_dec > ZERO:
                gross_dec = to_decimal(getattr(req, "gross_transferred_amount"))
                return q_money(gross_dec * paid_rate_dec, MONEY_QUANTUM, rounding=ROUND_HALF_UP)
    paid_egp = getattr(req, "paid_amount_egp", None)
    return to_decimal(paid_egp) if paid_egp is not None else None


