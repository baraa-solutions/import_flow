from datetime import datetime, date
from typing import Any, List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator

from modules.common.legacy_rows import LegacyRowTolerantModel, read_model

ShipmentType = Literal["Ocean FCL", "Ocean LCL", "Air"]
TransportMode = Literal["SEA_FCL", "SEA_LCL", "AIR_FREIGHT"]
FreightTerms = Literal["Prepaid", "Collect"]


class ContainerAllocationItem(BaseModel):
    container_type: str = Field(..., description="e.g. 20GP, 40HC, 45HC")
    quantity: float = Field(default=1.0, gt=0.0)
    container_numbers: Optional[List[str]] = Field(default_factory=list)
    seal_numbers: Optional[List[str]] = Field(default_factory=list)
    vgm_weight_kg: Optional[float] = Field(default=0.0)


class BookingChargeItem(BaseModel):
    charge_type: str = Field(..., description="e.g. Sea Freight, THC, VGM Fee, BL Fee, EUR1")
    unit: str = Field(default="Per Container", description="Per Container or Per Shipment")
    quantity: float = Field(default=1.0, gt=0.0)
    container_type: Optional[str] = Field(default=None, description="e.g. 20GP, 40HC, 45HC")
    currency: str = Field(default="USD")
    rate: float = Field(default=0.0, ge=0.0)
    total: float = Field(default=0.0, ge=0.0)
    fx_rate_to_usd: Optional[float] = None
    amount_usd: Optional[float] = None
    charge_category: Optional[str] = Field(
        default=None,
        description="FREIGHT, ORIGIN_LOCAL, DESTINATION_LOCAL, INSURANCE, STORAGE, OTHER",
    )


class AirPackageItem(BaseModel):
    length_cm: float = Field(..., gt=0.0, description="الطول بالسنتيمتر")
    width_cm: float = Field(..., gt=0.0, description="العرض بالسنتيمتر")
    height_cm: float = Field(..., gt=0.0, description="الارتفاع بالسنتيمتر")
    gross_weight_kg: float = Field(default=0.0, ge=0.0, description="الوزن الإجمالي بالكيلوغرام")
    quantity: int = Field(default=1, gt=0, description="عدد الطرود")


class AirWeightCalculationRequest(BaseModel):
    gross_weight_kg: Optional[float] = Field(default=0.0, ge=0.0, description="الوزن الإجمالي بالكيلوغرام")
    length_cm: Optional[float] = Field(default=None, ge=0.0, description="الطول بالسنتيمتر")
    width_cm: Optional[float] = Field(default=None, ge=0.0, description="العرض بالسنتيمتر")
    height_cm: Optional[float] = Field(default=None, ge=0.0, description="الارتفاع بالسنتيمتر")
    quantity: Optional[int] = Field(default=1, ge=1, description="عدد الطرود")
    packages: Optional[List[AirPackageItem]] = Field(default=None, description="قائمة الطرود والأبعاد")


class AirWeightCalculationResponse(BaseModel):
    gross_weight_kg: float = Field(..., description="الوزن الإجمالي الفعلي")
    volumetric_weight_kg: float = Field(..., description="الوزن الحجمي المعتمد دولياً IATA")
    chargeable_weight_kg: float = Field(..., description="الوزن الخاضع للفوترة")
    cbm: float = Field(..., description="الحجم الكلي بالمتر المكعب")
    is_higher_volumetric: bool = Field(..., description="هل الوزن الحجمي أعلى من الوزن الفعلي")
    details: Optional[List[dict]] = Field(default=None, description="تفاصيل الحساب لكل طرد")


