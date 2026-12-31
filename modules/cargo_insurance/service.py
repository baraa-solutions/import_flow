from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Callable, Dict, List, Optional, Tuple
from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from modules.cargo_insurance.model import CargoInsuranceCertificate
from modules.cargo_insurance.repository import CargoInsuranceRepository
from modules.cargo_insurance.schemas import (
    CargoInsuranceActivateRequest,
    CargoInsuranceDeferRequest,
    DamageClaimEligibilityResponse,
    InsuranceCalculationInput,
    InsuranceCalculationResult,
    CargoInsuranceCertificateCreate,
    CargoInsuranceCertificateUpdate,
    ShipmentCifSummary,
)
from modules.cargo_insurance.validators import (
    CERTIFICATE_LABEL_AR,
    RESETTABLE_RATE_FIELDS,
    validate_certificate_deletable,
    validate_certificate_transition,
    validate_cargo_insurance_create,
    validate_cargo_insurance_update,
    validate_certificate_editable,
    validate_coverage_clause,
    validate_deferred_insurer_present,
    validate_deferred_premium_present,
    validate_no_active_certificate_for_file,
    validate_transport_mode,
)
from modules.common.decimal_money import q_money, to_decimal
from modules.common.system_parameters import get_float_parameter, get_parameter
from modules.common.validators import not_found, not_null_columns

# System parameter keys (seeded by the lead) and today's values, used when a key is missing or invalid.
INSURANCE_RATE_KEYS: Dict[str, str] = {
    "ICC_A": "INSURANCE_RATE_ICC_A",                  # 0.25% All Risks (Institute Cargo Clauses A)
    "AIR_ALL_RISKS": "INSURANCE_RATE_AIR_ALL_RISKS",  # 0.20% Air Cargo All Risks
    "ICC_B": "INSURANCE_RATE_ICC_B",                  # 0.15% Intermediate (Institute Cargo Clauses B)
    "ICC_C": "INSURANCE_RATE_ICC_C",                  # 0.10% Minimum (Institute Cargo Clauses C)
}
DEFAULT_RATE_TABLE: Dict[str, float] = {"ICC_A": 0.0025, "AIR_ALL_RISKS": 0.0020, "ICC_B": 0.0015, "ICC_C": 0.0010}
INSURANCE_WAR_STRIKES_RATE = "INSURANCE_WAR_STRIKES_RATE"
DEFAULT_WAR_STRIKES_RATE = 0.0005  # 0.05% Institute War & Strikes Clauses
INSURANCE_TAX_RATE = "INSURANCE_TAX_RATE"
DEFAULT_TAX_RATE = 0.05
INSURANCE_ISSUANCE_FEE = "INSURANCE_ISSUANCE_FEE"
DEFAULT_ISSUANCE_FEE = 15.0
INSURANCE_MIN_PREMIUM = "INSURANCE_MIN_PREMIUM"
DEFAULT_MIN_PREMIUM = 30.0
INSURANCE_MARKUP = "INSURANCE_MARKUP"
DEFAULT_MARKUP = 0.10


def resolve_insurance_fx_rate(
    db: Session,
    from_currency: str,
    to_currency: str,
    on_date: Optional[date] = None,
) -> float:
    """Resolve commercial FX rate between two currencies on ``on_date`` via EGP."""
    from_code = (from_currency or "").upper().strip()
    to_code = (to_currency or "").upper().strip()
    if from_code == to_code:
        return 1.0

    target_date = on_date or date.today()
    from modules.currencies.repository import CurrencyRepository
    repo = CurrencyRepository(db)

    def rate_to_egp(code: str) -> float:
        if code == "EGP":
            return 1.0
        c_row = repo.get_currency_by_code(code)
        rate_row = repo.get_latest_rate(c_row.currency_id, target_date=target_date) if c_row else None
        if not rate_row or not rate_row.commercial_rate or rate_row.commercial_rate <= 0:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"لا يوجد سعر صرف مسجل للعملة {code} بتاريخ {target_date}. سجّل سعر الصرف في شاشة العملات.",
            )
        return float(rate_row.commercial_rate)

    return rate_to_egp(from_code) / rate_to_egp(to_code)


@dataclass(frozen=True)
class InsuranceRates:
    """Configured premium rates; a request value (markup, minimum, fee, tax) overrides the configured default."""
    clause_rates: Dict[str, float]
    war_strikes_rate: float
    tax_rate: float
    issuance_fee: float
    minimum_premium: float
    markup: float
    fixed_amounts_currency: str = "USD"
    deemed_insurance_rate: float = 0.01


DEFAULT_INSURANCE_RATES = InsuranceRates(
    clause_rates=dict(DEFAULT_RATE_TABLE),
    war_strikes_rate=DEFAULT_WAR_STRIKES_RATE,
    tax_rate=DEFAULT_TAX_RATE,
    issuance_fee=DEFAULT_ISSUANCE_FEE,
    minimum_premium=DEFAULT_MIN_PREMIUM,
    markup=DEFAULT_MARKUP,
    fixed_amounts_currency="USD",
    deemed_insurance_rate=0.01,
)


def load_insurance_rates(db: Session) -> InsuranceRates:
    """The premium rates from ``system_parameters`` (defaults = today's values, so results stay identical)."""
    fixed_currency = get_parameter(db, "INSURANCE_FIXED_AMOUNTS_CURRENCY") or "USD"
    deemed_pct = get_float_parameter(db, "settlement.deemed_insurance_pct", 1.0, min_value=0.0, max_value=100.0)
    return InsuranceRates(
        clause_rates={
            clause: get_float_parameter(db, key, DEFAULT_RATE_TABLE[clause], min_value=0.0, max_value=1.0)
            for clause, key in INSURANCE_RATE_KEYS.items()
        },
        war_strikes_rate=get_float_parameter(db, INSURANCE_WAR_STRIKES_RATE, DEFAULT_WAR_STRIKES_RATE, min_value=0.0, max_value=1.0),
        tax_rate=get_float_parameter(db, INSURANCE_TAX_RATE, DEFAULT_TAX_RATE, min_value=0.0, max_value=1.0),
        issuance_fee=get_float_parameter(db, INSURANCE_ISSUANCE_FEE, DEFAULT_ISSUANCE_FEE, min_value=0.0),
        minimum_premium=get_float_parameter(db, INSURANCE_MIN_PREMIUM, DEFAULT_MIN_PREMIUM, min_value=0.0),
        markup=get_float_parameter(db, INSURANCE_MARKUP, DEFAULT_MARKUP, min_value=0.0, max_value=1.0),
        fixed_amounts_currency=fixed_currency,
        deemed_insurance_rate=deemed_pct / 100.0,
    )


