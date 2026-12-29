"""
Egyptian Customs Duty Calculation Engine Sub-Service
(modules/customs_tariff/tariff_calculation_service.py)

Decomposed from customs_tariff/service.py:
- Single-item customs duty estimation (CIF, duty, VAT, schedule tax, dev fee, svc fee)
- Multi-item customs duty calculation (Nafeza Statement engine, line-level apportionment)
- Statutory / deemed insurance and freight resolution
- Largest-remainder line allocation math
- Nafeza fee codes collection engine
- Official customs exchange rate resolution
- Import file duty simulation and consultation session linking (PL-07)
"""
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP, ROUND_FLOOR
from typing import Any, Dict, List, Optional, Set, Tuple

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from modules.common.errors import CodedHTTPException
from modules.common.incoterm_freight_rules import (
    EXPORTER_PAYS_FREIGHT,
    IMPORTER_PAYS_FREIGHT,
    is_insurance_included,
    normalize_incoterm,
)
from modules.common.system_parameters import get_float_parameter
from modules.common.validators import ensure_file_open
from . import repository
from .schemas import (
    CustomsDutyBreakdown,
    CustomsDutyEstimateRequest,
    ImportFileCustomsSimulationRequest,
    ImportFileCustomsSimulationResponse,
    MultiItemCustomsBreakdown,
    MultiItemCustomsEstimateLine,
    MultiItemCustomsEstimateRequest,
    MultiItemCustomsLineBreakdown,
    TradeRemedyLineDuty,
)
from .trade_remedy_service import resolve_trade_remedy_duties, trade_remedy_notice
from .tariff_agreements_service import (
    EXEMPTIONS_REGISTRY,
    _agreement_duty_rate,
    _resolve_origin_iso2,
    apply_exemption,
)


def _round(value: Any) -> Decimal:
    """Helper to round financial decimals to 2 decimal places using HALF_UP."""
    if not isinstance(value, Decimal):
        value = Decimal(str(value))
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _parse_decimal(raw: str, default: str = "0.00") -> Decimal:
    """Helper to safely parse string/numeric inputs into Decimal without binary float rounding errors."""
    try:
        val = str(raw).strip()
        if not val:
            return Decimal(default)
        return Decimal(val)
    except Exception:
        return Decimal(default)


def _allocate(total: Decimal, weights: List[Decimal]) -> List[Decimal]:
    """Allocate a total decimal amount across items based on weights using the largest-remainder method.

    Guarantees that sum(shares) == _round(total) exactly.
    On ties for fractional cents, higher-index items receive the remainder penny.
    """
    if not weights:
        return []
    target = _round(total)
    total_weight = sum(weights)
    if total_weight <= Decimal("0.00"):
        return [Decimal("0.00")] * len(weights)

    shares = [(w / total_weight) * target for w in weights]
    bases = [s.quantize(Decimal("0.01"), rounding=ROUND_FLOOR) for s in shares]
    current_sum = sum(bases)
    diff = target - current_sum
    cents = int((diff * Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))

    if cents > 0:
        remainders = [(i, s - b) for i, (s, b) in enumerate(zip(shares, bases))]
        remainders.sort(key=lambda x: (x[1], x[0]), reverse=True)
        for i in range(min(cents, len(weights))):
            idx = remainders[i][0]
            bases[idx] += Decimal("0.01")
    elif cents < 0:
        remainders = [(i, s - b) for i, (s, b) in enumerate(zip(shares, bases))]
        remainders.sort(key=lambda x: (x[1], x[0]))
        for i in range(min(-cents, len(weights))):
            idx = remainders[i][0]
            bases[idx] -= Decimal("0.01")

    return [_round(b) for b in bases]


def resolve_insurance_freight(
    invoice_total_value_fc: Decimal,
    exchange_rate: Decimal,
    actual_insurance_egp: Decimal,
    actual_freight_egp: Decimal,
    has_insurance_document: bool,
    has_freight_document: bool,
    deemed_insurance_rate: Decimal = Decimal("0.01"),
    deemed_freight_rate: Decimal = Decimal("0.020"),
    freight_currency: str = "EGP",
    freight_foreign_amount: Decimal = Decimal("0.00"),
    freight_exchange_rate: Optional[Decimal] = None,
    packaging_egp: Decimal = Decimal("0.00"),
    incoterm: Optional[str] = None,
) -> Tuple[Decimal, Decimal, str, str, Decimal]:
    """
    حساب وتأكيد قيم التأمين والنولون الفعلي أو الحكمي (Statutory / Deemed Costs)
    يدعم تحويل النولون الفعلي بالعملة الأجنبية باستخدام معامل تحويل النولون الفعلي أو سعر الصرف الأساسي
    """
    fob_value_egp = _round((invoice_total_value_fc * exchange_rate) + packaging_egp)
    norm_inco = normalize_incoterm(incoterm)

    # Resolution of Freight first (support foreign currency freight & specific freight exchange rate)
    effective_actual_freight_egp = actual_freight_egp
    if freight_currency and freight_currency.upper() != "EGP" and freight_foreign_amount > Decimal("0.00"):
        frt_rate = freight_exchange_rate if (freight_exchange_rate and freight_exchange_rate > Decimal("0.00")) else Decimal("0.00")
        effective_actual_freight_egp = _round(freight_foreign_amount * frt_rate)

    if (has_freight_document and effective_actual_freight_egp >= Decimal("0.00")) or (
        norm_inco in EXPORTER_PAYS_FREIGHT and effective_actual_freight_egp <= Decimal("0.00")
    ):
        resolved_freight = (
            Decimal("0.00")
            if effective_actual_freight_egp == Decimal("0.00")
            else effective_actual_freight_egp
        )
        freight_source = "actual"
    else:
        resolved_freight = _round(fob_value_egp * deemed_freight_rate)
        freight_source = "deemed"

    # Resolution of Insurance (D1+D3: CIF/CIP exclude deemed & issued cert from customs base)
    if is_insurance_included(norm_inco):
        resolved_insurance = Decimal("0.00")
        insurance_source = "actual"
    elif has_insurance_document and actual_insurance_egp > Decimal("0.00"):
        resolved_insurance = actual_insurance_egp
        insurance_source = "actual"
    else:
        resolved_insurance = _round((fob_value_egp + resolved_freight) * deemed_insurance_rate)
        insurance_source = "deemed"

    return resolved_insurance, resolved_freight, insurance_source, freight_source, fob_value_egp


