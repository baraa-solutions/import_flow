"""
Unit tests for Task W2.1 / Gap G-05:
- Import File must have at least one linked Purchase Order before transitioning past STEP_01
  (initial creation/formation) or creating directly at a post-formation step.
- All POs in the same Import File must belong to the same supplier_id and company_id,
  with bilingual error messages explicitly naming the offending PO.
- Legacy pre-cutoff / pre-migration import files (po_linkage_enforced=False) are exempted.
"""

from datetime import date
from decimal import Decimal
import sqlite3

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import main
import modules.auth.permissions as auth_permissions
import modules.import_files.service as import_file_service
import modules.lifecycle_board.repository as lc_repo
import modules.lifecycle_board.service as lc_service
from database.database import Base, get_db
from modules.auth.permissions import invalidate_permission_cache
from modules.auth.security import create_access_token, hash_password
from modules.auth.seed_rbac import seed_rbac
from modules.currencies.model import Currency
from modules.import_companies.model import ImportCompany
from modules.import_files.model import ImportFile
from modules.import_files.schemas import ImportFileCreate, ImportFileUpdate
from modules.incoterms.model import Incoterm
from modules.lifecycle_board.schemas import MultiStageSetPayload, SkipStepPayload, StepAdvancePayload, StepConfigUpdateRequest
from modules.projects.model import Project
from modules.purchase_orders.model import PurchaseOrder
from modules.suppliers.model import Supplier
from modules.users.model import Role, User


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = SessionLocal()
    seed_rbac(db)
    invalidate_permission_cache()

    comp1 = ImportCompany(
        company_id=1,
        importer_name="Al-Ahram Import Co",
        vat_id="111-222-333",
        registration_number="REG-01",
        address="Cairo",
        country="Egypt",
        importer_id="IMP-001",
        importer_id_expiry=date(2028, 1, 1),
        vat_id_expiry=date(2028, 1, 1),
        registration_expiry=date(2028, 1, 1),
        is_active=True,
    )
    comp2 = ImportCompany(
        company_id=2,
        importer_name="Delta Trading Corp",
        vat_id="444-555-666",
        registration_number="REG-02",
        address="Alexandria",
        country="Egypt",
        importer_id="IMP-002",
        importer_id_expiry=date(2028, 1, 1),
        vat_id_expiry=date(2028, 1, 1),
        registration_expiry=date(2028, 1, 1),
        is_active=True,
    )
    sup1 = Supplier(
        supplier_id=1,
        supplier_code="SUP-01",
        company_name="Siemens AG",
        supplier_type="Manufacturer",
        registration_type="CargoX",
        foreign_exporter_id="DE-01",
        foreign_exporter_country="Germany",
        foreign_exporter_country_code="DE",
        address="Berlin",
        is_active=True,
    )
    sup2 = Supplier(
        supplier_id=2,
        supplier_code="SUP-02",
        company_name="Schneider Electric",
        supplier_type="Manufacturer",
        registration_type="CargoX",
        foreign_exporter_id="FR-01",
        foreign_exporter_country="France",
        foreign_exporter_country_code="FR",
        address="Paris",
        is_active=True,
    )
    inco = Incoterm(incoterm_id=1, incoterm_code="FOB", incoterm_name="Free On Board", is_active=True)
    curr = Currency(currency_id=1, currency_code="USD", currency_name="US Dollar", currency_symbol="$", is_active=True)
    proj = Project(
        project_id=1,
        project_code="PRJ-01",
        project_name="Plant Expansion",
        project_owner="Kamal",
        company_id=1,
        supplier_id=1,
        incoterm_id=1,
        is_active=True,
    )
    db.add_all([comp1, comp2, sup1, sup2, inco, curr, proj])
    db.commit()

    # PO 101: Company 1, Supplier 1
    po1 = PurchaseOrder(
        po_id=101,
        po_number="PO-2026-101",
        proforma_invoice_number="PI-101",
        company_id=1,
        supplier_id=1,
        project_id=1,
        incoterm_id=1,
        currency_id=1,
        total_amount_fob=Decimal("10000.00"),
        fulfillment_status="OPEN",
        is_active=True,
    )
    # PO 103: Company 1, Supplier 2 (different supplier)
    po3 = PurchaseOrder(
        po_id=103,
        po_number="PO-2026-103",
        proforma_invoice_number="PI-103",
        company_id=1,
        supplier_id=2,
        project_id=1,
        incoterm_id=1,
        currency_id=1,
        total_amount_fob=Decimal("8000.00"),
        fulfillment_status="OPEN",
        is_active=True,
    )
    # PO 104: Company 2, Supplier 1 (different company)
    po4 = PurchaseOrder(
        po_id=104,
        po_number="PO-2026-104",
        proforma_invoice_number="PI-104",
        company_id=2,
        supplier_id=1,
        project_id=1,
        incoterm_id=1,
        currency_id=1,
        total_amount_fob=Decimal("7000.00"),
        fulfillment_status="OPEN",
        is_active=True,
    )
    db.add_all([po1, po3, po4])
    db.commit()

    try:
        yield db
    finally:
        db.close()
        invalidate_permission_cache()
        engine.dispose()


