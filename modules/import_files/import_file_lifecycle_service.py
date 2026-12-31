"""
Import File Lifecycle Service (ملفات الاستيراد - خدمات دورة حياة الشحنة).

Handles:
- File creation with unique code generation and custom file numbers
- Lifecycle formula computations (progress percent, current module, current stage, next action)
- Stage transitions, early closures, and shipment reopening
- Entity-level cloning (Universal Clone Engine UX-CLONE-011)
- Partial shipment batches (parent-child batch linkage DEV-OPS-04)
- Logistics Freight RFQ data, email template, and WhatsApp inquiry generation
"""

import logging
import re
from datetime import datetime, timezone, date
from typing import List, Optional, Dict, Any, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from fastapi import HTTPException, status

from modules.import_files.schemas import (
    ImportFileCreate,
    ImportFileUpdate,
    CloneImportFileRequest,
    CreatePartialBatchRequest,
    CloseShipmentSubmit,
    ReopenShipmentSubmit,
)
from modules.import_files.model import ImportFile
import modules.import_files.repository as repo
import modules.import_files.validators as validators
from modules.trade_finance import payment_pathway
from modules.audit_logs.service import AuditLogService
from modules.common import cargo_math, enum_codes
from modules.common.record_version import bump_version_only, check_version_precondition, verify_and_bump_version
from modules.common.system_parameters import air_volumetric_kg_per_cbm
from modules.common.system_messages import SysMsg, msg, render_en
from modules.trade_finance import payment_pathway

logger = logging.getLogger(__name__)


STEP_INITIAL_CONFIG = {
    "STEP_01": {
        "module": "BP-001 Receive Purchase Order & Planning",
        "stage": "Phase 1: Import Planning & Feasibility",
        "progress": 15.0,
        "next_action": "Evaluate Shipping Scenarios (BP-007) & Request Freight Quotations (BP-008)",
    },
    "STEP_02": {
        "module": "BP-002 Customs Studies & Tariff Review",
        "stage": "Phase 1 - Planning & Feasibility",
        "progress": 15.0,
        "next_action": "Review Import Regulatory Requirements",
    },
    "STEP_03": {
        "module": "BP-003 Import Regulatory Requirements",
        "stage": "Phase 1 - Planning & Feasibility",
        "progress": 20.0,
        "next_action": "Prepare Financial Approval Request",
    },
    "STEP_04": {
        "module": "BP-004 Finance Approvals & Budget",
        "stage": "Phase 2 - Shipment Initiation",
        "progress": 25.0,
        "next_action": "Issue Advance Payment & Request ACID",
    },
    "STEP_05": {
        "module": "BP-005 ACID Operations",
        "stage": "Phase 2 - Shipment Initiation",
        "progress": 30.0,
        "next_action": "Confirm ACID & Proceed to Freight Booking",
    },
    "STEP_06": {
        "module": "BP-006 Freight Booking",
        "stage": "Phase 3 - Booking & Doc Prep",
        "progress": 40.0,
        "next_action": "Confirm Shipping Line Booking & Review Draft BL",
    },
    "STEP_07": {
        "module": "BP-007 Freight Allocations",
        "stage": "Phase 3 - Booking & Doc Prep",
        "progress": 45.0,
        "next_action": "Audit Draft BL & Commercial Invoices",
    },
    "STEP_08": {
        "module": "BP-008 Draft Docs Review",
        "stage": "Phase 3 - Booking & Doc Prep",
        "progress": 50.0,
        "next_action": "Obtain Customs Approval on Draft Documents",
    },
    "STEP_08_PO": {
        "module": "BP-008.1 PO & Packing Reconciliation",
        "stage": "Phase 3 - Booking & Doc Prep",
        "progress": 48.0,
        "next_action": "Audit Commercial Invoice & Packing List vs PO",
    },
    "STEP_08_BL": {
        "module": "BP-008.2 Draft B/L Review & Approval",
        "stage": "Phase 3 - Booking & Doc Prep",
        "progress": 50.0,
        "next_action": "Review Draft B/L with Carrier & Issue Revisions",
    },
    "STEP_08_MATCH": {
        "module": "BP-008.3 Smart Invoice vs B/L Match",
        "stage": "Phase 3 - Booking & Doc Prep",
        "progress": 52.0,
        "next_action": "Verify Field Matching between Invoice & B/L",
    },
    "STEP_08_COO": {
        "module": "BP-008.4 Draft COO & EUR.1 Review",
        "stage": "Phase 3 - Booking & Doc Prep",
        "progress": 54.0,
        "next_action": "Audit Certificate of Origin & Preferential Trade Rules",
    },
    "STEP_08_COC": {
        "module": "BP-008.5 Draft Inspection Review",
        "stage": "Phase 3 - Booking & Doc Prep",
        "progress": 55.0,
        "next_action": "Audit Pre-shipment Inspection & Conformity Certificates",
    },
    "STEP_09": {
        "module": "BP-009 Docs Customs Approval",
        "stage": "Phase 3 - Booking & Doc Prep",
        "progress": 55.0,
        "next_action": "Upload Digital Documents to CargoX",
    },
    "STEP_10": {
        "module": "BP-010 CargoX Follow-up / Upload",
        "stage": "Phase 4 - Digital & Banking",
        "progress": 60.0,
        "next_action": "Collect Original Documents & Process Form 4",
    },
    "STEP_11": {
        "module": "BP-011 Originals Collection",
        "stage": "Phase 4 - Digital & Banking",
        "progress": 65.0,
        "next_action": "Submit Documents to Bank for Form 4",
    },
    "STEP_12": {
        "module": "BP-012 Bank Form 4",
        "stage": "Phase 4 - Digital & Banking",
        "progress": 70.0,
        "next_action": "Register Customs Declaration 46 K.M.",
    },
    "STEP_13": {
        "module": "BP-013 Customs Declaration 46",
        "stage": "Phase 5 - Port Operations & Clearance",
        "progress": 75.0,
        "next_action": "Customs Valuation, Inspection & Sampling",
    },
    "STEP_14": {
        "module": "BP-014 Clearance Follow-up",
        "stage": "Phase 5 - Port Operations & Clearance",
        "progress": 78.0,
        "next_action": "Inspect Cargo & Settle Customs Taxes",
    },
    "STEP_15": {
        "module": "BP-015 Drawing Samples",
        "stage": "Phase 5 - Port Operations & Clearance",
        "progress": 80.0,
        "next_action": "Track Regulatory & Lab Sample Test Results",
    },
    "STEP_16": {
        "module": "BP-016 Cargo Discrepancy",
        "stage": "Phase 5 - Port Operations & Clearance",
        "progress": 82.0,
        "next_action": "Verify Cargo Quantities & Reconcile Discrepancies",
    },
    "STEP_17": {
        "module": "BP-017 Final Customs Calculation",
        "stage": "Phase 5 - Port Operations & Clearance",
        "progress": 85.0,
        "next_action": "Pay Customs Duties & Release Cargo from Port",
    },
    "STEP_18": {
        "module": "BP-018 Demurrage & Detention",
        "stage": "Phase 5 - Port Operations & Clearance",
        "progress": 88.0,
        "next_action": "Track Container Demurrage & Free Time Expiry",
    },
    "STEP_19": {
        "module": "BP-019 Warehouse Receiving GRN",
        "stage": "Phase 6 - Inbound & Final Closure",
        "progress": 90.0,
        "next_action": "Inspect Received Goods & Settle Landed Cost",
    },
    "STEP_20": {
        "module": "BP-020 Landed Cost Settlement",
        "stage": "Phase 6 - Inbound & Final Closure",
        "progress": 95.0,
        "next_action": "Audit Landed Cost Breakdown & Issue Closure Certificate",
    },
    "STEP_21": {
        "module": "BP-021 Import File Final Closure",
        "stage": "Phase 6 - Inbound & Final Closure",
        "progress": 100.0,
        "next_action": "Archive Import File",
    },
}


# NA_* system message code of each STEP_INITIAL_CONFIG next action (English render = the legacy text).
STEP_INITIAL_NEXT_ACTION_CODES = {
    "STEP_01": "NA_EVALUATE_SCENARIOS_REQUEST_QUOTES",
    "STEP_02": "NA_REVIEW_REGULATORY_REQUIREMENTS",
    "STEP_03": "NA_PREPARE_FINANCIAL_APPROVAL",
    "STEP_04": "NA_ISSUE_ADVANCE_PAYMENT_REQUEST_ACID",
    "STEP_05": "NA_CONFIRM_ACID_PROCEED_BOOKING",
    "STEP_06": "NA_CONFIRM_BOOKING_REVIEW_DRAFT_BL",
    "STEP_07": "NA_AUDIT_DRAFT_BL_INVOICES",
    "STEP_08": "NA_OBTAIN_CUSTOMS_APPROVAL_DRAFTS",
    "STEP_08_PO": "NA_AUDIT_INVOICE_PACKING_VS_PO",
    "STEP_08_BL": "NA_REVIEW_DRAFT_BL_WITH_CARRIER",
    "STEP_08_MATCH": "NA_VERIFY_INVOICE_BL_MATCH",
    "STEP_08_COO": "NA_AUDIT_COO_PREFERENTIAL",
    "STEP_08_COC": "NA_AUDIT_INSPECTION_CERTIFICATES",
    "STEP_09": "NA_UPLOAD_DOCS_TO_CARGOX",
    "STEP_10": "NA_COLLECT_ORIGINALS_FORM4",
    "STEP_11": "NA_SUBMIT_DOCS_BANK_FORM4",
    "STEP_12": "NA_REGISTER_DECLARATION_46",
    "STEP_13": "NA_VALUATION_INSPECTION_SAMPLING",
    "STEP_14": "NA_INSPECT_CARGO_SETTLE_TAXES",
    "STEP_15": "NA_TRACK_LAB_RESULTS",
    "STEP_16": "NA_VERIFY_QUANTITIES_DISCREPANCIES",
    "STEP_17": "NA_PAY_DUTIES_RELEASE_CARGO",
    "STEP_18": "NA_TRACK_DEMURRAGE_FREE_TIME",
    "STEP_19": "NA_INSPECT_GOODS_SETTLE_LANDED_COST",
    "STEP_20": "NA_AUDIT_LANDED_COST_CLOSURE",
    "STEP_21": "NA_ARCHIVE_IMPORT_FILE",
}


# Courier express volumetric convention (L x W x H cm / 5000). Not the air factor; kept as is.

# 9 Canonical Shipment Modalities (Axis 1 Architectural Standards)
MODALITY_SEA_FCL = "SEA_FCL"
MODALITY_SEA_LCL = "SEA_LCL"
MODALITY_SEA_LCL_COMMERCIAL = "SEA_LCL_COMMERCIAL"
MODALITY_SEA_LCL_EXEMPT = "SEA_LCL_EXEMPT"
MODALITY_AIR_EXEMPT = "AIR_EXEMPT"
MODALITY_AIR_COMMERCIAL = "AIR_COMMERCIAL"
MODALITY_COURIER_EXEMPT = "COURIER_EXEMPT"
MODALITY_COURIER_COMMERCIAL = "COURIER_COMMERCIAL"
MODALITY_SEA_BULK = "SEA_BULK"
MODALITY_LAND_ROAD = "LAND_ROAD"

