"""Service layer for DEC-EXT-06/07 Stage 2 (PR-1B) supplier invoices & all owner invoice rules."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from modules.audit_logs.service import AuditLogService
from modules.common import system_messages as sm
from modules.common.concurrency import begin_write_tx, cas_update
from modules.notifications.model import SystemNotification
from modules.smart_tasks.model import SmartTask
from modules.supplier_refunds.model import SupplierRefund

from .model import (
    BALANCE_ELIGIBLE_ROLES,
    PoLineInvoiceAllocation,
    SupplierInvoice,
    SupplierInvoiceCharge,
    SupplierInvoiceLine,
    SupplierInvoiceSwiftException,
)
from .repository import SupplierInvoicesRepository
from .schemas import (
    LegacyBackfillDryRunResponse,
    LegacyBackfillEntry,
    OpenBalanceAgingItem,
    OpenBalanceAgingResponse,
    PoLineInvoiceAllocationCreate,
    PoLineInvoiceAllocationUpdate,
    SpawnShortfallShipmentRequest,
    SupplierInvoiceChargeCreate,
    SupplierInvoiceChargeUpdate,
    SupplierInvoiceCreate,
    SupplierInvoiceLineCreate,
    SupplierInvoiceLineUpdate,
    SupplierInvoiceReviseRequest,
    SupplierInvoiceUpdate,
    SwiftOverrideRequest,
)
from .validators import (
    aging_bucket_for_days,
    normalize_currency_code,
    normalize_incoterm,
    normalize_invoice_number,
    normalize_uom_code,
    parse_legacy_date,
    round_money,
    si_error,
)

_ZERO = Decimal("0.00")
_UNSET = object()
_SPLIT_REQUIRED_INCOTERMS = frozenset({"CIF", "DDP"})
_EDITABLE_STATUSES = frozenset({"DRAFT", "NEEDS_REVIEW"})
_SWIFT_CHECK_ROLES = frozenset({"FINAL", "COMMERCIAL"})
_MISMATCH_CATEGORY = "INVOICE_SWIFT_MISMATCH"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _is_unique_violation(exc: IntegrityError) -> bool:
    return "unique" in str(getattr(exc, "orig", exc)).lower()


def _d(val: Any) -> Decimal:
    if val is None:
        return Decimal("0")
    if isinstance(val, Decimal):
        return val
    return Decimal(str(val))


def _iso(val: Any) -> Any:
    if isinstance(val, (datetime, date)):
        return val.isoformat()
    if isinstance(val, Decimal):
        return str(val)
    return val


def _invoice_snapshot(row: SupplierInvoice) -> Dict[str, Any]:
    return {
        "invoice_id": row.invoice_id,
        "supplier_id": row.supplier_id,
        "beneficiary_supplier_id": row.beneficiary_supplier_id,
        "import_file_id": row.import_file_id,
        "invoice_role": row.invoice_role,
        "invoice_number": row.invoice_number,
        "normalized_invoice_number": row.normalized_invoice_number,
        "revision_no": row.revision_no,
        "supersedes_invoice_id": row.supersedes_invoice_id,
        "parent_proforma_invoice_id": row.parent_proforma_invoice_id,
        "invoice_date": _iso(row.invoice_date),
        "currency_code": row.currency_code,
        "incoterm_code": row.incoterm_code,
        "subtotal_goods_fx": _iso(row.subtotal_goods_fx),
        "total_charges_fx": _iso(row.total_charges_fx),
        "total_discounts_fx": _iso(row.total_discounts_fx),
        "financing_markup_fx": _iso(row.financing_markup_fx),
        "advance_deducted_fx": _iso(row.advance_deducted_fx),
        "printed_total_fx": _iso(row.printed_total_fx),
        "computed_total_fx": _iso(row.computed_total_fx),
        "customs_total_fx": _iso(row.customs_total_fx),
        "approval_status": row.approval_status,
        "approved_by": row.approved_by,
        "missing_doc_flag": row.missing_doc_flag,
        "shortfall_resolution_type": row.shortfall_resolution_type,
        "version": row.version,
        "is_active": row.is_active,
    }


def compute_approved_final_invoice_balance(
    db: Session,
    supplier_id: int,
    *,
    currency_code: Optional[str] = None,
) -> Dict[str, Decimal]:
    """Sum approved non-PROFORMA relational supplier invoices per currency.

    Strictly enforces:
      - invoice_role IN ('COMMERCIAL','FINAL','CREDIT_NOTE','DEBIT_NOTE')
      - approval_status = 'APPROVED'
      - is_active = 1
    PROFORMA invoices are NEVER included in supplier balance.
    CREDIT_NOTE reduces the payable balance.
    """
    query = db.query(SupplierInvoice).filter(
        SupplierInvoice.supplier_id == supplier_id,
        SupplierInvoice.invoice_role.in_(BALANCE_ELIGIBLE_ROLES),
        SupplierInvoice.approval_status == "APPROVED",
        SupplierInvoice.is_active.is_(True),
    )
    if currency_code is not None:
        query = query.filter(SupplierInvoice.currency_code == currency_code.strip().upper())

    totals: Dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    for inv in query.all():
        amt = round_money(_d(inv.computed_total_fx))
        if inv.invoice_role == "CREDIT_NOTE":
            totals[inv.currency_code] -= amt
        else:
            totals[inv.currency_code] += amt
    return {ccy: round_money(val) for ccy, val in sorted(totals.items())}


def _compute_invoice_totals_values(
    invoice: SupplierInvoice,
    *,
    incoterm_override: Optional[str] = None,
    advance_override: Any = _UNSET,
    printed_override: Any = _UNSET,
    reset_advance_if_no_charges: bool = False,
) -> Tuple[Dict[str, Any], List[str]]:
    """Compute invoice totals dict and CIF/DDP split warnings without mutating the ORM row.

    NEVER invents or guesses missing freight/insurance splits on CIF/DDP invoices.
    Zero or negative FREIGHT/INSURANCE charges do NOT satisfy the split requirement.

    Owner policy (DECISIONS.md 2026-12-31 §2):
    - ``ADVANCE_DEDUCTION`` charges populate ``advance_deducted_fx`` (positive magnitude)
      and NEVER reduce ``total_discounts_fx``, ``computed_total_fx``, or ``customs_total_fx``.
    - ``customs_total_fx`` = goods + non-financing, non-advance charges (incl. origin-country tax)
      - commercial discounts - financing markup included in goods value.
    - Origin-country tax is NEVER excluded automatically or by estimate.
    """
    subtotal_goods = Decimal("0.00")
    total_charges = Decimal("0.00")
    total_charges_for_customs = Decimal("0.00")
    total_discounts = Decimal("0.00")
    financing_markup = Decimal("0.00")
    included_financing_markup = Decimal("0.00")
    advance_from_charges = Decimal("0.00")
    has_advance_charge = False

    for line in invoice.lines or []:
        if line.is_free_of_charge or line.line_kind == "FREE_OF_CHARGE":
            continue
        if line.line_total_fx is not None:
            line_amt = _d(line.line_total_fx)
        elif line.unit_price_fx is not None:
            line_amt = _d(line.quantity) * _d(line.unit_price_fx)
        else:
            line_amt = Decimal("0.00")

        if line_amt < _ZERO:
            raise si_error(422, "SUPPLIER_INVOICE_INVALID_REF")

        if line.line_kind == "DISCOUNT":
            total_discounts += abs(line_amt)
        elif line.line_kind == "CHARGE":
            total_charges += line_amt
            total_charges_for_customs += line_amt
        elif line.line_kind in ("GOODS", "SAMPLE", "OTHER"):
            subtotal_goods += line_amt

    positive_charge_types = set()
    for charge in invoice.charges or []:
        ctype = (charge.charge_type or "").upper()
        amt = _d(charge.amount_fx)
        if amt < _ZERO:
            raise si_error(422, "SUPPLIER_INVOICE_INVALID_REF")
        if amt > _ZERO:
            positive_charge_types.add(ctype)
        if ctype == "ADVANCE_DEDUCTION":
            has_advance_charge = True
            advance_from_charges += abs(amt)
        elif ctype == "DISCOUNT":
            total_discounts += abs(amt)
        elif ctype == "FINANCING_FEE":
            financing_markup += amt
            if not charge.is_included_in_goods_value:
                total_charges += amt
            else:
                included_financing_markup += amt
        else:
            if not charge.is_included_in_goods_value:
                total_charges += amt
                total_charges_for_customs += amt

    if has_advance_charge:
        advance_deducted = advance_from_charges
    elif advance_override is not _UNSET:
        advance_deducted = _d(advance_override)
    elif reset_advance_if_no_charges:
        advance_deducted = Decimal("0")
    else:
        advance_deducted = _d(invoice.advance_deducted_fx)
    if advance_deducted < _ZERO:
        raise si_error(422, "SUPPLIER_INVOICE_INVALID_REF")

    # A printed net includes origin tax, charges and commercial discounts.
    # Reconstruct the transaction value only once. A prepayment is neither a
    # variance against the proforma nor a discount on the goods.
    printed = invoice.printed_total_fx if printed_override is _UNSET else printed_override
    if printed is not None:
        computed_total = _d(printed) + advance_deducted
        customs_total = computed_total - financing_markup
    else:
        computed_total = subtotal_goods + total_charges - total_discounts
        customs_total = subtotal_goods + total_charges_for_customs - total_discounts - included_financing_markup
    if computed_total < advance_deducted or customs_total < _ZERO:
        raise si_error(422, "SUPPLIER_INVOICE_INVALID_REF")

    warnings: List[str] = []
    effective_incoterm = incoterm_override if incoterm_override is not None else invoice.incoterm_code
    incoterm = (effective_incoterm or "").strip().upper()
    if incoterm in _SPLIT_REQUIRED_INCOTERMS:
        has_freight = "FREIGHT" in positive_charge_types
        has_insurance = "INSURANCE" in positive_charge_types
        if not (has_freight and has_insurance):
            missing_doc_flag = True
            warnings.append("MISSING_DOCUMENT_SPLIT")
        else:
            missing_doc_flag = False
    else:
        missing_doc_flag = False

    values: Dict[str, Any] = {
        "subtotal_goods_fx": round_money(subtotal_goods),
        "total_charges_fx": round_money(total_charges),
        "total_discounts_fx": round_money(total_discounts),
        "financing_markup_fx": round_money(financing_markup),
        "advance_deducted_fx": round_money(advance_deducted),
        "computed_total_fx": round_money(computed_total),
        "customs_total_fx": round_money(customs_total),
        "missing_doc_flag": missing_doc_flag,
    }
    return values, warnings


def _validate_header_advance_vs_charges(
    header_advance: Any,
    charges: Any,
    *,
    reject_none: bool = False,
) -> None:
    """Reject conflicting header ``advance_deducted_fx`` when ``ADVANCE_DEDUCTION`` charges exist."""
    adv_charges = [
        ch for ch in (charges or [])
        if (getattr(ch, "charge_type", None) or "").upper() == "ADVANCE_DEDUCTION"
    ]
    if not adv_charges:
        return
    if header_advance is None and not reject_none:
        return
    charge_sum = round_money(
        sum((abs(_d(getattr(ch, "amount_fx", 0))) for ch in adv_charges), _ZERO)
    )
    req_adv = round_money(_d(header_advance))
    if header_advance is None or req_adv != charge_sum:
        raise si_error(
            409,
            "SUPPLIER_INVOICE_INVALID_REF",
            extra={
                "reason": (
                    "Cannot override header advance_deducted_fx while "
                    "ADVANCE_DEDUCTION charges exist; edit or delete the charge instead."
                ),
                "advance_from_charges": str(charge_sum),
            },
        )


def recompute_invoice_totals(invoice: SupplierInvoice) -> List[str]:
    """Recompute goods subtotal, charges, discounts, financing markup, total, and CIF/DDP split flag.

    NEVER invents or guesses missing freight/insurance splits on CIF/DDP invoices.
    """
    values, warnings = _compute_invoice_totals_values(invoice)
    for field, val in values.items():
        setattr(invoice, field, val)
    return warnings


class SupplierInvoicesService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = SupplierInvoicesRepository(db)
        self.audit = AuditLogService(db)

    # ── Helpers ──────────────────────────────────────────────────────────────

    def _validate_header_refs(
        self,
        *,
        supplier_id: Optional[int] = None,
        beneficiary_supplier_id: Optional[int] = None,
        import_file_id: Optional[int] = None,
        document_id: Optional[int] = None,
        source_version_id: Optional[int] = None,
        parent_proforma_invoice_id: Optional[int] = None,
        currency_code: Optional[str] = None,
        self_invoice_id: Optional[int] = None,
    ) -> Optional[SupplierInvoice]:
        if supplier_id is not None and not self.repo.supplier_exists(supplier_id):
            raise si_error(404, "SUPPLIER_INVOICE_INVALID_REF")
        if beneficiary_supplier_id is not None and not self.repo.supplier_exists(beneficiary_supplier_id):
            raise si_error(404, "SUPPLIER_INVOICE_INVALID_REF")
        if import_file_id is not None and not self.repo.import_file_exists(import_file_id):
            raise si_error(404, "SUPPLIER_INVOICE_INVALID_REF")
        if document_id is not None and not self.repo.document_exists(document_id):
            raise si_error(404, "SUPPLIER_INVOICE_INVALID_REF")
        if source_version_id is not None and not self.repo.document_version_exists(source_version_id):
            raise si_error(404, "SUPPLIER_INVOICE_INVALID_REF")
        parent_proforma = None
        if parent_proforma_invoice_id is not None:
            if self_invoice_id is not None and parent_proforma_invoice_id == self_invoice_id:
                raise si_error(422, "SUPPLIER_INVOICE_PROFORMA_REF_INVALID")
            parent_proforma = self.repo.get_invoice(parent_proforma_invoice_id)
            if (
                parent_proforma is None
                or not parent_proforma.is_active
                or parent_proforma.invoice_role != "PROFORMA"
            ):
                raise si_error(422, "SUPPLIER_INVOICE_PROFORMA_REF_INVALID")
            if (
                currency_code is not None
                and (parent_proforma.currency_code or "").strip().upper()
                != currency_code.strip().upper()
            ):
                raise si_error(422, "SUPPLIER_INVOICE_PROFORMA_REF_INVALID")
            if supplier_id is not None and parent_proforma.supplier_id != supplier_id:
                raise si_error(422, "SUPPLIER_INVOICE_PROFORMA_REF_INVALID")
        return parent_proforma

    def _validate_line_refs(self, master_item_id: Optional[int], catalog_id: Optional[int]) -> None:
        if master_item_id is not None and not self.repo.master_item_exists(master_item_id):
            raise si_error(404, "SUPPLIER_INVOICE_INVALID_REF")
        if catalog_id is not None and not self.repo.catalog_exists(catalog_id):
            raise si_error(404, "SUPPLIER_INVOICE_INVALID_REF")

    def _require_active_invoice(self, invoice_id: int) -> SupplierInvoice:
        inv = self.repo.get_invoice(invoice_id)
        if inv is None or not inv.is_active:
            raise si_error(404, "SUPPLIER_INVOICE_NOT_FOUND")
        return inv

    def _ensure_editable(self, invoice: SupplierInvoice) -> None:
        if invoice.approval_status not in _EDITABLE_STATUSES:
            raise si_error(409, "SUPPLIER_INVOICE_LOCKED")

    def _cas_bump_invoice(
        self,
        invoice_id: int,
        *,
        expected_version: int,
        actor: str,
        extra_values: Optional[Dict[str, Any]] = None,
    ) -> int:
        values: Dict[str, Any] = {
            **(extra_values or {}),
            "updated_at": _now(),
            "updated_by": actor,
        }
        return cas_update(
            self.db,
            SupplierInvoice,
            invoice_id,
            values,
            expected_version=expected_version,
            extra_where=[SupplierInvoice.is_active.is_(True)],
            entity_name="SupplierInvoice",
            pk_column=SupplierInvoice.invoice_id,
            current_user_name=actor,
            not_found_detail={"code": "SUPPLIER_INVOICE_NOT_FOUND", "message": "Supplier invoice not found."},
        )

    def _recompute_and_bump_invoice_tx(
        self,
        inv: SupplierInvoice,
        *,
        expected_version: int,
        actor: str,
        reset_advance_if_no_charges: bool = False,
    ) -> int:
        self.db.refresh(inv)
        totals, _warnings = _compute_invoice_totals_values(
            inv,
            reset_advance_if_no_charges=reset_advance_if_no_charges,
        )
        return self._cas_bump_invoice(
            inv.invoice_id,
            expected_version=expected_version,
            actor=actor,
            extra_values=totals,
        )

    def _linked_swift_total_for_invoice(self, invoice: SupplierInvoice) -> Tuple[Decimal, Optional[str]]:
        """Sum SWIFT transferred amounts on invoice.import_file_id matching invoice.currency_code."""
        target_ccy = (invoice.currency_code or "").strip().upper()
        total = Decimal("0.00")
        latest_ref: Optional[str] = None
        for pay in self.repo.list_swift_payments_for_file(invoice.import_file_id):
            pay_ccy = (pay.swift_transferred_currency or pay.currency_code or "").strip().upper()
            if pay_ccy != target_ccy:
                continue
            total += _d(pay.swift_transferred_amount)
            if pay.swift_reference_no:
                latest_ref = pay.swift_reference_no
        return round_money(total), latest_ref

    def _ensure_swift_mismatch_alert_and_task(
        self,
        invoice: SupplierInvoice,
        swift_total: Decimal,
        difference: Decimal,
        *,
        actor: str,
    ) -> Tuple[SystemNotification, SmartTask]:
        """Idempotently create persistent CRITICAL SystemNotification + SmartTask (English codes only)."""
        params = {
            "invoice_number": invoice.invoice_number,
            "invoice_amount": str(round_money(_d(invoice.computed_total_fx))),
            "swift_amount": str(round_money(swift_total)),
            "difference_amount": str(round_money(difference)),
            "currency_code": invoice.currency_code,
        }

        notif = self.repo.get_mismatch_notification(invoice.invoice_id)
        if notif is None:
            notif = SystemNotification(
                title=sm.render_en("SUPPLIER_INVOICE_SWIFT_MISMATCH_ALERT", params, "title"),
                message=sm.render_en("SUPPLIER_INVOICE_SWIFT_MISMATCH_ALERT", params, "body"),
                severity="CRITICAL",
                category=_MISMATCH_CATEGORY,
                entity_type="SupplierInvoice",
                entity_id=invoice.invoice_id,
                target_role="GENERAL_MANAGER",
                is_read=False,
                msg_code="SUPPLIER_INVOICE_SWIFT_MISMATCH_ALERT",
                msg_params=params,
            )
            self.db.add(notif)
            self.db.flush()

        task_code = f"INV-SWIFT-{invoice.invoice_id}"
        task = self.repo.get_mismatch_task(task_code)
        if task is None:
            task = SmartTask(
                task_code=task_code,
                title=sm.render_en("SUPPLIER_INVOICE_SWIFT_MISMATCH_TASK", params, "title"),
                description=sm.render_en("SUPPLIER_INVOICE_SWIFT_MISMATCH_TASK", params, "body"),
                task_type="System Generated",
                import_file_id=invoice.import_file_id,
                priority="Critical",
                reminder_type="Invoice SWIFT Mismatch",
                status="Pending",
                msg_code="SUPPLIER_INVOICE_SWIFT_MISMATCH_TASK",
                msg_params=params,
                created_by=actor,
                updated_by=actor,
            )
            self.db.add(task)
            self.db.flush()

        return notif, task

    def _enrich_response(self, invoice: SupplierInvoice, *, created_refund_code: Optional[str] = None) -> Dict[str, Any]:
        warnings: List[str] = []
        if invoice.missing_doc_flag:
            warnings.append("MISSING_DOCUMENT_SPLIT")
        swift_total, _ = self._linked_swift_total_for_invoice(invoice)
        computed_total = round_money(_d(invoice.computed_total_fx))
        advance_deducted = round_money(_d(invoice.advance_deducted_fx))
        net_due_after_advance = max(computed_total - advance_deducted, _ZERO)
        return {
            "invoice_id": invoice.invoice_id,
            "document_id": invoice.document_id,
            "source_version_id": invoice.source_version_id,
            "supplier_id": invoice.supplier_id,
            "beneficiary_supplier_id": invoice.beneficiary_supplier_id,
            "import_file_id": invoice.import_file_id,
            "invoice_role": invoice.invoice_role,
            "invoice_number": invoice.invoice_number,
            "normalized_invoice_number": invoice.normalized_invoice_number,
            "revision_no": invoice.revision_no,
            "supersedes_invoice_id": invoice.supersedes_invoice_id,
            "parent_proforma_invoice_id": invoice.parent_proforma_invoice_id,
            "invoice_date": invoice.invoice_date,
            "agreement_date": invoice.agreement_date,
            "currency_code": invoice.currency_code,
            "incoterm_code": invoice.incoterm_code,
            "subtotal_goods_fx": invoice.subtotal_goods_fx,
            "total_charges_fx": invoice.total_charges_fx,
            "total_discounts_fx": invoice.total_discounts_fx,
            "financing_markup_fx": invoice.financing_markup_fx,
            "advance_deducted_fx": advance_deducted,
            "printed_total_fx": invoice.printed_total_fx,
            "computed_total_fx": invoice.computed_total_fx,
            "customs_total_fx": invoice.customs_total_fx,
            "net_due_after_advance_fx": net_due_after_advance,
            "data_completeness": invoice.data_completeness,
            "approval_status": invoice.approval_status,
            "approved_at": invoice.approved_at,
            "approved_by": invoice.approved_by,
            "acid_number_printed": invoice.acid_number_printed,
            "variance_reason_code": invoice.variance_reason_code,
            "variance_reason_notes": invoice.variance_reason_notes,
            "procurement_request_ref": invoice.procurement_request_ref,
            "correspondence_attachment_path": invoice.correspondence_attachment_path,
            "shortfall_resolution_type": invoice.shortfall_resolution_type,
            "missing_doc_flag": bool(invoice.missing_doc_flag),
            "is_legacy_backfill": bool(invoice.is_legacy_backfill),
            "warnings": warnings,
            "linked_swift_total_fx": swift_total,
            "created_refund_code": created_refund_code,
            "version": invoice.version,
            "is_active": bool(invoice.is_active),
            "created_at": invoice.created_at,
            "created_by": invoice.created_by,
            "updated_at": invoice.updated_at,
            "updated_by": invoice.updated_by,
            "lines": list(invoice.lines or []),
            "charges": list(invoice.charges or []),
            "swift_exceptions": [e for e in (invoice.swift_exceptions or []) if e.is_active],
        }

    # ── CRUD: Supplier Invoices ──────────────────────────────────────────────

    def list_invoices(
        self,
        *,
        supplier_id: Optional[int] = None,
        import_file_id: Optional[int] = None,
        invoice_role: Optional[str] = None,
        approval_status: Optional[str] = None,
        currency_code: Optional[str] = None,
        include_inactive: bool = False,
    ) -> Dict[str, Any]:
        rows = self.repo.list_invoices(
            supplier_id=supplier_id,
            import_file_id=import_file_id,
            invoice_role=invoice_role,
            approval_status=approval_status,
            currency_code=currency_code,
            include_inactive=include_inactive,
        )
        return {"items": [self._enrich_response(r) for r in rows], "total": len(rows)}

    def get_invoice(self, invoice_id: int) -> SupplierInvoice:
        inv = self.repo.get_invoice(invoice_id)
        if inv is None:
            raise si_error(404, "SUPPLIER_INVOICE_NOT_FOUND")
        return inv

    def get_invoice_response(self, invoice_id: int) -> Dict[str, Any]:
        return self._enrich_response(self.get_invoice(invoice_id))

    def _build_line_orm(
        self,
        invoice_id: Optional[int],
        line_payload: SupplierInvoiceLineCreate,
        actor: str,
    ) -> SupplierInvoiceLine:
        self._validate_line_refs(line_payload.master_item_id, line_payload.catalog_id)
        computed_line_total = line_payload.line_total_fx
        if computed_line_total is None and line_payload.unit_price_fx is not None and not line_payload.is_free_of_charge:
            computed_line_total = round_money(line_payload.quantity * line_payload.unit_price_fx)
        if computed_line_total is not None and _d(computed_line_total) < _ZERO:
            raise si_error(422, "SUPPLIER_INVOICE_INVALID_REF")
        from modules.import_documentation.expected_exemption_service import (
            derive_legacy_flag_from_status,
            resolve_preferential_status,
        )
        pref_status = line_payload.preferential_status
        is_pref_bool = line_payload.is_preferential_origin
        if pref_status is not None:
            if is_pref_bool is None:
                is_pref_bool = derive_legacy_flag_from_status(pref_status)
        elif is_pref_bool is not None:
            pref_status = resolve_preferential_status(None, is_pref_bool)
        return SupplierInvoiceLine(
            invoice_id=invoice_id,
            line_no=line_payload.line_no,
            line_kind=line_payload.line_kind,
            master_item_id=line_payload.master_item_id,
            catalog_id=line_payload.catalog_id,
            supplier_item_code_raw=line_payload.supplier_item_code_raw,
            description_en=line_payload.description_en,
            description_ar=line_payload.description_ar,
            hs_code=line_payload.hs_code,
            origin_country_code=line_payload.origin_country_code,
            is_preferential_origin=is_pref_bool,
            preferential_status=pref_status,
            preferential_agreement_code=line_payload.preferential_agreement_code,
            brand_name=line_payload.brand_name,
            factory_name=line_payload.factory_name,
            quantity=line_payload.quantity,
            uom_code=normalize_uom_code(line_payload.uom_code),
            unit_price_fx=line_payload.unit_price_fx,
            price_basis_uom_code=(
                normalize_uom_code(line_payload.price_basis_uom_code)
                if line_payload.price_basis_uom_code
                else None
            ),
            line_total_fx=computed_line_total,
            customs_unit_price_fx=line_payload.customs_unit_price_fx,
            is_free_of_charge=line_payload.is_free_of_charge,
            color_label=line_payload.color_label,
            lot_number=line_payload.lot_number,
            dye_lot_number=line_payload.dye_lot_number,
            source_page=line_payload.source_page,
            source_cell_ref=line_payload.source_cell_ref,
            created_by=actor,
            updated_by=actor,
        )

    def _build_charge_orm(
        self,
        invoice_id: Optional[int],
        charge_payload: SupplierInvoiceChargeCreate,
        actor: str,
    ) -> SupplierInvoiceCharge:
        if _d(charge_payload.amount_fx) < _ZERO:
            raise si_error(422, "SUPPLIER_INVOICE_INVALID_REF")
        affects_customs = (
            False
            if (charge_payload.charge_type or "").upper() == "ADVANCE_DEDUCTION"
            else charge_payload.affects_customs_base
        )
        return SupplierInvoiceCharge(
            invoice_id=invoice_id,
            charge_type=charge_payload.charge_type,
            description=charge_payload.description,
            amount_fx=charge_payload.amount_fx,
            is_included_in_goods_value=charge_payload.is_included_in_goods_value,
            affects_customs_base=affects_customs,
            allocation_method=charge_payload.allocation_method,
            notes=charge_payload.notes,
            created_by=actor,
            updated_by=actor,
        )

    def create_invoice(self, payload: SupplierInvoiceCreate, *, actor: str) -> Dict[str, Any]:
        currency = normalize_currency_code(payload.currency_code)
        norm_number = normalize_invoice_number(payload.invoice_number)
        self._validate_header_refs(
            supplier_id=payload.supplier_id,
            beneficiary_supplier_id=payload.beneficiary_supplier_id,
            import_file_id=payload.import_file_id,
            document_id=payload.document_id,
            source_version_id=payload.source_version_id,
            parent_proforma_invoice_id=payload.parent_proforma_invoice_id,
            currency_code=currency,
        )
        if (
            self.repo.find_active_invoice_by_number(payload.supplier_id, payload.invoice_role, norm_number)
            is not None
        ):
            raise si_error(409, "SUPPLIER_INVOICE_DUPLICATE_NUMBER")

        seen_line_nos = set()
        for ln in payload.lines:
            if ln.line_no in seen_line_nos:
                raise si_error(409, "SUPPLIER_INVOICE_LINE_DUPLICATE_NO")
            seen_line_nos.add(ln.line_no)

        inv = SupplierInvoice(
            document_id=payload.document_id,
            source_version_id=payload.source_version_id,
            supplier_id=payload.supplier_id,
            beneficiary_supplier_id=payload.beneficiary_supplier_id,
            import_file_id=payload.import_file_id,
            invoice_role=payload.invoice_role,
            invoice_number=payload.invoice_number,
            normalized_invoice_number=norm_number,
            revision_no=1,
            parent_proforma_invoice_id=payload.parent_proforma_invoice_id,
            invoice_date=payload.invoice_date,
            agreement_date=payload.agreement_date,
            currency_code=currency,
            incoterm_code=normalize_incoterm(payload.incoterm_code),
            printed_total_fx=payload.printed_total_fx,
            advance_deducted_fx=payload.advance_deducted_fx if payload.advance_deducted_fx is not None else _ZERO,
            customs_total_fx=payload.customs_total_fx,
            data_completeness=payload.data_completeness,
            approval_status="DRAFT",
            acid_number_printed=payload.acid_number_printed,
            variance_reason_code=payload.variance_reason_code,
            variance_reason_notes=payload.variance_reason_notes,
            procurement_request_ref=payload.procurement_request_ref,
            correspondence_attachment_path=payload.correspondence_attachment_path,
            shortfall_resolution_type=payload.shortfall_resolution_type,
            is_legacy_backfill=False,
            version=1,
            is_active=True,
            created_by=actor,
            updated_by=actor,
        )
        inv.lines = [self._build_line_orm(None, ln, actor) for ln in payload.lines]
        inv.charges = [self._build_charge_orm(None, ch, actor) for ch in payload.charges]
        if payload.advance_deducted_fx is not None:
            _validate_header_advance_vs_charges(payload.advance_deducted_fx, inv.charges)
        recompute_invoice_totals(inv)

        try:
            self.db.add(inv)
            self.db.flush()
            if inv.import_file_id:
                from modules.import_documentation.readiness_clearance_service import (
                    invalidate_readiness_clearance_for_file,
                )
                invalidate_readiness_clearance_for_file(
                    self.db,
                    inv.import_file_id,
                    reason=f"Supplier invoice {inv.invoice_number} created",
                    actor=actor,
                    commit=False,
                )
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            if _is_unique_violation(exc):
                raise si_error(409, "SUPPLIER_INVOICE_DUPLICATE_NUMBER") from exc
            raise

        created = self.get_invoice(inv.invoice_id)
        self.audit.log_activity(
            entity_type="SupplierInvoice",
            entity_id=int(created.invoice_id),
            entity_code=created.invoice_number,
            action="CREATE",
            performed_by=actor,
            old_data=None,
            new_data=_invoice_snapshot(created),
        )
        self._trigger_expected_exemption_tasks(created, actor)
        from modules.inspection_requests.d04_service import safe_evaluate_invoice_d04
        safe_evaluate_invoice_d04(self.db, created, actor=actor)
        return self._enrich_response(created)

    def update_invoice(
        self,
        invoice_id: int,
        payload: SupplierInvoiceUpdate,
        *,
        actor: str,
    ) -> Dict[str, Any]:
        begin_write_tx(self.db)
        try:
            inv = self._require_active_invoice(invoice_id)
            self._ensure_editable(inv)

            data = payload.model_dump(exclude_unset=True)
            expected_version = data.pop("expected_version", None)

            # PO & Proforma immutability: a PROFORMA row cannot be converted into another role in place
            # and no invoice can be turned into a PROFORMA by overwriting.
            if "invoice_role" in data and data["invoice_role"] != inv.invoice_role:
                if inv.invoice_role == "PROFORMA" or data["invoice_role"] == "PROFORMA":
                    raise si_error(409, "SUPPLIER_INVOICE_PROFORMA_IMMUTABLE")

            if "currency_code" in data:
                data["currency_code"] = normalize_currency_code(data["currency_code"])
            if "incoterm_code" in data:
                data["incoterm_code"] = normalize_incoterm(data["incoterm_code"])

            target_currency = data.get("currency_code", inv.currency_code)
            target_parent_proforma_id = (
                data["parent_proforma_invoice_id"]
                if "parent_proforma_invoice_id" in data
                else inv.parent_proforma_invoice_id
            )

            # Reject re-denominating an invoice that already has lines, charges, or an active SWIFT override.
            if (
                "currency_code" in data
                and target_currency != (inv.currency_code or "").strip().upper()
            ):
                has_children = bool(inv.lines) or bool(inv.charges)
                has_override = self.repo.get_active_swift_exception(invoice_id) is not None
                if has_children or has_override:
                    raise si_error(409, "SUPPLIER_INVOICE_LOCKED")

            self._validate_header_refs(
                supplier_id=inv.supplier_id,
                beneficiary_supplier_id=data.get("beneficiary_supplier_id"),
                import_file_id=data.get("import_file_id"),
                document_id=data.get("document_id"),
                source_version_id=data.get("source_version_id"),
                parent_proforma_invoice_id=target_parent_proforma_id,
                currency_code=target_currency,
                self_invoice_id=invoice_id,
            )

            target_role = data.get("invoice_role", inv.invoice_role)
            if "invoice_number" in data:
                norm_number = normalize_invoice_number(data["invoice_number"])
                data["normalized_invoice_number"] = norm_number
            else:
                norm_number = inv.normalized_invoice_number

            if (
                self.repo.find_active_invoice_by_number(
                    inv.supplier_id,
                    target_role,
                    norm_number,
                    exclude_invoice_id=invoice_id,
                )
                is not None
            ):
                raise si_error(409, "SUPPLIER_INVOICE_DUPLICATE_NUMBER")

            old_data = _invoice_snapshot(inv)
            if "advance_deducted_fx" in data:
                _validate_header_advance_vs_charges(
                    data["advance_deducted_fx"], inv.charges, reject_none=True
                )
            totals, _warnings = _compute_invoice_totals_values(
                inv,
                incoterm_override=data["incoterm_code"] if "incoterm_code" in data else None,
                advance_override=data.get("advance_deducted_fx", _UNSET),
                printed_override=data.get("printed_total_fx", _UNSET),
            )

            old_import_file_id = inv.import_file_id
            cas_update(
                self.db,
                SupplierInvoice,
                invoice_id,
                {**data, **totals, "updated_at": _now(), "updated_by": actor},
                expected_version=expected_version,
                extra_where=[SupplierInvoice.is_active.is_(True)],
                entity_name="SupplierInvoice",
                pk_column=SupplierInvoice.invoice_id,
                current_user_name=actor,
                not_found_detail={"code": "SUPPLIER_INVOICE_NOT_FOUND", "message": "Supplier invoice not found."},
            )
            eff_file_id = data.get("import_file_id") if "import_file_id" in data else old_import_file_id
            for fid in {old_import_file_id, eff_file_id}:
                if fid:
                    from modules.import_documentation.readiness_clearance_service import (
                        invalidate_readiness_clearance_for_file,
                    )
                    invalidate_readiness_clearance_for_file(
                        self.db,
                        fid,
                        reason=f"Supplier invoice {inv.invoice_number} updated",
                        actor=actor,
                        commit=False,
                    )
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            if _is_unique_violation(exc):
                raise si_error(409, "SUPPLIER_INVOICE_DUPLICATE_NUMBER") from exc
            raise
        except Exception:
            self.db.rollback()
            raise

        updated = self.get_invoice(invoice_id)
        self.audit.log_activity(
            entity_type="SupplierInvoice",
            entity_id=int(updated.invoice_id),
            entity_code=updated.invoice_number,
            action="UPDATE",
            performed_by=actor,
            old_data=old_data,
            new_data=_invoice_snapshot(updated),
        )
        self._trigger_expected_exemption_tasks(updated, actor)
        from modules.inspection_requests.d04_service import safe_evaluate_invoice_d04
        safe_evaluate_invoice_d04(self.db, updated, actor=actor)
        return self._enrich_response(updated)

    def soft_delete_invoice(
        self,
        invoice_id: int,
        *,
        actor: str,
        expected_version: Optional[int] = None,
    ) -> Dict[str, Any]:
        begin_write_tx(self.db)
        try:
            inv = self._require_active_invoice(invoice_id)
            if inv.approval_status in ("APPROVED", "SUPERSEDED", "CANCELLED"):
                raise si_error(409, "SUPPLIER_INVOICE_LOCKED")
            if inv.invoice_role == "PROFORMA":
                raise si_error(409, "SUPPLIER_INVOICE_PROFORMA_IMMUTABLE")

            old_data = _invoice_snapshot(inv)
            cas_update(
                self.db,
                SupplierInvoice,
                invoice_id,
                {"is_active": False, "updated_at": _now(), "updated_by": actor},
                expected_version=expected_version,
                extra_where=[SupplierInvoice.is_active.is_(True)],
                entity_name="SupplierInvoice",
                pk_column=SupplierInvoice.invoice_id,
                current_user_name=actor,
                not_found_detail={"code": "SUPPLIER_INVOICE_NOT_FOUND", "message": "Supplier invoice not found."},
            )
            if inv.import_file_id:
                from modules.import_documentation.readiness_clearance_service import (
                    invalidate_readiness_clearance_for_file,
                )
                invalidate_readiness_clearance_for_file(
                    self.db,
                    inv.import_file_id,
                    reason=f"Supplier invoice {inv.invoice_number} deleted",
                    actor=actor,
                    commit=False,
                )
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

        updated = self.get_invoice(invoice_id)
        self.audit.log_activity(
            entity_type="SupplierInvoice",
            entity_id=int(updated.invoice_id),
            entity_code=updated.invoice_number,
            action="DELETE",
            performed_by=actor,
            old_data=old_data,
            new_data=_invoice_snapshot(updated),
        )
        return self._enrich_response(updated)

    # ── Revisions (never overwrite in place) ─────────────────────────────────

    def revise_invoice(
        self,
        invoice_id: int,
        payload: SupplierInvoiceReviseRequest,
        *,
        actor: str,
    ) -> Dict[str, Any]:
        """Supersede an existing invoice with revision_no + 1 while preserving full history."""
        begin_write_tx(self.db)
        old = self.repo.get_invoice(invoice_id)
        if old is None or not old.is_active:
            self.db.rollback()
            raise si_error(404, "SUPPLIER_INVOICE_NOT_FOUND")
        if old.approval_status in ("SUPERSEDED", "CANCELLED"):
            self.db.rollback()
            raise si_error(409, "SUPPLIER_INVOICE_LOCKED")

        old_data = _invoice_snapshot(old)
        expected_version = int(old.version)

        cas_update(
            self.db,
            SupplierInvoice,
            invoice_id,
            {
                "approval_status": "SUPERSEDED",
                "updated_at": _now(),
                "updated_by": actor,
            },
            expected_version=expected_version,
            entity_name="SupplierInvoice",
            pk_column=SupplierInvoice.invoice_id,
            current_user_name=actor,
            not_found_detail={"code": "SUPPLIER_INVOICE_NOT_FOUND", "message": "Supplier invoice not found."},
        )
        self.db.flush()

        old_had_advance_charge = any(
            (ch.charge_type or "").upper() == "ADVANCE_DEDUCTION" for ch in (old.charges or [])
        )
        new_inv = SupplierInvoice(
            document_id=old.document_id,
            source_version_id=old.source_version_id,
            supplier_id=old.supplier_id,
            beneficiary_supplier_id=old.beneficiary_supplier_id,
            import_file_id=old.import_file_id,
            invoice_role=old.invoice_role,
            invoice_number=old.invoice_number,
            normalized_invoice_number=old.normalized_invoice_number,
            revision_no=int(old.revision_no) + 1,
            supersedes_invoice_id=old.invoice_id,
            parent_proforma_invoice_id=old.parent_proforma_invoice_id,
            invoice_date=payload.invoice_date if payload.invoice_date is not None else old.invoice_date,
            agreement_date=payload.agreement_date if payload.agreement_date is not None else old.agreement_date,
            currency_code=old.currency_code,
            incoterm_code=(
                normalize_incoterm(payload.incoterm_code)
                if payload.incoterm_code is not None
                else old.incoterm_code
            ),
            printed_total_fx=(
                payload.printed_total_fx
                if "printed_total_fx" in payload.model_fields_set
                else (None if payload.lines is not None else old.printed_total_fx)
            ),
            advance_deducted_fx=(
                payload.advance_deducted_fx
                if payload.advance_deducted_fx is not None
                else (
                    _ZERO
                    if (payload.charges is not None and old_had_advance_charge)
                    else old.advance_deducted_fx
                )
            ),
            customs_total_fx=(
                payload.customs_total_fx if payload.customs_total_fx is not None else old.customs_total_fx
            ),
            data_completeness=old.data_completeness,
            approval_status="DRAFT",
            acid_number_printed=old.acid_number_printed,
            variance_reason_code=(
                payload.variance_reason_code
                if payload.variance_reason_code is not None
                else old.variance_reason_code
            ),
            variance_reason_notes=(
                payload.variance_reason_notes
                if payload.variance_reason_notes is not None
                else old.variance_reason_notes
            ),
            procurement_request_ref=(
                payload.procurement_request_ref
                if payload.procurement_request_ref is not None
                else old.procurement_request_ref
            ),
            correspondence_attachment_path=(
                payload.correspondence_attachment_path
                if payload.correspondence_attachment_path is not None
                else old.correspondence_attachment_path
            ),
            shortfall_resolution_type=(
                payload.shortfall_resolution_type
                if payload.shortfall_resolution_type is not None
                else old.shortfall_resolution_type
            ),
            is_legacy_backfill=old.is_legacy_backfill,
            version=1,
            is_active=True,
            created_by=actor,
            updated_by=actor,
        )

        if payload.lines is not None:
            seen = set()
            for ln in payload.lines:
                if ln.line_no in seen:
                    self.db.rollback()
                    raise si_error(409, "SUPPLIER_INVOICE_LINE_DUPLICATE_NO")
                seen.add(ln.line_no)
            new_inv.lines = [self._build_line_orm(None, ln, actor) for ln in payload.lines]
        else:
            new_inv.lines = [
                SupplierInvoiceLine(
                    line_no=ln.line_no,
                    line_kind=ln.line_kind,
                    master_item_id=ln.master_item_id,
                    catalog_id=ln.catalog_id,
                    supplier_item_code_raw=ln.supplier_item_code_raw,
                    description_en=ln.description_en,
                    description_ar=ln.description_ar,
                    hs_code=ln.hs_code,
                    origin_country_code=ln.origin_country_code,
                    is_preferential_origin=ln.is_preferential_origin,
                    preferential_status=ln.preferential_status,
                    preferential_agreement_code=ln.preferential_agreement_code,
                    quantity=ln.quantity,
                    uom_code=ln.uom_code,
                    unit_price_fx=ln.unit_price_fx,
                    price_basis_uom_code=ln.price_basis_uom_code,
                    line_total_fx=ln.line_total_fx,
                    customs_unit_price_fx=ln.customs_unit_price_fx,
                    is_free_of_charge=ln.is_free_of_charge,
                    color_label=ln.color_label,
                    lot_number=ln.lot_number,
                    dye_lot_number=ln.dye_lot_number,
                    source_page=ln.source_page,
                    source_cell_ref=ln.source_cell_ref,
                    created_by=actor,
                    updated_by=actor,
                )
                for ln in (old.lines or [])
            ]

        if payload.charges is not None:
            new_inv.charges = [self._build_charge_orm(None, ch, actor) for ch in payload.charges]
        else:
            new_inv.charges = [
                SupplierInvoiceCharge(
                    charge_type=ch.charge_type,
                    description=ch.description,
                    amount_fx=ch.amount_fx,
                    is_included_in_goods_value=ch.is_included_in_goods_value,
                    affects_customs_base=ch.affects_customs_base,
                    allocation_method=ch.allocation_method,
                    notes=ch.notes,
                    created_by=actor,
                    updated_by=actor,
                )
                for ch in (old.charges or [])
            ]
        if payload.advance_deducted_fx is not None:
            try:
                _validate_header_advance_vs_charges(payload.advance_deducted_fx, new_inv.charges)
            except Exception:
                self.db.rollback()
                raise

        recompute_invoice_totals(new_inv)
        try:
            self.db.add(new_inv)
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            if _is_unique_violation(exc):
                raise si_error(409, "SUPPLIER_INVOICE_DUPLICATE_NUMBER") from exc
            raise

        created = self.get_invoice(new_inv.invoice_id)
        self.audit.log_activity(
            entity_type="SupplierInvoice",
            entity_id=int(created.invoice_id),
            entity_code=f"{created.invoice_number}#r{created.revision_no}",
            action="CREATE",
            performed_by=actor,
            old_data=old_data,
            new_data=_invoice_snapshot(created),
        )
        return self._enrich_response(created)

    # ── Lines CRUD ───────────────────────────────────────────────────────────

    def add_line(
        self, invoice_id: int, payload: SupplierInvoiceLineCreate, *, actor: str
    ) -> SupplierInvoiceLine:
        begin_write_tx(self.db)
        try:
            inv = self._require_active_invoice(invoice_id)
            self._ensure_editable(inv)
            expected_version = int(inv.version)
            if self.repo.find_line_by_no(invoice_id, payload.line_no) is not None:
                raise si_error(409, "SUPPLIER_INVOICE_LINE_DUPLICATE_NO")

            line = self._build_line_orm(invoice_id, payload, actor)
            self.db.add(line)
            self.db.flush()
            self._recompute_and_bump_invoice_tx(inv, expected_version=expected_version, actor=actor)
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            if _is_unique_violation(exc):
                raise si_error(409, "SUPPLIER_INVOICE_LINE_DUPLICATE_NO") from exc
            raise
        except Exception:
            self.db.rollback()
            raise
        self.db.refresh(line)
        self._trigger_expected_exemption_tasks(inv, actor)
        from modules.inspection_requests.d04_service import safe_evaluate_invoice_d04
        safe_evaluate_invoice_d04(self.db, inv, actor=actor)
        self.db.refresh(line)
        return line

    def _trigger_expected_exemption_tasks(self, inv: SupplierInvoice, actor: Optional[str]) -> None:
        from modules.import_documentation.expected_exemption_service import (
            safe_ensure_expected_exemption_tasks,
        )
        lines_payload = [
            {"hs_code": ln.hs_code, "origin_country": ln.origin_country_code}
            for ln in (inv.lines or [])
            if ln.hs_code and ln.origin_country_code
        ]
        if lines_payload:
            safe_ensure_expected_exemption_tasks(
                self.db,
                ref_type="INV",
                ref_id=int(inv.invoice_id),
                ref_code=inv.invoice_number or f"INV-{inv.invoice_id}",
                import_file_id=inv.import_file_id,
                lines=lines_payload,
                on_date=inv.invoice_date,
                actor=actor,
            )

    def update_line(
        self, invoice_line_id: int, payload: SupplierInvoiceLineUpdate, *, actor: str
    ) -> SupplierInvoiceLine:
        begin_write_tx(self.db)
        try:
            line = self.repo.get_line(invoice_line_id)
            if line is None:
                raise si_error(404, "SUPPLIER_INVOICE_LINE_NOT_FOUND")
            inv = self._require_active_invoice(line.invoice_id)
            self._ensure_editable(inv)
            expected_version = int(inv.version)

            data = payload.model_dump(exclude_unset=True)
            self._validate_line_refs(data.get("master_item_id"), data.get("catalog_id"))
            if "line_no" in data:
                if (
                    self.repo.find_line_by_no(
                        line.invoice_id, data["line_no"], exclude_line_id=invoice_line_id
                    )
                    is not None
                ):
                    raise si_error(409, "SUPPLIER_INVOICE_LINE_DUPLICATE_NO")
            if "preferential_status" in data and data["preferential_status"] is not None:
                from modules.import_documentation.expected_exemption_service import (
                    derive_legacy_flag_from_status,
                )
                if "is_preferential_origin" not in data:
                    data["is_preferential_origin"] = derive_legacy_flag_from_status(
                        data["preferential_status"]
                    )
            elif "is_preferential_origin" in data and data["is_preferential_origin"] is not None:
                from modules.import_documentation.expected_exemption_service import (
                    resolve_preferential_status,
                )
                data["preferential_status"] = resolve_preferential_status(
                    None, data["is_preferential_origin"]
                )
            for k, v in data.items():
                setattr(line, k, v)
            if (
                line.line_kind == "GOODS"
                and not line.is_free_of_charge
                and _d(line.quantity) <= _ZERO
            ):
                raise si_error(422, "SUPPLIER_INVOICE_INVALID_REF")
            if "line_total_fx" not in data and ("quantity" in data or "unit_price_fx" in data):
                if not line.is_free_of_charge and line.unit_price_fx is not None:
                    line.line_total_fx = round_money(_d(line.quantity) * _d(line.unit_price_fx))
            if line.line_total_fx is not None and _d(line.line_total_fx) < _ZERO:
                raise si_error(422, "SUPPLIER_INVOICE_INVALID_REF")
            line.updated_at = _now()
            line.updated_by = actor
            self.db.flush()
            self._recompute_and_bump_invoice_tx(inv, expected_version=expected_version, actor=actor)
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            if _is_unique_violation(exc):
                raise si_error(409, "SUPPLIER_INVOICE_LINE_DUPLICATE_NO") from exc
            raise
        except Exception:
            self.db.rollback()
            raise
        self.db.refresh(line)
        self._trigger_expected_exemption_tasks(inv, actor)
        from modules.inspection_requests.d04_service import safe_evaluate_invoice_d04
        safe_evaluate_invoice_d04(self.db, inv, actor=actor)
        self.db.refresh(line)
        return line

    def delete_line(self, invoice_line_id: int, *, actor: str) -> Dict[str, Any]:
        begin_write_tx(self.db)
        try:
            line = self.repo.get_line(invoice_line_id)
            if line is None:
                raise si_error(404, "SUPPLIER_INVOICE_LINE_NOT_FOUND")
            inv = self._require_active_invoice(line.invoice_id)
            self._ensure_editable(inv)
            expected_version = int(inv.version)
            self.db.delete(line)
            self.db.flush()
            self._recompute_and_bump_invoice_tx(inv, expected_version=expected_version, actor=actor)
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return {"deleted": True, "invoice_line_id": invoice_line_id}

    # ── Charges CRUD ─────────────────────────────────────────────────────────

    def add_charge(
        self, invoice_id: int, payload: SupplierInvoiceChargeCreate, *, actor: str
    ) -> SupplierInvoiceCharge:
        begin_write_tx(self.db)
        try:
            inv = self._require_active_invoice(invoice_id)
            self._ensure_editable(inv)
            expected_version = int(inv.version)
            charge = self._build_charge_orm(invoice_id, payload, actor)
            self.db.add(charge)
            self.db.flush()
            self._recompute_and_bump_invoice_tx(inv, expected_version=expected_version, actor=actor)
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        self.db.refresh(charge)
        return charge

    def update_charge(
        self, charge_id: int, payload: SupplierInvoiceChargeUpdate, *, actor: str
    ) -> SupplierInvoiceCharge:
        begin_write_tx(self.db)
        try:
            charge = self.repo.get_charge(charge_id)
            if charge is None:
                raise si_error(404, "SUPPLIER_INVOICE_CHARGE_NOT_FOUND")
            inv = self._require_active_invoice(charge.invoice_id)
            self._ensure_editable(inv)
            expected_version = int(inv.version)
            data = payload.model_dump(exclude_unset=True)
            if "amount_fx" in data and _d(data["amount_fx"]) < _ZERO:
                raise si_error(422, "SUPPLIER_INVOICE_INVALID_REF")
            was_advance = (charge.charge_type or "").upper() == "ADVANCE_DEDUCTION"
            for k, v in data.items():
                setattr(charge, k, v)
            if (charge.charge_type or "").upper() == "ADVANCE_DEDUCTION":
                charge.affects_customs_base = False
            charge.updated_at = _now()
            charge.updated_by = actor
            self.db.flush()
            self._recompute_and_bump_invoice_tx(
                inv,
                expected_version=expected_version,
                actor=actor,
                reset_advance_if_no_charges=was_advance,
            )
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        self.db.refresh(charge)
        return charge

    def delete_charge(self, charge_id: int, *, actor: str) -> Dict[str, Any]:
        begin_write_tx(self.db)
        try:
            charge = self.repo.get_charge(charge_id)
            if charge is None:
                raise si_error(404, "SUPPLIER_INVOICE_CHARGE_NOT_FOUND")
            inv = self._require_active_invoice(charge.invoice_id)
            self._ensure_editable(inv)
            was_advance = (charge.charge_type or "").upper() == "ADVANCE_DEDUCTION"
            expected_version = int(inv.version)
            self.db.delete(charge)
            self.db.flush()
            self._recompute_and_bump_invoice_tx(
                inv,
                expected_version=expected_version,
                actor=actor,
                reset_advance_if_no_charges=was_advance,
            )
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return {"deleted": True, "charge_id": charge_id}

    # ── PO Line Invoice Allocations CRUD ─────────────────────────────────────

    def list_allocations(
        self,
        *,
        po_id: Optional[int] = None,
        po_line_item_id: Optional[int] = None,
        invoice_line_id: Optional[int] = None,
    ) -> List[PoLineInvoiceAllocation]:
        return self.repo.list_allocations(
            po_id=po_id,
            po_line_item_id=po_line_item_id,
            invoice_line_id=invoice_line_id,
        )

    def create_allocation(
        self, payload: PoLineInvoiceAllocationCreate, *, actor: str
    ) -> PoLineInvoiceAllocation:
        begin_write_tx(self.db)
        try:
            if self.repo.get_po(payload.po_id) is None:
                raise si_error(404, "SUPPLIER_INVOICE_INVALID_REF")
            po_line = self.repo.get_po_line_item(payload.po_line_item_id)
            if po_line is None or po_line.po_id != payload.po_id:
                raise si_error(404, "SUPPLIER_INVOICE_INVALID_REF")
            inv_line = self.repo.get_line(payload.invoice_line_id)
            if inv_line is None:
                raise si_error(404, "SUPPLIER_INVOICE_LINE_NOT_FOUND")
            inv = self._require_active_invoice(inv_line.invoice_id)
            self._ensure_editable(inv)
            expected_version = int(inv.version)
            if self.repo.find_allocation(payload.po_line_item_id, payload.invoice_line_id) is not None:
                raise si_error(409, "SUPPLIER_INVOICE_ALLOCATION_DUPLICATE")

            row = PoLineInvoiceAllocation(
                po_id=payload.po_id,
                po_line_item_id=payload.po_line_item_id,
                invoice_line_id=payload.invoice_line_id,
                allocated_qty=payload.allocated_qty,
                allocated_uom_code=normalize_uom_code(payload.allocated_uom_code),
                conversion_factor_to_po_uom=payload.conversion_factor_to_po_uom,
                allocated_amount_fx=payload.allocated_amount_fx,
                allocation_status=payload.allocation_status,
                created_by=actor,
                updated_by=actor,
            )
            self.db.add(row)
            self.db.flush()
            self._cas_bump_invoice(inv.invoice_id, expected_version=expected_version, actor=actor)
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            if _is_unique_violation(exc):
                raise si_error(409, "SUPPLIER_INVOICE_ALLOCATION_DUPLICATE") from exc
            raise
        except Exception:
            self.db.rollback()
            raise
        self.db.refresh(row)
        return row

    def update_allocation(
        self, allocation_id: int, payload: PoLineInvoiceAllocationUpdate, *, actor: str
    ) -> PoLineInvoiceAllocation:
        begin_write_tx(self.db)
        try:
            row = self.repo.get_allocation(allocation_id)
            if row is None:
                raise si_error(404, "SUPPLIER_INVOICE_ALLOCATION_NOT_FOUND")
            inv_line = self.repo.get_line(row.invoice_line_id)
            if inv_line is None:
                raise si_error(404, "SUPPLIER_INVOICE_LINE_NOT_FOUND")
            inv = self._require_active_invoice(inv_line.invoice_id)
            self._ensure_editable(inv)
            expected_version = int(inv.version)
            for k, v in payload.model_dump(exclude_unset=True).items():
                setattr(row, k, v)
            row.updated_at = _now()
            row.updated_by = actor
            self.db.flush()
            self._cas_bump_invoice(inv.invoice_id, expected_version=expected_version, actor=actor)
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        self.db.refresh(row)
        return row

    def delete_allocation(self, allocation_id: int, *, actor: str) -> Dict[str, Any]:
        begin_write_tx(self.db)
        try:
            row = self.repo.get_allocation(allocation_id)
            if row is None:
                raise si_error(404, "SUPPLIER_INVOICE_ALLOCATION_NOT_FOUND")
            inv_line = self.repo.get_line(row.invoice_line_id)
            if inv_line is None:
                raise si_error(404, "SUPPLIER_INVOICE_LINE_NOT_FOUND")
            inv = self._require_active_invoice(inv_line.invoice_id)
            self._ensure_editable(inv)
            expected_version = int(inv.version)
            self.db.delete(row)
            self.db.flush()
            self._cas_bump_invoice(inv.invoice_id, expected_version=expected_version, actor=actor)
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return {"deleted": True, "allocation_id": allocation_id}

    # ── Approval Gates (Rules #3, #4, #6, #7) ────────────────────────────────

    def approve_invoice(self, invoice_id: int, *, actor: str) -> Dict[str, Any]:
        begin_write_tx(self.db)
        created_refund_code: Optional[str] = None
        try:
            inv = self._require_active_invoice(invoice_id)
            if inv.approval_status not in _EDITABLE_STATUSES:
                raise si_error(409, "SUPPLIER_INVOICE_LOCKED")
            expected_version = int(inv.version)
            old_data = _invoice_snapshot(inv)

            totals, _warnings = _compute_invoice_totals_values(inv)
            total_fx = round_money(_d(totals["computed_total_fx"]))

            # Rule #6 & #7: Defensively validate & compare against linked parent Proforma (if set)
            proforma: Optional[SupplierInvoice] = None
            if inv.parent_proforma_invoice_id is not None:
                proforma = self.repo.get_invoice(inv.parent_proforma_invoice_id)
                if (
                    proforma is None
                    or not proforma.is_active
                    or proforma.invoice_role != "PROFORMA"
                    or proforma.invoice_id == inv.invoice_id
                    or (proforma.currency_code or "").strip().upper()
                    != (inv.currency_code or "").strip().upper()
                    or proforma.supplier_id != inv.supplier_id
                ):
                    raise si_error(422, "SUPPLIER_INVOICE_PROFORMA_REF_INVALID")

            if proforma is not None and inv.invoice_role in _SWIFT_CHECK_ROLES:
                proforma_total = round_money(_d(proforma.computed_total_fx))

                if total_fx > proforma_total:
                    has_req = bool((inv.procurement_request_ref or "").strip())
                    has_att = bool((inv.correspondence_attachment_path or "").strip())
                    if not (has_req and has_att):
                        raise si_error(
                            409,
                            "SUPPLIER_INVOICE_PROFORMA_INCREASE_DOCS_REQUIRED",
                            extra={
                                "invoice_amount_fx": str(total_fx),
                                "proforma_amount_fx": str(proforma_total),
                            },
                        )
                elif total_fx < proforma_total:
                    has_reason = bool((inv.variance_reason_notes or "").strip())
                    has_resolution = inv.shortfall_resolution_type in ("REFUND", "SECOND_SHIPMENT")
                    if not (has_reason and has_resolution):
                        raise si_error(
                            409,
                            "SUPPLIER_INVOICE_SHORTFALL_RESOLUTION_REQUIRED",
                            extra={
                                "invoice_amount_fx": str(total_fx),
                                "proforma_amount_fx": str(proforma_total),
                            },
                        )
                    if inv.shortfall_resolution_type == "REFUND" and inv.import_file_id is None:
                        raise si_error(
                            409,
                            "SUPPLIER_INVOICE_SHORTFALL_RESOLUTION_REQUIRED",
                            extra={
                                "invoice_amount_fx": str(total_fx),
                                "proforma_amount_fx": str(proforma_total),
                                "reason": "import_file_id is required to create a SupplierRefund receivable",
                            },
                        )

            # Rule #4: FINAL/COMMERCIAL > linked SWIFT transfers -> stay DRAFT + persistent alert + task + 409
            if inv.invoice_role in _SWIFT_CHECK_ROLES:
                swift_total, latest_swift_ref = self._linked_swift_total_for_invoice(inv)
                if total_fx > swift_total:
                    active_exc = self.repo.get_active_swift_exception(inv.invoice_id)
                    exc_matches = (
                        active_exc is not None
                        and round_money(_d(active_exc.invoice_amount_fx)) == total_fx
                        and (active_exc.currency_code or "").strip().upper()
                        == (inv.currency_code or "").strip().upper()
                        and active_exc.import_file_id == inv.import_file_id
                        and round_money(_d(active_exc.swift_amount_fx)) == swift_total
                    )
                    if not exc_matches:
                        diff = round_money(total_fx - swift_total)
                        notif, task = self._ensure_swift_mismatch_alert_and_task(
                            inv, swift_total, diff, actor=actor
                        )
                        self._cas_bump_invoice(
                            inv.invoice_id,
                            expected_version=expected_version,
                            actor=actor,
                            extra_values={**totals, "approval_status": "DRAFT"},
                        )
                        self.db.commit()
                        raise si_error(
                            409,
                            "SUPPLIER_INVOICE_EXCEEDS_SWIFT",
                            params={
                                "invoice_number": inv.invoice_number,
                                "invoice_amount": str(total_fx),
                                "swift_amount": str(swift_total),
                                "difference_amount": str(diff),
                                "currency_code": inv.currency_code,
                            },
                            extra={
                                "alert_notification_id": notif.notification_id,
                                "task_id": task.task_id,
                                "task_code": task.task_code,
                            },
                        )
            else:
                _, latest_swift_ref = self._linked_swift_total_for_invoice(inv)

            # Rule #7b: Auto-create/link SupplierRefund (DUE) if shortfall_resolution_type == 'REFUND'
            if proforma is not None and inv.shortfall_resolution_type == "REFUND":
                shortfall = round_money(_d(proforma.computed_total_fx) - total_fx)
                if shortfall > _ZERO:
                    if inv.import_file_id is None:
                        raise si_error(
                            409,
                            "SUPPLIER_INVOICE_SHORTFALL_RESOLUTION_REQUIRED",
                            extra={
                                "invoice_amount_fx": str(total_fx),
                                "proforma_amount_fx": str(round_money(_d(proforma.computed_total_fx))),
                                "reason": "import_file_id is required to create a SupplierRefund receivable",
                            },
                        )
                    refund_code = f"REF-INV-{inv.invoice_id}"
                    existing_refund = self.repo.get_refund_by_code(refund_code)
                    if existing_refund is None:
                        refund = SupplierRefund(
                            refund_code=refund_code,
                            import_file_id=inv.import_file_id,
                            supplier_id=inv.supplier_id,
                            swift_reference_no=latest_swift_ref or f"PENDING-INV-{inv.invoice_number}",
                            amount=float(shortfall),
                            currency=inv.currency_code,
                            due_date=date.today(),
                            status="DUE",
                            notes=f"Auto-created from invoice shortfall {inv.invoice_number} vs proforma {proforma.invoice_number}",
                            created_by=actor,
                            updated_by=actor,
                        )
                        self.db.add(refund)
                        self.db.flush()
                        from modules.supplier_refunds.service import ensure_surplus_alert_and_task

                        ensure_surplus_alert_and_task(self.db, refund, actor=actor)
                    created_refund_code = refund_code

            now = _now()
            self._cas_bump_invoice(
                inv.invoice_id,
                expected_version=expected_version,
                actor=actor,
                extra_values={
                    **totals,
                    "approval_status": "APPROVED",
                    "approved_by": actor,
                    "approved_at": now,
                },
            )
            if inv.import_file_id:
                from modules.import_documentation.readiness_clearance_service import (
                    invalidate_readiness_clearance_for_file,
                )
                invalidate_readiness_clearance_for_file(
                    self.db,
                    inv.import_file_id,
                    reason=f"Supplier invoice {inv.invoice_number} approved",
                    actor=actor,
                    commit=False,
                )
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            if _is_unique_violation(exc):
                if "refund" in str(getattr(exc, "orig", exc)).lower():
                    raise si_error(409, "SUPPLIER_INVOICE_LOCKED") from exc
                raise si_error(409, "SUPPLIER_INVOICE_DUPLICATE_NUMBER") from exc
            raise
        except Exception as exc:
            # Do not rollback if we already committed the persistent mismatch alert/task above
            if not (
                hasattr(exc, "status_code")
                and getattr(exc, "status_code", None) == 409
                and isinstance(getattr(exc, "detail", None), dict)
                and exc.detail.get("code") == "SUPPLIER_INVOICE_EXCEEDS_SWIFT"
            ):
                self.db.rollback()
            raise

        updated = self.get_invoice(invoice_id)
        self.audit.log_activity(
            entity_type="SupplierInvoice",
            entity_id=int(updated.invoice_id),
            entity_code=updated.invoice_number,
            action="APPROVE",
            performed_by=actor,
            old_data=old_data,
            new_data=_invoice_snapshot(updated),
        )
        return self._enrich_response(updated, created_refund_code=created_refund_code)

    # ── Rule #5: Executive Override (independent perm + SoD + persistent alert) ──

    def record_swift_override(
        self,
        invoice_id: int,
        payload: SwiftOverrideRequest,
        *,
        actor: str,
    ) -> SupplierInvoiceSwiftException:
        begin_write_tx(self.db)
        try:
            inv = self._require_active_invoice(invoice_id)
            if inv.approval_status not in _EDITABLE_STATUSES:
                raise si_error(409, "SUPPLIER_INVOICE_LOCKED")
            if inv.invoice_role not in _SWIFT_CHECK_ROLES:
                if inv.invoice_role == "PROFORMA":
                    raise si_error(409, "SUPPLIER_INVOICE_PROFORMA_IMMUTABLE")
                raise si_error(422, "SUPPLIER_INVOICE_INVALID_REF")
            expected_version = int(inv.version)

            reason = (payload.reason or "").strip()
            attachment_path = (payload.attachment_path or "").strip()
            if not reason or not attachment_path:
                raise si_error(422, "SUPPLIER_INVOICE_OVERRIDE_EVIDENCE_REQUIRED")

            creator = (inv.created_by or "").strip()
            if not creator or actor.strip().lower() == creator.lower():
                raise si_error(403, "SUPPLIER_INVOICE_OVERRIDE_SOD_VIOLATION")

            totals, _warnings = _compute_invoice_totals_values(inv)
            invoice_total = round_money(_d(totals["computed_total_fx"]))
            swift_total, _ = self._linked_swift_total_for_invoice(inv)
            diff = round_money(invoice_total - swift_total)

            # Ensure persistent alert exists and NEVER clear / mark it read!
            notif, _task = self._ensure_swift_mismatch_alert_and_task(
                inv, swift_total, max(diff, _ZERO), actor=actor
            )

            exc_row = SupplierInvoiceSwiftException(
                invoice_id=inv.invoice_id,
                import_file_id=inv.import_file_id,
                invoice_amount_fx=invoice_total,
                swift_amount_fx=swift_total,
                difference_fx=diff,
                currency_code=inv.currency_code,
                reason=reason,
                attachment_path=attachment_path,
                invoice_created_by=creator,
                approved_by=actor,
                approved_at=_now(),
                alert_notification_id=notif.notification_id,
                is_active=True,
                created_by=actor,
                updated_by=actor,
            )
            self.db.add(exc_row)
            self.db.flush()
            self._cas_bump_invoice(
                inv.invoice_id,
                expected_version=expected_version,
                actor=actor,
                extra_values=totals,
            )
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            if _is_unique_violation(exc):
                raise si_error(409, "SUPPLIER_INVOICE_LOCKED") from exc
            raise
        except Exception:
            self.db.rollback()
            raise
        self.db.refresh(exc_row)

        self.audit.log_activity(
            entity_type="SupplierInvoiceSwiftException",
            entity_id=int(exc_row.exception_id),
            entity_code=inv.invoice_number,
            action="OVERRIDE",
            performed_by=actor,
            old_data=None,
            new_data={
                "exception_id": exc_row.exception_id,
                "invoice_id": inv.invoice_id,
                "import_file_id": inv.import_file_id,
                "invoice_amount_fx": str(invoice_total),
                "swift_amount_fx": str(swift_total),
                "difference_fx": str(diff),
                "alert_notification_id": notif.notification_id,
                "reason": reason,
                "attachment_path": attachment_path,
            },
        )
        return exc_row

    # ── Rule #7c: Spawn second shipment linked to same Proforma ──────────────

    def spawn_shortfall_shipment(
        self,
        invoice_id: int,
        payload: SpawnShortfallShipmentRequest,
        *,
        actor: str,
    ) -> Dict[str, Any]:
        inv = self._require_active_invoice(invoice_id)
        if (
            inv.parent_proforma_invoice_id is None
            or inv.shortfall_resolution_type != "SECOND_SHIPMENT"
        ):
            raise si_error(409, "SUPPLIER_INVOICE_SHORTFALL_NOT_FOUND")

        create_payload = SupplierInvoiceCreate(
            supplier_id=inv.supplier_id,
            beneficiary_supplier_id=inv.beneficiary_supplier_id,
            import_file_id=payload.import_file_id or inv.import_file_id,
            invoice_role="FINAL" if inv.invoice_role == "FINAL" else "COMMERCIAL",
            invoice_number=payload.invoice_number,
            parent_proforma_invoice_id=inv.parent_proforma_invoice_id,
            invoice_date=payload.invoice_date,
            currency_code=inv.currency_code,
            incoterm_code=payload.incoterm_code or inv.incoterm_code,
            variance_reason_notes=payload.variance_reason_notes,
            lines=payload.lines,
            charges=payload.charges,
        )
        return self.create_invoice(create_payload, actor=actor)

    # ── Rule #8: Open-Balances Aging Report ──────────────────────────────────

    def get_open_balances_aging(
        self,
        *,
        supplier_id: Optional[int] = None,
        import_file_id: Optional[int] = None,
        currency_code: Optional[str] = None,
        as_of_date: Optional[date] = None,
    ) -> OpenBalanceAgingResponse:
        ref_date = as_of_date or date.today()
        invoices = self.repo.list_invoices(
            supplier_id=supplier_id,
            import_file_id=import_file_id,
            currency_code=currency_code,
            include_inactive=False,
        )

        bucket_counts = {"0_30": 0, "31_60": 0, "61_90": 0, "90_PLUS": 0}
        bucket_totals_by_ccy: Dict[str, Dict[str, Decimal]] = {}
        items: List[OpenBalanceAgingItem] = []

        for inv in invoices:
            if inv.invoice_role not in _SWIFT_CHECK_ROLES:
                continue
            if inv.approval_status in ("SUPERSEDED", "CANCELLED"):
                continue

            swift_total, _ = self._linked_swift_total_for_invoice(inv)
            inv_total = round_money(_d(inv.computed_total_fx))
            if inv_total <= swift_total:
                continue

            diff = round_money(inv_total - swift_total)
            notif = self.repo.get_mismatch_notification(inv.invoice_id)
            candidate_dates = [inv.created_at.date()]
            if inv.invoice_date is not None:
                candidate_dates.append(inv.invoice_date)
            if notif is not None and notif.created_at is not None:
                candidate_dates.append(notif.created_at.date())
            first_date = min(candidate_dates)
            days_open = max(0, (ref_date - first_date).days)
            bucket = aging_bucket_for_days(days_open)

            active_exc = self.repo.get_active_swift_exception(inv.invoice_id)
            bucket_counts[bucket] += 1
            ccy_map = bucket_totals_by_ccy.setdefault(
                inv.currency_code,
                {
                    "0_30": Decimal("0.00"),
                    "31_60": Decimal("0.00"),
                    "61_90": Decimal("0.00"),
                    "90_PLUS": Decimal("0.00"),
                },
            )
            ccy_map[bucket] = round_money(ccy_map[bucket] + diff)

            items.append(
                OpenBalanceAgingItem(
                    invoice_id=inv.invoice_id,
                    invoice_number=inv.invoice_number,
                    invoice_role=inv.invoice_role,
                    supplier_id=inv.supplier_id,
                    import_file_id=inv.import_file_id,
                    currency_code=inv.currency_code,
                    invoice_amount_fx=inv_total,
                    linked_swift_total_fx=swift_total,
                    open_mismatch_fx=diff,
                    first_mismatch_date=first_date,
                    days_open=days_open,
                    bucket=bucket,
                    has_active_override=active_exc is not None,
                    alert_persistent=True,
                    alert_notification_id=notif.notification_id if notif else None,
                )
            )

        items.sort(key=lambda x: (-x.days_open, x.invoice_id))
        return OpenBalanceAgingResponse(
            as_of_date=ref_date,
            total_open_invoices=len(items),
            bucket_counts=bucket_counts,
            bucket_totals_by_currency=bucket_totals_by_ccy,
            items=items,
        )

    # ── Rule #9: Read-Only Legacy invoices_data Backfill Analyzer ────────────

    def analyze_legacy_backfill_dry_run(self) -> LegacyBackfillDryRunResponse:
        files = self.repo.list_import_files_with_legacy_invoices()
        entries: List[LegacyBackfillEntry] = []
        counts: Counter[str] = Counter()
        seen_keys: set[Tuple[Optional[int], str, str]] = set()

        for imp in files:
            raw_list = imp.invoices_data
            if not isinstance(raw_list, list):
                continue
            pi_norm = (imp.pi_number or "").strip().upper()
            for raw in raw_list:
                if not isinstance(raw, dict):
                    counts["INVALID_ENTRY"] += 1
                    entries.append(
                        LegacyBackfillEntry(
                            import_file_id=imp.import_file_id,
                            import_file_code=imp.import_file_code,
                            supplier_id=imp.supplier_id,
                            classified_role="COMMERCIAL",
                            classification="INVALID_ENTRY",
                            reasons=["Entry is not a JSON object"],
                        )
                    )
                    continue

                raw_no = raw.get("invoice_no") or raw.get("invoice_number") or raw.get("number")
                raw_no_str = str(raw_no).strip() if raw_no is not None else ""
                if not raw_no_str:
                    counts["INVALID_ENTRY"] += 1
                    entries.append(
                        LegacyBackfillEntry(
                            import_file_id=imp.import_file_id,
                            import_file_code=imp.import_file_code,
                            supplier_id=imp.supplier_id,
                            classified_role="COMMERCIAL",
                            classification="INVALID_ENTRY",
                            amount=raw.get("amount"),
                            currency=raw.get("currency"),
                            date_raw=raw.get("date"),
                            invoice_date_raw=raw.get("invoice_date"),
                            reasons=["Missing invoice number"],
                        )
                    )
                    continue

                norm_no = " ".join(raw_no_str.upper().split())
                raw_type = str(raw.get("type") or raw.get("role") or raw.get("invoice_role") or "").strip().upper()
                is_proforma_suspect = (
                    "PROFORMA" in raw_type
                    or norm_no.startswith("PI-")
                    or norm_no.startswith("PI/")
                    or (bool(pi_norm) and norm_no == pi_norm)
                )
                role = "PROFORMA" if is_proforma_suspect else "COMMERCIAL"
                reasons: List[str] = []

                d_raw = raw.get("date")
                id_raw = raw.get("invoice_date")
                d_parsed = parse_legacy_date(d_raw)
                id_parsed = parse_legacy_date(id_raw)
                has_date_conflict = (
                    d_raw is not None
                    and id_raw is not None
                    and str(d_raw).strip() != ""
                    and str(id_raw).strip() != ""
                    and (d_parsed != id_parsed if (d_parsed and id_parsed) else str(d_raw).strip() != str(id_raw).strip())
                )

                key = (imp.supplier_id, role, norm_no)
                is_duplicate = key in seen_keys
                seen_keys.add(key)

                if is_duplicate:
                    classification = "DUPLICATE_SUSPECT"
                    reasons.append("Duplicate (supplier_id, role, normalized_invoice_number)")
                elif has_date_conflict:
                    classification = "DATE_KEY_CONFLICT"
                    reasons.append("Conflicting 'date' and 'invoice_date' keys")
                elif is_proforma_suspect:
                    classification = "PROFORMA_SUSPECT"
                    reasons.append("Matches proforma marker or import_file.pi_number")
                else:
                    classification = "CANDIDATE_HEADER_ONLY"
                    reasons.append("Ready for manual-reviewed LEGACY_HEADER_ONLY import")

                counts[classification] += 1
                entries.append(
                    LegacyBackfillEntry(
                        import_file_id=imp.import_file_id,
                        import_file_code=imp.import_file_code,
                        supplier_id=imp.supplier_id,
                        raw_invoice_no=raw_no_str,
                        normalized_invoice_no=norm_no,
                        classified_role=role,
                        classification=classification,
                        data_completeness="LEGACY_HEADER_ONLY",
                        is_legacy_backfill=True,
                        amount=raw.get("amount"),
                        currency=raw.get("currency"),
                        date_raw=d_raw,
                        invoice_date_raw=id_raw,
                        reasons=reasons,
                    )
                )

        return LegacyBackfillDryRunResponse(
            read_only=True,
            total_import_files_scanned=len(files),
            total_entries_scanned=len(entries),
            classification_counts=dict(counts),
            entries=entries,
        )
