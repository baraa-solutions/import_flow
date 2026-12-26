"""
modules/common/cargo_math.py
Pure cargo measurement math shared by purchase orders, the CBM calculator and shipping planning.

No database access and no I/O: callers pass every input, including the air volumetric factor
(``system_parameters.air_volumetric_kg_per_cbm(db)``, read once per request). The float operations and
their order are kept exactly as the purchase-order repository used them, so stored totals do not move.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Annotated, Any, Dict, Iterable, Literal, Optional, Sequence, Tuple

from pydantic import BeforeValidator

# ── Units ────────────────────────────────────────────────────────────────────────
LENGTH_UNITS: Tuple[str, ...] = ("mm", "cm", "m")
DEFAULT_LENGTH_UNIT = "cm"

# Weights within this distance of an integer are snapped to it (supplier sheets carry 16-decimal noise).
WEIGHT_SNAP_TOLERANCE = 0.005
# A packing-list gross weight closer than this to the commercial-invoice gross keeps the invoice value.
GROSS_WEIGHT_KEEP_TOLERANCE_KG = 0.1
CM3_PER_M3 = 1_000_000.0

# ── Shipping-mode / container recommendation thresholds (CBM calculator brackets) ──
AIR_MAX_CBM = 1.5
AIR_MAX_GROSS_KG = 300.0
LCL_MAX_CBM = 15.0
C20_ST_MAX_CBM = 33.0
C40_ST_MAX_CBM = 67.0
C40_HC_MAX_CBM = 76.0
# Loadable 40' HC volume for mixed (hybrid) loading vs flat-only loading.
C40_HC_HYBRID_LOAD_CBM = 74.0
C40_HC_FLAT_LOAD_CBM = 53.0

# Codes of enum_codes.SHIPPING_METHOD / enum_codes.CONTAINER_TYPE
METHOD_AIR, METHOD_LCL, METHOD_FCL = "AIR", "LCL", "FCL"
CONTAINER_LCL, CONTAINER_C20_ST, CONTAINER_C40_ST, CONTAINER_C40_HC = "LCL", "C20_ST", "C40_ST", "C40_HC"


def normalize_length_unit(unit: Optional[str]) -> str:
    """``None`` / blank -> ``cm``; otherwise one of ``LENGTH_UNITS`` (case-insensitive). Raises ``ValueError``."""
    text = (unit or "").strip().lower() or DEFAULT_LENGTH_UNIT
    if text not in LENGTH_UNITS:
        raise ValueError(f"Unknown length unit: {unit!r}")
    return text


def _coerce_length_unit(value: Any) -> Any:
    """Schema pre-validation: None / blank -> cm, text is stripped and lower-cased; anything else is left for the
    ``Literal`` check (an unknown unit is a 422)."""
    if value is None:
        return DEFAULT_LENGTH_UNIT
    if isinstance(value, str):
        return value.strip().lower() or DEFAULT_LENGTH_UNIT
    return value


# Pydantic field type for a length unit in requests (PO packing rows, CBM calculator items).
LengthUnit = Annotated[Literal["mm", "cm", "m"], BeforeValidator(_coerce_length_unit)]


def to_metres(length: float, width: float, height: float, unit: Optional[str] = DEFAULT_LENGTH_UNIT) -> Tuple[float, float, float]:
    u = normalize_length_unit(unit)
    if u == "mm":
        return length / 1000.0, width / 1000.0, height / 1000.0
    if u == "m":
        return length, width, height
    return length / 100.0, width / 100.0, height / 100.0


def to_cm(length: float, width: float, height: float, unit: Optional[str] = DEFAULT_LENGTH_UNIT) -> Tuple[float, float, float]:
    u = normalize_length_unit(unit)
    if u == "mm":
        return length / 10.0, width / 10.0, height / 10.0
    if u == "m":
        return length * 100.0, width * 100.0, height * 100.0
    return length, width, height


def snap_weight(value: float) -> float:
    """``value`` rounded to the nearest integer when it is within ``WEIGHT_SNAP_TOLERANCE`` of it."""
    nearest = round(value)
    return float(nearest) if abs(value - nearest) < WEIGHT_SNAP_TOLERANCE else value


# ── Weight units & divisor-based air volumetric weight (IATA: L x W x H [cm] / divisor) ──
WEIGHT_UNITS: Tuple[str, ...] = ("kg", "lb")
DEFAULT_WEIGHT_UNIT = "kg"
KG_PER_LB = 0.45359237


def normalize_weight_unit(unit: Optional[str]) -> str:
    """``None`` / blank -> ``kg``; ``kgs`` / ``lbs`` aliases accepted (case-insensitive). Raises ``ValueError``."""
    text = (unit or "").strip().lower() or DEFAULT_WEIGHT_UNIT
    text = {"kgs": "kg", "kgm": "kg", "lbs": "lb"}.get(text, text)
    if text not in WEIGHT_UNITS:
        raise ValueError(f"Unknown weight unit: {unit!r}")
    return text


def to_kg(weight: float, unit: Optional[str] = DEFAULT_WEIGHT_UNIT) -> float:
    return weight * KG_PER_LB if normalize_weight_unit(unit) == "lb" else weight


def divisor_volumetric_weight_kg(
    length: float, width: float, height: float, unit: Optional[str], quantity: float, divisor: float
) -> float:
    """Air / courier volumetric weight of ``quantity`` identical packages: ``L x W x H (cm) / divisor x qty``,
    dimensions normalised to cm first. Any non-positive dimension, quantity or divisor gives 0 (unknown, not
    an error: GP-001 progressive entry)."""
    if divisor is None or divisor <= 0 or quantity is None or quantity <= 0:
        return 0.0
    l_cm, w_cm, h_cm = to_cm(length or 0.0, width or 0.0, height or 0.0, unit)
    if l_cm <= 0 or w_cm <= 0 or h_cm <= 0:
        return 0.0
    return (l_cm * w_cm * h_cm) / divisor * quantity


def volumetric_weight_kg(cbm: float, kg_per_cbm: float) -> float:
    return cbm * kg_per_cbm


def chargeable_weight_kg(gross_kg: float, cbm: float, kg_per_cbm: float) -> float:
    """Air chargeable weight: ``max(gross, round(cbm * factor, 2))``."""
    return max(gross_kg, round(volumetric_weight_kg(cbm, kg_per_cbm), 2))


# ── Road Freight & Non-Stackable LCL / Clearance Calculations ─────────────────────
TRAILER_WIDTH_M = 2.40
TRAILER_MAX_LDM = 13.6
LCL_DEFAULT_CLEARANCE_HEIGHT_M = 2.20
AIR_LOWER_DECK_CLEARANCE_HEIGHT_M = 1.60
ROAD_CLEARANCE_HEIGHT_M = 2.40
OCEAN_TON_KG = 1000.0


def floor_area_m2(length_m: float, width_m: float, quantity: float = 1.0) -> float:
    """Floor surface footprint in square meters (m²)."""
    return round(length_m * width_m * quantity, 4)


def ldm(floor_area: float, trailer_width_m: float = TRAILER_WIDTH_M) -> float:
    """Road Freight / Trucking Loading Meters (LDM) based on standard trailer internal width."""
    return round(floor_area / trailer_width_m, 2)


def lcl_chargeable_cbm(
    physical_cbm: float,
    floor_area: float,
    is_stackable: bool = True,
    clearance_height_m: float = LCL_DEFAULT_CLEARANCE_HEIGHT_M,
) -> float:
    """Ocean LCL Chargeable CBM: applies clearance height factor if cargo is non-stackable."""
    if is_stackable:
        return round(physical_cbm, 4)
    return round(max(physical_cbm, floor_area * clearance_height_m), 4)


# ── Line items / packing rows / pallets ──────────────────────────────────────────

@dataclass(frozen=True)
class LineTotals:
    quantity: float
    total_price: float
    total_cbm: float
    gross_weight_kg: float
    net_weight_kg: float


def line_totals(quantity: float, unit_price: float, cbm_per_unit: float,
                gross_weight_kg: float = 0.0, net_weight_kg: float = 0.0) -> LineTotals:
    """Commercial line: price rounded to 2 decimals, CBM to 4. Weights are line totals as entered."""
    return LineTotals(
        quantity=quantity,
        total_price=round(quantity * unit_price, 2),
        total_cbm=round(quantity * cbm_per_unit, 4),
        gross_weight_kg=gross_weight_kg,
        net_weight_kg=net_weight_kg,
    )


@dataclass(frozen=True)
class PackingRowTotals:
    qty_pkg: float
    length_cm: float
    width_cm: float
    height_cm: float
    total_net_weight_kg: float
    total_gross_weight_kg: float
    total_cbm: float
    chargeable_weight_kg: float
    floor_area_m2: float = 0.0
    billed_cbm: float = 0.0
    is_stackable: bool = True


def packing_row_totals(
    qty_pkg: float,
    net_weight_unit_kg: float,
    gross_weight_unit_kg: float,
    length: Optional[float],
    width: Optional[float],
    height: Optional[float],
    unit: Optional[str],
    direct_cbm: Optional[float],
    kg_per_cbm: float,
    is_stackable: bool = True,
    clearance_height_m: float = LCL_DEFAULT_CLEARANCE_HEIGHT_M,
) -> PackingRowTotals:
    """One packing-list row. Dimensions are per package in ``unit``; stored dimensions are cm.

    CBM comes from the dimensions when all three are positive, otherwise the directly entered ``direct_cbm``.
    Weights are always kg (``weight_unit`` is only the declared UOM label, never converted)."""
    l_val, w_val, h_val = length or 0.0, width or 0.0, height or 0.0
    l_m, w_m, h_m = to_metres(l_val, w_val, h_val, unit)
    l_cm, w_cm, h_cm = to_cm(l_val, w_val, h_val, unit)
    tot_net = round(qty_pkg * net_weight_unit_kg, 16)
    tot_gross = round(qty_pkg * gross_weight_unit_kg, 16)
    if l_m > 0 and w_m > 0 and h_m > 0:
        tot_cbm = round(qty_pkg * (l_m * w_m * h_m), 4)
    else:
        tot_cbm = float(direct_cbm or 0.0)

    area_m2 = floor_area_m2(l_m, w_m, qty_pkg) if (l_m > 0 and w_m > 0) else 0.0
    if is_stackable:
        billed_cbm = tot_cbm
    else:
        billed_cbm = lcl_chargeable_cbm(tot_cbm, area_m2, is_stackable=False, clearance_height_m=clearance_height_m)

    effective_cbm = billed_cbm if not is_stackable else tot_cbm
    return PackingRowTotals(
        qty_pkg=qty_pkg,
        length_cm=l_cm,
        width_cm=w_cm,
        height_cm=h_cm,
        total_net_weight_kg=tot_net,
        total_gross_weight_kg=tot_gross,
        total_cbm=tot_cbm,
        chargeable_weight_kg=chargeable_weight_kg(tot_gross, effective_cbm, kg_per_cbm),
        floor_area_m2=area_m2,
        billed_cbm=billed_cbm,
        is_stackable=is_stackable,
    )


@dataclass(frozen=True)
class PalletTotals:
    cbm: float = 0.0
    gross_kg: float = 0.0
    count: int = 0


def _field(row: Any, name: str) -> Any:
    value = row.get(name) if isinstance(row, dict) else getattr(row, name, None)
    return value or 0


def pallet_plan_totals(plan: Optional[Iterable[Any]]) -> PalletTotals:
    """Totals of a pallet plan (rows as dicts or objects with ``pallet_count``, ``length_cm``, ``width_cm``,
    ``height_cm``, ``gross_weight_per_pallet_kg``). Rows with no pallets are ignored."""
    cbm = 0.0
    gross = 0.0
    count = 0
    for row in plan or ():
        p_cnt = int(_field(row, "pallet_count"))
        if p_cnt <= 0:
            continue
        p_l = float(_field(row, "length_cm"))
        p_w = float(_field(row, "width_cm"))
        p_h = float(_field(row, "height_cm"))
        p_wt = float(_field(row, "gross_weight_per_pallet_kg"))
        count += p_cnt
        if p_l > 0 and p_w > 0 and p_h > 0:
            cbm += round((p_l * p_w * p_h / CM3_PER_M3) * p_cnt, 4)
        if p_wt > 0:
            gross += p_wt * p_cnt
    return PalletTotals(cbm=cbm, gross_kg=snap_weight(gross), count=count)


@dataclass(frozen=True)
class PalletFallback:
    """Uniform pallets declared on the PO header (used when there is no pallet plan). Floats / int only:
    convert database Decimals when building it."""
    count: int
    length_cm: float
    width_cm: float
    height_cm: float

    def cbm(self) -> float:
        if self.count > 0 and self.length_cm > 0 and self.width_cm > 0 and self.height_cm > 0:
            return round((self.length_cm * self.width_cm * self.height_cm / CM3_PER_M3) * self.count, 4)
        return 0.0


@dataclass(frozen=True)
class CargoTotals:
    amount_fob: float = 0.0
    cbm: float = 0.0
    gross_kg: float = 0.0
    net_kg: float = 0.0
    packages: int = 0
    pallet_count: Optional[int] = None  # set when the pallet plan defines the pallet count
    total_floor_area_m2: float = 0.0
    total_billed_cbm: float = 0.0


def compute_po_totals(
    lines: Optional[Sequence[LineTotals]],
    packing_rows: Optional[Sequence[PackingRowTotals]],
    pallet_plan: Optional[Iterable[Any]],
    pallet_fallback: Optional[PalletFallback] = None,
    base: CargoTotals = CargoTotals(),
) -> CargoTotals:
    """Purchase-order totals. Precedence (later wins):

    1. commercial lines (``None`` keeps ``base``, e.g. an update that does not resend the lines);
       packages fall back to the commercial quantity (truncated) when nothing better exists;
    2. packing list: CBM, gross (kept from the lines when within 0.1 kg), net and package count;
    3. pallet plan: CBM, gross and package count = pallet count; otherwise the header pallet fallback
       overrides CBM and packages.
    """
    fob, cbm, gross, net, pkgs = base.amount_fob, base.cbm, base.gross_kg, base.net_kg, base.packages
    total_floor_area_m2 = 0.0
    total_billed_cbm = 0.0
    has_non_stackable = False

    if lines is not None:
        fob = cbm = gross = net = 0.0
        pkgs = 0
        for line in lines:
            fob += line.total_price
            cbm += line.total_cbm
            gross += line.gross_weight_kg
            net += line.net_weight_kg
            pkgs += int(line.quantity)  # pinned (Q8): commercial units count as packages without a packing list

    if packing_rows:
        pkg_net = pkg_gross = pkg_cbm = pkg_count = 0.0
        for row in packing_rows:
            pkg_net += row.total_net_weight_kg
            pkg_gross += row.total_gross_weight_kg
            pkg_cbm += row.total_cbm
            pkg_count += row.qty_pkg
            total_floor_area_m2 += getattr(row, "floor_area_m2", 0.0)
            row_billed = getattr(row, "billed_cbm", row.total_cbm)
            total_billed_cbm += row_billed
            if getattr(row, "is_stackable", True) is False:
                has_non_stackable = True
        if pkg_cbm > 0:
            cbm = pkg_cbm
        if pkg_gross > 0:
            pkg_gross = snap_weight(pkg_gross)
            if not (gross > 0 and abs(gross - pkg_gross) < GROSS_WEIGHT_KEEP_TOLERANCE_KG):
                gross = pkg_gross
        pkg_net = snap_weight(pkg_net)
        if pkg_net > 0:
            net = pkg_net
        if pkg_count > 0:
            pkgs = int(pkg_count)

    pallet_count: Optional[int] = None
    pallets = pallet_plan_totals(pallet_plan)
    if pallets.cbm > 0:
        cbm = pallets.cbm
    if pallets.gross_kg > 0:
        gross = pallets.gross_kg
    if pallets.count > 0:
        pkgs = pallets.count
        pallet_count = pallets.count
    elif pallet_fallback is not None:
        fallback_cbm = pallet_fallback.cbm()
        if fallback_cbm > 0:
            cbm = fallback_cbm
            pkgs = pallet_fallback.count

    return CargoTotals(
        amount_fob=fob,
        cbm=cbm,
        gross_kg=gross,
        net_kg=net,
        packages=pkgs,
        pallet_count=pallet_count,
        total_floor_area_m2=round(total_floor_area_m2, 4),
        total_billed_cbm=round(total_billed_cbm, 4) if has_non_stackable else round(cbm, 4),
    )


# ── Shipping mode / container recommendation ─────────────────────────────────────

@dataclass(frozen=True)
class ContainerRecommendation:
    shipping_method: str                 # SHIPPING_METHOD code
    container_type: Optional[str]        # CONTAINER_TYPE code, None for air
    container_count: int


def recommend_container(total_cbm: float, total_gross_kg: float) -> ContainerRecommendation:
    if total_cbm <= AIR_MAX_CBM and total_gross_kg <= AIR_MAX_GROSS_KG:
        return ContainerRecommendation(METHOD_AIR, None, 0)
    if total_cbm <= LCL_MAX_CBM:
        return ContainerRecommendation(METHOD_LCL, CONTAINER_LCL, 1)
    if total_cbm <= C20_ST_MAX_CBM:
        return ContainerRecommendation(METHOD_FCL, CONTAINER_C20_ST, 1)
    if total_cbm <= C40_ST_MAX_CBM:
        return ContainerRecommendation(METHOD_FCL, CONTAINER_C40_ST, 1)
    # one 40' HC up to C40_HC_MAX_CBM (ceil = 1 for 67 < cbm <= 76), then as many as needed
    return ContainerRecommendation(METHOD_FCL, CONTAINER_C40_HC, math.ceil(total_cbm / C40_HC_MAX_CBM))


def container_counts_40hc(total_cbm: float) -> Tuple[int, int, int]:
    """(hybrid count, flat-only count, containers saved by hybrid loading); 1/1/0 for an empty load."""
    hybrid = math.ceil(total_cbm / C40_HC_HYBRID_LOAD_CBM) if total_cbm > 0 else 1
    flat = math.ceil(total_cbm / C40_HC_FLAT_LOAD_CBM) if total_cbm > 0 else 1
    return hybrid, flat, max(0, flat - hybrid)


# ── Revenue Ton & Advanced Stacking Cargo Outputs ─────────────────────────────
def ocean_revenue_ton(chargeable_cbm: float, gross_weight_kg: float) -> float:
    """Ocean Freight Revenue Ton (RT): max(Chargeable CBM, Weight in Metric Tons)."""
    weight_tons = gross_weight_kg / OCEAN_TON_KG
    return round(max(chargeable_cbm, weight_tons), 3)


def air_chargeable_weight_with_stacking(
    physical_cbm: float,
    gross_weight_kg: float,
    floor_area: float,
    is_stackable: bool = True,
    clearance_height_m: float = AIR_LOWER_DECK_CLEARANCE_HEIGHT_M,
    divisor: float = 6000.0,
) -> float:
    """Air freight chargeable weight factoring in vertical clearance for non-stackable cargo.

    If stackable, standard volumetric weight: (physical_cbm * 1,000,000) / divisor.
    If non-stackable, the minimum height billed is clearance_height_m * 100 cm (160 cm),
    so billed volume is max(physical_cbm, floor_area * clearance_height_m), and volumetric
    weight is (billed_cbm * 1,000,000) / divisor.
    Chargeable weight is max(gross_weight_kg, billed_volumetric_weight).
    """
    if is_stackable:
        billed_cbm = physical_cbm
    else:
        billed_cbm = max(physical_cbm, floor_area * clearance_height_m)
    eff_divisor = divisor if divisor and divisor > 0 else 6000.0
    billed_volumetric_weight = (billed_cbm * CM3_PER_M3) / eff_divisor
    return round(max(gross_weight_kg, billed_volumetric_weight), 2)


def compute_cargo_line_outputs(
    length: float = 0.0,
    width: float = 0.0,
    height: float = 0.0,
    quantity: float = 1.0,
    gross_weight_kg: float = 0.0,
    unit: Optional[str] = None,
    is_stackable: bool = True,
    shipment_mode: Optional[str] = None,
    divisor: float = 6000.0,
    clearance_height_m: Optional[float] = None,
    trailer_width_m: float = TRAILER_WIDTH_M,
    *,
    length_m: Optional[float] = None,
    width_m: Optional[float] = None,
    height_m: Optional[float] = None,
    physical_cbm: Optional[float] = None,
    floor_area: Optional[float] = None,
    floor_area_m2: Optional[float] = None,
) -> Dict[str, float]:
    """Pure cargo line math outputs factoring in stacking, clearance loss of height, and transport mode.

    Returns:
        dict with: physical_cbm, floor_area_m2, billed_cbm, loss_of_height_cbm, chargeable_weight_kg, ldm.
    """
    if length_m is not None and width_m is not None and height_m is not None:
        l_m, w_m, h_m = length_m, width_m, height_m
    elif unit is not None:
        l_m, w_m, h_m = to_metres(length, width, height, unit)
    elif length > 0 or width > 0 or height > 0:
        l_m, w_m, h_m = to_metres(length, width, height, DEFAULT_LENGTH_UNIT)
    else:
        l_m = w_m = h_m = 0.0

    if physical_cbm is not None:
        phys_cbm = round(physical_cbm, 4)
    else:
        phys_cbm = round(quantity * l_m * w_m * h_m, 4)

    area_input = floor_area_m2 if floor_area_m2 is not None else floor_area
    if area_input is not None:
        area = round(area_input, 4)
    else:
        area = round(l_m * w_m * quantity, 4)

    mode = (shipment_mode or "").strip().upper()
    if is_stackable:
        billed = phys_cbm
    else:
        if mode in ("SEA", "LCL", "FCL", "OCEAN"):
            clearance = clearance_height_m if clearance_height_m is not None else LCL_DEFAULT_CLEARANCE_HEIGHT_M
            billed = lcl_chargeable_cbm(phys_cbm, area, is_stackable=False, clearance_height_m=clearance)
        elif mode in ("ROAD", "TRUCK"):
            clearance = clearance_height_m if clearance_height_m is not None else ROAD_CLEARANCE_HEIGHT_M
            billed = round(max(phys_cbm, area * clearance), 4)
        elif mode in ("AIR",):
            clearance = clearance_height_m if clearance_height_m is not None else AIR_LOWER_DECK_CLEARANCE_HEIGHT_M
            billed = round(max(phys_cbm, area * clearance), 4)
        else:
            clearance = clearance_height_m if clearance_height_m is not None else AIR_LOWER_DECK_CLEARANCE_HEIGHT_M
            billed = round(max(phys_cbm, area * clearance), 4)

    loss_of_height = max(0.0, round(billed - phys_cbm, 4))
    eff_divisor = divisor if divisor and divisor > 0 else 6000.0
    vol_weight = (billed * CM3_PER_M3) / eff_divisor
    chg_weight = round(max(gross_weight_kg, vol_weight), 2)
    loading_meters = ldm(area, trailer_width_m)

    return {
        "physical_cbm": phys_cbm,
        "floor_area_m2": area,
        "billed_cbm": billed,
        "loss_of_height_cbm": loss_of_height,
        "chargeable_weight_kg": chg_weight,
        "ldm": loading_meters,
    }
