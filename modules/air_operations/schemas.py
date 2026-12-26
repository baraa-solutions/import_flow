"""
Pydantic Schemas for Air Freight Operations & Draft AWB Review Sessions
"""

from datetime import date, datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


# ==================================================
# Air Shipment Record Schemas
# ==================================================

class AirOperationRecordBase(BaseModel):
    import_file_id: int = Field(..., description="Target Import File ID")
    booking_id: Optional[int] = Field(None, description="Linked Freight Booking ID")
    master_awb: Optional[str] = Field(None, max_length=100, description="Master Air Waybill number")
    house_awb: Optional[str] = Field(None, max_length=100, description="House Air Waybill number")
    airline_name: Optional[str] = Field(None, max_length=200, description="Airline Carrier Name")
    airline_code: Optional[str] = Field(None, max_length=20, description="IATA Airline Code (e.g. MS, EK)")
    flight_number: Optional[str] = Field(None, max_length=50, description="Flight Number")
    origin_airport: Optional[str] = Field(None, max_length=100, description="Origin Airport IATA / Name")
    destination_airport: Optional[str] = Field(None, max_length=100, description="Destination Airport IATA / Name")
    departure_date: Optional[date] = Field(None, description="Flight Departure Date")
    arrival_date: Optional[date] = Field(None, description="Flight Arrival Date")
    actual_weight_kg: Optional[float] = Field(0.0, ge=0.0, description="Actual Gross Weight in KG")
    chargeable_weight_kg: Optional[float] = Field(0.0, ge=0.0, description="Chargeable Volumetric Weight in KG")
    rate_per_kg: Optional[float] = Field(0.0, ge=0.0, description="Air Freight Rate per KG")
    freight_total_amount: Optional[float] = Field(0.0, ge=0.0, description="Total Air Freight Amount")
    currency: Optional[str] = Field("USD", max_length=10, description="Quotation / Freight Currency")
    airport_terminal_name: Optional[str] = Field(None, max_length=200, description="Airport Terminal / Cargo Village Name")
    storage_start_date: Optional[date] = Field(None, description="Storage Start Date at Airport Terminal")
    free_storage_days: Optional[int] = Field(0, ge=0, description="Terminal Free Storage Days")
    daily_storage_rate: Optional[float] = Field(0.0, ge=0.0, description="Daily Storage Rate after Free Days")
    handling_fee: Optional[float] = Field(0.0, ge=0.0, description="Airport Ground Handling Fee")
    xray_fee: Optional[float] = Field(0.0, ge=0.0, description="Airport Security / X-Ray Inspection Fee")
    air_release_number: Optional[str] = Field(None, max_length=100, description="Airport Release Permit Number")
    air_release_fee: Optional[float] = Field(0.0, ge=0.0, description="Airport Release Processing Fee")
    status: Optional[str] = Field("DRAFT", description="DRAFT, BOOKED, IN_TRANSIT, ARRIVED, RELEASED, DELIVERED")
    notes: Optional[str] = Field(None, description="Operational Notes")


class AirOperationRecordCreate(AirOperationRecordBase):
    pass


class AirOperationRecordUpdate(BaseModel):
    import_file_id: Optional[int] = None
    booking_id: Optional[int] = None
    master_awb: Optional[str] = None
    house_awb: Optional[str] = None
    airline_name: Optional[str] = None
    airline_code: Optional[str] = None
    flight_number: Optional[str] = None
    origin_airport: Optional[str] = None
    destination_airport: Optional[str] = None
    departure_date: Optional[date] = None
    arrival_date: Optional[date] = None
    actual_weight_kg: Optional[float] = Field(None, ge=0.0)
    chargeable_weight_kg: Optional[float] = Field(None, ge=0.0)
    rate_per_kg: Optional[float] = Field(None, ge=0.0)
    freight_total_amount: Optional[float] = Field(None, ge=0.0)
    currency: Optional[str] = None
    airport_terminal_name: Optional[str] = None
    storage_start_date: Optional[date] = None
    free_storage_days: Optional[int] = Field(None, ge=0)
    daily_storage_rate: Optional[float] = Field(None, ge=0.0)
    handling_fee: Optional[float] = Field(None, ge=0.0)
    xray_fee: Optional[float] = Field(None, ge=0.0)
    air_release_number: Optional[str] = None
    air_release_fee: Optional[float] = Field(None, ge=0.0)
    status: Optional[str] = None
    notes: Optional[str] = None
    is_active: Optional[bool] = None


