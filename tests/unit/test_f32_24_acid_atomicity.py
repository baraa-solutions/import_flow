"""
Tests for F32:24 + BE03-T06:
1. Saving or updating an ACID session and synchronizing its issued 19-digit ACID details
   onto ImportFile MUST happen atomically in a single DB transaction (no partial commit,
   no swallowed sync failure).
2. Post-commit follow-ups (lifecycle advance, smart tasks, notification) remain decoupled
   so a notification failure does not roll back the already-committed ACID + ImportFile pair.
3. Conflicts (DOC_ACID_CONFLICT) on upsert/update and validation failures (missing override
   reason) roll back cleanly before commit.
4. Nafeza bank-link confirmation lookup by acid_number MUST reject duplicate active ACID
   sessions with HTTP 409 DOC_ACID_CONFLICT instead of silently picking .first().
"""

from datetime import date, timedelta
import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database.database import Base
from modules.customs_clearance.schemas import NafezaBankLinkWebhookPayload
from modules.customs_clearance.service import process_nafeza_bank_link_message_service
from modules.import_documentation import acid_session_service
from modules.import_documentation.model import AcidRegistrationSession
from modules.import_documentation.schemas import AcidRegistrationCreate, AcidRegistrationUpdate
from modules.import_files.model import ImportFile
from modules.shipment_updates.model import ShipmentUpdateLog


ACID_COMMON = dict(
    importer_name="Delta Industrial Manufacturing SAE",
    importer_tax_id="100-200-300",
    exporter_name="Shanghai Extrusion Machinery Co., Ltd",
    exporter_reg_id="EXP-CN-889911",
    exporter_country="China",
    proforma_invoice_no="PI-2026-8899",
    pol_name="Shanghai",
    pod_name="Alexandria",
)