CANONICAL_MODALITIES = [
    MODALITY_SEA_FCL,
    MODALITY_SEA_LCL,
    MODALITY_SEA_LCL_COMMERCIAL,
    MODALITY_SEA_LCL_EXEMPT,
    MODALITY_AIR_EXEMPT,
    MODALITY_AIR_COMMERCIAL,
    MODALITY_COURIER_EXEMPT,
    MODALITY_COURIER_COMMERCIAL,
    MODALITY_SEA_BULK,
    MODALITY_LAND_ROAD,
]

# Canonical skipped stages by modality based on Egyptian Customs Law 207/2020 & ACI rules:
MODALITY_SKIPPED_STAGES = {
    "SEA_FCL": [
        "STEP_CFS_STRIPPING",
        "STEP_AIR_AWB_REVIEW",
        "STEP_AIRPORT_STORAGE",
        "STEP_COURIER_TRACKING",
        "STEP_CHARTER_PARTY",
        "STEP_ROAD_BORDER",
    ],
    "SEA_LCL": [
        "STEP_CONTAINER_DEPOSIT",
        "STEP_EMPTY_RETURN",
        "STEP_CONTAINER_DEMURRAGE",
        "STEP_CONTAINER_SEAL",
        "STEP_AIR_AWB_REVIEW",
        "STEP_AIRPORT_STORAGE",
        "STEP_CHARTER_PARTY",
        "STEP_ROAD_BORDER",
    ],
    "SEA_LCL_COMMERCIAL": [
        "STEP_CONTAINER_DEPOSIT",
        "STEP_EMPTY_RETURN",
        "STEP_CONTAINER_DEMURRAGE",
        "STEP_CONTAINER_SEAL",
        "STEP_AIR_AWB_REVIEW",
        "STEP_AIRPORT_STORAGE",
        "STEP_CHARTER_PARTY",
        "STEP_ROAD_BORDER",
    ],
    "SEA_LCL_EXEMPT": [
        "STEP_CONTAINER_DEPOSIT",
        "STEP_EMPTY_RETURN",
        "STEP_CONTAINER_DEMURRAGE",
        "STEP_CONTAINER_SEAL",
        "STEP_AIR_AWB_REVIEW",
        "STEP_AIRPORT_STORAGE",
        "STEP_CHARTER_PARTY",
        "STEP_ROAD_BORDER",
    ],
    "AIR_EXEMPT": [
        "STEP_05",
        "STEP_10",
        "STEP_12",
        "STEP_08_BL",
        "STEP_CONTAINER_TRACKING",
        "STEP_CONTAINER_DEPOSIT",
        "STEP_EMPTY_RETURN",
        "STEP_LINE_DEMURRAGE",
        "STEP_CFS_STRIPPING",
        "STEP_CHARTER_PARTY",
        "STEP_ROAD_BORDER",
    ],
    "AIR_COMMERCIAL": [
        "STEP_08_BL",
        "STEP_CONTAINER_TRACKING",
        "STEP_CONTAINER_DEPOSIT",
        "STEP_EMPTY_RETURN",
        "STEP_CFS_STRIPPING",
        "STEP_LINE_DEMURRAGE",
        "STEP_CHARTER_PARTY",
        "STEP_ROAD_BORDER",
    ],
    "COURIER_EXEMPT": [
        "STEP_05",
        "STEP_10",
        "STEP_12",
        "STEP_08_BL",
        "STEP_08_PO",
        "STEP_CONTAINER_TRACKING",
        "STEP_CONTAINER_DEPOSIT",
        "STEP_EMPTY_RETURN",
        "STEP_CFS_STRIPPING",
        "STEP_LINE_DEMURRAGE",
        "STEP_INLAND_TRUCKING",
        "STEP_CHARTER_PARTY",
        "STEP_ROAD_BORDER",
    ],
    "COURIER_COMMERCIAL": [
        "STEP_08_BL",
        "STEP_CONTAINER_TRACKING",
        "STEP_CONTAINER_DEPOSIT",
        "STEP_EMPTY_RETURN",
        "STEP_CFS_STRIPPING",
        "STEP_LINE_DEMURRAGE",
        "STEP_CHARTER_PARTY",
        "STEP_ROAD_BORDER",
    ],
    "SEA_BULK": [
        "STEP_CONTAINER_TRACKING",
        "STEP_CONTAINER_DEPOSIT",
        "STEP_EMPTY_RETURN",
        "STEP_CONTAINER_SEAL",
        "STEP_CONTAINER_DEMURRAGE",
        "STEP_CFS_STRIPPING",
        "STEP_AIR_AWB_REVIEW",
        "STEP_AIRPORT_STORAGE",
        "STEP_COURIER_TRACKING",
        "STEP_ROAD_BORDER",
    ],
    "LAND_ROAD": [
        "STEP_05",
        "STEP_10",
        "STEP_VESSEL_TRACKING",
        "STEP_CONTAINER_DEPOSIT",
        "STEP_EMPTY_RETURN",
        "STEP_AIR_AWB_REVIEW",
        "STEP_AIRPORT_STORAGE",
        "STEP_CFS_STRIPPING",
        "STEP_CHARTER_PARTY",
    ],
}

CANONICAL_STEP_CODES = [
    "STEP_01", "STEP_02", "STEP_03", "STEP_04", "STEP_05",
    "STEP_06", "STEP_07",
    "STEP_08_PO", "STEP_08_BL", "STEP_08_MATCH", "STEP_08_COO", "STEP_08_COC",
    "STEP_09", "STEP_10",
    "STEP_11", "STEP_12", "STEP_13", "STEP_14", "STEP_15",
    "STEP_16", "STEP_17", "STEP_18", "STEP_19", "STEP_20", "STEP_21"
]


def auto_detect_modality(is_courier: bool, total_weight_kg: float, total_fob_usd: float) -> str:
    """
    Returns COURIER_EXEMPT or AIR_EXEMPT if total_weight_kg < 50.0 and total_fob_usd < 2000.0,
    otherwise returns COURIER_COMMERCIAL or AIR_COMMERCIAL.
    """
    weight = float(total_weight_kg or 0.0)
    fob = float(total_fob_usd or 0.0)
    is_exempt = (weight < 50.0 and fob < 2000.0)
    if is_courier:
        return MODALITY_COURIER_EXEMPT if is_exempt else MODALITY_COURIER_COMMERCIAL
    else:
        return MODALITY_AIR_EXEMPT if is_exempt else MODALITY_AIR_COMMERCIAL


def resolve_skipped_stages_for_modality(
    modality: str,
    acid_requirement: Optional[str] = None,
) -> List[str]:
    """
    Accurately maps each modality to its legal skipped steps based on Egyptian Customs Law 207/2020 & ACI rules:
    - SEA_FCL
    - SEA_LCL (and SEA_LCL_COMMERCIAL / SEA_LCL_EXEMPT)
    - AIR_EXEMPT
    - AIR_COMMERCIAL
    - COURIER_EXEMPT
    - COURIER_COMMERCIAL
    - SEA_BULK
    - LAND_ROAD
    """
    norm = (modality or "").strip().upper().replace(" ", "_").replace("-", "_")

    if norm in MODALITY_SKIPPED_STAGES:
        steps = list(MODALITY_SKIPPED_STAGES[norm])
    elif "BULK" in norm:
        steps = list(MODALITY_SKIPPED_STAGES["SEA_BULK"])
    elif "ROAD" in norm or "LAND" in norm or "CMR" in norm:
        steps = list(MODALITY_SKIPPED_STAGES["LAND_ROAD"])
    elif "COURIER" in norm or "EXPRESS" in norm:
        if acid_requirement == "EXEMPT_POSTAL" or "EXEMPT" in norm:
            steps = list(MODALITY_SKIPPED_STAGES["COURIER_EXEMPT"])
        else:
            steps = list(MODALITY_SKIPPED_STAGES["COURIER_COMMERCIAL"])
    elif "AIR" in norm:
        if acid_requirement == "EXEMPT_POSTAL" or "EXEMPT" in norm:
            steps = list(MODALITY_SKIPPED_STAGES["AIR_EXEMPT"])
        else:
            steps = list(MODALITY_SKIPPED_STAGES["AIR_COMMERCIAL"])
    elif "LCL" in norm:
        if "EXEMPT" in norm:
            steps = list(MODALITY_SKIPPED_STAGES["SEA_LCL_EXEMPT"])
        else:
            steps = list(MODALITY_SKIPPED_STAGES["SEA_LCL"])
    else:
        steps = list(MODALITY_SKIPPED_STAGES["SEA_FCL"])

    if acid_requirement == "EXEMPT_POSTAL":
        for st in ["STEP_05", "STEP_10", "STEP_12"]:
            if st not in steps:
                steps.append(st)

    return steps


def detect_modality_from_fields(
    shipment_mode: Optional[str],
    shipment_sub_mode: Optional[str] = None,
    courier_operator: Optional[str] = None,
    total_weight_kg: float = 0.0,
    total_fob_usd: float = 0.0,
    acid_requirement: Optional[str] = None,
) -> str:
    """
    Resolves canonical modality string from shipment mode/sub-mode and cargo parameters.
    """
    mode_str = (shipment_mode or "").strip().upper().replace(" ", "_").replace("-", "_")
    sub_str = (shipment_sub_mode or "").strip().upper().replace(" ", "_").replace("-", "_")

    if mode_str in MODALITY_SKIPPED_STAGES:
        return mode_str

    is_courier = bool(
        courier_operator
        or "COURIER" in mode_str
        or "COURIER" in sub_str
        or "EXPRESS" in mode_str
        or "EXPRESS" in sub_str
        or "بريد" in (shipment_mode or "")
    )
    is_air = bool(
        is_courier
        or "AIR" in mode_str
        or "AIR" in sub_str
        or "جوي" in (shipment_mode or "")
    )

    if is_courier or is_air:
        if acid_requirement == "EXEMPT_POSTAL":
            return MODALITY_COURIER_EXEMPT if is_courier else MODALITY_AIR_EXEMPT
        elif acid_requirement == "MANDATORY" and (
            total_fob_usd is None or (total_weight_kg == 0.0 and total_fob_usd == 0.0)
        ):
            return MODALITY_COURIER_COMMERCIAL if is_courier else MODALITY_AIR_COMMERCIAL
        return auto_detect_modality(is_courier=is_courier, total_weight_kg=total_weight_kg, total_fob_usd=total_fob_usd or 0.0)

    if "BULK" in mode_str or "صب" in (shipment_mode or ""):
        return MODALITY_SEA_BULK
    if "LAND" in mode_str or "ROAD" in mode_str or "TRUCK" in mode_str or "CMR" in mode_str or "بري" in (shipment_mode or ""):
        return MODALITY_LAND_ROAD
    if "LCL" in mode_str:
        return MODALITY_SEA_LCL_EXEMPT if "EXEMPT" in mode_str else MODALITY_SEA_LCL

    return MODALITY_SEA_FCL


def get_next_unskipped_step(
    current_step: str,
    skipped_stages: Optional[List[str]] = None,
) -> Optional[str]:
    """
    Returns the next unskipped canonical step after current_step.
    Traverses CANONICAL_STEP_CODES sequentially, skipping any step in skipped_stages.
    Returns None if no subsequent unskipped step exists.
    """
    skipped_set = set(skipped_stages or [])
    norm_current = "STEP_08_PO" if current_step == "STEP_08" else current_step

    if norm_current not in CANONICAL_STEP_CODES:
        return None

    curr_idx = CANONICAL_STEP_CODES.index(norm_current)
    for next_step in CANONICAL_STEP_CODES[curr_idx + 1:]:
        if next_step not in skipped_set:
            return next_step
    return None


