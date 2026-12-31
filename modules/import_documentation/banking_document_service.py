"""
Banking Documents & Form 4 Workflow Service (Phase 3 - BP-015).
"""

import logging
from datetime import date, datetime, timezone, timedelta
from decimal import Decimal
from typing import Any, Dict, List, Optional, Set, Tuple
from sqlalchemy.orm import Session
from fastapi import HTTPException, status

logger = logging.getLogger(__name__)

from modules.freight_booking.model import ShipmentBooking
from modules.import_companies.model import ImportCompany
from modules.cargo_shipping.model import CargoShippingRecord
from modules.suppliers.model import Supplier
from modules.import_documentation.model import POPackingReconciliationSession, DraftBLReviewSession, ShipmentDocumentItem, BankingDocumentSession, AcidRegistrationSession, CertificateOfOriginReviewSession, InspectionCertificateReviewSession, InvoiceBLMatchSession


from modules.import_documentation.model import BankingDocumentSession
from modules.import_files.model import ImportFile
from modules.purchase_orders.model import PurchaseOrder, POLineItem
from modules.import_documentation.schemas import *
from modules.import_documentation.validators import (
    validate_no_duplicate_form4_session,
    validate_status,
)
import modules.import_documentation.repository as repo
from modules.common.system_messages import coded_text, msg, render_en
from modules.common.enum_codes import Placeholder, finalize_structured_values
from modules.common.file_tracking import set_file_tracking
from modules.common.errors import best_effort
from modules.common.validators import not_found, require_active
from modules.import_files.repository import codes_by_ids

from modules.import_documentation.doc_common import (
    SYSTEM_ACTOR,
    LABEL_IMPORT_FILE,
    LABEL_BANKING_DOC,
    LABEL_PURCHASE_ORDER,
    _actor,
    _bad_request,
    _conflict,
    _active_import_file,
    _get_active_import_file,
    _require_active_po,
    _validate_currency_code,
    _commit_follow_up,
    _lifecycle_follow_up,
    get_import_files_map,
)

def get_file_invoice_swift_comparison(
    db: Session,
    import_file_id: Optional[int],
    target_currency: Optional[str] = None,
    target_invoice_amount: Optional[float] = None,
) -> Optional[Dict[str, Any]]:
    """Single file-level comparison of final invoice total vs recorded SWIFT total (W1.1 / G-08, G-10, G-11)."""
    if not import_file_id:
        return None
    import re
    from modules.common.enum_codes import normalize_currency
    from modules.financial_approval.validators import compare_invoice_to_swift
    from modules.import_files.model import ImportFile
    from modules.financial_approval.model import PaymentRequestSession
    from modules.external_service_providers.model import ExternalServiceProvider

    imp = db.query(ImportFile).filter(ImportFile.import_file_id == import_file_id).first()
    if not imp:
        return None

    recon_session = (
        db.query(POPackingReconciliationSession)
        .filter(
            POPackingReconciliationSession.import_file_id == import_file_id,
            POPackingReconciliationSession.is_active == True,
        )
        .first()
    )

    invoice_amount = 0.0
    invoice_currency = "USD"
    if target_invoice_amount is not None:
        invoice_amount = float(target_invoice_amount or 0.0)
        invoice_currency = target_currency or (recon_session.currency if recon_session else None) or imp.estimated_cost_currency or "USD"
    elif recon_session is not None and (recon_session.total_invoice_amount or Decimal("0")) > 0:
        invoice_amount = float(recon_session.total_invoice_amount)
        invoice_currency = target_currency or recon_session.currency or "USD"
    else:
        if imp.invoices_data and isinstance(imp.invoices_data, list):
            for inv in imp.invoices_data:
                if isinstance(inv, dict):
                    invoice_amount += float(inv.get("amount", 0.0) or 0.0)
                    if inv.get("currency"):
                        invoice_currency = inv.get("currency")
        if invoice_amount == 0.0 and imp.estimated_cost:
            invoice_amount = float(imp.estimated_cost)
            invoice_currency = imp.estimated_cost_currency or "USD"
        if target_currency:
            invoice_currency = target_currency

    invoice_currency = normalize_currency(invoice_currency) or "USD"

    payments = (
        db.query(PaymentRequestSession)
        .filter(
            PaymentRequestSession.import_file_id == import_file_id,
            PaymentRequestSession.is_active == True,
        )
        .all()
    )

    total_transferred = 0.0
    total_net_received = 0.0
    total_supplier_deducted_fees = 0.0
    total_our_bank_commission_egp = 0.0
    swift_refs: List[str] = []
    exec_bank_id: Optional[int] = None
    exec_bank_name: Optional[str] = None
    currency_mismatch = False
    currencies_seen: Set[str] = set()
    fx_cache: Dict[str, Optional[float]] = {}

    for p in payments:
        # D03: Form 4 / bank coverage uses gross_transferred_amount (fallback swift_transferred_amount).
        gross_raw = getattr(p, "gross_transferred_amount", None)
        if gross_raw is None:
            gross_raw = p.swift_transferred_amount
        if gross_raw is None and p.status == "Paid":
            gross_raw = p.requested_amount
        if gross_raw is None:
            continue
        net_raw = getattr(p, "net_received_amount", None)
        if net_raw is None:
            net_raw = gross_raw
        if getattr(p, "our_bank_commission_egp", None):
            total_our_bank_commission_egp += float(p.our_bank_commission_egp or 0.0)
        swift_curr = normalize_currency(p.swift_transferred_currency or p.currency_code or invoice_currency)
        currencies_seen.add(swift_curr)
        rate_factor = 1.0
        if swift_curr != invoice_currency:
            if swift_curr not in fx_cache:
                rate = None
                if swift_curr == "EGP":
                    rate = 1.0 if invoice_currency == "EGP" else None
                if rate is None:
                    from modules.financial_approval.payment_request_service import _commercial_rate_to_egp
                    src_rate = _commercial_rate_to_egp(db, swift_curr)
                    dst_rate = _commercial_rate_to_egp(db, invoice_currency)
                    if src_rate and dst_rate:
                        rate = src_rate / dst_rate
                fx_cache[swift_curr] = rate
            rate = fx_cache[swift_curr]
            if rate is None:
                currency_mismatch = True
                continue
            rate_factor = rate
        total_transferred += float(gross_raw) * rate_factor
        if net_raw is not None:
            total_net_received += float(net_raw) * rate_factor
        deducted_fee = getattr(p, "supplier_deducted_fee_amount", None)
        if deducted_fee is not None:
            total_supplier_deducted_fees += float(deducted_fee) * rate_factor

        if p.swift_reference_no and p.swift_reference_no not in swift_refs:
            swift_refs.append(p.swift_reference_no)

        if not exec_bank_name and p.swift_reconciliation_notes:
            m = re.search(r"Executing bank in Egypt:\s*([^\(]+)", p.swift_reconciliation_notes, re.IGNORECASE)
            if m and m.group(1).strip():
                exec_bank_name = m.group(1).strip()

    if imp.swift_no and imp.swift_no not in swift_refs:
        swift_refs.append(imp.swift_no)

    if exec_bank_name:
        bank_p = (
            db.query(ExternalServiceProvider)
            .filter(
                ExternalServiceProvider.partner_type == "Bank",
                ExternalServiceProvider.partner_name.ilike(f"%{exec_bank_name}%"),
                ExternalServiceProvider.is_active == True,
            )
            .first()
        )
        if bank_p:
            exec_bank_id = bank_p.provider_id
            exec_bank_name = bank_p.partner_name

    has_swift_record = bool(swift_refs) or total_transferred > 0 or bool(currencies_seen)
    comparison = compare_invoice_to_swift(invoice_amount, total_transferred)
    if currency_mismatch:
        comparison["is_covered"] = False

    final_invoice_approved = bool(
        recon_session is not None
        and (
            recon_session.is_safe_for_certification
            or recon_session.overall_status in _FINAL_INVOICE_APPROVED_STATUSES
            or recon_session.swift_exception_approver
        )
    )
    exception_approved = bool(
        recon_session is not None
        and recon_session.swift_exception_approver
        and recon_session.swift_exception_reason
        and recon_session.swift_exception_date
    )

    return {
        "import_file_id": import_file_id,
        "invoice_amount": round(invoice_amount, 2),
        "currency": invoice_currency,
        "total_swift_transferred_amount": round(total_transferred, 2),
        "total_swift_gross_amount": round(total_transferred, 2),
        "total_swift_net_received_amount": round(total_net_received, 2),
        "total_supplier_deducted_fee_amount": round(total_supplier_deducted_fees, 2),
        "total_our_bank_commission_egp": round(total_our_bank_commission_egp, 2),
        "has_swift_record": has_swift_record,
        "currency_mismatch": currency_mismatch,
        "swift_currencies": sorted(currencies_seen),
        "swift_references": swift_refs,
        "executing_bank_id": exec_bank_id,
        "executing_bank_name": exec_bank_name,
        "final_invoice_approved": final_invoice_approved,
        "exception_approved": exception_approved,
        "exception_approver": recon_session.swift_exception_approver if recon_session else None,
        "exception_reason": recon_session.swift_exception_reason if recon_session else None,
        "exception_date": recon_session.swift_exception_date if recon_session else None,
        "comparison": comparison,
    }


