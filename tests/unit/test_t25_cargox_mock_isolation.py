"""
Unit Tests for T25: CargoX & Nafeza Mock Isolation & Fail-Closed Production Guards
tests/unit/test_t25_cargox_mock_isolation.py
"""

from datetime import date
import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database.database import Base
from modules.import_files.model import ImportFile
from modules.cargox.model import CargoXEnvelope
from modules.cargox.schemas import (
    CargoXEnvelopeCreate,
    CargoXDocumentCreate,
    CargoXSealAndTransferRequest,
)
from modules.cargox.service import CargoXService
from modules.cargox.nafeza_client import NafezaIntegrationClient as CargoXNafezaClient
from modules.integrations.nafeza_client import NafezaIntegrationClient as IntegrationsNafezaClient
from modules.integrations.cargox_client import CargoXIntegrationClient
from modules.smart_tasks.model import SmartTask
from modules.notifications.model import SystemNotification
from modules.docs_customs_approval.model import CustomsDocumentApproval
from modules.lifecycle_board.model import ShipmentStageActivity


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def sample_import_file(db_session):
    imp_file = ImportFile(
        import_file_code="IMP-2026-T25",
        custom_file_number="Mock Isolation Cargo",
        company_id=1,
        company_name="Al-Sorour Import Co",
        supplier_id=2,
        supplier_name="Suzhou Silk Industrial Ltd",
        acid_number="7595528271020210010",
        bl_number="MEDUST991122",
        booking_no="BKG-MSC-9911",
        vessel_name="MSC ISABELLA",
        current_module="STEP_10",
        current_stage="Phase 5 - Sailing & CargoX",
        progress_percent=65.0,
        next_action="Review CargoX Envelope Documents (SH-03)",
        status="Open",
        owner="Kamal",
    )
    db_session.add(imp_file)
    db_session.commit()
    db_session.refresh(imp_file)

    lc_step = ShipmentStageActivity(
        import_file_code=imp_file.import_file_code,
        step_code="STEP_10",
        status="In-Progress",
    )
    db_session.add(lc_step)

    task = SmartTask(
        task_code="TASK-SH03-T25",
        import_file_id=imp_file.import_file_id,
        import_file_code=imp_file.import_file_code,
        title="CargoX Digital Transfer (SH-03)",
        description="Upload and seal CargoX envelope",
        task_type="CARGOX_TRANSFER",
        priority="High",
        status="Pending",
        assigned_user="Logistics Coordinator",
        due_date=date.today().isoformat(),
        created_by="SYSTEM",
    )
    db_session.add(task)
    db_session.commit()
    return imp_file


def _create_linked_envelope(db_session, sample_import_file, mode: str = "MOCK") -> CargoXEnvelope:
    payload = CargoXEnvelopeCreate(
        import_file_id=sample_import_file.import_file_id,
        acid_number="7595528271020210010",
        importer_company_name="Al-Sorour Import Co",
        supplier_name="Suzhou Silk Industrial Ltd",
        supplier_cargox_id="CX-SUZHOU-9901",
        bl_number="MEDUST991122",
        documents=[
            CargoXDocumentCreate(
                doc_type="Commercial Invoice",
                file_name="inv.pdf",
                verified_against_acid=True,
            ),
            CargoXDocumentCreate(
                doc_type="Packing List",
                file_name="pl.pdf",
                verified_against_acid=True,
            ),
            CargoXDocumentCreate(
                doc_type="Draft B/L",
                file_name="bl.pdf",
                verified_against_acid=True,
            ),
        ],
        mode=mode,
    )
    return CargoXService.create_envelope(db_session, payload, created_by="Kamal")


