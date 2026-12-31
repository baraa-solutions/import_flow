"""
Repository for Pre-Shipment Inspection Requests (Step 7 / BP-016).
Handles DB persistence, filtering, soft-delete, and sequence generation.
"""
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy import or_
from sqlalchemy.orm import Session

from modules.common.sequence_generator import next_yearly_code
from .model import InspectionRequest

REQUEST_CODE_PREFIX = "INSP-REQ"


def generate_request_code(db: Session) -> str:
    """Generates sequential request code e.g. INSP-REQ-2026-0001."""
    return next_yearly_code(db, InspectionRequest.request_code, REQUEST_CODE_PREFIX, pad=4)


def create_inspection_request(db: Session, data: Dict[str, Any], user: str = "System") -> InspectionRequest:
    if "request_code" not in data or not data["request_code"]:
        data["request_code"] = generate_request_code(db)
    data["created_by"] = user
    data["updated_by"] = user

    request_obj = InspectionRequest(**data)
    db.add(request_obj)
    db.commit()
    db.refresh(request_obj)
    return request_obj


def get_inspection_request_by_id(db: Session, request_id: int, active_only: bool = True) -> Optional[InspectionRequest]:
    query = db.query(InspectionRequest).filter(InspectionRequest.request_id == request_id)
    if active_only:
        query = query.filter(InspectionRequest.is_active == True)
    return query.first()


def get_inspection_request_by_code(db: Session, request_code: str, active_only: bool = True) -> Optional[InspectionRequest]:
    query = db.query(InspectionRequest).filter(InspectionRequest.request_code == request_code)
    if active_only:
        query = query.filter(InspectionRequest.is_active == True)
    return query.first()


def get_inspection_requests_by_file_id(db: Session, import_file_id: int, active_only: bool = True) -> List[InspectionRequest]:
    query = db.query(InspectionRequest).filter(InspectionRequest.import_file_id == import_file_id)
    if active_only:
        query = query.filter(InspectionRequest.is_active == True)
    return query.order_by(InspectionRequest.request_id.desc()).all()


def list_inspection_requests(
    db: Session,
    import_file_id: Optional[int] = None,
    status: Optional[str] = None,
    search: Optional[str] = None,
    skip: int = 0,
    limit: int = 50,
    active_only: bool = True,
) -> Tuple[List[InspectionRequest], int]:
    query = db.query(InspectionRequest)
    if active_only:
        query = query.filter(InspectionRequest.is_active == True)
    if import_file_id:
        query = query.filter(InspectionRequest.import_file_id == import_file_id)
    if status and status.strip():
        query = query.filter(InspectionRequest.status == status.strip())
    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.filter(
            or_(
                InspectionRequest.request_code.ilike(term),
                InspectionRequest.import_file_code.ilike(term),
                InspectionRequest.inspection_body_name.ilike(term),
                InspectionRequest.certificate_number.ilike(term),
                InspectionRequest.product_summary.ilike(term),
                InspectionRequest.supplier_name.ilike(term),
            )
        )

    total = query.count()
    items = query.order_by(InspectionRequest.request_id.desc()).offset(skip).limit(limit).all()
    return items, total


def update_inspection_request(
    db: Session, request_id: int, update_data: Dict[str, Any], user: str = "System"
) -> Optional[InspectionRequest]:
    req = get_inspection_request_by_id(db, request_id, active_only=True)
    if not req:
        return None

    update_data["updated_by"] = user
    update_data["updated_at"] = datetime.now(timezone.utc)

    for key, value in update_data.items():
        if key != "version" and hasattr(req, key):
            setattr(req, key, value)

    db.commit()
    db.refresh(req)
    return req


def soft_delete_inspection_request(db: Session, request_id: int, user: str = "System") -> bool:
    req = get_inspection_request_by_id(db, request_id, active_only=True)
    if not req:
        return False

    req.is_active = False
    req.updated_by = user
    req.updated_at = datetime.now(timezone.utc)
    db.commit()
    return True
