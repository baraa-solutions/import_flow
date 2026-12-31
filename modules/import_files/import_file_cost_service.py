"""
Import File Cost, Landed Cost & Financial Aggregation Service (ملفات الاستيراد - خدمات التكاليف والمصروفات).

Handles:
- Master report generation with multi-currency estimated cost aggregation
- Landed cost summaries, customs duty references, and logistics itemization
- File export rows construction (Excel, CSV, PDF) with language separation
"""

import logging
from typing import Any, Dict, List, Optional
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

from modules.import_files.schemas import (
    ImportFileResponse,
    ImportMasterReportSummary,
)
from modules.import_files.model import ImportFile
import modules.import_files.repository as repo


STATUS_TRANSLATIONS = {
    "Open": {"ar": "مفتوح", "en": "Open"},
    "In Progress": {"ar": "قيد التنفيذ", "en": "In Progress"},
    "Closed": {"ar": "مغلق", "en": "Closed"},
    "Archived": {"ar": "مؤرشف", "en": "Archived"},
    "On Hold": {"ar": "معلق", "en": "On Hold"},
}

STAGE_TRANSLATIONS = {
    "Bank Form 4": {"ar": "نموذج 4 البنكي", "en": "Bank Form 4"},
    "Cargo Tracking": {"ar": "تتبع الشحنة", "en": "Cargo Tracking"},
    "Customs Clearance": {"ar": "التخليص الجمركي", "en": "Customs Clearance"},
    "Warehouse Receiving": {"ar": "الاستلام المخزني", "en": "Warehouse Receiving"},
    "File Closure": {"ar": "إغلاق الملف", "en": "File Closure"},
    "Draft Documents": {"ar": "مراجعة المسودات", "en": "Draft Documents"},
    "Freight RFQ": {"ar": "عروض أسعار الشحن", "en": "Freight RFQ"},
}


def generate_master_report_service(
    db: Session,
    company_id: Optional[int] = None,
    supplier_id: Optional[int] = None,
    status: Optional[str] = None,
    owner: Optional[str] = None,
    search: Optional[str] = None,
) -> ImportMasterReportSummary:
    """Generates master report summary across all import files with currency-specific aggregations."""
    files = repo.get_all_import_files(
        db,
        include_inactive=False,
        search=search,
        company_id=company_id,
        supplier_id=supplier_id,
        status=status,
        owner=owner,
    )

    open_files = [f for f in files if f.status == "Open"]
    in_prog = [f for f in files if f.status == "In Progress"]
    closed_files = [f for f in files if f.status in ("Closed", "Archived")]
    estimated_cost_by_currency: Dict[str, float] = {}
    for f in files:
        cost = float(f.estimated_cost or 0.0)
        curr = (f.estimated_cost_currency or "").strip().upper()
        if not curr:
            curr = "UNKNOWN"
        estimated_cost_by_currency[curr] = round(
            estimated_cost_by_currency.get(curr, 0.0) + cost, 2
        )

    if len(estimated_cost_by_currency) == 1:
        total_estimated_cost = round(next(iter(estimated_cost_by_currency.values())), 2)
    elif len(estimated_cost_by_currency) == 0:
        total_estimated_cost = 0.0
    else:
        total_estimated_cost = None

    file_responses = [ImportFileResponse.model_validate(f) for f in files]

    return ImportMasterReportSummary(
        total_import_files=len(files),
        open_files_count=len(open_files),
        in_progress_count=len(in_prog),
        closed_files_count=len(closed_files),
        total_estimated_cost=total_estimated_cost,
        estimated_cost_by_currency=estimated_cost_by_currency,
        files=file_responses,
    )


