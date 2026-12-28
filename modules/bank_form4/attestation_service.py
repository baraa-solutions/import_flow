"""Form 4 3-Way Pre-Bank Match & Operator Attestation (Batch 3 / PR-3B / D17).

Design guarantees:
- Reuses ``bank_package_service.evaluate_bank_package_checklist`` and
  ``validators.evaluate_form4_value_match`` (does NOT duplicate W2.3/W1.1 or
  Batch 1 ``SupplierInvoiceSwiftException`` rules).
- Canonical 3-way SHA-256 ``package_fingerprint`` covers:
  1. Nafeza / Form 4 fields (ACID, HS, form46_no, invoice amount/currency,
     bank_id/name/branch, company/supplier, Form 4 amount/currency/number/swift_reference;
     excludes ``form4_request_date`` so submitting ``BankingDocumentSession`` does not
     self-invalidate via ``_sync_file``).
  2. Bank attachments (active ``ShipmentDocumentItem`` + current ``ShipmentDocumentVersion``
     sorted deterministically with ``sha256_hash``, plus bank package readiness status).
  3. SWIFT logical content snapshot (linked ``PaymentRequestSession`` incl.
     ``our_bank_commission_egp``, ``SwiftExtractionBatch``, and active
     ``SupplierInvoiceSwiftException`` rows joined with active ``SupplierInvoice``).
- ``SupplierInvoiceSwiftException`` only authorizes a variance when the parent
  ``SupplierInvoice`` is active, ``approved_by`` is non-empty, ``currency_mismatch`` is False,
  ``currency_code`` matches the live invoice currency, and
  ``abs(difference_fx + live_difference) < 0.01`` (exact opposite sign:
  ``exc.difference_fx = invoice - swift`` vs ``live_difference = swift - invoice``).
- Strict Read-Only GETs: ``evaluate_pre_send_match`` and ``get_pre_send_attestation_service``
  NEVER mutate database state; staleness is computed in memory.
- Send Gate: ``validate_pre_send_attestation_for_send`` runs strictly when
  ``import_files.form4_classification_enforced`` is True so legacy records remain unblocked.
  **Precondition:** callers MUST invoke ``validate_pre_send_attestation_for_send`` BEFORE any
  ORM mutation, ``db.flush()``, or ``AuditLog`` staging because it calls ``db.commit()`` to
  persist ``status="INVALIDATED"`` (``FINGERPRINT_CHANGED``) before raising HTTP 409.
"""

from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from modules.bank_form4.bank_package_service import evaluate_bank_package_checklist
from modules.bank_form4.model import BankForm4Record, Form4PreSendAttestation
from modules.bank_form4.schemas import Form4PreSendAttestationRequest
from modules.bank_form4.validators import evaluate_form4_value_match
from modules.common import system_messages as sm
from modules.common.validators import not_found
from modules.financial_approval.model import PaymentRequestSession, SwiftExtractionBatch
from modules.import_documentation.model import (
    BankingDocumentSession,
    ShipmentDocumentItem,
    ShipmentDocumentVersion,
)
from modules.import_files.model import ImportFile
from modules.supplier_invoices.model import SupplierInvoice, SupplierInvoiceSwiftException

