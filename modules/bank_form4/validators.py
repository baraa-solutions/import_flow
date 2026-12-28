import re
from typing import Any, Dict, List, Optional, Union
from fastapi import HTTPException, status
from modules.bank_form4.schemas import BankForm4Create, BankForm4Update
from modules.bank_form4.sequence_rules import (
    FORM4_BEFORE_FINAL_DOCS,
    build_form4_timeline,
    validate_form4_sequence,
)

VALID_CURRENCIES = {"USD", "EUR", "EGP"}
VALID_FINANCING_MODES = {"CAD", "LC", "ADVANCE", "OPEN_ACCOUNT"}
VALID_FX_ALLOTMENT_STATUSES = {"PENDING", "ALLOTTED", "TRANSFERRED"}
VALID_NAFEZA_STATUSES = {"AWAITING_BANK", "TRANSMITTED", "VALUE_MISMATCH", "ACCEPTED"}

# Standard SWIFT Reference / BIC regex (alphanumeric, slash, hyphen, underscore, 4 to 35 chars)
SWIFT_REGEX = re.compile(r"^[A-Za-z0-9/\-_]{4,35}$")


def _bad_request(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)


def validate_currency(currency: str) -> str:
    cleaned = (currency or "").strip().upper()
    if cleaned not in VALID_CURRENCIES:
        raise _bad_request(f"عملة غير صالحة: {currency}. العملات المدعومة: {', '.join(sorted(VALID_CURRENCIES))}")
    return cleaned


def validate_swift_reference(swift_ref: Optional[str]) -> Optional[str]:
    if swift_ref is None:
        return None
    cleaned = swift_ref.strip()
    if not cleaned:
        return None
    if not SWIFT_REGEX.match(cleaned):
        raise _bad_request(f"صيغة مرجع السويفت (SWIFT Reference) غير صالحة: {swift_ref}. يجب أن تتكون من 4 إلى 35 رمزًا (حروف، أرقام، شرطة، مائل).")
    return cleaned


def validate_positive_amount(amount: float, field_name: str = "fx_amount") -> float:
    if amount is None or amount <= 0:
        raise _bad_request(f"قيمة المبلغ ({field_name}) يجب أن تكون رقمًا موجبًا أكبر من الصفر.")
    return amount


def validate_financing_mode(mode: str) -> str:
    cleaned = (mode or "").strip().upper()
    if cleaned not in VALID_FINANCING_MODES:
        raise _bad_request(f"طريقة التمويل غير معروفة: {mode}. الطرق المتاحة: {', '.join(sorted(VALID_FINANCING_MODES))}")
    return cleaned


def validate_fx_allotment_status(status_val: str) -> str:
    cleaned = (status_val or "").strip().upper()
    if cleaned not in VALID_FX_ALLOTMENT_STATUSES:
        raise _bad_request(f"حالة تدبير العملة غير صالحة: {status_val}. الحالات المتاحة: {', '.join(sorted(VALID_FX_ALLOTMENT_STATUSES))}")
    return cleaned


def validate_nafeza_transmission_status(status_val: str) -> str:
    cleaned = (status_val or "").strip().upper()
    if cleaned not in VALID_NAFEZA_STATUSES:
        raise _bad_request(f"حالة الإرسال إلى نافذة غير صالحة: {status_val}. الحالات المتاحة: {', '.join(sorted(VALID_NAFEZA_STATUSES))}")
    return cleaned


def validate_bank_form4_create(data: BankForm4Create) -> None:
    validate_currency(data.currency)
    validate_positive_amount(data.fx_amount, "fx_amount")
    validate_financing_mode(data.financing_mode)
    validate_fx_allotment_status(data.fx_allotment_status)
    validate_nafeza_transmission_status(data.nafeza_transmission_status)
    if data.swift_reference:
        validate_swift_reference(data.swift_reference)
    if data.bank_delay_days < 0:
        raise _bad_request("أيام تأخير البنك لا يمكن أن تكون سالبة.")
    if data.daily_financing_cost < 0:
        raise _bad_request("تكلفة التمويل اليومية لا يمكن أن تكون سالبة.")


