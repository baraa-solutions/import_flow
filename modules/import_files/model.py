"""
SQLAlchemy Models for Import Files Master & Tracking (ملفات الشحنات الاستيرادية)
"""

from datetime import datetime, date, timezone
from decimal import Decimal
from typing import List, Optional
from sqlalchemy import (
    Column,
    Integer,
    String,
    Float,
    Numeric,
    Boolean,
    DateTime,
    Date,
    ForeignKey,
    JSON,
    Text,
    Index,
    CheckConstraint,
    text,
)
from sqlalchemy.orm import relationship

from database.database import Base

# Referenced Models for SQLAlchemy registry
from modules.import_companies.model import ImportCompany
from modules.suppliers.model import Supplier
from modules.external_service_providers.model import ExternalServiceProvider


class ImportFile(Base):
    __tablename__ = "import_files"

    import_file_id = Column(Integer, primary_key=True, index=True)
    import_file_code = Column(String(50), unique=True, index=True, nullable=False)
    custom_file_number = Column(String(50), unique=True, index=True, nullable=True) # e.g. 6701068100

    # Foreign Key References
    company_id = Column(Integer, ForeignKey("import_companies.company_id"), nullable=True, index=True)
    company_name = Column(String(255), nullable=False)
    
    supplier_id = Column(Integer, ForeignKey("suppliers.supplier_id"), nullable=True, index=True)
    supplier_name = Column(String(255), nullable=False)

    broker_id = Column(Integer, ForeignKey("external_service_providers.provider_id"), nullable=True, index=True)
    broker_name = Column(String(255), nullable=True)

    po_number = Column(String(100), nullable=True, index=True) # e.g. PO-1001
    po_ids = Column(JSON, nullable=True) # List of linked PO IDs
    
    pi_number = Column(String(100), nullable=True) # Main PI number e.g. PI-889
    invoices_data = Column(JSON, nullable=True) # List of Proforma/Commercial Invoices: [{"invoice_no": "PI-889", "date": "2026-08-01", "amount": 24500.0, "currency": "USD"}]
    packing_lists_data = Column(JSON, nullable=True) # List of Packing Lists: [{"pl_no": "PL-889", "date": "2026-08-01", "total_packages": 50, "gross_weight_kg": 12000.0, "cbm": 35.5}]
    invoices_count = Column(Integer, nullable=True, default=0)  # CGX-003: عدد الفواتير الفعلي للشحنة
    # CGX-003: آخر mode استُخدم في الاستخراج
    # values: "all_consolidated", "all_detailed", "per_invoice_consolidated", "per_invoice_detailed"
    extraction_preference = Column(String(50), nullable=True, default="all_consolidated")

    project_ids = Column(JSON, nullable=True) # List of linked Project IDs: [1, 2] (Must belong to company_id)
    project_names = Column(String(500), nullable=True)

    # 9 Canonical Shipment Modalities (Axis 1 Architectural Standards):
    # 1. SEA_FCL - Sea Full Container Load
    # 2. SEA_LCL_COMMERCIAL - Sea Less than Container Load (Commercial)
    # 3. SEA_LCL_EXEMPT - Sea Less than Container Load (Exempt / Personal)
    # 4. AIR_COMMERCIAL - Standard Air Freight (Commercial)
    # 5. AIR_EXEMPT - Standard Air Freight (Exempt / Personal)
    # 6. COURIER_COMMERCIAL - Express Courier (Commercial)
    # 7. COURIER_EXEMPT - Express Courier (Exempt / Postal)
    # 8. SEA_BULK - Break Bulk / Dry & Liquid Bulk
    # 9. LAND_ROAD - Cross-Border Road Transport / CMR
    shipment_mode = Column(String(50), nullable=False, default="Sea FCL") # Canonical modalities: SEA_FCL, SEA_LCL_COMMERCIAL, SEA_LCL_EXEMPT, AIR_COMMERCIAL, AIR_EXEMPT, COURIER_COMMERCIAL, COURIER_EXEMPT, SEA_BULK, LAND_ROAD
    shipment_sub_mode = Column(String(50), default="General Air Cargo", nullable=True) # Sub-mode classification aligned with canonical modalities
    courier_operator = Column(String(50), nullable=True) # DHL, FedEx, UPS, Aramex, etc.
    chargeable_divisor = Column(Integer, default=6000, nullable=True) # 5000 or 6000
    acid_requirement = Column(String(50), default="MANDATORY", nullable=True) # MANDATORY, EXEMPT_POSTAL
    acid_exemption_reason = Column(String(255), nullable=True)
    courier_tracking_no = Column(String(100), nullable=True)

    # Air and Land Tracking Columns
    awb_number = Column(String(100), nullable=True, index=True)
    air_release_no = Column(String(100), nullable=True)
    airport_storage_start_date = Column(Date, nullable=True)
    road_cmr_number = Column(String(100), nullable=True)
    border_port_name = Column(String(100), nullable=True)
    incoterm_code = Column(String(20), nullable=False, default="FOB") # FOB, CIF, CFR, etc.
    # Exclusive payment pathway (trade_finance.payment_pathway): ADVANCE_PAYMENT, LC, CAD, OPEN_ACCOUNT.
    # Empty until known (GP-001); locked once an instrument or payment request of the pathway exists.
    # Column-level CHECK (same as migration a7c1e9d3f5b2) so SQLite can still DROP the column on downgrade.
    payment_term = Column(
        String(20),
        CheckConstraint(
            "payment_term IS NULL OR payment_term IN ('ADVANCE_PAYMENT', 'LC', 'CAD', 'OPEN_ACCOUNT')",
            name="payment_term",  # naming convention -> ck_import_files_payment_term
        ),
        nullable=True,
        index=True,
    )
    # Single net FOB valuation snapshot (financial_settlement.fob_valuation_service, Trello qJZNzixC).
    # Written by CLO-01 confirm / CLO-02 approve / revaluation; one snapshot per file. Net FOB excludes the
    # supplier financing markup and commercial discount. fob_currency / fob_foreign_amount / fob_exchange_rate
    # stay NULL for a multi-currency file (fob_total_egp is always the EGP sum). Column-level CHECKs (same as
    # migration c4e8a2f6b1d9) so SQLite can DROP the columns on downgrade.
    fob_currency = Column(String(10), nullable=True)
    fob_foreign_amount = Column(
        Numeric(20, 6), CheckConstraint("fob_foreign_amount IS NULL OR fob_foreign_amount >= 0", name="fob_foreign_amount"),
        nullable=True,
    )
    fob_exchange_rate = Column(
        Numeric(20, 8), CheckConstraint("fob_exchange_rate IS NULL OR fob_exchange_rate > 0", name="fob_exchange_rate"),
        nullable=True,
    )
    fob_total_egp = Column(
        Numeric(20, 6), CheckConstraint("fob_total_egp IS NULL OR fob_total_egp >= 0", name="fob_total_egp"), nullable=True,
    )
    financing_markup_amount = Column(
        Numeric(20, 6),
        CheckConstraint("financing_markup_amount IS NULL OR financing_markup_amount >= 0", name="financing_markup_amount"),
        nullable=True,
    )
    financing_markup_egp = Column(
        Numeric(20, 6),
        CheckConstraint("financing_markup_egp IS NULL OR financing_markup_egp >= 0", name="financing_markup_egp"),
        nullable=True,
    )
    fob_rate_source = Column(String(40), nullable=True)  # FX anchor: SWIFT_REMITTANCE, LC_MARGIN_COVER, ...
    fob_rate_date = Column(Date, nullable=True)
    fob_customs_exchange_rate = Column(Numeric(20, 8), nullable=True)  # customs rate on the Form 46 date
    fob_customs_value_egp = Column(Numeric(20, 6), nullable=True)  # customs FOB base (net FOB x customs rate)
    fob_unrealized_fx_egp = Column(Numeric(20, 6), nullable=True)  # Open Account mark-to-market (reported only)
    fob_valued_at = Column(DateTime, nullable=True)
    fob_valued_by = Column(String(100), nullable=True)
    priority = Column(String(20), nullable=False, default="High") # Low, Medium, High, Critical
    shipment_category = Column(String(50), nullable=False, default="New Purchase") # New Purchase, Repair, Replacement, Sample
    hs_code = Column(String(50), nullable=True) # e.g. 8520
    product_category = Column(String(100), nullable=True) # e.g. أجهزة ومعدات صوتية وأكوستيك
    
    required_eta = Column(Date, nullable=True) # 15-Aug-2026
    file_opening_date = Column(Date, nullable=True, default=date.today) # تاريخ فتح الملف
    selected_scenario = Column(String(100), nullable=True) # e.g. MSC Option

    # Logistics & Freight RFQ Details
    pickup_address = Column(Text, nullable=True) # Factory / Pickup address for EXW
    port_of_loading = Column(String(100), nullable=True) # POL e.g. Shanghai Port, London Gateway, Jeddah
    port_of_discharge = Column(String(100), nullable=True, default="El Dekheila Port (non TMT)") # POD e.g. El Dekheila Port
    cargo_ready_date = Column(Date, nullable=True) # Expected ready date for shipment
    target_free_days = Column(Integer, nullable=True, default=21) # Free time required (e.g. 21 days)
    service_type_preference = Column(String(50), nullable=True, default="Direct") # Direct, Transshipment, Any
    shipping_instructions_notes = Column(Text, nullable=True) # Special requirements e.g. Avoid TMT terminal, 21 days FT

    # Banking & Customs Document Links
    acid_number = Column(String(50), nullable=True, index=True) # e.g. 1987654321098765432
    acid_request_date = Column(Date, nullable=True)
    acid_issue_date = Column(Date, nullable=True)
    acid_expiry_date = Column(Date, nullable=True, index=True)
    acid_execution_days = Column(Integer, nullable=True)
    is_customs_released = Column(Boolean, default=False, nullable=False)
    customs_released_at = Column(DateTime, nullable=True)
    bl_number = Column(String(100), nullable=True, index=True)
    booking_no = Column(String(100), nullable=True, index=True)
    vessel_name = Column(String(200), nullable=True)
    form4_no = Column(String(100), nullable=True)
    form4_request_date = Column(Date, nullable=True)
    form4_received_date = Column(Date, nullable=True)
    form4_execution_days = Column(Integer, nullable=True)
    # Batch 3 Stage 1 (PR-3A / D16): Form 4 classification & exemption gate.
    # Legacy rows default to form4_classification_enforced=False (0) and remain unblocked.
    form4_classification = Column(
        String(20),
        CheckConstraint(
            "form4_classification IS NULL OR form4_classification IN ('SUBJECT', 'EXEMPT', 'EXCEPTED')",
            name="form4_classification",  # naming convention -> ck_import_files_form4_classification
        ),
        nullable=True,
    )
    form4_classification_enforced = Column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("0"),
    )
    form4_exemption_rule_code = Column(String(80), nullable=True, index=True)
    form4_exception_reason = Column(Text, nullable=True)
    form4_classified_by = Column(String(100), nullable=True)
    form4_classified_at = Column(DateTime, nullable=True)
    swift_no = Column(String(100), nullable=True)
    form46_no = Column(String(100), nullable=True)
    form46_date = Column(DateTime, nullable=True)
    form46_status = Column(String(50), nullable=True) # REGISTERED, PENDING
    cargox_envelope_id = Column(Integer, nullable=True, index=True)
    cargox_envelope_code = Column(String(100), nullable=True, index=True)
    cargox_envelope_status = Column(String(50), nullable=True)
    cargox_transferred_at = Column(DateTime, nullable=True)
    is_mock = Column(Boolean, default=False, server_default=text("0"), nullable=False)
    is_simulated = Column(Boolean, default=False, server_default=text("0"), nullable=False)
    original_documents_status = Column(String(50), nullable=True) # FULLY_RECEIVED, PARTIALLY_RECEIVED, IN_TRANSIT, FULLY_VERIFIED
    original_documents_received_at = Column(DateTime, nullable=True)
    original_documents_courier_no = Column(String(100), nullable=True)
    original_documents_session_code = Column(String(50), nullable=True)
    customs_broker_delegation_no = Column(String(100), nullable=True)
    customs_broker_delegated_at = Column(DateTime, nullable=True)
    customs_broker_authorization_status = Column(String(50), nullable=True)
    delivery_order_no = Column(String(100), nullable=True)
    delivery_order_date = Column(DateTime, nullable=True)
    delivery_order_expiry_date = Column(DateTime, nullable=True)
    delivery_order_status = Column(String(50), nullable=True) # PAID_AND_RECEIVED, PENDING, EXPIRED
    customs_duty_paid_amount = Column(Numeric(20, 6), default=Decimal("0"))
    customs_duty_receipt_no = Column(String(100), nullable=True)
    customs_duty_sadad_no = Column(String(100), nullable=True)
    customs_duty_payment_date = Column(DateTime, nullable=True)
    customs_duty_payment_status = Column(String(50), nullable=True) # PAID, PENDING
    customs_release_permit_no = Column(String(100), nullable=True)
    customs_release_type = Column(String(100), nullable=True)
    customs_release_officer = Column(String(255), nullable=True)
    customs_gate_pass_no = Column(String(100), nullable=True)
    total_clearance_expenses_egp = Column(Numeric(20, 6), default=Decimal("0"))
    clearance_invoices_status = Column(String(50), default="Pending Invoices", nullable=True)
    inland_transport_status = Column(String(50), default="NOT_BOOKED", nullable=True) # NOT_BOOKED, BOOKED, IN_TRANSIT, ARRIVED, COMPLETED
    inland_transport_booking_no = Column(String(100), nullable=True)
    inland_carrier_name = Column(String(255), nullable=True)
    inland_truck_plate_no = Column(String(50), nullable=True)
    inland_driver_name = Column(String(100), nullable=True)
    inland_driver_phone = Column(String(50), nullable=True)
    inland_transport_cost_egp = Column(Numeric(20, 6), default=Decimal("0"))
    inland_departure_date = Column(DateTime, nullable=True)
    inland_expected_arrival_date = Column(DateTime, nullable=True)
    inland_actual_arrival_date = Column(DateTime, nullable=True)
    empty_containers_returned_at = Column(DateTime, nullable=True)
    empty_containers_return_status = Column(String(50), nullable=True) # ALL_RETURNED, PARTIALLY_RETURNED, PENDING_RETURN
    empty_containers_eir_numbers = Column(String(255), nullable=True)
    empty_containers_depot_name = Column(String(255), nullable=True)

    # Financial Settlement (Stage 9: Landed Cost & File Closure - CLO-01 & CLO-02)
    financial_settlement_status = Column(String(50), default="PENDING_SETTLEMENT", nullable=True) # PENDING_SETTLEMENT, INVOICES_SETTLED, COST_ALLOCATED, CLOSED
    financial_settlement_date = Column(Date, nullable=True)
    financial_settlement_invoices_count = Column(Integer, default=0, nullable=True)
    financial_settlement_total_egp = Column(Numeric(20, 6), default=Decimal("0"), nullable=True)
    financial_settlement_fx_snapshot = Column(JSON, nullable=True)  # Confirmed CLO-01 FX rates (exact Decimal strings)
    actual_landed_cost_total_egp = Column(Numeric(20, 6), default=Decimal("0"), nullable=True)
    actual_landed_cost_markup_factor = Column(Numeric(20, 8), default=None, nullable=True)
    actual_landed_cost_variance_egp = Column(Numeric(20, 6), default=Decimal("0"), nullable=True)
    actual_landed_cost_variance_pct = Column(Numeric(20, 8), default=Decimal("0"), nullable=True)
    actual_landed_cost_calculated_at = Column(DateTime, nullable=True)

    # Comprehensive Shipment Dossier Export (Stage 9: Landed Cost & File Closure - CLO-03)
    dossier_exported_at = Column(DateTime, nullable=True)
    dossier_exported_by = Column(String(100), nullable=True)
    reopened_after_export = Column(Boolean, default=False, server_default=text("0"), nullable=False)

    estimated_cost = Column(Numeric(20, 6), nullable=False, default=Decimal("0")) # 24500.0
    estimated_cost_currency = Column(String(10), nullable=False, default="USD") # USD, EUR, EGP, etc.

    # Formulas & Stage Tracking
    current_module = Column(String(100), nullable=False, default="BP-001 Receive Purchase Order", index=True)
    current_stage = Column(String(100), nullable=False, default="Phase 1 - Planning & Feasibility", index=True)
    progress_percent = Column(Float, nullable=True, default=10.0) # 0 to 100
    next_action = Column(String(255), nullable=False, default="Review Proforma Invoice & Packing List")
    
    # Dynamic Lifecycle Controls (Start from any stage, Hold/Pause, and Skipped stages)
    initial_starting_stage = Column(String(100), default="Phase 1 - Planning & Feasibility", nullable=True)
    initial_starting_step = Column(String(50), default="STEP_01", nullable=True)
    paused_at_stage = Column(String(100), nullable=True)
    paused_at_step = Column(String(50), nullable=True)
    hold_reason = Column(Text, nullable=True)
    hold_date = Column(DateTime, nullable=True)
    skipped_stages = Column(JSON, default=list, nullable=True) # e.g. ["STEP_01", "STEP_06"]
    hold_reason_code = Column(String(50), nullable=True)  # HOLD_REASON enum code (hold_reason keeps the label/text)

    # Single-language storage: structured tracking next to the legacy English text columns
    current_step_code = Column(String(50), nullable=True)  # e.g. STEP_13
    current_phase_id = Column(Integer, nullable=True, index=False)  # 1..6
    current_stage_code = Column(String(50), nullable=True)  # PHASE_n or a special STAGE code (CUSTOMS_RELEASED)
    next_action_code = Column(String(80), nullable=True)  # NA_* system message code
    next_action_params = Column(JSON, nullable=True)

    status = Column(String(50), nullable=False, default="Open", index=True) # Open, In Progress, On Hold, Closed, Archived
    owner = Column(String(100), nullable=False, default="Kamal") # Operational owner e.g. Kamal
    notes = Column(Text, nullable=True)

    closure_reason = Column(Text, nullable=True)
    closed_at_phase = Column(String(100), nullable=True)

    # Audit Trail
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False, index=True)
    created_by = Column(String(100), default="System", nullable=False)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc), nullable=False)
    updated_by = Column(String(100), default="System", nullable=False)
    # Optimistic Locking (C2-T31)
    version = Column(Integer, default=1, server_default=text("1"), nullable=False)
    # Gap G-05: New files created after rule rollout have po_linkage_enforced=True;
    # legacy pre-migration rows default to 0 (False) and remain exempted.
    po_linkage_enforced = Column(Boolean, default=False, server_default=text("0"), nullable=False)

    # Traceability & Cloning (UX-CLONE-011)
    cloned_from_id = Column(Integer, ForeignKey("import_files.import_file_id"), nullable=True)
    cloned_from_code = Column(String(50), nullable=True)

    # Partial Shipments Linkage (DEV-OPS-04)
    parent_import_file_id = Column(Integer, ForeignKey("import_files.import_file_id"), nullable=True)
    parent_file_code = Column(String(50), nullable=True)
    is_partial_shipment = Column(Boolean, default=False, server_default=text("0"), nullable=False)

    # Egyptian Customs Statutory & Marine Insurance Gate
    is_uninsured = Column(Boolean, default=False, server_default=text("0"), nullable=False)
    deemed_insurance_rate = Column(Numeric(20, 8), default=Decimal("0.005"), server_default=text("0.005"), nullable=False)
    deemed_insurance_amount_egp = Column(Numeric(20, 6), default=Decimal("0"), server_default=text("0.0"), nullable=False)

    __table_args__ = (
        Index("idx_import_files_current_phase_id", "current_phase_id"),
        Index("idx_import_files_parent_id", "parent_import_file_id"),
        Index("idx_import_files_search_comp", "company_id", "supplier_id", "hs_code"),
    )


    # Relationships
    company = relationship("ImportCompany", foreign_keys=[company_id])
    supplier = relationship("Supplier", foreign_keys=[supplier_id])
    parent_file = relationship(
        "ImportFile",
        remote_side=[import_file_id],
        backref="child_partial_files",
        foreign_keys=[parent_import_file_id],
    )

    @property
    def modality(self) -> str:
        """Returns canonical modality code (Axis 1 Architectural Standards)."""
        mode = (self.shipment_mode or "").strip().upper().replace(" ", "_").replace("-", "_")
        canonical_set = {
            "SEA_FCL", "SEA_LCL", "SEA_LCL_COMMERCIAL", "SEA_LCL_EXEMPT",
            "AIR_EXEMPT", "AIR_COMMERCIAL", "COURIER_EXEMPT", "COURIER_COMMERCIAL",
            "SEA_BULK", "LAND_ROAD"
        }
        if mode in canonical_set:
            return mode
        if "BULK" in mode:
            return "SEA_BULK"
        if "ROAD" in mode or "LAND" in mode or "CMR" in mode:
            return "LAND_ROAD"
        if "COURIER" in mode or "EXPRESS" in mode or bool(self.courier_operator):
            return "COURIER_EXEMPT" if self.acid_requirement == "EXEMPT_POSTAL" else "COURIER_COMMERCIAL"
        if "AIR" in mode:
            return "AIR_EXEMPT" if self.acid_requirement == "EXEMPT_POSTAL" else "AIR_COMMERCIAL"
        if "LCL" in mode:
            return "SEA_LCL_EXEMPT" if "EXEMPT" in mode else "SEA_LCL"
        return "SEA_FCL"

    @modality.setter
    def modality(self, value: str) -> None:
        if value:
            self.shipment_mode = value


