"""
Repository for Air Freight Operations & Draft AWB Review Sessions
"""

from typing import List, Optional, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import func

from modules.common.sequence_generator import next_yearly_code
from modules.air_freight.model import AirShipmentRecord, DraftAwbReviewSession
from modules.air_freight.schemas import (
    AirShipmentRecordCreate,
    AirShipmentRecordUpdate,
    DraftAwbReviewSessionCreate,
    DraftAwbReviewSessionUpdate,
)


def generate_air_record_code(db: Session) -> str:
    """Generates next AIR-YYYY-NNNN code."""
    return next_yearly_code(db, AirShipmentRecord.record_code, "AIR", pad=4)


def generate_draft_awb_session_code(db: Session) -> str:
    """Generates next DAWB-YYYY-NNNN code."""
    return next_yearly_code(db, DraftAwbReviewSession.session_code, "DAWB", pad=4)


class AirFreightRepository:
    def __init__(self, db: Session):
        self.db = db

    # -------------------------------------------------------------------------
    # AirShipmentRecord CRUD
    # -------------------------------------------------------------------------
    def create_air_record(
        self, payload: AirShipmentRecordCreate, actor: str = "System"
    ) -> AirShipmentRecord:
        code = generate_air_record_code(self.db)
        record = AirShipmentRecord(
            record_code=code,
            import_file_id=payload.import_file_id,
            booking_id=payload.booking_id,
            master_awb=payload.master_awb,
            house_awb=payload.house_awb,
            airline_name=payload.airline_name,
            airline_code=payload.airline_code,
            flight_number=payload.flight_number,
            origin_airport=payload.origin_airport,
            destination_airport=payload.destination_airport,
            departure_date=payload.departure_date,
            arrival_date=payload.arrival_date,
            actual_weight_kg=payload.actual_weight_kg or 0.0,
            chargeable_weight_kg=payload.chargeable_weight_kg or 0.0,
            rate_per_kg=payload.rate_per_kg or 0.0,
            freight_total_amount=payload.freight_total_amount or 0.0,
            currency=payload.currency or "USD",
            airport_terminal_name=payload.airport_terminal_name,
            storage_start_date=payload.storage_start_date,
            free_storage_days=payload.free_storage_days or 0,
            daily_storage_rate=payload.daily_storage_rate or 0.0,
            handling_fee=payload.handling_fee or 0.0,
            xray_fee=payload.xray_fee or 0.0,
            air_release_number=payload.air_release_number,
            air_release_fee=payload.air_release_fee or 0.0,
            status=payload.status or "DRAFT",
            notes=payload.notes,
            created_by=actor,
            updated_by=actor,
        )
        self.db.add(record)
        self.db.flush()
        return record

    def get_air_record_by_id(self, record_id: int) -> Optional[AirShipmentRecord]:
        return (
            self.db.query(AirShipmentRecord)
            .filter(
                AirShipmentRecord.record_id == record_id,
                AirShipmentRecord.is_active == True,
            )
            .first()
        )

    def get_air_record_by_code(self, record_code: str) -> Optional[AirShipmentRecord]:
        return (
            self.db.query(AirShipmentRecord)
            .filter(
                AirShipmentRecord.record_code == record_code,
                AirShipmentRecord.is_active == True,
            )
            .first()
        )

    def list_air_records(
        self,
        import_file_id: Optional[int] = None,
        status: Optional[str] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> Tuple[List[AirShipmentRecord], int]:
        query = self.db.query(AirShipmentRecord).filter(AirShipmentRecord.is_active == True)
        if import_file_id:
            query = query.filter(AirShipmentRecord.import_file_id == import_file_id)
        if status:
            query = query.filter(AirShipmentRecord.status == status)
        total = query.count()
        records = (
            query.order_by(AirShipmentRecord.record_id.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )
        return records, total

    def update_air_record(
        self,
        record_id: int,
        payload: AirShipmentRecordUpdate,
        actor: str = "System",
    ) -> Optional[AirShipmentRecord]:
        record = self.get_air_record_by_id(record_id)
        if not record:
            return None
        update_data = payload.model_dump(exclude_unset=True)
        for key, value in update_data.items():
            setattr(record, key, value)
        record.updated_by = actor
        self.db.flush()
        return record

    def soft_delete_air_record(self, record_id: int, actor: str = "System") -> bool:
        record = self.get_air_record_by_id(record_id)
        if not record:
            return False
        record.is_active = False
        record.updated_by = actor
        self.db.flush()
        return True

    # -------------------------------------------------------------------------
    # DraftAwbReviewSession CRUD
    # -------------------------------------------------------------------------
    def create_draft_awb_session(
        self, payload: DraftAwbReviewSessionCreate
    ) -> DraftAwbReviewSession:
        code = generate_draft_awb_session_code(self.db)
        session = DraftAwbReviewSession(
            session_code=code,
            import_file_id=payload.import_file_id,
            air_record_id=payload.air_record_id,
            draft_awb_number=payload.draft_awb_number,
            awb_type=payload.awb_type or "MASTER",
            shipper_name=payload.shipper_name,
            consignee_name=payload.consignee_name,
            notify_party=payload.notify_party,
            goods_description=payload.goods_description,
            gross_weight_kg=payload.gross_weight_kg or 0.0,
            chargeable_weight_kg=payload.chargeable_weight_kg or 0.0,
            flight_info=payload.flight_info,
            comparison_matrix=payload.comparison_matrix or {},
            discrepancies=payload.discrepancies or [],
            status=payload.status or "PENDING_REVIEW",
            notes=payload.notes,
            is_blocked_for_clearance=True,
        )
        self.db.add(session)
        self.db.flush()
        return session

    def get_draft_awb_session_by_id(
        self, session_id: int
    ) -> Optional[DraftAwbReviewSession]:
        return (
            self.db.query(DraftAwbReviewSession)
            .filter(
                DraftAwbReviewSession.session_id == session_id,
                DraftAwbReviewSession.is_active == True,
            )
            .first()
        )

    def get_draft_awb_session_by_code(
        self, session_code: str
    ) -> Optional[DraftAwbReviewSession]:
        return (
            self.db.query(DraftAwbReviewSession)
            .filter(
                DraftAwbReviewSession.session_code == session_code,
                DraftAwbReviewSession.is_active == True,
            )
            .first()
        )

    def list_draft_awb_sessions(
        self,
        import_file_id: Optional[int] = None,
        air_record_id: Optional[int] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> Tuple[List[DraftAwbReviewSession], int]:
        query = self.db.query(DraftAwbReviewSession).filter(
            DraftAwbReviewSession.is_active == True
        )
        if import_file_id:
            query = query.filter(DraftAwbReviewSession.import_file_id == import_file_id)
        if air_record_id:
            query = query.filter(DraftAwbReviewSession.air_record_id == air_record_id)
        total = query.count()
        sessions = (
            query.order_by(DraftAwbReviewSession.session_id.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )
        return sessions, total

    def update_draft_awb_session(
        self,
        session_id: int,
        payload: DraftAwbReviewSessionUpdate,
    ) -> Optional[DraftAwbReviewSession]:
        session = self.get_draft_awb_session_by_id(session_id)
        if not session:
            return None
        update_data = payload.model_dump(exclude_unset=True)
        for key, value in update_data.items():
            setattr(session, key, value)
        self.db.flush()
        return session