def get_landed_cost_summary_service(
    db: Session,
    import_file_id: int,
) -> Dict[str, Any]:
    """
    Cost itemization, landed cost summaries, customs duty references, and financial aggregation
    for an individual import file.
    """
    import_file = repo.get_import_file_by_id(db, import_file_id)
    if not import_file:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"ملف الاستيراد '{import_file_id}' غير موجود.",
        )

    from decimal import Decimal
    from modules.financial_settlement.commercial_value import invoice_value

    invoices = import_file.invoices_data or []
    invoice_totals_dec: Dict[str, Decimal] = {}
    for inv in invoices:
        if not isinstance(inv, dict):
            continue
        amt = invoice_value(inv).goods
        raw_curr = inv.get("currency")
        curr = str(raw_curr).strip().upper() if raw_curr and str(raw_curr).strip() else "UNKNOWN"
        invoice_totals_dec[curr] = invoice_totals_dec.get(curr, Decimal("0")) + amt
    invoice_totals_by_currency: Dict[str, float] = {
        curr: round(float(total), 2) for curr, total in invoice_totals_dec.items()
    }

    return {
        "import_file_id": import_file.import_file_id,
        "import_file_code": import_file.import_file_code,
        "custom_file_number": import_file.custom_file_number,
        "estimated_cost": float(import_file.estimated_cost or 0.0),
        "estimated_cost_currency": import_file.estimated_cost_currency,
        "invoices_count": len(invoices),
        "invoice_totals_by_currency": invoice_totals_by_currency,
        "customs_duty": {
            "paid_amount_egp": float(import_file.customs_duty_paid_amount or 0.0),
            "receipt_no": import_file.customs_duty_receipt_no,
            "sadad_no": import_file.customs_duty_sadad_no,
            "payment_date": import_file.customs_duty_payment_date,
            "payment_status": import_file.customs_duty_payment_status or "PENDING",
        },
        "clearance_expenses_egp": float(import_file.total_clearance_expenses_egp or 0.0),
        "clearance_invoices_status": import_file.clearance_invoices_status,
        "inland_transport": {
            "cost_egp": float(import_file.inland_transport_cost_egp or 0.0),
            "status": import_file.inland_transport_status,
            "carrier_name": import_file.inland_carrier_name,
            "booking_no": import_file.inland_transport_booking_no,
        },
        "financial_settlement": {
            "status": import_file.financial_settlement_status,
            "date": import_file.financial_settlement_date,
            "invoices_count": import_file.financial_settlement_invoices_count or 0,
            "total_settled_egp": float(import_file.financial_settlement_total_egp or 0.0),
            "actual_landed_cost_total_egp": float(import_file.actual_landed_cost_total_egp or 0.0),
            "actual_landed_cost_markup_factor": (
                float(import_file.actual_landed_cost_markup_factor)
                if import_file.actual_landed_cost_markup_factor is not None
                else None
            ),
            "actual_landed_cost_variance_egp": float(import_file.actual_landed_cost_variance_egp or 0.0),
            "actual_landed_cost_variance_pct": float(import_file.actual_landed_cost_variance_pct or 0.0),
        },
    }


def build_export_rows(files: List[Any], format: str = "excel", lang: str = "ar") -> List[List[Any]]:
    """Build tabular export rows for import files in Excel, CSV, or PDF format with None-safe formatting and language separation."""
    rows = []
    if format == "pdf":
        for f in files:
            file_ref = f.custom_file_number or f.import_file_code
            po_pi = f"{f.po_number or '-'}\n{f.pi_number or '-'}"
            progress = f"{(f.progress_percent or 0):.0f}%"
            st = STATUS_TRANSLATIONS.get(f.status, {}).get(lang, f.status)
            stage = STAGE_TRANSLATIONS.get(f.current_stage, {}).get(lang, f.current_stage)
            mode_inco = f"{f.shipment_mode} ({f.incoterm_code})" if f.incoterm_code else f.shipment_mode
            rows.append([
                file_ref,
                f.company_name,
                f.supplier_name,
                po_pi,
                mode_inco,
                stage,
                progress,
                st,
            ])
    else:
        for f in files:
            progress = f"{(f.progress_percent or 0):.0f}%"
            st = STATUS_TRANSLATIONS.get(f.status, {}).get(lang, f.status)
            stage = STAGE_TRANSLATIONS.get(f.current_stage, {}).get(lang, f.current_stage)
            rows.append([
                f.import_file_code,
                f.custom_file_number or '',
                f.company_name,
                f.supplier_name,
                f.po_number or '',
                f.pi_number or '',
                f.shipment_mode,
                f.incoterm_code,
                f.priority,
                stage,
                progress,
                f.next_action or '',
                f.owner or '',
                st,
                f.estimated_cost,
                f.estimated_cost_currency,
                f.port_of_loading or '',
                f.port_of_discharge or '',
                f.acid_number or '',
                f.form4_no or '',
                f.form46_no or '',
            ])
    return rows


