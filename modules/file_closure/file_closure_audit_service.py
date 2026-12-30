"""
Sub-service for pre-closure audit checks, customs release verification,
clearance settlement validation, and 36-date lifecycle audit timeline.
"""
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from .model import ImportFileClosureRecord
from .schemas import (
    ClosurePrecheckResponse,
    MilestoneAuditItem,
    VesselTrackingPulseItem,
    FinancialRadarSummary,
    ShipmentAuditRevisionItem,
    ShipmentAuditTimelineResponse,
)
from . import repository as repo
from .validators import (
    BLOCKING_MESSAGES_AR,
    CLOSURE_STATUS_CLOSED,
    CLOSURE_STATUS_CLOSED_PENDING,
    FILE_CLOSED_STATUSES,
    FILE_STATUS_CLOSED,
    NON_OVERRIDABLE_BLOCKING_KEYS,
    SETTLED_SETTLEMENT_STATUSES,
    ClosureFacts,
    ClosureGate,
    closure_blocked_error,
    evaluate_closure_gate,
)
from .helpers import (
    _get_active_file,
    _party_names,
    _is_closure_task,
    OPEN_TASK_STATUSES,
)
from modules.import_files.model import ImportFile


def _date_str(value: Any) -> Optional[str]:
    if value is None:
        return None
    text_val = str(value).strip()
    return text_val[:10] if text_val else None


def _parse_date(value: Any) -> Optional[datetime]:
    date_part = _date_str(value)
    if not date_part:
        return None
    try:
        return datetime.strptime(date_part, "%Y-%m-%d")
    except ValueError:
        return None


# ==============================================================================
# Gate & Fact evaluation
# ==============================================================================

def _is_open_supplier_refund(item: Dict[str, Any]) -> bool:
    st = (item.get("status") or "").strip().upper()
    stype = str(item.get("settlement_type") or "").strip().upper()
    return (
        st in ("DUE", "REQUESTED", "PENDING")
        or (
            st == "RECEIVED"
            and (
                not item.get("finance_approved_at")
                or not stype
            )
        )
        or (
            st == "CLOSED"
            and stype == "REFUND"
            and not item.get("finance_approved_at")
        )
    )


def _closure_facts(db: Session, imp: ImportFile) -> Tuple[ClosureFacts, Optional[object]]:
    """Load the gate facts. No exception is swallowed: a failing query fails the precheck / close (FC-01)."""
    from modules.supplier_refunds.service import summary_for_file as supplier_refund_summary_for_file

    grns = repo.active_grns(db, imp.import_file_id)
    settlement = repo.latest_active_settlement(db, imp.import_file_id, SETTLED_SETTLEMENT_STATUSES)
    tasks = repo.open_tasks(db, imp.import_file_id, OPEN_TASK_STATUSES)
    open_po_insts = repo.open_po_installments(db, imp)
    refund_summary = supplier_refund_summary_for_file(db, imp.import_file_id)
    open_refunds = [i for i in refund_summary.get("items", []) if _is_open_supplier_refund(i)]
    open_refund_warnings = [
        f"مرتجع مورد مفتوح ({r['refund_code']}): {float(r['amount'] or 0.0):,.2f} {r['currency']} "
        f"على {r.get('bank_name') or 'بنك السويفت'} (سويفت {r['swift_reference_no']}) — الحالة: {r['status']}."
        for r in open_refunds
    ]
    facts = ClosureFacts(
        skipped_stages=list(imp.skipped_stages or []),
        has_final_release_clearance=repo.has_final_release_clearance(db, imp.import_file_id),
        is_customs_released=bool(imp.is_customs_released),
        customs_release_permit_no=imp.customs_release_permit_no,
        customs_released_at=imp.customs_released_at,
        active_grn_count=len(grns),
        locked_grn_count=sum(
            1 for g in grns
            if g.quarantine_lock_active
            and getattr(repo.latest_active_clearance(db, imp.import_file_id), "quarantine_lock", True) is not False
        ),
        has_settled_settlement=settlement is not None,
        actual_landed_cost_egp=float(imp.actual_landed_cost_total_egp or 0.0),
        financial_settlement_status=imp.financial_settlement_status,
        dossier_exported_at=imp.dossier_exported_at,
        shipment_mode=imp.shipment_mode,
        empty_containers_return_status=imp.empty_containers_return_status,
        empty_containers_returned_at=imp.empty_containers_returned_at,
        empty_containers_eir_numbers=imp.empty_containers_eir_numbers,
        acid_number=imp.acid_number,
        form46_no=imp.form46_no,
        form4_no=imp.form4_no,
        cargox_envelope_id=imp.cargox_envelope_id,
        open_operational_task_count=sum(1 for t in tasks if not _is_closure_task(t)),
        open_po_installment_count=len(open_po_insts),
        open_supplier_refund_count=len(open_refunds),
        open_supplier_refund_warnings=open_refund_warnings,
    )
    return facts, settlement


