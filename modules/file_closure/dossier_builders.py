"""
File Closure Dossier Builder Helpers
modules/file_closure/dossier_builders.py

Extracted sub-builders for get_comprehensive_shipment_dossier_service
decoupling carrier booking, 10-phase sections, timeline events, and institutional knowledge.
"""

from __future__ import annotations

import logging
import math
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Set, Tuple

from sqlalchemy.orm import Session

from modules.file_closure.schemas import (
    CarrierBookingDossier,
    CutOffDatesDossier,
    DossierSectionSummary,
    MultiLegScheduleItem,
    OriginAgentDossier,
    PeriodicTrackingDossier,
    SiteDeliveryEngineDossier,
)
from modules.freight_booking.model import (
    ShipmentBooking,
    ShipmentEtaTrackingLog,
)
from modules.vessel_tracking.model import ShipmentVesselTracking
from modules.vessel_tracking.service import (
    BANK_FORM4_DAYS,
    CUSTOMS_CLEARANCE_DAYS,
    INLAND_TRANSPORT_DAYS,
    TOTAL_SITE_BUFFER_DAYS,
    calculate_site_delivery_arrival,
    compute_72h_sla_status,
    generate_carrier_deep_link,
)

logger = logging.getLogger(__name__)


def build_carrier_booking_and_tracking(
    db: Session,
    imp: Any,
    import_file_id: int,
    containers_list: List[Dict[str, Any]],
) -> Tuple[
    Optional[ShipmentBooking],
    Optional[CarrierBookingDossier],
    PeriodicTrackingDossier,
    SiteDeliveryEngineDossier,
    Optional[str],
    Optional[str],
    Optional[float],
    Optional[str],
    List[MultiLegScheduleItem],
]:
    """Builds Carrier Booking, Periodic Tracking, and Site Delivery calculation dossiers."""
    booking = (
        db.query(ShipmentBooking)
        .filter(
            ShipmentBooking.import_file_id == import_file_id,
            ShipmentBooking.is_active == True,
        )
        .first()
    )

    tracking = (
        db.query(ShipmentVesselTracking)
        .filter(
            ShipmentVesselTracking.import_file_id == import_file_id,
            ShipmentVesselTracking.is_active == True,
        )
        .first()
    )

    latest_tracking_log = (
        db.query(ShipmentEtaTrackingLog)
        .filter(ShipmentEtaTrackingLog.import_file_id == import_file_id)
        .order_by(ShipmentEtaTrackingLog.tracking_date.desc(), ShipmentEtaTrackingLog.log_id.desc())
        .first()
    )

    origin_agent_dossier: Optional[OriginAgentDossier] = None
    if booking and any([
        booking.origin_agent_name,
        booking.origin_agent_contact_person,
        booking.origin_agent_email,
        booking.origin_agent_phone,
        booking.empty_pickup_depot,
    ]):
        origin_agent_dossier = OriginAgentDossier(
            origin_agent_name=booking.origin_agent_name,
            contact_person=booking.origin_agent_contact_person,
            email=booking.origin_agent_email,
            phone=booking.origin_agent_phone,
            empty_pickup_depot=booking.empty_pickup_depot,
        )

    cut_offs_dossier: Optional[CutOffDatesDossier] = None
    if booking and any([
        booking.doc_cutoff_date,
        booking.vgm_cutoff_date,
        booking.fcl_cutoff_date,
        booking.dg_cutoff_date,
        booking.earliest_gate_in_date,
    ]):
        cut_offs_dossier = CutOffDatesDossier(
            doc_cutoff_date=booking.doc_cutoff_date.isoformat() if booking.doc_cutoff_date else None,
            vgm_cutoff_date=booking.vgm_cutoff_date.isoformat() if booking.vgm_cutoff_date else None,
            fcl_cutoff_date=booking.fcl_cutoff_date.isoformat() if booking.fcl_cutoff_date else None,
            dg_cutoff_date=booking.dg_cutoff_date.isoformat() if booking.dg_cutoff_date else None,
            earliest_gate_in_date=booking.earliest_gate_in_date.isoformat() if booking.earliest_gate_in_date else None,
        )

    multi_leg_schedule_items: List[MultiLegScheduleItem] = []
    if booking and booking.routing_legs_data and isinstance(booking.routing_legs_data, list) and len(booking.routing_legs_data) > 0:
        for idx, leg in enumerate(booking.routing_legs_data):
            if not isinstance(leg, dict):
                leg = getattr(leg, "__dict__", {}) or {}
            leg_no = int(leg.get("leg_sequence") or leg.get("leg_number") or idx + 1)
            l_type = str(leg.get("leg_type") or ("Mother Vessel" if idx == 0 else "Connecting Vessel"))
            f_port = str(leg.get("pol_port_name") or leg.get("from_port") or leg.get("pol_port_code") or booking.pol_name or imp.port_of_loading or "POL")
            t_port = str(leg.get("pod_port_name") or leg.get("to_port") or leg.get("pod_port_code") or booking.pod_name or imp.port_of_discharge or "POD")
            v_name = leg.get("vessel_name") or booking.vessel_name or imp.vessel_name
            voy_no = leg.get("voyage_number") or booking.voyage_number
            p_dep = leg.get("planned_etd") or leg.get("planned_departure")
            p_arr = leg.get("planned_eta") or leg.get("planned_arrival")
            a_dep = leg.get("actual_atd") or leg.get("actual_departure")
            a_arr = leg.get("actual_ata") or leg.get("actual_arrival")

            p_dep_str = p_dep.isoformat() if hasattr(p_dep, "isoformat") else (str(p_dep) if p_dep else None)
            p_arr_str = p_arr.isoformat() if hasattr(p_arr, "isoformat") else (str(p_arr) if p_arr else None)
            a_dep_str = a_dep.isoformat() if hasattr(a_dep, "isoformat") else (str(a_dep) if a_dep else None)
            a_arr_str = a_arr.isoformat() if hasattr(a_arr, "isoformat") else (str(a_arr) if a_arr else None)

            delay_days = int(leg.get("delay_days", 0) or 0)
            if not delay_days and p_arr_str and a_arr_str:
                try:
                    p_dt = datetime.fromisoformat(p_arr_str[:19])
                    a_dt = datetime.fromisoformat(a_arr_str[:19])
                    delay_days = max(0, (a_dt - p_dt).days)
                except Exception:
                    pass

            st = str(leg.get("status") or ("COMPLETED" if a_arr_str else ("IN_TRANSIT" if a_dep_str else "SCHEDULED")))
            st_upper = st.upper()
            if "COMPLET" in st_upper or "DISCHARG" in st_upper:
                st_ar = "مكتمل ووصل"
            elif "TRANSIT" in st_upper or "SAIL" in st_upper:
                st_ar = "مبحر في البحر"
            elif "LOAD" in st_upper:
                st_ar = "تم الشحن"
            else:
                st_ar = "مجدول"

            multi_leg_schedule_items.append(
                MultiLegScheduleItem(
                    leg_number=leg_no,
                    leg_type=l_type,
                    from_port=f_port,
                    to_port=t_port,
                    vessel_name=v_name,
                    voyage_number=voy_no,
                    planned_departure=p_dep_str,
                    planned_arrival=p_arr_str,
                    actual_departure=a_dep_str,
                    actual_arrival=a_arr_str,
                    delay_days=delay_days,
                    status=st,
                    status_ar=st_ar,
                )
            )
    else:
        # Default single direct route
        p_dep_dt = booking.etd if (booking and booking.etd) else getattr(imp, "departure_date", None)
        p_arr_dt = booking.eta if (booking and booking.eta) else getattr(imp, "required_eta", None)
        a_dep_dt = booking.atd if (booking and booking.atd) else getattr(imp, "actual_departure_date", None)
        a_arr_dt = booking.ata if (booking and booking.ata) else getattr(imp, "actual_arrival_date", None)

        p_dep_str = p_dep_dt.isoformat() if p_dep_dt else None
        p_arr_str = p_arr_dt.isoformat() if p_arr_dt else None
        a_dep_str = a_dep_dt.isoformat() if a_dep_dt else None
        a_arr_str = a_arr_dt.isoformat() if a_arr_dt else None

        delay_d = int(booking.departure_delay_days or 0) if booking else 0
        if not delay_d and p_arr_str and a_arr_str:
            try:
                p_dt = datetime.fromisoformat(p_arr_str[:19])
                a_dt = datetime.fromisoformat(a_arr_str[:19])
                delay_d = max(0, (a_dt - p_dt).days)
            except Exception:
                pass

        st = "COMPLETED" if a_arr_str else ("IN_TRANSIT" if a_dep_str else "SCHEDULED")
        st_ar = "مكتمل ووصل" if a_arr_str else ("مبحر في البحر" if a_dep_str else "مجدول")

        multi_leg_schedule_items.append(
            MultiLegScheduleItem(
                leg_number=1,
                leg_type="Direct Ocean",
                from_port=(booking.pol_name if booking else None) or imp.port_of_loading or "POL",
                to_port=(booking.pod_name if booking else None) or imp.port_of_discharge or "POD",
                vessel_name=(booking.vessel_name if booking else None) or imp.vessel_name,
                voyage_number=(booking.voyage_number if booking else None) or getattr(imp, "voyage_number", None),
                planned_departure=p_dep_str,
                planned_arrival=p_arr_str,
                actual_departure=a_dep_str,
                actual_arrival=a_arr_str,
                delay_days=delay_d,
                status=st,
                status_ar=st_ar,
            )
        )

    carrier_booking_dossier: Optional[CarrierBookingDossier] = None
    if booking or imp.bl_number or imp.booking_no or imp.vessel_name:
        carrier_booking_dossier = CarrierBookingDossier(
            booking_id=booking.booking_id if booking else None,
            booking_code=booking.booking_code if booking else (imp.booking_no or f"BKG-{imp.import_file_id}"),
            booking_confirmation_no=booking.booking_confirmation_no if booking else None,
            bill_of_lading_no=(booking.bill_of_lading_no if booking else None) or imp.bl_number,
            shipping_line_name=(booking.shipping_line_name if booking else None) or getattr(imp, "shipping_line", None) or getattr(imp, "selected_scenario", None),
            freight_forwarder_name=booking.freight_forwarder_name if booking else None,
            shipment_type=booking.shipment_type if booking else (imp.shipment_mode or "Ocean FCL"),
            transport_mode=booking.transport_mode if booking else "SEA_FCL",
            is_direct_route=booking.is_direct_route if (booking and booking.is_direct_route is not None) else True,
            pol_name=(booking.pol_name if booking else None) or imp.port_of_loading,
            pol_terminal_name=booking.pol_terminal_name if booking else None,
            pod_name=(booking.pod_name if booking else None) or imp.port_of_discharge,
            pod_terminal_name=booking.pod_terminal_name if booking else None,
            etd=booking.etd.isoformat() if (booking and booking.etd) else (imp.departure_date.isoformat() if getattr(imp, "departure_date", None) else None),
            eta=booking.eta.isoformat() if (booking and booking.eta) else (imp.required_eta.isoformat() if getattr(imp, "required_eta", None) else None),
            atd=booking.atd.isoformat() if (booking and booking.atd) else (imp.actual_departure_date.isoformat() if getattr(imp, "actual_departure_date", None) else None),
            ata=booking.ata.isoformat() if (booking and booking.ata) else (imp.actual_arrival_date.isoformat() if getattr(imp, "actual_arrival_date", None) else None),
            vessel_name=(booking.vessel_name if booking else None) or imp.vessel_name,
            voyage_number=(booking.voyage_number if booking else None) or getattr(imp, "voyage_number", None),
            origin_agent=origin_agent_dossier,
            cut_offs=cut_offs_dossier,
            multi_leg_schedule=multi_leg_schedule_items,
        )

    sla_follow_up_dt = tracking.last_follow_up_at if tracking else None
    sla_status, sla_badge, sla_hours = compute_72h_sla_status(sla_follow_up_dt)
    safe_sla_hours: Optional[float] = None if (sla_hours is None or math.isinf(sla_hours)) else round(sla_hours, 1)

    vessel_obj = getattr(tracking, "vessel", None) if tracking else None
    carrier_name_for_link = (
        (booking.shipping_line_name if booking and booking.shipping_line_name else None)
        or getattr(imp, "shipping_line", None)
        or getattr(imp, "selected_scenario", None)
        or (getattr(vessel_obj, "shipping_line_name", None) if vessel_obj else None)
    )
    tracking_ref_for_link = (
        (booking.bill_of_lading_no if booking and booking.bill_of_lading_no else None)
        or imp.bl_number
        or (tracking.tracking_code if tracking else None)
        or imp.booking_no
    )
    carrier_deep_link = (
        (tracking.carrier_deep_link if tracking and tracking.carrier_deep_link else None)
        or generate_carrier_deep_link(carrier_name_for_link, tracking_ref_for_link)
    )

    total_drift = 0
    if latest_tracking_log and latest_tracking_log.delay_days:
        total_drift = int(latest_tracking_log.delay_days)
    elif tracking and tracking.delay_hours:
        total_drift = int(round(tracking.delay_hours / 24.0))
    elif booking and booking.departure_delay_days:
        total_drift = int(booking.departure_delay_days)

    iso_type_val = tracking.iso_type if (tracking and tracking.iso_type) else None
    if not iso_type_val:
        if booking and booking.containers_data and isinstance(booking.containers_data, list) and len(booking.containers_data) > 0:
            c0 = booking.containers_data[0]
            if isinstance(c0, dict):
                iso_type_val = c0.get("container_type")
    if not iso_type_val and containers_list:
        iso_type_val = containers_list[0].get("container_type")
    if not iso_type_val:
        iso_type_val = "40' HIGH CUBE"

    cont_no = (
        getattr(imp, "container_number", None)
        or (containers_list[0].get("container_no") if containers_list else None)
    )
    if not cont_no and booking and booking.containers_data and isinstance(booking.containers_data, list) and booking.containers_data:
        c0 = booking.containers_data[0]
        if isinstance(c0, dict):
            cont_no = c0.get("container_no") or c0.get("container_number")

    periodic_tracking_dossier = PeriodicTrackingDossier(
        tracking_id=tracking.tracking_id if tracking else None,
        last_follow_up_at=tracking.last_follow_up_at.isoformat() if tracking and tracking.last_follow_up_at else None,
        next_follow_up_due=tracking.next_follow_up_due.isoformat() if tracking and tracking.next_follow_up_due else None,
        sla_status=sla_status,
        sla_badge=sla_badge,
        sla_hours=safe_sla_hours,
        total_schedule_drift_days=total_drift,
        current_location_status=tracking.current_location_status if (tracking and tracking.current_location_status) else (latest_tracking_log.vessel_location if latest_tracking_log else None),
        equipment_handling_facility=tracking.equipment_handling_facility if tracking else None,
        latest_move=tracking.latest_move if tracking else None,
        iso_type=iso_type_val,
        container_number=cont_no,
        carrier_deep_link=carrier_deep_link,
        remarks=tracking.notes if (tracking and tracking.notes) else (latest_tracking_log.remarks if latest_tracking_log else None),
    )

    req_eta = getattr(imp, "required_eta", None)
    req_eta_dt = None
    if req_eta:
        if isinstance(req_eta, datetime):
            req_eta_dt = req_eta
        elif isinstance(req_eta, date):
            req_eta_dt = datetime.combine(req_eta, datetime.min.time())

    pod_eta_dt = (
        (tracking.estimated_arrival if tracking and tracking.estimated_arrival else None)
        or (booking.eta if booking and booking.eta else None)
        or (latest_tracking_log.current_eta if latest_tracking_log and latest_tracking_log.current_eta else None)
        or req_eta_dt
    )

    site_arrival_dt, site_calc_dict = calculate_site_delivery_arrival(pod_eta_dt)

    site_delivery_dossier = SiteDeliveryEngineDossier(
        estimated_on_site_arrival=site_arrival_dt.isoformat() if site_arrival_dt else (tracking.estimated_site_arrival.isoformat() if tracking and tracking.estimated_site_arrival else None),
        pod_eta=pod_eta_dt.isoformat() if pod_eta_dt else None,
        bank_form4_days=BANK_FORM4_DAYS,
        customs_clearance_days=CUSTOMS_CLEARANCE_DAYS,
        inland_transport_days=INLAND_TRANSPORT_DAYS,
        total_buffer_days=TOTAL_SITE_BUFFER_DAYS,
        formula=site_calc_dict.get("formula", "POD ETA + 5 (Form 4) + 7 (Customs Clearance) + 1 (Inland Transport) = POD ETA + 13 days"),
        drift_days_from_baseline=total_drift,
    )

    return (
        booking,
        carrier_booking_dossier,
        periodic_tracking_dossier,
        site_delivery_dossier,
        sla_status,
        sla_badge,
        safe_sla_hours,
        carrier_deep_link,
        multi_leg_schedule_items,
    )


