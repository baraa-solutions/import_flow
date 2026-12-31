from datetime import datetime, timezone
from decimal import Decimal
from sqlalchemy import (
    Column,
    Date,
    Index,
    Integer,
    Numeric,
    UniqueConstraint,
    String,
    Boolean,
    DateTime,
    ForeignKey,
    Float,
    JSON,
    Text,
    text,
)
from sqlalchemy.orm import relationship
from database.database import Base

# Referenced models for SQLAlchemy registry
from modules.import_files.model import ImportFile

class LandedCostSettlementRecord(Base):
    """
    Phase 9 Financial Settlement & Landed Cost Engine Model (BP-036 to BP-039)
    Tracks expense invoices (freight, customs duties, brokerage, local transport, storage),
    allocates costs by Value/Weight/Volume/Equal, and calculates unit landed cost and markup factor per item line.
    """
    __tablename__ = "financial_settlement_records"
    __table_args__ = (
        Index(
            "uq_fs_records_active_file",
            "import_file_id",
            unique=True,
            sqlite_where=text("is_active = 1"),
        ),
    )

    settlement_id = Column(Integer, primary_key=True, index=True)
    settlement_code = Column(String(50), unique=True, index=True, nullable=False) # e.g. LCS-2026-0001

    import_file_id = Column(Integer, ForeignKey("import_files.import_file_id"), nullable=False)
    incoterm_code = Column(String(20), default="FOB", nullable=False) # FOB, CIF, CFR, EXW, DDP, etc.
    # Schema: [{"invoice_no": "INV-100", "category": "Freight", "provider_name": "Maersk", "currency": "USD", "amount_fx": 1000.0, "exchange_rate": 50.0, "amount_egp": 50000.0, "allocation_rule": "Volume-Based"}]
    expense_invoices = Column(JSON, default=list, nullable=False)
    
    total_fob_egp = Column(Numeric(20, 6), default=Decimal("0"), nullable=False)
    total_expenses_egp = Column(Numeric(20, 6), default=Decimal("0"), nullable=False)
    total_landed_cost_egp = Column(Numeric(20, 6), default=Decimal("0"), nullable=False)
    average_markup_factor = Column(Numeric(20, 8), default=Decimal("1"), nullable=False)

    # BP-038 & BP-039 Item Landed Cost Breakdown JSON
    # Schema: [{"item_code": "ITM-001", "item_name": "Steel Valves", "qty": 100, "fob_unit_egp": 100.0, "fob_total_egp": 10000.0, "allocated_freight_egp": 2000.0, "allocated_customs_egp": 1400.0, "allocated_clearance_egp": 500.0, "allocated_transport_egp": 300.0, "allocated_other_egp": 100.0, "total_landed_cost_egp": 14300.0, "unit_landed_cost_egp": 143.0, "markup_factor": 1.43}]
    item_landed_costs = Column(JSON, default=list, nullable=False)

    status = Column(String(50), default="Draft", index=True) # Draft, Expenses Logged, Calculated, Approved, Closed
    accountant_name = Column(String(100), default="Kamal", nullable=False)
    notes = Column(Text, nullable=True)

    is_active = Column(Boolean, default=True, index=True)
    deleted_at = Column(DateTime, nullable=True)
    deleted_by = Column(String(100), nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    created_by = Column(String(100), default="System")
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))
    updated_by = Column(String(100), default="System")
    # Optimistic Locking (C2-T31)
    version = Column(Integer, default=1, server_default=text("1"), nullable=False)

    # Relationships
    import_file = relationship("ImportFile", backref="financial_settlement_records")


# Tax codes of the withholding tax (deduction at source) taken from customs broker / port invoices and from
# inland transport invoices. Rates live in tax_rates (seeded by MasterDataSyncService.sync_tax_rates).
WHT_CLEARANCE_SERVICES = "WHT_CLEARANCE_SERVICES"
WHT_TRANSPORT_SERVICES = "WHT_TRANSPORT_SERVICES"