def evaluate_file_closure_gate(db: Session, imp: ImportFile) -> ClosureGate:
    """The single closure rule shared by the precheck and the final close (FC-03)."""
    facts, _ = _closure_facts(db, imp)
    return evaluate_closure_gate(facts)


def enforce_non_overridable_closure_blockers(db: Session, imp: ImportFile) -> None:
    """Fail closed (HTTP 400 FC_CLOSURE_BLOCKED) if any NON_OVERRIDABLE_BLOCKING_KEYS apply.
    Never accepts an override. Shared by early-close (close-shipment) so closure blocker rules
    live in one place with zero duplicated logic.
    """
    facts, _ = _closure_facts(db, imp)
    gate = evaluate_closure_gate(facts)
    hard_keys = [k for k in gate.blocking_keys if k in NON_OVERRIDABLE_BLOCKING_KEYS]
    if not hard_keys:
        return
    hard_reasons = [BLOCKING_MESSAGES_AR[k] for k in hard_keys if k in BLOCKING_MESSAGES_AR]
    if "supplier_refunds_open" in hard_keys and facts.open_supplier_refund_warnings:
        hard_reasons.extend(facts.open_supplier_refund_warnings)
    raise closure_blocked_error(
        ClosureGate(
            checklist=gate.checklist,
            blocking_keys=hard_keys,
            blocking_reasons=hard_reasons,
            warnings=[],
        )
    )


def verify_customs_release_readiness(db: Session, imp: ImportFile) -> Dict[str, Any]:
    """Verify customs clearance final release status and documentation."""
    facts, _ = _closure_facts(db, imp)
    return {
        "has_final_release": facts.has_final_release_clearance,
        "is_customs_released": facts.is_customs_released,
        "release_permit_no": facts.customs_release_permit_no,
        "released_at": facts.customs_released_at,
    }


def verify_clearance_settlement_readiness(db: Session, imp: ImportFile) -> Dict[str, Any]:
    """Validate financial settlement status and landed cost calculation."""
    facts, settlement = _closure_facts(db, imp)
    actual_landed = float(imp.actual_landed_cost_total_egp or 0.0)
    if settlement is not None and getattr(settlement, "total_landed_cost_egp", None) is not None:
        actual_landed = float(settlement.total_landed_cost_egp or 0.0)
    return {
        "has_settled_settlement": facts.has_settled_settlement,
        "actual_landed_cost_egp": actual_landed,
        "financial_settlement_status": facts.financial_settlement_status,
        "settlement_id": getattr(settlement, "settlement_id", None) if settlement else None,
    }


# ==============================================================================
# CLO-04: Pre-closure Audit Check
# ==============================================================================