class AirOperationRecordOut(AirOperationRecordBase):
    record_id: int
    record_code: str
    is_active: bool
    created_at: datetime
    updated_at: datetime
    created_by: str
    updated_by: str

    model_config = ConfigDict(from_attributes=True)


class AirOperationRecordListOut(BaseModel):
    items: List[AirOperationRecordOut]
    total: int


# ==================================================
# Draft AWB Review Session Schemas
# ==================================================

class AirOperationReviewSessionBase(BaseModel):
    import_file_id: int = Field(..., description="Target Import File ID")
    air_record_id: Optional[int] = Field(None, description="Linked Air Shipment Record ID")
    draft_awb_number: Optional[str] = Field(None, max_length=100, description="Draft Air Waybill Number")
    awb_type: str = Field("MASTER", description="MASTER or HOUSE")
    shipper_name: Optional[str] = Field(None, max_length=255, description="Shipper Name")
    consignee_name: Optional[str] = Field(None, max_length=255, description="Consignee Name")
    notify_party: Optional[str] = Field(None, max_length=255, description="Notify Party")
    goods_description: Optional[str] = Field(None, description="Goods Description as stated on Draft AWB")
    gross_weight_kg: Optional[float] = Field(0.0, ge=0.0, description="Gross Weight on Draft AWB")
    chargeable_weight_kg: Optional[float] = Field(0.0, ge=0.0, description="Chargeable Weight on Draft AWB")
    flight_info: Optional[str] = Field(None, max_length=255, description="Flight Information on Draft AWB")
    comparison_matrix: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Comparison Matrix against PO / PL")
    discrepancies: Optional[List[Dict[str, Any]]] = Field(default_factory=list, description="Identified Discrepancies")
    status: Optional[str] = Field("PENDING_REVIEW", description="PENDING_REVIEW, APPROVED, REJECTED, SUPERSEDED")
    notes: Optional[str] = Field(None, description="Review Notes")


class AirOperationReviewSessionCreate(AirOperationReviewSessionBase):
    pass


class AirOperationReviewSessionUpdate(BaseModel):
    air_record_id: Optional[int] = None
    draft_awb_number: Optional[str] = None
    awb_type: Optional[str] = None
    shipper_name: Optional[str] = None
    consignee_name: Optional[str] = None
    notify_party: Optional[str] = None
    goods_description: Optional[str] = None
    gross_weight_kg: Optional[float] = Field(None, ge=0.0)
    chargeable_weight_kg: Optional[float] = Field(None, ge=0.0)
    flight_info: Optional[str] = None
    comparison_matrix: Optional[Dict[str, Any]] = None
    discrepancies: Optional[List[Dict[str, Any]]] = None
    status: Optional[str] = None
    notes: Optional[str] = None
    is_active: Optional[bool] = None


class DraftAwbApprovalAction(BaseModel):
    approver_role: str = Field(..., description="BROKER or IMPORTER")
    decision: str = Field(..., description="APPROVED or REJECTED")
    notes: Optional[str] = Field(None, description="Approval or Rejection remarks")


class AirOperationReviewSessionOut(AirOperationReviewSessionBase):
    session_id: int
    session_code: str
    broker_approval_status: str
    broker_approved_at: Optional[datetime] = None
    broker_approved_by: Optional[str] = None
    importer_approval_status: str
    importer_approved_at: Optional[datetime] = None
    importer_approved_by: Optional[str] = None
    is_blocked_for_clearance: bool
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AirOperationReviewSessionListOut(BaseModel):
    items: List[AirOperationReviewSessionOut]
    total: int
