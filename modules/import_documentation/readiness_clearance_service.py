"""
D19: 7-Document Readiness / Supplier Upload Clearance Service (PR-6B).

Derives the readiness status of the canonical 7-document set automatically from
their real stage approval tables (zero duplicated manual status entry):
  1. COC_COI            <- InspectionCertificateReviewSession
  2. HBL_MBL            <- DraftBLReviewSession (and/or DraftAwbReviewSession when air)
  3. EUR1               <- CertificateOfOriginReviewSession (certificate_type == 'EUR.1')
  4. COO                <- CertificateOfOriginReviewSession (certificate_type != 'EUR.1')
  5. COMMERCIAL_INVOICE <- POPackingReconciliationSession / SupplierInvoice
  6. PACKING_LIST       <- POPackingReconciliationSession / PackingList
  7. E_INVOICE          <- CargoXStandardInvoiceReviewSession

All stored writes (DB columns, AuditLog, SystemNotification) remain strictly English / coded.
"""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from modules.air_freight.model import DraftAwbReviewSession
from modules.audit_logs.model import AuditLog
from modules.cargox.model import CargoXStandardInvoiceReviewSession
from modules.common.system_messages import msg, render_en
from modules.import_documentation.certificate_template_service import EU_27_COUNTRIES
from modules.import_documentation.material_exception_authority import (
    validate_manager_override_authority,
)
from modules.import_documentation.model import (
    CertificateOfOriginReviewSession,
    DocumentReadinessClearance,
    DocumentReadinessWaiver,
    DraftBLReviewSession,
    InspectionCertificateReviewSession,
    POPackingReconciliationSession,
    READINESS_DOC_KEYS,
    ShipmentDocumentItem,
    ShipmentDocumentVersion,
)
from modules.import_files.model import ImportFile
from modules.import_requirements.model import ImportRequirementAssessment
from modules.notifications.model import SystemNotification
from modules.packing_lists.model import PackingList
from modules.supplier_invoices.model import SupplierInvoice
from modules.users.model import User

# Precompiled boundary-aware patterns for EU-27 countries/codes (reusing canonical EU_27_COUNTRIES).
# Prevents false positives like "neutral" or "reunion" matching "eu".
_EU_MATCH_PATTERNS = tuple(
    re.compile(rf"(?<!\w){re.escape(entry.strip().lower())}(?!\w)", re.IGNORECASE)
    for entry in EU_27_COUNTRIES
    if entry and entry.strip()
)

# Boundary-aware patterns for ShipmentDocumentItem.doc_name -> canonical readiness category.
# Prevents false positives like "cable", "table", "public", "blank", "billing" matching "bl".
_BL_DOC_RE = re.compile(
    r"(?<![a-z0-9])(?:b/l|b\.l\.|bl|hbl|mbl|bill\s+of\s+lading)(?![a-z0-9])",
    re.IGNORECASE,
)
_AWB_DOC_RE = re.compile(
    r"(?<![a-z0-9])(?:awb|hawb|mawb|air\s*waybill)(?![a-z0-9])",
    re.IGNORECASE,
)
_EUR1_DOC_RE = re.compile(
    r"(?<![a-z0-9])(?:eur\.?\s*1|eur-1)(?![a-z0-9])",
    re.IGNORECASE,
)
_COO_DOC_RE = re.compile(
    r"(?<![a-z0-9])(?:coo|certificate\s+of\s+origin|origin\s+certificate)(?![a-z0-9])",
    re.IGNORECASE,
)
_INSP_DOC_RE = re.compile(
    r"(?<![a-z0-9])(?:coc|coi|voc|ilac|inspection|conformity)(?![a-z0-9])",
    re.IGNORECASE,
)
_EINV_DOC_RE = re.compile(
    r"(?<![a-z0-9])(?:e-?invoice|cargox|standard\s+invoice)(?![a-z0-9])",
    re.IGNORECASE,
)
_INV_PACK_DOC_RE = re.compile(
    r"(?<![a-z0-9])(?:commercial\s+invoice|invoice|packing\s+list|packing)(?![a-z0-9])",
    re.IGNORECASE,
)


def _is_eu_origin_text(origin_text: str) -> bool:
    if not origin_text:
        return False
    return any(pat.search(origin_text) for pat in _EU_MATCH_PATTERNS)


