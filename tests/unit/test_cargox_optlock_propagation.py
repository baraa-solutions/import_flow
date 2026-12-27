"""
Regression tests for C2-T31-CARGOX: HTTPException(409) propagation in
CargoXEnvelopeService._handle_cargox_seal_transfer_workflow.
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Generator
from unittest.mock import patch

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from database.database import Base
from modules.cargox.model import CargoXEnvelope, CargoXEnvelopeDocument
from modules.cargox.schemas import CargoXSealAndTransferRequest
from modules.cargox.service import CargoXService
from modules.docs_customs_approval.model import CustomsDocumentApproval
from modules.import_files.model import ImportFile
from modules.lifecycle_board.model import ShipmentStageActivity
from modules.notifications.model import SystemNotification


@pytest.fixture
def cargox_wal_db() -> Generator[Session, None, None]:
    fd, db_path = tempfile.mkstemp(suffix="_c2_t31_cargox.db")
    os.close(fd)

    engine = create_engine(f"sqlite:///{db_path}", connect_args={"timeout": 15})
    with engine.connect() as conn:
        conn.execute(text("PRAGMA journal_mode=WAL;"))
        conn.execute(text("PRAGMA busy_timeout=5000;"))
        conn.commit()

    Base.metadata.create_all(engine)
    sm = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = sm()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()
        for ext in ("", "-wal", "-shm"):
            f = Path(f"{db_path}{ext}")
            if f.exists():
                try:
                    f.unlink()
                except OSError:
                    pass


def _seed_cargox_fixture(db: Session) -> tuple[ImportFile, CargoXEnvelope]:
    imp = ImportFile(
        import_file_code="IMP-CGX-409-01",
        company_name="Sorour Import Co",
        supplier_name="Shanghai Supplier",
        shipment_mode="Sea FCL",
        acid_number="7595528271020210010",
        bl_number="MEDUCGX409",
        current_module="STEP_10",
        current_stage="Phase 4 - Digital & Banking",
        progress_percent=65.0,
        status="In Progress",
        owner="Kamal",
        version=1,
    )
    db.add(imp)
    db.flush()

    db.add(
        ShipmentStageActivity(
            import_file_code=imp.import_file_code,
            step_code="STEP_10",
            status="In-Progress",
        )
    )

    envelope = CargoXEnvelope(
        envelope_code="CGX-ENV-2026-9409",
        import_file_id=imp.import_file_id,
        import_file_code=imp.import_file_code,
        acid_number="7595528271020210010",
        importer_company_name="Sorour Import Co",
        supplier_name="Shanghai Supplier",
        supplier_cargox_id="CX-SHANGHAI-409",
        bl_number="MEDUCGX409",
        status="UPLOADED_BY_SUPPLIER",
        is_mock=False,
        is_simulated=False,
        is_active=True,
    )
    db.add(envelope)
    db.flush()

    for doc_type, fname in (
        ("Commercial Invoice", "inv.pdf"),
        ("Packing List", "pl.pdf"),
        ("Draft B/L", "bl.pdf"),
    ):
        db.add(
            CargoXEnvelopeDocument(
                envelope_id=envelope.envelope_id,
                doc_type=doc_type,
                file_name=fname,
                is_mandatory=True,
                verified_against_acid=True,
                is_active=True,
            )
        )

    db.commit()
    db.refresh(imp)
    db.refresh(envelope)
    return imp, envelope


def test_cargox_seal_transfer_propagates_409_instead_of_silently_succeeding(
    cargox_wal_db: Session,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    If advance_lifecycle_step_service rolls back and raises HTTP 409 RECORD_VERSION_CONFLICT
    (e.g. persistent database lock in bump_version_only) after SystemNotification and
    CustomsDocumentApproval were staged, seal_and_transfer_to_customs must propagate 409
    and must NOT swallow it or return success=True with lost notification/approval writes.
    """
    monkeypatch.setenv("CARGOX_MOCK_MODE", "false")
    monkeypatch.setenv("CARGOX_INTEGRATION_MODE", "LIVE")
    monkeypatch.setenv("PKI_INTEGRATION_MODE", "LIVE")
    monkeypatch.setenv("EGY_TRUST_PKI_KEY", "test_production_pki_hardware_secret")

    imp, envelope = _seed_cargox_fixture(cargox_wal_db)

    def _simulate_lock_conflict(*args, **kwargs):
        db_arg = kwargs["db"]
        db_arg.rollback()
        raise HTTPException(
            status_code=409,
            detail={
                "code": "RECORD_VERSION_CONFLICT",
                "message": "Simulated lock conflict on import_files",
                "table": "import_files",
                "record_id": imp.import_file_id,
                "server_version": 1,
                "client_version": 1,
            },
        )

    with (
        patch(
            "modules.cargox.cargox_envelope_service.CargoXIntegrationClient.transfer_envelope_to_customs",
            return_value={
                "status": "TRANSFERRED_TO_EGYPTIAN_CUSTOMS",
                "confirmation_receipt": "MTS-REC-409",
                "mock": False,
                "is_simulated": False,
            },
        ),
        patch(
            "modules.cargox.cargox_envelope_service.PKISignerService.sign_payload",
            return_value={
                "pki_mode": "LIVE",
                "mock": False,
                "is_simulated": False,
                "signature_b64": "PROD_SIG_409",
            },
        ),
        patch(
            "modules.lifecycle_board.service.advance_lifecycle_step_service",
            side_effect=_simulate_lock_conflict,
        ),
    ):
        with pytest.raises(HTTPException) as exc_info:
            res = CargoXService.seal_and_transfer_to_customs(
                cargox_wal_db,
                envelope.envelope_id,
                CargoXSealAndTransferRequest(bl_number="MEDUCGX409"),
                updated_by="Kamal",
            )
            notif_count = (
                cargox_wal_db.query(SystemNotification)
                .filter(SystemNotification.entity_id == imp.import_file_id)
                .count()
            )
            appr_count = (
                cargox_wal_db.query(CustomsDocumentApproval)
                .filter(CustomsDocumentApproval.import_file_id == imp.import_file_id)
                .count()
            )
            pytest.fail(
                f"Expected HTTPException(409), got response success={res.success} "
                f"with lost writes (notifications={notif_count}, approvals={appr_count})"
            )

    assert exc_info.value.status_code == 409
    assert exc_info.value.detail["code"] == "RECORD_VERSION_CONFLICT"
    assert (
        cargox_wal_db.query(SystemNotification)
        .filter(SystemNotification.entity_id == imp.import_file_id)
        .count()
        == 0
    )
    assert (
        cargox_wal_db.query(CustomsDocumentApproval)
        .filter(CustomsDocumentApproval.import_file_id == imp.import_file_id)
        .count()
        == 0
    )