def calc_collection_fees(
    fee_codes: List[repository.FeeCode],
    duty_amount: Decimal,
    service_fee_amount: Decimal,
    vat_amount: Decimal,
) -> dict:
    """
    حساب تفاصيل الرسوم والإقرارات الرسمية نافذة (Fee Codes Collection Engine)
    """
    computed: dict = {}
    itemized: List[dict] = []
    reference_map = {
        "duty_amount": duty_amount,
        "service_fee_amount": service_fee_amount,
        "vat_amount": vat_amount,
    }

    # Stage 1: Flat & Reference Fee Codes
    for fc in fee_codes:
        if fc.calculation_type == "flat":
            computed[fc.code] = Decimal(str(fc.flat_amount or 0))
        elif fc.calculation_type == "reference":
            computed[fc.code] = reference_map.get(fc.reference_source, Decimal("0.00"))

    # Stage 2: Derived Fee Codes (depends on stage 1 codes)
    for fc in fee_codes:
        if fc.calculation_type == "derived" and fc.derived_formula_base_codes:
            base_codes = [c.strip() for c in fc.derived_formula_base_codes.split(",")]
            base_sum = sum(computed.get(c, Decimal("0.00")) for c in base_codes)
            computed[fc.code] = _round(base_sum * (Decimal(str(fc.derived_formula_rate or 0)) / Decimal("100")))

    groups: dict = {}
    group_items: dict = {}
    for fc in fee_codes:
        group_name = fc.collection_group
        val = computed.get(fc.code, Decimal("0.00"))
        groups.setdefault(group_name, Decimal("0.00"))
        groups[group_name] += val

        fee_nature = "STATUTORY_TAX" if fc.calculation_type == "reference" else "REFERENCE"
        item_info = {
            "code": fc.code,
            "name_ar": fc.name_ar,
            "collection_group": fc.collection_group,
            "calculation_type": fc.calculation_type,
            "fee_nature": fee_nature,
            "calculated_amount": float(val),
        }
        itemized.append(item_info)
        group_items.setdefault(group_name, []).append(item_info)

    total_sum = sum(groups.values())
    non_tax_total = sum(
        computed.get(fc.code, Decimal("0.00"))
        for fc in fee_codes
        if fc.calculation_type in ("flat", "derived")
    )
    return {
        "by_code": {k: float(v) for k, v in computed.items()},
        "by_group": {k: float(v) for k, v in groups.items()},
        "itemized_fees": itemized,
        "group_items": {k: v for k, v in group_items.items()},
        "grand_total": float(total_sum),
        "non_tax_total": float(non_tax_total),
    }


def _require_tariff_rate(tariff: repository.CustomsTariff, field: str, override: Optional[Decimal] = None) -> Decimal:
    """Resolve a tariff rate or raise 422 CT_TARIFF_RATE_MISSING when a required rate is missing."""
    if override is not None:
        return Decimal(str(override))
    val = getattr(tariff, field, None)
    if val is None:
        raise CodedHTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "CT_TARIFF_RATE_MISSING",
            f"النسبة الجمركية المطلوبة ({field}) غير مسجلة للبند الجمركي {tariff.hs_code}.",
            hs_code=tariff.hs_code,
            field=field,
        )
    return Decimal(str(val))


def _customs_rate(
    db: Session, currency: str, on_date: Optional[date] = None
) -> Tuple[Decimal, Optional[date], Optional[int]]:
    """Resolves the official Egyptian customs exchange rate for a given currency on a target date.

    Returns (rate as Decimal, effective_date, rate_id).
    Raises HTTPException 422 with code CT_CUSTOMS_RATE_MISSING if no rate is registered or currency is unknown.
    """
    code = (currency or "").upper().strip()
    ref_date = on_date or date.today()
    if code == "EGP":
        return Decimal("1.0"), ref_date, None

    from modules.currencies.service import CurrencyService

    c_service = CurrencyService(db)
    try:
        r_val, r_date, r_id = c_service._get_rate_to_egp(code, rate_type="customs", as_of_date=ref_date)
    except HTTPException:
        raise CodedHTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "CT_CUSTOMS_RATE_MISSING",
            f"لا يوجد سعر صرف جمركي مسجل للعملة {code} بتاريخ {ref_date}.",
            currency=code,
            on_date=ref_date.isoformat() if isinstance(ref_date, (date, datetime)) else str(ref_date),
        )
    if r_id is None or r_val is None or r_val <= 0:
        raise CodedHTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "CT_CUSTOMS_RATE_MISSING",
            f"لا يوجد سعر صرف جمركي مسجل للعملة {code} بتاريخ {ref_date}.",
            currency=code,
            on_date=ref_date.isoformat() if isinstance(ref_date, (date, datetime)) else str(ref_date),
        )
    return Decimal(str(r_val)), r_date, r_id


# ==================================================
# Egyptian Customs Duty Calculation Engine (7.2)
# ==================================================

