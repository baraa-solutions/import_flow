from datetime import datetime, timezone, timedelta, date
import logging
import re
from typing import Any, Callable, List, Optional, Tuple, Union
from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from modules.freight_booking.model import ShipmentBooking, ShipmentEtaTrackingLog
from modules.import_files.model import ImportFile
from modules.freight_booking.schemas import (
    ShipmentBookingCreate,
    ShipmentBookingUpdate,
    ShipmentBookingConfirm,
    ShipmentDepartureConfirm,
    ShipmentEtaTrackingLogCreate,
    ConfirmAtaRequest,
    AirWeightCalculationRequest,
    AirWeightCalculationResponse,
)
import modules.freight_booking.repository as repo
import modules.freight_booking.validators as validators
from modules.common.errors import CodedHTTPException, best_effort
from modules.common.system_messages import msg, render_en
from modules.common.file_tracking import set_file_tracking
from modules.common.clock import cairo_today
from modules.common.validators import not_found

logger = logging.getLogger(__name__)

ETA_SOURCE_MANUAL = "MANUAL"
ETA_SOURCE_ESTIMATED = "ESTIMATED"
ETA_SOURCE_TRACKING = "TRACKING"


def _strip_tz(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if hasattr(dt, "tzinfo") and dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt

# Pending system tasks auto-closed by BK-01 confirmation / SH-01 departure: message codes first, title keywords
# only for tasks created before message codes existed.
BOOKING_TASK_MSG_CODES = frozenset({"DOC_TASK_FREIGHT_BOOKING"})
BOOKING_TASK_TITLE_KEYS = ("bk-01", "حجز", "freight booking")
DEPARTURE_TASK_MSG_CODES = frozenset()  # no coded SH-01 task exists yet
DEPARTURE_TASK_TITLE_KEYS = ("sh-01", "إبحار", "sailing", "departure", "بوليصة")


def calculate_transit_time_and_costs(booking: ShipmentBooking, db: Optional[Session] = None):
    # Multi-Leg Transshipment Routing
    if booking.routing_legs_data:
        legs = booking.routing_legs_data
        total_days = 0
        for leg in legs:
            t_days = leg.get("transit_days", 0) if isinstance(leg, dict) else getattr(leg, "transit_days", 0)
            d_days = leg.get("dwell_days", 0) if isinstance(leg, dict) else getattr(leg, "dwell_days", 0)
            total_days += int(t_days or 0) + int(d_days or 0)
        booking.total_transit_days = total_days
        booking.transit_time_days = total_days

        sorted_legs = sorted(legs, key=lambda x: x.get("leg_sequence", 0) if isinstance(x, dict) else getattr(x, "leg_sequence", 0))
        if sorted_legs:
            last_leg = sorted_legs[-1]
            last_eta = last_leg.get("planned_eta") if isinstance(last_leg, dict) else getattr(last_leg, "planned_eta", None)
            if last_eta:
                if isinstance(last_eta, str):
                    try:
                        last_eta = datetime.fromisoformat(last_eta.replace("Z", "+00:00"))
                    except Exception:
                        pass
                if hasattr(last_eta, "tzinfo") and last_eta.tzinfo:
                    last_eta = last_eta.replace(tzinfo=None)
                booking.eta = last_eta
                if not booking.eta_source:
                    booking.eta_source = ETA_SOURCE_MANUAL
            elif booking.eta is None and total_days > 0 and (booking.atd or booking.etd):
                sailing_comp = _strip_tz(booking.atd or booking.etd)
                if sailing_comp is not None:
                    booking.eta = sailing_comp + timedelta(days=total_days)
                    booking.eta_source = ETA_SOURCE_ESTIMATED

            first_leg = sorted_legs[0]
            first_etd = first_leg.get("planned_etd") if isinstance(first_leg, dict) else getattr(first_leg, "planned_etd", None)
            if first_etd and not booking.etd:
                if isinstance(first_etd, str):
                    try:
                        first_etd = datetime.fromisoformat(first_etd.replace("Z", "+00:00"))
                    except Exception:
                        pass
                if hasattr(first_etd, "tzinfo") and first_etd.tzinfo:
                    first_etd = first_etd.replace(tzinfo=None)
                booking.etd = first_etd

        # Egyptian site delivery formula: final POD ETA + 13 days
        wh_days = 13
        booking.expected_warehouse_days = 13
        if booking.eta:
            eta_comp = booking.eta.replace(tzinfo=None) if hasattr(booking.eta, "tzinfo") and booking.eta.tzinfo else booking.eta
            booking.expected_warehouse_arrival_date = eta_comp + timedelta(days=wh_days)
        elif booking.expected_warehouse_arrival_date is None and booking.etd:
            etd_comp = booking.etd.replace(tzinfo=None) if hasattr(booking.etd, "tzinfo") and booking.etd.tzinfo else booking.etd
            booking.expected_warehouse_arrival_date = etd_comp + timedelta(days=booking.transit_time_days + wh_days)
    else:
        configured_transit = (
            booking.transit_time_days
            if (booking.transit_time_days is not None and booking.transit_time_days > 0)
            else (booking.total_transit_days or 0)
        )
        sailing_dt = booking.atd or booking.etd
        eta_derived_from_atd = False

        # G-06: Derive ETA from sailing date (atd or etd) + transit_time_days when ETA is omitted
        if booking.eta is None and sailing_dt is not None and configured_transit > 0:
            sailing_comp = _strip_tz(sailing_dt)
            if sailing_comp is not None:
                booking.eta = sailing_comp + timedelta(days=int(configured_transit))
                booking.transit_time_days = int(configured_transit)
                booking.total_transit_days = int(configured_transit)
                if not booking.eta_source or booking.eta_source == ETA_SOURCE_MANUAL:
                    booking.eta_source = ETA_SOURCE_ESTIMATED
                eta_derived_from_atd = booking.atd is not None
        elif booking.etd and booking.eta:
            validators.validate_booking_dates(booking.etd, booking.eta)
            etd_comp = _strip_tz(booking.etd)
            eta_comp = _strip_tz(booking.eta)
            delta = eta_comp - etd_comp
            booking.transit_time_days = max(0, delta.days)
            booking.total_transit_days = booking.transit_time_days
            if not booking.eta_source:
                booking.eta_source = ETA_SOURCE_MANUAL
        elif booking.eta:
            booking.transit_time_days = int(configured_transit or 0)
            booking.total_transit_days = booking.transit_time_days
            if not booking.eta_source:
                booking.eta_source = ETA_SOURCE_MANUAL
        else:
            booking.transit_time_days = int(configured_transit or 0)
            booking.total_transit_days = booking.transit_time_days

        # Calculate departure delay days if actual departure (ATD) is recorded
        if booking.atd and booking.etd:
            delay = (booking.atd.date() - booking.etd.date()).days
            booking.departure_delay_days = max(0, delay)
        else:
            booking.departure_delay_days = 0

        # Calculate expected warehouse arrival date based on ETA + warehouse lead days
        wh_days = booking.expected_warehouse_days if booking.expected_warehouse_days is not None else 7
        if booking.eta:
            # Avoid double-counting departure delay only when ETA was actually derived from ATD + positive transit.
            has_positive_transit = (booking.transit_time_days or booking.total_transit_days or 0) > 0
            eta_includes_delay = eta_derived_from_atd or (
                booking.eta_source == ETA_SOURCE_ESTIMATED
                and booking.atd is not None
                and has_positive_transit
            )
            delay_adjustment = 0 if eta_includes_delay else (booking.departure_delay_days or 0)
            adjusted_eta = booking.eta + timedelta(days=delay_adjustment)
            booking.expected_warehouse_arrival_date = adjusted_eta + timedelta(days=wh_days)
        elif booking.expected_warehouse_arrival_date is None and booking.etd:
            booking.expected_warehouse_arrival_date = booking.etd + timedelta(days=booking.transit_time_days + wh_days)

    # Calculate container counts by type and total count
    counts_by_type: dict[str, float] = {}
    total_containers: float = 0.0
    if booking.containers_data:
        for item in booking.containers_data:
            qty = float(item.get("quantity", 1.0) if isinstance(item, dict) else getattr(item, "quantity", 1.0))
            c_type = item.get("container_type", "") if isinstance(item, dict) else getattr(item, "container_type", "")
            if c_type:
                c_key = str(c_type).strip().upper()
                counts_by_type[c_key] = counts_by_type.get(c_key, 0.0) + qty
            total_containers += qty

    # Calculate preliminary costs
    total_cost = 0.0
    total_storage_usd = 0.0
    total_insurance_usd = 0.0
    if booking.cost_charges_data:
        updated_charges = []
        for charge in booking.cost_charges_data:
            c_dict = dict(charge if isinstance(charge, dict) else charge.model_dump())
            unit = str(c_dict.get("unit", "Per Container")).strip()
            rate = float(c_dict.get("rate", 0.0))
            qty = float(c_dict.get("quantity", 1.0))
            container_type = c_dict.get("container_type")

            unit_lower = unit.lower()
            is_per_container = unit_lower in ("per container", "container") or "container" in unit_lower

            if is_per_container:
                if container_type:
                    c_type_key = str(container_type).strip().upper()
                    if c_type_key in counts_by_type:
                        calc_qty = counts_by_type[c_type_key]
                    else:
                        raise HTTPException(
                            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                            detail=f"نوع الحاوية {container_type} في بند {c_dict.get('charge_type', '')} غير موجود في توزيع الحاويات.",
                        )
                elif total_containers > 0:
                    if "40" in unit_lower and any("40" in k for k in counts_by_type):
                        calc_qty = sum(q for k, q in counts_by_type.items() if "40" in k)
                    elif "20" in unit_lower and any("20" in k for k in counts_by_type):
                        calc_qty = sum(q for k, q in counts_by_type.items() if "20" in k)
                    else:
                        calc_qty = total_containers
                else:
                    calc_qty = qty
            else:
                calc_qty = qty

            item_total = round(rate * calc_qty, 2)
            c_dict["quantity"] = calc_qty
            c_dict["total"] = item_total

            # Currency conversion to USD
            raw_currency = c_dict.get("currency") or "USD"
            ccy = str(raw_currency).strip().upper()
            c_dict["currency"] = ccy

            if ccy == "USD":
                fx_rate_to_usd = 1.0
                amount_usd = item_total
            else:
                conf_date = getattr(booking, "booking_confirmation_date", None)
                req_date = getattr(booking, "booking_request_date", None)
                if conf_date:
                    ref_date = conf_date.date() if hasattr(conf_date, "date") else conf_date
                elif req_date:
                    ref_date = req_date.date() if hasattr(req_date, "date") else req_date
                else:
                    ref_date = date.today()

                if db is not None:
                    from modules.currencies.repository import CurrencyRepository
                    from modules.currencies.service import CurrencyService

                    repo_c = CurrencyRepository(db)
                    curr_obj = repo_c.get_currency_by_code(ccy)
                    if not curr_obj or not getattr(curr_obj, "is_active", True):
                        raise HTTPException(
                            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                            detail=f"عملة البند غير معروفة: {ccy}",
                        )

                    curr_svc = CurrencyService(db)
                    rate_to_egp, _, _ = curr_svc._get_rate_to_egp(ccy, rate_type="commercial", as_of_date=ref_date)
                    usd_rate_to_egp, _, _ = curr_svc._get_rate_to_egp("USD", rate_type="commercial", as_of_date=ref_date)
                    if usd_rate_to_egp <= 0:
                        raise HTTPException(
                            status_code=status.HTTP_409_CONFLICT,
                            detail={
                                "code": "CURRENCY_RATE_MISSING",
                                "message": f"لا يوجد سعر صرف مسجل للعملة 'USD' بتاريخ {ref_date}.",
                                "currency": "USD",
                            },
                        )
                    fx_rate_to_usd = rate_to_egp / usd_rate_to_egp
                else:
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                        detail=f"يتطلب تحويل عملة البند {ccy} جلسة قاعدة بيانات صالحة.",
                    )

                amount_usd = round(item_total * fx_rate_to_usd, 2)

            # Charge category
            raw_cat = c_dict.get("charge_category")
            if raw_cat:
                cat_upper = str(raw_cat).strip().upper()
                c_dict["charge_category"] = (
                    cat_upper if cat_upper in validators.CHARGE_CATEGORIES
                    else validators.infer_charge_category(c_dict.get("charge_type", ""))
                )
            else:
                c_dict["charge_category"] = validators.infer_charge_category(c_dict.get("charge_type", ""))

            c_dict["fx_rate_to_usd"] = round(fx_rate_to_usd, 6)
            c_dict["amount_usd"] = amount_usd

            # ACC3-T02: Keep insurance and storage out of the booking freight total
            # to avoid double-counting in customs CIF valuation and financial landed-cost settlement.
            resolved_cat = c_dict["charge_category"]
            if resolved_cat not in ("INSURANCE", "STORAGE"):
                total_cost += amount_usd
            elif resolved_cat == "STORAGE":
                total_storage_usd += amount_usd
            elif resolved_cat == "INSURANCE":
                total_insurance_usd += amount_usd

            updated_charges.append(c_dict)

        booking.cost_charges_data = updated_charges

    booking.total_freight_cost_usd = round(total_cost, 2)

    # --- Cost Savings & Rate Variance Calculation Engine (BE45-T20) ---
    quot_data = dict(booking.quotation_details_data or {})
    scenario_item = None

    # Retrieve scenario item if linked and needed
    if db and booking.scenario_item_id:
        from modules.shipping_scenarios.model import ShippingScenarioItem
        scenario_item = db.query(ShippingScenarioItem).filter(ShippingScenarioItem.item_id == booking.scenario_item_id).first()

    conf_date = getattr(booking, "booking_confirmation_date", None)
    req_date = getattr(booking, "booking_request_date", None)
    if conf_date:
        ref_date = conf_date.date() if hasattr(conf_date, "date") else conf_date
    elif req_date:
        ref_date = req_date.date() if hasattr(req_date, "date") else req_date
    else:
        ref_date = date.today()

    def _convert_orig_to_usd(amt: float, cur: Optional[str]) -> float:
        if amt <= 0.0:
            return 0.0
        # Unknown currency or missing rate -> 0.0 (unknown), never the raw amount read as USD.
        if not cur or not cur.strip():
            return 0.0
        c = cur.strip().upper()
        if c == "USD":
            return round(amt, 2)
        if db is not None:
            from modules.financial_settlement.service import SettlementFx
            try:
                fx = SettlementFx(db, "commercial")
                rate_from = fx.rate(c, ref_date)
                rate_usd = fx.rate("USD", ref_date)
                return round(amt * (rate_from / rate_usd), 2)
            except Exception as exc:
                logger.exception(
                    "Failed converting freight quote amount %s %s to USD on %s for booking_id=%s: %s",
                    amt,
                    c,
                    ref_date,
                    getattr(booking, "booking_id", None),
                    exc,
                )
                raise
        return 0.0

    # Determine original quote amount
    orig_quote_total = float(quot_data.get("original_quote_total_usd") or 0.0)
    if orig_quote_total <= 0.0:
        if scenario_item:
            from modules.shipping_scenarios.service import scenario_item_totals
            _, frt_amt = scenario_item_totals(db, scenario_item, ref_date)
            sc_curr = (scenario_item.quotation_currency or "").upper().strip()
            if not sc_curr:
                orig_quote_total = 0.0
            elif sc_curr == "USD":
                orig_quote_total = frt_amt
            else:
                orig_quote_total = _convert_orig_to_usd(frt_amt, sc_curr)
        elif booking.original_freight_cost_usd and booking.original_freight_cost_usd > 0:
            orig_quote_total = float(booking.original_freight_cost_usd)

    booking.original_freight_cost_usd = round(orig_quote_total, 2)

    # Rates before modification
    orig_40ft_rate = float(quot_data.get("original_container_40ft_price") or 0.0)
    if orig_40ft_rate <= 0.0 and scenario_item and getattr(scenario_item, "container_40ft_applicable", False):
        orig_40ft_rate = _convert_orig_to_usd(
            float(scenario_item.container_40ft_price or 0.0),
            scenario_item.container_40ft_currency or scenario_item.quotation_currency,
        )

    orig_20ft_rate = float(quot_data.get("original_container_20ft_price") or 0.0)
    if orig_20ft_rate <= 0.0 and scenario_item and getattr(scenario_item, "container_20ft_applicable", False):
        orig_20ft_rate = _convert_orig_to_usd(
            float(scenario_item.container_20ft_price or 0.0),
            scenario_item.container_20ft_currency or scenario_item.quotation_currency,
        )

    orig_lcl_rate = float(quot_data.get("original_lcl_cbm_price") or 0.0)
    if orig_lcl_rate <= 0.0 and scenario_item and getattr(scenario_item, "lcl_cbm_applicable", False):
        orig_lcl_rate = _convert_orig_to_usd(
            float(scenario_item.lcl_cbm_price or 0.0),
            scenario_item.lcl_cbm_currency or scenario_item.quotation_currency,
        )

    orig_air_rate = float(quot_data.get("original_express_courier_price") or 0.0)
    if orig_air_rate <= 0.0 and scenario_item and getattr(scenario_item, "express_courier_applicable", False):
        orig_air_rate = _convert_orig_to_usd(
            float(scenario_item.express_courier_price or 0.0),
            scenario_item.express_courier_currency or scenario_item.quotation_currency,
        )

    # Calculate item-level savings breakdown (BE45-T20: exact freight matching)
    savings_breakdown = []
    item_savings_sum = 0.0

    NON_FREIGHT_TERMS = (
        "thc", "dthc", "terminal", "handling", "bl fee", "b/l fee", "bill of lading",
        "documentation", "doc fee", "telex", "vgm", "solas", "storage", "demurrage",
        "detention", "insurance", "clearance", "customs", "inland", "trucking",
        "courier fee", "ics2", "waiver", "port expense", "أرضيات", "تأمين", "إذن تسليم",
        "تخليص", "نقل بري", "رسوم"
    )

    if booking.cost_charges_data:
        for ch in booking.cost_charges_data:
            c_dict = ch if isinstance(ch, dict) else ch.model_dump()
            c_type = str(c_dict.get("charge_type", "")).strip()
            c_type_lower = c_type.lower()
            c_type_upper = c_type.upper()
            c_cat = c_dict.get("charge_category") or validators.infer_charge_category(c_type)

            # BE45-T20: Only freight charges can be matched against ocean/air freight quotes.
            # Local surcharges (like THC, BL fee, VGM, etc.) must NEVER enter the savings breakdown.
            if c_cat != "FREIGHT":
                continue
            if any(term in c_type_lower for term in NON_FREIGHT_TERMS):
                continue

            exec_rate = float(c_dict.get("rate", 0.0))
            raw_fx = c_dict.get("fx_rate_to_usd")
            if raw_fx is None:
                if str(c_dict.get("currency") or "").strip().upper() != "USD":
                    continue  # legacy charge with no stored rate: cannot be compared in USD
                raw_fx = 1.0
            fx_to_usd = float(raw_fx)
            exec_rate_usd = round(exec_rate * fx_to_usd, 2)
            exec_qty = float(c_dict.get("quantity", 1))

            cntr_type = str(c_dict.get("container_type") or "").strip().upper()
            unit = str(c_dict.get("unit") or "").strip()

            orig_rate = 0.0
            unit_label = "Container"

            # 1. 40ft container freight
            is_40 = (
                cntr_type in ("40HC", "40GP", "40HQ", "40FT", "40'")
                or "40FT" in c_type_upper
                or "40HC" in c_type_upper
                or "40HQ" in c_type_upper
                or "40GP" in c_type_upper
                or "40 قدم" in c_type
                or ("40" in c_type_upper and "CONTAINER" in c_type_upper)
            )
            if not is_40 and not cntr_type and orig_40ft_rate > 0 and orig_20ft_rate == 0:
                if all("40" in str(k) for k in counts_by_type.keys()) and counts_by_type:
                    is_40 = True

            # 2. 20ft container freight
            is_20 = (
                cntr_type in ("20GP", "20FT", "20'", "20HC")
                or "20FT" in c_type_upper
                or "20GP" in c_type_upper
                or "20 قدم" in c_type
                or ("20" in c_type_upper and "CONTAINER" in c_type_upper)
            )
            if not is_20 and not cntr_type and orig_20ft_rate > 0 and orig_40ft_rate == 0:
                if all("20" in str(k) for k in counts_by_type.keys()) and counts_by_type:
                    is_20 = True

            # 3. LCL / CBM freight
            is_lcl = (
                unit in ("Per CBM", "CBM")
                or cntr_type == "LCL"
                or "LCL" in c_type_upper
                or "CBM" in c_type_upper
            )

            # 4. Air / Courier freight
            is_air = (
                booking.shipment_type == "Air"
                or "AIR" in c_type_upper
                or "COURIER" in c_type_upper
            )

            if is_40 and orig_40ft_rate > 0.0:
                orig_rate = orig_40ft_rate
                unit_label = "40ft Container"
            elif is_20 and orig_20ft_rate > 0.0:
                orig_rate = orig_20ft_rate
                unit_label = "20ft Container"
            elif is_lcl and orig_lcl_rate > 0.0:
                orig_rate = orig_lcl_rate
                unit_label = "CBM"
            elif is_air and orig_air_rate > 0.0:
                orig_rate = orig_air_rate
                unit_label = "Air shipment / kg"

            if orig_rate > 0.0:
                diff = round(orig_rate - exec_rate_usd, 2)
                sub_savings = round(diff * exec_qty, 2)
                item_savings_sum += sub_savings
                savings_breakdown.append({
                    "charge_type": c_type,
                    "unit_label": unit_label,
                    "unit_type": unit_label,
                    "original_rate": orig_rate,
                    "original_unit_rate": orig_rate,
                    "executed_rate": exec_rate_usd if fx_to_usd != 1.0 else exec_rate,
                    "executed_unit_rate": exec_rate_usd if fx_to_usd != 1.0 else exec_rate,
                    "difference": diff,
                    "unit_diff": diff,
                    "quantity": exec_qty,
                    "subtotal_savings": sub_savings,
                    "item_savings": sub_savings,
                    "currency": "USD" if fx_to_usd != 1.0 else c_dict.get("currency", "USD"),
                    "is_saving": diff > 0,
                })

    # If item-level breakdown didn't capture or there are other charges, use overall total difference
    if orig_quote_total > 0.0:
        cost_variance = round(orig_quote_total - booking.total_freight_cost_usd, 2)
        booking.cost_variance_usd = cost_variance
        booking.cost_savings_usd = max(0.0, cost_variance)
    else:
        booking.cost_variance_usd = round(item_savings_sum, 2)
        booking.cost_savings_usd = max(0.0, item_savings_sum)

    # Format savings notes
    if booking.cost_savings_usd > 0:
        pct = round((booking.cost_savings_usd / booking.original_freight_cost_usd) * 100.0, 1) if booking.original_freight_cost_usd > 0 else 0.0
        breakdown_text = ""
        if savings_breakdown:
            parts = [f"{b['charge_type']}: (${b['original_rate']:,.2f} - ${b['executed_rate']:,.2f}) × {int(b['quantity']) if b['quantity'].is_integer() else b['quantity']} = ${b['subtotal_savings']:,.2f} USD" for b in savings_breakdown if b.get('is_saving')]
            if parts:
                breakdown_text = " [" + " | ".join(parts) + "]"
        booking.savings_notes = f"Freight savings achieved: ${booking.cost_savings_usd:,.2f} USD ({pct}% saving on freight cost){breakdown_text}"
    elif booking.cost_variance_usd < 0:
        booking.savings_notes = f"Freight cost increase: +${abs(booking.cost_variance_usd):,.2f} USD over the initial quotation"
    else:
        booking.savings_notes = "Executed rate matches the approved quotation exactly"

    # Persist updated breakdown into quotation_details_data
    quot_data["storage_cost_usd"] = round(total_storage_usd, 2)
    quot_data["insurance_cost_usd"] = round(total_insurance_usd, 2)
    quot_data["freight_net_cost_usd"] = booking.total_freight_cost_usd
    quot_data["original_quote_total_usd"] = booking.original_freight_cost_usd
    quot_data["executed_freight_cost_usd"] = booking.total_freight_cost_usd
    quot_data["cost_savings_usd"] = booking.cost_savings_usd
    quot_data["cost_variance_usd"] = booking.cost_variance_usd
    quot_data["savings_breakdown"] = savings_breakdown
    booking.quotation_details_data = quot_data