def resolve_unskipped_step(
    step_code: str,
    skipped_stages: Optional[List[str]] = None,
) -> str:
    """
    If step_code is not in skipped_stages, returns step_code.
    Otherwise returns the first unskipped subsequent canonical step, or step_code if none found.
    """
    skipped_set = set(skipped_stages or [])
    norm_step = "STEP_08_PO" if step_code == "STEP_08" else step_code
    if norm_step not in skipped_set:
        return norm_step
    next_unskipped = get_next_unskipped_step(norm_step, skipped_stages)
    return next_unskipped or norm_step


def calculate_progress_percent(
    completed_steps: Optional[Any] = None,
    current_step: Optional[str] = None,
    skipped_stages: Optional[List[str]] = None,
    status_str: Optional[str] = None,
) -> float:
    """
    Computes progress percent based on canonical milestone weights from STEP_INITIAL_CONFIG.
    """
    if (status_str or "").strip().lower() in ("closed", "archived") or current_step == "STEP_21":
        return 100.0

    if current_step:
        norm_step = "STEP_08_PO" if current_step == "STEP_08" else current_step
        if norm_step in STEP_INITIAL_CONFIG:
            return float(STEP_INITIAL_CONFIG[norm_step]["progress"])

    if completed_steps is not None:
        completed_set = set(completed_steps)
        if "STEP_21" in completed_set:
            return 100.0
        best_progress = 15.0
        for s in completed_set:
            norm_s = "STEP_08_PO" if s == "STEP_08" else s
            if norm_s in STEP_INITIAL_CONFIG:
                best_progress = max(best_progress, float(STEP_INITIAL_CONFIG[norm_s]["progress"]))
        return best_progress

    return 15.0

COURIER_KG_PER_CBM = 200.0


def _next_action_fields(message: SysMsg) -> Dict[str, Any]:
    """``next_action`` (English render) + ``next_action_code`` / ``next_action_params`` for an update dict."""
    return {
        "next_action": render_en(message.code, message.params, "action"),
        "next_action_code": message.code,
        "next_action_params": dict(message.params),
    }


def _phase_action(code: str, phase_text: Optional[str]) -> SysMsg:
    """``code`` with the lifecycle ``phase_id`` parsed from a client phase reference ('Phase 5', 'PHASE-5: ...'),
    or ``<code>_GENERIC`` when no known phase can be read from it."""
    phase_id, _ = enum_codes.parse_stage_reference(phase_text)
    if phase_id is not None and 1 <= phase_id <= 6:
        return msg(code, phase_id=phase_id)
    return msg(f"{code}_GENERIC")


