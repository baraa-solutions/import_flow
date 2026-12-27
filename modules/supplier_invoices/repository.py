"""SQLAlchemy repository for supplier invoices Stage 2 (PR-1B)."""

from __future__ import annotations

from decimal import Decimal
from typing import List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload

from modules.financial_approval.model import PaymentRequestSession
from modules.import_files.model import ImportFile
from modules.master_items.model import ItemSupplierCatalog, MasterItem
from modules.notifications.model import SystemNotification
from modules.purchase_orders.model import POLineItem, PurchaseOrder
from modules.smart_tasks.model import SmartTask
from modules.supplier_documents.model import (
    ImportSupplierDocument,
    ImportSupplierDocumentVersion,
)
from modules.supplier_refunds.model import SupplierRefund
from modules.suppliers.model import Supplier

from .model import (
    PoLineInvoiceAllocation,
    SupplierInvoice,
    SupplierInvoiceCharge,
    SupplierInvoiceLine,
    SupplierInvoiceSwiftException,
)


class SupplierInvoicesRepository:
    def __init__(self, db: Session):
        self.db = db

    # ── Reference checks ─────────────────────────────────────────────────────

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

    def master_item_exists(self, item_id: int) -> bool:
        return (
            self.db.query(MasterItem.item_id)
            .filter(MasterItem.item_id == item_id)
            .first()
            is not None
        )

    def catalog_exists(self, catalog_id: int) -> bool:
        return (
            self.db.query(ItemSupplierCatalog.catalog_id)
            .filter(ItemSupplierCatalog.catalog_id == catalog_id)
            .first()
            is not None
        )

    def get_po(self, po_id: int) -> Optional[PurchaseOrder]:
        return self.db.query(PurchaseOrder).filter(PurchaseOrder.po_id == po_id).first()

    def get_po_line_item(self, item_id: int) -> Optional[POLineItem]:
        return self.db.query(POLineItem).filter(POLineItem.item_id == item_id).first()

    # ── Supplier Invoices ────────────────────────────────────────────────────

    def _base_invoice_query(self):
        return self.db.query(SupplierInvoice).options(
            selectinload(SupplierInvoice.lines),
            selectinload(SupplierInvoice.charges),
            selectinload(SupplierInvoice.swift_exceptions),
        )

    def list_invoices(
        self,
        *,
        supplier_id: Optional[int] = None,
        import_file_id: Optional[int] = None,
        invoice_role: Optional[str] = None,
        approval_status: Optional[str] = None,
        currency_code: Optional[str] = None,
        include_inactive: bool = False,
    ) -> List[SupplierInvoice]:
        query = self._base_invoice_query()
        if not include_inactive:
            query = query.filter(SupplierInvoice.is_active.is_(True))
        if supplier_id is not None:
            query = query.filter(SupplierInvoice.supplier_id == supplier_id)
        if import_file_id is not None:
            query = query.filter(SupplierInvoice.import_file_id == import_file_id)
        if invoice_role is not None:
            query = query.filter(SupplierInvoice.invoice_role == invoice_role)
        if approval_status is not None:
            query = query.filter(SupplierInvoice.approval_status == approval_status)
        if currency_code is not None:
            query = query.filter(SupplierInvoice.currency_code == currency_code.upper())
        return query.order_by(SupplierInvoice.invoice_id.desc()).all()

    def get_invoice(self, invoice_id: int) -> Optional[SupplierInvoice]:
        return (
            self._base_invoice_query()
            .filter(SupplierInvoice.invoice_id == invoice_id)
            .first()
        )

    def find_active_invoice_by_number(
        self,
        supplier_id: int,
        invoice_role: str,
        normalized_invoice_number: str,
        *,
        exclude_invoice_id: Optional[int] = None,
    ) -> Optional[SupplierInvoice]:
        query = self.db.query(SupplierInvoice).filter(
            SupplierInvoice.supplier_id == supplier_id,
            SupplierInvoice.invoice_role == invoice_role,
            SupplierInvoice.normalized_invoice_number == normalized_invoice_number,
            SupplierInvoice.is_active.is_(True),
            SupplierInvoice.approval_status.notin_(("SUPERSEDED", "CANCELLED")),
        )
        if exclude_invoice_id is not None:
            query = query.filter(SupplierInvoice.invoice_id != exclude_invoice_id)
        return query.first()

    # ── Lines ────────────────────────────────────────────────────────────────

    def list_lines(self, invoice_id: int) -> List[SupplierInvoiceLine]:
        return (
            self.db.query(SupplierInvoiceLine)
            .filter(SupplierInvoiceLine.invoice_id == invoice_id)
            .order_by(SupplierInvoiceLine.line_no.asc())
            .all()
        )

    def get_line(self, invoice_line_id: int) -> Optional[SupplierInvoiceLine]:
        return (
            self.db.query(SupplierInvoiceLine)
            .filter(SupplierInvoiceLine.invoice_line_id == invoice_line_id)
            .first()
        )

    def find_line_by_no(
        self,
        invoice_id: int,
        line_no: int,
        *,
        exclude_line_id: Optional[int] = None,
    ) -> Optional[SupplierInvoiceLine]:
        query = self.db.query(SupplierInvoiceLine).filter(
            SupplierInvoiceLine.invoice_id == invoice_id,
            SupplierInvoiceLine.line_no == line_no,
        )
        if exclude_line_id is not None:
            query = query.filter(SupplierInvoiceLine.invoice_line_id != exclude_line_id)
        return query.first()

    # ── Charges ──────────────────────────────────────────────────────────────

    def list_charges(self, invoice_id: int) -> List[SupplierInvoiceCharge]:
        return (
            self.db.query(SupplierInvoiceCharge)
            .filter(SupplierInvoiceCharge.invoice_id == invoice_id)
            .order_by(SupplierInvoiceCharge.charge_id.asc())
            .all()
        )

    def get_charge(self, charge_id: int) -> Optional[SupplierInvoiceCharge]:
        return (
            self.db.query(SupplierInvoiceCharge)
            .filter(SupplierInvoiceCharge.charge_id == charge_id)
            .first()
        )

    # ── Allocations ──────────────────────────────────────────────────────────

    def list_allocations(
        self,
        *,
        po_id: Optional[int] = None,
        po_line_item_id: Optional[int] = None,
        invoice_line_id: Optional[int] = None,
    ) -> List[PoLineInvoiceAllocation]:
        query = self.db.query(PoLineInvoiceAllocation)
        if po_id is not None:
            query = query.filter(PoLineInvoiceAllocation.po_id == po_id)
        if po_line_item_id is not None:
            query = query.filter(PoLineInvoiceAllocation.po_line_item_id == po_line_item_id)
        if invoice_line_id is not None:
            query = query.filter(PoLineInvoiceAllocation.invoice_line_id == invoice_line_id)
        return query.order_by(PoLineInvoiceAllocation.allocation_id.asc()).all()

    def get_allocation(self, allocation_id: int) -> Optional[PoLineInvoiceAllocation]:
        return (
            self.db.query(PoLineInvoiceAllocation)
            .filter(PoLineInvoiceAllocation.allocation_id == allocation_id)
            .first()
        )

    def find_allocation(
        self, po_line_item_id: int, invoice_line_id: int
    ) -> Optional[PoLineInvoiceAllocation]:
        return (
            self.db.query(PoLineInvoiceAllocation)
            .filter(
                PoLineInvoiceAllocation.po_line_item_id == po_line_item_id,
                PoLineInvoiceAllocation.invoice_line_id == invoice_line_id,
            )
            .first()
        )

    # ── SWIFT Transfers, Exceptions, Alerts, Tasks, Refunds ──────────────────

    def list_swift_payments_for_file(
        self, import_file_id: Optional[int]
    ) -> List[PaymentRequestSession]:
        if import_file_id is None:
            return []
        return (
            self.db.query(PaymentRequestSession)
            .filter(
                PaymentRequestSession.import_file_id == import_file_id,
                PaymentRequestSession.is_active.is_(True),
                PaymentRequestSession.swift_transferred_amount.isnot(None),
                PaymentRequestSession.swift_transferred_amount > 0,
            )
            .order_by(PaymentRequestSession.payment_id.asc())
            .all()
        )

    def get_active_swift_exception(
        self, invoice_id: int
    ) -> Optional[SupplierInvoiceSwiftException]:
        return (
            self.db.query(SupplierInvoiceSwiftException)
            .filter(
                SupplierInvoiceSwiftException.invoice_id == invoice_id,
                SupplierInvoiceSwiftException.is_active.is_(True),
            )
            .order_by(SupplierInvoiceSwiftException.exception_id.desc())
            .first()
        )

    def get_mismatch_notification(
        self, invoice_id: int
    ) -> Optional[SystemNotification]:
        return (
            self.db.query(SystemNotification)
            .filter(
                SystemNotification.category == "INVOICE_SWIFT_MISMATCH",
                SystemNotification.entity_type == "SupplierInvoice",
                SystemNotification.entity_id == invoice_id,
            )
            .order_by(SystemNotification.notification_id.asc())
            .first()
        )

    def get_mismatch_task(self, task_code: str) -> Optional[SmartTask]:
        return (
            self.db.query(SmartTask)
            .filter(SmartTask.task_code == task_code)
            .first()
        )

    def get_refund_by_code(self, refund_code: str) -> Optional[SupplierRefund]:
        return (
            self.db.query(SupplierRefund)
            .filter(SupplierRefund.refund_code == refund_code)
            .first()
        )

    def list_import_files_with_legacy_invoices(self) -> List[ImportFile]:
        return (
            self.db.query(ImportFile)
            .filter(ImportFile.invoices_data.isnot(None))
            .order_by(ImportFile.import_file_id.asc())
            .all()
        )