def estimate_customs_duty_service(
    db: Session, request: CustomsDutyEstimateRequest
) -> CustomsDutyBreakdown:
    """
    محرك الحساب الجمركي المصري للبند المنفرد (Single Item Customs Engine)
    """
    on_date = request.estimate_date or date.today()
    tariff = repository.get_active_tariff_on_date(db, request.hs_code, on_date, strict=True)

    if not tariff:
        raise HTTPException(
            status_code=422,
            detail=(
                f"لا يوجد بند تعريفة فعّال لكود {request.hs_code} بتاريخ {on_date}. "
                "لا يمكن إكمال الحساب بنسبة افتراضية — أضف البند لجدول customs_tariffs أولاً."
            ),
        )

    cif = request.cif_value
    freight = request.freight

    # Convert numeric fields to Decimal safely (fail closed if any required rate is NULL)
    standard_duty_rate = _require_tariff_rate(tariff, "customs_duty_rate")
    vat_rate = _require_tariff_rate(tariff, "vat_rate")
    schedule_rate = _require_tariff_rate(tariff, "schedule_tax_rate")
    dev_rate = _require_tariff_rate(tariff, "development_fee_rate")
    import_fee_rate = _require_tariff_rate(tariff, "import_fee_rate")
    svc_fee_rate = _require_tariff_rate(tariff, "customs_service_fee_rate")

    # Trade Agreements Preferential Tariff Check (DB ONLY, NEVER from origin country alone!)
    # Only explicit preferential_status == 'PREFERENTIAL' qualifies for preferential DB agreement rate.
    effective_pref_status = request.preferential_status or "UNDETERMINED"
    effective_duty_rate = standard_duty_rate
    trade_agreement_name = None
    conditions_note = None
    if effective_pref_status == "PREFERENTIAL" and request.origin_country:
        origin_clean = request.origin_country.upper()
        db_agreements = repository.get_agreements_by_hs_code(db, request.hs_code, origin_clean, on_date=on_date)
        if db_agreements:
            ag_db = db_agreements[0]
            trade_agreement_name = ag_db.agreement_name
            conditions_note = ag_db.conditions_note
            effective_duty_rate = _agreement_duty_rate(standard_duty_rate, ag_db)

    # Calculation Steps (dual study: with vs without exemption; UNDETERMINED gets standard in both)
    standard_duty_amount = _round(cif * (standard_duty_rate / Decimal("100")))
    import_duty_amount = _round(cif * (effective_duty_rate / Decimal("100")))
    schedule_tax_amount = _round(cif * (schedule_rate / Decimal("100")))
    development_fee_amount = _round(cif * (dev_rate / Decimal("100")))
    import_fee_amount = _round(cif * (import_fee_rate / Decimal("100")))
    customs_service_fee_amount = _round(cif * (svc_fee_rate / Decimal("100")))

    # Trade remedies (anti-dumping / safeguard / countervailing): only registered, effective measures count.
    has_dumping = bool(getattr(tariff, "has_anti_dumping_risk", False))
    dumping_notes = getattr(tariff, "anti_dumping_notes", None)
    dumping_amount, remedy_duties = resolve_trade_remedy_duties(
        db, request.hs_code, request.origin_country, request.exporter_name,
        cif, request.weight_kg, request.qty, on_date,
    )

    # Unified VAT Base equation: CIF Base + Actual Import Duty Amount + Anti-Dumping Duty Amount
    vat_base = cif + import_duty_amount + dumping_amount
    vat_amount = _round(vat_base * (vat_rate / Decimal("100")))

    total_taxes = (
        import_duty_amount
        + dumping_amount
        + vat_amount
        + schedule_tax_amount
        + development_fee_amount
        + import_fee_amount
        + customs_service_fee_amount
    )

    notice_code, notice_params = trade_remedy_notice([request.hs_code] if has_dumping else [], remedy_duties)

    return CustomsDutyBreakdown(
        hs_code=tariff.hs_code,
        hs_description=tariff.hs_description,
        customs_category=tariff.customs_category,
        estimate_date=on_date,
        origin_country=request.origin_country,
        cif_value=cif,
        freight=freight,
        packaging_egp=request.packaging_egp or Decimal("0.00"),
        customs_duty_rate=effective_duty_rate,
        vat_rate=vat_rate,
        schedule_tax_rate=schedule_rate,
        development_fee_rate=dev_rate,
        import_fee_rate=import_fee_rate,
        customs_service_fee_rate=svc_fee_rate,
        import_duty_amount=import_duty_amount,
        vat_base=vat_base,
        vat_amount=vat_amount,
        schedule_tax_amount=schedule_tax_amount,
        development_fee_amount=development_fee_amount,
        import_fee_amount=import_fee_amount,
        customs_service_fee_amount=customs_service_fee_amount,
        total_taxes_and_fees=total_taxes,
        trade_agreement_applied=trade_agreement_name,
        conditions_note=conditions_note,
        preferential_status=effective_pref_status,
        standard_duty_amount=standard_duty_amount,
        with_exemption_duty_amount=import_duty_amount,
        without_exemption_duty_amount=standard_duty_amount,
        requires_coo=tariff.requires_coo,
        requires_inspection=tariff.requires_inspection,
        requires_acid=tariff.requires_acid,
        regulatory_authority=tariff.regulatory_authority,
        has_anti_dumping_risk=has_dumping,
        anti_dumping_notes=dumping_notes,
        trade_remedy_duty_egp=dumping_amount,
        trade_remedy_duties=remedy_duties,
        trade_remedy_notice_code=notice_code,
        trade_remedy_notice_params=notice_params,
    )


# ==================================================
# Multi-Item Egyptian Customs Engine (Nafeza Statement Engine)
# ==================================================