_FINAL_INVOICE_APPROVED_STATUSES = frozenset({"MATCHED", "APPROVED", "CERTIFIED", "PASS", "CONFORMING", "FULLY_MATCHED"})


def get_swift_coverage_for_file(
    db: Session,
    import_file_id: Optional[int],
    target_currency: Optional[str] = None,
    target_invoice_amount: Optional[float] = None,
    form4_amount: Optional[float] = None,
    form4_currency: Optional[str] = None,
) -> Optional[Any]:
    data = get_file_invoice_swift_comparison(
        db,
        import_file_id,
        target_currency=target_currency,
        target_invoice_amount=target_invoice_amount,
    )
    if data is None:
        return None
    from decimal import Decimal
    from modules.common.enum_codes import normalize_currency
    from modules.financial_approval.validators import _to_money_decimal
    from modules.import_documentation.schemas import SwiftCoverageSummary

    cmp = data["comparison"]
    form4_matches_invoice: Optional[bool] = None
    form4_matches_swift: Optional[bool] = None
    if form4_amount is not None:
        f4_dec = _to_money_decimal(form4_amount)
        f4_curr = normalize_currency(form4_currency or data["currency"])
        inv_dec = _to_money_decimal(data["invoice_amount"])
        sw_dec = _to_money_decimal(data["total_swift_transferred_amount"])
        same_ccy = f4_curr == data["currency"]
        if inv_dec > Decimal("0.00"):
            form4_matches_invoice = same_ccy and (f4_dec == inv_dec)
        if data["has_swift_record"] and not data["currency_mismatch"]:
            form4_matches_swift = same_ccy and (f4_dec == sw_dec)

    return SwiftCoverageSummary(
        invoice_amount=data["invoice_amount"],
        invoice_currency=data["currency"],
        total_swift_transferred_amount=data["total_swift_transferred_amount"],
        total_swift_gross_amount=data.get("total_swift_gross_amount", data["total_swift_transferred_amount"]),
        total_swift_net_received_amount=data.get("total_swift_net_received_amount", data["total_swift_transferred_amount"]),
        total_our_bank_commission_egp=data.get("total_our_bank_commission_egp", 0.0),
        coverage_percent=round((data["total_swift_transferred_amount"] / data["invoice_amount"]) * 100, 2)
        if data["invoice_amount"] > 0 else (100.0 if data["total_swift_transferred_amount"] > 0 else 0.0),
        is_fully_covered=bool(cmp["is_covered"] and not data["currency_mismatch"]),
        executing_bank_id=data["executing_bank_id"],
        executing_bank_name=data["executing_bank_name"],
        swift_references=data["swift_references"],
        swift_currencies=data["swift_currencies"],
        has_swift_record=data["has_swift_record"],
        difference_amount=cmp["difference_amount"],
        difference_percentage=cmp["difference_percentage"],
        variance_status=cmp["variance_status"],
        has_difference=cmp["has_difference"],
        exceeds_swift=cmp["exceeds_swift"],
        currency_mismatch=data["currency_mismatch"],
        requires_exception=bool(data["has_swift_record"] and (cmp["has_difference"] or data["currency_mismatch"])),
        exception_approved=data["exception_approved"],
        exception_approver=data["exception_approver"],
        exception_reason=data["exception_reason"],
        exception_date=data["exception_date"],
        final_invoice_approved=data["final_invoice_approved"],
        form4_matches_invoice=form4_matches_invoice,
        form4_matches_swift=form4_matches_swift,
    )


def validate_final_invoice_swift_approval(
    db: Session,
    import_file_id: int,
    final_invoice_total: float,
    currency: str,
    actor: str,
    exception_reason: Optional[str] = None,
    can_approve_exception: bool = False,
) -> Dict[str, Any]:
    """Enforces final_invoice_total <= swift_total with zero tolerance; any difference needs an approved exception."""
    from modules.common.enum_codes import normalize_currency
    from modules.financial_approval.validators import compare_invoice_to_swift, fa_error

    target_currency = normalize_currency(currency) if currency else None
    data = get_file_invoice_swift_comparison(
        db,
        import_file_id,
        target_currency=target_currency,
        target_invoice_amount=final_invoice_total,
    )
    if data is None:
        return {"has_swift_record": False, "comparison": compare_invoice_to_swift(final_invoice_total, 0)}

    cmp = data["comparison"]
    if not data["has_swift_record"]:
        return data

    effective_currency = data["currency"]
    already_approved = exception_approved_on_session(
        db,
        import_file_id,
        current_difference=None if data["currency_mismatch"] else cmp["difference_amount"],
    )

    if data["currency_mismatch"] and not already_approved:
        if not (exception_reason and exception_reason.strip()):
            raise fa_error(
                status.HTTP_400_BAD_REQUEST,
                "DOC_FINAL_INVOICE_CURRENCY_MISMATCH",
                f"عملة الفاتورة النهائية ({effective_currency}) لا تطابق عملة التحويل البنكي ({', '.join(data['swift_currencies'])})، ولا يوجد سعر صرف مسجل للمقارنة. يجب اعتماد استثناء بمختص.",
                invoice_currency=effective_currency,
                swift_currency=", ".join(data["swift_currencies"]),
                import_file_id=import_file_id,
            )
        if not can_approve_exception:
            raise fa_error(
                status.HTTP_403_FORBIDDEN,
                "DOC_FINAL_INVOICE_SWIFT_EXCEPTION_FORBIDDEN",
                "صلاحية 'import_documentation.approve' مطلوبة لاعتماد استثناء فرق الفاتورة النهائية عن السويفت.",
                import_file_id=import_file_id,
            )
        return data

    if cmp["has_difference"] and not already_approved:
        if not (exception_reason and exception_reason.strip()):
            raise fa_error(
                status.HTTP_400_BAD_REQUEST,
                "DOC_FINAL_INVOICE_SWIFT_EXCEPTION_REQUIRED",
                f"تعذر اعتماد الفاتورة النهائية: قيمة الفاتورة ({cmp['invoice_amount']:.2f} {effective_currency}) تختلف عن إجمالي السويفت ({cmp['swift_amount']:.2f} {effective_currency}) بفرق {cmp['difference_amount']:.2f} ({cmp['difference_percentage']:.2f}%). يجب اعتماد استثناء بمختص مع ذكر السبب.",
                invoice_amount=cmp["invoice_amount"],
                swift_amount=cmp["swift_amount"],
                difference_amount=cmp["difference_amount"],
                difference_percentage=cmp["difference_percentage"],
                variance_status=cmp["variance_status"],
                currency=effective_currency,
                import_file_id=import_file_id,
            )
        if not can_approve_exception:
            raise fa_error(
                status.HTTP_403_FORBIDDEN,
                "DOC_FINAL_INVOICE_SWIFT_EXCEPTION_FORBIDDEN",
                "صلاحية 'import_documentation.approve' مطلوبة لاعتماد استثناء فرق الفاتورة النهائية عن السويفت.",
                import_file_id=import_file_id,
            )

    return data


