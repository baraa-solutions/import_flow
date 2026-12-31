from typing import Optional, Dict, Any, List
from datetime import date, datetime
from pydantic import BaseModel, ConfigDict, Field
from modules.common.legacy_rows import LegacyRowTolerantModel, read_model

class ClosureChecklistSchema(BaseModel):
    """Client checklist: stored on drafts for the record only. It never gates the final close (the server
    evaluates the gate itself) and a missing key is unknown, never "done"."""
    docs_verified: Optional[bool] = None
    customs_cleared: Optional[bool] = None
    warehouse_received: Optional[bool] = None
    landed_cost_settled: Optional[bool] = None
    tasks_closed: Optional[bool] = None
    dossier_exported: Optional[bool] = None
    empty_containers_returned: Optional[bool] = None

class FileClosureCreate(BaseModel):
    version: Optional[int] = Field(None, ge=1, description="Expected record version when updating an existing closure record")
    import_file_id: int
    closure_checklist: ClosureChecklistSchema = Field(default_factory=ClosureChecklistSchema)
    auditor_name: Optional[str] = Field(None, description="[Deprecated] Acting user is taken from the token")
    archive_location: str = "Digital Archive Vault - 2026"
    archival_notes: Optional[str] = None
    is_draft: bool = False
    override_reason: Optional[str] = None
    expected_resolution_date: Optional[date] = None
    # D25 audited policy override fields (optional; NEVER overrides D01 po_installments_open)
    manager_override: bool = False
    follow_up_owner: Optional[str] = None
    follow_up_due_date: Optional[date] = None

class FileClosureUpdate(BaseModel):
    version: Optional[int] = Field(None, ge=1, description="Expected record version for optimistic locking")
    closure_checklist: Optional[ClosureChecklistSchema] = None
    auditor_name: Optional[str] = None
    archive_location: Optional[str] = None
    archival_notes: Optional[str] = None
    status: Optional[str] = None

@read_model
class FileClosureResponse(LegacyRowTolerantModel):
    closure_id: int
    closure_code: str
    import_file_id: int
    closure_checklist: Optional[Dict[str, Optional[bool]]] = Field(default_factory=dict)
    auditor_name: Optional[str] = "Internal Auditor"
    archive_location: Optional[str] = "Digital Archive Vault - 2026"
    archival_notes: Optional[str] = None
    status: Optional[str] = "Closed"
    pending_items: Optional[List[str]] = Field(default_factory=list)
    override_reason: Optional[str] = None
    overridden_by: Optional[str] = None
    expected_resolution_date: Optional[date] = None
    closure_level: Optional[str] = "FULL"
    is_active: bool = True
    version: int = 1
    closed_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    created_by: Optional[str] = "System"
    updated_at: Optional[datetime] = None
    updated_by: Optional[str] = "System"

    model_config = ConfigDict(from_attributes=True)


# ============================================================
# CLO-03: Comprehensive Shipment Dossier Export Schemas
# ============================================================

class DossierSectionSummary(BaseModel):
    section_code: str
    section_name_en: str
    section_name_ar: str
    status: str  # COMPLETED, IN_PROGRESS, PENDING, NOT_APPLICABLE
    status_ar: str
    details: Dict[str, Any] = Field(default_factory=dict)


class OriginAgentDossier(BaseModel):
    origin_agent_name: Optional[str] = None
    contact_person: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    empty_pickup_depot: Optional[str] = None


class CutOffDatesDossier(BaseModel):
    doc_cutoff_date: Optional[str] = None
    vgm_cutoff_date: Optional[str] = None
    fcl_cutoff_date: Optional[str] = None
    dg_cutoff_date: Optional[str] = None
    earliest_gate_in_date: Optional[str] = None


class MultiLegScheduleItem(BaseModel):
    leg_number: int = 1
    leg_type: str = "Mother Vessel"
    from_port: Optional[str] = None
    to_port: Optional[str] = None
    vessel_name: Optional[str] = None
    voyage_number: Optional[str] = None
    planned_departure: Optional[str] = None
    planned_arrival: Optional[str] = None
    actual_departure: Optional[str] = None
    actual_arrival: Optional[str] = None
    delay_days: int = 0
    status: str = "SCHEDULED"
    status_ar: str = "مجدول"


