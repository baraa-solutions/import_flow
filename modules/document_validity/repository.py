"""SQLAlchemy repository for document validity rules, GAFTA countries, and report sources."""

from __future__ import annotations

from typing import List, Optional, Tuple

from sqlalchemy.orm import Session, joinedload

from modules.cargo_insurance.model import CargoInsuranceCertificate
from modules.import_documentation.model import (
    CertificateOfOriginReviewSession,
    InspectionCertificateReviewSession,
)
from modules.import_files.model import ImportFile

from .model import DocumentValidityRule, GaftaMemberCountry


class DocumentValidityRepository:
    def __init__(self, db: Session):
        self.db = db

    def list_rules(self, *, include_inactive: bool = False) -> List[DocumentValidityRule]:
        query = self.db.query(DocumentValidityRule)
        if not include_inactive:
            query = query.filter(DocumentValidityRule.is_active.is_(True))
        return query.order_by(DocumentValidityRule.document_type.asc(), DocumentValidityRule.rule_code.asc()).all()

    def get_rule_by_id(self, rule_id: int) -> Optional[DocumentValidityRule]:
        return (
            self.db.query(DocumentValidityRule)
            .filter(DocumentValidityRule.rule_id == rule_id)
            .first()
        )

    def get_rule_by_code(self, rule_code: str) -> Optional[DocumentValidityRule]:
        return (
            self.db.query(DocumentValidityRule)
            .filter(DocumentValidityRule.rule_code == rule_code)
            .first()
        )

    def add_rule(self, rule: DocumentValidityRule) -> DocumentValidityRule:
        self.db.add(rule)
        self.db.commit()
        self.db.refresh(rule)
        return rule

    def save_rule(self, rule: DocumentValidityRule) -> DocumentValidityRule:
        self.db.commit()
        self.db.refresh(rule)
        return rule

    def list_gafta_members(self, *, include_inactive: bool = False) -> List[GaftaMemberCountry]:
        query = self.db.query(GaftaMemberCountry)
        if not include_inactive:
            query = query.filter(GaftaMemberCountry.is_active.is_(True))
        return query.order_by(GaftaMemberCountry.country_code.asc()).all()

    def get_gafta_member_by_code(self, country_code: str) -> Optional[GaftaMemberCountry]:
        return (
            self.db.query(GaftaMemberCountry)
            .filter(GaftaMemberCountry.country_code == country_code)
            .first()
        )

    def save_gafta_member(self, member: GaftaMemberCountry) -> GaftaMemberCountry:
        self.db.commit()
        self.db.refresh(member)
        return member

    def list_active_coo_sessions(self) -> List[Tuple[CertificateOfOriginReviewSession, Optional[ImportFile]]]:
        return (
            self.db.query(CertificateOfOriginReviewSession, ImportFile)
            .outerjoin(
                ImportFile,
                CertificateOfOriginReviewSession.import_file_id == ImportFile.import_file_id,
            )
            .filter(CertificateOfOriginReviewSession.is_active.is_(True))
            .order_by(CertificateOfOriginReviewSession.coo_review_id.asc())
            .all()
        )

    def list_active_insurance_certificates(self) -> List[Tuple[CargoInsuranceCertificate, Optional[ImportFile]]]:
        return (
            self.db.query(CargoInsuranceCertificate, ImportFile)
            .outerjoin(
                ImportFile,
                CargoInsuranceCertificate.import_file_id == ImportFile.import_file_id,
            )
            .filter(CargoInsuranceCertificate.is_active.is_(True))
            .order_by(CargoInsuranceCertificate.certificate_id.asc())
            .all()
        )

    def list_active_inspection_sessions(self) -> List[Tuple[InspectionCertificateReviewSession, Optional[ImportFile]]]:
        return (
            self.db.query(InspectionCertificateReviewSession, ImportFile)
            .options(joinedload(InspectionCertificateReviewSession.inspection_request))
            .outerjoin(
                ImportFile,
                InspectionCertificateReviewSession.import_file_id == ImportFile.import_file_id,
            )
            .filter(InspectionCertificateReviewSession.is_active.is_(True))
            .order_by(InspectionCertificateReviewSession.inspection_review_id.asc())
            .all()
        )