def exception_approved_on_session(
    db: Session,
    import_file_id: int,
    current_difference: Optional[float] = None,
) -> bool:
    session = (
        db.query(POPackingReconciliationSession)
        .filter(
            POPackingReconciliationSession.import_file_id == import_file_id,
            POPackingReconciliationSession.is_active == True,
        )
        .first()
    )
    if not (
        session is not None
        and session.swift_exception_approver
        and session.swift_exception_reason
        and session.swift_exception_date
    ):
        return False
    if current_difference is not None and session.swift_difference_amount is not None:
        if abs(float(session.swift_difference_amount) - float(current_difference)) >= 0.01:
            return False
    return True


def approve_final_invoice_swift_exception_service(
    db: Session,
    session_id: int,
    reason: str,
    actor: str,
):
    from modules.import_documentation.po_reconciliation_service import enrich_po_reconciliation_session_response
    from modules.supplier_refunds.service import sync_supplier_refund_for_file

    session = repo.get_po_reconciliation_session_by_id(db, session_id)
    if not session:
        raise not_found("جلسة مطابقة أمر الشراء", session_id)

    clean_reason = (reason or "").strip()
    if len(clean_reason) < 5:
        raise _bad_request("يجب إدخال سبب واضح لاعتماد استثناء فرق السويفت (5 أحرف على الأقل).")

    data = get_file_invoice_swift_comparison(
        db,
        session.import_file_id,
        target_currency=session.currency,
        target_invoice_amount=session.total_invoice_amount,
    )
    if data and data.get("has_swift_record"):
        cmp = data["comparison"]
        session.swift_total_at_approval = Decimal(str(cmp["swift_amount"]))
        session.swift_difference_amount = Decimal(str(cmp["difference_amount"]))
        session.swift_difference_pct = Decimal(str(cmp["difference_percentage"]))

    session.swift_exception_approver = actor
    session.swift_exception_reason = clean_reason
    session.swift_exception_date = date.today()
    session.updated_by = actor
    session.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(session)

    if data and data.get("has_swift_record"):
        best_effort(
            db,
            sync_supplier_refund_for_file,
            "Sync supplier refund after SWIFT exception approval",
            db,
            session.import_file_id,
            actor,
        )

    return enrich_po_reconciliation_session_response(db, session)



def enrich_banking_response(db: Session, item: BankingDocumentSession, import_file: Optional[Any] = None):
    import_file_code = None
    importer_name = None
    supplier_name = None
    po_number = None

    if item.import_file_id:
        imp = import_file if import_file is not None else get_import_files_map(db, [item.import_file_id]).get(item.import_file_id)
        if imp:
            import_file_code = imp.import_file_code or imp.custom_file_number
            importer_name = imp.company_name
            supplier_name = imp.supplier_name
            po_number = imp.po_number

    swift_cov = get_swift_coverage_for_file(
        db,
        item.import_file_id,
        form4_amount=item.amount,
        form4_currency=item.currency_code,
    )

    blockers: List[str] = []
    if (item.tax_coding_sheet_status or "NOT_STARTED") != "UPLOADED_BY_ACCOUNTANT":
        blockers.append("شيت التكويد الضريبي لم يتم رفعه وتكويده على منصة نافذة بواسطة محاسب الشركة بعد.")
    if not item.items_pulled_verified:
        blockers.append("لم يقم المستخلص الجمركي بسحب الأصناف على نافذة للتحقق من نجاح التكويد.")
    if (item.nafeza_bank_link_status or "PENDING") != "LINKED_TO_BANK":
        blockers.append("لم يتم ربط الشحنة على البنك في منصة نافذة بواسطة المستخلص الجمركي.")
    if not item.is_bank_matching_swift:
        blockers.append("البنك المربوط عليه في نافذة لا يطابق البنك المنفذ لسويفت التحويل.")
    if swift_cov is not None and swift_cov.has_swift_record:
        if swift_cov.currency_mismatch and not swift_cov.exception_approved:
            blockers.append("عملة الفاتورة النهائية لا تطابق عملة السويفت ولا يوجد سعر صرف مسجل للمقارنة.")
        elif not swift_cov.is_fully_covered and not swift_cov.exception_approved:
            blockers.append(
                f"قيمة الفاتورة النهائية ({swift_cov.invoice_amount:.2f} {swift_cov.invoice_currency}) تتجاوز إجمالي السويفت ({swift_cov.total_swift_transferred_amount:.2f} {swift_cov.invoice_currency}) بمقدار {abs(swift_cov.difference_amount):.2f} ({swift_cov.difference_percentage:.2f}%)."
            )
        elif swift_cov.has_difference and not swift_cov.exception_approved:
            blockers.append(
                f"يوجد فرق غير معتمد بين الفاتورة النهائية وسويفت التحويل بمقدار {swift_cov.difference_amount:.2f} {swift_cov.invoice_currency} ({swift_cov.difference_percentage:.2f}%)؛ يجب اعتماد استثناء بمختص قبل المتابعة."
            )
        if swift_cov.form4_matches_invoice is False:
            blockers.append(
                f"قيمة استمارة 4 ({float(item.amount or 0.0):.2f} {item.currency_code}) لا تطابق قيمة الفاتورة النهائية ({swift_cov.invoice_amount:.2f} {swift_cov.invoice_currency})."
            )
        elif (
            swift_cov.form4_matches_swift is False
            and not swift_cov.has_difference
            and not swift_cov.currency_mismatch
        ):
            blockers.append(
                f"قيمة استمارة 4 ({float(item.amount or 0.0):.2f} {item.currency_code}) لا تطابق قيمة التحويل البنكي ({swift_cov.total_swift_transferred_amount:.2f} {swift_cov.invoice_currency})."
            )

    can_submit = len(blockers) == 0

    from modules.import_documentation.schemas import BankingDocumentResponse
    res = BankingDocumentResponse.model_validate(item)
    res.import_file_code = import_file_code
    res.importer_name = importer_name
    res.supplier_name = supplier_name
    res.po_number = po_number
    res.swift_coverage = swift_cov
    res.can_submit_form4 = can_submit
    res.blockers = blockers

    # WP-2D: Form 4 sequence rule and read-only timeline
    from modules.bank_form4.sequence_rules import build_form4_timeline
    timeline_data = build_form4_timeline(db, item.import_file_id, banking_doc=item)
    object.__setattr__(res, "timeline", timeline_data)
    object.__setattr__(res, "sequence_findings", timeline_data.get("findings", []))
    return res