# ==============================================================================
# AXIS 4: 8/9 MODALITIES DYNAMIC FREIGHT & BUDGET VARIANCE ENGINE
# ==============================================================================

MODALITY_SEA_FCL = "SEA_FCL"
MODALITY_SEA_LCL_COMMERCIAL = "SEA_LCL_COMMERCIAL"
MODALITY_SEA_LCL_EXEMPT = "SEA_LCL_EXEMPT"
MODALITY_AIR_COMMERCIAL = "AIR_COMMERCIAL"
MODALITY_AIR_EXEMPT = "AIR_EXEMPT"
MODALITY_COURIER_COMMERCIAL = "COURIER_COMMERCIAL"
MODALITY_COURIER_EXEMPT = "COURIER_EXEMPT"
MODALITY_SEA_BULK = "SEA_BULK"
MODALITY_LAND_ROAD = "LAND_ROAD"

IATA_AIR_DIVISOR = 6000.0
COURIER_DIVISOR = 5000.0

DEFAULT_CONTAINER_RATE_USD = 2200.0
DEFAULT_LCL_RATE_PER_CBM_USD = 85.0
DEFAULT_CFS_STRIPPING_FEE_EGP = 4500.0
DEFAULT_AIR_RATE_PER_KG_USD = 4.5
DEFAULT_AIRPORT_HANDLING_FEE_EGP = 2500.0
DEFAULT_AIRPORT_XRAY_FEE_EGP = 1200.0
DEFAULT_COURIER_RATE_PER_KG_USD = 9.0
DEFAULT_BULK_RATE_PER_TON_USD = 35.0
DEFAULT_LAND_TRUCK_RATE_EGP = 18000.0


def normalize_modality(
    mode: Optional[str],
    sub_mode: Optional[str] = None,
    acid_requirement: Optional[str] = None,
) -> str:
    """Normalizes raw shipment mode into one of the canonical 8/9 Modalities."""
    m = (mode or "").strip().upper()
    sub = (sub_mode or "").strip().upper()
    combined = f"{m} {sub}".strip()
    acid = (acid_requirement or "").strip().upper()
    is_exempt = "EXEMPT" in acid or "EXEMPT" in sub or "معفى" in combined

    if "BULK" in combined or "صب" in combined:
        return MODALITY_SEA_BULK
    if "COURIER" in combined or "EXPRESS" in combined or "بريد" in combined:
        return MODALITY_COURIER_EXEMPT if is_exempt else MODALITY_COURIER_COMMERCIAL
    if "AIR" in combined or "طيران" in combined or "جوي" in combined:
        return MODALITY_AIR_EXEMPT if is_exempt else MODALITY_AIR_COMMERCIAL
    if "LCL" in combined or "مشترك" in combined or "فرز" in combined:
        return MODALITY_SEA_LCL_EXEMPT if is_exempt else MODALITY_SEA_LCL_COMMERCIAL
    if "LAND" in combined or "ROAD" in combined or "TRUCK" in combined or "بري" in combined:
        return MODALITY_LAND_ROAD
    return MODALITY_SEA_FCL