def _file_code(file_rec: ImportFile) -> str:
    return file_rec.custom_file_number or file_rec.import_file_code or f"IMP-{file_rec.import_file_id}"


def _active_import_file(db: Session, import_file_id: Optional[int]) -> Optional[ImportFile]:
    if not import_file_id:
        return None
    return db.query(ImportFile).filter(
        ImportFile.import_file_id == import_file_id,
        ImportFile.is_active == True,
    ).first()


_STEP_NUMBER_RE = re.compile(r"^STEP_(\d+)")


def _file_past_step(file_rec: Optional[ImportFile], step_code: str) -> bool:
    """True when the file's GP-002 step is beyond ``step_code`` (STEP_08_BL is past STEP_07): booking saves
    never move a file backwards on the board."""
    if file_rec is None or not file_rec.current_step_code:
        return False
    current = _STEP_NUMBER_RE.match(file_rec.current_step_code)
    target = _STEP_NUMBER_RE.match(step_code)
    if not current or not target:
        return False
    return int(current.group(1)) > int(target.group(1))


def _sync_import_file_with_booking(db: Session, booking: ShipmentBooking, tracking_step: Optional[str]) -> Optional[ImportFile]:
    """Two-way sync of the booking into its import file (no commit; part of the caller's transaction).
    ``tracking_step``: "STEP_07" (booking confirmed), "STEP_06" (booking still pending) or None (attributes only)."""
    file_rec = _active_import_file(db, booking.import_file_id)
    if not file_rec:
        return None

    if booking.free_demurrage_days is not None:
        file_rec.target_free_days = booking.free_demurrage_days

    if booking.eta:
        file_rec.required_eta = booking.eta.date() if isinstance(booking.eta, datetime) else booking.eta

    if tracking_step == "STEP_07" and booking.shipping_line_name:
        carrier_label = booking.shipping_line_name
        if booking.vessel_name:
            carrier_label += f" ({booking.vessel_name})"
        file_rec.selected_scenario = f"Confirmed booking: {carrier_label}"

    if tracking_step == "STEP_07":
        if booking.booking_confirmation_no or booking.booking_code:
            file_rec.booking_no = booking.booking_confirmation_no or booking.booking_code
        if booking.vessel_name:
            file_rec.vessel_name = booking.vessel_name

    if tracking_step and _file_past_step(file_rec, tracking_step):
        tracking_step = None  # the file is already further on the board: attributes only
    if tracking_step == "STEP_07":
        set_file_tracking(
            file_rec,
            step_code="STEP_07",
            next_action=msg(
                "NA_STEP07_FOLLOW_LOADING_PLAN",
                booking_no=booking.booking_confirmation_no or booking.booking_code,
            ),
        )
        if (file_rec.progress_percent or 0.0) < 50.0:
            file_rec.progress_percent = 50.0
    elif tracking_step == "STEP_06":
        set_file_tracking(
            file_rec,
            step_code="STEP_06",
            next_action=msg("NA_STEP06_FOLLOW_BOOKING_CONFIRMATION_REF", booking_no=booking.booking_code),
        )
        if (file_rec.progress_percent or 0.0) < 45.0:
            file_rec.progress_percent = 45.0
    return file_rec


