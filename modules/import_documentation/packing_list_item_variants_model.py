"""
Packing List Item Variants Model
Modules / Import Documentation / packing_list_item_variants_model.py

Supports granular color/variant breakdowns beneath a packing list item line
(e.g., color numbers, sizes, carton/piece distribution).
"""

from __future__ import annotations

from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, ForeignKey, Integer, Numeric, String
from sqlalchemy.orm import relationship

from database.database import Base


class PackingListItemVariant(Base):
    """
    Child variant breakdown for a packing list item.
    Enables storing multiple color numbers / SKU variants with their individual
    carton count, pieces count, weights, and CBM under a single parent packing line.
    """
    __tablename__ = "packing_list_item_variants"

    variant_id = Column(Integer, primary_key=True, autoincrement=True)
    item_id = Column(
        Integer,
        ForeignKey("packing_list_items.packing_item_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    variant_code = Column(String(100), nullable=False, index=True)  # e.g. "YH-808", "Color 12 Red"
    cartons = Column(Numeric(10, 2), nullable=False, default=0.0)
    pcs = Column(Numeric(10, 2), nullable=False, default=0.0)
    gross_weight_kg = Column(Numeric(12, 4), nullable=True)
    net_weight_kg = Column(Numeric(12, 4), nullable=True)
    cbm = Column(Numeric(10, 4), nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    # Optional back-reference to parent packing list item
    packing_item = relationship(
        "PackingListItem",
        foreign_keys=[item_id],
        backref="variants",
    )