def test_no_po_blocks_post_formation_creation_and_lifecycle_transitions(db_session):
    """
    A post-cutoff file without any PO:
    - Can be created at initial formation (STEP_01),
    - CANNOT be created directly at a post-formation stage (STEP_02+),
    - CANNOT advance, skip, or activate stages past STEP_01 until a PO is linked.
    """
    # 1. Direct creation at STEP_06 without PO -> blocked (400 IF_PO_REQUIRED)
    with pytest.raises(HTTPException) as exc_create:
        import_file_service.create_import_file_service(
            db_session,
            ImportFileCreate(
                custom_file_number="FILE-NO-PO-06",
                company_id=1,
                company_name="Al-Ahram Import Co",
                supplier_id=1,
                supplier_name="Siemens AG",
                initial_starting_step="STEP_06",
            ),
        )
    assert exc_create.value.status_code == 400
    assert exc_create.value.detail["code"] == "IF_PO_REQUIRED"
    assert "STEP_06" in exc_create.value.detail["message_en"]
    assert "أمر شراء" in exc_create.value.detail["message_ar"]

    # 2. Initial creation at STEP_01 without PO -> allowed, marked po_linkage_enforced=True
    created = import_file_service.create_import_file_service(
        db_session,
        ImportFileCreate(
            custom_file_number="FILE-NO-PO-01",
            company_id=1,
            company_name="Al-Ahram Import Co",
            supplier_id=1,
            supplier_name="Siemens AG",
        ),
    )
    assert created.po_linkage_enforced is True
    assert created.current_step_code == "STEP_01"

    # 3. Advancing STEP_01 -> STEP_02 without PO -> blocked (IF_PO_REQUIRED)
    with pytest.raises(HTTPException) as exc_adv:
        lc_service.advance_lifecycle_step_service(
            db_session,
            completed_step_code="STEP_01",
            import_file_code=created.import_file_code,
            target_step_codes=["STEP_02"],
        )
    assert exc_adv.value.status_code == 400
    assert exc_adv.value.detail["code"] == "IF_PO_REQUIRED"
    assert created.import_file_code in exc_adv.value.detail["message_en"]

    # 4. Skipping STEP_01 -> STEP_02 without PO -> blocked (IF_PO_REQUIRED)
    step_cfg = lc_service.get_step_config_service(db_session, "STEP_01")
    lc_service.update_step_config_service(
        db_session,
        step_code="STEP_01",
        payload=StepConfigUpdateRequest(
            skip_policy="single_approval",
            approver_roles=["ADMIN"],
            justification="Allow test skip check",
            version=step_cfg.version,
        ),
        current_user_role="ADMIN",
        current_username="admin",
    )
    with pytest.raises(HTTPException) as exc_skip:
        lc_service.skip_step_service(
            db_session,
            SkipStepPayload(
                import_file_code=created.import_file_code,
                current_step_code="STEP_01",
                skip_reason="Attempting skip without PO",
                next_step_codes=["STEP_02"],
            ),
            current_user_role="ADMIN",
            current_username="admin",
        )
    assert exc_skip.value.status_code == 400
    assert exc_skip.value.detail["code"] == "IF_PO_REQUIRED"

    # 5. Activating STEP_02 via set_multi_active_stages_service without PO -> blocked
    with pytest.raises(HTTPException) as exc_multi:
        lc_service.set_multi_active_stages_service(
            db_session,
            MultiStageSetPayload(
                import_file_code=created.import_file_code,
                active_step_codes=["STEP_02"],
            ),
        )
    assert exc_multi.value.status_code == 400
    assert exc_multi.value.detail["code"] == "IF_PO_REQUIRED"