def _tracking_step_for(booking: ShipmentBooking) -> Optional[str]:
    """Create / PUT only move a pending booking's file to STEP_06; STEP_07 comes from /confirm."""
    if booking.status in (validators.STATUS_DRAFT, validators.STATUS_REQUESTED):
        return "STEP_06"
    return None


def _sync_booking_lifecycle(db: Session, booking: ShipmentBooking, is_confirmed: bool) -> None:
    from modules.lifecycle_board.service import sync_booking_lifecycle_stage
    sync_booking_lifecycle_stage(
        db=db,
        import_file_id=booking.import_file_id,
        booking_code=booking.booking_code,
        booking_confirmation_no=booking.booking_confirmation_no,
        is_confirmed=is_confirmed,
        vessel_name=booking.vessel_name,
    )
    db.commit()


def _close_prior_tasks(db: Session, import_file_id: int, msg_codes: frozenset, title_keys: tuple) -> None:
    """Auto-close pending system tasks of the file: by ``msg_code`` first, by title keywords as a fallback
    (tasks created before message codes existed, generic lifecycle tasks)."""
    from modules.smart_tasks.model import SmartTask
    prior_tasks = db.query(SmartTask).filter(
        SmartTask.import_file_id == import_file_id,
        SmartTask.task_type == "System Generated",
        SmartTask.status.in_(["Pending", "In Progress"]),
        SmartTask.is_active == True,
    ).all()
    for pt in prior_tasks:
        title_lower = (pt.title or "").lower()
        if pt.msg_code in msg_codes or any(key in title_lower for key in title_keys):
            pt.status = "Completed"
            pt.is_auto_closed = True
    db.commit()