class RoutingLegItem(BaseModel):
    leg_sequence: int = Field(..., description="ترتيب مسار الرحلة (1, 2, 3...)")
    leg_type: str = Field(..., description="'Mother Vessel', 'Connecting Vessel', 'Feeder Vessel'")
    pol_port_code: str = Field(..., description="كود ميناء الشحن للمرحلة")
    pol_port_name: str = Field(..., description="اسم ميناء الشحن للمرحلة")
    pod_port_code: str = Field(..., description="كود ميناء الوصول للمرحلة")
    pod_port_name: str = Field(..., description="اسم ميناء الوصول للمرحلة")
    vessel_name: str = Field(..., description="اسم السفينة لهذه المرحلة")
    voyage_number: Optional[str] = Field(None, description="رقم الرحلة")
    service_loop_code: Optional[str] = Field(None, description="كود الخط الملاحي أو الخدمة (مثل EMX, EM1)")
    transit_days: int = Field(..., ge=0, description="مدة الإبحار بالأيام لهذه المرحلة")
    planned_etd: Optional[datetime] = Field(None, description="تاريخ الإبحار المخطط")
    planned_eta: Optional[datetime] = Field(None, description="تاريخ الوصول المخطط")
    dwell_days: Optional[int] = Field(0, ge=0, description="أيام الانتظار بميناء الترانزيت (Dwell Time)")
    transshipment_hub_name: Optional[str] = Field(None, description="اسم ميناء الترانزيت / المحور الوسيط")
    actual_atd: Optional[datetime] = Field(None, description="تاريخ الإبحار الفعلي للمرحلة")
    actual_ata: Optional[datetime] = Field(None, description="تاريخ الوصول الفعلي للمرحلة")
    status: str = Field("Scheduled", description="Scheduled, In Transit, Discharged, Loaded, Completed")


class ConfirmLegScheduleRequest(BaseModel):
    leg_sequence: int = Field(..., description="رقم المرحلة (1, 2, ...)")
    actual_atd: Optional[datetime] = Field(None, description="تاريخ وساعة الإبحار الفعلي للمرحلة")
    actual_ata: Optional[datetime] = Field(None, description="تاريخ وساعة الوصول الفعلي للمرحلة")
    status: Optional[str] = Field(None, description="الحالة المحدثة: Scheduled, In Transit, Discharged, Loaded, Completed")


class ShipmentBookingBase(BaseModel):
    booking_confirmation_no: Optional[str] = None
    bill_of_lading_no: Optional[str] = None
    import_file_id: Optional[int] = None
    rfq_request_id: Optional[int] = None
    scenario_session_id: Optional[int] = None
    scenario_item_id: Optional[int] = None
    scenario_provider_name: Optional[str] = None
    freight_forwarder_id: Optional[int] = None
    freight_forwarder_name: Optional[str] = None
    shipping_line_id: Optional[int] = None
    shipping_line_name: Optional[str] = None
    shipment_type: ShipmentType = "Ocean FCL"
    transport_mode: Literal["SEA_FCL", "SEA_LCL", "AIR_FREIGHT"] = "SEA_FCL"
    master_air_waybill: Optional[str] = None
    house_air_waybill: Optional[str] = None
    flight_number: Optional[str] = None
    airline_code: Optional[str] = None
    airport_terminal_name: Optional[str] = None
    cfs_terminal_name: Optional[str] = None
    stripping_fees_egp: Optional[float] = 0.0
    chargeable_weight_kg: Optional[float] = 0.0

    # Multi-Leg Transshipment Routing
    is_direct_route: bool = True
    routing_legs_data: List[RoutingLegItem] = Field(default_factory=list)
    total_transit_days: Optional[int] = 0

    # Origin Agent Suite
    origin_agent_name: Optional[str] = None
    origin_agent_contact_person: Optional[str] = None
    origin_agent_email: Optional[str] = None
    origin_agent_phone: Optional[str] = None
    empty_pickup_depot: Optional[str] = None

    # Precision Cut-off Suite with Time (HH:mm) and Terminals/Ramps
    vgm_cutoff_date: Optional[datetime] = None
    doc_cutoff_date: Optional[datetime] = None
    fcl_cutoff_date: Optional[datetime] = None
    dg_cutoff_date: Optional[datetime] = None
    earliest_gate_in_date: Optional[datetime] = None
    pol_terminal_name: Optional[str] = None
    pod_terminal_name: Optional[str] = None

    # Port details
    pol_location_id: Optional[int] = None
    pol_name: Optional[str] = None
    pod_location_id: Optional[int] = None
    pod_name: Optional[str] = None

    # Schedule & Dates
    etd: Optional[datetime] = None
    eta: Optional[datetime] = None
    eta_source: Optional[str] = None
    eta_override_reason: Optional[str] = None
    atd: Optional[datetime] = None
    shipped_on_board_date: Optional[date] = None
    departure_delay_days: Optional[int] = 0
    expected_warehouse_days: Optional[int] = 7
    expected_warehouse_arrival_date: Optional[datetime] = None
    transit_time_days: Optional[int] = Field(None, ge=0)
    free_demurrage_days: Optional[int] = Field(None, ge=0)
    cargo_cutoff_date: Optional[datetime] = None
    si_cutoff_date: Optional[datetime] = None
    vessel_name: Optional[str] = None
    voyage_number: Optional[str] = None
    container_release_order_no: Optional[str] = None
    freight_terms: FreightTerms = "Collect"
    container_mismatch_reason: Optional[str] = None
    containers_data: List[ContainerAllocationItem] = Field(default_factory=list)
    cost_charges_data: List[BookingChargeItem] = Field(default_factory=list)
    quotation_details_data: Optional[dict] = Field(default_factory=dict)
    original_freight_cost_usd: float = 0.0
    cost_savings_usd: float = 0.0
    cost_variance_usd: float = 0.0
    savings_notes: Optional[str] = None
    status: str = "Draft"
    owner: Optional[str] = Field(None, description="Defaults to the logged-in user when not sent")
    notes: Optional[str] = None

    @field_validator("transport_mode", mode="before")
    @classmethod
    def validate_transport_mode(cls, v: Any) -> str:
        allowed = ("SEA_FCL", "SEA_LCL", "AIR_FREIGHT")
        if v not in allowed:
            raise ValueError(
                f"نمط الشحن غير صالح: '{v}'. الأنماط المعيارية المعتمدة هي: {', '.join(allowed)}"
            )
        return v


