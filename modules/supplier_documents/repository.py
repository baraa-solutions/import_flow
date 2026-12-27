"""SQLAlchemy repository for supplier documents, versions, aliases, material codes, and UOM conversions."""

from __future__ import annotations

from typing import List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from modules.import_files.model import ImportFile
from modules.master_items.model import ItemSupplierCatalog, MasterItem
from modules.suppliers.model import Supplier

from .model import (
    ImportSupplierDocument,
    ImportSupplierDocumentVersion,
    ItemUomConversion,
    SupplierCodeAlias,
    SupplierMaterialCode,
)


class SupplierDocumentsRepository:
    def __init__(self, db: Session):
        self.db = db

    # ── Reference existence checks ───────────────────────────────────────────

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

    def master_item_exists(self, item_id: int) -> bool:
        return (
            self.db.query(MasterItem.item_id)
            .filter(MasterItem.item_id == item_id)
            .first()
            is not None
        )

    def get_catalog_entry(self, catalog_id: int) -> Optional[ItemSupplierCatalog]:
        return (
            self.db.query(ItemSupplierCatalog)
            .filter(ItemSupplierCatalog.catalog_id == catalog_id)
            .first()
        )

    # ── Import Supplier Documents ────────────────────────────────────────────

    def list_documents(
        self,
        *,
        supplier_id: Optional[int] = None,
        import_file_id: Optional[int] = None,
        doc_category: Optional[str] = None,
        lifecycle_status: Optional[str] = None,
        include_inactive: bool = False,
    ) -> List[ImportSupplierDocument]:
        query = self.db.query(ImportSupplierDocument)
        if not include_inactive:
            query = query.filter(ImportSupplierDocument.is_active.is_(True))
        if supplier_id is not None:
            query = query.filter(ImportSupplierDocument.supplier_id == supplier_id)
        if import_file_id is not None:
            query = query.filter(ImportSupplierDocument.import_file_id == import_file_id)
        if doc_category is not None:
            query = query.filter(ImportSupplierDocument.doc_category == doc_category)
        if lifecycle_status is not None:
            query = query.filter(ImportSupplierDocument.lifecycle_status == lifecycle_status)
        return query.order_by(ImportSupplierDocument.document_id.desc()).all()

    def get_document(self, document_id: int) -> Optional[ImportSupplierDocument]:
        return (
            self.db.query(ImportSupplierDocument)
            .filter(ImportSupplierDocument.document_id == document_id)
            .first()
        )

    def get_document_by_uid(self, document_uid: str) -> Optional[ImportSupplierDocument]:
        return (
            self.db.query(ImportSupplierDocument)
            .filter(ImportSupplierDocument.document_uid == document_uid)
            .first()
        )

    def add_document(self, doc: ImportSupplierDocument) -> ImportSupplierDocument:
        self.db.add(doc)
        self.db.commit()
        self.db.refresh(doc)
        return doc

    # ── Document Versions (append-only) ──────────────────────────────────────

    def list_versions(self, document_id: int) -> List[ImportSupplierDocumentVersion]:
        return (
            self.db.query(ImportSupplierDocumentVersion)
            .filter(ImportSupplierDocumentVersion.document_id == document_id)
            .order_by(ImportSupplierDocumentVersion.version_no.asc())
            .all()
        )

    def get_version(self, version_id: int) -> Optional[ImportSupplierDocumentVersion]:
        return (
            self.db.query(ImportSupplierDocumentVersion)
            .filter(ImportSupplierDocumentVersion.version_id == version_id)
            .first()
        )

    def next_version_no(self, document_id: int) -> int:
        max_ver = (
            self.db.query(func.max(ImportSupplierDocumentVersion.version_no))
            .filter(ImportSupplierDocumentVersion.document_id == document_id)
            .scalar()
        )
        return int(max_ver or 0) + 1

    def add_version(
        self,
        doc: ImportSupplierDocument,
        ver: ImportSupplierDocumentVersion,
        *,
        set_as_current: bool,
        commit: bool = True,
    ) -> ImportSupplierDocumentVersion:
        self.db.add(ver)
        self.db.flush()
        if set_as_current and commit:
            doc.current_version_id = ver.version_id
        if commit:
            self.db.commit()
            self.db.refresh(ver)
        return ver

    # ── Supplier Code Aliases ────────────────────────────────────────────────

    def list_code_aliases(
        self,
        *,
        supplier_id: Optional[int] = None,
        catalog_id: Optional[int] = None,
        code_role: Optional[str] = None,
        include_inactive: bool = False,
    ) -> List[SupplierCodeAlias]:
        query = self.db.query(SupplierCodeAlias)
        if not include_inactive:
            query = query.filter(SupplierCodeAlias.is_active.is_(True))
        if supplier_id is not None:
            query = query.filter(SupplierCodeAlias.supplier_id == supplier_id)
        if catalog_id is not None:
            query = query.filter(SupplierCodeAlias.catalog_id == catalog_id)
        if code_role is not None:
            query = query.filter(SupplierCodeAlias.code_role == code_role)
        return query.order_by(SupplierCodeAlias.alias_id.desc()).all()

    def get_code_alias(self, alias_id: int) -> Optional[SupplierCodeAlias]:
        return (
            self.db.query(SupplierCodeAlias)
            .filter(SupplierCodeAlias.alias_id == alias_id)
            .first()
        )

    def find_active_code_alias(
        self,
        supplier_id: int,
        normalized_alias_code: str,
        *,
        exclude_alias_id: Optional[int] = None,
    ) -> Optional[SupplierCodeAlias]:
        query = self.db.query(SupplierCodeAlias).filter(
            SupplierCodeAlias.supplier_id == supplier_id,
            SupplierCodeAlias.normalized_alias_code == normalized_alias_code,
            SupplierCodeAlias.is_active.is_(True),
        )
        if exclude_alias_id is not None:
            query = query.filter(SupplierCodeAlias.alias_id != exclude_alias_id)
        return query.first()

    def add_code_alias(self, alias: SupplierCodeAlias) -> SupplierCodeAlias:
        self.db.add(alias)
        self.db.commit()
        self.db.refresh(alias)
        return alias

    # ── Supplier Material Codes ──────────────────────────────────────────────

    def list_material_codes(
        self,
        *,
        supplier_id: Optional[int] = None,
        include_inactive: bool = False,
    ) -> List[SupplierMaterialCode]:
        query = self.db.query(SupplierMaterialCode)
        if not include_inactive:
            query = query.filter(SupplierMaterialCode.is_active.is_(True))
        if supplier_id is not None:
            query = query.filter(SupplierMaterialCode.supplier_id == supplier_id)
        return query.order_by(SupplierMaterialCode.material_code_id.desc()).all()

    def get_material_code(self, material_code_id: int) -> Optional[SupplierMaterialCode]:
        return (
            self.db.query(SupplierMaterialCode)
            .filter(SupplierMaterialCode.material_code_id == material_code_id)
            .first()
        )

    def find_active_material_code(
        self,
        supplier_id: int,
        normalized_material_code: str,
        *,
        exclude_material_code_id: Optional[int] = None,
    ) -> Optional[SupplierMaterialCode]:
        query = self.db.query(SupplierMaterialCode).filter(
            SupplierMaterialCode.supplier_id == supplier_id,
            SupplierMaterialCode.normalized_material_code == normalized_material_code,
            SupplierMaterialCode.is_active.is_(True),
        )
        if exclude_material_code_id is not None:
            query = query.filter(
                SupplierMaterialCode.material_code_id != exclude_material_code_id
            )
        return query.first()

    def add_material_code(self, row: SupplierMaterialCode) -> SupplierMaterialCode:
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    # ── Item UOM Conversions ─────────────────────────────────────────────────

    def list_uom_conversions(
        self,
        *,
        master_item_id: Optional[int] = None,
        supplier_id: Optional[int] = None,
        is_verified: Optional[bool] = None,
        include_inactive: bool = False,
    ) -> List[ItemUomConversion]:
        query = self.db.query(ItemUomConversion)
        if not include_inactive:
            query = query.filter(ItemUomConversion.is_active.is_(True))
        if master_item_id is not None:
            query = query.filter(ItemUomConversion.master_item_id == master_item_id)
        if supplier_id is not None:
            query = query.filter(ItemUomConversion.supplier_id == supplier_id)
        if is_verified is not None:
            query = query.filter(ItemUomConversion.is_verified.is_(is_verified))
        return query.order_by(ItemUomConversion.conversion_id.desc()).all()

    def get_uom_conversion(self, conversion_id: int) -> Optional[ItemUomConversion]:
        return (
            self.db.query(ItemUomConversion)
            .filter(ItemUomConversion.conversion_id == conversion_id)
            .first()
        )

    def add_uom_conversion(self, row: ItemUomConversion) -> ItemUomConversion:
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    # ── Catalog Hygiene (read-only) ──────────────────────────────────────────

    def list_catalog_rows_for_duplicate_check(
        self,
        *,
        supplier_id: Optional[int] = None,
        include_inactive: bool = False,
    ) -> List[ItemSupplierCatalog]:
        query = self.db.query(ItemSupplierCatalog)
        if not include_inactive:
            query = query.filter(ItemSupplierCatalog.is_active.is_(True))
        if supplier_id is not None:
            query = query.filter(ItemSupplierCatalog.supplier_id == supplier_id)
        return query.order_by(
            ItemSupplierCatalog.supplier_id.asc(),
            ItemSupplierCatalog.catalog_id.asc(),
        ).all()
