"""
Company Certifications Repository (Data Access Layer).
"""
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from modules.common.sequence_generator import next_yearly_code
from .model import CertificateRecord, CompanyCertifications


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
        if hasattr(certs, key) and key not in ("id", "company_id", "created_at", "version"):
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


# ==============================================================================
# CertificateRecord Repository (G-39)
# ==============================================================================

def generate_certificate_code(db: Session) -> str:
    return next_yearly_code(db, CertificateRecord.certificate_code, "CERT", pad=4)


def list_certificate_records(db: Session, include_inactive: bool = False) -> List[CertificateRecord]:
    query = db.query(CertificateRecord)
    if not include_inactive:
        query = query.filter(CertificateRecord.is_active == True)
    return query.order_by(CertificateRecord.id.desc()).all()


def get_certificate_record(db: Session, record_id: int, include_inactive: bool = False) -> Optional[CertificateRecord]:
    query = db.query(CertificateRecord).filter(CertificateRecord.id == record_id)
    if not include_inactive:
        query = query.filter(CertificateRecord.is_active == True)
    return query.first()


def create_certificate_record(
    db: Session,
    data: Dict[str, Any],
    created_by: Optional[str] = None,
) -> CertificateRecord:
    clean = {k: v for k, v in data.items() if hasattr(CertificateRecord, k)}
    clean["certificate_code"] = generate_certificate_code(db)
    clean["is_active"] = True
    if created_by:
        clean["created_by"] = created_by
        clean["updated_by"] = created_by
    record = CertificateRecord(**clean)
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def update_certificate_record(
    db: Session,
    record: CertificateRecord,
    data: Dict[str, Any],
    updated_by: Optional[str] = None,
) -> CertificateRecord:
    for key, value in data.items():
        if hasattr(record, key) and key not in ("id", "certificate_code", "created_at", "created_by", "is_active", "version"):
            setattr(record, key, value)
    record.updated_at = datetime.now(timezone.utc)
    if updated_by:
        record.updated_by = updated_by
    db.commit()
    db.refresh(record)
    return record


def soft_delete_certificate_record(
    db: Session,
    record: CertificateRecord,
    updated_by: Optional[str] = None,
) -> CertificateRecord:
    record.is_active = False
    record.updated_at = datetime.now(timezone.utc)
    if updated_by:
        record.updated_by = updated_by
    db.commit()
    db.refresh(record)
    return record