def _handle_banking_document_verification_workflow(
    db: Session,
    db_item: BankingDocumentSession,
    previous_status: Optional[str] = None,
    previous_ref: Optional[str] = None,
) -> None:
    """
    Central business engine workflow triggered whenever a Banking Document
    (Form 4 / Form 9 / Letter of Credit L/C) is linked, updated, or received (DC-03 / BP-015):
    1. Synchronizes document reference, request date, received date, and execution days into linked ImportFile.
    2. If the document is approved/received/issued (has a non-pending reference number),
       advances ImportFile lifecycle from STEP_12 to STEP_13 (Customs Declaration 46).
    3. Auto-completes prior pending SmartTasks for Form 4 / LC bank approvals.
    4. Dispatches new SmartTask for Customs Broker / Specialist to prepare Customs Declaration 46 (CS-03 / STEP_13).
    5. Emits SystemNotification for CUSTOMS_BROKER & FINANCIAL_CONTROLLER & ALL.

    Runs after the document commit: every step is a best-effort follow-up that commits its own work (DOC-11).
    BE03-T09: Follow-ups 2-5 only fire on transition into the issued state (was not issued before, or reference number changed).
    """
    if not db_item.import_file_id:
        return

    ref_num = (db_item.doc_reference_number or "").strip()
    is_valid_ref = bool(ref_num and ref_num.upper() != "PENDING")

    imp = _get_active_import_file(db, db_item.import_file_id)
    if not imp:
        return
    file_id = imp.import_file_id
    doc_type = db_item.doc_type
    bank_name = db_item.bank_name
    bank_doc_id = db_item.bank_doc_id

    # 1. Synchronize to ImportFile
    def _sync_file() -> None:
        if db_item.request_date:
            imp.form4_request_date = db_item.request_date
        if is_valid_ref:
            imp.form4_no = ref_num
        if db_item.received_date:
            imp.form4_received_date = db_item.received_date
            imp.form4_execution_days = db_item.execution_days

    _commit_follow_up(db, _sync_file, "Banking document import file sync")

    # Only advance lifecycle and dispatch next tasks if it's verified / received / approved by bank
    if not (is_valid_ref and db_item.status in ["Received", "Approved by Bank", "Form Issued", "Verified", "Endorsed"]):
        return

    # BE03-T09: Only fire lifecycle advance, smart tasks, and notifications on transition into issued state
    prev_ref = (previous_ref or "").strip()
    prev_is_valid_ref = bool(prev_ref and prev_ref.upper() != "PENDING")
    prev_was_issued = prev_is_valid_ref and (previous_status in ["Received", "Approved by Bank", "Form Issued", "Verified", "Endorsed"])
    if prev_was_issued and prev_ref == ref_num:
        return

    imp = _get_active_import_file(db, file_id)
    if not imp:
        return
    file_code = imp.import_file_code or imp.custom_file_number or f"IMP-{imp.import_file_id}"

    # 2. Advance lifecycle from STEP_12 to STEP_13
    _lifecycle_follow_up(
        db, "Lifecycle advance STEP_12->STEP_13",
        completed_step_code="STEP_12",
        import_file_id=file_id,
        target_step_codes=["STEP_13"],
        auto_complete_prior=True,
        assigned_user="Customs Broker",
        notes_msg=msg(
            "DOC_BANK_DOCUMENT_RECORDED",
            doc_type=doc_type,
            reference_no=ref_num,
            import_file_code=file_code,
        ),
        next_action_msg=msg("NA_CS_REGISTER_DECLARATION_46"),
        source_module="Banking Documents Engine",
        min_progress_percent=65.0,
    )

    # 3. Auto-complete prior pending SmartTasks for Banking Document / Form 4
    def _complete_prior_tasks() -> None:
        from modules.smart_tasks.model import SmartTask
        pending_tasks = (
            db.query(SmartTask)
            .filter(
                SmartTask.import_file_id == file_id,
                SmartTask.status.in_(["Pending", "In Progress"]),
            )
            .all()
        )
        for t in pending_tasks:
            combined_text = (t.title or "") + " " + (t.description or "") + " " + (t.reminder_type or "")
            if any(k in combined_text for k in ["نموذج 4", "اعتماد", "Form 4", "L/C", "STEP_12", "مستند بنكي", "المصادقة البنكية"]):
                t.status = "Completed"
                t.completion_notes = f"{doc_type} no. {ref_num} received and approved via {bank_name}."

    _commit_follow_up(db, _complete_prior_tasks, "Complete prior banking smart tasks")

    # 4. Dispatch new SmartTask for Customs Broker / Specialist (CS-03 / STEP_13)
    def _create_declaration_task() -> None:
        from modules.smart_tasks.model import SmartTask
        from modules.smart_tasks.repository import create_task as create_smart_task
        from modules.smart_tasks.schemas import SmartTaskCreate

        decl_task_msg = msg(
            "DOC_TASK_DECLARATION_46",
            import_file_code=file_code,
            doc_type=doc_type,
            reference_no=ref_num,
            bank_name=bank_name,
        )

        # BE03-T09: Skip if an active non-completed task already exists for this file and message
        existing_task = (
            db.query(SmartTask)
            .filter(
                SmartTask.import_file_id == file_id,
                SmartTask.msg_code == decl_task_msg.code,
                SmartTask.is_active == True,
                SmartTask.status.in_(["Pending", "In Progress"]),
            )
            .first()
        )
        if existing_task:
            return

        task_title = render_en(decl_task_msg.code, decl_task_msg.params, "title")
        task_desc = render_en(decl_task_msg.code, decl_task_msg.params, "body")
        decl_due = date.today() + timedelta(days=2)
        task_schema = SmartTaskCreate(
            title=task_title,
            description=task_desc,
            task_type="System Generated",
            import_file_id=file_id,
            import_file_code=file_code,
            phase_name="Phase 5: Port Operations & Clearance",
            assigned_user="Customs Broker",
            priority="High",
            reminder_type="Customs Declaration 46",
            due_date=str(decl_due),
            status="Pending",
            notes=f"ACTION:DECLARATION_46 | File: {file_code} | BankDoc: {ref_num}",
        )
        create_smart_task(
            db, task_schema, created_by="Banking Documents Engine",
            msg_code=decl_task_msg.code, msg_params=decl_task_msg.params, commit=False,
        )

    _commit_follow_up(db, _create_declaration_task, "Create Customs Declaration 46 smart task")

    # 5. Emit SystemNotification
    def _notify() -> None:
        from modules.notifications.model import SystemNotification
        bank_msg = msg(
            "DOC_BANK_DOCUMENT_RECORDED",
            doc_type=doc_type,
            reference_no=ref_num,
            bank_name=bank_name,
            import_file_code=file_code,
        )
        db.add(SystemNotification(
            title=render_en(bank_msg.code, bank_msg.params, "title"),
            message=render_en(bank_msg.code, bank_msg.params, "body"),
            msg_code=bank_msg.code,
            msg_params=bank_msg.params,
            severity="INFO",
            category="BANKING_DOCUMENT_VERIFICATION",
            entity_type="BankingDocumentSession",
            entity_id=bank_doc_id,
            target_role="CUSTOMS_BROKER",
        ))

    _commit_follow_up(db, _notify, "Banking system notification")