def calculate_cargo_insurance_engine(
    input_data: InsuranceCalculationInput,
    rates: Optional[InsuranceRates] = None,
    fx: Optional[Callable[[str, str, Optional[date]], float]] = None,
    rate_date: Optional[date] = None,
    base_rate_override: Optional[float] = None,
    war_rate_override: Optional[float] = None,
) -> InsuranceCalculationResult:
    """Premium engine. ``rates`` = ``load_insurance_rates(db)``; ``None`` uses today's default values."""
    rates = rates or DEFAULT_INSURANCE_RATES
    validate_coverage_clause(input_data.coverage_clause)
    validate_transport_mode(input_data.transport_mode)

    markup = float(to_decimal(input_data.markup_percentage)) if input_data.markup_percentage is not None else float(rates.markup)
    tax_rate = float(to_decimal(input_data.tax_rate)) if input_data.tax_rate is not None else float(rates.tax_rate)

    # Convert fixed amounts from fixed_amounts_currency to certificate currency when not overridden
    fixed_ccy = rates.fixed_amounts_currency.upper().strip()
    target_ccy = (input_data.currency or "USD").upper().strip()
    if fixed_ccy == target_ccy:
        fixed_fx = 1.0
    elif fx is not None:
        fixed_fx = fx(fixed_ccy, target_ccy, rate_date)
    else:
        fixed_fx = 1.0

    if input_data.issuance_fee is not None:
        issuance_fee = input_data.issuance_fee
    else:
        issuance_fee = round(rates.issuance_fee * fixed_fx, 2)

    if input_data.minimum_premium is not None:
        min_premium = input_data.minimum_premium
    else:
        min_premium = round(rates.minimum_premium * fixed_fx, 2)

    # 1. Calculate CIF / CIP Base and Insured Value (110% CIF standard)
    # CIF = Invoice + Freight. other_logistics_costs reference only. Temporary pending broker/insurer reply (CONF-04)
    cif_value = round(input_data.invoice_value + input_data.freight_cost, 2)
    insured_value = round(cif_value * (1.0 + markup), 2)

    # 2. Base rate of the coverage clause
    base_rate = float(to_decimal(base_rate_override)) if base_rate_override is not None else float(rates.clause_rates[input_data.coverage_clause])
    base_premium = round(insured_value * base_rate, 2)

    # 3. War & Strikes Add-on
    if war_rate_override is not None:
        war_rate = float(to_decimal(war_rate_override)) if input_data.include_war_and_strikes else 0.0
    else:
        war_rate = float(rates.war_strikes_rate) if input_data.include_war_and_strikes else 0.0
    war_strikes_premium = round(insured_value * war_rate, 2)

    # 4. Apply Policy Minimum Premium Threshold
    calculated_net = round(base_premium + war_strikes_premium, 2)
    net_premium = round(max(calculated_net, min_premium), 2)

    # 5. Administrative Issuance Fee, Stamp Duty & Taxes
    taxable_base = round(net_premium + issuance_fee, 2)
    tax_amount = round(taxable_base * tax_rate, 2)
    total_payable = round(net_premium + issuance_fee + tax_amount, 2)

    # 6. Egyptian Statutory Settlement Model (Delta Insurance Blueprint)
    if input_data.exchange_rate is not None and input_data.exchange_rate > 0:
        inv_rate = float(input_data.exchange_rate)
    elif target_ccy == "EGP":
        inv_rate = 1.0
    elif fx is not None:
        inv_rate = float(fx(target_ccy, "EGP", rate_date))
    else:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"لا يوجد سعر صرف مسجل للعملة {target_ccy}. سجّل سعر الصرف في شاشة العملات.",
        )
    frt_ccy = (input_data.freight_currency or target_ccy).upper().strip()
    if input_data.freight_exchange_rate is not None and input_data.freight_exchange_rate > 0:
        frt_rate = float(input_data.freight_exchange_rate)
    elif frt_ccy == "EGP":
        frt_rate = 1.0
    elif frt_ccy == target_ccy:
        frt_rate = inv_rate
    elif input_data.freight_cost and input_data.freight_cost > 0:
        if fx is not None:
            frt_rate = float(fx(frt_ccy, "EGP", rate_date))
        else:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"لا يوجد سعر صرف مسجل لعملة النولون {frt_ccy}. سجّل سعر الصرف في شاشة العملات.",
            )
    else:
        frt_rate = inv_rate
    invoice_egp = round(input_data.invoice_value * inv_rate, 2)
    freight_egp = round(input_data.freight_cost * frt_rate, 2)
    cif_value_egp = round(invoice_egp + freight_egp, 2)
    insured_value_egp = round(cif_value_egp * (1.0 + markup), 2)

    is_uninsured = bool(input_data.is_uninsured)
    deemed_rate = rates.deemed_insurance_rate
    deemed_insurance_amount_egp = round(cif_value_egp * deemed_rate, 2) if is_uninsured else 0.0

    if is_uninsured:
        net_prem_egp = 0.0
        stamp_duty_egp = 0.0
        specific_tax_egp = 0.0
        sup_fees_egp = 0.0
        issuance_fee_egp = 0.0
        total_prem_egp = 0.0
    else:
        if input_data.net_premium_egp is not None and input_data.net_premium_egp > 0:
            net_prem_egp = round(input_data.net_premium_egp, 2)
        elif input_data.custom_premium_rate is not None and input_data.custom_premium_rate > 0:
            net_prem_egp = round(insured_value_egp * input_data.custom_premium_rate, 2)
        else:
            net_prem_egp = round(net_premium * inv_rate, 2)

        stamp_rate = input_data.stamp_duty_rate if input_data.stamp_duty_rate is not None else 0.055
        stamp_duty_egp = round(net_prem_egp * stamp_rate, 2)
        specific_tax_egp = input_data.specific_tax_egp if input_data.specific_tax_egp is not None else 3.0
        sup_rate = input_data.supervisory_fee_rate if input_data.supervisory_fee_rate is not None else 0.009
        sup_fees_egp = round(net_prem_egp * sup_rate, 2)
        issuance_fee_egp = input_data.issuance_fee_egp if input_data.issuance_fee_egp is not None else 50.0
        total_prem_egp = round(net_prem_egp + stamp_duty_egp + specific_tax_egp + sup_fees_egp + issuance_fee_egp, 2)

    return InsuranceCalculationResult(
        cif_value=cif_value,
        markup_percentage=markup,
        insured_value=insured_value,
        coverage_clause=input_data.coverage_clause,
        base_rate=base_rate,
        base_premium=base_premium,
        war_rate=war_rate,
        war_strikes_premium=war_strikes_premium,
        net_premium=net_premium,
        minimum_premium=min_premium,
        issuance_fee=issuance_fee,
        tax_rate=tax_rate,
        tax_amount=tax_amount,
        total_payable_premium=total_payable,
        currency=input_data.currency,
        exchange_rate=inv_rate,
        fixed_amounts_fx_rate=fixed_fx if fixed_fx != 1.0 else None,
        invoice_egp=invoice_egp,
        freight_egp=freight_egp,
        cif_value_egp=cif_value_egp,
        insured_value_egp=insured_value_egp,
        net_premium_egp=net_prem_egp,
        stamp_duty_egp=stamp_duty_egp,
        specific_tax_egp=specific_tax_egp,
        supervisory_fees_egp=sup_fees_egp,
        issuance_fee_egp=issuance_fee_egp,
        total_premium_egp=total_prem_egp,
        is_uninsured=is_uninsured,
        deemed_insurance_rate=deemed_rate,
        deemed_insurance_amount_egp=deemed_insurance_amount_egp,
        freight_currency=input_data.freight_currency,
        freight_exchange_rate=input_data.freight_exchange_rate,
    )


def _blank_to_none(value: Optional[str]) -> Optional[str]:
    return value.strip() if value and value.strip() else None


