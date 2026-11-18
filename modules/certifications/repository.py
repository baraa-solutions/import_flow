"""
Company Certifications Repository (Data Access Layer).
"""
from datetime import datetime, timezone
from typing import Any, Dict, Optional
from sqlalchemy.orm import Session

from .model import CompanyCertifications


def get_by_company_id(db: Session, company_id: int) -> Optional[CompanyCertifications]:
    """Retrieve certifications record for a given company ID."""
    return db.query(CompanyCertifications).filter(CompanyCertifications.company_id == company_id).first()


def create(
    db: Session,
    data: Dict[str, Any],
    created_by: Optional[str] = None
) -> CompanyCertifications:
    """Create a new certifications record for a company."""
    clean_data = {k: v for k, v in data.items() if hasattr(CompanyCertifications, k)}
    if created_by:
        clean_data["created_by"] = created_by
    certs = CompanyCertifications(**clean_data)
    db.add(certs)
    db.commit()
    db.refresh(certs)
    return certs


def update(
    db: Session,
    certs: CompanyCertifications,
    data: Dict[str, Any],
    updated_by: Optional[str] = None
) -> CompanyCertifications:
    """Update existing certifications record."""
    for key, value in data.items():
        if hasattr(certs, key) and key not in ("id", "company_id", "created_at"):
            setattr(certs, key, value)
    certs.updated_at = datetime.now(timezone.utc)
    if updated_by:
        certs.updated_by = updated_by
    db.commit()
    db.refresh(certs)
    return certs


def delete(db: Session, certs: CompanyCertifications) -> bool:
    """Delete certifications record."""
    db.delete(certs)
    db.commit()
    return True