def create_banking_document_service(
    db: Session,
    schema: BankingDocumentCreate,
    user: Optional[str] = None,
    actor: Optional[Any] = None,
):
    if schema.import_file_id is not None:
        _active_import_file(db, schema.import_file_id)
    _require_active_po(db, schema.po_id)
    _validate_currency_code(db, schema.currency_code)
    if schema.doc_type == "Form 4":
        validate_no_duplicate_form4_session(db, schema.import_file_id)

    # Auto-resolve SWIFT executing bank if not explicitly provided
    if schema.import_file_id and (not schema.swift_executing_bank_name or not schema.swift_reference_no):
        swift_cov = get_swift_coverage_for_file(db, schema.import_file_id)
        if swift_cov:
            if not schema.swift_executing_bank_name and swift_cov.executing_bank_name:
                schema.swift_executing_bank_id = swift_cov.executing_bank_id
                schema.swift_executing_bank_name = swift_cov.executing_bank_name
            if not schema.swift_reference_no and swift_cov.swift_references:
                schema.swift_reference_no = swift_cov.swift_references[0]
            if (not schema.bank_id or schema.bank_name in ["", "PENDING"]) and swift_cov.executing_bank_name:
                schema.bank_id = swift_cov.executing_bank_id
                schema.bank_name = swift_cov.executing_bank_name

    # R1/R2: Creating a Form 4 banking document directly in Submitted/Received state must pass gates.
    ref_num = (schema.doc_reference_number or "PENDING").strip()
    requested_status = (getattr(schema, "status", None) or "").strip()
    will_be_received = bool(schema.received_date is not None or (ref_num and ref_num.upper() != "PENDING"))
    will_be_submitted_or_later = will_be_received or requested_status in {
        "Submitted to Bank",
        "Approved by Bank",
        "Form Issued",
        "Received",
        "Verified",
        "Endorsed",
    }
    if schema.doc_type == "Form 4" and schema.import_file_id is not None and will_be_submitted_or_later:
        from modules.bank_form4.attestation_service import validate_pre_send_attestation_for_send
        from modules.bank_form4.bank_package_service import enforce_bank_package_for_form4_advance

        # D17: enforce pre-send attestation BEFORE staging any AuditLog override or ORM mutation.
        validate_pre_send_attestation_for_send(
            db,
            schema.import_file_id,
            actor_username=(user or "system"),
        )

        enforce_bank_package_for_form4_advance(
            db,
            import_file_id=schema.import_file_id,
            target_status="Received" if will_be_received else requested_status,
            actor=actor,
            user=user,
            override_exception=bool(getattr(schema, "override_exception", False)),
            exception_reason=getattr(schema, "exception_reason", None),
            notes=schema.notes,
            strict_always=True,
            commit_override=False,
        )

    try:
        item = repo.create_banking_document(db, schema, user=user)
    except Exception:
        db.rollback()
        raise

    # Dispatch initial SmartTask for Broker to pull Tax Coding Sheet
    if item.import_file_id and item.tax_coding_sheet_status == "NOT_STARTED":
        def _dispatch_pull_task():
            from modules.smart_tasks.repository import create_task as create_smart_task
            from modules.smart_tasks.schemas import SmartTaskCreate
            from modules.import_files.model import ImportFile
            imp = db.query(ImportFile).filter(ImportFile.import_file_id == item.import_file_id).first()
            f_code = imp.import_file_code if imp else f"IMP-{item.import_file_id}"
            pull_msg = msg("DOC_TASK_TAX_CODING_PULL", import_file_code=f_code)
            task_schema = SmartTaskCreate(
                title=render_en(pull_msg.code, pull_msg.params, "title"),
                description=render_en(pull_msg.code, pull_msg.params, "body"),
                task_type="System Generated",
                import_file_id=item.import_file_id,
                import_file_code=f_code,
                phase_name="Phase 4: Digital & Banking",
                assigned_user="Customs Broker",
                priority="High",
                reminder_type="Tax Coding Sheet",
                due_date=str(date.today() + timedelta(days=2)),
                status="Pending",
                notes=f"ACTION:TAX_CODING_PULL | BankDoc: {item.bank_doc_code}",
            )
            create_smart_task(
                db, task_schema, created_by="Banking Documents Engine",
                msg_code=pull_msg.code, msg_params=pull_msg.params, commit=False,
            )

        _commit_follow_up(db, _dispatch_pull_task, "Dispatch tax coding sheet pull task")

    # Sync and trigger workflow
    _handle_banking_document_verification_workflow(db, item, previous_status=None, previous_ref=None)

    return enrich_banking_response(db, item)


def _get_banking_document_or_404(db: Session, bank_doc_id: int) -> BankingDocumentSession:
    item = repo.get_banking_document_by_id(db, bank_doc_id)
    if not item:
        raise not_found(LABEL_BANKING_DOC, bank_doc_id)
    return item


