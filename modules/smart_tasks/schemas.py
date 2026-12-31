"""
Pydantic Schemas for Smart Task Management & Reminder Engine (Feature 2.4 & 2.5)
"""

from typing import Any, Dict, Optional, List
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, field_validator

VALID_EXECUTION_KINDS = ("INTERNAL", "EXTERNAL_FOLLOW_UP")


def _validate_execution_kind(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    normalized = str(value).strip().upper()
    if normalized not in VALID_EXECUTION_KINDS:
        raise ValueError(
            f"Invalid execution_kind '{value}'. Allowed values: {', '.join(VALID_EXECUTION_KINDS)}."
        )
    return normalized


class SmartTaskBase(BaseModel):
    title: str = Field(..., min_length=2, description="Task Title")
    description: Optional[str] = None
    task_type: str = Field("Manual To-Do", description="System Generated or Manual To-Do")
    import_file_id: Optional[int] = None
    import_file_code: Optional[str] = None
    phase_name: Optional[str] = None
    assigned_user: Optional[str] = Field(None, description="Assigned User")
    priority: str = Field("Medium", description="Low, Medium, High, Critical")
    reminder_type: str = Field("General Reminder", description="Supplier, Bank, Shipping, Broker, Document, ETA, General")
    due_date: Optional[str] = None
    reminder_date: Optional[str] = None
    status: str = Field("Pending", description="Pending, In Progress, Completed, Not Applicable, Cancelled")
    notes: Optional[str] = None
    attachment_url: Optional[str] = None
    execution_kind: Optional[str] = Field("INTERNAL", description="INTERNAL or EXTERNAL_FOLLOW_UP")
    evidence_required: Optional[bool] = None
    evidence_note: Optional[str] = None
    na_reason: Optional[str] = None

    @field_validator("execution_kind", mode="before")
    @classmethod
    def _check_execution_kind(cls, value: Any) -> Optional[str]:
        return _validate_execution_kind(value)


class SmartTaskCreate(SmartTaskBase):
    pass


class SmartTaskUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    task_type: Optional[str] = None
    import_file_id: Optional[int] = None
    import_file_code: Optional[str] = None
    phase_name: Optional[str] = None
    assigned_user: Optional[str] = None
    priority: Optional[str] = None
    reminder_type: Optional[str] = None
    due_date: Optional[str] = None
    reminder_date: Optional[str] = None
    status: Optional[str] = None
    notes: Optional[str] = None
    attachment_url: Optional[str] = None
    execution_kind: Optional[str] = None
    evidence_required: Optional[bool] = None
    evidence_note: Optional[str] = None
    na_reason: Optional[str] = None
    version: Optional[int] = None

    @field_validator("execution_kind", mode="before")
    @classmethod
    def _check_execution_kind(cls, value: Any) -> Optional[str]:
        return _validate_execution_kind(value)


class SmartTaskMarkNARequest(BaseModel):
    na_reason: str = Field(..., min_length=1, description="Justification for marking the task Not Applicable")
    version: Optional[int] = None


class SmartTaskResponse(SmartTaskBase):
    task_id: int
    task_code: str
    na_approved_by: Optional[str] = None
    na_approved_at: Optional[datetime] = None
    reminder_48h_sent_at: Optional[datetime] = None
    is_auto_closed: bool
    is_active: bool
    version: int = 1
    msg_code: Optional[str] = None
    msg_params: Optional[Dict[str, Any]] = None
    step_code: Optional[str] = None
    created_at: datetime
    created_by: str
    updated_at: datetime
    updated_by: str

    model_config = ConfigDict(from_attributes=True)


class SmartTaskSummaryMetrics(BaseModel):
    total_tasks: int
    todays_tasks: int
    pending_tasks: int
    upcoming_shipments: int
    arriving_this_week: int
    eta_changes: int
    waiting_for_payment: int
    waiting_for_form4: int
    pending_requirements: int
    high_priority_alerts: int


class ReminderEngineResponse(BaseModel):
    """Feature 2.5 — Reminder Engine: Due, Overdue & Upcoming tasks"""
    target_date: str
    overdue: List[SmartTaskResponse]
    due_today: List[SmartTaskResponse]
    due_this_week: List[SmartTaskResponse]
    overdue_count: int
    due_today_count: int
    due_this_week_count: int