def get_closure_precheck_service(db: Session, import_file_id: int) -> ClosurePrecheckResponse:
    """
    CLO-04: Live audit gate before official file closure. Same rule as the close itself (FC-03).
    """
    imp = _get_active_file(db, import_file_id)
    company_name, supplier_name = _party_names(imp)

    facts, settlement = _closure_facts(db, imp)
    gate = evaluate_closure_gate(facts)
    # The close re-uses the active (draft) record and its code; otherwise it issues the next yearly code.
    existing = repo.get_closure_by_import_file_id(db, import_file_id)

    actual_landed = float(imp.actual_landed_cost_total_egp or 0.0)
    raw_markup = None
    if settlement is not None:
        actual_landed = float(settlement.total_landed_cost_egp or actual_landed)
        if settlement.average_markup_factor is not None:
            raw_markup = settlement.average_markup_factor
    elif getattr(imp, "actual_landed_cost_calculated_at", None) is not None:
        raw_markup = getattr(imp, "actual_landed_cost_markup_factor", None)
    markup: Optional[float] = float(raw_markup) if raw_markup is not None else None

    blocking_keys = list(gate.blocking_keys)
    blocking_reasons = list(gate.blocking_reasons)
    can_close = gate.can_close
    if imp.status in FILE_CLOSED_STATUSES:
        can_close = False
        if "already_closed" not in blocking_keys:
            blocking_keys.append("already_closed")
        already_closed_msg = BLOCKING_MESSAGES_AR.get("already_closed", "ملف الشحنة مغلق رسمياً بالفعل ولا يمكن إعادة إغلاقه.")
        if already_closed_msg not in blocking_reasons:
            blocking_reasons.append(already_closed_msg)

    from modules.supplier_refunds.service import summary_for_file as supplier_refund_summary_for_file
    refund_summary = supplier_refund_summary_for_file(db, import_file_id)
    open_refunds = [i for i in refund_summary.get("items", []) if _is_open_supplier_refund(i)]

    has_warnings = bool(gate.warnings)
    return ClosurePrecheckResponse(
        import_file_id=imp.import_file_id,
        import_file_code=imp.import_file_code or f"IMP-{imp.import_file_id}",
        company_name=company_name,
        supplier_name=supplier_name,
        can_close=can_close,
        blocking_reasons=blocking_reasons,
        blocking_keys=blocking_keys,
        warnings=gate.warnings,
        checklist_status=gate.checklist,
        actual_landed_cost_egp=actual_landed,
        actual_markup_factor=markup,
        dossier_exported_at=imp.dossier_exported_at,
        dossier_exported_by=imp.dossier_exported_by,
        empty_containers_returned_at=imp.empty_containers_returned_at,
        certificate_code_preview=(
            existing.closure_code if existing is not None else repo.generate_closure_code(db, acquire_lock=False)
        ),
        requires_pending_override=has_warnings,
        suggested_status=(
            CLOSURE_STATUS_CLOSED_PENDING if has_warnings else CLOSURE_STATUS_CLOSED
        ),
        open_supplier_refunds=open_refunds,
    )


# ==============================================================================
# CLO-05: 36-Date Lifecycle Audit Timeline & Meeting Directives Service
# ==============================================================================