# Code-first expense classification for customs broker categories (ACC2-T02 / F02, F03).
# Prevents keyword matching on legacy Arabic labels (e.g. 'نولون' or 'شحن') from misclassifying port dues or stevedoring into Freight.
# Specialized Airport & CFS cost items (Axis 4 Financial & Landed Cost)
SPECIALIZED_AIRPORT_CFS_CATEGORIES = {
    "AIRPORT_HANDLING": {
        "ar": "رسوم مناولة المطار",
        "en": "Airport Handling Fees",
        "bucket": "Clearance & Port",
        "odoo": "Clearance",
        "default_rule": "Weight-Based",
    },
    "AIRPORT_XRAY": {
        "ar": "رسوم الفحص وتمرير الأشعة",
        "en": "Airport X-Ray & Inspection",
        "bucket": "Clearance & Port",
        "odoo": "Clearance",
        "default_rule": "Weight-Based",
    },
    "AIRPORT_STORAGE": {
        "ar": "أرضيات قرية البضائع بالمطار",
        "en": "Airport Cargo Storage",
        "bucket": "Demurrage & Storage",
        "odoo": "Demurrage",
        "default_rule": "Volume-Based",
    },
    "AIR_RELEASE_FEE": {
        "ar": "مصاريف إذن التسليم الجوي",
        "en": "Air Delivery Order Fee",
        "bucket": "Clearance & Port",
        "odoo": "Clearance",
        "default_rule": "Equal",
    },
    "CFS_STRIPPING_FEE": {
        "ar": "رسوم الفرز بمحطة الحاويات",
        "en": "CFS Stripping & Deconsolidation",
        "bucket": "Clearance & Port",
        "odoo": "Clearance",
        "default_rule": "Volume-Based",
    },
    "CFS_STORAGE_FEE": {
        "ar": "أرضيات مستودع الفرز الجمركي",
        "en": "CFS Warehouse Storage",
        "bucket": "Demurrage & Storage",
        "odoo": "Demurrage",
        "default_rule": "Volume-Based",
    },
}

CLEARANCE_CATEGORY_BUCKET = {
    "BROKER_FEES": "Clearance & Port",
    "PORT_DUES_WHARFAGE": "Clearance & Port",
    "STEVEDORING_HANDLING": "Clearance & Port",
    "INSPECTION_WEIGHING": "Clearance & Port",
    "LABORATORY_TESTING": "Clearance & Port",
    "STORAGE_DEMURRAGE": "Demurrage & Storage",
    "OTHER_CLEARANCE": "Clearance & Port",
    # Specialized airport & CFS items:
    "AIRPORT_HANDLING": "Clearance & Port",
    "AIRPORT_XRAY": "Clearance & Port",
    "AIRPORT_STORAGE": "Demurrage & Storage",
    "AIR_RELEASE_FEE": "Clearance & Port",
    "CFS_STRIPPING_FEE": "Clearance & Port",
    "CFS_STORAGE_FEE": "Demurrage & Storage",
}

CLEARANCE_CATEGORY_ODOO = {
    code: "Demurrage" if bucket == "Demurrage & Storage" else "Clearance"
    for code, bucket in CLEARANCE_CATEGORY_BUCKET.items()
}


class TaxRate(Base):
    """
    Effective-dated tax rates that are not part of the HS-code tariff (e.g. withholding tax deducted from
    clearance invoices). One row per (tax_code, effective_from); the rate valid on a date is the active,
    non-deleted row with effective_from <= date <= effective_to (open-ended when effective_to is NULL).
    """
    __tablename__ = "tax_rates"
    __table_args__ = (UniqueConstraint("tax_code", "effective_from", name="uq_tax_rates_code_effective_from"),)

    tax_rate_id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    tax_code = Column(String(50), nullable=False, index=True)
    rate_percent = Column(Numeric(7, 4), nullable=False)
    effective_from = Column(Date, nullable=False)
    effective_to = Column(Date, nullable=True)
    description = Column(String(255), nullable=True)

    is_active = Column(Boolean, default=True, server_default="1", nullable=False)
    version = Column(Integer, nullable=False, default=1, server_default="1")
    deleted_at = Column(DateTime, nullable=True)
    deleted_by = Column(String(100), nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    created_by = Column(String(100), default="System")
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))
    updated_by = Column(String(100), default="System")
