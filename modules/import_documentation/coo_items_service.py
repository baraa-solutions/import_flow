"""
Batch 4A: EUR.1 / CoO line coverage, declared-totals comparison, EU-27 'revised rules' warning,
and commercial-invoice matching service.

Invariants:
- EUR.1 covers PREFERENTIAL lines only. Marking a NON_PREFERENTIAL line as INCLUDED raises
  422 EUR1_NON_PREF_INCLUDED blocking certificate review approval ONLY (never shipment progression).
- Declared weight & value on EUR.1 are compared ONLY against INCLUDED lines (not full shipment).
- EU-27 EUR.1 with eur1_revised_rules None or False emits non-blocking warning EUR1_REVISED_RULES_MISSING.
- CoO matches certificate items against active SupplierInvoiceLine rows on the import file.
"""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Sequence

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from modules.common.errors import CodedHTTPException
from modules.common.system_messages import msg, render_en
from modules.import_documentation.certificate_template_service import EU_27_COUNTRIES
from modules.import_documentation.model import (
    CertificateOfOriginReviewSession,
    CooCertificateItem,
)
from modules.purchase_orders.model import POLineItem, PurchaseOrder
from modules.supplier_invoices.model import SupplierInvoice, SupplierInvoiceLine
from modules.transport_locations.model import Country

_COO_NON_APPROVED_STATUSES = frozenset({"Correction Requested", "Correction_Requested", "Rejected"})

INCLUSION_STATUS_VALUES = ("INCLUDED", "EXPLICITLY_EXCLUDED", "NOT_MENTIONED")
LINE_PREFERENTIAL_VALUES = ("PREFERENTIAL", "NON_PREFERENTIAL", "UNDETERMINED")

EU_27_ISO2 = frozenset({
    "AT", "BE", "BG", "CY", "CZ", "DE", "DK", "EE", "ES", "FI",
    "FR", "GR", "HR", "HU", "IE", "IT", "LT", "LU", "LV", "MT",
    "NL", "PL", "PT", "RO", "SE", "SI", "SK", "EU",
})


def is_eur1_certificate(certificate_type: Optional[str]) -> bool:
    upper = (certificate_type or "").upper().strip()
    return "EUR.1" in upper or "EUR1" in upper or upper == "EUR"


def is_eu27_origin(country: Optional[str], db: Optional[Session] = None) -> bool:
    """True when origin country belongs to EU-27 (reuses EU_27_COUNTRIES + ISO-2 codes)."""
    raw = (country or "").strip()
    if not raw:
        return False
    token = raw.split(" - ")[0].strip() if " - " in raw else raw
    if token.upper() in EU_27_ISO2:
        return True
    low = raw.lower()
    if any(low == eu or (len(eu) > 2 and eu in low) for eu in EU_27_COUNTRIES):
        return True
    if db is not None:
        c = (
            db.query(Country)
            .filter(
                (Country.country_name.ilike(raw))
                | (Country.country_name_ar == raw)
                | (Country.country_code.ilike(token)),
                Country.is_active == True,  # noqa: E712
            )
            .first()
        )
        if c and c.country_code and c.country_code.strip().upper() in EU_27_ISO2:
            return True
    return False


def _norm_hs(value: Optional[str]) -> str:
    return "".join(ch for ch in (value or "") if ch.isdigit())


def _get_review_or_404(db: Session, coo_review_id: int) -> CertificateOfOriginReviewSession:
    review = (
        db.query(CertificateOfOriginReviewSession)
        .filter(
            CertificateOfOriginReviewSession.coo_review_id == coo_review_id,
            CertificateOfOriginReviewSession.is_active == True,  # noqa: E712
        )
        .first()
    )
    if not review:
        raise CodedHTTPException(
            status.HTTP_404_NOT_FOUND,
            "COO_ITEM_NOT_FOUND",
            render_en("COO_ITEM_NOT_FOUND", {"item_id": coo_review_id}, "note"),
            item_id=coo_review_id,
        )
    return review


def _active_items(db: Session, coo_review_id: int) -> List[CooCertificateItem]:
    return (
        db.query(CooCertificateItem)
        .filter(
            CooCertificateItem.coo_review_id == coo_review_id,
            CooCertificateItem.is_active == True,  # noqa: E712
        )
        .order_by(CooCertificateItem.id.asc())
        .all()
    )


