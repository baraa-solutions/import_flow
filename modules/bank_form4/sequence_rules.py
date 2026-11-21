"""
modules/bank_form4/sequence_rules.py
Bank Form 4 Timeline Sequence Validation and Milestone Resolution (WP-2D).

Business Rules & Invariants:
1. FORM4_BEFORE_FINAL_DOCS (WARNING):
   Form 4 issue date earlier than the date final shipment documents were approved / sent to bank.
   In the standard import sequence, the commercial bank requires the final approved / stamped
   shipping documents (Invoice, B/L, Packing List, Certificate of Origin) before issuing Form 4.
2. EXPLICITLY NO RULE FOR FORM 4 AFTER ON-BOARD DATE:
   A Form 4 issued AFTER the shipped-on-board date is NORMAL and expected (the bank requires
   the final stamped shipment documents first). Never warn or block for that.
3. PREFER WARNING OVER BLOCKER:
   Sequence discrepancies produce a non-blocking WARNING, allowing operational flexibility.
4. MISSING DATES:
   Missing dates produce no finding.
"""

from datetime import date, datetime
import logging
from typing import Any, Dict, List, Optional, Union
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from modules.common.doc_sequence import (
    parse_flexible_date,
    resolve_final_docs_approval_date,
    resolve_on_board_date,
)

_to_date = parse_flexible_date

logger = logging.getLogger(__name__)

# Issue and Rule Codes
FORM4_BEFORE_FINAL_DOCS = "FORM4_BEFORE_FINAL_DOCS"

# Bilingual Messages
MSG_FORM4_BEFORE_FINAL_DOCS_AR = (
    "تاريخ إصدار استمارة 4 ({form4_issue_date}) سابق لتاريخ اعتماد المستندات النهائية "
    "({docs_approval_date}). في الدورة الاستيرادية المعتادة يصدر البنك النموذج بعد استلام المستندات المعتمدة."
)
MSG_FORM4_BEFORE_FINAL_DOCS_EN = (
    "Form 4 issue date ({form4_issue_date}) is earlier than final documents approval date "
    "({docs_approval_date}). In standard import sequence, bank issues Form 4 only after receiving approved shipping documents."
)


def validate_form4_sequence(
    form4_issue_date: Optional[Union[date, datetime, str]],
    docs_approval_date: Optional[Union[date, datetime, str]],
    on_board_date: Optional[Union[date, datetime, str]] = None,
) -> List[Dict[str, Any]]:
    """
    Validates chronological sequence of Bank Form 4 issuance relative to final documents approval.

    Rules:
    - If form4_issue_date is earlier than docs_approval_date: produces FORM4_BEFORE_FINAL_DOCS (WARNING).
    - If form4_issue_date >= docs_approval_date: valid sequence (no finding).
    - If either date is missing: produces NO finding (missing dates produce nothing).
    - EXPLICIT: Form 4 issued after on_board_date is NORMAL. Never warn for form4_issue_date >= on_board_date.

    Returns:
        List of finding dictionaries (empty list if valid or missing dates).
    """
    f4_date = _to_date(form4_issue_date)
    approval_date = _to_date(docs_approval_date)
    ob_date = _to_date(on_board_date)

    # Missing dates produce nothing
    if f4_date is None or approval_date is None:
        return []

    findings: List[Dict[str, Any]] = []

    # Check: Form 4 issued before final documents were approved
    if f4_date < approval_date:
        f4_str = f4_date.isoformat()
        app_str = approval_date.isoformat()
        findings.append(
            {
                "issue_code": FORM4_BEFORE_FINAL_DOCS,
                "rule_code": FORM4_BEFORE_FINAL_DOCS,
                "severity": "WARNING",
                "field": "form4_issue_date",
                "form4_issue_date": f4_str,
                "docs_approval_date": app_str,
                "on_board_date": ob_date.isoformat() if ob_date else None,
                "message_ar": MSG_FORM4_BEFORE_FINAL_DOCS_AR.format(
                    form4_issue_date=f4_str,
                    docs_approval_date=app_str,
                ),
                "message_en": MSG_FORM4_BEFORE_FINAL_DOCS_EN.format(
                    form4_issue_date=f4_str,
                    docs_approval_date=app_str,
                ),
            }
        )

    # Note: EXPLICITLY NO rule or warning for Form 4 after on_board_date (f4_date >= ob_date).
    # That is the standard normal business behavior.

    return findings


