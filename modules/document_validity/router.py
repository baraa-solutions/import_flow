"""FastAPI router for document validity rules, GAFTA engine, report, and Excel export."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from database.database import get_db
from modules.auth.permissions import is_admin_user, require_permission
from modules.users.model import User

from .schemas import (
    DocumentValidityReportResponse,
    DocumentValidityRuleCreate,
    DocumentValidityRuleListResponse,
    DocumentValidityRuleResponse,
    DocumentValidityRuleUpdate,
    GaftaEvaluateRequest,
    GaftaEvaluateResponse,
    GaftaMemberListResponse,
    GaftaMemberResponse,
    GaftaMemberUpdate,
    SeedDocumentValidityResponse,
)
from .service import DocumentValidityService

router = APIRouter(
    prefix="/api/v1/document-validity",
    tags=["Document Validity & GAFTA"],
)


@router.get("/rules", response_model=DocumentValidityRuleListResponse)
def list_document_validity_rules(
    include_inactive: bool = Query(False),
    current_user: User = Depends(require_permission("master_data.view")),
    db: Session = Depends(get_db),
):
    return DocumentValidityService(db).list_rules(include_inactive=include_inactive)


@router.post("/rules", response_model=DocumentValidityRuleResponse, status_code=201)
def create_document_validity_rule(
    payload: DocumentValidityRuleCreate,
    current_user: User = Depends(require_permission("master_data.edit")),
    db: Session = Depends(get_db),
):
    return DocumentValidityService(db).create_rule(
        payload,
        performed_by=current_user.username,
        is_owner=is_admin_user(current_user),
    )


@router.put("/rules/{rule_id}", response_model=DocumentValidityRuleResponse)
def update_document_validity_rule(
    rule_id: int,
    payload: DocumentValidityRuleUpdate,
    current_user: User = Depends(require_permission("master_data.edit")),
    db: Session = Depends(get_db),
):
    return DocumentValidityService(db).update_rule(
        rule_id,
        payload,
        performed_by=current_user.username,
        is_owner=is_admin_user(current_user),
    )


@router.delete("/rules/{rule_id}", response_model=DocumentValidityRuleResponse)
def delete_document_validity_rule(
    rule_id: int,
    owner_approved: bool = Query(False),
    version: Optional[int] = Query(None, ge=1, description="Expected record version for optimistic locking"),
    current_user: User = Depends(require_permission("master_data.edit")),
    db: Session = Depends(get_db),
):
    return DocumentValidityService(db).soft_delete_rule(
        rule_id,
        performed_by=current_user.username,
        is_owner=is_admin_user(current_user),
        owner_approved=owner_approved,
        expected_version=version,
    )


@router.get("/gafta-members", response_model=GaftaMemberListResponse)
def list_gafta_members(
    include_inactive: bool = Query(False),
    current_user: User = Depends(require_permission("master_data.view")),
    db: Session = Depends(get_db),
):
    return DocumentValidityService(db).list_gafta_members(include_inactive=include_inactive)


@router.put("/gafta-members/{country_code}", response_model=GaftaMemberResponse)
def update_gafta_member(
    country_code: str,
    payload: GaftaMemberUpdate,
    current_user: User = Depends(require_permission("master_data.edit")),
    db: Session = Depends(get_db),
):
    return DocumentValidityService(db).update_gafta_member(
        country_code,
        payload,
        performed_by=current_user.username,
        is_owner=is_admin_user(current_user),
    )


@router.post("/evaluate-gafta", response_model=GaftaEvaluateResponse)
def evaluate_gafta_eligibility(
    payload: GaftaEvaluateRequest,
    current_user: User = Depends(require_permission("master_data.view")),
    db: Session = Depends(get_db),
):
    return DocumentValidityService(db).evaluate_gafta(payload)


@router.get("/report", response_model=DocumentValidityReportResponse)
def get_document_validity_report(
    status: Optional[str] = Query(None),
    document_type: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    current_user: User = Depends(require_permission("reports.view")),
    db: Session = Depends(get_db),
):
    return DocumentValidityService(db).build_report(
        status_filter=status,
        document_type_filter=document_type,
        search=search,
    )


@router.get("/report/export")
def export_document_validity_report(
    status: Optional[str] = Query(None),
    document_type: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    current_user: User = Depends(require_permission("reports.export")),
    db: Session = Depends(get_db),
):
    xlsx_bytes = DocumentValidityService(db).export_report_excel(
        status_filter=status,
        document_type_filter=document_type,
        search=search,
    )
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": 'attachment; filename="Document Validity - ALL.xlsx"'
        },
    )


@router.post("/seed", response_model=SeedDocumentValidityResponse)
def seed_document_validity_data(
    current_user: User = Depends(require_permission("master_data.edit")),
    db: Session = Depends(get_db),
):
    return DocumentValidityService(db).seed(performed_by=current_user.username)