def validate_eur1_approval_items(
    db: Session,
    coo_review_id: Optional[int],
    certificate_type: Optional[str],
    items: Optional[Sequence[Any]] = None,
) -> None:
    """
    Block EUR.1 certificate review approval if any NON_PREFERENTIAL line is marked INCLUDED.
    Raises HTTP 422 with code EUR1_NON_PREF_INCLUDED.
    Must NOT be called from shipment/import-file progression gates.
    """
    if not is_eur1_certificate(certificate_type):
        return

    rows: Sequence[Any]
    if items is not None:
        rows = items
    elif coo_review_id is not None:
        rows = _active_items(db, coo_review_id)
    else:
        return

    for row in rows:
        inc = (
            row.get("inclusion_status") if isinstance(row, dict) else getattr(row, "inclusion_status", None)
        )
        pref = (
            row.get("line_preferential_status")
            if isinstance(row, dict)
            else getattr(row, "line_preferential_status", None)
        )
        hs = (
            row.get("hs_code") if isinstance(row, dict) else getattr(row, "hs_code", None)
        ) or "UNKNOWN"
        if inc == "INCLUDED" and pref == "NON_PREFERENTIAL":
            raise CodedHTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "EUR1_NON_PREF_INCLUDED",
                render_en("EUR1_NON_PREF_INCLUDED", {"hs_code": hs}, "note"),
                hs_code=hs,
            )


def build_coo_review_warnings(
    db: Session,
    review: CertificateOfOriginReviewSession,
    *,
    items: Optional[Sequence[CooCertificateItem]] = None,
    weight_tolerance_pct: float = 1.0,
    value_tolerance_fx: float = 0.01,
) -> List[Dict[str, Any]]:
    """Build structured non-blocking warnings for EUR.1 totals (vs INCLUDED only) and EU-27 revised rules."""
    warnings: List[Dict[str, Any]] = []
    cert_items = list(items) if items is not None else _active_items(db, review.coo_review_id)
    included_items = [it for it in cert_items if it.inclusion_status == "INCLUDED"]

    if is_eur1_certificate(review.certificate_type):
        # 1. EU-27 "revised rules" warning (non-blocking)
        if is_eu27_origin(review.country_of_origin, db) and review.eur1_revised_rules is not True:
            origin_label = review.country_of_origin or "EU"
            m = msg("EUR1_REVISED_RULES_MISSING", origin_country=origin_label)
            warnings.append({
                "code": m.code,
                "severity": "WARNING",
                "origin_country": origin_label,
                "eur1_revised_rules": review.eur1_revised_rules,
                "message": render_en(m.code, m.params, "note"),
                "params": m.params,
            })

        # 2. Declared totals vs INCLUDED lines ONLY (including empty INCLUDED set -> 0)
        if review.declared_total_weight_kg is not None:
            included_weight = round(
                sum(float(it.line_weight_kg or 0.0) for it in included_items), 4
            )
            declared_weight = float(review.declared_total_weight_kg)
            denom = max(abs(declared_weight), abs(included_weight), 1e-9)
            diff_pct = abs(declared_weight - included_weight) / denom * 100.0
            if abs(declared_weight - included_weight) > 1e-6 and diff_pct > weight_tolerance_pct:
                m = msg(
                    "EUR1_TOTALS_MISMATCH",
                    field="weight_kg",
                    declared=round(declared_weight, 2),
                    included_sum=round(included_weight, 2),
                )
                warnings.append({
                    "code": m.code,
                    "severity": "WARNING",
                    "field": "weight_kg",
                    "declared": round(declared_weight, 4),
                    "included_sum": included_weight,
                    "diff": round(declared_weight - included_weight, 4),
                    "message": render_en(m.code, m.params, "note"),
                    "params": m.params,
                })

        if review.declared_total_value_fx is not None:
            included_value = sum(
                (Decimal(str(it.line_value_fx or 0)) for it in included_items),
                Decimal("0.00"),
            )
            declared_value = Decimal(str(review.declared_total_value_fx))
            if abs(declared_value - included_value) > Decimal(str(value_tolerance_fx)):
                m = msg(
                    "EUR1_TOTALS_MISMATCH",
                    field="value_fx",
                    declared=float(round(declared_value, 2)),
                    included_sum=float(round(included_value, 2)),
                )
                warnings.append({
                    "code": m.code,
                    "severity": "WARNING",
                    "field": "value_fx",
                    "declared": float(round(declared_value, 2)),
                    "included_sum": float(round(included_value, 2)),
                    "diff": float(round(declared_value - included_value, 2)),
                    "message": render_en(m.code, m.params, "note"),
                    "params": m.params,
                })

    return warnings