def estimate_multi_item_customs_duty_service(
    db: Session,
    request: MultiItemCustomsEstimateRequest,
    *,
    incoterm: Optional[str] = None,
) -> MultiItemCustomsBreakdown:
    """
    محرك الحساب الجمركي المصري لشحنة متعددة الأصناف (Multi-HS Code Customs Engine)
    يتوافق 100% مع النموذج الرسمي لقوائم التحصيل والشهادات الجمركية بمنصة نافذة.
    """
    on_date = request.estimate_date or date.today()
    if not request.lines:
        raise HTTPException(status_code=400, detail="At least one line item is required")

    invoice_total_value_fc = sum(line.value_fc for line in request.lines)
    if invoice_total_value_fc <= Decimal("0.00"):
        raise HTTPException(status_code=400, detail="Total invoice value must be greater than 0")

    # Resolve Customs Exchange Rate Snapshot (Historical / Effective-Dated Pricing)
    rate_date = on_date
    rate_id = None
    if request.exchange_rate is not None and request.exchange_rate > Decimal("0.00"):
        effective_exchange_rate = request.exchange_rate
    else:
        effective_exchange_rate, rate_date, rate_id = _customs_rate(db, request.currency, on_date)
    # Step 0: Resolve Freight Rate & Source (ACC1-T01)
    freight_curr = (request.freight_currency or "EGP").strip().upper()
    freight_foreign_amt = request.freight_foreign_amount or Decimal("0.00")
    freight_rate_used: Optional[Decimal] = None
    freight_rate_source: Optional[str] = None

    if request.has_freight_document and freight_curr != "EGP" and freight_foreign_amt > Decimal("0.00"):
        if request.freight_exchange_rate is not None and request.freight_exchange_rate > Decimal("0.00"):
            freight_rate_used = request.freight_exchange_rate
            freight_rate_source = "manual"
        elif freight_curr == (request.currency or "").strip().upper():
            freight_rate_used = effective_exchange_rate
            freight_rate_source = "invoice_currency"
        else:
            freight_rate_used, _, _ = _customs_rate(db, freight_curr, on_date)
            freight_rate_source = "table"

    # Step 1: Resolve Insurance & Freight (Actual vs Statutory/Deemed)
    if request.deemed_insurance_rate is not None:
        effective_deemed_insurance_rate = request.deemed_insurance_rate
    else:
        deemed_pct = get_float_parameter(
            db, "settlement.deemed_insurance_pct", 1.0, min_value=0.0, max_value=100.0
        )
        effective_deemed_insurance_rate = Decimal(str(deemed_pct)) / Decimal("100")

    effective_incoterm = normalize_incoterm(
        incoterm
        if incoterm is not None
        else (getattr(request, "incoterm", None) or getattr(request, "incoterm_code", None))
    )

    (
        resolved_insurance_egp,
        resolved_freight_egp,
        insurance_source,
        freight_source,
        fob_value_egp,
    ) = resolve_insurance_freight(
        invoice_total_value_fc=invoice_total_value_fc,
        exchange_rate=effective_exchange_rate,
        actual_insurance_egp=request.insurance_egp,
        actual_freight_egp=request.freight_egp,
        has_insurance_document=request.has_insurance_document,
        has_freight_document=request.has_freight_document,
        deemed_insurance_rate=effective_deemed_insurance_rate,
        deemed_freight_rate=request.deemed_freight_rate,
        freight_currency=freight_curr,
        freight_foreign_amount=freight_foreign_amt,
        freight_exchange_rate=freight_rate_used,
        packaging_egp=request.packaging_egp or Decimal("0.00"),
        incoterm=effective_incoterm,
    )

    if freight_source == "deemed" or freight_curr == "EGP" or freight_foreign_amt <= Decimal("0.00"):
        freight_rate_source = None
        freight_rate_used = None

    unloading_egp = request.unloading_egp or Decimal("0.00")
    # Unloading is added once to pre-CIF allocatable costs only (never to FOB or on top of cif_declared_total_egp).
    total_insurance_freight_packaging_egp = (
        resolved_insurance_egp
        + resolved_freight_egp
        + (request.packaging_egp or Decimal("0.00"))
        + unloading_egp
    )

    line_values = [line.value_fc for line in request.lines]
    alloc = _allocate(total_insurance_freight_packaging_egp, line_values)
    declared_alloc = (
        _allocate(request.cif_declared_total_egp, line_values)
        if request.cif_declared_total_egp and request.cif_declared_total_egp > Decimal("0.00")
        else None
    )

    line_breakdowns: List[MultiItemCustomsLineBreakdown] = []
    total_duty_egp = Decimal("0.00")
    total_standard_duty_egp = Decimal("0.00")
    total_exempted_duty_egp = Decimal("0.00")
    total_schedule_tax_egp = Decimal("0.00")
    total_vat_egp = Decimal("0.00")
    total_customs_service_fee_egp = Decimal("0.00")
    total_development_fee_egp = Decimal("0.00")
    total_import_fee_egp = Decimal("0.00")
    total_inspection_fees_egp = Decimal("0.00")
    total_trade_remedy_duty_egp = Decimal("0.00")
    flagged_hs_codes: List[str] = []
    applied_remedies: List[TradeRemedyLineDuty] = []

    for idx, line in enumerate(request.lines):
        # Strict Tariff Lookup — FAIL LOUDLY if HS Code is not in DB on date (Issue #1)
        tariff = repository.get_active_tariff_on_date(db, line.hs_code, on_date, strict=True)
        if not tariff:
            raise HTTPException(
                status_code=422,
                detail=(
                    f"لا يوجد بند تعريفة فعّال لكود {line.hs_code} بتاريخ {on_date}. "
                    "لا يمكن إكمال الحساب بنسبة افتراضية — أضف البند لجدول customs_tariffs أولاً."
                ),
            )

        standard_duty_rate = _require_tariff_rate(tariff, "customs_duty_rate")
        vat_rate = _require_tariff_rate(tariff, "vat_rate", override=request.vat_rate_override)
        sched_rate = _require_tariff_rate(tariff, "schedule_tax_rate")
        dev_rate = _require_tariff_rate(tariff, "development_fee_rate")
        imp_fee_rate = _require_tariff_rate(tariff, "import_fee_rate")
        svc_fee_rate = _require_tariff_rate(tariff, "customs_service_fee_rate")

        # Step 2: Trade Agreements Preferential Tariff Check (DB ONLY — NEVER inferred from country alone!)
        duty_rate = standard_duty_rate
        trade_agreement_name = None
        conditions_note = None
        is_exemption_applied = False

        if line.preferential_exemption_blocked or line.has_non_preferential_origin:
            # Server-side block: non-preferential origin conflict MUST prevent preferential exemption.
            effective_line_pref_status = "NON_PREFERENTIAL"
            duty_rate = standard_duty_rate
            is_exemption_applied = False
            trade_agreement_name = "محظور الإعفاء التفضيلي — تصريح منشأ غير تفضيلي"
            conditions_note = "NON_PREFERENTIAL_ORIGIN_BLOCKED"
        elif line.preferential_status == "NON_PREFERENTIAL":
            effective_line_pref_status = "NON_PREFERENTIAL"
            duty_rate = standard_duty_rate
            is_exemption_applied = False
        elif line.preferential_status == "UNDETERMINED":
            effective_line_pref_status = "UNDETERMINED"
            duty_rate = standard_duty_rate
            is_exemption_applied = False
        elif line.preferential_status == "PREFERENTIAL":
            effective_line_pref_status = "PREFERENTIAL"
            if line.origin_country:
                origin_clean = line.origin_country.upper()
                db_agreements = repository.get_agreements_by_hs_code(db, line.hs_code, origin_clean, on_date=on_date)
                if db_agreements:
                    ag_db = db_agreements[0]
                    trade_agreement_name = ag_db.agreement_name
                    conditions_note = ag_db.conditions_note
                    duty_rate = _agreement_duty_rate(standard_duty_rate, ag_db)
                    is_exemption_applied = duty_rate < standard_duty_rate
                else:
                    duty_rate = standard_duty_rate
                    is_exemption_applied = False
                    conditions_note = (
                        "PREFERENTIAL_AGREEMENT_MISSING: لا توجد اتفاقية تفضيلية فعّالة "
                        f"للبند {line.hs_code} ومنشأ {origin_clean} بتاريخ {on_date} — تم تطبيق الفئة القياسية."
                    )
            else:
                duty_rate = standard_duty_rate
                is_exemption_applied = False
                conditions_note = (
                    "PREFERENTIAL_AGREEMENT_MISSING: بلد المنشأ غير محدد للتحقق من الاتفاقية التفضيلية — "
                    "تم تطبيق الفئة القياسية."
                )
        elif line.is_exemption_conditions_met is True:
            # Explicit user opt-in: apply DB agreement rate when origin matches;
            # never fabricate 0% when no registered effective agreement matches (FIX-07 / EX-RATE).
            effective_line_pref_status = "PREFERENTIAL"
            if line.origin_country:
                origin_clean = line.origin_country.upper()
                db_agreements = repository.get_agreements_by_hs_code(db, line.hs_code, origin_clean, on_date=on_date)
                if db_agreements:
                    ag_db = db_agreements[0]
                    trade_agreement_name = ag_db.agreement_name
                    conditions_note = ag_db.conditions_note
                    duty_rate = _agreement_duty_rate(standard_duty_rate, ag_db)
                    is_exemption_applied = duty_rate < standard_duty_rate
                else:
                    duty_rate = standard_duty_rate
                    is_exemption_applied = False
                    conditions_note = (
                        "PREFERENTIAL_AGREEMENT_MISSING: لا توجد اتفاقية تفضيلية فعّالة "
                        f"للبند {line.hs_code} ومنشأ {origin_clean} بتاريخ {on_date} — تم تطبيق الفئة القياسية."
                    )
            else:
                duty_rate = standard_duty_rate
                is_exemption_applied = False
                conditions_note = (
                    "PREFERENTIAL_AGREEMENT_MISSING: بلد المنشأ غير محدد للتحقق من الاتفاقية التفضيلية — "
                    "تم تطبيق الفئة القياسية."
                )
        elif line.is_exemption_conditions_met is False:
            # Explicit user deactivation: standard duty rate must be strictly applied
            effective_line_pref_status = "NON_PREFERENTIAL"
            duty_rate = standard_duty_rate
            is_exemption_applied = False
            trade_agreement_name = "خاضع للفئة القياسية (لم يتم استيفاء شروط الإعفاء)"
        else:
            # Missing / NULL preferential_status -> UNDETERMINED (NO exemption from country alone!)
            effective_line_pref_status = "UNDETERMINED"
            duty_rate = standard_duty_rate
            is_exemption_applied = False

        schedule_tax_base = "cif"

        requires_coo = tariff.requires_coo
        requires_inspection = tariff.requires_inspection
        requires_acid = tariff.requires_acid
        regulatory_authority = tariff.regulatory_authority
        hs_description = tariff.hs_description
        customs_category = tariff.customs_category

        value_share = line.value_fc / invoice_total_value_fc
        allocated_ins_freight = alloc[idx]

        if declared_alloc is not None:
            gross_cif_line_egp = declared_alloc[idx]
        else:
            gross_cif_line_egp = _round(line.value_fc * effective_exchange_rate) + allocated_ins_freight

        exempted_val = line.exempted_value_fc or Decimal("0.00")
        unpaid_val = line.value_without_payment_fc or Decimal("0.00")
        taxable_fraction = (line.value_fc - exempted_val - unpaid_val) / line.value_fc
        cif_line_egp = _round(gross_cif_line_egp * taxable_fraction)

        # Step 3: Resolve Exemptions for Line
        exemption_code_to_apply = line.exemption_code or request.exemption_code
        exemption_info = EXEMPTIONS_REGISTRY.get(exemption_code_to_apply) if exemption_code_to_apply else None
        exemption_details = None

        # Apply Duty Exemption on Base ONLY for Import Duty
        duty_taxable_base_egp, ex_det_duty = apply_exemption(cif_line_egp, exemption_info, "duty")
        if ex_det_duty:
            exemption_details = ex_det_duty

        duty_line_egp = _round(duty_taxable_base_egp * (duty_rate / Decimal("100")))
        standard_duty_line_egp = _round(cif_line_egp * (standard_duty_rate / Decimal("100")))
        exempted_duty_line_egp = max(Decimal("0.00"), standard_duty_line_egp - duty_line_egp)

        # Schedule Tax Exemption (does NOT get exempted by trade agreements!)
        schedule_taxable_base_egp, _ = apply_exemption(cif_line_egp, exemption_info, "schedule_tax")
        schedule_tax_line_egp = _round(schedule_taxable_base_egp * (sched_rate / Decimal("100")))

        # Customs Service Fee (أ.ت.ص 1%) — Calculated ALWAYS on full CIF value, NEVER exempted by duty agreements! (Issue #3)
        customs_service_fee_line_egp = _round(cif_line_egp * (svc_fee_rate / Decimal("100")))

        # Development & Import Fees
        development_fee_line_egp = _round(cif_line_egp * (dev_rate / Decimal("100")))
        import_fee_line_egp = _round(cif_line_egp * (imp_fee_rate / Decimal("100")))

        # Trade remedies for the line: registered measures by HS code, origin and exporter only
        line_has_dumping = bool(getattr(tariff, "has_anti_dumping_risk", False))
        line_dumping_notes = getattr(tariff, "anti_dumping_notes", None)
        line_dumping_egp, line_remedies = resolve_trade_remedy_duties(
            db, line.hs_code, line.origin_country, line.exporter_name,
            cif_line_egp, line.weight_kg, line.qty, on_date,
        )
        applied_remedies.extend(line_remedies)
        if line_has_dumping:
            flagged_hs_codes.append(line.hs_code)

        # Unified VAT Base Equation: CIF Line EGP + Actual Import Duty EGP + Anti-Dumping Duty (Issue #4)
        vat_taxable_base_egp, _ = apply_exemption(cif_line_egp, exemption_info, "vat")
        vat_base_egp = vat_taxable_base_egp + duty_line_egp + line_dumping_egp
        vat_line_egp = _round(vat_base_egp * (vat_rate / Decimal("100")))

        inspection_fee_line_egp = _round(line.inspection_fee_egp)

        total_duty_egp += duty_line_egp
        total_standard_duty_egp += standard_duty_line_egp
        total_exempted_duty_egp += exempted_duty_line_egp
        total_trade_remedy_duty_egp += line_dumping_egp
        total_schedule_tax_egp += schedule_tax_line_egp
        total_vat_egp += vat_line_egp
        total_customs_service_fee_egp += customs_service_fee_line_egp
        total_development_fee_egp += development_fee_line_egp
        total_import_fee_egp += import_fee_line_egp
        total_inspection_fees_egp += inspection_fee_line_egp

        line_breakdowns.append(
            MultiItemCustomsLineBreakdown(
                line_no=line.line_no,
                hs_code=line.hs_code,
                hs_description=hs_description,
                customs_category=customs_category,
                origin_country=line.origin_country,
                value_fc=line.value_fc,
                value_share=_round(value_share * Decimal("100")),
                allocated_insurance_freight_egp=allocated_ins_freight,
                gross_cif_value_egp=gross_cif_line_egp,
                cif_value_egp=cif_line_egp,
                duty_taxable_base_egp=duty_taxable_base_egp,
                schedule_taxable_base_egp=schedule_taxable_base_egp,
                vat_taxable_base_egp=vat_taxable_base_egp,
                customs_duty_rate=duty_rate,
                duty_egp=duty_line_egp,
                standard_duty_egp=standard_duty_line_egp,
                exempted_duty_egp=exempted_duty_line_egp,
                preferential_status=effective_line_pref_status,
                with_exemption_duty_egp=duty_line_egp,
                without_exemption_duty_egp=standard_duty_line_egp,
                schedule_tax_rate=sched_rate,
                schedule_tax_base=schedule_tax_base,
                schedule_tax_egp=schedule_tax_line_egp,
                vat_rate=vat_rate,
                vat_base_egp=vat_base_egp,
                vat_egp=vat_line_egp,
                development_fee_rate=dev_rate,
                development_fee_egp=development_fee_line_egp,
                import_fee_rate=imp_fee_rate,
                import_fee_egp=import_fee_line_egp,
                customs_service_fee_rate=svc_fee_rate,
                customs_service_fee_egp=customs_service_fee_line_egp,
                inspection_fee_egp=inspection_fee_line_egp,
                has_anti_dumping_risk=line_has_dumping,
                anti_dumping_notes=line_dumping_notes,
                trade_remedy_duty_egp=line_dumping_egp,
                trade_remedy_duties=line_remedies,
                insurance_source=insurance_source,
                freight_source=freight_source,
                exemption_code_applied=exemption_code_to_apply if exemption_info else None,
                exemption_applied_details=exemption_details,
                is_exemption_applied=is_exemption_applied,
                preferential_agreement_applied=trade_agreement_name,
                conditions_note=conditions_note,
                requires_coo=requires_coo,
                requires_inspection=requires_inspection,
                requires_acid=requires_acid,
                regulatory_authority=regulatory_authority,
            )
        )

    cif_total_egp = sum(l.gross_cif_value_egp for l in line_breakdowns)
    dutiable_cif_total_egp = sum(l.cif_value_egp for l in line_breakdowns)

    # Compute Fee Codes Collection Breakdown (Issue #10)
    active_fee_codes = repository.get_active_fee_codes(db, on_date)
    fee_codes_result = calc_collection_fees(
        fee_codes=active_fee_codes,
        duty_amount=total_duty_egp,
        service_fee_amount=total_customs_service_fee_egp,
        vat_amount=total_vat_egp,
    )

    # Extra Nafeza administrative & non-tax fees (Flat & Derived Fee Codes, non-tax)
    extra_nafeza_fees = _round(Decimal(str(fee_codes_result.get("non_tax_total", 0.0))))

    is_manual_additional_fees = request.additional_fees_egp > Decimal("0.00")
    additional_fees_total_egp = (
        request.additional_fees_egp
        if is_manual_additional_fees
        else extra_nafeza_fees
    )
    additional_fees_nature = "MANUAL" if is_manual_additional_fees else "REFERENCE"

    multi_notice_code, multi_notice_params = trade_remedy_notice(flagged_hs_codes, applied_remedies)

    items_taxes_total_egp = (
        total_duty_egp
        + total_trade_remedy_duty_egp
        + total_schedule_tax_egp
        + total_customs_service_fee_egp
        + total_vat_egp
        + total_development_fee_egp
        + total_import_fee_egp
        + total_inspection_fees_egp
    )
    statutory_taxes_total_egp = _round(
        total_duty_egp
        + total_trade_remedy_duty_egp
        + total_schedule_tax_egp
        + total_customs_service_fee_egp
        + total_vat_egp
        + total_development_fee_egp
        + total_import_fee_egp
    )
    reference_fees_total_egp = _round(additional_fees_total_egp + total_inspection_fees_egp)
    grand_total_payable_egp = items_taxes_total_egp + _round(additional_fees_total_egp)

    return MultiItemCustomsBreakdown(
        currency=request.currency,
        exchange_rate=effective_exchange_rate,
        rate_date=rate_date,
        exchange_rate_id=rate_id,
        invoice_total_value_fc=invoice_total_value_fc,
        fob_value_egp=fob_value_egp,
        insurance_egp=resolved_insurance_egp,
        freight_egp=resolved_freight_egp,
        packaging_egp=request.packaging_egp,
        unloading_egp=unloading_egp,
        cif_total_egp=cif_total_egp,
        dutiable_cif_total_egp=dutiable_cif_total_egp,
        insurance_source=insurance_source,
        freight_source=freight_source,
        freight_exchange_rate_used=freight_rate_used,
        freight_rate_source=freight_rate_source,
        additional_fees_egp=additional_fees_total_egp,
        additional_fees_nature=additional_fees_nature,
        estimate_date=on_date,
        lines=line_breakdowns,
        total_duty_egp=total_duty_egp,
        standard_duty_egp=total_standard_duty_egp,
        exempted_duty_egp=total_exempted_duty_egp,
        with_exemption_total_duty_egp=total_duty_egp,
        without_exemption_total_duty_egp=total_standard_duty_egp,
        total_schedule_tax_egp=total_schedule_tax_egp,
        total_vat_egp=total_vat_egp,
        total_customs_service_fee_egp=total_customs_service_fee_egp,
        total_development_fee_egp=total_development_fee_egp,
        total_import_fee_egp=total_import_fee_egp,
        total_inspection_fees_egp=total_inspection_fees_egp,
        items_taxes_total_egp=items_taxes_total_egp,
        statutory_taxes_total_egp=statutory_taxes_total_egp,
        reference_fees_total_egp=reference_fees_total_egp,
        grand_total_payable_egp=grand_total_payable_egp,
        total_trade_remedy_duty_egp=total_trade_remedy_duty_egp,
        has_anti_dumping_risk=bool(flagged_hs_codes or applied_remedies),
        trade_remedy_notice_code=multi_notice_code,
        trade_remedy_notice_params=multi_notice_params,
        fee_codes_breakdown=fee_codes_result,
    )