def test_one_valid_po_allows_transition_and_blocks_unlinking_after_threshold(db_session):
    """Linking one valid PO unlocks lifecycle transitions past STEP_01 and prevents clearing POs later."""
    created = import_file_service.create_import_file_service(
        db_session,
        ImportFileCreate(
            custom_file_number="FILE-VALID-PO-01",
            company_id=1,
            company_name="Al-Ahram Import Co",
            supplier_id=1,
            supplier_name="Siemens AG",
            po_ids=[101],
        ),
    )
    assert created.po_linkage_enforced is True

    res = lc_service.advance_lifecycle_step_service(
        db_session,
        completed_step_code="STEP_01",
        import_file_code=created.import_file_code,
        target_step_codes=["STEP_02"],
    )
    assert res["completed_step"] == "STEP_01"
    assert res["current_step_code"] == "STEP_02"

    # Attempting to clear all POs after advancing past STEP_01 is blocked
    db_session.refresh(created)
    with pytest.raises(HTTPException) as exc_clear:
        import_file_service.update_import_file_service(
            db_session,
            created.import_file_id,
            ImportFileUpdate(po_ids=[], version=created.version),
        )
    assert exc_clear.value.status_code == 400
    assert exc_clear.value.detail["code"] == "IF_PO_REQUIRED"


def test_different_supplier_po_blocked_and_names_offending_po(db_session):
    """Linking a PO from a different supplier fails with bilingual message explicitly naming the offending PO."""
    with pytest.raises(HTTPException) as exc_info:
        import_file_service.create_import_file_service(
            db_session,
            ImportFileCreate(
                custom_file_number="FILE-BAD-SUP-01",
                company_id=1,
                company_name="Al-Ahram Import Co",
                supplier_id=1,
                supplier_name="Siemens AG",
                po_ids=[101, 103],  # PO-2026-103 belongs to supplier 2
            ),
        )
    assert exc_info.value.status_code == 400
    detail = exc_info.value.detail
    assert detail["code"] == "PO_CONSISTENCY_ERROR"
    assert "PO-2026-103" in detail["message"]
    assert "PO-2026-103" in detail["message_ar"]
    assert "PO-2026-103" in detail["message_en"]
    assert any(o["po_id"] == 103 and o["po_number"] == "PO-2026-103" for o in detail["offending_pos"])


def test_different_company_po_blocked_and_names_offending_po(db_session):
    """Linking a PO from a different import company fails with bilingual message explicitly naming the offending PO."""
    with pytest.raises(HTTPException) as exc_info:
        import_file_service.create_import_file_service(
            db_session,
            ImportFileCreate(
                custom_file_number="FILE-BAD-COMP-01",
                company_id=1,
                company_name="Al-Ahram Import Co",
                supplier_id=1,
                supplier_name="Siemens AG",
                po_ids=[101, 104],  # PO-2026-104 belongs to company 2
            ),
        )
    assert exc_info.value.status_code == 400
    detail = exc_info.value.detail
    assert detail["code"] == "PO_CONSISTENCY_ERROR"
    assert "PO-2026-104" in detail["message"]
    assert "PO-2026-104" in detail["message_ar"]
    assert "PO-2026-104" in detail["message_en"]
    assert any(o["po_id"] == 104 and o["po_number"] == "PO-2026-104" for o in detail["offending_pos"])


def test_legacy_import_file_without_po_is_exempted(db_session):
    """Pre-cutoff legacy import files (po_linkage_enforced=False) transition freely without linked POs."""
    legacy = ImportFile(
        import_file_code="IMP-LEGACY-NOPO-01",
        custom_file_number="LEG-001",
        company_id=1,
        company_name="Al-Ahram Import Co",
        supplier_id=1,
        supplier_name="Siemens AG",
        po_ids=None,
        status="Open",
        current_step_code="STEP_01",
        po_linkage_enforced=False,
        is_active=True,
    )
    db_session.add(legacy)
    db_session.commit()
    db_session.refresh(legacy)

    res = lc_service.advance_lifecycle_step_service(
        db_session,
        completed_step_code="STEP_01",
        import_file_code=legacy.import_file_code,
        target_step_codes=["STEP_02"],
    )
    assert res["completed_step"] == "STEP_01"
    assert res["current_step_code"] == "STEP_02"

    res_multi = lc_service.set_multi_active_stages_service(
        db_session,
        MultiStageSetPayload(
            import_file_code=legacy.import_file_code,
            active_step_codes=["STEP_03"],
        ),
    )
    assert res_multi["active_steps"] == ["STEP_03"]