def update_banking_document_service(
    db: Session,
    bank_doc_id: int,
    schema: BankingDocumentUpdate,
    user: Optional[str] = None,
    actor: Optional[Any] = None,
):
    from modules.common.record_version import check_version_conflict, verify_and_bump_version_or_409
    validate_status("banking", schema.status)
    item = _get_banking_document_or_404(db, bank_doc_id)
    check_version_conflict(item, schema.version, table_name="banking_document_sessions")

    if schema.currency_code is not None:
        _validate_currency_code(db, schema.currency_code)

    if schema.import_file_id is not None:
        _active_import_file(db, schema.import_file_id)
        validate_no_duplicate_form4_session(db, schema.import_file_id, current_doc_id=bank_doc_id)
    if getattr(schema, "po_id", None) is not None:
        _require_active_po(db, schema.po_id)

    if schema.status in ["Approved by Bank", "Form Issued", "Received", "Verified", "Endorsed"]:
        enriched = enrich_banking_response(db, item)
        if enriched.swift_coverage is not None and enriched.swift_coverage.has_swift_record:
            blocking_swift = [
                b for b in enriched.blockers
                if "السويفت" in b or "الفاتورة النهائية" in b
            ]
            if blocking_swift:
                raise _bad_request(" ".join(blocking_swift))

    effective_doc_type = schema.doc_type or item.doc_type
    effective_file_id = schema.import_file_id if schema.import_file_id is not None else item.import_file_id
    sent_fields = schema.model_dump(exclude_unset=True)
    # Mirror repo.update_banking_document: explicit null on a NOT NULL column is ignored,
    # keeping the existing value on the session record.
    effective_received_date = sent_fields.get("received_date", item.received_date)
    raw_req_date = sent_fields.get("request_date", item.request_date)
    effective_request_date = item.request_date if raw_req_date is None else raw_req_date
    raw_ref_num = sent_fields.get("doc_reference_number", item.doc_reference_number)
    effective_ref_num = item.doc_reference_number if raw_ref_num is None else raw_ref_num
    raw_status = sent_fields.get("status", item.status)
    effective_status = item.status if raw_status is None else raw_status
    # Match repo.update_banking_document's auto-flip to "Received" BEFORE running gates.
    if (
        effective_received_date
        and effective_request_date
        and effective_ref_num
        and str(effective_ref_num).strip()
        and str(effective_ref_num).strip().upper() != "PENDING"
    ):
        effective_status = "Received"

    _advancing_banking_statuses = {
        "Submitted to Bank",
        "Approved by Bank",
        "Form Issued",
        "Received",
        "Verified",
        "Endorsed",
    }
    if (
        effective_doc_type == "Form 4"
        and effective_file_id
        and effective_status in _advancing_banking_statuses
    ):
        from modules.bank_form4.bank_package_service import enforce_bank_package_for_form4_advance

        already_received_or_approved = (item.status or "").strip() in {
            "Approved by Bank",
            "Form Issued",
            "Received",
            "Verified",
            "Endorsed",
        }
        # Batch 3 Stage 2 (PR-3B / D17): enforce pre-send attestation when transitioning Form 4
        # into bank submission or receipt (strictly when form4_classification_enforced=True).
        # Runs before any ORM mutation or AuditLog override staging.
        already_submitted_or_later = (item.status or "").strip() in _advancing_banking_statuses
        if not already_submitted_or_later:
            from modules.bank_form4.attestation_service import validate_pre_send_attestation_for_send

            validate_pre_send_attestation_for_send(
                db,
                effective_file_id,
                actor_username=(user or "system"),
            )

        enforce_bank_package_for_form4_advance(
            db,
            import_file_id=effective_file_id,
            target_status=effective_status,
            actor=actor,
            user=user,
            override_exception=bool(getattr(schema, "override_exception", False)),
            exception_reason=getattr(schema, "exception_reason", None),
            notes=schema.notes,
            strict_always=True,
            already_advanced=already_received_or_approved,
            commit_override=False,
        )

    prev_status = item.status
    prev_ref = item.doc_reference_number
    try:
        verify_and_bump_version_or_409(item, schema.version, table_name="banking_document_sessions", db=db)
        updated = repo.update_banking_document(db, item, schema, user=user)
    except Exception:
        db.rollback()
        raise

    # Sync and trigger workflow
    _handle_banking_document_verification_workflow(db, updated, previous_status=prev_status, previous_ref=prev_ref)

    return enrich_banking_response(db, updated)


def receive_banking_document_service(
    db: Session, bank_doc_id: int, form4_number: str, received_date: date, notes: str | None = None,
    user: Optional[str] = None,
    actor: Optional[Any] = None,
    override_exception: bool = False,
    exception_reason: Optional[str] = None,
    expected_version: Optional[int] = None,
):
    from modules.common.record_version import check_version_conflict, verify_and_bump_version_or_409
    item = _get_banking_document_or_404(db, bank_doc_id)
    check_version_conflict(item, expected_version, table_name="banking_document_sessions")

    enriched = enrich_banking_response(db, item)
    if enriched.swift_coverage is not None and enriched.swift_coverage.has_swift_record:
        blocking_swift = [
            b for b in enriched.blockers
            if "السويفت" in b or "الفاتورة النهائية" in b
        ]
        if blocking_swift:
            raise _bad_request(" ".join(blocking_swift))

    prev_status = item.status
    prev_ref = item.doc_reference_number

    req_date = item.request_date or item.issue_date
    if req_date and received_date < req_date:
        raise _bad_request(
            f"تاريخ الاستلام ({received_date}) لا يمكن أن يكون قبل تاريخ الطلب ({req_date})."
        )

    if item.doc_type == "Form 4" and item.import_file_id:
        from modules.bank_form4.bank_package_service import enforce_bank_package_for_form4_advance

        already_received_or_approved = (item.status or "").strip() in {
            "Approved by Bank",
            "Form Issued",
            "Received",
            "Verified",
            "Endorsed",
        }
        # D17: enforce pre-send attestation BEFORE staging any AuditLog override or ORM mutation.
        if not already_received_or_approved:
            from modules.bank_form4.attestation_service import validate_pre_send_attestation_for_send

            validate_pre_send_attestation_for_send(
                db,
                item.import_file_id,
                actor_username=(user or "system"),
            )
        enforce_bank_package_for_form4_advance(
            db,
            import_file_id=item.import_file_id,
            target_status="Received",
            actor=actor,
            user=user,
            override_exception=override_exception,
            exception_reason=exception_reason,
            notes=notes,
            strict_always=True,
            already_advanced=already_received_or_approved,
            commit_override=False,
        )

    exec_days = max(0, (received_date - (req_date or date.today())).days)

    verify_and_bump_version_or_409(item, expected_version, table_name="banking_document_sessions", db=db)
    item.doc_reference_number = form4_number.strip()
    item.received_date = received_date
    item.execution_days = exec_days
    item.status = "Received"
    if notes:
        item.notes = f"{item.notes}\n{notes}" if item.notes else notes

    item.updated_at = datetime.now(timezone.utc)
    if user is not None:
        item.updated_by = user
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(item)

    # Sync and trigger workflow
    _handle_banking_document_verification_workflow(db, item, previous_status=prev_status, previous_ref=prev_ref)

    # WP-2D: Sequence validation check (Form 4 before final docs approval warning)
    from modules.bank_form4.sequence_rules import build_form4_timeline
    timeline_eval = build_form4_timeline(
        db,
        item.import_file_id,
        banking_doc=item,
        form4_issue_date=received_date,
    )
    if timeline_eval.get("findings"):
        for f in timeline_eval["findings"]:
            logger.warning("Bank Form 4 sequence anomaly: %s", f.get("message_en"))

    return enrich_banking_response(db, item)


def get_banking_document_timeline_service(
    db: Session, bank_doc_id: int
) -> Dict[str, Any]:
    """Retrieve read-only milestone timeline and sequence validation for a banking document."""
    item = _get_banking_document_or_404(db, bank_doc_id)
    from modules.bank_form4.sequence_rules import build_form4_timeline
    return build_form4_timeline(db, item.import_file_id, banking_doc=item)



def delete_banking_document_service(
    db: Session, bank_doc_id: int, user: Optional[str] = None, expected_version: Optional[int] = None
):
    from modules.common.record_version import verify_and_bump_version_or_409
    item = _get_banking_document_or_404(db, bank_doc_id)
    verify_and_bump_version_or_409(item, expected_version, table_name="banking_document_sessions", db=db)
    repo.delete_banking_document(db, item)
    db.commit()
    return {"status": "success", "message": f"Banking Document {bank_doc_id} deleted"}


def list_banking_documents_service(
    db: Session,
    import_file_id: Optional[int] = None,
    skip: int = 0,
    limit: Optional[int] = None,
    return_total: bool = False,
) -> Union[List[Any], Tuple[List[Any], int]]:
    """Banking documents with import file details, one bulk file query (DOC-17 / DOC-24)."""
    res = repo.get_all_banking_documents(
        db, import_file_id=import_file_id, skip=skip, limit=limit, return_total=return_total
    )
    if return_total:
        items, total = res
    else:
        items, total = res, len(res)

    import_files_map = get_import_files_map(db, [item.import_file_id for item in items])
    enriched = [enrich_banking_response(db, item, import_file=import_files_map.get(item.import_file_id)) for item in items]
    return (enriched, total) if return_total else enriched


