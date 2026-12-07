from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Callable, Dict, List, Optional, Tuple
from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from modules.cargo_insurance.model import CargoInsuranceCertificate
from modules.cargo_insurance.repository import CargoInsuranceRepository
from modules.cargo_insurance.schemas import (
    DamageClaimEligibilityResponse,
    InsuranceCalculationInput,
    InsuranceCalculationResult,
    CargoInsuranceCertificateCreate,
    CargoInsuranceCertificateUpdate,
)
from modules.cargo_insurance.validators import (
    CERTIFICATE_LABEL_AR,
    RESETTABLE_RATE_FIELDS,
    validate_certificate_deletable,
    validate_cargo_insurance_create,
    validate_cargo_insurance_update,
    validate_certificate_editable,
    validate_coverage_clause,
    validate_no_active_certificate_for_file,
    validate_transport_mode,
)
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

    markup = input_data.markup_percentage if input_data.markup_percentage is not None else rates.markup
    tax_rate = input_data.tax_rate if input_data.tax_rate is not None else rates.tax_rate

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
    base_rate = base_rate_override if base_rate_override is not None else rates.clause_rates[input_data.coverage_clause]
    base_premium = round(insured_value * base_rate, 2)

    # 3. War & Strikes Add-on
    if war_rate_override is not None:
        war_rate = war_rate_override if input_data.include_war_and_strikes else 0.0
    else:
        war_rate = rates.war_strikes_rate if input_data.include_war_and_strikes else 0.0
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
    frt_rate = input_data.freight_exchange_rate if (input_data.freight_exchange_rate is not None and input_data.freight_exchange_rate > 0) else inv_rate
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
                status="DRAFT",
                remarks=data.remarks,
                created_by=current_user,
                updated_by=current_user,
            )
            self.repo.add(certificate)
            return certificate

        try:
            certificate = build()
            if data.import_file_id:
                from modules.import_files.model import ImportFile
                imp_file = self.db.query(ImportFile).filter(ImportFile.import_file_id == data.import_file_id).first()
                if imp_file:
                    imp_file.is_uninsured = calc_result.is_uninsured
                    imp_file.deemed_insurance_rate = calc_result.deemed_insurance_rate
                    imp_file.deemed_insurance_amount_egp = calc_result.deemed_insurance_amount_egp
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            certificate = build()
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

        calc_result = calculate_cargo_insurance_engine(
            InsuranceCalculationInput(
                invoice_value=cert.invoice_value,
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

        max_limit = cert.insured_value_egp if (cert.insured_value_egp and cert.insured_value_egp > 0) else round(cert.insured_value * (cert.exchange_rate or 1.0), 2)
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
                c_and_f_egp = round((imp_file.estimated_cost or 0.0) * fx_rate, 2)
                imp_file.is_uninsured = True
                imp_file.deemed_insurance_rate = deemed_rate
                imp_file.deemed_insurance_amount_egp = round(c_and_f_egp * deemed_rate, 2)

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