class ShipmentBookingCreate(ShipmentBookingBase):
    pass


class ShipmentBookingUpdate(BaseModel):
    import_file_id: Optional[int] = None
    booking_confirmation_no: Optional[str] = None
    bill_of_lading_no: Optional[str] = None
    rfq_request_id: Optional[int] = None
    scenario_session_id: Optional[int] = None
    scenario_item_id: Optional[int] = None
    scenario_provider_name: Optional[str] = None
    freight_forwarder_id: Optional[int] = None
    freight_forwarder_name: Optional[str] = None
    shipping_line_id: Optional[int] = None
    shipping_line_name: Optional[str] = None
    shipment_type: Optional[ShipmentType] = None
    transport_mode: Optional[Literal["SEA_FCL", "SEA_LCL", "AIR_FREIGHT"]] = None
    master_air_waybill: Optional[str] = None
    house_air_waybill: Optional[str] = None
    flight_number: Optional[str] = None
    airline_code: Optional[str] = None
    airport_terminal_name: Optional[str] = None
    cfs_terminal_name: Optional[str] = None
    stripping_fees_egp: Optional[float] = None
    chargeable_weight_kg: Optional[float] = None

    # Multi-Leg Transshipment Routing
    is_direct_route: Optional[bool] = None
    routing_legs_data: Optional[List[RoutingLegItem]] = None
    total_transit_days: Optional[int] = None

    # Origin Agent Suite
    origin_agent_name: Optional[str] = None
    origin_agent_contact_person: Optional[str] = None
    origin_agent_email: Optional[str] = None
    origin_agent_phone: Optional[str] = None
    empty_pickup_depot: Optional[str] = None

    # Precision Cut-off Suite with Time (HH:mm) and Terminals/Ramps
    vgm_cutoff_date: Optional[datetime] = None
    doc_cutoff_date: Optional[datetime] = None
    fcl_cutoff_date: Optional[datetime] = None
    dg_cutoff_date: Optional[datetime] = None
    earliest_gate_in_date: Optional[datetime] = None
    pol_terminal_name: Optional[str] = None
    pod_terminal_name: Optional[str] = None

    pol_location_id: Optional[int] = None
    pol_name: Optional[str] = None
    pod_location_id: Optional[int] = None
    pod_name: Optional[str] = None
    etd: Optional[datetime] = None
    eta: Optional[datetime] = None
    eta_source: Optional[str] = None
    eta_override_reason: Optional[str] = None
    atd: Optional[datetime] = None
    shipped_on_board_date: Optional[date] = None
    departure_delay_days: Optional[int] = None
    expected_warehouse_days: Optional[int] = None
    expected_warehouse_arrival_date: Optional[datetime] = None
    transit_time_days: Optional[int] = Field(None, ge=0)
    free_demurrage_days: Optional[int] = Field(None, ge=0)
    cargo_cutoff_date: Optional[datetime] = None
    si_cutoff_date: Optional[datetime] = None
    vessel_name: Optional[str] = None
    voyage_number: Optional[str] = None
    container_release_order_no: Optional[str] = None
    freight_terms: Optional[FreightTerms] = None
    container_mismatch_reason: Optional[str] = None
    containers_data: Optional[List[ContainerAllocationItem]] = None
    cost_charges_data: Optional[List[BookingChargeItem]] = None
    quotation_details_data: Optional[dict] = None
    original_freight_cost_usd: Optional[float] = None
    cost_savings_usd: Optional[float] = None
    cost_variance_usd: Optional[float] = None
    savings_notes: Optional[str] = None
    status: Optional[str] = None
    owner: Optional[str] = None
    notes: Optional[str] = None

    @field_validator("transport_mode", mode="before")
    @classmethod
    def validate_transport_mode(cls, v: Any) -> Optional[str]:
        if v is None:
            return None
        allowed = ("SEA_FCL", "SEA_LCL", "AIR_FREIGHT")
        if v not in allowed:
            raise ValueError(
                f"نمط الشحن غير صالح: '{v}'. الأنماط المعيارية المعتمدة هي: {', '.join(allowed)}"
            )
        return v


