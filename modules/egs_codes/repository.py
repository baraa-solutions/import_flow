"""SQLAlchemy repository for Batch 1 optional EGS tool (PR-1E)."""

from __future__ import annotations

from typing import List, Optional

from sqlalchemy.orm import Session

from modules.import_companies.model import ImportCompany
from modules.import_files.model import ImportFile
from modules.suppliers.model import Supplier

from .model import EgsCodeMapping


class EgsCodesRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_import_company(self, company_id: int) -> Optional[ImportCompany]:
        return (
            self.db.query(ImportCompany)
            .filter(ImportCompany.company_id == company_id)
            .first()
        )

    def get_supplier(self, supplier_id: int) -> Optional[Supplier]:
        return (
            self.db.query(Supplier)
            .filter(Supplier.supplier_id == supplier_id)
            .first()
        )

    def import_file_exists(self, import_file_id: int) -> bool:
        return (
            self.db.query(ImportFile.import_file_id)
            .filter(ImportFile.import_file_id == import_file_id)
            .first()
            is not None
        )

    def list_mappings(
        self,
        *,
        import_company_id: Optional[int] = None,
        supplier_id: Optional[int] = None,
        tracking_status: Optional[str] = None,
        include_inactive: bool = False,
    ) -> List[EgsCodeMapping]:
        query = self.db.query(EgsCodeMapping)
        if not include_inactive:
            query = query.filter(EgsCodeMapping.is_active.is_(True))
        if import_company_id is not None:
            query = query.filter(EgsCodeMapping.import_company_id == import_company_id)
        if supplier_id is not None:
            query = query.filter(EgsCodeMapping.supplier_id == supplier_id)
        if tracking_status is not None:
            query = query.filter(EgsCodeMapping.tracking_status == tracking_status)
        return query.order_by(EgsCodeMapping.egs_mapping_id.asc()).all()

    def get_mapping(self, egs_mapping_id: int) -> Optional[EgsCodeMapping]:
        return (
            self.db.query(EgsCodeMapping)
            .filter(EgsCodeMapping.egs_mapping_id == egs_mapping_id)
            .first()
        )

    def find_active_by_key(
        self,
        import_company_id: int,
        supplier_id: int,
        supplier_item_code: str,
        *,
        exclude_mapping_id: Optional[int] = None,
    ) -> Optional[EgsCodeMapping]:
        query = self.db.query(EgsCodeMapping).filter(
            EgsCodeMapping.import_company_id == import_company_id,
            EgsCodeMapping.supplier_id == supplier_id,
            EgsCodeMapping.supplier_item_code == supplier_item_code,
            EgsCodeMapping.is_active.is_(True),
        )
        if exclude_mapping_id is not None:
            query = query.filter(EgsCodeMapping.egs_mapping_id != exclude_mapping_id)
        return query.first()

    def list_active_by_normalized_code(
        self,
        import_company_id: int,
        supplier_id: int,
        normalized_item_code: str,
    ) -> List[EgsCodeMapping]:
        return (
            self.db.query(EgsCodeMapping)
            .filter(
                EgsCodeMapping.import_company_id == import_company_id,
                EgsCodeMapping.supplier_id == supplier_id,
                EgsCodeMapping.normalized_item_code == normalized_item_code,
                EgsCodeMapping.is_active.is_(True),
            )
            .all()
        )
