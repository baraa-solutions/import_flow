"""
SQLAlchemy Model for Simulation Scenarios (محاكي السيناريوهات والأزمات الاستيرادية)
"""

from datetime import datetime, timezone
from decimal import Decimal
from sqlalchemy import (
    Column,
    Integer,
    String,
    Float,
    Numeric,
    DateTime,
    JSON,
    Text,
)

from database.database import Base


class SavedSimulationScenario(Base):
    __tablename__ = "saved_simulation_scenarios"

    scenario_id = Column(Integer, primary_key=True, autoincrement=True)
    scenario_name = Column(String(200), nullable=False)
    import_file_id = Column(Integer, nullable=True)
    base_currency = Column(String(10), default="USD")
    base_exchange_rate = Column(Numeric(20, 8), nullable=False, default=Decimal("50"))
    simulated_exchange_rate = Column(Numeric(20, 8), nullable=False, default=Decimal("50"))
    rate_change_pct = Column(Numeric(20, 8), nullable=False, default=Decimal("0"))
    shipping_route = Column(String(50), default="RED_SEA")
    transit_delay_days = Column(Integer, default=0)
    port_storage_delay_days = Column(Integer, default=0)
    baseline_landed_cost = Column(Numeric(20, 6), default=Decimal("0"))
    simulated_landed_cost = Column(Numeric(20, 6), default=Decimal("0"))
    cost_variance_amount = Column(Numeric(20, 6), default=Decimal("0"))
    cost_variance_pct = Column(Numeric(20, 8), default=Decimal("0"))
    acid_risk_status = Column(String(50), default="SAFE")
    risk_level = Column(String(50), default="LOW")
    recommendations = Column(JSON, nullable=True)
    scenario_data = Column(JSON, nullable=True)
    version = Column(Integer, nullable=False, default=1, server_default="1")
    created_by = Column(String(100), default="System User")
    created_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