def test_http_lifecycle_sync_blocks_post_cutoff_file_without_po(db_session, monkeypatch):
    """End-to-end HTTP check: POST /api/v1/lifecycle-board/stages/sync returns 400 IF_PO_REQUIRED."""
    monkeypatch.setattr(auth_permissions, "ALLOW_DEV_AUTH_BYPASS", False)
    role = db_session.query(Role).filter(Role.role_code == "ADMIN").one()
    admin = User(
        username="w21_admin",
        email="w21@sorour.com",
        full_name="W21 Admin",
        hashed_password=hash_password("Secret123!"),
        role="ADMIN",
        role_id=role.role_id,
        is_active=True,
    )
    db_session.add(admin)
    db_session.commit()
    token = create_access_token({"sub": str(admin.user_id), "role": admin.role})
    headers = {"Authorization": f"Bearer {token}"}

    created = import_file_service.create_import_file_service(
        db_session,
        ImportFileCreate(
            custom_file_number="FILE-HTTP-01",
            company_id=1,
            company_name="Al-Ahram Import Co",
            supplier_id=1,
            supplier_name="Siemens AG",
        ),
    )

    def override_get_db():
        yield db_session

    main.app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(main.app) as client:
            resp = client.post(
                "/api/v1/lifecycle-board/stages/sync",
                json={
                    "completed_step_code": "STEP_01",
                    "import_file_code": created.import_file_code,
                    "target_step_codes": ["STEP_02"],
                },
                headers=headers,
            )
            assert resp.status_code == 400, resp.text
            assert resp.json()["detail"]["code"] == "IF_PO_REQUIRED"
    finally:
        main.app.dependency_overrides.pop(get_db, None)


def test_alembic_migration_defaults_existing_rows_to_exempt(tmp_path):
    """Upgrading a pre-G05 DB to head sets po_linkage_enforced=0 on existing rows."""
    from database import migration_runner
    from database.schema_upgrade_service import SchemaUpgradeService
    import database.schema_upgrade_service as sus
    from utils import db_safety

    db_file = tmp_path / "pre_g05.db"
    engine = create_engine(f"sqlite:///{db_file.as_posix()}")
    try:
        Base.metadata.create_all(bind=engine)
    finally:
        engine.dispose()

    conn = sqlite3.connect(db_file)
    try:
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.execute("ALTER TABLE import_files DROP COLUMN po_linkage_enforced")
        conn.execute(
            "INSERT INTO import_files (import_file_code, company_name, supplier_name, shipment_mode, incoterm_code, priority, shipment_category, estimated_cost, estimated_cost_currency, current_module, current_stage, next_action, status, owner, is_active, created_at, created_by, updated_at, updated_by, version, is_customs_released, is_mock, is_simulated, is_partial_shipment, is_uninsured, deemed_insurance_rate, deemed_insurance_amount_egp) "
            "VALUES ('IMP-OLD-1', 'Old Co', 'Old Sup', 'Sea FCL', 'FOB', 'High', 'New Purchase', 0, 'USD', 'BP-001', 'Phase 1', 'Next', 'Open', 'System', 1, '2026-01-01', 'System', '2026-01-01', 'System', 1, 0, 0, 0, 0, 0, 0.005, 0.0)"
        )
        conn.execute("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)")
        conn.execute("INSERT INTO alembic_version (version_num) VALUES ('f9a1b2c3d4e5')")
        conn.commit()
    finally:
        conn.close()

    class _NoMasterData:
        def __init__(self, session):
            pass
        def sync_all(self):
            return {"status": "stub"}

    db_safety.clear_maintenance_mode()
    orig_sync = sus.MasterDataSyncService
    sus.MasterDataSyncService = _NoMasterData
    try:
        engine2 = create_engine(f"sqlite:///{db_file.as_posix()}")
        try:
            result = SchemaUpgradeService.execute_safe_startup_upgrade(
                db_path=str(db_file), target_engine=engine2, metadata=Base.metadata
            )
            assert result["status"] == "upgraded_successfully", result
            assert result["migration"]["to_revision"] == migration_runner.get_head_revision()
        finally:
            engine2.dispose()
    finally:
        sus.MasterDataSyncService = orig_sync
        db_safety.clear_maintenance_mode()

    conn = sqlite3.connect(db_file)
    try:
        row = conn.execute(
            "SELECT po_linkage_enforced FROM import_files WHERE import_file_code = 'IMP-OLD-1'"
        ).fetchone()
        assert row == (0,)
    finally:
        conn.close()