def test_mock_seal_transfer_does_not_mutate_import_file_lifecycle_or_tasks(
    db_session, sample_import_file, monkeypatch
):
    """T25: Simulated/MOCK CargoX seal-and-transfer must NEVER mutate official ImportFile,
    advance LifecycleBoard STEP_10->STEP_11, complete SH-03 tasks, or create SH-04 tasks/approvals."""
    monkeypatch.setenv("CARGOX_MOCK_MODE", "true")
    envelope = _create_linked_envelope(db_session, sample_import_file, mode="MOCK")

    res = CargoXService.seal_and_transfer_to_customs(
        db_session,
        envelope.envelope_id,
        CargoXSealAndTransferRequest(bl_number="MEDUST991122", mode="MOCK"),
        updated_by="Kamal",
    )

    assert res.success is True
    assert res.mock is True
    assert res.is_simulated is True

    # Official ImportFile state must remain untouched
    db_session.refresh(sample_import_file)
    assert sample_import_file.cargox_envelope_id is None
    assert sample_import_file.cargox_envelope_code is None
    assert sample_import_file.cargox_envelope_status is None
    assert sample_import_file.cargox_transferred_at is None
    assert sample_import_file.current_module == "STEP_10"
    assert sample_import_file.progress_percent == 65.0

    # LifecycleBoard must NOT advance to STEP_11
    step_10 = (
        db_session.query(ShipmentStageActivity)
        .filter(
            ShipmentStageActivity.import_file_code == sample_import_file.import_file_code,
            ShipmentStageActivity.step_code == "STEP_10",
        )
        .first()
    )
    step_11 = (
        db_session.query(ShipmentStageActivity)
        .filter(
            ShipmentStageActivity.import_file_code == sample_import_file.import_file_code,
            ShipmentStageActivity.step_code == "STEP_11",
        )
        .first()
    )
    assert step_10.status == "In-Progress"
    assert step_11 is None

    # SH-03 task must stay Pending; SH-04 task must NOT be created
    sh03_task = (
        db_session.query(SmartTask)
        .filter(
            SmartTask.import_file_id == sample_import_file.import_file_id,
            SmartTask.task_type == "CARGOX_TRANSFER",
        )
        .first()
    )
    sh04_task = (
        db_session.query(SmartTask)
        .filter(
            SmartTask.import_file_id == sample_import_file.import_file_id,
            SmartTask.task_type == "ORIGINAL_DOCS_RECEIPT",
        )
        .first()
    )
    assert sh03_task.status == "Pending"
    assert sh04_task is None

    # No official approval or stage progression notification created
    approval = (
        db_session.query(CustomsDocumentApproval)
        .filter(CustomsDocumentApproval.import_file_id == sample_import_file.import_file_id)
        .first()
    )
    notif = (
        db_session.query(SystemNotification)
        .filter(
            SystemNotification.entity_type == "ImportFile",
            SystemNotification.entity_id == sample_import_file.import_file_id,
        )
        .first()
    )
    assert approval is None
    assert notif is None


def test_direct_workflow_call_blocked_when_mock_mode_enabled(
    db_session, sample_import_file, monkeypatch
):
    """T25: Calling _handle_cargox_seal_transfer_workflow directly in mock mode must no-op safely."""
    monkeypatch.setenv("CARGOX_MOCK_MODE", "true")
    envelope = _create_linked_envelope(db_session, sample_import_file, mode="MOCK")

    CargoXService._handle_cargox_seal_transfer_workflow(db_session, envelope, updated_by="Kamal")

    db_session.refresh(sample_import_file)
    assert sample_import_file.cargox_envelope_id is None
    assert sample_import_file.current_module == "STEP_10"
    assert (
        db_session.query(SmartTask)
        .filter(
            SmartTask.import_file_id == sample_import_file.import_file_id,
            SmartTask.task_type == "ORIGINAL_DOCS_RECEIPT",
        )
        .first()
        is None
    )


