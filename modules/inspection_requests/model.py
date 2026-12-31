"""
SQLAlchemy Model for Pre-Shipment Inspection Requests (Step 7 / BP-016).
Tracks formal inspection requests to GOEIC-accredited bodies, status lifecycles,
and bidirectional linkage with document-review sessions.
"""
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from database.database import Base


class InspectionRequest(Base):
    """
    Pre-Shipment Inspection Request Model.
    Originates in the Study Stage (Step 7) when inspection_required is mandated by regulatory
    assessment or overridden with justification. Links to Phase 6 / Step 22 document review.
    """
    __tablename__ = "inspection_requests"

    request_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, index=True)
    request_code: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)

    # File and PO Linkage
    import_file_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("import_files.import_file_id", ondelete="CASCADE"), nullable=False, index=True
    )
    import_file_code: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    po_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("purchase_orders.po_id"), nullable=True, index=True
    )
    po_ids: Mapped[Optional[List[int]]] = mapped_column(JSON, nullable=True)

    # Requirement Assessment Linkage
    assessment_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("import_requirement_assessments.assessment_id"), nullable=True, index=True
    )

    # Inspection Agency (ExternalServiceProvider) — nullable so auto-draft requests can exist before assignment
    inspection_body_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("external_service_providers.provider_id"), nullable=True, index=True
    )
    inspection_body_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    inspection_body_code: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    inspection_scope: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    accreditation_number: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    # Product and Factory Details
    product_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    hs_code: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    supplier_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("suppliers.supplier_id"), nullable=True, index=True
    )
    supplier_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    factory_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    factory_address: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    factory_country: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    # Inspection Logistics & Technical Standards
    inspection_location: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    requested_inspection_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    cargo_ready_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    expected_loading_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    standard_specification: Mapped[Optional[str]] = mapped_column(String(250), nullable=True)
    requested_certificate_type: Mapped[str] = mapped_column(String(100), default="COC", nullable=False)

    # Contact Details
    contact_person_name: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    contact_person_phone: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    contact_person_email: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)

    # Attachments & Operational Notes
    attachments: Mapped[Optional[List[Dict[str, Any]]]] = mapped_column(JSON, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Status Lifecycle: Draft, Submitted, Accepted, Inspection Scheduled, Inspection Completed, Certificate Issued, Cancelled, Rejected
    status: Mapped[str] = mapped_column(String(50), default="Draft", index=True, nullable=False)

    # Key Dates Lifecycle
    request_date: Mapped[date] = mapped_column(Date, default=date.today, nullable=False)
    sent_date: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    acceptance_date: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    scheduled_inspection_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    agreed_inspection_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    actual_inspection_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    reschedule_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    reschedule_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    auto_created: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    certificate_issue_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    certificate_expiry_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    certificate_number: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    # Sending Method Tracking
    sending_method: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)  # Email, Manual, Portal
    sent_by: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    sent_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Governance: Override if inspection was not strictly mandated by rule
    is_overridden: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    override_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Audit & Soft Delete
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc), nullable=False
    )
    created_by: Mapped[str] = mapped_column(String(100), default="System", nullable=False)
    updated_by: Mapped[str] = mapped_column(String(100), default="System", nullable=False)
