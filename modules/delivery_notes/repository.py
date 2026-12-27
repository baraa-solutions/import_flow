"""SQLAlchemy repository for delivery notes Stage 4 (PR-1D)."""

from __future__ import annotations

from typing import List, Optional

from sqlalchemy.orm import Session, selectinload

from modules.import_files.model import ImportFile
from modules.packing_lists.model import HandlingUnit, PackingList
from modules.purchase_orders.model import POLineItem
from modules.supplier_documents.model import (
    ImportSupplierDocument,
    ImportSupplierDocumentVersion,
)
from modules.supplier_invoices.model import SupplierInvoice, SupplierInvoiceLine
from modules.suppliers.model import Supplier

from .model import DeliveryNote, DeliveryNoteLine


class DeliveryNotesRepository:
    def __init__(self, db: Session):
        self.db = db

    # ── Reference checks ─────────────────────────────────────────────────────

    def document_exists(self, document_id: int) -> bool:
        return (
            self.db.query(ImportSupplierDocument.document_id)
            .filter(ImportSupplierDocument.document_id == document_id)
            .first()
            is not None
        )

    def document_version_exists(self, version_id: int) -> bool:
        return (
            self.db.query(ImportSupplierDocumentVersion.version_id)
            .filter(ImportSupplierDocumentVersion.version_id == version_id)
            .first()
            is not None
        )

    def supplier_exists(self, supplier_id: int) -> bool:
        return (
            self.db.query(Supplier.supplier_id)
            .filter(Supplier.supplier_id == supplier_id)
            .first()
            is not None
        )

    def get_import_file(self, import_file_id: int) -> Optional[ImportFile]:
        return (
            self.db.query(ImportFile)
            .filter(ImportFile.import_file_id == import_file_id)
            .first()
        )

    def import_file_exists(self, import_file_id: int) -> bool:
        return (
            self.db.query(ImportFile.import_file_id)
            .filter(ImportFile.import_file_id == import_file_id)
            .first()
            is not None
        )

    def invoice_line_exists(self, invoice_line_id: int) -> bool:
        return (
            self.db.query(SupplierInvoiceLine.invoice_line_id)
            .filter(SupplierInvoiceLine.invoice_line_id == invoice_line_id)
            .first()
            is not None
        )

    def po_line_item_exists(self, item_id: int) -> bool:
        return (
            self.db.query(POLineItem.item_id)
            .filter(POLineItem.item_id == item_id)
            .first()
            is not None
        )

    def active_handling_unit_exists(self, handling_unit_id: int) -> bool:
        return (
            self.db.query(HandlingUnit.handling_unit_id)
            .filter(
                HandlingUnit.handling_unit_id == handling_unit_id,
                HandlingUnit.is_active.is_(True),
            )
            .first()
            is not None
        )

    # ── Delivery Notes ───────────────────────────────────────────────────────

    def _base_dn_query(self):
        return self.db.query(DeliveryNote).options(selectinload(DeliveryNote.lines))

    def list_delivery_notes(
        self,
        *,
        supplier_id: Optional[int] = None,
        import_file_id: Optional[int] = None,
        status: Optional[str] = None,
        include_inactive: bool = False,
    ) -> List[DeliveryNote]:
        query = self._base_dn_query()
        if not include_inactive:
            query = query.filter(DeliveryNote.is_active.is_(True))
        if supplier_id is not None:
            query = query.filter(DeliveryNote.supplier_id == supplier_id)
        if import_file_id is not None:
            query = query.filter(DeliveryNote.import_file_id == import_file_id)
        if status is not None:
            query = query.filter(DeliveryNote.status == status)
        return query.order_by(DeliveryNote.delivery_note_id.desc()).all()

    def get_delivery_note(self, delivery_note_id: int) -> Optional[DeliveryNote]:
        return (
            self._base_dn_query()
            .filter(DeliveryNote.delivery_note_id == delivery_note_id)
            .first()
        )

    # ── Delivery Note Lines ──────────────────────────────────────────────────

    def get_line(self, dn_line_id: int) -> Optional[DeliveryNoteLine]:
        return (
            self.db.query(DeliveryNoteLine)
            .filter(DeliveryNoteLine.dn_line_id == dn_line_id)
            .first()
        )

    def find_line_by_no(
        self,
        delivery_note_id: int,
        line_no: int,
        *,
        exclude_line_id: Optional[int] = None,
    ) -> Optional[DeliveryNoteLine]:
        query = self.db.query(DeliveryNoteLine).filter(
            DeliveryNoteLine.delivery_note_id == delivery_note_id,
            DeliveryNoteLine.line_no == line_no,
        )
        if exclude_line_id is not None:
            query = query.filter(DeliveryNoteLine.dn_line_id != exclude_line_id)
        return query.first()

    # ── Read-Only Cutover Projection Queries ─────────────────────────────────

    def list_active_invoices_for_file(self, import_file_id: int) -> List[SupplierInvoice]:
        return (
            self.db.query(SupplierInvoice)
            .filter(
                SupplierInvoice.import_file_id == import_file_id,
                SupplierInvoice.is_active.is_(True),
            )
            .all()
        )

    def count_active_packing_lists_for_file(self, import_file_id: int) -> int:
        return (
            self.db.query(PackingList.packing_list_id)
            .filter(
                PackingList.import_file_id == import_file_id,
                PackingList.is_active.is_(True),
            )
            .count()
        )

    def list_active_delivery_note_statuses_for_file(self, import_file_id: int) -> List[str]:
        rows = (
            self.db.query(DeliveryNote.status)
            .filter(
                DeliveryNote.import_file_id == import_file_id,
                DeliveryNote.is_active.is_(True),
            )
            .all()
        )
        return [r[0] for r in rows]