def test_request_production_mode_still_isolated_when_env_mock_is_true(
    db_session, sample_import_file, monkeypatch
):
    """T25: When CARGOX_MOCK_MODE=true at environment level, even mode='PRODUCTION' in request
    is treated as simulated and must NOT mutate official ImportFile or LifecycleBoard."""
    monkeypatch.setenv("CARGOX_MOCK_MODE", "true")
    envelope = _create_linked_envelope(db_session, sample_import_file, mode="PRODUCTION")

    res = CargoXService.seal_and_transfer_to_customs(
        db_session,
        envelope.envelope_id,
        CargoXSealAndTransferRequest(bl_number="MEDUST991122", mode="PRODUCTION"),
        updated_by="Kamal",
    )

    assert res.mock is True
    assert res.is_simulated is True
    db_session.refresh(sample_import_file)
    assert sample_import_file.cargox_envelope_id is None
    assert sample_import_file.current_module == "STEP_10"


def test_nafeza_client_production_fails_closed_against_fake_acid(monkeypatch):
    """T25: In PRODUCTION mode (CARGOX_MOCK_MODE=false), both NafezaIntegrationClient classes
    must fail closed rather than generating a fake random ACID number with status='APPROVED'."""
    monkeypatch.setenv("CARGOX_MOCK_MODE", "false")
    monkeypatch.setenv("EGY_TRUST_PKI_KEY", "real_hardware_pki_token_for_test_only")

    cargox_nafeza = CargoXNafezaClient(mode="PRODUCTION")
    with pytest.raises(HTTPException) as exc1:
        cargox_nafeza.request_acid_number(
            importer_id="100-200-300",
            exporter_id="EXP-CN-01",
            exporter_country_code="CN",
            tariff_hs_codes=["8471.30.00"],
            invoice_value_usd=10000.0,
        )
    assert exc1.value.status_code == 503

    integ_nafeza = IntegrationsNafezaClient(mode="PRODUCTION")
    with pytest.raises(HTTPException) as exc2:
        integ_nafeza.request_acid_number(
            importer_id="100-200-300",
            exporter_id="EXP-CN-01",
            exporter_country_code="CN",
            tariff_hs_codes=["8471.30.00"],
            invoice_value_usd=10000.0,
        )
    assert exc2.value.status_code == 503


def test_nafeza_client_mock_mode_labels_simulated(monkeypatch):
    """T25: In MOCK mode, NafezaIntegrationClient returns explicit mock=True and is_simulated=True."""
    monkeypatch.setenv("CARGOX_MOCK_MODE", "true")

    c1 = CargoXNafezaClient(mode="MOCK")
    r1 = c1.request_acid_number("100-200-300", "EXP-1", "CN", ["8471.30.00"], 10000.0)
    assert r1["mock"] is True
    assert r1["is_simulated"] is True

    c2 = IntegrationsNafezaClient(mode="MOCK")
    r2 = c2.request_acid_number("100-200-300", "EXP-1", "CN", ["8471.30.00"], 10000.0)
    assert r2["mock"] is True
    assert r2["is_simulated"] is True


def test_cargox_client_production_without_live_gateway_fails_closed(monkeypatch):
    """T25: In PRODUCTION mode without live CargoX API config, CargoXIntegrationClient must fail closed."""
    monkeypatch.setenv("CARGOX_MOCK_MODE", "false")
    monkeypatch.delenv("CARGOX_API_URL", raising=False)
    monkeypatch.delenv("CARGOX_API_TOKEN", raising=False)
    monkeypatch.setenv("EGY_TRUST_PKI_KEY", "real_hardware_pki_token_for_test_only")

    client = CargoXIntegrationClient(mode="PRODUCTION")
    with pytest.raises(HTTPException) as exc_create:
        client.create_envelope("7595528271020210010", "IMP", "CGX-EXP", ["Commercial Invoice"])
    assert exc_create.value.status_code == 503

    with pytest.raises(HTTPException) as exc_transfer:
        client.transfer_envelope_to_customs("CGX-ENV-001", "BL-123456")
    assert exc_transfer.value.status_code == 503
    assert exc_create.value.detail["code"] == "INTEGRATION_ADAPTER_UNAVAILABLE"
    assert exc_transfer.value.detail["code"] == "INTEGRATION_ADAPTER_UNAVAILABLE"


