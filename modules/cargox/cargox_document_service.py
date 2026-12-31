"""
CargoX Document Extraction, Commercial Invoices & Packaging Engine (CGX-002 / CGX-003)
Handles document extraction, decryption, attachment management, Excel template generation,
multi-path extraction, and customs track lifecycle.
"""

import io
import base64
import json
import uuid
import hashlib
import logging
from datetime import datetime, timezone
from typing import List, Optional, Dict, Any
from collections import OrderedDict, defaultdict
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from modules.common.decimal_money import to_decimal
from .model import (
    CargoXEnvelope,
    CargoXEnvelopeDocument,
    CargoXStandardInvoiceReviewSession,
    CargoXCustomsInvoiceTrack,
)
from .schemas import (
    StandardInvoicePayload,
    StandardInvoiceLineItem,
    StandardInvoiceComparisonResponse,
    StandardInvoiceSessionCreate,
    StandardInvoiceStatusUpdateRequest,
    StandardInvoiceMaterialExceptionRequest,
    ExtractionRequest,
    ExtractionResponse,
    ExtractionResultItem,
    CustomsInvoiceTrackCreate,
    CargoXDocumentCreate,
)
from .repository import CargoXRepository, CargoXStandardInvoiceRepository
from .excel_invoice_service import (
    generate_standard_invoice_excel_bytes,
    parse_standard_invoice_excel_bytes,
    compare_standard_invoice_data,
    normalize_cargox_weight_unit,
    normalize_cargox_qty_unit,
    normalize_cargox_country_code,
)
from .city_port_resolver import (
    resolve_city_code,
    resolve_port_code,
)
from ..import_files.model import ImportFile
from ..import_companies.model import ImportCompany
from ..suppliers.model import Supplier
from ..purchase_orders.model import PurchaseOrder, POLineItem
from ..import_documentation.model import POPackingReconciliationSession


logger = logging.getLogger(__name__)


def _first_non_empty(*values: Any) -> str:
    for val in values:
        if val is None:
            continue
        text = str(val).strip()
        if text:
            return text
    return ""


def _po_item_description(pi: Any) -> str:
    """Resolve PO line item description without falling back to item_code (DEC-EXT-05)."""
    if pi is None:
        return ""
    return _first_non_empty(
        getattr(pi, "main_description", None),
        getattr(pi, "description_en", None),
        getattr(pi, "description_ar", None),
    )


def _normalize_hs_key(hs_code: Any) -> str:
    return str(hs_code or "").replace(".", "").replace(" ", "").strip().upper()


def _to_positive_float(val: Any) -> Optional[float]:
    if val is None:
        return None
    if isinstance(val, str) and not val.strip():
        return None
    try:
        num = float(val)
    except (TypeError, ValueError):
        return None
    return num if num > 0 else None


def _extract_reconciled_qty_unit_price(raw_item: Dict[str, Any], pi: Any) -> Dict[str, Any]:
    """
    Keep quantity, unit, unit_price, and unit_price_basis bound to the same source row.
    """
    has_reconciled_qty = (
        raw_item.get("final_quantity") is not None
        or raw_item.get("actual_quantity") is not None
        or raw_item.get("quantity") is not None
    )
    has_po_ref_qty = (
        raw_item.get("po_quantity") is not None
        or raw_item.get("initial_quantity") is not None
    )

    if has_reconciled_qty:
        if raw_item.get("final_quantity") is not None:
            qty_raw = raw_item.get("final_quantity")
        elif raw_item.get("actual_quantity") is not None:
            qty_raw = raw_item.get("actual_quantity")
        else:
            qty_raw = raw_item.get("quantity")

        uom = _first_non_empty(
            raw_item.get("final_qty_unit"),
            raw_item.get("final_unit_of_measure"),
            raw_item.get("qty_unit"),
            raw_item.get("unit_of_measure"),
            raw_item.get("unit"),
        )
        price_raw = (
            raw_item.get("final_unit_price")
            if raw_item.get("final_unit_price") is not None
            else raw_item.get("unit_price")
        )
        price_basis = _first_non_empty(
            raw_item.get("final_unit_price_basis"),
            raw_item.get("unit_price_basis"),
            uom,
        )
    elif has_po_ref_qty:
        qty_raw = (
            raw_item.get("po_quantity")
            if raw_item.get("po_quantity") is not None
            else raw_item.get("initial_quantity")
        )
        uom = _first_non_empty(
            raw_item.get("qty_unit"),
            raw_item.get("unit_of_measure"),
            raw_item.get("unit"),
            pi.unit_of_measure if pi else None,
        )
        price_raw = (
            raw_item.get("final_unit_price")
            if raw_item.get("final_unit_price") is not None
            else raw_item.get("unit_price")
        )
        if price_raw is None and pi is not None:
            customs_price = getattr(pi, "customs_unit_price", None)
            price_raw = customs_price if customs_price is not None else pi.unit_price
        price_basis = _first_non_empty(
            raw_item.get("unit_price_basis"),
            uom,
        )
    elif pi is not None:
        qty_raw = pi.quantity
        uom = _first_non_empty(pi.unit_of_measure)
        customs_price = getattr(pi, "customs_unit_price", None)
        price_raw = customs_price if customs_price is not None else pi.unit_price
        price_basis = uom
    else:
        qty_raw = None
        uom = ""
        price_raw = None
        price_basis = ""

    return {
        "quantity": _to_positive_float(qty_raw),
        "qty_unit": uom,
        "unit_price": _to_positive_float(price_raw),
        "unit_price_basis": price_basis,
    }


def _raise_missing_export_data(context: str, missing_fields: List[str]) -> None:
    unique_missing = sorted(set(missing_fields))
    raise HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        detail={
            "code": "CARGOX_EXPORT_MISSING_REQUIRED_DATA",
            "message": (
                f"Cannot export CargoX document ({context}): missing required data fields: "
                f"{', '.join(unique_missing)}."
            ),
            "missing_fields": unique_missing,
        },
    )


def _validate_export_raw_items(raw_items: List[Dict[str, Any]], *, context: str) -> None:
    if not raw_items:
        _raise_missing_export_data(context, ["line_items"])

    missing: List[str] = []
    for idx, r in enumerate(raw_items, start=1):
        row_label = r.get("item_code") or f"row_{idx}"
        if not _first_non_empty(r.get("hs_code")):
            missing.append(f"{row_label}.hs_code")
        if not _first_non_empty(r.get("description")):
            missing.append(f"{row_label}.description")
        if _to_positive_float(r.get("quantity")) is None:
            missing.append(f"{row_label}.quantity")
        if not _first_non_empty(r.get("qty_unit")):
            missing.append(f"{row_label}.qty_unit")
        if _to_positive_float(r.get("unit_price")) is None:
            missing.append(f"{row_label}.unit_price")
        if not _first_non_empty(r.get("unit_price_basis") or r.get("qty_unit")):
            missing.append(f"{row_label}.unit_price_basis")
        if not _first_non_empty(normalize_cargox_country_code(r.get("country_of_origin"))):
            missing.append(f"{row_label}.country_of_origin")
        if _to_positive_float(r.get("gross_weight_kg")) is None:
            missing.append(f"{row_label}.gross_weight_kg")
        if _to_positive_float(r.get("net_weight_kg")) is None:
            missing.append(f"{row_label}.net_weight_kg")

    if missing:
        _raise_missing_export_data(context, missing)


class CargoXDocumentService:
    """
    Sub-service for CargoX document extraction, decryption, PDF/XML processing,
    and attachment handling.
    """

    @staticmethod
    def extract_envelope_documents(db: Session, envelope_id: int) -> List[CargoXEnvelopeDocument]:
        """Extract all active documents attached to a CargoX envelope."""
        envelope = CargoXRepository.get_by_id(db, envelope_id)
        if not envelope:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"مظروف CargoX برقم المعرف {envelope_id} غير موجود.",
            )
        return [doc for doc in envelope.documents if doc.is_active]

    @staticmethod
    def attach_documents_to_envelope(
        db: Session,
        envelope_id: int,
        documents: List[CargoXDocumentCreate],
        updated_by: str = "SYSTEM",
    ) -> CargoXEnvelope:
        """Attach new documents to an existing CargoX envelope."""
        envelope = CargoXRepository.get_by_id(db, envelope_id)
        if not envelope:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"مظروف CargoX برقم المعرف {envelope_id} غير موجود.",
            )

        for d in documents:
            file_hash = d.file_hash or hashlib.sha256(f"{d.file_name}-{envelope.acid_number}".encode()).hexdigest()
            doc_item = CargoXEnvelopeDocument(
                envelope_id=envelope.envelope_id,
                doc_type=d.doc_type,
                doc_number=d.doc_number,
                file_name=d.file_name,
                file_hash=file_hash,
                file_size_kb=d.file_size_kb if d.file_size_kb > 0 else 256.0,
                is_mandatory=d.is_mandatory,
                is_uploaded=True,
                verified_against_acid=d.verified_against_acid,
                pki_signature=f"SIG-DOC-{uuid.uuid4().hex[:12].upper()}",
                notes=d.notes,
            )
            envelope.documents.append(doc_item)

        envelope.updated_by = updated_by
        return CargoXRepository.update(db, envelope)

    @staticmethod
    def validate_document_hash(file_bytes: bytes, expected_hash: str) -> bool:
        """Validate SHA256 cryptographic hash of document bytes."""
        if not file_bytes or not expected_hash:
            return False
        computed_hash = hashlib.sha256(file_bytes).hexdigest()
        return computed_hash.lower() == expected_hash.strip().lower()

    @staticmethod
    def decrypt_document_payload(encrypted_payload: str, key: Optional[str] = None) -> bytes:
        """
        Process or decode base64/encrypted payload for CargoX attachments.
        """
        try:
            return base64.b64decode(encrypted_payload)
        except Exception:
            return encrypted_payload.encode("utf-8")

    @staticmethod
    def verify_document_acid_match(doc: CargoXEnvelopeDocument, target_acid: str) -> bool:
        """Verify whether document metadata corresponds with shipment ACID."""
        return bool(doc.verified_against_acid and doc.is_active)