def build_dossier_sections(
    imp: Any,
    pos: List[Any],
    fob_by_currency: Dict[str, float],
    total_fob_fc: float,
    fob_currency: Optional[str],
    items_detail: List[Any],
    booking: Optional[Any],
    clearance: Optional[Any],
    customs_released: bool,
    customs_declaration_no: Optional[str],
    customs_channel: Optional[str],
    customs_office: Optional[str],
    customs_released_at_str: Optional[str],
    customs_release_permit_no: Optional[str],
    total_customs_paid: float,
    inland: Optional[Any],
    inland_carrier: Optional[str],
    inland_truck: Optional[str],
    inland_driver: Optional[str],
    inland_arrival_str: Optional[str],
    wh: Optional[Any],
    wh_grn_code: Optional[str],
    wh_name: Optional[str],
    wh_acc_qty: float,
    wh_short_qty: float,
    wh_dam_qty: float,
    settlement: Optional[Any],
    settlement_done: bool,
    fin_status: Optional[str],
    inv_count: int,
    actual_landed_egp: float,
    markup_fac: Optional[float],
    var_pct: float,
    containers_returned: bool,
    containers_list: List[Any],
    sla_status: Optional[str],
    sla_badge: Optional[str],
    safe_sla_hours: Optional[float],
    site_delivery_dossier: SiteDeliveryEngineDossier,
    carrier_deep_link: Optional[str],
    multi_leg_schedule_items: List[MultiLegScheduleItem],
) -> List[DossierSectionSummary]:
    """Assembles the 10-Phase Sections Dossier matching exact line-by-line contract."""
    return [
        DossierSectionSummary(
            section_code="SEC-01",
            section_name_en="Phase 1 & 2: Commercial Contract & PO",
            section_name_ar="أمر الشراء والتوريد والتعاقد الخارجي",
            status="COMPLETED" if pos or bool(fob_by_currency) else "PENDING",
            status_ar="مكتمل" if pos or bool(fob_by_currency) else "قيد الانتظار",
            details={
                "po_count": len(pos),
                "total_fob_fc": total_fob_fc,
                "currency": fob_currency,
                "fob_by_currency": fob_by_currency,
                "items_count": len(items_detail),
                "incoterm": imp.incoterm_code or "",
            },
        ),
        DossierSectionSummary(
            section_code="SEC-02",
            section_name_en="Phase 3: Advance Cargo Information (ACID)",
            section_name_ar="التسجيل المسبق للشحنات نافذة ACID",
            status="COMPLETED" if imp.acid_number else "PENDING",
            status_ar="مكتمل ومسجل" if imp.acid_number else "معلق",
            details={
                "acid_number": imp.acid_number,
                "issue_date": str(imp.acid_issue_date or ""),
                "expiry_date": str(imp.acid_expiry_date or ""),
            },
        ),
        DossierSectionSummary(
            section_code="SEC-03",
            section_name_en="Phase 4: Banking Form 4 & Financing",
            section_name_ar="التمويل المصرفي ونموذج 4 وسويفت",
            status="COMPLETED" if imp.form4_no or imp.form4_received_date or imp.swift_no else "PENDING",
            status_ar="معتمد بنكياً" if imp.form4_no or imp.form4_received_date or imp.swift_no else "غير مكتمل",
            details={
                "form4_no": imp.form4_no,
                "form4_date": str(imp.form4_received_date or imp.form4_request_date or ""),
                "swift_no": imp.swift_no,
            },
        ),
        DossierSectionSummary(
            section_code="SEC-04",
            section_name_en="Phase 5: International Freight & Ocean Shipping",
            section_name_ar="الشحن الدولي والخط الملاحي وبوليصة الشحن",
            status="COMPLETED" if (booking and booking.status in ["Confirmed", "Sailed"]) or imp.bl_number or imp.booking_no or imp.vessel_name else "PENDING",
            status_ar="مشحون ومؤكد" if (booking and booking.status in ["Confirmed", "Sailed"]) or imp.bl_number or imp.booking_no or imp.vessel_name else "قيد الانتظار",
            details={
                "booking_id": booking.booking_id if booking else None,
                "booking_code": booking.booking_code if booking else imp.booking_no,
                "booking_confirmation_no": booking.booking_confirmation_no if booking else None,
                "bl_number": (booking.bill_of_lading_no if booking and booking.bill_of_lading_no else None) or imp.bl_number,
                "shipping_line_name": (booking.shipping_line_name if booking else None) or getattr(imp, "shipping_line", None) or getattr(imp, "selected_scenario", None),
                "freight_forwarder_name": booking.freight_forwarder_name if booking else None,
                "vessel_name": (booking.vessel_name if booking and booking.vessel_name else None) or imp.vessel_name,
                "voyage_number": (booking.voyage_number if booking and booking.voyage_number else None) or getattr(imp, "voyage_number", None),
                "port_of_loading": (booking.pol_name if booking and booking.pol_name else None) or imp.port_of_loading,
                "port_of_discharge": (booking.pod_name if booking and booking.pod_name else None) or imp.port_of_discharge,
                "etd": booking.etd.isoformat() if (booking and booking.etd) else (imp.departure_date.isoformat() if getattr(imp, "departure_date", None) else None),
                "eta": booking.eta.isoformat() if (booking and booking.eta) else (imp.required_eta.isoformat() if getattr(imp, "required_eta", None) else None),
                "sla_status": sla_status,
                "sla_badge": sla_badge,
                "sla_hours": safe_sla_hours,
                "estimated_on_site_arrival": site_delivery_dossier.estimated_on_site_arrival,
                "carrier_deep_link": carrier_deep_link,
                "is_direct_route": booking.is_direct_route if (booking and booking.is_direct_route is not None) else True,
                "legs_count": len(multi_leg_schedule_items),
            },
        ),
        DossierSectionSummary(
            section_code="SEC-05",
            section_name_en="Phase 6: Customs Clearance & Form 46",
            section_name_ar="التخليص الجمركي ونموذج 46 والإفراج النهائي",
            status="COMPLETED" if customs_released else ("IN_PROGRESS" if clearance or imp.form46_no else "PENDING"),
            status_ar="مفرج عنه نهائياً" if customs_released else ("جاري التخليص" if clearance or imp.form46_no else "معلق"),
            details={
                "declaration_46_no": customs_declaration_no,
                "channel": customs_channel,
                "customs_office": customs_office,
                "release_permit_no": customs_release_permit_no,
                "total_customs_paid": total_customs_paid,
            },
        ),
        DossierSectionSummary(
            section_code="SEC-06",
            section_name_en="Phase 7: Inland Trucking & Delivery",
            section_name_ar="النقل الداخلي وتوصيل الشاحنات للمخزن",
            status="COMPLETED" if inland_arrival_str or imp.inland_transport_status in ["ARRIVED", "COMPLETED"] else ("IN_PROGRESS" if inland or imp.inland_transport_status == "IN_TRANSIT" else "PENDING"),
            status_ar="تم الوصول والتسليم" if inland_arrival_str or imp.inland_transport_status in ["ARRIVED", "COMPLETED"] else ("جاري النقل" if inland or imp.inland_transport_status == "IN_TRANSIT" else "معلق"),
            details={
                "carrier_name": inland_carrier,
                "truck_plate": inland_truck,
                "driver_name": inland_driver,
                "arrival_date": inland_arrival_str,
            },
        ),
        DossierSectionSummary(
            section_code="SEC-07",
            section_name_en="Phase 8: Warehouse Receiving & GRN",
            section_name_ar="فحص واستلام المستودع وإذن الإضافة GRN",
            status="COMPLETED" if wh else "PENDING",
            status_ar="مستلم بالكامل (GRN)" if wh else "معلق",
            details={
                "grn_code": wh_grn_code,
                "warehouse_name": wh_name,
                "accepted_qty": wh_acc_qty,
                "shortage_qty": wh_short_qty,
                "damaged_qty": wh_dam_qty,
            },
        ),
        DossierSectionSummary(
            section_code="SEC-08",
            section_name_en="Phase 8/9: Empty Container Return & EIR",
            section_name_ar="إعادة الحاويات الفارغة وإيصالات EIR",
            status="COMPLETED" if containers_returned else "PENDING",
            status_ar="تمت الإعادة واستلام EIR" if containers_returned else "معلق",
            details={
                "returned_at": imp.empty_containers_returned_at.isoformat() if imp.empty_containers_returned_at else None,
                "eir_numbers": imp.empty_containers_eir_numbers,
                "depot_name": imp.empty_containers_depot_name,
            },
        ),
        DossierSectionSummary(
            section_code="SEC-09",
            section_name_en="Phase 9: Multi-Party Invoices & Actual Landed Cost",
            section_name_ar="الفواتير متعددة الأطراف وتكلفة الوصول الفعلية",
            status="COMPLETED" if settlement_done or imp.financial_settlement_status == "COST_ALLOCATED" else "IN_PROGRESS",
            status_ar="معتمد وموزع" if settlement_done or imp.financial_settlement_status == "COST_ALLOCATED" else "قيد الاحتساب",
            details={
                "settlement_status": fin_status,
                "invoices_count": inv_count,
                "actual_landed_cost_total_egp": actual_landed_egp,
                "markup_factor": markup_fac,
                "variance_pct": var_pct,
            },
        ),
        DossierSectionSummary(
            section_code="SEC-10",
            section_name_en="Phase 10: Shipment Dossier & Final Archive",
            section_name_ar="الملف الشامل والأرشفة الرقمية والإغلاق الرسمي",
            status="COMPLETED" if imp.dossier_exported_at else "IN_PROGRESS",
            status_ar="مصدّر وجاهز للأرشفة" if imp.dossier_exported_at else "جاهز للتصدير والمراجعة",
            details={
                "exported_at": imp.dossier_exported_at.isoformat() if imp.dossier_exported_at else None,
                "exported_by": imp.dossier_exported_by,
            },
        ),
    ]
