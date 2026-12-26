"""
Master Items Repository (MD-ITEM-001)
Database operations and queries for Master Items, Supplier Catalogs, and Price History.
"""

from __future__ import annotations

from datetime import datetime, timezone
import re
from typing import List, Optional, Tuple
from sqlalchemy import or_, desc
from sqlalchemy.orm import Session, joinedload

from modules.master_items.model import (
    MasterItem,
    ItemSupplierCatalog,
    ItemPriceHistory,
)


class MasterItemRepository:

    @staticmethod
    def get_by_id(db: Session, item_id: int) -> Optional[MasterItem]:
        return db.query(MasterItem).filter(
            MasterItem.item_id == item_id,
            MasterItem.is_active == True,
        ).first()

    @staticmethod
    def get_by_code(db: Session, item_code: str) -> Optional[MasterItem]:
        return db.query(MasterItem).filter(
            MasterItem.item_code == item_code.strip(),
            MasterItem.is_active == True,
        ).first()

    @staticmethod
    def list_items(
        db: Session,
        search: Optional[str] = None,
        category: Optional[str] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> Tuple[List[MasterItem], int]:
        query = db.query(MasterItem).filter(MasterItem.is_active == True)

        if category:
            query = query.filter(MasterItem.product_category == category)

        if search:
            term = f"%{search.strip()}%"
            query = query.filter(
                or_(
                    MasterItem.item_code.ilike(term),
                    MasterItem.description_ar.ilike(term),
                    MasterItem.description_en.ilike(term),
                )
            )

        total = query.count()
        items = query.order_by(MasterItem.item_code.asc()).offset(skip).limit(limit).all()
        return items, total

    @staticmethod
    def list_all_for_export(
        db: Session,
        search: Optional[str] = None,
        category: Optional[str] = None,
        include_inactive: bool = True,
    ) -> List[MasterItem]:
        query = db.query(MasterItem).options(joinedload(MasterItem.tariff))
        if not include_inactive:
            query = query.filter(MasterItem.is_active == True)

        if category:
            query = query.filter(MasterItem.product_category == category)

        if search:
            term = f"%{search.strip()}%"
            query = query.filter(
                or_(
                    MasterItem.item_code.ilike(term),
                    MasterItem.description_ar.ilike(term),
                    MasterItem.description_en.ilike(term),
                )
            )

        return query.order_by(MasterItem.item_code.asc()).all()

    @staticmethod
    def create(db: Session, item: MasterItem) -> MasterItem:
        db.add(item)
        db.flush()
        return item

    @staticmethod
    def update(db: Session, item: MasterItem) -> MasterItem:
        db.flush()
        return item

    @staticmethod
    def soft_delete(db: Session, item: MasterItem, deleted_by: Optional[str] = None) -> MasterItem:
        item.is_active = False
        item.deleted_at = datetime.now(timezone.utc)
        item.deleted_by = deleted_by
        db.flush()
        return item


class ItemSupplierCatalogRepository:

    @staticmethod
    def get_by_id(db: Session, catalog_id: int) -> Optional[ItemSupplierCatalog]:
        return db.query(ItemSupplierCatalog).filter(
            ItemSupplierCatalog.catalog_id == catalog_id,
            ItemSupplierCatalog.is_active == True,
        ).first()

    @staticmethod
    def _normalize_code(code: Optional[str]) -> str:
        return re.sub(r"[^A-Z0-9]", "", (code or "").strip().upper())

    @classmethod
    def find_by_supplier_and_code(
        cls,
        db: Session,
        supplier_id: int,
        raw_code: str,
    ) -> List[ItemSupplierCatalog]:
        """Find active supplier-catalog entries matching ``(supplier_id, normalized_code)``."""
        norm_target = cls._normalize_code(raw_code)
        if not supplier_id or not norm_target:
            return []
        candidates = (
            db.query(ItemSupplierCatalog)
            .join(MasterItem, MasterItem.item_id == ItemSupplierCatalog.item_id)
            .filter(
                ItemSupplierCatalog.supplier_id == supplier_id,
                ItemSupplierCatalog.is_active == True,
                MasterItem.is_active == True,
                ItemSupplierCatalog.supplier_item_code.isnot(None),
            )
            .all()
        )
        return [c for c in candidates if cls._normalize_code(c.supplier_item_code) == norm_target]

    @staticmethod
    def has_other_supplier_link(db: Session, item_id: int, supplier_id: int) -> bool:
        """True if this MasterItem is already linked to a different active supplier."""
        return (
            db.query(ItemSupplierCatalog.catalog_id)
            .filter(
                ItemSupplierCatalog.item_id == item_id,
                ItemSupplierCatalog.supplier_id != supplier_id,
                ItemSupplierCatalog.is_active == True,
            )
            .first()
            is not None
        )

    @staticmethod
    def list_by_item(db: Session, item_id: int) -> List[ItemSupplierCatalog]:
        return db.query(ItemSupplierCatalog).filter(
            ItemSupplierCatalog.item_id == item_id,
            ItemSupplierCatalog.is_active == True,
        ).order_by(
            ItemSupplierCatalog.is_preferred_supplier.desc(),
            ItemSupplierCatalog.last_confirmed_price.asc(),
        ).all()

    @staticmethod
    def create(db: Session, catalog: ItemSupplierCatalog) -> ItemSupplierCatalog:
        db.add(catalog)
        db.flush()
        return catalog

    @staticmethod
    def update(db: Session, catalog: ItemSupplierCatalog) -> ItemSupplierCatalog:
        db.flush()
        return catalog

    @staticmethod
    def delete(db: Session, catalog: ItemSupplierCatalog) -> None:
        catalog.is_active = False
        db.flush()


class ItemPriceHistoryRepository:

    @staticmethod
    def record(db: Session, record: ItemPriceHistory) -> ItemPriceHistory:
        db.add(record)
        db.flush()
        return record

    @staticmethod
    def list_by_item(db: Session, item_id: int, limit: int = 50) -> List[ItemPriceHistory]:
        return db.query(ItemPriceHistory).filter(
            ItemPriceHistory.item_id == item_id,
        ).order_by(desc(ItemPriceHistory.recorded_at)).limit(limit).all()