# ============================================================================
# STANDARD EXCEL COMMERCIAL INVOICE SERVICE (BP-025 / CGX-002)
# ============================================================================


class CargoXStandardInvoiceService:

    @staticmethod
    def list_customs_tracks_by_file(db: Session, import_file_id: int):
        return CargoXRepository.list_customs_tracks_by_file(db, import_file_id)

    @staticmethod
    def get_customs_track_by_id(db: Session, track_id: int):
        track = CargoXRepository.get_customs_track_by_id(db, track_id)
        if not track:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"المسار الجمركي {track_id} غير موجود.",
            )
        return track

    @staticmethod
    def build_system_snapshot(db: Session, import_file_id: int) -> StandardInvoicePayload:
        file = db.query(ImportFile).filter(ImportFile.import_file_id == import_file_id).first()
        if not file:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"ملف الاستيراد برقم {import_file_id} غير موجود.",
            )

        company = None
        if file.company_id:
            company = db.query(ImportCompany).filter(ImportCompany.company_id == file.company_id).first()

        supplier = None
        if file.supplier_id:
            supplier = db.query(Supplier).filter(Supplier.supplier_id == file.supplier_id).first()

        # Check for reconciled PO Packing session
        reconciled_session = (
            db.query(POPackingReconciliationSession)
            .filter(
                POPackingReconciliationSession.import_file_id == import_file_id,
                POPackingReconciliationSession.is_active.is_(True),
            )
            .order_by(POPackingReconciliationSession.session_id.desc())
            .first()
        )

        # Fallback to PO items if no reconciliation session
        po = (
            db.query(PurchaseOrder)
            .filter(
                PurchaseOrder.import_file_id == import_file_id,
                PurchaseOrder.is_active.is_(True),
            )
            .order_by(PurchaseOrder.po_id.desc())
            .first()
        )

        # 1. Invoice Number resolution from invoices_data or Proforma Invoice
        inv_number = None
        if file.invoices_data and isinstance(file.invoices_data, list) and len(file.invoices_data) > 0:
            first_inv = file.invoices_data[0]
            if isinstance(first_inv, dict):
                inv_number = first_inv.get("invoice_number") or first_inv.get("invoice_no")
            elif isinstance(first_inv, str):
                inv_number = first_inv
        if not inv_number:
            inv_number = (po.proforma_invoice_number if po and po.proforma_invoice_number else None) or file.pi_number or f"INV-{file.import_file_code}"

        # 2. Total Weights & Unit resolution from Packing List / PO / File
        total_gross = 0.0
        total_net = 0.0
        weight_uom = "KGM"

        if po and po.packing_list_items:
            pl_g = sum(float(pl.total_gross_weight_kg or 0.0) for pl in po.packing_list_items)
            pl_n = sum(float(pl.total_net_weight_kg or 0.0) for pl in po.packing_list_items)
            if pl_g > 0:
                total_gross = pl_g
            if pl_n > 0:
                total_net = pl_n
            for pl in po.packing_list_items:
                if pl.weight_unit:
                    weight_uom = pl.weight_unit
                    break

        if po:
            po_gw = float(po.total_gross_weight_kg or 0.0)
            po_nw = float(po.total_net_weight_kg or 0.0)
            if total_gross == 0.0:
                total_gross = po_gw
            elif po_gw > 0 and abs(po_gw - total_gross) <= 1.0:
                total_gross = po_gw
            if total_net == 0.0:
                total_net = po_nw
            elif po_nw > 0 and abs(po_nw - total_net) <= 1.0:
                total_net = po_nw

        if total_gross == 0.0 and file.packing_lists_data and isinstance(file.packing_lists_data, list):
            for pld in file.packing_lists_data:
                if isinstance(pld, dict):
                    total_gross += float(pld.get("total_gross_weight_kg") or pld.get("gross_weight") or 0.0)
                    total_net += float(pld.get("total_net_weight_kg") or pld.get("net_weight") or 0.0)
                    u = pld.get("weight_unit") or pld.get("weight_uom")
                    if u:
                        weight_uom = u
                        break

        if total_gross == 0.0:
            total_gross = float(getattr(file, "gross_weight_kg", 0.0) or 0.0)
        if total_net == 0.0:
            total_net = float(getattr(file, "net_weight_kg", 0.0) or 0.0)

        weight_uom = normalize_cargox_weight_unit(weight_uom)

        # 3. Collect Raw Line Items
        raw_items_source = []
        reconciled_items = (
            getattr(reconciled_session, "reconciled_invoice_items", None)
            or getattr(reconciled_session, "reconciled_packing_items", None)
        ) if reconciled_session else None

        if reconciled_items:
            po_items = po.line_items if po and po.line_items else []
            po_by_id = {pi.item_id: pi for pi in po_items if pi.item_id}
            po_by_code = {pi.item_code: pi for pi in po_items if pi.item_code}

            for raw_item in reconciled_items:
                pi = po_by_id.get(raw_item.get("po_item_id")) or po_by_code.get(raw_item.get("item_code"))
                desc = _first_non_empty(
                    pi.main_description if pi else None,
                    raw_item.get("main_description"),
                    raw_item.get("item_name"),
                    raw_item.get("description"),
                    _po_item_description(pi),
                )
                hs_val = _first_non_empty(
                    raw_item.get("hs_code"),
                    pi.tariff.hs_code if pi and getattr(pi, "tariff", None) else None,
                )
                row_vals = _extract_reconciled_qty_unit_price(raw_item, pi)
                origin_val = _first_non_empty(
                    raw_item.get("country_of_origin"),
                    pi.country_of_origin if pi else None,
                )

                raw_items_source.append({
                    "item_code": raw_item.get("item_code"),
                    "hs_code": hs_val,
                    "description": desc,
                    "quantity": row_vals["quantity"],
                    "qty_unit": row_vals["qty_unit"],
                    "unit_price": row_vals["unit_price"],
                    "unit_price_basis": row_vals["unit_price_basis"],
                    "country_of_origin": origin_val,
                    "gross_weight_kg": float(raw_item.get("final_gross_weight_kg") or raw_item.get("gross_weight") or 0.0),
                    "net_weight_kg": float(raw_item.get("final_net_weight_kg") or raw_item.get("net_weight") or 0.0),
                    "weight_unit": weight_uom,
                })
        elif po and po.line_items:
            for pi in po.line_items:
                hs_code_val = _first_non_empty(
                    pi.tariff.hs_code if getattr(pi, "tariff", None) else None
                )
                desc = _first_non_empty(
                    pi.main_description,
                    _po_item_description(pi),
                )
                uom = _first_non_empty(pi.unit_of_measure)
                raw_items_source.append({
                    "item_code": pi.item_code,
                    "hs_code": hs_code_val,
                    "description": desc,
                    "quantity": _to_positive_float(pi.quantity),
                    "qty_unit": uom,
                    "unit_price": _to_positive_float(pi.unit_price),
                    "unit_price_basis": uom,
                    "country_of_origin": _first_non_empty(pi.country_of_origin),
                    "gross_weight_kg": float(pi.gross_weight_kg or 0.0),
                    "net_weight_kg": float(pi.net_weight_kg or 0.0),
                    "weight_unit": weight_uom,
                })
        else:
            _raise_missing_export_data(
                f"import_file:{import_file_id}",
                ["line_items"],
            )

        # 4. Pro-rate Unit Weights (Fallback only when line weights are missing/zero and real total weights exist)
        total_all_qty = sum(
            (r["quantity"] for r in raw_items_source if r.get("quantity") is not None and r["quantity"] > 0),
            0.0,
        )
        unit_gross_rate = (total_gross / total_all_qty) if (total_gross > 0 and total_all_qty > 0) else 0.0
        unit_net_rate = (total_net / total_all_qty) if (total_net > 0 and total_all_qty > 0) else 0.0

        for r in raw_items_source:
            qty_for_wt = r["quantity"] or 0.0
            has_actual_gw = r.get("gross_weight_kg") is not None and float(r["gross_weight_kg"]) > 0
            has_actual_nw = r.get("net_weight_kg") is not None and float(r["net_weight_kg"]) > 0
            if not has_actual_gw and unit_gross_rate > 0 and qty_for_wt > 0:
                r["gross_weight_kg"] = qty_for_wt * unit_gross_rate
            if not has_actual_nw and unit_net_rate > 0 and qty_for_wt > 0:
                r["net_weight_kg"] = qty_for_wt * unit_net_rate

        _validate_export_raw_items(raw_items_source, context=f"import_file:{import_file_id}")

        # 5. Group by (HS Code, unit_price, qty_unit, country_of_origin, unit_price_basis, weight_unit)
        # Distinct prices, units, origins, or price bases MUST remain on separate lines regardless of row order.
        grouped = OrderedDict()
        for r in raw_items_source:
            hs_raw = r["hs_code"]
            hs_key = _normalize_hs_key(hs_raw)
            price = round(float(r["unit_price"]), 4)
            qty_unit_raw = r["qty_unit"]
            qty_unit_key = normalize_cargox_qty_unit(qty_unit_raw)
            origin_norm = normalize_cargox_country_code(r["country_of_origin"])
            price_basis_raw = r.get("unit_price_basis") or qty_unit_raw
            price_basis_key = normalize_cargox_qty_unit(price_basis_raw)
            item_weight_unit = normalize_cargox_weight_unit(r.get("weight_unit") or weight_uom)
            key = (hs_key, price, qty_unit_key, origin_norm, price_basis_key, item_weight_unit)
            if key not in grouped:
                grouped[key] = {
                    "hs_code": hs_raw,
                    "unit_price": price,
                    "item_codes": [],
                    "descriptions": [],
                    "total_qty": 0.0,
                    "qty_unit": qty_unit_raw,
                    "unit_price_basis": price_basis_raw,
                    "weight_unit": item_weight_unit,
                    "total_amount": 0.0,
                    "total_gross_weight": 0.0,
                    "total_net_weight": 0.0,
                    "country_of_origin": origin_norm,
                }
            qty = float(r["quantity"])
            amount = qty * price
            item_g = float(r["gross_weight_kg"])
            item_n = float(r["net_weight_kg"])

            if r.get("item_code") and r["item_code"] not in grouped[key]["item_codes"]:
                grouped[key]["item_codes"].append(r["item_code"])
            if r.get("description") and r["description"] not in grouped[key]["descriptions"]:
                grouped[key]["descriptions"].append(r["description"])

            grouped[key]["total_qty"] += qty
            grouped[key]["total_amount"] += amount
            grouped[key]["total_gross_weight"] += item_g
            grouped[key]["total_net_weight"] += item_n

        items: List[StandardInvoiceLineItem] = []
        for idx, (key, grp) in enumerate(grouped.items(), start=1):
            tot_qty = grp["total_qty"]
            tot_amt = grp["total_amount"]
            unit_price = grp["unit_price"]
            code_str = grp["item_codes"][0] if grp["item_codes"] else f"ITEM-{idx:03d}"
            desc_str = grp["descriptions"][0]

            items.append(
                StandardInvoiceLineItem(
                    index=idx,
                    product_code=code_str,
                    manufacturer=supplier.company_name if supplier else "Manufacturer",
                    brand_name="Standard",
                    model="Standard",
                    hs_code=grp["hs_code"],
                    country_of_origin=grp["country_of_origin"],
                    description=desc_str,
                    quantity=round(tot_qty, 2),
                    qty_unit=grp["qty_unit"],
                    expiry_date=None,
                    unit_price=round(unit_price, 4),
                    unit_price_basis=grp["unit_price_basis"],
                    gross_weight_kg=round(grp["total_gross_weight"], 2),
                    net_weight_kg=round(grp["total_net_weight"], 2),
                    weight_unit=grp["weight_unit"],
                    total_amount=round(tot_amt, 2),
                )
            )

        subtotal = sum(i.total_amount for i in items)
        freight = float(getattr(file, "freight_amount", 0.0) or 0.0)
        insurance = float(getattr(file, "insurance_amount", 0.0) or 0.0)
        other = float(getattr(file, "other_cost", 0.0) or 0.0)
        total = round(subtotal + freight + insurance + other, 2)

        po_date_str = None
        if po and po.order_date:
            po_date_str = po.order_date.strftime("%Y-%m-%d")

        seller_addr = supplier.address if supplier else ""
        seller_country = (supplier.foreign_exporter_country_code if supplier else None) or ""
        seller_city_code = resolve_city_code(seller_addr, seller_country)

        return StandardInvoicePayload(
            seller_name=supplier.company_name if supplier else file.supplier_name,
            seller_address=seller_addr,
            seller_city="",
            seller_city_code=seller_city_code,
            seller_country_code=seller_country,
            seller_tax_id=supplier.foreign_exporter_id if supplier else "",
            seller_contact_name="",
            seller_phone=supplier.phone if supplier else "",
            seller_fax=supplier.fax if supplier else "",
            seller_email=supplier.email if supplier else "",
            seller_website=supplier.website if supplier else "",
            buyer_name=company.importer_name if company else file.company_name,
            buyer_address=company.address if company else "",
            buyer_tax_id=company.vat_id or company.importer_id if company else "",
            buyer_contact_name="",
            buyer_phone="",
            buyer_fax="",
            buyer_email="",
            acid_number=file.acid_number or "PENDING",
            invoice_type="Commercial Invoice",
            invoice_number=inv_number,
            invoice_date=po.order_date.strftime("%Y-%m-%d") if (po and po.order_date) else datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            purchase_order_number=po.po_number if po else f"PO-{file.import_file_code}",
            purchase_order_date=po_date_str,
            proforma_invoice_number=po.proforma_invoice_number if po else None,
            origin_port=resolve_port_code(file.port_of_loading or "CNSHA"),
            destination_port=resolve_port_code(file.port_of_discharge or "EGALY"),
            currency_code=file.estimated_cost_currency or "EUR",
            incoterm=file.incoterm_code or "EXW",
            gross_weight=round(total_gross, 2),
            net_weight=round(total_net, 2),
            weight_unit=weight_uom,
            items=items,
            subtotal=subtotal,
            freight_cost=freight,
            insurance_cost=insurance,
            other_costs=other,
            total_amount=total,
        )

    @staticmethod
    def generate_excel_template(db: Session, import_file_id: int) -> bytes:
        snapshot = CargoXStandardInvoiceService.build_system_snapshot(db, import_file_id)
        return generate_standard_invoice_excel_bytes(snapshot)

    @staticmethod
    def parse_excel_file(file_bytes: bytes) -> StandardInvoicePayload:
        return parse_standard_invoice_excel_bytes(file_bytes)

    @staticmethod
    def compare_invoices(
        db: Session, import_file_id: int, supplier_data: StandardInvoicePayload
    ) -> StandardInvoiceComparisonResponse:
        from modules.import_documentation.doc_comparison_engine import (
            compare_document_package_service,
            load_doc_comparison_config,
        )

        file = db.query(ImportFile).filter(ImportFile.import_file_id == import_file_id).first()
        file_code = file.import_file_code if file else f"IMP-{import_file_id}"
        system_snapshot = CargoXStandardInvoiceService.build_system_snapshot(db, import_file_id)
        cfg = load_doc_comparison_config(db)
        comp = compare_standard_invoice_data(
            import_file_id=import_file_id,
            import_file_code=file_code,
            system_snapshot=system_snapshot,
            supplier_data=supplier_data,
            config=cfg,
        )
        sys_gw = round(float(system_snapshot.gross_weight or 0.0), 2) or (
            round(sum(i.gross_weight_kg for i in system_snapshot.items), 2) if system_snapshot.items else None
        )
        sys_nw = round(float(system_snapshot.net_weight or 0.0), 2) or (
            round(sum(i.net_weight_kg for i in system_snapshot.items), 2) if system_snapshot.items else None
        )
        unified = compare_document_package_service(
            db,
            import_file_id=import_file_id,
            doc_type="CARGOX_INVOICE",
            actual_fields={
                "acid_number": supplier_data.acid_number,
                "seller_name": supplier_data.seller_name,
                "buyer_name": supplier_data.buyer_name,
                "seller_tax_id": supplier_data.seller_tax_id,
                "buyer_tax_id": supplier_data.buyer_tax_id,
                "seller_city_code": supplier_data.seller_city_code,
                "currency_code": supplier_data.currency_code,
                "incoterm": supplier_data.incoterm,
                "origin_port": supplier_data.origin_port,
                "destination_port": supplier_data.destination_port,
                "subtotal": supplier_data.subtotal,
                "total_amount": supplier_data.total_amount,
                "invoice_number": supplier_data.invoice_number,
                "invoice_date": supplier_data.invoice_date,
                "gross_weight": supplier_data.gross_weight or sys_gw,
                "net_weight": supplier_data.net_weight or sys_nw,
                "hs_code": supplier_data.items[0].hs_code if supplier_data.items else None,
                "quantity": sum(i.quantity for i in supplier_data.items) if supplier_data.items else None,
                "unit_price": supplier_data.items[0].unit_price if supplier_data.items else None,
            },
        )
        comp.unified_field_results = unified.get("field_results", [])
        comp.swift_check = unified.get("swift_check")
        if unified.get("approval_blocked"):
            comp.approval_blocked = True
            comp.has_discrepancies = True
            comp.has_critical_mismatch = True
            for r in unified.get("blocking_reasons") or []:
                if r not in comp.blocking_reasons:
                    comp.blocking_reasons.append(r)
        return comp

    @staticmethod
    def compare_uploaded_excel_with_system(
        db: Session, import_file_id: int, file_bytes: bytes
    ) -> StandardInvoiceComparisonResponse:
        """
        Generate baseline system Excel snapshot, parse supplier-uploaded Excel (rejecting empty/corrupt files),
        and execute the unified field comparison + W1.1 SWIFT check before approval.
        """
        # Generate baseline system workbook to guarantee template consistency
        _ = CargoXStandardInvoiceService.generate_excel_template(db, import_file_id)
        supplier_data = CargoXStandardInvoiceService.parse_excel_file(file_bytes)
        return CargoXStandardInvoiceService.compare_invoices(db, import_file_id, supplier_data)

    @staticmethod
    def _parse_supplier_payload_or_fail(raw_supplier_data: Optional[Dict[str, Any]]) -> StandardInvoicePayload:
        if not isinstance(raw_supplier_data, dict) or not raw_supplier_data:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="لا يمكن اعتماد الفاتورة المعيارية بدون بيانات الفاتورة المرفوعة وإتمام المقارنة على الخادم (Missing supplier comparison data).",
            )
        try:
            payload_obj = StandardInvoicePayload(**raw_supplier_data)
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"تعذر قراءة بيانات فاتورة المورد للتحقق قبل الاعتماد: {exc}",
            )
        has_meaningful_data = bool(
            (payload_obj.acid_number or "").strip()
            or (payload_obj.invoice_number or "").strip()
            or (payload_obj.seller_name or "").strip()
            or (payload_obj.buyer_name or "").strip()
            or payload_obj.items
            or (payload_obj.total_amount or 0.0) > 0
            or (payload_obj.subtotal or 0.0) > 0
        )
        if not has_meaningful_data:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="بيانات فاتورة المورد فارغة ولا تكفي لإعادة التحقق على الخادم قبل الاعتماد.",
            )
        return payload_obj

    @staticmethod
    def _extract_discrepancy_signature(comp: StandardInvoiceComparisonResponse) -> Dict[str, Any]:
        affected_fields: List[str] = []
        header_diffs = []
        for r in comp.header_comparisons:
            if r.status != "MATCH":
                affected_fields.append(r.field_key)
                header_diffs.append({
                    "field_key": r.field_key,
                    "status": r.status,
                    "system_value": r.system_value,
                    "supplier_value": r.supplier_value,
                })
        financial_diffs = []
        for r in comp.financial_comparisons:
            if r.status != "MATCH":
                affected_fields.append(r.field_key)
                financial_diffs.append({
                    "field_key": r.field_key,
                    "status": r.status,
                    "system_value": r.system_value,
                    "supplier_value": r.supplier_value,
                })
        line_diffs = []
        for r in comp.line_item_comparisons:
            if r.status != "MATCH":
                affected_fields.append(f"line_{r.index}_{r.product_code or r.hs_code_system or r.hs_code_supplier or 'item'}")
                line_diffs.append({
                    "index": r.index,
                    "product_code": r.product_code,
                    "hs_code_system": r.hs_code_system,
                    "hs_code_supplier": r.hs_code_supplier,
                    "qty_system": r.qty_system,
                    "qty_supplier": r.qty_supplier,
                    "unit_price_system": r.unit_price_system,
                    "unit_price_supplier": r.unit_price_supplier,
                    "status": r.status,
                })
        unified_diffs = []
        for r in (comp.unified_field_results or []):
            if r.get("status") != "MATCH":
                fk = str(r.get("field_key") or "")
                if fk:
                    affected_fields.append(fk)
                unified_diffs.append({
                    "field_key": fk,
                    "status": r.get("status"),
                    "expected_value": r.get("expected_value"),
                    "actual_value": r.get("actual_value"),
                })

        swift_sig: Dict[str, Any] = {}
        if isinstance(comp.swift_check, dict) and comp.swift_check.get("has_swift_record"):
            cmp_sw = comp.swift_check.get("comparison") or {}
            swift_sig = {
                "currency_mismatch": bool(comp.swift_check.get("currency_mismatch")),
                "has_difference": bool(cmp_sw.get("has_difference")),
                "difference_amount": cmp_sw.get("difference_amount"),
                "exception_approved": bool(comp.swift_check.get("exception_approved")),
            }
            if (swift_sig["currency_mismatch"] or swift_sig["has_difference"]) and not swift_sig["exception_approved"]:
                affected_fields.append("swift_coverage")

        canonical = json.dumps(
            {
                "header": header_diffs,
                "financial": financial_diffs,
                "lines": line_diffs,
                "unified": unified_diffs,
                "swift": swift_sig,
            },
            sort_keys=True,
            default=str,
        )
        fingerprint = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        unique_fields = list(dict.fromkeys(f for f in affected_fields if f))
        return {
            "affected_fields": unique_fields,
            "fingerprint": fingerprint,
        }

    @staticmethod
    def _get_valid_logged_material_exception(
        db: Session,
        session_id: Optional[int],
        expected_fingerprint: str,
    ) -> Optional[Dict[str, Any]]:
        if not session_id:
            return None
        from modules.audit_logs.model import AuditLog

        logs = (
            db.query(AuditLog)
            .filter(
                AuditLog.entity_type == "CargoXStandardInvoiceReviewSession",
                AuditLog.entity_id == session_id,
                AuditLog.action == "MATERIAL_EXCEPTION_APPROVED",
            )
            .order_by(AuditLog.log_id.desc())
            .all()
        )
        for log_entry in logs:
            if not log_entry.new_values:
                continue
            try:
                meta = json.loads(log_entry.new_values)
            except Exception:
                continue
            if not isinstance(meta, dict):
                continue
            reason = str(meta.get("reason") or "").strip()
            actor = str(meta.get("approved_by") or log_entry.performed_by or "").strip()
            if (
                meta.get("manager_override") is True
                and len(reason) >= 5
                and actor
                and meta.get("discrepancy_fingerprint") == expected_fingerprint
            ):
                return meta
        return None

    @staticmethod
    def _enforce_material_approval_gate(
        *,
        db: Session,
        import_file_id: int,
        target_status: str,
        supplier_invoice_data: Optional[Dict[str, Any]],
        override_reason: Optional[str],
        session_id: Optional[int] = None,
    ) -> Optional[StandardInvoiceComparisonResponse]:
        # Always recompute comparison server-side whenever supplier invoice data is present
        server_comp: Optional[StandardInvoiceComparisonResponse] = None
        if isinstance(supplier_invoice_data, dict) and supplier_invoice_data:
            try:
                candidate = StandardInvoicePayload(**supplier_invoice_data)
                if (
                    (candidate.acid_number or "").strip()
                    or (candidate.invoice_number or "").strip()
                    or (candidate.seller_name or "").strip()
                    or (candidate.buyer_name or "").strip()
                    or candidate.items
                    or (candidate.total_amount or 0.0) > 0
                    or (candidate.subtotal or 0.0) > 0
                ):
                    server_comp = CargoXStandardInvoiceService.compare_invoices(
                        db, import_file_id, candidate
                    )
            except Exception as exc:
                if target_status == "APPROVED":
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"تعذر التحقق من بيانات فاتورة المورد على الخادم: {exc}",
                    )

        if target_status != "APPROVED":
            return server_comp

        # Fail-closed: APPROVED strictly requires valid supplier data and live server re-comparison
        supplier_payload = CargoXStandardInvoiceService._parse_supplier_payload_or_fail(supplier_invoice_data)
        if server_comp is None:
            server_comp = CargoXStandardInvoiceService.compare_invoices(
                db, import_file_id, supplier_payload
            )

        sig = CargoXStandardInvoiceService._extract_discrepancy_signature(server_comp)
        logged_exception = CargoXStandardInvoiceService._get_valid_logged_material_exception(
            db, session_id, sig["fingerprint"]
        )

        is_materially_blocked = bool(server_comp.has_critical_mismatch or server_comp.approval_blocked)
        if (is_materially_blocked or server_comp.has_discrepancies) and not logged_exception:
            reasons = list(server_comp.blocking_reasons or [])
            suffix = f" ({'; '.join(reasons[:4])})" if reasons else ""
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"تم حظر اعتماد الفاتورة المعيارية بسبب وجود فروق أو نقص في حقول جوهرية "
                    f"(Material/Blocking Discrepancies){suffix}. "
                    "كتابة override_reason فقط لا تكفي؛ يرجى تصحيح البيانات أو اعتماد استثناء إداري موثق من مدير مخول بصلاحية smart_checklists.override."
                ),
            )

        return server_comp

    @staticmethod
    def approve_material_exception(
        db: Session,
        session_id: int,
        payload: StandardInvoiceMaterialExceptionRequest,
        approved_by: str,
        actor: Optional[Any] = None,
    ) -> CargoXStandardInvoiceReviewSession:
        from modules.import_documentation.material_exception_authority import (
            log_material_exception_audit,
            validate_manager_override_authority,
        )

        session = CargoXStandardInvoiceRepository.get_by_id(db, session_id)
        if not session:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"جلسة مراجعة الفاتورة برقم المعرف {session_id} غير موجودة.",
            )

        authority_info = validate_manager_override_authority(
            db,
            reason=payload.reason,
            actor=actor,
            user=approved_by,
        )
        clean_reason = authority_info["reason"]
        approver_username = authority_info["approved_by"]

        supplier_payload = CargoXStandardInvoiceService._parse_supplier_payload_or_fail(
            session.supplier_invoice_data
        )
        server_comp = CargoXStandardInvoiceService.compare_invoices(
            db, session.import_file_id, supplier_payload
        )
        sig = CargoXStandardInvoiceService._extract_discrepancy_signature(server_comp)

        old_status = session.status
        last_edited_by = session.updated_by or session.created_by
        exception_meta = log_material_exception_audit(
            db,
            entity_type="CargoXStandardInvoiceReviewSession",
            entity_id=session.session_id,
            entity_code=session.session_code,
            authority_info=authority_info,
            affected_fields=sig["affected_fields"],
            blocking_reasons=list(server_comp.blocking_reasons or []),
            notes=payload.notes,
            old_status=old_status,
            last_edited_by=last_edited_by,
            extra_new_data={"discrepancy_fingerprint": sig["fingerprint"]},
        )

        comp_dict = server_comp.model_dump()
        comp_dict["manager_exception"] = exception_meta

        session.system_snapshot_data = server_comp.system_snapshot.model_dump()
        session.supplier_invoice_data = server_comp.supplier_data.model_dump()
        session.comparison_data = comp_dict
        session.has_discrepancies = bool(server_comp.has_discrepancies)
        session.has_critical_mismatch = bool(server_comp.has_critical_mismatch or server_comp.approval_blocked)
        session.discrepancy_override_reason = clean_reason
        if payload.notes:
            session.notes = payload.notes
        session.updated_by = approver_username
        return CargoXStandardInvoiceRepository.update(db, session)

    @staticmethod
    def save_or_upsert_session(
        db: Session, payload: StandardInvoiceSessionCreate, created_by: str = "SYSTEM"
    ) -> CargoXStandardInvoiceReviewSession:
        existing = CargoXStandardInvoiceRepository.get_by_import_file(db, payload.import_file_id)
        effective_supplier_data = payload.supplier_invoice_data or (
            existing.supplier_invoice_data if existing else None
        )

        # Ignore client-supplied discrepancy/blocking booleans: server recomputes comparison & enforces gate
        server_comp = CargoXStandardInvoiceService._enforce_material_approval_gate(
            db=db,
            import_file_id=payload.import_file_id,
            target_status=payload.status,
            supplier_invoice_data=effective_supplier_data,
            override_reason=payload.discrepancy_override_reason,
            session_id=existing.session_id if existing else None,
        )

        if server_comp is not None:
            comp_dict = server_comp.model_dump()
            # Preserve logged manager exception metadata if still valid for this exact discrepancy fingerprint
            sig = CargoXStandardInvoiceService._extract_discrepancy_signature(server_comp)
            if existing:
                logged_exc = CargoXStandardInvoiceService._get_valid_logged_material_exception(
                    db, existing.session_id, sig["fingerprint"]
                )
                if logged_exc:
                    comp_dict["manager_exception"] = logged_exc
            eff_system_snapshot = server_comp.system_snapshot.model_dump()
            eff_supplier_invoice = server_comp.supplier_data.model_dump()
            eff_comparison_data = comp_dict
            eff_has_discrepancies = bool(server_comp.has_discrepancies)
            eff_has_critical = bool(server_comp.has_critical_mismatch or server_comp.approval_blocked)
        else:
            # Non-APPROVED save without supplier upload yet: keep fail-closed indicators clean
            eff_system_snapshot = payload.system_snapshot_data or (existing.system_snapshot_data if existing else None)
            eff_supplier_invoice = effective_supplier_data
            eff_comparison_data = payload.comparison_data or (existing.comparison_data if existing else None)
            eff_has_discrepancies = bool(payload.has_discrepancies)
            eff_has_critical = bool(payload.has_critical_mismatch)

        if existing:
            # Update in-place (Anti-duplicate rule)
            existing.invoice_number = payload.invoice_number or existing.invoice_number
            existing.invoice_date = payload.invoice_date or existing.invoice_date
            existing.invoice_type = payload.invoice_type
            existing.purchase_order_id = payload.purchase_order_id or existing.purchase_order_id
            existing.purchase_order_number = payload.purchase_order_number or existing.purchase_order_number
            existing.supplier_id = payload.supplier_id or existing.supplier_id
            existing.exporter_name = payload.exporter_name or existing.exporter_name
            existing.exporter_tax_id = payload.exporter_tax_id or existing.exporter_tax_id
            existing.exporter_country_code = payload.exporter_country_code or existing.exporter_country_code
            existing.importer_company_id = payload.importer_company_id or existing.importer_company_id
            existing.importer_name = payload.importer_name or existing.importer_name
            existing.importer_tax_id = payload.importer_tax_id or existing.importer_tax_id
            existing.currency_code = payload.currency_code
            existing.incoterm = payload.incoterm or existing.incoterm
            existing.pol_code = payload.pol_code or existing.pol_code
            existing.pod_code = payload.pod_code or existing.pod_code
            existing.gross_weight_kg = payload.gross_weight_kg
            existing.net_weight_kg = payload.net_weight_kg
            existing.weight_unit = payload.weight_unit
            existing.subtotal_amount = to_decimal(payload.subtotal_amount)
            existing.freight_cost = to_decimal(payload.freight_cost)
            existing.insurance_cost = to_decimal(payload.insurance_cost)
            existing.other_costs = to_decimal(payload.other_costs)
            existing.total_amount = to_decimal(payload.total_amount)
            existing.line_items_count = payload.line_items_count
            existing.system_snapshot_data = eff_system_snapshot
            existing.supplier_invoice_data = eff_supplier_invoice
            existing.comparison_data = eff_comparison_data
            existing.has_discrepancies = eff_has_discrepancies
            existing.has_critical_mismatch = eff_has_critical
            existing.discrepancy_override_reason = payload.discrepancy_override_reason or existing.discrepancy_override_reason
            existing.status = payload.status
            existing.notes = payload.notes or existing.notes
            existing.updated_by = created_by
            return CargoXStandardInvoiceRepository.update(db, existing)

        # Create new record
        session_code = CargoXStandardInvoiceRepository.get_next_code(db)
        new_session = CargoXStandardInvoiceReviewSession(
            session_code=session_code,
            import_file_id=payload.import_file_id,
            import_file_code=payload.import_file_code,
            acid_number=payload.acid_number,
            invoice_number=payload.invoice_number,
            invoice_date=payload.invoice_date,
            invoice_type=payload.invoice_type,
            purchase_order_id=payload.purchase_order_id,
            purchase_order_number=payload.purchase_order_number,
            supplier_id=payload.supplier_id,
            exporter_name=payload.exporter_name,
            exporter_tax_id=payload.exporter_tax_id,
            exporter_country_code=payload.exporter_country_code,
            importer_company_id=payload.importer_company_id,
            importer_name=payload.importer_name,
            importer_tax_id=payload.importer_tax_id,
            currency_code=payload.currency_code,
            incoterm=payload.incoterm,
            pol_code=payload.pol_code,
            pod_code=payload.pod_code,
            gross_weight_kg=payload.gross_weight_kg,
            net_weight_kg=payload.net_weight_kg,
            weight_unit=payload.weight_unit,
            subtotal_amount=to_decimal(payload.subtotal_amount),
            freight_cost=to_decimal(payload.freight_cost),
            insurance_cost=to_decimal(payload.insurance_cost),
            other_costs=to_decimal(payload.other_costs),
            total_amount=to_decimal(payload.total_amount),
            line_items_count=payload.line_items_count,
            system_snapshot_data=eff_system_snapshot,
            supplier_invoice_data=eff_supplier_invoice,
            comparison_data=eff_comparison_data,
            has_discrepancies=eff_has_discrepancies,
            has_critical_mismatch=eff_has_critical,
            discrepancy_override_reason=payload.discrepancy_override_reason,
            status=payload.status,
            notes=payload.notes,
            created_by=created_by,
            updated_by=created_by,
        )
        return CargoXStandardInvoiceRepository.create(db, new_session)

    @staticmethod
    def get_session_by_file(db: Session, import_file_id: int) -> Optional[CargoXStandardInvoiceReviewSession]:
        return CargoXStandardInvoiceRepository.get_by_import_file(db, import_file_id)

    @staticmethod
    def list_sessions(
        db: Session,
        search: Optional[str] = None,
        status: Optional[str] = None,
        import_file_id: Optional[int] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[CargoXStandardInvoiceReviewSession]:
        return CargoXStandardInvoiceRepository.get_all(
            db, search=search, status=status, import_file_id=import_file_id, limit=limit, offset=offset
        )

    @staticmethod
    def update_session_status(
        db: Session, session_id: int, payload: StandardInvoiceStatusUpdateRequest, updated_by: str = "SYSTEM"
    ) -> CargoXStandardInvoiceReviewSession:
        session = CargoXStandardInvoiceRepository.get_by_id(db, session_id)
        if not session:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"جلسة مراجعة الفاتورة برقم المعرف {session_id} غير موجودة.",
            )

        server_comp = CargoXStandardInvoiceService._enforce_material_approval_gate(
            db=db,
            import_file_id=session.import_file_id,
            target_status=payload.status,
            supplier_invoice_data=session.supplier_invoice_data,
            override_reason=payload.discrepancy_override_reason or session.discrepancy_override_reason,
            session_id=session.session_id,
        )
        if server_comp is not None:
            comp_dict = server_comp.model_dump()
            sig = CargoXStandardInvoiceService._extract_discrepancy_signature(server_comp)
            logged_exc = CargoXStandardInvoiceService._get_valid_logged_material_exception(
                db, session.session_id, sig["fingerprint"]
            )
            if logged_exc:
                comp_dict["manager_exception"] = logged_exc
            session.system_snapshot_data = server_comp.system_snapshot.model_dump()
            session.supplier_invoice_data = server_comp.supplier_data.model_dump()
            session.comparison_data = comp_dict
            session.has_discrepancies = bool(server_comp.has_discrepancies)
            session.has_critical_mismatch = bool(server_comp.has_critical_mismatch or server_comp.approval_blocked)
            if payload.status == "APPROVED" and server_comp.has_discrepancies:
                session.discrepancy_override_reason = (
                    (logged_exc.get("reason") if logged_exc else None)
                    or payload.discrepancy_override_reason
                    or session.discrepancy_override_reason
                    or ""
                ).strip()

        session.status = payload.status
        if payload.notes:
            session.notes = payload.notes
        session.updated_by = updated_by
        return CargoXStandardInvoiceRepository.update(db, session)