def get_shipment_audit_timeline_service(
    db: Session,
    import_file_id: int,
) -> ShipmentAuditTimelineResponse:
    imp = _get_active_file(db, import_file_id)
    company_name, supplier_name = _party_names(imp)

    # 1. Related logistics records
    bkg_row = db.execute(
        text("SELECT * FROM shipment_bookings WHERE import_file_id = :fid"),
        {"fid": import_file_id}
    ).mappings().first()
    bkg = dict(bkg_row) if bkg_row else {}

    clr_row = db.execute(
        text("SELECT * FROM customs_clearance_records WHERE import_file_id = :fid"),
        {"fid": import_file_id}
    ).mappings().first()
    clr = dict(clr_row) if clr_row else {}

    wh_row = db.execute(
        text("SELECT * FROM warehouse_receiving_records WHERE import_file_id = :fid"),
        {"fid": import_file_id}
    ).mappings().first()
    wh = dict(wh_row) if wh_row else {}

    # 2. Timeline snapshots
    snaps_by_code: Dict[str, Dict[str, Any]] = {}
    try:
        snap_rows = db.execute(
            text("SELECT * FROM shipment_timeline_snapshots WHERE import_file_id = :fid ORDER BY phase_number, snapshot_id"),
            {"fid": import_file_id}
        ).mappings().all()
        snaps_by_code = {r["stage_code"]: dict(r) for r in snap_rows}
    except Exception:
        pass

    # 3. Tracking logs
    trk_rows = []
    try:
        trk_rows = db.execute(
            text("SELECT * FROM shipment_eta_tracking_logs WHERE import_file_id = :fid ORDER BY tracking_date ASC"),
            {"fid": import_file_id}
        ).mappings().all()
        if not trk_rows and bkg.get("booking_id"):
            trk_rows = db.execute(
                text("SELECT * FROM shipment_eta_tracking_logs WHERE booking_id = :bid ORDER BY tracking_date ASC"),
                {"bid": bkg["booking_id"]}
            ).mappings().all()
    except Exception:
        pass

    pulse_items: List[VesselTrackingPulseItem] = []
    for idx, trk in enumerate(trk_rows, start=1):
        t_date = str(trk.get("tracking_date") or "")[:16]
        c_eta = str(trk.get("current_eta") or "")[:10]
        pulse_items.append(
            VesselTrackingPulseItem(
                update_seq=idx,
                tracking_date=t_date,
                vessel_location=trk.get("vessel_location") or "",
                current_eta=c_eta,
                delay_days=int(trk.get("delay_days") or 0),
                remarks=trk.get("remarks"),
                is_ata_confirmed=bool(trk.get("is_ata_confirmed")),
            )
        )

    # 4. Financial Radar calculations (real records only; unknown dates stay None)
    carrier_name = bkg.get("shipping_line_name") or getattr(imp, "carrier", None)
    bl_no = bkg.get("bill_of_lading_no") or bkg.get("booking_confirmation_no") or getattr(imp, "bl_number", None)
    pol_name = bkg.get("pol_name") or getattr(imp, "port_of_loading", None)
    pod_name = bkg.get("pod_name") or getattr(imp, "port_of_discharge", None)
    raw_containers = bkg.get("containers_data")
    if isinstance(raw_containers, list) and raw_containers:
        first_type = (raw_containers[0] or {}).get("container_type") if isinstance(raw_containers[0], dict) else None
        containers_summary = f"{len(raw_containers)} x {first_type}" if first_type else f"{len(raw_containers)} containers"
    elif isinstance(raw_containers, str) and raw_containers.strip():
        containers_summary = raw_containers.strip()
    else:
        containers_summary = None

    ata_val = bkg.get("ata") or clr.get("port_arrival_date")
    if not ata_val and pulse_items and pulse_items[-1].is_ata_confirmed:
        ata_val = pulse_items[-1].tracking_date[:10]

    ata_dt = _parse_date(ata_val)
    storage_free_raw = clr.get("free_days_allowed")
    demurrage_free_raw = bkg.get("free_demurrage_days")
    port_storage_free = int(storage_free_raw) if storage_free_raw is not None else int(getattr(imp, "target_free_days", None) or 5)
    demurrage_free = int(demurrage_free_raw) if demurrage_free_raw is not None else int(getattr(imp, "target_free_days", None) or 14)

    storage_start_dt = ata_dt + timedelta(days=port_storage_free) if ata_dt else None
    demurrage_start_dt = ata_dt + timedelta(days=demurrage_free) if ata_dt else None
    expected_wh_dt = _parse_date(bkg.get("expected_warehouse_arrival_date")) or (ata_dt + timedelta(days=9) if ata_dt else None)

    storage_start_str = storage_start_dt.strftime("%Y-%m-%d") if storage_start_dt else None
    demurrage_start_str = demurrage_start_dt.strftime("%Y-%m-%d") if demurrage_start_dt else None
    expected_wh_str = expected_wh_dt.strftime("%Y-%m-%d") if expected_wh_dt else None

    actual_wh_str = _date_str(wh.get("arrival_datetime")) or _date_str(getattr(imp, "inland_actual_arrival_date", None))

    wh_var = 0
    act_wh_dt = _parse_date(actual_wh_str)
    if act_wh_dt and expected_wh_dt:
        wh_var = (act_wh_dt - expected_wh_dt).days

    today_d = date.today()
    storage_rem = max(0, (storage_start_dt.date() - today_d).days) if storage_start_dt and today_d <= storage_start_dt.date() else (0 if storage_start_dt else None)
    demurrage_rem = max(0, (demurrage_start_dt.date() - today_d).days) if demurrage_start_dt and today_d <= demurrage_start_dt.date() else (0 if demurrage_start_dt else None)

    radar = FinancialRadarSummary(
        port_storage_start_date=storage_start_str,
        port_storage_free_days=port_storage_free,
        port_storage_days_remaining=storage_rem,
        port_storage_status=("SAFE" if storage_rem > 3 else ("WARNING_72H" if storage_rem > 0 else "OVERDUE")) if storage_start_dt else "PENDING",
        demurrage_start_date=demurrage_start_str,
        demurrage_free_days=demurrage_free,
        demurrage_days_remaining=demurrage_rem,
        demurrage_status=("SAFE" if demurrage_rem > 3 else ("WARNING" if demurrage_rem > 0 else "OVERDUE")) if demurrage_start_dt else "PENDING",
        expected_warehouse_delivery_date=expected_wh_str,
        actual_warehouse_delivery_date=actual_wh_str,
        warehouse_variance_days=wh_var if expected_wh_dt else None,
        status_overall=("SAFE" if storage_rem is not None and demurrage_rem is not None else "PENDING"),
    )

    # 5. Build Milestones Matrix from snapshots first, then real shipment / booking / clearance records.
    acid_note = None
    if getattr(imp, "acid_number", None):
        acid_note = f"ACID: {imp.acid_number}"
        if getattr(imp, "acid_expiry_date", None):
            acid_note += f" | Expiry: {_date_str(imp.acid_expiry_date)}"

    eir_parts = []
    if getattr(imp, "empty_containers_eir_numbers", None):
        eir_parts.append(f"EIR: {imp.empty_containers_eir_numbers}")
    if getattr(imp, "empty_containers_depot_name", None):
        eir_parts.append(f"Depot: {imp.empty_containers_depot_name}")

    real_milestone_values: Dict[str, Tuple[Any, Any, Optional[str]]] = {
        "MILE_01": (getattr(imp, "file_opening_date", None), getattr(imp, "file_opening_date", None), getattr(imp, "selected_scenario", None)),
        "MILE_02": (None, None, getattr(imp, "hs_code", None)),
        "MILE_03": (None, getattr(imp, "customs_broker_delegated_at", None) or clr.get("delegation_date"), getattr(imp, "customs_broker_delegation_no", None) or clr.get("delegation_number")),
        "MILE_04": (None, None, getattr(imp, "po_number", None)),
        "MILE_05": (None, None, getattr(imp, "swift_no", None)),
        "MILE_06": (None, getattr(imp, "acid_request_date", None), None),
        "MILE_07": (getattr(imp, "required_eta", None), getattr(imp, "acid_issue_date", None), acid_note),
        "MILE_08": (getattr(imp, "cargo_ready_date", None), bkg.get("booking_request_date"), getattr(imp, "booking_no", None)),
        "MILE_09": (None, bkg.get("agent_data_received_date"), bkg.get("origin_agent_name")),
        "MILE_10": (None, bkg.get("agent_data_sent_to_supplier_date"), None),
        "MILE_11": (getattr(imp, "cargo_ready_date", None), bkg.get("booking_confirmation_date"), bkg.get("booking_confirmation_no") or getattr(imp, "booking_no", None)),
        "MILE_12": (bkg.get("etd"), None, None),
        "MILE_13": (getattr(imp, "cargo_ready_date", None), bkg.get("factory_loading_date"), None),
        "MILE_14": (bkg.get("etd"), bkg.get("atd") or bkg.get("shipped_on_board_date"), bkg.get("vessel_name") or getattr(imp, "vessel_name", None)),
        "MILE_15": (None, None, getattr(imp, "bl_number", None) or bkg.get("bill_of_lading_no")),
        "MILE_16": (None, None, None),
        "MILE_17": (None, None, clr.get("goeic_certificate_no")),
        "MILE_18": (None, getattr(imp, "cargox_transferred_at", None), getattr(imp, "cargox_envelope_code", None)),
        "MILE_19": (bkg.get("eta") or getattr(imp, "required_eta", None), ata_val, pod_name),
        "MILE_20": (
            storage_start_str,
            None,
            f"أرضيات الميناء تبدأ بعد {port_storage_free} أيام سماح من الوصول ({storage_start_str})." if storage_start_str else None,
        ),
        "MILE_21": (
            demurrage_start_str,
            None,
            f"غرامات تأخير الحاويات تبدأ من ({demurrage_start_str})." if demurrage_start_str else None,
        ),
        "MILE_22": (None, clr.get("tariff_coding_date"), None),
        "MILE_23": (None, clr.get("bank_link_accepted_date"), None),
        "MILE_24": (None, getattr(imp, "form4_request_date", None), None),
        "MILE_25": (getattr(imp, "required_eta", None), getattr(imp, "form4_received_date", None), getattr(imp, "form4_no", None)),
        "MILE_26": (bkg.get("eta") or getattr(imp, "required_eta", None), getattr(imp, "form46_date", None) or clr.get("declaration_46_date"), getattr(imp, "form46_no", None) or clr.get("declaration_46_no")),
        "MILE_27": (None, clr.get("inspection_date"), clr.get("inspection_yard")),
        "MILE_28": (None, clr.get("inspection_date"), clr.get("inspection_notes")),
        "MILE_29": (None, clr.get("sampling_date"), clr.get("sampling_record_no")),
        "MILE_30": (None, clr.get("quarantine_lifted_date"), clr.get("lab_certificate_number")),
        "MILE_31": (None, clr.get("revised_estimate_date"), clr.get("valuation_uplift_reason")),
        "MILE_32": (None, getattr(imp, "customs_released_at", None) or clr.get("release_date"), getattr(imp, "customs_release_permit_no", None) or clr.get("release_permit_no")),
        "MILE_33": (None, clr.get("nafeza_claim_date"), clr.get("nafeza_claim_number")),
        "MILE_34": (None, clr.get("duty_payment_requested_date"), None),
        "MILE_35": (None, getattr(imp, "customs_duty_payment_date", None) or clr.get("payment_date"), getattr(imp, "customs_duty_receipt_no", None) or clr.get("bank_receipt_no")),
        "MILE_36": (None, clr.get("port_gate_out_date") or getattr(imp, "inland_departure_date", None), getattr(imp, "inland_truck_plate_no", None)),
    }

    raw_definitions = [
        (1, "MILE_01", "دراسة الشحن ومفاضلة عروض النولون", "Freight Quotations & Shipping Study", 1, "5 ساعات", "STEP_01", False),
        (2, "MILE_02", "الدراسة والاستشارة الجمركية الاسترشادية", "Customs Clearance Study & HS Tariff", 1, "7 ساعات", "STEP_02", False),
        (3, "MILE_03", "اعتماد وتفويض المخلص الجمركي للشحنة", "Customs Broker Delegation & E-Mandate", 1, "ساعتان", "STEP_03", False),
        (4, "MILE_04", "طلب سداد الدفعة المقدمة للمورد الأجنبي", "Supplier Advance Payment Request", 2, "5 ساعات", "STEP_04", False),
        (5, "MILE_05", "إصدار السويفت وتأكيد التحويل البنكي", "Bank Swift Issuance & Wire Transfer", 2, "48 ساعة", "STEP_04", False),
        (6, "MILE_06", "طلب الرقم التعريفي المبدئي للشحنة ACID", "Nafeza ACID Filing Request", 3, "ساعة واحدة", "STEP_05", False),
        (7, "MILE_07", "إصدار الرقم التعريفي المعتمد ACID", "Official ACID Number Issuance", 3, "48 ساعة", "STEP_05", False),
        (8, "MILE_08", "تاريخ طلب الحجز الملاحي", "Freight Booking Request Date", 4, "ساعتان", "STEP_06", False),
        (9, "MILE_09", "تاريخ استلام بيانات وكيل الشحن بالمنشأ", "Origin Cargo Agent Details Received", 4, "24 ساعة", "STEP_06", False),
        (10, "MILE_10", "تاريخ إرسال بيانات الوكيل للمورد الأجنبي", "Agent Details Sent to Foreign Supplier", 4, "30 دقيقة", "STEP_06", False),
        (11, "MILE_11", "تاريخ استلام الحجز المؤكد من الخط", "Confirmed Booking Received from Carrier", 4, "24 ساعة", "STEP_06", False),
        (12, "MILE_12", "تاريخ السفر المبدئي المجدول (Initial ETD)", "Initial Scheduled Departure (ETD)", 4, "مرجعي", "STEP_06", False),
        (13, "MILE_13", "التحميل وتعبئة الحاويات بمصنع المورد", "Supplier Factory Stuffing & Dispatch", 4, "24 ساعة", "STEP_07", False),
        (14, "MILE_14", "الشحن الفعلي من ميناء المنشأ (ATD)", "Actual Vessel Departure (ATD / Shipped)", 4, "3 أيام", "STEP_06", False),
        (15, "MILE_15", "مراجعة واعتماد مسودة بوليصة الشحن", "Draft B/L Review & Approval", 5, "6 ساعات", "STEP_08_BL", False),
        (16, "MILE_16", "تاريخ عمل وإصدار شهادة المنشأ", "Certificate of Origin Issuance Date", 5, "24 ساعة", "STEP_08_COO", False),
        (17, "MILE_17", "تاريخ عمل شهادة الفحص النوعي ILAC/COC", "Inspection Certificate Issuance (ILAC)", 5, "48 ساعة", "STEP_08_COC", False),
        (18, "MILE_18", "رفع المستندات المكتملة على CargoX", "Supplier CargoX Envelope Transfer", 5, "3 ساعات", "STEP_10", False),
        (19, "MILE_19", "الوصول الفعلي لميناء الوصول (ATA)", "Actual Vessel Arrival at Destination (ATA)", 6, "17 يوماً", "STEP_13", False),
        (20, "MILE_20", "تاريخ بدء تطبيق رسوم أرضيات الميناء (Storage)", "Port Storage Penalty Start Date", 6, f"سماح {port_storage_free} أيام", "STEP_18", True),
        (21, "MILE_21", "تاريخ بدء تطبيق غرامات الحاوية (Demurrage)", "Carrier Demurrage Penalty Start Date", 6, f"سماح {demurrage_free} يوماً", "STEP_18", True),
        (22, "MILE_22", "ربط الضرائب والتكويد بنظام نافذة", "Nafeza Tariff Coding & Tax Linking", 7, "24 ساعة", "STEP_14", False),
        (23, "MILE_23", "قبول التكويد على نافذة ومطابقة البنك", "Nafeza Coding Approval & Bank Link Accepted", 7, "12 ساعة", "STEP_14", False),
        (24, "MILE_24", "تاريخ تقديم طلب نموذج 4 البنكي", "Bank Form 4 Request Filing Date", 7, "ساعة واحدة", "STEP_12", False),
        (25, "MILE_25", "تاريخ اعتماد واستلام نموذج 4 البنكي", "Bank Form 4 Approval & Receipt Date", 7, "48 ساعة", "STEP_12", False),
        (26, "MILE_26", "تقديم المستندات وقيد إقرار 46 ك.م", "Customs Declaration 46 Submission", 7, "24 ساعة", "STEP_13", False),
        (27, "MILE_27", "الفحص والمعاينة الجمركية المشتركة", "Physical Inspection & Joint Committee", 7, "6 ساعات", "STEP_14", False),
        (28, "MILE_28", "متابعة 1 للإفراج - الكشف الظاهري", "Follow-up 1: Visual Inspection & Seals", 7, "ساعتان", "STEP_14", False),
        (29, "MILE_29", "متابعة 2 للإفراج - سحب العينات المعملية", "Follow-up 2: Laboratory Sampling", 7, "4 ساعات", "STEP_15", False),
        (30, "MILE_30", "متابعة 3 للإفراج - صدور نتائج المعامل", "Follow-up 3: Lab Analysis Results", 7, "24 ساعة", "STEP_15", False),
        (31, "MILE_31", "متابعة 4 للإفراج - المراجعة والتثمين المالي", "Follow-up 4: Customs Valuation Assessment", 7, "3 ساعات", "STEP_16", False),
        (32, "MILE_32", "متابعة 5 للإفراج - إصدار إذن الإفراج النهائي", "Follow-up 5: Final Release & Gate Order", 7, "ساعتان", "STEP_17", False),
        (33, "MILE_33", "تاريخ إصدار المطالبة الجمركية نافذة", "Nafeza Duty Assessment Claim Date", 7, "ساعة واحدة", "STEP_17", False),
        (34, "MILE_34", "تاريخ طلب وتوجيه سداد المطالبة", "Duty Payment Requested Date", 7, "ساعة واحدة", "STEP_17", False),
        (35, "MILE_35", "تاريخ السداد الفعلي للمطالبة الجمركية", "Actual Customs Duty Payment Date", 7, "ساعتان", "STEP_17", False),
        (36, "MILE_36", "تاريخ الخروج والصرف الفعلي من الميناء", "Port Gate-Out / Truck Dispatch Date", 8, "4 ساعات", "STEP_18", False),
    ]

    current_step = getattr(imp, "current_step_code", None)
    milestones: List[MilestoneAuditItem] = []
    for (seq, code, n_ar, n_en, ph, tat, st_code, is_crit) in raw_definitions:
        sn = snaps_by_code.get(st_code)
        def_p, def_a, def_note = real_milestone_values.get(code, (None, None, None))
        p_str = _date_str(def_p)
        a_str = _date_str(def_a)
        v_days = 0
        status_val = "COMPLETED" if a_str else ("IN_PROGRESS" if st_code == current_step else "PENDING")
        note_val = def_note

        if sn and not is_crit:
            if sn.get("planned_date"):
                p_str = str(sn["planned_date"])[:10]
            if sn.get("actual_date"):
                a_str = str(sn["actual_date"])[:10]
            v_days = int(sn.get("variance_days") or 0)
            status_val = sn.get("status") or ("COMPLETED" if a_str else "PENDING")
            if sn.get("delay_reason"):
                note_val = sn["delay_reason"]

        if is_crit:
            status_val = "WATCHPOINT"

        milestones.append(
            MilestoneAuditItem(
                seq=seq,
                code=code,
                name_ar=n_ar,
                name_en=n_en,
                phase_number=ph,
                planned_date=p_str,
                actual_date=a_str,
                variance_days=v_days,
                tat_display=tat,
                status=status_val,
                notes=note_val,
                is_critical_watchpoint=is_crit,
            )
        )

    # Append the 3 Dynamic Deliveries & Container Turn-in
    milestones.append(
        MilestoneAuditItem(
            seq=37,
            code="DYNAMIC_WH_ESTIMATE",
            name_ar="التاريخ المتوقع للوصول للمخزن (محسوب ديناميكياً)",
            name_en="Dynamic Estimated Warehouse Delivery Date",
            phase_number=8,
            planned_date=expected_wh_str,
            actual_date=None,
            variance_days=wh_var,
            tat_display="9 أيام",
            status="TARGET",
            notes=(
                f"الموعد محدث ديناميكياً بناءً على تتبع الباخرة (غرامات الخط تبدأ {radar.demurrage_start_date})."
                if radar.demurrage_start_date else None
            ),
            is_critical_watchpoint=True,
        )
    )
    milestones.append(
        MilestoneAuditItem(
            seq=38,
            code="ACTUAL_WH_ARRIVAL",
            name_ar="التاريخ الفعلي للوصول والتسليم للمخزن (إذن الإضافة GRN)",
            name_en="Actual Warehouse Arrival Date (GRN Intake)",
            phase_number=8,
            planned_date=expected_wh_str,
            actual_date=actual_wh_str,
            variance_days=wh_var,
            tat_display="يوم واحد",
            status="COMPLETED" if actual_wh_str else "IN_PROGRESS",
            notes=getattr(wh, "grn_code", None) or None,
            is_critical_watchpoint=True,
        )
    )
    empty_returned_str = _date_str(getattr(imp, "empty_containers_returned_at", None))
    milestones.append(
        MilestoneAuditItem(
            seq=39,
            code="EMPTY_CONTAINER_RETURN",
            name_ar="تاريخ إعادة الحاويات فارغة للخط الملاحي",
            name_en="Empty Containers Returned to Carrier Depot",
            phase_number=9,
            planned_date=demurrage_start_str,
            actual_date=empty_returned_str,
            variance_days=0,
            tat_display="48 ساعة",
            status="COMPLETED" if empty_returned_str else "PENDING",
            notes=" | ".join(eir_parts) if eir_parts else None,
            is_critical_watchpoint=True,
        )
    )

    # 6. Merge append-only audit revisions linked to this import file (or its core records)
    from sqlalchemy import and_, or_
    from modules.audit_logs.model import AuditLog

    audit_filters = [
        AuditLog.import_file_id == import_file_id,
        and_(AuditLog.entity_type == "ImportFile", AuditLog.entity_id == import_file_id),
    ]
    if bkg.get("booking_id"):
        audit_filters.append(and_(AuditLog.entity_type == "ShipmentBooking", AuditLog.entity_id == bkg["booking_id"]))
    if clr.get("clearance_id"):
        audit_filters.append(and_(AuditLog.entity_type == "CustomsClearanceRecord", AuditLog.entity_id == clr["clearance_id"]))
    if wh.get("receiving_id"):
        audit_filters.append(and_(AuditLog.entity_type == "WarehouseReceivingRecord", AuditLog.entity_id == wh["receiving_id"]))

    audit_rows = (
        db.query(AuditLog)
        .filter(or_(*audit_filters))
        .order_by(AuditLog.performed_at.asc(), AuditLog.log_id.asc())
        .all()
    )
    audit_revisions = [
        ShipmentAuditRevisionItem(
            log_id=row.log_id,
            entity_type=row.entity_type,
            entity_id=row.entity_id,
            action=row.action,
            field_name=row.field_name,
            old_values=row.old_values,
            new_values=row.new_values,
            reason_code=row.reason_code,
            reason_note=row.reason_note,
            changes_summary=row.changes_summary,
            performed_by=row.performed_by,
            performed_at=row.performed_at.isoformat() if row.performed_at else None,
        )
        for row in audit_rows
    ]

    directives = getattr(imp, "notes", None)

    return ShipmentAuditTimelineResponse(
        import_file_id=imp.import_file_id,
        import_file_code=imp.import_file_code or f"IMP-{imp.import_file_id}",
        custom_file_number=getattr(imp, "custom_file_number", None),
        company_name=company_name,
        supplier_name=supplier_name,
        shipping_line_name=carrier_name,
        bill_of_lading_no=bl_no,
        port_of_loading=pol_name,
        port_of_discharge=pod_name,
        containers_summary=containers_summary,
        status=imp.status or "Open",
        financial_radar=radar,
        milestones=milestones,
        vessel_tracking_pulse=pulse_items,
        audit_revisions=audit_revisions,
        meeting_directives=directives,
    )


def update_audit_meeting_directives_service(
    db: Session,
    import_file_id: int,
    directives: str,
    user: str = "System",
) -> Dict[str, Any]:
    imp = _get_active_file(db, import_file_id)
    imp.notes = directives
    imp.updated_by = user
    imp.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(imp)
    return {
        "success": True,
        "import_file_id": imp.import_file_id,
        "meeting_directives": imp.notes,
        "message": "تم حفظ توجيهات ومحضر اجتماع الشحنة بنجاح.",
    }