def validate_bank_form4_update(data: BankForm4Update) -> Dict[str, Any]:
    update_dict = data.model_dump(exclude_unset=True)
    if "currency" in update_dict and update_dict["currency"] is not None:
        update_dict["currency"] = validate_currency(update_dict["currency"])
    if "fx_amount" in update_dict and update_dict["fx_amount"] is not None:
        validate_positive_amount(update_dict["fx_amount"], "fx_amount")
    if "financing_mode" in update_dict and update_dict["financing_mode"] is not None:
        update_dict["financing_mode"] = validate_financing_mode(update_dict["financing_mode"])
    if "fx_allotment_status" in update_dict and update_dict["fx_allotment_status"] is not None:
        update_dict["fx_allotment_status"] = validate_fx_allotment_status(update_dict["fx_allotment_status"])
    if "nafeza_transmission_status" in update_dict and update_dict["nafeza_transmission_status"] is not None:
        update_dict["nafeza_transmission_status"] = validate_nafeza_transmission_status(update_dict["nafeza_transmission_status"])
    if "swift_reference" in update_dict and update_dict["swift_reference"] is not None:
        update_dict["swift_reference"] = validate_swift_reference(update_dict["swift_reference"])
    if "bank_delay_days" in update_dict and update_dict["bank_delay_days"] is not None and update_dict["bank_delay_days"] < 0:
        raise _bad_request("أيام تأخير البنك لا يمكن أن تكون سالبة.")
    if "daily_financing_cost" in update_dict and update_dict["daily_financing_cost"] is not None and update_dict["daily_financing_cost"] < 0:
        raise _bad_request("تكلفة التمويل اليومية لا يمكن أن تكون سالبة.")
    return update_dict


def check_form4_sequence(
    form4_issue_date: Optional[Union[Any, str]],
    docs_approval_date: Optional[Union[Any, str]],
    on_board_date: Optional[Union[Any, str]] = None,
) -> List[Dict[str, Any]]:
    """
    Evaluates sequence rules for Bank Form 4.
    Returns findings list:
    - FORM4_BEFORE_FINAL_DOCS (WARNING) if form4_issue_date is earlier than docs_approval_date.
    - No finding if form4_issue_date >= docs_approval_date.
    - No finding if dates are missing.
    - Explicitly NO finding for Form 4 after on_board_date.
    """
    return validate_form4_sequence(
        form4_issue_date=form4_issue_date,
        docs_approval_date=docs_approval_date,
        on_board_date=on_board_date,
    )