def _dispatch_free_days_task(db: Session, booking: ShipmentBooking, file_id: int, file_code: str) -> None:
    from modules.smart_tasks.service import create_task_service
    from modules.smart_tasks.schemas import SmartTaskCreate
    free_days_msg = msg(
        "FB_TASK_FREE_DAYS",
        import_file_code=file_code,
        booking_no=booking.booking_confirmation_no or booking.booking_code,
        shipping_line_name=booking.shipping_line_name or "N/A",
        vessel_name=booking.vessel_name or "TBA",
        demurrage_free_days=booking.free_demurrage_days if booking.free_demurrage_days is not None else "N/A",
    )
    task_schema = SmartTaskCreate(
        title=render_en(free_days_msg.code, free_days_msg.params, "title"),
        description=render_en(free_days_msg.code, free_days_msg.params, "body"),
        task_type="System Generated",
        import_file_id=file_id,
        import_file_code=file_code,
        phase_name="Phase 3: Booking & Doc Prep",
        assigned_user="Logistics Officer",
        priority="High",
        reminder_type="Free Days Confirmation",
        due_date=str(date.today() + timedelta(days=2)),
        status="Pending",
        notes=f"ACTION:FREE_DAYS_CONFIRMATION | File: {file_code} | Booking: {booking.booking_confirmation_no or booking.booking_code}",
    )
    create_task_service(
        db, task_schema, user_name="Freight Booking Confirmation Engine",
        msg_code=free_days_msg.code, msg_params=free_days_msg.params,
    )


def _dispatch_booking_confirmed_notification(db: Session, booking: ShipmentBooking, file_code: str) -> None:
    from modules.notifications.model import SystemNotification
    notif_msg = msg(
        "FB_BOOKING_CONFIRMED",
        booking_no=booking.booking_confirmation_no or booking.booking_code,
        import_file_code=file_code,
        shipping_line_name=booking.shipping_line_name or "N/A",
        vessel_name=booking.vessel_name or "TBA",
        etd_date=booking.etd.strftime("%Y-%m-%d") if booking.etd else "TBA",
        eta_date=booking.eta.strftime("%Y-%m-%d") if booking.eta else "TBA",
        demurrage_free_days=booking.free_demurrage_days if booking.free_demurrage_days is not None else "N/A",
    )
    db.add(SystemNotification(
        title=render_en(notif_msg.code, notif_msg.params, "title"),
        message=render_en(notif_msg.code, notif_msg.params, "body"),
        msg_code=notif_msg.code,
        msg_params=notif_msg.params,
        severity="INFO",
        category="FREIGHT_BOOKING_CONFIRMED",
        entity_type="ShipmentBooking",
        entity_id=booking.booking_id,
        target_role="LOGISTICS_OFFICER",
    ))
    db.commit()


def _log_audit(db: Session, booking: ShipmentBooking, action: str, user: str, new_data: dict, old_data: Optional[dict] = None) -> None:
    from modules.audit_logs.service import AuditLogService
    AuditLogService(db).log_activity(
        entity_type="ShipmentBooking",
        entity_id=booking.booking_id,
        entity_code=booking.booking_code,
        action=action,
        old_data=old_data,
        new_data=new_data,
        performed_by=user,
    )


def _run_pending_followups(db: Session, booking: ShipmentBooking) -> None:
    """Follow-ups after the commit of a create / PUT (never undo the saved booking)."""
    file_rec = _active_import_file(db, booking.import_file_id) if booking.import_file_id else None
    if file_rec and _tracking_step_for(booking) == "STEP_06" and not _file_past_step(file_rec, "STEP_06"):
        best_effort(db, _sync_booking_lifecycle, "Booking lifecycle sync (STEP_06)", db, booking, False)


def _commit_with_code_retry(db: Session, build: Callable[[], ShipmentBooking]) -> ShipmentBooking:
    """Runs ``build`` (adds + flushes a booking with a fresh code) and commits; one retry when a concurrent
    create took the same ``BKG`` code (unique constraint)."""
    try:
        booking = build()
        db.commit()
        return booking
    except IntegrityError:
        db.rollback()
        logger.warning("Booking code collision; retrying once with a new code")
        booking = build()
        db.commit()
        return booking


def create_booking_service(db: Session, payload: ShipmentBookingCreate, user: str = "system") -> ShipmentBooking:
    validators.validate_master_refs(db, payload)
    validators.validate_container_allocation(payload.shipment_type, payload.containers_data)
    validators.validate_manual_status(payload.status)
    validators.validate_no_duplicate_booking_for_file(db, payload.import_file_id)
    validators.validate_charges(payload.cost_charges_data)
    validators.validate_charge_currencies(db, payload.cost_charges_data)
    initial_status = payload.status or validators.STATUS_DRAFT
    if initial_status in (validators.STATUS_DRAFT, validators.STATUS_REQUESTED):
        validators.validate_payment_pathway_allows_booking(
            db, _active_import_file(db, payload.import_file_id), "STEP_06"
        )
    owner = payload.owner if "owner" in payload.model_fields_set and payload.owner else user

    def build() -> ShipmentBooking:
        new_booking = repo.create_booking(db, payload, owner=owner, user=user)
        if payload.eta is not None and not payload.eta_source:
            new_booking.eta_source = ETA_SOURCE_MANUAL
        calculate_transit_time_and_costs(new_booking, db=db)
        _sync_import_file_with_booking(db, new_booking, _tracking_step_for(new_booking))
        return new_booking

    booking = _commit_with_code_retry(db, build)
    db.refresh(booking)

    _run_pending_followups(db, booking)
    best_effort(db, _log_audit, "AuditLog for ShipmentBooking create", db, booking, "CREATE", user,
                payload.model_dump(mode="json", exclude_unset=True))
    db.refresh(booking)
    return booking


def get_booking_service(db: Session, booking_id: int) -> ShipmentBooking:
    booking = repo.get_booking_by_id(db, booking_id)
    if not booking:
        raise not_found(validators.BOOKING_LABEL_AR, booking_id)
    return booking