def calculate_modality_freight_cost(
    modality: str,
    *,
    container_count: float = 1.0,
    container_rate: float = DEFAULT_CONTAINER_RATE_USD,
    total_cbm: float = 0.0,
    rate_per_cbm: float = DEFAULT_LCL_RATE_PER_CBM_USD,
    cfs_stripping_fee: float = DEFAULT_CFS_STRIPPING_FEE_EGP,
    chargeable_weight_kg: float = 0.0,
    gross_weight_kg: float = 0.0,
    chargeable_divisor: float = IATA_AIR_DIVISOR,
    rate_per_kg: float = DEFAULT_AIR_RATE_PER_KG_USD,
    airport_handling_fee: float = DEFAULT_AIRPORT_HANDLING_FEE_EGP,
    xray_fee: float = DEFAULT_AIRPORT_XRAY_FEE_EGP,
    metric_tonnage: float = 0.0,
    rate_per_ton: float = DEFAULT_BULK_RATE_PER_TON_USD,
    truck_count: float = 1.0,
    truck_flat_rate: float = DEFAULT_LAND_TRUCK_RATE_EGP,
) -> Dict[str, Any]:
    """Pure calculation helper for the 8/9 Modalities freight cost and fees."""
    norm_mode = normalize_modality(modality)
    c_count = max(1.0, float(container_count or 1.0))
    t_cbm = max(0.0, float(total_cbm or 0.0))
    g_weight = max(0.0, float(gross_weight_kg or 0.0))

    if norm_mode == MODALITY_SEA_FCL:
        if container_rate <= 0:
            logger.warning(f"container_rate is {container_rate} <= 0; falling back to DEFAULT_CONTAINER_RATE_USD ({DEFAULT_CONTAINER_RATE_USD})")
            c_rate = DEFAULT_CONTAINER_RATE_USD
        else:
            c_rate = container_rate
        total_fx = round(c_count * c_rate, 2)
        return {
            "modality": norm_mode,
            "currency": "USD",
            "freight_cost_fx": total_fx,
            "freight_cost_egp_local_fees": 0.0,
            "container_count": c_count,
            "container_rate": c_rate,
            "formula": f"Container count ({c_count:.0f}) * container freight rate (${c_rate:,.2f})",
        }

    if norm_mode in (MODALITY_SEA_LCL_COMMERCIAL, MODALITY_SEA_LCL_EXEMPT):
        cbm_rate = rate_per_cbm if rate_per_cbm > 0 else DEFAULT_LCL_RATE_PER_CBM_USD
        eff_cbm = max(1.0, t_cbm)
        ocean_freight_fx = round(eff_cbm * cbm_rate, 2)
        stripping_egp = cfs_stripping_fee if cfs_stripping_fee > 0 else DEFAULT_CFS_STRIPPING_FEE_EGP
        return {
            "modality": norm_mode,
            "currency": "USD",
            "freight_cost_fx": ocean_freight_fx,
            "freight_cost_egp_local_fees": stripping_egp,
            "total_cbm": eff_cbm,
            "rate_per_cbm": cbm_rate,
            "cfs_stripping_fee": stripping_egp,
            "formula": f"Total CBM ({eff_cbm:.2f}) * rate_per_cbm (${cbm_rate:,.2f}) + cfs_stripping_fee ({stripping_egp:,.2f} EGP)",
        }

    if norm_mode in (MODALITY_AIR_COMMERCIAL, MODALITY_AIR_EXEMPT, MODALITY_COURIER_COMMERCIAL, MODALITY_COURIER_EXEMPT):
        is_courier = "COURIER" in norm_mode
        divisor = COURIER_DIVISOR if is_courier else IATA_AIR_DIVISOR
        vol_weight = round((t_cbm * 1_000_000.0) / divisor, 2) if t_cbm > 0 else 0.0
        chg_weight = round(chargeable_weight_kg, 2) if chargeable_weight_kg > 0 else round(max(g_weight, vol_weight, 1.0), 2)
        kg_rate = rate_per_kg if rate_per_kg > 0 else (DEFAULT_COURIER_RATE_PER_KG_USD if is_courier else DEFAULT_AIR_RATE_PER_KG_USD)
        air_freight_fx = round(chg_weight * kg_rate, 2)
        handling_egp = airport_handling_fee if airport_handling_fee > 0 else DEFAULT_AIRPORT_HANDLING_FEE_EGP
        xray_egp = xray_fee if xray_fee > 0 else DEFAULT_AIRPORT_XRAY_FEE_EGP
        return {
            "modality": norm_mode,
            "currency": "USD",
            "freight_cost_fx": air_freight_fx,
            "freight_cost_egp_local_fees": round(handling_egp + xray_egp, 2),
            "chargeable_weight_kg": chg_weight,
            "rate_per_kg": kg_rate,
            "airport_handling_fee": handling_egp,
            "xray_fee": xray_egp,
            "formula": f"Chargeable Weight ({chg_weight:.2f} kg) * rate_per_kg (${kg_rate:,.2f}) + airport_handling ({handling_egp:,.2f} EGP) + xray ({xray_egp:,.2f} EGP)",
        }

    if norm_mode == MODALITY_SEA_BULK:
        ton_rate = rate_per_ton if rate_per_ton > 0 else DEFAULT_BULK_RATE_PER_TON_USD
        tonnage = metric_tonnage if metric_tonnage > 0 else (g_weight / 1000.0 if g_weight > 0 else 100.0)
        total_fx = round(tonnage * ton_rate, 2)
        return {
            "modality": norm_mode,
            "currency": "USD",
            "freight_cost_fx": total_fx,
            "freight_cost_egp_local_fees": 0.0,
            "metric_tonnage": tonnage,
            "rate_per_ton": ton_rate,
            "formula": f"Metric Tonnage ({tonnage:.2f} tons) * rate_per_ton (${ton_rate:,.2f})",
        }

    # LAND_ROAD
    tr_count = max(1.0, float(truck_count or 1.0))
    flat_rate = truck_flat_rate if truck_flat_rate > 0 else DEFAULT_LAND_TRUCK_RATE_EGP
    total_egp = round(tr_count * flat_rate, 2)
    return {
        "modality": norm_mode,
        "currency": "EGP",
        "freight_cost_fx": total_egp,
        "freight_cost_egp_local_fees": 0.0,
        "truck_count": tr_count,
        "truck_flat_rate": flat_rate,
        "formula": f"Truck count ({tr_count:.0f}) * truck flat rate ({flat_rate:,.2f} EGP)",
    }