def evaluate_form4_value_match(
    db: Any,
    import_file_id: int,
    form4_amount: Optional[float],
    form4_currency: Optional[str],
) -> Dict[str, Any]:
    """Computes Form 4 invoice_value == transfer_value verification and carries final-invoice SWIFT variance (G-12)."""
    from decimal import Decimal
    from modules.common.enum_codes import normalize_currency
    from modules.financial_approval.validators import _to_money_decimal
    from modules.import_documentation.banking_document_service import get_file_invoice_swift_comparison

    norm_f4_curr = normalize_currency(form4_currency or "USD") or "USD"
    f4_dec = _to_money_decimal(form4_amount)
    data = get_file_invoice_swift_comparison(db, import_file_id)

    if data is None:
        return {
            "import_file_id": import_file_id,
            "form4_amount": float(f4_dec),
            "form4_currency": norm_f4_curr,
            "invoice_amount": 0.0,
            "invoice_currency": norm_f4_curr,
            "transfer_amount": 0.0,
            "transfer_gross_amount": 0.0,
            "transfer_net_amount": 0.0,
            "has_swift_record": False,
            "currency_mismatch": False,
            "invoice_vs_transfer_diff": 0.0,
            "invoice_vs_transfer_pct": 0.0,
            "variance_status": "Matched",
            "invoice_matches_transfer": True,
            "form4_matches_invoice": True,
            "form4_matches_transfer": True,
            "exception_approved": False,
            "exception_approver": None,
            "exception_reason": None,
            "exception_date": None,
            "status": "NO_REFERENCE_DATA",
            "warnings": [],
        }

    cmp = data["comparison"]
    inv_curr = data["currency"]
    inv_dec = _to_money_decimal(data["invoice_amount"])
    trf_dec = _to_money_decimal(data["total_swift_transferred_amount"])
    has_swift = bool(data["has_swift_record"])
    ccy_mismatch = bool(data["currency_mismatch"])
    exc_approved = bool(data["exception_approved"])

    invoice_matches_transfer = (not has_swift) or (not ccy_mismatch and not cmp["has_difference"])
    has_form4_amt = form4_amount is not None and f4_dec > Decimal("0.00")
    form4_matches_invoice = (not has_form4_amt) or (inv_dec == Decimal("0.00")) or (norm_f4_curr == inv_curr and f4_dec == inv_dec)
    form4_matches_transfer = (not has_form4_amt) or (not has_swift) or (
        not ccy_mismatch and norm_f4_curr == inv_curr and f4_dec == trf_dec
    )

    warnings: List[str] = []
    if has_swift:
        if ccy_mismatch:
            warnings.append(
                f"عملة الفاتورة النهائية ({inv_curr}) لا تطابق عملة التحويل البنكي ({', '.join(data['swift_currencies'])}) ولا يوجد سعر صرف مسجل."
            )
        elif cmp["has_difference"]:
            direction = "فائض سويفت (مرتجع مورد)" if cmp["difference_amount"] > 0 else "عجز سويفت (الفاتورة تتجاوز التحويل)"
            msg_line = (
                f"فرق منقول من اعتماد الفاتورة النهائية [{direction}]: الفاتورة {data['invoice_amount']:.2f} {inv_curr} "
                f"مقابل التحويل {data['total_swift_transferred_amount']:.2f} {inv_curr} "
                f"(الفرق: {cmp['difference_amount']:.2f} {inv_curr} / {cmp['difference_percentage']:.2f}%)."
            )
            if exc_approved:
                msg_line += f" — استثناء معتمد بواسطة {data['exception_approver']} ({data['exception_date']})."
            else:
                msg_line += " — غير معتمد باستثناء."
            warnings.append(msg_line)

    if has_form4_amt and not form4_matches_invoice:
        warnings.append(
            f"قيمة نموذج 4 ({float(f4_dec):.2f} {norm_f4_curr}) لا تطابق قيمة الفاتورة النهائية ({data['invoice_amount']:.2f} {inv_curr})."
        )
    if has_form4_amt and invoice_matches_transfer and has_swift and not form4_matches_transfer:
        warnings.append(
            f"قيمة نموذج 4 ({float(f4_dec):.2f} {norm_f4_curr}) لا تطابق قيمة التحويل البنكي ({data['total_swift_transferred_amount']:.2f} {inv_curr})."
        )

    if not has_swift and inv_dec == Decimal("0.00"):
        summary_status = "NO_REFERENCE_DATA"
    elif (not invoice_matches_transfer and not exc_approved) or (not form4_matches_invoice) or (
        invoice_matches_transfer and has_swift and not form4_matches_transfer
    ):
        summary_status = "MISMATCH_BLOCKED"
    elif not invoice_matches_transfer and exc_approved:
        summary_status = "VARIANCE_APPROVED"
    else:
        summary_status = "MATCHED"

    return {
        "import_file_id": import_file_id,
        "form4_amount": float(f4_dec),
        "form4_currency": norm_f4_curr,
        "invoice_amount": data["invoice_amount"],
        "invoice_currency": inv_curr,
        "transfer_amount": data["total_swift_transferred_amount"],
        "transfer_gross_amount": data.get("total_swift_gross_amount", data["total_swift_transferred_amount"]),
        "transfer_net_amount": data.get("total_swift_net_received_amount", data["total_swift_transferred_amount"]),
        "has_swift_record": has_swift,
        "currency_mismatch": ccy_mismatch,
        "invoice_vs_transfer_diff": cmp["difference_amount"],
        "invoice_vs_transfer_pct": cmp["difference_percentage"],
        "variance_status": cmp["variance_status"],
        "invoice_matches_transfer": invoice_matches_transfer,
        "form4_matches_invoice": form4_matches_invoice,
        "form4_matches_transfer": form4_matches_transfer,
        "exception_approved": exc_approved,
        "exception_approver": data["exception_approver"],
        "exception_reason": data["exception_reason"],
        "exception_date": data["exception_date"],
        "status": summary_status,
        "warnings": warnings,
    }


def validate_form4_invoice_transfer_match(
    db: Any,
    import_file_id: int,
    form4_amount: float,
    form4_currency: str,
    *,
    target_status: Optional[str] = None,
) -> Dict[str, Any]:
    """Enforces invoice_value == transfer_value and Form 4 value alignment (unless exception approved or logging VALUE_MISMATCH)."""
    from modules.financial_approval.validators import fa_error

    summary = evaluate_form4_value_match(db, import_file_id, form4_amount, form4_currency)
    if (target_status or "").strip().upper() == "VALUE_MISMATCH":
        return summary

    if summary["status"] == "MISMATCH_BLOCKED":
        if not summary["invoice_matches_transfer"] and not summary["exception_approved"]:
            raise fa_error(
                status.HTTP_400_BAD_REQUEST,
                "FORM4_INVOICE_TRANSFER_MISMATCH",
                " ".join(summary["warnings"]),
                import_file_id=import_file_id,
                invoice_amount=summary["invoice_amount"],
                transfer_amount=summary["transfer_amount"],
                difference_amount=summary["invoice_vs_transfer_diff"],
                difference_percentage=summary["invoice_vs_transfer_pct"],
                currency=summary["invoice_currency"],
            )
        raise fa_error(
            status.HTTP_400_BAD_REQUEST,
            "FORM4_VALUE_MISMATCH",
            " ".join(summary["warnings"]),
            import_file_id=import_file_id,
            form4_amount=summary["form4_amount"],
            form4_currency=summary["form4_currency"],
            invoice_amount=summary["invoice_amount"],
            transfer_amount=summary["transfer_amount"],
            currency=summary["invoice_currency"],
        )

    return summary