def list_bookings_service(
    db: Session,
    include_inactive: bool = False,
    import_file_id: Optional[int] = None,
    status: Optional[str] = None,
    search: Optional[str] = None,
    skip: int = 0,
    limit: int = 200,
) -> Tuple[List[ShipmentBooking], int]:
    return repo.list_bookings(db, include_inactive, import_file_id, status, search, skip=skip, limit=limit)


def update_booking_service(db: Session, booking_id: int, payload: ShipmentBookingUpdate, user: str = "system") -> ShipmentBooking:
    booking = get_booking_service(db, booking_id)

    validators.validate_editable_fields(booking, payload.model_fields_set, payload=payload)
    validators.validate_master_refs(db, payload)

    if "shipment_type" in payload.model_fields_set or "containers_data" in payload.model_fields_set:
        eff_type = payload.shipment_type if ("shipment_type" in payload.model_fields_set and payload.shipment_type is not None) else booking.shipment_type
        eff_containers = payload.containers_data if ("containers_data" in payload.model_fields_set and payload.containers_data is not None) else booking.containers_data
        validators.validate_container_allocation(eff_type, eff_containers)

    if "status" in payload.model_fields_set:
        validators.validate_manual_status(payload.status, booking.status)
    if payload.import_file_id is not None:
        validators.validate_no_duplicate_booking_for_file(db, payload.import_file_id, current_booking_id=booking_id)
    if payload.cost_charges_data is not None:
        validators.validate_charges(payload.cost_charges_data)
        validators.validate_charge_currencies(db, payload.cost_charges_data)

    eff_status = payload.status if ("status" in payload.model_fields_set and payload.status) else booking.status
    if eff_status in (validators.STATUS_DRAFT, validators.STATUS_REQUESTED):
        validators.validate_payment_pathway_allows_booking(
            db, _active_import_file(db, payload.import_file_id or booking.import_file_id), "STEP_06"
        )

    update_data = payload.model_dump(mode="json", exclude_unset=True, exclude_none=True)
    old_data = {k: getattr(booking, k, None) for k in update_data.keys()}
    prev_eta_cmp = _strip_tz(booking.eta)
    prev_eta_source = booking.eta_source

    # D07: Manual ETA override checks (reject after confirmed ATA; require reason over tracking ETA;
    # clear stale override reason when reverting to TRACKING or matching current tracking ETA).
    manual_override_audit: Optional[dict] = None
    clear_stale_override_reason = False
    if (
        booking.is_ata_confirmed
        and (
            ("eta" in payload.model_fields_set and payload.eta is not None)
            or (
                "eta_override_reason" in payload.model_fields_set
                and bool((payload.eta_override_reason or "").strip())
            )
        )
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot override ETA after actual arrival (ATA) has been confirmed.",
        )

    if "eta" in payload.model_fields_set and payload.eta is not None:
        intended_source = (
            payload.eta_source.strip().upper()
            if ("eta_source" in payload.model_fields_set and payload.eta_source)
            else ETA_SOURCE_MANUAL
        )
        new_eta_cmp = _strip_tz(payload.eta)
        if intended_source == ETA_SOURCE_TRACKING:
            if "eta_override_reason" not in payload.model_fields_set or not (payload.eta_override_reason or "").strip():
                clear_stale_override_reason = True
        elif intended_source == ETA_SOURCE_MANUAL:
            from modules.demurrage_detention.arrival_precedence import get_latest_tracking_eta_from_db

            trk_info = get_latest_tracking_eta_from_db(
                db, booking_id=booking.booking_id, import_file_id=booking.import_file_id
            )
            trk_eta = _strip_tz(trk_info.get("eta")) if trk_info else None
            if trk_eta is not None and (
                new_eta_cmp.replace(second=0, microsecond=0) != trk_eta.replace(second=0, microsecond=0)
            ):
                supplied_reason = (payload.eta_override_reason or "").strip()
                if not supplied_reason:
                    raise CodedHTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                        code="ETA_MANUAL_OVERRIDE_REASON_REQUIRED",
                        message_ar="يجب كتابة سبب واضح عند تعديل موعد الوصول المتوقع يدوياً فوق بيانات التتبع.",
                    )
                manual_override_audit = {
                    "old_tracking_eta": trk_eta.isoformat(),
                    "old_booking_eta": prev_eta_cmp.isoformat() if prev_eta_cmp else None,
                    "old_eta_source": prev_eta_source,
                    "new_eta": new_eta_cmp.isoformat(),
                    "reason": supplied_reason,
                }
            elif trk_eta is not None and not (payload.eta_override_reason or "").strip():
                clear_stale_override_reason = True
    elif (
        "eta_source" in payload.model_fields_set
        and (payload.eta_source or "").strip().upper() == ETA_SOURCE_TRACKING
        and not (payload.eta_override_reason or "").strip()
    ):
        clear_stale_override_reason = True

    repo.apply_booking_update(booking, payload, user=user)
    if clear_stale_override_reason:
        booking.eta_override_reason = None
    if "eta" in payload.model_fields_set and payload.eta is not None:
        if ("eta_source" not in payload.model_fields_set or not payload.eta_source) and _strip_tz(payload.eta) != prev_eta_cmp:
            booking.eta_source = ETA_SOURCE_MANUAL
        if manual_override_audit is not None:
            booking.eta_source = ETA_SOURCE_MANUAL
            booking.eta_override_reason = manual_override_audit["reason"]
    elif (
        {"etd", "atd", "transit_time_days", "total_transit_days"} & payload.model_fields_set
        and (booking.eta is None or booking.eta_source == ETA_SOURCE_ESTIMATED)
        and (booking.atd or booking.etd) is not None
        and ((booking.transit_time_days or 0) > 0 or (booking.total_transit_days or 0) > 0)
    ):
        booking.eta = None
        booking.eta_source = ETA_SOURCE_ESTIMATED
    calculate_transit_time_and_costs(booking, db=db)
    _sync_import_file_with_booking(db, booking, _tracking_step_for(booking))
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(booking)

    _run_pending_followups(db, booking)
    if manual_override_audit is not None:
        def _log_eta_override() -> None:
            from modules.audit_logs.service import AuditLogService

            AuditLogService(db).log_activity(
                entity_type="ShipmentBooking",
                entity_id=booking.booking_id,
                entity_code=booking.booking_code,
                action="ETA_MANUAL_OVERRIDE",
                old_data={
                    "tracking_eta": manual_override_audit["old_tracking_eta"],
                    "eta": manual_override_audit["old_booking_eta"],
                    "eta_source": manual_override_audit["old_eta_source"],
                },
                new_data={
                    "eta": manual_override_audit["new_eta"],
                    "eta_source": ETA_SOURCE_MANUAL,
                    "eta_override_reason": manual_override_audit["reason"],
                    "performed_by": user,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                },
                performed_by=user,
                changes_summary=manual_override_audit["reason"],
            )

        best_effort(db, _log_eta_override, "AuditLog for ETA manual override")
    best_effort(db, _log_audit, "AuditLog for ShipmentBooking update", db, booking, "UPDATE", user, update_data, old_data)
    db.refresh(booking)
    return booking


def confirm_booking_service(db: Session, booking_id: int, payload: ShipmentBookingConfirm, user: str = "system") -> ShipmentBooking:
    booking = get_booking_service(db, booking_id)
    validators.validate_can_confirm(booking)
    validators.validate_payment_pathway_allows_booking(db, _active_import_file(db, booking.import_file_id), "STEP_07")

    booking.status = validators.STATUS_CONFIRMED
    booking.booking_confirmation_no = payload.booking_confirmation_no
    booking.booking_confirmation_date = datetime.now(timezone.utc)
    if payload.vessel_name:
        booking.vessel_name = payload.vessel_name
    if payload.voyage_number:
        booking.voyage_number = payload.voyage_number
    if payload.etd:
        booking.etd = payload.etd
    if payload.transit_time_days is not None:
        booking.transit_time_days = payload.transit_time_days
    if payload.eta:
        booking.eta = payload.eta
        booking.eta_source = ETA_SOURCE_MANUAL
    elif payload.etd and booking.eta_source == ETA_SOURCE_ESTIMATED and (booking.transit_time_days or booking.total_transit_days or 0) > 0:
        booking.eta = None
    if "free_demurrage_days" in payload.model_fields_set and payload.free_demurrage_days is not None:
        booking.free_demurrage_days = payload.free_demurrage_days
    if payload.notes:
        booking.notes = payload.notes

    booking.updated_by = user
    booking.updated_at = datetime.now(timezone.utc)
    calculate_transit_time_and_costs(booking, db=db)
    past_step_07 = _file_past_step(_active_import_file(db, booking.import_file_id), "STEP_07")
    file_rec = _sync_import_file_with_booking(db, booking, "STEP_07")
    file_id = file_rec.import_file_id if file_rec else None
    file_code = _file_code(file_rec) if file_rec else None
    db.commit()
    db.refresh(booking)

    # Follow-ups (BK-01): lifecycle STEP_07, close prior BK-01 tasks, BK-02 task, notification
    if file_id:
        if not past_step_07:
            best_effort(db, _sync_booking_lifecycle, "Booking lifecycle sync (STEP_07)", db, booking, True)
        best_effort(db, _close_prior_tasks, "Auto-close prior booking smart tasks", db, file_id,
                    BOOKING_TASK_MSG_CODES, BOOKING_TASK_TITLE_KEYS)
        best_effort(db, _dispatch_free_days_task, "Dispatch BK-02 smart task", db, booking, file_id, file_code)
        best_effort(db, _dispatch_booking_confirmed_notification, "Booking confirmation notification", db, booking, file_code)
    best_effort(db, _log_audit, "AuditLog for ShipmentBooking confirm", db, booking, "CONFIRM", user,
                payload.model_dump(mode="json", exclude_unset=True))
    db.refresh(booking)
    return booking