def build_coo_invoice_matching_summary(
    db: Session,
    review: CertificateOfOriginReviewSession,
    *,
    items: Optional[Sequence[CooCertificateItem]] = None,
) -> Dict[str, Any]:
    """Compare certificate items against active SupplierInvoiceLines on the same import file."""
    cert_items = list(items) if items is not None else _active_items(db, review.coo_review_id)
    invoice_lines: List[SupplierInvoiceLine] = []
    if review.import_file_id:
        invoice_lines = (
            db.query(SupplierInvoiceLine)
            .join(SupplierInvoice, SupplierInvoiceLine.invoice_id == SupplierInvoice.invoice_id)
            .filter(
                SupplierInvoice.import_file_id == review.import_file_id,
                SupplierInvoice.is_active == True,  # noqa: E712
                SupplierInvoice.approval_status.notin_(["SUPERSEDED", "CANCELLED"]),
            )
            .all()
        )

    inv_by_id = {ln.invoice_line_id: ln for ln in invoice_lines}
    inv_by_hs: Dict[str, List[SupplierInvoiceLine]] = {}
    for ln in invoice_lines:
        hs_key = _norm_hs(ln.hs_code)
        if hs_key:
            inv_by_hs.setdefault(hs_key, []).append(ln)

    matched_inv_ids: set[int] = set()
    matched_count = 0
    unmatched_items: List[Dict[str, Any]] = []
    origin_mismatches: List[Dict[str, Any]] = []

    for it in cert_items:
        target_ln: Optional[SupplierInvoiceLine] = None
        if it.invoice_line_id and it.invoice_line_id in inv_by_id:
            target_ln = inv_by_id[it.invoice_line_id]
        else:
            hs_key = _norm_hs(it.hs_code)
            candidates = [
                ln for ln in (inv_by_hs.get(hs_key, []) if hs_key else [])
                if ln.invoice_line_id not in matched_inv_ids
            ]
            if candidates:
                target_ln = candidates[0]

        if target_ln is None:
            unmatched_items.append({
                "id": it.id,
                "hs_code": it.hs_code,
                "item_description": it.item_description,
                "inclusion_status": it.inclusion_status,
            })
            continue

        matched_count += 1
        matched_inv_ids.add(target_ln.invoice_line_id)
        item_origin = (it.origin_country_code or "").strip().upper()
        inv_origin = (target_ln.origin_country_code or "").strip().upper()
        if item_origin and inv_origin and item_origin != inv_origin:
            origin_mismatches.append({
                "item_id": it.id,
                "invoice_line_id": target_ln.invoice_line_id,
                "hs_code": it.hs_code or target_ln.hs_code,
                "certificate_origin": item_origin,
                "invoice_origin": inv_origin,
            })

    unmatched_invoice_lines = [
        {
            "invoice_line_id": ln.invoice_line_id,
            "invoice_id": ln.invoice_id,
            "hs_code": ln.hs_code,
            "origin_country_code": ln.origin_country_code,
            "description_en": ln.description_en,
        }
        for ln in invoice_lines
        if ln.invoice_line_id not in matched_inv_ids
    ]

    return {
        "total_certificate_items": len(cert_items),
        "total_invoice_lines": len(invoice_lines),
        "matched_count": matched_count,
        "unmatched_items": unmatched_items,
        "unmatched_invoice_lines": unmatched_invoice_lines,
        "origin_mismatches": origin_mismatches,
        "is_fully_matched": (
            len(unmatched_items) == 0
            and len(unmatched_invoice_lines) == 0
            and len(origin_mismatches) == 0
            and (len(cert_items) > 0 or len(invoice_lines) == 0)
        ),
    }


