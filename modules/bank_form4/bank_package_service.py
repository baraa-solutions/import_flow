"""
Bank Package Checklist & Form 4 Gate Service (W2.4 / G-20).

Evaluates Bank Package readiness against the CURRENT active document versions
(`ShipmentDocumentVersion.is_current == True`), reusing W2.3 field comparisons
(`doc_comparison_engine.py`) and W1.1 invoice-vs-SWIFT rules
(`banking_document_service.get_file_invoice_swift_comparison` + `evaluate_w11_swift_violation`)
without duplicating any rule or threshold.

Form 4 cannot advance on an incomplete/failing package unless a manager authorized by
`material_exception_authority.py` approves an exception with a reason recorded in `AuditLog`.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from typing import Any, Dict, List, Optional, Sequence, Tuple

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from modules.audit_logs.model import AuditLog
from modules.common.validators import not_found
from modules.import_documentation.banking_document_service import get_file_invoice_swift_comparison
from modules.import_documentation.doc_comparison_engine import (
    compare_document_package_service,
    evaluate_w11_swift_violation,
    resolve_active_certificate_record,
    resolve_latest_version_document,
)
from modules.import_documentation.material_exception_authority import (
    log_material_exception_audit,
    validate_manager_override_authority,
)
from modules.import_documentation.model import (
    CertificateOfOriginReviewSession,
    DraftBLReviewSession,
    InvoiceBLMatchSession,
    POPackingReconciliationSession,
    ShipmentDocumentItem,
)
from modules.import_files.model import ImportFile

FORM4_ADVANCING_NAFEZA_STATUSES = frozenset({"TRANSMITTED", "ACCEPTED"})
BANKING_ADVANCING_DOC_STATUSES = frozenset(
    {"Submitted to Bank", "Approved by Bank", "Form Issued", "Received", "Verified", "Endorsed"}
)


def _find_matching_doc_item(
    db: Session,
    import_file_id: int,
    keywords: Sequence[str],
) -> Optional[ShipmentDocumentItem]:
    items = (
        db.query(ShipmentDocumentItem)
        .filter(
            ShipmentDocumentItem.import_file_id == import_file_id,
            ShipmentDocumentItem.is_active == True,  # noqa: E712
        )
        .order_by(ShipmentDocumentItem.updated_at.desc(), ShipmentDocumentItem.document_id.desc())
        .all()
    )
    kw_lower = [k.lower() for k in keywords if k]
    for item in items:
        haystack = f"{item.doc_name or ''} {item.doc_number or ''}".lower()
        if any(kw in haystack for kw in kw_lower):
            return item
    return None


def _compute_package_fingerprint(
    import_file_id: int,
    items: Sequence[Dict[str, Any]],
) -> str:
    payload = {
        "import_file_id": import_file_id,
        "items": [
            {
                "item_code": it["item_code"],
                "status": it["status"],
                "version_id": it.get("current_version_id"),
                "version_number": it.get("current_version_number"),
                "sha256_hash": it.get("sha256_hash"),
                "blocking_reason": it.get("blocking_reason"),
            }
            for it in items
        ],
    }
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _latest_matching_package_override(
    db: Session,
    import_file_id: int,
    package_fingerprint: str,
) -> Optional[Dict[str, Any]]:
    logs = (
        db.query(AuditLog)
        .filter(
            AuditLog.entity_type == "BankPackageChecklist",
            AuditLog.entity_id == import_file_id,
            AuditLog.action == "MATERIAL_EXCEPTION_APPROVED",
        )
        .order_by(AuditLog.log_id.desc())
        .all()
    )
    for log_row in logs:
        if not log_row.new_values:
            continue
        try:
            meta = json.loads(log_row.new_values)
        except Exception:
            continue
        if isinstance(meta, dict) and meta.get("package_fingerprint") == package_fingerprint:
            meta["audit_log_id"] = log_row.log_id
            return meta
    return None


def has_bank_package_context(db: Session, import_file_id: int) -> bool:
    """Return True if the import file has any uploaded shipment documents or W2.3/package records."""
    from modules.certifications.model import CertificateRecord
    from modules.original_documents_collection.model import OriginalDocumentsCollectionSession

    checks = (
        db.query(ShipmentDocumentItem.document_id).filter(
            ShipmentDocumentItem.import_file_id == import_file_id,
            ShipmentDocumentItem.is_active == True,  # noqa: E712
        ).first(),
        db.query(DraftBLReviewSession.bl_review_id).filter(
            DraftBLReviewSession.import_file_id == import_file_id,
            DraftBLReviewSession.is_active == True,  # noqa: E712
        ).first(),
        db.query(InvoiceBLMatchSession.session_id).filter(
            InvoiceBLMatchSession.import_file_id == import_file_id,
            InvoiceBLMatchSession.is_active == True,  # noqa: E712
        ).first(),
        db.query(CertificateOfOriginReviewSession.coo_review_id).filter(
            CertificateOfOriginReviewSession.import_file_id == import_file_id,
            CertificateOfOriginReviewSession.is_active == True,  # noqa: E712
        ).first(),
        db.query(POPackingReconciliationSession.session_id).filter(
            POPackingReconciliationSession.import_file_id == import_file_id,
            POPackingReconciliationSession.is_active == True,  # noqa: E712
        ).first(),
        db.query(CertificateRecord.id).filter(
            CertificateRecord.import_file_id == import_file_id,
            CertificateRecord.is_active == True,  # noqa: E712
        ).first(),
        db.query(OriginalDocumentsCollectionSession.collection_id).filter(
            OriginalDocumentsCollectionSession.import_file_id == import_file_id,
            OriginalDocumentsCollectionSession.is_active == True,  # noqa: E712
        ).first(),
    )
    return any(hit is not None for hit in checks)


def _eval_invoice_item(db: Session, import_file_id: int) -> Tuple[Dict[str, Any], Optional[Dict[str, Any]]]:
    kw = ("invoice", "commercial invoice", "cargox", "فاتورة")
    doc_item = _find_matching_doc_item(db, import_file_id, kw)
    version_meta = resolve_latest_version_document(
        db,
        import_file_id,
        document_id=doc_item.document_id if doc_item else None,
        doc_type_keywords=kw,
    )
    inv_bl_session = (
        db.query(InvoiceBLMatchSession)
        .filter(
            InvoiceBLMatchSession.import_file_id == import_file_id,
            InvoiceBLMatchSession.is_active == True,  # noqa: E712
        )
        .order_by(InvoiceBLMatchSession.session_id.desc())
        .first()
    )

    entry: Dict[str, Any] = {
        "item_code": "COMMERCIAL_INVOICE",
        "label_en": "Commercial Invoice",
        "status": "MISSING",
        "document_id": doc_item.document_id if doc_item else None,
        "current_version_id": version_meta.get("version_id") if version_meta else None,
        "current_version_number": version_meta.get("version_number") if version_meta else None,
        "sha256_hash": version_meta.get("sha256_hash") if version_meta else None,
        "blocking_reason": None,
        "w23_overall_status": None,
    }

    if version_meta is not None:
        if doc_item and (doc_item.status or "").strip().lower() in ("rejected", "discrepancy"):
            entry["status"] = "FAILED"
            entry["blocking_reason"] = f"Commercial Invoice v{version_meta['version_number']} is marked {doc_item.status}."
            return entry, None

        fname = (version_meta.get("file_name") or "").lower()
        has_xlsx = bool(version_meta.get("file_bytes")) and fname.endswith((".xlsx", ".xls"))
        has_text = bool(version_meta.get("raw_text"))
        if has_xlsx or has_text:
            cmp_type = "CARGOX_INVOICE" if has_xlsx else "BL_VS_FINAL_INVOICE"
            try:
                report = compare_document_package_service(
                    db,
                    import_file_id=import_file_id,
                    doc_type=cmp_type,
                    document_id=version_meta["document_id"],
                )
            except Exception as exc:
                entry["status"] = "FAILED"
                entry["blocking_reason"] = str(getattr(exc, "detail", None) or exc)
                return entry, None

            entry["w23_overall_status"] = report.get("overall_status")
            if report.get("approval_blocked") or report.get("has_material_discrepancies"):
                reasons = [str(r) for r in (report.get("blocking_reasons") or [])]
                entry["status"] = "FAILED"
                entry["blocking_reason"] = "; ".join(reasons) or (
                    f"Commercial Invoice v{version_meta['version_number']} failed W2.3 comparison."
                )
                return entry, report

            entry["status"] = "PASSED"
            return entry, report

        # Version row exists, check if disk file could not be read
        if inv_bl_session is None and not version_meta.get("file_bytes"):
            entry["status"] = "MISSING"
            entry["blocking_reason"] = (
                f"Commercial Invoice v{version_meta['version_number']} file could not be read from storage."
            )
            return entry, None

        # DB-only version without readable disk attachment
        if inv_bl_session and (
            not inv_bl_session.is_safe_for_certification or (inv_bl_session.critical_discrepancies_count or 0) > 0
        ):
            entry["status"] = "FAILED"
            entry["w23_overall_status"] = inv_bl_session.overall_status
            entry["blocking_reason"] = "Latest Invoice-B/L match session contains critical discrepancies."
            return entry, None

        entry["status"] = "PASSED"
        return entry, None

    if inv_bl_session is not None:
        entry["w23_overall_status"] = inv_bl_session.overall_status
        if not inv_bl_session.is_safe_for_certification or (inv_bl_session.critical_discrepancies_count or 0) > 0:
            entry["status"] = "FAILED"
            entry["blocking_reason"] = "Invoice-B/L match session blocked due to critical discrepancies."
        else:
            entry["status"] = "PASSED"
        return entry, None

    entry["blocking_reason"] = "Commercial Invoice current version is missing from bank package."
    return entry, None


def _eval_bl_item(db: Session, import_file_id: int) -> Tuple[Dict[str, Any], Optional[Dict[str, Any]]]:
    kw = ("b/l", "bill of lading", "draft bl", "بوليصة")
    doc_item = _find_matching_doc_item(db, import_file_id, kw)
    version_meta = resolve_latest_version_document(
        db,
        import_file_id,
        document_id=doc_item.document_id if doc_item else None,
        doc_type_keywords=kw,
    )
    bl_session = (
        db.query(DraftBLReviewSession)
        .filter(
            DraftBLReviewSession.import_file_id == import_file_id,
            DraftBLReviewSession.is_active == True,  # noqa: E712
        )
        .order_by(DraftBLReviewSession.version_number.desc(), DraftBLReviewSession.bl_review_id.desc())
        .first()
    )

    entry: Dict[str, Any] = {
        "item_code": "BILL_OF_LADING",
        "label_en": "Bill of Lading (B/L)",
        "status": "MISSING",
        "document_id": doc_item.document_id if doc_item else None,
        "current_version_id": version_meta.get("version_id") if version_meta else None,
        "current_version_number": version_meta.get("version_number") if version_meta else (
            bl_session.version_number if bl_session else None
        ),
        "sha256_hash": version_meta.get("sha256_hash") if version_meta else None,
        "blocking_reason": None,
        "w23_overall_status": None,
    }

    if version_meta is not None:
        if doc_item and (doc_item.status or "").strip().lower() in ("rejected", "discrepancy"):
            entry["status"] = "FAILED"
            entry["blocking_reason"] = f"Bill of Lading v{version_meta['version_number']} is marked {doc_item.status}."
            return entry, None

        if version_meta.get("raw_text"):
            try:
                report = compare_document_package_service(
                    db,
                    import_file_id=import_file_id,
                    doc_type="DRAFT_BL",
                    document_id=version_meta["document_id"],
                )
            except Exception as exc:
                entry["status"] = "FAILED"
                entry["blocking_reason"] = str(getattr(exc, "detail", None) or exc)
                return entry, None
            entry["w23_overall_status"] = report.get("overall_status")
            if report.get("approval_blocked") or report.get("has_material_discrepancies"):
                reasons = [str(r) for r in (report.get("blocking_reasons") or [])]
                entry["status"] = "FAILED"
                entry["blocking_reason"] = "; ".join(reasons) or (
                    f"Bill of Lading v{version_meta['version_number']} failed W2.3 comparison."
                )
                return entry, report
            entry["status"] = "PASSED"
            return entry, report

        if bl_session is not None:
            entry["w23_overall_status"] = getattr(bl_session, "overall_status", None) or getattr(bl_session, "status", None)
            if bl_session.version_number < version_meta["version_number"]:
                entry["status"] = "VERSION_STALE"
                entry["blocking_reason"] = (
                    f"Bill of Lading updated to v{version_meta['version_number']} after Draft B/L review v{bl_session.version_number}."
                )
                return entry, None
            bl_status_upper = (getattr(bl_session, "status", None) or "").strip().upper()
            bl_failed = (
                (hasattr(bl_session, "is_safe_for_certification") and not bl_session.is_safe_for_certification)
                or (getattr(bl_session, "critical_discrepancies_count", 0) or 0) > 0
                or bool(getattr(bl_session, "has_blocking_mismatch", False))
                or bl_status_upper in ("REVISION_REQUIRED", "REJECTED")
            )
            if bl_failed:
                entry["status"] = "FAILED"
                entry["blocking_reason"] = "Draft B/L review session contains critical discrepancies."
                return entry, None
            entry["status"] = "PASSED"
            return entry, None

        # File missing or unreadable from storage (and no W2.3 review session fallback)
        entry["status"] = "MISSING"
        entry["blocking_reason"] = (
            f"Bill of Lading v{version_meta['version_number']} file could not be read or extracted."
        )
        return entry, None

    if bl_session is not None:
        entry["w23_overall_status"] = getattr(bl_session, "overall_status", None) or getattr(bl_session, "status", None)
        bl_status_upper = (getattr(bl_session, "status", None) or "").strip().upper()
        bl_failed = (
            (hasattr(bl_session, "is_safe_for_certification") and not bl_session.is_safe_for_certification)
            or (getattr(bl_session, "critical_discrepancies_count", 0) or 0) > 0
            or bool(getattr(bl_session, "has_blocking_mismatch", False))
            or bl_status_upper in ("REVISION_REQUIRED", "REJECTED")
        )
        if bl_failed:
            entry["status"] = "FAILED"
            entry["blocking_reason"] = "Draft B/L review session failed W2.3 validation."
        else:
            entry["status"] = "PASSED"
        return entry, None

    entry["blocking_reason"] = "Bill of Lading current version is missing from bank package."
    return entry, None


def _eval_coo_item(db: Session, import_file_id: int) -> Tuple[Dict[str, Any], Optional[Dict[str, Any]]]:
    kw = ("origin", "coo", "eur.1", "eur1", "منشأ")
    doc_item = _find_matching_doc_item(db, import_file_id, kw)
    version_meta = resolve_latest_version_document(
        db,
        import_file_id,
        document_id=doc_item.document_id if doc_item else None,
        doc_type_keywords=kw,
    )
    coo_session = (
        db.query(CertificateOfOriginReviewSession)
        .filter(
            CertificateOfOriginReviewSession.import_file_id == import_file_id,
            CertificateOfOriginReviewSession.is_active == True,  # noqa: E712
        )
        .order_by(CertificateOfOriginReviewSession.coo_review_id.desc())
        .first()
    )
    cert_rec = resolve_active_certificate_record(db, import_file_id, cert_type_keywords=("coo", "origin", "eur"))

    entry: Dict[str, Any] = {
        "item_code": "CERTIFICATE_OF_ORIGIN",
        "label_en": "Certificate of Origin (COO / EUR.1)",
        "status": "MISSING",
        "document_id": doc_item.document_id if doc_item else None,
        "current_version_id": version_meta.get("version_id") if version_meta else None,
        "current_version_number": version_meta.get("version_number") if version_meta else None,
        "sha256_hash": version_meta.get("sha256_hash") if version_meta else None,
        "blocking_reason": None,
        "w23_overall_status": None,
    }

    if version_meta is not None:
        if doc_item and (doc_item.status or "").strip().lower() in ("rejected", "discrepancy"):
            entry["status"] = "FAILED"
            entry["blocking_reason"] = f"Certificate of Origin v{version_meta['version_number']} is marked {doc_item.status}."
            return entry, None

        raw_txt = (version_meta.get("raw_text") or "").strip()
        fname_coo = (version_meta.get("file_name") or "").lower()
        is_structured_text = bool(raw_txt) and (
            fname_coo.endswith((".txt", ".csv", ".md"))
            or (coo_session is None and not raw_txt.startswith("["))
        )
        if is_structured_text:
            haystack = f"{fname_coo} {version_meta.get('document_name', '')}".lower()
            cmp_type = "EUR1" if ("eur" in haystack) else "COO"
            try:
                report = compare_document_package_service(
                    db,
                    import_file_id=import_file_id,
                    doc_type=cmp_type,
                    document_id=version_meta["document_id"],
                )
            except Exception as exc:
                entry["status"] = "FAILED"
                entry["blocking_reason"] = str(getattr(exc, "detail", None) or exc)
                return entry, None
            entry["w23_overall_status"] = report.get("overall_status")
            if report.get("approval_blocked") or report.get("has_material_discrepancies"):
                reasons = [str(r) for r in (report.get("blocking_reasons") or [])]
                entry["status"] = "FAILED"
                entry["blocking_reason"] = "; ".join(reasons) or (
                    f"{cmp_type} v{version_meta['version_number']} failed W2.3 comparison."
                )
                return entry, report
            entry["status"] = "PASSED"
            return entry, report

        if coo_session is not None:
            entry["w23_overall_status"] = getattr(coo_session, "overall_status", None) or coo_session.status
            coo_blocked = bool(
                coo_session.status in ("Correction Requested", "Rejected")
                or (getattr(coo_session, "has_critical_mismatch", False) and coo_session.status != "Discrepancy_Accepted")
            )
            if coo_blocked:
                entry["status"] = "FAILED"
                entry["blocking_reason"] = "Certificate of Origin review session failed W2.3 validation."
                return entry, None
            entry["status"] = "PASSED"
            return entry, None

        if not version_meta.get("file_bytes") or (not raw_txt and cert_rec is None):
            entry["status"] = "MISSING"
            entry["blocking_reason"] = (
                f"Certificate of Origin v{version_meta['version_number']} file could not be read or has no verified W2.3 session."
            )
            return entry, None

        entry["status"] = "PASSED"
        return entry, None

    if coo_session is not None:
        entry["w23_overall_status"] = getattr(coo_session, "overall_status", None) or coo_session.status
        coo_blocked = bool(
            coo_session.status in ("Correction Requested", "Rejected")
            or (getattr(coo_session, "has_critical_mismatch", False) and coo_session.status != "Discrepancy_Accepted")
        )
        if coo_blocked:
            entry["status"] = "FAILED"
            entry["blocking_reason"] = "Certificate of Origin review session failed W2.3 validation."
        else:
            entry["status"] = "PASSED"
        return entry, None

    if cert_rec is not None:
        entry["status"] = "PASSED"
        return entry, None

    entry["blocking_reason"] = "Certificate of Origin (COO / EUR.1) current version is missing from bank package."
    return entry, None


def _eval_packing_list_item(db: Session, import_file_id: int) -> Dict[str, Any]:
    kw = ("packing list", "packing", "قائمة التعبئة", "تعبئة")
    doc_item = _find_matching_doc_item(db, import_file_id, kw)
    version_meta = resolve_latest_version_document(
        db,
        import_file_id,
        document_id=doc_item.document_id if doc_item else None,
        doc_type_keywords=kw,
    )
    recon = (
        db.query(POPackingReconciliationSession)
        .filter(
            POPackingReconciliationSession.import_file_id == import_file_id,
            POPackingReconciliationSession.is_active == True,  # noqa: E712
        )
        .order_by(POPackingReconciliationSession.session_id.desc())
        .first()
    )
    inv_bl = (
        db.query(InvoiceBLMatchSession)
        .filter(
            InvoiceBLMatchSession.import_file_id == import_file_id,
            InvoiceBLMatchSession.is_active == True,  # noqa: E712
        )
        .order_by(InvoiceBLMatchSession.session_id.desc())
        .first()
    )

    entry: Dict[str, Any] = {
        "item_code": "PACKING_LIST",
        "label_en": "Packing List",
        "status": "MISSING",
        "document_id": doc_item.document_id if doc_item else None,
        "current_version_id": version_meta.get("version_id") if version_meta else None,
        "current_version_number": version_meta.get("version_number") if version_meta else None,
        "sha256_hash": version_meta.get("sha256_hash") if version_meta else None,
        "blocking_reason": None,
        "w23_overall_status": None,
    }

    if version_meta is not None:
        if doc_item and (doc_item.status or "").strip().lower() in ("rejected", "discrepancy"):
            entry["status"] = "FAILED"
            entry["blocking_reason"] = f"Packing List v{version_meta['version_number']} is marked {doc_item.status}."
            return entry
        if recon is not None and recon.is_safe_for_certification is False:
            entry["status"] = "FAILED"
            entry["w23_overall_status"] = recon.overall_status
            entry["blocking_reason"] = "PO-Packing reconciliation failed W2.3 validation."
            return entry
        entry["status"] = "PASSED"
        return entry

    if recon is not None and (recon.final_packing_list_number or recon.extracted_packing_data):
        entry["w23_overall_status"] = recon.overall_status
        if recon.is_safe_for_certification is False or (recon.critical_discrepancies_count or 0) > 0:
            entry["status"] = "FAILED"
            entry["blocking_reason"] = "PO-Packing reconciliation failed W2.3 validation."
        else:
            entry["status"] = "PASSED"
        return entry

    if inv_bl is not None and (inv_bl.packing_list_number or inv_bl.packing_list_data):
        entry["w23_overall_status"] = inv_bl.overall_status
        if not inv_bl.is_safe_for_certification or (inv_bl.critical_discrepancies_count or 0) > 0:
            entry["status"] = "FAILED"
            entry["blocking_reason"] = "Invoice-B/L match session packing list comparison failed."
        else:
            entry["status"] = "PASSED"
        return entry

    entry["blocking_reason"] = "Packing List current version is missing from bank package."
    return entry


def evaluate_bank_package_checklist(db: Session, import_file_id: int) -> Dict[str, Any]:
    """
    Evaluate Bank Package Checklist dynamically on CURRENT document versions,
    reusing W2.3 comparisons and W1.1 invoice-vs-SWIFT rules without duplication.
    """
    imp = (
        db.query(ImportFile)
        .filter(ImportFile.import_file_id == import_file_id, ImportFile.is_active == True)  # noqa: E712
        .first()
    )
    if not imp:
        raise not_found("ImportFile", import_file_id)

    inv_entry, _ = _eval_invoice_item(db, import_file_id)
    bl_entry, _ = _eval_bl_item(db, import_file_id)
    coo_entry, _ = _eval_coo_item(db, import_file_id)
    pkg_entry = _eval_packing_list_item(db, import_file_id)

    swift_check = get_file_invoice_swift_comparison(db, import_file_id)
    swift_violated, swift_reason = evaluate_w11_swift_violation(db, import_file_id, swift_check)
    swift_entry: Dict[str, Any] = {
        "item_code": "SWIFT_COMPLIANCE",
        "label_en": "W1.1 Invoice vs SWIFT Compliance",
        "status": "FAILED" if swift_violated else "PASSED",
        "document_id": None,
        "current_version_id": None,
        "current_version_number": None,
        "sha256_hash": None,
        "blocking_reason": swift_reason if swift_violated else None,
        "w23_overall_status": (swift_check or {}).get("comparison", {}).get("variance_status"),
    }

    items = [inv_entry, bl_entry, coo_entry, pkg_entry, swift_entry]
    missing_items = [it["item_code"] for it in items if it["status"] == "MISSING"]
    failed_items = [it["item_code"] for it in items if it["status"] in ("FAILED", "VERSION_STALE")]
    blocking_reasons = [it["blocking_reason"] for it in items if it.get("blocking_reason")]

    is_complete = len(missing_items) == 0 and len(failed_items) == 0
    fingerprint = _compute_package_fingerprint(import_file_id, items)

    override_info = None
    pkg_status = "COMPLETE"
    can_advance = True
    if not is_complete:
        override_info = _latest_matching_package_override(db, import_file_id, fingerprint)
        if override_info is not None:
            pkg_status = "OVERRIDDEN"
            can_advance = True
        else:
            pkg_status = "INCOMPLETE"
            can_advance = False

    return {
        "import_file_id": import_file_id,
        "import_file_code": imp.import_file_code or imp.custom_file_number or f"IMP-{import_file_id}",
        "status": pkg_status,
        "is_complete": is_complete,
        "can_advance_form4": can_advance,
        "swift_compliant": not swift_violated,
        "missing_items": missing_items,
        "failed_items": failed_items,
        "blocking_reasons": blocking_reasons,
        "package_fingerprint": fingerprint,
        "override_info": override_info,
        "items": items,
    }


def record_bank_package_override(
    db: Session,
    *,
    import_file_id: int,
    reason: Optional[str],
    actor: Optional[Any] = None,
    user: Optional[str] = None,
    notes: Optional[str] = None,
    commit: bool = True,
) -> Dict[str, Any]:
    """
    Validate manager override authority and record reason in AuditLog for an incomplete bank package.
    When `commit=False` (inline override inside a larger write), stages `AuditLog` via `db.flush()` so
    it rolls back atomically if the outer operation fails.
    """
    authority = validate_manager_override_authority(db, reason=reason, actor=actor, user=user)
    checklist = evaluate_bank_package_checklist(db, import_file_id)
    if checklist["is_complete"]:
        return checklist

    affected_fields = list(checklist["missing_items"]) + list(checklist["failed_items"])
    extra_data = {
        "import_file_id": import_file_id,
        "package_fingerprint": checklist["package_fingerprint"],
        "missing_items": checklist["missing_items"],
        "failed_items": checklist["failed_items"],
    }
    if commit:
        log_material_exception_audit(
            db,
            entity_type="BankPackageChecklist",
            entity_id=import_file_id,
            entity_code=checklist["import_file_code"],
            authority_info=authority,
            affected_fields=affected_fields,
            blocking_reasons=checklist["blocking_reasons"],
            notes=notes,
            old_status=checklist["status"],
            extra_new_data=extra_data,
        )
    else:
        approved_by = authority["approved_by"]
        approved_at_iso = datetime.now(timezone.utc).isoformat()
        unique_fields = list(dict.fromkeys(str(f) for f in affected_fields if f))
        meta: Dict[str, Any] = {
            "manager_override": True,
            "approved_by": approved_by,
            "approved_by_role": authority["approved_by_role"],
            "approved_at": approved_at_iso,
            "reason": authority["reason"],
            "notes": (notes or "").strip() or None,
            "affected_fields": unique_fields,
            "blocking_reasons": list(checklist["blocking_reasons"] or []),
            "last_edited_by": None,
            "same_as_last_editor": False,
        }
        meta.update(extra_data)
        db.add(
            AuditLog(
                entity_type="BankPackageChecklist",
                entity_id=import_file_id,
                entity_code=checklist["import_file_code"],
                action="MATERIAL_EXCEPTION_APPROVED",
                performed_by=approved_by,
                old_values=json.dumps({"status": checklist["status"], "affected_fields": unique_fields}, default=str),
                new_values=json.dumps(meta, default=str),
                changes_summary=(
                    f"Material discrepancy exception approved by {approved_by} "
                    f"({authority['approved_by_role']}) on {approved_at_iso[:10]}: "
                    f"{authority['reason']} | Fields: {', '.join(unique_fields) or 'N/A'} | "
                    f"same_as_last_editor=False"
                ),
            )
        )
        db.flush()
    return evaluate_bank_package_checklist(db, import_file_id)


def enforce_bank_package_for_form4_advance(
    db: Session,
    *,
    import_file_id: int,
    target_status: Optional[str],
    actor: Optional[Any] = None,
    user: Optional[str] = None,
    override_exception: bool = False,
    exception_reason: Optional[str] = None,
    notes: Optional[str] = None,
    strict_always: bool = True,
    already_advanced: bool = False,
    commit_override: bool = False,
) -> Optional[Dict[str, Any]]:
    """
    Enforce Bank Package Checklist before advancing Form 4 status across ALL paths:
    - An empty file (0 documents) is an INCOMPLETE bank package (`can_advance_form4 == False`).
    - Pre-existing records already received/accepted before the update (`already_advanced=True`)
      are not reopened.
    - Advancing into an advancing status is blocked unless the package is COMPLETE or a valid
      manager exception for the exact current `package_fingerprint` is recorded in `AuditLog`.
    """
    if already_advanced:
        return None

    norm_target = (target_status or "").strip()
    is_advancing = (
        norm_target.upper() in FORM4_ADVANCING_NAFEZA_STATUSES
        or norm_target in BANKING_ADVANCING_DOC_STATUSES
    )
    if not is_advancing:
        return None

    checklist = evaluate_bank_package_checklist(db, import_file_id)
    if checklist["can_advance_form4"]:
        return checklist

    if override_exception:
        return record_bank_package_override(
            db,
            import_file_id=import_file_id,
            reason=exception_reason,
            actor=actor,
            user=user,
            notes=notes,
            commit=commit_override,
        )

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail={
            "error_code": "BANK_PACKAGE_INCOMPLETE",
            "message": "Cannot advance Form 4 on an incomplete bank package without a manager exception in AuditLog.",
            "import_file_id": import_file_id,
            "missing_items": checklist["missing_items"],
            "failed_items": checklist["failed_items"],
            "blocking_reasons": checklist["blocking_reasons"],
            "package_fingerprint": checklist["package_fingerprint"],
        },
    )