def soft_delete_booking_service(db: Session, booking_id: int, user: str = "system") -> bool:
    booking = get_booking_service(db, booking_id)
    validators.validate_deletable(booking)
    repo.set_booking_active(booking, False, user=user)
    db.commit()
    best_effort(db, _log_audit, "AuditLog for ShipmentBooking delete", db, booking, "DELETE", user, {"is_active": False})
    return True


def restore_booking_service(db: Session, booking_id: int, user: str = "system") -> ShipmentBooking:
    booking = repo.get_booking_by_id(db, booking_id, include_inactive=True)
    if not booking:
        raise not_found(validators.BOOKING_LABEL_AR, booking_id)
    validators.validate_no_duplicate_booking_for_file(db, booking.import_file_id, current_booking_id=booking_id)
    repo.set_booking_active(booking, True, user=user)
    calculate_transit_time_and_costs(booking, db=db)
    db.commit()
    db.refresh(booking)
    best_effort(db, _log_audit, "AuditLog for ShipmentBooking restore", db, booking, "RESTORE", user, {"is_active": True})
    db.refresh(booking)
    return booking


def confirm_departure_and_bol_service(
    db: Session,
    booking_id: int,
    payload: ShipmentDepartureConfirm,
    user: str = "system",
) -> ShipmentBooking:
    booking = get_booking_service(db, booking_id)
    validators.validate_can_depart(booking)

    today = cairo_today()
    atd_date = (
        payload.actual_departure_date.date()
        if isinstance(payload.actual_departure_date, datetime)
        else payload.actual_departure_date
    )
    if atd_date > today:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="تاريخ الإبحار الفعلي (ATD) لا يمكن أن يكون في المستقبل.",
        )
    if booking.booking_request_date:
        req_date = (
            booking.booking_request_date.date()
            if isinstance(booking.booking_request_date, datetime)
            else booking.booking_request_date
        )
        if atd_date < req_date:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="تاريخ الإبحار الفعلي (ATD) لا يمكن أن يكون قبل تاريخ طلب الحجز.",
            )

    # 1. Update Booking state
    booking.atd = payload.actual_departure_date
    booking.shipped_on_board_date = payload.shipped_on_board_date
    booking.bill_of_lading_no = payload.bill_of_lading_no.strip()
    booking.status = validators.STATUS_SAILED
    booking.updated_by = user
    booking.updated_at = datetime.now(timezone.utc)

    if payload.revised_eta:
        booking.eta = payload.revised_eta
        booking.eta_source = ETA_SOURCE_MANUAL
    elif booking.eta_source == ETA_SOURCE_ESTIMATED and (booking.transit_time_days or booking.total_transit_days or 0) > 0:
        booking.eta = None
    if payload.vessel_name:
        booking.vessel_name = payload.vessel_name.strip()
    if payload.voyage_number:
        booking.voyage_number = payload.voyage_number.strip()
    if payload.notes:
        if booking.notes:
            booking.notes += f"\n[Sailing confirmation]: {payload.notes.strip()}"
        else:
            booking.notes = f"[Sailing confirmation]: {payload.notes.strip()}"

    # Recalculate transit times, delay days, and warehouse arrival date
    calculate_transit_time_and_costs(booking, db=db)

    # 2. Same transaction: import file and demurrage trackings of the file
    file_rec = _sync_import_file_on_departure(db, booking)
    file_id = file_rec.import_file_id if file_rec else None
    file_code = file_rec.import_file_code if file_rec else None
    db.commit()
    db.refresh(booking)

    # 3. Follow-ups: lifecycle STEP_08_BL, prior SH-01 tasks, SH-02 task, notification
    if file_id:
        if not _file_past_step(file_rec, "STEP_08_BL"):
            best_effort(db, _advance_departure_lifecycle, "Lifecycle advance for departure", db, booking)
        best_effort(db, _close_prior_tasks, "Auto-close prior departure smart tasks", db, file_id,
                    DEPARTURE_TASK_MSG_CODES, DEPARTURE_TASK_TITLE_KEYS)
        if not _file_past_step(file_rec, "STEP_08_BL"):
            best_effort(db, _dispatch_draft_bl_task, "Dispatch SH-02 smart task", db, booking, file_id, file_code)
        best_effort(db, _dispatch_departure_notification, "Departure notification", db, booking, file_code)
    best_effort(db, _log_audit, "AuditLog for ShipmentBooking departure", db, booking, "DEPART", user,
                payload.model_dump(mode="json", exclude_unset=True))
    db.refresh(booking)
    return booking


def _sync_import_file_on_departure(db: Session, booking: ShipmentBooking) -> Optional[ImportFile]:
    """No commit: updates the import file and the file's active demurrage trackings with the B/L."""
    if not booking.import_file_id:
        return None
    file_rec = db.query(ImportFile).filter(
        ImportFile.import_file_id == booking.import_file_id,
        ImportFile.is_active == True,
    ).first()
    if not file_rec:
        return None

    if booking.eta:
        file_rec.required_eta = booking.eta.date() if isinstance(booking.eta, datetime) else booking.eta

    if not _file_past_step(file_rec, "STEP_08_BL"):
        file_rec.current_module = "STEP_08 In-Transit On Water"
        set_file_tracking(file_rec, next_action=msg("NA_STEP08BL_REVIEW_DRAFT_BL"))
        if (file_rec.progress_percent or 0.0) < 60.0:
            file_rec.progress_percent = 60.0

    from modules.demurrage_detention.model import DemurrageTracking
    dem_records = db.query(DemurrageTracking).filter(
        DemurrageTracking.import_file_id == booking.import_file_id,
        DemurrageTracking.is_active == True,
    ).all()
    for dem in dem_records:
        dem.bill_of_lading_no = booking.bill_of_lading_no
        if booking.shipping_line_name and not dem.carrier_name:
            dem.carrier_name = booking.shipping_line_name
    return file_rec


def _advance_departure_lifecycle(db: Session, booking: ShipmentBooking) -> None:
    from modules.lifecycle_board.service import advance_lifecycle_step_service
    file_rec = db.query(ImportFile).filter(
        ImportFile.import_file_id == booking.import_file_id,
        ImportFile.is_active == True,
    ).first()
    if file_rec and _file_past_step(file_rec, "STEP_08_BL"):
        return
    atd_str = booking.atd.strftime("%Y-%m-%d") if booking.atd else "N/A"
    advance_lifecycle_step_service(
        db=db,
        completed_step_code="STEP_07",
        import_file_id=booking.import_file_id,
        target_step_codes=["STEP_08_BL"],
        auto_complete_prior=True,
        notes_msg=msg("FB_SAILING_CONFIRMED", atd_date=atd_str, bl_number=booking.bill_of_lading_no),
        next_action_msg=msg("NA_STEP08BL_MATCH_BL_PO_INVOICE"),
        source_module="Freight Booking Departure Engine",
        min_progress_percent=60.0,
    )
    db.commit()


def _dispatch_draft_bl_task(db: Session, booking: ShipmentBooking, file_id: int, file_code: str) -> None:
    from modules.smart_tasks.service import create_task_service
    from modules.smart_tasks.schemas import SmartTaskCreate
    bl_task_msg = msg(
        "FB_TASK_DRAFT_BL_REVIEW",
        import_file_code=file_code,
        bl_number=booking.bill_of_lading_no,
        vessel_name=booking.vessel_name or "TBA",
        voyage_number=booking.voyage_number or "TBA",
    )
    task_schema = SmartTaskCreate(
        title=render_en(bl_task_msg.code, bl_task_msg.params, "title"),
        description=render_en(bl_task_msg.code, bl_task_msg.params, "body"),
        task_type="System Generated",
        import_file_id=file_id,
        import_file_code=file_code,
        phase_name="Phase 3: Booking & Doc Prep",
        assigned_user="Logistics Officer",
        priority="High",
        reminder_type="Draft B/L Dual Review",
        due_date=str(date.today() + timedelta(days=2)),
        status="Pending",
        notes=f"ACTION:DRAFT_BL_DUAL_REVIEW | File: {file_code} | BL: {booking.bill_of_lading_no}",
    )
    create_task_service(
        db, task_schema, user_name="Departure & B/L Confirmation Engine",
        msg_code=bl_task_msg.code, msg_params=bl_task_msg.params,
    )


