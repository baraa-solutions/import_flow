"""
Supplier Refund Model (W1.1 / G-09): overpayment due back from the supplier on the same SWIFT bank.
"""

from datetime import date, datetime, timezone
from typing import Optional

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database.database import Base


class SupplierRefund(Base):
    """
    Tracks a supplier refund (overpayment) when recorded SWIFT transfers exceed the final approved invoice total.
    Lifecycle: DUE -> REQUESTED -> RECEIVED -> CLOSED.
    """

    __tablename__ = "supplier_refunds"

    refund_id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True, autoincrement=True)
    refund_code: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)

    import_file_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("import_files.import_file_id"), nullable=False, index=True
    )
    po_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("purchase_orders.po_id"), nullable=True, index=True
    )
    supplier_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("suppliers.supplier_id"), nullable=True, index=True
    )
    supplier_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    payment_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("payment_request_sessions.payment_id"), nullable=True, index=True
    )

    swift_reference_no: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    bank_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("external_service_providers.provider_id"), nullable=True, index=True
    )
    bank_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)

    amount: Mapped[float] = mapped_column(Float, nullable=False)
    currency: Mapped[str] = mapped_column(String(10), nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False, default=date.today)

    # DUE, REQUESTED, RECEIVED, CLOSED
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="DUE", index=True)
    requested_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    requested_by: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    received_amount: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    received_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    closed_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc), nullable=False
    )
    created_by: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    updated_by: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    import_file = relationship("ImportFile", foreign_keys=[import_file_id])
    bank = relationship("ExternalServiceProvider", foreign_keys=[bank_id])