class CarrierBookingDossier(BaseModel):
    booking_id: Optional[int] = None
    booking_code: Optional[str] = None
    booking_confirmation_no: Optional[str] = None
    bill_of_lading_no: Optional[str] = None
    shipping_line_name: Optional[str] = None
    freight_forwarder_name: Optional[str] = None
    shipment_type: Optional[str] = None
    transport_mode: Optional[str] = None
    is_direct_route: bool = True
    pol_name: Optional[str] = None
    pol_terminal_name: Optional[str] = None
    pod_name: Optional[str] = None
    pod_terminal_name: Optional[str] = None
    etd: Optional[str] = None
    eta: Optional[str] = None
    atd: Optional[str] = None
    ata: Optional[str] = None
    vessel_name: Optional[str] = None
    voyage_number: Optional[str] = None
    origin_agent: Optional[OriginAgentDossier] = None
    cut_offs: Optional[CutOffDatesDossier] = None
    multi_leg_schedule: List[MultiLegScheduleItem] = Field(default_factory=list)


class PeriodicTrackingDossier(BaseModel):
    tracking_id: Optional[int] = None
    last_follow_up_at: Optional[str] = None
    next_follow_up_due: Optional[str] = None
    sla_status: str = "OVERDUE"
    sla_badge: str = "🔴"
    sla_hours: Optional[float] = None
    total_schedule_drift_days: int = 0
    current_location_status: Optional[str] = None
    equipment_handling_facility: Optional[str] = None
    latest_move: Optional[str] = None
    iso_type: Optional[str] = None
    container_number: Optional[str] = None
    carrier_deep_link: Optional[str] = None
    remarks: Optional[str] = None


class SiteDeliveryEngineDossier(BaseModel):
    estimated_on_site_arrival: Optional[str] = None
    pod_eta: Optional[str] = None
    bank_form4_days: int = 5
    customs_clearance_days: int = 7
    inland_transport_days: int = 1
    total_buffer_days: int = 13
    formula: str = "POD ETA + 5 (Form 4) + 7 (Customs Clearance) + 1 (Inland Transport) = POD ETA + 13 days"
    drift_days_from_baseline: Optional[int] = None


