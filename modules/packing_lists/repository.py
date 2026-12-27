"""SQLAlchemy repository for packing lists Stage 3 (PR-1C)."""

from __future__ import annotations

from typing import List, Optional

from sqlalchemy.orm import Session, selectinload

from modules.containers.model import ShipmentContainer
from modules.import_files.model import ImportFile
from modules.master_items.model import MasterItem
from modules.purchase_orders.model import POLineItem
from modules.supplier_documents.model import (
    ImportSupplierDocument,
    ImportSupplierDocumentVersion,
)
from modules.supplier_invoices.model import SupplierInvoice, SupplierInvoiceLine
from modules.suppliers.model import Supplier

from .model import (
    HandlingUnit,
    HandlingUnitContent,
    PackingList,
    PackingLotRecord,
)


class PackingListsRepository:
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

    def import_file_exists(self, import_file_id: int) -> bool:
        return (
            self.db.query(ImportFile.import_file_id)
            .filter(ImportFile.import_file_id == import_file_id)
            .first()
            is not None
        )

    def invoice_exists(self, invoice_id: int) -> bool:
        return (
            self.db.query(SupplierInvoice.invoice_id)
            .filter(SupplierInvoice.invoice_id == invoice_id)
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

    def master_item_exists(self, item_id: int) -> bool:
        return (
            self.db.query(MasterItem.item_id)
            .filter(MasterItem.item_id == item_id)
            .first()
            is not None
        )

    def container_exists(self, container_id: int) -> bool:
        return (
            self.db.query(ShipmentContainer.container_id)
            .filter(ShipmentContainer.container_id == container_id)
            .first()
            is not None
        )

    # ── Packing Lists ────────────────────────────────────────────────────────

    def _base_pl_query(self):
        return self.db.query(PackingList).options(
            selectinload(PackingList.handling_units).selectinload(HandlingUnit.contents),
            selectinload(PackingList.lot_records),
        )

    def list_packing_lists(
        self,
        *,
        supplier_id: Optional[int] = None,
        import_file_id: Optional[int] = None,
        invoice_id: Optional[int] = None,
        status: Optional[str] = None,
        include_inactive: bool = False,
    ) -> List[PackingList]:
        query = self._base_pl_query()
        if not include_inactive:
            query = query.filter(PackingList.is_active.is_(True))
        if supplier_id is not None:
            query = query.filter(PackingList.supplier_id == supplier_id)
        if import_file_id is not None:
            query = query.filter(PackingList.import_file_id == import_file_id)
        if invoice_id is not None:
            query = query.filter(PackingList.invoice_id == invoice_id)
        if status is not None:
            query = query.filter(PackingList.status == status)
        return query.order_by(PackingList.packing_list_id.desc()).all()

    def get_packing_list(self, packing_list_id: int) -> Optional[PackingList]:
        return (
            self._base_pl_query()
            .filter(PackingList.packing_list_id == packing_list_id)
            .first()
        )

    # ── Handling Units ───────────────────────────────────────────────────────

    def get_unit(self, handling_unit_id: int) -> Optional[HandlingUnit]:
        return (
            self.db.query(HandlingUnit)
            .options(selectinload(HandlingUnit.contents))
            .filter(HandlingUnit.handling_unit_id == handling_unit_id)
            .first()
        )

    def list_active_units(self, packing_list_id: int) -> List[HandlingUnit]:
        return (
            self.db.query(HandlingUnit)
            .filter(
                HandlingUnit.packing_list_id == packing_list_id,
                HandlingUnit.is_active.is_(True),
            )
            .order_by(HandlingUnit.handling_unit_id.asc())
            .all()
        )

    def find_unit_by_code(
        self,
        packing_list_id: int,
        unit_code: str,
        *,
        exclude_unit_id: Optional[int] = None,
    ) -> Optional[HandlingUnit]:
        query = self.db.query(HandlingUnit).filter(
            HandlingUnit.packing_list_id == packing_list_id,
            HandlingUnit.unit_code == unit_code,
        )
        if exclude_unit_id is not None:
            query = query.filter(HandlingUnit.handling_unit_id != exclude_unit_id)
        return query.first()

    def has_active_child_units(self, handling_unit_id: int) -> bool:
        return (
            self.db.query(HandlingUnit.handling_unit_id)
            .filter(
                HandlingUnit.parent_unit_id == handling_unit_id,
                HandlingUnit.is_active.is_(True),
            )
            .first()
            is not None
        )

    def has_lot_records_for_unit(self, handling_unit_id: int) -> bool:
        return (
            self.db.query(PackingLotRecord.lot_record_id)
            .filter(PackingLotRecord.handling_unit_id == handling_unit_id)
            .first()
            is not None
        )

    def has_delivery_note_lines_for_unit(self, handling_unit_id: int) -> bool:
        from modules.delivery_notes.model import DeliveryNoteLine

        return (
            self.db.query(DeliveryNoteLine.dn_line_id)
            .filter(DeliveryNoteLine.handling_unit_id == handling_unit_id)
            .first()
            is not None
        )

    # ── Contents ─────────────────────────────────────────────────────────────

    def get_content(self, content_id: int) -> Optional[HandlingUnitContent]:
        return (
            self.db.query(HandlingUnitContent)
            .filter(HandlingUnitContent.content_id == content_id)
            .first()
        )

    # ── Lot Records ──────────────────────────────────────────────────────────

    def get_lot_record(self, lot_record_id: int) -> Optional[PackingLotRecord]:
        return (
            self.db.query(PackingLotRecord)
            .filter(PackingLotRecord.lot_record_id == lot_record_id)
            .first()
        )

    def list_lot_records(
        self,
        packing_list_id: int,
        *,
        handling_unit_id: Optional[int] = None,
        unlinked_only: bool = False,
    ) -> List[PackingLotRecord]:
        query = self.db.query(PackingLotRecord).filter(
            PackingLotRecord.packing_list_id == packing_list_id
        )
        if unlinked_only:
            query = query.filter(PackingLotRecord.handling_unit_id.is_(None))
        elif handling_unit_id is not None:
            query = query.filter(PackingLotRecord.handling_unit_id == handling_unit_id)
        return query.order_by(PackingLotRecord.lot_record_id.asc()).all()