def evaluate_coo_items_summary(
    db: Session,
    review: CertificateOfOriginReviewSession,
) -> Dict[str, Any]:
    cert_items = _active_items(db, review.coo_review_id)
    included = [it for it in cert_items if it.inclusion_status == "INCLUDED"]
    excluded = [it for it in cert_items if it.inclusion_status == "EXPLICITLY_EXCLUDED"]
    not_mentioned = [it for it in cert_items if it.inclusion_status == "NOT_MENTIONED"]

    included_weight = round(sum(float(it.line_weight_kg or 0.0) for it in included), 4)
    included_value = float(
        round(
            sum((Decimal(str(it.line_value_fx or 0)) for it in included), Decimal("0.00")),
            2,
        )
    )
    has_blocking_eur1_violation = is_eur1_certificate(review.certificate_type) and any(
        it.line_preferential_status == "NON_PREFERENTIAL" for it in included
    )
    warnings = build_coo_review_warnings(db, review, items=cert_items)
    invoice_matching = build_coo_invoice_matching_summary(db, review, items=cert_items)

    return {
        "coo_review_id": review.coo_review_id,
        "certificate_type": review.certificate_type,
        "country_of_origin": review.country_of_origin,
        "eur1_revised_rules": review.eur1_revised_rules,
        "declared_total_weight_kg": review.declared_total_weight_kg,
        "declared_total_value_fx": (
            float(review.declared_total_value_fx)
            if review.declared_total_value_fx is not None
            else None
        ),
        "declared_currency_code": review.declared_currency_code,
        "counts": {
            "total": len(cert_items),
            "included": len(included),
            "explicitly_excluded": len(excluded),
            "not_mentioned": len(not_mentioned),
        },
        "included_totals": {
            "weight_kg": included_weight,
            "value_fx": included_value,
        },
        "has_blocking_eur1_violation": has_blocking_eur1_violation,
        "warnings": warnings,
        "invoice_matching": invoice_matching,
    }


def _assert_review_unlocked(review: CertificateOfOriginReviewSession) -> None:
    if not review.is_draft and review.status not in _COO_NON_APPROVED_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"دراسة شهادة المنشأ ({review.coo_review_code}) معتمدة ومقفلة: "
                "لا يمكن تعديل أو حذف بنودها بعد الاعتماد."
            ),
        )


def _validate_item_links(
    db: Session,
    review: CertificateOfOriginReviewSession,
    po_line_item_id: Optional[int],
    invoice_line_id: Optional[int],
) -> None:
    if po_line_item_id is not None:
        row = (
            db.query(POLineItem.item_id, PurchaseOrder.import_file_id)
            .join(PurchaseOrder, POLineItem.po_id == PurchaseOrder.po_id)
            .filter(POLineItem.item_id == po_line_item_id)
            .first()
        )
        if not row or (
            review.import_file_id is not None and row[1] != review.import_file_id
        ):
            raise CodedHTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "COO_ITEM_INVALID_LINK",
                render_en("COO_ITEM_INVALID_LINK", {"field": "po_line_item_id", "ref_id": po_line_item_id}, "note"),
                field="po_line_item_id",
                ref_id=po_line_item_id,
            )
    if invoice_line_id is not None:
        row = (
            db.query(SupplierInvoiceLine.invoice_line_id, SupplierInvoice.import_file_id)
            .join(SupplierInvoice, SupplierInvoiceLine.invoice_id == SupplierInvoice.invoice_id)
            .filter(SupplierInvoiceLine.invoice_line_id == invoice_line_id)
            .first()
        )
        if not row or (
            review.import_file_id is not None and row[1] != review.import_file_id
        ):
            raise CodedHTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "COO_ITEM_INVALID_LINK",
                render_en("COO_ITEM_INVALID_LINK", {"field": "invoice_line_id", "ref_id": invoice_line_id}, "note"),
                field="invoice_line_id",
                ref_id=invoice_line_id,
            )