def simulate_import_file_customs_duty_service(
    db: Session,
    import_file_id: int,
    request: Optional[ImportFileCustomsSimulationRequest] = None,
) -> ImportFileCustomsSimulationResponse:
    """
    محاكاة واحتساب الرسوم والضرائب التقديرية لملف الشحنة الاستيرادية (PL-07: Customs Duty Simulation).
    1. استخراج بنود أمر الشراء أو الفواتير المرتبطة بالملف دون أي قيم أو بنود مخترعة.
    2. استرجاع سعر الصرف الجمركي الرسمي لكل عملة لأوامر الشراء في تاريخ التقدير.
    3. تحويل البنود إلى الجنيه المصري وتمريرها لمحرك الضرائب الموحد.
    4. استرجاع أو احتساب النولون والتأمين (فعلي أو حكمي).
    5. تحديث جلسة الاستشارة الجمركية القائمة، أو إنشاء واحدة جديدة فقط في حال تعيين مخلص جمركي.
    """
    from modules.import_files.model import ImportFile
    from modules.purchase_orders.model import PurchaseOrder
    from modules.currencies.model import Currency
    from modules.customs_consultation.model import CustomsConsultationSession, CustomsChecklistItem

    req = request or ImportFileCustomsSimulationRequest()
    calc_date = req.estimate_date or date.today()

    import_file = db.query(ImportFile).filter(ImportFile.import_file_id == import_file_id).first()
    if not import_file:
        raise HTTPException(
            status_code=404,
            detail=f"ملف الشحنة رقم {import_file_id} غير موجود.",
        )
    ensure_file_open(import_file)

    # 1. Gather POs and Line Items
    pos = (
        db.query(PurchaseOrder)
        .filter(PurchaseOrder.import_file_id == import_file_id, PurchaseOrder.is_active == True)
        .all()
    )
    po_numbers = [po.po_number for po in pos if po.po_number]

    estimate_lines: List[MultiItemCustomsEstimateLine] = []
    skipped_lines: List[dict] = []
    warnings: List[str] = []
    unique_currencies: Set[str] = set()
    line_idx = 1

    # Pre-scan distinct PO currencies upfront to safely handle manual exchange_rate override
    po_currencies: Dict[int, Optional[str]] = {}
    distinct_non_egp_currencies: Set[str] = set()
    missing_curr_ids = [po.currency_id for po in pos if not (po.currency and po.currency.currency_code) and getattr(po, "currency_id", None)]
    curr_code_map: Dict[int, str] = {}
    if missing_curr_ids:
        for cid, ccode in db.query(Currency.currency_id, Currency.currency_code).filter(Currency.currency_id.in_(missing_curr_ids)).all():
            if ccode:
                curr_code_map[cid] = ccode.upper().strip()

    for po in pos:
        c_code = (po.currency.currency_code if po.currency and po.currency.currency_code else getattr(po, "currency_code", None) or "").upper().strip()
        if not c_code and getattr(po, "currency_id", None):
            c_code = curr_code_map.get(po.currency_id, "")
        po_currencies[po.po_id] = c_code if c_code else None
        if c_code and c_code != "EGP":
            distinct_non_egp_currencies.add(c_code)

    override_applies = (
        req.exchange_rate is not None
        and req.exchange_rate > Decimal("0.00")
        and len(distinct_non_egp_currencies) == 1
    )
    if req.exchange_rate is not None and req.exchange_rate > Decimal("0.00") and len(distinct_non_egp_currencies) > 1:
        warnings.append("EXCHANGE_RATE_OVERRIDE_AMBIGUOUS")

    for po in pos:
        po_curr = po_currencies.get(po.po_id)
        if not po_curr:
            for item in (po.line_items or []):
                item_code_val = (
                    getattr(item, "item_code", "")
                    or getattr(item, "description_ar", "")
                    or getattr(item, "description_en", "")
                    or ""
                )
                skipped_lines.append({
                    "po_number": po.po_number or "",
                    "item_code": item_code_val,
                    "reason": "NO_CURRENCY",
                })
            continue

        unique_currencies.add(po_curr)

        # Resolve exchange rate for this PO currency
        if po_curr == "EGP":
            po_rate = Decimal("1.0000")
        elif override_applies and po_curr in distinct_non_egp_currencies:
            po_rate = req.exchange_rate
        else:
            po_rate, _, _ = _customs_rate(db, po_curr, calc_date)

        for item in (po.line_items or []):
            hs = (item.tariff.hs_code if getattr(item, "tariff", None) else getattr(item, "hs_code", "")) or ""
            hs = hs.strip()
            if not hs and import_file.hs_code:
                hs = import_file.hs_code.strip()

            item_code_val = (
                getattr(item, "item_code", "")
                or getattr(item, "description_ar", "")
                or getattr(item, "description_en", "")
                or ""
            )

            if not hs:
                skipped_lines.append({
                    "po_number": po.po_number or "",
                    "item_code": item_code_val,
                    "reason": "NO_HS",
                })
                continue

            qty = Decimal(str(item.quantity or 0.0))
            u_price = Decimal(str(item.unit_price or 0.0))
            val_fc = Decimal(str(item.total_price or (qty * u_price)))
            if val_fc <= Decimal("0.00"):
                skipped_lines.append({
                    "po_number": po.po_number or "",
                    "item_code": item_code_val,
                    "reason": "NO_VALUE",
                })
                continue

            origin_raw = (getattr(item, "country_of_origin", "") or getattr(po, "country_of_origin", "") or "").strip()
            country_id = getattr(item, "country_id", None) or getattr(po, "country_id", None)
            origin_iso = _resolve_origin_iso2(db, origin_val=origin_raw, country_id=country_id)

            val_egp = _round(val_fc * po_rate)

            estimate_lines.append(
                MultiItemCustomsEstimateLine(
                    line_no=line_idx,
                    hs_code=hs,
                    value_fc=val_egp,
                    weight_kg=Decimal(str(getattr(item, "gross_weight_kg", 0.0) or 0.0)),
                    qty=qty if qty > Decimal("0.00") else Decimal("1.00"),
                    origin_country=origin_iso,
                    preferential_status=getattr(item, "preferential_status", None) or "UNDETERMINED",
                )
            )
            line_idx += 1

    # Fallback to invoices_data if no PO items exist
    if not estimate_lines and not pos and import_file.invoices_data:
        inv_non_egp_currencies: Set[str] = set()
        for inv in import_file.invoices_data:
            c = (inv.get("currency") or "").upper().strip()
            if c and c != "EGP":
                inv_non_egp_currencies.add(c)

        inv_override_applies = (
            req.exchange_rate is not None
            and req.exchange_rate > Decimal("0.00")
            and len(inv_non_egp_currencies) == 1
        )
        if req.exchange_rate is not None and req.exchange_rate > Decimal("0.00") and len(inv_non_egp_currencies) > 1:
            warnings.append("EXCHANGE_RATE_OVERRIDE_AMBIGUOUS")

        for inv in import_file.invoices_data:
            inv_curr = (inv.get("currency") or "").upper().strip()
            inv_num = inv.get("invoice_number", "") or "INVOICE"
            if not inv_curr:
                skipped_lines.append({
                    "po_number": inv_num,
                    "item_code": "INVOICE",
                    "reason": "NO_CURRENCY",
                })
                continue

            unique_currencies.add(inv_curr)
            if inv_curr == "EGP":
                inv_rate = Decimal("1.0000")
            elif inv_override_applies and inv_curr in inv_non_egp_currencies:
                inv_rate = req.exchange_rate
            else:
                inv_rate, _, _ = _customs_rate(db, inv_curr, calc_date)

            hs = (import_file.hs_code or "").strip()
            if not hs:
                skipped_lines.append({
                    "po_number": inv_num,
                    "item_code": "INVOICE",
                    "reason": "NO_HS",
                })
                continue

            inv_amt = Decimal(str(inv.get("amount") or 0.0))
            if inv_amt <= Decimal("0.00"):
                skipped_lines.append({
                    "po_number": inv_num,
                    "item_code": "INVOICE",
                    "reason": "NO_VALUE",
                })
                continue

            val_egp = _round(inv_amt * inv_rate)
            estimate_lines.append(
                MultiItemCustomsEstimateLine(
                    line_no=line_idx,
                    hs_code=hs,
                    value_fc=val_egp,
                    weight_kg=Decimal("0.00"),
                    qty=Decimal("1.00"),
                    origin_country=None,
                )
            )
            line_idx += 1

    # If no lines exist, fail with 422 CT_SIMULATION_NO_LINES
    if not estimate_lines:
        raise CodedHTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "CT_SIMULATION_NO_LINES",
            "لا توجد أصناف بها بند جمركي وقيمة لاحتساب الرسوم التقديرية.",
        )

    # 2. Resolve Freight & Insurance
    incoterm_code = normalize_incoterm(getattr(import_file, "incoterm_code", None), default="FOB")

    has_freight_doc = req.freight_egp is not None and req.freight_egp >= Decimal("0.00")
    freight_val_egp = (
        Decimal("0.00")
        if (req.freight_egp is not None and req.freight_egp == Decimal("0.00"))
        else (req.freight_egp or Decimal("0.00"))
    )
    if not has_freight_doc:
        from modules.freight_quotations.model import FreightRFQRequest, FreightQuotationItem
        awarded_rfq = (
            db.query(FreightRFQRequest)
            .filter(FreightRFQRequest.import_file_id == import_file_id)
            .order_by(FreightRFQRequest.rfq_id.desc())
            .first()
        )
        if awarded_rfq and awarded_rfq.selected_quotation_id:
            winning_q = db.query(FreightQuotationItem).filter(
                FreightQuotationItem.quotation_id == awarded_rfq.selected_quotation_id
            ).first()
            if winning_q and winning_q.total_cost:
                q_curr = (winning_q.currency_code or "").upper().strip()
                if not q_curr:
                    warnings.append("CT_SIMULATION_FREIGHT_NO_CURRENCY")
                else:
                    q_cost = Decimal(str(winning_q.total_cost))
                    if q_curr == "EGP":
                        freight_val_egp = q_cost
                    else:
                        q_rate, _, _ = _customs_rate(db, q_curr, calc_date)
                        freight_val_egp = _round(q_cost * q_rate)
                    has_freight_doc = True

    if not has_freight_doc:
        if incoterm_code not in IMPORTER_PAYS_FREIGHT:
            freight_val_egp = Decimal("0.00")
            has_freight_doc = True

    if is_insurance_included(incoterm_code):
        # D1 + D3: CIF/CIP exclude deemed insurance and issued policies from the customs base
        has_ins_doc = False
        ins_val_egp = Decimal("0.00")
    else:
        has_ins_doc = req.insurance_egp is not None and req.insurance_egp > Decimal("0.00")
        ins_val_egp = req.insurance_egp or Decimal("0.00")
        if not has_ins_doc:
            from modules.cargo_insurance.model import CargoInsuranceCertificate
            issued_cert = (
                db.query(CargoInsuranceCertificate)
                .filter(
                    CargoInsuranceCertificate.import_file_id == import_file_id,
                    CargoInsuranceCertificate.status == "ISSUED",
                    CargoInsuranceCertificate.is_active == True,
                    CargoInsuranceCertificate.is_uninsured == False,
                )
                .order_by(CargoInsuranceCertificate.certificate_id.desc())
                .first()
            )
            if issued_cert and (issued_cert.total_premium_egp or 0.0) > 0:
                ins_val_egp = _round(Decimal(str(issued_cert.total_premium_egp)))
                has_ins_doc = True

    deemed_pct = get_float_parameter(
        db, "settlement.deemed_insurance_pct", 1.0, min_value=0.0, max_value=100.0
    )
    deemed_ins_rate = Decimal(str(deemed_pct)) / Decimal("100")

    # 3. Build Multi-Item Calculation Request and execute
    # Lines have already been converted to EGP per their PO customs exchange rates
    calc_request = MultiItemCustomsEstimateRequest(
        currency="EGP",
        exchange_rate=Decimal("1.0000"),
        insurance_egp=ins_val_egp,
        freight_egp=freight_val_egp,
        packaging_egp=req.packaging_egp or Decimal("0.00"),
        unloading_egp=req.unloading_egp or Decimal("0.00"),
        has_insurance_document=has_ins_doc,
        has_freight_document=has_freight_doc,
        deemed_insurance_rate=deemed_ins_rate,
        estimate_date=calc_date,
        lines=estimate_lines,
    )

    breakdown = estimate_multi_item_customs_duty_service(db, calc_request, incoterm=incoterm_code)

    # 4. Persist to Consultation Session if requested
    consultation_id = None
    if req.save_to_consultation:
        consultation = (
            db.query(CustomsConsultationSession)
            .filter(
                CustomsConsultationSession.import_file_id == import_file_id,
                CustomsConsultationSession.is_active == True,
            )
            .first()
        )

        grand_duties_egp = float(breakdown.grand_total_payable_egp)
        breakdown_payload = breakdown.model_dump(mode="json")

        if consultation:
            consultation.estimated_duties_egp = grand_duties_egp
            consultation.duty_breakdown_json = breakdown_payload
            db.commit()
            db.refresh(consultation)
            consultation_id = consultation.consultation_id
        elif import_file.broker_id:
            from modules.external_service_providers.model import ExternalServiceProvider
            broker = (
                db.query(ExternalServiceProvider)
                .filter(ExternalServiceProvider.provider_id == import_file.broker_id, ExternalServiceProvider.is_active == True)
                .first()
            )
            if broker:
                broker_name = broker.partner_name
                consultation = CustomsConsultationSession(
                    consultation_code=f"CONS-{import_file.import_file_code}",
                    title=f"Customs consultation study - {import_file.import_file_code}",
                    broker_id=import_file.broker_id,
                    broker_name=broker_name,
                    import_file_id=import_file_id,
                    overall_status="Pending Review",
                    estimated_duties_egp=grand_duties_egp,
                    duty_breakdown_json=breakdown_payload,
                    is_active=True,
                )
                db.add(consultation)
                db.flush()

                checklist_items = []
                acid_needed = any(l.requires_acid for l in breakdown.lines)
                if acid_needed:
                    checklist_items.append(
                        CustomsChecklistItem(
                            consultation_id=consultation.consultation_id,
                            document_type="Advance ACID Filing (Nafeza / CargoX)",
                            is_required=True,
                            is_blocking_shipment=True,
                            responsible_party="Importer Team",
                            regulatory_agency="Nafeza / CargoX",
                            status="Pending",
                            remarks="The advance ACID number is mandatory before the B/L is issued.",
                        )
                    )

                coo_needed = any(l.requires_coo for l in breakdown.lines)
                if coo_needed:
                    checklist_items.append(
                        CustomsChecklistItem(
                            consultation_id=consultation.consultation_id,
                            document_type="Certificate of Origin (COO / EUR.1)",
                            is_required=True,
                            is_blocking_shipment=True,
                            responsible_party="Supplier / Exporter",
                            regulatory_agency="Chamber of Commerce / Customs",
                            status="Pending",
                            remarks="Official certificate of origin required to apply customs exemptions.",
                        )
                    )

                insp_needed = any(l.requires_inspection for l in breakdown.lines)
                if insp_needed:
                    checklist_items.append(
                        CustomsChecklistItem(
                            consultation_id=consultation.consultation_id,
                            document_type="GOEIC Inspection",
                            is_required=True,
                            is_blocking_shipment=True,
                            responsible_party="Customs Broker",
                            regulatory_agency="GOEIC",
                            status="Pending",
                            remarks="Physical inspection and lab sampling by GOEIC.",
                        )
                    )

                if checklist_items:
                    db.add_all(checklist_items)

                db.commit()
                db.refresh(consultation)
                consultation_id = consultation.consultation_id
            else:
                warnings.append("CT_SIMULATION_NO_BROKER")
        else:
            warnings.append("CT_SIMULATION_NO_BROKER")

    resp_currency = list(unique_currencies)[0] if len(unique_currencies) == 1 else "EGP"

    summary = (
        f"تمت المحاكاة الجمركية لملف {import_file.import_file_code}: "
        f"إجمالي سيف {breakdown.grand_total_payable_egp:.2f} ج.م، "
        f"ضريبة الوارد {breakdown.total_duty_egp:.2f} ج.م، "
        f"ضريبة القيمة المضافة {breakdown.total_vat_egp:.2f} ج.م، "
        f"إجمالي الضرائب والرسوم المقدرة {breakdown.grand_total_payable_egp:.2f} ج.م."
    )

    return ImportFileCustomsSimulationResponse(
        import_file_id=import_file_id,
        import_file_code=import_file.import_file_code,
        po_numbers=po_numbers,
        currency=resp_currency,
        breakdown=breakdown,
        consultation_id=consultation_id,
        summary_ar=summary,
        warnings=warnings,
        skipped_lines=skipped_lines,
    )