def calculate_estimated_freight_by_modality_service(
    db: Session,
    import_file_id: int,
    *,
    allow_missing_fx: bool = False,
) -> Dict[str, Any]:
    """Calculates advisory estimated freight cost for an import file based on its modality and parameters."""
    import_file = repo.get_import_file_by_id(db, import_file_id)
    if not import_file:
        raise HTTPException(status_code=404, detail=f"ملف الاستيراد '{import_file_id}' غير موجود.")

    from modules.purchase_orders.model import PurchaseOrder
    from modules.freight_booking.model import ShipmentBooking

    pos = db.query(PurchaseOrder).filter(
        (PurchaseOrder.import_file_id == import_file_id) |
        (PurchaseOrder.po_id.in_(import_file.po_ids) if import_file.po_ids else False),
        PurchaseOrder.is_active == True,
    ).all()

    total_cbm = sum(float(po.total_cbm or 0.0) for po in pos)
    gross_wt = sum(float(po.total_gross_weight_kg or 0.0) for po in pos)

    if (total_cbm <= 0 or gross_wt <= 0) and import_file.packing_lists_data:
        for pl in (import_file.packing_lists_data or []):
            if isinstance(pl, dict):
                total_cbm += float(pl.get("cbm") or pl.get("total_cbm") or 0.0)
                gross_wt += float(pl.get("gross_weight_kg") or pl.get("total_gross_weight_kg") or 0.0)

    booking = db.query(ShipmentBooking).filter(
        ShipmentBooking.import_file_id == import_file_id,
        ShipmentBooking.is_active == True,
    ).order_by(ShipmentBooking.booking_id.desc()).first()

    container_count = 1.0
    stripping_fee = 0.0
    chargeable_wt = 0.0
    if booking:
        if booking.containers_data and isinstance(booking.containers_data, list):
            container_count = max(1.0, float(len(booking.containers_data)))
        if booking.stripping_fees_egp and float(booking.stripping_fees_egp) > 0:
            stripping_fee = float(booking.stripping_fees_egp)
        if booking.chargeable_weight_kg and float(booking.chargeable_weight_kg) > 0:
            chargeable_wt = float(booking.chargeable_weight_kg)

    calc = calculate_modality_freight_cost(
        import_file.shipment_mode,
        container_count=container_count,
        total_cbm=total_cbm,
        cfs_stripping_fee=stripping_fee,
        chargeable_weight_kg=chargeable_wt,
        gross_weight_kg=gross_wt,
    )

    from modules.financial_settlement.landed_cost_engine_service import SettlementFx

    curr = calc["currency"]
    rate_to_egp: Optional[float] = 1.0
    if curr != "EGP":
        fx = SettlementFx(db, "commercial")
        rate_to_egp = fx.rate_or_none(curr) if allow_missing_fx else fx.rate(curr)

    fx_amt = float(calc["freight_cost_fx"])
    local_fees_egp = float(calc["freight_cost_egp_local_fees"])
    tot_egp: Optional[float] = (
        round(fx_amt * rate_to_egp + local_fees_egp, 2) if rate_to_egp is not None else None
    )

    return {
        "import_file_id": import_file.import_file_id,
        "import_file_code": import_file.import_file_code,
        "modality": calc["modality"],
        "is_advisory": True,
        "freight_currency": curr,
        "estimated_freight_fx": fx_amt,
        "local_fees_egp": local_fees_egp,
        "exchange_rate": rate_to_egp,
        "estimated_freight_egp": tot_egp,
        "breakdown": calc,
        "formula": calc["formula"],
    }


