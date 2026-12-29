"""
Route & Supplier Intelligence Repository (AI-ROUTE-006)
"""

from typing import List, Optional, Dict, Any
import re
from sqlalchemy.orm import Session
from sqlalchemy import desc, func

from .model import RouteOperationalNote
from modules.suppliers.model import Supplier
from modules.purchase_orders.model import PurchaseOrder, PackingListItem
from modules.import_files.model import ImportFile
from modules.cargo_shipping.model import CargoShippingRecord
from modules.customs_clearance.model import CustomsClearanceRecord
from modules.freight_booking.model import ShipmentBooking
from modules.financial_settlement.model import LandedCostSettlementRecord


_EXCLUDED_FILE_STATUSES = ("cancelled", "canceled", "deleted", "void")


def _normalize_hs4(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    digits = re.sub(r"\D+", "", str(value))
    if not digits:
        return None
    return digits[:4]


def _normalize_mode_token(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    token = re.sub(r"[^a-z0-9]+", "_", str(value).strip().lower()).strip("_")
    aliases = {
        "ocean_fcl": "sea_fcl",
        "fcl": "sea_fcl",
        "sea_fcl": "sea_fcl",
        "ocean_lcl": "sea_lcl",
        "lcl": "sea_lcl",
        "sea_lcl": "sea_lcl",
        "air": "air_freight",
        "air_freight": "air_freight",
    }
    return aliases.get(token, token)


def get_supplier_route_history_records(
    db: Session,
    supplier_id: int,
    *,
    product_category: Optional[str] = None,
    hs_code: Optional[str] = None,
    shipment_type: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Aggregate active, non-cancelled historical shipment records for a supplier,
    optionally filtered by product_category, hs_code (4-digit prefix), or shipment_type.
    Never fabricates missing metrics (returns None when absent).
    """
    if hs_code is not None and str(hs_code).strip() and _normalize_hs4(hs_code) is None:
        # Non-blank invalid HS filter must match nothing rather than silently broadening results.
        return []

    query = (
        db.query(ImportFile)
        .filter(
            ImportFile.supplier_id == supplier_id,
            ImportFile.is_active == True,
            ~func.lower(func.coalesce(ImportFile.status, "")).in_(_EXCLUDED_FILE_STATUSES),
        )
        .order_by(desc(ImportFile.created_at))
    )
    if product_category and product_category.strip():
        escaped = (
            product_category.strip()
            .replace("\\", "\\\\")
            .replace("%", "\\%")
            .replace("_", "\\_")
        )
        query = query.filter(ImportFile.product_category.ilike(f"%{escaped}%", escape="\\"))

    files = query.all()
    if not files:
        return []

    hs4_filter = _normalize_hs4(hs_code)
    mode_filter = _normalize_mode_token(shipment_type)
    file_ids = [f.import_file_id for f in files]

    # Preload PO packing-list HS codes per import_file_id (when filtering by hs_code)
    po_hs4_by_file: Dict[int, set[str]] = {}
    if hs4_filter:
        po_rows = (
            db.query(PurchaseOrder.import_file_id, PackingListItem.hs_code)
            .join(PackingListItem, PackingListItem.po_id == PurchaseOrder.po_id)
            .filter(
                PurchaseOrder.import_file_id.in_(file_ids),
                PurchaseOrder.is_active == True,
            )
            .all()
        )
        for fid, code in po_rows:
            norm = _normalize_hs4(code)
            if fid is not None and norm:
                po_hs4_by_file.setdefault(fid, set()).add(norm)

    # Preload latest active booking, customs, and settlement per file
    bookings_by_file: Dict[int, ShipmentBooking] = {}
    for b in (
        db.query(ShipmentBooking)
        .filter(ShipmentBooking.import_file_id.in_(file_ids), ShipmentBooking.is_active == True)
        .order_by(desc(ShipmentBooking.created_at), desc(ShipmentBooking.booking_id))
        .all()
    ):
        if b.import_file_id is not None and b.import_file_id not in bookings_by_file:
            bookings_by_file[b.import_file_id] = b

    customs_by_file: Dict[int, CustomsClearanceRecord] = {}
    for c in (
        db.query(CustomsClearanceRecord)
        .filter(CustomsClearanceRecord.import_file_id.in_(file_ids), CustomsClearanceRecord.is_active == True)
        .order_by(desc(CustomsClearanceRecord.created_at), desc(CustomsClearanceRecord.customs_clearance_id))
        .all()
    ):
        if c.import_file_id not in customs_by_file:
            customs_by_file[c.import_file_id] = c

    settlement_by_file: Dict[int, LandedCostSettlementRecord] = {}
    for st in (
        db.query(LandedCostSettlementRecord)
        .filter(
            LandedCostSettlementRecord.import_file_id.in_(file_ids),
            LandedCostSettlementRecord.is_active == True,
        )
        .order_by(desc(LandedCostSettlementRecord.created_at), desc(LandedCostSettlementRecord.settlement_id))
        .all()
    ):
        if st.import_file_id not in settlement_by_file:
            settlement_by_file[st.import_file_id] = st

    records: List[Dict[str, Any]] = []
    for imp_file in files:
        booking = bookings_by_file.get(imp_file.import_file_id)
        clr = customs_by_file.get(imp_file.import_file_id)
        settlement = settlement_by_file.get(imp_file.import_file_id)

        if hs4_filter:
            file_hs4 = _normalize_hs4(imp_file.hs_code)
            po_codes = po_hs4_by_file.get(imp_file.import_file_id, set())
            if file_hs4 != hs4_filter and hs4_filter not in po_codes:
                continue

        if mode_filter:
            file_mode = _normalize_mode_token(imp_file.shipment_mode)
            booking_mode = _normalize_mode_token(booking.shipment_type if booking else None)
            booking_tmode = _normalize_mode_token(booking.transport_mode if booking else None)
            if mode_filter not in (file_mode, booking_mode, booking_tmode):
                continue

        pol = ((booking.pol_name if booking else None) or imp_file.port_of_loading or "").strip()
        pod = ((booking.pod_name if booking else None) or imp_file.port_of_discharge or "").strip()
        shipping_line = ((booking.shipping_line_name if booking else None) or "").strip()
        is_direct = booking.is_direct_route if booking is not None else None

        # Require at least POL & POD or shipping line to form a meaningful historical route observation
        if not pol and not pod and not shipping_line:
            continue

        transit_days: Optional[float] = None
        if booking is not None:
            if booking.atd and booking.ata:
                d_atd = booking.atd.date() if hasattr(booking.atd, "date") else booking.atd
                d_ata = booking.ata.date() if hasattr(booking.ata, "date") else booking.ata
                if d_ata >= d_atd:
                    transit_days = float((d_ata - d_atd).days)
            elif booking.etd and booking.eta:
                d_etd = booking.etd.date() if hasattr(booking.etd, "date") else booking.etd
                d_eta = booking.eta.date() if hasattr(booking.eta, "date") else booking.eta
                if d_eta >= d_etd:
                    transit_days = float((d_eta - d_etd).days)
            elif booking.transit_time_days and booking.transit_time_days > 0:
                transit_days = float(booking.transit_time_days)
            elif booking.total_transit_days and booking.total_transit_days > 0:
                transit_days = float(booking.total_transit_days)

        freight_usd: Optional[float] = None
        if settlement is not None and settlement.freight_cost and float(settlement.freight_cost) > 0:
            freight_usd = float(settlement.freight_cost)
        elif booking is not None and booking.total_freight_cost_usd and float(booking.total_freight_cost_usd) > 0:
            freight_usd = float(booking.total_freight_cost_usd)

        clearance_days: Optional[float] = None
        if clr is not None and clr.inspection_date and clr.release_date:
            d1 = clr.inspection_date.date() if hasattr(clr.inspection_date, "date") else clr.inspection_date
            d2 = clr.release_date.date() if hasattr(clr.release_date, "date") else clr.release_date
            if d2 >= d1:
                clearance_days = float((d2 - d1).days)

        free_days: Optional[float] = None
        if booking is not None and booking.free_demurrage_days is not None:
            free_days = float(booking.free_demurrage_days)

        records.append(
            {
                "import_file_id": imp_file.import_file_id,
                "pol": pol or "UNKNOWN",
                "pod": pod or "UNKNOWN",
                "shipping_line": shipping_line or "UNKNOWN",
                "is_direct_route": is_direct,
                "transit_days": transit_days,
                "freight_usd": freight_usd,
                "clearance_days": clearance_days,
                "free_days": free_days,
            }
        )

    return records


def get_supplier_by_id(db: Session, supplier_id: int) -> Optional[Supplier]:
    return db.query(Supplier).filter(Supplier.supplier_id == supplier_id).first()


def get_supplier_by_name(db: Session, name: str) -> Optional[Supplier]:
    return db.query(Supplier).filter(Supplier.company_name.ilike(f"%{name}%")).first()


def get_notes_by_supplier(db: Session, supplier_id: int) -> List[RouteOperationalNote]:
    return (
        db.query(RouteOperationalNote)
        .filter(RouteOperationalNote.supplier_id == supplier_id, RouteOperationalNote.is_active == True)
        .order_by(desc(RouteOperationalNote.created_at))
        .all()
    )


def create_operational_note(db: Session, data: dict, user: str = "System") -> RouteOperationalNote:
    note = RouteOperationalNote(
        supplier_id=data["supplier_id"],
        route_name=data.get("route_name"),
        note_category=data.get("note_category", "General"),
        note_text=data["note_text"],
        created_by=user,
    )
    db.add(note)
    db.commit()
    db.refresh(note)
    return note


def get_supplier_purchase_orders(db: Session, supplier_id: int) -> List[PurchaseOrder]:
    return (
        db.query(PurchaseOrder)
        .filter(PurchaseOrder.supplier_id == supplier_id, PurchaseOrder.is_active == True)
        .order_by(desc(PurchaseOrder.order_date))
        .all()
    )


def get_supplier_import_files(db: Session, supplier_id: int) -> List[ImportFile]:
    return (
        db.query(ImportFile)
        .filter(ImportFile.supplier_id == supplier_id, ImportFile.is_active == True)
        .order_by(desc(ImportFile.created_at))
        .all()
    )


def get_latest_shipping_record_for_files(db: Session, file_ids: List[int]) -> Optional[CargoShippingRecord]:
    if not file_ids:
        return None
    return (
        db.query(CargoShippingRecord)
        .filter(CargoShippingRecord.import_file_id.in_(file_ids), CargoShippingRecord.is_active == True)
        .order_by(desc(CargoShippingRecord.created_at))
        .first()
    )


def get_latest_booking_for_files(db: Session, file_ids: List[int]) -> Optional[ShipmentBooking]:
    if not file_ids:
        return None
    return (
        db.query(ShipmentBooking)
        .filter(ShipmentBooking.import_file_id.in_(file_ids), ShipmentBooking.is_active == True)
        .order_by(desc(ShipmentBooking.created_at))
        .first()
    )


def get_latest_customs_record_for_files(db: Session, file_ids: List[int]) -> Optional[CustomsClearanceRecord]:
    if not file_ids:
        return None
    return (
        db.query(CustomsClearanceRecord)
        .filter(CustomsClearanceRecord.import_file_id.in_(file_ids), CustomsClearanceRecord.is_active == True)
        .order_by(desc(CustomsClearanceRecord.created_at))
        .first()
    )


def get_latest_settlement_for_files(db: Session, file_ids: List[int]) -> Optional[LandedCostSettlementRecord]:
    if not file_ids:
        return None
    return (
        db.query(LandedCostSettlementRecord)
        .filter(LandedCostSettlementRecord.import_file_id.in_(file_ids), LandedCostSettlementRecord.is_active == True)
        .order_by(desc(LandedCostSettlementRecord.created_at))
        .first()
    )
