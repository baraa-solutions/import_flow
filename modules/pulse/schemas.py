from typing import List, Optional
from pydantic import BaseModel, Field


class DemurrageExpiringAlert(BaseModel):
    tracking_id: int
    tracking_code: str
    import_file_id: Optional[int] = None
    import_file_code: str
    carrier_name: str
    bill_of_lading_no: str
    port_name: str
    discharge_date: str
    free_days: int
    deadline_date: str
    days_remaining: int


class CostOverrunAlert(BaseModel):
    import_file_id: int
    import_file_code: str
    supplier_name: str
    estimated_cost_egp: float
    actual_landed_cost_egp: float
    variance_pct: float


class MissingDocAlert(BaseModel):
    document_id: int
    document_code: str
    import_file_id: Optional[int] = None
    import_file_code: str
    doc_name: str
    status: str


class PulseActiveFileItem(BaseModel):
    import_file_id: int
    import_file_code: str
    company_name: str
    supplier_name: str
    current_stage: str
    status: str
    progress_percent: float


class PulseSummary(BaseModel):
    critical: int = 0
    warning: int = 0
    pending_closure_files: int = 0


class PulseAlertsBundle(BaseModel):
    demurrage_expiring_48h: List[DemurrageExpiringAlert] = Field(default_factory=list)
    cost_overruns: List[CostOverrunAlert] = Field(default_factory=list)
    blocking_missing_docs: List[MissingDocAlert] = Field(default_factory=list)


class TodayPulseResponse(BaseModel):
    date: str
    active_files_count: int
    active_files: List[PulseActiveFileItem] = Field(default_factory=list)
    alerts: PulseAlertsBundle
    summary: PulseSummary
