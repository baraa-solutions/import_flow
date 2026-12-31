"""
Repository for Air Freight Operations & Draft AWB Review Sessions
"""

from decimal import Decimal
from typing import List, Optional, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import func

from modules.common.decimal_money import to_decimal
from modules.common.sequence_generator import next_yearly_code
from modules.air_operations.model import AirOperationRecord, AirOperationReviewSession
from modules.air_operations.schemas import (
    AirOperationRecordCreate,
    AirOperationRecordUpdate,
    AirOperationReviewSessionCreate,
    AirOperationReviewSessionUpdate,
)


def generate_air_record_code(db: Session) -> str:
    """Generates next AIR-YYYY-NNNN code."""
    return next_yearly_code(db, AirOperationRecord.record_code, "AIR", pad=4)


def generate_draft_awb_session_code(db: Session) -> str:
    """Generates next DAWB-YYYY-NNNN code."""
    return next_yearly_code(db, AirOperationReviewSession.session_code, "DAWB", pad=4)


class AirFreightRepository:
    def __init__(self, db: Session):
        self.db = db

    # -------------------------------------------------------------------------
    # AirOperationRecord CRUD
    # -------------------------------------------------------------------------
    def create_air_record(
        self, payload: AirOperationRecordCreate, actor: str = "System"
    ) -> AirOperationRecord:
        code = generate_air_record_code(self.db)
        record = AirOperationRecord(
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
            rate_per_kg=to_decimal(payload.rate_per_kg),
            freight_total_amount=to_decimal(payload.freight_total_amount),
            currency=payload.currency or "USD",
            airport_terminal_name=payload.airport_terminal_name,
            storage_start_date=payload.storage_start_date,
            free_storage_days=payload.free_storage_days or 0,
            daily_storage_rate=to_decimal(payload.daily_storage_rate),
            handling_fee=to_decimal(payload.handling_fee),
            xray_fee=to_decimal(payload.xray_fee),
            air_release_number=payload.air_release_number,
            air_release_fee=to_decimal(payload.air_release_fee),
            status=payload.status or "DRAFT",
            notes=payload.notes,
            created_by=actor,
            updated_by=actor,
        )
        self.db.add(record)
        self.db.flush()
        return record

    def get_air_record_by_id(self, record_id: int) -> Optional[AirOperationRecord]:
        return (
            self.db.query(AirOperationRecord)
            .filter(
                AirOperationRecord.record_id == record_id,
                AirOperationRecord.is_active == True,
            )
            .first()
        )

    def get_air_record_by_code(self, record_code: str) -> Optional[AirOperationRecord]:
        return (
            self.db.query(AirOperationRecord)
            .filter(
                AirOperationRecord.record_code == record_code,
                AirOperationRecord.is_active == True,
            )
            .first()
        )

    def list_air_records(
        self,
        import_file_id: Optional[int] = None,
        status: Optional[str] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> Tuple[List[AirOperationRecord], int]:
        query = self.db.query(AirOperationRecord).filter(AirOperationRecord.is_active == True)
        if import_file_id:
            query = query.filter(AirOperationRecord.import_file_id == import_file_id)
        if status:
            query = query.filter(AirOperationRecord.status == status)
        total = query.count()
        records = (
            query.order_by(AirOperationRecord.record_id.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )
        return records, total

    def update_air_record(
        self,
        record_id: int,
        payload: AirOperationRecordUpdate,
        actor: str = "System",
    ) -> Optional[AirOperationRecord]:
        record = self.get_air_record_by_id(record_id)
        if not record:
            return None
        update_data = payload.model_dump(exclude_unset=True)
        for dec_col in (
            "rate_per_kg",
            "freight_total_amount",
            "daily_storage_rate",
            "handling_fee",
            "xray_fee",
            "air_release_fee",
        ):
            if dec_col in update_data and update_data[dec_col] is not None:
                update_data[dec_col] = to_decimal(update_data[dec_col])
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
    # AirOperationReviewSession CRUD
    # -------------------------------------------------------------------------
    def create_draft_awb_session(
        self, payload: AirOperationReviewSessionCreate
    ) -> AirOperationReviewSession:
        code = generate_draft_awb_session_code(self.db)
        session = AirOperationReviewSession(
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
    ) -> Optional[AirOperationReviewSession]:
        return (
            self.db.query(AirOperationReviewSession)
            .filter(
                AirOperationReviewSession.session_id == session_id,
                AirOperationReviewSession.is_active == True,
            )
            .first()
        )

    def get_draft_awb_session_by_code(
        self, session_code: str
    ) -> Optional[AirOperationReviewSession]:
        return (
            self.db.query(AirOperationReviewSession)
            .filter(
                AirOperationReviewSession.session_code == session_code,
                AirOperationReviewSession.is_active == True,
            )
            .first()
        )

    def list_draft_awb_sessions(
        self,
        import_file_id: Optional[int] = None,
        air_record_id: Optional[int] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> Tuple[List[AirOperationReviewSession], int]:
        query = self.db.query(AirOperationReviewSession).filter(
            AirOperationReviewSession.is_active == True
        )
        if import_file_id:
            query = query.filter(AirOperationReviewSession.import_file_id == import_file_id)
        if air_record_id:
            query = query.filter(AirOperationReviewSession.air_record_id == air_record_id)
        total = query.count()
        sessions = (
            query.order_by(AirOperationReviewSession.session_id.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )
        return sessions, total

    def update_draft_awb_session(
        self,
        session_id: int,
        payload: AirOperationReviewSessionUpdate,
    ) -> Optional[AirOperationReviewSession]:
        session = self.get_draft_awb_session_by_id(session_id)
        if not session:
            return None
        update_data = payload.model_dump(exclude_unset=True)
        if "status" in update_data and update_data["status"] != session.status:
            from fastapi import HTTPException
            raise HTTPException(status_code=409, detail="Use the AWB decision endpoint to change review status.")
        if update_data.keys() - {"notes", "status"}:
            session.broker_approval_status = session.importer_approval_status = "PENDING"
            session.broker_approved_by = session.importer_approved_by = None
            session.broker_approved_at = session.importer_approved_at = None
            session.is_blocked_for_clearance = True
            session.status = "PENDING_REVIEW"
        for key, value in update_data.items():
            if key != "status":
                setattr(session, key, value)
        self.db.flush()
        return session