def check_budget_variance_service(
    db: Session,
    import_file_id: int,
    budget_id: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Evaluates current dynamic costs against approved import budget thresholds (BP-013 / Axis 4).
    Checks invoice FOB, dynamic modality freight, customs duties, clearance/inland, and total budget variance.
    """
    from modules.financial_approval.model import ImportBudgetApproval
    from modules.financial_approval.budget_variance_service import (
        get_budget_prefill_service,
        get_variance_threshold_service,
    )

    query = db.query(ImportBudgetApproval).filter(
        ImportBudgetApproval.import_file_id == import_file_id,
        ImportBudgetApproval.is_active == True,
    )
    if budget_id:
        budget = query.filter(ImportBudgetApproval.budget_id == budget_id).first()
    else:
        budget = query.order_by(ImportBudgetApproval.budget_id.desc()).first()

    if not budget:
        raise HTTPException(
            status_code=404,
            detail=f"لا يوجد اعتماد ميزانية مسجل لملف الاستيراد '{import_file_id}'.",
        )

    prefill = get_budget_prefill_service(db, import_file_id)
    threshold = get_variance_threshold_service(db)

    components = [
        ("Invoice FOB", float(budget.invoice_amount_egp or 0.0), float(prefill.total_invoice_amount_egp or 0.0)),
        ("Freight", float(budget.freight_cost_egp or 0.0), float(prefill.estimated_freight_cost_egp or 0.0)),
        ("Customs Duties", float(budget.customs_duties_egp or 0.0), float(prefill.estimated_customs_duties_egp or 0.0)),
        ("Clearance & Inland", float(budget.clearance_inland_egp or 0.0), float(prefill.estimated_clearance_fees_egp or 0.0)),
    ]

    breakdown = []
    has_hard_block = False
    for label, approved_val, current_val in components:
        diff = round(current_val - approved_val, 2)
        pct = round((diff / approved_val * 100.0), 2) if approved_val > 0 else (100.0 if current_val > 0 else 0.0)
        is_hard = pct > threshold and diff >= 1.0
        if is_hard:
            has_hard_block = True
        breakdown.append({
            "component": label,
            "approved_egp": approved_val,
            "current_egp": current_val,
            "variance_egp": diff,
            "variance_pct": pct,
            "threshold_pct": threshold,
            "exceeds_threshold": is_hard,
        })

    approved_total = float(budget.total_budget_egp or 0.0)
    current_total = float(prefill.estimated_grand_total_egp or 0.0)
    total_diff = round(current_total - approved_total, 2)
    total_pct = round((total_diff / approved_total * 100.0), 2) if approved_total > 0 else 0.0
    total_hard = total_pct > threshold and total_diff >= 1.0
    if total_hard:
        has_hard_block = True

    overall_status = "HARD_BLOCK" if has_hard_block else ("OVER_BUDGET" if total_diff > 0 else "ON_BUDGET")

    return {
        "import_file_id": import_file_id,
        "budget_id": budget.budget_id,
        "budget_code": budget.budget_code,
        "budget_status": budget.budget_status,
        "threshold_percentage": threshold,
        "has_unresolved_variance": has_hard_block or budget.has_unresolved_variance,
        "is_hard_block": has_hard_block,
        "overall_status": overall_status,
        "approved_total_budget_egp": approved_total,
        "current_estimated_total_egp": current_total,
        "total_variance_egp": total_diff,
        "total_variance_pct": total_pct,
        "components_breakdown": breakdown,
    }