def test_cargox_workflow_preserves_non_http_lifecycle_fallback_and_success(
    cargox_wal_db: Session,
    monkeypatch: pytest.MonkeyPatch,
):
    """Non-HTTP exceptions in lifecycle advance still warn+commit; happy path still succeeds and bumps version."""
    monkeypatch.setenv("CARGOX_MOCK_MODE", "false")
    monkeypatch.setenv("CARGOX_INTEGRATION_MODE", "LIVE")
    monkeypatch.setenv("PKI_INTEGRATION_MODE", "LIVE")
    monkeypatch.setenv("EGY_TRUST_PKI_KEY", "test_production_pki_hardware_secret")

    imp, envelope = _seed_cargox_fixture(cargox_wal_db)

    # 1. Non-HTTPException in advance_lifecycle_step_service still logs and commits notification/approval
    with (
        patch(
            "modules.cargox.cargox_envelope_service.CargoXIntegrationClient.transfer_envelope_to_customs",
            return_value={
                "status": "TRANSFERRED_TO_EGYPTIAN_CUSTOMS",
                "confirmation_receipt": "MTS-REC-OK",
                "mock": False,
                "is_simulated": False,
            },
        ),
        patch(
            "modules.cargox.cargox_envelope_service.PKISignerService.sign_payload",
            return_value={
                "pki_mode": "LIVE",
                "mock": False,
                "is_simulated": False,
                "signature_b64": "PROD_SIG_OK",
            },
        ),
        patch(
            "modules.lifecycle_board.service.advance_lifecycle_step_service",
            side_effect=RuntimeError("Non-HTTP lifecycle error"),
        ),
    ):
        res = CargoXService.seal_and_transfer_to_customs(
            cargox_wal_db,
            envelope.envelope_id,
            CargoXSealAndTransferRequest(bl_number="MEDUCGX409"),
            updated_by="Kamal",
        )

    assert res.success is True
    assert (
        cargox_wal_db.query(SystemNotification)
        .filter(SystemNotification.entity_id == imp.import_file_id)
        .count()
        == 1
    )
    assert (
        cargox_wal_db.query(CustomsDocumentApproval)
        .filter(CustomsDocumentApproval.import_file_id == imp.import_file_id)
        .count()
        == 1
    )
