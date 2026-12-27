from datetime import date, datetime
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field
from modules.common.legacy_rows import LegacyRowTolerantModel, read_model


# -------------------------------------------------------------
# Calculation Engine Schemas
# -------------------------------------------------------------
class InsuranceCalculationInput(BaseModel):
    invoice_value: float = Field(..., ge=0.0, description="Commercial invoice value (FOB/EXW)")
    freight_cost: float = Field(0.0, ge=0.0, description="Ocean/Air/Road freight charges")
    other_costs: float = Field(0.0, ge=0.0, description="Inland transport, packing or other costs")
    markup_percentage: Optional[float] = Field(None, ge=0.0, le=1.0, description="Incoterms markup ratio (null = system parameter INSURANCE_MARKUP, today 0.10 for 110% CIF)")
    coverage_clause: str = Field("ICC_A", description="Coverage clause: ICC_A, AIR_ALL_RISKS, ICC_B, ICC_C")
    transport_mode: str = Field("OCEAN", description="Transport mode: OCEAN, AIR, ROAD")
    include_war_and_strikes: bool = Field(True, description="Include War & Strikes Risk clauses")
    currency: str = Field("USD", description="Currency code for commercial invoice")
    exchange_rate: Optional[float] = Field(None, ge=0.0, description="Exchange rate from invoice currency to EGP (null = 1.0 for EGP or approved rate from exchange_rates)")

    # Egyptian Market & Mixed Currency Additions (Delta Insurance Blueprint)
    freight_currency: Optional[str] = Field(None, description="Freight currency if different (e.g. GBP, EUR, USD)")
    freight_exchange_rate: Optional[float] = Field(None, ge=0.0, description="Exchange rate from freight currency to EGP")
    custom_premium_rate: Optional[float] = Field(None, ge=0.0, description="Custom open-cover / contract premium rate percentage (e.g. 0.00102 for 0.102%)")
    net_premium_egp: Optional[float] = Field(None, ge=0.0, description="Direct flat agreed Net Premium in EGP")
    stamp_duty_rate: Optional[float] = Field(None, ge=0.0, description="Relative stamp duty rate (default ~0.055 = 5.5%)")
    supervisory_fee_rate: Optional[float] = Field(None, ge=0.0, description="Unified supervisory/guarantee fee rate (statutory 0.009 = 0.9%)")
    specific_tax_egp: Optional[float] = Field(None, ge=0.0, description="Specific tax in EGP (default 3.00 EGP)")
    issuance_fee_egp: Optional[float] = Field(None, ge=0.0, description="Policy issuance fee in EGP (default 50.00 EGP)")
    is_uninsured: bool = Field(False, description="Whether shipment is uninsured (deemed customs insurance applied)")
    is_egyptian_statutory: bool = Field(False, description="Explicit flag to run Egyptian statutory EGP settlement breakdown")

    minimum_premium: Optional[float] = Field(None, ge=0.0, description="Minimum policy net premium (null = system parameter INSURANCE_MIN_PREMIUM)")
    issuance_fee: Optional[float] = Field(None, ge=0.0, description="Fixed issuance administrative fee (null = system parameter INSURANCE_ISSUANCE_FEE)")
    tax_rate: Optional[float] = Field(None, ge=0.0, le=1.0, description="Applicable tax / stamp duty rate (null = system parameter INSURANCE_TAX_RATE)")


class InsuranceCalculationResult(BaseModel):
    # Standard / Legacy outputs
    cif_value: float
    markup_percentage: float
    insured_value: float
    coverage_clause: str
    base_rate: float
    base_premium: float
    war_rate: float
    war_strikes_premium: float
    net_premium: float
    minimum_premium: float = 0.0
    issuance_fee: float
    tax_rate: float
    tax_amount: float
    total_payable_premium: float
    currency: str
    exchange_rate: Optional[float] = None
    fixed_amounts_fx_rate: Optional[float] = None

    # Egyptian Statutory & Mixed Currency outputs (Delta Insurance Blueprint)
    invoice_egp: float = 0.0
    freight_egp: float = 0.0
    cif_value_egp: float = 0.0
    insured_value_egp: float = 0.0
    net_premium_egp: float = 0.0
    stamp_duty_egp: float = 0.0
    specific_tax_egp: float = 3.0
    supervisory_fees_egp: float = 0.0
    issuance_fee_egp: float = 50.0
    total_premium_egp: float = 0.0
    is_uninsured: bool = False
    deemed_insurance_rate: float = 0.01
    deemed_insurance_amount_egp: float = 0.0
    freight_currency: Optional[str] = None
    freight_exchange_rate: Optional[float] = None


