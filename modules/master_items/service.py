"""
Master Items Service (MD-ITEM-001)
Business logic for managing master items, supplier price catalogs, and landed cost histories.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, List, Optional, Tuple
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from utils.export_import_helper import MasterDataExportImportHelper

from modules.master_items.model import (
    MasterItem,
    ItemSupplierCatalog,
    ItemPriceHistory,
)
from modules.master_items.schemas import (
    MasterItemCreate,
    MasterItemUpdate,
    MasterItemResponse,
    MasterItemListResponse,
    ItemSupplierCatalogCreate,
    ItemSupplierCatalogUpdate,
    ItemSupplierCatalogResponse,
    ItemPriceHistoryCreate,
    ItemPriceHistoryResponse,
    ItemPriceTrendResponse,
)
from modules.master_items.repository import (
    MasterItemRepository,
    ItemSupplierCatalogRepository,
    ItemPriceHistoryRepository,
)
from modules.master_items.validators import MasterItemValidator


class MasterItemService:

    @classmethod
    def create_item(
        cls,
        db: Session,
        payload: MasterItemCreate,
        current_username: Optional[str] = None,
    ) -> MasterItemResponse:
        MasterItemValidator.validate_item_code_unique(db, payload.item_code)
        tariff = MasterItemValidator.validate_tariff_exists(db, payload.tariff_id)

        item = MasterItem(
            item_code=payload.item_code.strip(),
            description_ar=payload.description_ar.strip(),
            description_en=payload.description_en.strip() if payload.description_en else None,
            tariff_id=payload.tariff_id,
            default_uom=payload.default_uom or "PCS",
            default_pkg_type=payload.default_pkg_type or "Carton",
            cbm_per_unit=payload.cbm_per_unit or 0.0,
            gross_weight_kg=payload.gross_weight_kg or 0.0,
            net_weight_kg=payload.net_weight_kg or 0.0,
            product_category=payload.product_category,
            product_subcategory=payload.product_subcategory,
            notes=payload.notes,
            created_by=current_username,
        )

        if tariff:
            item.last_customs_duty_pct = float(tariff.customs_duty_rate or 0.0)
            item.last_vat_pct = float(tariff.vat_rate or 0.0)
            item.last_schedule_tax_pct = float(tariff.schedule_tax_rate or 0.0)

        created = MasterItemRepository.create(db, item)
        db.commit()
        db.refresh(created)
        return cls._to_item_response(created)

    @classmethod
    def get_item(cls, db: Session, item_id: int) -> MasterItemResponse:
        item = MasterItemRepository.get_by_id(db, item_id)
        if not item:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "ITEM_NOT_FOUND", "message": f"الصنف رقم {item_id} غير مسجل أو محذوف."},
            )
        return cls._to_item_response(item)

    @classmethod
    def list_items(
        cls,
        db: Session,
        search: Optional[str] = None,
        category: Optional[str] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> MasterItemListResponse:
        items, total = MasterItemRepository.list_items(
            db, search=search, category=category, skip=skip, limit=limit
        )
        return MasterItemListResponse(
            total=total,
            items=[cls._to_item_response(i) for i in items],
        )

    @classmethod
    def _format_tariff_requirements_summary(cls, tariff: Any, lang: str) -> str:
        """Build a concise regulatory/import-requirement summary for PDF export."""
        if not tariff:
            return "-"
        flags: List[str] = []
        if getattr(tariff, "requires_acid", False):
            flags.append("ACID")
        if getattr(tariff, "requires_coo", False):
            flags.append("شهادة منشأ" if lang == "ar" else "COO")
        if getattr(tariff, "requires_inspection", False):
            flags.append("فحص نوعي" if lang == "ar" else "Inspection")
        if getattr(tariff, "requires_decree_43", False):
            flags.append("قرار 43" if lang == "ar" else "Decree 43")
        if getattr(tariff, "subject_to_goeic_inspection", False):
            flags.append("GOEIC")
        reg_auth = (getattr(tariff, "regulatory_authority", None) or "").strip()
        if reg_auth:
            flags.append(reg_auth)
        return " | ".join(flags) if flags else "-"

    @classmethod
    def build_export_rows(
        cls,
        db: Session,
        lang: str = "ar",
        is_pdf: bool = False,
        search: Optional[str] = None,
        category: Optional[str] = None,
        include_inactive: bool = True,
    ) -> Tuple[str, List[str], List[List[Any]]]:
        """Prepare localized title, headers, and tabular rows for Master Items export."""
        items = MasterItemRepository.list_all_for_export(
            db,
            search=search,
            category=category,
            include_inactive=include_inactive,
        )
        title = MasterDataExportImportHelper.get_localized_title("master_items", lang=lang)
        headers = MasterDataExportImportHelper.get_localized_headers(
            "master_items", lang=lang, is_pdf=is_pdf
        )

        rows: List[List[Any]] = []
        for item in items:
            tariff = item.tariff
            hs_code = tariff.hs_code if tariff else ""
            duty_pct = (
                float(item.last_customs_duty_pct)
                if item.last_customs_duty_pct is not None
                else (float(tariff.customs_duty_rate) if tariff and tariff.customs_duty_rate is not None else "")
            )
            vat_pct = (
                float(item.last_vat_pct)
                if item.last_vat_pct is not None
                else (float(tariff.vat_rate) if tariff and tariff.vat_rate is not None else "")
            )
            sched_pct = (
                float(item.last_schedule_tax_pct)
                if item.last_schedule_tax_pct is not None
                else (float(tariff.schedule_tax_rate) if tariff and tariff.schedule_tax_rate is not None else "")
            )
            status_str = MasterDataExportImportHelper.format_status(bool(item.is_active), lang=lang)

            if is_pdf:
                uom_pkg = f"{item.default_uom or 'PCS'} / {item.default_pkg_type or 'Carton'}"
                rows.append([
                    item.item_code,
                    item.description_ar,
                    item.product_category or "",
                    hs_code or "-",
                    f"{duty_pct}%" if duty_pct != "" else "-",
                    f"{vat_pct}%" if vat_pct != "" else "-",
                    cls._format_tariff_requirements_summary(tariff, lang),
                    uom_pkg,
                    status_str,
                ])
            else:
                req_acid = (
                    MasterDataExportImportHelper.format_bool(bool(tariff.requires_acid), lang=lang)
                    if tariff
                    else "-"
                )
                req_coo = (
                    MasterDataExportImportHelper.format_bool(bool(tariff.requires_coo), lang=lang)
                    if tariff
                    else "-"
                )
                req_insp = (
                    MasterDataExportImportHelper.format_bool(bool(tariff.requires_inspection), lang=lang)
                    if tariff
                    else "-"
                )
                req_decree43 = (
                    MasterDataExportImportHelper.format_bool(bool(tariff.requires_decree_43), lang=lang)
                    if tariff
                    else "-"
                )
                req_goeic = (
                    MasterDataExportImportHelper.format_bool(bool(tariff.subject_to_goeic_inspection), lang=lang)
                    if tariff
                    else "-"
                )
                reg_auth = (tariff.regulatory_authority or "") if tariff else ""

                rows.append([
                    item.item_code,
                    item.description_ar,
                    item.description_en or "",
                    item.product_category or "",
                    item.product_subcategory or "",
                    hs_code,
                    duty_pct,
                    vat_pct,
                    sched_pct,
                    req_acid,
                    req_coo,
                    req_insp,
                    req_decree43,
                    req_goeic,
                    reg_auth,
                    item.default_uom or "PCS",
                    item.default_pkg_type or "Carton",
                    item.cbm_per_unit if item.cbm_per_unit is not None else 0.0,
                    item.gross_weight_kg if item.gross_weight_kg is not None else 0.0,
                    item.net_weight_kg if item.net_weight_kg is not None else 0.0,
                    item.notes or "",
                    status_str,
                ])

        return title, headers, rows

    @classmethod
    def update_item(
        cls,
        db: Session,
        item_id: int,
        payload: MasterItemUpdate,
        current_username: Optional[str] = None,
    ) -> MasterItemResponse:
        item = MasterItemRepository.get_by_id(db, item_id)
        if not item:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "ITEM_NOT_FOUND", "message": f"الصنف رقم {item_id} غير موجود."},
            )

        from modules.common.record_version import check_version_conflict, verify_and_bump_version_or_409
        check_version_conflict(item, expected_version=payload.version, table_name="master_items")

        tariff = None
        if payload.tariff_id is not None:
            tariff = MasterItemValidator.validate_tariff_exists(db, payload.tariff_id)

        if payload.item_code and payload.item_code != item.item_code:
            MasterItemValidator.validate_item_code_unique(db, payload.item_code, exclude_item_id=item_id)

        verify_and_bump_version_or_409(
            item, expected_version=payload.version, table_name="master_items", db=db
        )

        if payload.item_code and payload.item_code != item.item_code:
            item.item_code = payload.item_code.strip()

        if payload.tariff_id is not None:
            item.tariff_id = payload.tariff_id
            if tariff:
                item.last_customs_duty_pct = float(tariff.customs_duty_rate or 0.0)
                item.last_vat_pct = float(tariff.vat_rate or 0.0)
                item.last_schedule_tax_pct = float(tariff.schedule_tax_rate or 0.0)

        for field in [
            "description_ar",
            "description_en",
            "default_uom",
            "default_pkg_type",
            "cbm_per_unit",
            "gross_weight_kg",
            "net_weight_kg",
            "product_category",
            "product_subcategory",
            "notes",
            "is_active",
        ]:
            val = getattr(payload, field)
            if val is not None:
                setattr(item, field, val)

        item.updated_at = datetime.now(timezone.utc)
        item.updated_by = current_username

        updated = MasterItemRepository.update(db, item)
        db.commit()
        db.refresh(updated)
        return cls._to_item_response(updated)

    @classmethod
    def delete_item(
        cls,
        db: Session,
        item_id: int,
        expected_version: Optional[int] = None,
        current_username: Optional[str] = None,
    ) -> dict:
        item = MasterItemRepository.get_by_id(db, item_id)
        if not item:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "ITEM_NOT_FOUND", "message": f"الصنف رقم {item_id} غير موجود."},
            )
        from modules.common.record_version import verify_and_bump_version_or_409
        verify_and_bump_version_or_409(
            item, expected_version=expected_version, table_name="master_items", db=db
        )
        MasterItemRepository.soft_delete(db, item, deleted_by=current_username)
        db.commit()
        return {"success": True, "message": f"تم تعطيل الصنف '{item.item_code}' بنجاح."}

    # ==================================================
    # Supplier Catalog Operations
    # ==================================================

    @classmethod
    def link_supplier(
        cls,
        db: Session,
        payload: ItemSupplierCatalogCreate,
    ) -> ItemSupplierCatalogResponse:
        item = MasterItemRepository.get_by_id(db, payload.item_id)
        if not item:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "ITEM_NOT_FOUND", "message": f"الصنف رقم {payload.item_id} غير موجود."},
            )

        MasterItemValidator.validate_supplier_exists(db, payload.supplier_id)
        MasterItemValidator.validate_supplier_link_unique(db, payload.item_id, payload.supplier_id)

        catalog = ItemSupplierCatalog(
            item_id=payload.item_id,
            supplier_id=payload.supplier_id,
            supplier_item_code=payload.supplier_item_code,
            supplier_description=payload.supplier_description,
            last_confirmed_price=payload.last_confirmed_price,
            last_confirmed_currency=payload.last_confirmed_currency or "USD",
            last_confirmed_date=payload.last_confirmed_date,
            last_po_id=payload.last_po_id,
            min_order_qty=payload.min_order_qty,
            lead_time_days=payload.lead_time_days,
            preferred_incoterm=payload.preferred_incoterm,
            is_preferred_supplier=payload.is_preferred_supplier,
            notes=payload.notes,
        )

        created = ItemSupplierCatalogRepository.create(db, catalog)
        db.commit()
        db.refresh(created)
        return cls._to_catalog_response(created)

    @classmethod
    def list_suppliers_for_item(
        cls,
        db: Session,
        item_id: int,
    ) -> List[ItemSupplierCatalogResponse]:
        item = MasterItemRepository.get_by_id(db, item_id)
        if not item:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "ITEM_NOT_FOUND", "message": f"الصنف رقم {item_id} غير موجود."},
            )
        catalogs = ItemSupplierCatalogRepository.list_by_item(db, item_id)
        return [cls._to_catalog_response(c) for c in catalogs]

    # ==================================================
    # Price History & Analysis
    # ==================================================

    @classmethod
    def record_price_history(
        cls,
        db: Session,
        payload: ItemPriceHistoryCreate,
    ) -> ItemPriceHistoryResponse:
        rate = payload.exchange_rate or 1.0
        unit_egp = payload.unit_price_egp
        if unit_egp is None:
            unit_egp = payload.unit_price_fx * rate

        record = ItemPriceHistory(
            item_id=payload.item_id,
            supplier_id=payload.supplier_id,
            po_id=payload.po_id,
            import_file_id=payload.import_file_id,
            unit_price_fx=payload.unit_price_fx,
            currency=payload.currency,
            exchange_rate=rate,
            unit_price_egp=unit_egp,
            landed_cost_egp=payload.landed_cost_egp,
            landed_cost_markup=payload.landed_cost_markup,
            quantity=payload.quantity,
            po_date=payload.po_date,
        )
        saved = ItemPriceHistoryRepository.record(db, record)
        db.commit()
        db.refresh(saved)
        return cls._to_history_response(saved)

    @classmethod
    def get_price_trends(
        cls,
        db: Session,
        item_id: int,
    ) -> ItemPriceTrendResponse:
        item = MasterItemRepository.get_by_id(db, item_id)
        if not item:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "ITEM_NOT_FOUND", "message": f"الصنف رقم {item_id} غير موجود."},
            )

        history = ItemPriceHistoryRepository.list_by_item(db, item_id, limit=50)
        history_responses = [cls._to_history_response(h) for h in history]

        prices = [float(h.unit_price_fx) for h in history if h.unit_price_fx is not None]
        landed_costs = [float(h.landed_cost_egp) for h in history if h.landed_cost_egp is not None]
        markups = [float(h.landed_cost_markup) for h in history if h.landed_cost_markup is not None]

        count = len(prices)
        avg_price = sum(prices) / count if count > 0 else 0.0
        min_price = min(prices) if count > 0 else 0.0
        max_price = max(prices) if count > 0 else 0.0

        avg_landed = sum(landed_costs) / len(landed_costs) if landed_costs else None
        avg_markup = sum(markups) / len(markups) if markups else None

        return ItemPriceTrendResponse(
            item_id=item.item_id,
            item_code=item.item_code,
            description_ar=item.description_ar,
            total_purchases_count=count,
            average_unit_price_fx=round(avg_price, 4),
            min_unit_price_fx=round(min_price, 4),
            max_unit_price_fx=round(max_price, 4),
            average_landed_cost_egp=round(avg_landed, 2) if avg_landed else None,
            average_markup_percent=round(avg_markup, 2) if avg_markup else None,
            history=history_responses,
        )

    # ==================================================
    # Automated Hooks (PO & Landed Cost Settlement)
    # ==================================================

    @classmethod
    def sync_po_items(cls, db: Session, po: Any) -> None:
        """
        Hook called on PO creation/update to auto-link items, update supplier quotes,
        and record historical purchase price.
        """
        import logging
        logger = logging.getLogger(__name__)

        try:
            curr = "USD"
            if hasattr(po, "currency") and po.currency:
                curr = getattr(po.currency, "currency_code", "USD") or "USD"
            elif getattr(po, "currency_id", None):
                from modules.currencies.model import Currency
                c_row = db.query(Currency).filter(Currency.currency_id == po.currency_id).first()
                if c_row:
                    curr = c_row.currency_code or "USD"

            rate = float(getattr(po, "exchange_rate", 1.0) or 1.0)
            po_date_str = str(po.order_date.date()) if getattr(po, "order_date", None) else None

            supplier_id = getattr(po, "supplier_id", None)
            line_items = list(getattr(po, "line_items", []) or [])
            code_counts: dict[str, int] = {}
            for ln in line_items:
                nc = ItemSupplierCatalogRepository._normalize_code(getattr(ln, "item_code", ""))
                if nc:
                    code_counts[nc] = code_counts.get(nc, 0) + 1

            for line in line_items:
                raw_code = (getattr(line, "item_code", "") or "").strip()
                norm_code = ItemSupplierCatalogRepository._normalize_code(raw_code)
                item = None
                if getattr(line, "master_item_id", None):
                    item = MasterItemRepository.get_by_id(db, line.master_item_id)
                elif supplier_id and raw_code:
                    # 1B-08: Scope lookup to (supplier_id, normalized_code) first.
                    matches = ItemSupplierCatalogRepository.find_by_supplier_and_code(db, supplier_id, raw_code)
                    if len(matches) == 1:
                        item = MasterItemRepository.get_by_id(db, matches[0].item_id)
                        if item:
                            line.master_item_id = item.item_id
                    elif len(matches) > 1:
                        logger.warning(
                            "[master_items] Ambiguous supplier catalog match (%d variants) for supplier=%s code=%s; skipping merge/price overwrite.",
                            len(matches), supplier_id, raw_code,
                        )
                        continue
                    else:
                        candidate = MasterItemRepository.get_by_code(db, raw_code)
                        if candidate:
                            if ItemSupplierCatalogRepository.has_other_supplier_link(db, candidate.item_id, supplier_id):
                                logger.warning(
                                    "[master_items] Skipping cross-supplier merge for code=%s (owned by another supplier, po supplier=%s).",
                                    raw_code, supplier_id,
                                )
                                continue
                            item = candidate
                            line.master_item_id = item.item_id
                elif raw_code:
                    item = MasterItemRepository.get_by_code(db, raw_code)
                    if item:
                        line.master_item_id = item.item_id

                if not item:
                    continue

                # Avoid overwriting catalog/history price when multiple PO lines share the same normalized code (variants).
                is_ambiguous_in_po = bool(norm_code and code_counts.get(norm_code, 0) > 1)
                if is_ambiguous_in_po:
                    logger.warning(
                        "[master_items] Multiple lines share code=%s in po=%s; skipping price overwrite.",
                        raw_code, getattr(po, "po_id", None),
                    )
                    continue

                price_fx = float(getattr(line, "unit_price", 0.0) or 0.0)
                qty = float(getattr(line, "quantity", 0.0) or 0.0)

                # 1. Update or create ItemSupplierCatalog link
                if supplier_id:
                    cat_links = db.query(ItemSupplierCatalog).filter(
                        ItemSupplierCatalog.item_id == item.item_id,
                        ItemSupplierCatalog.supplier_id == supplier_id,
                        ItemSupplierCatalog.is_active == True,
                    ).all()

                    if not cat_links:
                        cat_link = ItemSupplierCatalog(
                            item_id=item.item_id,
                            supplier_id=supplier_id,
                            supplier_item_code=raw_code,
                            supplier_description=getattr(line, "description_en", None) or item.description_en,
                            last_confirmed_price=price_fx,
                            last_confirmed_currency=curr,
                            last_confirmed_date=po_date_str,
                            last_po_id=po.po_id,
                            is_preferred_supplier=True,
                        )
                        db.add(cat_link)
                    elif len(cat_links) == 1:
                        from modules.common.record_version import bump_version_only
                        cat_link = cat_links[0]
                        bump_version_only(cat_link, table_name="item_supplier_catalog", db=db)
                        cat_link.last_confirmed_price = price_fx
                        cat_link.last_confirmed_currency = curr
                        cat_link.last_confirmed_date = po_date_str
                        cat_link.last_po_id = po.po_id
                    else:
                        logger.warning(
                            "[master_items] Multiple catalog entries for item=%s supplier=%s; skipping price overwrite.",
                            item.item_id, supplier_id,
                        )

                # 2. Record or update ItemPriceHistory
                hist = db.query(ItemPriceHistory).filter(
                    ItemPriceHistory.item_id == item.item_id,
                    ItemPriceHistory.po_id == po.po_id,
                    ItemPriceHistory.supplier_id == supplier_id,
                ).first()

                if not hist:
                    hist = ItemPriceHistory(
                        item_id=item.item_id,
                        supplier_id=getattr(po, "supplier_id", None),
                        po_id=po.po_id,
                        import_file_id=getattr(po, "import_file_id", None),
                        unit_price_fx=price_fx,
                        currency=curr,
                        exchange_rate=rate,
                        unit_price_egp=round(price_fx * rate, 4),
                        quantity=qty,
                        po_date=po_date_str,
                    )
                    db.add(hist)
                else:
                    hist.unit_price_fx = price_fx
                    hist.currency = curr
                    hist.exchange_rate = rate
                    hist.unit_price_egp = round(price_fx * rate, 4)
                    hist.quantity = qty
                    hist.po_date = po_date_str

            db.flush()
        except Exception as e:
            logger.warning("[master_items] sync_po_items best-effort failed: %s", e)

    @classmethod
    def update_landed_costs_from_settlement(
        cls,
        db: Session,
        import_file_id: int,
        item_landed_costs: List[dict],
    ) -> None:
        """
        Hook called upon Actual Landed Cost approval to update item_price_history
        with real clearance/landed cost unit prices and markups.
        """
        import logging
        logger = logging.getLogger(__name__)

        try:
            for itm in item_landed_costs or []:
                raw_code = (itm.get("item_code") or "").strip()
                if not raw_code:
                    continue

                item = MasterItemRepository.get_by_code(db, raw_code)
                if not item:
                    continue

                unit_landed = float(itm.get("unit_landed_cost_egp") or itm.get("actual_unit_landed_cost_egp") or 0.0)
                markup_factor = float(itm.get("markup_factor") or itm.get("actual_markup_factor") or 1.0)
                markup_pct = round((markup_factor - 1.0) * 100.0, 2) if markup_factor >= 1.0 else 0.0

                # Find price history record for this file and item
                hist_records = db.query(ItemPriceHistory).filter(
                    ItemPriceHistory.item_id == item.item_id,
                    ItemPriceHistory.import_file_id == import_file_id,
                ).all()

                if hist_records:
                    for h in hist_records:
                        h.landed_cost_egp = round(unit_landed, 2)
                        h.landed_cost_markup = markup_pct
                else:
                    # If not created via PO yet, create a new history record
                    fob_egp = float(itm.get("fob_unit_egp") or 0.0)
                    hist = ItemPriceHistory(
                        item_id=item.item_id,
                        import_file_id=import_file_id,
                        unit_price_fx=fob_egp,
                        currency="EGP",
                        exchange_rate=1.0,
                        unit_price_egp=fob_egp,
                        landed_cost_egp=round(unit_landed, 2),
                        landed_cost_markup=markup_pct,
                        quantity=float(itm.get("qty") or 0.0),
                    )
                    db.add(hist)

            db.flush()
        except Exception as e:
            logger.warning("[master_items] update_landed_costs_from_settlement best-effort failed: %s", e)

    # ==================================================
    # Private Helpers
    # ==================================================

    @staticmethod
    def _to_item_response(item: MasterItem) -> MasterItemResponse:
        resp = MasterItemResponse.model_validate(item)
        if item.tariff:
            resp.hs_code = item.tariff.hs_code
        return resp

    @staticmethod
    def _to_catalog_response(c: ItemSupplierCatalog) -> ItemSupplierCatalogResponse:
        resp = ItemSupplierCatalogResponse.model_validate(c)
        if c.supplier:
            resp.supplier_name = c.supplier.company_name
        if c.item:
            resp.item_code = c.item.item_code
        return resp

    @staticmethod
    def _to_history_response(h: ItemPriceHistory) -> ItemPriceHistoryResponse:
        resp = ItemPriceHistoryResponse.model_validate(h)
        if h.supplier:
            resp.supplier_name = h.supplier.company_name
        if h.purchase_order:
            resp.po_number = h.purchase_order.po_number
        if h.import_file:
            resp.import_file_code = h.import_file.import_file_code
        return resp