@pytest.fixture
def db_factory():
    engine = create_engine(
        "sqlite:///:memory:",
        echo=False,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    seed = SessionLocal()
    seed.add(
        ImportFile(
            import_file_id=1,
            import_file_code="IMP-2026-0001",
            custom_file_number="FILE-2026-001",
            company_name="Delta Industrial Manufacturing SAE",
            supplier_name="Shanghai Extrusion Machinery Co., Ltd",
            shipment_mode="Sea FCL",
            current_stage="STEP_05",
            is_active=True,
        )
    )
    seed.add(
        ImportFile(
            import_file_id=2,
            import_file_code="IMP-2026-0002",
            custom_file_number="FILE-2026-002",
            company_name="Delta Industrial Manufacturing SAE",
            supplier_name="Shanghai Extrusion Machinery Co., Ltd",
            shipment_mode="Sea FCL",
            current_stage="STEP_05",
            is_active=True,
        )
    )
    seed.commit()
    seed.close()

    try:
        yield SessionLocal, engine
    finally:
        engine.dispose()


def _issued_schema(import_file_id: int = 1, acid_number: str = "1234567890123456789") -> AcidRegistrationCreate:
    req_date = date.today() - timedelta(days=5)
    gen_date = date.today() - timedelta(days=2)
    exp_date = date.today() + timedelta(days=120)
    return AcidRegistrationCreate(
        import_file_id=import_file_id,
        acid_number=acid_number,
        requested_date=req_date,
        generated_date=gen_date,
        expiry_date=exp_date,
        **ACID_COMMON,
    )


def _pending_schema(import_file_id: int = 1) -> AcidRegistrationCreate:
    req_date = date.today() - timedelta(days=5)
    exp_date = date.today() + timedelta(days=120)
    return AcidRegistrationCreate(
        import_file_id=import_file_id,
        acid_number="PENDING",
        requested_date=req_date,
        generated_date=None,
        expiry_date=exp_date,
        **ACID_COMMON,
    )


def test_create_acid_session_rolls_back_when_import_file_sync_fails(db_factory):
    """If syncing ImportFile fails during create, neither AcidRegistrationSession nor ImportFile is saved."""
    SessionLocal, engine = db_factory
    db = SessionLocal()

    def _before_flush(session, flush_context, instances):
        for obj in session.dirty:
            if isinstance(obj, ImportFile) and obj.acid_number is not None:
                raise RuntimeError("SIMULATED_IMPORT_FILE_SYNC_FAILURE")

    event.listen(db, "before_flush", _before_flush)
    try:
        with pytest.raises(RuntimeError, match="SIMULATED_IMPORT_FILE_SYNC_FAILURE"):
            acid_session_service.create_acid_session_service(db, _issued_schema(), user="tester")
    finally:
        event.remove(db, "before_flush", _before_flush)
        db.close()

    verify = SessionLocal()
    try:
        assert verify.query(AcidRegistrationSession).count() == 0
        imp = verify.query(ImportFile).filter_by(import_file_id=1).one()
        assert imp.acid_number is None
    finally:
        verify.close()


def test_upsert_acid_session_rolls_back_when_import_file_sync_fails(db_factory):
    """If syncing ImportFile fails during create-upsert, the existing session and ImportFile stay unchanged."""
    SessionLocal, engine = db_factory
    db = SessionLocal()
    initial = acid_session_service.create_acid_session_service(db, _pending_schema(), user="tester")
    assert initial.acid_number == "PENDING"
    assert initial.status == "Requested"

    def _before_flush(session, flush_context, instances):
        for obj in session.dirty:
            if isinstance(obj, ImportFile) and obj.acid_number is not None:
                raise RuntimeError("SIMULATED_IMPORT_FILE_SYNC_FAILURE")

    event.listen(db, "before_flush", _before_flush)
    try:
        with pytest.raises(RuntimeError, match="SIMULATED_IMPORT_FILE_SYNC_FAILURE"):
            acid_session_service.create_acid_session_service(
                db, _issued_schema().model_copy(update={"version": initial.version}), user="tester"
            )
    finally:
        event.remove(db, "before_flush", _before_flush)
        db.close()

    verify = SessionLocal()
    try:
        sess = verify.query(AcidRegistrationSession).filter_by(acid_id=initial.acid_id).one()
        assert sess.acid_number == "PENDING"
        assert sess.status == "Requested"
        imp = verify.query(ImportFile).filter_by(import_file_id=1).one()
        assert imp.acid_number is None
    finally:
        verify.close()


def test_update_acid_session_rolls_back_when_import_file_sync_fails(db_factory):
    """If syncing ImportFile fails during update, the session update and ImportFile are both rolled back."""
    SessionLocal, engine = db_factory
    db = SessionLocal()
    initial = acid_session_service.create_acid_session_service(db, _pending_schema(), user="tester")
    assert initial.acid_number == "PENDING"

    def _before_flush(session, flush_context, instances):
        for obj in session.dirty:
            if isinstance(obj, ImportFile) and obj.acid_number is not None:
                raise RuntimeError("SIMULATED_IMPORT_FILE_SYNC_FAILURE")

    event.listen(db, "before_flush", _before_flush)
    try:
        with pytest.raises(RuntimeError, match="SIMULATED_IMPORT_FILE_SYNC_FAILURE"):
            acid_session_service.update_acid_session_service(
                db,
                initial.acid_id,
                AcidRegistrationUpdate(
                    version=initial.version,
                    acid_number="1234567890123456789",
                    generated_date=date.today() - timedelta(days=1),
                ),
                user="tester",
            )
    finally:
        event.remove(db, "before_flush", _before_flush)
        db.close()

    verify = SessionLocal()
    try:
        sess = verify.query(AcidRegistrationSession).filter_by(acid_id=initial.acid_id).one()
        assert sess.acid_number == "PENDING"
        assert sess.status == "Requested"
        imp = verify.query(ImportFile).filter_by(import_file_id=1).one()
        assert imp.acid_number is None
    finally:
        verify.close()


def test_create_acid_session_commits_session_and_file_in_single_commit(db_factory, monkeypatch):
    """Both AcidRegistrationSession and ImportFile MUST be committed together before follow-ups run."""
    SessionLocal, _ = db_factory
    db = SessionLocal()
    observed = {"workflow_saw_file_acid": None}

    def _spy_workflow(session, db_item, previous_status=None, previous_ref=None):
        verify = SessionLocal()
        try:
            imp = verify.query(ImportFile).filter_by(import_file_id=db_item.import_file_id).one()
            sess = verify.query(AcidRegistrationSession).filter_by(acid_id=db_item.acid_id).one()
            observed["workflow_saw_file_acid"] = imp.acid_number
            observed["workflow_saw_session_acid"] = sess.acid_number
        finally:
            verify.close()
        # Simulate a post-commit follow-up failure — should NOT be required for ImportFile sync.
        return None

    monkeypatch.setattr(acid_session_service, "_handle_acid_verification_workflow", _spy_workflow)
    try:
        res = acid_session_service.create_acid_session_service(db, _issued_schema(), user="tester")
        assert res.status == "Verified"
        assert observed["workflow_saw_session_acid"] == "1234567890123456789"
        assert observed["workflow_saw_file_acid"] == "1234567890123456789"
    finally:
        db.close()


def test_upsert_acid_session_conflict_leaves_existing_unchanged(db_factory):
    """Upsert with a conflicting ImportFile ACID number raises 409 DOC_ACID_CONFLICT without mutating session."""
    SessionLocal, _ = db_factory
    db = SessionLocal()
    try:
        initial = acid_session_service.create_acid_session_service(db, _pending_schema(), user="tester")
        imp = db.query(ImportFile).filter_by(import_file_id=1).one()
        imp.acid_number = "1111111111111111111"
        db.commit()

        with pytest.raises(HTTPException) as exc:
            acid_session_service.create_acid_session_service(
                db,
                _issued_schema(import_file_id=1, acid_number="2222222222222222222"),
                user="tester",
            )
        assert exc.value.status_code == 409
        assert exc.value.detail["code"] == "DOC_ACID_CONFLICT"

        verify = SessionLocal()
        try:
            sess = verify.query(AcidRegistrationSession).filter_by(acid_id=initial.acid_id).one()
            assert sess.acid_number == "PENDING"
            imp_after = verify.query(ImportFile).filter_by(import_file_id=1).one()
            assert imp_after.acid_number == "1111111111111111111"
        finally:
            verify.close()
    finally:
        db.close()


def test_update_acid_session_missing_override_rolls_back_dirty_state(db_factory):
    """When _apply_acid_derived_fields raises 400 on update, db.rollback() clears uncommitted changes."""
    SessionLocal, _ = db_factory
    db = SessionLocal()
    try:
        initial = acid_session_service.create_acid_session_service(db, _pending_schema(), user="tester")
        with pytest.raises(HTTPException) as exc:
            acid_session_service.update_acid_session_service(
                db,
                initial.acid_id,
                AcidRegistrationUpdate(
                    version=initial.version,
                    acid_number="1234567890123456789",
                    generated_date=date.today() - timedelta(days=1),
                    discrepancies_data={"items": [{"field": "exporter_name", "match": False}]},
                ),
                user="tester",
            )
        assert exc.value.status_code == 400
        # Same session must not hold dirty uncommitted acid_number mutation.
        sess = db.query(AcidRegistrationSession).filter_by(acid_id=initial.acid_id).one()
        assert sess.acid_number == "PENDING"
        assert sess.status == "Requested"
        imp = db.query(ImportFile).filter_by(import_file_id=1).one()
        assert imp.acid_number is None
    finally:
        db.close()


def test_bank_link_lookup_rejects_ambiguous_duplicate_acid_number(db_factory, monkeypatch):
    """If two active AcidRegistrationSession rows share acid_number, bank link lookup MUST raise 409."""
    monkeypatch.setenv("ALLOW_MOCK_BANK_LINK", "true")
    SessionLocal, _ = db_factory
    db = SessionLocal()
    dup_acid = "9876543210987654321"
    try:
        # Simulate pre-migration legacy DB that already contains two active duplicate rows
        db.execute(text("DROP INDEX IF EXISTS uq_acid_sessions_active_number"))
        today = date.today()
        db.add(
            AcidRegistrationSession(
                acid_code="ACID-2026-DUP1",
                acid_number=dup_acid,
                import_file_id=1,
                importer_name="Delta",
                importer_tax_id="100-200-300",
                exporter_name="Shanghai",
                exporter_reg_id="EXP-CN-889911",
                exporter_country="China",
                proforma_invoice_no="PI-2026-8899",
                pol_name="Shanghai",
                pod_name="Alexandria",
                requested_date=today - timedelta(days=5),
                expiry_date=today + timedelta(days=90),
                status="Verified",
                is_active=True,
            )
        )
        db.add(
            AcidRegistrationSession(
                acid_code="ACID-2026-DUP2",
                acid_number=dup_acid,
                import_file_id=2,
                importer_name="Delta",
                importer_tax_id="100-200-300",
                exporter_name="Shanghai",
                exporter_reg_id="EXP-CN-889911",
                exporter_country="China",
                proforma_invoice_no="PI-2026-8899",
                pol_name="Shanghai",
                pod_name="Alexandria",
                requested_date=today - timedelta(days=5),
                expiry_date=today + timedelta(days=90),
                status="Verified",
                is_active=True,
            )
        )
        db.commit()

        payload = NafezaBankLinkWebhookPayload(
            acid_number=dup_acid,
            external_message_ref="NAF-DUP-001",
            source="NAFEZA_MTS",
            is_mock=True,
        )
        with pytest.raises(HTTPException) as exc:
            process_nafeza_bank_link_message_service(db, payload, user="nafeza_webhook")
        assert exc.value.status_code == 409
        assert isinstance(exc.value.detail, dict)
        assert exc.value.detail.get("code") == "DOC_ACID_AMBIGUOUS"
        assert db.query(ShipmentUpdateLog).count() == 0
    finally:
        db.close()