# -------------------------------------------------------------
# Certificate Entity Schemas
# -------------------------------------------------------------
class CargoInsuranceCertificateCreate(BaseModel):
    policy_number: Optional[str] = None
    policy_type: str = "SPECIFIC" # SPECIFIC, OPEN_DECLARATION
    import_file_id: Optional[int] = None
    insurance_company_id: Optional[int] = None
    insurance_company_name: Optional[str] = None
    insured_entity_name: str

    transport_mode: str = "OCEAN"
    carrier_name: Optional[str] = None
    vessel_or_flight_no: Optional[str] = None
    voyage_number: Optional[str] = None
    tracking_reference: Optional[str] = None
    port_of_loading: str
    port_of_discharge: str
    final_destination: Optional[str] = None

    currency: str = "USD"
    exchange_rate: Optional[float] = Field(None, gt=0.0)
    invoice_value: float = Field(..., ge=0.0)
    freight_cost: float = Field(0.0, ge=0.0)
    other_logistics_costs: float = Field(0.0, ge=0.0)
    markup_percentage: Optional[float] = Field(None, ge=0.0, le=1.0)  # null = system parameter INSURANCE_MARKUP

    # Egyptian Blueprint Fields
    invoice_currency: Optional[str] = None
    freight_currency: Optional[str] = None
    freight_exchange_rate: Optional[float] = None
    custom_premium_rate: Optional[float] = None
    net_premium_egp: Optional[float] = None
    stamp_duty_egp: Optional[float] = None
    specific_tax_egp: Optional[float] = 3.0
    supervisory_fees_egp: Optional[float] = None
    issuance_fee_egp: Optional[float] = 50.0
    is_uninsured: bool = False

    coverage_clause: str = "ICC_A"
    include_war_and_strikes: bool = True
    minimum_premium: Optional[float] = Field(None, ge=0.0)
    issuance_fee: Optional[float] = Field(None, ge=0.0)
    tax_rate: Optional[float] = Field(None, ge=0.0, le=1.0)

    goods_description: Optional[str] = None
    package_count: Optional[int] = None
    package_type: Optional[str] = None
    gross_weight_kg: Optional[float] = None
    survey_agent_in_destination: Optional[str] = None
    claims_payable_at: Optional[str] = None
    open_policy_valid_from: Optional[date] = None
    open_policy_valid_to: Optional[date] = None
    policy_issue_date: Optional[date] = None
    remarks: Optional[str] = None


class CargoInsuranceCertificateUpdate(BaseModel):
    policy_number: Optional[str] = None
    policy_type: Optional[str] = None
    insurance_company_id: Optional[int] = None
    insurance_company_name: Optional[str] = None
    insured_entity_name: Optional[str] = None

    transport_mode: Optional[str] = None
    carrier_name: Optional[str] = None
    vessel_or_flight_no: Optional[str] = None
    voyage_number: Optional[str] = None
    tracking_reference: Optional[str] = None
    port_of_loading: Optional[str] = None
    port_of_discharge: Optional[str] = None
    final_destination: Optional[str] = None

    currency: Optional[str] = None
    exchange_rate: Optional[float] = Field(None, gt=0.0)
    invoice_value: Optional[float] = None
    freight_cost: Optional[float] = None
    other_logistics_costs: Optional[float] = None
    markup_percentage: Optional[float] = Field(None, ge=0.0, le=1.0)

    # Egyptian Blueprint Fields
    invoice_currency: Optional[str] = None
    freight_currency: Optional[str] = None
    freight_exchange_rate: Optional[float] = None
    custom_premium_rate: Optional[float] = None
    net_premium_egp: Optional[float] = None
    stamp_duty_egp: Optional[float] = None
    specific_tax_egp: Optional[float] = None
    supervisory_fees_egp: Optional[float] = None
    issuance_fee_egp: Optional[float] = None
    is_uninsured: Optional[bool] = None

    coverage_clause: Optional[str] = None
    include_war_and_strikes: Optional[bool] = None
    minimum_premium: Optional[float] = None
    issuance_fee: Optional[float] = None
    tax_rate: Optional[float] = Field(None, ge=0.0, le=1.0)

    goods_description: Optional[str] = None
    package_count: Optional[int] = None
    package_type: Optional[str] = None
    gross_weight_kg: Optional[float] = None
    survey_agent_in_destination: Optional[str] = None
    claims_payable_at: Optional[str] = None
    open_policy_valid_from: Optional[date] = None
    open_policy_valid_to: Optional[date] = None
    policy_issue_date: Optional[date] = None
    status: Optional[str] = Field(None, description="Deprecated and ignored: the status only changes through /issue")
    remarks: Optional[str] = None