class ShipmentBookingConfirm(BaseModel):
    booking_confirmation_no: str = Field(..., description="Carrier Booking Confirmation Number (e.g. MSC-CN-9900)")
    vessel_name: Optional[str] = Field(None, description="Vessel Name (e.g. MSC OSCAR)")
    voyage_number: Optional[str] = Field(None, description="Voyage Number (e.g. 2608W)")
    etd: Optional[datetime] = None
    eta: Optional[datetime] = None
    transit_time_days: Optional[int] = Field(None, ge=0)
    free_demurrage_days: Optional[int] = Field(None, ge=0, description="Agreed Free Demurrage Days")
    notes: Optional[str] = None


class ShipmentDepartureConfirm(BaseModel):
    actual_departure_date: datetime = Field(..., description="تاريخ الإبحار الفعلي (ATD)")
    bill_of_lading_no: str = Field(..., min_length=3, max_length=100, description="رقم بوليصة الشحن (B/L Number)")
    revised_eta: Optional[datetime] = Field(None, description="موعد الوصول المتوقع المحدث (Revised ETA)")
    vessel_name: Optional[str] = Field(None, description="اسم الباخرة")
    voyage_number: Optional[str] = Field(None, description="رقم الرحلة")
    shipped_on_board_date: Optional[date] = Field(None, description="تاريخ الشحن على ظهر السفينة (Shipped On Board Date)")
    notes: Optional[str] = None