def replace_coo_items_service(
    db: Session,
    coo_review_id: int,
    items: Sequence[Any],
    *,
    declared_total_weight_kg: Optional[float] = None,
    declared_total_value_fx: Optional[Decimal] = None,
    declared_currency_code: Optional[str] = None,
    eur1_revised_rules: Optional[bool] = None,
    update_header_fields: bool = False,
    header_fields_set: Optional[set[str]] = None,
    user: Optional[str] = None,
) -> Dict[str, Any]:
    """Replace active certificate items for a review session and optionally update declared totals."""
    review = _get_review_or_404(db, coo_review_id)
    _assert_review_unlocked(review)
    now = datetime.now(timezone.utc)
    actor = user or "System"

    # Validate links upfront before mutating
    for raw in items:
        _validate_item_links(db, review, raw.po_line_item_id, raw.invoice_line_id)

    # Soft-deactivate previous active rows
    for old_item in _active_items(db, coo_review_id):
        old_item.is_active = False
        old_item.updated_at = now
        old_item.updated_by = actor

    for raw in items:
        db.add(
            CooCertificateItem(
                coo_review_id=coo_review_id,
                po_line_item_id=raw.po_line_item_id,
                invoice_line_id=raw.invoice_line_id,
                hs_code=raw.hs_code,
                item_description=raw.item_description,
                origin_country_code=raw.origin_country_code,
                inclusion_status=raw.inclusion_status,
                line_preferential_status=raw.line_preferential_status,
                line_weight_kg=raw.line_weight_kg,
                line_value_fx=raw.line_value_fx,
                notes=raw.notes,
                is_active=True,
                created_at=now,
                updated_at=now,
                created_by=actor,
                updated_by=actor,
            )
        )

    if update_header_fields:
        fields = header_fields_set
        if fields is not None:
            if "declared_total_weight_kg" in fields:
                review.declared_total_weight_kg = declared_total_weight_kg
            if "declared_total_value_fx" in fields:
                review.declared_total_value_fx = declared_total_value_fx
            if "declared_currency_code" in fields:
                review.declared_currency_code = (
                    declared_currency_code.strip().upper()[:3]
                    if declared_currency_code is not None
                    else None
                )
            if "eur1_revised_rules" in fields:
                review.eur1_revised_rules = eur1_revised_rules
        else:
            if declared_total_weight_kg is not None:
                review.declared_total_weight_kg = declared_total_weight_kg
            if declared_total_value_fx is not None:
                review.declared_total_value_fx = declared_total_value_fx
            if declared_currency_code is not None:
                review.declared_currency_code = declared_currency_code.strip().upper()[:3]
            if eur1_revised_rules is not None:
                review.eur1_revised_rules = eur1_revised_rules
        review.updated_at = now
        review.updated_by = actor

    db.commit()
    db.refresh(review)
    return list_coo_items_service(db, coo_review_id)


def list_coo_items_service(db: Session, coo_review_id: int) -> Dict[str, Any]:
    review = _get_review_or_404(db, coo_review_id)
    cert_items = _active_items(db, coo_review_id)
    return {
        "coo_review_id": coo_review_id,
        "items": [
            {
                "id": it.id,
                "coo_review_id": it.coo_review_id,
                "po_line_item_id": it.po_line_item_id,
                "invoice_line_id": it.invoice_line_id,
                "hs_code": it.hs_code,
                "item_description": it.item_description,
                "origin_country_code": it.origin_country_code,
                "inclusion_status": it.inclusion_status,
                "line_preferential_status": it.line_preferential_status,
                "line_weight_kg": it.line_weight_kg,
                "line_value_fx": float(it.line_value_fx) if it.line_value_fx is not None else None,
                "notes": it.notes,
                "is_active": it.is_active,
            }
            for it in cert_items
        ],
        "summary": evaluate_coo_items_summary(db, review),
    }


def delete_coo_item_service(
    db: Session,
    coo_review_id: int,
    item_id: int,
    *,
    user: Optional[str] = None,
) -> Dict[str, Any]:
    review = _get_review_or_404(db, coo_review_id)
    _assert_review_unlocked(review)
    item = (
        db.query(CooCertificateItem)
        .filter(
            CooCertificateItem.id == item_id,
            CooCertificateItem.coo_review_id == coo_review_id,
            CooCertificateItem.is_active == True,  # noqa: E712
        )
        .first()
    )
    if not item:
        raise CodedHTTPException(
            status.HTTP_404_NOT_FOUND,
            "COO_ITEM_NOT_FOUND",
            render_en("COO_ITEM_NOT_FOUND", {"item_id": item_id}, "note"),
            item_id=item_id,
        )
    item.is_active = False
    item.updated_at = datetime.now(timezone.utc)
    item.updated_by = user or "System"
    db.commit()
    return {"deleted": True, "id": item_id, "coo_review_id": coo_review_id}


def get_coo_validation_summary_service(db: Session, coo_review_id: int) -> Dict[str, Any]:
    review = _get_review_or_404(db, coo_review_id)
    return evaluate_coo_items_summary(db, review)