def _snapshot_without_arabic_labels(docs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Strip localized Arabic display labels before persisting snapshot JSON to DB."""
    return [{k: v for k, v in d.items() if k != "label_ar"} for d in docs]

_APPROVED_BL_STATUSES = frozenset({"APPROVED", "FINAL"})
_REVISION_BL_STATUSES = frozenset({"REVISION_REQUIRED", "REJECTED"})
_APPROVED_CERT_STATUSES = frozenset({"APPROVED", "DISCREPANCY_ACCEPTED"})
_REVISION_CERT_STATUSES = frozenset({"CORRECTION REQUESTED", "REJECTED"})
_APPROVED_INSP_STATUSES = frozenset({"APPROVED", "DISCREPANCY_ACCEPTED"})
_REVISION_INSP_STATUSES = frozenset({"CORRECTION REQUESTED", "REJECTED"})
_APPROVED_EINVOICE_STATUSES = frozenset({"APPROVED"})
_REVISION_EINVOICE_STATUSES = frozenset({"REJECTED_NEEDS_MODIFICATION"})


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(val: Any) -> Optional[str]:
    if val is None:
        return None
    return val.isoformat() if hasattr(val, "isoformat") else str(val)


def _require_import_file(db: Session, import_file_id: int) -> ImportFile:
    imp_file = (
        db.query(ImportFile)
        .filter(ImportFile.import_file_id == import_file_id, ImportFile.is_active == True)  # noqa: E712
        .first()
    )
    if imp_file is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Import file {import_file_id} not found.",
        )
    return imp_file


def _normalize_doc_key(doc_key: str) -> str:
    norm = (doc_key or "").strip().upper()
    if norm not in READINESS_DOC_KEYS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid doc_key '{doc_key}'. Allowed: {', '.join(READINESS_DOC_KEYS)}.",
        )
    return norm


def _is_eur1_type(cert_type: Optional[str]) -> bool:
    t = (cert_type or "").strip().upper()
    return t in ("EUR.1", "EUR1", "EUR-1") or "EUR.1" in t or "EUR1" in t


def _determine_system_required_map(
    db: Session,
    imp_file: ImportFile,
    assessment: Optional[ImportRequirementAssessment],
) -> Dict[str, bool]:
    """Determine whether the system considers each of the 7 documents required (fail-safe True)."""
    origin_text = " ".join(
        str(v or "")
        for v in (
            assessment.country_of_origin if assessment else None,
            getattr(imp_file, "country_of_origin", None),
            getattr(imp_file, "origin_country", None),
        )
    ).lower()
    is_eu = _is_eu_origin_text(origin_text)
    coo_type_is_eur1 = bool(assessment and _is_eur1_type(assessment.coo_type))

    if assessment is None:
        # Fail-safe: when no regulatory assessment exists, treat core docs and origin/inspection as required.
        # EUR.1 is required for EU-origin shipments; non-EU defaults keep COO required.
        return {
            "COC_COI": True,
            "HBL_MBL": True,
            "EUR1": is_eu,
            "COO": True,
            "COMMERCIAL_INVOICE": True,
            "PACKING_LIST": True,
            "E_INVOICE": True,
        }

    eur1_req = bool(assessment.coo_required and (coo_type_is_eur1 or is_eu))
    coo_req = bool(assessment.coo_required and not coo_type_is_eur1)
    return {
        "COC_COI": bool(assessment.inspection_required),
        "HBL_MBL": True,
        "EUR1": eur1_req,
        "COO": coo_req,
        "COMMERCIAL_INVOICE": True,
        "PACKING_LIST": True,
        "E_INVOICE": True,
    }


def _active_waivers_by_doc(db: Session, import_file_id: int) -> Dict[str, DocumentReadinessWaiver]:
    rows = (
        db.query(DocumentReadinessWaiver)
        .filter(
            DocumentReadinessWaiver.import_file_id == import_file_id,
            DocumentReadinessWaiver.is_active == True,  # noqa: E712
            DocumentReadinessWaiver.revoked_at.is_(None),
        )
        .order_by(DocumentReadinessWaiver.waiver_id.desc())
        .all()
    )
    by_doc: Dict[str, DocumentReadinessWaiver] = {}
    for row in rows:
        by_doc.setdefault(row.doc_key, row)
    return by_doc


def _compute_fingerprint(
    import_file_id: int,
    docs: List[Dict[str, Any]],
    doc_versions: List[Tuple[int, int, Optional[str], bool]],
    waivers: Dict[str, DocumentReadinessWaiver],
) -> str:
    payload = {
        "import_file_id": import_file_id,
        "docs": [
            {
                "doc_key": d["doc_key"],
                "status": d["status"],
                "source_record_id": d["source_record_id"],
                "source_status": d["source_status"],
                "source_updated_at": d["source_updated_at"],
                "waiver_id": d["waiver"]["waiver_id"] if d.get("waiver") else None,
            }
            for d in docs
        ],
        "shipment_doc_versions": sorted(
            [
                {"doc_id": doc_id, "version_id": ver_id, "sha256": sha or "", "is_current": bool(curr)}
                for doc_id, ver_id, sha, curr in doc_versions
            ],
            key=lambda x: (x["doc_id"], x["version_id"]),
        ),
        "waivers": sorted(
            [
                {"waiver_id": w.waiver_id, "doc_key": w.doc_key, "version": w.version}
                for w in waivers.values()
            ],
            key=lambda x: x["waiver_id"],
        ),
    }
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _waiver_dict(w: Optional[DocumentReadinessWaiver]) -> Optional[Dict[str, Any]]:
    if w is None:
        return None
    return {
        "waiver_id": w.waiver_id,
        "doc_key": w.doc_key,
        "reason": w.reason,
        "system_considers_required": bool(w.system_considers_required),
        "requested_by": w.requested_by,
        "approved_by": w.approved_by,
        "approved_by_role": w.approved_by_role,
        "approved_at": _iso(w.approved_at),
    }


def _build_doc_entry(
    *,
    doc_key: str,
    label_en: str,
    label_ar: str,
    derived_status: str,
    system_required: bool,
    source_table: str,
    source_record_id: Optional[int],
    source_code: Optional[str],
    source_status: Optional[str],
    source_updated_at: Any,
    stage_route: str,
    import_file_id: int,
    notes: Optional[str] = None,
    pending_items: Optional[List[str]] = None,
    waiver: Optional[DocumentReadinessWaiver] = None,
    manifest_ref: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    effective_status = "NOT_APPLICABLE" if waiver is not None else derived_status
    effective_pending = [] if waiver is not None else list(pending_items or [])
    effective_notes = f"Waived: {waiver.reason}" if waiver is not None else (notes or None)
    return {
        "doc_key": doc_key,
        "label_en": label_en,
        "label_ar": label_ar,
        "status": effective_status,
        "raw_stage_status": derived_status,
        "system_considers_required": bool(system_required),
        "source_table": source_table,
        "source_record_id": source_record_id,
        "source_code": source_code,
        "source_status": source_status,
        "source_updated_at": _iso(source_updated_at),
        "stage_link": {
            "module": "import_documentation",
            "route": stage_route,
            "record_id": source_record_id,
            "import_file_id": import_file_id,
        },
        "notes": effective_notes,
        "pending_items": effective_pending,
        "waiver": _waiver_dict(waiver),
        "manifest_ref": manifest_ref,
    }


def _collect_doc_versions_for_file(db: Session, import_file_id: int) -> List[Tuple[int, int, Optional[str], bool]]:
    rows = (
        db.query(
            ShipmentDocumentVersion.document_id,
            ShipmentDocumentVersion.version_id,
            ShipmentDocumentVersion.sha256_hash,
            ShipmentDocumentVersion.is_current,
        )
        .join(
            ShipmentDocumentItem,
            ShipmentDocumentItem.document_id == ShipmentDocumentVersion.document_id,
        )
        .filter(
            ShipmentDocumentItem.import_file_id == import_file_id,
            ShipmentDocumentItem.is_active == True,  # noqa: E712
            ShipmentDocumentVersion.is_active == True,  # noqa: E712
        )
        .all()
    )
    return [(int(r[0]), int(r[1]), r[2], bool(r[3])) for r in rows]


def _collect_manifest_files(
    db: Session,
    import_file_id: int,
    docs: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    manifest: List[Dict[str, Any]] = []
    for d in docs:
        if d["status"] == "FINAL_APPROVED" and d.get("manifest_ref"):
            manifest.append(d["manifest_ref"])
    ship_docs = (
        db.query(ShipmentDocumentItem)
        .filter(
            ShipmentDocumentItem.import_file_id == import_file_id,
            ShipmentDocumentItem.is_active == True,  # noqa: E712
        )
        .order_by(ShipmentDocumentItem.document_id.asc())
        .all()
    )
    if ship_docs:
        doc_ids = [sd.document_id for sd in ship_docs]
        current_versions = {
            v.document_id: v
            for v in db.query(ShipmentDocumentVersion)
            .filter(
                ShipmentDocumentVersion.document_id.in_(doc_ids),
                ShipmentDocumentVersion.is_current == True,  # noqa: E712
                ShipmentDocumentVersion.is_active == True,  # noqa: E712
            )
            .all()
        }
        for sd in ship_docs:
            ver = current_versions.get(sd.document_id)
            manifest.append(
                {
                    "document_id": sd.document_id,
                    "document_code": sd.document_code,
                    "doc_name": sd.doc_name,
                    "doc_number": sd.doc_number,
                    "version_number": ver.version_number if ver else None,
                    "file_name": ver.file_name if ver else None,
                    "sha256_hash": ver.sha256_hash if ver else None,
                }
            )
    return manifest


def _build_supplier_message_drafts(
    imp_file: ImportFile,
    manifest: List[Dict[str, Any]],
    *,
    is_exception: bool,
    exception_reason: Optional[str] = None,
) -> Tuple[str, str]:
    file_code = imp_file.import_file_code or imp_file.custom_file_number or f"IMP-{imp_file.import_file_id}"
    acid = imp_file.acid_number or "PENDING"
    file_lines_en = [
        f"- {m.get('doc_key') or m.get('doc_name')}: {m.get('file_name') or m.get('document_code') or m.get('source_code') or 'N/A'}"
        for m in manifest
    ]
    files_block = "\n".join(file_lines_en) if file_lines_en else "- (No attached file versions listed)"
    exc_note_en = f"\nNote: Issued under dual-manager exception. Reason: {exception_reason}" if is_exception and exception_reason else ""
    exc_note_ar = f"\nملاحظة: صادر بموجب استثناء مديرين. السبب: {exception_reason}" if is_exception and exception_reason else ""
    draft_en = (
        f"Subject: Upload Clearance Granted — Import File {file_code} (ACID: {acid})\n\n"
        f"Dear Supplier,\n"
        f"Your shipping documents for import file {file_code} (ACID: {acid}) have been reviewed and cleared for upload.\n"
        f"Approved manifest:\n{files_block}{exc_note_en}\n\n"
        f"Please proceed with uploading the final approved documents only."
    )
    draft_ar = (
        f"الموضوع: إذن رفع المستندات — ملف الاستيراد {file_code} (ACID: {acid})\n\n"
        f"السادة الموردون،\n"
        f"تم اعتماد مراجعة مستندات الشحنة للملف {file_code} (ACID: {acid}) ونأذن لكم بالرفع.\n"
        f"قائمة الملفات المعتمدة:\n{files_block}{exc_note_ar}\n\n"
        f"يرجى رفع النسخ المعتمدة نهائياً فقط."
    )
    return draft_en, draft_ar


def evaluate_document_readiness(db: Session, import_file_id: int) -> Dict[str, Any]:
    """Compute live 7-document readiness state purely from stage tables + active waivers."""
    imp_file = _require_import_file(db, import_file_id)

    assessment = (
        db.query(ImportRequirementAssessment)
        .filter(
            ImportRequirementAssessment.import_file_id == import_file_id,
            ImportRequirementAssessment.is_active == True,  # noqa: E712
        )
        .order_by(ImportRequirementAssessment.assessment_id.desc())
        .first()
    )
    sys_req = _determine_system_required_map(db, imp_file, assessment)
    waivers = _active_waivers_by_doc(db, import_file_id)

    insp = (
        db.query(InspectionCertificateReviewSession)
        .filter(
            InspectionCertificateReviewSession.import_file_id == import_file_id,
            InspectionCertificateReviewSession.is_active == True,  # noqa: E712
        )
        .order_by(InspectionCertificateReviewSession.inspection_review_id.desc())
        .first()
    )
    bl = (
        db.query(DraftBLReviewSession)
        .filter(
            DraftBLReviewSession.import_file_id == import_file_id,
            DraftBLReviewSession.is_active == True,  # noqa: E712
        )
        .order_by(DraftBLReviewSession.bl_review_id.desc())
        .first()
    )
    awb = (
        db.query(DraftAwbReviewSession)
        .filter(
            DraftAwbReviewSession.import_file_id == import_file_id,
            DraftAwbReviewSession.is_active == True,  # noqa: E712
        )
        .order_by(DraftAwbReviewSession.awb_review_id.desc())
        .first()
    )
    coo_rows = (
        db.query(CertificateOfOriginReviewSession)
        .filter(
            CertificateOfOriginReviewSession.import_file_id == import_file_id,
            CertificateOfOriginReviewSession.is_active == True,  # noqa: E712
        )
        .order_by(CertificateOfOriginReviewSession.coo_review_id.desc())
        .all()
    )
    eur1 = next((r for r in coo_rows if _is_eur1_type(r.certificate_type)), None)
    coo = next((r for r in coo_rows if not _is_eur1_type(r.certificate_type)), None)
    po_recon = (
        db.query(POPackingReconciliationSession)
        .filter(
            POPackingReconciliationSession.import_file_id == import_file_id,
            POPackingReconciliationSession.is_active == True,  # noqa: E712
        )
        .order_by(POPackingReconciliationSession.session_id.desc())
        .first()
    )
    sup_inv = (
        db.query(SupplierInvoice)
        .filter(
            SupplierInvoice.import_file_id == import_file_id,
            SupplierInvoice.is_active == True,  # noqa: E712
            SupplierInvoice.invoice_role.in_(("COMMERCIAL", "FINAL")),
            SupplierInvoice.approval_status.notin_(("SUPERSEDED", "CANCELLED")),
        )
        .order_by(SupplierInvoice.invoice_id.desc())
        .first()
    )
    packing_list = (
        db.query(PackingList)
        .filter(
            PackingList.import_file_id == import_file_id,
            PackingList.is_active == True,  # noqa: E712
            PackingList.status.notin_(("SUPERSEDED", "CANCELLED")),
        )
        .order_by(PackingList.packing_list_id.desc())
        .first()
    )
    einv = (
        db.query(CargoXStandardInvoiceReviewSession)
        .filter(
            CargoXStandardInvoiceReviewSession.import_file_id == import_file_id,
            CargoXStandardInvoiceReviewSession.is_active == True,  # noqa: E712
        )
        .order_by(CargoXStandardInvoiceReviewSession.session_id.desc())
        .first()
    )

    docs: List[Dict[str, Any]] = []

    # 1. COC_COI
    if insp is None:
        coc_status, coc_pending, coc_notes = "PENDING", ["Inspection certificate review session not created."], None
        coc_manifest = None
    else:
        st_up = (insp.status or "").strip().upper()
        if st_up == "WAIVED_NOT_REQUIRED":
            coc_status, coc_pending = "NOT_APPLICABLE", []
        elif st_up in _APPROVED_INSP_STATUSES and not insp.has_critical_mismatch:
            coc_status, coc_pending = "FINAL_APPROVED", []
        elif st_up in _REVISION_INSP_STATUSES or insp.has_discrepancies or insp.has_critical_mismatch:
            coc_status = "NEEDS_REVISION_OR_MATCH"
            coc_pending = ["Inspection certificate has unresolved discrepancies or requires revision."]
        else:
            coc_status = "PENDING"
            coc_pending = [f"Inspection certificate status is '{insp.status}', awaiting final approval."]
        coc_notes = insp.override_reason
        coc_manifest = {
            "doc_key": "COC_COI",
            "source_code": insp.inspection_review_code,
            "reference_no": insp.certificate_number,
        }
    docs.append(
        _build_doc_entry(
            doc_key="COC_COI",
            label_en="CoC / COI Inspection Certificate",
            label_ar="شهادة الفحص والتطابق (CoC/COI)",
            derived_status=coc_status,
            system_required=sys_req["COC_COI"],
            source_table="inspection_certificate_review_sessions",
            source_record_id=insp.inspection_review_id if insp else None,
            source_code=insp.inspection_review_code if insp else None,
            source_status=insp.status if insp else None,
            source_updated_at=insp.updated_at if insp else None,
            stage_route="/import-documentation/inspection-review",
            import_file_id=import_file_id,
            notes=coc_notes,
            pending_items=coc_pending,
            waiver=waivers.get("COC_COI"),
            manifest_ref=coc_manifest,
        )
    )

    # 2. HBL_MBL (uses Draft AWB when air shipment and no Draft B/L exists)
    is_air = (getattr(imp_file, "shipment_mode", "") or "").strip().upper() == "AIR"
    if bl is not None or not is_air:
        if bl is None:
            bl_status, bl_pending, bl_notes, bl_manifest = "PENDING", ["Draft B/L review session not created."], None, None
        else:
            st_up = (bl.status or "").strip().upper()
            if st_up in _APPROVED_BL_STATUSES and not bl.has_blocking_mismatch and (bl.open_discrepancies_count or 0) == 0:
                bl_status, bl_pending = "FINAL_APPROVED", []
            elif st_up in _REVISION_BL_STATUSES or bl.has_blocking_mismatch or (bl.open_discrepancies_count or 0) > 0:
                bl_status = "NEEDS_REVISION_OR_MATCH"
                bl_pending = list(bl.blocking_reasons or []) or ["Draft B/L has open discrepancies or blocking mismatches."]
            else:
                bl_status = "PENDING"
                bl_pending = [f"Draft B/L status is '{bl.status}', awaiting final dual approval."]
            bl_notes = bl.importer_approval_notes or bl.broker_approval_notes
            bl_manifest = {
                "doc_key": "HBL_MBL",
                "source_code": bl.bl_review_code,
                "reference_no": bl.hbl_no or bl.mbl_no or bl.draft_bl_number,
            }
        docs.append(
            _build_doc_entry(
                doc_key="HBL_MBL",
                label_en="HBL / MBL Draft Bill of Lading",
                label_ar="مسودة بوليصة الشحن (HBL/MBL)",
                derived_status=bl_status,
                system_required=sys_req["HBL_MBL"],
                source_table="draft_bl_review_sessions",
                source_record_id=bl.bl_review_id if bl else None,
                source_code=bl.bl_review_code if bl else None,
                source_status=bl.status if bl else None,
                source_updated_at=bl.updated_at if bl else None,
                stage_route="/import-documentation/draft-bl-review",
                import_file_id=import_file_id,
                notes=bl_notes,
                pending_items=bl_pending,
                waiver=waivers.get("HBL_MBL"),
                manifest_ref=bl_manifest,
            )
        )
    else:
        if awb is None:
            awb_status, awb_pending, awb_manifest = "PENDING", ["Draft AWB review session not created."], None
        else:
            st_up = (awb.status or "").strip().upper()
            if st_up in _APPROVED_BL_STATUSES and not getattr(awb, "has_blocking_mismatch", False):
                awb_status, awb_pending = "FINAL_APPROVED", []
            elif st_up in _REVISION_BL_STATUSES or getattr(awb, "has_blocking_mismatch", False):
                awb_status, awb_pending = "NEEDS_REVISION_OR_MATCH", ["Draft AWB has unresolved discrepancies."]
            else:
                awb_status, awb_pending = "PENDING", [f"Draft AWB status is '{awb.status}', awaiting approval."]
            awb_manifest = {
                "doc_key": "HBL_MBL",
                "source_code": getattr(awb, "awb_review_code", None),
                "reference_no": getattr(awb, "awb_number", None),
            }
        docs.append(
            _build_doc_entry(
                doc_key="HBL_MBL",
                label_en="HBL / MBL / AWB Transport Document",
                label_ar="مسودة بوليصة الشحن (HBL/MBL/AWB)",
                derived_status=awb_status,
                system_required=sys_req["HBL_MBL"],
                source_table="draft_awb_review_sessions",
                source_record_id=awb.awb_review_id if awb else None,
                source_code=getattr(awb, "awb_review_code", None) if awb else None,
                source_status=awb.status if awb else None,
                source_updated_at=getattr(awb, "updated_at", None) if awb else None,
                stage_route="/air-freight/draft-awb-review",
                import_file_id=import_file_id,
                pending_items=awb_pending,
                waiver=waivers.get("HBL_MBL"),
                manifest_ref=awb_manifest,
            )
        )

    # 3. EUR1
    def _eval_origin_cert(
        doc_key: str,
        label_en: str,
        label_ar: str,
        row: Optional[CertificateOfOriginReviewSession],
    ) -> Dict[str, Any]:
        if row is None:
            st, pend, notes, man = "PENDING", [f"{label_en} review session not created."], None, None
        else:
            st_up = (row.status or "").strip().upper()
            if st_up in _APPROVED_CERT_STATUSES and not row.has_critical_mismatch:
                st, pend = "FINAL_APPROVED", []
            elif st_up in _REVISION_CERT_STATUSES or row.has_discrepancies or row.has_critical_mismatch:
                st = "NEEDS_REVISION_OR_MATCH"
                pend = [f"{label_en} has discrepancies or requires correction."]
            else:
                st = "PENDING"
                pend = [f"{label_en} status is '{row.status}', awaiting approval."]
            notes = row.override_reason
            man = {
                "doc_key": doc_key,
                "source_code": row.coo_review_code,
                "reference_no": row.certificate_number,
            }
        return _build_doc_entry(
            doc_key=doc_key,
            label_en=label_en,
            label_ar=label_ar,
            derived_status=st,
            system_required=sys_req[doc_key],
            source_table="certificate_of_origin_review_sessions",
            source_record_id=row.coo_review_id if row else None,
            source_code=row.coo_review_code if row else None,
            source_status=row.status if row else None,
            source_updated_at=row.updated_at if row else None,
            stage_route="/import-documentation/coo-review",
            import_file_id=import_file_id,
            notes=notes,
            pending_items=pend,
            waiver=waivers.get(doc_key),
            manifest_ref=man,
        )

    docs.append(_eval_origin_cert("EUR1", "EUR.1 Movement Certificate", "شهادة يورو 1 (EUR.1)", eur1))
    # 4. COO
    docs.append(_eval_origin_cert("COO", "Certificate of Origin (COO)", "شهادة المنشأ (COO)", coo))

    # 5. COMMERCIAL_INVOICE
    if po_recon is not None and po_recon.final_invoice_number:
        overall_up = (po_recon.overall_status or "").strip().upper()
        if po_recon.is_safe_for_certification and overall_up in ("FULLY_MATCHED", "APPROVED") and (po_recon.critical_discrepancies_count or 0) == 0:
            inv_st, inv_pend = "FINAL_APPROVED", []
        elif (po_recon.critical_discrepancies_count or 0) > 0 or not po_recon.is_safe_for_certification:
            inv_st = "NEEDS_REVISION_OR_MATCH"
            inv_pend = [f"PO reconciliation status is '{po_recon.overall_status}' with {po_recon.critical_discrepancies_count or 0} critical discrepancies."]
        else:
            inv_st, inv_pend = "PENDING", [f"PO reconciliation status is '{po_recon.overall_status}', awaiting approval."]
        inv_src_table, inv_src_id, inv_src_code, inv_src_status, inv_src_upd, inv_notes = (
            "po_packing_reconciliation_sessions",
            po_recon.session_id,
            po_recon.session_code,
            po_recon.overall_status,
            po_recon.updated_at,
            po_recon.notes,
        )
        inv_manifest = {
            "doc_key": "COMMERCIAL_INVOICE",
            "source_code": po_recon.session_code,
            "reference_no": po_recon.final_invoice_number,
        }
    elif sup_inv is not None:
        st_up = (sup_inv.approval_status or "").strip().upper()
        if st_up == "APPROVED":
            inv_st, inv_pend = "FINAL_APPROVED", []
        elif st_up == "NEEDS_REVIEW":
            inv_st, inv_pend = "NEEDS_REVISION_OR_MATCH", ["Supplier invoice requires review."]
        else:
            inv_st, inv_pend = "PENDING", [f"Supplier invoice status is '{sup_inv.approval_status}'."]
        inv_src_table, inv_src_id, inv_src_code, inv_src_status, inv_src_upd, inv_notes = (
            "supplier_invoices",
            sup_inv.invoice_id,
            sup_inv.invoice_number,
            sup_inv.approval_status,
            sup_inv.updated_at,
            getattr(sup_inv, "notes", None),
        )
        inv_manifest = {
            "doc_key": "COMMERCIAL_INVOICE",
            "source_code": sup_inv.invoice_number,
            "reference_no": sup_inv.invoice_number,
        }
    else:
        inv_st, inv_pend = "PENDING", ["Commercial invoice reconciliation / supplier invoice not recorded."]
        inv_src_table, inv_src_id, inv_src_code, inv_src_status, inv_src_upd, inv_notes, inv_manifest = (
            "po_packing_reconciliation_sessions", None, None, None, None, None, None
        )
    docs.append(
        _build_doc_entry(
            doc_key="COMMERCIAL_INVOICE",
            label_en="Commercial Invoice",
            label_ar="الفاتورة التجارية",
            derived_status=inv_st,
            system_required=sys_req["COMMERCIAL_INVOICE"],
            source_table=inv_src_table,
            source_record_id=inv_src_id,
            source_code=inv_src_code,
            source_status=inv_src_status,
            source_updated_at=inv_src_upd,
            stage_route="/import-documentation/po-reconciliation",
            import_file_id=import_file_id,
            notes=inv_notes,
            pending_items=inv_pend,
            waiver=waivers.get("COMMERCIAL_INVOICE"),
            manifest_ref=inv_manifest,
        )
    )

    # 6. PACKING_LIST
    if po_recon is not None and (po_recon.final_packing_list_number or (po_recon.total_packages or 0) > 0):
        overall_up = (po_recon.overall_status or "").strip().upper()
        if po_recon.is_safe_for_certification and overall_up in ("FULLY_MATCHED", "APPROVED") and (po_recon.critical_discrepancies_count or 0) == 0:
            pl_st, pl_pend = "FINAL_APPROVED", []
        elif (po_recon.critical_discrepancies_count or 0) > 0 or not po_recon.is_safe_for_certification:
            pl_st = "NEEDS_REVISION_OR_MATCH"
            pl_pend = [f"Packing list reconciliation status is '{po_recon.overall_status}' with unresolved discrepancies."]
        else:
            pl_st, pl_pend = "PENDING", [f"Packing list reconciliation status is '{po_recon.overall_status}'."]
        pl_src_table, pl_src_id, pl_src_code, pl_src_status, pl_src_upd, pl_notes = (
            "po_packing_reconciliation_sessions",
            po_recon.session_id,
            po_recon.session_code,
            po_recon.overall_status,
            po_recon.updated_at,
            po_recon.notes,
        )
        pl_manifest = {
            "doc_key": "PACKING_LIST",
            "source_code": po_recon.session_code,
            "reference_no": po_recon.final_packing_list_number,
        }
    elif packing_list is not None:
        st_up = (packing_list.status or "").strip().upper()
        if st_up == "CONFIRMED":
            pl_st, pl_pend = "FINAL_APPROVED", []
        else:
            pl_st, pl_pend = "PENDING", [f"Packing list status is '{packing_list.status}'."]
        pl_src_table, pl_src_id, pl_src_code, pl_src_status, pl_src_upd, pl_notes = (
            "packing_lists",
            packing_list.packing_list_id,
            packing_list.packing_list_number,
            packing_list.status,
            packing_list.updated_at,
            packing_list.notes,
        )
        pl_manifest = {
            "doc_key": "PACKING_LIST",
            "source_code": packing_list.packing_list_number,
            "reference_no": packing_list.packing_list_number,
        }
    else:
        pl_st, pl_pend = "PENDING", ["Packing list reconciliation / confirmed packing list not recorded."]
        pl_src_table, pl_src_id, pl_src_code, pl_src_status, pl_src_upd, pl_notes, pl_manifest = (
            "po_packing_reconciliation_sessions", None, None, None, None, None, None
        )
    docs.append(
        _build_doc_entry(
            doc_key="PACKING_LIST",
            label_en="Packing List",
            label_ar="قائمة التعبئة",
            derived_status=pl_st,
            system_required=sys_req["PACKING_LIST"],
            source_table=pl_src_table,
            source_record_id=pl_src_id,
            source_code=pl_src_code,
            source_status=pl_src_status,
            source_updated_at=pl_src_upd,
            stage_route="/import-documentation/po-reconciliation",
            import_file_id=import_file_id,
            notes=pl_notes,
            pending_items=pl_pend,
            waiver=waivers.get("PACKING_LIST"),
            manifest_ref=pl_manifest,
        )
    )

    # 7. E_INVOICE (CargoX Standard Invoice)
    if einv is None:
        einv_st, einv_pend, einv_notes, einv_manifest = "PENDING", ["CargoX e-invoice review session not created."], None, None
    else:
        st_up = (einv.status or "").strip().upper()
        if st_up in _APPROVED_EINVOICE_STATUSES and not einv.has_critical_mismatch:
            einv_st, einv_pend = "FINAL_APPROVED", []
        elif st_up in _REVISION_EINVOICE_STATUSES or einv.has_discrepancies or einv.has_critical_mismatch:
            einv_st = "NEEDS_REVISION_OR_MATCH"
            einv_pend = ["E-invoice has discrepancies or requires modification."]
        else:
            einv_st = "PENDING"
            einv_pend = [f"E-invoice status is '{einv.status}', awaiting approval."]
        einv_notes = einv.discrepancy_override_reason or einv.notes
        einv_manifest = {
            "doc_key": "E_INVOICE",
            "source_code": einv.session_code,
            "reference_no": einv.invoice_number,
        }
    docs.append(
        _build_doc_entry(
            doc_key="E_INVOICE",
            label_en="Electronic Invoice (CargoX)",
            label_ar="الفاتورة الإلكترونية (CargoX)",
            derived_status=einv_st,
            system_required=sys_req["E_INVOICE"],
            source_table="cargox_standard_invoice_sessions",
            source_record_id=einv.session_id if einv else None,
            source_code=einv.session_code if einv else None,
            source_status=einv.status if einv else None,
            source_updated_at=einv.updated_at if einv else None,
            stage_route="/cargox/standard-invoice",
            import_file_id=import_file_id,
            notes=einv_notes,
            pending_items=einv_pend,
            waiver=waivers.get("E_INVOICE"),
            manifest_ref=einv_manifest,
        )
    )

    blocking_docs = [
        {
            "doc_key": d["doc_key"],
            "status": d["status"],
            "pending_items": d["pending_items"],
        }
        for d in docs
        if d["status"] not in ("FINAL_APPROVED", "NOT_APPLICABLE")
    ]
    all_ready = len(blocking_docs) == 0

    doc_versions = _collect_doc_versions_for_file(db, import_file_id)
    fingerprint = _compute_fingerprint(import_file_id, docs, doc_versions, waivers)
    manifest = _collect_manifest_files(db, import_file_id, docs)

    latest_clearance = (
        db.query(DocumentReadinessClearance)
        .filter(
            DocumentReadinessClearance.import_file_id == import_file_id,
            DocumentReadinessClearance.is_active == True,  # noqa: E712
        )
        .order_by(DocumentReadinessClearance.clearance_id.desc())
        .first()
    )
    clearance_info = None
    if latest_clearance is not None:
        is_stale = (
            latest_clearance.status in ("ISSUED", "EXCEPTION_ISSUED")
            and latest_clearance.source_version_fingerprint != fingerprint
        )
        clearance_info = {
            "clearance_id": latest_clearance.clearance_id,
            "clearance_code": latest_clearance.clearance_code,
            "status": latest_clearance.status,
            "is_stale": is_stale,
            "is_exception": bool(latest_clearance.is_exception),
            "exception_reason": latest_clearance.exception_reason,
            "approved_by_1": latest_clearance.approved_by_1,
            "approved_by_1_role": latest_clearance.approved_by_1_role,
            "approved_by_2": latest_clearance.approved_by_2,
            "approved_by_2_role": latest_clearance.approved_by_2_role,
            "approved_at": _iso(latest_clearance.approved_at),
            "revoked_reason": latest_clearance.revoked_reason,
            "revoked_at": _iso(latest_clearance.revoked_at),
            "source_version_fingerprint": latest_clearance.source_version_fingerprint,
            "supplier_message_draft": latest_clearance.supplier_message_draft,
        }

    return {
        "import_file_id": import_file_id,
        "import_file_code": imp_file.import_file_code or imp_file.custom_file_number,
        "all_ready": all_ready,
        "readiness_status": "READY" if all_ready else "BLOCKED",
        "source_version_fingerprint": fingerprint,
        "documents": docs,
        "blocking_docs": blocking_docs,
        "manifest_files": manifest,
        "active_clearance": clearance_info,
    }


def _revoke_existing_active_clearances(
    db: Session,
    import_file_id: int,
    *,
    reason: str,
    actor: str,
    new_fingerprint: Optional[str] = None,
    force: bool = False,
    emit_notification: bool = True,
) -> int:
    rows = (
        db.query(DocumentReadinessClearance)
        .filter(
            DocumentReadinessClearance.import_file_id == import_file_id,
            DocumentReadinessClearance.is_active == True,  # noqa: E712
            DocumentReadinessClearance.status.in_(("ISSUED", "EXCEPTION_ISSUED")),
        )
        .all()
    )
    if not rows:
        return 0
    imp_file = (
        db.query(ImportFile)
        .filter(ImportFile.import_file_id == import_file_id)
        .first()
    )
    imp_file_code = (
        (imp_file.import_file_code or imp_file.custom_file_number)
        if imp_file is not None
        else f"IMP-{import_file_id}"
    )
    now = _utc_now()
    revoked_count = 0
    for row in rows:
        if not force and new_fingerprint is not None and row.source_version_fingerprint == new_fingerprint:
            continue
        old_status = row.status
        row.status = "REVOKED"
        row.revoked_reason = reason
        row.revoked_at = now
        row.updated_at = now
        row.updated_by = actor
        row.version = (row.version or 1) + 1
        revoked_count += 1

        db.add(
            AuditLog(
                entity_type="DocumentReadinessClearance",
                entity_id=row.clearance_id,
                entity_code=row.clearance_code,
                action="READINESS_CLEARANCE_REVOKED",
                changes_summary=(
                    f"Readiness clearance {row.clearance_code} revoked ({old_status} -> REVOKED): {reason}"
                ),
                old_values=json.dumps({"status": old_status}, ensure_ascii=True),
                new_values=json.dumps(
                    {
                        "status": "REVOKED",
                        "revoked_reason": reason,
                        "revoked_at": now.isoformat(),
                    },
                    ensure_ascii=True,
                ),
                import_file_id=import_file_id,
                performed_by=actor,
                performed_at=now,
            )
        )
        if emit_notification:
            rev_msg = msg(
                "DOC_READINESS_CLEARANCE_REVOKED",
                clearance_code=row.clearance_code,
                import_file_code=imp_file_code,
                reason=reason,
            )
            db.add(
                SystemNotification(
                    title=render_en(rev_msg.code, rev_msg.params, "title"),
                    message=render_en(rev_msg.code, rev_msg.params, "body"),
                    msg_code=rev_msg.code,
                    msg_params=rev_msg.params,
                    severity="WARNING",
                    category="DOCUMENT_READINESS",
                    entity_type="DocumentReadinessClearance",
                    entity_id=row.clearance_id,
                    target_role="ALL",
                )
            )
    if revoked_count:
        db.flush()
    return revoked_count


def invalidate_readiness_clearance_for_file(
    db: Session,
    import_file_id: Optional[int],
    *,
    reason: str,
    actor: str = "SYSTEM",
    emit_notification: bool = True,
    force: bool = False,
    commit: bool = False,
) -> int:
    """Idempotently revoke active ISSUED/EXCEPTION_ISSUED clearances if file state changed."""
    if not import_file_id:
        return 0
    # Fast-exit when no active clearance exists so unrelated flows incur minimal overhead.
    has_active = (
        db.query(DocumentReadinessClearance.clearance_id)
        .filter(
            DocumentReadinessClearance.import_file_id == import_file_id,
            DocumentReadinessClearance.is_active == True,  # noqa: E712
            DocumentReadinessClearance.status.in_(("ISSUED", "EXCEPTION_ISSUED")),
        )
        .first()
    )
    if has_active is None:
        return 0

    current_fp = None
    if not force:
        try:
            current_fp = evaluate_document_readiness(db, import_file_id)["source_version_fingerprint"]
        except HTTPException:
            force = True

    count = _revoke_existing_active_clearances(
        db,
        import_file_id,
        reason=reason,
        actor=actor,
        new_fingerprint=current_fp,
        force=force,
        emit_notification=emit_notification,
    )
    if count and commit:
        db.commit()
    return count


def reset_approved_sessions_for_document_change(
    db: Session,
    doc: ShipmentDocumentItem,
    *,
    reason: str,
    actor: str = "SYSTEM",
) -> int:
    """When a new binary version/rollback touches a linked ShipmentDocumentItem, drop affected
    approved review session(s) out of FINAL/APPROVED so readiness immediately reflects re-review."""
    if not doc.import_file_id:
        return 0
    name = (doc.doc_name or "").strip().lower()
    now = _utc_now()
    changed = 0
    matched_any = False

    if _BL_DOC_RE.search(name):
        matched_any = True
        sessions = (
            db.query(DraftBLReviewSession)
            .filter(
                DraftBLReviewSession.import_file_id == doc.import_file_id,
                DraftBLReviewSession.is_active == True,  # noqa: E712
                DraftBLReviewSession.status.in_(("APPROVED", "FINAL", "Approved")),
            )
            .all()
        )
        for s in sessions:
            s.status = "REVIEWED_PENDING_APPROVAL"
            s.stage = "Stage 2: Revision Required"
            s.importer_approval_status = "Pending"
            s.broker_approval_status = "Pending"
            s.updated_at = now
            s.updated_by = actor
            changed += 1

    if _AWB_DOC_RE.search(name):
        matched_any = True
        awb_sessions = (
            db.query(DraftAwbReviewSession)
            .filter(
                DraftAwbReviewSession.import_file_id == doc.import_file_id,
                DraftAwbReviewSession.is_active == True,  # noqa: E712
                DraftAwbReviewSession.status.in_(("APPROVED", "FINAL", "Approved")),
            )
            .all()
        )
        for s in awb_sessions:
            s.status = "REVISION_REQUIRED"
            s.updated_at = now
            s.updated_by = actor
            changed += 1

    is_eur1_match = bool(_EUR1_DOC_RE.search(name))
    is_coo_match = bool(_COO_DOC_RE.search(name))
    if is_eur1_match or is_coo_match:
        matched_any = True
        sessions = (
            db.query(CertificateOfOriginReviewSession)
            .filter(
                CertificateOfOriginReviewSession.import_file_id == doc.import_file_id,
                CertificateOfOriginReviewSession.is_active == True,  # noqa: E712
                CertificateOfOriginReviewSession.status.in_(("Approved", "APPROVED", "Discrepancy_Accepted")),
            )
            .all()
        )
        for s in sessions:
            if is_eur1_match and not is_coo_match and not _is_eur1_type(s.certificate_type):
                continue
            if is_coo_match and not is_eur1_match and _is_eur1_type(s.certificate_type):
                continue
            s.status = "Correction Requested"
            s.updated_at = now
            s.updated_by = actor
            changed += 1

    if _INSP_DOC_RE.search(name):
        matched_any = True
        sessions = (
            db.query(InspectionCertificateReviewSession)
            .filter(
                InspectionCertificateReviewSession.import_file_id == doc.import_file_id,
                InspectionCertificateReviewSession.is_active == True,  # noqa: E712
                InspectionCertificateReviewSession.status.in_(("Approved", "APPROVED", "Discrepancy_Accepted")),
            )
            .all()
        )
        for s in sessions:
            s.status = "Correction Requested"
            s.updated_at = now
            s.updated_by = actor
            changed += 1

    if _INV_PACK_DOC_RE.search(name) and not _EINV_DOC_RE.search(name):
        matched_any = True
        sessions = (
            db.query(POPackingReconciliationSession)
            .filter(
                POPackingReconciliationSession.import_file_id == doc.import_file_id,
                POPackingReconciliationSession.is_active == True,  # noqa: E712
            )
            .all()
        )
        for s in sessions:
            if (s.overall_status or "").upper() in ("FULLY_MATCHED", "APPROVED") and s.is_safe_for_certification:
                s.overall_status = "PENDING_REVIEW"
                s.is_safe_for_certification = False
                s.updated_at = now
                s.updated_by = actor
                changed += 1

    if _EINV_DOC_RE.search(name):
        matched_any = True
        sessions = (
            db.query(CargoXStandardInvoiceReviewSession)
            .filter(
                CargoXStandardInvoiceReviewSession.import_file_id == doc.import_file_id,
                CargoXStandardInvoiceReviewSession.is_active == True,  # noqa: E712
                CargoXStandardInvoiceReviewSession.status == "APPROVED",
            )
            .all()
        )
        for s in sessions:
            s.status = "UNDER_REVIEW"
            s.updated_at = now
            s.updated_by = actor
            changed += 1

    if changed:
        db.flush()
    if matched_any:
        invalidate_readiness_clearance_for_file(
            db,
            doc.import_file_id,
            reason=reason,
            actor=actor,
            force=True,
            emit_notification=True,
            commit=False,
        )
    return changed


def create_readiness_waiver_service(
    db: Session,
    *,
    import_file_id: int,
    doc_key: str,
    reason: Optional[str],
    actor_user: User,
) -> Dict[str, Any]:
    """Create a reasoned 'NOT_APPLICABLE' waiver for one of the 7 documents."""
    imp_file = _require_import_file(db, import_file_id)
    norm_key = _normalize_doc_key(doc_key)
    clean_reason = (reason or "").strip()
    if len(clean_reason) < 5:
        err = msg("DOC_READINESS_WAIVER_REASON_REQUIRED", doc_key=norm_key)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": err.code, "message": render_en(err.code, err.params, "note")},
        )

    assessment = (
        db.query(ImportRequirementAssessment)
        .filter(
            ImportRequirementAssessment.import_file_id == import_file_id,
            ImportRequirementAssessment.is_active == True,  # noqa: E712
        )
        .order_by(ImportRequirementAssessment.assessment_id.desc())
        .first()
    )
    sys_req = _determine_system_required_map(db, imp_file, assessment)
    system_considers_required = bool(sys_req.get(norm_key, True))

    approved_by = None
    approved_by_role = None
    approved_at = None
    now = _utc_now()
    actor_name = (actor_user.username or "UNKNOWN").strip()

    if system_considers_required:
        # Must be a manager with override authority (coded DOC_READINESS_WAIVER_MANAGER_REQUIRED on 403).
        try:
            auth_info = validate_manager_override_authority(
                db,
                reason=clean_reason,
                actor=actor_user,
            )
        except HTTPException as exc:
            if exc.status_code == status.HTTP_403_FORBIDDEN:
                err = msg("DOC_READINESS_WAIVER_MANAGER_REQUIRED", doc_key=norm_key)
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail={"code": err.code, "message": render_en(err.code, err.params, "note")},
                ) from exc
            raise
        approved_by = auth_info["approved_by"]
        approved_by_role = auth_info["approved_by_role"]
        approved_at = now

    # Supersede any existing active unrevoked waiver(s) for (import_file_id, doc_key)
    # so revoking the newest waiver never resurrects an older one.
    prior_waivers = (
        db.query(DocumentReadinessWaiver)
        .filter(
            DocumentReadinessWaiver.import_file_id == import_file_id,
            DocumentReadinessWaiver.doc_key == norm_key,
            DocumentReadinessWaiver.is_active == True,  # noqa: E712
            DocumentReadinessWaiver.revoked_at.is_(None),
        )
        .all()
    )
    for prior in prior_waivers:
        prior.is_active = False
        prior.revoked_at = now
        prior.revoked_by = actor_name
        prior.updated_at = now
        prior.updated_by = actor_name
        prior.version = (prior.version or 1) + 1
    if prior_waivers:
        db.flush()

    waiver = DocumentReadinessWaiver(
        import_file_id=import_file_id,
        doc_key=norm_key,
        reason=clean_reason,
        system_considers_required=system_considers_required,
        requested_by=actor_name,
        approved_by=approved_by,
        approved_by_role=approved_by_role,
        approved_at=approved_at,
        version=1,
        is_active=True,
        created_at=now,
        created_by=actor_name,
        updated_at=now,
        updated_by=actor_name,
    )
    db.add(waiver)
    db.flush()

    db.add(
        AuditLog(
            entity_type="DocumentReadinessWaiver",
            entity_id=waiver.waiver_id,
            entity_code=f"{norm_key}-{waiver.waiver_id}",
            action="READINESS_WAIVER_CREATED",
            changes_summary=(
                f"Document readiness waiver created for {norm_key} "
                f"(system_considers_required={system_considers_required}): {clean_reason}"
            ),
            new_values=json.dumps(_waiver_dict(waiver), ensure_ascii=True),
            import_file_id=import_file_id,
            performed_by=actor_name,
            performed_at=now,
        )
    )
    invalidate_readiness_clearance_for_file(
        db,
        import_file_id,
        reason=f"Waiver added for {norm_key}",
        actor=actor_name,
        force=True,
        emit_notification=True,
        commit=False,
    )
    db.commit()
    db.refresh(waiver)
    return _waiver_dict(waiver)  # type: ignore[return-value]


def revoke_readiness_waiver_service(
    db: Session,
    waiver_id: int,
    *,
    actor_user: User,
) -> Dict[str, Any]:
    """Soft-revoke a readiness waiver and invalidate any active clearance on the file."""
    waiver = (
        db.query(DocumentReadinessWaiver)
        .filter(
            DocumentReadinessWaiver.waiver_id == waiver_id,
            DocumentReadinessWaiver.is_active == True,  # noqa: E712
        )
        .first()
    )
    if waiver is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document readiness waiver {waiver_id} not found.",
        )

    now = _utc_now()
    actor_name = (actor_user.username or "UNKNOWN").strip()
    waiver.is_active = False
    waiver.revoked_at = now
    waiver.revoked_by = actor_name
    waiver.updated_at = now
    waiver.updated_by = actor_name
    waiver.version = (waiver.version or 1) + 1
    db.flush()

    db.add(
        AuditLog(
            entity_type="DocumentReadinessWaiver",
            entity_id=waiver.waiver_id,
            entity_code=f"{waiver.doc_key}-{waiver.waiver_id}",
            action="READINESS_WAIVER_REVOKED",
            changes_summary=f"Document readiness waiver revoked for {waiver.doc_key}.",
            import_file_id=waiver.import_file_id,
            performed_by=actor_name,
            performed_at=now,
        )
    )
    invalidate_readiness_clearance_for_file(
        db,
        waiver.import_file_id,
        reason=f"Waiver revoked for {waiver.doc_key}",
        actor=actor_name,
        force=True,
        emit_notification=True,
        commit=False,
    )
    db.commit()
    return {"waiver_id": waiver.waiver_id, "revoked": True, "doc_key": waiver.doc_key}


def issue_readiness_clearance_service(
    db: Session,
    *,
    import_file_id: int,
    actor_user: User,
) -> Dict[str, Any]:
    """Issue readiness clearance without exception when all non-N/A docs are FINAL_APPROVED."""
    imp_file = _require_import_file(db, import_file_id)
    readiness = evaluate_document_readiness(db, import_file_id)

    if not readiness["all_ready"]:
        blocking_keys = ", ".join(b["doc_key"] for b in readiness["blocking_docs"])
        err = msg(
            "DOC_READINESS_CLEARANCE_BLOCKED",
            import_file_code=imp_file.import_file_code or f"IMP-{import_file_id}",
            blocking_docs=blocking_keys,
        )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": err.code,
                "message": render_en(err.code, err.params, "note"),
                "blocking_docs": readiness["blocking_docs"],
            },
        )

    now = _utc_now()
    actor_name = (actor_user.username or "UNKNOWN").strip()
    draft_en, draft_ar = _build_supplier_message_drafts(
        imp_file, readiness["manifest_files"], is_exception=False
    )
    _revoke_existing_active_clearances(
        db,
        import_file_id,
        reason="Superseded by newly issued clearance",
        actor=actor_name,
        force=True,
        emit_notification=False,
    )
    clearance = DocumentReadinessClearance(
        clearance_code=f"DRC-{uuid.uuid4().hex[:8].upper()}",
        import_file_id=import_file_id,
        status="ISSUED",
        required_docs_snapshot=json.dumps(_snapshot_without_arabic_labels(readiness["documents"]), ensure_ascii=True),
        manifest_files_json=json.dumps(readiness["manifest_files"], ensure_ascii=True),
        supplier_message_draft=draft_en,
        is_exception=False,
        approved_by_1=actor_name,
        approved_at=now,
        source_version_fingerprint=readiness["source_version_fingerprint"],
        version=1,
        is_active=True,
        created_at=now,
        created_by=actor_name,
        updated_at=now,
        updated_by=actor_name,
    )
    db.add(clearance)
    db.flush()

    db.add(
        AuditLog(
            entity_type="DocumentReadinessClearance",
            entity_id=clearance.clearance_id,
            entity_code=clearance.clearance_code,
            action="READINESS_CLEARANCE_ISSUED",
            changes_summary=(
                f"Document readiness clearance {clearance.clearance_code} issued for "
                f"{imp_file.import_file_code or import_file_id}."
            ),
            new_values=json.dumps(
                {
                    "status": "ISSUED",
                    "is_exception": False,
                    "source_version_fingerprint": clearance.source_version_fingerprint,
                },
                ensure_ascii=True,
            ),
            import_file_id=import_file_id,
            performed_by=actor_name,
            performed_at=now,
        )
    )
    issued_msg = msg(
        "DOC_READINESS_CLEARANCE_ISSUED",
        clearance_code=clearance.clearance_code,
        import_file_code=imp_file.import_file_code or f"IMP-{import_file_id}",
    )
    db.add(
        SystemNotification(
            title=render_en(issued_msg.code, issued_msg.params, "title"),
            message=render_en(issued_msg.code, issued_msg.params, "body"),
            msg_code=issued_msg.code,
            msg_params=issued_msg.params,
            severity="INFO",
            category="DOCUMENT_READINESS",
            entity_type="DocumentReadinessClearance",
            entity_id=clearance.clearance_id,
            target_role="ALL",
        )
    )
    db.commit()
    db.refresh(clearance)
    return {
        "clearance_id": clearance.clearance_id,
        "clearance_code": clearance.clearance_code,
        "import_file_id": import_file_id,
        "status": clearance.status,
        "is_exception": False,
        "source_version_fingerprint": clearance.source_version_fingerprint,
        "manifest_files": readiness["manifest_files"],
        "supplier_message_draft": draft_en,
        "supplier_message_draft_en": draft_en,
        "supplier_message_draft_ar": draft_ar,
        "approved_at": _iso(clearance.approved_at),
    }


def _resolve_second_manager(
    db: Session,
    *,
    approver_2_user_id: Optional[int],
    approver_2_username: Optional[str],
) -> User:
    if approver_2_user_id is None and not (approver_2_username or "").strip():
        err = msg("DOC_READINESS_DUAL_MANAGER_REQUIRED")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": err.code, "message": render_en(err.code, err.params, "note")},
        )
    query = db.query(User).filter(User.is_active == True)  # noqa: E712
    if approver_2_user_id is not None:
        user2 = query.filter(User.user_id == approver_2_user_id).first()
    else:
        from sqlalchemy import func
        user2 = query.filter(func.lower(User.username) == (approver_2_username or "").strip().lower()).first()
    if user2 is None:
        err = msg("DOC_READINESS_DUAL_MANAGER_REQUIRED")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": err.code, "message": render_en(err.code, err.params, "note")},
        )
    return user2


def issue_readiness_clearance_exception_service(
    db: Session,
    *,
    import_file_id: int,
    actor_user: User,
    approver_2_user_id: Optional[int] = None,
    approver_2_username: Optional[str] = None,
    exception_reason: Optional[str] = None,
) -> Dict[str, Any]:
    """Issue readiness clearance by exception with 2 DISTINCT DB-verified active managers + reason."""
    imp_file = _require_import_file(db, import_file_id)

    # 1. Verify manager 1 (authenticated caller) authority server-side.
    auth1 = validate_manager_override_authority(
        db,
        reason="AUTHORITY_PRECHECK",
        actor=actor_user,
    )
    # 2. Verify manager 2 strictly from DB User table (never client-claimed role strings!).
    user2 = _resolve_second_manager(
        db,
        approver_2_user_id=approver_2_user_id,
        approver_2_username=approver_2_username,
    )
    auth2 = validate_manager_override_authority(
        db,
        reason="AUTHORITY_PRECHECK",
        actor=user2,
    )

    # 3. Strictly distinct managers (case-insensitive, NO admin self-dual-approval bypass).
    if auth1["approved_by"].strip().lower() == auth2["approved_by"].strip().lower():
        err = msg("DOC_READINESS_DUAL_MANAGER_REQUIRED")
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": err.code, "message": render_en(err.code, err.params, "note")},
        )

    # 4. Require justification >= 5 chars.
    clean_reason = (exception_reason or "").strip()
    if len(clean_reason) < 5:
        err = msg("DOC_READINESS_DUAL_MANAGER_REQUIRED")
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": err.code, "message": render_en(err.code, err.params, "note")},
        )

    readiness = evaluate_document_readiness(db, import_file_id)
    now = _utc_now()
    draft_en, draft_ar = _build_supplier_message_drafts(
        imp_file,
        readiness["manifest_files"],
        is_exception=True,
        exception_reason=clean_reason,
    )
    _revoke_existing_active_clearances(
        db,
        import_file_id,
        reason="Superseded by newly issued exception clearance",
        actor=auth1["approved_by"],
        force=True,
        emit_notification=False,
    )
    clearance = DocumentReadinessClearance(
        clearance_code=f"DRC-{uuid.uuid4().hex[:8].upper()}",
        import_file_id=import_file_id,
        status="EXCEPTION_ISSUED",
        required_docs_snapshot=json.dumps(_snapshot_without_arabic_labels(readiness["documents"]), ensure_ascii=True),
        manifest_files_json=json.dumps(readiness["manifest_files"], ensure_ascii=True),
        supplier_message_draft=draft_en,
        is_exception=True,
        exception_reason=clean_reason,
        approved_by_1=auth1["approved_by"],
        approved_by_1_role=auth1["approved_by_role"],
        approved_by_2=auth2["approved_by"],
        approved_by_2_role=auth2["approved_by_role"],
        approved_at=now,
        source_version_fingerprint=readiness["source_version_fingerprint"],
        version=1,
        is_active=True,
        created_at=now,
        created_by=auth1["approved_by"],
        updated_at=now,
        updated_by=auth1["approved_by"],
    )
    db.add(clearance)
    db.flush()

    db.add(
        AuditLog(
            entity_type="DocumentReadinessClearance",
            entity_id=clearance.clearance_id,
            entity_code=clearance.clearance_code,
            action="READINESS_CLEARANCE_EXCEPTION_ISSUED",
            changes_summary=(
                f"Exception readiness clearance {clearance.clearance_code} issued by "
                f"{auth1['approved_by']} ({auth1['approved_by_role']}) and "
                f"{auth2['approved_by']} ({auth2['approved_by_role']}). Reason: {clean_reason}"
            ),
            new_values=json.dumps(
                {
                    "status": "EXCEPTION_ISSUED",
                    "is_exception": True,
                    "exception_reason": clean_reason,
                    "approved_by_1": auth1["approved_by"],
                    "approved_by_1_role": auth1["approved_by_role"],
                    "approved_by_2": auth2["approved_by"],
                    "approved_by_2_role": auth2["approved_by_role"],
                    "blocking_docs": readiness["blocking_docs"],
                },
                ensure_ascii=True,
            ),
            import_file_id=import_file_id,
            performed_by=auth1["approved_by"],
            performed_at=now,
        )
    )
    exc_msg = msg(
        "DOC_READINESS_CLEARANCE_EXCEPTION_ISSUED",
        clearance_code=clearance.clearance_code,
        import_file_code=imp_file.import_file_code or f"IMP-{import_file_id}",
        approved_by_1=auth1["approved_by"],
        approved_by_2=auth2["approved_by"],
        reason=clean_reason,
    )
    db.add(
        SystemNotification(
            title=render_en(exc_msg.code, exc_msg.params, "title"),
            message=render_en(exc_msg.code, exc_msg.params, "body"),
            msg_code=exc_msg.code,
            msg_params=exc_msg.params,
            severity="WARNING",
            category="DOCUMENT_READINESS",
            entity_type="DocumentReadinessClearance",
            entity_id=clearance.clearance_id,
            target_role="ALL",
        )
    )
    db.commit()
    db.refresh(clearance)
    return {
        "clearance_id": clearance.clearance_id,
        "clearance_code": clearance.clearance_code,
        "import_file_id": import_file_id,
        "status": clearance.status,
        "is_exception": True,
        "exception_reason": clean_reason,
        "approved_by_1": auth1["approved_by"],
        "approved_by_1_role": auth1["approved_by_role"],
        "approved_by_2": auth2["approved_by"],
        "approved_by_2_role": auth2["approved_by_role"],
        "source_version_fingerprint": clearance.source_version_fingerprint,
        "manifest_files": readiness["manifest_files"],
        "blocking_docs": readiness["blocking_docs"],
        "supplier_message_draft": draft_en,
        "supplier_message_draft_en": draft_en,
        "supplier_message_draft_ar": draft_ar,
        "approved_at": _iso(clearance.approved_at),
    }
