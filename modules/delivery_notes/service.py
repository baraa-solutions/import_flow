"""Service layer for DEC-EXT-06/07 Stage 4 (PR-1D) delivery notes & read-only cutover projection."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import settings
from modules.audit_logs.service import AuditLogService
from modules.common.concurrency import begin_write_tx, cas_update
from modules.supplier_invoices.model import BALANCE_ELIGIBLE_ROLES
from modules.supplier_invoices.validators import round_money

from .model import DeliveryNote, DeliveryNoteLine
from .repository import DeliveryNotesRepository
from .schemas import (
    DeliveryNoteCreate,
    DeliveryNoteLineCreate,
    DeliveryNoteLineUpdate,
    DeliveryNoteUpdate,
)
from .validators import dn_error

_EDITABLE_STATUSES = frozenset({"DRAFT"})
_LOCKED_STATUSES = frozenset({"CONFIRMED", "SUPERSEDED", "CANCELLED"})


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


def _delivery_note_snapshot(row: DeliveryNote) -> Dict[str, Any]:
    return {
        "delivery_note_id": row.delivery_note_id,
        "document_id": row.document_id,
        "source_version_id": row.source_version_id,
        "supplier_id": row.supplier_id,
        "import_file_id": row.import_file_id,
        "dn_number": row.dn_number,
        "dn_date": _iso(row.dn_date),
        "received_at_location": row.received_at_location,
        "status": row.status,
        "notes": row.notes,
        "version": row.version,
        "is_active": bool(row.is_active),
    }


def _line_snapshot(row: DeliveryNoteLine) -> Dict[str, Any]:
    return {
        "dn_line_id": row.dn_line_id,
        "delivery_note_id": row.delivery_note_id,
        "line_no": row.line_no,
        "invoice_line_id": row.invoice_line_id,
        "po_line_item_id": row.po_line_item_id,
        "handling_unit_id": row.handling_unit_id,
        "delivered_qty": _iso(row.delivered_qty),
        "uom_code": row.uom_code,
        "lot_number": row.lot_number,
        "dye_lot_number": row.dye_lot_number,
    }


class DeliveryNotesService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = DeliveryNotesRepository(db)
        self.audit = AuditLogService(db)

    # ── Reference & lifecycle guards ─────────────────────────────────────────

    def _validate_header_refs(
        self,
        *,
        document_id: Optional[int] = None,
        source_version_id: Optional[int] = None,
        supplier_id: Optional[int] = None,
        import_file_id: Optional[int] = None,
    ) -> None:
        if document_id is not None and not self.repo.document_exists(document_id):
            raise dn_error(404, "DELIVERY_NOTE_INVALID_REF")
        if source_version_id is not None and not self.repo.document_version_exists(source_version_id):
            raise dn_error(404, "DELIVERY_NOTE_INVALID_REF")
        if supplier_id is not None and not self.repo.supplier_exists(supplier_id):
            raise dn_error(404, "DELIVERY_NOTE_INVALID_REF")
        if import_file_id is not None and not self.repo.import_file_exists(import_file_id):
            raise dn_error(404, "DELIVERY_NOTE_INVALID_REF")

    def _validate_line_refs(
        self,
        *,
        invoice_line_id: Optional[int] = None,
        po_line_item_id: Optional[int] = None,
        handling_unit_id: Optional[int] = None,
    ) -> None:
        if invoice_line_id is not None and not self.repo.invoice_line_exists(invoice_line_id):
            raise dn_error(404, "DELIVERY_NOTE_INVALID_REF")
        if po_line_item_id is not None and not self.repo.po_line_item_exists(po_line_item_id):
            raise dn_error(404, "DELIVERY_NOTE_INVALID_REF")
        if handling_unit_id is not None and not self.repo.active_handling_unit_exists(handling_unit_id):
            raise dn_error(422, "DELIVERY_NOTE_HANDLING_UNIT_INVALID")

    def _require_active_delivery_note(self, delivery_note_id: int) -> DeliveryNote:
        dn = self.repo.get_delivery_note(delivery_note_id)
        if dn is None or not dn.is_active:
            raise dn_error(404, "DELIVERY_NOTE_NOT_FOUND")
        return dn

    def _ensure_editable(self, dn: DeliveryNote) -> None:
        if dn.status not in _EDITABLE_STATUSES:
            raise dn_error(409, "DELIVERY_NOTE_LOCKED")

    def _cas_bump_dn(
        self,
        delivery_note_id: int,
        *,
        expected_version: Optional[int],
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
            DeliveryNote,
            delivery_note_id,
            values,
            expected_version=expected_version,
            extra_where=[DeliveryNote.is_active.is_(True)],
            entity_name="DeliveryNote",
            pk_column=DeliveryNote.delivery_note_id,
            current_user_name=actor,
            not_found_detail={"code": "DELIVERY_NOTE_NOT_FOUND", "message": "Delivery note not found."},
        )

    def _build_line_orm(
        self,
        delivery_note_id: Optional[int],
        payload: DeliveryNoteLineCreate,
        actor: str,
    ) -> DeliveryNoteLine:
        self._validate_line_refs(
            invoice_line_id=payload.invoice_line_id,
            po_line_item_id=payload.po_line_item_id,
            handling_unit_id=payload.handling_unit_id,
        )
        # lot_number and dye_lot_number are strictly kept separate and never merged.
        return DeliveryNoteLine(
            delivery_note_id=delivery_note_id,
            line_no=payload.line_no,
            invoice_line_id=payload.invoice_line_id,
            po_line_item_id=payload.po_line_item_id,
            handling_unit_id=payload.handling_unit_id,
            delivered_qty=payload.delivered_qty,
            uom_code=payload.uom_code.upper(),
            lot_number=payload.lot_number,
            dye_lot_number=payload.dye_lot_number,
            notes=payload.notes,
            created_by=actor,
            updated_by=actor,
        )

    # ── Delivery Note Header CRUD & Confirm ──────────────────────────────────

    def list_delivery_notes(
        self,
        *,
        supplier_id: Optional[int] = None,
        import_file_id: Optional[int] = None,
        status: Optional[str] = None,
        include_inactive: bool = False,
    ) -> Dict[str, Any]:
        rows = self.repo.list_delivery_notes(
            supplier_id=supplier_id,
            import_file_id=import_file_id,
            status=status,
            include_inactive=include_inactive,
        )
        return {"items": rows, "total": len(rows)}

    def get_delivery_note(self, delivery_note_id: int) -> DeliveryNote:
        dn = self.repo.get_delivery_note(delivery_note_id)
        if dn is None:
            raise dn_error(404, "DELIVERY_NOTE_NOT_FOUND")
        return dn

    def create_delivery_note(self, payload: DeliveryNoteCreate, *, actor: str) -> DeliveryNote:
        self._validate_header_refs(
            document_id=payload.document_id,
            source_version_id=payload.source_version_id,
            supplier_id=payload.supplier_id,
            import_file_id=payload.import_file_id,
        )

        seen_line_nos: set[int] = set()
        for line_p in payload.lines:
            if line_p.line_no in seen_line_nos:
                raise dn_error(409, "DELIVERY_NOTE_DUPLICATE_LINE_NO")
            seen_line_nos.add(line_p.line_no)

        dn = DeliveryNote(
            document_id=payload.document_id,
            source_version_id=payload.source_version_id,
            supplier_id=payload.supplier_id,
            import_file_id=payload.import_file_id,
            dn_number=payload.dn_number,
            dn_date=payload.dn_date,
            received_at_location=payload.received_at_location,
            status="DRAFT",
            notes=payload.notes,
            version=1,
            is_active=True,
            created_by=actor,
            updated_by=actor,
        )
        dn.lines = [self._build_line_orm(None, lp, actor) for lp in payload.lines]

        try:
            self.db.add(dn)
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            if _is_unique_violation(exc):
                raise dn_error(409, "DELIVERY_NOTE_DUPLICATE_LINE_NO") from exc
            raise

        created = self.get_delivery_note(dn.delivery_note_id)
        self.audit.log_activity(
            entity_type="DeliveryNote",
            entity_id=int(created.delivery_note_id),
            entity_code=created.dn_number or f"DN-{created.delivery_note_id}",
            action="CREATE",
            performed_by=actor,
            old_data=None,
            new_data=_delivery_note_snapshot(created),
        )
        return created

    def update_delivery_note(
        self,
        delivery_note_id: int,
        payload: DeliveryNoteUpdate,
        *,
        actor: str,
    ) -> DeliveryNote:
        begin_write_tx(self.db)
        try:
            dn = self._require_active_delivery_note(delivery_note_id)
            self._ensure_editable(dn)

            data = payload.model_dump(exclude_unset=True)
            expected_version = data.pop("expected_version", None)

            self._validate_header_refs(
                document_id=data.get("document_id"),
                source_version_id=data.get("source_version_id"),
                supplier_id=data.get("supplier_id"),
                import_file_id=data.get("import_file_id"),
            )

            old_data = _delivery_note_snapshot(dn)
            self._cas_bump_dn(
                delivery_note_id,
                expected_version=expected_version if expected_version is not None else int(dn.version),
                actor=actor,
                extra_values=data,
            )
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

        updated = self.get_delivery_note(delivery_note_id)
        self.audit.log_activity(
            entity_type="DeliveryNote",
            entity_id=int(updated.delivery_note_id),
            entity_code=updated.dn_number or f"DN-{updated.delivery_note_id}",
            action="UPDATE",
            performed_by=actor,
            old_data=old_data,
            new_data=_delivery_note_snapshot(updated),
        )
        return updated

    def confirm_delivery_note(
        self,
        delivery_note_id: int,
        *,
        actor: str,
        expected_version: Optional[int] = None,
    ) -> DeliveryNote:
        begin_write_tx(self.db)
        try:
            dn = self._require_active_delivery_note(delivery_note_id)
            if dn.status != "DRAFT":
                raise dn_error(409, "DELIVERY_NOTE_LOCKED")

            old_data = _delivery_note_snapshot(dn)
            self._cas_bump_dn(
                delivery_note_id,
                expected_version=expected_version if expected_version is not None else int(dn.version),
                actor=actor,
                extra_values={"status": "CONFIRMED"},
            )
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

        updated = self.get_delivery_note(delivery_note_id)
        self.audit.log_activity(
            entity_type="DeliveryNote",
            entity_id=int(updated.delivery_note_id),
            entity_code=updated.dn_number or f"DN-{updated.delivery_note_id}",
            action="APPROVE",
            performed_by=actor,
            old_data=old_data,
            new_data=_delivery_note_snapshot(updated),
        )
        return updated

    def soft_delete_delivery_note(
        self,
        delivery_note_id: int,
        *,
        actor: str,
        expected_version: Optional[int] = None,
    ) -> DeliveryNote:
        begin_write_tx(self.db)
        try:
            dn = self._require_active_delivery_note(delivery_note_id)
            if dn.status in _LOCKED_STATUSES:
                raise dn_error(409, "DELIVERY_NOTE_LOCKED")

            old_data = _delivery_note_snapshot(dn)
            self._cas_bump_dn(
                delivery_note_id,
                expected_version=expected_version if expected_version is not None else int(dn.version),
                actor=actor,
                extra_values={"is_active": False},
            )
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

        updated = self.get_delivery_note(delivery_note_id)
        self.audit.log_activity(
            entity_type="DeliveryNote",
            entity_id=int(updated.delivery_note_id),
            entity_code=updated.dn_number or f"DN-{updated.delivery_note_id}",
            action="DELETE",
            performed_by=actor,
            old_data=old_data,
            new_data=_delivery_note_snapshot(updated),
        )
        return updated

    # ── Delivery Note Lines CRUD ─────────────────────────────────────────────

    def add_line(
        self,
        delivery_note_id: int,
        payload: DeliveryNoteLineCreate,
        *,
        actor: str,
    ) -> DeliveryNoteLine:
        begin_write_tx(self.db)
        try:
            dn = self._require_active_delivery_note(delivery_note_id)
            self._ensure_editable(dn)
            expected_version = (
                payload.expected_version if payload.expected_version is not None else int(dn.version)
            )
            dn_code = dn.dn_number or f"DN-{dn.delivery_note_id}"

            if self.repo.find_line_by_no(delivery_note_id, payload.line_no) is not None:
                raise dn_error(409, "DELIVERY_NOTE_DUPLICATE_LINE_NO")

            line = self._build_line_orm(delivery_note_id, payload, actor)
            self.db.add(line)
            self.db.flush()
            self._cas_bump_dn(delivery_note_id, expected_version=expected_version, actor=actor)
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            if _is_unique_violation(exc):
                raise dn_error(409, "DELIVERY_NOTE_DUPLICATE_LINE_NO") from exc
            raise
        except Exception:
            self.db.rollback()
            raise

        self.db.refresh(line)
        self.audit.log_activity(
            entity_type="DeliveryNote",
            entity_id=int(delivery_note_id),
            entity_code=dn_code,
            action="UPDATE",
            performed_by=actor,
            old_data=None,
            new_data={"added_line": _line_snapshot(line)},
        )
        return line

    def update_line(
        self,
        dn_line_id: int,
        payload: DeliveryNoteLineUpdate,
        *,
        actor: str,
    ) -> DeliveryNoteLine:
        begin_write_tx(self.db)
        try:
            line = self.repo.get_line(dn_line_id)
            if line is None:
                raise dn_error(404, "DELIVERY_NOTE_LINE_NOT_FOUND")
            dn = self._require_active_delivery_note(line.delivery_note_id)
            self._ensure_editable(dn)

            data = payload.model_dump(exclude_unset=True)
            req_version = data.pop("expected_version", None)
            expected_version = req_version if req_version is not None else int(dn.version)
            dn_code = dn.dn_number or f"DN-{dn.delivery_note_id}"

            if "line_no" in data:
                if (
                    self.repo.find_line_by_no(
                        line.delivery_note_id,
                        data["line_no"],
                        exclude_line_id=dn_line_id,
                    )
                    is not None
                ):
                    raise dn_error(409, "DELIVERY_NOTE_DUPLICATE_LINE_NO")

            self._validate_line_refs(
                invoice_line_id=data.get("invoice_line_id"),
                po_line_item_id=data.get("po_line_item_id"),
                handling_unit_id=data.get("handling_unit_id"),
            )

            old_line = _line_snapshot(line)
            for key, value in data.items():
                setattr(line, key, value)
            line.updated_at = _now()
            line.updated_by = actor
            self.db.flush()
            self._cas_bump_dn(line.delivery_note_id, expected_version=expected_version, actor=actor)
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            if _is_unique_violation(exc):
                raise dn_error(409, "DELIVERY_NOTE_DUPLICATE_LINE_NO") from exc
            raise
        except Exception:
            self.db.rollback()
            raise

        self.db.refresh(line)
        self.audit.log_activity(
            entity_type="DeliveryNote",
            entity_id=int(line.delivery_note_id),
            entity_code=dn_code,
            action="UPDATE",
            performed_by=actor,
            old_data={"line": old_line},
            new_data={"line": _line_snapshot(line)},
        )
        return line

    def delete_line(
        self,
        dn_line_id: int,
        *,
        actor: str,
        expected_version: Optional[int] = None,
    ) -> Dict[str, Any]:
        begin_write_tx(self.db)
        try:
            line = self.repo.get_line(dn_line_id)
            if line is None:
                raise dn_error(404, "DELIVERY_NOTE_LINE_NOT_FOUND")
            dn = self._require_active_delivery_note(line.delivery_note_id)
            self._ensure_editable(dn)

            eff_version = expected_version if expected_version is not None else int(dn.version)
            dn_id = int(line.delivery_note_id)
            dn_code = dn.dn_number or f"DN-{dn_id}"
            old_line = _line_snapshot(line)

            self.db.delete(line)
            self.db.flush()
            self._cas_bump_dn(dn_id, expected_version=eff_version, actor=actor)
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

        self.audit.log_activity(
            entity_type="DeliveryNote",
            entity_id=dn_id,
            entity_code=dn_code,
            action="UPDATE",
            performed_by=actor,
            old_data={"deleted_line": old_line},
            new_data=None,
        )
        return {"deleted": True, "dn_line_id": dn_line_id}

    # ── Controlled Read-Only Cutover Projection ──────────────────────────────

    def get_cutover_projection(self, import_file_id: int) -> Dict[str, Any]:
        """Strictly read-only comparison of relational records vs legacy JSON columns.

        NEVER mutates `import_files.invoices_data`, `import_files.packing_lists_data`,
        or `settings.USE_RELATIONAL_SUPPLIER_INVOICES`.
        PROFORMA invoices are strictly excluded from approved final invoice count & balance.
        """
        import_file = self.repo.get_import_file(import_file_id)
        if import_file is None:
            raise dn_error(404, "DELIVERY_NOTE_INVALID_REF")

        legacy_invoices = import_file.invoices_data
        legacy_inv_count = len(legacy_invoices) if isinstance(legacy_invoices, list) else 0
        legacy_pls = import_file.packing_lists_data
        legacy_pl_count = len(legacy_pls) if isinstance(legacy_pls, list) else 0

        rel_invoices = self.repo.list_active_invoices_for_file(import_file_id)
        proforma_count = 0
        approved_final_count = 0
        balance_by_ccy: Dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))

        for inv in rel_invoices:
            if inv.invoice_role == "PROFORMA":
                proforma_count += 1
                continue
            if inv.invoice_role in BALANCE_ELIGIBLE_ROLES and inv.approval_status == "APPROVED":
                approved_final_count += 1
                amt = round_money(_d(inv.computed_total_fx))
                if inv.invoice_role == "CREDIT_NOTE":
                    balance_by_ccy[inv.currency_code] -= amt
                else:
                    balance_by_ccy[inv.currency_code] += amt

        formatted_balances = {
            ccy: f"{round_money(val):.2f}" for ccy, val in sorted(balance_by_ccy.items())
        }

        rel_pl_count = self.repo.count_active_packing_lists_for_file(import_file_id)
        dn_statuses = self.repo.list_active_delivery_note_statuses_for_file(import_file_id)
        rel_dn_count = len(dn_statuses)
        rel_dn_confirmed_count = sum(1 for st in dn_statuses if st == "CONFIRMED")

        return {
            "import_file_id": import_file.import_file_id,
            "import_file_code": import_file.import_file_code,
            "read_only": True,
            "projection_mode": "READ_ONLY_LEGACY_COMPAT",
            "use_relational_supplier_invoices": bool(settings.USE_RELATIONAL_SUPPLIER_INVOICES),
            "legacy_invoices_data_count": legacy_inv_count,
            "legacy_packing_lists_data_count": legacy_pl_count,
            "relational_total_invoices_count": len(rel_invoices),
            "relational_proforma_invoices_count": proforma_count,
            "relational_approved_final_invoices_count": approved_final_count,
            "relational_approved_final_balance_by_currency": formatted_balances,
            "relational_packing_lists_count": rel_pl_count,
            "relational_delivery_notes_count": rel_dn_count,
            "relational_confirmed_delivery_notes_count": rel_dn_confirmed_count,
            "has_legacy_relational_invoice_gap": (
                legacy_inv_count != approved_final_count
            ),
        }