def _dispatch_departure_notification(db: Session, booking: ShipmentBooking, file_code: str) -> None:
    from modules.notifications.model import SystemNotification
    notif_msg = msg(
        "FB_SAILING_CONFIRMED",
        bl_number=booking.bill_of_lading_no,
        import_file_code=file_code,
        atd_date=booking.atd.strftime("%Y-%m-%d") if booking.atd else "TBA",
        vessel_name=booking.vessel_name or "TBA",
        voyage_number=booking.voyage_number or "TBA",
        eta_date=booking.eta.strftime("%Y-%m-%d") if booking.eta else "TBA",
    )
    db.add(SystemNotification(
        title=render_en(notif_msg.code, notif_msg.params, "title"),
        message=render_en(notif_msg.code, notif_msg.params, "body"),
        msg_code=notif_msg.code,
        msg_params=notif_msg.params,
        severity="INFO",
        category="SHIPMENT_DEPARTED",
        entity_type="ShipmentBooking",
        entity_id=booking.booking_id,
        target_role="LOGISTICS_OFFICER",
    ))
    db.commit()


def create_eta_tracking_log_service(
    db: Session,
    payload: ShipmentEtaTrackingLogCreate,
    user: Optional[str] = None,
) -> ShipmentEtaTrackingLog:
    booking = db.query(ShipmentBooking).filter(ShipmentBooking.booking_id == payload.booking_id).first()
    if not booking:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Shipment booking {payload.booking_id} not found",
        )

    # Calculate delay_days relative to existing booking ETA
    previous_eta = booking.eta
    delay_days = 0
    if booking.eta:
        booking_eta_date = booking.eta.date() if isinstance(booking.eta, datetime) else booking.eta
        current_eta_date = payload.current_eta.date() if isinstance(payload.current_eta, datetime) else payload.current_eta
        delay_days = max(0, (current_eta_date - booking_eta_date).days)

    resolved_source = (payload.eta_source or ETA_SOURCE_TRACKING).strip().upper()
    manual_override_audit: Optional[dict] = None
    now_utc = datetime.now(timezone.utc)
    actor = user or "system"
    has_manual_override = (
        (booking.eta_source or "").strip().upper() == ETA_SOURCE_MANUAL
        and bool((booking.eta_override_reason or "").strip())
    )

    if resolved_source == ETA_SOURCE_MANUAL and not booking.is_ata_confirmed:
        from modules.demurrage_detention.arrival_precedence import get_latest_tracking_eta_from_db

        trk_info = get_latest_tracking_eta_from_db(
            db, booking_id=booking.booking_id, import_file_id=booking.import_file_id
        )
        trk_eta = _strip_tz(trk_info.get("eta")) if trk_info else None
        new_eta_cmp = _strip_tz(payload.current_eta)
        if trk_eta is not None and (
            new_eta_cmp.replace(second=0, microsecond=0) != trk_eta.replace(second=0, microsecond=0)
        ):
            reason = (payload.eta_override_reason or "").strip()
            if not reason:
                raise CodedHTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    code="ETA_MANUAL_OVERRIDE_REASON_REQUIRED",
                    message_ar="يجب كتابة سبب واضح عند تعديل موعد الوصول المتوقع يدوياً فوق بيانات التتبع.",
                )
            booking.eta_override_reason = reason
            manual_override_audit = {
                "old_tracking_eta": trk_eta.isoformat(),
                "old_booking_eta": _strip_tz(previous_eta).isoformat() if previous_eta else None,
                "old_eta_source": booking.eta_source,
                "new_eta": new_eta_cmp.isoformat(),
                "reason": reason,
            }
        elif (payload.eta_override_reason or "").strip():
            booking.eta_override_reason = payload.eta_override_reason.strip()
        elif trk_eta is not None:
            # Manual ETA matches tracking ETA and no new reason supplied -> clear stale override reason.
            booking.eta_override_reason = None
    elif (
        resolved_source == ETA_SOURCE_MANUAL
        and booking.is_ata_confirmed
        and bool((payload.eta_override_reason or "").strip())
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot override ETA after actual arrival (ATA) has been confirmed.",
        )

    # If ATA not yet confirmed, update current ETA on booking — UNLESS a manual override is active
    # and the incoming entry is from tracking.
    if not booking.is_ata_confirmed:
        if resolved_source != ETA_SOURCE_MANUAL and has_manual_override:
            pass
        else:
            booking.eta = payload.current_eta
            booking.eta_source = ETA_SOURCE_MANUAL if resolved_source == ETA_SOURCE_MANUAL else ETA_SOURCE_TRACKING
            booking.updated_by = actor
            booking.updated_at = now_utc
            if delay_days > 0:
                booking.departure_delay_days = (booking.departure_delay_days or 0) + delay_days

    log = ShipmentEtaTrackingLog(
        booking_id=payload.booking_id,
        import_file_id=payload.import_file_id,
        tracking_date=now_utc,
        vessel_location=payload.vessel_location,
        previous_eta=previous_eta,
        current_eta=payload.current_eta,
        eta_source=resolved_source,
        delay_days=delay_days,
        remarks=payload.remarks,
        is_ata_confirmed=False,
        confirmed_ata=None,
        created_at=now_utc,
        created_by=user,
    )
    db.add(log)
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(log)

    if manual_override_audit is not None:
        def _log_eta_log_override() -> None:
            from modules.audit_logs.service import AuditLogService

            AuditLogService(db).log_activity(
                entity_type="ShipmentBooking",
                entity_id=booking.booking_id,
                entity_code=booking.booking_code,
                action="ETA_MANUAL_OVERRIDE",
                old_data={
                    "tracking_eta": manual_override_audit["old_tracking_eta"],
                    "eta": manual_override_audit["old_booking_eta"],
                    "eta_source": manual_override_audit["old_eta_source"],
                },
                new_data={
                    "eta": manual_override_audit["new_eta"],
                    "eta_source": ETA_SOURCE_MANUAL,
                    "eta_override_reason": manual_override_audit["reason"],
                    "performed_by": actor,
                    "timestamp": now_utc.isoformat(),
                },
                performed_by=actor,
                changes_summary=manual_override_audit["reason"],
            )

        best_effort(db, _log_eta_log_override, "AuditLog for ETA tracking log manual override")

    # Proactively sync 25-stage master timeline
    from modules.lifecycle_board.sync_engine import LifecycleAutoSyncEngine
    LifecycleAutoSyncEngine.sync_file_timeline(db, payload.import_file_id)

    return log


def get_eta_tracking_logs_service(
    db: Session,
    booking_id: Optional[int] = None,
    import_file_id: Optional[int] = None,
) -> List[ShipmentEtaTrackingLog]:
    query = db.query(ShipmentEtaTrackingLog)
    if booking_id:
        query = query.filter(ShipmentEtaTrackingLog.booking_id == booking_id)
    if import_file_id:
        query = query.filter(ShipmentEtaTrackingLog.import_file_id == import_file_id)
    return query.order_by(ShipmentEtaTrackingLog.tracking_date.desc()).all()


def confirm_ata_service(
    db: Session,
    booking_id: int,
    payload: ConfirmAtaRequest,
    user: Optional[str] = None,
) -> ShipmentEtaTrackingLog:
    booking = db.query(ShipmentBooking).filter(ShipmentBooking.booking_id == booking_id).first()
    if not booking:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Shipment booking {booking_id} not found",
        )

    booking.ata = payload.confirmed_ata
    booking.is_ata_confirmed = True
    booking.status = "Arrived"

    # Also record tracking log for the final arrival
    log = ShipmentEtaTrackingLog(
        booking_id=booking.booking_id,
        import_file_id=booking.import_file_id,
        tracking_date=datetime.now(timezone.utc),
        vessel_location="Port of Discharge (Arrived)",
        current_eta=payload.confirmed_ata,
        delay_days=0,
        remarks=payload.remarks or "Vessel arrived and berthed at destination port (ATA Confirmed)",
        is_ata_confirmed=True,
        confirmed_ata=payload.confirmed_ata,
        created_at=datetime.now(timezone.utc),
        created_by=user,
    )
    db.add(log)
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(log)

    # Sync timeline
    from modules.lifecycle_board.sync_engine import LifecycleAutoSyncEngine
    LifecycleAutoSyncEngine.sync_file_timeline(db, booking.import_file_id)

    return log