def get_banking_document_service(db: Session, bank_doc_id: int):
    return enrich_banking_response(db, _get_banking_document_or_404(db, bank_doc_id))


def record_tax_coding_sheet_pull_service(
    db: Session, bank_doc_id: int, schema: Any, user: Optional[str] = None
):
    from modules.common.record_version import verify_and_bump_version_or_409
    item = _get_banking_document_or_404(db, bank_doc_id)
    verify_and_bump_version_or_409(item, getattr(schema, "version", None), table_name="banking_document_sessions", db=db)
    item.tax_coding_sheet_status = "PULLED_BY_BROKER"
    item.tax_coding_pulled_date = schema.pulled_date
    if schema.broker_id:
        item.tax_coding_broker_id = schema.broker_id
    if schema.broker_name:
        item.tax_coding_broker_name = schema.broker_name
    if schema.file_url:
        item.tax_coding_sheet_file_url = schema.file_url
    if schema.notes:
        item.notes = f"{item.notes}\n[Tax coding sheet] Broker pull: {schema.notes}" if item.notes else f"[Tax coding sheet] Broker pull: {schema.notes}"

    item.updated_at = datetime.now(timezone.utc)
    if user is not None:
        item.updated_by = user
    db.commit()
    db.refresh(item)

    # Smart Tasks: close broker pull task, dispatch accountant upload task
    def _handle_pull_tasks():
        from modules.smart_tasks.model import SmartTask
        from modules.smart_tasks.repository import create_task as create_smart_task
        from modules.smart_tasks.schemas import SmartTaskCreate
        from modules.import_files.model import ImportFile

        f_id = item.import_file_id
        imp = db.query(ImportFile).filter(ImportFile.import_file_id == f_id).first() if f_id else None
        f_code = imp.import_file_code if imp else f"IMP-{f_id}"

        # Close pending broker pull tasks
        pending = (
            db.query(SmartTask)
            .filter(
                SmartTask.import_file_id == f_id,
                SmartTask.status.in_(["Pending", "In Progress"]),
            )
            .all()
        )
        for t in pending:
            if "سحب شيت التكويد" in (t.title or "") or (t.notes and "ACTION:TAX_CODING_PULL" in t.notes):
                t.status = "Completed"
                t.completion_notes = f"Tax coding sheet pulled by the customs broker on {schema.pulled_date}."

        # Create task for Company Accountant
        upload_msg = msg("DOC_TASK_TAX_CODING_UPLOAD", import_file_code=f_code)
        acc_task = SmartTaskCreate(
            title=render_en(upload_msg.code, upload_msg.params, "title"),
            description=render_en(upload_msg.code, upload_msg.params, "body"),
            task_type="System Generated",
            import_file_id=f_id,
            import_file_code=f_code,
            phase_name="Phase 4: Digital & Banking",
            assigned_user="Company Accountant",
            priority="High",
            reminder_type="Tax Coding Upload",
            due_date=str(date.today() + timedelta(days=2)),
            status="Pending",
            notes=f"ACTION:TAX_CODING_UPLOAD | BankDoc: {item.bank_doc_code}",
        )
        create_smart_task(
            db, acc_task, created_by="Banking Documents Engine",
            msg_code=upload_msg.code, msg_params=upload_msg.params, commit=False,
        )

    _commit_follow_up(db, _handle_pull_tasks, "Tax coding pull smart tasks")
    return enrich_banking_response(db, item)


def record_tax_coding_sheet_upload_service(
    db: Session, bank_doc_id: int, schema: Any, user: Optional[str] = None
):
    from modules.common.record_version import verify_and_bump_version_or_409
    item = _get_banking_document_or_404(db, bank_doc_id)
    verify_and_bump_version_or_409(item, getattr(schema, "version", None), table_name="banking_document_sessions", db=db)
    item.tax_coding_sheet_status = "UPLOADED_BY_ACCOUNTANT"
    item.tax_coding_uploaded_date = schema.uploaded_date
    item.tax_coding_accountant_name = schema.accountant_name
    if schema.items_count_coded is not None:
        item.items_count_coded = schema.items_count_coded
    if schema.items_count_total is not None:
        item.items_count_total = schema.items_count_total
    if schema.file_url:
        item.tax_coding_sheet_file_url = schema.file_url
    if schema.notes:
        item.notes = f"{item.notes}\n[Tax coding sheet] Accountant upload: {schema.notes}" if item.notes else f"[Tax coding sheet] Accountant upload: {schema.notes}"

    item.updated_at = datetime.now(timezone.utc)
    if user is not None:
        item.updated_by = user
    db.commit()
    db.refresh(item)

    # Smart Tasks: close accountant upload task, dispatch broker verify & link task
    def _handle_upload_tasks():
        from modules.smart_tasks.model import SmartTask
        from modules.smart_tasks.repository import create_task as create_smart_task
        from modules.smart_tasks.schemas import SmartTaskCreate
        from modules.import_files.model import ImportFile

        f_id = item.import_file_id
        imp = db.query(ImportFile).filter(ImportFile.import_file_id == f_id).first() if f_id else None
        f_code = imp.import_file_code if imp else f"IMP-{f_id}"

        # Close pending accountant upload tasks
        pending = (
            db.query(SmartTask)
            .filter(
                SmartTask.import_file_id == f_id,
                SmartTask.status.in_(["Pending", "In Progress"]),
            )
            .all()
        )
        for t in pending:
            if "رفع وتكويد شيت" in (t.title or "") or (t.notes and "ACTION:TAX_CODING_UPLOAD" in t.notes):
                t.status = "Completed"
                t.completion_notes = f"Items tax sheet coded and uploaded on Nafeza by accountant {schema.accountant_name} on {schema.uploaded_date}."

        target_bank = item.swift_executing_bank_name or item.bank_name
        # Create task for Customs Broker to pull items & link bank
        if target_bank:
            verify_msg = msg("DOC_TASK_ITEMS_VERIFY_BANK_LINK", bank_name=target_bank, import_file_code=f_code)
        else:
            verify_msg = msg("DOC_TASK_ITEMS_VERIFY_SWIFT_BANK_LINK", import_file_code=f_code)
        broker_task = SmartTaskCreate(
            title=render_en(verify_msg.code, verify_msg.params, "title"),
            description=render_en(verify_msg.code, verify_msg.params, "body"),
            task_type="System Generated",
            import_file_id=f_id,
            import_file_code=f_code,
            phase_name="Phase 4: Digital & Banking",
            assigned_user="Customs Broker",
            priority="High",
            reminder_type="Items Verification & Bank Linkage",
            due_date=str(date.today() + timedelta(days=1)),
            status="Pending",
            notes=f"ACTION:ITEMS_VERIFY_AND_BANK_LINK | BankDoc: {item.bank_doc_code}",
        )
        create_smart_task(
            db, broker_task, created_by="Banking Documents Engine",
            msg_code=verify_msg.code, msg_params=verify_msg.params, commit=False,
        )

    _commit_follow_up(db, _handle_upload_tasks, "Tax coding upload smart tasks")
    return enrich_banking_response(db, item)