def compute_file_formulas(
    form46_no: Optional[str] = None,
    form4_no: Optional[str] = None,
    swift_no: Optional[str] = None,
    selected_scenario: Optional[str] = None,
    status_str: str = "Open",
    initial_step: Optional[str] = None,
    skipped_stages: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Computes Formula values for Current Module, Current Stage, Progress %, and Next Action.
    """
    if status_str == "Closed" or status_str == "Archived":
        return {
            "current_module": "BP-040 Close Import File & Historical Archive",
            "current_stage": "Phase 10: Import File Closure",
            "progress_percent": 100.0,
            **_next_action_fields(msg("NA_FILE_FULLY_CLOSED_ARCHIVED")),
        }

    if form46_no and form46_no.strip():
        return {
            "current_module": "BP-019 Prepare Customs Declaration 46",
            "current_stage": "Phase 3: Import Documentation & ACI",
            "progress_percent": 65.0,
            **_next_action_fields(msg("NA_CUSTOMS_INSPECTION_DUTY_SETTLEMENT")),
        }

    if (form4_no and form4_no.strip()) or (swift_no and swift_no.strip()):
        return {
            "current_module": "BP-015 Process Form 4 / Form 9 / L/C",
            "current_stage": "Phase 3: Import Documentation & ACI",
            "progress_percent": 50.0,
            **_next_action_fields(msg("NA_UPLOAD_CARGOX_PREPARE_DECLARATION_46")),
        }

    if selected_scenario and selected_scenario.strip():
        return {
            "current_module": "BP-007 Evaluate Shipping Scenarios",
            "current_stage": "Phase 1: Import Planning & Feasibility",
            "progress_percent": 25.0,
            **_next_action_fields(msg("NA_CREATE_PAYMENT_REQUEST_FORM4")),
        }

    # If starting from a specific custom step (e.g. STEP_13 or STEP_06)
    if initial_step and initial_step in STEP_INITIAL_CONFIG and initial_step != "STEP_01":
        cfg = STEP_INITIAL_CONFIG[initial_step]
        return {
            "current_module": cfg["module"],
            "current_stage": cfg["stage"],
            "progress_percent": cfg["progress"],
            "next_action": cfg["next_action"],
            "next_action_code": STEP_INITIAL_NEXT_ACTION_CODES.get(initial_step, "NA_CONFIRM_ACID_PROCEED_BOOKING"),
            "next_action_params": None,
        }

    # Default starting step STEP_01
    return {
        "current_module": "BP-001 Receive Purchase Order & Planning",
        "current_stage": "Phase 1: Import Planning & Feasibility",
        "progress_percent": 15.0,
        **_next_action_fields(msg("NA_EVALUATE_SCENARIOS_REQUEST_QUOTES")),
    }




def evaluate_acid_requirement(
    shipment_mode: Optional[str],
    shipment_sub_mode: Optional[str] = None,
    gross_weight_kg: Optional[float] = 0.0,
    customs_value_usd: Optional[float] = 0.0,
) -> Tuple[str, str]:
    """
    Evaluates ACID filing requirement based on Egyptian Customs Law 207/2020:
    - Ocean shipments always MANDATORY.
    - Air & Express Courier:
      - If Gross Weight > 50.0 kg OR Total Customs Value (USD) > 2000.0 USD:
        acid_requirement = "MANDATORY"
        acid_exemption_reason = "Exceeds courier threshold: weight > 50kg or value > $2000"
      - If Gross Weight <= 50.0 kg AND Total Customs Value (USD) <= 2000.0 USD:
        acid_requirement = "EXEMPT_POSTAL"
        acid_exemption_reason = "Postal parcel under 50kg and $2000 (Article 1, Customs Law 207/2020)"
    """
    mode_str = (shipment_mode or "").strip().lower()
    sub_mode_str = (shipment_sub_mode or "").strip().lower()
    weight = float(gross_weight_kg or 0.0)

    # Ocean shipments are always mandatory
    if "sea" in mode_str or "ocean" in mode_str or mode_str in ["fcl", "lcl"]:
        return "MANDATORY", "Ocean shipments require mandatory ACID"

    # Fail closed: unknown / unconvertible customs value (e.g. mixed or missing currencies)
    if customs_value_usd is None:
        return (
            "MANDATORY",
            "Customs value unavailable (mixed or unknown invoice currencies); ACID is mandatory",
        )

    value = float(customs_value_usd or 0.0)

    # Air Freight & Express Courier
    if weight > 50.0 or value > 2000.0:
        return "MANDATORY", "Exceeds courier threshold: weight > 50kg or value > $2000"
    else:
        return "EXEMPT_POSTAL", "Postal parcel under 50kg and $2000 (Article 1, Customs Law 207/2020)"


def validate_acid_stage_gate(file_rec: Any, step_code: Optional[str] = None) -> None:
    """
    Stage Gate: Enforce valid 19-digit ACID number before advancing past STEP_05.
    If acid_requirement == "MANDATORY":
        Requires a valid 19-digit numeric acid_number.
    If acid_requirement == "EXEMPT_POSTAL":
        Permitted without acid_number (bypassed under Customs Law 207/2020).
    """
    acid_req = getattr(file_rec, "acid_requirement", "MANDATORY") if not isinstance(file_rec, dict) else file_rec.get("acid_requirement", "MANDATORY")
    if acid_req == "EXEMPT_POSTAL":
        return

    acid_num = getattr(file_rec, "acid_number", None) if not isinstance(file_rec, dict) else file_rec.get("acid_number")
    clean_acid = str(acid_num).strip() if acid_num else ""
    is_valid = bool(clean_acid and len(clean_acid) == 19 and clean_acid.isdigit())
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot advance past STEP_05: Valid 19-digit ACID number is mandatory for non-exempt shipments.",
        )


def _extract_weight_and_value(
    packing_lists: Optional[List[Dict[str, Any]]],
    invoices: Optional[List[Dict[str, Any]]],
    estimated_cost: Optional[float] = 0.0,
) -> Tuple[float, Optional[float]]:
    from decimal import Decimal
    from modules.financial_settlement.commercial_value import invoice_value

    weight = 0.0
    if packing_lists:
        for pl in packing_lists:
            if isinstance(pl, dict):
                weight += float(pl.get("gross_weight_kg") or 0.0)

    val_dec = Decimal("0")
    currencies = set()
    if invoices:
        for inv in invoices:
            if isinstance(inv, dict):
                raw_curr = inv.get("currency")
                if raw_curr and str(raw_curr).strip():
                    currencies.add(str(raw_curr).strip().upper())
                else:
                    currencies.add("UNKNOWN")
                val_dec += invoice_value(inv).goods
    if len(currencies) > 1 or "UNKNOWN" in currencies:
        logger.warning(
            "Mixed or unknown invoice currencies %s in _extract_weight_and_value; returning unknown value so ACID gate fails closed.",
            sorted(currencies),
        )
        return weight, None
    val = float(val_dec)
    if val == 0.0 and len(currencies) <= 1 and estimated_cost:
        val = float(estimated_cost or 0.0)
    return weight, val


def _raise_acid_conflict_error(acid_number: Optional[str]) -> None:
    from modules.common.acid_rules import mask_acid
    from modules.common.errors import CodedHTTPException

    masked = mask_acid(acid_number)
    raise CodedHTTPException(
        status_code=status.HTTP_409_CONFLICT,
        code="DOC_ACID_CONFLICT",
        message_ar=f"رقم الـ ACID ({masked}) مستخدم بالفعل في عائلة ملف استيراد نشط أخرى.",
        acid_number=masked,
        current_acid_number=masked,
        import_file_code="",
    )


def _is_acid_integrity_error(exc: IntegrityError) -> bool:
    err_text = str(exc)
    return (
        "ACID_NUMBER_CONFLICT" in err_text
        or "uq_import_files_root_acid" in err_text
        or "import_files.acid_number" in err_text
    )

def _invoice_subjects(db: Session, supplier_id: int | None, rows: list[dict]) -> list[dict]:
    from modules.common.withholding_tax import validate_supplier_invoice
    from modules.suppliers.model import Supplier

    supplier = db.get(Supplier, supplier_id) if supplier_id else None
    checked = []
    for row in rows:
        subject = validate_supplier_invoice(supplier, row)
        clean = {**row, "wht_subject": subject} if supplier or "wht_subject" in row else row.copy()
        if not subject:
            for key in (
                "wht_deducted", "wht_amount", "wht_rate", "tax_withholding_rate", "tax_withheld_amount",
                "withholding_tax_amount_egp", "wht_amount_egp", "withholding_tax_rate",
            ):
                if key in clean:
                    clean[key] = False if key == "wht_deducted" else 0
        checked.append(clean)
    return checked


def create_import_file_service(
    db: Session, payload: ImportFileCreate, current_user: str = "System"
) -> ImportFile:
    # 1. Validate custom file number uniqueness if provided
    validators.validate_custom_file_number_unique(db, payload.custom_file_number)

    # 2. Validate multi-project ownership rule
    validators.validate_company_project_ownership(db, payload.company_id, payload.project_ids)

    # 3. Validate invoice currency consistency (all invoices must share the exact same currency)
    validators.validate_invoices_currency_consistency(payload.invoices_data)

    # 3.5. Validate multi-PO exporter and importer consistency
    eff_comp_id, eff_supp_id, linked_pos = validators.validate_pos_exporter_importer_consistency(
        db, payload.po_ids, payload.company_id, payload.supplier_id, current_file_id=None
    )
    if eff_comp_id and (not payload.company_id or payload.company_id != eff_comp_id):
        payload.company_id = eff_comp_id
        from modules.import_companies.model import ImportCompany
        comp = db.query(ImportCompany).filter(ImportCompany.company_id == eff_comp_id).first()
        if comp:
            payload.company_name = comp.importer_name
    if eff_supp_id and (not payload.supplier_id or payload.supplier_id != eff_supp_id):
        payload.supplier_id = eff_supp_id
        from modules.suppliers.model import Supplier
        supp = db.query(Supplier).filter(Supplier.supplier_id == eff_supp_id).first()
        if supp:
            payload.supplier_name = supp.company_name
    if linked_pos:
        if not payload.po_number:
            payload.po_number = ", ".join(p.po_number for p in linked_pos)
        if not payload.pi_number:
            pis = [p.proforma_invoice_number for p in linked_pos if p.proforma_invoice_number]
            if pis:
                payload.pi_number = ", ".join(pis)

    if payload.invoices_data:
        payload.invoices_data = _invoice_subjects(db, payload.supplier_id, payload.invoices_data)

    # 3.8. Normalize ACID (preserving placeholders) & validate first 9 digits importer tax match (WP-1.4)
    if payload.acid_number is not None:
        from modules.common.acid_rules import normalize_acid_value

        payload.acid_number = normalize_acid_value(payload.acid_number) or None
    validators.validate_no_duplicate_import_file_acid(
        db,
        payload.acid_number,
        current_file_id=None,
        parent_import_file_id=payload.parent_import_file_id,
    )
    validators.validate_acid_tax_id_for_import_file(db, payload.acid_number, payload.company_id)

    explicit_custom_num = bool(payload.custom_file_number and payload.custom_file_number.strip())

    created_file = None
    for attempt in range(3):
        # 4. Generate file code if custom file number not given
        file_code = repo.generate_import_file_code(db)
        if not explicit_custom_num:
            custom_num = file_code.replace("IMP-", "FILE-")
        else:
            custom_num = payload.custom_file_number.strip()

        # Evaluate weight, value, and ACID requirement
        w, v = _extract_weight_and_value(payload.packing_lists_data, payload.invoices_data, payload.estimated_cost)
        calc_req, calc_reason = evaluate_acid_requirement(payload.shipment_mode, payload.shipment_sub_mode, w, v)
        effective_acid_req = payload.acid_requirement or calc_req

        # Detect canonical modality
        resolved_modality = detect_modality_from_fields(
            shipment_mode=payload.shipment_mode,
            shipment_sub_mode=payload.shipment_sub_mode,
            courier_operator=payload.courier_operator,
            total_weight_kg=w,
            total_fob_usd=v,
            acid_requirement=effective_acid_req,
        )

        # Synchronize skipped_stages for modality
        modality_skipped = resolve_skipped_stages_for_modality(resolved_modality, acid_requirement=effective_acid_req)
        skipped = list(payload.skipped_stages or [])
        for st in modality_skipped:
            if st not in skipped:
                skipped.append(st)

        # Resolve starting step skipping any skipped stage
        raw_starting_step = payload.initial_starting_step or "STEP_01"
        starting_step = resolve_unskipped_step(raw_starting_step, skipped)

        if attempt == 0 and validators.is_post_formation_step(starting_step) and not linked_pos:
            code_label = (payload.custom_file_number or "").strip() or "NEW"
            validators.raise_po_required_error(code_label, starting_step)

        # 5. Compute formulas with resolved skipped stages
        formulas = compute_file_formulas(
            form46_no=payload.form46_no,
            form4_no=payload.form4_no,
            swift_no=payload.swift_no,
            selected_scenario=payload.selected_scenario,
            status_str=payload.status,
            initial_step=starting_step,
            skipped_stages=skipped,
        )

        data_dict = payload.model_dump()
        data_dict["import_file_code"] = file_code
        data_dict["custom_file_number"] = custom_num
        data_dict["skipped_stages"] = skipped
        data_dict["initial_starting_step"] = starting_step
        data_dict["po_linkage_enforced"] = True
        if not data_dict.get("created_by"):
            data_dict["created_by"] = current_user
        if not data_dict.get("owner"):
            data_dict["owner"] = current_user
        data_dict.update(formulas)

        # Structured stage of the starting step
        from modules.common.file_tracking import step_tracking_columns
        data_dict.update(step_tracking_columns("STEP_08_PO" if starting_step == "STEP_08" else starting_step))

        # Exclusive payment pathway: inherited from the linked POs when not given explicitly.
        if not data_dict.get("payment_term"):
            data_dict["payment_term"] = payment_pathway.payment_term_from_purchase_orders(db, payload.po_ids)

        # Assign acid requirement
        if not payload.acid_requirement or (payload.acid_requirement == "MANDATORY" and calc_req == "EXEMPT_POSTAL"):
            data_dict["acid_requirement"] = calc_req
            data_dict["acid_exemption_reason"] = calc_reason
        elif payload.acid_requirement:
            data_dict["acid_requirement"] = payload.acid_requirement
            data_dict["acid_exemption_reason"] = payload.acid_exemption_reason or calc_reason
        else:
            data_dict["acid_requirement"] = calc_req
            data_dict["acid_exemption_reason"] = calc_reason

        # Divisor logic
        if not payload.chargeable_divisor or payload.chargeable_divisor == 6000:
            if (payload.shipment_sub_mode and "courier" in payload.shipment_sub_mode.lower()) or (payload.shipment_mode and "courier" in payload.shipment_mode.lower()) or payload.courier_operator or "COURIER" in resolved_modality:
                data_dict["chargeable_divisor"] = 5000
            else:
                data_dict["chargeable_divisor"] = 6000
        else:
            data_dict["chargeable_divisor"] = payload.chargeable_divisor

        try:
            created_file = repo.create_import_file(db, data_dict)
            break
        except IntegrityError as exc:
            db.rollback()
            if _is_acid_integrity_error(exc):
                _raise_acid_conflict_error(payload.acid_number)
            if attempt == 2 or explicit_custom_num:
                raise

    # 6. Seed initial stage activities in Lifecycle Board
    try:
        from modules.lifecycle_board.service import initialize_file_lifecycle_service
        initialize_file_lifecycle_service(db, created_file.import_file_code, payload.initial_starting_step or "STEP_01")
    except Exception:
        logger.exception("Failed to initialize file lifecycle for %s", file_code)

    try:
        from modules.smart_tasks.service import auto_generate_system_tasks_for_file
        auto_generate_system_tasks_for_file(db, created_file)
    except Exception:
        logger.exception("Failed to auto generate system tasks for %s", file_code)

    try:
        from modules.smart_checklists.service import auto_sync_checklist
        auto_sync_checklist(db, created_file.import_file_id)
    except Exception:
        logger.exception("Failed to auto-seed and auto-sync checklist for %s", file_code)

    if created_file and created_file.acid_requirement == "EXEMPT_POSTAL":
        try:
            from modules.audit_logs.service import AuditLogService
            AuditLogService(db).log_activity(
                entity_type="ImportFile",
                entity_id=created_file.import_file_id,
                entity_code=created_file.import_file_code,
                action="ACID_EXEMPTION_APPLIED",
                notes="Postal exemption under Customs Law 207/2020: STEP_05, STEP_10, STEP_12 bypassed cleanly.",
                performed_by=current_user,
            )
        except Exception:
            pass

    return created_file


def update_import_file_service(
    db: Session, import_file_id: int, payload: ImportFileUpdate, actor: Any = None
) -> ImportFile:
    existing = repo.get_import_file_by_id(db, import_file_id)
    if not existing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"ملف الاستيراد برقم المعرف {import_file_id} غير موجود.",
        )

    check_version_precondition(existing, payload.version, table_name="import_files")

    # Validate custom file number if changed
    if payload.custom_file_number:
        validators.validate_custom_file_number_unique(
            db, payload.custom_file_number, current_file_id=import_file_id
        )

    # Validate multi-project ownership
    target_company_id = payload.company_id or existing.company_id
    target_project_ids = payload.project_ids if payload.project_ids is not None else existing.project_ids
    validators.validate_company_project_ownership(db, target_company_id, target_project_ids)

    # Validate invoice currency consistency
    if payload.invoices_data is not None:
        validators.validate_invoices_currency_consistency(payload.invoices_data)

    # Validate multi-PO exporter and importer consistency
    target_po_ids = payload.po_ids if payload.po_ids is not None else existing.po_ids
    target_comp_for_po = payload.company_id if payload.company_id is not None else existing.company_id
    target_supp_for_po = payload.supplier_id if payload.supplier_id is not None else existing.supplier_id

    eff_comp_id = None
    eff_supp_id = None
    linked_pos_upd = []
    if payload.po_ids is not None or payload.company_id is not None or payload.supplier_id is not None:
        eff_comp_id, eff_supp_id, linked_pos_upd = validators.validate_pos_exporter_importer_consistency(
            db, target_po_ids, target_comp_for_po, target_supp_for_po, current_file_id=import_file_id
        )

    if getattr(existing, "po_linkage_enforced", False) and (
        payload.po_ids is not None
        or (
            payload.initial_starting_step is not None
            and validators.is_post_formation_step(payload.initial_starting_step)
        )
    ):
        target_starting = (
            payload.initial_starting_step
            if payload.initial_starting_step is not None
            else existing.initial_starting_step
        )
        curr_step = existing.current_step_code or target_starting or "STEP_01"
        is_past_initial = (
            validators.is_post_formation_step(curr_step)
            or validators.is_post_formation_step(target_starting)
            or (existing.current_phase_id is not None and existing.current_phase_id > 1)
        )
        if is_past_initial:
            candidate_step = (
                target_starting if validators.is_post_formation_step(target_starting) else curr_step
            )
            validators.validate_po_required_for_transition(
                db, existing, target_step_code=candidate_step, override_po_ids=payload.po_ids
            )

    update_dict = payload.model_dump(exclude_unset=True)

    if eff_comp_id and not target_comp_for_po:
        update_dict["company_id"] = eff_comp_id
        from modules.import_companies.model import ImportCompany
        comp = db.query(ImportCompany).filter(ImportCompany.company_id == eff_comp_id).first()
        if comp and not update_dict.get("company_name"):
            update_dict["company_name"] = comp.importer_name
    if eff_supp_id and not target_supp_for_po:
        update_dict["supplier_id"] = eff_supp_id
        from modules.suppliers.model import Supplier
        supp = db.query(Supplier).filter(Supplier.supplier_id == eff_supp_id).first()
        if supp and not update_dict.get("supplier_name"):
            update_dict["supplier_name"] = supp.company_name
    if update_dict.get("invoices_data") or (
        "supplier_id" in update_dict and update_dict["supplier_id"] != existing.supplier_id
        and existing.invoices_data and "invoices_data" not in update_dict
    ):
        update_dict["invoices_data"] = _invoice_subjects(
            db, update_dict.get("supplier_id", existing.supplier_id),
            update_dict.get("invoices_data", existing.invoices_data),
        )
    if payload.po_ids is not None and linked_pos_upd:
        if not payload.po_number and not existing.po_number:
            update_dict["po_number"] = ", ".join(p.po_number for p in linked_pos_upd)
        if not payload.pi_number and not existing.pi_number:
            pis = [p.proforma_invoice_number for p in linked_pos_upd if p.proforma_invoice_number]
            if pis:
                update_dict["pi_number"] = ", ".join(pis)

    # Normalize ACID (preserving placeholders) & validate first 9 digits importer tax match (WP-1.4)
    if "acid_number" in update_dict and update_dict["acid_number"] is not None:
        from modules.common.acid_rules import normalize_acid_value

        update_dict["acid_number"] = normalize_acid_value(update_dict["acid_number"]) or None
    eff_acid = update_dict.get("acid_number", existing.acid_number)
    eff_parent_id = (
        update_dict["parent_import_file_id"]
        if "parent_import_file_id" in update_dict
        else existing.parent_import_file_id
    )
    parent_changed = (
        "parent_import_file_id" in update_dict
        and update_dict["parent_import_file_id"] != existing.parent_import_file_id
    )
    if "acid_number" in update_dict:
        validators.validate_no_duplicate_import_file_acid(
            db,
            eff_acid,
            current_file_id=import_file_id,
            parent_import_file_id=eff_parent_id,
        )
    if parent_changed:
        validators.validate_reparent_acid_integrity(
            db,
            existing,
            eff_parent_id,
            acid_override=eff_acid,
        )
    if "acid_number" in update_dict or "company_id" in update_dict:
        eff_comp = update_dict.get("company_id", existing.company_id)
        validators.validate_acid_tax_id_for_import_file(db, eff_acid, eff_comp)

    # Never overwrite tracking fields or status directly via update
    update_dict.pop("status", None)
    forbidden_tracking = (
        "progress_percent",
        "current_module",
        "current_stage",
        "next_action",
        "next_action_code",
        "next_action_params",
        "current_step_code",
        "current_phase_id",
        "current_stage_code",
    )
    for field_name in forbidden_tracking:
        update_dict.pop(field_name, None)

    # Exclusive payment pathway: locked while financing of the current pathway exists;
    # inherited from newly linked POs while still empty.
    if "payment_term" in update_dict:
        payment_pathway.ensure_payment_term_change_allowed(db, existing, update_dict["payment_term"])
    elif existing.payment_term is None and payload.po_ids:
        inherited = payment_pathway.payment_term_from_purchase_orders(db, payload.po_ids)
        if inherited:
            update_dict["payment_term"] = inherited

    # Dynamic ACID & Courier evaluation
    new_mode = payload.shipment_mode or existing.shipment_mode
    new_sub_mode = payload.shipment_sub_mode or existing.shipment_sub_mode
    pls = payload.packing_lists_data if payload.packing_lists_data is not None else existing.packing_lists_data
    invs = payload.invoices_data if payload.invoices_data is not None else existing.invoices_data
    cost = getattr(payload, "estimated_cost", None)
    if cost is None:
        cost = existing.estimated_cost

    w, v = _extract_weight_and_value(pls, invs, cost)
    calc_req, calc_reason = evaluate_acid_requirement(new_mode, new_sub_mode, w, v)

    if payload.acid_requirement is not None:
        update_dict["acid_requirement"] = payload.acid_requirement
        update_dict["acid_exemption_reason"] = payload.acid_exemption_reason or calc_reason
    elif any(f in update_dict for f in ["shipment_mode", "shipment_sub_mode", "packing_lists_data", "invoices_data", "estimated_cost"]):
        update_dict["acid_requirement"] = calc_req
        update_dict["acid_exemption_reason"] = calc_reason

    # Divisor evaluation
    if payload.chargeable_divisor is not None:
        update_dict["chargeable_divisor"] = payload.chargeable_divisor
    elif any(f in update_dict for f in ["shipment_mode", "shipment_sub_mode", "courier_operator"]):
        if (new_sub_mode and "courier" in new_sub_mode.lower()) or (new_mode and "courier" in new_mode.lower()) or payload.courier_operator or existing.courier_operator:
            update_dict["chargeable_divisor"] = 5000
        else:
            update_dict["chargeable_divisor"] = 6000

    # Dynamic Modality, ACID, and Skipped Stages synchronization:
    # Only recalculate skipped_stages / progress_percent when shipping mode, modality, ACID requirement,
    # or explicit skipped_stages actually changed — never on descriptive field updates like notes.
    mode_or_stage_changed = (
        any(
            field in update_dict and update_dict[field] != getattr(existing, field, None)
            for field in (
                "shipment_mode",
                "shipment_sub_mode",
                "modality",
                "courier_operator",
                "acid_requirement",
            )
        )
        or (
            payload.skipped_stages is not None
            and set(payload.skipped_stages) != set(existing.skipped_stages or [])
        )
    )
    if mode_or_stage_changed:
        effective_req = update_dict.get("acid_requirement", existing.acid_requirement)
        resolved_modality = detect_modality_from_fields(
            shipment_mode=new_mode,
            shipment_sub_mode=new_sub_mode,
            courier_operator=payload.courier_operator or existing.courier_operator,
            total_weight_kg=w,
            total_fob_usd=v,
            acid_requirement=effective_req,
        )
        modality_skipped = resolve_skipped_stages_for_modality(resolved_modality, acid_requirement=effective_req)

        current_skipped = list(payload.skipped_stages if payload.skipped_stages is not None else (existing.skipped_stages or []))
        for st in modality_skipped:
            if st not in current_skipped:
                current_skipped.append(st)
        update_dict["skipped_stages"] = current_skipped

        # Check if current_step_code needs to advance because it is now in skipped_stages
        curr_step = existing.current_step_code or "STEP_01"
        if curr_step in current_skipped:
            advanced_step = resolve_unskipped_step(curr_step, current_skipped)
            from modules.common.file_tracking import step_tracking_columns
            update_dict.update(step_tracking_columns(advanced_step))
            next_step = get_next_unskipped_step(advanced_step, current_skipped)
            if next_step and next_step in STEP_INITIAL_NEXT_ACTION_CODES:
                next_action_m = msg(STEP_INITIAL_NEXT_ACTION_CODES[next_step])
            elif advanced_step in STEP_INITIAL_NEXT_ACTION_CODES:
                next_action_m = msg(STEP_INITIAL_NEXT_ACTION_CODES[advanced_step])
            else:
                next_action_m = msg("NA_FILE_CLOSED") if advanced_step == "STEP_21" else msg("NA_FOLLOW_UP_STEP", step_code=advanced_step)
            update_dict.update(_next_action_fields(next_action_m))
            curr_step = advanced_step

        # Synchronize progress_percent when skipped_stages or shipment_mode changed
        mode_changed = "shipment_mode" in update_dict and update_dict["shipment_mode"] != existing.shipment_mode
        if set(current_skipped) != set(existing.skipped_stages or []) or mode_changed:
            update_dict["progress_percent"] = calculate_progress_percent(
                current_step=curr_step,
                skipped_stages=current_skipped,
                status_str=existing.status,
            )

    actor_username = getattr(actor, "username", None) or (str(actor) if actor else "System")
    setting_form4_no = bool(
        isinstance(update_dict.get("form4_no"), str)
        and update_dict["form4_no"].strip()
        and update_dict["form4_no"].strip().upper() != "PENDING"
    )
    setting_form4_received = update_dict.get("form4_received_date") is not None
    already_had_form4 = bool(
        (existing.form4_no and existing.form4_no.strip() and existing.form4_no.strip().upper() != "PENDING")
        or existing.form4_received_date is not None
    )
    if (setting_form4_no or setting_form4_received) and not already_had_form4:
        from modules.bank_form4.attestation_service import validate_pre_send_attestation_for_send
        from modules.bank_form4.bank_package_service import enforce_bank_package_for_form4_advance

        # D17: enforce pre-send attestation BEFORE staging any AuditLog override or ORM mutation.
        validate_pre_send_attestation_for_send(
            db,
            import_file_id,
            actor_username=actor_username,
        )

        enforce_bank_package_for_form4_advance(
            db,
            import_file_id=import_file_id,
            target_status="Received",
            actor=actor if hasattr(actor, "username") else None,
            user=actor_username,
            strict_always=True,
            commit_override=False,
        )

    update_dict["updated_by"] = actor_username
    update_dict.pop("version", None)
    update_dict["version"] = verify_and_bump_version(existing, payload.version, table_name="import_files", db=db)

    try:
        updated_file = repo.update_import_file(db, import_file_id, update_dict)
    except IntegrityError as exc:
        db.rollback()
        if _is_acid_integrity_error(exc):
            _raise_acid_conflict_error(eff_acid)
        raise
    if updated_file and updated_file.acid_requirement == "EXEMPT_POSTAL" and existing.acid_requirement != "EXEMPT_POSTAL":
        try:
            from modules.audit_logs.service import AuditLogService
            AuditLogService(db).log_activity(
                entity_type="ImportFile",
                entity_id=updated_file.import_file_id,
                entity_code=updated_file.import_file_code,
                action="ACID_EXEMPTION_APPLIED",
                notes="Postal exemption under Customs Law 207/2020: STEP_05, STEP_10, STEP_12 bypassed cleanly.",
                performed_by=actor_username,
            )
        except Exception:
            pass
    if updated_file:
        try:
            from modules.smart_tasks.service import auto_generate_system_tasks_for_file
            auto_generate_system_tasks_for_file(db, updated_file)
        except Exception:
            logger.exception("Failed to auto generate system tasks for import file %s", import_file_id)

        # Propagate normalized ACID Number to Import Requirements Assessments
        if updated_file.acid_number:
            try:
                from modules.common.acid_rules import normalize_acid_value
                from modules.import_requirements.model import ImportRequirementAssessment
                from modules.import_requirements.service import sync_regulatory_tasks_and_alerts

                normalized_prop_acid = normalize_acid_value(updated_file.acid_number)
                if normalized_prop_acid:
                    assessments = (
                        db.query(ImportRequirementAssessment)
                        .filter(ImportRequirementAssessment.import_file_id == import_file_id)
                        .all()
                    )
                    for a in assessments:
                        a.acid_number = normalized_prop_acid
                    db.commit()
                    for a in assessments:
                        sync_regulatory_tasks_and_alerts(db, a.assessment_id)
                    db.commit()
            except Exception:
                logger.exception(
                    "Failed to propagate ACID number %s for import file %s",
                    updated_file.acid_number,
                    import_file_id,
                )

    return updated_file


def close_shipment_service(
    db: Session,
    import_file_id: int,
    payload: CloseShipmentSubmit,
    actor: Any = None,
) -> ImportFile:
    existing = repo.get_import_file_by_id(db, import_file_id)
    if not existing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"ملف الاستيراد '{import_file_id}' غير موجود.",
        )

    validators.validate_status_transition(existing.status, "Closed")

    if not payload.closure_reason or not payload.closure_reason.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="يلزم إدخال سبب إيقاف وإغلاق الشحنة قبل إتمام العملية.",
        )

    # Enforce the same non-overridable closure blockers as official-close (no override allowed).
    from modules.file_closure.file_closure_audit_service import enforce_non_overridable_closure_blockers

    enforce_non_overridable_closure_blockers(db, existing)

    actor_username = getattr(actor, "username", None) or (str(actor) if actor else "System")

    update_dict = {
        "status": "Closed",
        "current_module": "Phase 10 - Import File Closure & Historical Archive",
        "current_stage": f"Closed at {payload.closed_at_phase} - {payload.closure_reason.strip()}",
        "progress_percent": 100.0,
        **_next_action_fields(_phase_action("NA_FILE_CLOSED_EARLY", payload.closed_at_phase)),
        "closure_reason": payload.closure_reason.strip(),
        "closed_at_phase": payload.closed_at_phase,
        "updated_by": actor_username,
        "version": bump_version_only(existing, table_name="import_files"),
    }

    return repo.update_import_file(db, import_file_id, update_dict)


def reopen_shipment_service(
    db: Session,
    import_file_id: int,
    payload: ReopenShipmentSubmit,
    actor: Any = None,
) -> ImportFile:
    existing = repo.get_import_file_by_id(db, import_file_id)
    if not existing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"ملف الاستيراد '{import_file_id}' غير موجود.",
        )

    validators.validate_status_transition(existing.status, "In Progress")

    if not payload.reopen_reason or not payload.reopen_reason.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="يلزم إدخال سبب إعادة فتح وتنشيط الشحنة.",
        )

    actor_username = getattr(actor, "username", None) or (str(actor) if actor else "System")
    restored_phase = existing.closed_at_phase or "Phase 1 - Import Planning & Feasibility"

    update_dict = {
        "status": "In Progress",
        "current_module": restored_phase,
        "current_stage": f"Reopened at {restored_phase} - {payload.reopen_reason.strip()}",
        **_next_action_fields(_phase_action("NA_RESUME_OPERATIONS", restored_phase)),
        "closure_reason": None,
        "closed_at_phase": None,
        "updated_by": actor_username,
        "version": bump_version_only(existing, table_name="import_files"),
    }

    updated = repo.update_import_file(db, import_file_id, update_dict)

    # Reopen: mark the active ImportFileClosureRecord (if any) status="Reopened"
    # and write an AuditLog (action="REOPEN", performed_by=actor.username) in the same commit
    from modules.file_closure.model import ImportFileClosureRecord
    from modules.audit_logs.model import AuditLog

    closure_rec = (
        db.query(ImportFileClosureRecord)
        .filter(
            ImportFileClosureRecord.import_file_id == import_file_id,
            ImportFileClosureRecord.is_active == True,
        )
        .order_by(ImportFileClosureRecord.closure_id.desc())
        .first()
    )
    if closure_rec:
        closure_rec.status = "Reopened"
        closure_rec.updated_at = datetime.now(timezone.utc)
        closure_rec.updated_by = actor_username

    audit = AuditLog(
        entity_type="ImportFile",
        entity_id=import_file_id,
        entity_code=existing.import_file_code,
        action="REOPEN",
        changes_summary=f"Reopened import file: {payload.reopen_reason.strip()}",
        performed_at=datetime.now(timezone.utc),
        performed_by=actor_username,
    )
    db.add(audit)
    db.commit()

    return updated


def clone_import_file_service(
    db: Session, import_file_id: int, payload: CloneImportFileRequest, current_user: str = "System"
):
    """
    Universal Clone Engine (UX-CLONE-011) — Entity-Level Clone for Import Files.
    Copies: Company, Supplier, Broker, Ports, Mode, Incoterms, Priority, Category, Invoices & Packing Lists (optional).
    Mandatory Resets:
      - import_file_code must be unique (validated).
      - custom_file_number must be unique or null.
      - acid_number, form4_no, swift_no, form46_no, b/l numbers -> RESET to None.
      - is_customs_released = False, customs_released_at = None.
      - progress_percent = 0.0, current_stage = "Draft", current_module = "Import Documentation".
      - status = "Draft".
      - cloned_from_id = original.import_file_id, cloned_from_code = original.import_file_code.
      - attachments are NOT copied unless explicitly requested.
    """
    original = repo.get_import_file_by_id(db, import_file_id)
    if not original:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"ملف الاستيراد الأصلي '{import_file_id}' غير موجود.",
        )

    target_code = payload.target_import_file_code or payload.new_import_file_code
    if not target_code:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="كود ملف الاستيراد الجديد مطلوب.",
        )

    copy_invoices = payload.copy_invoices_data if payload.copy_items is None else payload.copy_items
    copy_pls = payload.copy_packing_lists if payload.copy_items is None else payload.copy_items

    # 1. Uniqueness check for target_code (active and inactive)
    existing_code = (
        db.query(ImportFile.import_file_id)
        .filter(ImportFile.import_file_code == target_code)
        .first()
    )
    if existing_code:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"كود ملف الاستيراد '{target_code}' مستخدم بالفعل.",
        )

    # 2. Uniqueness check for target_custom_file_number if provided (active and inactive)
    if payload.target_custom_file_number:
        existing_custom = (
            db.query(ImportFile.import_file_id)
            .filter(ImportFile.custom_file_number == payload.target_custom_file_number)
            .first()
        )
        if existing_custom:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"رقم الملف الجمركي المخصص '{payload.target_custom_file_number}' مستخدم بالفعل.",
            )

    cloned_data = {
        "import_file_code": target_code,
        "custom_file_number": payload.target_custom_file_number,
        "company_id": original.company_id,
        "company_name": original.company_name,
        "supplier_id": original.supplier_id,
        "supplier_name": original.supplier_name,
        "broker_id": original.broker_id,
        "broker_name": original.broker_name,
        "po_number": None,
        "po_ids": [],
        "pi_number": None,
        "invoices_data": _invoice_subjects(db, original.supplier_id, original.invoices_data or []) if copy_invoices else [],
        "packing_lists_data": original.packing_lists_data if copy_pls else [],
        "invoices_count": len(original.invoices_data) if (copy_invoices and original.invoices_data) else 0,
        "extraction_preference": original.extraction_preference,
        "project_ids": original.project_ids or [],
        "project_names": original.project_names,
        "shipment_mode": original.shipment_mode,
        "incoterm_code": original.incoterm_code,
        "priority": original.priority or "High",
        "shipment_category": original.shipment_category or "New Purchase",
        "required_eta": None,
        "file_opening_date": date.today(),
        "selected_scenario": original.selected_scenario,
        "pickup_address": original.pickup_address,
        "hs_code": original.hs_code,
        "product_category": original.product_category,
        "port_of_loading": original.port_of_loading,
        "port_of_discharge": original.port_of_discharge,
        "cargo_ready_date": None,
        "target_free_days": original.target_free_days or 21,
        "service_type_preference": original.service_type_preference or "Direct",
        "shipping_instructions_notes": original.shipping_instructions_notes,
        # Mandatory Reset Fields
        "acid_number": None,
        "acid_request_date": None,
        "acid_issue_date": None,
        "acid_expiry_date": None,
        "acid_execution_days": None,
        "is_customs_released": False,
        "customs_released_at": None,
        "form4_no": None,
        "form4_request_date": None,
        "form4_received_date": None,
        "form4_execution_days": None,
        "swift_no": None,
        "form46_no": None,
        "estimated_cost": original.estimated_cost,
        "estimated_cost_currency": original.estimated_cost_currency or "USD",
        "current_module": "Import Documentation",
        "current_stage": "Draft",
        "progress_percent": 0.0,
        **_next_action_fields(msg("NA_COMPLETE_CLONED_FILE")),
        "current_stage_code": "DRAFT",
        "initial_starting_stage": "Draft",
        "status": "Draft",
        "owner": original.owner or current_user,
        "notes": payload.notes or f"Cloned from: {original.import_file_code}",
        "is_active": True,
        "po_linkage_enforced": True,
        "created_by": current_user,
        "updated_by": current_user,
        "cloned_from_id": original.import_file_id,
        "cloned_from_code": original.import_file_code,
    }

    try:
        new_file = ImportFile(**cloned_data)
        db.add(new_file)
        from modules.lifecycle_board.service import initialize_file_lifecycle_service

        initialize_file_lifecycle_service(db, target_code, "STEP_01")
        db.commit()
        db.refresh(new_file)
        return new_file
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"كود ملف الاستيراد '{target_code}' مستخدم بالفعل.",
        )


def create_partial_batch_service(
    db: Session,
    parent_file_id: int,
    payload: CreatePartialBatchRequest,
    current_user: str = "System",
) -> ImportFile:
    """
    Creates a new independent partial shipment file linked to a parent import file (DEV-OPS-04).
    - Inherits master data (Company, Supplier, Broker, PO links, Incoterms, Ports, HS code, etc.)
    - Sets parent_import_file_id and parent_file_code
    - Marks is_partial_shipment = True on both child and parent
    - Generates unique target code e.g. IMP-2026-0001-P2 if not provided
    - Initializes independent lifecycle board activities for the child file
    """
    parent = repo.get_import_file_by_id(db, parent_file_id)
    if not parent:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"ملف الاستيراد الرئيسي برقم المعرف {parent_file_id} غير موجود.",
        )

    # 1. Determine target_code
    target_code = payload.target_import_file_code
    if target_code:
        target_code = target_code.strip()
        existing_code = repo.get_import_file_by_code(db, target_code)
        if existing_code:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"كود ملف الاستيراد '{target_code}' مستخدم بالفعل.",
            )
    else:
        # Auto-generate: parent_code-P<N>
        child_count = repo.count_child_partial_files(db, parent.import_file_id)
        counter = child_count + 1
        candidate = f"{parent.import_file_code}-P{counter}"
        while repo.get_import_file_by_code(db, candidate):
            counter += 1
            candidate = f"{parent.import_file_code}-P{counter}"
        target_code = candidate

    # 2. Check custom_file_number uniqueness if provided
    if payload.target_custom_file_number:
        existing_custom = db.query(ImportFile).filter(
            ImportFile.custom_file_number == payload.target_custom_file_number.strip()
        ).first()
        if existing_custom:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"رقم الملف الجمركي '{payload.target_custom_file_number}' مستخدم بالفعل.",
            )

    # 3. Inherit & initialize data
    initial_step = payload.initial_starting_step or "STEP_01"
    if validators.is_post_formation_step(initial_step):
        parent_pos = validators.get_linked_purchase_orders(db, parent)
        if not parent_pos:
            validators.raise_po_required_error(target_code, initial_step)
    step_config = STEP_INITIAL_CONFIG.get(initial_step, {
        "module": "BP-001 Receive Purchase Order & Planning",
        "stage": "Phase 1: Import Planning & Feasibility",
        "progress": 15.0,
        "next_action": "Evaluate Shipping Scenarios & Request Freight Quotations",
    })

    invoices = _invoice_subjects(db, parent.supplier_id, payload.invoices_data or [])
    packings = payload.packing_lists_data if payload.packing_lists_data is not None else []
    estimated_cost = payload.estimated_cost if payload.estimated_cost is not None else 0.0

    child_data = {
        "import_file_code": target_code,
        "custom_file_number": payload.target_custom_file_number.strip() if payload.target_custom_file_number else None,
        "company_id": parent.company_id,
        "company_name": parent.company_name,
        "supplier_id": parent.supplier_id,
        "supplier_name": parent.supplier_name,
        "broker_id": parent.broker_id,
        "broker_name": parent.broker_name,
        "po_number": parent.po_number,
        "po_ids": list(parent.po_ids) if parent.po_ids else [],
        "pi_number": parent.pi_number,
        "invoices_data": invoices,
        "packing_lists_data": packings,
        "invoices_count": len(invoices),
        "extraction_preference": parent.extraction_preference or "all_consolidated",
        "project_ids": list(parent.project_ids) if parent.project_ids else [],
        "project_names": parent.project_names,
        "shipment_mode": payload.shipment_mode or parent.shipment_mode or "Sea FCL",
        "incoterm_code": parent.incoterm_code or "FOB",
        "priority": parent.priority or "High",
        "shipment_category": parent.shipment_category or "New Purchase",
        "hs_code": parent.hs_code,
        "product_category": parent.product_category,
        "required_eta": payload.required_eta or parent.required_eta,
        "file_opening_date": date.today(),
        "selected_scenario": parent.selected_scenario,
        "pickup_address": parent.pickup_address,
        "port_of_loading": parent.port_of_loading,
        "port_of_discharge": parent.port_of_discharge,
        "cargo_ready_date": None,
        "target_free_days": parent.target_free_days or 21,
        "service_type_preference": parent.service_type_preference or "Direct",
        "shipping_instructions_notes": parent.shipping_instructions_notes,
        "estimated_cost": estimated_cost,
        "estimated_cost_currency": parent.estimated_cost_currency or "USD",
        # Partial linkage
        "parent_import_file_id": parent.import_file_id,
        "parent_file_code": parent.import_file_code,
        "is_partial_shipment": True,
        # Fresh Lifecycle status
        "current_module": step_config["module"],
        "current_stage": step_config["stage"],
        "progress_percent": step_config["progress"],
        "next_action": step_config["next_action"],
        "current_step_code": initial_step,
        "initial_starting_stage": step_config["stage"],
        "initial_starting_step": initial_step,
        "status": "Open",
        "owner": parent.owner or current_user,
        "notes": payload.notes or f"Partial shipment batch of parent file: {parent.import_file_code}",
        "is_active": True,
        "po_linkage_enforced": True,
        "created_by": current_user,
        "updated_by": current_user,
    }

    child_file = ImportFile(**child_data)
    db.add(child_file)

    # Mark parent as also part of a partial shipment if not already
    if not parent.is_partial_shipment:
        parent.is_partial_shipment = True

    db.commit()
    db.refresh(child_file)

    # Initialize lifecycle board activities
    try:
        from modules.lifecycle_board.service import initialize_file_lifecycle_service
        initialize_file_lifecycle_service(db, child_file.import_file_code, initial_step)
    except Exception:
        pass

    # Generate system tasks
    try:
        from modules.smart_tasks.service import auto_generate_system_tasks_for_file
        auto_generate_system_tasks_for_file(db, child_file)
    except Exception:
        pass

    # Log audit activity
    try:
        AuditLogService(db).log_activity(
            entity_type="ImportFile",
            entity_id=child_file.import_file_id,
            entity_code=child_file.import_file_code,
            action="CREATE_PARTIAL_BATCH",
            new_data={
                "parent_file_id": parent.import_file_id,
                "parent_file_code": parent.import_file_code,
                "child_file_code": child_file.import_file_code,
            },
            performed_by=current_user,
            changes_summary=f"Created child partial batch {child_file.import_file_code} from parent {parent.import_file_code}",
        )
    except Exception:
        pass

    return child_file


def get_partial_batches_service(db: Session, import_file_id: int) -> List[ImportFile]:
    """
    Returns all linked partial shipment files for a given import file.
    If the file is a parent, returns all its children.
    If the file is a child, returns its parent and siblings.
    """
    target = repo.get_import_file_by_id(db, import_file_id)
    if not target:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"ملف الاستيراد '{import_file_id}' غير موجود.",
        )

    root_id = target.parent_import_file_id if target.parent_import_file_id else target.import_file_id

    linked_files = (
        db.query(ImportFile)
        .filter(
            or_(
                ImportFile.import_file_id == root_id,
                ImportFile.parent_import_file_id == root_id,
            ),
            ImportFile.is_active == True,
        )
        .order_by(ImportFile.import_file_id.asc())
        .all()
    )
    return linked_files


def generate_freight_rfq_service(
    db: Session,
    import_file_id: int,
    recipient_name: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Generates structured Freight RFQ data, Email templates, and WhatsApp text
    based on the Import File, linked Purchase Orders, Packing Lists, and Supplier Address.
    """
    import_file = repo.get_import_file_by_id(db, import_file_id)
    if not import_file:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"ملف الاستيراد '{import_file_id}' غير موجود.",
        )

    # 1. Fetch linked POs and collect details
    from modules.purchase_orders.model import PurchaseOrder
    po_ids_list = import_file.po_ids or []
    linked_pos: List[PurchaseOrder] = db.query(PurchaseOrder).filter(
        (PurchaseOrder.import_file_id == import_file_id) |
        (PurchaseOrder.po_id.in_(po_ids_list) if po_ids_list else False) |
        (PurchaseOrder.po_number == (import_file.po_number or "---"))
    ).all()

    # Helper function to clean noise from commodity description
    def _clean_commodity_item(txt: str) -> str:
        if not txt:
            return ""
        noise_patterns = [
            r"weight\s+kg", r"gross\s+weight(?:\s+kg)?", r"net\s+weight(?:\s+kg)?",
            r"volume\s+mc", r"packages", r"country\s+of\s+origin\s*:\s*[A-Za-z]+",
            r"commessa\s+[0-9/\-]+", r"your\s+order[^\n]*", r"our\s+order[^\n]*",
            r"bolla\s+[^\n]*", r"dis\.\s*[0-9/\-]+", r"rev\.\s*[0-9/\-]+",
            r"n\.i\.art\.[^\n]*", r"dpr\s+633[^\n]*", r"v\.a\.t\.[^\n]*",
            r"bank\s+details[^\n]*", r"iban\s*:[^\n]*", r"swift\s*:[^\n]*",
            r"payment\s+condition[^\n]*", r"delivery\s+address[^\n]*",
            r"administration\s+manager[^\n]*",
        ]
        cleaned = txt
        for pat in noise_patterns:
            cleaned = re.sub(pat, "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,;|/-")
        return cleaned

    # 2. Extract Commodity, HS Codes & Descriptions
    commodities = set()
    hs_codes_set = set()
    total_cbm = 0.0
    gross_weight = 0.0
    net_weight = 0.0
    total_packages = 0
    package_breakdowns = []

    for po in linked_pos:
        if po.total_cbm:
            total_cbm += float(po.total_cbm)
        if po.total_gross_weight_kg:
            gross_weight += float(po.total_gross_weight_kg)
        if po.total_net_weight_kg:
            net_weight += float(po.total_net_weight_kg)
        if po.total_packages_count:
            total_packages += int(po.total_packages_count)

        po_hs = getattr(po, 'hs_code', None)
        if po_hs:
            clean_hs = re.sub(r"[^0-9]", "", str(po_hs).strip())
            if clean_hs:
                hs_codes_set.add(clean_hs)

        for line in getattr(po, 'line_items', []):
            desc = line.description_en or line.description_ar
            if desc:
                cleaned_desc = _clean_commodity_item(desc.strip())
                if cleaned_desc:
                    commodities.add(cleaned_desc)
            line_hs = getattr(line, 'hs_code', None)
            if not line_hs and getattr(line, 'tariff', None):
                line_hs = getattr(line.tariff, 'hs_code', None)
            if line_hs:
                clean_hs = re.sub(r"[^0-9]", "", str(line_hs).strip())
                if clean_hs:
                    hs_codes_set.add(clean_hs)

        for pl_item in getattr(po, 'packing_list_items', []):
            qty = int(pl_item.qty_pkg) if pl_item.qty_pkg else 1
            l_val = float(pl_item.length_cm or 0)
            w_val = float(pl_item.width_cm or 0)
            h_val = float(pl_item.height_cm or 0)
            dims = f"{qty} {pl_item.package_type or 'pkg'} @ {l_val:g} x {w_val:g} x {h_val:g} cm"
            package_breakdowns.append(dims)
            if getattr(pl_item, 'hs_code', None):
                clean_hs = re.sub(r"[^0-9]", "", str(pl_item.hs_code).strip())
                if clean_hs:
                    hs_codes_set.add(clean_hs)

    # Fallback to packing_lists_data from ImportFile if PO aggregates were 0
    if total_cbm == 0.0 and import_file.packing_lists_data:
        for p in import_file.packing_lists_data:
            total_cbm += float(p.get("cbm", 0.0))
            gross_weight += float(p.get("gross_weight_kg", 0.0))
            total_packages += int(p.get("total_packages", 0))

    imp_hs = getattr(import_file, 'hs_code', None)
    if imp_hs:
        clean_hs = re.sub(r"[^0-9]", "", str(imp_hs).strip())
        if clean_hs:
            hs_codes_set.add(clean_hs)

    commodity_str = " | ".join(sorted(commodities)) if commodities else (import_file.notes or "General Imported Cargo")
    hs_codes_str = ", ".join(sorted(hs_codes_set)) if hs_codes_set else "As per invoice / To be declared"
    
    # 3. Logistics Details & Air Freight Detection
    supplier = import_file.supplier
    supplier_address_parts = []
    if supplier:
        if getattr(supplier, 'address', None):
            supplier_address_parts.append(supplier.address)
        if getattr(supplier, 'city', None):
            supplier_address_parts.append(supplier.city)
        if getattr(supplier, 'country', None):
            supplier_address_parts.append(supplier.country)

    default_pickup_addr = ", ".join(supplier_address_parts) if supplier_address_parts else (import_file.pickup_address or "Supplier Factory Address")
    pickup_address = import_file.pickup_address or default_pickup_addr
    
    origin_country = supplier.country if supplier and getattr(supplier, 'country', None) else "Origin Port"
    default_pol = "London Gateway" if "UK" in origin_country or "United Kingdom" in origin_country else ("Shanghai Port" if "China" in origin_country or "CN" in origin_country else ("Jeddah Port" if "Saudi" in origin_country else "Port of Loading"))
    
    pol = import_file.port_of_loading or default_pol
    pod = import_file.port_of_discharge or "El Dekheila Port, Egypt (non TMT)"
    incoterm = import_file.incoterm_code or "EXW"
    free_days = import_file.target_free_days or 21
    service_type = import_file.service_type_preference or "Direct"

    # Detect if Air Freight or Courier or Multimodal
    mode_str = (import_file.shipment_mode or "").lower()
    pol_lower = (pol or "").lower()
    pod_lower = (pod or "").lower()
    is_courier = "courier" in mode_str or "بريد" in mode_str or "express" in mode_str
    is_air = ("air" in mode_str or "airport" in pol_lower or "airport" in pod_lower or "مطار" in pol_lower or "مطار" in pod_lower or "جوي" in mode_str or is_courier)
    is_multimodal = "multi" in mode_str or "متعدد" in mode_str

    # Calculate Volumetric & Chargeable Weight for Air / Courier.
    # Air uses the single configurable factor (system_parameters, CTO decision Q1). Courier keeps its own
    # express divisor (L x W x H cm / 5000 = 200 kg per CBM), which is a carrier convention, not the air factor.
    kg_per_cbm = COURIER_KG_PER_CBM if is_courier else air_volumetric_kg_per_cbm(db)
    volumetric_weight_air = cargo_math.volumetric_weight_kg(total_cbm, kg_per_cbm) if total_cbm > 0 else 0.0
    pl_vol_weight = 0.0
    for po in linked_pos:
        for pl_item in getattr(po, 'packing_list_items', []):
            qty = float(pl_item.qty_pkg or 1)
            l = float(pl_item.length_cm or 0)
            w = float(pl_item.width_cm or 0)
            h = float(pl_item.height_cm or 0)
            if l > 0 and w > 0 and h > 0:
                pl_vol_weight += cargo_math.volumetric_weight_kg(l * w * h / cargo_math.CM3_PER_M3, kg_per_cbm) * qty
    if pl_vol_weight > volumetric_weight_air:
        volumetric_weight_air = pl_vol_weight

    chargeable_weight = max(gross_weight, volumetric_weight_air) if is_air else gross_weight

    # Calculate Recommended Containers / Mode Description
    if is_courier:
        recommended_containers = f"Courier Express ({total_cbm:.2f} CBM | Chg Wt: {chargeable_weight:,.1f} kg)"
    elif is_air:
        recommended_containers = f"Air Freight ({total_cbm:.2f} CBM | Chg Wt: {chargeable_weight:,.1f} kg)"
    elif is_multimodal:
        recommended_containers = f"Multimodal Transport ({total_cbm:.2f} CBM | {gross_weight:,.1f} kg)"
    elif total_cbm >= 60:
        recommended_containers = "1 CTNR * 40HC + 1 CTNR * 20GP"
    elif total_cbm >= 30:
        recommended_containers = "1 CTNR * 40HC (40' High Cube)"
    elif total_cbm >= 15:
        recommended_containers = "1 CTNR * 20GP (20' General Purpose)"
    elif total_cbm > 0:
        recommended_containers = f"LCL ({total_cbm:.2f} CBM) / 20GP"
    else:
        recommended_containers = "40'HC / 20'GP"

    ready_date_str = import_file.cargo_ready_date.strftime("%d %B %Y") if import_file.cargo_ready_date else "End of Current Month"
    recipient = recipient_name.strip() if recipient_name and recipient_name.strip() else "Shipping Line / Forwarder"

    packages_str = f"{total_packages} Packages" if total_packages > 0 else "As per Packing List"
    if package_breakdowns:
        packages_str += "\n" + "\n".join(f"  • {pb}" for pb in package_breakdowns[:10])

    # 4. Evaluate Stackability (Stackable vs Non-Stackable vs Mixed)
    stackable_pkgs = 0
    non_stackable_pkgs = 0
    has_pl_items = False

    for po in linked_pos:
        pl_items = getattr(po, 'packing_list_items', [])
        if pl_items:
            has_pl_items = True
            for pl in pl_items:
                q = int(pl.qty_pkg or 1)
                if getattr(pl, 'is_stackable', None) is False or getattr(pl, 'is_stackable', None) == 0:
                    non_stackable_pkgs += q
                else:
                    stackable_pkgs += q
        else:
            po_stackable = getattr(po, 'is_pallet_stackable', None)
            po_pkg_count = int(po.total_packages_count or 1)
            if po_stackable is False:
                non_stackable_pkgs += po_pkg_count
            elif po_stackable is True:
                stackable_pkgs += po_pkg_count

    if not has_pl_items and import_file.packing_lists_data:
        for p in import_file.packing_lists_data:
            q = int(p.get("total_packages", 1))
            if p.get("is_stackable") is False:
                non_stackable_pkgs += q
            elif p.get("is_stackable") is True:
                stackable_pkgs += q

    if stackable_pkgs > 0 and non_stackable_pkgs > 0:
        stackability_str = f"Mixed ({stackable_pkgs} Pkgs Stackable, {non_stackable_pkgs} Pkgs Non-Stackable)"
    elif stackable_pkgs > 0 and non_stackable_pkgs == 0:
        stackability_str = "Stackable (Yes)"
    elif non_stackable_pkgs > 0 and stackable_pkgs == 0:
        stackability_str = "Non-Stackable (Do Not Double Stack)"
    else:
        if "crate" in packages_str.lower() or "pallet" in packages_str.lower():
            stackability_str = "Non-Stackable (Do Not Double Stack)"
        else:
            stackability_str = "Stackable (Yes)"

    special_reqs = import_file.shipping_instructions_notes or f"Must be {free_days} days free time at destination (DET/DEM), direct line preferred, delivery port {pod}."

    # 5. Generate Email Body Template
    if incoterm.upper() == "EXW":
        if is_air:
            email_body = f"""Dear {recipient},

Good day.
Could you please provide your best EXW (Ex Works) all-in air freight quotation for the below shipment:

• Incoterm: EXW (Ex Works)
• Commodity: "{commodity_str}"
• HS Code(s): {hs_codes_str}
• Shipment Mode: Air Freight (Total Volume: {total_cbm:.2f} CBM)
• Gross Weight: {gross_weight:,.1f} kg | Net Weight: {net_weight:,.1f} kg
• Chargeable Weight: {chargeable_weight:,.1f} kg (Volumetric Wt: {volumetric_weight_air:,.1f} kg)
• Number of Packages: {packages_str}
• Stackability: {stackability_str}

• Pickup Address:
  {import_file.supplier_name}
  {pickup_address}

• Airport of Departure (Preferred): {pol}
• Airport of Destination: {pod}
• Service: {service_type}
• Cargo Ready Date: {ready_date_str}

Kindly include:
1. EXW All-in Rate (Trucking from factory + Origin Airport Handling / OTHC + Export Customs Clearance + Air Freight)
2. Destination Terminal Handling & D/O fees (DTHC) for {pod}
3. Flight Schedule & Transit Time (T/T in days)
4. Earliest Flight Departure & ETD Date
5. Destination Storage / Free Time confirmation (if applicable)

We look forward to receiving your quotation ASAP.
Best regards,
{import_file.company_name} - Logistics & Import Dept.
"""
        else:
            email_body = f"""Dear {recipient},

Good day.
Could you please provide your best EXW (Ex Works) all-in freight quotation for the below shipment:

• Incoterm: EXW (Ex Works)
• Commodity: "{commodity_str}"
• HS Code(s): {hs_codes_str}
• Volume / Mode: {recommended_containers} (Total CBM: {total_cbm:.2f} m³)
• Gross Weight: {gross_weight:,.1f} kg | Net Weight: {net_weight:,.1f} kg
• Number of Packages: {packages_str}
• Stackability: {stackability_str}

• Pickup Address:
  {import_file.supplier_name}
  {pickup_address}

• Port of Loading (Preferred): {pol}
• Port of Discharge: {pod}
• Service: {service_type}
• Cargo Ready Date: {ready_date_str}
• Required Free Time: Must be {free_days} days free time at destination (DET/DEM)

Kindly include:
1. EXW All-in Rate (Trucking + Local Origin Port Fees / OTHC + Export Customs Clearance + Ocean Freight)
2. DTHC for {pod}
3. Transit Time (T/T in days)
4. Earliest Vessel Schedule & ETD Date
5. Free time at destination (DET/DEM) - Must be {free_days} days free time.

We look forward to receiving your quotation ASAP.
Best regards,
{import_file.company_name} - Logistics & Import Dept.
"""
    else:
        weight_line = f"• Total Volume: {total_cbm:.2f} m³ | Gross Weight: {gross_weight:,.1f} kg | Chargeable Weight: {chargeable_weight:,.1f} kg" if is_air else f"• Total Volume: {total_cbm:.2f} m³ | Total Gross Weight: {gross_weight:,.1f} kg"
        email_body = f"""Dear {recipient},

Good day.
Kindly share your best {incoterm} freight rates for {recommended_containers} based on the shipment details below:

• Incoterm: {incoterm}
• Commodity: "{commodity_str}"
• HS Code(s): {hs_codes_str}
• POL (Port of Loading / Airport): {pol}
• POD (Port of Discharge / Airport): {pod}
{weight_line}
• Number of Packages: {packages_str}
• Stackability: {stackability_str}
• Cargo Ready Date: {ready_date_str}
• Required Free Time: {free_days} days free time (FT) at destination
• Service: {service_type}

Kindly include:
1. Freight Rate ({incoterm} to {pod})
2. DTHC for {pod}
3. Transit Time & Earliest Schedule (ETD)
4. Free Time confirmation ({free_days} days FT at destination)

Special Instructions:
{special_reqs}

Thanks to share the competitive rates and earliest schedule ASAP.
Best regards,
{import_file.company_name} - Logistics & Import Dept.
"""

    # 6. Generate WhatsApp Text Template (100% Professional English)
    chg_wt_str = f" | Chg Wt: {chargeable_weight:,.1f} KG" if is_air else ""
    whatsapp_text = f"""🚢 *FREIGHT QUOTATION INQUIRY (RFQ)*
━━━━━━━━━━━━━━━━━━
🏢 *Requester / Importer:* {import_file.company_name}
📦 *Commodity:* {commodity_str}
🏷️ *HS Code(s):* {hs_codes_str}
📊 *Volume & Weight:* {recommended_containers} | {total_cbm:.2f} CBM | {gross_weight:,.1f} KG{chg_wt_str}
📦 *Packages & Stackability:* {total_packages} Pkgs | {stackability_str}
🌐 *Incoterm Rule:* {incoterm}
📍 *Port / Airport of Loading (POL):* {pol}
🏁 *Port / Airport of Discharge (POD):* {pod}
📅 *Cargo Ready Date:* {ready_date_str}
⏳ *Required Free Time:* {free_days} Days Free Time (FT at destination)
⚡ *Service Preference:* {service_type} Direct Line

{"📍 *Pickup / Factory Address:*\n" + pickup_address + "\n" if incoterm.upper() == 'EXW' else ""}
📝 *Special Instructions:*
{special_reqs}
━━━━━━━━━━━━━━━━━━
Kindly provide your most competitive all-in rates and earliest departure schedule. Thank you."""

    file_title = import_file.custom_file_number or import_file.import_file_code
    email_subject = f"Freight Rate Inquiry - {file_title} | {import_file.supplier_name} | {import_file.company_name} | {incoterm} | {recommended_containers}"

    return {
        "import_file_id": import_file.import_file_id,
        "import_file_code": import_file.import_file_code,
        "custom_file_number": import_file.custom_file_number,
        "company_name": import_file.company_name,
        "supplier_name": import_file.supplier_name,
        "incoterm_code": incoterm,
        "commodity": commodity_str,
        "hs_codes": list(hs_codes_set),
        "hs_codes_str": hs_codes_str,
        "shipment_mode": "Air Freight" if is_air else (import_file.shipment_mode or "Sea FCL"),
        "is_air": is_air,
        "recommended_containers": recommended_containers,
        "total_cbm": round(total_cbm, 3),
        "gross_weight_kg": round(gross_weight, 2),
        "net_weight_kg": round(net_weight, 2),
        "volumetric_weight_kg": round(volumetric_weight_air, 2),
        "chargeable_weight_kg": round(chargeable_weight, 2),
        "total_packages": total_packages,
        "packages_breakdown": packages_str,
        "stackability": stackability_str,
        "pickup_address": pickup_address,
        "port_of_loading": pol,
        "port_of_discharge": pod,
        "cargo_ready_date": ready_date_str,
        "target_free_days": free_days,
        "service_type": service_type,
        "special_requirements": special_reqs,
        "email_subject": email_subject,
        "email_body_template": email_body,
        "whatsapp_text_template": whatsapp_text,
    }