@read_model
class CargoInsuranceCertificateResponse(LegacyRowTolerantModel):
    certificate_id: int
    certificate_code: str
    policy_number: Optional[str] = None
    policy_type: str = "SPECIFIC"
    import_file_id: Optional[int] = None
    insurance_company_id: Optional[int] = None
    insurance_company_name: Optional[str] = None
    insured_entity_name: str = ""

    transport_mode: str = "OCEAN"
    carrier_name: Optional[str] = None
    vessel_or_flight_no: Optional[str] = None
    voyage_number: Optional[str] = None
    tracking_reference: Optional[str] = None
    port_of_loading: str = ""
    port_of_discharge: str = ""
    final_destination: Optional[str] = None

    currency: str = "USD"
    exchange_rate: Optional[float] = None
    invoice_value: Optional[float] = None
    freight_cost: Optional[float] = None
    other_logistics_costs: Optional[float] = None
    cif_value: Optional[float] = None
    markup_percentage: Optional[float] = None
    insured_value: Optional[float] = None

    # Egyptian Blueprint Fields
    invoice_currency: Optional[str] = None
    freight_currency: Optional[str] = None
    freight_exchange_rate: Optional[float] = None
    cif_value_egp: Optional[float] = None
    insured_value_egp: Optional[float] = None
    net_premium_egp: Optional[float] = None
    stamp_duty_egp: Optional[float] = None
    specific_tax_egp: Optional[float] = 3.0
    supervisory_fees_egp: Optional[float] = None
    issuance_fee_egp: Optional[float] = 50.0
    total_premium_egp: Optional[float] = None
    is_uninsured: bool = False
    deemed_insurance_rate: Optional[float] = 0.01
    deemed_insurance_amount_egp: Optional[float] = None

    coverage_clause: str = "ICC_A"
    include_war_and_strikes: bool = True
    base_rate: Optional[float] = None
    war_rate: Optional[float] = None

    base_premium: Optional[float] = None
    war_strikes_premium: Optional[float] = None
    minimum_premium: Optional[float] = None
    net_premium: Optional[float] = None
    issuance_fee: Optional[float] = None
    tax_rate: Optional[float] = None
    tax_amount: Optional[float] = None
    total_payable_premium: Optional[float] = None

    goods_description: Optional[str] = None
    package_count: Optional[int] = None
    package_type: Optional[str] = None
    gross_weight_kg: Optional[float] = None
    survey_agent_in_destination: Optional[str] = None
    claims_payable_at: Optional[str] = None

    status: str = "DRAFT"
    issued_at: Optional[datetime] = None
    open_policy_valid_from: Optional[date] = None
    open_policy_valid_to: Optional[date] = None
    policy_issue_date: Optional[date] = None
    remarks: Optional[str] = None
    is_deferred: bool = False
    expected_issuance_date: Optional[date] = None
    deferral_reason: Optional[str] = None
    deferred_at: Optional[datetime] = None
    deferred_by: Optional[str] = None
    activated_at: Optional[datetime] = None
    activated_by: Optional[str] = None
    cif_premium_rate_pct: Optional[float] = None
    arrival_alert_sent_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    created_by: Optional[str] = None
    updated_by: Optional[str] = None
    is_active: bool = True

    model_config = ConfigDict(from_attributes=True)


class CargoInsuranceCertificateListResponse(BaseModel):
    total: int
    items: List[CargoInsuranceCertificateResponse]


# -------------------------------------------------------------
# Decision Gate & Eligibility Schemas
# -------------------------------------------------------------
class DamageClaimEligibilityResponse(BaseModel):
    eligible: bool
    is_uninsured: bool = False
    policy_status: Optional[str] = None
    policy_number: Optional[str] = None
    insurance_company: Optional[str] = None
    insured_value_egp: Optional[float] = None
    max_claim_limit_egp: Optional[float] = None
    currency: str = "EGP"
    rejection_reason: Optional[str] = None


class SetUninsuredRequest(BaseModel):
    is_uninsured: bool
    notes: Optional[str] = None


class ShipmentCifSummary(BaseModel):
    import_file_id: int
    import_file_code: str
    invoice_value_fc: float
    invoice_currency: str
    invoice_fx_to_egp: float
    invoice_value_egp: float
    freight_cost_fc: float
    freight_currency: str
    freight_fx_to_egp: float
    freight_value_egp: float
    cif_value_egp: float
    target_currency: str
    target_fx_to_egp: float
    cif_value_target: float


class CargoInsuranceDeferRequest(BaseModel):
    import_file_id: int = Field(..., gt=0)
    certificate_id: Optional[int] = Field(None, gt=0)
    expected_issuance_date: date
    insurance_company_id: Optional[int] = None
    insurance_company_name: Optional[str] = None
    premium_amount: Optional[float] = Field(None, ge=0.0)
    premium_egp: Optional[float] = Field(None, ge=0.0)
    currency: str = Field("USD", min_length=3, max_length=10)
    exchange_rate: Optional[float] = Field(None, gt=0.0)
    freight_cost: Optional[float] = Field(None, ge=0.0)
    freight_currency: Optional[str] = None
    freight_exchange_rate: Optional[float] = Field(None, gt=0.0)
    coverage_clause: str = "ICC_A"
    transport_mode: str = "OCEAN"
    policy_number: Optional[str] = None
    deferral_reason: Optional[str] = None
    remarks: Optional[str] = None


class CargoInsuranceActivateRequest(BaseModel):
    policy_number: Optional[str] = None
    insurance_company_id: Optional[int] = None
    insurance_company_name: Optional[str] = None
    premium_amount: Optional[float] = Field(None, ge=0.0)
    premium_egp: Optional[float] = Field(None, ge=0.0)
    currency: Optional[str] = Field(None, min_length=3, max_length=10)
    exchange_rate: Optional[float] = Field(None, gt=0.0)
    issued_date: Optional[date] = None
    remarks: Optional[str] = None