def record_items_verification_service(
    db: Session, bank_doc_id: int, schema: Any, user: Optional[str] = None
):
    from modules.common.record_version import verify_and_bump_version_or_409
    item = _get_banking_document_or_404(db, bank_doc_id)
    verify_and_bump_version_or_409(item, getattr(schema, "version", None), table_name="banking_document_sessions", db=db)
    item.items_pulled_verified = schema.verified
    item.items_pulled_date = schema.verified_date
    if schema.items_count_total is not None:
        item.items_count_total = schema.items_count_total
    if schema.items_count_coded is not None:
        item.items_count_coded = schema.items_count_coded
    if schema.regulatory_bodies_detected is not None:
        item.regulatory_bodies_detected = schema.regulatory_bodies_detected
    if schema.notes:
        item.notes = f"{item.notes}\n[Items pull] Broker confirmation: {schema.notes}" if item.notes else f"[Items pull] Broker confirmation: {schema.notes}"

    item.updated_at = datetime.now(timezone.utc)
    if user is not None:
        item.updated_by = user
    db.commit()
    db.refresh(item)

    # If regulatory bodies detected (e.g. GOEIC, NFSA, etc.), emit notification / alert
    if schema.regulatory_bodies_detected:
        def _regulatory_alert():
            from modules.notifications.model import SystemNotification
            from modules.import_files.model import ImportFile
            imp = db.query(ImportFile).filter(ImportFile.import_file_id == item.import_file_id).first() if item.import_file_id else None
            f_code = imp.import_file_code if imp else f"IMP-{item.import_file_id}"
            alert_msg = msg(
                "DOC_REGULATORY_BODIES_DETECTED",
                import_file_code=f_code,
                regulatory_bodies=", ".join(schema.regulatory_bodies_detected),
            )
            db.add(SystemNotification(
                title=render_en(alert_msg.code, alert_msg.params, "title"),
                message=render_en(alert_msg.code, alert_msg.params, "body"),
                msg_code=alert_msg.code,
                msg_params=alert_msg.params,
                target_role="CUSTOMS_BROKER",
            ))

        _commit_follow_up(db, _regulatory_alert, "Regulatory screening alert")

    return enrich_banking_response(db, item)


def record_nafeza_bank_link_service(
    db: Session, bank_doc_id: int, schema: Any, user: Optional[str] = None
):
    from fastapi import HTTPException
    from modules.external_service_providers.model import ExternalServiceProvider

    item = _get_banking_document_or_404(db, bank_doc_id)
    from modules.common.record_version import check_version_conflict, verify_and_bump_version_or_409
    check_version_conflict(item, getattr(schema, "version", None), table_name="banking_document_sessions")
    bank_p = db.query(ExternalServiceProvider).filter(
        ExternalServiceProvider.provider_id == schema.bank_id,
        ExternalServiceProvider.is_active == True,
    ).first()
    if not bank_p:
        raise not_found("Bank", schema.bank_id)

    bank_name = bank_p.partner_name

    # Check match against SWIFT executing bank
    is_matching = True
    if item.swift_executing_bank_name:
        clean_target = (item.swift_executing_bank_name or "").strip().lower()
        clean_selected = bank_name.strip().lower()
        is_matching = (clean_target in clean_selected) or (clean_selected in clean_target)

    if not is_matching and not getattr(schema, "override_swift_mismatch", False):
        raise HTTPException(
            status_code=400,
            detail=(
                f"عدم تطابق بنكي: البنك المختار للربط ({bank_name}) لا يطابق البنك المنفذ لسويفت التحويل "
                f"({item.swift_executing_bank_name}). يجب الربط على نفس بنك السويفت، أو تفعيل خيار التخطي بمبرر."
            ),
        )

    verify_and_bump_version_or_409(item, getattr(schema, "version", None), table_name="banking_document_sessions", db=db)
    item.nafeza_bank_link_status = "LINKED_TO_BANK"
    item.nafeza_bank_link_date = schema.link_date
    item.nafeza_linked_bank_id = schema.bank_id
    item.nafeza_linked_bank_name = bank_name
    item.is_bank_matching_swift = is_matching

    # Lock session bank_id and bank_name to the linked bank
    item.bank_id = schema.bank_id
    item.bank_name = bank_name
    if schema.notes:
        item.notes = f"{item.notes}\n[Nafeza bank link] {schema.notes}" if item.notes else f"[Nafeza bank link] {schema.notes}"
    if getattr(schema, "override_reason", None):
        item.notes = f"{item.notes}\n[SWIFT bank mismatch override]: {schema.override_reason}"

    item.updated_at = datetime.now(timezone.utc)
    if user is not None:
        item.updated_by = user
    db.commit()
    db.refresh(item)

    # Smart Tasks: close items verify & link task, dispatch Bank Form 4 application task
    def _handle_link_tasks():
        from modules.smart_tasks.model import SmartTask
        from modules.smart_tasks.repository import create_task as create_smart_task
        from modules.smart_tasks.schemas import SmartTaskCreate
        from modules.import_files.model import ImportFile

        f_id = item.import_file_id
        imp = db.query(ImportFile).filter(ImportFile.import_file_id == f_id).first() if f_id else None
        f_code = imp.import_file_code if imp else f"IMP-{f_id}"

        # Close broker items verify and link task
        pending = (
            db.query(SmartTask)
            .filter(
                SmartTask.import_file_id == f_id,
                SmartTask.status.in_(["Pending", "In Progress"]),
            )
            .all()
        )
        for t in pending:
            if "سحب الأصناف" in (t.title or "") or (t.notes and "ACTION:ITEMS_VERIFY_AND_BANK_LINK" in t.notes):
                t.status = "Completed"
                t.completion_notes = f"Items verified and linked to bank {bank_name} on Nafeza on {schema.link_date}."

        # Create task for Import / Banking Officer to submit Form 4 to bank
        form4_msg = msg("DOC_TASK_FORM4_SUBMIT", bank_name=bank_name, import_file_code=f_code)
        bank_task = SmartTaskCreate(
            title=render_en(form4_msg.code, form4_msg.params, "title"),
            description=render_en(form4_msg.code, form4_msg.params, "body"),
            task_type="System Generated",
            import_file_id=f_id,
            import_file_code=f_code,
            phase_name="Phase 4: Digital & Banking",
            assigned_user="Bank Specialist",
            priority="High",
            reminder_type="Bank Form 4 Application",
            due_date=str(date.today() + timedelta(days=2)),
            status="Pending",
            notes=f"ACTION:FORM4_SUBMIT | BankDoc: {item.bank_doc_code}",
        )
        create_smart_task(
            db, bank_task, created_by="Banking Documents Engine",
            msg_code=form4_msg.code, msg_params=form4_msg.params, commit=False,
        )

    _commit_follow_up(db, _handle_link_tasks, "Nafeza bank link smart tasks")
    return enrich_banking_response(db, item)



def get_all_banking_documents_service(
    db: Session,
    import_file_id: int = None,
    skip: int = 0,
    limit: int | None = None,
    return_total: bool = False,
):
    return repo.get_all_banking_documents(
        db,
        import_file_id=import_file_id,
        skip=skip,
        limit=limit,
        return_total=return_total,
    )

def get_banking_document_by_id_service(db: Session, bank_doc_id: int):
    return repo.get_banking_document_by_id(db, bank_doc_id)