def build_form4_timeline(
    db: Optional[Session] = None,
    import_file_id: Optional[int] = None,
    *,
    form4_record: Optional[Any] = None,
    banking_doc: Optional[Any] = None,
    form4_issue_date: Optional[Union[date, datetime, str]] = None,
    request_date: Optional[Union[date, datetime, str]] = None,
    docs_approval_date: Optional[Union[date, datetime, str]] = None,
    on_board_date: Optional[Union[date, datetime, str]] = None,
) -> Dict[str, Any]:
    """
    Constructs a comprehensive, read-only timeline for Bank Form 4 processing:
    1. Final docs approved
    2. Submitted to bank
    3. Form 4 issued
    Reference milestone: Shipped on-board date (for context only).

    Auto-resolves missing dates from the active DB session and entities.
    """
    # 1. Resolve Import File ID if not explicitly provided
    if import_file_id is None:
        if form4_record is not None and hasattr(form4_record, "import_file_id"):
            import_file_id = form4_record.import_file_id
        elif banking_doc is not None and hasattr(banking_doc, "import_file_id"):
            import_file_id = banking_doc.import_file_id

    # 2. Resolve Final Docs Approval Date
    resolved_approval_date = _to_date(docs_approval_date)
    if resolved_approval_date is None and db is not None and import_file_id:
        resolved_approval_date = resolve_final_docs_approval_date(db, import_file_id)

    # 3. Resolve On-Board Date (Reference only)
    resolved_on_board_date = _to_date(on_board_date)
    if resolved_on_board_date is None and db is not None and import_file_id:
        resolved_on_board_date = resolve_on_board_date(db, import_file_id)

    # 4. Resolve Bank Submission / Request Date
    resolved_request_date = _to_date(request_date)
    if resolved_request_date is None and banking_doc is not None:
        resolved_request_date = _to_date(getattr(banking_doc, "request_date", None))
    if resolved_request_date is None and db is not None and import_file_id:
        try:
            from modules.import_files.model import ImportFile
            imp = db.query(ImportFile).filter(ImportFile.import_file_id == import_file_id).first()
            if imp and getattr(imp, "form4_request_date", None):
                resolved_request_date = _to_date(imp.form4_request_date)
        except SQLAlchemyError as exc:
            logger.exception("Failed querying ImportFile for form4_request_date for import_file_id=%s: %s", import_file_id, exc)
            raise

    # 5. Resolve Form 4 Issue / Received Date
    resolved_f4_date = _to_date(form4_issue_date)
    if resolved_f4_date is None and form4_record is not None:
        resolved_f4_date = _to_date(getattr(form4_record, "form4_issue_date", None))
    if resolved_f4_date is None and banking_doc is not None and getattr(banking_doc, "status", None) == "Received":
        resolved_f4_date = _to_date(getattr(banking_doc, "received_date", None)) or _to_date(
            getattr(banking_doc, "issue_date", None)
        )
    if resolved_f4_date is None and db is not None and import_file_id:
        try:
            from modules.bank_form4.model import BankForm4Record
            f4_rec = (
                db.query(BankForm4Record)
                .filter(BankForm4Record.import_file_id == import_file_id, BankForm4Record.is_active == True)
                .order_by(BankForm4Record.form4_id.desc())
                .first()
            )
            if f4_rec and f4_rec.form4_issue_date:
                resolved_f4_date = _to_date(f4_rec.form4_issue_date)
        except SQLAlchemyError as exc:
            logger.exception("Failed querying BankForm4Record for form4_issue_date for import_file_id=%s: %s", import_file_id, exc)
            raise

    # 6. Evaluate sequence validation rules
    findings = validate_form4_sequence(
        form4_issue_date=resolved_f4_date,
        docs_approval_date=resolved_approval_date,
        on_board_date=resolved_on_board_date,
    )

    milestones: List[Dict[str, Any]] = [
        {
            "milestone_key": "final_docs_approved",
            "step_number": 1,
            "label_ar": "اعتماد المستندات النهائية للشحن",
            "label_en": "Final Shipping Documents Approved",
            "date": resolved_approval_date.isoformat() if resolved_approval_date else None,
            "status": "COMPLETED" if resolved_approval_date else "PENDING",
            "is_reference": False,
        },
        {
            "milestone_key": "submitted_to_bank",
            "step_number": 2,
            "label_ar": "تقديم الملف للبنك",
            "label_en": "Submitted to Bank",
            "date": resolved_request_date.isoformat() if resolved_request_date else None,
            "status": "COMPLETED" if resolved_request_date else "PENDING",
            "is_reference": False,
        },
        {
            "milestone_key": "form4_issued",
            "step_number": 3,
            "label_ar": "إصدار استمارة 4 البنكية",
            "label_en": "Form 4 Issued",
            "date": resolved_f4_date.isoformat() if resolved_f4_date else None,
            "status": "COMPLETED" if resolved_f4_date else "PENDING",
            "is_reference": False,
        },
        {
            "milestone_key": "shipped_on_board",
            "step_number": None,
            "label_ar": "تاريخ الشحن على السفينة (مرجعي)",
            "label_en": "Shipped On-Board Date (Reference)",
            "date": resolved_on_board_date.isoformat() if resolved_on_board_date else None,
            "status": "COMPLETED" if resolved_on_board_date else "PENDING",
            "is_reference": True,
            "notes_ar": "تاريخ مرجعي فقط - من الطبيعي صدور استمارة 4 بعد تاريخ الشحن للحصول على المستندات الأصلية المعتمدة.",
            "notes_en": "Reference date only - Form 4 normally issues after on-board date to obtain stamped final documents.",
        },
    ]

    return {
        "import_file_id": import_file_id,
        "milestones": milestones,
        "findings": findings,
        "has_warnings": len(findings) > 0,
        "is_valid_sequence": len(findings) == 0,
        "docs_approval_date": resolved_approval_date.isoformat() if resolved_approval_date else None,
        "submitted_to_bank_date": resolved_request_date.isoformat() if resolved_request_date else None,
        "form4_issue_date": resolved_f4_date.isoformat() if resolved_f4_date else None,
        "on_board_date": resolved_on_board_date.isoformat() if resolved_on_board_date else None,
    }