class ComprehensiveShipmentDossierResponse(BaseModel):
    import_file_id: int
    import_file_code: str
    custom_file_number: Optional[str] = None
    status: str
    current_stage: str
    current_module: str
    progress_percent: float
    next_action: str
    owner: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    dossier_exported_at: Optional[datetime] = None
    dossier_exported_by: Optional[str] = None

    # Party information
    company_id: Optional[int] = None
    company_name: str
    supplier_id: Optional[int] = None
    supplier_name: str
    broker_id: Optional[int] = None
    broker_name: Optional[str] = None

    # Cargo & Shipping Specifications
    shipment_mode: str
    incoterm_code: str
    shipment_category: str
    priority: str
    commodity: Optional[str] = None
    port_of_loading: Optional[str] = None
    port_of_discharge: Optional[str] = None
    total_packages: int = 0
    gross_weight_kg: float = 0.0
    net_weight_kg: Optional[float] = None
    total_cbm: float = 0.0
    target_free_days: int = 0

    # Purchase Orders & FOB values
    purchase_orders: List[Dict[str, Any]] = Field(default_factory=list)
    pos_count: int = 0
    invoices_count: int = 0
    fob_by_currency: Dict[str, float] = Field(default_factory=dict, description="FOB sums grouped by currency code")
    total_fob_fc: Optional[float] = Field(None, description="null when multi-currency or unknown currency")
    total_fob_egp: Optional[float] = Field(None, description="null when no customs exchange rate is configured or unknown currency")
    fob_currency: Optional[str] = Field(None, description="null when multi-currency or unknown currency")
    fob_source: Optional[str] = Field(None, description="'PO' when from purchase orders, 'ESTIMATE' when from estimated cost, null when missing")
    items_count: int = 0
    items_detail: List[Dict[str, Any]] = Field(default_factory=list)

    # Official Documentation & Clearances
    acid_number: Optional[str] = None
    acid_issue_date: Optional[str] = None
    acid_expiry_date: Optional[str] = None
    form4_no: Optional[str] = None
    form4_date: Optional[str] = None
    swift_no: Optional[str] = None
    form46_no: Optional[str] = None
    form46_date: Optional[str] = None
    form46_status: Optional[str] = None
    cargox_envelope_id: Optional[str] = None
    cargox_transferred_at: Optional[str] = None

    # Customs Clearance
    customs_declaration_no: Optional[str] = None
    customs_channel: Optional[str] = None
    customs_office: Optional[str] = None
    customs_duty_amount: float = 0.0
    vat_amount: float = 0.0
    schedule_tax_amount: float = 0.0
    total_customs_paid: float = 0.0
    customs_release_permit_no: Optional[str] = None
    customs_released_at: Optional[str] = None

    # Transportation & Inbound
    inland_carrier_name: Optional[str] = None
    inland_truck_plate_no: Optional[str] = None
    inland_driver_name: Optional[str] = None
    inland_actual_arrival_date: Optional[str] = None
    warehouse_grn_code: Optional[str] = None
    warehouse_name: Optional[str] = None
    warehouse_accepted_qty: int = 0
    warehouse_shortage_qty: int = 0
    warehouse_damaged_qty: int = 0
    empty_containers_returned_at: Optional[str] = None
    empty_containers_eir_numbers: Optional[str] = None

    # Financial Settlement & Actual Landed Cost Breakdown
    financial_settlement_status: Optional[str] = None
    financial_settlement_invoices_count: int = 0
    financial_settlement_total_egp: float = 0.0
    actual_landed_cost_total_egp: float = 0.0
    actual_landed_cost_markup_factor: Optional[float] = None
    actual_landed_cost_variance_egp: float = 0.0
    actual_landed_cost_variance_pct: float = 0.0
    actual_landed_cost_calculated_at: Optional[datetime] = None

    # Structured 10-Phase Sections Dossier
    sections: List[DossierSectionSummary] = Field(default_factory=list)
    closure_readiness: Dict[str, bool] = Field(default_factory=dict)
    summary_notes: Optional[str] = None

    # Enhanced Master Dossier Details
    containers: List[Dict[str, Any]] = Field(default_factory=list, description="Container loading and seal details (liner_seal_no, customs_seal_no)")
    fx_reconciliation: Optional[Dict[str, Any]] = Field(None, description="Customs vs commercial bank FX reconciliation")
    timeline_events: List[Dict[str, Any]] = Field(default_factory=list, description="Chronological timeline events with SLA differences")
    eta_revisions_log: List[Dict[str, Any]] = Field(default_factory=list, description="Historical log of ETA tracking changes and arrival drifts")
    cargo_physical_summary: Optional[Dict[str, Any]] = Field(None, description="Physical KPI breakdown (CBM, weights, invoice/PO counts)")
    similar_past_shipments: List[Dict[str, Any]] = Field(default_factory=list, description="Historical similar matching shipments with cost and time variance")
    recurring_patterns: List[Dict[str, Any]] = Field(default_factory=list, description="Recurring operational patterns discovered for supplier, line, or port")
    institutional_knowledge: Optional[Dict[str, Any]] = Field(None, description="Matched institutional knowledge, alerts, and operational patterns")
    smart_reference_card: Optional[Dict[str, Any]] = Field(None, description="Comprehensive 5-dimension smart shipment reference card")
    smart_recommendation: Optional[str] = Field(None, description="Container and freight mode recommendation reason string")
    packing_lists: List[Dict[str, Any]] = Field(default_factory=list, description="Detailed itemized packing list records and packages")

    # Confirmed Carrier Booking & 72-Hour Tracking Pulse SLA Hub
    carrier_booking: Optional[CarrierBookingDossier] = None
    carrier_booking_details: Optional[Dict[str, Any]] = None
    periodic_tracking: Optional[PeriodicTrackingDossier] = None
    periodic_tracking_summary: Optional[Dict[str, Any]] = None
    multi_leg_schedule: List[Dict[str, Any]] = Field(default_factory=list)
    site_delivery_engine: Optional[SiteDeliveryEngineDossier] = None
    site_delivery_calculation: Optional[Dict[str, Any]] = None

    model_config = ConfigDict(from_attributes=True)


class DossierExportConfirmRequest(BaseModel):
    import_file_id: int
    exported_by: Optional[str] = Field(None, description="[Deprecated] Acting user is taken from the token")
    export_format: str = Field("PDF & Excel Full Bundle", description="Exported format e.g. PDF, Excel, Full Bundle")
    notes: Optional[str] = None