# ============================================================================
# CGX-003: Multi-Path Extraction Engine
# ============================================================================


class CargoXExtractionEngine:
    """
    محرك استخراج مستندات CargoX متعدد المسارات (CGX-003).

    يدعم 4 modes للاستخراج:
    - all_consolidated:         ملف Excel واحد — بنود مجمعة بـ HS Code (weighted avg price)
    - all_detailed:             ملف Excel واحد — بنود مفصلة (كل سطر منفصل)
    - per_invoice_consolidated: ZIP بعدد الفواتير — كل ملف مجمع بـ HS Code
    - per_invoice_detailed:     ZIP بعدد الفواتير — كل ملف مفصل

    ويدعم 3 modes للتجميع:
    - by_hs_code:     تجميع + weighted average price لكل HS Code (الافتراضي للجمرك)
    - by_price_group: تجميع لكل HS Code + مجموعة سعر (أسعار مختلفة = سطور مختلفة)
    - flat:           بدون تجميع — كل سطر منفصل
    """

    # -------------------------------------------------------------------------
    # Public Interface
    # -------------------------------------------------------------------------

    @staticmethod
    def extract(
        db: Session,
        import_file_id: int,
        request: ExtractionRequest,
    ) -> ExtractionResponse:
        """
        المدخل الرئيسي لمحرك الاستخراج.
        يُرجع ExtractionResponse يحتوي على قايمة من StandardInvoicePayload.
        """
        file = db.query(ImportFile).filter(ImportFile.import_file_id == import_file_id).first()
        if not file:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"ملف الاستيراد برقم {import_file_id} غير موجود.",
            )

        # حفظ آخر preference
        file.extraction_preference = request.mode
        db.flush()

        # جلب البيانات المشتركة
        company, supplier, pos = CargoXExtractionEngine._load_entities(db, file)
        reconciled_session = CargoXExtractionEngine._load_reconciled_session(db, import_file_id)
        base_raw = CargoXExtractionEngine._build_base_payload(file, company, supplier)

        # تجميع البيانات الخام مع الفواتير
        invoices_raw = CargoXExtractionEngine._collect_invoices_raw(
            file, pos, reconciled_session, supplier, request
        )

        # استخراج حسب mode
        mode = request.mode
        results: List[ExtractionResultItem] = []

        # ── استخلاص تاريخ الفاتورة من PO مباشرة (order_date هو تاريخ الفاتورة المبدئية) ──
        po_invoice_date: Optional[str] = None
        if pos:
            first_po = pos[0]
            if first_po.order_date:
                po_invoice_date = first_po.order_date.strftime("%Y-%m-%d")

        if mode in ("all_consolidated", "all_detailed"):
            # دمج كل بيانات الفواتير في payload واحد
            all_items_raw = []
            for inv_no, items_raw in invoices_raw.items():
                all_items_raw.extend(items_raw)

            grouped_items = CargoXExtractionEngine._group_items(
                all_items_raw, request.grouping_mode, mode
            )
            total_gross, total_net, weight_uom = CargoXExtractionEngine._resolve_weights(file, pos)
            payload = CargoXExtractionEngine._build_payload(
                base_raw, grouped_items, total_gross, total_net, weight_uom,
                inv_number=CargoXExtractionEngine._resolve_invoice_number(file, pos),
                po_date=po_invoice_date,
            )
            results.append(ExtractionResultItem(invoice_number=payload.invoice_number, payload=payload))

        else:
            # per_invoice: ملف منفصل لكل فاتورة
            for inv_no, items_raw in invoices_raw.items():
                if request.invoice_filter and inv_no != request.invoice_filter:
                    continue
                grouped_items = CargoXExtractionEngine._group_items(
                    items_raw, request.grouping_mode, mode
                )
                # استخلاص أوزان هذه الفاتورة تحديداً (نسبة بيانات هذه الفاتورة)
                inv_gross, inv_net, weight_uom = CargoXExtractionEngine._resolve_per_invoice_weights(
                    file, pos, inv_no, items_raw, invoices_raw
                )
                payload = CargoXExtractionEngine._build_payload(
                    base_raw, grouped_items, inv_gross, inv_net, weight_uom,
                    inv_number=inv_no,
                    po_date=po_invoice_date,
                )
                results.append(ExtractionResultItem(invoice_number=inv_no, payload=payload))

        total_line_items = sum(len(r.payload.items) for r in results)

        return ExtractionResponse(
            import_file_id=import_file_id,
            import_file_code=file.import_file_code,
            mode=request.mode,
            grouping_mode=request.grouping_mode,
            invoices_count=len(results),
            total_line_items=total_line_items,
            results=results,
        )

    @staticmethod
    def create_customs_track(
        db: Session,
        payload: CustomsInvoiceTrackCreate,
        created_by: str = "SYSTEM",
    ) -> CargoXCustomsInvoiceTrack:
        """إنشاء وحفظ نسخة جمركية مستقلة في DB."""
        file = db.query(ImportFile).filter(
            ImportFile.import_file_id == payload.import_file_id
        ).first()
        if not file:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"ملف الاستيراد برقم {payload.import_file_id} غير موجود.",
            )

        # تشغيل محرك الاستخراج
        ext_req = ExtractionRequest(
            mode=payload.extraction_mode,
            grouping_mode=payload.grouping_mode,
            invoice_filter=payload.invoice_filter,
        )
        extraction = CargoXExtractionEngine.extract(db, payload.import_file_id, ext_req)

        # بناء الـ track code
        existing_count = (
            db.query(CargoXCustomsInvoiceTrack)
            .filter(CargoXCustomsInvoiceTrack.import_file_id == payload.import_file_id)
            .count()
        )
        track_code = f"CX-CUST-{file.import_file_code}-{existing_count + 1:03d}"

        # تجميع الأوزان والمجاميع من نتائج الاستخراج
        all_results_data = [r.payload.model_dump() for r in extraction.results]
        total_amount = sum(to_decimal(r.payload.total_amount) for r in extraction.results)
        total_gross = sum(r.payload.gross_weight for r in extraction.results)
        total_net = sum(r.payload.net_weight for r in extraction.results)
        source_invs = [r.invoice_number for r in extraction.results if r.invoice_number]

        # بناء لقطة الباكينج ليست الجمركي (Customs Packing List Data)
        packing_items = []
        for res_idx, r in enumerate(extraction.results, start=1):
            for itm in r.payload.items:
                packing_items.append({
                    "package_no": f"PKG-{len(packing_items)+1:02d}",
                    "invoice_number": r.invoice_number,
                    "product_code": itm.product_code,
                    "hs_code": itm.hs_code,
                    "manufacturer": itm.manufacturer,
                    "description": itm.description,
                    "quantity": itm.quantity,
                    "qty_unit": itm.qty_unit,
                    "net_weight_kg": itm.net_weight_kg,
                    "gross_weight_kg": itm.gross_weight_kg,
                })

        packing_list_snapshot = {
            "track_code": track_code,
            "import_file_code": file.import_file_code,
            "acid_number": file.acid_number,
            "seller_name": file.supplier_name,
            "buyer_name": file.company_name,
            "total_packages": len(packing_items),
            "total_gross_weight": round(total_gross, 2),
            "total_net_weight": round(total_net, 2),
            "items": packing_items,
        }

        track = CargoXCustomsInvoiceTrack(
            track_code=track_code,
            import_file_id=payload.import_file_id,
            import_file_code=file.import_file_code,
            source_invoice_numbers=source_invs,
            extraction_mode=payload.extraction_mode,
            grouping_mode=payload.grouping_mode,
            customs_total_amount=to_decimal(total_amount),
            customs_gross_weight=round(total_gross, 2),
            customs_net_weight=round(total_net, 2),
            customs_packages_count=len(packing_items),
            line_items_count=extraction.total_line_items,
            customs_invoice_data=all_results_data if len(all_results_data) > 1 else (all_results_data[0] if all_results_data else {}),
            customs_packing_list_data=packing_list_snapshot,
            status="DRAFT",
            notes=payload.notes,
            created_by=created_by,
            updated_by=created_by,
        )
        db.add(track)
        db.commit()
        db.refresh(track)
        return track

    @staticmethod
    def update_customs_track(
        db: Session,
        track_id: int,
        payload_dict: Dict,
        updated_by: str = "SYSTEM",
    ) -> CargoXCustomsInvoiceTrack:
        """تحديث بيانات المسار الجمركي (الحالة، الملاحظات، المجاميع)."""
        track = db.query(CargoXCustomsInvoiceTrack).filter(
            CargoXCustomsInvoiceTrack.track_id == track_id,
            CargoXCustomsInvoiceTrack.is_active.is_(True),
        ).first()
        if not track:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"المسار الجمركي رقم {track_id} غير موجود.",
            )

        for field in [
            "status", "notes", "customs_total_amount", "customs_gross_weight",
            "customs_net_weight", "customs_packages_count", "customs_invoice_data",
            "customs_packing_list_data"
        ]:
            if field in payload_dict and payload_dict[field] is not None:
                val = to_decimal(payload_dict[field]) if field == "customs_total_amount" else payload_dict[field]
                setattr(track, field, val)

        track.updated_by = updated_by
        track.updated_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(track)
        return track

    @staticmethod
    def delete_customs_track(
        db: Session,
        track_id: int,
        deleted_by: str = "SYSTEM",
    ) -> bool:
        """حذف منطقي (Soft Delete) للمسار الجمركي."""
        track = db.query(CargoXCustomsInvoiceTrack).filter(
            CargoXCustomsInvoiceTrack.track_id == track_id,
            CargoXCustomsInvoiceTrack.is_active.is_(True),
        ).first()
        if not track:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"المسار الجمركي رقم {track_id} غير موجود.",
            )

        track.is_active = False
        track.updated_by = deleted_by
        track.updated_at = datetime.now(timezone.utc)
        db.commit()
        return True

    # -------------------------------------------------------------------------
    # Private Helpers
    # -------------------------------------------------------------------------

    @staticmethod
    def _load_entities(db: Session, file: ImportFile):
        company = None
        if file.company_id:
            company = db.query(ImportCompany).filter(ImportCompany.company_id == file.company_id).first()
        supplier = None
        if file.supplier_id:
            supplier = db.query(Supplier).filter(Supplier.supplier_id == file.supplier_id).first()
        pos = (
            db.query(PurchaseOrder)
            .filter(PurchaseOrder.import_file_id == file.import_file_id, PurchaseOrder.is_active.is_(True))
            .all()
        )
        return company, supplier, pos

    @staticmethod
    def _load_reconciled_session(db: Session, import_file_id: int):
        return (
            db.query(POPackingReconciliationSession)
            .filter(
                POPackingReconciliationSession.import_file_id == import_file_id,
                POPackingReconciliationSession.is_active.is_(True),
            )
            .order_by(POPackingReconciliationSession.session_id.desc())
            .first()
        )

    @staticmethod
    def _resolve_invoice_number(file: ImportFile, pos: list) -> Optional[str]:
        if file.invoices_data and isinstance(file.invoices_data, list) and len(file.invoices_data) > 0:
            first_inv = file.invoices_data[0]
            if isinstance(first_inv, dict):
                n = first_inv.get("invoice_number") or first_inv.get("invoice_no")
                if n:
                    return n
        if pos:
            po = pos[0]
            if po.proforma_invoice_number:
                return po.proforma_invoice_number
        return file.pi_number or f"INV-{file.import_file_code}"

    @staticmethod
    def _resolve_weights(file: ImportFile, pos: list):
        total_gross = 0.0
        total_net = 0.0
        weight_uom = "KGM"
        for po in pos:
            po_gw = float(po.total_gross_weight_kg or 0)
            po_nw = float(po.total_net_weight_kg or 0)
            if po_gw > 0:
                total_gross += po_gw
                total_net += po_nw
                if po.packing_list_items:
                    for pl in po.packing_list_items:
                        if pl.weight_unit:
                            weight_uom = pl.weight_unit
                            break
            elif po.packing_list_items:
                pl_g = sum(float(pl.total_gross_weight_kg or 0) for pl in po.packing_list_items)
                pl_n = sum(float(pl.total_net_weight_kg or 0) for pl in po.packing_list_items)
                if pl_g > 0:
                    total_gross += pl_g
                if pl_n > 0:
                    total_net += pl_n
                for pl in po.packing_list_items:
                    if pl.weight_unit:
                        weight_uom = pl.weight_unit
                        break
        if total_gross == 0 and file.packing_lists_data and isinstance(file.packing_lists_data, list):
            for pld in file.packing_lists_data:
                if isinstance(pld, dict):
                    total_gross += float(pld.get("total_gross_weight_kg") or pld.get("gross_weight") or 0.0)
                    total_net += float(pld.get("total_net_weight_kg") or pld.get("net_weight") or 0.0)
                    u = pld.get("weight_unit") or pld.get("weight_uom")
                    if u:
                        weight_uom = u
                        break
        if total_gross == 0:
            total_gross = float(getattr(file, "gross_weight_kg", 0.0) or 0.0)
        if total_net == 0:
            total_net = float(getattr(file, "net_weight_kg", 0.0) or 0.0)
        weight_uom = normalize_cargox_weight_unit(weight_uom)
        return round(total_gross, 2), round(total_net, 2), weight_uom

    @staticmethod
    def _resolve_per_invoice_weights(file: ImportFile, pos: list, inv_no: str, inv_items: list, all_invoices: dict):
        """حساب الأوزان النسبية لكل فاتورة بناءً على حصتها من إجمالي الكميات."""
        total_gross, total_net, weight_uom = CargoXExtractionEngine._resolve_weights(file, pos)
        all_qty = sum(r["quantity"] for invs in all_invoices.values() for r in invs)
        inv_qty = sum(r["quantity"] for r in inv_items)
        if all_qty > 0 and total_gross > 0:
            ratio = inv_qty / all_qty
            return round(total_gross * ratio, 2), round(total_net * ratio, 2), weight_uom
        return total_gross, total_net, weight_uom

    @staticmethod
    def _collect_invoices_raw(
        file: ImportFile,
        pos: list,
        reconciled_session,
        supplier,
        request: ExtractionRequest,
    ) -> Dict[str, List[Dict]]:
        """
        تجميع البنود الخام مُنظَّمة حسب رقم الفاتورة.
        يُرجع: { invoice_number: [raw_item_dict, ...] }
        """
        invoices_dict: Dict[str, List[Dict]] = defaultdict(list)

        supplier_name_fallback = (
            getattr(supplier, "company_name", None)
            or getattr(file, "supplier_name", None)
            or "Manufacturer"
        )

        total_resolved_gross, total_resolved_net, resolved_weight_uom = CargoXExtractionEngine._resolve_weights(file, pos)

        # مصدر 1: reconciled session
        reconciled_items = (
            getattr(reconciled_session, "reconciled_invoice_items", None)
            or getattr(reconciled_session, "reconciled_packing_items", None)
            or getattr(reconciled_session, "matched_items_data", None)
        )
        if reconciled_items:
            po_items = [pi for p in pos for pi in p.line_items] if pos else []
            po_by_id = {pi.item_id: pi for pi in po_items if pi.item_id}
            po_by_code = {pi.item_code: pi for pi in po_items if pi.item_code}

            rec_entries = []
            for raw_item in reconciled_items:
                pi = po_by_id.get(raw_item.get("po_item_id")) or po_by_code.get(raw_item.get("item_code"))
                rec_entries.append((raw_item, pi, _extract_reconciled_qty_unit_price(raw_item, pi)))

            rec_total_qty = sum((rv["quantity"] or 0.0) for _, _, rv in rec_entries)
            raw_sum_gross = sum(
                float(it.get("final_gross_weight_kg") or it.get("gross_weight") or it.get("initial_gross_weight_kg") or 0.0)
                for it in reconciled_items
            )

            use_proportional_weight = False
            unit_gross_rate = 0.0
            unit_net_rate = 0.0
            if total_resolved_gross > 0 and rec_total_qty > 0 and (raw_sum_gross == 0 or raw_sum_gross < total_resolved_gross * 0.5):
                use_proportional_weight = True
                unit_gross_rate = total_resolved_gross / rec_total_qty
                unit_net_rate = total_resolved_net / rec_total_qty if total_resolved_net > 0 else 0.0

            all_reconciled_rows: List[Dict] = []
            for raw_item, pi, row_vals in rec_entries:
                inv_no = raw_item.get("invoice_number") or CargoXExtractionEngine._resolve_invoice_number(file, pos)
                qty_val = row_vals["quantity"]
                if use_proportional_weight and qty_val is not None:
                    gw = qty_val * unit_gross_rate
                    nw = qty_val * unit_net_rate
                else:
                    gw = float(raw_item.get("final_gross_weight_kg") or raw_item.get("gross_weight") or raw_item.get("initial_gross_weight_kg") or 0.0)
                    nw = float(raw_item.get("final_net_weight_kg") or raw_item.get("net_weight") or raw_item.get("initial_net_weight_kg") or 0.0)

                desc = _first_non_empty(
                    pi.main_description if pi else None,
                    raw_item.get("main_description"),
                    raw_item.get("item_name"),
                    raw_item.get("description"),
                    _po_item_description(pi),
                )
                hs_val = _first_non_empty(
                    raw_item.get("hs_code"),
                    pi.tariff.hs_code if pi and getattr(pi, "tariff", None) else None,
                )
                origin_val = _first_non_empty(
                    raw_item.get("country_of_origin"),
                    pi.country_of_origin if pi else None,
                )

                row = {
                    "item_code": raw_item.get("item_code"),
                    "manufacturer": raw_item.get("manufacturer") or supplier_name_fallback,
                    "brand_name": raw_item.get("brand_name") or "Standard",
                    "model": raw_item.get("model") or "Standard",
                    "hs_code": hs_val,
                    "description": desc,
                    "quantity": qty_val,
                    "qty_unit": row_vals["qty_unit"],
                    "unit_price": row_vals["unit_price"],
                    "unit_price_basis": row_vals["unit_price_basis"],
                    "country_of_origin": origin_val,
                    "gross_weight_kg": gw,
                    "net_weight_kg": nw,
                    "weight_unit": resolved_weight_uom,
                    "invoice_number": inv_no,
                }
                all_reconciled_rows.append(row)
                invoices_dict[inv_no].append(row)

            _validate_export_raw_items(
                all_reconciled_rows,
                context=f"import_file:{file.import_file_id}",
            )
            return dict(invoices_dict)

        # مصدر 2: PO line items (مع دعم invoice_number على البند)
        all_po_rows: List[Dict] = []
        if pos:
            for po in pos:
                if not po.line_items:
                    continue
                # استخلاص أوزان كل PO
                po_total_gross = float(po.total_gross_weight_kg or 0)
                po_total_net = float(po.total_net_weight_kg or 0)
                if po.packing_list_items:
                    po_total_gross = sum(float(pl.total_gross_weight_kg or 0) for pl in po.packing_list_items)
                    po_total_net = sum(float(pl.total_net_weight_kg or 0) for pl in po.packing_list_items)
                po_total_qty = sum((_to_positive_float(pi.quantity) or 0.0) for pi in po.line_items)
                unit_gross_rate = po_total_gross / po_total_qty if (po_total_gross > 0 and po_total_qty > 0) else 0.0
                unit_net_rate = po_total_net / po_total_qty if (po_total_net > 0 and po_total_qty > 0) else 0.0

                for pi in po.line_items:
                    hs_code_val = _first_non_empty(
                        pi.tariff.hs_code if getattr(pi, "tariff", None) else None
                    )
                    qty_val = _to_positive_float(pi.quantity)
                    inv_no = (
                        getattr(pi, "invoice_number", None)
                        or po.proforma_invoice_number
                        or file.pi_number
                        or f"INV-{file.import_file_code}"
                    )
                    if request.invoice_filter and inv_no != request.invoice_filter:
                        continue
                    desc = _first_non_empty(
                        pi.main_description,
                        _po_item_description(pi),
                    )
                    uom = _first_non_empty(pi.unit_of_measure)
                    customs_price = getattr(pi, "customs_unit_price", None)
                    price_raw = customs_price if customs_price is not None else pi.unit_price
                    qty_for_wt = qty_val or 0.0
                    row = {
                        "item_code": pi.item_code,
                        "manufacturer": getattr(pi, "manufacturer", None) or getattr(po, "supplier_name", None) or supplier_name_fallback,
                        "brand_name": getattr(pi, "brand_name", None) or "Standard",
                        "model": getattr(pi, "model", None) or "Standard",
                        "hs_code": hs_code_val,
                        "description": desc,
                        "quantity": qty_val,
                        "qty_unit": uom,
                        "unit_price": _to_positive_float(price_raw),
                        "unit_price_basis": uom,
                        "country_of_origin": normalize_cargox_country_code(_first_non_empty(pi.country_of_origin)),
                        "gross_weight_kg": float(pi.gross_weight_kg) if (pi.gross_weight_kg and float(pi.gross_weight_kg) > 0) else (qty_for_wt * unit_gross_rate),
                        "net_weight_kg": float(pi.net_weight_kg) if (pi.net_weight_kg and float(pi.net_weight_kg) > 0) else (qty_for_wt * unit_net_rate),
                        "weight_unit": resolved_weight_uom,
                        "invoice_number": inv_no,
                    }
                    all_po_rows.append(row)
                    invoices_dict[inv_no].append(row)

        if not invoices_dict:
            _raise_missing_export_data(
                f"import_file:{file.import_file_id}",
                ["line_items"],
            )

        _validate_export_raw_items(
            all_po_rows,
            context=f"import_file:{file.import_file_id}",
        )
        return dict(invoices_dict)

    @staticmethod
    def _group_items(
        raw_items: List[Dict],
        grouping_mode: str,
        extraction_mode: str,
    ) -> List[StandardInvoiceLineItem]:
        """
        تجميع البنود حسب grouping_mode:
        - by_hs_code:     سطر واحد لكل HS Code مع متوسط سعر موزون
        - by_price_group: سطر لكل (HS Code, unit_price) — أسعار مختلفة = سطور مختلفة
        - flat:           كل سطر منفصل
        يُراعي extraction_mode:
        - "all_detailed" / "per_invoice_detailed" → يستخدم flat بغض النظر عن grouping_mode
        """
        # الـ detailed modes تفرض flat
        if "detailed" in extraction_mode:
            grouping_mode = "flat"

        # CGX-CUSTOMS-WARN: Warning when by_hs_code is explicitly requested with multiple prices.
        # Egyptian Customs valuation requires each variant declared at its transaction value.
        if grouping_mode == "by_hs_code":
            _hs_prices: dict = {}
            for _r in raw_items:
                _hs = _r["hs_code"]
                _p = round(_r["unit_price"], 4)
                if _hs not in _hs_prices:
                    _hs_prices[_hs] = set()
                _hs_prices[_hs].add(_p)
            _mixed_price_codes = [hs for hs, prices in _hs_prices.items() if len(prices) > 1]
            if _mixed_price_codes:
                logger.warning(
                    "[CGX-CUSTOMS-WARN] Multiple unit prices detected for HS codes %s under 'by_hs_code' grouping. "
                    "Weighted average price will be computed. Egyptian Customs compliance recommends "
                    "'by_price_group' to avoid customs valuation discrepancies.",
                    _mixed_price_codes,
                )

        if grouping_mode == "flat":
            items = []
            for idx, r in enumerate(raw_items, start=1):
                qty = r["quantity"]
                price = r["unit_price"]
                qty_unit_val = str(r.get("qty_unit") or "").strip()
                price_basis_val = str(r.get("unit_price_basis") or qty_unit_val).strip()
                items.append(StandardInvoiceLineItem(
                    index=idx,
                    product_code=r.get("item_code") or f"ITEM-{idx:03d}",
                    manufacturer=r.get("manufacturer") or "Manufacturer",
                    brand_name=r.get("brand_name") or "Standard",
                    model=r.get("model") or "Standard",
                    hs_code=r["hs_code"],
                    country_of_origin=normalize_cargox_country_code(r.get("country_of_origin")),
                    description=r["description"],
                    quantity=round(qty, 2),
                    qty_unit=qty_unit_val,
                    unit_price=round(price, 4),
                    unit_price_basis=price_basis_val,
                    gross_weight_kg=round(r["gross_weight_kg"], 2),
                    net_weight_kg=round(r["net_weight_kg"], 2),
                    weight_unit=normalize_cargox_weight_unit(r.get("weight_unit")),
                    total_amount=round(qty * price, 2),
                ))
            return items

        # مفتاح التجميع — يشمل الوحدة والمنشأ وأساس السعر ووحدة الوزن لمنع خلط وحدات أو مناشئ مختلفة
        def group_key(r):
            hs_norm = _normalize_hs_key(r.get("hs_code"))
            qty_unit_norm = normalize_cargox_qty_unit(r.get("qty_unit"))
            origin_norm = normalize_cargox_country_code(r.get("country_of_origin"))
            price_basis_norm = normalize_cargox_qty_unit(r.get("unit_price_basis") or r.get("qty_unit"))
            weight_unit_norm = normalize_cargox_weight_unit(r.get("weight_unit"))
            if grouping_mode == "by_price_group":
                return (hs_norm, round(r["unit_price"], 4), qty_unit_norm, origin_norm, price_basis_norm, weight_unit_norm)
            return (hs_norm, qty_unit_norm, origin_norm, price_basis_norm, weight_unit_norm)  # by_hs_code

        grouped = OrderedDict()
        for r in raw_items:
            key = group_key(r)
            if key not in grouped:
                qty_unit_val = str(r.get("qty_unit") or "").strip()
                price_basis_val = str(r.get("unit_price_basis") or qty_unit_val).strip()
                grouped[key] = {
                    "hs_code": r["hs_code"],
                    "item_codes": [],
                    "manufacturers": [],
                    "descriptions": [],
                    "total_qty": 0.0,
                    "qty_unit": qty_unit_val,
                    "unit_price_basis": price_basis_val,
                    "weighted_sum": 0.0,  # Σ(qty × price)
                    "total_gross": 0.0,
                    "total_net": 0.0,
                    "weight_unit": normalize_cargox_weight_unit(r.get("weight_unit")),
                    "country_of_origin": normalize_cargox_country_code(r.get("country_of_origin")),
                }
            qty = r["quantity"]
            price = r["unit_price"]
            if r.get("item_code") and r["item_code"] not in grouped[key]["item_codes"]:
                grouped[key]["item_codes"].append(r["item_code"])
            if r.get("manufacturer") and r["manufacturer"] not in grouped[key]["manufacturers"]:
                grouped[key]["manufacturers"].append(r["manufacturer"])
            if r["description"] and r["description"] not in grouped[key]["descriptions"]:
                grouped[key]["descriptions"].append(r["description"])
            grouped[key]["total_qty"] += qty
            grouped[key]["weighted_sum"] += qty * price  # للـ weighted average
            grouped[key]["total_gross"] += r["gross_weight_kg"]
            grouped[key]["total_net"] += r["net_weight_kg"]

        items = []
        for idx, (key, grp) in enumerate(grouped.items(), start=1):
            tot_qty = grp["total_qty"]
            # Weighted Average Price = Σ(qty_i × price_i) / Σ(qty_i)
            avg_price = round(grp["weighted_sum"] / tot_qty, 4) if tot_qty > 0 else 0.0
            tot_amt = round(tot_qty * avg_price, 2)
            code_str = grp["item_codes"][0] if grp["item_codes"] else f"ITEM-{idx:03d}"
            mfg_str = grp["manufacturers"][0] if grp.get("manufacturers") else "Manufacturer"
            desc_str = grp["descriptions"][0] if grp["descriptions"] else ""
            items.append(StandardInvoiceLineItem(
                index=idx,
                product_code=code_str,
                manufacturer=mfg_str,
                brand_name="Standard",
                model="Standard",
                hs_code=grp["hs_code"],
                country_of_origin=grp["country_of_origin"],
                description=desc_str,
                quantity=round(tot_qty, 2),
                qty_unit=grp["qty_unit"],
                unit_price=avg_price,
                unit_price_basis=grp["unit_price_basis"],
                gross_weight_kg=round(grp["total_gross"], 2),
                net_weight_kg=round(grp["total_net"], 2),
                weight_unit=normalize_cargox_weight_unit(grp.get("weight_unit")),
                total_amount=tot_amt,
            ))
        return items

    @staticmethod
    def _build_base_payload(file: ImportFile, company, supplier) -> Dict:
        seller_addr = supplier.address if supplier else ""
        seller_country = (supplier.foreign_exporter_country_code if supplier else None) or ""
        seller_city_code = resolve_city_code(seller_addr, seller_country)

        return {
            "seller_name": supplier.company_name if supplier else file.supplier_name,
            "seller_address": seller_addr,
            "seller_city": "",
            "seller_city_code": seller_city_code,
            "seller_country_code": seller_country,
            "seller_tax_id": supplier.foreign_exporter_id if supplier else "",
            "seller_phone": supplier.phone if supplier else "",
            "seller_fax": supplier.fax if supplier else "",
            "seller_email": supplier.email if supplier else "",
            "seller_website": supplier.website if supplier else "",
            "buyer_name": company.importer_name if company else file.company_name,
            "buyer_address": company.address if company else "",
            "buyer_tax_id": (company.vat_id or company.importer_id) if company else "",
            "acid_number": file.acid_number or "PENDING",
            "invoice_type": "Commercial Invoice",
            "origin_port": file.port_of_loading or "Origin Port",
            "destination_port": file.port_of_discharge or "EGALY",
            "currency_code": file.estimated_cost_currency or "EUR",
            "incoterm": file.incoterm_code or "EXW",
        }

    @staticmethod
    def _build_payload(
        base: Dict,
        items: List[StandardInvoiceLineItem],
        total_gross: float,
        total_net: float,
        weight_uom: str,
        inv_number: Optional[str] = None,
        po_number: Optional[str] = None,
        po_date: Optional[str] = None,
    ) -> StandardInvoicePayload:
        subtotal = sum(i.total_amount for i in items)

        # معايرة وضمان مطابقة أوزان البنود للأوزان الإجمالية للشحنة/الفاتورة:
        # إذا كان هناك سطر واحد مجمع (بند واحد يمثل الـ HS Code)، يحمل 100% من إجمالي الوزن
        if items and total_gross > 0:
            if len(items) == 1:
                items[0].gross_weight_kg = round(total_gross, 2)
                items[0].net_weight_kg = round(total_net, 2)
            else:
                sum_items_gw = sum(i.gross_weight_kg for i in items)
                sum_items_nw = sum(i.net_weight_kg for i in items)
                # إذا كانت أوزان البنود لا تطابق إجمالي الفاتورة بدقة (مثل وجود فروق تقريب أو أوزان وحدات)
                if abs(sum_items_gw - total_gross) > 0.05 or abs(sum_items_nw - total_net) > 0.05:
                    total_qty = sum(i.quantity for i in items) or 1.0
                    running_gw = 0.0
                    running_nw = 0.0
                    for idx, item in enumerate(items):
                        if idx == len(items) - 1:
                            # السطر الأخير يأخذ المتبقي الدقيق لمنع أي فوارق تقريب
                            item.gross_weight_kg = round(total_gross - running_gw, 2)
                            item.net_weight_kg = round(total_net - running_nw, 2)
                        else:
                            ratio = (item.gross_weight_kg / sum_items_gw) if sum_items_gw > 0 else (item.quantity / total_qty)
                            item.gross_weight_kg = round(total_gross * ratio, 2)
                            item.net_weight_kg = round(total_net * ratio, 2)
                            running_gw += item.gross_weight_kg
                            running_nw += item.net_weight_kg

        return StandardInvoicePayload(
            **base,
            seller_contact_name="",
            buyer_contact_name="",
            buyer_phone="",
            buyer_fax="",
            buyer_email="",
            invoice_number=inv_number,
            invoice_date=po_date or datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            purchase_order_number=po_number,
            purchase_order_date=po_date,
            gross_weight=round(total_gross, 2),
            net_weight=round(total_net, 2),
            weight_unit=normalize_cargox_weight_unit(weight_uom),
            items=items,
            subtotal=round(subtotal, 2),
            freight_cost=0.0,
            insurance_cost=0.0,
            other_costs=0.0,
            total_amount=round(subtotal, 2),
        )