def test_cargox_client_mock_mode_works_without_token(monkeypatch):
    """SEC-DEMO-TOKEN: MOCK mode must have no fallback demo token and succeed without CARGOX_API_TOKEN."""
    monkeypatch.setenv("CARGOX_MOCK_MODE", "true")
    monkeypatch.delenv("CARGOX_API_URL", raising=False)
    monkeypatch.delenv("CARGOX_API_TOKEN", raising=False)

    client = CargoXIntegrationClient(mode="MOCK")
    assert client.api_token is None

    env = client.create_envelope("7595528271020210010", "IMP-1", "CGX-EXP-1", ["Commercial Invoice"])
    assert env["status"] == "ENVELOPE_CREATED"
    assert env["mock"] is True
    assert env["is_simulated"] is True

    xfer = client.transfer_envelope_to_customs(env["envelope_id"], "BL-998877")
    assert xfer["status"] == "TRANSFERRED_TO_EGYPTIAN_CUSTOMS"
    assert xfer["mock"] is True


@pytest.mark.parametrize("mode", ["PRODUCTION", "STAGING", None])
def test_cargox_client_non_mock_without_token_fails_closed_unconfigured(monkeypatch, mode):
    """SEC-DEMO-TOKEN: Any non-MOCK mode without token fails closed with UNCONFIGURED and no secret leak."""
    monkeypatch.setenv("CARGOX_MOCK_MODE", "false")
    monkeypatch.delenv("CARGOX_INTEGRATION_MODE", raising=False)
    monkeypatch.setenv("CARGOX_API_URL", "https://cargox.invalid")
    monkeypatch.delenv("CARGOX_API_TOKEN", raising=False)

    client = CargoXIntegrationClient(mode=mode)
    assert client.api_token is None

    with pytest.raises(HTTPException) as exc_info:
        client.create_envelope("7595528271020210010", "IMP-1", "CGX-EXP-1", ["Commercial Invoice"])
    assert exc_info.value.status_code == 503
    assert exc_info.value.detail["code"] == "INTEGRATION_ADAPTER_UNAVAILABLE"


def test_cargox_client_rejects_demo_token_and_does_not_leak_secrets(monkeypatch):
    """SEC-DEMO-TOKEN: Demo placeholder token is treated as UNCONFIGURED and secrets are never echoed."""
    from modules.cargox.mock_mode import is_cargox_live_configured

    monkeypatch.setenv("CARGOX_MOCK_MODE", "false")
    monkeypatch.setenv("CARGOX_API_URL", "https://cargox.invalid")
    demo_tok = "CARGOX_DEMO_" + "TOKEN_2026"
    monkeypatch.setenv("CARGOX_API_TOKEN", demo_tok)

    assert is_cargox_live_configured() is False

    client = CargoXIntegrationClient(mode="PRODUCTION")
    with pytest.raises(HTTPException) as exc_demo:
        client.create_envelope("7595528271020210010", "IMP-1", "CGX-EXP-1", ["Commercial Invoice"])
    assert exc_demo.value.status_code == 503
    assert exc_demo.value.detail["code"] == "INTEGRATION_ADAPTER_UNAVAILABLE"
    assert demo_tok not in str(exc_demo.value.detail)

    # Explicit token with missing URL must also fail closed without leaking the token value
    monkeypatch.delenv("CARGOX_API_URL", raising=False)
    monkeypatch.delenv("CARGOX_API_TOKEN", raising=False)
    secret_tok = "super_secret_live_token_abc999"
    client_with_tok = CargoXIntegrationClient(mode="PRODUCTION", api_token=secret_tok)
    with pytest.raises(HTTPException) as exc_secret:
        client_with_tok.create_envelope("7595528271020210010", "IMP-1", "CGX-EXP-1", ["Commercial Invoice"])
    assert exc_secret.value.status_code == 503
    assert exc_secret.value.detail["code"] == "INTEGRATION_ADAPTER_UNAVAILABLE"
    assert secret_tok not in str(exc_secret.value.detail)
