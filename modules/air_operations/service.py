"""
Service Layer for Air Freight Operations & Draft AWB Dual-Approval Workflows
"""

from datetime import datetime, timezone
from typing import List, Optional, Tuple
from sqlalchemy.orm import Session
from fastapi import HTTPException, status

from modules.import_files.model import ImportFile
from modules.air_operations.model import AirOperationRecord, AirOperationReviewSession
from modules.air_operations.repository import AirFreightRepository
from modules.air_operations.schemas import (
    AirOperationRecordCreate,
    AirOperationRecordUpdate,
    AirOperationReviewSessionCreate,
    AirOperationReviewSessionUpdate,
    DraftAwbApprovalAction,
)
from modules.air_operations.validators import (
    validate_air_record_data,
    validate_draft_awb_session_data,
    validate_approval_action,
)


class AirFreightService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = AirFreightRepository(db)

    # -------------------------------------------------------------------------
    # AirOperationRecord Workflows
    # -------------------------------------------------------------------------
    def create_air_record(
        self, payload: AirOperationRecordCreate, actor: str = "System"
    ) -> AirOperationRecord:
        validate_air_record_data(self.db, payload)
        record = self.repo.create_air_record(payload, actor=actor)

        # Synchronize tracking fields back to ImportFile master
        import_file = self.db.query(ImportFile).filter(
            ImportFile.import_file_id == payload.import_file_id
        ).first()
        if import_file:
            if payload.master_awb or payload.house_awb:
                import_file.awb_number = payload.master_awb or payload.house_awb
            if payload.air_release_number:
                import_file.air_release_no = payload.air_release_number
            if payload.storage_start_date:
                import_file.airport_storage_start_date = payload.storage_start_date

        self.db.commit()
        self.db.refresh(record)
        return record

    def get_air_record(self, record_id: int) -> AirOperationRecord:
        record = self.repo.get_air_record_by_id(record_id)
        if not record:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Air shipment record #{record_id} not found",
            )
        return record

    def list_air_records(
        self,
        import_file_id: Optional[int] = None,
        status_filter: Optional[str] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> Tuple[List[AirOperationRecord], int]:
        return self.repo.list_air_records(
            import_file_id=import_file_id,
            status=status_filter,
            skip=skip,
            limit=limit,
        )

    def update_air_record(
        self,
        record_id: int,
        payload: AirOperationRecordUpdate,
        actor: str = "System",
    ) -> AirOperationRecord:
        record = self.get_air_record(record_id)
        updated = self.repo.update_air_record(record_id, payload, actor=actor)

        # Sync master fields if updated
        import_file = self.db.query(ImportFile).filter(
            ImportFile.import_file_id == updated.import_file_id
        ).first()
        if import_file:
            if payload.master_awb is not None or payload.house_awb is not None:
                import_file.awb_number = payload.master_awb or payload.house_awb or import_file.awb_number
            if payload.air_release_number is not None:
                import_file.air_release_no = payload.air_release_number
            if payload.storage_start_date is not None:
                import_file.airport_storage_start_date = payload.storage_start_date

        self.db.commit()
        self.db.refresh(updated)
        return updated

    def soft_delete_air_record(self, record_id: int, actor: str = "System") -> bool:
        self.get_air_record(record_id)
        success = self.repo.soft_delete_air_record(record_id, actor=actor)
        self.db.commit()
        return success

    # -------------------------------------------------------------------------
    # AirOperationReviewSession Workflows
    # -------------------------------------------------------------------------
    def create_draft_awb_session(
        self, payload: AirOperationReviewSessionCreate
    ) -> AirOperationReviewSession:
        validate_draft_awb_session_data(self.db, payload)
        session = self.repo.create_draft_awb_session(payload)
        self.db.commit()
        self.db.refresh(session)
        return session

    def get_draft_awb_session(self, session_id: int) -> AirOperationReviewSession:
        session = self.repo.get_draft_awb_session_by_id(session_id)
        if not session:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Draft AWB review session #{session_id} not found",
            )
        return session

    def list_draft_awb_sessions(
        self,
        import_file_id: Optional[int] = None,
        air_record_id: Optional[int] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> Tuple[List[AirOperationReviewSession], int]:
        return self.repo.list_draft_awb_sessions(
            import_file_id=import_file_id,
            air_record_id=air_record_id,
            skip=skip,
            limit=limit,
        )

    def update_draft_awb_session(
        self,
        session_id: int,
        payload: AirOperationReviewSessionUpdate,
    ) -> AirOperationReviewSession:
        self.get_draft_awb_session(session_id)
        updated = self.repo.update_draft_awb_session(session_id, payload)
        self.db.commit()
        self.db.refresh(updated)
        return updated

    def process_approval(
        self,
        session_id: int,
        action: DraftAwbApprovalAction,
        actor_name: str,
    ) -> AirOperationReviewSession:
        """
        Processes dual-approval gate:
        - If role is BROKER, updates broker approval status, timestamp, and approver.
        - If role is IMPORTER, updates importer approval status, timestamp, and approver.
        - If either rejects, status becomes REJECTED and is_blocked_for_clearance stays True.
        - When BOTH broker and importer approve, status becomes APPROVED and is_blocked_for_clearance is lifted (False).
        """
        validate_approval_action(action)
        session = self.get_draft_awb_session(session_id)

        now = datetime.now(timezone.utc)
        role = action.approver_role.upper()
        decision = action.decision.upper()
        other_actor = session.importer_approved_by if role == "BROKER" else session.broker_approved_by
        if not actor_name.strip() or (other_actor and other_actor.casefold() == actor_name.casefold()):
            raise HTTPException(status_code=403, detail="Independent AWB reviewers are required.")

        if role == "BROKER":
            session.broker_approval_status = decision
            session.broker_approved_at = now
            session.broker_approved_by = actor_name
        elif role == "IMPORTER":
            session.importer_approval_status = decision
            session.importer_approved_at = now
            session.importer_approved_by = actor_name

        if action.notes:
            existing_notes = session.notes or ""
            note_line = f"[{now.strftime('%Y-%m-%d %H:%M')}] {role} ({actor_name}): {decision} - {action.notes}"
            session.notes = f"{existing_notes}\n{note_line}".strip()

        # Evaluate dual-approval gate
        if session.broker_approval_status == "REJECTED" or session.importer_approval_status == "REJECTED":
            session.status = "REJECTED"
            session.is_blocked_for_clearance = True
        elif session.broker_approval_status == "APPROVED" and session.importer_approval_status == "APPROVED":
            session.status = "APPROVED"
            session.is_blocked_for_clearance = False
        else:
            session.status = "PENDING_REVIEW"
            session.is_blocked_for_clearance = True

        self.db.commit()
        self.db.refresh(session)
        return session