def calculate_air_weight_service(payload: AirWeightCalculationRequest) -> AirWeightCalculationResponse:
    from modules.cbm_calculator.air_freight_service import AirFreightService
    packages_dicts = [p.model_dump() for p in payload.packages] if payload.packages else None
    res = AirFreightService.calculate_air_packages(
        packages=packages_dicts,
        single_length_cm=payload.length_cm,
        single_width_cm=payload.width_cm,
        single_height_cm=payload.height_cm,
        single_gross_weight_kg=payload.gross_weight_kg,
        single_quantity=payload.quantity or 1,
    )
    return AirWeightCalculationResponse(
        gross_weight_kg=res["gross_weight_kg"],
        volumetric_weight_kg=res["volumetric_weight_kg"],
        chargeable_weight_kg=res["chargeable_weight_kg"],
        cbm=res["cbm"],
        is_higher_volumetric=res["is_higher_volumetric"],
        details=res.get("details"),
    )


def confirm_leg_actual_schedule(
    *args,
    db: Optional[Session] = None,
    booking_id: Optional[int] = None,
    leg_sequence: Optional[int] = None,
    actual_atd: Optional[datetime] = None,
    actual_ata: Optional[datetime] = None,
    status: Optional[str] = None,
    user: str = "system",
) -> ShipmentBooking:
    """
    Confirms actual ATD / ATA for a specific routing leg in a multi-leg transshipment shipment.
    When actual dates differ from planned schedule, computes delay_days, cascades the ripple
    to update subsequent legs and final POD ETA, updates expected warehouse arrival date (+13 days),
    and if linked to ShipmentVesselTracking, synchronizes new POD ETA and triggers notification
    LOG_SITE_DELIVERY_ETA_CHANGED.
    """
    # Flexible argument parsing supporting (db, booking_id, leg_sequence, ...) or (booking_id, leg_sequence, ...)
    close_db = False
    if args:
        if isinstance(args[0], Session):
            db = args[0]
            if len(args) > 1:
                booking_id = args[1]
            if len(args) > 2:
                leg_sequence = args[2]
            if len(args) > 3:
                actual_atd = args[3]
            if len(args) > 4:
                actual_ata = args[4]
            if len(args) > 5:
                status = args[5]
        elif isinstance(args[0], int):
            booking_id = args[0]
            if len(args) > 1:
                leg_sequence = args[1]
            if len(args) > 2:
                actual_atd = args[2]
            if len(args) > 3:
                actual_ata = args[3]
            if len(args) > 4:
                status = args[4]

    if db is None:
        from database.database import SessionLocal
        db = SessionLocal()
        close_db = True

    try:
        booking = get_booking_service(db, booking_id)
        legs = list(booking.routing_legs_data or [])
        if not legs:
            raise HTTPException(
                status_code=400,
                detail=f"لا توجد مراحل مسار مسجلة للحجز رقم {booking.booking_code} (Multi-Leg Routing is empty).",
            )

        target_leg_idx = -1
        for idx, l in enumerate(legs):
            seq = l.get("leg_sequence") if isinstance(l, dict) else getattr(l, "leg_sequence", None)
            if seq == leg_sequence:
                target_leg_idx = idx
                break

        if target_leg_idx == -1:
            raise HTTPException(
                status_code=404,
                detail=f"المرحلة رقم {leg_sequence} غير موجودة في مسار الحجز {booking.booking_code}.",
            )

        target_leg = dict(legs[target_leg_idx] if isinstance(legs[target_leg_idx], dict) else legs[target_leg_idx].model_dump())

        def _to_naive_dt(v: Any) -> Optional[datetime]:
            if v is None:
                return None
            if isinstance(v, str):
                try:
                    v = datetime.fromisoformat(v.replace("Z", "+00:00"))
                except Exception:
                    return None
            if isinstance(v, datetime):
                return v.replace(tzinfo=None) if v.tzinfo else v
            return None

        planned_eta = _to_naive_dt(target_leg.get("planned_eta"))
        planned_etd = _to_naive_dt(target_leg.get("planned_etd"))
        act_ata = _to_naive_dt(actual_ata)
        act_atd = _to_naive_dt(actual_atd)

        delay_days = 0
        if act_ata and planned_eta:
            delay_days = (act_ata.date() - planned_eta.date()).days
        elif act_atd and planned_etd:
            delay_days = (act_atd.date() - planned_etd.date()).days

        # Update confirmed leg attributes
        if actual_atd is not None:
            target_leg["actual_atd"] = act_atd.isoformat() if act_atd else None
        if actual_ata is not None:
            target_leg["actual_ata"] = act_ata.isoformat() if act_ata else None
        if status is not None:
            target_leg["status"] = status
        else:
            sorted_seqs = sorted([l.get("leg_sequence", 0) for l in legs])
            max_seq = sorted_seqs[-1] if sorted_seqs else leg_sequence
            if actual_ata is not None:
                target_leg["status"] = "Completed" if leg_sequence == max_seq else "Discharged"
            elif actual_atd is not None:
                target_leg["status"] = "In Transit"

        legs[target_leg_idx] = target_leg

        # Cascade ripple to subsequent legs
        if delay_days != 0:
            for idx in range(len(legs)):
                l = dict(legs[idx] if isinstance(legs[idx], dict) else legs[idx].model_dump())
                seq = l.get("leg_sequence", 0)
                if seq > leg_sequence:
                    for fld in ("planned_etd", "planned_eta"):
                        dt_val = _to_naive_dt(l.get(fld))
                        if dt_val:
                            shifted = dt_val + timedelta(days=delay_days)
                            l[fld] = shifted.isoformat()
                legs[idx] = l

        booking.routing_legs_data = [dict(l) for l in legs]

        # If first leg, sync ATD on main booking BEFORE recalculating so ETD-derived ETA is refreshed from ATD.
        if leg_sequence == 1 and act_atd and not booking.atd:
            booking.atd = act_atd
            if booking.eta_source == ETA_SOURCE_ESTIMATED and (
                booking.transit_time_days or booking.total_transit_days or 0
            ) > 0:
                booking.eta = None

        calculate_transit_time_and_costs(booking, db=db)

        # If last leg and ATA is set, sync ATA on main booking
        sorted_legs = sorted(legs, key=lambda x: x.get("leg_sequence", 0))
        if leg_sequence == sorted_legs[-1].get("leg_sequence") and act_ata:
            booking.ata = act_ata

        db.commit()
        db.refresh(booking)

        # Sync with Live Vessel Tracking & Trigger Notification if linked
        from modules.vessel_tracking.model import ShipmentVesselTracking
        from modules.notifications.model import SystemNotification

        tracking = db.query(ShipmentVesselTracking).filter(
            (ShipmentVesselTracking.booking_id == booking.booking_id) |
            ((ShipmentVesselTracking.import_file_id == booking.import_file_id) & (booking.import_file_id != None))
        ).first()

        if tracking and booking.eta:
            old_eta = tracking.estimated_arrival
            new_eta = booking.eta.replace(tzinfo=None) if hasattr(booking.eta, "tzinfo") and booking.eta.tzinfo else booking.eta
            tracking.estimated_arrival = new_eta
            new_site_arrival = new_eta + timedelta(days=13)
            tracking.estimated_site_arrival = new_site_arrival

            if delay_days > 0:
                tracking.delay_hours = max(tracking.delay_hours or 0.0, float(delay_days * 24.0))
                if tracking.delay_hours > 48.0:
                    tracking.delay_severity = "CRITICAL_DELAY"
                elif tracking.delay_hours > 4.0:
                    tracking.delay_severity = "MINOR_DELAY"

            db.commit()
            db.refresh(tracking)

            # Trigger notification LOG_SITE_DELIVERY_ETA_CHANGED
            file_rec = _active_import_file(db, booking.import_file_id)
            file_code = _file_code(file_rec) if file_rec else f"IMP-{booking.import_file_id}"
            vessel_name = booking.vessel_name or (tracking.vessel.vessel_name if tracking.vessel else "Ocean Vessel")
            old_str = old_eta.strftime("%Y-%m-%d") if old_eta else "Not Set"
            new_str = new_eta.strftime("%Y-%m-%d")
            site_str = new_site_arrival.strftime("%Y-%m-%d")

            notif = SystemNotification(
                title=f"ETA Update: Site Delivery Scheduled for {site_str} - {file_code}",
                message=(
                    f"Vessel {vessel_name} POD ETA updated from {old_str} to {new_str}. "
                    f"Estimated On-Site Arrival: {site_str} (+13 days buffer: 5d Form 4, 7d Customs Clearance, 1d Inland Transport)."
                ),
                severity="WARNING" if delay_days > 0 else "INFO",
                category="VESSEL_TRACKING",
                entity_type="ImportFile",
                entity_id=booking.import_file_id or 0,
                target_role="ALL",
                is_read=False,
                msg_code="LOG_SITE_DELIVERY_ETA_CHANGED",
                msg_params={
                    "import_file_code": file_code,
                    "vessel_name": vessel_name,
                    "old_eta": old_str,
                    "new_eta": new_str,
                    "site_arrival": site_str,
                    "total_buffer_days": 13,
                },
            )
            db.add(notif)
            db.commit()

        return booking
    finally:
        if close_db:
            db.close()
