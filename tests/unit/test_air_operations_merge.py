"""Regression tests for operational AWB reviews after company integration."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi import HTTPException

from modules.air_operations.repository import AirFreightRepository
from modules.air_operations.router import submit_draft_awb_approval
from modules.air_operations.schemas import AirOperationReviewSessionUpdate, DraftAwbApprovalAction
from modules.air_operations.service import AirFreightService
from modules.customs_clearance import service as clearance


def test_independent_reviewers_and_material_change(monkeypatch):
    db = Mock()
    row = SimpleNamespace(
        broker_approved_by=None, importer_approved_by=None,
        broker_approval_status="PENDING", importer_approval_status="PENDING",
        status="PENDING_REVIEW", is_blocked_for_clearance=True,
    )
    service = AirFreightService(db)
    monkeypatch.setattr(service, "get_draft_awb_session", lambda _: row)
    broker = DraftAwbApprovalAction(approver_role="BROKER", decision="APPROVED")
    importer = DraftAwbApprovalAction(approver_role="IMPORTER", decision="APPROVED")
    service.process_approval(1, broker, "Reviewer")
    assert row.is_blocked_for_clearance
    with pytest.raises(HTTPException) as exc:
        service.process_approval(1, importer, "reviewer")
    assert exc.value.status_code == 403
    service.process_approval(1, importer, "Other")
    assert not row.is_blocked_for_clearance
    repo = AirFreightRepository(db)
    monkeypatch.setattr(repo, "get_draft_awb_session_by_id", lambda _: row)
    repo.update_draft_awb_session(1, AirOperationReviewSessionUpdate(gross_weight_kg=13))
    assert row.is_blocked_for_clearance
    assert row.broker_approved_by is row.importer_approved_by is None


def test_cannot_claim_another_approval_role():
    action = DraftAwbApprovalAction(approver_role="BROKER", decision="APPROVED")
    with pytest.raises(HTTPException) as exc:
        submit_draft_awb_approval(1, action, Mock(), SimpleNamespace(role="OPERATOR", username="operator"))
    assert exc.value.status_code == 403


def test_pending_awb_prevents_release(monkeypatch):
    monkeypatch.setattr(clearance, "validate_not_released", lambda *_: None)
    monkeypatch.setattr(clearance, "validate_acid_not_expired_for_release", lambda *_: None)
    db = Mock()
    db.query.return_value.filter.return_value.first.return_value = (7,)
    with pytest.raises(HTTPException) as exc:
        clearance._issue_release(db, SimpleNamespace(import_file_id=3), None, None, "operator")
    assert exc.value.status_code == 409
    assert "AWB" in exc.value.detail
    db.commit.assert_not_called()