@read_model
class ShipmentBookingResponse(LegacyRowTolerantModel, ShipmentBookingBase):
    # free_demurrage_days is a nullable column an update may clear (PUT {"free_demurrage_days": null}).
    free_demurrage_days: Optional[int] = None
    shipment_type: Optional[str] = "Ocean FCL"
    transport_mode: Optional[str] = "SEA_FCL"
    master_air_waybill: Optional[str] = None
    house_air_waybill: Optional[str] = None
    flight_number: Optional[str] = None
    airline_code: Optional[str] = None
    airport_terminal_name: Optional[str] = None
    cfs_terminal_name: Optional[str] = None
    stripping_fees_egp: Optional[float] = 0.0
    chargeable_weight_kg: Optional[float] = 0.0
    freight_terms: Optional[str] = "Collect"

    # Multi-Leg Transshipment Routing
    is_direct_route: Optional[bool] = True
    routing_legs_data: Optional[List[RoutingLegItem]] = Field(default_factory=list)
    total_transit_days: Optional[int] = 0

    # Origin Agent Suite
    origin_agent_name: Optional[str] = None
    origin_agent_contact_person: Optional[str] = None
    origin_agent_email: Optional[str] = None
    origin_agent_phone: Optional[str] = None
    empty_pickup_depot: Optional[str] = None

    # Precision Cut-off Suite with Time (HH:mm) and Terminals/Ramps
    vgm_cutoff_date: Optional[datetime] = None
    doc_cutoff_date: Optional[datetime] = None
    fcl_cutoff_date: Optional[datetime] = None
    dg_cutoff_date: Optional[datetime] = None
    earliest_gate_in_date: Optional[datetime] = None
    pol_terminal_name: Optional[str] = None
    pod_terminal_name: Optional[str] = None

    booking_id: int
    booking_code: str
    booking_request_date: Optional[datetime] = None
    booking_confirmation_date: Optional[datetime] = None
    transit_time_days: Optional[int] = 0
    eta_source: Optional[str] = None
    eta_override_reason: Optional[str] = None
    # Amounts: a legacy NULL stays None (never a fabricated 0.0).
    total_freight_cost_usd: Optional[float] = 0.0
    original_freight_cost_usd: Optional[float] = 0.0
    cost_savings_usd: Optional[float] = 0.0
    cost_variance_usd: Optional[float] = 0.0
    savings_notes: Optional[str] = None
    is_active: bool = True
    created_at: datetime
    updated_at: datetime
    created_by: Optional[str] = None
    updated_by: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class ShipmentEtaTrackingLogCreate(BaseModel):
    booking_id: int
    import_file_id: int
    vessel_location: Optional[str] = Field(None, max_length=200, description="موقع الباخرة الحالي أو الميناء الوسيط")
    current_eta: datetime = Field(..., description="موعد الوصول المتوقع المحدث (Current ETA)")
    eta_source: Optional[str] = Field(None, max_length=40, description="مصدر تحديث موعد الوصول (TRACKING / MANUAL / ESTIMATED)")
    eta_override_reason: Optional[str] = Field(None, description="سبب التعديل اليدوي عند التجاوز فوق التتبع (D07)")
    remarks: Optional[str] = Field(None, description="ملاحظات التتبع وحالة الطقس أو مسار الملاحة")


class ConfirmAtaRequest(BaseModel):
    confirmed_ata: datetime = Field(..., description="تاريخ وساعة الوصول الفعلي لميناء الوصول (Actual Time of Arrival)")
    remarks: Optional[str] = Field(None, description="ملاحظات الوصول والربط على الرصيف")


class ShipmentEtaTrackingLogResponse(BaseModel):
    log_id: int
    booking_id: int
    import_file_id: int
    tracking_date: datetime
    vessel_location: Optional[str] = None
    previous_eta: Optional[datetime] = None
    current_eta: datetime
    eta_source: Optional[str] = None
    delay_days: int = 0
    remarks: Optional[str] = None
    is_ata_confirmed: bool = False
    confirmed_ata: Optional[datetime] = None
    created_at: datetime
    created_by: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class EtaSchedulerBookingResult(BaseModel):
    booking_id: int
    booking_code: str
    action: str  # updated, fallback_estimated, unchanged, skipped
    old_eta: Optional[datetime] = None
    new_eta: Optional[datetime] = None
    eta_source: Optional[str] = None
    delta_days: Optional[float] = None
    alert_emitted: bool = False
    reason: Optional[str] = None


class EtaSchedulerRunResponse(BaseModel):
    checked_count: int = 0
    updated_count: int = 0
    fallback_count: int = 0
    unchanged_count: int = 0
    skipped_count: int = 0
    alerts_emitted: int = 0
    threshold_days: float = 1.0
    executed_at: datetime
    results: List[EtaSchedulerBookingResult] = Field(default_factory=list)