def _validate_open_policy_dates(valid_from: Optional[date], valid_to: Optional[date]) -> None:
    if valid_from is not None and valid_to is not None and valid_to < valid_from:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "code": "INVALID_OPEN_POLICY_DATE_RANGE",
                "message": "تاريخ انتهاء البوليصة المفتوحة يجب أن يكون مساويًا أو لاحقًا لتاريخ بدايتها.",
            },
        )


class CargoInsuranceService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = CargoInsuranceRepository(db)

    def calculate_insurance(self, input_data: InsuranceCalculationInput) -> InsuranceCalculationResult:
        fx_fn = lambda f, t, d: resolve_insurance_fx_rate(self.db, f, t, d or date.today())
        return calculate_cargo_insurance_engine(
            input_data,
            load_insurance_rates(self.db),
            fx=fx_fn,
            rate_date=date.today(),
        )

    def create_certificate(
        self,
        data: CargoInsuranceCertificateCreate,
        current_user: str = "system",
    ) -> CargoInsuranceCertificate:
        validate_cargo_insurance_create(data)
        _validate_open_policy_dates(data.open_policy_valid_from, data.open_policy_valid_to)
        if data.import_file_id:
            existing = self.repo.get_active_for_file(data.import_file_id)
            validate_no_active_certificate_for_file(existing)

        # 1. Run Financial Engine Calculation
        fx_fn = lambda f, t, d: resolve_insurance_fx_rate(self.db, f, t, d or date.today())
        calc_result = calculate_cargo_insurance_engine(
            InsuranceCalculationInput(
                invoice_value=data.invoice_value,
                freight_cost=data.freight_cost,
                other_costs=data.other_logistics_costs,
                markup_percentage=data.markup_percentage,
                coverage_clause=data.coverage_clause,
                transport_mode=data.transport_mode,
                include_war_and_strikes=data.include_war_and_strikes,
                currency=data.currency,
                exchange_rate=data.exchange_rate,
                freight_currency=data.freight_currency,
                freight_exchange_rate=data.freight_exchange_rate,
                custom_premium_rate=data.custom_premium_rate,
                net_premium_egp=data.net_premium_egp,
                specific_tax_egp=data.specific_tax_egp,
                issuance_fee_egp=data.issuance_fee_egp,
                is_uninsured=data.is_uninsured,
                minimum_premium=data.minimum_premium,
                issuance_fee=data.issuance_fee,
                tax_rate=data.tax_rate,
            ),
            load_insurance_rates(self.db),
            fx=fx_fn,
            rate_date=date.today(),
        )

        def build() -> CargoInsuranceCertificate:
            cert_code = self.repo.generate_next_certificate_code()
            certificate = CargoInsuranceCertificate(
                certificate_code=cert_code,
                policy_number=data.policy_number or f"POL-{datetime.now().strftime('%Y%m')}-{cert_code.split('-')[-1]}",
                policy_type=data.policy_type,
                import_file_id=data.import_file_id,
                insurance_company_id=data.insurance_company_id,
                insurance_company_name=_blank_to_none(data.insurance_company_name),
                insured_entity_name=data.insured_entity_name,
                transport_mode=data.transport_mode,
                carrier_name=data.carrier_name,
                vessel_or_flight_no=data.vessel_or_flight_no,
                voyage_number=data.voyage_number,
                tracking_reference=data.tracking_reference,
                port_of_loading=data.port_of_loading,
                port_of_discharge=data.port_of_discharge,
                final_destination=_blank_to_none(data.final_destination),
                currency=data.currency,
                invoice_currency=(data.currency or "USD").strip().upper(),
                exchange_rate=calc_result.exchange_rate if calc_result.exchange_rate is not None else (data.exchange_rate if data.exchange_rate is not None else 1.0),
                invoice_value=data.invoice_value,
                freight_cost=data.freight_cost,
                other_logistics_costs=data.other_logistics_costs,
                cif_value=calc_result.cif_value,
                markup_percentage=calc_result.markup_percentage,
                insured_value=calc_result.insured_value,
                coverage_clause=calc_result.coverage_clause,
                include_war_and_strikes=data.include_war_and_strikes,
                base_rate=calc_result.base_rate,
                war_rate=calc_result.war_rate,
                base_premium=calc_result.base_premium,
                war_strikes_premium=calc_result.war_strikes_premium,
                minimum_premium=calc_result.minimum_premium,
                net_premium=calc_result.net_premium,
                issuance_fee=calc_result.issuance_fee,
                tax_rate=calc_result.tax_rate,
                tax_amount=calc_result.tax_amount,
                total_payable_premium=calc_result.total_payable_premium,
                freight_currency=data.freight_currency,
                freight_exchange_rate=data.freight_exchange_rate,
                cif_value_egp=calc_result.cif_value_egp,
                insured_value_egp=calc_result.insured_value_egp,
                net_premium_egp=calc_result.net_premium_egp,
                stamp_duty_egp=calc_result.stamp_duty_egp,
                specific_tax_egp=calc_result.specific_tax_egp,
                supervisory_fees_egp=calc_result.supervisory_fees_egp,
                issuance_fee_egp=calc_result.issuance_fee_egp,
                total_premium_egp=calc_result.total_premium_egp,
                is_uninsured=calc_result.is_uninsured,
                deemed_insurance_rate=calc_result.deemed_insurance_rate,
                deemed_insurance_amount_egp=calc_result.deemed_insurance_amount_egp,
                goods_description=data.goods_description,
                package_count=data.package_count,
                package_type=data.package_type,
                gross_weight_kg=data.gross_weight_kg,
                survey_agent_in_destination=_blank_to_none(data.survey_agent_in_destination),
                claims_payable_at=_blank_to_none(data.claims_payable_at),
                open_policy_valid_from=data.open_policy_valid_from,
                open_policy_valid_to=data.open_policy_valid_to,
                policy_issue_date=data.policy_issue_date,
                status="DRAFT",
                remarks=data.remarks,
                created_by=current_user,
                updated_by=current_user,
            )
            self.repo.add(certificate)
            return certificate

        def sync_import_file() -> None:
            if data.import_file_id:
                from modules.import_files.model import ImportFile
                imp_file = self.db.query(ImportFile).filter(ImportFile.import_file_id == data.import_file_id).first()
                if imp_file:
                    imp_file.is_uninsured = calc_result.is_uninsured
                    imp_file.deemed_insurance_rate = calc_result.deemed_insurance_rate
                    imp_file.deemed_insurance_amount_egp = calc_result.deemed_insurance_amount_egp

        try:
            certificate = build()
            sync_import_file()
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            certificate = build()
            sync_import_file()
            self.db.commit()
        self.db.refresh(certificate)
        return certificate

    def get_certificate(self, certificate_id: int) -> CargoInsuranceCertificate:
        cert = self.repo.get_by_id(certificate_id)
        if not cert:
            raise not_found(CERTIFICATE_LABEL_AR, certificate_id)
        return cert

    def list_certificates(
        self,
        skip: int = 0,
        limit: int = 50,
        import_file_id: Optional[int] = None,
        status: Optional[str] = None,
        search: Optional[str] = None,
    ) -> Tuple[List[CargoInsuranceCertificate], int]:
        return self.repo.list_certificates(
            skip=skip,
            limit=limit,
            import_file_id=import_file_id,
            status=status,
            search=search,
        )

    def update_certificate(
        self,
        certificate_id: int,
        data: CargoInsuranceCertificateUpdate,
        current_user: str = "system",
    ) -> CargoInsuranceCertificate:
        cert = self.get_certificate(certificate_id)
        validate_certificate_editable(cert.status, cert.certificate_code)
        update_dict = validate_cargo_insurance_update(data, not_null_columns(CargoInsuranceCertificate))
        eff_valid_from = update_dict["open_policy_valid_from"] if "open_policy_valid_from" in update_dict else cert.open_policy_valid_from
        eff_valid_to = update_dict["open_policy_valid_to"] if "open_policy_valid_to" in update_dict else cert.open_policy_valid_to
        _validate_open_policy_dates(eff_valid_from, eff_valid_to)
        rates = load_insurance_rates(self.db)
        configured = {
            "markup_percentage": rates.markup,
            "minimum_premium": rates.minimum_premium,
            "issuance_fee": rates.issuance_fee,
            "tax_rate": rates.tax_rate,
        }
        for field in RESETTABLE_RATE_FIELDS:
            if field in update_dict and update_dict[field] is None:
                update_dict[field] = configured[field]

        old_clause = cert.coverage_clause
        old_war = cert.include_war_and_strikes
        old_currency = (cert.currency or "USD").upper().strip()

        for key, value in update_dict.items():
            if hasattr(cert, key):
                setattr(cert, key, value)

        new_currency = (cert.currency or "USD").upper().strip()
        currency_changed = new_currency != old_currency
        effective_exchange_rate = (
            None
            if (currency_changed and "exchange_rate" not in update_dict)
            else cert.exchange_rate
        )

        clause_changed = "coverage_clause" in update_dict and update_dict["coverage_clause"] is not None and update_dict["coverage_clause"] != old_clause
        war_changed = "include_war_and_strikes" in update_dict and update_dict["include_war_and_strikes"] is not None and update_dict["include_war_and_strikes"] != old_war
        base_override = None if clause_changed else cert.base_rate
        war_override = None if war_changed else cert.war_rate

        cert_date = cert.created_at.date() if cert.created_at else date.today()
        fx_fn = lambda f, t, d: resolve_insurance_fx_rate(self.db, f, t, d or cert_date)

        calc_invoice_value = cert.invoice_value
        stored_inv_ccy = (getattr(cert, "invoice_currency", None) or "").strip().upper()
        if stored_inv_ccy and stored_inv_ccy != new_currency and "invoice_value" not in update_dict:
            inv_to_cert_fx = fx_fn(stored_inv_ccy, new_currency, cert_date)
            calc_invoice_value = float(
                q_money(
                    to_decimal(cert.invoice_value) * to_decimal(inv_to_cert_fx),
                    rounding=ROUND_HALF_UP,
                )
            )
        elif "invoice_value" in update_dict:
            cert.invoice_currency = new_currency

        calc_result = calculate_cargo_insurance_engine(
            InsuranceCalculationInput(
                invoice_value=calc_invoice_value,
                freight_cost=cert.freight_cost,
                other_costs=cert.other_logistics_costs,
                markup_percentage=cert.markup_percentage,
                coverage_clause=cert.coverage_clause,
                transport_mode=cert.transport_mode,
                include_war_and_strikes=cert.include_war_and_strikes,
                currency=cert.currency,
                exchange_rate=effective_exchange_rate,
                freight_currency=cert.freight_currency,
                freight_exchange_rate=cert.freight_exchange_rate,
                custom_premium_rate=data.custom_premium_rate,
                net_premium_egp=data.net_premium_egp or cert.net_premium_egp,
                specific_tax_egp=data.specific_tax_egp or cert.specific_tax_egp,
                issuance_fee_egp=data.issuance_fee_egp or cert.issuance_fee_egp,
                is_uninsured=cert.is_uninsured,
                minimum_premium=cert.minimum_premium,
                issuance_fee=cert.issuance_fee,
                tax_rate=cert.tax_rate,
            ),
            rates,
            fx=fx_fn,
            rate_date=cert_date,
            base_rate_override=base_override,
            war_rate_override=war_override,
        )
        if calc_result.exchange_rate is not None:
            cert.exchange_rate = calc_result.exchange_rate
        cert.cif_value = calc_result.cif_value
        cert.insured_value = calc_result.insured_value
        cert.base_rate = calc_result.base_rate
        cert.base_premium = calc_result.base_premium
        cert.war_rate = calc_result.war_rate
        cert.war_strikes_premium = calc_result.war_strikes_premium
        cert.net_premium = calc_result.net_premium
        cert.tax_amount = calc_result.tax_amount
        cert.total_payable_premium = calc_result.total_payable_premium
        cert.cif_value_egp = calc_result.cif_value_egp
        cert.insured_value_egp = calc_result.insured_value_egp
        cert.net_premium_egp = calc_result.net_premium_egp
        cert.stamp_duty_egp = calc_result.stamp_duty_egp
        cert.specific_tax_egp = calc_result.specific_tax_egp
        cert.supervisory_fees_egp = calc_result.supervisory_fees_egp
        cert.issuance_fee_egp = calc_result.issuance_fee_egp
        cert.total_premium_egp = calc_result.total_premium_egp
        cert.is_uninsured = calc_result.is_uninsured
        cert.deemed_insurance_rate = calc_result.deemed_insurance_rate
        cert.deemed_insurance_amount_egp = calc_result.deemed_insurance_amount_egp

        cert.updated_at = datetime.now(timezone.utc)
        cert.updated_by = current_user
        self.db.commit()
        self.db.refresh(cert)
        return cert

    def issue_certificate(
        self,
        certificate_id: int,
        current_user: str = "system",
    ) -> CargoInsuranceCertificate:
        cert = self.get_certificate(certificate_id)
        if cert.status == "DEFERRED":
            return self.activate_deferred_certificate(certificate_id, None, current_user=current_user)
        if cert.status == "ISSUED":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"وثيقة التأمين {cert.certificate_code} صادرة بالفعل.",
            )
        if cert.status == "CANCELLED":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"لا يمكن إصدار وثيقة التأمين {cert.certificate_code} لأنها ملغاة.",
            )
        validate_certificate_transition(cert.status, "ISSUED", cert.certificate_code)
        if not cert.insurance_company_id and not (cert.insurance_company_name and cert.insurance_company_name.strip()):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="لا يمكن إصدار الوثيقة بدون شركة التأمين.",
            )
        if not cert.insured_value or cert.insured_value <= 0:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="لا يمكن إصدار الوثيقة بقيمة تأمينية غير صالحة.",
            )

        cert.status = "ISSUED"
        cert.issued_at = datetime.now(timezone.utc)
        cert.updated_at = datetime.now(timezone.utc)
        cert.updated_by = current_user
        self.db.commit()
        self.db.refresh(cert)
        return cert

    def compute_shipment_cif(
        self,
        import_file_id: int,
        *,
        target_currency: str = "USD",
        freight_cost: Optional[float] = None,
        freight_currency: Optional[str] = None,
        exchange_rate: Optional[float] = None,
        freight_exchange_rate: Optional[float] = None,
        rate_date: Optional[date] = None,
    ) -> ShipmentCifSummary:
        """Compute shipment CIF in EGP and target currency using Decimal ROUND_HALF_UP and DB FX rates."""
        from modules.common.enum_codes import normalize_currency
        from modules.freight_booking.model import ShipmentBooking
        from modules.import_documentation.model import POPackingReconciliationSession
        from modules.import_files.model import ImportFile

        imp_file = (
            self.db.query(ImportFile)
            .filter(ImportFile.import_file_id == import_file_id, ImportFile.is_active == True)
            .first()
        )
        if not imp_file:
            raise not_found("ImportFile", import_file_id)

        eff_date = rate_date or date.today()
        tgt_ccy = normalize_currency(target_currency or "USD") or "USD"

        def _rate_to_egp(ccy: str, explicit: Optional[float] = None) -> Decimal:
            if explicit is not None and float(explicit) > 0:
                return Decimal(str(explicit))
            if ccy == "EGP":
                return Decimal("1")
            return Decimal(str(resolve_insurance_fx_rate(self.db, ccy, "EGP", eff_date)))

        # 1. Invoice amount & currency from shipment
        recon = (
            self.db.query(POPackingReconciliationSession)
            .filter(
                POPackingReconciliationSession.import_file_id == import_file_id,
                POPackingReconciliationSession.is_active == True,
            )
            .order_by(POPackingReconciliationSession.session_id.desc())
            .first()
        )

        inv_fc = Decimal("0")
        inv_ccy = normalize_currency(imp_file.estimated_cost_currency or "USD") or "USD"
        inv_egp = Decimal("0")

        if recon is not None and (recon.total_invoice_amount or 0.0) > 0:
            inv_fc = Decimal(str(recon.total_invoice_amount))
            inv_ccy = normalize_currency(recon.currency or imp_file.estimated_cost_currency or "USD") or "USD"
            inv_fx = _rate_to_egp(inv_ccy, exchange_rate if inv_ccy == tgt_ccy else None)
            inv_egp = (inv_fc * inv_fx).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        elif imp_file.invoices_data and isinstance(imp_file.invoices_data, list):
            from modules.financial_settlement.commercial_value import invoice_value

            seen_ccy: List[str] = []
            for item in imp_file.invoices_data:
                if not isinstance(item, dict):
                    continue
                amt_dec = invoice_value(item).goods
                if amt_dec <= 0:
                    continue
                item_ccy = normalize_currency(item.get("currency") or imp_file.estimated_cost_currency or "USD") or "USD"
                seen_ccy.append(item_ccy)
                item_fx = _rate_to_egp(item_ccy, exchange_rate if item_ccy == tgt_ccy else None)
                inv_egp += amt_dec * item_fx
                inv_fc += amt_dec
            if seen_ccy:
                inv_ccy = seen_ccy[0]
                if len(set(seen_ccy)) > 1:
                    inv_ccy = tgt_ccy
                    tgt_fx_tmp = _rate_to_egp(tgt_ccy, exchange_rate)
                    inv_fc = (inv_egp / tgt_fx_tmp).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                inv_egp = inv_egp.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                inv_fx = _rate_to_egp(inv_ccy, exchange_rate if inv_ccy == tgt_ccy else None)
            else:
                inv_fx = _rate_to_egp(inv_ccy, exchange_rate if inv_ccy == tgt_ccy else None)
        else:
            inv_fx = _rate_to_egp(inv_ccy, exchange_rate if inv_ccy == tgt_ccy else None)

        if inv_egp <= Decimal("0.00") and (imp_file.estimated_cost or 0.0) > 0:
            inv_fc = Decimal(str(imp_file.estimated_cost))
            inv_ccy = normalize_currency(imp_file.estimated_cost_currency or "USD") or "USD"
            inv_fx = _rate_to_egp(inv_ccy, exchange_rate if inv_ccy == tgt_ccy else None)
            inv_egp = (inv_fc * inv_fx).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        if inv_egp <= Decimal("0.00"):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="لا يمكن حساب قيمة CIF للشحنة بدون قيمة فاتورة صالحة.",
            )

        # 2. Freight amount & currency from explicit input or ShipmentBooking
        frt_fc = Decimal("0")
        frt_ccy = normalize_currency(freight_currency or tgt_ccy) or tgt_ccy
        if freight_cost is not None:
            frt_fc = Decimal(str(freight_cost))
            frt_ccy = normalize_currency(freight_currency or tgt_ccy) or tgt_ccy
        else:
            booking = (
                self.db.query(ShipmentBooking)
                .filter(
                    ShipmentBooking.import_file_id == import_file_id,
                    ShipmentBooking.is_active == True,
                    ShipmentBooking.status != "Cancelled",
                )
                .order_by(ShipmentBooking.booking_id.desc())
                .first()
            )
            if booking is not None and (booking.total_freight_cost_usd or 0.0) > 0:
                frt_fc = Decimal(str(booking.total_freight_cost_usd))
                frt_ccy = "USD"
            else:
                frt_ccy = inv_ccy

        frt_fx = _rate_to_egp(frt_ccy, freight_exchange_rate)
        frt_egp = (frt_fc * frt_fx).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        cif_egp = (inv_egp + frt_egp).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        tgt_fx = _rate_to_egp(tgt_ccy, exchange_rate)
        cif_target = (cif_egp / tgt_fx).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        file_code = imp_file.import_file_code or imp_file.custom_file_number or f"IMP-{import_file_id}"
        return ShipmentCifSummary(
            import_file_id=import_file_id,
            import_file_code=file_code,
            invoice_value_fc=float(inv_fc.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
            invoice_currency=inv_ccy,
            invoice_fx_to_egp=float(inv_fx.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)),
            invoice_value_egp=float(inv_egp),
            freight_cost_fc=float(frt_fc.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
            freight_currency=frt_ccy,
            freight_fx_to_egp=float(frt_fx.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)),
            freight_value_egp=float(frt_egp),
            cif_value_egp=float(cif_egp),
            target_currency=tgt_ccy,
            target_fx_to_egp=float(tgt_fx.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)),
            cif_value_target=float(cif_target),
        )

    def _resolve_premium_and_cif_pct(
        self,
        *,
        cif_egp: float,
        currency: str,
        exchange_rate: Optional[float],
        premium_amount: Optional[float],
        premium_egp: Optional[float],
        rate_date: Optional[date] = None,
    ) -> Tuple[float, float, float, float]:
        """Resolve (premium_fc, premium_egp, fx_to_egp, cif_premium_rate_pct) with Decimal precision."""
        validate_deferred_premium_present(premium_amount, premium_egp)
        eff_date = rate_date or date.today()
        ccy = (currency or "USD").strip().upper()
        if exchange_rate is not None and float(exchange_rate) > 0:
            fx_dec = Decimal(str(exchange_rate))
        elif ccy == "EGP":
            fx_dec = Decimal("1")
        else:
            fx_dec = Decimal(str(resolve_insurance_fx_rate(self.db, ccy, "EGP", eff_date)))

        if premium_egp is not None and float(premium_egp) > 0:
            prem_egp_dec = Decimal(str(premium_egp)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        else:
            prem_egp_dec = (Decimal(str(premium_amount)) * fx_dec).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        if premium_amount is not None and float(premium_amount) > 0:
            prem_fc_dec = Decimal(str(premium_amount)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        else:
            prem_fc_dec = (prem_egp_dec / fx_dec).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        cif_egp_dec = Decimal(str(cif_egp))
        if cif_egp_dec <= Decimal("0.00"):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="لا يمكن حساب نسبة القسط على CIF لأن قيمة CIF تساوي صفر.",
            )
        pct_dec = ((prem_egp_dec / cif_egp_dec) * Decimal("100")).quantize(
            Decimal("0.0001"), rounding=ROUND_HALF_UP
        )
        return float(prem_fc_dec), float(prem_egp_dec), float(fx_dec), float(pct_dec)

    def defer_certificate(
        self,
        data: CargoInsuranceDeferRequest,
        current_user: str = "system",
    ) -> CargoInsuranceCertificate:
        """Schedule post-arrival deferred cargo insurance with shipment CIF % calculation."""
        from modules.audit_logs.service import AuditLogService
        from modules.import_files.model import ImportFile

        validate_deferred_insurer_present(data.insurance_company_id, data.insurance_company_name)
        validate_coverage_clause(data.coverage_clause)
        validate_transport_mode(data.transport_mode)

        imp_file = (
            self.db.query(ImportFile)
            .filter(ImportFile.import_file_id == data.import_file_id, ImportFile.is_active == True)
            .first()
        )
        if not imp_file:
            raise not_found("ImportFile", data.import_file_id)

        cert: Optional[CargoInsuranceCertificate] = None
        if data.certificate_id is not None:
            cert = self.get_certificate(data.certificate_id)
            if cert.import_file_id and cert.import_file_id != data.import_file_id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="وثيقة التأمين المحددة لا تتبع ملف الشحنة المطلوب.",
                )
            validate_certificate_transition(cert.status, "DEFERRED", cert.certificate_code)
        else:
            existing = self.repo.get_active_for_file(data.import_file_id)
            if existing:
                validate_certificate_transition(existing.status, "DEFERRED", existing.certificate_code)
                cert = existing

        # Compute shipment CIF (supports multi-currency invoice + freight)
        ccy = (data.currency or (cert.currency if cert else "USD")).strip().upper()
        cif_summary = self.compute_shipment_cif(
            data.import_file_id,
            target_currency=ccy,
            freight_cost=data.freight_cost,
            freight_currency=data.freight_currency,
            exchange_rate=data.exchange_rate,
            freight_exchange_rate=data.freight_exchange_rate,
        )

        prem_fc_in = data.premium_amount
        prem_egp_in = data.premium_egp
        if prem_fc_in is None and prem_egp_in is None and cert is not None:
            if (cert.total_payable_premium or 0.0) > 0:
                prem_fc_in = cert.total_payable_premium
            if (cert.total_premium_egp or 0.0) > 0:
                prem_egp_in = cert.total_premium_egp

        prem_fc, prem_egp, fx_rate, cif_pct = self._resolve_premium_and_cif_pct(
            cif_egp=cif_summary.cif_value_egp,
            currency=ccy,
            exchange_rate=data.exchange_rate,
            premium_amount=prem_fc_in,
            premium_egp=prem_egp_in,
        )

        rates = load_insurance_rates(self.db)
        markup = cert.markup_percentage if cert and cert.markup_percentage is not None else rates.markup
        insured_fc = float((Decimal(str(cif_summary.cif_value_target)) * Decimal(str(1.0 + markup))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
        insured_egp = float((Decimal(str(cif_summary.cif_value_egp)) * Decimal(str(1.0 + markup))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
        now = datetime.now(timezone.utc)

        if cert is None:
            cert_code = self.repo.generate_next_certificate_code()
            cert = CargoInsuranceCertificate(
                certificate_code=cert_code,
                policy_number=data.policy_number or f"DEF-{datetime.now().strftime('%Y%m')}-{cert_code.split('-')[-1]}",
                policy_type="SPECIFIC",
                import_file_id=data.import_file_id,
                insurance_company_id=data.insurance_company_id,
                insurance_company_name=_blank_to_none(data.insurance_company_name),
                insured_entity_name=imp_file.company_name or "Importer",
                transport_mode=data.transport_mode,
                port_of_loading=imp_file.port_of_loading or "Origin Port",
                port_of_discharge=imp_file.port_of_discharge or "Destination Port",
                currency=ccy,
                invoice_currency=cif_summary.invoice_currency,
                exchange_rate=fx_rate,
                invoice_value=cif_summary.invoice_value_fc,
                freight_cost=cif_summary.freight_cost_fc,
                freight_currency=cif_summary.freight_currency,
                freight_exchange_rate=cif_summary.freight_fx_to_egp,
                cif_value=cif_summary.cif_value_target,
                cif_value_egp=cif_summary.cif_value_egp,
                markup_percentage=markup,
                insured_value=insured_fc,
                insured_value_egp=insured_egp,
                coverage_clause=data.coverage_clause,
                net_premium=prem_fc,
                total_payable_premium=prem_fc,
                net_premium_egp=prem_egp,
                total_premium_egp=prem_egp,
                is_uninsured=False,
                deemed_insurance_rate=rates.deemed_insurance_rate,
                deemed_insurance_amount_egp=0.0,
                status="DEFERRED",
                is_deferred=True,
                expected_issuance_date=data.expected_issuance_date,
                deferral_reason=_blank_to_none(data.deferral_reason),
                deferred_at=now,
                deferred_by=current_user,
                cif_premium_rate_pct=cif_pct,
                remarks=_blank_to_none(data.remarks),
                created_by=current_user,
                updated_by=current_user,
            )
            self.repo.add(cert)
        else:
            cert.insurance_company_id = data.insurance_company_id if data.insurance_company_id is not None else cert.insurance_company_id
            if _blank_to_none(data.insurance_company_name):
                cert.insurance_company_name = _blank_to_none(data.insurance_company_name)
            if _blank_to_none(data.policy_number):
                cert.policy_number = _blank_to_none(data.policy_number)
            cert.currency = ccy
            cert.invoice_currency = cif_summary.invoice_currency
            cert.exchange_rate = fx_rate
            cert.invoice_value = cif_summary.invoice_value_fc
            cert.freight_cost = cif_summary.freight_cost_fc
            cert.freight_currency = cif_summary.freight_currency
            cert.freight_exchange_rate = cif_summary.freight_fx_to_egp
            cert.cif_value = cif_summary.cif_value_target
            cert.cif_value_egp = cif_summary.cif_value_egp
            cert.insured_value = insured_fc
            cert.insured_value_egp = insured_egp
            cert.net_premium = prem_fc
            cert.total_payable_premium = prem_fc
            cert.net_premium_egp = prem_egp
            cert.total_premium_egp = prem_egp
            cert.is_uninsured = False
            cert.status = "DEFERRED"
            cert.is_deferred = True
            cert.expected_issuance_date = data.expected_issuance_date
            cert.deferral_reason = _blank_to_none(data.deferral_reason)
            cert.deferred_at = now
            cert.deferred_by = current_user
            cert.cif_premium_rate_pct = cif_pct
            if _blank_to_none(data.remarks):
                cert.remarks = _blank_to_none(data.remarks)
            cert.updated_at = now
            cert.updated_by = current_user

        imp_file.is_uninsured = False
        imp_file.deemed_insurance_amount_egp = 0.0
        imp_file.updated_at = now
        imp_file.updated_by = current_user

        self.db.commit()
        self.db.refresh(cert)

        AuditLogService(self.db).log_activity(
            entity_type="CargoInsuranceCertificate",
            entity_id=cert.certificate_id,
            entity_code=cert.certificate_code,
            action="INSURANCE_DEFERRED",
            performed_by=current_user,
            old_data={"status": "DRAFT"},
            new_data={
                "status": "DEFERRED",
                "expected_issuance_date": str(data.expected_issuance_date),
                "insurance_company_name": cert.insurance_company_name,
                "total_payable_premium": cert.total_payable_premium,
                "total_premium_egp": cert.total_premium_egp,
                "cif_value_egp": cert.cif_value_egp,
                "cif_premium_rate_pct": cert.cif_premium_rate_pct,
                "reason": cert.deferral_reason,
            },
            changes_summary=(
                f"Deferred cargo insurance {cert.certificate_code} to {data.expected_issuance_date} "
                f"(insurer={cert.insurance_company_name}, cif_pct={cif_pct}%)"
            ),
        )
        return cert

    def activate_deferred_certificate(
        self,
        certificate_id: int,
        data: Optional[CargoInsuranceActivateRequest] = None,
        current_user: str = "system",
    ) -> CargoInsuranceCertificate:
        """Activate a DEFERRED certificate into ISSUED with insurer, positive premium, and CIF % validation."""
        from modules.audit_logs.service import AuditLogService
        from modules.import_files.model import ImportFile

        cert = self.get_certificate(certificate_id)
        if cert.status != "DEFERRED":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"لا يمكن تفعيل الوثيقة {cert.certificate_code} لأن حالتها الحالية ({cert.status}) ليست DEFERRED.",
            )
        validate_certificate_transition(cert.status, "ISSUED", cert.certificate_code)

        req = data or CargoInsuranceActivateRequest()
        if req.insurance_company_id is not None:
            cert.insurance_company_id = req.insurance_company_id
        if _blank_to_none(req.insurance_company_name):
            cert.insurance_company_name = _blank_to_none(req.insurance_company_name)
        validate_deferred_insurer_present(cert.insurance_company_id, cert.insurance_company_name)

        if _blank_to_none(req.policy_number):
            cert.policy_number = _blank_to_none(req.policy_number)

        orig_ccy = (cert.currency or "USD").strip().upper()
        ccy = (req.currency or orig_ccy).strip().upper()
        prem_fc_in = req.premium_amount if req.premium_amount is not None else cert.total_payable_premium
        prem_egp_in = req.premium_egp if req.premium_egp is not None else cert.total_premium_egp
        validate_deferred_premium_present(prem_fc_in, prem_egp_in)

        # R3: Never reuse the prior currency's exchange rate when currency changes without an explicit new rate.
        effective_fx_input = (
            req.exchange_rate
            if (ccy != orig_ccy)
            else (req.exchange_rate if req.exchange_rate is not None else cert.exchange_rate)
        )
        if ccy != orig_ccy and effective_fx_input is None and ccy != "EGP":
            resolve_insurance_fx_rate(self.db, ccy, "EGP", date.today())

        cif_egp = float(to_decimal(cert.cif_value_egp))
        if cif_egp <= 0.0 and cert.import_file_id:
            cif_summary = self.compute_shipment_cif(
                cert.import_file_id,
                target_currency=ccy,
                exchange_rate=effective_fx_input,
            )
            cif_egp = cif_summary.cif_value_egp
            cert.cif_value = cif_summary.cif_value_target
            cert.cif_value_egp = cif_egp
            cert.invoice_currency = cif_summary.invoice_currency

        if cif_egp > 0.0:
            prem_fc, prem_egp, fx_rate, cif_pct = self._resolve_premium_and_cif_pct(
                cif_egp=cif_egp,
                currency=ccy,
                exchange_rate=effective_fx_input,
                premium_amount=prem_fc_in,
                premium_egp=prem_egp_in,
            )
            cert.currency = ccy
            cert.exchange_rate = fx_rate
            if ccy != orig_ccy:
                cif_target_dec = (Decimal(str(cif_egp)) / Decimal(str(fx_rate))).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
                markup = to_decimal(cert.markup_percentage) if cert.markup_percentage is not None else Decimal("0.10")
                cert.cif_value = float(cif_target_dec)
                cert.insured_value = float(
                    (cif_target_dec * (Decimal("1") + markup)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                )
            cert.net_premium = prem_fc
            cert.total_payable_premium = prem_fc
            cert.net_premium_egp = prem_egp
            cert.total_premium_egp = prem_egp
            cert.cif_premium_rate_pct = cif_pct

        now = datetime.now(timezone.utc)
        issued_dt = (
            datetime.combine(req.issued_date, datetime.min.time(), tzinfo=timezone.utc)
            if req.issued_date
            else now
        )
        cert.status = "ISSUED"
        cert.is_deferred = False
        cert.is_uninsured = False
        cert.issued_at = issued_dt
        cert.activated_at = now
        cert.activated_by = current_user
        if _blank_to_none(req.remarks):
            cert.remarks = _blank_to_none(req.remarks)
        cert.updated_at = now
        cert.updated_by = current_user

        if cert.import_file_id:
            imp_file = self.db.query(ImportFile).filter(ImportFile.import_file_id == cert.import_file_id).first()
            if imp_file:
                imp_file.is_uninsured = False
                imp_file.deemed_insurance_amount_egp = 0.0
                imp_file.updated_at = now
                imp_file.updated_by = current_user

        self.db.commit()
        self.db.refresh(cert)

        AuditLogService(self.db).log_activity(
            entity_type="CargoInsuranceCertificate",
            entity_id=cert.certificate_id,
            entity_code=cert.certificate_code,
            action="DEFERRED_INSURANCE_ACTIVATED",
            performed_by=current_user,
            old_data={"status": "DEFERRED"},
            new_data={
                "status": "ISSUED",
                "total_payable_premium": cert.total_payable_premium,
                "total_premium_egp": cert.total_premium_egp,
                "cif_premium_rate_pct": cert.cif_premium_rate_pct,
                "arrival_alert_sent_at": str(cert.arrival_alert_sent_at) if cert.arrival_alert_sent_at else None,
            },
            changes_summary=(
                f"Activated deferred cargo insurance {cert.certificate_code} to ISSUED "
                f"(premium_egp={cert.total_premium_egp}, cif_pct={cert.cif_premium_rate_pct}%)"
            ),
        )
        return cert

    def notify_deferred_insurance_on_arrival(
        self,
        import_file_id: int,
        arrival_dt: Optional[datetime] = None,
        current_user: str = "system",
    ):
        """Emit an English-only arrival alert when a shipment with DEFERRED insurance arrives."""
        from modules.import_files.model import ImportFile
        from modules.notifications.model import SystemNotification

        cert = self.repo.get_active_for_file(import_file_id)
        if not cert or cert.status != "DEFERRED":
            return None
        if cert.arrival_alert_sent_at is not None:
            return None

        imp_file = self.db.query(ImportFile).filter(ImportFile.import_file_id == import_file_id).first()
        file_code = (
            (imp_file.import_file_code or imp_file.custom_file_number)
            if imp_file
            else f"IMP-{import_file_id}"
        )
        arr_str = arrival_dt.strftime("%Y-%m-%d") if arrival_dt else date.today().isoformat()
        insurer = cert.insurance_company_name or "Unspecified Insurer"
        exp_str = cert.expected_issuance_date.isoformat() if cert.expected_issuance_date else "N/A"
        pct_str = f"{cert.cif_premium_rate_pct:.4f}%" if cert.cif_premium_rate_pct is not None else "N/A"

        notif = SystemNotification(
            title=f"Deferred Insurance Due on Arrival: {file_code}",
            message=(
                f"Shipment {file_code} arrived on {arr_str}. Deferred insurance {cert.certificate_code} "
                f"(Insurer: {insurer}, Expected Issuance: {exp_str}, CIF Rate: {pct_str}) requires activation."
            ),
            severity="WARNING",
            category="INSURANCE",
            entity_type="CargoInsuranceCertificate",
            entity_id=cert.certificate_id,
            target_role="ALL",
            is_read=False,
            msg_code=None,
            msg_params={
                "import_file_id": import_file_id,
                "import_file_code": file_code,
                "certificate_id": cert.certificate_id,
                "certificate_code": cert.certificate_code,
                "arrival_date": arr_str,
            },
        )
        self.db.add(notif)
        cert.arrival_alert_sent_at = datetime.now(timezone.utc)
        cert.updated_at = datetime.now(timezone.utc)
        cert.updated_by = current_user
        self.db.commit()
        self.db.refresh(notif)
        return notif

    def delete_certificate(self, certificate_id: int, current_user: str = "system") -> None:
        cert = self.get_certificate(certificate_id)
        validate_certificate_deletable(cert.status, cert.certificate_code)
        self.repo.soft_delete(cert)
        cert.updated_by = current_user
        cert.updated_at = datetime.now(timezone.utc)
        self.db.commit()

    def restore_certificate(self, certificate_id: int, current_user: str = "system") -> CargoInsuranceCertificate:
        cert = self.repo.get_by_id(certificate_id, include_inactive=True)
        if not cert:
            raise not_found(CERTIFICATE_LABEL_AR, certificate_id)
        if cert.is_active:
            return cert
        if cert.import_file_id and cert.status != "CANCELLED":
            existing = self.repo.get_active_for_file(cert.import_file_id)
            if existing and existing.certificate_id != cert.certificate_id:
                validate_no_active_certificate_for_file(existing)
        cert.is_active = True
        cert.updated_by = current_user
        cert.updated_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(cert)
        return cert

    def validate_damage_claim_eligibility(self, import_file_id: int) -> DamageClaimEligibilityResponse:
        """
        Decision Gate: Cargo Damage Claim Eligibility Check.
        Rejects claims if shipment is uninsured or active certificate is not officially ISSUED.
        """
        from modules.import_files.model import ImportFile
        imp_file = self.db.query(ImportFile).filter(ImportFile.import_file_id == import_file_id).first()
        if not imp_file:
            raise not_found("ImportFile", import_file_id)

        if getattr(imp_file, "is_uninsured", False):
            return DamageClaimEligibilityResponse(
                eligible=False,
                is_uninsured=True,
                rejection_reason="⚠️ لا يمكن تقديم مطالبة تعويض لشركة التأمين: ملف الشحنة غير مرتبط بوثيقة تأمين سارية ومُصدرة (Uninsured Shipment).",
            )

        cert = self.repo.get_active_for_file(import_file_id)
        if not cert or cert.is_uninsured:
            return DamageClaimEligibilityResponse(
                eligible=False,
                is_uninsured=True,
                rejection_reason="⚠️ لا يمكن تقديم مطالبة تعويض لشركة التأمين: ملف الشحنة غير مرتبط بوثيقة تأمين سارية ومُصدرة (Uninsured Shipment).",
            )

        if cert.status != "ISSUED":
            return DamageClaimEligibilityResponse(
                eligible=False,
                is_uninsured=False,
                policy_status=cert.status,
                policy_number=cert.policy_number,
                insurance_company=cert.insurance_company_name,
                rejection_reason=f"⚠️ وثيقة التأمين {cert.certificate_code} في حالة {cert.status} ولم تصدر رسمياً بعد (لا يمكن رفع مطالبة على وثيقة مسودة أو ملغاة).",
            )

        max_limit = (
            float(q_money(cert.insured_value_egp))
            if (cert.insured_value_egp and to_decimal(cert.insured_value_egp) > 0)
            else float(q_money(to_decimal(cert.insured_value) * (to_decimal(cert.exchange_rate) or Decimal("1"))))
        )
        return DamageClaimEligibilityResponse(
            eligible=True,
            is_uninsured=False,
            policy_status="ISSUED",
            policy_number=cert.policy_number,
            insurance_company=cert.insurance_company_name,
            insured_value_egp=max_limit,
            max_claim_limit_egp=max_limit,
            currency="EGP",
        )

    def set_uninsured(self, import_file_id: int, is_uninsured: bool, current_user: str = "system") -> dict:
        """
        Toggle uninsured status for a shipment.
        Computes statutory deemed insurance on C&F in EGP using system_parameters (default 1.0%).
        For CIF/CIP contracts (D5), zeroes deemed insurance amount without error.
        """
        from modules.common.incoterm_freight_rules import is_insurance_included
        from modules.import_files.model import ImportFile

        imp_file = self.db.query(ImportFile).filter(ImportFile.import_file_id == import_file_id).first()
        if not imp_file:
            raise not_found("ImportFile", import_file_id)

        deemed_rate = load_insurance_rates(self.db).deemed_insurance_rate
        if is_uninsured:
            if is_insurance_included(getattr(imp_file, "incoterm_code", None)):
                imp_file.is_uninsured = True
                imp_file.deemed_insurance_rate = deemed_rate
                imp_file.deemed_insurance_amount_egp = 0.0
            else:
                ccy = (imp_file.estimated_cost_currency or "USD").strip().upper() or "USD"
                fx_rate = 1.0 if ccy == "EGP" else resolve_insurance_fx_rate(self.db, ccy, "EGP", date.today())
                c_and_f_egp = to_decimal(imp_file.estimated_cost) * to_decimal(fx_rate)
                imp_file.is_uninsured = True
                imp_file.deemed_insurance_rate = deemed_rate
                imp_file.deemed_insurance_amount_egp = c_and_f_egp * to_decimal(deemed_rate)

            cert = self.repo.get_active_for_file(import_file_id)
            if cert and cert.status == "DRAFT":
                cert.is_uninsured = True
                cert.deemed_insurance_rate = imp_file.deemed_insurance_rate
                cert.deemed_insurance_amount_egp = imp_file.deemed_insurance_amount_egp
                cert.status = "CANCELLED"
                cert.updated_by = current_user
        else:
            imp_file.is_uninsured = False
            imp_file.deemed_insurance_rate = deemed_rate
            imp_file.deemed_insurance_amount_egp = 0.0

        imp_file.updated_at = datetime.now(timezone.utc)
        imp_file.updated_by = current_user
        self.db.commit()
        self.db.refresh(imp_file)
        return {
            "import_file_id": imp_file.import_file_id,
            "is_uninsured": imp_file.is_uninsured,
            "deemed_insurance_rate": imp_file.deemed_insurance_rate,
            "deemed_insurance_amount_egp": imp_file.deemed_insurance_amount_egp,
        }