class DossierExportConfirmResponse(BaseModel):
    success: bool
    import_file_id: int
    import_file_code: str
    dossier_exported_at: datetime
    dossier_exported_by: str
    progress_percent: float
    current_stage: str
    current_module: str
    next_task_code: str
    next_task_title: str
    message: str


# ============================================================
# CLO-04: Official File Closure & Digital Archive Schemas
# ============================================================

class ClosurePrecheckResponse(BaseModel):
    import_file_id: int
    import_file_code: str
    company_name: str
    supplier_name: str
    can_close: bool
    blocking_reasons: List[str] = Field(default_factory=list)
    blocking_keys: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    checklist_status: Dict[str, bool] = Field(default_factory=dict)
    actual_landed_cost_egp: float = 0.0
    actual_markup_factor: Optional[float] = None
    dossier_exported_at: Optional[datetime] = None
    dossier_exported_by: Optional[str] = None
    empty_containers_returned_at: Optional[datetime] = None
    certificate_code_preview: str
    requires_pending_override: bool = False
    suggested_status: str = "Closed"
    open_supplier_refunds: List[Dict[str, Any]] = Field(default_factory=list)


class OfficialClosureCertificateResponse(BaseModel):
    success: bool
    closure_id: int
    closure_code: str
    import_file_id: int
    import_file_code: str
    company_name: str
    supplier_name: str
    auditor_name: str
    archive_location: str
    archival_notes: Optional[str] = None
    closed_at: datetime
    status: str
    progress_percent: float
    current_stage: str
    current_module: str
    next_action: str
    message: str
    pending_items: List[str] = Field(default_factory=list)
    override_reason: Optional[str] = None
    overridden_by: Optional[str] = None
    expected_resolution_date: Optional[date] = None
    closure_level: str = "FULL"

    model_config = ConfigDict(from_attributes=True)


# ============================================================
# CLO-05: 36-Date Lifecycle Audit Timeline Schemas
# ============================================================

class MilestoneAuditItem(BaseModel):
    seq: int
    code: str
    name_ar: str
    name_en: str
    phase_number: int
    planned_date: Optional[str] = None
    actual_date: Optional[str] = None
    variance_days: int = 0
    tat_display: Optional[str] = None
    status: str = "PENDING"
    notes: Optional[str] = None
    is_critical_watchpoint: bool = False


class VesselTrackingPulseItem(BaseModel):
    update_seq: int
    tracking_date: str
    vessel_location: str
    current_eta: str
    delay_days: int = 0
    remarks: Optional[str] = None
    is_ata_confirmed: bool = False


class FinancialRadarSummary(BaseModel):
    port_storage_start_date: Optional[str] = None
    port_storage_free_days: int = 5
    port_storage_days_remaining: Optional[int] = None
    port_storage_status: str = "SAFE"
    demurrage_start_date: Optional[str] = None
    demurrage_free_days: int = 14
    demurrage_days_remaining: Optional[int] = None
    demurrage_status: str = "SAFE"
    expected_warehouse_delivery_date: Optional[str] = None
    actual_warehouse_delivery_date: Optional[str] = None
    warehouse_variance_days: Optional[int] = None
    status_overall: str = "SAFE"


class ShipmentAuditRevisionItem(BaseModel):
    log_id: int
    entity_type: str
    entity_id: int
    action: str
    field_name: Optional[str] = None
    old_values: Optional[str] = None
    new_values: Optional[str] = None
    reason_code: Optional[str] = None
    reason_note: Optional[str] = None
    changes_summary: Optional[str] = None
    performed_by: Optional[str] = None
    performed_at: Optional[str] = None


class ShipmentAuditTimelineResponse(BaseModel):
    import_file_id: int
    import_file_code: str
    custom_file_number: Optional[str] = None
    company_name: str
    supplier_name: str
    shipping_line_name: Optional[str] = None
    bill_of_lading_no: Optional[str] = None
    port_of_loading: Optional[str] = None
    port_of_discharge: Optional[str] = None
    containers_summary: Optional[str] = None
    status: str = "Open"
    financial_radar: FinancialRadarSummary
    milestones: List[MilestoneAuditItem] = Field(default_factory=list)
    vessel_tracking_pulse: List[VesselTrackingPulseItem] = Field(default_factory=list)
    audit_revisions: List[ShipmentAuditRevisionItem] = Field(default_factory=list)
    meeting_directives: Optional[str] = None


class UpdateMeetingDirectivesPayload(BaseModel):
    meeting_directives: str