_MESSAGES_AR: Dict[str, str] = {
    "FORM4_D17_PRE_SEND_CONFIRMATION_REQUIRED": (
        "يجب تأكيد المنفذ لمطابقة المستندات الورقية مع بيانات نافذة قبل اعتماد الإقرار للملف {import_file_code}."
    ),
    "FORM4_D17_PRE_SEND_MISMATCH": (
        "لا يمكن إقرار أو إرسال نموذج 4 للملف {import_file_code} لوجود اختلافات غير محلولة في المطابقة الثلاثية: {details}."
    ),
    "FORM4_D17_ATTESTATION_REQUIRED": (
        "مطلوب إقرار منفذ سارٍ قبل الإرسال إلى البنك للملف {import_file_code}."
    ),
    "FORM4_D17_ATTESTATION_INVALIDATED": (
        "تم إلغاء إقرار ما قبل الإرسال للملف {import_file_code} بسبب تغيير في بصمة الحزمة ({reason}). يرجى إعادة الإقرار قبل الإرسال."
    ),
    "FORM4_D17_SLA_LINK_MISMATCH": (
        "السجل المرتبط ({link_type} #{link_id}) لا يخص ملف الشحنة {import_file_code}."
    ),
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _file_code(imp_file: ImportFile) -> str:
    return imp_file.import_file_code or imp_file.custom_file_number or f"IMP-{imp_file.import_file_id}"


def _d17_error(status_code: int, code: str, **params: Any) -> HTTPException:
    rendered_en = sm.render_en(code, params, "note")
    ar_template = _MESSAGES_AR.get(code)
    rendered_ar = ar_template.format(**params) if ar_template else rendered_en
    detail: Dict[str, Any] = {
        "code": code,
        "message": rendered_en,
        "message_en": rendered_en,
        "message_ar": rendered_ar,
    }
    if params:
        detail["params"] = params
    return HTTPException(status_code=status_code, detail=detail)


def _canon_hash(payload: Any) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _iso_or_none(value: Any) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return str(value)


def _get_active_import_file(db: Session, import_file_id: int) -> ImportFile:
    imp_file = (
        db.query(ImportFile)
        .filter(ImportFile.import_file_id == import_file_id, ImportFile.is_active.is_(True))
        .first()
    )
    if not imp_file:
        raise not_found("ملف الشحنة", import_file_id)
    return imp_file


def _resolve_form4_record(
    db: Session,
    imp_file: ImportFile,
    form4_id: Optional[int],
) -> Optional[BankForm4Record]:
    if form4_id is not None:
        rec = (
            db.query(BankForm4Record)
            .filter(
                BankForm4Record.form4_id == form4_id,
                BankForm4Record.is_active.is_(True),
            )
            .first()
        )
        if not rec:
            raise not_found("سجل استمارة 4 البنكية", form4_id)
        if rec.import_file_id != imp_file.import_file_id:
            raise _d17_error(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                "FORM4_D17_SLA_LINK_MISMATCH",
                link_type="form4_id",
                link_id=form4_id,
                import_file_code=_file_code(imp_file),
            )
        return rec

    return (
        db.query(BankForm4Record)
        .filter(
            BankForm4Record.import_file_id == imp_file.import_file_id,
            BankForm4Record.is_active.is_(True),
        )
        .order_by(BankForm4Record.form4_id.desc())
        .first()
    )


def _build_nafeza_leg(
    imp_file: ImportFile,
    form4_rec: Optional[BankForm4Record],
    value_match: Dict[str, Any],
) -> Dict[str, Any]:
    return {
        "acid_number": imp_file.acid_number,
        "company_id": imp_file.company_id,
        "supplier_id": imp_file.supplier_id,
        "hs_code": imp_file.hs_code,
        "form46_no": imp_file.form46_no,
        "form4_no": imp_file.form4_no,
        # Note: form4_request_date is intentionally excluded from the hashed pre-send fingerprint
        # because BankingDocumentSession submission (_sync_file) writes it during send, which
        # would otherwise self-invalidate the attestation before BankForm4Record transmission.
        "form4_classification": imp_file.form4_classification,
        "invoice_amount": round(float(value_match.get("invoice_amount") or 0.0), 2),
        "invoice_currency": (value_match.get("invoice_currency") or "USD").strip().upper(),
        "estimated_cost": round(float(imp_file.estimated_cost or 0.0), 2),
        "estimated_cost_currency": (imp_file.estimated_cost_currency or "USD").strip().upper(),
        "form4_id": form4_rec.form4_id if form4_rec else None,
        "form4_number": form4_rec.form4_number if form4_rec else None,
        "bank_id": form4_rec.bank_id if form4_rec else None,
        "bank_name": form4_rec.bank_name if form4_rec else None,
        "bank_branch": form4_rec.bank_branch if form4_rec else None,
        "financing_mode": form4_rec.financing_mode if form4_rec else None,
        "currency": (form4_rec.currency if form4_rec else value_match.get("form4_currency") or "USD").strip().upper(),
        "fx_amount": round(float(form4_rec.fx_amount if form4_rec else value_match.get("form4_amount") or 0.0), 2),
        "swift_reference": form4_rec.swift_reference if form4_rec else None,
    }


def _build_attachments_leg(
    db: Session,
    import_file_id: int,
    bank_package: Dict[str, Any],
) -> Dict[str, Any]:
    items = (
        db.query(ShipmentDocumentItem)
        .filter(
            ShipmentDocumentItem.import_file_id == import_file_id,
            ShipmentDocumentItem.is_active.is_(True),
        )
        .all()
    )
    items.sort(key=lambda it: ((it.doc_name or "").strip().lower(), it.document_id))

    doc_ids = [it.document_id for it in items]
    current_versions_by_doc: Dict[int, ShipmentDocumentVersion] = {}
    if doc_ids:
        versions = (
            db.query(ShipmentDocumentVersion)
            .filter(
                ShipmentDocumentVersion.document_id.in_(doc_ids),
                ShipmentDocumentVersion.is_current.is_(True),
                ShipmentDocumentVersion.is_active.is_(True),
            )
            .order_by(ShipmentDocumentVersion.version_number.desc(), ShipmentDocumentVersion.version_id.desc())
            .all()
        )
        for ver in versions:
            if ver.document_id not in current_versions_by_doc:
                current_versions_by_doc[ver.document_id] = ver

    attachments: List[Dict[str, Any]] = []
    for it in items:
        ver = current_versions_by_doc.get(it.document_id)
        attachments.append(
            {
                "document_id": it.document_id,
                "doc_type": it.doc_name,
                "doc_number": it.doc_number,
                "status": it.status,
                "version_id": ver.version_id if ver else None,
                "version_number": ver.version_number if ver else None,
                "sha256_hash": ver.sha256_hash if ver else None,
            }
        )

    return {
        "bank_package_status": bank_package.get("status"),
        "bank_package_is_complete": bool(bank_package.get("is_complete")),
        "missing_items": sorted(bank_package.get("missing_items") or []),
        "failed_items": sorted(bank_package.get("failed_items") or []),
        "documents": attachments,
    }


def _build_swift_leg(
    db: Session,
    import_file_id: int,
    *,
    live_invoice_currency: str,
    live_difference: float,
    currency_mismatch: bool,
) -> Tuple[Dict[str, Any], bool]:
    payments = (
        db.query(PaymentRequestSession)
        .filter(
            PaymentRequestSession.import_file_id == import_file_id,
            PaymentRequestSession.is_active.is_(True),
        )
        .order_by(PaymentRequestSession.payment_id.asc())
        .all()
    )
    payment_ids = [p.payment_id for p in payments]

    payment_snapshots = [
        {
            "payment_id": p.payment_id,
            "swift_reference_no": p.swift_reference_no,
            "gross_transferred_amount": (
                round(float(p.gross_transferred_amount), 2)
                if p.gross_transferred_amount is not None
                else None
            ),
            "swift_transferred_amount": (
                round(float(p.swift_transferred_amount), 2)
                if p.swift_transferred_amount is not None
                else None
            ),
            "supplier_deducted_fee_amount": (
                round(float(p.supplier_deducted_fee_amount), 2)
                if p.supplier_deducted_fee_amount is not None
                else None
            ),
            "our_bank_commission_egp": (
                round(float(p.our_bank_commission_egp), 2)
                if p.our_bank_commission_egp is not None
                else None
            ),
            "net_received_amount": (
                round(float(p.net_received_amount), 2)
                if p.net_received_amount is not None
                else None
            ),
            "currency_code": p.currency_code,
            "swift_transferred_currency": p.swift_transferred_currency,
            "swift_receipt_date": _iso_or_none(p.swift_receipt_date),
            "charge_bearer": p.charge_bearer,
            "swift_charge_bearer": p.swift_charge_bearer,
            "bank_name": p.bank_name,
            "swift_code": p.swift_code,
            "status": p.status,
            "updated_at": _iso_or_none(p.updated_at),
        }
        for p in payments
    ]

    batches: List[SwiftExtractionBatch] = []
    if payment_ids:
        batches = (
            db.query(SwiftExtractionBatch)
            .filter(SwiftExtractionBatch.matched_payment_id.in_(payment_ids))
            .order_by(SwiftExtractionBatch.batch_id.asc())
            .all()
        )
    batch_snapshots = [
        {
            "batch_id": b.batch_id,
            "batch_code": b.batch_code,
            "matched_payment_id": b.matched_payment_id,
            "source_filename": b.source_filename,
            "status": b.status,
            "updated_at": _iso_or_none(b.updated_at),
        }
        for b in batches
    ]

    exception_rows = (
        db.query(SupplierInvoiceSwiftException)
        .join(SupplierInvoice, SupplierInvoice.invoice_id == SupplierInvoiceSwiftException.invoice_id)
        .filter(
            SupplierInvoiceSwiftException.import_file_id == import_file_id,
            SupplierInvoiceSwiftException.is_active.is_(True),
            SupplierInvoice.is_active.is_(True),
        )
        .order_by(SupplierInvoiceSwiftException.exception_id.asc())
        .all()
    )
    exception_snapshots = [
        {
            "exception_id": exc.exception_id,
            "invoice_id": exc.invoice_id,
            "invoice_amount_fx": round(float(exc.invoice_amount_fx or 0.0), 2),
            "swift_amount_fx": round(float(exc.swift_amount_fx or 0.0), 2),
            "difference_fx": round(float(exc.difference_fx or 0.0), 2),
            "currency_code": exc.currency_code,
            "approved_by": exc.approved_by,
            "approved_at": _iso_or_none(exc.approved_at),
        }
        for exc in exception_rows
    ]

    norm_inv_ccy = (live_invoice_currency or "").strip().upper()
    has_authorized_swift_exception = False
    if not currency_mismatch:
        for exc in exception_rows:
            if not (exc.approved_by or "").strip():
                continue
            exc_ccy = (exc.currency_code or "").strip().upper()
            if exc_ccy != norm_inv_ccy:
                continue
            # Exact opposite-sign match: exc.difference_fx is (invoice - swift) while
            # evaluate_form4_value_match.invoice_vs_transfer_diff is (swift - invoice).
            if abs(float(exc.difference_fx or 0.0) + float(live_difference or 0.0)) < 0.01:
                has_authorized_swift_exception = True
                break

    payload = {
        "payments": payment_snapshots,
        "extraction_batches": batch_snapshots,
        "authorized_exceptions": exception_snapshots,
    }
    swift_hash = _canon_hash(payload)
    payload["swift_snapshot_hash"] = swift_hash
    return payload, has_authorized_swift_exception


def _latest_attestation_row(
    db: Session,
    import_file_id: int,
) -> Optional[Form4PreSendAttestation]:
    return (
        db.query(Form4PreSendAttestation)
        .filter(
            Form4PreSendAttestation.import_file_id == import_file_id,
            Form4PreSendAttestation.is_active.is_(True),
        )
        .order_by(Form4PreSendAttestation.attestation_id.desc())
        .first()
    )


def _serialize_attestation(
    row: Form4PreSendAttestation,
    live_fingerprint: str,
) -> Dict[str, Any]:
    fingerprint_matches = row.package_fingerprint == live_fingerprint
    is_valid = row.status == "ACTIVE" and fingerprint_matches
    invalidated_dynamically = row.status == "ACTIVE" and not fingerprint_matches
    return {
        "attestation_id": row.attestation_id,
        "import_file_id": row.import_file_id,
        "bank_doc_id": row.bank_doc_id,
        "form4_id": row.form4_id,
        "operator_username": row.operator_username,
        "attested_at": row.attested_at,
        "paper_vs_nafeza_confirmed": bool(row.paper_vs_nafeza_confirmed),
        "package_fingerprint": row.package_fingerprint,
        "live_package_fingerprint": live_fingerprint,
        "file_fingerprints_json": row.file_fingerprints_json,
        "status": row.status,
        "is_valid": is_valid,
        "invalidated_dynamically": invalidated_dynamically,
        "invalidated_at": row.invalidated_at,
        "invalidated_reason": row.invalidated_reason or ("FINGERPRINT_CHANGED" if invalidated_dynamically else None),
        "notes": row.notes,
        "is_active": row.is_active,
        "created_at": row.created_at,
        "created_by": row.created_by,
        "updated_at": row.updated_at,
        "updated_by": row.updated_by,
    }


def evaluate_pre_send_match(
    db: Session,
    import_file_id: int,
    *,
    form4_id: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Strictly read-only 3-way pre-bank match evaluation (Nafeza + Bank Attachments + SWIFT).
    Never mutates database state. Raises 404/422 if an explicit ``form4_id`` is missing or mismatched.
    """
    imp_file = _get_active_import_file(db, import_file_id)
    file_code = _file_code(imp_file)
    form4_rec = _resolve_form4_record(db, imp_file, form4_id)

    value_match = evaluate_form4_value_match(
        db,
        import_file_id,
        form4_rec.fx_amount if form4_rec else None,
        form4_rec.currency if form4_rec else None,
    )
    bank_package = evaluate_bank_package_checklist(db, import_file_id)

    currency_mismatch = bool(value_match.get("currency_mismatch"))
    live_invoice_currency = str(value_match.get("invoice_currency") or "USD")
    live_diff = float(value_match.get("invoice_vs_transfer_diff") or 0.0)

    nafeza_leg = _build_nafeza_leg(imp_file, form4_rec, value_match)
    attachments_leg = _build_attachments_leg(db, import_file_id, bank_package)
    swift_leg, has_batch1_swift_exc = _build_swift_leg(
        db,
        import_file_id,
        live_invoice_currency=live_invoice_currency,
        live_difference=live_diff,
        currency_mismatch=currency_mismatch,
    )

    swift_exc_authorized = (not currency_mismatch) and (
        bool(value_match.get("exception_approved")) or has_batch1_swift_exc
    )

    # Canonical fingerprint excludes verbose prose strings so wording edits don't drift hashes.
    canonical_payload = {
        "import_file_id": import_file_id,
        "nafeza": nafeza_leg,
        "attachments": attachments_leg,
        "swift": swift_leg,
    }
    package_fingerprint = _canon_hash(canonical_payload)

    discrepancies: List[str] = []
    warnings: List[str] = list(value_match.get("warnings") or [])

    # 1. Invoice vs SWIFT check (aligned with Batch 1 SupplierInvoiceSwiftException rule).
    if not value_match.get("invoice_matches_transfer", True):
        if currency_mismatch:
            discrepancies.append(
                f"Currency mismatch between final invoice ({live_invoice_currency}) and SWIFT transfer."
            )
        elif swift_exc_authorized:
            warnings.append("Authorized SWIFT-vs-invoice exception is active for this import file.")
        else:
            discrepancies.append(
                f"SWIFT vs invoice mismatch ({value_match.get('invoice_amount')} vs {value_match.get('transfer_amount')} {live_invoice_currency})."
            )

    # 2. Form 4 vs Invoice / Transfer alignment.
    if not value_match.get("form4_matches_invoice", True):
        discrepancies.append(
            f"Form 4 amount ({value_match.get('form4_amount')} {value_match.get('form4_currency')}) does not match final invoice ({value_match.get('invoice_amount')} {live_invoice_currency})."
        )
    if (
        value_match.get("invoice_matches_transfer", True)
        and value_match.get("has_swift_record", False)
        and not value_match.get("form4_matches_transfer", True)
    ):
        discrepancies.append(
            f"Form 4 amount ({value_match.get('form4_amount')} {value_match.get('form4_currency')}) does not match SWIFT transfer ({value_match.get('transfer_amount')} {live_invoice_currency})."
        )

    # 3. Bank package readiness check (allow SWIFT_COMPLIANCE failure only if matching Batch 1 exception authorized).
    missing_items = list(bank_package.get("missing_items") or [])
    failed_items = list(bank_package.get("failed_items") or [])
    if not bank_package.get("is_complete"):
        only_swift_failed = (
            not currency_mismatch
            and len(missing_items) == 0
            and failed_items == ["SWIFT_COMPLIANCE"]
            and has_batch1_swift_exc
        )
        if only_swift_failed:
            warnings.append("Bank package SWIFT check covered by authorized SupplierInvoiceSwiftException.")
        elif bank_package.get("status") != "OVERRIDDEN":
            parts = []
            if missing_items:
                parts.append(f"missing={','.join(missing_items)}")
            if failed_items:
                parts.append(f"failed={','.join(failed_items)}")
            discrepancies.append(f"Bank package incomplete ({'; '.join(parts) or 'check blockers'}).")

    is_matched = len(discrepancies) == 0

    latest_att = _latest_attestation_row(db, import_file_id)
    att_dict = _serialize_attestation(latest_att, package_fingerprint) if latest_att else None
    has_valid_att = bool(att_dict and att_dict["is_valid"])

    return {
        "import_file_id": import_file_id,
        "import_file_code": file_code,
        "form4_classification_enforced": bool(imp_file.form4_classification_enforced),
        "is_matched": is_matched,
        "can_attest": is_matched,
        "can_send_to_bank": is_matched and has_valid_att,
        "swift_exception_authorized": swift_exc_authorized,
        "package_fingerprint": package_fingerprint,
        "nafeza_snapshot": nafeza_leg,
        "attachments_snapshot": attachments_leg,
        "swift_snapshot": swift_leg,
        "value_match_summary": value_match,
        "discrepancies": discrepancies,
        "warnings": warnings,
        "active_attestation": att_dict,
    }


def get_pre_send_attestation_service(
    db: Session,
    import_file_id: int,
) -> Dict[str, Any]:
    """Read-only lookup of the latest pre-send attestation with in-memory staleness check."""
    match = evaluate_pre_send_match(db, import_file_id)
    latest_att = _latest_attestation_row(db, import_file_id)
    att_dict = (
        _serialize_attestation(latest_att, match["package_fingerprint"])
        if latest_att is not None
        else None
    )
    return {
        "import_file_id": import_file_id,
        "import_file_code": match["import_file_code"],
        "live_package_fingerprint": match["package_fingerprint"],
        "is_matched": match["is_matched"],
        "has_valid_attestation": bool(att_dict and att_dict["is_valid"]),
        "attestation": att_dict,
    }


def record_pre_send_attestation_service(
    db: Session,
    import_file_id: int,
    payload: Form4PreSendAttestationRequest,
    *,
    operator_username: str,
) -> Dict[str, Any]:
    """Record operator pre-send attestation after verifying zero unresolved 3-way mismatches."""
    imp_file = _get_active_import_file(db, import_file_id)
    file_code = _file_code(imp_file)

    if not payload.paper_vs_nafeza_confirmed:
        raise _d17_error(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "FORM4_D17_PRE_SEND_CONFIRMATION_REQUIRED",
            import_file_code=file_code,
        )

    if payload.bank_doc_id is not None:
        bdoc = (
            db.query(BankingDocumentSession)
            .filter(
                BankingDocumentSession.bank_doc_id == payload.bank_doc_id,
                BankingDocumentSession.is_active.is_(True),
            )
            .first()
        )
        if not bdoc or bdoc.import_file_id != import_file_id:
            raise _d17_error(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                "FORM4_D17_SLA_LINK_MISMATCH",
                link_type="bank_doc_id",
                link_id=payload.bank_doc_id,
                import_file_code=file_code,
            )

    if payload.form4_id is not None:
        _resolve_form4_record(db, imp_file, payload.form4_id)

    match = evaluate_pre_send_match(db, import_file_id, form4_id=payload.form4_id)
    if not match["is_matched"]:
        raise _d17_error(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "FORM4_D17_PRE_SEND_MISMATCH",
            import_file_code=file_code,
            details="; ".join(match["discrepancies"]),
        )

    now = _now()
    actor_name = (operator_username or "system").strip() or "system"

    # Supersede any prior ACTIVE attestations for this file.
    prior_active = (
        db.query(Form4PreSendAttestation)
        .filter(
            Form4PreSendAttestation.import_file_id == import_file_id,
            Form4PreSendAttestation.is_active.is_(True),
            Form4PreSendAttestation.status == "ACTIVE",
        )
        .all()
    )
    for old in prior_active:
        old.status = "INVALIDATED"
        old.invalidated_at = now
        old.invalidated_reason = "SUPERSEDED_BY_NEW_ATTESTATION"
        old.updated_at = now
        old.updated_by = actor_name

    fingerprints_payload = {
        "nafeza": match["nafeza_snapshot"],
        "attachments": match["attachments_snapshot"]["documents"],
        "swift_snapshot_hash": match["swift_snapshot"]["swift_snapshot_hash"],
        "swift_payment_count": len(match["swift_snapshot"]["payments"]),
        "swift_authorized_exception_count": len(match["swift_snapshot"]["authorized_exceptions"]),
    }

    att = Form4PreSendAttestation(
        import_file_id=import_file_id,
        bank_doc_id=payload.bank_doc_id,
        form4_id=payload.form4_id,
        operator_username=actor_name,
        attested_at=now,
        paper_vs_nafeza_confirmed=True,
        package_fingerprint=match["package_fingerprint"],
        file_fingerprints_json=fingerprints_payload,
        status="ACTIVE",
        notes=(payload.notes or "").strip() or None,
        is_active=True,
        created_at=now,
        created_by=actor_name,
        updated_at=now,
        updated_by=actor_name,
    )
    db.add(att)
    db.commit()
    db.refresh(att)
    return _serialize_attestation(att, match["package_fingerprint"])


def validate_pre_send_attestation_for_send(
    db: Session,
    import_file_id: int,
    *,
    form4_id: Optional[int] = None,
    actor_username: str = "system",
) -> Optional[Form4PreSendAttestation]:
    """
    Enforce 3-way pre-bank match and valid operator attestation before sending Form 4.

    Legacy compatibility: strictly skipped when ``import_files.form4_classification_enforced``
    is False (or NULL).

    PRECONDITION (CRITICAL): callers MUST invoke this function BEFORE performing any ORM
    mutation, ``db.flush()``, or ``AuditLog`` staging on ``db``. When an existing ``ACTIVE``
    attestation has a drifted fingerprint, this function calls ``db.commit()`` so the
    ``INVALIDATED`` state (``FINGERPRINT_CHANGED``) persists even though HTTP 409 is raised.
    """
    imp_file = (
        db.query(ImportFile)
        .filter(ImportFile.import_file_id == import_file_id, ImportFile.is_active.is_(True))
        .first()
    )
    if not imp_file or not bool(imp_file.form4_classification_enforced):
        return None

    file_code = _file_code(imp_file)
    match = evaluate_pre_send_match(db, import_file_id, form4_id=form4_id)
    live_fp = match["package_fingerprint"]

    active_rows = (
        db.query(Form4PreSendAttestation)
        .filter(
            Form4PreSendAttestation.import_file_id == import_file_id,
            Form4PreSendAttestation.is_active.is_(True),
            Form4PreSendAttestation.status == "ACTIVE",
        )
        .order_by(Form4PreSendAttestation.attestation_id.desc())
        .all()
    )

    # If an ACTIVE attestation exists whose fingerprint drifted, persist invalidation BEFORE raising.
    if active_rows and active_rows[0].package_fingerprint != live_fp:
        now = _now()
        updater = (actor_username or "system").strip() or "system"
        for row in active_rows:
            row.status = "INVALIDATED"
            row.invalidated_at = now
            row.invalidated_reason = "FINGERPRINT_CHANGED"
            row.updated_at = now
            row.updated_by = updater
        db.commit()
        raise _d17_error(
            status.HTTP_409_CONFLICT,
            "FORM4_D17_ATTESTATION_INVALIDATED",
            import_file_code=file_code,
            reason="FINGERPRINT_CHANGED",
        )

    if not match["is_matched"]:
        raise _d17_error(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "FORM4_D17_PRE_SEND_MISMATCH",
            import_file_code=file_code,
            details="; ".join(match["discrepancies"]),
        )

    if not active_rows:
        raise _d17_error(
            status.HTTP_409_CONFLICT,
            "FORM4_D17_ATTESTATION_REQUIRED",
            import_file_code=file_code,
        )

    return active_rows[0]
